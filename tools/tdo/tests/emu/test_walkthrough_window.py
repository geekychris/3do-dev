"""What **Watch walkthrough** shows, on the real core with a real (dummy-video) window.

Run directly:  .venv/bin/python tools/tdo/tests/emu/test_walkthrough_window.py
Skips (exit 0, prints SKIP) when hello is not built or the core is missing.
"""
import os
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools" / "tdo" / "src"))
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

from tdo import walkthrough as wt  # noqa: E402
from tdo.control import SessionClient  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'} {name}" + (f"  ({detail})" if detail and not ok else ""))
    if not ok:
        failures.append(name)


def main():
    doc = wt.load("hello")
    try:
        iso = wt.iso_path("hello", doc)
    except wt.WalkthroughError as ex:
        if os.environ.get("TDO_REQUIRE_BUILT"):
            print(f"FAIL: {ex} (TDO_REQUIRE_BUILT is set)")
            return 1
        print(f"SKIP: {ex}")
        return 0
    from tdo.session import Session
    session = Session(str(iso), window=True, mode="paused", gdb_port=None, audio=False)
    window = session.window
    drawn, captions, render = [], [], window.render

    def recording_render():
        before = window.last_render
        render()
        if window.last_render != before:          # not throttled: this reached the screen
            drawn.append(session.emu.frame_count)
            captions.append(window.caption)

    window.render = recording_render
    result = {}

    def play():
        client = SessionClient(session.control_port)
        try:
            drv = wt.SessionDriver(client)
            drv.caption("Replaying", 30)
            result.update(wt.replay(drv, doc))
        except Exception as ex:  # noqa: BLE001 - reported below
            result["error"] = str(ex)
        finally:
            client.call("quit")

    player = threading.Thread(target=play, daemon=True)
    player.start()
    session.run()                                  # SDL needs the main thread
    player.join(10)
    end = doc["end"]["frame"]
    check("replay passes", result.get("ok"), str(result))
    check("replay ends on the recorded frame", result.get("frame") == end, str(result))
    shown = len(set(drawn))
    check("the window draws the frames in between", shown >= end * 0.8, f"{shown} of {end}")
    check("every caption reaches the window", all(s["caption"] in captions for s in doc["steps"]), str(set(captions)))
    print("FAIL" if failures else "PASS")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
