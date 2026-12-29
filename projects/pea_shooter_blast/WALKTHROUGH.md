# Pea Shooter Blast: walkthrough

Side-scrolling tank action.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough pea_shooter_blast --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build pea_shooter_blast`. It has not yet been run in the emulator.

## Goal

Drive right through three levels, shooting what is in the way, and reach the gate at the end of each.

## Controls

| Pad | Action |
|---|---|
| LEFT / RIGHT | drive |
| UP or B | jump; climb ladders |
| DOWN | climb down ladders |
| A, C or P | fire; start from the title |
| X | quit to the menu |

## How it plays

The tank has 8 points of health and you have 3 lives. Spikes, enemy shots and collisions cost health. A lost life puts the tank back at the start of the level. Enemies are walkers, flyers, turrets, hoppers and a boss. Weapon pick-ups raise the gun level, health pick-ups restore one point. Touching the exit gate clears the level.

The script starts a game, drives right with the gun firing until the first walker is destroyed, then carries on with a few jumps and quits. Unlike the automated test it does not jump during the first 100 frames, so that the first shots are level.

## Scoring

| Event | Points |
|---|---|
| Walker | 100 |
| Flyer | 200 |
| Turret | 150 |
| Hopper | 150 |
| Boss | 2000 |
| Weapon pick-up | 50 |
| Health pick-up | 25 |
| Finishing all three levels | 5000 |

## Tips

- Hold A: the gun repeats by itself, and faster at higher gun levels.
- Let go of the jump button early for a shorter hop.
- Weapon pick-ups also make your shots stronger and bigger.

## Secrets

None documented.

## Differences from the Amiga original

The game, drawing and level code are the Amiga sources. The screen, input and main loop are the 3DO's: the pad replaces the joystick, X quits to the menu, and the logic runs at 50 steps a second.

## Screenshots

These pictures come from the automated tests, not from this script.

![Pea Shooter Blast title](screenshots/title.png)

![Pea Shooter Blast play](screenshots/play.png)
