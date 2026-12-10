"""Raise equivalence.center.top for clear dot spacing; preserve live glyph designs.

Executed through Glyphs MCP with font and params.library. No save/export.
"""
import importlib.util

spec=importlib.util.spec_from_file_location('equivalence_dot_clearance_lib',params['library'])
lib=importlib.util.module_from_spec(spec);spec.loader.exec_module(lib)
base=font.glyphs['equivalence']
assert base is not None
names=('identicalWithDotAbove','equivalentWithFourDotsAbove')
for name in names:
    assert font.glyphs[name] is not None
before={str(l.layerId):dict(width=float(l.width),bounds=tuple(float(v) for v in (l.bounds.origin.x,l.bounds.origin.y,l.bounds.size.width,l.bounds.size.height)),x=float(l.anchors['center.top'].position.x),anchors={str(a.name):(float(a.position.x),float(a.position.y)) for a in l.anchors if str(a.name)!='center.top'}) for l in base.layers}
lib.action_prepare_equivalence_dot_anchors(font,verbose=True)
for layer in base.layers:
    old=before[str(layer.layerId)]
    assert float(layer.width)==old['width']
    assert tuple(float(v) for v in (layer.bounds.origin.x,layer.bounds.origin.y,layer.bounds.size.width,layer.bounds.size.height))==old['bounds']
    assert float(layer.anchors['center.top'].position.x)==old['x']
    for name,position in old['anchors'].items():
        anchor=layer.anchors[name]
        assert anchor is not None and (float(anchor.position.x),float(anchor.position.y))==position
# Refresh every dependent layer before evaluating any verification assertions.
for name in names:
    for layer in font.glyphs[name].layers:
        for component in layer.components:
            component.baseGlyphsHasChanged()
        layer.setNeedUpdateShapes();layer.setNeedsAlignment();layer.doAlignComponents()
for name in names:
    glyph=font.glyphs[name]
    for layer in glyph.layers:
        assert len(layer.components)==2
        base_component,mark_component=list(layer.components)
        b,mark=[c.bounds for c in layer.components]
        reference=base.layers[layer.associatedMasterId]
        anchor=reference.anchors['center.top']
        mark_source=font.glyphs[str(mark_component.componentName)].layers[layer.associatedMasterId]
        mark_anchor=mark_source.anchors['_center']
        expected=lib.transformed_point(base_component,(float(anchor.position.x),float(anchor.position.y)))
        actual=lib.transformed_point(mark_component,(float(mark_anchor.position.x),float(mark_anchor.position.y)))
        assert abs(actual[0]-expected[0])<1.01,(name,layer.name,'anchor x attachment',expected,actual)
        assert abs(actual[1]-expected[1])<1.01,(name,layer.name,'anchor y attachment',expected,actual)
        gap=float(mark.origin.y-b.origin.y-b.size.height)
        assert gap>=49,(name,layer.name,'clearance',gap)
        if name=='identicalWithDotAbove':
            assert abs(gap-50)<1,(layer.name,gap)
        print(name,layer.name,'ink gap',gap,'anchor x',float(anchor.position.x),'ink center offset',mark.origin.x+mark.size.width/2-b.origin.x-b.size.width/2)
print('PASS: raised equivalence.center.top; both dependent glyphs now have at least 50-unit intended ink clearance in all eight masters. Base outlines, widths, anchor x and other anchors unchanged. No save/export.')
