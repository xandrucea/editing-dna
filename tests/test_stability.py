"""Regression cases for archive migration, scan scope and drive reconnection."""
import hashlib
import json
import os
import plistlib
from types import SimpleNamespace
import shutil
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from editing_dna.catalog import Catalog, CatalogError, SCHEMA, now
from editing_dna.media import inspect_media
from editing_dna.server import FIXTURES
from editing_dna.volumes import Volume, canonical_path, identify


class StabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.base=Path(self.temp.name)
        self.a=self.base/"disk-a";self.a.mkdir()
        self.b=self.base/"disk-b";self.b.mkdir()
        self.db=self.base/"db"/"catalog.sqlite3"
        self.keys={self.a:"uuid:a",self.b:"uuid:b"}
        self.c=None

    def tearDown(self):
        if self.c:
            self.c.close()
        self.temp.cleanup()

    def provider(self,path):
        p=Path(path).resolve(strict=True)
        for root,key in self.keys.items():
            if root==p or root in p.parents:
                return Volume(key,root,"Same label","fallback" if key.startswith("fallback:") else "uuid")
        raise OSError("not mounted")

    def discovery(self):
        return [self.provider(root) for root in self.keys if root.exists()]

    def catalog(self,**kwargs):
        self.c=Catalog(self.db,volume_provider=self.provider,discover=self.discovery,fixtures=FIXTURES,**kwargs)
        return self.c

    def copy(self,root,name="clip.MOV"):
        p=root/name;p.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(FIXTURES/"camera/IMG_0001.MOV",p)
        return p

    def scan(self,path,**options):
        self.c.scan_start(str(path),confirm_root=True,**options)
        self.c.worker.join(10)
        self.assertFalse(self.c.worker.is_alive())
        self.assertEqual(self.c.scan_status()["status"],"completed")

    def test_auto_refresh_remount_same_uuid_no_rescan(self):
        self.catalog()
        entry=self.c.add(str(self.copy(self.a)))
        new=self.base/"renamed mount";self.a.rename(new)
        self.keys[new]=self.keys.pop(self.a)
        self.c.refresh_volumes()
        actual=self.c.get_file(entry["id"])
        self.assertEqual(actual["availability"],"online")
        self.assertEqual(actual["path"],str(new/"clip.MOV"))
        self.assertEqual(self.c.listing({})["total"],1)

    def test_weak_drive_needs_manual_confirmation_and_matching_samples(self):
        self.keys[self.a]="fallback:old";self.catalog()
        p=self.copy(self.a)
        entry=self.c.add(str(p))
        self.keys[self.a]="fallback:new"
        self.c.refresh_volumes()
        self.assertEqual(self.c.get_file(entry["id"])["availability"],"offline")
        with self.assertRaises(CatalogError):
            self.c.reconnect(entry["volume_id"],str(self.a))
        with self.assertRaises(CatalogError):
            self.c.reconnect(entry["volume_id"],str(self.b),True)
        self.c.reconnect(entry["volume_id"],str(self.a),True)
        self.assertEqual(self.c.get_file(entry["id"])["availability"],"online")
        self.assertEqual(self.c.listing({})["total"],1)

    def test_clone_uuid_ambiguous_never_rebinds(self):
        self.catalog()
        entry=self.c.add(str(self.copy(self.a)));self.copy(self.b)
        self.keys[self.b]=self.keys[self.a]
        self.c.refresh_volumes()
        self.assertEqual(self.c.get_file(entry["id"])["availability"],"offline")
        with self.assertRaises(CatalogError):
            self.c.add(str(self.b/"clip.MOV"))

    def test_scan_modes_confirmations_and_exclusions(self):
        self.catalog()
        self.copy(self.a);self.copy(self.a,"Library/private.MOV");self.copy(self.a,".hidden/hidden.MOV")
        self.copy(self.a,"excluded/exclude.MOV");self.copy(self.a,"Cache/cache.MOV")
        for path in (""," ","relative"):
            with self.assertRaises(CatalogError):self.c.scan_start(path)
        with self.assertRaises(CatalogError):self.c.scan_start(str(self.a))
        with self.assertRaises(CatalogError):self.c.scan_start(str(self.a),mode="deep",confirm_root=True)
        with self.assertRaises(CatalogError):self.c.scan_start(str(self.a),confirm_root=True,exclusions=[".."])
        self.scan(self.a,mode="smart",exclusions=["excluded"])
        self.assertEqual(self.c.listing({})["total"],1)
        self.scan(self.a,mode="folder",exclusions=["excluded"])
        self.assertEqual(self.c.listing({})["total"],2)
        self.scan(self.a,mode="deep",confirm_deep=True,exclusions=["excluded"])
        self.assertEqual(self.c.listing({})["total"],3)
        self.scan(self.a,mode="smart",exclusions=["excluded"])
        self.assertEqual(self.c.listing({"availability":"missing"})["total"],0)
        source=self.c.volumes()[0]["sources"][0]
        self.assertEqual(source["exclusions"],["excluded"])

    def test_queue_during_scan_persists_and_drains(self):
        self.catalog();self.copy(self.a)
        other=self.copy(self.b)
        gate=threading.Event();entered=threading.Event()
        def slow(path):
            entered.set();gate.wait(5)
            return inspect_media(path)
        self.c.probe=slow
        self.c.scan_start(str(self.a),confirm_root=True)
        self.assertTrue(entered.wait(5))
        queued=self.c.add(str(other))
        self.assertTrue(queued["queued"])
        self.assertEqual(self.c.queue_status()["count"],1)
        gate.set();self.c.worker.join(10)
        self.c.close();self.catalog()
        self.assertEqual(self.c.queue_status()["count"],1)
        self.c.drain_queue()
        self.assertEqual(self.c.queue_status()["count"],0)
        self.assertEqual(self.c.queue_status()["items"][0]["status"],"done")
        self.assertEqual(self.c.listing({})["total"],2)

    def test_retry_metadata_error_details_and_stable_id(self):
        self.catalog()
        p=self.a/"broken.mov";p.write_bytes(b"not media")
        row=self.c.add(str(p))
        self.assertEqual(row["probe_state"],"error")
        self.assertIn("FFprobe",row["error"])
        shutil.copyfile(FIXTURES/"camera/IMG_0001.MOV",p)
        fixed=self.c.retry(row["id"])
        self.assertEqual(fixed["id"],row["id"])
        self.assertEqual(fixed["probe_state"],"ready")

    def test_firmlink_only_if_same_physical_file(self):
        p=self.copy(self.a)
        data=self.b/"physical";alt=data.joinpath(*p.parts[1:])
        alt.parent.mkdir(parents=True);os.link(p,alt)
        self.assertEqual(canonical_path(p,data_root=data,darwin=True),alt)
        alt.unlink();shutil.copy2(p,alt)
        self.assertEqual(canonical_path(p,data_root=data,darwin=True),p)

    def test_partition_uuid_fallback_to_stable_identity(self):
        p=self.copy(self.a)
        info={"MountPoint":str(self.a),"VolumeName":"External","DiskUUID":"ABC-123","FilesystemType":"ntfs"}
        with patch("editing_dna.volumes.platform.system",return_value="Darwin"), patch("editing_dna.volumes.os.path.ismount",side_effect=lambda x:Path(x)==self.a), patch("editing_dna.volumes.subprocess.run",return_value=SimpleNamespace(stdout=plistlib.dumps(info))):
            volume=identify(p)
        self.assertEqual(volume.key,"partition-uuid:abc-123")
        self.assertEqual(volume.root,self.a)
        self.assertTrue(volume.legacy_keys[0].startswith("fallback:"))

    def test_migration_conflicting_device_profiles_retains_both(self):
        self.catalog()
        a=self.c.add(str(self.copy(self.a)))
        b=self.c.add(str(self.copy(self.b)))
        p1=self.c.create_profile({"name":"A","offset_seconds":0})[0]
        self.c.create_profile({"name":"B","offset_seconds":1})
        p2=self.c.profiles()[1]
        self.c.assign_profile(a["id"],p1["id"]);self.c.assign_profile(b["id"],p2["id"])
        from editing_dna.migration import merge_file
        with self.c.db() as db:
            x=db.execute("SELECT * FROM files WHERE id=?",(a["id"],)).fetchone()
            y=db.execute("SELECT * FROM files WHERE id=?",(b["id"],)).fetchone()
            self.assertFalse(merge_file(db,x,y,b["path"],now()))
        self.assertEqual(self.c.listing({})["total"],2)

    def test_v1_migration_backup_alias_consolidation_and_references(self):
        old=self.copy(self.a);new=self.b/"clip.MOV";os.link(old,new)
        self.db.parent.mkdir()
        conn=sqlite3.connect(str(self.db));conn.executescript(SCHEMA+"PRAGMA user_version=1;")
        conn.execute("PRAGMA foreign_keys=ON")
        for vid,root,key in [("a",self.a,"uuid:a"),("b",self.b,"uuid:b")]:
            conn.execute("INSERT INTO volumes VALUES(?,?,?,?,?,?,1,NULL,?)",(vid,key,vid,str(root),"uuid","",now()))
        meta=json.dumps(inspect_media(str(new)))
        st=new.stat()
        for fid,vid in [("old","a"),("new","b")]:
            conn.execute("INSERT INTO files VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(fid,vid,new.name,new.name,"video",st.st_size,st.st_mtime_ns,meta,"ready",None,1,now()))
        conn.execute("INSERT INTO sessions VALUES('s','Test',?)",(now(),))
        conn.execute("""INSERT INTO session_memberships(id,session_id,file_id,role,status,provenance,created_at)
                      VALUES('m','s','old','camera','confirmed','manual',?)""",(now(),))
        conn.execute("INSERT INTO projects VALUES('p','Project','{}')")
        conn.execute("INSERT INTO clips VALUES('clip','p','old')")
        conn.execute("INSERT INTO scan_sources VALUES('src','a','.',NULL)")
        conn.execute("INSERT INTO scan_runs(id,source_id,started_at,status) VALUES('run','src',?,'completed')",(now(),))
        conn.execute("INSERT INTO scan_members VALUES('src','old','run')")
        conn.commit();conn.close()
        before=hashlib.sha256(new.read_bytes()).hexdigest()
        self.catalog(normalize=lambda path: new if Path(path)==old else Path(path).resolve(strict=True))
        backup=self.db.with_name(self.db.name+".before-v2")
        self.assertTrue(backup.is_file())
        with sqlite3.connect(str(backup)) as b:
            self.assertEqual(b.execute("PRAGMA user_version").fetchone()[0],1)
            self.assertEqual(b.execute("SELECT COUNT(*) FROM files").fetchone()[0],2)
        self.assertEqual(self.c.listing({})["total"],1)
        self.assertEqual(self.c.get_file("old")["id"],"new")
        with self.c.db() as db:
            self.assertEqual(db.execute("SELECT file_id FROM session_memberships").fetchone()[0],"new")
            self.assertEqual(db.execute("SELECT file_id FROM clips").fetchone()[0],"new")
            self.assertEqual(db.execute("SELECT file_id FROM scan_members").fetchone()[0],"new")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])
        self.assertEqual(hashlib.sha256(new.read_bytes()).hexdigest(),before)
        self.assertEqual(self.c.add(str(old))["id"],"new")


if __name__=="__main__":
    unittest.main()
