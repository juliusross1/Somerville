"""Prepare the in-memory Glyphs CLI font for build.sh.

Full builds resolve the double-vee helper, then initialize the MATH plug-in.
Proof builds first prune glyphs and features to the selected subset, including
its component dependencies. No step saves the source font.
"""

from pathlib import Path
from string import ascii_letters
import os
import re
import runpy
from time import perf_counter


PROOF_SYMBOL_FAMILIES = {
    "equal", "plus", "minus",
    "narylogicaland", "narylogicalor", "twoLogicalAndOperator", "twoLogicalOrOperator",
    "largeUpTack", "largeDownTack",
    "union", "intersection", "naryintersection",
    "nAryUnionOperatorWithPlus", "nAryUnionOperatorWithDot",
    "summation", "moduloTwoSum", "product", "coproduct", "nAryTimesOperator",
    "nAryCircledPlusOperator", "nAryCircledDotOperator", "nAryCircledTimesOperator",
    "nArySquareUnionOperator", "nArySquareIntersectionOperator",
}

# Mathematical italic small h is encoded as U+210E (planckconstant).
OPERATOR_PROOF = (
    set(ascii_letters)
    | {letter + "italic-math" for letter in ascii_letters if letter != "h"}
    | {"planckconstant", "plus", "minus", "equal", "infinity", "rightArrow", ".notdef", "space"}
)


BASIC_MATH_SYMBOLS = {
    ".notdef", "space", "plus", "minus", "multiply", "divide", "slash", "dotmath",
    "plusminus", "minusplus", "percent", "equal", "notequal", "less", "greater",
    "lessequal", "greaterequal", "approxequal", "equivalence", "infinity",
    "element", "suchthat", "union", "intersection", "logicalnot", "partialdiff",
    "radical", "rightArrow", "ellipsis", "ellipsisvertical",
    "downrightdiagonalellipsis", "parenleft", "parenright", "bracketleft",
    "bracketright", "braceleft", "braceright", "bar",
}


FENCE_FAMILIES = {
    "parenleft", "parenright", "bracketleft", "bracketright", "braceleft", "braceright",
    "anglebracketleft-math", "anglebracketright-math",
    "doubleanglebracketleft-math", "doubleanglebracketright-math",
    "leftFloor", "rightFloor", "leftCeiling", "rightCeiling",
    "bar", "dblverticalbar", "tripleVerticalBarDelimiter",
}


ENCLOSED_OPERATORS = {
    "asteriskoperator.circled", "bar.circled", "circleWithHorizontalBar",
    "dash.circled", "equals.circled", "fraction.circled", "greaterThan.circled",
    "lessThan.circled", "minus.circled", "multiply.circled", "operator.circled",
    "parallel.circled", "perpendicular.circled", "plus.circled",
    "reverseSolidus.circled", "ringoperator.circled", "squaredAsterisk",
    "squaredFallingDiagonalSlash", "squaredRisingDiagonalSlash", "squaredSquare",
    "squaredcircle", "squareddotoperator", "squaredminus", "squaredplus", "squaredtimes",
}


def subset_for_operators(font, exclude=False):
    return subset_for_naryunion(font, exclude=exclude, operators_only=True)


def feature_is_active(feature):
    # GlyphsApp exposes active as a property and disabled as an ObjC method;
    # glyphsLib exposes disabled as a Boolean instead.
    if hasattr(feature, "active"):
        return bool(feature.active)
    return not feature.disabled


def set_feature_active(feature, active):
    if hasattr(feature, "active"):
        feature.active = active
    else:
        feature.disabled = not active


def prune_substitutions(code, exporting):
    """Keep complete simple substitution rules; reject complex feature code.

    Somerville's manual features use single substitutions and alternate lists.
    Dropping an entire rule avoids mismatching parallel substitution classes.
    Complex lookups (notably accent ccmp) are disabled in this proofing subset.
    """
    code = re.sub(r"#[^\n]*", "", code)
    kept = []
    for statement in code.split(";"):
        statement = statement.strip()
        if not statement:
            continue
        match = re.fullmatch(
            r"sub\s+([\w.\-]+)\s+(by\s+[\w.\-]+|from\s+\[[\w.\-\s]+\])",
            statement,
        )
        if match is None:
            return ""
        names = re.findall(r"[\w.\-]+", statement)
        if all(name in exporting for name in names if name not in {"sub", "by", "from"}):
            kept.append(statement + ";")
    return "\n".join(kept)


