"""Read container facts with ``ffprobe`` and hash source files."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path


class ProbeError(RuntimeError):
    pass


@dataclass(frozen=True)
class VideoInfo:
    width: int  # as displayed, after applying the rotation tag
    height: int
    fps_nominal: float
    variable_frame_rate: bool
    duration_s: float
    rotation_deg: int
    frame_count: int | None


def _require(tool: str) -> str:
    path = shutil.which(tool)
    if path is None:
        raise ProbeError(f"{tool} is not installed or not on PATH")
    return path


def _rate(value: str | None) -> float:
    if not value or value in ("0/0", "N/A"):
        return 0.0
    return float(Fraction(value))


def _rotation(stream: dict) -> int:
    degrees = 0.0
    for side in stream.get("side_data_list", []):
        if "rotation" in side:
            degrees = float(side["rotation"])
    if not degrees and "rotate" in stream.get("tags", {}):
        degrees = float(stream["tags"]["rotate"])
    return int(round(degrees)) % 360


def probe_video(path: Path | str) -> VideoInfo:
    result = subprocess.run(
        [
            _require("ffprobe"), "-v", "error", "-select_streams", "v:0",
            "-show_entries",
            "stream=width,height,r_frame_rate,avg_frame_rate,nb_frames,duration"
            ":stream_tags=rotate:stream_side_data=rotation:format=duration",
            "-of", "json", str(path),
        ],
        capture_output=True, text=True,
    )  # fmt: skip
    if result.returncode != 0:
        raise ProbeError(f"{path}: {result.stderr.strip() or 'ffprobe failed'}")
    data = json.loads(result.stdout)
    if not data.get("streams"):
        raise ProbeError(f"{path}: no video stream")
    stream = data["streams"][0]

    rotation = _rotation(stream)
    width, height = int(stream["width"]), int(stream["height"])
    if rotation in (90, 270):
        width, height = height, width

    base, average = _rate(stream.get("r_frame_rate")), _rate(stream.get("avg_frame_rate"))
    nominal = average or base
    if nominal <= 0:
        raise ProbeError(f"{path}: frame rate is unknown")
    # Phone cameras often record a variable rate; the container then reports two rates.
    variable = bool(base and average and abs(base - average) / base > 0.01)

    duration = stream.get("duration") or data.get("format", {}).get("duration")
    if duration in (None, "N/A"):
        raise ProbeError(f"{path}: duration is unknown")
    frames = stream.get("nb_frames")
    return VideoInfo(
        width=width,
        height=height,
        fps_nominal=round(nominal, 3),
        variable_frame_rate=variable,
        duration_s=round(float(duration), 3),
        rotation_deg=rotation if rotation in (0, 90, 180, 270) else 0,
        frame_count=int(frames) if frames and frames != "N/A" else None,
    )


def sha256_file(path: Path | str, chunk_size: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()
