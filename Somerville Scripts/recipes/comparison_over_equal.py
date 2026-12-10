"""U+2266/U+2267: comparison above a full, unscaled equal component.

Top-to-bottom order is explicit. The complete stack is centered on the math
axis and uses the established 50-unit clear stack gap. No anchors on donors
are changed; no saving or export.
"""

BASES = {'lessoverequal': ('less','2266'), 'greateroverequal': ('greater','2267')}


def run(font, helpers, glyph=None, gap=50, verbose=False, **kwargs):
    from GlyphsApp import GSComponent
    if glyph not in BASES:
        raise RuntimeError('Unknown comparison over equal: ' + str(glyph))
    comparison, unicode = BASES[glyph]
    target = font.glyphs[glyph]
    if target is None:
        raise RuntimeError('Create target before arranging: ' + glyph)
    for name in (comparison,'equal'):
        if font.glyphs[name] is None:
            raise RuntimeError('Missing dependency: ' + name)
    plan = []
    for layer in target.layers:
        mid = str(layer.associatedMasterId)
        upper = font.glyphs[comparison].layers[mid]
        lower = font.glyphs['equal'].layers[mid]
        ub, lb = upper.bounds, lower.bounds
        axis = float(helpers['math_axis_for_layer'](font,layer))
        full_height = ub.size.height+float(gap)+lb.size.height
        top = axis+full_height/2
        center = ub.origin.x+ub.size.width/2
        upper_y = top-ub.origin.y-ub.size.height
        lower_y = top-ub.size.height-float(gap)-lb.origin.y-lb.size.height
        plan.append((layer,float(upper.width),
                     (1,0,0,1,0,upper_y),
                     (1,0,0,1,center-lb.origin.x-lb.size.width/2,lower_y)))
    for layer,width,upper_transform,lower_transform in plan:
        components = [GSComponent(comparison),GSComponent('equal')]
        layer.setShapes_(components)
        for component,transform in zip(components,(upper_transform,lower_transform)):
            component.setAlignment_(-1)
            component.setTraverseAnchors_(False)
            component.setTransformStructFast_grid_(transform,(0.,0.,0,0,1,1,0,1))
        layer.setWidthFast_(width)
        layer.setNeedUpdateShapes()
        if verbose:
            print('Arranged',glyph,layer.name,'top',comparison,'bottom equal','gap',float(gap))
    return target


def verify(font, helpers):
    rows=[]
    for name,(comparison,unicode) in BASES.items():
        glyph=font.glyphs[name]
        assert glyph is not None and glyph.export
        assert str(glyph.unicode).upper()==unicode
        assert len(glyph.layers)==len(font.masters)
        for layer in glyph.layers:
            layer.doAlignComponents()
            comps=list(layer.components)
            assert [str(c.componentName) for c in comps]==[comparison,'equal']
            assert all(c.alignment==-1 for c in comps)
            assert all(abs(c.transform[0]-1)<.0001 and abs(c.transform[3]-1)<.0001 for c in comps)
            a,b=[c.bounds for c in comps]
            gap=a.origin.y-b.origin.y-b.size.height
            axis=float(helpers['math_axis_for_layer'](font,layer))
            bounds=layer.bounds
            center_y=bounds.origin.y+bounds.size.height/2
            center_error=abs(a.origin.x+a.size.width/2-b.origin.x-b.size.width/2)
            assert abs(gap-50)<.02,(name,layer.name,'gap',gap)
            assert abs(center_y-axis)<.02,(name,layer.name,'math axis',center_y,axis)
            assert center_error<.02,(name,layer.name,'horizontal centering',center_error)
            source=font.glyphs['equal'].layers[layer.associatedMasterId]
            assert abs(b.size.width-source.bounds.size.width)<.02 and abs(b.size.height-source.bounds.size.height)<.02
            rows.append(dict(glyph=name,master=str(layer.name),gap=float(gap),width=float(layer.width),axis=float(axis),equalScale=[1,1]))
    return rows
