from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass

import httpx

SERPER_URL = "https://google.serper.dev/search"
API_KEY_ENV = "AL_SERPER_API_KEY"
TIMEOUT_S = 10.0


class SearchError(RuntimeError):
    """Web search failed: no key, network error or an answer we cannot read."""


@dataclass(frozen=True)
class SearchHit:
    title: str
    link: str
    snippet: str
    date: str | None


Search = Callable[[str], list[SearchHit]]


def serper_search(query: str, *, num: int = 5) -> list[SearchHit]:
    key = os.environ.get(API_KEY_ENV)
    if not key:
        raise SearchError(f"{API_KEY_ENV} is not set")
    try:
        response = httpx.post(SERPER_URL, json={"q": query, "gl": "ie", "num": num},
                              headers={"X-API-KEY": key}, timeout=TIMEOUT_S)
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError) as e:
        raise SearchError(f"search failed: {e}") from None
    if not isinstance(data, dict):
        raise SearchError("search answer is not a JSON object")
    return [SearchHit(o.get("title", ""), o["link"], o["snippet"], o.get("date"))
            for o in data.get("organic", []) if o.get("link") and o.get("snippet")]