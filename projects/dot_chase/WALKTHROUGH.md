# Dot Chase: walkthrough

Dot Chase is a maze game: a ladybug gathers seeds in a hedge maze while four spiders hunt it. The script waits out the ready pause, runs along the bottom corridor and back to reach 100 points, then wanders on.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough dot_chase --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build dot_chase`. It has not yet been run in the emulator.

## Goal

Eat every seed and flower in the garden to move to the next level without losing all three lives.

## Controls

- D-pad: steer (a turn is remembered until the ladybug can make it)
- A or P: start (B and C work too)
- X: quit to the menu

## How it plays

Four spiders (Webster, Silk, Tangle and Nibs) alternate between retreating to their corners and hunting. Webster heads straight for you, Silk aims ahead of you, Tangle works together with Webster, and Nibs loses interest when close. Eating a flower scares them for a while: they turn around, slow down and can be caught. A caught spider returns to the nest. The side tunnel on the middle row wraps around, and spiders are slow in it. A bonus treat appears after 70 and 170 seeds. Scared time gets shorter on higher levels and is gone from level 11.

## Scoring

| Item | Points |
|---|---|
| Seed | 10 |
| Flower | 50 |
| Spiders caught during one flower | 150, 300, 600, 1200 |
| Bonus treats, by level | 150, 250, 400, 600, 900, 1500, 2500 |

You get one extra life at 10,000 points.

## Tips

- Save flowers until spiders are close, so you can catch several in a row.
- Use the side tunnel to lose a pursuer.
- Press the next turn early; it is taken at the next opening.

## Secrets

None documented.

## Differences from the Amiga original

The game, drawing and sound code are the Amiga sources. The 3DO version takes its input from the control pad instead of the keyboard and joystick port.

## Screenshots

These pictures come from the automated tests, not from this script.

![Dot Chase title screen](screenshots/title.png)
![Dot Chase in play](screenshots/play.png)
