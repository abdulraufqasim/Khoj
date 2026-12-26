"""Account search: one Trie for each bank.

The user names the bank first. Then we look only in that bank's Trie, so
accounts at other banks are never touched.

Building: O(n) inserts for n accounts. Space: O(total characters).
"""

from khoj import config
from khoj.structures.hash_table import HashTable
from khoj.structures.trie import Trie


def tries_by_bank(accounts, can_see=lambda account_id: True):
    """Return a HashTable of bank -> Trie holding that bank's account IDs."""
    tries = HashTable()
    for bank in config.BANKS:
        tries.put(bank, Trie())
    for account_id, account in accounts.items():
        if can_see(account_id):
            tries.get(account.bank).insert(account_id)
    return tries
