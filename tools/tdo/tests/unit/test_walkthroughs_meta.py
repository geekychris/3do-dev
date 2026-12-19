"""Host-side checks of the committed walkthrough files (Jenkins-safe: no emulator).

Every game that has a walkthrough.inputs must be complete and consistent; games in the docs/games.md
table must map to a project. TDO_REQUIRE_WALKTHROUGHS=1 (set in GitHub CI once all are recorded)
additionally requires one per game.
"""
import os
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

    def test_generated_index_is_current(self):
        p = wt.root() / "docs" / "WALKTHROUGHS.md"
        self.assertTrue(p.is_file(), "run ./3do walkthrough --index")
        self.assertEqual(p.read_text(), wt.index_markdown(), "docs/WALKTHROUGHS.md is stale: ./3do walkthrough --index")

    @unittest.skipUnless(os.environ.get("TDO_REQUIRE_WALKTHROUGHS"), "set TDO_REQUIRE_WALKTHROUGHS=1")
    def test_every_game_has_one(self):
        self.assertEqual(sorted(set(wt.games_in_docs()) - set(wt.games_with_walkthroughs())), [])


class RecordHelpersTest(unittest.TestCase):
    def test_games_section_lookup(self):
        title, para = wt._games_section("ace_pilot")
        self.assertEqual(title, "Ace Pilot")
        self.assertIn("dogfighting", para)
        title2, _ = wt._games_section("ace_pilot2")
        self.assertEqual(title2, "Ace Pilot 2")


if __name__ == "__main__":
    unittest.main()