def proof_subset_roots(glyphs, mode):
    if mode == "symbols":
        keep = {
            name for name, glyph in glyphs.items()
            if glyph.export and (glyph.category in {"Letter", "Number"}
                                 or name in BASIC_MATH_SYMBOLS
                                 or name.rsplit(".", 1)[0] in BASIC_MATH_SYMBOLS
                                 and name.endswith((".ssty1", ".ssty2", ".lf")))
        }
        if "infinity" not in keep:
            raise ValueError("infinity is missing or disabled for export.")
    elif mode == "accents":
        accent_families = {name for name, glyph in glyphs.items() if glyph.category == "Mark"}
        accent_families.update({
            "minute", "second", "tripleprime", "quadrupleprime", "primemod",
            "primeReversed", "doubleprimeReversed", "tripleprimeReversed",
        })
        keep = {
            name for name, glyph in glyphs.items()
            if glyph.export and (
                glyph.category in {"Letter", "Number", "Mark"}
                or name.split(".", 1)[0] in accent_families
                or name in {".notdef", "space"}
            )
        }
    elif mode == "fences":
        keep = {
            name for name, glyph in glyphs.items()
            if glyph.export and (
                glyph.category in {"Letter", "Number"}
                or name in {".notdef", "space", "plus", "minus", "equal"}
                or (name.split(".", 1)[0] in FENCE_FAMILIES and name != "bar.circled")
            )
        }
    elif mode == "operators-only":
        keep = set()
        for name, glyph in glyphs.items():
            if (name == "perpendicular.circled" and "perpendicular" not in glyphs
                    and any(c.componentName == "perpendicular"
                            for layer in glyph.layers for c in layer.components)):
                print("Operators proof: omitting legacy perpendicular.circled (missing perpendicular).", flush=True)
                continue
            if name in ENCLOSED_OPERATORS:
                glyph.export = True
            if glyph.export and (name in OPERATOR_PROOF or name in ENCLOSED_OPERATORS
                                 or glyph.category in {"Letter", "Number"}):
                keep.add(name)
    else:
        radicals_only = mode == "radicals"
        letters = mode != "union-only"
        family = "radical" if radicals_only else "naryunion"
        families = {family}
        if radicals_only:
            keep_signs = {"plus", "minus", "equal"}
        else:
            keep_signs = set()
        if letters and not radicals_only:
            families.update(PROOF_SYMBOL_FAMILIES)
            # Integral operators (U+222B–2233, U+2A0B–2A1C) and their named variants.
            families.update(g.name for g in glyphs.values() if g.unicode and
                            (0x222B <= int(g.unicode, 16) <= 0x2233
                             or 0x2A0B <= int(g.unicode, 16) <= 0x2A1C))
            # Retain the small square forms too if added to the source later.
            families.update(g.name for g in glyphs.values()
                            if g.unicode in {"2293", "2294"})
        keep = {
            name for name, glyph in glyphs.items()
            if glyph.export and (
                (letters and glyph.category in {"Letter", "Number"}) or name in {"space", ".notdef"} or name in keep_signs
                or name.split(".", 1)[0] in families
            )
        }
        if family not in keep:
            raise ValueError(f"{family} is missing or disabled for export.")

    return keep


def subset_for_naryunion(font, exclude=False, letters=True, operators_only=False, radicals_only=False,
                         fences_only=False, accents_only=False, symbols_only=False, modes=None):
    started = perf_counter()
    if modes is None:
        modes = [name for name, enabled in (
            ("operators-only", operators_only), ("radicals", radicals_only), ("fences", fences_only),
            ("accents", accents_only), ("symbols", symbols_only),
        ) if enabled] or ["bigoperators" if letters else "union-only"]
    glyphs = {glyph.name: glyph for glyph in font.glyphs}
    keep = set()
    for mode in modes:
        keep.update(proof_subset_roots(glyphs, mode))

    # Walk only retained glyphs, never the thousands of discarded symbol layers.
    # Visit each glyph once, including nested/smart components and backup layers.
    pending = list(keep)
    while pending:
        name = pending.pop()
        for layer in glyphs[name].layers:
            for component in layer.components:
                dependency = component.componentName
                if dependency not in glyphs:
                    raise ValueError("Missing component %s in %s" % (dependency, name))
                if dependency not in keep:
                    keep.add(dependency)
                    pending.append(dependency)

    disabled = 0
    excluded = glyphs.keys() - keep
    if not exclude:
        # Changing export flags in the Glyphs CLI triggers Bugsnag messages.
        # Only change them when the excluded glyphs will stay in the font.
        for name in excluded:
            if glyphs[name].export:
                glyphs[name].export = False
                disabled += 1
    exporting = {name for name in keep if glyphs[name].export}

    active_features = []
    for feature in font.features:
        if not feature_is_active(feature) or feature.name == "aalt":
            continue
        if feature.name == "kern" and feature.automatic:
            # Glyphs generates kerning from the exporting glyph set.
            continue
        if "accents" in modes and feature.name == "ccmp":
            # The contextual dotless-i/j lookup uses the retained letters and top accents.
            active_features.append(feature.name)
            continue
        code = prune_substitutions(feature.code, exporting)
        feature.automatic = False
        feature.code = code
        set_feature_active(feature, bool(code))
        if code:
            active_features.append(feature.name)
    for feature in font.features:
        if feature.name == "aalt" and feature_is_active(feature):
            feature.code = "\n".join("feature %s;" % tag for tag in active_features)
            feature.automatic = False
            set_feature_active(feature, bool(feature.code))

    removed = 0
    if exclude:
        # export=False alone still leaves thousands of glyphs for Glyphs'
        # variable-export preparation. Remove them from the CLI font instead.
        # Every foreground component dependency is already in keep.
        font.disableUpdateInterface()
        try:
            for name in excluded:
                del font.glyphs[name]
                removed += 1
        finally:
            font.enableUpdateInterface()

    elapsed = perf_counter() - started
    print("%s prefilter: %d exporting glyphs; disabled %d; "
          "%d retained glyphs including component helpers; removed %d; "
          "%.3f seconds (not saved)."
          % (" + ".join(modes),
             len(exporting), disabled, len(keep), removed, elapsed), flush=True)
    return {"exporting": exporting, "retained": keep, "removed": removed, "seconds": elapsed}


