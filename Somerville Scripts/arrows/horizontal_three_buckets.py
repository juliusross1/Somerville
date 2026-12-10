"""Horizontal arrow recipes: normalized ends and three shared length curves.

Run through buildThreeBucketHorizontalArrows in math_glyphs_recipe_lib.
The original end glyphs remain donors for long, dotted and vertical arrows.
No function in this module saves or exports a font.
"""

import collections
import hashlib
import json
import math
import os
import plistlib
import uuid
from fnmatch import fnmatchcase


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "recipes", "horizontal_three_buckets.plist")
CONSTANTS = os.path.join(ROOT, "recipes", "recipe_constants.plist")
MODEL_KEY = "Somerville.horizontalThreeBuckets"
MATH_KEY = "com.nagwa.MATHPlugin.variants"
KNOTS = (0, 100, 130, 150, 200)
# Assembled arrows inherit both axes from their components. Only helpers
# need explicit intermediate layers (confirmed by the native interpolation test).
PARENT_LOCATIONS = ((200, 100),)
SUFFIX = ".horizontal"


def load_config():
    with open(CONFIG, "rb") as stream:
        return plistlib.load(stream)


def constants_for_master(master):
    with open(CONSTANTS, "rb") as stream:
        data = plistlib.load(stream)
    values = dict(data["constants"])
    for group in data["masterGroups"]:
        if fnmatchcase(str(master.name).lower(), group["match"].lower()):
            values.update(group["constants"])
    for key in (str(master.name), str(master.id)):
        values.update(data.get("masterOverrides", {}).get(key, {}))
    return values


def middle_width(bucket, length, values):
    """Explicit smart width, with the same control coordinates in all masters."""
    if length == 0:
        return 0.0
    targets = {100: values["HorizontalArrowLength100"],
               130: values["HorizontalArrowLength130"],
               150: values["HorizontalArrowLength150"],
               200: values["StandardArrowLength"]}
    end_sum = sum(values["ShortHeadsandEnds"] if part == "S"
                  else values["LongHeadsandEnds"] for part in bucket)
    return max(0.0, float(targets[length] - end_sum))


def expected_width(bucket, length, values):
    ends = sum(values["ShortHeadsandEnds"] if part == "S"
               else values["LongHeadsandEnds"] for part in bucket)
    if length in KNOTS:
        return ends + middle_width(bucket, length, values)
    lo, hi = next((a, b) for a, b in zip(KNOTS, KNOTS[1:]) if a < length < b)
    t = (length-lo)/(hi-lo)
    return (1-t)*expected_width(bucket, lo, values) + t*expected_width(bucket, hi, values)


def middle_name(kind, bucket):
    prefix = {"single": "Arrow", "double": "DoubleArrow", "paired": "DoublePairedArrow"}[kind]
    label = {"SS": "ShortShort", "SL": "ShortLong", "LL": "LongLong"}[bucket]
    return prefix + ".mid." + label + SUFFIX


def coordinate(layer, axis_id):
    value = float(layer.coordinateForAxisId_(axis_id))
    return value if abs(value) < 1e15 else None


def identify_layer(layer, master, axes, length, head, master_layer=False):
    layer.setCoordinates_({})
    layer.associatedMasterId = str(master.id)
    layer.layerId = str(master.id) if master_layer else str(uuid.uuid4()).upper()
    if not master_layer:
        for axis in axes:
            value = float(master.axisValueValueForId_(str(axis.id)))
            if str(axis.axisTag) == "ARLN":
                value = length
            elif str(axis.axisTag) == "ARHD":
                value = head
            layer.setCoordinate_forAxisId_(value, str(axis.id))


def point_xy(node):
    p = node.positionPrecise
    if callable(p):
        p = p()
    return float(p.x), float(p.y)


def rect_paths(layer):
    """Only four straight corners; excludes heads, curves and upright bars."""
    result = []
    for path in layer.paths:
        nodes = list(path.nodes)
        if len(nodes) != 4 or not path.closed:
            continue
        points = [point_xy(n) for n in nodes]
        xs, ys = sorted(set(round(x, 5) for x, y in points)), sorted(set(round(y, 5) for x, y in points))
        if len(xs) != 2 or len(ys) != 2 or not 0 < ys[1]-ys[0] <= 120:
            continue
        if set((round(x, 5), round(y, 5)) for x, y in points) != set((a,b) for a in xs for b in ys):
            continue
        result.append((path, xs[0], xs[1], ys[0], ys[1]))
    return result


