"""Anchor-based subset family. Only subset owns new anchors."""
import math

# unicode, upper/body, lower component, internal/upper dot, negation, axis policy
SPECS={
 '2284':('subset',None,None,'body','body'), '2285':('superset',None,None,'body','body'),
 '2286':('subset','minus',None,None,'body'), '2287':('superset','minus',None,None,'body'),
 '2288':('subset','minus',None,'all','body'), '2289':('superset','minus',None,'all','body'),
 '228A':('subset','minus',None,'bar','body'), '228B':('superset','minus',None,'bar','body'),
 '2ABD':('subset',None,'inside',None,'body'), '2ABE':('superset',None,'inside',None,'body'),
 '2ABF':('subset','plus',None,None,'body'), '2AC0':('superset','plus',None,None,'stack'),
 '2AC1':('subset','multiply',None,None,'body'), '2AC2':('superset','multiply',None,None,'body'),
 '2AC3':('subset','minus','above',None,'body'), '2AC4':('superset','minus','above',None,'body'),
 '2AC5':('subset','equal',None,None,'stack'), '2AC6':('superset','equal',None,None,'stack'),
 '2AC7':('subset','sim.relation',None,None,'stack'), '2AC8':('superset','sim.relation',None,None,'stack'),
 '2AC9':('subset','approxequal',None,None,'stack'), '2ACA':('superset','approxequal',None,None,'stack'),
 '2AD3':('subset','superset',None,None,'stack'), '2AD4':('superset','subset',None,None,'stack'),
 '2AD5':('subset','subset',None,None,'stack'), '2AD6':('superset','superset',None,None,'stack'),
}
LOWER={'minus':('minus.bottom','_minus'),'equal':('equal.bottom','_equal'),
       'sim.relation':('sim.bottom','_sim'),'approxequal':('approxequal.bottom','_approxequal'),
       'plus':('center.plus.bottom','_center'),'multiply':('center.multiply.bottom','_center'),
       'subset':('subset.bottom','_subset'),'superset':('subset.bottom','_subset')}

def incoming(font,helpers,name,mid,anchor):
    l=font.glyphs[name].layers[mid]
    a=l.anchors[anchor]
    if a is not None:return float(a.position.x),float(a.position.y)
    # Resolve interpolated smart-component anchors through the native layer.
    native=l.copyDecomposedLayer().anchors[anchor]
    if native is not None:return float(native.position.x),float(native.position.y)
    p=helpers['effective_layer_anchor_xy'](font,l,[anchor])
    if p is None:raise RuntimeError('Missing existing incoming anchor '+name+'.'+anchor)
    return float(p[0]),float(p[1])

def prepare(font,helpers,gap=50,**kwargs):
    """Create only subset anchors; all other donor anchors must already exist."""
    required=('subset','superset','minus','equal','sim.relation','approxequal','plus','multiply','mathdot','_not')
    for name in required:
        if font.glyphs[name] is None:raise RuntimeError('Missing donor '+name)
    plans=[]
    for layer in font.glyphs['subset'].layers:
        if not (layer.isMasterLayer or layer.isSpecialLayer):continue
        mid=layer.associatedMasterId;b=layer.bounds
        cx=float(b.origin.x+b.size.width/2);cy=float(b.origin.y+b.size.height/2)
        anchors={'_subset':(cx,cy)}
        for name,(out,inc) in LOWER.items():
            if name=='superset':continue
            donor=font.glyphs[name].layers[mid];d=donor.bounds
            if name=='subset':ix,iy=cx,cy
            else:ix,iy=incoming(font,helpers,name,mid,inc)
            offset=ix-float(d.origin.x+d.size.width/2)
            y=float(b.origin.y)-float(gap)-float(d.size.height)+iy-float(d.origin.y)
            anchors[out]=(cx+offset,y)
            # Same upright plus mark on a reflected base needs the opposite
            # source-side offset because its inherited _center is off-centre.
            if name=='plus':anchors[out+'.reflected']=(cx-offset,y)
        dx,dy=incoming(font,helpers,'mathdot',mid,'_dot');db=font.glyphs['mathdot'].layers[mid].bounds
        off=dx-float(db.origin.x+db.size.width/2)
        anchors['dot']=(cx+off,cy+dy-float(db.origin.y+db.size.height/2))
        anchors['dot.top']=(cx+off,float(b.origin.y+b.size.height)+float(gap)+dy-float(db.origin.y))
        nx,ny=incoming(font,helpers,'_not',mid,'_not');nb=font.glyphs['_not'].layers[mid].bounds
        noff=nx-float(nb.origin.x+nb.size.width/2)
        anchors['not']=(cx+noff,cy)
        mb=font.glyphs['minus'].layers[mid].bounds
        anchors['not.all']=(cx+noff,(float(b.origin.y+b.size.height)+float(b.origin.y)-float(gap)-float(mb.size.height))/2)
        plans.append((layer,anchors))
    for layer,anchors in plans:
        for name,pos in anchors.items():
            # Authored anchor positions belong to the donor, not consumers.
            if layer.anchors[name] is not None:continue
            if not helpers['set_layer_anchor'](layer,name,pos):raise RuntimeError('Could not add subset.'+name)
    return font.glyphs['subset']

