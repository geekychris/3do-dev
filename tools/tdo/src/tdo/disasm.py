"""Whole-memory ARM disassembler model for the DevBench /disasm page.

Pipeline: image (project AIF + .sym, a file, or live RAM) -> classification
(manual regions > executed-PC trace > static recursive descent > data) ->
listing lines with labels and cross references -> armasm export.

Annotations (labels, comments, manual regions) live in ``disasm.json`` next to
the project (``projects/<name>/disasm.json``; ``build/disasm/<name>.json`` for
images that are not projects). stdlib only.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import os
import re
import struct
import threading
from dataclasses import dataclass, field
from pathlib import Path

from . import armdec
from .armdec import Insn, decode, encode, EncodeError

M32 = 0xFFFFFFFF
ANNOT_VERSION = 1
MAX_IMAGE = 8 << 20

NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")
LABEL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
REGION_TYPES = ("code", "data", "text", "words", "bytes")

_lock = threading.Lock()


class DisasmError(ValueError):
    pass


def _root() -> Path:
    from .core import repo_root
    return repo_root()


def check_name(name: str) -> str:
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise DisasmError(f"bad name {name!r} (letters, digits, _ and - only)")
    return name


def check_label(label: str) -> str:
    if not isinstance(label, str) or not LABEL_RE.match(label):
        raise DisasmError(f"bad label {label!r}")
    if label.lower() in armdec._REG_PARSE or label.upper() in ("CPSR", "SPSR", "DCD", "DCB", "AREA", "ENTRY", "END"):
        raise DisasmError(f"label {label!r} clashes with a register or directive")
    return label


# ------------------------------------------------------------------- image
@dataclass
class Image:
    name: str
    base: int
    data: bytes
    entry: int | None = None
    symbols: dict[str, int] = field(default_factory=dict)
    source: str = "raw"

    @property
    def end(self) -> int:
        return self.base + len(self.data)

    @property
    def sha1(self) -> str:
        return hashlib.sha1(self.data).hexdigest()

    def contains(self, addr: int) -> bool:
        return self.base <= addr < self.end

    def word(self, addr: int) -> int:
        o = addr - self.base
        return struct.unpack_from(">I", self.data, o)[0]


def _parse_sym(path: Path) -> tuple[dict[str, int], tuple[int, int] | None]:
    syms: dict[str, int] = {}
    ro: dict[str, int] = {}
    for line in path.read_text(errors="replace").splitlines():
        m = re.match(r"^(\S+)\s+([0-9A-Fa-f]{6,8})\s*$", line)
        if not m:
            continue
        n, a = m.group(1), int(m.group(2), 16)
        if n in ("Image$$RO$$Base", "Image$$RO$$Limit"):
            ro[n] = a
        elif "$" not in n:
            syms[n] = a
    rng = (ro["Image$$RO$$Base"], ro["Image$$RO$$Limit"]) if len(ro) == 2 else None
    return syms, rng


def aif_entry(data: bytes) -> int | None:
    """Entry point of an AIF image: target of the BL in header word 3."""
    if len(data) < 0x80:
        return None
    i = decode(struct.unpack_from(">I", data, 12)[0], 12)
    return i.target if i.kind == "b" else None


def load_project(name: str) -> Image:
    check_name(name)
    pdir = _root() / "projects" / name
    aif = pdir / "build" / "disc" / "LaunchMe"
    if not aif.is_file():
        raise DisasmError(f"project {name!r} has no build/disc/LaunchMe (run ./3do build {name})")
    data = aif.read_bytes()
    img = Image(name, 0, data[:MAX_IMAGE], aif_entry(data), source=f"project:{name}")
    sym = pdir / "build" / f"{name}.sym"
    if sym.is_file():
        img.symbols, _ = _parse_sym(sym)
    return img


def load_file(path: str | Path, load: int = 0, name: str | None = None) -> Image:
    p = Path(path).resolve()
    root = _root().resolve()
    if not str(p).startswith(str(root) + os.sep) or not p.is_file():
        raise DisasmError("only files inside the repository can be disassembled")
    if p.stat().st_size > MAX_IMAGE:
        raise DisasmError("file too large (8 MiB max)")
    data = p.read_bytes()
    return Image(name or re.sub(r"[^A-Za-z0-9_-]", "_", p.stem), load, data,
                 aif_entry(data) if load == 0 else None, source=f"file:{p.relative_to(root)}")


def load_live(read_mem, base: int = 0, size: int = 0x200000, name: str = "live") -> Image:
    return Image(name, base, bytes(read_mem(base, size)), None, source="live")


# ------------------------------------------------------------- annotations
def annotation_path(name: str) -> Path:
    check_name(name)
    r = _root()
    if (r / "projects" / name).is_dir():
        return r / "projects" / name / "disasm.json"
    return r / "build" / "disasm" / f"{name}.json"


def _hx(a: int) -> str:
    return f"0x{a:08X}"


def _empty_annot() -> dict:
    return {"version": ANNOT_VERSION, "image_sha1": "", "labels": {}, "comments": {}, "regions": []}


def load_annotations(name: str, sha1: str | None = None) -> tuple[dict, list[str]]:
    """-> (annotations, warnings). A newer-version file is returned read-only."""
    path = annotation_path(name)
    warns: list[str] = []
    if not path.is_file():
        return _empty_annot(), warns
    try:
        d = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        return {**_empty_annot(), "_readonly": True}, [f"{path.name}: unreadable ({e}); read-only"]
    if not isinstance(d, dict):
        return {**_empty_annot(), "_readonly": True}, [f"{path.name}: not an object; read-only"]
    if int(d.get("version", 1)) > ANNOT_VERSION:
        d["_readonly"] = True
        warns.append(f"{path.name} has version {d['version']} (newer than {ANNOT_VERSION}); read-only")
    if sha1 and d.get("image_sha1") and d["image_sha1"] != sha1:
        warns.append("image changed since these annotations were saved (addresses may have moved)")
    for k, dflt in (("labels", {}), ("comments", {}), ("regions", [])):
        d.setdefault(k, dflt)
    return d, warns


def _write_annot(name: str, d: dict):
    path = annotation_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    out = {k: v for k, v in d.items() if k != "_readonly"}
    out["labels"] = dict(sorted(out["labels"].items()))
    out["comments"] = dict(sorted(out["comments"].items()))
    out["regions"] = sorted(out["regions"], key=lambda r: (r["start"], r["end"]))
    tmp = path.with_suffix(f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    os.replace(tmp, path)


def update_annotations(name: str, sha1: str, *, label: tuple[int, str | None] | None = None,
                       comment: tuple[int, str | None] | None = None,
                       region: dict | None = None, remove_region: int | None = None) -> dict:
    """Read-modify-write one change under a lock; unknown keys are preserved."""
    check_name(name)
    with _lock:
        d, _ = load_annotations(name)
        if d.get("_readonly"):
            raise DisasmError("annotation file is read-only (newer version or unreadable)")
        if label is not None:
            addr, text = label
            if text:
                d["labels"][_hx(addr)] = check_label(text)
            else:
                d["labels"].pop(_hx(addr), None)
        if comment is not None:
            addr, text = comment
            if text:
                d["comments"][_hx(addr)] = str(text)[:500]
            else:
                d["comments"].pop(_hx(addr), None)
        if region is not None:
            s, e, t = int(region["start"]), int(region["end"]), region.get("type")
            if t not in REGION_TYPES or e <= s:
                raise DisasmError("bad region")
            d["regions"] = [r for r in d["regions"] if not (r["start"] == s)] + \
                           [{"start": s, "end": e, "type": t}]
        if remove_region is not None:
            d["regions"] = [r for r in d["regions"] if r["start"] != remove_region]
        d["version"] = ANNOT_VERSION
        d["image_sha1"] = sha1
        _write_annot(name, d)
        return d


# ------------------------------------------------------------ analysis
C_DATA, C_STATIC, C_TRACE, C_MCODE, C_MDATA, C_LIT = 0, 1, 2, 3, 4, 5


class Analysis:
    def __init__(self, image: Image, trace: set[int] | None = None, annot: dict | None = None):
        self.img = image
        self.trace = {a & ~3 for a in (trace or ()) if image.contains(a)}
        self.annot = annot or _empty_annot()
        n = len(image.data) // 4
        self.cls = bytearray(n)
        self.region_type: dict[int, str] = {}    # word index -> manual data subtype
        self.insn: dict[int, Insn] = {}
        self.labels: dict[int, str] = {}
        self.xrefs: dict[int, list[dict]] = {}
        self._run()

    # -- helpers
    def _idx(self, addr):
        return (addr - self.img.base) >> 2

    def _ok(self, addr):
        return addr & 3 == 0 and self.img.contains(addr) and addr + 4 <= self.img.end

    def is_code(self, addr: int) -> bool:
        return self._ok(addr) and self.cls[self._idx(addr)] in (C_STATIC, C_TRACE, C_MCODE)

    def _manual(self):
        for r in self.annot.get("regions", []):
            s, e, t = r["start"] & ~3, r["end"], r["type"]
            a = s
            while a < e and self.img.contains(a):
                if self._ok(a):
                    i = self._idx(a)
                    self.cls[i] = C_MCODE if t == "code" else C_MDATA
                    if t != "code":
                        self.region_type[i] = t
                a += 4

    def _blocked(self, addr):
        c = self.cls[self._idx(addr)]
        return c in (C_MDATA, C_MCODE)

    def _descend(self, root: int, trusted: bool) -> dict[int, Insn] | None:
        """Walk code from root. Untrusted roots roll back (None) if they hit garbage."""
        got: dict[int, Insn] = {}
        work = [root]
        found: set[int] = set()
        prev_lr = False
        while work:
            a = work.pop()
            prev_lr = False
            while True:
                if not self._ok(a) or a in found or self._blocked(a):
                    break
                if self.cls[self._idx(a)] in (C_STATIC, C_TRACE):
                    break
                ins = decode(self.img.word(a), a)
                if ins.kind == "undef":
                    if not trusted:
                        return None
                    break
                found.add(a)
                got[a] = ins
                if ins.target_kind in ("branch", "call") and ins.target is not None and \
                        self._ok(ins.target):
                    work.append(ins.target)
                call_idiom = prev_lr and ins.writes_pc
                if ins.lr_setup:
                    prev_lr = True
                else:
                    prev_lr = False
                if not ins.falls_through and not call_idiom:
                    break
                a += 4
        return got

    def _run(self):
        img = self.img
        self._manual()
        roots: list[tuple[int, bool]] = []
        for a in sorted(self.trace):
            roots.append((a, True))
        if img.entry is not None:
            roots.append((img.entry, True))
        for a in sorted(set(img.symbols.values())):
            if self._ok(a):
                w = img.data[a - img.base:a - img.base + 4]
                if not all(32 <= b < 127 or b == 0 for b in w):     # skip string-looking symbols
                    roots.append((a, False))
        for a, trusted in roots:
            got = self._descend(a, trusted)
            if got:
                for x, ins in got.items():
                    i = self._idx(x)
                    if self.cls[i] == C_DATA:
                        self.cls[i] = C_STATIC
                        self.insn[x] = ins
        # executed addresses are code no matter what the static pass thinks. Marked after the descent:
        # marking first would stop the descent from an executed address at its first instruction.
        for a in sorted(self.trace):
            if self._ok(a) and self.cls[self._idx(a)] in (C_DATA, C_STATIC):
                self.cls[self._idx(a)] = C_TRACE
                self.insn[a] = decode(img.word(a), a)
        for r in self.annot.get("regions", []):
            if r["type"] == "code":
                for a in range(r["start"] & ~3, r["end"], 4):
                    if self._ok(a):
                        self.insn[a] = decode(img.word(a), a)
        # literal pools
        for a, ins in list(self.insn.items()):
            if ins.target_kind == "literal" and self._ok(ins.target):
                i = self._idx(ins.target)
                if self.cls[i] == C_DATA:
                    self.cls[i] = C_LIT
        self._names_and_xrefs()

    # -- names / xrefs
    def _names_and_xrefs(self):
        img = self.img
        sym_by_addr: dict[int, str] = {}
        for n, a in sorted(img.symbols.items()):
            sym_by_addr.setdefault(a, n)
        self.sym_names = sym_by_addr
        annot_labels = {int(k, 16): v for k, v in self.annot.get("labels", {}).items()}
        self.annot_labels = annot_labels

        def add(target, frm, kind):
            self.xrefs.setdefault(target, []).append({"from": frm, "kind": kind})

        for a, ins in sorted(self.insn.items()):
            if ins.target is not None and ins.target_kind and img.contains(ins.target):
                add(ins.target, a, {"branch": "b", "call": "bl", "literal": "ldr", "adr": "adr"}[ins.target_kind])
        # pointers stored in literal/data words that hit known entry points
        known = set(sym_by_addr) | set(annot_labels) | {t for t, v in self.xrefs.items()
                                                       if any(x["kind"] == "bl" for x in v)}
        for i, c in enumerate(self.cls):
            if c in (C_LIT, C_DATA, C_MDATA) and self.region_type.get(i, "words") == "words":
                addr = img.base + 4 * i
                v = struct.unpack_from(">I", img.data, 4 * i)[0]
                if v in known and v != addr:
                    add(v, addr, "ptr")
        for t in self.xrefs:
            self.xrefs[t].sort(key=lambda x: x["from"])
        for t in self.xrefs:
            if t in annot_labels:
                self.labels[t] = annot_labels[t]
            elif t in sym_by_addr:
                self.labels[t] = sym_by_addr[t]
            else:
                self.labels[t] = f"L_{t:08X}"
        for t, n in sym_by_addr.items():
            self.labels.setdefault(t, annot_labels.get(t, n))
        for t, n in annot_labels.items():
            self.labels[t] = n
        if img.entry is not None and img.contains(img.entry):
            self.labels.setdefault(img.entry, "entry")

    def label_at(self, addr: int) -> str | None:
        return self.labels.get(addr)

    def name_for(self, addr: int) -> str | None:
        """Label of the address or label+offset for an address inside a labelled item."""
        if addr in self.labels:
            return self.labels[addr]
        keys = sorted(self.labels)
        i = bisect.bisect_right(keys, addr) - 1
        if i >= 0 and addr - keys[i] < 0x1000:
            return f"{self.labels[keys[i]]}+0x{addr - keys[i]:X}"
        return None

    # -- listing
    def _text_run(self, addr: int) -> int:
        """Length in bytes of a printable ASCII run (>=4 chars + NUL) starting at addr, or 0."""
        d, o = self.img.data, addr - self.img.base
        j = o
        while j < len(d) and 32 <= d[j] < 127:
            j += 1
        if j - o >= 4 and j < len(d) and d[j] == 0:
            n = j + 1 - o
            n = (n + 3) & ~3                      # pad to a word with its NULs
            while o + n > len(d):
                n -= 4
            if all(d[k] == 0 for k in range(j, min(o + n, len(d)))):
                return n
        return 0

    def lines(self, start: int, count: int = 64) -> list[dict]:
        img = self.img
        a = max(start & ~3, img.base)
        out: list[dict] = []
        comments = {int(k, 16): v for k, v in self.annot.get("comments", {}).items()}
        while len(out) < count and a + 4 <= img.end:
            i = self._idx(a)
            c = self.cls[i]
            lab = self.labels.get(a)
            line = {"addr": a, "label": lab, "comment": comments.get(a),
                    "xrefs": len(self.xrefs.get(a, [])), "class": self._class_name(c)}
            w = img.word(a)
            if a in self.insn and c in (C_STATIC, C_TRACE, C_MCODE):
                ins = self.insn[a]
                line.update(kind="code", size=4, bytes=f"{w:08X}", text=self._insn_text(ins),
                            target=ins.target, flow="call" if ins.is_call else
                            "ret" if ins.is_return else None)
                if ins.kind == "swi":
                    line["comment"] = line["comment"] or self._swi_name(w & 0xFFFFFF)
                a += 4
            else:
                n = 0
                if c in (C_DATA, C_LIT, C_MDATA) and self.region_type.get(i) in (None, "text"):
                    n = self._text_run(a)
                if n and not any((a + k) in self.labels for k in range(4, n, 4)):
                    d = img.data[a - img.base:a - img.base + n]
                    line.update(kind="data", size=n, bytes=d[:8].hex().upper(),
                                text=_dcb_text(d), dtype="text")
                    a += n
                else:
                    line.update(kind="data", size=4, bytes=f"{w:08X}", text=f"DCD 0x{w:08X}",
                                dtype="literal" if c == C_LIT else "word")
                    nm = self.name_for(w) if w in self.labels else None
                    if nm:
                        line["text"] = f"DCD {nm}"
                    a += 4
            out.append(line)
        return out

    @staticmethod
    def _class_name(c):
        return {C_DATA: "data", C_STATIC: "static", C_TRACE: "trace", C_MCODE: "manual-code",
                C_MDATA: "manual-data", C_LIT: "literal"}[c]

    def _insn_text(self, ins: Insn) -> str:
        def lab(t):
            return self.labels.get(t)
        return ins.text(lab)

    @staticmethod
    def _swi_name(n):
        try:
            from .swinames import name
            return name(n)
        except Exception:
            return None

    def xrefs_to(self, addr: int) -> list[dict]:
        return [dict(x, label=self.name_for(x["from"])) for x in self.xrefs.get(addr & ~3, [])]

    def stats(self) -> dict:
        n = len(self.cls)
        code = sum(1 for c in self.cls if c in (C_STATIC, C_TRACE, C_MCODE))
        return {"words": n, "code_words": code, "static": self.cls.count(C_STATIC),
                "trace": self.cls.count(C_TRACE), "manual_code": self.cls.count(C_MCODE),
                "literal": self.cls.count(C_LIT), "labels": len(self.labels)}


def _dcb_text(d: bytes) -> str:
    parts: list[str] = []
    cur = ""
    for b in d:
        ch = chr(b)
        if b < 127 and ch in SAFE_CHARS:
            cur += ch
        else:
            if cur:
                parts.append(f'"{cur}"')
                cur = ""
            parts.append(f"0x{b:02X}" if b > 9 else str(b))
    if cur:
        parts.append(f'"{cur}"')
    return "DCB " + ", ".join(parts)


SAFE_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 .,:;!?()-_/=+*%#@<>'[]{}~^&")


# ------------------------------------------------------------------ export
ARMASM_MAX_LINE = 200          # armasm rejects longer source lines ("Line too long")


def armasm_rejects(w: int) -> bool:
    """True for encodings the kit's armasm refuses to assemble although they decode: they are exported
    as DCD. Found by assembling random decodable words with armasm (tests/test_disasm_armasm.py)."""
    rn, rd, rs, rm = (w >> 16) & 15, (w >> 12) & 15, (w >> 8) & 15, w & 15
    group = (w >> 26) & 3
    if (w & 0x0FC000F0) == 0x00000090:                    # MUL / MLA (Rd is bits 19-16)
        return rn == rm
    if group == 0:                                        # data processing
        return not w & (1 << 25) and bool(w & 0x10) and 15 in (rn, rs, rm)
    if group == 1:                                        # LDR / STR
        reg, pre, byte, wbit, load = (w >> 25) & 1, (w >> 24) & 1, (w >> 22) & 1, (w >> 21) & 1, (w >> 20) & 1
        writeback = wbit or not pre
        if not reg and not w & 0xFFF and (not (w >> 23) & 1 or (pre and wbit)):
            return True               # "#-0" and "[rn]!" assemble, but to a different encoding
        return bool((writeback and rn == 15) or
                    (load and writeback and rd == rn) or
                    (reg and (rm == 15 or (not pre and rm == rn))) or
                    (rd == 15 and rn == 15 and not reg and w & 3) or
                    (rd == 15 and (byte or (not pre and wbit))))
    if (w & 0x0E000000) == 0x08000000:                    # LDM ^ without pc: armasm then rejects the
        return bool(w & (1 << 22) and w & (1 << 20) and not w & 0x8000)    # next use of r8-r14
    return False


def _reserved_symbols() -> set[str]:
    names = {f"{p}{i}" for p, n in (("r", 16), ("a", 5), ("v", 9), ("f", 8), ("p", 16), ("c", 16))
             for i in range(n)}
    return names | {"sb", "sl", "fp", "ip", "sp", "lr", "pc", "cpsr", "spsr", "psr", "fpsr", "fpcr"}


_RESERVED = _reserved_symbols()


def _export_labels(labels: dict[int, str]) -> dict[int, str]:
    """Label names armasm accepts, one definition each: a symbol called `sb` or `sp` is a register
    name to the assembler, and two addresses may carry the same name."""
    out: dict[int, str] = {}
    used: set[str] = set()
    for addr, name in sorted(labels.items()):
        if not LABEL_RE.fullmatch(name) or name.lower() in _RESERVED or name.upper() in ("DCD", "DCB", "AREA", "END"):
            name = "sym_" + re.sub(r"[^A-Za-z0-9_]", "_", name)[:48]
        if name in used:
            name = f"{name}_{addr:08X}"
        used.add(name)
        out[addr] = name
    return out


def _fit(line: str, comment: str | None) -> str:
    """Append a comment without letting it break the line (newlines) or exceed armasm's limit."""
    if not comment:
        return line
    clean = "".join(c if " " <= c <= "~" else " " for c in comment)
    return f"{line}    ; {clean}"[:ARMASM_MAX_LINE]


