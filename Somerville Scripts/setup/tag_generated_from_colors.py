import json
glyphs=list(font.glyphs)
orange=[g for g in glyphs if g.color==1]
ssty=[g for g in glyphs if '.ssty1' in g.name or '.ssty2' in g.name]
ssty_names={g.name for g in ssty}
targets={g.name:g for g in orange+ssty}
before={n:{'color':g.color,'tags':list(g.tags)} for n,g in targets.items()}
new_tags=0;cleared=0;made_orange=0
for n,g in targets.items():
 if 'generated' not in list(g.tags):
  g.addTag_('generated');new_tags+=1
 if n in ssty_names:
  if g.color!=1:made_orange+=1
  g.color=1
 else:
  g.color=None;cleared+=1
for n,g in targets.items():
 tags=list(g.tags)
 assert tags.count('generated')==1,(n,tags)
 assert set(before[n]['tags'])<=set(tags)
 assert g.color==(1 if n in ssty_names else None),(n,g.color)
for g in glyphs:
 if g.name not in targets:
  assert g.color!=1 and '.ssty1' not in g.name and '.ssty2' not in g.name
print(json.dumps({'glyphsInspected':len(glyphs),'originallyOrange':len(orange),'sstyGlyphs':len(ssty),'taggedTotal':len(targets),'newGeneratedTags':new_tags,'changedToWhite':cleared,'sstyChangedToOrange':made_orange,'sstyOrangeTotal':len(ssty)}))
