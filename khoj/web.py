"""Vercel-compatible HTTP dashboard and API."""

import csv
import hashlib
import hmac
import json
import math
import os
import secrets
import shutil
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg.errors import UniqueViolation

from khoj import config, users, web_store
from khoj.detectors import Detection, run_detectors
from khoj.loader import ACCOUNT_COLUMNS, TRANSACTION_COLUMNS, DataError, load_dataset, read_rows
from khoj.models import format_timestamp, parse_timestamp
from khoj.payments import (MINIMUM_ACCOUNTS, Payment, add_payments, check_bank,
                           clean_account_id, plan_payments)
from khoj.samples import add_samples
from khoj.scenes import (build_scenes, can_see_path, funnel_transfers)
from khoj.scoring import new_findings, score_accounts, top_k
from khoj.search import tries_by_bank
from khoj.structures.hash_table import HashTable
from khoj.structures.trie import Trie
from khoj.tracing import trace_money


ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "dashboard"
SESSION_COOKIE = "khoj_session"
SESSION_SECONDS = 12 * 60 * 60
MAX_PAYMENT_ACCOUNTS = 15
MAX_TRANSFERS_SHOWN = 200
SEARCH_LIMIT = 20
DISCLAIMER = "Flags are leads for human review, not proof of fraud."
TEAM = (
    ("Taha Imran", "https://github.com/taha-git-10",
     "https://www.linkedin.com/in/taha-imran-1411b5285"),
    ("Abdul Rauf", "https://github.com/abdulraufqasim",
     "https://www.linkedin.com/in/abdul-rauf-qasim-392671252"),
)


@contextmanager
def database():
    connection = web_store.connect()
    try:
        web_store.ensure_schema(connection)
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


class Analysis:
    def __init__(self, dataset):
        self.dataset = dataset
        self.detection = run_detectors(dataset)
        self.risks = score_accounts(self.detection.flags)
        self.risk_of = HashTable()
        for risk in self.risks:
            self.risk_of.put(risk.account_id, risk)
        self.trie = Trie()
        for account_id in dataset.graph.vertices():
            self.trie.insert(account_id)
        self.trie_of_bank = tries_by_bank(dataset.accounts)

    def can_see(self, account_id):
        return True


class LimitedAnalysis:
    def __init__(self, whole, user):
        self.can_see = user.can_see
        self.dataset = whole.dataset
        found = whole.detection
        self.detection = Detection(
            [cycle for cycle in found.cycles if any(map(self.can_see, cycle.accounts))],
            [cluster for cluster in found.clusters
             if any(map(self.can_see, cluster.accounts))],
            [funnel for funnel in found.funnels if self.can_see(funnel.account)],
            [flag for flag in found.blacklist_flags if self.can_see(flag.account_id)],
        )
        self.risks = [risk for risk in whole.risks if self.can_see(risk.account_id)]
        self.risk_of = HashTable()
        for risk in self.risks:
            self.risk_of.put(risk.account_id, risk)
        self.trie = Trie()
        self.account_count = 0
        for account_id in self.dataset.graph.vertices():
            if self.can_see(account_id):
                self.trie.insert(account_id)
                self.account_count += 1
        self.trie_of_bank = tries_by_bank(self.dataset.accounts, self.can_see)


def _write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)


def _analysis(connection, user=None):
    with tempfile.TemporaryDirectory(prefix="khoj-") as temporary:
        folder = Path(temporary)
        base = ROOT / "data"
        for name in (config.ACCOUNTS_FILE, config.TRANSACTIONS_FILE,
                     config.BLACKLIST_FILE):
            source = base / name
            if not source.is_file():
                raise DataError(f"Required bundled data file is missing: {name}")
            shutil.copyfile(source, folder / name)
        added_account_rows = [
            [row["account_id"], row["account_type"], row["device_id"],
             row["phone_id"], row["bank"]]
            for row in web_store.added_accounts(connection)
        ]
        added_transaction_rows = [
            [row["txn_id"], row["sender_id"], row["receiver_id"], str(row["amount"]),
             row["timestamp"], row["channel"]]
            for row in web_store.added_transactions(connection)
        ]
        if added_account_rows:
            _write_csv(folder / config.ADDED_ACCOUNTS_FILE, ACCOUNT_COLUMNS,
                       added_account_rows)
        if added_transaction_rows:
            _write_csv(folder / config.ADDED_TRANSACTIONS_FILE, TRANSACTION_COLUMNS,
                       added_transaction_rows)
        whole = Analysis(load_dataset(folder))
    return whole if user is None or user.sees_everything() else LimitedAnalysis(whole, user)


