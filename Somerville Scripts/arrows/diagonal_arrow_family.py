"""Build the 14 straight diagonal arrows with shared components; no save."""
import importlib.util
import json
import math
import os

ROWS = [
    ('northWestArrow', '2196'), ('northEastArrow', '2197'),
    ('southEastArrow', '2198'), ('southWestArrow', '2199'),
    ('northWestDoubleArrow', '21D6'), ('northEastDoubleArrow', '21D7'),
    ('southEastDoubleArrow', '21D8'), ('southWestDoubleArrow', '21D9'),
    ('northWestAndSouthEastArrow', '2921'), ('northEastAndSouthWestArrow', '2922'),
    ('northWestArrowAndNorthEastArrow', '2927'), ('northEastArrowAndSouthEastArrow', '2928'),
    ('southEastArrowAndSouthWestArrow', '2929'), ('southWestArrowAndNorthWestArrow', '292A'),
]
BASES = ('northEastDoubleArrow', 'northEastAndSouthWestArrow')
NEW_HELPERS = tuple('_'+base+'.'+part for base in BASES for part in ('tail', 'mid', 'head'))


def module_file(name):
    path = os.path.join(os.path.dirname(__file__), name+'.py')
    spec = importlib.util.spec_from_file_location('family_'+name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def scratch_copy(font, roots):
    from GlyphsApp import GSFont
    closure = set(roots)
    pending = list(roots)
    while pending:
        name = pending.pop()
        glyph = font.glyphs[name]
        assert glyph is not None, name
        for layer in glyph.layers:
            for c in layer.components:
                dep = str(c.componentName)
                if dep not in closure:
                    closure.add(dep)
                    pending.append(dep)
    scratch = GSFont()
    scratch.setAxes_([a.copy() for a in font.axes])
    scratch.setFontMasters_([m.copy() for m in font.masters])
    for name in sorted(closure):
        scratch.addGlyph_(font.glyphs[name].copyWithOptions_(63))
    return scratch


def component_layer(source, components, model):
    from GlyphsApp import GSComponent
    layer = source.copy()
    layer.setAnchors_({})
    layer.setShapes_([])
    for name, transform in components:
        c = GSComponent(name)
        c.setAlignment_(-1)
        c.setTraverseAnchors_(False)
        c.setTransformStructFast_grid_(transform, (0., 0., 0, 0, 1, 1, 0, 1))
        layer.addShape_(c)
    model.clear_metric_keys(layer)
    if layer.userData[model.MATH_KEY] is not None:
        del layer.userData[model.MATH_KEY]
    layer.setNeedUpdateShapes()
    return layer


def install_parent(font, name, code, layers, model):
    from GlyphsApp import GSGlyph
    glyph = font.glyphs[name]
    if glyph is None:
        glyph = GSGlyph(name)
        font.addGlyph_(glyph)
    glyph.export = True
    glyph.unicodes = [code]
    model.clear_metric_keys(glyph)
    if glyph.userData[model.MATH_KEY] is not None:
        del glyph.userData[model.MATH_KEY]
    model.install_layers(glyph, layers)
    for layer in glyph.layers:
        layer.setNeedUpdateShapes()


def verify(font):
    from GlyphsApp import GSInstance
    samples = 0
    max_reflection_error = 0
    counts = {n: len(font.glyphs[n].layers) for n, _ in ROWS}
    for name, code in ROWS:
        glyph = font.glyphs[name]
        assert glyph.export and str(glyph.unicode) == code, name
        assert len(glyph.layers) == 80, name
    for name in NEW_HELPERS:
        assert not font.glyphs[name].export and not font.glyphs[name].unicode, name
    for master, middle_width in [(m, False) for m in font.masters] + [(m, True) for m in font.masters]:
        for length in (0, 115, 200):
            for head in (100, 150, 200):
                instance = GSInstance()
                instance.setFont_(font)
                for axis in font.axes:
                    value = float(master.axisValueValueForId_(str(axis.id)))
                    if middle_width and str(axis.axisTag).lower() == 'wdth':
                        value = 104
                    if str(axis.axisTag) == 'ARLN':
                        value = length
                    elif str(axis.axisTag) == 'ARHD':
                        value = head
                    instance.setAxisInternalValueValue_forId_(value, str(axis.id))
                proxy = instance.interpolatedFontProxy
                bounds = {}
                for name, _ in ROWS:
                    layer = proxy.glyphForName_(name).layers[0]
                    box = layer.bounds
                    values = (float(layer.width), float(box.origin.x), float(box.origin.y), float(box.size.width), float(box.size.height))
                    assert all(math.isfinite(v) for v in values) and values[3] > 0 and values[4] > 0, (name, values)
                    bounds[name] = values
                for base, family in [('northEastArrow', ('northWestArrow', 'southEastArrow', 'southWestArrow')),
                                     ('northEastDoubleArrow', ('northWestDoubleArrow', 'southEastDoubleArrow', 'southWestDoubleArrow')),
                                     ('northEastAndSouthWestArrow', ('northWestAndSouthEastArrow',))]:
                    for name in family:
                        error = max(abs(bounds[base][i]-bounds[name][i]) for i in (0, 3, 4))
                        max_reflection_error = max(error, max_reflection_error)
                        assert error < 2.01, (name, error)
                samples += 1
    return dict(nativeAxisSettings=samples, renderedGlyphChecks=samples*len(ROWS),
                maximumReflectionBoundsError=max_reflection_error, layerCounts=counts)


def build(font, overwrite=False, verbose=False, **kwargs):
    from GlyphsApp import GSGlyph
    ne = module_file('rotated_northeast_arrow')
    model = ne.model_module()
    config = {r['glyph']: r for r in model.load_config()['arrows']}
    roots = {'northEastArrow', 'upArrow', 'equal', 'rightArrow'}
    templates = []
    for base, source, code in [('northEastDoubleArrow', 'rightDoubleArrow', '21D7'),
                               ('northEastAndSouthWestArrow', 'leftRightArrow', '2922')]:
        row = config[source]
        sources = (row['left']+model.SUFFIX, model.middle_name(row['kind'], row['bucket']), row['right']+model.SUFFIX)
        roots.update(sources)
        templates.append(dict(names=(base, *('_'+base+'.'+p for p in ('tail', 'mid', 'head'))),
                              sources=sources, unicode=code, kind=row['kind'], allowMinimumLength=True))
    targets = [n for n, _ in ROWS if n != 'northEastArrow'] + list(NEW_HELPERS)
    if not overwrite and any(font.glyphs[n] is not None for n in targets):
        raise RuntimeError('Overwrite authorization required')
    scratch = scratch_copy(font, roots)
    for template in templates:
        ne.build(scratch, template=template, overwrite=True, verbose=verbose)
    codes = dict(ROWS)
    for source, destinations in [
        ('northEastArrow', [('northWestArrow', -1, 1), ('southEastArrow', 1, -1), ('southWestArrow', -1, -1)]),
        ('northEastDoubleArrow', [('northWestDoubleArrow', -1, 1), ('southEastDoubleArrow', 1, -1), ('southWestDoubleArrow', -1, -1)]),
        ('northEastAndSouthWestArrow', [('northWestAndSouthEastArrow', -1, 1)])]:
        for name, sx, sy in destinations:
            layers = []
            for layer in scratch.glyphs[source].layers:
                transform = (sx, 0, 0, sy, float(layer.width) if sx == -1 else 0, 530 if sy == -1 else 0)
                layers.append(component_layer(layer, [(source, transform)], model))
            install_parent(scratch, name, codes[name], layers, model)
    for name, parts in [
        ('northWestArrowAndNorthEastArrow', ('northWestArrow', 'northEastArrow')),
        ('northEastArrowAndSouthEastArrow', ('northEastArrow', 'southEastArrow')),
        ('southEastArrowAndSouthWestArrow', ('southEastArrow', 'southWestArrow')),
        ('southWestArrowAndNorthWestArrow', ('southWestArrow', 'northWestArrow'))]:
        layers = [component_layer(layer, [(p, (1, 0, 0, 1, 0, 0)) for p in parts], model)
                  for layer in scratch.glyphs['northEastArrow'].layers]
        install_parent(scratch, name, codes[name], layers, model)
    # Native checks run before the first live write.
    report = verify(scratch)
    font.disableUpdateInterface()
    try:
        for name in targets:
            incoming = scratch.glyphs[name]
            owner = font.glyphs[name]
            if owner is None:
                font.addGlyph_(incoming.copyWithOptions_(63))
            else:
                owner.export = incoming.export
                owner.unicodes = list(incoming.unicodes)
                model.clear_metric_keys(owner)
                if owner.userData[model.MATH_KEY] is not None:
                    del owner.userData[model.MATH_KEY]
                model.install_layers(owner, [l.copy() for l in incoming.layers])
        for name in targets:
            for layer in font.glyphs[name].layers:
                layer.setNeedUpdateShapes()
    finally:
        font.enableUpdateInterface()
    report.update(createdOrUpdatedParents=13, newNonExportingHelpers=list(NEW_HELPERS),
                  originalNorthEastArrowPreserved=True, glyphs=ROWS)
    print(json.dumps(report))
    return report
