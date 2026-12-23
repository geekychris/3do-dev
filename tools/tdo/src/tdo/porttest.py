"""Standard headless test for games ported with the sdk/amiga layer.

A game's projects/<name>/test.py is usually just:

    import sys; sys.path.insert(0, __import__("pathlib").Path(__file__).resolve().parents[2].joinpath("tools/tdo/src").as_posix())
    from tdo.porttest import PortTest
    t = PortTest("rock_blaster")
    t.boot()                                   # AMIGA3DO: ready
    t.shot("title")
    t.start(["P"], expect="state=PLAYING")     # press P, expect a log line
    t.play(frames=300, hold=["A", "LEFT"])     # hold buttons for a while
    t.shot("playing", min_colours=3)
    t.check_speed(min_fps=45)                  # from AMIGA3DO: frame=N lines
    t.quit()                                   # X -> AMIGA3DO: exit
    t.finish()                                 # prints PASS/FAIL, exits 0/1

Screenshots go to projects/<name>/build/test-<label>.png.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from .core import Emulator, repo_root


class PortTest:
    def __init__(self, name: str, iso: str | None = None):
        self.name = name
        self.dir = repo_root() / "projects" / name
        self.iso = Path(iso) if iso else self.dir / "build" / f"{name}.iso"
        self.failures: list[str] = []
        self.emu = Emulator()
        self.emu.load(self.iso)
        # TDO_WALKTHROUGH_RECORD=1 (./3do walkthrough <game> --record): log the inputs this test sends as
        # walkthrough steps and copy the screenshots; finish() writes walkthrough.inputs + WALKTHROUGH.md.
        self.recording = bool(os.environ.get("TDO_WALKTHROUGH_RECORD"))
        self._steps: list[dict] = []
        self._shots: list[str] = []

    # ------------------------------------------------------------ reporting
    def check(self, label: str, ok: bool, detail: str = "") -> bool:
        print(f"  {'PASS' if ok else 'FAIL'} {label}" + (f"  ({detail})" if detail and not ok else ""))
        if not ok:
            self.failures.append(label)
        return ok

    def log_tail(self, n: int = 15) -> str:
        return "\n".join(self.emu.debug_log[-n:])

    # ------------------------------------------------------------ steps
    def boot(self, max_frames: int = 1500):
        ok = self.emu.run_until_log("AMIGA3DO: ready", max_frames, since=0)
        self.check("boots (AMIGA3DO: ready)", ok, self.log_tail())
        self.emu.step(30)   # let the main loop start: presses need an edge
        return ok

    def wait_log(self, text: str, max_frames: int = 600, label: str | None = None) -> bool:
        return self.check(label or f"log '{text}'", self.emu.run_until_log(text, max_frames))

    def _rec(self, buttons, hold: int, caption: str, port: int = 0):
        if self.recording and buttons and hold >= 1:
            spec = "+".join(b.upper() for b in buttons)
            self._steps.append({"frame": self.emu.frame_count, "buttons": spec, "hold": hold,
                                "port": port, "caption": caption})

    def press(self, buttons, hold: int = 6, release: int = 6):
        b = [buttons] if isinstance(buttons, str) else list(buttons)
        self._rec(b, hold, f"Press {'+'.join(b)}")
        self.emu.press(list(buttons) if not isinstance(buttons, str) else [buttons], hold, release)

    def start(self, buttons=("P",), expect: str | None = None, max_frames: int = 300):
        c = self.emu.log_cursor()
        self.press(buttons)
        if expect:
            self.check(f"start with {'+'.join(buttons)} -> '{expect}'",
                       self.emu.run_until_log(expect, max_frames, since=c), self.log_tail())

    def play(self, frames: int = 300, hold=(), port: int = 0):
        if self.recording and hold and self._steps and self._steps[-1]["buttons"] == "+".join(h.upper() for h in hold) \
                and self._steps[-1]["port"] == port and self._steps[-1]["frame"] + self._steps[-1]["hold"] == self.emu.frame_count:
            self._steps[-1]["hold"] += frames                 # merge consecutive identical holds
            self.emu.set_buttons(list(hold), port)
            self.emu.step(frames)
            self.emu.set_buttons([], port)
            return
        self._rec(list(hold), frames, f"Hold {'+'.join(hold)}" if hold else "", port)
        self.emu.set_buttons(list(hold), port)
        self.emu.step(frames)
        self.emu.set_buttons([], port)

    def shot(self, label: str, min_colours: int = 2):
        out = self.dir / "build" / f"test-{label}.png"
        img = self.emu.screenshot(out, scale=2)
        if self.recording:
            self._shots.append(label)
        colours = len(img.getcolors(1 << 16) or [])
        self.check(f"screen '{label}' has content ({colours} colours)", colours >= min_colours)
        return img

    def check_speed(self, min_fps: float = 45.0, max_wait: int = 1800):
        """Measure frames/s from two consecutive 'AMIGA3DO: frame=' lines."""
        c = self.emu.log_cursor()
        if not self.emu.run_until_log("AMIGA3DO: frame=", max_wait, since=c):
            return self.check("speed measured", False, "no AMIGA3DO: frame= line")
        f0 = self.emu.frame_count
        c = self.emu.log_cursor()
        if not self.emu.run_until_log("AMIGA3DO: frame=", max_wait, since=c):
            return self.check("speed measured", False, "only one frame= line")
        vbls = self.emu.frame_count - f0
        fps = 250 * self.emu.fps / max(vbls, 1)
        return self.check(f"speed {fps:.1f} fps (>= {min_fps})", fps >= min_fps)

    def check_game_speed(self, min_steps: float = 45.0, max_wait: int = 1800):
        """For games using gfx_steps(): game logic steps/s, from two
        consecutive 'AMIGA3DO: steps=' lines (250 steps apart)."""
        c = self.emu.log_cursor()
        if not self.emu.run_until_log("AMIGA3DO: steps=", max_wait, since=c):
            return self.check("game speed measured", False, "no AMIGA3DO: steps= line")
        f0 = self.emu.frame_count
        c = self.emu.log_cursor()
        if not self.emu.run_until_log("AMIGA3DO: steps=", max_wait, since=c):
            return self.check("game speed measured", False, "only one steps= line")
        rate = 250 * self.emu.fps / max(self.emu.frame_count - f0, 1)
        return self.check(f"game speed {rate:.1f} steps/s (>= {min_steps})", rate >= min_steps)

    def report_fps(self, max_wait: int = 1800) -> float:
        """Drawn frames/s (informational, never fails)."""
        c = self.emu.log_cursor()
        if not self.emu.run_until_log("AMIGA3DO: frame=", max_wait, since=c):
            return 0.0
        f0 = self.emu.frame_count
        c = self.emu.log_cursor()
        if not self.emu.run_until_log("AMIGA3DO: frame=", max_wait, since=c):
            return 0.0
        fps = 250 * self.emu.fps / max(self.emu.frame_count - f0, 1)
        print(f"  INFO drawing {fps:.1f} fps")
        return fps

    def quit(self, max_frames: int = 300):
        c = self.emu.log_cursor()
        self.press("X")
        self.check("X quits (AMIGA3DO: exit)",
                   self.emu.run_until_log("AMIGA3DO: exit", max_frames, since=c), self.log_tail())

    def _write_walkthrough(self):
        from . import walkthrough as wt
        if self.failures:
            print("  not writing the walkthrough: the test failed")
            return
        shots = self.dir / "screenshots"
        shots.mkdir(exist_ok=True)
        for label in self._shots:
            shutil.copy(self.dir / "build" / f"test-{label}.png", shots / f"{label}.png")
        rec = wt.Recorder(self.emu, self.name)
        rec.steps = self._steps
        wt.write_walkthrough_md(self.name, self._shots)
        rec.finish("AMIGA3DO: exit")
        print(f"  recorded {len(self._steps)} steps, end frame {self.emu.frame_count}")

    def finish(self):
        if self.recording:
            self._write_walkthrough()
        self.emu.close()
        print(f"{'FAIL' if self.failures else 'PASS'}: {self.name} ({len(self.failures)} failure(s))")
        sys.exit(1 if self.failures else 0)
