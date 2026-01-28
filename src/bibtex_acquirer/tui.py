import argparse
import os
import re
import sys
from typing import List, Optional

import requests
import xml.etree.ElementTree as ET

try:
    from simple_term_menu import TerminalMenu
except Exception:  # pragma: no cover - optional dependency handling
    TerminalMenu = None

try:
    import pyperclip
except Exception:  # pragma: no cover - optional dependency handling
    pyperclip = None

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

DOI_INPUT_RE = re.compile(r"10\.\d{4,9}/\S+", re.IGNORECASE)


def normalize_doi_input(text: str) -> Optional[str]:
    cleaned = text.strip()
    if not cleaned:
        return None
    cleaned = re.sub(r"^doi\s*:\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^https?://(dx\.)?doi\.org/", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.strip()
    return cleaned if DOI_INPUT_RE.search(cleaned) else None


def choose_candidate_menu(candidates: List[Candidate]) -> Optional[Candidate]:
    if not candidates:
        return None
    lines = [format_candidate(i + 1, c) for i, c in enumerate(candidates)]

    if TerminalMenu is None:
        print("\n候选结果：")
        for line in lines:
            print(line)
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

    menu = TerminalMenu(lines, title="请选择条目 (回车确认, Esc 取消)")
    idx = menu.show()
    if idx is None:
        return None
    return candidates[idx]


def copy_to_clipboard(text: str) -> bool:
    if pyperclip is None:
        return False
    try:
        pyperclip.copy(text)
        return True
    except Exception:
        return False


def confirm_action(prompt: str) -> bool:
    while True:
        answer = input(prompt).strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no", ""):
            return False
        print("请输入 y/n。")


def write_bibtex_if_needed(bibtex: str, bib_path: str) -> bool:
    new_doi = extract_doi(bibtex)
    new_key = extract_key(bibtex)

    existing_dois, existing_keys = load_existing_identifiers(bib_path)

    if new_doi and new_doi.lower() in existing_dois:
        print("该 DOI 已存在，未写入。")
        return False

    if not new_doi and new_key and new_key in existing_keys:
        print("该 BibTeX key 已存在，未写入。")
        return False

    if not new_doi and not new_key:
        print("未检测到 BibTeX key，可能无法去重。", file=sys.stderr)

    append_bibtex(bib_path, bibtex)
    print(f"已写入: {bib_path}")
    return True


def print_welcome(
    output: str,
    bib_path: str,
    use_crossref: bool,
    use_arxiv: bool,
    use_openalex: bool,
) -> None:
    print("=" * 54)
    print("bibtex-acquirer 交互模式 (bxa-ui)")
    print("输入论文标题或 DOI，选择匹配项并获取 BibTeX")
    print("空行回车退出")
    print("=" * 54)
    source_info = []
    if use_crossref:
        source_info.append("Crossref")
    if use_arxiv:
        source_info.append("arXiv")
    if use_openalex:
        source_info.append("OpenAlex")
    print(f"数据源: {', '.join(source_info) if source_info else '无'}")
    if output == "bib":
        print(f"输出: 写入 .bib ({bib_path})")
    elif output == "clipboard":
        print("输出: 剪贴板")
    else:
        print("输出: 终端打印")
    print()


def handle_query(
    query: str,
    limit: int,
    mailto: Optional[str],
    timeout: float,
    use_crossref: bool,
    use_arxiv: bool,
    use_openalex: bool,
    output: str,
    bib_path: str,
    confirm: bool,
) -> None:
    doi = normalize_doi_input(query)
    bibtex = None

    if doi:
        try:
            bibtex = fetch_bibtex_from_doi(doi, timeout)
        except requests.RequestException as exc:
            print(f"获取 DOI BibTeX 失败: {exc}", file=sys.stderr)
            return
    else:
        candidates: List[Candidate] = []
        if use_crossref:
            try:
                candidates.extend(search_crossref(query, limit, mailto, timeout))
            except requests.RequestException as exc:
                print(f"Crossref 查询失败: {exc}", file=sys.stderr)
        if use_arxiv:
            try:
                candidates.extend(search_arxiv(query, limit, timeout))
            except requests.RequestException as exc:
                print(f"arXiv 查询失败: {exc}", file=sys.stderr)
            except ET.ParseError as exc:
                print(f"arXiv 解析失败: {exc}", file=sys.stderr)
        if use_openalex:
            try:
                candidates.extend(search_openalex(query, limit, mailto, timeout))
            except requests.RequestException as exc:
                print(f"OpenAlex 查询失败: {exc}", file=sys.stderr)

        candidates = dedupe_candidates(candidates)
        if not candidates:
            print("没有找到候选结果。", file=sys.stderr)
            return

        selected = choose_candidate_menu(candidates)
        if selected is None:
            print("已取消。")
            return

        try:
            if selected.doi:
                bibtex = fetch_bibtex_from_doi(selected.doi, timeout)
            elif selected.arxiv_id:
                bibtex = fetch_bibtex_from_arxiv(selected.arxiv_id, timeout)
            else:
                print("没有 DOI 或 arXiv ID，无法获取 BibTeX。", file=sys.stderr)
                return
        except requests.RequestException as exc:
            print(f"获取 BibTeX 失败: {exc}", file=sys.stderr)
            return

    if not bibtex:
        return

    print("\nBibTeX:")
    print(bibtex.strip())
    print()

    if output == "bib":
        if not confirm or confirm_action(f"写入 {bib_path}? [y/N]: "):
            write_bibtex_if_needed(bibtex, bib_path)
    elif output == "clipboard":
        if not confirm or confirm_action("复制到剪贴板? [y/N]: "):
            if copy_to_clipboard(bibtex):
                print("已复制到剪贴板。")
            else:
                print("复制失败：无法访问剪贴板。", file=sys.stderr)
    else:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="bxa-ui",
        description="Interactive TUI to search papers by title or DOI and get BibTeX.",
    )
    parser.add_argument("--bib", default="references.bib", help="Target .bib file path")
    parser.add_argument(
        "--output",
        choices=["bib", "clipboard", "stdout"],
        default="bib",
        help="Where to output BibTeX (default: bib)",
    )
    parser.add_argument("--limit", type=int, default=5, help="Max results per source")
    parser.add_argument("--no-crossref", action="store_true", help="Disable Crossref search")
    parser.add_argument("--no-arxiv", action="store_true", help="Disable arXiv search")
    parser.add_argument("--no-openalex", action="store_true", help="Disable OpenAlex search")
    parser.add_argument("--no-confirm", action="store_true", help="Skip confirm before output")
    parser.add_argument("--timeout", type=float, default=10.0, help="HTTP timeout in seconds")
    parser.add_argument("--mailto", default=os.environ.get("CROSSREF_MAILTO"), help="Crossref mailto")

    args = parser.parse_args()

    if args.no_crossref and args.no_arxiv and args.no_openalex:
        print("已禁用所有数据源。", file=sys.stderr)
        return 1

    use_crossref = not args.no_crossref
    use_arxiv = not args.no_arxiv
    use_openalex = not args.no_openalex

    print_welcome(args.output, args.bib, use_crossref, use_arxiv, use_openalex)

    while True:
        try:
            query = input("请输入文献标题或 DOI (空行退出): ").strip()
        except (KeyboardInterrupt, EOFError):
            print()
            break
        if not query:
            break

        handle_query(
            query=query,
            limit=args.limit,
            mailto=args.mailto,
            timeout=args.timeout,
            use_crossref=use_crossref,
            use_arxiv=use_arxiv,
            use_openalex=use_openalex,
            output=args.output,
            bib_path=args.bib,
            confirm=not args.no_confirm,
        )
        print()

    print("已退出。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
