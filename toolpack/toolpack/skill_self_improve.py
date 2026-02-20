from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .file_ops import write_text_atomic


def propose_skill_improvements(skill_dir: Path, objective: str, include_commands: bool = True) -> dict:
    skill_md = skill_dir / "SKILL.md"
    refs_cmd = skill_dir / "references" / "commands.md"
    if not skill_md.exists():
        raise FileNotFoundError(f"SKILL.md 不存在: {skill_md}")

    skill_text = skill_md.read_text(encoding="utf-8")
    commands_text = refs_cmd.read_text(encoding="utf-8") if refs_cmd.exists() else ""

    suggestions: list[str] = []
    if "mission" not in skill_text:
        suggestions.append("Add mission workflow section for compile/run/status commands.")
    if "memory" not in skill_text:
        suggestions.append("Document memory store/query for self-improving workflows.")
    if "replay" not in skill_text:
        suggestions.append("Document replay save/run for deterministic debugging.")
    if include_commands and "router" not in commands_text:
        suggestions.append("Add router suggest/train examples in references/commands.md.")
    if "glyph" not in skill_text:
        suggestions.append("Add glyph map command usage for codebase situational awareness.")

    patch_section = _build_patch_section(objective=objective, suggestions=suggestions)
    return {
        "skill_dir": skill_dir.as_posix(),
        "objective": objective,
        "suggestions": suggestions,
        "patch_section": patch_section,
    }


def apply_skill_improvements(skill_dir: Path, proposal: dict, apply: bool = False) -> dict:
    skill_md = skill_dir / "SKILL.md"
    original = skill_md.read_text(encoding="utf-8")
    patch_section = proposal.get("patch_section", "")
    if not isinstance(patch_section, str) or not patch_section.strip():
        return {"applied": False, "reason": "empty patch section"}

    marker = "\n## Self Improvement\n"
    if marker in original:
        updated = original
    else:
        updated = original.rstrip() + marker + patch_section + "\n"

    result = write_text_atomic(
        root=skill_dir,
        relative_path="SKILL.md",
        content=updated,
        apply=apply,
        backup=True,
    )
    return {
        "applied": bool(apply),
        "result": result,
        "suggestions": proposal.get("suggestions", []),
    }


def _build_patch_section(objective: str, suggestions: list[str]) -> str:
    lines = [
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        f"Objective: {objective}",
        "",
        "Recommended updates:",
    ]
    if suggestions:
        for item in suggestions:
            lines.append(f"- {item}")
    else:
        lines.append("- No additional updates needed.")
    return "\n".join(lines)


def load_proposal(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("proposal file 必须是 JSON 对象")
    return data


def save_proposal(path: Path, proposal: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(proposal, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
