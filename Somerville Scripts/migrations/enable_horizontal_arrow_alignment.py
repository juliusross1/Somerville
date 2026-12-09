"""Enable disabled component alignment in the explicit horizontal arrow inventory."""
import json
names = params['glyphs']
assert len(names) == 94 and 'rightArrow' in names
for name in names:
    assert font.glyphs[name] is not None, name
reference = [[int(c.alignment) for c in l.components] for l in font.glyphs['rightArrow'].layers]
changed=[]
font.disableUpdateInterface()
try:
    for name in names:
        if name == 'rightArrow':
            continue
        for layer in font.glyphs[name].layers:
            disabled = [c for c in layer.components if not c.automaticAlignment]
            if not disabled:
                continue
            width = float(layer.width)
            for component in disabled:
                component.automaticAlignment = True
            layer.doAlignComponents()
            assert all(c.automaticAlignment for c in layer.components), (name,layer.name)
            changed.append({'glyph':name,'layer':str(layer.name),'layerId':str(layer.layerId),
                            'componentsEnabled':len(disabled),'oldWidth':width,'newWidth':float(layer.width)})
    for name in names:
        if name != 'rightArrow':
            assert all(c.automaticAlignment for l in font.glyphs[name].layers for c in l.components),name
    assert reference == [[int(c.alignment) for c in l.components] for l in font.glyphs['rightArrow'].layers]
    report={'changedGlyphs':len(set(r['glyph'] for r in changed)), 'changedLayers':len(changed),
            'componentsEnabled':sum(r['componentsEnabled'] for r in changed),
            'widthChanges':sum(abs(r['newWidth']-r['oldWidth'])>.01 for r in changed),
            'rightArrowReference':reference,'layers':changed}
    with open('/private/tmp/horizontal-arrow-alignment-result.json','w') as stream:
        json.dump(report,stream,indent=2)
    print('VERIFIED:',report['changedGlyphs'],'glyphs,',report['changedLayers'],'layers,',report['componentsEnabled'],'components enabled;',report['widthChanges'],'layer advances changed by native alignment. rightArrow unchanged.')
finally:
    font.enableUpdateInterface()
