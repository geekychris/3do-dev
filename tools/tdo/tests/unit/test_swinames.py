import os
import tempfile
import unittest
from pathlib import Path

from tdo import swinames


class SwiNamesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        inc = Path(self._tmp.name) / "third_party/3do-devkit/include/3do"
        inc.mkdir(parents=True)
        (inc / "fake.h").write_text(
            "#define _X (GRAFSWI+39)\n"
            "__swi(KERNELSWI+3) Foo(int a);\n"
            "__swi(_X) int DrawThing(int a);\n")
        self._old = os.environ.get("TDO_ROOT")
        os.environ["TDO_ROOT"] = self._tmp.name
        swinames._table = None

    def tearDown(self):
        swinames._table = None
        if self._old is None:
            os.environ.pop("TDO_ROOT", None)
        else:
            os.environ["TDO_ROOT"] = self._old
        self._tmp.cleanup()

    def test_table(self):
        t = swinames.table()
        self.assertEqual(t[0x10003], "Foo")
        self.assertEqual(t[0x20027], "DrawThing")

    def test_name(self):
        self.assertEqual(swinames.name(0x10003), "kernel.Foo")
        self.assertEqual(swinames.name(0x20026), "graphics#38")
        self.assertEqual(swinames.name(0x90001), "folio9#1")


if __name__ == "__main__":
    unittest.main()