def path_signature(layer):
    return [(bool(p.closed), tuple(str(n.type) for n in p.nodes)) for p in layer.paths]


def set_anchor(layer, name, x, y):
    from GlyphsApp import GSAnchor
    from AppKit import NSMakePoint
    anchor = layer.anchors[name]
    if anchor is None:
        anchor = GSAnchor(name, NSMakePoint(x, y))
        layer.anchors.append(anchor)
    else:
        anchor.position = NSMakePoint(x, y)


def clear_metric_keys(owner):
    for key in ("leftMetricsKey", "rightMetricsKey", "widthMetricsKey"):
        setattr(owner, key, None)


def install_layers(glyph, layers):
    from Foundation import NSMutableDictionary
    glyph.setLayers_(NSMutableDictionary.dictionaryWithDictionary_(
        {str(layer.layerId): layer for layer in layers}))


def donor_layer(glyph, master, axes, head):
    """Copy an exact ARHD endpoint; do not iterate native coordinate containers."""
    tags = {str(a.axisTag): str(a.id) for a in axes}
    source = glyph.layers[str(master.id)]
    if head == 200:
        for layer in glyph.layers:
            if str(layer.associatedMasterId) != str(master.id):
                continue
            h, l = coordinate(layer, tags["ARHD"]), coordinate(layer, tags["ARLN"])
            if h == 200 and l in (None, 200):
                source = layer
                break
    copied = source.copy()
    copied.setParent_(glyph)
    identify_layer(copied, master, axes, 200, head, master_layer=(head == 100))
    for component in copied.components:
        component.baseGlyphsHasChanged()
    copied.setNeedUpdateShapes()
    return copied


def stem_profile(font, master_id, kind):
    base="_smart.DoubleArrow.mid" if kind=="double" else "_smart.Arrow.mid"
    profile=[(r[3],r[4]) for r in rect_paths(font.glyphs[base].layers[master_id])]
    if kind=="paired":
        profile=[(a+dy,b+dy) for dy in (220,-220) for a,b in profile]
    return sorted(profile)


def snap_stem_rows(layer, profile):
    """Keep reflected odd-thickness stems on the same rows as their middles.

    A reflection about y=265 sends a 253..278 bar to 252..277. Translate
    the entire associated drawing row by one unit, including its head, so
    internal head/stem joins stay intact. Stacked drawings have separate rows.
    """
    from AppKit import NSMakePoint
    rows=sorted(set((r[3],r[4]) for r in rect_paths(layer)))
    shifts=[]
    for a,b in rows:
        target=min(profile,key=lambda p:abs(sum(p)-a-b))
        delta=(sum(target)-a-b)/2
        if abs((b-a)-(target[1]-target[0]))>.01 or abs(delta)>1.1:
            raise RuntimeError("Unexpected stem row or thickness: "+str((rows,profile)))
        shifts.append(((a+b)/2,delta))
    changed=False
    for path in layer.paths:
        points=[point_xy(n) for n in path.nodes]
        center=sum(y for x,y in points)/len(points)
        dy=min(shifts,key=lambda item:abs(item[0]-center))[1]
        if abs(dy)>.001:
            changed=True
            for node in path.nodes:
                x,y=point_xy(node)
                node.setPositionFast_(NSMakePoint(x,y+dy))
    layer.setNeedUpdateShapes()
    return changed


def normalize_end(layer, direction, width, overlap, profile):
    """Preserve the outer drawing/bearing and extend only the free stem face."""
    from AppKit import NSMakePoint
    snap_stem_rows(layer,profile)
    old_width = float(layer.width)
    if direction == "R":
        dx = width-old_width
        for path in layer.paths:
            for node in path.nodes:
                x, y = point_xy(node)
                node.setPositionFast_(NSMakePoint(x+dx, y))
    candidates = rect_paths(layer)
    if not candidates:
        raise RuntimeError("No connecting rectangle in " + str(layer.name))
    by_row = collections.defaultdict(list)
    for item in candidates:
        by_row[(round(item[3], 3), round(item[4], 3))].append(item)
    edges = []
    for row in by_row.values():
        item = max(row, key=lambda r:r[2]) if direction == "L" else min(row, key=lambda r:r[1])
        path, left, right, bottom, top = item
        previous = right if direction == "L" else left
        destination = width+overlap if direction == "L" else -overlap
        if direction == "L" and destination <= left:
            raise RuntimeError("Long/Short end too narrow for its head (left)")
        if direction == "R" and destination >= right:
            raise RuntimeError("Long/Short end too narrow for its head (right)")
        for node in path.nodes:
            x, y = point_xy(node)
            if abs(x-previous) < .001:
                node.setPositionFast_(NSMakePoint(destination, y))
        edges.append((bottom, top, destination))
    # Explicit anchors avoid inherited anchors from differently positioned rows.
    layer.setAnchors_({})
    set_anchor(layer, "#entry", 0, 265)
    set_anchor(layer, "#exit", width, 265)
    clear_metric_keys(layer)
    layer.setWidthFast_(width)
    layer.setNeedUpdateShapes()
    return edges


