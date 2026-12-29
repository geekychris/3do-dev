# Orbit Docking: walkthrough

Dock with a spinning space station. The walkthrough tries the thrusters and roll, then lets the autopilot dock and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough orbit_docking --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build orbit_docking`. It has not yet been run in the emulator.

## Goal

Dock with the slot in the station's hub at each of six stations. Three crashes end the game.

## Controls

| Pad | Action |
|---|---|
| D-pad | move across; on the title, up/down picks the level |
| A | forward (in); start |
| C | back (out) |
| L / R | roll left / right |
| B | autopilot on/off |
| P | start on the title, pause in play |
| X | quit to the menu |

## How it plays

Come in along the axis (shown in the box at the top right), roll to match the station's spin, and be slow at contact (under 1.6). The dial shows the slot's roll; green is good. There is no friction: a push lasts until you push back, and fuel is limited. From station 4 debris drifts across.

## Scoring

A docking scores 1000 plus 500 times the station number, plus 2 for each unit of fuel left, less 2 for each second taken, with a minimum of 500.

## Tips

Use short taps and cancel each push with the opposite one. Line up and match the spin well before closing in.

## Secrets

None documented.

## Differences from the Amiga original

The game's sources are the Amiga ones, changed only where the Norcroft C89 compiler or the 3DO needs it. The pad stands in for the Amiga's keys and joystick, and the help pages and "press fire" text name the pad's buttons. The pad has no button left for the help pages or Esc, so there is no way to open the help or return to the title from a run; X goes back to the menu. Some 64-bit arithmetic was rewritten. It draws about 12-13 frames a second under the emulator.

## Screenshots

These pictures come from the automated tests, not from this script.

![Orbit Docking: title](screenshots/title.png)

![Orbit Docking: playing](screenshots/playing.png)
