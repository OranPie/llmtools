import json
from pathlib import Path

from toolpack.memory_vault import query_records, store_record
from toolpack.replay import append_event, replay_trace, save_trace
from toolpack.tool_router import record_route, suggest_route, summarize_stats


def test_memory_store_and_query(tmp_path: Path) -> None:
    store_record(
        tmp_path,
        kind="pattern",
        payload={"goal": "fix search ranking", "workflow": "search->edit", "outcome": "ok"},
    )
    store_record(
        tmp_path,
        kind="failure",
        payload={"goal": "fix parser", "workflow": "edit only", "error": "syntax"},
    )

    queried = query_records(tmp_path, goal="improve search ranking", top_k=3)
    assert queried["count"] >= 1


def test_router_stats_and_suggest(tmp_path: Path) -> None:
    initial = suggest_route(tmp_path, "refactor runtime")
    assert initial["route"]

    record_route(tmp_path, task_type="refactor runtime", route=["search.hybrid", "edit.plan"], success=True, cost={"cmd": 2})
    summary = summarize_stats(tmp_path, since_hours=24)
    assert summary["count"] == 1

    learned = suggest_route(tmp_path, "refactor runtime")
    assert learned["source"] == "learned"


def test_replay_save_and_run(tmp_path: Path) -> None:
    run_id = "abc123"
    append_event(tmp_path, run_id, {"run_id": run_id, "step_id": "s1", "command": "echo hello"})
    saved = save_trace(tmp_path, run_id)
    assert saved["exists"] is True

    trace_file = Path(saved["path"])
    replayed = replay_trace(tmp_path, trace_file, dry_run=True)
    assert replayed["count"] == 1
    assert replayed["results"][0]["status"] == "skipped"
