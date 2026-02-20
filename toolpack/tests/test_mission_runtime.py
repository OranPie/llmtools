from pathlib import Path

from toolpack.agent_runtime import load_mission_result, run_mission, save_mission_result
from toolpack.evidence_contract import claims_from_run_result, emit_bundle
from toolpack.mission_graph import compile_mission, load_mission, mission_status, save_mission
from toolpack.policy_guard import merge_policy
from toolpack.scheduler import apply_cost, init_budget, should_stop


def test_mission_compile_save_load_status(tmp_path: Path) -> None:
    plan = compile_mission(goal="refactor search pipeline")
    assert plan["mission_id"]
    assert len(plan["nodes"]) >= 5

    plan_path = tmp_path / "state" / "missions" / "plan.json"
    save_mission(plan, plan_path)
    loaded = load_mission(plan_path)
    assert loaded["goal"] == "refactor search pipeline"

    missing = mission_status(tmp_path / "state" / "missions" / "nope-result.json")
    assert missing["status"] == "missing"


def test_scheduler_budget_modes() -> None:
    budget = init_budget(token_limit=100, sec_limit=10, cmd_limit=5)
    apply_cost(budget, token=85, sec=2, cmd=1)
    assert budget["mode"] in {"throttle", "normal"}
    apply_cost(budget, token=20, sec=1, cmd=1)
    stop, _ = should_stop(budget)
    assert stop is True


def test_run_mission_and_emit_evidence(tmp_path: Path) -> None:
    plan = compile_mission(goal="improve mission runtime")
    policy = merge_policy({})
    result = run_mission(
        root=tmp_path,
        plan=plan,
        token_limit=10000,
        sec_limit=200,
        cmd_limit=20,
        policy=policy,
        dry_run=True,
    )
    assert result["run_id"]
    assert result["nodes"]

    result_path = save_mission_result(tmp_path, result)
    loaded_result = load_mission_result(tmp_path, result["run_id"])
    assert loaded_result["run_id"] == result["run_id"]

    status = mission_status(result_path)
    assert status["mission_id"] == plan["mission_id"]

    claims = claims_from_run_result(result)
    emitted = emit_bundle(tmp_path, run_id=result["run_id"], claims=claims)
    assert emitted["count"] >= 1
    assert Path(emitted["output_path"]).exists()


def test_run_mission_checkpoint_resume(tmp_path: Path) -> None:
    plan = compile_mission(goal="long running mission")
    policy = merge_policy({})
    checkpoint = tmp_path / "state" / "missions" / "resume.json"

    first = run_mission(
        root=tmp_path,
        plan=plan,
        token_limit=10000,
        sec_limit=200,
        cmd_limit=20,
        policy=policy,
        dry_run=True,
        checkpoint_path=checkpoint,
        max_nodes_per_run=2,
    )
    assert first["status"] == "partial"
    assert first["progress"]["completed"] == 2
    assert checkpoint.exists()

    resumed = run_mission(
        root=tmp_path,
        plan=plan,
        token_limit=10000,
        sec_limit=200,
        cmd_limit=20,
        policy=policy,
        dry_run=True,
        checkpoint_path=checkpoint,
        resume=True,
    )
    assert resumed["resumed"] is True
    assert resumed["run_id"] == first["run_id"]
    assert resumed["status"] == "ok"
    assert resumed["progress"]["remaining"] == 0
