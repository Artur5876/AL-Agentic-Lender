from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from agents.base import LLM, AgentError, ask_json, make_step, parse_json_object
from calc.config import DEFAULT_LIMITS
from common.enums import Agent
from llm.client import complete
from research.search import Search, SearchError, serper_search

PROMPT_VERSION = "market-research-v1"
VERDICTS = ("acceptable", "caution")  # market conditions alone never decline
HOT_MARKET_GROWTH = 10.0  # % a year
FALLBACK_PATH = Path(__file__).resolve().parent.parent / "research" / "fallback.toml"
NUMBER = re.compile(r"\d+(?:\.\d+)?")


@dataclass(frozen=True)
class Figure:
    query: str
    label: str
    low: float
    high: float


FIGURES = {
    "ecb_deposit_rate": Figure("ECB deposit facility rate current",
                               "ECB deposit facility rate, %", 0, 10),
    "irish_mortgage_rate": Figure("Ireland average interest rate new mortgages Central Bank",
                                  "Average rate on new Irish mortgages, %", 0, 15),
    "house_price_growth": Figure("Ireland residential property price index annual change CSO",
                                 "Annual change in Irish house prices, %", -30, 40),
}

EXTRACT_PROMPT = """\
You read web search results for a mortgage underwriting committee in Ireland.
Find the most recent value of each figure below in the snippets. Copy the number exactly
as it is written in one snippet and give the id of that result. Use null if no snippet
states the figure clearly. Do not calculate, round or estimate.

Figures:
- ecb_deposit_rate: the ECB deposit facility rate, in %.
- irish_mortgage_rate: the average interest rate on new mortgages in Ireland, in %.
- house_price_growth: the annual change in Irish residential property prices, in %
  (negative if prices fell).

Reply with one JSON object and nothing else:
{"figures": {"ecb_deposit_rate": {"value": number, "result": id} or null,
             "irish_mortgage_rate": ..., "house_price_growth": ...}}
"""

SYSTEM_PROMPT = """\
You are the Market & Macro Researcher on a mortgage underwriting committee in Ireland.
You describe the market a new mortgage is given in. The figures were found by web search
and checked by code, or are saved values when search failed. Do not calculate or change
any number, and do not add figures that are not listed.

Fields:
- figures: value, source and date of each figure. fallback: true means a saved value,
  not today's search.
- assumedRate: the interest rate (%) the bank's affordability check assumes.
  stressRate: the rate used in its stress test.
- checks.rateAboveAssumption: the average Irish mortgage rate is above assumedRate.
- checks.hotMarket: house prices grow by hotMarketGrowth % a year or more.
- checks.usedFallback: figures that are saved values; say so if the list is not empty.

Verdict:
- "caution" if rateAboveAssumption or hotMarket is true.
- otherwise "acceptable". You may choose "caution" if something else worries you.
Market conditions alone never make an application unacceptable.

Reply with one JSON object and nothing else:
{"verdict": "acceptable" | "caution",
 "summary": "2-3 sentences for the underwriter",
 "concerns": ["short point", ...]}
"""


def load_fallback(path: Path = FALLBACK_PATH) -> dict:
    with open(path, "rb") as f:
        data = tomllib.load(f)
    if set(data) != set(FIGURES):
        raise ValueError(f"{path.name}: figures must be exactly {', '.join(FIGURES)}")
    for key, item in data.items():
        if not {"value", "source", "date"} <= set(item):
            raise ValueError(f"{path.name}: {key} needs value, source and date")
        if not isinstance(item["value"], int | float) or isinstance(item["value"], bool):
            raise ValueError(f"{path.name}: {key}.value must be a number")
        if not isinstance(item["date"], str):
            raise ValueError(f"{path.name}: {key}.date must be a quoted string")
    return data


def gather_results(search: Search) -> tuple[list[dict], list[str]]:
    results, errors = [], []
    for key, figure in FIGURES.items():
        try:
            hits = search(figure.query)
        except SearchError as e:
            errors.append(f"{key}: {e}")
            continue
        for hit in hits:
            results.append({"id": len(results) + 1, "title": hit.title, "link": hit.link,
                            "snippet": hit.snippet, "date": hit.date})
    return results, errors


def parse_extraction(text: str) -> dict:
    data = parse_json_object(text)
    figures = data.get("figures")
    if not isinstance(figures, dict):
        raise AgentError("figures must be a JSON object")
    claims = {}
    for key in FIGURES:
        item = figures.get(key)
        if item is None:
            claims[key] = None
            continue
        value, result = (item.get("value"), item.get("result")) if isinstance(item, dict) else (None, None)
        if (not isinstance(value, int | float) or isinstance(value, bool)
                or not isinstance(result, int) or isinstance(result, bool)):
            raise AgentError(f"{key} must be null or {{\"value\": number, \"result\": id}}")
        claims[key] = {"value": float(value), "result": result}
    return claims


