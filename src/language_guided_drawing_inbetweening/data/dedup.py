"""Near-duplicate check across split groups with a perceptual (difference) hash.

A window's first and last frames are its conditioning inputs. If a training window and a test
window start and end on almost identical drawings, the test case is easier than it looks.
With a person-disjoint split this should not happen; the check exists to prove it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import cv2
import numpy as np

from .manifest import Split


def dhash(image: np.ndarray, hash_size: int = 8) -> int:
    """Difference hash: one bit per horizontally adjacent pixel pair of a tiny grayscale copy."""
    if image.ndim == 3:
        image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(image, (hash_size + 1, hash_size), interpolation=cv2.INTER_AREA)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return int("".join("1" if bit else "0" for bit in bits), 2)


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


@dataclass(frozen=True)
class NearDuplicate:
    window_a: str
    window_b: str
    distance: int  # largest Hamming distance over the compared frames


def cross_split_duplicates(
    hashes: Mapping[str, Sequence[int]],
    splits: Mapping[str, Split],
    max_distance: int,
) -> list[NearDuplicate]:
    """Pairs of windows from different groups whose corresponding frames all nearly match.

    ``hashes`` maps a window id to the hashes of its endpoint frames, in the same order for
    every window.
    """
    found: list[NearDuplicate] = []
    ids = sorted(hashes)
    for i, a in enumerate(ids):
        for b in ids[i + 1 :]:
            if splits[a] is splits[b]:
                continue
            distance = max(hamming(x, y) for x, y in zip(hashes[a], hashes[b], strict=True))
            if distance <= max_distance:
                found.append(NearDuplicate(a, b, distance))
    return found
