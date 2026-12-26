import random

import pytest

from khoj.structures.graph import DirectedWeightedGraph
from khoj.tracing import trace_money


def make_graph(transfers):
    """transfers: (sender, receiver, time)"""
    graph = DirectedWeightedGraph()
    for number, (sender, receiver, time) in enumerate(sorted(transfers, key=lambda t: t[2])):
        graph.add_edge(sender, receiver, 100, time, f"T{number}")
    return graph


def reached(graph, origin, hops, since=None):
    return {step.account: step for step in trace_money(graph, origin, hops, since).reached}


def test_path_is_rebuilt_from_parent_pointers():
    steps = reached(make_graph([("A", "B", 1), ("B", "C", 2), ("C", "D", 3)]), "A", 4)
    assert [step.account for step in steps["D"].path()] == ["A", "B", "C", "D"]
    assert steps["D"].hops == 3


def test_transfer_before_the_money_arrived_is_not_followed():
    assert set(reached(make_graph([("B", "C", 1), ("A", "B", 2)]), "A", 4)) == {"B"}


def test_transfer_at_the_same_moment_is_not_followed():
    assert set(reached(make_graph([("A", "B", 2), ("B", "C", 2)]), "A", 4)) == {"B"}


def test_hop_limit():
    graph = make_graph([("A", "B", 1), ("B", "C", 2), ("C", "D", 3)])
    assert set(reached(graph, "A", 2)) == {"B", "C"}


def test_earlier_arrival_by_a_longer_route_is_explored_again():
    # A pays C directly at time 10, but money reaches C through B at time 2.
    # C pays D at time 5, which only the longer route can explain.
    steps = reached(make_graph(
        [("A", "B", 1), ("B", "C", 2), ("C", "D", 5), ("A", "C", 10)]), "A", 4)
    assert [step.account for step in steps["D"].path()] == ["A", "B", "C", "D"]


def test_money_returning_to_the_origin_is_reported():
    trail = trace_money(make_graph([("A", "B", 1), ("B", "A", 2)]), "A", 4)
    assert [step.account for step in trail.returned.path()] == ["A", "B", "A"]
    assert [step.account for step in trail.reached] == ["B"]


def test_since_ignores_earlier_transfers_from_the_origin():
    graph = make_graph([("A", "B", 1), ("A", "C", 5)])
    assert set(reached(graph, "A", 4, since=5)) == {"C"}


def test_account_without_transfers_and_bad_input():
    graph = DirectedWeightedGraph()
    graph.add_vertex("A")
    assert trace_money(graph, "A", 4).reached == []
    with pytest.raises(KeyError):
        trace_money(graph, "missing", 4)
    with pytest.raises(ValueError):
        trace_money(graph, "A", 0)


@pytest.mark.parametrize("seed", range(10))
def test_earliest_arrivals_match_trying_every_route(seed):
    rng = random.Random(seed)
    names = [f"N{i}" for i in range(8)]
    transfers = [(*rng.sample(names, 2), rng.randrange(40)) for _ in range(35)]
    earliest = {}

    def walk(account, arrival, hops_left):
        for sender, receiver, time in transfers:
            if sender == account and time > arrival and hops_left > 0:
                if receiver != "N0":
                    earliest[receiver] = min(time, earliest.get(receiver, time))
                walk(receiver, time, hops_left - 1)

    walk("N0", -1, 4)
    steps = reached(make_graph(transfers), "N0", 4)
    assert {name: step.edge.timestamp for name, step in steps.items()} == earliest
    for step in steps.values():
        path = step.path()
        assert len(path) == step.hops + 1 <= 5
        times = [part.edge.timestamp for part in path[1:]]
        assert times == sorted(set(times))
