import unittest

from fakeemu import FakeEmu
from tdo import osinspect
from tdo.osinspect import OS, OSNotReady, diff


class OSMemoryTest(unittest.TestCase):
    def setUp(self):
        self.emu = FakeEmu()
        self.emu.w32(0x100, 0xFFFFFFFE)
        self.emu.put(0x200, b"hello\0xyz")
        self.os = OS(self.emu)

    def test_readers(self):
        self.assertEqual(self.os.u32(0x100), 0xFFFFFFFE)
        self.assertEqual(self.os.s32(0x100), -2)
        self.assertEqual(self.os.u8(0x100), 0xFF)
        self.assertEqual(self.os.cstr(0x200), "hello")

    def test_out_of_range(self):
        self.assertEqual(self.os.u32(-4), 0)
        self.assertEqual(self.os.u32(osinspect.RAM_END), 0)
        self.assertEqual(self.os.u8(osinspect.RAM_END), 0)
        self.assertIsNone(self.os.cstr(0))
        self.assertIsNone(self.os.cstr(osinspect.RAM_END))

    def test_not_ready(self):
        with self.assertRaises(OSNotReady):
            self.os.kb()


def snap(frame, t, items, tasks, mem):
    return {"frame": frame, "time": t, "items": items, "tasks": tasks, "memory": mem}


def item(typ, owner):
    return {"type": typ, "owner_name": owner}


class DiffTest(unittest.TestCase):
    def test_diff(self):
        a = snap(10, 1.0,
                 {1: item("Task", "kernel"), 2: item("Semaphore", "game")},
                 {1: {"name": "game", "cpu_ms": 100, "owned_pages": 4, "state": "ready"}},
                 {"free": 1000, "vram": 500})
        b = snap(70, 2.5,
                 {1: item("Task", "kernel"), 3: item("Message", "game"), 4: item("Message", "game")},
                 {1: {"name": "game", "cpu_ms": 160, "owned_pages": 6, "state": "waiting"}},
                 {"free": 900, "vram": 500})
        d = diff(a, b)
        self.assertEqual(d["frames"], 60)
        self.assertEqual(d["seconds"], 1.5)
        self.assertEqual({i["item"] for i in d["items_created"]}, {3, 4})
        self.assertEqual([i["item"] for i in d["items_deleted"]], [2])
        self.assertEqual(d["net_by_type"], {"Message (game)": 2, "Semaphore (game)": -1})
        self.assertEqual(d["tasks"], [{"item": 1, "name": "game", "cpu_ms": 60,
                                       "pages": 2, "state": "waiting"}])
        self.assertEqual(d["free_bytes_delta"], {"free": -100, "vram": 0})

    def test_unchanged_state_is_none_and_balanced_items_drop_out(self):
        a = snap(0, 0, {1: item("Message", "g")},
                 {1: {"name": "t", "cpu_ms": 5, "owned_pages": 1, "state": "ready"}}, {})
        b = snap(1, 0, {2: item("Message", "g")},
                 {1: {"name": "t", "cpu_ms": 5, "owned_pages": 1, "state": "ready"}}, {})
        d = diff(a, b)
        self.assertEqual(d["net_by_type"], {})
        self.assertIsNone(d["tasks"][0]["state"])


if __name__ == "__main__":
    unittest.main()
