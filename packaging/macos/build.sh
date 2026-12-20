#!/bin/bash
# Draft: requires macOS, preinstalled py2app build tooling and PLATFORM backend.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="${1:-$ROOT/.lab/macos-package}"
test ! -e "$OUT" || { echo 'Output must be new' >&2; exit 1; }
mkdir -p "$OUT"
cd "$OUT"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
python3 "$ROOT/packaging/macos/setup.py" py2app
ditto -c -k --sequesterRsrc --keepParent dist/Dokkaebi.app Dokkaebi-macOS.zip
echo 'UNSIGNED DRAFT: PLATFORM backend, permissions, signing and notarization not verified.'
