import unittest

from tdo.control import ProtocolError, _buttons, _hexdump


class ControlHelpersTest(unittest.TestCase):
    def test_hexdump_layout(self):
        out = _hexdump(0x1000, b"AB\x00" + bytes(range(0x20, 0x30)))
        lines = out.split("\n")
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("00001000  41 42 00 20"))
        self.assertTrue(lines[0].endswith("AB. !\"#$%&'()*+,"))
        self.assertTrue(lines[1].startswith("00001010  "))

    def test_buttons(self):
        self.assertEqual(_buttons(None), [])
        self.assertEqual(_buttons(""), [])
        self.assertEqual(_buttons("a+b"), ["A", "B"])
        self.assertEqual(_buttons(["a", "p"]), ["A", "P"])

    def test_unknown_button(self):
        with self.assertRaises(ValueError) as cm:
            _buttons("nonsense")
        self.assertIn("unknown button", str(cm.exception))

    def test_protocol_error_is_runtime_error(self):
        self.assertTrue(issubclass(ProtocolError, RuntimeError))


if __name__ == "__main__":
    unittest.main()
