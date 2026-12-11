"""One-off: halve the straight horizontal stems of the four corner arrows."""
import json


def run(font):
    from AppKit import NSMakePoint
    names=('upArrowWithTipRight','upArrowWithTipLeft','downArrowWithTipLeft','downArrowWithTipRight')
    plan=[]
    for name in names:
        for layer in font.glyphs[name].layers:
            assert len(layer.paths)==1 and len(layer.paths[0].nodes)==6 and len(layer.components)==1,name
            nodes=list(layer.paths[0].nodes)
            points=[(float(n.positionPrecise().x),float(n.positionPrecise().y)) for n in nodes]
            c=layer.components[0];t=tuple(float(v) for v in c.transform)
            sx=1 if t[0]>0 else -1
            xs=sorted(set(round(sx*x,6) for x,y in points))
            assert len(xs)==3,(name,xs)
            center=(xs[0]+xs[1])/2
            neck=c.componentLayer.paths[0].bounds
            neck_x=float(neck.origin.x+neck.size.width)+sx*t[4]
            stem=neck_x-center
            assert stem>0,(name,stem)
            delta=stem/2
            shift=-delta if sx<0 else 0
            revised=[(x+(-sx*delta if abs(sx*x-xs[-1])<0.001 else 0)+shift,y) for x,y in points]
            transform=(t[0],t[1],t[2],t[3],t[4]-sx*delta+shift,t[5])
            assert float(layer.width)>delta
            plan.append((name,layer,nodes,points,revised,c,transform,float(layer.width),delta,stem,sx))
    font.disableUpdateInterface()
    try:
        for name,l,nodes,old,new,c,t,width,delta,stem,sx in plan:
            for node,(x,y) in zip(nodes,new):node.setPositionFast_(NSMakePoint(x,y))
            c.setTransformStructFast_grid_(t,(0.,0.,0,0,1,1,0,1))
            l.setWidthFast_(width-delta);l.setNeedUpdateShapes()
        for name,l,nodes,old,new,c,t,width,delta,stem,sx in plan:
            vals=[float(n.positionPrecise().x)*sx for n in nodes]
            xs=sorted(set(round(x,6) for x in vals))
            neck=c.componentLayer.paths[0].bounds
            actual=float(neck.origin.x+neck.size.width)+sx*float(c.transform[4])-(xs[0]+xs[1])/2
            assert abs(actual-stem/2)<0.01,(name,actual,stem/2)
            assert all(abs(float(n.positionPrecise().y)-p[1])<0.001 for n,p in zip(nodes,old))
    finally:font.enableUpdateInterface()
    print(json.dumps(dict(glyphs=list(names),layersVerified=len(plan),horizontalStemFactor=0.5,verticalGeometryPreserved=True,headSizePreserved=True)))
