"""Dataset definition: scenario catalog and manifest records."""

from .catalog import DEFAULT_CATALOG_PATH, Catalog, Pair, Variant, load_catalog
from .manifest import (
    ClipRecord,
    Participant,
    QualityFlag,
    ReviewStatus,
    Sex,
    Split,
    SplitManifest,
    WindowRecord,
    make_clip_id,
)

__all__ = [
    "DEFAULT_CATALOG_PATH",
    "Catalog",
    "ClipRecord",
    "Pair",
    "Participant",
    "QualityFlag",
    "ReviewStatus",
    "Sex",
    "Split",
    "SplitManifest",
    "Variant",
    "WindowRecord",
    "load_catalog",
    "make_clip_id",
]
