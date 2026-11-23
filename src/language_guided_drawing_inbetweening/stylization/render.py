"""Line-draw every extracted frame of a clip and report how steady the result is."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import cv2
from pydantic import BaseModel, ConfigDict

from ..data.config import LineartConfig
from ..preprocessing.frames import load_index
from .temporal import FarnebackFlow, compute_flows, flicker_score, make_flow, stabilize
from .xdog import ink_ratio, to_gray01, xdog

REPORT_FILE = "lineart.json"


class LineartReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    lineart_version: str
    source_sha256: str
    frames: int
    flow: str
    ink_ratio_mean: float
    flicker_raw: float
    flicker_stabilized: float


def render_clip(frames_dir: Path, out_dir: Path, config: LineartConfig) -> LineartReport:
    """Write one line drawing per extracted frame, with the same file names."""
    index = load_index(frames_dir)
    names = [index.frame_name(i) for i in range(len(index.timestamps_s))]
    grays = [to_gray01(cv2.imread(str(frames_dir / name))) for name in names]
    raw = [xdog(gray, config) for gray in grays]

    # Flicker is always scored with the same cheap estimator so that reports are comparable;
    # when it is also the stabilisation estimator its flow fields are computed only once.
    scorer = FarnebackFlow()
    scored = compute_flows(grays, scorer)
    flow = make_flow(config.temporal.flow)
    if flow is None:
        lines = raw
    else:
        own = scored if isinstance(flow, FarnebackFlow) else None
        lines = stabilize(raw, grays, flow, config.temporal, flows=own)
    report = LineartReport(
        lineart_version=config.version,
        source_sha256=index.source_sha256,
        frames=len(lines),
        flow=config.temporal.flow,
        ink_ratio_mean=round(sum(ink_ratio(line) for line in lines) / len(lines), 5),
        flicker_raw=round(flicker_score(raw, grays, scorer, flows=scored), 5),
        flicker_stabilized=round(flicker_score(lines, grays, scorer, flows=scored), 5),
    )

    tmp = out_dir.with_name(out_dir.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    for name, line in zip(names, lines, strict=True):
        cv2.imwrite(str(tmp / name), line)
    (tmp / REPORT_FILE).write_text(report.model_dump_json(indent=1), encoding="utf-8")
    shutil.rmtree(out_dir, ignore_errors=True)
    tmp.rename(out_dir)
    return report


def load_report(lineart_dir: Path) -> LineartReport | None:
    try:
        return LineartReport.model_validate(json.loads((lineart_dir / REPORT_FILE).read_text()))
    except (OSError, ValueError):
        return None
