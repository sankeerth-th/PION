from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AdvisoryResult(StrictModel):
    used_model: bool = True
    fallback_reason: str | None = None


class DescriptionNormalizationResult(AdvisoryResult):
    normalized_description: str
    important_tokens: list[str] = Field(default_factory=list)
    removed_noise: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    uncertainty_notes: list[str] = Field(default_factory=list)


class DescriptionComparisonResult(AdvisoryResult):
    decision: Literal["same", "different", "uncertain"]
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str
    matching_terms: list[str] = Field(default_factory=list)
    conflicting_terms: list[str] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)


class ManualReviewExplanation(AdvisoryResult):
    review_reason: str
    suggested_next_step: str
    risk_level: Literal["low", "medium", "high"]
    do_not_auto_apply: bool = True

    @model_validator(mode="after")
    def force_manual_review_guard(self) -> "ManualReviewExplanation":
        self.do_not_auto_apply = True
        return self


class ReportSummaryResult(AdvisoryResult):
    summary: str
    main_reasons: list[str] = Field(default_factory=list)
    manual_review_needed: bool
    money_changing_issue_count: int = Field(ge=0)
    non_money_issue_count: int = Field(ge=0)
    warning_notes: list[str] = Field(default_factory=list)


class ColumnHeaderInferenceResult(AdvisoryResult):
    item_number_column: str | None = None
    barcode_column: str | None = None
    sku_column: str | None = None
    description_column: str | None = None
    quantity_column: str | None = None
    unit_price_column: str | None = None
    line_total_column: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    unclear_columns: list[str] = Field(default_factory=list)

    @field_validator(
        "item_number_column",
        "barcode_column",
        "sku_column",
        "description_column",
        "quantity_column",
        "unit_price_column",
        "line_total_column",
    )
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ExtractionRepairResult(AdvisoryResult):
    line_number: str | None = None
    item_number: str | None = None
    barcode: str | None = None
    sku: str | None = None
    description: str | None = None
    quantity: str | None = None
    unit_price: str | None = None
    line_total: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str
    warnings: list[str] = Field(default_factory=list)


class ModelSettings(StrictModel):
    use_local_model: bool = True
    use_extraction_repair: bool = False
    use_report_model_annotations: bool = False
    max_extraction_repair_rows: int = Field(default=6, ge=0, le=50)
    ollama_base_url: str = "http://localhost:11434"
    ollama_model_name: str = "gemma3:12b"
    num_ctx: int = Field(default=8192, ge=512, le=131072)
    temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    timeout_seconds: int = Field(default=120, ge=5, le=600)


class ModelStatus(StrictModel):
    enabled: bool
    reachable: bool
    base_url: str
    model_name: str
    model_loaded: bool | None = None
    error: str | None = None
    last_tested_at: str
    running_models: list[str] = Field(default_factory=list)


class NormalizeDescriptionRequest(StrictModel):
    raw_description: str = Field(min_length=1, max_length=2000)
    vendor_context: str | None = Field(default=None, max_length=500)


class CompareDescriptionsRequest(StrictModel):
    po_row: dict[str, Any]
    invoice_row: dict[str, Any]
    candidate_context: dict[str, Any] | None = None


class SummarizeReportRequest(StrictModel):
    job_id: str | None = None
    report_json: dict[str, Any] | None = None

    @model_validator(mode="after")
    def require_one_source(self) -> "SummarizeReportRequest":
        if not self.job_id and self.report_json is None:
            raise ValueError("Provide job_id or report_json.")
        return self
