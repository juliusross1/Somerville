"""Promote current docked horizontal artwork, preserving default spacing.

Native Glyphs 4 operation. Call migrate(font, plan) through an authorized MCP
script. Never saves. Designed to be rehearsed on a duplicate first.
"""
import hashlib
import json
import re
from Foundation import NSMutableDictionary
from GlyphsApp import GSGlyphReference


def value(owner, key, default=None):
    result = getattr(owner, key, default)
    return result() if callable(result) else result


def bounds(layer):
    b = layer.bounds
    return tuple(float(v) for v in (b.origin.x, b.origin.y, b.size.width, b.size.height))


def geometry(layer):
    decomposed = layer.copyDecomposedLayer()
    return hashlib.sha256(repr([
        [(round(float(n.position.x), 5), round(float(n.position.y), 5), str(n.type))
         for n in p.nodes] for p in decomposed.paths]).encode()).hexdigest()


def set_transform(component, transform):
    # Keep fractional shaft lengths instead of snapping affine transforms.
    component.setTransformStructFast_grid_(transform, (0.,0.,0,0,1,1,0,1))
    if component.parent is not None:
        component.parent.setNeedUpdateShapes()


def layer_map(glyph):
    return {str(l.layerId): l for l in glyph.layers}


def migrate(font, plan):
    promotions = dict(plan['promotions'])
    helpers = dict(plan['helpers'])
    extra = list(plan['extra_horizontal'])
    aliases = {'rightArrow.lft': 'rightArrow.lft.vertical',
               'leftArrow.rgt': 'leftArrow.rgt.vertical'}
    replacements = {alternate: base for base, alternate in {**promotions, **helpers}.items()}
    deletions = {str(g.name) for g in font.glyphs
                 if '.ss17' in str(g.name) or '.docked' in str(g.name)}
    assert len(promotions) == 61 and len(deletions) == 108, 'Arrow inventory changed'
    assert set(str(m.id) for m in font.masters) == set(plan['masters'])
    for base, alternate in {**promotions, **helpers}.items():
        assert font.glyphs[base] is not None and font.glyphs[alternate] is not None, (base, alternate)
        assert layer_map(font.glyphs[base]).keys() == layer_map(font.glyphs[alternate]).keys(), base
    for name in extra:
        assert font.glyphs[name] is not None, name
    for name in aliases.values():
        assert font.glyphs[name] is None, name

    changed = set(promotions) | set(helpers) | set(extra)
    # Capture spacing before any shared component is replaced.
    spacing = {}
    for name in sorted(changed):
        spacing[name] = {str(l.layerId): {'bounds': bounds(l), 'width': float(l.width)}
                         for l in font.glyphs[name].layers}
    vertical_names = [str(g.name) for g in font.glyphs
                      if str(g.name).startswith(('up', 'down')) and str(g.name) not in deletions]
    vertical = {name: {str(l.layerId): (float(l.width), bounds(l), geometry(l))
                       for l in font.glyphs[name].layers} for name in vertical_names}
    metadata = {name: (str(font.glyphs[name].id), list(font.glyphs[name].unicodes or []),
                       bool(font.glyphs[name].export)) for name in changed}
    copied_layers = {base: [l.copy() for l in font.glyphs[alternate].layers]
                     for base, alternate in {**promotions, **helpers}.items()}
    copied_data = {base: dict(font.glyphs[alternate].userData or {})
                   for base, alternate in {**promotions, **helpers}.items()}
    token = re.compile(r'(?<![A-Za-z0-9_.])(' + '|'.join(
        re.escape(n) for n in sorted(replacements, key=len, reverse=True)) + r')(?![A-Za-z0-9_.])')

    def convert(obj, mapping=replacements, pattern=token):
        if isinstance(obj, GSGlyphReference):
            glyph = obj.glyph
            name = str(glyph.name)
            return GSGlyphReference(font.glyphs[mapping[name]]) if name in mapping else obj
        if isinstance(obj, str):
            return pattern.sub(lambda m: mapping[m.group(0)], obj)
        if isinstance(obj, dict) or hasattr(obj, 'allKeys'):
            return {convert(k, mapping, pattern): convert(obj[k], mapping, pattern) for k in obj.keys()}
        if isinstance(obj, (list, tuple)) or hasattr(obj, 'objectAtIndex_'):
            return [convert(x, mapping, pattern) for x in obj]
        return obj

    def remap(owner, mapping=replacements, pattern=token):
        for c in owner.components:
            if str(c.componentName) in mapping:
                transform = tuple(float(x) for x in c.transform)
                c.setComponentName_(mapping[str(c.componentName)])
                set_transform(c, transform)
        for k in list(owner.userData.keys()):
            owner.userData[k] = convert(owner.userData[k], mapping, pattern)
        for key in ('leftMetricsKey', 'rightMetricsKey', 'widthMetricsKey'):
            old = value(owner, key)
            if old:
                setattr(owner, key, pattern.sub(lambda m: mapping[m.group(0)], str(old)))

    font.disableUpdateInterface()
    try:
        # Preserve the old shared artwork only where the vertical family needs it.
        alias_pattern = re.compile(r'(?<![A-Za-z0-9_.])(' + '|'.join(
            re.escape(n) for n in aliases) + r')(?![A-Za-z0-9_.])')
        for old, new in aliases.items():
            copied = font.glyphs[old].copyWithOptions_(63)
            copied.setName_(new)
            copied.unicodes = []
            copied.export = False
            font.addGlyph_(copied)
        for new in aliases.values():
            g = font.glyphs[new]
            for l in g.layers:
                remap(l, aliases, alias_pattern)
            for k in list(g.userData.keys()):
                g.userData[k] = convert(g.userData[k], aliases, alias_pattern)
        for name in ('upArrow.bot', 'downArrow.top'):
            for l in font.glyphs[name].layers:
                remap(l, aliases, alias_pattern)

        # Keep default glyph objects, Unicode, export status, kerning, metrics keys.
        for base in copied_layers:
            target = font.glyphs[base]
            layers = NSMutableDictionary.dictionary()
            for l in copied_layers[base]:
                l.stopUpdates()
                remap(l)
                for c in l.components:
                    transform = tuple(float(v) for v in c.transform)
                    c.setAlignment_(-1)
                    set_transform(c, transform)
                l.setWidth_(spacing[base][str(l.layerId)]['width'])
                l.enableFutureUpdates()
                layers[str(l.layerId)] = l
            target.setLayers_(layers)
            for k in copied_data[base]:
                target.userData[k] = convert(copied_data[base][k])
        # Three encoded relatives use the same tails without an ss17 alternate.
        canonical_map = {base: base for base in helpers}
        for name in extra:
            for l in font.glyphs[name].layers:
                remap(l)

        # Set the old outer ink edges by translating ends and changing shafts only.
        spacing_report = []
        for name in sorted(set(promotions) | set(extra)):
            g = font.glyphs[name]
            for l in g.layers:
                desired = spacing[name][str(l.layerId)]
                old_x, old_y, old_w, old_h = desired['bounds']
                cs = list(l.components)
                assert len(cs) >= 3, (name, l.name, 'expected ends and shaft')
                for c in cs:
                    transform = tuple(float(v) for v in c.transform)
                    c.setAlignment_(-1)
                    set_transform(c, transform)
                l.setNeedUpdateShapes()
                left, right = cs[0], cs[-1]
                lx, _, lw, _ = bounds(left)
                rx, _, rw, _ = bounds(right)
                dl, dr = old_x-lx, old_x+old_w-rx-rw
                for i, c in enumerate(cs):
                    c.setAlignment_(-1)
                    a,b,cc,d,tx,ty = (float(v) for v in c.transform)
                    if i == 0:
                        set_transform(c, (a,b,cc,d,tx+dl,ty))
                    elif i == len(cs)-1:
                        set_transform(c, (a,b,cc,d,tx+dr,ty))
                    elif '.mid' in str(c.componentName).lower():
                        x, _, w, _ = bounds(c)
                        # At the minimum Arrow Length the original shaft can
                        # collapse and the two ends intentionally overlap.
                        scale = max(.00001,(w+dr-dl)/w) if w > .00001 else 1.
                        set_transform(c, (a*scale,b,cc*scale,d,tx*scale+(x+dl)-x*scale,ty))
                    else:
                        set_transform(c, (a,b,cc,d,tx+(dl+dr)/2.,ty))
                l.setWidth_(desired['width'])
                l.setNeedUpdateShapes()
                actual = bounds(l)
                assert abs(actual[0]-old_x) <= 1.1, (name,l.name,'left edge',actual,desired)
                assert abs(actual[0]+actual[2]-old_x-old_w) <= 1.1, (name,l.name,'right edge',actual,desired,[(str(c.componentName),bounds(c),tuple(c.transform)) for c in cs])
                assert abs(float(l.width)-desired['width']) < .01
                spacing_report.append({'glyph':name,'layer':str(l.name), 'layerId':str(l.layerId),
                    'width':float(l.width),'oldLSB':old_x,'newLSB':actual[0],
                    'oldRSB':desired['width']-old_x-old_w,
                    'newRSB':float(l.width)-actual[0]-actual[2]})

        # Assemblies in copied layers have been remapped together with components.
        # Removing the feature before glyphs prevents automatic alternate regeneration.
        font.setFeatures_([f for f in font.features if str(f.name) != 'ss17'])
        for name in sorted(deletions):
            font.removeGlyph_(font.glyphs[name])

        for name in changed:
            g = font.glyphs[name]
            assert (str(g.id), list(g.unicodes or []), bool(g.export)) == metadata[name], name
        for name in vertical_names:
            for l in font.glyphs[name].layers:
                old_width, old_bounds, old_geometry = vertical[name][str(l.layerId)]
                assert float(l.width) == old_width, (name,l.name,'vertical width changed')
                assert geometry(l) == old_geometry, (name,l.name,'vertical outlines changed')
                assert bounds(l) == old_bounds, (name,l.name,'vertical bounds changed')
        for g in font.glyphs:
            assert '.ss17' not in str(g.name) and '.docked' not in str(g.name)
            for l in g.layers:
                for c in l.components:
                    assert font.glyphs[str(c.componentName)] is not None, (g.name,'missing',c.componentName)
                    assert '.ss17' not in str(c.componentName) and '.docked' not in str(c.componentName)
                assert '.ss17' not in str(l.userData) and '.docked' not in str(l.userData), (g.name,'MATH references')
        for name in set(promotions) | set(extra):
            font.glyphs[name].resetMasterCompatibilityCheckStatus()
        report = {'promoted':sorted(promotions),'additionalHorizontal':extra,
                  'removedGlyphCount':len(deletions),'preservedVerticalGlyphs':vertical_names,
                  'verticalOnlyHelpers':list(aliases.values()), 'spacing':spacing_report}
        if plan.get('report_path'):
            with open(plan['report_path'],'w') as stream:
                json.dump(report,stream,indent=2)
        print('VERIFIED: promoted',len(promotions),'horizontal alternates plus',len(extra),'relatives;',
              len(spacing_report),'layers retain advances and sidebearings within 1.1 units;',
              len(vertical_names),'vertical glyphs unchanged; removed',len(deletions),'old alternate/helper glyphs.')
        return report
    finally:
        font.enableUpdateInterface()
