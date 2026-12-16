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
for dependency in ('less','greater','equal'):
    assert font.glyphs[dependency] is not None
for name in ('lessoverequal','greateroverequal'):
    _,_,_,actions,_,_=lib.expanded_actions_from_recipe(os.path.join(root,'recipes',name+'_recipe.plist'))
    for action in actions:
        lib.run_action(font,action,verbose=True,overwrite_glyphs=True)
    lib.refresh_recipe_spacing(font,[name],defer_spacing=True)
rows=[]
for master in font.masters:
    less=font.glyphs['lessoverequal'].layers[master.id]
    greater=font.glyphs['greateroverequal'].layers[master.id]
    less.doAlignComponents();greater.doAlignComponents()
    base,mark=list(less.components)
    assert [c.componentName for c in less.components]==['equal','less']
    assert base.alignment==-1 and mark.doesAttach() and mark.anchor=='less.top'
    eb,lb=base.bounds,mark.bounds
    assert abs(lb.origin.y-eb.origin.y-eb.size.height-50)<=0.50001
    mirror=list(greater.components)
    assert len(mirror)==1 and mirror[0].componentName=='lessoverequal'
    t=tuple(mirror[0].transform)
    assert t[0]==-1 and t[3]==1 and abs(t[5])<0.01
    for name,layer in (('lessoverequal',less),('greateroverequal',greater)):
        b=layer.bounds;axis=lib.math_axis_for_layer(font,layer)
        assert abs(b.origin.y+b.size.height/2-axis)<=0.50001
        rows.append(dict(glyph=name,master=master.name,axis=float(axis)))
assert font.glyphs['lessoverequal'].mastersCompatible
assert font.glyphs['greateroverequal'].mastersCompatible
with open(params['report'],'w') as stream:
    json.dump(dict(samples=rows,checks=len(rows),failures=[]),stream,indent=2)
print('PASS U+2266/U+2267:',len(rows),'master layers; anchored equal base, gap 50, mirrored greater, math-axis centering. No save/export.')
