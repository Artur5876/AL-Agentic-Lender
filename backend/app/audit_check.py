"""Check a stored decision against the chain (US-332).

Rebuilds the audit record from what Firestore holds now (application + decision +
deliberation creditMemo), hashes it with the unchanged US-331 code, and compares it with
the hash stored on-chain by LoanNote.getAuditHash(tokenId). Writes nothing.

If anyone edits the stored decision, metrics, valuation, credit memo, borrower, buyer type,
financials or property after approval, the recomputed hash no longer matches the on-chain
one (audit record v2, see decisions.build_audit_record).
"""

from __future__ import annotations

from datetime import datetime

from .audit import audit_hash
from .chain import ChainClient, ChainError
from .decisions import build_audit_record
from .repository import Repository


class NotMinted(Exception):
    """The application has no loan note, so there is nothing on-chain to compare with."""

    code = "not_minted"


class ChainUnavailable(Exception):
    """The on-chain hash could not be read."""

    code = "chain_unavailable"


def check_audit(application: dict, repo: Repository, chain: ChainClient,
                now: datetime) -> dict:
    note = application.get("loanNote") or {}
    token_id = note.get("tokenId")
    if token_id is None:
        raise NotMinted(f"Application {application['id']} has no loan note yet.")

    deliberation = repo.get_deliberation(application["id"])
    # A loan note only exists after approval, which always stores the decision with it.
    record = build_audit_record(application, application["decision"],
                                deliberation.get("creditMemo") if deliberation else None)
    recomputed = audit_hash(record)
    try:
        on_chain = chain.get_audit_hash(int(token_id))
        on_chain_status = chain.get_loan_status(int(token_id))  # US-323
    except ChainError as exc:
        raise ChainUnavailable(f"The on-chain audit hash could not be read: {exc}") from exc

    return {
        "applicationId": application["id"],
        "tokenId": int(token_id),
        "recomputedHash": recomputed,
        "storedHash": note.get("auditHash"),
        "onChainHash": on_chain,
        "matches": recomputed == on_chain,
        "chainStatus": note.get("chainStatus"),
        "onChainStatus": on_chain_status,
        "checkedAt": now,
    }
