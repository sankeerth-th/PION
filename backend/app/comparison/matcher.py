from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from difflib import SequenceMatcher

from app.comparison.confidence import (
    BARCODE_SCORE,
    DESC_PRICE_QTY_SCORE,
    DESC_PRICE_SCORE,
    FUZZY_MIN_SCORE,
    HIGH,
    ITEM_NUMBER_SCORE,
    MEDIUM,
    NEEDS_REVIEW,
    SKU_SCORE,
)
from app.models.schemas import ManualReviewItem, NormalizedRow


@dataclass
class MatchResult:
    invoice_index: int
    po_index: int
    confidence: str
    confidence_score: float
    reason: str
    match_source: str


@dataclass
class MatchSet:
    matches: list[MatchResult]
    unmatched_invoice_indices: set[int]
    unmatched_po_indices: set[int]
    manual_reviews: list[ManualReviewItem]


def match_rows(po_rows: list[NormalizedRow], invoice_rows: list[NormalizedRow]) -> MatchSet:
    matches: list[MatchResult] = []
    manual: list[ManualReviewItem] = []
    used_po: set[int] = set()
    held_invoice: set[int] = set()
    held_po: set[int] = set()

    for invoice_index, invoice_row in enumerate(invoice_rows):
        for field, score, reason in (
            ("barcode", BARCODE_SCORE, "Exact barcode/UPC match."),
            ("item_number", ITEM_NUMBER_SCORE, "Exact item number match."),
            ("sku", SKU_SCORE, "Exact SKU match."),
        ):
            candidate = _unique_candidate(po_rows, used_po, invoice_row, field)
            if candidate.kind == "unique":
                matches.append(MatchResult(invoice_index, candidate.index, HIGH, score, reason, "rule"))
                used_po.add(candidate.index)
                break
            if candidate.kind == "duplicate":
                manual.append(_manual(invoice_row, None, f"Duplicate possible {field.replace('_', ' ')} matches on PO.", score))
                held_invoice.add(invoice_index)
                held_po.update(candidate.indices or [])
                break
        else:
            desc_match = _description_candidate(po_rows, used_po, invoice_row, require_same_quantity=True)
            if desc_match.kind == "unique":
                if _has_identifier_conflict(po_rows[desc_match.index], invoice_row):
                    manual.append(_manual(invoice_row, po_rows[desc_match.index], "Description match has conflicting identifiers.", DESC_PRICE_QTY_SCORE))
                    held_invoice.add(invoice_index)
                    held_po.add(desc_match.index)
                    continue
                matches.append(
                    MatchResult(
                        invoice_index,
                        desc_match.index,
                        MEDIUM,
                        DESC_PRICE_QTY_SCORE,
                        "Description plus same quantity and price match.",
                        "rule",
                    )
                )
                used_po.add(desc_match.index)
                continue
            if desc_match.kind == "duplicate":
                manual.append(_manual(invoice_row, None, "Duplicate description/price/quantity matches on PO.", DESC_PRICE_QTY_SCORE))
                held_invoice.add(invoice_index)
                held_po.update(desc_match.indices or [])
                continue

            desc_price_match = _description_candidate(po_rows, used_po, invoice_row, require_same_quantity=False)
            if desc_price_match.kind == "unique":
                if _has_identifier_conflict(po_rows[desc_price_match.index], invoice_row):
                    manual.append(_manual(invoice_row, po_rows[desc_price_match.index], "Description and price match has conflicting identifiers.", DESC_PRICE_SCORE))
                    held_invoice.add(invoice_index)
                    held_po.add(desc_price_match.index)
                    continue
                matches.append(
                    MatchResult(
                        invoice_index,
                        desc_price_match.index,
                        MEDIUM,
                        DESC_PRICE_SCORE,
                        "Description plus same unit price match; quantity differs.",
                        "rule",
                    )
                )
                used_po.add(desc_price_match.index)
                continue
            if desc_price_match.kind == "duplicate":
                manual.append(_manual(invoice_row, None, "Duplicate description/price matches on PO.", DESC_PRICE_SCORE))
                held_invoice.add(invoice_index)
                held_po.update(desc_price_match.indices or [])
                continue

            fuzzy = _best_fuzzy_candidate(po_rows, used_po, invoice_row)
            if fuzzy:
                po_index, score = fuzzy
                manual.append(
                    _manual(
                        invoice_row,
                        po_rows[po_index],
                        f"Similar description only match score {score:.2f}; verify identifiers before changing PO.",
                        score,
                    )
                )
                held_invoice.add(invoice_index)
                held_po.add(po_index)

    matched_invoice = {match.invoice_index for match in matches}
    matched_po = {match.po_index for match in matches}
    return MatchSet(
        matches=matches,
        unmatched_invoice_indices=set(range(len(invoice_rows))) - matched_invoice - held_invoice,
        unmatched_po_indices=set(range(len(po_rows))) - matched_po - held_po,
        manual_reviews=manual,
    )


