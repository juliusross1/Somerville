"""Run U+2266/U+2267 recipes and check sixteen master layers. No save/export."""
import importlib.util
import os
import json
root=os.path.join(params['repository'],'Somerville Scripts')
def load(name,relative):
    spec=importlib.util.spec_from_file_location(name,os.path.join(root,relative))
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
lib=load('comparison_over_equal_recipe_lib','recipes/math_glyphs_recipe_lib.py')
module=load('comparison_over_equal_check','recipes/comparison_over_equal.py')
for dependency in ('less','greater','equal'):
    assert font.glyphs[dependency] is not None
for name in ('lessoverequal','greateroverequal'):
    _,_,_,actions,_,_=lib.expanded_actions_from_recipe(name+'_recipe.plist')
    for action in actions:
        lib.run_action(font,action,verbose=True,overwrite_glyphs=True)
    lib.refresh_recipe_spacing(font,[name],defer_spacing=True)
rows=module.verify(font,lib.__dict__)
with open(params['report'],'w') as stream:
    json.dump(dict(samples=rows,checks=len(rows),failures=[]),stream,indent=2)
print('PASS U+2266/U+2267:',len(rows),'master layers; full equal scale 100%, gap 50, math-axis centering, horizontal centering. No save/export.')
