# Emberkeep: walkthrough

Emberkeep is a top-down cavern explorer lit only by your lantern. The script plays the built-in demo of chamber 1 from the title, walks around chamber 2 and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough emberkeep --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build emberkeep`. It has not yet been run in the emulator.

## Goal

Collect every rune in a chamber to open the exit portal, then step into it. There are four chambers.

## Controls

| Pad | Action |
|---|---|
| D-pad | walk |
| A or P | start, or return to the title from the end screen |
| C (title) | demo of chamber 1, handing over at chamber 2 |
| X | quit to the menu |

## How it plays

You see only a small square around you, and it shrinks as the oil burns. The lantern holds 1000 units and loses one every four game ticks; an oil flask restores 400. Running dry, touching an enemy or stepping on a hazard costs one of your three lives and restarts the chamber.

## Scoring

| Event | Points |
|---|---|
| Rune | 100 |
| Oil flask | 25 |
| Clearing a chamber | 500 plus half the remaining lantern fuel |

## Tips

- Oil left in the lantern at the exit counts towards your score.
- Enemies patrol back and forth along one line, so watch a full pass before crossing.

## Secrets

None documented.

## Differences from the Amiga original

- The C++ game was converted to C89 and draws through the sdk/amiga layer, using the 3DO pad instead of keys.
- Chamber 1 could not be completed in the original: a rune sat in a sealed box. Two wall tiles are opened.
- The title demo (C) is new.
- Title and end-screen captions are drawn without the Amiga's black boxes.
- Like the Amiga version, it is silent.

## Screenshots

These pictures come from the automated tests, not from this script.

![Title](screenshots/title.png)
![Playing](screenshots/play.png)
