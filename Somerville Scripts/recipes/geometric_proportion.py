"""Arrange U+223A using the four center corner anchors on minus."""

ANCHORS = ('center_topleft', 'center_topright',
           'center_bottomleft', 'center_bottomright')


def run(font, helpers, glyph='geometricproportion', verbose=False, **kwargs):
    from GlyphsApp import GSComponent

    target = font.glyphs[glyph]
    minus, dot = font.glyphs['minus'], font.glyphs['mathdot']
    if target is None or minus is None or dot is None:
        raise RuntimeError('Missing target, minus, or mathdot')

    plan = []
    for layer in target.layers:
        ml = helpers['matching_layer'](minus, layer)
        dl = helpers['matching_layer'](dot, layer)
        if ml is None or dl is None:
            raise RuntimeError('Missing matching dependency layer: ' + layer.name)
        if any(ml.anchors[name] is None for name in ANCHORS):
            raise RuntimeError('Missing minus center corner anchors: ' + layer.name)
        if dl.anchors['_center'] is None:
            raise RuntimeError('Missing mathdot _center: ' + layer.name)
        plan.append((layer, float(ml.width)))

    for layer, width in plan:
        components = [GSComponent('minus')] + [GSComponent('mathdot') for _ in ANCHORS]
        layer.setShapes_(components)
        for component, anchor in zip(components[1:], ANCHORS):
            component.anchor = anchor
        for component in components:
            component.setAlignment_(1)
        layer.setNeedsAlignment()
        layer.doAlignComponents()
        layer.width = width
    return target
