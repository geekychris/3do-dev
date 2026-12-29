# Drone Courier: walkthrough

Deliver parcels across a city of towers by drone. The walkthrough climbs, turns and flies by hand, then lets the autopilot collect a parcel and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough drone_courier --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build drone_courier`. It has not yet been run in the emulator.

## Goal

Deliver the parcels of each of five days. Three failed jobs end the game, as does a flat battery.

## Controls

| Pad | Action |
|---|---|
| D-pad up/down | forward / back; on the title, the start day |
| D-pad left/right | turn |
| A | climb (let go and the drone sinks); start |
| P | start on the title, pause in play |
| B | autopilot on/off |
| C | help pages |
| L | back to the title |
| X | quit to the menu |

## How it plays

Collect each parcel from the depot's blue pad and land it on the customer's green pad; an arrow and a beacon show the way. Touch down gently. Fragile (red) parcels break if you land hard or knock a tower. The battery drains, faster while climbing, and fills at the depot. There is wind from day 2.

## Scoring

- Delivery: 200 plus 5 for each second left, plus 150 if fragile.
- Day completed: 500 times the day number.

## Tips

Climb above the towers before crossing them, ease off early for the landing and keep an eye on the battery.

## Secrets

None documented.

## Differences from the Amiga original

The game's sources are the Amiga ones, changed only where the Norcroft C89 compiler or the 3DO needs it. The pad stands in for the Amiga's keys and joystick, and the help pages and "press fire" text name the pad's buttons. One initialiser was rewritten. It draws about 16-17 frames a second under the emulator, with the classic Amiga's view range.

## Screenshots

These pictures come from the automated tests, not from this script.

![Drone Courier: title](screenshots/title.png)

![Drone Courier: playing](screenshots/playing.png)
