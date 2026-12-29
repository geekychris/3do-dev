# Block Breaker 3D: walkthrough

Breakout played down a tunnel. The walkthrough starts a game, moves the paddle, serves, lets the autopilot play for a while and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough block_breaker_3d --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build block_breaker_3d`. It has not yet been run in the emulator.

## Goal

Break the bricks at the far end of the tunnel and clear all eight levels. You start with three lives; a ball that gets past the paddle costs one.

## Controls

| Pad | Action |
|---|---|
| D-pad | move the paddle; on the title, up/down picks the start level |
| A | serve; start |
| P | start on the title, pause in play |
| B | autopilot on/off |
| C | help pages |
| L | back to the title |
| X | quit to the menu |

## How it plays

The paddle is a frame across the tunnel's near opening and moves in all directions. The bricks are 6 across, 4 high and 3 deep. Where the ball hits the paddle steers it, and the green ring on the walls shows how far away it is. Silver bricks take several hits and grey steel never breaks. Pink bricks drop a capsule, which you catch with the paddle: W widens the paddle, S slows the ball, L gives an extra life (up to nine) and P lets the ball plough through. The ball speeds up as you rally.

## Scoring

- Brick: 10; tough brick: 30; bonus brick: 50; plus 5 for each layer deeper.
- A hit that does not break a brick: 5.
- Capsule caught: 100.
- Level cleared: 250 times the level number.

## Tips

Watch the green ring to time the paddle, and use the point of contact to aim. Catch capsules when you can do it without losing the ball.

## Secrets

None documented.

## Differences from the Amiga original

The game's sources are the Amiga ones, changed only where the Norcroft C89 compiler or the 3DO needs it. The pad stands in for the Amiga's keys and joystick, and the help pages and "press fire" text name the pad's buttons. In the 3DO port one run-time array initialiser was rewritten. It draws about 14-15 frames a second in play under the emulator (the Amiga game runs at 25), while the game logic keeps its speed.

## Screenshots

These pictures come from the automated tests, not from this script.

![Block Breaker 3D: title](screenshots/title.png)

![Block Breaker 3D: playing](screenshots/playing.png)
