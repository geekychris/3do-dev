# Void Trader: walkthrough

3D space trading and combat with generated music.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough void_trader --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build void_trader`. It has not yet been run in the emulator.

## Goal

Earn 5000 credits. Shooting pirates pays a bounty, and the station has a market.

## Controls

| Pad | In flight | Docked |
|---|---|---|
| D-pad | pitch and yaw | UP / DOWN pick a commodity |
| L / R | roll | |
| B / C | thrust forward / reverse | buy / sell |
| A | fire; launch from the title | |
| P | dock (near the station) | launch |
| X | quit to the menu | quit to the menu |

## How it plays

You start with 100 credits and a hold for 32 units. Pirate Raiders attack; a new one appears a while after all are gone. When "P TO DOCK" blinks, press P to dock. Docking and launching are automatic, and launching restores your energy. The game is lost when your energy is gone.

The script launches from the briefing screen, thrusts and fires with a few turns, and quits.

## Scoring

Each pirate destroyed pays 50 credits. The market sells six goods (Food 7, Textiles 12, Machinery 56, Computers 108, Weapons 285, Alien Tech 640 credits) and buys them back at nine tenths of the price.

## Tips

- There is one station with fixed prices, so buying and reselling loses money: the bounties are the income.
- A Raider takes three hits.
- Dock when your energy is low.

## Secrets

None documented.

## Differences from the Amiga original

The keyboard controls are mapped to the 3DO pad (A fire, B and C for thrust, buy and sell, P for dock and launch, X for Esc), and the on-screen help names those buttons. The game logic runs at 50 steps a second.

## Screenshots

These pictures come from the automated tests, not from this script.

![Void Trader title](screenshots/title.png)

![Void Trader play](screenshots/play.png)
