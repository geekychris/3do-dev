import hashlib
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


def rdoc(**kw):
    d = {"version": 1, "game": "g", "iso": "build/g.iso",
         "steps": [{"wait": 0, "buttons": "", "hold": 1, "expect": "G: ready", "within": 500, "caption": "Boot"},
                   {"wait": 30, "buttons": "A", "expect": "G: started", "caption": "Start"},
                   {"wait": 6, "buttons": "X", "caption": "Quit"}],
         "end": {"log": "G: exit", "within": 100}}
    d.update(kw)
    return d


class ReactiveDriver(FakeDriver):
    """Logs a line DELAY frames after boot and after each button press."""

    def __init__(self, boot=100, replies=("G: started", "G: exit"), delay=10, **kw):
        super().__init__(log_at={boot: "G: ready"}, **kw)
        self.replies, self.delay = list(replies), delay

    def hold(self, b, port=0):
        super().hold(b, port)
        self.held.append((tuple(b), port))
        if b and self.replies:
            line = self.replies.pop(0)
            if line:
                self.log_at[self.f + self.delay] = line

    def log_has(self, n, since=0): return any(n in l for l in self.log[since:])
    def log_len(self): return len(self.log)


class RelativeSchemaTest(unittest.TestCase):
    def errors(self, step=1, end=None, **change):
        d = rdoc()
        d["steps"][step].update(change)
        if end is not None:
            d["end"] = end
        return wt.validate(d, "g")

    def test_valid(self):
        self.assertEqual(wt.validate(rdoc(), "g"), [])

    def test_errors(self):
        self.assertTrue(any("mix" in e for e in self.errors(frame=5)))
        for bad in ({"wait": -1}, {"wait": True}, {"expect": ""}, {"expect": 3}, {"within": 0},
                    {"within": 20001}, {"within": True}, {"screen": "0" * 64}):
            self.assertTrue(self.errors(**bad), bad)
        self.assertTrue(any("within needs expect" in e for e in self.errors(step=2, within=5)))
        d = rdoc()
        del d["steps"][1]["wait"]
        self.assertTrue(any("wait" in e for e in wt.validate(d)))
        for end in ({"log": "x"}, {"log": "x", "frame": 5}, {"log": "x", "within": -1},
                    {"log": "x", "within": 1, "frame": 5}):
            self.assertTrue(self.errors(end=end), end)
        for key, value in (("expect", "x"), ("within", 5)):
            d = doc()
            d["steps"][0][key] = value
            self.assertTrue(any(key in e for e in wt.validate(d)))
        d = doc()
        del d["steps"][0]["frame"]
        self.assertTrue(wt.validate(d))


class RelativeReplayTest(unittest.TestCase):
    def test_presses_follow_the_expected_lines(self):
        for boot in (100, 400):
            d = ReactiveDriver(boot=boot)
            r = wt.replay(d, rdoc())
            self.assertTrue(r["ok"], r)
            self.assertEqual(d.presses[0], (boot + 30, ("A",), 0))
            self.assertEqual(d.presses[1], (boot + 30 + 10 + 6, ("X",), 0))
            self.assertEqual(d.held[-1], ((), 0))
            self.assertEqual([t for _, t in d.said], ["Boot", "Start", "Quit"])
            self.assertEqual(r["end_frame"], d.f)

    def test_missing_expect_fails_by_name(self):
        d = ReactiveDriver(replies=())
        r = wt.replay(d, rdoc())
        self.assertFalse(r["ok"])
        for part in ("step 1", "Start", "'G: started'"):
            self.assertIn(part, r["error"])
        self.assertEqual([p[1] for p in d.presses], [("A",)])

    def test_a_line_from_before_the_press_does_not_count(self):
        d = ReactiveDriver(replies=())
        d.log_at[110] = "G: started"
        self.assertFalse(wt.replay(d, rdoc())["ok"])

    def test_missing_end_and_crash_fail(self):
        r = wt.replay(ReactiveDriver(replies=("G: started", "")), rdoc())
        self.assertFalse(r["ok"])
        self.assertIn("not seen", r["error"])
        r = wt.replay(ReactiveDriver(crash_at=120), rdoc())
        self.assertFalse(r["ok"])
        self.assertIn("crash", r["error"])


