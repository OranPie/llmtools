from pathlib import Path

from toolpack.repo import build_index
from toolpack.summary_cache import build_context_summaries


def test_build_context_summaries_reuses_cache(tmp_path: Path) -> None:
    source = tmp_path / "pkg" / "core.py"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("def run():\n    return 1\n", encoding="utf-8")

    index_path = tmp_path / "state" / "repo_index.json"
    build_index(root=tmp_path, ignore_dirs=["state"], output_path=index_path)

    output_path = tmp_path / "state" / "summaries.json"
    cache_path = tmp_path / "state" / "summary_cache.json"
    first = build_context_summaries(
        root=tmp_path,
        index_path=index_path,
        output_path=output_path,
        max_files=10,
        cache_path=cache_path,
        stale_after_hours=48,
    )
    assert first["refreshed"] >= 1
    assert first["reused"] == 0

    second = build_context_summaries(
        root=tmp_path,
        index_path=index_path,
        output_path=output_path,
        max_files=10,
        cache_path=cache_path,
        stale_after_hours=48,
    )
    assert second["reused"] >= 1
    assert cache_path.exists()
