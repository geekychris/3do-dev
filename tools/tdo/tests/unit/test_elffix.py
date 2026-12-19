import struct
import tempfile
import unittest
from pathlib import Path

from tdo import elffix

SHT_PROGBITS, SHT_NOBITS, SHT_STRTAB = 1, 8, 3


def build_elf(fname=b"build/demo.elf"):
    """Little-endian 32-bit ELF: code, data and bss named after the output
    file (as armlink does), plus a .debug_abbrev with DW_FORM_addr stmt_list."""
    abbrev = bytes([1, 0x11, 1,          # code 1, DW_TAG_compile_unit, has children
                    0x10, 0x01,          # DW_AT_stmt_list, DW_FORM_addr
                    0x03, 0x08,          # DW_AT_name, DW_FORM_string
                    0, 0, 0])
    code, data = b"\x01\x02\x03\x04", b"\x05\x06\x07\x08"
    strtab = b"\0"
    names = {}
    for key, n in (("t", fname), ("d", fname), ("b", fname),
                   ("abbrev", b".debug_abbrev"), ("shstr", b".shstrtab")):
        names[key] = len(strtab)
        strtab += n + b"\0"
    body = bytearray(b"\0" * 52)
    offs = {}
    for key, blob in (("t", code), ("d", data), ("abbrev", abbrev), ("shstr", strtab)):
        offs[key] = len(body)
        body += blob
    while len(body) % 4:
        body.append(0)
    shoff = len(body)

    def sh(name, typ, flags, off, size):
        return struct.pack("<10I", name, typ, flags, 0, off, size, 0, 0, 1, 0)

    shdrs = (b"\0" * 40
             + sh(names["t"], SHT_PROGBITS, 0x6, offs["t"], len(code))
             + sh(names["d"], SHT_PROGBITS, 0x3, offs["d"], len(data))
             + sh(names["b"], SHT_NOBITS, 0x3, offs["d"], 16)
             + sh(names["abbrev"], SHT_PROGBITS, 0, offs["abbrev"], len(abbrev))
             + sh(names["shstr"], SHT_STRTAB, 0, offs["shstr"], len(strtab)))
    body += shdrs
    ident = b"\x7fELF" + bytes([1, 1, 1]) + b"\0" * 9
    struct.pack_into("<16sHHIIIIIHHHHHH", body, 0, ident, 2, 40, 1, 0, 0, shoff, 0,
                     52, 0, 0, 40, 6, 5)
    return bytes(body), offs, len(abbrev)


def section_names(d):
    shoff = struct.unpack_from("<I", d, 0x20)[0]
    shnum, shstrndx = struct.unpack_from("<HH", d, 0x30)
    hdr = lambda i: struct.unpack_from("<10I", d, shoff + 40 * i)
    st = hdr(shstrndx)
    tab = d[st[4]:st[4] + st[5]]
    out = []
    for i in range(1, shnum):
        o = hdr(i)[0]
        out.append(tab[o:tab.index(b"\0", o)].decode())
    return out


class ElffixTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "demo.elf"

    def tearDown(self):
        self.tmp.cleanup()

    def test_fix(self):
        raw, offs, alen = build_elf()
        self.path.write_bytes(raw)
        self.assertEqual(section_names(raw)[:3], ["build/demo.elf"] * 3)
        self.assertTrue(elffix.fix(self.path))
        d = self.path.read_bytes()
        self.assertEqual(section_names(d), [".text", ".data", ".bss", ".debug_abbrev", ".shstrtab"])
        # DW_AT_stmt_list's form changed from addr (1) to data4 (6)
        self.assertEqual(d[offs["abbrev"] + 3:offs["abbrev"] + 5], bytes([0x10, 0x06]))
        # DW_AT_name is untouched
        self.assertEqual(d[offs["abbrev"] + 5:offs["abbrev"] + 7], bytes([0x03, 0x08]))

    def test_idempotent(self):
        self.path.write_bytes(build_elf()[0])
        self.assertTrue(elffix.fix(self.path))
        once = self.path.read_bytes()
        self.assertFalse(elffix.fix(self.path))
        self.assertEqual(self.path.read_bytes(), once)

    def test_not_elf(self):
        self.path.write_bytes(b"MZ not an elf at all")
        with self.assertRaises(ValueError):
            elffix.fix(self.path)


if __name__ == "__main__":
    unittest.main()
