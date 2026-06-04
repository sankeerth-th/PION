from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.posters.api import create_image_creation_router
from app.modules.posters.auth import hash_password
from app.modules.posters.config import image_creation_settings
from app.modules.posters.openai_image_service import PROJECT_DIR, build_prompt
from app.modules.posters.storage import ImageCreationStorage


PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


class MockImageService:
    def __init__(self, fail: bool = False, generated_count: int = 1) -> None:
        self.fail = fail
        self.generated_count = generated_count
        self.calls = 0
        self.last_image_paths = []

    def generate(self, prompt, image_paths, settings):
        self.calls += 1
        self.last_image_paths = list(image_paths)
        if self.fail:
            raise RuntimeError("mock failure")
        return [PNG_BYTES for _ in range(self.generated_count)]


def client(tmp_path: Path, monkeypatch, service: MockImageService | None = None) -> tuple[TestClient, ImageCreationStorage, MockImageService]:
    monkeypatch.setenv("IMAGE_CREATION_USERNAME", "Sankeerth")
    monkeypatch.setenv("IMAGE_CREATION_PASSWORD_HASH", hash_password("Sankeerth", salt=b"test-salt"))
    monkeypatch.setenv("OPENAI_IMAGE_OUTPUT_DIR", str(tmp_path / "generated"))
    monkeypatch.setenv("OPENAI_IMAGE_DAILY_IMAGE_LIMIT", "15")
    monkeypatch.setenv("OPENAI_IMAGE_MAX_INPUT_IMAGES_PER_RUN", "10")
    storage = ImageCreationStorage(tmp_path / "app.db")
    storage.init()
    app = FastAPI()
    mock = service or MockImageService()
    app.include_router(create_image_creation_router(storage, mock))
    return TestClient(app), storage, mock


def login(test_client: TestClient) -> None:
    response = test_client.post("/api/image-creation/login", json={"username": "Sankeerth", "password": "Sankeerth"})
    assert response.status_code == 200


