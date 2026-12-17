# -*- coding: utf-8 -*-

"""Shared helpers for plist-driven Glyphs recipe scripts."""

import math
import os
import plistlib
import re
import uuid
from contextlib import contextmanager, nullcontext
from decimal import Decimal
from fnmatch import fnmatchcase

from GlyphsApp import (
    Glyphs,
    GSGlyph,
    GSAnchor,
    GSComponent,
    GSGlyphReference,
    GSSmartComponentAxis,
    GSAxis,
)
from AppKit import NSMakePoint, NSPoint
from Foundation import NSMutableDictionary


SCRIPT_VERSION = "2026-10-31 component-baseline-variant-alignment"
DEFAULT_RECIPE_FILE = "triple_integral_recipe.plist"
VERBOSE = True
VARIABLE_PATTERN = re.compile(r"\$\{([^}]+)\}")
WHOLE_VARIABLE_PATTERN = re.compile(r"^\$\{([^}]+)\}$")
SMART_MASTER_SELECTION_VALUE = 1
SMART_HIGH_SELECTION_VALUE = 2
MATH_PLUGIN_VARIANTS_USER_DATA_KEY = "com.nagwa.MATHPlugin.variants"
MATH_PLUGIN_CONSTANTS_PARAMETER = "com.nagwa.MATHPlugin.constants"
MATH_PLUGIN_VARIANT_KEYS = dict(
    height="vVariants",
    width="hVariants",
)
GLYPHS_COLOR_INDEXES = dict(
    red=0,
    orange=1,
    brown=2,
    yellow=3,
    lightgreen=4,
    darkgreen=5,
    lightblue=6,
    darkblue=7,
    purple=8,
    magenta=9,
    pink=9,
    lightgray=10,
    darkgray=11,
    none=None,
)


class RecipeStopped(Exception):
    pass


class MasterScopedValue(object):
    """A recipe constant resolved against a layer's associated master."""

    NO_DEFAULT = object()

    def __init__(self, name, default=NO_DEFAULT, groups=None, master_overrides=None):
        self.name = str(name)
        self.default = default
        self.groups = list(groups or [])
        self.master_overrides = dict(master_overrides or {})

    def resolve(self, master):
        if master is None:
            raise RuntimeError(
                "Cannot resolve per-master constant %s without an associated master."
                % self.name
            )
        value = self.default
        source = "all masters"
        master_name = str(safe_call(getattr(master, "name", None), "") or "")
        master_id = str(safe_call(getattr(master, "id", None), "") or "")
        for group in self.groups:
            pattern = str(group.get("match", ""))
            group_constants = group.get("constants", {})
            if (
                pattern
                and fnmatchcase(master_name.lower(), pattern.lower())
                and self.name in group_constants
            ):
                value = group_constants[self.name]
                source = "group %s" % pattern
        for key in (master_name, master_id):
            constants = self.master_overrides.get(key)
            if constants and self.name in constants:
                value = constants[self.name]
                source = "master %s" % key
        if value is self.NO_DEFAULT:
            raise RuntimeError(
                "No value for constant %s matches master %s."
                % (self.name, master_name or master_id)
            )
        return value, source


def script_directory():
    try:
        return os.path.dirname(os.path.abspath(__file__))
    except Exception:
        return os.getcwd()


def recipe_path(file_name):
    if os.path.isabs(file_name):
        return file_name
    return os.path.join(script_directory(), file_name)


def log(message, verbose=True):
    if verbose:
        print(message)


def print_warning(message):
    print("WARNING: %s" % message)


def safe_call(value, default=None):
    if callable(value):
        try:
            return value()
        except Exception:
            return default
    return value


def clean_number(value):
    value = float(value)
    if value.is_integer():
        return int(value)
    return value


def format_xy(xy):
    if xy is None:
        return "none"
    return "(%.3f, %.3f)" % (xy[0], xy[1])


def numeric_value(value):
    try:
        return float(value)
    except Exception:
        return None


def number_list(values):
    if values is None:
        return None
    if isinstance(values, str):
        values = [item.strip() for item in values.split(",")]
    result = []
    for value in values:
        number = numeric_value(value)
        if number is None:
            continue
        result.append(clean_number(number))
    return result


def unique_strings(values):
    seen = set()
    result = []
    for value in values or []:
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def color_value(value):
    if value is None:
        return None
    if isinstance(value, str):
        cleaned = value.strip().lower().replace(" ", "").replace("_", "").replace("-", "")
        if not cleaned:
            return None
        if cleaned in GLYPHS_COLOR_INDEXES:
            return GLYPHS_COLOR_INDEXES[cleaned]
    try:
        return int(value)
    except Exception:
        return value


def boolean_value(value):
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def set_glyph_color(glyph, color=None):
    color = color_value(color)
    if color is None:
        return False
    if not isinstance(color, int):
        raise RuntimeError("Invalid glyph label color %r; check recipe parameter expansion." % (color,))
    try:
        glyph.color = color
        return True
    except Exception:
        pass
    # setColor_ expects NSColor, not an index/string. It can accept a bridged
    # string without complaint and leave a glyph that crashes during saving.
    method = getattr(glyph, "setColorIndex_", None)
    if method is not None:
        try:
            method(color)
            return True
        except Exception:
            pass
    return False


def layer_name(layer):
    return str(safe_call(getattr(layer, "name", ""), "") or "")


def layer_id(layer):
    value = safe_call(getattr(layer, "layerId", None))
    return str(value) if value is not None else None


def layer_width(layer):
    value = safe_call(getattr(layer, "width", None))
    try:
        return float(value)
    except Exception:
        return None


def is_master_layer(layer):
    return bool(safe_call(getattr(layer, "isMasterLayer", False), False))


def associated_master_id(layer):
    value = safe_call(getattr(layer, "associatedMasterId", None))
    return str(value) if value is not None else None


def master_for_layer(font, layer):
    layer_id_value = layer_id(layer)
    if layer_id_value:
        try:
            master = font.masters[layer_id_value]
            if master is not None:
                return master
        except Exception:
            pass

    associated_master_id_value = associated_master_id(layer)
    if associated_master_id_value:
        try:
            master = font.masters[associated_master_id_value]
            if master is not None:
                return master
        except Exception:
            pass

    return safe_call(getattr(font, "selectedFontMaster", None))


def resolve_master_value(value, font, layer):
    """Resolve deferred constants recursively for the layer's master."""
    if isinstance(value, MasterScopedValue):
        resolved, _source = value.resolve(master_for_layer(font, layer))
        return resolved
    if isinstance(value, dict):
        resolved = {
            key: resolve_master_value(item, font, layer)
            for key, item in value.items()
        }
        operation = resolved.get("operation")
        if operation is not None:
            operands = resolved.get("values")
            if not isinstance(operands, list) or not operands:
                raise RuntimeError(
                    "Recipe calculation %s requires a non-empty values array."
                    % operation
                )
            numbers = [clean_number(item) for item in operands]
            if str(operation).lower() == "subtract":
                result = numbers[0]
                for number in numbers[1:]:
                    result -= number
                return clean_number(result)
            raise RuntimeError("Unknown recipe calculation: %s" % operation)
        return resolved
    if isinstance(value, list):
        return [resolve_master_value(item, font, layer) for item in value]
    if isinstance(value, tuple):
        return tuple(resolve_master_value(item, font, layer) for item in value)
    return value


def custom_parameter_value(owner, parameter_name):
    parameters = getattr(owner, "customParameters", None)
    if not parameters:
        return None

    try:
        value = parameters[parameter_name]
        if value is not None:
            return value
    except Exception:
        pass

    for parameter in parameters:
        name = safe_call(getattr(parameter, "name", None))
        if name == parameter_name:
            return safe_call(getattr(parameter, "value", None))
    return None


def user_data_value(owner, key):
    user_data = getattr(owner, "userData", None)
    if not user_data:
        return None

    try:
        value = user_data[key]
        if value is not None:
            return value
    except Exception:
        pass

    for method_name in ("objectForKey_", "valueForKey_"):
        method = getattr(user_data, method_name, None)
        if method is None:
            continue
        try:
            value = method(key)
        except Exception:
            continue
        if value is not None:
            return value
    return None


def math_constant_value(font, master, constant_name):
    for owner in (master, font):
        if owner is None:
            continue
        for constants in (
            custom_parameter_value(owner, MATH_PLUGIN_CONSTANTS_PARAMETER),
            user_data_value(owner, MATH_PLUGIN_CONSTANTS_PARAMETER),
        ):
            try:
                if constants and constant_name in constants:
                    return constants[constant_name]
            except Exception:
                pass

            for method_name in ("objectForKey_", "valueForKey_"):
                method = getattr(constants, method_name, None)
                if method is None:
                    continue
                try:
                    value = method(constant_name)
                except Exception:
                    continue
                if value is not None:
                    return value
    return None


def metric_value(master, attribute_name, fallback=0):
    value = safe_call(getattr(master, attribute_name, None)) if master is not None else None
    if value is None:
        return fallback
    return value


def math_axis_for_layer(font, layer):
    master = master_for_layer(font, layer)
    axis_height = math_constant_value(font, master, "AxisHeight")
    if axis_height is None:
        axis_height = metric_value(master, "xHeight", 0)
    try:
        return float(axis_height)
    except Exception:
        return 0.0


def descender_for_layer(font, layer):
    master = master_for_layer(font, layer)
    try:
        return float(metric_value(master, "descender", 0))
    except Exception:
        return 0.0


def glyph_for_name(font, glyph_name):
    try:
        return font.glyphs[glyph_name]
    except Exception:
        return None


def remove_layer(glyph, layer):
    for method_name in ("remove_", "removeObject_", "removeObject", "removeLayer_"):
        method = getattr(glyph.layers, method_name, None)
        if method is None:
            continue
        try:
            method(layer)
            return True
        except Exception:
            pass

    current_layer_id = layer_id(layer)
    if current_layer_id is not None:
        try:
            del glyph.layers[current_layer_id]
            return True
        except Exception:
            pass
    return False


def clear_proxy(proxy):
    if proxy is None:
        return False
    try:
        proxy.clear()
        return True
    except Exception:
        pass
    changed = False
    while True:
        try:
            if not len(proxy):
                return changed
        except Exception:
            return changed
        try:
            proxy.remove(proxy[-1])
            changed = True
            continue
        except Exception:
            pass
        try:
            del proxy[-1]
            changed = True
            continue
        except Exception:
            return changed


def proxy_has_items(proxy):
    if proxy is None:
        return False
    try:
        return len(proxy) > 0
    except Exception:
        pass
    try:
        for _item in proxy:
            return True
    except Exception:
        pass
    return False


def layer_has_paths_components_or_anchors(layer):
    for proxy_name in ("paths", "components", "anchors"):
        if proxy_has_items(getattr(layer, proxy_name, None)):
            return True

    for shape in safe_call(getattr(layer, "shapes", None), []) or []:
        try:
            if shape.__class__.__name__ in ("GSPath", "GSComponent"):
                return True
        except Exception:
            return True
    return False


def glyph_is_empty(glyph):
    if glyph is None:
        return True
    for layer in glyph.layers:
        if layer_has_paths_components_or_anchors(layer):
            return False
    return True


def clear_glyph(glyph):
    for layer in reversed(list(glyph.layers)):
        if is_master_layer(layer):
            continue
        remove_layer(glyph, layer)

    for layer in glyph.layers:
        for proxy_name in ("shapes", "components", "paths", "anchors", "hints"):
            clear_proxy(getattr(layer, proxy_name, None))

    # Glyphs 4 renamed GSGlyph.smartComponentAxes to GSGlyph.axes. Accessing
    # the old property still works, but emits a deprecation warning even for
    # recipes that do not create smart components.
    try:
        glyph.axes = []
    except (AttributeError, TypeError):
        try:
            glyph.smartComponentAxes = []
        except Exception:
            pass

    for attribute_name in ("stems",):
        try:
            setattr(glyph, attribute_name, [])
        except Exception:
            pass

    try:
        if MATH_PLUGIN_VARIANTS_USER_DATA_KEY in glyph.userData:
            del glyph.userData[MATH_PLUGIN_VARIANTS_USER_DATA_KEY]
    except Exception:
        pass


def make_component(component_name):
    for value in (component_name,):
        try:
            return GSComponent(value)
        except Exception:
            pass
    component = GSComponent()
    try:
        component.componentName = component_name
    except Exception:
        try:
            component.name = component_name
        except Exception:
            pass
    return component


def layer_components(layer):
    try:
        return [
            shape for shape in layer.shapes
            if shape.__class__.__name__ == "GSComponent"
        ]
    except (AttributeError, TypeError):
        pass
    try:
        return list(layer.components)
    except Exception:
        return []


def matching_layer(source_glyph, target_layer):
    target_layer_id = layer_id(target_layer)
    if target_layer_id is not None:
        try:
            source_layer = source_glyph.layers[target_layer_id]
            if source_layer is not None:
                return source_layer
        except Exception:
            pass

    target_name = layer_name(target_layer)
    target_master_id = associated_master_id(target_layer)
    for source_layer in source_glyph.layers:
        if layer_name(source_layer) != target_name:
            continue
        if associated_master_id(source_layer) == target_master_id:
            return source_layer
    for source_layer in source_glyph.layers:
        if layer_name(source_layer) == target_name:
            return source_layer
    return None


def set_layer_metric(layer, attribute_name, value):
    if value is None:
        return False
    try:
        setattr(layer, attribute_name, value)
        return True
    except Exception:
        pass
    method = getattr(layer, "set%s_" % attribute_name, None)
    if method is not None:
        try:
            method(value)
            return True
        except Exception:
            pass
    return False


def set_layer_metrics_key(layer, attribute_name, key_value):
    try:
        setattr(layer, attribute_name, key_value)
        return True
    except Exception:
        pass
    method = getattr(layer, "set%s_" % attribute_name, None)
    if method is not None:
        try:
            method(key_value)
            return True
        except Exception:
            pass
    return False


def copy_layer_metrics(source_layer, target_layer, source_glyph_name=None):
    changed = 0
    width = layer_width(source_layer)
    if width is not None and set_layer_metric(target_layer, "width", width):
        changed += 1

    if source_glyph_name:
        key_value = "=%s" % source_glyph_name
        for attribute_name in ("leftMetricsKey", "rightMetricsKey"):
            if set_layer_metrics_key(target_layer, attribute_name, key_value):
                changed += 1
    else:
        for attribute_name in ("leftMetricsKey", "rightMetricsKey", "widthMetricsKey"):
            try:
                setattr(target_layer, attribute_name, getattr(source_layer, attribute_name))
            except Exception:
                pass

    width_key = safe_call(getattr(source_layer, "widthMetricsKey", None))
    if width_key and set_layer_metrics_key(target_layer, "widthMetricsKey", width_key):
        changed += 1

    return changed


def append_component_to_layer(layer, component_name):
    component = make_component(component_name)
    # Glyphs 4 stores components in the general shapes collection.
    try:
        layer.shapes.append(component)
        return True
    except (AttributeError, TypeError):
        pass
    try:
        layer.components.append(component)
        return True
    except Exception:
        pass
    try:
        components = list(layer.components or [])
        components.append(component)
        layer.components = components
        return True
    except Exception:
        return False


def component_name(component):
    for attribute_name in ("componentName", "name"):
        value = safe_call(getattr(component, attribute_name, None))
        if value:
            return str(value)

    for attribute_name in ("component", "glyph"):
        glyph = safe_call(getattr(component, attribute_name, None))
        if glyph is not None:
            value = safe_call(getattr(glyph, "name", None))
            if value:
                return str(value)
    return None


def transform_values(component):
    transform = safe_call(getattr(component, "transform", None))
    if transform is not None:
        try:
            return (
                float(transform.m11),
                float(transform.m12),
                float(transform.m21),
                float(transform.m22),
                float(transform.tX),
                float(transform.tY),
            )
        except Exception:
            pass
        try:
            values = list(transform)
            if len(values) >= 6:
                return tuple(float(value) for value in values[:6])
        except Exception:
            pass
    return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def disable_component_alignment(component):
    method = getattr(component, "setDisableAlignment_", None)
    if method is not None:
        try:
            method(True)
            return True
        except Exception:
            pass

    try:
        component.automaticAlignment = False
        return True
    except Exception:
        pass

    try:
        component.disableAlignment = True
        return True
    except Exception:
        pass

    try:
        component.alignment = -1
        return True
    except Exception:
        return False


def enable_component_alignment(component):
    method = getattr(component, "setDisableAlignment_", None)
    if method is not None:
        try:
            method(False)
            return True
        except Exception:
            pass

    try:
        component.automaticAlignment = True
        return True
    except Exception:
        pass

    try:
        component.disableAlignment = False
        return True
    except Exception:
        pass

    try:
        component.alignment = 1
        return True
    except Exception:
        return False


def set_component_transform(component, values):
    for method_name in ("setTransform_",):
        method = getattr(component, method_name, None)
        if method is None:
            continue
        try:
            method(values)
            return True
        except Exception:
            pass
    try:
        component.transform = values
        return True
    except Exception:
        return False


def set_component_scale(component, x_scale, y_scale):
    x_scale = clean_number(x_scale)
    y_scale = clean_number(y_scale)
    setter = getattr(component, "setScale_", None)
    for value in ((x_scale, y_scale),):
        if setter is not None:
            try:
                setter(value)
                return True
            except Exception:
                pass
        try:
            component.scale = value
            return True
        except Exception:
            pass

    a, b, c, d, tx, ty = transform_values(component)
    return set_component_transform(component, (float(x_scale), b, c, float(y_scale), tx, ty))


def component_vertical_scale(component):
    scale = safe_call(getattr(component, "scale", None))
    if scale is not None:
        try:
            return float(scale.y)
        except Exception:
            pass
        try:
            values = list(scale)
            if len(values) >= 2:
                return float(values[1])
        except Exception:
            pass
    return float(transform_values(component)[3])


def bounds_y_values(obj):
    bounds = safe_call(getattr(obj, "bounds", None))
    if bounds is None:
        return None, None, None
    try:
        min_y = float(bounds.origin.y)
        height = float(bounds.size.height)
        return min_y, min_y + height, min_y + (height / 2.0)
    except Exception:
        pass
    try:
        origin = bounds[0]
        size = bounds[1]
        min_y = float(origin[1])
        height = float(size[1])
        return min_y, min_y + height, min_y + (height / 2.0)
    except Exception:
        return None, None, None


def bounds_x_values(obj):
    bounds = safe_call(getattr(obj, "bounds", None))
    if bounds is None:
        return None, None, None
    try:
        min_x = float(bounds.origin.x)
        width = float(bounds.size.width)
        return min_x, min_x + width, min_x + (width / 2.0)
    except Exception:
        pass
    try:
        origin = bounds[0]
        size = bounds[1]
        min_x = float(origin[0])
        width = float(size[0])
        return min_x, min_x + width, min_x + (width / 2.0)
    except Exception:
        return None, None, None


def translate_component_x(component, dx):
    if abs(float(dx)) <= 0.000001:
        return True
    position = safe_call(getattr(component, "position", None))
    if position is not None:
        try:
            position.x = float(position.x) + float(dx)
            component.position = position
            return True
        except Exception:
            pass

    a, b, c, d, tx, ty = transform_values(component)
    if set_component_transform(component, (a, b, c, d, tx + float(dx), ty)):
        return True
    return False


def translate_component_y(component, dy):
    if abs(float(dy)) <= 0.000001:
        return True
    a, b, c, d, tx, ty = transform_values(component)
    if set_component_transform(component, (a, b, c, d, tx, ty + float(dy))):
        return True

    position = safe_call(getattr(component, "position", None))
    if position is not None:
        try:
            position.y = float(position.y) + float(dy)
            component.position = position
            return True
        except Exception:
            pass
    return False


def flip_component_across_horizontal_center(component, original_bounds=None):
    old_min_y, old_max_y, center_y = (
        bounds_y_values(component) if original_bounds is None else original_bounds
    )
    if center_y is None:
        return False
    a, b, c, d, tx, ty = transform_values(component)
    if not set_component_transform(component, (a, -b, c, -d, tx, (2.0 * center_y) - ty)):
        return False

    new_min_y, new_max_y, new_center_y = bounds_y_values(component)
    if old_min_y is None or new_min_y is None:
        return True
    return translate_component_y(component, old_min_y - new_min_y)


def flip_component_across_horizontal_line(component, y_value):
    a, b, c, d, tx, ty = transform_values(component)
    return set_component_transform(component, (a, -b, c, -d, tx, (2.0 * float(y_value)) - ty))


def flip_component_across_vertical_center(component):
    old_min_x, old_max_x, center_x = bounds_x_values(component)
    if center_x is None:
        return False
    a, b, c, d, tx, ty = transform_values(component)
    if not set_component_transform(component, (-a, b, -c, d, (2.0 * center_x) - tx, ty)):
        return False

    new_min_x, new_max_x, new_center_x = bounds_x_values(component)
    if old_min_x is None or new_min_x is None:
        return True
    return translate_component_x(component, old_min_x - new_min_x)


def set_component_rotation(component, degrees):
    degrees = clean_number(degrees)
    method = getattr(component, "setRotation_", None)
    if method is not None:
        try:
            method(degrees)
            return True
        except Exception:
            pass
    try:
        component.rotation = degrees
        return True
    except Exception:
        return False


def set_component_rotation_preserving_bbox_center(component, degrees):
    _min_x, _max_x, old_center_x = bounds_x_values(component)
    _min_y, _max_y, old_center_y = bounds_y_values(component)
    if old_center_x is None or old_center_y is None:
        return False
    if not set_component_rotation(component, degrees):
        return False

    _min_x, _max_x, new_center_x = bounds_x_values(component)
    _min_y, _max_y, new_center_y = bounds_y_values(component)
    if new_center_x is None or new_center_y is None:
        return True
    moved_x = translate_component_x(component, old_center_x - new_center_x)
    moved_y = translate_component_y(component, old_center_y - new_center_y)
    return moved_x and moved_y


def component_glyph(font, component):
    for attribute_name in ("component", "glyph"):
        glyph = safe_call(getattr(component, attribute_name, None))
        if glyph is not None and safe_call(getattr(glyph, "name", None)):
            return glyph

    name = component_name(component)
    if name is None:
        return None
    return glyph_for_name(font, name)


def point_xy(point):
    if point is None:
        return None
    x_value = safe_call(getattr(point, "x", None))
    y_value = safe_call(getattr(point, "y", None))
    if x_value is None or y_value is None:
        try:
            values = list(point)
            x_value = values[0]
            y_value = values[1]
        except Exception:
            return None
    try:
        return float(x_value), float(y_value)
    except Exception:
        return None


def anchor_xy(anchor):
    if anchor is None:
        return None
    position = safe_call(getattr(anchor, "position", None))
    xy = point_xy(position)
    if xy is not None:
        return xy
    return point_xy(anchor)


def anchor_name(anchor):
    value = safe_call(getattr(anchor, "name", None))
    return str(value) if value is not None else None


def layer_anchor(layer, names):
    anchors = safe_call(getattr(layer, "anchors", None))
    if anchors is None:
        return None

    for name in names:
        try:
            anchor = anchors[name]
            if anchor is not None:
                return anchor
        except Exception:
            pass

    try:
        anchor_list = list(anchors)
    except Exception:
        return None
    wanted = set(names)
    for anchor in anchor_list:
        if anchor_name(anchor) in wanted:
            return anchor
    return None


def layer_anchor_list(layer):
    anchors = safe_call(getattr(layer, "anchors", None))
    if anchors is None:
        return []
    try:
        return list(anchors)
    except Exception:
        return []


def transformed_anchor_records(component, records):
    result = []
    for name, xy in records:
        result.append((name, transformed_point(component, xy)))
    return result


def effective_layer_anchor_records(font, layer, reference_layer=None, visited=None):
    if visited is None:
        visited = set()

    parent = safe_call(getattr(layer, "parent", None))
    parent_name = safe_call(getattr(parent, "name", None)) if parent is not None else None
    current_key = (str(parent_name or ""), str(layer_id(layer) or id(layer)))
    if current_key in visited:
        return []
    visited.add(current_key)

    records = []
    for anchor in layer_anchor_list(layer):
        name = anchor_name(anchor)
        xy = anchor_xy(anchor)
        if name and xy is not None:
            records.append((name, xy))

    for component in layer_components(layer):
        glyph = component_glyph(font, component)
        if glyph is None:
            continue
        component_layer = matching_layer(glyph, reference_layer or layer)
        if component_layer is None:
            continue
        component_records = effective_layer_anchor_records(
            font,
            component_layer,
            reference_layer or layer,
            set(visited),
        )
        records.extend(transformed_anchor_records(component, component_records))
    return records


def effective_layer_anchor_xy(font, layer, names):
    wanted = set(names or [])
    for name, xy in effective_layer_anchor_records(font, layer):
        if name in wanted:
            return xy
    return None


def component_bounds_center_xy(component):
    _min_x, _max_x, center_x = bounds_x_values(component)
    _min_y, _max_y, center_y = bounds_y_values(component)
    if center_x is None or center_y is None:
        return None
    return center_x, center_y


def effective_component_anchor_xy(
    font,
    layer,
    component_names,
    anchor_names,
    component_index=None,
    use_bounds_center=False,
):
    components = layer_components(layer)
    if component_index is not None:
        try:
            component = components[int(component_index)]
        except Exception:
            return None
        if boolean_value(use_bounds_center):
            return component_bounds_center_xy(component)
        source_layer = component_source_layer(font, component, layer)
        if source_layer is None:
            return None
        anchor = layer_anchor(source_layer, anchor_names)
        local_xy = anchor_xy(anchor)
        if local_xy is not None:
            return transformed_point(component, local_xy)
        return None

    if isinstance(component_names, str):
        component_names = [component_names]
    wanted_components = set(component_names or [])
    if not wanted_components:
        if boolean_value(use_bounds_center):
            return component_bounds_center_xy(layer)
        return effective_layer_anchor_xy(font, layer, anchor_names)

    for component in components:
        if component_name(component) not in wanted_components:
            continue
        if boolean_value(use_bounds_center):
            return component_bounds_center_xy(component)
        source_layer = component_source_layer(font, component, layer)
        if source_layer is None:
            continue
        anchor = layer_anchor(source_layer, anchor_names)
        local_xy = anchor_xy(anchor)
        if local_xy is not None:
            return transformed_point(component, local_xy)
    return None


def make_point(x_value, y_value):
    x_value = float(x_value)
    y_value = float(y_value)
    try:
        return NSMakePoint(x_value, y_value)
    except Exception:
        return NSPoint(x_value, y_value)


def set_layer_anchor(layer, name, xy):
    if not name or xy is None:
        return False
    anchors = safe_call(getattr(layer, "anchors", None))
    if anchors is None:
        return False
    point = make_point(xy[0], xy[1])

    try:
        anchor = anchors[name]
        if anchor is not None:
            anchor.position = point
            return True
    except Exception:
        pass

    try:
        anchor = GSAnchor(str(name), point)
    except Exception:
        anchor = GSAnchor(str(name))
        anchor.position = point

    try:
        anchors.append(anchor)
        return True
    except Exception:
        pass
    try:
        layer.anchors.append(anchor)
        return True
    except Exception:
        return False


def first_matching_anchor_pair(font, previous_layer, next_layer, preferred_names=None):
    if isinstance(preferred_names, str):
        preferred_names = [preferred_names]

    previous_records = dict(effective_layer_anchor_records(font, previous_layer))
    next_records = dict(effective_layer_anchor_records(font, next_layer))
    for name in preferred_names or []:
        if not name:
            continue
        previous_xy = previous_records.get(name)
        next_xy = next_records.get("_%s" % name)
        if previous_xy is not None and next_xy is not None:
            return previous_xy, next_xy

    for name, previous_xy in previous_records.items():
        if not name or name.startswith("_"):
            continue
        next_xy = next_records.get("_%s" % name)
        if next_xy is not None:
            return previous_xy, next_xy
    return None, None


def component_source_layer(font, component, target_layer):
    glyph = component_glyph(font, component)
    if glyph is None:
        return None
    source_layer = matching_layer(glyph, target_layer)
    if source_layer is not None:
        return source_layer
    try:
        return glyph.layers[0]
    except Exception:
        return None


def component_source_master_layer(font, component, target_layer):
    glyph = component_glyph(font, component)
    if glyph is None:
        return None
    master_id = associated_master_id(target_layer) or layer_id(target_layer)
    if master_id:
        try:
            source_layer = glyph.layers[master_id]
            if source_layer is not None:
                return source_layer
        except Exception:
            pass
    return component_source_layer(font, component, target_layer)


def transformed_point(component, xy):
    x_value, y_value = xy
    a, b, c, d, tx, ty = transform_values(component)
    return (
        (a * x_value) + (c * y_value) + tx,
        (b * x_value) + (d * y_value) + ty,
    )


def move_component_local_point_to(component, local_xy, target_xy):
    current_x, current_y = transformed_point(component, local_xy)
    target_x, target_y = target_xy
    dx = target_x - current_x
    dy = target_y - current_y
    a, b, c, d, tx, ty = transform_values(component)
    return set_component_transform(component, (a, b, c, d, tx + dx, ty + dy))


def move_component_by(component, dx=0, dy=0):
    a, b, c, d, tx, ty = transform_values(component)
    return set_component_transform(component, (a, b, c, d, tx + dx, ty + dy))


def ordered_components_for_sequence(layer, names=None):
    components = layer_components(layer)
    if isinstance(names, str):
        names = [names]
    if not names:
        return components

    result = []
    start_index = 0
    for expected_name in names:
        for index in range(start_index, len(components)):
            component = components[index]
            if component_name(component) != expected_name:
                continue
            result.append(component)
            start_index = index + 1
            break
    return result


def copied_value(value):
    if hasattr(value, "copy"):
        try:
            return value.copy()
        except Exception:
            pass
    return value


def layer_attribute(layer, key):
    sentinel = object()
    direct_value = safe_call(getattr(layer, key, sentinel), sentinel)
    if direct_value is not sentinel and direct_value is not None:
        return direct_value

    for proxy_name in ("attributes", "attr"):
        attributes = getattr(layer, proxy_name, None)
        if attributes is None:
            continue
        try:
            return attributes[key]
        except Exception:
            pass

    for method_name in ("attributeForKey_", "valueForKey_"):
        method = getattr(layer, method_name, None)
        if method is None:
            continue
        try:
            value = method(key)
        except Exception:
            pass
        else:
            if value is not None:
                return value
    return None


def set_layer_attribute(layer, key, value):
    value = copied_value(value)
    # Glyphs mutates coordinate dictionaries while serializing. A bridged
    # Python dict raises on removing absent keys, unlike NSMutableDictionary.
    if isinstance(value, dict):
        value = NSMutableDictionary.dictionaryWithDictionary_(value)
    for method_name in ("setAttribute_forKey_", "setValue_forKey_"):
        method = getattr(layer, method_name, None)
        if method is None:
            continue
        try:
            method(value, key)
            return True
        except Exception:
            pass

    for proxy_name in ("attributes", "attr"):
        attributes = getattr(layer, proxy_name, None)
        if attributes is None:
            continue
        try:
            attributes[key] = value
            return True
        except Exception:
            pass
    return False


def set_associated_master_id(layer, master_id):
    method = getattr(layer, "setAssociatedMasterId_", None)
    if method is not None:
        try:
            method(master_id)
            return
        except Exception:
            pass
    try:
        layer.associatedMasterId = master_id
    except Exception:
        pass


