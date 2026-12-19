import unittest

from fakeemu import FakeEmu
from tdo.kernel import KB, N, T, Kernel

KBASE, NAME, TASK_A, TASK_B, NAME_A, NAME_B = 0x1000, 0x2000, 0x3000, 0x3400, 0x2100, 0x2200
RLIST, WLIST, TLIST, FLIST = 0x4000, 0x4100, 0x4200, 0x4300


def empty_list(emu, addr):
    """Exec-style list: anchor at +20 points at its own end marker."""
    emu.w32(addr + 20, addr + 24)


def link(emu, list_addr, nodes, link_off=0):
    prev = list_addr + 20
    for n in nodes:
        emu.w32(prev, n + link_off)
        prev = n + link_off
    emu.w32(prev, list_addr + 24)


def build(with_kernel=True):
    emu = FakeEmu()
    if not with_kernel:
        return emu
    emu.put(NAME, b"kernel\0")
    emu.put(NAME_A, b"shell\0")
    emu.put(NAME_B, b"audio\0")
    emu.w8(KBASE + N["subsys"], 1)
    emu.w8(KBASE + N["type"], 4)
    emu.w32(KBASE + N["name"], NAME)
    emu.w32(KBASE + KB["current_task"], TASK_A)
    emu.w32(KBASE + KB["task_ready_q"], RLIST)
    emu.w32(KBASE + KB["task_wait_q"], WLIST)
    emu.w32(KBASE + KB["tasks"], TLIST)
    emu.w32(KBASE + KB["folio_list"], FLIST)
    emu.w32(KBASE + KB["task_switches"], 77)
    emu.w32(KBASE + KB["max_item"], 9)
    emu.w32(KBASE + KB["mem_end"], 0x1F0000)
    for t, nm in ((TASK_A, NAME_A), (TASK_B, NAME_B)):
        emu.w8(t + N["type"], 5)
        emu.w32(t + N["name"], nm)
    emu.w32(TASK_B + T["launches"], 3)
    emu.w32(TASK_B + T["elapsed"], 2)
    emu.w32(TASK_B + T["elapsed"] + 4, 500)
    for lst in (RLIST, WLIST, TLIST, FLIST):
        empty_list(emu, lst)
    # task list links through Task.link; B is waiting, A is current
    link(emu, TLIST, [TASK_A, TASK_B], T["link"])
    link(emu, WLIST, [TASK_B])
    # the kernel folio is also a folio-list member (node at its own address)
    link(emu, FLIST, [KBASE])
    return emu


class KernelTest(unittest.TestCase):
    def test_find_base(self):
        k = Kernel(build())
        self.assertEqual(k.find_base(), KBASE)

    def test_no_kernel(self):
        k = Kernel(build(with_kernel=False))
        self.assertIsNone(k.find_base())
        with self.assertRaises(RuntimeError):
            k.tasks()
        with self.assertRaises(RuntimeError):
            k.summary()

    def test_tasks(self):
        tasks = Kernel(build()).tasks()
        by = {t["name"]: t for t in tasks}
        self.assertEqual(set(by), {"shell", "audio"})
        self.assertEqual(by["shell"]["state"], "running")
        self.assertEqual(by["audio"]["state"], "waiting")
        self.assertEqual(by["audio"]["launches"], 3)
        self.assertEqual(by["audio"]["cpu_time"], "2.000500s")

    def test_summary(self):
        s = Kernel(build()).summary()
        self.assertEqual(s["current_task"], "shell")
        self.assertEqual(s["task_switches"], 77)
        self.assertEqual(s["max_item"], 9)
        self.assertEqual(s["mem_end"], "0x1f0000")

    def test_folios(self):
        f = Kernel(build()).folios()
        self.assertEqual([x["name"] for x in f], ["kernel"])


if __name__ == "__main__":
    unittest.main()
