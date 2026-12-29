# Tank Duel: walkthrough

A tank fight in a walled arena, seen from the turret, with a radar. The walkthrough turns, drives and fires, then lets the autopilot fight and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough tank_duel --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build tank_duel`. It has not yet been run in the emulator.

## Goal

Destroy every enemy tank in the arena, through eight rounds.

## Controls

| Pad | Action |
|---|---|
| D-pad up/down | drive forward / back; on the title, the start round |
| D-pad left/right | turn |
| A | fire; start |
| P | start on the title, pause in play |
| B | autopilot on/off |
| C | help pages |
| L | back to the title |
| X | quit to the menu |

## How it plays

Shells bounce once off the walls, so you can bank a shot round cover, and crates break. Scouts are quick, circle and snipe. Mortars lob shells where you are, so get out of the red ring. Bulwarks are shielded in front and turn slowly. You get 30 armour back between rounds. On the radar, ahead is up.

## Scoring

- Scout 100, mortar 200, bulwark 300, crate 20.
- Round cleared: 500 times the round number, plus 5 for each point of armour left.

## Tips

Get round to a bulwark's side, keep moving under mortar fire and save armour for the round bonus.

## Secrets

None documented.

## Differences from the Amiga original

The game's sources are the Amiga ones, changed only where the Norcroft C89 compiler or the 3DO needs it. The pad stands in for the Amiga's keys and joystick, and the help pages and "press fire" text name the pad's buttons. Run-time array initialisers in two functions were rewritten. It draws about 13 frames a second under the emulator, while the fight keeps its 25 steps a second.

## Screenshots

These pictures come from the automated tests, not from this script.

![Tank Duel: title](screenshots/title.png)

![Tank Duel: playing](screenshots/playing.png)
