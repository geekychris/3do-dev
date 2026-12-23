"""Replay test per game: each emulator check runs in its own subprocess, so a crash or hang fails
only that game. CI only (needs Docker/Norcroft, BIOS, core and built ISOs):

    .venv/bin/python tools/tdo/tests/test_walkthroughs.py [game ...]
"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "tdo" / "src"))

from tdo import walkthrough  # noqa: E402

TIMEOUT = 900


def check_one(game: str):
    try:
        r = subprocess.run([sys.executable, "-m", "tdo.cli", "walkthrough", game, "--check"], cwd=str(ROOT),
                           capture_output=True, text=True, timeout=TIMEOUT,
                           env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "tools" / "tdo" / "src")})
        return game, r.returncode == 0, (r.stdout + r.stderr)[-400:]
    except subprocess.TimeoutExpired:
        return game, False, f"timeout after {TIMEOUT}s"


def main(argv):
    games = argv or walkthrough.games_with_walkthroughs()
    strict = bool(os.environ.get("TDO_REQUIRE_BUILT"))
    if not games:
        # Explicit skip (never a vacuous PASS). Strictness is opt-in once hello is committed.
        msg = ("no walkthroughs recorded. A person with Docker, the BIOS and the built core must run "
               "`./setup.sh && ./3do walkthrough record hello` and commit the files it lists")
        if os.environ.get("TDO_REQUIRE_WALKTHROUGHS"):
            print(f"FAIL: {msg} (TDO_REQUIRE_WALKTHROUGHS is set)")
            return 1
        print(f"SKIP: {msg}")
        return 0
    missing = [g for g in games if not (ROOT / "projects" / g / "build" / f"{g}.iso").exists()]
    if missing:
        print(f"{'FAIL' if strict else 'SKIP'} (not built): {', '.join(missing)}")
        if strict:
            return 1
        games = [g for g in games if g not in missing]
    if strict and not games:  # every recorded game was unbuilt
        print("FAIL: ran 0 checks")
        return 1
    bad = 0
    with ThreadPoolExecutor(max_workers=2) as ex:
        for game, ok, out in ex.map(check_one, games):
            print(f"  {'PASS' if ok else 'FAIL'} walkthrough {game}" + ("" if ok else f"  {out}"))
            bad += not ok
    print(f"{'FAIL' if bad else 'PASS'}: walkthroughs ({len(games)} checked)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
