"""U+2239 minus-colon, using the existing mathdot colon helper."""
def run(font, helpers, glyph='excess', gap=80, verbose=False, **kwargs):
    from GlyphsApp import GSComponent
    plan = []
    for name in ('minus', '_colonEqual.mathdots'):
        if font.glyphs[name] is None:
            raise RuntimeError('Missing dependency ' + name)
    for master in font.masters:
        mid = str(master.id)
        minus = font.glyphs['minus'].layers[mid]
        colon = font.glyphs['_colonEqual.mathdots'].layers[mid]
        mb, cb = minus.bounds, colon.bounds
        dx = float(mb.origin.x + mb.size.width + gap - cb.origin.x)
        dy = float(mb.origin.y + mb.size.height/2 - cb.origin.y - cb.size.height/2)
        width = float(cb.origin.x + cb.size.width + dx + minus.width - mb.origin.x - mb.size.width)
        plan.append((mid, dx, dy, width))
    target = helpers['action_create_glyph'](font, glyph=glyph, export=True,
                                            overwrite=True, unicode='2239')
    for mid, dx, dy, width in plan:
        layer = target.layers[mid]
        components = [GSComponent('minus'), GSComponent('_colonEqual.mathdots')]
        layer.setShapes_(components)
        for component in components:
            helpers['disable_component_alignment'](component)
        if not helpers['set_component_transform'](components[1], (1,0,0,1,dx,dy)):
            raise RuntimeError('Could not position colon')
        layer.width = width
    return target
