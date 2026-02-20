import json
from pathlib import Path

from toolpack.repo import (
    build_index,
    build_slice,
    compute_delta,
    find_hotspots,
    load_changed_paths_from_delta,
    refresh_index,
)


def test_repo_index_delta_slice(tmp_path: Path) -> None:
    file_a = tmp_path / "pkg" / "a.py"
    file_a.parent.mkdir(parents=True, exist_ok=True)
    file_a.write_text("import os\n\ndef foo():\n    return 1\n", encoding="utf-8")

    index_path = tmp_path / "state" / "repo_index.json"
    index = build_index(root=tmp_path, ignore_dirs=["state"], output_path=index_path)
    assert index["metrics"]["files_total"] == 1

    file_a.write_text("import os\n\ndef foo():\n    return 2\n", encoding="utf-8")
    delta = compute_delta(root=tmp_path, index_path=index_path, ignore_dirs=["state"])
    assert delta["summary"]["modified"] == 1

    sliced = build_slice(index_path=index_path, targets=["pkg"], depth=1)
    assert sliced["count"] == 1

    hotspots = find_hotspots(index_path=index_path, top_n=5, min_lines=1)
    assert hotspots["count"] >= 1
    assert hotspots["hotspots"][0]["path"] == "pkg/a.py"

    delta_path = tmp_path / "state" / "repo_delta.json"
    delta_path.write_text(json.dumps({"added": ["pkg/a.py"], "modified": [], "deleted": []}), encoding="utf-8")
    changed_paths = load_changed_paths_from_delta(delta_path)
    filtered = find_hotspots(index_path=index_path, top_n=5, min_lines=1, include_paths=changed_paths)
    assert filtered["filtered_to_changed"] is True
    assert filtered["count"] == 1


def test_repo_refresh_incremental(tmp_path: Path) -> None:
    source = tmp_path / "pkg" / "main.py"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("def a():\n    return 1\n", encoding="utf-8")

    index_path = tmp_path / "state" / "repo_index.json"
    state_path = tmp_path / "state" / "repo_index.state.json"
    build_index(root=tmp_path, ignore_dirs=["state"], output_path=index_path, state_path=state_path)

    source.write_text("def a():\n    return 2\n\ndef b():\n    return 3\n", encoding="utf-8")
    refreshed = refresh_index(
        root=tmp_path,
        ignore_dirs=["state"],
        index_path=index_path,
        output_path=index_path,
        state_path=state_path,
    )
    assert refreshed["refresh"]["modified"] == 1
    assert refreshed["refresh"]["deleted"] == 0

    second = refresh_index(
        root=tmp_path,
        ignore_dirs=["state"],
        index_path=index_path,
        output_path=index_path,
        state_path=state_path,
    )
    assert second["refresh"]["reused"] >= 1
