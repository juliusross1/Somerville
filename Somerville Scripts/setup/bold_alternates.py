"""Generate independently interpolating bold alternates and owned rvrn blocks.

No layer of an exported output glyph is both Alternate and Intermediate.
Source lanes are split BEFORE rotation, including reverse brackets and combined
Alternate/Intermediate layers. Prepared component special layers participate too.
"""
import hashlib
import json
import re
import uuid
from GlyphsApp import GSGlyph, GSFeature
import designspace_axis_rotation as rotation
from generation_metadata import generation_time, record_generation

OWNER_KEY = 'com.somerville.boldAlternates'
VERSION = 1


def canonical_rules(font, layer):
    raw = rotation.raw_attribute_value(layer, 'axisRules')
    if raw is None:
        return ()
    result = []
    for i, axis in enumerate(font.axes):
        rule = raw.get(rotation.axis_id(axis), {}) if hasattr(raw, 'keys') else (raw[i] if i < len(raw) else {})
        limits = tuple((k, float(rule[k])) for k in ('min', 'max') if k in rule)
        if limits:
            result.append((rotation.axis_tag(axis), limits))
    return tuple(result)


def remap_rules(rules, source_tag, target_tag):
    result = dict(rules)
    if source_tag in result:
        if target_tag in result:
            raise ValueError('Both source and target axes have conditions; cannot rotate them unambiguously')
        result[target_tag] = result.pop(source_tag)
    return tuple(sorted(result.items()))


def label_for_rules(rules, source_tag):
    d = {tag: dict(limits) for tag, limits in rules}
    if len(d) == 1 and 'opsz' in d:
        r = d['opsz']
        return 'smalloptical' if 'min' not in r else 'largeoptical' if 'max' not in r else 'middleoptical'
    if len(d) == 1 and source_tag in d:
        r = d[source_tag]
        return 'heavy' if 'max' not in r else 'light' if 'min' not in r else 'middleweight'
    parts = []
    for tag, limits in sorted(d.items()):
        for bound, value in sorted(limits.items()):
            number = ('%g' % value).replace('-', 'neg').replace('.', 'p')
            parts.append('%s%s%s' % (tag.lower(), bound, number))
    return '.'.join(parts)


def condition_text(rules):
    ranges = []
    for tag, limits in rules:
        d = dict(limits)
        ranges.append(('%g < ' % d['min'] if 'min' in d else '') + tag + (' < %g' % d['max'] if 'max' in d else ''))
    return 'condition ' + ', '.join(ranges) + ';'


def update_feature_code(code, target, entries, old_helpers=()):
    """Replace one owned block; migrate simple legacy rules for these helpers.

    Refuse ambiguous hand-authored uses rather than silently duplicate them.
    A condition with unrelated rules is retained when our old rules are removed.
    """
    begin = '# BEGIN SOMERVILLE BOLD ALTERNATES ' + target
    end = '# END SOMERVILLE BOLD ALTERNATES ' + target
    begin_line = r'^' + re.escape(begin) + r'[ \t]*$'
    end_line = r'^' + re.escape(end) + r'[ \t]*$'
    begins = len(re.findall(begin_line, code, re.M))
    ends = len(re.findall(end_line, code, re.M))
    pattern = r'^' + re.escape(begin) + r'[ \t]*\n.*?^' + re.escape(end) + r'[ \t]*(?:\n|$)'
    if begins != ends or begins > 1:
        raise ValueError('Malformed generated rvrn block for ' + target)
    code = re.sub(pattern, '', code, flags=re.S | re.M)
    owned = set(old_helpers) | {e['name'] for e in entries}
    # Legacy descriptive helpers belong to this target's alternate namespace.
    def remove_rule(match):
        if '#' in code[code.rfind('\n', 0, match.start()) + 1:match.start()]:
            return match.group(0)
        left, right = match.group(1), match.group(2)
        is_helper = lambda n: n in owned or n.startswith(target + '.alt.')
        if (left == target or is_helper(left)) and is_helper(right):
            return ''
        if left == target or left in owned or right in owned:
            raise ValueError('Unmanaged rvrn substitution needs review: ' + match.group(0))
        return match.group(0)
    code = re.sub(r'\bsub\s+([\w.-]+)\s+by\s+([\w.-]+)\s*;', remove_rule, code)
    uncommented = re.sub(r'#[^\n]*', '', code)
    for statement in re.findall(r'\b(?:sub|rsub|pos)\b[^;]*;', uncommented):
        tokens = re.findall(r'[\w.-]+', statement)
        if target in tokens[:-1] or any(n in owned or n.startswith(target + '.alt.') for n in tokens):
            raise ValueError('Complex unmanaged rvrn rule needs review: ' + statement)
    # Remove empty conditions left by migrated statements, retaining other rules.
    code = re.sub(r'\bcondition\s+[^;]*;(?=\s*(?:condition\b|#endif|$))', '', code)
    if not entries:
        return code.rstrip()
    # Native first matching lane wins. Emit low priority first, with explicit
    # mappings from every lower-priority alternate to the higher-priority one.
    lines = [begin, '#ifdef VARIABLE']
    lower = []
    for entry in reversed(entries):
        lines.append(condition_text(entry['rules']))
        for name in [target] + lower:
            lines.append('sub %s by %s;' % (name, entry['name']))
        lower.append(entry['name'])
    lines += ['#endif', end]
    return code.rstrip() + ('\n\n' if code.strip() else '') + '\n'.join(lines) + '\n'


