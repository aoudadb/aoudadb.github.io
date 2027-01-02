#!/usr/bin/env python3
"""The benchmarks page rests on the scoreboard and says what it costs: this fails when it does not.

    python3 scripts/check-benchmarks.py [--root DIR] [--site DIR]

The data (always; _data/benchmarks.yml and _data/benchmark_tables.yml):
- a section has its level, its kernel, the day it was measured, what was asked, how each system was set, the tables it shows, its losses
  (directly after them on the page; an empty list is refused), the sentence it supports with what must stand beside it, and what was not tested;
- every table a section shows is in benchmark_tables.yml, its rows as wide as its header; every generated table is shown, and only once;
- nothing, in either file, names a card, a run directory, a host, a model, a file of the private repository, or what positioning may not say;
- no number of the keyed-read runs is there: it is one sentence, and Redis is named only in it, in the summary and in the notices;
- every system the tables or the prose name has its trademark notice;
- a number of _data/positioning.yml that has a value is a row of a table shown here, of the release measured.

The built site (with --site):
- every cell of every table is on the page as the file has it, and every table is there;
- in each section the losses come after the last table and before what it supports;
- the first mention of ClickHouse, Valkey and Redis has the mark its policy asks for, and each notice is on the page.

Standard library only; YAML is read by the ruby that builds the site."""
from __future__ import annotations

import argparse
import html
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SECTION_KEYS = ("id", "title", "claim", "level", "kernel", "measured", "asked", "supports", "with")
SECTION_LISTS = ("setup", "tables", "not_tested")
METHOD_TABLES = ("machine", "versions", "presets")
SYSTEMS = ("ClickHouse", "QuestDB", "DuckDB", "PostgreSQL", "Valkey", "Redis")
MARKED = ("ClickHouse", "Valkey", "Redis")

# What a public page never carries, besides positioning's list.
PRIVATE = [
    (r"\bBL-\d+", "a card of the private repository"),
    (r"\bruns/|\.jsonl\b|\.timeline\b", "a run directory or a record"),
    (r"\bADR \d{3,4}\b|\bP0\d\b|\bS-\d+\b", "a private document or unit"),
    (r"\b(claude|opus|sonnet|haiku|fable)\b", "a model"),
    (r"/home/|~/", "a path on a machine"),
    (r"\bthe (coordinator|reviewer|builder)\b", "how the work was organised"),
    (r"§", "a section of a private document"),
]
# The keyed-read runs: nothing of them, but the one sentence.
KEYED = re.compile(r"KV-1|YCSB|memtier|requests a second|workload [ABC]\b", re.IGNORECASE)
AS_A_CACHE = re.compile(r"\b(as|a|the) (queryable )?cache\b|\bcache replacement\b|in place of (Redis|Valkey)\b", re.IGNORECASE)


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


positioning = _load("check_positioning_for_benchmarks", "check-positioning.py")


def _empty(value) -> bool:
    return value is None or str(value).strip() == ""


