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


class OllamaModelInfo(StrictModel):
    name: str
    model: str | None = None
    modified_at: str | None = None
    size: int | None = None
    digest: str | None = None
    family: str | None = None
    parameter_size: str | None = None
    quantization_level: str | None = None
    recommended: bool = False
    selected: bool = False
    likely_small_model: bool = False
    capability_unknown: bool = False
    details: dict[str, Any] = Field(default_factory=dict)


class ModelSettings(StrictModel):
    enabled: bool | None = None
    use_local_model: bool = True
    use_extraction_repair: bool = False
    use_report_model_annotations: bool = False
    max_extraction_repair_rows: int = Field(default=6, ge=0, le=50)
    ollama_url: str | None = None
    ollama_base_url: str = "http://localhost:11434"
    selected_model: str | None = None
    ollama_model_name: str = "gemma3:12b"
    recommended_model: str = "gemma3:12b"
    num_ctx: int = Field(default=8192, ge=512, le=131072)
    temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    timeout_seconds: int = Field(default=120, ge=5, le=600)
    keep_alive: str = Field(default="10m", min_length=1, max_length=30)
    max_prompt_chars: int = Field(default=16000, ge=1000, le=100000)
    max_rows_per_batch: int = Field(default=8, ge=1, le=100)
    allow_remote_ollama: bool = False
    model_source: Literal["ollama"] = "ollama"
    strict_json_validation: bool = True

    @model_validator(mode="before")
    @classmethod
    def accept_generic_model_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        updated = dict(data)
        if "enabled" in updated and "use_local_model" not in updated:
            updated["use_local_model"] = updated["enabled"]
        if "ollama_url" in updated and "ollama_base_url" not in updated:
            updated["ollama_base_url"] = updated["ollama_url"]
        if "selected_model" in updated and "ollama_model_name" not in updated:
            updated["ollama_model_name"] = updated["selected_model"]
        return updated

    @model_validator(mode="after")
    def sync_compatibility_fields(self) -> "ModelSettings":
        self.enabled = self.use_local_model
        self.ollama_url = self.ollama_base_url
        self.selected_model = self.ollama_model_name
        return self


class ModelStatus(StrictModel):
    enabled: bool
    reachable: bool
    base_url: str
    model_name: str
    selected_model: str | None = None
    recommended_model: str = "gemma3:12b"
    selected_model_available: bool = False
    available_models: list[OllamaModelInfo] = Field(default_factory=list)
    model_loaded: bool | None = None
    error: str | None = None
    last_tested_at: str
    running_models: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    message: str = "Local model unavailable; using rule-based matching."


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
