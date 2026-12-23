"""Reciprocal rank fusion (RRF)."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from math import fsum
from uuid import UUID

RRF_K = 60
"""The usual constant. It keeps the first place of one list from outweighing every other list."""


def rrf_merge(rankings: Iterable[Sequence[UUID]], k: int = RRF_K) -> list[tuple[UUID, float]]:
    """Merge rankings, best first, into one list of (id, score) pairs.

    Each ranking adds `1 / (k + position)` to the items in it, counting from 1. Only positions
    matter, so scores that cannot be compared, such as a text rank and a cosine distance, can still
    be merged. Neither the order of the rankings nor a tie makes the result vary.
    """
    if k < 0:
        raise ValueError("k cannot be negative")
    shares: defaultdict[UUID, list[float]] = defaultdict(list)
    for ranking in rankings:
        if len(set(ranking)) != len(ranking):
            raise ValueError("a ranking has the same item twice")
        for position, item in enumerate(ranking, start=1):
            shares[item].append(1 / (k + position))
    # fsum is exact. With sum, the order of three rankings could change the last digit and so a tie.
    scores = {item: fsum(parts) for item, parts in shares.items()}
    return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))
