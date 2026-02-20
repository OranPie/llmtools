from __future__ import annotations

import argparse
import uuid
from pathlib import Path
from typing import Any, Callable

from ..multiagent import build_subagent_prompts
from .protocol import ProtocolMessage, build_message, protocol_log_path, write_protocol_log


Executor = Callable[[argparse.Namespace, Path, dict, list[str]], dict]


def run_with_broker(
    *,
    args: argparse.Namespace,
    root: Path,
    config: dict,
    ignore_dirs: list[str],
    executor: Executor,
) -> dict:
    broker = ToolpackBroker(
        root=root,
        config=config,
        session_id=getattr(args, "session_id", None),
        emit_protocol=bool(getattr(args, "emit_protocol", False)),
        allow_llm=bool(getattr(args, "allow_llm", False)),
    )
    return broker.handle(args=args, ignore_dirs=ignore_dirs, executor=executor)


class ToolpackBroker:
    def __init__(
        self,
        *,
        root: Path,
        config: dict,
        session_id: str | None = None,
        emit_protocol: bool = False,
        allow_llm: bool = False,
    ) -> None:
        self.root = root
        self.config = config
        self.session_id = session_id or uuid.uuid4().hex[:12]
        self.emit_protocol = emit_protocol
        self.allow_llm = allow_llm
        broker_cfg = config.get("broker", {}) if isinstance(config.get("broker", {}), dict) else {}
        llm_cfg = broker_cfg.get("llm_escalation", {}) if isinstance(broker_cfg.get("llm_escalation", {}), dict) else {}
        self.enabled = bool(broker_cfg.get("enabled", True))
        self.llm_cfg = {
            "enabled": bool(llm_cfg.get("enabled", True)),
            "confidence_threshold": float(llm_cfg.get("confidence_threshold", 0.65)),
            "max_local_files": int(llm_cfg.get("max_local_files", 150)),
            "stale_after_hours": int(llm_cfg.get("stale_after_hours", 24)),
        }
        self.messages: list[ProtocolMessage] = []
        self.protocol_path = protocol_log_path(self.root, self.session_id)

    def handle(self, *, args: argparse.Namespace, ignore_dirs: list[str], executor: Executor) -> dict:
        if not self.enabled:
            return executor(args, self.root, self.config, ignore_dirs)

        command = str(getattr(args, "command", "unknown"))
        subcommand = _infer_subcommand(args, command)
        intent = _intent_for(command, subcommand)
        budget = _infer_budget(args)
        context_refs = _context_refs(self.root)
        task_payload = _task_payload(args)

        task_message = self._record(
            build_message(
                session_id=self.session_id,
                sender="user",
                intent="TASK_SUBMIT",
                payload={
                    "command": command,
                    "subcommand": subcommand,
                    "intent": intent,
                    "task": task_payload,
                },
                context_refs=context_refs,
                budget=budget,
                trace={"state": "submitted"},
            )
        )

        plan_payload = {
            "intent": intent,
            "steps": _tool_plan(command, subcommand),
            "executor": "local-first",
        }
        plan_message = self._record(
            build_message(
                session_id=self.session_id,
                sender="toolpack",
                intent="TOOL_PLAN",
                parent_id=task_message.message_id,
                payload=plan_payload,
                context_refs=context_refs,
                budget=budget,
                trace={"state": "planned"},
            )
        )

        escalation = self._llm_escalation(command=command, subcommand=subcommand, intent=intent, args=args)
        last_parent = plan_message.message_id
        if escalation.get("needed"):
            llm_payload = {
                "decision": escalation,
                "allowed": self.allow_llm,
            }
            if self.allow_llm:
                llm_payload["prompt_pack"] = _build_prompt_pack(command, subcommand, args, self.config, self.root)
            llm_message = self._record(
                build_message(
                    session_id=self.session_id,
                    sender="toolpack",
                    intent="LLM_ESCALATE_REQUEST",
                    parent_id=plan_message.message_id,
                    payload=llm_payload,
                    context_refs=context_refs,
                    budget=budget,
                    trace={"state": "escalation"},
                )
            )
            last_parent = llm_message.message_id

        try:
            result = executor(args, self.root, self.config, ignore_dirs)
        except Exception as exc:
            self._record(
                build_message(
                    session_id=self.session_id,
                    sender="toolpack",
                    intent="FINAL_RESPONSE",
                    parent_id=last_parent,
                    payload={"status": "fail", "error": str(exc)},
                    context_refs=context_refs,
                    budget=budget,
                    trace={"state": "completed"},
                )
            )
            raise

        self._record(
            build_message(
                session_id=self.session_id,
                sender="toolpack",
                intent="FINAL_RESPONSE",
                parent_id=last_parent,
                payload={"status": "ok", "summary": _result_summary(result)},
                context_refs=context_refs,
                budget=budget,
                trace={"state": "completed"},
            )
        )

        if not self.emit_protocol:
            return result

        return {
            "result": result,
            "protocol": {
                "session_id": self.session_id,
                "path": self.protocol_path.as_posix(),
                "message_count": len(self.messages),
                "states": [message.intent for message in self.messages],
                "escalation": escalation,
            },
        }

    def _record(self, message: ProtocolMessage) -> ProtocolMessage:
        write_protocol_log(self.root, message)
        self.messages.append(message)
        return message

    def _llm_escalation(self, *, command: str, subcommand: str | None, intent: str, args: argparse.Namespace) -> dict:
        if not self.llm_cfg["enabled"]:
            return {"needed": False, "confidence": 0.0, "threshold": self.llm_cfg["confidence_threshold"], "reasons": []}

        confidence = 0.15
        reasons: list[str] = []
        if command in {"edit", "ast"}:
            confidence += 0.35
            reasons.append("structural_edit")
        if command in {"mission", "agent", "prompt"}:
            confidence += 0.3
            reasons.append("planning_or_reasoning")
        if command == "search" and hasattr(args, "query") and isinstance(args.query, str) and len(args.query.split()) >= 6:
            confidence += 0.15
            reasons.append("long_query")
        if intent in {"summarize", "plan"}:
            confidence += 0.1
            reasons.append("semantic_compression")
        if subcommand in {"index", "pack"}:
            confidence -= 0.1
            reasons.append("local_tool_good_fit")

        freshness = _repo_index_freshness(self.root)
        if freshness["files"] > self.llm_cfg["max_local_files"]:
            confidence += 0.2
            reasons.append("large_codebase")
        if freshness["stale"]:
            confidence += 0.05
            reasons.append("stale_index")

        confidence = max(0.0, min(1.0, round(confidence, 4)))
        threshold = self.llm_cfg["confidence_threshold"]
        needed = confidence >= threshold
        return {
            "needed": needed,
            "confidence": confidence,
            "threshold": threshold,
            "reasons": reasons,
            "index_freshness": freshness,
        }


