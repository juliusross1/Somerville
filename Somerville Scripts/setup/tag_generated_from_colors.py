"""Normalize Generated tags, including legacy orange outputs; preserve colors."""
import json

glyphs = list(font.glyphs)
changes = []
font.disableUpdateInterface()
try:
    for glyph in glyphs:
        before = [str(tag) for tag in (glyph.tags or [])]
        generated = any(tag.casefold() == 'generated' for tag in before)
        if not generated and glyph.color != 1:
            continue
        tags = list(dict.fromkeys([tag for tag in before if tag.casefold() != 'generated'] + ['Generated']))
        if tags != before:
            changes.append({'glyph': glyph.name, 'oldTags': before, 'oldColor': glyph.color})
            glyph.tags = tags
    for glyph in glyphs:
        tags = [str(tag) for tag in (glyph.tags or [])]
        generated = any(tag.casefold() == 'generated' for tag in tags)
        if generated:
            assert tags.count('Generated') == 1, (glyph.name, tags)
            assert not any(tag.casefold() == 'generated' and tag != 'Generated' for tag in tags), (glyph.name, tags)
finally:
    font.enableUpdateInterface()
print(json.dumps({'inspected': len(glyphs), 'changed': len(changes),
                  'generatedTagged': sum(any(str(t).casefold() == 'generated' for t in (g.tags or [])) for g in glyphs), 'changes': changes}))
