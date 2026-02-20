from __future__ import annotations

import json
from pathlib import Path


def build_glyph_map(index_path: Path, top: int = 30) -> dict:
    if not index_path.exists():
        raise FileNotFoundError(f"索引不存在: {index_path}")
    data = json.loads(index_path.read_text(encoding="utf-8"))
    files = data.get("files", []) if isinstance(data.get("files"), list) else []

    scored: list[dict] = []
    for record in files:
        path = str(record.get("path", ""))
        lines = int(record.get("lines", 0))
        complexity = int(record.get("complexity_hint", 0))
        functions = int(record.get("functions", 0))
        classes = int(record.get("classes", 0))
        score = complexity * 4 + functions * 2 + classes * 3 + max(1, lines // 250)
        scored.append(
            {
                "path": path,
                "language": record.get("language"),
                "lines": lines,
                "score": score,
                "glyph": _glyph(score, complexity, lines),
            }
        )

    scored.sort(key=lambda item: item["score"], reverse=True)
    top_items = scored[: max(1, top)]
    return {
        "index_path": index_path.as_posix(),
        "count": len(top_items),
        "items": top_items,
    }


def render_glyph_lines(map_result: dict) -> list[str]:
    lines = []
    for item in map_result.get("items", []):
        lines.append(
            f"{item.get('glyph', '·')} {item.get('path')} "
            f"[score={item.get('score')}, lines={item.get('lines')}, lang={item.get('language')}]"
        )
    return lines


def _glyph(score: int, complexity: int, lines: int) -> str:
    if score >= 80:
        return "✶"
    if complexity >= 20:
        return "◆"
    if lines >= 1000:
        return "▣"
    if score >= 40:
        return "◉"
    if score >= 20:
        return "◇"
    return "·"
