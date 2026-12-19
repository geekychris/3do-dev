import unittest

from tdo.expr import ExprError, evaluate

REGS = {**{f"r{i}": i * 16 for i in range(13)}, "sp": 0x1000, "lr": 0x2000, "pc": 0x3000, "cpsr": 0x40000013}
MEM = bytes(range(256))


def ev(s):
    return evaluate(s, REGS, lambda a, n: MEM[a:a + n] if a < 256 else b"",
                    {"counter": 0x20, "big": 0x80}.get)


class ExprTest(unittest.TestCase):
    def test_arith_precedence(self):
        self.assertEqual(ev("1 + 2 * 3"), 7)
        self.assertEqual(ev("(1 + 2) * 3"), 9)
        self.assertEqual(ev("1 << 4 | 1"), 17)
        self.assertEqual(ev("0xFF & ~0xF"), 0xF0)
        self.assertEqual(ev("-7 / 2"), (-3) & 0xFFFFFFFF)
        self.assertEqual(ev("10 % 3"), 1)

    def test_logic(self):
        self.assertEqual(ev("1 < 2 && 3 >= 3"), 1)
        self.assertEqual(ev("0 || !0"), 1)
        self.assertEqual(ev("-1 < 0"), 1)           # signed compare
        self.assertEqual(ev("r1 == 16"), 1)

    def test_regs_flags(self):
        self.assertEqual(ev("sp + 4"), 0x1004)
        self.assertEqual(ev("r0 + r2"), 32)
        self.assertEqual(ev("fz"), 1)
        self.assertEqual(ev("fn"), 0)

    def test_symbols_and_reads(self):
        self.assertEqual(ev("counter"), 0x20)
        self.assertEqual(ev("byte(counter)"), 0x20)
        self.assertEqual(ev("half(1)"), 0x0102)
        self.assertEqual(ev("word(0)"), 0x00010203)
        self.assertEqual(ev("*4"), 0x04050607)
        self.assertEqual(ev("*(counter+4)"), 0x24252627)

    def test_errors(self):
        for bad in ("1 / 0", "nosuch", "word(0x1000)", "1 +", "(1", "1 2", "__import__('os')",
                    "a.b", "", "1 $ 2"):
            with self.assertRaises(ExprError, msg=bad):
                ev(bad)


if __name__ == "__main__":
    unittest.main()
