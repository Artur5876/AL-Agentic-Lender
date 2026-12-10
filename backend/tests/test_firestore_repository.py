"""FirestoreRepository against the Firestore EMULATOR (skipped when it is not running).

Run from firebase/:
  npx firebase emulators:exec --only firestore --project demo-al-group11 \
    "cd ../backend && .venv/bin/python -m pytest -q tests/test_firestore_repository.py"
"""

import os
from datetime import UTC, datetime

import pytest

from app.integrations import run_committee
from app.lifecycle import InvalidTransition

pytestmark = pytest.mark.skipif(not os.environ.get("FIRESTORE_EMULATOR_HOST"),
                                reason="needs the Firestore emulator")


@pytest.fixture
def repo():
    from app.repository import FirestoreRepository
    return FirestoreRepository("demo-al-group11")


def _new_app(repo):
    data = {"borrowerId": "b1", "brokerId": "broker-ciaran", "metrics": None,
            "property": {"county": "Cork", "propertyType": "detached", "askingPrice": 1}}
    return repo.create_application(data, "b1", datetime.now(UTC))


def test_record_deliberation_writes_everything_in_one_transaction(repo):
    app = _new_app(repo)
    result = run_committee(app)
    now = datetime.now(UTC)
    deliberation = {"applicationId": app["id"], "status": "completed", "startedAt": now,
                    "completedAt": now, "finalDecision": result["decision"],
                    "creditMemo": result["creditMemo"], "isStub": True}
    rec = {"decision": result["decision"], "deliberationId": app["id"], "completedAt": now}

    repo.record_deliberation(app["id"], deliberation, result["steps"], rec, now)

    stored = repo.get_application(app["id"])
    assert stored["status"] == "ai_deliberated"
    assert stored["statusHistory"][-1]["role"] == "system"
    assert stored["aiRecommendation"]["decision"] == result["decision"]
    d = repo.get_deliberation(app["id"])
    assert d["finalDecision"] == result["decision"] and d["isStub"] is True
    assert [s["id"] for s in d["steps"]] == ["01-affordability", "02-valuation",
                                             "03-market_research",
                                             "04-underwriting_strategist"]

    # A second run is refused by the state machine and changes nothing.
    with pytest.raises(InvalidTransition):
        repo.record_deliberation(app["id"], {**deliberation, "finalDecision": "decline"},
                                 result["steps"], rec, now)
    assert repo.get_deliberation(app["id"])["finalDecision"] == result["decision"]
    assert len(repo.get_application(app["id"])["statusHistory"]) == 2


def test_record_decision_writes_application_and_decision_doc(repo):
    from app.lifecycle import Actor, Status
    app = _new_app(repo)
    now = datetime.now(UTC)
    repo.change_status(app["id"], Status.AI_DELIBERATED, Actor.SYSTEM, "system", None, now)
    decision = {"outcome": "underwriter_approved", "reason": None, "by": "uw", "at": now}
    note = {"tokenId": 1, "txHash": "0x1", "auditHash": "ab" * 32, "auditTxHash": "0x2",
            "chainStatus": "minted"}
    doc = {"applicationId": app["id"], "brokerId": "broker-ciaran", **decision,
           "auditHash": "ab" * 32, "auditTxHash": "0x2"}

    repo.record_decision(app["id"], Status.UNDERWRITER_APPROVED, Actor.UNDERWRITER, "uw",
                         None, now, decision, doc, note)

    stored = repo.get_application(app["id"])
    assert stored["status"] == "underwriter_approved"
    assert stored["loanNote"] == note and stored["decision"]["outcome"] == "underwriter_approved"
    (d,) = repo.list_decisions(app["id"])
    assert d["auditHash"] == "ab" * 32 and d["brokerId"] == "broker-ciaran"

    # Firestore keeps microseconds, so the audit hash can be recomputed from stored data.
    from app.audit import canonical_json
    assert canonical_json(stored["decision"]) == canonical_json(decision)

    with pytest.raises(InvalidTransition):  # second approval refused, nothing added
        repo.record_decision(app["id"], Status.UNDERWRITER_APPROVED, Actor.UNDERWRITER, "uw",
                             None, now, decision, doc, note)
    assert len(repo.list_decisions(app["id"])) == 1


