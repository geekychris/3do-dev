"""Debugger logic on top of the emulator's primitive stop/step/breakpoint API.

``emu`` needs: regs(), read_mem(a, n), stepi(n) -> stop info, run_until_stop(max_frames) -> stop info,
bp_add(a), bp_remove(a), wp_add(a, n, kind), wp_remove(a, n, kind), halted. Stop info is the dict
core.Emulator.stop_info() returns ({halted, reason, pc, watch_addr, watch_type}).
"""
from __future__ import annotations

import struct
from typing import Callable

from . import callstack
from .armdec import decode
from .expr import Evaluator, ExprError


class DebugError(RuntimeError):
    pass


class Debugger:
    def __init__(self, emu, symbol: Callable[[str], int | None] | None = None,
                 line_of: Callable[[int], tuple[str, int] | None] | None = None,
                 in_code: Callable[[int], bool] | None = None):
        self.emu = emu
        self.symbol = symbol
        self.line_of = line_of or (lambda pc: None)
        self.in_code = in_code or (lambda a: True)
        self.user_bps: set[int] = set()
        self.conds: dict[int, str] = {}
        self.watches: dict[tuple[int, int, str], dict] = {}      # (addr,len,kind) -> {value}
        self.watch_exprs: list[str] = []
        self.max_steps = 200000

    # ---------------------------------------------------------------- expressions
    def evaluate(self, text: str) -> int:
        return Evaluator(self.emu.regs(), self.emu.read_mem, self.symbol).eval(text)

    # ---------------------------------------------------------------- breakpoints
    def add_breakpoint(self, addr: int, cond: str | None = None):
        if cond:
            self.evaluate_check(cond)
            self.conds[addr] = cond
        else:
            self.conds.pop(addr, None)
        # user_bps is shared with Session.breakpoints, so membership says nothing
        # about the emulator side: bp_add is idempotent, always arm it.
        self.emu.bp_add(addr)
        self.user_bps.add(addr)

    def evaluate_check(self, cond: str):
        """Validate syntax without needing the registers to be sensible."""
        from .expr import tokens
        tokens(cond)

    def remove_breakpoint(self, addr: int):
        if addr in self.user_bps:
            self.emu.bp_remove(addr)
            self.user_bps.discard(addr)
        self.conds.pop(addr, None)

    def add_watch(self, addr: int, length: int = 4, kind: str = "write", value: int | None = None):
        self.emu.wp_add(addr, length, kind)
        self.watches[(addr, length, kind)] = {"value": value}

    def remove_watch(self, addr: int, length: int = 4, kind: str = "write"):
        self.emu.wp_remove(addr, length, kind)
        self.watches.pop((addr, length, kind), None)

    # ---------------------------------------------------------------- resume core
    def wants_stop(self, info: dict) -> bool:
        """False when a conditional breakpoint / value-filtered watch says keep going."""
        if not info.get("halted"):
            return True
        if info["reason"] == "breakpoint" and info["pc"] in self.conds:
            try:
                return bool(self.evaluate(self.conds[info["pc"]]))
            except ExprError:
                return True                     # a broken condition must not hide the stop
        if info["reason"] == "watchpoint":
            for (a, n, k), w in self.watches.items():
                if w["value"] is not None and a <= (info.get("watch_addr") or 0) < a + n:
                    cur = int.from_bytes(self.emu.read_mem(a, n), "big")
                    if cur != w["value"]:
                        return False
        return True

    def _step_off_breakpoint(self):
        self.emu.stepi(1)

    def resume(self, max_frames: int = 600, temp: int | None = None,
               sp_above: int | None = None) -> dict:
        """Run until a user stop, the temp breakpoint (with sp > sp_above) or max_frames.
        Returns the stop info plus ``hit_temp``."""
        added = False
        if temp is not None and temp not in self.user_bps:
            self.emu.bp_add(temp)
            added = True
        start = getattr(self.emu, "frame_count", 0)
        rejected = 0
        # this loop judges every stop itself (the temp breakpoint may sit on a conditional one)
        stop_filter = getattr(self.emu, "stop_filter", None)
        self.emu.stop_filter = None
        try:
            while True:
                frames_left = max_frames - (getattr(self.emu, "frame_count", 0) - start)
                if self.emu.halted:
                    # leaving a breakpoint: execute that instruction before arming the run
                    info0 = self.emu.stepi(1)
                    if info0["reason"] != "step":
                        if self.wants_stop(info0):
                            return dict(info0, hit_temp=False)
                info = self.emu.run_until_stop(max(1, frames_left))
                if not info["halted"]:
                    return dict(info, hit_temp=False)
                if temp is not None and info["pc"] == temp and info["reason"] == "breakpoint":
                    sp = self.emu.regs()["sp"]
                    if sp_above is None or sp > sp_above:
                        return dict(info, hit_temp=True)
                    if info["pc"] in self.user_bps and self.wants_stop(info):
                        return dict(info, hit_temp=False)
                    continue
                if self.wants_stop(info):
                    return dict(info, hit_temp=False)
                rejected += 1
                if max_frames - (getattr(self.emu, "frame_count", 0) - start) <= 0:
                    return dict(info, halted=False, reason="limit", hit_temp=False)
                if rejected > 100000:
                    return dict(info, reason="limit", hit_temp=False)
        finally:
            self.emu.stop_filter = stop_filter
            if added:
                self.emu.bp_remove(temp)

    # ---------------------------------------------------------------- stepping
    def _insn(self, pc=None):
        pc = self.emu.regs()["pc"] if pc is None else pc
        return decode(struct.unpack(">I", self.emu.read_mem(pc, 4))[0], pc)

    def step_into(self) -> dict:
        return self.emu.stepi(1)

    def step_over(self, max_frames: int = 600) -> dict:
        r = self.emu.regs()
        pc = r["pc"]
        ins = self._insn(pc)
        if ins.is_call:
            ret = pc + 4
        elif ins.lr_setup and self._insn(pc + 4).writes_pc:
            ret = pc + 8
        else:
            return self.emu.stepi(1)
        return self.resume(max_frames, temp=ret, sp_above=r["sp"] - 1)

    def return_address(self) -> int:
        regs = self.emu.regs()
        frames = callstack.build(regs, self.emu.read_mem, self.in_code)
        if len(frames) < 2:
            raise DebugError("no caller found (call stack is empty)")
        return frames[1]["pc"]

    def step_out(self, max_frames: int = 600) -> dict:
        regs = self.emu.regs()
        ret = self.return_address()
        # at function entry sp is unchanged by the return, mid-function it grows: >= current sp
        return self.resume(max_frames, temp=ret, sp_above=regs["sp"] - 1)

    def run_to(self, addr: int, max_frames: int = 600) -> dict:
        return self.resume(max_frames, temp=addr)

    def step_line(self, mode: str = "over", max_frames: int = 600) -> dict:
        start = self.line_of(self.emu.regs()["pc"])
        if start is None:
            raise DebugError("no line info at pc; use step/step_over")
        info = None
        for _ in range(self.max_steps):
            info = self.step_over(max_frames) if mode == "over" else self.step_into()
            if not info["halted"] or info["reason"] not in ("step", "breakpoint") or \
                    (info["reason"] == "breakpoint" and info["pc"] in self.user_bps):
                return info
            here = self.line_of(info["pc"])
            if here is not None and here != start:
                return info
            if here is None and mode == "into":     # fell into code without lines: leave it
                try:
                    info = self.step_out(max_frames)
                except DebugError:
                    return info
        return info

    # ---------------------------------------------------------------- state
    def state(self, stack_words: int = 16) -> dict:
        regs = self.emu.regs()
        fr = callstack.build(regs, self.emu.read_mem, self.in_code)
        stack = self.emu.read_mem(regs["sp"], 4 * stack_words)
        words = struct.unpack(f">{len(stack) // 4}I", stack[:len(stack) // 4 * 4])
        watches = []
        for t in self.watch_exprs:
            try:
                watches.append({"expr": t, "value": self.evaluate(t)})
            except ExprError as e:
                watches.append({"expr": t, "error": str(e)})
        return {"regs": regs, "line": self.line_of(regs["pc"]), "frames": [
                    dict(f, line=self.line_of(f["pc"])) for f in fr],
                "stack": [{"addr": regs["sp"] + 4 * i, "value": w} for i, w in enumerate(words)],
                "watch_exprs": watches, "breakpoints": sorted(self.user_bps),
                "conditions": {hex(a): c for a, c in self.conds.items()},
                "watchpoints": [{"addr": a, "len": n, "kind": k, "value": w["value"]}
                                for (a, n, k), w in sorted(self.watches.items())]}
