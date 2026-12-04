from ai_scholar.services.paper_service import PaperService


def make_provider(papers):
    def provider(query, limit, min_year=None, max_year=None):
        return [dict(p) for p in papers]
    return provider


def failing_provider(query, limit, min_year=None, max_year=None):
    raise RuntimeError("provider down")


PAPERS_A = [
    {"title": "Deep Learning Basics", "authors": "A", "abstract": "deep learning intro", "year": 2020, "citations": 50, "url": "u1"},
    {"title": "Old Neural Nets", "authors": "B", "abstract": "neural networks", "year": 2005, "citations": 10, "url": "u2"},
]
PAPERS_B = [
    {"title": "deep learning basics", "authors": "A", "abstract": "duplicate", "year": 2020, "citations": 5, "url": "u3"},
    {"title": "Deep Learning Advances", "authors": "C", "abstract": "deep learning advances", "year": 2023, "citations": 200, "url": "u4"},
]


def make_service(providers):
    return PaperService(providers, ai_provider=None, ranking_provider=None)


def test_aggregate_dedupes_and_ranks_by_citations():
    svc = make_service({"semantic_scholar": make_provider(PAPERS_A), "crossref": make_provider(PAPERS_B)})
    result = svc.aggregate_and_rank_papers("deep learning", 10, 5, "citations")
    titles = [p.title.lower() for p in result.papers]
    assert titles.count("deep learning basics") == 1
    assert result.papers[0].citations >= result.papers[-1].citations
    assert set(result.backends_used) <= {"semantic_scholar", "crossref"}


def test_aggregate_survives_failing_provider():
    svc = make_service({"semantic_scholar": failing_provider, "crossref": make_provider(PAPERS_B)})
    result = svc.aggregate_and_rank_papers("deep learning", 10, 5, "citations")
    assert result.papers
    assert "semantic_scholar" not in result.backends_used


def test_aggregate_with_no_results_is_empty():
    svc = make_service({"crossref": make_provider([])})
    result = svc.aggregate_and_rank_papers("deep learning", 10, 5, "citations")
    assert result.papers == []
    assert result.total_found == 0


def test_aggregate_year_filter():
    svc = make_service({"crossref": make_provider(PAPERS_A + PAPERS_B)})
    result = svc.aggregate_and_rank_papers("deep learning", 10, 10, "citations", min_year=2015)
    assert result.papers
    assert all(int(p.year) >= 2015 for p in result.papers)


def test_compare_papers():
    svc = make_service({})
    out = svc.compare_papers(PAPERS_A, ["citations", "year", "relevance"])
    assert out["comparison_matrix"]["citations"]["highest"]["citations"] == 50
    assert out["comparison_matrix"]["year"]["newest"]["year"] == 2020
    assert "relevance" in out["comparison_matrix"]
