from __future__ import annotations

from pathlib import Path

REQUIRED_KEYWORDS = {
    "goal": ["goal", "目标", "目的"],
    "success_criteria": ["success", "验收", "成功标准"],
    "audience": ["audience", "受众"],
    "scope": ["scope", "范围"],
    "constraints": ["constraints", "约束"],
    "current_state": ["current state", "现状"],
    "tradeoffs": ["tradeoff", "取舍"],
    "interfaces": ["interface", "api", "接口"],
    "data_flow": ["data flow", "数据流"],
    "edge_cases": ["edge", "异常", "失败模式"],
    "testing": ["test", "测试"],
    "rollout": ["rollout", "发布", "监控"],
    "migration": ["migration", "兼容"],
    "assumptions": ["assumption", "假设"],
}


def plancheck(plan_path: Path) -> dict:
    text = plan_path.read_text(encoding="utf-8").lower()
    missing: list[str] = []
    hit_map: dict[str, bool] = {}

    for field, keywords in REQUIRED_KEYWORDS.items():
        hit = any(keyword in text for keyword in keywords)
        hit_map[field] = hit
        if not hit:
            missing.append(field)

    return {
        "plan_path": plan_path.as_posix(),
        "complete": len(missing) == 0,
        "missing": missing,
        "checked_fields": hit_map,
    }
