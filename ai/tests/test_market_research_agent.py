import pytest

from agents.base import AgentError
from agents.market_research import (FIGURES, PROMPT_VERSION, assess, load_fallback,
                                    parse_answer, parse_extraction)
from common.enums import Agent
from research.search import SearchError, SearchHit
from tests.fakes import CALM_CLAIMS, CALM_HITS, fake_llm, fake_search

FALLBACK = {
    "ecb_deposit_rate": {"value": 2.0, "source": "https://saved.example/ecb", "date": "2026-11-01"},
    "irish_mortgage_rate": {"value": 3.9, "source": "https://saved.example/cbi", "date": "2026-11-01"},
    "house_price_growth": {"value": 5.0, "source": "https://saved.example/cso", "date": "2026-11-01"},
}
CALM = {"verdict": "acceptable", "summary": "Rates and prices are stable.", "concerns": []}


def failing_search(query):
    raise SearchError("AL_SERPER_API_KEY is not set")


def claims(**changes):
    return {"figures": {**CALM_CLAIMS["figures"], **changes}}


def run(*answers, search=None):
    llm, calls = fake_llm(*answers)
    if search is None:
        search, _ = fake_search()
    return assess(llm=llm, search=search, fallback=FALLBACK), calls


def test_step_has_the_usual_fields():
    step, calls = run(CALM_CLAIMS, CALM)
    assert step["agent"] == Agent.MARKET_RESEARCH
    assert step["promptVersion"] == PROMPT_VERSION
    assert step["verdict"] == "acceptable"
    assert step["reasoning"] == CALM["summary"]
    assert len(calls) == 2 and all(c["json_mode"] for c in calls)
    assert step["latencyS"] == 0.2          # both calls are counted


def test_live_figures_keep_source_and_date():
    step, _ = run(CALM_CLAIMS, CALM)
    ecb = step["output"]["figures"]["ecb_deposit_rate"]
    assert ecb["value"] == 2.0
    assert ecb["source"] == "https://ecb.example/rates"
    assert ecb["published"] == "Oct 30, 2026"
    assert ecb["fallback"] is False and ecb["retrievedAt"]
    assert step["input"]["checks"]["usedFallback"] == []


def test_failed_search_uses_saved_values_and_skips_extraction():
    step, calls = run(CALM, search=failing_search)
    assert len(calls) == 1
    figures = step["output"]["figures"]
    assert all(f["fallback"] for f in figures.values())
    ecb = figures["ecb_deposit_rate"]
    assert ecb["source"] == "https://saved.example/ecb"
    assert ecb["published"] == "2026-11-01"
    assert ecb["retrievedAt"] is None
    assert len(step["input"]["searchErrors"]) == len(FIGURES)


@pytest.mark.parametrize("claim", [
    {"value": 2.5, "result": 1},    # not written in that snippet
    {"value": 2.0, "result": 99},   # no such result
    None,                           # the model did not find it
])
def test_unchecked_figure_falls_back_alone(claim):
    step, _ = run(claims(ecb_deposit_rate=claim), CALM)
    figures = step["output"]["figures"]
    assert figures["ecb_deposit_rate"]["fallback"] is True
    assert figures["irish_mortgage_rate"]["fallback"] is False
    assert step["input"]["checks"]["usedFallback"] == ["ecb_deposit_rate"]


def test_number_outside_the_range_is_a_misread():
    hits = [SearchHit("ECB", "https://ecb.example/rates", "In 2026 the rate stayed at 2.00%.", None),
            *CALM_HITS[1:]]
    search, _ = fake_search(hits)
    step, _ = run(claims(ecb_deposit_rate={"value": 2026, "result": 1}), CALM, search=search)
    assert step["output"]["figures"]["ecb_deposit_rate"]["fallback"] is True


def test_falling_prices_match_a_snippet_without_a_minus():
    hits = [*CALM_HITS[:2],
            SearchHit("CSO", "https://cso.example/rppi", "Prices fell by 2.1% in the year.", None)]
    search, _ = fake_search(hits)
    step, _ = run(claims(house_price_growth={"value": -2.1, "result": 3}), CALM, search=search)
    growth = step["output"]["figures"]["house_price_growth"]
    assert growth["value"] == -2.1 and growth["fallback"] is False


def test_unreadable_extraction_falls_back_instead_of_failing():
    step, calls = run("no idea", "still no idea", CALM)
    assert len(calls) == 3
    assert all(f["fallback"] for f in step["output"]["figures"].values())
    assert any("no valid answer" in e for e in step["input"]["searchErrors"])


@pytest.mark.parametrize("figure, snippet, value, flag", [
    ("irish_mortgage_rate", "New mortgage rates averaged 4.60% in October.", 4.6,
     "rateAboveAssumption"),
    ("house_price_growth", "Prices rose by 12.0% in the year.", 12.0, "hotMarket"),
])
def test_floor_forces_caution(figure, snippet, value, flag):
    index = list(FIGURES).index(figure)
    hits = list(CALM_HITS)
    hits[index] = SearchHit("Source", "https://source.example", snippet, None)
    search, _ = fake_search(hits)
    step, _ = run(claims(**{figure: {"value": value, "result": index + 1}}), CALM, search=search)
    assert step["output"]["flags"][flag] is True
    assert step["verdict"] == "caution"
    assert step["output"]["modelVerdict"] == "acceptable"
    assert step["output"]["verdictOverridden"] is True


def test_model_may_be_stricter():
    step, _ = run(CALM_CLAIMS, {**CALM, "verdict": "caution"})
    assert step["verdict"] == "caution"
    assert step["output"]["verdictOverridden"] is False


@pytest.mark.parametrize("answer, problem", [
    ('{"verdict": "unacceptable", "summary": "x"}', "verdict must be one of"),
    ('{"verdict": "caution", "summary": ""}', "summary"),
])
def test_parse_answer_rejects_bad_format(answer, problem):
    with pytest.raises(AgentError, match=problem):
        parse_answer(answer)


@pytest.mark.parametrize("answer, problem", [
    ('{"figures": []}', "figures must be"),
    ('{"figures": {"ecb_deposit_rate": {"value": "2%", "result": 1}}}', "ecb_deposit_rate"),
    ('{"figures": {"ecb_deposit_rate": {"value": 2.0, "result": true}}}', "ecb_deposit_rate"),
])
def test_parse_extraction_rejects_bad_format(answer, problem):
    with pytest.raises(AgentError, match=problem):
        parse_extraction(answer)


def test_missing_figures_are_not_found():
    assert parse_extraction('{"figures": {}}') == {key: None for key in FIGURES}


def test_saved_fallback_file_has_every_figure():
    saved = load_fallback()
    assert set(saved) == set(FIGURES)
    for item in saved.values():
        assert item["source"].startswith("https://")
        assert isinstance(item["date"], str)


def test_broken_fallback_file_raises(tmp_path):
    path = tmp_path / "fallback.toml"
    path.write_text('[ecb_deposit_rate]\nvalue = 2.0\nsource = "x"\ndate = 2026-11-01\n')
    with pytest.raises(ValueError):
        load_fallback(path)