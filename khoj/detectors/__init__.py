"""Fraud detectors. None of them may read the ground-truth file."""

from khoj.detectors.blacklist import flag_blacklisted
from khoj.detectors.cycles import find_cycles, flag_cycles
from khoj.detectors.funnel import find_funnels, flag_funnels
from khoj.detectors.shared_identity import find_clusters, flag_clusters


class Detection:
    """Everything the detectors found in one dataset."""

    def __init__(self, cycles, clusters, funnels, blacklist_flags):
        self.cycles = cycles
        self.clusters = clusters
        self.funnels = funnels
        self.pattern_flags = (flag_cycles(cycles) + flag_funnels(funnels)
                              + flag_clusters(clusters))
        self.blacklist_flags = blacklist_flags
        self.flags = blacklist_flags + self.pattern_flags


def run_detectors(dataset):
    """Run all four detectors on a loaded Dataset."""
    return Detection(
        find_cycles(dataset.graph),
        find_clusters(dataset.accounts),
        find_funnels(dataset.graph),
        flag_blacklisted(dataset.graph, dataset.accounts, dataset.blacklist))
