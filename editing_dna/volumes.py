"""Read-only mount identity and macOS APFS firmlink normalization."""
import os
import platform
import plistlib
import subprocess
from dataclasses import dataclass
from pathlib import Path

DATA_ROOT = Path("/System/Volumes/Data")


@dataclass(frozen=True)
class Volume:
    key: str
    root: Path
    name: str
    identity_type: str
    filesystem: str = ""
    legacy_keys: tuple = ()
    location: str = "unknown"


def canonical_path(path, data_root=None, darwin=None):
    """Use a physical Data-volume path only if stat proves both paths identical."""
    p = Path(path).resolve(strict=True)
    data_root = DATA_ROOT if data_root is None else Path(data_root)
    darwin = platform.system() == "Darwin" if darwin is None else darwin
    if not darwin or p == data_root or data_root in p.parents:
        return p
    if p == Path("/") or Path("/Volumes") in (p, *p.parents):
        return p
    try:
        candidate = data_root.joinpath(*p.parts[1:])
        if candidate.exists() and os.path.samefile(p, candidate):
            return candidate
    except (OSError, ValueError):
        pass
    return p


def fallback_key(root):
    st = root.stat()
    return f"fallback:{root}:{st.st_dev}:{st.st_ino}:{getattr(st, 'st_birthtime', '')}"


def identify(path):
    path = canonical_path(path)
    root = path if path.is_dir() else path.parent
    device = root.stat().st_dev
    while root.parent != root and not os.path.ismount(root):
        if root.parent.stat().st_dev != device:
            break
        root = root.parent
    name = root.name or "System drive"
    fallback = fallback_key(root)
    if platform.system() == "Darwin":
        try:
            result = subprocess.run(
                ["/usr/sbin/diskutil", "info", "-plist", str(root)],
                capture_output=True, timeout=5, check=True,
            )
            info = plistlib.loads(result.stdout)
            actual = Path(info["MountPoint"]).resolve(strict=True)
            if actual == root or os.path.samefile(actual, root):
                volume_uuid = info.get("VolumeUUID") or info.get("APFSVolumeUUID")
                partition_uuid = info.get("DiskUUID")
                stable = volume_uuid or partition_uuid
                if stable:
                    key = ("uuid:" if volume_uuid else "partition-uuid:") + str(stable).lower()
                    alternate = ("partition-uuid:" + str(partition_uuid).lower(),) if partition_uuid and volume_uuid else ()
                    return Volume(key,root,info.get("VolumeName") or name,
                                  "uuid" if volume_uuid else "partition-uuid",
                                  info.get("FilesystemType") or "", (fallback, *alternate),
                                  "internal" if info.get("Internal") is True else "external" if info.get("Internal") is False else "unknown")
        except (OSError, KeyError, ValueError, subprocess.SubprocessError, plistlib.InvalidFileException):
            pass
    return Volume(fallback, root, name, "fallback")


def mounted_volumes():
    """Discover candidates without scanning their contents."""
    if platform.system() != "Darwin":
        return []
    candidates = [Path("/"), DATA_ROOT]
    try:
        candidates.extend(p for p in Path("/Volumes").iterdir()
                          if not p.is_symlink() and os.path.ismount(p))
    except OSError:
        pass
    result = {}
    for p in candidates:
        try:
            v = identify(p)
            result[(v.key, str(v.root))] = v
        except (OSError, ValueError, RuntimeError):
            continue
    return list(result.values())
