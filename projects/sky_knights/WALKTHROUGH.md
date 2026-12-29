# Sky Knights: walkthrough

Sky Knights is a jousting game on flying mounts. The script starts a one-player game and flaps left and right.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough sky_knights --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build sky_knights`. It has not yet been run in the emulator.

## Goal

Knock down every enemy in each wave by hitting it from above, and collect the eggs before they hatch.

## Controls

- LEFT / RIGHT: steer
- A, B, C or UP: flap
- Title screen: A or P starts one player; C on pad 1, or P on pad 2, starts two
- X: quit to the menu

## How it plays

Gravity pulls you down and each flap lifts you; the screen wraps at the sides. When a knight and an enemy collide, whoever is higher wins; at about equal height they bounce apart. A beaten enemy leaves an egg which, if not collected, hatches into a tougher enemy. Enemies come as Swoopers, Raiders and the fast Wraiths, and more of them appear in later waves. Each player has three lives.

## Scoring

| Action | Points |
|---|---|
| Swooper | 500 |
| Raider | 750 |
| Wraith | 1000 |
| Egg | 250 |
| Wave cleared (each surviving player) | 1000 |

## Tips

- Stay above your opponent; height decides every clash.
- Collect eggs at once: a hatched egg is a stronger enemy.
- Short, steady flaps give finer control than holding the button.

## Secrets

None documented.

## Differences from the Amiga original

The game, drawing and sound code are the Amiga sources, with `flap.raw` and `smash.raw` on the disc. Pad 1 takes the place of the keyboard player and pad 2 of the joystick player. The port fixes enemies facing backwards after a bounce and the title selection changing on every frame a flap button was held.

## Screenshots

These pictures come from the automated tests, not from this script.

![Sky Knights title screen](screenshots/title.png)
![Sky Knights in play](screenshots/play.png)
