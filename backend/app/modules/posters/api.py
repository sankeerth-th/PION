from __future__ import annotations

import json
from pathlib import Path
import uuid

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse

from app.modules.posters.auth import (
    authenticated_username,
    login_response,
    logout_response,
    require_auth,
    verify_password,
)
from app.modules.posters.config import image_creation_settings
from app.modules.posters.openai_image_service import (
    ImageService,
    OpenAIImageService,
    build_prompt,
    logo_asset_available,
    logo_asset_path,
)
from app.modules.posters.schemas import (
    GeneratedImage,
    ImageCreationAuthStatus,
    ImageCreationLoginRequest,
    ImageCreationStatus,
    ImageCreationUsage,
    ImageGenerationResponse,
)
from app.modules.posters.storage import ImageCreationStorage, today_key


ALLOWED_IMAGE_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
}
MAX_IMAGE_BYTES = 10 * 1024 * 1024


def create_image_creation_router(storage: ImageCreationStorage, service: ImageService | None = None) -> APIRouter:
    router = APIRouter(prefix="/api/image-creation", tags=["image-creation"])
    image_service = service or OpenAIImageService()

    @router.post("/login")
    def login(payload: ImageCreationLoginRequest, response: Response) -> dict[str, bool]:
        settings = image_creation_settings()
        username_ok = payload.username == settings.username
        password_ok = verify_password(payload.password, settings.password_hash)
        if not username_ok or not password_ok:
            raise HTTPException(status_code=401, detail="Invalid username or password.")
        login_response(response, payload.username, settings)
        return {"ok": True}

    @router.post("/logout")
    def logout(response: Response) -> dict[str, bool]:
        logout_response(response)
        return {"ok": True}

    @router.get("/auth/status", response_model=ImageCreationAuthStatus)
    def auth_status(request: Request) -> ImageCreationAuthStatus:
        settings = image_creation_settings()
        username = authenticated_username(request, settings)
        return ImageCreationAuthStatus(authenticated=bool(username), username=username)

    @router.get("/status", response_model=ImageCreationStatus)
    def status(request: Request) -> ImageCreationStatus:
        settings = image_creation_settings()
        username = require_auth(request, settings)
        used = storage.used_today(username)
        return ImageCreationStatus(
            openai_configured=settings.openai_configured,
            model=settings.openai_image_model,
            max_input_images_per_run=settings.max_input_images_per_run,
            daily_image_limit=settings.daily_image_limit,
            used_today=used,
            remaining_today=max(settings.daily_image_limit - used, 0),
            logo_available=logo_asset_available(),
        )

    @router.get("/usage", response_model=ImageCreationUsage)
    def usage(request: Request) -> ImageCreationUsage:
        settings = image_creation_settings()
        username = require_auth(request, settings)
        return _usage_payload(storage, username, settings.daily_image_limit)

    @router.post("/generate", response_model=ImageGenerationResponse)
    async def generate(
        request: Request,
        store_key: str = Form(...),
        intent: str = Form(...),
        product_group: str = Form(""),
        variations_json: str = Form("[]"),
        user_prompt: str = Form(""),
        images: list[UploadFile] | None = File(None),
    ) -> ImageGenerationResponse:
        settings = image_creation_settings()
        username = require_auth(request, settings)
        uploads = images or []
        if len(uploads) > settings.max_input_images_per_run:
            raise HTTPException(status_code=400, detail=f"Maximum {settings.max_input_images_per_run} images per run.")
        used = storage.used_today(username)
        remaining = settings.daily_image_limit - used
        if remaining < 1:
            raise HTTPException(status_code=429, detail="Daily image limit reached for today.")
        if not settings.openai_configured:
            raise HTTPException(status_code=503, detail="OpenAI API key is not configured.")

        variations = _parse_variations(variations_json)
        logo_path = logo_asset_path()
        prompt, warnings = build_prompt(
            store_key=store_key,
            intent=intent,
            product_group=product_group,
            variations=variations,
            user_prompt=user_prompt,
            logo_available=logo_path is not None,
            has_uploaded_images=bool(uploads),
        )
        job_id = str(uuid.uuid4())
        input_dir = settings.output_dir / today_key() / job_id / "inputs"
        output_dir = settings.output_dir / today_key() / job_id
        input_dir.mkdir(parents=True, exist_ok=True)
        output_dir.mkdir(parents=True, exist_ok=True)
        input_paths = [await _save_upload(upload, input_dir, index) for index, upload in enumerate(uploads, start=1)]
        reference_paths = [*input_paths]
        if logo_path is not None:
            reference_paths.append(logo_path)
            warnings.append("Novelty King logo reference was included with the backend image inputs.")

        try:
            generated_bytes = image_service.generate(prompt=prompt, image_paths=reference_paths, settings=settings)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Image generation failed: {exc}") from exc

        if not generated_bytes:
            raise HTTPException(status_code=502, detail="Image generation returned no images.")
        generated_count = len(generated_bytes)
        if generated_count > remaining:
            raise HTTPException(status_code=429, detail="Daily image limit reached for today.")

        storage.record_usage(username, generated_count, input_images=len(uploads))
        images_out: list[GeneratedImage] = []
        for index, data in enumerate(generated_bytes, start=1):
            image_id = str(uuid.uuid4())
            filename = f"generated-{index}.png"
            output_path = (output_dir / filename).resolve()
            if settings.output_dir.resolve() not in output_path.parents:
                raise HTTPException(status_code=500, detail="Invalid generated image path.")
            output_path.write_bytes(data)
            storage.save_generated_image(image_id, username, job_id, filename, output_path, prompt)
            images_out.append(GeneratedImage(image_id=image_id, url=f"/api/image-creation/images/{image_id}", filename=filename))

        return ImageGenerationResponse(
            ok=True,
            job_id=job_id,
            images=images_out,
            prompt_used=prompt,
            warnings=warnings,
            usage=_usage_payload(storage, username, settings.daily_image_limit),
        )

    @router.get("/images/{image_id}")
    def generated_image(image_id: str, request: Request):
        settings = image_creation_settings()
        username = require_auth(request, settings)
        if not _valid_uuid(image_id):
            raise HTTPException(status_code=400, detail="Invalid image id.")
        record = storage.image_path(image_id, username)
        if not record:
            raise HTTPException(status_code=404, detail="Image not found.")
        path, filename = record
        if not path.is_file() or settings.output_dir.resolve() not in path.resolve().parents:
            raise HTTPException(status_code=404, detail="Image not found.")
        return FileResponse(path, media_type="image/png", filename=filename)

    return router


