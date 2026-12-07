#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

for cmd in julia gfortran ncdump cmake; do
  command -v "$cmd" >/dev/null 2>&1 || { echo "Missing required command: $cmd" >&2; exit 2; }
done

bash scripts/prepare_agni.sh

python -m irrimphysics agni-configs --scenario scenarios/aethel/physical.yaml

export RAD_DIR="$ROOT/vendor/socrates"
export RAD_BIN="$RAD_DIR/bin/"
export FC_DIR="$ROOT/vendor/fastchem"
export LD_LIBRARY_PATH=""
export JULIA_LOAD_PATH="@:@stdlib"
export JULIA_PKG_OFFLINE=true
export JULIA_DEPOT_PATH="$ROOT/.venv/julia-depot"

shopt -s nullglob
configs=("$ROOT"/outputs/aethel/agni/configs/*.toml)
if (( ${#configs[@]} == 0 )); then
    echo "No physical epochs selected for AGNI" >&2
    exit 1
fi
for cfg in "${configs[@]}"; do
  timeout 900 julia --startup-file=no --project="$ROOT/vendor/agni" "$ROOT/vendor/agni/agni.jl" "$cfg"
done

python scripts/summarize_aethel_agni.py outputs/aethel/agni
