from __future__ import annotations

import glob
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

from .models import UploadResult


def locate_files(root: Path, patterns: list[str]) -> list[Path]:
    found: set[Path] = set()
    for pattern in patterns:
        for matched in glob.glob((root / pattern).as_posix(), recursive=True):
            path = Path(matched)
            if path.is_file():
                found.add(path)
    return sorted(found)


def upload_with_presigned_urls(
    files: list[Path],
    url_map: dict[str, str],
    method: str,
    retries: int,
    headers: dict[str, str] | None = None,
) -> dict:
    headers = headers or {}
    results: list[UploadResult] = []

    for path in files:
        key_candidates = [path.name, path.as_posix()]
        target_url = None
        for candidate in key_candidates:
            if candidate in url_map:
                target_url = url_map[candidate]
                break
        if target_url is None:
            results.append(UploadResult(source_path=path, url="", status_code=0, error="missing url mapping"))
            continue

        result = _upload_single(path=path, url=target_url, method=method, retries=retries, headers=headers)
        results.append(result)

    success = sum(1 for item in results if item.error is None and 200 <= item.status_code < 300)
    failed = len(results) - success
    return {
        "count": len(results),
        "success": success,
        "failed": failed,
        "results": [
            {
                "source_path": item.source_path.as_posix(),
                "url": item.url,
                "status_code": item.status_code,
                "error": item.error,
            }
            for item in results
        ],
    }


def _upload_single(path: Path, url: str, method: str, retries: int, headers: dict[str, str]) -> UploadResult:
    payload = path.read_bytes()
    last_error = None
    for attempt in range(retries + 1):
        request = urllib.request.Request(url=url, data=payload, method=method.upper())
        for key, value in headers.items():
            request.add_header(key, value)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                status = int(getattr(response, "status", 200))
                return UploadResult(source_path=path, url=url, status_code=status)
        except urllib.error.URLError as exc:
            last_error = str(exc)
            time.sleep(min(3, 0.25 * (2**attempt)))

    return UploadResult(source_path=path, url=url, status_code=0, error=last_error)


def load_url_map(path: Path) -> dict[str, str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("URL map 文件必须为 JSON 对象")
    cleaned = {}
    for key, value in data.items():
        if isinstance(key, str) and isinstance(value, str):
            cleaned[key] = value
    return cleaned
