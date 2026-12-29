"""Host-side checks of the committed walkthrough files (Jenkins-safe: no emulator).

Every game that has a walkthrough.inputs must be complete and consistent; games in the docs/games.md
table must map to a project and have a walkthrough.
"""
import re
import unittest

from tdo import walkthrough as wt


def _c_strings(root, game):
    """The C string literals of GAME's source, its disc text files and the shared sdk/amiga* layers."""
    dirs = [root / "projects" / game / "src", *(root / "sdk").glob("amiga*/src"),
            *(root / "sdk").glob("amiga*/include")]
    for d in dirs:
        for p in (p for p in d.rglob("*") if p.suffix in (".c", ".h", ".cpp")):
            yield from re.findall(r'"((?:[^"\\\n]|\\.)*)"', p.read_text(errors="replace"))
    for p in (root / "projects" / game / "takeme").rglob("*.txt"):
        yield p.read_text(errors="replace")


class MetaTest(unittest.TestCase):
    def test_games_table_maps_to_projects(self):
        games = wt.games_in_docs()
        self.assertGreater(len(games), 30)
        projects = {d.name for d in (wt.root() / "projects").iterdir() if d.is_dir()}
        self.assertEqual([g for g in games if g not in projects], [])

    def test_every_game_has_a_walkthrough(self):
        have = set(wt.games_with_walkthroughs())
        self.assertEqual([g for g in wt.games_in_docs() if g not in have], [])

    def test_hand_written_scripts_check_something(self):
        for g in wt.games_in_docs():
            with self.subTest(game=g):
                doc = wt.load(g)
                lines = [s["expect"] for s in doc["steps"] if "expect" in s]
                if doc["end"]["log"] not in lines:
                    lines.append(doc["end"]["log"])
                self.assertTrue(any("ready" in x for x in lines), "no ready line")
                self.assertTrue([x for x in lines if "ready" not in x and x != "AMIGA3DO: exit"]
                                or doc["end"]["log"] == "AMIGA3DO: exit", "nothing checked after boot")

    def test_expected_lines_come_from_the_source(self):
        for g in wt.games_in_docs():
            doc = wt.load(g)
            text = "\n".join(_c_strings(wt.root(), g))
            for line in [s["expect"] for s in doc["steps"] if "expect" in s] + [doc["end"]["log"]]:
                for part in re.split(r"[\s=]+", line):
                    if re.search("[A-Za-z]", part):
                        with self.subTest(game=g, fragment=part):
                            self.assertIn(part, text, f"{g}: {line!r}: {part!r} is in no source string")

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
