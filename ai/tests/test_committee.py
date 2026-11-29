from datetime import datetime, timedelta

import pytest

from agents.base import AgentError
from committee import run_committee
from common.tests import backend_dict
from llm.client import LLMError
from research.search import SearchError
from tests.fakes import CALM_CLAIMS, agent_llm, fake_search

AGENTS = ("affordability", "valuation", "market_research", "underwriting_strategist")
STEP_FIELDS = {"agent": str, "model": str, "output": dict, "reasoning": str, "timestamp": str}

GOOD = {
    "affordability": {"verdict": "affordable", "summary": "Comfortable.", "strengths": [],
                      "concerns": []},
    "valuation": {"verdict": "acceptable", "summary": "Price in line.", "concerns": []},
    # One answer for both market research calls: parse_extraction reads "figures",
    # parse_answer reads "verdict", "summary" and "concerns".
    "market_research": {**CALM_CLAIMS, "verdict": "acceptable", "summary": "Calm market.",
                        "concerns": []},
    "underwriting_strategist": {"decision": "approve", "memo": "Approve.", "conditions": []},
}


def application():
    return backend_dict(valuation={"estimate": 380000, "low": 360000, "high": 400000,
                                   "modelVersion": "gbr-1"})


def committee(app, llm, search=None):
    if search is None:
        search, _ = fake_search()
    return run_committee(app, llm=llm, search=search)


def test_result_matches_the_backend_contract():
    llm, _ = agent_llm(GOOD)
    result = committee(application(), llm)

    assert result["decision"] in {"approve", "conditionally_approve", "decline"}
    assert isinstance(result["creditMemo"], str) and result["creditMemo"]
    assert result["isStub"] is False
    assert sorted(s["agent"] for s in result["steps"]) == sorted(AGENTS)
    for s in result["steps"]:
        for field, typ in STEP_FIELDS.items():
            assert isinstance(s[field], typ), (s["agent"], field)
        assert datetime.fromisoformat(s["timestamp"]).utcoffset() == timedelta(0)


def test_agents_run_in_order():
    llm, calls = agent_llm(GOOD)
    committee(application(), llm)
    assert calls == ["affordability", "valuation", "market_research", "market_research",
                     "underwriting_strategist"]


def test_decision_and_memo_come_from_the_strategist():
    llm, _ = agent_llm(GOOD)
    result = committee(application(), llm)
    final = result["steps"][-1]
    assert final["agent"] == "underwriting_strategist"
    assert result["decision"] == final["output"]["decision"] == "approve"
    assert result["creditMemo"] == final["output"]["creditMemo"]


def test_market_research_is_a_real_step_in_the_memo():
    llm, _ = agent_llm(GOOD)
    result = committee(application(), llm)
    market = next(s for s in result["steps"] if s["agent"] == "market_research")
    assert not market.get("stub")
    assert market["verdict"] == "acceptable"
    assert "Market research (fake-market_research): acceptable" in result["creditMemo"]


def test_over_valued_property_ends_in_conditional_approval():
    llm, _ = agent_llm(GOOD)  # every model says "all good"...
    app = backend_dict(valuation={"estimate": 350000, "low": 330000, "high": 370000,
                                  "modelVersion": "gbr-1"})
    app["financials"] |= {"loanAmount": 300000, "deposit": 95000}
    result = committee(app, llm)
    assert result["decision"] == "conditionally_approve"
    assert "Valuation" in result["creditMemo"]


def test_low_income_ends_in_decline():
    llm, _ = agent_llm(GOOD)
    app = application()
    app["financials"]["grossAnnualIncome"] = 40_000
    assert committee(app, llm)["decision"] == "decline"


def test_failed_search_does_not_stop_the_committee():
    def no_search(query):
        raise SearchError("AL_SERPER_API_KEY is not set")

    llm, calls = agent_llm(GOOD)
    result = committee(application(), llm, search=no_search)
    market = next(s for s in result["steps"] if s["agent"] == "market_research")
    assert all(f["fallback"] for f in market["output"]["figures"].values())
    assert calls.count("market_research") == 1  # nothing to extract, only the assessment


@pytest.mark.parametrize("agent, error", [
    ("valuation", LLMError("valuation", "ollama", "cannot connect")),
    ("valuation", AgentError("valuation: no valid answer after 2 tries")),
    ("market_research", LLMError("market_research", "gemini", "AL_GEMINI_API_KEY is not set")),
])
def test_an_agent_failure_reaches_the_backend(agent, error):
    llm, _ = agent_llm({**GOOD, agent: error})
    with pytest.raises(type(error)):
        committee(application(), llm)
