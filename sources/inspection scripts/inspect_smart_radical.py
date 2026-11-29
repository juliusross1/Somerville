# MenuTitle: Inspect smart radical bars
"""Read-only. Run in Glyphs 4's Macro Panel or Scripts menu with Somerville open.

Check every stored _smart.radical layer, including intermediate and High layers,
and the resolved radical.s01 through radical.s20 outlines at each master
against its associated master's minus Thickness. The measured section is the
right-hand terminal of the radical roof, where a typeset rule joins the glyph.
Find the right-hand cap between two inward-running line segments; never
infer thickness from the whole glyph's bounds or from a fixed node index.
Report skew and sloping edges separately from terminal thickness. Coordinates
must agree within 0.000001 units (floating-point noise only). Also check the
master's RadicalRuleThickness and that each master has a master layer and a named High layer.
For the compiled Somerville variable font, run with sources/venv/bin/python
and pass the exported TTF path as the sole argument. This checks the eight
Somerville source-master corners in normalized design coordinates.
"""
from pathlib import Path

try:
    from GlyphsApp import Glyphs, LINE, OFFCURVE
except ImportError:
    Glyphs = None

EPS = 1e-6


def terminal(layer):
    if layer.components:
        raise ValueError("contains components; expected resolved paths")
    candidates = []
    for path in layer.paths:
        if not path.closed:
            raise ValueError("open contour")
        nodes = list(path.nodes)
        for i, a in enumerate(nodes):
            prev, b, nxt = (nodes[(i+j) % len(nodes)] for j in (-1, 1, 2))
            if a.type != LINE or b.type != LINE or nxt.type != LINE or prev.type == OFFCURVE:
                continue
            p, q, r, s = (n.position for n in (prev, a, b, nxt))
            if abs(q.y-r.y) > EPS and p.x < q.x and s.x < r.x:
                candidates.append((max(q.x,r.x), abs(q.y-r.y),
                                   (q.x-r.x, q.y-p.y, s.y-r.y),
                                   (q.x,q.y,r.x,r.y)))
    if not candidates:
        raise ValueError("no outward-facing cap between inward-running lines")
    right = max(item[0] for item in candidates)
    ends = [item[1:] for item in candidates if abs(item[0]-right) <= EPS]
    if len(ends) != 1:
        raise ValueError(f"expected one square-ended horizontal bar at x={right:g}; found {len(ends)}")
    return (*ends[0], right)


