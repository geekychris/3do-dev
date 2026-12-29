# Frank the Frog: walkthrough

Frank the Frog crosses a busy road and a river. The script first hops into the road and waits to be run over, showing how a life is lost, then hops forward six times from the start.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough frank_the_frog --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build frank_the_frog`. It has not yet been run in the emulator.

## Goal

Bring a frog into each of the four ponds on the far bank to complete the level.

## Controls

- D-pad: hop one square
- A or P: start (B and C work too)
- X: quit to the menu

## How it plays

Five road lanes of cars and buses lie below a safe middle strip, and five river lanes of logs and lily-pad rafts lie above it. On the river you must be on a log or raft, which carries you along; missing one, or being carried off the screen, costs a life. Hopping into the top bank anywhere other than an empty pond also costs a life. You have three lives. Each level makes the traffic and river faster, up to level 6.

## Scoring

| Action | Points |
|---|---|
| Each new row reached | 10 |
| Frog reaches a pond | 50 |
| Level completed | 1000 |

## Tips

- Rest on the middle strip and time the river from there.
- The wide logs are the easiest to land on.
- Fill the ponds at the edges while the timing suits you; a filled pond cannot be used again.

## Secrets

None documented.

## Differences from the Amiga original

The playfield, lanes, frog, score, sound and music code are the Amiga sources. The main program is replaced: the Amiga main loop is split into a 50 Hz game step so the game keeps full speed while drawing catches up, and the control pad replaces the keyboard and joystick.

## Screenshots

These pictures come from the automated tests, not from this script.

![Frank the Frog title screen](screenshots/title.png)
![Frank the Frog in play](screenshots/play.png)
