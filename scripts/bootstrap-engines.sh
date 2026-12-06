#!/usr/bin/env bash
set -euo pipefail

git submodule sync --recursive
git submodule update --init --remote --recursive

python3 -m pip install --upgrade pip
python3 -m pip install --upgrade -e '.[visualization,rebound,water]'
python3 -m pip install --upgrade ./vendor/vplanet

echo "Installed IrrimPhysics and latest VPLanet."
echo "spiroid source is kept current for its MESA track; its executable is optional."
echo "ExoPlaSim is installed on demand by scripts/run_aethel.sh."
