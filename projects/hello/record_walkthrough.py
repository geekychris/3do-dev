"""Record hello's walkthrough: `./3do walkthrough record hello` (run once by a person; needs the built
ISO, BIOS and core). Writes walkthrough.inputs, screenshots/hello.png and a WALKTHROUGH.md skeleton.
Uses walkthrough.Recorder because hello/test.py drives Emulator directly (not PortTest).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "tdo" / "src"))

from tdo import walkthrough  # noqa: E402
from tdo.core import Emulator  # noqa: E402

HERE = Path(__file__).resolve().parent
ISO = HERE / "build" / "hello.iso"


def main(emu_factory=Emulator, iso=ISO, out=None, shots=None, write_md=True):
    with emu_factory() as emu:
        emu.load(iso)
        if not emu.run_until_log("hello: ready", 1500):
            print("FAIL: hello never reached 'hello: ready'")
            return 1
        rec = walkthrough.Recorder(emu, "hello", screens=True)
        rec.wait(30)  # main loop must be running: DoControlPad only reports new presses
        c = emu.log_cursor()
        rec.press("A", caption="Press A: the program logs the press and redraws", frames=6)
        if not emu.run_until_log("hello: A pressed", 60, since=c):
            print("FAIL: 'hello: A pressed' not logged")
            return 1
        shots = shots or HERE / "screenshots"
        shots.mkdir(parents=True, exist_ok=True)
        emu.screenshot(shots / "hello.png")
        rec.finish("hello: A pressed", out=out)
    if write_md:
        walkthrough.write_walkthrough_md("hello", ["hello"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
