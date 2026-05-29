from app.comparison.discrepancy_engine import build_discrepancy_report
from app.models.schemas import NormalizedRow
from app.normalization.text import normalize_description


def row(doc, line, item, desc, qty, price, total, barcode=None, sku=None):
    return NormalizedRow(
        document_type=doc,
        source="test",
        line_number=str(line),
        item_number=item,
        barcode=barcode,
        sku=sku,
        description=desc,
        normalized_description=normalize_description(desc),
        quantity=qty,
        unit_price=price,
        line_total=total,
    )


def test_price_mismatch_generates_change_price_only():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 2, 10, 20)],
        [row("invoice", 1, "A1", "Widget", 2, 12, 24)],
    )
    assert len(report.exact_po_changes_needed) == 1
    assert "change unit price" in report.exact_po_changes_needed[0].action_needed.lower()
    assert "change quantity" not in report.exact_po_changes_needed[0].action_needed.lower()


def test_quantity_mismatch_generates_change_quantity_only():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 2, 10, 20)],
        [row("invoice", 1, "A1", "Widget", 3, 10, 30)],
    )
    assert "change quantity" in report.exact_po_changes_needed[0].action_needed.lower()
    assert "change unit price" not in report.exact_po_changes_needed[0].action_needed.lower()


def test_both_quantity_and_price_mismatch_generates_both_actions():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 2, 10, 20)],
        [row("invoice", 1, "A1", "Widget", 3, 12, 36)],
    )
    action = report.exact_po_changes_needed[0].action_needed.lower()
    assert "change quantity" in action
    assert "change unit price" in action


def test_missing_invoice_item_means_add_to_po():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 1, 5, 5)],
        [row("invoice", 1, "A1", "Widget", 1, 5, 5), row("invoice", 2, "B2", "Cable", 1, 8, 8)],
    )
    assert len(report.missing_on_po_present_on_invoice) == 1
    assert "Add" in report.missing_on_po_present_on_invoice[0].action_needed


def test_missing_po_item_means_remove_or_verify():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 1, 5, 5), row("po", 2, "B2", "Cable", 1, 8, 8)],
        [row("invoice", 1, "A1", "Widget", 1, 5, 5)],
    )
    assert len(report.present_on_po_missing_on_invoice) == 1
    assert "Remove" in report.present_on_po_missing_on_invoice[0].action_needed


def test_same_item_different_description_is_non_money_change():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget Blue", 1, 5, 5)],
        [row("invoice", 1, "A1", "Blue Widget", 1, 5, 5)],
    )
    assert len(report.non_money_changing_differences) == 1


def test_duplicate_possible_match_goes_to_manual_review():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 1, 5, 5), row("po", 2, "A1", "Widget duplicate", 1, 5, 5)],
        [row("invoice", 1, "A1", "Widget", 1, 5, 5)],
    )
    assert len(report.needs_manual_review) == 1
    assert "Duplicate" in report.needs_manual_review[0].reason


def test_exact_barcode_match_wins_over_changed_item_number():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "OLD", "Widget", 1, 5, 5, barcode="123")],
        [row("invoice", 1, "NEW", "Widget", 1, 5, 5, barcode="123")],
    )
    assert report.summary.matched_lines == 1
    assert len(report.non_money_changing_differences) == 1


def test_conflicting_identifier_goes_to_manual_review_not_description_auto_match():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 1, 5, 5, barcode="111")],
        [row("invoice", 1, "B2", "Widget", 1, 5, 5, barcode="222")],
    )
    assert report.summary.matched_lines == 0
    assert report.needs_manual_review
    assert report.exact_po_changes_needed == []


def test_grouped_invoice_variants_go_to_product_group_review_not_add_remove():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "HUG", "Huggies", 20, 2, 40)],
        [
            row("invoice", 1, "H1", "Huggies Clear Comfort", 8, 2, 16),
            row("invoice", 2, "H2", "Huggies Ultra Comfort", 12, 2, 24),
        ],
    )

    assert len(report.product_group_reviews) == 1
    assert report.product_group_reviews[0].family_key == "huggies"
    assert report.missing_on_po_present_on_invoice == []
    assert report.present_on_po_missing_on_invoice == []
    assert report.summary.manual_review_count == 1
    assert "variants" in report.summary.main_reason.lower()


def test_correct_matches_are_separate_from_incorrect_tables():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Widget", 1, 5, 5)],
        [row("invoice", 1, "A1", "Widget", 1, 5, 5)],
    )

    assert len(report.correct_matches) == 1
    assert report.exact_po_changes_needed == []


def test_repeated_price_only_mismatch_stays_exact_changes_not_missing_items():
    po_rows = [row("po", index, f"A{index}", f"Product {index}", 20, 40, 800) for index in range(1, 7)]
    invoice_rows = [row("invoice", index, f"A{index}", f"Product {index}", 20, 37.5, 750) for index in range(1, 7)]

    report = build_discrepancy_report("job", po_rows, invoice_rows)

    assert len(report.exact_po_changes_needed) == 6
    assert report.missing_on_po_present_on_invoice == []
    assert report.present_on_po_missing_on_invoice == []
    assert all("change unit price" in change.action_needed.lower() for change in report.exact_po_changes_needed)
    assert sum(change.difference for change in report.exact_po_changes_needed) == -300


def test_offsetting_quantity_mismatches_are_not_hidden_by_zero_net_difference():
    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Product A", 10, 3, 30), row("po", 2, "B1", "Product B", 8, 4, 32)],
        [row("invoice", 1, "A1", "Product A", 14, 3, 42), row("invoice", 2, "B1", "Product B", 5, 4, 20)],
    )

    assert report.summary.difference == 0
    assert len(report.exact_po_changes_needed) == 2
    assert all("change quantity" in change.action_needed.lower() for change in report.exact_po_changes_needed)
