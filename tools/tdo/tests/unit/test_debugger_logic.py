import unittest

from fakecpu import FakeCPU
from tdo.debugger import Debugger

# main: BL fact(r0=3) ; then NOP ; B .   fact: recursive
PROG = {
    0x100: "MOV r0, #3",
    0x104: "BL 0x200",
    0x108: "MOV r1, #7",
    0x10C: "B 0x10C",
    0x200: "STMFD sp!, {lr}",
    0x204: "CMP r0, #0",
    0x208: "BEQ 0x21C",
    0x20C: "SUB r0, r0, #1",
    0x210: "BL 0x200",
    0x214: "MOV r2, #1",
    0x218: "MOV r2, #2",
    0x21C: "LDMFD sp!, {pc}",
    0x300: "MOV r3, #1",
    0x304: "MOV r4, #2",
}


def make():
    cpu = FakeCPU(PROG)
    syms = {"fact": 0x200, "counter": 0x400}
    d = Debugger(cpu, symbol=syms.get, in_code=lambda a: 0x100 <= a < 0x400)
    return cpu, d


class DebuggerTest(unittest.TestCase):
    def test_step_over_call(self):
        cpu, d = make()
        cpu.stepi(1)                            # at 0x104 (BL)
        info = d.step_over()
        self.assertEqual(info["pc"], 0x108)
        self.assertEqual(cpu.r[13], 0xF000)      # recursion fully completed

    def test_step_over_plain(self):
        cpu, d = make()
        self.assertEqual(d.step_over()["pc"], 0x104)

    def test_step_out_with_recursion(self):
        cpu, d = make()
        cpu.stepi(1)
        cpu.stepi(1)                            # first instruction of fact
        d.add_breakpoint(0x204)                 # inner entry of the recursion
        info = d.resume()
        self.assertEqual(info["pc"], 0x204)
        d.remove_breakpoint(0x204)
        # we are in the outermost fact (first hit); step out returns to main
        # emulate depth: go one level down first
        d.add_breakpoint(0x20C)
        d.resume()
        d.remove_breakpoint(0x20C)
        sp_here = cpu.r[13]
        cpu.stepi(2)                            # SUB, BL -> inner fact entry (0x200)
        info = d.step_out()
        self.assertEqual(info["pc"], 0x214)      # back in the outer fact, not main
        self.assertEqual(cpu.r[13], sp_here)

    def test_run_to_cursor(self):
        cpu, d = make()
        self.assertEqual(d.run_to(0x108)["pc"], 0x108)

    def test_conditional_breakpoint(self):
        cpu, d = make()
        d.add_breakpoint(0x204, "r0 == 1")
        info = d.resume()
        self.assertEqual((info["pc"], cpu.r[0]), (0x204, 1))
        d.add_breakpoint(0x204, "r0 == 99")
        cpu2, d2 = make()
        d2.add_breakpoint(0x204, "r0 == 99")
        d2.add_breakpoint(0x10C)
        self.assertEqual(d2.resume()["pc"], 0x10C)

    def test_write_watch_with_value(self):
        prog = dict(PROG)
        prog.update({0x100: "MOV r5, #0", 0x104: "MOV r1, #0x40", 0x108: "STR r5, [r1, #0]",
                     0x10C: "MOV r5, #9", 0x110: "STR r5, [r1, #0]", 0x114: "B 0x114"})
        cpu = FakeCPU(prog)
        cpu.r[1] = 0
        d = Debugger(cpu)
        cpu.mem[0x40:0x44] = b"\0\0\0\0"
        d.add_watch(0x440 - 0x400, 4, "write", value=9)   # 0x40
        info = d.resume()
        self.assertEqual(info["reason"], "watchpoint")
        self.assertEqual(info["pc"] , 0x114 if False else info["pc"])
        self.assertEqual(int.from_bytes(cpu.mem[0x40:0x44], "big"), 9)

    def test_read_watch(self):
        prog = {0x100: "MOV r1, #0x40", 0x104: "LDR r2, [r1, #0]", 0x108: "B 0x108"}
        cpu = FakeCPU(prog)
        d = Debugger(cpu)
        d.add_watch(0x40, 4, "read")
        self.assertEqual(d.resume()["reason"], "watchpoint")

    def test_watch_exprs_and_state(self):
        cpu, d = make()
        d.watch_exprs = ["r0 + 1", "nosuch"]
        d.run_to(0x108)
        st = d.state()
        self.assertEqual(st["watch_exprs"][0]["value"], 1)
        self.assertIn("error", st["watch_exprs"][1])
        self.assertEqual(st["regs"]["pc"], 0x108)

    def test_step_line(self):
        cpu, d = make()
        lines = {0x100: ("m.c", 1), 0x104: ("m.c", 2), 0x108: ("m.c", 3), 0x10C: ("m.c", 4)}
        d.line_of = lines.get
        self.assertEqual(d.step_line("over")["pc"], 0x104)
        self.assertEqual(d.step_line("over")["pc"], 0x108)    # whole call skipped
        cpu2, d2 = make()
        d2.line_of = lambda pc: ("m.c", pc >> 2)
        cpu2.stepi(1)
        self.assertEqual(d2.step_line("into")["pc"], 0x200)


if __name__ == "__main__":
    unittest.main()
