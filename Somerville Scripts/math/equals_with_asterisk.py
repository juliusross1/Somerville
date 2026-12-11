"""U+2A6E assembled from equal and asteriskmath. No save/export."""
import importlib.util
import json
import os


def build(font, glyph='equalsWithAsterisk', gap=50, asteriskScale=0.66, overwrite=False, verbose=False, **kwargs):
    from GlyphsApp import GSGlyph, GSLayer, GSComponent, GSInstance
    root=os.path.join(os.path.dirname(__file__),'..','arrows')
    def load(name):
        spec=importlib.util.spec_from_file_location('asteq_'+name,os.path.join(root,name+'.py'))
        m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
    b=load('horizontal_three_buckets')
    scratch=load('diagonal_arrow_family').scratch_copy(font,{'equal','asteriskmath'})
    if font.glyphs[glyph] is not None and not overwrite:raise RuntimeError('Overwrite required: '+glyph)
    # Keep equal's existing attachment anchor: other relations use it too.
    for star_layer in scratch.glyphs['asteriskmath'].layers:
        eq_layer=scratch.glyphs['equal'].layers[str(star_layer.associatedMasterId)]
        eb,sb=eq_layer.bounds,star_layer.bounds
        attachment=eq_layer.anchors['center.top']
        assert attachment is not None, 'equal.center.top is required'
        mark_y=float(sb.origin.y)+(float(attachment.position.y)-float(eb.origin.y+eb.size.height)-float(gap))/float(asteriskScale)
        b.set_anchor(star_layer,'_center.top',float(sb.origin.x+sb.size.width/2),mark_y)
    made=[]
    for master in scratch.masters:
        mid=str(master.id)
        eq=scratch.glyphs['equal'].layers[mid];star=scratch.glyphs['asteriskmath'].layers[mid]
        eb,sb=eq.bounds,star.bounds
        center=float(eb.origin.x+eb.size.width/2)
        scale=float(asteriskScale)
        dx=center-scale*float(sb.origin.x+sb.size.width/2)
        dy=float(eb.origin.y+eb.size.height)+float(gap)-scale*float(sb.origin.y)
        layer=GSLayer();layer.layerId=mid;layer.associatedMasterId=mid
        base,mark=GSComponent('equal'),GSComponent('asteriskmath')
        layer.setShapes_([base,mark])
        for c in (base,mark):c.setAlignment_(1)
        mark.anchor='center.top'
        mark.setTransformStructFast_grid_((scale,0,0,scale,dx,dy),(0.,0.,0,0,1,1,0,1))
        layer.setWidthFast_(float(eq.width));made.append(layer)
    target=GSGlyph(glyph);target.unicodes=['2A6E'];target.export=True
    target.leftMetricsKey='=equal';target.rightMetricsKey='=equal'
    b.install_layers(target,made);scratch.addGlyph_(target)
    for layer in target.layers:
        layer.setNeedsAlignment();layer.doAlignComponents()
        assert all(c.automaticAlignment for c in layer.components)
    max_gap_error=0;max_center_error=0;checks=0
    for master,midwidth in [(m,False) for m in scratch.masters]+[(m,True) for m in scratch.masters]:
        ins=GSInstance();ins.setFont_(scratch)
        for axis in scratch.axes:
            value=float(master.axisValueValueForId_(str(axis.id)))
            if midwidth and str(axis.axisTag).lower()=='wdth':value=104
            ins.setAxisInternalValueValue_forId_(value,str(axis.id))
        out=ins.interpolatedFontProxy.glyphForName_(glyph).layers[0]
        out.setNeedsAlignment();out.doAlignComponents()
        assert len(out.components)==2
        eb,sb=[c.bounds for c in out.components]
        ge=abs(float(sb.origin.y-eb.origin.y-eb.size.height)-gap)
        ce=abs(float(sb.origin.x+sb.size.width/2-eb.origin.x-eb.size.width/2))
        assert max(ge,ce)<2.01,(str(master.name),ge,ce)
        max_gap_error=max(max_gap_error,ge);max_center_error=max(max_center_error,ce);checks+=1
    font.disableUpdateInterface()
    try:
        for layer in scratch.glyphs['asteriskmath'].layers:
            a=layer.anchors['_center.top']
            b.set_anchor(font.glyphs['asteriskmath'].layers[str(layer.layerId)],'_center.top',float(a.position.x),float(a.position.y))
        owner=font.glyphs[glyph]
        if owner is None:font.addGlyph_(target.copyWithOptions_(63))
        else:
            owner.unicodes=['2A6E'];owner.export=True
            owner.leftMetricsKey='=equal';owner.rightMetricsKey='=equal'
            b.install_layers(owner,[l.copy() for l in target.layers])
        for layer in font.glyphs[glyph].layers:layer.setNeedUpdateShapes()
    finally:font.enableUpdateInterface()
    report=dict(glyph=glyph,unicode='2A6E',layers=len(made),nativeChecks=checks,gap=gap,maxGapError=max_gap_error,maxCenterError=max_center_error)
    print(json.dumps(report));return report
