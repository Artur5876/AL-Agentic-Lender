"""POST /stress-test (US-241): repayment and DTI of every open application at
+0/+100/+200/+300 bps, all from the calculation module. In-memory repository; the
Firestore emulator round trip is the last test (skipped without the emulator).

Emulator run, from firebase/:
  npx firebase emulators:exec --only firestore --project demo-al-group11 \
    "cd ../backend && .venv/bin/python -m pytest -q tests/test_stress_test.py"
"""

import copy
import os
from datetime import UTC, datetime

import pytest
from calc.config import DEFAULT_LIMITS
from calc.metrics import MortgageCalculator
from common.app import Application
from test_mint_on_approval import APPLICATION, BORROWER, BROKER, UNDERWRITER, decide, make

from app.stress_test import SHOCKS_BPS, run_stress_test

calc = MortgageCalculator()


def submit(client, **financials):
    body = copy.deepcopy(APPLICATION)
    body["financials"] |= financials
    r = client.post("/applications", json=body, headers=BORROWER)
    assert r.status_code == 201
    return r.json()["id"]


def stress(client, headers=UNDERWRITER):
    return client.post("/stress-test", headers=headers)


def portfolio():
    """Four open applications (one tight on DTI) plus one declined and one closed."""
    client, repo, _ = make()
    ok = submit(client)                                                   # DTI ~0.27
    tight = submit(client, grossAnnualIncome=62000, monthlyDebts=400)    # near the limit
    zero = submit(client, grossAnnualIncome=0)                            # dti None
    applied = submit(client, loanAmount=200000)
    repo._apps[applied]["status"] = "applied"
    declined = submit(client)
    assert decide(client, declined, "declined", "DTI too high").status_code == 200
    closed = submit(client)
    repo._apps[closed]["status"] = "closed"
    return client, repo, {"ok": ok, "tight": tight, "zero": zero, "applied": applied,
                          "declined": declined, "closed": closed}


# ---------- access ----------

def test_no_token_is_401():
    client, _, _ = make()
    r = client.post("/stress-test")
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthenticated"


@pytest.mark.parametrize("headers", [BORROWER, BROKER])
def test_borrower_and_broker_are_403(headers):
    client, _, _ = make()
    r = stress(client, headers)
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"


# ---------- shape and scope ----------

def test_shape_and_declined_closed_excluded():
    client, _, ids = portfolio()
    r = stress(client)
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"dtiLimit", "checkedAt", "applicationCount", "scenarios",
                         "applications"}
    assert body["dtiLimit"] == DEFAULT_LIMITS.max_dti
    datetime.fromisoformat(body["checkedAt"].replace("Z", "+00:00"))
    listed = {a["applicationId"] for a in body["applications"]}
    assert listed == {ids["ok"], ids["tight"], ids["zero"], ids["applied"]}
    assert body["applicationCount"] == 4
    assert [s["shockBps"] for s in body["scenarios"]] == [0, 100, 200, 300]
    for a in body["applications"]:
        assert a["status"] in {"applied", "ai_deliberated"}
        assert [x["shockBps"] for x in a["results"]] == [0, 100, 200, 300]
        assert set(a["results"][0]) == {"shockBps", "monthlyRepayment", "dti", "breach"}


def test_empty_portfolio():
    client, _, _ = make()
    body = stress(client).json()
    assert body["applicationCount"] == 0 and body["applications"] == []
    assert body["scenarios"][0] == {"shockBps": 0, "breaches": 0, "dtiUnavailable": 0,
                                    "averageDti": None, "averageMonthlyRepayment": None}


# ---------- numbers come from the calc module ----------

def test_numbers_equal_the_calc_module():
    client, repo, _ = portfolio()
    body = stress(client).json()
    for a in body["applications"]:
        stored = Application.from_dict(repo.get_application(a["applicationId"]))
        for res in a["results"]:
            m = calc.compute_metrics(stored, rate_shock_bps=res["shockBps"])
            assert res["monthlyRepayment"] == m.monthly_repayment
            assert res["dti"] == m.dti
            assert res["breach"] == (m.dti is not None and not m.is_dti_ok())


def test_stored_metrics_are_not_used():
    client, repo, ids = portfolio()
    repo._apps[ids["ok"]]["metrics"] = {"dti": 0.99, "monthlyRepayment": 1.0}
    row = next(a for a in stress(client).json()["applications"]
               if a["applicationId"] == ids["ok"])
    m = calc.compute_metrics(Application.from_dict(repo.get_application(ids["ok"])))
    assert row["results"][0]["dti"] == m.dti != 0.99
    assert row["results"][0]["monthlyRepayment"] == m.monthly_repayment


