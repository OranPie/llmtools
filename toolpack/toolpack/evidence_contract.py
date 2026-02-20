from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def make_claim(
    text: str,
    confidence: float,
    files: list[str] | None = None,
    lines: list[int] | None = None,
    commands: list[str] | None = None,
    verification: list[str] | None = None,
) -> dict:
    return {
        "text": text,
        "confidence": round(float(confidence), 4),
        "files": files or [],
        "lines": lines or [],
        "commands": commands or [],
        "verification": verification or [],
    }


def emit_bundle(root: Path, run_id: str, claims: list[dict], output_path: Path | None = None) -> dict:
    output = output_path or (root / "state" / "evidence" / f"{run_id}.json")
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    bundle = {
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "claims": claims,
        "count": len(claims),
    }
    output.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"output_path": output.as_posix(), "count": len(claims), "bundle": bundle}


def claims_from_run_result(run_result: dict) -> list[dict]:
    claims: list[dict] = []
    status = str(run_result.get("status", "unknown"))
    confidence = 0.8 if status == "ok" else 0.4
    claims.append(
        make_claim(
            text=f"Mission ended with status={status}",
            confidence=confidence,
            files=[],
            lines=[],
            commands=run_result.get("executed_commands", []),
            verification=[run_result.get("verification", "not-run")],
        )
    )

    nodes = run_result.get("nodes", [])
    if isinstance(nodes, list) and nodes:
        ok_count = sum(1 for node in nodes if node.get("status") == "ok")
        claims.append(
            make_claim(
                text=f"Node completion: {ok_count}/{len(nodes)}",
                confidence=0.7 if ok_count == len(nodes) else 0.5,
                verification=["node_statuses"],
            )
        )
    return claims
