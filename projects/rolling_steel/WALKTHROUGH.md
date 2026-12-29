# Rolling Steel: walkthrough

Rolling Steel is a marble racer over six floating courses. The script starts a one-player run, pushes the marble down course 1 and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough rolling_steel --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build rolling_steel`. It has not yet been run in the emulator.

## Goal

Get the marble to the finish pad of all six courses before the shared clock runs out.

## Controls

| Pad | Action |
|---|---|
| D-pad | push the marble, relative to the view |
| L / R | turn the view (tap for 45 degrees, hold to spin) |
| A / B | zoom in / out |
| C + Up / Down | tilt the view |
| P | pause |
| X | quit to the menu |
| Title: Up / Down | choose the starting course |
| Title: Left / Right | one or two players |
| Title: C | music on or off |
| Title: A or P | start |

## How it plays

There is no jump and there are no brakes: the marble moves by momentum. Ice slides, sand bites and acid dissolves; sweepers, crushers, fans, steel chasers and blobs get in the way. Each course adds its time to the clock you carry over. A fall or wipeout costs three seconds and puts you back a little behind where you last had contact. Two players use two pads and a split screen. Left alone on the title for 25 seconds, the game plays itself.

## Scoring

Scoring is by time. Each course awards a medal for finishing within:

| Course | Time added (s) | Gold | Silver | Bronze |
|---|---|---|---|---|
| 1 Warm-up | 75 | 25 | 35 | 50 |
| 2 First Drop | 70 | 36 | 48 | 65 |
| 3 Switchback | 65 | 42 | 52 | 63 |
| 4 Skyway | 60 | 38 | 47 | 58 |
| 5 Topsy-Turvy | 58 | 34 | 44 | 55 |
| 6 The Gauntlet | 56 | 40 | 48 | 55 |

Best course times and the best full run are saved to NVRAM. In two-player games the first to the finish wins the course.

## Tips

- Ease off before turns: the only way to brake is to push the other way.
- Your best run on a course comes back as a ghost marble during the same session.
- Time left over carries into the next course, so early courses are worth doing quickly.

## Secrets

None documented.

## Differences from the Amiga original

Rolling Steel is a port of the Unity game [geekychris/rolling_steel](https://github.com/geekychris/rolling_steel), not of an Amiga game, so these are the differences from the Unity version:

- No course editor.
- Ghosts last only for the session.
- Shadows are blobs under the marble, the wipeout shards do not bounce and the default view is a little closer.
- Physics and 3D are rewritten for the 3DO; drawing runs at about 16 to 30 frames a second.

## Screenshots

These pictures come from the automated tests, not from this script.

![Title](screenshots/title.png)
![Playing](screenshots/play.png)
