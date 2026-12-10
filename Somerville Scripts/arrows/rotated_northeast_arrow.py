"""U+2197 from normalized right-arrow parts; never save or export."""
import importlib.util
import math
import os

NAMES = ('northEastArrow', '_northEastArrow.tail', '_northEastArrow.mid', '_northEastArrow.head')
SOURCES = ('rightArrow.lft.horizontal', 'Arrow.mid.ShortShort.horizontal', 'rightArrow.rgt.horizontal')


def model_module():
    path = os.path.join(os.path.dirname(__file__), 'horizontal_three_buckets.py')
    spec = importlib.util.spec_from_file_location('northeast_horizontal_model', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def angle_for_master(master):
    name = str(master.name)
    if 'SemiCondensed' in name:
        return 47.9
    if 'SemiExpanded' in name:
        return 37.5
    raise RuntimeError('Unspecified diagonal angle for ' + name)


def up_arrow_reference(font):
    from GlyphsApp import GSFont
    names = {'upArrow'}
    pending = list(names)
    while pending:
        for layer in font.glyphs[pending.pop()].layers:
            for component in layer.components:
                name = str(component.componentName)
                if name not in names:
                    names.add(name)
                    pending.append(name)
    reference = GSFont()
    reference.setAxes_([a.copy() for a in font.axes])
    reference.setFontMasters_([m.copy() for m in font.masters])
    for name in sorted(names):
        reference.addGlyph_(font.glyphs[name].copyWithOptions_(63))
    return reference


def up_arrow_height(reference, master, length, head):
    from GlyphsApp import GSInstance
    instance = GSInstance()
    instance.setFont_(reference)
    for axis in reference.axes:
        value = float(master.axisValueValueForId_(str(axis.id)))
        if str(axis.axisTag) == 'ARLN':
            value = length
        elif str(axis.axisTag) == 'ARHD':
            value = head
        instance.setAxisInternalValueValue_forId_(value, str(axis.id))
    layer = instance.interpolatedFontProxy.glyphForName_('upArrow').layers[0]
    layer.setNeedsAlignment()
    layer.doAlignComponents()
    return float(layer.bounds.size.height)


def build(font, overwrite=False, verbose=False, semiExpandedShaftScale=1.75,
          matchUpArrowHeightSemiExpanded=True, semiExpandedHeightRatio=0.9,
          matchUpArrowHeightSemiCondensed=True, semiCondensedHeightRatio=0.9,
          master_ids=None, template=None, **kwargs):
    from GlyphsApp import GSGlyph, GSLayer, GSComponent, GSPath, GSNode, LINE
    from AppKit import NSMakePoint
    template = template or {}
    names = tuple(template.get("names", NAMES))
    sources = tuple(template.get("sources", SOURCES))
    glyph_unicode = template.get("unicode", "2197")
    stem_kind = template.get("kind", "single")
    b = model_module()
    axes = list(font.axes)
    tags = {str(a.axisTag): str(a.id) for a in axes}
    assert {'ARLN', 'ARHD'}.issubset(tags)
    for name in ('rightArrow', 'equal', *sources):
        assert font.glyphs[name] is not None, name
    for name in names:
        if font.glyphs[name] is not None and not overwrite:
            raise RuntimeError('Overwrite required: ' + name)
    prepared = {n: [] for n in names}
    checks = []
    selected = set(master_ids) if master_ids else None
    assert float(semiExpandedShaftScale) >= 1
    reference = up_arrow_reference(font) if matchUpArrowHeightSemiExpanded else None
    # Prepare detached layers completely before installing anything.
    for master in font.masters:
        mid = str(master.id)
        if selected is not None and mid not in selected:
            continue
        angle = angle_for_master(master)
        co, si = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        eq = font.glyphs['equal'].layers[mid]
        eb = eq.bounds
        margin = (float(eb.origin.x) + float(eq.width-eb.origin.x-eb.size.width))/2
        for head in (100, 200):
            tail = b.donor_layer(font.glyphs[sources[0]], master, axes, head)
            tip = b.donor_layer(font.glyphs[sources[2]], master, axes, head)
            assert not tail.components and not tip.components
            for length in b.KNOTS:
                candidates = [l for l in font.glyphs[sources[1]].layers
                              if str(l.associatedMasterId) == mid and
                              (200 if str(l.layerId) == mid else b.coordinate(l, tags['ARLN'])) == length]
                assert len(candidates) == 1, (mid, length)
                shaft_scale = float(semiExpandedShaftScale) if 'SemiExpanded' in str(master.name) else 1.0
                advance = float(candidates[0].width) * shaft_scale
                target_height = None
                if reference is not None and ('SemiExpanded' in str(master.name) or matchUpArrowHeightSemiCondensed):
                    reference_master = master
                    height_ratio = float(semiExpandedHeightRatio) if 'SemiExpanded' in str(master.name) else float(semiCondensedHeightRatio)
                    target_height = up_arrow_height(reference, reference_master, length, head) * height_ratio
                    # End geometry stays rigid. Solve the distance between the
                    # ends along the diagonal from their rotated vertical bounds.
                    end_boxes = []
                    for end, offset in ((tail, 0), (tip, float(tail.width))):
                        rotated = end.copy()
                        for path in rotated.paths:
                            for node in path.nodes:
                                x, y = b.point_xy(node)
                                x += offset
                                y -= 265
                                node.setPositionFast_(NSMakePoint(co*x-si*y, si*x+co*y))
                        rotated.setNeedUpdateShapes()
                        end_boxes.append(rotated.bounds)
                    base_height = float(end_boxes[1].origin.y+end_boxes[1].size.height-end_boxes[0].origin.y)
                    if template.get('allowMinimumLength'):
                        minimum_height = max(float(r.origin.y+r.size.height) for r in end_boxes)-min(float(r.origin.y) for r in end_boxes)
                        target_height = max(target_height, minimum_height)
                    advance = (target_height-base_height)/si
                    if template.get('allowMinimumLength'):
                        advance = max(0.0, advance)
                    assert advance >= 0, ('Target shorter than head/tail', mid, length, head)
                middle = GSLayer()
                # Retain a zero-length rectangle at ARLN=0 for compatible topology.
                for low, high in b.stem_profile(font, mid, stem_kind):
                    path = GSPath()
                    path.closed = True
                    for x, y in ((0, low), (advance, low), (advance, high), (0, high)):
                        node = GSNode(NSMakePoint(x, y), type=LINE)
                        node.setPositionFast_(NSMakePoint(x, y))
                        path.nodes.append(node)
                    middle.addShape_(path)
                parts = [tail.copy(), middle, tip.copy()]
                offsets = (0, float(tail.width), float(tail.width)+advance)
                for layer, offset in zip(parts, offsets):
                    layer.setAnchors_({})
                    for path in layer.paths:
                        for node in path.nodes:
                            x, y = b.point_xy(node)
                            x += offset
                            y -= 265
                            node.setPositionFast_(NSMakePoint(co*x-si*y, si*x+co*y))
                    layer.setNeedUpdateShapes()
                boxes = [l.bounds for l in parts]
                xmin = min(float(r.origin.x) for r in boxes)
                xmax = max(float(r.origin.x+r.size.width) for r in boxes)
                ymin = min(float(r.origin.y) for r in boxes)
                ymax = max(float(r.origin.y+r.size.height) for r in boxes)
                if target_height is not None:
                    assert abs(ymax-ymin-target_height) < 1.01, (mid, length, head, ymax-ymin, target_height)
                dx, dy = margin-xmin, 265-(ymin+ymax)/2
                width = xmax-xmin+2*margin
                for name, layer in zip(names[1:], parts):
                    b.identify_layer(layer, master, axes, length, head,
                                     master_layer=(length, head) == (200, 100))
                    for path in layer.paths:
                        for node in path.nodes:
                            x, y = b.point_xy(node)
                            node.setPositionFast_(NSMakePoint(x+dx, y+dy))
                    layer.setWidthFast_(width)
                    b.clear_metric_keys(layer)
                    if layer.userData[b.MATH_KEY] is not None:
                        del layer.userData[b.MATH_KEY]
                    layer.setNeedUpdateShapes()
                    prepared[name].append(layer)
                parent = GSLayer()
                b.identify_layer(parent, master, axes, length, head,
                                 master_layer=(length, head) == (200, 100))
                components = [GSComponent(n) for n in names[1:]]
                parent.setShapes_(components)
                for c in components:
                    c.setAlignment_(-1)
                    c.setTraverseAnchors_(False)
                parent.setWidthFast_(width)
                prepared[names[0]].append(parent)
                checks.append(dict(master=str(master.name), length=length, head=head,
                                   angle=angle, width=width, margin=margin))
    for name in names[1:]:
        signatures = {str(b.path_signature(l)) for l in prepared[name]}
        assert len(signatures) == 1, 'Incompatible topology: ' + name
    font.disableUpdateInterface()
    try:
        for name in (*names[1:], names[0]):
            glyph = font.glyphs[name]
            if glyph is None:
                glyph = GSGlyph(name)
                font.addGlyph_(glyph)
            glyph.export = name == names[0]
            glyph.unicodes = [glyph_unicode] if glyph.export else []
            b.clear_metric_keys(glyph)
            if glyph.userData[b.MATH_KEY] is not None:
                del glyph.userData[b.MATH_KEY]
            preserved = [l for l in glyph.layers if str(l.associatedMasterId) not in selected] if selected else []
            b.install_layers(glyph, preserved + prepared[name])
            for layer in glyph.layers:
                layer.setNeedUpdateShapes()
    finally:
        font.enableUpdateInterface()
    report = dict(glyphs=list(names), controls=len(checks), checks=checks,
                  layers={n: len(font.glyphs[n].layers) for n in names})
    if verbose:
        print('Built diagonal arrow:', report['layers'])
    return report


def verify(font):
    """Check all native controls, including resolved component geometry."""
    results = []
    for layer in font.glyphs[NAMES[0]].layers:
        layer.setNeedUpdateShapes()
        box = layer.bounds
        # Glyphs' public bounds snap to its display grid; nodes retain fractions.
        assert abs(float(box.origin.y+box.size.height/2)-265) < 1.01
        assert abs(float(box.origin.x)-float(layer.width-box.origin.x-box.size.width)) < 1.01
        assert len(layer.components) == 3
        results.append((str(layer.layerId), float(layer.width), float(box.size.width), float(box.size.height)))
    for name in NAMES[1:]:
        assert not font.glyphs[name].export
    assert font.glyphs[NAMES[0]].unicode == '2197'
    print('Verified', len(results), 'native controls: centered ink, equal bearings, three helpers; helpers non-exporting.')
    return results


def verify_interpolation(font):
    from GlyphsApp import GSFont, GSInstance
    b = model_module()
    closure = set((*NAMES, 'rightArrow', 'equal'))
    pending = list(closure)
    while pending:
        for layer in font.glyphs[pending.pop()].layers:
            for component in layer.components:
                name = str(component.componentName)
                if name not in closure:
                    closure.add(name)
                    pending.append(name)
    scratch = GSFont()
    scratch.setAxes_([a.copy() for a in font.axes])
    scratch.setFontMasters_([m.copy() for m in font.masters])
    for name in sorted(closure):
        scratch.addGlyph_(font.glyphs[name].copyWithOptions_(63))
    samples = []
    for master in scratch.masters:
        angle = angle_for_master(master)
        co, si = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        for length in (0, 100, 115, 150, 200):
            for head in (100, 150, 200):
                instance = GSInstance()
                instance.setFont_(scratch)
                for axis in scratch.axes:
                    value = float(master.axisValueValueForId_(str(axis.id)))
                    if str(axis.axisTag) == 'ARLN':
                        value = length
                    elif str(axis.axisTag) == 'ARHD':
                        value = head
                    instance.setAxisInternalValueValue_forId_(value, str(axis.id))
                proxy = instance.interpolatedFontProxy
                parent = proxy.glyphForName_(NAMES[0]).layers[0]
                reference = proxy.glyphForName_('rightArrow').layers[0]
                reference.setNeedsAlignment()
                reference.doAlignComponents()
                points = []
                for name in NAMES[1:]:
                    layer = proxy.glyphForName_(name).layers[0]
                    points.extend(b.point_xy(n) for p in layer.paths for n in p.nodes)
                tangents = [co*x+si*y for x, y in points]
                normals = [-si*x+co*y for x, y in points]
                along = max(tangents)-min(tangents)
                across = max(normals)-min(normals)
                box = reference.bounds
                source_mid = proxy.glyphForName_(SOURCES[1]).layers[0]
                diagonal_mid = proxy.glyphForName_(NAMES[2]).layers[0]
                mid_points = [b.point_xy(n) for p in diagonal_mid.paths for n in p.nodes]
                mid_projection = [co*x+si*y for x, y in mid_points]
                extra_length = max(mid_projection)-min(mid_projection)-float(source_mid.width)
                errors = (abs(along-float(box.size.width)-extra_length), abs(across-float(box.size.height)))
                assert max(errors) < 2.01, (str(master.name), length, head, errors)
                pb = parent.bounds
                center_error = abs(float(pb.origin.y+pb.size.height/2)-265)
                samples.append(dict(master=str(master.name), length=length, head=head,
                                    projectedLength=along, maxError=max(errors), centerError=center_error))
    print('Interpolation verified:', len(samples), 'samples, including intermediate ARLN/ARHD; max projection error', max(s['maxError'] for s in samples))
    print('Maximum interpolated ink-center drift:', max(s['centerError'] for s in samples))
    return samples
