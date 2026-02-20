import json
from pathlib import Path

from toolpack.edit_engine import apply_edit_plan, build_edit_plan, load_rules
from toolpack.oplog import log_event, log_failures, log_stats, new_run_id, resolve_oplog_config, tail_logs


def test_edit_plan_and_apply(tmp_path: Path) -> None:
    target = tmp_path / "a.py"
    target.write_text("def old_name():\n    return old_name\n", encoding="utf-8")
    rule_file = tmp_path / "rules.json"
    rule_file.write_text(
        json.dumps(
            {
                "rules": [
                    {
                        "name": "rename-old",
                        "match": "old_name",
                        "replace": "new_name",
                        "mode": "word",
                        "language": "python",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    rules = load_rules(rule_file)
    plan = build_edit_plan(root=tmp_path, rules=rules, ignore_dirs=[], languages="python", include_content=True)
    assert plan["files_changed"] == 1
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")

    dry = apply_edit_plan(root=tmp_path, plan_path=plan_path, apply=False)
    assert dry["applied"] == 1
    assert "old_name" in target.read_text(encoding="utf-8")

    applied = apply_edit_plan(root=tmp_path, plan_path=plan_path, apply=True)
    assert applied["applied"] == 1
    assert "new_name" in target.read_text(encoding="utf-8")


def test_oplog_write_tail_stats_failures(tmp_path: Path) -> None:
    cfg = resolve_oplog_config({"logging": {"enabled": True, "path": "state/logs/test-oplog.jsonl", "rotate_mb": 10}})
    run_id = new_run_id()
    log_event(
        root=tmp_path,
        config=cfg,
        run_id=run_id,
        command_group="search",
        subcommand="hybrid",
        status="ok",
        duration_ms=12,
        summary={"count": 2},
        error=None,
    )
    log_event(
        root=tmp_path,
        config=cfg,
        run_id=run_id,
        command_group="edit",
        subcommand="apply",
        status="fail",
        duration_ms=9,
        summary={},
        error="boom",
    )
    tailed = tail_logs(tmp_path, cfg, n=10)
    assert tailed["count"] == 2
    stats = log_stats(tmp_path, cfg, since_hours=24)
    assert stats["count"] == 2
    failures = log_failures(tmp_path, cfg, since_hours=24)
    assert failures["count"] == 1
