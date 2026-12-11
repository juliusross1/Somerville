"""One-off U+21B1 design, not a recipe. No save/export."""
import importlib.util
import json
import os

NAME = 'upArrowWithTipRight'
HEAD = 'rightArrow.rgt.horizontal'


def load(root, name):
    spec = importlib.util.spec_from_file_location('corner_'+name, os.path.join(root, name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(font, repository):
    from GlyphsApp import GSGlyph, GSLayer, GSPath, GSNode, GSComponent, GSInstance, LINE
    from AppKit import NSMakePoint
    root = os.path.join(repository, 'Somerville Scripts', 'arrows')
    model = load(root, 'horizontal_three_buckets')
    ne = load(root, 'rotated_northeast_arrow')
    family = load(root, 'diagonal_arrow_family')
    scratch = family.scratch_copy(font, {'upArrow', HEAD, 'equal', '_smart.Arrow.mid'})
    axes = list(scratch.axes)
    made = []
    control_checks = []
    for master in scratch.masters:
        mid = str(master.id)
        arm = 900.0 if 'SemiExpanded' in str(master.name) else 600.0
        profile = model.stem_profile(scratch, mid, 'single')
        assert len(profile) == 1
        low, high = profile[0]
        thickness = high-low
        eq = scratch.glyphs['equal'].layers[mid]
        eb = eq.bounds
        margin = (float(eb.origin.x)+float(eq.width-eb.origin.x-eb.size.width))/2
        x0, x1 = margin, margin+thickness
        stem_center = (x0+x1)/2
        tip_x = stem_center+arm
        width = tip_x+margin
        for head in (100, 200):
            donor = model.donor_layer(scratch.glyphs[HEAD], master, axes, head)
            hb = donor.bounds
            head_xmax = float(hb.origin.x+hb.size.width)
            head_ymax = float(hb.origin.y+hb.size.height)
            head_height = float(hb.size.height)
            neck=donor.paths[0].bounds
            neck_xmax=float(neck.origin.x+neck.size.width)
            shortened_arm=arm-(arm-head_xmax+neck_xmax)/2
            tip_x=stem_center+shortened_arm
            width=tip_x+margin
            for length in model.KNOTS:
                height = ne.up_arrow_height(scratch, master, length, head)
                height = max(height, head_height)
                bottom, top = 265-height/2, 265+height/2
                head_x = tip_x-head_xmax
                head_y = top-head_ymax
                lower, upper = head_y+low, head_y+high
                assert lower > bottom and head_x > x1
                # One continuous L outline: flat foot, square outside corner,
                # and a 30-unit overlap with the component's short shaft.
                points = [(x0,bottom),(x1,bottom),(x1,lower),
                          (head_x+30,lower),(head_x+30,upper),(x0,upper)]
                layer = GSLayer()
                model.identify_layer(layer, master, axes, length, head,
                                     master_layer=(length,head)==(200,100))
                path = GSPath()
                path.closed = True
                for x,y in points:
                    node = GSNode(NSMakePoint(x,y), type=LINE)
                    node.setPositionFast_(NSMakePoint(x,y))
                    path.nodes.append(node)
                layer.addShape_(path)
                component = GSComponent(HEAD)
                component.setAlignment_(-1)
                component.setTraverseAnchors_(False)
                component.setTransformStructFast_grid_((1,0,0,1,head_x,head_y),(0.,0.,0,0,1,1,0,1))
                layer.addShape_(component)
                layer.setWidthFast_(width)
                made.append(layer)
                control_checks.append((str(layer.layerId), height))
    target = GSGlyph(NAME)
    target.unicodes = ['21B1']
    target.export = True
    scratch.addGlyph_(target)
    model.install_layers(target, made)
    max_height_error = 0
    for lid,height in control_checks:
        layer = target.layers[lid]
        layer.setNeedUpdateShapes()
        box = layer.bounds
        error = abs(float(box.size.height)-height)
        max_height_error = max(error,max_height_error)
        assert error < 1.01, (lid,error)
    # Check inherited head geometry and fixed horizontal extent between length
    # knots, including intermediate widths, without touching the live font.
    checks = 0
    for master, midpoint in [(m,False) for m in scratch.masters]+[(m,True) for m in scratch.masters]:
        for head in (100,150,200):
            previous = None
            for length in (0,115,200):
                ins = GSInstance()
                ins.setFont_(scratch)
                for axis in axes:
                    value = float(master.axisValueValueForId_(str(axis.id)))
                    if midpoint and str(axis.axisTag).lower()=='wdth': value=104
                    if str(axis.axisTag)=='ARLN': value=length
                    elif str(axis.axisTag)=='ARHD': value=head
                    ins.setAxisInternalValueValue_forId_(value,str(axis.id))
                proxy = ins.interpolatedFontProxy
                layer = proxy.glyphForName_(NAME).layers[0]
                width = float(layer.width)
                if previous is not None: assert abs(width-previous)<1e-6
                previous = width
                assert len(layer.paths)==1 and len(layer.components)==1
                assert layer.bounds.size.height>0
                checks += 1
    # Installation is the only live write; preserve the source arrows.
    font.disableUpdateInterface()
    try:
        existing = font.glyphs[NAME]
        if existing is None:
            font.addGlyph_(target.copyWithOptions_(63))
        else:
            existing.unicodes=['21B1']
            existing.export=True
            model.clear_metric_keys(existing)
            model.install_layers(existing,[l.copy() for l in target.layers])
        for layer in font.glyphs[NAME].layers: layer.setNeedUpdateShapes()
    finally:
        font.enableUpdateInterface()
    print(json.dumps(dict(glyph=NAME,unicode='21B1',layers=len(made),
                          nativeAxisChecks=checks,maximumHeightError=max_height_error,
                          headComponent=HEAD,horizontalArms={'SemiCondensed':600,'SemiExpanded':900})))
