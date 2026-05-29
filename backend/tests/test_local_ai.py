from __future__ import annotations

from pydantic import ValidationError
import pytest

from app.ai.cache import ModelCache
from app.ai.local_ai_interface import LocalAIInterface, _reject_accounting_claims, _reject_unseen_literal_claims
from app.ai.ollama_client import OllamaClient, OllamaInvalidResponse
from app.ai.schemas import (
    DescriptionComparisonResult,
    DescriptionNormalizationResult,
    ManualReviewExplanation,
    ModelSettings,
)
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


def test_ollama_unavailable_fallback_for_description_normalization():
    ai = LocalAIInterface(
        settings_provider=lambda: ModelSettings(
            use_local_model=False,
            ollama_base_url="http://localhost:11434",
            ollama_model_name="gemma3:12b",
        )
    )

    result = ai.normalize_description_with_model("  Blue   Widget  ")

    assert result.used_model is False
    assert result.normalized_description == "blue widget"
    assert "rule-based" in (result.fallback_reason or "")


def test_model_status_when_server_down():
    ai = LocalAIInterface(
        settings_provider=lambda: ModelSettings(
            use_local_model=True,
            ollama_base_url="http://localhost:1",
            ollama_model_name="gemma3:12b",
            timeout_seconds=5,
        )
    )

    status = ai.status()

    assert status.enabled is True
    assert status.reachable is False
    assert status.error


def test_invalid_model_json_rejected():
    class BadClient(OllamaClient):
        def chat_json(self, messages, expected_type):  # noqa: ANN001
            return {"decision": "maybe", "confidence": 2, "reason": "bad", "matching_terms": [], "conflicting_terms": [], "risk_flags": []}

    with pytest.raises(OllamaInvalidResponse):
        BadClient().structured_json_call([], DescriptionComparisonResult)


def test_description_schema_validation_rejects_bad_confidence():
    with pytest.raises(ValidationError):
        DescriptionNormalizationResult(
            normalized_description="widget",
            important_tokens=[],
            removed_noise=[],
            confidence=1.4,
            uncertainty_notes=[],
        )


def test_comparison_schema_validation_rejects_bad_decision():
    with pytest.raises(ValidationError):
        DescriptionComparisonResult(
            decision="maybe",
            confidence=0.5,
            reason="bad",
            matching_terms=[],
            conflicting_terms=[],
            risk_flags=[],
        )


def test_model_cannot_claim_final_math_or_po_actions():
    with pytest.raises(ValueError):
        _reject_accounting_claims({"reason": "Approve final PO action for $12.00."})


def test_model_cannot_introduce_new_identifiers_or_numbers():
    with pytest.raises(ValueError):
        _reject_unseen_literal_claims({"reason": "Use SKU ABC123 for 40 units."}, {"description": "Widget"})


def test_model_same_with_conflicting_barcode_gets_vetoed():
    class FakeAI:
        def compare_descriptions_with_model(self, po_row, invoice_row, candidate_context=None):  # noqa: ANN001
            return DescriptionComparisonResult(
                decision="same",
                confidence=0.91,
                reason="Descriptions appear equivalent.",
                matching_terms=["widget"],
                conflicting_terms=[],
                risk_flags=[],
            )

        def explain_match_with_model(self, po_row, invoice_row, deterministic_reason):  # noqa: ANN001
            return ManualReviewExplanation(
                used_model=False,
                fallback_reason="test",
                review_reason=deterministic_reason,
                suggested_next_step="Review manually.",
                risk_level="medium",
                do_not_auto_apply=True,
            )

    report = build_discrepancy_report(
        "job",
        [row("po", 1, "A1", "Blue Widget", 1, 5, 5, barcode="111")],
        [row("invoice", 1, "A1", "Widget Blue", 1, 5, 5, barcode="222")],
        local_ai=FakeAI(),
    )

    assert report.non_money_changing_differences[0].model_decision == "same"
    assert report.non_money_changing_differences[0].deterministic_veto_reason
    assert report.needs_manual_review
    assert report.exact_po_changes_needed == []


def test_model_cache_hit_and_miss(tmp_path):
    cache = ModelCache(tmp_path / "app.db")
    cache.init()
    request = {"raw_description": "Widget"}
    key = cache.key("description_normalization", "gemma3:12b", request)

    assert cache.get(key) is None
    cache.set(key, "description_normalization", "gemma3:12b", request, {"normalized_description": "widget"})

    assert cache.get(key) == {"normalized_description": "widget"}


def test_settings_validation_and_localhost_only_url():
    with pytest.raises(ValidationError):
        ModelSettings(temperature=1.5)

    with pytest.raises(ValueError):
        OllamaClient(base_url="http://example.com:11434")


def test_model_assistance_defaults_do_not_block_analysis_path():
    settings = ModelSettings()

    assert settings.use_local_model is True
    assert settings.use_extraction_repair is False
    assert settings.use_report_model_annotations is False
    assert settings.max_extraction_repair_rows == 6


def test_model_summary_fallback_does_not_alter_report_totals():
    ai = LocalAIInterface(settings_provider=lambda: ModelSettings(use_local_model=False))
    result = ai.summarize_report_with_model(
        {
            "summary": {"po_total": 10, "invoice_total": 12, "difference": 2, "main_reason": "Price mismatch."},
            "exact_po_changes_needed": [{}],
            "non_money_changing_differences": [],
            "needs_manual_review": [],
        }
    )

    assert result.used_model is False
    assert result.money_changing_issue_count == 1
    assert result.non_money_issue_count == 0
