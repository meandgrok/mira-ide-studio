"""Shared request guard: foreign websites and DNS rebinding cannot read or change miraIDE data."""
from __future__ import annotations

import http.client
import json
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest import mock

SYS = Path(__file__).resolve().parent.parent / "prod" / "mira_sys"
sys.path.insert(0, str(SYS))
import server  # noqa: E402
import lan_gate  # noqa: E402


class RequestGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="mide-guard-"))
        cls.bin = cls.tmp / "site"
        cls.bin.mkdir()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.host = f"127.0.0.1:{cls.port}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.patches = [
            mock.patch.object(server, "BINS_YAML", self.tmp / "bins.yaml"),
            mock.patch.object(server, "LAN_ON", False),
        ]
        for p in self.patches:
            p.start()
        for p in self.bin.iterdir():
            p.unlink()
        (self.bin / "home.md").write_text("scratch page\n", encoding="utf-8")
        server.write_bins([{"name": "scratch", "root": str(self.bin)}])

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()

    def req(self, method="POST", path="/api/fs/new", body=None, headers=None, client=None):
        if body is None:
            body = {"bin": "0", "dir": "", "name": "created.md"}
        hs = {"Host": self.host, "Content-Type": "application/json"}
        hs.update(headers or {})
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            data = json.dumps(body).encode() if method not in ("GET", "HEAD") else b""
            for k, v in hs.items():
                if v is not None:
                    for item in (v if isinstance(v, list) else [v]):
                        c.putheader(k, item)
            if data:
                c.putheader("Content-Length", str(len(data)))
            c.endheaders(data or None)
            r = c.getresponse()
            return r.status, r.read(), dict(r.getheaders())
        finally:
            c.close()

    def assert_unchanged(self):
        self.assertEqual(sorted(p.name for p in self.bin.iterdir()), ["home.md"])
        self.assertEqual((self.bin / "home.md").read_text(encoding="utf-8"), "scratch page\n")
        self.assertEqual(len(server.bins()), 1)

    def test_same_origin_and_local_tools_can_write(self):
        cases = [
            {"Origin": "http://" + self.host},
            {"Host": f"localhost:{self.port}", "Origin": f"http://localhost:{self.port}"},
            {},
        ]
        for i, hs in enumerate(cases):
            code, body, _ = self.req(body={"bin": "0", "dir": "", "name": f"ok-{i}.md"}, headers=hs)
            self.assertEqual(code, 200, body)
            self.assertTrue((self.bin / f"ok-{i}.md").exists())

    def test_every_write_route_rejects_foreign_requests(self):
        routes = [
            "/api/page", "/api/sheet", "/api/site-sheet", "/api/sheet/new",
            "/api/fs/new", "/api/fs/mkdir", "/api/fs/rename", "/api/fs/trash",
            "/api/bins/add", "/api/bins/remove", "/api/pick-folder",
            "/api/pv-sheet", "/api/preview", "/api/pv-go",
            "/api/push/link", "/api/push/unlink", "/api/push/plan",
            "/api/push/conflict", "/api/push/run", "/api/future-route",
        ]
        cases = [
            ({"Origin": "http://foreign.example"}, 403),
            ({"Origin": "null"}, 403),
            ({"Origin": ""}, 403),
            ({"Origin": f"http://127.0.0.1:{self.port + 1}"}, 403),
            ({"Host": f"foreign.example:{self.port}"}, 421),
            ({"Content-Type": "text/plain"}, 415),
            ({"Content-Type": "application/x-www-form-urlencoded"}, 415),
            ({"Content-Type": None}, 415),
        ]
        with mock.patch.object(server, "pick_folder_native", side_effect=AssertionError("must not run")):
            for route in routes:
                for hs, want in cases:
                    with self.subTest(route=route, headers=hs):
                        code, body, _ = self.req(path=route, headers=hs)
                        self.assertEqual(code, want, body)
        self.assert_unchanged()

    def test_other_write_methods_use_the_same_guard(self):
        for method in ("PUT", "DELETE", "PATCH"):
            with self.subTest(method=method):
                self.assertEqual(self.req(method, headers={"Origin": "null"})[0], 403)
                self.assertEqual(self.req(method, headers={"Host": "foreign.example"})[0], 421)
                self.assertEqual(self.req(method, headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.req(headers={"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.req(headers={"Origin": ["http://" + self.host, "http://foreign.example"]})[0], 403)
        self.assert_unchanged()

    def test_reads_reject_foreign_and_missing_hosts(self):
        paths = ["/api/page?bin=0&rel=home.md", "/api/sheet?name=a.css", "/api/bins",
                 "/api/ls?bin=0", "/api/search?bin=0&q=scratch", "/api/pv-last",
                 "/preview/page", "/styles/a.css", "/site/0/a.css", "/"]
        for path in paths:
            for host in (f"foreign.example:{self.port}", f"localhost.foreign.example:{self.port}",
                         None, f"192.168.1.20:{self.port}", "127.0.0.1:1"):
                with self.subTest(path=path, host=host):
                    code, body, _ = self.req("GET", path, headers={"Host": host})
                    self.assertEqual(code, 421, body)
                    self.assertNotIn(b"scratch page", body)
        code, body, _ = self.req("GET", "/api/page?bin=0&rel=home.md")
        self.assertEqual(code, 200, body)
        self.assertIn(b"scratch page", body)

    def test_lan_sign_in_and_writes_keep_working(self):
        host = f"192.168.1.20:{self.port}"
        origin = "http://" + host
        with mock.patch.object(server, "LAN_ON", True), \
             mock.patch.object(server, "LAN_PASS", "scratch-test-pass"), \
             mock.patch.object(lan_gate, "is_local", return_value=False), \
             mock.patch.object(lan_gate, "is_home", return_value=True):
            self.assertEqual(self.req("GET", "/", headers={"Host": host})[0], 200)
            self.assertEqual(self.req("GET", "/api/page?bin=0&rel=home.md", headers={"Host": host})[0], 401)
            login = {"pass": "scratch-test-pass", "next": "/"}
            self.assertEqual(self.req(path=lan_gate.LOGIN, body=login,
                                      headers={"Host": host, "Origin": "http://foreign.example"})[0], 403)
            self.assertEqual(self.req(path=lan_gate.LOGIN, body=login,
                                      headers={"Host": host, "Content-Type": "application/x-www-form-urlencoded"})[0], 415)
            self.assertEqual(self.req("GET", "/", headers={"Host": f"foreign.example:{self.port}"})[0], 421)
            code, body, hdr = self.req(path=lan_gate.LOGIN, body=login, headers={"Host": host, "Origin": origin})
            self.assertEqual(code, 200, body)
            cookie = hdr["Set-Cookie"].split(";", 1)[0]
            hs = {"Host": host, "Origin": origin, "Cookie": cookie}
            self.assertEqual(self.req("GET", "/api/page?bin=0&rel=home.md", headers=hs)[0], 200)
            self.assertEqual(self.req(headers=hs)[0], 200)
            self.assertTrue((self.bin / "created.md").exists())


if __name__ == "__main__":
    unittest.main()
