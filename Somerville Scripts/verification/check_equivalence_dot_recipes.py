"""Run both anchor-driven equivalence-dot recipes and verify live master layers.

MCP provides font and params.library. Never saves or exports.
"""
import importlib.util

spec=importlib.util.spec_from_file_location('equivalence_dot_recipe_lib',params['library'])
lib=importlib.util.module_from_spec(spec);spec.loader.exec_module(lib)
base=font.glyphs['equivalence'];dot=font.glyphs['mathdot']
assert base is not None and dot is not None
before={str(l.layerId):dict(width=float(l.width),bounds=tuple(float(v) for v in (l.bounds.origin.x,l.bounds.origin.y,l.bounds.size.width,l.bounds.size.height)),anchors={str(a.name):(float(a.position.x),float(a.position.y)) for a in l.anchors if str(a.name)!='center.top'}) for l in base.layers}
for recipe in ('identicalWithDotAbove_recipe.plist','equivalentWithFourDotsAbove_recipe.plist'):
    lib.run_recipe(recipe,verbose=True,overwrite_glyphs=True)
for layer in base.layers:
    old=before[str(layer.layerId)]
    assert float(layer.width)==old['width']
    assert tuple(float(v) for v in (layer.bounds.origin.x,layer.bounds.origin.y,layer.bounds.size.width,layer.bounds.size.height))==old['bounds']
    for name,position in old['anchors'].items():
        anchor=layer.anchors[name]
        assert anchor is not None and (float(anchor.position.x),float(anchor.position.y))==position
    b=layer.bounds;a=layer.anchors['center.top']
    assert abs(a.position.x-b.origin.x-b.size.width/2)<1.01
    db=dot.layers[layer.associatedMasterId].bounds
    assert abs(a.position.y-b.origin.y-b.size.height-50-db.size.height/2)<.01
helper=font.glyphs['mathdot.fourAbove'];assert helper is not None and not helper.export
assert len(helper.layers)==len(font.masters)
for name,unicode,overlay in (('identicalWithDotAbove','2A67','mathdot'),('equivalentWithFourDotsAbove','2A78','mathdot.fourAbove')):
    glyph=font.glyphs[name]
    assert glyph is not None and str(glyph.unicode).upper()==unicode and glyph.export
    assert len(glyph.layers)==len(font.masters)
    for layer in glyph.layers:
        layer.setNeedsAlignment();layer.doAlignComponents()
        components=list(layer.components)
        assert [str(c.componentName) for c in components]==['equivalence',overlay]
        assert all(int(c.alignment)!=-1 for c in components)
        b,mark=[c.bounds for c in components]
        source_anchor=base.layers[layer.associatedMasterId].anchors['center.top']
        mark_anchor=font.glyphs[overlay].layers[layer.associatedMasterId].anchors['_center']
        expected=lib.transformed_point(components[0],(source_anchor.position.x,source_anchor.position.y))
        actual=lib.transformed_point(components[1],(mark_anchor.position.x,mark_anchor.position.y))
        assert max(abs(a-b) for a,b in zip(actual,expected))<1.01,(name,layer.name,'anchor attachment')
        assert mark.origin.y-b.origin.y-b.size.height>=49,(name,layer.name,'clearance')
        reference=base.layers[layer.associatedMasterId]
        assert abs(layer.width-reference.width)<1,(name,layer.name,'advance')
        if overlay=='mathdot.fourAbove':
            h=helper.layers[layer.associatedMasterId]
            assert len(h.components)==4 and all(str(c.componentName)=='mathdot' for c in h.components)
            bounds=sorted([c.bounds for c in h.components],key=lambda v:v.origin.x)
            assert all(bounds[i+1].origin.x-bounds[i].origin.x-bounds[i].size.width>0 for i in range(3))
            assert max(abs(v.origin.y+v.size.height/2) for v in bounds)<1
            assert abs(mark.size.width-b.size.width)<1
        print(name,layer.name,'verified ink gap',mark.origin.y-b.origin.y-b.size.height,'width',layer.width)
print('PASS: both glyphs verified in eight masters; non-exporting four-dot helper; original equivalence outlines/widths/other anchors preserved. No save/export.')
