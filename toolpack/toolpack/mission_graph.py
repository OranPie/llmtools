from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class MissionNode:
    id: str
    type: str
    title: str
    toolchain: list[str]
    risk: str
    cost_estimate: dict
    inputs: dict
    outputs: dict


def compile_mission(
    goal: str,
    constraints: list[str] | None = None,
    success_criteria: list[str] | None = None,
    mission_id: str | None = None,
) -> dict:
    if not goal.strip():
        raise ValueError("goal 不能为空")

    constraints = constraints or ["遵守策略守卫", "在预算内完成"]
    success_criteria = success_criteria or ["变更可验证", "输出证据完整"]
    mission_id = mission_id or uuid.uuid4().hex[:12]

    nodes = _default_nodes(goal)
    edges = [{"from": nodes[i]["id"], "to": nodes[i + 1]["id"]} for i in range(len(nodes) - 1)]

    return {
        "mission_id": mission_id,
        "goal": goal,
        "constraints": constraints,
        "success_criteria": success_criteria,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "nodes": nodes,
        "edges": edges,
        "rollback_nodes": ["edit"],
        "status": "compiled",
    }


def save_mission(plan: dict, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path


def load_mission(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "nodes" not in data:
        raise ValueError("无效 mission plan")
    return data


def mission_status(result_path: Path) -> dict:
    if not result_path.exists():
        return {"status": "missing", "path": result_path.as_posix()}
    data = json.loads(result_path.read_text(encoding="utf-8"))
    nodes = data.get("nodes", [])
    done = sum(1 for n in nodes if n.get("status") == "ok")
    total = len(nodes)
    return {
        "status": data.get("status", "unknown"),
        "path": result_path.as_posix(),
        "mission_id": data.get("mission_id"),
        "run_id": data.get("run_id"),
        "nodes_total": total,
        "nodes_ok": done,
    }


def _default_nodes(goal: str) -> list[dict]:
    return [
        {
            "id": "discover",
            "type": "discover",
            "title": "Discover context",
            "toolchain": ["repo.index", "search.hybrid"],
            "risk": "low",
            "cost_estimate": {"token": 1500, "sec": 6, "cmd": 2},
            "inputs": {"goal": goal},
            "outputs": {"artifacts": ["state/repo_index.json"]},
        },
        {
            "id": "decide",
            "type": "decide",
            "title": "Decide strategy",
            "toolchain": ["memory.query", "router.suggest"],
            "risk": "low",
            "cost_estimate": {"token": 800, "sec": 3, "cmd": 1},
            "inputs": {"goal": goal},
            "outputs": {"decision": "best-route"},
        },
        {
            "id": "edit",
            "type": "edit",
            "title": "Apply changes",
            "toolchain": ["edit.plan", "edit.apply"],
            "risk": "medium",
            "cost_estimate": {"token": 2500, "sec": 12, "cmd": 3},
            "inputs": {"mode": "dry-run-first"},
            "outputs": {"patch": "generated"},
        },
        {
            "id": "verify",
            "type": "verify",
            "title": "Verify behavior",
            "toolchain": ["run.tests", "evidence.trace"],
            "risk": "low",
            "cost_estimate": {"token": 600, "sec": 10, "cmd": 1},
            "inputs": {"checks": ["tests"]},
            "outputs": {"verification": "pass-or-fail"},
        },
        {
            "id": "report",
            "type": "report",
            "title": "Emit report",
            "toolchain": ["evidence.emit", "log.stats"],
            "risk": "low",
            "cost_estimate": {"token": 500, "sec": 2, "cmd": 1},
            "inputs": {"evidence_required": True},
            "outputs": {"report": "mission summary"},
        },
    ]
