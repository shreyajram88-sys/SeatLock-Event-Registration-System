"""Ranking quality with yes/no relevance."""

from math import log2


def recall_at_k(found: list[int], relevant: set[int], k: int) -> float:
    """The share of the right answers that appear in the first k results."""
    return len(set(found[:k]) & relevant) / len(relevant)


def ndcg_at_k(found: list[int], relevant: set[int], k: int) -> float:
    """1.0 when every right answer is at the top; lower the further down they are."""
    gain = sum(1 / log2(i + 2) for i, item in enumerate(found[:k]) if item in relevant)
    best = sum(1 / log2(i + 2) for i in range(min(len(relevant), k)))
    return gain / best
