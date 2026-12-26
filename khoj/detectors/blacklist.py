"""Flags accounts whose ID, device or phone is on the blacklist.

Time: O(B + V) on average for B blacklist entries and V accounts, because
each check is one HashTable lookup. Scanning the list for every account would
be O(B * V). Space: O(B).
"""

from khoj.models import Flag
from khoj.structures.hash_table import HashTable

SIGNAL = "blacklist"


def flag_blacklisted(graph, accounts, entries):
    """Return one flag for every match, sorted by account ID.

    We walk the graph's vertices, not accounts.csv, so that an account which
    appears only in a transaction is still checked.
    """
    listed = HashTable()
    for entry_type, value in entries:
        listed.put(f"{entry_type} {value}", True)

    flags = []
    for account_id in sorted(graph.vertices()):
        identifiers = [f"account {account_id}"]
        account = accounts.get(account_id)
        if account is not None:
            identifiers.append(f"device {account.device_id}")
            identifiers.append(f"phone {account.phone_id}")
        for identifier in identifiers:
            if listed.contains(identifier):
                flags.append(Flag(account_id, SIGNAL,
                                  f"Blacklist match: {identifier} is on the blacklist."))
    return flags
