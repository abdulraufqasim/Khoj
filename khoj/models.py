"""The small record types shared by every module, plus formatting helpers."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from khoj import config

EPOCH = datetime(1970, 1, 1)


@dataclass(slots=True)
class Account:
    account_id: str
    account_type: str  # "personal" or "merchant"; descriptive only
    device_id: str
    phone_id: str
    bank: str = ""


@dataclass(slots=True)
class Transaction:
    txn_id: str
    sender_id: str
    receiver_id: str
    amount: float   # PKR
    timestamp: int  # seconds since 1970, so "6 hours later" is plain addition
    channel: str


@dataclass(slots=True)
class Flag:
    """One reason to look at an account. A lead for review, not proof."""

    account_id: str
    signal: str  # which detector raised it
    reason: str  # plain-English evidence
    since: int | None = None  # when the suspicious activity began, if known


def bank_in_turn(number):
    """Hand out the banks one after the other: account 1 HBL, account 2 UBL, ...

    Drawing them at random would use up random numbers, and then the same seed
    would no longer give the same payments as before.
    """
    return config.BANKS[(number - 1) % len(config.BANKS)]


def parse_timestamp(text):
    """Turn an ISO 8601 string such as 2026-01-05T14:30:00 into seconds.

    Raises ValueError if the text is not a date with a time. Offsets such as
    +05:00 are refused: all our files use one local clock with no offset.
    """
    if "T" not in text:
        raise ValueError("timestamp needs both a date and a time")
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is not None:
        raise ValueError("timestamp must not have a time zone offset")
    return int((moment - EPOCH).total_seconds())


def format_timestamp(seconds):
    """Turn seconds since 1970 back into an ISO 8601 string."""
    return (EPOCH + timedelta(seconds=seconds)).isoformat()


def format_duration(seconds):
    """Turn 19200 into '5h 20m'."""
    minutes = seconds // 60
    return f"{minutes // 60}h {minutes % 60:02d}m"


def format_money(amount):
    """Turn 85000 into 'PKR 85,000'."""
    return f"PKR {amount:,.0f}"