def test_scenario_summary_matches_the_rows():
    client, _, _ = portfolio()
    body = stress(client).json()
    for i, s in enumerate(body["scenarios"]):
        rows = [a["results"][i] for a in body["applications"]]
        dtis = [r["dti"] for r in rows if r["dti"] is not None]
        assert s["breaches"] == sum(r["breach"] for r in rows)
        assert s["dtiUnavailable"] == 1
        assert s["averageDti"] == round(sum(dtis) / len(dtis), 4)
        assert s["averageMonthlyRepayment"] == round(
            sum(r["monthlyRepayment"] for r in rows) / len(rows), 2)


def test_tight_application_breaches_once_the_rate_rises():
    client, _, ids = portfolio()
    body = stress(client).json()
    tight = next(a for a in body["applications"] if a["applicationId"] == ids["tight"])
    breaches = [r["breach"] for r in tight["results"]]
    assert breaches[0] is False and breaches[-1] is True
    assert [s["breaches"] for s in body["scenarios"]] == [
        sum(a["results"][i]["breach"] for a in body["applications"]) for i in range(4)]


def test_repayment_and_dti_never_fall_as_the_shock_rises():
    client, _, _ = portfolio()
    body = stress(client).json()
    for a in body["applications"]:
        reps = [r["monthlyRepayment"] for r in a["results"]]
        assert reps == sorted(reps) and reps[0] < reps[-1]
        dtis = [r["dti"] for r in a["results"]]
        if dtis[0] is not None:
            assert dtis == sorted(dtis)
    reps = [s["averageMonthlyRepayment"] for s in body["scenarios"]]
    dtis = [s["averageDti"] for s in body["scenarios"]]
    assert reps == sorted(reps) and dtis == sorted(dtis)
    assert [s["breaches"] for s in body["scenarios"]] == sorted(
        s["breaches"] for s in body["scenarios"])


def test_zero_income_has_no_dti_and_is_not_a_breach():
    client, _, ids = portfolio()
    body = stress(client).json()
    zero = next(a for a in body["applications"] if a["applicationId"] == ids["zero"])
    for r in zero["results"]:
        assert r["dti"] is None and r["breach"] is False and r["monthlyRepayment"] > 0
    assert all(s["dtiUnavailable"] == 1 for s in body["scenarios"])


def test_writes_nothing():
    client, repo, ids = portfolio()
    before = copy.deepcopy(repo.list_applications())
    before_decisions = {i: repo.list_decisions(i) for i in ids.values()}
    before_delib = {i: copy.deepcopy(repo.get_deliberation(i)) for i in ids.values()}
    assert stress(client).status_code == 200
    assert repo.list_applications() == before
    assert {i: repo.list_decisions(i) for i in ids.values()} == before_decisions
    assert {i: repo.get_deliberation(i) for i in ids.values()} == before_delib


def test_shock_levels_are_the_agreed_four():
    assert SHOCKS_BPS == (0, 100, 200, 300)


# ---------- Firestore emulator ----------

@pytest.mark.skipif(not os.environ.get("FIRESTORE_EMULATOR_HOST"),
                    reason="needs the Firestore emulator")
def test_firestore_round_trip_and_writes_nothing():
    """Applications read back from the emulator give the calc module's figures, and the
    stress test leaves every stored application unchanged. Only the applications made
    here are stressed: other emulator tests leave docs without financials behind."""
    from app.repository import FirestoreRepository

    repo = FirestoreRepository("demo-al-group11")
    now = datetime.now(UTC)
    mine = []
    for fin, status in [({}, "ai_deliberated"), ({"grossAnnualIncome": 0}, "applied"),
                        ({}, "declined")]:
        data = copy.deepcopy(APPLICATION)
        data["financials"] |= fin
        data |= {"borrowerId": "borrower-aoife", "brokerId": "broker-ciaran", "metrics": None}
        app_id = repo.create_application(data, "borrower-aoife", now)["id"]
        if status != "applied":
            repo._db.collection("applications").document(app_id).update({"status": status})
        mine.append(app_id)

    before = repo.list_applications()
    docs = [d for d in before if d["id"] in mine]
    result = run_stress_test(docs, now)
    assert repo.list_applications() == before

    assert result["applicationCount"] == 2  # the declined one is left out
    assert [a["applicationId"] for a in result["applications"]] == sorted(mine[:2])
    for a in result["applications"]:
        stored = Application.from_dict(repo.get_application(a["applicationId"]))
        for res in a["results"]:
            m = calc.compute_metrics(stored, rate_shock_bps=res["shockBps"])
            assert (res["monthlyRepayment"], res["dti"]) == (m.monthly_repayment, m.dti)
    assert all(s["dtiUnavailable"] == 1 for s in result["scenarios"])
