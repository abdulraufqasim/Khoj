"""Reads the CSV files into memory, rejecting and counting bad rows.

This module never opens the ground-truth file. Only evaluate.py may do that.

Time: O(n log n) for n transactions, because we sort them by time. Everything
else is O(n) on average. Space: O(n).
"""

import csv
import math
from pathlib import Path

from khoj import config
from khoj.models import Account, Transaction, parse_timestamp
from khoj.structures.graph import DirectedWeightedGraph
from khoj.structures.hash_table import HashTable

TRANSACTION_COLUMNS = ["txn_id", "sender_id", "receiver_id", "amount",
                       "timestamp", "channel"]
ACCOUNT_COLUMNS = ["account_id", "account_type", "device_id", "phone_id", "bank"]
BLACKLIST_COLUMNS = ["entry_type", "value"]


class DataError(Exception):
    """A whole file is missing or unusable. The message is for the user."""


class BadRow(Exception):
    """One row is unusable. The message is the reason we count it under."""


class RejectionLog:
    """Counts rejected rows by reason."""

    def __init__(self):
        self._counts = HashTable()

    def add(self, file_name, reason):
        key = f"{file_name}: {reason}"
        self._counts.put(key, self._counts.get(key, 0) + 1)

    def count(self, file_name, reason):
        return self._counts.get(f"{file_name}: {reason}", 0)

    def total(self):
        return sum(count for _, count in self._counts.items())

    def lines(self):
        return [f"{key} = {count}" for key, count in sorted(self._counts.items())]


class Dataset:
    """Everything the detectors are allowed to see."""

    def __init__(self):
        self.accounts = HashTable()  # account ID -> Account
        self.transactions = []       # oldest first
        self.graph = DirectedWeightedGraph()
        self.blacklist = []          # (entry_type, value)
        self.rejections = RejectionLog()
        self.added_count = 0         # payments typed in by a user


def load_dataset(data_dir, include_added=True):
    """Load a data folder. Raises DataError if a file is missing or unusable.

    Payments added by hand are included if there are any. The evaluation turns
    them off, because the ground truth knows nothing about them.
    """
    folder = Path(data_dir)
    dataset = Dataset()
    account_files = [folder / config.ACCOUNTS_FILE]
    transaction_files = [folder / config.TRANSACTIONS_FILE]
    if include_added:
        for name, files in ((config.ADDED_ACCOUNTS_FILE, account_files),
                            (config.ADDED_TRANSACTIONS_FILE, transaction_files)):
            if (folder / name).is_file():
                files.append(folder / name)

    for path in account_files:
        _load_accounts(path, dataset)
    seen_ids = HashTable()
    for path in transaction_files:
        before = len(dataset.transactions)
        _load_transactions(path, dataset, seen_ids)
        if path.name == config.ADDED_TRANSACTIONS_FILE:
            dataset.added_count = len(dataset.transactions) - before
    # Detectors rely on time order. The ID breaks ties, so results never
    # depend on the order of the rows in the files.
    dataset.transactions.sort(key=lambda t: (t.timestamp, t.txn_id))
    _load_blacklist(folder / config.BLACKLIST_FILE, dataset)
    _build_graph(dataset)
    return dataset


def _load_accounts(path, dataset):
    for row in read_rows(path, ACCOUNT_COLUMNS):
        try:
            _check_fields(row, ACCOUNT_COLUMNS)
            account = Account(*row)
            if account.account_type not in config.ACCOUNT_TYPES:
                raise BadRow("unknown account type")
            if account.bank not in config.BANKS:
                raise BadRow("unknown bank")
            if account.account_id in dataset.accounts:
                raise BadRow("duplicate account ID")
        except BadRow as problem:
            dataset.rejections.add(path.name, str(problem))
            continue
        dataset.accounts.put(account.account_id, account)


def _load_transactions(path, dataset, seen_ids):
    for row in read_rows(path, TRANSACTION_COLUMNS):
        try:
            transaction = parse_transaction(row)
            if transaction.txn_id in seen_ids:
                raise BadRow("duplicate transaction ID")
        except BadRow as problem:
            dataset.rejections.add(path.name, str(problem))
            continue
        seen_ids.put(transaction.txn_id, True)
        dataset.transactions.append(transaction)


def parse_transaction(row):
    """Turn one CSV row into a Transaction, or raise BadRow."""
    _check_fields(row, TRANSACTION_COLUMNS)
    txn_id, sender_id, receiver_id, amount_text, time_text, channel = row
    try:
        amount = float(amount_text)
    except ValueError:
        raise BadRow("amount is not a number")
    if not math.isfinite(amount):  # float() accepts "nan" and "inf"
        raise BadRow("amount is not a number")
    if amount <= 0:
        raise BadRow("non-positive amount")
    try:
        timestamp = parse_timestamp(time_text)
    except ValueError:
        raise BadRow("invalid timestamp")
    if sender_id == receiver_id:
        raise BadRow("self-transfer")
    if channel not in config.CHANNELS:
        raise BadRow("unknown channel")
    return Transaction(txn_id, sender_id, receiver_id, amount, timestamp, channel)


def _load_blacklist(path, dataset):
    for row in read_rows(path, BLACKLIST_COLUMNS):
        try:
            _check_fields(row, BLACKLIST_COLUMNS)
            if row[0] not in config.BLACKLIST_TYPES:
                raise BadRow("unknown entry type")
        except BadRow as problem:
            dataset.rejections.add(path.name, str(problem))
            continue
        dataset.blacklist.append((row[0], row[1]))


def _build_graph(dataset):
    """Add every known account, then every transfer in time order.

    A transfer may name an account missing from accounts.csv. We keep it,
    since the money still moved, and the graph creates that vertex itself.
    """
    for account_id in dataset.accounts:
        dataset.graph.add_vertex(account_id)
    for t in dataset.transactions:
        dataset.graph.add_edge(t.sender_id, t.receiver_id, t.amount,
                               t.timestamp, t.txn_id)


def read_rows(path, expected_header):
    """Yield each data row as a list of stripped strings, skipping blank lines."""
    if not path.is_file():
        raise DataError(f"File not found: {path}\n"
                        f"Create the data first with: python -m khoj.cli generate")
    # utf-8-sig also accepts files that Excel has re-saved with a hidden mark.
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as file:
        reader = csv.reader(file)
        header = [name.strip() for name in next(reader, [])]
        if header != expected_header:
            raise DataError(f"Wrong header in {path}\n"
                            f"Expected: {','.join(expected_header)}\n"
                            f"Found:    {','.join(header)}")
        for row in reader:
            if row:
                yield [field.strip() for field in row]


def _check_fields(row, columns):
    if len(row) > len(columns):
        raise BadRow("too many fields")
    if len(row) < len(columns) or "" in row:
        raise BadRow("missing field")
