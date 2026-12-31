#!/usr/bin/env bash
# Run after publishing the map pack and starting the local MyRoll backend and Vite.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
source "${MYROLL_VENV_DIR:-$PWD/.venv}/bin/activate"
# Verify geometry and art before publishing thumbnails and updating search.
python -m scripts.atlas.sight --check
mkdir -p artifacts
export ATLAS_OUT
ATLAS_OUT="$(mktemp -d "$PWD/artifacts/atlas-XXXXXXXX")"
(
  cd frontend
  node scripts/render-atlas.mjs "$@"
)
# Stage outside Vite's public directory so hot reload cannot interrupt a render.
cp "$ATLAS_OUT"/*-v1.jpg frontend/public/terrain/atlas-v1/
python -m scripts.index_maps