def _dcb_lines(d: bytes, step: int = 32) -> list[str]:
    """DCB directives short enough for armasm (consecutive DCB lines are contiguous)."""
    return ["        " + _dcb_text(d[i:i + step]) for i in range(0, len(d), step)]

def export_armasm(an: Analysis, name: str | None = None) -> str:
    """Assemble-able armasm source for the whole image (byte-identical by construction)."""
    img = an.img
    lines = [f"; 3do-dev disassembly of {name or img.name}  base=0x{img.base:08X}  "
             f"size=0x{len(img.data):X}  sha1={img.sha1}",
             "        AREA    |disasm|, CODE, READWRITE"]
    # labels must be defined for any in-image target; add them on demand
    labels = dict(an.labels)

    def labeler(t):
        return labels.get(t) if img.contains(t) and t & 3 == 0 else None
    # first, ensure every in-image branch/literal target has a label
    for ins in an.insn.values():
        t = ins.target
        if t is not None and ins.target_kind in ("branch", "call", "literal") and img.contains(t) \
                and t & 3 == 0 and t not in labels:
            labels[t] = f"L_{t:08X}"
    labels = _export_labels(labels)
    comments = {int(k, 16): v for k, v in an.annot.get("comments", {}).items()}
    a = img.base
    resolve = {v: k for k, v in labels.items()}.get
    while a + 4 <= img.end:
        c = an.cls[an._idx(a)]
        if a in labels:
            lines.append(labels[a])
        cm = comments.get(a)
        w = img.word(a)
        if a in an.insn and c in (C_STATIC, C_TRACE, C_MCODE):
            ins = an.insn[a]
            txt = None
            try:
                cand = ins.text(labeler)
                if ins.kind != "undef" and ins.cond != "NV" and not armasm_rejects(w) and \
                        encode(cand, a, resolve) == w:
                    txt = cand
            except EncodeError:
                txt = None
            if txt is None:
                txt = f"DCD 0x{w:08X}"
                cm = (cm + "; " if cm else "") + f"{ins.mnem}" if ins.kind != "undef" else cm
            lines.append(_fit(f"        {txt}", cm))
            a += 4
            continue
        n = 0
        if c in (C_DATA, C_LIT, C_MDATA) and an.region_type.get(an._idx(a)) in (None, "text"):
            n = an._text_run(a)
            if n and any((a + k) in labels for k in range(4, n, 4)):
                n = 0
        if n:
            lines.extend(_dcb_lines(img.data[a - img.base:a - img.base + n]))
            a += n
            continue
        nm = labels.get(w) if (w in labels and w != a) else None
        lines.append(_fit(f"        DCD     0x{w:08X}" + (f"    ; = {nm}" if nm else ""), cm))
        a += 4
    tail = img.data[(img.end - img.base) & ~3:]
    if len(img.data) % 4:
        tail = img.data[len(img.data) & ~3:]
        lines.extend(_dcb_lines(tail))
    lines.append("        END")
    return "\n".join(lines) + "\n"


