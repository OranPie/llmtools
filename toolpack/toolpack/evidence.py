from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .fs_utils import is_probably_text, iter_files, safe_read_text


def trace_claims(root: Path, claims: list[str], ignore_dirs: Iterable[str], max_evidence_per_claim: int = 5) -> dict:
    results: list[dict] = []

    for claim in claims:
        keywords = [part.lower() for part in claim.replace("，", " ").split() if part.strip()]
        evidences: list[dict] = []
        for path in iter_files(root, ignore_dirs):
            if len(evidences) >= max_evidence_per_claim:
                break
            if not is_probably_text(path):
                continue
            text = safe_read_text(path)
            if text is None:
                continue
            lines = text.splitlines()
            for line_no, line in enumerate(lines, start=1):
                lower = line.lower()
                if keywords and all(keyword in lower for keyword in keywords):
                    evidences.append(
                        {
                            "path": path.relative_to(root).as_posix(),
                            "line": line_no,
                            "snippet": line.strip(),
                        }
                    )
                    if len(evidences) >= max_evidence_per_claim:
                        break

        results.append({"claim": claim, "evidence": evidences, "matched": len(evidences) > 0})

    return {"root": root.as_posix(), "results": results}
