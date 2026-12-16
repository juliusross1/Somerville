"""Anchor-attached precedes/succeeds forms; the main body stays on its axis."""

# (lower component, whole-symbol negation, lower-sign negation, double)
SPECS={
 '227E':('sim.relation',False,False,False),'227F':('sim.relation',False,False,False),
 '2280':(None,True,False,False),'2281':(None,True,False,False),
 '22E0':('minus',True,False,False),'22E1':('minus',True,False,False),
 '22E8':('sim.relation',False,True,False),'22E9':('sim.relation',False,True,False),
 '2AAF':('minus',False,False,False),'2AB0':('minus',False,False,False),
 '2AB1':('minus',False,True,False),'2AB2':('minus',False,True,False),
 '2AB3':('equal',False,False,False),'2AB4':('equal',False,False,False),
 '2AB5':('equal',False,True,False),'2AB6':('equal',False,True,False),
 '2AB7':('approxequal',False,False,False),'2AB8':('approxequal',False,False,False),
 '2AB9':('approxequal',False,True,False),'2ABA':('approxequal',False,True,False),
 '2ABB':(None,False,False,True),'2ABC':(None,False,False,True)}
RIGHT={'227F','2281','22E1','22E9','2AB0','2AB2','2AB4','2AB6','2AB8','2ABA','2ABC'}
DONORS={
 '2280':'notless','2281':'notgreater','22E0':'notlessequal','22E1':'notgreaterequal',
 '22E8':'lessthanbutnotequivalentto','22E9':'greaterthanbutnotequivalentto',
 '2AB1':'lessThanAndSingleLineNotEqualTo','2AB2':'greaterThanAndSingleLineNotEqualTo',
 '2AB5':'lessnotequal','2AB6':'greaternotequal',
 '2AB9':'notasymptoticallyequalto','2ABA':'notasymptoticallyequalto'}

def ensure_anchor(layer,name,point):
    from GlyphsApp import GSAnchor
    if layer.anchors[name] is None:
        a=GSAnchor();a.name=name
        a._setPosition_precise_(point,point)
        layer.anchors.append(a)

def prepare(font,gap=50):
    """Only add missing owned anchors; preserve every authored anchor."""
    for m in font.masters:
        base=font.glyphs['precedes'].layers[m.id]
        approx=font.glyphs['approxequal'].layers[m.id]
        center=base.anchors['minus.bottom'].position
        incoming=approx.anchors['_approxequal'].position
        ensure_anchor(base,'approxequal.bottom',(center.x,base.bounds.origin.y-gap-(approx.bounds.origin.y+approx.bounds.size.height-incoming.y)))
        ensure_anchor(approx,'not.approxequal',(incoming.x,incoming.y))

def align(layer):
    layer.setNeedUpdateShapes();layer.setNeedsAlignment();layer.doAlignComponents()

def run(font,glyph,unicode,gap=50,**kwargs):
    from GlyphsApp import GSGlyph,GSComponent
    prepare(font,gap)
    lower,whole,negated,double=SPECS[unicode]
    target=font.glyphs[glyph]
    if target is None:
        target=GSGlyph(glyph);font.glyphs.append(target)
    body='succeeds' if unicode in RIGHT else 'precedes'
    target.unicode=unicode;target.export=True
    target.category='Symbol';target.subCategory='Math'
    target.tags=list(target.tags or [])+([] if 'Relation' in list(target.tags or []) else ['Relation'])
    target.color=font.glyphs['precedes'].color
    # These forms are entirely automatically aligned; no conflicting metrics keys.
    target.leftMetricsKey=None;target.rightMetricsKey=None;target.widthMetricsKey=None
    for m in font.masters:
        layer=target.layers[m.id]
        if unicode=='2ABC':
            source=font.glyphs['doublePrecedes']
            if source is None:raise RuntimeError('Build doublePrecedes first')
            ref=source.layers[m.id];c=GSComponent('doublePrecedes')
            layer.setShapes_([c])
            c.setTransformStructFast_grid_((-1.,0.,0.,1.,float(ref.width),0.),(0.,0.,0,0,1,1,0,1))
            c.setAlignment_(1);layer.setWidthFast_(ref.width);align(layer)
            if not c.doesAlign():raise RuntimeError('Double succeeds mirror did not align')
            continue
        components=[GSComponent(body)]
        if double:
            # Two bases connect natively through #exit / #entry.
            components.append(GSComponent(body))
        elif lower:
            c=GSComponent(lower)
            c.anchor={'minus':'minus.bottom','equal':'equal.bottom','sim.relation':'sim.bottom','approxequal':'approxequal.bottom'}[lower]
            components.append(c)
        if whole or negated:
            c=GSComponent('_not')
            c.anchor='not' if whole else {'minus':'not.minus','equal':'not.equal','sim.relation':'not.sim','approxequal':'not.approxequal'}[lower]
            donors=[c for c in font.glyphs[DONORS[unicode]].layers[m.id].components if c.componentName=='_not']
            if len(donors)!=1:raise RuntimeError('Missing unique not donor: '+DONORS[unicode])
            settings=dict(donors[0].pieceSettings() or {})
            c.setPieceSettings_(settings)
            components.append(c)
        layer.setShapes_(components)
        layer.leftMetricsKey=None;layer.rightMetricsKey=None;layer.widthMetricsKey=None
        layer.setWidthFast_(font.glyphs[body].layers[m.id].width)
        for c in components:c.setAlignment_(1)
        align(layer)
        if not components[0].doesAlign() or not all(c.doesAlign() if double else c.doesAttach() for c in components[1:]):
            raise RuntimeError('Attachment failed: '+glyph+' / '+m.name)
        if not all(c.alignment==1 for c in components):raise RuntimeError('Alignment disabled: '+glyph)
        if abs(components[0].transform[5])>.01:raise RuntimeError('Base left math axis: '+glyph)
        if whole or negated:
            if dict(components[-1].pieceSettings() or {})!=settings:raise RuntimeError('Smart settings changed')
    target.resetMasterCompatibilityCheckStatus()
    if not target.mastersCompatible:raise RuntimeError('Incompatible: '+glyph)
    return target
