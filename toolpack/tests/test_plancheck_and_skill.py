from pathlib import Path

from toolpack.run_checks import plancheck
from toolpack.skill_sync import generate_openai_yaml


def test_plancheck_and_skill_sync(tmp_path: Path) -> None:
    plan = tmp_path / "plan.md"
    plan.write_text(
        """
        Goal\nSuccess\nAudience\nScope\nConstraints\nCurrent State\nTradeoff\nInterface\nData Flow\nEdge\nTest\nRollout\nMigration\nAssumption\n        """,
        encoding="utf-8",
    )
    result = plancheck(plan)
    assert result["complete"]

    skill_dir = tmp_path / "skills" / "demo"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        """---
name: demo-skill
description: demo description
---
# Demo
""",
        encoding="utf-8",
    )
    yaml_path = generate_openai_yaml(skill_dir)
    assert yaml_path.exists()
