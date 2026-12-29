"""One unittest per emulator/toolchain suite, so a run that cannot execute them says so by name.

Each test skips with the missing prerequisite (or fails when TDO_REQUIRE_BUILT is set) and otherwise
runs the suite's script in a subprocess. Stdlib only; nothing is downloaded or built here.

    PYTHONPATH=tools/tdo/src .venv/bin/python -m unittest discover -s tools/tdo/tests/gated -v
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
TIMEOUT = 1800
TESTS = "tools/tdo/tests"


def _core():
    ext = "dylib" if sys.platform == "darwin" else "so"
    path = ROOT / "emulator" / "build" / f"opera_libretro.{ext}"
    return None if path.is_file() else f"the Opera core ({path.relative_to(ROOT).as_posix()})"


def _iso(project):
    return None if any((ROOT / "projects" / project / "build").glob("*.iso")) \
        else f"a built projects/{project}/build/*.iso"


def _recorded_iso():
    games = [p.parent.name for p in ROOT.glob("projects/*/walkthrough.inputs")]
    return None if any(_iso(g) is None for g in games) else "the ISO of at least one game with a recorded walkthrough"


def _playwright():
    return None if importlib.util.find_spec("playwright") else "Playwright (the `ui` extra)"


def _tool(name):
    local = ROOT / "third_party" / "3do-devkit" / "bin" / "compiler" / "linux" / name
    return None if shutil.which(name) or local.is_file() else f"the Norcroft {name}"


# test method name -> script, relative to the repository root
SUITES = {
    "test_remote": f"{TESTS}/test_remote.py",
    "test_debugger_dbtest": f"{TESTS}/emu/test_debugger_dbtest.py",
    "test_walkthrough_window": f"{TESTS}/emu/test_walkthrough_window.py",
    "test_debugger_ui": f"{TESTS}/ui/test_debugger_ui.py",
    "test_walkthroughs": f"{TESTS}/test_walkthroughs.py",
    "test_disasm_armasm": f"{TESTS}/test_disasm_armasm.py",
}
# test method name -> what it needs; each entry returns None when present
NEEDS = {
    "test_remote": lambda: [_core(), _iso("demo")],
    "test_debugger_dbtest": lambda: [_core(), _iso("dbtest")],
    "test_walkthrough_window": lambda: [_core(), _iso("hello")],
    "test_debugger_ui": lambda: [_playwright(), _core(), _iso("dbtest")],
    "test_walkthroughs": lambda: [_core(), _recorded_iso()],
    "test_disasm_armasm": lambda: [_tool("armasm"), _tool("armlink")],
}
for _script in sorted(ROOT.glob("projects/*/test.py")):
    _project = _script.parent.name
    SUITES[f"test_project_{_project}"] = f"projects/{_project}/test.py"
    NEEDS[f"test_project_{_project}"] = lambda p=_project: [_core(), _iso(p)]


def missing(name):
    return [what for what in NEEDS[name]() if what]


class GatedSuites(unittest.TestCase):
    def unavailable(self, message):
        if os.environ.get("TDO_REQUIRE_BUILT"):
            self.fail(f"{message} (TDO_REQUIRE_BUILT is set)")
        self.skipTest(message)

    def run_suite(self, name):
        script = SUITES[name]
        lacking = missing(name)
        if lacking:
            self.unavailable(f"{script}: needs {', '.join(lacking)} (run ./setup.sh and ./3do build; "
                             "Docker, BIOS and the Opera core are not available in Jenkins)")
        env = {**os.environ, "PYTHONPATH": str(ROOT / "tools" / "tdo" / "src"), "TDO_ROOT": str(ROOT)}
        r = subprocess.run([sys.executable, str(ROOT / script)], cwd=str(ROOT), env=env,
                           capture_output=True, text=True, timeout=TIMEOUT)
        self.assertEqual(r.returncode, 0, f"{script}\n{(r.stdout + r.stderr)[-3000:]}")
        # an unindented SKIP line is the script skipping itself; indented ones are single checks
        skipped = [line for line in r.stdout.splitlines() if line.startswith("SKIP")]
        if skipped:
            self.unavailable(f"{script}: {skipped[0]}")


for _name in SUITES:
    setattr(GatedSuites, _name, lambda self, n=_name: self.run_suite(n))


if __name__ == "__main__":
    unittest.main()
