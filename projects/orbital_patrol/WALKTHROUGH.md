# Orbital Patrol: walkthrough

Orbital Patrol is a side-scrolling planet defence game with tracker music. The script starts the first wave and flies back and forth while firing.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough orbital_patrol --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build orbital_patrol`. It has not yet been run in the emulator.

## Goal

Destroy every enemy in a wave while keeping the ten humans on the planet alive.

## Controls

- D-pad: fly
- A: fire, and start
- B: smart bomb
- C: hyperspace
- P: start
- X: quit to the menu

## How it plays

The world is six screens wide, with a scanner at the top. Divers descend to carry humans away; shoot the diver, catch the falling human and take them down to the ground. Droppers leave mines (from wave 2) and hives burst into drones (from wave 3). A fast chaser arrives if a wave takes too long. If every human is lost the divers turn into stalkers. A smart bomb destroys everything on screen, and you have three. Hyperspace moves you somewhere random, with a one in six chance of destroying the ship. You have three lives. A qualifying score goes into the high score table: UP/DOWN pick a letter, LEFT/RIGHT move and A confirms.

## Scoring

| Action | Points |
|---|---|
| Diver, stalker, drone | 150 |
| Chaser | 200 |
| Dropper | 250 |
| Hive | 1000 |
| Mine | 50 |
| Catching a falling human | 500 |
| Setting a caught human down | 250 |
| Wave bonus, per surviving human | 1000 |

## Tips

- Watch the scanner and go after divers that are carrying someone.
- Surviving humans are worth the most at the end of a wave.
- Use hyperspace only when a hit is otherwise certain.

## Secrets

None documented.

## Differences from the Amiga original

The game, drawing, score and sound code are the Amiga sources and the state machine is copied from the original main program. The music comes from `orbital_patrol.mod` on the disc, high scores are saved to NVRAM, and the control pad replaces keyboard and joystick.

## Screenshots

These pictures come from the automated tests, not from this script.

![Orbital Patrol title screen](screenshots/title.png)
![Orbital Patrol in play](screenshots/play.png)
