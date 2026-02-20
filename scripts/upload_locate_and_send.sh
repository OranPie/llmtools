#!/usr/bin/env bash
set -euo pipefail
ROOT="${1:-.}"
URL_MAP="${2:?usage: upload_locate_and_send.sh <root> <url_map.json> [glob]}"
GLOB="${3:-dist/**/*.zip}"
python3 -m toolpack.toolpack.cli --root "$ROOT" upload --glob "$GLOB" --url-map "$URL_MAP" "${@:4}"
