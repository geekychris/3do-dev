# Spectral Keep: walkthrough

Spectral Keep is an isometric flip-screen adventure through three keeps. The script starts The Gatehouse, talks to the sage, walks into the courtyard, climbs the block stair to a relic, walks into the guard, respawns and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough spectral_keep --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build spectral_keep`. It has not yet been run in the emulator.

## Goal

Collect relics and carry them to the throne. Each keep asks for a set number of relics (the first needs three of its four); reaching the throne with enough of them moves you on to the next keep, and finishing the last one wins.

## Controls

| Pad | Action |
|---|---|
| D-pad | walk, relative to the screen |
| A or B | jump |
| P | pause |
| X | quit to the menu |
| Title: Up / Down | choose a keep |
| Title: A or P | start |
| Title: C | switch between screen and grid directions |
| Title: B | music on or off |

## How it plays

Each room is one screen, and walking through a doorway takes you to the next. Keys open the red gates and are used up doing so; potions give an extra life. Spikes, guards, hounds, ghosts and bouncers kill on touch. After a death you return to the doorway you came in by. You start with four lives, and the sage offers advice when you come close. The panel shows lives, relics, keys and how many rooms you have visited.

## Scoring

There is no points score. Progress is counted in relics and rooms explored, and both are shown on the game over screen.

## Tips

- Hold two directions to walk along the room's axes: with screen-relative controls, a single direction is a diagonal across the floor.
- Tap jump while walking to climb block stairs.
- If the throne refuses you, it says how many more relics to bring.

## Secrets

On the title, press L and R together to start a tour that shows every room of every keep in turn; L and R again, A or P returns to the title.

## Differences from the Amiga original

Spectral Keep is a port of the Unity game [geekychris/spectral-keep](https://github.com/geekychris/spectral-keep), not of an Amiga game, so these are the differences from the Unity version:

- Only the modern style is ported: no ZX Spectrum style and no level editor.
- Monsters are deadly to touch; in the Unity game only ghosts ever manage to hurt you.
- Music is rendered in advance at 11 kHz 8-bit and does not crossfade.
- The graphics are pre-rendered sprites drawn by the 3DO's cel engine.

## Screenshots

These pictures come from the automated tests, not from this script.

![Title](screenshots/title.png)
![Playing](screenshots/play.png)
