from __future__ import annotations

DEFAULT_POLICY = {
    "require_dry_run_before_edit": True,
    "block_destructive_commands": True,
    "destructive_patterns": [" rm -rf ", "git reset --hard", " :(){:|:&};:"],
    "confidence_floor": 0.6,
    "brave_mode": False,
}


def merge_policy(config: dict) -> dict:
    policy = dict(DEFAULT_POLICY)
    custom = config.get("policy", {}) if isinstance(config.get("policy", {}), dict) else {}
    policy.update(custom)
    return policy


def guard_mission(plan: dict, policy: dict) -> dict:
    violations: list[dict] = []
    nodes = plan.get("nodes", [])
    seen_types: set[str] = set()

    for node in nodes:
        node_id = str(node.get("id", "unknown"))
        node_type = str(node.get("type", "unknown"))

        if node_type == "edit" and policy.get("require_dry_run_before_edit", True):
            if "decide" not in seen_types:
                violations.append(
                    {
                        "node": node_id,
                        "rule": "require_dry_run_before_edit",
                        "message": "edit 节点前缺少策略/预演节点。",
                    }
                )

        if policy.get("block_destructive_commands", True):
            for tool in node.get("toolchain", []):
                lower = f" {str(tool).lower()} "
                for pattern in policy.get("destructive_patterns", []):
                    if pattern.strip() and pattern.lower() in lower:
                        violations.append(
                            {
                                "node": node_id,
                                "rule": "block_destructive_commands",
                                "message": f"检测到潜在破坏性工具链: {tool}",
                            }
                        )

        seen_types.add(node_type)

    return {
        "ok": len(violations) == 0,
        "violations": violations,
    }


def check_confidence(confidence: float, policy: dict) -> dict:
    floor = float(policy.get("confidence_floor", 0.6))
    return {"ok": confidence >= floor, "floor": floor, "confidence": confidence}
