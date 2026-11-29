"""Request and response shapes for the API (US-311).

Python code uses snake_case; JSON and Firestore use camelCase (see docs/data-model.md).
Pydantic converts between them and rejects invalid input with a 422 error.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from .lifecycle import Status

County = Literal[
    "Carlow", "Cavan", "Clare", "Cork", "Donegal", "Dublin", "Galway", "Kerry",
    "Kildare", "Kilkenny", "Laois", "Leitrim", "Limerick", "Longford", "Louth",
    "Mayo", "Meath", "Monaghan", "Offaly", "Roscommon", "Sligo", "Tipperary",
    "Waterford", "Westmeath", "Wexford", "Wicklow",
]
Ber = Literal[
    "A1", "A2", "A3", "B1", "B2", "B3", "C1", "C2", "C3", "D1", "D2", "E1", "E2", "F", "G",
]
PropertyType = Literal["apartment", "terraced", "semi_detached", "detached", "bungalow"]
BuyerType = Literal["first_time", "subsequent"]


class ApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel, populate_by_name=True, extra="forbid"
    )


# ---------- valuations (US-121 / US-403) ----------

class PropertySpec(ApiModel):
    county: County
    floor_area_m2: float = Field(gt=0, le=2000)
    bedrooms: int = Field(ge=0, le=10)
    property_type: PropertyType
    ber: Ber


class ValuationOut(ApiModel):
    valuation_id: str
    estimate: float
    low: float
    high: float
    model_version: str
    is_stub: bool = Field(
        description="True while the ML model (US-402/403) is not connected; numbers are fake."
    )


# ---------- applications (US-112) ----------

class Financials(ApiModel):
    gross_annual_income: float = Field(ge=0)
    monthly_debts: float = Field(ge=0)
    deposit: float = Field(ge=0)
    loan_amount: float = Field(gt=0)
    term_years: int = Field(ge=5, le=35)


class PropertyWithPrice(PropertySpec):
    asking_price: float = Field(gt=0)


class ApplicationCreate(ApiModel):
    buyer_type: BuyerType
    financials: Financials
    property: PropertyWithPrice
    valuation_id: str | None = None
    broker_id: str | None = Field(
        default=None, min_length=1, max_length=128,
        description="Optional (US-304): UID of a user with role broker. Omitted = the default "
                    "broker from config (AL_DEFAULT_BROKER_UID), or null.")


class BrokerAssignment(ApiModel):
    """Body of POST /applications/{id}/broker (US-304, underwriter only)."""

    broker_id: str = Field(min_length=1, max_length=128,
                           description="UID of a user with role broker.")


# ---------- borrowing estimate (US-111) ----------

class AffordabilityRequest(ApiModel):
    buyer_type: BuyerType
    gross_annual_income: float = Field(ge=0)
    monthly_debts: float = Field(ge=0)
    deposit: float = Field(ge=0)
    term_years: int = Field(ge=5, le=35)


class AffordabilityOut(ApiModel):
    max_loan: float = Field(description="Indicative maximum loan in euro (calc module).")
    limited_by: Literal["lti", "deposit"] = Field(
        description="Which rule caps the loan: income multiple (lti) or minimum deposit.")
    lti: float | None = Field(description="maxLoan / income. Null when income is 0.")
    ltv: float | None = Field(
        description="maxLoan / (maxLoan + deposit). Null when both are 0.")
    monthly_repayment: float = Field(description="For maxLoan over termYears at the base APR.")
    dti: float | None = Field(
        description="(monthlyDebts + monthlyRepayment) / monthly income. Null when income is 0.")
    indicative_only: Literal[True] = Field(
        default=True, description="Always true: an estimate, not an offer. Nothing is saved.")


class AuditCheckOut(ApiModel):
    """GET /applications/{id}/audit-check (US-332). Read-only; writes nothing."""

    application_id: str
    token_id: int = Field(description="LoanNote token ID from application.loanNote.")
    recomputed_hash: str = Field(
        description="SHA-256 (64 hex) of the audit record rebuilt from Firestore now.")
    stored_hash: str | None = Field(description="loanNote.auditHash saved at approval.")
    on_chain_hash: str = Field(description="LoanNote.getAuditHash(tokenId), 64 hex, no 0x.")
    matches: bool = Field(description="recomputedHash == onChainHash.")
    chain_status: str | None = Field(
        default=None, description="loanNote.chainStatus in Firestore (US-323).")
    on_chain_status: str = Field(
        description="LoanNote status read from the chain: minted, funded or closed (US-323).")
    checked_at: datetime


class StressResultOut(ApiModel):
    shock_bps: int
    monthly_repayment: float
    dti: float | None = Field(description="None when gross annual income is 0.")
    breach: bool = Field(description="dti above dtiLimit (calc module check). "
                                     "False when dti is None.")


class StressApplicationOut(ApiModel):
    application_id: str
    status: Status
    results: list[StressResultOut]


class StressScenarioOut(ApiModel):
    shock_bps: int
    breaches: int
    dti_unavailable: int = Field(description="Applications with dti None (income 0).")
    average_dti: float | None = Field(
        description="Mean dti, skipping None; None when no application has a dti.")
    average_monthly_repayment: float | None = Field(
        description="Mean monthlyRepayment over all applications; None when there are none.")


class StressTestOut(ApiModel):
    """POST /stress-test (US-241). Read-only; writes nothing."""

    dti_limit: float = Field(description="max_dti from the calculation module.")
    checked_at: datetime
    application_count: int
    scenarios: list[StressScenarioOut]
    applications: list[StressApplicationOut]


class StatusChange(ApiModel):
    to: Status
    reason: str | None = Field(default=None, max_length=1000)


class HistoryOut(ApiModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)
    status: Status
    at: datetime
    by: str
    role: str
    reason: str | None = None


class ApplicationOut(ApiModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="ignore")

    id: str
    reference: str
    borrower_id: str
    borrower_name: str
    broker_id: str | None
    status: Status
    status_label: str
    status_history: list[HistoryOut]
    buyer_type: BuyerType
    financials: Financials
    property: PropertyWithPrice
    valuation: dict | None = None
    metrics: dict | None = None
    risk_tier: str | None = None
    ai_recommendation: dict | None = Field(
        default=None, description="Set by the AI committee (US-313): decision, deliberationId,"
                                  " completedAt. Null while status is 'applied'.")
    decision: dict | None = Field(
        default=None, description="Latest underwriter decision: outcome, reason, by, at.")
    green_incentive: dict | None = Field(
        default=None, description="US-501/502, set at submission: qualifies, ber, discountBps,"
                                  " baseAprBps, aprBps (preview; the contract applies it).")
    payment: dict | None = Field(
        default=None, description="US-151, set after a confirmed Stripe payment: status "
                                  "('paid'), paymentId.")
    loan_note: dict | None = Field(
        default=None, description="Set on approval: tokenId, txHash, auditHash, auditTxHash,"
                                  " chainStatus ('minted'), aprBps (final), baseAprBps,"
                                  " greenDiscountBps.")
    created_at: datetime
    updated_at: datetime


class ErrorBody(ApiModel):
    code: str
    message: str
    details: list | dict | None = None


class ErrorResponse(ApiModel):
    error: ErrorBody


# ---------- fast-track appraisal fee (US-151) ----------

class PaymentStartOut(ApiModel):
    """POST /applications/{id}/payments. Open Stripe PaymentSheet with clientSecret +
    publishableKey. Nothing is stored yet."""

    payment_id: str = Field(description="Stripe PaymentIntent ID (pi_...).")
    client_secret: str
    publishable_key: str
    amount: int = Field(description="In cents: 9500 = EUR 95.00.")
    currency: Literal["eur"]


class PaymentOut(ApiModel):
    """POST /applications/{id}/payments/{paymentId}/confirm: the stored payments/{paymentId}."""

    payment_id: str
    application_id: str
    borrower_id: str
    amount: int
    currency: Literal["eur"]
    stripe_payment_intent_id: str
    status: Literal["succeeded"]
    created_at: datetime
