import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tdo import disasm


class AnnotTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "projects" / "p").mkdir(parents=True)
        self.p = mock.patch.object(disasm, "_root", lambda: self.root)
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def path(self):
        return self.root / "projects" / "p" / "disasm.json"

    def test_update_sorted_and_atomic(self):
        disasm.update_annotations("p", "abc", label=(0x20, "zeta"))
        disasm.update_annotations("p", "abc", label=(0x10, "alpha"), comment=(0x10, "hi"))
        d = json.loads(self.path().read_text())
        self.assertEqual(list(d["labels"]), ["0x00000010", "0x00000020"])
        self.assertEqual(d["comments"]["0x00000010"], "hi")
        self.assertEqual(d["image_sha1"], "abc")
        self.assertEqual([f.name for f in self.path().parent.iterdir()], ["disasm.json"])
        disasm.update_annotations("p", "abc", label=(0x10, None))
        self.assertNotIn("0x00000010", json.loads(self.path().read_text())["labels"])

    def test_unknown_keys_preserved(self):
        self.path().write_text(json.dumps({"version": 1, "future": {"x": 1}}))
        disasm.update_annotations("p", "s", label=(4, "a"))
        self.assertEqual(json.loads(self.path().read_text())["future"], {"x": 1})

    def test_newer_version_readonly(self):
        self.path().write_text(json.dumps({"version": 9, "labels": {}}))
        d, warns = disasm.load_annotations("p")
        self.assertTrue(d["_readonly"])
        self.assertTrue(warns)
        with self.assertRaises(disasm.DisasmError):
            disasm.update_annotations("p", "s", label=(4, "a"))
        self.assertEqual(json.loads(self.path().read_text())["version"], 9)

    def test_sha_mismatch_warns_only(self):
        disasm.update_annotations("p", "aaa", label=(4, "a"))
        d, warns = disasm.load_annotations("p", "bbb")
        self.assertEqual(len(warns), 1)
        self.assertEqual(d["labels"]["0x00000004"], "a")

    def test_invalid_labels(self):
        for bad in ("", "1abc", "has space", "a-b", "r0", "pc", "DCD", "x" * 80):
            with self.assertRaises(disasm.DisasmError, msg=bad):
                disasm.check_label(bad)
        disasm.check_label("my_label1")

    def test_name_validation(self):
        for bad in ("../x", "a/b", "", "a b", ".."):
            with self.assertRaises(disasm.DisasmError):
                disasm.check_name(bad)

    def test_non_project_goes_to_build(self):
        self.assertEqual(disasm.annotation_path("other"), self.root / "build" / "disasm" / "other.json")

    def test_load_file_confined(self):
        outside = Path(tempfile.gettempdir()) / "x.bin"
        outside.write_bytes(b"\0" * 8)
        with self.assertRaises(disasm.DisasmError):
            disasm.load_file(outside)
        inside = self.root / "a.bin"
        inside.write_bytes(b"\0" * 8)
        self.assertEqual(disasm.load_file(inside, 0x1000).base, 0x1000)

    def test_bad_region(self):
        with self.assertRaises(disasm.DisasmError):
            disasm.update_annotations("p", "s", region={"start": 8, "end": 4, "type": "code"})


if __name__ == "__main__":
    unittest.main()
