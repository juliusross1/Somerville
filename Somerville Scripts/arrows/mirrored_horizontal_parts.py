"""Build U+2B36 from reflected path ends and the shared, symmetric SL shaft.

No negative component transforms, redundant parent intermediates, save or export.
"""
import importlib.util
import os

TARGET = 'leftTwoHeadedArrowFromBar'
HELPERS = (TARGET + '.lft.horizontal', TARGET + '.rgt.horizontal')
DONORS = ('twoheadrightarrow.rgt.horizontal', 'FrombarArrowEnd.lft.horizontal')
MIDDLE = 'Arrow.mid.ShortLong.horizontal'


def bucket_module():
    path = os.path.join(os.path.dirname(__file__), 'horizontal_three_buckets.py')
    spec = importlib.util.spec_from_file_location('mirror_parts_buckets', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build(font, overwrite=False, verbose=False, **kwargs):
    from GlyphsApp import GSGlyph, GSLayer, GSComponent
    from AppKit import NSMakePoint
    b = bucket_module()
    if font.glyphs[TARGET] is not None and not overwrite:
        raise RuntimeError('Overwriting U+2B36 requires overwrite')
    for name in (*DONORS, MIDDLE, 'rightTwoHeadedArrowFromBar'):
        if font.glyphs[name] is None:
            raise RuntimeError('Missing donor ' + name)
    axes = list(font.axes)
    prepared = {}
    for helper, donor in zip(HELPERS, DONORS):
        layers = []
        for master in font.masters:
            for head in (100, 200):
                layer = b.donor_layer(font.glyphs[donor], master, axes, head)
                assert len(layer.components) == 0, 'Expected flattened normalized end'
                width = float(layer.width)
                for path in layer.paths:
                    for node in path.nodes:
                        x, y = b.point_xy(node)
                        node.setPositionFast_(NSMakePoint(width - x, y))
                layer.setAnchors_({})
                b.set_anchor(layer, '#entry', 0, 265)
                b.set_anchor(layer, '#exit', width, 265)
                b.clear_metric_keys(layer)
                layer.setNeedUpdateShapes()
                layers.append(layer)
        prepared[helper] = layers
    font.disableUpdateInterface()
    try:
        for name, layers in prepared.items():
            owner = font.glyphs[name]
            if owner is None:
                owner = GSGlyph(name)
                font.addGlyph_(owner)
            owner.export = False
            b.clear_metric_keys(owner)
            b.install_layers(owner, layers)
        owner = font.glyphs[TARGET]
        if owner is None:
            owner = GSGlyph(TARGET)
            font.addGlyph_(owner)
        owner.unicode = '2B36'
        owner.export = True
        b.clear_metric_keys(owner)
        layers = []
        for master in font.masters:
            layer = GSLayer()
            b.identify_layer(layer, master, axes, 200, 100, master_layer=True)
            for name in (HELPERS[0], MIDDLE, HELPERS[1]):
                component = GSComponent(name)
                component.setAlignment_(1)
                layer.addShape_(component)
            layers.append(layer)
        b.install_layers(owner, layers)
        owner.userData[b.MODEL_KEY] = 'SL'
        for layer in owner.layers:
            layer.setNeedsAlignment()
            layer.doAlignComponents()
        print('Built', TARGET, 'with 3 automatically aligned, positive-transform components per master; 2 non-exporting path helpers.')
    finally:
        font.enableUpdateInterface()
    return [TARGET, *HELPERS]


def verify(font):
    from GlyphsApp import GSInstance
    b = bucket_module()
    checks = 0
    max_gap = max_width_error = max_mirror_error = 0.
    for master in font.masters:
        for head in (100, 200):
            for length in (0, 50, 100, 130, 150, 200):
                ins = GSInstance()
                ins.setFont_(font)
                for axis in font.axes:
                    value = {'ARLN': length, 'ARHD': head}.get(str(axis.axisTag), float(master.axisValueValueForId_(str(axis.id))))
                    ins.setAxisInternalValueValue_forId_(value, str(axis.id))
                proxy = ins.interpolatedFontProxy
                layer = proxy.glyphForName_(TARGET).layers[0]
                source = proxy.glyphForName_('rightTwoHeadedArrowFromBar').layers[0]
                components = list(layer.components)
                assert len(components) == 3
                assert all(c.alignment == 1 and c.transform[0] > 0 for c in components)
                expected = b.expected_width('SL', length, b.constants_for_master(master))
                error = abs(float(layer.width) - expected)
                max_width_error = max(max_width_error, error)
                assert error < .02, (master.name, length, head, layer.width, expected)
                bounds = [c.bounds for c in components]
                for left, right in zip(bounds, bounds[1:]):
                    gap = max(0., right.origin.x-left.origin.x-left.size.width)
                    max_gap = max(max_gap, gap)
                    assert gap < .02, (master.name, length, head, gap)
                sb, tb = source.bounds, layer.bounds
                error = max(abs(float(source.width)-float(layer.width)), abs(sb.size.width-tb.size.width), abs(sb.size.height-tb.size.height), abs(tb.origin.x-(source.width-sb.origin.x-sb.size.width)), abs(tb.origin.y-sb.origin.y))
                max_mirror_error = max(max_mirror_error, error)
                assert error < .02, (master.name, length, head, error)
                checks += 1
    result = dict(checks=checks, maxAdvanceError=max_width_error, maxConnectorGap=max_gap, maxMirrorBoundsError=max_mirror_error)
    print('VERIFIED', result)
    return result
