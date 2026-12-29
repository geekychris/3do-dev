# Boing Pinball: walkthrough

Boing Pinball has three tables, Comet Tour, Deep Sea and Foundry, played with the Boing ball. The script starts Comet Tour, works the plunger and flippers, hands over to the bot and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough boing_pinball --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build boing_pinball`. It has not yet been run in the emulator.

## Goal

Score as much as possible with your three balls.

## Controls

| Pad | Action |
|---|---|
| L / R, or D-pad Left / Right | left / right flippers; on the title, choose the table |
| A or D-pad Down | plunger (hold, then let go), and start |
| D-pad Up | nudge |
| B | bot on or off |
| C | help pages |
| P | pause |
| X | quit to the menu |

## How it plays

The bot plays the chosen table behind the title. In play, drop-target banks, spinners, ramps, lanes and a saucer feed the scoring. Two ramp shots lock balls and the third starts multiball. A lit saucer starts a mission, and finishing all five brings the supernova, during which awards are tripled. A ball saver covers the start of a ball. Nudging too often gives two warnings and then a tilt, which kills the flippers and loses the bonus.

## Scoring

| Event | Points |
|---|---|
| Sling / pop bumper / spin | 10 / 100 / 100 |
| Top lane / inlane / outlane | 500 / 1000 / 2500 |
| All three top lanes | 2000, and the bonus multiplier rises (up to 5) |
| Drop target / full bank | 750 / 5000 |
| Saucer | 1000 |
| Ramp | 2500 |
| Skill shot | 10000 |
| Jackpot (ramp during multiball) | 50000, then 10000 more each time |

At the end of each ball the bonus (1000, plus 1000 per ramp, 250 per target, 200 per lane and 20 per spin) is multiplied by the bonus multiplier.

## Tips

- Aim the plunge for the flashing top lane to get the skill shot.
- Build the bonus multiplier with the top lanes before a ball drains.
- Use the nudge sparingly.

## Secrets

None documented.

## Differences from the Amiga original

- B toggles the bot during play; on the Amiga this was only available through the debug bridge.
- On-screen prompts name the pad's buttons.
- Small source changes were needed for the 3DO's headers, compiler and C library. It runs at the full 25 frames a second.

## Screenshots

These pictures come from the automated tests, not from this script.

![Title](screenshots/title.png)
![Playing](screenshots/playing.png)
