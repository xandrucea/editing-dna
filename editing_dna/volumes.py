"""Read-only mount identity. UUIDs are preferred; fallback is conservative."""
import os
import platform
import plistlib
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Volume:
    key: str
    root: Path
    name: str
    identity_type: str
    filesystem: str = ""


def identify(path):
    path = Path(path).resolve(strict=True)
    root = path if path.is_dir() else path.parent
    device = root.stat().st_dev
    while root.parent != root and not os.path.ismount(root):
        if root.parent.stat().st_dev != device:
            break
        root = root.parent
    name = root.name or "System drive"
    if platform.system() == "Darwin":
        try:
            result = subprocess.run(
                ["/usr/sbin/diskutil", "info", "-plist", str(root)],
                capture_output=True, timeout=5, check=True,
            )
            info = plistlib.loads(result.stdout)
            uuid = info.get("VolumeUUID") or info.get("APFSVolumeUUID")
            if uuid and info.get("MountPoint"):
                actual = Path(info["MountPoint"]).resolve(strict=True)
                if actual == root:
                    return Volume("uuid:" + str(uuid).lower(), root,
                                  info.get("VolumeName") or name, "uuid",
                                  info.get("FilesystemType") or "")
        except (OSError, ValueError, subprocess.SubprocessError, plistlib.InvalidFileException):
            pass
    st = root.stat()
    # Do not silently merge at the same path after reconnect if device changed.
    # This fallback is not a hardware identifier and can require a new catalog entry.
    birth = getattr(st, "st_birthtime", "")
    return Volume(f"fallback:{root}:{st.st_dev}:{st.st_ino}:{birth}", root, name, "fallback")
