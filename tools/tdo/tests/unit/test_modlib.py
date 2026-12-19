import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "modgen"))
import modlib  # noqa: E402


class ModlibTest(unittest.TestCase):
    def test_note_index(self):
        self.assertEqual(modlib.note_index("C-1"), 0)
        self.assertEqual(modlib.note_index("C-2"), 12)

    def test_roundtrip(self):
        for i in range(36):
            self.assertEqual(modlib.note_index(modlib.note_name(i)), i)

    def test_transpose(self):
        self.assertEqual(modlib.transpose("C-1", 12), "C-2")

    def test_note_out_of_range(self):
        with self.assertRaises(ValueError):
            modlib.note_name(36)

    def test_melody(self):
        self.assertEqual(modlib.m("E-2:4 .:2 ^:2", unit=2),
                         [("E-2", 8), (None, 4), ("^", 4)])
        self.assertEqual(modlib.m("C-1"), [("C-1", 1)])

    def test_samples(self):
        k = modlib.kick()
        data, loop_start, loop_len = k
        self.assertIsInstance(data, bytes)
        self.assertGreater(len(data), 0)
        self.assertEqual(len(data) % 2, 0)
        h = modlib.hat()
        mixed = modlib.mix(k, h)
        self.assertIsInstance(mixed[0], bytes)
        self.assertGreaterEqual(len(mixed[0]), len(data))
        self.assertNotEqual(mixed[0][:len(data)], data)


if __name__ == "__main__":
    unittest.main()
