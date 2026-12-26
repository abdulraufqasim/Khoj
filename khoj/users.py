"""User roles, account limits, and password hashing for the web app."""

import hashlib
import hmac
import secrets


HASH_ROUNDS = 600_000
MIN_PASSWORD_LENGTH = 8
MAX_ACCOUNT_NUMBER = 999_999
DEFAULT_ACCOUNT_COUNT = 100

ADMIN = "admin"
EMPLOYEE = "employee"
ROLES = (EMPLOYEE, ADMIN)

REMOVE_PAYMENTS = "remove added payments"
USE_TEST_ACCOUNTS = "use the test accounts"
CHANGE_FOLDER = "change the data folder"
MANAGE_USERS = "manage users"
ADMIN_ONLY = (REMOVE_PAYMENTS, USE_TEST_ACCOUNTS, CHANGE_FOLDER, MANAGE_USERS)


class User:
    """A user and the account range they may access."""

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


def create_user(name, role, password, first_account=None, account_count=None):
    """Create a validated user record without persisting it."""
    if not isinstance(name, str):
        raise ValueError("A user name needs 3 to 20 letters or digits, without spaces.")
    name = clean_name(name)
    if not (name.isascii() and name.isalnum() and 3 <= len(name) <= 20):
        raise ValueError("A user name needs 3 to 20 letters or digits, without spaces.")
    if role not in ROLES:
        raise ValueError(f"Unknown role: {role}")
    user = User(name, role, "", 0, "")
    user.salt, user.rounds, user.password_hash = hash_password(password)
    set_user_access(user, first_account, account_count)
    return user


def clean_name(name):
    return name.strip().lower()


def set_user_access(user, first_account, account_count):
    """Validate and apply an account range to a user."""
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


def hash_password(password):
    """Return a fresh (salt, rounds, hash) tuple after validating a password."""
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"A password needs at least {MIN_PASSWORD_LENGTH} characters.")
    salt = secrets.token_hex(16)
    return salt, HASH_ROUNDS, _hash(password, salt, HASH_ROUNDS)


def password_matches(password, salt, rounds, expected):
    """Compare a password with its PBKDF2 hash in constant time."""
    if not isinstance(password, str):
        return False
    attempt = _hash(password, salt, rounds)
    return hmac.compare_digest(attempt, expected)


def _hash(password, salt, rounds):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                               bytes.fromhex(salt), rounds).hex()
