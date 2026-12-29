# Orb Hunter: walkthrough

A room-by-room cavern exploration game.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough orb_hunter --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build orb_hunter`. It has not yet been run in the emulator.

## Goal

Search the caverns, which are laid out as a grid of rooms (8 across, 6 down), and collect the power-ups that open up new areas. The source has no victory screen: the game is about exploring, gathering equipment and staying alive.

## Controls

| Pad | Action |
|---|---|
| LEFT / RIGHT | move |
| UP or B | jump |
| DOWN | roll (needs Roll Form) |
| A or C | fire; lay a bomb while rolled (needs Bombs) |
| UP + A | fire a missile (needs a Rocket Pack) |
| A or P | start, close the item box |
| X | quit to the menu |

## How it plays

You start in the room at position 2,2 with 30 energy. Walking off an edge of a room takes you to the next one. Picking up an item shows a box naming it; it closes by itself or when you press A. When energy runs out the game is over and you return to the title.

The items are Power Cells, Rocket Packs, Roll Form, Bombs, Far Shot, Frost Ray, Spring Boots, Spin Strike and the Heat Suit.

The script starts a game, then alternates running while shooting and running while jumping, first right, then left, then right again, and quits.

## Scoring

| Event | Points |
|---|---|
| Enemy destroyed | 100 |
| Boss destroyed | 2000 |

## Tips

- A Power Cell raises your maximum energy by 30 and refills it.
- Each Rocket Pack adds 5 to the missile capacity and refills it. A missile does more damage than a normal shot.
- Lava costs 5 energy, but only 1 once you have the Heat Suit.
- Enemy shots and contact cost 5 energy, so early fights are dangerous.
- With Spin Strike, touching an enemy while airborne destroys it.

## Secrets

None documented.

## Differences from the Amiga original

The game rules, drawing and level code are the Amiga sources; the 3DO version replaces the screen and joystick code. Controls are on the 3DO pad, missiles are fired by holding UP with A, and X quits to the menu.

## Screenshots

These pictures come from the automated tests, not from this script.

![Orb Hunter title](screenshots/title.png)

![Orb Hunter play](screenshots/play.png)
