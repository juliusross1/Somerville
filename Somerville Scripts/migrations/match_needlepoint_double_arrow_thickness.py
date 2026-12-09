"""Match only Needlepoint double-arrow bar thicknesses to the single shaft."""
import json
from AppKit import NSMakePoint
target=font.glyphs['_smart.DoubleArrow.mid']
reference=font.glyphs['_smart.Arrow.mid']
needlepoint={str(m.id) for m in font.masters if str(m.name).startswith('Needlepoint')}
assert len(needlepoint)==4
def signature(layer,glyph):
    result=[]
    for axis in font.axes:
        value=float(layer.coordinateForAxisId_(str(axis.id)))
        if abs(value)<1000000:
            result.append(('font',str(axis.axisTag),value))
    for axis in glyph.axes:
        value=float(layer.coordinateForAxisId_(str(axis.id)))
        if abs(value)<1000000:
            result.append(('local',str(axis.name),value))
    return tuple(sorted(result))
def state(layer):
    return (float(layer.width),[
        (bool(p.closed),[(float(n.position.x),float(n.position.y),str(n.type)) for n in p.nodes])
        for p in layer.paths])
protected={str(l.layerId):state(l) for l in target.layers if str(l.associatedMasterId) not in needlepoint}
source_state={str(l.layerId):state(l) for l in reference.layers}
plan=[]
for layer in target.layers:
    mid=str(layer.associatedMasterId)
    if mid not in needlepoint:
        continue
    matches=[l for l in reference.layers if str(l.associatedMasterId)==mid and signature(l,reference)==signature(layer,target)]
    assert len(matches)==1,(layer.name,len(matches))
    thickness=float(matches[0].bounds.size.height)
    assert thickness>0
    assert len(layer.paths)==2 and not layer.components,layer.name
    bars=[]
    for path in layer.paths:
        ys=[float(n.position.y) for n in path.nodes]
        low,high=min(ys),max(ys)
        assert len(path.nodes)==4 and high>low
        assert all(abs(y-low)<.001 or abs(y-high)<.001 for y in ys)
        bars.append((path,low,high,[(float(n.position.x),float(n.position.y)) for n in path.nodes]))
    plan.append((layer,thickness,bars))
assert len(plan)==8,len(plan)
report=[]
font.disableUpdateInterface()
try:
    for layer,thickness,bars in plan:
        layer.stopUpdates()
        try:
            for path,low,high,positions in bars:
                center=(low+high)/2
                for node,(x,y) in zip(path.nodes,positions):
                    new_y=center-thickness/2 if abs(y-low)<.001 else center+thickness/2
                    node.setPositionFast_(NSMakePoint(x,new_y))
            layer.setNeedUpdateShapes()
        finally:
            layer.enableFutureUpdates()
        for path,low,high,positions in bars:
            ys=[float(n.position.y) for n in path.nodes]
            assert abs(max(ys)-min(ys)-thickness)<.001
            assert abs((max(ys)+min(ys))/2-(low+high)/2)<.001
            assert [float(n.position.x) for n in path.nodes]==[x for x,y in positions]
        report.append({'layer':str(layer.name),'referenceThickness':thickness,'oldThicknesses':[hi-lo for p,lo,hi,pos in bars]})
    assert protected=={str(l.layerId):state(l) for l in target.layers if str(l.associatedMasterId) not in needlepoint}
    assert source_state=={str(l.layerId):state(l) for l in reference.layers}
    json.dump(report,open('/private/tmp/Needlepoint-double-shaft-thickness-result.json','w'),indent=2)
    print('VERIFIED:',len(report),'Needlepoint layers updated; bar centers and x coordinates preserved; every Agate layer and the reference glyph unchanged.',report)
finally:
    font.enableUpdateInterface()

