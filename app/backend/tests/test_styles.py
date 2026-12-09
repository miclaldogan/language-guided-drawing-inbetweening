"""Picture styles: list, one free try per visitor, styled pictures for members."""

from __future__ import annotations

import io

from PIL import Image

from helpers import sign_up


def _photo() -> bytes:
    buffer = io.BytesIO()
    image = Image.new("RGB", (640, 400), (210, 205, 200))
    image.paste((200, 40, 40), (260, 100, 380, 360))
    image.save(buffer, "JPEG")
    return buffer.getvalue()


def test_styles_are_listed(client):
    ids = [s["id"] for s in client.get("/api/styles").json()]
    assert ids == ["real", "sketch", "ink", "watercolour", "gouache", "cartoon"]


def test_a_visitor_gets_exactly_one_styled_picture(client, other):
    first = client.post("/api/styles/try", data={"style": "sketch"},
                        files={"file": ("me.jpg", _photo())})  # fmt: skip
    assert first.status_code == 200 and first.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(first.content)).size == (640, 400)
    again = client.post("/api/styles/try", data={"style": "ink"},
                        files={"file": ("me.jpg", _photo())})  # fmt: skip
    assert again.status_code == 429 and again.json()["error"]["code"] == "guest_try_used"
    # A fresh browser from the same address is still counted.
    fresh = other.post("/api/styles/try", data={"style": "ink"},
                       files={"file": ("me.jpg", _photo())})  # fmt: skip
    assert fresh.status_code == 429


def test_unknown_style_and_bad_file_are_refused(client):
    bad_style = client.post("/api/styles/try", data={"style": "oil"},
                            files={"file": ("me.jpg", _photo())})  # fmt: skip
    assert bad_style.status_code == 422
    bad_file = client.post("/api/styles/try", data={"style": "ink"},
                           files={"file": ("me.jpg", b"not a picture")})  # fmt: skip
    assert bad_file.status_code in (413, 415, 422)


def test_member_picture_is_saved_and_charged(client, settings):
    settings.picture_cost = 1
    sign_up(client)
    response = client.post("/api/styles/pictures", data={"style": "watercolour", "title": "Me"},
                           files={"file": ("me.jpg", _photo())})  # fmt: skip
    assert response.status_code == 201, response.text
    asset = response.json()
    assert asset["kind"] == "start_drawing" and asset["title"] == "Me"
    assert client.get("/api/billing").json()["balance"] == 19
    assert client.get(f"/api/assets/{asset['id']}/content").status_code == 200


def test_member_picture_needs_credits(client, settings):
    settings.picture_cost = 50
    sign_up(client)
    response = client.post("/api/styles/pictures", data={"style": "ink"},
                           files={"file": ("me.jpg", _photo())})  # fmt: skip
    assert response.status_code == 402
    assert client.get("/api/assets").json() == []
