import unittest
from types import SimpleNamespace

from tdo.rewind import Rewinder, RewindError


class FakeCore:
    """State = (frame, insns, total); deterministic, the joypad feeds ``total``. 1000 insns a frame."""
    def __init__(self, with_insn=True):
        self.f = self.i = self.total = 0
        self.frame_count = 0
        self.frame_hook = self.mutate_hook = None
        self.halted = False
        self.saves = 0
        self.stop = None
        self.has_insn_count = with_insn
        self.ports = [SimpleNamespace(buttons=0), SimpleNamespace(buttons=0)]

    def insn_count_enable(self, on=True):
        pass

    def insn_count(self):
        return self.i

    def set_insn_count(self, n):
        self.i = n

    def stop_at_insn(self, n):
        self.stop = n

    def step(self, n=1):
        for _ in range(n):
            if self.halted:
                return
            end = self.frame_count * 1000 + 1000
            if self.stop is not None and self.stop < end:
                self.i, self.stop, self.halted = self.stop, None, True
                return
            self.i = end
            self.total += self.ports[0].buttons
            self.f += 1
            self.frame_count += 1
            if self.frame_hook:
                self.frame_hook()

    def save_state(self):
        self.saves += 1
        return b"%d,%d,%d," % (self.f, self.i, self.total) + b"x" * 5000

    def load_state(self, d):
        self.f, self.i, self.total = (int(x) for x in d.split(b",")[:3])
        self.halted = False
        if self.mutate_hook:
            self.mutate_hook()


def recording(**kw):
    c = FakeCore()
    r = Rewinder(c, **kw)
    r.enable()
    return c, r


class RewindTest(unittest.TestCase):
    def test_every_way_of_advancing_is_recorded(self):
        c, r = recording(every=5)
        c.step(23)                   # not through the recorder: e.g. the `step` or `continue` command
        self.assertEqual([s.frame for s in r.snaps], [0, 5, 10, 15, 20])
        self.assertEqual(r.reverse_frames(7), 16)
        self.assertEqual((c.f, c.i, r.status()["frame"]), (16, 16000, 16))
        self.assertEqual(r.snaps[-1].frame, 15)

    def test_replay_repeats_the_recorded_buttons(self):
        c, r = recording(every=10)
        for mask in (1, 2, 4, 8, 16):
            c.ports[0].buttons = mask
            c.step(1)
        c.ports[0].buttons = 99
        r.reverse_frames(2)
        self.assertEqual((c.f, c.total), (3, 7))

    def test_bounded_by_count_and_mb(self):
        c, r = recording(every=1, max_snaps=8)
        c.step(50)
        self.assertEqual(len(r.snaps), 8)
        self.assertLessEqual(len(r.inputs), 9)
        c, r2 = recording(every=1, max_mb=0.0001)
        c.step(10)
        self.assertLessEqual(len(r2.snaps), 2)

    def test_reverse_insn(self):
        c, r = recording(every=5)
        c.step(12)
        self.assertEqual(r.reverse_insns(38), 11)
        self.assertEqual((c.i, c.halted), (12000 - 38, True))

    def test_insn_unsupported_degrades(self):
        c = FakeCore(with_insn=False)
        r = Rewinder(c)
        r.enable()
        c.step(6)
        self.assertFalse(r.status()["insn"])
        with self.assertRaises(RewindError):
            r.reverse_insns(1)
        self.assertEqual(r.reverse_frames(2), 4)

    def test_mutation_clears_history_and_recording_restarts(self):
        c, r = recording()
        c.step(10)
        c.mutate_hook()                          # a memory or register write, a state load, a reset
        self.assertEqual(r.snaps, [])
        with self.assertRaises(RewindError):
            r.reverse_frames(1)
        c.step(1)
        self.assertEqual([s.frame for s in r.snaps], [11])

    def test_enable_while_halted_records_from_the_next_frame(self):
        c = FakeCore()
        c.halted = True
        r = Rewinder(c)
        r.enable()
        self.assertEqual(r.snaps, [])
        c.halted = False
        c.step(1)
        self.assertEqual([s.frame for s in r.snaps], [1])

    def test_before_history(self):
        c, r = recording(every=5, max_snaps=2)
        c.step(20)
        with self.assertRaises(RewindError):
            r.reverse_frames(19)

    def test_disable_unhooks(self):
        c, r = recording()
        r.disable()
        self.assertIsNone(c.frame_hook)
        self.assertIsNone(c.mutate_hook)


if __name__ == "__main__":
    unittest.main()
