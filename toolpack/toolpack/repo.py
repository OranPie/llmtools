from __future__ import annotations

import ast
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .fs_utils import LANGUAGE_BY_EXTENSION, is_probably_text, iter_files, safe_read_text, sha256_for_file

JS_FUNC_RE = re.compile(r"\bfunction\s+([A-Za-z_][A-Za-z0-9_]*)|\bconst\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*\(")
JS_CLASS_RE = re.compile(r"\bclass\s+([A-Za-z_][A-Za-z0-9_]*)")
JS_IMPORT_RE = re.compile(r"\bfrom\s+[\"']([^\"']+)[\"']|\brequire\([\"']([^\"']+)[\"']\)")


@dataclass
class FileRecord:
    path: str
    language: str
    bytes: int
    lines: int
    sha256: str
    functions: int
    classes: int
    complexity_hint: int
    imports: list[str]


def _python_symbols(text: str) -> tuple[int, int, int, list[str]]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return 0, 0, 0, []

    functions = 0
    classes = 0
    complexity = 0
    imports: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions += 1
        elif isinstance(node, ast.ClassDef):
            classes += 1
        elif isinstance(node, (ast.If, ast.For, ast.While, ast.Try, ast.BoolOp, ast.Match)):
            complexity += 1
        elif isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)

    return functions, classes, complexity, imports


def _js_symbols(text: str) -> tuple[int, int, int, list[str]]:
    functions = 0
    for match in JS_FUNC_RE.findall(text):
        if match[0] or match[1]:
            functions += 1
    classes = len(JS_CLASS_RE.findall(text))
    imports: list[str] = []
    for match in JS_IMPORT_RE.findall(text):
        imports.append(match[0] or match[1])
    complexity = len(re.findall(r"\bif\b|\bfor\b|\bwhile\b|\bcatch\b|\?", text))
    return functions, classes, complexity, imports


def _generic_complexity(text: str) -> int:
    return len(re.findall(r"\bif\b|\bfor\b|\bwhile\b|\bswitch\b|\bcase\b", text))


def _detect_language(path: Path) -> str:
    return LANGUAGE_BY_EXTENSION.get(path.suffix.lower(), "other")


def _build_record_from_text(root: Path, path: Path, text: str) -> FileRecord:
    language = _detect_language(path)
    lines = len(text.splitlines())
    byte_size = path.stat().st_size

    if language == "python":
        functions, classes, complexity, imports = _python_symbols(text)
    elif language in {"javascript", "typescript"}:
        functions, classes, complexity, imports = _js_symbols(text)
    else:
        functions = 0
        classes = 0
        complexity = _generic_complexity(text)
        imports = []

    rel = path.relative_to(root).as_posix()
    sha = sha256_for_file(path)
    return FileRecord(
        path=rel,
        language=language,
        bytes=byte_size,
        lines=lines,
        sha256=sha,
        functions=functions,
        classes=classes,
        complexity_hint=complexity,
        imports=imports,
    )


def _build_index_payload(root: Path, records: list[dict[str, Any]], dependency_graph: dict[str, list[str]]) -> dict:
    lang_counts: Counter[str] = Counter()
    symbol_counts: Counter[str] = Counter()
    for record in records:
        language = str(record.get("language", "other"))
        lang_counts[language] += 1
        symbol_counts["functions"] += int(record.get("functions", 0))
        symbol_counts["classes"] += int(record.get("classes", 0))

    return {
        "root": root.as_posix(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "files": records,
        "metrics": {
            "files_total": len(records),
            "bytes_total": sum(int(record.get("bytes", 0)) for record in records),
            "lines_total": sum(int(record.get("lines", 0)) for record in records),
            "language_counts": dict(lang_counts),
            "symbol_counts": dict(symbol_counts),
        },
        "dependencies": dependency_graph,
    }


def _write_state_file(state_path: Path, entries: dict[str, dict[str, Any]]) -> Path:
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "files": entries,
        "count": len(entries),
    }
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return state_path