def run(font,helpers,glyph=None,unicode=None,**kwargs):
    from GlyphsApp import GSComponent
    body,lower,dot,negation,policy=SPECS[unicode]
    body=kwargs.get('bodyGlyph',body)
    mirror_body=bool(kwargs.get('mirrorBody',False))
    target=font.glyphs[glyph]
    preserved={}
    preserved_name={'2ABF':'_smart.plus','2AC1':'_smart.times'}.get(unicode)
    if kwargs.get('preserveSmartSettings') and preserved_name is None:
        raise RuntimeError('No preservation component configured for '+str(unicode))
    if kwargs.get('preserveSmartSettings') and target is not None:
        for layer in target.layers:
            marks=[c for c in layer.components if c.componentName==preserved_name]
            if len(marks)>1:raise RuntimeError('Ambiguous existing '+preserved_name+' in '+glyph+' '+layer.name)
            if marks:preserved[str(layer.layerId)]=dict(marks[0].pieceSettings() or {})
    if target is None:
        if not kwargs.get('preserveSmartSettings'):raise RuntimeError('Create target first')
        target=helpers['action_create_glyph'](font,glyph=glyph,unicode=unicode,export=True)

    # All outgoing anchors come from subset, including on reflected superset.
    for layer in target.layers:
        mid=layer.associatedMasterId
        for name in (body,lower,'mathdot' if dot else None,'_not' if negation else None):
            if name and (font.glyphs[name] is None or font.glyphs[name].layers[mid] is None):raise RuntimeError('Missing donor layer '+str(name))
    for layer in target.layers:
        mid=layer.associatedMasterId
        base=GSComponent(body)
        if mirror_body:
            width=float(font.glyphs[body].layers[mid].width)
            base.setTransformStructFast_grid_((-1.,0.,0.,1.,width,0.),(0.,0.,0,0,1,1,0,1))
        components=[base];lower_c=dot_c=stroke=None
        # Put dot before lower mark so no inherited mark anchor can redirect it.
        if dot:
            dot_c=GSComponent('mathdot');dot_c.anchor='dot' if dot=='inside' else 'dot.top';components.append(dot_c)
        if lower:
            direct_smart={'2ABF':'_smart.plus','2AC1':'_smart.times','2AC2':'_smart.times'}.get(unicode)
            lower_c=GSComponent(direct_smart or lower)
            if direct_smart:
                source=list(font.glyphs[lower].layers[mid].components)
                if len(source)!=1 or source[0].componentName!=direct_smart:raise RuntimeError('Unexpected smart donor structure: '+lower)
                values=preserved.get(str(layer.layerId),dict(source[0].pieceSettings() or {}))
                lower_c.setPieceSettings_(values)
            out=LOWER[lower][0]
            if lower=='plus' and body=='superset':out+='.reflected'
            lower_c.anchor=out;components.append(lower_c)
        if negation:
            stroke=GSComponent('_not');stroke.anchor={'body':'not','all':'not.all','bar':'not.minus'}[negation];components.append(stroke)
        layer.setShapes_(components)
        for c in components:c.setAlignment_(1)
        layer.leftMetricsKey=None;layer.rightMetricsKey=None;layer.widthMetricsKey=None
        layer.setWidthFast_(font.glyphs[body].layers[mid].width)
        layer.setNeedUpdateShapes();layer.setNeedsAlignment();layer.doAlignComponents()
        for c in components[1:]:
            if not c.doesAttach():raise RuntimeError('Attachment failed: '+glyph+' '+layer.name+' '+c.componentName+' '+str(c.anchor))
        if stroke:
            region=[base] if negation=='body' else [lower_c] if negation=='bar' else [base,lower_c]
            lo=min(c.bounds.origin.y for c in region);hi=max(c.bounds.origin.y+c.bounds.size.height for c in region)
            donor=font.glyphs['_not'].layers[mid]
            incoming_name='_not.minus' if negation=='bar' else '_not'
            a=donor.anchors[incoming_name].position;db=donor.bounds
            pivot=float(a.y+stroke.transform[5]);margin=14.
            distances={'lengthlower':pivot-float(lo)+margin,'lengthupper':float(hi)-pivot+margin}
            halves={'lengthlower':float(a.y-db.origin.y),'lengthupper':float(db.origin.y+db.size.height-a.y)}
            axes={axis.name:helpers['axis_identifier'](axis) for axis in helpers['glyph_smart_axes'](font.glyphs['_not'])}
            for key in halves:stroke.smartComponentValues[axes[key]]=max(1,min(200,int(math.ceil(100*distances[key]/halves[key]))))
            layer.setNeedUpdateShapes();layer.setNeedsAlignment();layer.doAlignComponents()
        if policy=='stack':
            bounds=layer.bounds;axis=float(helpers['math_axis_for_layer'](font,layer))
            shift=float(round(axis-bounds.origin.y-bounds.size.height/2))
            base.setAlignment_(-1)
            for c in components:
                t=list(c.transform);t[5]+=shift
                c.setTransformStructFast_grid_(tuple(t),(0.,0.,0,0,1,1,0,1))
            layer.setNeedUpdateShapes();layer.setNeedsAlignment();layer.doAlignComponents()
            bounds=layer.bounds
            if abs(bounds.origin.y+bounds.size.height/2-axis)>0.50001:raise RuntimeError('Math-axis centering failed '+glyph+' '+layer.name)
        else:
            if not base.doesAlign() or abs(base.transform[5])>0.01:raise RuntimeError('Body alignment failed')
        for c in components[1:]:
            if not c.doesAttach():raise RuntimeError('Attachment lost after centering '+glyph)
        if lower_c:
            gap=base.bounds.origin.y-lower_c.bounds.origin.y-lower_c.bounds.size.height
            # Authored smart settings may change mark bounds. Preserve them
            # and let the existing attachment anchors determine placement.
            if str(layer.layerId) not in preserved and abs(gap-50)>0.50001:raise RuntimeError('Lower gap failed '+glyph+' '+layer.name+' '+str(gap))
        if dot_c and dot=='above':
            gap=dot_c.bounds.origin.y-base.bounds.origin.y-base.bounds.size.height
            if abs(gap-50)>0.50001:raise RuntimeError('Dot gap failed')
    target.unicode=unicode;target.export=True;target.category='Symbol';target.subCategory='Math'
    if 'Relation' not in list(target.tags):target.tags.append('Relation')
    target.resetMasterCompatibilityCheckStatus()
    if not target.mastersCompatible:raise RuntimeError('Incompatible masters '+glyph)
    return target
