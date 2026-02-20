from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .fs_utils import estimate_tokens, is_probably_text, iter_files, safe_read_text


@dataclass
class ContextEntry:
    path: str
    bytes: int
    estimated_tokens: int
    load_mode: str
    reason: str


def _classify_load_mode(estimated_tokens: int) -> tuple[str, str]:
    if estimated_tokens <= 1200:
        return ("full", "小文件，直接全文加载")
    if estimated_tokens <= 5000:
        return ("summary", "中等文件，优先摘要")
    return ("outline", "大文件，先结构摘要与符号索引")


def build_budget(root: Path, token_limit: int, reserve_tokens: int, ignore_dirs: Iterable[str]) -> dict:
    files: list[ContextEntry] = []
    total_tokens = 0
    total_bytes = 0

    for path in iter_files(root, ignore_dirs):
        if not is_probably_text(path):
            continue
        text = safe_read_text(path)
        if text is None:
            continue
        est = estimate_tokens(text)
        mode, reason = _classify_load_mode(est)
        rel = path.relative_to(root).as_posix()
        files.append(ContextEntry(rel, path.stat().st_size, est, mode, reason))
        total_tokens += est
        total_bytes += path.stat().st_size

    files.sort(key=lambda item: item.estimated_tokens, reverse=True)

    usable_tokens = max(0, token_limit - reserve_tokens)
    selected: list[dict] = []
    spent = 0
    for entry in files:
        if spent >= usable_tokens:
            break
        # Outline only uses small budget.
        cost = entry.estimated_tokens
        if entry.load_mode == "summary":
            cost = max(200, entry.estimated_tokens // 4)
        elif entry.load_mode == "outline":
            cost = max(120, entry.estimated_tokens // 12)

        if spent + cost > usable_tokens:
            continue
        spent += cost
        selected.append({
            "path": entry.path,
            "load_mode": entry.load_mode,
            "budget_cost": cost,
            "estimated_tokens": entry.estimated_tokens,
            "reason": entry.reason,
        })

    return {
        "root": root.as_posix(),
        "token_limit": token_limit,
        "reserve_tokens": reserve_tokens,
        "usable_tokens": usable_tokens,
        "estimated_repo_tokens": total_tokens,
        "estimated_repo_bytes": total_bytes,
        "selected_count": len(selected),
        "selected": selected,
    }


def pack_context(
    root: Path,
    query: str,
    max_files: int,
    ignore_dirs: Iterable[str],
    output_path: Path,
) -> dict:
    terms = [t.strip().lower() for t in query.split() if t.strip()]
    scored: list[tuple[int, Path, str]] = []

    for path in iter_files(root, ignore_dirs):
        if not is_probably_text(path):
            continue
        text = safe_read_text(path)
        if not text:
            continue
        lower = text.lower()
        score = 0
        for term in terms:
            score += lower.count(term) * 10
            if term in path.as_posix().lower():
                score += 15
        if score <= 0:
            continue
        scored.append((score, path, text))

    scored.sort(key=lambda item: item[0], reverse=True)
    chosen = scored[:max_files]

    bundle = {
        "query": query,
        "root": root.as_posix(),
        "entries": [],
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for score, path, text in chosen:
            lines = text.splitlines()
            preview = "\n".join(lines[: min(120, len(lines))])
            entry = {
                "path": path.relative_to(root).as_posix(),
                "score": score,
                "line_count": len(lines),
                "preview": preview,
            }
            bundle["entries"].append(entry)
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    bundle["output_path"] = output_path.as_posix()
    bundle["count"] = len(bundle["entries"])
    return bundle
