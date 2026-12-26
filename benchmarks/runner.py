"""Times Khoj's structures against the naive versions at growing sizes.

    - time.perf_counter, median of several runs
    - generating and loading data is never inside a comparison's timing
    - both versions must give the same answer, or the benchmark stops
    - once a naive run passes the time limit, larger sizes are skipped, and
      nothing is extrapolated
"""

import csv
import random
import statistics
import tempfile
import time
from pathlib import Path

from benchmarks import naive
from khoj import config
from khoj.detectors import run_detectors
from khoj.detectors.cycles import find_cycles
from khoj.detectors.funnel import find_funnels
from khoj.detectors.shared_identity import find_clusters
from khoj.generator import generate_dataset, write_dataset
from khoj.loader import load_dataset
from khoj.scoring import score_accounts, top_k
from khoj.structures.graph import DirectedWeightedGraph
from khoj.structures.hash_table import HashTable
from khoj.structures.trie import Trie

SIZES = (1_000, 5_000, 10_000, 25_000, 50_000, 100_000)
BUSY_ACCOUNT_SIZES = (50, 100, 250, 500, 1_000, 2_500, 5_000)  # payments received
RUNS = 5
TIME_LIMIT = 60  # seconds
SEED = 42
QUERIES = 1_000  # lookups or searches in one run
TOP_K = 10
SEARCH_LIMIT = 10

TIMING_COLUMNS = ("benchmark", "version", "transactions", "items", "median_seconds",
                  "stopped", "all_runs_seconds")


class Timing:
    """One measured point."""

    def __init__(self, benchmark, version, transactions, items, runs):
        self.benchmark = benchmark
        self.version = version            # "khoj", "naive" or "build"
        self.transactions = transactions
        self.items = items                # what n means for this benchmark
        self.runs = runs
        self.seconds = statistics.median(runs)
        self.stopped = max(runs) > TIME_LIMIT


def run_benchmarks(out_dir, sizes=SIZES, runs=RUNS, busy_sizes=BUSY_ACCOUNT_SIZES):
    """Time everything, save timings.csv and return the list of Timings."""
    timings = []
    stopped = set()  # benchmarks whose naive version passed the limit
    for size in sizes:
        print(f"{size:,} transactions")
        with tempfile.TemporaryDirectory() as folder:
            write_dataset(generate_dataset(size, SEED), folder)
            timings += _time_pipeline(folder, size, runs)
            dataset = load_dataset(folder)
        for name, items, ours, rival, same_answer in _comparisons(dataset):
            timings += _compare(name, size, items, ours, rival, same_answer,
                                runs, stopped)
        timings += _time_building(dataset, size, runs)

    for payments in busy_sizes:
        print(f"one account receiving {payments:,} payments")
        graph = _busy_account_graph(payments)
        timings += _compare("busy_account", graph.edge_count(), payments,
                            lambda: find_funnels(graph),
                            lambda: naive.funnels_by_rescanning(graph),
                            _same_funnels, runs, stopped)

    _save(Path(out_dir) / "timings.csv", timings)
    return timings


def _compare(name, size, items, ours, rival, same_answer, runs, stopped):
    """Time both versions, check that they agree, and return the Timings."""
    khoj_answer, khoj_runs = _time(ours, runs)
    results = [Timing(name, "khoj", size, items, khoj_runs)]
    line = f"  {name:<12} khoj {results[0].seconds:>10.5f}s"
    if name not in stopped:
        naive_answer, naive_runs = _time(rival, runs)
        results.append(Timing(name, "naive", size, items, naive_runs))
        line += f"   naive {results[1].seconds:>10.5f}s"
        if not same_answer(khoj_answer, naive_answer):
            raise RuntimeError(f"{name}: the two versions disagree at {size}")
        if results[1].stopped:
            stopped.add(name)
            line += "   (over the limit, stopping here)"
    print(line)
    return results


def _time(job, runs):
    """Run a job several times. Return its answer and the list of times."""
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        answer = job()
        times.append(time.perf_counter() - start)
        if times[-1] > TIME_LIMIT:
            break
    return answer, times


