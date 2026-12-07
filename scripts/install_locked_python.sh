#!/usr/bin/env bash
# Install the complete reviewed Linux x86_64 CPython 3.12 dependency closure.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
python -c 'import platform, sys; sys.exit(0 if sys.platform == "linux" and platform.machine() == "x86_64" and sys.version_info[:2] == (3, 12) else "The reviewed wheel locks require Linux x86_64 and Python 3.12")'
for engine in vplanet exoplasim; do
    recorded="$(git rev-parse "HEAD:vendor/$engine")"
    actual="$(git -C "vendor/$engine" rev-parse HEAD)"
    test "$recorded" = "$actual"
    test -z "$(git -C "vendor/$engine" status --porcelain --untracked-files=all)"
done
python -m pip --isolated install --index-url https://pypi.org/simple --require-hashes --only-binary=:all: --no-deps -r locks/native-3.12.txt
python -m pip --isolated install --index-url https://pypi.org/simple --require-hashes --no-build-isolation --no-deps --no-binary=reboundx -r locks/reboundx-source.txt
python -m pip install --no-index --no-deps --no-build-isolation . ./vendor/vplanet ./vendor/exoplasim
python -m pip check
