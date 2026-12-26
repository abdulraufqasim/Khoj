"""Tiny hand-made cases and near-misses, then checks against brute force."""

import random

import pytest

from khoj import config
from khoj.detectors.cycles import find_cycles, flag_cycles
from khoj.detectors.funnel import find_funnels, flag_funnels
from khoj.detectors.shared_identity import find_clusters, flag_clusters
from khoj.models import Account
from khoj.structures.graph import DirectedWeightedGraph
from khoj.structures.hash_table import HashTable

HOUR = 3600


@pytest.fixture(autouse=True)
def fixed_limits(monkeypatch):
    """Pin the limits, so that tuning config.py cannot break these tests."""
    for name, value in (("CYCLE_MIN_HOPS", 3), ("CYCLE_MAX_HOPS", 6),
                        ("CYCLE_WINDOW_HOURS", 72), ("CYCLE_MIN_HOP_RATIO", 0.7),
                        ("CYCLE_MAX_HOP_RATIO", 1.0), ("CLUSTER_MIN_ACCOUNTS", 3),
                        ("FUNNEL_MIN_SENDERS", 5), ("FUNNEL_INFLOW_HOURS", 24),
                        ("FUNNEL_OUTFLOW_HOURS", 6), ("FUNNEL_MIN_OUTFLOW_RATIO", 0.8)):
        monkeypatch.setattr(config, name, value)


def make_graph(transfers):
    """transfers: (sender, receiver, amount, time in hours)"""
    graph = DirectedWeightedGraph()
    ordered = sorted(transfers, key=lambda transfer: transfer[3])
    for number, (sender, receiver, amount, hours) in enumerate(ordered):
        graph.add_edge(sender, receiver, amount, int(hours * HOUR), f"T{number}")
    return graph


# --- Circular flow --------------------------------------------------------

GOOD_LOOP = [("A", "B", 1000, 0), ("B", "C", 950, 2), ("C", "A", 900, 5)]


def test_loop_is_found_once_with_evidence():
    cycles = find_cycles(make_graph(GOOD_LOOP))
    assert [cycle.accounts for cycle in cycles] == [["A", "B", "C"]]
    flags = flag_cycles(cycles)
    assert [flag.account_id for flag in flags] == ["A", "B", "C"]
    assert flags[0].reason == ("Part of a 3-account loop: A -> B -> C -> A, "
                               "PKR 1,000, completed in 5h 00m.")


def test_loop_origin_need_not_be_the_smallest_id():
    cycles = find_cycles(make_graph(
        [("C", "A", 1000, 0), ("A", "B", 950, 1), ("B", "C", 900, 2)]))
    assert [cycle.accounts for cycle in cycles] == [["C", "A", "B"]]


@pytest.mark.parametrize("name, transfers", [
    ("wrong time order", [("A", "B", 1000, 5), ("B", "C", 950, 2), ("C", "A", 900, 0)]),
    ("same moment", [("A", "B", 1000, 1), ("B", "C", 950, 1), ("C", "A", 900, 1)]),
    ("too slow", [("A", "B", 1000, 0), ("B", "C", 950, 2), ("C", "A", 900, 72.1)]),
    ("money mostly gone", [("A", "B", 1000, 0), ("B", "C", 690, 2), ("C", "A", 680, 5)]),
    ("money grows", [("A", "B", 1000, 0), ("B", "C", 5000, 2), ("C", "A", 4900, 5)]),
    ("friends repaying", [("A", "B", 1000, 0), ("B", "A", 1000, 2)]),
    ("never returns", [("A", "B", 1000, 0), ("B", "C", 950, 2), ("C", "D", 900, 5)]),
])
def test_near_miss_loops_are_not_flagged(name, transfers):
    assert find_cycles(make_graph(transfers)) == []


def test_loop_exactly_on_the_limits_is_flagged():
    cycles = find_cycles(make_graph(
        [("A", "B", 1000, 0), ("B", "C", 700, 2), ("C", "A", 700, 72)]))
    assert len(cycles) == 1


@pytest.mark.parametrize("size, expected", [(6, 1), (7, 0)])
def test_depth_limit(size, expected):
    transfers = [(f"N{i}", f"N{(i + 1) % size}", 1000 - i, i) for i in range(size)]
    assert len(find_cycles(make_graph(transfers))) == expected


def test_same_ring_going_round_twice_is_reported_once():
    second_trip = [("B", "C", 500, 200), ("C", "A", 480, 201), ("A", "B", 470, 202)]
    cycles = find_cycles(make_graph(GOOD_LOOP + second_trip))
    assert len(cycles) == 1
    assert cycles[0].start_time() == 0  # the earliest trip


def brute_force_rings(transfers):
    """Plain recursion over every transfer, with no clever shortcuts."""
    rings = set()

    def extend(path):
        if path[-1][1] == path[0][0]:
            if len(path) >= 3:
                accounts = [t[0] for t in path]
                start = accounts.index(min(accounts))
                rings.add(tuple(accounts[start:] + accounts[:start]))
            return
        if len(path) == 6:
            return
        for t in transfers:
            if (t[0] == path[-1][1] and t[3] > path[-1][3]
                    and t[3] - path[0][3] <= 72
                    and 0.7 * path[-1][2] <= t[2] <= path[-1][2]
                    and t[1] not in [p[1] for p in path]):
                extend(path + [t])

    for t in transfers:
        extend([t])
    return rings


