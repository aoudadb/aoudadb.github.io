#!/usr/bin/env python3
"""why-aouda.md says each claim with its limit and its measurements, and first who should not choose Aouda: this fails when it does not.

    python3 scripts/check-why.py [--root DIR] [--site DIR]

The sources (always; why-aouda.md and _data/why.yml):
- no figure is typed in either: a number reaches the page from _data/benchmarks.yml, benchmark_tables.yml, compare.yml or positioning.yml;
- neither says what positioning may not say, names what is private, or speaks of a cache (the claim about one is held);
- every cell of the comparison that why.yml names is there, every excerpt's table, column and row too, and no excerpt leaves a system out;
- every claim that is not held and has a section on the benchmarks page (`claim` of benchmarks.yml) is in `measured`, and no held one is.

The built page (with --site):
- "who should not choose" stands before every claim, links the losses of every measured section, and has every case of compare.yml's `choose_something_else`;
- each claim that is not held has its section, in the file's order, with the claim, the limit and every evidence link; a held one is nowhere;
- in the section of a measured claim: what it supports, what must stand with it, every cell of every excerpt and the note under it;
- every cell of the comparison that why.yml names, with its link.

Standard library only; YAML is read by the ruby that builds the site."""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NOT_FOR_YOU = "not-for-you"


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


benchmarks = _load("check_benchmarks_for_why", "check-benchmarks.py")
positioning = benchmarks.positioning


def prose(markdown: str) -> str:
    """A page's own words: no front matter, Liquid, code or link target, which may hold a digit that is not a figure."""
    text = re.sub(r"\A---\n.*?\n---\n", "", markdown, flags=re.DOTALL)
    for pattern in (r"\{%.*?%\}", r"\{\{.*?\}\}", r"\{:.*?\}", r"`[^`]*`"):
        text = re.sub(pattern, " ", text, flags=re.DOTALL)
    return re.sub(r"\]\([^)]*\)", "]", text)


def cell_of(compare: dict, ref: dict) -> dict | None:
    for group in compare.get("groups") or []:
        if group["id"] == ref["group"]:
            for row in group["rows"]:
                if row["label"] == ref["row"]:
                    return row["cells"].get(ref["product"])
    return None


def excerpt(table: dict, x: dict) -> tuple[list[str], list[list[str]]]:
    """(header, rows) as the page shows them."""
    keep = [i for i, h in enumerate(table["header"]) if h in x["columns"]]
    rows = [r for r in table["rows"] if not x.get("rows") or r[0] in x["rows"]]
    return [table["header"][i] for i in keep], [[r[i] for i in keep] for r in rows]


def check_sources(page: str, why: dict, data: dict) -> list[str]:
    """What is wrong with the page's source and why.yml; `data` holds positioning, benchmarks, tables and compare."""
    out = []
    tables = {t["id"]: t for t in data["tables"]["tables"]}
    texts = [("why-aouda.md", prose(page))]
    texts += [(f"why.yml {path}", text) for path, text in benchmarks.strings({"combination": [c["part"] for c in why["combination"]]})]
    texts += [(f"why.yml note of {x['table']}", re.sub(r"`[^`]*`", " ", x.get("note") or "")) for m in why["measured"] for x in m["excerpts"]]
    for where, text in texts:
        out += [f"{where}: a typed figure, \"{m.group(0)}\": quote it from a data file" for m in re.finditer(r"\b\d[\d.,]*\b", text)]
        out += positioning.forbidden(where, text)
        out += [f"{where}: says \"{m.group(0)}\" ({reason})" for pattern, reason in benchmarks.PRIVATE for m in re.finditer(pattern, text, re.IGNORECASE)]
        out += [f"{where}: says \"{m.group(0)}\": the claim about a cache is held" for m in re.finditer(r"\bcach\w*", text, re.IGNORECASE)]

    shown = {c["id"] for c in positioning.shown_claims(data["positioning"])}
    for part in why["combination"]:
        if part["claim"] not in shown:
            out.append(f"why.yml combination: {part['claim']} is no claim that is shown")
        for ref in part["nearest"]:
            if cell_of(data["compare"], ref) is None:
                out.append(f"why.yml combination: compare.yml has no cell {ref['group']} / {ref['row']} / {ref['product']}")
    sections = {s["id"]: s for s in data["benchmarks"]["sections"]}
    named = {m["claim"] for m in why["measured"]}
    for section in sections.values():
        if section["claim"] in shown and section["claim"] not in named:
            out.append(f"why.yml measured: {section['claim']} was measured and is not there")
    for m in why["measured"]:
        section = sections.get(m["section"])
        if m["claim"] not in shown:
            out.append(f"why.yml measured: {m['claim']} is no claim that is shown")
        if section is None or section["claim"] != m["claim"]:
            out.append(f"why.yml measured: {m['section']} is not the section of {m['claim']} in benchmarks.yml")
            continue
        for x in m["excerpts"]:
            table = tables.get(x["table"])
            if table is None or x["table"] not in [t["id"] for t in section["tables"]]:
                out.append(f"why.yml excerpt {x['table']}: no such table in {m['section']}")
                continue
            out += [f"why.yml excerpt {x['table']}: no column \"{c}\"" for c in x["columns"] if c not in table["header"]]
            first = [r[0] for r in table["rows"]]
            out += [f"why.yml excerpt {x['table']}: no row \"{r}\"" for r in x.get("rows") or [] if r not in first]
            if not (x.get("note") or "").strip():
                out.append(f"why.yml excerpt {x['table']}: no note under it")
            # A system is a column where the first header is empty, and a row where it is not.
            left = [h for h in table["header"] if h not in x["columns"]] if table["header"][0] == "" else \
                [r for r in first if x.get("rows") and r not in x["rows"]]
            out += [f"why.yml excerpt {x['table']}: leaves out {s}" for s in left]
    return out


