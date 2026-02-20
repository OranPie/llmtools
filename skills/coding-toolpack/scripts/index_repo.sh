#!/usr/bin/env bash
set -euo pipefail
ROOT="${1:-.}"
python3 -m toolpack.toolpack.cli --root "$ROOT" repo index "${@:2}"
