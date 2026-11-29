import pytest

from calc.likelihood import NOTE, VERSION, approval_likelihood, ratio_points
from calc.metrics import MortgageCalculator
from common.app import Application
from common.tests import backend_dict

calc = MortgageCalculator()


def likelihood(**financials):
    app = backend_dict()
    app["financials"] |= financials
    return approval_likelihood(calc.compute_metrics(Application.from_dict(app)))


@pytest.mark.parametrize("value, points, has_reason", [
    (0.72, 35, False),   # exactly 80% of 0.90: comfortably within
    (0.85, 20, True),    # within the limit, but close
    (0.90, 20, True),    # exactly the limit still counts as within
    (0.95, 0, True),     # above the limit
    (None, 0, True),     # could not be worked out (income 0)
])
def test_ratio_points(value, points, has_reason):
    got, reason = ratio_points("LTV", value, 0.90)
    assert got == points
    assert (reason is not None) == has_reason


def test_comfortable_application_is_high_with_no_reasons():
    result = likelihood(loanAmount=200_000, deposit=195_000, grossAnnualIncome=150_000)
    assert result["score"] == 100
    assert result["band"] == "high"
    assert result["reasons"] == []


def test_default_application_is_high_but_says_what_is_close_to_the_limit():
    result = likelihood()   # LTI 3.53 of 4.0, LTV 0.85 of 0.90, DTI 0.24
    assert result["score"] == 70
    assert result["band"] == "high"
    assert any(r.startswith("LTI is close") for r in result["reasons"])
    assert any(r.startswith("LTV is close") for r in result["reasons"])


def test_a_broken_limit_is_always_low():
    result = likelihood(loanAmount=380_000, deposit=15_000)   # LTV 0.96
    assert result["score"] >= 40          # the score alone would not make it low...
    assert result["band"] == "low"        # ...the broken LTV limit does
    assert any("LTV is above the limit" in r for r in result["reasons"])


def test_no_income_is_low_without_an_error():
    result = likelihood(grossAnnualIncome=0)
    assert result["band"] == "low"
    assert "LTI could not be worked out" in result["reasons"]
    assert "DTI could not be worked out" in result["reasons"]


def test_failed_stress_test_keeps_a_high_score_out_of_high():
    # LTI 2.63 and LTV 0.63 are comfortable, DTI 0.37 is close, stressed DTI 0.41 is too high
    result = likelihood(loanAmount=250_000, deposit=145_000, monthlyDebts=1_750)
    assert result["score"] == 85
    assert result["band"] == "medium"
    assert any("rates rose" in r for r in result["reasons"])


def test_result_is_labelled_indicative():
    result = likelihood()
    assert result["indicative"] is True
    assert result["note"] == NOTE
    assert "not a lending decision" in result["note"]
    assert result["version"] == VERSION


def test_stored_metrics_carry_the_likelihood():
    """The backend stores Metrics.to_dict() as applications/{id}.metrics."""
    app = Application.from_dict(backend_dict())
    stored = calc.compute_metrics(app).to_dict()
    assert stored["approvalLikelihood"] == approval_likelihood(calc.compute_metrics(app))
