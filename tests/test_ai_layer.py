import json
from unittest.mock import MagicMock, patch

import pytest

from ai_scholar.providers.ai.failover_provider import FailoverAIProvider
from ai_scholar.providers.ai.openrouter_provider import OpenRouterProvider
from ai_scholar.providers.core_provider import COREProvider

PAPERS = [
    {"title": "Alpha deep learning study", "authors": "A", "year": 2020, "citations": 5, "abstract": "x"},
    {"title": "Beta graph networks survey", "authors": "B", "year": 2021, "citations": 9, "abstract": "y"},
]


def _fake(name, available=True, result=None, error=None):
    p = MagicMock()
    p.get_provider_name.return_value = name
    p.is_available.return_value = available
    if error:
        p.rank_papers.side_effect = error
    else:
        p.rank_papers.return_value = result
    return p


def test_failover_uses_next_provider_after_failure():
    bad = _fake("bad", error=RuntimeError("429"))
    good = _fake("good", result=[PAPERS[1]])
    assert FailoverAIProvider([bad, good]).rank_papers("q", PAPERS) == [PAPERS[1]]


def test_failover_skips_unavailable_and_raises_when_all_fail():
    skipped = _fake("off", available=False, result=[PAPERS[0]])
    failing = _fake("bad", error=RuntimeError("boom"))
    with pytest.raises(RuntimeError):
        FailoverAIProvider([skipped, failing]).rank_papers("q", PAPERS)
    skipped.rank_papers.assert_not_called()


def _response(status, payload=None):
    r = MagicMock()
    r.status_code = status
    r.json.return_value = payload or {}
    r.text = "err"
    return r


def test_openrouter_rate_limit_raises_and_marks_unavailable():
    provider = OpenRouterProvider("key", "m:free")
    with patch("requests.post", return_value=_response(429)):
        with pytest.raises(RuntimeError):
            provider.generate_content("hi")
    assert not provider.is_available()


def test_openrouter_ranks_papers_from_model_json():
    reply = json.dumps([{"title": PAPERS[1]["title"], "relevance_score": 9}])
    payload = {"choices": [{"message": {"content": reply}}]}
    provider = OpenRouterProvider("key", "m:free")
    with patch("requests.post", return_value=_response(200, payload)):
        ranked = provider.rank_papers("graphs", PAPERS, limit=1)
    assert ranked[0]["title"] == PAPERS[1]["title"]


def test_openrouter_unparseable_ranking_raises():
    payload = {"choices": [{"message": {"content": "no json here"}}]}
    provider = OpenRouterProvider("key", "m:free")
    with patch("requests.post", return_value=_response(200, payload)):
        with pytest.raises(RuntimeError):
            provider.rank_papers("q", PAPERS)


def test_core_returns_empty_on_rate_limit_and_parses_success():
    core = COREProvider("key")
    core.MIN_INTERVAL = 0
    limited = _response(429)
    limited.headers = {"Retry-After": "0"}
    with patch("requests.get", return_value=limited):
        assert core.search("machine learning", 5) == []

    ok = _response(200, {"results": [{"title": "A paper", "authors": [{"name": "Z"}],
                                      "yearPublished": 2022, "doi": "10.1/x"}]})
    with patch("requests.get", return_value=ok):
        result = core.search("machine learning", 5)
    assert result[0]["title"] == "A paper" and result[0]["url"] == "https://doi.org/10.1/x"
