# Ace Pilot 2: walkthrough

Ace Pilot 2 is a First World War biplane game of eight missions. The script reads the first briefing, takes off, tries the throttle, the stick, the guns and the cockpit view, lets the autopilot fly and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough ace_pilot2 --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build ace_pilot2`. It has not yet been run in the emulator.

## Goal

Complete each of the eight missions, from Dawn Patrol to The Grey Falcon, and get home to the airfield.

## Controls

| Pad | Action |
|---|---|
| D-pad Left / Right | bank |
| D-pad Up / Down | nose down / up; on the title, choose the mission |
| A | guns, and start |
| L / R | throttle down / up |
| C | chase or cockpit view |
| B | autopilot on or off |
| P | start on the title, pause in play |
| X | quit to the menu |

## How it plays

Each mission opens with a briefing. Missions include patrols, balloons, an escort, a train, bombers, supply dumps, an aerodrome raid and a duel with the enemy ace. Your aeroplane has 30 hit points and 600 rounds. Stopping on the runway rearms and repairs it. The squadron gives you three aeroplanes: a failed mission costs one and is flown again. An autopilot also flies behind the title.

## Scoring

| Event | Points |
|---|---|
| Wasp / Hornet / Ox / Grey Falcon shot down | 100 / 150 / 200 / 600 |
| Balloon / locomotive | 250 / 200 |
| Hangar / supply dump | 150 / 120 |
| AA gun / wagon / lorry | 80 / 60 / 50 |
| Patrol marker | 100 |
| Objectives done | 300 |
| Home safely | 1000 plus 20 per hit point left |

Ranks come at 2200 (Lieutenant), 5500 (Captain), 10000 (Major) and 16000 (Wing Commander).

## Tips

- Come home with as few hits as you can; each remaining hit point adds to the score.
- Land and stop on the runway to reload and repair before pressing on.
- The guns can jam, so fire in bursts.

## Secrets

None documented.

## Differences from the Amiga original

- The Amiga's help pages, inverted pitch and Esc have no button on the 3DO pad.
- On-screen prompts name the pad's buttons.
- It draws at about 9 frames a second in play; the flight keeps its 25 steps a second.
- A few lines of code were changed for the Norcroft compiler.

## Screenshots

These pictures come from the automated tests, not from this script.

![Title](screenshots/title.png)
![Briefing](screenshots/briefing.png)
![Chase view](screenshots/chase.png)
![Cockpit](screenshots/cockpit.png)
![Autopilot](screenshots/playing.png)
