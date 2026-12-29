"""Every committed script replays end to end through walkthrough.check() with a fake emulator.

This proves the replay harness (loading, ordering, waiting for lines, button delivery), not the games:
the fake logs whatever each script expects. The real check is tests/gated, which needs the BIOS.
"""
import copy
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tdo import core
from tdo import walkthrough as wt


class FakeEmulator:
    def __init__(self, doc, drop=None):
        self.doc, self.drop = doc, drop
        self.frame_count, self.debug_log, self.pending, self.pressed = 0, [], {}, []
        self.index, self.holding = 0, False

    def __call__(self):
        if not (core.default_system_dir() / "panafz10.bin").is_file():
            raise FileNotFoundError("panafz10.bin")
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def load(self, iso):
        pass

    def step(self, n):
        for _ in range(n):
            self.frame_count += 1
            self.debug_log += self.pending.pop(self.frame_count, [])

    def set_buttons(self, buttons=(), port=0):
        if not self.holding:                       # calls come in pairs: press, then release
            self.holding = True
            self.pressed.append((list(buttons), port))
            return
        self.holding = False
        step = self.doc["steps"][self.index]
        lines = [step["expect"]] if "expect" in step and self.index != self.drop else []
        self.index += 1
        if self.index == len(self.doc["steps"]) and self.doc["end"]["log"] not in lines:
            lines.append(self.doc["end"]["log"])
        self.pending.setdefault(self.frame_count + 1, []).extend(lines)


class HarnessTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "panafz10.bin").write_bytes(b"stub BIOS")
        env = mock.patch.dict(os.environ, {"TDO_BIOS_DIR": tmp.name})
        env.start()
        self.addCleanup(env.stop)

    def check(self, game, drop=None):
        doc = copy.deepcopy(wt.load(game))
        for part in [*doc["steps"], doc["end"]]:
            part.pop("screen", None)               # picture hashes need the real emulator
        emu = FakeEmulator(doc, drop)
        with mock.patch.object(core, "Emulator", emu), mock.patch.object(wt, "load", return_value=doc), \
                mock.patch.object(wt, "iso_path", return_value=Path("stub.iso")):
            return doc, emu, wt.check(game)

    def test_every_script_replays(self):
        for game in wt.games_with_walkthroughs():
            with self.subTest(game=game):
                doc, emu, res = self.check(game)
                self.assertTrue(res["ok"], res)
                self.assertEqual(emu.pressed, [(wt._buttons(s.get("buttons", "")), s.get("port", 0))
                                               for s in doc["steps"]])

    def test_a_dropped_line_fails_that_step(self):
        for game in wt.games_in_docs():
            with self.subTest(game=game):
                steps = wt.load(game)["steps"]
                i = max(n for n, s in enumerate(steps) if "expect" in s
                        and not any(s["expect"] in x.get("expect", "") for x in steps[n + 1:]))
                if i == len(steps) - 1 and steps[i]["expect"] == wt.load(game)["end"]["log"]:
                    i = 0
                _, _, res = self.check(game, drop=i)
                self.assertFalse(res["ok"], res)
                self.assertIn(f"step {i} ", res["error"])


if __name__ == "__main__":
    unittest.main()
