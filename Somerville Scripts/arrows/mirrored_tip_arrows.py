"""Mirrored corner arrows from the current U+21B1 design. No save/export."""
import importlib.util
import json
import os


def build(font, glyph, unicode, flipX=False, flipY=False, overwrite=False, verbose=False, **kwargs):
    from GlyphsApp import GSGlyph, GSInstance
    from AppKit import NSMakePoint
    root = os.path.dirname(__file__)
    def module(name):
        spec = importlib.util.spec_from_file_location('tip_'+name, os.path.join(root,name+'.py'))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    b = module('horizontal_three_buckets')
    source = 'upArrowWithTipRight'
    scratch = module('diagonal_arrow_family').scratch_copy(font,{source})
    if font.glyphs[glyph] is not None and not overwrite:
        raise RuntimeError('Overwrite required: '+glyph)
    sx, sy = (-1 if flipX else 1), (-1 if flipY else 1)
    layers = []
    for original in scratch.glyphs[source].layers:
        layer = original.copy()
        tx,ty = (float(layer.width) if flipX else 0), (530 if flipY else 0)
        for path in layer.paths:
            for node in path.nodes:
                x,y = b.point_xy(node)
                node.setPositionFast_(NSMakePoint(sx*x+tx,sy*y+ty))
        for c in layer.components:
            a,z,d,e,x,y = tuple(float(v) for v in c.transform)
            c.setAlignment_(-1)
            c.setTraverseAnchors_(False)
            c.setTransformStructFast_grid_((sx*a,sy*z,sx*d,sy*e,sx*x+tx,sy*y+ty),(0.,0.,0,0,1,1,0,1))
        for anchor in layer.anchors:
            anchor.position = NSMakePoint(sx*anchor.position.x+tx,sy*anchor.position.y+ty)
        b.clear_metric_keys(layer)
        layer.correctPathDirection()
        layer.setNeedUpdateShapes()
        layers.append(layer)
    target = GSGlyph(glyph)
    target.unicodes=[unicode]
    target.export=True
    scratch.addGlyph_(target)
    b.install_layers(target,layers)
    checks=0
    maximum=0
    for master,midwidth in [(m,False) for m in scratch.masters]+[(m,True) for m in scratch.masters]:
        for length in (0,115,200):
            for head in (100,150,200):
                ins=GSInstance()
                ins.setFont_(scratch)
                for axis in scratch.axes:
                    value=float(master.axisValueValueForId_(str(axis.id)))
                    if midwidth and str(axis.axisTag).lower()=='wdth': value=104
                    if str(axis.axisTag)=='ARLN': value=length
                    elif str(axis.axisTag)=='ARHD': value=head
                    ins.setAxisInternalValueValue_forId_(value,str(axis.id))
                proxy=ins.interpolatedFontProxy
                src=proxy.glyphForName_(source).layers[0]
                dst=proxy.glyphForName_(glyph).layers[0]
                sb,db=src.bounds,dst.bounds
                error=max(abs(float(src.width-dst.width)),abs(float(sb.size.width-db.size.width)),abs(float(sb.size.height-db.size.height)))
                assert error<2.01,(glyph,str(master.name),length,head,error)
                assert len(dst.paths)==1 and len(dst.components)==1
                maximum=max(maximum,error)
                checks+=1
    font.disableUpdateInterface()
    try:
        existing=font.glyphs[glyph]
        if existing is None:
            font.addGlyph_(target.copyWithOptions_(63))
        else:
            existing.unicodes=[unicode]
            existing.export=True
            b.clear_metric_keys(existing)
            b.install_layers(existing,[l.copy() for l in target.layers])
        for layer in font.glyphs[glyph].layers: layer.setNeedUpdateShapes()
    finally:
        font.enableUpdateInterface()
    report=dict(glyph=glyph,unicode=unicode,layers=len(layers),nativeAxisChecks=checks,maximumBoundsDifference=maximum)
    print(json.dumps(report))
    return report
