from __future__ import annotations

import base64
from pathlib import Path
from typing import Protocol

import httpx

from app.modules.posters.config import ImageCreationSettings, PROJECT_DIR


STORE_PROFILES = {
    "memphis": {
        "display_name": "Novelty King Memphis",
        "address": "3090 Broad Ave, Memphis, TN 38112",
    },
    "collierville": {
        "display_name": "Novelty King Collierville",
        "address": "325 S Byhalia Rd, Collierville, TN 38017",
    },
}


class ImageService(Protocol):
    def generate(self, prompt: str, image_paths: list[Path], settings: ImageCreationSettings) -> list[bytes]:
        ...


class OpenAIImageService:
    def generate(self, prompt: str, image_paths: list[Path], settings: ImageCreationSettings) -> list[bytes]:
        if not settings.openai_configured:
            raise RuntimeError("OpenAI API key is not configured.")
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("OpenAI Python SDK is not installed. Run pip install -r backend/requirements.txt.") from exc

        client = OpenAI(api_key=settings.openai_api_key)
        if image_paths:
            handles = [path.open("rb") for path in image_paths]
            try:
                response = client.images.edit(
                    model=settings.openai_image_model,
                    image=handles,
                    prompt=prompt,
                    size="1024x1024",
                )
            finally:
                for handle in handles:
                    handle.close()
        else:
            response = client.images.generate(
                model=settings.openai_image_model,
                prompt=prompt,
                size="1024x1024",
            )
        return [_image_bytes(item) for item in response.data]


def build_prompt(
    *,
    store_key: str,
    intent: str,
    product_group: str | None,
    variations: list[str],
    user_prompt: str | None,
    logo_available: bool,
    has_uploaded_images: bool,
) -> tuple[str, list[str]]:
    store = STORE_PROFILES.get(store_key, STORE_PROFILES["memphis"])
    warnings: list[str] = []
    product_text = (product_group or "General product").strip()
    variation_text = ", ".join(_clean_text(value) for value in variations if _clean_text(value)) or "None provided"
    user_text = _clean_text(user_prompt or "")
    if not logo_available:
        warnings.append("Logo not uploaded yet; prompt does not claim a logo is included.")
    reference_line = (
        "Use the uploaded product images as visual reference."
        if has_uploaded_images
        else "No product reference images were uploaded; create a text-prompt product promo without inventing exact packaging."
    )
    logo_line = (
        "A Novelty King logo reference image is included with the image inputs. Use that exact logo if branding is requested; do not invent a different logo."
        if logo_available
        else "Do not include or invent a logo."
    )
    prompt = "\n".join(
        [
            f"You are creating a clean retail product promo image for {store['display_name']}.",
            f"Store address context: {store['address']}.",
            reference_line,
            "Preserve product packaging appearance, labels, logos, shape, and color when product photos are uploaded.",
            "Do not invent prices, discounts, flavors, medical claims, intoxication claims, or unavailable products.",
            "If text is included, keep it short, readable, and suitable for WhatsApp.",
            "Use a clean premium warehouse promo style with uncluttered background and accurate product focus.",
            logo_line,
            f"Template intent: {intent}.",
            f"Product group: {product_text}.",
            f"Visible variations/flavors to use only if text is included: {variation_text}.",
            f"User instructions: {user_text or 'Create a professional product display image.'}",
        ]
    )
    if _age_restricted(product_text, variations):
        prompt += "\nIf poster text appears, include a small '21+ only' note."
    return prompt, warnings


def logo_asset_available() -> bool:
    return logo_asset_path() is not None


def logo_asset_path() -> Path | None:
    candidates = [
        PROJECT_DIR / "backend" / "data" / "assets" / "novelty-king-logo.png",
        PROJECT_DIR / "frontend" / "public" / "assets" / "novelty-king-logo.png",
    ]
    return next((path for path in candidates if path.is_file()), None)


def _image_bytes(item: object) -> bytes:
    b64_json = getattr(item, "b64_json", None)
    if b64_json:
        return base64.b64decode(b64_json)
    url = getattr(item, "url", None)
    if url:
        response = httpx.get(url, timeout=30)
        response.raise_for_status()
        return response.content
    raise RuntimeError("OpenAI image response did not include image data.")


def _clean_text(value: str) -> str:
    return " ".join(str(value).replace("\x00", "").split())[:700]


def _age_restricted(product_group: str, variations: list[str]) -> bool:
    text = " ".join([product_group, *variations]).lower()
    return any(token in text for token in ["thc", "thca", "hemp", "vape", "nicotine", "tobacco", "cigar", "disposable"])
