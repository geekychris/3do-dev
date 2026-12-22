"""Round trip of the disassembler export through the kit's real armasm + armlink.

    .venv/bin/python tools/tdo/tests/test_disasm_armasm.py

Assembles (a) a synthetic image holding every case armasm is known to refuse and (b) every built
project, and compares the linked bytes with the image. Skips (exit 0, prints SKIP) without a
runnable armasm/armlink: on PATH, or in third_party/3do-devkit (x86_64 Linux).
"""
import random
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "tdo" / "src"))

from tdo import armdec, disasm  # noqa: E402


def find_tool(name):
    for exe in (shutil.which(name), str(ROOT / "third_party/3do-devkit/bin/compiler/linux" / name)):
        if not exe:
            continue
        try:
            out = subprocess.run([exe], capture_output=True, text=True, timeout=60)
        except OSError:
            continue
        if "ARM" in out.stdout + out.stderr:
            return exe
    return None


def reassemble(asm_exe, link_exe, text):
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "a.s").write_text(text)
        for cmd in ([asm_exe, "-bigend", "a.s", "-o", "a.o"], [link_exe, "-bin", "-ro-base", "0", "-o", "a.bin", "a.o"]):
            r = subprocess.run(cmd, cwd=d, capture_output=True, text=True, timeout=300)
            if r.returncode:
                raise RuntimeError((r.stdout + r.stderr)[:600])
        return (Path(d) / "a.bin").read_bytes()


def synthetic(seed=1, count=20000):
    """Random decodable words (register fields biased to collide), long strings, register-named symbols."""
    rng = random.Random(seed)
    words = [0x00000790, 0x0000FF5C, 0x10000097, 0xE79F000F, 0xE51F4000, 0xE8D00007, 0xE5AE0000]
    while len(words) < count:
        w = rng.getrandbits(32)
        if rng.random() < .5:
            for shift in (0, 8, 12, 16):
                if rng.random() < .5:
                    w = (w & ~(15 << shift)) | (rng.choice([0, 0, 1, 15, 15]) << shift)
        if armdec.decode(w, 4 * len(words)).kind != "undef":
            words.append(w)
    data = b"".join(struct.pack(">I", w) for w in words)
    text_at = len(data)
    data += (b"A long string, " * 40 + b"\0" * 8)[:608]
    img = disasm.Image("synthetic", 0, data, symbols={"sb": 0, "sp": 4, "lr": 8, "dup": 12})
    annot = {"labels": {"0x00000010": "dup"}, "comments": {"0x00000000": "x" * 400 + "\nEND", f"0x{text_at:08X}": "s"},
             "regions": [{"start": 0, "end": text_at, "type": "code"}]}
    return disasm.Analysis(img, annot=annot)


def main():
    asm_exe, link_exe = find_tool("armasm"), find_tool("armlink")
    if not (asm_exe and link_exe):
        print("SKIP: no runnable armasm/armlink (run ./setup.sh on x86_64, or put them on PATH)")
        return 0
    cases = [("synthetic", synthetic())]
    for launch in sorted(ROOT.glob("projects/*/build/disc/LaunchMe")):
        name = launch.parents[2].name
        cases.append((name, disasm.get_analysis(project=name)[0]))
    bad = 0
    for name, an in cases:
        try:
            ok = reassemble(asm_exe, link_exe, disasm.export_armasm(an, name)) == an.img.data
            detail = "" if ok else "bytes differ"
        except RuntimeError as e:
            ok, detail = False, str(e)
        print(f"  {'PASS' if ok else 'FAIL'} {name}" + (f"  ({detail})" if detail else ""))
        bad += not ok
    print(f"{'FAIL' if bad else 'PASS'}: armasm round trip, {len(cases) - bad}/{len(cases)} images")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