def _database_user(row):
    if row is None:
        return None
    return users.User(row["name"], row["role"], row["salt"], row["rounds"],
                      row["password_hash"], row["first_account"], row["account_count"])


def _user_json(user):
    return {
        "name": user.name,
        "role": user.role,
        "access": user.describe_access(),
        "permissions": {
            "manage_users": user.may(users.MANAGE_USERS),
            "use_test_accounts": user.may(users.USE_TEST_ACCOUNTS),
            "remove_payments": user.may(users.REMOVE_PAYMENTS),
            "change_folder": user.may(users.CHANGE_FOLDER),
        },
    }


def _session_secret():
    secret = os.environ.get("SESSION_SECRET")
    if not secret or len(secret) < 32:
        raise HTTPException(503, "SESSION_SECRET must be set to at least 32 characters.")
    return secret.encode("utf-8")


def _new_session(name):
    expires = int(time.time()) + SESSION_SECONDS
    payload = f"{name}:{expires}"
    signature = hmac.new(_session_secret(), payload.encode("utf-8"),
                         hashlib.sha256).hexdigest()
    return f"{payload}:{signature}"


def _session_name(token):
    if not token:
        return None
    try:
        name, expires_text, signature = token.split(":", 2)
        expires = int(expires_text)
    except (ValueError, TypeError):
        return None
    if expires < time.time():
        return None
    payload = f"{name}:{expires}"
    expected = hmac.new(_session_secret(), payload.encode("utf-8"),
                        hashlib.sha256).hexdigest()
    return name if hmac.compare_digest(signature, expected) else None


def _set_session(response, name):
    response.set_cookie(
        SESSION_COOKIE,
        _new_session(name),
        max_age=SESSION_SECONDS,
        httponly=True,
        secure=os.environ.get("VERCEL") == "1",
        samesite="lax",
        path="/",
    )


def _clear_session(response):
    response.delete_cookie(
        SESSION_COOKIE,
        httponly=True,
        secure=os.environ.get("VERCEL") == "1",
        samesite="lax",
        path="/",
    )


def _current_user(request):
    name = _session_name(request.cookies.get(SESSION_COOKIE))
    if name is None:
        return None
    with database() as connection:
        return _database_user(web_store.get_user(connection, name))


def require_user(request):
    user = _current_user(request)
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    return user


def require_admin(user=Depends(require_user)):
    if not user.may(users.MANAGE_USERS):
        raise HTTPException(403, "An admin account is required.")
    return user


def _json_body(body, required=()):
    if not isinstance(body, dict):
        raise HTTPException(400, "A JSON object is required.")
    missing = [name for name in required if name not in body]
    if missing:
        raise HTTPException(400, f"Missing required field: {missing[0]}.")
    return body


def _integer(value, name):
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        return int(value)
    raise ValueError(f"{name} must be a whole number.")


def _risk_json(risk):
    return {
        "account_id": risk.account_id,
        "score": risk.score,
        "level": risk.level(),
        "flags": [
            {
                "signal": flag.signal,
                "reason": flag.reason,
                "since": None if flag.since is None else format_timestamp(flag.since),
            }
            for flag in risk.flags
        ],
    }


def _edge_json(edge):
    return {
        "transaction": edge.txn_id,
        "from": edge.source,
        "to": edge.target,
        "amount": edge.amount,
        "time": format_timestamp(edge.timestamp),
    }


def _filter_edges(analysis, edges):
    return [edge for edge in edges
            if analysis.can_see(edge.source) or analysis.can_see(edge.target)]


def _account_for(analysis, account_id):
    if not analysis.can_see(account_id) or not analysis.dataset.graph.has_vertex(account_id):
        raise HTTPException(404, "Account not found.")
    return analysis.dataset.accounts.get(account_id)


