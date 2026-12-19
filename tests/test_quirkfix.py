"""QUIRKFIX 20261114: mira.ide's preview turns on Sky's "data missing" marker; flips follow order:; images/ is not a project."""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SYS = Path(__file__).resolve().parent.parent / "prod" / "mira_sys"
sys.path.insert(0, str(SYS))
import preview as pv  # noqa: E402  (the shared Sky module, via mypi.yaml)


class QuirkFix(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mide-qf-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, rel: str, text: str) -> Path:
        f = self.tmp / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
        return f

    def test_preview_marks_missing_fields(self):
        self.assertTrue(pv.MISSING_MARKS)
        f = self.write("p.sky", "---\ntitle: P\n---\nx\n")
        r = pv.render(self.tmp, 0, f, "title: P", "<field: title> <field: nope>\n", None, None)
        self.assertIn('title="&lt;field: nope&gt; has no value here">data missing</span>', r["body"])

    def test_flips_follow_order_and_images_hidden(self):
        self.write("home.sky", "---\ntitle: Home\n---\n<list: dir>\n")
        (self.tmp / "images").mkdir()
        self.write("d/a.sky", "---\ntitle: A\norder: 2\n---\n<nav: prev> <nav: next>\n")
        self.write("d/b.sky", "---\ntitle: B\norder: 1\n---\n<nav: prev> <nav: next>\n")
        r = pv.render(self.tmp, 0, self.tmp / "d" / "b.sky", "title: B\norder: 1", "<nav: prev> <nav: next>\n", None, None)
        self.assertIn('title="/d/a.sky">A \u2192', r["body"])
        home = pv.render(self.tmp, 0, self.tmp / "home.sky", "title: Home", "<list: dir>\n", None, None)
        self.assertIn('title="/d"', home["body"])
        self.assertNotIn('title="/images"', home["body"])


if __name__ == "__main__":
    unittest.main()
