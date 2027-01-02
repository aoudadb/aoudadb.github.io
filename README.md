# Aouda Docs

This repository is the **canonical public documentation** for [Aouda](https://github.com/aoudadb), the application database an AI agent can build on and run without a DBA.

**What Aouda is, what it claims and where each claim stops is written once, in [`_data/positioning.yml`](_data/positioning.yml).** `index.md` and `llms.txt` render from it, and a page that needs the story, a claim or a headline number quotes it. `scripts/check-positioning.py` (in `scripts/ci.sh`) fails on a page that drifts, a claim with no limit or evidence, and a number with no measurement behind it.

**Why Aouda (`why-aouda.md`) types no figure.** Its claims are the positioning file's, its measurements the benchmarks page's and its statements about other products the comparison's; [`_data/why.yml`](_data/why.yml) names which. `scripts/check-why.py` (in `scripts/ci.sh`) fails on a typed figure, a claim without its limit, a measurement without what must stand beside it, and an excerpt that leaves a system out.

**What the comparison page says about another product is in [`_data/compare.yml`](_data/compare.yml)**, each statement with its source and the sentence it rests on. `scripts/check-compare.py` (in `scripts/ci.sh`) fails on a statement without one; `python3 scripts/check-compare.py --fetch` reads every source again, and is run before the page is published and whenever its date moves.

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
ai/                AI agent usage — quick start, operating a server, a throwaway server
reference/         HTTP API, CLI, declaration, plan codes
```

## For AI agents

Read `llms.txt` at the root of the published site for a structured index of all documentation:
https://aoudadb.github.io/llms.txt

Browser-tier apps use [named queries](guides/named-queries.md) on the [data-plane listener](guides/direct-client-access.md) and send no key. OAuth authorization-code + PKCE is **not shipped**.

Agents standing up a throwaway local engine: [Local CLI testing (agents)](ai/local-cli-testing.md).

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

## The quick starts are run, not just read

`index.md`, `ai/quick-start.md`, `ai/index.md`, `ai/local-cli-testing.md`, `guides/build-apps.md` and the two Getting started pages below hold commands and files that a stranger copies. Each block that must work
carries a marker on the line before its fence, and `scripts/check-snippets.py` runs them in order against the packages
of a feed (`Aouda.Cli`, `Aouda.Client`, `Aouda.Embedded`, and `@aouda/client` from npm), with a server started by `--dev-admin`:

```text
<!-- snippet: <flow> server ready=http://localhost:5433/ready -->   the start command: run in the background, its AOUDA-DEV-ADMIN line read
<!-- snippet: <flow> bash [expect=<text> ...] [timeout=<s>] -->      a command block: set -euo pipefail, exports and `cd` carry on, `<key>` is the printed key
<!-- snippet: <flow> file path=<file> -->                            a file the reader copies: the block is written to <file>, which the paragraph above must name
<!-- snippet: <flow> file path=<file> run="<cmd>" [expect=<text> | fails=<text>] [append=yes] [into=<scaffold>] [before=<code>] [after=<code>] -->
                                                                    the file is written, then `<cmd>` runs: green on exit 0 with `expect`, or (`fails`) only when it fails printing that text.
                                                                    `append` adds to the file. `into` puts the block at the `// @@BLOCK@@` line of scripts/snippet-scaffolds/<scaffold>,
                                                                    its `using` / `import` lines moved up: a fragment the page shows without the `db` or `client` it uses.
                                                                    `before` and `after` are statements around the block's own: a variable the page leaves out, the line that prints the result.
                                                                    `run` needs `expect` or `fails`: a program that prints nothing proves nothing
<!-- snippet: <flow> skip reason="why this block is not run" -->      a block that is not run, with its reason (three words at least), printed by --list
<!-- snippet: <flow> harness run="<cmd>" -->                         no fence: a command the page does not show (create a project), scaffolding and never a claim
<!-- snippet: <flow> server ready=<health url> setup=yes -->          a server started without --dev-admin (setup mode): ready when the URL answers 200, no key is read
```

**In `getting-started/index.md` and `getting-started/testing.md` every code block has a marker** (`COVERED_PAGES` in the checker): a new
example is run, or says why it is not, and a block with no marker is red, whatever its language (only a fence with no language, `text` or `mermaid` needs none). A `skip` is for what cannot run here (the private Docker image, a
service on a production host, Windows, a server's answer shown beside the request that gets it, `Aouda.Testing`, which cannot be installed on
0.20.1). **Before you write a `skip`, run the block once by hand**: a reason such as "a table the page does not define" has hidden examples that fail. `--flow <name>` runs one flow, to iterate on it.
A marker's words are split as a shell splits them: a value with a space or a double quote is in single quotes (`expect='"ok":true'`); inside double
quotes the quotes are dropped and the check looks for less.

A flow is the blocks of one page that share a name; flows share nothing (each has its own `HOME`, so no tool or package of the machine
leaks in). **A page you change that a marker covers is run before it is merged**: edit the block, not a copy of it, and give a run block an
`expect=` so that "printed nothing" is not green. A `curl` that the server refuses (400 or more) is red too. A required page with no marker, a marker with no fence, an option the checker does not
know, a file the visible text does not name and a flow that runs no command are red. The pages say which version they were run against:
change it when you run them against a newer one.

```bash
python3 scripts/check-snippets.py --list                                  # what would run, and nothing is run
AOUDA_FEED_URL=<nuget feed or directory> python3 scripts/check-snippets.py   # needs dotnet 10, node 22, npm; AOUDA_FEED_USER / AOUDA_FEED_TOKEN for a feed that asks
python3 scripts/check-snippets.py --no-feed                               # packages from nuget.org alone, the day they are there
python3 -m unittest scripts/test_check_snippets.py                        # the checker's own tests; no server, no feed
```

It is not in `scripts/ci.sh`: it needs a feed credential, which a pull request from a fork does not have. The workflow that runs it on
`main`, nightly and on a pull request of this repository is prepared in `scripts/ci/check-snippets.yml`; the maintainer copies it to
`.github/workflows/` (it needs the variable `AOUDA_FEED_URL` and the secrets `AOUDA_FEED_USER` and `AOUDA_FEED_TOKEN`).
