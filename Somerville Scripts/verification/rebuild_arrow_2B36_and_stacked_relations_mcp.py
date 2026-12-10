"""Run three authorized recipes and verify geometry. No save or export."""
import importlib.util
import json
import os
ROOT = os.path.join(params['repository'], 'Somerville Scripts')

def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, relative))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

lib = load('rebuild_parts_recipes', 'recipes/math_glyphs_recipe_lib.py')
mirror = load('verify_mirror_parts', 'arrows/mirrored_horizontal_parts.py')
relations = ('lessThanAboveGreaterThanAboveDoubleLineEqual', 'greaterThanAboveLessThanAboveDoubleLineEqual')
for name in ('leftTwoHeadedArrowFromBar', *relations):
    recipe, _, _, actions, _, _ = lib.expanded_actions_from_recipe(name + '_recipe.plist')
    for action in actions:
        lib.run_action(font, action, verbose=True, overwrite_glyphs=True)
    lib.refresh_recipe_spacing(font, [name], defer_spacing=True)
checks = []
for name, wanted in zip(relations, (('less','greater','minus','minus'), ('greater','less','minus','minus'))):
    for layer in font.glyphs[name].layers:
        layer.doAlignComponents()
        components = list(layer.components)
        assert tuple(str(c.componentName) for c in components) == wanted
        assert all(c.alignment == -1 for c in components)
        bounds = [c.bounds for c in components]
        centers = [b.origin.y + b.size.height/2 for b in bounds]
        assert all(a > b for a,b in zip(centers, centers[1:])), (name,layer.name,centers)
        for i in (1,2):
            assert bounds[i].origin.y >= bounds[i+1].origin.y + bounds[i+1].size.height, (name,layer.name,'bars must be below comparisons')
        axis = lib.math_axis_for_layer(font, layer)
        b = layer.bounds
        assert abs(b.origin.y+b.size.height/2-axis) < .02, (name,layer.name,'axis',str(b),axis)
        mid = layer.associatedMasterId
        equal, minus = font.glyphs['equal'].layers[mid], font.glyphs['minus'].layers[mid]
        expected_bar_gap = max(0., (equal.bounds.size.height-2*minus.bounds.size.height)/2)
        bar_gap = bounds[2].origin.y-bounds[3].origin.y-bounds[3].size.height
        assert abs(bar_gap-expected_bar_gap) < .02
        pair = sorted([c.bounds for c in font.glyphs['lessorgreater'].layers[mid].components],key=lambda b:b.origin.y,reverse=True)
        gap = pair[0].origin.y-pair[1].origin.y-pair[1].size.height
        actual = bounds[0].origin.y-bounds[1].origin.y-bounds[1].size.height
        assert abs(gap-actual) < .02, (name,layer.name,gap,actual)
        checks.append(dict(glyph=name,master=str(layer.name),topToBottom=list(wanted),comparisonGap=actual,barGap=bar_gap))
print('VERIFIED relation order and spacing on',len(checks),'master layers')
report = dict(relations=checks,arrow=mirror.verify(font))
with open(params['report'],'w') as stream:json.dump(report,stream,indent=2)
