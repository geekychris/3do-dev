"""Hardware inspectors: MADAM, CLIO, timers, IRQ words, VDL/display pointers.

Register values come from ``peek(addr) -> int`` (the harness' side-effect-free ``tdo_hw_peek`` when
the core has it, else ``read_mem``, which may not reach the chip registers: ``source`` says which).
Register names/offsets follow the Opera core (madam.c / clio.c) and are decoded as raw words with
set-bit lists; only the fields listed in the tables are named. Missing hardware reads come back as
``None`` rather than being invented.
"""
from __future__ import annotations

MADAM = 0x03300000
CLIO = 0x03400000

MADAM_REGS = {0x000: "revision", 0x004: "msysbits", 0x008: "mctl", 0x00C: "sltime",
              0x010: "abortbits", 0x014: "privbits", 0x018: "statbits", 0x020: "diag"}
CLIO_REGS = {0x000: "revision", 0x004: "csysbits", 0x008: "vint0", 0x00C: "vint1",
             0x028: "cstatbits", 0x02C: "wdog", 0x030: "hcnt", 0x034: "vcnt", 0x038: "seed",
             0x03C: "random", 0x040: "irq0_pending", 0x044: "irq0_mask",
             0x060: "irq1_pending", 0x064: "irq1_mask", 0x084: "hdelay"}
TIMER_BASE, TIMER_COUNT = 0x100, 16        # pairs of (count, reload) words, 8 bytes apart


def bits(v: int) -> list[int]:
    return [i for i in range(32) if v & (1 << i)]


def _read(peek, base, off):
    try:
        return peek(base + off) & 0xFFFFFFFF
    except Exception:
        return None


def _block(peek, base, regs):
    out = {}
    for off, name in regs.items():
        v = _read(peek, base, off)
        out[name] = None if v is None else {"value": f"0x{v:08X}", "bits": bits(v)} \
            if name.endswith(("pending", "mask", "bits", "mctl")) else f"0x{v:08X}"
    return out


def inspect(chip: str, peek) -> dict:
    chip = chip.lower()
    if chip == "madam":
        return {"chip": "madam", "base": f"0x{MADAM:08X}", "regs": _block(peek, MADAM, MADAM_REGS)}
    if chip == "clio":
        return {"chip": "clio", "base": f"0x{CLIO:08X}", "regs": _block(peek, CLIO, CLIO_REGS)}
    if chip == "timers":
        t = []
        for i in range(TIMER_COUNT):
            c = _read(peek, CLIO, TIMER_BASE + 8 * i)
            r = _read(peek, CLIO, TIMER_BASE + 8 * i + 4)
            t.append({"n": i, "count": c, "reload": r})
        return {"chip": "timers", "timers": t}
    if chip == "irq":
        out = {}
        for nm in ("irq0_pending", "irq0_mask", "irq1_pending", "irq1_mask"):
            off = next(o for o, n in CLIO_REGS.items() if n == nm)
            v = _read(peek, CLIO, off)
            out[nm] = None if v is None else {"value": f"0x{v:08X}", "bits": bits(v)}
        return {"chip": "irq", **out}
    raise ValueError("chip must be madam, clio, timers or irq")


def decode_vdl(read_u32, addr: int, max_entries: int = 64) -> list[dict]:
    """Walk a VDL control-word chain in DRAM (control word, current fb, previous fb, next vdl)."""
    out = []
    seen = set()
    while addr and addr not in seen and len(out) < max_entries:
        seen.add(addr)
        ctl, cur, prev, nxt = (read_u32(addr + 4 * i) for i in range(4))
        out.append({"addr": addr, "control": ctl, "frame": cur, "prev": prev, "next": nxt,
                    "lines": ctl & 0x1FF})
        addr = nxt
    return out
