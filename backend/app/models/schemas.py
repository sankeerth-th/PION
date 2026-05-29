from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


DocumentType = Literal["po", "invoice"]
MatchSource = Literal["rule", "gemma_assisted", "manual_review"]
TotalKind = Literal[
    "subtotal",
    "discount",
    "tax",
    "freight",
    "shipping",
    "tariff",
    "duty",
    "deposit",
    "credit",
    "adjustment",
    "grand_total",
    "amount_due",
    "balance_due",
    "previous_balance",
    "payment",
    "payment_type",
    "on_account",
    "unknown",
]
AdjustmentPolicy = Literal[
    "keep_separate",
    "allocate_all_by_quantity",
    "allocate_all_by_line_total",
    "allocate_group_by_quantity",
    "allocate_group_by_line_total",
    "manual_review",
]
AdjustmentType = Literal[
    "none",
    "discount",
    "shipping",
    "freight",
    "tariff",
    "credit",
    "missing_item",
    "missing_quantity",
    "other",
]
AllocationMethod = Literal["none", "by_quantity", "by_line_total", "by_unit", "by_cost", "manual_review"]
AdjustmentAppliesTo = Literal["all_products", "product_group", "manual_review"]
AdjustmentStatus = Literal["applied", "manual_review", "ignored", "not_applicable"]
AdjustmentSource = Literal["user_context", "invoice_charge", "detected_total"]


class AnalysisContext(BaseModel):
    raw_notes: str | None = None
    include_shipping_policy: AdjustmentPolicy = "keep_separate"
    discount_policy: AdjustmentPolicy = "keep_separate"
    tariff_policy: AdjustmentPolicy = "keep_separate"
    product_group_keywords: list[str] = Field(default_factory=list)
    adjustment_type: AdjustmentType = "none"
    adjustment_amount: Decimal | None = None
    adjustment_quantity: Decimal | None = None
    allocation_method: AllocationMethod = "none"
    applies_to: AdjustmentAppliesTo = "manual_review"
    user_flags: list[str] = Field(default_factory=list)


class ModelAnnotation(BaseModel):
    match_source: MatchSource = "rule"
    model_decision: str | None = None
    model_confidence: float | None = None
    model_reason: str | None = None
    risk_flags: list[str] = Field(default_factory=list)
    deterministic_veto_reason: str | None = None


class PageAnalysis(BaseModel):
    page: int
    text_layer_detected: bool
    text_length: int
    image_count: int = 0
    possible_scanned: bool = False
    tables_found: dict[str, int] = Field(default_factory=dict)
    selected_strategy: str | None = None
    strategy_scores: list[dict[str, Any]] = Field(default_factory=list)
    usable_row_count: int = 0
    math_pass_count: int = 0
    ocr_escalated: bool = False
    warnings: list[str] = Field(default_factory=list)


class ExtractorSummary(BaseModel):
    extractor: str
    rows_found: int = 0
    tables_found: int = 0
    duration_ms: int = 0
    warnings: list[str] = Field(default_factory=list)


class DocumentAnalysis(BaseModel):
    page_count: int = 0
    pages: list[PageAnalysis] = Field(default_factory=list)
    extractor_summaries: list[ExtractorSummary] = Field(default_factory=list)
    rejected_line_count: int = 0
    sample_rejected_lines: list[str] = Field(default_factory=list)
    rejected_reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class RawRow(BaseModel):
    source: str
    source_extractor: str | None = None
    source_strategy: str | None = None
    quality_score: float | None = None
    document_type: DocumentType | None = None
    page: int | None = None
    row_index: int | None = None
    columns: dict[str, Any] = Field(default_factory=dict)
    raw_cells: list[str] = Field(default_factory=list)
    extracted_fields: dict[str, Any] = Field(default_factory=dict)
    candidate_columns: list[str] = Field(default_factory=list)
    raw_text: str | None = None
    raw_words: list[dict[str, Any]] = Field(default_factory=list)
    visual_lines: list[str] = Field(default_factory=list)
    column_boundaries: dict[str, Any] = Field(default_factory=dict)
    confidence: float = 0.7
    warnings: list[str] = Field(default_factory=list)
    bbox: list[float] | None = None


