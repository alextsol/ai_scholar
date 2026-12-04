import csv
import io
import re
import unicodedata
from typing import Any, Dict, Iterable, List

CSV_COLUMNS = ["title", "authors", "year", "venue", "doi", "url", "citations", "source", "abstract"]

_BIBTEX_ESCAPES = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "&": r"\&", "%": r"\%",
                   "$": r"\$", "#": r"\#", "_": r"\_"}
_PLACEHOLDER_VALUES = {"", "n/a", "unknown", "unknown year", "no authors", "no title", "none"}


def _clean(value: Any) -> str:
    text = "" if value is None else str(value).strip()
    return "" if text.lower() in _PLACEHOLDER_VALUES else text


def _csv_safe(text: str) -> str:
    """Stop spreadsheet apps from running a cell that starts like a formula."""
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def papers_to_csv(papers: Iterable[Dict[str, Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_COLUMNS)
    for paper in papers:
        writer.writerow([_csv_safe(_clean(paper.get(column))) for column in CSV_COLUMNS])
    return buffer.getvalue()


def _bibtex_escape(text: str) -> str:
    return "".join(_BIBTEX_ESCAPES.get(ch, ch) for ch in text)


def _cite_key(paper: Dict[str, Any], used: set) -> str:
    authors = _clean(paper.get("authors"))
    first_author = re.split(r",| and ", authors)[0].strip() if authors else ""
    surname = first_author.split()[-1] if first_author else "paper"
    surname = unicodedata.normalize("NFKD", surname).encode("ascii", "ignore").decode()
    first_word = re.sub(r"\W", "", _clean(paper.get("title")).split(" ")[0]) if _clean(paper.get("title")) else ""
    base = re.sub(r"\W", "", surname).lower() + _clean(paper.get("year")) + first_word.lower()
    key, n = base or "paper", 1
    while key in used:
        n += 1
        key = f"{base}{n}"
    used.add(key)
    return key


def papers_to_bibtex(papers: Iterable[Dict[str, Any]]) -> str:
    used: set = set()
    entries: List[str] = []
    for paper in papers:
        fields = {
            "title": _clean(paper.get("title")),
            "author": " and ".join(a.strip() for a in re.split(r",| and ", _clean(paper.get("authors"))) if a.strip()),
            "year": _clean(paper.get("year")),
            "journal": _clean(paper.get("venue")),
            "doi": _clean(paper.get("doi")),
            "url": _clean(paper.get("url")),
            "abstract": _clean(paper.get("abstract")),
        }
        body = ",\n".join(
            f"  {name} = {{{_bibtex_escape(value) if name not in ('doi', 'url') else value}}}"
            for name, value in fields.items() if value
        )
        entries.append(f"@article{{{_cite_key(paper, used)},\n{body}\n}}")
    return "\n\n".join(entries) + ("\n" if entries else "")


EXPORTERS = {
    "csv": (papers_to_csv, "text/csv; charset=utf-8", "csv"),
    "bibtex": (papers_to_bibtex, "application/x-bibtex; charset=utf-8", "bib"),
}
