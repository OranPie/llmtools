from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def trace_path(root: Path, run_id: str) -> Path:
    return (root / "state" / "replay" / f"{run_id}.jsonl").resolve()


def append_event(root: Path, run_id: str, event: dict) -> Path:
    path = trace_path(root, run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(event)
    payload.setdefault("ts", datetime.now(timezone.utc).isoformat())
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
    return path


def save_trace(root: Path, run_id: str) -> dict:
    path = trace_path(root, run_id)
    if not path.exists():
        return {"run_id": run_id, "exists": False, "path": path.as_posix()}
    text = path.read_text(encoding="utf-8", errors="replace")
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return {"run_id": run_id, "exists": True, "path": path.as_posix(), "sha256": sha, "lines": len(text.splitlines())}


def replay_trace(root: Path, trace_file: Path, dry_run: bool = True) -> dict:
    if not trace_file.exists():
        raise FileNotFoundError(f"trace 不存在: {trace_file}")

    results: list[dict] = []
    lines = trace_file.read_text(encoding="utf-8", errors="replace").splitlines()
    for i, line in enumerate(lines, start=1):
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        command = event.get("command")
        if not isinstance(command, str) or not command.strip():
            continue

        if dry_run:
            results.append({"line": i, "command": command, "status": "skipped", "exit_code": 0})
            continue

        completed = subprocess.run(
            ["bash", "-lc", command],
            cwd=root.as_posix(),
            capture_output=True,
            text=True,
            check=False,
        )
        results.append(
            {
                "line": i,
                "command": command,
                "status": "ok" if completed.returncode == 0 else "fail",
                "exit_code": completed.returncode,
                "stdout_hash": hashlib.sha256(completed.stdout.encode("utf-8", errors="ignore")).hexdigest(),
                "stderr_hash": hashlib.sha256(completed.stderr.encode("utf-8", errors="ignore")).hexdigest(),
            }
        )

    return {
        "trace": trace_file.as_posix(),
        "dry_run": dry_run,
        "count": len(results),
        "results": results,
    }
