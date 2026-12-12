"""Arrange U+223A from a minus and four mathdots, with explicit clear gaps."""


def run(font, helpers, glyph='geometricproportion', gap=80, verbose=False, **kwargs):
    import math
    from GlyphsApp import GSComponent

    gap = float(gap)
    if not math.isfinite(gap) or gap < 0:
        raise ValueError('gap must be finite and non-negative')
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
        mb, db = ml.bounds, dl.bounds
        if mb.size.width < db.size.width or db.size.height <= 0:
            raise RuntimeError('Invalid minus/mathdot bounds: ' + layer.name)
        left = float(mb.origin.x)
        right = float(mb.origin.x + mb.size.width - db.size.width)
        bottom = float(mb.origin.y - gap - db.size.height)
        top = float(mb.origin.y + mb.size.height + gap)
        offsets = [(x-db.origin.x, y-db.origin.y)
                   for x, y in ((left, top), (right, top),
                                (left, bottom), (right, bottom))]
        plan.append((layer, offsets, float(ml.width)))

    for layer, offsets, width in plan:
        components = [GSComponent('minus')] + [GSComponent('mathdot') for _ in range(4)]
        layer.setShapes_(components)
        for component in components:
            helpers['disable_component_alignment'](component)
        for component, (dx, dy) in zip(components[1:], offsets):
            if not helpers['set_component_transform'](component, (1, 0, 0, 1, dx, dy)):
                raise RuntimeError('Could not position mathdot: ' + layer.name)
        layer.width = width
    return target
