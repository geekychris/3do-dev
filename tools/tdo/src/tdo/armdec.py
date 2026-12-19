"""ARMv3 (ARM60) decoder and exact encoder, 32-bit ARM state, big-endian words.

stdlib only (the Jenkins pr-check has no capstone). ``decode(word, addr)``
gives an :class:`Insn`; ``encode(text, addr, resolve)`` is its inverse for the
dialect ``Insn.text()`` prints (Norcroft armasm / ARM SDT syntax: ``ADDEQS``,
``LDREQB``, ``LDMFD sp!, {r4-r6, pc}``).

The disassembler export relies on this pair: it only writes an instruction as
text when ``encode(text) == word`` and falls back to ``DCD`` otherwise, so the
exported source always re-assembles byte-identically.

Coprocessor instructions, halfword transfers and anything else this CPU does
not define decode as ``kind == "undef"`` (rendered as ``DCD``).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

CONDS = ["EQ", "NE", "CS", "CC", "MI", "PL", "VS", "VC",
         "HI", "LS", "GE", "LT", "GT", "LE", "", "NV"]
_COND_PARSE = {c: i for i, c in enumerate(CONDS) if c}
_COND_PARSE.update({"HS": 2, "LO": 3})
DP_OPS = ["AND", "EOR", "SUB", "RSB", "ADD", "ADC", "SBC", "RSC",
          "TST", "TEQ", "CMP", "CMN", "ORR", "MOV", "BIC", "MVN"]
SHIFTS = ["LSL", "LSR", "ASR", "ROR"]
REG_NAMES = ["r0", "r1", "r2", "r3", "r4", "r5", "r6", "r7", "r8", "r9",
             "r10", "r11", "r12", "sp", "lr", "pc"]
_REG_PARSE = {n: i for i, n in enumerate(REG_NAMES)}
_REG_PARSE.update({"a1": 0, "a2": 1, "a3": 2, "a4": 3, "v1": 4, "v2": 5, "v3": 6,
                   "v4": 7, "v5": 8, "v6": 9, "sl": 10, "fp": 11, "ip": 12, "r13": 13,
                   "r14": 14, "r15": 15})
# block transfer mode names: (P, U) -> IA/IB/DA/DB ; stack aliases depend on L
_BLK = {(0, 1): "IA", (1, 1): "IB", (0, 0): "DA", (1, 0): "DB"}
_BLK_REV = {v: k for k, v in _BLK.items()}
_STACK_LOAD = {"FD": "IA", "ED": "IB", "FA": "DA", "EA": "DB"}
_STACK_STORE = {"FD": "DB", "ED": "DA", "FA": "IB", "EA": "IA"}
_STACK_NAME_LOAD = {v: k for k, v in _STACK_LOAD.items()}
_STACK_NAME_STORE = {v: k for k, v in _STACK_STORE.items()}

M32 = 0xFFFFFFFF


class EncodeError(ValueError):
    pass


def _ror(v: int, n: int) -> int:
    n &= 31
    v &= M32
    return ((v >> n) | (v << (32 - n))) & M32 if n else v


def _sext(v: int, bits: int) -> int:
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


def _imm(v: int) -> str:
    v &= M32
    return f"#{v}" if v < 10 else f"#0x{v:X}"


def _hex(v: int) -> str:
    return f"0x{v & M32:X}" if v >= 10 else str(v)


@dataclass(frozen=True)
class Insn:
    addr: int
    word: int
    kind: str                   # dp mul mem block b swi psr swp undef
    mnem: str = "DCD"           # full mnemonic incl. condition and suffixes
    ops: str = ""               # operands, numeric branch/literal targets
    ops_label: str | None = None  # same with "{}" where a label may replace the target
    cond: str = ""
    target: int | None = None   # branch target / literal-pool address / adr address
    target_kind: str | None = None   # branch call literal adr
    ref_size: int = 4           # size of the literal read
    is_call: bool = False
    is_return: bool = False
    writes_pc: bool = False
    lr_setup: bool = False      # MOV lr, pc (call idiom prefix)
    conditional: bool = False

    @property
    def falls_through(self) -> bool:
        if self.kind == "undef":
            return False
        if self.conditional:
            return True
        if self.kind == "b" and self.target_kind == "branch":
            return False
        return not self.writes_pc

    def text(self, labeler: Callable[[int], str | None] | None = None) -> str:
        ops = self.ops
        if labeler is not None and self.target is not None and self.ops_label is not None:
            name = labeler(self.target)
            if name:
                ops = self.ops_label.format(name)
        return f"{self.mnem} {ops}".rstrip()


def _undef(addr, word):
    return Insn(addr, word, "undef")


def _reglist(word: int) -> str:
    regs = [i for i in range(16) if word & (1 << i)]
    parts = []
    i = 0
    while i < len(regs):
        j = i
        while j + 1 < len(regs) and regs[j + 1] == regs[j] + 1:
            j += 1
        if j - i >= 2:
            parts.append(f"{REG_NAMES[regs[i]]}-{REG_NAMES[regs[j]]}")
        else:
            parts.extend(REG_NAMES[r] for r in regs[i:j + 1])
        i = j + 1
    return "{" + ", ".join(parts) + "}"


def _shifted(word: int) -> str:
    rm = REG_NAMES[word & 15]
    typ = (word >> 5) & 3
    if word & 0x10:
        return f"{rm}, {SHIFTS[typ]} {REG_NAMES[(word >> 8) & 15]}"
    amt = (word >> 7) & 31
    if amt == 0:
        if typ == 0:
            return rm
        if typ == 3:
            return f"{rm}, RRX"
        return f"{rm}, {SHIFTS[typ]} #32"
    return f"{rm}, {SHIFTS[typ]} #{amt}"


def decode(word: int, addr: int = 0) -> Insn:
    word &= M32
    cc = word >> 28
    cond = CONDS[cc]
    cond_t = cond
    conditional = cc not in (14,)
    top = (word >> 25) & 7

    def mk(**kw):
        return Insn(addr, word, cond=cond, conditional=conditional, **kw)

    if cc == 15:
        return _undef(addr, word)

    if top == 0:
        if (word & 0x0FC000F0) == 0x00000090:             # MUL / MLA
            a, s = (word >> 21) & 1, (word >> 20) & 1
            rd, rn, rs, rm = (word >> 16) & 15, (word >> 12) & 15, (word >> 8) & 15, word & 15
            name = ("MLA" if a else "MUL") + cond_t + ("S" if s else "")
            ops = f"{REG_NAMES[rd]}, {REG_NAMES[rm]}, {REG_NAMES[rs]}"
            if a:
                ops += f", {REG_NAMES[rn]}"
            return mk(kind="mul", mnem=name, ops=ops, writes_pc=rd == 15)
        if (word & 0x0FB00FF0) == 0x01000090:             # SWP
            b = (word >> 22) & 1
            return mk(kind="swp", mnem="SWP" + cond_t + ("B" if b else ""),
                      ops=f"{REG_NAMES[(word >> 12) & 15]}, {REG_NAMES[word & 15]}, "
                          f"[{REG_NAMES[(word >> 16) & 15]}]")
        if (word & 0x0FBF0FFF) == 0x010F0000:             # MRS
            return mk(kind="psr", mnem="MRS" + cond_t,
                      ops=f"{REG_NAMES[(word >> 12) & 15]}, {'SPSR' if word & (1 << 22) else 'CPSR'}")
        if (word & 0x0FB0FFF0) == 0x0120F000:             # MSR reg
            fm = _fieldmask((word >> 16) & 15)
            if not fm:
                return _undef(addr, word)
            return mk(kind="psr", mnem="MSR" + cond_t,
                      ops=f"{'SPSR' if word & (1 << 22) else 'CPSR'}_{fm}, {REG_NAMES[word & 15]}")
        if (word & 0x90) == 0x90:                          # halfword / undefined
            return _undef(addr, word)
    if top in (0, 1):
        opc = (word >> 21) & 15
        s = (word >> 20) & 1
        rn, rd = (word >> 16) & 15, (word >> 12) & 15
        if top == 1 and 8 <= opc <= 11 and not s:         # MSR immediate
            if (word & 0x0FB0F000) == 0x0320F000:
                fm = _fieldmask((word >> 16) & 15)
                if not fm:
                    return _undef(addr, word)
                v = _ror(word & 255, ((word >> 8) & 15) * 2)
                return mk(kind="psr", mnem="MSR" + cond_t,
                          ops=f"{'SPSR' if word & (1 << 22) else 'CPSR'}_{fm}, {_imm(v)}")
            return _undef(addr, word)
        if top == 0 and 8 <= opc <= 11 and not s:
            return _undef(addr, word)
        if top == 1:
            op2 = _imm(_ror(word & 255, ((word >> 8) & 15) * 2))
        else:
            op2 = _shifted(word)
        name = DP_OPS[opc]
        target = None
        tkind = None
        if 8 <= opc <= 11:
            sfx = ("P" if rd == 15 else "") if s else ""
            ops = f"{REG_NAMES[rn]}, {op2}"
            writes = False
            mnem = name + cond_t + sfx
        elif opc in (13, 15):
            mnem = name + cond_t + ("S" if s else "")
            ops = f"{REG_NAMES[rd]}, {op2}"
            writes = rd == 15
        else:
            mnem = name + cond_t + ("S" if s else "")
            ops = f"{REG_NAMES[rd]}, {REG_NAMES[rn]}, {op2}"
            writes = rd == 15
        if top == 1 and rn == 15 and opc in (2, 4) and not (8 <= opc <= 11):   # ADR idiom
            v = _ror(word & 255, ((word >> 8) & 15) * 2)
            target = (addr + 8 + (v if opc == 4 else -v)) & M32
            tkind = "adr"
        is_ret = writes and opc == 13 and top == 0 and (word & 0xFFF) == 14 and False
        if writes and opc == 13 and top == 0 and (word & 0xFF0) == 0 and (word & 15) == 14:
            is_ret = True
        lr_setup = (opc == 13 and top == 0 and rd == 14 and (word & 0xFFF) == 15 and not s)
        return mk(kind="dp", mnem=mnem, ops=ops, writes_pc=writes, is_return=is_ret,
                  lr_setup=lr_setup, target=target, target_kind=tkind)

    if top in (2, 3):                                      # LDR / STR
        if top == 3 and (word & 0x10):
            return _undef(addr, word)
        p, u, b, w, l = [(word >> n) & 1 for n in (24, 23, 22, 21, 20)]
        rn, rd = (word >> 16) & 15, (word >> 12) & 15
        sign = "" if u else "-"
        if top == 2:
            off = word & 0xFFF
            offs = f"#{sign}{_hex(off) if off else '0'}"
            show_zero = (off == 0 and u)
        else:
            offs = sign + _shifted(word & ~0x10 & 0xFFF).replace(", ", ", ", 1)
            show_zero = False
        name = ("LDR" if l else "STR") + cond_t + ("B" if b else "") + ("T" if (not p and w) else "")
        base = REG_NAMES[rn]
        if p:
            if show_zero:
                addrs = f"[{base}]"
            else:
                addrs = f"[{base}, {offs}]"
            if w:
                addrs += "!"
        else:
            addrs = f"[{base}], {offs}"
        ops = f"{REG_NAMES[rd]}, {addrs}"
        target = tkind = None
        ops_label = None
        if top == 2 and rn == 15 and p and not w:
            off = word & 0xFFF
            target = (addr + 8 + (off if u else -off)) & M32
            tkind = "literal"
            if not (off == 0 and not u):
                ops_label = f"{REG_NAMES[rd]}, {{}}"
        is_ret = bool(l and rd == 15 and rn == 13 and not p)
        return mk(kind="mem", mnem=name, ops=ops, ops_label=ops_label, target=target,
                  target_kind=tkind, ref_size=1 if b else 4,
                  writes_pc=bool(l and rd == 15), is_return=is_ret)

    if top == 4:                                           # LDM / STM
        p, u, s, w, l = [(word >> n) & 1 for n in (24, 23, 22, 21, 20)]
        rn = (word >> 16) & 15
        lst = word & 0xFFFF
        if not lst:
            return _undef(addr, word)
        mode = _BLK[(p, u)]
        if rn == 13:
            mode = (_STACK_NAME_LOAD if l else _STACK_NAME_STORE)[mode]
        name = ("LDM" if l else "STM") + cond_t + mode
        ops = f"{REG_NAMES[rn]}{'!' if w else ''}, {_reglist(lst)}{'^' if s else ''}"
        wpc = bool(l and lst & 0x8000)
        return mk(kind="block", mnem=name, ops=ops, writes_pc=wpc,
                  is_return=wpc and rn == 13)

    if top == 5:                                           # B / BL
        link = (word >> 24) & 1
        off = _sext(word & 0xFFFFFF, 24) << 2
        target = (addr + 8 + off) & M32
        return mk(kind="b", mnem=("BL" if link else "B") + cond_t, ops=f"0x{target:X}",
                  ops_label="{}", target=target, target_kind="call" if link else "branch",
                  is_call=bool(link))

    if top == 7 and (word >> 24) & 15 == 15:               # SWI
        return mk(kind="swi", mnem="SWI" + cond_t, ops=f"0x{word & 0xFFFFFF:X}")

    return _undef(addr, word)                              # coprocessor space


def _fieldmask(m: int) -> str:
    return "".join(ch for bit, ch in ((3, "f"), (2, "s"), (1, "x"), (0, "c")) if m & (1 << bit))


# ------------------------------------------------------------------ encoder
def _split_ops(s: str) -> list[str]:
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip() or out:
        out.append(cur.strip())
    return out


def _reg(s: str) -> int:
    r = _REG_PARSE.get(s.strip().lower())
    if r is None:
        raise EncodeError(f"bad register {s!r}")
    return r


def _num(s: str) -> int:
    s = s.strip()
    if s.startswith("#"):
        s = s[1:].strip()
    neg = s.startswith("-")
    if neg or s.startswith("+"):
        s = s[1:]
    s = s.replace("&", "0x", 1) if s.startswith("&") else s
    try:
        v = int(s, 0)
    except ValueError:
        raise EncodeError(f"bad number {s!r}")
    return -v if neg else v


def _enc_imm(v: int) -> int:
    v &= M32
    for rot in range(16):
        rolled = ((v << (2 * rot)) | (v >> (32 - 2 * rot))) & M32 if rot else v
        if rolled < 256:
            return (rot << 8) | rolled
    raise EncodeError(f"cannot encode immediate 0x{v:X}")


def _enc_shifted(parts: list[str]) -> int:
    """parts: [rm] or [rm, 'LSL #3'] -> low 12 bits of a shifted-register operand."""
    rm = _reg(parts[0])
    if len(parts) == 1:
        return rm
    sh = parts[1].strip()
    if sh.upper() == "RRX":
        return rm | (3 << 5)
    m = re.match(r"(?i)(LSL|LSR|ASR|ROR)\s+(.+)$", sh)
    if not m:
        raise EncodeError(f"bad shift {sh!r}")
    typ = SHIFTS.index(m.group(1).upper())
    arg = m.group(2).strip()
    if arg.startswith("#"):
        amt = _num(arg)
        if typ == 0 and amt == 0:
            return rm
        if typ in (1, 2) and amt == 32:
            amt = 0
        elif typ == 3 and amt == 0:
            raise EncodeError("ROR #0 is RRX")
        elif not 0 <= amt <= 31:
            raise EncodeError("shift amount out of range")
        return rm | (typ << 5) | (amt << 7)
    return rm | (typ << 5) | 0x10 | (_reg(arg) << 8)


def _cond_rest(rest: str, allowed_suffixes: tuple[str, ...]) -> tuple[int, str] | None:
    """Split 'EQS' into (cond_code, 'S') given legal suffix letters; None when invalid."""
    cc = 14
    sfx = rest
    if len(rest) >= 2 and rest[:2] in _COND_PARSE:
        cc = _COND_PARSE[rest[:2]]
        sfx = rest[2:]
    if sfx == "" or sfx in allowed_suffixes:
        return cc, sfx
    return None


def encode(text: str, addr: int = 0, resolve: Callable[[str], int | None] | None = None) -> int:
    """Assemble one instruction. ``resolve`` maps label names to addresses."""
    text = text.split(";")[0].strip()
    if not text:
        raise EncodeError("empty")
    mn, _, rest_ops = text.partition(" ")
    mn = mn.strip().upper()
    ops = _split_ops(rest_ops.strip())
    if ops == [""]:
        ops = []

    def target_of(s: str) -> int:
        s = s.strip()
        try:
            return _num(s) & M32
        except EncodeError:
            pass
        if resolve:
            v = resolve(s)
            if v is not None:
                return v & M32
        raise EncodeError(f"unresolved target {s!r}")

    # --- branches
    if mn.startswith("B"):
        for link in (1, 0):
            pre = "BL" if link else "B"
            if mn.startswith(pre):
                cr = _cond_rest(mn[len(pre):], ())
                if cr and len(ops) == 1:
                    t = target_of(ops[0])
                    off = t - (addr + 8)
                    if off & 3 or not -(1 << 25) <= off < (1 << 25):
                        raise EncodeError("branch target out of range")
                    return (cr[0] << 28) | (5 << 25) | (link << 24) | ((off >> 2) & 0xFFFFFF)
    # --- SWI
    if mn.startswith("SWI"):
        cr = _cond_rest(mn[3:], ())
        if cr and len(ops) == 1:
            v = _num(ops[0])
            if not 0 <= v < (1 << 24):
                raise EncodeError("SWI number out of range")
            return (cr[0] << 28) | (0xF << 24) | v
    # --- multiply
    for base, acc in (("MUL", 0), ("MLA", 1)):
        if mn.startswith(base):
            cr = _cond_rest(mn[3:], ("S",))
            if cr:
                need = 4 if acc else 3
                if len(ops) != need:
                    raise EncodeError("operand count")
                rd, rm, rs = _reg(ops[0]), _reg(ops[1]), _reg(ops[2])
                rn = _reg(ops[3]) if acc else 0
                return ((cr[0] << 28) | (acc << 21) | ((1 if cr[1] else 0) << 20) | (rd << 16)
                        | (rn << 12) | (rs << 8) | 0x90 | rm)
    # --- swap
    if mn.startswith("SWP"):
        cr = _cond_rest(mn[3:], ("B",))
        if cr and len(ops) == 3:
            m = re.fullmatch(r"\[\s*(\w+)\s*\]", ops[2])
            if not m:
                raise EncodeError("SWP address")
            return ((cr[0] << 28) | (0x01000090) | ((1 if cr[1] else 0) << 22)
                    | (_reg(m.group(1)) << 16) | (_reg(ops[0]) << 12) | _reg(ops[1]))
    # --- PSR
    if mn.startswith("MRS"):
        cr = _cond_rest(mn[3:], ())
        if cr and len(ops) == 2:
            psr = ops[1].strip().upper()
            if psr not in ("CPSR", "SPSR"):
                raise EncodeError("MRS psr")
            return ((cr[0] << 28) | 0x010F0000 | ((1 if psr == "SPSR" else 0) << 22)
                    | (_reg(ops[0]) << 12))
    if mn.startswith("MSR"):
        cr = _cond_rest(mn[3:], ())
        if cr and len(ops) == 2:
            m = re.fullmatch(r"(?i)(CPSR|SPSR)_([fsxc]+)", ops[0].strip())
            if not m:
                raise EncodeError("MSR psr")
            mask = 0
            for ch in m.group(2).lower():
                mask |= {"f": 8, "s": 4, "x": 2, "c": 1}[ch]
            if _fieldmask(mask) != m.group(2).lower():
                raise EncodeError("MSR field order is fsxc")
            r = 1 if m.group(1).upper() == "SPSR" else 0
            if ops[1].strip().startswith("#"):
                return ((cr[0] << 28) | 0x0320F000 | (r << 22) | (mask << 16) | _enc_imm(_num(ops[1])))
            return (cr[0] << 28) | 0x0120F000 | (r << 22) | (mask << 16) | _reg(ops[1])
    # --- block transfer
    for base, l in (("LDM", 1), ("STM", 0)):
        if mn.startswith(base):
            rest = mn[3:]
            for mode in ("IA", "IB", "DA", "DB", "FD", "ED", "FA", "EA", ""):
                if mode and not rest.endswith(mode):
                    continue
                crest = rest[:len(rest) - len(mode)] if mode else rest
                cr = _cond_rest(crest, ())
                if cr is None:
                    continue
                if len(ops) != 2:
                    raise EncodeError("operand count")
                m = re.fullmatch(r"(\w+)(!?)", ops[0].strip())
                if not m:
                    raise EncodeError("base register")
                rn, w = _reg(m.group(1)), 1 if m.group(2) else 0
                lm = re.fullmatch(r"\{(.*)\}(\^?)", ops[1].strip())
                if not lm:
                    raise EncodeError("register list")
                lst = 0
                for item in lm.group(1).split(","):
                    item = item.strip()
                    if not item:
                        continue
                    if "-" in item:
                        a, b = item.split("-", 1)
                        lo, hi = _reg(a), _reg(b)
                        if lo > hi:
                            raise EncodeError("bad range")
                        for r in range(lo, hi + 1):
                            lst |= 1 << r
                    else:
                        lst |= 1 << _reg(item)
                if not lst:
                    raise EncodeError("empty register list")
                canon = _STACK_LOAD.get(mode) if l else _STACK_STORE.get(mode)
                key = canon or (mode or "IA")
                p, u = _BLK_REV[key]
                return ((cr[0] << 28) | (4 << 25) | (p << 24) | (u << 23)
                        | ((1 if lm.group(2) else 0) << 22) | (w << 21) | (l << 20)
                        | (rn << 16) | lst)
    # --- LDR / STR
    for base, l in (("LDR", 1), ("STR", 0)):
        if mn.startswith(base):
            rest = mn[3:]
            for sfx in ("BT", "B", "T", ""):
                if sfx and not rest.endswith(sfx):
                    continue
                crest = rest[:len(rest) - len(sfx)] if sfx else rest
                cr = _cond_rest(crest, ())
                if cr is None:
                    continue
                return _enc_ldr(cr[0], l, "B" in sfx, "T" in sfx, ops, addr, target_of)
    # --- data processing
    for i, name in enumerate(DP_OPS):
        if mn.startswith(name):
            test = 8 <= i <= 11
            cr = _cond_rest(mn[3:], ("P",) if test else ("S",))
            if cr is None:
                continue
            cc, sfx = cr
            s = 1 if (sfx == "S" or test) else 0
            if i in (13, 15):
                if len(ops) < 2:
                    raise EncodeError("operand count")
                rd, rn, rest_o = _reg(ops[0]), 0, ops[1:]
            elif test:
                if len(ops) < 2:
                    raise EncodeError("operand count")
                rd, rn, rest_o = (15 if sfx == "P" else 0), _reg(ops[0]), ops[1:]
            else:
                if len(ops) < 3:
                    raise EncodeError("operand count")
                rd, rn, rest_o = _reg(ops[0]), _reg(ops[1]), ops[2:]
            w = (cc << 28) | (i << 21) | (s << 20) | (rn << 16) | (rd << 12)
            if rest_o[0].startswith("#"):
                if len(rest_o) != 1:
                    raise EncodeError("operand count")
                return w | (1 << 25) | _enc_imm(_num(rest_o[0]))
            return w | _enc_shifted(rest_o)
    raise EncodeError(f"unknown instruction {text!r}")


def _enc_ldr(cc, l, b, t, ops, addr, target_of):
    if len(ops) < 2:
        raise EncodeError("operand count")
    rd = _reg(ops[0])
    w = (cc << 28) | (1 << 26) | (l << 20) | ((1 if b else 0) << 22) | (rd << 12)
    a = ops[1].strip()
    if not a.startswith("["):                       # literal: LDR rd, label
        if len(ops) != 2 or t:
            raise EncodeError("literal form")
        off = target_of(a) - (addr + 8)
        u = 1 if off >= 0 else 0
        if abs(off) > 0xFFF:
            raise EncodeError("literal out of range")
        return w | (1 << 24) | (u << 23) | (15 << 16) | abs(off)
    m = re.fullmatch(r"\[(.*?)\](!?)", a)
    if not m:
        # post-indexed forms have a bracket then trailing ", off" split off by _split_ops
        raise EncodeError("address form")
    inner = _split_ops(m.group(1))
    rn = _reg(inner[0])
    if len(ops) > 2:                                 # post-indexed
        if len(inner) != 1 or m.group(2):
            raise EncodeError("address form")
        off_parts, p, wb = ops[2:], 0, 1 if t else 0
        if not t:
            wb = 0
    else:
        off_parts, p, wb = inner[1:], 1, 1 if m.group(2) else 0
        if t:
            raise EncodeError("T needs post-index")
    w |= (p << 24) | (wb << 21) | (rn << 16)
    if not off_parts:
        return w | (1 << 23)                         # [rn] : +0
    first = off_parts[0].strip()
    if first.startswith("#"):
        v = _num(first)
        neg = first.lstrip("#").strip().startswith("-")
        if abs(v) > 0xFFF:
            raise EncodeError("offset out of range")
        return w | (0 if neg else 1 << 23) | abs(v)
    neg = first.startswith("-")
    first = first.lstrip("+-")
    return w | (1 << 25) | (0 if neg else 1 << 23) | _enc_shifted([first] + [x for x in off_parts[1:]])


# ------------------------------------------------------------ run-time helpers
def mem_access(word: int, regs: list[int], addr: int) -> list[tuple[int, int, bool]]:
    """Memory (address, size, is_write) an instruction is about to touch, given
    the register file (pc as the instruction address; reads use pc+8). Used by
    the debugger for read watchpoints. Condition codes are not evaluated."""
    i = decode(word, addr)
    if i.kind == "undef":
        return []
    r = list(regs[:16])
    r[15] = (addr + 8) & M32

    def sh(rm_word):
        v = r[rm_word & 15]
        typ = (rm_word >> 5) & 3
        amt = (r[(rm_word >> 8) & 15] & 255) if rm_word & 0x10 else (rm_word >> 7) & 31
        if typ == 0:
            return (v << amt) & M32 if amt < 32 else 0
        if typ == 1:
            return (v >> amt) if (amt and amt < 32) else (0 if (amt or rm_word & 0x10) else v >> 32 & 0)
        if typ == 2:
            sv = _sext(v, 32)
            return (sv >> min(amt if amt else 32, 31)) & M32
        return _ror(v, amt)

    if i.kind == "mem":
        rn = (word >> 16) & 15
        u, p = (word >> 23) & 1, (word >> 24) & 1
        off = (word & 0xFFF) if not (word >> 25) & 1 else sh(word & ~0x10)
        ea = r[rn]
        if p:
            ea = (ea + off) & M32 if u else (ea - off) & M32
        return [(ea, 1 if (word >> 22) & 1 else 4, not (word >> 20) & 1)]
    if i.kind == "swp":
        ea = r[(word >> 16) & 15]
        sz = 1 if (word >> 22) & 1 else 4
        return [(ea, sz, False), (ea, sz, True)]
    if i.kind == "block":
        rn = (word >> 16) & 15
        p, u = (word >> 24) & 1, (word >> 23) & 1
        n = bin(word & 0xFFFF).count("1")
        base = r[rn]
        if u:
            start = base + (4 if p else 0)
        else:
            start = base - 4 * n + (0 if p else 4)
        wr = not (word >> 20) & 1
        return [((start + 4 * k) & M32, 4, wr) for k in range(n)]
    return []
