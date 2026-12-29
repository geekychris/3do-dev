"""The reporter for the emulator/toolchain suites (tests/gated) must skip, fail or run them as documented."""
import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parents[1]
REPO = TESTS.parents[2]

_spec = importlib.util.spec_from_file_location("gated_suites", TESTS / "gated" / "test_gated_suites.py")
gated = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gated)


def run_one(name):
    """Run one gated test method and return its TestResult."""
    result = unittest.TestResult()
    gated.GatedSuites(name).run(result)
    return result


class GatedSuitesTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("TDO_REQUIRE_BUILT", None)

    def empty_root(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = mock.patch.object(gated, "ROOT", Path(d.name))
        p.start()
        self.addCleanup(p.stop)

    def test_missing_prerequisite_skips(self):
        self.empty_root()
        with mock.patch.object(gated.subprocess, "run") as run:
            result = run_one("test_project_demo")
        self.assertEqual(len(result.skipped), 1)
        self.assertIn("projects/demo/build/*.iso", result.skipped[0][1])
        self.assertIn("opera_libretro", result.skipped[0][1])
        run.assert_not_called()

    def test_require_built_fails(self):
        self.empty_root()
        os.environ["TDO_REQUIRE_BUILT"] = "1"
        with mock.patch.object(gated.subprocess, "run") as run:
            result = run_one("test_project_demo")
        self.assertEqual((len(result.failures), len(result.skipped), len(result.errors)), (1, 0, 0))
        run.assert_not_called()

    def test_every_suite_is_listed(self):
        scripts = [p for p in TESTS.rglob("test_*.py") if p.relative_to(TESTS).parts[0] not in ("unit", "gated")]
        scripts += REPO.glob("projects/*/test.py")
        scripts.remove(TESTS / "test_walkthroughs.py")     # covered per game by ReplayWalkthroughs
        expected = {p.relative_to(REPO).as_posix() for p in scripts}
        self.assertTrue(expected)
        self.assertEqual(set(gated.SUITES.values()), expected)
        for name in gated.SUITES:
            self.assertTrue(callable(getattr(gated.GatedSuites, name)), name)

    def test_present_prerequisites_run_the_script(self):
        def outcome(code, stdout):
            done = subprocess.CompletedProcess([], code, stdout, "")
            with mock.patch.object(gated, "missing", return_value=[]), \
                    mock.patch.object(gated.subprocess, "run", return_value=done) as run:
                result = run_one("test_project_demo")
            run.assert_called_once()
            self.assertEqual(result.errors, [])
            return len(result.failures), len(result.skipped)

        self.assertEqual(outcome(0, "PASS\n"), (0, 0))
        self.assertEqual(outcome(1, "FAIL\n"), (1, 0))
        self.assertEqual(outcome(0, "  SKIP gdb not installed\n"), (0, 0))
        self.assertEqual(outcome(0, "SKIP: no core\n"), (0, 1))
        os.environ["TDO_REQUIRE_BUILT"] = "1"
        self.assertEqual(outcome(0, "SKIP: no core\n"), (1, 0))


class ReplayWalkthroughsTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for name in ("TDO_REQUIRE_BUILT", "TDO_REQUIRE_ROMS", "TDO_BIOS_DIR"):
            os.environ.pop(name, None)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        p = mock.patch.object(gated, "ROOT", self.root)
        p.start()
        self.addCleanup(p.stop)

    def run_replay(self, returncode=0):
        result = unittest.TestResult()
        done = subprocess.CompletedProcess([], returncode, "out", "")
        with mock.patch.object(gated.subprocess, "run", return_value=done) as run:
            gated.ReplayWalkthroughs("test_replay_hello").run(result)
        self.assertEqual(result.errors, [])
        return result, run

    def stubs(self, iso=True):
        bios = self.root / "roms"
        bios.mkdir()
        (bios / "panafz10.bin").write_bytes(b"stub")
        os.environ["TDO_BIOS_DIR"] = str(bios)
        core = mock.patch.object(gated, "_core", return_value=None)
        core.start()
        self.addCleanup(core.stop)
        if iso:
            d = self.root / "projects" / "hello" / "build"
            d.mkdir(parents=True)
            (d / "hello.iso").write_bytes(b"stub")

    def test_missing_bios_skips_by_name(self):
        result, run = self.run_replay()
        self.assertEqual(len(result.skipped), 1)
        self.assertTrue(result.skipped[0][1].startswith("needs panafz10.bin: set TDO_BIOS_DIR to its path"))
        run.assert_not_called()

    def test_require_roms_fails(self):
        os.environ["TDO_REQUIRE_ROMS"] = "1"
        result, run = self.run_replay()
        self.assertEqual((len(result.failures), len(result.skipped)), (1, 0))
        run.assert_not_called()

    def test_runs_the_check_when_present(self):
        self.stubs()
        result, run = self.run_replay()
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(result.skipped, [])
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0][1:], ["-m", "tdo.cli", "walkthrough", "hello", "--check"])
        result, _ = self.run_replay(returncode=1)
        self.assertEqual(len(result.failures), 1)

    def test_missing_iso_is_named(self):
        self.stubs(iso=False)
        result, run = self.run_replay()
        self.assertIn("projects/hello/build/hello.iso", result.skipped[0][1])
        os.environ["TDO_REQUIRE_ROMS"] = "1"
        result, run = self.run_replay()
        self.assertEqual(len(result.failures), 1)
        run.assert_not_called()

    def test_one_replay_test_per_game(self):
        from tdo import walkthrough as wt
        names = {n[len("test_replay_"):] for n in dir(gated.ReplayWalkthroughs) if n.startswith("test_replay_")}
        with mock.patch.object(wt, "root", lambda: REPO):
            self.assertEqual(names, set(wt.games_with_walkthroughs()))
            self.assertLessEqual(set(wt.games_in_docs()), names)


if __name__ == "__main__":
    unittest.main()
