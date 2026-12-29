# Jump Quest: walkthrough

Jump Quest ("RJ and Dale's Jump Quest") is a side-scrolling platformer. The script starts a one-player game as RJ, jumps, and runs right through the start of level 1.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough jump_quest --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build jump_quest`. It has not yet been run in the emulator.

## Goal

Reach the end of all three levels: Office Park, Server Room and Rooftop.

## Controls

- D-pad LEFT / RIGHT: move
- A, B or C: jump
- Title screen: LEFT / RIGHT choose RJ or Dale, UP / DOWN choose one or two players, A or P starts
- X: quit to the menu

## How it plays

Stomp the bugs (beetles, flies, spiders and ants) from above; touching them any other way costs a heart. You start with three hearts, can hold five, and have three lives. Falling off the bottom costs a life. Hit question blocks from below. Heart items restore health, one kind of pillow gives an extra life, the briefcase makes you briefly invulnerable, and the drinks make you faster for a while. In a two-player game the players take turns, changing over when one runs out of lives and between levels.

## Scoring

| Action | Points |
|---|---|
| Question block | 100 |
| Stomping an enemy | 200 |
| Circuit board | 50 |
| Ball | 75 |
| Diskette | 100 |
| Pillow (collectible) | 150 |
| Plant | 200 |
| Level completed | 500 |

## Tips

- Holding jump makes the character jump again on landing.
- After a hit you are invulnerable for a moment; use it to get clear.
- Look under every question block for points.

## Secrets

None documented.

## Differences from the Amiga original

The port raises the jump height, since with the original value the levels could not be finished. Score, lives and health now carry over between lives and levels, so the game can end, and the game over screen accepts input as soon as its short wait is over. The control pad replaces keyboard and joystick.

## Screenshots

These pictures come from the automated tests, not from this script.

![Jump Quest title screen](screenshots/title.png)
![Jump Quest in play](screenshots/play.png)
