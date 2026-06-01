from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.comparison.adjustments import build_business_adjustments_review
from app.comparison.matcher import match_rows
from app.models.schemas import (
    AnalysisContext,
    DebugStage,
    DiscrepancyReport,
    DocumentAnalysis,
    ExactChange,
    ExtractionPreview,
    JobDebug,
    ManualReviewItem,
    MissingItem,
    NonMoneyDifference,
    NormalizedRow,
    CorrectMatch,
    ProductGroupReview,
    Summary,
    TotalRow,
    TotalsReview,
    TotalsReviewItem,
)
from app.normalization.money import money_difference, round_money


def build_discrepancy_report(
    job_id: str,
    po_rows: list[NormalizedRow],
    invoice_rows: list[NormalizedRow],
    po_totals: list[TotalRow] | None = None,
    invoice_totals: list[TotalRow] | None = None,
    po_analysis: DocumentAnalysis | None = None,
    invoice_analysis: DocumentAnalysis | None = None,
    local_ai: Any | None = None,
    product_memory: list[str] | None = None,
    analysis_context: AnalysisContext | None = None,
) -> DiscrepancyReport:
    po_totals = po_totals or []
    invoice_totals = invoice_totals or []
    if _comparison_blocked_by_extraction(po_rows, invoice_rows):
        return _blocked_extraction_report(
            job_id, po_rows, invoice_rows, po_totals, invoice_totals, po_analysis, invoice_analysis, analysis_context
        )

    match_set = match_rows(po_rows, invoice_rows)
    exact_changes: list[ExactChange] = []
    correct_matches: list[CorrectMatch] = []
    non_money: list[NonMoneyDifference] = []
    manual = list(match_set.manual_reviews)
    scoring_summary: list[dict[str, object]] = []

    for match in match_set.matches:
        po = po_rows[match.po_index]
        invoice = invoice_rows[match.invoice_index]
        scoring_summary.append(
            {
                "po_line": po.line_number,
                "invoice_line": invoice.line_number,
                "score": match.confidence_score,
                "confidence": match.confidence,
                "reason": match.reason,
            }
        )
        row_warnings = po.warnings + invoice.warnings
        if row_warnings:
            manual.append(
                ManualReviewItem(
                    match_source="manual_review",
                    po_line=po.line_number,
                    invoice_line=invoice.line_number,
                    item_key=_item_key(invoice) or _item_key(po),
                    description=invoice.description or po.description,
                    reason="; ".join(_dedupe(row_warnings)),
                    suggested_action="Verify extracted quantity, price, and total against the PDFs.",
                    confidence_score=match.confidence_score,
                    po_row=po,
                    invoice_row=invoice,
                )
            )

        qty_diff = _different_number(po.quantity, invoice.quantity)
        price_diff = _different_money(po.unit_price, invoice.unit_price)
        total_diff = _different_money(po.line_total, invoice.line_total)

        if qty_diff or price_diff or total_diff:
            exact_changes.append(
                ExactChange(
                    po_line=po.line_number,
                    invoice_line=invoice.line_number,
                    item_key=_item_key(invoice) or _item_key(po) or "",
                    description=invoice.description or po.description,
                    current_po_quantity=po.quantity,
                    invoice_quantity=invoice.quantity,
                    current_po_unit_price=po.unit_price,
                    invoice_unit_price=invoice.unit_price,
                    current_po_line_total=po.line_total,
                    invoice_line_total=invoice.line_total,
                    difference=money_difference(invoice.line_total, po.line_total),
                    action_needed=_action_for_change(qty_diff, price_diff, total_diff, po, invoice),
                    confidence=match.confidence,
                    confidence_score=match.confidence_score,
                    match_source=match.match_source,  # type: ignore[arg-type]
                )
            )
        elif _description_or_identifier_changed(po, invoice):
            item = NonMoneyDifference(
                match_source="rule",
                po_line=po.line_number,
                invoice_line=invoice.line_number,
                item_key=_item_key(invoice) or _item_key(po) or "",
                po_description=po.description,
                invoice_description=invoice.description,
                note="Money matches; verify description/SKU/barcode formatting only.",
            )
            if local_ai and _should_ask_model(po, invoice, match.confidence):
                _annotate_description_comparison(item, po, invoice, local_ai)
                if item.model_decision == "same" and not item.deterministic_veto_reason:
                    item.match_source = "gemma_assisted"
                    item.note = "Money matches; local model advisory check says descriptions likely refer to the same item."
                if item.deterministic_veto_reason:
                    manual.append(
                        ManualReviewItem(
                            match_source="manual_review",
                            po_line=po.line_number,
                            invoice_line=invoice.line_number,
                            item_key=_item_key(invoice) or _item_key(po),
                            description=invoice.description or po.description,
                            reason=item.deterministic_veto_reason,
                            suggested_action="Review identifiers manually. Do not auto-apply the model suggestion.",
                            confidence_score=match.confidence_score,
                            po_row=po,
                            invoice_row=invoice,
                            model_decision=item.model_decision,
                            model_confidence=item.model_confidence,
                            model_reason=item.model_reason,
                            risk_flags=item.risk_flags,
                            deterministic_veto_reason=item.deterministic_veto_reason,
                        )
                    )
            non_money.append(item)
        else:
            correct_matches.append(
                CorrectMatch(
                    match_source=match.match_source,  # type: ignore[arg-type]
                    po_line=po.line_number,
                    invoice_line=invoice.line_number,
                    item_key=_item_key(invoice) or _item_key(po) or "",
                    description=invoice.description or po.description,
                    quantity=invoice.quantity,
                    unit_price=invoice.unit_price,
                    line_total=invoice.line_total,
                    confidence=match.confidence,
                    confidence_score=match.confidence_score,
                )
            )

    group_reviews, grouped_po_indices, grouped_invoice_indices = _detect_grouped_product_reviews(
        po_rows,
        invoice_rows,
        match_set.unmatched_po_indices,
        match_set.unmatched_invoice_indices,
        product_memory or [],
    )
    missing_on_po = [
        _missing_invoice(invoice_rows[index])
        for index in sorted(match_set.unmatched_invoice_indices)
        if index not in grouped_invoice_indices
    ]
    missing_on_invoice = [
        _missing_po(po_rows[index])
        for index in sorted(match_set.unmatched_po_indices)
        if index not in grouped_po_indices
    ]
    if local_ai:
        _annotate_manual_reviews(manual, po_rows, invoice_rows, local_ai)

    po_line_sum_available = bool(po_rows)
    invoice_line_sum_available = bool(invoice_rows)
    po_line_sum = _sum_lines(po_rows)
    invoice_line_sum = _sum_lines(invoice_rows)
    po_reported_total = _reported_total(po_totals)
    invoice_reported_total = _reported_total(invoice_totals)
    totals_review = _totals_review(
        po_line_sum,
        invoice_line_sum,
        po_totals,
        invoice_totals,
        po_line_sum_available=po_line_sum_available,
        invoice_line_sum_available=invoice_line_sum_available,
    )
    business_adjustments_review = build_business_adjustments_review(analysis_context, invoice_rows, invoice_totals)
    mismatches = len(exact_changes) + len(missing_on_po) + len(missing_on_invoice)
    manual_review_count = len(manual) + len(group_reviews)
    summary = Summary(
        po_total=po_reported_total if po_reported_total is not None else po_line_sum,
        invoice_total=invoice_reported_total if invoice_reported_total is not None else invoice_line_sum,
        difference=money_difference(
            invoice_reported_total if invoice_reported_total is not None else invoice_line_sum,
            po_reported_total if po_reported_total is not None else po_line_sum,
        ),
        po_total_source=_total_source(po_reported_total, po_line_sum_available),
        invoice_total_source=_total_source(invoice_reported_total, invoice_line_sum_available),
        po_reported_total=po_reported_total,
        invoice_reported_total=invoice_reported_total,
        reported_total_difference=(
            money_difference(invoice_reported_total, po_reported_total)
            if invoice_reported_total is not None and po_reported_total is not None
            else None
        ),
        po_line_sum=po_line_sum,
        invoice_line_sum=invoice_line_sum,
        po_line_sum_available=po_line_sum_available,
        invoice_line_sum_available=invoice_line_sum_available,
        matched_lines=len(match_set.matches),
        mismatches=mismatches,
        manual_review_count=manual_review_count,
        main_reason=_main_reason(exact_changes, missing_on_po, missing_on_invoice, non_money, manual, totals_review.warnings, group_reviews),
    )

    debug = JobDebug(
        job_id=job_id,
        stages=[
            DebugStage(
                stage="comparison",
                duration_ms=0,
                rows_found=len(po_rows) + len(invoice_rows),
                warnings_count=sum(len(row.warnings) for row in po_rows + invoice_rows),
                match_count=len(match_set.matches),
                mismatch_count=mismatches,
                manual_review_count=manual_review_count,
            )
        ],
        extraction_warnings=(po_analysis.warnings if po_analysis else []) + (invoice_analysis.warnings if invoice_analysis else []),
        normalization_warnings=_dedupe([warning for row in po_rows + invoice_rows for warning in row.warnings]),
        match_scoring_summary=scoring_summary,
    )

    return DiscrepancyReport(
        job_id=job_id,
        summary=summary,
        correct_matches=correct_matches,
        product_group_reviews=group_reviews,
        exact_po_changes_needed=exact_changes,
        missing_on_po_present_on_invoice=missing_on_po,
        present_on_po_missing_on_invoice=missing_on_invoice,
        non_money_changing_differences=non_money,
        needs_manual_review=manual,
        totals_charges_review=totals_review,
        business_adjustments_review=business_adjustments_review,
        extraction_preview=ExtractionPreview(
            po_rows=po_rows,
            invoice_rows=invoice_rows,
            po_totals=po_totals,
            invoice_totals=invoice_totals,
            po_analysis=po_analysis,
            invoice_analysis=invoice_analysis,
        ),
        debug=debug,
    )


