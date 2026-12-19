import tempfile
import unittest
from pathlib import Path

try:
    import starlette  # noqa: F401
    from starlette.testclient import TestClient
    from tdo import devbench
    HAVE = True
except Exception:           # starlette/httpx/mcp missing: Jenkins pod
    HAVE = False


@unittest.skipUnless(HAVE, "starlette (and its test client) not installed")
class RoutesTest(unittest.TestCase):
    def setUp(self):
        from starlette.applications import Starlette
        self.c = TestClient(Starlette(routes=devbench.ROUTES))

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


if __name__ == "__main__":
    unittest.main()
