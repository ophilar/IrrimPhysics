#!/usr/bin/env bash
# Shared bounded build of the recorded native radiation and chemistry engines.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# The recorded upstream SOCRATES build script does not quote its working paths.
if [[ "$ROOT" =~ [[:space:]] ]]; then
    echo "SOCRATES requires a checkout path without whitespace" >&2
    exit 2
fi
for cmd in git gfortran nf-config cmake make timeout; do
    command -v "$cmd" >/dev/null
done
git submodule update --init --recursive vendor/socrates vendor/fastchem
for engine in socrates fastchem; do
    test "$(git rev-parse "HEAD:vendor/$engine")" = "$(git -C "vendor/$engine" rev-parse HEAD)"
    test -z "$(git -C "vendor/$engine" status --porcelain --untracked-files=all)"
done

export RAD_DIR="$ROOT/vendor/socrates"
export RAD_BIN="$RAD_DIR/bin/"
export LD_LIBRARY_PATH=""
(
    cd "$RAD_DIR"
    timeout 120 ./configure double
    timeout 900 ./build_code
    # Upstream build_code exits zero even when make fails. Check make directly.
    timeout 900 make -C bin -j2
    test -s bin/radlib.a
    test -x bin/prep_spec
)
FC_DIR="$ROOT/vendor/fastchem"
# Disable the optional Python wrapper (which would otherwise fetch pybind11).
timeout 120 cmake -S "$FC_DIR" -B "$ROOT/outputs/build/fastchem" -DUSE_PYTHON=OFF -DFASTCHEM_ONLY_LIBRARY=OFF -DFASTCHEM_ONLY_PYTHON_LIBRARY=OFF
timeout 900 cmake --build "$ROOT/outputs/build/fastchem" --parallel 2
test -x "$FC_DIR/fastchem"
# Exercise loader and entry point without an input simulation.
status=0
timeout 10 "$FC_DIR/fastchem" || status=$?
test "$status" -eq 1