def assemble_export(text: str, base: int = 0) -> bytes:
    """Minimal assembler for :func:`export_armasm` output (used by the round-trip test)."""
    items: list[tuple[str, int, str]] = []        # (kind, addr, payload)
    labels: dict[str, int] = {}
    addr = base
    for raw in text.splitlines():
        line = raw.split(";")[0].rstrip() if '"' not in raw else _strip_comment(raw)
        if not line.strip():
            continue
        if not line[0].isspace():
            labels[line.strip()] = addr
            continue
        s = line.strip()
        up = s.upper()
        if up.startswith("AREA") or up == "END":
            continue
        if up.startswith("DCD"):
            items.append(("dcd", addr, s[3:].strip()))
            addr += 4
        elif up.startswith("DCB"):
            data = _parse_dcb(s[3:].strip())
            items.append(("dcb", addr, data))
            addr += len(data)
        else:
            items.append(("ins", addr, s))
            addr += 4
    out = bytearray()
    for kind, a, p in items:
        if kind == "dcb":
            out += p
        elif kind == "dcd":
            v = labels[p] if p in labels else int(p, 0)
            out += struct.pack(">I", v & M32)
        else:
            out += struct.pack(">I", encode(p, a, labels.get))
    return bytes(out)


def _strip_comment(line: str) -> str:
    q = False
    for i, ch in enumerate(line):
        if ch == '"':
            q = not q
        elif ch == ";" and not q:
            return line[:i].rstrip()
    return line.rstrip()


