"""Records payments typed in by a user.

They are saved in two extra files, added_transactions.csv and
added_accounts.csv, which the loader reads together with the generated ones.
The generated files never change, so earlier results can be repeated, and
removing the extra files undoes everything.

Time: O(A + P) to add P payments when A were added before, because we read the
existing file for the next free ID and for duplicates. Creating N accounts
adds O(N * P), because new IDs are kept in a short list. Space: O(A + P).
"""

import csv
from pathlib import Path

from khoj import config
from khoj.loader import (ACCOUNT_COLUMNS, TRANSACTION_COLUMNS, BadRow,
                         parse_transaction, read_rows)
from khoj.models import format_timestamp
from khoj.structures.hash_table import HashTable

CHAIN = "One pays the next"
CIRCLE = "Money returns to the first account"
COLLECT = "Many pay one, who passes it on"
MINIMUM_ACCOUNTS = ((CHAIN, 2), (CIRCLE, 3), (COLLECT, 3))


class Payment:
    """A payment that has not been saved yet."""

    def __init__(self, sender, receiver, amount, timestamp):
        self.sender = sender
        self.receiver = receiver
        self.amount = amount
        self.timestamp = timestamp


def clean_account_id(text):
    """Turn "123" or "acc000123" into "ACC000123".

    Only our own fake format is accepted, so that nobody stores a real bank
    account number here by mistake.
    """
    digits = text.strip().upper().removeprefix("ACC")
    if not (digits.isascii() and digits.isdigit()) or len(digits) > 6:
        raise ValueError(f"'{text}' is not an account number. "
                         "Use up to 6 digits, for example 123 or ACC000123.")
    return f"ACC{int(digits):06d}"


def check_bank(dataset, account_id, bank):
    """Raise ValueError unless a bank is given and, for a known account, is right."""
    if bank not in config.BANKS:
        raise ValueError(f"Choose a bank for {account_id}.")
    account = dataset.accounts.get(account_id)
    if account is not None and account.bank != bank:
        raise ValueError(f"{account_id} is at {account.bank}, not at {bank}.")


def plan_payments(accounts, amount, start, gap_seconds, pass_on, shape):
    """Return the payments for a group of accounts, in time order.

    accounts:  account IDs in the order the money moves
    pass_on:   part of the money each account sends on, for example 0.95
    shape:     CHAIN, CIRCLE or COLLECT
    """
    if shape == COLLECT:
        # Everyone pays the second-last account, which pays the last one.
        senders, collector, final = accounts[:-2], accounts[-2], accounts[-1]
        payments = [Payment(sender, collector, amount, start + i * gap_seconds)
                    for i, sender in enumerate(senders)]
        payments.append(Payment(collector, final,
                                round(amount * len(senders) * pass_on),
                                start + len(senders) * gap_seconds))
        return payments

    route = accounts + [accounts[0]] if shape == CIRCLE else accounts
    payments = []
    for i in range(len(route) - 1):
        payments.append(Payment(route[i], route[i + 1], round(amount),
                                start + i * gap_seconds))
        amount *= pass_on
    return payments


def add_payments(dataset, data_dir, payments, banks, share_device=False):
    """Check and save payments. Return (new transaction IDs, new account IDs).

    `banks` maps every account ID in the payments to its bank.
    Nothing is saved unless every payment is valid; otherwise ValueError says
    what is wrong. Unknown accounts are created as personal accounts, each
    with its own device and SIM, or all on one device if share_device is set.
    """
    folder = Path(data_dir)
    transactions_path = folder / config.ADDED_TRANSACTIONS_FILE
    accounts_path = folder / config.ADDED_ACCOUNTS_FILE

    last_number = 0
    already_added = HashTable()
    if transactions_path.is_file():
        for row in read_rows(transactions_path, TRANSACTION_COLUMNS):
            already_added.put(_fingerprint(row), True)
            digits = row[0].removeprefix("ADD")
            if digits.isdecimal():
                last_number = max(last_number, int(digits))

    rows = []
    new_accounts = []
    for number, payment in enumerate(payments, start=1):
        row = [f"ADD{last_number + number:07d}", payment.sender, payment.receiver,
               str(payment.amount), format_timestamp(payment.timestamp),
               config.CHANNELS[0]]
        try:
            parse_transaction(row)  # the same checks the loader makes
        except BadRow as problem:
            raise ValueError(f"Payment {number}: {problem}")
        if _fingerprint(row) in already_added:
            raise ValueError(f"Payment {number} was already added: same accounts, "
                             "amount and time.")
        already_added.put(_fingerprint(row), True)
        rows.append(row)
        for account_id in (payment.sender, payment.receiver):
            check_bank(dataset, account_id, banks.get(account_id))
            if account_id not in dataset.accounts and account_id not in new_accounts:
                new_accounts.append(account_id)
    if not rows:
        raise ValueError("there are no payments to add")

    if new_accounts:
        _append(accounts_path, ACCOUNT_COLUMNS,
                _new_account_rows(new_accounts, accounts_path, banks, share_device))
    _append(transactions_path, TRANSACTION_COLUMNS, rows)
    return [row[0] for row in rows], new_accounts


def remove_added(data_dir):
    """Delete every payment and account added by hand. Generated data stays."""
    for name in (config.ADDED_TRANSACTIONS_FILE, config.ADDED_ACCOUNTS_FILE):
        (Path(data_dir) / name).unlink(missing_ok=True)


def _fingerprint(row):
    """Everything except the ID and channel, to spot the same payment twice."""
    return "|".join((row[1], row[2], str(float(row[3])), row[4]))


def _new_account_rows(new_accounts, path, banks, share_device):
    """Invent devices and SIMs from 90001 up, above any generated number."""
    used = sum(1 for _ in read_rows(path, ACCOUNT_COLUMNS)) if path.is_file() else 0
    first = config.ADDED_DEVICE_START + used
    rows = []
    for i, account_id in enumerate(new_accounts):
        device = first if share_device else first + i
        rows.append([account_id, "personal", f"DEV{device:05d}", f"SIM{first + i:05d}",
                     banks.get(account_id)])
    return rows


def _append(path, columns, rows):
    is_new = not path.is_file()
    with open(path, "a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        if is_new:
            writer.writerow(columns)
        writer.writerows(rows)
