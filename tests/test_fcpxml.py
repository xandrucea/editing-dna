"""Read-only XML import and local relinking using synthetic media only."""
import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from editing_dna.catalog import Catalog, CatalogError
from editing_dna.fcpxml import read_export
from editing_dna.relink import Relinker
from editing_dna.server import FIXTURES
from editing_dna.volumes import Volume


def digest(path):
    return hashlib.sha256(path.read_bytes()).digest()


class ProjectTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.drive = self.root / "External"
        self.drive.mkdir()
        self.key = "uuid:test"
        self.xml = self.root / "Export.fcpxml"
        shutil.copyfile(FIXTURES / "xml/old_project.fcpxml", self.xml)
        self.database = self.root / "db/catalog.sqlite3"
        self.restart()

    def restart(self):
        self.catalog = Catalog(self.database, fixtures=FIXTURES, discover=lambda: [],
                               volume_provider=self.volume)
        self.links = Relinker(self.catalog)

    def volume(self, path):
        return Volume(self.key, self.drive, "Example", "uuid", "exfat", location="external")

    def add(self, source="camera/IMG_0001.MOV", target=None):
        path = self.drive / (target or source)
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURES / source, path)
        return self.catalog.add(str(path))

    def load(self):
        self.ident = self.links.import_file(str(self.xml))["id"]
        return self.asset()

    def asset(self):
        return self.links.project(self.ident)["assets"][0]

    def test_old_export_moved_media_and_restart(self):
        original = digest(self.xml)
        record = self.add()
        path = Path(record["path"])
        content = digest(path)
        asset = self.load()
        self.assertEqual(asset["status"], "likely")
        self.assertIsNone(asset["chosen"])
        self.assertIn("Duration", asset["candidates"][0]["reasons"])
        self.assertNotIn("Original path", asset["candidates"][0]["reasons"])
        self.assertEqual(asset["source_end"], "3s")
        clip = self.links.clips(self.ident, 0, 0)["items"][0]
        self.assertEqual((clip["source_end"], clip["parent_end"]), ("3s", "2s"))
        with self.assertRaises(CatalogError):
            self.links.link(self.ident, "r2", record["id"], False)
        self.links.link(self.ident, "r2", record["id"], True)
        self.restart()
        self.assertEqual(self.links.import_file(str(self.xml)), {"existing": True, "id": self.ident})
        self.assertEqual(self.asset()["status"], "confirmed")
        self.assertEqual(len(self.links.imports()), 1)
        self.assertEqual(self.catalog.get_file(record["id"])["path"], str(path))
        self.links.link(self.ident, "r2", None, True)
        self.assertIsNone(self.asset()["chosen"])
        self.assertEqual((original, content), (digest(self.xml), digest(path)))
        with self.catalog.db() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_real_name_collision_and_conversion(self):
        self.add()
        self.add("camera_other/IMG_0001.MOV")
        self.add("converted/IMG_0001.mp4")
        a = self.load()
        self.assertEqual(a["status"], "ambiguous")
        self.assertIsNone(a["chosen"])
        self.assertEqual(a["candidate_count"], 3)
        mp4 = next(c for c in a["candidates"] if c["name"].endswith("mp4"))
        self.assertIn("Resolution", mp4["conflicts"])
        self.assertIn("Same stem / possible conversion", mp4["reasons"])

    def test_no_automatic_match_on_name_or_path(self):
        item = self.add()
        self.xml.write_text('<fcpxml version="1.8"><resources><asset id="a" src="' +
                            Path(item["path"]).as_uri() + '"/></resources></fcpxml>')
        a = self.load()
        self.assertEqual(a["status"], "ambiguous")
        self.assertIsNone(a["chosen"])
        self.assertIn("Original path", a["candidates"][0]["reasons"])

    def test_drive_unavailable_identity_and_modified_file(self):
        item = self.add()
        self.load()
        self.key = "uuid:another"
        with self.assertRaises(CatalogError):
            self.links.link(self.ident, "r2", item["id"], True)
        self.key = "uuid:test"
        self.links.link(self.ident, "r2", item["id"], True)
        with self.catalog.db() as db:
            db.execute("UPDATE volumes SET online=0")
        self.assertEqual(self.asset()["status"], "offline")
        with self.assertRaises(CatalogError):
            self.links.link(self.ident, "r2", item["id"], True)
        with self.catalog.db() as db:
            db.execute("UPDATE volumes SET online=1")
            db.execute("UPDATE files SET present=0")
        self.assertEqual(self.asset()["status"], "missing")
        with self.catalog.db() as db:
            db.execute("UPDATE files SET present=1,mtime_ns=mtime_ns+100")
        self.assertEqual(self.asset()["status"], "ambiguous")
        with self.assertRaises(CatalogError):
            self.links.link(self.ident, "r2", item["id"], True)

    def test_renamed_media_and_new_snapshot(self):
        item = self.add(target="Wildlife/Take 13.MOV")
        self.assertEqual(self.load()["status"], "missing")
        first = self.ident
        hits = self.links.search(first, "r2", "WILDlife", 0)
        self.assertEqual(hits["items"][0]["id"], item["id"])
        self.links.link(first, "r2", item["id"], True)
        self.assertEqual(self.asset()["status"], "confirmed")
        self.xml.write_text(self.xml.read_text().replace("Old project", "Revised"))
        self.assertIsNone(self.load()["chosen"])
        self.assertNotEqual(first, self.ident)
        self.assertEqual(self.links.project(first)["assets"][0]["chosen"], item["id"])

    def test_duplicate_comparison_is_explicit(self):
        a = self.add()
        b = self.add(target="Backup/IMG_0001.MOV")
        c = self.add("converted/IMG_0001.mp4")
        self.load()
        self.assertEqual(self.links.compare(a["id"], b["id"]), {"identical": True, "method": "SHA-256"})
        self.assertFalse(self.links.compare(a["id"], c["id"])["identical"])
        with self.assertRaises(CatalogError):
            self.links.compare(a["id"], a["id"])
        self.assertIsNone(self.asset()["chosen"])

    def test_bundle_representations_and_fractional_timing(self):
        bundle = self.root / "Sample.fcpxmld"
        bundle.mkdir()
        (bundle / "Info.fcpxml").write_text('''<!DOCTYPE fcpxml><fcpxml version="1.11"><resources>
        <asset id="a" format="f"><media-rep kind="proxy-media" src="file:///Proxy.mov"/>
        <media-rep kind="original-media" src="file://localhost/Media/Take%201.MOV"/></asset>
        <asset id="b"><media-rep kind="proxy-media" src="file:///Proxy.mov"/></asset>
        <format id="f" frameDuration="1001/30000s"/></resources>
        <project name="Cut"><sequence tcStart="3600s" duration="1s"><spine>
        <asset-clip ref="a" start="1/2s" offset="1/3s" duration="1/3s" videoRole="video">
        <audio-channel-source role="dialogue" srcCh="1"/>
        <audio ref="b" role="music" duration="1s" start="0s"><timeMap/></audio>
        </asset-clip></spine></sequence></project></fcpxml>''')
        doc = read_export(str(bundle))
        a, b = doc["assets"]
        self.assertEqual(a["filename"], "Take 1.MOV")
        self.assertEqual(a["video_format"]["fps"], "30000/1001")
        self.assertTrue(b["proxy_only"])
        self.assertIsNone(b["path"])
        t = doc["timelines"][0]
        self.assertEqual(t["tc_end"], "3601s")
        u, v = t["clips"]
        self.assertEqual((u["source_end"], u["parent_end"]), ("5/6s", "2/3s"))
        self.assertEqual(u["channels"][0]["role"], "dialogue")
        self.assertIsNone(v["source_end"])
        self.assertEqual((v["role"], v["depth"]), ("music", 1))

    def test_untrusted_or_invalid_input_never_creates_import(self):
        for text in ['<fcpxml>', '<xmeml/>', '<fcpxml version="2.0"/>',
                     '<!DOCTYPE fcpxml SYSTEM "file:///missing"><fcpxml version="1.7"/>',
                     '<!DOCTYPE fcpxml [<!ENTITY bad "text">]><fcpxml version="1.8"><resources><asset id="&bad;"/></resources></fcpxml>',
                     '<fcpxml version="1.7"><resources><asset id="x"/><asset id="x"/></resources></fcpxml>',
                     '<fcpxml version="1.7"><resources><asset id="x" duration="1/0s"/></resources></fcpxml>']:
            with self.subTest(text=text):
                self.xml.write_bytes(text.encode("utf-16"))
                with self.assertRaises(CatalogError):
                    self.load()
        self.assertEqual(self.links.imports(), [])

    def test_size_and_library_boundaries(self):
        with patch("editing_dna.fcpxml.MAX_BYTES", 20), self.assertRaises(CatalogError):
            self.load()
        library = self.root / "Private.fcpbundle"
        library.mkdir()
        nested = library / "Project.fcpxml"
        shutil.copyfile(self.xml, nested)
        alias = self.root / "Alias.fcpxml"
        alias.symlink_to(self.xml)
        for file in (alias, nested, library, self.root / "Missing.fcpxmld"):
            with self.assertRaises(CatalogError):
                self.links.import_file(str(file))

    def test_version_warning_and_pagination(self):
        self.xml.write_text('<fcpxml version="1.99"><resources>' + ''.join(
            f'<asset id="item{i}" src="https://invalid.example/Take.mov"/>' for i in range(26)
        ) + '</resources></fcpxml>')
        self.assertIsNone(self.load()["path"])
        page = self.links.project(self.ident, 1)
        self.assertTrue(page["warnings"])
        self.assertEqual([x["id"] for x in page["assets"]], ["item25"])
        with self.assertRaises(CatalogError):
            self.links.project(self.ident, -1)
