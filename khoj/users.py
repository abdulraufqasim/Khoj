"""People who may sign in to the dashboard, and what each role may do.

Users are kept in one CSV file. We never save a password, only a hash of it:
a one-way scramble. To check a password we scramble it again and compare.

Finding a user is O(U) for U users, because the file is read each time. That
way a removed user loses access at once.
"""

import csv
import hashlib
import hmac
import secrets
from pathlib import Path

from khoj.structures.hash_table import HashTable

USERS_FILE = Path(__file__).resolve().parent.parent / "dashboard" / "users.csv"
COLUMNS = ["name", "role", "salt", "rounds", "password_hash",
           "first_account", "account_count"]  # the last two are empty for "all accounts"
OLD_COLUMN_COUNT = 5  # files written before account limits existed
HASH_ROUNDS = 600_000  # makes each guess slow for someone who steals the file
MIN_PASSWORD_LENGTH = 8
MAX_ACCOUNT_NUMBER = 999_999
DEFAULT_ACCOUNT_COUNT = 100

ADMIN = "admin"
EMPLOYEE = "employee"
ROLES = (EMPLOYEE, ADMIN)

# Everything not listed here is open to both roles.
REMOVE_PAYMENTS = "remove added payments"
USE_TEST_ACCOUNTS = "use the test accounts"
CHANGE_FOLDER = "change the data folder"
MANAGE_USERS = "manage users"
ADMIN_ONLY = (REMOVE_PAYMENTS, USE_TEST_ACCOUNTS, CHANGE_FOLDER, MANAGE_USERS)


class User:
    """account_count is None if the user may check every account. Otherwise they
    may check that many account numbers, starting at first_account."""

    def __init__(self, name, role, salt, rounds, password_hash,
                 first_account=None, account_count=None):
        self.name = name
        self.role = role
        self.salt = salt
        self.rounds = rounds
        self.password_hash = password_hash
        self.first_account = first_account
        self.account_count = account_count

    def may(self, action):
        return self.role == ADMIN or action not in ADMIN_ONLY

    def sees_everything(self):
        return self.role == ADMIN or self.account_count is None

    def can_see(self, account_id):
        if self.sees_everything():
            return True
        digits = account_id.removeprefix("ACC")
        if not (digits.isascii() and digits.isdigit()):
            return False
        return 0 <= int(digits) - self.first_account < self.account_count

    def describe_access(self):
        if self.sees_everything():
            return "All accounts"
        last = self.first_account + self.account_count - 1
        return (f"{self.account_count:,} accounts: ACC{self.first_account:06d} "
                f"to ACC{last:06d}")


def load_users():
    """Return a HashTable: name -> User. Empty if nobody has been added yet."""
    users = HashTable()
    if not USERS_FILE.is_file():
        return users
    with open(USERS_FILE, newline="", encoding="utf-8") as file:
        rows = csv.reader(file)
        next(rows, None)  # skip the header
        for row in rows:
            if len(row) == OLD_COLUMN_COUNT:
                row += ["", ""]
            if len(row) != len(COLUMNS) or row[1] not in ROLES or not row[3].isdecimal():
                raise _damaged()
            name, role, salt, rounds, password_hash, first, count = row
            if first == "" and count == "":
                access = (None, None)
            elif first.isdecimal() and count.isdecimal():
                access = (int(first), int(count))
            else:
                raise _damaged()  # never guess what somebody may see
            users.put(name, User(name, role, salt, int(rounds), password_hash, *access))
    return users


def _damaged():
    return ValueError(f"{USERS_FILE.name} is damaged. Ask an admin to check it.")


def add_user(name, role, password, first_account=None, account_count=None):
    """Save a new user. Raises ValueError if anything is not allowed."""
    name = clean_name(name)
    if not (name.isascii() and name.isalnum() and 3 <= len(name) <= 20):
        raise ValueError("A user name needs 3 to 20 letters or digits, without spaces.")
    if role not in ROLES:
        raise ValueError(f"Unknown role: {role}")
    users = load_users()
    if name in users:
        raise ValueError(f"The user name '{name}' is taken.")
    user = User(name, role, "", 0, "")
    _set_password(user, password)
    _set_access(user, first_account, account_count)
    users.put(name, user)
    _save(users)


def set_access(name, first_account, account_count):
    """Change which accounts an employee may check. None and None means all."""
    users = load_users()
    user = users.get(name)
    if user is None:
        raise ValueError(f"There is no user '{name}'.")
    _set_access(user, first_account, account_count)
    _save(users)


def add_first_admin(name, password):
    """Only works while there are no users at all."""
    if len(load_users()) > 0:
        raise ValueError("An admin already exists. Please sign in.")
    add_user(name, ADMIN, password)


def remove_user(name, removed_by):
    """Nobody can remove themselves, so one admin always remains."""
    if name == removed_by:
        raise ValueError("You cannot remove yourself.")
    users = load_users()
    if name not in users:
        raise ValueError(f"There is no user '{name}'.")
    users.delete(name)
    _save(users)


def sign_in(name, password):
    """Return the User if the name and password match, otherwise None."""
    user = load_users().get(clean_name(name))
    if user is None:
        # Do the same slow work, so timing does not reveal which names exist.
        _hash(password, "00", HASH_ROUNDS)
        return None
    attempt = _hash(password, user.salt, user.rounds)
    return user if hmac.compare_digest(attempt, user.password_hash) else None


def change_password(name, old_password, new_password):
    if sign_in(name, old_password) is None:
        raise ValueError("The current password is wrong.")
    users = load_users()
    _set_password(users.get(clean_name(name)), new_password)
    _save(users)


def reset_password(name, new_password):
    """For an admin, when an employee has forgotten their password."""
    users = load_users()
    user = users.get(name)
    if user is None or user.role != EMPLOYEE:
        raise ValueError(f"There is no employee '{name}'.")
    _set_password(user, new_password)
    _save(users)


def clean_name(name):
    return name.strip().lower()


def _set_access(user, first_account, account_count):
    if (first_account, account_count) != (None, None):
        if user.role == ADMIN:
            raise ValueError("An admin always sees every account.")
        if first_account is None or account_count is None:
            raise ValueError("A limit needs a first account and a number of accounts.")
        if first_account < 1 or account_count < 1:
            raise ValueError("The limit must start at account 1 or later and allow at "
                             "least one account.")
        if first_account + account_count - 1 > MAX_ACCOUNT_NUMBER:
            raise ValueError(f"Account numbers end at {MAX_ACCOUNT_NUMBER:,}.")
    user.first_account = first_account
    user.account_count = account_count


def _set_password(user, password):
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"A password needs at least {MIN_PASSWORD_LENGTH} characters.")
    # A random salt gives two people with the same password different hashes.
    user.salt = secrets.token_hex(16)
    user.rounds = HASH_ROUNDS
    user.password_hash = _hash(password, user.salt, user.rounds)


def _hash(password, salt, rounds):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                               bytes.fromhex(salt), rounds).hex()


def _save(users):
    """Write a new file, then swap it in, so a crash cannot leave half a file."""
    temporary = USERS_FILE.with_suffix(".tmp")
    with open(temporary, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(COLUMNS)
        for name in sorted(users):
            user = users.get(name)
            # csv writes None as an empty field.
            writer.writerow([user.name, user.role, user.salt, user.rounds,
                             user.password_hash, user.first_account, user.account_count])
    temporary.replace(USERS_FILE)
