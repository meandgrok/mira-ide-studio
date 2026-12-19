"""mira.ide VIZLIVE2 (20261113): every sheet the preview wears follows its file, live.
A bin's style.viz / .css kept by anything (mira's KEEP, another editor), a sheet it @imports, a drawer coat: the
preview window learns from /api/pv-last's per-sheet stamps and swaps just that sheet; an @import gets the parent's
?live / ?v so it is fetched fresh (and as unsaved text while typed in); the paint key no longer carries ?v=<mtime>,
so a kept sheet does not force a page reload on the next paint.
Run from MIRA-IDE: python -m unittest discover -s tests. Uses a scratch bin in %TEMP% only, removed after."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

SYS = Path(__file__).resolve().parent.parent / "prod" / "mira_sys"
sys.path.insert(0, str(SYS))
import server  # noqa: E402


class VizLive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="mide-vizlive-"))
        cls.bin = cls.tmp / "scratch-site"
        (cls.bin / "parts").mkdir(parents=True)
        (cls.bin / "home.sky").write_text("---\ntitle: Front\n---\n# Front\n\nhello\n", encoding="utf-8")
        (cls.bin / "style.viz").write_text('@import "parts/theme.css";\n@import url(https://example.test/x.css);\n'
                                           "h1 { color: red; }\n", encoding="utf-8")
        (cls.bin / "parts" / "theme.css").write_text("@import url('/site/0/parts/deep.css');\np { color: blue; }\n",
                                                     encoding="utf-8")
        (cls.bin / "parts" / "deep.css").write_text("em { color: green; }\n", encoding="utf-8")
        (cls.bin / "fonts.css").write_text("b { color: teal; }\n", encoding="utf-8")
        cls.real_bins = server.BINS_YAML
        server.BINS_YAML = cls.tmp / "bins.yaml"  # never the real bins.yaml
        server.write_bins([{"name": "scratch", "root": str(cls.bin)}])
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        server.BINS_YAML = cls.real_bins
        with server.PV_LOCK:
            server.PV_SHEET.update(seq=server.PV_SHEET["seq"] + 1, name="", href="", text=None)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def call(self, path, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}",
                                     data=None if body is None else json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def j(self, path, body=None):
        code, b = self.call(path, body)
        return code, json.loads(b.decode("utf-8"))

    def paint(self):
        code, r = self.j("/api/preview", {"bin": 0, "rel": "home.sky", "headers": "title: Front", "markdown": "# Front\n\nhello\n"})
        self.assertEqual(code, 200, r)
        return self.j("/api/pv-last?since=0")[1]

    def touch(self, f: Path, text: str):
        st = f.stat()
        f.write_text(text, encoding="utf-8")
        os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))  # a later stamp even on coarse clocks

    def test_1_sheets_worn_include_imports(self):
        out = self.paint()
        disk = out["disk"]
        for h in ("/site/0/style.viz", "/site/0/parts/theme.css", "/site/0/parts/deep.css"):
            self.assertIn(h, disk)
            self.assertTrue(disk[h])
        self.assertFalse(any("example.test" in h for h in disk), "a remote @import is not ours")
        self.assertIn("/base.css", disk)

    def test_2_a_save_from_anywhere_moves_the_stamp(self):
        before = self.paint()["disk"]
        self.touch(self.bin / "style.viz", (self.bin / "style.viz").read_text(encoding="utf-8").replace("red", "lime"))
        self.touch(self.bin / "parts" / "deep.css", "em { color: olive; }\n")
        after = self.j("/api/pv-last?since=999999")[1]["disk"]
        self.assertNotEqual(before["/site/0/style.viz"], after["/site/0/style.viz"])
        self.assertNotEqual(before["/site/0/parts/deep.css"], after["/site/0/parts/deep.css"])
        self.assertEqual(before["/site/0/parts/theme.css"], after["/site/0/parts/theme.css"])

    def test_3_key_does_not_change_when_a_sheet_is_kept(self):
        k1 = self.paint()["key"]
        self.touch(self.bin / "style.viz", (self.bin / "style.viz").read_text(encoding="utf-8") + "/* kept */\n")
        k2 = self.paint()["key"]
        self.assertEqual(k1, k2, "same page, same sheets: the window swaps the body, no reload")
        self.assertNotIn("?v=", k1)

    def test_4_imports_carry_the_query_and_live_text(self):
        code, b = self.call("/site/0/style.viz?live=7&v=l7.3")
        css = b.decode("utf-8")
        self.assertEqual(code, 200)
        self.assertIn('@import "parts/theme.css?live=7&v=l7.3";', css)
        self.assertIn("https://example.test/x.css)", css)
        self.assertNotIn("x.css?live", css)
        code, r = self.j("/api/pv-sheet", {"bin": 0, "rel": "parts/theme.css", "text": "p { color: purple; }\n"})
        self.assertEqual(code, 200)
        code, b = self.call("/site/0/parts/theme.css?live=7&v=l7.3")
        self.assertEqual(b.decode("utf-8"), "p { color: purple; }\n", "the imported sheet being typed in: unsaved text")
        code, b = self.call("/site/0/parts/theme.css?v=s1")
        self.assertIn("/site/0/parts/deep.css?v=s1", b.decode("utf-8"), "kept text, query handed on")
        self.assertIn("p { color: blue; }", b.decode("utf-8"))
        self.j("/api/pv-sheet", {"bin": 0, "rel": "parts/theme.css", "text": None})

    def test_5_a_bin_sheet_never_answers_for_a_drawer_sheet_of_the_same_name(self):
        if not (server.styles_dir() / "fonts.css").is_file():
            self.skipTest("no drawer fonts.css here")
        self.j("/api/pv-sheet", {"bin": 0, "rel": "fonts.css", "text": "b { color: crimson; }\n"})
        code, b = self.call("/styles/fonts.css?live=1")
        self.assertEqual(code, 200)
        self.assertNotIn("crimson", b.decode("utf-8", errors="replace"))
        code, b = self.call("/site/0/fonts.css?live=1")
        self.assertEqual(b.decode("utf-8"), "b { color: crimson; }\n")
        self.j("/api/pv-sheet", {"bin": 0, "rel": "fonts.css", "text": None})

    def test_6_sheet_file_stays_inside(self):
        self.assertIsNone(server.pv_sheet_file("/site/0/../../etc/passwd.css"))
        self.assertIsNone(server.pv_sheet_file("/site/0/home.sky"))
        self.assertIsNone(server.pv_sheet_file("https://example.test/a.css"))
        self.assertEqual(server.pv_sheet_file("/site/0/style.viz?v=1"), (self.bin / "style.viz").resolve())

    def test_7_preview_window_follows_stamps(self):
        html = (SYS / "preview.html").read_text(encoding="utf-8")
        for bit in ("followDisk(j)", "swapParents", "j.disk", "__MIRA_PV_BUILD__", "mira-mode"):
            self.assertIn(bit, html)


if __name__ == "__main__":
    unittest.main()
