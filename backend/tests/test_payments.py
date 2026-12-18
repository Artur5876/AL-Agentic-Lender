"""US-151 fast-track appraisal fee: Stripe test mode, checked on the backend.

FakePayments only (no network); the Stripe provider is tested for its sk_test_ guard."""

import logging
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from test_mint_on_approval import APPLICATION, BORROWER, BROKER, UNDERWRITER, decide

from app.chain import FakeChain
from app.config import Settings
from app.lifecycle import Actor, Status
from app.main import create_app
from app.payments import FakePayments, PaymentsNotConfigured, StripePayments, make_payments
from app.repository import InMemoryRepository

OTHER_BORROWER = {"Authorization": "Bearer dev:borrower-sean:borrower"}


def make(repo=None, payments=None, raise_errors=True):
    repo = repo or InMemoryRepository()
    payments = payments or FakePayments()
    settings = Settings(repository="memory", auth_mode="dev", default_broker_uid="broker-ciaran",
                        borrower_ref_salt="test-salt", payment_mode="fake")
    client = TestClient(create_app(settings, repo, chain=FakeChain(), payments=payments),
                        raise_server_exceptions=raise_errors)
    app_id = client.post("/applications", json=APPLICATION, headers=BORROWER).json()["id"]
    return client, repo, payments, app_id


def start(client, app_id, headers=BORROWER):
    return client.post(f"/applications/{app_id}/payments", headers=headers)


def confirm(client, app_id, payment_id, headers=BORROWER):
    return client.post(f"/applications/{app_id}/payments/{payment_id}/confirm", headers=headers)


def paid(client, payments, app_id):
    """Start, let the (fake) PaymentSheet succeed, confirm."""
    pid = start(client, app_id).json()["paymentId"]
    payments.set_status(pid, "succeeded")
    r = confirm(client, app_id, pid)
    assert r.status_code == 200, r.text
    return pid, r


# ---------- start ----------

def test_start_creates_intent_and_writes_nothing():
    client, repo, payments, app_id = make()
    before = repo.get_application(app_id)
    r = start(client, app_id)
    assert r.status_code == 201
    body = r.json()
    assert set(body) == {"paymentId", "clientSecret", "publishableKey", "amount", "currency"}
    assert body["amount"] == 9500 and body["currency"] == "eur"
    assert body["publishableKey"] == "pk_test_fake" and body["clientSecret"]
    intent = payments.intents[body["paymentId"]]
    assert intent["amount"] == 9500 and intent["currency"] == "eur"
    assert intent["metadata"] == {"applicationId": app_id, "borrowerId": "borrower-aoife"}
    assert repo.get_application(app_id) == before          # nothing written
    assert repo.get_payment(body["paymentId"]) is None


@pytest.mark.parametrize("headers,code", [(BROKER, 403), (UNDERWRITER, 403),
                                          (OTHER_BORROWER, 404)],
                         ids=["broker", "underwriter", "other_borrower"])
def test_only_the_owner_borrower_may_pay(headers, code):
    client, _, payments, app_id = make()
    assert start(client, app_id, headers).status_code == code
    pid = start(client, app_id).json()["paymentId"]
    payments.set_status(pid, "succeeded")
    assert confirm(client, app_id, pid, headers).status_code == code


def test_unknown_application_is_404():
    client, _, _, _ = make()
    assert start(client, "AL-2026-9999").status_code == 404
    assert confirm(client, "AL-2026-9999", "pi_x").status_code == 404


def test_already_paid_is_409():
    client, _, payments, app_id = make()
    paid(client, payments, app_id)
    r = start(client, app_id)
    assert r.status_code == 409 and r.json()["error"]["code"] == "already_paid"


def _move(repo, app_id, path):
    now = datetime.now(UTC)
    for target, reason in path:
        decision = {"outcome": target.value, "reason": reason, "by": "uw", "at": now}
        if target in (Status.DECLINED, Status.UNDERWRITER_APPROVED):
            repo.record_decision(app_id, target, Actor.UNDERWRITER, "uw", reason, now,
                                 decision, {"applicationId": app_id, **decision}, None)
        else:
            repo.change_status(app_id, target, Actor.UNDERWRITER, "uw", reason, now)


