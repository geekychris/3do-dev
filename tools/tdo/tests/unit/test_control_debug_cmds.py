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
from tdo.core import Emulator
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


class UnwatchTest(unittest.TestCase):
    def test_unwatch_removes_the_row_and_its_value_filter(self):
        c, cpu = controller()
        c.handle("watch_ex", {"addr": 0x8000, "value": 5})
        c.handle("unwatch", {"addr": 0x8000})
        self.assertEqual(c.handle("debug_state")["watchpoints"], [])
        c.handle("watch_ex", {"addr": 0x8000, "value": 5})
        c.handle("unwatch")
        self.assertEqual(c.handle("debug_state")["watchpoints"], [])
        c.handle("watch", {"addr": 0x8000})
        self.assertIsNone(c.handle("debug_state")["watchpoints"][0]["value"])


class FreeRunConditionTest(unittest.TestCase):
    """`run`, `step`, `press` and continue(max_frames=0) all advance through Emulator.step."""

    def emulator(self, values):
        """A core that halts mid-frame once per value in ``values`` (a hit), then finishes the frame."""
        state = SimpleNamespace(halted=False, frames=0, hits=list(values), value=None, resumed=0)

        class Lib:
            def tdo_frame_count(self):
                return state.frames

            def retro_run(self):
                if state.hits:
                    state.value, state.halted = state.hits.pop(0), True
                else:
                    state.frames += 1

            def tdo_dbg_halted(self):
                return state.halted

            def tdo_dbg_continue(self):
                state.halted, state.resumed = False, state.resumed + 1

            def tdo_dbg_stop_info(self, out):
                out[0], out[1] = 2, 0x204

            def tdo_debug_read(self, buf, n):
                return 0

        e = Emulator.__new__(Emulator)
        e.lib, e.has_harness, e.debug_v2 = Lib(), True, True
        e.frame_count, e.frame_hook, e.stop_filter = 0, None, None
        return e, state

    def test_step_resumes_past_a_false_condition(self):
        e, state = self.emulator([1, 4, 3, 2])
        e.stop_filter = lambda info: state.value == 3
        self.assertEqual(e.step(10), 0)
        self.assertEqual((state.value, state.halted, state.resumed), (3, True, 2))

    def test_continue_without_frames_installs_the_condition(self):
        c, cpu = controller()
        cpu.cont = lambda: None
        c.handle("break_if", {"addr": 0x204, "cond": "r0 == 1"})
        c.handle("continue", {"max_frames": 0})
        info = {"halted": True, "reason": "breakpoint", "pc": 0x204}
        self.assertFalse(cpu.stop_filter(info))
        cpu.r[0] = 1
        self.assertTrue(cpu.stop_filter(info))


class HardwareTest(unittest.TestCase):
    def test_no_register_access_is_reported_not_zeroed(self):
        c, _ = controller()
        out = c.handle("hw_inspect", {"chip": "clio"})
        self.assertFalse(out["available"])
        self.assertNotIn("regs", out)

    def test_registers_come_from_the_peek(self):
        c, cpu = controller()
        cpu.hw_peek = lambda a: 0x02020000
        self.assertEqual(c.handle("hw_inspect", {"chip": "clio"})["regs"]["revision"], "0x02020000")


class LiveDisassemblyTest(unittest.TestCase):
    def test_code_at_pc_is_decoded_not_data(self):
        c, cpu = controller()
        lines = c.handle("disasm_range", {"addr": "pc", "count": 3})["lines"]
        self.assertEqual([x["kind"] for x in lines], ["code"] * 3)
