"""Regression cases for secure range playback and per-run persistent audit data."""
import hashlib
import http.client
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from editing_dna.catalog import Catalog, CatalogError, SCHEMA, now
from editing_dna.migration import V2
from editing_dna.playback import byte_range
from editing_dna.server import FIXTURES, LocalServer
from editing_dna.volumes import Volume


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


class PlaybackHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name).resolve()
        self.drive=self.root/"Drive"
        self.drive.mkdir()
        self.db=self.root/"database/catalog.sqlite3"
        self.key="uuid:original"
        self.catalog=Catalog(self.db,volume_provider=self.provider,fixtures=FIXTURES,discover=lambda:[])
        self.server=LocalServer(0,catalog=self.catalog)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join(3);self.temp.cleanup()

    def provider(self,path):
        p=Path(path).resolve(strict=True)
        if p==self.drive or self.drive in p.parents:
            return Volume(self.key,self.drive,"Synthetic drive","uuid","exfat",location="external")
        raise OSError("Unavailable")

    def copy(self,fixture,name=None):
        target=self.drive/(name or Path(fixture).name)
        shutil.copyfile(FIXTURES/fixture,target)
        return target

    def request(self,method,route,data=None,headers=None):
        connection=http.client.HTTPConnection(self.server.host,timeout=10)
        try:
            if method=="POST":
                headers={"Content-Type":"application/json","Origin":self.server.origin,
                         "X-Editing-DNA-Token":self.server.token,**(headers or {})}
            connection.request(method,route,json.dumps(data) if data is not None else None,headers or {})
            response=connection.getresponse()
            return response.status,response.read(),dict(response.getheaders())
        finally:
            connection.close()

    def test_project_api_auth_and_reversible_links(self):
        media = self.catalog.add(str(self.copy("camera/IMG_0001.MOV")))
        export = {"path": str(FIXTURES/"xml/old_project.fcpxml")}
        prefix = "/api/catalog/xml-"
        self.assertEqual(self.request("GET", "/projects.js")[0], 200)
        self.assertEqual(self.request("POST", prefix+"import", export,
                         {"X-Editing-DNA-Token": "bad"})[0], 403)

        def post(route, data):
            status, body, _ = self.request("POST", prefix+route, data)
            self.assertEqual(status, 200, body)
            return json.loads(body)["result"]

        selection = {"import_id": post("import", export)["id"]}
        self.assertEqual(post("imports", {})[0]["assets"], 1)
        self.assertEqual(post("clips", dict(selection, index=0))["total"], 1)
        link = dict(selection, ref="r2", confirm=True)
        self.assertEqual(self.request("POST", prefix+"link", link)[0], 422)
        self.assertTrue(post("link", dict(link, file_id=media["id"]))["linked"])
        self.assertEqual(post("project", selection)["assets"][0]["status"], "confirmed")
        self.assertFalse(post("link", dict(link, file_id=None))["linked"])

    def ticket(self,p):
        entry=self.catalog.add(str(p))
        status,body,_=self.request("POST","/api/catalog/preview",{"id":entry["id"]})
        self.assertEqual(status,200,body)
        return entry,json.loads(body)["result"]["url"]

    def scan(self,mode="smart"):
        job=self.catalog.scan_start(str(self.drive),mode=mode,confirm_root=True)
        self.catalog.worker.join(10)
        self.assertFalse(self.catalog.worker.is_alive())
        self.assertEqual(self.catalog.scan_status()["status"],"completed")
        return job["id"]

    def test_video_range_head_and_original_integrity(self):
        p=self.copy("converted/IMG_0001.mp4","Long ünicode video.mp4")
        p.chmod(0o444)
        before=(digest(p),p.stat().st_mtime_ns,p.stat().st_mode)
        entry,url=self.ticket(p)
        original=p.read_bytes()
        self.assertNotIn(p.name,url)
        status,body,head=self.request("GET",url,headers={"Range":"bytes=11-53"})
        self.assertEqual((status,body),(206,original[11:54]))
        self.assertEqual(head["Content-Range"],f"bytes 11-53/{len(original)}")
        self.assertEqual(head["Content-Type"],"video/mp4")
        self.assertEqual(head["Accept-Ranges"],"bytes")
        self.assertEqual(head["Cross-Origin-Resource-Policy"],"same-origin")
        status,body,head=self.request("HEAD",url)
        self.assertEqual((status,body,head["Content-Length"]),(200,b"",str(len(original))))
        for value,expected in [("bytes=-32",original[-32:]),("bytes=30-",original[30:])]:
            status,body,_=self.request("GET",url,headers={"Range":value})
            self.assertEqual((status,body),(206,expected))
        self.assertEqual(self.request("GET",url)[:2],(200,original))
        for value in ["bytes=0-1,4-5","bytes=99-1","bytes=-0","bytes=99999999999-"]:
            status,_,head=self.request("GET",url,headers={"Range":value})
            self.assertEqual(status,416)
            self.assertEqual(head["Content-Range"],f"bytes */{len(original)}")
        self.assertEqual(before,(digest(p),p.stat().st_mtime_ns,p.stat().st_mode))
        self.assertEqual(entry["location"],"external")
        self.assertEqual(self.catalog.listing({})["items"][0]["location"],"external")

    def test_video_and_audio_decode_over_actual_http(self):
        for fixture,kind in [("converted/IMG_0001.mp4","video"),("audio/DJI_0001.WAV","audio")]:
            p=self.copy(fixture)
            entry,url=self.ticket(p)
            self.assertEqual(entry["kind"],kind)
            expected="video/mp4" if kind=="video" else "audio/wav"
            self.assertEqual(self.request("HEAD",url)[2]["Content-Type"],expected)
            before=digest(p)
            result=subprocess.run(["ffmpeg","-v","error","-nostdin","-ss","1","-i",self.server.origin+url,
                                   "-t","0.5","-f","null","-"],capture_output=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr.decode())
            self.assertEqual(digest(p),before)

    def test_token_origin_path_xml_and_offline(self):
        p=self.copy("camera/IMG_0001.MOV")
        entry,url=self.ticket(p)
        for headers in [{"X-Editing-DNA-Token":""},{"Origin":"https://unrelated.example"}]:
            self.assertEqual(self.request("POST","/api/catalog/preview",{"id":entry["id"]},headers)[0],403)
        self.assertEqual(self.request("GET",url,headers={"Sec-Fetch-Site":"cross-site"})[0],403)
        self.assertEqual(self.request("GET",url,headers={"Host":"unrelated.example"})[0],403)
        self.assertEqual(self.request("GET","/api/preview/"+str(p))[0],404)
        self.assertEqual(self.request("POST","/api/catalog/preview",{"path":str(p)})[0],422)
        x=self.drive/"project.fcpxml";x.write_text("<fcpxml/>")
        xml=self.catalog.add(str(x))
        self.assertEqual(self.request("POST","/api/catalog/preview",{"id":xml["id"]})[0],422)
        self.key="uuid:replacement"
        self.assertEqual(self.request("POST","/api/catalog/preview",{"id":entry["id"]})[0],422)
        self.catalog.refresh_volumes()
        self.assertEqual(self.catalog.get_file(entry["id"])["availability"],"offline")
        self.assertEqual(self.request("POST","/api/catalog/preview",{"id":entry["id"]})[0],422)
        p.rename(self.drive/"removed.mov")
        self.assertEqual(self.request("GET",url)[0],410)

    def test_changed_media_ticket_rejected(self):
        p=self.copy("camera/IMG_0001.MOV")
        entry,url=self.ticket(p)
        p.write_bytes(b"changed")
        self.assertEqual(self.request("GET",url)[0],404)
        self.assertEqual(self.request("POST","/api/catalog/preview",{"id":entry["id"]})[0],422)

    def test_inspected_sample_preview_and_csp(self):
        status,body,_=self.request("POST","/api/inspect",{"path":str(FIXTURES/"camera/IMG_0001.MOV")})
        self.assertEqual(status,200)
        url=json.loads(body)["preview"]["url"]
        self.assertEqual(self.request("GET",url,headers={"Range":"bytes=0-15"})[0],206)
        self.assertIn("media-src 'self'",self.request("GET","/")[2]["Content-Security-Policy"])

    def test_history_counts_and_snapshots_survive_restart(self):
        p=self.copy("camera/IMG_0001.MOV")
        first=self.scan()
        second=self.scan("folder")
        shutil.copyfile(FIXTURES/"camera/IMG_0002.MOV",p)
        self.copy("audio/DJI_0001.WAV")
        third=self.scan()
        out=self.catalog.scan_history()["items"]
        self.assertEqual([x["id"] for x in out],[third,second,first])
        self.assertEqual([(x["added"],x["updated"],x["reused"],x["mode"]) for x in out],
                         [(1,1,0,"smart"),(0,0,1,"folder"),(1,0,0,"smart")])
        self.assertEqual(out[0]["source_path"],str(self.drive))
        self.assertEqual(out[0]["seen"],2)
        with self.catalog.db() as db:
            sid=db.execute("SELECT id FROM scan_sources").fetchone()[0]
            db.execute("INSERT INTO scan_runs(id,source_id,started_at,status) VALUES('legacy',?,?,'completed')",(sid,"2001-01-01T12:00:00+00:00"))
        reopened=Catalog(self.db,volume_provider=self.provider,discover=lambda:[])
        try:
            results=reopened.scan_history()["items"]
            self.assertEqual(len(results),4)
            self.assertEqual(results[0]["id"],third)
            self.assertIsNone(results[-1]["mode"]);self.assertIsNone(results[-1]["added"])
            self.assertFalse(results[-1]["historical_location_known"])
        finally:reopened.close()
        status,body,_=self.request("POST","/api/catalog/history",{"page":0})
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)["result"]["total"],4)

    def test_v2_additive_extension_legacy_rows_preserved(self):
        path=self.root/"legacy/catalog.sqlite3";path.parent.mkdir()
        with sqlite3.connect(path) as old:
            old.executescript(SCHEMA+V2+"PRAGMA user_version=2;")
            old.execute("INSERT INTO volumes VALUES('v','uuid:original','Drive',?,'uuid','exfat',1,NULL,?)",(str(self.drive),now()))
            old.execute("INSERT INTO scan_sources(id,volume_id,relative_path) VALUES('s','v','.')")
            old.execute("INSERT INTO scan_runs(id,source_id,started_at,status,seen,probed,reused) VALUES('r','s',?,'completed',7,3,4)",(now(),))
        new=Catalog(path,volume_provider=self.provider,discover=lambda:[])
        try:
            history=new.scan_history()["items"][0]
            self.assertEqual((history["seen"],history["probed"],history["reused"]),(7,3,4))
            self.assertIsNone(history["added"]);self.assertIsNone(history["updated"])
            with new.db() as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],2)
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])
        finally:new.close()

    def test_history_pagination_and_interruption(self):
        self.copy("camera/IMG_0001.MOV");self.scan()
        with self.catalog.db() as db:
            sid=db.execute("SELECT id FROM scan_sources").fetchone()[0]
            for i in range(25):
                db.execute("INSERT INTO scan_runs(id,source_id,started_at,status) VALUES(?,?,?,'cancelled')",
                           (f"old-{i:02}",sid,f"2001-01-{i+1:02}T00:00:00+00:00"))
        one,two=self.catalog.scan_history(0),self.catalog.scan_history(1)
        self.assertEqual((one["total"],len(one["items"]),len(two["items"])),(26,20,6))
        self.assertFalse({x["id"] for x in one["items"]}&{x["id"] for x in two["items"]})
        with self.assertRaises(CatalogError):self.catalog.scan_history(-1)


if __name__=="__main__":
    unittest.main()
