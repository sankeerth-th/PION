from __future__ import annotations

from pydantic import BaseModel, Field


class ImageCreationLoginRequest(BaseModel):
    username: str
    password: str


class ImageCreationAuthStatus(BaseModel):
    authenticated: bool
    username: str | None = None


class ImageCreationStatus(BaseModel):
    openai_configured: bool
    model: str
    max_input_images_per_run: int
    daily_image_limit: int
    used_today: int
    remaining_today: int
    logo_available: bool


class ImageCreationUsage(BaseModel):
    date: str
    used_today: int
    remaining_today: int
    daily_image_limit: int


class GeneratedImage(BaseModel):
    image_id: str
    url: str
    filename: str


class ImageGenerationResponse(BaseModel):
    ok: bool
    job_id: str
    images: list[GeneratedImage]
    prompt_used: str
    warnings: list[str] = Field(default_factory=list)
    usage: ImageCreationUsage


class StoreProfile(BaseModel):
    key: str
    display_name: str
    address: str


class PromptBuildInput(BaseModel):
    store_key: str
    intent: str
    product_group: str | None = None
    variations: list[str] = Field(default_factory=list)
    user_prompt: str | None = None
    logo_available: bool = False
