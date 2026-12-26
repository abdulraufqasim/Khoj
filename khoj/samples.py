"""25 ready-made accounts for trying Khoj out.

They cover every payment pattern Khoj looks for, plus ordinary accounts that
should stay unflagged. They are saved as added payments, so removing the
added payments removes them too.
"""

from khoj.models import bank_in_turn, parse_timestamp
from khoj.payments import CHAIN, CIRCLE, COLLECT, add_payments, plan_payments

START = parse_timestamp("2026-03-10T09:00:00")
HOUR = 3600


class SampleAccount:
    """expected: the signal Khoj should raise, or None for no flag."""

    def __init__(self, account_id, role, expected):
        self.account_id = account_id
        self.role = role
        self.bank = bank_in_turn(int(account_id[-2:]))
        self.expected = expected


def _ids(first, last):
    return [f"ACC800{number:03d}" for number in range(first, last + 1)]


BIG_CIRCLE = _ids(1, 4)
SMALL_CIRCLE = _ids(5, 7)
ONE_DEVICE = _ids(8, 11)
FUNNEL = _ids(12, 21)  # 8 senders, then the mule, then the cash-out account
ORDINARY = _ids(22, 25)


def sample_accounts():
    """Return the 25 accounts in ID order."""
    groups = ((BIG_CIRCLE, "Money goes round 4 accounts", "cycle"),
              (SMALL_CIRCLE, "Money goes round 3 accounts", "cycle"),
              (ONE_DEVICE, "4 accounts on one device", "shared_identity"),
              (FUNNEL[:-2], "Pays the mule account", None),
              (FUNNEL[-2:-1], "Mule: 8 payments in, then all out", "funnel"),
              (FUNNEL[-1:], "Receives the mule's money", None),
              (ORDINARY, "Ordinary payments", None))
    return [SampleAccount(account_id, role, expected)
            for ids, role, expected in groups for account_id in ids]


def add_samples(dataset, data_dir):
    """Save the accounts with their payments. Return the new transaction IDs."""
    for sample in sample_accounts():
        if sample.account_id in dataset.accounts:
            raise ValueError(f"{sample.account_id} already exists. "
                             "Remove the added payments first.")

    payments = (plan_payments(BIG_CIRCLE, 80_000, START, 2 * HOUR, 0.95, CIRCLE)
                + plan_payments(SMALL_CIRCLE, 45_000, START, 5 * HOUR, 0.92, CIRCLE)
                + plan_payments(FUNNEL, 12_000, START, HOUR, 0.95, COLLECT)
                + plan_payments(ORDINARY, 2_500, START, 30 * HOUR, 0.40, CHAIN))
    banks = {sample.account_id: sample.bank for sample in sample_accounts()}
    transaction_ids, _ = add_payments(dataset, data_dir, payments, banks)

    # Saved separately, because only these new accounts share a device.
    shared = plan_payments(ONE_DEVICE, 1_800, START, 26 * HOUR, 0.50, CHAIN)
    more_ids, _ = add_payments(dataset, data_dir, shared, banks, share_device=True)
    return transaction_ids + more_ids
