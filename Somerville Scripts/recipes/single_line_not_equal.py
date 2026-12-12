"""Dedicated minus attachment and a short symmetric negation stroke."""


def prepare(font, helpers, glyph='lessequal', verbose=False, **kwargs):
    target = font.glyphs[glyph]
    if target is None:
        raise RuntimeError('Missing ' + glyph)
    plan = []
    for layer in target.layers:
        bars = [c for c in layer.components if c.componentName == 'minus']
        if len(bars) != 1:
            raise RuntimeError('Expected one minus: ' + layer.name)
        b = bars[0].bounds
        plan.append((layer, (b.origin.x + b.size.width/2,
                             b.origin.y + b.size.height/2)))
    for layer, point in plan:
        if not helpers['set_layer_anchor'](layer, 'not.minus', point):
            raise RuntimeError('Could not set not.minus: ' + layer.name)
    return target


def arrange(font, helpers, glyph='lessThanAndSingleLineNotEqualTo',
            clearance=12, verbose=False, **kwargs):
    import math

    smart = font.glyphs['_not']
    target = font.glyphs[glyph]
    if smart is None or target is None:
        raise RuntimeError('Missing _not or target')
    axes = {a.name: helpers['axis_identifier'](a)
            for a in helpers['glyph_smart_axes'](smart)}
    if not all(name in axes for name in ('lengthlower', 'lengthupper')):
        raise RuntimeError('Missing lower/upper smart axes')
    anchor_plan = []
    for layer in smart.layers:
        center = layer.anchors['center']
        if center is None:
            raise RuntimeError('Missing _not center: ' + layer.name)
        anchor_plan.append((layer, (center.position.x, center.position.y)))
    for layer, point in anchor_plan:
        if not helpers['set_layer_anchor'](layer, '_not.minus', point):
            raise RuntimeError('Could not set _not.minus: ' + layer.name)

    for layer in target.layers:
        bases = [c for c in layer.components if c.componentName == 'lessequal']
        strokes = [c for c in layer.components if c.componentName == '_not']
        if len(bases) != 1 or len(strokes) != 1:
            raise RuntimeError('Expected lessequal and _not: ' + layer.name)
        base, stroke = bases[0], strokes[0]
        source = base.componentLayer
        bar = next(c for c in source.components if c.componentName == 'minus')
        less = next(c for c in source.components if c.componentName == 'less')
        anchor = source.anchors['not.minus']
        if anchor is None:
            raise RuntimeError('Run lessequal anchor preparation first')
        # Both controls have the same integer value. Account for the small
        # vertical extent of a zero-length stroke's retained cross-section.
        sb = smart.layers[layer.associatedMasterId].bounds
        center = smart.layers[layer.associatedMasterId].anchors['center'].position
        half100 = max(sb.origin.y + sb.size.height - center.y,
                      center.y - sb.origin.y)
        desired = min(max(60.0, bar.bounds.size.height),
                      less.bounds.origin.y - anchor.position.y - float(clearance))
        value = max(1, min(100, int(math.floor(100 * desired / half100))))
        stroke.anchor = 'not.minus'
        helpers['enable_component_alignment'](stroke)
        for key in ('lengthlower', 'lengthupper'):
            stroke.smartComponentValues[axes[key]] = value
        # Native interpolation can round; reduce a whole unit if needed to
        # leave the less-than untouched. The attachment anchor stays fixed.
        while value > 1 and stroke.bounds.origin.y + stroke.bounds.size.height > less.bounds.origin.y + base.position.y - clearance:
            value -= 1
            for key in ('lengthlower', 'lengthupper'):
                stroke.smartComponentValues[axes[key]] = value
    return target