def protection_fingerprint(font, names):
    """Stored geometry/metadata of donor trees; bounded native field access."""
    rows = []
    for name in sorted(names):
        g = font.glyphs[name]
        if g is None:
            continue
        ls=[]
        for layer in g.layers:
            ls.append((str(layer.layerId), float(layer.width),
                       [[str(c.componentName), tuple(float(v) for v in c.transform)] for c in layer.components],
                       [[point_xy(n) for n in p.nodes] for p in layer.paths]))
        rows.append((name, ls))
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def geometry_font(font, names):
    """A small detached donor font with frozen placement and no anchor traversal.

    Glyphs 4's copyDecomposedLayer otherwise traverses anchors through global
    interpolation proxies repeatedly. Anchors are intentionally rebuilt below;
    this scratch font needs only the stored outlines, transforms and axes.
    """
    from GlyphsApp import GSFont
    scratch=GSFont()
    scratch.setAxes_([a.copy() for a in font.axes])
    scratch.setFontMasters_([m.copy() for m in font.masters])
    for name in sorted(names):
        original=font.glyphs[name]
        if original is None:
            continue
        copied=original.copyWithOptions_(63)
        for layer in copied.layers:
            for component in layer.components:
                component.setAlignment_(-1)
                component.setTraverseAnchors_(False)
        scratch.addGlyph_(copied)
    return scratch


