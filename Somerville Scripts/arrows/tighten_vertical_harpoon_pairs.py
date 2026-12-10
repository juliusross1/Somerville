"""Reduce U+2963/2965/296E/296F shaft separation by 150; no save."""
from AppKit import NSMakePoint
import json

BASES = [
    'upHarpoonWithBarbLeftBesideUpHarpoonWithBarbRight',
    'downHarpoonWithBarbLeftBesideDownHarpoonWithBarbRight',
    'upHarpoonWithBarbLeftBesideDownHarpoonWithBarbRight',
    'downHarpoonWithBarbLeftBesideUpHarpoonWithBarbRight',
]


def tighten(font):
    # Preflight every helper/control layer before changing any geometry.
    plan = []
    parents = []
    for base in BASES:
        parent = font.glyphs[base]
        assert parent is not None, base
        parents.extend(list(parent.layers))
        for suffix in ('mid', 'leftEnd', 'rightEnd'):
            name = '_vertical.' + base + '.' + suffix
            glyph = font.glyphs[name]
            assert glyph is not None, name
            for layer in glyph.layers:
                assert not layer.components and len(layer.paths) >= 2, name
                center = float(layer.width) / 2
                moves = []
                sides = set()
                for path in layer.paths:
                    points = [(n, float(n.position.x), float(n.position.y)) for n in path.nodes]
                    xs = [x for _, x, _ in points]
                    if max(xs) < center:
                        dx = 75.0
                    elif min(xs) > center:
                        dx = -75.0
                    else:
                        raise RuntimeError('Path crosses pair center: ' + name + '/' + str(layer.layerId))
                    sides.add(dx)
                    moves.extend((node, x, y, dx) for node, x, y in points)
                assert sides == {-75.0, 75.0}, name
                plan.append((name, layer, float(layer.width), moves))
    font.disableUpdateInterface()
    try:
        for name, layer, width, moves in plan:
            for node, x, y, dx in moves:
                node.setPositionFast_(NSMakePoint(x + dx, y))
            layer.setNeedUpdateShapes()
        for layer in parents:
            layer.setNeedUpdateShapes()
            layer.setNeedsAlignment()
            layer.doAlignComponents()
        for name, layer, width, moves in plan:
            assert abs(float(layer.width) - width) < 0.001, name
            for node, x, y, dx in moves:
                assert abs(float(node.position.x) - x - dx) < 0.001, name
                assert abs(float(node.position.y) - y) < 0.001, name
    finally:
        font.enableUpdateInterface()
    print(json.dumps({'glyphs': BASES, 'helper_layers_verified': len(plan),
                      'nodes_verified': sum(len(p[3]) for p in plan),
                      'separation_delta': -150, 'widths_preserved': True}))


if __name__ == '__main__':
    tighten(font)
