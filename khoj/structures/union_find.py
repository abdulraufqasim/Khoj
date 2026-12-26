"""A disjoint-set (Union-Find) structure over string items."""

from khoj.structures.hash_table import HashTable


class UnionFind:
    """Keeps items in groups that never overlap, and merges groups quickly.

    Purpose: group accounts that are linked by a shared device or SIM, even
    when the link is indirect (A-B by device and B-C by SIM puts A, B and C
    together).

    How it works: every item gets a number, and each group is a tree stored in
    a parent list. The root of the tree identifies the group. Two tricks keep
    the trees almost flat:
        path compression: after a find, every item we passed points directly
                          at the root
        union by size:    the smaller tree is attached under the larger one

    Operations (n = items; a(n) is the inverse Ackermann function, which is
    below 5 for any n that could ever exist, so "practically constant"):
        add                 O(1) average, O(n) worst
        find                O(a(n)) amortised, O(log n) worst for one call
        union / connected   the same as find
        size_of             the same as find
        groups              O(n a(n))
    These assume the HashTable's average O(1) lookup from item to number.
    Space: O(n).
    """

    def __init__(self):
        self._number_of = HashTable()  # item -> its position in the lists
        self._items = []
        self._parent = []
        self._size = []  # only correct for roots

    def add(self, item):
        """Add an item in a group of its own. Does nothing if present."""
        if self._number_of.contains(item):
            return
        number = len(self._items)
        self._number_of.put(item, number)
        self._items.append(item)
        self._parent.append(number)  # a root is its own parent
        self._size.append(1)

    def find(self, item):
        """Return the item that represents this item's group."""
        return self._items[self._find_root(self._get_number(item))]

    def union(self, first, second):
        """Merge two groups. Return False if they were already one group."""
        root_a = self._find_root(self._get_number(first))
        root_b = self._find_root(self._get_number(second))
        if root_a == root_b:
            return False
        if self._size[root_a] < self._size[root_b]:
            root_a, root_b = root_b, root_a
        self._parent[root_b] = root_a
        self._size[root_a] += self._size[root_b]
        return True

    def connected(self, first, second):
        return self.find(first) == self.find(second)

    def size_of(self, item):
        """Return how many items are in this item's group."""
        return self._size[self._find_root(self._get_number(item))]

    def groups(self):
        """Return every group as a list of items."""
        members_by_root = [[] for _ in self._items]
        for number, item in enumerate(self._items):
            members_by_root[self._find_root(number)].append(item)
        return [members for members in members_by_root if members]

    def __len__(self):
        return len(self._items)

    def _get_number(self, item):
        number = self._number_of.get(item)
        if number is None:
            raise KeyError(item)
        return number

    def _find_root(self, number):
        root = number
        while self._parent[root] != root:
            root = self._parent[root]
        # Path compression: walk up again, pointing everything at the root.
        while self._parent[number] != root:
            next_number = self._parent[number]
            self._parent[number] = root
            number = next_number
        return root
