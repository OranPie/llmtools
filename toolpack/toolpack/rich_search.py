from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable

from .fs_utils import is_probably_text, iter_files
from .read_engine import extract_outline, language_for_path, normalize_languages, read_file_smart


def hybrid_search(
    root: Path,
    query: str,
    ignore_dirs: Iterable[str],
    languages: str | None = None,
    max_hits: int = 100,
    index_path: Path | None = None,
) -> dict:
    terms = [item.lower() for item in query.split() if item.strip()]
    if not terms:
        raise ValueError("query 不能为空")
    lang_filter = normalize_languages(languages)
    deps = _load_dependencies(index_path)

    hits: list[dict] = []
    for path in iter_files(root, ignore_dirs):
        if len(hits) >= max_hits:
            break
        if not is_probably_text(path):
            continue
        lang = language_for_path(path)
        if lang_filter and lang not in lang_filter:
            continue

        read = read_file_smart(path)
        if read["is_binary"]:
            continue

        if read["text"] is not None:
            candidates = [{"offset": 0, "text": read["text"]}]
        else:
            candidates = read["chunks"]
        outline = _outline_safe(path, read)
        dep_bonus = min(20, len(deps.get(path.relative_to(root).as_posix(), [])))

        for chunk in candidates:
            text = chunk["text"]
            lower = text.lower()
            term_score = sum(lower.count(term) * 6 for term in terms)
            path_score = sum(3 for term in terms if term in path.as_posix().lower())
            symbol_score = sum(
                8 for term in terms for item in outline if term in str(item.get("name", "")).lower()
            )
            score = term_score + path_score + symbol_score + dep_bonus
            if score <= 0:
                continue

            lines = text.splitlines()
            for line_no, line in enumerate(lines, start=1):
                low_line = line.lower()
                matched_terms = [term for term in terms if term in low_line]
                if not matched_terms:
                    continue
                why = []
                if term_score:
                    why.append("text")
                if symbol_score:
                    why.append("symbol")
                if dep_bonus:
                    why.append("graph")
                hits.append(
                    {
                        "path": path.relative_to(root).as_posix(),
                        "line": line_no,
                        "snippet": line.strip(),
                        "match_type": "hybrid",
                        "matched_terms": matched_terms,
                        "score": score + len(matched_terms),
                        "why_matched": why,
                        "language": lang,
                    }
                )
                if len(hits) >= max_hits:
                    break
            if len(hits) >= max_hits:
                break

    hits.sort(key=lambda item: item["score"], reverse=True)
    return {
        "root": root.as_posix(),
        "query": query,
        "languages": sorted(lang_filter) if lang_filter else None,
        "count": len(hits),
        "hits": hits[:max_hits],
    }


def symbol_search(
    root: Path,
    symbol: str,
    ignore_dirs: Iterable[str],
    languages: str | None = None,
    kind: str | None = None,
    max_hits: int = 100,
) -> dict:
    if not symbol.strip():
        raise ValueError("symbol 不能为空")
    lang_filter = normalize_languages(languages)
    results: list[dict] = []
    target = symbol.strip().lower()

    for path in iter_files(root, ignore_dirs):
        if len(results) >= max_hits:
            break
        if not is_probably_text(path):
            continue
        lang = language_for_path(path)
        if lang_filter and lang not in lang_filter:
            continue
        read = read_file_smart(path)
        if read["is_binary"]:
            continue
        text = read["text"] if read["text"] is not None else "\n".join(chunk["text"] for chunk in read["chunks"])
        for item in extract_outline(path, text):
            name = str(item.get("name", "")).lower()
            if name != target:
                continue
            if kind and item.get("kind") != kind:
                continue
            results.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "line": item.get("line", 0),
                    "kind": item.get("kind"),
                    "name": item.get("name"),
                    "language": lang,
                    "match_type": "symbol",
                    "score": 100,
                    "why_matched": ["symbol-exact"],
                }
            )
            if len(results) >= max_hits:
                break

    return {
        "root": root.as_posix(),
        "symbol": symbol,
        "kind": kind,
        "languages": sorted(lang_filter) if lang_filter else None,
        "count": len(results),
        "hits": results,
    }


def refs_search(
    root: Path,
    symbol: str,
    ignore_dirs: Iterable[str],
    languages: str | None = None,
    max_hits: int = 100,
) -> dict:
    if not symbol.strip():
        raise ValueError("symbol 不能为空")
    lang_filter = normalize_languages(languages)
    pattern = re.compile(rf"\b{re.escape(symbol)}\b")
    hits: list[dict] = []

    for path in iter_files(root, ignore_dirs):
        if len(hits) >= max_hits:
            break
        if not is_probably_text(path):
            continue
        lang = language_for_path(path)
        if lang_filter and lang not in lang_filter:
            continue
        read = read_file_smart(path)
        if read["is_binary"]:
            continue
        text = read["text"] if read["text"] is not None else "\n".join(chunk["text"] for chunk in read["chunks"])
        for line_no, line in enumerate(text.splitlines(), start=1):
            if not pattern.search(line):
                continue
            match_type = "reference"
            low = line.lower()
            if "import" in low or "from " in low or "use " in low:
                match_type = "import-reference"
            hits.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "line": line_no,
                    "snippet": line.strip(),
                    "match_type": match_type,
                    "language": lang,
                    "score": 50 if match_type == "reference" else 70,
                    "why_matched": [match_type],
                }
            )
            if len(hits) >= max_hits:
                break

    hits.sort(key=lambda item: item["score"], reverse=True)
    return {
        "root": root.as_posix(),
        "symbol": symbol,
        "languages": sorted(lang_filter) if lang_filter else None,
        "count": len(hits),
        "hits": hits,
    }


def _outline_safe(path: Path, read: dict) -> list[dict]:
    text = read["text"] if read["text"] is not None else "\n".join(chunk["text"] for chunk in read["chunks"])
    try:
        return extract_outline(path, text)
    except Exception:  # noqa: BLE001
        return []


def _load_dependencies(index_path: Path | None) -> dict[str, list[str]]:
    if index_path is None or not index_path.exists():
        return {}
    try:
        data = json.loads(index_path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    deps = data.get("dependencies", {})
    if isinstance(deps, dict):
        cleaned: dict[str, list[str]] = {}
        for key, value in deps.items():
            if isinstance(key, str) and isinstance(value, list):
                cleaned[key] = [str(item) for item in value]
        return cleaned
    return {}
