# MenuTitle: Inspect equal, plus and minus
"""Read-only audit of the current SomervilleMath document, including unsaved edits.

Run in Glyphs 4's Macro Panel or install in its Scripts folder. Results appear
in the Macro Panel (or script job output when run through Glyphs MCP).
The minus sign is U+2212, glyph name 'minus', rather than the ASCII hyphen.

For each master, compare advance widths, actual horizontal ink spans and
centers, and the width and horizontal thickness smart-axis values. Check the
alignment and separation of the two equal bars and its six bounding-box
anchors. Compare plus height and all bar width settings across each matching
Agate/Needlepoint pair. Plus vertical thickness is independently designed.
Geometric comparisons allow one font unit for grid rounding. Axis values and
advances are compared exactly. Differences are review items, not corrections.
"""
from GlyphsApp import Glyphs


def inspect(font):
    names = ("equal", "plus", "minus")
    paired = {}
    issues = []

    for master in font.masters:
        label = master.name

        def report(message):
            issues.append(f"{label}: {message}")

        axes = {}
        boxes = {}
        advances = {}
        for name in names:
            glyph = font.glyphs[name]
            layer = glyph.layers[master.id] if glyph else None
            if layer is None:
                report(f"missing {name} master layer")
                continue
            advances[name] = layer.width
            bounds = layer.bounds
            boxes[name] = (bounds.origin.x, bounds.origin.y,
                           bounds.size.width, bounds.size.height)
            expected = "_smart.plus" if name == "plus" else "_smart.minus"
            bars = list(layer.components)
            count = 2 if name == "equal" else 1
            if len(layer.shapes) != count or any(c.componentName != expected for c in bars) or len(bars) != count:
                report(f"{name}: expected {count} {expected} component(s)")
                continue
            for index, component in enumerate(bars, 1):
                key = f"equal bar {index}" if name == "equal" else name
                values = component.smartComponentValues
                settings = {a.name.lower(): values[a.id] for a in font.glyphs[expected].axes}
                fields = ("width", "hthickness", "height") if name == "plus" else ("width", "thickness")
                for field in fields:
                    value = settings.get(field)
                    if value is None:
                        report(f"{key}: missing explicit {field} setting")
                    else:
                        axes[key,field] = value
            if name == "equal":
                upper, lower = sorted((c.bounds for c in bars), key=lambda b: -b.origin.y)
                if upper.origin.y <= lower.origin.y + lower.size.height:
                    report("equal bars touch or overlap")
                for edge in (0, 1):
                    delta = upper.origin.x + edge*upper.size.width - lower.origin.x - edge*lower.size.width
                    if abs(delta) > 1:
                        report(f"equal bar {'right' if edge else 'left'} edges differ by {delta:g}")
                x,y,w,h = boxes[name]
                for row, ay in (("top", y+h), ("bottom", y)):
                    for suffix, ax in (("left", x), ("", x+w/2), ("right", x+w)):
                        anchor = layer.anchors[row+suffix]
                        if anchor is None:
                            report(f"equal missing {row+suffix} anchor")
                        elif max(abs(anchor.position.x-ax), abs(anchor.position.y-ay)) > 1:
                            report(f"equal {row+suffix} at ({anchor.position.x:g}, {anchor.position.y:g}); "
                                   f"bbox target ({ax:.2f}, {ay:.2f})")
        if len(set(advances.values())) > 1:
            report("advance widths " + ", ".join(f"{n} {v:g}" for n,v in advances.items()))
        for key in ("equal bar 1", "equal bar 2", "plus"):
            for field in ("width", "thickness"):
                value = axes.get((key, "hthickness" if key == "plus" and field == "thickness" else field))
                ref = axes.get(("minus",field))
                if value is not None and ref is not None and value != ref:
                    report(f"{key} horizontal {field} {value:g}, minus {ref:g}")
        if "minus" in boxes:
            mx,my,mw,mh = boxes["minus"]
            for name in ("equal","plus"):
                if name not in boxes:
                    continue
                x,y,w,h = boxes[name]
                # Centers relative to the advance distinguish asymmetric spacing
                # from an intentional change in the amount of space on both sides.
                for what,delta in (("ink width", w-mw),
                                   ("horizontal centering", x+w/2-advances[name]/2-(mx+mw/2-advances["minus"]/2)),
                                   ("vertical center", y+h/2-(my+mh/2))):
                    if abs(delta)>1:
                        report(f"{name} {what} differs from minus by {delta:+.2f}")
        paired[label] = {k:v for k,v in axes.items() if k[1] in ("width","height")}

    for label, target in paired.items():
        if label.startswith("Needlepoint "):
            source = "Agate " + label[len("Needlepoint "):]
            if source not in paired:
                issues.append(f"{label}: missing comparison master {source}")
                continue
            for key,v in target.items():
                ref = paired[source].get(key)
                if ref is not None and v != ref:
                    issues.append(f"{label}: {key[0]} {key[1]} {v:g}, {source} {ref:g}")
    print(f"{font.familyName}: {len(font.masters)} masters, {len(issues)} review items")
    for issue in issues:
        print(issue)


inspect(font if "font" in globals() else Glyphs.font)
