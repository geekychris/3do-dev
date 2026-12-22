# Debugger

Source-level debugger for the DevBench (`/debug`), REST (`/api/cmd/...`), MCP and `./3do ctl`.
Adapted from the c64_dev debugger design (c64_dev PR #6): host-side logic on top of the patched, deterministic
Opera core; ARM60 / Norcroft / DWARF 2 instead of 6502 / cc65.

Start a session (`emu_boot("dbtest")`, or `./3do run dbtest`) and open `http://127.0.0.1:3330/debug`.
`projects/dbtest` is the small test program (recursive `fact()`, a per-frame global counter, a struct array,
an assembly leaf `dbt_mix` in `src/asm.s`).

## What it does

| feature | command (REST/MCP `emu_*`) | notes |
|---|---|---|
| run / pause / step | `run`, `continue`, `halt`, `stepi` | the page's Run is `run` (free-run until a stop) |
| step over | `step_over` | `BL`, or `MOV lr,pc` + PC write, runs to the return address; recursion-safe (stack pointer check) |
| step out | `step_out` | return address from the call stack; recursion-safe |
| next source line | `step_line mode=over\|into` | needs DWARF; lands only on a different line |
| run to cursor | `run_to addr=` or `file=,line=` | temporary breakpoint |
| line breakpoints | `break_line file,line[,cond]` | line -> address from `.debug_line` |
| conditional breakpoints | `break_if addr,cond`; `break_line ...cond` | condition is host-evaluated at the stop; false resumes silently, however the CPU was started (`run`, `continue`, `step`, `press`) |
| watchpoints | `watch` (existing), `watch_ex addr,length,mode,value` | write/read/access, optional value filter |
| watch expressions | `watch_expr expr`, `eval expr` | re-evaluated in every `debug_state` |
| state in one call | `debug_state` | registers, source position, call stack, stack words, watches, breakpoints |
| source | `source_view file,line` | files are read only from inside the repo (project, `sdk/`) |
| hardware | `hw_inspect chip=madam\|clio\|timers\|irq\|vdl` | raw words + set bits |
| reverse | `rewind_enable`, `rewind_run`, `rewind unit=frame\|insn`, `rewind_status` | see below |

Expressions (`tdo/expr.py`, no `eval`): numbers, `r0..r15 sp lr pc cpsr`, flags `fn fz fc fv`, symbols
(a symbol is its **address**: write `*dbt_counter` for the value of a global), `byte() half() word()`, unary `*` (word read), `+ - * / % << >> & | ^ ~ ! == != < > <= >= && ||`.

## Access rules

The DevBench refuses (403) requests whose `Host` is not `localhost`, `127.0.0.1`, `::1` or the `--host` name
(with `--host 0.0.0.0`: any IP address, no DNS names), and writes whose `Origin` is not the DevBench itself.
The commands above that change state (`step_over`, `step_out`, `step_line`, `run_to`, `break_line`, `break_if`,
`watch_ex`, `watch_expr`, `coverage`, `rewind_enable`, `rewind_run`, `rewind`) need `POST`; `GET` gets 405.
`source_view` without `file` or `pc` shows the line of the current pc.

## Source info

`build/<p>.elf` carries DWARF (the AIF is `-nodebug`) and is linked so that addresses equal `.sym` offsets;
runtime address = load base + ELF address. `tdo/dwarfline.py` is a stdlib parser for `.debug_line`
and `.debug_info` (functions, globals with a fixed address) that tolerates the DW_FORM quirks `elffix.py`
documents, and Norcroft's `DW_FORM_indirect` (the real form precedes the value). Without DWARF the page falls back to the disassembly at the pc. C and assembly both have source view and line stepping
(`armcc -g`, `armasm -g`; see `sdk/project.mk`).

## Call stack

Best effort (APCS, no frame pointers): pc, `lr`, then every stack word that points into the program and sits
right after a `BL` (or a `MOV lr,pc; MOV pc,rX` pair). Each frame carries `confidence` (`exact`, `likely`,
`guess`). Locals are not shown; globals and registers are (expressions).

## Reverse stepping

`rewind_enable` (the page's *Record*) records a zlib-compressed `retro_serialize` snapshot every N frames
(default 5), bounded by count and `TDO_REWIND_MB` (default 128), together with the joypad buttons of every
frame. Every way of advancing is recorded. Snapshots exist only at frame boundaries (the core refuses to
serialize while halted mid-frame), so after enabling, at least one frame must complete before you can go back.
`rewind unit=frame` loads the nearest earlier snapshot, replays forward (the core is deterministic) and leaves
the CPU halted at that frame boundary; `unit=insn` halts that many executed instructions before the current
one, using the harness instruction counter. There is no reverse-continue. Memory/register writes, loading a
state, reset, a core option change and mouse/analog/lightgun input clear the history.

## Hardware inspectors

`hw_inspect` reads MADAM (`0x03300000`), CLIO (`0x03400000`), the 16 timers and the IRQ words through the
harness' side-effect-free `tdo_hw_peek`, and `chip=vdl` walks the display list the video processor is using.
Only registers the Opera core models are named; output is raw words with set-bit lists. On a core built
before harness v4 the command answers `available: false` (rebuild with `./scripts/build-emulator.sh`).
Task, item, graphics and audio views stay in the OS tab (`os_inspect`).

## Limits (honest list)

- Code coverage is still sampled; there is no exact-coverage hook in the core.
- No Thumb, no DSP (Sherry) debugging, no per-cycle stepping, no reverse-continue, no DWARF locals.
- Very hot conditional breakpoints are slow.
- A symbol in an expression has no type: it is the address, `*sym` reads one word.

## Tests

Host (Jenkins, `tools/tdo/tests/unit`): `test_expr`, `test_callstack`, `test_debugger_logic` (a tiny ARM
interpreter, `fakecpu.py`), `test_rewind`, `test_hwinspect`, `test_dwarfline` (synthetic ELF builder),
`test_control_debug_cmds`, `test_mcp_surface`, `test_devbench_routes` (skips without starlette).
Emulator/UI (CI only, need Docker + BIOS + core): `tools/tdo/tests/emu/test_debugger_dbtest.py`,
`tools/tdo/tests/ui/test_debugger_ui.py`.

## Diagnosing missing source lines

`debug_state` returns `source_error` when no DWARF could be read; the `debug_info` command (MCP `emu_debug_info`) reports parse errors, function/line counts and the line resolved for the current pc. It is read-only and takes no arguments.
