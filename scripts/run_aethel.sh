#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

CLIMATE="${1:-exoplasim}"

git submodule sync --recursive
git submodule update --init --remote --recursive

python3 -m pip install --upgrade pip
python3 -m pip install -e '.[visualization,rebound]'
python3 -m pip install --upgrade ./vendor/vplanet

python3 -m irrimphysics validate --scenario scenarios/aethel/physical.yaml --environment
python3 -m irrimphysics forward --scenario scenarios/aethel/physical.yaml
python3 -m irrimphysics plot --scenario scenarios/aethel/physical.yaml

case "$CLIMATE" in
  none)
    ;;
  exoplasim)
    python3 -m pip install --upgrade ./vendor/exoplasim
    python3 -m irrimphysics climate --scenario scenarios/aethel/physical.yaml --engine exoplasim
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
