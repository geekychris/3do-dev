"""Host-side checks of the committed walkthrough files (Jenkins-safe: no emulator).

Every game that has a walkthrough.inputs must be complete and consistent; games in the docs/games.md
table must map to a project. Per-game coverage is not required here: it is tracked in RETROKIT-25.
"""
import re
import unittest

from tdo import walkthrough as wt


class MetaTest(unittest.TestCase):
    def test_games_table_maps_to_projects(self):
        games = wt.games_in_docs()
        self.assertGreater(len(games), 30)
        projects = {d.name for d in (wt.root() / "projects").iterdir() if d.is_dir()}
        self.assertEqual([g for g in games if g not in projects], [])

    def test_recorded_walkthroughs_are_complete(self):
        for g in wt.games_with_walkthroughs():
            with self.subTest(game=g):
                d = wt.project_dir(g)
                doc = wt.load(g)                                  # schema, monotonic frames, captions
                md = (d / "WALKTHROUGH.md").read_text()
                for sec in wt.REQUIRED_SECTIONS:
                    self.assertRegex(md, rf"(?m)^#+\s+{re.escape(sec)}\b", f"{g}: missing section {sec}")
                shots = re.findall(r"\]\((screenshots/[^)\s]+)\)", md)
                self.assertTrue(shots, f"{g}: no screenshots referenced")
                for s in shots:
                    self.assertTrue((d / s).is_file(), f"{g}: {s} missing")
                self.assertTrue(doc["iso"].startswith("build/"))

    def test_hello_walkthrough_recorded(self):
        import os
        if "hello" not in wt.games_with_walkthroughs():
            if os.environ.get("TDO_REQUIRE_WALKTHROUGHS"):
                self.fail("hello walkthrough not recorded")
            self.skipTest("hello walkthrough not recorded yet: run `./3do walkthrough record hello` "
                          "(needs Docker, BIOS, core) and commit projects/hello/{walkthrough.inputs,WALKTHROUGH.md,screenshots}")
        doc = wt.load("hello")
        self.assertEqual(doc["end"]["log"], "hello: A pressed")
        self.assertTrue(all(s["caption"] for s in doc["steps"]))
        self.assertTrue((wt.project_dir("hello") / "WALKTHROUGH.md").is_file())
        self.assertTrue((wt.project_dir("hello") / "screenshots" / "hello.png").is_file())

    def test_generated_index_is_current(self):
        p = wt.root() / "docs" / "WALKTHROUGHS.md"
        self.assertTrue(p.is_file(), "run ./3do walkthrough --index")
        self.assertEqual(p.read_text(), wt.index_markdown(), "docs/WALKTHROUGHS.md is stale: ./3do walkthrough --index")


class RecordHelpersTest(unittest.TestCase):
    def test_games_section_lookup(self):
        title, para = wt._games_section("ace_pilot")
        self.assertEqual(title, "Ace Pilot")
        self.assertIn("dogfighting", para)
        title2, _ = wt._games_section("ace_pilot2")
        self.assertEqual(title2, "Ace Pilot 2")


if __name__ == "__main__":
    unittest.main()
