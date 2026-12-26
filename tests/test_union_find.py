import random

import pytest

from khoj.structures.union_find import UnionFind


def make(*items):
    groups = UnionFind()
    for item in items:
        groups.add(item)
    return groups


def test_empty():
    groups = UnionFind()
    assert len(groups) == 0
    assert groups.groups() == []
    with pytest.raises(KeyError):
        groups.find("missing")


def test_single_and_duplicate_add():
    groups = make("A")
    groups.add("A")
    assert len(groups) == 1
    assert groups.find("A") == "A"
    assert groups.size_of("A") == 1


def test_adding_again_does_not_break_a_group():
    groups = make("A", "B")
    groups.union("A", "B")
    groups.add("A")
    assert groups.connected("A", "B")


def test_transitive_connection():
    groups = make("A", "B", "C", "D")
    assert groups.union("A", "B") is True
    assert groups.union("B", "C") is True
    assert groups.union("A", "C") is False  # already together
    assert groups.connected("A", "C")
    assert not groups.connected("A", "D")
    assert groups.size_of("C") == 3
    assert sorted(sorted(g) for g in groups.groups()) == [["A", "B", "C"], ["D"]]


def test_find_flattens_the_path():
    groups = make("A", "B", "C", "D")
    groups._parent = [0, 0, 1, 2]  # a hand-made chain: D -> C -> B -> A
    assert groups.find("D") == "A"
    assert groups._parent == [0, 0, 0, 0]


def test_matches_simple_relabelling_on_random_unions():
    rng = random.Random(4)
    items = [f"I{i}" for i in range(300)]
    groups = make(*items)
    label = {item: item for item in items}
    for _ in range(250):
        a, b = rng.choice(items), rng.choice(items)
        assert groups.union(a, b) == (label[a] != label[b])
        old, new = label[a], label[b]
        for item in items:
            if label[item] == old:
                label[item] = new
        c, d = rng.choice(items), rng.choice(items)
        assert groups.connected(c, d) == (label[c] == label[d])
        assert groups.size_of(c) == list(label.values()).count(label[c])
