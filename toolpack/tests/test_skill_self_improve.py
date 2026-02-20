from pathlib import Path

from toolpack.skill_self_improve import apply_skill_improvements, propose_skill_improvements


def test_skill_self_improve_propose_apply(tmp_path: Path) -> None:
    skill_dir = tmp_path / "skills" / "demo"
    (skill_dir / "references").mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        """---
name: demo
description: demo skill
---

# Demo

## Key Commands
- ctx budget
""",
        encoding="utf-8",
    )
    (skill_dir / "references" / "commands.md").write_text("# Commands\n", encoding="utf-8")

    proposal = propose_skill_improvements(skill_dir=skill_dir, objective="self improve")
    assert proposal["suggestions"]

    dry = apply_skill_improvements(skill_dir=skill_dir, proposal=proposal, apply=False)
    assert dry["applied"] is False

    applied = apply_skill_improvements(skill_dir=skill_dir, proposal=proposal, apply=True)
    assert applied["applied"] is True
    content = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    assert "## Self Improvement" in content
