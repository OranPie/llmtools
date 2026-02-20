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


def test_emit_protocol_wraps_result(tmp_path: Path) -> None:
    code, payload = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "--emit-protocol",
            "--session-id",
            "sess-demo",
            "ctx",
            "budget",
        ]
    )
    assert code == 0
    assert "protocol" in payload
    assert "result" in payload
    assert payload["protocol"]["session_id"] == "sess-demo"
    assert "TASK_SUBMIT" in payload["protocol"]["states"]
    assert "TOOL_PLAN" in payload["protocol"]["states"]
    assert "FINAL_RESPONSE" in payload["protocol"]["states"]
    assert Path(payload["protocol"]["path"]).exists()


def test_broker_llm_escalation_request(tmp_path: Path) -> None:
    index = tmp_path / "state" / "repo_index.json"
    index.parent.mkdir(parents=True, exist_ok=True)
    index.write_text(
        json.dumps({"files": [{"path": f"f{i}.py", "language": "python", "lines": 20} for i in range(220)]}),
        encoding="utf-8",
    )
    code, payload = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "--emit-protocol",
            "--allow-llm",
            "agent",
            "check",
            "--goal",
            "design cross module optimization",
            "--num-agents",
            "3",
        ]
    )
    assert code == 0
    protocol = payload["protocol"]
    assert protocol["escalation"]["needed"] is True
    assert "LLM_ESCALATE_REQUEST" in protocol["states"]
