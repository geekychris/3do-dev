# hello: walkthrough

Replay: `./3do walkthrough hello` (or **Watch walkthrough** in the DevBench); `--check` replays headless.
The captioned inputs are in `walkthrough.inputs`, recorded with `./3do walkthrough record hello`.

## Goal
`hello` is the starter program, not a game: it shows a title, a running frame counter and the text
`HELLO 3DO`, and logs controller input to the debug console. The walkthrough boots it and presses A.

## Controls
- D-pad: move `HELLO 3DO` by 2 pixels per frame while held.
- A: log `hello: A pressed at X,Y (frame N)` to the debug console (once per press).
- X: leave the program.

## How it plays
Wait for `hello: ready` in the log, then press A. The press appears in the debug console; the screen keeps
counting frames.

## Scoring
None.

## Tips
Watch the console (`./3do log hello`) to see the logged position change after moving with the D-pad.

## Secrets
None.

## Differences from the Amiga original
None: `hello` is not a port.

## Screenshots
![hello](screenshots/hello.png)
