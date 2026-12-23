"""Smoke test for dbtest (run by `./3do test dbtest`): boots, logs the tick line deterministically."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "tdo" / "src"))

from tdo.core import Emulator  # noqa: E402

ISO = Path(__file__).resolve().parent / "build" / "dbtest.iso"
failures = []


def check(name, ok):
    print(f"  {'PASS' if ok else 'FAIL'} {name}")
    if not ok:
        failures.append(name)


with Emulator() as emu:
    emu.load(ISO)
    check("boots to ready", emu.run_until_log("dbtest: ready", 1500))
    check("tick 30 logged", emu.run_until_log("dbtest: tick 30 counter=30", 600))
    if failures:
        print("\n".join(emu.debug_log[-15:]))

print(f"{'FAIL' if failures else 'PASS'}: dbtest")
sys.exit(1 if failures else 0)
