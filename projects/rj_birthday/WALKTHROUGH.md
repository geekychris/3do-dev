# RJ Birthday: walkthrough

A birthday party adventure with tracker music.

The script in `walkthrough.inputs` is hand-written (not a recording). It is replayed by `./3do walkthrough rj_birthday --check`, which needs `bios/panafz10.bin` (see `TDO_BIOS_DIR`), the built core and `./3do build rj_birthday`. It has not yet been run in the emulator.

## Goal

You are RJ Mical at your 70th birthday party. Keep the guests happy across six themed rooms, then blow out the candles.

## Controls

| Pad | Action |
|---|---|
| D-pad | walk |
| A | greet, pick up, serve; start from the title |
| B (title) | help |
| C | guest list editor |
| X | in play, leave for the credits; on the title or credits, quit |

Typing a name: A adds a letter, UP / DOWN change it, B deletes, P or C confirms.

## How it plays

The rooms, left to right, are the Foyer (catch gifts), Amsterdam (serve and collect), Tokyo (match sushi to diners), Silicon Valley (demo stations and arcade cabinets), the Bay Area (dodge scooters, deliver party favours) and the Living Room (cake). You have 3 lives and the party lasts two and a half minutes. Near the end, "BLOW OUT THE CANDLES!" appears: press A at the cake to win. If time simply runs out the party also ends as a success, for a smaller bonus. Picking up plants in Amsterdam attracts police; being caught costs a life, some party time and a short spell in jail.

The script starts the party, walks in several directions pressing A, then leaves with X.

## Scoring

| Event | Points |
|---|---|
| Gift caught | 100 |
| Guest greeted | 150 |
| Plant picked up | 100 |
| Amsterdam customer served | 200 |
| Right sushi served | 300 |
| Arcade cabinet played | 200 |
| Demo station | 150 (100 more for a waiting guest) |
| Party favour delivered | 200 |
| Cake slice taken / delivered | 50 / 200 |
| Candles blown out | 1000 |
| Time runs out | 500 |

Happiness above 50 adds points steadily during the party.

## Tips

- Greet every guest you pass; it pays and raises happiness.
- Do not let customers wait too long, and watch for the sushi order.
- Each plant makes the police come more often, so leave them alone if you want a quiet party.

## Secrets

- Changing rooms sometimes shows "Crunch neck!".
- In the Bay Area, "Joe Pillow on the plane!" appears from time to time.

## Differences from the Amiga original

The keyboard and joystick are replaced by the pad: B and C stand in for H and E, X for Q and Esc, and names are entered arcade style instead of typed. The on-screen prompts name the pad buttons, and the logic runs at 50 steps a second.

## Screenshots

These pictures come from the automated tests, not from this script.

![RJ Birthday title](screenshots/title.png)

![RJ Birthday play](screenshots/play.png)
