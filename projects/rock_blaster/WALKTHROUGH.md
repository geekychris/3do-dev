# Rock Blaster: walkthrough

Rock Blaster is a vector-style space shooter. The script starts a game, then holds fire while turning left.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough rock_blaster --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build rock_blaster`. It has not yet been run in the emulator.

## Goal

Shoot every rock on the screen to reach the next level, and score as much as you can before your three lives run out.

## Controls

- LEFT / RIGHT: rotate the ship
- UP or B: thrust
- A or C: fire
- P: start from the title screen (A and C work too)
- X: quit to the menu

## How it plays

The ship starts in the middle, pointing up. It drifts with a little drag, has a speed limit, and everything wraps around the screen edges. Holding fire shoots at a steady rate, and each shot has a limited life.

The first level starts with four large rocks, and each later level adds two more. A large rock splits into two medium ones and a medium rock into two small ones, each size faster than the last. A new or respawned ship is invulnerable for a short time. After the game over screen a new game starts by itself.

## Scoring

| Target | Points |
|---|---|
| Large rock | 20 |
| Medium rock | 50 |
| Small rock | 100 |

## Tips

- Turning while holding fire covers every direction without giving up your position.
- Thrust sparingly: the ship keeps drifting after you let go.
- Splitting many large rocks at once fills the screen with fast small ones, so clear the pieces before breaking more.

## Secrets

None documented.

## Differences from the Amiga original

The game logic and drawing code are the Amiga sources unchanged, drawn through the `sdk/amiga` layer. The 3DO version replaces the main program: the keyboard and joystick are replaced by the control pad, with thrust also on B and X quitting to the menu. The sound effects are generated as in the original.

## Screenshots

These pictures come from the automated tests, not from this script.

![Rock Blaster title screen](screenshots/title.png)
![Rock Blaster in play](screenshots/play.png)
