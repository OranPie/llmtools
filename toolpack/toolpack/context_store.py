from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def context_dir(root: Path) -> Path:
    return (root / "state" / "context_store").resolve()


def save_context(root: Path, name: str, payload: dict) -> dict:
    if not name.strip():
        raise ValueError("name 不能为空")
    store = context_dir(root)
    store.mkdir(parents=True, exist_ok=True)

    normalized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    checksum = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    data = {
        "name": name,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "checksum": checksum,
        "payload": payload,
    }
    path = store / f"{_safe_name(name)}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"saved": True, "path": path.as_posix(), "checksum": checksum}


def load_context(root: Path, name: str) -> dict:
    path = context_dir(root) / f"{_safe_name(name)}.json"
    if not path.exists():
        raise FileNotFoundError(f"context 不存在: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def list_contexts(root: Path) -> dict:
    store = context_dir(root)
    if not store.exists():
        return {"count": 0, "items": []}
    items = []
    for file in sorted(store.glob("*.json")):
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        items.append(
            {
                "name": data.get("name", file.stem),
                "created_at": data.get("created_at"),
                "checksum": data.get("checksum"),
                "path": file.as_posix(),
            }
        )
    return {"count": len(items), "items": items}


def _safe_name(name: str) -> str:
    cleaned = "".join(ch for ch in name if ch.isalnum() or ch in {"-", "_"}).strip("_")
    return cleaned or "context"