def _comparison_blocked_by_extraction(po_rows: list[NormalizedRow], invoice_rows: list[NormalizedRow]) -> bool:
    return not po_rows or not invoice_rows


def _blocked_extraction_report(
    job_id: str,
    po_rows: list[NormalizedRow],
    invoice_rows: list[NormalizedRow],
    po_totals: list[TotalRow],
    invoice_totals: list[TotalRow],
    po_analysis: DocumentAnalysis | None,
    invoice_analysis: DocumentAnalysis | None,
    analysis_context: AnalysisContext | None = None,
) -> DiscrepancyReport:
    po_line_sum_available = bool(po_rows)
    invoice_line_sum_available = bool(invoice_rows)
    po_line_sum = _sum_lines(po_rows)
    invoice_line_sum = _sum_lines(invoice_rows)
    po_reported_total = _reported_total(po_totals)
    invoice_reported_total = _reported_total(invoice_totals)
    totals_review = _totals_review(
        po_line_sum,
        invoice_line_sum,
        po_totals,
        invoice_totals,
        po_line_sum_available=po_line_sum_available,
        invoice_line_sum_available=invoice_line_sum_available,
    )
    business_adjustments_review = build_business_adjustments_review(analysis_context, invoice_rows, invoice_totals)
    extraction_warning = "PO or invoice extraction failed; comparison cannot be trusted."
    if extraction_warning not in totals_review.warnings:
        totals_review.warnings.insert(0, extraction_warning)
    manual = [
        ManualReviewItem(
            match_source="manual_review",
            description="Extraction failure",
            reason=extraction_warning,
            suggested_action="Re-check the PDF extraction preview before making any PO edits.",
            confidence_score=0.0,
        )
    ]
    po_total = po_reported_total if po_reported_total is not None else po_line_sum
    invoice_total = invoice_reported_total if invoice_reported_total is not None else invoice_line_sum
    summary = Summary(
        po_total=po_total,
        invoice_total=invoice_total,
        difference=money_difference(invoice_total, po_total),
        po_total_source=_total_source(po_reported_total, po_line_sum_available),
        invoice_total_source=_total_source(invoice_reported_total, invoice_line_sum_available),
        po_reported_total=po_reported_total,
        invoice_reported_total=invoice_reported_total,
        reported_total_difference=(
            money_difference(invoice_reported_total, po_reported_total)
            if invoice_reported_total is not None and po_reported_total is not None
            else None
        ),
        po_line_sum=po_line_sum,
        invoice_line_sum=invoice_line_sum,
        po_line_sum_available=po_line_sum_available,
        invoice_line_sum_available=invoice_line_sum_available,
        matched_lines=0,
        mismatches=0,
        manual_review_count=len(manual),
        main_reason=extraction_warning,
    )
    debug = JobDebug(
        job_id=job_id,
        stages=[
            DebugStage(
                stage="comparison",
                duration_ms=0,
                rows_found=len(po_rows) + len(invoice_rows),
                warnings_count=sum(len(row.warnings) for row in po_rows + invoice_rows) + 1,
                match_count=0,
                mismatch_count=0,
                manual_review_count=len(manual),
            )
        ],
        extraction_warnings=_dedupe(
            [extraction_warning] + (po_analysis.warnings if po_analysis else []) + (invoice_analysis.warnings if invoice_analysis else [])
        ),
        normalization_warnings=_dedupe([warning for row in po_rows + invoice_rows for warning in row.warnings]),
        match_scoring_summary=[],
    )
    return DiscrepancyReport(
        job_id=job_id,
        summary=summary,
        exact_po_changes_needed=[],
        missing_on_po_present_on_invoice=[],
        present_on_po_missing_on_invoice=[],
        non_money_changing_differences=[],
        needs_manual_review=manual,
        totals_charges_review=totals_review,
        business_adjustments_review=business_adjustments_review,
        extraction_preview=ExtractionPreview(
            po_rows=po_rows,
            invoice_rows=invoice_rows,
            po_totals=po_totals,
            invoice_totals=invoice_totals,
            po_analysis=po_analysis,
            invoice_analysis=invoice_analysis,
        ),
        debug=debug,
    )


