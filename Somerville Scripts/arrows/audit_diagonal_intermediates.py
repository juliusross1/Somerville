"""Read-only audit: trial layer pruning happens only in an isolated GSFont."""
import importlib.util
import json
import os

NAMES = ('northEastArrow', '_northEastArrow.tail', '_northEastArrow.mid', '_northEastArrow.head')


def audit(font, repository):
    from GlyphsApp import GSFont, GSInstance
    path = os.path.join(repository, 'Somerville Scripts', 'arrows', 'horizontal_three_buckets.py')
    spec = importlib.util.spec_from_file_location('diagonal_audit_model', path)
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    scratch = GSFont()
    scratch.setAxes_([a.copy() for a in font.axes])
    scratch.setFontMasters_([m.copy() for m in font.masters])
    for name in NAMES:
        scratch.addGlyph_(font.glyphs[name].copyWithOptions_(63))
    tags = {str(a.axisTag): str(a.id) for a in scratch.axes}

    def vector(layer):
        signature = []
        values = [float(layer.width)]
        for path in layer.paths:
            signature.append(('path', bool(path.closed), tuple(str(n.type) for n in path.nodes)))
            for node in path.nodes:
                values.extend(b.point_xy(node))
        for c in layer.components:
            signature.append(('component', str(c.componentName), int(c.alignment)))
            values.extend(float(v) for v in c.transform)
        for a in sorted(layer.anchors, key=lambda a: str(a.name)):
            signature.append(('anchor', str(a.name)))
            values.extend((float(a.position.x), float(a.position.y)))
        return tuple(signature), values

    tables = {}
    for name in NAMES:
        table = {}
        for layer in scratch.glyphs[name].layers:
            mid = str(layer.associatedMasterId)
            is_master = str(layer.layerId) == mid
            length = 200 if is_master else b.coordinate(layer, tags['ARLN'])
            head = 100 if is_master else b.coordinate(layer, tags['ARHD'])
            table[(mid, length, head)] = layer
        tables[name] = table
    candidates = []
    rejected = []
    knots = (0, 100, 130, 150, 200)
    for name, table in tables.items():
        for master in scratch.masters:
            mid = str(master.id)
            for head in (100, 200):
                # Independent trials against immediate retained neighbours.
                for i, length in enumerate(knots[1:-1], 1):
                    layer = table[(mid, length, head)]
                    left = table[(mid, knots[i-1], head)]
                    right = table[(mid, knots[i+1], head)]
                    sig, vals = vector(layer)
                    ls, lv = vector(left)
                    rs, rv = vector(right)
                    assert sig == ls == rs
                    t = (length-knots[i-1])/(knots[i+1]-knots[i-1])
                    error = max(abs(v-((1-t)*a+t*z)) for v, a, z in zip(vals, lv, rv))
                    row = dict(glyph=name, layer=str(layer.layerId), master=str(master.name),
                               length=length, head=head, maxLinearError=error)
                    (candidates if error < 1e-6 else rejected).append(row)
            for length in knots:
                lo, hi = table[(mid, length, 100)], table[(mid, length, 200)]
                ls, lv = vector(lo)
                hs, hv = vector(hi)
                assert ls == hs
                error = max(abs(a-z) for a, z in zip(lv, hv))
                if error < 1e-6:
                    candidates.append(dict(glyph=name, layer=str(hi.layerId), master=str(master.name),
                                           length=length, head=200, maxLinearError=error))

    def samples():
        result = []
        for master, middle_width in [(m, False) for m in scratch.masters] + [(m, True) for m in scratch.masters]:
            for length in (0, 50, 100, 115, 130, 140, 150, 175, 200):
                for head in (100, 125, 150, 175, 200):
                    ins = GSInstance()
                    ins.setFont_(scratch)
                    for axis in scratch.axes:
                        value = float(master.axisValueValueForId_(str(axis.id)))
                        if middle_width and str(axis.axisTag).lower() == 'wdth':
                            value = 104
                        if str(axis.axisTag) == 'ARLN':
                            value = length
                        elif str(axis.axisTag) == 'ARHD':
                            value = head
                        ins.setAxisInternalValueValue_forId_(value, str(axis.id))
                    proxy = ins.interpolatedFontProxy
                    row = []
                    for name in NAMES:
                        sig, vals = vector(proxy.glyphForName_(name).layers[0])
                        row.extend(vals)
                    result.append(row)
        return result

    # Remove candidate groups in the scratch only, then compare the actual
    # native interpolator with the untouched baseline over both axes.
    before = samples() if candidates else []
    by_name = {}
    for row in candidates:
        by_name.setdefault(row['glyph'], set()).add(row['layer'])
    for name, ids in by_name.items():
        b.install_layers(scratch.glyphs[name], [l for l in scratch.glyphs[name].layers if str(l.layerId) not in ids])
    after = samples() if candidates else []
    max_error = max((abs(a-z) for l, r in zip(before, after) for a, z in zip(l, r)), default=0)
    report = dict(liveFontChanged=False, originalCounts={n: len(font.glyphs[n].layers) for n in NAMES},
                  candidateCount=len(candidates), candidates=candidates,
                  nativeSamples=len(before), nativeMaxError=max_error,
                  combinedRemovalVerified=bool(candidates) and max_error < 1e-6,
                  nonLinearInteriorCount=len(rejected),
                  remainingScratchCounts={n: len(scratch.glyphs[n].layers) for n in NAMES})
    print(json.dumps(report))
    return report
