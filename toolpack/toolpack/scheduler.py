from __future__ import annotations


def init_budget(token_limit: int, sec_limit: int, cmd_limit: int) -> dict:
    return {
        "token_used": 0,
        "sec_used": 0,
        "cmd_used": 0,
        "limits": {"token": token_limit, "sec": sec_limit, "cmd": cmd_limit},
        "burn_rate": {"token": 0.0, "sec": 0.0, "cmd": 0.0},
        "mode": "normal",
    }


def estimate_node_cost(node: dict) -> dict:
    cost = node.get("cost_estimate", {}) if isinstance(node, dict) else {}
    return {
        "token": int(cost.get("token", 500)),
        "sec": int(cost.get("sec", 2)),
        "cmd": int(cost.get("cmd", 1)),
    }


def apply_cost(budget: dict, token: int, sec: int, cmd: int) -> dict:
    budget["token_used"] += max(0, int(token))
    budget["sec_used"] += max(0, int(sec))
    budget["cmd_used"] += max(0, int(cmd))

    limits = budget["limits"]
    budget["burn_rate"] = {
        "token": _ratio(budget["token_used"], limits["token"]),
        "sec": _ratio(budget["sec_used"], limits["sec"]),
        "cmd": _ratio(budget["cmd_used"], limits["cmd"]),
    }
    budget["mode"] = decide_mode(budget)
    return budget


def decide_mode(budget: dict) -> str:
    rates = budget["burn_rate"]
    if any(rate >= 1.0 for rate in rates.values()):
        return "hard_stop"
    if any(rate >= 0.8 for rate in rates.values()):
        return "throttle"
    return "normal"


def should_stop(budget: dict) -> tuple[bool, str]:
    mode = decide_mode(budget)
    if mode == "hard_stop":
        return (True, "budget exceeded")
    return (False, mode)


def explain_budget(budget: dict) -> dict:
    return {
        "mode": budget.get("mode"),
        "burn_rate": budget.get("burn_rate"),
        "used": {
            "token": budget.get("token_used"),
            "sec": budget.get("sec_used"),
            "cmd": budget.get("cmd_used"),
        },
        "limits": budget.get("limits"),
    }


def _ratio(used: int, limit: int) -> float:
    limit = max(1, int(limit))
    return round(used / limit, 4)
