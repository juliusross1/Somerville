"""MCP entry point: run six requested recipes and verify the live results.

Requires the authoritative ``font`` and ``params`` bindings. Never saves.
"""
import importlib.util
import json
import os

path = os.path.join(params["repository"], "Somerville Scripts", "recipes", "math_glyphs_recipe_lib.py")
spec = importlib.util.spec_from_file_location("nested_relations_recipe_library", path)
lib = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lib)
path = os.path.join(os.path.dirname(path), "stacked_double_line_relations.py")
spec = importlib.util.spec_from_file_location("nested_relations_arrangement", path)
arrangement = importlib.util.module_from_spec(spec)
spec.loader.exec_module(arrangement)
lib.ACTION_REGISTRY["arrangeStackedDoubleLineRelation"] = lambda font, verbose=False, **kwargs: arrangement.run(font, helpers=lib.__dict__, verbose=verbose, **kwargs)

definitions = [
    ("lessThanAboveGreaterThanAboveDoubleLineEqual", "2A91", 4, None),
    ("greaterThanAboveLessThanAboveDoubleLineEqual", "2A92", 4, None),
    ("doubleLineEqualToOrLessThan", "2A99", 3, None),
    ("doubleLineEqualToOrGreaterThan", "2A9A", 1, "doubleLineEqualToOrLessThan"),
    ("muchless", "226A", 2, None),
    ("muchgreater", "226B", 1, "muchless"),
]
for name in ("less", "greater", "minus", "equal"):
    assert font.glyphs[name] is not None, name
masters = {str(m.id) for m in font.masters}
font.disableUpdateInterface()
try:
    for name, _unicode, _count, _mirror in definitions:
        recipe, _template, _parameters, actions, recipe_path, _template_path = lib.expanded_actions_from_recipe(name+"_recipe.plist")
        print("Recipe:", recipe_path)
        # Use the MCP-provided font binding, even if the active UI tab changes.
        for action in actions:
            lib.run_action(font, action, verbose=True, overwrite_glyphs=True)
        lib.refresh_recipe_spacing(font, [name], verbose=True, defer_spacing=True)
finally:
    font.enableUpdateInterface()
report = []
for name, unicode, count, mirror in definitions:
    glyph = font.glyphs[name]
    assert str(glyph.unicode).upper() == unicode, (name, glyph.unicode)
    assert glyph.export
    assert {str(l.layerId) for l in glyph.layers} == masters, name
    for layer in glyph.layers:
        layer.setNeedsAlignment()
        layer.doAlignComponents()
        assert len(layer.components) == count, (name, layer.name)
        row = dict(glyph=name, layer=str(layer.name), width=float(layer.width), components=count)
        b = layer.bounds
        if mirror:
            component = layer.components[0]
            assert str(component.componentName) == mirror
            assert float(component.transform[0]) < 0
            assert int(component.alignment) != -1
            base = font.glyphs[mirror].layers[layer.associatedMasterId]
            assert abs(float(layer.width-base.width)) < .1
            assert abs(float(b.size.width-base.bounds.size.width)) < .1
            assert abs(float(b.size.height-base.bounds.size.height)) < .1
        elif name == "muchless":
            components = list(layer.components)
            assert [str(c.componentName) for c in components] == ["less", "less"]
            assert all(int(c.alignment) != -1 for c in components)
            assert str(components[1].anchor) == "#exit"
            assert components[1].bounds.origin.x-components[0].bounds.origin.x > 1
            assert abs(components[1].bounds.origin.y-components[0].bounds.origin.y) < .1
            row["offset"] = float(components[1].bounds.origin.x-components[0].bounds.origin.x)
        else:
            assert [str(c.componentName) for c in layer.components] == list(arrangement.BASES[name])
            axis = lib.math_axis_for_layer(font, layer)
            assert abs(b.origin.y+b.size.height/2-axis) < .1, (name, layer.name, "vertical center", b.origin.y+b.size.height/2, axis)
            refs = [c.bounds for c in layer.components]
            centers = [v.origin.x+v.size.width/2 for v in refs]
            assert max(centers)-min(centers) < .1
            minus = font.glyphs["minus"].layers[layer.associatedMasterId]
            equal = font.glyphs["equal"].layers[layer.associatedMasterId]
            bar_gap = max(0.0, (equal.bounds.size.height-2*minus.bounds.size.height)/2)
            names = arrangement.BASES[name]
            measured = []
            for i in range(len(refs)-1):
                clear = refs[i].origin.y-refs[i+1].origin.y-refs[i+1].size.height
                wanted = bar_gap if names[i] == names[i+1] == "minus" else 50
                if name in ("lessThanAboveGreaterThanAboveDoubleLineEqual", "greaterThanAboveLessThanAboveDoubleLineEqual") and i==0:
                    pair=sorted([c.bounds for c in font.glyphs["lessorgreater"].layers[layer.associatedMasterId].components],key=lambda b:b.origin.y,reverse=True)
                    wanted=pair[0].origin.y-pair[1].origin.y-pair[1].size.height
                assert abs(clear-wanted) < .1, (name, layer.name, i, clear, wanted)
                measured.append(float(clear))
            row["clearGaps"] = measured
        report.append(row)
with open(params["report"], "w") as stream:
    json.dump(dict(glyphs=[x[0] for x in definitions], samples=report, failures=[]), stream, indent=2)
print("PASS: six glyphs, 48 master layers; Unicode/export/components/gaps/mirrors verified. No save/export.")
