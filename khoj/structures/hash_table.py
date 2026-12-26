"""A hash table with separate chaining, written from scratch."""

INITIAL_CAPACITY = 11
MAX_LOAD_FACTOR = 0.75
HASH_MULTIPLIER = 31
HASH_MASK = 0xFFFFFFFF  # keeps the hash inside 32 bits


def hash_string(text):
    """Polynomial rolling hash of a string. O(L) for a string of length L.

    Each step does h = h * 31 + (character code), so the position of a
    character matters: "AB" and "BA" get different hashes.

    We do not use Python's built-in hash() because we want our own function,
    and because hash() gives strings a different value on every run.
    """
    value = 0
    for character in text:
        value = (value * HASH_MULTIPLIER + ord(character)) & HASH_MASK
    return value


class _Node:
    """One key-value pair in a bucket's linked list."""

    __slots__ = ("key", "value", "hash", "next")

    def __init__(self, key, value, key_hash, next_node):
        self.key = key
        self.value = value
        self.hash = key_hash  # stored so resizing need not hash the key again
        self.next = next_node


class HashTable:
    """Maps string keys to values.

    Purpose: fast lookup by ID (accounts, devices, phones, transactions).

    How it works: a list of buckets. The key's hash picks the bucket, and each
    bucket is a linked list holding every pair that landed there (separate
    chaining). When the table is more than 75% full we grow it, which keeps
    the chains short.

    Operations (n = number of keys; hashing the key itself is O(L)):
        put       O(1) average, O(n) worst (all keys collide, or a resize)
        get       O(1) average, O(n) worst
        contains  O(1) average, O(n) worst
        delete    O(1) average, O(n) worst
        iterate   O(n + capacity)
    Space: O(n + capacity). The table never shrinks after deletions.
    """

    def __init__(self):
        self._buckets = [None] * INITIAL_CAPACITY
        self._size = 0

    def put(self, key, value):
        """Insert a pair, or replace the value if the key already exists."""
        self._check_key(key)
        key_hash = hash_string(key)
        node = self._find_node(key, key_hash)
        if node is not None:
            node.value = value
            return

        if (self._size + 1) / len(self._buckets) > MAX_LOAD_FACTOR:
            self._resize()
        index = key_hash % len(self._buckets)
        self._buckets[index] = _Node(key, value, key_hash, self._buckets[index])
        self._size += 1

    def get(self, key, default=None):
        """Return the value for key, or default if the key is absent."""
        self._check_key(key)
        node = self._find_node(key, hash_string(key))
        if node is None:
            return default
        return node.value

    def contains(self, key):
        """Return True if the key is in the table."""
        self._check_key(key)
        return self._find_node(key, hash_string(key)) is not None

    def delete(self, key):
        """Remove a key. Return True if it was there, False if not."""
        self._check_key(key)
        index = hash_string(key) % len(self._buckets)
        previous = None
        node = self._buckets[index]
        while node is not None:
            if node.key == key:
                if previous is None:
                    self._buckets[index] = node.next
                else:
                    previous.next = node.next
                self._size -= 1
                return True
            previous = node
            node = node.next
        return False

    def items(self):
        """Yield every (key, value) pair, in bucket order (not sorted)."""
        for node in self._buckets:
            while node is not None:
                yield node.key, node.value
                node = node.next

    def capacity(self):
        """Return the number of buckets."""
        return len(self._buckets)

    def longest_chain(self):
        """Return the length of the longest bucket. Shows how well we hash."""
        longest = 0
        for node in self._buckets:
            length = 0
            while node is not None:
                length += 1
                node = node.next
            longest = max(longest, length)
        return longest

    def __iter__(self):
        for key, _ in self.items():
            yield key

    def __len__(self):
        return self._size

    def __contains__(self, key):
        return self.contains(key)

    def _find_node(self, key, key_hash):
        """Walk one bucket's chain and return the node for key, or None."""
        node = self._buckets[key_hash % len(self._buckets)]
        while node is not None:
            if node.key == key:
                return node
            node = node.next
        return None

    def _resize(self):
        """Grow to 2 * capacity + 1 and move every node. O(n + capacity).

        The capacity stays odd on purpose. With an even power of two, the
        bucket would depend only on the lowest bits of the hash, and our IDs
        (which differ only in a few digits) would bunch together.

        Because the capacity roughly doubles, resizes get rarer as the table
        grows, so the cost spread over all insertions is O(1) each.
        """
        old_buckets = self._buckets
        new_capacity = 2 * len(old_buckets) + 1
        self._buckets = [None] * new_capacity
        for node in old_buckets:
            while node is not None:
                following = node.next  # save it before we relink the node
                index = node.hash % new_capacity
                node.next = self._buckets[index]
                self._buckets[index] = node
                node = following

    @staticmethod
    def _check_key(key):
        if not isinstance(key, str):
            raise TypeError("HashTable keys must be strings, got " + type(key).__name__)
