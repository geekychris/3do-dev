"""Tiny expression language for watches and breakpoint conditions (no eval).

Numbers (dec, 0x hex, &hex), registers (r0-r15 sp lr pc cpsr), flags (fn fz fc fv),
symbols (looked up through a callback), byte(e) half(e) word(e) reads, unary * (word read),
and + - * / % << >> & | ^ ~ ! == != < > <= >= && || with C precedence.
"""
from __future__ import annotations

import re
from typing import Callable

M32 = 0xFFFFFFFF


class ExprError(ValueError):
    pass


_TOK = re.compile(r"\s*(?:(0[xX][0-9A-Fa-f]+|&[0-9A-Fa-f]+|\d+)|([A-Za-z_][A-Za-z0-9_$.]*)|"
                  r"(<<|>>|<=|>=|==|!=|&&|\|\||[-+*/%&|^~!<>()]))")
_PREC = [("||",), ("&&",), ("|",), ("^",), ("&",), ("==", "!="), ("<", ">", "<=", ">="),
         ("<<", ">>"), ("+", "-"), ("*", "/", "%")]
_REGS = {f"r{i}": i for i in range(16)}
_REGS.update(sp=13, lr=14, pc=15, fp=11, ip=12)


def tokens(s: str) -> list[tuple[str, str]]:
    out, pos = [], 0
    s = s.rstrip()
    while pos < len(s):
        m = _TOK.match(s, pos)
        if not m or m.end() == pos:
            raise ExprError(f"unexpected {s[pos:pos + 8].strip()!r}")
        pos = m.end()
        if m.group(1):
            out.append(("num", m.group(1)))
        elif m.group(2):
            out.append(("id", m.group(2)))
        else:
            out.append(("op", m.group(3)))
    return out


class Evaluator:
    def __init__(self, regs: dict[str, int], read: Callable[[int, int], bytes],
                 symbol: Callable[[str], int | None] | None = None):
        self.regs, self.read, self.symbol = regs, read, symbol

    def eval(self, text: str) -> int:
        self.t = tokens(text)
        self.i = 0
        if not self.t:
            raise ExprError("empty expression")
        v = self._bin(0)
        if self.i != len(self.t):
            raise ExprError(f"unexpected {self.t[self.i][1]!r}")
        return v & M32 if v >= 0 or True else v

    def _peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def _take(self, op=None):
        k, v = self._peek()
        if op is not None and not (k == "op" and v == op):
            raise ExprError(f"expected {op!r}")
        self.i += 1
        return v

    def _bin(self, lvl: int) -> int:
        if lvl == len(_PREC):
            return self._unary()
        v = self._bin(lvl + 1)
        while True:
            k, op = self._peek()
            if k != "op" or op not in _PREC[lvl]:
                return v
            self.i += 1
            r = self._bin(lvl + 1)
            v = self._apply(op, v, r)

    @staticmethod
    def _s(v):
        v &= M32
        return v - (1 << 32) if v & 0x80000000 else v

    def _apply(self, op, a, b):
        a &= M32
        b &= M32
        if op in ("/", "%"):
            if b == 0:
                raise ExprError("division by zero")
            sa, sb = self._s(a), self._s(b)
            q = abs(sa) // abs(sb) * (1 if (sa < 0) == (sb < 0) else -1)
            return (q if op == "/" else sa - q * sb) & M32
        return {
            "||": lambda: int(bool(a or b)), "&&": lambda: int(bool(a and b)),
            "|": lambda: a | b, "^": lambda: a ^ b, "&": lambda: a & b,
            "==": lambda: int(a == b), "!=": lambda: int(a != b),
            "<": lambda: int(self._s(a) < self._s(b)), ">": lambda: int(self._s(a) > self._s(b)),
            "<=": lambda: int(self._s(a) <= self._s(b)), ">=": lambda: int(self._s(a) >= self._s(b)),
            "<<": lambda: (a << b) & M32 if b < 32 else 0, ">>": lambda: a >> b if b < 32 else 0,
            "+": lambda: (a + b) & M32, "-": lambda: (a - b) & M32, "*": lambda: (a * b) & M32,
        }[op]()

    def _mem(self, addr, n):
        data = self.read(addr & M32, n)
        if len(data) != n:
            raise ExprError(f"cannot read {n} bytes at 0x{addr & M32:X}")
        return int.from_bytes(data, "big")

    def _unary(self) -> int:
        k, v = self._peek()
        if k == "op" and v in "-+~!*":
            self.i += 1
            x = self._unary()
            return {"-": lambda: (-x) & M32, "+": lambda: x, "~": lambda: ~x & M32,
                    "!": lambda: int(not x), "*": lambda: self._mem(x, 4)}[v]()
        return self._primary()

    def _primary(self) -> int:
        k, v = self._peek()
        if k == "num":
            self.i += 1
            return int(v.replace("&", "0x", 1), 0)
        if k == "op" and v == "(":
            self.i += 1
            x = self._bin(0)
            self._take(")")
            return x
        if k == "id":
            self.i += 1
            low = v.lower()
            nk, nv = self._peek()
            if low in ("byte", "half", "word") and nk == "op" and nv == "(":
                self.i += 1
                x = self._bin(0)
                self._take(")")
                return self._mem(x, {"byte": 1, "half": 2, "word": 4}[low])
            if low in _REGS:
                return self.regs[v.lower() if v.lower() in self.regs else
                                 {13: "sp", 14: "lr", 15: "pc"}.get(_REGS[low], f"r{_REGS[low]}")]
            if low == "cpsr":
                return self.regs["cpsr"]
            if low in ("fn", "fz", "fc", "fv"):
                return (self.regs["cpsr"] >> {"fn": 31, "fz": 30, "fc": 29, "fv": 28}[low]) & 1
            if self.symbol:
                a = self.symbol(v)
                if a is not None:
                    return a & M32
            raise ExprError(f"unknown name {v!r}")
        raise ExprError("unexpected end of expression" if k is None else f"unexpected {v!r}")


def evaluate(text, regs, read, symbol=None) -> int:
    return Evaluator(regs, read, symbol).eval(text)
