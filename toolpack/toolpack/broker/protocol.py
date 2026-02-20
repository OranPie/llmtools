from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = "TPX-1"


@dataclass
class ProtocolMessage:
    protocol_version: str
    session_id: str
    message_id: str
    parent_id: str | None
    sender: str
    intent: str
    payload: dict[str, Any]
    context_refs: list[str]
    budget: dict[str, Any]
    trace: dict[str, Any]
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol_version": self.protocol_version,
            "session_id": self.session_id,
            "message_id": self.message_id,
            "parent_id": self.parent_id,
            "sender": self.sender,
            "intent": self.intent,
            "payload": self.payload,
            "context_refs": self.context_refs,
            "budget": self.budget,
            "trace": self.trace,
            "created_at": self.created_at,
        }


def build_message(
    *,
    session_id: str,
    sender: str,
    intent: str,
    payload: dict[str, Any] | None = None,
    parent_id: str | None = None,
    context_refs: list[str] | None = None,
    budget: dict[str, Any] | None = None,
    trace: dict[str, Any] | None = None,
) -> ProtocolMessage:
    return ProtocolMessage(
        protocol_version=PROTOCOL_VERSION,
        session_id=session_id,
        message_id=uuid.uuid4().hex[:12],
        parent_id=parent_id,
        sender=sender,
        intent=intent,
        payload=payload or {},
        context_refs=context_refs or [],
        budget=budget or {},
        trace=trace or {},
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def protocol_log_path(root: Path, session_id: str) -> Path:
    return (root / "state" / "protocol" / f"{session_id}.jsonl").resolve()


def write_protocol_log(root: Path, message: ProtocolMessage) -> Path:
    path = protocol_log_path(root, message.session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(message.to_dict(), ensure_ascii=False) + "\n")
    return path


def read_protocol_log(root: Path, session_id: str) -> list[dict[str, Any]]:
    path = protocol_log_path(root, session_id)
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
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
