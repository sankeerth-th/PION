from __future__ import annotations

from decimal import Decimal
from pathlib import Path
import logging
import json
import re
import time
import uuid

import httpx
from fastapi import Body, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse

from app.ai.cache import ModelCache
from app.ai.local_ai_interface import LocalAIInterface
from app.ai.ollama_client import OllamaClient
from app.ai.schemas import (
    CompareDescriptionsRequest,
    ModelSettings,
    ModelStatus,
    NormalizeDescriptionRequest,
    OllamaModelInfo,
    SummarizeReportRequest,
)
from app.comparison.discrepancy_engine import build_discrepancy_report
from app.comparison.po_variations import PoVariationRequest, PoVariationResponse, find_po_variations
from app.extraction.service import ExtractionService
from app.models.schemas import DebugStage, JobResponse, ManualReviewItem, RawRow
from app.models.schemas import AnalysisContext
from app.modules.posters.api import create_image_creation_router
from app.modules.posters.storage import ImageCreationStorage
from app.normalization.money import parse_money, round_money
from app.normalization.normalize_rows import normalize_document, parse_quantity
from app.reports.csv_export import report_to_csv
from app.storage.sqlite import SQLiteStore


BASE_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BASE_DIR.parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
FRONTEND_DIST_DIR = PROJECT_DIR / "frontend" / "dist"
APP_VERSION = "0.1.0"
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
ALLOWED_PDF_CONTENT_TYPES = {"application/pdf", "application/x-pdf", "application/octet-stream"}

logger = logging.getLogger("local_po_invoice_checker")

app = FastAPI(title="PION Warehouse")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

store = SQLiteStore(DATA_DIR / "app.db")
model_cache = ModelCache(DATA_DIR / "app.db")
image_creation_store = ImageCreationStorage(DATA_DIR / "app.db")
extractor = ExtractionService()
local_ai = LocalAIInterface(settings_provider=lambda: _model_settings(), cache=model_cache)
app.include_router(create_image_creation_router(image_creation_store))


@app.on_event("startup")
def startup() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    store.init()
    model_cache.init()
    image_creation_store.init()


@app.get("/api/health")
def health() -> dict[str, object]:
    ollama_reachable, ollama_model_available = _ollama_health_snapshot()
    return {
        "status": "ok",
        "version": APP_VERSION,
        "mode": "local",
        "frontend_served": _frontend_is_built(),
        "ollama_reachable": ollama_reachable,
        "ollama_model_available": ollama_model_available,
    }


@app.get("/api/platform/status")
def platform_status() -> dict[str, object]:
    return {
        "app_name": "PION Warehouse",
        "version": APP_VERSION,
        "mode": "local",
        "modules": [
            {"id": "pion", "name": "PION", "status": "available"},
            {"id": "posters", "name": "Image Creation", "status": "available"},
            {"id": "settings", "name": "Warehouse Settings", "status": "scaffold"},
            {"id": "ai-settings", "name": "AI Provider Settings", "status": "scaffold"},
        ],
    }


@app.post("/api/upload")
async def upload(po_pdf: UploadFile | None = File(None), invoice_pdf: UploadFile | None = File(None)) -> dict[str, str]:
    if not po_pdf and not invoice_pdf:
        raise HTTPException(status_code=400, detail="Upload at least one PDF.")
    job_id = str(uuid.uuid4())
    store.create_job(job_id, "uploaded")
    if po_pdf:
        path = await _save_upload(job_id, "po", po_pdf)
        store.save_uploaded_file(job_id, "po", _safe_display_name(po_pdf.filename, "po.pdf"), path)
    if invoice_pdf:
        path = await _save_upload(job_id, "invoice", invoice_pdf)
        store.save_uploaded_file(job_id, "invoice", _safe_display_name(invoice_pdf.filename, "invoice.pdf"), path)
    return {"job_id": job_id, "status": "uploaded"}


