#!/bin/sh
# Starts the solar estimator. The first time, it downloads what it needs into this folder.
set -e
cd "$(dirname "$0")/.."
UV_VERSION=0.14.0
if [ ! -x .uv/uv ]; then
    echo "First start: downloading what is needed. This takes a few minutes."
    curl -LsSf "https://astral.sh/uv/$UV_VERSION/install.sh" | env UV_UNMANAGED_INSTALL="$PWD/.uv" sh
fi
export UV_PROJECT_ENVIRONMENT="$PWD/.app" UV_PYTHON_PREFERENCE=only-managed
exec .uv/uv run --frozen --no-dev --python 3.13 --extra app pvviability app "$@"
