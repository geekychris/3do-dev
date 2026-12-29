# Marble Tilt: walkthrough

Tilt a floating maze board to roll a marble to the exit. The walkthrough starts a game, tilts the board two ways, lets the autopilot roll and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough marble_tilt --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build marble_tilt`. It has not yet been run in the emulator.

## Goal

Roll the marble to the green exit before the clock runs out, through all eight levels.

## Controls

| Pad | Action |
|---|---|
| D-pad | tilt the board (up rolls the marble away); on the title it picks the start level |
| A | start |
| P | start on the title, pause in play |
| B | autopilot on/off |
| C | help pages |
| L | back to the title |
| X | quit to the menu |

## How it plays

The marble keeps rolling, so tilt back to slow it. A gauge at the top right shows the tilt. Holes drop you back to the last checkpoint (blue) and cost 3 seconds. Red posts are bumpers that kick the marble, red blocks are gates that stay open for 3 seconds and shut for 3, and tan sand drags.

## Scoring

Each level finished scores 100 times the level number plus 10 for each second left. The time allowed is 50 seconds plus 10 for each level number.

## Tips

Tilt back early to brake. Wait at a shut gate rather than bouncing off it, and pass checkpoints so a fall loses less ground.

## Secrets

None documented.

## Differences from the Amiga original

The game's sources are the Amiga ones, changed only where the Norcroft C89 compiler or the 3DO needs it. The pad stands in for the Amiga's keys and joystick, and the help pages and "press fire" text name the pad's buttons. One run-time array initialiser in the state hash was rewritten. It draws about 10-11 frames a second under the emulator, while the simulation keeps its 25 steps a second.

## Screenshots

These pictures come from the automated tests, not from this script.

![Marble Tilt: title](screenshots/title.png)

![Marble Tilt: playing](screenshots/playing.png)
