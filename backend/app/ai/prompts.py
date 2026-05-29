from __future__ import annotations

import json
from typing import Any


SYSTEM_RULES = """You are a local advisory assistant dedicated only to purchase order and vendor invoice comparison.
Return JSON only.
Do not calculate totals.
Do not invent SKUs, barcodes, item numbers, quantities, prices, totals, or product names.
If uncertain, return uncertain.
Use only the provided extracted row data.
Do not approve money-changing edits.
Do not override deterministic Python results.
Be especially careful with product families and variants: Huggies variants may be entered as one Huggies PO line; AXE scents or formats may be grouped as AXE; kits, sets, flavors, colors, sizes, and comfort/ultra/clear variants may represent related but not identical products.
When a broad PO product may cover several invoice variants, flag it for manual review instead of saying the rows are definitely the same.
All quantities, unit prices, line totals, subtotal, tax, freight, discounts, grand total, discrepancy amounts, and final PO edit actions are calculated only by deterministic Python code."""


def normalization_prompt(raw_description: str, vendor_context: str | None = None) -> list[dict[str, str]]:
    return _messages(
        "Normalize this extracted product description for advisory matching. Keep real product words. Remove only clear OCR/table noise.",
        {"raw_description": raw_description, "vendor_context": vendor_context},
    )


def comparison_prompt(
    po_row: dict[str, Any], invoice_row: dict[str, Any], candidate_context: dict[str, Any] | None = None
) -> list[dict[str, str]]:
    return _messages(
        "Compare the PO row description to the invoice row description. Decide only whether the descriptions likely refer to the same exact item or whether this is a broader product-family/variant situation that needs manual review. Identifier conflicts and variant differences must be risk flags.",
        {"po_row": po_row, "invoice_row": invoice_row, "candidate_context": candidate_context},
    )


def manual_review_prompt(po_row: dict[str, Any], invoice_row: dict[str, Any], deterministic_reason: str) -> list[dict[str, str]]:
    return _messages(
        "Explain why this row needs manual review in practical invoice-checking language. If this looks like one broad PO product covering several invoice variants, say that clearly. Do not recommend automatic PO edits.",
        {"po_row": po_row, "invoice_row": invoice_row, "deterministic_reason": deterministic_reason},
    )


def report_summary_prompt(report_json: dict[str, Any]) -> list[dict[str, str]]:
    return _messages(
        "Summarize the already computed discrepancy report for a human reviewer. Use the provided counts and reasons only.",
        {"report": report_json},
    )


def column_header_prompt(raw_headers: list[str], sample_rows: list[dict[str, Any]]) -> list[dict[str, str]]:
    return _messages(
        "Infer which raw table headers map to known invoice/PO row fields. Return null for unclear fields.",
        {"raw_headers": raw_headers, "sample_rows": sample_rows[:5]},
    )


def extraction_repair_prompt(row_payload: dict[str, Any]) -> list[dict[str, str]]:
    return _messages(
        "Repair one extracted PO/invoice line item from the provided raw visual lines and word-box text. "
        "Return only values visible in the input. Do not calculate new totals; copy quantity, unit_price, and line_total from visible text only. "
        "If unsure about any accounting field, return null for that field and explain why.",
        {"row": row_payload},
    )


def health_test_prompt() -> list[dict[str, str]]:
    return _messages("Return a minimal health JSON object.", {"expected": {"status": "ok"}})


def _messages(task: str, payload: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_RULES},
        {"role": "user", "content": f"{task}\n\nInput JSON:\n{json.dumps(payload, sort_keys=True, default=str)}"},
    ]
