from __future__ import annotations

import json
import time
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
    checkpoint_path: Path | None = None,
    resume: bool = False,
    max_retries: int = 0,
    retry_delay_ms: int = 200,
    max_nodes_per_run: int | None = None,
    run_id: str | None = None,
) -> dict:
    mission_id = str(plan.get("mission_id", "unknown"))
    goal = str(plan.get("goal", "mission"))
    checkpoint = checkpoint_path or mission_checkpoint_path(root, mission_id)
    checkpoint_data = _load_mission_checkpoint(checkpoint) if resume else {}

    if resume and not checkpoint_data:
        raise FileNotFoundError(f"resume 需要可用 checkpoint: {checkpoint}")
    if checkpoint_data and str(checkpoint_data.get("mission_id")) != mission_id:
        raise ValueError("checkpoint mission_id 与计划不一致")

    active_run_id = str(run_id or checkpoint_data.get("run_id") or uuid.uuid4().hex[:12])
    budget = checkpoint_data.get("budget") if isinstance(checkpoint_data.get("budget"), dict) else init_budget(token_limit, sec_limit, cmd_limit)
    completed_node_ids = set(checkpoint_data.get("completed_node_ids", [])) if isinstance(checkpoint_data.get("completed_node_ids"), list) else set()
    node_results: list[dict] = _dedupe_node_results(
        list(checkpoint_data.get("nodes", [])) if isinstance(checkpoint_data.get("nodes"), list) else []
    )
    executed_commands: list[str] = (
        list(checkpoint_data.get("executed_commands", []))
        if isinstance(checkpoint_data.get("executed_commands"), list)
        else []
    )
    verification = str(checkpoint_data.get("verification", "not-run"))

    if not resume:
        budget = init_budget(token_limit, sec_limit, cmd_limit)
        completed_node_ids = set()
        node_results = []
        executed_commands = []
        verification = "not-run"

    guard = guard_mission(plan, policy)
    if not guard["ok"]:
        return {
            "status": "blocked",
            "run_id": active_run_id,
            "mission_id": mission_id,
            "violations": guard["violations"],
            "budget": budget,
            "nodes": node_results,
            "executed_commands": executed_commands,
            "verification": "policy-blocked",
        }

    nodes = plan.get("nodes", []) if isinstance(plan.get("nodes"), list) else []
    route = suggest_route(root, task_type=goal)
    brave_mode = bool(policy.get("brave_mode", False))
    executed_this_run = 0
    interrupted_reason = None

    for node in nodes:
        node_id = str(node.get("id", ""))
        if node_id in completed_node_ids:
            continue
        if max_nodes_per_run is not None and executed_this_run >= max(1, int(max_nodes_per_run)):
            interrupted_reason = "max_nodes_per_run reached"
            break

        cost = estimate_node_cost(node)
        apply_cost(budget, token=cost["token"], sec=cost["sec"], cmd=cost["cmd"])
        stop, reason = should_stop(budget)
        if stop:
            node_results = [item for item in node_results if str(item.get("id", "")) != node_id]
            node_results.append({"id": node_id, "type": node.get("type"), "status": "skipped", "reason": reason})
            interrupted_reason = reason
            _save_mission_checkpoint(
                checkpoint,
                _checkpoint_payload(
                    run_id=active_run_id,
                    mission_id=mission_id,
                    goal=goal,
                    budget=budget,
                    nodes=node_results,
                    completed_node_ids=completed_node_ids,
                    executed_commands=executed_commands,
                    verification=verification,
                    status="partial",
                ),
            )
            break

        node_type = str(node.get("type", "unknown"))
        result = _execute_node_with_retry(
            root=root,
            node_type=node_type,
            goal=goal,
            dry_run=dry_run,
            brave_mode=brave_mode,
            max_retries=max_retries,
            retry_delay_ms=retry_delay_ms,
        )
        node_result = {
            "id": node_id,
            "type": node_type,
            "status": result.get("status", "ok"),
            "detail": result,
        }
        node_results = [item for item in node_results if str(item.get("id", "")) != node_id]
        node_results.append(node_result)
        executed_this_run += 1
        command = result.get("command")
        if isinstance(command, str) and command:
            executed_commands.append(command)
            append_event(
                root,
                active_run_id,
                {
                    "run_id": active_run_id,
                    "step_id": node_id,
                    "command": command,
                    "status": node_result["status"],
                    "output_hash": _hash_summary(result),
                },
            )
        if node_result["status"] == "ok":
            completed_node_ids.add(node_id)
        else:
            interrupted_reason = f"node_failed:{node_id}"
        if node_type == "verify":
            verification = result.get("verification", verification)
        _save_mission_checkpoint(
            checkpoint,
            _checkpoint_payload(
                run_id=active_run_id,
                mission_id=mission_id,
                goal=goal,
                budget=budget,
                nodes=node_results,
                completed_node_ids=completed_node_ids,
                executed_commands=executed_commands,
                verification=verification,
                status="running",
            ),
        )
        if node_result["status"] != "ok":
            break

    has_fail = any(item.get("status") not in {"ok", "skipped"} for item in node_results)
    total_nodes = len(nodes)
    completed = len(completed_node_ids)
    remaining = max(0, total_nodes - completed)
    if has_fail:
        status = "inconclusive"
    elif remaining > 0:
        status = "partial"
    else:
        status = "ok"
    response = {
        "status": status,
        "run_id": active_run_id,
        "mission_id": mission_id,
        "task_type": goal,
        "route": route.get("route", []),
        "budget": budget,
        "nodes": node_results,
        "progress": {"completed": completed, "total": total_nodes, "remaining": remaining},
        "executed_commands": executed_commands,
        "verification": verification,
        "trace_path": trace_path(root, active_run_id).as_posix(),
        "resumed": resume,
        "checkpoint_path": checkpoint.as_posix(),
        "interrupted_reason": interrupted_reason,
        "finished_at": datetime.now(timezone.utc).isoformat(),
    }
    _save_mission_checkpoint(
        checkpoint,
        _checkpoint_payload(
            run_id=active_run_id,
            mission_id=mission_id,
            goal=goal,
            budget=budget,
            nodes=node_results,
            completed_node_ids=completed_node_ids,
            executed_commands=executed_commands,
            verification=verification,
            status=status,
        ),
    )

    claims = claims_from_run_result(response)
    confidence = claims[0]["confidence"] if claims else 0.4
    response["confidence_check"] = check_confidence(confidence, policy)
    return response


