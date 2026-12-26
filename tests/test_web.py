import asyncio
import math

import httpx
import pytest

from khoj import web_store
from khoj.web import app, _analysis, _integer, _new_session, _session_name


def request(method, path, **kwargs):
    async def send():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport,
                                     base_url="http://testserver") as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(send())


def test_health_and_dashboard_shell_are_public():
    from app import app as vercel_entrypoint

    assert vercel_entrypoint is app
    response = request("GET", "/")
    assert response.status_code == 200
    assert "Khoj" in response.text
    assert request("GET", "/static/web.js").status_code == 200
    assert request("GET", "/static/web.css").status_code == 200


def test_browser_mutations_require_the_same_origin_request_header():
    response = request("POST", "/api/auth/logout")
    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid browser request."


def test_missing_database_is_reported_without_a_fake_success(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    response = request("GET", "/api/session")
    assert response.status_code == 503
    assert response.json()["detail"] == "DATABASE_URL is not configured."
    assert request("GET", "/api/health").status_code == 503


def test_first_admin_setup_rejects_a_wrong_code_before_database_access(monkeypatch):
    monkeypatch.setenv("SESSION_SECRET", "x" * 32)
    monkeypatch.setenv("SETUP_CODE", "real-setup-code")
    response = request(
        "POST",
        "/api/auth/setup",
        headers={"X-Khoj-Request": "1"},
        json={"setup_code": "wrong", "name": "admin", "password": "long-password"},
    )
    assert response.status_code == 403


def test_session_cookie_is_signed_and_expires(monkeypatch):
    monkeypatch.setenv("SESSION_SECRET", "x" * 32)
    token = _new_session("admin")
    assert _session_name(token) == "admin"
    assert _session_name(token + "tampered") is None
    assert _session_name("admin:0:invalid") is None


@pytest.mark.parametrize("value", [True, 1.5, math.inf, "12"])
def test_web_numeric_inputs_reject_nonintegers(value):
    with pytest.raises(ValueError, match="whole number"):
        _integer(value, "Amount")


def test_analysis_combines_bundled_files_with_database_rows(monkeypatch):
    monkeypatch.setattr(web_store, "added_accounts", lambda connection: [{
        "account_id": "ACC999998",
        "account_type": "personal",
        "device_id": "DEV90001",
        "phone_id": "SIM90001",
        "bank": "HBL",
    }])
    monkeypatch.setattr(web_store, "added_transactions", lambda connection: [{
        "txn_id": "ADD0000001",
        "sender_id": "ACC000001",
        "receiver_id": "ACC999998",
        "amount": 500,
        "timestamp": "2026-12-01T00:00:00",
        "channel": "RAAST",
    }])

    analysis = _analysis(object())
    assert analysis.dataset.added_count == 1
    assert analysis.dataset.accounts.get("ACC999998").bank == "HBL"
    assert analysis.dataset.transactions[-1].txn_id == "ADD0000001"
