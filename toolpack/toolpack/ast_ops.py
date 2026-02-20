from __future__ import annotations

import difflib
import io
import json
import re
import tokenize
from dataclasses import asdict
from pathlib import Path
from typing import Iterable

from .fs_utils import is_probably_text, iter_files, safe_read_text
from .models import EditPatch, EditReport


def available_ast_backends() -> dict[str, bool]:
    has_tree_sitter = False
    try:
        import tree_sitter  # type: ignore # noqa: F401

        has_tree_sitter = True
    except ModuleNotFoundError:
        has_tree_sitter = False

    return {
        "tree-sitter": has_tree_sitter,
        "python-ast": True,
        "regex": True,
    }


def rewrite(
    root: Path,
    ignore_dirs: Iterable[str],
    pattern: str,
    replacement: str,
    language: str | None,
    dry_run: bool,
    regex_mode: bool = True,
) -> dict:
    files_checked = 0
    patches: list[EditPatch] = []

    if regex_mode:
        matcher = re.compile(pattern)
    else:
        matcher = None

    for path in iter_files(root, ignore_dirs):
        if not is_probably_text(path):
            continue
        if language and not _matches_language(path, language):
            continue
        text = safe_read_text(path)
        if text is None:
            continue
        files_checked += 1

        if regex_mode:
            after = matcher.sub(replacement, text)
        else:
            after = text.replace(pattern, replacement)

        if after != text:
            patches.append(EditPatch(path=path, before=text, after=after))

    if not dry_run:
        for patch in patches:
            patch.path.write_text(patch.after, encoding="utf-8")

    report = EditReport(
        files_checked=files_checked,
        files_changed=len(patches),
        patches=patches,
    )
    return _render_report(root, report, dry_run)


def refactor_rename(
    root: Path,
    ignore_dirs: Iterable[str],
    old_name: str,
    new_name: str,
    dry_run: bool,
    language: str | None = None,
) -> dict:
    files_checked = 0
    patches: list[EditPatch] = []
    warnings: list[str] = []

    for path in iter_files(root, ignore_dirs):
        if not is_probably_text(path):
            continue
        if language and not _matches_language(path, language):
            continue

        text = safe_read_text(path)
        if text is None:
            continue
        files_checked += 1

        if path.suffix == ".py":
            try:
                after = _rename_python_identifier(text, old_name, new_name)
            except tokenize.TokenError:
                warnings.append(f"跳过无法 tokenize 的 Python 文件: {path.relative_to(root).as_posix()}")
                continue
        else:
            after = re.sub(rf"\b{re.escape(old_name)}\b", new_name, text)

        if after != text:
            patches.append(EditPatch(path=path, before=text, after=after))

    if not dry_run:
        for patch in patches:
            patch.path.write_text(patch.after, encoding="utf-8")

    report = EditReport(
        files_checked=files_checked,
        files_changed=len(patches),
        patches=patches,
        warnings=warnings,
    )
    return _render_report(root, report, dry_run)


def _rename_python_identifier(source: str, old_name: str, new_name: str) -> str:
    tokens: list[tokenize.TokenInfo] = []
    stream = io.StringIO(source)
    for token in tokenize.generate_tokens(stream.readline):
        if token.type == tokenize.NAME and token.string == old_name:
            token = tokenize.TokenInfo(
                token.type,
                new_name,
                token.start,
                token.end,
                token.line,
            )
        tokens.append(token)
    return tokenize.untokenize(tokens)


def _matches_language(path: Path, language: str) -> bool:
    language = language.lower()
    suffix = path.suffix.lower()
    if language == "python":
        return suffix == ".py"
    if language in {"javascript", "js"}:
        return suffix in {".js", ".jsx"}
    if language in {"typescript", "ts"}:
        return suffix in {".ts", ".tsx"}
    return True


def _render_report(root: Path, report: EditReport, dry_run: bool) -> dict:
    rendered_patches = []
    for patch in report.patches:
        diff = list(
            difflib.unified_diff(
                patch.before.splitlines(),
                patch.after.splitlines(),
                fromfile=f"a/{patch.path.relative_to(root).as_posix()}",
                tofile=f"b/{patch.path.relative_to(root).as_posix()}",
                lineterm="",
                n=2,
            )
        )
        rendered_patches.append(
            {
                "path": patch.path.relative_to(root).as_posix(),
                "diff_preview": diff[:80],
                "diff_lines": len(diff),
            }
        )

    data = asdict(report)
    data["patches"] = rendered_patches
    data["mode"] = "dry-run" if dry_run else "apply"
    data["backend_availability"] = available_ast_backends()
    return data


def load_rule_file(rule_path: Path) -> dict:
    data = json.loads(rule_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("规则文件必须是 JSON 对象")
    return data
