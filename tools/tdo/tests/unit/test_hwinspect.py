import unittest

from tdo import hwinspect as hw


class HwTest(unittest.TestCase):
    def peek_of(self, regs):
        return lambda a: regs[a]

    def test_clio_irq_bits(self):
        regs = {hw.CLIO + 0x40: 0x80000011, hw.CLIO + 0x48: 0x0000FF00,
                hw.CLIO + 0x60: 0, hw.CLIO + 0x68: 4}
        d = hw.inspect("irq", self.peek_of(regs))
        self.assertEqual(d["irq0_pending"]["bits"], [0, 4, 31])
        self.assertEqual(d["irq0_mask"]["bits"], list(range(8, 16)))
        self.assertEqual(d["irq1_mask"]["bits"], [2])

    def test_madam_named_fields(self):
        regs = {hw.MADAM + 0x28: 0x20}
        d = hw.inspect("madam", lambda a: regs.get(a, 0))
        self.assertEqual(d["regs"]["statbits"]["bits"], [5])
        self.assertEqual(d["regs"]["revision"], "0x00000000")

    def test_timers_and_missing(self):
        def peek(a):
            if a == hw.CLIO + 0x100:
                return 0x1234
            raise OSError("no hw")
        d = hw.inspect("timers", peek)
        self.assertEqual(d["timers"][0]["count"], 0x1234)
        self.assertIsNone(d["timers"][0]["reload"])
        self.assertEqual(len(d["timers"]), 16)

    def test_bad_chip(self):
        with self.assertRaises(ValueError):
            hw.inspect("dsp", lambda a: 0)

    def test_vdl_chain_and_loop(self):
        mem = {0x1000: (1 << 16) | 0x100, 0x1004: 0x8000, 0x1008: 0x9000, 0x100C: 0x1010,
               0x1010: (1 << 18) | 0x1EF, 0x101C: 0x1000 - 0x1020 + 0x100000000}
        d = hw.decode_vdl(lambda a: mem.get(a, 0), 0x1000)
        self.assertEqual([x["addr"] for x in d], [0x1000, 0x1010])
        self.assertEqual((d[0]["frame"], d[0]["prev"]), (0x8000, None))     # only what bit 16/15 load
        self.assertEqual((d[1]["lines"], d[1]["next"]), (0x1EF, 0x1000))    # relative next


if __name__ == "__main__":
    unittest.main()
