"""Split native and owned bold alternates before optical-to-script rotation.

rvrn covers direct named script glyphs. Conditional ssty lookups cover normal
text shaping, where rvrn has already run before ssty introduces script glyphs.
"""
import json
import re
import uuid
from GlyphsApp import GSGlyph, GSFeature
import bold_alternates as bold
import designspace_axis_rotation as rotation
from generation_metadata import generation_time, record_generation

OWNER_KEY = 'com.somerville.sstyAlternates'


def owned_bold_lanes(font, source):
    """Recover priority from the managed block, not glyph collection order."""
    helpers = {g.name: g for g in font.glyphs if g.userData[bold.OWNER_KEY]
               and g.userData[bold.OWNER_KEY].get('target') == source.name}
    if not helpers:
        return []
    features = [f for f in font.features if f.name == 'rvrn']
    if len(features) != 1:
        raise ValueError('Expected one rvrn block for bold source ' + source.name)
    pattern = (r'^# BEGIN SOMERVILLE BOLD ALTERNATES ' + re.escape(source.name)
               + r'\s*\n(.*?)^# END SOMERVILLE BOLD ALTERNATES ' + re.escape(source.name) + r'\s*$')
    match = re.search(pattern, features[0].code, re.M | re.S)
    if not match:
        raise ValueError('Missing managed bold rvrn block for ' + source.name)
    names = re.findall(r'\bsub ' + re.escape(source.name) + r' by ([\w.-]+);', match[1])
    if set(names) != set(helpers) or len(names) != len(set(names)):
        raise ValueError('Bold helper metadata/rvrn mismatch for ' + source.name)
    result = []
    for name in reversed(names):
        helper = helpers[name]
        rules = tuple((tag, tuple((k, float(v)) for k, v in limits))
                      for tag, limits in json.loads(helper.userData[bold.OWNER_KEY]['rules']))
        result.append((rules, helper, name.split(source.name + '.alt.', 1)[1]))
    return result


def replace_block(code, marker, body):
    begin, end = '# BEGIN ' + marker, '# END ' + marker
    if code.count(begin) != code.count(end) or code.count(begin) > 1:
        raise ValueError('Malformed managed block: ' + marker)
    code = re.sub(r'^' + re.escape(begin) + r'\s*\n.*?^' + re.escape(end) + r'[ \t]*(?:\n|$)', '', code, flags=re.M | re.S)
    if not body:
        return code.rstrip()
    return code.rstrip() + ('\n\n' if code.strip() else '') + begin + '\n' + body + '\n' + end + '\n'


def ssty_code(code, source, target, entries, source_helpers, available):
    """Apply script-axis switches AFTER base ssty alternate selection."""
    lines = []
    # rvrn-selected bold helpers must also enter the ordinary ssty lookup.
    pair = [source + '.ssty1', source + '.ssty2']
    if source_helpers and all(n in available for n in pair):
        lookup = 'SSTY_INPUT_' + re.sub(r'\W', '_', target)
        lines += ['#ifdef VARIABLE', 'lookup ' + lookup + ' {']
        lines += ['sub %s from [%s];' % (name, ' '.join(pair))
                  for name in [source] + list(source_helpers)]
        lines += ['} ' + lookup + ';', '#endif']
    lower = []
    if entries:
        lines += ['#ifdef VARIABLE']
        for entry in reversed(entries):
            lines.append(bold.condition_text(entry['rules']))
            lookup = 'SSTY_SWITCH_' + re.sub(r'\W', '_', entry['name'])
            lines.append('lookup ' + lookup + ' {')
            lines += ['sub %s by %s;' % (name, entry['name']) for name in [target] + lower]
            lines.append('} ' + lookup + ';')
            lower.append(entry['name'])
        lines.append('#endif')
    return replace_block(code, 'SOMERVILLE SSTY ALTERNATES ' + target, '\n'.join(lines))


