import struct
import unittest

from tdo import callstack
from tdo.armdec import encode
from fakeemu import FakeEmu


def setup():
    e = FakeEmu(0x10000)
    e.w32(0x100, encode("BL 0x200", 0x100))        # main: BL f      ret 0x104
    e.w32(0x208, encode("BL 0x300", 0x208))        # f: ... BL g     ret 0x20C
    e.w32(0x300, 0xE1A00000)
    e.w32(0x400, 0xE1A0E00F)                       # MOV lr, pc
    e.w32(0x404, 0xE1A0F004)                       # MOV pc, r4 (call idiom) ret 0x408
    return e


class CallstackTest(unittest.TestCase):
    def test_frames(self):
        e = setup()
        e.w32(0xF000, 0x20C)                       # pushed return into f
        e.w32(0xF004, 0xDEADBEEF)                  # junk
        e.w32(0xF008, 0x104)                       # return into main
        regs = {"pc": 0x300, "lr": 0x20C, "sp": 0xF000}
        fr = callstack.build(regs, e.read_mem, lambda a: 0 <= a < 0x1000)
        self.assertEqual([f["pc"] for f in fr], [0x300, 0x20C, 0x104])
        self.assertEqual(fr[0]["confidence"], "exact")
        self.assertEqual(fr[2]["confidence"], "guess")

    def test_rejects_non_code_and_non_call(self):
        e = setup()
        e.w32(0xF000, 0x300)                       # code, but not after a BL
        e.w32(0xF004, 0x00FFFFFF)                  # not code
        regs = {"pc": 0x300, "lr": 0, "sp": 0xF000}
        fr = callstack.build(regs, e.read_mem, lambda a: 0 <= a < 0x1000)
        self.assertEqual(len(fr), 1)

    def test_recursion(self):
        e = setup()
        for i in range(3):
            e.w32(0xF000 + 4 * i, 0x20C)
        regs = {"pc": 0x300, "lr": 0x20C, "sp": 0xF000}
        fr = callstack.build(regs, e.read_mem, lambda a: 0 <= a < 0x1000)
        self.assertEqual([f["pc"] for f in fr].count(0x20C), 3)

    def test_idiom(self):
        e = setup()
        e.w32(0xF000, 0x408)
        fr = callstack.build({"pc": 0x300, "lr": 0, "sp": 0xF000}, e.read_mem, lambda a: a < 0x1000)
        self.assertEqual(fr[1]["pc"], 0x408)

    def test_no_stack(self):
        fr = callstack.build({"pc": 0x300, "lr": 0, "sp": 0xFFFFFFF0}, lambda a, n: b"", lambda a: True)
        self.assertEqual(len(fr), 1)


if __name__ == "__main__":
    unittest.main()
