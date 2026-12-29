import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    import starlette  # noqa: F401
    from starlette.testclient import TestClient
    from tdo import devbench
    HAVE = True
except Exception:           # starlette/httpx/mcp not installed (e.g. a bare system python)
    if os.environ.get("TDO_REQUIRE_DEVBENCH"):   # set in CI, where they must be installed
        raise
    HAVE = False


@unittest.skipUnless(HAVE, "starlette (and its test client) not installed")
class RoutesTest(unittest.TestCase):
    def setUp(self):
        self.c = TestClient(devbench.make_app(), base_url="http://127.0.0.1:3330")

    def test_pages(self):
        for p in ("/debug", "/disasm", "/"):
            self.assertEqual(self.c.get(p).status_code, 200, p)

    def test_disasm_validation(self):
        self.assertEqual(self.c.get("/api/disasm/range?project=../x").status_code, 400)
        self.assertEqual(self.c.get("/api/disasm/range").status_code, 400)
        self.assertIn(self.c.get("/api/disasm/range?project=nosuchproject").status_code, (400, 404))
        self.assertEqual(self.c.post("/api/disasm/annotate", json={"project": "../x", "addr": 0, "label": "a"}).status_code, 400)

    def test_file_outside_repo_refused(self):
        with tempfile.NamedTemporaryFile(suffix=".bin") as f:
            r = self.c.get("/api/disasm/range", params={"file": f.name})
            self.assertEqual(r.status_code, 400)

    def test_cross_origin_post_refused(self):
        evil = {"origin": "http://evil.example"}
        for p in ("/api/cmd/break", "/api/disasm/annotate", "/api/walkthroughs/hello/play"):
            self.assertEqual(self.c.post(p, json={}, headers=evil).status_code, 403, p)

    def test_foreign_host_refused(self):
        self.assertEqual(self.c.get("/api/health", headers={"host": "evil.example"}).status_code, 403)

    def test_get_cannot_change_state(self):
        for n in sorted(devbench.POST_ONLY):
            self.assertEqual(self.c.get(f"/api/cmd/{n}").status_code, 405, n)
            self.assertEqual(self.c.get(f"/api/sessions/1/cmd/{n}").status_code, 405, n)
        with mock.patch("tdo.disasm.clear_coverage") as clear:
            for a in ("clear", '"clear"'):
                r = self.c.get("/api/disasm/coverage", params={"project": "hello", "action": a})
                self.assertEqual(r.status_code, 405)
            clear.assert_not_called()
        self.assertEqual(self.c.get("/api/disasm/coverage?project=hello").status_code, 200)

    def test_play_without_a_built_iso_is_refused(self):
        with mock.patch("tdo.walkthrough.load", return_value={"iso": "build/absent.iso"}), \
                mock.patch.object(devbench.subprocess, "Popen") as popen:
            r = self.c.post("/api/walkthroughs/hello/play")
        self.assertEqual(r.status_code, 409)
        self.assertIn("not built", r.json()["error"])
        popen.assert_not_called()

    def test_bad_paths_refused(self):
        root = str(devbench.ROOT)
        for params in ({"file": "../x"}, {"file": "/etc/passwd"}, {"file": root + "/README.md"},
                       {"file": ".git/config"}, {"project": "../x"}, {"project": "hello\n"}):
            r = self.c.get("/api/disasm/range", params=params)
            self.assertEqual(r.status_code, 400, params)
            self.assertNotIn("lines", r.json())
        for p in ("/api/walkthroughs/..%2Fx", "/api/walkthroughs/.git", "/api/walkthroughs/hello%0A"):
            self.assertIn(self.c.get(p).status_code, (400, 404), p)


if __name__ == "__main__":
    unittest.main()
