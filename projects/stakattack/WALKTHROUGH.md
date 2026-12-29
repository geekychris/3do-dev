# StakAttack: walkthrough

StakAttack is a falling-block puzzle with tracker music. The script starts a game, moves the first piece, drops a few pieces and then lets the stack build up to game over to show the whole cycle. It does not try to clear lines.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough stakattack --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build stakattack`. It has not yet been run in the emulator.

## Goal

Fill complete rows to remove them, and keep the stack from reaching the top of the 12 by 19 field.

## Controls

- LEFT / RIGHT: move (hold to repeat)
- A or UP: rotate
- DOWN: soft drop
- B or C: hard drop
- P: start and pause (A, B or C also start from the title and leave the game over screen)
- X: quit to the menu

## How it plays

Seven piece shapes fall one at a time, with the next one shown under "COMING UP" and a ghost marking where the current piece will land. A piece that is resting locks after a short delay, which restarts when you move it. Rotation shifts the piece sideways if it would not fit. Every ten rows raises the stage, up to 20, and pieces fall faster.

## Scoring

| Action | Points |
|---|---|
| 1 row | 100 x stage |
| 2 rows | 300 x stage |
| 3 rows | 500 x stage |
| 4 rows | 800 x stage |
| Hard drop | 2 per row fallen |
| Soft drop | 1 per row |

## Tips

- Keep one column open and clear four rows at once with the long piece.
- Hard drops score more than soft drops and save time.
- Watch the ghost before dropping.

## Secrets

None documented.

## Differences from the Amiga original

The game and drawing code are the Amiga sources. The music is played from `stakattack.mod` on the disc by the layer's ProTracker player, and the sound effects are generated as in the Amiga version. The control pad replaces the keyboard, adding hard drop on C and rotate on UP.

## Screenshots

These pictures come from the automated tests, not from this script.

![StakAttack title screen](screenshots/title.png)
![StakAttack in play](screenshots/play.png)