def test_assign_broker_updates_application_and_decision_copies(repo):
    """US-304: one transaction (with a query) updates brokerId on the app and its decisions."""
    from app.lifecycle import Actor, Status
    from app.repository import NotFound
    app = _new_app(repo)
    now = datetime.now(UTC)
    repo.change_status(app["id"], Status.AI_DELIBERATED, Actor.SYSTEM, "system", None, now)
    decision = {"outcome": "declined", "reason": "LTV", "by": "uw", "at": now}
    repo.record_decision(app["id"], Status.DECLINED, Actor.UNDERWRITER, "uw", "LTV", now,
                         decision, {"applicationId": app["id"], "brokerId": "broker-ciaran",
                                    **decision}, None)
    repo._db.document("users/broker-orla").set({"uid": "broker-orla", "role": "broker"})

    out = repo.assign_broker(app["id"], "broker-orla", now)

    assert out["brokerId"] == "broker-orla" and out["status"] == "declined"
    assert repo.get_application(app["id"])["brokerId"] == "broker-orla"
    assert [d["brokerId"] for d in repo.list_decisions(app["id"])] == ["broker-orla"]
    assert repo.get_user("broker-orla")["role"] == "broker"
    assert repo.get_user("nobody") is None
    with pytest.raises(NotFound):
        repo.assign_broker("AL-2026-9999", "broker-orla", now)


def test_audit_check_matches_after_firestore_round_trip(repo):
    """US-332: approve through the API with FirestoreRepository, read everything back from
    the emulator, and the recomputed hash still equals the one stored at approval (catches
    timestamp-precision or float/int changes on the way through Firestore)."""
    from fastapi.testclient import TestClient
    from test_mint_on_approval import APPLICATION, BORROWER, UNDERWRITER

    from app.audit import audit_hash
    from app.chain import FakeChain
    from app.config import Settings
    from app.decisions import build_audit_record
    from app.main import create_app

    settings = Settings(repository="firestore", auth_mode="dev",
                        default_broker_uid="broker-ciaran", borrower_ref_salt="test-salt")
    client = TestClient(create_app(settings, repo, chain=FakeChain()))
    app_id = client.post("/applications", json=APPLICATION, headers=BORROWER).json()["id"]
    r = client.post(f"/applications/{app_id}/status", json={"to": "underwriter_approved"},
                    headers=UNDERWRITER)
    assert r.status_code == 200, r.text

    stored = repo.get_application(app_id)  # fresh read from the emulator
    memo = repo.get_deliberation(app_id)["creditMemo"]
    assert audit_hash(build_audit_record(stored, stored["decision"], memo)) == \
        stored["loanNote"]["auditHash"]

    body = client.get(f"/applications/{app_id}/audit-check", headers=UNDERWRITER).json()
    assert body["matches"] is True
    assert body["recomputedHash"] == body["storedHash"] == stored["loanNote"]["auditHash"]


def test_record_chain_status_updates_only_the_chain_fields(repo):
    """US-323: status + history + loanNote.chainStatus/chainStatusTxHash in one transaction;
    the other loanNote fields are kept (dotted-path update)."""
    from app.lifecycle import Actor, Status
    app = _new_app(repo)
    now = datetime.now(UTC)
    repo.change_status(app["id"], Status.AI_DELIBERATED, Actor.SYSTEM, "system", None, now)
    decision = {"outcome": "underwriter_approved", "reason": None, "by": "uw", "at": now}
    note = {"tokenId": 7, "txHash": "0x1", "auditHash": "ab" * 32, "auditTxHash": "0x2",
            "chainStatus": "minted", "aprBps": 365}
    repo.record_decision(app["id"], Status.UNDERWRITER_APPROVED, Actor.UNDERWRITER, "uw", None,
                         now, decision, {"applicationId": app["id"], **decision}, note)

    repo.record_chain_status(app["id"], Status.FUNDED, Actor.UNDERWRITER, "uw", None, now,
                             "funded", "0x3")

    stored = repo.get_application(app["id"])
    assert stored["status"] == "funded"
    assert stored["loanNote"] == {**note, "chainStatus": "funded", "chainStatusTxHash": "0x3"}
    with pytest.raises(InvalidTransition):  # funded -> funded refused, nothing written
        repo.record_chain_status(app["id"], Status.FUNDED, Actor.UNDERWRITER, "uw", None, now,
                                 "funded", "0x4")
    assert repo.get_application(app["id"])["loanNote"]["chainStatusTxHash"] == "0x3"