def _parse_dcb(s: str) -> bytes:
    out = bytearray()
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == '"':
            j = s.index('"', i + 1)
            out += s[i + 1:j].encode("latin-1")
            i = j + 1
        elif ch in ", ":
            i += 1
        else:
            j = i
            while j < len(s) and s[j] not in ", ":
                j += 1
            out.append(int(s[i:j], 0))
            i = j
    return bytes(out)


# ------------------------------------------------------------- coverage / service
def cov_path(name: str) -> Path:
    return _root() / "build" / "disasm" / f"{check_name(name)}.cov.json"


def load_coverage(name: str) -> set[int]:
    try:
        return {int(a) for a in json.loads(cov_path(name).read_text()).get("pcs", [])}
    except (OSError, ValueError):
        return set()


def save_coverage(name: str, pcs, mode: str = "sampled") -> int:
    with _lock:
        have = load_coverage(name) | {int(p) & ~3 for p in pcs}
        p = cov_path(name)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(f".tmp{os.getpid()}")
        tmp.write_text(json.dumps({"mode": mode, "pcs": sorted(have)}))
        os.replace(tmp, p)
        return len(have)


def clear_coverage(name: str):
    try:
        cov_path(name).unlink()
    except OSError:
        pass


_cache: dict[tuple, Analysis] = {}


