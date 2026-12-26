import random

import pytest

from khoj.detectors.blacklist import flag_blacklisted
from khoj.models import Account, Flag
from khoj.scoring import AccountRisk, score_accounts, top_k
from khoj.structures.graph import DirectedWeightedGraph
from khoj.structures.hash_table import HashTable


def scores_for(*signals):
    risks = score_accounts([Flag("A", signal, "why") for signal in signals])
    return risks[0].score, risks[0].level()


def test_weights_and_levels():
    assert scores_for("shared_identity") == (20, "LOW")
    assert scores_for("funnel") == (30, "MEDIUM")
    assert scores_for("cycle") == (40, "MEDIUM")
    assert scores_for("cycle", "shared_identity") == (60, "HIGH")


def test_each_signal_counts_once_but_every_reason_is_kept():
    risks = score_accounts([Flag("A", "cycle", "one"), Flag("A", "cycle", "two")])
    assert risks[0].score == 40
    assert [flag.reason for flag in risks[0].flags] == ["one", "two"]


def test_score_is_capped_at_100():
    assert scores_for("cycle", "blacklist", "funnel", "shared_identity") == (100, "HIGH")


def make_risk(account_id, score):
    risk = AccountRisk(account_id)
    risk.score = score
    return risk


def test_top_k_breaks_ties_by_account_id():
    risks = [make_risk(name, 40) for name in ("C", "A", "D", "B")]
    assert [risk.account_id for risk in top_k(risks, 2)] == ["A", "B"]


def test_top_k_edge_cases():
    assert top_k([], 3) == []
    assert len(top_k([make_risk("A", 1)], 3)) == 1
    with pytest.raises(ValueError):
        top_k([], 0)


def test_top_k_matches_sorting():
    rng = random.Random(8)
    risks = [make_risk(f"ACC{i:04d}", rng.choice((20, 30, 40, 60))) for i in range(500)]
    rng.shuffle(risks)
    expected = sorted(risks, key=lambda risk: (-risk.score, risk.account_id))
    for k in (1, 10, 499, 500, 600):
        assert top_k(risks, k) == expected[:k]


def test_blacklist_matches_account_device_and_phone():
    accounts, graph = HashTable(), DirectedWeightedGraph()
    for name, device, phone in (("A", "D1", "S1"), ("B", "D2", "S2"),
                                ("C", "D3", "S3"), ("OK", "D4", "S4")):
        accounts.put(name, Account(name, "personal", device, phone))
        graph.add_vertex(name)
    graph.add_vertex("GHOST")  # only ever seen in a transaction
    flags = flag_blacklisted(graph, accounts, [
        ("account", "A"), ("device", "D2"), ("phone", "S3"), ("account", "GHOST"),
        ("device", "S4"),  # near-miss: right code, wrong kind
    ])
    assert [flag.account_id for flag in flags] == ["A", "B", "C", "GHOST"]
    assert flags[1].reason == "Blacklist match: device D2 is on the blacklist."
