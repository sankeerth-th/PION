from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[3]
PROJECT_DIR = BASE_DIR.parent
BACKEND_ENV_PATH = PROJECT_DIR / "backend" / ".env"


def load_backend_env(path: Path = BACKEND_ENV_PATH) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class ImageCreationSettings:
    openai_api_key: str | None
    openai_image_model: str
    max_input_images_per_run: int
    daily_image_limit: int
    output_dir: Path
    auth_enabled: bool
    username: str
    password_hash: str | None
    session_secret: str

    @property
    def openai_configured(self) -> bool:
        key = (self.openai_api_key or "").strip()
        return bool(key and key != "your_real_key_here" and not key.lower().startswith("your_"))


def image_creation_settings() -> ImageCreationSettings:
    load_backend_env()
    output_dir_raw = os.getenv("OPENAI_IMAGE_OUTPUT_DIR", "./backend/data/generated_images")
    output_dir = Path(output_dir_raw)
    if not output_dir.is_absolute():
        output_dir = PROJECT_DIR / output_dir
    password_hash = os.getenv("IMAGE_CREATION_PASSWORD_HASH") or DEV_DEFAULT_PASSWORD_HASH
    session_secret = os.getenv("IMAGE_CREATION_SESSION_SECRET") or f"{password_hash}:{os.getenv('IMAGE_CREATION_USERNAME', 'Sankeerth')}"
    return ImageCreationSettings(
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        openai_image_model=os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2"),
        max_input_images_per_run=_int_env("OPENAI_IMAGE_MAX_INPUT_IMAGES_PER_RUN", 10),
        daily_image_limit=_int_env("OPENAI_IMAGE_DAILY_IMAGE_LIMIT", 15),
        output_dir=output_dir,
        auth_enabled=_bool_env("IMAGE_CREATION_AUTH_ENABLED", True),
        username=os.getenv("IMAGE_CREATION_USERNAME", "Sankeerth"),
        password_hash=password_hash,
        session_secret=session_secret,
    )


def _int_env(key: str, fallback: int) -> int:
    try:
        return int(os.getenv(key, str(fallback)))
    except ValueError:
        return fallback


def _bool_env(key: str, fallback: bool) -> bool:
    value = os.getenv(key)
    if value is None:
        return fallback
    return value.strip().lower() in {"1", "true", "yes", "on"}


DEV_DEFAULT_PASSWORD_HASH = (
    "pbkdf2_sha256$260000$cGlvbi1pbWFnZS1jcmVhdGlvbi1kZXYtc2FsdA$"
    "ONGjIkDykBelEktj7ucDU47kYAMykq3vHoXZGFC-2ps"
)
