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


if __name__ == "__main__":
    unittest.main()
