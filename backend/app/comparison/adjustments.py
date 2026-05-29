from __future__ import annotations

from decimal import Decimal

from app.models.schemas import (
    AdjustmentAllocation,
    AdjustmentReview,
    AnalysisContext,
    BusinessAdjustmentsReview,
    NormalizedRow,
    TotalRow,
    TotalsReviewItem,
)
from app.normalization.money import round_money


CHARGE_KINDS = {"discount", "freight", "shipping", "tariff", "duty", "credit", "tax", "deposit", "adjustment"}


def build_business_adjustments_review(
    context: AnalysisContext | None,
    invoice_rows: list[NormalizedRow],
    invoice_totals: list[TotalRow],
) -> BusinessAdjustmentsReview:
    context = context or AnalysisContext()
    detected_charges = [_charge_item(row) for row in invoice_totals if row.kind in CHARGE_KINDS]
    warnings = _charge_policy_warnings(context, invoice_totals)
    items: list[AdjustmentReview] = []

    if context.raw_notes and not _has_structured_adjustment(context):
        items.append(
            AdjustmentReview(
                adjustment_type="other",
                amount=None,
                applies_to="manual_review",
                allocation_method="manual_review",
                status="manual_review",
                reason="User instruction captured but requires manual review.",
                warnings=["Free-text notes are not applied deterministically without structured adjustment fields."],
            )
        )

    if context.adjustment_type != "none":
        items.append(_review_structured_adjustment(context, invoice_rows))

    if any(row.kind in {"payment", "payment_type", "on_account"} for row in invoice_totals):
        warnings.append("Payment/account rows were excluded from product comparison.")

    return BusinessAdjustmentsReview(
        raw_notes=context.raw_notes,
        context=context,
        detected_charges=detected_charges,
        items=items,
        warnings=_dedupe(warnings),
    )


def _review_structured_adjustment(context: AnalysisContext, invoice_rows: list[NormalizedRow]) -> AdjustmentReview:
    rows = _matching_rows(context, invoice_rows)
    if not rows:
        return AdjustmentReview(
            adjustment_type=context.adjustment_type,
            amount=context.adjustment_amount,
            quantity_adjustment=context.adjustment_quantity,
            applies_to=context.applies_to,
            allocation_method=context.allocation_method,
            status="manual_review",
            reason="Structured adjustment did not match any invoice product rows.",
            warnings=["Provide a product group keyword or choose all products."],
        )

    if context.adjustment_type in {"missing_item", "missing_quantity"}:
        if context.applies_to != "product_group" or not context.product_group_keywords or context.adjustment_quantity is None:
            return AdjustmentReview(
                adjustment_type=context.adjustment_type,
                quantity_adjustment=context.adjustment_quantity,
                applies_to=context.applies_to,
                matched_row_ids=[row.id for row in rows],
                affected_descriptions=[row.description for row in rows],
                allocation_method=context.allocation_method,
                status="manual_review",
                reason="Missing item or quantity instruction needs a product group and quantity adjustment before it can be applied.",
            )
        return AdjustmentReview(
            adjustment_type=context.adjustment_type,
            quantity_adjustment=context.adjustment_quantity,
            applies_to=context.applies_to,
            matched_row_ids=[row.id for row in rows],
            affected_descriptions=[row.description for row in rows],
            allocation_method=context.allocation_method,
            status="applied",
            reason="Structured missing quantity instruction captured for the selected product group.",
        )

    if context.adjustment_amount is None:
        return AdjustmentReview(
            adjustment_type=context.adjustment_type,
            applies_to=context.applies_to,
            matched_row_ids=[row.id for row in rows],
            affected_descriptions=[row.description for row in rows],
            allocation_method=context.allocation_method,
            status="manual_review",
            reason="Adjustment amount is missing.",
        )

    allocations = _allocate(context, rows)
    if allocations is None:
        return AdjustmentReview(
            adjustment_type=context.adjustment_type,
            amount=context.adjustment_amount,
            applies_to=context.applies_to,
            matched_row_ids=[row.id for row in rows],
            affected_descriptions=[row.description for row in rows],
            allocation_method=context.allocation_method,
            status="manual_review",
            reason="Allocation method is ambiguous or required row values are missing.",
        )

    total_allocated = round_money(sum((allocation.amount for allocation in allocations), Decimal("0.00")))
    return AdjustmentReview(
        adjustment_type=context.adjustment_type,
        amount=context.adjustment_amount,
        applies_to=context.applies_to,
        matched_row_ids=[row.id for row in rows],
        affected_descriptions=[row.description for row in rows],
        allocation_method=context.allocation_method,
        total_allocated=total_allocated,
        per_row_allocations=allocations,
        status="applied",
        reason=f"{context.adjustment_type.replace('_', ' ').title()} applied using {context.allocation_method.replace('_', ' ')}.",
    )


