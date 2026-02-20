from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def default_route(task_type: str) -> list[str]:
    task_type = task_type.lower()
    if "refactor" in task_type or "edit" in task_type:
        return ["repo.index", "search.symbol", "edit.plan", "edit.apply", "run.tests"]
    if "debug" in task_type or "fix" in task_type:
        return ["search.hybrid", "search.refs", "edit.plan", "run.tests"]
    return ["repo.index", "search.hybrid", "edit.plan", "run.plancheck"]


def stats_path(root: Path) -> Path:
    return (root / "state" / "router" / "router_stats.json").resolve()


def load_stats(root: Path) -> dict:
    path = stats_path(root)
    if not path.exists():
        return {"records": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {"records": []}
    return data


def save_stats(root: Path, data: dict) -> Path:
    path = stats_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def record_route(root: Path, task_type: str, route: list[str], success: bool, cost: dict) -> dict:
    data = load_stats(root)
    records = data.get("records", [])
    if not isinstance(records, list):
        records = []
    records.append(
        {
            "ts": datetime.now(timezone.utc).isoformat(),
            "task_type": task_type,
            "route": route,
            "success": bool(success),
            "cost": cost,
        }
    )
    data["records"] = records
    save_stats(root, data)
    return data


def suggest_route(root: Path, task_type: str) -> dict:
    data = load_stats(root)
    records = data.get("records", []) if isinstance(data.get("records"), list) else []
    candidates = [r for r in records if str(r.get("task_type", "")).lower() == task_type.lower() and r.get("success")]
    if not candidates:
        route = default_route(task_type)
        return {"task_type": task_type, "route": route, "source": "default"}

    # Pick lowest command cost among successful routes.
    best = sorted(candidates, key=lambda r: int(r.get("cost", {}).get("cmd", 9999)))[0]
    return {"task_type": task_type, "route": best.get("route", default_route(task_type)), "source": "learned"}


def summarize_stats(root: Path, since_hours: int = 24) -> dict:
    data = load_stats(root)
    records = data.get("records", []) if isinstance(data.get("records"), list) else []
    by_task: dict[str, int] = {}
    success = 0
    for record in records:
        task = str(record.get("task_type", "unknown"))
        by_task[task] = by_task.get(task, 0) + 1
        if record.get("success"):
            success += 1
    return {
        "since_hours": since_hours,
        "count": len(records),
        "success_count": success,
        "success_rate": round(success / len(records), 4) if records else 0.0,
        "by_task_type": by_task,
    }


def train_from_run_result(root: Path, run_result: dict) -> dict:
    task_type = str(run_result.get("task_type", "mission"))
    route = run_result.get("route", default_route(task_type))
    success = str(run_result.get("status", "")) == "ok"
    budget = run_result.get("budget", {})
    cost = {
        "token": int(budget.get("token_used", 0)),
        "sec": int(budget.get("sec_used", 0)),
        "cmd": int(budget.get("cmd_used", 0)),
    }
    record_route(root, task_type=task_type, route=route, success=success, cost=cost)
    return suggest_route(root, task_type)
