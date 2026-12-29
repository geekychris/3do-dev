# Nova Defense: walkthrough

Nova Defense is a fixed-screen alien shooter. The script starts a game, moves into a gap between the shields to fire, sweeps from side to side and keeps shooting.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough nova_defense --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build nova_defense`. It has not yet been run in the emulator.

## Goal

Destroy each swarm before it reaches your gun, and survive the aliens' fire with three lives.

## Controls

- LEFT / RIGHT: move
- A, B or C: fire
- A or P: start
- X: quit to the menu

## How it plays

A swarm of 48 aliens in six staggered rows marches across the screen, dropping and reversing at the edges. It speeds up as it thins out. Three crystal shields protect you, but they are eaten away by shots from both sides and by aliens that reach them. You have one shot on screen at a time. A comet crosses the top now and then as a bonus target. If the aliens reach the gun's height the game ends at once. Clearing the swarm starts the next wave with fresh shields, and later waves fire more often and march faster.

## Scoring

| Target | Points |
|---|---|
| Top two rows (eye pods) | 30 |
| Middle two rows (rays) | 20 |
| Bottom two rows (spore crawlers) | 10 |
| Comet | 50, 100, 150 or 300, at random |

## Tips

- Since only one shot can be in the air, aim so that shots hit something soon.
- The gaps between the shields let you fire without chewing up your own cover.
- Thin out whole columns at the edge of the swarm to delay its drops.

## Secrets

None documented.

## Differences from the Amiga original

The game, drawing and sound code are the Amiga sources, playing through the layer's Paula emulation. The control pad replaces keyboard and mouse. The port fixes the original's sound events, which restarted the explosion sound every frame while the gun was dying.

## Screenshots

These pictures come from the automated tests, not from this script.

![Nova Defense title screen](screenshots/title.png)
![Nova Defense in play](screenshots/play.png)
