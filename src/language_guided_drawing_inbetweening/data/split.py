"""Person-disjoint, sex-balanced split and the held-out pair rule.

A participant belongs to exactly one of train, validation and test, because frames of one
person in two groups would make test scores look better than they are. Within each group the
sexes are balanced as the catalog prescribes. The assignment depends only on the participant
ids, their recorded sex and the seed, never on any recording, so it can be frozen before the
first clip is processed.

Held-out order pairs are evaluation material only. Their clips from test participants are
test windows; their clips from train and validation participants are left out altogether
rather than moved to the test set, which keeps the test set person-disjoint.
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime

from .catalog import Catalog
from .manifest import Participant, Sex, Split, SplitManifest, WindowRecord

_ORDER = (Split.TEST, Split.VAL, Split.TRAIN)


class SplitError(ValueError):
    pass


def make_split(
    participants: Sequence[Participant],
    catalog: Catalog,
    seed: int,
    *,
    split_version: str = "split-v1",
    created_at: datetime | None = None,
) -> SplitManifest:
    """Draw the split. Withdrawn participants are left out of every group."""
    active = [p for p in participants if not p.withdrawn]
    ids = [p.participant_id for p in active]
    if len(set(ids)) != len(ids):
        raise SplitError("participant ids must be unique")

    design = catalog.design
    if len(active) != design.participants:
        raise SplitError(
            f"the catalog expects {design.participants} participants, the registry has"
            f" {len(active)} active"
        )
    sizes = {
        Split.TRAIN: design.split_participants.train,
        Split.VAL: design.split_participants.val,
        Split.TEST: design.split_participants.test,
    }
    expected = {
        Sex.FEMALE: design.participants_by_sex.female,
        Sex.MALE: design.participants_by_sex.male,
    }

    rng = random.Random(seed)
    groups: dict[Split, list[str]] = {split: [] for split in Split}
    for sex in Sex:  # fixed order keeps the draw reproducible
        pool = sorted(p.participant_id for p in active if p.sex is sex)
        if len(pool) != expected[sex]:
            raise SplitError(
                f"the catalog expects {expected[sex]} {sex} participants, got {len(pool)}"
            )
        rng.shuffle(pool)
        for split in _ORDER:
            share = sizes[split] * expected[sex]
            if share % design.participants:
                raise SplitError(f"{split} cannot be balanced by sex with these group sizes")
            take = share // design.participants
            groups[split] += pool[:take]
            pool = pool[take:]

    return SplitManifest(
        split_version=split_version,
        catalog_version=catalog.version,
        seed=seed,
        created_at=created_at or datetime.now(UTC),
        participants={split: tuple(sorted(members)) for split, members in groups.items()},
        held_out_pairs=tuple(catalog.design.held_out_pairs),
    )


def freeze(manifest: SplitManifest) -> SplitManifest:
    """Seal the split: later edits no longer match ``content_sha256`` and fail validation."""
    return manifest.model_copy(update={"frozen": True, "content_sha256": manifest.compute_sha256()})


def split_of(manifest: SplitManifest, participant_id: str) -> Split | None:
    for split, members in manifest.participants.items():
        if participant_id in members:
            return split
    return None


def window_split(manifest: SplitManifest, participant_id: str, scenario_id: str) -> Split | None:
    """Group for a window, or ``None`` when it must not be used at all."""
    split = split_of(manifest, participant_id)
    if split is None:
        return None
    if scenario_id.split("-")[0] in manifest.held_out_pairs and split is not Split.TEST:
        return None
    return split


def leakage_report(windows: Iterable[WindowRecord], manifest: SplitManifest) -> list[str]:
    """Every way the window manifest contradicts the split; empty when it is clean."""
    problems: list[str] = []
    for window in windows:
        participant_id, scenario_id, _ = window.clip_id.split("_")
        expected = window_split(manifest, participant_id, scenario_id)
        if expected is None:
            problems.append(f"{window.window_id}: must not be in the dataset (is {window.split})")
        elif expected is not window.split:
            problems.append(f"{window.window_id}: is {window.split}, split says {expected}")
    return problems
