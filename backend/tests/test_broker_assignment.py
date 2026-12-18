"""US-304: broker on the application, chosen at submission or set by an underwriter.

In-memory repository + dev tokens, like test_api.py. users/{uid} documents are added with
InMemoryRepository.add_user (what the seed script writes in the emulator).
"""

import pytest
from fastapi.testclient import TestClient

from app.chain import FakeChain
from app.config import Settings
from app.main import create_app
from app.repository import InMemoryRepository

BORROWER = {"Authorization": "Bearer dev:borrower-aoife:borrower"}
OTHER_BORROWER = {"Authorization": "Bearer dev:borrower-sean:borrower"}
BROKER_CIARAN = {"Authorization": "Bearer dev:broker-ciaran:broker"}
BROKER_ORLA = {"Authorization": "Bearer dev:broker-orla:broker"}
UNDERWRITER = {"Authorization": "Bearer dev:uw-rachel:underwriter"}
APPLICATION = {
    "buyerType": "first_time",
    "financials": {"grossAnnualIncome": 95000, "monthlyDebts": 300, "deposit": 60000,
                   "loanAmount": 335000, "termYears": 30},
    "property": {"county": "Cork", "floorAreaM2": 110, "bedrooms": 3,
                 "propertyType": "semi_detached", "ber": "B2", "askingPrice": 395000},
}


@pytest.fixture
def repo():
    r = InMemoryRepository()
    r.add_user("broker-ciaran", {"role": "broker", "displayName": "Ciarán Walsh"})
    r.add_user("broker-orla", {"role": "broker", "displayName": "Orla Hayes"})
    r.add_user("uw-rachel", {"role": "underwriter", "displayName": "Rachel O'Connor"})
    r.add_user("borrower-sean", {"role": "borrower", "displayName": "Seán Doyle"})
    return r


@pytest.fixture
def client(repo):
    settings = Settings(repository="memory", auth_mode="dev",
                        default_broker_uid="broker-ciaran", borrower_ref_salt="test-salt")
    return TestClient(create_app(settings, repo, chain=FakeChain()))


def submit(client, **extra):
    return client.post("/applications", json={**APPLICATION, **extra}, headers=BORROWER)


def assign(client, app_id, broker_id, headers=UNDERWRITER):
    return client.post(f"/applications/{app_id}/broker", json={"brokerId": broker_id},
                       headers=headers)


# ---------- at submission ----------

def test_submission_without_broker_uses_config_default(client):
    r = submit(client)
    assert r.status_code == 201 and r.json()["brokerId"] == "broker-ciaran"


def test_submission_with_chosen_broker_stores_it(client):
    r = submit(client, brokerId="broker-orla")
    assert r.status_code == 201 and r.json()["brokerId"] == "broker-orla"
    assert client.get(f"/applications/{r.json()['id']}", headers=BROKER_ORLA).status_code == 200


@pytest.mark.parametrize("uid", ["nobody", "borrower-sean", "uw-rachel"])
def test_submission_with_non_broker_is_400_and_nothing_saved(client, repo, uid):
    r = submit(client, brokerId=uid)
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_broker"
    assert repo.get_application("AL-2026-0001") is None and not repo._apps


def test_submission_with_empty_broker_id_is_422(client):
    assert submit(client, brokerId="").status_code == 422


# ---------- underwriter assigns / changes ----------

def test_underwriter_reassigns_and_access_follows(client):
    app_id = submit(client).json()["id"]
    r = assign(client, app_id, "broker-orla")
    assert r.status_code == 200
    body = r.json()
    assert body["brokerId"] == "broker-orla"
    assert body["status"] == "ai_deliberated"  # status untouched, no history entry added
    assert len(body["statusHistory"]) == 2
    # new broker can read, old broker gets 404 (same rule as Firestore canReadApp)
    assert client.get(f"/applications/{app_id}", headers=BROKER_ORLA).status_code == 200
    assert client.get(f"/applications/{app_id}", headers=BROKER_CIARAN).status_code == 404


def test_reassignment_updates_brokerid_copy_on_decisions(client, repo):
    app_id = submit(client).json()["id"]
    r = client.post(f"/applications/{app_id}/status",
                    json={"to": "declined", "reason": "LTV too high."}, headers=UNDERWRITER)
    assert r.status_code == 200
    assert [d["brokerId"] for d in repo.list_decisions(app_id)] == ["broker-ciaran"]
    assert assign(client, app_id, "broker-orla").status_code == 200
    assert [d["brokerId"] for d in repo.list_decisions(app_id)] == ["broker-orla"]


@pytest.mark.parametrize("headers", [BORROWER, BROKER_CIARAN, BROKER_ORLA])
def test_only_underwriter_may_assign(client, headers):
    app_id = submit(client).json()["id"]
    r = assign(client, app_id, "broker-orla", headers=headers)
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"
    assert client.get(f"/applications/{app_id}", headers=UNDERWRITER).json()["brokerId"] == \
        "broker-ciaran"


def test_assign_without_token_is_401(client):
    app_id = submit(client).json()["id"]
    assert client.post(f"/applications/{app_id}/broker",
                       json={"brokerId": "broker-orla"}).status_code == 401


def test_assign_unknown_application_is_404(client):
    r = assign(client, "AL-2026-9999", "broker-orla")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize("uid", ["nobody", "borrower-sean", "uw-rachel"])
def test_assign_non_broker_is_400_and_unchanged(client, uid):
    app_id = submit(client).json()["id"]
    r = assign(client, app_id, uid)
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_broker"
    assert client.get(f"/applications/{app_id}", headers=UNDERWRITER).json()["brokerId"] == \
        "broker-ciaran"


@pytest.mark.parametrize("body", [{}, {"brokerId": ""}, {"brokerId": "broker-orla", "x": 1}])
def test_assign_invalid_body_is_422(client, body):
    app_id = submit(client).json()["id"]
    r = client.post(f"/applications/{app_id}/broker", json=body, headers=UNDERWRITER)
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
