import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import List, Optional, Tuple

import requests

DOI_RE = re.compile(r"doi\s*=\s*[{\"]([^}\"]+)", re.IGNORECASE)
KEY_RE = re.compile(r"@\w+\s*{\s*([^,\s]+)", re.IGNORECASE)

CROSSREF_API = "https://api.crossref.org/works"
ARXIV_API = "https://export.arxiv.org/api/query"
OPENALEX_API = "https://api.openalex.org/works"


@dataclass
class Candidate:
    source: str
    title: str
    authors: List[str]
    year: Optional[str]
    venue: Optional[str]
    doi: Optional[str]
    arxiv_id: Optional[str]


def normalize_title(title: str) -> str:
    return re.sub(r"\s+", " ", title.strip().lower())


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def normalize_doi(doi: str) -> str:
    cleaned = doi.strip()
    cleaned = re.sub(r"^https?://(dx\.)?doi\.org/", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^doi\s*:\s*", "", cleaned, flags=re.IGNORECASE)
    return cleaned


def format_authors(authors: List[str], max_names: int = 3) -> str:
    if not authors:
        return ""
    shown = authors[:max_names]
    tail = " et al." if len(authors) > max_names else ""
    return ", ".join(shown) + tail


def format_candidate(idx: int, c: Candidate) -> str:
    parts = []
    if c.authors:
        parts.append(format_authors(c.authors))
    if c.year:
        parts.append(str(c.year))
    if c.venue:
        parts.append(c.venue)
    meta = " • ".join([p for p in parts if p])

    id_bits = []
    if c.doi:
        id_bits.append(f"DOI: {c.doi}")
    if c.arxiv_id and not c.doi:
        id_bits.append(f"arXiv: {c.arxiv_id}")
    id_text = " | ".join(id_bits)

    if c.source == "crossref":
        prefix = "[C]"
    elif c.source == "arxiv":
        prefix = "[A]"
    elif c.source == "openalex":
        prefix = "[O]"
    else:
        prefix = "[?]"
    line = f"{idx}) {prefix} {c.title}"
    if meta:
        line += f" — {meta}"
    if id_text:
        line += f" ({id_text})"
    return line


def search_crossref(title: str, limit: int, mailto: Optional[str], timeout: float) -> List[Candidate]:
    params = {
        "query.title": title,
        "rows": limit,
        "select": "DOI,title,author,issued,container-title,type,published-print,published-online",
    }
    if mailto:
        params["mailto"] = mailto

    headers = {"User-Agent": f"bibtex-acquirer/0.1 (mailto:{mailto or 'unknown'})"}
    resp = requests.get(CROSSREF_API, params=params, headers=headers, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()

    items = data.get("message", {}).get("items", [])
    results: List[Candidate] = []
    for it in items:
        title_list = it.get("title") or []
        paper_title = clean_text(title_list[0]) if title_list else ""
        if not paper_title:
            continue

        authors = []
        for a in it.get("author", []):
            given = a.get("given", "").strip()
            family = a.get("family", "").strip()
            if family and given:
                authors.append(f"{family} {given}")
            elif family:
                authors.append(family)
            elif given:
                authors.append(given)

        year = None
        for field in ("issued", "published-print", "published-online"):
            block = it.get(field)
            if block and block.get("date-parts"):
                year = str(block["date-parts"][0][0])
                break

        venue_list = it.get("container-title") or []
        venue = clean_text(venue_list[0]) if venue_list else None

        results.append(
            Candidate(
                source="crossref",
                title=paper_title,
                authors=authors,
                year=year,
                venue=venue,
                doi=normalize_doi(it.get("DOI")) if it.get("DOI") else None,
                arxiv_id=None,
            )
        )
    return results


def search_arxiv(title: str, limit: int, timeout: float) -> List[Candidate]:
    params = {
        "search_query": f'ti:"{title}"',
        "start": 0,
        "max_results": limit,
    }
    headers = {"User-Agent": "bibtex-acquirer/0.1"}
    resp = requests.get(ARXIV_API, params=params, headers=headers, timeout=timeout)
    resp.raise_for_status()

    root = ET.fromstring(resp.text)
    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "arxiv": "http://arxiv.org/schemas/atom",
    }

    results: List[Candidate] = []
    for entry in root.findall("atom:entry", ns):
        title_el = entry.find("atom:title", ns)
        paper_title = clean_text(title_el.text) if title_el is not None and title_el.text else ""
        if not paper_title:
            continue

        authors = []
        for a in entry.findall("atom:author", ns):
            name_el = a.find("atom:name", ns)
            if name_el is not None and name_el.text:
                authors.append(name_el.text.strip())

        published_el = entry.find("atom:published", ns)
        year = None
        if published_el is not None and published_el.text:
            year = published_el.text[:4]

        venue = "arXiv"
        journal_ref = entry.find("arxiv:journal_ref", ns)
        if journal_ref is not None and journal_ref.text:
            venue = clean_text(journal_ref.text)

        id_el = entry.find("atom:id", ns)
        arxiv_id = None
        if id_el is not None and id_el.text:
            arxiv_id = id_el.text.rstrip("/").rsplit("/", 1)[-1]

        doi_el = entry.find("arxiv:doi", ns)
        doi = normalize_doi(doi_el.text.strip()) if doi_el is not None and doi_el.text else None

        results.append(
            Candidate(
                source="arxiv",
                title=paper_title,
                authors=authors,
                year=year,
                venue=venue,
                doi=doi,
                arxiv_id=arxiv_id,
            )
        )
    return results


def search_openalex(title: str, limit: int, mailto: Optional[str], timeout: float) -> List[Candidate]:
    params = {
        "filter": f"title.search:{title}",
        "per-page": limit,
        "select": "display_name,authorships,publication_year,publication_date,primary_location,doi,ids",
    }
    if mailto:
        params["mailto"] = mailto

    headers = {"User-Agent": f"bibtex-acquirer/0.1 (mailto:{mailto or 'unknown'})"}
    resp = requests.get(OPENALEX_API, params=params, headers=headers, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()

    items = data.get("results", [])
    results: List[Candidate] = []
    for it in items:
        paper_title = clean_text(it.get("display_name", ""))
        if not paper_title:
            continue

        authors = []
        for auth in it.get("authorships", []):
            author = auth.get("author") or {}
            name = author.get("display_name", "").strip()
            if name:
                authors.append(name)

        year = it.get("publication_year")
        if not year:
            pub_date = it.get("publication_date", "")
            if pub_date:
                year = pub_date[:4]
        year = str(year) if year else None

        venue = None
        primary = it.get("primary_location") or {}
        source = primary.get("source") or {}
        venue_name = source.get("display_name")
        if venue_name:
            venue = clean_text(venue_name)

        doi_raw = it.get("doi") or (it.get("ids") or {}).get("doi")
        doi = normalize_doi(doi_raw) if doi_raw else None

        results.append(
            Candidate(
                source="openalex",
                title=paper_title,
                authors=authors,
                year=year,
                venue=venue,
                doi=doi,
                arxiv_id=None,
            )
        )
    return results


def dedupe_candidates(candidates: List[Candidate]) -> List[Candidate]:
    seen_doi = set()
    seen_arxiv = set()
    seen_title = set()
    unique: List[Candidate] = []
    for c in candidates:
        if c.doi:
            doi_key = c.doi.lower()
            if doi_key in seen_doi:
                continue
        else:
            doi_key = None

        arxiv_key = c.arxiv_id.lower() if c.arxiv_id else None
        title_key = normalize_title(c.title)

        if arxiv_key and arxiv_key in seen_arxiv:
            continue
        if title_key in seen_title and c.doi is None:
            continue

        if doi_key:
            seen_doi.add(doi_key)
        if arxiv_key:
            seen_arxiv.add(arxiv_key)
        seen_title.add(title_key)
        unique.append(c)
    return unique


def fetch_bibtex_from_doi(doi: str, timeout: float) -> str:
    url = f"https://doi.org/{doi}"
    headers = {"Accept": "application/x-bibtex; charset=utf-8"}
    resp = requests.get(url, headers=headers, timeout=timeout)
    resp.raise_for_status()
    return resp.text.strip()


def extract_bibtex_from_html(text: str) -> str:
    match = re.search(r"<pre[^>]*>(.*?)</pre>", text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    match = re.search(r"<textarea[^>]*>(.*?)</textarea>", text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return text.strip()


def fetch_bibtex_from_arxiv(arxiv_id: str, timeout: float) -> str:
    url = f"https://arxiv.org/bibtex/{arxiv_id}"
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    return extract_bibtex_from_html(resp.text)


def extract_doi(bibtex: str) -> Optional[str]:
    match = DOI_RE.search(bibtex)
    return match.group(1).strip() if match else None


def extract_key(bibtex: str) -> Optional[str]:
    match = KEY_RE.search(bibtex)
    return match.group(1).strip() if match else None


def load_existing_identifiers(bib_path: str) -> Tuple[set, set]:
    if not os.path.exists(bib_path):
        return set(), set()

    with open(bib_path, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()

    dois = {d.lower() for d in DOI_RE.findall(content)}
    keys = {k for k in KEY_RE.findall(content)}
    return dois, keys


def append_bibtex(bib_path: str, bibtex: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(bib_path)), exist_ok=True)

    needs_newline = False
    if os.path.exists(bib_path):
        size = os.path.getsize(bib_path)
        if size > 0:
            with open(bib_path, "rb") as f:
                f.seek(-1, os.SEEK_END)
                needs_newline = f.read(1) != b"\n"

    with open(bib_path, "a", encoding="utf-8") as f:
        if needs_newline:
            f.write("\n")
        f.write(bibtex.strip())
        f.write("\n")
