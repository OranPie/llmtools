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


def test_cli_agent_context_glyph(tmp_path: Path) -> None:
    code, prompts = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "agent",
            "prompts",
            "--goal",
            "improve coding",
            "--num-agents",
            "3",
            "--creative",
        ]
    )
    assert code == 0
    assert prompts["num_agents"] == 3

    code, saved = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "context",
            "save",
            "--name",
            "snap1",
            "--input",
            '{"k":1}',
        ]
    )
    assert code == 0
    assert saved["saved"] is True

    idx = tmp_path / "state" / "repo_index.json"
    idx.parent.mkdir(parents=True, exist_ok=True)
    idx.write_text(
        json.dumps({"files": [{"path": "a.py", "language": "python", "lines": 50, "complexity_hint": 2, "functions": 1, "classes": 0}]}),
        encoding="utf-8",
    )
    code, glyph = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "glyph",
            "map",
            "--index",
            "state/repo_index.json",
            "--render-lines",
        ]
    )
    assert code == 0
    assert glyph["count"] == 1
    assert glyph["glyph_lines"]

    skill_dir = tmp_path / "skills" / "demo-skill"
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text("# Demo Skill\n", encoding="utf-8")
    code, proposal = _run_cli(
        [
            "--root",
            tmp_path.as_posix(),
            "--json",
            "agent",
            "skill-improve",
            "--skill-dir",
            "skills/demo-skill",
            "--objective",
            "improve onboarding clarity",
        ]
    )
    assert code == 0
    assert proposal["skill_dir"].endswith("skills/demo-skill")
