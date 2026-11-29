import httpx
import pytest

from research import search as search_module
from research.search import SearchError, serper_search

REQUEST = httpx.Request("POST", search_module.SERPER_URL)


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("AL_SERPER_API_KEY", "test-key")


def fake_post(answer, sent=None):
    def post(url, **kwargs):
        if sent is not None:
            sent.append({"url": url, **kwargs})
        if isinstance(answer, Exception):
            raise answer
        return answer
    return post


def test_missing_key_is_a_search_error(monkeypatch):
    monkeypatch.delenv("AL_SERPER_API_KEY")
    with pytest.raises(SearchError, match="AL_SERPER_API_KEY"):
        serper_search("ecb rate")


def test_hits_keep_link_snippet_and_date(monkeypatch):
    sent = []
    body = {"organic": [
        {"title": "ECB", "link": "https://ecb.example", "snippet": "Rate 2.00%", "date": "Oct 30, 2026"},
        {"title": "No snippet", "link": "https://x.example"},
    ]}
    monkeypatch.setattr(search_module.httpx, "post",
                        fake_post(httpx.Response(200, json=body, request=REQUEST), sent))
    hits = serper_search("ecb rate")
    assert [h.link for h in hits] == ["https://ecb.example"]
    assert hits[0].date == "Oct 30, 2026"
    assert sent[0]["headers"]["X-API-KEY"] == "test-key"
    assert sent[0]["json"]["gl"] == "ie"


@pytest.mark.parametrize("answer", [
    httpx.Response(500, request=REQUEST),
    httpx.ConnectError("no network"),
    httpx.Response(200, content=b"not json", request=REQUEST),
    httpx.Response(200, json=[1, 2], request=REQUEST),
])
def test_failures_become_search_errors(monkeypatch, answer):
    monkeypatch.setattr(search_module.httpx, "post", fake_post(answer))
    with pytest.raises(SearchError):
        serper_search("ecb rate")