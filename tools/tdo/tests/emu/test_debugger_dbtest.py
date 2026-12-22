"""Emulator-driven debugger test against projects/dbtest (CI only: needs Docker/Norcroft, BIOS, core).

Run directly:  .venv/bin/python tools/tdo/tests/emu/test_debugger_dbtest.py
Skips (exit 0, prints SKIP) when dbtest is not built or the core is missing.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools" / "tdo" / "src"))

from tdo.control import SessionClient  # noqa: E402

ISO = ROOT / "projects" / "dbtest" / "build" / "dbtest.iso"
failures = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'} {name}" + (f"  ({detail})" if detail and not ok else ""))
    if not ok:
        failures.append(name)


def main():
    if not ISO.exists():
        print("SKIP: build dbtest first (./3do build dbtest)")
        return 0
    c = SessionClient.spawn(str(ISO))
    try:
        check("boots", c.call("run_until", text="dbtest: ready", max_frames=1500)["found"])
        c.call("break", addr="fact")
        info = c.call("continue", max_frames=120)
        check("breakpoint at fact", info.get("halted") and "fact" in (info.get("where") or ""), str(info))
        st = c.call("debug_state")
        check("source line for pc", st["source"] and st["stop"].get("line"), str(st.get("stop")) + " source=" + str(st.get("source"))
              + " err=" + str(st.get("source_error")) + " info=" + str(c.call("debug_info")))
        check("call stack has main", any("main" in (f.get("symbol") or "") for f in st["frames"]),
              str([f.get("symbol") for f in st["frames"]]))
        c.call("delete")
        # step out of fact() lands back in a caller, not inside fact
        out = c.call("step_out")
        check("step out leaves fact", "fact" not in (out.get("where") or ""), str(out))
        # conditional breakpoint on the counter
        c.call("break_if", addr="fact", cond="r0 == 3")
        hit = c.call("continue", max_frames=600)
        regs = c.call("regs")
        check("conditional bp stops with r0==3", hit.get("halted") and int(regs["r0"], 16) == 3, str(hit))
        c.call("delete")
        # write watch on the counter
        c.call("watch_ex", addr="dbt_counter", mode="write")
        w = c.call("continue", max_frames=120)
        check("write watch hits", w.get("reason") == "watchpoint", str(w))
        c.call("unwatch")
        hw = c.call("hw_inspect", chip="clio")
        check("hw_inspect returns registers", "revision" in hw["regs"])
        c.call("continue", max_frames=1)
    finally:
        c.close() if hasattr(c, "close") else None
    print(f"{'FAIL' if failures else 'PASS'}: debugger/dbtest")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
