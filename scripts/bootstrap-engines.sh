#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

git submodule sync --recursive
git submodule update --init --recursive vendor/vplanet vendor/spiroid vendor/exoplasim vendor/agni vendor/socrates vendor/rows vendor/fastchem
# Dust optics needs only its recorded source, not its large nested CFD stack.
git submodule update --init vendor/dustphysics

if [[ ! -d .venv ]]; then
    python3.12 -m venv .venv
fi
source .venv/bin/activate
bash scripts/install_locked_python.sh
echo "Installed IrrimPhysics and recorded scientific engines in .venv."