async def _save_upload(upload: UploadFile, target_dir: Path, index: int) -> Path:
    suffix = _validate_upload_metadata(upload)
    data = await upload.read()
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image upload exceeds the 10 MB limit.")
    _validate_image_signature(data, suffix)
    path = (target_dir / f"input-{index}{suffix}").resolve()
    if target_dir.resolve() not in path.parents:
        raise HTTPException(status_code=400, detail="Invalid image path.")
    path.write_bytes(data)
    return path


def _validate_upload_metadata(upload: UploadFile) -> str:
    content_type = (upload.content_type or "").lower()
    suffix = Path(upload.filename or "").suffix.lower()
    expected = ALLOWED_IMAGE_TYPES.get(content_type)
    if not expected or suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise HTTPException(status_code=400, detail="Only PNG, JPG, JPEG, and WEBP images are supported.")
    if suffix == ".jpeg":
        suffix = ".jpg"
    return suffix


def _validate_image_signature(data: bytes, suffix: str) -> None:
    if suffix == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n"):
        return
    if suffix == ".jpg" and data.startswith(b"\xff\xd8\xff"):
        return
    if suffix == ".webp" and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return
    raise HTTPException(status_code=400, detail="Uploaded file does not look like a supported image.")


def _parse_variations(raw: str) -> list[str]:
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="variations_json must be a JSON array.") from exc
    if not isinstance(parsed, list):
        raise HTTPException(status_code=400, detail="variations_json must be a JSON array.")
    return [str(item)[:120] for item in parsed[:100]]


def _usage_payload(storage: ImageCreationStorage, username: str, daily_limit: int) -> ImageCreationUsage:
    used = storage.used_today(username)
    return ImageCreationUsage(
        date=today_key(),
        used_today=used,
        remaining_today=max(daily_limit - used, 0),
        daily_image_limit=daily_limit,
    )


def _valid_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
        return True
    except ValueError:
        return False
