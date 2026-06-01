from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import re
from typing import Any, Callable

from pydantic import BaseModel

from app.ai.cache import ModelCache
from app.ai.ollama_client import OllamaClient, OllamaError
from app.ai.prompts import (
    column_header_prompt,
    comparison_prompt,
    extraction_repair_prompt,
    manual_review_prompt,
    normalization_prompt,
    report_summary_prompt,
)
from app.ai.schemas import (
    ColumnHeaderInferenceResult,
    DescriptionComparisonResult,
    DescriptionNormalizationResult,
    ExtractionRepairResult,
    ManualReviewExplanation,
    ModelSettings,
    ModelStatus,
    ReportSummaryResult,
)
from app.normalization.text import normalize_description


class LocalAIInterface:
    """Local-only advisory interface for Ollama. Deterministic Python remains authoritative."""

    def __init__(self, settings_provider: Callable[[], ModelSettings] | None = None, cache: ModelCache | None = None) -> None:
        self.settings_provider = settings_provider or ModelSettings
        self.cache = cache

    def status(self) -> ModelStatus:
        settings = self.settings_provider()
        selected_model = _selected_model(settings)
        if not settings.use_local_model:
            return ModelStatus(
                enabled=False,
                reachable=False,
                base_url=settings.ollama_base_url,
                model_name=selected_model,
                selected_model=selected_model,
                recommended_model=settings.recommended_model,
                selected_model_available=False,
                available_models=[],
                model_loaded=False,
                error="Local model disabled; using rule-based matching.",
                last_tested_at=_now(),
                running_models=[],
                warnings=[],
                message="Local model disabled; using rule-based matching.",
            )
        try:
            status = self._client(settings).status()
            return status.model_copy(update={"recommended_model": settings.recommended_model})
        except (OllamaError, ValueError) as exc:
            return ModelStatus(
                enabled=True,
                reachable=False,
                base_url=settings.ollama_base_url,
                model_name=selected_model,
                selected_model=selected_model,
                recommended_model=settings.recommended_model,
                selected_model_available=False,
                available_models=[],
                model_loaded=False,
                error=str(exc),
                last_tested_at=_now(),
                running_models=[],
                warnings=["Local model unavailable; using rule-based matching."],
                message="Local model unavailable; using rule-based matching.",
            )

    def test_prompt(self) -> dict[str, Any]:
        settings = self.settings_provider()
        if not settings.use_local_model:
            return {"success": False, "error": "Local model disabled; using rule-based matching."}
        try:
            payload = self._client(settings).test_prompt(_selected_model(settings))
            return {"success": True, "response": payload}
        except (OllamaError, ValueError) as exc:
            return {"success": False, "error": str(exc)}

    def normalize_description_with_model(
        self, raw_description: str, vendor_context: str | None = None
    ) -> DescriptionNormalizationResult:
        request = {"raw_description": raw_description[:2000], "vendor_context": vendor_context}
        return self._cached_call(
            task_type="description_normalization",
            request=request,
            schema=DescriptionNormalizationResult,
            messages=normalization_prompt(request["raw_description"], vendor_context),
            fallback=DescriptionNormalizationResult(
                used_model=False,
                fallback_reason="Local model unavailable; using rule-based matching.",
                normalized_description=normalize_description(raw_description),
                important_tokens=[],
                removed_noise=[],
                confidence=0.0,
                uncertainty_notes=["Rule-based fallback."],
            ),
        )

    def compare_descriptions_with_model(
        self, po_row: dict[str, Any], invoice_row: dict[str, Any], candidate_context: dict[str, Any] | None = None
    ) -> DescriptionComparisonResult:
        safe_po = _safe_row(po_row)
        safe_invoice = _safe_row(invoice_row)
        request = {"po_row": safe_po, "invoice_row": safe_invoice, "candidate_context": _small_context(candidate_context)}
        return self._cached_call(
            task_type="description_comparison",
            request=request,
            schema=DescriptionComparisonResult,
            messages=comparison_prompt(safe_po, safe_invoice, request["candidate_context"]),
            fallback=DescriptionComparisonResult(
                used_model=False,
                fallback_reason="Local model unavailable; using rule-based matching.",
                decision="uncertain",
                confidence=0.0,
                reason="Rule-based fallback. Review item identifiers and descriptions manually.",
                matching_terms=[],
                conflicting_terms=[],
                risk_flags=["model_unavailable"],
            ),
        )

    def explain_match_with_model(
        self, po_row: dict[str, Any], invoice_row: dict[str, Any], deterministic_reason: str
    ) -> ManualReviewExplanation:
        safe_po = _safe_row(po_row)
        safe_invoice = _safe_row(invoice_row)
        request = {"po_row": safe_po, "invoice_row": safe_invoice, "deterministic_reason": deterministic_reason[:1000]}
        return self._cached_call(
            task_type="manual_review_explanation",
            request=request,
            schema=ManualReviewExplanation,
            messages=manual_review_prompt(safe_po, safe_invoice, request["deterministic_reason"]),
            fallback=ManualReviewExplanation(
                used_model=False,
                fallback_reason="Local model unavailable; using rule-based matching.",
                review_reason=deterministic_reason or "Rule-based fallback. The row needs manual review.",
                suggested_next_step="Review extracted rows and confirm the correct PO line before editing.",
                risk_level="medium",
                do_not_auto_apply=True,
            ),
        )

    def summarize_report_with_model(self, report_json: dict[str, Any]) -> ReportSummaryResult:
        compact_report = _compact_report(report_json)
        request = {"report_hash": _sha(compact_report), "report": compact_report}
        fallback = ReportSummaryResult(
            used_model=False,
            fallback_reason="Local model unavailable; using rule-based matching.",
            summary=str(compact_report.get("main_reason") or "Summary generated by deterministic Python code."),
            main_reasons=[str(compact_report.get("main_reason") or "Deterministic report available.")],
            manual_review_needed=bool(compact_report.get("manual_review_count", 0)),
            money_changing_issue_count=int(compact_report.get("money_changing_issue_count", 0)),
            non_money_issue_count=int(compact_report.get("non_money_issue_count", 0)),
            warning_notes=[],
        )
        return self._cached_call(
            task_type="report_summary",
            request=request,
            schema=ReportSummaryResult,
            messages=report_summary_prompt(compact_report),
            fallback=fallback,
        )

    def infer_column_headers_with_model(self, raw_headers: list[str], sample_rows: list[dict[str, Any]]) -> ColumnHeaderInferenceResult:
        settings = self.settings_provider()
        safe_headers = [str(header)[:120] for header in raw_headers[:30]]
        safe_rows = [_small_context(row) or {} for row in sample_rows[: settings.max_rows_per_batch]]
        request = {"raw_headers": safe_headers, "sample_rows": safe_rows}
        return self._cached_call(
            task_type="column_header_inference",
            request=request,
            schema=ColumnHeaderInferenceResult,
            messages=column_header_prompt(safe_headers, safe_rows),
            fallback=ColumnHeaderInferenceResult(
                used_model=False,
                fallback_reason="Local model unavailable; using rule-based matching.",
                confidence=0.0,
                unclear_columns=safe_headers,
            ),
        )

    def repair_extracted_row_with_model(self, row_payload: dict[str, Any]) -> ExtractionRepairResult:
        safe_payload = _small_context(row_payload) or {}
        request = {"row": safe_payload}
        return self._cached_call(
            task_type="extraction_repair",
            request=request,
            schema=ExtractionRepairResult,
            messages=extraction_repair_prompt(safe_payload),
            fallback=ExtractionRepairResult(
                used_model=False,
                fallback_reason="Local model unavailable; deterministic extraction kept.",
                confidence=0.0,
                reason="No local model repair was applied.",
            ),
            allow_accounting_literals=True,
        )

    def _cached_call(
        self,
        task_type: str,
        request: dict[str, Any],
        schema: type[BaseModel],
        messages: list[dict[str, str]],
        fallback: Any,
        allow_accounting_literals: bool = False,
    ) -> Any:
        settings = self.settings_provider()
        if not settings.use_local_model:
            return fallback
        selected_model = _selected_model(settings)
        if _prompt_size(messages) > settings.max_prompt_chars:
            fallback.fallback_reason = "Model prompt too large; using rule-based matching."
            return fallback

        prompt_schema_hash = _sha({"schema": schema.__name__, "messages": messages})
        cache_key = self.cache.key(task_type, selected_model, request, prompt_schema_hash) if self.cache else None
        if cache_key and self.cache:
            cached = self.cache.get(cache_key)
            if cached is not None:
                return schema.model_validate(cached)

        try:
            client = self._client(settings)
            response = client.structured_json_call(messages, schema, model_name=selected_model)
            response_payload = response.model_dump(mode="json")
            if not allow_accounting_literals:
                _reject_accounting_claims(response_payload)
            _reject_unseen_literal_claims(response_payload, request)
            if cache_key and self.cache:
                self.cache.set(cache_key, task_type, selected_model, request, response_payload)
            return response
        except (OllamaError, ValueError) as exc:
            fallback.fallback_reason = f"Local model unavailable; using rule-based matching. {exc}"
            return fallback

    def _client(self, settings: ModelSettings) -> OllamaClient:
        return OllamaClient(
            base_url=settings.ollama_base_url,
            model_name=_selected_model(settings),
            timeout_seconds=settings.timeout_seconds,
            temperature=settings.temperature,
            num_ctx=settings.num_ctx,
            keep_alive=settings.keep_alive,
        )


