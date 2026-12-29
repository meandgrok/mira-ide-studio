"""Unit tests for miraIDE Rosewood OS v0.1.0 endpoints, manifest, assets, and HIG static checks."""
from __future__ import annotations

import json
import re
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SYS_DIR = REPO / "prod" / "mira_sys"
if str(SYS_DIR) not in sys.path:
    sys.path.insert(0, str(SYS_DIR))

import server  # noqa: E402


class RosewoodUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = Path(tempfile.mkdtemp(prefix="mide_rw_ui_"))
        cls.real_bins = server.BINS_YAML
        server.BINS_YAML = cls.tmp / "bins.yaml"
        cls.proj = cls.tmp / "demo"
        (cls.proj / "sub").mkdir(parents=True)
        (cls.proj / "home.sky").write_text("title: Home\n---\n# Home\n", encoding="utf-8")
        (cls.proj / "notes.md").write_text("# Notes\n", encoding="utf-8")
        rd = cls.proj / "sub" / "journal.rosedoc"
        rd.mkdir()
        (rd / "file.md").write_text("# Journal\n", encoding="utf-8")
        server.add_bin(str(cls.proj), "Demo")
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.t = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.t.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()
        server.BINS_YAML = cls.real_bins
        import shutil
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def get(self, path: str) -> tuple[int, bytes]:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}") as r:
            return r.status, r.read()

    def test_manifest_and_drive_manual(self) -> None:
        m = json.loads((REPO / "rom.manifest").read_text(encoding="utf-8"))
        self.assertEqual(m["title"], "miraIDE")
        self.assertEqual(m["sku"], "mira.ide")
        self.assertEqual(m["version"], "0.1.1")
        self.assertEqual(m["cli"]["name"], "mide")
        self.assertEqual(m["cli"]["script"], "mide.py")
        self.assertEqual(m["drive"]["manual"], "DRIVE.md")
        self.assertTrue((REPO / "DRIVE.md").is_file())
        self.assertTrue((REPO / "mide.py").is_file())

    def test_rosewood_assets_served(self) -> None:
        for path in (
            "/rosewood.js",
            "/css/13-rosewood.css",
            "/assets/rosewood-action-icons-sprite.svg",
            "/assets/icons/dark/miraIDE_64.png",
            "/assets/icons/light/miraIDE_64.png",
        ):
            code, body = self.get(path)
            self.assertEqual(code, 200, path)
            self.assertGreater(len(body), 100, path)

    def test_search_and_cabinet_paths(self) -> None:
        code, raw = self.get("/api/search?bin=0&q=journal")
        self.assertEqual(code, 200)
        items = json.loads(raw)["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["rel"], "sub/journal.rosedoc")

        _, raw_rd = self.get("/api/page?bin=0&rel=sub/journal.rosedoc")
        self.assertTrue(json.loads(raw_rd)["cabinet_path"].endswith("journal.rosedoc"))

        _, raw_md = self.get("/api/page?bin=0&rel=notes.md")
        self.assertTrue(json.loads(raw_md)["cabinet_path"].endswith("notes.md"))

        _, raw_sky = self.get("/api/page?bin=0&rel=home.sky")
        self.assertEqual(json.loads(raw_sky)["cabinet_path"], "")

    def test_zero_native_dialogs_and_zero_title_tooltips(self) -> None:
        for rel in ("index.html", "app.js", "rosewood.js", "preview.html"):
            txt = (SYS_DIR / rel).read_text(encoding="utf-8")
            # No bare alert(, confirm(, prompt( (RW.confirm/RW.prompt/RW.alert are allowed)
            bare = re.findall(r"(?<!RW\.)(?<!RosewoodModal\.)\b(?:alert|confirm|prompt)\s*\(", txt)
            self.assertEqual(bare, [], f"Native dialog found in {rel}: {bare}")
            titles = re.findall(r"(?<!document\.)\btitle\s*=\s*[\"']", txt)
            self.assertEqual(titles, [], f"Native title= tooltip found in {rel}: {titles}")


if __name__ == "__main__":
    unittest.main()
