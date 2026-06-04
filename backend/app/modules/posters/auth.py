from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time

from fastapi import HTTPException, Request, Response

from app.modules.posters.config import ImageCreationSettings


COOKIE_NAME = "pion_image_session"
SESSION_SECONDS = 8 * 60 * 60


def hash_password(password: str, salt: bytes | None = None, iterations: int = 260_000) -> str:
    salt = salt or os.urandom(18)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return "pbkdf2_sha256${iterations}${salt}${digest}".format(
        iterations=iterations,
        salt=_b64(salt),
        digest=_b64(digest),
    )


def verify_password(password: str, stored_hash: str | None) -> bool:
    if not stored_hash:
        return False
    try:
        algorithm, iterations_raw, salt_raw, digest_raw = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iterations_raw)
        salt = _unb64(salt_raw)
        expected = _unb64(digest_raw)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def login_response(response: Response, username: str, settings: ImageCreationSettings) -> None:
    token = _sign_token(username, settings.session_secret)
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=SESSION_SECONDS,
        httponly=True,
        secure=False,
        samesite="lax",
        path="/",
    )


def logout_response(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")


def authenticated_username(request: Request, settings: ImageCreationSettings) -> str | None:
    if not settings.auth_enabled:
        return settings.username
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    return _verify_token(token, settings.session_secret)


def require_auth(request: Request, settings: ImageCreationSettings) -> str:
    username = authenticated_username(request, settings)
    if not username:
        raise HTTPException(status_code=401, detail="Authentication required.")
    return username


def _sign_token(username: str, secret: str) -> str:
    issued = str(int(time.time()))
    expires = str(int(time.time()) + SESSION_SECONDS)
    nonce = _b64(os.urandom(12))
    payload = ".".join([username, issued, expires, nonce])
    signature = _signature(payload, secret)
    return f"{_b64(payload.encode('utf-8'))}.{signature}"


def _verify_token(token: str, secret: str) -> str | None:
    try:
        payload_b64, signature = token.split(".", 1)
        payload = _unb64(payload_b64).decode("utf-8")
        if not hmac.compare_digest(_signature(payload, secret), signature):
            return None
        username, _issued, expires, _nonce = payload.split(".", 3)
        if int(expires) < int(time.time()):
            return None
        return username
    except Exception:
        return None


def _signature(payload: str, secret: str) -> str:
    return _b64(hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).digest())


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
