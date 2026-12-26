"""Follows money forward from one account with a breadth-first search.

A transfer continues the trail only if it happens after the money arrived.

BFS visits accounts hop by hop, so an account is normally finished the first
time we see it. Here that is not enough: a longer route can arrive EARLIER,
and then more onward transfers qualify. So we explore an account again
whenever we reach it with an earlier arrival time than before.

Time: O(V + E) when each account is explored once. Every extra exploration
needs an incoming transfer with an earlier time than all before it, so an
account with p incoming and q outgoing transfers costs O(p * q) at worst.
Space: O(V + E) when each account is explored once; at worst one step for
every incoming transfer that improved an arrival time, which is still O(E).
"""

from khoj.structures.deque import Deque
from khoj.structures.hash_table import HashTable


class Step:
    """Money reaching an account. `parent` is the step it came from."""

    def __init__(self, account, edge, parent, hops):
        self.account = account
        self.edge = edge      # the transfer that brought it (None at the origin)
        self.parent = parent  # parent pointer, used to rebuild the path
        self.hops = hops

    def path(self):
        """Return the steps from the origin to here, by following parents."""
        steps = []
        step = self
        while step is not None:
            steps.append(step)
            step = step.parent
        steps.reverse()
        return steps


class Trail:
    def __init__(self, origin, reached, returned):
        self.origin = origin
        self.reached = reached    # earliest Step for each account reached
        self.returned = returned  # first Step that came back, or None


def trace_money(graph, origin, max_hops, since=None):
    """Follow the origin's outgoing money for up to max_hops transfers.

    `since` ignores transfers the origin made before that time.
    Raises KeyError if the account does not exist.
    """
    if not graph.has_vertex(origin):
        raise KeyError(origin)
    if max_hops < 1:
        raise ValueError("the number of hops must be at least 1")

    earliest = HashTable()  # account -> Step with the earliest arrival so far
    returned = None
    queue = Deque()
    queue.push_back(Step(origin, None, None, 0))
    while not queue.is_empty():
        step = queue.pop_front()
        if step.hops == max_hops:
            continue
        for edge in graph.outgoing(step.account):
            if not _can_follow(step, edge, since):
                continue
            next_step = Step(edge.target, edge, step, step.hops + 1)
            if edge.target == origin:
                if returned is None:
                    returned = next_step
                continue
            known = earliest.get(edge.target)
            if known is None or edge.timestamp < known.edge.timestamp:
                earliest.put(edge.target, next_step)
                queue.push_back(next_step)

    reached = [step for _, step in earliest.items()]
    reached.sort(key=lambda step: (step.hops, step.edge.timestamp, step.account))
    return Trail(origin, reached, returned)


def _can_follow(step, edge, since):
    if step.edge is None:  # we are at the origin
        return since is None or edge.timestamp >= since
    return edge.timestamp > step.edge.timestamp
