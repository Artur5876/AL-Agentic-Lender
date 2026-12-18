"""US-604 / D9: seed valuations come from the model, and the story check catches seed
numbers that no longer fit their W-02 story. Loads scripts/seed_emulator.py without running
it (Firebase is only imported inside main()), so no emulator is needed."""

import importlib.util
from pathlib import Path

import pytest

from app import integrations
from app.lifecycle import Status

SEED = Path(__file__).resolve().parents[2] / "scripts" / "seed_emulator.py"


@pytest.fixture(scope="module")
def seed():
    spec = importlib.util.spec_from_file_location("seed_emulator", SEED)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def metrics(**failed):
    checks = {"ltiOk": True, "ltvOk": True, "dtiOk": True, "stressedDtiOk": True}
    checks.update({k: False for k in failed})
    return {"checks": checks}


def app(ref="AL-2026-0001", status=Status.FUNDED):
    return {"ref": ref, "status": status}


def test_no_valuation_numbers_in_the_seed(seed):
    assert all("valuation" not in a for a in seed.APPLICATIONS)
    assert "380000" not in SEED.read_text() and '"seed"' not in SEED.read_text()


def test_refuses_the_stub_model(seed, monkeypatch):
    stub = {"estimate": 1.0, "low": 1.0, "high": 1.0,
            "modelVersion": integrations.STUB_MODEL_VERSION}
    monkeypatch.setattr(integrations, "estimate_value", lambda spec: stub)
    with pytest.raises(SystemExit, match="stub"):
        seed.model_valuations()


def test_valuation_is_estimate_value_of_the_property(seed, monkeypatch):
    seen = []

    def fake(spec):
        seen.append(spec)
        return {"estimate": 300000.0, "low": 1.0, "high": 2.0, "modelVersion": "test-1"}

    monkeypatch.setattr(integrations, "estimate_value", fake)
    vals = seed.model_valuations()
    assert set(vals) == {a["ref"] for a in seed.APPLICATIONS}
    # Same body as POST /valuations: the property without the asking price.
    assert set(seen[0]) == {"county", "floorAreaM2", "bedrooms", "propertyType", "ber"}
    linked = seed._link(vals["AL-2026-0117"], "v1")
    assert linked == {"estimate": 300000.0, "low": 1.0, "high": 2.0,
                      "modelVersion": "test-1", "valuationId": "v1"}


@pytest.mark.parametrize("status", [Status.UNDERWRITER_APPROVED, Status.FUNDED, Status.CLOSED])
def test_approved_funded_closed_must_pass_every_check(seed, status):
    assert seed.story_problems(app(status=status), metrics()) == []
    assert seed.story_problems(app(status=status), metrics(ltvOk=1)) != []


def test_live_demo_application_must_pass(seed):
    aoife = app(seed.LIVE_DEMO_REF, Status.AI_DELIBERATED)
    assert seed.story_problems(aoife, metrics()) == []
    assert seed.story_problems(aoife, metrics(dtiOk=1)) == [
        "live-demo application fails a calc check"]


def test_declined_must_fail_a_check_named_in_the_reason(seed):
    declined = app(status=Status.DECLINED)
    assert seed.REASONS[Status.DECLINED] == "LTV above the 90% limit."
    assert seed.story_problems(declined, metrics(ltvOk=1)) == []
    assert seed.story_problems(declined, metrics()) == ["declined but passes every calc check"]
    assert "names none of the failed checks" in seed.story_problems(
        declined, metrics(ltiOk=1))[0]


def test_other_statuses_have_no_rule(seed):
    for status in (Status.APPLIED, Status.CONDITIONALLY_APPROVED):
        assert seed.story_problems(app(status=status), metrics(ltvOk=1, ltiOk=1)) == []


def test_seed_values_keep_loan_plus_deposit_equal_to_asking(seed):
    for a in seed.APPLICATIONS:
        assert a["loan"] + a["deposit"] == a["asking"], a["ref"]