def build_index(root: Path, ignore_dirs: Iterable[str], output_path: Path, state_path: Path | None = None) -> dict:
    records: list[dict[str, Any]] = []
    dependency_graph: dict[str, list[str]] = defaultdict(list)
    state_entries: dict[str, dict[str, Any]] = {}

    for path in iter_files(root, ignore_dirs):
        if not is_probably_text(path):
            continue
        text = safe_read_text(path)
        if text is None:
            continue

        record = _build_record_from_text(root, path, text)
        records.append(record.__dict__)
        dependency_graph[record.path].extend(record.imports)

        stat = path.stat()
        state_entries[record.path] = {
            "mtime_ns": stat.st_mtime_ns,
            "bytes": stat.st_size,
            "sha256": record.sha256,
        }

    records.sort(key=lambda item: str(item.get("path", "")))
    index = _build_index_payload(root, records=records, dependency_graph=dict(dependency_graph))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    if state_path is not None:
        _write_state_file(state_path, state_entries)
    return index


def refresh_index(
    root: Path,
    ignore_dirs: Iterable[str],
    index_path: Path,
    output_path: Path | None = None,
    state_path: Path | None = None,
) -> dict:
    target_output = output_path or index_path
    state_path = state_path or (target_output.parent / f"{target_output.stem}.state.json")
    if not index_path.exists():
        built = build_index(root=root, ignore_dirs=ignore_dirs, output_path=target_output, state_path=state_path)
        built["refresh"] = {
            "mode": "full",
            "reason": "index_missing",
            "reused": 0,
            "recomputed": int(built.get("metrics", {}).get("files_total", 0)),
            "added": int(built.get("metrics", {}).get("files_total", 0)),
            "modified": 0,
            "deleted": 0,
        }
        built["state_path"] = state_path.as_posix()
        return built

    previous = json.loads(index_path.read_text(encoding="utf-8"))
    old_records = {
        str(record.get("path", "")): record
        for record in previous.get("files", [])
        if isinstance(record, dict) and record.get("path")
    }
    old_dependencies = previous.get("dependencies", {})
    if not isinstance(old_dependencies, dict):
        old_dependencies = {}

    prior_state: dict[str, dict[str, Any]] = {}
    if state_path.exists():
        raw = json.loads(state_path.read_text(encoding="utf-8"))
        files = raw.get("files", {}) if isinstance(raw, dict) else {}
        if isinstance(files, dict):
            prior_state = {str(key): value for key, value in files.items() if isinstance(value, dict)}

    records: list[dict[str, Any]] = []
    dependency_graph: dict[str, list[str]] = {}
    state_entries: dict[str, dict[str, Any]] = {}
    current_paths: set[str] = set()
    reused = 0
    recomputed = 0
    added = 0
    modified = 0

    for path in iter_files(root, ignore_dirs):
        if not is_probably_text(path):
            continue
        rel = path.relative_to(root).as_posix()
        current_paths.add(rel)
        stat = path.stat()
        old_record = old_records.get(rel)
        old_state = prior_state.get(rel)

        unchanged = bool(
            old_record
            and old_state
            and int(old_state.get("mtime_ns", -1)) == stat.st_mtime_ns
            and int(old_state.get("bytes", -1)) == stat.st_size
        )
        if unchanged:
            record = dict(old_record)
            deps = old_dependencies.get(rel, record.get("imports", []))
            if not isinstance(deps, list):
                deps = []
            dependency_graph[rel] = deps
            reused += 1
        else:
            text = safe_read_text(path)
            if text is None:
                if old_record is None:
                    continue
                record = dict(old_record)
                deps = old_dependencies.get(rel, record.get("imports", []))
                dependency_graph[rel] = deps if isinstance(deps, list) else []
                reused += 1
                records.append(record)
                state_entries[rel] = {
                    "mtime_ns": stat.st_mtime_ns,
                    "bytes": stat.st_size,
                    "sha256": str(record.get("sha256", "")),
                }
                continue
            rebuilt = _build_record_from_text(root, path, text)
            record = rebuilt.__dict__
            dependency_graph[rel] = list(rebuilt.imports)
            recomputed += 1
            if old_record is None:
                added += 1
            elif str(old_record.get("sha256", "")) != rebuilt.sha256:
                modified += 1

        records.append(record)
        state_entries[rel] = {
            "mtime_ns": stat.st_mtime_ns,
            "bytes": stat.st_size,
            "sha256": str(record.get("sha256", "")),
        }

    deleted_paths = set(old_records.keys()) - current_paths
    deleted = len(deleted_paths)

    records.sort(key=lambda item: str(item.get("path", "")))
    index = _build_index_payload(root, records=records, dependency_graph=dependency_graph)
    index["refresh"] = {
        "mode": "incremental" if prior_state else "rebuild_without_state",
        "reused": reused,
        "recomputed": recomputed,
        "added": added,
        "modified": modified,
        "deleted": deleted,
        "state_available": bool(prior_state),
    }
    index["from_index"] = index_path.as_posix()

    target_output.parent.mkdir(parents=True, exist_ok=True)
    target_output.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_state_file(state_path, state_entries)
    index["state_path"] = state_path.as_posix()
    return index