def _mtime(p: Path) -> float:
    try:
        return p.stat().st_mtime
    except OSError:
        return 0.0


def get_analysis(project: str | None = None, file: str | None = None, load: int = 0,
                 use_trace: bool = True) -> tuple[Analysis, list[str]]:
    """Cached analysis of a project image or a repo file, with annotations and coverage."""
    if bool(project) == bool(file):
        raise DisasmError("give exactly one of project= or file=")
    if project:
        check_name(project)
        pdir = _root() / "projects" / project
        key = (project, _mtime(pdir / "build" / "disc" / "LaunchMe"), _mtime(pdir / "build" / f"{project}.sym"))
        img_loader = lambda: load_project(project)           # noqa: E731
    else:
        p = Path(file)
        if p.is_absolute() or any(part.startswith(".") for part in p.parts):     # also refuses '..'
            raise DisasmError("file must be a repository-relative path without '..' or hidden parts")
        p = _root() / p
        key = (str(p), load, _mtime(p))
        img_loader = lambda: load_file(p, load)               # noqa: E731
    name = project or re.sub(r"[^A-Za-z0-9_-]", "_", Path(file).stem)
    key += (_mtime(annotation_path(name)), _mtime(cov_path(name)) if use_trace else 0)
    with _lock:
        hit = _cache.get(key)
    img = None
    if hit is None:
        img = img_loader()
        annot, warns = load_annotations(name, img.sha1)
        an = Analysis(img, load_coverage(name) if use_trace else None, annot)
        an.name, an.warnings = name, warns
        with _lock:
            for k in [k for k in _cache if k[0] == key[0]]:
                del _cache[k]
            _cache[key] = an
        hit = an
    return hit, hit.warnings


