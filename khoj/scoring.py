"""Turns flags into a risk score per account, and picks the Top-K.

Scoring: O(F) on average for F flags. Top-K: O(n log K) for n scored accounts,
because the heap never holds more than K. Sorting everyone would be
O(n log n). Space: O(n) for the scores and O(K) for the heap.
"""

from khoj import config
from khoj.structures.hash_table import HashTable
from khoj.structures.min_heap import MinHeap


class AccountRisk:
    """One account's score and the flags behind it."""

    def __init__(self, account_id):
        self.account_id = account_id
        self.score = 0
        self.flags = []

    def has_signal(self, signal):
        for flag in self.flags:
            if flag.signal == signal:
                return True
        return False

    def level(self):
        if self.score >= config.HIGH_RISK_SCORE:
            return "HIGH"
        if self.score >= config.MEDIUM_RISK_SCORE:
            return "MEDIUM"
        return "LOW"

    def __lt__(self, other):
        """True if this account ranks below the other one.

        On equal scores the smaller account ID ranks higher, so the output is
        always the same for the same data.
        """
        if self.score != other.score:
            return self.score < other.score
        return self.account_id > other.account_id


def score_accounts(flags):
    """Return an AccountRisk for every flagged account.

    The score is the sum of the weights of the account's signals, capped at
    100. Each signal counts once: two loops still add 40, not 80.
    """
    weights = HashTable()
    for signal, weight in config.SIGNAL_WEIGHTS:
        weights.put(signal, weight)

    risks = HashTable()  # account ID -> AccountRisk
    for flag in flags:
        risk = risks.get(flag.account_id)
        if risk is None:
            risk = AccountRisk(flag.account_id)
            risks.put(flag.account_id, risk)
        if not risk.has_signal(flag.signal):
            risk.score = min(config.MAX_SCORE, risk.score + weights.get(flag.signal))
        risk.flags.append(flag)
    return [risk for _, risk in risks.items()]


def top_k(risks, k):
    """Return the k riskiest accounts, highest risk first."""
    if k < 1:
        raise ValueError("the number of accounts to show must be at least 1")
    heap = MinHeap()
    for risk in risks:
        if len(heap) < k:
            heap.push(risk)
        elif heap.peek() < risk:
            heap.replace_min(risk)  # throw out the weakest of the K

    ranked = []
    while len(heap) > 0:
        ranked.append(heap.pop())  # weakest first
    ranked.reverse()
    return ranked


class Finding:
    """Something new about an account after more payments were added."""

    def __init__(self, risk, old_score, new_flags):
        self.risk = risk
        self.old_score = old_score
        self.new_flags = new_flags


def new_findings(before, after):
    """Compare two lists of AccountRisk. Return what is new, riskiest first.

    O(F) on average for F flags, plus sorting the findings.
    """
    old_risks = HashTable()
    known_reasons = HashTable()
    for risk in before:
        old_risks.put(risk.account_id, risk)
        for flag in risk.flags:
            known_reasons.put(f"{risk.account_id} {flag.reason}", True)

    findings = []
    for risk in after:
        new_flags = [flag for flag in risk.flags
                     if f"{risk.account_id} {flag.reason}" not in known_reasons]
        if new_flags:
            old = old_risks.get(risk.account_id)
            findings.append(Finding(risk, 0 if old is None else old.score, new_flags))
    findings.sort(key=lambda finding: finding.risk, reverse=True)
    return findings
