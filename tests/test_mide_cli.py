"""Unit tests for mide.py — every documented Drive it with Grok CLI command."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CLI = REPO / "mide.py"


class MideCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mide_cli_test_"))
        self.bins_yaml = self.tmp / "bins.yaml"
        self.mypi = self.tmp / "mypi"
        (self.mypi / "styles").mkdir(parents=True)
        self.proj = self.tmp / "demo-site"
        self.proj.mkdir()
        (self.proj / "home.sky").write_text("title: Demo Home\n---\n# Hello\n\nWelcome.\n", encoding="utf-8")
        (self.proj / "style.viz").write_text(":root { --ink: #222; }\nbody { color: var(--ink); }\n", encoding="utf-8")
        self.env = dict(os.environ)
        self.env["MIDE_BINS_FILE"] = str(self.bins_yaml)
        self.env["MYPI_ROOT"] = str(self.mypi)
        self.env.pop("ROSEWOOD_APP_DATA_DIR", None)

    def tearDown(self) -> None:
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, *args: str) -> tuple[int, dict]:
        p = subprocess.run(
            [sys.executable, str(CLI), *args, "--json"],
            capture_output=True, text=True, env=self.env, cwd=str(REPO)
        )
        data = json.loads(p.stdout) if p.stdout.strip() else {}
        return p.returncode, data

    def test_full_cli_lifecycle_and_guardrails(self) -> None:
        # 1. status & empty bins
        rc, st = self.run_cli("status")
        self.assertEqual(rc, 0)
        self.assertEqual(st["sku"], "mira.ide")
        self.assertEqual(st["version"], "0.1.1")
        self.assertEqual(st["bin_count"], 0)

        rc, b0 = self.run_cli("bins")
        self.assertEqual(rc, 0)
        self.assertEqual(b0["bins"], [])

        # 2. add-bin requires --owner-asked
        rc, denied = self.run_cli("add-bin", str(self.proj), "--name", "Demo Site")
        self.assertEqual(rc, 2)
        self.assertFalse(denied["ok"])

        rc, added = self.run_cli("add-bin", str(self.proj), "--name", "Demo Site", "--owner-asked")
        self.assertEqual(rc, 0)
        self.assertEqual(added["index"], 0)
        self.assertEqual(added["bin"]["name"], "Demo Site")

        # 3. ls, tree, find
        rc, ls_res = self.run_cli("ls", "0")
        self.assertEqual(rc, 0)
        names = {it["name"] for it in ls_res["items"]}
        self.assertIn("home.sky", names)
        self.assertIn("style.viz", names)

        rc, mk = self.run_cli("new-folder", "Demo Site", "", "notes")
        self.assertEqual(rc, 0)
        self.assertEqual(mk["rel"], "notes")

        rc, nf = self.run_cli("new-file", "0", "notes", "field-log", "--ext", ".rosedoc")
        self.assertEqual(rc, 0)
        self.assertEqual(nf["kind"], "rosedoc")

        rc, tree_res = self.run_cli("tree", "0")
        self.assertEqual(rc, 0)
        self.assertTrue(any(it["rel"] == "notes/field-log.rosedoc" for it in tree_res["items"]))

        rc, find_res = self.run_cli("find", "0", "field")
        self.assertEqual(rc, 0)
        self.assertEqual(len(find_res["items"]), 1)

        # 4. read-page, write-page, sha conflict refusal, cabinet_path
        rc, rd = self.run_cli("read-page", "0", "notes/field-log.rosedoc")
        self.assertEqual(rc, 0)
        self.assertTrue(rd["cabinet_path"].endswith("field-log.rosedoc"))
        old_sha = rd["sha"]

        rc, wr = self.run_cli("write-page", "0", "notes/field-log.rosedoc",
                              "--headers", "title: Field Log",
                              "--markdown", "# Field Log\n\nUpdated entry.\n",
                              "--sha", old_sha, "--by", "grok")
        self.assertEqual(rc, 0)
        self.assertNotEqual(wr["sha"], old_sha)

        # Writing again with stale sha must fail (conflict)
        rc, conflict = self.run_cli("write-page", "0", "notes/field-log.rosedoc",
                                    "--markdown", "overwrite", "--sha", old_sha)
        self.assertEqual(rc, 1)
        self.assertFalse(conflict["ok"])

        # 5. preview-check
        rc, pv = self.run_cli("preview-check", "0", "home.sky")
        self.assertEqual(rc, 0)
        self.assertTrue(pv["ok"])

        # 6. rename
        rc, ren = self.run_cli("rename", "0", "notes/field-log.rosedoc", "harbor-log")
        self.assertEqual(rc, 0)
        self.assertEqual(ren["rel"], "notes/harbor-log.rosedoc")

        # 7. sheets: new-sheet, sheets, read-sheet, write-sheet (drawer + bin)
        rc, ns = self.run_cli("new-sheet", "demo-coat")
        self.assertEqual(rc, 0)
        self.assertEqual(ns["name"], "demo-coat.css")

        rc, shs = self.run_cli("sheets")
        self.assertEqual(rc, 0)
        self.assertIn("demo-coat.css", shs["sheets"])

        rc, rs = self.run_cli("read-sheet", "demo-coat.css")
        self.assertEqual(rc, 0)
        rc, ws = self.run_cli("write-sheet", "demo-coat.css", "--text", ":root { --bg: #0e1015; }\n", "--sha", rs["sha"])
        self.assertEqual(rc, 0)

        rc, rbs = self.run_cli("read-sheet", "style.viz", "--bin", "0")
        self.assertEqual(rc, 0)
        self.assertEqual(rbs["scope"], "bin")
        rc, wbs = self.run_cli("write-sheet", "style.viz", "--bin", "0", "--text", ":root { --ink: #111; }\n", "--sha", rbs["sha"])
        self.assertEqual(rc, 0)

        # 8. Path confinement: escaping bin root must fail
        rc, esc = self.run_cli("read-page", "0", "../bins.yaml")
        self.assertEqual(rc, 1)
        self.assertFalse(esc["ok"])

        rc, esc2 = self.run_cli("new-file", "0", "..", "escape.md")
        self.assertEqual(rc, 1)
        self.assertFalse(esc2["ok"])

        # 9. trash requires --owner-asked
        rc, tr_denied = self.run_cli("trash", "0", "notes/harbor-log.rosedoc")
        self.assertEqual(rc, 2)
        rc, tr_ok = self.run_cli("trash", "0", "notes/harbor-log.rosedoc", "--owner-asked")
        self.assertEqual(rc, 0)
        self.assertIn(".trash", tr_ok["trash"])

        # 10. remove-bin requires --owner-asked
        rc, rm_denied = self.run_cli("remove-bin", "0")
        self.assertEqual(rc, 2)
        rc, rm_ok = self.run_cli("remove-bin", "0", "--owner-asked")
        self.assertEqual(rc, 0)
        self.assertTrue(self.proj.is_dir())  # folder stays on disk


if __name__ == "__main__":
    unittest.main()