def _sum_lines(rows: list[NormalizedRow]) -> Decimal:
    total = Decimal("0.00")
    for row in rows:
        if row.line_total is not None:
            total += row.line_total
    return round_money(total) or Decimal("0.00")


def _reported_total(totals: list[TotalRow]) -> Decimal | None:
    for kind in ("grand_total", "amount_due"):
        candidates = [row.amount for row in totals if row.kind == kind and row.amount is not None]
        if candidates:
            return candidates[-1]
    return None


def _total_source(reported_total: Decimal | None, line_sum_available: bool) -> str:
    if reported_total is not None:
        return "reported_total"
    if line_sum_available:
        return "line_sum"
    return "unavailable"


def _totals_review(
    po_line_sum: Decimal,
    invoice_line_sum: Decimal,
    po_totals: list[TotalRow],
    invoice_totals: list[TotalRow],
    *,
    po_line_sum_available: bool = True,
    invoice_line_sum_available: bool = True,
) -> TotalsReview:
    po_reported_total = _reported_total(po_totals)
    invoice_reported_total = _reported_total(invoice_totals)
    warnings: list[str] = []
    if not po_line_sum_available:
        warnings.append("PO extraction failed; line-item sum unavailable.")
    if po_reported_total is None:
        warnings.append("PO reported total not confidently extracted; using line-item sum.")
    elif po_line_sum_available and money_difference(po_reported_total, po_line_sum) != Decimal("0.00"):
        warnings.append("PO line-item sum does not match reported total.")
    if not invoice_line_sum_available:
        warnings.append("Invoice extraction failed; line-item sum unavailable.")
    if invoice_reported_total is None:
        warnings.append("Invoice reported total not confidently extracted; using line-item sum.")
    elif invoice_line_sum_available and money_difference(invoice_reported_total, invoice_line_sum) != Decimal("0.00"):
        warnings.append("Invoice line-item sum does not match reported total.")

    items = [
        TotalsReviewItem(
            document_type=row.document_type,
            kind=row.kind,
            label=row.label,
            amount=row.amount,
            source_extractor=row.source_extractor,
            warning="; ".join(row.warnings) if row.warnings else None,
        )
        for row in po_totals + invoice_totals
    ]
    return TotalsReview(
        po_line_sum=po_line_sum,
        invoice_line_sum=invoice_line_sum,
        po_reported_total=po_reported_total,
        invoice_reported_total=invoice_reported_total,
        line_sum_difference=money_difference(invoice_line_sum, po_line_sum),
        reported_total_difference=(
            money_difference(invoice_reported_total, po_reported_total)
            if invoice_reported_total is not None and po_reported_total is not None
            else None
        ),
        items=items,
        warnings=warnings,
    )


