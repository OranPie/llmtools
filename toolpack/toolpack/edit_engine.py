from __future__ import annotations

import difflib
import fnmatch
import hashlib
import json
import re
from pathlib import Path
from typing import Iterable

from .file_ops import write_text_atomic
from .fs_utils import is_probably_text, iter_files
from .read_engine import language_for_path, normalize_languages, read_file_smart


def load_rules(rule_file: Path) -> list[dict]:
    data = json.loads(rule_file.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        rules = data.get("rules", [])
    elif isinstance(data, list):
        rules = data
    else:
        raise ValueError("rule 文件必须是 JSON 对象或数组")
    if not isinstance(rules, list):
        raise ValueError("rules 字段必须是数组")
    normalized: list[dict] = []
    for idx, rule in enumerate(rules, start=1):
        if not isinstance(rule, dict):
            raise ValueError(f"rule[{idx}] 必须是对象")
        if "match" not in rule or "replace" not in rule:
            raise ValueError(f"rule[{idx}] 缺少 match/replace")
        normalized.append(
            {
                "name": rule.get("name", f"rule-{idx}"),
                "match": str(rule["match"]),
                "replace": str(rule["replace"]),
                "mode": str(rule.get("mode", "word")),
                "language": rule.get("language"),
                "paths": list(rule.get("paths", [])),
                "max_replacements": rule.get("max_replacements"),
            }
        )
    return normalized


def build_edit_plan(
    root: Path,
    rules: list[dict],
    ignore_dirs: Iterable[str],
    languages: str | None = None,
    max_files: int = 500,
    include_content: bool = True,
) -> dict:
    lang_filter = normalize_languages(languages)
    changes: list[dict] = []
    conflicts: list[dict] = []
    files_scanned = 0

    for path in iter_files(root, ignore_dirs):
        if len(changes) >= max_files:
            break
        if not is_probably_text(path):
            continue
        file_lang = language_for_path(path)
        if lang_filter and file_lang not in lang_filter:
            continue
        read = read_file_smart(path)
        if read["is_binary"]:
            continue

        original = read["text"] if read["text"] is not None else "\n".join(chunk["text"] for chunk in read["chunks"])
        files_scanned += 1
        text = original
        per_file_rule_hits: list[dict] = []
        occupied_spans: list[tuple[int, int, str]] = []

        for rule in rules:
            if rule.get("language") and str(rule["language"]).lower() != file_lang:
                continue
            if rule.get("paths") and not any(
                fnmatch.fnmatch(path.relative_to(root).as_posix(), pattern) for pattern in rule["paths"]
            ):
                continue
            text, hit_info, overlaps = _apply_rule(text, rule)
            if hit_info["count"] > 0:
                per_file_rule_hits.append(hit_info)
                for span in hit_info["spans"]:
                    for existing in occupied_spans:
                        if _span_overlap((span[0], span[1]), (existing[0], existing[1])) and span[2] != existing[2]:
                            conflicts.append(
                                {
                                    "path": path.relative_to(root).as_posix(),
                                    "rule": rule["name"],
                                    "with_rule": existing[2],
                                    "span": [span[0], span[1]],
                                }
                            )
                    occupied_spans.append((span[0], span[1], span[2]))
            if overlaps:
                conflicts.extend(
                    {
                        "path": path.relative_to(root).as_posix(),
                        "rule": rule["name"],
                        "with_rule": overlap["with_rule"],
                        "span": overlap["span"],
                    }
                    for overlap in overlaps
                )

        if text != original:
            rel = path.relative_to(root).as_posix()
            diff = list(
                difflib.unified_diff(
                    original.splitlines(),
                    text.splitlines(),
                    fromfile=f"a/{rel}",
                    tofile=f"b/{rel}",
                    n=2,
                    lineterm="",
                )
            )
            entry = {
                "path": rel,
                "language": file_lang,
                "before_sha256": _sha256(original),
                "after_sha256": _sha256(text),
                "rule_hits": per_file_rule_hits,
                "diff_preview": diff[:80],
                "diff_lines": len(diff),
            }
            if include_content:
                entry["after_text"] = text
            changes.append(entry)

    return {
        "root": root.as_posix(),
        "files_scanned": files_scanned,
        "files_changed": len(changes),
        "conflicts": conflicts,
        "changes": changes,
        "rules": rules,
    }


def apply_edit_plan(root: Path, plan_path: Path, apply: bool, backup: bool = False, max_files: int | None = None) -> dict:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    changes = plan.get("changes", [])
    if not isinstance(changes, list):
        raise ValueError("plan 文件缺少 changes 数组")

    applied = 0
    skipped = 0
    mismatch = 0
    results: list[dict] = []

    if max_files is not None:
        changes = changes[:max(0, max_files)]

    for change in changes:
        rel = change.get("path")
        after_text = change.get("after_text")
        before_sha = change.get("before_sha256")
        if not isinstance(rel, str) or not isinstance(after_text, str) or not isinstance(before_sha, str):
            skipped += 1
            continue

        target = (root / rel).resolve()
        if not target.exists():
            skipped += 1
            results.append({"path": rel, "status": "missing"})
            continue

        current = target.read_text(encoding="utf-8", errors="replace")
        current_sha = _sha256(current)
        if current_sha != before_sha:
            mismatch += 1
            results.append({"path": rel, "status": "sha-mismatch", "expected": before_sha, "actual": current_sha})
            continue

        write_result = write_text_atomic(
            root=root,
            relative_path=rel,
            content=after_text,
            apply=apply,
            backup=backup,
        )
        applied += 1
        results.append({"path": rel, "status": "applied" if apply else "planned", "write": write_result})

    return {
        "root": root.as_posix(),
        "plan_path": plan_path.as_posix(),
        "apply": apply,
        "applied": applied,
        "skipped": skipped,
        "sha_mismatch": mismatch,
        "results": results,
    }


def _apply_rule(text: str, rule: dict) -> tuple[str, dict, list[dict]]:
    mode = str(rule.get("mode", "word")).lower()
    target = str(rule["match"])
    replacement = str(rule["replace"])
    max_replacements = rule.get("max_replacements")
    if max_replacements is not None:
        max_replacements = int(max_replacements)

    if mode == "regex":
        regex = re.compile(target)
    else:
        regex = re.compile(rf"\b{re.escape(target)}\b")

    spans = [(m.start(), m.end(), str(rule["name"])) for m in regex.finditer(text)]
    count = len(spans)
    if max_replacements is not None:
        count = min(count, max_replacements)
    after, replaced = regex.subn(replacement, text, count=max_replacements or 0)
    return (
        after,
        {"rule": rule["name"], "count": replaced, "mode": mode, "spans": spans[:replaced]},
        [],
    )


def _span_overlap(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
