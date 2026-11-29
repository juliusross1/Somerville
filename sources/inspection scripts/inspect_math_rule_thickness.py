# MenuTitle: Inspect MATH rule thicknesses
"""Run in Glyphs 4's Macro Panel or Scripts menu with SomervilleMath open.

Read the four MATH rule constants from each master's userData and compare
them to the Thickness smart axis of minus (U+2212). This is the vertical
weight of the horizontal bar, independent of its length and advance width.
Print the master, constant, actual and expected values for each mismatch.
Missing components, thickness settings and constants are reported. Read only.
"""
from GlyphsApp import Glyphs

RULES = (
    "FractionRuleThickness", "OverbarRuleThickness",
    "UnderbarRuleThickness", "RadicalRuleThickness",
)


def inspect_rules(font):
    if font is None:
        raise ValueError("Open a font in Glyphs first.")
    minus = font.glyphs["minus"]
    helper = font.glyphs["_smart.minus"]
    if minus is None or helper is None:
        raise ValueError("Expected minus and its _smart.minus helper.")
    axis = next((a for a in helper.axes if a.name == "Thickness"), None)
    if axis is None:
        raise ValueError("_smart.minus has no Thickness axis.")

    passed = 0
    for master in font.masters:
        layer = minus.layers[master.id]
        if layer is None or len(layer.components) != 1 or layer.components[0].componentName != helper.name:
            print(f"{master.name}: expected one _smart.minus component in minus")
            continue
        thickness = layer.components[0].smartComponentValues[axis.id]
        if thickness is None:
            print(f"{master.name}: missing explicit minus Thickness")
            continue
        constants = dict(master.userData["com.nagwa.MATHPlugin.constants"] or {})
        for rule in RULES:
            value = constants.get(rule)
            if value == thickness:
                passed += 1
            else:
                actual = "missing" if value is None else str(value)
                print(f"{master.name}: {rule} is {actual}, expected {thickness:g}")
    print(f"{font.familyName}: {passed}/{len(font.masters) * len(RULES)} rule thicknesses match minus.")


inspect_rules(font if "font" in globals() else Glyphs.font)