def _insert_new_rows(connection, folder, transaction_ids):
    account_path = Path(folder) / config.ADDED_ACCOUNTS_FILE
    if account_path.is_file():
        rows = list(read_rows(account_path, ACCOUNT_COLUMNS))
        for row in rows:
            connection.execute(
                """
                INSERT INTO khoj_added_accounts
                    (account_id, account_type, device_id, phone_id, bank)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (account_id) DO NOTHING
                """,
                row,
            )
    txn_path = Path(folder) / config.ADDED_TRANSACTIONS_FILE
    if txn_path.is_file():
        for row in read_rows(txn_path, TRANSACTION_COLUMNS):
            if row[0] in transaction_ids:
                connection.execute(
                    """
                    INSERT INTO khoj_added_transactions
                        (txn_id, sender_id, receiver_id, amount, timestamp, channel)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (row[0], row[1], row[2], float(row[3]), row[4], row[5]),
                )


def _commit_payments(connection, analysis, payments, banks, share_device=False):
    with tempfile.TemporaryDirectory(prefix="khoj-payments-") as temporary:
        folder = Path(temporary)
        added_accounts = [
            [row["account_id"], row["account_type"], row["device_id"],
             row["phone_id"], row["bank"]]
            for row in web_store.added_accounts(connection)
        ]
        added_transactions = [
            [row["txn_id"], row["sender_id"], row["receiver_id"], str(row["amount"]),
             row["timestamp"], row["channel"]]
            for row in web_store.added_transactions(connection)
        ]
        if added_accounts:
            _write_csv(folder / config.ADDED_ACCOUNTS_FILE, ACCOUNT_COLUMNS, added_accounts)
        if added_transactions:
            _write_csv(folder / config.ADDED_TRANSACTIONS_FILE, TRANSACTION_COLUMNS,
                       added_transactions)
        transaction_ids, _ = add_payments(analysis.dataset, folder, payments, banks,
                                          share_device)
        _insert_new_rows(connection, folder, set(transaction_ids))
    return transaction_ids


def _finding_json(finding):
    return {
        "account_id": finding.risk.account_id,
        "old_score": finding.old_score,
        "risk": _risk_json(finding.risk),
        "new_flags": [
            {"reason": flag.reason,
             "since": None if flag.since is None else format_timestamp(flag.since)}
            for flag in finding.new_flags
        ],
    }


def create_app():
    app = FastAPI(title="Khoj Payment Monitor")
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

    @app.exception_handler(web_store.ConfigurationError)
    async def database_configuration_error(request, problem):
        return JSONResponse({"detail": str(problem)}, status_code=503)

    @app.exception_handler(DataError)
    async def bundled_data_error(request, problem):
        return JSONResponse({"detail": str(problem)}, status_code=503)

    @app.middleware("http")
    async def protect_browser_writes(request, call_next):
        if (request.url.path.startswith("/api/")
                and request.method in {"POST", "PATCH", "PUT", "DELETE"}):
            if request.headers.get("x-khoj-request") != "1":
                return JSONResponse({"detail": "Invalid browser request."}, status_code=403)
            origin = request.headers.get("origin")
            if origin and urlsplit(origin).netloc.lower() != request.headers.get(
                    "host", "").lower():
                return JSONResponse({"detail": "Cross-origin requests are not allowed."},
                                    status_code=403)
        return await call_next(request)

    @app.get("/", response_class=HTMLResponse)
    def home():
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/scene", response_class=HTMLResponse)
    def scene_view(user=Depends(require_user)):
        with database() as connection:
            analysis = _analysis(connection, user)
        scenes_json = json.dumps(build_scenes(analysis)).replace("<", "\\u003c")
        template = (WEB_DIR / "scene3d.html").read_text(encoding="utf-8")
        return HTMLResponse(template.replace("/*SCENES*/[]", scenes_json))

    @app.get("/api/health")
    def health():
        with database() as connection:
            connection.execute("SELECT 1")
        return {"status": "ok"}

    @app.get("/api/session")
    def session(request: Request):
        with database() as connection:
            user = _database_user(web_store.get_user(
                connection, _session_name(request.cookies.get(SESSION_COOKIE))))
            return {
                "authenticated": user is not None,
                "needs_setup": web_store.user_count(connection) == 0,
                "user": None if user is None else _user_json(user),
            }

    @app.post("/api/auth/setup")
    def setup(body: dict):
        body = _json_body(body, ("setup_code", "name", "password"))
        if not all(isinstance(body[field], str) for field in ("setup_code", "name",
                                                               "password")):
            raise HTTPException(400, "Setup fields must be text.")
        _session_secret()
        expected_code = os.environ.get("SETUP_CODE")
        if not expected_code:
            raise HTTPException(503, "SETUP_CODE is not configured.")
        if not secrets.compare_digest(str(body["setup_code"]), expected_code):
            raise HTTPException(403, "The setup code is incorrect.")
        if body.get("password") != body.get("repeat_password"):
            raise HTTPException(400, "The two passwords are different.")
        try:
            user = users.create_user(body["name"], users.ADMIN, body["password"])
        except (ValueError, TypeError) as problem:
            raise HTTPException(400, str(problem)) from problem
        with database() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(714202)")
            if web_store.user_count(connection):
                raise HTTPException(409, "An admin already exists. Please sign in.")
            web_store.add_user(connection, user)
        response = JSONResponse({"user": _user_json(user)})
        _set_session(response, user.name)
        return response

    @app.post("/api/auth/login")
    def login(body: dict):
        body = _json_body(body, ("name", "password"))
        if not isinstance(body["name"], str) or not isinstance(body["password"], str):
            raise HTTPException(400, "User name and password must be text.")
        _session_secret()
        name = users.clean_name(body["name"])
        with database() as connection:
            user = _database_user(web_store.get_user(connection, name))
        password = str(body["password"])
        if user is None:
            users.password_matches(password, "00", users.HASH_ROUNDS, "0" * 64)
            raise HTTPException(401, "Wrong user name or password.")
        if not users.password_matches(password, user.salt, user.rounds,
                                      user.password_hash):
            raise HTTPException(401, "Wrong user name or password.")
        response = JSONResponse({"user": _user_json(user)})
        _set_session(response, user.name)
        return response

    @app.post("/api/auth/logout")
    def logout():
        response = JSONResponse({"ok": True})
        _clear_session(response)
        return response

    @app.get("/api/overview")
    def overview(user=Depends(require_user)):
        with database() as connection:
            analysis = _analysis(connection, user)
        risks = analysis.risks
        summary = {
            "transactions": len(analysis.dataset.transactions),
            "accounts": (analysis.account_count if hasattr(analysis, "account_count")
                         else analysis.dataset.graph.vertex_count()),
            "flagged": len(risks),
            "high_risk": sum(risk.level() == "HIGH" for risk in risks),
            "loops": len(analysis.detection.cycles),
            "funnels": len(analysis.detection.funnels),
            "linked_groups": len(analysis.detection.clusters),
            "rejections": analysis.dataset.rejections.total(),
        }
        return {"summary": summary, "rankings": [
            _risk_json(risk) for risk in top_k(risks, min(50, max(1, len(risks))))
        ] if risks else []}

    @app.get("/api/rings")
    def rings(kind: str, user=Depends(require_user)):
        with database() as connection:
            analysis = _analysis(connection, user)
        if kind == "loops":
            items = [{
                "description": cycle.describe(),
                "accounts": cycle.accounts,
                "transfers": [_edge_json(edge) for edge in cycle.edges],
            } for cycle in analysis.detection.cycles]
        elif kind == "linked":
            items = [{
                "description": cluster.describe(),
                "accounts": cluster.accounts,
                "links": [{"identifier": identifier, "accounts": accounts}
                          for identifier, accounts in cluster.links],
            } for cluster in analysis.detection.clusters]
        elif kind == "funnels":
            items = []
            for funnel in analysis.detection.funnels:
                transfers = funnel_transfers(analysis.dataset.graph, funnel)
                items.append({
                    "description": funnel.describe(),
                    "account": funnel.account,
                    "sender_count": funnel.sender_count,
                    "inflow": funnel.inflow,
                    "outflow": funnel.outflow,
                    "transfers": [_edge_json(edge) for edge in transfers],
                })
        else:
            raise HTTPException(400, "Choose loops, linked, or funnels.")
        return {"items": items}

    @app.get("/api/accounts")
    def search_accounts(bank: str, prefix: str = "ACC", user=Depends(require_user)):
        if bank not in config.BANKS:
            raise HTTPException(400, "Choose a bank from the list.")
        with database() as connection:
            analysis = _analysis(connection, user)
        matches = analysis.trie_of_bank.get(bank).autocomplete(prefix.strip().upper(),
                                                                SEARCH_LIMIT + 1)
        return {"items": matches[:SEARCH_LIMIT], "more": len(matches) > SEARCH_LIMIT}

    @app.get("/api/accounts/{account_id}")
    def account_details(account_id: str, user=Depends(require_user)):
        with database() as connection:
            analysis = _analysis(connection, user)
        account = _account_for(analysis, account_id)
        incoming = _filter_edges(analysis, analysis.dataset.graph.incoming(account_id))
        outgoing = _filter_edges(analysis, analysis.dataset.graph.outgoing(account_id))
        risk = analysis.risk_of.get(account_id)
        return {
            "account": None if account is None else {
                "account_id": account.account_id,
                "account_type": account.account_type,
                "device_id": account.device_id,
                "phone_id": account.phone_id,
                "bank": account.bank,
            },
            "risk": None if risk is None else _risk_json(risk),
            "incoming": [_edge_json(edge) for edge in incoming[-MAX_TRANSFERS_SHOWN:]],
            "outgoing": [_edge_json(edge) for edge in outgoing[-MAX_TRANSFERS_SHOWN:]],
        }

    @app.get("/api/trails/{account_id}")
    def trail(account_id: str, hops: int = 2, since: str | None = None,
              user=Depends(require_user)):
        if not 1 <= hops <= 6:
            raise HTTPException(400, "Hops must be between 1 and 6.")
        try:
            since_seconds = None if since in (None, "") else parse_timestamp(since)
        except ValueError as problem:
            raise HTTPException(400, str(problem)) from problem
        with database() as connection:
            analysis = _analysis(connection, user)
        _account_for(analysis, account_id)
        try:
            result = trace_money(analysis.dataset.graph, account_id, hops, since_seconds)
        except KeyError as problem:
            raise HTTPException(404, "Account not found.") from problem
        reached = [step for step in result.reached if can_see_path(analysis, step)]
        return {
            "origin": result.origin,
            "reached": [{
                "hops": step.hops,
                "account": step.account,
                "amount": step.edge.amount,
                "arrived": format_timestamp(step.edge.timestamp),
                "path": [part.account for part in step.path()],
            } for step in reached],
            "returned": (None if result.returned is None
                         or not can_see_path(analysis, result.returned)
                         else [part.account for part in result.returned.path()]),
        }

    @app.get("/api/scenes")
    def scenes(user=Depends(require_user)):
        with database() as connection:
            analysis = _analysis(connection, user)
        return {"items": build_scenes(analysis)}

    @app.post("/api/payments/plan")
    def plan(body: dict, user=Depends(require_user)):
        body = _json_body(body, ("shape", "accounts", "amount", "time",
                                 "gap_minutes", "pass_on"))
        minimums = dict(MINIMUM_ACCOUNTS)
        shape = body["shape"]
        accounts_input = body["accounts"]
        if not isinstance(shape, str) or shape not in minimums \
                or not isinstance(accounts_input, list):
            raise HTTPException(400, "Choose a valid payment pattern and account list.")
        if not minimums[shape] <= len(accounts_input) <= MAX_PAYMENT_ACCOUNTS:
            raise HTTPException(400, "The number of accounts is outside the allowed range.")
        try:
            count = _integer(body.get("count", len(accounts_input)), "Account count")
            if count != len(accounts_input):
                raise ValueError("The account count does not match the account list.")
            account_ids = [clean_account_id(item["id"]) for item in accounts_input]
            if len(set(account_ids)) != len(account_ids):
                raise ValueError("Each account number can be used only once.")
            amount = _integer(body["amount"], "Amount")
            gap = _integer(body["gap_minutes"], "Payment gap")
            pass_on = _integer(body["pass_on"], "Passed-on percentage")
            start = parse_timestamp(body["time"])
            if not 1 <= amount <= 100_000_000 or not 1 <= gap <= 10_000:
                raise ValueError("Amount or payment gap is outside the allowed range.")
            if not 1 <= pass_on <= 100:
                raise ValueError("Passed-on percentage must be between 1 and 100.")
            banks = {account_id: item.get("bank")
                     for account_id, item in zip(account_ids, accounts_input)}
        except (KeyError, TypeError, ValueError) as problem:
            raise HTTPException(400, str(problem)) from problem
        with database() as connection:
            analysis = _analysis(connection, user)
        for account_id, bank in banks.items():
            if not analysis.can_see(account_id):
                raise HTTPException(403, f"{account_id} is outside your account limit.")
            try:
                check_bank(analysis.dataset, account_id, bank)
            except ValueError as problem:
                raise HTTPException(400, str(problem)) from problem
        planned = plan_payments(account_ids, amount, start, gap * 60, pass_on / 100,
                                shape)
        return {
            "rows": [{"from": payment.sender, "to": payment.receiver,
                      "amount": payment.amount, "time": format_timestamp(payment.timestamp)}
                     for payment in planned],
            "unknown": [account_id for account_id in account_ids
                        if account_id not in analysis.dataset.accounts],
        }

    @app.post("/api/payments")
    def add_payment_rows(body: dict, user=Depends(require_user)):
        body = _json_body(body, ("rows", "banks"))
        if (not isinstance(body["rows"], list) or not body["rows"]
                or len(body["rows"]) > MAX_PAYMENT_ACCOUNTS):
            raise HTTPException(400, "Enter between 1 and 15 payments.")
        banks = body["banks"]
        if not isinstance(banks, dict):
            raise HTTPException(400, "Bank selections are invalid.")
        if not isinstance(body.get("share_device", False), bool):
            raise HTTPException(400, "Share-device selection must be true or false.")
        try:
            payments = []
            for row in body["rows"]:
                amount = _integer(row["amount"], "Amount")
                if not 1 <= amount <= 100_000_000:
                    raise ValueError("Amount must be between 1 and 100,000,000.")
                payments.append(Payment(
                    clean_account_id(row["from"]),
                    clean_account_id(row["to"]),
                    amount,
                    parse_timestamp(row["time"]),
                ))
        except (KeyError, TypeError, ValueError) as problem:
            raise HTTPException(400, str(problem)) from problem
        with database() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(714203)")
            before = _analysis(connection)
            for payment in payments:
                for account_id in (payment.sender, payment.receiver):
                    if not user.can_see(account_id):
                        raise HTTPException(403, f"{account_id} is outside your account limit.")
            try:
                ids = _commit_payments(connection, before, payments, banks,
                                       body.get("share_device", False))
            except ValueError as problem:
                raise HTTPException(400, str(problem)) from problem
            after = _analysis(connection)
            findings = new_findings(before.risks, after.risks)
            visible_findings = [finding for finding in findings
                                if user.can_see(finding.risk.account_id)]
            return {
                "count": len(ids),
                "accounts_checked": after.dataset.graph.vertex_count(),
                "new_findings": [_finding_json(finding) for finding in visible_findings],
            }

    @app.post("/api/payments/samples")
    def add_test_accounts(user=Depends(require_user)):
        if not user.may(users.USE_TEST_ACCOUNTS):
            raise HTTPException(403, "Only admins may use the test accounts.")
        with database() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(714203)")
            before = _analysis(connection)
            with tempfile.TemporaryDirectory(prefix="khoj-samples-") as temporary:
                folder = Path(temporary)
                accounts = [
                    [row["account_id"], row["account_type"], row["device_id"],
                     row["phone_id"], row["bank"]]
                    for row in web_store.added_accounts(connection)
                ]
                transactions = [
                    [row["txn_id"], row["sender_id"], row["receiver_id"],
                     str(row["amount"]), row["timestamp"], row["channel"]]
                    for row in web_store.added_transactions(connection)
                ]
                if accounts:
                    _write_csv(folder / config.ADDED_ACCOUNTS_FILE, ACCOUNT_COLUMNS, accounts)
                if transactions:
                    _write_csv(folder / config.ADDED_TRANSACTIONS_FILE,
                               TRANSACTION_COLUMNS, transactions)
                try:
                    ids = add_samples(before.dataset, folder)
                except (ValueError, DataError, OSError) as problem:
                    raise HTTPException(400, str(problem)) from problem
                _insert_new_rows(connection, folder, set(ids))
            after = _analysis(connection)
            return {"count": len(ids), "accounts_checked": after.dataset.graph.vertex_count(),
                    "new_findings": [_finding_json(item) for item in
                                     new_findings(before.risks, after.risks)]}

    @app.delete("/api/payments")
    def delete_added_payments(user=Depends(require_user)):
        if not user.may(users.REMOVE_PAYMENTS):
            raise HTTPException(403, "Only admins may remove added payments.")
        with database() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(714203)")
            connection.execute("DELETE FROM khoj_added_transactions")
            connection.execute("DELETE FROM khoj_added_accounts")
        return {"ok": True}

    @app.get("/api/users")
    def get_users(user=Depends(require_admin)):
        with database() as connection:
            rows = web_store.list_users(connection)
        return {"items": [{
            "name": row["name"],
            "role": row["role"],
            "access": ("All accounts" if row["account_count"] is None
                       else f'{row["account_count"]:,} accounts: '
                            f'ACC{row["first_account"]:06d} to '
                            f'ACC{row["first_account"] + row["account_count"] - 1:06d}'),
        } for row in rows]}

    @app.post("/api/users")
    def create_login(body: dict, user=Depends(require_admin)):
        body = _json_body(body, ("name", "role", "password", "repeat_password"))
        if body["password"] != body["repeat_password"]:
            raise HTTPException(400, "The two passwords are different.")
        try:
            first_account = body.get("first_account")
            account_count = body.get("account_count")
            if first_account is not None:
                first_account = _integer(first_account, "First account")
            if account_count is not None:
                account_count = _integer(account_count, "Account count")
            new_user = users.create_user(body["name"], body["role"], body["password"],
                                         first_account, account_count)
        except (ValueError, TypeError) as problem:
            raise HTTPException(400, str(problem)) from problem
        try:
            with database() as connection:
                web_store.add_user(connection, new_user)
        except UniqueViolation as problem:
            raise HTTPException(409, "That user name is already taken.") from problem
        return {"user": _user_json(new_user)}

    @app.patch("/api/users/{name}/access")
    def change_access(name: str, body: dict, user=Depends(require_admin)):
        body = _json_body(body, ("first_account", "account_count"))
        with database() as connection:
            target = _database_user(web_store.get_user(connection, users.clean_name(name)))
            if target is None:
                raise HTTPException(404, f"There is no user '{name}'.")
            try:
                first_account = body["first_account"]
                account_count = body["account_count"]
                if first_account is not None:
                    first_account = _integer(first_account, "First account")
                if account_count is not None:
                    account_count = _integer(account_count, "Account count")
                users.set_user_access(target, first_account, account_count)
            except (ValueError, TypeError) as problem:
                raise HTTPException(400, str(problem)) from problem
            web_store.save_user(connection, target)
        return {"user": _user_json(target)}

    @app.post("/api/users/{name}/reset-password")
    def reset_user_password(name: str, body: dict, user=Depends(require_admin)):
        body = _json_body(body, ("password", "repeat_password"))
        if body["password"] != body["repeat_password"]:
            raise HTTPException(400, "The two passwords are different.")
        with database() as connection:
            target = _database_user(web_store.get_user(connection, users.clean_name(name)))
            if target is None or target.role != users.EMPLOYEE:
                raise HTTPException(404, f"There is no employee '{name}'.")
            try:
                target.salt, target.rounds, target.password_hash = users.hash_password(
                    body["password"])
            except (ValueError, TypeError) as problem:
                raise HTTPException(400, str(problem)) from problem
            web_store.save_user(connection, target)
        return {"ok": True}

    @app.delete("/api/users/{name}")
    def delete_login(name: str, user=Depends(require_admin)):
        normalized = users.clean_name(name)
        if normalized == user.name:
            raise HTTPException(400, "You cannot remove yourself.")
        with database() as connection:
            if web_store.get_user(connection, normalized) is None:
                raise HTTPException(404, f"There is no user '{name}'.")
            web_store.remove_user(connection, normalized)
        return {"ok": True}

    @app.post("/api/me/password")
    def change_my_password(body: dict, user=Depends(require_user)):
        body = _json_body(body, ("old_password", "password", "repeat_password"))
        if body["password"] != body["repeat_password"]:
            raise HTTPException(400, "The two passwords are different.")
        with database() as connection:
            target = _database_user(web_store.get_user(connection, user.name))
            if target is None or not users.password_matches(
                    body["old_password"], target.salt, target.rounds,
                    target.password_hash):
                raise HTTPException(400, "The current password is wrong.")
            try:
                target.salt, target.rounds, target.password_hash = users.hash_password(
                    body["password"])
            except (ValueError, TypeError) as problem:
                raise HTTPException(400, str(problem)) from problem
            web_store.save_user(connection, target)
        return {"ok": True}

    @app.get("/api/data-source")
    def data_source(user=Depends(require_admin)):
        return {
            "path": "data/",
            "description": "Bundled synthetic dataset. The original CSV files are read-only; "
                           "added payments and new accounts are stored in Neon Postgres.",
        }

    @app.get("/{asset_name}", include_in_schema=False)
    def dashboard_asset(asset_name: str):
        if asset_name not in {"web.js", "web.css", "logo.svg", "logo_with_name.svg",
                              "scene3d.html"}:
            raise HTTPException(404, "Not found.")
        return FileResponse(WEB_DIR / asset_name)

    return app


app = create_app()
