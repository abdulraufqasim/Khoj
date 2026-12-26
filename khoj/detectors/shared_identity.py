"""Groups accounts that share a device or SIM, using Union-Find.

A HashTable remembers who uses each identifier. When an identifier turns up
again, we union the new account with the first account seen using it. Accounts
end up together even if the link is indirect.

Time: O(n a(n)) on average for n accounts (practically linear), plus sorting
the results. Comparing every pair of accounts would be O(n^2).
Space: O(n).
"""

from khoj import config
from khoj.models import Flag
from khoj.structures.hash_table import HashTable
from khoj.structures.union_find import UnionFind

SIGNAL = "shared_identity"
MAX_NAMES_SHOWN = 8


class Cluster:
    """A group of linked accounts and the identifiers that link them."""

    def __init__(self, accounts):
        self.accounts = accounts
        self.links = []  # (identifier, accounts using it)

    def describe(self):
        links = "; ".join(f"{identifier} used by {_name_list(users)}"
                          for identifier, users in self.links)
        return f"One of {len(self.accounts)} linked accounts: {links}."


def find_clusters(accounts):
    """Return clusters of 3 or more. `accounts` maps ID -> Account."""
    groups = UnionFind()
    users_of = HashTable()  # identifier -> accounts using it, first seen first
    for account_id, account in accounts.items():
        groups.add(account_id)
        # The label keeps a device and a SIM apart even if the codes match.
        for identifier in (f"device {account.device_id}", f"phone {account.phone_id}"):
            users = users_of.get(identifier)
            if users is None:
                users_of.put(identifier, [account_id])
            else:
                users.append(account_id)
                groups.union(users[0], account_id)

    cluster_of_root = HashTable()
    clusters = []
    for members in groups.groups():
        if len(members) >= config.CLUSTER_MIN_ACCOUNTS:
            cluster = Cluster(sorted(members))
            clusters.append(cluster)
            cluster_of_root.put(groups.find(members[0]), cluster)

    # Attach each shared identifier to its cluster, as evidence.
    for identifier, users in users_of.items():
        if len(users) >= 2:
            cluster = cluster_of_root.get(groups.find(users[0]))
            if cluster is not None:
                cluster.links.append((identifier, sorted(users)))

    for cluster in clusters:
        cluster.links.sort()
    clusters.sort(key=lambda cluster: cluster.accounts)
    return clusters


def flag_clusters(clusters):
    """Return one flag for every account in every cluster."""
    return [Flag(account, SIGNAL, cluster.describe())
            for cluster in clusters for account in cluster.accounts]


def _name_list(names):
    if len(names) <= MAX_NAMES_SHOWN:
        return ", ".join(names)
    hidden = len(names) - MAX_NAMES_SHOWN
    return ", ".join(names[:MAX_NAMES_SHOWN]) + f" and {hidden} more"
