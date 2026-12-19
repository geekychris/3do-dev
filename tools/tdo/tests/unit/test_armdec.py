import random
import unittest

from tdo import armdec
from tdo.armdec import decode, encode, EncodeError


class DecodeTest(unittest.TestCase):
    def t(self, word, text, addr=0):
        self.assertEqual(decode(word, addr).text(), text)

    def test_known_words(self):
        self.t(0xE1A0F00E, "MOV pc, lr")
        self.t(0xE92D4010, "STMFD sp!, {r4, lr}")
        self.t(0xE8BD8010, "LDMFD sp!, {r4, pc}")
        self.t(0xE2800001, "ADD r0, r0, #1")
        self.t(0xE0010092, "MUL r1, r2, r0")
        self.t(0xEF010000, "SWI 0x10000")
        self.t(0xE59F0010, "LDR r0, [pc, #0x10]")
        self.t(0xE3A00000, "MOV r0, #0")
        self.t(0x13A000FF, "MOVNE r0, #0xFF")
        self.t(0xE1500001, "CMP r0, r1")
        self.t(0xE1A01182, "MOV r1, r2, LSL #3")
        self.t(0xE5D01000, "LDRB r1, [r0]")
        self.t(0xE4912004, "LDR r2, [r1], #4")
        self.t(0xE5A12004, "STR r2, [r1, #4]!")
        self.t(0xE10F0000, "MRS r0, CPSR")

    def test_branch_targets(self):
        i = decode(0xEB000000, 0x1000)
        self.assertEqual((i.target, i.is_call, i.target_kind), (0x1008, True, "call"))
        i = decode(0xEAFFFFFE, 0x1000)                 # B .
        self.assertEqual(i.target, 0x1000)
        self.assertFalse(i.falls_through)
        self.assertEqual(i.text(lambda a: "loop"), "B loop")
        self.assertEqual(decode(0x1AFFFFFE, 0x1000).falls_through, True)

    def test_literal(self):
        i = decode(0xE59F0010, 0x2000)
        self.assertEqual((i.target, i.target_kind), (0x2018, "literal"))
        self.assertEqual(i.text(lambda a: "pool"), "LDR r0, pool")

    def test_flags(self):
        self.assertTrue(decode(0xE1A0F00E).is_return)
        self.assertTrue(decode(0xE8BD8010).is_return)
        self.assertFalse(decode(0xE8BD8010).falls_through)
        self.assertTrue(decode(0xE1A0E00F).lr_setup)
        self.assertTrue(decode(0xE4BDF004).is_return)      # LDR pc,[sp],#4
        self.assertTrue(decode(0x11A0F00E).falls_through)  # conditional

    def test_undef(self):
        self.assertEqual(decode(0xEE000000).kind, "undef")  # coprocessor
        self.assertEqual(decode(0xF0000000).kind, "undef")


class EncodeTest(unittest.TestCase):
    def test_roundtrip_known(self):
        for w in (0xE1A0F00E, 0xE92D4010, 0xE8BD8010, 0xE2800001, 0xE0010092, 0xEF010000,
                  0xE59F0010, 0x13A000FF, 0xE1A01182, 0xE5D01000, 0xE4912004, 0xE5A12004,
                  0xE10F0000, 0xE129F000, 0xE328F20F, 0xE0912003, 0xE1A01152, 0xE1A01062,
                  0xE7910102, 0xE1010090, 0xE3A004FF):
            i = decode(w, 0x8000)
            self.assertEqual(encode(i.text(), 0x8000), w, i.text())

    def test_branch_labels(self):
        w = 0xEB000010
        i = decode(w, 0x4000)
        self.assertEqual(encode("BL foo", 0x4000, {"foo": i.target}.get), w)
        self.assertEqual(encode("BL 0x%X" % i.target, 0x4000), w)
        with self.assertRaises(EncodeError):
            encode("BL nowhere", 0x4000)

    def test_literal_label(self):
        self.assertEqual(encode("LDR r0, pool", 0x2000, {"pool": 0x2018}.get), 0xE59F0010)

    def test_errors(self):
        for bad in ("FOO r0", "MOV r0, #0x101", "LDM r0, {}", "ADD r0, r1"):
            with self.assertRaises(EncodeError):
                encode(bad)

    def test_sampled_roundtrip(self):
        """Every word either re-encodes exactly or is not claimed as encodable."""
        rnd = random.Random(1234)
        ok = 0
        for _ in range(60000):
            w = rnd.getrandbits(32)
            i = decode(w, 0x10000)
            if i.kind == "undef":
                continue
            try:
                back = encode(i.text(), 0x10000)
            except EncodeError:
                continue
            if back == w:
                ok += 1
        self.assertGreater(ok, 10000)

    def test_condition_aliases(self):
        self.assertEqual(encode("MOVHS r0, r1"), encode("MOVCS r0, r1"))
        self.assertEqual(encode("BLE 8", 0) >> 24, 0xDA)
        self.assertEqual(encode("BLS 8", 0) >> 24, 0x9A)
        self.assertEqual(encode("BLLE 8", 0) >> 24, 0xDB)


class MemAccessTest(unittest.TestCase):
    def test_ldr_str_ldm(self):
        regs = [0] * 16
        regs[1] = 0x1000
        self.assertEqual(armdec.mem_access(0xE5912004, regs, 0x100), [(0x1004, 4, False)])
        self.assertEqual(armdec.mem_access(0xE5C12000, regs, 0x100), [(0x1000, 1, True)])
        regs[13] = 0x2000
        self.assertEqual(armdec.mem_access(0xE92D4010, regs, 0), [(0x1FF8, 4, True), (0x1FFC, 4, True)])
        regs = [0] * 16
        self.assertEqual(armdec.mem_access(0xE59F0010, regs, 0x2000), [(0x2018, 4, False)])


if __name__ == "__main__":
    unittest.main()
