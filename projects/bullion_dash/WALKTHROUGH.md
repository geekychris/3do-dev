# Bullion Dash: walkthrough

Bullion Dash is a puzzle platformer with a level editor. The script starts level 1, gives up one life with L and R, then runs around and digs. It does not solve the level.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough bullion_dash --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build bullion_dash`. It has not yet been run in the emulator.

## Goal

Collect all the gold on a level, then climb to the top row. There are 150 levels.

## Controls

- D-pad: run and climb; DOWN lets go of a bar
- B / C: dig left / right
- A or P: start
- L and R together: give up a life and restart the level
- C on the title screen: level editor
- X: quit to the menu (also from the editor)

In the editor: D-pad moves the cursor, A places a tile, B changes the tile, L saves, R loads and P test-plays.

## How it plays

You cannot jump. Use ladders and bars to move around, and dig holes in the brick diagonally below you to trap guards. A dug brick grows back after three seconds, burying anyone still in it. Guards wait three seconds at the start of a level, and may steal gold and drop it again later. Being caught or buried costs a life; you have five. Hidden ladders appear once all the gold is collected.

## Scoring

| Action | Points |
|---|---|
| Gold | 100 |
| Level completed | 1000 |

## Tips

- Dig ahead of a chasing guard and cross while it is trapped.
- Plan the order of the gold so that the way up remains open.
- If a level can no longer be finished, press L and R together.

## Secrets

- Hidden ladders only show after the last gold is collected, and are usually the way out.
- The level editor is reached with C on the title screen.

## Differences from the Amiga original

As released, 149 of the 150 levels could not be won, so the levels have been repaired (see `REPAIRED_LEVELS.md`). The guards are slower, wait before starting and give stolen gold back. A buried or fallen player now loses the life instead of freezing, and giving up a life was added. The control pad replaces keyboard and joystick.

## Screenshots

These pictures come from the automated tests, not from this script.

![Bullion Dash title screen](screenshots/title.png)
![Bullion Dash in play](screenshots/play.png)