def strings(node, path=""):
    """(path, text) for every string in a loaded YAML."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from strings(v, f"{path}.{k}" if path else str(k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from strings(v, f"{path}[{i}]")
    elif isinstance(node, str):
        yield path, node


def named_systems(text: str) -> set[str]:
    return {s for s in SYSTEMS if re.search(rf"\b{s}\b", text)}


def check_data(data: dict, tables: dict, slots: list[dict] | None = None) -> list[str]:
    out = []
    for key in ("release", "measured_on", "not_published", "general_notice"):
        if _empty(data.get(key)):
            out.append(f"benchmarks.yml: no `{key}`")
    for key in ("summary", "method", "fairness", "not_tested_method", "notices"):
        if not data.get(key):
            out.append(f"benchmarks.yml: no `{key}`")
    if not data.get("reproduce") or any(_empty(data["reproduce"].get(k)) for k in ("intro", "commands", "after")):
        out.append("benchmarks.yml: `reproduce` needs `intro`, `commands` and `after`")

    by_id = {t.get("id"): t for t in tables.get("tables") or []}
    shown, rows_shown = [], set()
    for section in data.get("sections") or []:
        name = section.get("id") or "(a section with no id)"
        out += [f"section {name}: no `{k}`" for k in SECTION_KEYS if _empty(section.get(k))]
        out += [f"section {name}: no `{k}`" for k in SECTION_LISTS if not section.get(k)]
        if not section.get("losses") and not section.get("no_loss"):
            out.append(f"section {name}: no `losses`: a section shows its losses, or says `no_loss: true`")
        if section.get("no_loss") and section.get("losses"):
            out.append(f"section {name}: `no_loss` and `losses` together")
        if not re.fullmatch(r"\d+\.\d+\.\d+-\d+", str(section.get("kernel") or "")):
            out.append(f"section {name}: the kernel `{section.get('kernel')}` is not a kernel release such as 7.0.0-56")
        if len(str(section.get("with") or "").split()) < 15:
            out.append(f"section {name}: what must stand with the supported sentence is under 15 words")
        for tb in section.get("tables") or []:
            tid = tb.get("id")
            shown.append(tid)
            if tid not in by_id:
                out.append(f"section {name}: the table `{tid}` is not in benchmark_tables.yml")
                continue
            if _empty(tb.get("title")):
                out.append(f"table {tid}: no title")
            rows_shown.add(by_id[tid].get("row"))
    for tid in sorted({t for t in shown if shown.count(t) > 1}):
        out.append(f"table {tid}: shown more than once")
    for tid, t in by_id.items():
        width = len(t.get("header") or [])
        for r in t.get("rows") or []:
            if len(r) != width:
                out.append(f"table {tid}: a row of {len(r)} cells under a header of {width}")
        if tid not in shown and tid not in METHOD_TABLES:
            out.append(f"table {tid}: in benchmark_tables.yml and shown by no section")

    texts = list(strings(data)) + [(f"table {t.get('id')}", s) for t in by_id.values() for s in
                                   list(t.get("header") or []) + [c for r in t.get("rows") or [] for c in r]]
    for where, text in texts:
        out += positioning.forbidden(where, text)
        out += [f"{where}: names {what}: \"{m.group(0)}\"" for pattern, what in PRIVATE for m in re.finditer(pattern, text, re.IGNORECASE)]
        if KEYED.search(text):
            out.append(f"{where}: carries something of the keyed-read runs (\"{KEYED.search(text).group(0)}\"): they are not published")
        if re.search(r"\bRedis\b", text) and not re.match(r"(summary|not_published|notices)\b", where):
            out.append(f"{where}: names Redis: it is named only in the one sentence on keyed reads, the summary and the notices")
        if not where.startswith(("not_published", "summary")) and AS_A_CACHE.search(text):
            out.append(f"{where}: offers Aouda as a cache (\"{AS_A_CACHE.search(text).group(0)}\")")

    notices = {n.get("system"): n.get("text") for n in data.get("notices") or []}
    used = set()
    for where, text in texts:
        if not where.startswith("notices"):
            used |= named_systems(text)
    for system in sorted(used):
        if _empty(notices.get(system)):
            out.append(f"the page names {system} and has no trademark notice for it")
    for system, text in notices.items():
        if system not in used:
            out.append(f"notice for {system}, which nothing on the page names")
        elif system in MARKED and system == "ClickHouse" and "registered trademark" not in (text or ""):
            out.append(f"the notice for {system} does not say it is a registered trademark, as its policy asks")

    for slot in slots or []:
        if _empty(slot.get("value")):
            continue
        for row in [r.strip() for r in str(slot.get("scoreboard")).split(",")]:
            if row not in rows_shown:
                out.append(f"positioning number {slot.get('id')}: row {row} is not a table of the benchmarks page")
        if str(slot.get("version")) != str(data.get("release")):
            out.append(f"positioning number {slot.get('id')}: measured on {slot.get('version')}, the page is of {data.get('release')}")
    return out


def plain_cell(text: str) -> str:
    """A table cell as a reader sees it."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = text.replace("**", "").replace("`", "")
    text = re.sub(r"\*(\S[^*]*?)\*", r"\1", text)   # *emphasis*; a lone `*` with a space after it stays
    return positioning.plain(text)


def check_site(data: dict, tables: dict, site: str) -> list[str]:
    path = os.path.join(site, "benchmarks", "index.html")
    if not os.path.isfile(path):
        return ["benchmarks/index.html: not built"]
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    main = re.search(r"<main.*?</main>", raw, re.S)
    body = main.group(0) if main else raw
    text = positioning.plain(body)
    out = []
    by_id = {t["id"]: t for t in tables["tables"]}
    shown = [tb["id"] for s in data["sections"] for tb in s["tables"]] + [t for t in METHOD_TABLES if t in by_id]
    if body.count("<table") != len(shown):
        out.append(f"benchmarks/: {body.count('<table')} tables built, {len(shown)} in the data")
    for tid in shown:
        t = by_id[tid]
        missing = [c for r in t["rows"] for c in r if plain_cell(c) and plain_cell(c) not in text]
        if missing:
            out.append(f"benchmarks/: table {tid}: {len(missing)} cell(s) are not on the page as the file has them, the first \"{missing[0][:60]}\"")
    for s in data["sections"]:
        last = max(text.find(plain_cell(tb["title"])) for tb in s["tables"])
        losses = text.find(plain_cell(s["losses"][0])[:80]) if s.get("losses") else -1
        supports = text.find(plain_cell(s["supports"])[:80])
        if min(last, supports) < 0 or (s.get("losses") and losses < 0):
            out.append(f"benchmarks/: section {s['id']}: its tables, its losses or its supported sentence are not on the page")
        elif s.get("losses") and not last < losses < supports:
            out.append(f"benchmarks/: section {s['id']}: the losses are not between the last table and the supported sentence")
        if s["kernel"] not in text:
            out.append(f"benchmarks/: section {s['id']}: its kernel {s['kernel']} is not on the page")
    for system in MARKED:
        first = re.search(rf"\b{system}\b(.?)", text)
        if first and first.group(1) != "®":
            out.append(f"benchmarks/: the first mention of {system} has no ®, which its trademark policy asks for")
    for n in data["notices"]:
        if plain_cell(n["text"]) not in text:
            out.append(f"benchmarks/: the notice for {n['system']} is not on the page")
    if plain_cell(data["not_published"]) not in text:
        out.append("benchmarks/: the sentence on keyed reads is not on the page")
    out += positioning.forbidden("benchmarks/", text)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=os.path.dirname(HERE), help="the docs repository")
    ap.add_argument("--site", help="the directory `jekyll build` wrote; without it only the data is checked")
    args = ap.parse_args(argv)
    data = positioning.read_yaml(os.path.join(args.root, "_data", "benchmarks.yml"))
    tables = positioning.read_yaml(os.path.join(args.root, "_data", "benchmark_tables.yml"))
    story = positioning.read_yaml(os.path.join(args.root, "_data", "positioning.yml"))
    slots = [n for c in story.get("claims") or [] for n in c.get("numbers") or []]
    problems = check_data(data, tables, slots)
    if args.site and not problems:
        problems = check_site(data, tables, args.site)
    for p in problems:
        print(p)
    print(f"{len(problems)} benchmarks problem(s); {len(data.get('sections') or [])} sections, {len(tables.get('tables') or [])} tables, "
          f"{'the built page too' if args.site else 'the data only'}.", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
