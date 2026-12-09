import uuid,json
head=font.glyphs['ArrowHead']
smart=font.glyphs['_smart.ArrowHead']
reference=font.glyphs['rightArrow.rgt']
assert head and smart and reference
master_id='58AEE805-6805-4A0B-A273-5ABBCB55D365'
axes={str(a.axisTag):str(a.id) for a in font.axes}
def coords(layer):
    return {axis_id: float(layer.coordinateForAxisId_(axis_id))
            for axis_id in axes.values()}
def is_corner(layer,mid):
    c=coords(layer)
    return str(layer.associatedMasterId)==mid and float(c.get(axes['ARLN'],-1))==0 and float(c.get(axes['ARHD'],-1))==100
pending=[]
for master in font.masters:
    mid=str(master.id)
    if any(is_corner(l,mid) for l in head.layers):
        continue
    templates=[l for l in reference.layers if is_corner(l,mid)]
    assert len(templates)==1,(master.name,len(templates))
    pending.append((master,templates[0]))
layer=smart.layers[master_id]
lower=[c for c in layer.components if str(c.componentName)=='_smart.ArrowHead.top' and float(c.transform[3])<0]
assert len(lower)==1
component=lower[0]
override_names={'Width','Weight','Optical size'}
override_ids={str(a.id) for a in font.axes if str(a.name) in override_names}
old={}
for key in sorted(override_names|override_ids):
    explicit_value=float(component.pieceValueForKey_(key))
    if abs(explicit_value)<1000000:
        old[key]=explicit_value
drop=list(old.keys())
font.disableUpdateInterface()
try:
    for key in drop:
        component.removePieceValueForKey_(key)
    layer.setNeedUpdateShapes()
    added=[]
    for master,template in pending:
        copied=head.layers[str(master.id)].copy()
        copied.setLayerId_(str(uuid.uuid4()).upper())
        copied.setAssociatedMasterId_(str(master.id))
        head.layers.append(copied)
        for axis_id, coordinate in coords(template).items():
            assert abs(coordinate) < 1000000, (master.name,axis_id,coordinate)
            copied.setCoordinate_forAxisId_(coordinate,axis_id)
        copied.setName_(str(master.name)+' ARLN=0 ARHD=100')
        added.append(str(master.name))
    assert all(any(is_corner(l,str(m.id)) for l in head.layers) for m in font.masters)
    assert all(abs(float(component.pieceValueForKey_(key)))>=1000000
               for key in sorted(override_names|override_ids))
    for master,template in pending:
        new=next(l for l in head.layers if is_corner(l,str(master.id)))
        assert [str(c.componentName) for c in new.components]==[str(c.componentName) for c in head.layers[str(master.id)].components]
    report={'removedOverrides':{str(k):old[k] for k in drop},'addedLayers':added,'ArrowHeadLayerCount':len(head.layers)}
    json.dump(report,open('/private/tmp/ArrowHead-repair-report.json','w'),indent=2)
    print('VERIFIED:',report)
finally:
    font.enableUpdateInterface()