def set_object_attribute(obj, attribute_name, value):
    try:
        setattr(obj, attribute_name, value)
        return True
    except Exception:
        pass

    method_name = "set%s%s_" % (attribute_name[:1].upper(), attribute_name[1:])
    method = getattr(obj, method_name, None)
    if method is not None:
        try:
            method(value)
            return True
        except Exception:
            pass
    return False


def axis_identifier(axis):
    for attribute_name in ("id", "axisId"):
        value = safe_call(getattr(axis, attribute_name, None))
        if value:
            return str(value)
    return None


def smart_axis_name(axis):
    return str(safe_call(getattr(axis, "name", None), "") or "")


def glyph_smart_axes(glyph):
    try:
        return list(glyph.axes or [])
    except (AttributeError, TypeError):
        pass
    try:
        return list(glyph.smartComponentAxes or [])
    except Exception:
        return []


def smart_axis_for_name(glyph, wanted_name):
    for axis in glyph_smart_axes(glyph):
        if smart_axis_name(axis) == wanted_name:
            return axis
    return None


def append_smart_axis(glyph, axis):
    try:
        glyph.axes.append(axis)
        return True
    except (AttributeError, TypeError):
        pass
    try:
        glyph.smartComponentAxes.append(axis)
        return True
    except Exception:
        pass
    axes = glyph_smart_axes(glyph)
    axes.append(axis)
    try:
        glyph.axes = axes
        return True
    except (AttributeError, TypeError):
        pass
    try:
        glyph.smartComponentAxes = axes
        return True
    except Exception:
        return False


def ensure_smart_axis(glyph, axis_name_value, bottom_value=0, top_value=100):
    axis = smart_axis_for_name(glyph, axis_name_value)
    created = False
    if axis is None:
        axis = GSAxis() if uses_glyphs4_coordinates() else GSSmartComponentAxis()
        set_object_attribute(axis, "name", axis_name_value)
        if not append_smart_axis(glyph, axis):
            raise RuntimeError("%s: could not add smart axis %s." % (glyph.name, axis_name_value))
        created = True
    set_object_attribute(axis, "name", axis_name_value)
    if uses_glyphs4_coordinates():
        set_object_attribute(axis, "axisTag", "HGHT" if axis_name_value == "height" else "WDTH")
        axis.setDefaultValue_(clean_number(bottom_value))
    else:
        set_object_attribute(axis, "bottomValue", bottom_value)
        set_object_attribute(axis, "topValue", top_value)
    return axis, created


def uses_glyphs4_coordinates():
    return float(safe_call(getattr(Glyphs, "versionNumber", 0), 0)) >= 4


def set_smart_component_pole_mapping(layer, axis, selection_value):
    axis_id = axis_identifier(axis)
    if axis_id is None:
        return False

    mapping = getattr(layer, "smartComponentPoleMapping", None)
    if mapping is not None:
        try:
            mapping[axis_id] = selection_value
            return True
        except Exception:
            pass
        try:
            mapping = dict(mapping or {})
            mapping[axis_id] = selection_value
            layer.smartComponentPoleMapping = mapping
            return True
        except Exception:
            pass

    try:
        mapping = dict(layer_attribute(layer, "smartComponentPoleMapping") or {})
    except Exception:
        mapping = {}
    mapping[axis_id] = selection_value
    return set_layer_attribute(layer, "smartComponentPoleMapping", mapping)


def set_height_layer_properties(layer, axis_name_value, axis, selection_value, coordinate_value=None):
    if uses_glyphs4_coordinates():
        axis_id = axis_identifier(axis)
        if axis_id is None:
            raise RuntimeError("Smart axis %s has no axisId." % axis_name_value)
        coordinates = dict(layer_attribute(layer, "coordinates") or {})
        coordinates[axis_id] = clean_number(coordinate_value)
        if not set_layer_attribute(layer, "coordinates", coordinates):
            raise RuntimeError("Could not set smart layer coordinates for %s." % axis_name_value)
        return True
    try:
        part_selection = dict(layer_attribute(layer, "partSelection") or {})
    except Exception:
        part_selection = {}
    part_selection[axis_name_value] = selection_value

    changed = False
    if set_layer_attribute(layer, "partSelection", part_selection):
        changed = True
    if set_smart_component_pole_mapping(layer, axis, selection_value):
        changed = True
    return changed


def high_layer_name(master):
    return "%s High" % master.name


def remove_existing_high_layers(glyph, master):
    removed = 0
    expected_name = high_layer_name(master)
    expected_master_id = str(master.id)
    for layer in list(glyph.layers):
        if is_master_layer(layer):
            continue
        if layer_name(layer) != expected_name:
            continue
        if associated_master_id(layer) != expected_master_id:
            continue
        if remove_layer(glyph, layer):
            removed += 1
    return removed


def layer_index(glyph, target_layer):
    for index, layer in enumerate(glyph.layers):
        if layer is target_layer:
            return index
    return len(glyph.layers) - 1


def set_component_smart_value(component, axis_id_value, value):
    if not hasattr(component, "smartComponentValues"):
        return False
    value = clean_number(value)
    try:
        component.smartComponentValues[axis_id_value] = value
        return True
    except Exception:
        pass
    try:
        values = dict(component.smartComponentValues or {})
        values[axis_id_value] = value
        component.smartComponentValues = values
        return True
    except Exception:
        return False


def smart_axis_id_for_component(font, component, axis_name_value):
    glyph = component_glyph(font, component)
    if glyph is None:
        return None
    axis = smart_axis_for_name(glyph, axis_name_value)
    # Glyphs 4 component settings can also override a font axis, such as Weight.
    if axis is None and uses_glyphs4_coordinates():
        for font_axis in font.axes:
            if smart_axis_name(font_axis) == axis_name_value:
                axis = font_axis
                break
    return axis_identifier(axis) if axis is not None else None


def component_axis_value(font, component, axis_name_value):
    glyph = component_glyph(font, component)
    axis = smart_axis_for_name(glyph, axis_name_value) if glyph is not None else None
    axis_id = axis_identifier(axis) if axis is not None else None
    if axis_id is None:
        return None
    try:
        values = dict(component.smartComponentValues or {})
    except Exception:
        values = {}
    for key in (axis_id, axis_name_value):
        if key in values:
            value = numeric_value(values[key])
            if value is not None:
                return value
    for attribute_name in (("defaultValue",) if uses_glyphs4_coordinates() else ("bottomValue", "topValue")):
        value = numeric_value(safe_call(getattr(axis, attribute_name, None)))
        if value is not None:
            return value
    return None


def variant_name(source_name, number):
    return "%s.s%02i" % (source_name, number)


def variant_names(source_name, variant_count, start_number=1):
    return [source_name] + [
        variant_name(source_name, number)
        for number in range(int(start_number), int(start_number) + int(variant_count))
    ]


def glyph_reference_for_name(font, glyph_name):
    glyph = glyph_for_name(font, glyph_name)
    if glyph is None:
        return None
    try:
        return GSGlyphReference(glyph)
    except Exception:
        return None


def store_math_plugin_variants_on_glyph(font, glyph, variant_count, axis_name_value, start_number=1):
    variant_key = MATH_PLUGIN_VARIANT_KEYS.get(axis_name_value)
    if variant_key is None:
        return False
    references = []
    for name in variant_names(glyph.name, variant_count, start_number):
        reference = glyph_reference_for_name(font, name)
        if reference is None:
            return False
        references.append(reference)
    try:
        math_plugin_variants = dict(glyph.userData[MATH_PLUGIN_VARIANTS_USER_DATA_KEY] or {})
    except Exception:
        math_plugin_variants = {}
    math_plugin_variants[variant_key] = references
    try:
        glyph.userData[MATH_PLUGIN_VARIANTS_USER_DATA_KEY] = math_plugin_variants
        return True
    except Exception:
        return False


def existing_math_plugin_variants(owner):
    try:
        return dict(owner.userData[MATH_PLUGIN_VARIANTS_USER_DATA_KEY] or {})
    except Exception:
        return {}


def set_math_plugin_variants(owner, variants):
    try:
        owner.userData[MATH_PLUGIN_VARIANTS_USER_DATA_KEY] = variants
        return True
    except Exception:
        return False


def copy_glyph_metadata(source_glyph, target_glyph):
    for attribute_name in ("category", "subCategory", "script", "leftMetricsKey", "rightMetricsKey", "widthMetricsKey"):
        try:
            setattr(target_glyph, attribute_name, getattr(source_glyph, attribute_name))
        except Exception:
            pass
    try:
        target_glyph.export = source_glyph.export
    except Exception:
        pass


def remove_non_master_layers(glyph):
    removed = 0
    for layer in list(glyph.layers):
        if is_master_layer(layer):
            continue
        if remove_layer(glyph, layer):
            removed += 1
    return removed


def copied_layer(source_layer):
    layer = source_layer.copy()
    if not layer_id(layer):
        layer.layerId = str(uuid.uuid4()).upper()
    return layer


@contextmanager
def defer_component_alignment(layer):
    """Batch smart-axis writes without aligning nested components on each notification."""
    layer.stopUpdates()
    try:
        yield
    finally:
        layer.enableFutureUpdates()
        layer.setNeedsAlignment()


def set_layer_component_axis_increment(font, layer, axis_name_value, increment):
    changed = 0
    skipped = 0
    with defer_component_alignment(layer):
        for component in layer_components(layer):
            axis_id = smart_axis_id_for_component(font, component, axis_name_value)
            base_value = component_axis_value(font, component, axis_name_value)
            if axis_id is None or base_value is None:
                skipped += 1
                continue
            if set_component_smart_value(component, axis_id, base_value + increment):
                changed += 1
            else:
                skipped += 1
    return changed, skipped


def populate_variant_from_source(font, source_glyph, target_glyph, axis_name_value, increment):
    remove_non_master_layers(target_glyph)
    copied_master_layers = 0
    copied_special_layers = 0
    smart_components_set = 0
    smart_components_skipped = 0
    for source_layer in source_glyph.layers:
        if is_master_layer(source_layer):
            source_layer_id = layer_id(source_layer)
            new_layer = copied_layer(source_layer)
            new_layer.layerId = source_layer_id
            set_associated_master_id(new_layer, source_layer_id)
            changed, skipped = set_layer_component_axis_increment(font, new_layer, axis_name_value, increment)
            smart_components_set += changed
            smart_components_skipped += skipped
            target_glyph.layers[source_layer_id] = new_layer
            copied_master_layers += 1
            continue
        new_layer = copied_layer(source_layer)
        changed, skipped = set_layer_component_axis_increment(font, new_layer, axis_name_value, increment)
        smart_components_set += changed
        smart_components_skipped += skipped
        target_glyph.layers.append(new_layer)
        copied_special_layers += 1
    copy_glyph_metadata(source_glyph, target_glyph)
    return copied_master_layers, copied_special_layers, smart_components_set, smart_components_skipped


def load_plist(file_name):
    path = recipe_path(file_name)
    with open(path, "rb") as handle:
        return plistlib.load(handle), path


def merge_parameters(defaults, overrides):
    parameters = dict(defaults or {})
    parameters.update(dict(overrides or {}))
    return parameters


def load_recipe_constants(recipe):
    constant_files = recipe.get("constants")
    if not constant_files:
        return {}
    if isinstance(constant_files, str):
        constant_files = [constant_files]

    constants = {}
    master_groups = []
    master_overrides = {}
    for constant_file in constant_files:
        constant_plist, constant_path = load_plist(constant_file)
        values = constant_plist.get("constants")
        if not isinstance(values, dict):
            raise RuntimeError(
                "Recipe constants file %s must contain a constants dictionary."
                % constant_path
            )
        constants.update(values)

        groups = constant_plist.get("masterGroups", [])
        if not isinstance(groups, list):
            raise RuntimeError(
                "Recipe constants file %s masterGroups must be an array."
                % constant_path
            )
        for group in groups:
            if not isinstance(group, dict) or not isinstance(group.get("constants"), dict):
                raise RuntimeError(
                    "Recipe constants file %s has an invalid masterGroups entry."
                    % constant_path
                )
            if not group.get("match"):
                raise RuntimeError(
                    "Recipe constants file %s has a master group without match."
                    % constant_path
                )
            master_groups.append(dict(group))

        overrides = constant_plist.get("masterOverrides", {})
        if not isinstance(overrides, dict):
            raise RuntimeError(
                "Recipe constants file %s masterOverrides must be a dictionary."
                % constant_path
            )
        for master_key, master_values in overrides.items():
            if not isinstance(master_values, dict):
                raise RuntimeError(
                    "Recipe constants file %s override for %s must be a dictionary."
                    % (constant_path, master_key)
                )
            master_overrides.setdefault(str(master_key), {}).update(master_values)

    scoped_names = set()
    for group in master_groups:
        scoped_names.update(group.get("constants", {}).keys())
    for master_values in master_overrides.values():
        scoped_names.update(master_values.keys())
    for name in scoped_names:
        relevant_groups = [
            group for group in master_groups
            if name in group.get("constants", {})
        ]
        relevant_overrides = {
            master_key: master_values
            for master_key, master_values in master_overrides.items()
            if name in master_values
        }
        constants[name] = MasterScopedValue(
            name,
            default=constants.get(name, MasterScopedValue.NO_DEFAULT),
            groups=relevant_groups,
            master_overrides=relevant_overrides,
        )
    return constants


def expand_value(value, parameters, _resolving=()):
    if isinstance(value, dict):
        return {key: expand_value(item, parameters, _resolving) for key, item in value.items()}
    if isinstance(value, list):
        return [expand_value(item, parameters, _resolving) for item in value]
    if not isinstance(value, str):
        return value

    whole_match = WHOLE_VARIABLE_PATTERN.match(value)
    if whole_match:
        key = whole_match.group(1)
        if key not in parameters:
            return value
        if key in _resolving:
            raise RuntimeError("Circular recipe parameter: %s" % " -> ".join(_resolving + (key,)))
        return expand_value(parameters[key], parameters, _resolving + (key,))

    def replace(match):
        key = match.group(1)
        if key not in parameters:
            return match.group(0)
        if key in _resolving:
            raise RuntimeError("Circular recipe parameter: %s" % " -> ".join(_resolving + (key,)))
        replacement = expand_value(parameters[key], parameters, _resolving + (key,))
        if isinstance(replacement, MasterScopedValue):
            raise RuntimeError(
                "Per-master constant %s must occupy the complete value, not part of a string."
                % key
            )
        return str(replacement)

    return VARIABLE_PATTERN.sub(replace, value)


def normalize_component_filter(component_filter):
    if isinstance(component_filter, list):
        return {"components": component_filter}
    if isinstance(component_filter, str):
        return {"component": component_filter}
    return component_filter


def normalize_recipe_action(action):
    if not isinstance(action, dict):
        return action
    if action.get("type") == "call" or "function" in action:
        return action
    function_name = action.get("action")
    if not function_name:
        return action
    arguments = {
        key: value
        for key, value in action.items()
        if key not in ("action", "type", "function", "arguments")
    }
    if "componentFilter" in arguments:
        arguments["componentFilter"] = normalize_component_filter(arguments.get("componentFilter"))
    if "sourceComponentFilter" in arguments:
        arguments["sourceComponentFilter"] = normalize_component_filter(arguments.get("sourceComponentFilter"))
    if function_name == "setMathPluginAssembly" and "entries" not in arguments and "parts" in arguments:
        arguments["entries"] = arguments.pop("parts")
    return {
        "type": "call",
        "function": function_name,
        "arguments": arguments,
    }


def normalize_recipe_actions(actions):
    return [normalize_recipe_action(action) for action in actions]


def expanded_actions_from_recipe(recipe_file):
    recipe, recipe_path_value = load_plist(recipe_file)
    constants = load_recipe_constants(recipe)
    if recipe.get("kind") == "macro":
        template_file = recipe["template"]
        template, template_path_value = load_plist(template_file)
        parameters = merge_parameters(constants, template.get("parameters", {}))
        parameters = merge_parameters(parameters, recipe.get("parameters", {}))
        if "assemblyStrokePart" not in parameters and "strokePart" in parameters:
            parameters["assemblyStrokePart"] = parameters["strokePart"]
        calls = template.get("actions", []) + recipe.get("postActions", [])
        actions = normalize_recipe_actions(expand_value(calls, parameters))
        return recipe, template, parameters, actions, recipe_path_value, template_path_value

    parameters = merge_parameters(constants, recipe.get("parameters", {}))
    actions = normalize_recipe_actions(expand_value(recipe.get("actions", []), parameters))
    return recipe, recipe, parameters, actions, recipe_path_value, recipe_path_value


def action_create_glyph(font, verbose=False, glyph=None, export=True, overwrite=False, color=None, layerSource=None, unicode=None, **_kwargs):
    # Alternates can inherit a complete master/intermediate-layer setup before
    # addComponents builds their outlines. Prepare copies before editing a target.
    source = glyph_for_name(font, layerSource) if layerSource else None
    source_layers = None
    if layerSource:
        if source is None:
            raise RuntimeError("Missing layer source glyph: %s" % layerSource)
        if layerSource == glyph:
            raise RuntimeError("Layer source must differ from the target glyph.")
        source_layers = [layer.copy() for layer in source.layers]
        for layer in source_layers:
            for proxy_name in ("shapes", "components", "paths"):
                clear_proxy(getattr(layer, proxy_name, None))

    def configure(target):
        if source_layers is not None:
            target.layers = source_layers
            copy_glyph_metadata(source, target)
            for key in source.userData.keys():
                target.userData[key] = source.userData[key]
        target.export = bool(export)
        if unicode is not None:
            target.unicode = str(unicode)
        set_glyph_color(target, color)
        return target

    existing = glyph_for_name(font, glyph)
    if existing is not None:
        if overwrite:
            clear_glyph(existing)
            configure(existing)
            log("Overwrote existing glyph %s." % glyph, verbose)
            return existing
        if glyph_is_empty(existing):
            clear_glyph(existing)
            configure(existing)
            log("Using existing empty glyph %s." % glyph, verbose)
            return existing
        raise RecipeStopped("Glyph %s already exists. Enable 'Overwrite glyphs' to replace it." % glyph)
    new_glyph = GSGlyph(glyph)
    configure(new_glyph)
    font.glyphs.append(new_glyph)
    log("Created glyph %s export=%s." % (glyph, bool(export)), verbose)
    return new_glyph


def replace_smart_glyph_axes_and_layers(existing, copied):
    old_axes = glyph_smart_axes(existing)
    copied_axes = glyph_smart_axes(copied)
    old_by_name = {smart_axis_name(axis): axis for axis in old_axes}
    if old_axes and old_by_name.keys() != {smart_axis_name(axis) for axis in copied_axes}:
        raise RuntimeError("%s: existing smart axes differ from the source." % existing.name)

    glyphs4 = uses_glyphs4_coordinates()
    id_map = {axis_identifier(axis): axis_identifier(old_by_name.get(smart_axis_name(axis), axis))
              for axis in copied_axes}
    mapping_keys = ("coordinates",) if glyphs4 else ("partSelection", "smartComponentPoleMapping")
    for layer in copied.layers:
        for key in mapping_keys:
            mapping = layer_attribute(layer, key)
            if mapping is not None and hasattr(mapping, "keys"):
                set_layer_attribute(layer, key, {id_map.get(str(k), str(k)): mapping[k]
                                                 for k in mapping.keys()})
        if not glyphs4:
            layer.smartComponentPoleMapping = {
                id_map.get(str(k), str(k)): v for k, v in dict(layer.smartComponentPoleMapping or {}).items()}
    for axis in copied_axes:
        axis_id = id_map[axis_identifier(axis)]
        if glyphs4:
            axis.setAxisId_(axis_id)
        else:
            axis.setId_(axis_id)

    old_layers = list(existing.layers)
    try:
        if glyphs4:
            existing.axes = copied_axes
        else:
            existing.smartComponentAxes = copied_axes
        existing.layers = list(copied.layers)
    except Exception:
        if glyphs4:
            existing.axes = old_axes
        else:
            existing.smartComponentAxes = old_axes
        existing.layers = old_layers
        raise


def action_copy_glyph_with_component_replacements(
    font, verbose=False, glyph=None, sourceGlyph=None, componentReplacements=None,
    glyphReplacements=None, overwrite=False, onlyIfMissing=False, unicode=None, **_kwargs
):
    """Copy a glyph's complete layer structure, replacing named dependencies only.

    Used by parallel docked arrow recipes: outlines, nesting, smart values and
    transforms come from the source, rather than being reconstructed or flattened.
    """
    source = glyph_for_name(font, sourceGlyph)
    existing = glyph_for_name(font, glyph)
    if source is None:
        raise RuntimeError("Missing source glyph: %s" % sourceGlyph)
    if not glyph or glyph == sourceGlyph:
        raise RuntimeError("Copy requires a different target glyph name.")
    if existing is not None and not glyph_is_empty(existing):
        if boolean_value(onlyIfMissing):
            log("Keeping existing dependency %s." % glyph, verbose)
            return existing
        if not overwrite:
            raise RecipeStopped("Glyph %s already exists. Enable 'Overwrite glyphs' to replace it." % glyph)
    replacements = dict(componentReplacements or {})
    metadata_replacements = dict(glyphReplacements or replacements)
    metadata_replacements[sourceGlyph] = glyph
    for old_name, new_name in replacements.items():
        if old_name != new_name and glyph_for_name(font, new_name) is None:
            raise RuntimeError("%s: missing docked dependency %s." % (glyph, new_name))
    pattern = re.compile(
        r"(?<![A-Za-z0-9_.])(?:%s)(?![A-Za-z0-9_.])"
        % "|".join(re.escape(name) for name in sorted(metadata_replacements, key=len, reverse=True))
    )

    def replace_string(value):
        return pattern.sub(lambda match: metadata_replacements[match.group(0)], str(value))

    def replace_metadata(value):
        if isinstance(value, GSGlyphReference):
            referenced = safe_call(getattr(value, "glyph", None))
            old_name = safe_call(getattr(referenced, "name", None))
            if old_name in metadata_replacements:
                new_name = metadata_replacements[old_name]
                target = (existing if existing is not None else copied) if new_name == glyph else glyph_for_name(font, new_name)
                if target is None:
                    raise RuntimeError("%s: missing metadata dependency %s." % (glyph, new_name))
                return GSGlyphReference(target)
            return value
        if isinstance(value, str):
            return replace_string(value)
        if isinstance(value, dict) or hasattr(value, "allKeys"):
            return {replace_metadata(key): replace_metadata(value[key]) for key in value.keys()}
        if isinstance(value, (list, tuple)) or hasattr(value, "objectAtIndex_"):
            return [replace_metadata(item) for item in value]
        return value

    def replace_user_data(owner):
        data = owner.userData
        for key in list(data.keys()):
            data[key] = replace_metadata(data[key])

    def replace_metric_keys(owner):
        for key in ("leftMetricsKey", "rightMetricsKey", "widthMetricsKey"):
            value = safe_call(getattr(owner, key, None))
            if value:
                setattr(owner, key, replace_string(value))

    def replace_components(owner):
        changed_count = 0
        for component in layer_components(owner):
            old_name = component_name(component)
            if old_name not in replacements:
                continue
            transform = transform_values(component)
            alignment = safe_call(getattr(component, "alignment", None))
            component.componentName = replacements[old_name]
            if transform_values(component) != transform:
                if not set_component_transform(component, transform):
                    raise RuntimeError("%s: could not preserve a component transform." % glyph)
            if alignment is not None and safe_call(getattr(component, "alignment", None)) != alignment:
                component.alignment = alignment
            if component_name(component) != replacements[old_name]:
                raise RuntimeError("%s: component replacement did not persist." % glyph)
            changed_count += 1
        return changed_count

    # The native glyph copy also preserves backgrounds, paths, layer attributes,
    # anchors, hints, smart axes and per-layer MATH assembly data.
    copied = source.copyWithOptions_(63)
    copied.name = glyph
    copied.unicodes = []
    copied.parent = font
    production_name = safe_call(getattr(copied, "productionName", None))
    if len(copied.layers) != len(source.layers):
        raise RuntimeError("%s: could not copy every source layer." % glyph)
    changed = 0
    for layer in copied.layers:
        layer.stopUpdates()
        try:
            changed += replace_components(layer)
            replace_user_data(layer)
            replace_metric_keys(layer)
            if safe_call(getattr(layer, "hasBackground", False), False):
                background = safe_call(getattr(layer, "background", None))
                if background is not None:
                    replace_components(background)
                    replace_user_data(background)
                    replace_metric_keys(background)
        finally:
            layer.enableFutureUpdates()
    replace_user_data(copied)
    replace_metric_keys(copied)
    if replacements and not changed:
        raise RuntimeError("%s: none of its expected source components were found." % glyph)
    if existing is None:
        font.glyphs.append(copied)
        result = copied
    else:
        if glyph_smart_axes(copied):
            replace_smart_glyph_axes_and_layers(existing, copied)
        else:
            existing.layers = list(copied.layers)
        copy_glyph_metadata(copied, existing)
        for key in list(existing.userData.keys()):
            del existing.userData[key]
        for key in copied.userData.keys():
            existing.userData[key] = copied.userData[key]
        existing.unicodes = []
        try:
            existing.color = copied.color
        except Exception:
            pass
        result = existing
    if production_name:
        result.productionName = replace_string(production_name)
    if unicode is not None:
        result.unicode = str(unicode)
    log("%s: copied all %i layers from %s; replaced %i component references."
        % (glyph, len(result.layers), sourceGlyph, changed), verbose)
    return result


def action_copy_smart_glyph_with_component_offsets(
    font, verbose=False, glyph=None, sourceGlyph=None, component=None,
    axes=None, regularOffset=0, highOffset=0, highAxis="height", highValue=100,
    overwrite=False, export=None, **_kwargs
):
    """Copy every layer and smart axis, then offset selected component settings.

    Components remain components. All edits are prepared on a detached copy;
    the source is never modified. Existing target glyph/axis identities survive
    an overwrite so references to the target continue to work.
    """
    source = glyph_for_name(font, sourceGlyph)
    existing = glyph_for_name(font, glyph)
    if source is None:
        raise RuntimeError("Missing source glyph: %s" % sourceGlyph)
    if not glyph or glyph == sourceGlyph:
        raise RuntimeError("Copy requires a different target glyph name.")
    if existing is not None and not overwrite and not glyph_is_empty(existing):
        raise RecipeStopped("Glyph %s already exists. Enable 'Overwrite glyphs' to replace it." % glyph)
    # Masters + special + backup + background + undo manager + editing extras.
    copied = source.copyWithOptions_(63)
    copied.name = glyph
    # Resolve nested components while preparing the copy, before registering it.
    copied.parent = font
    source_axes = glyph_smart_axes(source)
    copied_axes = glyph_smart_axes(copied)
    if (len(copied.layers) != len(source.layers)
            or [smart_axis_name(a) for a in copied_axes] != [smart_axis_name(a) for a in source_axes]):
        raise RuntimeError("%s: could not copy every layer and smart axis." % glyph)
    height_axis = smart_axis_for_name(source, highAxis)
    height_id = axis_identifier(height_axis) if height_axis is not None else None
    edited = high_count = 0
    wanted_axes = list(axes or [])
    if not component or not wanted_axes:
        raise RuntimeError("Copy requires a component name and axis names.")
    for layer in copied.layers:
        coordinates = layer_attribute(layer, "coordinates")
        if coordinates is not None and hasattr(coordinates, "keys") and height_id in coordinates:
            high = abs(float(coordinates[height_id]) - float(highValue)) < 0.000001
        elif uses_glyphs4_coordinates():
            high = "high" in layer_name(layer).lower()
        else:
            poles = dict(layer.smartComponentPoleMapping or {})
            high = poles.get(height_id) == 2 or "high" in layer_name(layer).lower()
        offset = float(highOffset if high else regularOffset)
        layer.stopUpdates()
        try:
            for item in layer_components(layer):
                if component_name(item) != component:
                    continue
                for name in wanted_axes:
                    axis_id = smart_axis_id_for_component(font, item, name)
                    current = component_axis_value(font, item, name)
                    if axis_id is None or current is None:
                        raise RuntimeError("%s/%s: component %s has no axis %s."
                                           % (glyph, layer_name(layer) or layer_id(layer), component, name))
                    adjusted = float(Decimal(str(current)) + Decimal(str(offset)))
                    if not math.isfinite(adjusted) or not set_component_smart_value(item, axis_id, adjusted):
                        raise RuntimeError("%s/%s: could not adjust %s." % (glyph, layer_name(layer) or layer_id(layer), name))
                    actual = component_axis_value(font, item, name)
                    if actual is None or abs(float(actual) - adjusted) > 0.000001:
                        raise RuntimeError("%s/%s: %s did not retain its adjusted value."
                                           % (glyph, layer_name(layer) or layer_id(layer), name))
                edited += 1
                high_count += int(high)
        finally:
            layer.enableFutureUpdates()
    if not edited:
        raise RuntimeError("%s: no %s components found." % (sourceGlyph, component))
    if export is not None:
        copied.export = boolean_value(export)
    if existing is None:
        font.glyphs.append(copied)
        result = copied
    else:
        replace_smart_glyph_axes_and_layers(existing, copied)
        copy_glyph_metadata(copied, existing)
        result = existing
    log("%s: copied %i layers and %i smart axes from %s; adjusted %i %s component(s), %i High."
        % (glyph, len(result.layers), len(copied_axes), sourceGlyph, edited, component, high_count), verbose)
    return result


def action_create_smart_overlay(font, verbose=False, glyph=None, sourceGlyph=None,
                                overlayGlyph=None, overlayComponent=None, anchor="center",
                                overwrite=False, **_kwargs):
    """Wrap each smart source layer at its own coordinates and center a master-specific overlay."""
    source = glyph_for_name(font, sourceGlyph)
    overlay = glyph_for_name(font, overlayGlyph)
    existing = glyph_for_name(font, glyph)
    if source is None or overlay is None or glyph in (sourceGlyph, overlayGlyph):
        raise RuntimeError("A smart overlay needs a distinct target and both source glyphs.")
    if existing is not None and not overwrite and not glyph_is_empty(existing):
        raise RecipeStopped("Glyph %s already exists. Enable 'Overwrite glyphs' to replace it." % glyph)

    copied = source.copyWithOptions_(63)
    copied.name = glyph
    copied.export = False
    copied.unicodes = []
    for layer in copied.layers:
        original = source.layers[layer.layerId]
        coordinates = dict(original.attributes["coordinates"] or {})
        base = GSComponent(sourceGlyph)
        base.automaticAlignment = False
        master_bar, = [c for c in overlay.layers[original.associatedMasterId].components
                if c.componentName == overlayComponent]
        cx, cy = component_bounds_center_xy(master_bar)
        bar = master_bar.copy()
        bar.automaticAlignment = False
        layer.shapes = [base, bar]
        # The placement anchor belongs to the source. Let the component supply
        # its anchors instead of storing duplicate anchors on the composite.
        layer.anchors = []
        for axis in glyph_smart_axes(source):
            key = axis_identifier(axis)
            value = coordinates.get(key, axis.defaultValue())
            base.smartComponentValues[key] = value
        point = original.anchors[anchor].position
        bar.position = NSMakePoint(bar.position.x + point.x - cx, bar.position.y + point.y - cy)
        layer.width = original.width
    if existing is None:
        font.glyphs.append(copied)
        return copied
    replace_smart_glyph_axes_and_layers(existing, copied)
    existing.export = False
    return existing


