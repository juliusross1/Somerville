"""MCP entry point. The supplied font binding is authoritative; never Glyphs.font."""
import importlib.util
import os

library = os.path.join(params['repository'], 'Somerville Scripts', 'recipes', 'math_glyphs_recipe_lib.py')
spec = importlib.util.spec_from_file_location('somerville_recipe_runtime', library)
lib = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lib)
recipe_path = os.path.join(os.path.dirname(library), 'horizontal_three_buckets_recipe.plist')
recipe, template, parameters, actions, actual_path, template_path = lib.expanded_actions_from_recipe(recipe_path)
assert len(actions) == 1 and actions[0]['function'] == 'buildThreeBucketHorizontalArrows'
assert list(actions[0]['arguments']['glyphs']) == params['glyphs']
arguments = dict(actions[0]['arguments'])
arguments['reportPath'] = params['report']
arguments['overwrite'] = True
result = lib.action_build_three_bucket_horizontal_arrows(font, verbose=True, **arguments)
print('Recipe:', actual_path)
print('Report:', params['report'])
