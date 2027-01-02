#!/usr/bin/env python3
"""The story is written once, in _data/positioning.yml: this fails when the file breaks its own rules or a page drifts from it.

    python3 scripts/check-positioning.py [--root DIR] [--site DIR]

The file (always):
- a paragraph, a tagline and a description; _config.yml's description is the file's and its footer carries the tagline;
- every claim has an id, an area, a claim, a limit and at least one evidence link;
- a number with a value has its unit, its scoreboard row, the version it was measured on, three runs or more and what must stand
  `alongside` it; a claim that is `held` says why, and is on no page;
- nothing in it is on the list of what must not be said, or names a private path or host.

The built site (with --site, the directory `jekyll build` wrote):
- the paragraph, every claim and every limit, and what it is, what it does not do today, the access and licence lines stand on the first
  page and in llms.txt as the file has them, and the first page's description is the tagline;
- every link of llms.txt and every evidence link resolves, its #anchor included (check-anchors.py reads .html only);
- llms.txt is short: at most 45 lines that are not blank, and 12 KB;
- llms-full.txt holds or names every page of the site, with no Liquid and no relative link left in it, and its links into the site resolve.

An empty `early_access_contact` in _config.yml is a NOTE, not a failure: the maintainer fills it in before the site is published.

Standard library only; YAML is read by the ruby that builds the site."""
from __future__ import annotations

import argparse
import html
import importlib.util
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_LINES = 45
MAX_BYTES = 12 * 1024
MIN_RUNS = 3

# What the evidence does not carry yet, and what is private. A phrase leaves this list in the change that brings its evidence.
FORBIDDEN = [
    (r"zero[- ]maintenance", "not before 1.0's compatibility policy"),
    (r"\bfastest\b", "not without a benchmark at matched guarantees"),
    (r"AI-native", "not before the MCP server and the operating page exist"),
    (r"(replaces?|replacement for) (Redis|Valkey)|(Redis|Valkey) replacement", "not before the cache latency run"),
    (r"never (runs|run|running) out of memory", "an absolute no test can show"),
    (r"--access\b|access[- ]surface", "removed in 0.16.0"),
    (r"docs/(tasks|research|perf|review|analysis)\b|\bd03-|~/scratch", "private"),
]

# The pages a newcomer reads after the first one. They are written by hand, so they can offer what the facts file holds back.
FIRST_READ = ("getting-started/index.html", "ai/quick-start.html", "ai/quick-start/index.html", "ai/index.html", "guides/build-apps/index.html")
# Aouda offered as a cache, or with a latency: not while the file's cache claim is held.
CACHE_OFFER = [
    r"\b(production|internal) caches?\b|\bcache database\b|\bis this a cache\b|\bworkloads?[^.]{0,40}\bcaching\b|\bcaching\b[^.]{0,40}\bworkloads?\b",
    r"\bCacheEntry\b|\"name\": \"cache\"|--name cache\b",
    r"\bsub-?millisecond\b",
]


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


anchors = _load("check_anchors_for_positioning", "check-anchors.py")


def read_yaml(path: str):
    done = subprocess.run(["ruby", "-ryaml", "-rjson", "-e", "puts JSON.generate(YAML.safe_load(File.read(ARGV[0], encoding: 'UTF-8')))", path],
                          capture_output=True, text=True, encoding="utf-8")
    if done.returncode != 0:
        raise ValueError(f"{path}: {done.stderr.strip()}")
    return json.loads(done.stdout)


def forbidden(where: str, text: str) -> list[str]:
    return [f"{where}: says \"{m.group(0)}\" ({why})" for pattern, why in FORBIDDEN for m in re.finditer(pattern, text, re.IGNORECASE)]


def _empty(value) -> bool:
    return value is None or str(value).strip() == ""


def _strings(node):
    if isinstance(node, dict):
        for v in node.values():
            yield from _strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _strings(v)
    elif isinstance(node, str):
        yield node


