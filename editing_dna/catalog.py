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
from .volumes import identify, canonical_path, mounted_volumes
from .migration import V2, V2_HISTORY, backup_database, merge_file

SCHEMA_VERSION = 2
PACKAGE_EXTENSIONS = {".fcpbundle", ".fcpxmld"}
XML_EXTENSIONS = {".xml", ".fcpxml"}
AUDIO_EXTENSIONS = {".wav", ".aif", ".aiff", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}
SMART_SKIP = {"library", "system", "applications", "private", "usr", "bin", "sbin", "dev", "cores", "opt", "var", "messages", "mail", "containers", "group containers", "application support", "photos library.photoslibrary"}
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
    def __init__(self, path, volume_provider=identify, probe=inspect_media, fixtures=None,
                 discover=mounted_volumes, normalize=canonical_path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        if not self.path.exists():
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        self.volume_provider = volume_provider
        self.discover = discover
        self.normalize = normalize
        self.refresh_lock = threading.Lock()
        self.maintenance_stop = threading.Event()
        self.maintenance_worker = None
        self.probe = probe
        self.fixtures = Path(fixtures).resolve() if fixtures else None
        if self.fixtures and self.fixtures.exists():
            self.fixtures = self.normalize(self.fixtures)
        self.data_folder = self.normalize(self.path.parent)
        self.scan_lock = threading.Lock()
        self.job_lock = threading.Lock()
        self.job = None
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.worker = None
        self.migrate()
        self.repair_aliases()
        with self.db() as db:
            db.execute("UPDATE scan_runs SET status='interrupted',finished_at=? WHERE status IN ('running','paused','cancelling')", (now(),))
            db.execute("UPDATE pending_actions SET status='queued' WHERE status='running'")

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
                db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + V2 + f"\nPRAGMA user_version={SCHEMA_VERSION}; COMMIT;")
            elif version == 1:
                backup_database(db,self.path)
                db.executescript("BEGIN IMMEDIATE;\n"+V2+f"\nPRAGMA user_version={SCHEMA_VERSION}; COMMIT;")
            elif version != SCHEMA_VERSION:
                raise CatalogError("This database uses an unsupported schema version. Do not overwrite it.")
            db.executescript("BEGIN IMMEDIATE;\n"+V2_HISTORY+"\nCOMMIT;")

    def path_for(self, value):
        if not isinstance(value, str) or not value.strip() or len(value) > 16384:
            raise CatalogError("Choose a valid absolute path.")
        try:
            p = Path(value).expanduser()
            if not p.is_absolute():
                raise CatalogError("Enter an absolute path.")
            p = self.normalize(p)
            if self.fixtures and (p == self.fixtures or self.fixtures in p.parents):
                raise CatalogError("Synthetic samples stay separate from the archive.")
            if p == self.path or p == self.data_folder or self.data_folder in p.parents:
                raise CatalogError("The application's data folder is not a media source.")
            return p
        except (ValueError, OSError, RuntimeError) as err:
            raise CatalogError("Path unavailable. Check the drive and permissions.") from err

    def volume_for(self, path):
        volume = self.volume_provider(path)
        root = Path(volume.root)
        relative = str(path.relative_to(root))
        with self.db() as db:
            existing = db.execute("SELECT * FROM volumes WHERE identity_key=?", (volume.key,)).fetchone()
            if existing and existing["root"]!=str(root):
                try:
                    other=self.volume_provider(Path(existing["root"]))
                    if other.key==volume.key and Path(other.root)!=root:
                        raise CatalogError("Two mounted volumes report the same identity; no automatic merge.")
                except (OSError,ValueError,RuntimeError):
                    pass
            row = existing
            if not row:
                matches = [r for key in volume.legacy_keys for r in
                           db.execute("SELECT id FROM volumes WHERE identity_key=?", (key,))]
                if len({r["id"] for r in matches}) == 1:
                    row = matches[0]
                    db.execute("UPDATE volumes SET identity_key=?,identity_type=? WHERE id=?",
                               (volume.key,volume.identity_type,row["id"]))
            ident = row["id"] if row else uid()
            db.execute("DELETE FROM volume_aliases WHERE old_id=?",(ident,))
            db.execute("UPDATE volumes SET online=0 WHERE root=? AND identity_key<>?", (str(root), volume.key))
            db.execute("""INSERT INTO volumes VALUES(?,?,?,?,?,?,1,NULL,?)
                ON CONFLICT(identity_key) DO UPDATE SET root=excluded.root,label=excluded.label,
                identity_type=excluded.identity_type,filesystem=excluded.filesystem,online=1,last_checked=excluded.last_checked""",
                       (ident, volume.key, volume.name, str(root), volume.identity_type, volume.filesystem, now()))
            self.save_location(db, ident, volume)
        return ident, root, relative

    @staticmethod
    def save_location(db, ident, volume):
        location = volume.location if volume.location in {"internal","external"} else "unknown"
        db.execute("INSERT INTO volume_locations VALUES(?,?) ON CONFLICT(volume_id) DO UPDATE SET location=excluded.location",
                   (ident,location))

    def refresh_volumes(self):
        # Serialize refreshes. Do not recatalog disk contents.
        with self.refresh_lock:
            with self.db() as db:
                rows = db.execute("SELECT * FROM volumes WHERE id NOT IN (SELECT old_id FROM volume_aliases)").fetchall()
            candidates = self.discover() if rows else []
            by_root = {str(v.root):v for v in candidates}
            for row in rows:
                root = Path(row["root"])
                if str(root) not in by_root:
                    try:
                        current = self.volume_provider(root)
                        if Path(current.root) == root:
                            by_root[str(root)]=current
                    except (OSError, ValueError, RuntimeError):
                        pass
            for row in rows:
                matches=[v for v in by_root.values() if row["identity_key"] in (v.key,*v.legacy_keys)]
                # Ambiguous cloned UUIDs are not silently attached.
                match = matches[0] if len(matches)==1 else None
                with self.db() as db:
                    if match and not db.execute("SELECT 1 FROM volumes WHERE identity_key=? AND id<>?",(match.key,row["id"])).fetchone():
                        db.execute("""UPDATE volumes SET root=?,label=?,identity_key=?,identity_type=?,filesystem=?,online=1,last_checked=? WHERE id=?""",
                                   (str(match.root),match.name,match.key,match.identity_type,match.filesystem,now(),row["id"]))
                        self.save_location(db,row["id"],match)
                    else:
                        db.execute("UPDATE volumes SET online=0,last_checked=? WHERE id=?",(now(),row["id"]))
        return self.volumes()

    def repair_aliases(self):
        """Consolidate only live, stat-proven alternate paths; leave unresolved data intact."""
        with self.db() as db:
            rows = db.execute("""SELECT f.*,v.root FROM files f JOIN volumes v ON f.volume_id=v.id
                              WHERE v.root NOT LIKE '/Volumes/%' AND v.root NOT LIKE '/System/Volumes/Data%'""").fetchall()
        targets = {}
        migrated_volumes={}
        moved=merged=unresolved=0
        for row in rows:
            old=Path(row["root"])/row["relative_path"]
            try:
                new=self.normalize(old)
                if old==new or not os.path.samefile(old,new):
                    continue
                st=new.stat()
                if (st.st_size,st.st_mtime_ns)!=(row["size_bytes"],row["mtime_ns"]):
                    unresolved+=1
                    continue
                cache_key=(row["volume_id"],st.st_dev)
                if cache_key not in targets:
                    targets[cache_key]=self.volume_for(new)[:2]
                vid,root=targets[cache_key]
                rel=str(new.relative_to(root))
                with self.db() as db:
                    current=db.execute("SELECT * FROM files WHERE id=?",(row["id"],)).fetchone()
                    if not current:
                        continue
                    target=db.execute("SELECT * FROM files WHERE volume_id=? AND relative_path=?",(vid,rel)).fetchone()
                    if target and target["id"]!=current["id"]:
                        if (target["size_bytes"],target["mtime_ns"])!=(st.st_size,st.st_mtime_ns):
                            unresolved+=1
                        elif merge_file(db,target,current,old,now()):
                            merged+=1
                            migrated_volumes.setdefault(current["volume_id"],set()).add(vid)
                        else:
                            unresolved+=1
                    elif current["volume_id"]!=vid or current["relative_path"]!=rel:
                        db.execute("UPDATE files SET volume_id=?,relative_path=?,name=? WHERE id=?",(vid,rel,new.name,current["id"]))
                        moved+=1
                        migrated_volumes.setdefault(current["volume_id"],set()).add(vid)
            except (OSError,ValueError,RuntimeError,CatalogError):
                continue
        if moved or merged or unresolved:
            with self.db() as db:
                for old,targets_for_old in migrated_volumes.items():
                    if len(targets_for_old)!=1:
                        continue
                    target=next(iter(targets_for_old))
                    if old!=target and not db.execute("SELECT 1 FROM files WHERE volume_id=?",(old,)).fetchone():
                        db.execute("INSERT OR REPLACE INTO volume_aliases VALUES(?,?,?)",(old,target,now()))
                        db.execute("UPDATE volumes SET online=0 WHERE id=?",(old,))
                db.execute("INSERT INTO repair_events VALUES(?,?,?)",(uid(),now(),f"APFS alias repair: {moved} normalized, {merged} merged, {unresolved} unresolved. Original scan history retained."))

    def reconnect(self, ident, value, confirm=False):
        if confirm is not True:
            raise CatalogError("Confirm that this is the same physical drive, not a backup or copy.")
        if not self.scan_lock.acquire(False):
            raise CatalogError("Wait until the current scan finishes.")
        try:
            path=self.path_for(value)
            v=self.volume_provider(path)
            if path!=v.root:
                raise CatalogError("Select the root of the reconnected drive.")
            with self.db() as db:
                old=db.execute("SELECT * FROM volumes WHERE id=?",(ident,)).fetchone()
                if not old or old["online"] or old["identity_type"]!="fallback" or db.execute("SELECT 1 FROM volume_aliases WHERE old_id=?",(ident,)).fetchone():
                    raise CatalogError("Only offline volumes with a weak identity can be manually reconnected.")
                if db.execute("SELECT 1 FROM volumes WHERE identity_key=? AND id<>?",(v.key,ident)).fetchone():
                    raise CatalogError("This drive already has a separate catalog. No entries were merged.")
                rows=db.execute("SELECT * FROM files WHERE volume_id=? AND present=1 AND probe_state='ready' ORDER BY relative_path LIMIT 12",(ident,)).fetchall()
                if not rows:
                    raise CatalogError("No previous media metadata available to validate this drive.")
                for row in rows:
                    candidate=path/row["relative_path"]
                    try:
                        stat=candidate.stat()
                        if candidate.is_symlink() or (stat.st_size,stat.st_mtime_ns)!=(row["size_bytes"],row["mtime_ns"]):
                            raise OSError()
                    except OSError:
                        raise CatalogError("Sample paths or file metadata do not match. No catalog changes made.")
                db.execute("UPDATE volumes SET identity_key=?,root=?,label=?,identity_type=?,filesystem=?,online=1,last_checked=? WHERE id=?",
                           (v.key,str(v.root),v.name,v.identity_type,v.filesystem,now(),ident))
                self.save_location(db,ident,v)
                db.execute("INSERT INTO repair_events VALUES(?,?,?)",(uid(),now(),f"Manual drive reconnection; {len(rows)} unchanged sample file(s) verified by size and modification time."))
            return self.volumes()
        finally:
            self.scan_lock.release()

    def repair_report(self):
        with self.db() as db:
            return [dict(row) for row in db.execute("SELECT * FROM repair_events ORDER BY created_at DESC LIMIT 10")]

    def volumes(self):
        with self.db() as db:
            rows = [dict(x) for x in db.execute("""SELECT v.*,(SELECT COUNT(*) FROM files f WHERE f.volume_id=v.id) AS file_count
                          FROM volumes v ORDER BY label,root""")]
            for row in rows:
                row["sources"] = [dict(x) for x in db.execute("SELECT * FROM scan_sources WHERE volume_id=? ORDER BY relative_path", (row["id"],))]
                for source in row["sources"]:
                    source["exclusions"]=json.loads(source["exclusions"])
                    last = db.execute("SELECT status,seen,probed,reused,errors,detail FROM scan_runs WHERE source_id=? ORDER BY started_at DESC LIMIT 1",(source["id"],)).fetchone()
                    source["latest_run"] = dict(last) if last else None
                row["historical_alias"]=bool(db.execute("SELECT 1 FROM volume_aliases WHERE old_id=?",(row["id"],)).fetchone())
                row["location"]=(db.execute("SELECT location FROM volume_locations WHERE volume_id=?",(row["id"],)).fetchone() or ["unknown"])[0]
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

    def record(self, path, volume_id, root, source_id=None, run_id=None, force=False):
        rel = str(path.relative_to(root))
        st = path.stat()
        kind = self.kind_for(path)
        with self.db() as db:
            existing = db.execute("SELECT * FROM files WHERE volume_id=? AND relative_path=?", (volume_id, rel)).fetchone()
        unchanged = bool(not force and existing and existing["size_bytes"] == st.st_size and existing["mtime_ns"] == st.st_mtime_ns and existing["probe_state"] != "error")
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
                # Counts committed with the entry survive an interrupted scan.
                db.execute("UPDATE scan_run_details SET added=added+?,updated=updated+? WHERE run_id=?",
                           (int(existing is None),int(existing is not None and not unchanged),run_id))
                db.execute("UPDATE scan_runs SET seen=seen+1,probed=probed+?,reused=reused+?,errors=errors+? WHERE id=?",
                           (int(not unchanged),int(unchanged),int(state=="error"),run_id))
        return ident, unchanged, state == "error"

    def validate_file(self,value):
        path=self.path_for(value)
        ext=path.suffix.lower()
        if not ((path.is_file() and ext in MEDIA_EXTENSIONS | XML_EXTENSIONS) or (path.is_dir() and ext in PACKAGE_EXTENSIONS)):
            raise CatalogError("Choose a supported media, XML or Final Cut package.")
        return path

    def queue_action(self, action, path, key, file_id=None):
        with self.db() as db:
            row=db.execute("SELECT id FROM pending_actions WHERE action=? AND path=? AND volume_key=? AND status IN ('queued','running')",
                           (action,str(path),key)).fetchone()
            ident=row[0] if row else uid()
            if not row:
                db.execute("INSERT INTO pending_actions(id,action,path,file_id,volume_key,status,created_at) VALUES(?,?,?,?,?,'queued',?)",
                           (ident,action,str(path),file_id,key,now()))
        return {"queued":True,"queue_id":ident,"path":str(path)}

    def add(self,value):
        path=self.validate_file(value)
        if not self.scan_lock.acquire(False):
            return self.queue_action("add",path,self.volume_provider(path).key)
        try:
            vid,root,_=self.volume_for(path)
            ident,_,_=self.record(path,vid,root)
            return self.get_file(ident)
        finally:
            self.scan_lock.release()

    def retry(self,ident):
        entry=self.get_file(ident)
        if entry["availability"]!="online":
            raise CatalogError("Reconnect the original drive before retrying.")
        path=self.validate_file(entry["path"])
        v=self.volume_provider(path)
        if self.volume_key(entry["volume_id"]) not in (v.key,*v.legacy_keys):
            raise CatalogError("The mounted drive does not match the catalog identity.")
        key=v.key
        if not self.scan_lock.acquire(False):
            return self.queue_action("retry",path,key,entry["id"])
        try:
            new,_,_=self.record(path,entry["volume_id"],v.root,force=True)
            return self.get_file(new)
        finally:
            self.scan_lock.release()

    def queue_status(self):
        with self.db() as db:
            rows=[dict(x) for x in db.execute("SELECT id,action,path,status,result_id,error FROM pending_actions ORDER BY created_at DESC LIMIT 25")]
            count=db.execute("SELECT COUNT(*) FROM pending_actions WHERE status IN ('queued','running')").fetchone()[0]
        return {"count":count,"items":rows}

    def drain_queue(self):
        # Do not contend with foreground additions when there is no queued work.
        with self.db() as db:
            if not db.execute("SELECT 1 FROM pending_actions WHERE status='queued' LIMIT 1").fetchone():
                return
        if not self.scan_lock.acquire(False):
            return
        try:
            while not self.maintenance_stop.is_set():
                with self.db() as db:
                    row=db.execute("SELECT * FROM pending_actions WHERE status='queued' ORDER BY created_at LIMIT 1").fetchone()
                    if not row:
                        break
                    db.execute("UPDATE pending_actions SET status='running' WHERE id=?",(row["id"],))
                status,error,result="done",None,None
                try:
                    path=self.validate_file(row["path"])
                    v=self.volume_provider(path)
                    if row["volume_key"] not in (v.key,*v.legacy_keys):
                        raise CatalogError("Source drive changed or disconnected.")
                    if row["action"]=="retry":
                        entry=self.get_file(row["file_id"])
                        if self.volume_key(entry["volume_id"]) not in (v.key,*v.legacy_keys):
                            raise CatalogError("Original drive identity changed.")
                        vid=entry["volume_id"]
                    else:
                        vid,_,_=self.volume_for(path)
                    result,_,failed=self.record(path,vid,v.root,force=row["action"]=="retry")
                    if failed:
                        status,error="failed",self.get_file(result)["error"]
                except (CatalogError,MediaError,OSError,ValueError,sqlite3.Error) as err:
                    status,error="failed",str(err)[:1600]
                with self.db() as db:
                    db.execute("UPDATE pending_actions SET status=?,error=?,result_id=?,finished_at=? WHERE id=?",
                               (status,error,result,now(),row["id"]))
        finally:
            self.scan_lock.release()

    def start_maintenance(self, interval=15):
        if self.maintenance_worker and self.maintenance_worker.is_alive():
            return
        def loop():
            while not self.maintenance_stop.is_set():
                try:
                    self.refresh_volumes()
                    self.drain_queue()
                except (OSError,sqlite3.Error,ValueError):
                    pass
                self.maintenance_stop.wait(interval)
        self.maintenance_worker=threading.Thread(target=loop,daemon=True)
        self.maintenance_worker.start()

    def paths(self, root, device, errors, mode="smart", exclusions=()):
        if root.suffix.lower() in PACKAGE_EXTENSIONS:
            yield root
            return
        stack=[root]
        def excluded(p):
            return any(p==x or x in p.parents for x in exclusions)
        while stack and not self.stop_event.is_set():
            folder=stack.pop()
            try:
                with os.scandir(folder) as entries:
                    for entry in entries:
                        if self.stop_event.is_set():
                            return
                        self.wait_pause()
                        p=Path(entry.path)
                        try:
                            if entry.is_symlink() or entry.stat(follow_symlinks=False).st_dev!=device or excluded(p):
                                continue
                            if self.fixtures and (p==self.fixtures or self.fixtures in p.parents):
                                continue
                            if p==self.data_folder or self.data_folder in p.parents:
                                continue
                            ext=p.suffix.lower()
                            if entry.is_dir(follow_symlinks=False):
                                name=entry.name.lower()
                                if ext in PACKAGE_EXTENSIONS:
                                    yield p
                                elif name in SKIP_DIRS or (mode!="deep" and name.startswith(".")):
                                    continue
                                elif mode=="smart" and (name in SMART_SKIP or name.endswith((".photoslibrary",".app",".photolibrary"))):
                                    continue
                                else:
                                    stack.append(p)
                            elif entry.is_file(follow_symlinks=False) and ext in MEDIA_EXTENSIONS | XML_EXTENSIONS:
                                if mode=="deep" or not entry.name.startswith("."):
                                    yield p
                        except OSError:
                            errors[0]+=1
            except OSError:
                errors[0]+=1

    def wait_pause(self):
        while self.pause_event.is_set() and not self.stop_event.wait(.2):
            pass

    def scan_start(self, value, mode="smart", exclusions=None, confirm_root=False, confirm_deep=False):
        if not self.scan_lock.acquire(False):
            raise CatalogError("A scan is already running.")
        try:
            path = self.path_for(value)
            if not path.is_dir():
                raise CatalogError("Choose a folder or volume to scan.")
            if any(parent.suffix.lower() in PACKAGE_EXTENSIONS for parent in path.parents):
                raise CatalogError("Package contents are not scanned in this version. Select the package itself.")
            if mode not in {"folder","smart","deep"}:
                raise CatalogError("Choose a valid scan mode.")
            v=self.volume_provider(path)
            if path==v.root and confirm_root is not True:
                raise CatalogError("Whole-volume scan requires explicit confirmation.")
            if mode=="deep" and confirm_deep is not True:
                raise CatalogError("Deep scan may include private application files; explicit confirmation is required.")
            exclusions=exclusions or []
            if not isinstance(exclusions,list) or len(exclusions)>100:
                raise CatalogError("Choose at most 100 exclusion paths.")
            excluded=[]
            for item in exclusions:
                if not isinstance(item,str) or not item.strip():
                    raise CatalogError("Exclusions must be nonempty folder paths.")
                candidate=Path(item).expanduser()
                if not candidate.is_absolute():
                    candidate=path/candidate
                candidate=self.normalize(candidate) if candidate.exists() else candidate.resolve()
                if path not in candidate.parents or candidate==path:
                    raise CatalogError("Exclusions must be inside the selected scan folder.")
                excluded.append(candidate)
            vid, root, rel = self.volume_for(path)
            with self.db() as db:
                row = db.execute("SELECT id FROM scan_sources WHERE volume_id=? AND relative_path=?", (vid,rel)).fetchone()
                sid = row["id"] if row else uid()
                db.execute("INSERT INTO scan_sources(id,volume_id,relative_path,mode,exclusions) VALUES(?,?,?,?,?) ON CONFLICT(volume_id,relative_path) DO UPDATE SET mode=excluded.mode,exclusions=excluded.exclusions", (sid,vid,rel,mode,json.dumps([str(x.relative_to(path)) for x in excluded])))
                rid = uid()
                db.execute("INSERT INTO scan_runs(id,source_id,started_at,status) VALUES(?,?,?,?)",(rid,sid,now(),"running"))
                db.execute("INSERT INTO scan_run_details(run_id,source_path,volume_label,mode) VALUES(?,?,?,?)",
                           (rid,str(path),v.name,mode))
            self.stop_event.clear()
            self.pause_event.clear()
            with self.job_lock:
                self.job = {"id":rid,"status":"running","path":str(path),"seen":0,"probed":0,"reused":0,"errors":0,"detail":"","mode":mode}
            self.worker = threading.Thread(target=self.scan_work,args=(path,vid,root,sid,rid,mode,excluded),daemon=True)
            self.worker.start()
            return self.scan_status()
        except BaseException:
            self.scan_lock.release()
            raise

    def scan_history(self, page=0):
        """One persistent record per accepted run, newest first; 20 per page."""
        if type(page) is not int or not 0 <= page <= 100000:
            raise CatalogError("Invalid history page.")
        with self.db() as db:
            total=db.execute("SELECT COUNT(*) FROM scan_runs").fetchone()[0]
            rows=db.execute("""SELECT r.*,d.source_path,d.volume_label,d.mode,d.added,d.updated,
                         v.root,s.relative_path,v.label AS current_label FROM scan_runs r
                         JOIN scan_sources s ON s.id=r.source_id JOIN volumes v ON v.id=s.volume_id
                         LEFT JOIN scan_run_details d ON d.run_id=r.id
                         ORDER BY r.started_at DESC,r.id DESC LIMIT 20 OFFSET ?""",(20*page,)).fetchall()
        items=[]
        for row in rows:
            item=dict(row)
            item["historical_location_known"]=item["source_path"] is not None
            if item["source_path"] is None:
                item["source_path"]=str(Path(item["root"])/item["relative_path"])
                item["volume_label"]=item["current_label"]
            item.pop("root");item.pop("relative_path");item.pop("current_label")
            items.append(item)
        return {"items":items,"total":total,"page":page}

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

    def scan_work(self, path, vid, root, sid, rid, mode="smart", exclusions=()):
        errors = [0]
        status = "completed"
        detail = ""
        try:
            device = path.stat().st_dev
            for p in self.paths(path,device,errors,mode,exclusions):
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
                    unseen=db.execute("""SELECT f.id,f.relative_path,f.volume_id FROM files f JOIN scan_members m ON f.id=m.file_id
                                        WHERE m.source_id=? AND m.last_run<>?""",(sid,rid)).fetchall()
                    for row in unseen:
                        if row["volume_id"]!=vid:
                            continue
                        candidate=root/row["relative_path"]
                        try:
                            parts=candidate.relative_to(path).parts
                        except ValueError:
                            continue
                        if any(candidate==x or x in candidate.parents for x in exclusions):
                            continue
                        if any(part.lower() in SKIP_DIRS for part in parts[:-1]):
                            continue
                        if mode!="deep" and any(part.startswith(".") for part in parts):
                            continue
                        if mode=="smart" and any(part.lower() in SMART_SKIP or part.lower().endswith((".app",".photoslibrary",".photolibrary")) for part in parts[:-1]):
                            continue
                        try:
                            candidate.stat()
                        except FileNotFoundError:
                            db.execute("UPDATE files SET present=0 WHERE id=?",(row["id"],))
                        except OSError:
                            pass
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
        self.maintenance_stop.set()
        self.stop_event.set()
        self.pause_event.clear()
        if self.worker and self.worker.is_alive():
            self.worker.join(timeout=40)
        if self.maintenance_worker and self.maintenance_worker.is_alive():
            self.maintenance_worker.join(timeout=40)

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
            row = db.execute("""SELECT f.*,v.root,v.online,v.label AS volume_label,COALESCE(l.location,'unknown') AS location,fd.profile_id FROM files f
                JOIN volumes v ON f.volume_id=v.id LEFT JOIN volume_locations l ON l.volume_id=v.id LEFT JOIN file_devices fd ON fd.file_id=f.id WHERE f.id=?""",(ident,)).fetchone()
            if not row:
                alias=db.execute("SELECT file_id FROM file_aliases WHERE alias_id=?",(ident,)).fetchone()
                if alias:
                    return self.get_file(alias[0])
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
                     f.volume_id,f.relative_path,v.root,v.label AS volume_label,v.online,COALESCE(l.location,'unknown') AS location,
                     f.metadata
                     FROM files f JOIN volumes v ON f.volume_id=v.id LEFT JOIN volume_locations l ON l.volume_id=v.id"""+where+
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
