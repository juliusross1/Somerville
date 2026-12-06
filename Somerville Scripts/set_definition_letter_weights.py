# Set component interpolation weights only; do not save the font.
import json

def value(obj, key):
    v = getattr(obj, key)
    return v() if callable(v) else v

def weight_axis(glyph):
    local = [a for a in glyph.axes if str(value(a, 'axisTag')) == 'wght']
    matches = local or [a for a in font.axes if str(value(a, 'axisTag')) == 'wght']
    assert len(matches) == 1, 'Expected one weight axis for ' + glyph.name
    return matches[0]

assert str(font.filepath) == '/Users/juliusross/Documents/Somerville/sources/SomervilleMath.glyphspackage'
glyph = font.glyphs['equaltobydefinition']
assert glyph is not None
special = {'7300F074-2CFD-43CC-B20F-1BF1EAE6C2C7', '2895B92B-45F5-4972-B85C-1A160E6E6488'}
assert special.issubset({m.id for m in font.masters})
names = ['d.001', 'e.001', 'f']
plan = []
for layer in glyph.layers:
    components = [c for c in layer.components if c.componentName in names]
    assert sorted(c.componentName for c in components) == sorted(names), layer.name
    for c in components:
        axis = weight_axis(c.component)
        plan.append((layer, c, str(value(axis,'axisId')), 450 if layer.associatedMasterId in special else 360, tuple(c.transform)))
report = []
font.disableUpdateInterface()
try:
    for layer,c,key,weight,transform in plan:
        c.setPieceValue_forKey_(weight, key)
        actual = c.pieceValueForKey_(key)
        assert abs(actual-weight) < .001, (layer.name,c.componentName,actual)
        assert all(abs(x-y) < .001 for x,y in zip(tuple(c.transform),transform)), 'Component placement changed'
        report.append({'layer':layer.name,'component':c.componentName,'weight':actual})
finally:
    font.enableUpdateInterface()
print(json.dumps(report))
