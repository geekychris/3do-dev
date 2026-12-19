"""Static check (no `mcp` import needed): every emu_*/disasm_* MCP tool that calls a session
command names a command that exists on the Controller, and the new tools are present."""
import re
import unittest
from pathlib import Path

from tdo.control import Controller

SRC = (Path(__file__).resolve().parents[2] / "src" / "tdo" / "mcp_server.py").read_text()

NEW_TOOLS = ["disasm_range", "disasm_xrefs", "disasm_annotate", "disasm_export", "disasm_coverage",
             "emu_step_over", "emu_step_out", "emu_step_line", "emu_run_to", "emu_break_line",
             "emu_break_if", "emu_watch_ex", "emu_watch_expr", "emu_debug_state", "emu_hw_inspect",
             "emu_rewind_enable", "emu_rewind_run", "emu_rewind", "emu_rewind_status"]


class McpSurfaceTest(unittest.TestCase):
    def test_tools_present(self):
        defs = set(re.findall(r"^def (\w+)\(", SRC, re.M))
        for t in NEW_TOOLS:
            self.assertIn(t, defs)

    def test_calls_map_to_commands(self):
        have = {c["name"] for c in Controller.describe()}
        called = set(re.findall(r'_call\("(\w+)"', SRC))
        self.assertEqual(sorted(called - have), [])
        self.assertIn("step_over", called)


if __name__ == "__main__":
    unittest.main()
