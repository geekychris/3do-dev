# Planet Chomp: walkthrough

A maze chase on a tiny planet: the maze wraps all the way round a sphere.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough planet_chomp --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build planet_chomp`. It has not yet been run in the emulator.

## Goal

Eat every crumb on the planet while dodging the four spooks, then do it again on a new maze.

## Controls

| Pad | Action |
|---|---|
| D-pad | steer, relative to the screen |
| L / R | spin the view |
| C | whole-planet view |
| P | pause; start |
| A | start |
| X | quit to the menu |

## How it plays

You have 3 lives. A turn you ask for waits until the next junction. The spooks (Gloom, Spark, Mist and Moss) each chase differently. A golden key makes them edible for a while, for less time on later levels. The radar shows the whole sphere: you are in the centre and the rim is the far side. Left alone on the title for 15 seconds, an autopilot plays a demo.

The script waits for the maze to be built, starts a game, steers in a fixed sequence of directions and quits.

## Scoring

| Event | Points |
|---|---|
| Crumb | 10 |
| Golden key | 50 |
| Spooks eaten on one key | 200, 400, 800, 1600 |

One extra life is awarded at 10000 points. The high score is saved in NVRAM; demo games do not count.

## Tips

- Press your turn early; it is remembered until a junction allows it.
- Save the keys until the spooks are close, to eat several on one key.
- Use C to see where the remaining crumbs are.

## Secrets

None documented.

## Differences from the Amiga original

This is a Unity port, with no Amiga original: the 3DO version is based on geekychris/planet-chomp, written for Unity in C#. The code is not ported directly: the maze, movement, camera and rules are rewritten in C with fixed-point maths, the 3D is drawn by the 3DO cel engine, and the sounds are synthesised on the console.

## Screenshots

These pictures come from the automated tests, not from this script.

![Planet Chomp title](screenshots/title.png)

![Planet Chomp play](screenshots/play.png)
