from __future__ import annotations

from decimal import Decimal

from app.comparison.po_variations import PoVariationRequest, find_po_variations
from app.models.schemas import NormalizedRow


def row(
    description: str,
    *,
    line: str = "1",
    document_type: str = "po",
    quantity: str = "1",
    unit_price: str = "10.00",
    line_total: str = "10.00",
) -> NormalizedRow:
    return NormalizedRow(
        document_type=document_type,  # type: ignore[arg-type]
        source="test",
        line_number=line,
        item_number=f"ITEM-{line}",
        barcode=f"00000000000{line}",
        sku=f"SKU-{line}",
        description_raw=description,
        description=description,
        description_norm=description.lower(),
        normalized_description=description.lower(),
        quantity=Decimal(quantity),
        unit_price=Decimal(unit_price),
        line_total=Decimal(line_total),
        extraction_confidence=0.92,
    )


def test_strict_geek_bar_25k_excludes_15k() -> None:
    result = find_po_variations(
        [
            row("Geek Bar 25K Blue Razz Ice", line="1", quantity="12", line_total="120.00"),
            row("Geek Bar 15K Miami Mint", line="2", quantity="8", line_total="80.00"),
        ],
        PoVariationRequest(query="Geek Bar 25K", match_mode="strict", require_size_count_match=True),
    )

    assert result.matched_count == 1
    assert result.rows[0].description_raw == "Geek Bar 25K Blue Razz Ice"
    assert result.variations[0].label == "Blue Razz Ice"


def test_lost_thc_3g_matches_3_gram_forms_and_excludes_conflicts() -> None:
    result = find_po_variations(
        [
            row("Lost THC 3G Blue Dream", line="1"),
            row("Lost THC 3 Gram Pineapple Express", line="2"),
            row("Lost THC 3 grams Grape Ape", line="3"),
            row("Lost THC 5G Mango", line="4"),
            row("Lost THC 8G Strawberry", line="5"),
        ],
        PoVariationRequest(query="Lost THC 3g", match_mode="smart", require_size_count_match=True),
    )

    assert result.matched_count == 3
    assert [variation.label for variation in result.variations] == ["Blue Dream", "Pineapple Express", "Grape Ape"]
    assert all("5G" not in matched.description_raw and "8G" not in matched.description_raw for matched in result.rows)


def test_unknown_variation_is_returned_with_warning() -> None:
    result = find_po_variations(
        [row("Geek Bar 25K", line="1")],
        PoVariationRequest(query="Geek Bar 25K", match_mode="strict", require_size_count_match=True),
    )

    assert result.matched_count == 1
    assert result.rows[0].detected_variation == "Unknown / review description"
    assert result.rows[0].warnings


def test_non_product_and_invoice_rows_are_never_used() -> None:
    result = find_po_variations(
        [
            row("Flying Horse Grape 10CT", line="1", document_type="po"),
            row("Flying Horse Strawberry 10CT", line="2", document_type="invoice"),
            row("Sub Total", line="3", document_type="po"),
            row("Payment Type On Account", line="4", document_type="po"),
        ],
        PoVariationRequest(query="Flying Horse", match_mode="broad", require_size_count_match=True),
    )

    assert result.matched_count == 1
    assert result.rows[0].description_raw == "Flying Horse Grape 10CT"
    assert result.variations[0].label == "Grape"


def test_no_po_rows_returns_safe_empty_result() -> None:
    result = find_po_variations([], PoVariationRequest(query="Geek Bar 25K"))

    assert result.matched_count == 0
    assert result.total_quantity == Decimal("0")
    assert result.total_line_total == Decimal("0.00")
    assert "No PO rows are available" in result.warnings[0]


def test_ollama_advisory_request_does_not_break_rule_based_result() -> None:
    result = find_po_variations(
        [row("Geek Bar 25K Watermelon Ice", line="1")],
        PoVariationRequest(query="Geek Bar 25K", use_local_model_advisory=True),
    )

    assert result.matched_count == 1
    assert result.model_advisory is None
    assert any("rule-based" in warning.lower() for warning in result.warnings)
