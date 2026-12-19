import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tdo import walkthrough as wt


class FakeDriver:
    def __init__(self, log_at=None, crash_at=None):
        self.f, self.log, self.held, self.said, self.presses = 0, [], [], [], []
        self.log_at, self.crash_at = log_at or {}, crash_at

    def frame(self): return self.f

    def step(self, n):
        for _ in range(n):
            self.f += 1
            if self.f in self.log_at:
                self.log.append(self.log_at[self.f])

    def hold(self, b, port=0):
        if b:
            self.presses.append((self.f, tuple(b), port))

    def log_has(self, n, since=0): return any(n in l for l in self.log)
    def crashes(self): return ["Data abort"] if self.crash_at and self.f >= self.crash_at else []
    def say(self, t): self.said.append((self.f, t))


def doc(**kw):
    d = {"version": 1, "game": "g", "iso": "build/g.iso",
         "steps": [{"frame": 30, "buttons": "A", "hold": 6, "caption": "Start"},
                   {"frame": 60, "buttons": "UP+B", "hold": 4, "port": 0, "caption": "Jump"}],
         "end": {"log": "G: done", "frame": 100}}
    d.update(kw)
    return d


class SchemaTest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(wt.validate(doc(), "g"), [])

    def test_errors(self):
        self.assertTrue(wt.validate(doc(version=2)))
        self.assertTrue(wt.validate(doc(game="x"), "g"))
        bad = doc()
        bad["steps"][1]["frame"] = 10
        self.assertTrue(any("backwards" in e for e in wt.validate(bad)))
        bad = doc()
        bad["steps"][0]["caption"] = "  "
        self.assertTrue(any("caption" in e for e in wt.validate(bad)))
        bad = doc()
        bad["steps"][0]["buttons"] = "NOPE"
        self.assertTrue(any("unknown button" in e for e in wt.validate(bad)))
        self.assertTrue(wt.validate(doc(end={"log": "", "frame": 1})))
        self.assertTrue(wt.validate(doc(end={"log": "x", "frame": 5})))
        self.assertTrue(wt.validate(doc(steps=[])))
        self.assertTrue(wt.validate([]))


class ReplayTest(unittest.TestCase):
    def test_replay_ok(self):
        d = FakeDriver(log_at={95: "G: done"})
        r = wt.replay(d, doc())
        self.assertTrue(r["ok"], r)
        self.assertEqual([x[0] for x in d.said], [30, 60])
        self.assertEqual(d.presses[0], (30, ("A",), 0))
        self.assertEqual(d.presses[1][1], ("UP", "B"))
        self.assertEqual(d.f, 100)

    def test_end_line_missing(self):
        r = wt.replay(FakeDriver(), doc())
        self.assertFalse(r["ok"])
        self.assertIn("not seen", r["error"])

    def test_crash_fails(self):
        r = wt.replay(FakeDriver(log_at={50: "G: done"}, crash_at=70), doc())
        self.assertFalse(r["ok"])
        self.assertIn("crash", r["error"])

    def test_invalid_doc_raises(self):
        with self.assertRaises(wt.WalkthroughError):
            wt.replay(FakeDriver(), doc(version=9))


class FilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "projects" / "g").mkdir(parents=True)
        (self.root / "docs").mkdir()
        (self.root / "docs" / "games.md").write_text(
            "| Game | a | b |\n|---|---|---|\n| [Rock Blaster](#rock-blaster) | 50 | 50 |\n| [G](#g) | 1 | 1 |\n")
        self.p = mock.patch.object(wt, "root", lambda: self.root)
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_load_and_list(self):
        (self.root / "projects" / "g" / "walkthrough.inputs").write_text(json.dumps(doc()))
        self.assertEqual(wt.games_with_walkthroughs(), ["g"])
        self.assertEqual(wt.load("g")["end"]["frame"], 100)
        self.assertEqual(wt.info("g")["steps"], 2)
        self.assertEqual(wt.games_in_docs(), ["rock_blaster", "g"])
        self.assertIn("tracked in RETROKIT-25", wt.index_markdown())

    def test_bad_names_and_files(self):
        with self.assertRaises(wt.WalkthroughError):
            wt.project_dir("../x")
        with self.assertRaises(wt.WalkthroughError):
            wt.load("g")
        (self.root / "projects" / "g" / "walkthrough.inputs").write_text("{nope")
        with self.assertRaises(wt.WalkthroughError):
            wt.load("g")

    def test_recorder(self):
        class Emu:
            frame_count = 0
            def step(self, n): self.frame_count += n
            def press(self, b, f, r, p): self.frame_count += f + r
        e = Emu()
        r = wt.Recorder(e, "g")
        e.step(30)
        r.press("a+up", caption="Go")
        with self.assertRaises(wt.WalkthroughError):
            r.press("A", caption="")
        d = r.finish("G: done")
        self.assertEqual(d["steps"][0], {"frame": 30, "buttons": "A+UP", "hold": 6, "port": 0, "caption": "Go"})
        self.assertEqual(d["end"]["frame"], 42)
        self.assertEqual(wt.load("g")["steps"][0]["caption"], "Go")


if __name__ == "__main__":
    unittest.main()


class ReplayTestScriptStrictTest(unittest.TestCase):
    """tools/tdo/tests/test_walkthroughs.py main(): strict mode (TDO_REQUIRE_BUILT) must not pass vacuously."""

    def setUp(self):
        import importlib.util
        import os
        spec = importlib.util.spec_from_file_location(
            "replay_script", Path(__file__).resolve().parents[1] / "test_walkthroughs.py")
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)
        self.tmp = tempfile.TemporaryDirectory()
        self.m.ROOT = Path(self.tmp.name)
        (self.m.ROOT / "projects" / "g").mkdir(parents=True)
        self.env = mock.patch.dict(os.environ, {"TDO_REQUIRE_BUILT": "1"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_strict_none_recorded_fails(self):
        with mock.patch.object(self.m.walkthrough, "games_with_walkthroughs", return_value=[]):
            self.assertEqual(self.m.main([]), 1)

    def test_nonstrict_none_recorded_skips_loudly(self):
        import os
        with mock.patch.dict(os.environ, {"TDO_REQUIRE_BUILT": ""}), \
                mock.patch.object(self.m.walkthrough, "games_with_walkthroughs", return_value=[]):
            self.assertEqual(self.m.main([]), 0)

    def test_strict_missing_iso_fails(self):
        self.assertEqual(self.m.main(["g"]), 1)

    def test_nonstrict_missing_iso_skips_and_fails_nothing(self):
        import os
        with mock.patch.dict(os.environ, {"TDO_REQUIRE_BUILT": ""}):
            self.assertEqual(self.m.main(["g"]), 0)

    def test_built_game_runs_check_in_subprocess(self):
        (self.m.ROOT / "projects" / "g" / "build").mkdir()
        (self.m.ROOT / "projects" / "g" / "build" / "g.iso").write_text("x")
        with mock.patch.object(self.m, "check_one", return_value=("g", False, "boom")):
            self.assertEqual(self.m.main(["g"]), 1)
        with mock.patch.object(self.m, "check_one", return_value=("g", True, "")):
            self.assertEqual(self.m.main(["g"]), 0)
