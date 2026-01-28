import argparse
import os
import sys
from typing import List, Optional

import requests
import xml.etree.ElementTree as ET

from .core import (
    Candidate,
    append_bibtex,
    dedupe_candidates,
    extract_doi,
    extract_key,
    fetch_bibtex_from_arxiv,
    fetch_bibtex_from_doi,
    format_candidate,
    load_existing_identifiers,
    search_arxiv,
    search_crossref,
    search_openalex,
)


def choose_candidate(candidates: List[Candidate], non_interactive: bool) -> Optional[Candidate]:
    if not candidates:
        return None
    if non_interactive or len(candidates) == 1:
        return candidates[0]

    print("\n候选结果：")
    for idx, c in enumerate(candidates, start=1):
        print(format_candidate(idx, c))

    while True:
        try:
            choice = input(f"\n请选择 (1-{len(candidates)}), 0 取消: ").strip()
            if not choice:
                continue
            if choice == "0":
                return None
            num = int(choice)
            if 1 <= num <= len(candidates):
                return candidates[num - 1]
        except ValueError:
            pass
        print("输入无效，请重试。")


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="bxa",
        description="Search by paper title and append BibTeX to a .bib file.",
    )
    parser.add_argument("title", nargs="+", help="Paper title to search")
    parser.add_argument("--bib", default="references.bib", help="Target .bib file path")
    parser.add_argument("--limit", type=int, default=5, help="Max results per source")
    parser.add_argument("--non-interactive", action="store_true", help="Auto-select the first result")
    parser.add_argument("--no-crossref", action="store_true", help="Disable Crossref search")
    parser.add_argument("--no-arxiv", action="store_true", help="Disable arXiv search")
    parser.add_argument("--no-openalex", action="store_true", help="Disable OpenAlex search")
    parser.add_argument("--timeout", type=float, default=10.0, help="HTTP timeout in seconds")
    parser.add_argument("--mailto", default=os.environ.get("CROSSREF_MAILTO"), help="Crossref mailto")
    parser.add_argument("--dry-run", action="store_true", help="Print BibTeX without writing")

    args = parser.parse_args()
    title = " ".join(args.title).strip()
    if not title:
        print("标题为空。", file=sys.stderr)
        return 1

    if args.no_crossref and args.no_arxiv and args.no_openalex:
        print("已禁用所有数据源。", file=sys.stderr)
        return 1

    candidates: List[Candidate] = []

    if not args.no_crossref:
        try:
            candidates.extend(search_crossref(title, args.limit, args.mailto, args.timeout))
        except requests.RequestException as exc:
            print(f"Crossref 查询失败: {exc}", file=sys.stderr)

    if not args.no_arxiv:
        try:
            candidates.extend(search_arxiv(title, args.limit, args.timeout))
        except requests.RequestException as exc:
            print(f"arXiv 查询失败: {exc}", file=sys.stderr)
        except ET.ParseError as exc:
            print(f"arXiv 解析失败: {exc}", file=sys.stderr)

    if not args.no_openalex:
        try:
            candidates.extend(search_openalex(title, args.limit, args.mailto, args.timeout))
        except requests.RequestException as exc:
            print(f"OpenAlex 查询失败: {exc}", file=sys.stderr)

    candidates = dedupe_candidates(candidates)

    if not candidates:
        print("没有找到候选结果。", file=sys.stderr)
        return 1

    selected = choose_candidate(candidates, args.non_interactive)
    if selected is None:
        print("已取消。")
        return 0

    try:
        if selected.doi:
            bibtex = fetch_bibtex_from_doi(selected.doi, args.timeout)
        elif selected.arxiv_id:
            bibtex = fetch_bibtex_from_arxiv(selected.arxiv_id, args.timeout)
        else:
            print("没有 DOI 或 arXiv ID，无法获取 BibTeX。", file=sys.stderr)
            return 1
    except requests.RequestException as exc:
        print(f"获取 BibTeX 失败: {exc}", file=sys.stderr)
        return 1

    new_doi = extract_doi(bibtex)
    new_key = extract_key(bibtex)

    existing_dois, existing_keys = load_existing_identifiers(args.bib)

    if new_doi and new_doi.lower() in existing_dois:
        print("该 DOI 已存在，未写入。")
        return 0

    if not new_doi and new_key and new_key in existing_keys:
        print("该 BibTeX key 已存在，未写入。")
        return 0

    if not new_doi and not new_key:
        print("未检测到 BibTeX key，可能无法去重。", file=sys.stderr)

    if args.dry_run:
        print(bibtex)
        return 0

    append_bibtex(args.bib, bibtex)
    print(f"已写入: {args.bib}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
