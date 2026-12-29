"""CLI regression tests for duplicate paths, guarded page writes, tree depth and manifest verbs."""
import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from test_mide_cli import MideCliTests, CLI, REPO


class MideRegressionTests(unittest.TestCase):
    setUp = MideCliTests.setUp
    tearDown = MideCliTests.tearDown
    run_cli = MideCliTests.run_cli

    def add(self):
        rc, data = self.run_cli("add-bin", str(self.proj), "--name", "Demo Site", "--owner-asked")
        self.assertEqual(rc, 0, data)

    def test_duplicates_name_the_path(self):
        self.add()
        (self.proj / "notes").mkdir()
        (self.proj / "notes" / "a.md").write_text("a", encoding="utf-8")
        (self.proj / "notes" / "b.md").write_text("b", encoding="utf-8")
        cases = [
            (("new-file", "0", "notes", "a.md"), "notes/a.md"),
            (("new-file", "0", "notes", "a", "--ext", ".md"), "notes/a.md"),
            (("new-folder", "0", "", "notes"), "notes"),
            (("rename", "0", "notes/a.md", "b"), "notes/b.md"),
        ]
        for args, path in cases:
            with self.subTest(args=args):
                rc, data = self.run_cli(*args)
                self.assertEqual(rc, 1, data)
                self.assertFalse(data["ok"])
                self.assertIn(path, data["error"])
                self.assertIn("already exists", data["error"])
                p = subprocess.run([sys.executable, str(CLI), *args], capture_output=True, text=True,
                                   env=self.env, cwd=str(REPO))
                self.assertEqual(p.returncode, 1)
                self.assertIn(path, p.stderr)
        self.assertEqual((self.proj / "notes/a.md").read_text(), "a")
        self.assertEqual((self.proj / "notes/b.md").read_text(), "b")

    def test_write_page_requires_matching_sha_or_force(self):
        self.add()
        f = self.proj / "home.sky"
        _, rd = self.run_cli("read-page", "0", "home.sky")
        newer = "title: Newer\n---\nOwner edit.\n"
        f.write_text(newer, encoding="utf-8")
        for extra in [(), ("--sha", ""), ("--sha", rd["sha"])]:
            with self.subTest(extra=extra):
                rc, data = self.run_cli("write-page", "0", "home.sky", "--markdown", "lost", *extra)
                self.assertEqual(rc, 1, data)
                self.assertFalse(data["ok"])
                self.assertEqual(f.read_text(encoding="utf-8"), newer)
        _, current = self.run_cli("read-page", "0", "home.sky")
        rc, both = self.run_cli("write-page", "0", "home.sky", "--markdown", "both", "--sha", current["sha"], "--force")
        self.assertEqual(rc, 2, both)
        self.assertEqual(f.read_text(encoding="utf-8"), newer)
        rc, ok = self.run_cli("write-page", "0", "home.sky", "--markdown", "Matched.", "--sha", current["sha"])
        self.assertEqual(rc, 0, ok)
        self.assertIn("Matched.", f.read_text(encoding="utf-8"))
        rc, forced = self.run_cli("write-page", "0", "home.sky", "--markdown", "Forced.", "--force")
        self.assertEqual(rc, 0, forced)
        self.assertIn("Forced.", f.read_text(encoding="utf-8"))

    def test_tree_depth(self):
        self.add()
        deep = self.proj / "a" / "b"
        deep.mkdir(parents=True)
        (deep / "c.md").write_text("c", encoding="utf-8")
        for depth in (0, 1, 2, 3):
            with self.subTest(depth=depth):
                rc, data = self.run_cli("tree", "0", "--depth", str(depth))
                self.assertEqual(rc, 0, data)
                got = {it["rel"] for it in data["items"]}
                levels = [
                    {"home.sky", "style.viz", "a"},
                    {"a/b"},
                    {"a/b/c.md"},
                ]
                self.assertEqual(got, set().union(*levels[:depth]))
        rc, sub = self.run_cli("tree", "0", "a", "--depth", "1")
        self.assertEqual(rc, 0, sub)
        self.assertEqual([it["rel"] for it in sub["items"]], ["a/b"])
        rc, _ = self.run_cli("tree", "0", "--depth", "-1")
        self.assertEqual(rc, 2)

    def test_manifest_classifies_every_command(self):
        sys.path.insert(0, str(REPO))
        import mide
        cli = json.loads((REPO / "rom.manifest").read_text(encoding="utf-8"))["cli"]
        listed = cli["reads"] + cli["views"] + cli["writes"] + cli["owner_only"]
        parser = mide.build_parser()
        sub = next(a for a in parser._actions if getattr(a, "choices", None) and isinstance(a.choices, dict))
        self.assertEqual(sorted(listed), sorted(sub.choices))
        self.assertEqual(sorted(cli["owner_only"]), ["add-bin", "remove-bin", "trash"])


if __name__ == "__main__":
    unittest.main()
