#!/usr/bin/env bash
set -euo pipefail

git submodule update --init --recursive

python -m pip install ./vendor/vplanet
cargo install --path vendor/spiroid --locked

echo "Installed VPLanet and spiroid."
echo "MESA is intentionally external; set MESA_DIR to an official release installation."