def action_double_integral_stroke(font, verbose=False, glyph=None, sourceGlyph=None,
                                  overwrite=False, **_kwargs):
    source = font.glyphs[sourceGlyph]
    existing = font.glyphs[glyph]
    if existing is not None and not overwrite and not glyph_is_empty(existing):
        raise RecipeStopped(f"{glyph} already exists.")
    result = source.copyWithOptions_(63)
    result.name = glyph
    result.export = False
    result.unicodes = []
    for layer in result.layers:
        reference = source.layers[layer.layerId]
        integral, stroke = reference.components
        if [integral.componentName, stroke.componentName] != ["_smart.integral", "_smart.minus"]:
            raise ValueError(f"Unexpected components in {sourceGlyph}/{layer.name}")
        equals_layer = font.glyphs["equal"].layers[layer.associatedMasterId]
        bars = list(equals_layer.copyDecomposedLayer().paths)
        if len(bars) != 2:
            raise ValueError(f"Expected two bars in equal/{equals_layer.name}")
        thickness = sum(bar.bounds.size.height for bar in bars) / 2
        equal = GSComponent("equal")
        base = integral.copy()
        layer.shapes = [base, equal]
        enable_component_alignment(base)
        disable_component_alignment(equal)
        target_width = round(stroke.bounds.size.width)
        target_thickness = round(stroke.bounds.size.height)
        equal.scale = (target_width / equals_layer.bounds.size.width, target_thickness / thickness)
        bounds = equals_layer.bounds
        cx = bounds.origin.x + bounds.size.width / 2
        cy = bounds.origin.y + bounds.size.height / 2
        x, y = component_bounds_center_xy(stroke)
        equal.position = NSMakePoint(x - cx * equal.scale[0], y - cy * equal.scale[1])
    if existing is None:
        font.glyphs.append(result)
    else:
        replace_smart_glyph_axes_and_layers(existing, result)
        existing.export = False


def action_size_integral_crossbar(font, verbose=False, glyph=None, widthScale=1.0,
                                 rotationBySlant=None, placementAnchor=None, serif="top", **_kwargs):
    """Match each bar to the selected terminal outline and the master's minus thickness."""
    target = font.glyphs[glyph]
    integral = font.glyphs["_smart.integral"]
    minus = font.glyphs["minus"]
    for layer in target.layers:
        source = integral.layers[layer.layerId]
        if serif == "bottom":
            terminal = min(source.paths, key=lambda path: path.bounds.origin.y)
        else:
            terminal = max(source.paths, key=lambda path: path.bounds.origin.y + path.bounds.size.height)
        bar, = [c for c in layer.components if c.componentName == "_smart.minus"]
        reference, = [c for c in minus.layers[layer.associatedMasterId].components
                      if c.componentName == "_smart.minus"]
        width_axis = smart_axis_id_for_component(font, bar, "width")
        thickness_axis = smart_axis_id_for_component(font, bar, "Thickness")
        bar.smartComponentValues[width_axis] = terminal.bounds.size.width * widthScale
        bar.smartComponentValues[thickness_axis] = reference.smartComponentValues[thickness_axis]
        if rotationBySlant is not None:
            base, = [c for c in layer.components if c.componentName == "_smart.integral"]
            slant = component_axis_value(font, base, "slant")
            angle = rotationBySlant[format(slant, "g")]
            if not set_component_rotation_preserving_bbox_center(bar, angle):
                raise RuntimeError(f"{glyph}/{layer.name}: could not rotate the minus.")
        if placementAnchor:
            # Glyphs can prefer _center when the minus has several mark anchors.
            bar.automaticAlignment = False
            base, = [c for c in layer.components if c.componentName == integral.name]
            destination = base.componentLayer.anchors[placementAnchor].position
            attachment = bar.componentLayer.anchors["_" + placementAnchor].position
            if not move_component_local_point_to(bar, attachment, transformed_point(base, destination)):
                raise RuntimeError(f"{glyph}/{layer.name}: could not place bar at {placementAnchor}.")




def action_expand_point_integral_endpoint(font, verbose=False, glyph=None, N=None, **_kwargs):
    """At maximum height, expose the integral paths and bullet as sibling shapes."""
    expand_integral_with_bullet(font.glyphs[variant_name(glyph, int(N))], glyph)


def action_expand_integral_with_bullet(font, verbose=False, glyph=None, N=None, **_kwargs):
    for name in variant_names(glyph, int(N)):
        expand_integral_with_bullet(font.glyphs[name], glyph)


def _point_integral_hooks(hooks, ring, node_xy, corner):
    """Close each shaft inside the ring, using identical nodes at every size."""
    # Project parallel to the slanted shaft. Sample the two cubic contours
    # only to locate hidden joins. The actual ring retains its authored curves.
    top, bottom = hooks
    a, b = node_xy(top.nodes[0]), node_xy(bottom.nodes[-1])
    slope = (a[0] - b[0]) / (a[1] - b[1])

    def project(q):
        return q[0] - slope*q[1]

    def samples(path):
        points = [node_xy(n) for n in path.nodes]
        if len(points) != 12:
            raise RuntimeError("Expected a four-cubic point integral ring")
        for i in range(0, 12, 3):
            p, q, r, s = points[i-1:i+3] if i else [points[-1]] + points[:3]
            for j in range(49):
                t = j / 48.
                u = 1 - t
                xy = tuple(u**3*p[k] + 3*u*u*t*q[k] + 3*u*t*t*r[k] + t**3*s[k]
                           for k in (0, 1))
                yield project(xy), xy[1]

    contours = [list(samples(path)) for path in ring]
    for hook, extreme in zip(hooks, (max, min)):
        start, end = (project(node_xy(hook.nodes[i])) for i in (-1, 0))
        # Three chords stay inside the ring even at the widest stem.
        for j in range(4):
            x = start + (end-start)*j/3.
            heights = []
            for contour in contours:
                hits = [y + (v-y)*(x-u)/(w-u)
                        for (u,y), (w,v) in zip(contour, contour[1:])
                        if min(u,w) <= x <= max(u,w) and u != w]
                if hits:
                    heights.append(extreme(hits))
            if not heights:
                raise RuntimeError("Point integral shaft misses the ring")
            y = sum(heights) / len(heights)
            hook.nodes.append(corner((x + slope*y, y)))
    return hooks


def action_expand_masked_integral(font, verbose=False, glyph=None, N=None,
<<<<<<< HEAD
                                             fallbackComponent=None, **_kwargs):
=======
                                  **_kwargs):
>>>>>>> 7ee6aa0330cf488cf5b797012fe2e082fcfe83b7
    """Resolve the point or rectangular cutout with matching, authored contour topology.

    Boolean flattening creates different intersections and start nodes per master.
    Join the two authored hooks to the eight box corners instead; retain all hook
    nodes, including coincident nodes, and transform fractional positions exactly.
    """
    from GlyphsApp import GSPath, GSNode, LINE

    identity = (1., 0., 0., 1., 0., 0.)

    def point(matrix, xy):
        a, b, c, d, x, y = matrix
        return (a * xy[0] + c * xy[1] + x, b * xy[0] + d * xy[1] + y)

    def compose(outer, inner):
        a, b, c, d, x, y = outer
        e, f, g, h, u, v = inner
        return (a*e+c*f, b*e+d*f, a*g+c*h, b*g+d*h,
                a*u+c*v+x, b*u+d*v+y)

    def node_xy(node):
        q = node.positionPrecise()
        return float(q.x), float(q.y)

    def transformed_path(path, matrix):
        copied = path.copy()
        for node in copied.nodes:
            node.setPositionFast_(NSMakePoint(*point(matrix, node_xy(node))))
        return copied

    def component_paths(component, outer=identity):
        matrix = compose(outer, tuple(component.transform))
        resolved = component.componentLayer
        paths = [transformed_path(path, matrix) for path in resolved.paths]
        for child in resolved.components:
            paths.extend(component_paths(child, matrix))
        return paths

    def corner(xy):
        node = GSNode(NSMakePoint(*xy), type=LINE)
        node.setPositionFast_(NSMakePoint(*xy))
        return node

    replacements = []
    for name in variant_names(glyph, int(N)):
        target = font.glyphs[name]
        for layer in target.layers:
            wrapper, = layer.components
            matrix = tuple(wrapper.transform)
            resolved = wrapper.componentLayer
            anchors = []
            for anchor in resolved.anchorsTraversingComponents():
                if anchor.name in ("box", "_box", "dot", "_dot"):
                    continue
                copied = anchor.copy()
                copied.setPositionFast_(NSMakePoint(*point(matrix, node_xy(anchor))))
                anchors.append(copied)
<<<<<<< HEAD
            if fallbackComponent and wrapper.componentName == fallbackComponent:
                # Keep the archived slanted contour, rather than boolean-unioning
                # its authored coincident nodes and creating spurious fragments.
                body, = resolved.paths
                if len(body.nodes) != 56:
                    raise RuntimeError("Unexpected archived contour: %s/%s" % (name, layer.name))
                shapes = [transformed_path(body, matrix)]
                dot, = resolved.components
                if dot.componentName != "mathdot":
                    raise RuntimeError("Unexpected archived dot: %s/%s" % (name, layer.name))
                shapes.extend(component_paths(dot, matrix))
            elif glyph == "pointIntegral" and wrapper.componentName == "_smart.pointIntegral":
=======
            if glyph == "pointIntegral" and wrapper.componentName == "_smart.pointIntegral":
>>>>>>> 7ee6aa0330cf488cf5b797012fe2e082fcfe83b7
                cutout, circle, dot = resolved.components
                base, mask = cutout.componentLayer.components
                if (base.componentName != "_smart.integral" or not mask.attributes.get("mask")
                        or dot.componentName != "mathdot"):
                    raise RuntimeError("Unexpected point integral construction: %s/%s" % (name, layer.name))
                stem = component_paths(base, compose(matrix, tuple(cutout.transform)))
                if [len(p.nodes) for p in stem] != [4, 4, 4, 24, 24]:
                    raise RuntimeError("Unexpected integral hooks: %s/%s" % (name, layer.name))
                ring = component_paths(circle, matrix)
                shapes = _point_integral_hooks(stem[3:], ring, node_xy, corner)
                shapes.extend(ring)
<<<<<<< HEAD
                shapes.extend(component_paths(dot, matrix))
=======
                # Automatic component placement can round a scaled dot's origin.
                # Center its final ink on the inherited integral anchor.
                dot_path, = component_paths(dot, matrix)
                center = next(a for a in anchors if a.name == "center")
                x, y = node_xy(center)
                bounds = dot_path.bounds
                dx = x - bounds.origin.x - bounds.size.width / 2
                dy = y - bounds.origin.y - bounds.size.height / 2
                shapes.append(transformed_path(dot_path, (1, 0, 0, 1, dx, dy)))
>>>>>>> 7ee6aa0330cf488cf5b797012fe2e082fcfe83b7
            elif wrapper.componentName == "_smart." + glyph:
                cutout, box = resolved.components
                base, mask = cutout.componentLayer.components
                if base.componentName != "_smart.integral" or not mask.attributes.get("mask"):
                    raise RuntimeError("Unexpected mask construction: %s/%s" % (name, layer.name))
                integral_matrix = compose(matrix, compose(tuple(cutout.transform), tuple(base.transform)))
                box_matrix = compose(matrix, tuple(box.transform))
                integral = base.componentLayer
                if [len(path.nodes) for path in integral.paths] != [4, 4, 4, 24, 24]:
                    raise RuntimeError("Unexpected authored hooks: %s/%s" % (name, layer.name))
                top = transformed_path(integral.paths[3], integral_matrix)
                bottom = transformed_path(integral.paths[4], integral_matrix)
                outline, = box.componentLayer.paths
                xs = sorted({node_xy(n)[0] for n in outline.nodes})
                ys = sorted({node_xy(n)[1] for n in outline.nodes})
                if len(outline.nodes) != 8 or len(xs) != 3 or len(ys) != 4:
                    raise RuntimeError("Unexpected open box: %s/%s" % (name, layer.name))
                left, inner_right, outer_right = xs
                outer_bottom, inner_bottom, inner_top, outer_top = ys
                inside = [point(box_matrix, q) for q in (
                    (left, inner_top), (inner_right, inner_top),
                    (inner_right, inner_bottom), (left, inner_bottom))]
                mask_path, = component_paths(mask, compose(matrix, tuple(cutout.transform)))
                expected_mask = sorted(inside)
                actual_mask = sorted(node_xy(node) for node in mask_path.nodes)
                if len(actual_mask) != 4 or any(abs(a-b) > .00001
                        for p, q in zip(actual_mask, expected_mask) for a, b in zip(p, q)):
                    raise RuntimeError("Mask no longer matches the box interior: %s/%s" % (name, layer.name))
                outer_br = point(box_matrix, (outer_right, outer_bottom))
                outer_tr = point(box_matrix, (outer_right, outer_top))
                # The outer shaft edge follows the box's local vertical.
                # Intersect it with each rotated horizontal rail in box space.
                def shaft_join(node, rail_y):
                    a, b, c, d, tx, ty = box_matrix
                    x, y = node_xy(node)
                    local_x = (d*(x-tx) - c*(y-ty)) / (a*d-b*c)
                    return corner(point(box_matrix, (local_x, rail_y)))

                body = GSPath()
                body.closed = True
                body.nodes = ([corner(q) for q in inside]
                              + [node.copy() for node in bottom.nodes]
                              + [shaft_join(bottom.nodes[-1], outer_bottom),
                                 corner(outer_br), corner(outer_tr),
                                 shaft_join(top.nodes[0], outer_top)]
                              + [node.copy() for node in top.nodes])
                shapes = [body]
                dot, = box.componentLayer.components
                if dot.componentName != "mathdot":
                    raise RuntimeError("Unexpected box dot: %s/%s" % (name, layer.name))
                shapes.extend(component_paths(dot, box_matrix))
            else:
                raise RuntimeError("Unexpected integral source: %s/%s" % (name, layer.name))
            expected = [28, 28, 12, 12, 12] if glyph == "pointIntegral" else [56, 12]
            if [len(path.nodes) for path in shapes] != expected:
                raise RuntimeError("Unexpected integral topology: %s/%s" % (name, layer.name))
            # The slanted shaft grows horizontally with height. Capture its
            # resolved advance before replacing the wrapper with paths.
            width = resolved.width if glyph == "rectangularLineIntegral" else layer.width
            replacements.append((layer, shapes, anchors, float(width)))
    # Prepare every contour successfully before changing any generated layer.
    for layer, shapes, anchors, width in replacements:
        layer.shapes = shapes
        layer.anchors = anchors
        layer.setWidthFast_(width)
        layer.setNeedUpdateShapes()
    return len(replacements)


def expand_integral_with_bullet(target, glyph):
    replacements = []
    for layer in target.layers:
        wrapper, = layer.components
        if wrapper.componentName != "_smart." + glyph:
            raise ValueError(f"Unexpected component in {target.name}/{layer.name}")
        resolved = wrapper.componentLayer
        shapes = [shape.copy() for shape in resolved.shapes]
        for shape in shapes:
            if hasattr(shape, "componentName"):
                disable_component_alignment(shape)
            shape.applyTransform(wrapper.transform)
        anchors = [anchor.copy() for anchor in resolved.anchors]
        for anchor in anchors:
            anchor.position = NSMakePoint(*transformed_point(wrapper, anchor.position))
        trial = layer.copy()
        trial.parent = target
        trial.shapes = shapes
        baseline = layer.copyDecomposedLayer()
        if len(trial.components) != 1 or trial.components[0].componentName != "narymultisetmultiplication.bullet":
            raise ValueError(f"Unexpected bullet in {target.name}/{layer.name}")
        expected = baseline.bounds
        actual = trial.bounds
        if any(abs(a-b) > 1 for a,b in zip((*actual.origin, *actual.size), (*expected.origin, *expected.size))):
            raise ValueError(f"Expanded bounds differ in {target.name}/{layer.name}")
        width = resolved.width if glyph == "semicircularLineIntegral" else layer.width
        replacements.append((layer, trial, anchors, width))
    for layer, trial, anchors, width in replacements:
        layer.shapes = [shape.copy() for shape in trial.shapes]
        layer.anchors = anchors
        layer.width = width


def action_expand_integral_wrapper(font, verbose=False, glyph=None, N=None, overlay="_smart.minus", **_kwargs):
    """Lift the resolved integral and crossbar into each generated layer."""
    for name in variant_names(glyph, int(N)):
        for layer in font.glyphs[name].layers:
            wrapper, = layer.shapes
            if wrapper.componentName != "_smart." + glyph:
                raise ValueError(f"Unexpected wrapper in {name}/{layer.name}")
            resolved = wrapper.componentLayer
            if [c.componentName for c in resolved.shapes] != ["_smart.integral", overlay]:
                raise ValueError(f"Unexpected integral construction in {name}/{layer.name}")
            children = [c.copy() for c in resolved.components]
            if overlay == "equal":
                integral, equal = children
                bars = list(resolved.components[1].componentLayer.components)
                if [c.componentName for c in bars] != ["_smart.minus", "_smart.minus"]:
                    raise ValueError(f"Unexpected equals construction in {name}/{layer.name}")
                children = [integral]
                for bar in bars:
                    child = bar.copy()
                    child.automaticAlignment = False
                    child.applyTransform(equal.transform)
                    children.append(child)
            for child in children:
                child.automaticAlignment = False
                child.applyTransform(wrapper.transform)
            width = resolved.width
            layer.shapes = children
            layer.width = width


def action_place_integral_components(font, verbose=False, glyph=None, overlay=None, N=None, **_kwargs):
    """Place editable siblings using the overlay settings at the two height poles."""
    helper = font.glyphs["_smart." + glyph]
    poles = {}
    for layer in helper.layers:
        stroke, mark = layer.components
        if (stroke.componentName, mark.componentName) != ("_smart.integral", overlay):
            raise ValueError(f"Unexpected integral construction in {helper.name}/{layer.name}")
        key = (layer.associatedMasterId, component_axis_value(font, stroke, "slant"),
               component_axis_value(font, stroke, "height"))
        if key in poles:
            raise ValueError(f"Ambiguous integral pole {key}")
        poles[key] = (stroke, mark)
    for name in variant_names(glyph, int(N)):
        for layer in font.glyphs[name].layers:
            wrapper, = layer.components
            height = component_axis_value(font, wrapper, "height")
            slant = component_axis_value(font, wrapper, "slant")
            key = (layer.associatedMasterId, slant)
            stroke, low = poles[(*key, 0)]
            _, high = poles[(*key, 100)]
            fraction = height / 100
            def interpolate(a, b):
                return a + (b - a) * fraction
            stroke = stroke.copy()
            stroke.smartComponentValues[smart_axis_id_for_component(font, stroke, "height")] = height
            mark = low.copy()
            mark.automaticAlignment = False
            for axis, value in dict(low.smartComponentValues).items():
                mark.smartComponentValues[axis] = interpolate(value, high.smartComponentValues[axis])
            mark.position = NSMakePoint(interpolate(low.position.x, high.position.x),
                                        interpolate(low.position.y, high.position.y))
            layer.shapes = [stroke, mark]


def action_size_circled_dash(font, verbose=False, glyph=None, **_kwargs):
    """Match the en dash's ink width and thickness in the corresponding master."""
    for layer in font.glyphs[glyph].layers:
        circle, dash = ordered_components_for_sequence(layer, ["operator.circle", "_smart.minus"])
        bounds = matching_layer(font.glyphs["endash"], layer).bounds
        for axis, value in (("width", bounds.size.width), ("Thickness", bounds.size.height)):
            dash.smartComponentValues[smart_axis_id_for_component(font, dash, axis)] = value
        cx, cy = component_bounds_center_xy(circle)
        dx, dy = component_bounds_center_xy(dash)
        move_component_by(dash, cx - dx, cy - dy)


def action_size_circled_tack(font, verbose=False, glyph=None, counterFraction=0.6, **_kwargs):
    """Turn the right-facing tack upright and fit it to the circle's counter."""
    for layer in font.glyphs[glyph].layers:
        circle, tack = ordered_components_for_sequence(layer, ["operator.circle", "_smart.tac"])
        inner = min(circle.componentLayer.copyDecomposedLayer().paths,
                    key=lambda path: path.bounds.size.width)
        # Rotating the tack swaps its width and height, and the two stroke weights.
        plus = first_matching_component(matching_layer(font.glyphs["plus.circled"], layer),
                                        {"component": "_smart.plus"})
        values = {
            "Height": inner.bounds.size.width * counterFraction,
            "Width": inner.bounds.size.height * counterFraction,
            "Vthickness": component_axis_value(font, plus, "Hthickness"),
            "Hthickness": component_axis_value(font, plus, "Vthickness"),
        }
        for axis, value in values.items():
            tack.smartComponentValues[smart_axis_id_for_component(font, tack, axis)] = value
        tack.rotation = 90


def action_fit_dividing_tack(font, verbose=False, glyph=None, **_kwargs):
    """Join the upright tack to the ring at the left, right and top."""
    action_size_circled_tack(font, glyph=glyph, counterFraction=1.0)
    for layer in font.glyphs[glyph].layers:
        circle, tack = ordered_components_for_sequence(layer, ["operator.circle", "_smart.tac"])
        outer, inner = sorted(circle.componentLayer.copyDecomposedLayer().paths,
                              key=lambda path: -path.bounds.size.width)
        width = (outer.bounds.size.width + inner.bounds.size.width) / 2
        radius = (outer.bounds.size.height + inner.bounds.size.height) / 4
        cx, cy = component_bounds_center_xy(circle)
        for axis, target, actual in (("Height", width, tack.bounds.size.width),
                                     ("Width", radius, tack.bounds.size.height)):
            axis_id = smart_axis_id_for_component(font, tack, axis)
            tack.smartComponentValues[axis_id] += target - actual
        tx, ty = component_bounds_center_xy(tack)
        stroke = component_axis_value(font, tack, "Vthickness")
        move_component_by(tack, cx - tx, cy - tack.bounds.origin.y - stroke / 2)


def action_fit_superimposed_times(font, verbose=False, glyph=None, **_kwargs):
    """Extend the two diagonals to the ring in each master."""
    for layer in font.glyphs[glyph].layers:
        circle, cross = ordered_components_for_sequence(layer, ["operator.circle", "_smart.times"])
        outer, inner = sorted(circle.componentLayer.copyDecomposedLayer().paths,
                              key=lambda path: -path.bounds.size.width)
        width = (outer.bounds.size.width + inner.bounds.size.width) / 2
        height = (outer.bounds.size.height + inner.bounds.size.height) / 2
        axis = smart_axis_id_for_component(font, cross, "size")
        cross.smartComponentValues[axis] = 0
        base = cross.bounds.size
        cross.smartComponentValues[axis] = 100
        step = cross.bounds.size
        # Find where the diagonal meets the ellipse through the middle of the ring.
        scale = 1 / math.hypot(base.width / width, base.height / height)
        cross.smartComponentValues[axis] = 100 * base.width * (scale - 1) / (step.width - base.width)


def action_size_integral_times(font, verbose=False, glyph=None, widthScale=1.0,
                               rotationBySlant=None, **_kwargs):
    """Fit the unrotated cross to the upper serif, then rotate around the integral center."""
    integral = font.glyphs["_smart.integral"]
    for layer in font.glyphs[glyph].layers:
        source = integral.layers[layer.layerId]
        terminal = max(source.paths, key=lambda path: path.bounds.origin.y + path.bounds.size.height)
        desired = terminal.bounds.size.width * widthScale
        base, cross = layer.components
        if base.componentName != integral.name or cross.componentName != "_smart.times":
            raise ValueError(f"{glyph}/{layer.name}: expected integral and times components")
        size = smart_axis_id_for_component(font, cross, "size")
        # The size axis measures the diagonal construction, not its horizontal span.
        # Measure its slope at the current master's actual stroke thickness.
        cross.rotation = 0
        cross.smartComponentValues[size] = 0
        minimum = cross.bounds.size.width
        cross.smartComponentValues[size] = 100
        slope = (cross.bounds.size.width - minimum) / 100
        if slope <= 0 or desired < minimum:
            raise ValueError(f"{glyph}/{layer.name}: unreachable cross width {desired}")
        cross.smartComponentValues[size] = (desired - minimum) / slope
        if abs(cross.bounds.size.width - desired) > 1:
            raise ValueError(f"{glyph}/{layer.name}: cross did not reach width {desired}")
        slant = component_axis_value(font, base, "slant")
        cross.rotation = rotationBySlant[format(slant, "g")]
        cx, cy = component_bounds_center_xy(cross)
        pt = source.anchors["center"].position
        cross.position = NSMakePoint(cross.position.x + pt.x - cx, cross.position.y + pt.y - cy)


def action_size_integral_rectangle(font, verbose=False, glyph=None, rotationBySlant=None, **_kwargs):
    """Use the matching times integral's unrotated cross width as the square side."""
    times = font.glyphs["_smart.timesIntegral"]
    for layer in font.glyphs[glyph].layers:
        base, rectangle = layer.components
        cross, = [c for c in times.layers[layer.layerId].components if c.componentName == "_smart.times"]
        side = cross.componentLayer.bounds.size.width
        # createSmartOverlay copied the master rectangle, including both stroke thicknesses.
        rectangle.automaticAlignment = False
        for axis in ("horizontal", "vertical"):
            rectangle.smartComponentValues[smart_axis_id_for_component(font, rectangle, axis)] = side
        slant = component_axis_value(font, base, "slant")
        rectangle.rotation = rotationBySlant[format(slant, "g")]
        target = transformed_point(base, base.componentLayer.anchors["center"].position)
        center = component_bounds_center_xy(rectangle)
        if not move_component_by(rectangle, target[0] - center[0], target[1] - center[1]):
            raise RuntimeError(f"{glyph}/{layer.name}: could not center the rectangle.")


def action_map_layer_axis_to_component(font, verbose=False, glyph=None, fontAxis=None,
                                       component=None, componentAxis=None,
                                       fallbackComponent=None, **_kwargs):
    """Use each layer's font-axis coordinate as the nested smart component setting."""
    axis, = [a for a in font.axes if a.axisTag == fontAxis]
    assignments = []
    for layer in font.glyphs[glyph].layers:
        master = master_for_layer(font, layer)
        coords = dict(layer.attributes["coordinates"] or {})
        value = coords.get(axis.axisId, master.axes[list(font.axes).index(axis)])
        item, = [c for c in layer.components if c.componentName == component]
        source = font.glyphs[component]
        selected = component
        smart_axis = smart_axis_for_name(source, componentAxis)
        if smart_axis is None:
            if not fallbackComponent:
                raise RuntimeError("%s has no smart axis %s." % (component, componentAxis))
            # A replacement can initially cover only upright layers. Keep the
            # archived source for the slanted layers until those are redesigned.
            if abs(float(value)) < 0.000001:
                continue
            selected = fallbackComponent
            source = font.glyphs[selected]
            smart_axis = smart_axis_for_name(source, componentAxis) if source is not None else None
            if smart_axis is None:
                raise RuntimeError("%s has no smart axis %s." % (selected, componentAxis))
        assignments.append((layer, item, selected, axis_identifier(smart_axis), value))
    for layer, item, selected, key, value in assignments:
        with defer_component_alignment(layer):
            if selected != component:
                item.componentName = selected
            item.smartComponentValues[key] = value


def action_set_glyph_metadata(
    font,
    verbose=False,
    glyph=None,
    category=None,
    subCategory=None,
    **_kwargs
):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)

    changed = []
    for attribute_name, value in (
        ("category", category),
        ("subCategory", subCategory),
    ):
        if value is None:
            continue
        try:
            # Glyphs only persists custom classifications with storage enabled.
            store_attribute = "store" + attribute_name[0].upper() + attribute_name[1:]
            setattr(target_glyph, store_attribute, True)
            setattr(target_glyph, attribute_name, str(value))
            changed.append(attribute_name)
        except Exception as error:
            raise RuntimeError(
                "%s: could not set %s to %s: %s"
                % (glyph, attribute_name, value, error)
            )

    log("%s: set glyph metadata %s." % (
        glyph,
        ", ".join(changed) if changed else "(none)",
    ), verbose)
    return len(changed)


def action_mirror_source_glyph(font, verbose=False, glyph=None, sourceGlyph=None, sidebearingKey=None, **_kwargs):
    target = font.glyphs[glyph]
    if sidebearingKey:
        target.leftMetricsKey = sidebearingKey
        target.rightMetricsKey = sidebearingKey
    for layer in target.layers:
        source = font.glyphs[sourceGlyph].layers[layer.layerId]
        component = GSComponent(sourceGlyph)
        layer.shapes.append(component)
        disable_component_alignment(component)
        if not set_component_transform(component, (-1, 0, 0, 1, source.width, 0)):
            raise RuntimeError("Could not mirror " + sourceGlyph)
        layer.width = source.width


def action_build_logical_connective(font, verbose=False, glyph=None, sourceGlyph=None,
                                   unicode=None, flip=False, **_kwargs):
    target = font.glyphs[glyph]
    source = font.glyphs[sourceGlyph]
    axis = smart_axis_for_name(source, "height")
    key = axis_identifier(axis)
    target.unicode = unicode
    for layer in target.layers:
        master = master_for_layer(font, layer)
        regular = source.layers[master.id]
        lows = [pole for pole in source.layers if pole.associatedMasterId == master.id
                and dict(layer_attribute(pole, "coordinates") or {}).get(key) == -100]
        if len(lows) != 1:
            raise ValueError(f"{master.name}: expected one height=-100 layer in {sourceGlyph}")
        low_height = lows[0].bounds.size.height
        regular_height = regular.bounds.size.height
        height = master.xHeight
        if not low_height <= height < regular_height:
            raise ValueError(f"{master.name}: x-height is outside the fitted range")
        value = -100 * (regular_height - height) / (regular_height - low_height)
        component = GSComponent(sourceGlyph)
        layer.shapes.append(component)
        disable_component_alignment(component)
        component.smartComponentValues[key] = value
        bounds = component.bounds
        sign = -1 if flip else 1
        offset = bounds.origin.y + bounds.size.height if flip else -bounds.origin.y
        if not set_component_transform(component, (1, 0, 0, sign, 0, offset)):
            raise ValueError(f"{master.name}: could not position {glyph}")
        layer.width = regular.width
        bounds = layer.bounds
        if abs(bounds.origin.y) > 1 or abs(bounds.origin.y + bounds.size.height - height) > 1:
            raise ValueError(f"{master.name}: {glyph} does not span baseline to x-height")


def action_build_subset(font, verbose=False, glyph=None, sourceGlyph="union", unicode=None,
                        mirror=False, double=False, doubleOffset=120, **_kwargs):
    """Rotate union clockwise; centre ink on the math axis; mirror or duplicate as requested."""
    target = glyph_for_name(font, glyph)
    source = glyph_for_name(font, sourceGlyph)
    if target is None or source is None:
        raise ValueError("Missing subset target/source")
    target.unicode = unicode
    target.category = "Symbol"
    target.subCategory = "Math"
    for layer in target.layers:
        if source.layers[layer.layerId] is None:
            raise ValueError("Missing source layer " + str(layer.layerId))
    for layer in target.layers:
        axis = math_axis_for_layer(font, layer)
        src = source.layers[layer.layerId]
        component = GSComponent(sourceGlyph)
        layer.shapes.append(component)
        disable_component_alignment(component)
        set_component_transform(component, (0, -1, 1, 0, 0, 0))
        bounds = component.bounds
        left = float(src.LSB)
        right = float(src.RSB)
        tx = left - bounds.origin.x
        ty = axis - bounds.origin.y - bounds.size.height / 2
        set_component_transform(component, (0, -1, 1, 0, tx, ty))
        width = left + bounds.size.width + right
        if double:
            offset = float(doubleOffset)
            other = GSComponent(sourceGlyph)
            layer.shapes.append(other)
            disable_component_alignment(other)
            set_component_transform(other, (0, -1, 1, 0, tx + offset, ty))
            width += offset
        if mirror:
            for comp in layer.components:
                a, b, c, d, x, y = comp.transform
                set_component_transform(comp, (-a, b, -c, d, width-x, y))
        layer.width = width
        # Native components can quantize the transform; correct against the
        # final layer bounds after setting the advance and both components.
        for attempt in range(3):
            ink = layer.bounds
            correction = axis - (ink.origin.y + ink.size.height / 2)
            if abs(correction) <= .51:
                break
            for comp in layer.components:
                x, y = comp.position
                comp.position = NSMakePoint(x, y + correction)
        ink = layer.bounds
        error = ink.origin.y + ink.size.height / 2 - axis
        if abs(error) > .51:
            raise ValueError("%s/%s: axis=%s, center=%s, error=%s" %
                             (glyph, layer.layerId, axis,
                              ink.origin.y + ink.size.height / 2, error))


