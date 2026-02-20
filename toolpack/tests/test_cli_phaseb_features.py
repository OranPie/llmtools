import io
import json
from contextlib import redirect_stdout
from pathlib import Path

from toolpack.cli import main


def _run_cli(argv: list[str]) -> tuple[int, dict]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = main(argv)
    raw = buf.getvalue().strip()
    payload = json.loads(raw) if raw else {}
    return code, payload


def test_cli_repo_refresh_and_ctx_summarize(tmp_path: Path) -> None:
    source = tmp_path / "src" / "main.py"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("def v1():\n    return 1\n", encoding="utf-8")

    code, indexed = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "repo",
            "index",
            "--output",
            "state/repo_index.json",
            "--state",
            "state/repo_index.state.json",
        ]
    )
    assert code == 0
    assert indexed["metrics"]["files_total"] == 1

    source.write_text("def v2():\n    return 2\n", encoding="utf-8")
    code, refreshed = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "repo",
            "refresh",
            "--index",
            "state/repo_index.json",
            "--state",
            "state/repo_index.state.json",
        ]
    )
    assert code == 0
    assert refreshed["refresh"]["modified"] == 1

    code, summaries = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "ctx",
            "summarize",
            "--index",
            "state/repo_index.json",
            "--output",
            "state/context_summaries.json",
            "--cache",
            "state/context_summary_cache.json",
        ]
    )
    assert code == 0
    assert summaries["count"] >= 1


def test_cli_exec_plan_resume_requires_checkpoint(tmp_path: Path) -> None:
    plan = tmp_path / "state" / "cmd_plan.json"
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text(json.dumps({"blocked": False, "steps": [{"id": "step-001", "command": "echo ok"}]}), encoding="utf-8")

    code, payload = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "run",
            "exec-plan",
            "--plan",
            "state/cmd_plan.json",
            "--resume",
        ]
    )
    assert code == 1
    assert "checkpoint" in payload["error"]
