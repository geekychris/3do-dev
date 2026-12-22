"""Small stdlib DWARF 2/3 reader: .debug_line rows and .debug_info subprograms/globals.

Written for the ELF files Norcroft/armlink emit (32-bit, big-endian, DWARF 2). Tolerates the quirks
elffix.py documents (DW_FORM_addr used for stmt_list) and raises :class:`DwarfError` on truncated or
garbage input instead of looping or crashing.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field


class DwarfError(ValueError):
    pass


# --- constants
DW_TAG_compile_unit, DW_TAG_subprogram, DW_TAG_variable = 0x11, 0x2E, 0x34
DW_AT_name, DW_AT_stmt_list, DW_AT_low_pc, DW_AT_high_pc = 0x03, 0x10, 0x11, 0x12
DW_AT_comp_dir, DW_AT_location, DW_AT_external, DW_AT_byte_size = 0x1B, 0x02, 0x3F, 0x0B
DW_OP_addr = 0x03


@dataclass
class Elf:
    big: bool
    sections: dict[str, bytes]
    symbols: dict[str, int] = field(default_factory=dict)


def read_elf(data: bytes) -> Elf:
    if len(data) < 0x34 or data[:4] != b"\x7fELF" or data[4] != 1 or data[5] not in (1, 2):
        raise DwarfError("not a 32-bit ELF")
    E = ">" if data[5] == 2 else "<"
    try:
        shoff = struct.unpack_from(E + "I", data, 0x20)[0]
        shentsize, shnum, shstrndx = struct.unpack_from(E + "HHH", data, 0x2E)
        if shnum == 0 or shoff + shnum * shentsize > len(data) or shstrndx >= shnum:
            raise DwarfError("bad section table")
        hdrs = [struct.unpack_from(E + "10I", data, shoff + i * shentsize) for i in range(shnum)]
        st = hdrs[shstrndx]
        strtab = data[st[4]:st[4] + st[5]]
        out: dict[str, bytes] = {}
        for h in hdrs:
            end = strtab.index(b"\0", h[0]) if h[0] < len(strtab) else -1
            if end < 0:
                continue
            name = strtab[h[0]:end].decode("latin-1")
            if h[1] != 8 and h[4] + h[5] <= len(data):
                out[name] = data[h[4]:h[4] + h[5]]
    except (struct.error, ValueError) as e:
        raise DwarfError(f"corrupt ELF: {e}") from None
    return Elf(E == ">", out, _symtab(out, E))


def _symtab(secs: dict[str, bytes], E: str) -> dict[str, int]:
    """name -> value of the defined symbols in .symtab (function symbols win on clashes)."""
    st, names = secs.get(".symtab"), secs.get(".strtab", b"")
    out: dict[str, int] = {}
    if not st:
        return out
    for o in range(16, len(st) - 15, 16):
        n, val, _size, info, _other, shndx = struct.unpack_from(E + "IIIBBH", st, o)
        if shndx == 0 or n >= len(names) or (info & 0xF) in (3, 4):   # undefined / section / file
            continue
        e = names.find(b"\0", n)
        if e > n:
            nm = names[n:e].decode("latin-1")
            if nm not in out or (info & 0xF) == 2:
                out[nm] = val
    return out


class Reader:
    def __init__(self, data: bytes, big: bool, pos: int = 0):
        self.d, self.p, self.E = data, pos, ">" if big else "<"

    def need(self, n):
        if self.p + n > len(self.d):
            raise DwarfError("truncated debug data")

    def u(self, n):
        self.need(n)
        v = int.from_bytes(self.d[self.p:self.p + n], "big" if self.E == ">" else "little")
        self.p += n
        return v

    def u8(self):
        return self.u(1)

    def uleb(self):
        v = s = 0
        while True:
            b = self.u8()
            v |= (b & 0x7F) << s
            s += 7
            if not b & 0x80:
                return v
            if s > 70:
                raise DwarfError("bad LEB128")

    def sleb(self):
        v = s = 0
        while True:
            b = self.u8()
            v |= (b & 0x7F) << s
            s += 7
            if not b & 0x80:
                if b & 0x40:
                    v -= 1 << s
                return v
            if s > 70:
                raise DwarfError("bad LEB128")

    def cstr(self):
        e = self.d.find(b"\0", self.p)
        if e < 0:
            raise DwarfError("unterminated string")
        s = self.d[self.p:e].decode("latin-1")
        self.p = e + 1
        return s

    def eof(self):
        return self.p >= len(self.d)


# ------------------------------------------------------------------ .debug_line
@dataclass
class LineRow:
    addr: int
    file: int
    line: int
    is_stmt: bool
    end_seq: bool


@dataclass
class LineTable:
    files: list[str]            # index 1.. (index 0 unused for DWARF2/3)
    dirs: list[str]
    rows: list[LineRow]


def parse_line(data: bytes, off: int, big: bool, comp_dir: str = "") -> LineTable:
    r = Reader(data, big, off)
    ulen = r.u(4)
    end = r.p + ulen
    if ulen == 0 or end > len(data):
        raise DwarfError("bad line program length")
    ver = r.u(2)
    if ver not in (2, 3, 4):
        raise DwarfError(f"unsupported line version {ver}")
    hlen = r.u(4)
    prog = r.p + hlen
    min_inst = r.u8()
    if ver >= 4:
        r.u8()
    default_stmt, line_base, line_range, opcode_base = r.u8(), r.u8(), r.u8(), r.u8()
    line_base = line_base - 256 if line_base > 127 else line_base
    if line_range == 0 or opcode_base == 0:
        raise DwarfError("bad line header")
    oplens = [r.u8() for _ in range(opcode_base - 1)]
    dirs = [comp_dir]
    while True:
        s = r.cstr()
        if not s:
            break
        dirs.append(s)
    files = [""]
    while True:
        s = r.cstr()
        if not s:
            break
        di = r.uleb()
        r.uleb()
        r.uleb()
        files.append((dirs[di] + "/" if 0 < di < len(dirs) else "") + s)
    r.p = prog
    rows: list[LineRow] = []
    addr, file, line, stmt = 0, 1, 1, bool(default_stmt)
    while r.p < end:
        op = r.u8()
        if op >= opcode_base:
            adj = op - opcode_base
            addr += (adj // line_range) * min_inst
            line += line_base + adj % line_range
            rows.append(LineRow(addr, file, line, stmt, False))
        elif op == 0:
            n = r.uleb()
            if n == 0:
                continue
            sub = r.u8()
            if sub == 1:
                rows.append(LineRow(addr, file, line, stmt, True))
                addr, file, line, stmt = 0, 1, 1, bool(default_stmt)
            elif sub == 2:
                addr = r.u(n - 1)
            else:
                r.need(n - 1)
                r.p += n - 1
        elif op == 1:
            rows.append(LineRow(addr, file, line, stmt, False))
        elif op == 2:
            addr += r.uleb() * min_inst
        elif op == 3:
            line += r.sleb()
        elif op == 4:
            file = r.uleb()
        elif op == 5:
            r.uleb()
        elif op == 6:
            stmt = not stmt
        elif op == 8:
            addr += ((255 - opcode_base) // line_range) * min_inst
        elif op == 9:
            addr += r.u(2)
        else:
            for _ in range(oplens[op - 1]):
                r.uleb()
    return LineTable(files, dirs, rows)


# ------------------------------------------------------------------ .debug_info
@dataclass
class Func:
    name: str
    low: int
    high: int
    cu: str = ""


@dataclass
class Var:
    name: str
    addr: int
    size: int | None = None


@dataclass
class Unit:
    name: str
    comp_dir: str
    stmt_list: int | None
    funcs: list[Func]
    vars: list[Var]


def _abbrevs(data: bytes, off: int, big: bool):
    r = Reader(data, big, off)
    tab = {}
    while True:
        code = r.uleb()
        if code == 0:
            return tab
        tag, children = r.uleb(), r.u8()
        attrs = []
        while True:
            a, f = r.uleb(), r.uleb()
            if a == 0 and f == 0:
                break
            attrs.append((a, f))
        tab[code] = (tag, bool(children), attrs)


def _form(r: Reader, form: int, asz: int, strsec: bytes, ver: int):
    if form == 0x01:
        return r.u(asz)                       # addr
    if form in (0x0B, 0x0C):                  # data1, flag
        return r.u(1)
    if form == 0x05:
        return r.u(2)
    if form == 0x06:
        return r.u(4)
    if form == 0x07:
        return r.u(8)
    if form == 0x0D:
        return r.sleb()
    if form == 0x0F:
        return r.uleb()
    if form == 0x08:
        return r.cstr()
    if form == 0x0E:                          # strp
        o = r.u(4)
        e = strsec.find(b"\0", o)
        return strsec[o:e].decode("latin-1") if e >= 0 else ""
    if form in (0x11,):
        return r.u(1)
    if form == 0x12:
        return r.u(2)
    if form == 0x13:
        return r.u(4)
    if form == 0x15:
        return r.uleb()
    if form == 0x10:                          # ref_addr
        return r.u(asz if ver == 2 else 4)
    if form == 0x17 or form == 0x06:
        return r.u(4)
    if form == 0x0A:
        n = r.u(1)
    elif form == 0x03:
        n = r.u(2)
    elif form == 0x04:
        n = r.u(4)
    elif form in (0x09, 0x18):
        n = r.uleb()
    elif form == 0x19:
        return True
    else:
        raise DwarfError(f"unsupported DW_FORM 0x{form:x}")
    r.need(n)
    b = r.d[r.p:r.p + n]
    r.p += n
    return bytes(b)


def parse_info(info: bytes, abbrev: bytes, strsec: bytes, big: bool) -> list[Unit]:
    units = []
    r = Reader(info, big)
    while not r.eof():
        start = r.p
        ulen = r.u(4)
        end = r.p + ulen
        if ulen == 0 or end > len(info):
            raise DwarfError("bad compilation unit length")
        ver = r.u(2)
        aoff = r.u(4)
        asz = r.u8()
        if ver not in (2, 3, 4) or asz not in (4, 8):
            raise DwarfError(f"unsupported .debug_info (version {ver})")
        ab = _abbrevs(abbrev, aoff, big)
        unit = Unit("", "", None, [], [])
        depth = 0
        while r.p < end:
            code = r.uleb()
            if code == 0:
                depth = max(0, depth - 1)
                continue
            if code not in ab:
                raise DwarfError("bad abbrev code")
            tag, children, attrs = ab[code]
            vals = {}
            for a, f in attrs:
                vals[a] = _form(r, f, asz, strsec, ver)
            if tag == DW_TAG_compile_unit:
                unit.name = vals.get(DW_AT_name, "")
                unit.comp_dir = vals.get(DW_AT_comp_dir, "")
                unit.stmt_list = vals.get(DW_AT_stmt_list)
            elif tag == DW_TAG_subprogram and DW_AT_low_pc in vals and DW_AT_name in vals:
                low = vals[DW_AT_low_pc]
                high = vals.get(DW_AT_high_pc, low)
                if ver >= 4 and high < low:
                    high += low
                unit.funcs.append(Func(vals[DW_AT_name], low, high, unit.name))
            elif tag == DW_TAG_variable and depth == 1 and DW_AT_name in vals:
                loc = vals.get(DW_AT_location)
                if isinstance(loc, (bytes, bytearray)) and len(loc) == 5 and loc[0] == DW_OP_addr:
                    unit.vars.append(Var(vals[DW_AT_name], int.from_bytes(loc[1:], "big" if big else "little")))
            if children:
                depth += 1
        units.append(unit)
        r.p = end
    return units