@dataclass
class _Candidate:
    kind: str
    index: int = -1
    indices: list[int] | None = None


def _unique_candidate(po_rows: list[NormalizedRow], used_po: set[int], invoice_row: NormalizedRow, field: str) -> _Candidate:
    invoice_value = getattr(invoice_row, field)
    if not invoice_value:
        return _Candidate("none")
    matches = [index for index, row in enumerate(po_rows) if index not in used_po and getattr(row, field) == invoice_value]
    if len(matches) == 1:
        return _Candidate("unique", index=matches[0])
    if len(matches) > 1:
        return _Candidate("duplicate", indices=matches)
    return _Candidate("none")


def _description_candidate(
    po_rows: list[NormalizedRow], used_po: set[int], invoice_row: NormalizedRow, require_same_quantity: bool
) -> _Candidate:
    matches: list[int] = []
    for index, row in enumerate(po_rows):
        if index in used_po:
            continue
        if not row.normalized_description or row.normalized_description != invoice_row.normalized_description:
            continue
        if not _same_money(row.unit_price, invoice_row.unit_price):
            continue
        if require_same_quantity and not _same_number(row.quantity, invoice_row.quantity):
            continue
        matches.append(index)
    if len(matches) == 1:
        return _Candidate("unique", index=matches[0])
    if len(matches) > 1:
        return _Candidate("duplicate", indices=matches)
    return _Candidate("none")


def _best_fuzzy_candidate(po_rows: list[NormalizedRow], used_po: set[int], invoice_row: NormalizedRow) -> tuple[int, float] | None:
    if not invoice_row.normalized_description:
        return None
    best: tuple[int, float] | None = None
    for index, row in enumerate(po_rows):
        if index in used_po or not row.normalized_description:
            continue
        score = SequenceMatcher(None, invoice_row.normalized_description, row.normalized_description).ratio()
        if score >= FUZZY_MIN_SCORE and (best is None or score > best[1]):
            best = (index, min(0.75, score))
    return best


def _has_identifier_conflict(po_row: NormalizedRow, invoice_row: NormalizedRow) -> bool:
    for field in ("barcode", "item_number", "sku"):
        po_value = getattr(po_row, field)
        invoice_value = getattr(invoice_row, field)
        if po_value and invoice_value and po_value != invoice_value:
            return True
    return False


def _same_number(left: Decimal | None, right: Decimal | None) -> bool:
    if left is None or right is None:
        return False
    return Decimal(str(left)) == Decimal(str(right))


def _same_money(left: Decimal | None, right: Decimal | None) -> bool:
    if left is None or right is None:
        return False
    return Decimal(str(left)).quantize(Decimal("0.01")) == Decimal(str(right)).quantize(Decimal("0.01"))


def _manual(invoice_row: NormalizedRow, po_row: NormalizedRow | None, reason: str, score: float | None) -> ManualReviewItem:
    key = _item_key(invoice_row) or (_item_key(po_row) if po_row else None)
    return ManualReviewItem(
        po_line=po_row.line_number if po_row else None,
        invoice_line=invoice_row.line_number,
        item_key=key,
        description=invoice_row.description or (po_row.description if po_row else ""),
        reason=reason,
        suggested_action="Review extracted rows and confirm the correct PO line before editing.",
        confidence=NEEDS_REVIEW,
        confidence_score=score,
        match_source="manual_review",
        po_row=po_row,
        invoice_row=invoice_row,
    )


def _item_key(row: NormalizedRow | None) -> str | None:
    if not row:
        return None
    return row.barcode or row.item_number or row.sku