class CrashLineTest(unittest.TestCase):
    def test_game_status_lines_are_not_crashes(self):
        emu = mock.Mock()
        emu.debug_log = ["A3D: st state=1 docks=0 crashes=0", "STATE state=CRASHING", "CRASH lives=2"]
        self.assertEqual(wt.EmuDriver(emu).crashes(), [])
        for line in ("Data abort at 0x10", "Prefetch abort", "undefined instruction", "Unhandled exception"):
            emu.debug_log = [line]
            self.assertEqual(wt.EmuDriver(emu).crashes(), [line])


class ScreenEmu:
    """Fake emulator whose picture depends on the frame number."""
    frame_count = 0

    def step(self, n): self.frame_count += n
    def press(self, b, f, r, p): self.frame_count += f + r

    def frame(self):
        return mock.Mock(width=2, height=1, rgb=bytes([self.frame_count % 256]) * 6)


def shot(frame):
    return hashlib.sha256(b"2x1:" + bytes([frame % 256]) * 6).hexdigest()


class ScreenDriver(FakeDriver):
    def screen_hash(self):
        return shot(self.f)


def screen_doc(first=30, end=100):
    d = doc()
    d["steps"][0]["screen"] = shot(first)
    d["steps"][1]["screen"] = shot(60)
    d["end"]["screen"] = shot(end)
    return d


