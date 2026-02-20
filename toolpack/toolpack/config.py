from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

DEFAULT_CONFIG = {
    "web": {"timeout_seconds": 20, "retries": 3, "concurrency": 8},
    "ast": {"backend": "tree-sitter", "dry_run": True},
    "scan": {"ignore": [".git", "node_modules", "target", "dist", "build", "state"]},
    "upload": {"retries": 3, "method": "PUT", "glob": ["**/*"]},
    "output": {"language": "zh-CN", "glyph_style": "detailed"},
    "state_dir": "state",
}


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged: dict[str, Any] = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _load_yaml(path: Path) -> dict[str, Any]:
    try:
        import yaml  # type: ignore
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "读取 YAML 需要安装 PyYAML。可改用 JSON 配置或安装 `pip install PyYAML`。"
        ) from exc

    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"配置文件不是对象结构: {path}")
    return data


def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"配置文件不是对象结构: {path}")
    return data


def load_config(root: Path, explicit_path: str | None = None) -> dict[str, Any]:
    config = dict(DEFAULT_CONFIG)

    candidates: list[Path] = []
    if explicit_path:
        candidates.append(Path(explicit_path))
    else:
        candidates.extend([root / "toolpack.yaml", root / "toolpack.yml", root / "toolpack.json"])

    for path in candidates:
        if not path.exists():
            continue
        if path.suffix in {".yaml", ".yml"}:
            loaded = _load_yaml(path)
        elif path.suffix == ".json":
            loaded = _load_json(path)
        else:
            continue
        config = deep_merge(config, loaded)
        break

    env_state_dir = os.getenv("TOOLPACK_STATE_DIR")
    if env_state_dir:
        config["state_dir"] = env_state_dir

    return config