def check_data(data: dict, config: dict) -> list[str]:
    """What is wrong with the file itself."""
    out = []
    for key in ("paragraph", "tagline", "description", "kind", "licence", "mcp"):
        if _empty(data.get(key)):
            out.append(f"positioning.yml: no `{key}`")
    if config.get("description") != data.get("description"):
        out.append("_config.yml: `description` is not positioning.yml's")
    if not _empty(data.get("tagline")) and data["tagline"].lower().removeprefix("the ") not in html.unescape(config.get("footer_content") or "").lower():
        out.append("_config.yml: `footer_content` does not carry positioning.yml's tagline")
    claims = data.get("claims") or []
    if not claims:
        out.append("positioning.yml: no claims")
    seen = set()
    for claim in claims:
        name = claim.get("id") or "(a claim with no id)"
        if name in seen:
            out.append(f"claim {name}: the id is used twice")
        seen.add(name)
        for key in ("id", "area", "claim", "limit"):
            if _empty(claim.get(key)):
                out.append(f"claim {name}: no `{key}`")
        if not claim.get("evidence"):
            out.append(f"claim {name}: no evidence")
        if claim.get("held") is not None and claim["held"] is not True:
            out.append(f"claim {name}: `held` is true or absent")
        if claim.get("held") and _empty(claim.get("held_reason")):
            out.append(f"claim {name}: held, with no `held_reason`")
        for number in claim.get("numbers") or []:
            if _empty(number.get("value")):
                continue
            for key in ("unit", "scoreboard", "version", "alongside"):
                if _empty(number.get(key)):
                    out.append(f"number {number.get('id')}: a value with no `{key}`")
            runs = number.get("runs")
            if not isinstance(runs, int) or runs < MIN_RUNS:
                out.append(f"number {number.get('id')}: a value from {runs or 'no stated'} runs; at least {MIN_RUNS}")
    for text in _strings(data):
        out += forbidden("positioning.yml", text)
    return out


def plain(text: str) -> str:
    """Text as a reader sees it: no tags, no markdown code marks, straight quotes, single spaces."""
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    for curly, straight in (("\u2018", "'"), ("\u2019", "'"), ("\u201c", '"'), ("\u201d", '"'), ("\u2026", "...")):
        text = text.replace(curly, straight)
    return re.sub(r"\s+", " ", text.replace("`", "")).strip()


def resolve(site: str, ids: dict, url: str) -> str | None:
    """None when a site-absolute url (with or without an #anchor) is there, else what is wrong."""
    path, _, fragment = url.partition("#")
    if path not in ids:
        return None if os.path.isfile(os.path.join(site, path.lstrip("/"))) and not fragment else "no such page"
    return None if not fragment or fragment in ids[path] else f"no #{fragment} on {path}"


def shown_claims(data: dict) -> list[dict]:
    """The claims a page shows: those that are not held."""
    return [c for c in data["claims"] if not c.get("held")]


