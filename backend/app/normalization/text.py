from __future__ import annotations

import re
import unicodedata


def clean_identifier(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null", "-", "--"}:
        return None
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"\s+", "", text)
    text = re.sub(r"[/|]+", "-", text)
    text = re.sub(r"[^A-Za-z0-9._\-]", "", text)
    return text.upper() or None


def clean_barcode(value: object) -> str | None:
    if value is None:
        return None
    text = unicodedata.normalize("NFKC", str(value))
    digits = re.sub(r"\D", "", text)
    return digits or None


def normalize_description(value: object) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value)).lower()
    text = re.sub(r"([./&+-])\1+", " ", text)
    text = re.sub(r"[^\w\s./&+-]+", " ", text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\b(ea)\b", "each", text)
    text = re.sub(r"\b(cs)\b", "case", text)
    return re.sub(r"\s+", " ", text).strip()


def display_text(value: object) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()
