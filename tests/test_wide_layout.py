"""Keep the wide editor full-width without changing narrow or reading layouts."""
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parents[1] / "prod/mira_sys/css/13-rosewood.css").read_text()


class WideLayoutTests(unittest.TestCase):
    def test_wide_canvas_overrides_shared_reading_margin(self):
        start = CSS.index("@media (min-width: 721px)")
        end = CSS.index("/* ---------- Narrow windows ---------- */")
        wide = CSS[start:end]
        self.assertRegex(wide, r"\.mide\s*>\s*\.rw-canvas\s*\{\s*padding:\s*0;")
        self.assertIn("align-items: center;", wide)
        self.assertIn("margin: 0;", wide)

    def test_narrow_and_reading_styles_remain(self):
        narrow = CSS[CSS.index("@media (max-width: 720px)"):]
        self.assertIn("padding: 0 4px", narrow)
        self.assertIn("#readmePage { padding: 8px !important;", narrow)
        self.assertIn("padding: 12px 14px !important;", CSS[:CSS.index("@media (max-width: 720px)")])


if __name__ == "__main__":
    unittest.main()
