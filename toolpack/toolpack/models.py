from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class FetchJob:
    url: str
    method: str = "GET"
    output_path: Path | None = None
    headers: dict[str, str] = field(default_factory=dict)


@dataclass
class FetchResult:
    url: str
    status_code: int
    output_path: Path | None
    error: str | None = None


@dataclass
class AstEditRule:
    rule_type: str
    target: str
    replacement: str
    languages: list[str] = field(default_factory=list)


@dataclass
class EditPatch:
    path: Path
    before: str
    after: str


@dataclass
class EditReport:
    files_checked: int
    files_changed: int
    patches: list[EditPatch] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class ScanMetrics:
    files_total: int
    bytes_total: int
    lines_total: int
    language_counts: dict[str, int]
    symbol_counts: dict[str, int]


@dataclass
class ModuleGraph:
    edges: dict[str, list[str]]


@dataclass
class UploadJob:
    source_path: Path
    url: str
    method: str = "PUT"
    headers: dict[str, str] = field(default_factory=dict)


@dataclass
class UploadResult:
    source_path: Path
    url: str
    status_code: int
    error: str | None = None


@dataclass
class PromptTemplate:
    name: str
    text: str


@dataclass
class PromptRenderResult:
    name: str
    rendered_text: str
    variables: dict[str, Any]
