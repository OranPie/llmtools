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
    checkpoint_path: Path | None = None,
    resume: bool = False,
    max_retries: int = 0,
    retry_delay_ms: int = 200,
) -> dict:
    results: list[dict] = []
    root = root.resolve()
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
    if checkpoint_path is not None:
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)

    checkpoint = _load_checkpoint(checkpoint_path) if resume else {"completed": []}
    completed_ids = set(checkpoint.get("completed", [])) if isinstance(checkpoint.get("completed"), list) else set()
    resumed_skips = 0

    for step in steps:
        step_id = str(step.get("id", f"step-{len(results) + 1:03d}"))
        cmd = str(step.get("command", "")).strip()
        timeout_sec = int(step.get("timeout_sec", 120))
        if not cmd:
            continue
        if resume and step_id in completed_ids:
            resumed_skips += 1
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
                "attempt": 1,
            }
            results.append(result)
            _append_log(log_path, result)
            _mark_completed(checkpoint_path, checkpoint, step_id)
            continue

        result = _execute_step(cmd=cmd, root=root, timeout_sec=timeout_sec, step_id=step_id, started=started, attempt=1)
        attempt = 1
        while result["status"] in {"fail", "timeout"} and attempt <= max(0, max_retries):
            attempt += 1
            if retry_delay_ms > 0:
                time.sleep(retry_delay_ms / 1000.0)
            result = _execute_step(
                cmd=cmd,
                root=root,
                timeout_sec=timeout_sec,
                step_id=step_id,
                started=time.time(),
                attempt=attempt,
            )

        results.append(result)
        _append_log(log_path, result)
        if result["status"] == "ok":
            _mark_completed(checkpoint_path, checkpoint, step_id)
        else:
            _mark_failed(checkpoint_path, checkpoint, step_id, status=result["status"])
        if stop_on_fail and result["status"] in {"fail", "timeout"}:
            break

    summary = {
        "total_steps": len(results),
        "ok": sum(1 for item in results if item["status"] == "ok"),
        "fail": sum(1 for item in results if item["status"] == "fail"),
        "timeout": sum(1 for item in results if item["status"] == "timeout"),
        "skipped": sum(1 for item in results if item["status"] == "skipped"),
        "resumed_skips": resumed_skips,
    }
    payload = {"root": root.as_posix(), "dry_run": dry_run, "summary": summary, "steps": results}
    if checkpoint_path is not None:
        payload["checkpoint_path"] = checkpoint_path.as_posix()
    return payload


def _append_log(log_path: Path | None, result: dict) -> None:
    if log_path is None:
        return
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(result, ensure_ascii=False) + "\n")


def _execute_step(cmd: str, root: Path, timeout_sec: int, step_id: str, started: float, attempt: int) -> dict:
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
        return {
            "id": step_id,
            "command": cmd,
            "status": "ok" if completed.returncode == 0 else "fail",
            "exit_code": completed.returncode,
            "duration_ms": duration_ms,
            "stdout_preview": completed.stdout[:600],
            "stderr_preview": completed.stderr[:600],
            "stdout_bytes": len(completed.stdout.encode("utf-8", errors="ignore")),
            "stderr_bytes": len(completed.stderr.encode("utf-8", errors="ignore")),
            "attempt": attempt,
        }
    except subprocess.TimeoutExpired as exc:
        duration_ms = int((time.time() - started) * 1000)
        stdout = (exc.stdout or "")[:600]
        stderr = (exc.stderr or "")[:600]
        return {
            "id": step_id,
            "command": cmd,
            "status": "timeout",
            "exit_code": 124,
            "duration_ms": duration_ms,
            "stdout_preview": stdout,
            "stderr_preview": stderr,
            "stdout_bytes": len(stdout.encode("utf-8", errors="ignore")),
            "stderr_bytes": len(stderr.encode("utf-8", errors="ignore")),
            "attempt": attempt,
        }


def _load_checkpoint(path: Path | None) -> dict:
    if path is None or not path.exists():
        return {"completed": [], "last_failed": None}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"completed": [], "last_failed": None}
    if not isinstance(data, dict):
        return {"completed": [], "last_failed": None}
    if not isinstance(data.get("completed"), list):
        data["completed"] = []
    return data


def _mark_completed(path: Path | None, checkpoint: dict, step_id: str) -> None:
    completed = checkpoint.setdefault("completed", [])
    if not isinstance(completed, list):
        completed = []
        checkpoint["completed"] = completed
    if step_id not in completed:
        completed.append(step_id)
    checkpoint["last_failed"] = None
    if path is not None:
        path.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8")


def _mark_failed(path: Path | None, checkpoint: dict, step_id: str, status: str) -> None:
    checkpoint["last_failed"] = {"id": step_id, "status": status}
    if path is not None:
        path.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8")
