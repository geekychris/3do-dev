# Lunar Rider: walkthrough

Lunar Rider is a moon buggy ride. The script starts a game and drives fast while shooting, jumping at regular intervals.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough lunar_rider --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build lunar_rider`. It has not yet been run in the emulator.

## Goal

Drive from checkpoint to checkpoint, jumping or shooting whatever is in the way, with three lives.

## Controls

- LEFT / RIGHT: slow down / speed up
- UP or B: jump
- A or C: shoot (forwards and upwards at once)
- A, C, UP, B or P: start, and leave the game over screen
- X: quit to the menu

## How it plays

The ground scrolls past with small and large craters, rocks, mines and harmless hills. UFOs drop bombs and meteors fall from the sky. Falling into a crater, hitting a rock or mine, touching an enemy or being caught by a bomb costs a life. Checkpoints are lettered A to Z; after the last one the course starts again with more obstacles and enemies.

## Scoring

| Target | Points |
|---|---|
| Rock | 100 |
| Small UFO | 200 |
| Meteor | 300 |
| Large UFO (two hits) | 500 |
| Checkpoint | 1000 |

## Tips

- Keep shooting: the forward shot clears rocks and the upward shot covers the sky.
- Speed changes how far a jump carries you, so go fast over large craters.
- A bomb that lands close to the buggy is as deadly as a direct hit.

## Secrets

None documented.

## Differences from the Amiga original

The game, drawing and sound code are the Amiga sources. Logic keeps running at 50 steps a second even when drawing is slower. The port keeps the start of the course clear of hazards, requires a new press on the title and game over screens, keeps the best score for the session, and fixes bullets testing the wrong ground far into a ride. The control pad replaces keyboard and joystick.

## Screenshots

These pictures come from the automated tests, not from this script.

![Lunar Rider title screen](screenshots/title.png)
![Lunar Rider in play](screenshots/play.png)
