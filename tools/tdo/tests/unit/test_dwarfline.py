import tempfile
import unittest
from pathlib import Path

from elfbuild import sample_elf, build_elf, line_section, info_sections
from tdo import dwarfline as dw
from tdo.dbginfo import DebugInfo


class DwarfTest(unittest.TestCase):
    def test_lines_and_functions(self):
        di = DebugInfo(sample_elf())
        self.assertEqual(di.line_for_pc(0x1000), ("main.c", 10))
        self.assertEqual(di.line_for_pc(0x1004), ("main.c", 10))
        self.assertEqual(di.line_for_pc(0x1008), ("main.c", 12))
        self.assertIsNone(di.line_for_pc(0x1014))          # end_sequence
        self.assertIsNone(di.line_for_pc(0x500))
        self.assertEqual(di.addrs_for_line("main.c", 12), [0x1008])
        self.assertEqual(di.addrs_for_line("/other/main.c", 10), [0x1000])
        self.assertEqual(di.function_at(0x100C).name, "fact")
        self.assertIsNone(di.function_at(0x2000))
        self.assertEqual(di.function("main").low, 0x1000)

    def test_indirect_form(self):
        ab, info = info_sections(indirect_type=True)
        di = DebugInfo(build_elf({".debug_abbrev": ab, ".debug_info": info, ".debug_line": line_section()}))
        self.assertEqual(di.function("fact").low, 0x1008)          # a DIE after an indirect one
        self.assertEqual(di.line_for_pc(0x1008), ("main.c", 12))
        self.assertEqual(di.globals["counter"].addr, 0x20000)

    def test_globals(self):
        di = DebugInfo(sample_elf())
        self.assertEqual(di.globals["counter"].addr, 0x20000)

    def test_stmt_list_addr_form_quirk(self):
        di = DebugInfo(sample_elf(stmt_form=0x01))         # DW_FORM_addr, as Norcroft emits
        self.assertEqual(di.line_for_pc(0x1008), ("main.c", 12))

    def test_garbage(self):
        for bad in (b"", b"hello", b"\x7fELF" + b"\0" * 100, sample_elf()[:60], sample_elf()[:-20]):
            with self.assertRaises(dw.DwarfError):
                DebugInfo(bad)

    def test_no_debug(self):
        with self.assertRaises(dw.DwarfError):
            DebugInfo(build_elf({".text": b"\0" * 8}))

    def test_truncated_line_program(self):
        ls = line_section()
        with self.assertRaises(dw.DwarfError):
            dw.parse_line(ls[:-6], 0, True)

    def test_source_confined(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / "proj"
            (root / "src").mkdir(parents=True)
            (root / "src" / "main.c").write_text("int main(){}")
            (Path(t) / "secret.c").write_text("x")
            di = DebugInfo(sample_elf(), [root])
            self.assertEqual(di.resolve_source("main.c"), (root / "src" / "main.c").resolve())
            self.assertIsNone(di.resolve_source(str(Path(t) / "secret.c")))
            self.assertIsNone(di.resolve_source("../secret.c"))


if __name__ == "__main__":
    unittest.main()
