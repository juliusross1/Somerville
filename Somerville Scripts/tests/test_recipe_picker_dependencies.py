"""Check picker summaries without opening the Glyphs/Vanilla window."""
import ast
import os
from pathlib import Path
import plistlib
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


PICKER = Path(__file__).resolve().parents[1] / "math_glyphs_recipe_picker.py"


class PickerDependencyTests(unittest.TestCase):
    def test_three_bucket_outputs_include_complete_bulk_and_single_scopes(self):
        tree=ast.parse(PICKER.read_text())
        functions={"unique_names","created_glyph_names"}
        module=ast.Module(body=[node for node in tree.body
                               if isinstance(node,ast.FunctionDef) and node.name in functions],
                          type_ignores=[])
        namespace={}
        exec(compile(module,str(PICKER),"exec"),namespace)
        created=namespace["created_glyph_names"]
        for args,expected in ((dict(glyph="rightArrow"),["rightArrow"]),
                              (dict(glyphs=["leftArrow","rightArrow"]),["leftArrow","rightArrow"])):
            actions=[dict(type="call",function="buildThreeBucketHorizontalArrows",arguments=args)]
            self.assertEqual(created("unused",actions),expected)

    def test_summary_only_looks_up_recipe_outputs(self):
        actions = [
            dict(type="call", function="createGlyph", arguments=dict(glyph="result")),
            dict(type="call", function="addComponent", arguments=dict(component="source")),
        ]
        lookup = Mock(return_value=None)
        library = SimpleNamespace(
            expanded_actions_from_recipe=lambda name: (None, None, None, actions),
            glyph_for_name=lookup,
        )
        font = object()
        namespace = dict(math_glyphs_recipe_lib=library, Glyphs=SimpleNamespace(font=font),
                         os=os, plistlib=plistlib, RECIPE_DIR=PICKER.parent / "recipes",
                         RUNNABLE_RECIPE_KINDS=("recipe", "macro"),
                         colored_export_status=lambda text, state: text)
        functions = {"load_recipe_summary", "unique_names", "created_glyph_names",
                     "export_existence_status"}
        tree = ast.parse(PICKER.read_text())
        module = ast.Module(body=[node for node in tree.body
                                  if isinstance(node, ast.FunctionDef) and node.name in functions],
                            type_ignores=[])
        exec(compile(module, str(PICKER), "exec"), namespace)
        summary = namespace["load_recipe_summary"]("timesIntegral_recipe.plist")
        self.assertEqual(summary["status"], "ready")
        self.assertEqual(summary["exportState"], "missing")
        lookup.assert_called_once_with(font, "result")


if __name__ == "__main__":
    unittest.main()
