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

def test_duplicate_is_merged_by_doi_and_title_punctuation():
    from ai_scholar.utils.paper_processing_utils import PaperProcessingUtils
    papers = [
        {"title": "Graph Networks: A Survey", "citations": 'N/A', "abstract": "", "doi": "10.1/abc"},
        {"title": "graph networks - a survey", "citations": 40, "abstract": "has abstract", "doi": ""},
        {"title": "Different title entirely", "citations": 1, "doi": "https://doi.org/10.1/ABC"},
    ]
    unique = PaperProcessingUtils.remove_duplicates(papers)
    assert len(unique) == 1
    assert unique[0]["citations"] == 40 and unique[0]["abstract"] == "has abstract"


def test_repeat_search_is_served_from_cache_but_ai_fallback_is_not_cached():
    calls = []

    def counting(query, limit, min_year=None, max_year=None):
        calls.append(1)
        return [dict(p) for p in PAPERS_A]

    svc = make_service({"crossref": counting})
    svc.aggregate_and_rank_papers("deep learning", 10, 5, "citations")
    svc.aggregate_and_rank_papers("Deep Learning ", 10, 5, "citations")
    assert len(calls) == 1

    class BrokenAI:
        def rank_papers(self, *a, **k):
            raise RuntimeError("down")

    ai_svc = PaperService({"crossref": counting}, ai_provider=BrokenAI(), ranking_provider=None)
    ai_svc.aggregate_and_rank_papers("deep learning", 10, 5, "ai")
    ai_svc.aggregate_and_rank_papers("deep learning", 10, 5, "ai")
    assert len(calls) == 3
