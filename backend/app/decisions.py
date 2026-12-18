"""Underwriter decisions (US-251/252 backend side) and minting on approval (US-321, US-331).
US-501: the mint passes the base APR and the property's BER; the contract applies the green
discount and the final rate (from the LoanMinted event) is stored in loanNote.aprBps.

Order for an approval (target underwriter_approved):
 1. check the state machine first (nothing touches the chain if the move is not allowed),
    and that an approval above the LTV limit has a reason (US-252, KI-42), then take the
    mint claim (KI-12, D8: repo.claim_for_mint, one transaction). A second
    decision while the claim is active gets DecisionInProgress (409 decision_in_progress),
    so two approvals at the same moment cannot both mint,
 2. build the audit record and hash it (backend/app/audit.py),
 3. mint the loan note, 4. record the audit hash on-chain,
 5. THEN, in one repository transaction: status change + application.decision +
    application.loanNote + decisions/{id}.
A chain failure raises MintFailed ("mint_failed"); the status is not changed and the claim
is released, so Approve can be clicked again (KI-31). record_decision clears the claim.
Conditional approval and decline do steps 1 and 5 only (no chain).
"""

from __future__ import annotations

import logging
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from .audit import audit_hash
from .auth import CurrentUser
from .chain import ChainClient, ChainError, borrower_ref
from .config import Settings
from .green import ber_index
from .lifecycle import Status, check_ltv_override, check_transition
from .repository import Repository

log = logging.getLogger("al.decisions")

UNDERWRITER_DECISIONS = frozenset(
    {Status.UNDERWRITER_APPROVED, Status.CONDITIONALLY_APPROVED, Status.DECLINED})


class MintFailed(Exception):
    """Loan note could not be minted or its audit hash not recorded. Status unchanged."""

    code = "mint_failed"


def principal_cents(loan_amount: float) -> int:
    """Euro amount -> integer cents for the contract (Decimal, so 0.1 + 0.2 issues cannot occur).
    A unit conversion done by backend code, not a lending calculation."""
    return int((Decimal(str(loan_amount)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


AUDIT_VERSION = 2


def build_audit_record(application: dict, decision: dict, credit_memo: str | None) -> dict:
    """The record whose SHA-256 goes on-chain. Everything in it is also stored in Firestore
    (application + deliberation), so the hash can be recomputed later and compared.

    Version 2 (D7, supervisor feedback F3): also covers who borrows and what was applied for
    (borrower, buyer type, the whole financials and property maps), so a change to the loan
    amount, income, asking price or borrower after approval breaks the hash. Fields that
    legitimately change after approval stay out: status, statusHistory, loanNote, payment,
    brokerId, riskTier, aiRecommendation, greenIncentive, updatedAt.
    No v1 compatibility: loan notes minted with the v1 record no longer match.
    """
    return {
        "auditVersion": AUDIT_VERSION,
        "applicationId": application["id"],
        "borrowerId": application.get("borrowerId"),
        "borrowerName": application.get("borrowerName"),
        "buyerType": application.get("buyerType"),
        "financials": application.get("financials"),
        "property": application.get("property"),
        "decision": decision,
        "creditMemo": credit_memo,
        "valuation": application.get("valuation"),
        "metrics": application.get("metrics"),
    }


def _release_claim(repo: Repository, app_id: str, uid: str) -> None:
    """Best effort after a failed mint. If it fails too, the claim expires on its own after
    MINT_CLAIM_TTL (5 minutes)."""
    try:
        repo.release_mint_claim(app_id, uid)
    except Exception:
        log.exception("Could not release the mint claim on application %s; it expires "
                      "after 5 minutes", app_id)


def apply_decision(application: dict, target: Status, user: CurrentUser, reason: str | None,
                   now: datetime, repo: Repository, chain: ChainClient,
                   settings: Settings) -> dict:
    app_id = application["id"]
    check_transition(Status(application["status"]), target, user.role, reason)
    check_ltv_override(target, application.get("metrics"), reason)

    cleaned = reason.strip() if reason and reason.strip() else None
    decision = {"outcome": target.value, "reason": cleaned, "by": user.uid, "at": now}
    loan_note = None
    hash_hex = audit_tx = None

    if target == Status.UNDERWRITER_APPROVED:
        # KI-12: claim first; raises DecisionInProgress / a TransitionError if we lost.
        repo.claim_for_mint(app_id, user.uid, now)
        deliberation = repo.get_deliberation(app_id)
        record = build_audit_record(application, decision,
                                    deliberation.get("creditMemo") if deliberation else None)
        hash_hex = audit_hash(record)
        salt = settings.borrower_ref_salt.get_secret_value() if settings.borrower_ref_salt else ""
        fin = application["financials"]
        try:
            # US-501: base rate + BER; the contract applies the green discount itself.
            minted = chain.mint_loan(principal_cents(fin["loanAmount"]), settings.default_apr_bps,
                                     int(fin["termYears"]),
                                     borrower_ref(application["borrowerId"], salt),
                                     ber_index(application["property"]["ber"]))
        except ChainError as exc:
            log.error("Mint failed for application %s: %s", app_id, exc)
            _release_claim(repo, app_id, user.uid)
            raise MintFailed(f"The loan note could not be minted: {exc}") from exc
        try:
            audit_tx = chain.record_audit(minted["tokenId"], hash_hex)["txHash"]
        except ChainError as exc:
            # KNOWN ISSUE: the token exists on-chain without an audit hash and without a
            # Firestore record. Logged for manual follow-up; not repaired automatically.
            log.error("Audit hash NOT recorded for application %s: token %s (tx %s) is "
                      "orphaned on-chain: %s", app_id, minted["tokenId"], minted["txHash"], exc)
            _release_claim(repo, app_id, user.uid)
            raise MintFailed(f"The audit hash could not be recorded: {exc}") from exc
        loan_note = {"tokenId": minted["tokenId"], "txHash": minted["txHash"],
                     "auditHash": hash_hex, "auditTxHash": audit_tx, "chainStatus": "minted",
                     # US-501: final rate read from the LoanMinted event, and its parts.
                     "aprBps": minted["aprBps"], "baseAprBps": settings.default_apr_bps,
                     "greenDiscountBps": settings.default_apr_bps - minted["aprBps"]}

    decision_doc = {"applicationId": app_id, "brokerId": application.get("brokerId"),
                    **decision, "auditHash": hash_hex, "auditTxHash": audit_tx}
    try:
        return repo.record_decision(app_id, target, user.role, user.uid, reason, now,
                                    decision, decision_doc, loan_note)
    except Exception:
        if loan_note:
            # KNOWN ISSUE: minted + audited on-chain, but Firestore was not updated
            # (e.g. Firestore down, or another underwriter changed the status meanwhile).
            log.critical("Loan note minted for application %s but the Firestore write "
                         "failed: tokenId=%s txHash=%s auditHash=%s auditTxHash=%s",
                         app_id, loan_note["tokenId"], loan_note["txHash"], hash_hex, audit_tx)
        raise
