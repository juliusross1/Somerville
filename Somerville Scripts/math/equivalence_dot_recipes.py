"""Anchor-driven U+2A67 and U+2A78; no save/export operations."""


def prepare_anchors(font, helpers, verbose=False, **kwargs):
    base, dot = font.glyphs["equivalence"], font.glyphs["mathdot"]
    if base is None or dot is None:
        raise RuntimeError("Missing equivalence or mathdot")
    plan=[]
    for layer in base.layers:
        b=layer.bounds
        if b.size.width <= 0 or b.size.height <= 0:
            raise RuntimeError("Empty equivalence layer: "+str(layer.name))
        reference=dot.layers[str(layer.layerId)] or dot.layers[str(layer.associatedMasterId)]
        if reference is None or reference.bounds.size.height<=0:
            raise RuntimeError("Missing mathdot layer for "+str(layer.name))
        # The anchor attaches to the mark center, so include its radius to
        # leave 50 units of actual ink clearance below the single dot.
        y=b.origin.y+b.size.height+50+reference.bounds.size.height/2
        existing=layer.anchors["center.top"]
        # A clearance adjustment only moves the anchor vertically. Preserve
        # the existing horizontal position, including deliberate corrections.
        x=float(existing.position.x) if existing is not None else b.origin.x+b.size.width/2
        plan.append((layer,(x,y)))
    for layer in dot.layers:
        a=layer.anchors["_center"]
        if a is not None:
            b=layer.bounds
            if abs(a.position.x-b.origin.x-b.size.width/2)>1 or abs(a.position.y-b.origin.y-b.size.height/2)>1:
                raise RuntimeError("mathdot._center is not centered: "+str(layer.name))
    for layer,point in plan:
        if not helpers["set_layer_anchor"](layer,"center.top",point):
            raise RuntimeError("Could not set equivalence.center.top")
    for layer in dot.layers:
        if layer.anchors["_center"] is None:
            b=layer.bounds
            if not helpers["set_layer_anchor"](layer,"_center",(b.origin.x+b.size.width/2,b.origin.y+b.size.height/2)):
                raise RuntimeError("Could not set mathdot._center")
    helpers["log"]("Prepared equivalence.center.top for 50-unit single-dot ink clearance in %s layers."%len(plan),verbose)


def build_four_dot_mark(font, helpers, verbose=False, glyph="mathdot.fourAbove", overwrite=False, **kwargs):
    base,dot=font.glyphs["equivalence"],font.glyphs["mathdot"]
    if base is None or dot is None: raise RuntimeError("Missing four-dot dependency")
    plans=[]
    for master in font.masters:
        source=base.layers[str(master.id)]; reference=dot.layers[str(master.id)]
        b,db=source.bounds,reference.bounds
        if db.size.width <= 0: raise RuntimeError("Empty mathdot")
        scale=min(1.,float(b.size.width)*.2/float(db.size.width))
        plans.append((str(master.id),float(b.size.width),db,scale))
    target=helpers["action_create_glyph"](font,glyph=glyph,export=False,overwrite=overwrite)
    for lid,width,b,scale in plans:
        layer=target.layers[lid]
        components=[helpers["GSComponent"]("mathdot") for _ in range(4)]
        layer.setShapes_(components)
        for component,fraction in zip(components,(.1,11/30,19/30,.9)):
            helpers["disable_component_alignment"](component)
            dx=width*fraction-scale*(b.origin.x+b.size.width/2)
            dy=-scale*(b.origin.y+b.size.height/2)
            if not helpers["set_component_transform"](component,(scale,0,0,scale,dx,dy)):
                raise RuntimeError("Could not place four-dot component")
        layer.width=width
        if not helpers["set_layer_anchor"](layer,"_center",(width/2,0)):
            raise RuntimeError("Could not set four-dot attachment anchor")
        helpers["log"]("%s/%s: four mathdot components, scale %.5f"%(glyph,layer.name,scale),verbose)
    target.export=False
    return target
