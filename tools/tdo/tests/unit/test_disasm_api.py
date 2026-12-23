import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tdo import disasm
from tdo.armdec import encode


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        r = self.root = Path(self.tmp.name)
        d = r / "projects" / "demo" / "build" / "disc"
        d.mkdir(parents=True)
        words = [0xE1A00000, 0xEB000000 | 0, encode("BL 0x90", 4), encode("B 0x8C", 8)]
        hdr = [0] * 32
        hdr[0] = 0xE1A00000
        hdr[3] = encode("B 0x80", 12)
        hdr[1] = hdr[2] = 0xE1A00000
        body = [encode("BL 0x8C", 0x80), encode("MOV pc, lr", 0x84), 0, encode("MOV pc, lr", 0x8C)]
        data = b"".join(struct.pack(">I", w) for w in hdr + body)
        (d / "LaunchMe").write_bytes(data)
        (r / "projects" / "demo" / "build" / "demo.sym").write_text(
            "main 00000080\nhelper 0000008C\nImage$$RO$$Base 00000000\nImage$$RO$$Limit 00000100\n")
        self.p = mock.patch.object(disasm, "_root", lambda: r)
        self.p.start()
        disasm._cache.clear()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_range_and_names(self):
        d = disasm.api_range(project="demo", addr="main", count=4)
        self.assertEqual(d["lines"][0]["label"], "main")
        self.assertEqual(d["lines"][0]["text"], "BL helper")

    def test_xrefs(self):
        x = disasm.api_xrefs(project="demo", addr="0x8C")
        self.assertEqual([(r["from"], r["kind"]) for r in x["xrefs"]], [(0x80, "bl")])

    def test_annotate_and_export(self):
        disasm.api_annotate("demo", "0x8C", label="my_helper", comment="does nothing")
        d = disasm.api_range(project="demo", addr="0x80", count=1)
        self.assertEqual(d["lines"][0]["text"], "BL my_helper")
        e = disasm.api_export(project="demo")
        self.assertTrue(e["roundtrip_ok"])
        self.assertIn("my_helper", e["text"])

    def test_coverage_roundtrip(self):
        disasm.save_coverage("demo", [0x88])
        self.assertEqual(disasm.api_coverage("demo")["pcs"], 1)
        d = disasm.api_range(project="demo", addr="0x88", count=1)
        self.assertEqual(d["lines"][0]["kind"], "code")
        disasm.api_coverage("demo", "clear")
        self.assertEqual(disasm.api_coverage("demo")["pcs"], 0)

    def test_bad_inputs(self):
        with self.assertRaises(disasm.DisasmError):
            disasm.api_range(project="../x")
        with self.assertRaises(disasm.DisasmError):
            disasm.api_range(project="nope")
        with self.assertRaises(disasm.DisasmError):
            disasm.api_range()
        with self.assertRaises(disasm.DisasmError):       # was an AttributeError -> HTTP 500
            disasm.api_annotate("demo", region="x")


if __name__ == "__main__":
    unittest.main()
