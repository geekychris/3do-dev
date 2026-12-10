"""Iso Blaster: The Null Crown test (./3do test null_crown).

Played in the emulator with the pad and the game's autopilot (L+R on the title: the engine's
--autoplay): the title, the prologue's story card, the whole of the first stage (isometric) to
STAGE CLEAR, the second (first person), then after a restart the third (top-down) from chapter
select until a bomb hits a ground target, then after another restart the duel with Thorn
(chapter 10), the AI fighting for Ash too, until the match is decided and the campaign goes on.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "tdo" / "src"))
from tdo.porttest import PortTest


def expect(t, text, frames, label):
    c = t.emu.log_cursor()
    return t.check(label, t.emu.run_until_log(text, frames, since=c), t.log_tail())


t = PortTest("null_crown")
t.boot()
t.wait_log("NC: ready chapters=21", 600, "the campaign has 21 chapters")
t.play(frames=60)
t.shot("title", min_colours=60)

t.start(["L", "R"], expect="NC: autoplay=1")
t.play(frames=20)
t.start(["A"], expect="NC: story story/prologue.txt pages=6")
expect(t, "NC: story page 2/6", 900, "the story turns its pages")
t.shot("story", min_colours=60)
t.start(["C"], expect="NC: flight Outer Rampart rows=270 view=0")   # chapter 2, isometric
t.play(frames=500)
t.shot("iso", min_colours=40)
t.check_game_speed(min_steps=45)
t.report_fps()
expect(t, "NC: flight cleared", 9000, "the autopilot clears stage 1")
expect(t, "NC: flight The Drift rows=260 view=2", 600, "stage 2 loads (first person)")
t.play(frames=900)
t.shot("fpv", min_colours=20)
t.quit()

# the game starts again after X; chapter select -> Scar Canyon (chapter 14, top-down)
t.wait_log("NC: ready chapters=21", 1500, "restarts")
t.play(frames=30)
t.start(["L", "R"], expect="NC: autoplay=1")
t.play(frames=10)
t.press(["DOWN"])
t.press(["A"])
for _ in range(13):
    t.press(["DOWN"])
t.start(["A"], expect="NC: flight Scar Canyon rows=280 view=1")   # chapter 14, top-down
expect(t, "NC: flight bomb hit", 3000, "a bomb hits a ground target")
t.shot("plan", min_colours=20)
t.quit()

# the duel: chapter select -> Thorn (chapter 10)
t.wait_log("NC: ready chapters=21", 1500, "restarts")
t.play(frames=30)
t.start(["L", "R"], expect="NC: autoplay=1")
t.play(frames=10)
t.press(["DOWN"])
t.press(["A"])
for _ in range(9):
    t.press(["DOWN"])
t.start(["A"], expect="NC: fight THORN ASH VEY vs THORN")
t.play(frames=420)
t.shot("fight", min_colours=60)
t.check_game_speed(min_steps=45)
t.report_fps()
expect(t, "NC: fight round 1 ->", 6000, "a round of the duel is won")
expect(t, "NC: fight match won by", 30000, "the duel is decided")
expect(t, "NC: story story/canyon.txt", 40000, "Ash wins it and the campaign goes on")
t.finish()