def _build_prompt_pack(command: str, subcommand: str | None, args: argparse.Namespace, config: dict, root: Path) -> dict:
    agent_cfg = config.get("agent", {}) if isinstance(config.get("agent", {}), dict) else {}
    goal = str(getattr(args, "goal", "")).strip() or f"{command}:{subcommand or 'run'}"
    return build_subagent_prompts(
        goal=goal,
        repo_summary={"root": root.as_posix(), "command": command, "subcommand": subcommand},
        num_agents=int(getattr(args, "num_agents", agent_cfg.get("default_num_agents", 4))),
        creative=bool(getattr(args, "creative", agent_cfg.get("creative", True))),
        brave_mode=bool(getattr(args, "brave_mode", agent_cfg.get("brave_mode", False))),
    )


def _context_refs(root: Path) -> list[str]:
    refs: list[str] = []
    candidate = root / "state" / "repo_index.json"
    if candidate.exists():
        refs.append(candidate.as_posix())
    return refs


def _infer_budget(args: argparse.Namespace) -> dict[str, Any]:
    budget: dict[str, Any] = {}
    for key in ["budget_token", "budget_sec", "budget_cmd"]:
        value = getattr(args, key, None)
        if value is not None:
            budget[key] = value
    return budget


def _task_payload(args: argparse.Namespace) -> dict[str, Any]:
    data: dict[str, Any] = {}
    for key, value in vars(args).items():
        if key in {"json", "emit_protocol"}:
            continue
        if key in {"root", "config"}:
            continue
        if value is None:
            continue
        if isinstance(value, (str, int, float, bool, list)):
            data[key] = value
    return data


