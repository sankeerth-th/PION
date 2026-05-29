from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from app.models.schemas import DocumentAnalysis, ExtractorSummary, RawRow


@dataclass
class ExtractionResult:
    rows: list[RawRow] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    analysis: DocumentAnalysis = field(default_factory=DocumentAnalysis)
    extractor_summaries: list[ExtractorSummary] = field(default_factory=list)
    markdown_context: str | None = None
    rejected_line_count: int = 0
    sample_rejected_lines: list[str] = field(default_factory=list)
    rejected_reasons: list[str] = field(default_factory=list)


class Extractor(Protocol):
    name: str

    def extract(self, file_path: Path) -> ExtractionResult:
        ...