def _allocate(context: AnalysisContext, rows: list[NormalizedRow]) -> list[AdjustmentAllocation] | None:
    amount = context.adjustment_amount
    if amount is None:
        return None
    signed_amount = _signed_amount(context.adjustment_type, amount)
    if context.allocation_method == "by_unit":
        allocations = []
        for row in rows:
            if row.quantity is None:
                return None
            row_amount = round_money(_signed_amount(context.adjustment_type, amount * row.quantity))
            allocations.append(_allocation(row, row_amount or Decimal("0.00")))
        return allocations
    if context.allocation_method == "by_quantity":
        weights = [row.quantity for row in rows]
    elif context.allocation_method in {"by_line_total", "by_cost"}:
        weights = [row.line_total for row in rows]
    else:
        return None
    if any(weight is None or weight == 0 for weight in weights):
        return None
    total_weight = sum((weight or Decimal("0")) for weight in weights)
    if total_weight == 0:
        return None
    allocations: list[AdjustmentAllocation] = []
    running = Decimal("0.00")
    for index, row in enumerate(rows):
        if index == len(rows) - 1:
            row_amount = (round_money(signed_amount - running) or Decimal("0.00"))
        else:
            row_amount = round_money(signed_amount * ((weights[index] or Decimal("0")) / total_weight)) or Decimal("0.00")
            running += row_amount
        allocations.append(_allocation(row, row_amount))
    return allocations


def _allocation(row: NormalizedRow, amount: Decimal) -> AdjustmentAllocation:
    effective_unit_delta = None
    effective_unit_cost = None
    if row.quantity not in {None, Decimal("0")}:
        effective_unit_delta = round_money(amount / row.quantity)  # type: ignore[operator]
        if row.unit_price is not None and effective_unit_delta is not None:
            effective_unit_cost = round_money(row.unit_price + effective_unit_delta)
    return AdjustmentAllocation(
        row_id=row.id,
        line=row.line_number,
        description=row.description,
        quantity=row.quantity,
        line_total=row.line_total,
        amount=amount,
        effective_unit_delta=effective_unit_delta,
        effective_unit_cost=effective_unit_cost,
    )


def _matching_rows(context: AnalysisContext, rows: list[NormalizedRow]) -> list[NormalizedRow]:
    if context.applies_to == "all_products":
        return rows
    if context.applies_to != "product_group" or not context.product_group_keywords:
        return []
    keywords = [keyword.strip().lower() for keyword in context.product_group_keywords if keyword.strip()]
    return [row for row in rows if any(keyword in row.description.lower() for keyword in keywords)]


def _signed_amount(adjustment_type: str, amount: Decimal) -> Decimal:
    sign = Decimal("-1") if adjustment_type in {"discount", "credit"} else Decimal("1")
    return sign * abs(amount)


def _has_structured_adjustment(context: AnalysisContext) -> bool:
    return (
        context.adjustment_type != "none"
        or context.adjustment_amount is not None
        or context.adjustment_quantity is not None
        or bool(context.product_group_keywords)
        or context.applies_to != "manual_review"
        or context.allocation_method != "none"
    )


def _charge_policy_warnings(context: AnalysisContext, invoice_totals: list[TotalRow]) -> list[str]:
    warnings: list[str] = []
    kinds = {row.kind for row in invoice_totals}
    if kinds & {"freight", "shipping"} and context.include_shipping_policy == "keep_separate":
        warnings.append("Shipping/freight detected and kept separate.")
    if "discount" in kinds and context.discount_policy == "keep_separate":
        warnings.append("Discount detected but not allocated.")
    if kinds & {"tariff", "duty"} and context.tariff_policy == "keep_separate":
        warnings.append("Tariff/duty detected; review allocation.")
    return warnings


def _charge_item(row: TotalRow) -> TotalsReviewItem:
    return TotalsReviewItem(
        document_type=row.document_type,
        kind=row.kind,
        label=row.label,
        amount=row.amount,
        source_extractor=row.source_extractor,
        warning="; ".join(row.warnings) if row.warnings else None,
    )


def _dedupe(values: list[str]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value and value not in seen:
            output.append(value)
            seen.add(value)
    return output
