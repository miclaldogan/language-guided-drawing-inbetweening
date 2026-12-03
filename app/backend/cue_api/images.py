"""Validation of uploaded keyframe drawings (FR-03).

The declared content type and file name are ignored: the bytes are decoded and the real format
and size are taken from the image itself. A drawing that is readable but not in the stored form
(another format, turned by the camera, too small or too large) is converted, not refused.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

from .config import Settings
from .errors import ApiError

_CONTENT_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg"}


@dataclass(frozen=True)
class DrawingInfo:
    content_type: str
    width: int
    height: int


_LOSSY = {"JPEG", "MPO", "WEBP", "AVIF"}
_READABLE = ("PNG", "JPEG", "WEBP", "AVIF", "GIF", "BMP", "TIFF")
_ORIENTATION = 0x0112


def _check_bytes(data: bytes, settings: Settings) -> None:
    if not data:
        raise ApiError(422, "empty_file", "The file is empty.")
    if len(data) > settings.upload_max_bytes:
        limit_mb = settings.upload_max_bytes / (1024 * 1024)
        raise ApiError(413, "file_too_large", f"The file is larger than {limit_mb:g} MB.")


def _fit_sides(image: Image.Image, low: int, high: int) -> Image.Image:
    """Scale in proportion; only a very long strip also gets paper along its short side."""
    width, height = image.size
    scale = min(max(1, low / min(width, height)), high / max(width, height))
    size = max(round(width * scale), 1), max(round(height * scale), 1)
    if size != image.size:
        image = image.resize(size, Image.Resampling.LANCZOS)
    page = max(size[0], low), max(size[1], low)
    if page != size:
        paper = Image.new(image.mode, page, (255,) * len(image.getbands()))
        paper.paste(image, ((page[0] - size[0]) // 2, (page[1] - size[1]) // 2))
        image = paper
    return image


def prepare_drawing(data: bytes, settings: Settings) -> tuple[bytes, DrawingInfo]:
    """The file to store. A PNG or JPEG that already fits is kept byte for byte."""
    _check_bytes(data, settings)
    low, high = settings.upload_min_side, settings.upload_max_side
    Image.MAX_IMAGE_PIXELS = settings.upload_max_pixels
    limit_mp = settings.upload_max_pixels / 1_000_000
    too_many = ApiError(
        422, "too_many_pixels", f"The picture has more than {limit_mp:g} megapixels."
    )
    unreadable = ApiError(
        422,
        "unreadable_image",
        "This file can't be opened as a picture. Use PNG, JPEG, WebP, AVIF, GIF, BMP or TIFF.",
    )
    try:
        with Image.open(io.BytesIO(data), formats=_READABLE) as image:
            kind = image.format or ""
            width, height = image.size
            if width * height > settings.upload_max_pixels:
                raise too_many
            turned = image.getexif().get(_ORIENTATION, 1) != 1
            image.load()
            fits = low <= min(width, height) and max(width, height) <= high
            if kind in _CONTENT_TYPES and fits and not turned:
                return data, DrawingInfo(_CONTENT_TYPES[kind], width, height)
            picture = ImageOps.exif_transpose(image)
            if picture.mode.startswith("I"):  # 16-bit grey
                picture = picture.convert("I").point(lambda v: v / 257).convert("L")
            clear = "A" in picture.getbands() or "transparency" in picture.info
            picture = _fit_sides(picture.convert("RGBA" if clear else "RGB"), low, high)
    except ApiError:
        raise
    except Image.DecompressionBombError as exc:
        raise too_many from exc
    except (
        UnidentifiedImageError, OSError, SyntaxError, ValueError,
    ) as exc:  # fmt: skip
        raise unreadable from exc
    buffer = io.BytesIO()
    if kind in _LOSSY and not clear:
        picture.save(buffer, "JPEG", quality=95, subsampling=0)
        content_type = "image/jpeg"
    else:
        picture.save(buffer, "PNG")
        content_type = "image/png"
    return buffer.getvalue(), DrawingInfo(content_type, *picture.size)


def inspect_drawing(data: bytes, settings: Settings) -> DrawingInfo:
    """Strict check for pictures the studio itself makes."""
    _check_bytes(data, settings)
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
