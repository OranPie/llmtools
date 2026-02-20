#!/usr/bin/env bash
set -euo pipefail
ROOT="${1:-.}"
QUERY="${2:-core workflow}"
python3 -m toolpack.toolpack.cli --root "$ROOT" ctx pack --query "$QUERY" "${@:3}"
