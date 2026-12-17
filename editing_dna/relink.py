"""Local FCPXML snapshots, evidence-based archive lookup and reversible links."""
import hashlib
import json
import os
import threading
import unicodedata
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

from .catalog import CatalogError, now, uid
from .fcpxml import read_export, seconds
from .playback import fingerprint, open_regular

SCHEMA = """
CREATE TABLE IF NOT EXISTS xml_imports (
 id TEXT PRIMARY KEY, source TEXT NOT NULL, digest TEXT NOT NULL,
 name TEXT NOT NULL, version TEXT NOT NULL, imported_at TEXT NOT NULL,
 warnings TEXT NOT NULL, UNIQUE(source,digest)
);
CREATE TABLE IF NOT EXISTS xml_assets (
 import_id TEXT NOT NULL REFERENCES xml_imports(id), ref TEXT NOT NULL,
 position INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(import_id,ref)
);
CREATE INDEX IF NOT EXISTS xml_asset_order ON xml_assets(import_id,position);
CREATE TABLE IF NOT EXISTS xml_timelines (
 import_id TEXT NOT NULL REFERENCES xml_imports(id), position INTEGER NOT NULL,
 summary TEXT NOT NULL, clips TEXT NOT NULL, PRIMARY KEY(import_id,position)
);
CREATE TABLE IF NOT EXISTS xml_links (
 import_id TEXT NOT NULL, ref TEXT NOT NULL, file_id TEXT NOT NULL,
 size_bytes INTEGER NOT NULL, mtime_ns INTEGER NOT NULL, confirmed_at TEXT NOT NULL,
 PRIMARY KEY(import_id,ref), FOREIGN KEY(import_id,ref) REFERENCES xml_assets(import_id,ref)
);
"""
PAGE = 25
MEDIA = {"video","audio","screen_candidate"}


def norm(value):
    return unicodedata.normalize("NFC",value or "").casefold()


def stem(value):
    return norm(Path(value or "").stem)


def number(value):
    try:
        return float(Fraction(str(value)))
    except (ValueError,TypeError,ZeroDivisionError,OverflowError):
        return None


def evidence(asset,row):
    """No score is a confirmation. Highlight contradictory evidence explicitly."""
    media=json.loads(row["metadata"]) if row.get("metadata") else {}
    video=next((x for x in media.get("streams",[]) if x.get("codec_type")=="video"
                and not x.get("disposition",{}).get("attached_pic")), {})
    audio=next((x for x in media.get("streams",[]) if x.get("codec_type")=="audio"),{})
    fmt=asset.get("video_format",{})
    duration=number(media.get("format",{}).get("duration"))
    fps=number(video.get("avg_frame_rate")) or number(video.get("r_frame_rate"))
    rate=number(fmt.get("fps"))
    length=seconds(asset.get("duration"))
    name=norm(row["name"])==norm(asset["filename"])
    same_stem=bool(stem(asset["filename"])) and stem(row["name"])==stem(asset["filename"])
    exact=bool(asset.get("path")) and asset["path"]==row["path"]
    reasons,conflicts=[],[]
    if exact:
        reasons.append("Original path")
    if name:
        reasons.append("Filename")
    elif same_stem:
        reasons.append("Same stem / possible conversion")
    if length is not None and duration is not None:
        tolerance=max(.08,1/rate if rate else 0)
        (reasons if abs(float(length)-duration)<=tolerance else conflicts).append("Duration")
    if rate and fps:
        (reasons if abs(rate-fps)<.02 else conflicts).append("Frame rate")
    if fmt.get("width") and fmt.get("height") and video.get("width") and video.get("height"):
        same=(str(video["width"]),str(video["height"]))==(fmt["width"],fmt["height"])
        (reasons if same else conflicts).append("Resolution")
    if asset.get("audioRate") and audio.get("sample_rate"):
        (reasons if str(audio["sample_rate"])==asset["audioRate"] else conflicts).append("Audio rate")
    if media:
        for attr,key,label in (("hasVideo","has_video","Video track"),("hasAudio","has_audio","Audio track")):
            if asset.get(attr) in ("0","1") and bool(media.get(key))!=(asset[attr]=="1"):
                conflicts.append(label)
    technical=any(x in reasons for x in ("Duration","Frame rate","Resolution","Audio rate"))
    plausible=(name or same_stem or exact) and technical and not conflicts and not asset["proxy_only"]
    return dict(id=row["id"],name=row["name"],path=row["path"],availability=row["availability"],
                kind=row["kind"],volume=row["label"],size=row["size_bytes"],duration=duration,fps=fps,
                resolution=[video.get("width"),video.get("height")] if video else None,
                reasons=reasons,conflicts=conflicts,plausible=plausible,
                score=100*int(exact)+20*int(name)+10*int(same_stem)+5*len(reasons)-40*len(conflicts))


