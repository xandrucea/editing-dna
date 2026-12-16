import hashlib
import json
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path

from editing_dna.catalog import Catalog, CatalogError, SCHEMA_VERSION, uid, now
from editing_dna.media import inspect_media
from editing_dna.server import FIXTURES, LocalServer
from editing_dna.volumes import Volume


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.a = self.root / "Disk A"
        self.b = self.root / "Disk B"
        self.a.mkdir(); self.b.mkdir()
        self.db_path = self.root / "db/catalog.sqlite3"
        self.keys = {self.a:"uuid:disk-a",self.b:"uuid:disk-b"}
        self.calls = []
        self.c = self.new()

    def tearDown(self):
        self.c.close()
        self.temp.cleanup()

    def provider(self,path):
        p=Path(path).resolve(strict=True)
        for root,key in self.keys.items():
            if p==root or root in p.parents:
                return Volume(key,root,"Same name","uuid","simulated")
        raise OSError("not mounted")

    def probe(self,path):
        self.calls.append(path)
        return inspect_media(path)

    def new(self):
        return Catalog(self.db_path,volume_provider=self.provider,probe=self.probe,fixtures=FIXTURES)

    def copy(self,root,fixture="camera/IMG_0001.MOV",name=None):
        target=root/(name or Path(fixture).name)
        shutil.copyfile(FIXTURES/fixture,target)
        return target

    def scan(self,path):
        self.c.scan_start(str(path),confirm_root=True)
        self.c.worker.join(timeout=20)
        self.assertFalse(self.c.worker.is_alive())
        return self.c.scan_status()

    def test_persistence_incremental_and_source_integrity(self):
        p=self.copy(self.a)
        p.chmod(0o444)
        before=(digest(p),p.stat().st_size,p.stat().st_mtime_ns,p.stat().st_mode)
        first=self.scan(self.a)
        self.assertEqual((first["status"],first["probed"],first["reused"]),("completed",1,0))
        file=self.c.listing({})["items"][0]
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.scan(self.a)["reused"],1)
        self.assertEqual(len(self.calls),1)
        self.c.close(); self.c=self.new()
        self.assertEqual(self.c.listing({})["items"][0]["id"],file["id"])
        self.assertEqual(self.c.get_file(file["id"])["media"]["streams"][0]["width"],480)
        self.assertEqual(before,(digest(p),p.stat().st_size,p.stat().st_mtime_ns,p.stat().st_mode))
        p.chmod(0o644)
        shutil.copyfile(FIXTURES/"camera/IMG_0002.MOV",p)
        self.assertEqual(self.scan(self.a)["probed"],1)
        self.assertEqual(self.c.listing({})["items"][0]["id"],file["id"])

    def test_two_drives_same_label_disconnect_reconnect_and_replacement(self):
        self.copy(self.a);self.copy(self.b)
        self.scan(self.a);self.scan(self.b)
        items=self.c.listing({})["items"]
        self.assertEqual(len({x["id"] for x in items}),2)
        self.assertEqual(len({x["volume_id"] for x in items}),2)
        a_id=next(x["id"] for x in items if x["path"].startswith(str(self.a)))
        offline=self.root/"disconnected"
        self.a.rename(offline)
        self.c.refresh_volumes()
        self.assertEqual(self.c.get_file(a_id)["availability"],"offline")
        self.assertEqual(self.c.listing({"availability":"offline"})["total"],1)
        offline.rename(self.a)
        self.c.refresh_volumes()
        self.assertEqual(self.c.get_file(a_id)["availability"],"online")
        self.assertEqual(self.scan(self.a)["reused"],1)
        self.keys[self.a]="uuid:different-drive"
        self.c.refresh_volumes()
        self.assertEqual(self.c.get_file(a_id)["availability"],"offline")
        self.scan(self.a)
        self.assertEqual(self.c.listing({})["total"],3)

    def test_uuid_move_mount_path(self):
        self.copy(self.a)
        self.scan(self.a)
        original=self.c.listing({})["items"][0]
        new=self.root/"new mount"
        self.a.rename(new)
        self.keys[new]=self.keys.pop(self.a)
        self.c.refresh_volumes()
        self.assertEqual(self.c.get_file(original["id"])["availability"],"offline")
        self.assertEqual(self.scan(new)["reused"],1)
        self.assertEqual(self.c.get_file(original["id"])["path"],str(new/"IMG_0001.MOV"))
        self.assertEqual(self.c.listing({})["total"],1)

    def test_packages_xml_screen_skip_caches_and_symlinks(self):
        bundle=self.a/"Old.fcpbundle";bundle.mkdir();self.copy(bundle)
        xmlpkg=self.a/"Export.fcpxmld";xmlpkg.mkdir();self.copy(xmlpkg)
        (self.a/"a.fcpxml").write_text("<fcpxml/>")
        (self.a/"other.xml").write_text("<document/>")
        backups=self.a/"Final Cut Pro Backups";backups.mkdir()
        (backups/"Old.fcpbundle").mkdir()
        cache=self.a/"Cache";cache.mkdir();self.copy(cache)
        self.copy(self.a,"screens/screen_recording.mov","Screen Recording.mov") if (FIXTURES/"screens/screen_recording.mov").exists() else self.copy(self.a,name="Screen Recording.mov")
        (self.a/"loop").symlink_to(self.a,target_is_directory=True)
        self.assertEqual(self.scan(self.a)["status"],"completed")
        kinds={x["kind"] for x in self.c.listing({})["items"]}
        self.assertEqual(kinds,{"fcp_library","fcpxml_package","fcpxml","xml","fcp_backup","screen_candidate"})
        self.assertEqual(len(self.calls),1)
        with self.assertRaises(CatalogError):
            self.c.scan_start(str(bundle/"nonexistent"))

    def test_missing_and_filters(self):
        p=self.copy(self.a);self.copy(self.a,"audio/DJI_0001.WAV")
        self.scan(self.a)
        file=self.c.listing({"q":"IMG","kind":"video"})["items"][0]
        p.unlink()
        self.scan(self.a)
        self.assertEqual(self.c.get_file(file["id"])["availability"],"missing")
        self.assertEqual(self.c.listing({"availability":"missing"})["total"],1)
        self.assertEqual(self.c.listing({"kind":"audio"})["total"],1)
        self.assertEqual(self.c.listing({"from_date":"2099-01-01"})["total"],0)
        self.copy(self.a)
        self.scan(self.a)
        self.assertEqual(self.c.get_file(file["id"])["availability"],"online")

    def test_profiles_raw_unknown_and_date_ranges(self):
        p=self.copy(self.a,"audio/DJI_0001.WAV")
        f=self.c.add(str(p))
        profile=self.c.create_profile({"name":"DJI","offset_seconds":-21600,"clock_basis":"device","valid_from":"2026-12-15","valid_until":"2026-12-15"})[0]
        assigned=self.c.assign_profile(f["id"],profile["id"])
        raw=[x for x in assigned["media"]["times"] if x.get("corrected_value")]
        self.assertTrue(any("16:00:00" in x["value"] and "10:00:00" in x["corrected_value"] for x in raw))
        self.assertFalse(any("corrected_value" in x for x in assigned["media"]["times"] if x["source"].startswith("Filesystem")))
        unknown=self.c.create_profile({"name":"Unknown DJI","offset_seconds":None})[-1]
        assigned=self.c.assign_profile(f["id"],unknown["id"])
        self.assertFalse(any("corrected_value" in x for x in assigned["media"]["times"]))
        self.assertEqual(Catalog.correct_time({"source":"Container: date","value":"2026-12-15T16:00:00"},profile)["timezone_status"],"unknown")

    def test_schema_stable_many_to_many_and_immutable_operations(self):
        f=self.c.add(str(self.copy(self.a)))
        with self.c.db() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            sessions=[uid(),uid()]
            for sid in sessions:
                db.execute("INSERT INTO sessions VALUES(?,?,?)",(sid,"Session",now()))
                db.execute("""INSERT INTO session_memberships(id,session_id,file_id,role,source_start_num,source_start_den,
                   offset_num,offset_den,status,provenance,manual_lock,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (uid(),sid,f["id"],"camera",0,1,1,25,"confirmed","manual",1,now()))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM session_memberships WHERE file_id=?",(f["id"],)).fetchone()[0],2)
            project,version,op=uid(),uid(),uid()
            db.execute("INSERT INTO projects VALUES(?,?,?)",(project,"Test","{}"))
            db.execute("INSERT INTO project_versions VALUES(?,?,?,?,?)",(version,project,None,"{}",now()))
            db.execute("INSERT INTO operations VALUES(?,?,?,?,?,?,?,?)",(op,project,version,None,1,"trim","{}",now()))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE operations SET kind='split' WHERE id=?",(op,))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM operations WHERE id=?",(op,))
        self.c.close();self.c=self.new()
        with self.c.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM session_memberships").fetchone()[0],2)

    def test_pause_cancel_retains_previous_records(self):
        self.copy(self.a);self.scan(self.a)
        self.copy(self.a,"camera/IMG_0002.MOV")
        gate=threading.Event()
        entered=threading.Event()
        def slow(path):
            entered.set();gate.wait(5)
            return self.probe(path)
        self.c.probe=slow
        self.c.scan_start(str(self.a),confirm_root=True)
        self.assertTrue(entered.wait(5))
        self.assertEqual(self.c.scan_control("pause")["status"],"paused")
        self.assertEqual(self.c.scan_control("cancel")["status"],"cancelling")
        gate.set();self.c.worker.join(10)
        self.assertEqual(self.c.scan_status()["status"],"cancelled")
        self.assertGreaterEqual(self.c.listing({})["total"],1)
        self.assertEqual(self.scan(self.a)["status"],"completed")

    def test_fixture_exclusion_and_future_schema_rejected(self):
        with self.assertRaises(CatalogError):self.c.add(str(FIXTURES/"camera/IMG_0001.MOV"))
        with self.c.db() as db:db.execute("PRAGMA user_version=999")
        with self.assertRaises(CatalogError):self.new()


if __name__=="__main__":
    unittest.main()
