from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class AgentPrompt:
    agent_id: str
    role: str
    prompt: str


DEFAULT_ROLES = [
    "architect",
    "implementer",
    "critic",
    "tester",
    "optimizer",
]


def build_subagent_prompts(
    goal: str,
    repo_summary: dict | None = None,
    num_agents: int = 4,
    creative: bool = True,
    brave_mode: bool = False,
) -> dict:
    if not goal.strip():
        raise ValueError("goal 不能为空")
    repo_summary = repo_summary or {}
    roles = DEFAULT_ROLES[: max(1, min(num_agents, len(DEFAULT_ROLES)))]

    prompts: list[dict] = []
    for idx, role in enumerate(roles, start=1):
        stance = _role_stance(role)
        creativity = "提出非直觉方案" if creative else "优先稳健方案"
        bravery = "允许更大改动并注明回滚点" if brave_mode else "限制改动范围并保守执行"
        prompt = (
            f"You are subagent-{idx} ({role}).\n"
            f"Goal: {goal}\n"
            f"Stance: {stance}\n"
            f"Creativity: {creativity}\n"
            f"Execution: {bravery}\n"
            "Return: concise plan + risks + verifications + commands."
        )
        prompts.append({"agent_id": f"agent-{idx:02d}", "role": role, "prompt": prompt})

    return {
        "goal": goal,
        "num_agents": len(prompts),
        "creative": creative,
        "brave_mode": brave_mode,
        "repo_summary": repo_summary,
        "prompts": prompts,
    }


def multiagent_check(reports: list[dict]) -> dict:
    if not reports:
        return {"count": 0, "consensus": [], "disagreements": [], "confidence": 0.0}

    token_bag: dict[str, int] = {}
    by_agent: dict[str, set[str]] = {}
    for report in reports:
        agent = str(report.get("agent_id", "unknown"))
        text = str(report.get("report", ""))
        tokens = set(_keywords(text))
        by_agent[agent] = tokens
        for token in tokens:
            token_bag[token] = token_bag.get(token, 0) + 1

    threshold = max(1, int(len(reports) * 0.6))
    consensus = sorted([k for k, v in token_bag.items() if v >= threshold])[:20]
    disagreements: list[dict] = []

    all_tokens = sorted(token_bag.keys())
    for token in all_tokens:
        present = [agent for agent, words in by_agent.items() if token in words]
        if 0 < len(present) < len(reports):
            disagreements.append({"keyword": token, "agents": present})
            if len(disagreements) >= 20:
                break

    confidence = round(len(consensus) / max(1, len(all_tokens)), 4)
    return {
        "count": len(reports),
        "consensus": consensus,
        "disagreements": disagreements,
        "confidence": confidence,
    }


def simulate_multiagent_run(goal: str, repo_summary: dict, num_agents: int, creative: bool, brave_mode: bool) -> dict:
    prompt_pack = build_subagent_prompts(
        goal=goal,
        repo_summary=repo_summary,
        num_agents=num_agents,
        creative=creative,
        brave_mode=brave_mode,
    )

    reports: list[dict] = []
    for prompt in prompt_pack["prompts"]:
        role = prompt["role"]
        report = _simulate_role_report(goal, role, brave_mode=brave_mode)
        reports.append({"agent_id": prompt["agent_id"], "role": role, "report": report})

    check = multiagent_check(reports)
    return {
        "goal": goal,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "prompt_pack": prompt_pack,
        "reports": reports,
        "check": check,
    }


def save_multiagent_result(result: dict, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path


def _role_stance(role: str) -> str:
    mapping = {
        "architect": "prioritize system decomposition and contracts",
        "implementer": "prioritize executable low-risk incremental changes",
        "critic": "prioritize finding hidden regressions and blind spots",
        "tester": "prioritize verification coverage and failure injection",
        "optimizer": "prioritize runtime/token/command cost reductions",
    }
    return mapping.get(role, "balanced")


def _simulate_role_report(goal: str, role: str, brave_mode: bool) -> str:
    base = {
        "architect": "Split mission into discover/decide/edit/verify/report DAG and add rollback points.",
        "implementer": "Generate patch plan with atomic steps, then apply with explicit safety checks.",
        "critic": "Stress-test assumptions, identify risky files, and validate policy constraints.",
        "tester": "Add focused tests around changed paths and run fast/critical checks first.",
        "optimizer": "Use index-driven search and command decomposition to reduce command retries.",
    }.get(role, "Provide balanced implementation strategy.")
    brave_line = (
        "Allow larger refactor batches with rollback checkpoints." if brave_mode else "Keep blast radius small with staged rollout."
    )
    return f"Goal={goal}. {base} {brave_line}"


def _keywords(text: str) -> list[str]:
    return [token.lower() for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,32}", text)]
