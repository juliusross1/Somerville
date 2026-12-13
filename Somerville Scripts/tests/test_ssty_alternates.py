import ast,re,unittest
from pathlib import Path
from types import SimpleNamespace
p=Path(__file__).resolve().parents[1]/'setup/ssty_alternates.py'
tree=ast.parse(p.read_text())
ns={'re':re,'bold':SimpleNamespace(condition_text=lambda rules:'condition '+', '.join(tag+' < '+str(dict(limits)['max']) for tag,limits in rules)+';')}
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ['replace_block','ssty_code']],type_ignores=[]),str(p),'exec'),ns)
class SSTYFeatures(unittest.TestCase):
 def code(self,target='zbolditalic-math.ssty1',code='sub a from [a.ssty1 a.ssty2];'):
  return ns['ssty_code'](code,'zbolditalic-math',target,[{'name':target+'.alt.smalloptical','rules':(('STYA',(('max',200),)),)}],['zbolditalic-math.alt.smalloptical'],{'zbolditalic-math.ssty1','zbolditalic-math.ssty2'})
 def test_rerun_idempotent(self):
  code=self.code();self.assertEqual(code,self.code(code=code))
 def test_preserve_other_depth_and_manual_code(self):
  code=self.code();both=self.code('zbolditalic-math.ssty2',code)
  self.assertEqual(both,self.code('zbolditalic-math.ssty2',both))
  self.assertIn('sub a from [a.ssty1 a.ssty2];',both)
  self.assertIn('SOMERVILLE SSTY ALTERNATES zbolditalic-math.ssty1',both)
 def test_feature_order(self):
  code=self.code()
  self.assertIn('sub zbolditalic-math.alt.smalloptical from [zbolditalic-math.ssty1 zbolditalic-math.ssty2];',code)
  self.assertIn('condition STYA < 200;',code)
  self.assertIn('sub zbolditalic-math.ssty1 by zbolditalic-math.ssty1.alt.smalloptical;',code)
  self.assertLess(code.index('from [zbold'),code.index('condition STYA'))
 def test_removal(self):
  code=ns['ssty_code'](self.code(),'zbolditalic-math','zbolditalic-math.ssty1',[],[],set())
  self.assertEqual(code,'sub a from [a.ssty1 a.ssty2];')
 def test_native_alternate_inputs(self):
  code=ns['ssty_code']('', 'zitalic-math', 'zitalic-math.ssty1', [], ['zitalic-math.varAlt01','zitalic-math.varAlt02'], {'zitalic-math.ssty1','zitalic-math.ssty2'})
  self.assertIn('sub zitalic-math.varAlt01 from [zitalic-math.ssty1 zitalic-math.ssty2];',code)
  self.assertIn('sub zitalic-math.varAlt02 from [zitalic-math.ssty1 zitalic-math.ssty2];',code)
if __name__=='__main__':unittest.main()
