import random

import pytest

from khoj.structures.graph import DirectedWeightedGraph


def test_empty_graph():
    graph = DirectedWeightedGraph()
    assert graph.vertex_count() == 0
    assert graph.edge_count() == 0
    assert graph.outgoing("A") == []
    assert graph.incoming("A") == []
    assert not graph.has_vertex("A")


def test_vertex_without_edges_and_duplicate_vertex():
    graph = DirectedWeightedGraph()
    graph.add_vertex("A")
    graph.add_edge("A", "B", 100, 1, "T1")
    graph.add_vertex("A")  # must not wipe A's edges
    assert graph.vertex_count() == 2
    assert len(graph.outgoing("A")) == 1


def test_edge_is_directed_and_keeps_its_details():
    graph = DirectedWeightedGraph()
    graph.add_edge("A", "B", 250, 99, "T1")
    edge = graph.outgoing("A")[0]
    assert (edge.source, edge.target, edge.amount, edge.timestamp, edge.txn_id) == (
        "A", "B", 250, 99, "T1")
    assert graph.incoming("B") == [edge]
    assert graph.incoming("A") == []
    assert graph.outgoing("B") == []


def test_parallel_edges_are_all_kept_in_order():
    graph = DirectedWeightedGraph()
    graph.add_edge("A", "B", 100, 1, "T1")
    graph.add_edge("A", "B", 100, 2, "T2")
    assert [e.txn_id for e in graph.outgoing("A")] == ["T1", "T2"]
    assert graph.edge_count() == 2
    assert graph.vertex_count() == 2


def test_matches_builtin_dict_on_random_edges():
    rng = random.Random(2)
    graph, outgoing, incoming = DirectedWeightedGraph(), {}, {}
    for i in range(3000):
        source, target = f"A{rng.randrange(200)}", f"A{rng.randrange(200)}"
        graph.add_edge(source, target, i, i, f"T{i}")
        outgoing.setdefault(source, []).append(f"T{i}")
        incoming.setdefault(target, []).append(f"T{i}")
    assert sorted(graph.vertices()) == sorted(set(outgoing) | set(incoming))
    for vertex in graph.vertices():
        assert [e.txn_id for e in graph.outgoing(vertex)] == outgoing.get(vertex, [])
        assert [e.txn_id for e in graph.incoming(vertex)] == incoming.get(vertex, [])


def test_edges_must_arrive_in_time_order():
    graph = DirectedWeightedGraph()
    graph.add_edge("A", "B", 1, 10, "T1")
    with pytest.raises(ValueError):
        graph.add_edge("C", "D", 1, 9, "T2")


def test_outgoing_between_matches_a_full_scan():
    rng = random.Random(5)
    graph = DirectedWeightedGraph()
    times = sorted(rng.randrange(50) for _ in range(100))  # many ties
    for i, time in enumerate(times):
        graph.add_edge("A", "B", 1, time, f"T{i}")
    for after in range(-2, 52):
        for until in (after, after + 1, after + 10, 100):
            found = graph.outgoing_between("A", after, until)
            assert [e.timestamp for e in found] == [t for t in times if after < t <= until]
    assert graph.outgoing_between("missing", 0, 10) == []
