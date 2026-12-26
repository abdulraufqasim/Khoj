"""Compares the detectors' flags with the planted fraud, account by account.

This is the only module that opens the ground-truth file, and it does so after
the detectors have finished.

    precision = correct flags / all flags       "how often are we right?"
    recall    = correct flags / all planted     "how much did we find?"
    F1        = 2 * P * R / (P + R)             balances the two

What counts as fraud: loop members, ring members and funnel mules. Funnel
senders (possible victims) and cash-out accounts are recorded in the file but
not scored, because the funnel detector is designed to name the mule.

Blacklist flags are left out: the blacklist was partly built from planted
accounts, so counting it would leak the answers into the result.
"""

from pathlib import Path

from khoj import config
from khoj.detectors import run_detectors
from khoj.loader import read_rows
from khoj.scoring import score_accounts

GROUND_TRUTH_COLUMNS = ["pattern_id", "pattern_type", "account_id", "role"]

# pattern type in the file -> the detector signal meant to catch it
SIGNAL_FOR_PATTERN = {
    "circular_loop": "cycle",
    "shared_identity": "shared_identity",
    "rapid_funnel": "funnel",
}


class Score:
    """Counts for one line of the results table."""

    def __init__(self, name, flagged, planted):
        self.name = name
        self.correct = flagged & planted
        self.false_alarms = flagged - planted
        self.missed = planted - flagged

    def precision(self):
        flagged = len(self.correct) + len(self.false_alarms)
        return len(self.correct) / flagged if flagged else 0.0

    def recall(self):
        planted = len(self.correct) + len(self.missed)
        return len(self.correct) / planted if planted else 0.0

    def f1(self):
        total = self.precision() + self.recall()
        return 2 * self.precision() * self.recall() / total if total else 0.0


class Evaluation:
    def __init__(self, scores, detection, pattern_ids):
        self.scores = scores
        self.detection = detection
        self.pattern_ids = pattern_ids  # (pattern type, account) -> pattern ID


def load_ground_truth(data_dir):
    """Return (planted, pattern_ids).

    planted:     pattern type -> set of guilty accounts
    pattern_ids: (pattern type, account) -> pattern ID
    """
    planted = {pattern_type: set() for pattern_type in SIGNAL_FOR_PATTERN}
    pattern_ids = {}
    path = Path(data_dir) / config.GROUND_TRUTH_FILE
    for pattern_id, pattern_type, account_id, role in read_rows(path, GROUND_TRUTH_COLUMNS):
        if role not in config.UNSCORED_ROLES:
            planted[pattern_type].add(account_id)
            pattern_ids[(pattern_type, account_id)] = pattern_id
    return planted, pattern_ids


def evaluate(dataset, data_dir):
    """Run the detectors, then score them against the ground truth."""
    detection = run_detectors(dataset)
    planted, pattern_ids = load_ground_truth(data_dir)

    scores = []
    for pattern_type, signal in SIGNAL_FOR_PATTERN.items():
        flagged = {flag.account_id for flag in detection.pattern_flags
                   if flag.signal == signal}
        scores.append(Score(pattern_type, flagged, planted[pattern_type]))

    all_planted = set().union(*planted.values())
    risks = score_accounts(detection.pattern_flags)
    scores.append(Score("overall (any flag)",
                        {risk.account_id for risk in risks}, all_planted))
    scores.append(Score("overall (medium+)",
                        {risk.account_id for risk in risks
                         if risk.score >= config.MEDIUM_RISK_SCORE}, all_planted))
    return Evaluation(scores, detection, pattern_ids)
