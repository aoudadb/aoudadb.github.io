#!/usr/bin/env python3
"""The comparison page rests on what the other products document: this fails when a statement in _data/compare.yml has no source.

    python3 scripts/check-compare.py [--root DIR] [--fetch]

Always:
- `read` is a day, not in the future; every group has its products, rows, what they do better, and when to choose either;
- a statement about another product has its text, a url under that product's `sources`, and a quote or what was `not_found`;
- a statement about Aouda has its text and a url on this site (check-anchors.py checks that the page and its anchor are there);
- "choose something else if" still names every case in REQUIRED;
- nothing, in the data or in compare.md's own text, says what positioning may not say (check-positioning.py's list) or claims a speed;
- compare.md shows the day the sources were read.

With --fetch (needs the network, so not in scripts/ci.sh): every source is read again, and a quote that is no longer on its page is
reported. Run it before the page is published and whenever `read` moves.

Standard library only; YAML is read by the ruby that builds the site."""
from __future__ import annotations

import argparse
import datetime
import html
import importlib.util
import os
import re
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REQUIRED = ("sql-and-bi", "python-notebooks", "managed-cloud", "full-text-search", "scale-out", "transactions")
MIN_WORDS = 3
UNMEASURED = re.compile(r"\b(faster|slower|cheaper|quicker|outperforms?|\d+(\.\d+)?\s?(x|ms|µs)\b)", re.IGNORECASE)
AGENT = "Mozilla/5.0 (compatible; docs-check/1.0)"


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


positioning = _load("check_positioning_for_compare", "check-positioning.py")


def _empty(value) -> bool:
    return value is None or str(value).strip() == ""


def sourced(data: dict):
    """(where, product id, statement) for every statement about another product."""
    for e in data.get("choose_something_else") or []:
        for i in e.get("instead") or []:
            yield f"choose_something_else {e.get('id')}", i.get("product"), i
    for g in data.get("groups") or []:
        for r in g.get("rows") or []:
            for product, cell in (r.get("cells") or {}).items():
                yield f"{g.get('id')}, \"{r.get('label')}\"", product, cell
                for more in cell.get("also") or []:   # a second sentence the same cell rests on
                    yield f"{g.get('id')}, \"{r.get('label')}\" (also)", product, {"text": cell.get("text"), **more}
        for s in (g.get("better") or {}).get("sources") or []:
            yield f"{g.get('id')}, what it does better", s.get("product"), s


def check_data(data: dict, today: datetime.date | None = None) -> list[str]:
    out = []
    products = data.get("products") or {}
    try:
        if datetime.date.fromisoformat(str(data.get("read"))) > (today or datetime.date.today()):
            out.append(f"`read` is in the future: {data['read']}")
    except ValueError:
        out.append("no `read`: the day the sources were read, as YYYY-MM-DD")
    for id_, p in products.items():
        out += [f"product {id_}: no `{key}`" for key in ("name", "version", "sources") if not p.get(key)]

    others = data.get("choose_something_else") or []
    out += [f"choose_something_else: \"{id_}\" is gone" for id_ in REQUIRED if id_ not in [e.get("id") for e in others]]
    own = []
    for e in others:
        where = f"choose_something_else {e.get('id')}"
        out += [f"{where}: no `{key}`" for key in ("id", "when", "instead") if not e.get(key)]
        own.append((where, {"text": e.get("why"), "url": e.get("url")}))
    if not data.get("groups"):
        out.append("no groups")
    for g in data.get("groups") or []:
        where = f"group {g.get('id')}"
        out += [f"{where}: what they do better has no `{key}`" for key in ("text", "sources") if not (g.get("better") or {}).get(key)]
        out += [f"{where}: no `{key}`" for key in ("id", "title", "products", "intro", "rows", "choose_them", "choose_aouda") if not g.get(key)]
        for r in g.get("rows") or []:
            row = f"{g.get('id')}, \"{r.get('label')}\""
            own.append((row, r.get("aouda") or {}))
            if set(r.get("cells") or {}) != set(g.get("products") or []):
                out.append(f"{row}: its cells are not the group's products")
    for where, cell in own:
        if _empty(cell.get("text")):
            out.append(f"{where}: Aouda's side has no text")
        if not str(cell.get("url") or "").startswith("/"):
            out.append(f"{where}: Aouda's side has no page on this site")

    for where, product, cell in sourced(data):
        who = f"{where}: {product}"
        if product not in products:
            out.append(f"{who} is not in `products`")
            continue
        if _empty(cell.get("text")):
            out.append(f"{who}: no text")
        if not str(cell.get("url") or "").startswith(tuple(products[product].get("sources") or ["-"])):
            out.append(f"{who}: {cell.get('url') or 'no url'} is not the product's own page")
        if _empty(cell.get("quote")) == _empty(cell.get("not_found")):
            out.append(f"{who}: needs either the sentence it rests on (`quote`) or what was searched (`not_found`)")
        elif not _empty(cell.get("quote")) and len(cell["quote"].split()) < MIN_WORDS:
            out.append(f"{who}: \"{cell['quote']}\" is too short to carry a statement")

    quotes = {id(cell.get("quote")) for _, _, cell in sourced(data)}
    for text in positioning._strings(data):
        if id(text) in quotes or text.startswith("https://"):   # their words and addresses, not ours
            continue
        out += claims("compare.yml", text)
    return out


