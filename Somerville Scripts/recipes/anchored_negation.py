"""Explicit, reusable attachments for negated comparison and relation glyphs."""


def prepare(font, helpers, glyph=None, anchor='not', component=None,
            verbose=False, **kwargs):
    target = font.glyphs[glyph]
    if target is None:
        raise RuntimeError('Missing base glyph: ' + str(glyph))
    plan = []
    for layer in target.layers:
        if component:
            matches = [c for c in layer.components if c.componentName == component]
            if len(matches) != 1:
                raise RuntimeError('Expected one ' + component + ': ' + layer.name)
            bounds = matches[0].bounds
        else:
            bounds = layer.bounds
        if bounds.size.height <= 0:
            raise RuntimeError('Empty attachment region: ' + layer.name)
        plan.append((layer, (bounds.origin.x + bounds.size.width/2,
                             bounds.origin.y + bounds.size.height/2)))
    for layer, xy in plan:
        if not helpers['set_layer_anchor'](layer, anchor, xy):
            raise RuntimeError('Could not set ' + anchor + ': ' + layer.name)
    return target


def prepare_smart(font, helpers, anchor='_not.equal', verbose=False, **kwargs):
    smart = font.glyphs['_not']
    if smart is None:
        raise RuntimeError('Missing _not')
    plan = []
    for layer in smart.layers:
        center = layer.anchors['center']
        if center is None:
            raise RuntimeError('Missing _not center: ' + layer.name)
        plan.append((layer, (center.position.x, center.position.y)))
    for layer, xy in plan:
        if not helpers['set_layer_anchor'](layer, anchor, xy):
            raise RuntimeError('Could not set ' + anchor)
    return smart


def arrange(font, helpers, glyph=None, baseGlyph=None, anchor='not',
            regionComponent=None, referenceGlyph=None, margin=60,
            clearance=12, verbose=False, **kwargs):
    import math

    target = font.glyphs[glyph]
    smart = font.glyphs['_not']
    if target is None or smart is None or font.glyphs[baseGlyph] is None:
        raise RuntimeError('Missing target or dependency')
    axes = {a.name: helpers['axis_identifier'](a)
            for a in helpers['glyph_smart_axes'](smart)}
    keys = [axes[n] for n in ('lengthlower', 'lengthupper')]
    for layer in target.layers:
        bases = [c for c in layer.components if c.componentName == baseGlyph]
        strokes = [c for c in layer.components if c.componentName == '_not']
        if len(bases) != 1 or len(strokes) != 1:
            raise RuntimeError('Expected base and _not: ' + layer.name)
        base, stroke = bases[0], strokes[0]
        source = base.componentLayer
        xy = helpers['effective_layer_anchor_xy'](font, source, [anchor])
        if xy is None:
            raise RuntimeError('Missing approved anchor ' + anchor + ': ' + layer.name)
        stroke.anchor = anchor
        helpers['enable_component_alignment'](stroke)

        def set_value(value):
            for key in keys:
                stroke.smartComponentValues[key] = int(value)
            return stroke.bounds

        if referenceGlyph:
            ref = font.glyphs[referenceGlyph]
            ref_layer = helpers['matching_layer'](ref, layer) if ref else None
            if ref_layer is None:
                raise RuntimeError('Missing reference layer: ' + layer.name)
            ref_stroke = next(c for c in ref_layer.components if c.componentName == '_not')
            for name in ('lengthlower', 'lengthupper'):
                value = helpers['component_axis_value'](font, ref_stroke, name)
                if value is None:
                    raise RuntimeError('Missing reference smart setting')
                stroke.smartComponentValues[axes[name]] = int(round(value))
            continue

        sl = smart.layers[layer.associatedMasterId]
        pivot = sl.anchors['_' + anchor]
        if pivot is None:
            raise RuntimeError('Missing matching smart anchor: _' + anchor)
        sb = sl.bounds
        if regionComponent:
            region = next(c for c in source.components if c.componentName == regionComponent)
            comparison = next(c for c in source.components if c.componentName != regionComponent)
            rb = region.bounds
            half = min(rb.size.height/2 + float(margin),
                       comparison.bounds.origin.y - xy[1] - float(clearance))
            upper_limit = comparison.bounds.origin.y + base.position.y - clearance
            full_half = max(sb.origin.y + sb.size.height - pivot.position.y,
                            pivot.position.y - sb.origin.y)
            value = max(1, int(math.ceil(100 * half / full_half)))
            bounds = set_value(value)
            while value > 1 and bounds.origin.y + bounds.size.height > upper_limit:
                value -= 1
                bounds = set_value(value)
        else:
            rb = source.bounds
            desired_top = rb.origin.y + rb.size.height + margin
            desired_bottom = rb.origin.y - margin
            up = sb.origin.y + sb.size.height - pivot.position.y
            down = pivot.position.y - sb.origin.y
            value = max(1, int(math.ceil(100 * max((desired_top-xy[1])/up,
                                                   (xy[1]-desired_bottom)/down))))
            bounds = set_value(value)
            while value < 500 and (bounds.origin.y > desired_bottom + base.position.y
                    or bounds.origin.y + bounds.size.height < desired_top + base.position.y):
                value += 1
                bounds = set_value(value)
    return target