def candidate_row(row):
    item=dict(row)
    item["path"]=str(Path(item["root"])/item["relative_path"])
    item["availability"]="offline" if not item["online"] else "online" if item["present"] else "missing"
    return item


class Relinker:
    def __init__(self,catalog):
        self.catalog=catalog
        self.heavy=threading.Lock()
        with catalog.db() as db:
            db.executescript("BEGIN IMMEDIATE;\n"+SCHEMA+"\nCOMMIT;")

    def import_file(self,path):
        if not self.heavy.acquire(False):
            raise CatalogError("Another import or byte comparison is in progress.")
        try:
            doc=read_export(path)
            with self.catalog.db() as db:
                db.execute("BEGIN IMMEDIATE")
                previous=db.execute("SELECT id FROM xml_imports WHERE source=? AND digest=?",
                                    (doc["path"],doc["digest"])).fetchone()
                if previous:
                    return {"id":previous[0],"existing":True}
                ident=uid()
                db.execute("INSERT INTO xml_imports VALUES(?,?,?,?,?,?,?)",
                           (ident,doc["path"],doc["digest"],doc["name"],doc["version"],now(),json.dumps(doc["warnings"])))
                db.executemany("INSERT INTO xml_assets VALUES(?,?,?,?)",
                               ((ident,item["id"],index,json.dumps(item)) for index,item in enumerate(doc["assets"])))
                for index,t in enumerate(doc["timelines"]):
                    clips=t.pop("clips")
                    db.execute("INSERT INTO xml_timelines VALUES(?,?,?,?)",
                               (ident,index,json.dumps(dict(t,count=len(clips))),json.dumps(clips)))
            return {"id":ident,"existing":False}
        finally:
            self.heavy.release()

    def imports(self):
        with self.catalog.db() as db:
            return [dict(row) for row in db.execute("""SELECT id,name,version,source,imported_at,
                (SELECT COUNT(*) FROM xml_assets a WHERE a.import_id=i.id) AS assets
                FROM xml_imports i ORDER BY imported_at DESC""")]

    @staticmethod
    def _index(db):
        # Read lightweight identity columns once per visible page. Fetch FFprobe
        # JSON only for shortlisted filenames, never decode the whole archive.
        by_stem=defaultdict(list)
        for row in db.execute("""SELECT f.id,f.name FROM files f
                                 WHERE f.kind IN ('audio','video','screen_candidate')"""):
            by_stem[stem(row["name"])].append(row["id"])
        return by_stem

    @staticmethod
    def _rows(db,ids):
        for i in range(0,len(ids),300):
            batch=ids[i:i+300]
            for row in db.execute("""SELECT f.id,f.name,f.kind,f.relative_path,f.size_bytes,f.mtime_ns,
                        f.metadata,f.present,v.root,v.label,v.online FROM files f
                        JOIN volumes v ON f.volume_id=v.id WHERE f.id IN ("""+
                        ",".join("?" for _ in batch)+")",batch):
                yield candidate_row(row)

    @staticmethod
    def _asset(db,ident,ref):
        row=db.execute("SELECT data FROM xml_assets WHERE import_id=? AND ref=?",(ident,ref)).fetchone()
        if not row:
            raise CatalogError("Imported asset not found.")
        return json.loads(row[0])

    @staticmethod
    def _page(page):
        if type(page) is not int or not 0<=page<=100000:
            raise CatalogError("Invalid page.")
        return PAGE*page

    def project(self,ident,page=0):
        offset=self._page(page)
        with self.catalog.db() as db:
            doc=db.execute("SELECT * FROM xml_imports WHERE id=?",(ident,)).fetchone()
            if not doc:
                raise CatalogError("Import not found.")
            result=dict(doc)
            result["warnings"]=json.loads(result["warnings"])
            result["timelines"]=[json.loads(t[0]) for t in db.execute(
                "SELECT summary FROM xml_timelines WHERE import_id=? ORDER BY position",(ident,))]
            result["total"]=db.execute("SELECT COUNT(*) FROM xml_assets WHERE import_id=?",(ident,)).fetchone()[0]
            result["page"],result["page_size"],result["assets"]=page,PAGE,[]
            rows=db.execute("""SELECT a.data,COALESCE(fa.file_id,l.file_id) AS file_id,l.mtime_ns,l.size_bytes,l.confirmed_at
                       FROM xml_assets a LEFT JOIN xml_links l ON l.import_id=a.import_id AND l.ref=a.ref
                       LEFT JOIN file_aliases fa ON fa.alias_id=l.file_id
                       WHERE a.import_id=? ORDER BY a.position LIMIT ? OFFSET ?""",(ident,PAGE,offset)).fetchall()
            by_stem=self._index(db) if rows else {}
            for row in rows:
                asset=json.loads(row["data"])
                ids=list(by_stem.get(stem(asset["filename"]),[])) if asset["filename"] else []
                chosen=row["file_id"]
                if chosen and chosen not in ids:
                    ids.append(chosen)
                candidates=[]
                status="missing"
                for record in self._rows(db,ids):
                    suggestion=evidence(asset,record)
                    if record["id"]==chosen:
                        suggestion["chosen"]=True
                        changed=(record["size_bytes"],record["mtime_ns"])!=(row["size_bytes"],row["mtime_ns"])
                        if changed:
                            suggestion["conflicts"].append("Changed since confirmation")
                        status=record["availability"] if record["availability"]!="online" else (
                            "ambiguous" if changed else "confirmed")
                    candidates.append(suggestion)
                candidates.sort(key=lambda c:(not c.get("chosen"),bool(c["conflicts"]),not c["plausible"],
                                               -c["score"],c["availability"]!="online",c["path"]))
                if not chosen and candidates:
                    visible=[x for x in candidates if x["availability"]=="online"]
                    plausible=[x for x in candidates if x["plausible"] and x["availability"]!="missing"]
                    if not visible:
                        status="offline" if any(x["availability"]=="offline" for x in candidates) else "missing"
                    elif len(plausible)==1 and plausible[0]["availability"]=="online":
                        status="likely"
                    else:
                        status="ambiguous"
                result["assets"].append(dict(asset,status=status,chosen=chosen,confirmed_at=row["confirmed_at"],
                                             candidates=candidates[:12],candidate_count=len(candidates)))
        return result

    def clips(self,ident,index,page):
        offset=self._page(page)
        with self.catalog.db() as db:
            row=db.execute("SELECT clips FROM xml_timelines WHERE import_id=? AND position=?",(ident,index)).fetchone()
            if not row:
                raise CatalogError("Timeline not found.")
            clips=json.loads(row[0])
            return {"items":clips[offset:offset+PAGE],"total":len(clips),"page":page,"page_size":PAGE}

    def search(self,ident,ref,query,page):
        self._page(page)
        if not isinstance(query,str) or not query.strip():
            raise CatalogError("Enter part of a filename or folder.")
        with self.catalog.db() as db:
            asset=self._asset(db,ident,ref)
            term=norm(query.strip())
            ids=[r[0] for r in db.execute("""SELECT f.id,f.relative_path,v.label FROM files f
                 JOIN volumes v ON f.volume_id=v.id WHERE f.kind IN ('video','audio','screen_candidate')
                 ORDER BY f.name,f.id""") if term in norm(r[1]) or term in norm(r[2])]
            batch=ids[page*PAGE:(page+1)*PAGE]
            rows={r["id"]:r for r in self._rows(db,batch)}
            return {"items":[evidence(asset,rows[key]) for key in batch],"total":len(ids),"page_size":PAGE}

    def _checked(self,file_id):
        row=self.catalog.get_file(file_id)
        if row["kind"] not in MEDIA or row["availability"]!="online":
            raise CatalogError("Select an online archive media file.")
        path=Path(row["path"])
        try:
            if path.resolve(strict=True)!=path or path.is_symlink():
                raise CatalogError("Media path changed. Rescan the folder.")
            volume=self.catalog.volume_provider(path)
            if self.catalog.volume_key(row["volume_id"]) not in (volume.key,*volume.legacy_keys):
                raise CatalogError("Drive identity changed. Refresh availability.")
            with open_regular(path) as source:
                stamp=fingerprint(os.fstat(source.fileno()))
            if stamp[2:]!=(row["size_bytes"],row["mtime_ns"]):
                raise CatalogError("File changed. Rescan the folder before linking.")
        except (OSError,ValueError,RuntimeError) as err:
            raise CatalogError("File unavailable. Reconnect the original drive.") from err
        return row,path,stamp

    def link(self,ident,ref,file_id,confirm):
        if confirm is not True:
            raise CatalogError("Manual confirmation is required.")
        with self.catalog.db() as db:
            self._asset(db,ident,ref)
            if file_id is None:
                db.execute("DELETE FROM xml_links WHERE import_id=? AND ref=?",(ident,ref))
            else:
                row,_,_=self._checked(file_id)
                db.execute("INSERT OR REPLACE INTO xml_links VALUES(?,?,?,?,?,?)",
                           (ident,ref,row["id"],row["size_bytes"],row["mtime_ns"],now()))
        return {"linked":file_id is not None}

    def compare(self,first,second):
        if not self.heavy.acquire(False):
            raise CatalogError("Another import or byte comparison is in progress.")
        try:
            if not first or not second or first==second:
                raise CatalogError("Select two different archive entries.")
            a,b=self._checked(first),self._checked(second)
            if a[0]["id"]==b[0]["id"]:
                raise CatalogError("Select two different archive entries.")
            if a[2][2]!=b[2][2]:
                return {"identical":False,"method":"size"}
            hashes=[]
            for _,path,stamp in (a,b):
                digest=hashlib.sha256()
                with open_regular(path) as source:
                    if fingerprint(os.fstat(source.fileno()))!=stamp:
                        raise CatalogError("File changed before comparison.")
                    for block in iter(lambda:source.read(1024*1024),b""):
                        digest.update(block)
                    if fingerprint(os.fstat(source.fileno()))!=stamp:
                        raise CatalogError("File changed during comparison.")
                hashes.append(digest.hexdigest())
            return {"identical":hashes[0]==hashes[1],"method":"SHA-256"}
        finally:
            self.heavy.release()

    def request(self,action,data):
        ident,ref,page=data.get("import_id"),data.get("ref"),data.get("page",0)
        if action=="import":
            return self.import_file(data.get("path"))
        if action=="imports":
            return self.imports()
        if action=="project":
            return self.project(ident,page)
        if action=="clips":
            return self.clips(ident,data.get("index"),page)
        if action=="search":
            return self.search(ident,ref,data.get("query"),page)
        if action=="link":
            if "file_id" not in data:
                raise CatalogError("Missing media selection.")
            return self.link(ident,ref,data["file_id"],data.get("confirm"))
        if action=="compare":
            return self.compare(data.get("first"),data.get("second"))
        raise CatalogError("Unknown FCPXML action.")
