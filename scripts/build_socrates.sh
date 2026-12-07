#!/usr/bin/env bash
# Build the single recorded SOCRATES source for climate and aerosol optics.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# Upstream build interpolates paths into shell commands and Makefiles.
if [[ ! "$ROOT" =~ ^[A-Za-z0-9_./-]+$ ]]; then
    echo "SOCRATES requires a simple checkout path" >&2
    exit 2
fi
for cmd in git gfortran nf-config make timeout; do
    command -v "$cmd" >/dev/null
done
git submodule update --init --recursive vendor/socrates
test "$(git rev-parse HEAD:vendor/socrates)" = "$(git -C vendor/socrates rev-parse HEAD)"
test -z "$(git -C vendor/socrates status --porcelain --untracked-files=all)"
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
    test -x bin/scatter_average_90
)
