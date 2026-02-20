from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path


def vault_path(root: Path) -> Path:
    return (root / "state" / "memory" / "vault.jsonl").resolve()


def store_record(root: Path, kind: str, payload: dict) -> dict:
    if kind not in {"pattern", "failure"}:
        raise ValueError("kind 必须是 pattern 或 failure")
    path = vault_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)

    features = _features_from_payload(payload)
    record = {
        "record_id": uuid.uuid4().hex[:12],
        "ts": datetime.now(timezone.utc).isoformat(),
        "kind": kind,
        "payload": payload,
        "features": features,
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def query_records(root: Path, goal: str, top_k: int = 5) -> dict:
    records = _load_records(root)
    goal_features = set(_tokenize(goal))
    scored: list[dict] = []
    for record in records:
        features = set(record.get("features", []))
        score = _jaccard(goal_features, features)
        if score <= 0:
            continue
        scored.append({"score": score, "record": record})

    scored.sort(key=lambda item: item["score"], reverse=True)
    top = scored[: max(1, top_k)]
    return {
        "goal": goal,
        "count": len(top),
        "results": [
            {
                "score": item["score"],
                "record_id": item["record"].get("record_id"),
                "kind": item["record"].get("kind"),
                "payload": item["record"].get("payload"),
            }
            for item in top
        ],
    }


def _load_records(root: Path) -> list[dict]:
    path = vault_path(root)
    if not path.exists():
        return []
    records: list[dict] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            records.append(obj)
    return records


def _features_from_payload(payload: dict) -> list[str]:
    text_chunks = []
    for key in ["goal", "workflow", "outcome", "notes", "error"]:
        value = payload.get(key)
        if isinstance(value, str):
            text_chunks.append(value)
    tokens = _tokenize(" ".join(text_chunks))
    return sorted(set(tokens))[:80]


def _tokenize(text: str) -> list[str]:
    return [item.lower() for item in re.findall(r"[A-Za-z_][A-Za-z0-9_]{1,31}", text)]


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a.intersection(b))
    union = len(a.union(b))
    return round(inter / union, 6) if union else 0.0
