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
    ModelStatus,
    OllamaModelInfo,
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


def test_available_models_parses_ollama_tags_response_with_metadata():
    class TagsClient(OllamaClient):
        def _get_json(self, path):  # noqa: ANN001
            assert path == "/api/tags"
            return {
                "models": [
                    {
                        "name": "gemma3:12b",
                        "model": "gemma3:12b",
                        "modified_at": "2026-01-01T00:00:00Z",
                        "size": 123,
                        "digest": "abc",
                        "details": {"family": "gemma", "parameter_size": "12B", "quantization_level": "Q4_K_M"},
                    },
                    {"name": "qwen3:14b", "details": {"family": "qwen", "parameter_size": "14B"}},
                    {"name": "llama3.2:3b", "details": {"family": "llama", "parameter_size": "3B"}},
                ]
            }

    models = TagsClient(model_name="qwen3:14b").available_models()

    assert [model.name for model in models] == ["gemma3:12b", "qwen3:14b", "llama3.2:3b"]
    assert models[0].recommended is True
    assert models[1].selected is True
    assert models[2].likely_small_model is True


def test_first_run_default_selects_recommended_when_installed(monkeypatch):
    from app import main as app_main

    class FakeClient:
        def __init__(self, **kwargs):  # noqa: ANN003
            pass

        def available_models(self):
            return [OllamaModelInfo(name="qwen3:14b"), OllamaModelInfo(name="gemma3:12b")]

    monkeypatch.setattr(app_main, "OllamaClient", FakeClient)

    settings = app_main._default_model_settings()

    assert settings.selected_model == "gemma3:12b"
    assert settings.ollama_model_name == "gemma3:12b"


def test_first_run_default_selects_first_installed_when_recommended_missing(monkeypatch):
    from app import main as app_main

    class FakeClient:
        def __init__(self, **kwargs):  # noqa: ANN003
            pass

        def available_models(self):
            return [OllamaModelInfo(name="qwen3:14b"), OllamaModelInfo(name="llama3.2:3b")]

    monkeypatch.setattr(app_main, "OllamaClient", FakeClient)

    settings = app_main._default_model_settings()

    assert settings.selected_model == "qwen3:14b"


def test_selected_qwen_model_is_used_for_structured_json_call():
    captured = {}

    class CaptureClient(OllamaClient):
        def _post_json(self, path, payload):  # noqa: ANN001
            captured["path"] = path
            captured["payload"] = payload
            return {
                "message": {
                    "content": (
                        '{"decision":"uncertain","confidence":0.1,"reason":"Needs review.",'
                        '"matching_terms":[],"conflicting_terms":[],"risk_flags":[]}'
                    )
                }
            }

    result = CaptureClient().structured_json_call([], DescriptionComparisonResult, model_name="qwen3:14b")

    assert result.decision == "uncertain"
    assert captured["payload"]["model"] == "qwen3:14b"


def test_invalid_model_json_rejected():
    class BadClient(OllamaClient):
        def chat_json(self, messages, expected_type):  # noqa: ANN001
            return {"decision": "maybe", "confidence": 2, "reason": "bad", "matching_terms": [], "conflicting_terms": [], "risk_flags": []}

    with pytest.raises(OllamaInvalidResponse):
        BadClient().structured_json_call([], DescriptionComparisonResult)


def test_invalid_json_from_non_gemma_model_is_rejected_safely():
    class BadJsonClient(OllamaClient):
        def _post_json(self, path, payload):  # noqa: ANN001
            return {"message": {"content": "not json"}}

    with pytest.raises(OllamaInvalidResponse):
        BadJsonClient().structured_json_call([], DescriptionComparisonResult, model_name="qwen3:14b")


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


def test_model_cache_key_includes_selected_model_and_prompt_schema_hash(tmp_path):
    cache = ModelCache(tmp_path / "app.db")
    request = {"raw_description": "Widget"}

    gemma_key = cache.key("description_normalization", "gemma3:12b", request, "schema-a")
    qwen_key = cache.key("description_normalization", "qwen3:14b", request, "schema-a")
    changed_prompt_key = cache.key("description_normalization", "gemma3:12b", request, "schema-b")

    assert gemma_key != qwen_key
    assert gemma_key != changed_prompt_key


