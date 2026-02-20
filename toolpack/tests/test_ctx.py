from pathlib import Path

from toolpack.ctx import build_budget, pack_context


def test_build_budget_and_pack(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("auth flow auth flow\n", encoding="utf-8")

    budget = build_budget(root=tmp_path, token_limit=2000, reserve_tokens=200, ignore_dirs=[])
    assert budget["selected_count"] >= 1

    output = tmp_path / "nested" / "bundle.jsonl"
    packed = pack_context(
        root=tmp_path,
        query="auth",
        max_files=5,
        ignore_dirs=[],
        output_path=output,
    )
    assert packed["count"] == 1
    assert output.exists()
