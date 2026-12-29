# Harbour Crane: walkthrough

Load a rolling ship with a gantry crane. The walkthrough runs the trolley and winch by hand, then lets the autopilot load a container and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough harbour_crane --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build harbour_crane`. It has not yet been run in the emulator.

## Goal

Lift each container off the quay and land it on the ship, before the time runs out, through eight levels.

## Controls

| Pad | Action |
|---|---|
| D-pad left/right | move the trolley |
| D-pad up/down | winch in / out; on the title, the start level |
| A | grab / let go; start |
| P | start on the title, pause in play |
| B | autopilot on/off |
| C | help pages |
| L | back to the title |
| X | quit to the menu |

## How it plays

The load swings like a pendulum, pushed by the trolley's starts and stops and by the wind. Land containers square in a slot, up to four high; long ones need two stacks of the same height. Heavy boxes on one side list the ship and high stacks make her roll more; too far and she capsizes. Green boxes weigh 1 t, blue 2 t, orange 3 t and red 4 t. Losing three containers ends the game.

## Scoring

- A container landed: 50 times its weight.
- Dented (dropped from too high): -40. Knocked while swinging hard: -20.
- Lost: -100.
- Level finished: 2 for each second left, and 200 for sending the ship off on an even keel.

## Tips

Start and stop the trolley smoothly, let the swing die before landing and let go low. Balance the heavy boxes across the deck.

## Secrets

None documented.

## Differences from the Amiga original

The game's sources are the Amiga ones, changed only where the Norcroft C89 compiler or the 3DO needs it. The pad stands in for the Amiga's keys and joystick, and the help pages and "press fire" text name the pad's buttons. One initialiser and four 64-bit products were rewritten for the 3DO compiler. It draws about 11-13 frames a second under the emulator, while the pendulum and ship keep their 25 steps a second.

## Screenshots

These pictures come from the automated tests, not from this script.

![Harbour Crane: title](screenshots/title.png)

![Harbour Crane: playing](screenshots/playing.png)
