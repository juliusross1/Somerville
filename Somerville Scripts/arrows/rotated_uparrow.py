"""U+2191 from rotated horizontal parts. Never saves or exports a font.

The centered middle owns the inherited length controls. Its up/down anchors
attach the two ends; the assembled arrow needs only master layers.
"""
import json
import os
import uuid

NAMES = ("upArrow", "_upArrow.tail", "_upArrow.mid", "_upArrow.head")
SOURCES = ("rightArrow.lft.horizontal", "Arrow.mid.ShortShort.horizontal",
           "rightArrow.rgt.horizontal")


def model_module():
    import importlib.util
    path = os.path.join(os.path.dirname(__file__), "horizontal_three_buckets.py")
    spec = importlib.util.spec_from_file_location("uparrow_horizontal_model", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def detached(source_font, include_created=False):
    from GlyphsApp import GSFont
    roots = {"rightArrow", "equal", *SOURCES}
    if include_created:
        roots.update(NAMES)
    closure = set(roots)
    pending = list(roots)
    while pending:
        name = pending.pop()
        glyph = source_font.glyphs[name]
        if glyph is None:
            raise RuntimeError("Missing dependency: " + name)
        for layer in glyph.layers:
            for component in layer.components:
                name = str(component.componentName)
                if name not in closure:
                    closure.add(name)
                    pending.append(name)
    font = GSFont()
    font.setAxes_([a.copy() for a in source_font.axes])
    font.setFontMasters_([m.copy() for m in source_font.masters])
    for name in sorted(closure):
        font.addGlyph_(source_font.glyphs[name].copyWithOptions_(63))
    return font


def build(font, overwrite=False, verbose=False, **kwargs):
    from GlyphsApp import GSGlyph, GSComponent
    from AppKit import NSMakePoint
    model = model_module()
    axes, masters = list(font.axes), list(font.masters)
    tags = {str(a.axisTag): str(a.id) for a in axes}
    if not {"ARLN", "ARHD"}.issubset(tags):
        raise RuntimeError("Arrow Length and Arrow Head axes required")
    for name in ("rightArrow", "equal", *SOURCES):
        if font.glyphs[name] is None:
            raise RuntimeError("Missing source " + name)
    if not overwrite and any(font.glyphs[n] is not None for n in NAMES):
        raise RuntimeError("Enable Overwrite glyphs")
    prepared = {name: [] for name in NAMES}
    for master in masters:
        mid_id = str(master.id)
        eq = font.glyphs["equal"].layers[mid_id]
        eb = eq.bounds
        # Equal has symmetric sidebearings; average tolerates a one-unit roundoff.
        margin = (float(eb.origin.x) + float(eq.width-eb.origin.x-eb.size.width))/2
        if abs(float(eq.LSB-eq.RSB)) > 1:
            raise RuntimeError("equal must have symmetric spacing: " + str(master.name))
        for head in (100, 200):
            tail = model.donor_layer(font.glyphs[SOURCES[0]], master, axes, head)
            tip = model.donor_layer(font.glyphs[SOURCES[2]], master, axes, head)
            if tail.components or tip.components:
                raise RuntimeError("Normalized ends must contain paths")
            if abs(float(tail.width-tip.width)) > .01:
                raise RuntimeError("Rotated ends need common advances")
            axis = 265.0
            width = float(tip.bounds.size.height) + 2*margin
            center_x = width/2
            # ARHD can change the horizontal source's two outer bearings
            # differently. Compensate so the rotated *ink* stays centered.
            left_blank=float(tail.bounds.origin.x)
            right_blank=float(tip.width-tip.bounds.origin.x-tip.bounds.size.width)
            vertical_center=axis+(right_blank-left_blank)/2
            for name, layer, role in ((NAMES[1],tail,"tail"),(NAMES[3],tip,"head")):
                model.identify_layer(layer,master,axes,200,head,master_layer=head==100)
                layer.setAnchors_({})
                offset = -float(layer.width) if role == "tail" else 0.0
                for path in layer.paths:
                    for node in path.nodes:
                        x,y=model.point_xy(node)
                        node.setPositionFast_(NSMakePoint(center_x+axis-y,x+offset))
                layer.width=width
                model.clear_metric_keys(layer)
                model.set_anchor(layer,"_down" if role=="tail" else "_up",center_x,0)
                prepared[name].append(layer)
            for length in model.KNOTS:
                # Copy the original control, preserving explicit smart values.
                candidates=[]
                for layer in font.glyphs[SOURCES[1]].layers:
                    if str(layer.associatedMasterId)!=mid_id: continue
                    loc=model.coordinate(layer,tags["ARLN"])
                    if str(layer.layerId)==mid_id: loc=200
                    if loc==length: candidates.append(layer)
                if len(candidates)!=1:
                    raise RuntimeError("Ambiguous horizontal middle control")
                layer=candidates[0].copy()
                advance=float(layer.width)
                model.identify_layer(layer,master,axes,length,head,
                                     master_layer=(length,head)==(200,100))
                layer.setAnchors_({})
                for c in layer.components:
                    a,b,cx,d,tx,ty=tuple(c.transform)
                    c.setAlignment_(-1)
                    # Explicit up/down anchors make inherited smart anchors
                    # unnecessary and avoid expensive nested anchor traversal.
                    c.setTraverseAnchors_(False)
                    c.setTransformStructFast_grid_((-b,a,-d,cx,center_x+axis-ty,vertical_center+tx-advance/2),
                                                   (0.,0.,0,0,1,1,0,1))
                layer.width=width
                model.clear_metric_keys(layer)
                model.set_anchor(layer,"up",center_x,vertical_center+advance/2)
                model.set_anchor(layer,"down",center_x,vertical_center-advance/2)
                prepared[NAMES[2]].append(layer)
        parent=font.glyphs["rightArrow"].layers[mid_id].copy()
        model.identify_layer(parent,master,axes,200,100,master_layer=True)
        parent.setAnchors_({})
        components=[GSComponent(NAMES[i]) for i in (2,3,1)]
        parent.setShapes_(components)
        for c in components: c.setAlignment_(1)
        components[1].anchor="up"
        components[2].anchor="down"
        model.clear_metric_keys(parent)
        prepared[NAMES[0]].append(parent)
    for name in NAMES[1:]+NAMES[:1]:
        glyph=font.glyphs[name]
        if glyph is None:
            glyph=GSGlyph(name);font.addGlyph_(glyph)
        glyph.export=(name==NAMES[0])
        glyph.unicodes=["2191"] if name==NAMES[0] else []
        model.clear_metric_keys(glyph)
        # Old vertical MATH assemblies refer to the previous design.
        for key in (model.MATH_KEY,):
            if glyph.userData[key] is not None: del glyph.userData[key]
        for layer in prepared[name]:
            if layer.userData[model.MATH_KEY] is not None:
                del layer.userData[model.MATH_KEY]
        model.install_layers(glyph,prepared[name])
        for layer in glyph.layers:
            layer.setNeedUpdateShapes();layer.setNeedsAlignment();layer.doAlignComponents()
        if verbose: print(name,"layers",len(glyph.layers),"export",glyph.export)
    return list(NAMES)


def verify(font, report_path=None, dense=False):
    from GlyphsApp import GSInstance
    axes=list(font.axes)
    rows=[];failures=[]
    masters=list(font.masters) if dense else [font.masters[0],font.masters[1],font.masters[-2],font.masters[-1]]
    for master in masters:
        for length in (0,50,100,115,130,140,150,175,200):
            for head in ((100,125,150,175,200) if dense else (100,150,200)):
                ins=GSInstance();ins.setFont_(font)
                for axis in axes:
                    value=float(master.axisValueValueForId_(str(axis.id)))
                    if str(axis.axisTag)=="ARLN":value=length
                    elif str(axis.axisTag)=="ARHD":value=head
                    ins.setAxisInternalValueValue_forId_(value,str(axis.id))
                p=ins.interpolatedFontProxy
                up=p.glyphForName_(NAMES[0]).layers[0]
                right=p.glyphForName_("rightArrow").layers[0]
                eq=p.glyphForName_("equal").layers[0]
                for layer in (up,right,eq):layer.setNeedsAlignment();layer.doAlignComponents()
                u,r,e=up.bounds,right.bounds,eq.bounds
                margin=(float(e.origin.x)+float(eq.width-e.origin.x-e.size.width))/2
                row=dict(master=str(master.name),length=length,head=head,
                         width=float(up.width),height=float(u.size.height),
                         expectedHeight=float(r.size.width),centerY=float(u.origin.y+u.size.height/2),
                         lsb=float(u.origin.x),rsb=float(up.width-u.origin.x-u.size.width),expectedSB=margin,
                         componentPositions=[tuple(c.transform) for c in up.components])
                errors=[abs(u.size.height-r.size.width),abs(u.size.width-r.size.height),
                        abs(u.origin.y+u.size.height/2-265),abs(u.origin.x-margin),
                        abs(up.width-u.origin.x-u.size.width-margin)]
                middle,tip,tail=[c.bounds for c in up.components]
                if middle.size.height>.01:
                    gap=max(float(tip.origin.y-middle.origin.y-middle.size.height),
                            float(middle.origin.y-tail.origin.y-tail.size.height))
                else:
                    gap=float(tip.origin.y-tail.origin.y-tail.size.height)
                row["maximumJoinGap"]=gap
                errors.append(max(0,gap))
                row["maxError"]=float(max(errors))
                # Automatic component attachment rounds positions to the grid.
                if row["maxError"]>1.01: failures.append(row)
                rows.append(row)
                if report_path and len(rows)%12==0:
                    with open(report_path+".progress","w") as f:
                        json.dump(dict(completed=len(rows),master=str(master.name),
                                       length=length,head=head),f)
    report=dict(samples=rows,failures=failures,counts={n:len(font.glyphs[n].layers) for n in NAMES})
    if report_path:
        with open(report_path,"w") as f:json.dump(report,f,indent=2)
        with open(report_path+".progress","w") as f:
            json.dump(dict(completed=len(rows),finished=True,failures=len(failures)),f)
    print("Up-arrow checks",len(rows),"failures",len(failures))
    if failures:print("First failure",failures[0])
    return report
