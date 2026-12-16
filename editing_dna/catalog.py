"""Persistent local media catalog. All source access is read-only."""
import json
import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from .media import MEDIA_EXTENSIONS, MediaError, inspect_media
from .volumes import identify

SCHEMA_VERSION = 1
PACKAGE_EXTENSIONS = {".fcpbundle", ".fcpxmld"}
XML_EXTENSIONS = {".xml", ".fcpxml"}
AUDIO_EXTENSIONS = {".wav", ".aif", ".aiff", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}
SKIP_DIRS = {"cache", "caches", "render files", "transcoded media", "proxy media",
             "optimized media", "original media", "__pycache__", "node_modules"}
SCHEMA = """
CREATE TABLE volumes (
 id TEXT PRIMARY KEY, identity_key TEXT UNIQUE NOT NULL, label TEXT NOT NULL,
 root TEXT NOT NULL, identity_type TEXT NOT NULL, filesystem TEXT NOT NULL,
 online INTEGER NOT NULL, last_scan TEXT, last_checked TEXT NOT NULL
);
CREATE TABLE files (
 id TEXT PRIMARY KEY, volume_id TEXT NOT NULL REFERENCES volumes(id),
 relative_path TEXT NOT NULL, name TEXT NOT NULL, kind TEXT NOT NULL,
 size_bytes INTEGER NOT NULL, mtime_ns INTEGER NOT NULL, metadata TEXT,
 probe_state TEXT NOT NULL, error TEXT, present INTEGER NOT NULL DEFAULT 1,
 indexed_at TEXT NOT NULL, UNIQUE(volume_id,relative_path)
);
CREATE INDEX files_kind ON files(kind);
CREATE INDEX files_volume ON files(volume_id,present);
CREATE TABLE scan_sources (
 id TEXT PRIMARY KEY, volume_id TEXT NOT NULL REFERENCES volumes(id),
 relative_path TEXT NOT NULL, last_scan TEXT, UNIQUE(volume_id,relative_path)
);
CREATE TABLE scan_runs (
 id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES scan_sources(id),
 started_at TEXT NOT NULL, finished_at TEXT, status TEXT NOT NULL,
 seen INTEGER DEFAULT 0, probed INTEGER DEFAULT 0, reused INTEGER DEFAULT 0,
 errors INTEGER DEFAULT 0, detail TEXT
);
CREATE TABLE scan_members (
 source_id TEXT NOT NULL REFERENCES scan_sources(id),
 file_id TEXT NOT NULL REFERENCES files(id), last_run TEXT NOT NULL REFERENCES scan_runs(id),
 PRIMARY KEY(source_id,file_id)
);
CREATE TABLE device_profiles (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, offset_seconds INTEGER,
 valid_from TEXT, valid_until TEXT, clock_basis TEXT NOT NULL,
 CHECK(clock_basis IN ('unknown','device','utc','local'))
);
CREATE TABLE file_devices (
 file_id TEXT PRIMARY KEY REFERENCES files(id), profile_id TEXT NOT NULL REFERENCES device_profiles(id)
);
-- Independent recording identity and variants: no automatic identity inference.
CREATE TABLE recordings (id TEXT PRIMARY KEY, label TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE media_variants (
 id TEXT PRIMARY KEY, recording_id TEXT NOT NULL REFERENCES recordings(id),
 file_id TEXT NOT NULL REFERENCES files(id),
 relation TEXT NOT NULL CHECK(relation IN ('original','conversion','backup','proxy','unknown')),
 UNIQUE(recording_id,file_id)
);
CREATE TABLE sessions (id TEXT PRIMARY KEY,label TEXT NOT NULL,created_at TEXT NOT NULL);
CREATE TABLE session_memberships (
 id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id),
 file_id TEXT NOT NULL REFERENCES files(id), role TEXT NOT NULL,
 source_start_num INTEGER, source_start_den INTEGER CHECK(source_start_den > 0),
 source_end_num INTEGER, source_end_den INTEGER CHECK(source_end_den > 0),
 offset_num INTEGER, offset_den INTEGER CHECK(offset_den > 0),
 status TEXT NOT NULL CHECK(status IN ('proposed','confirmed','rejected','review')),
 provenance TEXT NOT NULL, manual_lock INTEGER NOT NULL DEFAULT 0 CHECK(manual_lock IN (0,1)),
 created_at TEXT NOT NULL
);
CREATE INDEX membership_file ON session_memberships(file_id);
CREATE TABLE membership_history (
 id TEXT PRIMARY KEY, membership_id TEXT NOT NULL REFERENCES session_memberships(id),
 created_at TEXT NOT NULL, before_json TEXT, after_json TEXT NOT NULL, reason TEXT
);
CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT NOT NULL, initial_state_json TEXT NOT NULL);
CREATE TABLE project_versions (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
 parent_id TEXT REFERENCES project_versions(id), state_json TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE clips (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
 file_id TEXT NOT NULL REFERENCES files(id));
CREATE TABLE operations (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
 version_id TEXT NOT NULL REFERENCES project_versions(id), clip_id TEXT REFERENCES clips(id),
 sequence INTEGER NOT NULL, kind TEXT NOT NULL, payload_json TEXT NOT NULL,
 created_at TEXT NOT NULL, UNIQUE(project_id,sequence)
);
CREATE TRIGGER operation_no_update BEFORE UPDATE ON operations
 BEGIN SELECT RAISE(ABORT,'Operation log is append-only'); END;
CREATE TRIGGER operation_no_delete BEFORE DELETE ON operations
 BEGIN SELECT RAISE(ABORT,'Operation log is append-only'); END;
"""