def check_site(data: dict, config: dict, site: str) -> list[str]:
    """What is wrong with the pages built from the file."""
    out, texts = [], {}
    for name in ("index.html", "llms.txt", "llms-full.txt"):
        path = os.path.join(site, name)
        if not os.path.isfile(path):
            out.append(f"{name}: not built")
            continue
        with open(path, encoding="utf-8") as f:
            texts[name] = f.read()
    if out:
        return out
    base = (config.get("url") or "").rstrip("/")
    ids, _ = anchors.read_site(site)

    for name in ("index.html", "llms.txt"):
        text = plain(texts[name])
        wanted = [("the paragraph", data["paragraph"]), ("`kind`", data["kind"]), ("`licence`", data["licence"]),
                  ("the early-access status", data["early_access"]["status"])]
        wanted += [(f"what it does not do today ({line[:30]}...)", line) for line in data["not_today"]]
        wanted += [("`mcp`", data["mcp"])] if name == "llms.txt" else []
        for claim in shown_claims(data):
            wanted += [(f"claim {claim['id']}", claim["claim"]), (f"claim {claim['id']}'s limit", claim["limit"])]
            for n in claim.get("numbers") or []:
                if not _empty(n.get("value")):
                    wanted += [(f"number {n['id']}'s value and what stands alongside it",
                                f"{n['value']} {n['unit']} {n['label']} ({n['version']}). {n['alongside']}")]
        out += [f"{name}: {what} is not positioning.yml's" for what, sentence in wanted if plain(sentence) not in text]
        for claim in data["claims"]:
            if claim.get("held") and (plain(claim["claim"]) in text or plain(claim["limit"]) in text):
                out.append(f"{name}: claim {claim['id']} is held and its text is on the page")
        out += forbidden(name, text)

    held_cache = any(c.get("held") and "cache" in c["id"] for c in data["claims"])
    for name in FIRST_READ:
        path = os.path.join(site, name)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as f:
            text = plain(f.read())
        out += [p for p in forbidden(name, text) if "removed in" not in p]   # a guide may say that something was removed
        for pattern in CACHE_OFFER if held_cache else []:
            out += [f"{name}: says \"{m.group(0)}\" (the cache claim is held)" for m in re.finditer(pattern, text, re.IGNORECASE)]

    described = re.search(r'<meta name="description" content="([^"]*)"', texts["index.html"])
    if not described or plain(described.group(1)) != plain(data["tagline"]):
        out.append("index.html: its description is not positioning.yml's tagline")

    for claim in data["claims"]:
        for link in claim["evidence"]:
            problem = resolve(site, ids, link["url"])
            if problem:
                out.append(f"claim {claim['id']}: evidence {link['url']}: {problem}")

    llms = texts["llms.txt"]
    lines = [line for line in llms.splitlines() if line.strip()]
    if len(lines) > MAX_LINES or len(llms.encode("utf-8")) > MAX_BYTES:
        out.append(f"llms.txt: {len(lines)} lines and {len(llms.encode('utf-8'))} bytes; at most {MAX_LINES} and {MAX_BYTES}")
    for target in re.findall(r"\]\(([^)\s]+)\)", llms):
        if not target.startswith(base + "/"):
            out.append(f"llms.txt: {target} is not an absolute link into the site")
            continue
        problem = resolve(site, ids, target[len(base):])
        if problem:
            out.append(f"llms.txt: {target}: {problem}")

    full = texts["llms-full.txt"]
    for name in ("llms.txt", "llms-full.txt"):
        if re.search(r"\{%-?\s*\w+|\{\{-?\s*(site|page|p)\.", texts[name]):
            out.append(f"{name}: Liquid left in it")
    for target in sorted(set(re.findall(r"\]\(((?!https?:|mailto:|tel:)[^)\s]*)\)", full))):
        out.append(f"llms-full.txt: {target} is not an absolute link")
    for target in sorted(set(re.findall(r"\]\(([^)\s]+)\)", full))):
        problem = resolve(site, ids, target[len(base):]) if target.startswith(base + "/") else None
        if problem:
            out.append(f"llms-full.txt: {target}: {problem}")
    contents = full.split("\n===== ", 1)[0]
    for url in sorted(ids):
        listed = f"]({base}{url})" in contents
        has_body = f"\n===== {base}{url} =====\n" in full
        if not listed:
            out.append(f"llms-full.txt: {url} is neither in it nor named as left out")
        elif not has_body and url not in left_out(contents, base):
            out.append(f"llms-full.txt: {url} is in the contents and its text is not in the file")
    return out


def left_out(contents: str, base: str) -> set[str]:
    _, _, tail = contents.partition("\nLeft out")
    return {u[len(base):] for u in re.findall(r"\]\(([^)\s]+)\)", tail)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=os.path.dirname(HERE), help="the docs repository")
    ap.add_argument("--site", help="the directory `jekyll build` wrote; without it only the file is checked")
    args = ap.parse_args(argv)
    data = read_yaml(os.path.join(args.root, "_data", "positioning.yml"))
    config = read_yaml(os.path.join(args.root, "_config.yml"))
    problems = check_data(data, config)
    if args.site and not problems:
        problems = check_site(data, config, args.site)
    for p in problems:
        print(p)
    if _empty(config.get("early_access_contact")):
        print("NOTE: _config.yml `early_access_contact` is empty: the first screen names no address for access requests", file=sys.stderr)
    print(f"{len(problems)} positioning problem(s); {len(data.get('claims') or [])} claims, "
          f"{'the built site too' if args.site else 'the file only'}.", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
