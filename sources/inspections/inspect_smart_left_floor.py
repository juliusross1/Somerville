# MenuTitle: Inspect left floor against left bracket
"""Read-only Glyphs inspection. Run in the Macro Panel with Somerville open.

Compare each floor with the bracket at the same master and smart height.
Measure the bottom arm from the outside of the stem to the tip. Measure its
thickness vertically at the tip and the stem junction, allowing half a unit
of grid rounding at the junction of a sloped edge.
"""
from collections import defaultdict

from GlyphsApp import Glyphs, LINE


def measurements(layer, bracket):
    if len(layer.shapes) != 1 or len(layer.paths) != 1 or not layer.paths[0].closed:
        raise ValueError("expected one closed outline")
    columns = defaultdict(list)
    for node in layer.paths[0].nodes:
        if node.type != LINE:
            raise ValueError("expected straight edges")
        columns[node.position.x].append(node.position.y)
    xs = sorted(columns)
    if [len(columns[x]) for x in xs] != [2, 2, 4 if bracket else 2]:
        raise ValueError("expected an outer stem edge, inner stem edge and vertical tip")
    left, inner, tip = xs
    outer_bottom = min(columns[left])
    tip_bottom, tip_top = sorted(columns[tip])[:2]
    stem = inner - left
    width = tip - left
    baseline_at_inner = outer_bottom + (tip_bottom - outer_bottom) * stem / width
    return (stem, width, tip_top - tip_bottom, min(columns[inner]) - baseline_at_inner)


def layer_map(glyph):
    result = defaultdict(list)
    for layer in glyph.layers:
        pole = "master" if layer.layerId == layer.associatedMasterId else layer.name
        result[layer.associatedMasterId, pole].append(layer)
    return result


def inspect(font):
    floor = layer_map(font.glyphs["_smart.leftFloor"])
    bracket = layer_map(font.glyphs["_smart.bracketleft"])
    masters = {master.id: master.name for master in font.masters}
    keys = set(floor) | set(bracket)
    for mid in masters:
        keys.add((mid, "master"))
        if not any(key[0] == mid and "high" in key[1].lower() for key in keys):
            keys.add((mid, "High"))
    passed = 0
    fields = ("stem", "arm width", "arm thickness at tip", "arm thickness at stem")
    for key in sorted(keys):
        mid, pole = key
        label = f"{masters.get(mid, mid)} / {pole}"
        if len(floor[key]) != 1 or len(bracket[key]) != 1:
            print(f"UNCHECKED {label}: {len(floor[key])} floor, {len(bracket[key])} bracket layers")
            continue
        try:
            measured = measurements(floor[key][0], False)
            reference = measurements(bracket[key][0], True)
        except ValueError as error:
            print(f"UNCHECKED {label}: {error}")
            continue
        differences = []
        for field, actual, expected, tolerance in zip(fields, measured, reference, (0, 0, 0, 0.5)):
            if abs(actual - expected) > tolerance + 1e-6:
                differences.append(f"{field}: floor {actual:g}, bracket {expected:g}")
        if differences:
            print(f"MISMATCH {label}: " + "; ".join(differences))
        else:
            passed += 1
            print(f"OK {label}: " + ", ".join(f"{k} {v:g}" for k, v in zip(fields, measured)))
    print(f"{passed}/{len(keys)} layer pairs match.")
    return passed == len(keys)


if __name__ == "__main__":
    inspect(Glyphs.font)
