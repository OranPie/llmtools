from __future__ import annotations

import gzip
import json
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable


DEFAULT_OPLOG = {
    "enabled": True,
    "path": "state/logs/toolpack-oplog.jsonl",
    "rotate_mb": 10,
    "retain_days": 7,
    "compress_rotated": False,
}


@dataclass
class OplogConfig:
    enabled: bool
    path: str
    rotate_mb: int
    retain_days: int
    compress_rotated: bool


def resolve_oplog_config(config: dict) -> OplogConfig:
    logging_cfg = dict(DEFAULT_OPLOG)
    logging_cfg.update(config.get("logging", {}) if isinstance(config.get("logging", {}), dict) else {})
    return OplogConfig(
        enabled=bool(logging_cfg.get("enabled", True)),
        path=str(logging_cfg.get("path", DEFAULT_OPLOG["path"])),
        rotate_mb=int(logging_cfg.get("rotate_mb", DEFAULT_OPLOG["rotate_mb"])),
        retain_days=int(logging_cfg.get("retain_days", DEFAULT_OPLOG["retain_days"])),
        compress_rotated=bool(logging_cfg.get("compress_rotated", False)),
    )


def new_run_id() -> str:
    return uuid.uuid4().hex[:12]


def log_event(
    root: Path,
    config: OplogConfig,
    run_id: str,
    command_group: str,
    subcommand: str | None,
    status: str,
    duration_ms: int,
    summary: dict | None = None,
    error: str | None = None,
) -> dict:
    if not config.enabled:
        return {"enabled": False}

    path = _resolve_log_path(root, config.path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _rotate_if_needed(path, config.rotate_mb, config.compress_rotated)
    _cleanup_old_logs(path.parent, path.name, config.retain_days)

    event = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "run_id": run_id,
        "command_group": command_group,
        "subcommand": subcommand,
        "status": status,
        "duration_ms": duration_ms,
        "summary": summary or {},
        "error": error,
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False) + "\n")
    return {"enabled": True, "path": path.as_posix()}


def tail_logs(root: Path, config: OplogConfig, n: int = 100) -> dict:
    path = _resolve_log_path(root, config.path)
    if not path.exists():
        return {"path": path.as_posix(), "count": 0, "events": []}
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    rows = [json.loads(line) for line in lines[-max(1, n) :] if line.strip()]
    return {"path": path.as_posix(), "count": len(rows), "events": rows}


def log_stats(root: Path, config: OplogConfig, since_hours: int = 24) -> dict:
    events = list(_iter_events(root, config, since_hours=since_hours))
    by_status: dict[str, int] = {}
    by_group: dict[str, int] = {}
    total_duration = 0
    for event in events:
        status = str(event.get("status", "unknown"))
        group = str(event.get("command_group", "unknown"))
        by_status[status] = by_status.get(status, 0) + 1
        by_group[group] = by_group.get(group, 0) + 1
        total_duration += int(event.get("duration_ms", 0))
    return {
        "since_hours": since_hours,
        "count": len(events),
        "by_status": by_status,
        "by_command_group": by_group,
        "avg_duration_ms": int(total_duration / len(events)) if events else 0,
    }


def log_failures(root: Path, config: OplogConfig, since_hours: int = 24) -> dict:
    events = [
        event
        for event in _iter_events(root, config, since_hours=since_hours)
        if str(event.get("status")) in {"fail", "error", "timeout"}
    ]
    return {"since_hours": since_hours, "count": len(events), "events": events}


def _iter_events(root: Path, config: OplogConfig, since_hours: int) -> Iterable[dict]:
    path = _resolve_log_path(root, config.path)
    since_ts = datetime.now(timezone.utc) - timedelta(hours=since_hours)
    files = sorted(path.parent.glob(f"{path.name}*"))
    for file in files:
        if file.suffix == ".gz":
            lines = gzip.open(file, "rt", encoding="utf-8", errors="replace").read().splitlines()
        else:
            if not file.exists():
                continue
            lines = file.read_text(encoding="utf-8", errors="replace").splitlines()
        for line in lines:
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            ts_raw = event.get("ts")
            if not isinstance(ts_raw, str):
                continue
            try:
                ts = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
            except ValueError:
                continue
            if ts >= since_ts:
                yield event


def _resolve_log_path(root: Path, log_path: str) -> Path:
    root = root.resolve()
    candidate = Path(log_path)
    path = candidate if candidate.is_absolute() else root / candidate
    return path.resolve()


def _rotate_if_needed(path: Path, rotate_mb: int, compress_rotated: bool) -> None:
    if not path.exists():
        return
    max_bytes = max(1, rotate_mb) * 1024 * 1024
    if path.stat().st_size < max_bytes:
        return
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    rotated = path.with_name(f"{path.name}.{stamp}")
    path.rename(rotated)
    if compress_rotated:
        gz_path = rotated.with_suffix(rotated.suffix + ".gz")
        with rotated.open("rb") as src, gzip.open(gz_path, "wb") as dst:
            dst.write(src.read())
        rotated.unlink(missing_ok=True)


def _cleanup_old_logs(directory: Path, base_name: str, retain_days: int) -> None:
    cutoff = time.time() - (max(1, retain_days) * 86400)
    for file in directory.glob(f"{base_name}*"):
        if file.name == base_name:
            continue
        try:
            if file.stat().st_mtime < cutoff:
                file.unlink(missing_ok=True)
        except OSError:
            continue
