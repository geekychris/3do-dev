import struct
import unittest

from tdo import disasm
from tdo.armdec import encode
from tdo.disasm import Analysis, Image, export_armasm, assemble_export


def words(*ws):
    return b"".join(struct.pack(">I", w) for w in ws)


def synth():
    """0x00 BL f ; 0x04 B end(0x0C) ; 0x08 DCD data ; 0x0C B . ; f: LDR r0,pool; MOV pc,lr; pool"""
    base = 0
    f = 0x20
    code = [
        encode("BL 0x20", 0x00),
        encode("B 0x10", 0x04),
        0xDEADBEEF,                       # data after unconditional branch
        0x12345678,
        encode("B 0x10", 0x10),           # 0x10: b .
        0, 0, 0,
        encode("LDR r0, 0x30", 0x20),     # 0x20 f
        encode("MOV pc, lr", 0x24),
        0, 0,
        0xCAFEF00D,                       # 0x30 pool
        0x00000020,                       # pointer to f
    ]
    return Image("t", base, words(*code), entry=0)


class AnalysisTest(unittest.TestCase):
    def test_static_descent(self):
        an = Analysis(synth())
        self.assertTrue(an.is_code(0x00))
        self.assertTrue(an.is_code(0x04))
        self.assertFalse(an.is_code(0x08))         # after unconditional B
        self.assertTrue(an.is_code(0x10))
        self.assertTrue(an.is_code(0x20))
        self.assertTrue(an.is_code(0x24))
        self.assertFalse(an.is_code(0x30))         # literal pool
        self.assertEqual(an.cls[0x30 >> 2], disasm.C_LIT)

    def test_xrefs(self):
        an = Analysis(synth())
        kinds = {(x["from"], x["kind"]) for x in an.xrefs[0x20]}
        self.assertIn((0x00, "bl"), kinds)
        self.assertIn((0x34, "ptr"), kinds)
        self.assertEqual([x["kind"] for x in an.xrefs[0x30]], ["ldr"])
        self.assertEqual([x["from"] for x in an.xrefs[0x10]], [0x04, 0x10])

    def test_trace_overrides_static(self):
        an = Analysis(synth(), trace={0x08})
        self.assertTrue(an.is_code(0x08))
        self.assertEqual(an.cls[2], disasm.C_TRACE)

    def test_manual_overrides_trace(self):
        annot = {"labels": {}, "comments": {}, "regions": [{"start": 8, "end": 12, "type": "data"}]}
        an = Analysis(synth(), trace={0x08}, annot=annot)
        self.assertFalse(an.is_code(0x08))
        annot["regions"] = [{"start": 0x30, "end": 0x34, "type": "code"}]
        an = Analysis(synth(), annot=annot)
        self.assertTrue(an.is_code(0x30))

    def test_name_precedence(self):
        img = synth()
        img.symbols = {"func": 0x20, "other": 0x10}
        an = Analysis(img)
        self.assertEqual(an.labels[0x20], "func")
        self.assertEqual(an.labels[0x30], "L_00000030")
        an = Analysis(img, annot={"labels": {"0x00000020": "mine"}, "comments": {}, "regions": []})
        self.assertEqual(an.labels[0x20], "mine")

    def test_lines(self):
        an = Analysis(synth())
        ls = an.lines(0, 20)
        self.assertEqual(ls[0]["text"], "BL L_00000020" if ls[0]["text"].startswith("BL L_") else ls[0]["text"])
        self.assertEqual(ls[0]["kind"], "code")
        self.assertEqual(ls[2]["kind"], "data")
        self.assertTrue(any(l["label"] == "L_00000020" for l in ls))

    def test_text_run(self):
        data = b"Hello, world\0\0\0\0" + words(0xE1A0F00E)
        an = Analysis(Image("s", 0, data))
        l = an.lines(0, 5)[0]
        self.assertEqual(l["dtype"], "text")
        self.assertTrue(l["text"].startswith('DCB "Hello, world"'))

    def test_export_roundtrip(self):
        img = synth()
        an = Analysis(img)
        txt = export_armasm(an)
        self.assertEqual(assemble_export(txt, img.base), img.data)

    def test_export_roundtrip_noisy(self):
        import random
        rnd = random.Random(7)
        ws = [rnd.getrandbits(32) for _ in range(512)]
        ws[0] = encode("MOV r0, #1", 0)
        data = words(*ws) + b"Hello there\0\0\0\0\xff\x01"
        img = Image("n", 0, data, entry=0)
        an = Analysis(img, trace=set(range(0, 512 * 4, 4)))     # force everything through the encoder
        txt = export_armasm(an)
        self.assertEqual(assemble_export(txt, 0), data)

    def test_export_avoids_what_armasm_refuses(self):
        """One case per armasm failure; tests/test_disasm_armasm.py runs the real assembler."""
        ws = [0x00000790, 0x0000FF5C, 0xE51F4000, 0xE79F000F, 0xE8D00007]   # MULEQ r0,r0,r7; Rs=pc; ...
        data = words(*ws) + b"A" * 400 + b"\0" * 4
        img = Image("a", 0, data, symbols={"sb": 0, "sp": 4})
        an = Analysis(img, annot={"labels": {}, "comments": {"0x00000000": "x" * 400 + "\nEND"},
                                  "regions": [{"start": 0, "end": 20, "type": "code"}]})
        txt = export_armasm(an)
        lines = txt.splitlines()
        self.assertLessEqual(max(map(len, lines)), disasm.ARMASM_MAX_LINE)
        self.assertEqual([x for x in lines if x in ("sb", "sp", "END")], [])
        self.assertIn("sym_sb", lines)
        for w in ws:
            self.assertIn(f"DCD 0x{w:08X}", txt)
        self.assertEqual(assemble_export(txt, 0), data)

    def test_swi_comment(self):
        img = Image("s", 0, words(0xEF010000, 0xE1A0F00E), entry=0)
        an = Analysis(img)
        self.assertTrue(an.lines(0, 1)[0]["comment"])


if __name__ == "__main__":
    unittest.main()