def build(font, glyph=None, glyphs=None, rebuild_helpers=False, overwrite=False,
          report_path=None, verbose=False):
    from GlyphsApp import GSGlyph, GSLayer, GSComponent
    config = load_config()
    inventory = {r["glyph"]: r for r in config["arrows"]}
    names = [glyph] if glyph else list(glyphs or inventory)
    if not names or any(n not in inventory for n in names):
        raise RuntimeError("Unknown three-bucket horizontal arrow")
    if len(names) != len(set(names)):
        raise RuntimeError("Duplicate arrow targets")
    axes, masters = list(font.axes), list(font.masters)
    tags = {str(a.axisTag): str(a.id) for a in axes}
    if not {"ARLN", "ARHD"}.issubset(tags):
        raise RuntimeError("ARLN/ARHD axes are required")
    if len(masters) != 8:
        raise RuntimeError("This recipe expects SomervilleMath's eight masters")
    values = {str(m.id): constants_for_master(m) for m in masters}
    rows = [inventory[n] for n in names]
    ends = {}
    end_kinds = {}
    for row in rows:
        owner = font.glyphs[row["glyph"]]
        if owner is None:
            raise RuntimeError("Missing arrow donor " + row["glyph"])
        if not overwrite:
            raise RuntimeError("Enable Overwrite glyphs")
        for side, cls in (("left", row["leftClass"]), ("right", row["rightClass"])):
            donor = row[side]
            spec = ("L" if side == "left" else "R", cls)
            if donor in ends and ends[donor] != spec:
                raise RuntimeError("Inconsistent end classification: " + donor)
            ends[donor] = spec
            end_kinds[donor] = row["kind"]
            if font.glyphs[donor] is None:
                raise RuntimeError("Missing end " + donor)
        for master in masters:
            if owner.layers[str(master.id)] is None:
                raise RuntimeError("Missing master layer: " + row["glyph"])
    for source in ("_smart.Arrow.mid", "_smart.DoubleArrow.mid"):
        if font.glyphs[source] is None:
            raise RuntimeError("Missing smart middle " + source)
    # Donors and all excluded arrows stay untouched. New ends contain paths,
    # avoiding another level of nested smart components.
    protected = set(ends) | set(config["excluded"])
    pending = list(protected)
    while pending:
        source = font.glyphs[pending.pop()]
        if source is not None:
            for layer in source.layers:
                for component in layer.components:
                    n = str(component.componentName)
                    if n not in protected:
                        protected.add(n); pending.append(n)
    before = protection_fingerprint(font, protected)
    def progress(phase, name="", count=0):
        if report_path:
            with open(report_path+".progress", "w") as stream:
                json.dump({"phase":phase,"glyph":name,"completed":count},stream)
    progress("copy donor geometry")
    donor_font=geometry_font(font, protected)
    prepared_ends = {}
    for donor, (direction, cls) in ends.items():
        progress("normalize donor",donor,len(prepared_ends))
        target = donor+SUFFIX
        if font.glyphs[target] is not None and not rebuild_helpers:
            continue
        layers=[]
        for master in masters:
            v=values[str(master.id)]
            width=float(v["ShortHeadsandEnds"] if cls == "S" else v["LongHeadsandEnds"])
            for head in (100,200):
                scratch_master=donor_font.masters[str(master.id)]
                source=donor_layer(donor_font.glyphs[donor], scratch_master, list(donor_font.axes), head)
                flat=source.copyDecomposedLayer()
                identify_layer(flat, master, axes, 200, head, master_layer=(head == 100))
                normalize_end(flat, direction, width, float(v["HorizontalArrowJoinOverlap"]),
                              stem_profile(font,str(master.id),end_kinds[donor]))
                layers.append(flat)
        signature=path_signature(layers[0])
        if any(path_signature(layer) != signature for layer in layers):
            raise RuntimeError("Incompatible donor outlines: " + donor)
        prepared_ends[target] = layers
    # Complete all preflight and preserve templates before the first mutation.
    templates = {}
    progress("capture arrow templates")
    for row in rows:
        owner=font.glyphs[row["glyph"]]
        for master in masters:
            for _length, head in PARENT_LOCATIONS:
                copied=donor_layer(owner, master, axes, head)
                refs=[str(c.componentName) for c in copied.components]
                if len(refs)<3 or not any(".mid." in n for n in refs):
                    raise RuntimeError("Unexpected arrow structure: " + row["glyph"])
                templates[(row["glyph"],str(master.id),head)] = copied
    report={"glyphs":names, "bucketCounts":dict(collections.Counter(r["bucket"] for r in rows)),
            "normalizedEnds":[], "middleHelpers":[], "checks":[], "failures":[],
            "protectedGlyphs":len(protected), "protectionBefore":before}
    font.disableUpdateInterface()
    try:
        for target, layers in prepared_ends.items():
            owner=font.glyphs[target]
            if owner is None:
                owner=GSGlyph(target); owner.export=font.glyphs[target[:-len(SUFFIX)]].export
                font.addGlyph_(owner)
            clear_metric_keys(owner)
            install_layers(owner,layers)
            owner.userData[MODEL_KEY]="end"
            report["normalizedEnds"].append(target)
        for kind,bucket in sorted(set((r["kind"],r["bucket"]) for r in rows)):
            progress("build middle",kind+bucket)
            name=middle_name(kind,bucket)
            if font.glyphs[name] is not None and not rebuild_helpers:
                continue
            owner=font.glyphs[name]
            if owner is None:
                owner=GSGlyph(name); owner.export=False; font.addGlyph_(owner)
            layers=[]
            for master in masters:
                for length in KNOTS:
                    layer=GSLayer()
                    identify_layer(layer,master,axes,length,100,master_layer=(length==200))
                    width=middle_width(bucket,length,values[str(master.id)])
                    base="_smart.DoubleArrow.mid" if kind=="double" else "_smart.Arrow.mid"
                    axis=next(a for a in font.glyphs[base].axes if str(a.name)=="width")
                    for dy in ((220,-220) if kind=="paired" else (0,)):
                        component=GSComponent(base)
                        component.setAlignment_(-1)
                        component.setPieceValue_forKey_(width,str(axis.id))
                        component.setTransformStructFast_grid_((1,0,0,1,0,dy),(0.,0.,0,0,1,1,0,1))
                        layer.addShape_(component)
                    set_anchor(layer,"#entry",0,265)
                    set_anchor(layer,"#exit",width,265)
                    # Keep inherited mark-specific anchors from the smart shaft.
                    layer.setWidthFast_(width)
                    clear_metric_keys(layer)
                    layers.append(layer)
            clear_metric_keys(owner); install_layers(owner,layers)
            owner.userData[MODEL_KEY]="middle"
            report["middleHelpers"].append(name)
        for index,row in enumerate(rows):
            progress("build arrow",row["glyph"],index)
            owner=font.glyphs[row["glyph"]]
            layers=[]
            for master in masters:
                for _length, head in PARENT_LOCATIONS:
                    template=templates[(row["glyph"],str(master.id),head)]
                    for length in (_length,):
                        layer=template.copy()
                        identify_layer(layer,master,axes,length,head,master_layer=(length==200 and head==100))
                        components=list(layer.components)
                        components[0].setComponentName_(row["left"]+SUFFIX)
                        components[-1].setComponentName_(row["right"]+SUFFIX)
                        middle=next(c for c in components if ".mid." in str(c.componentName))
                        middle.setComponentName_(middle_name(row["kind"],row["bucket"]))
                        middle.setPieceSettings_(None)
                        middle.setTransformStructFast_grid_((1,0,0,1,0,0),(0.,0.,0,0,1,1,0,1))
                        for component in components:
                            component.setAlignment_(1)
                        clear_metric_keys(layer)
                        old=layer.userData[MATH_KEY]
                        if old is not None:
                            data={str(k):v for k,v in old.items()}
                            if "hAssembly" in data:
                                assembly=[]
                                for entry in data["hAssembly"]:
                                    entry=list(entry)
                                    if str(entry[0]) in ends:
                                        entry[0]=str(entry[0])+SUFFIX
                                    assembly.append(entry)
                                data["hAssembly"]=assembly
                            layer.userData[MATH_KEY]=data
                        layers.append(layer)
            clear_metric_keys(owner); install_layers(owner,layers)
            owner.userData[MODEL_KEY]=row["bucket"]
            for layer in owner.layers:
                for component in layer.components:
                    component.baseGlyphsHasChanged()
                layer.setNeedUpdateShapes(); layer.setNeedsAlignment(); layer.doAlignComponents()
            if verbose and index%10==0:
                print("Three buckets:",index+1,"/",len(rows),row["glyph"])
        progress("verify advances and joins")
        report.update(verify(font, names))
        report["protectionAfter"]=protection_fingerprint(font,protected)
        report["protectedUnchanged"]=(report["protectionAfter"]==before)
        if not report["protectedUnchanged"]:
            report["failures"].append({"error":"Protected donor or excluded glyph changed"})
        if report_path:
            with open(report_path,"w") as stream:
                json.dump(report,stream,indent=2)
        if report["failures"]:
            raise RuntimeError("Three-bucket verification failed: "+str(report["failures"][:5]))
        progress("verified",count=len(names))
        print("VERIFIED THREE BUCKETS:",len(names),"arrows;",report["checkedLayers"],
              "layers; maximum advance error",report["maxAdvanceError"],
              "; maximum connector gap",report["maxConnectorGap"],
              "; protected glyphs unchanged",report["protectedUnchanged"])
        return report
    finally:
        font.enableUpdateInterface()


