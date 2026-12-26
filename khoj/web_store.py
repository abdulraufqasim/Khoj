"""PostgreSQL persistence for the Vercel-hosted dashboard."""

import os

import psycopg
from psycopg.rows import dict_row


class ConfigurationError(RuntimeError):
    """The hosted app is missing a required database setting."""


SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS khoj_users (
        name TEXT PRIMARY KEY,
        role TEXT NOT NULL CHECK (role IN ('admin', 'employee')),
        salt TEXT NOT NULL,
        rounds INTEGER NOT NULL,
        password_hash TEXT NOT NULL,
        first_account INTEGER,
        account_count INTEGER,
        CHECK ((first_account IS NULL) = (account_count IS NULL))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS khoj_added_accounts (
        account_id TEXT PRIMARY KEY,
        account_type TEXT NOT NULL,
        device_id TEXT NOT NULL,
        phone_id TEXT NOT NULL,
        bank TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS khoj_added_transactions (
        txn_id TEXT PRIMARY KEY,
        sender_id TEXT NOT NULL,
        receiver_id TEXT NOT NULL,
        amount DOUBLE PRECISION NOT NULL,
        timestamp TEXT NOT NULL,
        channel TEXT NOT NULL
    )
    """,
)


def connect():
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise ConfigurationError("DATABASE_URL is not configured.")
    return psycopg.connect(url, connect_timeout=8, row_factory=dict_row)


def ensure_schema(connection):
    for statement in SCHEMA:
        connection.execute(statement)


def get_user(connection, name):
    return connection.execute(
        """
        SELECT name, role, salt, rounds, password_hash, first_account, account_count
        FROM khoj_users WHERE name = %s
        """,
        (name,),
    ).fetchone()


def list_users(connection):
    return connection.execute(
        """
        SELECT name, role, first_account, account_count
        FROM khoj_users ORDER BY name
        """
    ).fetchall()


def user_count(connection):
    return connection.execute("SELECT count(*) AS count FROM khoj_users").fetchone()["count"]


def add_user(connection, user):
    connection.execute(
        """
        INSERT INTO khoj_users
            (name, role, salt, rounds, password_hash, first_account, account_count)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            user.name,
            user.role,
            user.salt,
            user.rounds,
            user.password_hash,
            user.first_account,
            user.account_count,
        ),
    )


def save_user(connection, user):
    connection.execute(
        """
        UPDATE khoj_users
        SET role = %s, salt = %s, rounds = %s, password_hash = %s,
            first_account = %s, account_count = %s
        WHERE name = %s
        """,
        (
            user.role,
            user.salt,
            user.rounds,
            user.password_hash,
            user.first_account,
            user.account_count,
            user.name,
        ),
    )


def remove_user(connection, name):
    connection.execute("DELETE FROM khoj_users WHERE name = %s", (name,))


def added_accounts(connection):
    return connection.execute(
        """
        SELECT account_id, account_type, device_id, phone_id, bank
        FROM khoj_added_accounts ORDER BY account_id
        """
    ).fetchall()


def added_transactions(connection):
    return connection.execute(
        """
        SELECT txn_id, sender_id, receiver_id, amount, timestamp, channel
        FROM khoj_added_transactions ORDER BY timestamp, txn_id
        """
    ).fetchall()
