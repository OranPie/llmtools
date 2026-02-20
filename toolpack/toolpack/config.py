from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

DEFAULT_CONFIG = {
    "web": {"timeout_seconds": 20, "retries": 3, "concurrency": 8},
    "ast": {"backend": "tree-sitter", "dry_run": True},
    "read": {"max_bytes": 1048576, "encodings": ["utf-8", "utf-16", "latin-1"], "chunk_size": 32768},
    "search": {"weights": {"text": 6, "symbol": 8, "graph": 1}, "max_hits": 100},
    "edit": {"default_dry_run": True, "max_files_per_apply": 500},
    "agent": {"default_num_agents": 4, "creative": True, "brave_mode": False},
    "broker": {
        "enabled": True,
        "protocol_version": "TPX-1",
        "llm_escalation": {
            "enabled": True,
            "confidence_threshold": 0.65,
            "max_local_files": 150,
            "stale_after_hours": 24,
        },
    },
    "context": {"auto_save": True},
    "summary": {"max_files": 80, "stale_after_hours": 48},
    "mission": {"default_budget_token": 8000, "default_budget_sec": 120, "default_budget_cmd": 25},
    "run": {"max_retries": 0, "retry_delay_ms": 200},
    "policy": {
        "require_dry_run_before_edit": True,
        "block_destructive_commands": True,
        "destructive_patterns": [" rm -rf ", "git reset --hard"],
        "confidence_floor": 0.6,
        "brave_mode": False,
    },
    "scan": {"ignore": [".git", ".pytest_cache", "node_modules", "target", "dist", "build", "state"]},
    "upload": {"retries": 3, "method": "PUT", "glob": ["**/*"]},
    "logging": {
        "enabled": True,
        "path": "state/logs/toolpack-oplog.jsonl",
        "rotate_mb": 10,
        "retain_days": 7,
        "compress_rotated": False,
    },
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
