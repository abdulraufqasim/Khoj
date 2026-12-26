"""A double-ended queue built as a doubly linked list."""


class _Node:
    __slots__ = ("value", "previous", "next")

    def __init__(self, value):
        self.value = value
        self.previous = None
        self.next = None


class Deque:
    """A queue that can grow and shrink at both ends.

    Purpose: hold the transactions inside a sliding time window. New ones join
    at the back, and ones that have become too old leave from the front.

    How it works: every node points to the node before it and the node after
    it, and we remember both ends. No other item ever has to move. (Removing
    the first item of a Python list shifts all the others, which is O(n).)

    Operations:
        push_front / push_back   O(1)
        pop_front / pop_back     O(1)
        peek_front / peek_back   O(1)
        len                      O(1)
        iterate                  O(n)
    Space: O(n).
    """

    def __init__(self):
        self._front = None
        self._back = None
        self._size = 0

    def push_back(self, value):
        node = _Node(value)
        if self._back is None:
            self._front = node
        else:
            node.previous = self._back
            self._back.next = node
        self._back = node
        self._size += 1

    def push_front(self, value):
        node = _Node(value)
        if self._front is None:
            self._back = node
        else:
            node.next = self._front
            self._front.previous = node
        self._front = node
        self._size += 1

    def pop_front(self):
        """Remove and return the first value. IndexError if empty."""
        self._check_not_empty()
        node = self._front
        self._front = node.next
        if self._front is None:
            self._back = None  # that was the only item
        else:
            self._front.previous = None
        self._size -= 1
        return node.value

    def pop_back(self):
        """Remove and return the last value. IndexError if empty."""
        self._check_not_empty()
        node = self._back
        self._back = node.previous
        if self._back is None:
            self._front = None  # that was the only item
        else:
            self._back.next = None
        self._size -= 1
        return node.value

    def peek_front(self):
        """Return the first value without removing it. IndexError if empty."""
        self._check_not_empty()
        return self._front.value

    def peek_back(self):
        """Return the last value without removing it. IndexError if empty."""
        self._check_not_empty()
        return self._back.value

    def is_empty(self):
        return self._size == 0

    def __len__(self):
        return self._size

    def __iter__(self):
        node = self._front
        while node is not None:
            yield node.value
            node = node.next

    def _check_not_empty(self):
        if self._size == 0:
            raise IndexError("the deque is empty")