class ScreenCheckpointTest(unittest.TestCase):
    def test_screen_checkpoints_validate(self):
        self.assertEqual(wt.validate(doc()), [])
        self.assertEqual(wt.validate(screen_doc()), [])
        for bad in ("abc", "g" * 64, shot(1).upper(), 5, None):
            d = screen_doc()
            d["steps"][0]["screen"] = bad
            self.assertTrue(any("screen" in e for e in wt.validate(d)), bad)
            d = screen_doc()
            d["end"]["screen"] = bad
            self.assertTrue(any("screen" in e for e in wt.validate(d)), bad)

    def record(self, emu, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            r = wt.Recorder(emu, "g", **kw)
            emu.step(30)
            r.press("A", caption="Go")
            return r.finish("G: done", out=Path(tmp) / "w")

    def test_recorder_screens_opt_in(self):
        d = self.record(ScreenEmu(), screens=True)
        self.assertEqual(d["steps"][0]["screen"], shot(30))
        self.assertEqual(d["end"]["screen"], shot(42))
        d = self.record(ScreenEmu())
        self.assertNotIn("screen", d["steps"][0])
        self.assertNotIn("screen", d["end"])

        class Blind(ScreenEmu):
            def frame(self): return None

        d = self.record(Blind(), screens=True)
        self.assertNotIn("screen", d["steps"][0])
        self.assertNotIn("screen", d["end"])

    def test_replay_screen_mismatch_fails(self):
        r = wt.replay(ScreenDriver(log_at={95: "G: done"}), screen_doc())
        self.assertTrue(r["ok"], r)
        for kw, frame in (({"first": 31}, 30), ({"end": 99}, 100)):
            d = ScreenDriver(log_at={95: "G: done"})
            r = wt.replay(d, screen_doc(**kw))
            self.assertFalse(r["ok"], r)
            self.assertEqual(r["error"], f"screen at frame {frame} differs from the recording")
            self.assertEqual(r["frame"], frame)
        r = wt.replay(FakeDriver(log_at={95: "G: done"}), screen_doc(first=31))
        self.assertTrue(r["ok"], r)

    def test_hello_has_checkpoints(self):
        hello = wt.load("hello")
        for part in [*hello["steps"], hello["end"]]:
            self.assertIn("screen", part)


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
        self.assertIn("no walkthrough yet", wt.index_markdown())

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


class RelativeFilesTest(FilesTest):
    def test_info_index_and_no_overwrite(self):
        d = self.root / "projects" / "g"
        (d / "walkthrough.inputs").write_text(json.dumps(rdoc()))
        self.assertIsNone(wt.info("g")["end_frame"])
        self.assertIn("| 3 | - |", wt.index_markdown())
        (d / "WALKTHROUGH.md").write_text("by hand\n")
        wt.write_walkthrough_md("g", ["title"])
        self.assertEqual((d / "WALKTHROUGH.md").read_text(), "by hand\n")


class BiosDirTest(unittest.TestCase):
    def test_env_overrides_bios_directory(self):
        import os
        from tdo import core
        with mock.patch.dict(os.environ):
            for empty in (None, ""):
                os.environ.pop("TDO_BIOS_DIR", None)
                if empty is not None:
                    os.environ["TDO_BIOS_DIR"] = empty
                self.assertEqual(core.default_system_dir(), core.repo_root() / "bios")
            with tempfile.TemporaryDirectory() as tmp:
                os.environ["TDO_BIOS_DIR"] = tmp
                self.assertEqual(core.default_system_dir(), Path(tmp).resolve())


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
        os.environ.pop("TDO_REQUIRE_WALKTHROUGHS", None)     # patch.dict restores it

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_strict_none_recorded_skips_with_reason(self):
        import contextlib, io
        buf = io.StringIO()
        with mock.patch.object(self.m.walkthrough, "games_with_walkthroughs", return_value=[]), \
                contextlib.redirect_stdout(buf):
            self.assertEqual(self.m.main([]), 0)
        out = buf.getvalue()
        self.assertIn("SKIP", out)
        self.assertIn("record hello", out)
        self.assertNotIn("PASS", out)

    def test_require_walkthroughs_env_fails_when_none(self):
        import os
        with mock.patch.dict(os.environ, {"TDO_REQUIRE_WALKTHROUGHS": "1"}), \
                mock.patch.object(self.m.walkthrough, "games_with_walkthroughs", return_value=[]):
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


class RecordFlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "projects" / "g").mkdir(parents=True)
        (self.root / "projects" / "g" / "Makefile").write_text("")
        (self.root / "docs").mkdir()
        (self.root / "docs" / "games.md").write_text("| Game | a |\n|---|---|\n| [G](#g) | 1 |\n")
        p = mock.patch.object(wt, "root", lambda: self.root)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_record_prereqs_missing(self):
        absent = self.root / "absent"                    # do not see this machine's BIOS or core
        for name in ("default_system_dir", "default_core_path"):
            p = mock.patch(f"tdo.core.{name}", return_value=absent)
            p.start()
            self.addCleanup(p.stop)
        with mock.patch("shutil.which", return_value=None):
            missing = wt.record_prereqs("g")
        text = " ".join(missing)
        self.assertIn("docker", text)
        self.assertIn("BIOS", text)
        self.assertIn("core", text)
        with mock.patch("shutil.which", return_value=None):
            self.assertEqual(wt.record_flow("g"), 2)
        self.assertEqual(list((self.root / "projects" / "g").iterdir()), [self.root / "projects" / "g" / "Makefile"])
        self.assertFalse((self.root / "docs" / "WALKTHROUGHS.md").exists())

    def test_record_flow_runs_build_record_check_twice_index(self):
        calls = []
        with mock.patch.object(wt, "record_prereqs", return_value=[]), \
                mock.patch.object(wt, "record", side_effect=lambda g: calls.append("record") or 0):
            rc = wt.record_flow("g", build=lambda g: calls.append("build") or 0,
                                runner=lambda argv: calls.append(tuple(argv)) or 0)
        self.assertEqual(rc, 0)
        self.assertEqual(calls, ["build", "record", ("walkthrough", "g", "--check"), ("walkthrough", "g", "--check")])
        self.assertTrue((self.root / "docs" / "WALKTHROUGHS.md").is_file())

    def test_record_flow_fails_on_nondeterministic_replay(self):
        results = iter([0, 1])
        with mock.patch.object(wt, "record_prereqs", return_value=[]), mock.patch.object(wt, "record", return_value=0):
            rc = wt.record_flow("g", build=lambda g: 0, runner=lambda argv: next(results))
        self.assertEqual(rc, 1)
        self.assertFalse((self.root / "docs" / "WALKTHROUGHS.md").exists())

    def test_record_prefers_record_script(self):
        seen = []
        with mock.patch("subprocess.call", side_effect=lambda cmd, env, cwd: seen.append((cmd[-1], env.get("TDO_WALKTHROUGH_RECORD"))) or 0):
            wt.record("g")
            (self.root / "projects" / "g" / "record_walkthrough.py").write_text("")
            wt.record("g")
        self.assertTrue(seen[0][0].endswith("test.py"))
        self.assertEqual(seen[0][1], "1")
        self.assertTrue(seen[1][0].endswith("record_walkthrough.py"))
        self.assertIsNone(seen[1][1])

    def test_cli_record_positional(self):
        with mock.patch.object(wt, "record_flow", return_value=0) as rf:
            self.assertEqual(wt.main(["record", "g"]), 0)
        rf.assert_called_once_with("g")
        with mock.patch.object(wt, "check", return_value={"ok": True}) as ck:
            self.assertEqual(wt.main(["g", "--check"]), 0)
        ck.assert_called_once_with("g")
        self.assertEqual(wt.main(["record"]), 2)

    def test_tdo_cli_forwards_record(self):
        from tdo import cli
        with mock.patch.object(wt, "main", return_value=0) as main, mock.patch("sys.argv", ["tdo", "walkthrough", "g", "--record"]):
            with self.assertRaises(SystemExit) as ex:
                cli.main()
        self.assertEqual(ex.exception.code, 0)
        main.assert_called_once_with(["g", "--record"])

    def test_hello_record_script_uses_recorder(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "rec_hello", Path(__file__).resolve().parents[4] / "projects" / "hello" / "record_walkthrough.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)

        class Emu:
            frame_count = 0
            debug_log = []
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def load(self, iso): pass
            def log_cursor(self): return len(self.debug_log)
            def step(self, n): self.frame_count += n
            def press(self, b, f, r, p): self.frame_count += f + r; self.debug_log.append("hello: A pressed")
            def run_until_log(self, needle, max_frames, since=0):
                if needle == "hello: ready":
                    return True
                return any(needle in l for l in self.debug_log[since:])
            def screenshot(self, path):
                Path(path).write_bytes(b"png")

        (self.root / "projects" / "hello").mkdir()
        out = self.root / "walkthrough.inputs"
        rc = m.main(emu_factory=Emu, iso=Path("x.iso"), out=out, shots=self.root / "shots", write_md=False)
        self.assertEqual(rc, 0)
        doc = json.loads(out.read_text())
        self.assertEqual(wt.validate(doc, "hello"), [])
        self.assertTrue(doc["steps"][0]["caption"])
        self.assertEqual(doc["end"]["log"], "hello: A pressed")
        self.assertTrue((self.root / "shots" / "hello.png").is_file())


class WindowedPlayTest(unittest.TestCase):
    def test_session_is_paused_for_the_replay_then_resumed(self):
        """A free-running session advances between control calls and overshoots close steps."""
        calls = []
        client = mock.Mock()
        client.call.side_effect = lambda name, **kw: calls.append(name)
        with mock.patch("tdo.control.SessionClient.spawn", return_value=client) as spawn, \
                mock.patch.object(wt, "load", return_value=doc()), \
                mock.patch.object(wt, "iso_path", return_value=Path("g.iso")), \
                mock.patch.object(wt, "replay", side_effect=lambda d, s: calls.append("replay") or {"ok": True}):
            self.assertEqual(wt.main(["g"]), 0)
        self.assertEqual(spawn.call_args.kwargs.get("mode"), "paused")
        self.assertTrue(spawn.call_args.kwargs.get("window"))
        self.assertEqual([c for c in calls if c != "caption"], ["replay", "run"])


class FakeClock:
    def __init__(self):
        self.t, self.slept = 100.0, []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


class FakeSession:
    """Session client: records every command with the emulator frame and time it arrived at."""

    def __init__(self, clock, fail_on=None):
        self.clock, self.f, self.calls, self.fail_on = clock, 0, [], fail_on

    def call(self, name, **kw):
        self.calls.append((name, self.f, self.clock.t, kw))
        if name == self.fail_on:
            raise RuntimeError("boom")
        if name == "step":
            self.f += kw["frames"]
        return {"status": {"frame": self.f, "log_lines": 1}, "log": {"lines": ["G: done"]},
                "crashes": {"crashes": []}}.get(name, {})

    def named(self, name):
        return [c for c in self.calls if c[0] == name]


class WindowedDriverTest(unittest.TestCase):
    """What a person watching the window needs: frames drawn one by one at real speed, and captions."""

    def play(self, **kw):
        clock = FakeClock()
        client = FakeSession(clock, **kw)
        drv = wt.SessionDriver(client, clock=clock, sleep=clock.sleep)
        with mock.patch("tdo.control.SessionClient.spawn", return_value=client), \
                mock.patch.object(wt, "load", return_value=doc()), \
                mock.patch.object(wt, "iso_path", return_value=Path("g.iso")), \
                mock.patch.object(wt, "SessionDriver", return_value=drv), \
                mock.patch("builtins.print"):
            return client, wt.play_windowed("g")

    def test_frames_advance_one_per_command_at_real_speed(self):
        clock = FakeClock()
        client = FakeSession(clock)
        wt.SessionDriver(client, clock=clock, sleep=clock.sleep).step(120)
        self.assertEqual([c[3] for c in client.named("step")], [{"frames": 1}] * 120)
        self.assertAlmostEqual(clock.t - 100.0, 2.0, delta=0.05)

    def test_each_caption_is_shown_before_its_press_long_enough_to_read(self):
        client, res = self.play()
        self.assertTrue(res["ok"], res)
        shown = {c[3]["text"]: c for c in client.named("caption")}
        holds = [c for c in client.named("hold") if c[3]["buttons"]]
        for text, hold in zip(("Start", "Jump"), holds):
            _, frame, at, args = shown[text]
            self.assertEqual(frame, hold[1])              # same emulator frame: replay timing unchanged
            self.assertGreaterEqual(hold[2] - at, 1.5)    # wall time to read it before the press
            self.assertGreaterEqual(args["seconds"], 3)
        first = client.named("caption")[0]
        self.assertEqual(first[1], 0)                     # something to read during the lead-in

    def test_failure_is_shown_in_the_window_and_the_session_resumed(self):
        with self.assertRaisesRegex(RuntimeError, "boom"):
            self.play(fail_on="hold")
        clock = FakeClock()
        client = FakeSession(clock, fail_on="hold")
        with mock.patch("tdo.control.SessionClient.spawn", return_value=client), \
                mock.patch.object(wt, "load", return_value=doc()), \
                mock.patch.object(wt, "iso_path", return_value=Path("g.iso")), \
                mock.patch("time.sleep"), mock.patch("builtins.print"):
            self.assertRaises(RuntimeError, wt.play_windowed, "g")
        self.assertIn("boom", client.named("caption")[-1][3]["text"])
        self.assertEqual(client.calls[-1][0], "run")

    def test_replay_that_misses_the_end_line_says_so_in_the_window(self):
        clock = FakeClock()
        client = FakeSession(clock)
        d = doc(end={"log": "never", "frame": 100})
        with mock.patch("tdo.control.SessionClient.spawn", return_value=client), \
                mock.patch.object(wt, "load", return_value=d), \
                mock.patch.object(wt, "iso_path", return_value=Path("g.iso")), \
                mock.patch("time.sleep"), mock.patch("builtins.print"):
            self.assertFalse(wt.play_windowed("g")["ok"])
        self.assertIn("never", client.named("caption")[-1][3]["text"])


class CaptionCommandTest(unittest.TestCase):
    def test_caption_goes_to_the_window(self):
        from tdo.control import Controller
        session = mock.Mock()
        res = Controller(session).handle("caption", {"text": "Press A\x00\n", "seconds": 4})
        self.assertTrue(res["shown"])
        session.window.say.assert_called_once_with("Press A", 4.0)

    def test_headless_session_reports_not_shown(self):
        from tdo.control import Controller
        session = mock.Mock(window=None)
        self.assertFalse(Controller(session).handle("caption", {"text": "x"})["shown"])


if __name__ == "__main__":
    unittest.main()
