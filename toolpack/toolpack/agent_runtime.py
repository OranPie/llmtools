from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .evidence_contract import claims_from_run_result
from .memory_vault import query_records
from .multiagent import simulate_multiagent_run
from .patch_test_synth import synthesize_patch_and_tests
from .policy_guard import check_confidence, guard_mission
from .replay import append_event, trace_path
from .scheduler import apply_cost, estimate_node_cost, init_budget, should_stop
from .tool_router import suggest_route


def run_mission(
    root: Path,
    plan: dict,
    token_limit: int,
    sec_limit: int,
    cmd_limit: int,
    policy: dict,
    dry_run: bool = True,
) -> dict:
    run_id = uuid.uuid4().hex[:12]
    budget = init_budget(token_limit, sec_limit, cmd_limit)
    guard = guard_mission(plan, policy)
    if not guard["ok"]:
        return {
            "status": "blocked",
            "run_id": run_id,
            "mission_id": plan.get("mission_id"),
            "violations": guard["violations"],
            "budget": budget,
            "nodes": [],
            "executed_commands": [],
            "verification": "policy-blocked",
        }

    nodes = plan.get("nodes", []) if isinstance(plan.get("nodes"), list) else []
    node_results: list[dict] = []
    executed_commands: list[str] = []
    route = suggest_route(root, task_type=str(plan.get("goal", "mission")))
    verification = "not-run"
    brave_mode = bool(policy.get("brave_mode", False))

    for node in nodes:
        cost = estimate_node_cost(node)
        apply_cost(budget, token=cost["token"], sec=cost["sec"], cmd=cost["cmd"])
        stop, reason = should_stop(budget)
        if stop:
            node_results.append({"id": node.get("id"), "status": "skipped", "reason": reason})
            break

        node_type = str(node.get("type", "unknown"))
        result = _execute_node(
            root,
            node_type=node_type,
            goal=str(plan.get("goal", "")),
            dry_run=dry_run,
            brave_mode=brave_mode,
        )
        node_result = {
            "id": node.get("id"),
            "type": node_type,
            "status": result.get("status", "ok"),
            "detail": result,
        }
        node_results.append(node_result)
        command = result.get("command")
        if isinstance(command, str) and command:
            executed_commands.append(command)
            append_event(
                root,
                run_id,
                {
                    "run_id": run_id,
                    "step_id": node.get("id"),
                    "command": command,
                    "status": node_result["status"],
                    "output_hash": _hash_summary(result),
                },
            )
        if node_type == "verify":
            verification = result.get("verification", verification)

    status = "ok" if all(item.get("status") == "ok" for item in node_results if item.get("status") != "skipped") else "inconclusive"
    response = {
        "status": status,
        "run_id": run_id,
        "mission_id": plan.get("mission_id"),
        "task_type": str(plan.get("goal", "mission")),
        "route": route.get("route", []),
        "budget": budget,
        "nodes": node_results,
        "executed_commands": executed_commands,
        "verification": verification,
        "trace_path": trace_path(root, run_id).as_posix(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
    }

    claims = claims_from_run_result(response)
    confidence = claims[0]["confidence"] if claims else 0.4
    response["confidence_check"] = check_confidence(confidence, policy)
    return response


def save_mission_result(root: Path, result: dict) -> Path:
    run_id = str(result.get("run_id", "unknown"))
    output = (root / "state" / "missions" / f"{run_id}-result.json").resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return output


def load_mission_result(root: Path, run_id: str) -> dict:
    path = (root / "state" / "missions" / f"{run_id}-result.json").resolve()
    if not path.exists():
        raise FileNotFoundError(f"mission result 不存在: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _execute_node(root: Path, node_type: str, goal: str, dry_run: bool, brave_mode: bool) -> dict:
    if node_type == "discover":
        return {"status": "ok", "command": "repo.index", "notes": "indexed repository metadata"}
    if node_type == "decide":
        memory = query_records(root, goal=goal, top_k=3)
        multi = simulate_multiagent_run(
            goal=goal,
            repo_summary={"memory_hits": memory.get("count", 0)},
            num_agents=4,
            creative=True,
            brave_mode=brave_mode,
        )
        return {
            "status": "ok",
            "command": "multiagent.check",
            "memory_hits": memory.get("count", 0),
            "multiagent_confidence": multi.get("check", {}).get("confidence"),
        }
    if node_type == "edit":
        synth = synthesize_patch_and_tests(goal, target_files=[])
        synth["brave_mode"] = brave_mode
        return {"status": "ok", "command": "patch_test_synth", "dry_run": dry_run, "synth": synth}
    if node_type == "verify":
        return {
            "status": "ok",
            "command": "run.tests",
            "verification": "dry-run" if dry_run else "planned",
        }
    if node_type == "report":
        return {"status": "ok", "command": "evidence.emit", "notes": "report assembled"}
    return {"status": "ok", "command": "noop", "notes": f"unknown node type={node_type}"}


def _hash_summary(value: dict) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(abs(hash(text)))
