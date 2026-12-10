# Iso Blaster: The Null Crown (3DO)

A 3DO version of *The Null Crown*, the first game of
[geekychris/iso-blaster](https://github.com/geekychris/iso-blaster) (private): Ash Vey flies the Kestrel
against the Bastion, a machine fortress that has woken on the moon of the jungle world Verdance.

It's a rewrite, not a recompile. The engine is C99 drawing a 480 x 270 full-colour frame in
software, with floating point everywhere, which an ARM60 at 12.5 MHz with no FPU and 2 MB of RAM
can't run. Here the rules follow the engine's code line by line in C89 with 16.16 fixed point,
and everything on screen is a cel. The game's own data drives it: the campaign, the story cards,
the level files, the paintings, the sprites and textures, the music and the sound effects all
come from the Iso Blaster pack through `tools/convert.py`.

![title](../../docs/images/games/null_crown-title.png)
![story](../../docs/images/games/null_crown-story.png)
![isometric](../../docs/images/games/null_crown-play.png)
![first person](../../docs/images/games/null_crown-fpv.png)
![top-down](../../docs/images/games/null_crown-plan.png)
![Thorn](../../docs/images/games/null_crown-thorn.png)
![The Headsman](../../docs/images/games/null_crown-headsman.png)

## What's on the disc so far

The campaign's 21 chapters run in order, as in the engine. Three of its game types are on the 3DO:

| Chapters | Type | On the 3DO |
|---|---|---|
| Prologue, Fallen, Down, The Temple, The Way In, The Crown Falls, Epilogue | story | yes |
| Outer Rampart, The Drift, Scar Canyon, Inner Citadel, Core Dive | flight (isometric, first person, top-down) | yes |
| The Long Fall | lander | not yet |
| The Green Mile | jungle | not yet |
| Temple Under Fire | defence | not yet |
| Thorn, The Headsman | fight (side-view duels: bare-handed, then swords) | yes |
| Blackwater Run | skiff | not yet |
| Repairs | hangar | not yet |
| The Hollow Halls | explore | not yet |
| The Crown Lattice | puzzle | not yet |

A chapter of a type that isn't ported yet shows a card that says so; A carries on to the next
chapter. Chapter select (on the title) starts any chapter; types not on the 3DO yet are grey.

Not in yet: the opening and closing credits (`intro` scripts), the first-person cockpit view
(TAB), the hangar's upgrades (the flight stages use the engine's base values), and the level
designers (they need a keyboard and mouse).

## Playing

