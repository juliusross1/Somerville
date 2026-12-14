"""Keep upright mask sources separate from the archived slanted design."""
import ast
from contextlib import nullcontext
from pathlib import Path
import plistlib
from types import SimpleNamespace
import unittest


RECIPES = Path(__file__).resolve().parents[1] / "recipes"
PATH = RECIPES / "math_glyphs_recipe_lib.py"
TREE = ast.parse(PATH.read_text())


class MaskRecipeTests(unittest.TestCase):
    def map_layers(self, has_axis=False, fallback=True):
        axis = SimpleNamespace(axisTag="INSL", axisId="insl")
        layers = [SimpleNamespace(attributes={"coordinates": {"insl": value}},
                                  components=[SimpleNamespace(componentName="new", smartComponentValues={})])
                  for value in (0, 100)]
        source = object()
        old = object()
        font = SimpleNamespace(axes=[axis], glyphs={"target": SimpleNamespace(layers=layers),
                                                 "new": source, "old": old})
        namespace = dict(
            master_for_layer=lambda font, layer: SimpleNamespace(axes=[0]),
            smart_axis_for_name=lambda glyph, name: "slant" if glyph is old or has_axis else None,
            axis_identifier=lambda value: value,
            defer_component_alignment=lambda layer: nullcontext(),
        )
        node = next(n for n in TREE.body if isinstance(n, ast.FunctionDef)
                    and n.name == "action_map_layer_axis_to_component")
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(PATH), "exec"), namespace)
        action = namespace["action_map_layer_axis_to_component"]
        args = dict(glyph="target", fontAxis="INSL", component="new", componentAxis="slant")
        if fallback:
            args["fallbackComponent"] = "old"
        return action, font, layers, args

    def test_height_only_source_keeps_upright_and_uses_archived_slanted_source(self):
        action, font, layers, args = self.map_layers()
        action(font, **args)
        self.assertEqual(layers[0].components[0].componentName, "new")
        self.assertEqual(layers[0].components[0].smartComponentValues, {})
        self.assertEqual(layers[1].components[0].componentName, "old")
        self.assertEqual(layers[1].components[0].smartComponentValues, {"slant": 100})

    def test_full_smart_source_still_maps_both_poles(self):
        action, font, layers, args = self.map_layers(has_axis=True)
        action(font, **args)
        self.assertEqual([l.components[0].componentName for l in layers], ["new", "new"])
        self.assertEqual([l.components[0].smartComponentValues for l in layers],
                         [{"slant": 0}, {"slant": 100}])

    def test_missing_axis_without_fallback_fails_before_editing(self):
        action, font, layers, args = self.map_layers(fallback=False)
        with self.assertRaisesRegex(RuntimeError, "no smart axis"):
            action(font, **args)
        self.assertEqual([l.components[0].smartComponentValues for l in layers], [{}, {}])

    def test_recipe_resolves_masks_and_declares_archived_source(self):
        recipe = plistlib.loads((RECIPES / "rectangularLineIntegral_recipe.plist").read_bytes())
        actions = {a["function"]: a["arguments"] for a in recipe["actions"]}
        self.assertIn("expandMaskedRectangularIntegral", actions)
        self.assertNotIn("expandIntegralWithBullet", actions)
        for name in ("mapLayerAxisToComponent", "expandMaskedRectangularIntegral"):
            self.assertEqual(actions[name]["fallbackComponent"],
                             "_smart.rectangularLineIntegral.original")


if __name__ == "__main__":
    unittest.main()