@app.post("/api/analyze", response_model=JobResponse)
async def analyze(
    po_pdf: UploadFile = File(...), invoice_pdf: UploadFile = File(...), analysis_context: str | None = Form(None)
) -> JobResponse:
    job_id = str(uuid.uuid4())
    store.create_job(job_id, "running")
    stages: list[DebugStage] = []
    model_settings = _model_settings()
    parsed_context = _parse_analysis_context(analysis_context)
    try:
        start = time.perf_counter()
        po_path = await _save_upload(job_id, "po", po_pdf)
        invoice_path = await _save_upload(job_id, "invoice", invoice_pdf)
        store.save_uploaded_file(job_id, "po", _safe_display_name(po_pdf.filename, "po.pdf"), po_path)
        store.save_uploaded_file(job_id, "invoice", _safe_display_name(invoice_pdf.filename, "invoice.pdf"), invoice_path)
        stages.append(DebugStage(stage="uploading", duration_ms=_elapsed_ms(start)))

        start = time.perf_counter()
        po_raw = extractor.extract(po_path)
        invoice_raw = extractor.extract(invoice_path)
        _repair_rows_with_local_model(po_raw.rows, "po", model_settings)
        _repair_rows_with_local_model(invoice_raw.rows, "invoice", model_settings)
        stages.append(
            DebugStage(
                stage="extracting",
                duration_ms=_elapsed_ms(start),
                rows_found=len(po_raw.rows) + len(invoice_raw.rows),
                warnings_count=len(po_raw.warnings) + len(invoice_raw.warnings),
            )
        )

        start = time.perf_counter()
        po_normalized = normalize_document(po_raw.rows, "po", job_id)
        invoice_normalized = normalize_document(invoice_raw.rows, "invoice", job_id)
        po_rows = po_normalized.rows
        invoice_rows = invoice_normalized.rows
        stages.append(
            DebugStage(
                stage="normalizing",
                duration_ms=_elapsed_ms(start),
                rows_found=len(po_rows) + len(invoice_rows),
                warnings_count=len(po_normalized.warnings) + len(invoice_normalized.warnings),
                parse_failures=sum(1 for row in po_rows + invoice_rows if row.needs_review),
            )
        )

        store.save_rows(job_id, "po", po_rows)
        store.save_rows(job_id, "invoice", invoice_rows)

        start = time.perf_counter()
        report = build_discrepancy_report(
            job_id,
            po_rows,
            invoice_rows,
            po_normalized.totals,
            invoice_normalized.totals,
            po_raw.analysis,
            invoice_raw.analysis,
            local_ai=local_ai if model_settings.use_report_model_annotations else None,
            product_memory=store.list_product_memory_keys(),
            analysis_context=parsed_context,
        )
        stages.append(
            DebugStage(
                stage="comparing",
                duration_ms=_elapsed_ms(start),
                rows_found=len(po_rows) + len(invoice_rows),
                warnings_count=report.summary.manual_review_count,
                match_count=report.summary.matched_lines,
                mismatch_count=report.summary.mismatches,
                manual_review_count=report.summary.manual_review_count,
            )
        )
        for warning in po_raw.warnings:
            report.needs_manual_review.append(
                ManualReviewItem(
                    match_source="manual_review",
                    description="PO extraction",
                    reason=warning,
                    suggested_action="Review the PO PDF extraction preview.",
                )
            )
        for warning in invoice_raw.warnings:
            report.needs_manual_review.append(
                ManualReviewItem(
                    match_source="manual_review",
                    description="Invoice extraction",
                    reason=warning,
                    suggested_action="Review the invoice PDF extraction preview.",
                )
            )
        if report.debug:
            report.debug.stages = stages + report.debug.stages
            report.debug.extraction_warnings = po_raw.warnings + invoice_raw.warnings
            report.debug.normalization_warnings = po_normalized.warnings + invoice_normalized.warnings
        store.save_report(report)
        store.save_product_memory(report)
        store.update_job(job_id, "complete")
        logger.info(
            "job_complete job_id=%s matched=%s mismatches=%s manual_review=%s",
            job_id,
            report.summary.matched_lines,
            report.summary.mismatches,
            report.summary.manual_review_count,
        )
        return JobResponse(job_id=job_id, status="complete", report=report)
    except Exception as exc:
        store.update_job(job_id, "failed", str(exc))
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: str) -> JobResponse:
    _validate_job_id(job_id)
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return JobResponse(job_id=job_id, status=job["status"], report=store.get_report(job_id))


