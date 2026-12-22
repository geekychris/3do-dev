import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from elfbuild import sample_elf
from fakecpu import FakeCPU
from test_debugger_logic import PROG
from tdo.control import Controller
from tdo.dbginfo import DebugInfo

EXISTING = ['addr2sym', 'analog', 'break', 'breakpoints', 'continue', 'crashes', 'delete', 'devices', 'disasm', 'events', 'find_mem', 'folios', 'halt', 'help', 'hold', 'lightgun', 'load', 'load_state', 'log', 'mouse', 'options', 'os_audio', 'os_devices', 'os_diff', 'os_files', 'os_folios', 'os_graphics', 'os_item', 'os_items', 'os_memory', 'os_ports', 'os_semaphores', 'os_snapshot', 'os_summary', 'os_tasks', 'pause', 'ping', 'press', 'profile', 'ps', 'quit', 'read_mem', 'read_u32', 'reboot', 'record_gif', 'regs', 'release', 'reset', 'run', 'run_until', 'save_state', 'screenshot', 'sequence', 'set_device', 'set_option', 'set_reg', 'status', 'step', 'stepi', 'stop_info', 'swi_calls', 'swi_trace', 'symbols', 'tracepoint', 'unwatch', 'watch', 'write_mem', 'write_u32']

NEW = ["step_over", "step_out", "step_line", "run_to", "break_line", "break_if", "watch_ex", "watch_expr",
       "eval", "debug_state", "source_view", "hw_inspect", "rewind_enable", "rewind_run", "rewind",
       "rewind_status", "disasm_range", "coverage"]


def controller():
    cpu = FakeCPU(PROG)
    cpu.stop_info = lambda: cpu._info()
    sess = SimpleNamespace(emu=cpu, symbols=None, breakpoints=set(), watchpoints=set(),
                           symbolize=lambda a: None, resolve=lambda a: int(str(a), 0), load_base=lambda: 0, apply_input=lambda: None)
    return Controller(sess), cpu


class DebugCommandsTest(unittest.TestCase):
    def test_existing_commands_unchanged(self):
        have = {c["name"] for c in Controller.describe()}
        self.assertEqual(sorted(set(EXISTING) - have), [])

    def test_new_commands_documented(self):
        by = {c["name"]: c for c in Controller.describe()}
        for n in NEW:
            self.assertIn(n, by)
            self.assertTrue(by[n]["summary"], n)
        self.assertEqual([p["name"] for p in by["break_if"]["params"]], ["addr", "cond"])
        self.assertTrue(by["watch_expr"]["params"][0]["required"])

    def test_step_over_and_state(self):
        c, cpu = controller()
        c.handle("run_to", {"addr": 0x104})
        out = c.handle("step_over")
        self.assertEqual(out["pc"], "0x00000108")
        c.handle("watch_expr", {"expr": "r0 + 1"})
        st = c.handle("debug_state")
        self.assertEqual(st["regs"]["pc"], "0x00000108")
        self.assertEqual(st["watch_exprs"][0]["value"], 1)
        self.assertTrue(st["halted"])

    def test_break_if(self):
        c, cpu = controller()
        c.handle("break_if", {"addr": 0x204, "cond": "r0 == 1"})
        self.assertIn(0x204, cpu.bps)
        c._debugger().resume()
        self.assertEqual(cpu.r[0], 1)
        self.assertEqual(c.s.breakpoints, {0x204})

    def test_source_view_defaults_to_pc(self):
        c, cpu = controller()
        src = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, src)
        (src / "main.c").write_text("\n" * 20)
        di = DebugInfo(sample_elf(), [src])
        c.s.load_base = lambda: cpu.r[15] - 0x1008               # pc is fact's first row
        with mock.patch.object(c, "_debuginfo", return_value=di), mock.patch("tdo.control.repo_root", return_value=src):
            out = c.handle("source_view")
        self.assertEqual((out["file"], out["line"]), ("main.c", 12))

    def test_bad_params(self):
        c, _ = controller()
        with self.assertRaises(TypeError):
            c.handle("break_if", {"nonsense": 1})
        with self.assertRaises(ValueError):
            c.handle("watch_expr", {"expr": "1 $ 2"})


if __name__ == "__main__":
    unittest.main()


class ConditionalContinueTest(unittest.TestCase):
    def test_continue_with_frames_honours_condition(self):
        c, cpu = controller()
        cpu.frame_count = 0
        c.handle("break_if", {"addr": 0x204, "cond": "r0 == 1"})
        out = c.handle("continue", {"max_frames": 600})
        self.assertEqual(out["pc"], "0x00000204")
        self.assertEqual(cpu.r[0], 1)
        self.assertIn("frame", out)

    def test_unconditional_stops_at_first_hit(self):
        c, cpu = controller()
        c.handle("break", {"addr": 0x204})
        c.handle("continue", {"max_frames": 600})
        self.assertEqual(cpu.r[0], 3)

    def test_delete_and_plain_break_clear_conditions(self):
        c, cpu = controller()
        d = c._debugger()
        c.handle("break_if", {"addr": 0x204, "cond": "r0 == 1"})
        c.handle("delete", {"addr": 0x204})
        self.assertEqual(d.conds, {})
        c.handle("break_if", {"addr": 0x204, "cond": "r0 == 1"})
        c.handle("break", {"addr": 0x204})
        self.assertEqual(d.conds, {})
        c.handle("break_if", {"addr": 0x204, "cond": "r0 == 1"})
        c.handle("delete")
        self.assertEqual(d.conds, {})
        c.handle("break", {"addr": 0x204})
        c.handle("continue", {"max_frames": 600})
        self.assertEqual(cpu.r[0], 3)

    def test_debug_state_reports_source_error(self):
        c, cpu = controller()
        st = c.handle("debug_state")
        self.assertFalse(st["source"])
        self.assertTrue(st["source_error"])
