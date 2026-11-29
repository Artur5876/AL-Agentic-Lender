import json

from llm.client import LLMResult
from research.search import SearchHit

CALM_HITS = [
    SearchHit("ECB rates", "https://ecb.example/rates", "The deposit facility rate is 2.00%.", "Oct 30, 2026"),
    SearchHit("CBI rates", "https://cbi.example/rates", "New mortgage rates averaged 3.85% in September.", None),
    SearchHit("CSO RPPI", "https://cso.example/rppi", "Prices rose by 6.5% in the year to September.", "Nov 12, 2026"),
]
CALM_CLAIMS = {"figures": {"ecb_deposit_rate": {"value": 2.0, "result": 1},
                           "irish_mortgage_rate": {"value": 3.85, "result": 2},
                           "house_price_growth": {"value": 6.5, "result": 3}}}


def fake_search(hits=None):
    if hits is None:
        hits = CALM_HITS
    queue, queries = list(hits), []

    def search(query):
        queries.append(query)
        return [queue.pop(0)] if queue else []

    return search, queries


def fake_llm(*answers):
    queue = list(answers)
    calls = []

    def llm(agent, system, user, json_mode=False):
        calls.append({"agent": agent, "system": system, "user": user, "json_mode": json_mode})
        answer = queue.pop(0)
        if isinstance(answer, Exception):
            raise answer
        text = answer if isinstance(answer, str) else json.dumps(answer)
        return LLMResult(text=text, model="fake-model", provider="fake", latency_s=0.1)

    return llm, calls


def agent_llm(answers: dict):
    calls = []

    def llm(agent, system, user, json_mode=False):
        calls.append(str(agent))
        answer = answers[str(agent)]
        if isinstance(answer, Exception):
            raise answer
        text = answer if isinstance(answer, str) else json.dumps(answer)
        return LLMResult(text=text, model=f"fake-{agent}", provider="fake", latency_s=0.1)

    return llm, calls
