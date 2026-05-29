from __future__ import annotations

from pathlib import Path
import re

from app.extraction.base import ExtractionResult
from app.models.schemas import RawRow


HEADER_HINTS = {
    "line",
    "item",
    "sku",
    "upc",
    "barcode",
    "description",
    "qty",
    "quantity",
    "price",
    "cost",
    "total",
    "amount",
}


class PdfPlumberExtractor:
    name = "pdfplumber"

    def extract(self, file_path: Path) -> ExtractionResult:
        try:
            import pdfplumber
        except Exception as exc:  # pragma: no cover - depends on local install
            return ExtractionResult(warnings=[f"pdfplumber unavailable: {exc}"])

        rows: list[RawRow] = []
        warnings: list[str] = []
        table_count = 0
        try:
            with pdfplumber.open(str(file_path)) as pdf:
                for page_number, page in enumerate(pdf.pages, start=1):
                    tables = page.extract_tables(
                        {
                            "vertical_strategy": "lines",
                            "horizontal_strategy": "lines",
                            "snap_tolerance": 3,
                            "join_tolerance": 3,
                            "intersection_tolerance": 5,
                        }
                    )
                    if not tables:
                        tables = page.extract_tables()
                    for table in tables or []:
                        table_count += 1
                        rows.extend(_table_to_rows(table, page_number))
        except Exception as exc:
            warnings.append(f"pdfplumber extraction failed: {exc}")

        if not rows:
            warnings.append("No structured tables found with pdfplumber.")
        result = ExtractionResult(rows=rows, warnings=warnings)
        for page in result.analysis.pages:
            page.tables_found["pdfplumber"] = table_count
        return result


def _table_to_rows(table: list[list[object]], page_number: int) -> list[RawRow]:
    cleaned = [[_cell(cell) for cell in row] for row in table if row and any(_cell(cell) for cell in row)]
    if not cleaned:
        return []

    header_index = _find_header(cleaned)
    if header_index is None:
        headers = [f"column_{index + 1}" for index in range(max(len(row) for row in cleaned))]
        data_rows = cleaned
    else:
        headers = [_normalize_header(value, index) for index, value in enumerate(cleaned[header_index])]
        data_rows = cleaned[header_index + 1 :]

    output: list[RawRow] = []
    for row_index, row in enumerate(data_rows, start=1):
        padded = row + [""] * max(0, len(headers) - len(row))
        columns = {headers[index]: padded[index] for index in range(len(headers))}
        if _looks_like_repeated_header(columns):
            continue
        output.append(
            RawRow(
                source="pdfplumber",
                source_extractor="pdfplumber",
                page=page_number,
                row_index=row_index,
                columns=columns,
                raw_cells=padded,
                candidate_columns=headers,
                extracted_fields=columns,
                raw_text=" ".join(value for value in padded if value),
                confidence=0.85,
            )
        )
    return output


def _find_header(rows: list[list[str]]) -> int | None:
    for index, row in enumerate(rows[:8]):
        lower = {cell.lower() for cell in row}
        score = sum(1 for cell in lower for hint in HEADER_HINTS if hint in cell)
        if score >= 2:
            return index
    return None


def _normalize_header(value: str, index: int) -> str:
    header = value.strip().lower().replace("\n", " ")
    return header or f"column_{index + 1}"


def _cell(value: object) -> str:
    return "" if value is None else " ".join(str(value).split())


def _looks_like_repeated_header(columns: dict[str, str]) -> bool:
    text = " ".join(columns.values()).lower()
    if not text:
        return True
    if re.fullmatch(r"(page\s*)?\d+\s*(of\s*\d+)?", text):
        return True
    header_hits = sum(1 for hint in HEADER_HINTS if hint in text)
    return header_hits >= 3 and not re.search(r"\d+\.\d{2}", text)
