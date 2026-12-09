# Horizontal arrows: docked artwork as the default

The migration promotes the current 61 exported horizontal `ss17` alternates,
plus `leftArrowTail`, `rightArrowTail` and `rightDoubleArrowTail`. Original default
glyph objects, Unicode assignments, export flags, kerning and metric keys remain.
The original advances and outer ink edges are the spacing reference in every
master and intermediate layer. Ends are translated; shaft lengths change without
scaling the arrowheads. Minimum-length shafts may collapse while the ends overlap.

All `.ss17` and `.docked` glyphs and the `ss17` feature are removed. Vertical
Unicode glyphs retain their outlines, widths and MATH assemblies. Their two
shared old components are retained as non-exporting `rightArrow.lft.vertical` and
`leftArrow.rgt.vertical`, referenced only through the vertical helpers.

`promote_horizontal_docked_arrows.py` is the native, one-time migration. It
requires a complete reviewed plan, checks all sources before editing, and never
saves. It is rehearsed on a duplicate before touching the source document.

The reviewed final layer data is stored in
`../recipes/horizontal_arrow_defaults.glyphspackage`, with its inventory in
`../recipes/horizontal_arrow_defaults.json`. The archive includes unchanged
component dependencies so the native reader can resolve smart axes. The recipe
translates donor smart-axis IDs by axis name when copying into the live font.
Individual canonical recipes and
`horizontal_arrows_recipe.plist` restore these exact defaults, including their
intermediate layers, component transforms, metric keys, and MATH assemblies.
Dependencies that already exist are preserved by individual recipes. To rebuild
the entire family, select **All Horizontal Arrows** with **Overwrite glyphs**.
The snapshot is intentionally the current design, rather than a reconstruction
from the older pre-docked recipes. Future geometry edits should update the
snapshot before regenerating the family. The snapshot action verifies master IDs
and never saves or modifies OpenType features.

Proof input: `../preview/snippets/Horizontal Arrows.tex`. It contains all 94
encoded horizontal arrows currently exported by SomervilleMath in matched
upright M context, plus extensible and smaller-size comparisons. Install the file
in the preview plugin's `Contents/Resources/snippets` directory, then run:

```python
from mathpreview.snippets import reload_snippets
reload_snippets()
```

No historical horizontal variants are retained inside the migrated font.

Verification: 560 migrated layers retain their original advance, LSB and RSB
exactly in the native edit. All 60 checked vertical glyphs retain their complete
decomposed outlines. Native file serialization may round affine transforms.
The native recipe round trip checks all 100 outputs across 1,008 layers: every
node and advance matches the live original exactly after translating smart axes.
