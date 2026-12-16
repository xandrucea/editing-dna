"""Read-only, bounded inspection of individual local media files."""
import json
import shutil
import stat
import subprocess
from datetime import datetime, timezone
from pathlib import Path

MEDIA_EXTENSIONS = frozenset({
    ".mov", ".mp4", ".m4v", ".mkv", ".avi", ".webm", ".mpeg", ".mpg",
    ".mts", ".m2ts", ".wav", ".aif", ".aiff", ".mp3", ".m4a", ".aac", ".flac", ".ogg",
})
FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpeg,mpegts,wav,aiff,mp3,aac,flac,ogg"
ENTRIES = (
    "format=format_name,duration,start_time,size,bit_rate:"
    "format_tags:stream=index,codec_type,codec_name,profile,width,height,"
    "pix_fmt,avg_frame_rate,r_frame_rate,time_base,start_time,duration,"
    "sample_rate,channels,channel_layout,bit_rate:"
    "stream_tags:stream_disposition=attached_pic:stream_side_data=rotation"
)


class MediaError(Exception):
    """Expected, user-facing inspection error."""


def executable(name):
    return shutil.which(name)


def local_media_path(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 16384:
        raise MediaError("Bitte einen gültigen absoluten Dateipfad auswählen.")
    try:
        path = Path(value).expanduser()
        if not path.is_absolute():
            raise MediaError("Bitte einen absoluten Pfad angeben.")
        if path.suffix.lower() not in MEDIA_EXTENSIONS:
            raise MediaError("Dieses Dateiformat wird in v0.0.1 nicht untersucht. XML-Import folgt später.")
        path = path.resolve(strict=True)
        if path.suffix.lower() not in MEDIA_EXTENSIONS or not stat.S_ISREG(path.stat().st_mode):
            raise MediaError("Bitte eine reguläre Mediendatei auswählen.")
        return path
    except (OSError, ValueError, RuntimeError) as err:
        raise MediaError("Datei nicht erreichbar. Ist die Festplatte angeschlossen?") from err


def inspect_media(value, timeout=30):
    path = local_media_path(value)
    ffprobe = executable("ffprobe")
    if not ffprobe:
        raise MediaError("FFprobe fehlt. Bitte zuerst die Installation aus README.md ausführen.")
    try:
        info = path.stat()
        result = subprocess.run(
            [ffprobe, "-v", "error", "-protocol_whitelist", "file",
             "-format_whitelist", FORMATS, "-show_entries", ENTRIES,
             "-of", "json", str(path)],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, check=False,
        )
        if result.returncode:
            raise MediaError("Datei konnte nicht gelesen werden (ungültig, beschädigt oder nicht unterstütztes Format).")
        raw = json.loads(result.stdout)
        streams = raw.get("streams", [])
        if not any(s.get("codec_type") in {"video", "audio"} for s in streams):
            raise MediaError("Keine Video- oder Audiospur gefunden.")
        fmt = raw.get("format", {})
        times = [{
            "source": "Dateisystem: zuletzt geändert (nicht Aufnahmezeit)",
            "value": datetime.fromtimestamp(info.st_mtime, timezone.utc).isoformat(),
        }]
        if hasattr(info, "st_birthtime"):
            times.append({"source": "Dateisystem: erstellt (nicht Aufnahmezeit)",
                          "value": datetime.fromtimestamp(info.st_birthtime, timezone.utc).isoformat()})
        # Keep raw metadata and its provenance. Never infer a timezone or correct DJI time here.
        for source, tags in [("Container", fmt.get("tags", {}))] + [
            ("Spur " + str(s.get("index", "?")), s.get("tags", {})) for s in streams
        ]:
            for key, val in tags.items():
                if key.lower() in {"creation_time", "date", "com.apple.quicktime.creationdate",
                                    "origination_date", "origination_time", "time_reference", "timecode"}:
                    times.append({"source": f"{source}: {key}", "value": val})
        return {"name": path.name, "path": str(path), "size_bytes": info.st_size,
                "format": fmt, "streams": streams, "times": times,
                "has_video": any(s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic") for s in streams),
                "has_audio": any(s.get("codec_type") == "audio" for s in streams)}
    except subprocess.TimeoutExpired as err:
        raise MediaError("Metadaten-Abfrage nach 30 Sekunden beendet. Versuche eine andere Datei.") from err
    except (OSError, ValueError, TypeError, OverflowError) as err:
        raise MediaError("Metadaten konnten nicht gelesen werden.") from err
