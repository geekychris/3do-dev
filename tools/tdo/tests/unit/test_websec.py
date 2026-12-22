import unittest

from tdo.websec import check


class WebSecTest(unittest.TestCase):
    def test_local_hosts(self):
        for h in ("127.0.0.1:3330", "localhost:3330", "[::1]:3330", "LOCALHOST"):
            self.assertIsNone(check("GET", h, None), h)

    def test_foreign_or_missing_host(self):
        for h in ("evil.example", "evil.example:3330", "192.168.1.5:3330", "", None):
            self.assertIsNotNone(check("GET", h, None), h)

    def test_cross_origin_writes(self):
        for o in ("http://evil.example", "null", "http://localhost:3330", "http://127.0.0.1:9999"):
            for m in ("POST", "DELETE"):
                self.assertIsNotNone(check(m, "127.0.0.1:3330", o), (m, o))

    def test_same_or_no_origin(self):
        self.assertIsNone(check("POST", "127.0.0.1:3330", "http://127.0.0.1:3330"))
        self.assertIsNone(check("POST", "localhost:3330", "http://localhost:3330"))
        self.assertIsNone(check("POST", "127.0.0.1:3330", None))

    def test_bind_host(self):
        self.assertIsNone(check("GET", "192.168.1.5:3330", None, "0.0.0.0"))
        self.assertIsNotNone(check("GET", "evil.example:3330", None, "0.0.0.0"))
        self.assertIsNone(check("GET", "devbox:3330", None, "devbox"))


if __name__ == "__main__":
    unittest.main()