def action_build_equivalence(font, verbose=False, glyph=None, **_kwargs):
    target = font.glyphs[glyph]
    target.unicode = "2261"
    target.leftMetricsKey = "=equal"
    target.rightMetricsKey = "=equal"
    for layer in target.layers:
        equal = font.glyphs["equal"].layers[layer.layerId]
        bars = sorted(equal.components, key=lambda bar: bar.bounds.origin.y)
        if len(bars) != 2 or any(bar.componentName != "_smart.minus" for bar in bars):
            raise ValueError("Expected two _smart.minus components in equal")
        bottom, top = bars
        height = bottom.bounds.size.height
        gap = top.bounds.origin.y - bottom.bounds.origin.y - height
        axis = math_axis_for_layer(font, layer)
        for index in (-1, 0, 1):
            bar = bottom.copy()
            bar.automaticAlignment = False
            x, y = bottom.position
            shift = axis - height / 2 - bottom.bounds.origin.y + index * (gap + height)
            bar.position = NSMakePoint(x, y + shift)
            layer.shapes.append(bar)
        layer.LSB = equal.LSB
        layer.RSB = equal.RSB


def action_arrange_ellipsis(font, verbose=False, glyph=None, diagonal=False, unicode=None, **_kwargs):
    target = font.glyphs[glyph]
    target.unicode = unicode
    target.leftMetricsKey = "=equal"
    target.rightMetricsKey = "=equal"
    for layer in target.layers:
        source = font.glyphs["ellipsis"].layers[layer.layerId]
        equal = font.glyphs["equal"].layers[layer.layerId]
        dots = list(source.components)
        if len(dots) != 3 or len(layer.shapes):
            raise ValueError("Expected three source dots and an empty destination")
        centers = [dot.bounds.origin.x + dot.bounds.size.width / 2 for dot in dots]
        axis = equal.bounds.origin.y + equal.bounds.size.height / 2
        factor = math.sqrt(0.5) if diagonal else 1
        for dot, center in zip(dots, centers):
            offset = (center - centers[1]) * factor
            copy = dot.copy()
            copy.automaticAlignment = False
            x, y = dot.position
            cy = dot.bounds.origin.y + dot.bounds.size.height / 2
            copy.position = NSMakePoint(x - center + (offset if diagonal else 0),
                                        y + axis - offset - cy)
            layer.shapes.append(copy)
        layer.LSB = equal.LSB
        layer.RSB = equal.RSB


def action_add_component(font, verbose=False, glyph=None, component=None, deferUpdates=False, **_kwargs):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    changed = 0
    for layer in target_glyph.layers:
        with defer_component_alignment(layer) if deferUpdates else nullcontext():
            if append_component_to_layer(layer, component):
                changed += 1
    log("%s: added component %s to %i layer(s)." % (glyph, component, changed), verbose)
    return changed


def action_add_components(font, verbose=False, glyph=None, components=None, **_kwargs):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if isinstance(components, str):
        components = [components]
    changed = 0
    for layer in target_glyph.layers:
        for component in components:
            if append_component_to_layer(layer, component):
                changed += 1
    log("%s: added %i component instance(s) on each layer (%i total)." % (
        glyph,
        len(components or []),
        changed,
    ), verbose)
    return changed


def action_set_component_anchor(
    font,
    verbose=False,
    glyph=None,
    component=None,
    anchor=None,
    componentIndices=None,
    **_kwargs
):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if not component:
        raise RuntimeError("%s: setComponentAnchor requires a component name." % glyph)
    if not anchor:
        raise RuntimeError("%s: setComponentAnchor requires an anchor name." % glyph)

    changed = 0
    missing = 0
    for layer in target_glyph.layers:
        matching_components = [
            item for index, item in enumerate(layer_components(layer))
            if component_name(item) == component
            and (componentIndices is None or index in componentIndices)
        ]
        if not matching_components:
            missing += 1
            continue
        for item in matching_components:
            try:
                item.anchor = str(anchor)
                changed += 1
            except Exception as error:
                raise RuntimeError(
                    "%s: could not set anchor %s on component %s: %s"
                    % (glyph, anchor, component, error)
                )

    log("%s: set anchor %s on %i %s component(s)%s." % (
        glyph,
        anchor,
        changed,
        component,
        "; missing on %i layer(s)" % missing if missing else "",
    ), verbose)
    return changed


def action_disable_component_alignment(font, verbose=False, glyph=None, components=None, enabled=True, **_kwargs):
    if not boolean_value(enabled):
        log("%s: automatic alignment left enabled." % glyph, verbose)
        return 0

    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if isinstance(components, str):
        components = [components]
    wanted_components = set(components or [])
    changed = 0
    for layer in target_glyph.layers:
        for component in layer_components(layer):
            if wanted_components and component_name(component) not in wanted_components:
                continue
            if disable_component_alignment(component):
                changed += 1
    log("%s: disabled automatic alignment on %i component(s)%s." % (
        glyph,
        changed,
        " matching %s" % ", ".join(components) if components else "",
    ), verbose)
    return changed


def action_enable_component_alignment(font, verbose=False, glyph=None, components=None, variantCount=0, **_kwargs):
    count = float(variantCount)
    if not math.isfinite(count) or count < 0 or not count.is_integer():
        raise RuntimeError("%s: variantCount must be a non-negative integer." % glyph)
    names = variant_names(glyph, int(count))
    targets = [glyph_for_name(font, name) for name in names]
    for name, target in zip(names, targets):
        if target is None:
            raise RuntimeError("Missing glyph: %s" % name)
    if isinstance(components, str):
        components = [components]
    wanted_components = set(components or [])
    changed = 0
    for target_glyph in targets:
        for layer in target_glyph.layers:
            for component in layer_components(layer):
                if wanted_components and component_name(component) not in wanted_components:
                    continue
                if enable_component_alignment(component):
                    changed += 1
    log("%s: enabled automatic alignment on %i component(s)%s." % (
        glyph,
        changed,
        " matching %s" % ", ".join(components) if components else "",
    ), verbose)
    return changed


def action_set_component_position(
    font,
    verbose=False,
    glyph=None,
    componentIndex=None,
    x=None,
    y=None,
    xMultiplier=1,
    yMultiplier=1,
    disableAlignment=True,
    **_kwargs
):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if componentIndex is None:
        raise RuntimeError("%s: componentIndex is required." % glyph)

    index = int(clean_number(componentIndex))
    changed = 0
    for layer in target_glyph.layers:
        layer_x = resolve_master_value(x, font, layer)
        layer_y = resolve_master_value(y, font, layer)
        layer_x_multiplier = resolve_master_value(xMultiplier, font, layer)
        layer_y_multiplier = resolve_master_value(yMultiplier, font, layer)
        x_value = None if layer_x is None else clean_number(layer_x) * clean_number(layer_x_multiplier)
        y_value = None if layer_y is None else clean_number(layer_y) * clean_number(layer_y_multiplier)
        components = layer_components(layer)
        try:
            component = components[index]
        except Exception:
            raise RuntimeError(
                "%s/%s: component index %i does not exist."
                % (glyph, layer_label(layer), index)
            )
        if boolean_value(disableAlignment):
            disable_component_alignment(component)
        a, b, c, d, tx, ty = transform_values(component)
        new_tx = tx if x_value is None else x_value
        new_ty = ty if y_value is None else y_value
        if not set_component_transform(component, (a, b, c, d, new_tx, new_ty)):
            raise RuntimeError(
                "%s/%s: could not position component index %i."
                % (glyph, layer_label(layer), index)
            )
        changed += 1
    log(
        "%s: positioned component index %i at x=%s y=%s on %i layer(s)."
        % (glyph, index, x_value, y_value, changed),
        verbose,
    )
    return changed


def action_add_anchor_at_right_edge_component_midpoint(
    font,
    verbose=False,
    glyph=None,
    anchor=None,
    componentIndex=None,
    **_kwargs
):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if not anchor:
        raise RuntimeError("%s: anchor is required." % glyph)
    if componentIndex is None:
        raise RuntimeError("%s: componentIndex is required." % glyph)

    index = int(clean_number(componentIndex))
    changed = 0
    for layer in target_glyph.layers:
        components = layer_components(layer)
        try:
            component = components[index]
        except Exception:
            raise RuntimeError(
                "%s/%s: component index %i does not exist."
                % (glyph, layer_label(layer), index)
            )

        _min_y, _max_y, center_y = bounds_y_values(component)
        if center_y is None:
            raise RuntimeError(
                "%s/%s: component index %i has no bounds."
                % (glyph, layer_label(layer), index)
            )

        width = layer_width(layer)
        rsb = safe_call(getattr(layer, "RSB", None))
        try:
            right_edge = float(width) - float(rsb)
        except Exception:
            raise RuntimeError(
                "%s/%s: could not calculate right edge from width and RSB."
                % (glyph, layer_label(layer))
            )

        if not set_layer_anchor(layer, anchor, (right_edge, center_y)):
            raise RuntimeError(
                "%s/%s: could not set anchor %s."
                % (glyph, layer_label(layer), anchor)
            )
        changed += 1

    log(
        "%s: set anchor %s at the right edge and component index %i bounds midpoint on %i layer(s)."
        % (glyph, anchor, index, changed),
        verbose,
    )
    return changed


def action_add_anchor_at_advance_width_component_midpoint(
    font,
    verbose=False,
    glyph=None,
    anchor=None,
    componentIndex=None,
    **_kwargs
):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if not anchor:
        raise RuntimeError("%s: anchor is required." % glyph)
    if componentIndex is None:
        raise RuntimeError("%s: componentIndex is required." % glyph)

    index = int(clean_number(componentIndex))
    changed = 0
    for layer in target_glyph.layers:
        components = layer_components(layer)
        try:
            component = components[index]
        except Exception:
            raise RuntimeError(
                "%s/%s: component index %i does not exist."
                % (glyph, layer_label(layer), index)
            )

        _min_y, _max_y, center_y = bounds_y_values(component)
        if center_y is None:
            raise RuntimeError(
                "%s/%s: component index %i has no bounds."
                % (glyph, layer_label(layer), index)
            )
        width = layer_width(layer)
        if width is None:
            raise RuntimeError(
                "%s/%s: layer has no width."
                % (glyph, layer_label(layer))
            )

        if not set_layer_anchor(layer, anchor, (width, center_y)):
            raise RuntimeError(
                "%s/%s: could not set anchor %s."
                % (glyph, layer_label(layer), anchor)
            )
        changed += 1

    log(
        "%s: set anchor %s at the advance-width edge and component index %i bounds midpoint on %i layer(s)."
        % (glyph, anchor, index, changed),
        verbose,
    )
    return changed


def action_add_anchor_at_x_component_midpoint(
    font,
    verbose=False,
    glyph=None,
    anchor=None,
    componentIndex=None,
    x=0,
    **_kwargs
):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if not anchor:
        raise RuntimeError("%s: anchor is required." % glyph)
    if componentIndex is None:
        raise RuntimeError("%s: componentIndex is required." % glyph)

    index = int(clean_number(componentIndex))
    x_value = clean_number(x)
    changed = 0
    for layer in target_glyph.layers:
        components = layer_components(layer)
        try:
            component = components[index]
        except Exception:
            raise RuntimeError(
                "%s/%s: component index %i does not exist."
                % (glyph, layer_label(layer), index)
            )

        _min_y, _max_y, center_y = bounds_y_values(component)
        if center_y is None:
            raise RuntimeError(
                "%s/%s: component index %i has no bounds."
                % (glyph, layer_label(layer), index)
            )

        if not set_layer_anchor(layer, anchor, (x_value, center_y)):
            raise RuntimeError(
                "%s/%s: could not set anchor %s."
                % (glyph, layer_label(layer), anchor)
            )
        changed += 1

    log(
        "%s: set anchor %s at x=%s and component index %i bounds midpoint on %i layer(s)."
        % (glyph, anchor, x_value, index, changed),
        verbose,
    )
    return changed