def mission_checkpoint_path(root: Path, mission_id: str) -> Path:
    return (root / "state" / "missions" / f"{mission_id}-checkpoint.json").resolve()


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


def _execute_node_with_retry(
    *,
    root: Path,
    node_type: str,
    goal: str,
    dry_run: bool,
    brave_mode: bool,
    max_retries: int,
    retry_delay_ms: int,
) -> dict:
    attempts = 0
    while True:
        attempts += 1
        try:
            result = _execute_node(
                root=root,
                node_type=node_type,
                goal=goal,
                dry_run=dry_run,
                brave_mode=brave_mode,
            )
        except Exception as exc:  # noqa: BLE001
            result = {"status": "fail", "command": f"{node_type}.run", "error": str(exc)}
        result["attempt"] = attempts
        if result.get("status") == "ok":
            return result
        if attempts > max(0, int(max_retries)):
            return result
        if retry_delay_ms > 0:
            time.sleep(max(0, int(retry_delay_ms)) / 1000.0)


def _load_mission_checkpoint(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _save_mission_checkpoint(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _checkpoint_payload(
    *,
    run_id: str,
    mission_id: str,
    goal: str,
    budget: dict,
    nodes: list[dict],
    completed_node_ids: set[str],
    executed_commands: list[str],
    verification: str,
    status: str,
) -> dict:
    return {
        "version": "mission-checkpoint-v1",
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "run_id": run_id,
        "mission_id": mission_id,
        "goal": goal,
        "budget": budget,
        "nodes": nodes,
        "completed_node_ids": sorted(completed_node_ids),
        "executed_commands": executed_commands,
        "verification": verification,
        "status": status,
    }


def _dedupe_node_results(nodes: list[dict]) -> list[dict]:
    latest_by_id: dict[str, dict] = {}
    for item in nodes:
        if not isinstance(item, dict):
            continue
        node_id = str(item.get("id", "")).strip()
        if not node_id:
            continue
        latest_by_id[node_id] = item
    ordered_ids = []
    seen: set[str] = set()
    for item in nodes:
        if not isinstance(item, dict):
            continue
        node_id = str(item.get("id", "")).strip()
        if not node_id or node_id in seen:
            continue
        seen.add(node_id)
        ordered_ids.append(node_id)
    return [latest_by_id[node_id] for node_id in ordered_ids if node_id in latest_by_id]


def _hash_summary(value: dict) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(abs(hash(text)))
