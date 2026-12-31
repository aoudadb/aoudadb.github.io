# Aouda Docs

This repository is the **canonical public documentation** for [Aouda](https://github.com/aoudadb), the application database an AI agent can build on and run without a DBA.

**What Aouda is, what it claims and where each claim stops is written once, in [`_data/positioning.yml`](_data/positioning.yml).** `index.md` and `llms.txt` render from it, and a page that needs the story, a claim or a headline number quotes it. `scripts/check-positioning.py` (in `scripts/ci.sh`) fails on a page that drifts, a claim with no limit or evidence, and a number with no measurement behind it.

**Published site:** https://aoudadb.github.io/  
**AI agent index:** https://aoudadb.github.io/llms.txt (short), https://aoudadb.github.io/llms-full.txt (the pages in one file, built by `_plugins/llms_full.rb`)

End users and third-party clients have **no other internet source of truth** besides this site, the live HTTP API, and the published SDKs (`@aouda/client`, `Aouda.Client`). Engine-repo `docs/dev/` and ADRs are **implementer-facing**. When docs and code disagree, **code and tests win** and this site must be updated.

The wire contract is [reference/http-api.md](reference/http-api.md). Do not resurrect a `WIRE-PROTOCOL.md` in any Aouda repository.

## Structure

```
getting-started/   Main onboarding guides — embedded, server, auth, testing, backup
guides/            Deep functionality guides — query, schema, named queries, streaming, …
auth/              Access — principals, policy, credentials, whoami, moving from 0.14
clients/           Client SDKs — TypeScript, .NET, distribution
deployment/        Deployment — Kubernetes, Helm, Docker, Windows Service, systemd
ai/                AI agent usage — bootstrap flows, auth patterns, MCP tools
reference/         HTTP API, CLI, declaration, plan codes
```

## For AI agents

Read `llms.txt` at the root of the published site for a structured index of all documentation:
https://aoudadb.github.io/llms.txt

Browser-tier apps use [named queries](guides/named-queries.md) on the [data-plane listener](guides/direct-client-access.md) and send no key. OAuth authorization-code + PKCE is **not shipped**.

Agents standing up a throwaway local engine: [Local CLI testing (agents)](ai/local-cli-testing.md) — do not run `aouda start -h`.

## Generated and copied files

Three files here are not written by hand:

- `reference/openapi.json` — the wire surface as OpenAPI 3.1, generated from the engine's `docs/api/wire-snapshot.txt` of a release by the engine repository's `tools/openapi/generate_openapi.py --require-shipped`. Regenerate it at every release that changes the wire; do not edit it.
- `schemas/aouda-schema.v1.json` — the engine's `schemas/aouda-schema.v1.json` (the JSON schema of `aouda.schema.json`) with `$id` set to its published URL.
- `schemas/aouda-declaration.v1.json` — the declaration file's JSON schema.

`reference/http-api.md` is the index of the HTTP API reference; each area is a page under `reference/http-api/`. Keep a page under 250 KB, so that one fetch holds it.

## Updating docs

Edit markdown **in this repository** with UTF-8-safe tools (not PowerShell `Set-Content`). **Save every page as UTF-8 without a BOM.** Jekyll does not recognise front matter that starts with a BOM, so the page is published as a raw `.md` file and its URL is a 404 — it happened twice (stripped 2026-05-21 and again 2026-10-09). The `aouda` repo's "UTF-8 with BOM" rule (its `AGENTS.md` §2.10) does **not** apply here. Match live `Aouda.Protocol` DTOs and controller routes. After HTTP-surface changes, update `reference/http-api.md` in the same change.

## Local preview

```bash
gem install bundler jekyll
bundle exec jekyll serve
# Site at http://localhost:4000
```

## Checking links

Link to another page by its `.md` file, relative to the page you are editing (`[sizing](../guides/sizing.md#anchor)`):
`jekyll-relative-links` rewrites it to the page's URL. A directory-style link (`../guides/sizing/`) is resolved against the
*published* URL, which is one level deeper than the source file, and breaks. After a change, build and check every internal
link and `#anchor`:

```bash
bundle exec jekyll build -d /tmp/aouda-site      # any directory outside the repo
python3 scripts/check-anchors.py /tmp/aouda-site # exit 1 and one line per broken link
python3 -m unittest discover -s scripts -p "test_*.py"
```

After any edit made by a script (a sweep, a search-and-replace), check that it took nothing with it:

```bash
python3 scripts/check-code-fences.py                    # code that lost a `()`, a `[]` or its indentation
python3 scripts/check-code-fences.py --base origin/main # and what any page lost since origin/main
```

When a concept is removed, write each place that named it again, for what is true now, or delete the line and repair the sentence, list or
table around it. Never put one sentence in place of many lines (it happened: BL-1867, 344 lines in 41 pages):

```bash
python3 scripts/check-removed-concepts.py      # a removed name, or a stand-in: one line held three times by a page
python3 scripts/check-declaration-examples.py  # the marked `aouda.json` examples, against the published schema
```

A `(**BL-NNN, next train**)` marker must be **removed** once the work ships (do not stamp a version into the page).
`python3 scripts/check-next-train.py` fails on every marker whose BL id is already in a released section of the `aouda`,
`aouda-client-ts` or `aouda-studio` changelog (sibling checkouts, their `origin/main`; see
[dev/Release-And-Version-Bump.md](dev/Release-And-Version-Bump.md) section 2). Versions belong in the compatibility matrix,
`CHANGELOG.md`, and upgrading notes.
