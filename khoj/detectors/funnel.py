"""Finds rapid funnels with two sliding windows, each built on our Deque.

For every payment an account receives, at time `now`, we look at:
    money in:   payments received from (now - 24h) up to now
    money out:  payments sent after now, up to (now + 5h)
The account is flagged when the money came from at least 5 different senders
and at least 85% of it leaves. (All four limits are in config.py.)

Time: both windows only ever move forward, so each transfer enters a window
once and leaves it once. That is O(d) on average for an account with d
transfers, and O(V + E) for the whole graph. Rescanning the account's
transfers at every step would be O(d^2).
Space: O(d) for the windows of the account being checked.
"""

from khoj import config
from khoj.models import Flag, format_duration, format_money
from khoj.structures.deque import Deque
from khoj.structures.hash_table import HashTable

SIGNAL = "funnel"


class Funnel:
    """The evidence for one account."""

    def __init__(self, account, sender_count, inflow, outflow, start, end):
        self.account = account
        self.sender_count = sender_count
        self.inflow = inflow
        self.outflow = outflow
        self.start = start  # first payment in
        self.end = end      # last payment in

    def describe(self):
        return (f"Rapid funnel: {self.sender_count} senders paid in "
                f"{format_money(self.inflow)} within "
                f"{format_duration(self.end - self.start)}, then "
                f"{format_money(self.outflow)} left within "
                f"{config.FUNNEL_OUTFLOW_HOURS}h.")


class _Window:
    """Transfers inside a moving time window, with a running total."""

    def __init__(self):
        self.edges = Deque()
        self.total = 0

    def add(self, edge):
        self.edges.push_back(edge)
        self.total += edge.amount

    def remove_before(self, time):
        """Drop transfers older than `time`. Return the dropped ones."""
        dropped = []
        while not self.edges.is_empty() and self.edges.peek_front().timestamp < time:
            edge = self.edges.pop_front()
            self.total -= edge.amount
            dropped.append(edge)
        return dropped


def find_funnels(graph):
    """Return at most one Funnel per account, sorted by account ID."""
    funnels = []
    for account in graph.vertices():
        funnel = _check_account(account, graph.incoming(account),
                                graph.outgoing(account))
        if funnel is not None:
            funnels.append(funnel)
    funnels.sort(key=lambda funnel: funnel.account)
    return funnels


def flag_funnels(funnels):
    return [Flag(funnel.account, SIGNAL, funnel.describe(), funnel.start)
            for funnel in funnels]


def _check_account(account, incoming, outgoing):
    """Return the largest funnel seen at this account, or None."""
    money_in = _Window()
    money_out = _Window()
    payments_from = HashTable()  # sender -> number of payments in the window
    next_out = 0                 # first outgoing transfer not yet in a window
    largest = None

    for edge in incoming:
        now = edge.timestamp

        money_in.add(edge)
        payments_from.put(edge.source, payments_from.get(edge.source, 0) + 1)
        for old in money_in.remove_before(now - config.FUNNEL_INFLOW_HOURS * 3600):
            remaining = payments_from.get(old.source) - 1
            if remaining == 0:
                payments_from.delete(old.source)
            else:
                payments_from.put(old.source, remaining)

        out_deadline = now + config.FUNNEL_OUTFLOW_HOURS * 3600
        while next_out < len(outgoing) and outgoing[next_out].timestamp <= out_deadline:
            money_out.add(outgoing[next_out])
            next_out += 1
        money_out.remove_before(now + 1)  # keep only money sent after `now`

        if (len(payments_from) >= config.FUNNEL_MIN_SENDERS
                and money_out.total >= money_in.total * config.FUNNEL_MIN_OUTFLOW_RATIO
                and (largest is None or money_in.total > largest.inflow)):
            largest = Funnel(account, len(payments_from), money_in.total,
                             money_out.total,
                             money_in.edges.peek_front().timestamp, now)
    return largest
