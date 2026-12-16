import hashlib
import http.client
import json
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from editing_dna.media import MediaError, inspect_media
from editing_dna.server import FIXTURES, LocalServer


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class MediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (FIXTURES / "manifest.json").is_file() or not shutil.which("ffprobe"):
            raise RuntimeError("Run python3 scripts/generate_fixtures.py and install FFprobe first.")
        cls.manifest = json.loads((FIXTURES / "manifest.json").read_text())

    def test_all_fixture_metadata_and_no_file_changes(self):
        for file in self.manifest["files"]:
            p = FIXTURES / file["path"]
            with self.subTest(path=file["path"]):
                before = (digest(p), p.stat().st_mtime_ns, p.stat().st_size)
                expected = file["expected"]
                if file["kind"] in {"xml", "invalid"}:
                    with self.assertRaises(MediaError):
                        inspect_media(str(p))
                else:
                    result = inspect_media(str(p))
                    self.assertEqual(result["has_video"], expected["video"])
                    self.assertEqual(result["has_audio"], expected["audio"])
                    self.assertAlmostEqual(float(result["format"]["duration"]), expected["duration"], delta=.06)
                    v = next((s for s in result["streams"] if s["codec_type"] == "video"), {})
                    a = next((s for s in result["streams"] if s["codec_type"] == "audio"), {})
                    for k in ("width", "height"):
                        if k in expected:
                            self.assertEqual(v[k], expected[k])
                    if "fps" in expected:
                        self.assertEqual(v["avg_frame_rate"], expected["fps"])
                    if "sample_rate" in expected:
                        self.assertEqual(int(a["sample_rate"]), expected["sample_rate"])
                self.assertEqual(before, (digest(p), p.stat().st_mtime_ns, p.stat().st_size))

    def test_metadata_time_provenance(self):
        camera = inspect_media(str(FIXTURES / "camera/IMG_0001.MOV"))
        audio = inspect_media(str(FIXTURES / "audio/DJI_0001.WAV"))
        converted = inspect_media(str(FIXTURES / "converted/IMG_0001.mp4"))
        self.assertTrue(any("10:00:01" in x["value"] and "Container" in x["source"] for x in camera["times"]))
        self.assertTrue(any("16:00:00" in x["value"] and "Container" in x["source"] for x in audio["times"]))
        self.assertFalse(any("creation_time" in x["source"] for x in converted["times"]))

    def test_name_collision(self):
        a,b = (FIXTURES/"camera/IMG_0001.MOV", FIXTURES/"camera_other/IMG_0001.MOV")
        self.assertEqual(a.name,b.name)
        self.assertNotEqual(digest(a),digest(b))
        self.assertNotEqual(inspect_media(str(a))["path"],inspect_media(str(b))["path"])

    def test_readonly_and_unicode_path(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"Häkel Aufnahme.MOV"
            shutil.copyfile(FIXTURES/"camera/IMG_0001.MOV", p)
            p.chmod(0o444)
            before=digest(p)
            self.assertTrue(inspect_media(str(p))["has_video"])
            self.assertEqual(before,digest(p))
            self.assertEqual(p.stat().st_mode & 0o777, 0o444)

    def test_invalid_missing_path_and_extension(self):
        for value in [None,"", [], "relative.mov", "https://example.com/a.mp4", "/nonexistent.mov",
                      str(FIXTURES/"xml/old_project.fcpxml"), str(FIXTURES/"camera")]:
            with self.subTest(path=value):
                with self.assertRaises(MediaError):
                    inspect_media(value)

    def test_dependency_missing(self):
        with patch("editing_dna.media.executable", return_value=None):
            with self.assertRaisesRegex(MediaError,"FFprobe is missing"):
                inspect_media(str(FIXTURES/"camera/IMG_0001.MOV"))


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.server = LocalServer(0, database=Path(cls.temp.name)/"db/catalog.sqlite3")
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        cls.temp.cleanup()

    def request(self, method, route, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=10)
        try:
            c.request(method,route,body=body,headers=headers or {})
            r=c.getresponse()
            return r.status,r.read(),dict(r.getheaders())
        finally:
            c.close()

    def post(self, route, data, **extra):
        headers={"Content-Type":"application/json","Origin":self.server.origin,"X-Editing-DNA-Token":self.server.token}
        headers.update(extra)
        return self.request("POST",route,json.dumps(data),headers)

    def test_static_and_status(self):
        for path in ["/","/style.css","/app.js"]:
            status, body, headers = self.request("GET",path)
            self.assertEqual(status,200)
            self.assertGreater(len(body),100)
            self.assertIn("Content-Security-Policy",headers)
        status,body,_=self.request("GET","/api/status")
        self.assertEqual(status,200)
        data=json.loads(body)
        self.assertEqual(data["version"],"0.0.2.2")
        self.assertTrue(data["samples"])
        self.assertEqual(data["token"], self.server.token)

    def test_local_inspect(self):
        status,body,_=self.post("/api/inspect", {"path":str(FIXTURES/"camera/IMG_0001.MOV")})
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)["media"]["name"],"IMG_0001.MOV")

    def test_error_response(self):
        status,body,_=self.post("/api/inspect", {"path":str(FIXTURES/"errors/damaged.mp4")})
        self.assertEqual(status,422)
        self.assertIn("error",json.loads(body))

    def test_reject_cross_origin_and_missing_token(self):
        for headers in [{"Origin":"https://example.com"},{"X-Editing-DNA-Token":""},{"Origin":"null"}]:
            status,_,_=self.post("/api/inspect",{"path":str(FIXTURES/"camera/IMG_0001.MOV")},**headers)
            self.assertEqual(status,403)

    def test_host_and_no_arbitrary_static_files(self):
        status,_,_=self.request("GET","/api/status",headers={"Host":"attacker.example"})
        self.assertEqual(status,403)
        status,_,_=self.request("GET","/../TODO.md")
        self.assertEqual(status,404)

    def test_catalog_http_persistence_and_security(self):
        folder=Path(self.temp.name)/"http-media"
        folder.mkdir(exist_ok=True)
        media=folder/"HTTP sample.MOV"
        shutil.copyfile(FIXTURES/"camera/IMG_0001.MOV",media)
        before=digest(media)
        status,body,_=self.post("/api/catalog/add",{"path":str(media)})
        self.assertEqual(status,200)
        entry=json.loads(body)["result"]
        self.assertEqual(entry["name"],media.name)
        status,body,_=self.post("/api/catalog/list",{"q":"HTTP sample"})
        self.assertEqual(json.loads(body)["result"]["total"],1)
        for route in ["list","entry","volumes","scan","profile-create","cancel"]:
            status,_,_=self.post("/api/catalog/"+route,{"id":entry["id"],"path":str(folder)}, **{"X-Editing-DNA-Token":""})
            self.assertEqual(status,403)
        status,body,_=self.post("/api/catalog/scan",{"path":str(folder)})
        self.assertEqual(status,200)
        self.server.catalog.worker.join(10)
        status,body,_=self.post("/api/catalog/scan-status",{})
        self.assertEqual(json.loads(body)["result"]["reused"],1)
        self.assertEqual(digest(media),before)
        status,_,_=self.post("/api/catalog/add",{"path":str(FIXTURES/"camera/IMG_0001.MOV")})
        self.assertEqual(status,422)

    def test_single_operation(self):
        self.server.work_lock.acquire()
        try:
            status,_,_=self.post("/api/inspect",{"path":str(FIXTURES/"camera/IMG_0001.MOV")})
            self.assertEqual(status,409)
        finally:
            self.server.work_lock.release()


if __name__=="__main__":
    unittest.main()
