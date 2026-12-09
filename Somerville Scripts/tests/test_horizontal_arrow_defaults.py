"""Regression checks for the horizontal-arrow migration and proof coverage."""
import ast
import json
from pathlib import Path
import plistlib
import re
from types import ModuleType, SimpleNamespace
import unittest


SCRIPTS = Path(__file__).resolve().parents[1]
ROOT = SCRIPTS.parent
RECIPES = SCRIPTS / "recipes"
ARCHIVE = json.loads((RECIPES / "horizontal_arrow_defaults.json").read_text())
FONT = ROOT / "sources/SomervilleMath.glyphspackage"


class HorizontalArrowDefaultsTests(unittest.TestCase):
    def test_spacing_and_vertical_preservation_report(self):
        report = json.loads((SCRIPTS / "migrations/horizontal_arrow_spacing_report.json").read_text())
        self.assertEqual(len(report["spacing"]), 560)
        self.assertEqual(len(report["preservedVerticalGlyphs"]), 60)
        self.assertEqual(report["removedGlyphCount"], 108)
        for row in report["spacing"]:
            self.assertAlmostEqual(row["oldLSB"], row["newLSB"], places=5)
            self.assertAlmostEqual(row["oldRSB"], row["newRSB"], places=5)

    def test_recipe_sources_are_native_saved_glyphs(self):
        native = RECIPES / "horizontal_arrow_defaults.glyphspackage"
        sources = list((native / "glyphs").glob("*.glyph"))
        self.assertGreaterEqual(len(sources), 100)
        self.assertEqual(len(ARCHIVE["horizontal"]), 64)
        self.assertEqual(len(ARCHIVE["helpers"]), 36)
        for source in sources:
            self.assertEqual(source.read_bytes(), (FONT / "glyphs" / source.name).read_bytes())
            self.assertNotRegex(source.read_text(), r"\.(?:ss17|docked)\b")
        for name in ARCHIVE["horizontal"] + ARCHIVE["helpers"]:
            recipe = plistlib.loads((RECIPES / (name + "_recipe.plist")).read_bytes())
            action = recipe["actions"][0]
            self.assertEqual(action["function"], "buildDoubleTailArrow" if name in ("leftDoubleArrowTail", "rightDoubleArrowTail") else "restoreHorizontalArrowDefaults")
            self.assertEqual(action["arguments"]["glyph"], name)

    def test_deleted_names_are_absent_from_source_and_features(self):
        names = set()
        for source in (FONT / "glyphs").glob("*.glyph"):
            text = source.read_text()
            names.add(re.search(r"^glyphname = (.*);$", text, re.M)[1].strip('"'))
            self.assertNotRegex(text, r"\.(?:ss17|docked)\b")
        self.assertEqual(len(names), 3545)
        self.assertFalse((FONT / "features/ss17.fea").exists())
        self.assertNotIn("tag = ss17;", (FONT / "fontinfo.plist").read_text())
        for source in (RECIPES / "horizontal_arrow_defaults.glyphspackage/glyphs").glob("*.glyph"):
            for reference in re.findall(r"^ref = (.*);$", source.read_text(), re.M):
                self.assertIn(reference.strip('"'), names)

    def test_overwrite_and_master_guards_run_before_loading(self):
        path = RECIPES / "math_glyphs_recipe_lib.py"
        tree = ast.parse(path.read_text())
        tree.body = [node for node in tree.body if not (
            isinstance(node, ast.ImportFrom) and node.module in ("GlyphsApp", "AppKit", "Foundation"))]
        engine = ModuleType("recipes")
        engine.__file__ = str(path)
        exec(compile(tree, str(path), "exec"), engine.__dict__)
        font = SimpleNamespace(masters=[], glyphs={})
        with self.assertRaisesRegex(RuntimeError, "different master set"):
            engine.action_restore_horizontal_arrow_defaults(font)
        font.masters = [SimpleNamespace(id=value) for value in ARCHIVE["masters"]]
        font.glyphs = {"rightArrow": object()}
        engine.glyph_is_empty = lambda glyph: False
        with self.assertRaisesRegex(engine.RecipeStopped, "Overwrite glyphs"):
            engine.action_restore_horizontal_arrow_defaults(font, glyph="rightArrow")

    def test_proof_contains_all_encoded_horizontal_arrows_between_upright_m(self):
        proof = (SCRIPTS / "preview/snippets/Horizontal Arrows.tex").read_text()
        specimens = re.findall(r"\\mathrm\{M\}([^\\{}])\\mathrm\{M\}", proof)
        self.assertEqual(len(set(specimens)), 94)
        self.assertLessEqual(len(proof), 4000)
        import unicodedata
        expected = set()
        for path in (FONT / "glyphs").glob("*.glyph"):
            text = path.read_text()
            match = re.search(r"^unicode = (\d+);$", text, re.M)
            if not match or "export = 0;" in text:
                continue
            character = chr(int(match[1]))
            name = unicodedata.name(character, "")
            if any(word in name for word in ("LEFTWARDS", "RIGHTWARDS", "LEFT RIGHT", "LEFT BARB", "RIGHT BARB")) and ("ARROW" in name or "HARPOON" in name) and not name.startswith(("UPWARDS", "DOWNWARDS")):
                expected.add(character)
        self.assertEqual(set(specimens), expected)


if __name__ == "__main__":
    unittest.main()
