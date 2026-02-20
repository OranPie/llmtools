from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from typing import Any


def to_jsonable(value: Any) -> Any:
    if is_dataclass(value):
        return {k: to_jsonable(v) for k, v in asdict(value).items()}
    if isinstance(value, dict):
        return {k: to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    if hasattr(value, "as_posix"):
        return str(value)
    return value


def dump_json(value: Any, pretty: bool = True) -> str:
    if pretty:
        return json.dumps(to_jsonable(value), ensure_ascii=False, indent=2, sort_keys=True)
    return json.dumps(to_jsonable(value), ensure_ascii=False)


def glyph_status(stage_results: dict[str, str]) -> str:
    icon_map = {
        "ok": "✓",
        "warn": "△",
        "fail": "✗",
        "skip": "•",
    }
    pieces: list[str] = []
    for stage, status in stage_results.items():
        icon = icon_map.get(status, "•")
        pieces.append(f"{icon}{stage}")
    return "◉ " + " ".join(pieces)