def clear_attribute(layer, key):
    layer.setAttribute_forKey_(None, key)


def expanded_coordinates(font, layer):
    raw = rotation.attribute_value(layer, 'coordinates')
    if not raw:
        return None
    master = next(m for m in font.masters if m.id == layer.associatedMasterId)
    coords = rotation.master_coordinates(font, master)
    if hasattr(raw, 'keys'):
        coords.update({str(k): float(v) for k, v in raw.items()})
    else:
        for axis, value in zip(font.axes, raw):
            if str(value) != '-':
                coords[rotation.axis_id(axis)] = float(value)
    return coords


def make_lane(font, source, rules, temporaries):
    records = [l for l in source.layers if canonical_rules(font, l) == rules and
               (rotation.is_master_layer(l) or rotation.has_coordinates_attribute(l) or
                rotation.raw_attribute_value(l, 'axisRules') is not None)]
    masters = {}
    intermediates = []
    for layer in records:
        coords = expanded_coordinates(font, layer)
        owner = layer.associatedMasterId
        if coords is not None:
            master = next(m for m in font.masters if m.id == owner)
            if rotation.coordinates_match(font, coords, rotation.master_coordinates(font, master)):
                coords = None
        if coords is None:
            if owner in masters:
                raise ValueError('Duplicate lane endpoint for ' + owner)
            masters[owner] = layer
        else:
            intermediates.append((layer, coords))
    missing = [m.name for m in font.masters if m.id not in masters]
    if missing:
        raise ValueError('Incomplete alternate lane %s in %s; missing endpoints: %s' % (rules, source.name, ', '.join(missing)))
    lane = GSGlyph('__tmp_bold_lane_' + uuid.uuid4().hex)
    lane.export = False
    font.glyphs.append(lane)
    temporaries.append(lane)
    for master in font.masters:
        copied = masters[master.id].copy()
        copied.layerId = master.id
        copied.associatedMasterId = master.id
        clear_attribute(copied, 'axisRules')
        clear_attribute(copied, 'coordinates')
        lane.setLayer_forId_(copied, master.id)
    for layer, coords in intermediates:
        copied = layer.copy()
        copied.layerId = str(uuid.uuid4()).upper()
        clear_attribute(copied, 'axisRules')
        rotation.set_layer_attribute(copied, 'coordinates', coords)
        lane.setLayer_forId_(copied, copied.layerId)
    return lane


def replace_layers(destination, staged):
    for layer in list(destination.layers):
        del destination.layers[layer.layerId]
    for layer in staged.layers:
        copied = layer.copy()
        destination.setLayer_forId_(copied, copied.layerId)