@pytest.mark.parametrize("path", [
    [(Status.DECLINED, "LTV too high")],
    [(Status.UNDERWRITER_APPROVED, None), (Status.FUNDED, None), (Status.CLOSED, None)],
], ids=["declined", "closed"])
def test_declined_and_closed_cannot_pay(path):
    client, repo, payments, app_id = make()
    _move(repo, app_id, path)
    r = start(client, app_id)
    assert r.status_code == 409 and r.json()["error"]["code"] == "payment_not_allowed"
    assert payments.intents == {}


def test_approved_application_can_still_pay():
    client, _, _, app_id = make()
    decide(client, app_id, "underwriter_approved")
    assert start(client, app_id).status_code == 201


def test_provider_down_on_start_is_502():
    client, _, payments, app_id = make()
    payments.fail = True
    r = start(client, app_id)
    assert r.status_code == 502 and r.json()["error"]["code"] == "payment_provider_unavailable"


# ---------- confirm ----------

def test_confirm_success_writes_payment_and_application_together():
    client, repo, payments, app_id = make()
    status_before = repo.get_application(app_id)["status"]
    pid, r = paid(client, payments, app_id)
    body = r.json()
    assert body == {**body, "paymentId": pid, "applicationId": app_id,
                    "borrowerId": "borrower-aoife", "amount": 9500, "currency": "eur",
                    "stripePaymentIntentId": pid, "status": "succeeded"}
    stored = repo.get_payment(pid)
    assert {k: stored[k] for k in ("applicationId", "borrowerId", "amount", "currency",
                                   "stripePaymentIntentId", "status")} == \
        {"applicationId": app_id, "borrowerId": "borrower-aoife", "amount": 9500,
         "currency": "eur", "stripePaymentIntentId": pid, "status": "succeeded"}
    app = repo.get_application(app_id)
    assert app["payment"] == {"status": "paid", "paymentId": pid}
    assert app["status"] == status_before                  # paying never changes the status
    assert client.get(f"/applications/{app_id}", headers=BORROWER).json()["payment"] == \
        {"status": "paid", "paymentId": pid}


@pytest.mark.parametrize("status", ["requires_payment_method", "requires_confirmation",
                                    "requires_action", "processing", "requires_capture",
                                    "canceled"])
def test_every_non_success_status_writes_nothing(status):
    client, repo, payments, app_id = make()
    pid = start(client, app_id).json()["paymentId"]
    payments.set_status(pid, status)
    r = confirm(client, app_id, pid)
    assert r.status_code == 409 and r.json()["error"]["code"] == "payment_not_confirmed"
    assert repo.get_payment(pid) is None and repo.get_application(app_id)["payment"] is None


def test_payment_for_another_application_is_rejected():
    client, repo, payments, app_a = make()
    app_b = client.post("/applications", json=APPLICATION, headers=BORROWER).json()["id"]
    pid = start(client, app_b).json()["paymentId"]
    payments.set_status(pid, "succeeded")
    r = confirm(client, app_a, pid)                        # paid for B, claimed for A
    assert r.status_code == 409 and r.json()["error"]["code"] == "payment_not_confirmed"
    assert repo.get_payment(pid) is None
    assert repo.get_application(app_a)["payment"] is None


@pytest.mark.parametrize("change", [{"amount": 100}, {"currency": "usd"}],
                         ids=["amount", "currency"])
def test_wrong_amount_or_currency_is_rejected(change):
    client, repo, payments, app_id = make()
    pid = start(client, app_id).json()["paymentId"]
    payments.intents[pid].update(change, status="succeeded")
    r = confirm(client, app_id, pid)
    assert r.status_code == 409 and r.json()["error"]["code"] == "payment_not_confirmed"
    assert repo.get_payment(pid) is None


