"""Internal Glyphs interpolation experiment; never edits or exports the source.

Builds small detached fonts from the live component closure. Compares the
current parent layers against parents with only ARHD intermediates and against
master-only parents. Requires the font binding and params supplied by MCP.
"""
import importlib.util
import json
import os
import time


def run_test(source_font, repository, report_path, pilot_only=False):
    from GlyphsApp import GSFont, GSInstance
    path=os.path.join(repository,"Somerville Scripts","arrows","horizontal_three_buckets.py")
    spec=importlib.util.spec_from_file_location("arrow_intermediate_test_model",path)
    model=importlib.util.module_from_spec(spec);spec.loader.exec_module(model)
    config=model.load_config(); inventory={r["glyph"]:r for r in config["arrows"]}
    pilot="leftBarbUpHarpoon"
    representative=[pilot,"rightBarbdownHarpoon","rightDoubleArrowTail",
                    "rightTwoHeadedArrowWithTailWithDoubleVerticalStroke",
                    "rightDoubleStrokeArrow","leftToBarOverRightToBarArrow",
                    "leftHarpoonWithBarbUpAboveLongDash",
                    "rightHarpoonWithBarbDownAboveLeftHarpoonWithBarbDown"]
    names=[pilot] if pilot_only else list(inventory)
    for n in names:
        if source_font.glyphs[n] is None:raise RuntimeError("Missing source "+n)
    source_axes=list(source_font.axes);masters=list(source_font.masters)
    tags={str(a.axisTag):str(a.id) for a in source_axes}
    closure=set(names);pending=list(names)
    while pending:
        g=source_font.glyphs[pending.pop()]
        if g is None:raise RuntimeError("Missing dependency")
        for layer in g.layers:
            for c in layer.components:
                n=str(c.componentName)
                if n not in closure:closure.add(n);pending.append(n)
    before=model.protection_fingerprint(source_font,closure)
    report={"sourceUnchanged":None,"sourceGlyphs":len(closure),"samples":[],
            "failures":[],"counts":{},"pilotOnly":pilot_only}
    def progress(phase,**extra):
        with open(report_path+".progress","w") as f:json.dump(dict(phase=phase,**extra),f)
    fonts={}
    for mode in ("reference","head_only","masters_only"):
        progress("copy small font",mode=mode)
        f=GSFont(); f.setAxes_([a.copy() for a in source_axes])
        f.setFontMasters_([m.copy() for m in masters])
        f.familyName="Arrow interpolation experiment "+mode
        for name in sorted(closure):
            g=source_font.glyphs[name].copyWithOptions_(63)
            if name in names and mode!="reference":
                keep=[]
                for layer in g.layers:
                    is_master=str(layer.layerId) in {str(m.id) for m in masters}
                    length=model.coordinate(layer,tags["ARLN"])
                    head=model.coordinate(layer,tags["ARHD"])
                    if is_master or (mode=="head_only" and length==200 and head==200):
                        keep.append(layer)
                model.install_layers(g,keep)
            f.addGlyph_(g)
        fonts[mode]=f
        report["counts"][mode]={n:len(f.glyphs[n].layers) for n in names}
    def proxy(f, master, length, head):
        instance=GSInstance(); instance.setFont_(f)
        for axis in source_axes:
            aid=str(axis.id); value=float(master.axisValueValueForId_(aid))
            if str(axis.axisTag)=="ARLN":value=length
            elif str(axis.axisTag)=="ARHD":value=head
            instance.setAxisInternalValueValue_forId_(value,aid)
        return instance,instance.interpolatedFontProxy
    def measure(p,name):
        g=p.glyphForName_(name)
        if g is None:raise RuntimeError("Interpolation returned no glyph: "+name)
        layer=g.layers[0]
        initial=float(layer.width)
        layer.setNeedsAlignment();layer.doAlignComponents()
        aligned=float(layer.width)
        flat=layer.copyDecomposedLayer()
        geometry=[[(str(n.type),*model.point_xy(n)) for n in path.nodes] for path in flat.paths]
        return dict(rawWidth=initial,width=aligned,geometry=geometry)
    def compare(ref,cand):
        if len(ref["geometry"])!=len(cand["geometry"]):return None
        error=0.
        for a,b in zip(ref["geometry"],cand["geometry"]):
            if len(a)!=len(b):return None
            for u,v in zip(a,b):
                if u[0]!=v[0]:return None
                error=max(error,abs(u[1]-v[1]),abs(u[2]-v[2]))
        return error
    cases=[]
    # Dense length samples and both head endpoints in every master for the
    # requested pilot. Representative constructions use both style extremes.
    lengths=(0,50,100,115,130,140,150,175,200)
    for master in masters:
        for length in lengths:
            for head in (100,200):
                selected=[pilot]
                if not pilot_only and str(master.id) in (str(masters[0].id),str(masters[-1].id)):
                    selected=representative
                cases.append((master,length,head,selected))
    if not pilot_only:
        # Every arrow, including marked, stacked and double-tail variants.
        for master in (masters[0],masters[-1]):
            for length in (0,100,130,150,200):
                for head in (100,200):cases.append((master,length,head,names))
        for master in (masters[0],masters[-1]):
            for length in (100,115,140,175):cases.append((master,length,150,representative))
    start=time.monotonic()
    for index,(master,length,head,selected) in enumerate(cases):
        progress("interpolate",case=index,total=len(cases),master=str(master.name),length=length,head=head)
        proxies={mode:proxy(f,master,length,head) for mode,f in fonts.items()}
        for name in selected:
            ref=measure(proxies["reference"][1],name)
            expected=model.expected_width(inventory[name]["bucket"],length,model.constants_for_master(master))
            for mode in ("head_only","masters_only"):
                cand=measure(proxies[mode][1],name);delta=compare(ref,cand)
                row=dict(glyph=name,master=str(master.name),length=length,head=head,mode=mode,
                         expected=expected,referenceWidth=ref["width"],width=cand["width"],
                         rawReferenceWidth=ref["rawWidth"],rawWidth=cand["rawWidth"],nodeError=delta)
                report["samples"].append(row)
                if delta is None or delta>.05 or abs(cand["width"]-ref["width"])>.05 or abs(ref["width"]-expected)>.05:
                    report["failures"].append(row)
        # Persist enough evidence to diagnose a slow native interpolation.
        if index%10==0:
            with open(report_path,"w") as f:json.dump(report,f)
    report["sourceUnchanged"]=(before==model.protection_fingerprint(source_font,closure))
    report["seconds"]=time.monotonic()-start
    report["summary"]={}
    for mode in ("head_only","masters_only"):
        rows=[r for r in report["samples"] if r["mode"]==mode]
        report["summary"][mode]={"comparisons":len(rows),
            "failures":sum(r["mode"]==mode for r in report["failures"]),
            "maxNodeError":max((r["nodeError"] or 0) for r in rows),
            "maxAdvanceError":max(abs(r["width"]-r["referenceWidth"]) for r in rows),
            "maxRawAdvanceError":max(abs(r["rawWidth"]-r["rawReferenceWidth"]) for r in rows)}
    with open(report_path,"w") as f:json.dump(report,f,indent=2)
    progress("complete",comparisons=len(report["samples"]))
    print(json.dumps(dict(summary=report["summary"],sourceUnchanged=report["sourceUnchanged"],seconds=report["seconds"]),indent=2))
    return report


if __name__=="__main__":
    run_test(font,params["repository"],params["report"],params.get("pilotOnly",False))
