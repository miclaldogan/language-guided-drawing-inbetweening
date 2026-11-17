"""Synthetic inputs and request shortcuts shared by the API tests."""

from __future__ import annotations

import io
import uuid

from fastapi.testclient import TestClient
from PIL import Image

ORIGIN = "http://localhost:5173"


def png(width: int = 512, height: int = 320, color: int = 255, fmt: str = "PNG") -> bytes:
    buffer = io.BytesIO()
    Image.new("L" if fmt == "PNG" else "RGB", (width, height), color).save(buffer, fmt)
    return buffer.getvalue()


def sign_up(client: TestClient, email: str | None = None, password: str = "correct horse") -> dict:
    email = email or f"u{uuid.uuid4().hex[:8]}@example.test"
    response = client.post("/api/auth/register", json={"email": email, "password": password})
    assert response.status_code == 201, response.text
    return response.json()


def upload(client: TestClient, kind: str, data: bytes | None = None) -> str:
    response = client.post(
        "/api/assets", data={"kind": kind}, files={"file": ("drawing.png", data or png())}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def submit(client: TestClient, key: str | None = None, **body) -> str:
    body.setdefault("start_asset_id", upload(client, "start_drawing"))
    body.setdefault("end_asset_id", upload(client, "end_drawing", png(color=0)))
    response = client.post(
        "/api/jobs", json=body, headers={"Idempotency-Key": key or str(uuid.uuid4())}
    )
    assert response.status_code == 202, response.text
    return response.json()["job_id"]