def _different_money(left: Decimal | None, right: Decimal | None) -> bool:
    if left is None or right is None:
        return left != right
    return Decimal(str(left)).quantize(Decimal("0.01")) != Decimal(str(right)).quantize(Decimal("0.01"))


def _different_number(left: Decimal | None, right: Decimal | None) -> bool:
    if left is None or right is None:
        return left != right
    return Decimal(str(left)) != Decimal(str(right))


def _action_for_change(qty_diff: bool, price_diff: bool, total_diff: bool, po: NormalizedRow, invoice: NormalizedRow) -> str:
    actions: list[str] = []
    if qty_diff:
        actions.append(f"change quantity from {_fmt(po.quantity)} to {_fmt(invoice.quantity)}")
    if price_diff:
        actions.append(f"change unit price from {_money_fmt(po.unit_price)} to {_money_fmt(invoice.unit_price)}")
    if total_diff and not qty_diff and not price_diff:
        actions.append(f"verify line total or rounding; PO shows {_money_fmt(po.line_total)} and invoice shows {_money_fmt(invoice.line_total)}")
    return "; ".join(actions).capitalize() + "."


def _missing_invoice(row: NormalizedRow) -> MissingItem:
    return MissingItem(
        line=row.line_number,
        item_key=_item_key(row) or "",
        description=row.description,
        quantity=row.quantity,
        unit_price=row.unit_price,
        line_total=row.line_total,
        action_needed="Add this invoice item to the PO.",
    )


