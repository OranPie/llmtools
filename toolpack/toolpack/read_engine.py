from __future__ import annotations

import ast
import re
from pathlib import Path


def read_file_smart(
    path: Path,
    max_bytes: int = 1024 * 1024,
    encodings: list[str] | None = None,
    chunk_size: int = 32768,
) -> dict:
    encodings = encodings or ["utf-8", "utf-16", "latin-1"]
    raw = path.read_bytes()
    size_bytes = len(raw)
    is_binary = b"\x00" in raw[:4096]
    if is_binary:
        return {
            "path": path.as_posix(),
            "encoding": None,
            "size_bytes": size_bytes,
            "is_binary": True,
            "truncated": False,
            "chunks": [],
            "text": None,
        }

    text = None
    used_encoding = None
    for encoding in encodings:
        try:
            text = raw.decode(encoding)
            used_encoding = encoding
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw.decode("latin-1", errors="replace")
        used_encoding = "latin-1"

    truncated = False
    chunks: list[dict] = []
    if len(raw) > max_bytes and chunk_size > 0:
        truncated = True
        text_len = len(text)
        if text_len <= chunk_size * 3:
            chunks.append({"label": "full", "offset": 0, "text": text})
        else:
            mid_start = max(0, (text_len // 2) - (chunk_size // 2))
            chunks.append({"label": "head", "offset": 0, "text": text[:chunk_size]})
            chunks.append({"label": "middle", "offset": mid_start, "text": text[mid_start : mid_start + chunk_size]})
            chunks.append({"label": "tail", "offset": max(0, text_len - chunk_size), "text": text[-chunk_size:]})
    else:
        chunks.append({"label": "full", "offset": 0, "text": text})

    return {
        "path": path.as_posix(),
        "encoding": used_encoding,
        "size_bytes": size_bytes,
        "is_binary": False,
        "truncated": truncated,
        "chunks": chunks,
        "text": text if not truncated else None,
    }


def extract_outline(path: Path, content: str) -> list[dict]:
    language = _detect_language(path)
    if language == "python":
        return _python_outline(content)
    if language in {"javascript", "typescript"}:
        return _js_ts_outline(content)
    if language == "rust":
        return _rust_outline(content)
    return []


def _detect_language(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".py":
        return "python"
    if suffix in {".js", ".jsx"}:
        return "javascript"
    if suffix in {".ts", ".tsx"}:
        return "typescript"
    if suffix == ".rs":
        return "rust"
    return "other"


def _python_outline(content: str) -> list[dict]:
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return []

    outline: list[dict] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            outline.append({"kind": "class", "name": node.name, "line": getattr(node, "lineno", 0)})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            outline.append({"kind": "function", "name": node.name, "line": getattr(node, "lineno", 0)})
    return sorted(outline, key=lambda item: (item["line"], item["name"]))


def _js_ts_outline(content: str) -> list[dict]:
    outline: list[dict] = []
    class_re = re.compile(r"^\s*class\s+([A-Za-z_][A-Za-z0-9_]*)", re.MULTILINE)
    fn_re = re.compile(
        r"^\s*function\s+([A-Za-z_][A-Za-z0-9_]*)|^\s*(?:const|let|var)\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*\(",
        re.MULTILINE,
    )
    for match in class_re.finditer(content):
        name = match.group(1)
        line = content.count("\n", 0, match.start()) + 1
        outline.append({"kind": "class", "name": name, "line": line})
    for match in fn_re.finditer(content):
        name = match.group(1) or match.group(2)
        line = content.count("\n", 0, match.start()) + 1
        outline.append({"kind": "function", "name": name, "line": line})
    return sorted(outline, key=lambda item: (item["line"], item["name"]))


def _rust_outline(content: str) -> list[dict]:
    outline: list[dict] = []
    struct_re = re.compile(r"^\s*(?:pub\s+)?struct\s+([A-Za-z_][A-Za-z0-9_]*)", re.MULTILINE)
    enum_re = re.compile(r"^\s*(?:pub\s+)?enum\s+([A-Za-z_][A-Za-z0-9_]*)", re.MULTILINE)
    fn_re = re.compile(r"^\s*(?:pub\s+)?fn\s+([A-Za-z_][A-Za-z0-9_]*)", re.MULTILINE)
    for regex, kind in [(struct_re, "struct"), (enum_re, "enum"), (fn_re, "function")]:
        for match in regex.finditer(content):
            line = content.count("\n", 0, match.start()) + 1
            outline.append({"kind": kind, "name": match.group(1), "line": line})
    return sorted(outline, key=lambda item: (item["line"], item["name"]))


def normalize_languages(value: str | None) -> set[str] | None:
    if not value:
        return None
    langs = {item.strip().lower() for item in value.split(",") if item.strip()}
    if not langs:
        return None
    normalized: set[str] = set()
    for item in langs:
        if item in {"py", "python"}:
            normalized.add("python")
        elif item in {"js", "javascript"}:
            normalized.add("javascript")
        elif item in {"ts", "typescript"}:
            normalized.add("typescript")
        elif item in {"rust", "rs"}:
            normalized.add("rust")
        else:
            normalized.add(item)
    return normalized


def language_for_path(path: Path) -> str:
    return _detect_language(path)
