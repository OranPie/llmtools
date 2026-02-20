from __future__ import annotations

import ast
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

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


def build_index(root: Path, ignore_dirs: Iterable[str], output_path: Path) -> dict:
    records: list[FileRecord] = []
    lang_counts: Counter[str] = Counter()
    symbol_counts: Counter[str] = Counter()
    dependency_graph: dict[str, list[str]] = defaultdict(list)

    for path in iter_files(root, ignore_dirs):
        if not is_probably_text(path):
            continue
        text = safe_read_text(path)
        if text is None:
            continue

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
        records.append(
            FileRecord(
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
        )

        lang_counts[language] += 1
        symbol_counts["functions"] += functions
        symbol_counts["classes"] += classes
        dependency_graph[rel].extend(imports)

    records.sort(key=lambda item: item.path)
    index = {
        "root": root.as_posix(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "files": [record.__dict__ for record in records],
        "metrics": {
            "files_total": len(records),
            "bytes_total": sum(record.bytes for record in records),
            "lines_total": sum(record.lines for record in records),
            "language_counts": dict(lang_counts),
            "symbol_counts": dict(symbol_counts),
        },
        "dependencies": dict(dependency_graph),
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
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