# ---------------------------------------------------- shared REST / MCP operations
def _addr(v, default=0) -> int:
    if v in (None, ""):
        return default
    try:
        return int(str(v), 0) & M32
    except ValueError:
        raise DisasmError(f"bad address {v!r}")


def api_range(project=None, file=None, load=0, addr=None, count=64, use_trace=True) -> dict:
    an, warns = get_analysis(project, file, _addr(load), use_trace)
    count = max(1, min(int(count), 2000))
    start = an.img.base
    if addr in (None, ""):
        pass
    elif addr == "entry" and an.img.entry is not None:
        start = an.img.entry
    elif isinstance(addr, str) and not re.match(r"^(0x)?[0-9A-Fa-f]+$", addr):
        rev = {v: k for k, v in an.labels.items()}
        if addr in an.img.symbols:
            start = an.img.symbols[addr]
        elif addr in rev:
            start = rev[addr]
        else:
            raise DisasmError(f"unknown label {addr!r}")
    else:
        start = _addr(addr, an.img.base)
    return {"name": an.name, "source": an.img.source, "base": an.img.base, "end": an.img.end,
            "entry": an.img.entry, "sha1": an.img.sha1, "warnings": warns, "stats": an.stats(),
            "lines": an.lines(start, count)}


def api_xrefs(project=None, file=None, load=0, addr=None) -> dict:
    an, _ = get_analysis(project, file, _addr(load))
    a = _addr(addr)
    return {"addr": a, "label": an.name_for(a), "xrefs": an.xrefs_to(a)}


