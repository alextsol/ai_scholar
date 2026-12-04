import pytest

from ai_scholar.services.service_factory import service_factory


@pytest.mark.parametrize("path", ["/", "/search", "/history", "/api/user-stats", "/search/history"])
def test_pages_require_login(client, path):
    resp = client.get(path)
    assert resp.status_code == 302
    assert "/auth/login" in resp.headers["Location"]


@pytest.mark.parametrize("path", ["/", "/search", "/history", "/api/user-stats", "/search/history", "/auth/profile"])
def test_pages_load_when_logged_in(logged_in_client, path):
    assert logged_in_client.get(path).status_code == 200


def test_login_rejects_bad_password(client):
    resp = client.post("/auth/login", data={"username": "tester", "password": "wrong"})
    assert resp.status_code == 200


@pytest.mark.parametrize("body", [{"query": "ab"}, {}])
def test_search_api_validation(logged_in_client, body):
    resp = logged_in_client.post("/search/api", json=body)
    assert resp.status_code == 400
    assert resp.get_json()["error"] is True


def test_search_api_success(logged_in_client, monkeypatch):
    from ai_scholar.models.search_result import SearchResult

    search_service = service_factory.get_search_service()
    fake = SearchResult(papers=[{"title": "T"}], query="transformers", total_found=1,
                        processing_time=0.1, ranking_mode="none", backends_used=["arxiv"])
    monkeypatch.setattr(search_service, "search_papers", lambda req: fake)
    resp = logged_in_client.post("/search/api", json={"query": "transformers", "backend": "arxiv"})
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["success"] is True
    assert body["total_count"] == 1
    assert body["backend_used"] == "arxiv"


def test_aggregate_validation(logged_in_client):
    assert logged_in_client.post("/papers/aggregate", json={"query": "  "}).status_code == 400
    assert logged_in_client.post("/papers/aggregate", json={}).status_code == 400


def test_compare_requires_two_papers(logged_in_client):
    resp = logged_in_client.post("/papers/compare", json={"papers": [{"title": "a"}]})
    assert resp.status_code == 400


def test_compare_success(logged_in_client):
    papers = [{"title": "a", "citations": 3, "year": 2020}, {"title": "bb", "citations": 9, "year": 2021}]
    resp = logged_in_client.post("/papers/compare", json={"papers": papers})
    assert resp.status_code == 200
    assert resp.get_json()["success"] is True