def claims(where: str, text: str) -> list[str]:
    """What our own words may not say on this page."""
    return positioning.forbidden(where, text) + [
        f"{where}: says \"{m.group(0)}\" (nothing here was measured)" for m in UNMEASURED.finditer(text)]


def check_page(text: str) -> list[str]:
    """compare.md as written: its own sentences are held to the data's rules."""
    return claims("compare.md", text) + ([] if "{{ c.read }}" in text else ["compare.md: does not show the day the sources were read"])


def plain(text: str) -> str:
    """A page or a quote as bare words: no tags, no markdown marks, straight quotes, single spaces."""
    text = re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1>", " ", text)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    for curly, straight in (("\u2018", "'"), ("\u2019", "'"), ("\u201c", '"'), ("\u201d", '"'), ("\u200b", "")):
        text = text.replace(curly, straight)
    text = re.sub(r"[`*\\]", "", text)
    return re.sub(r"\s+([,.;:!?)])", r"\1", re.sub(r"\s+", " ", text)).strip()


def fetch(url: str) -> str:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=40) as answer:
        return answer.read().decode("utf-8", "replace")


def check_sources(data: dict, read=fetch) -> tuple[list[str], int]:
    """What is wrong with the sources, and how many quotes were looked for."""
    out, pages, looked = [], {}, 0
    for where, product, cell in sourced(data):
        url = cell["url"]
        if url not in pages:
            try:
                pages[url] = plain(read(url)).lower()
            except (OSError, urllib.error.URLError, ValueError) as e:
                pages[url] = None
                out.append(f"{url}: not read ({e})")
        if pages[url] is None or _empty(cell.get("quote")):
            continue
        looked += 1
        if plain(cell["quote"]).lower() not in pages[url]:
            out.append(f"{where}: {product}: \"{cell['quote']}\" is not on {url}")
    return out, looked


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=os.path.dirname(HERE))
    ap.add_argument("--fetch", action="store_true", help="read every source again and look for its quote")
    args = ap.parse_args(argv)
    data = positioning.read_yaml(os.path.join(args.root, "_data", "compare.yml"))
    problems = check_data(data)
    with open(os.path.join(args.root, "compare.md"), encoding="utf-8") as page:
        problems += check_page(page.read())
    said = f"{sum(1 for _ in sourced(data))} statements about other products, read {data.get('read')}"
    if args.fetch and not problems:
        problems, looked = check_sources(data)
        said += f"; {looked} quotes looked for on their pages today"
    for p in problems:
        print(p)
    print(f"check-compare: {len(problems)} problem(s) - {said}" if problems else f"check-compare: ok - {said}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
