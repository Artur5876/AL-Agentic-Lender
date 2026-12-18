"""Fast-track appraisal fee with Stripe, TEST MODE ONLY (US-151, mobile screen M-06).

Flow (the client is never trusted):
 1. POST /applications/{id}/payments: the backend creates a PaymentIntent for EUR 95.00 with
    metadata {applicationId, borrowerId} and returns its client secret. Nothing is written.
 2. The app shows Stripe's PaymentSheet with clientSecret + publishableKey.
 3. POST /applications/{id}/payments/{paymentId}/confirm: the backend RETRIEVES the intent from
    Stripe and only if it succeeded, for this application, for 9500 EUR cents, writes
    payments/{paymentId} and applications/{id}.payment in one repository transaction.

Paying never changes the application status and is not part of the audit record.

Providers (AL_PAYMENT_MODE):
- StripePayments: the real Stripe API, keys only from STRIPE_SECRET_KEY / STRIPE_PUBLISHABLE_KEY.
  Refuses to run unless the keys are TEST keys (sk_test_ / pk_test_). Keys are never logged.
- FakePayments: in memory, no network. For tests.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from datetime import datetime
from typing import Protocol

from .auth import CurrentUser
from .lifecycle import Status
from .repository import Repository

log = logging.getLogger("al.payments")

FEE_CENTS = 9500  # EUR 95.00 fast-track appraisal fee (agreed 29 Nov 2026)
CURRENCY = "eur"
NOT_PAYABLE = frozenset({Status.DECLINED, Status.CLOSED})


# ---------- errors (codes match docs/api.md) ----------

class PaymentError(Exception):
    status_code = 409
    code = "payment_error"


class AlreadyPaid(PaymentError):
    code = "already_paid"


class PaymentNotAllowed(PaymentError):
    code = "payment_not_allowed"


class PaymentNotConfirmed(PaymentError):
    code = "payment_not_confirmed"


class PaymentProviderUnavailable(PaymentError):
    status_code = 502
    code = "payment_provider_unavailable"


class PaymentsNotConfigured(PaymentError):
    status_code = 503
    code = "payments_not_configured"


class UnknownPayment(Exception):
    """Provider has no such PaymentIntent (the client sent a wrong ID)."""


# ---------- providers ----------

class PaymentProvider(Protocol):
    publishable_key: str

    def create_intent(self, amount: int, currency: str, metadata: dict) -> dict:
        """Returns {"id", "clientSecret"}. Raises PaymentProviderUnavailable."""
        ...

    def retrieve_intent(self, intent_id: str) -> dict:
        """Returns {"id", "status", "amount", "currency", "metadata"}.
        Raises UnknownPayment or PaymentProviderUnavailable."""
        ...


def _stripe_module():
    """The stripe package, imported only once real (test) keys are set. If it is missing
    (an old venv), the endpoints answer 503 payments_not_configured instead of crashing."""
    try:
        import stripe
    except ImportError as exc:
        raise PaymentsNotConfigured(
            "Payments are disabled: the 'stripe' package is not installed "
            "(pip install -r requirements.txt).") from exc
    return stripe


class StripePayments:
    """Stripe test mode. The key check runs on every call, so the API itself still starts
    without keys (the payment endpoints then answer 503 payments_not_configured)."""

    def __init__(self, secret_key: str | None, publishable_key: str | None):
        self._secret_key = secret_key or ""
        self.publishable_key = publishable_key or ""
        self._client = None

    def _stripe(self):
        if not self._secret_key.startswith("sk_test_"):
            raise PaymentsNotConfigured(
                "Payments are disabled: STRIPE_SECRET_KEY must be a Stripe TEST key (sk_test_...).")
        if not self.publishable_key.startswith("pk_test_"):
            raise PaymentsNotConfigured(
                "Payments are disabled: STRIPE_PUBLISHABLE_KEY must be a Stripe TEST key "
                "(pk_test_...).")
        if self._client is None:
            stripe = _stripe_module()
            self._client = stripe.StripeClient(self._secret_key)
        return self._client

    def create_intent(self, amount, currency, metadata) -> dict:
        client = self._stripe()  # key check first: no stripe import without test keys
        stripe = _stripe_module()
        try:
            pi = client.v1.payment_intents.create(params={
                "amount": amount, "currency": currency, "metadata": metadata,
                "automatic_payment_methods": {"enabled": True},
            })
        except stripe.StripeError as exc:  # message only; never the key
            raise PaymentProviderUnavailable(
                f"Stripe could not create the payment: {type(exc).__name__}.") from exc
        return {"id": pi.id, "clientSecret": pi.client_secret}

    def retrieve_intent(self, intent_id) -> dict:
        client = self._stripe()
        stripe = _stripe_module()
        try:
            pi = client.v1.payment_intents.retrieve(intent_id)
        except stripe.InvalidRequestError as exc:
            if getattr(exc, "code", None) == "resource_missing":
                raise UnknownPayment(intent_id) from exc
            raise PaymentProviderUnavailable(
                f"Stripe could not read the payment: {type(exc).__name__}.") from exc
        except stripe.StripeError as exc:
            raise PaymentProviderUnavailable(
                f"Stripe could not read the payment: {type(exc).__name__}.") from exc
        return {"id": pi.id, "status": pi.status, "amount": pi.amount,
                # stripe>=13 objects are not dicts: dict(pi.metadata) raises TypeError
                "currency": pi.currency,
                "metadata": pi.metadata.to_dict() if pi.metadata else {}}


class FakePayments:
    """In memory, no network, same shapes as StripePayments. Tests set the status with
    `set_status`; `fail = True` makes every call raise PaymentProviderUnavailable."""

    publishable_key = "pk_test_fake"

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.intents: dict[str, dict] = {}
        self.fail = False

    def create_intent(self, amount, currency, metadata) -> dict:
        if self.fail:
            raise PaymentProviderUnavailable("FakePayments: provider down (test).")
        with self._lock:
            n = len(self.intents) + 1
            pid = "pi_fake_" + hashlib.sha256(f"fake-{n}".encode()).hexdigest()[:16]
            self.intents[pid] = {"id": pid, "status": "requires_payment_method",
                                 "amount": amount, "currency": currency,
                                 "metadata": dict(metadata)}
            return {"id": pid, "clientSecret": f"{pid}_secret_fake"}

    def retrieve_intent(self, intent_id) -> dict:
        if self.fail:
            raise PaymentProviderUnavailable("FakePayments: provider down (test).")
        with self._lock:
            intent = self.intents.get(intent_id)
            if intent is None:
                raise UnknownPayment(intent_id)
            return {**intent, "metadata": dict(intent["metadata"])}

    def set_status(self, intent_id: str, status: str) -> None:
        self.intents[intent_id]["status"] = status


def make_payments(settings) -> PaymentProvider:
    if settings.payment_mode == "fake":
        log.warning("AL_PAYMENT_MODE=fake: payments are NOT real (tests only).")
        return FakePayments()
    secret = settings.stripe_secret_key.get_secret_value() if settings.stripe_secret_key else ""
    return StripePayments(secret, settings.stripe_publishable_key)


# ---------- the two endpoint flows ----------

def _paid(application: dict) -> dict | None:
    payment = application.get("payment") or {}
    return payment if payment.get("status") == "paid" else None


def start_payment(application: dict, user: CurrentUser, provider: PaymentProvider) -> dict:
    """Create the PaymentIntent. Writes nothing."""
    if _paid(application):
        raise AlreadyPaid(f"Application {application['id']} is already paid.")
    if Status(application["status"]) in NOT_PAYABLE:
        raise PaymentNotAllowed(f"Application {application['id']} is "
                                f"{application['status']}; no fee can be paid.")
    intent = provider.create_intent(FEE_CENTS, CURRENCY, {
        "applicationId": application["id"], "borrowerId": user.uid})
    return {"paymentId": intent["id"], "clientSecret": intent["clientSecret"],
            "publishableKey": provider.publishable_key, "amount": FEE_CENTS,
            "currency": CURRENCY}


def confirm_payment(application: dict, payment_id: str, provider: PaymentProvider,
                    repo: Repository, now: datetime) -> dict:
    """Check the intent WITH STRIPE, then write payments/{id} + application.payment in one
    transaction. Confirming the same payment again returns the stored record."""
    app_id = application["id"]
    try:
        intent = provider.retrieve_intent(payment_id)
    except UnknownPayment:
        raise PaymentNotConfirmed(f"No payment '{payment_id}'.") from None

    if intent["metadata"].get("applicationId") != app_id:
        log.warning("Payment %s does not belong to application %s", payment_id, app_id)
        raise PaymentNotConfirmed(f"Payment '{payment_id}' is not for application {app_id}.")
    if intent["amount"] != FEE_CENTS or intent["currency"] != CURRENCY:
        raise PaymentNotConfirmed(f"Payment '{payment_id}' is not the {FEE_CENTS / 100:.2f} "
                                  f"{CURRENCY.upper()} fee.")
    if intent["status"] != "succeeded":
        raise PaymentNotConfirmed(f"Payment '{payment_id}' has status '{intent['status']}', "
                                  "not 'succeeded'.")

    doc = {"applicationId": app_id, "borrowerId": application["borrowerId"],
           "amount": FEE_CENTS, "currency": CURRENCY, "stripePaymentIntentId": payment_id,
           "status": "succeeded", "createdAt": now}
    try:
        return repo.record_payment(app_id, payment_id, doc, now)
    except AlreadyPaid:
        # Stripe took the money a second time: needs a manual refund in the Stripe dashboard.
        log.warning("Second successful payment %s for application %s, which is already paid "
                    "(%s). Refund it manually in the Stripe dashboard.", payment_id, app_id,
                    (_paid(repo.get_application(app_id) or {}) or {}).get("paymentId"))
        raise