def action_add_anchor_at_x_shifted_source_bounds_midpoint(
    font,
    verbose=False,
    glyph=None,
    anchor=None,
    componentIndex=None,
    sourceGlyph=None,
    x=0,
    **_kwargs
):
    target_glyph = glyph_for_name(font, glyph)
    source_glyph = glyph_for_name(font, sourceGlyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if source_glyph is None:
        raise RuntimeError("Missing source glyph: %s" % sourceGlyph)
    if not anchor:
        raise RuntimeError("%s: anchor is required." % glyph)
    if componentIndex is None:
        raise RuntimeError("%s: componentIndex is required." % glyph)

    index = int(clean_number(componentIndex))
    x_value = clean_number(x)
    changed = 0
    for layer in target_glyph.layers:
        components = layer_components(layer)
        try:
            component = components[index]
        except Exception:
            raise RuntimeError(
                "%s/%s: component index %i does not exist."
                % (glyph, layer_label(layer), index)
            )

        source_layer = matching_layer(source_glyph, layer)
        if source_layer is None:
            raise RuntimeError(
                "%s/%s: no matching layer in source glyph %s."
                % (glyph, layer_label(layer), sourceGlyph)
            )
        _min_y, _max_y, source_center_y = bounds_y_values(source_layer)
        if source_center_y is None:
            raise RuntimeError(
                "%s/%s: source glyph %s has no bounds."
                % (glyph, layer_label(layer), sourceGlyph)
            )

        _a, _b, _c, _d, _tx, component_y = transform_values(component)
        anchor_y = component_y + source_center_y
        if not set_layer_anchor(layer, anchor, (x_value, anchor_y)):
            raise RuntimeError(
                "%s/%s: could not set anchor %s."
                % (glyph, layer_label(layer), anchor)
            )
        changed += 1

    log(
        "%s: set anchor %s at x=%s to the midpoint of %s bounds shifted by component index %i on %i layer(s)."
        % (glyph, anchor, x_value, sourceGlyph, index, changed),
        verbose,
    )
    return changed


def action_add_anchor_at_right_edge_shifted_source_bounds_midpoint(
    font,
    verbose=False,
    glyph=None,
    anchor=None,
    componentIndex=None,
    sourceGlyph=None,
    **_kwargs
):
    target_glyph = glyph_for_name(font, glyph)
    source_glyph = glyph_for_name(font, sourceGlyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if source_glyph is None:
        raise RuntimeError("Missing source glyph: %s" % sourceGlyph)
    if not anchor:
        raise RuntimeError("%s: anchor is required." % glyph)
    if componentIndex is None:
        raise RuntimeError("%s: componentIndex is required." % glyph)

    index = int(clean_number(componentIndex))
    changed = 0
    for layer in target_glyph.layers:
        components = layer_components(layer)
        try:
            component = components[index]
        except Exception:
            raise RuntimeError(
                "%s/%s: component index %i does not exist."
                % (glyph, layer_label(layer), index)
            )

        source_layer = matching_layer(source_glyph, layer)
        if source_layer is None:
            raise RuntimeError(
                "%s/%s: no matching layer in source glyph %s."
                % (glyph, layer_label(layer), sourceGlyph)
            )
        _min_y, _max_y, source_center_y = bounds_y_values(source_layer)
        if source_center_y is None:
            raise RuntimeError(
                "%s/%s: source glyph %s has no bounds."
                % (glyph, layer_label(layer), sourceGlyph)
            )

        width = layer_width(layer)
        rsb = safe_call(getattr(layer, "RSB", None))
        try:
            right_edge = float(width) - float(rsb)
        except Exception:
            raise RuntimeError(
                "%s/%s: could not calculate right edge from width and RSB."
                % (glyph, layer_label(layer))
            )

        _a, _b, _c, _d, _tx, component_y = transform_values(component)
        anchor_y = component_y + source_center_y
        if not set_layer_anchor(layer, anchor, (right_edge, anchor_y)):
            raise RuntimeError(
                "%s/%s: could not set anchor %s."
                % (glyph, layer_label(layer), anchor)
            )
        changed += 1

    log(
        "%s: set anchor %s at the right edge and the midpoint of %s bounds shifted by component index %i on %i layer(s)."
        % (glyph, anchor, sourceGlyph, index, changed),
        verbose,
    )
    return changed


def action_place_component_sequence_by_widths(
    font,
    verbose=False,
    glyph=None,
    components=None,
    enabled=False,
    **_kwargs
):
    if not boolean_value(enabled):
        log("%s: width-based component placement skipped." % glyph, verbose)
        return 0

    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if isinstance(components, str):
        components = [components]

    changed = 0
    skipped = 0
    for layer in target_glyph.layers:
        sequence = ordered_components_for_sequence(layer, components)
        if len(sequence) != len(components or []):
            skipped += 1
            continue

        x_offset = 0.0
        for component in sequence:
            a, b, c, d, _tx, ty = transform_values(component)
            if set_component_transform(component, (a, b, c, d, x_offset, ty)):
                changed += 1
            source_layer = component_source_layer(font, component, layer)
            width = layer_width(source_layer) if source_layer is not None else None
            if width is None:
                skipped += 1
                width = 0.0
            x_offset += width
        set_layer_metric(layer, "width", x_offset)

    log("%s: placed %i component(s) by source widths%s." % (
        glyph,
        changed,
        "; skipped %i layer(s)/width(s)" % skipped if skipped else "",
    ), verbose)
    return changed


def action_align_component_sequence_anchors(
    font,
    verbose=False,
    glyph=None,
    components=None,
    enabled=False,
    autoMatching=True,
    matchingAnchors=None,
    exitAnchors=None,
    entryAnchors=None,
    **_kwargs
):
    use_named_exit_entry = boolean_value(enabled)
    use_auto_matching = boolean_value(autoMatching)
    if not use_named_exit_entry and not use_auto_matching:
        log("%s: anchor alignment skipped." % glyph, verbose)
        return 0

    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if isinstance(components, str):
        components = [components]
    if isinstance(exitAnchors, str):
        exitAnchors = [exitAnchors]
    if isinstance(entryAnchors, str):
        entryAnchors = [entryAnchors]
    exitAnchors = exitAnchors or ["#exit", "exit"]
    entryAnchors = entryAnchors or ["#entry", "entry"]

    changed = 0
    skipped = 0
    auto_matched = 0
    for layer in target_glyph.layers:
        sequence = ordered_components_for_sequence(layer, components)
        if len(sequence) < 2:
            skipped += 1
            continue

        for previous_component, next_component in zip(sequence[:-1], sequence[1:]):
            previous_layer = component_source_layer(font, previous_component, layer)
            next_layer = component_source_layer(font, next_component, layer)
            if previous_layer is None or next_layer is None:
                skipped += 1
                continue

            exit_xy = None
            entry_xy = None
            if use_named_exit_entry:
                exit_xy = effective_layer_anchor_xy(font, previous_layer, exitAnchors)
                entry_xy = effective_layer_anchor_xy(font, next_layer, entryAnchors)
            if (exit_xy is None or entry_xy is None) and use_auto_matching:
                exit_xy, entry_xy = first_matching_anchor_pair(
                    font,
                    previous_layer,
                    next_layer,
                    matchingAnchors,
                )
                if exit_xy is not None and entry_xy is not None:
                    auto_matched += 1
            if exit_xy is None or entry_xy is None:
                skipped += 1
                continue

            exit_target_xy = transformed_point(previous_component, exit_xy)
            if move_component_local_point_to(next_component, entry_xy, exit_target_xy):
                changed += 1
            else:
                skipped += 1

    log("%s: aligned %i component pair(s) by anchors%s." % (
        glyph,
        changed,
        "; auto-matched %i; skipped %i" % (auto_matched, skipped) if auto_matched or skipped else "",
    ), verbose)
    return changed


def action_align_component_midpoint_to_math_axis(
    font,
    verbose=False,
    glyph=None,
    components=None,
    enabled=False,
    anchorName="center",
    disableAlignment=True,
    **_kwargs
):
    if not boolean_value(enabled):
        log("%s: center midpoint math-axis alignment skipped." % glyph, verbose)
        return 0

    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if isinstance(components, str):
        components = [components]
    if len(components or []) != 2:
        raise RuntimeError("%s: midpoint math-axis alignment needs exactly two components." % glyph)

    changed = 0
    skipped = 0
    for layer in target_glyph.layers:
        layer_label = layer_name(layer) or layer_id(layer) or "<unnamed layer>"
        sequence = ordered_components_for_sequence(layer, components)
        if len(sequence) != 2:
            log("%s/%s: midpoint skipped, found %i matching component(s), expected 2." % (
                glyph,
                layer_label,
                len(sequence),
            ), verbose)
            skipped += 1
            continue

        anchor_positions = []
        debug_records = []
        for component in sequence:
            component_label = component_name(component) or "<unnamed component>"
            source_layer = component_source_layer(font, component, layer)
            if source_layer is None:
                debug_records.append("%s: missing source layer" % component_label)
                break
            local_xy = effective_layer_anchor_xy(font, source_layer, [anchorName])
            if local_xy is None:
                debug_records.append("%s/%s: missing anchor %s" % (
                    component_label,
                    layer_name(source_layer) or layer_id(source_layer) or "<unnamed source layer>",
                    anchorName,
                ))
                break
            transformed_xy = transformed_point(component, local_xy)
            anchor_positions.append(transformed_xy)
            debug_records.append("%s/%s: local %s -> placed %s" % (
                component_label,
                layer_name(source_layer) or layer_id(source_layer) or "<unnamed source layer>",
                format_xy(local_xy),
                format_xy(transformed_xy),
            ))
        if len(anchor_positions) != 2:
            log("%s/%s: midpoint skipped; %s." % (
                glyph,
                layer_label,
                "; ".join(debug_records) if debug_records else "no anchor records",
            ), verbose)
            skipped += 1
            continue

        midpoint_y = (anchor_positions[0][1] + anchor_positions[1][1]) / 2.0
        math_axis = math_axis_for_layer(font, layer)
        dy = math_axis - midpoint_y
        log("%s/%s: %s; midpointY %.3f, mathAxis %.3f, dy %.3f." % (
            glyph,
            layer_label,
            "; ".join(debug_records),
            midpoint_y,
            math_axis,
            dy,
        ), verbose)
        if abs(dy) < 0.0001:
            continue

        moved = 0
        for component in sequence:
            if boolean_value(disableAlignment):
                disable_component_alignment(component)
            if move_component_by(component, dy=dy):
                moved += 1
        if moved:
            changed += moved
        else:
            skipped += 1

    log("%s: moved %i component(s) to center midpoint on math axis%s." % (
        glyph,
        changed,
        "; skipped %i layer(s)" % skipped if skipped else "",
    ), verbose)
    return changed


def action_align_component_anchors_to_math_axis(
    font,
    verbose=False,
    glyph=None,
    components=None,
    anchorNames=None,
    targetAnchorName=None,
    writeAnchor=False,
    disableAlignment=True,
    **_kwargs
):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if isinstance(components, str):
        components = [components]
    if isinstance(anchorNames, str):
        anchorNames = [anchorNames]
    anchorNames = anchorNames or ["#entry", "#exit"]
    wanted_components = set(components or [])

    changed = 0
    anchors_written = 0
    skipped = 0
    for layer in target_glyph.layers:
        layer_label = layer_name(layer) or layer_id(layer) or "<unnamed layer>"
        for component in layer_components(layer):
            if wanted_components and component_name(component) not in wanted_components:
                continue
            source_layer = component_source_layer(font, component, layer)
            if source_layer is None:
                skipped += 1
                continue
            local_xy = effective_layer_anchor_xy(font, source_layer, anchorNames)
            if local_xy is None:
                log("%s/%s: anchor-to-axis skipped; %s missing %s." % (
                    glyph,
                    layer_label,
                    component_name(component) or "<unnamed component>",
                    ", ".join(anchorNames),
                ), verbose)
                skipped += 1
                continue

            target_xy = transformed_point(component, local_xy)
            math_axis = math_axis_for_layer(font, layer)
            dy = math_axis - target_xy[1]
            if abs(dy) > 0.0001:
                if boolean_value(disableAlignment):
                    disable_component_alignment(component)
                if move_component_by(component, dy=dy):
                    changed += 1
                    target_xy = transformed_point(component, local_xy)
                else:
                    skipped += 1
                    continue

            if boolean_value(writeAnchor):
                anchor_name_to_write = targetAnchorName or anchorNames[0]
                if set_layer_anchor(layer, anchor_name_to_write, target_xy):
                    anchors_written += 1
                else:
                    skipped += 1

    log("%s: moved %i component(s) so anchors sit on math axis; wrote %i anchor(s)%s." % (
        glyph,
        changed,
        anchors_written,
        "; skipped %i" % skipped if skipped else "",
    ), verbose)
    return dict(changed=changed, anchors=anchors_written, skipped=skipped)


def action_align_component_bottom_to_descender(
    font,
    verbose=False,
    glyph=None,
    components=None,
    enabled=True,
    disableAlignment=True,
    **_kwargs
):
    if not boolean_value(enabled):
        log("%s: component bottom descender alignment skipped." % glyph, verbose)
        return 0

    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if isinstance(components, str):
        components = [components]
    wanted_components = set(components or [])

    changed = 0
    skipped = 0
    for layer in target_glyph.layers:
        descender = descender_for_layer(font, layer)
        for component in layer_components(layer):
            if wanted_components and component_name(component) not in wanted_components:
                continue
            min_y, _max_y, _center_y = bounds_y_values(component)
            if min_y is None:
                skipped += 1
                continue
            dy = descender - min_y
            if abs(dy) < 0.0001:
                continue
            if boolean_value(disableAlignment):
                disable_component_alignment(component)
            if move_component_by(component, dy=dy):
                changed += 1
            else:
                skipped += 1

    log("%s: moved %i component(s) so bounds bottoms sit on descender%s." % (
        glyph,
        changed,
        "; skipped %i" % skipped if skipped else "",
    ), verbose)
    return changed


def action_align_component_bottom_to_baseline(
    font,
    verbose=False,
    glyph=None,
    components=None,
    baseline=0,
    variantCount=0,
    enabled=True,
    disableAlignment=True,
    requireAll=False,
    **_kwargs
):
    """Translate final component bounds to the baseline, including size variants."""
    if not boolean_value(enabled):
        return 0
    count = float(variantCount)
    if not math.isfinite(count) or count < 0 or not count.is_integer():
        raise RuntimeError("%s: variantCount must be a non-negative integer." % glyph)
    names = variant_names(glyph, int(count))
    targets = [glyph_for_name(font, name) for name in names]
    for name, target in zip(names, targets):
        if target is None:
            raise RuntimeError("Missing glyph: %s" % name)
    if isinstance(components, str):
        components = [components]
    wanted_components = set(components or [])
    changed = 0
    skipped = 0
    for target_glyph in targets:
        for layer in target_glyph.layers:
            layer_baseline = float(resolve_master_value(baseline, font, layer))
            for component in layer_components(layer):
                if wanted_components and component_name(component) not in wanted_components:
                    continue
                if boolean_value(disableAlignment):
                    disable_component_alignment(component)
                min_y, _max_y, _center_y = bounds_y_values(component)
                if min_y is None:
                    skipped += 1
                    continue
                dy = layer_baseline - min_y
                if abs(dy) < 0.0001:
                    continue
                if translate_component_y(component, dy):
                    changed += 1
                else:
                    skipped += 1
    if boolean_value(requireAll) and skipped:
        raise RuntimeError("%s: could not align %i component(s) to the baseline." % (glyph, skipped))
    log("%s: moved %i component(s) so bounds bottoms sit on baseline %s%s." % (
        glyph,
        changed,
        baseline,
        "; skipped %i" % skipped if skipped else "",
    ), verbose)
    return changed


def action_align_component_bottom_to_baseline_and_anchor_x(
    font,
    verbose=False,
    glyph=None,
    components=None,
    componentAnchor=None,
    referenceGlyph=None,
    referenceAnchor=None,
    baseline=0,
    disableAlignment=True,
    **_kwargs
):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    reference_glyph = glyph_for_name(font, referenceGlyph)
    if reference_glyph is None:
        raise RuntimeError("Missing reference glyph: %s" % referenceGlyph)
    if isinstance(components, str):
        components = [components]
    wanted_components = set(components or [])
    component_anchor_names = (
        [componentAnchor] if isinstance(componentAnchor, str) else list(componentAnchor or [])
    )
    reference_anchor_names = (
        [referenceAnchor] if isinstance(referenceAnchor, str) else list(referenceAnchor or [])
    )
    if not component_anchor_names:
        raise RuntimeError("%s: componentAnchor is required." % glyph)
    if not reference_anchor_names:
        raise RuntimeError("%s: referenceAnchor is required." % glyph)

    changed = 0
    for layer in target_glyph.layers:
        layer_label = layer_name(layer) or layer_id(layer) or "<unnamed layer>"
        reference_layer = matching_layer(reference_glyph, layer)
        if reference_layer is None:
            raise RuntimeError(
                "%s/%s: no matching layer in %s."
                % (glyph, layer_label, referenceGlyph)
            )
        reference_xy = effective_layer_anchor_xy(
            font, reference_layer, reference_anchor_names
        )
        if reference_xy is None:
            raise RuntimeError(
                "%s/%s: %s is missing anchor %s."
                % (glyph, layer_label, referenceGlyph, ", ".join(reference_anchor_names))
            )

        matched = 0
        for component in layer_components(layer):
            if wanted_components and component_name(component) not in wanted_components:
                continue
            matched += 1
            source_layer = component_source_layer(font, component, layer)
            if source_layer is None:
                raise RuntimeError(
                    "%s/%s: component %s has no matching source layer."
                    % (glyph, layer_label, component_name(component) or "<unnamed>")
                )
            local_anchor_xy = effective_layer_anchor_xy(
                font, source_layer, component_anchor_names
            )
            if local_anchor_xy is None:
                raise RuntimeError(
                    "%s/%s: component %s is missing effective anchor %s."
                    % (
                        glyph,
                        layer_label,
                        component_name(component) or "<unnamed>",
                        ", ".join(component_anchor_names),
                    )
                )
            component_anchor_xy = transformed_point(component, local_anchor_xy)
            min_y, _max_y, _center_y = bounds_y_values(component)
            if min_y is None:
                raise RuntimeError(
                    "%s/%s: component %s has no bounds."
                    % (glyph, layer_label, component_name(component) or "<unnamed>")
                )
            dx = reference_xy[0] - component_anchor_xy[0]
            dy = float(baseline) - min_y
            if boolean_value(disableAlignment):
                disable_component_alignment(component)
            if not move_component_by(component, dx=dx, dy=dy):
                raise RuntimeError(
                    "%s/%s: could not translate component %s."
                    % (glyph, layer_label, component_name(component) or "<unnamed>")
                )
            changed += 1
        if matched == 0:
            raise RuntimeError(
                "%s/%s: no component matched %s."
                % (glyph, layer_label, ", ".join(components or []))
            )

    log(
        "%s: aligned %i component(s) to baseline %s and %s/%s anchor x."
        % (glyph, changed, baseline, referenceGlyph, ", ".join(reference_anchor_names)),
        verbose,
    )
    return changed


def action_align_component_pairs_by_anchors(
    font,
    verbose=False,
    glyph=None,
    components=None,
    pairs=None,
    disableAlignment=True,
    **_kwargs
):
    if not pairs:
        log("%s: explicit component pair alignment skipped." % glyph, verbose)
        return 0

    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if isinstance(components, str):
        components = [components]

    changed = 0
    skipped = 0
    for layer in target_glyph.layers:
        sequence = ordered_components_for_sequence(layer, components)
        for pair in pairs:
            try:
                component_indexes = list(pair.get("componentIndexes", []))
                base_index = int(component_indexes[0])
                mark_index = int(component_indexes[1])
            except Exception:
                skipped += 1
                continue
            if base_index >= len(sequence) or mark_index >= len(sequence):
                skipped += 1
                continue

            base_component = sequence[base_index]
            mark_component = sequence[mark_index]
            base_source = component_source_master_layer if boolean_value(pair.get("baseUseAssociatedMasterLayer")) else component_source_layer
            mark_source = component_source_master_layer if boolean_value(pair.get("markUseAssociatedMasterLayer")) else component_source_layer
            base_layer = base_source(font, base_component, layer)
            mark_layer = mark_source(font, mark_component, layer)
            if base_layer is None or mark_layer is None:
                skipped += 1
                continue

            base_anchor = pair.get("baseAnchor")
            mark_anchor = pair.get("markAnchor")
            base_component_names = pair.get("baseComponent") or pair.get("baseComponents")
            mark_component_names = pair.get("markComponent") or pair.get("markComponents")
            base_component_index = pair.get("baseComponentIndex")
            mark_component_index = pair.get("markComponentIndex")
            base_use_bounds_center = pair.get("baseUseBoundsCenter")
            mark_use_bounds_center = pair.get("markUseBoundsCenter")
            base_xy = effective_component_anchor_xy(
                font,
                base_layer,
                base_component_names,
                [base_anchor],
                base_component_index,
                base_use_bounds_center,
            )
            mark_xy = effective_component_anchor_xy(
                font,
                mark_layer,
                mark_component_names,
                [mark_anchor],
                mark_component_index,
                mark_use_bounds_center,
            )
            if base_xy is None or mark_xy is None:
                skipped += 1
                continue

            if boolean_value(disableAlignment):
                disable_component_alignment(mark_component)
            target_xy = transformed_point(base_component, base_xy)
            if move_component_local_point_to(mark_component, mark_xy, target_xy):
                changed += 1
            else:
                skipped += 1

    log("%s: aligned %i explicit component pair(s) by anchors%s." % (
        glyph,
        changed,
        "; skipped %i" % skipped if skipped else "",
    ), verbose)
    return changed


def action_flip_components(font, verbose=False, glyph=None, components=None, variantCount=0, requireAll=False, preserveVerticalPosition=False, **_kwargs):
    """Flip vertically about final bounds, optionally including .sXX variants."""
    count = float(variantCount)
    if not math.isfinite(count) or count < 0 or not count.is_integer():
        raise RuntimeError("%s: variantCount must be a non-negative integer." % glyph)
    names = variant_names(glyph, int(count))
    targets = [glyph_for_name(font, name) for name in names]
    for name, target in zip(names, targets):
        if target is None:
            raise RuntimeError("Missing glyph: %s" % name)
    if isinstance(components, str):
        components = [components]
    wanted_components = set(components or [])
    changed = 0
    skipped = 0
    for target_glyph in targets:
        for layer in target_glyph.layers:
            for component in layer_components(layer):
                if wanted_components and component_name(component) not in wanted_components:
                    continue
                # Disabling automatic alignment can move the component. Capture
                # its original center first when the recipe must retain placement.
                original_bounds = bounds_y_values(component) if boolean_value(preserveVerticalPosition) else None
                disable_component_alignment(component)
                if flip_component_across_horizontal_center(component, original_bounds):
                    changed += 1
                else:
                    skipped += 1
    if boolean_value(requireAll) and skipped:
        raise RuntimeError("%s: could not flip %i component(s)." % (glyph, skipped))
    log("%s: flipped %i component(s)%s." % (
        glyph,
        changed,
        "; skipped %i" % skipped if skipped else "",
    ), verbose)
    return changed


def action_flip_components_across_y_axis(font, verbose=False, glyph=None, components=None, variantCount=0, requireAll=False, **_kwargs):
    """Mirror components left-to-right, optionally including .sXX variants.

    Run after setting smart values, so each component is reflected about its
    own final bounds rather than inheriting the base glyph's reflection centre.
    """
    count = float(variantCount)
    if not math.isfinite(count) or count < 0 or not count.is_integer():
        raise RuntimeError("%s: variantCount must be a non-negative integer." % glyph)
    names = variant_names(glyph, int(count))
    targets = [glyph_for_name(font, name) for name in names]
    for name, target in zip(names, targets):
        if target is None:
            raise RuntimeError("Missing glyph: %s" % name)
    if isinstance(components, str):
        components = [components]
    wanted_components = set(components or [])
    changed = 0
    skipped = 0
    for target_glyph in targets:
        for layer in target_glyph.layers:
            for component in layer_components(layer):
                if wanted_components and component_name(component) not in wanted_components:
                    continue
                disable_component_alignment(component)
                if flip_component_across_vertical_center(component):
                    changed += 1
                else:
                    skipped += 1
    if boolean_value(requireAll) and skipped:
        raise RuntimeError("%s: could not mirror %i component(s)." % (glyph, skipped))
    log("%s: flipped %i component(s) across the y-axis%s." % (
        glyph,
        changed,
        "; skipped %i" % skipped if skipped else "",
    ), verbose)
    return changed


def action_flip_components_across_horizontal_line(
    font,
    verbose=False,
    glyph=None,
    components=None,
    y=0,
    anchorNames=None,
    checkAnchorY=False,
    useMathAxis=False,
    tolerance=0.001,
    **_kwargs
):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if isinstance(components, str):
        components = [components]
    if isinstance(anchorNames, str):
        anchorNames = [anchorNames]
    anchorNames = anchorNames or ["#entry"]
    wanted_components = set(components or [])
    changed = 0
    skipped = 0
    checked = 0
    for layer in target_glyph.layers:
        flip_y = math_axis_for_layer(font, layer) if boolean_value(useMathAxis) else float(y)
        for component in layer_components(layer):
            if wanted_components and component_name(component) not in wanted_components:
                continue
            source_layer = component_source_layer(font, component, layer)
            before_y = None
            local_anchor_xy = None
            if boolean_value(checkAnchorY):
                if source_layer is None:
                    raise RuntimeError("%s: component %s has no source layer for anchor check." % (
                        glyph,
                        component_name(component) or "<unnamed>",
                    ))
                local_anchor_xy = effective_layer_anchor_xy(font, source_layer, anchorNames)
                if local_anchor_xy is None:
                    raise RuntimeError("%s: component %s is missing anchor %s." % (
                        glyph,
                        component_name(component) or "<unnamed>",
                        ", ".join(anchorNames),
                    ))
                before_y = transformed_point(component, local_anchor_xy)[1]

            disable_component_alignment(component)
            if flip_component_across_horizontal_line(component, flip_y):
                changed += 1
            else:
                skipped += 1
                continue

            if boolean_value(checkAnchorY):
                after_y = transformed_point(component, local_anchor_xy)[1]
                if abs(after_y - before_y) > float(tolerance):
                    raise RuntimeError(
                        "%s: anchor %s y moved from %.3f to %.3f after horizontal flip." % (
                            glyph,
                            ", ".join(anchorNames),
                            before_y,
                            after_y,
                        )
                    )
                checked += 1

    log("%s: flipped %i component(s) across %s%s%s." % (
        glyph,
        changed,
        "each layer's math axis" if boolean_value(useMathAxis) else "y=%s" % y,
        "; checked %i anchor(s)" % checked if checked else "",
        "; skipped %i" % skipped if skipped else "",
    ), verbose)
    return changed


def action_rotate_components(font, verbose=False, glyph=None, components=None, degrees=0, variantCount=0, requireAll=False, angleFromLongEdge=False, **_kwargs):
    """Rotate each component about its final bounds, optionally including .sXX variants."""
    count = float(variantCount)
    if not math.isfinite(count) or count < 0 or not count.is_integer():
        raise RuntimeError("%s: variantCount must be a non-negative integer." % glyph)
    names = variant_names(glyph, int(count))
    targets = [glyph_for_name(font, name) for name in names]
    for name, target in zip(names, targets):
        if target is None:
            raise RuntimeError("Missing glyph: %s" % name)
    if isinstance(components, str):
        components = [components]
    wanted_components = set(components or [])
    changed = 0
    skipped = 0
    for target_glyph in targets:
        for layer in target_glyph.layers:
            for component in layer_components(layer):
                if wanted_components and component_name(component) not in wanted_components:
                    continue
                disable_component_alignment(component)
                rotation = degrees
                if angleFromLongEdge:
                    bounds = component.componentLayer.bounds
                    if bounds.size.height > bounds.size.width:
                        rotation -= 90
                if set_component_rotation_preserving_bbox_center(component, rotation):
                    changed += 1
                else:
                    skipped += 1
    if boolean_value(requireAll) and skipped:
        raise RuntimeError("%s: could not rotate %i component(s)." % (glyph, skipped))
    log("%s: rotated %i component(s) by %s degrees%s." % (
        glyph,
        changed,
        degrees,
        "; skipped %i" % skipped if skipped else "",
    ), verbose)
    return changed


def action_copy_layer_metrics(font, verbose=False, glyph=None, sourceGlyph=None, **_kwargs):
    target_glyph = glyph_for_name(font, glyph)
    source_glyph = glyph_for_name(font, sourceGlyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if source_glyph is None:
        raise RuntimeError("Missing source glyph: %s" % sourceGlyph)

    changed_layers = 0
    skipped_layers = 0
    for target_layer in target_glyph.layers:
        source_layer = matching_layer(source_glyph, target_layer)
        if source_layer is None:
            skipped_layers += 1
            continue
        copy_layer_metrics(source_layer, target_layer, sourceGlyph)
        changed_layers += 1
    log("%s: copied metrics from %s to %i layer(s)%s." % (
        glyph,
        sourceGlyph,
        changed_layers,
        "; skipped %i" % skipped_layers if skipped_layers else "",
    ), verbose)
    return changed_layers


def action_set_width_from_component(
    font,
    verbose=False,
    glyph=None,
    componentIndex=0,
    **_kwargs
):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)

    component_index = int(componentIndex)
    changed_layers = 0
    for target_layer in target_glyph.layers:
        components = layer_components(target_layer)
        if component_index < 0 or component_index >= len(components):
            raise RuntimeError(
                "%s/%s: component index %i is out of range."
                % (glyph, layer_name(target_layer), component_index)
            )

        component = components[component_index]
        source_glyph = component_glyph(font, component)
        source_layer = matching_layer(source_glyph, target_layer) if source_glyph is not None else None
        source_width = layer_width(source_layer) if source_layer is not None else None
        if source_width is None:
            raise RuntimeError(
                "%s/%s: could not read the width of component %i (%s)."
                % (
                    glyph,
                    layer_name(target_layer),
                    component_index,
                    component_name(component),
                )
            )

        set_layer_metrics_key(target_layer, "widthMetricsKey", None)
        set_layer_metrics_key(target_layer, "rightMetricsKey", None)
        if not set_layer_metric(target_layer, "width", clean_number(source_width)):
            raise RuntimeError(
                "%s/%s: could not set the layer width."
                % (glyph, layer_name(target_layer))
            )
        changed_layers += 1

    log(
        "%s: set width from component index %i on %i layer(s)."
        % (glyph, component_index, changed_layers),
        verbose,
    )
    return changed_layers


def action_set_side_metrics_from_component_sequence(
    font,
    verbose=False,
    glyph=None,
    components=None,
    leftGlyph=None,
    rightGlyph=None,
    enabled=True,
    **_kwargs
):
    if not boolean_value(enabled):
        log("%s: side metrics skipped." % glyph, verbose)
        return 0

    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if isinstance(components, str):
        components = [components]
    if not components:
        raise RuntimeError("%s: no components supplied for side metrics." % glyph)

    leftGlyph = leftGlyph or components[0]
    rightGlyph = rightGlyph or components[-1]
    left_key = "=%s" % leftGlyph
    right_key = "=%s" % rightGlyph
    layer_count = 0
    changed = 0
    for layer in target_glyph.layers:
        layer_count += 1
        if set_layer_metrics_key(layer, "leftMetricsKey", left_key):
            changed += 1
        if set_layer_metrics_key(layer, "rightMetricsKey", right_key):
            changed += 1
    log("%s: set LSB key %s and RSB key %s on %i layer(s)." % (
        glyph,
        left_key,
        right_key,
        layer_count,
    ), verbose)
    return changed


def action_set_side_bearings(font, verbose=False, glyph=None, left=None, right=None, **_kwargs):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    changed = 0
    layer_count = 0
    for layer in target_glyph.layers:
        layer_count += 1
        set_layer_metrics_key(layer, "leftMetricsKey", None)
        set_layer_metrics_key(layer, "rightMetricsKey", None)
        layer_left = resolve_master_value(left, font, layer)
        layer_right = resolve_master_value(right, font, layer)
        if layer_left is not None and set_layer_metric(layer, "LSB", clean_number(layer_left)):
            changed += 1
        if layer_right is not None and set_layer_metric(layer, "RSB", clean_number(layer_right)):
            changed += 1
    log("%s: set LSB=%s and RSB=%s on %i layer(s)." % (
        glyph,
        left,
        right,
        layer_count,
    ), verbose)
    return changed


def action_align_component_right_bounds_and_set_metrics(
    font,
    verbose=False,
    glyph=None,
    componentIndexes=None,
    **_kwargs
):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)

    if componentIndexes is not None:
        indexes = [int(index) for index in componentIndexes]
    else:
        indexes = None

    changed_layers = 0
    for layer in target_glyph.layers:
        all_components = layer_components(layer)
        selected = all_components if indexes is None else []
        if indexes is not None:
            for index in indexes:
                if index < 0 or index >= len(all_components):
                    raise RuntimeError(
                        "%s/%s: component index %i is out of range." % (
                            glyph,
                            layer_name(layer),
                            index,
                        )
                    )
                selected.append(all_components[index])
        if not selected:
            raise RuntimeError("%s/%s: no components to align." % (glyph, layer_name(layer)))

        first_component = selected[0]
        _first_min_x, first_right, _first_center_x = bounds_x_values(first_component)
        if first_right is None:
            raise RuntimeError(
                "%s/%s: first component has no bounds." % (glyph, layer_name(layer))
            )

        source_glyph = component_glyph(font, first_component)
        source_layer = matching_layer(source_glyph, layer) if source_glyph is not None else None
        source_lsb = safe_call(getattr(source_layer, "LSB", None)) if source_layer is not None else None
        if source_lsb is None:
            raise RuntimeError(
                "%s/%s: could not read the first component's layer LSB." % (
                    glyph,
                    layer_name(layer),
                )
            )
        source_lsb = float(source_lsb)

        for component in selected:
            _min_x, right, _center_x = bounds_x_values(component)
            if right is None:
                raise RuntimeError(
                    "%s/%s: component %s has no bounds." % (
                        glyph,
                        layer_name(layer),
                        component_name(component),
                    )
                )
            if not translate_component_x(component, first_right - right):
                raise RuntimeError(
                    "%s/%s: could not align component %s by its right bound." % (
                        glyph,
                        layer_name(layer),
                        component_name(component),
                    )
                )

        aligned_bounds = [bounds_x_values(component) for component in selected]
        group_left = min(values[0] for values in aligned_bounds if values[0] is not None)
        group_shift = source_lsb - group_left
        for component in selected:
            if not translate_component_x(component, group_shift):
                raise RuntimeError(
                    "%s/%s: could not move component %s to the requested LSB." % (
                        glyph,
                        layer_name(layer),
                        component_name(component),
                    )
                )

        common_right = first_right + group_shift
        set_layer_metrics_key(layer, "leftMetricsKey", None)
        set_layer_metrics_key(layer, "rightMetricsKey", None)
        if not set_layer_metric(layer, "width", clean_number(common_right)):
            raise RuntimeError("%s/%s: could not set layer width." % (glyph, layer_name(layer)))
        changed_layers += 1

    log(
        "%s: aligned component right bounds; set LSB from the first component and RSB=0 on %i layer(s)." % (
            glyph,
            changed_layers,
        ),
        verbose,
    )
    return changed_layers


def action_align_component_left_bounds_and_set_metrics(
    font,
    verbose=False,
    glyph=None,
    componentIndexes=None,
    metricsComponentIndex=0,
    **_kwargs
):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)

    if componentIndexes is not None:
        indexes = [int(index) for index in componentIndexes]
    else:
        indexes = None
    metricsComponentIndex = int(metricsComponentIndex)

    changed_layers = 0
    for layer in target_glyph.layers:
        all_components = layer_components(layer)
        selected = all_components if indexes is None else []
        if indexes is not None:
            for index in indexes:
                if index < 0 or index >= len(all_components):
                    raise RuntimeError(
                        "%s/%s: component index %i is out of range." % (
                            glyph,
                            layer_name(layer),
                            index,
                        )
                    )
                selected.append(all_components[index])
        if not selected:
            raise RuntimeError("%s/%s: no components to align." % (glyph, layer_name(layer)))
        if metricsComponentIndex < 0 or metricsComponentIndex >= len(all_components):
            raise RuntimeError(
                "%s/%s: metrics component index %i is out of range." % (
                    glyph,
                    layer_name(layer),
                    metricsComponentIndex,
                )
            )

        first_component = selected[0]
        first_left, _first_right, _first_center_x = bounds_x_values(first_component)
        if first_left is None:
            raise RuntimeError(
                "%s/%s: first component has no bounds." % (glyph, layer_name(layer))
            )

        metrics_component = all_components[metricsComponentIndex]
        source_glyph = component_glyph(font, metrics_component)
        source_layer = matching_layer(source_glyph, layer) if source_glyph is not None else None
        source_rsb = safe_call(getattr(source_layer, "RSB", None)) if source_layer is not None else None
        if source_rsb is None:
            raise RuntimeError(
                "%s/%s: could not read the metrics component's layer RSB." % (
                    glyph,
                    layer_name(layer),
                )
            )
        source_rsb = float(source_rsb)

        for component in selected:
            left, _right, _center_x = bounds_x_values(component)
            if left is None:
                raise RuntimeError(
                    "%s/%s: component %s has no bounds." % (
                        glyph,
                        layer_name(layer),
                        component_name(component),
                    )
                )
            if not translate_component_x(component, first_left - left):
                raise RuntimeError(
                    "%s/%s: could not align component %s by its left bound." % (
                        glyph,
                        layer_name(layer),
                        component_name(component),
                    )
                )

        group_shift = -first_left
        for component in selected:
            if not translate_component_x(component, group_shift):
                raise RuntimeError(
                    "%s/%s: could not move component %s to LSB=0." % (
                        glyph,
                        layer_name(layer),
                        component_name(component),
                    )
                )

        shifted_bounds = [bounds_x_values(component) for component in selected]
        group_right = max(values[1] for values in shifted_bounds if values[1] is not None)
        set_layer_metrics_key(layer, "leftMetricsKey", None)
        set_layer_metrics_key(layer, "rightMetricsKey", None)
        if not set_layer_metric(layer, "width", clean_number(group_right + source_rsb)):
            raise RuntimeError("%s/%s: could not set layer width." % (glyph, layer_name(layer)))
        changed_layers += 1

    log(
        "%s: aligned component left bounds; set LSB=0 and RSB from component index %i on %i layer(s)." % (
            glyph,
            metricsComponentIndex,
            changed_layers,
        ),
        verbose,
    )
    return changed_layers


def action_set_side_metric_keys(font, verbose=False, glyph=None, left=None, right=None, variantCount=0, glyphLevel=False, **_kwargs):
    count = float(variantCount)
    if not math.isfinite(count) or count < 0 or not count.is_integer():
        raise RuntimeError("%s: variantCount must be a non-negative integer." % glyph)
    names = variant_names(glyph, int(count))
    targets = [glyph_for_name(font, name) for name in names]
    for name, target in zip(names, targets):
        if target is None:
            raise RuntimeError("Missing glyph: %s" % name)
    changed = 0
    layer_count = 0
    for target_glyph in targets:
        if glyphLevel:
            if left is not None and set_layer_metrics_key(target_glyph, "leftMetricsKey", left):
                changed += 1
            if right is not None and set_layer_metrics_key(target_glyph, "rightMetricsKey", right):
                changed += 1
            continue
        for layer in target_glyph.layers:
            layer_count += 1
            if left is not None and set_layer_metrics_key(layer, "leftMetricsKey", left):
                changed += 1
            if right is not None and set_layer_metrics_key(layer, "rightMetricsKey", right):
                changed += 1
    log("%s: set LSB key %s and RSB key %s on %i layer(s)." % (
        glyph,
        left,
        right,
        layer_count,
    ), verbose)
    return changed


def sync_layer_metrics(layer):
    for method_name in ("syncMetrics", "updateMetrics", "updateMetrics_"):
        method = getattr(layer, method_name, None)
        if method is None:
            continue
        try:
            method()
            return True
        except TypeError:
            try:
                method(None)
                return True
            except Exception:
                pass
        except Exception:
            pass
    return False


def action_update_metrics(font, verbose=False, glyph=None, mastersOnly=True, enabled=True, variantCount=0, **_kwargs):
    if not boolean_value(enabled):
        log("%s: metrics update skipped." % glyph, verbose)
        return 0

    count = float(variantCount)
    if not math.isfinite(count) or count < 0 or not count.is_integer():
        raise RuntimeError("%s: variantCount must be a non-negative integer." % glyph)
    names = variant_names(glyph, int(count))
    targets = [glyph_for_name(font, name) for name in names]
    for name, target in zip(names, targets):
        if target is None:
            raise RuntimeError("Missing glyph: %s" % name)

    changed = 0
    skipped = 0
    for target_glyph in targets:
        for layer in target_glyph.layers:
            if boolean_value(mastersOnly) and not is_master_layer(layer):
                continue
            if sync_layer_metrics(layer):
                changed += 1
            else:
                skipped += 1
    log("%s: updated metrics on %i layer(s)%s." % (
        glyph,
        changed,
        "; skipped %i" % skipped if skipped else "",
    ), verbose)
    return changed


def action_create_high_layers(font, verbose=False, glyph=None, axis="height", lowValue=0, highValue=100, **_kwargs):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    height_axis, created_axis = ensure_smart_axis(target_glyph, axis, lowValue, highValue)
    master_properties = 0
    for layer in target_glyph.layers:
        if is_master_layer(layer) and set_height_layer_properties(layer, axis, height_axis, SMART_MASTER_SELECTION_VALUE, lowValue):
            master_properties += 1
    created_layers = 0
    removed_layers = 0
    for master in font.masters:
        removed_layers += remove_existing_high_layers(target_glyph, master)
        master_layer = target_glyph.layers[master.id]
        if master_layer is None:
            continue
        high_layer = master_layer.copy()
        high_layer.layerId = str(uuid.uuid4()).upper()
        set_associated_master_id(high_layer, master.id)
        high_layer.name = high_layer_name(master)
        set_height_layer_properties(high_layer, axis, height_axis, SMART_HIGH_SELECTION_VALUE, highValue)
        target_glyph.layers.insert(layer_index(target_glyph, master_layer) + 1, high_layer)
        created_layers += 1
    log("%s: %s smart axis %s, set %i master layer(s), created %i High layer(s), removed %i old High layer(s)." % (
        glyph,
        "created" if created_axis else "updated",
        axis,
        master_properties,
        created_layers,
        removed_layers,
    ), verbose)
    return created_layers


def component_matches_filter(component, component_filter):
    if not component_filter:
        return True
    name = component_name(component)
    components = component_filter.get("components")
    component = component_filter.get("component")
    if components is not None:
        return name in components
    if component is not None:
        return name == component
    return True


def action_set_component_axis_low_high(font, verbose=False, glyph=None, axis="height", lowValue=0, highValue=100, componentFilter=None, **_kwargs):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    changed = 0
    skipped = 0
    for layer in target_glyph.layers:
        is_high = "high" in layer_name(layer).lower()
        value = resolve_master_value(highValue if is_high else lowValue, font, layer)
        for component in layer_components(layer):
            if not component_matches_filter(component, componentFilter):
                continue
            axis_id = smart_axis_id_for_component(font, component, axis)
            if axis_id is None:
                skipped += 1
                continue
            if set_component_smart_value(component, axis_id, value):
                changed += 1
            else:
                skipped += 1
    log("%s: set %s low/high on %i component(s)%s." % (
        glyph,
        axis,
        changed,
        "; skipped %i" % skipped if skipped else "",
    ), verbose)
    return changed


def action_set_component_axis_value(
    font,
    verbose=False,
    glyph=None,
    axis="height",
    value=0,
    componentFilter=None,
    requirePositive=False,
    variantCount=0,
    endValue=None,
    masterNames=None,
    **_kwargs
):
    """Set an axis, optionally interpolating across .sXX variants in selected masters."""
    count = float(variantCount)
    if not math.isfinite(count) or count < 0 or not count.is_integer():
        raise RuntimeError("%s: variantCount must be a non-negative integer." % glyph)
    count = int(count)
    if endValue is not None and count == 0:
        raise RuntimeError("%s: endValue requires a positive variantCount." % glyph)
    names = variant_names(glyph, count)
    targets = [glyph_for_name(font, name) for name in names]
    for name, target in zip(names, targets):
        if target is None:
            raise RuntimeError("Missing glyph: %s" % name)
    if isinstance(masterNames, str):
        masterNames = [masterNames]
    wanted_masters = set(masterNames or [])
    changed = 0
    skipped = 0
    for number, target_glyph in enumerate(targets):
        for layer in target_glyph.layers:
            if wanted_masters:
                master = master_for_layer(font, layer)
                name = str(safe_call(getattr(master, "name", None), "") or "")
                if name not in wanted_masters:
                    continue
            layer_value = resolve_master_value(value, font, layer)
            if endValue is not None:
                end_value = resolve_master_value(endValue, font, layer)
                layer_value = clean_number(
                    float(layer_value) + (float(end_value) - float(layer_value)) * number / count
                )
            if boolean_value(requirePositive) and clean_number(layer_value) <= 0:
                raise RuntimeError(
                    "%s/%s: calculated %s value must be positive; got %s."
                    % (target_glyph.name, layer_label(layer), axis, layer_value)
                )
            with defer_component_alignment(layer):
                for component in layer_components(layer):
                    if not component_matches_filter(component, componentFilter):
                        continue
                    axis_id = smart_axis_id_for_component(font, component, axis)
                    if axis_id is None:
                        skipped += 1
                        continue
                    if set_component_smart_value(component, axis_id, layer_value):
                        changed += 1
                    else:
                        skipped += 1
    log("%s: set %s=%s on %i component(s) across %i glyph(s)%s." % (
        glyph,
        axis,
        value,
        changed,
        len(targets),
        "; skipped %i" % skipped if skipped else "",
    ), verbose)
    return changed


def first_matching_component(layer, component_filter=None):
    for component in layer_components(layer):
        if component_matches_filter(component, component_filter):
            return component
    return None


