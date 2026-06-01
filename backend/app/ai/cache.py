from __future__ import annotations

from datetime import datetime
import hashlib
import json
import logging
from pathlib import Path
import sqlite3
from typing import Any


logger = logging.getLogger(__name__)


class ModelCache:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def init(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS model_cache (
                    cache_key TEXT PRIMARY KEY,
                    task_type TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    request_json TEXT NOT NULL,
                    response_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    last_used_at TEXT NOT NULL
                )
                """
            )

    def key(self, task_type: str, model_name: str, request: dict[str, Any], prompt_schema_hash: str | None = None) -> str:
        payload = json.dumps(
            {
                "task_type": task_type,
                "model_name": model_name,
                "prompt_schema_hash": prompt_schema_hash,
                "input_hash": _hash_payload(request),
            },
            sort_keys=True,
            default=str,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def get(self, cache_key: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT response_json FROM model_cache WHERE cache_key = ?", (cache_key,)).fetchone()
            if not row:
                logger.info("model_cache miss key=%s", cache_key[:12])
                return None
            conn.execute("UPDATE model_cache SET last_used_at = ? WHERE cache_key = ?", (_now(), cache_key))
        logger.info("model_cache hit key=%s", cache_key[:12])
        return json.loads(row["response_json"])

    def set(self, cache_key: str, task_type: str, model_name: str, request: dict[str, Any], response: dict[str, Any]) -> None:
        now = _now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO model_cache (cache_key, task_type, model_name, request_json, response_json, created_at, last_used_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET response_json = excluded.response_json, last_used_at = excluded.last_used_at
                """,
                (
                    cache_key,
                    task_type,
                    model_name,
                    json.dumps(request, sort_keys=True, default=str),
                    json.dumps(response, sort_keys=True, default=str),
                    now,
                    now,
                ),
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn


def _now() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")


def _hash_payload(value: dict[str, Any]) -> str:
    payload = json.dumps(value, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
