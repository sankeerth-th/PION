from __future__ import annotations

from decimal import Decimal
from pathlib import Path
import time

from app.extraction.base import ExtractionResult
from app.extraction.markitdown_context import markdown_context_for_pdf
from app.extraction.optional_adapters import CamelotExtractor, DoclingExtractor, OCRmyPDFExtractor, TabulaExtractor
from app.extraction.pdfplumber_extractor import PdfPlumberExtractor
from app.extraction.pymupdf_extractor import PyMuPDFExtractor
from app.models.schemas import DocumentAnalysis, ExtractorSummary, PageAnalysis, RawRow
from app.normalization.money import parse_money, round_money
from app.normalization.normalize_rows import parse_quantity


class ExtractionService:
    def __init__(self) -> None:
        self.extractors = [PyMuPDFExtractor(), PdfPlumberExtractor()]
        self.optional_extractors = [CamelotExtractor(), TabulaExtractor(), DoclingExtractor(), OCRmyPDFExtractor()]

    def extract(self, file_path: Path) -> ExtractionResult:
        analysis = analyze_pdf(file_path)
        all_rows: list[RawRow] = []
        warnings = list(analysis.warnings)
        summaries: list[ExtractorSummary] = []
        rejected_line_count = 0
        sample_rejected_lines: list[str] = []
        rejected_reasons: list[str] = []

        for extractor in self.extractors:
            start = time.perf_counter()
            result = extractor.extract(file_path)
            duration_ms = int((time.perf_counter() - start) * 1000)
            summary = ExtractorSummary(
                extractor=extractor.name,
                rows_found=len(result.rows),
                duration_ms=duration_ms,
                warnings=result.warnings,
            )
            summaries.append(summary)
            warnings.extend([warning for warning in result.warnings if not warning.startswith("Optional extractor not installed")])
            _merge_page_analysis(analysis, result.analysis)
            rejected_line_count += result.rejected_line_count
            for line in result.sample_rejected_lines:
                if len(sample_rejected_lines) < 5:
                    sample_rejected_lines.append(line)
            rejected_reasons.extend(result.rejected_reasons)
            for row in result.rows:
                row.source_extractor = row.source_extractor or extractor.name
                row.source = row.source or extractor.name
            all_rows.extend(result.rows)

        # Keep optional adapters as visible extension points without making them required.
        base_quality = _row_group_quality(_choose_rows(all_rows))
        for extractor in self.optional_extractors:
            if extractor.name in {"ocrmypdf", "docling"} and base_quality >= 0.5:
                summaries.append(
                    ExtractorSummary(
                        extractor=extractor.name,
                        rows_found=0,
                        warnings=[f"Optional extractor skipped: {extractor.name}; base extraction quality was sufficient."],
                    )
                )
                continue
            start = time.perf_counter()
            result = extractor.extract(file_path)
            duration_ms = int((time.perf_counter() - start) * 1000)
            summaries.append(
                ExtractorSummary(extractor=extractor.name, rows_found=len(result.rows), duration_ms=duration_ms, warnings=result.warnings)
            )
            warnings.extend([warning for warning in result.warnings if not _debug_only_warning(warning)])
            for row in result.rows:
                row.source_extractor = row.source_extractor or extractor.name
                row.source = row.source or extractor.name
            all_rows.extend(result.rows)

        rows = _choose_rows(all_rows)
        if not rows:
            warnings.append("Weak extraction: no usable structured rows found by PyMuPDF or pdfplumber.")
        analysis.extractor_summaries = summaries
        analysis.rejected_line_count = rejected_line_count
        analysis.sample_rejected_lines = sample_rejected_lines
        analysis.rejected_reasons = _dedupe(rejected_reasons)
        if rows:
            warnings = [warning for warning in warnings if not _debug_only_warning(warning)]
        analysis.warnings = _dedupe(warnings)
        return ExtractionResult(
            rows=rows,
            warnings=analysis.warnings,
            analysis=analysis,
            extractor_summaries=summaries,
            markdown_context=markdown_context_for_pdf(file_path),
        )


def analyze_pdf(file_path: Path) -> DocumentAnalysis:
    try:
        import fitz
    except Exception as exc:  # pragma: no cover - dependency installed in normal setup
        return DocumentAnalysis(warnings=[f"PDF analysis unavailable: {exc}"])

    pages: list[PageAnalysis] = []
    warnings: list[str] = []
    try:
        with fitz.open(str(file_path)) as doc:
            for page_index, page in enumerate(doc, start=1):
                text = page.get_text("text", flags=fitz.TEXTFLAGS_TEXT) or ""
                image_count = len(page.get_images(full=True))
                possible_scanned = len(text.strip()) < 25 and image_count > 0
                page_warnings = ["Possible scanned/image-heavy page. OCR may be needed."] if possible_scanned else []
                pages.append(
                    PageAnalysis(
                        page=page_index,
                        text_layer_detected=bool(text.strip()),
                        text_length=len(text),
                        image_count=image_count,
                        possible_scanned=possible_scanned,
                        warnings=page_warnings,
                    )
                )
                warnings.extend(page_warnings)
    except Exception as exc:
        warnings.append(f"PDF page analysis failed: {exc}")
    return DocumentAnalysis(page_count=len(pages), pages=pages, warnings=_dedupe(warnings))


