from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import sqlite3
from typing import Any

from app.models.schemas import DiscrepancyReport, JobDebug, NormalizedRow


class SQLiteStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def init(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    error TEXT
                );
                CREATE TABLE IF NOT EXISTS uploaded_files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL,
                    document_type TEXT NOT NULL,
                    file_name TEXT NOT NULL,
                    path TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS extracted_rows (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL,
                    document_type TEXT NOT NULL,
                    rows_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS discrepancy_reports (
                    job_id TEXT PRIMARY KEY,
                    report_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS job_debug (
                    job_id TEXT PRIMARY KEY,
                    debug_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS row_corrections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL,
                    row_id TEXT NOT NULL,
                    corrected_field TEXT NOT NULL,
                    old_value TEXT,
                    new_value TEXT,
                    reason TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS model_cache (
                    cache_key TEXT PRIMARY KEY,
                    task_type TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    request_json TEXT NOT NULL,
                    response_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    last_used_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS product_family_memory (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    family_key TEXT NOT NULL,
                    source_job_id TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def create_job(self, job_id: str, status: str = "created") -> None:
        now = _now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO jobs (id, status, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (job_id, status, now, now),
            )

    def update_job(self, job_id: str, status: str, error: str | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE jobs SET status = ?, updated_at = ?, error = ? WHERE id = ?",
                (status, _now(), error, job_id),
            )

    def save_uploaded_file(self, job_id: str, document_type: str, file_name: str, path: Path) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO uploaded_files (job_id, document_type, file_name, path, created_at) VALUES (?, ?, ?, ?, ?)",
                (job_id, document_type, file_name, str(path), _now()),
            )

    def save_rows(self, job_id: str, document_type: str, rows: list[NormalizedRow]) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO extracted_rows (job_id, document_type, rows_json, created_at) VALUES (?, ?, ?, ?)",
                (job_id, document_type, json.dumps([row.model_dump(mode="json") for row in rows]), _now()),
            )

    def save_report(self, report: DiscrepancyReport) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO discrepancy_reports (job_id, report_json, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET report_json = excluded.report_json, created_at = excluded.created_at
                """,
                (report.job_id, report.model_dump_json(), _now()),
            )
            if report.debug:
                conn.execute(
                    """
                    INSERT INTO job_debug (job_id, debug_json, created_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(job_id) DO UPDATE SET debug_json = excluded.debug_json, created_at = excluded.created_at
                    """,
                    (report.job_id, report.debug.model_dump_json(), _now()),
                )

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return dict(row) if row else None

    def list_reports(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT j.id, j.status, j.created_at, j.updated_at, r.report_json
                FROM jobs j
                JOIN discrepancy_reports r ON r.job_id = j.id
                ORDER BY j.updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        output: list[dict[str, Any]] = []
        for row in rows:
            report = json.loads(row["report_json"])
            summary = report.get("summary", {})
            output.append(
                {
                    "job_id": row["id"],
                    "status": row["status"],
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                    "po_total": summary.get("po_total"),
                    "invoice_total": summary.get("invoice_total"),
                    "difference": summary.get("difference"),
                    "matched_lines": summary.get("matched_lines", 0),
                    "mismatches": summary.get("mismatches", 0),
                    "manual_review_count": summary.get("manual_review_count", 0),
                    "main_reason": summary.get("main_reason", ""),
                }
            )
        return output

    def get_report(self, job_id: str) -> DiscrepancyReport | None:
        with self._connect() as conn:
            row = conn.execute("SELECT report_json FROM discrepancy_reports WHERE job_id = ?", (job_id,)).fetchone()
            if not row:
                return None
            return DiscrepancyReport.model_validate_json(row["report_json"])

    def get_debug(self, job_id: str) -> JobDebug | None:
        with self._connect() as conn:
            row = conn.execute("SELECT debug_json FROM job_debug WHERE job_id = ?", (job_id,)).fetchone()
            if not row:
                report = self.get_report(job_id)
                return report.debug if report else None
            return JobDebug.model_validate_json(row["debug_json"])

    def get_setting(self, key: str) -> Any | None:
        with self._connect() as conn:
            row = conn.execute("SELECT value_json FROM settings WHERE key = ?", (key,)).fetchone()
            if not row:
                return None
            return json.loads(row["value_json"])

    def save_setting(self, key: str, value: Any) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                """,
                (key, json.dumps(value), _now()),
            )

    def save_product_memory(self, report: DiscrepancyReport) -> None:
        rows = []
        for item in report.product_group_reviews:
            rows.append(
                (
                    item.family_key,
                    report.job_id,
                    json.dumps(
                        {
                            "po_description": item.po_description,
                            "invoice_descriptions": item.invoice_descriptions,
                            "confidence_score": item.confidence_score,
                        }
                    ),
                    _now(),
                )
            )
        if not rows:
            return
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO product_family_memory (family_key, source_job_id, metadata_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                rows,
            )

    def list_product_memory_keys(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT family_key FROM product_family_memory ORDER BY family_key"
            ).fetchall()
            return [str(row["family_key"]) for row in rows]

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn


def _now() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")
