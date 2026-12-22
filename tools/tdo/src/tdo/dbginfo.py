"""Source-level debug info for a project's ELF: pc <-> file:line, functions, globals, source files."""
from __future__ import annotations

import bisect
import os
from pathlib import Path

from . import dwarfline as dw


class DebugInfo:
    def __init__(self, data: bytes, roots: list[Path] | None = None):
        elf = dw.read_elf(data)
        s = elf.sections
        if ".debug_info" not in s or ".debug_abbrev" not in s:
            raise dw.DwarfError("no DWARF in this ELF (build with the debug flags)")
        self.units = dw.parse_info(s[".debug_info"], s[".debug_abbrev"], s.get(".debug_str", b""), elf.big)
        self.symbols = elf.symbols
        self.rebased: dict[str, int] = {}      # unit name -> shift applied (diagnostics)
        self._rebase_funcs()
        self.funcs = sorted((f for u in self.units for f in u.funcs), key=lambda f: f.low)
        self.globals = {v.name: v for u in self.units for v in u.vars}
        self.roots = [Path(r).resolve() for r in (roots or [])]
        self.errors: list[str] = []
        self._rows: list[tuple[int, str, int, bool]] = []     # (addr, file, line, end_seq)
        self._by_line: dict[tuple[str, int], list[int]] = {}
        if ".debug_line" in s:
            for u in self.units:
                if u.stmt_list is None:
                    continue
                try:
                    t = dw.parse_line(s[".debug_line"], u.stmt_list, elf.big, u.comp_dir)
                except dw.DwarfError as ex:          # keep other units' lines
                    self.errors.append(f"{u.name}: {ex}")
                    continue
                shift = self._row_shift(u, t.rows)
                if shift:
                    self.rebased[u.name] = self.rebased.get(u.name, 0) or shift
                for row in t.rows:
                    row.addr += shift
                    f = t.files[row.file] if row.file < len(t.files) else u.name
                    if not os.path.isabs(f) and not f.startswith(u.comp_dir) and u.comp_dir and "/" not in f:
                        f = f
                    self._rows.append((row.addr, f, row.line, row.end_seq))
                    if row.is_stmt and not row.end_seq:
                        self._by_line.setdefault((f, row.line), []).append(row.addr)
        self._rows.sort(key=lambda r: (r[0], r[3] is False))
        self._addrs = [r[0] for r in self._rows]
        self._faddrs = [f.low for f in self.funcs]

    def _rebase_funcs(self) -> None:
        """If a unit's function addresses disagree with the linked symbol table (armlink left
        them object-relative), shift the unit by the one offset that makes them agree."""
        for u in self.units:
            deltas = [self.symbols[f.name] - f.low for f in u.funcs if f.name in self.symbols]
            if not deltas:
                continue
            d = max(set(deltas), key=deltas.count)
            if d == 0 or deltas.count(d) * 2 <= len(deltas):
                continue
            for f in u.funcs:
                f.low += d
                f.high += d
            self.rebased[u.name] = d

    @staticmethod
    def _row_shift(u, rows) -> int:
        """Line rows that do not overlap their unit's functions are object-relative: move them."""
        real = [r.addr for r in rows if not r.end_seq]
        if not real or not u.funcs:
            return 0
        lo, hi = min(f.low for f in u.funcs), max(f.high for f in u.funcs)
        if hi <= lo or any(lo <= a < hi for a in real):
            return 0
        return lo - min(real)

    @classmethod
    def from_file(cls, path, roots=None):
        return cls(Path(path).read_bytes(), roots)

    def line_for_pc(self, pc: int) -> tuple[str, int] | None:
        i = bisect.bisect_right(self._addrs, pc) - 1
        if i < 0:
            return None
        addr, f, line, end = self._rows[i]
        if not end:
            return f, line
        # an end_sequence row at/below pc: inside a known function fall back to the
        # nearest preceding real row of that function (e.g. entry pc shadowed by a
        # neighbouring sequence's end marker)
        fn = self.function_at(pc)
        if fn is None:
            return None
        j = i
        while j >= 0 and self._rows[j][0] >= fn.low:
            if not self._rows[j][3] and self._rows[j][0] <= pc:
                return self._rows[j][1], self._rows[j][2]
            j -= 1
        for k in range(i, len(self._rows)):          # first row at the function entry
            if self._rows[k][0] > pc:
                break
            if self._rows[k][0] >= fn.low and not self._rows[k][3]:
                return self._rows[k][1], self._rows[k][2]
        return None

    def addrs_for_line(self, file: str, line: int) -> list[int]:
        hits = []
        for (f, ln), a in self._by_line.items():
            if ln == line and (f == file or os.path.basename(f) == os.path.basename(file)):
                hits += a
        return sorted(set(hits))

    def function_at(self, pc: int) -> dw.Func | None:
        i = bisect.bisect_right(self._faddrs, pc) - 1
        if i >= 0 and self.funcs[i].low <= pc < max(self.funcs[i].high, self.funcs[i].low + 1):
            return self.funcs[i]
        return None

    def function(self, name: str) -> dw.Func | None:
        return next((f for f in self.funcs if f.name == name), None)

    def resolve_source(self, file: str) -> Path | None:
        """Find a source file inside one of the allowed roots (repo-confined)."""
        cands = [Path(file)] if os.path.isabs(file) else []
        for r in self.roots:
            cands += [r / file, r / os.path.basename(file), r / "src" / os.path.basename(file)]
        for c in cands:
            try:
                p = c.resolve()
            except OSError:
                continue
            if p.is_file() and any(str(p).startswith(str(r) + os.sep) for r in self.roots):
                return p
        return None