def _tool_plan(command: str, subcommand: str | None) -> list[dict[str, Any]]:
    mapping: dict[tuple[str, str | None], list[str]] = {
        ("repo", "index"): ["scan.files", "extract.symbols", "write.index"],
        ("search", "hybrid"): ["load.index", "hybrid.search", "rank.results"],
        ("edit", "plan"): ["load.rules", "build.plan", "write.plan"],
        ("edit", "apply"): ["load.plan", "validate.conflicts", "apply.patch"],
        ("mission", "run"): ["guard.policy", "route.tools", "collect.evidence"],
        ("agent", "check"): ["build.prompts", "simulate.reports", "compute.consensus"],
    }
    steps = mapping.get((command, subcommand))
    if steps is None:
        steps = ["dispatch.local"]
    return [{"step": item, "owner": "toolpack"} for item in steps]


def _intent_for(command: str, subcommand: str | None) -> str:
    if command in {"repo", "ctx"}:
        return "index"
    if command in {"search", "code"}:
        return "search"
    if command in {"edit", "ast", "file"}:
        return "edit"
    if command in {"mission", "router"}:
        return "plan"
    if command in {"prompt", "evidence"}:
        return "summarize"
    if command in {"agent"}:
        return "escalate_llm"
    if command in {"memory", "context", "replay", "log"}:
        return "record"
    if command == "fetch":
        return "fetch"
    if command == "upload":
        return "upload"
    if subcommand:
        return subcommand
    return command


def _infer_subcommand(args: argparse.Namespace, command_group: str) -> str | None:
    lookup = {
        "ctx": "ctx_cmd",
        "repo": "repo_cmd",
        "code": "code_cmd",
        "ast": "ast_cmd",
        "evidence": "evidence_cmd",
        "prompt": "prompt_cmd",
        "mission": "mission_cmd",
        "memory": "memory_cmd",
        "replay": "replay_cmd",
        "router": "router_cmd",
        "agent": "agent_cmd",
        "glyph": "glyph_cmd",
        "context": "context_cmd",
        "search": "search_cmd",
        "edit": "edit_cmd",
        "file": "file_cmd",
        "run": "run_cmd",
        "skill": "skill_cmd",
        "log": "log_cmd",
    }
    key = lookup.get(command_group)
    if key is None:
        return None
    value = getattr(args, key, None)
    return str(value) if value is not None else None


def _repo_index_freshness(root: Path) -> dict[str, Any]:
    index_path = root / "state" / "repo_index.json"
    if not index_path.exists():
        return {"exists": False, "files": 0, "age_hours": None, "stale": True}
    try:
        data = index_path.read_text(encoding="utf-8")
        import json

        payload = json.loads(data)
        files = payload.get("files", []) if isinstance(payload.get("files"), list) else []
        import time

        age_hours = round((time.time() - index_path.stat().st_mtime) / 3600, 2)
        return {"exists": True, "files": len(files), "age_hours": age_hours, "stale": age_hours >= 24}
    except Exception:  # noqa: BLE001
        return {"exists": True, "files": 0, "age_hours": None, "stale": True}


def _result_summary(result: dict) -> dict:
    summary: dict[str, Any] = {}
    if not isinstance(result, dict):
        return summary
    for key in ["status", "count", "files_changed", "files_scanned", "verification", "applied"]:
        if key in result:
            summary[key] = result[key]
    if "hits" in result and isinstance(result["hits"], list):
        summary["hits"] = len(result["hits"])
    if "changes" in result and isinstance(result["changes"], list):
        summary["changes"] = len(result["changes"])
    return summary
