#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

for cmd in julia gfortran ncdump cmake; do
  command -v "$cmd" >/dev/null 2>&1 || { echo "Missing required command: $cmd" >&2; exit 2; }
done

git submodule sync --recursive
git submodule update --init --recursive

python3 -m irrimphysics agni-configs --scenario scenarios/aethel/physical.yaml

export RAD_DIR="$ROOT/vendor/socrates"
export RAD_BIN="$RAD_DIR/bin/"
export FC_DIR="$ROOT/vendor/fastchem"
export FC="$(command -v gfortran)"
export LD_LIBRARY_PATH=""

(
  cd "$RAD_DIR"
  ./configure
  ./build_code
)

(
  cd "$ROOT/vendor/agni"
  ./src/get_data.sh basic

)

cmake -S "$FC_DIR" -B "$ROOT/outputs/build/fastchem"
cmake --build "$ROOT/outputs/build/fastchem" --parallel
test -x "$FC_DIR/fastchem"

julia --project="$ROOT/vendor/agni" -e 'using Pkg; Pkg.instantiate(); Pkg.build()'

for cfg in "$ROOT"/outputs/aethel/agni/configs/*.toml; do
  julia --project="$ROOT/vendor/agni" "$ROOT/vendor/agni/agni.jl" "$cfg"
done

python3 scripts/summarize_aethel_agni.py outputs/aethel/agni
