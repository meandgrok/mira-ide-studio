"""mira.ide CRUMBS (20261113): <insert: crumbs> / <insert: crumbs: back> and the shared reading sheet in the preview.
Run from MIRA-IDE: python -m unittest discover -s tests. Uses a scratch bin in %TEMP% only, removed after."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

SYS = Path(__file__).resolve().parent.parent / "prod" / "mira_sys"
sys.path.insert(0, str(SYS))
import server  # noqa: E402


class Crumbs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="mide-crumbs-"))
        cls.bin = cls.tmp / "scratch-site"
        (cls.bin / "fic").mkdir(parents=True)
        (cls.bin / "home.sky").write_text("---\ntitle: Front\n---\n# Front\n", encoding="utf-8")
        (cls.bin / "fic" / "index.sky").write_text("---\ntitle: Fic\n---\nhi\n", encoding="utf-8")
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

    def preview(self, rel, headers, markdown):
        code, _, b = self.call("/api/preview", {"bin": 0, "rel": rel, "headers": headers, "markdown": markdown})
        self.assertEqual(code, 200, b)
        return json.loads(b), self.call("/preview/page")[2].decode("utf-8")

    def test_crumbs_fill_in_the_preview(self):
        (self.bin / "fic" / "ch1.sky").write_text("x\n", encoding="utf-8")
        r, page = self.preview("fic/ch1.sky", "title: Chapter One", "<insert: crumbs>\n\n<insert: crumbs: back>\n")
        self.assertEqual(r["unfilled"], [])
        self.assertIn('<span class="sky-crumb sky-crumb-here">Chapter One</span>', page)
        self.assertIn('title="/home.sky">home</a>', page)
        self.assertIn('class="wiki sky-crumbs-back" href="#" title="/fic">\u2190 fic</a>', page)

    def test_reading_sheet_linked_and_served(self):
        _r, page = self.preview("home.sky", "title: Front", "# Front\n")
        a, b = page.find('href="/base.css"'), page.find('href="/sky-read.css"')
        self.assertTrue(0 < a < b, page[:1200])  # after mira's base.css, before coats and site sheets
        code, ct, css = self.call("/sky-read.css")
        self.assertEqual((code, ct.split(";")[0]), (200, "text/css"))
        self.assertEqual(css, server.pv.READ_SHEET.read_bytes())
        self.assertIn(b":where(body) { font: 17px/1.45", css)


if __name__ == "__main__":
    unittest.main()