def compute_delta(root: Path, index_path: Path, ignore_dirs: Iterable[str], output_path: Path | None = None) -> dict:
    if not index_path.exists():
        raise FileNotFoundError(f"索引文件不存在: {index_path}")

    previous = json.loads(index_path.read_text(encoding="utf-8"))
    old_files = {record["path"]: record["sha256"] for record in previous.get("files", [])}

    current_hashes: dict[str, str] = {}
    for path in iter_files(root, ignore_dirs):
        if not is_probably_text(path):
            continue
        rel = path.relative_to(root).as_posix()
        current_hashes[rel] = sha256_for_file(path)

    added = sorted([path for path in current_hashes if path not in old_files])
    deleted = sorted([path for path in old_files if path not in current_hashes])
    modified = sorted(
        [path for path in current_hashes if path in old_files and current_hashes[path] != old_files[path]]
    )

    delta = {
        "root": root.as_posix(),
        "index_path": index_path.as_posix(),
        "added": added,
        "deleted": deleted,
        "modified": modified,
        "summary": {
            "added": len(added),
            "deleted": len(deleted),
            "modified": len(modified),
        },
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(delta, ensure_ascii=False, indent=2), encoding="utf-8")

    return delta


def build_slice(index_path: Path, targets: list[str], depth: int, output_path: Path | None = None) -> dict:
    data = json.loads(index_path.read_text(encoding="utf-8"))
    files = data.get("files", [])
    deps = data.get("dependencies", {})

    target_lower = [t.lower() for t in targets]
    selected = {record["path"] for record in files if any(t in record["path"].lower() for t in target_lower)}

    frontier = list(selected)
    visited = set(selected)
    for _ in range(max(0, depth)):
        next_frontier: list[str] = []
        for node in frontier:
            for neighbor in deps.get(node, []):
                for record in files:
                    if neighbor in record["path"] and record["path"] not in visited:
                        visited.add(record["path"])
                        next_frontier.append(record["path"])
        frontier = next_frontier

    sliced_files = [record for record in files if record["path"] in visited]
    result = {
        "index_path": index_path.as_posix(),
        "targets": targets,
        "depth": depth,
        "count": len(sliced_files),
        "files": sliced_files,
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    return result


def load_changed_paths_from_delta(delta_path: Path) -> set[str]:
    data = json.loads(delta_path.read_text(encoding="utf-8"))
    added = data.get("added", [])
    modified = data.get("modified", [])
    changed: set[str] = set()
    for path in added + modified:
        if isinstance(path, str):
            changed.add(path)
    return changed


def find_hotspots(
    index_path: Path,
    top_n: int = 20,
    min_lines: int = 1,
    include_paths: set[str] | None = None,
) -> dict:
    data = json.loads(index_path.read_text(encoding="utf-8"))
    files = data.get("files", [])

    scored: list[dict] = []
    for record in files:
        record_path = str(record.get("path", ""))
        if include_paths is not None and record_path not in include_paths:
            continue
        lines = int(record.get("lines", 0))
        if lines < min_lines:
            continue
        complexity = int(record.get("complexity_hint", 0))
        functions = int(record.get("functions", 0))
        classes = int(record.get("classes", 0))
        score = (complexity * 5) + (functions * 3) + (classes * 4) + max(1, lines // 200)
        scored.append(
            {
                "path": record_path,
                "language": record.get("language"),
                "lines": lines,
                "complexity_hint": complexity,
                "functions": functions,
                "classes": classes,
                "imports": len(record.get("imports", [])),
                "hotspot_score": score,
            }
        )

    scored.sort(key=lambda item: (item["hotspot_score"], item["lines"]), reverse=True)
    top = scored[: max(1, top_n)]
    return {
        "index_path": index_path.as_posix(),
        "top_n": top_n,
        "min_lines": min_lines,
        "filtered_to_changed": include_paths is not None,
        "candidate_paths": len(include_paths) if include_paths is not None else len(files),
        "count": len(top),
        "hotspots": top,
    }
