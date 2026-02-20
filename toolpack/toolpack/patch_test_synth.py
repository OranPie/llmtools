from __future__ import annotations

from datetime import datetime, timezone


def synthesize_patch_and_tests(goal: str, target_files: list[str] | None = None) -> dict:
    target_files = target_files or []
    goal_slug = goal.strip().replace("\n", " ")[:80]

    patch_preview = [
        f"# patch plan for: {goal_slug}",
        "# 1) modify implementation", 
        "# 2) keep behavior compatibility",
        "# 3) run targeted tests",
    ]

    test_preview = [
        "def test_generated_scenario():",
        "    # TODO: replace with concrete assertions",
        "    assert True",
    ]

    return {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "goal": goal,
        "target_files": target_files,
        "patch_preview": "\n".join(patch_preview),
        "test_preview": "\n".join(test_preview),
        "coverage_delta_required": True,
    }
