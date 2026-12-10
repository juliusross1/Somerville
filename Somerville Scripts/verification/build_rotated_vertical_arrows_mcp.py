"""Build and verify 37 recipes on a detached donor font, then install. No save/export."""
import importlib.util
import json
import os
root = os.path.join(params['repository'],'Somerville Scripts')
spec = importlib.util.spec_from_file_location('vertical_batch',os.path.join(root,'arrows','rotated_vertical_arrows.py'))
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)
spec = importlib.util.spec_from_file_location('vertical_recipe_lib',os.path.join(root,'recipes','math_glyphs_recipe_lib.py'))
lib = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lib)
rows = v.inventory()
b = v.model_module()
roots = v.dependencies(rows)
protected_before = b.protection_fingerprint(font,roots)
# Work only in a compact detached font until all recipes and checks pass.
scratch = v.detached(font,rows)
print('Prepared detached horizontal donors for',len(rows),'vertical recipes')
for row in rows:
    _,_,_,actions,_,_ = lib.expanded_actions_from_recipe(row['glyph']+'_recipe.plist')
    for action in actions:
        lib.run_action(scratch,action,verbose=True,overwrite_glyphs=True)
report = v.verify(scratch)
with open(params['report']+'.trial','w') as stream:
    json.dump(report,stream,indent=2)
assert not report['failures'], str(report['failures'][:3])
assert b.protection_fingerprint(font,roots)==protected_before, 'Horizontal donors changed'
from GlyphsApp import GSGlyph
font.disableUpdateInterface()
try:
    ordered = [n for row in rows for n in v.names(row)[1:]] + [r['glyph'] for r in rows]
    parent_rows = {r['glyph']:r for r in rows}
    for name in ordered:
        donor = scratch.glyphs[name]
        target = font.glyphs[name]
        if target is None:
            target = GSGlyph(name)
            font.addGlyph_(target)
        target.export = name in parent_rows
        target.unicodes = [parent_rows[name]['unicode']] if target.export else []
        b.clear_metric_keys(target)
        if target.userData[b.MATH_KEY] is not None:
            del target.userData[b.MATH_KEY]
        b.install_layers(target,[l.copy() for l in donor.layers])
    for row in rows:
        for name in v.names(row):
            for layer in font.glyphs[name].layers:
                layer.setNeedUpdateShapes()
                if name == row["glyph"]:
                    layer.setNeedsAlignment()
                    layer.doAlignComponents()
    for row in rows:
        target = font.glyphs[row['glyph']]
        assert len(target.layers)==len(font.masters)
        assert target.export and str(target.unicode).upper()==row['unicode']
        for layer in target.layers:
            assert len(layer.components)==3 and all(c.alignment==1 for c in layer.components)
            assert abs(layer.bounds.origin.y+layer.bounds.size.height/2-265)<=1.01
        assert all(not font.glyphs[n].export for n in v.names(row)[1:])
finally:
    font.enableUpdateInterface()
report['installedGlyphs'] = [r['glyph'] for r in rows]
report['helpers'] = [n for r in rows for n in v.names(r)[1:]]
report['protectedDonorsUnchanged'] = b.protection_fingerprint(font,roots)==protected_before
assert report['protectedDonorsUnchanged']
with open(params['report'],'w') as stream:
    json.dump(report,stream,indent=2)
print('INSTALLED AND VERIFIED',len(rows),'exporting arrows and',len(report['helpers']),'non-exporting helpers; source arrows unchanged. No save/export.')
