from decimal import Decimal

from app.extraction.pymupdf_extractor import _parse_text_line
from app.models.schemas import RawRow
from app.normalization.normalize_rows import normalize_document


def _normalize(raw_line: str):
    parsed = _parse_text_line(raw_line)
    assert parsed is not None
    result = normalize_document(
        [
            RawRow(
                source="pymupdf",
                source_extractor="pymupdf",
                columns=parsed,
                raw_cells=[raw_line],
                raw_text=raw_line,
                confidence=0.82,
                warnings=["Text-line extraction fallback; verify row columns."],
            )
        ],
        "invoice",
        "job",
    )
    assert len(result.rows) == 1
    return result.rows[0]


def test_wholesale_fallback_parses_line_number_as_first_integer():
    row = _normalize("1 24 123456789012 Sample Product Name 12 Pack $10.00 $240.00")

    assert row.line_number == "1"


def test_wholesale_fallback_parses_quantity_as_second_numeric_token():
    row = _normalize("1 24 123456789012 Sample Product Name 12 Pack $10.00 $240.00")

    assert row.quantity == Decimal("24")


def test_wholesale_fallback_parses_barcode_after_quantity():
    row = _normalize("2 6 987654321098 Another Sample Item - Blue $5.50 $33.00")

    assert row.barcode == "987654321098"


def test_wholesale_fallback_parses_unit_price_and_line_total_from_last_money_tokens():
    row = _normalize("3 12 ABC-123 Sample SKU Product Case $2.25 $27.00")

    assert row.unit_price == Decimal("2.25")
    assert row.line_total == Decimal("27.00")


def test_wholesale_fallback_description_excludes_price_and_total():
    row = _normalize("3 12 ABC-123 Sample SKU Product Case $2.25 $27.00")

    assert row.description == "Sample SKU Product Case"
    assert "$2.25" not in row.description
    assert "$27.00" not in row.description


def test_wholesale_fallback_flags_bad_line_math():
    row = _normalize("4 12 123456789012 Bad Math Sample $2.25 $28.00")

    assert "Line total does not equal quantity x unit price." in row.warnings
    assert row.needs_review is True