def redundant_parent_location(coords, master_coords, is_master=False):
    """Identify only the generated arrow control locations, never other layers."""
    if is_master or coords.get("ARLN") not in KNOTS or coords.get("ARHD") not in (100,200):
        return False
    if (coords["ARLN"],coords["ARHD"]) in PARENT_LOCATIONS:
        return False
    return all(coords.get(tag)==value for tag,value in master_coords.items()
               if tag not in ("ARLN","ARHD"))


def prune_parent_intermediates(font, names, report_path):
    """Delete redundant assembled-arrow layers only; preserve retained objects."""
    from Foundation import NSPropertyListSerialization, NSPropertyListBinaryFormat_v1_0
    config=load_config(); allowed={r["glyph"] for r in config["arrows"]}
    if set(names)!=allowed or len(names)!=len(allowed):
        raise RuntimeError("Cleanup requires the exact 82-arrow inventory")
    masters={str(m.id):m for m in font.masters}; axes=list(font.axes)
    def digest(layer):
        value,error=layer.propertyListValueFormat_error_(4,None)
        if value is None:raise RuntimeError(str(error))
        data,error=NSPropertyListSerialization.dataWithPropertyList_format_options_error_(
            value,NSPropertyListBinaryFormat_v1_0,0,None)
        if data is None:raise RuntimeError(str(error))
        canonical=plistlib.dumps(plistlib.loads(bytes(data)),fmt=plistlib.FMT_BINARY,sort_keys=True)
        return hashlib.sha256(canonical).hexdigest()
    plan={}; retained={}; removed=[]; preserved=[]
    helpers=set()
    for name in names:
        owner=font.glyphs[name]
        if owner is None:raise RuntimeError("Missing arrow "+name)
        if not all(owner.layers[mid] is not None for mid in masters):
            raise RuntimeError("Missing master in "+name)
        keep=[]
        for layer in owner.layers:
            mid=str(layer.associatedMasterId)
            is_master=str(layer.layerId) in masters
            coords={str(a.axisTag):coordinate(layer,str(a.id)) for a in axes}
            mc={str(a.axisTag):float(masters[mid].axisValueValueForId_(str(a.id))) for a in axes} if mid in masters else {}
            candidate=bool(mc) and redundant_parent_location(coords,mc,is_master)
            if candidate:
                baseline=owner.layers[mid]
                refs=[str(c.componentName) for c in layer.components]
                master_refs=[str(c.componentName) for c in baseline.components]
                candidate=(len(layer.paths)==0 and refs==master_refs
                           and all(c.automaticAlignment for c in layer.components))
            if candidate:
                removed.append({"glyph":name,"layer":str(layer.layerId),"length":coords["ARLN"],"head":coords["ARHD"]})
            else:
                keep.append(layer)
                retained[(name,str(layer.layerId))]=digest(layer)
                if not is_master:preserved.append({"glyph":name,"layer":str(layer.layerId)})
            for c in layer.components:helpers.add(str(c.componentName))
        plan[name]=keep
    pending=list(helpers)
    while pending:
        g=font.glyphs[pending.pop()]
        if g is not None:
            for layer in g.layers:
                for c in layer.components:
                    n=str(c.componentName)
                    if n not in helpers:helpers.add(n);pending.append(n)
    helpers-=allowed
    helper_before={(n,str(l.layerId)):digest(l) for n in helpers if font.glyphs[n] is not None for l in font.glyphs[n].layers}
    font.disableUpdateInterface()
    try:
        for name,layers in plan.items():
            install_layers(font.glyphs[name],layers)
        retained_ok=all(digest(font.glyphs[n].layers[lid])==h for (n,lid),h in retained.items())
        helper_after={(n,str(l.layerId)):digest(l) for n in helpers if font.glyphs[n] is not None for l in font.glyphs[n].layers}
        report={"removedCount":len(removed),"arrows":len(names),
                "remainingCounts":{n:len(font.glyphs[n].layers) for n in names},
                "retainedLayersUnchanged":retained_ok,
                "helperLayersUnchanged":helper_before==helper_after,
                "checkedRetainedLayers":len(retained),"checkedHelperLayers":len(helper_before),
                "preservedOtherLayers":preserved,"removed":removed}
        with open(report_path,"w") as stream:json.dump(report,stream,indent=2)
        if not retained_ok or helper_before!=helper_after:
            raise RuntimeError("Unexpected change to retained or helper layers")
        print("Removed",len(removed),"redundant layers from",len(names),"arrows.")
        print("Retained layers and helpers unchanged:",retained_ok,helper_before==helper_after)
        return report
    finally:
        font.enableUpdateInterface()