def api_annotate(project: str, addr=None, label=None, comment=None, region=None,
                 remove_region=None) -> dict:
    an, _ = get_analysis(project)
    kw: dict = {}
    if label is not None:
        kw["label"] = (_addr(addr), label or None)
    if comment is not None:
        kw["comment"] = (_addr(addr), comment or None)
    if region is not None:
        if not isinstance(region, dict):
            raise DisasmError("region must be an object with start, end and type")
        kw["region"] = {"start": _addr(region.get("start")), "end": _addr(region.get("end")),
                        "type": region.get("type")}
    if remove_region is not None:
        kw["remove_region"] = _addr(remove_region)
    if not kw:
        raise DisasmError("nothing to change")
    d = update_annotations(project, an.img.sha1, **kw)
    return {"labels": len(d["labels"]), "comments": len(d["comments"]), "regions": d["regions"]}


def api_export(project=None, file=None, load=0) -> dict:
    an, _ = get_analysis(project, file, _addr(load))
    text = export_armasm(an, an.name)
    return {"name": an.name, "text": text, "bytes": len(an.img.data),
            "roundtrip_ok": assemble_export(text, an.img.base) == an.img.data}


def api_coverage(project: str, action: str = "status") -> dict:
    check_name(project)
    if action == "clear":
        clear_coverage(project)
    elif action != "status":
        raise DisasmError("action must be status or clear (capture needs a live session: emu_cmd coverage)")
    return {"project": project, "pcs": len(load_coverage(project)), "mode": "sampled"}
