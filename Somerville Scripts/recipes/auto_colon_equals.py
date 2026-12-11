"""Auto-aligned colon/equal chains, with local nonexporting attachment wrappers.

The wrappers leave ratio/equal anchors and designs untouched. Only their own
source components are positioned; main glyphs are entirely native auto chains.
"""
RATIO_HELPER = '_colonEqual.ratio'
EQUAL_HELPER = '_colonEqual.equal'


def run(font, helpers, verbose=False, glyph='colonequals', colonCount=1, gap=80,
        rebuildHelpers=True, useMathdot=False, **_kwargs):
    if useMathdot:
        return build_mathdot_colon(font, helpers, glyph, gap, verbose, colonCount)
    from GlyphsApp import GSComponent
    count=int(colonCount)
    if count not in (1,2) or count != float(colonCount):
        raise RuntimeError('Expected one or two colons')
    for name in ('ratio','equal'):
        if font.glyphs[name] is None:raise RuntimeError('Missing dependency '+name)
    plan=[]
    for master in font.masters:
        colon=font.glyphs['ratio'].layers[str(master.id)]
        equal=font.glyphs['equal'].layers[str(master.id)]
        if colon is None or equal is None:raise RuntimeError('Missing dependency master')
        plan.append((str(master.id),colon.bounds,equal.bounds,float(equal.width),helpers['math_axis_for_layer'](font,equal)))
    if rebuildHelpers:
        for name in (RATIO_HELPER,EQUAL_HELPER):
            helpers['action_create_glyph'](font,glyph=name,export=False,overwrite=True)
        for mid,cb,eb,width,axis in plan:
            for name,source,b,advance in ((RATIO_HELPER,'ratio',cb,float(cb.size.width)+float(gap)),
                                           (EQUAL_HELPER,'equal',eb,width)):
                layer=font.glyphs[name].layers[mid]
                component=GSComponent(source);layer.setShapes_([component])
                helpers['disable_component_alignment'](component)
                dx=float(eb.origin.x)-float(b.origin.x)
                dy=axis-float(b.origin.y)-float(b.size.height)/2
                if not helpers['set_component_transform'](component,(1,0,0,1,dx,dy)):
                    raise RuntimeError('Could not position wrapper source')
                layer.width=advance
                helpers['set_layer_anchor'](layer,'#entry',(0,0))
                helpers['set_layer_anchor'](layer,'#exit',(advance,0))
    for name in (RATIO_HELPER,EQUAL_HELPER):
        if font.glyphs[name] is None:raise RuntimeError('Missing wrapper '+name)
        font.glyphs[name].export=False
    target=helpers['action_create_glyph'](font,glyph=glyph,export=True,overwrite=True,
                                         unicode='2254' if count==1 else '2A74')
    for layer in target.layers:
        components=[GSComponent(RATIO_HELPER) for _ in range(count)]+[GSComponent(EQUAL_HELPER)]
        layer.setShapes_(components)
        for index,component in enumerate(components):
            component.setAlignment_(1)
            if index:component.anchor='#exit'
        layer.setNeedsAlignment();layer.doAlignComponents()
        helpers['log']('%s/%s: %i colons plus equal, native automatic chain'%(glyph,layer.name,count),verbose)
    return target


def build_mathdot_colon(font, helpers, glyph, gap, verbose=False, colonCount=1):
    """Two mathdots at the actual equal-bar centers; independent local wrappers."""
    from GlyphsApp import GSComponent
    count = int(colonCount)
    if count not in (1, 2) or count != float(colonCount):
        raise RuntimeError('Expected one or two colons')
    colon_name = '_colonEqual.mathdots'
    equal_name = 'equal'
    plan = []
    for name in ('mathdot', 'equal'):
        if font.glyphs[name] is None:
            raise RuntimeError('Missing dependency ' + name)
    for master in font.masters:
        mid = str(master.id)
        equal = font.glyphs['equal'].layers[mid]
        dot = font.glyphs['mathdot'].layers[mid]
        bars = list(equal.copyDecomposedLayer().paths)
        if len(bars) != 2:
            raise RuntimeError('Expected two equal bars: ' + master.name)
        ys = sorted(float(p.bounds.origin.y + p.bounds.size.height / 2) for p in bars)
        eb, db = equal.bounds, dot.bounds
        if db.size.width <= 0 or db.size.height <= 0:
            raise RuntimeError('Empty mathdot: ' + master.name)
        plan.append((mid, eb, db, ys, float(equal.width)))
    helpers['action_create_glyph'](font, glyph=colon_name, export=False, overwrite=True)
    for mid, eb, db, ys, width in plan:
        colon = font.glyphs[colon_name].layers[mid]
        components = [GSComponent('mathdot'), GSComponent('mathdot')]
        colon.setShapes_(components)
        for component, y in zip(components, ys):
            helpers['disable_component_alignment'](component)
            transform = (1, 0, 0, 1, float(eb.origin.x-db.origin.x),
                         y-float(db.origin.y+db.size.height/2))
            if not helpers['set_component_transform'](component, transform):
                raise RuntimeError('Could not position mathdot')
        advance = float(db.size.width) + float(gap)
        colon.width = advance
        helpers['set_layer_anchor'](colon, '#entry', (0, 0))
        helpers['set_layer_anchor'](colon, '#exit', (advance, 0))
        eq = font.glyphs[equal_name].layers[mid]
        helpers['set_layer_anchor'](eq, '#entry', (0, 0))
        helpers['set_layer_anchor'](eq, '#exit', (width, 0))
    target = helpers['action_create_glyph'](font, glyph=glyph, export=True,
                                            overwrite=True, unicode='2254' if count == 1 else '2A74')
    for layer in target.layers:
        components = [GSComponent(colon_name) for _ in range(count)] + [GSComponent(equal_name)]
        layer.setShapes_(components)
        for index, component in enumerate(components):
            component.setAlignment_(1)
            if index:
                component.anchor = '#exit'
        layer.setNeedsAlignment()
        layer.doAlignComponents()
    return target
