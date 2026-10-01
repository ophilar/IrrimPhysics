#!/usr/bin/env bash
set -euo pipefail

git submodule sync --recursive
git submodule update --init --remote --recursive

python -m pip install --upgrade ./vendor/vplanet
cargo install --path vendor/spiroid --locked --force

echo "Installed latest VPLanet and spiroid from upstream main."
echo "MESA is external; use the latest official release and set MESA_DIR."
