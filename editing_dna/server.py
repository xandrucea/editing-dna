"""Small loopback-only browser UI. No upload, no media-serving endpoint."""
import argparse
import hmac
import json
import platform
import secrets
import subprocess
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import __version__
from .environment import inspect_environment
from .media import MediaError, inspect_media

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"
FIXTURES = ROOT / "fixtures"
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8")}
MAX_BODY = 32768


def sample_entries():
    try:
        manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
        entries = []
        for record in manifest["files"]:
            p = (FIXTURES / record["path"]).resolve()
            if FIXTURES.resolve() not in p.parents or not p.is_file():
                continue
            entries.append({"path": str(p), "label": record["label"], "kind": record["kind"],
                            "inspectable": record["kind"] not in {"xml", "invalid"}})
        return entries
    except (OSError, ValueError, KeyError, TypeError):
        return []


def mac_pick():
    if platform.system() != "Darwin":
        raise MediaError("Die native Dateiauswahl ist nur auf macOS verfügbar. Bitte einen Pfad eingeben.")
    try:
        r = subprocess.run(["osascript", "-e", 'POSIX path of (choose file with prompt "Mediendatei für Editing DNA auswählen")'],
                           capture_output=True, text=True, timeout=180, check=False)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise MediaError("Dateiauswahl konnte nicht geöffnet werden oder wurde beendet.") from err
    if r.returncode:
        if "-128" in r.stderr:
            return None
        raise MediaError("macOS-Dateiauswahl nicht verfügbar. Verwende alternativ das Pfadfeld.")
    return r.stdout.rstrip("\n")


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port=8765):
        super().__init__(("127.0.0.1", port), Handler)
        self.token = secrets.token_urlsafe(32)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.host}"
        self.status = inspect_environment()
        self.work_lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        # Do not log paths, media metadata, or query strings.
        pass

    def send_content(self, status, content, mime):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(content)

    def json_response(self, status, data):
        self.send_content(status, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                          "application/json; charset=utf-8")

    def valid_host(self):
        return self.headers.get("Host") == self.server.host

    def do_GET(self):
        if not self.valid_host():
            return self.json_response(403, {"error": "Nur lokaler Zugriff erlaubt."})
        route = urlsplit(self.path).path
        if route in ASSETS:
            name, mime = ASSETS[route]
            return self.send_content(200, (STATIC / name).read_bytes(), mime)
        if route == "/api/status":
            return self.json_response(200, {"version": __version__, "environment": self.server.status,
                                            "token": self.server.token, "samples": sample_entries()})
        return self.json_response(404, {"error": "Nicht gefunden."})

    def do_POST(self):
        token = self.headers.get("X-Editing-DNA-Token", "")
        if (not self.valid_host() or self.headers.get("Origin") != self.server.origin
                or not hmac.compare_digest(token.encode("utf-8"), self.server.token.encode("utf-8"))):
            return self.json_response(403, {"error": "Nur Anfragen aus der lokalen Oberfläche erlaubt."})
        if self.headers.get_content_type() != "application/json":
            return self.json_response(415, {"error": "JSON erforderlich."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                raise ValueError()
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError()
        except (ValueError, UnicodeError):
            return self.json_response(400, {"error": "Ungültige Anfrage."})
        route = urlsplit(self.path).path
        if route not in {"/api/inspect", "/api/pick"}:
            return self.json_response(404, {"error": "Nicht gefunden."})
        if not self.server.work_lock.acquire(blocking=False):
            return self.json_response(409, {"error": "Eine Dateiabfrage läuft bereits."})
        try:
            if route == "/api/pick":
                path = mac_pick()
                if path is None:
                    return self.json_response(200, {"cancelled": True})
            else:
                path = data.get("path")
            return self.json_response(200, {"media": inspect_media(path)})
        except MediaError as err:
            return self.json_response(422, {"error": str(err)})
        finally:
            self.server.work_lock.release()


def main():
    parser = argparse.ArgumentParser(description="Editing DNA – local media inspector")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    try:
        server = LocalServer(args.port)
    except (OSError, OverflowError) as err:
        parser.exit(1, f"Start fehlgeschlagen: {err}. Anderen Port mit --port 8766 wählen.\n")
    print(f"Editing DNA {__version__}: {server.origin}\nBeenden: Ctrl+C", flush=True)
    if not server.status["ffprobe"]:
        print("Hinweis: FFprobe fehlt. Installation siehe README.md", flush=True)
    if not args.no_browser:
        webbrowser.open(server.origin)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
