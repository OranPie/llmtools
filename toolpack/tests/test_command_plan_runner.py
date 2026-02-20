from pathlib import Path

from toolpack.command_plan import plan_command
from toolpack.runner import run_stepwise


def test_plan_command_detects_high_risk() -> None:
    cmd = "echo 'broken quote"
    plan = plan_command(command=cmd, max_chars=50, max_lines=10, strict=True)
    assert plan["blocked"] is True
    assert plan["risk"]["quote_balance_ok"] is False
    assert plan["risk"]["risk_level"] == "high"


def test_plan_command_splits_long_multiline() -> None:
    command = "\n".join([f"echo line-{i}" for i in range(20)])
    plan = plan_command(command=command, max_chars=120, max_lines=5, strict=False)
    assert len(plan["steps"]) >= 4
    assert all(step["command"] for step in plan["steps"])


def test_run_stepwise_stops_on_fail(tmp_path: Path) -> None:
    steps = [
        {"id": "step-001", "command": "echo ok"},
        {"id": "step-002", "command": "false"},
        {"id": "step-003", "command": "echo should-not-run"},
    ]
    result = run_stepwise(steps=steps, root=tmp_path, stop_on_fail=True, dry_run=False, log_path=tmp_path / "run.jsonl")
    assert result["summary"]["ok"] == 1
    assert result["summary"]["fail"] == 1
    assert result["summary"]["total_steps"] == 2


def test_run_stepwise_resume_with_checkpoint(tmp_path: Path) -> None:
    checkpoint = tmp_path / "checkpoint.json"
    first_steps = [
        {"id": "step-001", "command": "echo ok"},
        {"id": "step-002", "command": "false"},
        {"id": "step-003", "command": "echo later"},
    ]
    first = run_stepwise(
        steps=first_steps,
        root=tmp_path,
        stop_on_fail=True,
        dry_run=False,
        checkpoint_path=checkpoint,
    )
    assert first["summary"]["total_steps"] == 2
    assert checkpoint.exists()

    second_steps = [
        {"id": "step-001", "command": "echo ok"},
        {"id": "step-002", "command": "echo fixed"},
        {"id": "step-003", "command": "echo later"},
    ]
    resumed = run_stepwise(
        steps=second_steps,
        root=tmp_path,
        stop_on_fail=True,
        dry_run=False,
        checkpoint_path=checkpoint,
        resume=True,
    )
    assert resumed["summary"]["resumed_skips"] == 1
    assert resumed["summary"]["ok"] == 2


def test_run_stepwise_retry_attempts(tmp_path: Path) -> None:
    steps = [{"id": "step-001", "command": "false"}]
    result = run_stepwise(
        steps=steps,
        root=tmp_path,
        stop_on_fail=True,
        dry_run=False,
        max_retries=2,
        retry_delay_ms=1,
    )
    assert result["summary"]["fail"] == 1
    assert result["steps"][0]["attempt"] == 3
