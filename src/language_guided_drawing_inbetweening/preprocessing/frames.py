"""Sample a recording at a fixed rate and crop it to the model's frame.

``ffmpeg``'s ``fps`` filter picks frames by presentation timestamp, so variable-rate phone
footage is resampled onto an even grid: output frame ``i`` shows the scene at ``i / fps``
seconds. The index written next to the frames records that mapping, the source hash and the
parameters, which is what later stages rely on instead of assuming a constant frame rate.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from ..data.catalog import Processing
from ..data.config import ExtractConfig
from .probe import ProbeError

INDEX_FILE = "frames.json"


class FrameIndex(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    extract_version: str
    source_sha256: str
    sample_fps: int
    width: int
    height: int
    timestamps_s: tuple[float, ...]

    def frame_name(self, index: int) -> str:
        return f"{index:06d}.png"


@dataclass(frozen=True)
class CropBox:
    width: int
    height: int
    x: int
    y: int


def crop_box(
    src_width: int,
    src_height: int,
    out_width: int,
    out_height: int,
    anchor_x: float,
    anchor_y: float,
) -> CropBox:
    """Largest box of the output aspect ratio that fits the source, placed by the anchors."""
    if src_width * out_height >= src_height * out_width:  # source is wider: trim the sides
        height = src_height
        width = round(src_height * out_width / out_height)
    else:
        width = src_width
        height = round(src_width * out_height / out_width)
    width -= width % 2
    height -= height % 2
    return CropBox(
        width,
        height,
        round((src_width - width) * anchor_x),
        round((src_height - height) * anchor_y),
    )


def extract_frames(
    video: Path,
    out_dir: Path,
    *,
    src_width: int,
    src_height: int,
    source_sha256: str,
    processing: Processing,
    config: ExtractConfig,
) -> FrameIndex:
    """Write ``000000.png`` ... and ``frames.json`` into ``out_dir`` (replacing earlier output).

    ``src_width``/``src_height`` are the displayed size from :func:`probe_video`; ffmpeg applies
    the rotation tag itself.
    """
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise ProbeError("ffmpeg is not installed or not on PATH")
    box = crop_box(
        src_width, src_height, processing.width, processing.height,
        config.crop_anchor_x, config.crop_anchor_y,
    )  # fmt: skip
    filters = (
        f"fps={processing.sample_fps},"
        f"crop={box.width}:{box.height}:{box.x}:{box.y},"
        f"scale={processing.width}:{processing.height}:flags=area"
    )
    tmp = out_dir.with_name(out_dir.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    result = subprocess.run(
        [ffmpeg, "-v", "error", "-nostdin", "-i", str(video), "-map", "0:v:0", "-vf", filters,
         "-start_number", "0", str(tmp / "%06d.png")],
        capture_output=True, text=True,
    )  # fmt: skip
    count = len(list(tmp.glob("*.png")))
    if result.returncode != 0 or count == 0:
        shutil.rmtree(tmp, ignore_errors=True)
        raise ProbeError(f"{video}: {result.stderr.strip() or 'no frames decoded'}")

    index = FrameIndex(
        extract_version=config.version,
        source_sha256=source_sha256,
        sample_fps=processing.sample_fps,
        width=processing.width,
        height=processing.height,
        timestamps_s=tuple(round(i / processing.sample_fps, 6) for i in range(count)),
    )
    (tmp / INDEX_FILE).write_text(index.model_dump_json(indent=1), encoding="utf-8")
    shutil.rmtree(out_dir, ignore_errors=True)
    tmp.rename(out_dir)
    return index


def load_index(frames_dir: Path) -> FrameIndex:
    return FrameIndex.model_validate(json.loads((frames_dir / INDEX_FILE).read_text("utf-8")))


def is_current(frames_dir: Path, source_sha256: str, config: ExtractConfig) -> bool:
    """True when ``frames_dir`` already holds the output for this source and these parameters."""
    try:
        index = load_index(frames_dir)
    except (OSError, ValueError):
        return False
    return index.source_sha256 == source_sha256 and index.extract_version == config.version
