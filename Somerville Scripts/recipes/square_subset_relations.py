"""Square image/original family: automatic components and donor-owned anchors."""
import math

NAMES={'2290':'squareoriginalof','2291':'squareimageoforequalto','2292':'squareoriginaloforequalto',
       '22E2':'notsquareimageoforequalto','22E3':'notsquareoriginaloforequalto',
       '22E4':'squareimageofornotequalto','22E5':'squareoriginalofornotequalto'}
SPECS={'2291':('squareimageof',None),'2292':('squareoriginalof',None),
       '22E2':('squareimageof','all'),'22E3':('squareoriginalof','all'),
       '22E4':('squareimageof','bar'),'22E5':('squareoriginalof','bar')}

def prepare(font,helpers,**kwargs):
    base=font.glyphs['squareimageof'];subset=font.glyphs['subset']
    if base is None or subset is None:raise RuntimeError('Missing squareimageof or subset')
    plan=[]
    for m in font.masters:
        l=base.layers[m.id];ref=subset.layers[m.id]
        for name in ('minus.bottom','not.all'):
            if ref.anchors[name] is None:raise RuntimeError('Missing existing subset.'+name+' '+m.name)
            if l.anchors[name] is None:
                a=ref.anchors[name].position
                plan.append((l,name,(float(a.x),float(a.y))))
        for name,anchor in (('minus','_minus'),('minus','not.minus'),('_not','_not'),('_not','_not.minus')):
            if font.glyphs[name] is None or font.glyphs[name].layers[m.id].anchors[anchor] is None:
                raise RuntimeError('Missing existing '+name+'.'+anchor)
    for l,name,point in plan:
        if not helpers['set_layer_anchor'](l,name,point):raise RuntimeError('Could not add squareimageof.'+name)
    return base

def run(font,helpers,glyph=None,unicode=None,**kwargs):
    from GlyphsApp import GSComponent
    target=font.glyphs[glyph]
    if target is None:raise RuntimeError('Create target first')
    for layer in target.layers:
        mid=layer.associatedMasterId
        if unicode=='2290':
            ref=font.glyphs['squareimageof'].layers[mid];c=GSComponent('squareimageof')
            layer.setShapes_([c]);c.setTransformStructFast_grid_((-1.,0.,0.,1.,float(ref.width),0.),(0.,0.,0,0,1,1,0,1));c.setAlignment_(1)
            layer.setWidthFast_(ref.width)
            layer.setNeedUpdateShapes();layer.setNeedsAlignment();layer.doAlignComponents()
            if not c.doesAlign():raise RuntimeError('Mirror did not align')
            continue
        body,negation=SPECS[unicode]
        base=GSComponent(body);bar=GSComponent('minus');bar.anchor='minus.bottom'
        components=[base,bar];stroke=None
        if negation:
            stroke=GSComponent('_not');stroke.anchor='not.all' if negation=='all' else 'not.minus';components.append(stroke)
        layer.setShapes_(components)
        for c in components:c.setAlignment_(1)
        layer.leftMetricsKey=None;layer.rightMetricsKey=None;layer.widthMetricsKey=None
        layer.setWidthFast_(font.glyphs[body].layers[mid].width)
        layer.setNeedUpdateShapes();layer.setNeedsAlignment();layer.doAlignComponents()
        if not base.doesAlign() or not all(c.doesAttach() for c in components[1:]):raise RuntimeError('Attachment failed '+glyph+' '+layer.name)
        if stroke:
            region=[base,bar] if negation=='all' else [bar]
            lo=min(c.bounds.origin.y for c in region);hi=max(c.bounds.origin.y+c.bounds.size.height for c in region)
            incoming='_not' if negation=='all' else '_not.minus'
            donor=font.glyphs['_not'].layers[mid];p=donor.anchors[incoming].position;b=donor.bounds
            pivot=float(p.y+stroke.transform[5]);margin=14.
            distances={'lengthlower':pivot-float(lo)+margin,'lengthupper':float(hi)-pivot+margin}
            halves={'lengthlower':float(p.y-b.origin.y),'lengthupper':float(b.origin.y+b.size.height-p.y)}
            axes={a.name:helpers['axis_identifier'](a) for a in helpers['glyph_smart_axes'](font.glyphs['_not'])}
            for key in halves:stroke.smartComponentValues[axes[key]]=max(1,min(200,int(math.ceil(100*distances[key]/halves[key]))))
            layer.setNeedUpdateShapes();layer.setNeedsAlignment();layer.doAlignComponents()
        if not all(c.alignment==1 for c in components):raise RuntimeError('Automatic alignment disabled')
        if abs(base.transform[5])>.01:raise RuntimeError('Base moved vertically')
        if not all(c.doesAttach() for c in components[1:]):raise RuntimeError('Attachment lost')
        if negation=='bar' and stroke.bounds.origin.y+stroke.bounds.size.height>=base.bounds.origin.y:
            raise RuntimeError('Lower-bar slash reaches square body')
    target.unicode=unicode;target.export=True;target.category='Symbol';target.subCategory='Math'
    target.tags=list(target.tags or [])+([] if 'Relation' in list(target.tags or []) else ['Relation'])
    target.resetMasterCompatibilityCheckStatus()
    if not target.mastersCompatible:raise RuntimeError('Incompatible masters '+glyph)
    return target
