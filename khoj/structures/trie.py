"""A trie (prefix tree) for account IDs."""


class _Node:
    __slots__ = ("character", "children", "is_word")

    def __init__(self, character):
        self.character = character
        self.children = []    # kept in alphabetical order
        self.is_word = False  # does a stored word end here?


class Trie:
    """Stores words so that those sharing a prefix share a path.

    Purpose: autocomplete account IDs while an investigator is typing.

    How it works: each node holds one character. Walking down from the root
    spells a word. All IDs starting with ACC0001 sit below one node, so
    finding them never touches the other IDs.

    A node keeps its children in a small sorted list. Our IDs use digits and
    a few letters, so the list is short, and sorted children mean results
    come out in alphabetical order without sorting.

    Operations (L = length of the word or prefix, A = alphabet size, at most
    10 children per node for the digits; R = results asked for, D = length
    of the longest word):
        insert        O(L * A)
        contains      O(L * A)
        autocomplete  O(L * A) to reach the prefix, then about O(R * D * A)
        len           O(1)
    None of these depends on how many words are stored.
    Space: O(total characters) worst case, less when prefixes are shared.
    """

    def __init__(self):
        self._root = _Node("")
        self._size = 0

    def insert(self, word):
        """Add a word. Adding it twice changes nothing."""
        node = self._root
        for character in word:
            node = self._get_or_create_child(node, character)
        if not node.is_word:
            node.is_word = True
            self._size += 1

    def contains(self, word):
        """Exact search: a prefix of a stored word does not count."""
        node = self._find_node(word)
        return node is not None and node.is_word

    def autocomplete(self, prefix, limit):
        """Return up to `limit` words with this prefix, alphabetically."""
        start = self._find_node(prefix)
        if start is None:
            return []
        results = []
        stack = [(start, prefix)]  # DFS: (node, the word spelled so far)
        while stack and len(results) < limit:
            node, word = stack.pop()
            if node.is_word:
                results.append(word)
            # Push in reverse, so the smallest character is popped first.
            for child in reversed(node.children):
                stack.append((child, word + child.character))
        return results

    def __len__(self):
        return self._size

    def _find_node(self, prefix):
        node = self._root
        for character in prefix:
            node = self._find_child(node, character)
            if node is None:
                return None
        return node

    @staticmethod
    def _find_child(node, character):
        for child in node.children:
            if child.character == character:
                return child
        return None

    def _get_or_create_child(self, node, character):
        position = 0
        while (position < len(node.children)
               and node.children[position].character < character):
            position += 1
        if (position < len(node.children)
                and node.children[position].character == character):
            return node.children[position]
        child = _Node(character)
        node.children.insert(position, child)
        return child