@app.get("/api/jobs")
def list_jobs() -> list[dict[str, object]]:
    return store.list_reports()


@app.get("/api/jobs/{job_id}/report")
def get_report(job_id: str):
    _validate_job_id(job_id)
    report = store.get_report(job_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found.")
    return report


@app.get("/api/jobs/{job_id}/export.csv", response_class=PlainTextResponse)
def export_csv(job_id: str) -> PlainTextResponse:
    _validate_job_id(job_id)
    report = store.get_report(job_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found.")
    return PlainTextResponse(report_to_csv(report), media_type="text/csv")


@app.get("/api/jobs/{job_id}/debug")
def get_debug(job_id: str):
    _validate_job_id(job_id)
    debug = store.get_debug(job_id)
    if not debug:
        raise HTTPException(status_code=404, detail="Debug data not found.")
    return debug


@app.post("/api/jobs/{job_id}/po-variations", response_model=PoVariationResponse)
def po_variations(job_id: str, request: PoVariationRequest) -> PoVariationResponse:
    _validate_job_id(job_id)
    report = store.get_report(job_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found.")
    return find_po_variations(report.extraction_preview.po_rows, request)


@app.get("/api/model/status", response_model=ModelStatus)
def model_status() -> ModelStatus:
    return local_ai.status()


@app.get("/api/model/available", response_model=list[OllamaModelInfo])
def available_models() -> list[OllamaModelInfo]:
    settings = _model_settings()
    try:
        return OllamaClient(
            base_url=settings.ollama_base_url,
            model_name=settings.selected_model or settings.ollama_model_name,
            timeout_seconds=min(settings.timeout_seconds, 20),
            temperature=settings.temperature,
            num_ctx=settings.num_ctx,
            keep_alive=settings.keep_alive,
        ).available_models()
    except Exception:
        return []


@app.post("/api/model/test")
def model_test(settings: ModelSettings | None = Body(default=None)) -> dict[str, object]:
    if settings is not None:
        return LocalAIInterface(settings_provider=lambda: settings).test_prompt()
    return local_ai.test_prompt()


@app.post("/api/model/normalize-description")
def normalize_description(request: NormalizeDescriptionRequest):
    return local_ai.normalize_description_with_model(request.raw_description, request.vendor_context)


@app.post("/api/model/compare-descriptions")
def compare_descriptions(request: CompareDescriptionsRequest):
    return local_ai.compare_descriptions_with_model(request.po_row, request.invoice_row, request.candidate_context)


@app.post("/api/model/summarize-report")
def summarize_report(request: SummarizeReportRequest):
    if request.job_id:
        report = store.get_report(request.job_id)
        if not report:
            raise HTTPException(status_code=404, detail="Report not found.")
        return local_ai.summarize_report_with_model(report.model_dump(mode="json"))
    return local_ai.summarize_report_with_model(request.report_json or {})


@app.get("/api/settings/model", response_model=ModelSettings)
def get_model_settings() -> ModelSettings:
    return _model_settings()


@app.post("/api/settings/model", response_model=ModelSettings)
def update_model_settings(settings: ModelSettings) -> ModelSettings:
    try:
        OllamaClient(
            base_url=settings.ollama_base_url,
            model_name=settings.selected_model or settings.ollama_model_name,
            timeout_seconds=settings.timeout_seconds,
            temperature=settings.temperature,
            num_ctx=settings.num_ctx,
            keep_alive=settings.keep_alive,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.save_setting("model", settings.model_dump(mode="json"))
    return settings


@app.get("/api/model/settings", response_model=ModelSettings)
def get_model_settings_compat() -> ModelSettings:
    return get_model_settings()


@app.post("/api/model/settings", response_model=ModelSettings)
def update_model_settings_compat(settings: ModelSettings) -> ModelSettings:
    return update_model_settings(settings)


@app.get("/{frontend_path:path}", include_in_schema=False)
def serve_frontend(frontend_path: str):
    if frontend_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API route not found.")
    index_path = FRONTEND_DIST_DIR / "index.html"
    if not index_path.exists():
        return HTMLResponse(
            """
            <!doctype html>
            <html>
              <head><title>Local PO Invoice Checker</title></head>
              <body style="font-family: system-ui, -apple-system, Segoe UI, sans-serif; margin: 40px; line-height: 1.5;">
                <h1>Local PO Invoice Checker backend is running</h1>
                <p>The frontend production bundle was not found.</p>
                <p>Run the worker start script from the project folder, or run <code>npm run build</code> inside <code>frontend</code>.</p>
                <p>API health is available at <a href="/api/health">/api/health</a>.</p>
              </body>
            </html>
            """,
            status_code=503,
        )
    if frontend_path:
        requested_path = (FRONTEND_DIST_DIR / frontend_path).resolve()
        dist_root = FRONTEND_DIST_DIR.resolve()
        if requested_path.is_file() and (requested_path == dist_root or dist_root in requested_path.parents):
            return FileResponse(requested_path)
    return FileResponse(index_path)


async def _save_upload(job_id: str, document_type: str, upload: UploadFile) -> Path:
    _validate_job_id(job_id)
    filename = _safe_display_name(upload.filename, f"{document_type}.pdf")
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF uploads are supported.")
    if upload.content_type and upload.content_type not in ALLOWED_PDF_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Upload content type must be application/pdf.")
    job_dir = UPLOAD_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{document_type}.pdf"
    path = (job_dir / safe_name).resolve()
    if UPLOAD_DIR.resolve() not in path.parents:
        raise HTTPException(status_code=400, detail="Invalid upload path.")
    total = 0
    first_chunk = True
    try:
        with path.open("wb") as handle:
            while chunk := await upload.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="PDF upload exceeds the 25 MB limit.")
                if first_chunk:
                    first_chunk = False
                    if not chunk.startswith(b"%PDF"):
                        raise HTTPException(status_code=400, detail="Uploaded file does not look like a PDF.")
                handle.write(chunk)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    if total == 0:
        path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded PDF is empty.")
    return path


def _model_settings() -> ModelSettings:
    raw = store.get_setting("model")
    if raw is None:
        return _default_model_settings()
    try:
        return ModelSettings.model_validate(raw)
    except Exception:
        return _default_model_settings()


def _default_model_settings() -> ModelSettings:
    settings = ModelSettings()
    selected_model = settings.recommended_model
    try:
        client = OllamaClient(
            base_url=settings.ollama_base_url,
            model_name=selected_model,
            timeout_seconds=2,
            temperature=settings.temperature,
            num_ctx=settings.num_ctx,
            keep_alive=settings.keep_alive,
        )
        model_names = [model.name for model in client.available_models()]
        if settings.recommended_model in model_names:
            selected_model = settings.recommended_model
        elif model_names:
            selected_model = model_names[0]
    except Exception:
        selected_model = settings.recommended_model
    return ModelSettings(ollama_model_name=selected_model, selected_model=selected_model)


def _frontend_is_built() -> bool:
    return FRONTEND_DIST_DIR.exists() and (FRONTEND_DIST_DIR / "index.html").is_file()


def _ollama_health_snapshot() -> tuple[bool, bool]:
    settings = _model_settings()
    try:
        client = OllamaClient(
            base_url=settings.ollama_base_url,
            model_name=settings.selected_model or settings.ollama_model_name,
            timeout_seconds=5,
            temperature=settings.temperature,
            num_ctx=settings.num_ctx,
            keep_alive=settings.keep_alive,
        )
    except ValueError:
        return False, False
    try:
        with httpx.Client(timeout=1.5) as http_client:
            response = http_client.get(f"{client.base_url}/api/tags")
        response.raise_for_status()
        payload = response.json()
    except Exception:
        return False, False
    models = payload.get("models", []) if isinstance(payload, dict) else []
    model_names = {str(model.get("name")) for model in models if isinstance(model, dict) and model.get("name")}
    selected_model = settings.selected_model or settings.ollama_model_name
    return True, selected_model in model_names


def _parse_analysis_context(raw_context: str | None) -> AnalysisContext | None:
    if not raw_context:
        return None
    try:
        payload = json.loads(raw_context)
        return AnalysisContext.model_validate(payload)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid analysis_context: {exc}") from exc


def _repair_rows_with_local_model(rows: list[RawRow], document_type: str, settings: ModelSettings | None = None) -> None:
    settings = settings or _model_settings()
    if not settings.use_local_model or not settings.use_extraction_repair or settings.max_extraction_repair_rows <= 0:
        return
    status = local_ai.status()
    if not status.reachable or status.error:
        return
    attempted = 0
    for row in rows:
        if attempted >= settings.max_extraction_repair_rows:
            break
        if not _row_needs_model_repair(row):
            continue
        attempted += 1
        payload = {
            "document_type": document_type,
            "columns": row.columns,
            "raw_text": row.raw_text,
            "raw_cells": row.raw_cells,
            "visual_lines": row.visual_lines,
            "raw_words": row.raw_words[:80],
            "warnings": row.warnings,
        }
        result = local_ai.repair_extracted_row_with_model(payload)
        if not result.used_model:
            continue
        repaired = _validated_model_repair(row, result.model_dump(mode="json"))
        if repaired is None:
            row.warnings.append("Local model suggested an extraction repair, but deterministic validation rejected it.")
            continue
        row.columns.update(repaired)
        row.extracted_fields = dict(row.columns)
        row.candidate_columns = list(row.columns.keys())
        row.source_strategy = f"{row.source_strategy or row.source_extractor or 'extraction'}+ollama_repair"
        row.quality_score = max(row.quality_score or 0.0, min(float(result.confidence), 0.92))
        row.confidence = max(row.confidence, min(float(result.confidence), 0.92))
        row.warnings.append(f"Local model advisory extraction repair applied: {result.reason}")


def _row_needs_model_repair(row: RawRow) -> bool:
    return (row.confidence < 0.85) or bool(row.warnings) or not _raw_row_math_valid(row)


def _validated_model_repair(row: RawRow, payload: dict[str, object]) -> dict[str, str] | None:
    visible_text = " ".join([row.raw_text or "", " ".join(row.raw_cells), " ".join(row.visual_lines)]).upper()
    quantity = _string_or_none(payload.get("quantity"))
    unit_price = _string_or_none(payload.get("unit_price"))
    line_total = _string_or_none(payload.get("line_total"))
    if not quantity or not unit_price or not line_total:
        return None
    parsed_quantity = parse_quantity(quantity)
    parsed_unit = parse_money(unit_price)
    parsed_total = parse_money(line_total)
    if parsed_quantity is None or parsed_unit is None or parsed_total is None:
        return None
    calculated = round_money(parsed_quantity * parsed_unit)
    if calculated is None or abs(calculated - parsed_total) > Decimal("0.02"):
        return None
    for value in (quantity, unit_price, line_total):
        if _literal_missing(value, visible_text):
            return None

    repaired: dict[str, str] = {
        "quantity": quantity,
        "unit price": unit_price,
        "line total": line_total,
    }
    for output_key, model_key in (
        ("line", "line_number"),
        ("item", "item_number"),
        ("barcode", "barcode"),
        ("sku", "sku"),
        ("description", "description"),
    ):
        value = _string_or_none(payload.get(model_key))
        if value:
            if output_key in {"line", "item", "barcode", "sku"} and _literal_missing(value, visible_text):
                return None
            repaired[output_key] = value
    return repaired


def _raw_row_math_valid(row: RawRow) -> bool:
    quantity = parse_quantity(row.columns.get("quantity"))
    unit_price = parse_money(row.columns.get("unit price"))
    line_total = parse_money(row.columns.get("line total"))
    if quantity is None or unit_price is None or line_total is None:
        return False
    calculated = round_money(quantity * unit_price)
    return calculated is not None and abs(calculated - line_total) <= Decimal("0.02")


def _string_or_none(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _literal_missing(value: str, visible_text: str) -> bool:
    normalized = value.upper().replace("$", "")
    compact_visible = visible_text.replace("$", "")
    return normalized not in compact_visible


def _safe_display_name(filename: str | None, fallback: str) -> str:
    name = Path(filename or fallback).name
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip()
    return name or fallback


def _validate_job_id(job_id: str) -> None:
    try:
        uuid.UUID(job_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid job id.") from exc


def _elapsed_ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)
