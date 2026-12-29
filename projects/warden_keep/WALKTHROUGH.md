# Warden Keep: walkthrough

Warden Keep is an isometric room adventure. The script starts the game, walks over all three jewels to win and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough warden_keep --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build warden_keep`. It has not yet been run in the emulator.

## Goal

Collect the three jewels in the room.

## Controls

| Pad | Action |
|---|---|
| D-pad | step one tile (hold to repeat) |
| A or P | start, or return to the title from the end screen |
| X | quit to the menu |

## How it plays

The room is an 8 by 8 floor with two back walls, four barrels and three jewels. Movement is one tile per press. Walking into a barrel pushes it one tile if the space beyond is free. Walking onto a jewel collects it, and the third one wins.

## Scoring

Each jewel is worth 100 points.

## Tips

- From the starting tile, the winning route is one step left, four right and three up.
- A barrel pushed against a wall or another barrel cannot be moved further that way.

## Secrets

None documented.

## Differences from the Amiga original

- The C++ game was converted to C89 and draws through the sdk/amiga layer, using the 3DO pad instead of keys.
- Title and end-screen captions are drawn without the Amiga's black boxes.
- As on the Amiga, there is no sound.

## Screenshots

These pictures come from the automated tests, not from this script.

![Title](screenshots/title.png)
![Playing](screenshots/play.png)
