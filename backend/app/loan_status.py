"""The loan note's on-chain status follows the application (US-323).

POST /applications/{id}/status with to = funded or closed, in this order:
 1. check the state machine (nothing touches the chain if the move is not allowed),
 2. require loanNote.tokenId (else NoLoanNote, 409 "no_loan_note"),
 3. LoanNote.setStatus on-chain (forward only: minted -> funded -> closed),
 4. THEN one repository transaction: status + history + loanNote.chainStatus +
    loanNote.chainStatusTxHash.
A chain failure raises ChainStatusFailed (502 "chain_failed"); the status is not changed.
Same "chain first, then one transaction" pattern as decisions.py.
"""

from __future__ import annotations

import logging
from datetime import datetime

from .auth import CurrentUser
from .chain import ChainClient, ChainError
from .lifecycle import Status, check_transition
from .repository import Repository

log = logging.getLogger("al.loan_status")

CHAIN_FOLLOWS = {Status.FUNDED: "funded", Status.CLOSED: "closed"}


class NoLoanNote(Exception):
    """The application has no minted loan note, so the chain cannot follow it."""

    code = "no_loan_note"


class ChainStatusFailed(Exception):
    """setStatus on-chain failed. Status unchanged."""

    code = "chain_failed"


def apply_loan_status(application: dict, target: Status, user: CurrentUser, reason: str | None,
                      now: datetime, repo: Repository, chain: ChainClient) -> dict:
    app_id = application["id"]
    check_transition(Status(application["status"]), target, user.role, reason)

    token_id = (application.get("loanNote") or {}).get("tokenId")
    if token_id is None:
        raise NoLoanNote(f"Application {app_id} has no loan note on-chain, so it cannot be "
                         f"marked {target.value}.")

    chain_status = CHAIN_FOLLOWS[target]
    try:
        tx_hash = chain.set_loan_status(int(token_id), chain_status)["txHash"]
    except ChainError as exc:
        log.error("setStatus(%s) failed for application %s, token %s: %s",
                  chain_status, app_id, token_id, exc)
        raise ChainStatusFailed(f"The loan note status could not be updated: {exc}") from exc

    try:
        return repo.record_chain_status(app_id, target, user.role, user.uid, reason, now,
                                        chain_status, tx_hash)
    except Exception:
        # KNOWN ISSUE (same as approval): the chain moved but Firestore was not updated.
        log.critical("Loan note status changed on-chain for application %s but the Firestore "
                     "write failed: tokenId=%s chainStatus=%s txHash=%s",
                     app_id, token_id, chain_status, tx_hash)
        raise
