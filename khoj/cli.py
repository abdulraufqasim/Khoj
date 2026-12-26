"""Command line entry point: python -m khoj.cli <command>"""

import argparse
import sys

from khoj import config, report
from khoj.detectors import run_detectors
from khoj.evaluate import evaluate
from khoj.generator import generate_dataset, write_dataset
from khoj.loader import DataError, load_dataset
from khoj.models import parse_timestamp
from khoj.payments import Payment, add_payments, clean_account_id, remove_added
from khoj.scoring import new_findings, score_accounts, top_k
from khoj.search import tries_by_bank
from khoj.tracing import trace_money


def main(arguments=None):
    """Run one command. Returns the process exit code."""
    options = _build_parser().parse_args(arguments)
    try:
        options.run(options)
    except (DataError, ValueError, OSError) as problem:
        print(f"Error: {problem}", file=sys.stderr)
        return 1
    return 0


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m khoj.cli",
        description="Khoj: graph-based fraud ring detection on synthetic data")
    commands = parser.add_subparsers(dest="command", required=True)

    generate = commands.add_parser("generate", help="create synthetic CSV files")
    generate.add_argument("--transactions", type=int, default=10_000)
    generate.add_argument("--seed", type=int, default=42)
    generate.add_argument("--out", default="data/")
    generate.set_defaults(run=_run_generate)

    analyze = commands.add_parser("analyze", help="rank the riskiest accounts")
    analyze.add_argument("--data", default="data/")
    analyze.add_argument("--top", type=_positive_int, default=10)
    analyze.set_defaults(run=_run_analyze)

    add = commands.add_parser(
        "add", help="record a payment, then check every account again")
    add.add_argument("--data", default="data/")
    add.add_argument("--from", dest="sender", required=True, metavar="ACCOUNT")
    add.add_argument("--to", dest="receiver", required=True, metavar="ACCOUNT")
    add.add_argument("--from-bank", required=True, choices=config.BANKS)
    add.add_argument("--to-bank", required=True, choices=config.BANKS)
    add.add_argument("--amount", type=float, required=True)
    add.add_argument("--time", required=True, help="e.g. 2026-01-05T14:30:00")
    add.set_defaults(run=_run_add)

    remove = commands.add_parser(
        "remove-added", help="delete all payments recorded with add")
    remove.add_argument("--data", default="data/")
    remove.set_defaults(run=_run_remove_added)

    trace = commands.add_parser("trace", help="follow money from one account")
    trace.add_argument("--data", default="data/")
    trace.add_argument("--account", required=True)
    trace.add_argument("--hops", type=_positive_int, default=4)
    trace.add_argument("--since", metavar="TIME",
                       help="ignore earlier transfers, e.g. 2026-01-05T14:30:00")
    trace.set_defaults(run=_run_trace)

    search = commands.add_parser("search", help="find accounts by bank and ID prefix")
    search.add_argument("--data", default="data/")
    search.add_argument("--bank", required=True, choices=config.BANKS)
    search.add_argument("--prefix", required=True)
    search.add_argument("--limit", type=_positive_int, default=10)
    search.set_defaults(run=_run_search)

    evaluation = commands.add_parser(
        "evaluate", help="measure accuracy against the planted fraud")
    evaluation.add_argument("--data", default="data/")
    evaluation.set_defaults(run=_run_evaluate)

    benchmark = commands.add_parser(
        "benchmark", help="time our structures against naive versions")
    benchmark.add_argument("--out", default="benchmarks/results/")
    benchmark.set_defaults(run=_run_benchmark)
    return parser


def _positive_int(text):
    if not text.isdecimal() or int(text) < 1:
        raise argparse.ArgumentTypeError(f"'{text}' is not a whole number above 0")
    return int(text)


def _run_generate(options):
    data = generate_dataset(options.transactions, options.seed)
    write_dataset(data, options.out)

    patterns = {}
    for pattern_id, pattern_type, _, _ in data.ground_truth:
        patterns.setdefault(pattern_type, set()).add(pattern_id)
    print(f"Wrote synthetic data to {options.out} (seed {options.seed})")
    print(f"  Transactions:      {len(data.transactions):,}")
    print(f"  Accounts:          {len(data.accounts):,}")
    print(f"  Blacklist entries: {len(data.blacklist):,}")
    print("  Planted patterns:")
    for pattern_type in sorted(patterns):
        print(f"    {pattern_type:<16} {len(patterns[pattern_type])}")


def _run_analyze(options):
    dataset = load_dataset(options.data)
    detection = run_detectors(dataset)
    risks = score_accounts(detection.flags)
    print(report.risk_report(dataset, detection, top_k(risks, options.top), len(risks)))


def _run_add(options):
    payment = Payment(clean_account_id(options.sender),
                      clean_account_id(options.receiver),
                      options.amount, _parse_time("--time", options.time))
    banks = {payment.sender: options.from_bank, payment.receiver: options.to_bank}
    dataset = load_dataset(options.data)
    before = score_accounts(run_detectors(dataset).flags)
    transaction_ids, new_accounts = add_payments(dataset, options.data, [payment],
                                                 banks)

    dataset = load_dataset(options.data)
    after = score_accounts(run_detectors(dataset).flags)
    print(f"Added {transaction_ids[0]}: {payment.sender} -> {payment.receiver}")
    for account_id in new_accounts:
        print(f"Created new account {account_id}")
    print(report.findings_report(new_findings(before, after),
                                 dataset.graph.vertex_count()))


def _run_remove_added(options):
    remove_added(options.data)
    print("Removed all payments and accounts that were added by hand.")


def _parse_time(option, text):
    try:
        return parse_timestamp(text)
    except ValueError:
        raise ValueError(f"{option} must look like 2026-01-05T14:30:00")


def _run_trace(options):
    since = None
    if options.since is not None:
        since = _parse_time("--since", options.since)
    dataset = load_dataset(options.data)
    if not dataset.graph.has_vertex(options.account):
        raise DataError(f"Unknown account: {options.account}\n"
                        "Look up IDs with: python -m khoj.cli search --bank HBL --prefix ACC0001")
    trail = trace_money(dataset.graph, options.account, options.hops, since)
    print(report.trail_report(trail, options.hops, since))


def _run_search(options):
    dataset = load_dataset(options.data)
    trie = tries_by_bank(dataset.accounts).get(options.bank)
    # Ask for one extra result, to know whether the list was cut short.
    matches = trie.autocomplete(options.prefix, options.limit + 1)
    print(report.search_report(options.prefix, matches, options.limit))


def _run_evaluate(options):
    dataset = load_dataset(options.data, include_added=False)
    print(report.evaluation_report(evaluate(dataset, options.data)))


def _run_benchmark(options):
    # Imported here so that every other command works without matplotlib.
    from benchmarks.runner import run_benchmarks
    timings = run_benchmarks(options.out)
    print(f"Saved timings.csv to {options.out}")
    try:
        from benchmarks.plots import draw_plots
    except ImportError:
        print("No plots drawn: install matplotlib with "
              "python -m pip install -r requirements.txt")
        return
    draw_plots(timings, options.out)
    print(f"Saved plots to {options.out}")


if __name__ == "__main__":
    # An unusual character in a file name must not crash an old terminal.
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
    sys.exit(main())
