# Ridge Runner: walkthrough

Hover-bike racing over generated hills. The walkthrough throttles, steers and boosts, then lets the autopilot race and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough ridge_runner --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build ridge_runner`. It has not yet been run in the emulator.

## Goal

Finish in the first three against three rivals to go on to the next of six tracks, without running out of time.

## Controls

| Pad | Action |
|---|---|
| D-pad left/right | steer; on the title, the track |
| D-pad up/down | throttle / brake; on the title, the track |
| A | boost; start |
| P | start on the title, pause in play |
| B | autopilot on/off |
| C | help pages |
| L | back to the title |
| X | quit to the menu |

## How it plays

Pass between each gate's pylons: a gate adds time to the clock and a miss takes 3 seconds off. Off the track the rough ground slows you. Crests throw you into the air, where you cannot steer much. The yellow bar is boost energy. Each track is twistier and hillier than the last.

## Scoring

- Gate: 100.
- Finish: 3000, 2000 or 1000 for 1st, 2nd or 3rd, plus 10 for each second left.

## Tips

Line up for gates before cresting a hill, stay on the track and keep boost for straights.

## Secrets

None documented.

## Differences from the Amiga original

The game's sources are the Amiga ones, changed only where the Norcroft C89 compiler or the 3DO needs it. The pad stands in for the Amiga's keys and joystick, and the help pages and "press fire" text name the pad's buttons. A few declarations and initialisers were changed for C89. It draws about 7-9 frames a second under the emulator, so steering takes some getting used to.

## Screenshots

These pictures come from the automated tests, not from this script.

![Ridge Runner: title](screenshots/title.png)

![Ridge Runner: playing](screenshots/playing.png)