def _safe_row(row: dict[str, Any]) -> dict[str, Any]:
    allowed = {
        "line_number",
        "item_number",
        "barcode",
        "sku",
        "description",
        "normalized_description",
        "quantity",
        "unit_price",
        "line_total",
        "warnings",
    }
    return {key: deepcopy(value) for key, value in row.items() if key in allowed}


def _selected_model(settings: ModelSettings) -> str:
    return settings.selected_model or settings.ollama_model_name


def _small_context(value: dict[str, Any] | None) -> dict[str, Any] | None:
    if value is None:
        return None
    text = json.dumps(value, default=str)
    if len(text) <= 3000:
        return value
    return {"truncated_context": text[:3000]}


def _compact_report(report_json: dict[str, Any]) -> dict[str, Any]:
    summary = report_json.get("summary", {}) if isinstance(report_json, dict) else {}
    return {
        "po_total": summary.get("po_total"),
        "invoice_total": summary.get("invoice_total"),
        "difference": summary.get("difference"),
        "matched_lines": summary.get("matched_lines"),
        "mismatches": summary.get("mismatches"),
        "main_reason": summary.get("main_reason"),
        "money_changing_issue_count": len(report_json.get("exact_po_changes_needed", [])),
        "missing_on_po_count": len(report_json.get("missing_on_po_present_on_invoice", [])),
        "missing_on_invoice_count": len(report_json.get("present_on_po_missing_on_invoice", [])),
        "non_money_issue_count": len(report_json.get("non_money_changing_differences", [])),
        "manual_review_count": len(report_json.get("needs_manual_review", [])),
    }


