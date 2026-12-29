# Terra Strike: walkthrough

Terra Strike is a landscape shooter over a wrapping fractal island. The script starts a game, lifts off, opens the throttle, turns, fires the cannon, flies on and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough terra_strike --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build terra_strike`. It has not yet been run in the emulator.

## Goal

Destroy every tank, building and ship on the island to move to the next level.

## Controls

| Pad | Action |
|---|---|
| D-pad | turn left or right, climb or dive; Up lifts off the pad |
| A | cannon, and start |
| B / C | throttle up / down |
| P | start on the title, pause in play |
| L | back to the title |
| X | quit to the menu |

## How it plays

You start on the landing pad with three lives. The craft hovers when you let go of the D-pad. Tanks and ships shoot back: each hit takes 25 from a shield of 100. Flying uses fuel, and landing on the pad again refuels and repairs. The title alternates between artwork and a 3D flyover.

## Scoring

| Target | Points |
|---|---|
| Building | 50 |
| Tank | 100 |
| Ship | 150 |
| Level clear | 500 times the level number |

## Tips

- The cannon aims itself at a target near the nose, so point roughly at it.
- Return to the pad before fuel or shield runs low.

## Secrets

None documented.

## Differences from the Amiga original

- The portable game code is unchanged apart from two clipping sums done without 64-bit integers.
- Polygons are drawn as 3DO cels, at about 11 to 12 frames a second in play; the simulation keeps its 25 steps a second.
- On-screen prompts name the pad's buttons.

## Screenshots

These pictures come from the automated tests, not from this script.

![Title](screenshots/title.png)
![Playing](screenshots/playing.png)
