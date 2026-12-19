"""mira.ide MIRAPUSH (20261113): link a scratch bin to a throwaway local be.imported, push, publish, conflicts, revoke.
Run from MIRA-IDE: python -m unittest tests.test_push   (BE_IMPORTED_DIR = the be.imported folder; the tests skip when it is not set). Everything is temp: the bin, bins.yaml, the push key store and be.imported's data.
The real bins.yaml and %LOCALAPPDATA%\\mira.ide are never read or written. Skips if be.imported isn't there."""
from __future__ import annotations

import email
import email.policy
import http.cookiejar
import json
import os
import re
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zlib
from http.server import ThreadingHTTPServer
from pathlib import Path

SYS = Path(__file__).resolve().parent.parent / "prod" / "mira_sys"
sys.path.insert(0, str(SYS))
BE = Path(os.environ.get("BE_IMPORTED_DIR") or "__be_imported_dir_not_set__")


def png(rgb=(30, 160, 90)):
    raw = b"".join(b"\x00" + bytes(rgb) * 4 for _ in range(4))
    def ch(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b"")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless((BE / "app" / "server.py").is_file(), "be.imported not found (set BE_IMPORTED_DIR)")
class Push(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="mide-push-"))
        os.environ["MIDE_PUSH_DIR"] = str(cls.tmp / "pushstore")  # never %LOCALAPPDATA%
        import server  # noqa: E402
        cls.server = server
        # be.imported, throwaway data
        cls.data = cls.tmp / "be-data"
        cls.data.mkdir()
        if (BE / "data" / "neighborhoods.yaml").is_file():
            shutil.copy(BE / "data" / "neighborhoods.yaml", cls.data / "neighborhoods.yaml")
        cls.be_port = free_port()
        cls.env = {**os.environ, "BE_DATA": str(cls.data), "BE_PORT": str(cls.be_port)}
        cls.env.pop("BE_HOST", None)
        cls.be = subprocess.Popen([sys.executable, str(BE / "app" / "server.py")], cwd=BE, env=cls.env,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", cls.be_port)) == 0:
                    break
            time.sleep(0.1)
        cls.site = f"http://127.0.0.1:{cls.be_port}"
        out = subprocess.run([sys.executable, str(BE / "app" / "server.py"), "invite", "5", "mira-push-test"],
                             capture_output=True, text=True, cwd=BE, env=cls.env).stdout
        cls.code = re.search(r"([A-Z2-9]{4}(?:-[A-Z2-9]{4}){3})", out)[1]
        cls.user, cls.web, cls.pw = cls.join("mp" + secrets.token_hex(3))
        cls.other, cls.web2, cls.pw2 = cls.join("mq" + secrets.token_hex(3))
        cls.key = cls.make_key(cls.web, cls.pw)
        cls.key2 = cls.make_key(cls.web2, cls.pw2)
        # mira, scratch bins only
        cls.bin = cls.tmp / "scratch-site"
        (cls.bin / "images").mkdir(parents=True)
        (cls.bin / "home.sky").write_bytes(b"---\r\ntitle: Scratch\r\n---\r\n# Hello from the scratch bin\r\n\r\n<img: cat.png \"cat\">\r\n")
        (cls.bin / "_shell.sky").write_bytes(b"<header site>\n# <field: site>\n</>\n<main page>\n<insert: paper>\n</>\n")
        (cls.bin / "style.viz").write_bytes(b"\xef\xbb\xbf/* style.viz */\n:root {\n  --ink: #134;\n}\nheader { background: url(images/cat.png); }\nbody { color: var(--ink); }\n")
        (cls.bin / "images" / "cat.png").write_bytes(png())
        (cls.bin / "images" / "Bad Name.png").write_bytes(png())
        (cls.bin / "images" / "logo.svg").write_bytes(b"<svg/>")
        (cls.bin / "notes.txt").write_bytes(b"home notes")
        (cls.bin / ".trash").mkdir()
        (cls.bin / ".trash" / "old.sky").write_bytes(b"x")
        cls.bin2 = cls.tmp / "other-bin"
        cls.bin2.mkdir()
        (cls.bin2 / "home.sky").write_bytes(b"# second bin\n")
        cls.real_bins = server.BINS_YAML
        server.BINS_YAML = cls.tmp / "bins.yaml"  # never the real bins.yaml
        server.write_bins([{"name": "scratch", "root": str(cls.bin)}, {"name": "other", "root": str(cls.bin2)}])
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.bin_before = cls.snapshot(cls.bin)

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.server.BINS_YAML = cls.real_bins
        cls.be.terminate()
        cls.be.wait(10)
        os.environ.pop("MIDE_PUSH_DIR", None)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    # ---- helpers ----
    @classmethod
    def join(cls, name):
        o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        pw = secrets.token_urlsafe(12)
        o.open(cls.site + "/signup", urllib.parse.urlencode({"username": name, "password": pw, "neighborhood": "fanfic-island",
                                                             "email": name + "@example.test", "invite": cls.code}).encode())
        m = sorted((cls.data / "outbox").glob(f"*-verify-{name}.eml"))[-1]
        t = re.search(r"/verify\?t=([A-Za-z0-9_-]+)", email.message_from_bytes(m.read_bytes(), policy=email.policy.default).get_content())[1]
        urllib.request.urlopen(cls.site + "/verify", urllib.parse.urlencode({"t": t}).encode())
        return name, o, pw

    @classmethod
    def make_key(cls, o, pw):
        b = o.open(cls.site + "/dashboard/account/pushkey/new", urllib.parse.urlencode({"label": "mira test", "current": pw}).encode()).read()
        return re.search(rb'value="(bip_[0-9a-f]{12}_[A-Za-z0-9_-]{43})"', b)[1].decode()

    @staticmethod
    def snapshot(d: Path):
        return {p.relative_to(d).as_posix(): p.read_bytes() for p in sorted(d.rglob("*")) if p.is_file()}

    def j(self, path, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}",
                                     data=None if body is None else json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def pub(self, path):
        try:
            with urllib.request.urlopen(self.site + path) as r:
                return r.status, r.headers.get("Content-Type", ""), r.read()
        except urllib.error.HTTPError as e:
            return e.code, "", b""

    def web_save(self, rel, md):
        o = self.web
        pg = json.loads(o.open(self.site + "/dashboard/api/page?rel=" + rel).read())
        req = urllib.request.Request(self.site + "/dashboard/api/page", json.dumps({"rel": rel, "sha": pg["sha"], "headers": "",
                                     "markdown": md}).encode(), {"Content-Type": "application/json", "X-BI-IDE": "1"})
        o.open(req).read()

    # ---- the loop, in order ----
    def test_1_link(self):
        c, r = self.j("/api/push/link?bin=0")
        self.assertEqual((c, r), (200, {"linked": False}))
        c, r = self.j("/api/push/link", {"bin": 0, "site": self.site, "key": "bip_nope"})
        self.assertEqual(c, 400)
        c, r = self.j("/api/push/link", {"bin": 0, "site": "http://example.com", "key": self.key})
        self.assertEqual(c, 400)
        self.assertIn("https", r["error"])
        c, r = self.j("/api/push/link", {"bin": 0, "site": self.site, "key": self.key})
        self.assertEqual((c, r["user"], r["linked"]), (200, self.user, True))
        self.assertNotIn("key", r)
        c, r = self.j("/api/push/link?bin=0")
        self.assertEqual(r, {"linked": True, "site": self.site, "user": self.user})
        store = (Path(os.environ["MIDE_PUSH_DIR"]) / "links.yaml").read_text(encoding="utf-8")
        self.assertNotIn(self.key, store)  # sealed (DPAPI on Windows), never plain
        self.assertNotIn(self.key.encode(), (self.tmp / "bins.yaml").read_bytes())
        self.assertFalse(any(self.key.encode() in b for b in self.snapshot(self.bin).values()))
        c, r = self.j("/api/push/link?bin=1")
        self.assertEqual(r, {"linked": False})

    def test_2_preview_serves_bin_images(self):
        req = urllib.request.urlopen(f"http://127.0.0.1:{self.port}/site/0/images/cat.png")
        self.assertEqual((req.status, req.read()), (200, png()))

    def test_3_plan(self):
        c, r = self.j("/api/push/plan", {"bin": 0})
        self.assertEqual(c, 200, r)
        st = {f["path"]: f["state"] for f in r["files"]}
        self.assertEqual(st["style.viz"], "starter")      # the site's untouched signup starter: a first push replaces it
        self.assertEqual(st["home.sky"], "starter")
        self.assertEqual(st["_shell.sky"], "starter")
        self.assertEqual(st["~files/cat.png"], "new")
        sk = {s["rel"]: s["why"] for s in r["skipped"]}
        self.assertIn("images/Bad Name.png", sk)
        self.assertIn("svg", sk["images/logo.svg"])
        self.assertIn("notes.txt", sk)
        self.assertFalse(any(k.startswith(".trash") for k in sk))
        c, v = self.j("/api/push/conflict", {"bin": 0, "path": "home.sky"})
        self.assertIn("Hello from the scratch bin", v["mine"]["text"])
        self.assertTrue(v["site"].get("text"))

    def test_4_push_publish(self):
        c, r = self.j("/api/push/plan", {"bin": 0})
        paths = [f["path"] for f in r["files"]]
        cf = [f["path"] for f in r["files"] if f["state"] == "conflict"]
        c, r = self.j("/api/push/run", {"bin": 0, "paths": paths, "force": cf, "deletes": [], "publish": True})
        self.assertEqual(c, 200, r)
        self.assertEqual(sorted(x["path"] for x in r["written"]), sorted(["home.sky", "_shell.sky", "style.viz", "~files/cat.png"]))
        self.assertFalse(r["conflicts"])
        self.assertIn("home.sky", r["published"])
        self.assertEqual(r["site_url"], f"{self.site}/fanfic-island/{self.user}/")
        c, _, b = self.pub(f"/fanfic-island/{self.user}/")
        self.assertEqual(c, 200)
        self.assertIn(b"Hello from the scratch bin", b)
        self.assertIn(f'src="/fanfic-island/{self.user}/~files/cat.png"'.encode(), b)
        self.assertEqual(self.pub(f"/fanfic-island/{self.user}/images/cat.png")[2], png())
        self.assertIn(b"url(images/cat.png)", self.pub(f"/fanfic-island/{self.user}/style.viz")[2])
        self.assertEqual(self.snapshot(self.bin), self.bin_before)  # the bin is never written
        c, r = self.j("/api/push/plan", {"bin": 0})
        self.assertTrue(all(f["state"] == "same" for f in r["files"]), r["files"])

    def test_5_draft_then_conflict(self):
        (self.bin / "about.sky").write_bytes(b"# About\n")
        c, r = self.j("/api/push/run", {"bin": 0, "paths": ["about.sky"], "publish": False})
        self.assertEqual([x["path"] for x in r["written"]], ["about.sky"])
        self.assertEqual(r["published"], [])
        self.assertEqual(self.pub(f"/fanfic-island/{self.user}/about")[0], 404)
        # the site edits home.sky; mira's next push of home.sky is refused with both sides
        self.web_save("home.sky", "# edited on the website\n")
        (self.bin / "home.sky").write_bytes(b"# Hello again from mira\n")
        c, r = self.j("/api/push/plan", {"bin": 0})
        st = {f["path"]: f for f in r["files"]}
        self.assertEqual(st["home.sky"]["state"], "conflict")
        self.assertIn("changed on the site", st["home.sky"]["why"])
        c, r = self.j("/api/push/run", {"bin": 0, "paths": ["home.sky"], "publish": True})
        self.assertEqual([x["path"] for x in r["conflicts"]], ["home.sky"])
        cf = r["conflicts"][0]
        self.assertIn("edited on the website", cf["remote"]["text"])
        self.assertIn("Hello again", cf["mine"]["text"])
        self.assertIn(b"Hello from the scratch bin", self.pub(f"/fanfic-island/{self.user}/")[2])
        c, r = self.j("/api/push/run", {"bin": 0, "paths": ["home.sky", "about.sky"], "force": ["home.sky"], "publish": True})
        self.assertEqual([x["path"] for x in r["written"]], ["home.sky"])
        self.assertIn("about.sky", r["published"])  # already there as a draft: it ships with this push
        self.assertIn(b"Hello again from mira", self.pub(f"/fanfic-island/{self.user}/")[2])
        self.assertEqual(self.pub(f"/fanfic-island/{self.user}/about")[0], 200)

    def test_6_delete_optional(self):
        (self.bin / "about.sky").unlink()
        c, r = self.j("/api/push/plan", {"bin": 0})
        self.assertEqual(r["deletes"], [])  # off unless asked
        c, r = self.j("/api/push/plan", {"bin": 0, "deletes": True})
        self.assertEqual([d["path"] for d in r["deletes"]], ["about.sky"])
        c, r = self.j("/api/push/run", {"bin": 0, "paths": [], "deletes": ["about.sky"], "publish": True})
        self.assertEqual([x["path"] for x in r["deleted"]], ["about.sky"])
        self.assertEqual(r["unpublished"], ["about.sky"])
        self.assertEqual(self.pub(f"/fanfic-island/{self.user}/about")[0], 404)

    def test_7_isolation(self):
        c, r = self.j("/api/push/link", {"bin": 1, "site": self.site, "key": self.key2})
        self.assertEqual(r["user"], self.other)
        before = self.snapshot(self.data / "users" / self.user / "drafts")
        c, r = self.j("/api/push/plan", {"bin": 1})
        c, r = self.j("/api/push/run", {"bin": 1, "paths": ["home.sky"], "force": ["home.sky"], "publish": True})
        self.assertEqual(c, 200, r)
        self.assertEqual(self.snapshot(self.data / "users" / self.user / "drafts"), before)
        self.assertIn(b"second bin", self.pub(f"/fanfic-island/{self.other}/")[2])
        self.assertIn(b"Hello again from mira", self.pub(f"/fanfic-island/{self.user}/")[2])

    def test_8_revoke(self):
        b = self.web.open(self.site + "/dashboard/account").read()
        kid = re.search(rb'name="id" value="([0-9a-f]{12})"', b)[1].decode()
        self.web.open(self.site + "/dashboard/account/pushkey/revoke", urllib.parse.urlencode({"id": kid}).encode()).read()
        c, r = self.j("/api/push/plan", {"bin": 0})
        self.assertEqual(c, 401)
        self.assertIn("not valid", r["error"])
        c, r = self.j("/api/push/unlink", {"bin": 0})
        self.assertEqual((c, r["linked"]), (200, False))
        self.assertEqual(self.j("/api/push/link?bin=0")[1], {"linked": False})
        self.assertEqual(self.snapshot(self.bin) .keys() - {"about.sky"}, self.bin_before.keys())


if __name__ == "__main__":
    unittest.main()