def inspect(font):
    glyph = font.glyphs["_smart.radical"]
    minus = font.glyphs["minus"]
    axis = next(a.id for a in font.glyphs["_smart.minus"].axes if a.name == "Thickness")
    masters = {m.id: m for m in font.masters}
    poles = {mid: set() for mid in masters}
    expected = {}
    for mid, master in masters.items():
        bars = minus.layers[mid].components
        if len(bars) != 1 or bars[0].componentName != "_smart.minus":
            print(f"REFERENCE {master.name}: expected one _smart.minus")
            continue
        thickness = bars[0].smartComponentValues[axis]
        if thickness is None:
            print(f"REFERENCE {master.name}: missing minus Thickness")
            continue
        expected[mid] = thickness
        rules = master.userData["com.nagwa.MATHPlugin.constants"] or {}
        if rules.get("RadicalRuleThickness") != thickness:
            print(f"RULE {master.name}: RadicalRuleThickness {rules.get('RadicalRuleThickness')}, minus {thickness:g}")
    matches = 0
    for layer in glyph.layers:
        mid = layer.associatedMasterId
        master = masters.get(mid)
        label = layer.name if not layer.isMasterLayer else "regular height"
        owner = master.name if master else str(mid)
        if mid not in expected:
            print(f"UNCHECKED {owner} / {label}: no minus reference")
            continue
        if layer.isMasterLayer:
            poles[mid].add("master")
        elif layer.name.partition("{")[0].strip().lower().endswith("high"):
            poles[mid].add("high")
        try:
            height, offsets, cap, right = terminal(layer)
            bbox_right = layer.bounds.origin.x + layer.bounds.size.width
            if abs(bbox_right-right) > EPS:
                print(f"BOUNDS {owner} / {label}: cap x={right:g}, layer right bound={bbox_right:g}, paths={len(layer.paths)}")
            if max(map(abs, offsets)) > EPS:
                print(f"GEOMETRY {owner} / {label}: cap coordinates {cap}, cap dx and adjacent edge rises {offsets}")
        except ValueError as error:
            print(f"GEOMETRY {owner} / {label}: {error}")
            continue
        delta = height - expected[mid]
        status = "OK" if abs(delta) <= EPS else "MISMATCH"
        matches += status == "OK"
        print(f"{status} {owner} / {label}: bar {height:g}, minus {expected[mid]:g}, delta {delta:+g}")
    for mid, found in poles.items():
        if not {"master", "high"}.issubset(found):
            print(f"POLES {masters[mid].name}: missing master or named High layer")
    print(f"{matches}/{len(glyph.layers)} stored layers have a measured terminal matching minus.")


    passed = 0
    for mid, master in masters.items():
        for i in range(1, 21):
            name = f"radical.s{i:02d}"
            variant = font.glyphs[name]
            try:
                if mid not in expected or variant is None or variant.layers[mid] is None:
                    raise ValueError("missing variant layer or minus reference")
                height, offsets, _, _ = terminal(variant.layers[mid].copyDecomposedLayer())
                if abs(height - expected[mid]) > EPS or max(map(abs, offsets)) > EPS:
                    raise ValueError(f"bar {height:g}, minus {expected[mid]:g}, edge offsets {offsets}")
                passed += 1
            except ValueError as error:
                print(f"VARIANT {master.name} / {name}: {error}")
    print(f"{passed}/{20 * len(masters)} source variant bars match minus.")


def inspect_export(path):
    from itertools import product
    from fontTools.ttLib import TTFont
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.pens.recordingPen import DecomposingRecordingPen

    passed = 0
    with TTFont(path) as exported:
        minus = exported.getBestCmap()[0x2212]
        for width, weight, optical in product((0, 1), repeat=3):
            location = dict(wdth=width, wght=weight, opsz=optical)
            glyphs = exported.getGlyphSet(location=location, normalized=True)
            bounds = BoundsPen(glyphs)
            glyphs[minus].draw(bounds)
            thickness = bounds.bounds[3] - bounds.bounds[1]
            for i in range(1, 21):
                name = f"radical.s{i:02d}"
                if name not in glyphs:
                    print(f"MISSING {name} at {location}")
                    continue
                pen = DecomposingRecordingPen(glyphs)
                glyphs[name].draw(pen)
                ends = []
                for prev, a, b, nxt in zip(pen.value, pen.value[1:], pen.value[2:], pen.value[3:]):
                    if not prev[1] or any(op != "lineTo" for op, _ in (a, b, nxt)):
                        continue
                    p, q, r, s = (cmd[1][-1] for cmd in (prev, a, b, nxt))
                    if p and p[0] < q[0] and r[0] > s[0] and abs(q[1]-r[1]) > EPS:
                        ends.append((max(q[0],r[0]), abs(q[1]-r[1]),
                                     max(abs(q[0]-r[0]),abs(p[1]-q[1]),abs(s[1]-r[1]))))
                right = max((e[0] for e in ends), default=None)
                caps = [e for e in ends if abs(e[0]-right) <= EPS]
                if len(caps)==1 and abs(caps[0][1]-thickness)<=EPS and caps[0][2]<=EPS:
                    passed += 1
                else:
                    print(f"VARIANT {location} / {name}: cap measurements {caps}, minus {thickness:g}")
    print(f"{passed}/160 exported variant bars match minus.")
    return passed == 160


if Glyphs is not None:
    inspect(font if "font" in globals() else Glyphs.font)
elif __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Check the compiled Somerville radical variants.")
    parser.add_argument("font", type=Path)
    raise SystemExit(0 if inspect_export(parser.parse_args().font) else 1)
