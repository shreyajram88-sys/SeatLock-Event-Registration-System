import json
from math import log2
from pathlib import Path

import pytest

from search.metrics import ndcg_at_k, recall_at_k

DATA = Path(__file__).parent.parent / "evaluation"


def test_recall_is_the_share_of_relevant_found():
    assert recall_at_k([1, 9, 2, 8, 7, 3], {1, 2, 3}, 5) == pytest.approx(2 / 3)
    assert recall_at_k([], {1}, 5) == 0


def test_ndcg_rewards_putting_the_right_answer_higher():
    assert ndcg_at_k([1, 2], {1, 2}, 10) == 1
    assert ndcg_at_k([9, 1], {1}, 10) == pytest.approx(1 / log2(3))
    assert ndcg_at_k([9, 8], {1}, 10) == 0


def test_the_labels_point_at_real_events():
    events = json.loads((DATA / "events.json").read_text(encoding="utf-8"))
    queries = json.loads((DATA / "queries.json").read_text(encoding="utf-8"))
    ids = [e["id"] for e in events]
    assert len(ids) == len(set(ids)) == 100 and len(queries) == 50
    assert all(q["relevant"] and set(q["relevant"]) <= set(ids) for q in queries)
    assert {q["type"] for q in queries} == {"words", "meaning", "mixed"}
