"""Fetch the pages in sources.json and save cleaned text to corpus/<id>.md.

    python quitbot/fetch_corpus.py              # fetch every source with a URL
    python quitbot/fetch_corpus.py --only sf-cravings,nci-cessation

Only U.S. federal pages (smokefree.gov, cancer.gov, cdc.gov) are fetched: they
are public-domain works, so storing their text in the app is fine. Sources with
``"fetch": false`` (the 988 Lifeline entry) are written by hand in corpus/ and
never overwritten here.

Cleaning is a small stdlib HTML-to-markdown pass (no BeautifulSoup dependency):
keep the page's main-content region, drop nav/footer/scripts, turn headings and
list items into markdown. It is deliberately dumb; the output is checked in, so
read the diff after a re-fetch instead of trusting the parser.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = HERE / "sources.json"
CORPUS = HERE / "corpus"
UA = "Mozilla/5.0 (compatible; QuitTogether-corpus-builder/1.0)"

SKIP_TAGS = {"script", "style", "noscript", "nav", "footer", "header", "aside", "form", "svg", "button", "iframe"}
BLOCK = {"p", "div", "section", "article", "br", "tr", "table", "ul", "ol", "dl", "blockquote"}  # tr -> one line per row
HEAD = {"h1": "# ", "h2": "## ", "h3": "### ", "h4": "#### ", "h5": "#### ", "h6": "#### "}
# Boilerplate lines that survive the region filter on these sites.
JUNK = re.compile(
    r"^(share|print|email|facebook|twitter|x|linkedin|pinterest|tweet|back to top|"
    r"related resources?|on this page|en español|español|read more|learn more|"
    r"you are here|home|skip to main content|.*cookie.*|top of page)$",
    re.I,
)


class _Extractor(HTMLParser):
    """Collects text inside the first main-content-like element, as rough markdown."""

    def __init__(self, region_id: str | None):
        super().__init__(convert_charrefs=True)
        self.region_id = region_id
        self.depth_in_region = 0  # >0 while inside the content region
        self.skip = 0
        self.out: list[str] = []
        self.tag_stack: list[str] = []

    def _is_region(self, tag: str, attrs: dict) -> bool:
        if self.region_id:
            return attrs.get("id") == self.region_id
        return tag == "main" or attrs.get("id") in {"main-content", "main"} or attrs.get("role") == "main"

    def _in_cell(self, skip_top: bool = False) -> bool:
        """True inside a <td>/<th>; skip_top ignores the tag just pushed."""
        stack = self.tag_stack[:-1] if skip_top else self.tag_stack
        return any(t in ("td", "th") for t in stack)

    def handle_starttag(self, tag, attrs_list):
        attrs = dict(attrs_list)
        void = tag in {"br", "img", "hr", "meta", "link", "input"}
        if self.depth_in_region == 0:
            if self._is_region(tag, attrs) and not void:
                self.depth_in_region = 1
            return
        if not void:
            self.depth_in_region += 1
            self.tag_stack.append(tag)
        cls = attrs.get("class") or ""
        if tag in SKIP_TAGS or re.search(r"breadcrumb|share|social|sidebar|related|pager|visually-hidden|sr-only|skip-link", cls):
            if not void:
                self.skip += 1
                self.tag_stack[-1] = "__skip__" + tag
            return
        if self.skip:
            return
        if self._in_cell(skip_top=not void) and tag not in {"td", "th"}:
            self.out.append(" ")  # keep each table row on one line
        elif tag in HEAD:
            self.out.append("\n\n" + HEAD[tag])
        elif tag == "li":
            self.out.append("\n- ")
        elif tag in {"td", "th"}:
            self.out.append(" | ")
        elif tag in BLOCK:
            self.out.append("\n\n")

    def handle_endtag(self, tag):
        if self.depth_in_region == 0:
            return
        self.depth_in_region -= 1
        popped = self.tag_stack.pop() if self.tag_stack else ""
        if popped.startswith("__skip__"):
            self.skip -= 1
            return
        if not self.skip and (tag in HEAD or tag in BLOCK):
            self.out.append(" " if self._in_cell() else "\n\n")

    def handle_data(self, data):
        if self.depth_in_region and not self.skip:
            self.out.append(re.sub(r"\s+", " ", data))


def html_to_markdown(html: str, region_id: str | None = None) -> str:
    p = _Extractor(region_id)
    p.feed(html)
    text = "".join(p.out)
    lines = []
    for raw in text.split("\n"):
        line = re.sub(r" {2,}", " ", raw.strip())
        if line in {"-", "#", "##", "###", "####"} or JUNK.match(line.lstrip("#- ").strip()):
            continue
        lines.append(line)
    md = "\n".join(lines)
    # NCI fact sheets cite references inline as "(1, 2, 5)" or "(1–3)"; noise for retrieval.
    md = re.sub(r"\s\((?:\d+\s*[,\u2013\u2014-]?\s*)+\)", "", md)
    md = md.replace("\u00a0", " ")
    # Site promos and PDQ legal back-matter: not useful to a quitter, cut them.
    md = re.sub(r"Are you addicted to vaping\?\s*Take our quiz to find out\..*?\n\s*Start Here", "", md, flags=re.S)
    md = re.split(r"\n#+ About This PDQ Summary|\nQuit Notes\n", md)[0]
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip()


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def write_page(src: dict, body: str, fetched: str) -> Path:
    CORPUS.mkdir(exist_ok=True)
    path = CORPUS / f"{src['id']}.md"
    header = (
        f"---\nid: {src['id']}\ntitle: {src['title']}\nurl: {src['url']}\n"
        f"publisher: {src['publisher']}\nlicense: {src['license']}\nfetched: {fetched}\n---\n\n"
    )
    path.write_text(header + body + "\n", encoding="utf-8")
    return path


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--only", help="comma-separated source ids")
    p.add_argument("--min-words", type=int, default=80, help="treat shorter extractions as failures")
    args = p.parse_args()

    sources = json.loads(SOURCES.read_text(encoding="utf-8"))["sources"]
    only = set(args.only.split(",")) if args.only else None
    today = dt.date.today().isoformat()
    failed = []
    for src in sources:
        if only and src["id"] not in only:
            continue
        if not src.get("fetch", True):
            print(f"skip  {src['id']} (hand-written)")
            continue
        try:
            md = html_to_markdown(fetch(src["url"]), src.get("region_id"))
        except Exception as e:  # network, 403 bot walls, 404 after site moves
            failed.append((src["id"], str(e)))
            print(f"FAIL  {src['id']}: {e}", file=sys.stderr)
            continue
        n = len(md.split())
        if n < args.min_words:
            failed.append((src["id"], f"only {n} words extracted"))
            print(f"FAIL  {src['id']}: only {n} words", file=sys.stderr)
            continue
        write_page(src, md, today)
        print(f"ok    {src['id']} ({n} words)")
    if failed:
        print(f"\n{len(failed)} failed: " + ", ".join(i for i, _ in failed), file=sys.stderr)


if __name__ == "__main__":
    main()