def action_copy_component_axis_value(
    font,
    verbose=False,
    glyph=None,
    sourceGlyph=None,
    axis="height",
    sourceComponentFilter=None,
    componentFilter=None,
    **_kwargs
):
    target_glyph = glyph_for_name(font, glyph)
    source_glyph = glyph_for_name(font, sourceGlyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if source_glyph is None:
        raise RuntimeError("Missing source glyph: %s" % sourceGlyph)

    changed = 0
    skipped = 0
    for target_layer in target_glyph.layers:
        source_layer = matching_layer(source_glyph, target_layer)
        if source_layer is None:
            skipped += 1
            continue
        source_component = first_matching_component(source_layer, sourceComponentFilter)
        if source_component is None:
            skipped += 1
            continue
        value = component_axis_value(font, source_component, axis)
        if value is None:
            skipped += 1
            continue
        for target_component in layer_components(target_layer):
            if not component_matches_filter(target_component, componentFilter):
                continue
            axis_id = smart_axis_id_for_component(font, target_component, axis)
            if axis_id is None:
                skipped += 1
                continue
            if set_component_smart_value(target_component, axis_id, value):
                changed += 1
            else:
                skipped += 1
    log("%s: copied %s smart value from %s on %i component(s)%s." % (
        glyph,
        axis,
        sourceGlyph,
        changed,
        "; skipped %i" % skipped if skipped else "",
    ), verbose)
    return changed


def math_assembly_entry(entry, connector_width=None):
    if isinstance(entry, dict):
        glyph_name = entry.get("glyph") or entry.get("component") or entry.get("name")
        extender = entry.get("extender", entry.get("extension", entry.get("extend", 0)))
        start_connector = entry.get("startConnector", entry.get("start", entry.get("startOverlap", 0)))
        end_connector = entry.get("endConnector", entry.get("end", entry.get("endOverlap", 0)))
    else:
        values = list(entry or [])
        if len(values) != 4:
            raise RuntimeError("Assembly entries must have four values: glyph, extender, start, end.")
        glyph_name, extender, start_connector, end_connector = values
    if not glyph_name:
        raise RuntimeError("Assembly entry is missing a glyph name.")
    start_connector = clean_number(start_connector)
    end_connector = clean_number(end_connector)
    if connector_width is not None:
        if start_connector:
            start_connector = connector_width
        if end_connector:
            end_connector = connector_width
    return [
        str(glyph_name),
        int(extender),
        start_connector,
        end_connector,
    ]


def action_set_math_plugin_assembly(font, verbose=False, glyph=None, direction="h", entries=None, connectorWidth=None, **_kwargs):
    """Store an assembly, optionally deriving connector lengths from part outlines."""
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if not entries:
        raise RuntimeError("%s: assembly entries are required." % glyph)

    assembly_key = "vAssembly" if str(direction).lower().startswith("v") else "hAssembly"
    if connectorWidth not in (None, "bounds", "minimumMasterBounds"):
        raise RuntimeError("%s: connectorWidth must be 'bounds' or 'minimumMasterBounds' when specified." % glyph)
    if connectorWidth is not None and assembly_key != "hAssembly":
        raise RuntimeError("%s: outline connector widths require a horizontal assembly." % glyph)
    mid_glyphs = {}
    bounds_glyphs = {}
    if assembly_key == "hAssembly":
        for entry in entries:
            if isinstance(entry, dict):
                part_name = entry.get("glyph") or entry.get("component") or entry.get("name")
            else:
                values = list(entry or [])
                part_name = values[0] if values else None
            if connectorWidth in ("bounds", "minimumMasterBounds"):
                part_glyph = glyph_for_name(font, part_name)
                if part_glyph is None:
                    raise RuntimeError("Missing assembly glyph: %s" % part_name)
                bounds_glyphs[part_name] = part_glyph
                continue
            if ".mid" not in part_name or part_name in mid_glyphs:
                continue
            mid_glyph = glyph_for_name(font, part_name)
            if mid_glyph is None:
                raise RuntimeError("Missing assembly middle glyph: %s" % part_name)
            mid_glyphs[part_name] = mid_glyph
    minimum_widths = {}
    if connectorWidth == "minimumMasterBounds":
        for part_name, part_glyph in bounds_glyphs.items():
            widths = []
            for master in font.masters:
                try:
                    part_layer = part_glyph.layers[master.id]
                except Exception:
                    part_layer = None
                min_x, max_x, _center_x = bounds_x_values(part_layer)
                if min_x is None or max_x is None or not math.isfinite(max_x - min_x) or max_x <= min_x:
                    raise RuntimeError(
                        "%s: no positive %s outline width for master %s"
                        % (glyph, part_name, master.id)
                    )
                widths.append(max_x - min_x)
            if not widths:
                raise RuntimeError("%s: no masters available for connector widths." % glyph)
            minimum_widths[part_name] = clean_number(min(widths))
    changed = 0
    for layer in target_glyph.layers:
        layer_entries = resolve_master_value(entries, font, layer)
        assembly = []
        parsed_layer_entries = [math_assembly_entry(entry) for entry in layer_entries]
        for raw_entry, parsed_entry in zip(layer_entries, parsed_layer_entries):
            part_name = parsed_entry[0]
            connector_width = None
            part_glyph = bounds_glyphs.get(part_name)
            mid_glyph = mid_glyphs.get(part_name)
            if part_name in minimum_widths:
                connector_width = minimum_widths[part_name]
            elif part_glyph is not None:
                part_layer = matching_layer(part_glyph, layer)
                min_x, max_x, _center_x = bounds_x_values(part_layer)
                if min_x is None or max_x is None or max_x <= min_x:
                    raise RuntimeError(
                        "%s: no positive %s outline width for layer %s"
                        % (glyph, part_name, layer_label(layer))
                    )
                connector_width = clean_number(max_x - min_x)
            elif mid_glyph is not None:
                mid_layer = matching_layer(mid_glyph, layer)
                connector_width = layer_width(mid_layer)
                if connector_width is None:
                    raise RuntimeError(
                        "%s: no matching %s width for layer %s"
                        % (glyph, part_name, layer_label(layer))
                    )
            assembly.append(
                math_assembly_entry(raw_entry, connector_width=connector_width)
            )
        math_plugin_variants = existing_math_plugin_variants(layer)
        math_plugin_variants[assembly_key] = assembly
        if set_math_plugin_variants(layer, math_plugin_variants):
            changed += 1
    log("%s: stored %s with %i part(s) on %i layer(s)." % (
        glyph,
        assembly_key,
        len(assembly),
        changed,
    ), verbose)
    return changed


def layer_matches_name_rule(layer_label, rule):
    contains = rule.get("contains")
    if isinstance(contains, str):
        contains = [contains]
    if contains:
        lowered = layer_label.lower()
        for item in contains:
            if str(item).lower() not in lowered:
                return False
    return True


def scale_pair_from_rule(rule):
    if "scale" in rule:
        value = rule.get("scale")
        return value, value
    if "xScale" in rule or "yScale" in rule:
        x_value = rule.get("xScale", rule.get("yScale", 1))
        y_value = rule.get("yScale", x_value)
        return x_value, y_value
    return None


def action_set_component_scale_by_layer_name(font, verbose=False, glyph=None, componentFilter=None, rules=None, defaultScale=None, componentIndexes=None, **_kwargs):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    if not rules and defaultScale is None:
        log("%s: component scale by layer name skipped." % glyph, verbose)
        return 0

    changed = 0
    skipped = 0
    for layer in target_glyph.layers:
        label = layer_name(layer) or ""
        scale_pair = None
        for rule in rules or []:
            if layer_matches_name_rule(label, rule):
                scale_pair = scale_pair_from_rule(rule)
                break
        if scale_pair is None and defaultScale is not None:
            scale_pair = (defaultScale, defaultScale)
        if scale_pair is None:
            skipped += 1
            continue

        for component_index, component in enumerate(layer_components(layer)):
            if componentIndexes is not None and component_index not in componentIndexes:
                continue
            if not component_matches_filter(component, componentFilter):
                continue
            if set_component_scale(component, scale_pair[0], scale_pair[1]):
                changed += 1
            else:
                skipped += 1

    log("%s: set component scale on %i component(s)%s." % (
        glyph,
        changed,
        "; skipped %i" % skipped if skipped else "",
    ), verbose)
    return changed


def action_set_horizontal_scale(
    font,
    verbose=False,
    glyph=None,
    scale=-100,
    components=None,
    componentFilter=None,
    **_kwargs
):
    target_glyph = glyph_for_name(font, glyph)
    if target_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)

    if componentFilter is None and components is not None:
        if isinstance(components, str):
            components = [components]
        componentFilter = {"components": components}

    x_scale = float(clean_number(scale)) / 100.0
    changed = 0
    skipped = 0
    for layer in target_glyph.layers:
        for component in layer_components(layer):
            if not component_matches_filter(component, componentFilter):
                continue
            y_scale = component_vertical_scale(component)
            if set_component_scale(component, x_scale, y_scale):
                changed += 1
            else:
                skipped += 1

    log("%s: set horizontal scale to %s%% on %i component(s)%s." % (
        glyph,
        scale,
        changed,
        "; skipped %i" % skipped if skipped else "",
    ), verbose)
    return changed


def action_create_smart_component_variants(font, verbose=False, glyph=None, values=None, N=None, step=None, axis="height", color=None, overwrite=False, startNumber=1, endValue=None, category=None, subCategory=None, **_kwargs):
    """Create variants, optionally overriding their inherited glyph categories."""
    source_glyph = glyph_for_name(font, glyph)
    if source_glyph is None:
        raise RuntimeError("Missing glyph: %s" % glyph)
    variant_values = number_list(values)
    if variant_values is None:
        if endValue is not None:
            count = float(N if N is not None else 1)
            end_value = float(endValue)
            if not math.isfinite(count) or count < 1 or not count.is_integer():
                raise RuntimeError("%s: N must be a positive integer when using endValue." % glyph)
            if not math.isfinite(end_value):
                raise RuntimeError("%s: endValue must be finite." % glyph)
            if step is not None:
                raise RuntimeError("%s: specify either step or endValue, not both." % glyph)
            variant_count = int(count)
            variant_values = [clean_number(end_value * number / variant_count)
                              for number in range(variant_count + 1)]
        else:
            variant_count = int(N if N is not None else 1)
            step = float(step if step is not None else 1)
            variant_values = [0] + [clean_number(number * step) for number in range(1, variant_count + 1)]
    if not variant_values:
        raise RuntimeError("%s: createSmartComponentVariants needs at least one value." % glyph)
    base_value = variant_values[0]
    variant_count = max(0, len(variant_values) - 1)
    created = 0
    refreshed = 0
    for number, value in zip(
        range(int(startNumber), int(startNumber) + variant_count),
        variant_values[1:],
    ):
        target_name = variant_name(source_glyph.name, number)
        target_glyph = glyph_for_name(font, target_name)
        did_create = False
        if target_glyph is None:
            target_glyph = GSGlyph(target_name)
            copy_glyph_metadata(source_glyph, target_glyph)
            set_glyph_color(target_glyph, color)
            font.glyphs.append(target_glyph)
            did_create = True
        else:
            if not overwrite and not glyph_is_empty(target_glyph):
                raise RecipeStopped("Glyph %s already exists. Enable 'Overwrite glyphs' to replace it." % target_name)
            clear_glyph(target_glyph)
            set_glyph_color(target_glyph, color)
        populate_variant_from_source(font, source_glyph, target_glyph, axis, value - base_value)
        if category is not None or subCategory is not None:
            action_set_glyph_metadata(font, verbose=verbose, glyph=target_name,
                                      category=category, subCategory=subCategory)
        if did_create:
            created += 1
        else:
            refreshed += 1
    stored_variants = store_math_plugin_variants_on_glyph(font, source_glyph, variant_count, axis, startNumber)
    log("%s: created %i variant glyph(s), updated %i existing; values=%s; stored MATH plugin variants=%s." % (
        glyph,
        created,
        refreshed,
        ",".join(str(value) for value in variant_values),
        stored_variants,
    ), verbose)
    return dict(created=created, refreshed=refreshed)


def action_build_em_block(font, verbose=False, glyph=None, unicode=None, portion="full", **_kwargs):
    """Fill an em cell from each master's descender, with exact half-cell variants."""
    from GlyphsApp import GSPath, GSNode, LINE
    fractions = {"full": (0, 0, 1, 1), "upper": (0, .5, 1, 1),
                 "lower": (0, 0, 1, .5), "left": (0, 0, .5, 1),
                 "right": (0, 0, .5, 1)}
    x0, y0, x1, y1 = fractions[portion]
    em = float(font.upm)
    assert em > 0
    glyph = GSGlyph(glyph).name
    target = font.glyphs[glyph]
    if target is None:
        target = GSGlyph(glyph)
        font.glyphs.append(target)
    target.unicode = unicode
    target.name = glyph
    target.export = True
    target.leftMetricsKey = None
    target.rightMetricsKey = None
    target.widthMetricsKey = None
    for master in font.masters:
        layer = target.layers[master.id]
        bottom = float(master.descender)
        layer.shapes = []
        layer.hints = []
        layer.leftMetricsKey = None
        layer.rightMetricsKey = None
        layer.widthMetricsKey = None
        path = GSPath()
        for x, y in ((x0, y0), (x0, y1), (x1, y1), (x1, y0)):
            path.nodes.append(GSNode((x * em, bottom + y * em), type=LINE))
        path.closed = True
        layer.shapes.append(path)
        layer.width = (x1-x0)*em
        bounds = layer.bounds
        assert abs(bounds.size.width - (x1-x0)*em) < .01
        assert abs(bounds.size.height - (y1-y0)*em) < .01
        assert abs(bounds.origin.x - x0*em) < .01
        assert abs(bounds.origin.y - (bottom+y0*em)) < .01
        log("%s / %s: bounds=%s, advance=%s" % (glyph, master.name, bounds, layer.width), verbose)


def action_prepare_less_relation_anchors(font, verbose=False, relation=None, overlayGlyph=None, anchorStem="tilde", **_kwargs):
    """Prepare only the attachment anchors needed by a less-based relation."""
    less = font.glyphs["less"]
    overlay_name = overlayGlyph or {"dot": "mathdot", "tilde": "tilde", "top": "minus"}[relation]
    overlay = font.glyphs[overlay_name]
    if less is None or overlay is None:
        raise RuntimeError("Missing less or " + overlay_name)
    prepared = []
    for master in font.masters:
        base = less.layers[master.id]
        mark = overlay.layers[master.id]
        if relation == "dot":
            reference = base.anchors["_center"]
            if reference is None:
                raise RuntimeError("Missing less _center anchor: " + master.name)
            x, y = anchor_xy(reference)
            mark_xy = effective_layer_anchor_xy(font, mark, ["_center"])
            if mark_xy is None:
                b = mark.bounds
                mark_xy = (b.origin.x+b.size.width/2, b.origin.y+b.size.height/2)
            base_bounds = base.bounds
            mark_bounds = mark.bounds
            dot_x = round(mark_xy[0]) + round(
                base_bounds.origin.x + base_bounds.size.width
                - mark_bounds.origin.x - mark_bounds.size.width)
            prepared.append((base, "dot", (dot_x, y)))
            prepared.append((mark, "_dot", mark_xy))
        else:
            reference = base.anchors["minus.bottom"]
            if reference is None:
                raise RuntimeError("Missing less minus.bottom: " + master.name)
            x, y = anchor_xy(reference)
            if relation == "tilde":
                prepared.append((base, anchorStem+".bottom", (x,y)))
                b = mark.bounds
                prepared.append((mark, "_"+anchorStem, (b.origin.x+b.size.width/2, b.origin.y+b.size.height/2)))
            elif base.anchors["minus.top"] is None:
                b = base.bounds
                prepared.append((base, "minus.top", (x, 2*(b.origin.y+b.size.height/2)-y)))
            if relation == "top" and mark.anchors["_minus"] is None:
                raise RuntimeError("Missing minus _minus: " + master.name)
    if relation == "tilde":
        for layer in overlay.layers:
            if layer.isMasterLayer or layer.anchors["_"+anchorStem] is not None:
                continue
            if not layer.isSpecialLayer:
                continue
            b = layer.bounds
            prepared.append((layer, "_"+anchorStem, (b.origin.x+b.size.width/2, b.origin.y+b.size.height/2)))
    for layer, name, xy in prepared:
        if not set_layer_anchor(layer, name, xy):
            raise RuntimeError("Could not set " + name)
    log("Prepared %i relation anchors for %s." % (len(prepared), relation), verbose)


def action_stack_less_or_greater(font, verbose=False, glyph=None, gap=100, reverse=False, **_kwargs):
    """Stack less above a mirrored less, with the combined ink centered on the math axis."""
    source = font.glyphs["less"]
    target = font.glyphs[glyph]
    gap = float(gap)
    if source is None or target is None or not math.isfinite(gap):
        raise RuntimeError("Missing glyph or invalid stack gap")
    for layer in target.layers:
        ref = source.layers[layer.layerId]
        if ref is None:
            ref = source.layers[layer.associatedMasterId]
        b = ref.bounds
        if b.size.width <= 0 or b.size.height <= 0:
            raise RuntimeError("Empty less layer")
        axis = math_axis_for_layer(font, layer)
        cx = b.origin.x + b.size.width/2
        upper = GSComponent("less")
        lower = GSComponent("less")
        layer.shapes = [upper, lower]
        for item in (upper, lower):
            disable_component_alignment(item)
        upper_scale, lower_scale = (-1, 1) if reverse else (1, -1)
        if not set_component_transform(upper, (upper_scale,0,0,1,2*cx if reverse else 0,axis+gap/2-b.origin.y)):
            raise RuntimeError("Could not place upper less")
        if not set_component_transform(lower, (lower_scale,0,0,1,0 if reverse else 2*cx,axis-gap/2-b.origin.y-b.size.height)):
            raise RuntimeError("Could not place lower greater")
        layer.width = ref.width
        log("%s/%s: stacked about math axis %s with gap %s." % (glyph, layer.name, axis, gap), verbose)


def action_stack_less_minus_greater(font, verbose=False, glyph=None, gap=50, doubleBars=False, **_kwargs):
    target = font.glyphs[glyph]
    less = font.glyphs["less"]
    minus = font.glyphs["minus"]
    if target is None or less is None or minus is None:
        raise RuntimeError("Missing stack glyph dependency")
    if boolean_value(_kwargs.get("useAnchors", False)):
        base_name = "equal" if doubleBars else "minus"
        base_glyph = font.glyphs[base_name]
        if base_glyph is None:
            raise RuntimeError("Missing stack base: " + base_name)
        greater = font.glyphs["greater"]
        if greater is None:
            raise RuntimeError("Missing greater")
        for layer in target.layers:
            master_id = layer.associatedMasterId
            donor = base_glyph.layers[master_id]
            for name in ("less.top", "less.bottom"):
                if donor.anchors[name] is None:
                    raise RuntimeError("Missing " + base_name + " anchor " + name)
            if less.layers[master_id].anchors["_less"] is None:
                raise RuntimeError("Missing less _less")
        for layer in target.layers:
            bar, upper, lower = GSComponent(base_name), GSComponent("less"), GSComponent("greater")
            upper.anchor = "less.top"
            lower.anchor = "less.bottom"
            layer.setShapes_([bar, upper, lower])
            for component in layer.components:
                component.setAlignment_(1)
            layer.leftMetricsKey = None
            layer.rightMetricsKey = None
            layer.widthMetricsKey = None
            layer.setNeedsAlignment()
            layer.doAlignComponents()
            if not bar.doesAlign() or not upper.doesAttach() or not lower.doesAttach():
                raise RuntimeError("Comparison anchor attachment failed: " + layer.name)
        target.resetMasterCompatibilityCheckStatus()
        if not target.mastersCompatible:
            raise RuntimeError("Incompatible anchored comparison stack")
        return target
    gap = float(gap)
    for layer in target.layers:
        ref = less.layers[layer.layerId] or less.layers[layer.associatedMasterId]
        bar_ref = minus.layers[layer.layerId] or minus.layers[layer.associatedMasterId]
        b, mb = ref.bounds, bar_ref.bounds
        axis = math_axis_for_layer(font, layer)
        cx = b.origin.x + b.size.width/2
        upper, bar, lower = GSComponent("less"), GSComponent("minus"), GSComponent("less")
        layer.shapes = [upper, bar, lower]
        for item in (upper, bar, lower):
            disable_component_alignment(item)
        transforms = [
            (upper, (1,0,0,1,0,axis+mb.size.height/2+gap-b.origin.y)),
            (bar, (1,0,0,1,cx-mb.origin.x-mb.size.width/2,axis-mb.origin.y-mb.size.height/2)),
            (lower, (-1,0,0,1,2*cx,axis-mb.size.height/2-gap-b.origin.y-b.size.height)),
        ]
        for component, transform in transforms:
            if not set_component_transform(component, transform):
                raise RuntimeError("Could not place stacked component")
        if doubleBars:
            eq = font.glyphs["equal"].layers[layer.associatedMasterId]
            clear_gap = max(0., (float(eq.bounds.size.height)-2*float(mb.size.height))/2.)
            offset = (float(mb.size.height)+clear_gap)/2.
            second = GSComponent("minus")
            layer.addShape_(second)
            disable_component_alignment(second)
            for comp, dy in ((bar,offset),(second,-offset)):
                set_component_transform(comp,(1,0,0,1,cx-mb.origin.x-mb.size.width/2,axis+dy-mb.origin.y-mb.size.height/2))
            half = float(mb.size.height)+clear_gap/2.
            set_component_transform(upper,(1,0,0,1,0,axis+half+gap-b.origin.y))
            set_component_transform(lower,(-1,0,0,1,2*cx,axis-half-gap-b.origin.y-b.size.height))
        layer.width = ref.width
        log("%s/%s: centered minus on axis %s; gaps %s." % (glyph, layer.name, axis, gap), verbose)


def action_stack_three_right_arrows(font, verbose=False, glyph=None, gap=50, **_kwargs):
    from GlyphsApp import GSInstance
    target, source = font.glyphs[glyph], font.glyphs["rightArrow"]
    if target is None or source is None:
        raise RuntimeError("Missing triple-arrow dependency")
    axes=list(font.axes)
    prepared=[]
    for master in font.masters:
        for length, head in ((200,100),(200,200)):
            instance=GSInstance(); instance.setFont_(font)
            for axis in axes:
                value=float(master.axisValueValueForId_(str(axis.id)))
                if str(axis.axisTag)=="ARHD": value=head
                elif str(axis.axisTag)=="ARLN": value=length
                instance.setAxisInternalValueValue_forId_(value,str(axis.id))
            proxy=instance.interpolatedFontProxy
            ref=proxy.glyphForName_("rightArrow").layers[0]
            ref.setNeedsAlignment(); ref.doAlignComponents()
            step=float(ref.bounds.size.height)+float(gap)
            layer=target.layers[str(master.id)].copy()
            layer.setCoordinates_({}); layer.associatedMasterId=str(master.id)
            layer.layerId=str(master.id) if (length,head)==(200,100) else str(uuid.uuid4()).upper()
            if (length,head)!=(200,100):
                for axis in axes:
                    value=float(master.axisValueValueForId_(str(axis.id)))
                    if str(axis.axisTag)=="ARHD": value=head
                    elif str(axis.axisTag)=="ARLN": value=length
                    layer.setCoordinate_forAxisId_(value,str(axis.id))
            components=[GSComponent("rightArrow") for _ in range(3)]
            layer.setShapes_(components)
            for component,dy in zip(components,(0,step,-step)):
                disable_component_alignment(component)
                set_component_transform(component,(1,0,0,1,0,dy))
            # Explicit base alignment preserves inherited Arrow Length in special layers.
            components[0].setAlignment_(1)
            layer.width=ref.width
            prepared.append(layer)
            log("%s/%s head %s: vertical pitch %s, clear gap %s" % (glyph,master.name,head,step,gap),verbose)
    target.setLayers_(NSMutableDictionary.dictionaryWithDictionary_({str(l.layerId):l for l in prepared}))
    for layer in target.layers:
        layer.setNeedsAlignment();layer.doAlignComponents()


def action_build_uptack(font, verbose=False, glyph="uptack", **_kwargs):
    target=font.glyphs[glyph]
    if target is None or font.glyphs["_smart.tac"] is None:raise RuntimeError("Missing tack dependency")
    for layer in target.layers:
        minus=font.glyphs["minus"].layers[layer.associatedMasterId]
        plus=font.glyphs["plus"].layers[layer.associatedMasterId]
        component=GSComponent("_smart.tac");layer.setShapes_([component]);disable_component_alignment(component)
        values={"Height":float(minus.bounds.size.width)*.8,"Width":float(plus.bounds.size.height)*.8,"Vthickness":float(minus.bounds.size.height),"Hthickness":float(minus.bounds.size.height)}
        for name,value in values.items():
            if not set_component_smart_value(component,smart_axis_id_for_component(font,component,name),value):raise RuntimeError("Could not set tack axis")
        set_component_transform(component,(0,1,-1,0,0,0))
        b=component.bounds;axis=math_axis_for_layer(font,layer)
        dx=float(minus.width)/2-b.origin.x-b.size.width/2;dy=axis-b.origin.y-b.size.height/2
        set_component_transform(component,(0,1,-1,0,dx,dy));layer.width=minus.width
        log("%s/%s: %s"%(glyph,layer.name,values),verbose)


def action_arrange_colonequals(font, verbose=False, glyph="colonequals", gap=80, **_kwargs):
    target,colon,equal=font.glyphs[glyph],font.glyphs["ratio"],font.glyphs["equal"]
    if any(g is None for g in (target,colon,equal)):raise RuntimeError("Missing colon-equals dependency")
    for layer in target.layers:
        cl=colon.layers[layer.associatedMasterId];eq=equal.layers[layer.associatedMasterId]
        cb,eb=cl.bounds,eq.bounds; axis=math_axis_for_layer(font,layer)
        components=[GSComponent("ratio"),GSComponent("equal")];layer.setShapes_(components)
        left=float(eb.origin.x)
        for component,b,x in ((components[0],cb,left),(components[1],eb,left+cb.size.width+float(gap))):
            disable_component_alignment(component)
            if not set_component_transform(component,(1,0,0,1,x-b.origin.x,axis-b.origin.y-b.size.height/2)):
                raise RuntimeError("Could not position colon-equals component")
        layer.width=float(eq.width)+float(cb.size.width)+float(gap)
        log("%s/%s: ratio + equal, ink gap %s, axis %s"%(glyph,layer.name,gap,axis),verbose)


def action_arrange_proportion(font, verbose=False, glyph="proportion", **_kwargs):
    target,dot,minus=font.glyphs[glyph],font.glyphs["mathdot"],font.glyphs["minus"]
    if any(g is None for g in (target,dot,minus)):raise RuntimeError("Missing proportion dependency")
    for layer in target.layers:
        ref=dot.layers[layer.associatedMasterId];b=ref.bounds
        width=float(minus.layers[layer.associatedMasterId].width);span=width*.5
        axis=math_axis_for_layer(font,layer)
        centers=[(width/2+x*span/2,axis+y*span/2) for x,y in ((-1,1),(1,1),(-1,-1),(1,-1))]
        components=[GSComponent("mathdot") for _ in centers];layer.setShapes_(components)
        for component,(x,y) in zip(components,centers):
            disable_component_alignment(component)
            if not set_component_transform(component,(1,0,0,1,x-b.origin.x-b.size.width/2,y-b.origin.y-b.size.height/2)):
                raise RuntimeError("Could not position proportion dot")
        layer.width=width
        log("%s/%s: four mathdots, square center spacing %s, math axis %s"%(glyph,layer.name,span,axis),verbose)


def action_arrange_therefore(font, verbose=False, glyph="therefore", **_kwargs):
    target,dot,minus=font.glyphs[glyph],font.glyphs["mathdot"],font.glyphs["minus"]
    if any(g is None for g in (target,dot,minus)):raise RuntimeError("Missing triangle-dot dependency")
    for layer in target.layers:
        ref=dot.layers[layer.associatedMasterId]; b=ref.bounds
        width=float(minus.layers[layer.associatedMasterId].width)
        span=width*.5; height=span*math.sqrt(3)/2
        axis=math_axis_for_layer(font,layer)
        centers=((width/2,axis+height/2),(width/2-span/2,axis-height/2),(width/2+span/2,axis-height/2))
        components=[GSComponent("mathdot") for _ in centers];layer.setShapes_(components)
        for component,(x,y) in zip(components,centers):
            disable_component_alignment(component)
            if not set_component_transform(component,(1,0,0,1,x-b.origin.x-b.size.width/2,y-b.origin.y-b.size.height/2)):
                raise RuntimeError("Could not position mathdot")
        layer.width=width
        log("%s/%s: equilateral dot centers, span %s, axis %s"%(glyph,layer.name,span,axis),verbose)


def action_prepare_multiply_dot_anchor(font, verbose=False, **_kwargs):
    multiply,dot=font.glyphs["multiply"],font.glyphs["mathdot"]
    if multiply is None or dot is None:raise RuntimeError("Missing multiply or mathdot")
    for layer in multiply.layers:
        b=layer.bounds
        if not set_layer_anchor(layer,"center.top",(b.origin.x+b.size.width/2,b.origin.y+b.size.height+50)):
            raise RuntimeError("Could not add multiply.center.top")
    for layer in dot.layers:
        if layer.anchors["_center"] is None:
            b=layer.bounds
            if not set_layer_anchor(layer,"_center",(b.origin.x+b.size.width/2,b.origin.y+b.size.height/2)):
                raise RuntimeError("Could not add mathdot._center")


def action_build_vector_cross_product(font, verbose=False, glyph="vectorOrCrossProduct", factor=1.1, **_kwargs):
    source=font.glyphs["multiply"]
    if source is None: raise RuntimeError("Missing multiply")
    plan=[]
    for layer in source.layers:
        if len(layer.components)!=1: raise RuntimeError("Expected one smart multiply component")
        component=layer.components[0]
        axes=glyph_smart_axes(component_glyph(font,component))
        values={smart_axis_name(a):component_axis_value(font,component,smart_axis_name(a)) for a in axes}
        if set(n.lower() for n in values)!={"size","thickness"}:
            raise RuntimeError("Unexpected multiply smart axes: %s" % values)
        if any(v is None for v in values.values()):raise RuntimeError("Missing smart value")
        plan.append((str(layer.layerId),values))
    target=action_copy_glyph_with_component_replacements(font,glyph=glyph,sourceGlyph="multiply",unicode="2A2F",overwrite=True)
    target.export=True
    for lid,values in plan:
        layer=target.layers[lid]; ref=source.layers[lid]; old=ref.bounds
        component=layer.components[0]; disable_component_alignment(component)
        for name,value in values.items():
            axis_id=smart_axis_id_for_component(font,component,name)
            if not set_component_smart_value(component,axis_id,float(value)*float(factor)):
                raise RuntimeError("Could not set smart axis")
        layer.setNeedUpdateShapes()
        bounds=layer.bounds
        dx=old.origin.x-bounds.origin.x
        dy=old.origin.y+old.size.height/2-bounds.origin.y-bounds.size.height/2
        transform=list(component.transform);transform[4]+=dx;transform[5]+=dy
        if not set_component_transform(component,tuple(transform)):raise RuntimeError("Could not center component")
        layer.width=float(ref.width)+float(bounds.size.width-old.size.width)
        log("%s/%s: %s -> %s"%(glyph,layer.name,values,{n:v*float(factor) for n,v in values.items()}),verbose)
    return target


def action_stack_four_minus(font, verbose=False, glyph=None, **_kwargs):
    target=font.glyphs[glyph]
    if target is None or font.glyphs["minus"] is None or font.glyphs["equal"] is None:
        raise RuntimeError("Missing four-bar dependency")
    for layer in target.layers:
        ref=font.glyphs["minus"].layers[layer.associatedMasterId]
        eq=font.glyphs["equal"].layers[layer.associatedMasterId]
        b=ref.bounds
        clear_gap=max(0.,float(eq.bounds.size.height)-2*float(b.size.height))
        step=float(b.size.height)+clear_gap
        axis=math_axis_for_layer(font,layer)
        bars=[GSComponent("minus") for _ in range(4)]
        layer.setShapes_(bars)
        for component,offset in zip(bars,(-1.5,-.5,.5,1.5)):
            disable_component_alignment(component)
            if not set_component_transform(component,(1,0,0,1,0,axis+offset*step-b.origin.y-b.size.height/2)):
                raise RuntimeError("Could not place four-bar component")
        layer.width=ref.width
        log("%s/%s: four bars, clear gap %s, axis %s"%(glyph,layer.name,clear_gap,axis),verbose)


def action_stack_sim(font, verbose=False, glyph=None, gap=50, sourceGlyph="sim", **_kwargs):
    source = font.glyphs[sourceGlyph]
    target = font.glyphs[glyph]
    if source is None or target is None:
        raise RuntimeError("Missing %s or target" % sourceGlyph)
    gap = float(gap)
    for layer in target.layers:
        ref = source.layers[layer.layerId] or source.layers[layer.associatedMasterId]
        b = ref.bounds
        axis = math_axis_for_layer(font, layer)
        upper, lower = GSComponent(sourceGlyph), GSComponent(sourceGlyph)
        layer.setShapes_([upper, lower])
        for component, dy in ((upper, axis+gap/2-b.origin.y),
                              (lower, axis-gap/2-b.origin.y-b.size.height)):
            disable_component_alignment(component)
            if not set_component_transform(component, (1,0,0,1,0,dy)):
                raise RuntimeError("Could not place sim")
        layer.width = ref.width
        if _kwargs.get("centerAnchor"):
            bounds=layer.bounds
            if not set_layer_anchor(layer,_kwargs["centerAnchor"],(bounds.origin.x+bounds.size.width/2,bounds.origin.y+bounds.size.height/2)):
                raise RuntimeError("Could not set stack center anchor")
        log("%s/%s: stacked %s at axis %s with gap %s." % (glyph, layer.name, sourceGlyph, axis, gap), verbose)


def action_build_approx_equal_attachment(font, verbose=False, glyph="approximatelyEqualOrEqualTo", gap=50, **_kwargs):
    equal, approx, target = [font.glyphs[n] for n in ("equal", "approxequal", glyph)]
    if any(g is None for g in (equal, approx, target)):
        raise RuntimeError("Missing equal, approxequal or target")
    plan=[]
    for layer in target.layers:
        mid=layer.associatedMasterId
        e,a=equal.layers[mid],approx.layers[mid]
        if e is None or a is None:raise RuntimeError("Missing dependency layer")
        eb,ab=e.bounds,a.bounds
        plan.append((layer,e,a,(eb.origin.x+eb.size.width/2,eb.origin.y+eb.size.height+float(gap)+ab.size.height/2),(ab.origin.x+ab.size.width/2,ab.origin.y+ab.size.height/2)))
    for layer,e,a,outgoing,incoming in plan:
        if not set_layer_anchor(e,"approxequal",outgoing) or not set_layer_anchor(a,"_approxequal",incoming):
            raise RuntimeError("Could not set approxequal anchors")
        base,mark=GSComponent("equal"),GSComponent("approxequal")
        mark.anchor="approxequal"
        layer.setShapes_([base,mark])
        base.setAlignment_(1);mark.setAlignment_(1)
        layer.leftMetricsKey=None;layer.rightMetricsKey=None;layer.widthMetricsKey=None
        layer.setWidthFast_(e.width)
        layer.setNeedUpdateShapes();layer.setNeedsAlignment();layer.doAlignComponents()
        if not base.doesAlign() or not mark.doesAttach():raise RuntimeError("Approxequal attachment failed")
        eb,ab=base.bounds,mark.bounds
        actual=ab.origin.y-eb.origin.y-eb.size.height
        assert abs(actual-float(gap))<=0.50001,(layer.name,actual)
        assert abs(ab.origin.x+ab.size.width/2-eb.origin.x-eb.size.width/2)<=0.50001
        log("%s/%s: equal + approxequal, gap %s"%(glyph,layer.name,actual),verbose)
    target.resetMasterCompatibilityCheckStatus()
    assert target.mastersCompatible
    return target


