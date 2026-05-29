from app.comparison.discrepancy_engine import build_discrepancy_report
from app.models.schemas import AnalysisContext, NormalizedRow, RawRow, TotalRow
from app.normalization.normalize_rows import normalize_document
from app.normalization.text import normalize_description
from app.reports.csv_export import report_to_csv


def row(doc, line, item, desc, qty, price, total):
    return NormalizedRow(
        document_type=doc,
        source="test",
        line_number=str(line),
        item_number=item,
        description=desc,
        normalized_description=normalize_description(desc),
        quantity=qty,
        unit_price=price,
        line_total=total,
    )


def test_report_includes_totals_review_and_reported_total_warning():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 1, 5, 5)],
        [row("invoice", 1, "A1", "Widget", 1, 5, 5)],
        po_totals=[TotalRow(document_type="po", kind="grand_total", label="Grand Total", amount="6.00", source_extractor="test")],
        invoice_totals=[TotalRow(document_type="invoice", kind="grand_total", label="Grand Total", amount="5.00", source_extractor="test")],
    )

    assert report.summary.po_reported_total == 6
    assert "PO line-item sum does not match reported total." in report.totals_charges_review.warnings


def test_csv_export_includes_section_labels():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 1, 5, 5)],
        [row("invoice", 1, "A1", "Widget", 2, 5, 10)],
    )
    csv_text = report_to_csv(report)

    assert "Exact PO changes needed" in csv_text
    assert "Totals / charges review" in csv_text


def test_csv_export_includes_correct_and_grouped_sections():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "HUG", "Huggies", 20, 2, 40)],
        [
            row("invoice", 1, "H1", "Huggies Clear Comfort", 8, 2, 16),
            row("invoice", 2, "H2", "Huggies Ultra Comfort", 12, 2, 24),
        ],
    )
    csv_text = report_to_csv(report)

    assert "Grouped product review" in csv_text


def test_discount_assigned_to_product_group_creates_business_adjustment_review():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Geek Bar 25K", 10, 10, 100)],
        [row("invoice", 1, "A1", "Geek Bar 25K Blue", 10, 10, 100), row("invoice", 2, "B1", "Other Item", 2, 5, 10)],
        analysis_context=AnalysisContext(
            product_group_keywords=["Geek Bar 25K"],
            adjustment_type="discount",
            adjustment_amount="48.00",
            allocation_method="by_line_total",
            applies_to="product_group",
        ),
    )

    review = report.business_adjustments_review
    assert review.raw_notes is None
    assert len(review.items) == 1
    assert review.items[0].status == "applied"
    assert review.items[0].total_allocated == -48
    assert review.items[0].affected_descriptions == ["Geek Bar 25K Blue"]


def test_per_unit_discount_calculates_when_quantity_available():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Flying Horse", 3, 10, 30)],
        [row("invoice", 1, "A1", "Flying Horse Regular", 3, 10, 30)],
        analysis_context=AnalysisContext(
            product_group_keywords=["Flying Horse"],
            adjustment_type="discount",
            adjustment_amount="1.00",
            allocation_method="by_unit",
            applies_to="product_group",
        ),
    )

    item = report.business_adjustments_review.items[0]
    assert item.total_allocated == -3
    assert item.per_row_allocations[0].effective_unit_delta == -1


def test_shipping_keep_separate_does_not_allocate_to_products():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 2, 5, 10)],
        [row("invoice", 1, "A1", "Widget", 2, 5, 10)],
        invoice_totals=[TotalRow(document_type="invoice", kind="freight", label="Shipping", amount="6.00", source_extractor="test")],
        analysis_context=AnalysisContext(include_shipping_policy="keep_separate"),
    )

    assert any("Shipping/freight detected and kept separate." in warning for warning in report.business_adjustments_review.warnings)
    assert report.business_adjustments_review.items == []


def test_shipping_allocate_all_by_quantity_creates_per_row_allocation():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 2, 5, 10), row("po", 2, "B1", "Cable", 3, 5, 15)],
        [row("invoice", 1, "A1", "Widget", 2, 5, 10), row("invoice", 2, "B1", "Cable", 3, 5, 15)],
        analysis_context=AnalysisContext(
            adjustment_type="shipping",
            adjustment_amount="10.00",
            allocation_method="by_quantity",
            applies_to="all_products",
        ),
    )

    item = report.business_adjustments_review.items[0]
    assert item.status == "applied"
    assert item.total_allocated == 10
    assert [allocation.amount for allocation in item.per_row_allocations] == [4, 6]


def test_tariff_allocate_by_product_cost_is_proportional():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 1, 25, 25), row("po", 2, "B1", "Cable", 1, 75, 75)],
        [row("invoice", 1, "A1", "Widget", 1, 25, 25), row("invoice", 2, "B1", "Cable", 1, 75, 75)],
        analysis_context=AnalysisContext(
            adjustment_type="tariff",
            adjustment_amount="20.00",
            allocation_method="by_cost",
            applies_to="all_products",
        ),
    )

    assert [allocation.amount for allocation in report.business_adjustments_review.items[0].per_row_allocations] == [5, 15]


def test_ambiguous_notes_are_captured_but_not_applied():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 1, 5, 5)],
        [row("invoice", 1, "A1", "Widget", 1, 5, 5)],
        analysis_context=AnalysisContext(raw_notes="Vendor said there is a discount somewhere."),
    )

    assert report.business_adjustments_review.raw_notes == "Vendor said there is a discount somewhere."
    assert report.business_adjustments_review.items[0].status == "manual_review"


def test_missing_quantity_adjustment_without_target_is_manual_review():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 2, 5, 10)],
        [row("invoice", 1, "A1", "Widget", 2, 5, 10)],
        analysis_context=AnalysisContext(
            adjustment_type="missing_quantity",
            adjustment_quantity="-1",
            allocation_method="by_unit",
            applies_to="manual_review",
        ),
    )

    assert report.business_adjustments_review.items[0].status == "manual_review"


def test_csv_export_includes_business_adjustments_section():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 1, 5, 5)],
        [row("invoice", 1, "A1", "Widget", 1, 5, 5)],
        analysis_context=AnalysisContext(raw_notes="Keep shipping separate."),
    )

    assert "Business adjustments / user instructions" in report_to_csv(report)


def test_charge_and_payment_rows_do_not_pollute_missing_invoice_products():
    invoice_normalized = normalize_document(
        [
            RawRow(source="test", source_extractor="test", columns={"description": "Sub Total", "amount": "$10.00"}, confidence=0.9),
            RawRow(source="test", source_extractor="test", columns={"item": "PAYMENT", "description": "Payment Type On Account"}, confidence=0.9),
            RawRow(source="test", source_extractor="test", columns={"item": "ACCOUNT", "description": "On Account Sale"}, confidence=0.9),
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
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 1, 5, 5)],
        invoice_normalized.rows,
        invoice_totals=invoice_normalized.totals,
    )

    assert report.missing_on_po_present_on_invoice == []
    assert all(item.description not in {"Sub Total", "Payment Type On Account", "On Account Sale"} for item in report.exact_po_changes_needed)
    assert any("Payment/account rows were excluded" in warning for warning in report.business_adjustments_review.warnings)
