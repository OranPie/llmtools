from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path


def run_stepwise(
    steps: list[dict],
    root: Path,
    stop_on_fail: bool = True,
    dry_run: bool = False,
    log_path: Path | None = None,
) -> dict:
    results: list[dict] = []
    root = root.resolve()
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)

    for step in steps:
        step_id = str(step.get("id", f"step-{len(results) + 1:03d}"))
        cmd = str(step.get("command", "")).strip()
        timeout_sec = int(step.get("timeout_sec", 120))
        if not cmd:
            continue

        started = time.time()
        if dry_run:
            result = {
                "id": step_id,
                "command": cmd,
                "status": "skipped",
                "exit_code": 0,
                "duration_ms": 0,
                "stdout_preview": "",
                "stderr_preview": "",
                "stdout_bytes": 0,
                "stderr_bytes": 0,
            }
            results.append(result)
            _append_log(log_path, result)
            continue

        try:
            completed = subprocess.run(
                ["bash", "-lc", cmd],
                cwd=root.as_posix(),
                capture_output=True,
                text=True,
                timeout=timeout_sec,
                check=False,
            )
            duration_ms = int((time.time() - started) * 1000)
            result = {
                "id": step_id,
                "command": cmd,
                "status": "ok" if completed.returncode == 0 else "fail",
                "exit_code": completed.returncode,
                "duration_ms": duration_ms,
                "stdout_preview": completed.stdout[:600],
                "stderr_preview": completed.stderr[:600],
                "stdout_bytes": len(completed.stdout.encode("utf-8", errors="ignore")),
                "stderr_bytes": len(completed.stderr.encode("utf-8", errors="ignore")),
            }
        except subprocess.TimeoutExpired as exc:
            duration_ms = int((time.time() - started) * 1000)
            stdout = (exc.stdout or "")[:600]
            stderr = (exc.stderr or "")[:600]
            result = {
                "id": step_id,
                "command": cmd,
                "status": "timeout",
                "exit_code": 124,
                "duration_ms": duration_ms,
                "stdout_preview": stdout,
                "stderr_preview": stderr,
                "stdout_bytes": len(stdout.encode("utf-8", errors="ignore")),
                "stderr_bytes": len(stderr.encode("utf-8", errors="ignore")),
            }

        results.append(result)
        _append_log(log_path, result)
        if stop_on_fail and result["status"] in {"fail", "timeout"}:
            break

    summary = {
        "total_steps": len(results),
        "ok": sum(1 for item in results if item["status"] == "ok"),
        "fail": sum(1 for item in results if item["status"] == "fail"),
        "timeout": sum(1 for item in results if item["status"] == "timeout"),
        "skipped": sum(1 for item in results if item["status"] == "skipped"),
    }
    return {"root": root.as_posix(), "dry_run": dry_run, "summary": summary, "steps": results}


def _append_log(log_path: Path | None, result: dict) -> None:
    if log_path is None:
        return
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(result, ensure_ascii=False) + "\n")
