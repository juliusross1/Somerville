"""U+2A74 arrangement for the shared plist recipe runner; no save/export."""

def run(font, helpers, verbose=False, glyph="doubleColonEqual", gap=80, **_kwargs):
    from GlyphsApp import GSComponent
    target,colon,equal=font.glyphs[glyph],font.glyphs["ratio"],font.glyphs["equal"]
    if any(g is None for g in (target,colon,equal)):
        raise RuntimeError("Missing double-colon-equal dependency")
    prepared=[]
    for layer in target.layers:
        cl=colon.layers[layer.associatedMasterId];eq=equal.layers[layer.associatedMasterId]
        if cl is None or eq is None:raise RuntimeError("Missing dependency master")
        prepared.append((layer,cl.bounds,eq.bounds,float(eq.width),helpers["math_axis_for_layer"](font,layer)))
    for layer,cb,eb,width,axis in prepared:
        components=[GSComponent("ratio"),GSComponent("ratio"),GSComponent("equal")]
        layer.setShapes_(components)
        for index,component in enumerate(components):
            b=cb if index<2 else eb
            x=float(eb.origin.x)+index*(float(cb.size.width)+float(gap))
            helpers["disable_component_alignment"](component)
            if not helpers["set_component_transform"](component,(1,0,0,1,x-b.origin.x,axis-b.origin.y-b.size.height/2)):
                raise RuntimeError("Could not position double-colon-equal component")
        layer.width=width+2*(float(cb.size.width)+float(gap))
        helpers["log"]("%s/%s: ratio + ratio + equal, ink gaps %s, axis %s"%(glyph,layer.name,gap,axis),verbose)
