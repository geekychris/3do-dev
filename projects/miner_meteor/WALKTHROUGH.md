# Miner Meteor: walkthrough

Miner Meteor is a single-screen platformer. The script plays the built-in demo of cavern 1 from the title, walks and jumps in cavern 2 and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough miner_meteor --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build miner_meteor`. It has not yet been run in the emulator.

## Goal

Collect all the keys to unlock the exit and reach it before the air runs out. There are six caverns.

## Controls

| Pad | Action |
|---|---|
| Left / Right | walk |
| A, B or Up | jump |
| A or P | start, or return to the title from the end screen |
| C (title) | demo of cavern 1, handing over at cavern 2 |
| X | quit to the menu |

## How it plays

Caverns have spikes, conveyor belts, floors that collapse shortly after you stand on them and patrolling guardians. The air holds 1000 units and loses one every six game ticks. Spikes, guardians, falling out of the world or running out of air cost one of your three lives and restart the cavern.

## Scoring

| Event | Points |
|---|---|
| Key | 100 |
| Clearing a cavern | 1000 plus half the remaining air |

## Tips

- Release the jump button before the next jump: holding it does not jump again.
- Do not wait on a collapsing floor.
- Finishing quickly leaves more air and scores more.

## Secrets

None documented.

## Differences from the Amiga original

- The jump is higher (impulse 12 instead of 8), because the original's could not reach the keys.
- Several level layouts were changed so that every cavern can be finished, and a landing bug, a wall hole, a guard position and the walk animation were fixed.
- The title demo (C) is new.
- The pad replaces the keys and joystick, and captions are drawn without the Amiga's black boxes.
- Like the Amiga version, it is silent.

## Screenshots

These pictures come from the automated tests, not from this script.

![Title](screenshots/title.png)
![Playing](screenshots/play.png)
