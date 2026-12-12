"""Pure feature-management regression tests; native/export tests use Glyphs."""
import ast
from pathlib import Path
import re
import unittest

source = Path(__file__).resolve().parents[1] / 'setup/bold_alternates.py'
tree = ast.parse(source.read_text())
wanted = {'remap_rules', 'label_for_rules', 'condition_text', 'update_feature_code'}
namespace = {'re': re}
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in wanted], type_ignores=[]), str(source), 'exec'), namespace)
update = namespace['update_feature_code']


def entry(name='z.alt.heavy', value=600):
    return {'name': name, 'rules': (('MGHT', (('min', value),)),)}


class BoldAlternates(unittest.TestCase):
    def test_rerun_replaces_condition_and_helper(self):
        original = '# Manual rule\nsub a by b;\n'
        first = update(original, 'z', [entry()])
        self.assertEqual(first, update(first, 'z', [entry()]))
        second = update(first, 'z', [entry('z.alt.changed', 700)], ['z.alt.heavy'])
        self.assertNotIn('600', second)
        self.assertNotIn('z.alt.heavy', second)
        self.assertIn('700 < MGHT', second)
        self.assertIn(original.strip(), second)
        self.assertEqual(second.count('# BEGIN'), 1)

    def test_preserves_other_targets(self):
        first = update('sub a by b;', 'x', [entry('x.alt.heavy')])
        second = update(first, 'z', [entry()])
        third = update(second, 'z', [])
        self.assertEqual(third.strip(), first.strip())

    def test_base_and_stylistic_variant_markers_are_distinct(self):
        base = update('', 'z', [entry()])
        both = update(base, 'z.ss12', [entry('z.ss12.alt.heavy')])
        changed = update(both, 'z', [entry(value=700)])
        self.assertIn('sub z.ss12 by z.ss12.alt.heavy;', changed)
        self.assertIn('700 < MGHT', changed)
        self.assertEqual(changed.count('# BEGIN'), 2)

    def test_migrates_old_plain_generated_rules(self):
        old = '#ifdef VARIABLE\ncondition 500 < MGHT;\nsub z by z.alt.old;\nsub a by b;\n#endif\n'
        new = update(old, 'z', [entry()])
        self.assertNotIn('z.alt.old', new)
        self.assertIn('condition 500 < MGHT;\n\nsub a by b;', new)
        self.assertIn('sub z by z.alt.heavy;', new)

    def test_removes_stale_block(self):
        old = update('sub a by b;', 'z', [entry()])
        self.assertEqual(update(old, 'z', []), 'sub a by b;')

    def test_preserves_priority(self):
        new = update('', 'z', [entry(), {'name': 'z.alt.smalloptical', 'rules': (('opsz', (('max', 200),)),)}])
        self.assertLess(new.index('sub z by z.alt.smalloptical;'), new.index('sub z by z.alt.heavy;'))
        self.assertIn('sub z.alt.smalloptical by z.alt.heavy;', new)

    def test_compound_condition_remapping(self):
        r = (('opsz', (('max', 400),)), ('wght', (('min', 700),)), ('wdth', (('max', 97),)))
        mapped = namespace['remap_rules'](r, 'wght', 'MGHT')
        self.assertEqual(namespace['condition_text'](mapped), 'condition 700 < MGHT, opsz < 400, wdth < 97;')

    def test_ambiguous_rules_rejected(self):
        for code in ['sub z by unrelated;', "sub z' a by z.alt.old;"]:
            with self.assertRaises(ValueError):
                update(code, 'z', [entry()])

    def test_malformed_marker_rejected(self):
        with self.assertRaises(ValueError):
            update('# BEGIN SOMERVILLE BOLD ALTERNATES z\n', 'z', [entry()])


if __name__ == '__main__':
    unittest.main()
