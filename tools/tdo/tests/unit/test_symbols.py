import struct
import tempfile
import unittest
from pathlib import Path

from fakeemu import FakeEmu
from tdo import symbols
from tdo.symbols import Program, Symbols, resolve_addr


def make(tmp, aif=None):
    d = Path(tmp)
    (d / "disc").mkdir()
    (d / "p.iso").write_bytes(b"")
    (d / "p.sym").write_text(
        "main            00000100\n"
        "helper          00000200\n"
        "Image$$RO$$Base 00000000\n"
        "Image$$RO$$Limit 00001000\n"
        "garbage line\n")
    if aif is not None:
        (d / "disc" / "LaunchMe").write_bytes(aif)
    return Symbols(Program.from_iso(d / "p.iso"))


def fake_aif():
    body = bytes((i * 7 + 3) & 0xFF for i in range(0x100))
    hdr = struct.pack(">II", 0xEB000000, 0xEB000001).ljust(0x80, b"\0")
    return hdr + body


class SymbolsTest(unittest.TestCase):
    def test_parse_drops_markers(self):
        with tempfile.TemporaryDirectory() as t:
            s = make(t)
            self.assertEqual(s.by_name, {"main": 0x100, "helper": 0x200})
            self.assertEqual(s.offset("main"), 0x100)

    def test_missing_symbol_suggests(self):
        with tempfile.TemporaryDirectory() as t:
            s = make(t)
            with self.assertRaises(KeyError) as cm:
                s.offset("HELP")
            self.assertIn("helper", str(cm.exception))

    def test_find_base_prefers_relocated(self):
        aif = fake_aif()
        with tempfile.TemporaryDirectory() as t:
            s = make(t, aif)
            emu = FakeEmu()
            emu.put(0x1000, aif)                      # unrelocated copy
            reloc = bytearray(aif)
            reloc[4:8] = struct.pack(">I", symbols.NOP)
            emu.put(0x5000, bytes(reloc))             # relocated copy wins
            self.assertEqual(s.find_base(emu), 0x5000)
            self.assertEqual(s.address("main"), 0x5100)

    def test_find_base_not_loaded(self):
        with tempfile.TemporaryDirectory() as t:
            s = make(t, fake_aif())
            self.assertIsNone(s.find_base(FakeEmu()))

    def test_symbolize(self):
        with tempfile.TemporaryDirectory() as t:
            s = make(t, fake_aif())
            self.assertIsNone(s.symbolize(0x100))     # no base yet
            s.base = 0x4000
            self.assertEqual(s.symbolize(0x4100), "main")
            self.assertEqual(s.symbolize(0x4110), "main+0x10")
            self.assertIsNone(s.symbolize(0x3000))
            self.assertIsNone(s.symbolize(0x4050))    # before first symbol

    def test_resolve_addr(self):
        with tempfile.TemporaryDirectory() as t:
            s = make(t, fake_aif())
            s.base = 0x4000
            self.assertEqual(resolve_addr("0x10", None, None), 16)
            self.assertEqual(resolve_addr("16", None, None), 16)
            self.assertEqual(resolve_addr(7, None, None), 7)
            self.assertEqual(resolve_addr("main+0x10", s, None), 0x4110)
            with self.assertRaises(ValueError):
                resolve_addr("main", None, None)
            with self.assertRaises(ValueError):
                resolve_addr("!!bad", s, None)


if __name__ == "__main__":
    unittest.main()