| Pad | |
|---|---|
| D-pad | steer and climb/dive (isometric, first person); across the lanes and back/forward (top-down); in a duel walk, up jumps, down crouches, holding away from the opponent blocks (with down: a low block) |
| A | guns; on menus, choose; in a duel a high attack, with down low, with towards a thrust or kick, with away a parry, with up an overhead, in the air a jump attack |
| B | bombs (top-down) or lock-on missiles (first person); in a duel the special move |
| P | turns a story page; starts |
| C | skips the rest of a story |
| X | back to the arcade menu |
| Title: L+R | the autopilot (the engine's `--autoplay`): the stages fly themselves |

## How it works

| File | |
|---|---|
| `src/flight.c` | `mode_flight.c`, `level.c` and `flight_render.c`: the level file, the entities (turrets, fuel, radar, silos and missiles, parked and flying fighters, asteroids, shield pods, the guardian), shots, bombs, lock-on missiles, fuel, checkpoints, view changes, the autopilot, and the three views |
| `src/fight.c` | `mode_fight.c`: the duels; the rules, the AI, hits, blocks, parries, sword clashes, rounds, the Headsman's head; the arena's layers, the fighters part by part, sparks and the HUD |
| `src/doll.c` | `doll.c`: rigs, moves (Catmull-Rom keyframes), the skeleton, the kinetics over it (springs per joint), `.fight` files |
| `src/story.c` | `mode_story.c`: paintings, portraits and typewriter text, page by page |
| `src/main_3do.c` | `main.c`'s application: the title, chapter select, the campaign, game over and victory, toasts |
| `src/cel.c` | images and `.pak` bundles as cels; each frame is one CCB list (the Amiga layer's underlay) |
| `src/gfx.c` | text on the Amiga layer's frame over the cels, in the engine's 8x8 font, redrawn only where it changed |
| `src/snd.c` | the pack's ProTracker modules through ptplayer, and the engine's effects on channels 2 and 3 (as the classic Amiga build does) |
| `src/data.c` | files, `strings.txt`, fixed-point maths, the random numbers |
| `tools/convert.py` | the pack -> `takeme/null_crown/` (see its docstring for the formats) |
| `tools/fightcheck.c` | the duels' rules on the host, AI against AI over many seeds, to hold the port against the engine (below) |
| `tools/sfxdump.c` | the engine's `sfx_synth.c` -> 8-bit samples, compiled on the host by `convert.py` |

**The views.** The engine renders each view as textured 3D quads with a z-buffer. The isometric
and top-down cameras are orthographic and scroll in whole pixels, so here every map cell is one
block image drawn in advance and placed at whole pixels: `convert.py` draws each tile and
height a level uses, with each of the engine's shadow levels, at 10/5/12 pixels per unit along
x/y/z (a 2:1 version of the engine's camera at two thirds of its scale). Pixels go to the face
whose centre they hold, so neighbouring blocks tile without gaps. The isometric view draws the
flat deck first, then far rows to near: raised blocks, barrier curtains (additive) and what
flies, each item moved forward past any lower cells in front of it so that it isn't cut off by
them. The first-person view maps the deck cells onto quads with `MapCel`, fogs far rows with the
pixel processor, and scales sprites by distance.

**The duels.** Each fighter is a paper doll: `convert.py` cuts every body part from its sheet,
rounds the limbs' joint ends as the engine does, bakes in the back limbs' shade and scales it
to 240/270 of the engine's size (the arena's 270 lines fill the 3DO's 240). Each part is then one
cel per frame, turned round its pivot (`cel_spr_axes`: the CCB's axes are the part's rotation,
mirrored when the fighter faces left). A hit flashes the fighter with the pixel processor.
The rules run in the engine's 1/60 s steps (six for every five 3DO frames), with the step
rounded up so that a move's clock lands on its keyframe times as the engine's float clock does;
at 1/50 s, or with the step rounded down, the bouts come out differently. The screen shows
360 of the arena's pixels across, so the fighters may stand at most 290 apart (the engine: 410);
they never get that far apart in practice. Not in: the engine's move list (F1), and what The
Null Crown's duels don't use (shields, nets and lassos, armour, kits, beasts).

`tools/fightcheck.c` plays each duel AI against AI with the 3DO's code on the host, as the
engine's `FIGHT_AUTOTEST` does (the player AI at skill 0.6). Over 8000 bouts each, Ash wins
60.2% against Thorn (the engine: 61.7%) and 59.2% against the Headsman (the engine: 56.1%), and
the hits, blocks, sword clashes and moves of each kind are within a few per cent of the
engine's:

```sh
cc -O1 -w -Itools/host -Isrc -o build/fightcheck tools/fightcheck.c
build/fightcheck takeme/null_crown 2000
```

**Speed.** Logic runs at 50 steps a second (`gfx_steps()` catches up when a frame takes longer).
The isometric stages draw about 17 frames a second in the emulator with the autopilot on
(`./3do test null_crown` reports it), with 450 to 520 cels a frame. The duels draw all 50.

## Updating the data

The disc's data is generated and committed. After changing the pack in an Iso Blaster checkout:

```sh
python3 projects/null_crown/tools/convert.py --iso ~/code/claude_world/iso_blaster
./3do build null_crown && ./3do test null_crown
```

The converter needs Pillow and a host C compiler (for the sound effects).