def test_record_payment_one_transaction_idempotent_and_single(repo):
    """US-151: payments/{id} + applications/{id}.payment together; the same payment again
    writes nothing; a different payment on a paid application is refused."""
    from app.payments import AlreadyPaid
    app = _new_app(repo)
    now = datetime.now(UTC)
    doc = {"applicationId": app["id"], "borrowerId": "b1", "amount": 9500, "currency": "eur",
           "stripePaymentIntentId": "pi_emu_1", "status": "succeeded", "createdAt": now}

    out = repo.record_payment(app["id"], "pi_emu_1", doc, now)

    assert out["id"] == "pi_emu_1"
    stored = repo.get_payment("pi_emu_1")
    assert {k: stored[k] for k in doc if k != "createdAt"} == \
        {k: doc[k] for k in doc if k != "createdAt"}
    app_doc = repo.get_application(app["id"])
    assert app_doc["payment"] == {"status": "paid", "paymentId": "pi_emu_1"}
    assert app_doc["status"] == "applied"  # paying never changes the status

    again = repo.record_payment(app["id"], "pi_emu_1", {**doc, "amount": 1}, datetime.now(UTC))
    assert again["amount"] == 9500  # stored record returned, nothing overwritten
    with pytest.raises(AlreadyPaid):
        repo.record_payment(app["id"], "pi_emu_2", {**doc, "stripePaymentIntentId": "pi_emu_2"},
                            now)
    assert repo.get_payment("pi_emu_2") is None


def test_claim_for_mint_in_a_transaction(repo):
    """KI-12 (D8): one claim at a time; stale claims are taken over; release and
    record_decision clear it; a decline is refused while a claim is active."""
    import threading
    from datetime import timedelta

    from app.lifecycle import Actor, DecisionInProgress, Status
    app = _new_app(repo)
    now = datetime.now(UTC)
    with pytest.raises(InvalidTransition):  # 'applied' cannot be approved yet
        repo.claim_for_mint(app["id"], "uw-rachel", now)
    repo.change_status(app["id"], Status.AI_DELIBERATED, Actor.SYSTEM, "system", None, now)

    # Two claims at the same moment from two threads: exactly one wins.
    barrier, outcomes = threading.Barrier(2), []

    def claim(uid):
        barrier.wait()
        try:
            repo.claim_for_mint(app["id"], uid, now)
            outcomes.append("ok")
        except DecisionInProgress:
            outcomes.append("409")

    threads = [threading.Thread(target=claim, args=(u,)) for u in ("uw-rachel", "uw-sean")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)
    assert sorted(outcomes) == ["409", "ok"]
    winner = repo.get_application(app["id"])["mintClaim"]["by"]

    with pytest.raises(DecisionInProgress):  # decline refused while the claim is active
        repo.record_decision(app["id"], Status.DECLINED, Actor.UNDERWRITER, "uw-x", "LTV",
                             now, {"outcome": "declined"}, {"applicationId": app["id"]}, None)

    repo.release_mint_claim(app["id"], "someone-else")  # not theirs: kept
    assert repo.get_application(app["id"])["mintClaim"]["by"] == winner
    repo.release_mint_claim(app["id"], winner)
    assert repo.get_application(app["id"])["mintClaim"] is None

    # A claim older than 5 minutes is taken over.
    repo.claim_for_mint(app["id"], "uw-crashed", now - timedelta(minutes=6))
    repo.claim_for_mint(app["id"], "uw-rachel", now)
    assert repo.get_application(app["id"])["mintClaim"]["by"] == "uw-rachel"

    # record_decision clears the claim in its transaction.
    decision = {"outcome": "underwriter_approved", "reason": None, "by": "uw-rachel", "at": now}
    repo.record_decision(app["id"], Status.UNDERWRITER_APPROVED, Actor.UNDERWRITER,
                         "uw-rachel", None, now, decision, {"applicationId": app["id"]},
                         {"tokenId": 1})
    stored = repo.get_application(app["id"])
    assert stored["status"] == "underwriter_approved" and stored["mintClaim"] is None