def rotate_bold_with_alternates(font, source, destination, source_tag, target_tag,
                                low, high, target_value):
    temporaries = []
    try:
        prepared = rotation.prepared_sampling_source_glyph(font, source)
        temporaries.append(prepared)
        rules_order = []
        master_orders = []
        for master in font.masters:
            order = []
            for layer in prepared.layers:
                rules = canonical_rules(font, layer)
                if rules and layer.associatedMasterId == master.id:
                    if rules not in order:
                        order.append(rules)
                    if rules not in rules_order:
                        rules_order.append(rules)
            master_orders.append(order)
        if any(order != rules_order for order in master_orders):
            raise ValueError('Alternate condition order/coverage differs between masters in ' + source.name)
        old_owned = [g.name for g in font.glyphs if g.userData[OWNER_KEY] and
                     g.userData[OWNER_KEY].get('target') == destination.name]
        labels = [label_for_rules(r, source_tag) for r in rules_order]
        entries = []
        for rules, label in zip(rules_order, labels):
            if labels.count(label) > 1:
                label += '.' + hashlib.sha256(repr(rules).encode()).hexdigest()[:8]
            name = destination.name + '.alt.' + label
            existing = font.glyphs[name]
            if existing is not None and name not in old_owned:
                raise ValueError('Refusing to overwrite unowned alternate glyph ' + name)
            entries.append({'name': name, 'rules': remap_rules(rules, source_tag, target_tag)})
        features = [f for f in font.features if f.name == 'rvrn']
        if len(features) > 1:
            raise ValueError('Multiple rvrn source blocks require consolidation before regeneration')
        feature = features[0] if features else None
        if feature is not None and rotation.safe_call(feature.disabled):
            raise ValueError('rvrn is disabled; enable it before generating conditional bold alternates')
        feature_code = update_feature_code(feature.code if feature else '', destination.name, entries, old_owned)
        staged = []
        totals = {}
        for rules, name in [((), destination.name)] + [(r, e['name']) for r, e in zip(rules_order, entries)]:
            lane = make_lane(font, prepared, rules, temporaries)
            output = GSGlyph('__tmp_bold_output_' + uuid.uuid4().hex)
            output.export = False
            font.glyphs.append(output)
            temporaries.append(output)
            stats = rotation.rotate_glyph_designspace_from_source(font, lane, lane, output,
                         source_tag, target_tag, low, high, target_value,
                         map_source_axis_coordinates_to_target_axis=True)
            if stats['skipped'] or stats['copy_layers_skipped']:
                raise ValueError('Incomplete rotated sampling for ' + name)
            if not output.mastersCompatible:
                raise ValueError('Incompatible generated lane ' + name)
            if any(rotation.has_axis_rules_attribute(l) for l in output.layers):
                raise ValueError('Unexpected Alternate layer in generated ' + name)
            staged.append((name, output))
            for key, value in stats.items():
                totals[key] = totals.get(key, 0) + value
        # Commit only after every lane and the feature update passed preflight.
        for name, output in staged:
            if name == destination.name:
                glyph = destination
            else:
                glyph = font.glyphs[name]
                if glyph is None:
                    glyph = GSGlyph(name)
                    font.glyphs.append(glyph)
                glyph.unicode = None
                glyph.export = True
                glyph.color = 1  # Glyphs orange
                glyph.tags = list(dict.fromkeys(
                    [tag for tag in (glyph.tags or []) if str(tag).lower() != 'generated']
                    + ['generated']))
                entry = next(e for e in entries if e['name'] == name)
                glyph.userData[OWNER_KEY] = {'target': destination.name, 'version': VERSION,
                                            'rules': json.dumps(entry['rules'])}
            replace_layers(glyph, output)
        if entries or feature is not None:
            if feature is None:
                feature = GSFeature('rvrn')
                font.features.append(feature)
            feature.automatic = False
            feature.code = feature_code
        # Retire unused generated helpers only if no outside font data references them.
        stale = set(old_owned) - {e['name'] for e in entries}
        for name in stale:
            pattern = re.compile(r'(?<![\w.-])' + re.escape(name) + r'(?![\w.-])')
            codes = [f.code or '' for f in list(font.features) + list(font.featurePrefixes) + list(font.classes)]
            used = any(pattern.search(code) for code in codes) or any(
                getattr(c, 'componentName', None) == name for g in font.glyphs
                for layer in g.layers for c in layer.components)
            if used:
                print('Retained referenced obsolete bold helper: ' + name)
            else:
                del font.glyphs[name]
        totals['modified'] = 1
        totals['alternate_glyphs'] = len(entries)
        timestamp = generation_time()
        for name, output in staged:
            record_generation(font.glyphs[name], 'create_bold_letters.py', timestamp)
        print('Generated alternate glyphs: ' + ', '.join(e['name'] for e in entries))
        return totals
    finally:
        for glyph in reversed(temporaries):
            rotation.remove_temp_glyph(font, glyph)
