from pathlib import Path

from toolpack.read_engine import extract_outline, language_for_path, read_file_smart
from toolpack.rich_search import hybrid_search, refs_search, symbol_search


def test_read_file_smart_and_outline(tmp_path: Path) -> None:
    py_file = tmp_path / "mod.py"
    py_file.write_text("class A:\n    pass\n\ndef f(x):\n    return x\n", encoding="utf-8")
    read = read_file_smart(py_file, max_bytes=1024, chunk_size=64)
    assert read["is_binary"] is False
    assert read["encoding"] == "utf-8"
    outline = extract_outline(py_file, read["text"] or "")
    assert any(item["kind"] == "class" and item["name"] == "A" for item in outline)
    assert any(item["kind"] == "function" and item["name"] == "f" for item in outline)
    assert language_for_path(py_file) == "python"


def test_rich_search_hybrid_symbol_refs(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pkg import Worker\n\nclass Worker:\n    pass\n\n"
        "def process_order(order):\n    return order\n",
        encoding="utf-8",
    )
    (tmp_path / "web.ts").write_text(
        "export function processOrder(order: string) { return order; }\n",
        encoding="utf-8",
    )
    index = tmp_path / "repo_index.json"
    index.write_text('{"dependencies":{"app.py":["pkg"]}}', encoding="utf-8")

    hybrid = hybrid_search(
        root=tmp_path,
        query="process order",
        ignore_dirs=[],
        languages="python,typescript",
        max_hits=20,
        index_path=index,
    )
    assert hybrid["count"] >= 1

    symbol = symbol_search(
        root=tmp_path,
        symbol="Worker",
        ignore_dirs=[],
        languages="python",
        kind="class",
        max_hits=10,
    )
    assert symbol["count"] == 1
    assert symbol["hits"][0]["path"] == "app.py"

    refs = refs_search(root=tmp_path, symbol="Worker", ignore_dirs=[], languages="python", max_hits=10)
    assert refs["count"] >= 1
