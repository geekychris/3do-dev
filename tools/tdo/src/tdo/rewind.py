"""Reverse-step by deterministic snapshots.

The core is deterministic and retro_serialize works, but not while halted mid-frame
(core.save_state refuses), so snapshots are taken only at frame boundaries while the emulator is
run through :meth:`Rewinder.run`. Reversing = load the nearest earlier snapshot and replay forward
to the target. Instruction-level reverse needs ``emu.insn_count()`` (capability-flagged harness
counter); without it only frame reverse is offered. Any host mutation (input, memory/register
writes, loading a state, reset) changes what a replay would do, so it clears the history.
"""
from __future__ import annotations

import os
import zlib
from dataclasses import dataclass


class RewindError(RuntimeError):
    pass


@dataclass
class Snap:
    frame: int
    insns: int | None
    data: bytes


class Rewinder:
    MAX_INSN_REPLAY = 2_000_000

    def __init__(self, emu, every: int = 5, max_mb: float | None = None, max_snaps: int = 240):
        self.emu = emu
        self.every = max(1, int(every))
        self.max_bytes = int((max_mb if max_mb is not None
                              else float(os.environ.get("TDO_REWIND_MB", "128"))) * (1 << 20))
        self.max_snaps = max_snaps
        self.snaps: list[Snap] = []
        self.enabled = False
        self.frame = 0
        self.has_insn = callable(getattr(emu, "insn_count", None))

    # ----------------------------------------------------------------- recording
    def _insns(self):
        return self.emu.insn_count() if self.has_insn else None

    def snapshot(self):
        if getattr(self.emu, "halted", False):
            raise RewindError("cannot snapshot while halted mid-frame; continue first")
        data = zlib.compress(self.emu.save_state(), 1)
        if self.snaps and self.snaps[-1].frame == self.frame:
            self.snaps.pop()
        self.snaps.append(Snap(self.frame, self._insns(), data))
        while len(self.snaps) > 1 and (len(self.snaps) > self.max_snaps or
                                       sum(len(s.data) for s in self.snaps) > self.max_bytes):
            self.snaps.pop(0)

    def enable(self, frame: int = 0):
        self.enabled = True
        self.snaps.clear()
        self.frame = frame
        self.snapshot()

    def disable(self):
        self.enabled = False
        self.snaps.clear()

    def invalidate(self):
        """The host changed guest state: replaying old snapshots would diverge."""
        if self.enabled and self.snaps:
            self.snaps.clear()

    def run(self, frames: int) -> int:
        """Advance FRAMES frames, snapshotting every ``every`` frames. Returns the current frame."""
        if not self.enabled:
            raise RewindError("rewind is not enabled")
        if not self.snaps:
            self.snapshot()                    # history was cleared by a mutation: start again
        for _ in range(int(frames)):
            self.emu.step(1)
            self.frame += 1
            if self.frame % self.every == 0:
                self.snapshot()
        return self.frame

    # ----------------------------------------------------------------- reversing
    def _restore(self, snap: Snap):
        self.emu.load_state(zlib.decompress(snap.data))
        self.frame = snap.frame

    def reverse_frames(self, n: int = 1) -> int:
        if not self.enabled or not self.snaps:
            raise RewindError("no rewind history (enable it, then run frames with rewind_run)")
        target = self.frame - int(n)
        cands = [s for s in self.snaps if s.frame <= target]
        if not cands:
            raise RewindError(f"history starts at frame {self.snaps[0].frame}, cannot reach {target}")
        snap = cands[-1]
        self.snaps = [s for s in self.snaps if s.frame <= snap.frame]
        self._restore(snap)
        for _ in range(target - snap.frame):
            self.emu.step(1)
            self.frame += 1
            if self.frame % self.every == 0 and self.frame != snap.frame:
                self.snapshot()
        return self.frame

    def reverse_insns(self, n: int = 1) -> dict:
        if not self.has_insn:
            raise RewindError("this core has no instruction counter; use frame reverse "
                              "(rebuild the emulator with ./scripts/build-emulator.sh)")
        if not self.enabled or not self.snaps:
            raise RewindError("no rewind history")
        cur = self.emu.insn_count()
        target = cur - int(n)
        cands = [s for s in self.snaps if s.insns is not None and s.insns <= target]
        if not cands:
            raise RewindError("target is before the oldest snapshot")
        snap = cands[-1]
        if target - snap.insns > self.MAX_INSN_REPLAY:
            raise RewindError("too far for instruction replay; reverse by frames first")
        self.snaps = [s for s in self.snaps if s.frame <= snap.frame]
        self._restore(snap)
        info = self.emu.stepi(target - snap.insns) if target > snap.insns else None
        return {"frame": self.frame, "insns": self.emu.insn_count(), "stop": info}

    def status(self) -> dict:
        return {"enabled": self.enabled, "frame": self.frame, "every": self.every,
                "snapshots": len(self.snaps), "bytes": sum(len(s.data) for s in self.snaps),
                "oldest_frame": self.snaps[0].frame if self.snaps else None,
                "insn": self.has_insn, "max_bytes": self.max_bytes}
