#!/usr/bin/env python3
"""Path-safe /mypi/libs/colorpick/ resolve for mira.ide. Scratch tree only."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "prod" / "mira_sys"))
import server as S  # noqa: E402


class Safe(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "colorpick.js").write_text("ok", encoding="utf-8")
        (self.root / "palettes").mkdir()
        (self.root / "palettes" / "grays.json").write_text("{}", encoding="utf-8")

    def test_ok(self):
        p = S.safe_colorpick_file("/mypi/libs/colorpick/colorpick.js", self.root)
        self.assertEqual(p, (self.root / "colorpick.js").resolve())

    def test_nested(self):
        p = S.safe_colorpick_file("/mypi/libs/colorpick/palettes/grays.json", self.root)
        self.assertTrue(p and p.name == "grays.json")

    def test_traversal(self):
        self.assertIsNone(S.safe_colorpick_file("/mypi/libs/colorpick/../server.py", self.root))
        self.assertIsNone(S.safe_colorpick_file("/mypi/libs/colorpick/foo/../../server.py", self.root))
        self.assertIsNone(S.safe_colorpick_file("/mypi/libs/other/x.js", self.root))
        self.assertIsNone(S.safe_colorpick_file("/mypi/libs/colorpick/", self.root))
        self.assertIsNone(S.safe_colorpick_file("/mypi/libs/colorpick", self.root))


if __name__ == "__main__":
    unittest.main()