def rotate_ssty_with_alternates(font, source, destination, source_tag, target_tag,
                                low, high, target_value, **rotation_options):
    temporaries = []
    try:
        prepared = rotation.prepared_sampling_source_glyph(font, source)
        temporaries.append(prepared)
        orders = []
        for master in font.masters:
            order = []
            for layer in prepared.layers:
                rule = bold.canonical_rules(font, layer)
                if rule and layer.associatedMasterId == master.id and rule not in order:
                    order.append(rule)
            orders.append(order)
        if any(order != orders[0] for order in orders):
            raise ValueError('Alternate coverage/order differs between masters in ' + source.name)
        native = orders[0]
        inherited = owned_bold_lanes(font, source)
        if native and inherited:
            raise ValueError('Mixed native and owned bold alternates need explicit priority in ' + source.name)
        lanes = [((), prepared, ())]
        for rule in native:
            lanes.append((rule, prepared, rule))
        for rule, helper, label in inherited:
            copy = rotation.prepared_sampling_source_glyph(font, helper)
            temporaries.append(copy)
            lanes.append((rule, copy, ()))
        labels = ([bold.label_for_rules(r, 'wght') for r in native]
                  if native else [label for _, _, label in inherited])
        if len(labels) != len(set(labels)):
            raise ValueError('Ambiguous SSTY helper labels for ' + destination.name)
        old_owned = [g.name for g in font.glyphs if g.userData[OWNER_KEY]
                     and g.userData[OWNER_KEY].get('target') == destination.name]
        entries = [{'name': destination.name + '.alt.' + label,
                    'rules': bold.remap_rules(rule, source_tag, target_tag)}
                   for (rule, _, _), label in zip(lanes[1:], labels)]
        for entry in entries:
            if font.glyphs[entry['name']] is not None and entry['name'] not in old_owned:
                raise ValueError('Refusing to overwrite unowned glyph ' + entry['name'])
        features = [f for f in font.features if f.name == 'rvrn']
        if len(features) > 1: raise ValueError('Multiple rvrn blocks')
        feature = features[0] if features else None
        if feature is not None and rotation.safe_call(feature.disabled):
            raise ValueError('rvrn is disabled')
        code = bold.update_feature_code(feature.code if feature else '', destination.name, entries, old_owned)
        sstys = [f for f in font.features if f.name == 'ssty']
        if len(sstys) != 1 or rotation.safe_call(sstys[0].disabled):
            raise ValueError('Expected one enabled ssty feature')
        ssty = sstys[0]
        available = {g.name for g in font.glyphs}
        # Glyphs materializes native Alternate layers as .varAltNN glyphs at
        # variable export. Both native and explicitly generated rvrn outputs
        # need an ssty input rule. The script-axis conditions choose the final
        # outline, independently of which text-size shape entered ssty.
        source_helpers = ([h.name for _, h, _ in inherited] if inherited else
                          [source.name + '.varAlt%02d' % (i + 1) for i in range(len(native))])
        script_code = ssty_code(ssty.code or '', source.name, destination.name, entries,
                                source_helpers, available)
        staged = []
        totals = {}
        for (_, prepared_source, lane_rule), name in zip(lanes, [destination.name] + [e['name'] for e in entries]):
            lane = bold.make_lane(font, prepared_source, lane_rule, temporaries)
            output = GSGlyph('__tmp_ssty_output_' + uuid.uuid4().hex)
            output.export = False
            font.glyphs.append(output); temporaries.append(output)
            stats = rotation.rotate_glyph_designspace_from_source(font, lane, lane, output,
                     source_tag, target_tag, low, high, target_value,
                     map_source_axis_coordinates_to_target_axis=True, **rotation_options)
            if stats['skipped'] or stats['copy_layers_skipped'] or not output.mastersCompatible:
                raise ValueError('Incomplete or incompatible SSTY lane ' + name)
            if any(rotation.has_axis_rules_attribute(l) for l in output.layers):
                raise ValueError('Unexpected Alternate layer in ' + name)
            staged.append((name, output))
            for key, value in stats.items(): totals[key] = totals.get(key, 0) + value
        timestamp = generation_time()
        for name, output in staged:
            glyph = destination if name == destination.name else font.glyphs[name]
            if glyph is None:
                glyph = GSGlyph(name); font.glyphs.append(glyph)
            if name != destination.name:
                glyph.unicode = None; glyph.export = True; glyph.color = 1
                glyph.tags = list(dict.fromkeys([t for t in (glyph.tags or []) if str(t).lower() != 'generated'] + ['generated']))
                entry = next(e for e in entries if e['name'] == name)
                glyph.userData[OWNER_KEY] = {'target': destination.name, 'version': 1, 'rules': json.dumps(entry['rules'])}
            bold.replace_layers(glyph, output)
            record_generation(glyph, 'create_ssty_glyphs.py', timestamp)
        if entries or feature is not None:
            if feature is None:
                feature = GSFeature('rvrn'); font.features.append(feature)
            feature.automatic = False; feature.code = code
        if entries or inherited or 'SOMERVILLE SSTY ALTERNATES ' + destination.name in (ssty.code or ''):
            ssty.automatic = False; ssty.code = script_code
        # Keep stale helpers if external features/components still reference them.
        for name in set(old_owned) - {e['name'] for e in entries}:
            pattern = re.compile(r'(?<![\w.-])' + re.escape(name) + r'(?![\w.-])')
            used = any(pattern.search(f.code or '') for f in list(font.features) + list(font.featurePrefixes) + list(font.classes)) or any(
                c.componentName == name for g in font.glyphs for l in g.layers for c in l.components)
            if not used: del font.glyphs[name]
            else: print('Retained referenced obsolete SSTY helper: ' + name)
        totals['modified'] = 1; totals['alternate_glyphs'] = len(entries)
        print('Generated SSTY helpers: ' + ', '.join(e['name'] for e in entries))
        return totals
    finally:
        for glyph in reversed(temporaries): rotation.remove_temp_glyph(font, glyph)