def test_unknown_payment_id_is_rejected():
    client, repo, _, app_id = make()
    r = confirm(client, app_id, "pi_does_not_exist")
    assert r.status_code == 409 and r.json()["error"]["code"] == "payment_not_confirmed"
    assert repo.get_application(app_id)["payment"] is None


def test_provider_down_on_confirm_is_502_and_writes_nothing():
    client, repo, payments, app_id = make()
    pid = start(client, app_id).json()["paymentId"]
    payments.set_status(pid, "succeeded")
    payments.fail = True
    r = confirm(client, app_id, pid)
    assert r.status_code == 502 and r.json()["error"]["code"] == "payment_provider_unavailable"
    assert repo.get_payment(pid) is None and repo.get_application(app_id)["payment"] is None


def test_repeated_confirm_is_idempotent():
    client, repo, payments, app_id = make()
    pid, first = paid(client, payments, app_id)
    updated_at = repo.get_application(app_id)["updatedAt"]
    again = confirm(client, app_id, pid)
    assert again.status_code == 200 and again.json() == first.json()
    assert repo.get_application(app_id)["updatedAt"] == updated_at   # nothing rewritten


def test_second_successful_payment_is_409_and_logged(caplog):
    client, repo, payments, app_id = make()
    first, _ = paid(client, payments, app_id)
    second = payments.create_intent(9500, "eur", {"applicationId": app_id,
                                                  "borrowerId": "borrower-aoife"})["id"]
    payments.set_status(second, "succeeded")
    with caplog.at_level(logging.WARNING, logger="al.payments"):
        r = confirm(client, app_id, second)
    assert r.status_code == 409 and r.json()["error"]["code"] == "already_paid"
    assert repo.get_payment(second) is None
    assert repo.get_application(app_id)["payment"]["paymentId"] == first
    msg = " ".join(rec.getMessage() for rec in caplog.records)
    assert second in msg and first in msg and "Refund" in msg


def test_audit_record_and_audit_check_unaffected_by_payment():
    client, _, payments, app_id = make()
    decide(client, app_id, "underwriter_approved")
    paid(client, payments, app_id)
    r = client.get(f"/applications/{app_id}/audit-check", headers=UNDERWRITER)
    assert r.json()["matches"] is True


# ---------- Stripe provider guard (no network) ----------

@pytest.mark.parametrize("secret,publishable", [
    ("", "pk_test_x"), (None, "pk_test_x"), ("sk_live_abc", "pk_test_x"),
    ("rk_test_abc", "pk_test_x"), ("sk_test_abc", "pk_live_x"), ("sk_test_abc", ""),
], ids=["empty", "missing", "live", "restricted", "live_publishable", "no_publishable"])
def test_stripe_provider_refuses_non_test_keys(secret, publishable):
    provider = StripePayments(secret, publishable)
    with pytest.raises(PaymentsNotConfigured):
        provider.create_intent(9500, "eur", {})
    with pytest.raises(PaymentsNotConfigured):
        provider.retrieve_intent("pi_x")


def test_live_key_through_the_api_is_503_and_key_not_echoed():
    repo = InMemoryRepository()
    settings = Settings(repository="memory", auth_mode="dev", default_broker_uid="broker-ciaran",
                        payment_mode="stripe", stripe_secret_key="sk_live_SECRET123",
                        stripe_publishable_key="pk_live_x")
    client = TestClient(create_app(settings, repo, chain=FakeChain()))
    app_id = client.post("/applications", json=APPLICATION, headers=BORROWER).json()["id"]
    r = start(client, app_id)
    assert r.status_code == 503 and r.json()["error"]["code"] == "payments_not_configured"
    assert "SECRET123" not in r.text


