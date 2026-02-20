from __future__ import annotations

from pathlib import Path


def parse_frontmatter(skill_md_path: Path) -> dict:
    text = skill_md_path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        raise ValueError("SKILL.md 缺少 YAML frontmatter")
    parts = text.split("---", 2)
    if len(parts) < 3:
        raise ValueError("SKILL.md frontmatter 格式错误")
    block = parts[1]

    result: dict[str, str] = {}
    for raw_line in block.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        result[key.strip()] = value.strip().strip('"').strip("'")

    if "name" not in result or "description" not in result:
        raise ValueError("frontmatter 必须包含 name 与 description")
    return result


def generate_openai_yaml(skill_dir: Path, display_name: str | None = None, default_prompt: str | None = None) -> Path:
    skill_md = skill_dir / "SKILL.md"
    frontmatter = parse_frontmatter(skill_md)

    if display_name is None:
        display_name = frontmatter["name"].replace("-", " ").title()
    if default_prompt is None:
        default_prompt = f"Use {frontmatter['name']} skill for this task."

    short_description = frontmatter["description"]
    yaml_text = (
        f"display_name: \"{display_name}\"\n"
        f"short_description: \"{_escape_yaml(short_description)}\"\n"
        f"default_prompt: \"{_escape_yaml(default_prompt)}\"\n"
    )

    agents_dir = skill_dir / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    output_path = agents_dir / "openai.yaml"
    output_path.write_text(yaml_text, encoding="utf-8")
    return output_path


def _escape_yaml(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')
