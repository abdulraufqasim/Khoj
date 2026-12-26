"""Finds circular money flow with a bounded-depth DFS.

A loop counts when all of these hold:
    - it has 3 to 6 hops and visits no account twice
    - each hop happens strictly after the one before
    - the whole loop fits in 72 hours
    - each hop carries 70% to 100% of the previous hop's amount

Time: we start one search from each of the E transfers. If b is the number of
outgoing transfers that pass the rules at each step, one search costs up to
O(b^(H-1)) for H hops, so the total is O(E * b^(H-1)). That is exponential in
the depth. It stays fast because the time and amount rules keep b tiny.
Space: O(b * H) paths on the stack, each holding at most H edges, plus the
loops found.
"""

from khoj import config
from khoj.models import Flag, format_duration, format_money
from khoj.structures.hash_table import HashTable

SIGNAL = "cycle"


class Cycle:
    """One loop: the transfers in time order, starting at the origin."""

    def __init__(self, edges):
        self.edges = edges
        self.accounts = [edge.source for edge in edges]

    def start_time(self):
        return self.edges[0].timestamp

    def duration(self):
        return self.edges[-1].timestamp - self.edges[0].timestamp

    def describe(self):
        route = " -> ".join(self.accounts + [self.accounts[0]])
        return (f"Part of a {len(self.accounts)}-account loop: {route}, "
                f"{format_money(self.edges[0].amount)}, "
                f"completed in {format_duration(self.duration())}.")


def find_cycles(graph):
    """Return each ring once, oldest first.

    Every search treats its first transfer as the start of the loop. Times
    must increase along the loop, so only its earliest transfer can be the
    start. A loop is therefore found from one starting point only.

    The same accounts may go round twice with different transfers. We report
    that as one ring and keep its earliest trip.
    """
    rings = HashTable()  # ring key -> Cycle
    for account in graph.vertices():
        for first_edge in graph.outgoing(account):
            for edges in _search_from(graph, first_edge):
                cycle = Cycle(edges)
                key = _ring_key(cycle.accounts)
                known = rings.get(key)
                if known is None or cycle.start_time() < known.start_time():
                    rings.put(key, cycle)
    cycles = [cycle for _, cycle in rings.items()]
    cycles.sort(key=lambda cycle: (cycle.start_time(), cycle.accounts))
    return cycles


def flag_cycles(cycles):
    """Return one flag for every account in every ring."""
    return [Flag(account, SIGNAL, cycle.describe(), cycle.start_time())
            for cycle in cycles for account in cycle.accounts]


def _search_from(graph, first_edge):
    """DFS with an explicit stack. Each stack item is a path of edges."""
    origin = first_edge.source
    deadline = first_edge.timestamp + config.CYCLE_WINDOW_HOURS * 3600
    found = []
    stack = [[first_edge]]
    while stack:
        path = stack.pop()
        last = path[-1]
        hops = len(path) + 1  # length of the path once we add the next edge
        for edge in graph.outgoing_between(last.target, last.timestamp, deadline):
            if not _amount_fits(last.amount, edge.amount):
                continue
            if edge.target == origin:
                if hops >= config.CYCLE_MIN_HOPS:
                    found.append(path + [edge])
            elif hops < config.CYCLE_MAX_HOPS and not _visits(path, edge.target):
                stack.append(path + [edge])
    return found


def _amount_fits(previous_amount, amount):
    return (previous_amount * config.CYCLE_MIN_HOP_RATIO <= amount
            <= previous_amount * config.CYCLE_MAX_HOP_RATIO)


def _visits(path, account):
    """Is the account already on the path? At most 6 edges, so just look."""
    for edge in path:
        if edge.target == account:
            return True
    return False


def _ring_key(accounts):
    """Name a ring the same way wherever it starts: smallest ID first.

    B -> C -> A and C -> A -> B both become "A>B>C".
    """
    start = accounts.index(min(accounts))
    return ">".join(accounts[start:] + accounts[:start])
