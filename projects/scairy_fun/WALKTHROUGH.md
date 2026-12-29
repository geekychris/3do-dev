# ScAIry Fun: walkthrough

ScAIry Fun is a self-driving car game where your job is to know when not to trust the car. The script starts a drive, lets the autopilot run, takes over, steers and brakes, changes the view, asks for the autopilot back and quits.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough scairy_fun --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build scairy_fun`. It has not yet been run in the emulator.

## Goal

Get home over four routes without using up your insurance cover, scoring as much as you can on autopilot.

## Controls

| Pad | Action |
|---|---|
| D-pad | steer (Left / Right), accelerate (Up), brake (Down); steering or braking takes over |
| A | autopilot on or off, and start |
| B | chase or cockpit view |
| C | help pages |
| P | start on the title, pause in play |
| L | back to the title |
| X | quit to the menu |

## How it plays

The car drives itself but has blind spots: flood water, old lane lines, overpass shadows, cones, the low sun, sirens and debris. There are no warnings, so watch the road. Take the wheel just before it gets something wrong, get through, then hand back; the autopilot only engages near a lane centre. The cyan ribbon shows where the car means to go and green boxes show what it has seen. Crashes cost cover, and at zero the policy is cancelled. Each destination adds 30 cover, up to 100.

## Scoring

- Distance driven on autopilot scores, multiplied by a multiplier that rises by one every 8 seconds of autopilot, up to 8.
- A good catch (taking over in time for a hazard) scores 500.
- A needless takeover resets the multiplier.
- Arriving pays a bonus of 50 per percent of the route driven on autopilot plus 500 per save.

## Tips

- Do not take over unless a hazard really is coming.
- Hand back as soon as you are through, so that the multiplier can build again.
- A red box with a question mark is something the car only imagines.

## Secrets

None documented.

## Differences from the Amiga original

- The game code is the Amiga's, with small changes for the Norcroft compiler and drawing through the 3DO's cel engine.
- On-screen prompts name the pad's buttons.
- It runs at about 4 to 5 frames a second; the simulation keeps its real speed.

## Screenshots

These pictures come from the automated tests, not from this script.

![Title](screenshots/title.png)
![Playing](screenshots/playing.png)