def _missing_po(row: NormalizedRow) -> MissingItem:
    return MissingItem(
        line=row.line_number,
        item_key=_item_key(row) or "",
        description=row.description,
        quantity=row.quantity,
        unit_price=row.unit_price,
        line_total=row.line_total,
        action_needed="Remove this PO item or verify whether it should remain open.",
    )


def _detect_grouped_product_reviews(
    po_rows: list[NormalizedRow],
    invoice_rows: list[NormalizedRow],
    unmatched_po_indices: set[int],
    unmatched_invoice_indices: set[int],
    product_memory: list[str],
) -> tuple[list[ProductGroupReview], set[int], set[int]]:
    reviews: list[ProductGroupReview] = []
    grouped_po_indices: set[int] = set()
    grouped_invoice_indices: set[int] = set()
    memory_keys = {key.strip().lower() for key in product_memory if key.strip()}

    for po_index in sorted(unmatched_po_indices):
        po = po_rows[po_index]
        family = _family_key(po, memory_keys)
        if not family:
            continue
        invoice_candidates = [
            (index, invoice_rows[index])
            for index in sorted(unmatched_invoice_indices)
            if index not in grouped_invoice_indices and _family_key(invoice_rows[index], memory_keys) == family
        ]
        if len(invoice_candidates) < 2 and not _looks_like_broad_po_line(po, family):
            continue
        if not invoice_candidates:
            continue

        candidate_rows = [row for _, row in invoice_candidates]
        quantity_sum = _sum_optional_numbers([row.quantity for row in candidate_rows])
        total_sum = _sum_optional_money([row.line_total for row in candidate_rows])
        difference = money_difference(total_sum, po.line_total) if total_sum is not None and po.line_total is not None else None
        quantity_matches = po.quantity is not None and quantity_sum is not None and po.quantity == quantity_sum
        total_matches = difference == Decimal("0.00") if difference is not None else False
        confidence_score = 0.82 if quantity_matches and total_matches else 0.68
        reason = (
            f"Invoice has {len(candidate_rows)} {family} variant lines that may be combined into one PO line."
            if len(candidate_rows) > 1
            else f"Invoice line may belong to broad PO family {family}."
        )
        if quantity_matches and total_matches:
            reason += " Quantity and line total sums match the PO aggregate."
        else:
            reason += " Quantity or total sums do not fully match the PO aggregate."
        reviews.append(
            ProductGroupReview(
                match_source="manual_review",
                family_key=family,
                po_line=po.line_number,
                po_description=po.description,
                invoice_lines=[row.line_number or "" for row in candidate_rows],
                invoice_descriptions=[row.description for row in candidate_rows],
                po_quantity=po.quantity,
                invoice_quantity_sum=quantity_sum,
                po_line_total=po.line_total,
                invoice_line_total_sum=total_sum,
                difference=difference,
                reason=reason,
                suggested_action=(
                    "Confirm whether these invoice variants were intentionally entered as one product on the PO before making any PO edits."
                ),
                confidence_score=confidence_score,
                po_row=po,
                invoice_rows=candidate_rows,
            )
        )
        grouped_po_indices.add(po_index)
        grouped_invoice_indices.update(index for index, _ in invoice_candidates)
    return reviews, grouped_po_indices, grouped_invoice_indices


