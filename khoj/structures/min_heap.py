"""A binary min-heap stored in a list."""


class MinHeap:
    """Always knows its smallest item.

    Purpose: keep the K riskiest accounts. The smallest of the K sits on top,
    so it is easy to compare with a newcomer and to throw out.

    How it works: a binary tree in which no parent is larger than its
    children, stored level by level in a list. The children of index i are at
    2i + 1 and 2i + 2, and its parent is at (i - 1) // 2, so no pointers are
    needed. Items only have to support the < operator.

    Operations (n = items in the heap):
        push         O(log n) worst, O(1) best (already in the right place)
        pop          O(log n)
        replace_min  O(log n)
        peek         O(1)
        len          O(1)
    Space: O(n).
    """

    def __init__(self):
        self._items = []

    def push(self, item):
        """Add at the bottom of the tree, then move up to the right place."""
        self._items.append(item)
        self._sift_up(len(self._items) - 1)

    def pop(self):
        """Remove and return the smallest item. IndexError if empty."""
        self._check_not_empty()
        smallest = self._items[0]
        last = self._items.pop()
        if self._items:
            self._items[0] = last
            self._sift_down(0)
        return smallest

    def replace_min(self, item):
        """Swap the smallest item for a new one, and return the old one."""
        self._check_not_empty()
        smallest = self._items[0]
        self._items[0] = item
        self._sift_down(0)
        return smallest

    def peek(self):
        """Return the smallest item without removing it. IndexError if empty."""
        self._check_not_empty()
        return self._items[0]

    def __len__(self):
        return len(self._items)

    def _sift_up(self, index):
        items = self._items
        while index > 0:
            parent = (index - 1) // 2
            if not items[index] < items[parent]:
                return
            items[index], items[parent] = items[parent], items[index]
            index = parent

    def _sift_down(self, index):
        items = self._items
        while True:
            smallest = index
            for child in (2 * index + 1, 2 * index + 2):
                if child < len(items) and items[child] < items[smallest]:
                    smallest = child
            if smallest == index:
                return
            items[index], items[smallest] = items[smallest], items[index]
            index = smallest

    def _check_not_empty(self):
        if not self._items:
            raise IndexError("the heap is empty")
