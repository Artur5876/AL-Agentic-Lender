"""US-501 Green Mortgage Smart Incentive: the Python rule, and that it matches LoanNote.sol."""

import re
from pathlib import Path

import pytest

from app import green
from app.green import BER_ORDER, ber_index, green_incentive

LOAN_NOTE_SOL = Path(__file__).resolve().parents[2] / "contracts" / "contracts" / "LoanNote.sol"


def _sol_constant(name: str) -> int:
    m = re.search(rf"\b{name}\s*=\s*(\d+)\s*;", LOAN_NOTE_SOL.read_text())
    assert m, f"{name} not found in LoanNote.sol"
    return int(m.group(1))


def test_python_rule_matches_the_contract_constants():
    """If someone changes the discount or threshold on one side only, this fails."""
    assert _sol_constant("GREEN_DISCOUNT_BPS") == green.GREEN_DISCOUNT_BPS
    assert _sol_constant("GREEN_MAX_BER_INDEX") == green.GREEN_MAX_BER_INDEX
    assert _sol_constant("MAX_BER_INDEX") == len(BER_ORDER) - 1


def test_ber_order_matches_the_contract_comment():
    assert BER_ORDER == ("A1", "A2", "A3", "B1", "B2", "B3", "C1", "C2", "C3",
                         "D1", "D2", "E1", "E2", "F", "G")
    assert ber_index("A1") == 0 and ber_index("B3") == 5 and ber_index("G") == 14


@pytest.mark.parametrize("ber", ["A1", "A2", "A3", "B1", "B2", "B3"])
def test_b3_or_better_gets_25_bps_off(ber):
    assert green_incentive(ber, 390) == {"qualifies": True, "ber": ber, "discountBps": 25,
                                         "baseAprBps": 390, "aprBps": 365}


@pytest.mark.parametrize("ber", ["C1", "C2", "C3", "D1", "D2", "E1", "E2", "F", "G"])
def test_c1_or_worse_keeps_the_base_rate(ber):
    assert green_incentive(ber, 390) == {"qualifies": False, "ber": ber, "discountBps": 0,
                                         "baseAprBps": 390, "aprBps": 390}


def test_unknown_ber_and_rate_to_zero_are_rejected():
    with pytest.raises(ValueError):
        ber_index("H")
    with pytest.raises(ValueError):
        green_incentive("A1", 25)  # same rule as the contract's InvalidLoanTerms
    assert green_incentive("A1", 26)["aprBps"] == 1


# ---------- through the API (FakeChain applies the same rule as the contract) ----------

from test_mint_on_approval import APPLICATION, BORROWER, decide, make, submitted  # noqa: E402


def _with_ber(ber):
    return {**APPLICATION, "property": {**APPLICATION["property"], "ber": ber}}


@pytest.mark.parametrize("ber,qualifies,apr", [("A1", True, 365), ("B3", True, 365),
                                                ("C1", False, 390), ("G", False, 390)])
def test_submission_stores_preview_and_approval_mints_final_rate(ber, qualifies, apr):
    client, repo, chain = make()
    r = client.post("/applications", json=_with_ber(ber), headers=BORROWER)
    assert r.status_code == 201
    app_id = r.json()["id"]
    assert r.json()["greenIncentive"] == {"qualifies": qualifies, "ber": ber,
                                          "discountBps": 390 - apr, "baseAprBps": 390,
                                          "aprBps": apr}
    metrics_before = repo.get_application(app_id)["metrics"]

    note = decide(client, app_id, "underwriter_approved").json()["loanNote"]
    assert (note["aprBps"], note["baseAprBps"], note["greenDiscountBps"]) == (apr, 390, 390 - apr)
    assert chain.loans[note["tokenId"]]["aprBps"] == apr
    # The preview and the rate on the note agree; the metrics are not recomputed.
    stored = repo.get_application(app_id)
    assert stored["greenIncentive"]["aprBps"] == note["aprBps"]
    assert stored["metrics"] == metrics_before


def test_audit_record_is_unchanged_by_the_green_fields():
    """D7 (audit record v2): greenIncentive and the new loanNote fields stay out of the
    audit record."""
    from app.decisions import build_audit_record
    client, repo, _ = make()
    app_id = submitted(client)
    decide(client, app_id, "underwriter_approved")
    stored = repo.get_application(app_id)
    record = build_audit_record(stored, stored["decision"], "memo")
    assert set(record) == {"auditVersion", "applicationId", "borrowerId", "borrowerName",
                           "buyerType", "financials", "property", "decision", "creditMemo",
                           "valuation", "metrics"}
    assert "greenIncentive" not in record and "loanNote" not in record
    assert client.get(f"/applications/{app_id}/audit-check",
                      headers={"Authorization": "Bearer dev:uw-rachel:underwriter"}
                      ).json()["matches"] is True