def repair_reflected_rows(font, report_path):
    """Repair only the one-unit reflected-row offsets in installed end copies."""
    config=load_config()
    kinds={r[side]+SUFFIX:r["kind"] for r in config["arrows"] for side in ("left","right")}
    prepared={}
    for name,kind in kinds.items():
        owner=font.glyphs[name]
        copies=[]; changed=0
        for layer in owner.layers:
            copied=layer.copy()
            if snap_stem_rows(copied,stem_profile(font,str(layer.associatedMasterId),kind)):
                changed+=1
            copies.append(copied)
        if changed:
            prepared[name]=(copies,changed)
    changed_parents=[]
    font.disableUpdateInterface()
    try:
        for name,(layers,count) in prepared.items():
            install_layers(font.glyphs[name],layers)
        for row in config["arrows"]:
            if not any(row[side]+SUFFIX in prepared for side in ("left","right")):
                continue
            changed_parents.append(row["glyph"])
            for layer in font.glyphs[row["glyph"]].layers:
                for c in layer.components:c.baseGlyphsHasChanged()
                layer.setNeedUpdateShapes();layer.setNeedsAlignment();layer.doAlignComponents()
        result=verify(font)
        result["repairedEnds"]={n:v[1] for n,v in prepared.items()}
        result["refreshedGlyphs"]=changed_parents
        with open(report_path,"w") as stream:json.dump(result,stream,indent=2)
        print("Reflected-row repairs:",result["repairedEnds"])
        print("Verified:",result["checkedLayers"],"layers;",result["checkedJoins"],
              "joins; advance error",result["maxAdvanceError"],"gap",result["maxConnectorGap"])
        if result["failures"]:raise RuntimeError(str(result["failures"][:5]))
        return result
    finally:
        font.enableUpdateInterface()


