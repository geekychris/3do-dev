"""Window.render's throttle, without pygame or a display."""
import unittest
from unittest import mock

from tdo import window


def make_window(mode):
    w = window.Window.__new__(window.Window)
    w.pg = mock.Mock()
    w.s = mock.Mock(mode=mode)
    w.s.emu.frame.return_value = None
    w.s.emu.frame_count = 1
    w.s.emu.halted = False
    w.screen, w.font = mock.Mock(), mock.Mock()
    w.osd, w.osd_until = "", 0.0
    w.caption, w.caption_until = "", 0.0
    w.last_render, w.last_frame = 0.0, None
    return w


class RenderThrottleTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(window.time, "time", return_value=1000.0)
        p.start()
        self.addCleanup(p.stop)

    def flips(self, mode, frames):
        """display.flip count after rendering at each of FRAMES with no time passing."""
        w = make_window(mode)
        for f in frames:
            w.s.emu.frame_count = f
            w.render()
        return w.pg.display.flip.call_count

    def test_paused_new_frame_is_drawn(self):
        self.assertEqual(self.flips("paused", [1, 2, 3]), 3)

    def test_paused_same_frame_is_throttled(self):
        self.assertEqual(self.flips("paused", [1, 1]), 1)

    def test_running_stays_throttled(self):
        self.assertEqual(self.flips("running", [1, 2]), 1)


if __name__ == "__main__":
    unittest.main()
