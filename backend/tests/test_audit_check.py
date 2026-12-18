"""GET /applications/{id}/audit-check (US-332): recompute the audit hash and compare it
with the chain. Uses FakeChain and the in-memory repository; the Firestore round trip is
in test_firestore_repository.py."""

import copy

import pytest
from test_mint_on_approval import BORROWER, BROKER, UNDERWRITER, decide, make, submitted

from app.chain import ChainError, FakeChain

OTHER_BROKER = {"Authorization": "Bearer dev:broker-orla:broker"}


def approved(chain=None):
    client, repo, chain = make(chain=chain)
    app_id = submitted(client)
    assert decide(client, app_id, "underwriter_approved").status_code == 200
    return client, repo, chain, app_id


def check(client, app_id, headers=UNDERWRITER):
    return client.get(f"/applications/{app_id}/audit-check", headers=headers)


def test_untouched_application_matches():
    client, repo, chain, app_id = approved()
    r = check(client, app_id)
    assert r.status_code == 200
    body = r.json()
    note = repo.get_application(app_id)["loanNote"]
    assert body["applicationId"] == app_id and body["tokenId"] == note["tokenId"]
    assert body["matches"] is True
    assert body["recomputedHash"] == body["storedHash"] == body["onChainHash"] == note["auditHash"]
    assert len(body["onChainHash"]) == 64 and body["checkedAt"]


def test_assigned_broker_can_check():
    client, _, _, app_id = approved()
    r = check(client, app_id, BROKER)
    assert r.status_code == 200 and r.json()["matches"] is True


def test_changed_metrics_no_longer_match():
    client, repo, _, app_id = approved()
    repo._apps[app_id]["metrics"]["ltv"] = 0.5  # someone edits the stored metrics
    body = check(client, app_id).json()
    assert body["matches"] is False
    assert body["recomputedHash"] != body["onChainHash"]
    assert body["storedHash"] == body["onChainHash"]  # what was approved is still on-chain


def test_changed_credit_memo_no_longer_matches():
    client, repo, _, app_id = approved()
    repo._deliberations[app_id]["doc"]["creditMemo"] += " (edited)"
    assert check(client, app_id).json()["matches"] is False


# ---------- audit record v2 (D7, supervisor feedback F3) ----------

def _set(doc, path, value):
    *parents, leaf = path.split(".")
    for key in parents:
        doc = doc[key]
    doc[leaf] = value


@pytest.mark.parametrize("path,value", [
    ("financials.loanAmount", 400000),
    ("financials.grossAnnualIncome", 150000),
    ("financials.monthlyDebts", 0),
    ("financials.deposit", 10000),
    ("financials.termYears", 35),
    ("property.askingPrice", 450000),
    ("property.ber", "A1"),
    ("borrowerId", "borrower-someone-else"),
    ("borrowerName", "Someone Else"),
    ("buyerType", "subsequent"),
])
def test_change_after_approval_no_longer_matches(path, value):
    client, repo, _, app_id = approved()
    _set(repo._apps[app_id], path, value)  # someone edits the stored application
    body = check(client, app_id).json()
    assert body["matches"] is False
    assert body["recomputedHash"] != body["onChainHash"]
    assert body["storedHash"] == body["onChainHash"]


def test_record_is_version_2():
    client, repo, _, app_id = approved()
    from app.decisions import build_audit_record
    stored = repo.get_application(app_id)
    record = build_audit_record(stored, stored["decision"], None)
    assert record["auditVersion"] == 2
    assert record["financials"] == stored["financials"]
    assert record["property"] == stored["property"]


def test_funded_then_closed_still_matches():
    """Status, statusHistory and loanNote.chainStatus change after approval; they are not in
    the record, so the hash still matches."""
    client, repo, _, app_id = approved()
    for to in ("funded", "closed"):
        assert decide(client, app_id, to).status_code == 200
        body = check(client, app_id).json()
        assert body["matches"] is True and body["onChainStatus"] == to
    assert repo.get_application(app_id)["status"] == "closed"


def test_check_writes_nothing():
    client, repo, chain, app_id = approved()
    before_app, before_audits = copy.deepcopy(repo.get_application(app_id)), dict(chain.audits)
    before_decisions = repo.list_decisions(app_id)
    assert check(client, app_id).status_code == 200
    assert repo.get_application(app_id) == before_app
    assert chain.audits == before_audits and repo.list_decisions(app_id) == before_decisions


@pytest.mark.parametrize("to,reason", [(None, None), ("declined", "LTV too high")])
def test_no_loan_note_is_409(to, reason):
    client, _, _ = make()
    app_id = submitted(client)
    if to:
        decide(client, app_id, to, reason)
    r = check(client, app_id)
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_minted"


class ChainDown(FakeChain):
    def get_audit_hash(self, token_id):
        raise ChainError("connection refused")


def test_chain_error_is_502():
    client, _, _, app_id = approved(chain=ChainDown())
    r = check(client, app_id)
    assert r.status_code == 502 and r.json()["error"]["code"] == "chain_unavailable"


def test_borrower_is_403_even_on_own_application():
    client, _, _, app_id = approved()
    r = check(client, app_id, BORROWER)
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"


def test_unassigned_broker_and_unknown_id_are_404():
    client, _, _, app_id = approved()
    assert check(client, app_id, OTHER_BROKER).status_code == 404
    assert check(client, "AL-2026-9999").status_code == 404
