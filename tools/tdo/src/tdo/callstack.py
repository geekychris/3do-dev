"""Best-effort call stack for APCS code (no frame pointers assumed).

Frame 0 is the pc. Then lr, and then every word on the stack from sp that
looks like a return address: it points into code and the instruction before
it is a BL (or the second half of ``MOV lr, pc; MOV pc, rX``). Frames from
the stack scan are guesses (``confidence`` "guess"); lr is "likely".
"""
from __future__ import annotations

import struct
from typing import Callable

from .armdec import decode


def is_return_site(ret: int, read: Callable[[int, int], bytes]) -> bool:
    if ret & 3 or ret < 8:
        return False
    prev = read(ret - 4, 4)
    if len(prev) != 4:
        return False
    w = struct.unpack(">I", prev)[0]
    if decode(w, ret - 4).is_call:
        return True
    before = read(ret - 8, 4)
    if len(before) == 4:
        b = decode(struct.unpack(">I", before)[0], ret - 8)
        a = decode(w, ret - 4)
        return b.lr_setup and a.writes_pc
    return False


def build(regs: dict[str, int], read: Callable[[int, int], bytes],
          in_code: Callable[[int], bool], max_frames: int = 32, scan_bytes: int = 2048,
          stack_top: int | None = None) -> list[dict]:
    pc, lr, sp = regs["pc"], regs["lr"], regs["sp"]
    frames = [{"pc": pc, "sp": sp, "kind": "pc", "confidence": "exact"}]
    seen_ret = set()

    def add(ret, at, kind, conf):
        if len(frames) < max_frames:
            frames.append({"pc": ret, "sp": at, "kind": kind, "confidence": conf})

    if in_code(lr) and is_return_site(lr, read):
        add(lr, sp, "lr", "likely")
    if sp & 3:
        return frames
    n = scan_bytes // 4
    data = read(sp, scan_bytes)
    words = struct.unpack(f">{len(data) // 4}I", data[:len(data) // 4 * 4]) if data else ()
    for i, w in enumerate(words[:n]):
        addr = sp + 4 * i
        if stack_top is not None and addr >= stack_top:
            break
        if in_code(w) and is_return_site(w, read):
            if i == 0 and frames and frames[-1]["kind"] == "lr" and frames[-1]["pc"] == w:
                continue            # lr just pushed: same frame, avoid a duplicate
            add(w, addr, "stack", "guess")
    return frames
