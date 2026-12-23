"""Reverse-step by deterministic snapshots.

The core is deterministic and retro_serialize works, but not while halted mid-frame
(core.save_state refuses), so snapshots are taken only after completed frames. While enabled the
recorder is the emulator's ``frame_hook``, so every way of advancing (step, continue, free-run,
single-step) is recorded, together with the joypad buttons of each frame. Reversing = load the
nearest earlier snapshot and replay forward with those buttons. Instruction reverse uses the
harness instruction counter; without it only frame reverse is offered. A host change the replay
cannot repeat (memory/register write, state load, reset) clears the history via ``mutate_hook``.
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
    def __init__(self, emu, every: int = 5, max_mb: float | None = None, max_snaps: int = 240):
        self.emu = emu
        self.every = max(1, int(every))
        self.max_bytes = int((max_mb if max_mb is not None
                              else float(os.environ.get("TDO_REWIND_MB", "128"))) * (1 << 20))
        self.max_snaps = max_snaps
        self.snaps: list[Snap] = []
        self.inputs: dict[int, tuple] = {}       # frame -> buttons per port while it ran
        self.enabled = False
        self.has_insn = bool(getattr(emu, "has_insn_count", False))
        self._replaying = False

    @property
    def frame(self) -> int:
        return self.emu.frame_count

    # ----------------------------------------------------------------- recording
    def _buttons(self) -> tuple:
        return tuple(p.buttons for p in getattr(self.emu, "ports", ()))

    def _apply(self, frame: int):
        for port, mask in zip(getattr(self.emu, "ports", ()), self.inputs.get(frame, ())):
            port.buttons = mask

    def snapshot(self):
        if getattr(self.emu, "halted", False):
            raise RewindError("cannot snapshot while halted mid-frame; continue first")
        data = zlib.compress(self.emu.save_state(), 1)
        if self.snaps and self.snaps[-1].frame == self.frame:
            self.snaps.pop()
        self.snaps.append(Snap(self.frame, self.emu.insn_count() if self.has_insn else None, data))
        while len(self.snaps) > 1 and (len(self.snaps) > self.max_snaps or
                                       sum(len(s.data) for s in self.snaps) > self.max_bytes):
            self.snaps.pop(0)
        oldest = self.snaps[0].frame
        self.inputs = {f: b for f, b in self.inputs.items() if f >= oldest}

    def _on_frame(self):
        self.inputs[self.frame] = self._buttons()
        if not getattr(self.emu, "halted", False) and (not self.snaps or self.frame % self.every == 0):
            self.snapshot()

    def enable(self):
        """Start recording. Halted mid-frame, the first snapshot is taken when the frame completes."""
        self.enabled = True
        self.snaps.clear()
        self.inputs.clear()
        self.emu.frame_hook = self._on_frame
        self.emu.mutate_hook = self.invalidate
        if self.has_insn:
            self.emu.insn_count_enable(True)
        if not getattr(self.emu, "halted", False):
            self.snapshot()

    def disable(self):
        if self.enabled:
            self.emu.frame_hook = self.emu.mutate_hook = None
            if self.has_insn:
                self.emu.insn_count_enable(False)
        self.enabled = False
        self.snaps.clear()
        self.inputs.clear()

    def invalidate(self):
        """The host changed guest state: replaying old snapshots would diverge."""
        if not self._replaying:
            self.snaps.clear()
            self.inputs.clear()

    # ----------------------------------------------------------------- reversing
    def _need_history(self):
        if not self.enabled or not self.snaps:
            raise RewindError("no rewind history: enable it (Record), then run at least one frame")

    def _restore(self, snap: Snap):
        self.snaps = [s for s in self.snaps if s.frame <= snap.frame]
        self._replaying = True
        try:
            self.emu.load_state(zlib.decompress(snap.data))
        finally:
            self._replaying = False
        self.emu.frame_count = snap.frame
        if self.has_insn:
            self.emu.set_insn_count(snap.insns)

    def _replay_frame(self):
        self._apply(self.frame + 1)
        self.emu.step(1)

    def reverse_frames(self, n: int = 1) -> int:
        self._need_history()
        if int(n) < 1:
            raise RewindError("count must be at least 1")
        target = self.frame - int(n)
        cands = [s for s in self.snaps if s.frame <= target]
        if not cands:
            raise RewindError(f"history starts at frame {self.snaps[0].frame}, cannot reach {target}")
        self._restore(cands[-1])
        while self.frame < target:
            before = self.frame
            self._replay_frame()
            if self.frame == before:
                raise RewindError(f"replay stopped at frame {before}")
        self.inputs = {f: b for f, b in self.inputs.items() if f <= target}
        return self.frame

    def reverse_insns(self, n: int = 1) -> int:
        """Halt N executed instructions before the current position. Returns the frame."""
        if not self.has_insn:
            raise RewindError("this core has no instruction counter; use frame reverse "
                              "(rebuild the emulator with ./scripts/build-emulator.sh)")
        self._need_history()
        if int(n) < 1:
            raise RewindError("count must be at least 1")
        end = self.frame
        target = self.emu.insn_count() - int(n)
        cands = [s for s in self.snaps if s.insns <= target]
        if not cands:
            raise RewindError("target is before the oldest snapshot")
        self._restore(cands[-1])
        self.emu.stop_at_insn(target)
        while not self.emu.halted and self.frame <= end:
            self._replay_frame()
        if not self.emu.halted:
            raise RewindError("replay did not reach the target instruction")
        return self.frame

    def status(self) -> dict:
        return {"enabled": self.enabled, "frame": self.frame, "every": self.every,
                "snapshots": len(self.snaps), "bytes": sum(len(s.data) for s in self.snaps),
                "oldest_frame": self.snaps[0].frame if self.snaps else None,
                "insn": self.has_insn, "max_bytes": self.max_bytes}
