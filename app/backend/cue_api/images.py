"""Validation of uploaded keyframe drawings (FR-03).

The declared content type and file name are ignored: the bytes are decoded and the real format
and size are taken from the image itself.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, UnidentifiedImageError

from .config import Settings
from .errors import ApiError

_CONTENT_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg"}


@dataclass(frozen=True)
class DrawingInfo:
    content_type: str
    width: int
    height: int


def inspect_drawing(data: bytes, settings: Settings) -> DrawingInfo:
    if not data:
        raise ApiError(422, "empty_file", "The file is empty.")
    if len(data) > settings.upload_max_bytes:
        limit_mb = settings.upload_max_bytes / (1024 * 1024)
        raise ApiError(413, "file_too_large", f"The file is larger than {limit_mb:g} MB.")

    # Refuse decompression bombs before decoding any pixel data.
    Image.MAX_IMAGE_PIXELS = settings.upload_max_side**2
    try:
        with Image.open(io.BytesIO(data)) as image:
            image_format = image.format
            width, height = image.size
            image.verify()
        with Image.open(io.BytesIO(data)) as image:
            image.load()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError) as exc:
        raise ApiError(
            422, "unreadable_image", "The file is not a readable PNG or JPEG image."
        ) from exc

    content_type = _CONTENT_TYPES.get(image_format or "")
    if content_type is None:
        raise ApiError(422, "unsupported_format", "Only PNG and JPEG drawings are accepted.")
    low, high = settings.upload_min_side, settings.upload_max_side
    if not (low <= width <= high and low <= height <= high):
        raise ApiError(
            422,
            "unsupported_size",
            f"Each side must be between {low} and {high} pixels; this image is {width}x{height}.",
        )
    return DrawingInfo(content_type=content_type, width=width, height=height)
