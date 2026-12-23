from itertools import permutations
from uuid import UUID

import pytest

from copilot.retrieval.fusion import rrf_merge

A, B, C, D = (UUID(int=number) for number in range(1, 5))


def test_score_adds_the_share_of_each_ranking() -> None:
    scores = dict(rrf_merge([[A, B, C], [B, C, A]]))

    assert scores[A] == pytest.approx(1 / 61 + 1 / 63)
    assert scores[B] == pytest.approx(1 / 62 + 1 / 61)


def test_item_in_both_rankings_beats_the_first_of_only_one() -> None:
    assert [item for item, _ in rrf_merge([[A, B], [C, B]])] == [B, A, C]


def test_item_missing_from_a_ranking_is_kept() -> None:
    assert rrf_merge([[A], []]) == [(A, 1 / 61)]


def test_order_of_the_rankings_does_not_matter() -> None:
    # With a plain sum, these scores differ in the last digit from one order to another.
    rankings = [[A, B, C, D], [B, D, A, C], [D, A, C, B]]

    results = [rrf_merge(order) for order in permutations(rankings)]

    assert all(result == results[0] for result in results)


def test_ties_are_broken_by_id() -> None:
    assert rrf_merge([[B, A], [A, B]]) == rrf_merge([[A, B], [B, A]])
    assert [item for item, _ in rrf_merge([[B, A], [A, B]])] == [A, B]


def test_smaller_k_gives_more_weight_to_the_first_places() -> None:
    rankings = [[A, B], [D, C, B]]

    assert rrf_merge(rankings, k=0)[0][0] == A
    assert rrf_merge(rankings, k=60)[0][0] == B


def test_no_rankings_give_no_results() -> None:
    assert rrf_merge([]) == []


def test_repeated_item_in_a_ranking_is_rejected() -> None:
    with pytest.raises(ValueError, match="same item twice"):
        rrf_merge([[A, A]])


def test_negative_k_is_rejected() -> None:
    with pytest.raises(ValueError, match="negative"):
        rrf_merge([[A]], k=-1)