def action_build_sim_comparison_equal(font, verbose=False, glyph=None, **_kwargs):
    comparisons={"similarAboveLessThanAboveEqualsSign":"less","similarAboveGreaterThanAboveEqualsSign":"greater"}
    comparison=comparisons[glyph]
    target=font.glyphs[glyph]
    if target is None:raise RuntimeError("Missing target")
    for layer in target.layers:
        mid=layer.associatedMasterId
        for name,anchor in ((comparison,"equal.bottom"),("equal","_equal"),(comparison,"sim.top"),("sim.relation","_sim")):
            g=font.glyphs[name]
            if g is None or (g.layers[mid].anchors[anchor] is None and g.layers[mid].copyDecomposedLayer().anchors[anchor] is None):
                raise RuntimeError("Missing anchor %s.%s in %s"%(name,anchor,layer.name))
    for layer in target.layers:
        base,sim,equal=[GSComponent(n) for n in (comparison,"sim.relation","equal")]
        sim.anchor="sim.top";equal.anchor="equal.bottom"
        layer.setShapes_([base,sim,equal])
        for c in layer.components:c.setAlignment_(1)
        layer.leftMetricsKey=None;layer.rightMetricsKey=None;layer.widthMetricsKey=None
        ref=font.glyphs[comparison].layers[layer.associatedMasterId]
        layer.setWidthFast_(ref.width)
        layer.setNeedUpdateShapes();layer.setNeedsAlignment();layer.doAlignComponents()
        assert base.doesAlign() and sim.doesAttach() and equal.doesAttach(),layer.name
        assert all(c.alignment==1 for c in layer.components)
        assert abs(base.transform[5])<0.01,"Base moved off its authored math-axis position"
        cb,sb,eb=[c.bounds for c in layer.components]
        axis=float(math_axis_for_layer(font,layer))
        assert abs(cb.origin.y+cb.size.height/2-(ref.bounds.origin.y+ref.bounds.size.height/2))<0.01,(glyph,layer.name,"comparison moved")
        gap=cb.origin.y-eb.origin.y-eb.size.height
        assert abs(gap-50)<=0.50001,(glyph,layer.name,gap)
        log("%s/%s: all automatic; comparison center %s; equal gap %s; sim gap %s"%(glyph,layer.name,cb.origin.y+cb.size.height/2,gap,sb.origin.y-cb.origin.y-cb.size.height),verbose)
    target.resetMasterCompatibilityCheckStatus()
    assert target.mastersCompatible
    return target


def action_build_congruent_dot(font, verbose=False, glyph="congruentWithDotAbove", **_kwargs):
    target=font.glyphs[glyph]
    if target is None:raise RuntimeError("Missing target")
    for layer in target.layers:
        mid=layer.associatedMasterId
        for name,anchor in (("equal","sim.top"),("sim.relation","_sim"),("sim.relation","dot"),("mathdot","_dot")):
            if font.glyphs[name] is None or font.glyphs[name].layers[mid].anchors[anchor] is None:
                raise RuntimeError("Missing %s.%s"%(name,anchor))
    for layer in target.layers:
        base,sim,dot=[GSComponent(n) for n in ("equal","sim.relation","mathdot")]
        sim.anchor="sim.top";dot.anchor="dot"
        layer.setShapes_([base,sim,dot])
        for c in layer.components:c.setAlignment_(1)
        layer.leftMetricsKey=None;layer.rightMetricsKey=None;layer.widthMetricsKey=None
        layer.setWidthFast_(font.glyphs["equal"].layers[layer.associatedMasterId].width)
        layer.setNeedUpdateShapes();layer.setNeedsAlignment();layer.doAlignComponents()
        assert base.doesAlign() and sim.doesAttach() and dot.doesAttach()
        assert all(c.alignment==1 for c in layer.components)
        assert abs(base.transform[5])<0.01
        eb,sb,db=[c.bounds for c in layer.components]
        assert abs(eb.origin.y+eb.size.height/2-float(math_axis_for_layer(font,layer)))<=0.50001
        gap=db.origin.y-sb.origin.y-sb.size.height
        assert abs(gap-50)<=0.50001,(layer.name,gap)
        log("%s/%s: equal base centered; all automatic; dot gap %s"%(glyph,layer.name,gap),verbose)
    target.resetMasterCompatibilityCheckStatus()
    assert target.mastersCompatible
    return target


def action_prepare_greater_equivalent(font, verbose=False, **_kwargs):
    less, greater, sim = (font.glyphs[n] for n in ("less", "greater", "sim"))
    for master in font.masters:
        source, target, mark = (g.layers[master.id] for g in (less, greater, sim))
        a = source.anchors["sim.bottom"]
        if a is None:
            raise RuntimeError("Missing less.sim.bottom")
        sb, tb = source.bounds, target.bounds
        x = tb.origin.x+tb.size.width/2 - (a.position.x-sb.origin.x-sb.size.width/2)
        y = tb.origin.y+tb.size.height/2 + (a.position.y-sb.origin.y-sb.size.height/2)
        if not set_layer_anchor(target, "sim.bottom", (x,y)):
            raise RuntimeError("Could not set greater.sim.bottom")
        if mark.anchors["_sim"] is None:
            b = mark.bounds
            set_layer_anchor(mark, "_sim", (b.origin.x+b.size.width/2,b.origin.y+b.size.height/2))


def action_copy_aligned_sidebearings(font, verbose=False, glyph=None, sourceGlyph=None, **_kwargs):
    target, source = font.glyphs[glyph], font.glyphs[sourceGlyph]
    target.leftMetricsKey = None
    target.rightMetricsKey = None
    for layer in target.layers:
        ref = matching_layer(source, layer)
        if ref is None:
            raise RuntimeError("Missing spacing reference layer")
        layer.leftMetricsKey = None
        layer.rightMetricsKey = None
        layer.doAlignComponents()
        left = float(ref.LSB) - float(layer.LSB)
        right = float(ref.RSB) - float(layer.RSB)
        layer.leftMetricsKey = "=%+g" % left
        layer.rightMetricsKey = "=%+g" % right
        layer.syncMetrics()
        layer.updateMetrics()
        if abs(layer.LSB-ref.LSB)>1 or abs(layer.RSB-ref.RSB)>1:
            raise RuntimeError("Could not copy aligned spacing")


def action_build_multiply_from_plus(font, verbose=False, glyph='multiply', sizeBlend=1., sizeScale=1., **_kwargs):
    """Fit a square smart cross at 45 degrees to plus's vertical ink bounds."""
    sizeScale = float(sizeScale)
    if not 0 < sizeScale <= 1:
        raise ValueError('sizeScale must be positive and at most one')
    sizeBlend = float(sizeBlend)
    if not 0 <= sizeBlend <= 1:
        raise ValueError('sizeBlend must be between zero and one')
    source = glyph_for_name(font, 'plus')
    if source is None:
        raise RuntimeError('Missing plus')
    plan = []
    for layer in source.layers:
        components = [c for c in layer_components(layer) if component_name(c) == '_smart.plus']
        if len(components) != 1:
            raise RuntimeError('Expected one _smart.plus in plus/' + str(layer.name))
        c = components[0]
        thickness = component_axis_value(font, c, 'Hthickness')
        if thickness is None or any(smart_axis_id_for_component(font,c,name) is None
                                    for name in ('Width','Height','Hthickness','Vthickness')):
            raise RuntimeError('Missing plus smart axes')
        low, high, center_y = bounds_y_values(layer)
        _, _, center_x = bounds_x_values(layer)
        if low is None or high <= low:
            raise RuntimeError('Empty plus bounds')
        plan.append((layer_id(layer), thickness, low, high, center_x, layer.width, component_axis_value(font,c,'Width'), component_axis_value(font,c,'Height')))
    target = action_create_glyph(font, glyph=glyph, overwrite=True, layerSource='plus', unicode='00D7')
    action_add_components(font, glyph=glyph, components=['_smart.plus'])
    for lid, thickness, low, high, center_x, width, source_width, source_height in plan:
        layer = target.layers[lid]
        c = list(layer_components(layer))[0]
        disable_component_alignment(c)
        for name in ('Hthickness','Vthickness'):
            if not set_component_smart_value(c,smart_axis_id_for_component(font,c,name),thickness):
                raise RuntimeError('Failed thickness setting')
        if not set_component_rotation(c,45):
            raise RuntimeError('Failed rotation')
        for name, value in [('Width',source_width),('Height',source_height)]:
            if not set_component_smart_value(c,smart_axis_id_for_component(font,c,name),value):
                raise RuntimeError('Failed reference size setting')
        ref_bottom, ref_top, _ = bounds_y_values(c)
        original_height = ref_top-ref_bottom
        desired_height = (original_height*(1-sizeBlend)+(high-low)*sizeBlend)*sizeScale
        middle = (low+high)/2.
        low, high = middle-desired_height/2., middle+desired_height/2.
        def measure(size):
            for name in ('Width','Height'):
                if not set_component_smart_value(c,smart_axis_id_for_component(font,c,name),size):
                    raise RuntimeError('Failed size setting')
            bottom, top, _ = bounds_y_values(c)
            return top-bottom
        wanted = high-low
        left, right = max(1., thickness), max(1000., wanted*3.)
        if measure(left) > wanted or measure(right) < wanted:
            raise RuntimeError('Cannot bracket square smart size for ' + str(layer.name))
        best = None
        for _ in range(36):
            size = (left+right)/2.
            height = measure(size)
            candidate = (abs(height-wanted), size)
            if best is None or candidate < best:
                best = candidate
            if height < wanted:
                left = size
            else:
                right = size
        measure(best[1])
        for _ in range(3):
            bottom, top, _ = bounds_y_values(c)
            _, _, cx = bounds_x_values(c)
            a,b,cc,d,tx,ty = transform_values(c)
            if not set_component_transform(c,(a,b,cc,d,tx+center_x-cx,ty+(low+high-bottom-top)/2.)):
                raise RuntimeError('Failed placement')
        layer.width = width
        bottom, top, _ = bounds_y_values(layer)
        if max(abs(bottom-low),abs(top-high)) > 1.:
            raise RuntimeError('Vertical bounds fit failed: %s %s' % ((bottom,top),(low,high)))
        if component_axis_value(font,c,'Width') != component_axis_value(font,c,'Height'):
            raise RuntimeError('Square smart values differ')
        log('%s/%s: Width=Height=%s; thickness=%s; bounds=%s, plus=%s' %
            (glyph,layer.name,best[1],thickness,(bottom,top),(low,high)),verbose)
    return target


def action_set_stacked_attachment_anchors(font, verbose=False, glyph=None,
                                         sourceGlyph=None, onlyIfMissing=False,
                                         entry=True, exit=True, overwrite=False, **_kwargs):
    """Override inherited row anchors with a stable pair on the math axis."""
    target = font.glyphs[glyph]
    if sourceGlyph and (target is None or not boolean_value(onlyIfMissing)):
        source = font.glyphs[sourceGlyph]
        if source is None:
            raise RuntimeError('Missing stacked helper source: ' + sourceGlyph)
        if target is not None and not glyph_is_empty(target) and not overwrite:
            raise RecipeStopped('Enable Overwrite glyphs to replace ' + glyph)
        copied = source.copyWithOptions_(63)
        if target is None:
            copied.setName_(glyph)
            copied.unicodes = []
            copied.export = bool(source.export)
            font.addGlyph_(copied)
            target = copied
        else:
            target.setLayers_(NSMutableDictionary.dictionaryWithDictionary_(
                {str(layer.layerId): layer.copy() for layer in copied.layers}))
    if target is None:
        raise RuntimeError('Missing stacked helper: ' + str(glyph))
    for layer in target.layers:
        axis = math_axis_for_layer(font, layer)
        if boolean_value(entry):
            if not set_layer_anchor(layer, '#entry', (0.,axis)):
                raise RuntimeError('Could not set entry anchor: ' + glyph)
        if boolean_value(exit):
            if not set_layer_anchor(layer, '#exit', (float(layer.width),axis)):
                raise RuntimeError('Could not set exit anchor: ' + glyph)
        layer.setNeedUpdateShapes()
    return target


def action_normalize_double_tail_spacing(font, verbose=False, refreshParents=True, **_kwargs):
    """Make the overlap advance and the outer joining anchors describe one layout."""
    part = font.glyphs['DoubleArrowTail.part']
    left = font.glyphs['DoubleArrowTail.lft']
    right = font.glyphs['DoubleArrowTail.rgt']
    tail = font.glyphs['_smart.ArrowTail']
    if any(g is None for g in (part,left,right,tail)):
        raise RuntimeError('The complete double-tail helper pair is required.')
    plan = []
    for layer in part.layers:
        source = matching_layer(tail,layer)
        entry = effective_layer_anchor_xy(font,source,['#entry'])
        exit = anchor_xy(layer.anchors['#exit'])
        if entry is None or exit is None:
            raise RuntimeError('Missing overlap connection anchors: ' + str(layer.name))
        advance = float(exit[0])-float(entry[0])
        if advance <= 0:
            raise RuntimeError('Non-positive double-tail overlap advance: ' + str(layer.name))
        plan.append((layer,advance))
    records = []
    # First settle the innermost advance. Do not move its outline or anchors.
    for layer,advance in plan:
        previous = float(layer.width)
        layer.setWidth_(advance)
        layer.setNeedUpdateShapes()
        records.append({'layer':str(layer.name),'oldAdvance':previous,'advance':advance})

    # Then refresh the forward helper and anchor its actual shaft joining edge.
    for layer in left.layers:
        for component in layer.components:
            component.baseGlyphsHasChanged()
        layer.setNeedUpdateShapes()
        layer.setNeedsAlignment()
        layer.doAlignComponents()
        shaft = next(c for c in layer.components if str(c.componentName)=='_smart.Arrow.mid')
        edge = float(shaft.bounds.origin.x + shaft.bounds.size.width)
        axis = math_axis_for_layer(font,layer)
        if not set_layer_anchor(layer,'#entry',(0.,axis)) or not set_layer_anchor(layer,'#exit',(edge,axis)):
            raise RuntimeError('Could not set double-tail joining anchors.')
        layer.setWidth_(edge)
        layer.setNeedUpdateShapes()

    # Mirror the connection points with the same transform as the drawing.
    for layer in right.layers:
        components = list(layer.components)
        if len(components)!=1 or str(components[0].componentName)!='DoubleArrowTail.lft':
            raise RuntimeError('Unexpected mirrored double-tail construction.')
        component = components[0]
        component.baseGlyphsHasChanged()
        layer.setNeedUpdateShapes()
        layer.setNeedsAlignment()
        layer.doAlignComponents()
        source = matching_layer(left,layer)
        entry = transformed_point(component,anchor_xy(source.anchors['#exit']))
        exit = transformed_point(component,anchor_xy(source.anchors['#entry']))
        if not set_layer_anchor(layer,'#entry',entry) or not set_layer_anchor(layer,'#exit',exit):
            raise RuntimeError('Could not set mirrored double-tail joining anchors.')
        layer.setWidth_(float(exit[0]))
        layer.setNeedUpdateShapes()

    # Finally recompute the complete symbols, after both helper layouts settle.
    if boolean_value(refreshParents):
        for name in ('leftDoubleArrowTail','rightDoubleArrowTail'):
            glyph = font.glyphs[name]
            if glyph is None:
                continue
            for layer in glyph.layers:
                for component in layer.components:
                    component.baseGlyphsHasChanged()
                layer.setNeedUpdateShapes()
                layer.setNeedsAlignment()
                layer.doAlignComponents()
                float(layer.width)
    return records


def action_build_double_tail_arrow(font, verbose=False, glyph=None, overwrite=False,
                                   rebuildHelpers=False, **_kwargs):
    """Build U+291B/C from the current single-tail design and paired tail helpers."""
    names = {'leftDoubleArrowTail': ('leftArrowTail', 'DoubleArrowTail.rgt'),
             'rightDoubleArrowTail': ('rightArrowTail', 'DoubleArrowTail.lft')}
    if glyph is not None and glyph not in names:
        raise RuntimeError('Unsupported double arrow-tail: ' + str(glyph))
    existing = font.glyphs[glyph] if glyph else None
    if existing is not None and not glyph_is_empty(existing) and not overwrite:
        raise RecipeStopped('Enable Overwrite glyphs to replace ' + glyph)
    for name in ('ArrowEnd.lft', 'leftTailArrow.rgt', '_smart.ArrowTail'):
        if font.glyphs[name] is None:
            raise RuntimeError('Missing tail dependency: ' + name)

    def transform(component, matrix):
        component.setTransformStructFast_grid_(matrix, (0., 0., 0, 0, 1, 1, 0, 1))

    # Give the first fork a short advance, so native automatic alignment can
    # overlap the two forks without disabled positioning or extra smart nesting.
    part = font.glyphs['DoubleArrowTail.part']
    if part is None or boolean_value(rebuildHelpers):
        source_part = font.glyphs['_smart.ArrowTail']
        flattened = {str(layer.layerId): layer.copyDecomposedLayer()
                     for layer in source_part.layers}
        if part is None:
            part = source_part.copyWithOptions_(63)
            part.setName_('DoubleArrowTail.part')
            part.unicodes = []
            part.export = False
            font.addGlyph_(part)
        part.setLayers_(NSMutableDictionary.dictionaryWithDictionary_(flattened))
        for key in ('leftMetricsKey','rightMetricsKey','widthMetricsKey'):
            setattr(part,key,None)
        for layer in part.layers:
            for key in ('leftMetricsKey','rightMetricsKey','widthMetricsKey'):
                setattr(layer,key,None)
            layer.setWidth_(round(float(layer.bounds.size.width)*.6))

    def install_helper(name, source_name, mirrored=False):
        helper = font.glyphs[name]
        if helper is not None and not boolean_value(rebuildHelpers):
            return helper
        source = font.glyphs[source_name]
        copied = source.copyWithOptions_(63)
        copied.setName_(name)
        copied.unicodes = []
        copied.export = False
        offsets = {}
        for layer in copied.layers:
            reference = font.glyphs['ArrowEnd.lft'].layers[str(layer.layerId)]
            tail = next(c for c in reference.components if str(c.componentName) == '_smart.ArrowTail')
            offsets[str(layer.layerId)] = round(float(tail.bounds.size.width) * .6)
        if helper is None:
            helper = copied
            font.addGlyph_(helper)
        else:
            helper.setLayers_(NSMutableDictionary.dictionaryWithDictionary_(
                {str(layer.layerId): layer.copy() for layer in copied.layers}))
        for layer in helper.layers:
            delta = offsets[str(layer.layerId)]
            old_width = float(layer.width)
            components = list(layer.components)
            if mirrored:
                assert len(components) == 1
                component = components[0]
                matrix = tuple(float(v) for v in component.transform)
                component.setComponentName_('DoubleArrowTail.lft')
                component.setAlignment_(-1)
                a,b,c,d,x,y = matrix
                transform(component, (a,b,c,d,x+delta,y))
            else:
                tail = next(c for c in components if str(c.componentName) == '_smart.ArrowTail')
                second = tail.copy()
                matrix = tuple(float(v) for v in tail.transform)
                for component in components:
                    current = tuple(float(v) for v in component.transform)
                    component.setAlignment_(-1)
                    a,b,c,d,x,y = current
                    transform(component, (a,b,c,d,x+(delta if component != tail else 0),y))
                second.setAlignment_(-1)
                a,b,c,d,x,y = matrix
                transform(second, (a,b,c,d,x+delta,y))
                tail.setComponentName_('DoubleArrowTail.part')
                layer.setShapes_([tail, second] + [c for c in components if c != tail])
            layer.setWidth_(old_width+delta)
            for anchor in layer.anchors:
                if str(anchor.name) == '#exit':
                    anchor.position = NSMakePoint(float(anchor.position.x)+delta, float(anchor.position.y))
            layer.setNeedUpdateShapes()
            if not mirrored:
                for component in layer.components:
                    component.setAlignment_(1)
                layer.setNeedsAlignment()
                layer.doAlignComponents()
        return helper

    install_helper('DoubleArrowTail.lft', 'ArrowEnd.lft')
    install_helper('DoubleArrowTail.rgt', 'leftTailArrow.rgt', mirrored=True)
    action_normalize_double_tail_spacing(font,verbose=verbose)
    if glyph is None:
        return ['DoubleArrowTail.lft', 'DoubleArrowTail.rgt']
    source_name, helper_name = names[glyph]
    source = font.glyphs[source_name]
    if source is None:
        raise RuntimeError('Missing single arrow-tail: ' + source_name)
    old_widths = {str(layer.layerId): float(layer.width) for layer in existing.layers} if existing else {}
    if existing is None:
        existing = source.copyWithOptions_(63)
        existing.setName_(glyph)
        existing.unicodes = ['291B' if glyph == 'leftDoubleArrowTail' else '291C']
        font.addGlyph_(existing)
    copied_layers = [layer.copy() for layer in source.layers]
    existing.setLayers_(NSMutableDictionary.dictionaryWithDictionary_(
        {str(layer.layerId): layer for layer in copied_layers}))
    for layer in existing.layers:
        components = list(layer.components)
        assert len(components) == 3, (glyph, layer.name)
        tail_index = 2 if glyph == 'leftDoubleArrowTail' else 0
        components[tail_index].setComponentName_(helper_name)
        desired = old_widths.get(str(layer.layerId), float(layer.width))
        ends = [font.glyphs[str(c.componentName)].layers[str(layer.layerId)] for c in (components[0],components[-1])]
        shaft_width = desired-sum(float(end.width) for end in ends)
        shaft = components[1]
        base = font.glyphs[str(shaft.componentName)].layers[str(layer.layerId)]
        if shaft_width <= 0 or float(base.width) <= 0:
            raise RuntimeError('Insufficient shaft space: %s / %s' % (glyph,layer.name))
        a,b,c,d,x,y = (float(v) for v in shaft.transform)
        transform(shaft, (shaft_width/float(base.width),b,c,d,x,y))
        for component in components:
            component.setAlignment_(1)
        layer.setNeedsAlignment()
        layer.doAlignComponents()
        # Automatic alignment also accounts for end bearings and entry anchors.
        # Correct the shaft from the native measured result, not summed advances.
        for _attempt in range(3):
            error = desired-float(layer.width)
            if abs(error) <= 1.1:
                break
            a,b,c,d,x,y = (float(v) for v in shaft.transform)
            transform(shaft,(a+error/float(base.width),b,c,d,x,y))
            layer.setNeedsAlignment()
            layer.doAlignComponents()
        if abs(float(layer.width)-desired) > 1.1:
            raise RuntimeError('Double-tail advance changed: %s / %s' % (glyph,layer.name))
    entries = ([['Arrowend.lft',0,30,30],['Arrow.ext',1,450,450],[helper_name,0,30,0]]
               if glyph == 'leftDoubleArrowTail' else
               [[helper_name,0,0,30],['Arrow.ext',1,450,450],['Arrowend.rgt',0,450,450]])
    action_set_math_plugin_assembly(font, glyph=glyph, direction='h', entries=entries)
    action_normalize_double_tail_spacing(font,verbose=verbose)
    return existing


def action_restore_horizontal_arrow_defaults(font, verbose=False, glyph=None, overwrite=False,
                                             snapshot='horizontal_arrow_defaults.json', **_kwargs):
    """Restore the reviewed horizontal design; dependencies retain later edits."""
    import json
    snapshot_path = os.path.join(os.path.dirname(__file__), snapshot)
    with open(snapshot_path, encoding='utf-8') as stream:
        archive = json.load(stream)
    if set(str(m.id) for m in font.masters) != set(archive['masters']):
        raise RuntimeError('Horizontal arrow snapshot belongs to a different master set.')
    records = archive['glyphs']
    names = [glyph] if glyph else archive['horizontal'] + archive['helpers']
    if any(name not in records for name in names):
        raise RuntimeError('Missing horizontal arrow snapshot.')
    if not overwrite:
        for name in names:
            if font.glyphs[name] is not None and not glyph_is_empty(font.glyphs[name]):
                raise RecipeStopped('Glyph %s already exists. Enable Overwrite glyphs to replace it.' % name)
    needed = set(names)
    pending = list(names)
    while pending:
        name = pending.pop()
        for layer in records[name]['layers']:
            for shape in layer.get('shapes', []):
                dependency = shape.get('ref')
                if dependency in records and dependency not in needed and font.glyphs[dependency] is None:
                    needed.add(dependency)
                    pending.append(dependency)
    # Load through the font reader, which resolves intermediate-layer axis
    # coordinates. Parsing standalone glyph dictionaries bypasses that context.
    from GlyphsApp import GSFont
    source_path = os.path.join(os.path.dirname(__file__), 'horizontal_arrow_defaults.glyphspackage')
    source_font = GSFont(source_path)
    parsed = {}
    for name in sorted(needed):
        source = source_font.glyphs[name]
        if source is None:
            raise RuntimeError('Missing native horizontal arrow source: ' + name)
        parsed[name] = source.copyWithOptions_(63)
    # Smart-axis IDs are local to a loaded font. The native file stores axis
    # names, but its reader resolves those names to the donor's in-memory IDs.
    # Translate explicit settings before attaching copied layers to this font.
    for native in parsed.values():
        for layer in native.layers:
            for component in layer.components:
                settings = component.pieceSettings()
                if not settings:
                    continue
                base_name = str(component.componentName)
                source_base = source_font.glyphs[base_name]
                target_base = font.glyphs[base_name] or parsed.get(base_name)
                if source_base is None or target_base is None:
                    raise RuntimeError('Missing smart component source: ' + base_name)
                target_axes = {str(axis.name): str(axis.id) for axis in target_base.axes}
                axis_ids = {str(axis.id): target_axes[str(axis.name)]
                            for axis in source_base.axes if str(axis.name) in target_axes}
                component.setPieceSettings_({axis_ids.get(str(key), str(key)): val
                                             for key, val in settings.items()})
    for name, native in parsed.items():
        existing = font.glyphs[name]
        if existing is None:
            font.addGlyph_(native)
        else:
            from Foundation import NSMutableDictionary
            layers = NSMutableDictionary.dictionary()
            for layer in native.layers:
                layers[str(layer.layerId)] = layer.copy()
            existing.setLayers_(layers)
            for key in ('leftMetricsKey','rightMetricsKey','widthMetricsKey'):
                setattr(existing, key, getattr(native,key,None))
            for key in list(existing.userData.keys()):
                del existing.userData[key]
            for key in native.userData.keys():
                existing.userData[key] = native.userData[key]
        log('Restored horizontal arrow default: ' + name, verbose)
    return sorted(parsed)


