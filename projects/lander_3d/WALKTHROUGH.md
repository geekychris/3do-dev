# Lander 3D: walkthrough

Land on generated terrain. The walkthrough watches the demo, starts a flight, tries pitch, roll and thrust, sets a steady throttle and quits without attempting a landing.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough lander_3d --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build lander_3d`. It has not yet been run in the emulator.

## Goal

Touch down on a pad with every leg, slowly, without sliding and nearly level. You have three ships.

## Controls

| Pad | Action |
|---|---|
| D-pad up/down | pitch (tip forward / back) |
| D-pad left/right | roll; on the title, the world |
| A | full thrust; start |
| B / C | steady throttle up / down |
| P | start on the title, pause in play |
| L | back to the title |
| R | help pages |
| X | quit to the menu |

## How it plays

Choose the Moon, Mars, an asteroid or a tour of all three. The engine pushes along the lander's own up, so tip it to move sideways, level it to stop, and keep enough thrust on against gravity. The arrow at the top points to the nearest pad and the shadow shows your height. Mars has wind; the asteroid needs a delicate touch.

## Scoring

On a pad: (100 + softness bonus + fuel bonus, up to 150) times the pad's value: green x1, yellow x2, magenta x5. A safe landing off a pad scores 25. Anything else loses a ship.

## Tips

Set a steady throttle to take some of the load off the A button, correct early and watch the green V/S, H/S and tilt readings before touching down.

## Secrets

None documented.

## Differences from the Amiga original

The game's sources are the Amiga ones, changed only where the Norcroft C89 compiler or the 3DO needs it. The pad stands in for the Amiga's keys and joystick, and the help pages and "press fire" text name the pad's buttons. A 64-bit sum was rewritten exactly and the autopilot's fuel check runs in smaller slices. It draws only about 4-5 frames a second under the emulator, so although the flight keeps its real speed it is a hard game on the 3DO.

## Screenshots

These pictures come from the automated tests, not from this script.

![Lander 3D: title](screenshots/title.png)

![Lander 3D: playing](screenshots/playing.png)
