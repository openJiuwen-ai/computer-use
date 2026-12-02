#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

export COMPUTER_USE_PACKAGE_ONLY=1
exec uv run --no-project --no-build --python 3.12 \
    --with build --with 'setuptools>=68' --with 'wheel>=0.41.2' \
    --with 'pillow>=12.3,<13' --with 'regex>=2024.11.6' --with 'pip>=23.1' \
    -- python -m build --wheel --no-isolation
