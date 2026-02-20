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


def test_cli_mission_compile_run_and_emit(tmp_path: Path) -> None:
    code, plan = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "mission",
            "compile",
            "--goal",
            "improve runtime",
            "--output",
            "state/missions/demo.json",
        ]
    )
    assert code == 0
    assert plan["mission_id"]

    code, run = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "mission",
            "run",
            "--plan",
            "state/missions/demo.json",
            "--dry-run",
        ]
    )
    assert code == 0
    run_id = run["run_id"]

    code, emitted = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "evidence",
            "emit",
            "--run-id",
            run_id,
        ]
    )
    assert code == 0
    assert emitted["count"] >= 1

    code, route = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "router",
            "suggest",
            "--task-type",
            "improve runtime",
        ]
    )
    assert code == 0
    assert route["route"]


def test_cli_mission_resume_with_checkpoint(tmp_path: Path) -> None:
    code, plan = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "mission",
            "compile",
            "--goal",
            "resume mission",
            "--output",
            "state/missions/resume.json",
        ]
    )
    assert code == 0

    code, first = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "mission",
            "run",
            "--plan",
            "state/missions/resume.json",
            "--dry-run",
            "--checkpoint",
            "state/missions/resume.ckpt.json",
            "--max-nodes-per-run",
            "2",
        ]
    )
    assert code == 0
    assert first["status"] == "partial"

    code, resumed = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "mission",
            "run",
            "--plan",
            "state/missions/resume.json",
            "--dry-run",
            "--checkpoint",
            "state/missions/resume.ckpt.json",
            "--resume",
        ]
    )
    assert code == 0
    assert resumed["resumed"] is True
    assert resumed["status"] == "ok"
    assert resumed["run_id"] == first["run_id"]
