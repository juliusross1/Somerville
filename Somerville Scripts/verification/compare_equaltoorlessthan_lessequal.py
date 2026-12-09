#MenuTitle: Compare minus in equaltoorlessthan and lessequal
"""Read-only minus component audit. Never changes, aligns, or saves a font.

In Glyphs, reports the open font. From a terminal on macOS:
  python3 compare_equaltoorlessthan_lessequal.py [font.glyphspackage]

Compare foreground master and special layers by master/coordinates/name.
Translation and attachment anchors are reported separately: top/bottom placement
is intentionally different. Shared minus source, linear transform (including
scale, rotation, shear), automatic alignment and smart overrides must agree.
"""
import json
import math
from pathlib import Path
import subprocess
import sys

NAMES = ('equaltoorlessthan', 'lessequal')
TOLERANCE = 1e-5


def numeric(value):
    if isinstance(value, dict):
        return {str(k): numeric(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [numeric(v) for v in value]
    try:
        return float(value)
    except (ValueError, TypeError):
        return value


def same(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, (float, int)) and isinstance(b, (float, int)):
        return math.isclose(a, b, rel_tol=0, abs_tol=TOLERANCE)
    return a == b


def load_plist(path):
    return json.loads(subprocess.check_output(
        ['plutil', '-convert', 'json', '-o', '-', str(path)], text=True))


def saved_rows(package):
    info = load_plist(package / 'fontinfo.plist')
    masters = {m['id']: m.get('name', m['id']) for m in info['fontMaster']}
    result = {}
    for name in NAMES:
        data = load_plist(package / 'glyphs' / (name + '.glyph'))
        rows = {}
        for layer in data['layers']:
            mid = layer.get('associatedMasterId', layer['layerId'])
            key = (mid, '' if layer['layerId'] in masters else layer.get('name', ''),
                   json.dumps(numeric(layer.get('attr', {})), sort_keys=True))
            rows[key] = (masters.get(mid, mid) + (' / ' + key[1] if key[1] else ''),
                         [saved_component(c) for c in layer.get('shapes', [])
                          if c.get('ref') in ('minus', '_smart.minus')])
        result[name] = rows
    return result


def saved_component(c):
    sx, sy = map(float, c.get('scale', (1, 1)))
    angle = math.radians(float(c.get('angle', 0)))
    matrix = numeric(c.get('transform', [sx*math.cos(angle), sx*math.sin(angle),
                                         -sy*math.sin(angle), sy*math.cos(angle)]))
    return dict(source=c['ref'], linear=matrix[:4],
                alignment=float(c.get('alignment', 0)),
                smart=numeric(c.get('piece', {})),
                position=numeric(c.get('pos', (0, 0))),
                anchor=c.get('anchor', ''), sourceMaster=c.get('componentMasterId', ''))


def native_rows(font):
    masters = {str(m.id): str(m.name) for m in font.masters}
    result = {}
    for name in NAMES:
        glyph = font.glyphs[name]
        if glyph is None:
            raise ValueError('Missing glyph: ' + name)
        rows = {}
        for layer in glyph.layers:
            mid = str(layer.associatedMasterId)
            special = '' if str(layer.layerId) in masters else str(layer.name)
            coordinates = str(layer.attributes) if special else '{}'
            key = (mid, special, coordinates)
            components = []
            for c in layer.components:
                if str(c.componentName) not in ('minus', '_smart.minus'):
                    continue
                components.append(dict(source=str(c.componentName),
                    linear=[float(v) for v in c.transform[:4]],
                    alignment=float(c.alignment),
                    smart=numeric(dict(c.pieceSettings() or {})),
                    position=[float(v) for v in c.transform[4:]],
                    anchor=str(c.anchor or ''), sourceMaster=str(c.componentMasterId or '')))
            rows[key] = (masters.get(mid, mid) + (' / ' + special if special else ''), components)
        result[name] = rows
    return result


def report(rows):
    left, right = (rows[n] for n in NAMES)
    issues = 0
    print('Minus audit: equaltoorlessthan vs lessequal (REPORT ONLY)')
    print('Settings compared: source, linear transform, alignment, smart overrides, source master.')
    print('Attachment and translation are listed separately, not treated as setting failures.\n')
    for key in sorted(left.keys() | right.keys()):
        if key not in left or key not in right:
            print('FAIL unmatched layer:', key)
            issues += 1
            continue
        label, a = left[key]
        _, b = right[key]
        if len(a) != 1 or len(b) != 1:
            print('FAIL', label, 'minus counts:', len(a), len(b))
            issues += 1
            continue
        a, b = a[0], b[0]
        different = [field for field in ('source','linear','alignment','smart','sourceMaster')
                     if not same(a[field], b[field])]
        print(('FAIL' if different else 'PASS'), label)
        print('  linear:', a['linear'], '/', b['linear'])
        print('  alignment:', a['alignment'], '/', b['alignment'],
              '; smart:', a['smart'], '/', b['smart'])
        print('  placement:', a['position'], a['anchor'], '/', b['position'], b['anchor'])
        if different:
            issues += 1
            for field in different:
                print('  DIFFERENCE', field, repr(a[field]), 'vs', repr(b[field]))
    print('\nSUMMARY:', len(left), 'vs', len(right), 'layers;', issues, 'mismatching or missing layers.')
    return issues


if __name__ == '__main__':
    try:
        from GlyphsApp import Glyphs
    except ImportError:
        package = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / 'sources/SomervilleMath.glyphspackage'
        print('Saved source:', package)
        report(saved_rows(package))
    else:
        if Glyphs.font is None:
            raise ValueError('Open a font first.')
        report(native_rows(Glyphs.font))
