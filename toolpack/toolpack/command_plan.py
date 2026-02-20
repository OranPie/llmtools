from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class CommandRiskReport:
    length_chars: int
    line_count: int
    step_candidates: int
    quote_balance_ok: bool
    heredoc_detected: bool
    risk_level: str
    reasons: list[str]
    suggestions: list[str]


def analyze_command(command: str, max_chars: int = 800, max_lines: int = 40) -> CommandRiskReport:
    length_chars = len(command)
    line_count = command.count("\n") + 1 if command else 0
    quote_balance_ok = _has_balanced_quotes(command)
    heredoc_detected = bool(re.search(r"<<\s*-?\s*['\"]?[A-Za-z0-9_]+['\"]?", command))
    segments = split_into_steps(command, max_chars=max_chars, max_lines=max_lines)
    step_candidates = len(segments)

    reasons: list[str] = []
    suggestions: list[str] = []
    risk_level = "low"

    if not quote_balance_ok:
        reasons.append("检测到未闭合引号，命令可能无法被 shell 正确解析。")
        suggestions.append("优先使用 argv/分步执行，避免手写复杂引号。")
        risk_level = "high"

    if heredoc_detected:
        reasons.append("检测到 heredoc，用于大文本写文件时容易出现边界/引号问题。")
        suggestions.append("改用 `toolpack file write` 或 `toolpack file render`。")
        if risk_level != "high":
            risk_level = "medium"

    if length_chars > max_chars:
        reasons.append(f"命令长度 {length_chars} 超过阈值 {max_chars}。")
        suggestions.append("使用 `toolpack run plan-cmd` 先拆分再执行。")
        risk_level = "high"

    if line_count > max_lines:
        reasons.append(f"命令行数 {line_count} 超过阈值 {max_lines}。")
        suggestions.append("按步骤拆分命令，每步保持小而可重试。")
        risk_level = "high"

    if step_candidates >= 10 and risk_level == "low":
        reasons.append("控制符链路较长，建议分段执行以减少重试成本。")
        suggestions.append("启用 step-wise 执行并记录 JSONL 日志。")
        risk_level = "medium"

    if not reasons:
        reasons.append("命令复杂度在安全阈值内。")
        suggestions.append("可直接执行，或按需生成执行计划。")

    return CommandRiskReport(
        length_chars=length_chars,
        line_count=line_count,
        step_candidates=step_candidates,
        quote_balance_ok=quote_balance_ok,
        heredoc_detected=heredoc_detected,
        risk_level=risk_level,
        reasons=reasons,
        suggestions=suggestions,
    )


def split_into_steps(command: str, max_chars: int = 800, max_lines: int = 40) -> list[dict]:
    raw_segments = _split_shell_segments(command)
    planned: list[dict] = []
    step_id = 1
    for segment in raw_segments:
        command_text = segment["command"].strip()
        if not command_text:
            continue
        chunks = _chunk_segment(command_text, max_chars=max_chars, max_lines=max_lines)
        for chunk in chunks:
            planned.append(
                {
                    "id": f"step-{step_id:03d}",
                    "title": f"Execute segment {step_id}",
                    "command": chunk.strip(),
                    "operator_before": segment["operator_before"],
                    "timeout_sec": 120,
                }
            )
            step_id += 1
    return planned


def plan_command(command: str, max_chars: int = 800, max_lines: int = 40, strict: bool = True) -> dict:
    report = analyze_command(command, max_chars=max_chars, max_lines=max_lines)
    steps = split_into_steps(command, max_chars=max_chars, max_lines=max_lines)

    blocked = False
    if strict and report.risk_level == "high":
        blocked = True
    if strict and not report.quote_balance_ok:
        blocked = True

    return {
        "command": command,
        "strict": strict,
        "max_chars": max_chars,
        "max_lines": max_lines,
        "blocked": blocked,
        "risk": report.__dict__,
        "steps": steps,
    }


def load_plan(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("计划文件必须为 JSON 对象。")
    steps = data.get("steps")
    if not isinstance(steps, list):
        raise ValueError("计划文件缺少 steps 数组。")
    return data


def _split_shell_segments(command: str) -> list[dict]:
    segments: list[dict] = []
    buf: list[str] = []
    operator_before = "START"
    in_single = False
    in_double = False
    escape = False
    i = 0

    def flush() -> None:
        text = "".join(buf).strip()
        if text:
            segments.append({"operator_before": operator_before, "command": text})
        buf.clear()

    while i < len(command):
        ch = command[i]
        if escape:
            buf.append(ch)
            escape = False
            i += 1
            continue

        if ch == "\\":
            buf.append(ch)
            escape = True
            i += 1
            continue

        if ch == "'" and not in_double:
            in_single = not in_single
            buf.append(ch)
            i += 1
            continue

        if ch == '"' and not in_single:
            in_double = not in_double
            buf.append(ch)
            i += 1
            continue

        if not in_single and not in_double:
            if command.startswith("&&", i):
                flush()
                operator_before = "&&"
                i += 2
                continue
            if command.startswith("||", i):
                flush()
                operator_before = "||"
                i += 2
                continue
            if ch in {";", "|", "\n"}:
                flush()
                operator_before = ch
                i += 1
                continue

        buf.append(ch)
        i += 1

    flush()
    return segments


def _chunk_segment(command: str, max_chars: int, max_lines: int) -> list[str]:
    if len(command) <= max_chars and (command.count("\n") + 1) <= max_lines:
        return [command]

    chunks: list[str] = []
    current: list[str] = []
    current_chars = 0
    current_lines = 0
    for line in command.splitlines():
        line_cost = len(line) + 1
        if current and (current_chars + line_cost > max_chars or current_lines + 1 > max_lines):
            chunks.append("\n".join(current))
            current = []
            current_chars = 0
            current_lines = 0
        current.append(line)
        current_chars += line_cost
        current_lines += 1

    if current:
        chunks.append("\n".join(current))

    if not chunks:
        return [command]
    return chunks


def _has_balanced_quotes(command: str) -> bool:
    in_single = False
    in_double = False
    escape = False
    for ch in command:
        if escape:
            escape = False
            continue
        if ch == "\\":
            escape = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
    return not in_single and not in_double
