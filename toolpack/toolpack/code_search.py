from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Iterable

from .fs_utils import is_probably_text, iter_files, safe_read_text


def grep_plus(
    root: Path,
    pattern: str,
    ignore_dirs: Iterable[str],
    symbol: str | None = None,
    symbol_kind: str | None = None,
    max_hits: int = 200,
) -> dict:
    regex = re.compile(pattern)
    hits: list[dict] = []

    for path in iter_files(root, ignore_dirs):
        if len(hits) >= max_hits:
            break
        if not is_probably_text(path):
            continue
        text = safe_read_text(path)
        if text is None:
            continue

        lines = text.splitlines()
        for i, line in enumerate(lines, start=1):
            if regex.search(line):
                hits.append(
                    {
                        "type": "text",
                        "path": path.relative_to(root).as_posix(),
                        "line": i,
                        "snippet": line.strip(),
                    }
                )
                if len(hits) >= max_hits:
                    break

        if symbol and path.suffix == ".py" and len(hits) < max_hits:
            hits.extend(_python_symbol_hits(root, path, text, symbol, symbol_kind, max_hits - len(hits)))

    return {
        "root": root.as_posix(),
        "pattern": pattern,
        "symbol": symbol,
        "symbol_kind": symbol_kind,
        "count": len(hits),
        "hits": hits,
    }


def _python_symbol_hits(
    root: Path,
    path: Path,
    text: str,
    symbol: str,
    symbol_kind: str | None,
    remaining: int,
) -> list[dict]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []

    results: list[dict] = []
    for node in ast.walk(tree):
        if len(results) >= remaining:
            break
        if isinstance(node, ast.FunctionDef) and (symbol_kind in {None, "function"}) and node.name == symbol:
            results.append(
                {
                    "type": "symbol",
                    "kind": "function",
                    "path": path.relative_to(root).as_posix(),
                    "line": getattr(node, "lineno", 0),
                    "snippet": f"def {node.name}(...)",
                }
            )
        elif isinstance(node, ast.ClassDef) and (symbol_kind in {None, "class"}) and node.name == symbol:
            results.append(
                {
                    "type": "symbol",
                    "kind": "class",
                    "path": path.relative_to(root).as_posix(),
                    "line": getattr(node, "lineno", 0),
                    "snippet": f"class {node.name}",
                }
            )

    return results
