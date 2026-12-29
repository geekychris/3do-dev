# Canyon Rail: walkthrough

A rail shooter down a winding canyon. The walkthrough moves the sight and fires, then lets the autopilot shoot and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough canyon_rail --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build canyon_rail`. It has not yet been run in the emulator.

## Goal

Survive three stages, each ending with a guardian whose four nodes you must shoot out.

## Controls

| Pad | Action |
|---|---|
| D-pad | move the sight; on the title, up/down picks the stage |
| A | fire (held: five shots a second); start |
| P | start on the title, pause in play |
| B | autopilot on/off |
| C | help pages |
| L | back to the title |
| X | quit to the menu |

## How it plays

The ride is on rails: you only aim and fire. Turrets on the walls take two hits, drones swoop across and take one. Shoot their bolts down or your shield takes them. Shooting a pod restores 25 shield.

## Scoring

Turret 100, drone 150, bolt 25, pod 50, guardian node 500, and 2000 times the stage for the guardian. Hits in a row build a multiplier up to x8 (the 2000 guardian bonus is not multiplied in the code). A miss or a hit taken resets it.

## Tips

Fire in aimed bursts, not all the time, to keep the multiplier. Shoot bolts first when the shield is low.

## Secrets

None documented.

## Differences from the Amiga original

The game's sources are the Amiga ones, changed only where the Norcroft C89 compiler or the 3DO needs it. The pad stands in for the Amiga's keys and joystick, and the help pages and "press fire" text name the pad's buttons. A few initialisers were rewritten and one function renamed. It draws about 15 frames a second under the emulator, while the ride keeps its speed; the sky's gradient is drawn as a cel behind the frame.

## Screenshots

These pictures come from the automated tests, not from this script.

![Canyon Rail: title](screenshots/title.png)

![Canyon Rail: playing](screenshots/playing.png)