def _reject_accounting_claims(payload: dict[str, Any]) -> None:
    text = json.dumps(payload, sort_keys=True).lower()
    blocked_patterns = [
        r"\$\s*\d",
        r"\bsubtotal\b",
        r"\btax\b",
        r"\bfreight\b",
        r"\bdiscount\b",
        r"\bgrand total\b",
        r"\bfinal (po )?(edit|change|action|decision)",
        r"\bapprove[sd]?\b",
        r"\bauto[- ]?apply\b",
    ]
    if any(re.search(pattern, text) for pattern in blocked_patterns):
        raise ValueError("Model output claimed accounting authority or invented numeric accounting detail.")


def _reject_unseen_literal_claims(payload: dict[str, Any], request: dict[str, Any]) -> None:
    allowed_text = json.dumps(request, sort_keys=True, default=str).upper()
    for value in _string_values(payload):
        for money_or_number in re.findall(r"\$?\b\d+(?:\.\d+)?\b", value):
            if money_or_number.upper() not in allowed_text:
                raise ValueError("Model output introduced numeric data that was not present in the input.")
        for token in re.findall(r"\b[A-Z0-9][A-Z0-9._-]{3,}\b", value.upper()):
            if _looks_like_identifier(token) and token not in allowed_text:
                raise ValueError("Model output introduced an identifier that was not present in the input.")


def _string_values(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [item for entry in value for item in _string_values(entry)]
    if isinstance(value, dict):
        return [item for entry in value.values() for item in _string_values(entry)]
    return []


def _looks_like_identifier(token: str) -> bool:
    return (any(character.isalpha() for character in token) and any(character.isdigit() for character in token)) or (
        token.isdigit() and len(token) >= 8
    )


def _prompt_size(messages: list[dict[str, str]]) -> int:
    return sum(len(message.get("content", "")) for message in messages)


def _sha(value: dict[str, Any]) -> str:
    payload = json.dumps(value, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _now() -> str:
    from datetime import datetime

    return datetime.utcnow().isoformat(timespec="seconds")
