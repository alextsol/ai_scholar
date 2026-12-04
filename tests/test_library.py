import re

from ai_scholar.utils.exporters import papers_to_bibtex, papers_to_csv

PAPER = {
    "title": "Attention Is All You Need", "authors": "Ashish Vaswani, Noam Shazeer",
    "year": 2017, "venue": "NeurIPS", "doi": "10.5555/3295222", "url": "https://x.org/p",
    "citations": 100, "source": "crossref", "abstract": "Transformers & more",
}


def test_csv_blanks_placeholders_and_neutralises_formulas():
    out = papers_to_csv([{**PAPER, "citations": "N/A", "title": "=cmd()"}])
    header, row = out.strip().splitlines()
    assert header.startswith("title,authors,year")
    assert row.startswith("'=cmd()")
    assert "N/A" not in row


def test_bibtex_entry_and_unique_keys():
    out = papers_to_bibtex([PAPER, PAPER])
    keys = re.findall(r"@article\{([^,]+),", out)
    assert len(keys) == 2 and keys[0] != keys[1]
    assert keys[0] == "shazeer2017attention" or keys[0].startswith("vaswani2017attention")
    assert "author = {Ashish Vaswani and Noam Shazeer}" in out
    assert r"Transformers \& more" in out


def test_export_posted_papers(logged_in_client):
    resp = logged_in_client.post("/export/csv", json={"papers": [PAPER]})
    assert resp.status_code == 200
    assert "attachment" in resp.headers["Content-Disposition"]
    assert "Attention Is All You Need" in resp.get_data(as_text=True)


def test_export_rejects_bad_input(logged_in_client):
    assert logged_in_client.post("/export/csv", json={"papers": []}).status_code == 400
    assert logged_in_client.post("/export/pdf", json={"papers": [PAPER]}).status_code == 400


def test_save_list_export_and_delete_paper(logged_in_client):
    first = logged_in_client.post("/library/save", json=PAPER).get_json()
    again = logged_in_client.post("/library/save", json=PAPER).get_json()
    assert first["success"] and not first["already_saved"]
    assert again["already_saved"] and again["id"] == first["id"]

    page = logged_in_client.get("/library").get_data(as_text=True)
    assert "Attention Is All You Need" in page
    assert "@article" in logged_in_client.get("/library/export/bibtex").get_data(as_text=True)

    assert logged_in_client.post(f"/library/delete/{first['id']}").status_code == 200
    assert logged_in_client.post(f"/library/delete/{first['id']}").status_code == 404


def test_save_requires_title(logged_in_client):
    assert logged_in_client.post("/library/save", json={"authors": "x"}).status_code == 400


def test_library_requires_login(client):
    assert client.get("/library").status_code == 302
    assert client.post("/library/save", json=PAPER).status_code == 302


def test_csrf_enforced_when_enabled(app, logged_in_client):
    app.config["WTF_CSRF_ENABLED"] = True
    try:
        assert logged_in_client.post("/history/clear").status_code == 400
        page = logged_in_client.get("/").get_data(as_text=True)
        token = re.search(r'name="csrf-token" content="([^"]+)"', page).group(1)
        resp = logged_in_client.post("/history/clear", headers={"X-CSRFToken": token})
        assert resp.status_code == 200
    finally:
        app.config["WTF_CSRF_ENABLED"] = False
