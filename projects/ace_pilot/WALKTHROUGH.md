# Ace Pilot: walkthrough

3D wireframe dogfighting over an airfield, to the Blue Danube.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough ace_pilot --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build ace_pilot`. It has not yet been run in the emulator.

## Goal

Shoot down wave after wave of enemy planes, hit targets on the ground and stay alive.

## Controls

| Pad | Action |
|---|---|
| D-pad | fly (turn and pitch) |
| A (also C or P) | fire; start |
| R / L | throttle up / down |
| B | toggle the display mode |
| L / R on the title | 1 player / 2 players |
| X | in a game, back to the title; on the title, quit |

## How it plays

You have 3 lives. Each wave brings more planes than the one before (up to 8 at once), and every third wave includes a blimp. Being shot or colliding with a plane costs a life. Two players get a split screen and use a second pad.

The script starts a one-player game, flies and fires with some left turns, returns to the title with X and quits with a second X.

## Scoring

| Target | Points |
|---|---|
| Blimp | 500 |
| Hangar | 200 |
| Fuel tank | 150 |
| Plane | 100 |
| Pyramid | 100 |
| Tree | 50 |

An extra life is awarded every 10000 points.

## Tips

- Planes go down in one hit; a blimp takes three.
- Throttle down to line up a shot, up to get clear.
- You are briefly safe after coming back from a crash.

## Secrets

None documented.

## Differences from the Amiga original

The joystick and keyboard are replaced by the pads: L and R stand in for F1 and F2 on the title and for the throttle keys in flight, B for the display-mode key and X for Esc. The game logic runs at 50 steps a second.

## Screenshots

These pictures come from the automated tests, not from this script.

![Ace Pilot title](screenshots/title.png)

![Ace Pilot play](screenshots/play.png)
