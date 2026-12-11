import re,unicodedata,json
from Foundation import NSPredicate
glyphs={g.name:g for g in font.glyphs}
def unicode_names(g):
 values=list(g.unicodes or [])
 out=[]
 for u in values:
  try:out.append(unicodedata.name(chr(int(str(u),16)),''))
  except (ValueError,TypeError):pass
 return ' '.join(out)
arrow_roots={n for n,g in glyphs.items() if re.search('arrow|harpoon',n,re.I) or re.search('ARROW|HARPOON',unicode_names(g)) or str(g.subCategory)=='Arrow'}
integral_roots={n for n,g in glyphs.items() if 'integral' in n.lower() or 'INTEGRAL' in unicode_names(g)}
def closure(roots):
 result=set(roots);pending=list(roots)
 while pending:
  n=pending.pop()
  for l in glyphs[n].layers:
   for c in l.components:
    ref=c.componentName
    assert ref in glyphs,('Missing dependency',n,ref)
    if ref not in result:result.add(ref);pending.append(ref)
 return result
arrows=closure(arrow_roots);integrals=closure(integral_roots)
assert len(arrows)>100 and len(integrals)>100
before={n:set(str(t) for t in g.tags) for n,g in glyphs.items() if n in arrows|integrals}
for tag,names in [('Arrow',arrows),('Integral',integrals)]:
 for n in sorted(names):glyphs[n].addTag_(tag)
for n,old in before.items():
 assert old<=set(str(t) for t in glyphs[n].tags)
for tag,names in [('Arrow',arrows),('Integral',integrals)]:
 predicate=NSPredicate.predicateWithFormat_('ANY tags == %@',tag)
 for n in names:
  assert tag in list(glyphs[n].tags)
  assert predicate.evaluateWithObject_(glyphs[n]),('Tag predicate mismatch',n)
report={'Arrow':{'roots':len(arrow_roots),'total':len(arrows),'componentOnly':sorted(arrows-arrow_roots)},'Integral':{'roots':len(integral_roots),'total':len(integrals),'componentOnly':sorted(integrals-integral_roots)}}
print(json.dumps(report))
