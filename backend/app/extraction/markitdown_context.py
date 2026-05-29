from __future__ import annotations

from pathlib import Path


def markdown_context_for_pdf(file_path: Path) -> str | None:
    """Optional readable context only. Never used for final math or row values."""
    try:
        from markitdown import MarkItDown
    except Exception:
        return None
    try:
        result = MarkItDown().convert(str(file_path))
    except Exception:
        return None
    text = getattr(result, "text_content", None)
    if not text:
        return None
    return text[:20000]