class CatalogError(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def uid():
    return str(uuid.uuid4())


def default_database():
    if os.uname().sysname == "Darwin":
        return Path.home() / "Library/Application Support/Editing DNA/catalog.sqlite3"
    return Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share"))) / "editing-dna/catalog.sqlite3"


class Catalog:
    def __init__(self, path, volume_provider=identify, probe=inspect_media, fixtures=None):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        if not self.path.exists():
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        self.volume_provider = volume_provider
        self.probe = probe
        self.fixtures = Path(fixtures).resolve() if fixtures else None
        self.scan_lock = threading.Lock()
        self.job_lock = threading.Lock()
        self.job = None
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.worker = None
        self.migrate()
        with self.db() as db:
            db.execute("UPDATE scan_runs SET status='interrupted',finished_at=? WHERE status IN ('running','paused')", (now(),))

    @contextmanager
    def db(self):
        conn = sqlite3.connect(str(self.path), timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def migrate(self):
        with self.db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + f"\nPRAGMA user_version={SCHEMA_VERSION}; COMMIT;")
            elif version != SCHEMA_VERSION:
                raise CatalogError("This database uses an unsupported schema version. Do not overwrite it.")

    def path_for(self, value):
        if not isinstance(value, str) or not value.strip() or len(value) > 16384:
            raise CatalogError("Choose a valid absolute path.")
        try:
            p = Path(value).expanduser()
            if not p.is_absolute():
                raise CatalogError("Enter an absolute path.")
            p = p.resolve(strict=True)
            if self.fixtures and (p == self.fixtures or self.fixtures in p.parents):
                raise CatalogError("Synthetic samples stay separate from the archive.")
            if p == self.path or self.path.parent in p.parents:
                raise CatalogError("The application's data folder is not a media source.")
            return p
        except (ValueError, OSError, RuntimeError) as err:
            raise CatalogError("Path unavailable. Check the drive and permissions.") from err

    def volume_for(self, path):
        volume = self.volume_provider(path)
        root = Path(volume.root)
        relative = str(path.relative_to(root))
        with self.db() as db:
            row = db.execute("SELECT id FROM volumes WHERE identity_key=?", (volume.key,)).fetchone()
            ident = row["id"] if row else uid()
            db.execute("UPDATE volumes SET online=0 WHERE root=? AND identity_key<>?", (str(root), volume.key))
            db.execute("""INSERT INTO volumes VALUES(?,?,?,?,?,?,1,NULL,?)
                ON CONFLICT(identity_key) DO UPDATE SET root=excluded.root,label=excluded.label,
                filesystem=excluded.filesystem,online=1,last_checked=excluded.last_checked""",
                       (ident, volume.key, volume.name, str(root), volume.identity_type, volume.filesystem, now()))
        return ident, root, relative

    def refresh_volumes(self):
        with self.db() as db:
            rows = db.execute("SELECT * FROM volumes").fetchall()
        for row in rows:
            root = Path(row["root"])
            online = False
            try:
                current = self.volume_provider(root)
                online = (current.key == row["identity_key"] and Path(current.root) == root)
            except (OSError, ValueError, RuntimeError):
                pass
            with self.db() as db:
                db.execute("UPDATE volumes SET online=?,last_checked=? WHERE id=?", (int(online), now(), row["id"]))
        return self.volumes()

    def volumes(self):
        with self.db() as db:
            rows = [dict(x) for x in db.execute("""SELECT v.*,(SELECT COUNT(*) FROM files f WHERE f.volume_id=v.id) AS file_count
                          FROM volumes v ORDER BY label,root""")]
            for row in rows:
                row["sources"] = [dict(x) for x in db.execute("SELECT * FROM scan_sources WHERE volume_id=? ORDER BY relative_path", (row["id"],))]
                for source in row["sources"]:
                    last = db.execute("SELECT status,seen,probed,reused,errors,detail FROM scan_runs WHERE source_id=? ORDER BY started_at DESC LIMIT 1",(source["id"],)).fetchone()
                    source["latest_run"] = dict(last) if last else None
                row.pop("identity_key", None)
        return rows

    @staticmethod
    def kind_for(path):
        ext = path.suffix.lower()
        backup = any("final cut pro backups" == part.lower() for part in path.parts)
        if ext in PACKAGE_EXTENSIONS:
            return "fcp_backup" if backup else ("fcp_library" if ext == ".fcpbundle" else "fcpxml_package")
        if ext in XML_EXTENSIONS:
            return "fcp_backup" if backup else ("fcpxml" if ext == ".fcpxml" else "xml")
        if ext in AUDIO_EXTENSIONS:
            return "audio"
        name = path.name.lower().replace("_", " ").replace("-", " ")
        if "screen recording" in name or "screenrecording" in name or "screen capture" in name:
            return "screen_candidate"
        return "video"

    def record(self, path, volume_id, root, source_id=None, run_id=None):
        rel = str(path.relative_to(root))
        st = path.stat()
        kind = self.kind_for(path)
        with self.db() as db:
            existing = db.execute("SELECT * FROM files WHERE volume_id=? AND relative_path=?", (volume_id, rel)).fetchone()
        unchanged = bool(existing and existing["size_bytes"] == st.st_size and existing["mtime_ns"] == st.st_mtime_ns and existing["probe_state"] != "error")
        error = None
        metadata = None
        if unchanged:
            ident, state, encoded, kind = existing["id"], existing["probe_state"], existing["metadata"], existing["kind"]
        else:
            ident = existing["id"] if existing else uid()
            state = "cataloged"
            if path.suffix.lower() in MEDIA_EXTENSIONS and path.is_file():
                try:
                    metadata = self.probe(str(path))
                    metadata.pop("path", None)  # reconstruct using current mount
                    if not metadata["has_video"]:
                        kind = "audio"
                    state = "ready"
                    end = path.stat()
                    if (end.st_size, end.st_mtime_ns) != (st.st_size, st.st_mtime_ns):
                        raise MediaError("File changed during inspection; scan it again.")
                except MediaError as err:
                    state, error, metadata = "error", str(err), None
            encoded = json.dumps(metadata, ensure_ascii=False) if metadata else None
        with self.db() as db:
            db.execute("""INSERT INTO files VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
              ON CONFLICT(volume_id,relative_path) DO UPDATE SET name=excluded.name,kind=excluded.kind,
              size_bytes=excluded.size_bytes,mtime_ns=excluded.mtime_ns,metadata=excluded.metadata,
              probe_state=excluded.probe_state,error=excluded.error,present=1,indexed_at=excluded.indexed_at""",
              (ident, volume_id, rel, path.name, kind, st.st_size, st.st_mtime_ns, encoded, state, error, 1, now()))
            if source_id:
                db.execute("""INSERT INTO scan_members VALUES(?,?,?) ON CONFLICT(source_id,file_id)
                              DO UPDATE SET last_run=excluded.last_run""", (source_id, ident, run_id))
        return ident, unchanged, state == "error"

    def add(self, value):
        if not self.scan_lock.acquire(False):
            raise CatalogError("A scan is running. Pause or cancel it before adding files.")
        try:
            path = self.path_for(value)
            ext = path.suffix.lower()
            if not ((path.is_file() and ext in MEDIA_EXTENSIONS | XML_EXTENSIONS) or (path.is_dir() and ext in PACKAGE_EXTENSIONS)):
                raise CatalogError("Choose a supported media, XML or Final Cut package.")
            volume_id, root, _ = self.volume_for(path)
            ident, _, _ = self.record(path, volume_id, root)
            return self.get_file(ident)
        finally:
            self.scan_lock.release()

    def paths(self, root, device, errors):
        if root.suffix.lower() in PACKAGE_EXTENSIONS:
            yield root
            return
        stack = [root]
        while stack and not self.stop_event.is_set():
            folder = stack.pop()
            try:
                with os.scandir(folder) as entries:
                    for entry in entries:
                        if self.stop_event.is_set():
                            return
                        self.wait_pause()
                        p = Path(entry.path)
                        try:
                            if entry.is_symlink() or entry.stat(follow_symlinks=False).st_dev != device:
                                continue
                            if self.fixtures and (p == self.fixtures or self.fixtures in p.parents):
                                continue
                            if p == self.path.parent or self.path.parent in p.parents:
                                continue
                            ext = p.suffix.lower()
                            if entry.is_dir(follow_symlinks=False):
                                if ext in PACKAGE_EXTENSIONS:
                                    yield p
                                elif not entry.name.startswith(".") and entry.name.lower() not in SKIP_DIRS:
                                    stack.append(p)
                            elif entry.is_file(follow_symlinks=False) and ext in MEDIA_EXTENSIONS | XML_EXTENSIONS:
                                yield p
                        except OSError:
                            errors[0] += 1
            except OSError:
                errors[0] += 1

    def wait_pause(self):
        while self.pause_event.is_set() and not self.stop_event.wait(.2):
            pass

    def scan_start(self, value):
        if not self.scan_lock.acquire(False):
            raise CatalogError("A scan is already running.")
        try:
            path = self.path_for(value)
            if not path.is_dir():
                raise CatalogError("Choose a folder or volume to scan.")
            if any(parent.suffix.lower() in PACKAGE_EXTENSIONS for parent in path.parents):
                raise CatalogError("Package contents are not scanned in this version. Select the package itself.")
            vid, root, rel = self.volume_for(path)
            with self.db() as db:
                row = db.execute("SELECT id FROM scan_sources WHERE volume_id=? AND relative_path=?", (vid,rel)).fetchone()
                sid = row["id"] if row else uid()
                db.execute("INSERT OR IGNORE INTO scan_sources VALUES(?,?,?,NULL)", (sid,vid,rel))
                rid = uid()
                db.execute("INSERT INTO scan_runs(id,source_id,started_at,status) VALUES(?,?,?,?)",(rid,sid,now(),"running"))
            self.stop_event.clear()
            self.pause_event.clear()
            with self.job_lock:
                self.job = {"id":rid,"status":"running","path":str(path),"seen":0,"probed":0,"reused":0,"errors":0,"detail":""}
            self.worker = threading.Thread(target=self.scan_work,args=(path,vid,root,sid,rid),daemon=True)
            self.worker.start()
            return self.scan_status()
        except BaseException:
            self.scan_lock.release()
            raise

    def scan_status(self):
        with self.job_lock:
            return dict(self.job) if self.job else None

    def scan_control(self, action):
        with self.job_lock:
            if not self.job or self.job["status"] not in {"running","paused","cancelling"}:
                return dict(self.job) if self.job else None
            if action == "pause" and self.job["status"] == "running":
                self.pause_event.set()
                self.job["status"]="paused"
            elif action == "resume" and self.job["status"] == "paused":
                self.pause_event.clear()
                self.job["status"]="running"
            elif action == "cancel":
                self.stop_event.set()
                self.pause_event.clear()
                self.job["status"]="cancelling"
            return dict(self.job)

    def scan_work(self, path, vid, root, sid, rid):
        errors = [0]
        status = "completed"
        detail = ""
        try:
            device = path.stat().st_dev
            for p in self.paths(path,device,errors):
                self.wait_pause()
                if self.stop_event.is_set():
                    break
                try:
                    if p.is_symlink() or p.stat().st_dev != device:
                        continue
                    _, reused, failed = self.record(p,vid,root,sid,rid)
                    with self.job_lock:
                        self.job["seen"] += 1
                        self.job["reused" if reused else "probed"] += 1
                        self.job["errors"] += int(failed)
                except (OSError,ValueError,CatalogError):
                    errors[0] += 1
            if self.stop_event.is_set():
                status = "cancelled"
            elif errors[0] or not path.is_dir() or self.volume_provider(root).key != self.volume_key(vid):
                status = "partial"
                detail = "Some entries or the source were unavailable. Previous records were retained."
            else:
                with self.db() as db:
                    db.execute("""UPDATE files SET present=0 WHERE id IN (SELECT file_id FROM scan_members
                                  WHERE source_id=? AND last_run<>?)""",(sid,rid))
                    db.execute("UPDATE scan_sources SET last_scan=? WHERE id=?", (now(),sid))
                    db.execute("UPDATE volumes SET last_scan=? WHERE id=?", (now(),vid))
        except Exception:
            status = "partial"
            detail = "Scan interrupted. Previously indexed files remain available; retry the scan."
        finally:
            try:
                with self.job_lock:
                    self.job["errors"] += errors[0]
                    job = dict(self.job)
                with self.db() as db:
                    db.execute("""UPDATE scan_runs SET status=?,finished_at=?,seen=?,probed=?,reused=?,errors=?,detail=?
                                  WHERE id=?""",(status,now(),job["seen"],job["probed"],job["reused"],job["errors"],detail,rid))
                self.refresh_volumes()
            finally:
                self.scan_lock.release()
                with self.job_lock:
                    if self.job and self.job["id"] == rid:
                        self.job["status"],self.job["detail"] = status,detail

    def volume_key(self, vid):
        with self.db() as db:
            return db.execute("SELECT identity_key FROM volumes WHERE id=?",(vid,)).fetchone()[0]

    def close(self):
        self.stop_event.set()
        self.pause_event.clear()
        if self.worker and self.worker.is_alive():
            self.worker.join(timeout=40)

    def format_row(self,row):
        row = dict(row)
        row["path"] = str(Path(row.pop("root")) / row["relative_path"])
        row["availability"] = "offline" if not row.pop("online") else ("online" if row["present"] else "missing")
        encoded = row.pop("metadata")
        data = json.loads(encoded) if encoded else None
        if data:
            data["path"] = row["path"]
        row["media"] = data
        return row

    def get_file(self, ident):
        with self.db() as db:
            row = db.execute("""SELECT f.*,v.root,v.online,v.label AS volume_label,fd.profile_id FROM files f
                JOIN volumes v ON f.volume_id=v.id LEFT JOIN file_devices fd ON fd.file_id=f.id WHERE f.id=?""",(ident,)).fetchone()
            if not row:
                raise CatalogError("Archive entry not found.")
            result=self.format_row(row)
            profile=db.execute("SELECT * FROM device_profiles WHERE id=?",(result["profile_id"],)).fetchone()
        if result["media"]:
            raw_times = result["media"]["times"]
            # WAV/BWF commonly stores a date and time as separate container tags.
            # Add an explicitly derived value for manual corrections; retain both originals.
            raw_by_source = {t["source"]:t["value"] for t in raw_times}
            date = raw_by_source.get("Container: origination_date") or raw_by_source.get("Container: date")
            clock = raw_by_source.get("Container: origination_time") or raw_by_source.get("Container: creation_time")
            if isinstance(date,str) and isinstance(clock,str):
                try:
                    datetime.strptime(date,"%Y-%m-%d")
                    datetime.strptime(clock,"%H:%M:%S")
                    raw_times = raw_times + [{"source":"Container: derived date + time (timezone unknown)","value":date+"T"+clock}]
                except ValueError:
                    pass
            result["media"]["times"] = [self.correct_time(t,profile) for t in raw_times]
        return result

    @staticmethod
    def correct_time(t,profile):
        t=dict(t)
        t["timezone_status"]="unknown"
        if t["source"].startswith("Filesystem"):
            t["timezone_status"]="utc"
            return t
        try:
            parsed=datetime.fromisoformat(t["value"].replace("Z","+00:00"))
            if "T" not in t["value"] and " " not in t["value"]:
                return t
            t["timezone_status"]="explicit-offset" if parsed.tzinfo else "unknown"
            if profile and profile["offset_seconds"] is not None:
                day=parsed.date().isoformat()
                if (not profile["valid_from"] or day>=profile["valid_from"]) and (not profile["valid_until"] or day<=profile["valid_until"]):
                    t["corrected_value"]=(parsed+timedelta(seconds=profile["offset_seconds"])).isoformat()
                    t["correction_basis"]=profile["clock_basis"]
        except (ValueError,TypeError,AttributeError,OverflowError):
            pass
        return t

    def listing(self, filters):
        clauses, params = [], []
        q = str(filters.get("q",""))[:300].strip()
        if q:
            clauses.append("(instr(lower(f.name),lower(?))>0 OR instr(lower(f.relative_path),lower(?))>0)")
            params += [q,q]
        for key,col in (("kind","f.kind"),("volume","f.volume_id"),("probe_state","f.probe_state")):
            if filters.get(key):
                clauses.append(col+"=?")
                params.append(str(filters[key]))
        availability=filters.get("availability")
        if availability in {"online","offline","missing"}:
            clauses.append({"online":"v.online=1 AND f.present=1","offline":"v.online=0","missing":"v.online=1 AND f.present=0"}[availability])
        # Recording time is not guaranteed. Date filter explicitly uses modification time, UTC.
        for key,operator in (("from_date",">="),("until_date","<")):
            if filters.get(key):
                try:
                    date=datetime.fromisoformat(str(filters[key])).replace(tzinfo=timezone.utc)
                    if key=="until_date": date+=timedelta(days=1)
                    params.append(int(date.timestamp()*1e9))
                    clauses.append("f.mtime_ns"+operator+"?")
                except (ValueError,OverflowError):
                    raise CatalogError("Invalid date filter.")
        where=" WHERE "+" AND ".join(clauses) if clauses else ""
        try:
            page=max(0,min(100000,int(filters.get("page",0))))
        except (ValueError,TypeError):
            raise CatalogError("Invalid page.")
        with self.db() as db:
            total=db.execute("SELECT COUNT(*) FROM files f JOIN volumes v ON f.volume_id=v.id"+where,params).fetchone()[0]
            rows=db.execute("""SELECT f.id,f.name,f.kind,f.size_bytes,f.mtime_ns,f.probe_state,f.error,f.present,
                     f.volume_id,f.relative_path,v.root,v.label AS volume_label,v.online,
                     f.metadata
                     FROM files f JOIN volumes v ON f.volume_id=v.id"""+where+
                     " ORDER BY f.name COLLATE NOCASE,f.id LIMIT 100 OFFSET ?",params+[page*100]).fetchall()
        items=[]
        for row in rows:
            row=dict(row)
            encoded = row.pop("metadata")
            row["duration"] = json.loads(encoded).get("format", {}).get("duration") if encoded else None
            row["path"]=str(Path(row.pop("root"))/row["relative_path"])
            row["availability"]="offline" if not row.pop("online") else ("online" if row["present"] else "missing")
            items.append(row)
        return {"items":items,"total":total,"page":page}

    def profiles(self):
        with self.db() as db:
            return [dict(row) for row in db.execute("SELECT * FROM device_profiles ORDER BY name,valid_from")]

    def create_profile(self,data):
        label=data.get("name")
        if not isinstance(label,str) or not label.strip() or len(label)>120:
            raise CatalogError("Enter a device profile name.")
        offset=data.get("offset_seconds")
        if offset is not None and (type(offset) is not int or abs(offset)>86400):
            raise CatalogError("Correction must be whole seconds within ±24 hours, or unknown.")
        dates=[]
        for key in ("valid_from","valid_until"):
            value=data.get(key) or None
            if value:
                try:
                    value=datetime.strptime(value,"%Y-%m-%d").date().isoformat()
                except (ValueError,TypeError):
                    raise CatalogError("Use valid dates.")
            dates.append(value)
        if all(dates) and dates[0]>dates[1]:
            raise CatalogError("End date is earlier than start date.")
        basis=data.get("clock_basis","unknown")
        if basis not in {"unknown","device","utc","local"}:
            raise CatalogError("Unknown clock basis.")
        with self.db() as db:
            db.execute("INSERT INTO device_profiles VALUES(?,?,?,?,?,?)",(uid(),label.strip(),offset,*dates,basis))
        return self.profiles()

    def assign_profile(self,file_id,profile_id):
        with self.db() as db:
            if not db.execute("SELECT 1 FROM files WHERE id=?",(file_id,)).fetchone():
                raise CatalogError("Archive entry not found.")
            if profile_id:
                if not db.execute("SELECT 1 FROM device_profiles WHERE id=?",(profile_id,)).fetchone():
                    raise CatalogError("Device profile not found.")
                db.execute("INSERT INTO file_devices VALUES(?,?) ON CONFLICT(file_id) DO UPDATE SET profile_id=excluded.profile_id",(file_id,profile_id))
            else:
                db.execute("DELETE FROM file_devices WHERE file_id=?",(file_id,))
        return self.get_file(file_id)
