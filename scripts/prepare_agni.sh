#!/usr/bin/env bash
# Prepare the explicitly locked AGNI environment; never resolve moving dependencies.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

for lock in locks/agni-data.json locks/agni-Manifest.toml; do
  if [[ ! -s "$lock" ]]; then
    echo "Reviewed AGNI lock required: $lock" >&2
    exit 1
  fi
done
python scripts/audit_julia_manifest.py locks/agni-Manifest.toml
julia --startup-file=no -e 'VERSION == v"1.13.4" || error("Expected Julia 1.13.4")'
git submodule update --init --recursive vendor/agni vendor/socrates vendor/fastchem
for engine in agni socrates fastchem; do
  test "$(git rev-parse "HEAD:vendor/$engine")" = "$(git -C "vendor/$engine" rev-parse HEAD)"
  test -z "$(git -C "vendor/$engine" status --porcelain --untracked-files=no)"
done

export RAD_DIR="$ROOT/vendor/socrates"
export RAD_BIN="$RAD_DIR/bin/"
export FC_DIR="$ROOT/vendor/fastchem"
export FC="$(command -v gfortran)"
export LD_LIBRARY_PATH=""
export JULIA_LOAD_PATH="@:@stdlib"
export JULIA_DEPOT_PATH="$ROOT/.venv/julia-depot"
export JULIA_PKG_PRECOMPILE_AUTO=0

python scripts/agni_data.py
cp locks/agni-Manifest.toml vendor/agni/Manifest.toml
julia --startup-file=no --project=vendor/agni -e 'using Pkg; Pkg.instantiate(;update_registry=false,allow_build=false,allow_autoprecomp=false,julia_version_strict=true)'
cmp locks/agni-Manifest.toml vendor/agni/Manifest.toml

(
  cd "$RAD_DIR"
  ./configure
  ./build_code
)
cmake -S "$FC_DIR" -B "$ROOT/outputs/build/fastchem"
cmake --build "$ROOT/outputs/build/fastchem" --parallel 2
test -x "$FC_DIR/fastchem"

# Invoke the pinned upstream build directly, disabling its unverified data downloader.
julia --startup-file=no --project=vendor/agni vendor/agni/deps/build.jl nodata
cmp locks/agni-Manifest.toml vendor/agni/Manifest.toml
