from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
import sqlite3


class ImageCreationStorage:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def init(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS image_generation_usage (
                    date TEXT NOT NULL,
                    username TEXT NOT NULL,
                    input_images_used INTEGER NOT NULL DEFAULT 0,
                    generation_count INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (date, username)
                );
                CREATE TABLE IF NOT EXISTS generated_images (
                    image_id TEXT PRIMARY KEY,
                    username TEXT NOT NULL,
                    job_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    path TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def used_today(self, username: str, usage_date: str | None = None) -> int:
        usage_date = usage_date or today_key()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT generation_count FROM image_generation_usage WHERE date = ? AND username = ?",
                (usage_date, username),
            ).fetchone()
        return int(row["generation_count"]) if row else 0

    def record_usage(self, username: str, generated_images: int, input_images: int = 0, usage_date: str | None = None) -> None:
        usage_date = usage_date or today_key()
        now = _now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO image_generation_usage (date, username, input_images_used, generation_count, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(date, username) DO UPDATE SET
                    input_images_used = input_images_used + excluded.input_images_used,
                    generation_count = generation_count + excluded.generation_count,
                    updated_at = excluded.updated_at
                """,
                (usage_date, username, input_images, generated_images, now),
            )

    def save_generated_image(self, image_id: str, username: str, job_id: str, filename: str, path: Path, prompt: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO generated_images (image_id, username, job_id, filename, path, prompt, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (image_id, username, job_id, filename, str(path), prompt, _now()),
            )

    def image_path(self, image_id: str, username: str) -> tuple[Path, str] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT path, filename FROM generated_images WHERE image_id = ? AND username = ?",
                (image_id, username),
            ).fetchone()
        if not row:
            return None
        return Path(row["path"]), str(row["filename"])

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn


def today_key() -> str:
    return date.today().isoformat()


def _now() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")
