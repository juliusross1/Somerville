"""Native MCP internal check, using a detached font; no live edits or export.

MCP supplies font and params={repository, report, rebuildTrial?}. The trial
option builds only in the detached font to validate a proposed recipe first.
"""
import importlib.util
import os

path=os.path.join(params["repository"],"Somerville Scripts","arrows","rotated_uparrow.py")
spec=importlib.util.spec_from_file_location("rotated_uparrow_check",path)
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
trial=bool(params.get("rebuildTrial",False))
scratch=module.detached(font,include_created=not trial)
if trial:
    module.build(scratch,overwrite=True,verbose=True)
report=module.verify(scratch,report_path=params["report"],dense=True)
assert not report["failures"],"Vertical-arrow interpolation check failed"
assert len(scratch.glyphs["upArrow"].layers)==len(font.masters)
assert scratch.glyphs["upArrow"].export
assert all(not scratch.glyphs[n].export for n in module.NAMES[1:])
print("PASS: native rotation, centering, spacing, joins and both axes; live font unchanged.")
