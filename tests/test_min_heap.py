import heapq
import random

import pytest

from khoj.structures.min_heap import MinHeap


def test_empty_heap():
    heap = MinHeap()
    assert len(heap) == 0
    for operation in (heap.pop, heap.peek, lambda: heap.replace_min(1)):
        with pytest.raises(IndexError):
            operation()


def test_single_element():
    heap = MinHeap()
    heap.push(5)
    assert heap.peek() == 5
    assert heap.replace_min(7) == 5
    assert heap.pop() == 7
    assert len(heap) == 0


def test_duplicates_come_out_in_order():
    heap = MinHeap()
    for value in (3, 1, 3, 1, 2):
        heap.push(value)
    assert [heap.pop() for _ in range(5)] == [1, 1, 2, 3, 3]


def test_matches_heapq_on_random_operations():
    rng = random.Random(6)
    ours, expected = MinHeap(), []
    for _ in range(20_000):
        action = rng.choice(("push", "push", "pop", "replace"))
        value = rng.randrange(1000)
        if action == "push":
            ours.push(value)
            heapq.heappush(expected, value)
        elif expected and action == "pop":
            assert ours.pop() == heapq.heappop(expected)
        elif expected:
            assert ours.replace_min(value) == heapq.heapreplace(expected, value)
        assert len(ours) == len(expected)
        if expected:
            assert ours.peek() == expected[0]
