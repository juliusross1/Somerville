"""Build the U+2A91/U+2A99 bases from existing comparison and minus glyphs.

Related recipes mirror the finished bases. No helper glyphs, save or export.
"""

BASES = {
    "lessThanAboveGreaterThanAboveDoubleLineEqual": ("less", "greater", "minus", "minus"),
    "greaterThanAboveLessThanAboveDoubleLineEqual": ("greater", "less", "minus", "minus"),
    "doubleLineEqualToOrLessThan": ("minus", "minus", "less"),
}


def run(font, helpers, glyph=None, gap=50, comparisonGapSourceGlyph=None, verbose=False, **_kwargs):
    from GlyphsApp import GSComponent
    if glyph not in BASES:
        raise RuntimeError("Unknown stacked double-line relation: " + str(glyph))
    names = BASES[glyph]
    if _kwargs.get("useFullEqual"):
        if names[-2:] != ("minus", "minus"):
            raise RuntimeError("Full equal replacement requires a final pair of minus components")
        names = names[:-2] + ("equal",)
    target = font.glyphs[glyph]
    if target is None:
        raise RuntimeError("Create the target before arranging components")
    for name in ("less", "greater", "minus", "equal"):
        if font.glyphs[name] is None:
            raise RuntimeError("Missing dependency: " + name)
    plan = []
    for layer in target.layers:
        master = str(layer.associatedMasterId)
        refs = [font.glyphs[name].layers[master] for name in names]
        less = font.glyphs["less"].layers[master]
        eq = font.glyphs["equal"].layers[master]
        minus = font.glyphs["minus"].layers[master]
        bar_gap = max(0.0, (float(eq.bounds.size.height)-2*float(minus.bounds.size.height))/2)
        gaps = [bar_gap if names[i] == names[i+1] == "minus" else float(gap)
                for i in range(len(names)-1)]
        if comparisonGapSourceGlyph and set(names[:2]) == {"less", "greater"}:
            reference = font.glyphs[comparisonGapSourceGlyph]
            if reference is None: raise RuntimeError("Missing comparison gap source")
            pair = list(reference.layers[master].components)
            if len(pair)!=2: raise RuntimeError("Expected two comparison components")
            upper,lower=sorted([c.bounds for c in pair],key=lambda b:b.origin.y,reverse=True)
            gaps[0]=float(upper.origin.y-lower.origin.y-lower.size.height)
        heights = [float(ref.bounds.size.height) for ref in refs]
        height = sum(heights)+sum(gaps)
        axis = float(helpers["math_axis_for_layer"](font, layer))
        top = axis+height/2
        cx = float(less.bounds.origin.x+less.bounds.size.width/2)
        transforms = []
        for index, ref in enumerate(refs):
            b = ref.bounds
            transforms.append((1,0,0,1,cx-float(b.origin.x+b.size.width/2),top-float(b.origin.y+b.size.height)))
            top -= heights[index]
            if index < len(gaps):
                top -= gaps[index]
        plan.append((layer, transforms, float(less.width), bar_gap))
    for layer, transforms, width, bar_gap in plan:
        components = [GSComponent(name) for name in names]
        layer.setShapes_(components)
        for component, transform in zip(components, transforms):
            component.setAlignment_(-1)
            component.setTraverseAnchors_(False)
            # G4's ordinary setter rounds half-unit translations to the grid.
            component.setTransformStructFast_grid_(transform, (0.,0.,0,0,1,1,0,1))
        layer.setWidthFast_(width)
        layer.setNeedUpdateShapes()
        if verbose:
            print(glyph, layer.name, "comparison gaps", gap, "paired bar gap", bar_gap)
    return target