def verify(font, names=None):
    """Check native advances, alignment, compatibility and actual stem faces."""
    config=load_config(); inventory={r["glyph"]:r for r in config["arrows"]}
    names=list(names or inventory); masters={str(m.id):m for m in font.masters}
    tags={str(a.axisTag):str(a.id) for a in font.axes}
    values={mid:constants_for_master(m) for mid,m in masters.items()}
    result={"checkedLayers":0,"checkedJoins":0,"maxAdvanceError":0.,
            "maxConnectorGap":0.,"failures":[],"samples":[]}
    for name in names:
        owner=font.glyphs[name]; row=inventory[name]
        signatures=set()
        for layer in owner.layers:
            mid=str(layer.associatedMasterId); length=coordinate(layer,tags["ARLN"])
            length=200 if length is None else length
            head=coordinate(layer,tags["ARHD"]); head=100 if head is None else head
            expected=expected_width(row["bucket"],length,values[mid]); actual=float(layer.width)
            err=abs(actual-expected); result["maxAdvanceError"]=max(result["maxAdvanceError"],err)
            components=list(layer.components)
            signatures.add(tuple(str(c.componentName) for c in components))
            if err>.05 or not all(c.automaticAlignment for c in components):
                result["failures"].append({"glyph":name,"layer":str(layer.layerId),"length":length,"head":head,"expected":expected,"actual":actual})
            # The normalized connector faces overlap the smart middle by one
            # unit. Compare each horizontal row, not overall component bounds.
            shaft=next(c for c in components if ".mid." in str(c.componentName))
            left,right=components[0],components[-1]
            lp=left.componentLayer; rp=right.componentLayer
            lp=lp() if callable(lp) else lp
            rp=rp() if callable(rp) else rp
            lt,rt=tuple(float(v) for v in left.transform),tuple(float(v) for v in right.transform)
            st=tuple(float(v) for v in shaft.transform)
            shaft_width=middle_width(row["bucket"],length,values[mid])
            # All end transforms must be translations after normalization.
            if lt[:4]!=(1.,0.,0.,1.) or rt[:4]!=(1.,0.,0.,1.):
                result["failures"].append({"glyph":name,"error":"unexpected end transform"})
            lrows=collections.defaultdict(list); rrows=collections.defaultdict(list)
            for p,x0,x1,y0,y1 in rect_paths(lp):lrows[(round(y0+lt[5],3),round(y1+lt[5],3))].append(x1+lt[4])
            for p,x0,x1,y0,y1 in rect_paths(rp):rrows[(round(y0+rt[5],3),round(y1+rt[5],3))].append(x0+rt[4])
            for key in lrows.keys() & rrows.keys():
                if shaft_width==0:
                    gaps=[min(rrows[key])-max(lrows[key])]
                else:
                    gaps=[st[4]-max(lrows[key]),min(rrows[key])-(st[4]+shaft_width)]
                for gap in gaps:
                    result["checkedJoins"]+=1
                    result["maxConnectorGap"]=max(result["maxConnectorGap"],gap)
                    if gap>.05:
                        result["failures"].append({"glyph":name,"layer":str(layer.layerId),"gap":gap,"row":key})
            if not (lrows.keys() & rrows.keys()):
                result["failures"].append({"glyph":name,"error":"No matching stem rows"})
            result["checkedLayers"]+=1
            if name=="rightArrow" and head==100:
                result["samples"].append({"master":str(masters[mid].name),"length":length,"width":actual})
        if len(signatures)!=1:
            result["failures"].append({"glyph":name,"error":"incompatible component sequence"})
    return result
