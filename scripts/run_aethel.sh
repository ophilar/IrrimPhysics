#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

CLIMATE="${1:-exoplasim}"

for cmd in git python3 gcc; do
  command -v "$cmd" >/dev/null 2>&1 || {
    echo "Missing $cmd. Run: bash scripts/bootstrap_wsl.sh" >&2
    exit 2
  }
done
if [[ "$CLIMATE" == "exoplasim" || "$CLIMATE" == "agni" ]]; then
  command -v gfortran >/dev/null 2>&1 || {
    echo "Missing gfortran. Run: bash scripts/bootstrap_wsl.sh" >&2
    exit 2
  }
fi

git submodule sync --recursive
git submodule update --init --remote --recursive

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --upgrade -e '.[visualization,rebound,water,dev]'
python -m pip install --upgrade ./vendor/vplanet

python -m pytest -q
python -m irrimphysics validate --scenario scenarios/aethel/physical.yaml --environment
mkdir -p outputs/aethel
python -m irrimphysics rows-fit-radius \
  --scenario scenarios/aethel/physical.yaml \
  --output outputs/aethel/rows_radius_fit.json
python -m irrimphysics forward --scenario scenarios/aethel/physical.yaml
python -m irrimphysics plot --scenario scenarios/aethel/physical.yaml

case "$CLIMATE" in
  none)
    ;;
  exoplasim)
    python -m pip install --upgrade ./vendor/exoplasim
    python -m irrimphysics climate --scenario scenarios/aethel/physical.yaml --engine exoplasim
    ;;
  agni)
    bash scripts/run_agni.sh
    ;;
  *)
    echo "Unsupported climate engine: $CLIMATE" >&2
    exit 2
    ;;
esac

echo "Results: $ROOT/outputs/aethel"
