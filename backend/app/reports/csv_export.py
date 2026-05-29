from __future__ import annotations

import csv
from io import StringIO

from app.models.schemas import DiscrepancyReport


def report_to_csv(report: DiscrepancyReport) -> str:
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Section",
            "PO Line",
            "Invoice Line",
            "Item / SKU / Barcode",
            "Description",
            "PO Quantity",
            "Invoice Quantity",
            "PO Unit Price",
            "Invoice Unit Price",
            "PO Line Total",
            "Invoice Line Total",
            "Difference",
            "Confidence",
            "Match Source",
            "Action / Note",
        ]
    )

    if report.business_adjustments_review.raw_notes:
        writer.writerow(
            [
                "Business adjustments / user instructions",
                "",
                "",
                "",
                "User notes",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "user_context",
                report.business_adjustments_review.raw_notes,
            ]
        )
    for row in report.business_adjustments_review.items:
        writer.writerow(
            [
                "Business adjustments / user instructions",
                "",
                "",
                ", ".join(row.matched_row_ids),
                "; ".join(row.affected_descriptions),
                "",
                "",
                "",
                "",
                "",
                row.total_allocated,
                row.amount,
                row.status,
                row.source,
                f"{row.reason} {'; '.join(row.warnings)}",
            ]
        )
    for warning in report.business_adjustments_review.warnings:
        writer.writerow(["Business adjustments / user instructions", "", "", "", "", "", "", "", "", "", "", "", "", "rule", warning])

    for row in report.correct_matches:
        writer.writerow(
            [
                "Correct matches",
                row.po_line,
                row.invoice_line,
                row.item_key,
                row.description,
                row.quantity,
                row.quantity,
                row.unit_price,
                row.unit_price,
                row.line_total,
                row.line_total,
                "",
                row.confidence,
                row.match_source,
                "No PO edit needed.",
            ]
        )
    for row in report.product_group_reviews:
        writer.writerow(
            [
                "Grouped product review",
                row.po_line,
                ", ".join(row.invoice_lines),
                row.family_key,
                "; ".join(row.invoice_descriptions),
                row.po_quantity,
                row.invoice_quantity_sum,
                "",
                "",
                row.po_line_total,
                row.invoice_line_total_sum,
                row.difference,
                row.confidence_score,
                row.match_source,
                f"{row.reason} {row.suggested_action}",
            ]
        )
    for row in report.exact_po_changes_needed:
        writer.writerow(
            [
                "Exact PO changes needed",
                row.po_line,
                row.invoice_line,
                row.item_key,
                row.description,
                row.current_po_quantity,
                row.invoice_quantity,
                row.current_po_unit_price,
                row.invoice_unit_price,
                row.current_po_line_total,
                row.invoice_line_total,
                row.difference,
                row.confidence,
                row.match_source,
                row.action_needed,
            ]
        )
    for row in report.missing_on_po_present_on_invoice:
        writer.writerow(
            [
                "Missing on PO but present on invoice",
                "",
                row.line,
                row.item_key,
                row.description,
                "",
                row.quantity,
                "",
                row.unit_price,
                "",
                row.line_total,
                row.line_total,
                row.confidence,
                row.match_source,
                row.action_needed,
            ]
        )
    for row in report.present_on_po_missing_on_invoice:
        writer.writerow(
            [
                "Present on PO but missing on invoice",
                row.line,
                "",
                row.item_key,
                row.description,
                row.quantity,
                "",
                row.unit_price,
                "",
                row.line_total,
                "",
                row.line_total,
                row.confidence,
                row.match_source,
                row.action_needed,
            ]
        )
    for row in report.non_money_changing_differences:
        writer.writerow(
            [
                "Non-money-changing differences",
                row.po_line,
                row.invoice_line,
                row.item_key,
                row.invoice_description,
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                row.match_source,
                row.note,
            ]
        )
    for row in report.needs_manual_review:
        writer.writerow(
            [
                "Needs manual review",
                row.po_line,
                row.invoice_line,
                row.item_key,
                row.description,
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                row.confidence_score,
                row.match_source,
                f"{row.reason} {row.suggested_action}",
            ]
        )
    for item in report.totals_charges_review.items:
        writer.writerow(
            [
                "Totals / charges review",
                "",
                "",
                "",
                f"{item.document_type.upper()} {item.label}",
                "",
                "",
                "",
                "",
                "",
                item.amount,
                "",
                "",
                item.source_extractor,
                item.warning or "",
            ]
        )
    for warning in report.totals_charges_review.warnings:
        writer.writerow(["Totals / charges review", "", "", "", "", "", "", "", "", "", "", "", "", "rule", warning])

    return output.getvalue()
