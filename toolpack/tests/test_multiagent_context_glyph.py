import json
from pathlib import Path

from toolpack.context_store import list_contexts, load_context, save_context
from toolpack.glyph_map import build_glyph_map, render_glyph_lines
from toolpack.multiagent import build_subagent_prompts, multiagent_check, simulate_multiagent_run


def test_multiagent_prompts_and_check() -> None:
    prompts = build_subagent_prompts(
        goal="improve coding speed and accuracy",
        repo_summary={"files": 10},
        num_agents=4,
        creative=True,
        brave_mode=True,
    )
    assert prompts["num_agents"] == 4
    assert len(prompts["prompts"]) == 4

    run = simulate_multiagent_run(
        goal="improve coding speed and accuracy",
        repo_summary={"files": 10},
        num_agents=4,
        creative=True,
        brave_mode=False,
    )
    check = multiagent_check(run["reports"])
    assert check["count"] == 4
    assert "confidence" in check


def test_context_store_roundtrip(tmp_path: Path) -> None:
    saved = save_context(tmp_path, name="mission-a", payload={"goal": "ship", "steps": 3})
    assert saved["saved"] is True

    loaded = load_context(tmp_path, name="mission-a")
    assert loaded["payload"]["goal"] == "ship"

    listing = list_contexts(tmp_path)
    assert listing["count"] == 1


def test_glyph_map(tmp_path: Path) -> None:
    index = tmp_path / "idx.json"
    index.write_text(
        json.dumps(
            {
                "files": [
                    {
                        "path": "a.py",
                        "language": "python",
                        "lines": 200,
                        "complexity_hint": 6,
                        "functions": 3,
                        "classes": 1,
                    },
                    {
                        "path": "b.rs",
                        "language": "rust",
                        "lines": 1200,
                        "complexity_hint": 30,
                        "functions": 12,
                        "classes": 0,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    mapped = build_glyph_map(index, top=2)
    assert mapped["count"] == 2
    lines = render_glyph_lines(mapped)
    assert len(lines) == 2
    assert lines[0]
