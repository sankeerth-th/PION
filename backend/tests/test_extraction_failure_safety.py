from decimal import Decimal

from app.comparison.discrepancy_engine import build_discrepancy_report
from app.models.schemas import DocumentAnalysis, NormalizedRow
from app.normalization.text import normalize_description


def row(doc, line, item, desc, qty, price, total):
    return NormalizedRow(
        document_type=doc,
        source="test",
        source_extractor="test",
        line_number=str(line),
        item_number=item,
        description=desc,
        normalized_description=normalize_description(desc),
        quantity=Decimal(str(qty)),
        unit_price=Decimal(str(price)),
        line_total=Decimal(str(total)),
    )


def test_invoice_zero_rows_blocks_high_confidence_remove_actions():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Sample Product", 2, 10, 20)],
        [],
        invoice_analysis=DocumentAnalysis(warnings=["Weak extraction: no usable structured rows found by PyMuPDF or pdfplumber."]),
    )

    assert report.exact_po_changes_needed == []
    assert report.present_on_po_missing_on_invoice == []
    assert report.missing_on_po_present_on_invoice == []
    assert "extraction failed" in report.summary.main_reason.lower()
    assert report.needs_manual_review
    assert report.summary.manual_review_count >= 1


def test_po_zero_rows_blocks_high_confidence_add_actions():
    report = build_discrepancy_report(
        "job",
        [],
        [row("invoice", 1, "A1", "Sample Product", 2, 10, 20)],
        po_analysis=DocumentAnalysis(warnings=["Weak extraction: no usable structured rows found by PyMuPDF or pdfplumber."]),
    )

    assert report.exact_po_changes_needed == []
    assert report.present_on_po_missing_on_invoice == []
    assert report.missing_on_po_present_on_invoice == []
    assert "extraction failed" in report.summary.main_reason.lower()
    assert report.needs_manual_review


def test_extraction_failure_appears_in_manual_review_and_warnings():
    report = build_discrepancy_report("job", [row("po", 1, "A1", "Sample Product", 2, 10, 20)], [])

    assert any("extraction failed" in item.reason.lower() for item in report.needs_manual_review)
    assert any("extraction failed" in warning.lower() for warning in report.totals_charges_review.warnings)


def test_zero_parsed_rows_make_line_sums_unavailable_not_trusted_zero():
    report = build_discrepancy_report("job", [], [])

    assert report.summary.po_line_sum_available is False
    assert report.summary.invoice_line_sum_available is False
    assert report.summary.po_total_source == "unavailable"
    assert report.summary.invoice_total_source == "unavailable"
