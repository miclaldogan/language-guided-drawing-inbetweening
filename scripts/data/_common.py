"""Arguments shared by the data pipeline scripts."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from language_guided_drawing_inbetweening.data import ClipRecord, load_catalog
from language_guided_drawing_inbetweening.data.config import load_pipeline_config
from language_guided_drawing_inbetweening.data.io import read_jsonl
from language_guided_drawing_inbetweening.preprocessing.build import Layout


def parser(description: str) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=description)
    p.add_argument(
        "--data-root",
        type=Path,
        default=Path(os.environ.get("DATA_ROOT", "data")),
        help="root of the local data tree (default: $DATA_ROOT or ./data)",
    )
    return p


def setup(args: argparse.Namespace):
    return Layout(args.data_root.resolve()), load_catalog(), load_pipeline_config()


def clips(layout: Layout, only: list[str] | None = None) -> list[ClipRecord]:
    records = read_jsonl(layout.clips_manifest, ClipRecord)
    return [clip for clip in records if not only or clip.clip_id in only]
