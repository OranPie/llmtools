from pathlib import Path

from toolpack.file_ops import parse_kv_pairs, render_template_atomic, write_lines_atomic, write_text_atomic


def test_write_text_atomic_dry_run_and_apply(tmp_path: Path) -> None:
    dry = write_text_atomic(root=tmp_path, relative_path="out/a.txt", content="hello\nworld", apply=False)
    assert dry["dry_run"] is True
    assert not (tmp_path / "out" / "a.txt").exists()

    applied = write_text_atomic(root=tmp_path, relative_path="out/a.txt", content="hello\nworld", apply=True)
    assert applied["dry_run"] is False
    assert (tmp_path / "out" / "a.txt").read_text(encoding="utf-8") == "hello\nworld"


def test_write_lines_and_render(tmp_path: Path) -> None:
    line_result = write_lines_atomic(root=tmp_path, relative_path="notes.txt", lines=["a", "b"], apply=True)
    assert line_result["action"] == "created"
    assert (tmp_path / "notes.txt").read_text(encoding="utf-8") == "a\nb\n"

    template = tmp_path / "tpl.txt"
    template.write_text("name=${name}\nrole=${role}\n", encoding="utf-8")
    vars_map = parse_kv_pairs(["name=codex", "role=agent"])
    render_result = render_template_atomic(
        root=tmp_path,
        relative_path="rendered.txt",
        template_file="tpl.txt",
        variables=vars_map,
        apply=True,
    )
    assert render_result["action"] == "created"
    assert (tmp_path / "rendered.txt").read_text(encoding="utf-8") == "name=codex\nrole=agent\n"
