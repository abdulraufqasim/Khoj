import random

import pytest

from khoj.structures import hash_table
from khoj.structures.hash_table import HashTable, hash_string


def test_empty_table():
    table = HashTable()
    assert len(table) == 0
    assert table.get("missing") is None
    assert table.get("missing", 7) == 7
    assert not table.contains("missing")
    assert table.delete("missing") is False
    assert list(table) == []


def test_single_element():
    table = HashTable()
    table.put("ACC000001", 5)
    assert table.get("ACC000001") == 5
    assert "ACC000001" in table
    assert table.delete("ACC000001") is True
    assert len(table) == 0
    assert "ACC000001" not in table


def test_duplicate_key_replaces_value():
    table = HashTable()
    table.put("a", 1)
    table.put("a", 2)
    assert table.get("a") == 2
    assert len(table) == 1


def test_stored_none_still_counts_as_present():
    table = HashTable()
    table.put("a", None)
    assert table.contains("a")


def test_resizing_keeps_every_key():
    table = HashTable()
    start_capacity = table.capacity()
    for i in range(1000):
        table.put(f"ACC{i:06d}", i)
    assert table.capacity() > start_capacity
    assert len(table) / table.capacity() <= hash_table.MAX_LOAD_FACTOR
    assert all(table.get(f"ACC{i:06d}") == i for i in range(1000))


def test_delete_from_every_position_in_a_chain(monkeypatch):
    # Force every key into one bucket to exercise the chain itself.
    monkeypatch.setattr(hash_table, "hash_string", lambda text: 0)
    for victim in ("a", "b", "c"):
        table = HashTable()
        for key in ("a", "b", "c"):
            table.put(key, key.upper())
        assert table.longest_chain() == 3
        assert table.delete(victim)
        assert sorted(table) == [k for k in ("a", "b", "c") if k != victim]


def test_hash_depends_on_character_order():
    assert hash_string("AB") != hash_string("BA")
    assert hash_string("") == 0


def test_ids_spread_well_across_buckets():
    table = HashTable()
    for i in range(10_000):
        table.put(f"ACC{i:06d}", i)
    assert table.longest_chain() <= 10


def test_non_string_key_is_refused():
    with pytest.raises(TypeError):
        HashTable().put(5, "x")


def test_matches_dict_on_random_operations():
    rng = random.Random(1)
    table, expected = HashTable(), {}
    for step in range(20_000):
        key = f"K{rng.randrange(500)}"
        action = rng.choice(("put", "put", "get", "delete"))
        if action == "put":
            table.put(key, step)
            expected[key] = step
        elif action == "get":
            assert table.get(key) == expected.get(key)
        else:
            assert table.delete(key) == (expected.pop(key, None) is not None)
        assert len(table) == len(expected)
    assert sorted(table.items()) == sorted(expected.items())