def _family_key(row: NormalizedRow, memory_keys: set[str]) -> str | None:
    text = row.normalized_description or row.description_norm or row.description.lower()
    tokens = [token for token in text.split() if token not in _FAMILY_STOPWORDS and len(token) > 2]
    for phrase in sorted(_KNOWN_FAMILY_PHRASES | memory_keys, key=len, reverse=True):
        if phrase and phrase in text:
            return phrase
    return tokens[0] if tokens else None


def _looks_like_broad_po_line(row: NormalizedRow, family: str) -> bool:
    tokens = [token for token in (row.normalized_description or "").split() if token not in _FAMILY_STOPWORDS]
    return len(tokens) <= 3 or (family in tokens and len(tokens) <= 5)


def _sum_optional_numbers(values: list[Decimal | None]) -> Decimal | None:
    if any(value is None for value in values):
        return None
    total = Decimal("0")
    for value in values:
        total += value or Decimal("0")
    return total


def _sum_optional_money(values: list[Decimal | None]) -> Decimal | None:
    if any(value is None for value in values):
        return None
    total = Decimal("0.00")
    for value in values:
        total += value or Decimal("0.00")
    return round_money(total)


_KNOWN_FAMILY_PHRASES = {
    "huggies",
    "axe",
    "character smoking kits",
    "smoking kits",
}

_FAMILY_STOPWORDS = {
    "the",
    "and",
    "with",
    "for",
    "pack",
    "case",
    "count",
    "ct",
    "pcs",
    "piece",
    "pieces",
    "set",
    "sets",
    "ultra",
    "clear",
    "comfort",
    "blue",
    "black",
    "white",
    "small",
    "large",
}


def _description_or_identifier_changed(po: NormalizedRow, invoice: NormalizedRow) -> bool:
    return (
        po.normalized_description != invoice.normalized_description
        or (po.item_number or "") != (invoice.item_number or "")
        or (po.barcode or "") != (invoice.barcode or "")
        or (po.sku or "") != (invoice.sku or "")
    )


def _item_key(row: NormalizedRow) -> str | None:
    return row.barcode or row.item_number or row.sku


def _should_ask_model(po: NormalizedRow, invoice: NormalizedRow, confidence: str) -> bool:
    return (
        confidence != "high"
        or po.normalized_description != invoice.normalized_description
        or not any([po.item_number and invoice.item_number, po.barcode and invoice.barcode, po.sku and invoice.sku])
        or bool(po.warnings or invoice.warnings)
        or _identifier_conflict(po, invoice)
    )


def _annotate_description_comparison(item: NonMoneyDifference, po: NormalizedRow, invoice: NormalizedRow, local_ai: Any) -> None:
    result = local_ai.compare_descriptions_with_model(_row_payload(po), _row_payload(invoice))
    item.model_decision = result.decision
    item.model_confidence = result.confidence
    item.model_reason = result.reason
    item.risk_flags = list(result.risk_flags)
    veto = _deterministic_veto(po, invoice, result.decision)
    if veto:
        item.deterministic_veto_reason = veto
        if veto not in item.risk_flags:
            item.risk_flags.append(veto)


