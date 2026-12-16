"""Native base alignment and existing-anchor attachment for sim recipes."""
import math


def install(font,helpers,target,plans,basePartIndex,attachments,negation='',pairedMinusIndices=None,negationAnchor='',**kwargs):
    from GlyphsApp import GSComponent
    mapping={int(a['part']):a['anchor'] for a in attachments}
    records=[]
    for p in plans:
        l=target.layers[p['id']]
        if l is None:raise RuntimeError('Missing target master layer')
        base=int(basePartIndex);order=[base]+[i for i in range(len(p['parts'])) if i!=base]
        old_settings={c.componentName:dict(c.pieceSettings() or {}) for c in l.components if c.componentName=='_not'}
        components={i:GSComponent(p['parts'][i]) for i in order}
        stroke=GSComponent('_not') if p['stroke'] else None
        l.setShapes_([components[i] for i in order]+([stroke] if stroke else []))
        dx=-p['transforms'][base][4];dy=-p['transforms'][base][5]
        for i,c in components.items():
            t=list(p['transforms'][i]);t[4]+=dx;t[5]+=dy
            c.setTransformStructFast_grid_(tuple(t),(0.,0.,0,0,1,1,0,1));c.setTraverseAnchors_(True)
            c.setAlignment_(1 if i==base or i in mapping else -1)
            if i in mapping:c.anchor=mapping[i]
        if stroke:
            t=list(p['stroke']);t[4]+=dx;t[5]+=dy
            stroke.setTransformStructFast_grid_(tuple(t),(0.,0.,0,0,1,1,0,1));stroke.setTraverseAnchors_(True)
            auto_not=bool(negationAnchor) or (negation=='all' and p['parts'][base] in ('less','greater')) or (negation in ('all','equal') and p['parts'][base]=='equal')
            stroke.setAlignment_(1 if auto_not else -1)
            if auto_not:stroke.anchor=negationAnchor or ('not.equal' if p['parts'][base]=='equal' else 'not')
            settings=p['values'] if auto_not else old_settings.get('_not',p['values'])
            for key,value in settings.items():stroke.smartComponentValues[key]=int(round(float(value)))
        l.leftMetricsKey=None;l.rightMetricsKey=None;l.widthMetricsKey=None
        l.setWidthFast_(font.glyphs[p['parts'][base]].layers[p['id']].width)
        l.setNeedUpdateShapes();l.doAlignComponents()
        if pairedMinusIndices:
            upper,lower=pairedMinusIndices;a=components[upper];b=components[lower];ab=a.bounds
            # Keep exactly the reference paired-bar gap after an upper bar's
            # native attachment has changed its position.
            planned_gap=p['placed'][upper][1]-(p['placed'][lower][1]+p['placed'][lower][3])
            source=font.glyphs['minus'].layers[p['id']].bounds
            t=list(b.transform);t[4]=float(ab.origin.x+ab.size.width/2-source.origin.x-source.size.width/2);t[5]=float(ab.origin.y-planned_gap-source.origin.y-source.size.height)
            b.setTransformStructFast_grid_(tuple(t),(0.,0.,0,0,1,1,0,1))
        if stroke:
            auto_not=bool(negationAnchor) or (negation=='all' and p['parts'][base] in ('less','greater')) or (negation in ('all','equal') and p['parts'][base]=='equal')
            if negation=='sim':selected=[components[p['parts'].index('sim.relation')]]
            elif negation=='equal':selected=[components[i] for i in pairedMinusIndices] if pairedMinusIndices else [components[p['parts'].index('equal')]]
            else:selected=list(components.values())
            lo=min(c.bounds.origin.y for c in selected);hi=max(c.bounds.origin.y+c.bounds.size.height for c in selected)
            source=font.glyphs['_not'].layers[p['id']];center=source.anchors['center'].position
            if auto_not:
                t=stroke.transform;cy=float(center.y+t[5]);b=source.bounds
                halves={'lengthlower':float(center.y-b.origin.y),'lengthupper':float(b.origin.y+b.size.height-center.y)}
                distances={'lengthlower':cy-float(lo)+14,'lengthupper':float(hi)-cy+14}
                axes={a.name:helpers['axis_identifier'](a) for a in helpers['glyph_smart_axes'](font.glyphs['_not'])}
                for key in halves:stroke.smartComponentValues[axes[key]]=max(1,min(200,int(math.ceil(100*distances[key]/halves[key]))))
            else:
                t=list(stroke.transform);t[4]=float(l.width)/2-float(center.x);t[5]=float(lo+hi)/2-float(center.y)
                stroke.setTransformStructFast_grid_(tuple(t),(0.,0.,0,0,1,1,0,1))
        l.setNeedUpdateShapes();l.doAlignComponents()
        # A manual base retains the vertical centering offset while the other
        # components continue to follow their selected attachment anchors.
        base_component=components[base]
        center_stack=bool(kwargs.get('centerStackOnMathAxis',False))
        if center_stack:
            if stroke or pairedMinusIndices or len(mapping)!=len(components)-1:
                raise RuntimeError('Stack centering requires a fully attached, unnegated stack')
            before=[tuple(c.transform) for c in l.components]
            bounds=l.bounds
            dy=float(helpers['math_axis_for_layer'](font,l))-float(bounds.origin.y+bounds.size.height/2)
            # Native attachment rounds component translations to the unit grid.
            # Shift the stack by a whole unit to preserve both anchor gaps.
            dy=float(round(dy))
            base_component.setAlignment_(-1)
            for c,old in zip(l.components,before):
                t=list(old);t[5]+=dy
                c.setTransformStructFast_grid_(tuple(t),(0.,0.,0,0,1,1,0,1))
            l.setNeedUpdateShapes();l.setNeedsAlignment();l.doAlignComponents()
            for c,old in zip(l.components,before):
                current=tuple(c.transform)
                if any(abs(float(current[i])-float(old[i]))>0.01 for i in range(5)) or abs(float(current[5])-float(old[5])-dy)>0.01:
                    raise RuntimeError('Stack attachment shifted unexpectedly: '+target.name+' '+l.name+' '+str((c.componentName,old,current,dy)))
            bounds=l.bounds
            if abs(float(bounds.origin.y+bounds.size.height/2)-float(helpers['math_axis_for_layer'](font,l)))>0.50001:
                raise RuntimeError('Stack is not centered on math axis: '+target.name+' '+l.name)
        if not center_stack and not base_component.doesAlign():raise RuntimeError('Base not automatically aligned: '+target.name+' '+l.name)
        for i,anchor in mapping.items():
            if not components[i].doesAttach():raise RuntimeError('Anchor attachment failed: '+target.name+' '+anchor+' '+l.name)
        if stroke and auto_not and not stroke.doesAttach():raise RuntimeError('Negation attachment failed: '+target.name)
        records.append(dict(master=p['id'],base=p['parts'][base],attachments=mapping,components=[dict(name=c.componentName,alignment=int(c.alignment),effectiveAlignment=int(c.effectiveAlignment()),anchor=c.anchor,transform=list(c.transform)) for c in l.components]))
    target.resetMasterCompatibilityCheckStatus()
    if not target.mastersCompatible:raise RuntimeError('Incompatible automatically aligned recipe '+target.name)
    return records
