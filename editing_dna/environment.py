"""Local dependency and platform checks; no changes to the system."""
import json
import platform
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path


def tool_version(name):
    path = shutil.which(name)
    if not path:
        return None
    try:
        result = subprocess.run([path, "-version"], capture_output=True, text=True, timeout=5)
        return result.stdout.splitlines()[0] if result.returncode == 0 and result.stdout else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def final_cut_version():
    if platform.system() != "Darwin":
        return None
    for root in [Path("/Applications"), Path.home() / "Applications"]:
        plist = root / "Final Cut Pro.app" / "Contents" / "Info.plist"
        try:
            with plist.open("rb") as f:
                return plistlib.load(f).get("CFBundleShortVersionString")
        except (OSError, plistlib.InvalidFileException, ValueError):
            continue
    return None


def inspect_environment():
    return {
        "os": platform.platform(),
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "python_supported": sys.version_info >= (3, 9),
        "ffprobe": tool_version("ffprobe"),
        "ffmpeg": tool_version("ffmpeg"),
        "final_cut": final_cut_version(),
        "native_picker": platform.system() == "Darwin" and bool(shutil.which("osascript")),
        "free_space_bytes": shutil.disk_usage(Path(__file__).resolve().parent).free,
    }


if __name__ == "__main__":
    status = inspect_environment()
    print(json.dumps(status, ensure_ascii=False, indent=2))
    sys.exit(0 if status["python_supported"] and status["ffprobe"] else 1)