def visible(markdown: str) -> str:
    """A cell or a sentence of a data file as the built page shows it."""
    return positioning.plain(re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", markdown).replace("**", ""))


def check_page(page_html: str, why: dict, data: dict) -> list[str]:
    """What is wrong with the built page."""
    out = []
    marks = [(m.start(), m.group(1)) for m in re.finditer(r"<h2 id=\"([^\"]+)\"", page_html)]
    bounds = {name: (start, marks[i + 1][0] if i + 1 < len(marks) else len(page_html)) for i, (start, name) in enumerate(marks)}
    raw = {name: page_html[a:b] for name, (a, b) in bounds.items()}
    text = {name: positioning.plain(part) for name, part in raw.items()}
    whole = positioning.plain(page_html)
    claims = positioning.shown_claims(data["positioning"])

    order = [name for _, name in marks if name in {c["id"] for c in claims}]
    if order != [c["id"] for c in claims]:
        out.append(f"why-aouda: the claims' sections are {order}, and positioning.yml has {[c['id'] for c in claims]}")
    if NOT_FOR_YOU not in bounds:
        out.append("why-aouda: no section on who should not choose Aouda")
    else:
        if any(c["id"] in bounds and bounds[c["id"]][0] < bounds[NOT_FOR_YOU][0] for c in claims):
            out.append("why-aouda: a claim stands before who should not choose Aouda")
        out += [f"why-aouda: who should not choose Aouda leaves out \"{e['when']}\"" for e in data["compare"]["choose_something_else"]
                if visible(e["when"]) not in text[NOT_FOR_YOU] or visible(e["why"]) not in text[NOT_FOR_YOU]]
        out += [f"why-aouda: who should not choose Aouda does not link the losses of {m['section']}" for m in why["measured"]
                if not re.search(rf'href="[^"]*#{re.escape(m["section"])}-losses"', raw[NOT_FOR_YOU])]
    for claim in data["positioning"]["claims"]:
        if claim.get("held") and (visible(claim["claim"]) in whole or visible(claim["limit"]) in whole or claim["id"] in bounds):
            out.append(f"why-aouda: claim {claim['id']} is held and is on the page")
    for claim in claims:
        here = text.get(claim["id"])
        if here is None:
            continue
        out += [f"why-aouda#{claim['id']}: the {key} is not positioning.yml's" for key in ("claim", "limit") if visible(claim[key]) not in here]
        out += [f"why-aouda#{claim['id']}: no link to {e['url']}" for e in claim["evidence"] if f"href=\"{e['url']}\"" not in raw[claim["id"]]]

    sections = {s["id"]: s for s in data["benchmarks"]["sections"]}
    tables = {t["id"]: t for t in data["tables"]["tables"]}
    for m in why["measured"]:
        here = text.get(m["claim"])
        if here is None:
            continue
        for key in ("supports", "with"):
            if visible(sections[m["section"]][key]) not in here:
                out.append(f"why-aouda#{m['claim']}: what was measured is there without benchmarks.yml's `{key}`")
        for x in m["excerpts"]:
            header, rows = excerpt(tables[x["table"]], x)
            for row in [header] + rows:
                if visible(" ".join(row)) not in here:
                    out.append(f"why-aouda#{m['claim']}: the excerpt of {x['table']} does not show the row \"{row[0]}\" as the table has it")
            if visible(x["note"]) not in here:
                out.append(f"why-aouda#{m['claim']}: the note under {x['table']} is not there")
    for part in why["combination"]:
        for ref in part["nearest"]:
            cell = cell_of(data["compare"], ref)
            if visible(cell["text"]) not in whole or f"href=\"{cell['url']}\"" not in page_html:
                out.append(f"why-aouda: the cell {ref['row']} / {ref['product']} is not there with its source")
    return out


def spaced(page_html: str) -> str:
    """Cells and blocks end in a space, so that two of them do not read as one word."""
    return re.sub(r"(</t[dh]>|</p>|</li>|<br\s*/?>)", r"\1 ", page_html)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=os.path.dirname(HERE), help="the docs repository")
    ap.add_argument("--site", help="the directory `jekyll build` wrote; without it only the sources are checked")
    args = ap.parse_args(argv)

    def data_file(name):
        return positioning.read_yaml(os.path.join(args.root, "_data", name))
    data = {"positioning": data_file("positioning.yml"), "benchmarks": data_file("benchmarks.yml"),
            "tables": data_file("benchmark_tables.yml"), "compare": data_file("compare.yml")}
    why = data_file("why.yml")
    with open(os.path.join(args.root, "why-aouda.md"), encoding="utf-8") as f:
        problems = check_sources(f.read(), why, data)
    if args.site and not problems:
        path = os.path.join(args.site, "why-aouda", "index.html")
        if not os.path.isfile(path):
            problems = ["why-aouda/index.html: not built"]
        else:
            with open(path, encoding="utf-8") as f:
                problems = check_page(spaced(f.read()), why, data)
    for p in problems:
        print(p)
    print(f"{len(problems)} problem(s) on Why Aouda; {'the built page too' if args.site else 'the sources only'}.", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
