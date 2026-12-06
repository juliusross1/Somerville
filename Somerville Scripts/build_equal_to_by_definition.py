# Build equaltobydefinition in the exact font supplied by Glyphs MCP.
# No Save. Only new d.001/e.001 copies and target master foregrounds are edited.
from GlyphsApp import GSGlyph, GSComponent
import json

assert str(font.filepath) == '/Users/juliusross/Documents/Somerville/sources/SomervilleMath.glyphspackage'
masters = list(font.masters)
source_names = ['equal', 'd', 'e', 'f']
for name in source_names:
    assert font.glyphs[name] is not None, 'Missing ' + name
for name in source_names + [n for n in ['d.001', 'e.001'] if font.glyphs[n] is not None]:
    for master in masters:
        layer = font.glyphs[name].layers[master.id]
        assert layer is not None and layer.bounds.size.width > 0, (name, master.id)

scale = .65
horizontal_gap = .04 * font.upm
vertical_gap = .07 * font.upm
report = []
font.disableUpdateInterface()
try:
    for name, original in [('d.001', 'd'), ('e.001', 'e')]:
        if font.glyphs[name] is None:
            copy = font.glyphs[original].copy()
            copy.name = name
            copy.unicodes = []
            font.glyphs.append(copy)
    target = font.glyphs['equaltobydefinition']
    if target is None:
        target = GSGlyph('equaltobydefinition')
        font.glyphs.append(target)
    target.unicode = '225D'
    target.category = 'Symbol'
    target.subCategory = 'Math'
    target.export = True
    target.leftMetricsKey = None
    target.rightMetricsKey = None
    target.widthMetricsKey = None
    for master in masters:
        layer = target.layers[master.id]
        eq = font.glyphs['equal'].layers[master.id]
        names = ['d.001', 'e.001', 'f']
        sources = [font.glyphs[n].layers[master.id] for n in names]
        bounds = [s.bounds for s in sources]
        widths = [scale*b.size.width for b in bounds]
        word_width = sum(widths) + 2*horizontal_gap
        margin = max(40, min(eq.LSB, eq.RSB))
        advance = max(eq.width, word_width + 2*margin)
        eq_x = (advance-eq.width)/2
        center = eq_x + eq.bounds.origin.x + eq.bounds.size.width/2
        word_left = center-word_width/2
        baseline = eq.bounds.origin.y + eq.bounds.size.height + vertical_gap - min(scale*b.origin.y for b in bounds)
        layer.shapes = []
        layer.leftMetricsKey = None
        layer.rightMetricsKey = None
        layer.widthMetricsKey = None
        main = GSComponent('equal')
        layer.shapes.append(main)
        main.setDisableAlignment_(True)
        main.transform = (1,0,0,1,eq_x,0)
        x = word_left
        for name,b,w in zip(names,bounds,widths):
            c = GSComponent(name)
            layer.shapes.append(c)
            c.setDisableAlignment_(True)
            c.transform = (scale,0,0,scale,x-scale*b.origin.x,baseline)
            x += w + horizontal_gap
        layer.width = advance
        components = list(layer.components)
        assert [c.componentName for c in components] == ['equal','d.001','e.001','f']
        ink = [c.bounds for c in components[1:]]
        gaps = [ink[i+1].origin.x-ink[i].origin.x-ink[i].size.width for i in range(2)]
        clearance = min(b.origin.y for b in ink)-(main.bounds.origin.y+main.bounds.size.height)
        assert all(abs(g-horizontal_gap)<=1.1 for g in gaps), (master.name, gaps)
        assert abs(clearance-vertical_gap)<=1.1, (master.name,clearance)
        for c in components[1:]:
            a,b,cx,d,tx,ty = c.transform
            assert abs(a-scale)<.0001 and abs(d-scale)<.0001
        report.append({'master':master.name,'width':layer.width,'gaps':gaps,'clearance':clearance})
finally:
    font.enableUpdateInterface()
print(json.dumps(report))
