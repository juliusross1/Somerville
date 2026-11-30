#!/bin/zsh
# Also support "sh build.sh": the build uses zsh arrays and a zsh profile.
if [ -z "${ZSH_VERSION:-}" ]; then
  exec /bin/zsh "$0" "$@"
fi

usage() {
  printf '%s\n' 'Usage: sources/build/build.sh [--fast-export | --flatten-integrals] [--radicals | --operators | --bigoperators-only | --union-only]' \
    '  --fast, --fast-export  Resolve the shared contour, double, triple and quadruple integral helpers on the export copy.' \
    '  --flatten-integrals  Decompose the times, average-slash and finite-part integral helpers in the export copy.' \
    '  --radicals        Export letters, numerals, + − = and the complete radical family.' \
    '  --operators       Export letters, numerals, + − = ∞ → and all non-n-ary circled and squared operators.' \
    '  --bigoperators-only  Export letters, numerals, = + minus, round/square union/intersection' \
    '                   and their n-ary forms, n-ary union with plus and dot, summation, product, coproduct,' \
    '                   bigoplus, bigodot, bigotimes, bigtimes, single and double n-ary AND/OR, and large up/down tacks,' \
    '                   with variants and components, including both SSTY series for summation and naryunion.' \
    '  --union-only      Export naryunion variants and components, without letters.' \
    '                   Exclude other glyphs in memory; never save the source.'
}

fast_export=0
flatten_integrals=0
bigoperators_only=0
union_only=0
operators_only=0
radicals_only=0
for option in "$@"; do
  case "$option" in
    --bigoperators-only|--big-operators-only) bigoperators_only=1 ;;
    --union-only) bigoperators_only=1; union_only=1 ;;
    --radicals) radicals_only=1 ;;
    --operators) operators_only=1 ;;
    --fast|--fast-export) fast_export=1 ;;
    --flatten-integrals) flatten_integrals=1 ;;
    --help|-h) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done
if (( operators_only + bigoperators_only + radicals_only > 1 )); then
  usage >&2
  exit 2
fi
export SOMERVILLE_FAST_EXPORT="$fast_export"
export SOMERVILLE_FLATTEN_INTEGRALS="$flatten_integrals"
export SOMERVILLE_RADICALS_ONLY="$radicals_only"
export SOMERVILLE_UNION_ONLY="$union_only"
export SOMERVILLE_OPERATORS_ONLY="$operators_only"

. "$HOME/.zprofile"
set -e

build_dir="$(CDPATH= cd "$(dirname "$0")" && pwd -P)"
# Glyphs runs one pre-export script: optionally prune to the proof subset,
# resolve the nested double-vee weight overrides in memory, then initialize
# the MATH plug-in. The editable .glyphspackage is never saved by this step.
export_script="$build_dir/naryunion_prefilter.py"
export SOMERVILLE_FULL_EXPORT=$(( ! (bigoperators_only || operators_only || radicals_only) ))
context_options=()
if (( bigoperators_only )); then
  context_options=(--mode=bigoperators-only)
fi
if (( operators_only )); then
  context_options=(--mode=operators-only)
fi
if (( radicals_only )); then
  context_options=(--mode=radicals)
fi
export_report="$(mktemp "${TMPDIR:-/tmp}/somerville-export.XXXXXX")"
trap 'rm -f -- "$export_report"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Keep an interruptible launcher in the terminal's foreground process group.
# Each command and its workers run in a separate, cancellable process group.
run_step() {
  printf 'Running:'
  printf ' %q' "$@"
  printf '\n'
  python3 "$build_dir/run_cancellable.py" "$@"
}

printf 'Glyphs export (%s): prepare glyphs, then export the variable TTF.\n' "${1:-full font}"
run_step glyphs export \
  --plugins "$HOME/Developer/Glyphs-MATH-Plugin/MATHPlugin.glyphsPlugin" \
  --script "$export_script" \
  --config "$build_dir/somerville-vf-export.json" \
  --format tt \
  --json-output "$export_report" \
  --output "$HOME/Documents/fontoutputs" || {
    export_status=$?
    printf '%s\n' "Glyphs export failed (exit status $export_status); stopping build." >&2
    exit "$export_status"
  }

# Per-instance export failures can still return process status zero.
run_step python3 "$build_dir/check_glyphs_export.py" \
  "$export_report" "$HOME/Documents/fontoutputs/SomervilleMathVF.ttf" || {
    printf '%s\n' "Stopping build; ConTeXt and Skim were not run." >&2
    exit 1
  }

# Add automatic script-axis mappings in place before ConTeXt loads the font.
run_step "$build_dir/../venv/bin/python" "$build_dir/insertavar2tables.py" \
  "$HOME/Documents/fontoutputs/SomervilleMathVF.ttf" || {
    printf '%s\n' "avar v2 conversion failed; ConTeXt and Skim were not run." >&2
    exit 1
  }

if (( bigoperators_only || operators_only || radicals_only )); then
  run_step "$build_dir/../venv/bin/python" "$build_dir/fix_variable_font_bounds.py" \
    "$HOME/Documents/fontoutputs/SomervilleMathVF.ttf"
fi

if (( SOMERVILLE_FULL_EXPORT )); then
  run_step cp "$HOME/Documents/fontoutputs/SomervilleMathVF.ttf" \
    "$build_dir/../../fonts/SomervilleMath/SomervilleMathVF.ttf"
fi

cd "$build_dir/../../test_documents/Somerville/context"

# ~/Documents/Somerville/sources/venv/bin/python ~/Documents/Somerville/fonts/SomervilleMath/instantiate_somerville.py \
#  -i ~/Documents/fontoutputs/SomervilleMathVF.ttf \
#  --instance somerville-regular \
#  --output-dir ~/Documents/fontoutputs \
#  --overwrite

#(cd somerville-guide && run_step context somerville-guide.tex)
#run_step open -a Skim somerville-guide/somerville-guide.pdf

run_step context "${context_options[@]}" somerville-letter-test.tex
run_step open -a Skim somerville-letter-test.pdf

#run_step context somerville-integral-test.tex
#run_step open -a Skim somerville-integral-test.pdf

#context somerville-sample.tex
#open -a Skim somerville-sample.pdf