def _comparisons(dataset):
    """Return (name, items, our job, naive job, same-answer check) for each pair."""
    rng = random.Random(SEED)
    accounts = [account for _, account in dataset.accounts.items()]
    account_ids = [account.account_id for account in accounts]
    wanted = [rng.choice(account_ids) for _ in range(QUERIES)]
    # Prefixes such as ACC0001 or ACC00012, as typed by someone searching.
    prefixes = [account_id[:rng.randint(6, 8)] for account_id in wanted]
    trie = _build_trie(account_ids)
    risks = score_accounts(run_detectors(dataset).flags)

    def equal(ours, theirs):
        return ours == theirs

    return [
        ("hash_table", len(accounts),
         lambda: [dataset.accounts.get(account_id) for account_id in wanted],
         lambda: [naive.find_in_list(accounts, account_id) for account_id in wanted],
         equal),
        ("union_find", len(accounts),
         lambda: find_clusters(dataset.accounts),
         lambda: naive.clusters_by_pairs(accounts),
         lambda ours, theirs: [cluster.accounts for cluster in ours] == theirs),
        ("deque", dataset.graph.edge_count(),
         lambda: find_funnels(dataset.graph),
         lambda: naive.funnels_by_rescanning(dataset.graph),
         _same_funnels),
        ("min_heap", len(risks),
         lambda: top_k(risks, TOP_K),
         lambda: naive.top_k_by_selection(risks, TOP_K),
         equal),
        ("trie", len(accounts),
         lambda: [trie.autocomplete(prefix, SEARCH_LIMIT) for prefix in prefixes],
         lambda: [naive.prefix_scan(account_ids, prefix, SEARCH_LIMIT)
                  for prefix in prefixes],
         equal),
    ]


def _same_funnels(ours, theirs):
    return [(funnel.account, funnel.inflow) for funnel in ours] == theirs


def _busy_account_graph(payments):
    """One shop receiving many payments, and paying a supplier now and then.

    Generated accounts average about 10 transactions, which is too few to show
    how the two funnel methods grow. This isolates that growth.
    """
    rng = random.Random(SEED)
    times = sorted(rng.randrange(config.SIMULATION_DAYS * 86400)
                   for _ in range(payments))
    graph = DirectedWeightedGraph()
    for number, time_ in enumerate(times):
        customer = f"CUSTOMER{rng.randrange(max(5, payments // 5))}"
        graph.add_edge(customer, "SHOP", rng.randint(100, 5000), time_, f"IN{number}")
        if number % 10 == 0:
            graph.add_edge("SHOP", "SUPPLIER", rng.randint(100, 5000), time_, f"OUT{number}")
    return graph


def _time_building(dataset, size, runs):
    """Time building the two structures that must exist before a lookup."""
    accounts = [account for _, account in dataset.accounts.items()]
    account_ids = [account.account_id for account in accounts]
    return [
        Timing("hash_table", "build", size, len(accounts),
               _time(lambda: _build_table(accounts), runs)[1]),
        Timing("trie", "build", size, len(accounts),
               _time(lambda: _build_trie(account_ids), runs)[1]),
    ]


def _build_table(accounts):
    table = HashTable()
    for account in accounts:
        table.put(account.account_id, account)
    return table


def _build_trie(account_ids):
    trie = Trie()
    for account_id in account_ids:
        trie.insert(account_id)
    return trie


def _time_pipeline(folder, size, runs):
    """Time each stage of `analyze` on its own."""
    dataset = load_dataset(folder)
    flags = run_detectors(dataset).flags
    stages = [
        ("load", lambda: load_dataset(folder)),
        ("loops", lambda: find_cycles(dataset.graph)),
        ("linked accounts", lambda: find_clusters(dataset.accounts)),
        ("funnels", lambda: find_funnels(dataset.graph)),
        ("score and rank", lambda: top_k(score_accounts(flags), TOP_K)),
    ]
    return [Timing("pipeline: " + name, "khoj", size, size, _time(job, runs)[1])
            for name, job in stages]


def _save(path, timings):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(TIMING_COLUMNS)
        for t in timings:
            writer.writerow((t.benchmark, t.version, t.transactions, t.items,
                             f"{t.seconds:.7f}", t.stopped,
                             " ".join(f"{run:.7f}" for run in t.runs)))
