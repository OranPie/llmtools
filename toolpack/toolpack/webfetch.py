from __future__ import annotations

import asyncio
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

from .models import FetchResult


def fetch_urls(
    urls: list[str],
    output_dir: Path,
    timeout_seconds: int,
    retries: int,
    concurrency: int,
    headers: dict[str, str] | None = None,
) -> dict:
    headers = headers or {}
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        import httpx  # type: ignore

        return asyncio.run(
            _fetch_httpx(
                urls=urls,
                output_dir=output_dir,
                timeout_seconds=timeout_seconds,
                retries=retries,
                concurrency=concurrency,
                headers=headers,
                httpx=httpx,
            )
        )
    except ModuleNotFoundError:
        results = [
            _fetch_with_urllib(url=url, output_dir=output_dir, timeout_seconds=timeout_seconds, retries=retries, headers=headers)
            for url in urls
        ]
        return {
            "backend": "urllib",
            "count": len(results),
            "results": [_result_to_dict(r) for r in results],
        }


async def _fetch_httpx(urls, output_dir, timeout_seconds, retries, concurrency, headers, httpx):
    semaphore = asyncio.Semaphore(max(1, concurrency))

    async def worker(url: str) -> FetchResult:
        async with semaphore:
            last_error = None
            async with httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=True, headers=headers) as client:
                for attempt in range(retries + 1):
                    try:
                        response = await client.get(url)
                        filename = _safe_filename(url)
                        target = output_dir / filename
                        target.write_bytes(response.content)
                        return FetchResult(url=url, status_code=response.status_code, output_path=target)
                    except Exception as exc:  # noqa: BLE001
                        last_error = str(exc)
                        await asyncio.sleep(min(3, 0.25 * (2**attempt)))
            return FetchResult(url=url, status_code=0, output_path=None, error=last_error)

    results = await asyncio.gather(*(worker(url) for url in urls))
    return {
        "backend": "httpx",
        "count": len(results),
        "results": [_result_to_dict(r) for r in results],
    }


def _fetch_with_urllib(url: str, output_dir: Path, timeout_seconds: int, retries: int, headers: dict[str, str]) -> FetchResult:
    last_error = None
    for attempt in range(retries + 1):
        request = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                data = response.read()
                filename = _safe_filename(url)
                target = output_dir / filename
                target.write_bytes(data)
                status = getattr(response, "status", 200)
                return FetchResult(url=url, status_code=int(status), output_path=target)
        except urllib.error.URLError as exc:
            last_error = str(exc)
            time.sleep(min(3, 0.25 * (2**attempt)))
    return FetchResult(url=url, status_code=0, output_path=None, error=last_error)


def load_urls_from_file(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    lines = [line.strip() for line in text.splitlines()]
    return [line for line in lines if line and not line.startswith("#")]


def parse_headers(header_pairs: list[str]) -> dict[str, str]:
    headers: dict[str, str] = {}
    for pair in header_pairs:
        if ":" not in pair:
            continue
        key, value = pair.split(":", 1)
        headers[key.strip()] = value.strip()
    return headers


def _safe_filename(url: str) -> str:
    safe = url.replace("https://", "").replace("http://", "").replace("/", "_")
    safe = safe.replace("?", "_").replace("&", "_").replace("=", "-")
    return f"{safe}.bin"


def _result_to_dict(result: FetchResult) -> dict:
    data = {
        "url": result.url,
        "status_code": result.status_code,
        "output_path": result.output_path.as_posix() if result.output_path else None,
        "error": result.error,
    }
    return json.loads(json.dumps(data, ensure_ascii=False))
