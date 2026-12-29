# Canyon Rescue: walkthrough

3D flight over a fractal planet.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough canyon_rescue --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build canyon_rescue`. It has not yet been run in the emulator.

## Goal

Rescue 5 of the 12 downed pilots. Some of them are Mimics in disguise.

## Controls

| Pad | Action |
|---|---|
| UP / DOWN | thrust / brake |
| LEFT / RIGHT | turn |
| L / R | climb / dive |
| A | fire; launch from the title |
| B | land |
| P | launch; new mission after the end screen |
| X | quit to the menu |

## How it plays

Fly to a pilot, then press B near them (or come in low and slow) and the ship lands by itself. After the airlock cycles you learn whether it was a real pilot or a Mimic. Saucers shoot at you in flight. The mission fails if your shields or fuel run out. Left alone on the title, the game flies a demo.

The script launches a mission, thrusts, turns right and quits. It does not attempt a rescue.

## Scoring

| Event | Points |
|---|---|
| Pilot rescued | 500 |
| Saucer destroyed | 300 |
| Mission complete | remaining fuel plus remaining shield |

## Tips

- A Mimic takes 200 of your 1000 shield points; a saucer's hit takes 20.
- About one pilot in three is a Mimic.
- Fuel drains steadily while you fly, so do not wander.

## Secrets

None documented.

## Differences from the Amiga original

The keyboard is replaced by the pad and the on-screen help names the pad buttons. The game keeps its timing while the 3DO draws it at a lower frame rate than it runs its logic.

## Screenshots

These pictures come from the automated tests, not from this script.

![Canyon Rescue title](screenshots/title.png)

![Canyon Rescue play](screenshots/play.png)
