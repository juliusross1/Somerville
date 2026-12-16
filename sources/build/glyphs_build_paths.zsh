# Resolve machine-local build dependencies. Override unusual installations with
# SOMERVILLE_GLYPHS_APP, SOMERVILLE_MATH_PLUGIN and/or SOMERVILLE_MATH_BOOTSTRAP.
# Use "$HOME/..." in overrides; a tilde inside quotes is not expanded by shells.
resolve_glyphs_build_paths() {
  local candidate resolved bootstrap
  local user_home="${1:-$HOME}"
  local -a app_candidates plugin_candidates

  if [[ -n "${SOMERVILLE_GLYPHS_APP:-}" ]]; then
    app_candidates=("$SOMERVILLE_GLYPHS_APP")
  else
    app_candidates=(
      /Applications/Glyphs\ 4205.app
      /Applications/Glyphs\ 4.205.app
      /Applications/Glyphs\ 4.app
      /Applications/Glyphs.app
      "$user_home/Applications/Glyphs 4205.app"
      "$user_home/Applications/Glyphs 4.205.app"
      "$user_home/Applications/Glyphs 4.app"
      "$user_home/Applications/Glyphs.app"
    )
  fi
  glyphs_app=""
  for candidate in "${app_candidates[@]}"; do
    if [[ -d "$candidate" ]]; then
      glyphs_app="$candidate"
      break
    fi
  done
  if [[ -z "$glyphs_app" ]]; then
    printf '%s\n' 'Cannot find the Glyphs application. Set SOMERVILLE_GLYPHS_APP to its .app path.' >&2
    return 1
  fi

  if [[ -n "${SOMERVILLE_MATH_PLUGIN:-}" ]]; then
    plugin_candidates=("$SOMERVILLE_MATH_PLUGIN")
  else
    plugin_candidates=(
      "$user_home/Library/Application Support/Glyphs 4/Plugins/MATHPlugin.glyphsPlugin"
      "$user_home/Developer/Glyphs-MATH-Plugin/MATHPlugin.glyphsPlugin"
      "$user_home/Documents/Glyphs-MATH-Plugin/MATHPlugin.glyphsPlugin"
      "$user_home/Library/Application Support/Glyphs 3/Plugins/MATHPlugin.glyphsPlugin"
    )
  fi
  math_plugin=""
  for candidate in "${plugin_candidates[@]}"; do
    # Resolve installed symlinks before looking for the matching bootstrap.
    resolved="${candidate:A}"
    bootstrap="${SOMERVILLE_MATH_BOOTSTRAP:-${resolved:h}/glyphs-cli-bootstrap.py}"
    if [[ -d "$resolved" && -f "$bootstrap" ]]; then
      math_plugin="$resolved"
      export SOMERVILLE_MATH_BOOTSTRAP="$bootstrap"
      break
    fi
  done
  if [[ -z "$math_plugin" ]]; then
    printf '%s\n' 'Cannot find the MATH plugin with its glyphs-cli-bootstrap.py.' \
      'Checked plugin paths:' >&2
    printf '  %s\n' "${plugin_candidates[@]}" >&2
    printf '%s\n' 'Set SOMERVILLE_MATH_PLUGIN to the bundle in your CLI-ready checkout.' \
      'If the bootstrap is elsewhere, also set SOMERVILLE_MATH_BOOTSTRAP.' >&2
    return 1
  fi
}