class TotalRow(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    job_id: str | None = None
    document_type: DocumentType
    kind: TotalKind
    label: str
    raw_value: str | None = None
    amount: Decimal | None = None
    page: int | None = None
    row_index: int | None = None
    source_extractor: str
    confidence: float = 0.7
    warnings: list[str] = Field(default_factory=list)
    raw_row_json: dict[str, Any] = Field(default_factory=dict)


class NormalizedRow(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    job_id: str | None = None
    document_type: DocumentType
    source: str
    source_extractor: str | None = None
    source_strategy: str | None = None
    extraction_quality_score: float | None = None
    line_number: str | None = None
    item_number_raw: str | None = None
    item_number: str | None = None
    barcode_raw: str | None = None
    barcode: str | None = None
    sku_raw: str | None = None
    sku: str | None = None
    description_raw: str = ""
    description_norm: str = ""
    description: str = ""
    normalized_description: str = ""
    quantity_raw: str | None = None
    quantity: Decimal | None = None
    unit_price_raw: str | None = None
    unit_price: Decimal | None = None
    line_total_raw: str | None = None
    line_total: Decimal | None = None
    calculated_line_total: Decimal | None = None
    unit_of_measure: str | None = None
    case_pack: Decimal | None = None
    page: int | None = None
    row_index: int | None = None
    raw: dict[str, Any] = Field(default_factory=dict)
    raw_row_json: dict[str, Any] = Field(default_factory=dict)
    bbox: list[float] | None = None
    extraction_confidence: float = 0.7
    needs_review: bool = False
    warnings: list[str] = Field(default_factory=list)


class ExtractionPreview(BaseModel):
    po_rows: list[NormalizedRow] = Field(default_factory=list)
    invoice_rows: list[NormalizedRow] = Field(default_factory=list)
    po_totals: list[TotalRow] = Field(default_factory=list)
    invoice_totals: list[TotalRow] = Field(default_factory=list)
    po_analysis: DocumentAnalysis | None = None
    invoice_analysis: DocumentAnalysis | None = None


class Summary(BaseModel):
    po_total: Decimal
    invoice_total: Decimal
    difference: Decimal
    po_total_source: Literal["reported_total", "line_sum", "unavailable"] = "line_sum"
    invoice_total_source: Literal["reported_total", "line_sum", "unavailable"] = "line_sum"
    po_reported_total: Decimal | None = None
    invoice_reported_total: Decimal | None = None
    reported_total_difference: Decimal | None = None
    po_line_sum: Decimal
    invoice_line_sum: Decimal
    po_line_sum_available: bool = True
    invoice_line_sum_available: bool = True
    matched_lines: int
    mismatches: int
    manual_review_count: int = 0
    main_reason: str


class ExactChange(ModelAnnotation):
    po_line: str | None
    invoice_line: str | None = None
    item_key: str
    description: str
    current_po_quantity: Decimal | None
    invoice_quantity: Decimal | None
    current_po_unit_price: Decimal | None
    invoice_unit_price: Decimal | None
    current_po_line_total: Decimal | None
    invoice_line_total: Decimal | None
    difference: Decimal
    action_needed: str
    confidence: str
    confidence_score: float = 0.0


class MissingItem(ModelAnnotation):
    line: str | None
    item_key: str
    description: str
    quantity: Decimal | None
    unit_price: Decimal | None
    line_total: Decimal | None
    action_needed: str
    confidence: str = "high"
    confidence_score: float = 0.99


class NonMoneyDifference(ModelAnnotation):
    po_line: str | None
    invoice_line: str | None
    item_key: str
    po_description: str
    invoice_description: str
    note: str


class CorrectMatch(ModelAnnotation):
    po_line: str | None
    invoice_line: str | None
    item_key: str
    description: str
    quantity: Decimal | None
    unit_price: Decimal | None
    line_total: Decimal | None
    confidence: str
    confidence_score: float = 0.0


class ProductGroupReview(ModelAnnotation):
    family_key: str
    po_line: str | None
    po_description: str
    invoice_lines: list[str] = Field(default_factory=list)
    invoice_descriptions: list[str] = Field(default_factory=list)
    po_quantity: Decimal | None = None
    invoice_quantity_sum: Decimal | None = None
    po_line_total: Decimal | None = None
    invoice_line_total_sum: Decimal | None = None
    difference: Decimal | None = None
    reason: str
    suggested_action: str
    confidence_score: float = 0.0
    po_row: NormalizedRow | None = None
    invoice_rows: list[NormalizedRow] = Field(default_factory=list)


class ManualReviewItem(ModelAnnotation):
    po_line: str | None = None
    invoice_line: str | None = None
    item_key: str | None = None
    description: str
    reason: str
    suggested_action: str
    confidence_score: float | None = None
    po_row: NormalizedRow | None = None
    invoice_row: NormalizedRow | None = None


class TotalsReviewItem(BaseModel):
    document_type: DocumentType
    kind: TotalKind
    label: str
    amount: Decimal | None
    source_extractor: str
    warning: str | None = None


class AdjustmentAllocation(BaseModel):
    row_id: str
    line: str | None = None
    description: str
    quantity: Decimal | None = None
    line_total: Decimal | None = None
    amount: Decimal
    effective_unit_delta: Decimal | None = None
    effective_unit_cost: Decimal | None = None


class AdjustmentReview(BaseModel):
    adjustment_id: str = Field(default_factory=lambda: str(uuid4()))
    adjustment_type: AdjustmentType
    source: AdjustmentSource = "user_context"
    amount: Decimal | None = None
    quantity_adjustment: Decimal | None = None
    applies_to: AdjustmentAppliesTo = "manual_review"
    matched_row_ids: list[str] = Field(default_factory=list)
    affected_descriptions: list[str] = Field(default_factory=list)
    allocation_method: AllocationMethod = "none"
    total_allocated: Decimal | None = None
    per_row_allocations: list[AdjustmentAllocation] = Field(default_factory=list)
    status: AdjustmentStatus = "manual_review"
    reason: str
    warnings: list[str] = Field(default_factory=list)


class BusinessAdjustmentsReview(BaseModel):
    raw_notes: str | None = None
    context: AnalysisContext = Field(default_factory=AnalysisContext)
    detected_charges: list[TotalsReviewItem] = Field(default_factory=list)
    items: list[AdjustmentReview] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class TotalsReview(BaseModel):
    po_line_sum: Decimal
    invoice_line_sum: Decimal
    po_reported_total: Decimal | None = None
    invoice_reported_total: Decimal | None = None
    line_sum_difference: Decimal
    reported_total_difference: Decimal | None = None
    items: list[TotalsReviewItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class DebugStage(BaseModel):
    stage: str
    duration_ms: int
    extractor: str | None = None
    rows_found: int | None = None
    warnings_count: int = 0
    parse_failures: int = 0
    match_count: int | None = None
    mismatch_count: int | None = None
    manual_review_count: int | None = None


class JobDebug(BaseModel):
    job_id: str
    stages: list[DebugStage] = Field(default_factory=list)
    extraction_warnings: list[str] = Field(default_factory=list)
    normalization_warnings: list[str] = Field(default_factory=list)
    match_scoring_summary: list[dict[str, Any]] = Field(default_factory=list)


class DiscrepancyReport(BaseModel):
    job_id: str
    summary: Summary
    correct_matches: list[CorrectMatch] = Field(default_factory=list)
    product_group_reviews: list[ProductGroupReview] = Field(default_factory=list)
    exact_po_changes_needed: list[ExactChange] = Field(default_factory=list)
    missing_on_po_present_on_invoice: list[MissingItem] = Field(default_factory=list)
    present_on_po_missing_on_invoice: list[MissingItem] = Field(default_factory=list)
    non_money_changing_differences: list[NonMoneyDifference] = Field(default_factory=list)
    needs_manual_review: list[ManualReviewItem] = Field(default_factory=list)
    totals_charges_review: TotalsReview
    business_adjustments_review: BusinessAdjustmentsReview = Field(default_factory=BusinessAdjustmentsReview)
    extraction_preview: ExtractionPreview
    debug: JobDebug | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class JobResponse(BaseModel):
    job_id: str
    status: str
    report: DiscrepancyReport | None = None