def resolve_double_vee_components(font):
    """Bake weight overrides at each height pole before Glyphs interpolates .sNN.

    Only replace the helper's foreground shapes in the CLI export copy. Keep
    the smart height axis, layer anchors and the outer size variants intact.
    """
    name = "_smart.twoLogicalOrOperator"
    helper = font.glyphs[name]
    if helper is None:
        print(f"Double-vee filter: {name} absent from this export; skipped.", flush=True)
        return
    count = 0
    for layer in helper.layers:
        if len(layer.components):
            resolved = layer.copyDecomposedLayer()
            if not len(resolved.paths) or len(resolved.components):
                raise ValueError(f"Could not resolve {name} layer {layer.name}")
            layer.shapes = [path.copy() for path in resolved.paths]
            count += 1
    print(f"Double-vee filter: resolved nested components on {count} layers of {name}.", flush=True)


def flatten_integral_helpers(font, fast=False):
    """Resolve each integral helper at its stored height and slant poles once."""
    names = ("_smart.timesIntegral", "_smart.averageSlashIntegral", "_smart.finitePartIntegral")
    if fast:
        # These four nested helpers are shared by the base glyphs and their
        # size variants. Resolving the poles avoids decomposing every size.
        names = ("_smart.contourIntegral", "_smart.dblIntegral",
                 "_smart.tripleIntegral", "_smart.quadrupleIntegral")
    for name in names:
        helper = font.glyphs[name]
        if helper is None:
            continue
        started = perf_counter()
        count = 0
        for layer in helper.layers:
            if not len(layer.components):
                continue
            resolved = layer.copyDecomposedLayer()
            if len(resolved.components) or not len(resolved.paths):
                raise ValueError(f"Could not flatten {name} layer {layer.name}")
            layer.shapes = [path.copy() for path in resolved.paths]
            for anchor in resolved.anchors:
                if layer.anchors[anchor.name] is None:
                    layer.anchors.append(anchor.copy())
            count += 1
        print(f"Integral filter: flattened {count} layers of {name} "
              f"in {perf_counter() - started:.2f}s.", flush=True)


# Glyphs CLI executes --script without __file__ and with a non-main __name__.
if __name__ == "__main__" or "__file__" not in globals():
    from GlyphsApp import Glyphs

    try:
        for font in Glyphs.fonts:
            if os.environ.get("SOMERVILLE_FULL_EXPORT") != "1":
                modes = os.environ.get("SOMERVILLE_PROOF_SUBSETS", "bigoperators").split(",")
                subset_for_naryunion(font, exclude=True, modes=modes)
            resolve_double_vee_components(font)
            if os.environ.get("SOMERVILLE_FAST_EXPORT") == "1":
                flatten_integral_helpers(font, fast=True)
            elif os.environ.get("SOMERVILLE_FLATTEN_INTEGRALS") == "1":
                flatten_integral_helpers(font)
    except Exception:
        import traceback
        traceback.print_exc()
        # The CLI can continue exporting after a --script exception. Do not
        # export the full or partially filtered font when preparation fails.
        os._exit(1)
    # Keep the callback target alive for the complete CLI export.
    math_bootstrap = runpy.run_path(str(
        Path.home() / "Developer/Glyphs-MATH-Plugin/glyphs-cli-bootstrap.py"
    ))
