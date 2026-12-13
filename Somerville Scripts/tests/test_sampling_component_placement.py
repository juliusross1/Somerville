import ast,copy,unittest
from pathlib import Path
from types import SimpleNamespace
p=Path(__file__).resolve().parents[1]/'setup/designspace_axis_rotation.py'
tree=ast.parse(p.read_text());fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='sync_component_alignment_from_master')
ns={'copied_value':copy.copy};exec(compile(ast.Module(body=[fn],type_ignores=[]),str(p),'exec'),ns)
class Component:
 def __init__(self,name,x):self.componentName=name;self.transform=(1,0,0,1,x,0);self.alignment=0
 def setAlignment_(self,value):self.alignment=value;self.transform=(1,0,0,1,470,0)
 def setTransform_(self,value):self.transform=value
class Placement(unittest.TestCase):
 def test_preserves_transform_after_disabling_alignment(self):
  master=SimpleNamespace(components=[Component('body',0),Component('instroke',26)])
  special=SimpleNamespace(components=[Component('body',0),Component('instroke',470)])
  ns[fn.name](master,special)
  self.assertEqual(special.components[1].transform,(1,0,0,1,26,0))
  self.assertEqual([c.alignment for c in special.components],[-1,-1])
  self.assertEqual(master.components[1].alignment,0)
 def test_changed_order_is_rejected(self):
  with self.assertRaises(ValueError):ns[fn.name](SimpleNamespace(components=[Component('a',0)]),SimpleNamespace(components=[Component('b',0)]))
if __name__=='__main__':unittest.main()
