"""Explicit sim relation stacks. Reuse donors; never create helper glyphs/anchors."""
import math


def _box(layer):
    b=layer.bounds
    return float(b.origin.x),float(b.origin.y),float(b.size.width),float(b.size.height)


def plan(font, helpers, glyph, unicode, parts, negation='', reverseSim=False, matchLessEquivalent=False, pairedMinusIndices=None, barGapSource='greaterThanAboveLessThanAboveDoubleLineEqual', axisComponent=None, **kwargs):
    required=set(parts)|{'lessorequivalent'}
    if pairedMinusIndices:required.add(barGapSource)
    if negation:required.add('_not')
    for name in required:
        if font.glyphs[name] is None:raise RuntimeError('Missing existing donor: '+name)
    axes={}
    if negation:
        axes={a.name:helpers['axis_identifier'](a) for a in helpers['glyph_smart_axes'](font.glyphs['_not'])}
        if not all(axes.get(k) for k in ('lengthlower','lengthupper')):raise RuntimeError('Missing _not smart axes')
    plans=[]
    for m in font.masters:
        layers=[font.glyphs[n].layers[m.id] for n in parts]
        if any(l is None for l in layers):raise RuntimeError('Missing donor master '+m.name)
        boxes=[_box(l) for l in layers]
        reference=font.glyphs['lessorequivalent'].layers[m.id]
        comps=list(reference.components)
        a=next(c for c in comps if c.componentName=='less')
        b=next(c for c in comps if c.componentName in ('sim','sim.relation'))
        gap=float(a.bounds.origin.y-b.bounds.origin.y-b.bounds.size.height)
        if gap<=0:raise RuntimeError('Invalid reference sim gap '+m.name)
        width=max(float(l.width) for l,n in zip(layers,parts) if n!='mathdot')
        axis=float(helpers['math_axis_for_layer'](font,reference))
        gaps=[gap]*(len(boxes)-1)
        if pairedMinusIndices:
            i,j=pairedMinusIndices
            if j!=i+1 or parts[i]!='minus' or parts[j]!='minus':raise RuntimeError('Invalid paired minus indices')
            bars=[c.bounds for c in font.glyphs[barGapSource].layers[m.id].components if c.componentName=='minus']
            if len(bars)!=2:raise RuntimeError('Expected two minus bars in '+barGapSource)
            upper,lower=sorted(bars,key=lambda b:b.origin.y,reverse=True)
            gaps[i]=float(upper.origin.y-lower.origin.y-lower.size.height)
            if gaps[i]<0:raise RuntimeError('Overlapping reference bars')
        height=sum(b[3] for b in boxes)+sum(gaps)
        y=axis+height/2
        transforms=[];placed=[]
        for index,(name,box) in enumerate(zip(parts,boxes)):
            x0,y0,w,h=box
            bottom=y-h
            tx=width/2-(x0+w/2)
            if reverseSim and name=='sim.relation':matrix=(-1.,0.,0.,1.,width/2+x0+w/2,bottom-y0)
            else:matrix=(1.,0.,0.,1.,tx,bottom-y0)
            transforms.append(matrix);placed.append((width/2-w/2,bottom,w,h));y=bottom-(gaps[index] if index<len(gaps) else 0)
        if matchLessEquivalent or axisComponent:
            # U+2273 is the counterpart of the approved U+2272, with its
            # comparison on the same math axis and the same lower sim gap.
            axis_index=parts.index(axisComponent) if axisComponent else 0
            shift=axis-(placed[axis_index][1]+placed[axis_index][3]/2)
            transforms=[t[:5]+(t[5]+shift,) for t in transforms]
            placed=[(x,y+shift,w,h) for x,y,w,h in placed]
        values={};stroke=None
        if negation:
            if negation=='sim':idx=parts.index('sim.relation');sel=[placed[idx]]
            elif negation=='equal':
                sel=[placed[i] for i in pairedMinusIndices] if pairedMinusIndices else [placed[parts.index('equal')]]
            else:sel=placed
            lo=min(b[1] for b in sel);hi=max(b[1]+b[3] for b in sel)
            cy=(lo+hi)/2;cx=width/2
            sl=font.glyphs['_not'].layers[m.id];anchor=sl.anchors['center']
            if anchor is None:raise RuntimeError('Missing existing _not center')
            _,sy,_,sh=_box(sl);ay=float(anchor.position.y)
            half=min(ay-sy,sy+sh-ay)
            value=max(1,min(200,int(math.ceil(100*((hi-lo)/2+14)/half))))
            values={axes[k]:value for k in ('lengthlower','lengthupper')}
            stroke=(1.,0.,0.,1.,cx-float(anchor.position.x),cy-ay)
        plans.append(dict(id=str(m.id),width=width,parts=list(parts),transforms=transforms,placed=placed,gap=gap,stroke=stroke,values=values))
    return plans


def run(font, helpers, glyph=None, unicode=None, parts=None, overwrite=False, verbose=False, **kwargs):
    from GlyphsApp import GSGlyph,GSLayer,GSComponent
    plans=plan(font,helpers,glyph,unicode,parts,**kwargs)
    target=font.glyphs[glyph]
    if target is not None and not overwrite:return target
    if target is None:
        target=GSGlyph(glyph);font.glyphs.append(target)
    if kwargs.get('preferAutomaticAlignment'):
        import importlib.util,os
        for p in plans:
            if target.layers[p['id']] is None:
                layer=GSLayer();layer.layerId=p['id'];layer.associatedMasterId=p['id'];target.layers.append(layer)
        path=os.path.join(os.path.dirname(__file__),'sim_relation_alignment.py')
        spec=importlib.util.spec_from_file_location('sim_relation_alignment_runtime',path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        module.install(font,helpers,target,plans,**kwargs)
        target.unicode=unicode;target.export=True;target.category='Symbol';target.subCategory='Math'
        return target
    for p in plans:
        layer=target.layers[p['id']]
        if layer is None:
            layer=GSLayer();layer.layerId=p['id'];layer.associatedMasterId=p['id'];target.layers.append(layer)
        components=[]
        for name,matrix in zip(p['parts'],p['transforms']):
            c=GSComponent(name);components.append(c)
        if p['stroke'] is not None:components.append(GSComponent('_not'))
        layer.setShapes_(components)
        for c,t in zip(components,p['transforms']+([p['stroke']] if p['stroke'] else [])):
            c.setAlignment_(-1);c.setTraverseAnchors_(False)
            c.setTransformStructFast_grid_(t,(0.,0.,0,0,1,1,0,1))
        if p['stroke'] is not None:
            for key,value in p['values'].items():components[-1].smartComponentValues[key]=value
        layer.leftMetricsKey=None;layer.rightMetricsKey=None;layer.widthMetricsKey=None
        layer.setWidthFast_(p['width']);layer.setNeedUpdateShapes()
    target.unicode=unicode;target.export=True;target.category='Symbol';target.subCategory='Math'
    target.resetMasterCompatibilityCheckStatus()
    if not target.mastersCompatible:raise RuntimeError('Incompatible relation '+glyph)
    return target
