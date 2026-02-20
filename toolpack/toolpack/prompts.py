from __future__ import annotations

from pathlib import Path

DEFAULT_TEMPLATES = {
    "coding": (
        "你是一名高效代码代理。\n"
        "目标: {goal}\n"
        "约束: {constraints}\n"
        "验收标准: {acceptance}\n"
        "上下文预算: {context_budget}\n"
        "请先给出最小可行实现，再给可选优化。"
    ),
    "review": (
        "请进行代码审查，优先找风险与回归。\n"
        "目标: {goal}\n"
        "关注点: {constraints}\n"
        "输出: 严重性排序 + 文件行号 + 修复建议。"
    ),
    "refactor": (
        "请进行结构化重构。\n"
        "目标: {goal}\n"
        "不可破坏: {constraints}\n"
        "验收: {acceptance}\n"
        "要求先 dry-run 变更摘要，再应用。"
    ),
    "tests": (
        "请为以下目标生成测试。\n"
        "目标: {goal}\n"
        "边界/异常: {constraints}\n"
        "通过标准: {acceptance}"
    ),
}


def compose_prompt(
    template_name: str,
    goal: str,
    constraints: str,
    acceptance: str,
    context_budget: str,
    template_dir: Path | None = None,
) -> dict:
    template_text = _load_template(template_name, template_dir)
    rendered = template_text.format(
        goal=goal,
        constraints=constraints,
        acceptance=acceptance,
        context_budget=context_budget,
    )
    return {
        "template": template_name,
        "rendered": rendered,
    }


def _load_template(template_name: str, template_dir: Path | None) -> str:
    if template_dir is not None:
        template_file = template_dir / f"{template_name}.md"
        if template_file.exists():
            return template_file.read_text(encoding="utf-8")

    if template_name not in DEFAULT_TEMPLATES:
        available = ", ".join(sorted(DEFAULT_TEMPLATES))
        raise ValueError(f"未知模板: {template_name}，可选: {available}")
    return DEFAULT_TEMPLATES[template_name]
