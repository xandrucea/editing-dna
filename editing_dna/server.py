"""Small loopback-only browser UI with capability-scoped read-only previews."""
import argparse
import hmac
import json
import platform
import secrets
import sqlite3
import subprocess
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import __version__
from .environment import inspect_environment
from .media import MediaError, inspect_media
from .catalog import Catalog, CatalogError, default_database
from .playback import Previews, byte_range
from .relink import Relinker

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"
FIXTURES = ROOT / "fixtures"
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/projects.js": ("projects.js", "text/javascript; charset=utf-8"),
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


def mac_pick(folder=False):
    if platform.system() != "Darwin":
        raise MediaError("The native picker is available only on macOS. Enter a path instead.")
    try:
        prompt = 'POSIX path of (choose folder with prompt "Choose a folder for Editing DNA")' if folder else 'POSIX path of (choose file with prompt "Choose a media file for Editing DNA")'
        r = subprocess.run(["osascript", "-e", prompt],
                           capture_output=True, text=True, timeout=180, check=False)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise MediaError("The file picker could not open or timed out.") from err
    if r.returncode:
        if "-128" in r.stderr:
            return None
        raise MediaError("macOS file picker unavailable. Use the path field instead.")
    return r.stdout.rstrip("\n")


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port=8765, database=None, catalog=None):
        super().__init__(("127.0.0.1", port), Handler)
        self.token = secrets.token_urlsafe(32)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.host}"
        self.status = inspect_environment()
        self.work_lock = threading.Lock()
        self.previews = Previews()
        try:
            self.catalog = catalog or Catalog(database or default_database(), fixtures=FIXTURES)
            self.relink = Relinker(self.catalog)
            self.catalog.refresh_volumes()
            self.catalog.start_maintenance()
        except BaseException:
            super().server_close()
            raise

    def server_close(self):
        if hasattr(self, "catalog"):
            self.catalog.close()
        super().server_close()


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
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; media-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(content)

    def json_response(self, status, data):
        self.send_content(status, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                          "application/json; charset=utf-8")

    def valid_host(self):
        return self.headers.get("Host") == self.server.host

    def do_GET(self):
        if not self.valid_host():
            return self.json_response(403, {"error": "Only local access is allowed."})
        route = urlsplit(self.path).path
        if route.startswith("/api/preview/"):
            return self.preview_get(route, head=False)
        if route in ASSETS:
            name, mime = ASSETS[route]
            return self.send_content(200, (STATIC / name).read_bytes(), mime)
        if route == "/api/status":
            return self.json_response(200, {"version": __version__, "environment": self.server.status,
                                            "token": self.server.token, "samples": sample_entries()})
        return self.json_response(404, {"error": "Not found."})

    def do_HEAD(self):
        if not self.valid_host():
            self.send_error(403)
            return
        route = urlsplit(self.path).path
        if route.startswith("/api/preview/"):
            return self.preview_get(route, head=True)
        self.send_error(404)

    def preview_get(self, route, head=False):
        # HTML media elements cannot send custom token headers. A random ticket,
        # issued by a token-authenticated POST, authorizes this exact file only.
        if (self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none")
                or self.headers.get("Origin") not in (None, self.server.origin)):
            self.send_error(403)
            return
        try:
            source, length, mime = self.server.previews.open(route.removeprefix("/api/preview/"))
        except CatalogError:
            self.send_error(404)
            return
        except OSError:
            self.send_error(410)
            return
        with source:
            header = self.headers.get("Range")
            try:
                start, end = byte_range(header, length)
            except ValueError:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{length}")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(206 if header is not None else 200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(end-start+1))
            self.send_header("Accept-Ranges", "bytes")
            if header is not None:
                self.send_header("Content-Range", f"bytes {start}-{end}/{length}")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'; sandbox")
            self.end_headers()
            if head:
                return
            try:
                source.seek(start)
                remaining = end-start+1
                while remaining:
                    chunk = source.read(min(256*1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            except (OSError, ConnectionError):
                # Browser seeks and selection changes routinely abort transfers.
                return

    def do_POST(self):
        token = self.headers.get("X-Editing-DNA-Token", "")
        if (not self.valid_host() or self.headers.get("Origin") != self.server.origin
                or not hmac.compare_digest(token.encode("utf-8"), self.server.token.encode("utf-8"))):
            return self.json_response(403, {"error": "Only requests from the local interface are allowed."})
        if self.headers.get_content_type() != "application/json":
            return self.json_response(415, {"error": "JSON required."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                raise ValueError()
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError()
        except (ValueError, UnicodeError):
            return self.json_response(400, {"error": "Invalid request."})
        route = urlsplit(self.path).path
        if route.startswith("/api/catalog/"):
            return self.catalog_post(route.removeprefix("/api/catalog/"), data)
        if route not in {"/api/inspect", "/api/pick", "/api/pick-folder", "/api/pick-path"}:
            return self.json_response(404, {"error": "Not found."})
        if not self.server.work_lock.acquire(blocking=False):
            return self.json_response(409, {"error": "A file inspection is already running."})
        try:
            if route in {"/api/pick", "/api/pick-folder", "/api/pick-path"}:
                path = mac_pick(route == "/api/pick-folder")
                if path is None:
                    return self.json_response(200, {"cancelled": True})
            else:
                path = data.get("path")
            if route in {"/api/pick-folder", "/api/pick-path"}:
                return self.json_response(200, {"path": path})
            media = inspect_media(path)
            try:
                preview = self.server.previews.inspected(media)
            except (CatalogError, MediaError, OSError):
                preview = None
            return self.json_response(200, {"media": media, "preview": preview})
        except MediaError as err:
            return self.json_response(422, {"error": str(err)})
        finally:
            self.server.work_lock.release()


    def catalog_post(self, action, data):
        c = self.server.catalog
        try:
            if action.startswith("xml-"):
                result = self.server.relink.request(action[4:],data)
            elif action == "list":
                result = c.listing(data)
            elif action == "preview":
                result = self.server.previews.issue(c, data.get("id"))
            elif action == "history":
                result = c.scan_history(data.get("page", 0))
            elif action == "entry":
                result = c.get_file(data.get("id"))
            elif action == "add":
                if not self.server.work_lock.acquire(False):
                    return self.json_response(409, {"error":"A file inspection is running."})
                try:
                    result = c.add(data.get("path"))
                finally:
                    self.server.work_lock.release()
            elif action == "repair-report":
                result = c.repair_report()
            elif action == "queue":
                result = c.queue_status()
            elif action == "retry":
                result = c.retry(data.get("id"))
            elif action == "reconnect":
                result = c.reconnect(data.get("id"),data.get("path"),data.get("confirm"))
            elif action == "volumes":
                result = c.volumes()
            elif action == "refresh":
                result = c.refresh_volumes()
            elif action == "scan":
                result = c.scan_start(data.get("path"),data.get("mode","smart"),data.get("exclusions"),data.get("confirm_root"),data.get("confirm_deep"))
            elif action == "scan-status":
                result = c.scan_status()
            elif action in {"pause","resume","cancel"}:
                result = c.scan_control(action)
            elif action == "profiles":
                result = c.profiles()
            elif action == "profile-create":
                result = c.create_profile(data)
            elif action == "profile-assign":
                result = c.assign_profile(data.get("id"),data.get("profile_id"))
            else:
                return self.json_response(404, {"error":"Not found."})
            return self.json_response(200, {"result":result})
        except (CatalogError, MediaError) as err:
            return self.json_response(422, {"error":str(err)})
        except (OSError, sqlite3.Error, ValueError, TypeError):
            return self.json_response(422, {"error":"Catalog request failed. Check path, database and permissions."})


def main():
    parser = argparse.ArgumentParser(description="Editing DNA – local media catalog")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--database", type=Path, help="Local SQLite catalog file (use a dedicated folder)")
    args = parser.parse_args()
    try:
        server = LocalServer(args.port, database=args.database)
    except (OSError, OverflowError, sqlite3.Error, CatalogError) as err:
        parser.exit(1, f"Startup failed: {err}. Try another port with --port 8766.\n")
    print(f"Editing DNA {__version__}: {server.origin}\nStop: Ctrl+C", flush=True)
    if not server.status["ffprobe"]:
        print("FFprobe is missing. See README.md for installation.", flush=True)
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
