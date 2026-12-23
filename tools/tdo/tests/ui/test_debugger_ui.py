"""Playwright UI test for /debug and /disasm against dbtest. Skipped without Playwright, the core or the build.

    pip install playwright && playwright install chromium   (the optional `ui` extra)
    TDO_UI_SHOTS=build/ui-shots .venv/bin/python tools/tdo/tests/ui/test_debugger_ui.py
"""
import os
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools" / "tdo" / "src"))
ISO = ROOT / "projects" / "dbtest" / "build" / "dbtest.iso"
failures = []


def check(name, ok):
    print(f"  {'PASS' if ok else 'FAIL'} {name}")
    if not ok:
        failures.append(name)


def main():
    try:
        from playwright.sync_api import sync_playwright
        import uvicorn
        from tdo import devbench
    except Exception as e:
        print(f"SKIP: {e}")
        return 0
    if not ISO.exists():
        print("SKIP: build dbtest first")
        return 0
    shots = Path(os.environ.get("TDO_UI_SHOTS", ROOT / "build" / "ui-shots"))
    shots.mkdir(parents=True, exist_ok=True)
    port = 3391
    server = uvicorn.Server(uvicorn.Config(devbench.make_app(), port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    time.sleep(1.5)
    base = f"http://127.0.0.1:{port}"
    import json
    import urllib.request

    def post(path, body):
        req = urllib.request.Request(base + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
        out = json.load(urllib.request.urlopen(req, timeout=120))
        return out.get("result", out)
    post("/api/sessions", {"target": str(ISO)})
    post("/api/cmd/run_until", {"text": "dbtest: ready", "max_frames": 1500})
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1400, "height": 900})
        pg.goto(base + "/debug")
        post("/api/cmd/break", {"addr": "fact"})
        post("/api/cmd/continue", {"max_frames": 120})
        pg.reload()
        pg.wait_for_selector("#status.halted", timeout=15000)
        check("halted status shown", "halted" in pg.inner_text("#status"))
        check("source line highlighted", pg.locator(".ln.cur").count() == 1)
        pg.wait_for_function("document.querySelector('#asm').textContent.includes('=>')", timeout=15000)
        at_pc = [x for x in pg.inner_text("#asm").splitlines() if x.startswith("=>")]
        check("disassembly at pc shows an instruction", bool(at_pc) and "DCD" not in at_pc[0])
        check("call stack rendered", pg.locator("#frames .row").count() >= 2)
        pg.screenshot(path=str(shots / "debug_halted.png"))
        pg.click("#bOver")
        pg.wait_for_timeout(1500)
        pg.fill("#wExpr", "dbt_counter + 1")
        pg.click("#wAdd")
        pg.wait_for_timeout(500)
        check("watch expression shown", "dbt_counter + 1" in pg.inner_text("#watch"))
        pg.fill("#bAddr", "fact")
        pg.fill("#bCond", "r0 == 3")
        pg.click("#bAdd")
        pg.wait_for_timeout(500)
        check("conditional breakpoint listed", "r0 == 3" in pg.inner_text("#bps"))
        pg.click("#hwGo")
        pg.wait_for_timeout(500)
        check("hardware inspector shows register values", "0x02020000" in pg.inner_text("#hw"))
        # Run honours the condition
        pg.click("#bRun")
        pg.wait_for_selector("#status.halted", timeout=20000)
        pg.wait_for_timeout(2000)
        r0 = post("/api/cmd/regs", {})["r0"]
        check("Run stops only when the condition holds", int(r0, 16) == 3)
        # watchpoint: add, then remove it with its x
        pg.fill("#wpAddr", "dbt_counter")
        pg.fill("#wpVal", "1")
        pg.click("#wpAdd")
        pg.wait_for_selector("[data-wp]")
        pg.click("[data-wp]")
        pg.wait_for_timeout(500)
        check("watchpoint removed", pg.locator("[data-wp]").count() == 0)
        # gutter markers follow the breakpoint list, and a line can be reached and broken on by keyboard
        post("/api/cmd/delete", {})
        pg.reload()
        pg.wait_for_selector(".ln.cur")
        check("no marker without a breakpoint", pg.locator(".ln.bp").count() == 0)
        pg.locator(".ln.cur").press("b")
        pg.wait_for_selector(".ln.bp", timeout=15000)
        check("keyboard sets a breakpoint and marks its line", pg.locator(".ln.cur.bp").count() == 1)
        pg.click("#bps [data-b]")
        pg.wait_for_timeout(1000)
        check("marker goes with the breakpoint", pg.locator(".ln.bp").count() == 0)
        # record, run, go back a frame and an instruction
        post("/api/cmd/delete", {})
        post("/api/cmd/pause", {})
        post("/api/cmd/continue", {"max_frames": 1})
        pg.click("#bRewEn")
        pg.wait_for_timeout(500)
        post("/api/cmd/step", {"frames": 20})
        frame = post("/api/cmd/status", {})["frame"]
        pg.click("#bBack")
        pg.wait_for_selector("#status.halted", timeout=20000)
        pg.wait_for_timeout(1000)
        check("back one frame", post("/api/cmd/status", {})["frame"] == frame - 1
              and "Error" not in pg.inner_text("#msg"))
        pg.click("#bStep")
        pg.wait_for_timeout(500)
        regs = post("/api/cmd/regs", {})
        pg.click("#bStep")
        pg.wait_for_timeout(500)
        pg.click("#bBackI")
        pg.wait_for_timeout(1500)
        check("back one instruction", post("/api/cmd/regs", {}) == regs)
        pg.screenshot(path=str(shots / "debug_panels.png"))
        pg.goto(base + "/disasm?project=dbtest")
        pg.wait_for_selector(".row", timeout=15000)
        check("disasm lists lines", pg.locator(".row").count() > 10)
        pg.screenshot(path=str(shots / "disasm.png"))
        b.close()
    post("/api/cmd/quit", {})  # the session is its own process; it outlives this one otherwise
    print(f"{'FAIL' if failures else 'PASS'}: debugger ui")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