@pytest.mark.parametrize("seed", range(10))
def test_cycles_match_brute_force(seed):
    rng = random.Random(seed)
    names = [f"N{i}" for i in range(8)]
    transfers = [(*rng.sample(names, 2), rng.randint(500, 1000), rng.randrange(150))
                 for _ in range(100)]
    ours = set()
    for cycle in find_cycles(make_graph(transfers)):
        start = cycle.accounts.index(min(cycle.accounts))
        ours.add(tuple(cycle.accounts[start:] + cycle.accounts[:start]))
    expected = brute_force_rings(transfers)
    assert expected  # the comparison would mean nothing on an empty answer
    assert ours == expected


# --- Linked accounts ------------------------------------------------------

def make_accounts(*rows):
    accounts = HashTable()
    for account_id, device, phone in rows:
        accounts.put(account_id, Account(account_id, "personal", device, phone))
    return accounts


def test_transitive_cluster_is_found_with_its_links():
    clusters = find_clusters(make_accounts(
        ("A", "D1", "S1"), ("B", "D1", "S2"), ("C", "D3", "S2"), ("Z", "D9", "S9")))
    assert [cluster.accounts for cluster in clusters] == [["A", "B", "C"]]
    assert clusters[0].links == [("device D1", ["A", "B"]), ("phone S2", ["B", "C"])]
    flags = flag_clusters(clusters)
    assert [flag.account_id for flag in flags] == ["A", "B", "C"]
    assert flags[0].reason == ("One of 3 linked accounts: device D1 used by A, B; "
                               "phone S2 used by B, C.")


def test_pair_sharing_one_device_is_not_flagged():
    assert find_clusters(make_accounts(("A", "D1", "S1"), ("B", "D1", "S2"))) == []


def test_matching_device_and_sim_codes_are_not_a_link():
    assert find_clusters(make_accounts(
        ("A", "X", "S1"), ("B", "D2", "X"), ("C", "X", "S3"))) == []


def test_no_accounts():
    assert find_clusters(HashTable()) == []


# --- Rapid funnel ---------------------------------------------------------

def pay_in(count, gap_hours=1.0):
    return [(f"S{i}", "MULE", 1000, i * gap_hours) for i in range(count)]


def test_funnel_is_flagged_with_evidence():
    funnels = find_funnels(make_graph(pay_in(5) + [("MULE", "OUT", 4500, 6)]))
    assert flag_funnels(funnels)[0].reason == (
        "Rapid funnel: 5 senders paid in PKR 5,000 within 4h 00m, "
        "then PKR 4,500 left within 6h.")
    assert [funnel.account for funnel in funnels] == ["MULE"]


def test_funnel_exactly_on_the_limits_is_flagged():
    transfers = pay_in(5, gap_hours=6) + [("MULE", "OUT", 4000, 30)]
    assert len(find_funnels(make_graph(transfers))) == 1


def test_money_leaving_in_several_parts_is_added_up():
    transfers = pay_in(5) + [("MULE", "X", 2000, 5), ("MULE", "Y", 2000, 7)]
    assert len(find_funnels(make_graph(transfers))) == 1


@pytest.mark.parametrize("name, transfers", [
    ("merchant that never forwards", pay_in(20, 0.5)),
    ("too few senders", pay_in(4) + [("MULE", "OUT", 4000, 5)]),
    ("one sender paying five times",
     [("S0", "MULE", 1000, i) for i in range(5)] + [("MULE", "OUT", 5000, 6)]),
    ("senders too spread out", pay_in(5, 7) + [("MULE", "OUT", 5000, 29)]),
    ("forwards too little", pay_in(5) + [("MULE", "OUT", 3900, 6)]),
    ("forwards too late", pay_in(5) + [("MULE", "OUT", 5000, 10.1)]),
    ("paid out before the money came", pay_in(5) + [("MULE", "OUT", 5000, 0)]),
])
def test_near_miss_funnels_are_not_flagged(name, transfers):
    assert find_funnels(make_graph(transfers)) == []


@pytest.mark.parametrize("seed", range(10))
def test_funnels_match_rescanning_everything(seed):
    rng = random.Random(seed)
    names = [f"N{i}" for i in range(12)]
    transfers = [(*rng.sample(names, 2), rng.randint(1, 1000), rng.randrange(200))
                 for _ in range(300)]
    expected = {}
    for name in names:
        incoming = [t for t in transfers if t[1] == name]
        outgoing = [t for t in transfers if t[0] == name]
        for now in [t[3] for t in incoming]:
            window = [t for t in incoming if now - 24 <= t[3] <= now]
            money_in = sum(t[2] for t in window)
            money_out = sum(t[2] for t in outgoing if now < t[3] <= now + 6)
            if len({t[0] for t in window}) >= 5 and money_out >= 0.8 * money_in:
                expected[name] = max(expected.get(name, 0), money_in)
    ours = {f.account: f.inflow for f in find_funnels(make_graph(transfers))}
    assert ours == expected


def test_limits_come_from_config(monkeypatch):
    graph = make_graph(pay_in(5) + [("MULE", "OUT", 4500, 6)])
    monkeypatch.setattr(config, "FUNNEL_MIN_SENDERS", 6)
    assert find_funnels(graph) == []
