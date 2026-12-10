"""Vertical arrows from rotated normalized horizontal parts; no save/export.

Source ends can have unequal advances or asymmetric ink. The middle compensates
both so the complete ink remains centered at y=265. Parent layers are masters
only; head controls live in path ends and length controls in the middle.
"""
import importlib.util
import json
import os

ROOT = os.path.dirname(__file__)
INVENTORY = os.path.join(ROOT, 'rotated_vertical_inventory.json')


def inventory():
    with open(INVENTORY) as stream:
        return json.load(stream)


def names(row):
    base = '_vertical.' + row['glyph']
    return (row['glyph'], base + '.mid', base + '.leftEnd', base + '.rightEnd')


def model_module():
    path = os.path.join(ROOT, 'horizontal_three_buckets.py')
    spec = importlib.util.spec_from_file_location('vertical_parts_model', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def select_rows(glyph=None):
    rows = [r for r in inventory() if glyph is None or r['glyph'] == glyph]
    if not rows:
        raise RuntimeError('Unknown rotated vertical glyph: ' + str(glyph))
    return rows


def source_rows(model):
    return {r['glyph']: r for r in model.load_config()['arrows']}


def dependencies(rows):
    b = model_module()
    horizontal = source_rows(b)
    roots = {'equal'}
    for row in rows:
        source = horizontal[row['source']]
        roots.update((row['source'], source['left'] + b.SUFFIX, source['right'] + b.SUFFIX,
                      b.middle_name(source['kind'], source['bucket'])))
    return roots


def detached(font, rows):
    from GlyphsApp import GSFont
    closure = dependencies(rows)
    pending = list(closure)
    while pending:
        name = pending.pop()
        glyph = font.glyphs[name]
        if glyph is None:
            raise RuntimeError('Missing donor: ' + name)
        for layer in glyph.layers:
            for component in layer.components:
                dep = str(component.componentName)
                if dep not in closure:
                    closure.add(dep)
                    pending.append(dep)
    scratch = GSFont()
    scratch.setAxes_([a.copy() for a in font.axes])
    scratch.setFontMasters_([m.copy() for m in font.masters])
    for name in sorted(closure):
        scratch.addGlyph_(font.glyphs[name].copyWithOptions_(63))
    return scratch


def controls(font, row, master, head, b):
    source = source_rows(b)[row['source']]
    axes = list(font.axes)
    left = b.donor_layer(font.glyphs[source['left'] + b.SUFFIX], master, axes, head)
    right = b.donor_layer(font.glyphs[source['right'] + b.SUFFIX], master, axes, head)
    if left.components or right.components:
        raise RuntimeError('Normalized ends must be paths: ' + row['source'])
    eq = font.glyphs['equal'].layers[str(master.id)]
    eb = eq.bounds
    margin = (eb.origin.x + eq.width - eb.origin.x - eb.size.width)/2
    if abs(eq.LSB-eq.RSB) > 1.01:
        raise RuntimeError('equal must have symmetric bearings')
    lb, rb = left.bounds, right.bounds
    # Both ends include every row of paired/double shafts.
    ymin, ymax = min(lb.origin.y, rb.origin.y), max(lb.origin.y+lb.size.height, rb.origin.y+rb.size.height)
    sy = (ymin+ymax)/2
    width = ymax-ymin+2*margin
    left_blank = lb.origin.x
    right_blank = right.width-rb.origin.x-rb.size.width
    center_y = 265 + row['rotation']*(left.width-right.width+right_blank-left_blank)/2
    return source, left, right, float(width), float(sy), float(center_y), float(margin), float(left_blank+right_blank)


def build(font, glyph=None, overwrite=False, verbose=False, **kwargs):
    from GlyphsApp import GSGlyph, GSComponent, GSLayer, GSPath, GSNode, LINE
    from AppKit import NSMakePoint
    b = model_module()
    rows = select_rows(glyph)
    progress_path = os.path.join(ROOT, '..', '..', 'output', 'rotated-vertical-build.progress.json')
    with open(progress_path, 'w') as stream:
        json.dump(dict(building=[r['glyph'] for r in rows]), stream)
    axes = list(font.axes)
    tags = {str(a.axisTag): str(a.id) for a in axes}
    assert {'ARLN','ARHD'}.issubset(tags)
    for row in rows:
        for name in names(row):
            if font.glyphs[name] is not None and not overwrite:
                raise RuntimeError('Overwrite required: ' + name)
    for name in dependencies(rows):
        if font.glyphs[name] is None:
            raise RuntimeError('Missing donor: ' + name)
    prepared = {}
    for row in rows:
        parent_name, mid_name, left_name, right_name = names(row)
        made = {n: [] for n in names(row)}
        sign = row['rotation']
        for master in font.masters:
            master_id = str(master.id)
            for head in (100,200):
                source, left, right, width, sy, cy, margin, blanks = controls(font,row,master,head,b)
                center_x = width/2
                anchor_x = center_x+sign*(sy-265)
                for name, layer, side in ((left_name,left,'left'),(right_name,right,'right')):
                    old_width = float(layer.width)
                    b.identify_layer(layer,master,axes,200,head,master_layer=head==100)
                    layer.setAnchors_({})
                    shift = -old_width if side == 'left' else 0
                    for path in layer.paths:
                        for node in path.nodes:
                            x,y = b.point_xy(node)
                            node.setPositionFast_(NSMakePoint(center_x+sign*(sy-y),sign*(x+shift)))
                    layer.setWidthFast_(width)
                    b.clear_metric_keys(layer)
                    upper = (side == 'right') == (sign == 1)
                    b.set_anchor(layer,'_up' if upper else '_down',anchor_x,0)
                    layer.setNeedUpdateShapes()
                    made[name].append(layer)
                middle_name = b.middle_name(source['kind'],source['bucket'])
                for length in b.KNOTS:
                    matches = []
                    for layer in font.glyphs[middle_name].layers:
                        if str(layer.associatedMasterId) != master_id:
                            continue
                        location = 200 if str(layer.layerId) == master_id else b.coordinate(layer,tags['ARLN'])
                        if location == length:
                            matches.append(layer)
                    if len(matches) != 1:
                        raise RuntimeError('Ambiguous middle control: ' + middle_name)
                    layer = matches[0].copy()
                    advance = float(layer.width)
                    b.identify_layer(layer,master,axes,length,head,master_layer=(length,head)==(200,100))
                    layer.setAnchors_({})
                    # The shared smart middles are rectangular shafts. Bake their
                    # exact master stem rows at every length control, avoiding
                    # another nested smart-component interpolation in the font.
                    layer.setShapes_([])
                    for low,high in b.stem_profile(font,master_id,source['kind']):
                        path = GSPath()
                        path.closed = True
                        for x,y in ((0,low),(advance,low),(advance,high),(0,high)):
                            node = GSNode(NSMakePoint(center_x+sign*(sy-y),cy+sign*(x-advance/2)),type=LINE)
                            node.setPositionFast_(NSMakePoint(center_x+sign*(sy-y),cy+sign*(x-advance/2)))
                            path.nodes.append(node)
                        layer.addShape_(path)
                    layer.setWidthFast_(width)
                    b.clear_metric_keys(layer)
                    b.set_anchor(layer,'up',anchor_x,cy+advance/2)
                    b.set_anchor(layer,'down',anchor_x,cy-advance/2)
                    layer.setNeedUpdateShapes()
                    made[mid_name].append(layer)
            parent = GSLayer()
            b.identify_layer(parent,master,axes,200,100,master_layer=True)
            components = [GSComponent(n) for n in (mid_name,left_name,right_name)]
            parent.setShapes_(components)
            for c in components:
                c.setAlignment_(1)
            components[1].anchor = 'down' if sign == 1 else 'up'
            components[2].anchor = 'up' if sign == 1 else 'down'
            made[parent_name].append(parent)
        prepared.update(made)
    font.disableUpdateInterface()
    try:
        for row in rows:
            for name in (*names(row)[1:],row['glyph']):
                owner = font.glyphs[name]
                if owner is None:
                    owner = GSGlyph(name)
                    font.addGlyph_(owner)
                owner.export = name == row['glyph']
                owner.unicodes = [row['unicode']] if owner.export else []
                b.clear_metric_keys(owner)
                if owner.userData[b.MATH_KEY] is not None:
                    del owner.userData[b.MATH_KEY]
                b.install_layers(owner,prepared[name])
                for layer in owner.layers:
                    if layer.userData[b.MATH_KEY] is not None:
                        del layer.userData[b.MATH_KEY]
                    layer.setNeedUpdateShapes()
                    # Only the parent needs attachment. Manual middle controls
                    # and path ends do not need whole-font alignment proxies.
                    if name == row["glyph"]:
                        layer.setNeedsAlignment()
                        layer.doAlignComponents()
            if verbose:
                print('Built vertical',row['unicode'],row['glyph'],'from',row['source'],90*row['rotation'])
    finally:
        font.enableUpdateInterface()
    with open(progress_path, 'w') as stream:
        json.dump(dict(completed=[r['glyph'] for r in rows]), stream)
    return [n for row in rows for n in names(row)]


def verify(font, rows=None, master_indices=None, locations=None):
    from GlyphsApp import GSInstance, GSFont
    b = model_module()
    rows = rows or inventory()
    masters = list(font.masters)
    if master_indices is not None:
        masters = [masters[i] for i in master_indices]
    locations = locations or ((200,100),(100,100),(0,100),(100,200))
    expected = {}
    for master in masters:
        for row in rows:
            for head in set(h for l,h in locations):
                source,left,right,width,sy,cy,margin,blanks = controls(font,row,master,head,b)
                expected[(str(master.id),row['glyph'],head)] = (source['bucket'],width,margin,blanks)
    # Interpolate only the new path-based family. Keeping unrelated horizontal
    # smart components in this measurement font would trigger their expensive
    # nested interpolation even though they are not part of the test.
    measure = GSFont()
    measure.setAxes_([a.copy() for a in font.axes])
    measure.setFontMasters_([m.copy() for m in font.masters])
    for name in [n for row in rows for n in names(row)]:
        measure.addGlyph_(font.glyphs[name].copyWithOptions_(63))
    checks = []
    failures = []
    for master in masters:
        for length,head in locations:
            instance = GSInstance()
            instance.setFont_(measure)
            for axis in font.axes:
                value = {'ARLN':length,'ARHD':head}.get(str(axis.axisTag),float(master.axisValueValueForId_(str(axis.id))))
                instance.setAxisInternalValueValue_forId_(value,str(axis.id))
            proxy = instance.interpolatedFontProxy
            for row in rows:
                layer = proxy.glyphForName_(row['glyph']).layers[0]
                bounds = layer.bounds
                bucket,width,margin,blanks = expected[(str(master.id),row['glyph'],head)]
                wanted_height = b.expected_width(bucket,length,b.constants_for_master(master))-blanks
                actual_margin = bounds.origin.x
                right_margin = layer.width-bounds.origin.x-bounds.size.width
                errors = [abs(bounds.size.height-wanted_height),abs(layer.width-width),abs(bounds.origin.y+bounds.size.height/2-265),abs(actual_margin-margin),abs(right_margin-margin)]
                components = list(layer.components)
                if len(components) != 3 or any(c.alignment != 1 for c in components):
                    raise RuntimeError('Incorrect component structure: ' + row['glyph'])
                shaft = components[0].bounds
                ends = sorted([c.bounds for c in components[1:]],key=lambda q:q.origin.y)
                if shaft.size.height > .01:
                    gap = max(0.,ends[1].origin.y-shaft.origin.y-shaft.size.height,shaft.origin.y-ends[0].origin.y-ends[0].size.height)
                else:
                    gap = max(0.,ends[1].origin.y-ends[0].origin.y-ends[0].size.height)
                errors.append(gap)
                result = dict(glyph=row['glyph'],master=str(master.name),length=length,head=head,height=float(bounds.size.height),expectedHeight=wanted_height,maxError=float(max(errors)),joinGap=float(gap))
                checks.append(result)
                if result['maxError'] > 1.01:
                    failures.append(result)
            print('Checked vertical location',str(master.name),length,head,'failures',len(failures))
    report = dict(checks=len(checks),maxError=max(r['maxError'] for r in checks),maxJoinGap=max(r['joinGap'] for r in checks),failures=failures,samples=checks)
    print('VERTICAL CHECKS',report['checks'],'failures',len(failures),'max error',report['maxError'],'max gap',report['maxJoinGap'])
    return report