def test_selected_model_missing_returns_warning_without_crashing():
    class MissingModelClient(OllamaClient):
        def _get_json(self, path):  # noqa: ANN001
            if path == "/api/tags":
                return {"models": [{"name": "gemma3:12b"}]}
            if path == "/api/ps":
                return {"models": []}
            return {}

    status = MissingModelClient(model_name="qwen3:14b").status()

    assert status.reachable is True
    assert status.selected_model_available is False
    assert status.available_models[0].name == "gemma3:12b"
    assert status.warnings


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


def test_model_settings_accepts_selected_model_aliases():
    settings = ModelSettings(enabled=False, ollama_url="http://localhost:11434", selected_model="qwen3:14b")

    assert settings.use_local_model is False
    assert settings.ollama_base_url == "http://localhost:11434"
    assert settings.ollama_model_name == "qwen3:14b"
    assert settings.selected_model == "qwen3:14b"


def test_local_ai_model_test_uses_selected_model():
    captured = {}

    class FakeClient:
        def test_prompt(self, model_name=None):  # noqa: ANN001
            captured["model_name"] = model_name
            return {"status": "ok"}

    ai = LocalAIInterface(settings_provider=lambda: ModelSettings(selected_model="qwen3:14b", ollama_model_name="qwen3:14b"))
    ai._client = lambda settings: FakeClient()  # type: ignore[method-assign]

    result = ai.test_prompt()

    assert result["success"] is True
    assert captured["model_name"] == "qwen3:14b"


def test_model_test_route_accepts_unsaved_selected_model(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main as app_main

    class FakeInterface:
        def __init__(self, settings_provider, cache=None):  # noqa: ANN001
            self.settings_provider = settings_provider

        def test_prompt(self):
            return {"success": True, "model": self.settings_provider().selected_model}

    monkeypatch.setattr(app_main, "LocalAIInterface", FakeInterface)

    response = TestClient(app_main.app).post(
        "/api/model/test",
        json={"use_local_model": True, "ollama_base_url": "http://localhost:11434", "selected_model": "qwen3:14b"},
    )

    assert response.status_code == 200
    assert response.json()["model"] == "qwen3:14b"


def test_model_status_route_returns_available_models(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main as app_main

    monkeypatch.setattr(
        app_main.local_ai,
        "status",
        lambda: ModelStatus(
            enabled=True,
            reachable=True,
            base_url="http://localhost:11434",
            model_name="qwen3:14b",
            selected_model="qwen3:14b",
            recommended_model="gemma3:12b",
            selected_model_available=True,
            available_models=[OllamaModelInfo(name="qwen3:14b")],
            model_loaded=False,
            last_tested_at="2026-01-01T00:00:00",
            running_models=[],
            message="Local model ready.",
        ),
    )

    response = TestClient(app_main.app).get("/api/model/status")

    assert response.status_code == 200
    assert response.json()["available_models"][0]["name"] == "qwen3:14b"


def test_model_settings_route_persists_selected_model(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main as app_main

    saved = {}

    class FakeClient:
        def __init__(self, **kwargs):  # noqa: ANN003
            saved["validated_model"] = kwargs["model_name"]

    monkeypatch.setattr(app_main, "OllamaClient", FakeClient)
    monkeypatch.setattr(app_main.store, "save_setting", lambda key, value: saved.update({"key": key, "value": value}))

    response = TestClient(app_main.app).post(
        "/api/model/settings",
        json={"use_local_model": True, "ollama_base_url": "http://localhost:11434", "selected_model": "qwen3:14b"},
    )

    assert response.status_code == 200
    assert response.json()["selected_model"] == "qwen3:14b"
    assert saved["validated_model"] == "qwen3:14b"
    assert saved["value"]["ollama_model_name"] == "qwen3:14b"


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


def test_column_header_inference_fallback_uses_safe_settings_path():
    ai = LocalAIInterface(settings_provider=lambda: ModelSettings(use_local_model=False, max_rows_per_batch=2))

    result = ai.infer_column_headers_with_model(["Description", "Qty"], [{"a": 1}, {"a": 2}, {"a": 3}])

    assert result.used_model is False
    assert result.unclear_columns == ["Description", "Qty"]
