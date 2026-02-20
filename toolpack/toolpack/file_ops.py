from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from string import Template


def write_text_atomic(
    root: Path,
    relative_path: str,
    content: str,
    apply: bool = False,
    backup: bool = False,
    newline: str = "\n",
) -> dict:
    path = _resolve_under_root(root, relative_path)
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    existed = path.exists()
    action = "updated" if existed else "created"

    if not apply:
        return {
            "path": path.as_posix(),
            "dry_run": True,
            "action": action,
            "bytes": len(content.encode("utf-8")),
            "sha256": digest,
            "backup_path": None,
        }

    path.parent.mkdir(parents=True, exist_ok=True)
    backup_path = None
    if existed and backup:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        backup_path = path.with_name(f"{path.name}.bak.{timestamp}")
        shutil.copy2(path, backup_path)

    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline=newline,
        delete=False,
        dir=path.parent.as_posix(),
    ) as handle:
        temp_path = Path(handle.name)
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp_path, path)

    return {
        "path": path.as_posix(),
        "dry_run": False,
        "action": action,
        "bytes": len(content.encode("utf-8")),
        "sha256": digest,
        "backup_path": backup_path.as_posix() if backup_path else None,
    }


def write_lines_atomic(
    root: Path,
    relative_path: str,
    lines: list[str],
    apply: bool = False,
    backup: bool = False,
) -> dict:
    text = "\n".join(lines)
    if lines:
        text += "\n"
    return write_text_atomic(root=root, relative_path=relative_path, content=text, apply=apply, backup=backup)


def render_template_atomic(
    root: Path,
    relative_path: str,
    template_file: str,
    variables: dict[str, str],
    apply: bool = False,
    backup: bool = False,
) -> dict:
    template_path = _resolve_under_root(root, template_file)
    if not template_path.exists():
        raise FileNotFoundError(f"模板文件不存在: {template_path}")

    text = template_path.read_text(encoding="utf-8")
    if "${" in text:
        rendered = Template(text).substitute(variables)
    else:
        rendered = text.format(**variables)

    result = write_text_atomic(
        root=root,
        relative_path=relative_path,
        content=rendered,
        apply=apply,
        backup=backup,
    )
    result["template"] = template_path.as_posix()
    result["variables"] = variables
    return result


def parse_kv_pairs(values: list[str]) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for raw in values:
        if "=" not in raw:
            raise ValueError(f"变量格式错误，需为 key=value: {raw}")
        key, value = raw.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"变量 key 不能为空: {raw}")
        parsed[key] = value
    return parsed


def _resolve_under_root(root: Path, relative_or_absolute: str) -> Path:
    root = root.resolve()
    raw = Path(relative_or_absolute)
    path = raw if raw.is_absolute() else root / raw
    resolved = path.resolve()
    if not resolved.is_relative_to(root):
        raise ValueError(f"路径越界，必须位于 root 下: {relative_or_absolute}")
    return resolved
