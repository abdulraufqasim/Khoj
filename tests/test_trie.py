import random

from khoj.structures.trie import Trie


def test_empty_trie():
    trie = Trie()
    assert len(trie) == 0
    assert not trie.contains("A")
    assert not trie.contains("")
    assert trie.autocomplete("", 5) == []


def test_single_word_and_duplicate_insert():
    trie = Trie()
    trie.insert("ACC1")
    trie.insert("ACC1")
    assert len(trie) == 1
    assert trie.contains("ACC1")
    assert not trie.contains("ACC")    # only a prefix
    assert not trie.contains("ACC12")  # longer than the stored word
    assert trie.autocomplete("ACC", 5) == ["ACC1"]


def test_word_that_is_a_prefix_of_another():
    trie = Trie()
    trie.insert("ACC12")
    trie.insert("ACC1")
    assert len(trie) == 2
    assert trie.autocomplete("ACC1", 5) == ["ACC1", "ACC12"]


def test_limit_and_alphabetical_order():
    trie = Trie()
    for number in (30, 10, 20):
        trie.insert(f"ACC{number}")
    assert trie.autocomplete("ACC", 2) == ["ACC10", "ACC20"]
    assert trie.autocomplete("ACC", 0) == []
    assert trie.autocomplete("ZZZ", 2) == []


def test_matches_builtin_scan_on_random_words():
    rng = random.Random(7)
    trie, words = Trie(), set()
    for _ in range(2000):
        word = "".join(rng.choice("AB12") for _ in range(rng.randint(1, 7)))
        trie.insert(word)
        words.add(word)
    assert len(trie) == len(words)
    for _ in range(500):
        prefix = "".join(rng.choice("AB12") for _ in range(rng.randint(0, 6)))
        limit = rng.randint(1, 50)
        expected = sorted(word for word in words if word.startswith(prefix))[:limit]
        assert trie.autocomplete(prefix, limit) == expected
        assert trie.contains(prefix) == (prefix in words)
