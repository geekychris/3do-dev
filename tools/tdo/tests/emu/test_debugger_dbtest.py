"""Emulator-driven debugger test against projects/dbtest (CI only: needs Docker/Norcroft, BIOS, core).

Run directly:  .venv/bin/python tools/tdo/tests/emu/test_debugger_dbtest.py
Skips (exit 0, prints SKIP) when dbtest is not built or the core is missing.
"""
import os
import sys
import time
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


def wait_halted(c, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        if c.call("status")["halted"]:
            return True
        time.sleep(0.05)
    return False


def ram(c):
    return "".join(c.call("read_mem", addr=a, length=65536)["hex"] for a in range(0, 0x200000, 65536))


def main():
    if not ISO.exists():
        if os.environ.get("TDO_REQUIRE_BUILT"):
            print("FAIL: dbtest is not built (TDO_REQUIRE_BUILT is set)")
            return 1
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
        c.call("delete")

        # the live listing decodes what the CPU is about to run
        c.call("break", addr="fact")
        c.call("continue", max_frames=120)
        lines = c.call("disasm_range", addr="pc", count=4)["lines"]
        check("live listing shows code at pc", all(x["kind"] == "code" for x in lines), str(lines))
        c.call("delete")

        # assembly has source lines too: stop in the leaf routine and step one line
        c.call("break", addr="dbt_mix")
        c.call("continue", max_frames=120)
        st = c.call("debug_state")
        line = st.get("line") or ["", 0]
        check("source line in assembly", st["source"] and line[0].endswith("asm.s"),
              f"{st.get('line')} err={st.get('source_error')}")
        c.call("delete")
        if line[0].endswith("asm.s"):
            view = c.call("source_view")
            check("assembly source view", any("MOV     r0" in x["text"] for x in view["lines"]), str(view["path"]))
            c.call("step_line", mode="over")
            after = c.call("debug_state")["line"]
            check("step one assembly line", after == [line[0], line[1] + 1], f"{line} -> {after}")

        # conditions also hold when the CPU free-runs (the page's Run button)
        c.call("break_if", addr="fact", cond="r0 == 3")
        c.call("continue", max_frames=0)
        c.call("run", speed=0)
        for _ in range(3):
            stopped = wait_halted(c)
            check("free-run stops only when the condition holds", stopped and int(c.call("regs")["r0"], 16) == 3,
                  str(c.call("regs")))
            c.call("continue", max_frames=0)
        c.call("pause")
        c.call("delete")
        c.call("continue", max_frames=1)

        # reverse: frames recorded by ordinary stepping, memory identical after going back
        c.call("rewind_enable")
        c.call("step", frames=12)
        before = ram(c)
        c.call("step", frames=17)
        back = c.call("rewind", unit="frame", count=17)
        check("reverse frames restores DRAM", back["halted"] and ram(c) == before, str(back))
        c.call("continue", max_frames=1)
        c.call("break", addr="fact")
        c.call("continue", max_frames=120)
        regs = c.call("regs")
        c.call("stepi", count=25)
        c.call("rewind", unit="insn", count=25)
        check("reverse 25 instructions", c.call("regs") == regs, f"{c.call('regs')} != {regs}")
        c.call("delete")
        c.call("rewind_enable", enable=False)

        hw = c.call("hw_inspect", chip="clio")
        check("hw_inspect reads real registers", hw["available"] and hw["regs"]["revision"] == "0x02020000", str(hw))
        check("madam revision is not zero", int(c.call("hw_inspect", chip="madam")["regs"]["revision"], 16) != 0)
        vdl = c.call("hw_inspect", chip="vdl")
        check("vdl chain decoded", bool(vdl["entries"]) and int(vdl["bitmap"], 16) != 0, str(vdl))
        c.call("watch_ex", addr="dbt_counter", value=1)
        c.call("unwatch", addr="dbt_counter")
        check("unwatch removes the watchpoint", c.call("debug_state")["watchpoints"] == [])
        c.call("continue", max_frames=1)
    finally:
        c.close(stop=True)
    print(f"{'FAIL' if failures else 'PASS'}: debugger/dbtest")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