def test_keys_come_from_stripes_env_names(monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_from_env")
    monkeypatch.setenv("STRIPE_PUBLISHABLE_KEY", "pk_test_from_env")
    s = Settings(payment_mode="stripe")
    assert s.stripe_secret_key.get_secret_value() == "sk_test_from_env"
    assert "sk_test_from_env" not in repr(s)               # SecretStr: never printed
    provider = make_payments(s)
    assert isinstance(provider, StripePayments)
    assert provider.publishable_key == "pk_test_from_env"


@pytest.fixture
def no_stripe_package(monkeypatch):
    """Simulate an old venv without the stripe package (sys.modules entry None = ImportError)."""
    import sys
    monkeypatch.setitem(sys.modules, "stripe", None)


def test_non_test_keys_never_import_stripe(no_stripe_package):
    """The key guard runs before the import, so a missing package does not matter here."""
    provider = StripePayments("sk_live_abc", "pk_live_x")
    with pytest.raises(PaymentsNotConfigured, match="TEST key"):
        provider.create_intent(9500, "eur", {})
    with pytest.raises(PaymentsNotConfigured, match="TEST key"):
        provider.retrieve_intent("pi_x")


def test_missing_stripe_package_is_503_not_500(no_stripe_package):
    repo = InMemoryRepository()
    settings = Settings(repository="memory", auth_mode="dev", default_broker_uid="broker-ciaran",
                        payment_mode="stripe", stripe_secret_key="sk_test_abc",
                        stripe_publishable_key="pk_test_abc")
    client = TestClient(create_app(settings, repo, chain=FakeChain()),
                        raise_server_exceptions=False)
    app_id = client.post("/applications", json=APPLICATION, headers=BORROWER).json()["id"]
    for r in (start(client, app_id), confirm(client, app_id, "pi_x")):
        assert r.status_code == 503 and r.json()["error"]["code"] == "payments_not_configured"
        assert "not installed" in r.json()["error"]["message"] and "sk_test_abc" not in r.text


# ---------- StripePayments with real stripe-python objects (offline, no network) ----------

class _OfflineStripe:
    """Stands in for StripeClient: returns real stripe.PaymentIntent objects, so the
    conversion to plain dicts is tested exactly as with the live API."""

    def __init__(self, intent):
        from types import SimpleNamespace
        self.v1 = SimpleNamespace(payment_intents=SimpleNamespace(
            create=lambda params: intent, retrieve=lambda intent_id: intent))


def _real_intent(metadata):
    import stripe
    return stripe.PaymentIntent.construct_from(
        {"id": "pi_offline_1", "object": "payment_intent", "status": "succeeded",
         "amount": 9500, "currency": "eur", "client_secret": "pi_offline_1_secret_x",
         "metadata": metadata}, "sk_test_offline")


@pytest.mark.parametrize("metadata", [{"applicationId": "AL-2026-0001", "borrowerId": "b1"},
                                      {}], ids=["with_metadata", "empty_metadata"])
def test_stripe_provider_converts_real_stripe_objects(metadata):
    """Found in the live test-mode check: dict(pi.metadata) raised TypeError (500)."""
    provider = StripePayments("sk_test_offline", "pk_test_offline")
    provider._client = _OfflineStripe(_real_intent(metadata))
    out = provider.retrieve_intent("pi_offline_1")
    assert out == {"id": "pi_offline_1", "status": "succeeded", "amount": 9500,
                   "currency": "eur", "metadata": metadata}
    assert type(out["metadata"]) is dict
    assert provider.create_intent(9500, "eur", metadata) == {
        "id": "pi_offline_1", "clientSecret": "pi_offline_1_secret_x"}


def test_confirm_flow_with_real_stripe_objects():
    """The whole confirm path on a real stripe.PaymentIntent (what crashed live)."""
    repo = InMemoryRepository()
    provider = StripePayments("sk_test_offline", "pk_test_offline")
    settings = Settings(repository="memory", auth_mode="dev", default_broker_uid="broker-ciaran")
    client = TestClient(create_app(settings, repo, chain=FakeChain(), payments=provider))
    app_id = client.post("/applications", json=APPLICATION, headers=BORROWER).json()["id"]
    provider._client = _OfflineStripe(_real_intent({"applicationId": app_id,
                                                     "borrowerId": "borrower-aoife"}))
    r = confirm(client, app_id, "pi_offline_1")
    assert r.status_code == 200, r.text
    assert repo.get_application(app_id)["payment"] == {"status": "paid",
                                                       "paymentId": "pi_offline_1"}