def action_build_three_bucket_horizontal_arrows(font, verbose=False, glyph=None,
                                               glyphs=None, rebuildHelpers=False,
                                               overwrite=False, reportPath=None, **_kwargs):
    """Build the horizontal-only trial without editing shared vertical/long donors."""
    import importlib.util
    path = os.path.join(os.path.dirname(__file__), "..", "arrows", "horizontal_three_buckets.py")
    spec = importlib.util.spec_from_file_location("somerville_horizontal_three_buckets", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build(font, glyph=glyph, glyphs=glyphs,
                        rebuild_helpers=boolean_value(rebuildHelpers), overwrite=overwrite,
                        report_path=reportPath, verbose=verbose)


def action_build_mirrored_horizontal_parts(font, verbose=False, overwrite=False, **kwargs):
    import importlib.util
    path = os.path.join(os.path.dirname(__file__), '..', 'arrows', 'mirrored_horizontal_parts.py')
    spec = importlib.util.spec_from_file_location('mirrored_horizontal_parts_recipe', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build(font, overwrite=overwrite, verbose=verbose, **kwargs)


def action_build_rotated_vertical_arrows(font, verbose=False, overwrite=False, **kwargs):
    import importlib.util
    path = os.path.join(os.path.dirname(__file__), '..', 'arrows', 'rotated_vertical_arrows.py')
    spec = importlib.util.spec_from_file_location('rotated_vertical_recipes', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build(font, overwrite=overwrite, verbose=verbose, **kwargs)


def action_arrange_comparison_over_equal(font, verbose=False, glyph=None, gap=50, **kwargs):
    """Arrange a comparison and full equal, optionally using donor anchors."""
    bases = {"lessoverequal": ("less", "2266"), "greateroverequal": ("greater", "2267"), "doubleLineEqualToOrGreaterThan": ("greater", "2A9A")}
    from GlyphsApp import GSComponent
    if glyph not in bases:
        raise RuntimeError('Unknown comparison over equal: ' + str(glyph))
    comparison, unicode = bases[glyph]
    target = font.glyphs[glyph]
    if target is None:
        raise RuntimeError('Create target before arranging: ' + glyph)
    for name in (comparison,'equal'):
        if font.glyphs[name] is None:
            raise RuntimeError('Missing dependency: ' + name)
    if kwargs.get('useAnchors'):
        equal_base=kwargs.get('baseGlyph')=='equal'
        base_name='equal' if equal_base else comparison
        attached_name=comparison if equal_base else 'equal'
        outgoing=kwargs.get('attachmentAnchor','less.top') if equal_base else 'equal.bottom'
        incoming='_less' if equal_base else '_equal'
        for layer in target.layers:
            mid=layer.associatedMasterId
            if font.glyphs[base_name].layers[mid].anchors[outgoing] is None or font.glyphs['less' if equal_base else 'equal'].layers[mid].anchors[incoming] is None:
                raise RuntimeError('Missing equal attachment anchors: '+layer.name)
        for layer in target.layers:
            base=GSComponent(base_name)
            attached=GSComponent(attached_name)
            attached.anchor=outgoing
            layer.setShapes_([base,attached])
            base.setAlignment_(-1)
            attached.setAlignment_(1)
            layer.leftMetricsKey=None;layer.rightMetricsKey=None;layer.widthMetricsKey=None
            layer.setWidthFast_(font.glyphs[comparison].layers[layer.associatedMasterId].width)
            layer.setNeedsAlignment();layer.doAlignComponents()
            before=[tuple(c.transform) for c in layer.components]
            bounds=layer.bounds
            axis=float(math_axis_for_layer(font,layer))
            dy=float(round(axis-float(bounds.origin.y+bounds.size.height/2)))
            for c,t in zip(layer.components,before):
                t=list(t);t[5]+=dy
                c.setTransformStructFast_grid_(tuple(t),(0.,0.,0,0,1,1,0,1))
            layer.setNeedUpdateShapes();layer.setNeedsAlignment();layer.doAlignComponents()
            if not attached.doesAttach():raise RuntimeError('Equal attachment failed')
            bounds=layer.bounds
            if abs(float(bounds.origin.y+bounds.size.height/2)-axis)>0.50001:raise RuntimeError('Stack centering failed')
        target.resetMasterCompatibilityCheckStatus()
        if not target.mastersCompatible:raise RuntimeError('Incompatible comparison over equal')
        return target
    plan = []
    for layer in target.layers:
        mid = str(layer.associatedMasterId)
        upper = font.glyphs[comparison].layers[mid]
        lower = font.glyphs['equal'].layers[mid]
        ub, lb = upper.bounds, lower.bounds
        axis = float(math_axis_for_layer(font,layer))
        full_height = ub.size.height+float(gap)+lb.size.height
        top = axis+full_height/2
        center = ub.origin.x+ub.size.width/2
        upper_y = top-ub.origin.y-ub.size.height
        lower_y = top-ub.size.height-float(gap)-lb.origin.y-lb.size.height
        plan.append((layer,float(upper.width),
                     (1,0,0,1,0,upper_y),
                     (1,0,0,1,center-lb.origin.x-lb.size.width/2,lower_y)))
    for layer,width,upper_transform,lower_transform in plan:
        components = [GSComponent(comparison),GSComponent('equal')]
        layer.setShapes_(components)
        for component,transform in zip(components,(upper_transform,lower_transform)):
            component.setAlignment_(-1)
            component.setTraverseAnchors_(False)
            component.setTransformStructFast_grid_(transform,(0.,0.,0,0,1,1,0,1))
        layer.setWidthFast_(width)
        layer.setNeedUpdateShapes()
        if verbose:
            print('Arranged',glyph,layer.name,'top',comparison,'bottom equal','gap',float(gap))
    return target



def action_build_equals_with_asterisk(font, verbose=False, overwrite=False, **kwargs):
    import importlib.util
    path=os.path.join(os.path.dirname(__file__),'..','math','equals_with_asterisk.py')
    spec=importlib.util.spec_from_file_location('equals_asterisk_recipe',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.build(font,verbose=verbose,overwrite=overwrite,**kwargs)


def action_build_circle_on_right_arrow(font, verbose=False, overwrite=False, **kwargs):
    import importlib.util
    path=os.path.join(os.path.dirname(__file__),'..','arrows','circle_on_right_arrow.py')
    spec=importlib.util.spec_from_file_location('circle_on_arrow_recipe',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.build(font,helpers=globals(),overwrite=overwrite,verbose=verbose,**kwargs)


def action_build_mirrored_tip_arrow(font, verbose=False, overwrite=False, **kwargs):
    import importlib.util
    path=os.path.join(os.path.dirname(__file__),'..','arrows','mirrored_tip_arrows.py')
    spec=importlib.util.spec_from_file_location('mirrored_tip_recipe',path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build(font,verbose=verbose,overwrite=overwrite,**kwargs)


def action_build_diagonal_arrow_family(font, verbose=False, overwrite=False, **kwargs):
    import importlib.util
    path = os.path.join(os.path.dirname(__file__), '..', 'arrows', 'diagonal_arrow_family.py')
    spec = importlib.util.spec_from_file_location('diagonal_arrow_family_recipe', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build(font, overwrite=overwrite, verbose=verbose, **kwargs)


def action_build_rotated_northeast_arrow(font, verbose=False, overwrite=False, **kwargs):
    import importlib.util
    path = os.path.join(os.path.dirname(__file__), '..', 'arrows', 'rotated_northeast_arrow.py')
    spec = importlib.util.spec_from_file_location('rotated_northeast_recipe', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.build(font, overwrite=overwrite, verbose=verbose, **kwargs)
    module.verify(font)
    return result


def action_build_rotated_up_arrow(font, verbose=False, overwrite=False, **kwargs):
    import importlib.util
    path=os.path.join(os.path.dirname(__file__),"..","arrows","rotated_uparrow.py")
    spec=importlib.util.spec_from_file_location("rotated_uparrow_recipe",path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.build(font,overwrite=overwrite,verbose=verbose,**kwargs)


def action_arrange_double_colon_equal(font, verbose=False, **kwargs):
    import importlib.util
    path=os.path.join(os.path.dirname(__file__),"double_colon_equal.py")
    spec=importlib.util.spec_from_file_location("double_colon_equal_recipe_runtime",path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.run(font,helpers=globals(),verbose=verbose,**kwargs)


def _equivalence_dot_module():
    import importlib.util
    path=os.path.join(os.path.dirname(os.path.dirname(__file__)),"math","equivalence_dot_recipes.py")
    spec=importlib.util.spec_from_file_location("equivalence_dot_recipes",path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def action_prepare_equivalence_dot_anchors(font,verbose=False,**kwargs):
    return _equivalence_dot_module().prepare_anchors(font,globals(),verbose=verbose,**kwargs)


def action_build_equivalence_four_dot_mark(font,verbose=False,**kwargs):
    return _equivalence_dot_module().build_four_dot_mark(font,globals(),verbose=verbose,**kwargs)


def action_build_auto_colon_equals(font, verbose=False, **kwargs):
    import importlib.util
    path=os.path.join(os.path.dirname(__file__),"auto_colon_equals.py")
    spec=importlib.util.spec_from_file_location("auto_colon_equals_recipe",path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.run(font,helpers=globals(),verbose=verbose,**kwargs)


def action_arrange_stacked_double_line_relation(font,verbose=False,**kwargs):
    import importlib.util
    path=os.path.join(os.path.dirname(__file__),"stacked_double_line_relations.py")
    spec=importlib.util.spec_from_file_location("stacked_double_line_relations_recipe",path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.run(font,helpers=globals(),verbose=verbose,**kwargs)


def action_prepare_approaches_anchor(font, verbose=False, **kwargs):
    equal = font.glyphs['equal']
    if equal is None:
        raise RuntimeError('Missing equal')
    plan = []
    for layer in equal.layers:
        if not (layer.isMasterLayer or layer.isSpecialLayer):
            continue
        top = layer.anchors['center.top']
        if top is None:
            raise RuntimeError('Missing equal reference anchor: ' + layer.name)
        bounds = layer.bounds
        gap = float(top.position.y - bounds.origin.y - bounds.size.height)
        plan.append((layer, float(bounds.origin.x) + 65, float(bounds.origin.y) - gap))
    for layer, x, y in plan:
        if not set_layer_anchor(layer, 'dot.bottomleft', (x, y)):
            raise RuntimeError('Could not set dot.bottomleft')
    return equal


def action_prepare_equal_corner_dot_anchors(font, verbose=False, **kwargs):
    equal = font.glyphs['equal']
    if equal is None:
        raise RuntimeError('Missing equal')
    plan = []
    for layer in equal.layers:
        if not (layer.isMasterLayer or layer.isSpecialLayer):
            continue
        anchor = layer.anchors['dot.bottomleft']
        if anchor is None:
            raise RuntimeError('Missing dot.bottomleft: ' + layer.name)
        bounds = layer.bounds
        x, y = float(anchor.position.x), float(anchor.position.y)
        right = float(2*bounds.origin.x + bounds.size.width - x)
        top = float(2*bounds.origin.y + bounds.size.height - y)
        plan.append((layer, [('dot.bottomright', (right, y)),
                             ('dot.topleft', (x, top)),
                             ('dot.topright', (right, top))]))
    for layer, anchors in plan:
        for name, position in anchors:
            if not set_layer_anchor(layer, name, position):
                raise RuntimeError('Could not set ' + name)
    return equal


def action_finalize_equal_four_dots(font, verbose=False, glyph='equalsSignWithTwoDotsAboveAndTwoDotsBelow', anchorNames=None, **kwargs):
    target = font.glyphs[glyph]
    names = anchorNames or ['dot.topleft', 'dot.topright', 'dot.bottomleft', 'dot.bottomright']
    for layer in target.layers:
        components = list(layer.components)
        if len(components) != len(names) + 1:
            raise RuntimeError('Unexpected number of mathdot components')
        for component, anchor in zip(components[1:], names):
            component.anchor = anchor
        for component in components:
            component.setAlignment_(1)
        layer.setNeedsAlignment()
        layer.doAlignComponents()
    return target


def action_prepare_equal_center_bottom(font, verbose=False, **kwargs):
    equal = font.glyphs['equal']
    if equal is None:
        raise RuntimeError('Missing equal')
    plan = []
    for layer in equal.layers:
        if not (layer.isMasterLayer or layer.isSpecialLayer):
            continue
        top = layer.anchors['center.top']
        if top is None:
            raise RuntimeError('Missing center.top: ' + layer.name)
        bounds = layer.bounds
        plan.append((layer, float(top.position.x),
                     float(2*bounds.origin.y + bounds.size.height - top.position.y)))
    for layer, x, y in plan:
        if not set_layer_anchor(layer, 'center.bottom', (x, y)):
            raise RuntimeError('Could not set center.bottom')
    return equal


def action_build_excess(font, verbose=False, **kwargs):
    import importlib.util
    path = os.path.join(os.path.dirname(__file__), 'excess.py')
    spec = importlib.util.spec_from_file_location('excess_recipe', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.run(font, helpers=globals(), verbose=verbose, **kwargs)


def action_arrange_geometric_proportion(font, verbose=False, **kwargs):
    import importlib.util
    path = os.path.join(os.path.dirname(__file__), 'geometric_proportion.py')
    spec = importlib.util.spec_from_file_location('geometric_proportion_recipe', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.run(font, helpers=globals(), verbose=verbose, **kwargs)


def _single_line_not_equal_action(method, font, verbose=False, **kwargs):
    import importlib.util
    path = os.path.join(os.path.dirname(__file__), 'single_line_not_equal.py')
    spec = importlib.util.spec_from_file_location('single_line_not_equal_recipe', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, method)(font, helpers=globals(), verbose=verbose, **kwargs)


def action_prepare_minus_not_anchor(font, verbose=False, **kwargs):
    return _single_line_not_equal_action('prepare', font, verbose=verbose, **kwargs)


def action_arrange_single_line_not_equal(font, verbose=False, **kwargs):
    return _single_line_not_equal_action('arrange', font, verbose=verbose, **kwargs)


def _anchored_negation_action(method, font, verbose=False, **kwargs):
    import importlib.util
    path = os.path.join(os.path.dirname(__file__), 'anchored_negation.py')
    spec = importlib.util.spec_from_file_location('anchored_negation_recipe', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, method)(font, helpers=globals(), verbose=verbose, **kwargs)


def action_prepare_negation_anchor(font, verbose=False, **kwargs):
    return _anchored_negation_action('prepare', font, verbose=verbose, **kwargs)


def action_prepare_negation_smart_anchor(font, verbose=False, **kwargs):
    return _anchored_negation_action('prepare_smart', font, verbose=verbose, **kwargs)


def action_arrange_anchored_negation(font, verbose=False, **kwargs):
    return _anchored_negation_action('arrange', font, verbose=verbose, **kwargs)


def action_build_sim_relation(font, verbose=False, **kwargs):
    import importlib.util
    path = os.path.join(os.path.dirname(__file__), 'sim_relations.py')
    spec = importlib.util.spec_from_file_location('sim_relations_recipe', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.run(font, helpers=globals(), verbose=verbose, **kwargs)


def _subset_relation_action(method,font,verbose=False,**kwargs):
    import importlib.util
    path=os.path.join(os.path.dirname(__file__),'subset_relations.py')
    spec=importlib.util.spec_from_file_location('subset_relations_runtime',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return getattr(module,method)(font,helpers=globals(),verbose=verbose,**kwargs)


def action_prepare_subset_relation_anchors(font,verbose=False,**kwargs):
    return _subset_relation_action('prepare',font,verbose=verbose,**kwargs)


def action_build_subset_relation(font,verbose=False,**kwargs):
    return _subset_relation_action('run',font,verbose=verbose,**kwargs)


def _square_subset_action(method,font,verbose=False,**kwargs):
    import importlib.util
    path=os.path.join(os.path.dirname(__file__),'square_subset_relations.py')
    spec=importlib.util.spec_from_file_location('square_subset_relations_runtime',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return getattr(module,method)(font,helpers=globals(),verbose=verbose,**kwargs)


def action_prepare_square_subset_anchors(font,verbose=False,**kwargs):
    return _square_subset_action('prepare',font,verbose=verbose,**kwargs)


def action_build_square_subset_relation(font,verbose=False,**kwargs):
    return _square_subset_action('run',font,verbose=verbose,**kwargs)


def action_build_precedence_relation(font, verbose=False, **kwargs):
    import importlib.util
    path=os.path.join(os.path.dirname(__file__),'precedence_relations.py')
    spec=importlib.util.spec_from_file_location('precedence_relations_runtime',path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.run(font,**kwargs)


ACTION_REGISTRY = {
    "buildPrecedenceRelation": action_build_precedence_relation,
    "prepareSquareSubsetRelationAnchors": action_prepare_square_subset_anchors,
    "buildSquareSubsetRelation": action_build_square_subset_relation,
    "prepareSubsetRelationAnchors": action_prepare_subset_relation_anchors,
    "buildSubsetRelation": action_build_subset_relation,
    "buildSimRelation": action_build_sim_relation,
    "prepareNegationAnchor": action_prepare_negation_anchor,
    "prepareNegationSmartAnchor": action_prepare_negation_smart_anchor,
    "arrangeAnchoredNegation": action_arrange_anchored_negation,
    "prepareMinusNotAnchor": action_prepare_minus_not_anchor,
    "arrangeSingleLineNotEqual": action_arrange_single_line_not_equal,
    "arrangeGeometricProportion": action_arrange_geometric_proportion,
    "prepareEqualCenterBottom": action_prepare_equal_center_bottom,
    "prepareEqualCornerDotAnchors": action_prepare_equal_corner_dot_anchors,
    "finalizeEqualFourDots": action_finalize_equal_four_dots,
    "prepareApproachesAnchor": action_prepare_approaches_anchor,
    "buildExcess": action_build_excess,
    "arrangeComparisonOverEqual": action_arrange_comparison_over_equal,
    "buildRotatedVerticalArrows": action_build_rotated_vertical_arrows,
    "buildMirroredHorizontalParts": action_build_mirrored_horizontal_parts,
    "arrangeStackedDoubleLineRelation": action_arrange_stacked_double_line_relation,
    "buildAutoColonEquals": action_build_auto_colon_equals,
    "prepareEquivalenceDotAnchors": action_prepare_equivalence_dot_anchors,
    "buildEquivalenceFourDotMark": action_build_equivalence_four_dot_mark,
    "buildRotatedUpArrow": action_build_rotated_up_arrow,
    "buildRotatedNorthEastArrow": action_build_rotated_northeast_arrow,
    "buildDiagonalArrowFamily": action_build_diagonal_arrow_family,
    "buildMirroredTipArrow": action_build_mirrored_tip_arrow,
    "buildCircleOnRightArrow": action_build_circle_on_right_arrow,
    "buildEqualsWithAsterisk": action_build_equals_with_asterisk,
    "arrangeDoubleColonEqual": action_arrange_double_colon_equal,
    "stackThreeRightArrows": action_stack_three_right_arrows,
    "buildUptack": action_build_uptack,
    "arrangeColonEquals": action_arrange_colonequals,
    "arrangeProportion": action_arrange_proportion,
    "arrangeTherefore": action_arrange_therefore,
    "prepareMultiplyDotAnchor": action_prepare_multiply_dot_anchor,
    "buildVectorCrossProduct": action_build_vector_cross_product,
    "stackFourMinus": action_stack_four_minus,
    "buildThreeBucketHorizontalArrows": action_build_three_bucket_horizontal_arrows,
    "normalizeDoubleTailSpacing": action_normalize_double_tail_spacing,
    "setStackedAttachmentAnchors": action_set_stacked_attachment_anchors,
    "buildDoubleTailArrow": action_build_double_tail_arrow,
    "restoreHorizontalArrowDefaults": action_restore_horizontal_arrow_defaults,
    "buildMultiplyFromPlus": action_build_multiply_from_plus,
    "copyAlignedSidebearings": action_copy_aligned_sidebearings,
    "prepareGreaterEquivalent": action_prepare_greater_equivalent,
    "stackSim": action_stack_sim,
    "buildCongruentDot": action_build_congruent_dot,
    "buildSimComparisonEqual": action_build_sim_comparison_equal,
    "buildApproxEqualAttachment": action_build_approx_equal_attachment,
    "stackLessMinusGreater": action_stack_less_minus_greater,
    "stackLessOrGreater": action_stack_less_or_greater,
    "prepareLessRelationAnchors": action_prepare_less_relation_anchors,
    "buildEmBlock": action_build_em_block,
    "createGlyph": action_create_glyph,
    "copyGlyphWithComponentReplacements": action_copy_glyph_with_component_replacements,
    "expandIntegralWithBullet": action_expand_integral_with_bullet,
    "expandMaskedRectangularIntegral": action_expand_masked_integral,
    "expandMaskedPointIntegral": action_expand_masked_integral,
    "expandPointIntegralEndpoint": action_expand_point_integral_endpoint,
    "expandIntegralWrapper": action_expand_integral_wrapper,
    "sizeCircledDash": action_size_circled_dash,
    "fitDividingTack": action_fit_dividing_tack,
    "fitSuperimposedTimes": action_fit_superimposed_times,
    "sizeCircledTack": action_size_circled_tack,
    "placeIntegralComponents": action_place_integral_components,
    "sizeIntegralTimes": action_size_integral_times,
    "sizeIntegralRectangle": action_size_integral_rectangle,
    "doubleIntegralStroke": action_double_integral_stroke,
    "sizeIntegralCrossbar": action_size_integral_crossbar,
    "mapLayerAxisToComponent": action_map_layer_axis_to_component,
    "createSmartOverlay": action_create_smart_overlay,
    "copySmartGlyphWithComponentOffsets": action_copy_smart_glyph_with_component_offsets,
    "setGlyphMetadata": action_set_glyph_metadata,
    "mirrorSourceGlyph": action_mirror_source_glyph,
    "buildSubset": action_build_subset,
    "buildLogicalConnective": action_build_logical_connective,
    "buildEquivalence": action_build_equivalence,
    "arrangeEllipsis": action_arrange_ellipsis,
    "addComponent": action_add_component,
    "addComponents": action_add_components,
    "setComponentAnchor": action_set_component_anchor,
    "disableComponentAlignment": action_disable_component_alignment,
    "enableComponentAlignment": action_enable_component_alignment,
    "setComponentPosition": action_set_component_position,
    "addAnchorAtRightEdgeComponentMidpoint": action_add_anchor_at_right_edge_component_midpoint,
    "addAnchorAtAdvanceWidthComponentMidpoint": action_add_anchor_at_advance_width_component_midpoint,
    "addAnchorAtXComponentMidpoint": action_add_anchor_at_x_component_midpoint,
    "addAnchorAtXShiftedSourceBoundsMidpoint": action_add_anchor_at_x_shifted_source_bounds_midpoint,
    "addAnchorAtRightEdgeShiftedSourceBoundsMidpoint": action_add_anchor_at_right_edge_shifted_source_bounds_midpoint,
    "placeComponentSequenceByWidths": action_place_component_sequence_by_widths,
    "alignComponentSequenceAnchors": action_align_component_sequence_anchors,
    "alignComponentMidpointToMathAxis": action_align_component_midpoint_to_math_axis,
    "alignComponentAnchorsToMathAxis": action_align_component_anchors_to_math_axis,
    "alignComponentBottomToBaseline": action_align_component_bottom_to_baseline,
    "alignComponentBottomToBaselineAndAnchorX": action_align_component_bottom_to_baseline_and_anchor_x,
    "alignComponentBottomToDescender": action_align_component_bottom_to_descender,
    "alignComponentPairsByAnchors": action_align_component_pairs_by_anchors,
    "flipComponents": action_flip_components,
    "flipComponentsAcrossYAxis": action_flip_components_across_y_axis,
    "flipComponentsAcrossHorizontalLine": action_flip_components_across_horizontal_line,
    "rotateComponents": action_rotate_components,
    "copyLayerMetrics": action_copy_layer_metrics,
    "setWidthFromComponent": action_set_width_from_component,
    "setSideMetricsFromComponentSequence": action_set_side_metrics_from_component_sequence,
    "setSideBearings": action_set_side_bearings,
    "alignComponentRightBoundsAndSetMetrics": action_align_component_right_bounds_and_set_metrics,
    "alignComponentLeftBoundsAndSetMetrics": action_align_component_left_bounds_and_set_metrics,
    "setSideMetricKeys": action_set_side_metric_keys,
    "updateMetrics": action_update_metrics,
    "createHighLayers": action_create_high_layers,
    "setComponentAxisLowHigh": action_set_component_axis_low_high,
    "setComponentAxisValue": action_set_component_axis_value,
    "copyComponentAxisValue": action_copy_component_axis_value,
    "setMathPluginAssembly": action_set_math_plugin_assembly,
    "setComponentScaleByLayerName": action_set_component_scale_by_layer_name,
    "setHorizontalScale": action_set_horizontal_scale,
    "createSmartComponentVariants": action_create_smart_component_variants,
}


def run_action(font, action, verbose=False, overwrite_glyphs=False):
    function_name = action.get("function")
    function = ACTION_REGISTRY.get(function_name)
    if function is None:
        raise RuntimeError("Unknown recipe function: %s" % function_name)
    arguments = dict(action.get("arguments", {}))
    if function_name in ("buildSimRelation", "buildDiagonalArrowFamily", "buildMirroredTipArrow", "buildCircleOnRightArrow", "buildEqualsWithAsterisk"):
        arguments["overwrite"] = bool(overwrite_glyphs)
    if function_name in ("createGlyph", "createSmartOverlay", "createSmartComponentVariants", "copySmartGlyphWithComponentOffsets", "copyGlyphWithComponentReplacements", "restoreHorizontalArrowDefaults", "buildDoubleTailArrow", "setStackedAttachmentAnchors", "buildThreeBucketHorizontalArrows", "buildRotatedUpArrow", "buildRotatedNorthEastArrow", "buildMirroredHorizontalParts", "buildRotatedVerticalArrows", "buildEquivalenceFourDotMark"):
        arguments["overwrite"] = bool(overwrite_glyphs)
    return function(font, verbose=verbose, **arguments)


def glyph_names_touched_by_action(action):
    if action.get("type") != "call":
        return []

    function_name = action.get("function")
    arguments = dict(action.get("arguments", {}))
    if function_name == "buildSimRelation":
        return [arguments['glyph']]
    if function_name == "buildMirroredTipArrow":
        return [arguments['glyph']]
    if function_name == "buildCircleOnRightArrow":
        return ['rightArrow','rightArrowWithSmallCircle']
    if function_name == "buildEqualsWithAsterisk":
        return [arguments.get('glyph','equalsWithAsterisk')]
    if function_name == "buildAutoColonEquals":
        return [arguments.get("glyph","colonequals"),"_colonEqual.ratio","_colonEqual.equal"]
    if function_name == "buildRotatedVerticalArrows":
        import json
        with open(os.path.join(os.path.dirname(__file__), "..", "arrows", "rotated_vertical_inventory.json")) as stream:
            rows = json.load(stream)
        return [n for r in rows if not arguments.get("glyph") or arguments["glyph"] == r["glyph"] for n in (r["glyph"], "_vertical."+r["glyph"]+".mid", "_vertical."+r["glyph"]+".leftEnd", "_vertical."+r["glyph"]+".rightEnd")]
    if function_name == "buildMirroredHorizontalParts":
        return ["leftTwoHeadedArrowFromBar", "leftTwoHeadedArrowFromBar.lft.horizontal", "leftTwoHeadedArrowFromBar.rgt.horizontal"]
    if function_name == "buildRotatedUpArrow":
        return ["upArrow","_upArrow.tail","_upArrow.mid","_upArrow.head"]
    if function_name == "buildRotatedNorthEastArrow":
        return ["northEastArrow", "_northEastArrow.tail", "_northEastArrow.mid", "_northEastArrow.head"]
    if function_name == "buildDiagonalArrowFamily":
        import importlib.util
        path = os.path.join(os.path.dirname(__file__), '..', 'arrows', 'diagonal_arrow_family.py')
        spec = importlib.util.spec_from_file_location('diagonal_family_inventory', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return [n for n, _ in module.ROWS if n != 'northEastArrow'] + list(module.NEW_HELPERS)
    if function_name == "buildThreeBucketHorizontalArrows":
        return [arguments["glyph"]] if arguments.get("glyph") else list(arguments.get("glyphs", []))
    if function_name in ("createGlyph", "createSmartOverlay", "copySmartGlyphWithComponentOffsets", "copyGlyphWithComponentReplacements", "restoreHorizontalArrowDefaults", "buildDoubleTailArrow", "setStackedAttachmentAnchors", "buildEquivalenceFourDotMark"):
        glyph_name = arguments.get("glyph")
        return [glyph_name] if glyph_name else []

    if function_name == "createSmartComponentVariants":
        glyph_name = arguments.get("glyph")
        if not glyph_name:
            return []
        values = number_list(arguments.get("values"))
        if values is None:
            try:
                variant_count = int(arguments.get("N", 1))
            except Exception:
                variant_count = 1
        else:
            variant_count = max(0, len(values) - 1)
        try:
            start_number = int(arguments.get("startNumber", 1))
        except Exception:
            start_number = 1
        return [
            variant_name(glyph_name, number)
            for number in range(start_number, start_number + variant_count)
        ]

    return []


def glyph_names_affected_by_action(action):
    """Include edited existing glyphs as well as newly generated variants.

    Keep this separate from the generated-glyph list used to open result tabs.
    """
    if action.get("type") != "call":
        return []
    arguments = action.get("arguments", {})
    glyph_name = arguments.get("glyph")
    names = [glyph_name] if glyph_name else []
    names.extend(glyph_names_touched_by_action(action))
    if glyph_name and arguments.get("variantCount") is not None:
        names.extend(variant_names(glyph_name, arguments["variantCount"]))
    return unique_strings(names)


def refresh_recipe_spacing(font, glyph_names, verbose=False, metrics_masters_only=False, defer_spacing=False):
    """Refresh caches after all recipe edits, with component sources first.

    Respect automatic alignment, but do not apply metrics keys or assign saved
    LSB/RSB values: the purpose is to measure the final geometry afresh.
    """
    glyphs = {}
    layers = {}
    for name in unique_strings(glyph_names):
        glyph = glyph_for_name(font, name)
        if glyph is None:
            continue
        glyphs[name] = glyph
        stored_layers = list(glyph.layers)
        layers[name] = list(stored_layers)
        for layer in stored_layers:
            if safe_call(getattr(layer, "hasBackground", False), False):
                background = safe_call(getattr(layer, "background", None))
                if background is not None:
                    layers[name].append(background)

    ordered = []
    done = set()
    visiting = set()

    def visit(name):
        if name in done:
            return
        if name in visiting:
            raise RuntimeError("Spacing refresh: component dependency cycle at %s." % name)
        visiting.add(name)
        for layer in layers[name]:
            for component in layer_components(layer):
                source_name = component_name(component)
                if source_name in glyphs:
                    visit(source_name)
        visiting.remove(name)
        done.add(name)
        ordered.append(name)

    for name in glyphs:
        visit(name)

    refreshed = 0
    for name in ordered:
        for layer in layers[name]:
            try:
                if defer_spacing or (metrics_masters_only and not is_master_layer(layer)):
                    # Full-coordinate intermediate layers can make metrics-key
                    # synchronization recursively interpolate a deep component
                    # tree. Invalidate them for normal on-demand updates instead.
                    layer.setNeedUpdateShapes()
                    layer.setNeedsAlignment()
                    layer.setNeedUpdateMetrics()
                    continue
                components = layer_components(layer)
                for component in components:
                    component.baseGlyphsHasChanged()
                layer.setNeedUpdateShapes()
                if components:
                    layer.setNeedsAlignment()
                    layer.doAlignComponents()
                layer.setNeedUpdateMetrics()
                layer.updateMetrics()
                # Materialize both public values before returning to the caller.
                float(layer.LSB)
                float(layer.RSB)
                refreshed += 1
            except Exception as error:
                raise RuntimeError("Could not refresh spacing on %s / %s [%s]: %s"
                                   % (name, layer_name(layer), layer_id(layer), error)) from error
    if defer_spacing:
        log("Deferred alignment and spacing on %i affected glyph(s)." % len(glyphs), verbose)
        return refreshed
    log("Refreshed LSB/RSB on %i layer(s) in %i affected glyph(s)."
        % (refreshed, len(glyphs)), verbose)
    return refreshed


def run_recipe(recipe_file=DEFAULT_RECIPE_FILE, verbose=VERBOSE, overwrite_glyphs=False):
    font = Glyphs.font
    if font is None:
        raise RuntimeError("No font open.")
    recipe, template, parameters, actions, recipe_path_value, template_path_value = expanded_actions_from_recipe(recipe_file)
    log("Run Math Glyphs Recipe", verbose)
    log("Script version: %s" % SCRIPT_VERSION, verbose)
    log("Recipe: %s" % recipe_path_value, verbose)
    log("Template: %s" % template_path_value, verbose)
    log("Name: %s" % recipe.get("name", template.get("name", "<unnamed>")), verbose)
    log("Actions: %i" % len(actions), verbose)
    log("Overwrite glyphs: %s" % ("yes" if overwrite_glyphs else "no"), verbose)
    log("", verbose)
    prior_widths = {}
    prior_settings = {}
    if overwrite_glyphs and recipe.get("preserveComponentSettings"):
        target = font.glyphs[recipe["name"]]
        if target is not None:
            for layer in target.layers:
                for i, component in enumerate(layer.components):
                    values = component.pieceSettings()
                    if values:
                        prior_settings[(layer.layerId, i, component.componentName)] = dict(values)
    if overwrite_glyphs and recipe.get("preserveExistingWidths"):
        generated = {name for action in actions for name in glyph_names_touched_by_action(action)}
        for name in generated:
            existing = font.glyphs[name]
            if existing is not None:
                for layer in existing.layers:
                    prior_widths[(name, layer.associatedMasterId, layer.name)] = layer.width
    touched_glyphs = []
    affected_glyphs = []
    font.disableUpdateInterface()
    try:
        for index, action in enumerate(actions, 1):
            log("%i. %s" % (index, action.get("function")), verbose)
            arguments = action.get("arguments", {})
            existing = None
            if (action.get("function") == "copyGlyphWithComponentReplacements"
                    and boolean_value(arguments.get("onlyIfMissing", False))):
                existing = glyph_for_name(font, arguments.get("glyph"))
            kept_dependency = existing is not None and not glyph_is_empty(existing)
            run_action(font, action, verbose=verbose, overwrite_glyphs=overwrite_glyphs)
            if (prior_settings and action["function"] in ("addComponent", "addComponents")
                    and arguments.get("glyph") == recipe["name"]):
                for layer in font.glyphs[recipe["name"]].layers:
                    for i, component in enumerate(layer.components):
                        values = prior_settings.get((layer.layerId, i, component.componentName))
                        if values:
                            component.setPieceSettings_(values)
            touched_glyphs.extend(glyph_names_touched_by_action(action))
            if not kept_dependency:
                affected_glyphs.extend(glyph_names_affected_by_action(action))
        if prior_widths:
            for name in unique_strings(touched_glyphs):
                for layer in font.glyphs[name].layers:
                    key = (name, layer.associatedMasterId, layer.name)
                    if key in prior_widths:
                        layer.width = prior_widths[key]
        refresh_recipe_spacing(
            font, affected_glyphs, verbose=verbose,
            metrics_masters_only=boolean_value(recipe.get("refreshMetricsMastersOnly", False)),
            defer_spacing=boolean_value(recipe.get("deferSpacingRefresh", False)),
        )
    finally:
        font.enableUpdateInterface()
    log("", verbose)
    log("Done.", verbose)
    return dict(glyphs=unique_strings(touched_glyphs))
