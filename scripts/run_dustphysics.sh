#!/usr/bin/env bash
# Use the pinned DustPhysics source and an explicitly chosen existing environment.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
if [[ $# -lt 2 ]]; then
    echo "Usage: bash scripts/run_dustphysics.sh /absolute/path/to/dust-python {prepare|aerosol|socrates|exoplasim|planetary_scene|cinematic_color} [arguments]" >&2
    exit 2
fi
# Preserve venv entrypoint: resolving a symlink can select the base interpreter.
PYTHON="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
MODE="$2"
shift 2
if [[ "$MODE" == planetary_scene || "$MODE" == cinematic_color ]]; then
    expected_minor=12
else
    expected_minor=14
fi
"$PYTHON" -I -c 'import platform,sys; sys.exit(0 if sys.platform=="linux" and platform.machine()=="x86_64" and sys.version_info[:2]==(3,int(sys.argv[1])) and sys.prefix!=sys.base_prefix else "Require the existing locked Linux x86_64 Python environment for the chosen mode")' "$expected_minor"
git submodule update --init vendor/dustphysics
DUST="$ROOT/vendor/dustphysics"
test "$(git rev-parse HEAD:vendor/dustphysics)" = "$(git -C "$DUST" rev-parse HEAD)"
test -z "$(git -C "$DUST" status --porcelain --untracked-files=all)"
if [[ "$MODE" == prepare ]]; then
    test "$#" -eq 0
    "$PYTHON" -I -m pip --isolated install --index-url https://pypi.org/simple --require-hashes --only-binary=:all: -r "$DUST/locks/test.txt"
    "$PYTHON" -I -m pip check
    exit
fi
"$PYTHON" -I -m pip check
# Keep caller-relative scientific input/output paths by passing them from the
# original IrrimPhysics working directory; use the recorded source only.
export PYTHONPATH="$DUST"
unset PYTHONHOME PYTHONSTARTUP
# -P excludes the caller directory from import resolution.
case "$MODE" in
    aerosol|exoplasim|planetary_scene|cinematic_color)
        "$PYTHON" -P -s -m "dustphysics.$MODE" "$@"
        ;;
    socrates)
        test "$(git rev-parse HEAD:vendor/socrates)" = "$(git -C vendor/socrates rev-parse HEAD)"
        test -z "$(git -C vendor/socrates status --porcelain --untracked-files=all)"
        test -x "$ROOT/vendor/socrates/bin/scatter_average_90"
        "$PYTHON" -P -s -m dustphysics.socrates "$@" --executable "$ROOT/vendor/socrates/bin/scatter_average_90"
        ;;
    *)
        echo "Unsupported DustPhysics mode: $MODE" >&2
        exit 2
        ;;
esac
