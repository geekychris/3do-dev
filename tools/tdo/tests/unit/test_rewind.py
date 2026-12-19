import unittest

from tdo.rewind import Rewinder, RewindError


class FakeCore:
    """State = (frame, insns); deterministic."""
    def __init__(self, with_insn=True):
        self.f, self.i = 0, 0
        self.halted = False
        self.saves = 0
        if with_insn:
            self.insn_count = lambda: self.i

    def step(self, n=1):
        for _ in range(n):
            self.f += 1
            self.i += 1000

    def stepi(self, n=1):
        self.i += n
        return {"halted": True, "reason": "step", "pc": self.i}

    def save_state(self):
        self.saves += 1
        return b"%d,%d," % (self.f, self.i) + b"x" * 5000

    def load_state(self, d):
        a, b = d.split(b",")[:2]
        self.f, self.i = int(a), int(b)


class RewindTest(unittest.TestCase):
    def test_snapshots_on_boundaries_and_reverse(self):
        c = FakeCore()
        r = Rewinder(c, every=5)
        r.enable()
        r.run(23)
        self.assertEqual([s.frame for s in r.snaps], [0, 5, 10, 15, 20])
        self.assertEqual(r.reverse_frames(7), 16)
        self.assertEqual((c.f, c.i), (16, 16000))
        self.assertEqual([s.frame for s in r.snaps][-1], 15)

    def test_determinism(self):
        c = FakeCore()
        r = Rewinder(c, every=4)
        r.enable()
        r.run(30)
        end = (c.f, c.i)
        r.reverse_frames(11)
        r.run(11)
        self.assertEqual((c.f, c.i), end)

    def test_bounded_by_count_and_mb(self):
        c = FakeCore()
        r = Rewinder(c, every=1, max_snaps=8)
        r.enable()
        r.run(50)
        self.assertEqual(len(r.snaps), 8)
        r2 = Rewinder(FakeCore(), every=1, max_mb=0.0001)
        r2.enable()
        r2.run(10)
        self.assertLessEqual(len(r2.snaps), 2)

    def test_reverse_insn(self):
        c = FakeCore()
        r = Rewinder(c, every=5)
        r.enable()
        r.run(12)
        c.stepi(37)
        out = r.reverse_insns(38)
        self.assertEqual(c.i, 12000 + 37 - 38)

    def test_insn_unsupported_degrades(self):
        c = FakeCore(with_insn=False)
        r = Rewinder(c)
        r.enable()
        r.run(6)
        self.assertFalse(r.status()["insn"])
        with self.assertRaises(RewindError):
            r.reverse_insns(1)
        self.assertEqual(r.reverse_frames(2), 4)

    def test_mutation_clears_history(self):
        c = FakeCore()
        r = Rewinder(c)
        r.enable()
        r.run(10)
        r.invalidate()
        self.assertEqual(r.snaps, [])
        with self.assertRaises(RewindError):
            r.reverse_frames(1)
        r.run(1)                     # restarts recording
        self.assertEqual(len(r.snaps), 1)

    def test_not_while_halted(self):
        c = FakeCore()
        c.halted = True
        with self.assertRaises(RewindError):
            Rewinder(c).enable()

    def test_before_history(self):
        c = FakeCore()
        r = Rewinder(c, every=5, max_snaps=2)
        r.enable()
        r.run(20)
        with self.assertRaises(RewindError):
            r.reverse_frames(19)


if __name__ == "__main__":
    unittest.main()
