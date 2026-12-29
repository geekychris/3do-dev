# Stack Tower: walkthrough

Falling blocks on the outside of a round tower. The walkthrough turns, rotates, holds and hard-drops pieces, then quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough stack_tower --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build stack_tower`. It has not yet been run in the emulator.

## Goal

Fill whole rings of the 16-column tower to clear them. In Dig mode, clear the 10 rings of rubble.

## Controls

| Pad | Action |
|---|---|
| D-pad left/right | turn the tower; on the title, the mode |
| D-pad up | rotate clockwise; on the title, up/down picks the start level |
| D-pad down | soft drop |
| A | hard drop; start |
| B | rotate anticlockwise |
| C | hold |
| P | start on the title, pause in play |
| L | ghost piece on/off |
| R | help pages |
| X | quit to the menu |

## How it plays

There are no side walls: left and right turn the tower under the piece. A ring clears only when the back of the tower is full too; the map shows the whole tower unrolled. Marathon gets faster every 10 rings, Rising pushes rubble up from below and Dig asks you to clear the rubble. The title shows a demo playing.

## Scoring

- Rings cleared at once: 100, 300, 600, 1000, 1500 or 2100 (one to six), times the level.
- Combo (clears in a row): 50 times the combo count times the level.
- Hard drop: 2 a row. Soft drop: 1 a row.

## Tips

Check the map for gaps at the back before stacking higher. Use hold to save an awkward piece for later, and press each button for about a tenth of a second so it registers.

## Secrets

None documented.

## Differences from the Amiga original

The game's sources are the Amiga ones, changed only where the Norcroft C89 compiler or the 3DO needs it. The pad stands in for the Amiga's keys and joystick, and the help pages and "press fire" text name the pad's buttons. Some 64-bit and modulo arithmetic was rewritten with the same results. It draws only about 5-6 frames a second under the emulator, while gravity and the rising rubble keep their real pace.

## Screenshots

These pictures come from the automated tests, not from this script.

![Stack Tower: title](screenshots/title.png)

![Stack Tower: playing](screenshots/playing.png)