def test_status_works_without_openai_key(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    test_client, _storage, _service = client(tmp_path, monkeypatch)
    login(test_client)

    response = test_client.get("/api/image-creation/status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["openai_configured"] is False
    assert "openai_api_key" not in payload
    assert "api_key" not in payload


def test_generate_rejects_unauthenticated(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    test_client, _storage, _service = client(tmp_path, monkeypatch)

    response = test_client.post("/api/image-creation/generate", data={"store_key": "memphis", "intent": "new_arrival"})

    assert response.status_code == 401


def test_login_accepts_configured_hash_and_rejects_wrong_password(tmp_path, monkeypatch):
    test_client, _storage, _service = client(tmp_path, monkeypatch)

    bad = test_client.post("/api/image-creation/login", json={"username": "Sankeerth", "password": "wrong"})
    good = test_client.post("/api/image-creation/login", json={"username": "Sankeerth", "password": "Sankeerth"})

    assert bad.status_code == 401
    assert good.status_code == 200
    assert good.json() == {"ok": True}


def test_more_than_ten_images_rejected_before_generation(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    test_client, _storage, service = client(tmp_path, monkeypatch)
    login(test_client)
    files = [("images", (f"image-{i}.png", PNG_BYTES, "image/png")) for i in range(11)]

    response = test_client.post(
        "/api/image-creation/generate",
        data={"store_key": "memphis", "intent": "new_arrival", "variations_json": "[]"},
        files=files,
    )

    assert response.status_code == 400
    assert service.calls == 0


def test_daily_limit_rejects_before_openai_call_when_no_creations_remaining(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    test_client, storage, service = client(tmp_path, monkeypatch)
    storage.record_usage("Sankeerth", 15)
    login(test_client)
    files = [("images", (f"image-{i}.png", PNG_BYTES, "image/png")) for i in range(10)]

    response = test_client.post(
        "/api/image-creation/generate",
        data={"store_key": "memphis", "intent": "new_arrival", "variations_json": "[]"},
        files=files,
    )

    assert response.status_code == 429
    assert service.calls == 0
    assert storage.used_today("Sankeerth") == 15


def test_invalid_image_type_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    test_client, _storage, service = client(tmp_path, monkeypatch)
    login(test_client)

    response = test_client.post(
        "/api/image-creation/generate",
        data={"store_key": "memphis", "intent": "new_arrival", "variations_json": "[]"},
        files=[("images", ("bad.txt", b"not-image", "text/plain"))],
    )

    assert response.status_code == 400
    assert service.calls == 0


def test_missing_openai_key_returns_clear_error(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    test_client, _storage, service = client(tmp_path, monkeypatch)
    login(test_client)

    response = test_client.post(
        "/api/image-creation/generate",
        data={"store_key": "memphis", "intent": "new_arrival", "variations_json": "[]"},
    )

    assert response.status_code == 503
    assert "OpenAI API key is not configured" in response.text
    assert service.calls == 0


def test_usage_counts_generated_images_not_uploaded_inputs(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    test_client, storage, _service = client(tmp_path, monkeypatch)
    login(test_client)
    files = [("images", (f"image-{i}.png", PNG_BYTES, "image/png")) for i in range(10)]

    response = test_client.post(
        "/api/image-creation/generate",
        data={"store_key": "memphis", "intent": "new_arrival", "variations_json": "[]"},
        files=files,
    )

    assert response.status_code == 200
    assert storage.used_today("Sankeerth") == 1
    image = response.json()["images"][0]
    assert image["url"].startswith("/api/image-creation/images/")
    assert str(tmp_path) not in image["url"]


def test_usage_counts_multiple_generated_outputs(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    test_client, storage, _service = client(tmp_path, monkeypatch, MockImageService(generated_count=2))
    login(test_client)

    response = test_client.post(
        "/api/image-creation/generate",
        data={"store_key": "memphis", "intent": "new_arrival", "variations_json": "[]"},
    )

    assert response.status_code == 200
    assert storage.used_today("Sankeerth") == 2
    assert len(response.json()["images"]) == 2


def test_usage_does_not_increment_after_failed_generation(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    test_client, storage, _service = client(tmp_path, monkeypatch, MockImageService(fail=True))
    login(test_client)

    response = test_client.post(
        "/api/image-creation/generate",
        data={"store_key": "memphis", "intent": "new_arrival", "variations_json": "[]"},
    )

    assert response.status_code == 502
    assert storage.used_today("Sankeerth") == 0


def test_prompt_builder_uses_store_address_and_does_not_invent_logo():
    prompt, warnings = build_prompt(
        store_key="collierville",
        intent="product_promo",
        product_group="Sample Product",
        variations=["Blue"],
        user_prompt="Clean display",
        logo_available=False,
        has_uploaded_images=True,
    )

    assert "325 S Byhalia Rd, Collierville, TN 38017" in prompt
    assert "Do not include or invent a logo." in prompt
    assert "Logo not uploaded yet" in warnings[0]


def test_logo_asset_is_added_to_openai_reference_images(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    logo_path = PROJECT_DIR / "backend" / "data" / "assets" / "novelty-king-logo.png"
    logo_path.parent.mkdir(parents=True, exist_ok=True)
    logo_path.write_bytes(PNG_BYTES)
    test_client, _storage, service = client(tmp_path, monkeypatch)
    login(test_client)

    response = test_client.post(
        "/api/image-creation/generate",
        data={"store_key": "memphis", "intent": "new_arrival", "variations_json": "[]"},
    )

    assert response.status_code == 200
    assert any(path.name == "novelty-king-logo.png" for path in service.last_image_paths)
    assert any("logo reference was included" in warning for warning in response.json()["warnings"])


def test_placeholder_key_is_not_considered_configured(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "your_real_key_here")

    assert image_creation_settings().openai_configured is False