def _choose_rows(rows: list[RawRow]) -> list[RawRow]:
    if not rows:
        return []
    groups: dict[str, list[RawRow]] = {}
    for row in rows:
        key = row.source_extractor or row.source
        groups.setdefault(key, []).append(row)
    return max(groups.values(), key=lambda group: (_row_group_quality(group), len(group)))


def _merge_page_analysis(target: DocumentAnalysis, source: DocumentAnalysis) -> None:
    if not source.pages:
        return
    target_by_page = {page.page: page for page in target.pages}
    for source_page in source.pages:
        target_page = target_by_page.get(source_page.page)
        if not target_page:
            target.pages.append(source_page)
            continue
        target_page.selected_strategy = source_page.selected_strategy or target_page.selected_strategy
        target_page.strategy_scores = source_page.strategy_scores or target_page.strategy_scores
        target_page.usable_row_count = max(target_page.usable_row_count, source_page.usable_row_count)
        target_page.math_pass_count = max(target_page.math_pass_count, source_page.math_pass_count)
        target_page.ocr_escalated = target_page.ocr_escalated or source_page.ocr_escalated
        target_page.tables_found.update(source_page.tables_found)
        target_page.warnings = _dedupe(target_page.warnings + source_page.warnings)


def _row_group_quality(rows: list[RawRow]) -> float:
    if not rows:
        return 0.0
    product_rows = [row for row in rows if not _looks_like_total_raw(row)]
    if not product_rows:
        return 0.05
    valid = sum(1 for row in product_rows if _has_qty_price_total(row))
    math_pass = sum(1 for row in product_rows if _math_passes(row))
    warning_penalty = min(0.2, sum(len(row.warnings) for row in product_rows) * 0.01)
    explicit_quality = sum(row.quality_score or 0 for row in product_rows) / len(product_rows)
    return (0.45 * (valid / len(product_rows))) + (0.35 * (math_pass / len(product_rows))) + (0.2 * explicit_quality) - warning_penalty


def _has_qty_price_total(row: RawRow) -> bool:
    return _quantity(row) is not None and _unit_price(row) is not None and _line_total(row) is not None


def _math_passes(row: RawRow) -> bool:
    quantity = _quantity(row)
    unit_price = _unit_price(row)
    line_total = _line_total(row)
    if quantity is None or unit_price is None or line_total is None:
        return False
    calculated = round_money(quantity * unit_price)
    return calculated is not None and abs(calculated - line_total) <= Decimal("0.02")


def _quantity(row: RawRow):
    return parse_quantity(_first(row.columns, ("quantity", "qty", "ordered", "shipped", "column_2")))


def _unit_price(row: RawRow):
    value = parse_money(_first(row.columns, ("unit price", "price", "cost", "rate", "unit cost")))
    if value is not None:
        return value
    values = _decimal_values(row)
    return parse_money(values[-2]) if len(values) >= 2 else None


def _line_total(row: RawRow):
    value = parse_money(_first(row.columns, ("line total", "total", "amount", "extended", "extension", "ext price")))
    if value is not None:
        return value
    values = _decimal_values(row)
    return parse_money(values[-1]) if len(values) >= 2 else None


def _first(columns: dict[str, object], keys: tuple[str, ...]):
    lower = {str(key).lower(): value for key, value in columns.items()}
    for key in keys:
        if key in lower and str(lower[key]).strip():
            return lower[key]
    for column_key, value in lower.items():
        if any(key in column_key for key in keys) and str(value).strip():
            return value
    return None


def _decimal_values(row: RawRow) -> list[str]:
    import re

    text = row.raw_text or " ".join(str(value) for value in row.columns.values())
    return re.findall(r"\(?-?\$?\d[\d,]*\.\d{2}\)?", text)


def _looks_like_total_raw(row: RawRow) -> bool:
    import re

    text = (row.raw_text or " ".join(str(value) for value in row.columns.values())).lower()
    return bool(re.search(r"\b(subtotal|tax|freight|shipping|discount|credit|grand total|amount due|balance due)\b", text))


def _debug_only_warning(warning: str) -> bool:
    lowered = warning.lower()
    return (
        lowered.startswith("optional extractor not installed")
        or lowered.startswith("optional extractor skipped")
        or lowered.startswith("no structured tables found with pdfplumber")
        or lowered.startswith("no rows found with pymupdf find_tables")
    )


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        if value and value not in seen:
            output.append(value)
            seen.add(value)
    return output
