"""Read-only, bounded-memory previews through expiring local capability URLs."""
import os
import re
import secrets
import stat
import threading
import time
from pathlib import Path

from .catalog import CatalogError
from .media import local_media_path

MIME_TYPES = {
    ".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime",
    ".webm": "video/webm", ".mkv": "video/x-matroska", ".avi": "video/x-msvideo",
    ".mpeg": "video/mpeg", ".mpg": "video/mpeg", ".mts": "video/mp2t", ".m2ts": "video/mp2t",
    ".wav": "audio/wav", ".aif": "audio/aiff", ".aiff": "audio/aiff",
    ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac",
    ".flac": "audio/flac", ".ogg": "audio/ogg",
}


def fingerprint(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


def open_regular(path):
    # Nonblocking open avoids hanging if a file is replaced with a FIFO.
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("Not a regular file")
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


def byte_range(header, length):
    """Return inclusive endpoints, or raise ValueError for unsupported/invalid ranges."""
    if header is None:
        return 0, length - 1
    match = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", header.strip())
    if not match or length <= 0:
        raise ValueError("Invalid byte range")
    a, b = match.groups()
    if not a:
        if not b or int(b) == 0:
            raise ValueError("Invalid suffix")
        return max(0, length - int(b)), length - 1
    start, end = int(a), min(int(b), length - 1) if b else length - 1
    if start >= length or end < start:
        raise ValueError("Unsatisfiable range")
    return start, end


class Previews:
    """Only token-authenticated explicit selections can create a capability.
    No arbitrary path in a GET URL; no persistent cache or original-media writes.
    """
    def __init__(self):
        self.lock = threading.Lock()
        self.tickets = {}

    def issue(self, catalog, ident):
        record = catalog.get_file(ident)
        if record["availability"] != "online":
            raise CatalogError("Media unavailable. Reconnect the original drive.")
        if record["kind"] not in {"video", "audio", "screen_candidate"}:
            raise CatalogError("This archive entry is not playable media.")
        candidate = Path(record["path"])
        path = local_media_path(record["path"])
        if candidate != path or candidate.is_symlink():
            raise CatalogError("Media path changed. Scan it again before playback.")
        # Refuse path substitutions / replacement drives even before availability refresh.
        expected = catalog.volume_key(record["volume_id"])
        volume = catalog.volume_provider(path)
        if expected not in (volume.key, *volume.legacy_keys):
            raise CatalogError("The original drive identity no longer matches.")
        with open_regular(path) as source:
            stamp = fingerprint(os.fstat(source.fileno()))
        if stamp[2:] != (record["size_bytes"], record["mtime_ns"]):
            raise CatalogError("File changed since indexing. Scan it again before playback.")
        return self.register(path, stamp, record["kind"] == "audio")

    def inspected(self, media):
        """A successfully inspected, explicitly chosen file (including samples)."""
        path = local_media_path(media["path"])
        with open_regular(path) as source:
            stamp = fingerprint(os.fstat(source.fileno()))
        if stamp[2] != media["size_bytes"]:
            raise CatalogError("File changed during inspection.")
        return self.register(path,stamp,not media["has_video"])

    def register(self, path, stamp, audio=False):
        mime = MIME_TYPES.get(Path(path).suffix.lower())
        if not mime:
            raise CatalogError("No direct preview is available for this format.")
        if audio and mime == "video/mp4":
            mime = "audio/mp4"
        ticket = secrets.token_urlsafe(32)
        with self.lock:
            cutoff = time.monotonic() - 7200
            self.tickets = {k:v for k,v in self.tickets.items() if v[3] >= cutoff}
            while len(self.tickets) >= 64:
                del self.tickets[min(self.tickets, key=lambda k:self.tickets[k][3])]
            self.tickets[ticket] = (path, stamp, mime, time.monotonic())
        return {"url": "/api/preview/" + ticket, "mime": mime}

    def open(self, ticket):
        with self.lock:
            entry = self.tickets.get(ticket)
            if not entry or time.monotonic() - entry[3] > 7200:
                self.tickets.pop(ticket, None)
                raise CatalogError("Preview expired. Select the file again.")
            path, stamp, mime, _ = entry
            self.tickets[ticket] = (path, stamp, mime, time.monotonic())
        source = open_regular(path)
        if fingerprint(os.fstat(source.fileno())) != stamp:
            source.close()
            raise CatalogError("Media changed or was disconnected. Select it again.")
        return source, stamp[2], mime
