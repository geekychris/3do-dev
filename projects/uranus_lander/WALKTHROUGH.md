# Uranus Lander: walkthrough

A lunar-lander game set over Uranus, with tracker music.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough uranus_lander --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build uranus_lander`. It has not yet been run in the emulator.

## Goal

Set the ship down gently on a landing pad before the fuel runs out, level after level, for as high a score as you can.

## Controls

| Pad | Action |
|---|---|
| LEFT / RIGHT | rotate |
| A (also B, C, P or UP) | thrust, start, continue |
| UP / DOWN | change the letter when entering a high score |
| L | music on / off |
| X | quit to the menu |

## How it plays

Gravity pulls the ship down all the time and thrust pushes it the way it points, using one unit of fuel per game step. A landing counts only if the ship is on a pad, moving downward slowly, drifting slowly sideways and nearly upright; anything else is a crash. You have 3 ships. After a landing the next level starts, with stronger gravity and less fuel. After the last ship is lost, a qualifying score lets you enter three initials.

The script starts a game, pulses the thrust with two short turns to the left, then quits while the lander is still in the air. It shows the handling, not a landing (the automated test flies on until it lands or crashes).

## Scoring

A landing scores 50 times the pad's multiplier, plus the fuel left in the tank. Narrower pads carry higher multipliers (up to x5).

## Tips

- Tap the thrust instead of holding it.
- Straighten up before touching down; the allowed tilt is small.
- Kill sideways drift early, while there is height to correct in.
- Fuel is part of the landing bonus, so a direct approach pays.

## Secrets

None documented.

## Differences from the Amiga original

The game is the Amiga code drawn through the 3DO port's graphics layer. The joystick and keyboard are replaced by the pad (L stands in for the music key, X for Esc), and the game logic runs at 50 steps a second however long a frame takes to draw.

## Screenshots

These pictures come from the automated tests, not from this script.

![Uranus Lander title](screenshots/title.png)

![Uranus Lander play](screenshots/play.png)
