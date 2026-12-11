"""U+21F4: anchor-attached smart circle on rightArrow; no save/export."""
import importlib.util
import json
import os


def stem_center(layer):
    """Midpoint from the tail's ink edge to the neck of the arrowhead."""
    parts=list(layer.components)
    tail,head=parts[0],parts[-1]
    neck=head.componentLayer.paths[0].bounds
    return (float(tail.bounds.origin.x)+float(head.transform[4])+float(neck.origin.x+neck.size.width))/2


def build(font, helpers, overwrite=False, verbose=False, **kwargs):
    from GlyphsApp import GSGlyph, GSLayer, GSComponent, GSInstance
    root=os.path.dirname(__file__)
    def load(name):
        spec=importlib.util.spec_from_file_location('circle_'+name,os.path.join(root,name+'.py'))
        m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        return m
    b=load('horizontal_three_buckets')
    scratch=load('diagonal_arrow_family').scratch_copy(font,{'rightArrow','_smart.circle.small'})
    name='rightArrowWithSmallCircle'
    if font.glyphs[name] is not None and not overwrite: raise RuntimeError('Overwrite required')
    arrow=scratch.glyphs['rightArrow']
    masters=list(scratch.masters);axes=list(scratch.axes)
    tags={str(a.axisTag):str(a.id) for a in axes}
    originals=list(arrow.layers)
    generated=[]
    # Explicit anchor controls allow center to follow variable advance. Retain
    # all component geometry and alignment from the original master layers.
    for master in masters:
        for length in b.KNOTS:
            for head in (100,200):
                layer=arrow.layers[str(master.id)].copy()
                b.identify_layer(layer,master,axes,length,head,master_layer=(length,head)==(200,100))
                generated.append(layer)
    b.install_layers(arrow,generated)
    for layer in arrow.layers:
        layer.setNeedUpdateShapes();layer.setNeedsAlignment();layer.doAlignComponents()
        b.set_anchor(layer,'center',stem_center(layer),265)
    target=GSGlyph(name);target.export=True;target.unicodes=['21F4']
    sizes=[];layers=[]
    for master in masters:
        layer=GSLayer();b.identify_layer(layer,master,axes,200,100,master_layer=True)
        layer.setParent_(arrow)
        base=GSComponent('rightArrow');circle=GSComponent('_smart.circle.small')
        layer.setShapes_([base,circle])
        base.setAlignment_(1);circle.setAlignment_(-1)
        axis=helpers['smart_axis_id_for_component'](scratch,circle,'height')
        assert axis is not None
        def size(value):
            assert helpers['set_component_smart_value'](circle,axis,value)
            circle.baseGlyphsHasChanged();layer.setNeedUpdateShapes()
            return float(circle.bounds.size.height)
        small,large=size(-100),size(0)
        assert large>small,(small,large)
        desired=340 if 'SemiExpanded' in str(master.name) else 300
        value=-100+100*(desired-small)/(large-small)
        actual=size(value)
        circle.anchor='center';circle.setAlignment_(1)
        layer.setNeedsAlignment();layer.doAlignComponents()
        sizes.append(dict(master=str(master.name),smartHeight=value,circleHeight=actual))
        layers.append(layer)
    b.install_layers(target,layers)
    scratch.addGlyph_(target)
    # The exporter cannot encode live anchor reattachment from a master-only
    # parent. Record the circle position at every length/head control and bake
    # its two contours, while retaining rightArrow as a reusable component.
    baked=[]
    for master in masters:
        for length in b.KNOTS:
            for head in (100,200):
                ins=GSInstance();ins.setFont_(scratch)
                for axis in axes:
                    value=float(master.axisValueValueForId_(str(axis.id)))
                    if str(axis.axisTag)=='ARLN':value=length
                    elif str(axis.axisTag)=='ARHD':value=head
                    ins.setAxisInternalValueValue_forId_(value,str(axis.id))
                proxy=ins.interpolatedFontProxy
                resolved=proxy.glyphForName_(name).layers[0]
                resolved.setNeedsAlignment();resolved.doAlignComponents()
                parts=list(resolved.components)
                if len(parts)==2:
                    circle=parts[1]
                    paths=[p.copy() for p in circle.componentLayer.copyDecomposedLayer().paths]
                    for p in paths:p.applyTransform(circle.transform)
                else:
                    assert len(resolved.paths)==2
                    paths=[p.copy() for p in resolved.paths]
                # Auto-aligned component transform storage can retain the
                # master placement even when its live bounds have moved.
                reference=proxy.glyphForName_('rightArrow').layers[0]
                expected=float(reference.anchors['center'].position.x)
                boxes=[p.bounds for p in paths]
                actual=(min(float(r.origin.x) for r in boxes)+max(float(r.origin.x+r.size.width) for r in boxes))/2
                from AppKit import NSMakePoint
                for p in paths:
                    for n in p.nodes:
                        x,y=b.point_xy(n)
                        n.setPositionFast_(NSMakePoint(x+expected-actual,y))
                layer=GSLayer()
                b.identify_layer(layer,master,axes,length,head,master_layer=(length,head)==(200,100))
                base=GSComponent('rightArrow');base.setAlignment_(1)
                layer.setShapes_([base]+paths)
                layer.setWidthFast_(float(resolved.width))
                baked.append(layer)
    assert len({str(b.path_signature(l)) for l in baked})==1
    b.install_layers(target,baked)
    scratch=load('diagonal_arrow_family').scratch_copy(scratch,{name,'rightArrow'})
    target=scratch.glyphs[name];arrow=scratch.glyphs['rightArrow']
    # Native interpolation checks cover head, length and intermediate widths.
    checks=0;max_center_error=0
    for master,midwidth in [(m,False) for m in masters]+[(m,True) for m in masters]:
        for length in (0,115,200):
            for head in (100,150,200):
                ins=GSInstance();ins.setFont_(scratch)
                for axis in axes:
                    value=float(master.axisValueValueForId_(str(axis.id)))
                    if midwidth and str(axis.axisTag).lower()=='wdth': value=104
                    if str(axis.axisTag)=='ARLN':value=length
                    elif str(axis.axisTag)=='ARHD':value=head
                    ins.setAxisInternalValueValue_forId_(value,str(axis.id))
                proxy=ins.interpolatedFontProxy
                out=proxy.glyphForName_(name).layers[0]
                out.setNeedsAlignment();out.doAlignComponents()
                if len(out.components)==2:
                    cb=out.components[1].bounds
                    center=float(cb.origin.x+cb.size.width/2)
                else:
                    # Native interpolation expands the smart circle into paths.
                    assert len(out.paths)==2,(len(out.components),len(out.paths))
                    boxes=[p.bounds for p in out.paths]
                    center=(min(float(r.origin.x) for r in boxes)+max(float(r.origin.x+r.size.width) for r in boxes))/2
                reference=proxy.glyphForName_('rightArrow').layers[0]
                error=abs(center-float(reference.anchors['center'].position.x))
                assert error<2.01,(str(master.name),length,head,error)
                max_center_error=max(error,max_center_error);checks+=1
    # Only after verification install anchors/controls and the new parent.
    font.disableUpdateInterface()
    try:
        live=font.glyphs['rightArrow']
        b.install_layers(live,[l.copy() for l in arrow.layers])
        existing=font.glyphs[name]
        if existing is None:font.addGlyph_(target.copyWithOptions_(63))
        else:
            existing.unicodes=['21F4'];existing.export=True
            b.install_layers(existing,[l.copy() for l in target.layers])
        for gname in ('rightArrow',name):
            for layer in font.glyphs[gname].layers:layer.setNeedUpdateShapes()
    finally:font.enableUpdateInterface()
    print(json.dumps(dict(glyph=name,rightArrowAnchorLayers=len(arrow.layers),bakedCircleLayers=len(baked),nativeAxisChecks=checks,maximumCenterError=max_center_error,sizes=sizes)))
    return name
