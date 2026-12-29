# Rotoball: walkthrough

A split-screen futuristic ball sport against the computer.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough rotoball --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build rotoball`. It has not yet been run in the emulator.

## Goal

Grab the orb, carry it over the CPU's goal line and have the higher score when the 90-second match ends.

## Controls

| Pad | Action |
|---|---|
| UP or A / DOWN or B | drive forward / back |
| LEFT / RIGHT | strafe |
| A or P | start the match, play again |
| X | back to the arcade menu |

## How it plays

The top half of the screen is the computer's view, the bottom half yours. Your skimmer always faces the other goal, so there is no steering: only forward, back and sideways. Drive into the loose orb to pick it up. Bumping a carrier takes the orb, and the two skimmers must separate before it can be taken back. After a goal both sides return to kick-off positions. At full time play freezes under the result.

The script shows that the kick-off screen is frozen, starts the match, drives and strafes, then lets the match run out, shows the frozen full-time screen, restarts and quits.

## Scoring

A goal carried over the line is worth 1, 2 or 3 points according to how far your skimmer is from the goal line at the moment it counts. A ball that crosses the line otherwise is worth 1.

## Tips

- Collide with the CPU when it has the orb to take it.
- The clock runs for the full 90 seconds; a `*BALL*` marker shows who is carrying.

## Secrets

None documented.

## Differences from the Amiga original

The Amiga sources with 3DO branches: the pad replaces W, A, S, D and Space, the floor is drawn by the cel engine, and the logic runs at 50 steps a second. The port also fixed the match clock, froze play at full time, added a kick-off screen and stopped tackles from bouncing the ball back and forth (the same fixes as in the Amiga original).

## Screenshots

These pictures come from the automated tests, not from this script.

![Rotoball play](screenshots/play.png)
