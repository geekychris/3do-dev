# Disassembler

Whole-memory ARM listing for built projects, in the DevBench (`/disasm`), REST, MCP and the session.
Adapted from the c64_dev disassembler; ARM60 (ARMv3, 32-bit ARM state, big-endian) instead of 6502.

## Sources

| source | how |
|---|---|
| project | `projects/<p>/build/disc/LaunchMe` (AIF, address 0 = load base) plus `build/<p>.sym` |
| file | `file=<repo path>&load=0x...` (AIF, binary or RAM dump; repo-relative path: no absolute, `..` or hidden parts; 8 MiB max) |
| live | session command `disasm_range` reads guest DRAM (2 MiB) from a running session; the program's symbols, pc and lr are the roots (the debugger page's pc panel instead decodes linearly, `disasm`) |

## Code / data split

Precedence, highest first: **manual regions** (annotations) > **trace** (executed PCs from
`coverage`) > **static** recursive descent (AIF entry, `.sym` symbols, `B`/`BL` targets; `MOV lr, pc`
followed by a PC write counts as a call) > data. Words loaded with `LDR rd, [pc, #n]` are literal
pools; printable runs (4+ chars and a NUL) are `DCB` text. Static roots taken from `.sym` are
discarded when they run into undefined instructions.

Coverage is **sampled** (PC profile, see `emu_profile`); it proves code, never data. Capture with the
session command `coverage action=capture frames=600 project=<p>` (MCP `disasm_coverage`), stored in
`build/disasm/<p>.cov.json`.

## Names and cross references

Label precedence: annotation > `.sym` symbol > auto `L_xxxxxxxx`. Xrefs: `bl`, `b`, `ldr`
(literal pool), `adr` (`ADD rd, pc, #n`) and `ptr` (data words holding a known entry address).
`SWI` lines carry the Portfolio call name (from `swinames`).

## Annotations

`projects/<p>/disasm.json` (`build/disasm/<name>.json` for non-projects):

```json
{"version": 1, "image_sha1": "...", "labels": {"0x00000080": "main"},
 "comments": {"0x00000080": "entry"}, "regions": [{"start": 4096, "end": 4160, "type": "data"}]}
```

Writes are read-modify-write under a lock with an atomic replace; keys are sorted, unknown keys
survive. A file with a newer `version` is read-only; an `image_sha1` mismatch only warns (annotations
are not re-anchored after a rebuild). Labels match `[A-Za-z_][A-Za-z0-9_]*` and may not be registers.

## Export and round trip

`disasm_export` / `/api/disasm/export` / the page's *Export armasm* button write Norcroft armasm
source (`AREA`, labels at column 0, `DCD`, `DCB`). `tdo.armdec.encode` is the exact inverse of the
decoder; an instruction is written as text **only if re-encoding gives the same word**, otherwise as
`DCD 0x........` with the mnemonic in a comment (coprocessor words, odd encodings, non-canonical
immediates, branches leaving the image). Encodings the kit's `armasm` refuses (unpredictable register
combinations, `#-0` offsets) are `DCD` too, register-named symbols such as `sb` become `sym_sb`, and long
strings are split over several `DCB` lines. `roundtrip_ok` in the response is a check by
`assemble_export()`, the kit's own host re-assembler; the check with the real `armasm` + `armlink` is
`tools/tdo/tests/test_disasm_armasm.py` (run by `./3do selftest`; it covers every built project).

Tests: `tools/tdo/tests/unit/test_armdec.py`, `test_disasm*.py` (host, run in Jenkins).

## REST / MCP

`GET /api/disasm/range?project=&addr=entry|0x..|label&count=`, `/xrefs?project=&addr=`,
`POST /annotate {project, addr, label|comment|region}`, `/export?project=`, `/coverage?project=&action=status|clear`.
MCP: `disasm_range`, `disasm_xrefs`, `disasm_annotate`, `disasm_export`, `disasm_coverage`.

## Limits

ARM state only (no Thumb); no re-anchoring after rebuilds; DSP (Sherry) code is not disassembled.
