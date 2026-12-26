import random
from collections import deque

import pytest

from khoj.structures.deque import Deque


def test_empty_deque():
    items = Deque()
    assert items.is_empty()
    assert len(items) == 0
    assert list(items) == []
    for operation in (items.pop_front, items.pop_back, items.peek_front, items.peek_back):
        with pytest.raises(IndexError):
            operation()


@pytest.mark.parametrize("push", ["push_front", "push_back"])
@pytest.mark.parametrize("pop", ["pop_front", "pop_back"])
def test_single_element_then_reuse(push, pop):
    items = Deque()
    getattr(items, push)("x")
    assert items.peek_front() == items.peek_back() == "x"
    assert getattr(items, pop)() == "x"
    assert items.is_empty()
    items.push_back("y")  # both ends must have been reset properly
    items.push_front("w")
    assert list(items) == ["w", "y"]


def test_duplicates_are_kept():
    items = Deque()
    for value in (1, 1, 1):
        items.push_back(value)
    assert list(items) == [1, 1, 1]


def test_matches_builtin_deque_on_random_operations():
    rng = random.Random(3)
    ours, expected = Deque(), deque()
    for step in range(20_000):
        action = rng.choice(("push_front", "push_back", "pop_front", "pop_back"))
        if action == "push_front":
            ours.push_front(step)
            expected.appendleft(step)
        elif action == "push_back":
            ours.push_back(step)
            expected.append(step)
        elif expected:
            if action == "pop_front":
                assert ours.pop_front() == expected.popleft()
            else:
                assert ours.pop_back() == expected.pop()
        assert len(ours) == len(expected)
    assert list(ours) == list(expected)
