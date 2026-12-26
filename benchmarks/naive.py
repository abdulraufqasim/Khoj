"""Simple versions of the same jobs, without our data structures.

Each one gives the same answer as Khoj's version (the runner checks this), so
the timings compare like with like.
"""

from khoj import config


def find_in_list(accounts, account_id):
    """HashTable rival: look at accounts one by one. O(n) per lookup."""
    for account in accounts:
        if account.account_id == account_id:
            return account
    return None


def clusters_by_pairs(accounts):
    """Union-Find rival: compare every pair of accounts. O(n^2) pairs.

    Each account carries a group label. When a pair is linked but labelled
    differently, one whole group is relabelled.
    """
    label = list(range(len(accounts)))
    members = [[i] for i in range(len(accounts))]
    for i in range(len(accounts)):
        first = accounts[i]
        for j in range(i + 1, len(accounts)):
            second = accounts[j]
            if (first.device_id == second.device_id
                    or first.phone_id == second.phone_id):
                keep, drop = label[i], label[j]
                if keep != drop:
                    for member in members[drop]:
                        label[member] = keep
                    members[keep] += members[drop]
                    members[drop] = []
    return sorted(sorted(accounts[i].account_id for i in group)
                  for group in members if len(group) >= config.CLUSTER_MIN_ACCOUNTS)


def funnels_by_rescanning(graph):
    """Deque rival: for every payment in, rescan the whole account. O(d^2)."""
    found = []
    for account in graph.vertices():
        incoming = graph.incoming(account)
        outgoing = graph.outgoing(account)
        largest = None
        for payment in incoming:
            now = payment.timestamp
            window_start = now - config.FUNNEL_INFLOW_HOURS * 3600
            deadline = now + config.FUNNEL_OUTFLOW_HOURS * 3600
            senders = set()
            money_in = 0
            for edge in incoming:
                if window_start <= edge.timestamp <= now:
                    senders.add(edge.source)
                    money_in += edge.amount
            money_out = 0
            for edge in outgoing:
                if now < edge.timestamp <= deadline:
                    money_out += edge.amount
            if (len(senders) >= config.FUNNEL_MIN_SENDERS
                    and money_out >= money_in * config.FUNNEL_MIN_OUTFLOW_RATIO
                    and (largest is None or money_in > largest)):
                largest = money_in
        if largest is not None:
            found.append((account, largest))
    return sorted(found)


def top_k_by_selection(risks, k):
    """MinHeap rival: find the maximum, remove it, repeat K times. O(n * K)."""
    remaining = list(risks)
    ranked = []
    while remaining and len(ranked) < k:
        best = 0
        for i in range(1, len(remaining)):
            if remaining[best] < remaining[i]:
                best = i
        ranked.append(remaining.pop(best))
    return ranked


def prefix_scan(account_ids, prefix, limit):
    """Trie rival: test every ID, then sort the matches. O(n) per search."""
    matches = []
    for account_id in account_ids:
        if account_id.startswith(prefix):
            matches.append(account_id)
    matches.sort()
    return matches[:limit]
