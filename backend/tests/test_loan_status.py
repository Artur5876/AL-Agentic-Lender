"""US-323: funded / closed move the loan note on-chain first, then Firestore in one step.

FakeChain has the contract's forward-only rule (minted -> funded -> closed)."""

import logging

import pytest
from test_mint_on_approval import BORROWER, UNDERWRITER, decide, make, submitted

from app.chain import FakeChain
from app.lifecycle import Actor, Status
from app.repository import InMemoryRepository


def approved(chain=None, repo=None):
    client, repo, chain = make(chain=chain, repo=repo)
    app_id = submitted(client)
    assert decide(client, app_id, "underwriter_approved").status_code == 200
    return client, repo, chain, app_id


def test_funded_then_closed_updates_chain_and_chain_status():
    client, repo, chain, app_id = approved()
    token = repo.get_application(app_id)["loanNote"]["tokenId"]

    r = decide(client, app_id, "funded")
    assert r.status_code == 200 and r.json()["status"] == "funded"
    note = r.json()["loanNote"]
    assert note["chainStatus"] == "funded" and note["chainStatusTxHash"].startswith("0x")
    assert chain.get_loan_status(token) == "funded"
    funded_tx = note["chainStatusTxHash"]

    r = decide(client, app_id, "closed")
    assert r.status_code == 200 and r.json()["status"] == "closed"
    note = r.json()["loanNote"]
    assert note["chainStatus"] == "closed" and note["chainStatusTxHash"] != funded_tx
    assert chain.get_loan_status(token) == "closed"

    stored = repo.get_application(app_id)
    assert stored["loanNote"]["chainStatus"] == "closed"
    # The other loan-note fields (read by mobile and web) are kept.
    assert {"tokenId", "txHash", "auditHash", "auditTxHash", "aprBps"} <= set(stored["loanNote"])
    assert [h["status"] for h in stored["statusHistory"]][-2:] == ["funded", "closed"]


def test_status_change_does_not_break_the_audit_check():
    client, _, _, app_id = approved()
    decide(client, app_id, "funded")
    body = client.get(f"/applications/{app_id}/audit-check", headers=UNDERWRITER).json()
    assert body["matches"] is True
    assert body["chainStatus"] == body["onChainStatus"] == "funded"


@pytest.mark.parametrize("target", ["funded", "closed"])
def test_chain_failure_leaves_status_and_chain_status_unchanged(target, caplog):
    client, repo, chain, app_id = approved(chain=FakeChain())
    if target == "closed":
        decide(client, app_id, "funded")
    before = repo.get_application(app_id)
    chain.fail_on = "status"
    with caplog.at_level(logging.ERROR, logger="al.loan_status"):
        r = decide(client, app_id, target)
    assert r.status_code == 502 and r.json()["error"]["code"] == "chain_failed"
    after = repo.get_application(app_id)
    assert after["status"] == before["status"]
    assert after["loanNote"]["chainStatus"] == before["loanNote"]["chainStatus"]
    assert len(after["statusHistory"]) == len(before["statusHistory"])
    assert any(app_id in rec.getMessage() for rec in caplog.records)


def test_no_loan_note_is_409_and_chain_untouched():
    """An approved application without a loan note (e.g. old data) cannot be funded."""
    from datetime import UTC, datetime
    client, repo, chain = make()
    app_id = submitted(client)
    now = datetime.now(UTC)
    decision = {"outcome": "underwriter_approved", "reason": None, "by": "uw", "at": now}
    repo.record_decision(app_id, Status.UNDERWRITER_APPROVED, Actor.UNDERWRITER, "uw", None,
                         now, decision, {"applicationId": app_id, **decision}, None)
    r = decide(client, app_id, "funded")
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_loan_note"
    assert repo.get_application(app_id)["status"] == "underwriter_approved"
    assert chain.loans == {}


def test_refused_moves_never_touch_the_chain():
    client, repo, chain, app_id = approved()
    token = repo.get_application(app_id)["loanNote"]["tokenId"]
    assert decide(client, app_id, "closed").status_code == 409        # skips funded
    assert decide(client, app_id, "funded", headers=BORROWER).status_code == 403
    assert chain.get_loan_status(token) == "minted"
    decide(client, app_id, "funded")
    assert decide(client, app_id, "funded").status_code == 409        # repeated
    assert chain.get_loan_status(token) == "funded"


class FirestoreDown(InMemoryRepository):
    def record_chain_status(self, *args, **kwargs):
        raise RuntimeError("Firestore unavailable")


def test_firestore_failure_after_chain_is_logged(caplog):
    """KNOWN ISSUE (logged, not solved): the chain moved, Firestore did not."""
    client, repo, chain = make(repo=FirestoreDown(), raise_errors=False)
    app_id = submitted(client)
    decide(client, app_id, "underwriter_approved")
    with caplog.at_level(logging.CRITICAL, logger="al.loan_status"):
        r = decide(client, app_id, "funded")
    assert r.status_code == 500
    assert repo.get_application(app_id)["status"] == "underwriter_approved"
    assert chain.get_loan_status(1) == "funded"
    msg = " ".join(rec.getMessage() for rec in caplog.records)
    assert app_id in msg and "tokenId=1" in msg