def verify(key: str, claim: dict | None, results: dict[int, dict]) -> dict | None:
    if claim is None or claim["result"] not in results:
        return None
    figure, hit = FIGURES[key], results[claim["result"]]
    if not figure.low <= claim["value"] <= figure.high:
        return None
    written = {float(n) for n in NUMBER.findall(hit["snippet"].replace(",", ""))}
    if abs(claim["value"]) not in written:
        return None
    return {"value": claim["value"], "source": hit["link"], "sourceTitle": hit["title"],
            "published": hit["date"], "fallback": False}


def collect_figures(claims: dict, results: list[dict], fallback: dict) -> dict:
    by_id = {r["id"]: r for r in results}
    now = datetime.now(UTC).isoformat()
    figures = {}
    for key, figure in FIGURES.items():
        record = verify(key, claims.get(key), by_id)
        if record is None:
            saved = fallback[key]
            record = {"value": float(saved["value"]), "source": saved["source"],
                      "sourceTitle": "saved fallback value", "published": saved["date"],
                      "fallback": True}
        figures[key] = {"label": figure.label, **record,
                        "retrievedAt": None if record["fallback"] else now}
    return figures


def parse_answer(text: str) -> dict:
    data = parse_json_object(text)

    verdict = data.get("verdict")
    if verdict not in VERDICTS:
        raise AgentError(f"verdict must be one of {', '.join(VERDICTS)}, got {verdict!r}")

    summary = data.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise AgentError("summary must be a non-empty string")

    concerns = data.get("concerns", [])
    if not isinstance(concerns, list) or not all(isinstance(i, str) for i in concerns):
        raise AgentError("concerns must be a list of strings")

    return {"verdict": verdict, "summary": summary.strip(),
            "concerns": [i.strip() for i in concerns if i.strip()]}


def apply_floor(verdict: str, floor: str) -> str:
    return max(verdict, floor, key=VERDICTS.index)


def build_facts(figures: dict, search_errors: list[str]) -> dict:
    limits = DEFAULT_LIMITS
    assumed = round(limits.base_apr * 100, 2)
    return {
        "figures": figures,
        "assumedRate": assumed,
        "stressRate": round((limits.base_apr + limits.stress_buffer) * 100, 2),
        "hotMarketGrowth": HOT_MARKET_GROWTH,
        "checks": {
            "rateAboveAssumption": figures["irish_mortgage_rate"]["value"] > assumed,
            "hotMarket": figures["house_price_growth"]["value"] >= HOT_MARKET_GROWTH,
            "usedFallback": [k for k, f in figures.items() if f["fallback"]],
        },
        "searchErrors": search_errors,
    }


def verdict_floor(facts: dict) -> str:
    checks = facts["checks"]
    return "caution" if checks["rateAboveAssumption"] or checks["hotMarket"] else "acceptable"


def assess(*, llm: LLM = complete, search: Search = serper_search,
           fallback: dict | None = None) -> dict:
    fallback = fallback or load_fallback()
    results, errors = gather_results(search)

    claims, extract_result = {}, None
    if results:
        try:
            extract_result, claims = ask_json(
                llm, Agent.MARKET_RESEARCH, EXTRACT_PROMPT,
                "Search results:\n" + json.dumps(results, indent=2), parse_extraction)
        except AgentError as e:
            errors.append(str(e))

    facts = build_facts(collect_figures(claims, results, fallback), errors)
    user = "Market figures:\n" + json.dumps(facts, indent=2)
    result, answer = ask_json(llm, Agent.MARKET_RESEARCH, SYSTEM_PROMPT, user, parse_answer)
    if extract_result:
        result = replace(result, latency_s=round(result.latency_s + extract_result.latency_s, 3))

    verdict = apply_floor(answer["verdict"], verdict_floor(facts))
    output = {
        "verdict": verdict,
        "modelVerdict": answer["verdict"],
        "verdictOverridden": verdict != answer["verdict"],
        "flags": facts["checks"],
        "figures": facts["figures"],
        "concerns": answer["concerns"],
    }
    return make_step(Agent.MARKET_RESEARCH, result, PROMPT_VERSION, facts, output,
                     reasoning=answer["summary"], verdict=verdict)


if __name__ == "__main__":
    print(json.dumps(assess(), indent=2))
