"""Shows how each detection threshold changes accuracy, on seed 42 only.

Usage: python -m benchmarks.tune_thresholds [cycle|funnel|shared_identity]

One threshold changes at a time while the others keep their config.py value.
The final evaluation seeds must never be used here, or the final results
would no longer be a fair test.
"""

import sys
import tempfile

from khoj import config
from khoj.detectors.cycles import find_cycles, flag_cycles
from khoj.detectors.funnel import find_funnels, flag_funnels
from khoj.detectors.shared_identity import find_clusters, flag_clusters
from khoj.evaluate import SIGNAL_FOR_PATTERN, Score, load_ground_truth
from khoj.generator import generate_dataset, write_dataset
from khoj.loader import load_dataset

TUNING_SEED = 42
SIZES = (10_000, 100_000)

DETECTORS = {
    "cycle": lambda data: flag_cycles(find_cycles(data.graph)),
    "funnel": lambda data: flag_funnels(find_funnels(data.graph)),
    "shared_identity": lambda data: flag_clusters(find_clusters(data.accounts)),
}
CANDIDATES = {
    "cycle": {
        "CYCLE_WINDOW_HOURS": (24, 48, 72, 96, 120, 168),
        "CYCLE_MIN_HOP_RATIO": (0.5, 0.6, 0.7, 0.8, 0.9),
    },
    "funnel": {
        "FUNNEL_MIN_SENDERS": (4, 5, 6, 7, 8),
        "FUNNEL_MIN_OUTFLOW_RATIO": (0.70, 0.75, 0.80, 0.85, 0.90),
        "FUNNEL_OUTFLOW_HOURS": (3, 4, 5, 6, 8, 12),
    },
    "shared_identity": {"CLUSTER_MIN_ACCOUNTS": (2, 3, 4, 5)},
}


def main():
    signals = sys.argv[1:] or list(DETECTORS)
    for size in SIZES:
        with tempfile.TemporaryDirectory() as folder:
            write_dataset(generate_dataset(size, TUNING_SEED), folder)
            data = load_dataset(folder)
            planted, _ = load_ground_truth(folder)
        for signal in signals:
            pattern = next(p for p, s in SIGNAL_FOR_PATTERN.items() if s == signal)
            print(f"\n{signal}, {size:,} transactions")
            print(f"{'setting':<34}{'precision':>10}{'recall':>8}{'F1':>7}")
            for name, values in CANDIDATES[signal].items():
                current = getattr(config, name)
                for value in values:
                    setattr(config, name, value)
                    flagged = {flag.account_id for flag in DETECTORS[signal](data)}
                    score = Score(pattern, flagged, planted[pattern])
                    mark = " *" if value == current else ""
                    print(f"{name + ' = ' + str(value) + mark:<34}"
                          f"{score.precision():>10.3f}{score.recall():>8.3f}"
                          f"{score.f1():>7.3f}")
                setattr(config, name, current)
    print("\n* = the value now in config.py")


if __name__ == "__main__":
    main()
