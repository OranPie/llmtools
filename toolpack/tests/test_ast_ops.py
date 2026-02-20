from pathlib import Path

from toolpack.ast_ops import refactor_rename, rewrite


def test_refactor_and_rewrite(tmp_path: Path) -> None:
    target = tmp_path / "main.py"
    target.write_text("def old_name():\n    return old_name\n", encoding="utf-8")

    dry = refactor_rename(
        root=tmp_path,
        ignore_dirs=[],
        old_name="old_name",
        new_name="new_name",
        dry_run=True,
        language="python",
    )
    assert dry["files_changed"] == 1

    apply_result = rewrite(
        root=tmp_path,
        ignore_dirs=[],
        pattern="new_name",
        replacement="x_name",
        language="python",
        dry_run=True,
        regex_mode=False,
    )
    assert apply_result["files_checked"] == 1
