"""mira.ide VIZCSS (20261113): a bin builds the same site files as be.imported (.viz / .css sheets, _shell.sky).
Run from MIRA-IDE: python -m unittest discover -s tests. Uses a scratch bin in %TEMP% only, removed after."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

SYS = Path(__file__).resolve().parent.parent / "prod" / "mira_sys"
sys.path.insert(0, str(SYS))
import server  # noqa: E402


class VizCss(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="mide-vizcss-"))
        cls.bin = cls.tmp / "scratch-site"
        cls.bin.mkdir()
        cls.lore = cls.tmp / "lore-bin"
        cls.lore.mkdir()
        (cls.lore / "home.sky").write_text("# Lore\n", encoding="utf-8")
        cls.real_bins = server.BINS_YAML
        server.BINS_YAML = cls.tmp / "bins.yaml"  # never the real bins.yaml
        server.write_bins([{"name": "scratch", "root": str(cls.bin)},
                           {"name": "lore", "root": str(cls.lore)}])
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        server.BINS_YAML = cls.real_bins
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def call(self, path, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}",
                                     data=None if body is None else json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.headers.get("Content-Type", ""), r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Content-Type", ""), e.read()

    def j(self, path, body=None):
        code, _, b = self.call(path, body)
        return code, json.loads(b.decode("utf-8"))

    def test_1_new_files_like_be_imported(self):
        code, r = self.j("/api/fs/new", {"bin": 0, "dir": "", "name": "style.viz", "ext": ".sky"})
        self.assertEqual((code, r["kind"], r["rel"]), (200, "viz", "style.viz"))
        self.assertEqual((self.bin / "style.viz").read_bytes(), b"/* style.viz */\n:root {\n}\n")
        code, r = self.j("/api/fs/new", {"bin": 0, "dir": "", "name": "extra", "ext": ".css"})
        self.assertEqual((code, r["kind"]), (200, "css"))
        code, r = self.j("/api/fs/new", {"bin": 0, "dir": "", "name": "_shell.sky", "ext": ""})
        self.assertEqual((code, r["kind"]), (200, "sky"))
        self.assertIn(b"<insert: paper>", (self.bin / "_shell.sky").read_bytes())
        self.j("/api/fs/mkdir", {"bin": 0, "dir": "", "name": "fic"})
        (self.bin / "_shell.sky").write_bytes(b"<header site>\r\n# Top\r\n</>\r\n<main page>\r\n<insert: paper>\r\n</>\r\n")
        code, r = self.j("/api/fs/new", {"bin": 0, "dir": "fic", "name": "_shell.sky"})
        self.assertEqual((self.bin / "fic" / "_shell.sky").read_bytes(), (self.bin / "_shell.sky").read_bytes())  # copy, eol kept
        code, r = self.j("/api/fs/new", {"bin": 0, "dir": "", "name": "style.viz"})
        self.assertEqual(code, 409)  # never over an existing file
        self.assertFalse(any(b"\xef\xbb\xbf" == p.read_bytes()[:3] for p in self.bin.rglob("*") if p.is_file()))

    def test_2_tree_kinds_and_rename(self):
        code, r = self.j("/api/ls?bin=0&rel=")
        kinds = {i["name"]: i["kind"] for i in r["items"]}
        self.assertEqual((kinds["style.viz"], kinds["extra.css"], kinds["_shell.sky"]), ("viz", "css", "sky"))
        code, r = self.j("/api/fs/rename", {"bin": 0, "rel": "extra.css", "name": "more"})
        self.assertEqual(r["rel"], "more.css")  # X.css stays a sheet

    def test_3_css_face_open_keep(self):
        code, r = self.j("/api/site-sheet?bin=0&rel=style.viz")
        self.assertEqual((code, r["name"]), (200, "style.viz"))
        code, k = self.j("/api/site-sheet", {"bin": 0, "rel": "style.viz", "sha": r["sha"], "text": ":root { --ink: #c00; }\nbody { color: var(--ink); }\n"})
        self.assertTrue(k["ok"])
        code, k2 = self.j("/api/site-sheet", {"bin": 0, "rel": "style.viz", "sha": r["sha"], "text": "x"})
        self.assertEqual(code, 409)  # changed on disk since it was opened
        (self.bin / "fic" / "style.viz").write_bytes(b"p {\r\n  color: blue;\r\n}\r\n")
        code, r = self.j("/api/site-sheet?bin=0&rel=fic/style.viz")
        self.j("/api/site-sheet", {"bin": 0, "rel": "fic/style.viz", "sha": r["sha"], "text": "p {\n  color: green;\n}\n"})
        self.assertEqual((self.bin / "fic" / "style.viz").read_bytes(), b"p {\r\n  color: green;\r\n}\r\n")  # crlf kept
        code, r = self.j("/api/site-sheet?bin=0&rel=_shell.sky")
        self.assertEqual(code, 400)  # pages are not sheets
        code, r = self.j("/api/site-sheet?bin=0&rel=../bins.yaml")
        self.assertEqual(code, 400)

    def test_4_preview_wears_shell_and_links_sheets(self):
        (self.bin / "fic" / "one.sky").write_text("# One\n", encoding="utf-8")
        code, r = self.j("/api/preview", {"bin": 0, "rel": "fic/one.sky", "headers": "", "markdown": "# One\n"})
        self.assertEqual(code, 200, r)
        code, _, html = self.call("/preview/page")
        html = html.decode("utf-8")
        a, b = html.find('href="/site/0/style.viz?v='), html.find('href="/site/0/fic/style.viz?v=')
        self.assertTrue(0 < a < b, html[:1500])  # top first, the folder's own after it
        self.assertGreater(a, html.find('href="/base.css"'))  # after mira's own sheets
        self.assertIn("<h1>Top</h1>", html)  # the fic/_shell.sky copy is worn
        code, ct, body = self.call("/site/0/style.viz")
        self.assertEqual((code, ct), (200, "text/css; charset=utf-8"))
        self.assertIn(b"--ink", body)
        self.assertEqual(self.call("/site/0/fic/one.sky")[0], 400)  # pages are not served raw
        # css face live text: the preview swaps /site/0/style.viz?live=<seq>
        self.j("/api/pv-sheet", {"bin": 0, "rel": "style.viz", "text": "body { color: lime; }"})
        code, last = self.j("/api/pv-last?since=0")
        self.assertEqual(last["sheet"]["href"], "/site/0/style.viz")
        self.assertEqual(self.call("/site/0/style.viz?live=1")[2], b"body { color: lime; }")
        self.j("/api/pv-sheet", {"bin": 0, "rel": "style.viz", "text": None})
        self.assertIn(b"--ink", self.call("/site/0/style.viz?live=2")[2])

    def test_6_stale_preview_window_heals(self):
        """VIZLIVE: Deck Host reuses the preview sidecar, so it can run an old preview.html. The window is
        stamped with its build and every full frame paint carries the same build: a mismatch reloads the window."""
        code, ct, win = self.call("/preview")
        win = win.decode("utf-8")
        self.assertNotIn("__MIRA_PV_BUILD__", win)
        build = server.pv_build()
        self.assertIn('window.__miraPvBuild = "' + build + '"', win)
        code, _, page = self.call("/preview/page")
        self.assertIn('P.__miraPvBuild!=="' + build + '")P.location.reload()', page.decode("utf-8"))

    def test_5_trash_moves_sheet(self):
        code, r = self.j("/api/fs/trash", {"bin": 0, "rel": "more.css"})
        self.assertTrue(r["ok"])
        self.assertFalse((self.bin / "more.css").exists())

    def test_7_site_preview_omits_devops_www(self):
        """A bin with style.viz is painted bare: no pocket-www / dress / librarian / index, but #browserWindow stays."""
        code, r = self.j("/api/preview", {"bin": 0, "rel": "fic/one.sky", "headers": "", "markdown": "# One\n"})
        self.assertEqual(code, 200, r)
        html = self.call("/preview/page")[2].decode("utf-8")
        self.assertIn("/site/0/style.viz", html)
        self.assertIn('id="browserWindow"', html)
        for name in ("pocket-www.css", "dress.css", "librarian.css", "/index.css"):
            self.assertNotIn(name, html)

    def test_8_lore_preview_keeps_www_sheets(self):
        """A bin with no style.viz still wears the DEVOPS www sheets (the explorer frame)."""
        if server.www_dir() is None:
            self.skipTest("mypi.yaml has no www:")
        code, r = self.j("/api/preview", {"bin": 1, "rel": "home.sky", "headers": "", "markdown": "# Lore\n"})
        self.assertEqual(code, 200, r)
        html = self.call("/preview/page")[2].decode("utf-8")
        self.assertIn("/pocket-www.css", html)
        self.assertIn("/dress.css", html)
        self.assertIn('id="browserWindow"', html)
        self.assertNotIn("/site/", html)

    def test_9_preview_navigates_wiki_links(self):
        """ /api/pv-go resolves a <link:> target in the same bin and paints that page."""
        (self.bin / "home.sky").write_text("---\ntitle: Front\n---\n<link: fic/one \"One\">\n", encoding="utf-8")
        code, r = self.j("/api/preview", {"bin": 0, "rel": "home.sky", "headers": "title: Front",
                                          "markdown": "<link: fic/one \"One\">\n"})
        self.assertEqual(code, 200, r)
        code, r = self.j("/api/pv-go", {"bin": 0, "from": "home.sky", "target": "fic/one"})
        self.assertEqual(code, 200, r)
        self.assertEqual(r["rel"], "fic/one.sky")
        self.assertTrue(r["nav"])
        last = self.j("/api/pv-last?since=0")[1]
        self.assertEqual(last["rel"], "fic/one.sky")
        self.assertTrue(last["nav"])
        self.assertEqual(last["bin"], 0)
        page = self.call("/preview/page")[2].decode("utf-8")
        self.assertIn("One", page)
        # folder name -> first paper; crumbs-style /path from the root
        (self.bin / "fic" / "index.sky").write_text("# Fic\n", encoding="utf-8")
        code, r = self.j("/api/pv-go", {"bin": 0, "from": "home.sky", "target": "fic"})
        self.assertEqual((code, r["rel"]), (200, "fic/index.sky"))
        code, r = self.j("/api/pv-go", {"bin": 0, "from": "fic/one.sky", "target": "/home.sky"})
        self.assertEqual((code, r["rel"]), (200, "home.sky"))
        code, r = self.j("/api/pv-go", {"bin": 0, "from": "home.sky", "target": "no-such-page"})
        self.assertEqual(code, 404)


if __name__ == "__main__":
    unittest.main()
