#MenuTitle: Rebuild Geometric Proportion with Minus Corner Anchors
"""Copy equal's corner offsets to minus, remove old corners, rebuild U+223A.

Runs in Glyphs; changes remain unsaved.
"""
from pathlib import Path
import importlib.util
import math
from GlyphsApp import Glyphs, GSAnchor

library = Path(__file__).resolve().parents[1] / 'recipes' / 'math_glyphs_recipe_lib.py'
spec = importlib.util.spec_from_file_location('geometric_recipe_lib', str(library))
lib = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lib)
font = globals().get('font') or Glyphs.font
if font is None:
    raise RuntimeError('No font open')
minus, equal, dot = (font.glyphs[n] for n in ('minus', 'equal', 'mathdot'))
if any(g is None for g in (minus, equal, dot)):
    raise RuntimeError('Missing minus, equal, or mathdot')
names = ('center_topleft', 'center_topright', 'center_bottomleft', 'center_bottomright')
old_names = ('topleft', 'topright', 'bottomleft', 'bottomright')
plan = []
for layer in minus.layers:
    if not (layer.isMasterLayer or layer.isSpecialLayer):
        continue
    reference = lib.matching_layer(equal, layer)
    dl = lib.matching_layer(dot, layer)
    if reference is None or dl is None or dl.anchors['_center'] is None:
        raise RuntimeError('Missing equal/mathdot reference: ' + layer.name)
    mb, eb = layer.bounds, reference.bounds
    anchors = []
    for name in names:
        anchor = reference.anchors[name]
        if anchor is None:
            raise RuntimeError('Missing equal anchor ' + name + ': ' + reference.name)
        right, top = name.endswith('right'), name.startswith('center_top')
        ex = eb.origin.x + (eb.size.width if right else 0)
        ey = eb.origin.y + (eb.size.height if top else 0)
        mx = mb.origin.x + (mb.size.width if right else 0)
        my = mb.origin.y + (mb.size.height if top else 0)
        position = (float(mx + anchor.position.x - ex), float(my + anchor.position.y - ey))
        if not all(math.isfinite(v) for v in position):
            raise RuntimeError('Non-finite anchor position')
        anchors.append((name, position))
    plan.append((layer, anchors))
font.disableUpdateInterface()
try:
    for layer, anchors in plan:
        for name, position in anchors:
            anchor = layer.anchors[name]
            if anchor is None:
                layer.anchors.append(GSAnchor(name, position))
            else:
                anchor.position = position
        for name in old_names:
            if layer.anchors[name] is not None:
                del layer.anchors[name]
    lib.run_recipe('geometricproportion_recipe.plist', verbose=True, overwrite_glyphs=True)
    for layer, anchors in plan:
        assert all(layer.anchors[n] is None for n in old_names)
        for name, position in anchors:
            a = layer.anchors[name]
            assert max(abs(a.position.x-position[0]), abs(a.position.y-position[1])) < .001
    for layer in font.glyphs['geometricproportion'].layers:
        components = list(layer.components)
        assert [str(c.componentName) for c in components] == ['minus'] + ['mathdot']*4
        assert [str(c.anchor) for c in components[1:]] == list(names)
        assert all(int(c.alignment) != -1 for c in components)
        ml = lib.matching_layer(minus, layer)
        dl = lib.matching_layer(dot, layer)
        for component, name in zip(components[1:], names):
            a, b = ml.anchors[name], dl.anchors['_center']
            expected = lib.transformed_point(components[0], (a.position.x, a.position.y))
            actual = lib.transformed_point(component, (b.position.x, b.position.y))
            assert max(abs(x-y) for x,y in zip(actual,expected)) < 1.01, (layer.name,name,actual,expected)
        assert abs(layer.width-ml.width) < 1.01, (layer.name,'advance')
        print('Verified:', layer.name, 'four anchor attachments; width', layer.width)
    print('Verified minus corner anchors and geometricproportion attachments. Changes unsaved.')
finally:
    font.enableUpdateInterface()
