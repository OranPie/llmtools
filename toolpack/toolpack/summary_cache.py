from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .read_engine import extract_outline, read_file_smart


def build_context_summaries(
    root: Path,
    index_path: Path,
    output_path: Path,
    max_files: int = 80,
    cache_path: Path | None = None,
    stale_after_hours: int = 48,
) -> dict:
    if not index_path.exists():
        raise FileNotFoundError(f"索引不存在: {index_path}")

    cache_path = cache_path or (root / "state" / "context_summary_cache.json")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    files = index.get("files", []) if isinstance(index.get("files"), list) else []
    selected = _rank_files(files)[: max(1, max_files)]
    cache = _load_cache(cache_path)

    entries: list[dict[str, Any]] = []
    refreshed = 0
    reused = 0
    missing = 0

    for record in selected:
        rel = str(record.get("path", ""))
        if not rel:
            continue
        source = root / rel
        if not source.exists():
            missing += 1
            continue

        sha = str(record.get("sha256", ""))
        cached = cache.get("entries", {}).get(rel) if isinstance(cache.get("entries"), dict) else None
        if (
            isinstance(cached, dict)
            and str(cached.get("sha256", "")) == sha
            and not _is_stale(str(cached.get("updated_at", "")), stale_after_hours)
        ):
            summary = cached.get("summary")
            if isinstance(summary, dict):
                entries.append(summary)
                reused += 1
                continue

        summary = _summarize_record(root=root, record=record)
        entries.append(summary)
        refreshed += 1
        _save_cache_entry(cache=cache, path=rel, sha=sha, summary=summary)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    bundle = {
        "root": root.as_posix(),
        "index_path": index_path.as_posix(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "max_files": max_files,
        "count": len(entries),
        "reused": reused,
        "refreshed": refreshed,
        "missing": missing,
        "entries": entries,
    }
    output_path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_cache(cache_path, cache)
    bundle["output_path"] = output_path.as_posix()
    bundle["cache_path"] = cache_path.as_posix()
    return bundle


def _rank_files(files: list[dict]) -> list[dict]:
    def score(record: dict) -> int:
        lines = int(record.get("lines", 0))
        complexity = int(record.get("complexity_hint", 0))
        functions = int(record.get("functions", 0))
        classes = int(record.get("classes", 0))
        return complexity * 5 + functions * 3 + classes * 4 + max(1, lines // 200)

    return sorted(files, key=score, reverse=True)


def _summarize_record(root: Path, record: dict) -> dict[str, Any]:
    rel = str(record.get("path", ""))
    language = str(record.get("language", "other"))
    file_path = (root / rel).resolve()
    read = read_file_smart(file_path, max_bytes=256 * 1024, chunk_size=16384)
    text = ""
    if not read.get("is_binary"):
        if read.get("text") is not None:
            text = str(read["text"])
        else:
            chunks = read.get("chunks", [])
            if isinstance(chunks, list):
                text = "\n".join(str(chunk.get("text", "")) for chunk in chunks if isinstance(chunk, dict))

    outline = extract_outline(file_path, text) if text else []
    symbol_names = [str(item.get("name", "")) for item in outline if isinstance(item, dict) and item.get("name")]
    symbol_names = symbol_names[:6]

    first_nonempty = ""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            first_nonempty = stripped
            break
    if len(first_nonempty) > 140:
        first_nonempty = first_nonempty[:137] + "..."

    summary = (
        f"{language} file, {int(record.get('lines', 0))} lines, "
        f"{int(record.get('functions', 0))} functions, {int(record.get('classes', 0))} classes, "
        f"complexity {int(record.get('complexity_hint', 0))}."
    )
    return {
        "path": rel,
        "language": language,
        "summary": summary,
        "headline": first_nonempty,
        "symbols": symbol_names,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def _load_cache(path: Path) -> dict:
    if not path.exists():
        return {"entries": {}, "updated_at": None}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"entries": {}, "updated_at": None}
    if not isinstance(data, dict):
        return {"entries": {}, "updated_at": None}
    entries = data.get("entries")
    if not isinstance(entries, dict):
        data["entries"] = {}
    return data


def _save_cache_entry(cache: dict, path: str, sha: str, summary: dict[str, Any]) -> None:
    entries = cache.setdefault("entries", {})
    if not isinstance(entries, dict):
        entries = {}
        cache["entries"] = entries
    entries[path] = {
        "sha256": sha,
        "summary": summary,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    cache["updated_at"] = datetime.now(timezone.utc).isoformat()


def _write_cache(path: Path, cache: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def _is_stale(updated_at: str, stale_after_hours: int) -> bool:
    if not updated_at:
        return True
    try:
        ts = datetime.fromisoformat(updated_at)
    except ValueError:
        return True
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    age_seconds = (datetime.now(timezone.utc) - ts).total_seconds()
    return age_seconds >= max(1, stale_after_hours) * 3600
