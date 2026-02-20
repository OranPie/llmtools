#!/usr/bin/env bash
set -euo pipefail
ROOT="${1:-.}"
RENAME="${2:?rename is required, use old:new}"
python3 -m toolpack.toolpack.cli --root "$ROOT" ast refactor --rename "$RENAME" "${@:3}"
