from decimal import Decimal

from app.normalization.money import parse_money
from app.models.schemas import RawRow
from app.normalization.normalize_rows import normalize_document, parse_quantity, parse_quantity_details
from app.normalization.text import clean_barcode, clean_identifier, normalize_description


def test_parse_money_handles_symbols_commas_and_parentheses():
    assert parse_money("$1.00") == Decimal("1.00")
    assert parse_money("$1,234.50") == Decimal("1234.50")
    assert parse_money("(12.30)") == Decimal("-12.30")
    assert parse_money("-12.99") == Decimal("-12.99")
    assert parse_money("") is None
    assert parse_money("bad") is None


def test_parse_quantity_handles_unit_suffix():
    assert parse_quantity("12") == Decimal("12")
    assert parse_quantity("12 EA") == Decimal("12")
    details = parse_quantity_details("1 CASE")
    assert details.value == Decimal("1")
    assert details.unit_of_measure == "CASE"
    assert parse_quantity("(1)") == Decimal("-1")
    assert parse_quantity("1.00") == Decimal("1.00")
    assert parse_quantity("") is None


def test_identifier_and_description_normalization():
    assert clean_barcode("0 123-456 789") == "0123456789"
    assert clean_identifier(" ab/12 ") == "AB-12"
    assert normalize_description("Blue... Widget EA") == "blue widget each"


def test_line_total_validation_warning():
    result = normalize_document(
        [
            RawRow(
                source="test",
                source_extractor="test",
                columns={"item": "A1", "description": "Widget", "quantity": "2", "unit price": "3.00", "line total": "9.00"},
                confidence=0.95,
            )
        ],
        "po",
        "job",
    )
    assert "Line total does not equal quantity x unit price." in result.rows[0].warnings


def test_tax_and_freight_rows_are_totals_not_products():
    result = normalize_document(
        [
            RawRow(source="test", source_extractor="test", columns={"description": "Tax", "amount": "$1.23"}, confidence=0.9),
            RawRow(source="test", source_extractor="test", columns={"description": "Freight", "amount": "$4.00"}, confidence=0.9),
            RawRow(
                source="test",
                source_extractor="test",
                columns={"item": "A1", "description": "Widget", "quantity": "1", "unit price": "$5.00", "line total": "$5.00"},
                confidence=0.9,
            ),
        ],
        "invoice",
        "job",
    )
    assert len(result.rows) == 1
    assert {total.kind for total in result.totals} == {"tax", "freight"}


def test_payment_and_account_rows_are_not_products():
    result = normalize_document(
        [
            RawRow(source="test", source_extractor="test", columns={"item": "TOTAL", "description": "Sub Total", "amount": "$100.00"}, confidence=0.9),
            RawRow(source="test", source_extractor="test", columns={"item": "PAYMENT", "description": "Payment Type On Account"}, confidence=0.9),
            RawRow(source="test", source_extractor="test", columns={"item": "ACCOUNT", "description": "On Account Sale"}, confidence=0.9),
            RawRow(
                source="test",
                source_extractor="test",
                columns={"item": "A1", "description": "Sample Product", "quantity": "1", "unit price": "$5.00", "line total": "$5.00"},
                confidence=0.9,
            ),
        ],
        "invoice",
        "job",
    )

    assert [row.description for row in result.rows] == ["Sample Product"]
    assert {total.kind for total in result.totals} == {"subtotal", "payment_type", "on_account"}


def test_tariff_and_duty_rows_are_totals_not_products():
    result = normalize_document(
        [
            RawRow(source="test", source_extractor="test", columns={"description": "Tariff", "amount": "$7.00"}, confidence=0.9),
            RawRow(source="test", source_extractor="test", columns={"description": "Customs Duty", "amount": "$8.00"}, confidence=0.9),
        ],
        "invoice",
        "job",
    )

    assert result.rows == []
    assert {total.kind for total in result.totals} == {"tariff", "duty"}
