"""Safe SQLite v1 -> v2 changes and proven alias consolidation."""
import json
import os
import sqlite3
from pathlib import Path

V2 = """
ALTER TABLE scan_sources ADD COLUMN mode TEXT NOT NULL DEFAULT 'smart';
ALTER TABLE scan_sources ADD COLUMN exclusions TEXT NOT NULL DEFAULT '[]';
CREATE TABLE file_aliases (
 alias_id TEXT PRIMARY KEY, file_id TEXT NOT NULL REFERENCES files(id),
 old_path TEXT NOT NULL, merged_at TEXT NOT NULL, old_record_json TEXT NOT NULL
);
CREATE TABLE pending_actions (
 id TEXT PRIMARY KEY, action TEXT NOT NULL, path TEXT NOT NULL, file_id TEXT,
 volume_key TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL,
 finished_at TEXT, result_id TEXT, error TEXT
);
CREATE INDEX pending_status ON pending_actions(status,created_at);
CREATE TABLE volume_aliases (
 old_id TEXT PRIMARY KEY REFERENCES volumes(id), canonical_id TEXT NOT NULL REFERENCES volumes(id),
 created_at TEXT NOT NULL
);
CREATE TABLE repair_events (
 id TEXT PRIMARY KEY, created_at TEXT NOT NULL, detail TEXT NOT NULL
);
"""


# Additive schema-v2 extension: older v2 clients can still read/write their original
# tables. Runs created by them have no detail row; never infer historical counts.
V2_HISTORY = """
CREATE TABLE IF NOT EXISTS scan_run_details (
 run_id TEXT PRIMARY KEY REFERENCES scan_runs(id),
 source_path TEXT NOT NULL, volume_label TEXT NOT NULL, mode TEXT NOT NULL,
 added INTEGER NOT NULL DEFAULT 0, updated INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS volume_locations (
 volume_id TEXT PRIMARY KEY REFERENCES volumes(id),
 location TEXT NOT NULL CHECK(location IN ('internal','external','unknown'))
);
CREATE INDEX IF NOT EXISTS scan_runs_started ON scan_runs(started_at DESC,id);
"""


def backup_database(conn, path):
    """Use SQLite backup API (includes WAL contents) and never overwrite backups."""
    path = Path(path)
    target = path.with_name(path.name + ".before-v2")
    n = 1
    while target.exists():
        target = path.with_name(path.name + f".before-v2-{n}")
        n += 1
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    other = sqlite3.connect(str(target))
    try:
        conn.backup(other)
        if other.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise sqlite3.DatabaseError("Migration backup failed integrity check")
    finally:
        other.close()
    return target


def merge_file(db, keep, drop, old_path, timestamp):
    """Merge proven aliases only. Conflict in profile/variant roles => retain both."""
    if keep["id"] == drop["id"]:
        return True
    k, d = keep["id"], drop["id"]
    profiles = {r[0] for r in db.execute("SELECT profile_id FROM file_devices WHERE file_id IN (?,?)",(k,d))}
    if len(profiles)>1:
        return False
    # Variant IDs may have future references; preserve rather than discard when both assigned.
    if db.execute("""SELECT 1 FROM media_variants a JOIN media_variants b ON a.recording_id=b.recording_id
                     WHERE a.file_id=? AND b.file_id=?""",(k,d)).fetchone():
        return False
    # Do not delete IDs referred to from immutable operation / project JSON. Alias lookup retains
    # their mapping; actual JSON remains byte-for-byte unchanged.
    db.execute("UPDATE session_memberships SET file_id=? WHERE file_id=?",(k,d))
    db.execute("UPDATE clips SET file_id=? WHERE file_id=?",(k,d))
    db.execute("UPDATE media_variants SET file_id=? WHERE file_id=?",(k,d))
    if profiles:
        db.execute("INSERT OR IGNORE INTO file_devices VALUES(?,?)",(k,next(iter(profiles))))
    db.execute("DELETE FROM file_devices WHERE file_id=?",(d,))
    for row in db.execute("SELECT * FROM scan_members WHERE file_id=?",(d,)).fetchall():
        old = db.execute("""SELECT m.last_run,r.started_at FROM scan_members m JOIN scan_runs r
                         ON r.id=m.last_run WHERE m.source_id=? AND m.file_id=?""",(row["source_id"],k)).fetchone()
        new = db.execute("SELECT started_at FROM scan_runs WHERE id=?",(row["last_run"],)).fetchone()
        if not old or new[0]>old["started_at"]:
            db.execute("INSERT INTO scan_members VALUES(?,?,?) ON CONFLICT(source_id,file_id) DO UPDATE SET last_run=excluded.last_run",
                       (row["source_id"],k,row["last_run"]))
    db.execute("DELETE FROM scan_members WHERE file_id=?",(d,))
    db.execute("UPDATE file_aliases SET file_id=? WHERE file_id=?",(k,d))
    db.execute("INSERT INTO file_aliases VALUES(?,?,?,?,?)",(d,k,str(old_path),timestamp,json.dumps(dict(drop),ensure_ascii=False)))
    if keep["probe_state"]!="ready" and drop["probe_state"]=="ready":
        db.execute("UPDATE files SET metadata=?,probe_state='ready',error=NULL,kind=? WHERE id=?",(drop["metadata"],drop["kind"],k))
    db.execute("DELETE FROM files WHERE id=?",(d,))
    return True