def _annotate_manual_reviews(
    manual: list[ManualReviewItem], po_rows: list[NormalizedRow], invoice_rows: list[NormalizedRow], local_ai: Any
) -> None:
    for item in manual:
        item.match_source = "manual_review"
        po = item.po_row or _find_row(po_rows, item.po_line)
        invoice = item.invoice_row or _find_row(invoice_rows, item.invoice_line)
        if not invoice:
            continue
        if po:
            comparison = local_ai.compare_descriptions_with_model(
                _row_payload(po), _row_payload(invoice), {"deterministic_reason": item.reason}
            )
            item.model_decision = comparison.decision
            item.model_confidence = comparison.confidence
            item.model_reason = comparison.reason
            item.risk_flags = list(comparison.risk_flags)
            veto = _deterministic_veto(po, invoice, comparison.decision)
            if veto:
                item.deterministic_veto_reason = veto
                if veto not in item.risk_flags:
                    item.risk_flags.append(veto)
        explanation = local_ai.explain_match_with_model(_row_payload(po) if po else {}, _row_payload(invoice), item.reason)
        if explanation.used_model:
            item.reason = explanation.review_reason
            item.suggested_action = explanation.suggested_next_step
            risk_flag = f"{explanation.risk_level}_risk"
            if risk_flag not in item.risk_flags:
                item.risk_flags.append(risk_flag)


def _find_row(rows: list[NormalizedRow], line_number: str | None) -> NormalizedRow | None:
    if line_number is None:
        return None
    for row in rows:
        if row.line_number == line_number:
            return row
    return None


def _row_payload(row: NormalizedRow | None) -> dict[str, Any]:
    if row is None:
        return {}
    return {
        "line_number": row.line_number,
        "item_number": row.item_number,
        "barcode": row.barcode,
        "sku": row.sku,
        "description": row.description,
        "normalized_description": row.normalized_description,
        "quantity": row.quantity,
        "unit_price": row.unit_price,
        "line_total": row.line_total,
        "warnings": row.warnings,
    }


def _identifier_conflict(po: NormalizedRow, invoice: NormalizedRow) -> bool:
    for field in ("item_number", "barcode", "sku"):
        left = getattr(po, field)
        right = getattr(invoice, field)
        if left and right and left != right:
            return True
    return False


def _deterministic_veto(po: NormalizedRow, invoice: NormalizedRow, model_decision: str | None) -> str | None:
    if model_decision != "same":
        return None
    for field in ("item_number", "barcode", "sku"):
        left = getattr(po, field)
        right = getattr(invoice, field)
        if left and right and left != right:
            return f"Deterministic veto: {field.replace('_', ' ')} conflicts between PO and invoice."
    return None


def _main_reason(
    exact: list[ExactChange],
    missing_po: list[MissingItem],
    missing_invoice: list[MissingItem],
    non_money: list[NonMoneyDifference],
    manual: list[ManualReviewItem],
    total_warnings: list[str],
    group_reviews: list[ProductGroupReview] | None = None,
) -> str:
    if group_reviews:
        return "Invoice may contain variants that are grouped into broader PO product lines."
    if missing_po:
        return "Invoice contains items that are missing from the PO."
    if missing_invoice:
        return "PO contains items that are missing from the invoice."
    if exact:
        return exact[0].action_needed
    if manual:
        return "Some lines need manual review before PO edits are safe."
    if total_warnings:
        return total_warnings[0]
    if non_money:
        return "Money matches; only descriptions or identifiers differ."
    return "No discrepancies found."


def _fmt(value: Decimal | None) -> str:
    if value is None:
        return ""
    normalized = value.normalize()
    return format(normalized, "f")


def _money_fmt(value: Decimal | None) -> str:
    if value is None:
        return ""
    return f"${value.quantize(Decimal('0.01'))}"


def _dedupe(values: list[str]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value and value not in seen:
            output.append(value)
            seen.add(value)
    return output
