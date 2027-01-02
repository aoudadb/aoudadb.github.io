---
title: "Changelog"
nav_order: 9
---

# Aouda Changelog

Public, user-facing release notes. Engine phase status lives in the server
[CHANGELOG](https://github.com/aoudadb/aouda/blob/main/docs/CHANGELOG.md) and
[ROADMAP](https://github.com/aoudadb/aouda/blob/main/docs/ROADMAP.md) (P0–P53 complete).

---

## Unreleased

- **The examples of [Getting started](getting-started/index.md) and [Testing](getting-started/testing.md) are run by the snippet check.** Each code block is run against the 0.20.1 packages, or says why it is not (the private Docker image, a service on a production host, Windows, `Aouda.Testing`, which cannot be installed on 0.20.1). What was wrong is mended. In Getting started: two configuration files with `Aouda:Databases`, which a server refuses to start with (the databases are declared in `aouda.json`); `addColumn` without its `database`, on a table that takes no change by call; an insert into a table that did not exist; blocks that did not compile; typed inserts that wrote to a table named after the class; and `$AOUDA_SERVER_KEY`, which nothing set. In Testing: an xUnit fixture that never starts its server; an `AddJwtBearer` setup that refuses every token; and a helper said to create the user it signs in. [Hosting multiple databases](guides/server-multi-database.md) had the same removed setting. A new block with no marker is red, and so is a run that prints nothing it was asked for, or a `curl` that is refused.
- **[Getting started](getting-started/index.md) agrees with the rest of the site.** It no longer offers Aouda as a cache or promises a latency. It says that a server always has authentication, and how the first admin is made. It says which inserts create a table, and its schema file applies. [Testing](getting-started/testing.md) says that `Aouda.Testing` cannot be installed from 0.20.1.
- **The comparison page names the products nearest to Aouda.** [Compare](compare.md) now covers SpacetimeDB, Neon Realtime and Zero as well, each statement with its source and the day it was read. [Why Aouda](why-aouda.md) says that SpacetimeDB is the nearest, what differs, and what it does that Aouda does not.
- **When to stop retrying a refused write.** [Operating Aouda with an agent](ai/index.md), [Sizing](guides/sizing.md) and the error reference now say that on 0.20.1 `WAL_CAPACITY_EXCEEDED` can be permanent although it carries `Retry-After`, that the server must then not be restarted, and what to do instead.
- **A [Why Aouda](why-aouda.md) page.** It says what Aouda is for, who should not choose it today and why, what is different about it and under which conditions, and then each claim with its evidence, its measurements and its limit.
- **The first page no longer shows a number about memory in large type,** because the other systems did as well. On a phone, wide tables keep their first column.
- **Corrected:** the engine example in [Getting started](getting-started/index.md) did not compile. The sentence about slower grouping now says which question it is about. RisingWave's documented way to rules for each row is described as they describe it.
- **A [Benchmarks](benchmarks.md) page.** What was measured about Aouda 0.20.1 beside DuckDB, ClickHouse, QuestDB, PostgreSQL and Valkey: memory under pressure, live results, and columnar loading and reading. It gives the method, every system's version, durability level and settings, the losses in the same tables as the wins, what was not tested, and how to repeat it. Reading and writing by key is not published yet.
- **The first page and `llms.txt` say more exactly what access rules cover:** you declare who may see which rows, for each table and each live result, and the server enforces it on every read and every stream. Each number in `llms.txt` is printed with what must stand beside it.
- **The [comparison](compare.md)** links the benchmarks and names `pg_ivm` beside materialized views and triggers.
- **[Sizing](guides/sizing.md)** says what to do when writes are refused and do not come back, which pool large reads share, what the embedded engine refuses, and when to ask again after `STATEMENT_TOO_LARGE` soon after a load. **[Named queries](guides/named-queries.md)** and **[hot and cold](guides/hot-cold.md)** no longer promise constant-time lookups. **[Getting started](getting-started/index.md)** says that `MemoryBudget` is advisory and shows an embedded upsert that runs. The quick starts use `--data-path`.
- **[Operating Aouda with an agent](ai/index.md)** replaces the capability audit that stood at `/ai/`. It is the loop an agent runs: declare, plan, apply, check access, act on a refusal, read memory and materialized-query status, with `aouda plan` as a merge gate for a public statement with no condition over a restricted table, and the changes that open rows and pass that gate.
- **[Local CLI testing](ai/local-cli-testing.md)** has a recipe for the current CLI (`--dev-admin`, `--state-dir`). `aouda start --help` prints help and starts nothing; pages that said otherwise are corrected.
- **[Plan a declaration](guides/plan.md)** says that an offline plan does not look up declared materialized queries (BL-2206) or the tables of a database with no declared schema, and that a plan reads one environment's overlay; its CI job names the environment.
- **[Policy](auth/authorization.md#public-reach)** says that the public-reach check asks for a condition, not what it says, and that it does not cover the tables a named query joins when the `execute` has a condition (BL-2208).
- **An About page says how mature Aouda is.** [About](about.md): the latest release and the history of releases, each with its protocol version and data-directory format; what a 0.x release may break; high availability and what its test gate measured for 0.19.0; the supported platform; the licence of each artefact; and how to ask for early access.
- **A dump of 0.19.0 does not load into 0.20.x, and the pages now say so.** `aouda load` in 0.20.x reads dump version 2 only (`DUMP_VERSION_REFUSED: found=1 expected=2`), and a 0.19.0 server refuses the 0.20.x `aouda dump`. [Upgrading](guides/upgrading.md) and [Dump and load](guides/dump-load.md) told operators to cross that way.
- **`Aouda.Cli`, the `aouda` tool, is BSL 1.1, not MIT.** [Distribution and licensing](clients/distribution.md) listed it with the MIT packages; the package carries the engine.
- **A comparison page.** [Compare](compare.md) sets Aouda beside PostgreSQL with Redis, Supabase, Firebase and Convex, Materialize and RisingWave, ClickHouse with QuestDB and DuckDB, and Redis and Valkey. It starts with when to choose something else. Every statement about another product links that product's own documentation and gives the day it was read. It makes no claim about speed. The [real-time guide](guides/real-time.md) now states how much a server keeps for a returning subscriber: a table's last 10,000 changed rows, none older than 60 seconds.
- **Replication is documented as supported.** [Replication](guides/replication.md), [Single-node deployment](guides/single-node-deployment.md), [Cloud and Hub](guides/cloud-hub.md), [Kubernetes](deployment/kubernetes.md) and [Deployment](deployment/index.md) no longer carry the banner that said it was not, and the cluster commands include the certificate step they need.
- **The HTTP API reference is in parts**, one page for each area under `reference/http-api/`, with the [HTTP API](reference/http-api.md) page as the index; every anchor of the old page is on one of them. **`reference/openapi.json`** is the wire surface of 0.20.1 as OpenAPI 3.1.
- **The guides no longer show the engine's working notes.** Status headers, source maps, phase matrices, verification ledgers and test matrices are gone, the [guides](guides/index.md) page is an index of the guides, and about 400 "next train" markers for work that shipped in 0.19.0 and 0.20.0 are removed.
- **`$schema` names a URL that resolves once this site is published**: `https://aoudadb.github.io/schemas/aouda-schema.v1.json`. `aouda schema export` in 0.20.1 still writes the old address, which serves no schema.
- **Corrections**: `AOUDA__LOGGING__LOGLEVEL__DEFAULT` is `Logging__LogLevel__Default`; the settings `AckInterval` and `AllowWritePermission` were documented and had no effect; `aouda db` has three of the seven database verbs; `aouda generate` emits no hashes; a conflicting merge is `409` with a `MergeResult` and no code; a write to a replica is `503 READ_ONLY`; the note on a duplicate-row bug in materialized queries was wrong; a table's residency ceiling is a limit, not a sweep's target; the upgrade page lists formats 29 and 30.
- **The quick starts run.** The [home page](index.md), the [agent quick start](ai/quick-start.md) and [Build an app](guides/build-apps.md) failed as written: they started a server with no first admin (`503 SETUP_REQUIRED`), connected to a database nobody created, inserted into a table nobody declared (`404 TABLE_NOT_FOUND`), sent no credential, and inserted a dictionary into an embedded database that creates no table for it. They now start with `--dev-admin` (which needs `ASPNETCORE_ENVIRONMENT=Development`; the [CLI reference](reference/cli.md) says so), read the key from `AOUDA_TOKEN`, create the database, apply a three-column table, and use a typed row for embedded. The 10-minute app is the declared start: plan, start, schema diff, reload, offline code generation, and a sign-up that shows the row rule on a seeded table. A script now runs the pages' own commands in order; it was run against Aouda 0.20.1.
- **The site says what Aouda is on its first screen, in one text.** The [home page](index.md) and `llms.txt` open with the same paragraph and six claims, each with its evidence and its limit, then what Aouda does not do today and how access works during early access. Both render from one data file, and a check fails on a page that drifts, a claim without a limit or evidence, and a number without a measurement behind it.
- **`llms.txt` is a short index again** (it had grown to 35 KB), and **`llms-full.txt`** holds the site's pages in one file, built with the site.
- **The home page no longer says that a server creates tables on first insert** (it does only when schema inference is on; the embedded engine does by default), nor describes two auth systems: there is one access model.
- **An auto-increment id is never handed out twice in a table's life (BL-2198).** [Schema](guides/schema.md#scenario-5-enable-autoincrement-on-an-existing-integer-column), [HTTP API](reference/http-api/data-mutation.md#post-apidatabasesdbtablesnamerows) (`generatedValues`), [Retention](guides/retention.md#writes-below-the-horizon-expiredrows) and [Insert transforms](guides/insert-transforms.md#route-and-tee): a generated id stays spent after a restart, also when its row was deleted, truncated, expired below a retention horizon or only stored as a tee's copy — before, a restart could hand out such an id again, and a keyed tee target refused the row. Ids may have gaps: the server reserves ids in blocks of 1,000, so a crash can skip up to one block. `TRUNCATE` does not restart the counter. A promoted replica and a point-in-time restore continue above every id reserved. [Dump and load](guides/dump-load.md#what-a-dump-carries-and-what-it-does-not) carry each counter's mark (`dump.json` version 2; a version-1 dump is refused `DUMP_VERSION_REFUSED`) and the [HTTP API](reference/http-api/tables.md#get-apidatabasesdbtablesnameauto-increment) has the two routes they use, `GET …/tables/{name}/auto-increment` and `POST …/auto-increment:raise`, so an id is not handed out again across a dump and a load either. The data directory's format moves (dump and load across it; aouda `docs/dev/Upgrade-Notes.md`).
- **An explicit memory ceiling holds the page pool too when the runtime outgrows its share (BL-1007).** [Sizing](guides/sizing.md) and [Defaults](guides/defaults-reference.md): the server already took the runtime's measured memory above its planned share `T33` off the heap's limit every 10 s; the page pool's budget did not follow, so with the pool full the runtime, heap and pool together could pass `MaxTotalRamBytes` — the over-commit a container limit set to that total kills. Under an explicit ceiling the governed budget now gives up the same excess once it has held for 30 s (the pool refuses new pages over it and releases its cheapest pages first, and work spills or waits as for any lowered budget), and gets it back 32 MiB every 10 s when the runtime shrinks. A derived budget is unchanged. No configuration key. Marked next train. [HTTP API](reference/http-api.md): `GET /api/server/memory` reports the cut as `runtimeReserveCutBytes` and the budget before it as `nominalGovernedBudgetBytes`, beside `governedBudgetBytes`.
- **A schema apply judges "no columns left" only for the tables it changes.** [Schema](guides/schema.md) and the [HTTP API](reference/http-api/schema-and-branches.md#post-apidatabasesdbschemaapply): the `400 INVALID_REQUEST` refusal of a document that would leave a table with no columns (BL-1178) counts only a table whose columns the document adds, drops or renames. An edge table created with no property column through the .NET engine API, which the document leaves alone, no longer fails every apply on its database. Marked next train.
- **An empty column list for a materialized query is refused.** [Materialized queries](guides/materialized.md#defining-a-materialized-query): a spec whose `select` is `[]` is `400 INVALID_REQUEST` at `/spec/select` over HTTP, as it already was ([HTTP API](reference/http-api.md)); the .NET engine's typed creates (`CreateFilterQueryAsync`, the per-key and top-N creates) with `selectColumns: []` now throw `ArgumentException` and create nothing, and a registration or a stored definition with an empty list is refused. Before, the empty list was stored, and the result held only the source's key while the maintainers wrote every column. Leave the list out to carry every column. Marked next train.
- **A `route` to several targets answers every request row's generated id.** [HTTP API](reference/http-api/data-mutation.md#post-apidatabasesdbtablesnamerows) (`generatedValues`) and [Insert transforms](guides/insert-transforms.md#route-and-tee): each request row carries the value its own target generated, at its own index, with an example. Before, only the last target's ids came back, placed by that target's row positions, so the other targets' ids were missing and the last's were reported against the wrong rows. Marked next train.
- **A string with an unpaired UTF-16 surrogate is refused in a column batch, not stored as U+FFFD (BL-855).** [.NET client](clients/dotnet.md#a-string-must-be-valid-text) and [Bulk load](guides/bulk-load.md#column-batches-c-lead-s13-060): `ColumnBatchBuilder.SetString` throws `ArgumentException` where it wrote U+FFFD, and so does an SDK insert or row load sent as frames; the embedded `InsertBatchAsync`, `MergeAsync` and `BulkLoadAsync` of column batches refuse such a string and write nothing. Over HTTP the code is unchanged, `400 INVALID_REQUEST`. `ColumnBatchColumn.FromStrings` and `FromDictionary` refuse such a string the same way, and so does every SDK write that would send it as JSON (insert, typed insert, update `set`, batch update, write stream, bulk load, named mutation arguments and typed rows, an object of your own class nested in a value, a filter's literal), where the JSON writer sent `"\uFFFD"`. Marked next train.
- **A tee copies the rows below its table's retention horizon (BL-1070).** [Retention](guides/retention.md#writes-below-the-horizon-expiredrows): a row below the ingress table's horizon is left out of that table's own write only and counted in `expiredRows`; its tee copies land, each judged by its target's horizon, and an expired row's generated id is reported at its request row. Such a row still passes the ingress table's checks, grants and row security, so one that fails refuses the insert. An upsert into a key-less table leaves its expired rows to the insert it is, so its tees and routes keep them; `expiredRows` is reported with `returning` and summed across a route's targets. [HTTP API](reference/http-api.md): an insert whose every row expired still lands its tee copies.
- **A pinned transform target past its budget refuses the insert whole (BL-1907).** [Insert-time transforms](guides/insert-transforms.md#failure-semantics-the-batch-fails-the-row-does-not-skip): a tee, route or chain target `HotOnly` / `RefuseWrites` whose pin is past its budget is asked before anything is written, so the insert is the ordinary `503 MEMORY_BUDGET_EXCEEDED` with `Retry-After` and nothing stored, not `500 WRITE_APPLIED_RESPONSE_FAILED` with the ingress rows stored.
- **The Studio guide describes AppView, shipped in Studio 0.19.0.** [Studio](guides/studio.md): the Console and App views and their switch, the App view's lists, item and new pages, foreign-key dropdowns and account links, sign-in with the email and password of any auth database, and Access as its own pages per auth database (`/access/{auth database}/…`), which replaced Settings → Access. Written on the AppView phase branch and never merged until now.
- **A schema change a write checks or derives by waits for the writes in flight (MemExact E1b, E1c; aouda ADR 0083 `D-3`).** [Schema](guides/schema.md) and [HTTP API](reference/http-api.md) (the column alter, `BULK_LOAD_SCHEMA_CHANGED`): a primary-key change, a type change, `unique`, `references` (both tables), a `derived` expression and `autoIncrement` on wait for the table's writes in flight and refuse a write that read the table before them (`409 WRITE_CONFLICT`, retry); a bulk load whose pinned table's key or one of those rules changed before its commit is refused `409 BULK_LOAD_SCHEMA_CHANGED`. [Sizing](guides/sizing.md): a build's batches on their way to the result's writer stay on its pages (MemExact X17f).
- **The page cache is on the page pool, counted in its pages (MemExact X3, aouda ADR 0083 `D-7`).** [Sizing](guides/sizing.md): each database's cache is its account `page-cache`, a cached page read straight into pool memory (a page of up to 2 KiB into a 256 B … 2 KiB slot of a shared 4 KiB pool page, a larger one into the smallest pool page, 4 KiB … 2 MiB, that holds it), its number exact and its limit `T12`; a read larger than the cache keeps half of it counted in that unit. [Defaults](guides/defaults-reference.md): `T12` bounds the pool pages the cache holds (fewer cached pages than their raw sizes suggest; one larger than 2 MiB is not kept). [HTTP API](reference/http-api.md): on `GET /api/server/memory/accounts` the cache is `basis: pages` with `consumer: PageCache`; `chargedByConsumer.PageCache` is its pages, not a sample; a table's `memory.cacheBytes` counts those slots and pool pages.
- **The page cache's releasable bytes are read with the ledger (MemExact X3f, aouda ADR 0083 `D-3`).** [HTTP API](reference/http-api.md): on `GET /api/server/memory`, `releasableBytes` counts the page cache's pages at the same moment as `ledgerBytes`, not at the last sample — a page the cache takes is room for a reservation at once, and releasing the cache makes no room that was not already counted (before, a reservation could be refused, or a memory wait go ahead, depending on when the governor last sampled).
- **No client and no server route holds a whole result (MemExact X11, aouda ADR 0083 `D-9` 6).** [HTTP API](reference/http-api.md): `POST …/materialized-queries/{name}/query`, which answered a result whole with no `limit` and no cursor, is **retired** (`404`) — read a result through `POST …/query` with `from.table`, a page at a time; a subscription's snapshot is read by the server a page at a time from one snapshot of the table (the same rows, `SNAPSHOT_TOO_LARGE` decided first with the true count). [C# client](clients/dotnet.md): `MaxResultRows` is replaced by `MaxResultBytes` (64 MiB), which bounds a table handle's read with no `Limit` and a subscription's snapshot; `StreamAsync()` / `StreamAsync<T>()` read any size, one page held. [TypeScript client](clients/typescript.md): `materializedQueries.query` is removed; frame answers are read from the response's stream a frame at a time; `maxResultBytes` (64 MiB) bounds a snapshot (`AoudaResultTooLargeError`). [Materialized queries](guides/materialized.md), [Realtime](guides/real-time.md), [Defaults](guides/defaults-reference.md) and the pages that named the route say so.

## 0.19.0 — 2026-12-14

Server **0.19.0**, `Aouda.Client` **0.19.0** and `@aouda/client` **0.19.0** ship together, and Studio **0.19.0** pins that client once it is on npm. Protocol **4** (a 0.18.0 SDK, CLI or Studio is refused `400 PROTOCOL_VERSION_UNSUPPORTED`). Data-directory format **28**: a 0.18.0 directory is refused `DATA_DIRECTORY_FORMAT_REFUSED: found=23 expected=28`; dump with 0.18.0 and load (a database with a materialized or named query in the old form is refused `QUERY_FORM_RETIRED` at load). Backup manifest **6**, consistency token **2**, replication stream protocol **9**. See [Upgrading](guides/upgrading.md) and [Compatibility](clients/compatibility.md). The pages no longer mark this train's work `next train`.

- **The docs describe Hub as it now is (Hub-1 H07, BL-1870, BL-1983).** [Cloud and Hub](guides/cloud-hub.md#aouda-hub) §6 is rewritten for Hub's three readers: **using Hub** (sign-up, a second factor for every user, organisations and roles, invitations by single-use code, registering a server — its address and audience fixed — and opening it from Studio), **letting Hub's users into your server** (a named trust or `signup.oidc`, the lines Hub gives you, what each removal ends and how fast, the break-glass advice, what trusting an issuer accepts) and **hosting Hub** (the compose profile, the issuer name, signing keys and rotation, what Hub stores and never holds, the `Hub` settings, the routes and the `HUB_*` codes). §7 says what is true: managed clusters are not available. [Studio §9](guides/studio.md#9-hub-integration) describes Hub mode as built: `NEXT_PUBLIC_HUB_URL` at build time, sign-in with MFA, the console, the exchange at a server (memory only, renewed a minute before it ends) and what each refusal means. The credential vault, `AOUDA_STUDIO_HUB_URL`, `AOUDA_HUB_AOUDA_SERVICE_KEY` and `hub.aouda.dev` are gone from every page except a table that says what replaced them; the `Functionality-Cloud-And-Hub.md` links that went nowhere, the `aouda/studio` image name and the claim that `aouda-studio.config.json` lists servers are corrected; the lines a rewrite left on the Cloud and Hub page (the admin curl examples had lost their `Authorization` header) say what they said. `scripts/check-removed-concepts.py` refuses the earlier Hub's names and no longer exempts the Cloud and Hub page from its stand-in rule. Unreleased: marked **Hub-1, next train**.
- **The docs say what a failed Keep, a discard of a non-scenario table and a full live cap answer (BL-2063, Scenarios S12a; BL-2089).** [HTTP API](reference/http-api/formulas.md#keep-a-scenario): a Keep that fails after some of its writes landed is `500 WRITE_APPLIED_RESPONSE_FAILED` with no `Retry-After` and a remedy that says *Keep again* — neither SDK re-sends it — where it was a capacity refusal that said "not applied"; a discard of a table that is not a scenario table is `400 SCENARIO_TABLE_INVALID` whatever the caller's `delete` statements admit; the route's `SCENARIO_TABLE_INVALID` carries the route's remedy; the `SCENARIO_LIVE_LIMIT` message no longer counts the open scenarios. Both client pages and the [guide](guides/formulas.md#scenarios-a-draft-the-database-keeps) say the same.
- **A worked example at a sheet's scale (BL-2063, Scenarios S12).** [`examples/scenarios-project-model/`](https://github.com/aoudadb/aoudadb.github.io/tree/main/examples/scenarios-project-model): a 10-year project model of 3 000 formula cells (capex, opex and financing for 40 assets) and a scripted what-if session on it — 200 keystrokes of a growing draft, a low and a high case side by side, a stored draft, a Keep with one stale override (Keep is not atomic: the stale one is answered `stale` and left in the scenario), a live case and its subscriber — each step with the answer it must get, as a count and a digest of the cells. Aouda's raw-HTTP and TypeScript SDK acceptance tests drive this file against a real server, and its C# SDK test the model the file is written from. [Build a live financial model](guides/financial-model.md#step-10-what-if-cases--scenarios-not-a-scenario-column) points to it, and says why a model's running totals are written in closed form (a formula chain is at most 16 cells). Marked next train.
- **The docs describe live scenarios (BL-2063, Scenarios S11).** [Formulas](guides/formulas.md#live-scenarios-the-values-table): a scenario table declared **live** (`"scenarios": { "live": true, "values": "…" }`) has every scenario in it kept **computed** by the formula maintainer in a **values table** — only the cells whose value differs from the stored one, a null with its reason, a cell back at its stored value losing its row — which you read and subscribe to like any table; it follows the write **eventually** (a read with the write's token waits; a replica refuses the token), only the maintainer writes it (`409 FORMULA_VALUE_WRITE_REFUSED`), an override's writer must be able to read every row its closure reads (`403 FORMULA_REFERENCE_NOT_READABLE`, the hidden row not named) and whoever reads the values table sees every scenario's figures, a database keeps **16** live scenarios (`409 SCENARIO_LIVE_LIMIT`), and the page gives the cost as a measurement — about 35 ms a scenario per commit at a 1 000-cell closure, 100–155 ms at 5 000 — never a promise. Every JSON answer is output of a real server. [HTTP API](reference/http-api/formulas.md#live-scenario-tables): the declaration, the values table's shape, the writer's rule, the cap and the new code. The [.NET](clients/dotnet.md#live-scenarios) and [TypeScript](clients/typescript.md#live-scenarios) pages document the declaration, the values table's typed row and the typed refusal; the dump guide notes that a values table's rows are not dumped; `llms.txt`, the defaults reference and the compatibility notes list them. All marked next train.
- **The docs describe stored scenarios (BL-2063, Scenarios S08).** [Formulas](guides/formulas.md#scenarios-a-draft-the-database-keeps): a **scenario** is a what-if draft kept in the database as rows of a scenario table (`"scenarios": true`, seven fixed columns, security the table's); **set** records each override's `basedOn` as you read it, an evaluation can **name** a scenario (`fromScenario`, `stale` from the recorded `basedOn`, `invalid` for a stored override that names no cell today), **discard** deletes it, and **Keep** applies each override as your own conditional write, answered per override (`kept`, `stale`, `refused`, `invalid`) — **Keep is not atomic**, and Keep again continues without writing a value twice; the page says how private drafts work and that two users' drafts of one name share each cell's row. [HTTP API](reference/http-api/formulas.md#scenarios-set-evaluate-discard-and-keep): the three routes with every field, the scenario table's shape, `SCENARIO_TABLE_INVALID`, the evaluate set's `scenarioTable` / `scenario`, `invalid` and `fromScenario`, and the `scenarios` member of create-table. The [.NET](clients/dotnet.md#stored-scenarios) and [TypeScript](clients/typescript.md#stored-scenarios) pages document the scenario handle, [Build a live financial model](guides/financial-model.md#step-10-what-if-cases--scenarios-not-a-scenario-column) answers how to keep a low and a high case (scenarios, not a key column), and `llms.txt` and the [compatibility notes](clients/compatibility.md) list them. All marked next train.
- **The docs describe the what-if evaluation (BL-2063, Scenarios S04).** [HTTP API](reference/http-api/formulas.md#evaluate-a-what-if-formula-cells): `POST /api/databases/{db}/formulas/evaluate` takes sets of overrides — an input, or a formula row's driven column, "typing over" a computed figure — and answers, per set, which formula cells would change (`stored`, `value`, `reason`) and each override's `stored` value and `stale` flag; it writes nothing and never rounds a value. The page gives the body and answer field by field, what an override may target and each refusal (`FORMULA_OVERRIDE_INVALID`), the bounds (`FORMULA_EVALUATE_TOO_LARGE`: 16 sets, 1 000 overrides a set, 100 000 cells, 10 s), the token rule, `503 FORMULA_NOT_MAINTAINED` on a replica or a branch, what is not predicted (unique and foreign keys, derived and server-time columns, a materialized query's result), and the security rule — an override on a row the caller may not read is answered as a missing row, a cell that reads one is `withheld` — with an example run against a real server. [Formulas](guides/formulas.md#what-if-evaluate-without-writing) gains a "What if?" section; the .NET and TypeScript pages document `EvaluateAsync` and `client.evaluate`; "Not there, by decision" now says a *structural* what-if is not there. Stored scenarios, Keep and live scenarios are later steps of the same phase and not described yet.
- **A table has a schema-evolution setting, `declarative` by default, and a write can add the columns it names (BL-1179).** `declarative` (only `schema apply` changes the table; `409 SCHEMA_EVOLUTION_FORBIDDEN` for explicit DDL and for a write naming an unknown column — it replaces `DECLARATIVE_SCHEMA_DDL_FORBIDDEN`), `inferred` (explicit DDL allowed, and a write adds the columns it names, nullable) or `open` (as `inferred`, and a write widens a column along the lossless promotions). Set at create (`POST …/tables`), by the database's default (`POST /api/databases`, the declaration's `databases.<name>.schemaEvolution`), by a schema file's table, or later by `PUT …/tables/{name}/options` with the setting alone; read back from `GET …/tables/{name}`. A write's optional `shape` (`{"At": "Timestamp"}`) types the columns it adds; `409 BULK_LOAD_SCHEMA_CHANGED` refuses a bulk load whose pinned column changed. `Aouda:Schema:InferenceMode` is `Off` (default), `Inferred` or `Open`; `On` and `Extend` are gone. The C# client's reconcile (`AutoReconcileSchema`, `ReconcilePolicy`) is deleted: a typed insert or update sends the `shape` of the columns its row type or set object has and the table lacks. Pages: [Schema](guides/schema.md#schema-evolution), [Schema management](guides/schema-management.md), [Defaults](guides/defaults-reference.md#schema-evolution), [HTTP API](reference/http-api.md), [.NET client](clients/dotnet.md), [TypeScript client](clients/typescript.md), [Getting started](getting-started/index.md), [Declared databases](guides/declared-databases.md).
- **The docs name protocol 4 for the next train, after 0.18.0 (StudioControl).** [HTTP API](reference/http-api.md): `X-Aouda-Protocol-Version`, the realtime `auth` message's `protocol_version` and `auth_ok.protocol.version` are `4`; a client that names `3` (`Aouda.Client` and `@aouda/client` of 0.18.0) is refused `400 PROTOCOL_VERSION_UNSUPPORTED`, and the version history gains row 2.21 for StudioControl's wire additions. [Compatibility](clients/compatibility.md) gains the next-train row (protocol `4`; the 0.18.0 row stays `3`); [Real-time](guides/real-time.md), [.NET client](clients/dotnet.md) and [TypeScript client](clients/typescript.md) show `4`.
- `guides/schema.md`, `guides/sizing.md` and `clients/compatibility.md` name `/api/databases/{db}/tables` where they said `/api/tables`; `reference/http-api.md` and `guides/studio.md`: a residency-only policy change may leave `storageTemperature` out (StudioControl IR).
- **[Studio](guides/studio.md) describes what Studio does after StudioControl (StudioControl S15)**: the Memory & storage console, a table's Storage & memory tab, database memory and options, backups with progress, history and a destination test, CSV / JSON / JSONL import, whole-table export, server settings (log levels, node disk and CPU, config field mutability, checkpoint, declaration Apply), and says the slow-queries page lists log lines and the alerts run in the browser; the memory slider and the replication-mode and read-preference editors it described are gone. [HTTP API](reference/http-api.md): the table routes are headed with the paths the server serves (`/api/databases/{db}/…`), the nonexistent `GET /api/query` and "GET rows / export" are gone, and `inspect`, `jobs`, `columns:order` and `/api/server/shutdown` are documented; a residency-only policy change must still name `storageTemperature`.
- **Maintenance now: flush, demote, checkpoint (StudioControl S04).** [HTTP API](reference/http-api.md): `POST /api/databases/{db}/tables/{name}:flush`, `POST …/tables/{name}:demote` and `POST /api/databases/{db}/checkpoint` — flush a table, demote its hot segments, checkpoint a database now, with the `timeoutSeconds` bound and the codes `DEMOTION_INCOMPLETE`, `MAINTENANCE_NOT_APPLICABLE`, `MAINTENANCE_TIMED_OUT`. [TypeScript client](clients/typescript.md): `tables.flush(name)`, `tables.demote(name)`, `databases.checkpoint(db)`. [Hot and cold](guides/hot-cold.md) no longer says demotion is not exposed over HTTP.
- **Database options after create, and a table's seal and memory intent (StudioControl S03).** [HTTP API](reference/http-api.md): `PATCH /api/databases/{db}` — a database's memory share cap and weight after create, with what each change did (its default temperature is not taken until a new table reads it); `options.memoryWeight`; the policy's `sealRows`, `sealBytes` and `memoryIntent`. [TypeScript client](clients/typescript.md): `databases.update(name, …)`, and `updatePolicy`'s residency and sealing members. [Server configuration](guides/server-configuration.md): an undeclared database's memory members change at runtime.
- **Backup jobs, run history, destination test (StudioControl S05).** [HTTP API](reference/http-api.md) documents `async` on the trigger, `GET /admin/backup/jobs/{id}`, `GET /admin/backup/runs`, `POST /admin/backup/destination:test`, the schedule's `nextRunUtc` and `lastRun`, `BACKUP_JOB_NOT_FOUND`, and `backupProviders` naming `s3`; [TypeScript client](clients/typescript.md) the matching SDK members.
- **Runtime log levels, and what survives a restart (StudioControl S06).** The HTTP API's `/admin/config` describes `logging.categories` and the logging answer (`levelSource`, `categories`, `effectiveLevels`) and `/admin/node` its `disk` and `cpu`; [Defaults reference](guides/defaults-reference.md) gains "Changing levels while the server runs"; [Server configuration](guides/server-configuration.md) §4 no longer says memory budgets and the log level are in-memory only — they are saved and applied again at start (a level saved before this release is not: set it again).
- **`reference/http-api.md` documents `GET /api/databases/{db}/tables/{name}/stats` and `GET /api/databases/{db}/tables:stats`** (StudioControl S02) — a table's rows, memory, segments by tier, cold bytes on disk and policy, for one table or every table the caller may read in full. [TypeScript client](clients/typescript.md): `tables.stats(name)` and `tables.statsAll()`.
- **`clients/typescript.md` documents every `@aouda/client` call it lacked (StudioControl S01).** Database inspect, quarantine and unquarantine, the `tables` members, `promoteAllColdForUpdate`, the declaration's plan, reload and last reload, notifications, capabilities, shutdown, the pooled materialized-query refresh, bulk-load list and force-abort, and the consistency-token and circuit-breaker helpers. It no longer shows `admin.capabilities()` as it was documented, a flat `config.patch({ memoryBudgetMb, loggingLevel })` the server refuses, an object argument to `schema.history`, or a `SchemaChange.type` list with two removed types. [TypeScript client](clients/typescript.md).

## 0.18.0 — 2026-12-01

Server **0.18.0** (tag `v0.18.0`), `@aouda/client` **0.18.0** and `Aouda.Client` **0.18.0**. No Studio shipped with it: its `@aouda/client` pin stayed **0.16.0**. Protocol **3**. Data-directory format **23**.

- **`Aouda:Memory:FlushAlwaysHotFirst` and `Aouda:Catalog:Residency:EvictionEnabled` are removed (BL-1831).** The first switched in the hot-first flush from before P53, the second turned off the eviction of a table's catalog residency (a shard is pure cache); a flush always writes the one representation the ceiling admits, and eviction is always on. A configuration that still sets either gets a start-up warning that nothing reads it. See [Defaults reference](guides/defaults-reference.md).
- **A definition change is admitted at the WAL's refusal line (BL-2024).** With definition changes logged (BL-2017), a materialized query's create, and every named query's or named mutation's change, was refused with `503 WAL_CAPACITY_EXCEEDED` once the WAL reached `T27`; it is admitted up to `MaxWalBytes` again, so a create under a full WAL succeeds and its build waits for room. [Sizing](guides/sizing.md).
- **A request body sent with a content type the route does not read is `415 REQUEST_CONTENT_TYPE_UNSUPPORTED` (BL-1927).** `text/plain`, or no `Content-Type`, where a route reads JSON was the framework's ProblemDetails with no `code`; it is now in the route's own error envelope with the code, like the other request-body refusals. Both SDKs send JSON, so nothing changes for a call made through them.
- **A server whose memory budget cannot verify a password says so at the start (BL-1851).** A password needs at least 122 MiB of `Aouda:Memory:MaxTotalRamBytes`; below it every sign-in is refused `400 STATEMENT_TOO_LARGE`. The server still starts (keys and tokens work) and logs one warning naming the setting and the minimum. See [Sizing](guides/sizing.md).
- **`Aouda:Memory:HotAdmissionEnabled`, `Aouda:Memory:ColdMetadata:Enabled` and `Aouda:Catalog:Residency:Enabled` are removed (BL-1831).** Each only restored an older engine; hot admission, cold-metadata residency and the lazy catalog open are always on, and a configuration that still sets one gets a start-up warning that nothing reads it. See [Defaults reference](guides/defaults-reference.md).

- **An `os` database syncs its log before a catalog change, a backup or a clean shutdown is made durable (BL-2023).** A power loss could otherwise leave the catalog with a table its log never created, or cut the log below a backup's position. One `fsync` each; `strict` is unchanged. [Write durability](guides/write-durability.md).
- **Replication is protocol 7, and a replica skips definition changes (BL-2017).** A replica of an earlier build is refused at the handshake rather than stopping mid-stream; a materialized query, named query or named mutation changed on the primary after a replica bootstrapped is not on the replica (BL-2022). [Replication](guides/replication.md).
- **A point-in-time restore has the target time's materialized queries, named queries and named mutations (BL-2017).** A definition change is now logged, so the restore takes the backup's definitions and rolls them forward to the target, on a new host and on the same host alike; before it, a new host got the backup's definitions and the same host kept its own. A materialized query's result table whose query was dropped is removed at the next open. [Backup](guides/backup.md) §4, [Restore to a new host](guides/restore-to-a-new-host.md).
- **The WAL cap and the rebuild spill ceiling read the data directory's own volume (BL-1844).** Both are a fraction of the free space of the volume the database's directory is on; on Linux they read the free space of `/`, so with the data directory on its own mount (a container's volume) the WAL cap followed the wrong disk. [Sizing](guides/sizing.md), [Defaults reference](guides/defaults-reference.md), [Materialized queries](guides/materialized.md).
- **The access text is about the place it stands in again (BL-1867).** The 0.16.0 edit had put one sentence (*"Access is a principal's statements. The credential is an `aouda_` key or a session; ..."*) in place of 344 lines in 41 pages, comments in place of the credential in code, and a second sentence 25 times in the [HTTP API](reference/http-api.md). Each is written again for principals, and the table rows and routes that edit removed whole are back (`schema/apply`, `schema/diff` and the branch routes in the HTTP API; the counters of refused keys in [Keys that survive a wipe](guides/keys-that-survive-a-wipe.md#counting-refused-keys)). Every example that holds a credential compiles. If you copied a connection example from these pages on or after 2026-11-18, copy it again. [Cloud and Hub](guides/cloud-hub.md) still has the old lines.
- **A statement's `where` is `{ "and": [ ... ] }` (BL-1867).** The access chapter taught a single condition, `"where": { "column": ..., "op": ..., "value": ... }`; the server has always refused that (`AUTH_POLICY_INVALID`; `DECLARATION_SHAPE_INVALID` in a plan). Every example and the [grammar](auth/authorization.md#row-conditions) are corrected.
- **Who may read a materialized result is said right (BL-1867).** Since 0.16.0 a result is a table of its own name: its own `read` statements decide, and a `where` on the source table does not scope the result. These pages still said that a result carried its source's security. If you restrict a source with a `where`, [restrict its results too](guides/materialized.md#232-who-may-read-a-result-its-own-statements).
- **A subscription needs a credential on both listeners, and so does a named-query batch.** `anonymous` runs named queries and mutations over HTTP, one per request (a batch needs a credential); the WebSocket and long-poll connect answer it `AUTH_CREDENTIAL_MISSING` ([Direct client access](guides/direct-client-access.md#credentials-on-each-listener)).
- **Bulk load, seed, a branch insert and creating an edge table need `write` on `<db>/table/*`.** The pages said a statement on the tables being written was enough; the server refuses that (`403 AUTH_POLICY_DENIED`, whose `remedy` names `<db>/table/*`). See [Route actions](reference/http-api/access.md#route-actions).
- **An embargo refuses no write (since 0.16.0).** The HTTP reference and the TypeScript page still said that it did.
- **The request quota counts each key on its own; the socket limits count the principal** ([Quotas and cost](guides/direct-client-access.md#quotas-and-cost)).
- **There is no access gate in `schema diff` (BL-1871).** Five pages still said that CI fails when a change widens what a browser reads. Nothing does: review the diff of the named queries and of `aouda.json` ([Schema CI/CD](guides/schema-cicd.md)).
- **The code on these pages is whole again (BL-1865).** The 0.17.0 edit of 2026-11-23 removed, with the `next train` markers it was for, every empty `()` and `[]` and the indentation of the code in 80 pages (`await client.connect;`, `let rows: Trade = ;`, JSON such as `"missing":,`), and 18 passages whole: among them the single-node profile, the durability tables, two tables of the bulk-load page, the .NET client's absent-cell example and its list of refused combinations, and the hot/cold settings table. All of it is back as it was; the markers stay removed. **If you copied an example from these pages on or after 2026-11-23, copy it again.**

## 0.17.1 — 2026-11-23

Server **0.17.1** / `@aouda/client` unchanged (**0.17.0**) / `Aouda.Client` **0.17.1** (NuGet lockstep). Studio pin unchanged. No data-directory format bump (stays at **21**).

- **`ORDER BY` sorts `Byte`, `Bool` and `Float32` (BL-1774).** Named-query `orderBy` / `orderByChoices` / `perKey.orderBy` and ad-hoc `ORDER BY` accept those types. `Guid`, arrays and vectors stay unordered. Pages: [Browser-tier read limits](guides/browser-tier-read-limits.md), [HTTP API](reference/http-api.md).

## 0.17.0 — 2026-11-23

Server **0.17.0** / `@aouda/client` **0.17.0** (npm when [aouda-client-ts#79](https://github.com/aoudadb/aouda-client-ts/pull/79) merges) / `Aouda.Client` **0.17.0**. Studio pin stays **0.16.0** until its train. Data-directory format **21**; backup manifest **4**. Correctness-Hardening + Durability-1 + current refresh rebuilds.

- **[Backup and restore](guides/backup.md) says what a backup and a restore do.** A backup needs no quiesced database: writers wait for its fence for at most 5 seconds and are never failed by it. A point-in-time restore keeps the rows that were in a write buffer when the backup ran, returns one row per key across a table created after the backup, lands on a commit boundary and refuses a target before the backup. Retention has **no default**: nothing is pruned until you save a policy.
- **A restore refuses a damaged blob and never opens a half-restored database.** Every blob a restore reads is checked against its SHA-256 and length as it is read; a mismatch refuses the restore with `BACKUP_BLOB_DAMAGED` (409) naming the file and the set. A point-in-time restore's window is checked for every database before anything stops. A restore that stops part-way leaves its database refusing to open (`RESTORE_INCOMPLETE`) until a restore of it completes. Pages: [Backup and restore](guides/backup.md), [Restore to a new host](guides/restore-to-a-new-host.md), [HTTP API](reference/http-api.md), [CLI](reference/cli.md), [Getting started: backup](getting-started/backup.md).
- **A damaged WAL frame refuses the open instead of being read past.** [Write durability](guides/write-durability.md): the torn tail of the log's last write is trimmed, as before; a frame that fails its check anywhere else refuses the database's open with `FILE_FORMAT_REFUSED: kind=wal-segment`, naming the segment and the position. A server keeps that database quarantined and opens the others; `unquarantine?salvagePastCorruptWal=true` skips the frame.
- **New: [Restore to a new host](guides/restore-to-a-new-host.md).** The runbook: a fresh server pointed at the destination, or `aouda backup restore <id> --to <dir> --from <destination>` offline; exact or to a time; what it refuses; a restored copy must archive to its own destination while its source runs.
- **New: [Dump and load](guides/dump-load.md).** `aouda dump` and `aouda load` are how data crosses a data-directory format change. A dump is not a backup, holds secret-class values, and does not carry passwords or branches.
- **[CLI reference](reference/cli.md): `aouda backup`, `aouda dump`, `aouda load`.** Every verb, flag and exit status.
- **[HTTP API](reference/http-api/backup-and-cluster.md#backup-and-restore-admin-routes): the backup routes match the server.** Added `GET /admin/backup/{id}`, `POST /admin/backup/prune`, `GET` / `PUT /admin/backup/retention`; `list` has `complete` and `members`; restore answers `notInSet` and `branches`; every error has a code and a string `remedy`. **Fixed: the trigger answers `202`, not `200`, and S3 destinations are supported** (only `azure://` and `gcs://` are refused).
- **[Write durability](guides/write-durability.md) states what each level loses.** A table gives, per level, what a process crash, a power loss and a lost disk lose; a damaged log is refused, never read partly. A `strict` table may live in an `os` database, and a database's level can move to `unlogged` / `memory`, which retires its WAL and ends its point-in-time window.
- **[Upgrading](guides/upgrading.md): formats 19 and 21, and the way across.** Format 21 refuses a 19 directory (`DATA_DIRECTORY_FORMAT_REFUSED: found=19 expected=21`); backup format 4 refuses a version-3 backup; the WAL archive manifest 2 refuses an older archive. The procedure is `aouda dump` on the old build and `aouda load` on the new.
- **Replication is plainly not supported (fixed).** [Replication](guides/replication.md), [Single-node deployment](guides/single-node-deployment.md), [Cloud and Hub](guides/cloud-hub.md) and [Kubernetes](deployment/kubernetes.md) carry one banner without a release number, and the promises of failover, high availability and a "zero-config cluster" are gone. Every `strict` bulk load now writes its frames.
- **The pages around backup say what the engine now does.** [Bulk load](guides/bulk-load.md): a multi-table load is atomic with or without WAL frames, a committed job whose catalog write failed is retried until it lands, a load's frames are always written, and `strict` is allowed in an `os` database. [HTTP API](reference/http-api.md): the new `507 DISK_FULL` and `503 WAL_FAILED`, `409 PROMOTION_INCOMPLETE`, and the operation a batch's `400` / `409` / `500` failed at. [Sizing](guides/sizing.md), [defaults](guides/defaults-reference.md) and [materialized queries](guides/materialized.md): at a full WAL a result's maintenance is still admitted. [Primary-key indexing](guides/pk-indexing.md): a key held twice on a `Strict` table is collapsed by the next DELETE or UPDATE, and an ALTER from `Strict` waits and flushes. [Server configuration](guides/server-configuration.md): the backup schedule lives in `_settings`. [Studio](guides/studio.md): the Backups page's point-in-time restore, retention and prune remain for a later Studio train. [TypeScript](clients/typescript.md) and [.NET](clients/dotnet.md) clients: the backup surface, `remedyText`, the one-hour timeout and the consistency token after a restore.


## 0.16.0 — 2026-11-18

Server **0.16.0** / `@aouda/client` **0.16.0** / `Aouda.Client` **0.16.0** / Studio **0.16.0**. Data-directory format **19**; replication protocol **6**. Principals train (ADR 0071).

- **The p43 auth-setup example is principals and statements (BL-1618, 0.16.0).** It no longer names `db_writer`, resolvers or entitlements, and it holds no password.

- **Review of the principals pages (BL-1464, 0.16.0).** A session token's claim is `email`. A refresh of a disabled principal is `423 AUTH_ACCOUNT_DISABLED`; the access token is `401 AUTH_CREDENTIAL_REVOKED`, and the sessions end. A session used outside its database limit is `403 AUTH_POLICY_DENIED` with `reason: credential-limit`. Create, get and list of a database omit `keys`. Omitting `databases` at sign-in is a session with no database limit.

- **Guides, deployment and examples no longer describe the 0.14 access model (BL-1464, 0.16.0).** Partition security, key kinds and the access-surface page are gone from the guides. `guides/access-surface.md` is deleted. What a removed input now gets is [Moving from 0.14](auth/migrating-from-0-14.md).

- **[HTTP API](reference/http-api.md) and a new [CLI reference](reference/cli.md) (BL-1464, 0.16.0).** The access section of the HTTP reference is principals, credentials and policy: `whoami`, the access routes, the key and session calls, and one error body with a `remedy`. `reference/cli.md` is `aouda --help` as of this release: `keys new`, `keys new-root`, `keys derive`, `whoami`, `login --oidc`, `policy explain`, `plan` (including `--data-dir`).

- **The access chapter is rewritten around principals, policy and credentials (BL-1464, 0.16.0).** [Access](auth/index.md) states the model in those three words. New pages: [Principals](auth/principals.md), [Policy](auth/authorization.md), [Credentials](auth/credentials.md), [whoami and remedy](auth/whoami.md), and [Moving from 0.14](auth/migrating-from-0-14.md), which is the only page that still names a 0.14 concept, and says what that input now gets. [Setup](auth/setup.md), [Architecture](auth/architecture.md), [Client integration](auth/client-integration.md), [Use cases](auth/use-cases.md), [Auth reference](auth/reference.md) and [Getting started: authentication](getting-started/auth.md) use the same words. A browser holds no key. A key in an example is `aouda_<id>` or a placeholder that fails the checksum.

- **New: [Declare a server in one file](guides/declaration.md) and its [reference](reference/declaration.md) — `aouda.json`, named by `Aouda:Declaration` (BL-1463, 0.16.0, breaking).** The databases, their schema files and their roles are one JSON file (`{ "version": 1, "databases": { ... } }`, comments and trailing commas allowed) that the server reads from the one path in `Aouda:Declaration` (`--declaration`, `AOUDA_DECLARATION`) and from no other: there is no default path, and an unset setting is `declaration: none`. `Aouda:Environment` (`--env`, `AOUDA_ENVIRONMENT`) merges `aouda.<env>.json` over it by RFC 7396, and a schema file's path is relative to the file. A published JSON schema, [`schemas/aouda-declaration.v1.json`](schemas/aouda-declaration.v1.json), checks it in an editor. Every `Aouda:Databases` setting is **refused** (`SETTING_REMOVED`, naming the member of `aouda.json` that replaces it): the mapping is in the guide, and [Declared databases](guides/declared-databases.md), [Server and multi-database](guides/server-multi-database.md), [Defaults reference](guides/defaults-reference.md), [Storage](guides/storage.md), [Hot / cold](guides/hot-cold.md), [Partitioning](guides/partitioning.md), [Replication](guides/replication.md), [Write durability](guides/write-durability.md), [Schema management](guides/schema-management.md), [Schema CI/CD](guides/schema-cicd.md), [Plan a declaration](guides/plan.md) and the Docker, Linux and Kubernetes pages now show the file. The chart value is `declaration.file`, and the chart sets `Aouda__Declaration` for you. [Declaration Finding Codes](reference/plan-codes.md) adds `DECLARATION_VERSION_UNSUPPORTED` and `DECLARATION_OVERLAY_INVALID`.

- **`@file` arguments for every `aouda` command (BL-1586, 0.16.0).** See [Plan a declaration](guides/plan.md#the-command) and [Windows](deployment/windows.md#the-aouda-command-on-windows).
- **`--state-dir` / `AOUDA_STATE_DIR` for `aouda start`, `stop`, `status` and `doctor` (BL-1587, 0.16.0).** Two local servers no longer share one state file. See [local CLI testing](ai/local-cli-testing.md#two-local-servers-at-once).
- **A missing database answers 401, documented; the server log now says when it is the database (BL-1585, 0.16.0).** See [the HTTP API reference](reference/http-api/access.md#a-missing-database-answers-401).

## 0.15.0 — 2026-11-16

Server **0.15.0** / `@aouda/client` **0.15.0** / `Aouda.Client` **0.15.0**. Studio pin follows npm. No data-directory format bump (stays at 18).

- **New page: [Declare a deployment](guides/declare-a-deployment.md).** One complete, working set for a multi-service deployment, every file run through `aouda plan` and a real `aouda start` / `aouda reload`: `aouda.json` with two data databases and one auth database, a role with a named-mutation `execute` and a table permission, an identities file (`server_admin`, two `service_role`, `public`, one `scoped_service` feeder), a compose file with file secrets, the plan step (on the host and on a CI runner), wipe-and-start, the feeder pattern end to end and `aouda reload`. Linked from getting-started, auth, deployment, the guides index, AI and `llms.txt`.
- **A declaration file, so `aouda reload` works in a container.** `/etc/aouda/aouda.json` (Windows `%ProgramData%\Aouda\aouda.json`), `AOUDA_CONFIG_FILE` or `--config` ([Server configuration §4a](guides/server-configuration.md#declaration-file), Docker); the exit statuses (78 for a named file that is missing, empty, a directory or malformed; 1 for an unreadable one), the new plan finding `SOURCE_FIXED_AT_START`, and why a compose file must mount the **directory**, not the one file.
- **One table: what a reload changes and what takes a restart** ([Server configuration](guides/server-configuration.md#reload-or-restart)), collecting what was spread over `restartRequired`, two bullet lists and a sentence of the defaults reference; an `env` secret cannot change in a running process.
- **Helm: `declaration.config`, `declaration.restartOnChange`, `extraEnv`, `extraEnvFrom`, `extraVolumes`, `extraVolumeMounts`** ([Kubernetes and Helm](deployment/kubernetes.md#declaring-databases-keys-and-schema-files)).
- **.NET client: waiting for a starting server and `AddAouda`** ([.NET client §3a, §3b](clients/dotnet.md#waiting-for-the-server-to-start)): `WaitUntilReadyAsync`, `GetReadinessAsync`, `AoudaServerStartingException` (kept out of the circuit breaker and `AuthFailurePolicy`), `ApiKey` trims a trailing newline, and `Aouda.Client.Extensions.DependencyInjection`.
- **Schema: a table may carry a `description`** (documentation in the file only, not stored, not diffed; [Schema reference](guides/schema.md)), and **the four security members on a materialized query** (`authMode`, `permissionColumn`, `permissionDimension`, `rlsResolverName`) are explained: never read, the result follows its source table's security; delete them ([Materialized queries](guides/materialized.md#232-who-may-read-a-result-its-own-statements), [Upgrading](guides/upgrading.md)).
- **Feeders:** [Client integration](auth/client-integration.md) and [Keys that survive a wipe](guides/keys-that-survive-a-wipe.md) say what to use instead of a user-linked key (a declared `scoped_service` key with an `execute` role) and what it cannot do yet (no per-source write isolation on a declared key).
- **DeclareEC-Hardening correctness** (server): keyed UPDATE race, formula bulk-load / freshness, RLS write checks, vector flush atomicity — see the engine [CHANGELOG](https://github.com/aoudadb/aouda/blob/main/docs/CHANGELOG.md#0150--2026-11-16).

## 0.14.0 — 2026-11-15

Server **0.14.0** / `@aouda/client` **0.14.0** / `Aouda.Client` **0.14.0**. Studio pin follows npm. No data-directory format bump (stays at 18).

- **New: `aouda plan` — would the start refuse this declaration, and why? `aouda keys check` and `aouda schema check` are gone (BL-1463, 0.14.0).** [`aouda plan`](guides/plan.md) takes the arguments `aouda start` takes, reads the configuration the start reads, runs the start's own checks offline and prints every finding at once (the codes are in [Declaration finding codes](reference/plan-codes.md)): exit `0` when the start would not refuse, `1` when it would, `64` for misuse. It needs no server and no data directory and writes nothing. `--skip-secrets` lets a CI runner that has no secrets check everything that does not need them (`SECRET_NOT_READ` counts what it skipped). **Breaking:** `aouda keys check` and `aouda schema check` are unknown subcommands (exit `64`); use `aouda plan --Aouda:Auth:Keys:File=X` and `aouda plan --Aouda:Databases:app:Kind=data --Aouda:Databases:app:SchemaFile=F [--Aouda:Databases:app:SchemaEnvironment=E]`; a schema that is not declared is checked with `aouda schema diff`. The exit status `2` of both old commands ("could not check") is gone, and `keys check`'s declaration listing is not carried over. The page `guides/schema-check.md` is replaced by `guides/plan.md`.
- **`aouda plan --server`: what would a deploy change on a running server? (BL-1463, 0.14.0).** [`aouda plan --server URL --key-file PATH`](guides/plan.md#against-a-running-server---server-bl-1463-0140) (or `--key-env NAME`) runs the offline plan and, when it finds no error, sends the server a **candidate** — the declaration with every secret as its SHA-256 hash and every schema file as its merged document — on `POST /api/admin/reload?dryRun=true`. The server plans it under its own settings against its data directory and writes nothing; the plan lists the `changes` (databases, schema, roles, keys with fingerprints, open sessions a revocation would end, `restartRequired`) and exits `0` (nothing to change), `2` (changes), `1` (errors — the server is not contacted when the offline plan already has one), `69` (the server could not be planned against: unreachable, a redirect, busy, rate-limited, starting, too old) or `77` (the key was refused). The key comes from a file or a variable only (`--key` is refused, unrepeated; no `AOUDA_SERVER` / `AOUDA_TOKEN` fallback), is sent only to the URL named (no redirect is followed) and printed nowhere; the server opens no path the body names. `--skip-secrets` against a server lists the entries it could not resolve under `changes.keys.unresolved` and touches none of their rows. New error code `RELOAD_CANDIDATE_NOT_APPLIED`: a body posted to `POST /api/admin/reload` without `dryRun=true` is refused unread (a posted declaration is only ever planned). New plan-only codes `PLAN_TARGET_UNREACHABLE` and `PLAN_TARGET_REFUSED` in [Declaration Finding Codes](reference/plan-codes.md); the body is documented in the [HTTP API](reference/http-api.md).
- **A refused start reports every problem at once, with codes, and creates nothing (BL-1463, 0.14.0).** `aouda start` now checks the whole declaration — the settings, `Aouda:Databases`, the identities file and every secret and schema file it names — before it opens anything, and reports every problem it finds, each with a stable code, the setting and source (or the file and JSON pointer) it is about, and what to do. A declaration that is refused creates no database. The codes `CONFIGURED_KEYS_INVALID`, `DECLARED_DATABASES_REFUSED`, `DECLARED_SCHEMA_REFUSED` and `DECLARED_ROLES_REFUSED` are replaced by one code per problem: a script that matched them must match the new ones. A start refused for its configuration exits 78, as BL-1461 (below) made it; a start whose only problem is a file that could not be read yet (a volume not yet mounted) exits 1, so a supervisor restarts it. Standard error carries the findings in `aouda plan`'s format, headed `aouda start`, instead of BL-1461's `<CODE>: <message>` line: a script that matched that line must match `error    <CODE>` lines. New page: [Declaration Finding Codes](reference/plan-codes.md); [Declared Databases](guides/declared-databases.md#the-order-a-start-follows), [Schema Management](guides/schema-management.md), [Keys That Survive a Wipe](guides/keys-that-survive-a-wipe.md), [Upgrading](guides/upgrading.md) and the [Linux exit-code table](deployment/linux.md) say so; the Linux table now lists `aouda plan` and `aouda reload` exit statuses.

- **A key change is not a deploy: `aouda reload` (BL-1427, 0.14.0).** A running server re-reads its declaration — the identities file's content, a new `Aouda:Databases` entry, a declared database's schema file and roles, a first auth-database link — validates it exactly as `aouda start` would, changes nothing when any finding is an error (`422 RELOAD_REFUSED`, every finding at once), and otherwise converges it in the start's order: `POST /api/admin/reload` (a server key only) or `aouda reload --key-file` / `--key-env` (exit `0` nothing to change, `2` applied, `1` refused or partial). A retracted key's WebSocket and long-poll sessions end before the answer; a secret rotated in place is never refused on both sides. `?dryRun=true` answers the same plan and writes nothing. Settings a reload cannot apply (the identities file's path, the server key, the listener, memory, a database's operational fields, `SchemaAllowDestructive`) are listed under `restartRequired`; a reload never applies a destructive schema change and never retracts the server key the process started with (the dev admin's included). See [HTTP API](reference/http-api.md), [Keys That Survive a Wipe](guides/keys-that-survive-a-wipe.md), [Declared Databases](guides/declared-databases.md) and the new reload-only code `SOURCE_NOT_RELOADABLE` in [Declaration Finding Codes](reference/plan-codes.md).
- **A schema dry run refuses an added column the apply refuses (BL-1427, 0.14.0).** A dry run (`dryRun: true` on a schema apply, and a reload's dry run) used to plan an added array, server-time or identity column that is not nullable, which the apply then refuses on any existing table — so a plan could pass a schema file the next `aouda start` refuses. The dry run now reports it `Failed` with the apply's own reason, and a reload refuses it whole (`422`, `SCHEMA_CHANGE_REFUSED`) instead of stopping part-way.
- **Formulas: a guide, a live financial model, the HTTP reference and both client pages (ADR 0072, 0.14.0).** A table may declare an `Expression` column that drives another column: a row whose formula is null is an input, a row with a formula is computed and kept current by the server. The new [Formulas](guides/formulas.md) guide covers the column and its rules, input and formula rows and the row guard, writing a formula (validated at commit: references by full strict primary key and the three shorthands, type fit, cycles, depth 16, 100 000 cells), eventual consistency and token reads of a formula table, a failed cell as null and `explain`, live subscriptions, security (the table's own, plus the writer's read check), DDL, recovery, limits, known issues and every `FORMULA_*` code. [Build a live financial model](guides/financial-model.md) walks a three-year, two-department P&L and a balance sheet through raw HTTP, C# and TypeScript — inputs, one relative formula per line, a diamond, a live subscription, a division by zero and its `explain`, refusals, and a department row condition — each step run against a real server. [HTTP API](reference/http-api/formulas.md#explain-a-formula-cell) gains the `Expression` type, `POST …/tables/{table}/explain`, the `cellRef` node in formulas, fourteen error rows and version 2.19; [.NET](clients/dotnet.md#8c-formula-tables-adr-0072-0140) and [TypeScript](clients/typescript.md#13a-formula-tables-adr-0072-0140) describe the builders, `Formula`, `explain` and the typed errors. [Backup](guides/backup.md) names a point-in-time-restore issue (BL-1485). This replaces the materialized-values pages, which described a feature that never shipped: `_mv_` is an ordinary table-name prefix again.
- **Setup mode only for a data directory never set up; three probes with one meaning each; the port open during the start (aouda BL-1462, 0.14.0, breaking).** A declared server key ends setup mode: the server auth database is created with no user and the key operates the server, so a declarative deployment needs no admin password. A data directory that has been set up never re-enters setup mode; with no user, no active server key and nothing declared the start is refused (`SERVER_HAS_NO_OPERATOR`). The listener opens before the start sequence, so `/startup` is `503` while it runs (and `200` after it, setup mode included), `/ready` shows `not_initialized`, `server_starting` and the new `schema_applying` with `progress: { done, total }`, and every other request is `503 SERVER_STARTING`. `/health` is `200` to every caller in setup mode. `aouda create-admin` refuses a data directory a running server holds (the lock and its limits are documented). `Aouda:Auth:RequireFirstAdmin` is gone. Setup instructions pass the password on standard input. [HTTP API, the probes](reference/http-api/health-and-metrics.md#the-probes-one-meaning-each), [Docker](deployment/docker.md#setup-mode-only-when-nothing-is-declared), [Kubernetes](deployment/kubernetes.md#probes-and-the-first-start), [Keys that survive a wipe](guides/keys-that-survive-a-wipe.md).
- **One strict schema reader on every path (aouda BL-1460, 0.14.0, breaking).** An unknown or wrong-case member in a schema file, an overlay, or a `schema/apply` / `schema/diff` body is refused with `400 SCHEMA_UNKNOWN_MEMBER` (every one named, with its JSON pointer and the member meant) instead of dropped; the offline check gives exactly the server's verdict (that check is `aouda plan` since BL-1463, below: `aouda schema check` is deleted in the same train); a document-level error refuses the whole `schema/apply`, nothing applied; a `clusterColumns` entry naming no column is refused; an overlay is named after its base file (`<base>.<env>.json`) and one that cannot be read is an error. Marked `(**BL-1460, 0.14.0**)` in [Schema management](guides/schema-management.md), [Schema lifecycle](guides/schema.md#e-schema-json-field-reference-complete) and the [HTTP API](reference/http-api.md).
- **`aouda keys check` runs the server's own key validation over the server's own configuration; a refused start exits 78 (aouda BL-1461, 0.14.0).** The check reads the configuration `aouda start` would read (appsettings, both environment spellings, `ServerKeyFile`, the systemd credential, the start arguments after `--`; `--file` is now optional) and prints the start's own first line on an error (exit `1`), or one line and exit `2` when a file it needs cannot be read — and is itself replaced in the same train by `aouda plan`, which reads that configuration the same way (BL-1463, above). A start refused for its configuration (what it says, not a file that cannot be read or a disk fault) prints `<CODE>: <message>` and a fixed second line on standard error and exits `78` instead of aborting; the systemd unit gains `RestartPreventExitStatus=78`; a service-manager failure moves from `78` to `71`. See [exit statuses](deployment/linux.md#when-the-start-is-refused), [Docker](deployment/docker.md#a-container-that-keeps-restarting) and [Check the file before you deploy](guides/keys-that-survive-a-wipe.md) (BL-1463 replaces `<CODE>: <message>` with findings).
- **Studio: editing a named query or named mutation keeps what the wizard does not show (aouda BL-1470, next Studio release).** A re-save used to rebuild the definition from the wizard's fields and silently drop `count`, `aggregates`, `groupBy`, `perKey`, `orderByChoices`, `freshness`, `batchParam`, a join's `where`, `or` / `groups` / `ignoreCase` / `whenParamPresent` in a where, and every sort column but the first. The editor now writes back every member you do not change exactly as stored and lists the ones it cannot edit as read-only; the parameter **required** box now writes `"required": false` when unticked (an unticked box used to save a required parameter). See [Studio §5.6](guides/studio.md#56-named-artifacts).
- **A restart of a declared database with materialized queries no longer reports `schema_drift` (aouda BL-1468, 0.14.0).** On 0.13.0 the start-time apply read each materialized query's in-flight build table (`__mqbuild_<query>_<id>`, created by the rebuilds a restart runs in the background) as a table the schema file does not declare: `/ready` answered `503` `schema_drift`, or, with `SchemaAllowDestructive: true`, the apply dropped those tables and the affected queries stayed in `Error` until a `:refresh`. These tables are now in no schema export, diff, apply or table list, and a schema file may not declare a table whose name starts with `__mqbuild_`. See [Declared databases](guides/declared-databases.md#the-order-a-start-follows). If you set `SchemaAllowDestructive: true` only for this, set it back.
- **One table-name rule for every create and rename (aouda BL-1468, 0.14.0; breaking).** No `/ \ : * ? " < > |`, no leading or trailing period or space, not empty, `.` or `..`, and no `__mqbuild_` prefix ([the rule](reference/http-api/tables.md#table-names)). `POST …/tables`, the rename, the graph and vector creates, the embedded API and the schema apply all accepted any name; they now answer `400 INVALID_REQUEST` naming the rule. A materialized query's name is its result table's, so it follows the same rule: `POST …/materialized-queries`, a schema file's `materializedQueries` and `aouda plan` refuse such a name before anything is created (before, `a:b` or `x.` left the query registered in `Error` with no result table, and a retry answered that it already existed). ⚠️ **A schema file that declares such a table or query now fails `aouda plan` and fails the server's start**, also when the table already exists. Remedy (a clean cut, pre-1.0): read the rows out, give the table a legal name in the file, start once with `SchemaAllowDestructive: true` (or on a fresh data directory), set it back, and load the rows again. `DELETE` / `PATCH` of a `__mqbuild_*` name answer `404`.
- **A materialized query's `dataPlaneAccess` (or other result-table setting) changed while it rebuilds is no longer lost when the rebuild publishes (aouda BL-1474, 0.14.0).** The published result kept the value from when the rebuild began; a `dataPlaneAccess` switched off during a rebuild (for example by a start-time apply during a restart's rebuilds) came back on.

## 0.13.1 — 2026-11-13

Server **0.13.1**. Security release: no data-directory format change, no wipe.

- **Security: the server administration routes require a server admin (BL-1466, 0.13.1).** `/api/auth/admin/keys`, `/admin/*` (except `GET /admin/replication/topology`), `/api/admin/*` and `/api/server/*` now need `admin` on the server auth database and answer **403** `AUTHORIZATION_DENIED` to any other credential; creating a server admin key needs `db_admin`. Every release up to 0.13.0 checked only that the caller was authenticated there. A server user who is `db_admin` of one database now administers that database only; it passed `admin` on every database before. `GET /admin/replication/topology`, which needs no credential, no longer names databases or carries WAL positions and subscriptions; they are on `GET /admin/replication/status` as `members`. Upgrade, and review your server admin keys if your server auth database holds credentials other than admins. See Auth Enforcement Rules.
- **The dev server listens on loopback by default (BL-1473, 0.13.1).** The dev host (`DevServerHost` in `Aouda.Server`; the shipped CLI has no `aouda dev` command) used to listen on every interface and did not hold callers to setup mode. It now listens on loopback only unless `DevServerOptions.Bind` names an address (the form `aouda start --bind` takes), and, like `aouda start`, answers only the setup calls, from the machine it runs on, until the first admin exists (`POST /api/auth/setup`, or `AOUDA_DEV_ADMIN=true` with `ASPNETCORE_ENVIRONMENT=Development`, which the dev server now reads like `aouda start`). On both hosts the setup route refuses a request that carries an `Origin` header (`403 SETUP_FROM_BROWSER_REFUSED`), so a web page cannot create the first admin: call it from curl. Exposing the dev server is plain HTTP with any-origin CORS and no rate limiting; see [AI index](ai/index.md).

## 0.13.0 — 2026-11-12

Server **0.13.0** / `@aouda/client` **0.13.0** / `Aouda.Client` **0.13.0**. Studio pin follows npm.

- **The "partition grant" is now the entitlement, and the data-directory format is 18 (aouda BL-1418, 0.13.0, breaking: one wipe, then edit your schema files, scripts and clients).** The row `(user, dimension, key, level)` never needed a partitioned table, so the old name misled. A clean cut: no alias, no migration, no reader of the old shapes. Who must act: every operator with a data directory, every schema file that declares `"authMode": "auth-db-pls"`, every script, client or test that calls the partition-grant routes or matches their error codes, and every RLS resolver rule that uses the `PartitionGrant` value source. The full old -> new table is in Upgrading.
  - **Format 18.** Server 0.13.0 writes format 18 and refuses format 17 (0.11.0, 0.12.0) whole, every database in the directory. The first line is `DATA_DIRECTORY_FORMAT_REFUSED: found=17 expected=18 path=<catalog root file>`. Export with the build that wrote it, delete the data directory, start fresh, load the export. 0.12.0 still reads and writes 17.
  - **`authMode`:** `auth-db-pls` -> `auth-db-entitlement`; `jwt-claim` and `auth-db-rls` are unchanged. The old value is refused (`400 Invalid authMode. Valid values: jwt-claim, auth-db-entitlement, auth-db-rls.`; a schema file fails `aouda schema check`, `schema apply` and a declared-schema start).
  - **Admin routes** (`/api/databases/{db}/auth/admin`): `POST|GET users/{id}/partition-grants` -> `POST|GET users/{id}/entitlements`; `DELETE users/{id}/partition-grants/{grantId}` -> `DELETE users/{id}/entitlements/{entitlementId}`. The old paths answer `404`. The body is `{ "dimension": "source", "key": "tullett", "level": "write" }` (`partitionKey` -> `key`, `accessLevel` -> `level`) and the list is `{ "entitlements": [ ... ] }` (was `{ "grants": [ ... ] }`).
  - **Error codes (`403`):** `AUTH_PLS_GRANT_NOT_FOUND` -> `AUTH_ENTITLEMENT_NOT_FOUND`, `AUTH_PLS_GRANT_INSUFFICIENT_ACCESS` -> `AUTH_ENTITLEMENT_INSUFFICIENT_ACCESS`. The `jwt-claim` codes (`AUTH_PLS_TENANT_*`, `AUTH_PLS_WRITE_SCOPE_VIOLATION`, `AUTH_PLS_UNSUPPORTED_OR_SHAPE`) and the `AUTH_GRANT_*` codes are unchanged.
  - **RLS resolver value source:** `PartitionGrant` -> `Entitlement`; an unknown source denies every row. **`policy inspect` test identity:** `grants[]` of `{ dimension, partitionKey, accessLevel }` -> `entitlements[]` of `{ dimension, key, level }`; an old `grants` member is not read.
  - **`@aouda/client`:** `createPartitionGrant` / `listPartitionGrants` / `deletePartitionGrant` -> `createEntitlement` / `listEntitlements` / `deleteEntitlement`, with `CreateEntitlementRequest`, `Entitlement`, `EntitlementsListResponse` and `authMode: 'auth-db-entitlement'`, **with the next `@aouda/client` release** (no version is claimed here). `Aouda.Client` (.NET) has no typed wrapper for these routes and its public API is unchanged.
  - **Unchanged on purpose:** `all-partitions` and `all-rows` (the "partition" in `all-partitions` is a value of the column PLS secures, not storage partitioning), `permissionDimension`, `permissionColumn`, `partitionLevelSecurity`, `plsClaimBinding`, jwt-claim PLS, a table's own `partitionKey`, the `access-grants` endpoints. Pages affected: [Data Authorization](auth/authorization.md), [Auth Reference](auth/reference.md), [HTTP API](reference/http-api.md), [TypeScript client](clients/typescript.md), [Upgrading](guides/upgrading.md).
- **Execute grants: what 0.13.0 changes after 0.12.0 (BL-1417 review, 0.13.0).** An existing built-in role gets `named-mutation *` / `named-query *` only while it holds a table row on `*` listing `write` / `read` (never widened on upgrade; table rights given table by table give nothing); only system roles are seeded; a batch with no admitted slot carries `"token": ""`; a mutation named in a batch or a named-query subscribe is an unknown name to a caller that may not execute it; a replication node skips the seeding. Marked `(**BL-1417 review, 0.13.0**)` in Data Authorization §19.0 and the [HTTP API](reference/http-api.md).
- **`@aouda/client` 0.12.0 carries the subscription queue option and the key-kind refusal text (BL-1421, BL-1422).** [TypeScript client](clients/typescript.md) named no version for them while the release was prepared; it now says 0.12.0 (npm, 2026-11-12). The entitlement wrappers (`createEntitlement` and friends) are in `@aouda/client` 0.13.0.
- **The compatibility matrix has a 0.13.0 row**, and its 0.12.0 row names `@aouda/client` 0.12.0 instead of "the next release".

## 0.12.0 — 2026-11-12

Server **0.12.0** / `Aouda.Client` **0.12.0**. `@aouda/client` follows in its own release (prepared separately); Studio pin follows npm.

- **A role must carry an `execute` permission to run a named query or mutation (aouda BL-1417, 0.12.0, breaking).** `{ "resourceType": "named-mutation", "resourceName": "insert_quote", "actions": "execute" }` (and `named-query`); `resourceName` is one artifact's exact name or a lone `*`, `actions` is exactly `execute`, a pattern is `400 AUTH_GRANT_INVALID`. A table `read` / `write` no longer runs an artifact and an execute row gives no table API. A custom role that ran artifacts on its table right **must add the rows**: until it does the admin listener answers `403 INSUFFICIENT_PERMISSIONS` (details name the artifact) and the data plane the masked `404 NAMED_*_NOT_FOUND`, and the server logs one Warning per auth database naming such roles. Built-in roles: `db_operator`, `db_writer`, `public` hold both `*` rows, `db_reader` `named-query *`, `anonymous` none, `db_admin` needs none. The batch authorises each slot (a masked slot is `NAMED_QUERY_NOT_FOUND`); a subscribe loses its row with `PERMISSION_REVOKED`. See Data Authorization §19.0, [role permissions](reference/http-api.md), Auth reference (the exact role JSON), [Named queries](guides/named-queries.md).
- **A role permission name with a `*` inside it is refused (aouda BL-1415, 0.12.0).** `quote*` was stored and matched nothing; it is now `400 AUTH_GRANT_INVALID` for every resource type, and a declared role with one fails the start.
- **`AOUDA_DEV_ADMIN=true`, `Aouda:Auth:RequireFirstAdmin` and the compose file (aouda BL-1423, BL-1407, 0.12.0).** New page [Development admin](guides/development-admin.md). `docker compose up` needs `AOUDA_ROOT_PASSWORD` or `AOUDA_DEV_ADMIN=true` and otherwise exits with a message naming both; [Docker](deployment/docker.md#compose) and the getting-started pages say so, and that the reasons of a `503` `/ready` are read with `curl` from the host, not the image's `wget`.
- **One reader for every secret file (aouda BL-1425, 0.12.0).** `$NAME` expansion, relative base, strict UTF-8, one trailing newline, no permission check, one wording: [Keys that survive a wipe, Secret files](guides/keys-that-survive-a-wipe.md#secret-files), with what changed for `ServerKeyFile`, the systemd credentials and the cluster `KeyFile`.
- **`rejectedApiKeys` counts every transport and says why (aouda BL-1428, BL-1430, 0.12.0).** `GET /api/server/metrics` gains `rejectedApiKeysByTransport` (`http`, `websocket`, `longpoll`) and `rejectedApiKeysByReason` (`credential`, `listener_mismatch`, `route_mismatch`): [Counting refused keys](guides/keys-that-survive-a-wipe.md#counting-refused-keys).
- **New page: Check a schema file offline (aouda BL-1419, 0.12.0; the page and the command are replaced by [Plan a declaration](guides/plan.md), BL-1463, 0.14.0).** `aouda schema check --file <path> [--env <name>] [--json]`, no server, exit 0 or 2.
- **New page: [Upgrading and the data-directory format](guides/upgrading.md) (aouda BL-1420, 0.12.0).** The first line of a format refusal is `DATA_DIRECTORY_FORMAT_REFUSED: found=<n> expected=<m> path=<root file>`; the table of format bumps 6 to 17. The format stays 17: a 0.11.0 directory starts.
- **`Aouda.Client`: `SubscriptionConsumerQueueCapacity` and key-kind refusal text (aouda BL-1421, BL-1422, 0.12.0).** [.NET client](clients/dotnet.md); `CLIENT_CONSUMER_OVERFLOW` is in the [error codes](reference/http-api/error-codes.md#error-codes).
- **The compatibility matrix has a 0.12.0 row.**
- **New page: [Declared databases](guides/declared-databases.md).** Every `Aouda:Databases:<name>` key, a full worked example, what a wipe loses and a plain start recreates in the server's startup order, and the `/ready` reasons you can see while it starts (adds `schema_pending` and `schema_drift` to the `GET /ready` table). The remaining `next train` markers for behaviour that shipped in 0.3.0 to 0.9.0 now name their release.

## 0.11.0 — 2026-11-12

Server **0.11.0** / `@aouda/client` **0.11.0** / `Aouda.Client` **0.11.0**. Studio pin follows npm.

- **Databases, application auth databases and their links can be declared in configuration (aouda BL-1379, 0.11.0).** `Aouda:Databases:<db>:Kind` (`data` or `auth`) and `:AuthDatabase` (the application auth database to link to) bring back the same set after a wipe and a plain start; only schema and data need re-applying. A declarative link creates no API key. The start fails, naming the entry, on anything it cannot reconcile (a kind mismatch, a link that differs from the catalog's, an auth database that is neither declared nor existing). Fixed: a restart used to drop the auth link, signup settings and auth-database flags of a database declared in `Aouda:Databases`. See [Declared databases](guides/defaults-reference.md#declared-databases).
- **A C# subscription change delivers `Timestamp` cells as UTC `DateTime`s, and a typed subscription into a `DateTime` property no longer throws (BL-1381, 0.11.0).** `Aouda.Client` 0.10.0 typed the snapshot only; the first change after it carried the raw tick number (the server names a `Timestamp` in the snapshot's `column_types` only). The SDK now keeps the snapshot's names and types every change — `Row`, `PreviousRow` and a delete's `Key` — also after a reconnect, a gap resume or a `SLOW_CONSUMER` fresh subscribe. See [Real-time](guides/real-time.md) (Timestamp columns in a subscription) and the [.NET client](clients/dotnet.md).
- **One `ApiKey` setting in the .NET client, for a key of any kind (aouda BL-1385, 0.11.0, breaking).** `AoudaClientOptions.ApiKey` takes `mk_svc_`, `mk_scp_`, `mk_srv_`, `mk_adm_`, `mk_anon_`, `mk_pub_` or a custom `mk_` key and sends it as `Authorization: Bearer` to the same URLs; the server resolves the kind. `AppAuth.ApiKey`, `ServerAuth.ApiKey`, `AuthAdmin` and `AuthAdminOptions` are removed, and `UserToken` moves to `AoudaClientOptions` (it still needs a `mk_svc_` or `mk_srv_` key). `AppAuth` and `ServerAuth` stay for a signed-in session. A value that is not an Aouda key, a key beside a session, or a `UserToken` beside a key that cannot carry one is refused at construction, naming the setting or key kind needed. `Databases.ListAsync` / `CreateAsync` with a service key now say they need a `mk_srv_` key in `ApiKey`. The CLI's `--token` / `AOUDA_TOKEN` accepts any key kind. `@aouda/client` gets the same shape (`aouda-client-ts` PR #63): a top-level `apiKey` and `userToken`, with `appAuth.apiKey`, `serverAuth.apiKey`, `appAuth.userToken`, `serverAuth.userToken` and the `authAdmin` option removed. See Client integration and the [.NET client](clients/dotnet.md).
- **A rejected key can be made fatal for a writer, and a sustained rejection is reported (aouda BL-1386, 0.11.0).** Opt-in `AoudaClientOptions.AuthFailurePolicy`: `FailFast` throws `AoudaAuthenticationFatalException` (a subtype of `AoudaAuthenticationException`) for a 401, or a 403 that refuses the credential, instead of a failure a caller may retry later; a batch writer faults on it even with `ContinueOnError`; `OnSustained` is called once per streak after `SustainedAfter` failures in a row (default 3), with the error code, count and first-seen time and never the key. `@aouda/client` gets `authFailurePolicy` (`failFast`, `sustainedAfter`, `onSustained`) and `AoudaAuthenticationFatalError`. Fixed in the .NET client: an HTTP 403 surfaced with `StatusCode` 400, and an authentication failure's `ErrorCode` was null with the code as its message (the server writes two error envelopes and the client read both as one), so a 403 route mismatch never counted as fatal; it reports 403 and the code now. See [Getting started](getting-started/index.md#a-rejected-key-is-not-a-retry-bl-1386-0110).
- **`GET /ready` lists everything still missing (aouda BL-1393, 0.11.0, breaking).** The body is `{ "ready": false, "reasons": [{ "code", "message", "subject"? }] }` and the single `reason` string is gone: setup mode, declared databases (`Aouda:Databases`) that are pending or not open, configured keys that are not active yet, the startup delay and every unhealthy critical component, each with a stable `code`. `503` while any is listed, `200` with `"reasons": []` when none. No credential is needed, including in setup mode and while the server is starting, and from any caller (it was refused to a caller not on loopback). `@aouda/client`'s `admin.health.ready()` returns `{ ready, reasons }` too. See [HTTP API](reference/http-api/health-and-metrics.md#get-ready).
- **A declared database can name a schema file and the server applies it at start (aouda BL-1388, 0.11.0).** `Aouda:Databases:<name>:SchemaFile` (with `SchemaEnvironment` and `SchemaAllowDestructive`) is applied in the server, with its own privileges, after the declared databases and the auth startup and before the server is ready, so a wipe and a plain start bring the tables back. Opt-in and idempotent; an invalid file fails the start naming the file and the database; a destructive change is refused (logged) unless allowed. Migration history source `DeclaredApply`. See [Schema management](guides/schema-management.md#let-the-server-apply-it-at-start).
- **Custom roles can be declared on a declared auth database (aouda BL-1392, 0.11.0).** `Aouda:Databases:<auth>:Roles:<role>` is created or converged at start, after the schema apply and before the key rows; roles not listed are never touched. A declared role that is a signup role (of the auth database or a linked one) cannot carry an `all-partitions` / `all-rows` grant: the start fails naming the role and the database. See [Server and multi-database](guides/server-multi-database.md#per-database-settings-databases-in-aoudajson).
- **A secret in the identities file can be a file (aouda BL-1389, 0.11.0).** `{ "file": "/run/secrets/feeder_key" }` beside `{ "env": NAME }` and `{ "hash": ... }` in `Aouda:Auth:Keys:File`: read once at start, one trailing newline removed, a relative path resolved against the identities file's directory, `$NAME` / `${NAME}` in the path are expanded from the environment (systemd's `$CREDENTIALS_DIRECTORY/feeder` works), a UTF-8 byte-order mark is ignored and a UTF-16 file is refused, a missing or empty file stops the server naming the entry and the path. See [Keys that survive a wipe](guides/keys-that-survive-a-wipe.md) and [Docker](deployment/docker.md).
- **A positional record is a row type of the typed C# table API (aouda BL-1390, 0.11.0).** `ToListAsync<T>()` and the other typed reads build a type with a single public constructor and no parameterless one by binding each parameter to the column of the same name, then writing the remaining settable properties. A class with several public constructors and no parameterless one is still refused at `GetTable<T>()`, the error listing them. A parameter whose property is `[AoudaIgnore]`d is not a column (on a record write `[property: AoudaIgnore]`), and the embedded engine's schema inference honours `[AoudaIgnore]` now. See [Getting started](getting-started/index.md#typed-poco-usage).
- **A subscription snapshot names its `Date` columns (aouda BL-1391, 0.11.0).** `column_types` on a `snapshot` now also names each `Date` column (`{"day":"Date"}`: a number of days since the Unix epoch), on every page; the value is unchanged. `Aouda.Client` hands a UTC `DateTime` at midnight (and a typed `DateOnly` / `DateTime` property gets the day), `@aouda/client` a JavaScript `Date` at 00:00:00 UTC of that day, in a subscription (breaking for a caller that read the day number). See [Real-time](guides/real-time.md) and the [HTTP API](reference/http-api.md#timestamp-semantics).
- **The server key file has no mode check, and a materialized query's `/query` `columnTypes` names Timestamp and Date columns (aouda BL-1401, BL-1402, 0.11.0).** `Aouda:Auth:Bootstrap:ServerKeyFile` accepts a file readable beyond its owner (a Docker or Kubernetes secret is `0444`); a missing, unreadable or empty file still fails the start. `columnTypes` on `POST …/materialized-queries/{name}/query` now also names each `Timestamp` (`"Timestamp"`) and `Date` (`"Date"`) column. See [Keys that survive a wipe](guides/keys-that-survive-a-wipe.md) and the [HTTP API](reference/http-api.md).

## 0.10.0 — 2026-11-11

Server **0.10.0** / `@aouda/client` **0.10.0** / `Aouda.Client` **0.10.0**. Studio pin follows npm.

- **A subscription snapshot names its `Timestamp` columns (IR quote report, 0.10.0).** `column_types` on a `snapshot` message now also names each `Timestamp` column (`{"DateTime":"Timestamp"}`); the value on the wire is unchanged (UTC .NET ticks). `@aouda/client` 0.10.0 hands a `Date` for such a column in snapshots and changes, and `Aouda.Client` 0.10.0 a UTC `DateTime`. **Breaking for a caller that converted the number itself.** See [Real-time](guides/real-time.md) (Timestamp columns in a subscription).

- **The C# typed table API no longer requires `T : new()` (BL-1376, 0.10.0).** `GetTable<T>()` and the typed query methods accept any `notnull` type; a type that is an interface, abstract, or has no public parameterless constructor is refused at run time naming the type. A `required` member now maps.

- **A POCO with array properties writes and creates its columns (BL-1374, 0.9.1).** Shipped in `Aouda.Client` 0.9.1.

- **API keys can be declared in configuration, so a wipe or a fresh machine re-mints nothing (aouda BL-1377, 0.10.0).** `Aouda:Auth:Bootstrap:ServerKey` (with `Aouda:Auth:RootUser`) gives a fresh server a working `mk_srv_` key with no sign-in or mint call, and `Aouda:Auth:Keys:File` declares further `server_admin` and `scoped_service` keys with secrets as environment references or `sha256:` hashes. They are checked before the stored keys, for the auth database they were declared for, and survive a wipe because they never enter the database. A rejected key is now named by fingerprint in the server log, and `aouda keys hash --key-stdin` prints the fingerprint of a key you hold. New guide [Keys that survive a wipe](guides/keys-that-survive-a-wipe.md); the keys are in [Defaults Reference](guides/defaults-reference.md#configured-api-keys) and the [HTTP API](reference/http-api.md).

- **Named-query `params.required` default is documented explicitly.** Omitting `required` means **required** (`true`), not optional. A `whenParamPresent` condition needs `"required": false` on that param or schema apply fails with `NAMED_QUERY_OPTIONAL_PREDICATE_INVALID`. Spelled out in [Named queries](guides/named-queries.md#optional-predicates-whenparampresent), [browser-tier read limits](guides/browser-tier-read-limits.md#optional-predicates-whenparampresent), [market data](guides/market-data.md), and the [HTTP API](reference/http-api.md) named-query definition fields / error table.

## 0.9.0 — 2026-11-02

Server **0.9.0** / `@aouda/client` **0.9.0** / `Aouda.Client` **0.9.0**. Studio pin follows npm.


- **A partition-grant dimension name is lower case, everywhere it is written (BL-430, 0.9.0).** A capital letter in a partition grant's `dimension`, a table's `permissionDimension` (create, `PUT …/options`, schema apply, edge and vector tables, embedded) or a `PartitionGrant` resolver rule's `{"dimension": …}` is refused `400` (`AUTH_GRANT_INVALID`, `INVALID_REQUEST`, `AUTH_RESOLVER_INVALID`; schema apply reports the change `Failed`), and the message gives the lower-case spelling. HTTP writers trim outer white space before that check, so a grant created as `" source "` is `201` and stored as `source`. An in-process grant and a resolver JSON `dimension` do not trim: outer white space there is the same `400`. A grant created as `source` used to return `201` and never match a table whose dimension is `Source`; with one spelling per name that cannot happen. Matching stays exact. Nothing stored is converted: a table or grant written with capitals by an older build keeps its spelling and matches only that spelling, and that table's next options change must send the lower-case name.

- **Visibility is granted: `all-partitions` and `all-rows` replace the service-key and `db_admin` bypasses (BL-1227, 0.9.0;
  behaviour change).** Whether a credential is held to a table's partition-level security (PLS) and row-level security (RLS) is now
  decided by two **grants** it holds, never by its key prefix, a role's name or a request flag: `all-partitions` lifts PLS and
  `all-rows` lifts RLS, each on one table or the whole database, at a level (`read` lifts reads; `write` and `admin` also lift the
  write side). An app's service key (`mk_svc_…`) and a user with the `db_admin` role on the database hold both by implication; no other
  credential does, a key whose own role is `db_admin` and a server key (`mk_srv_…`) included (a key linked to a user, or sent with a
  user's `X-User-Token`, holds what that user holds). Any other user gets them through a **role** assigned to it (a role on an API key
  never carries one): a role permission with `resourceType` `all-partitions` or `all-rows` (`resourceName` a table or `*`, `actions` exactly one level),
  and `GET …/auth/admin/users/{id}/access-grants` lists what a user holds and why. Every use of a grant is audited as one
  `access_grant_used` row, on every surface except graph and vector reads (BL-1289). Visibility is granted,
  §19.8a, Audit logging.
  **What an upgrade changes:**
  - **A `db_admin` user now sees every row and every partition of its database's PLS and RLS tables** — it saw only its own
    partition grants, or what an RLS resolver showed it. An app service key behaves as before. A self-signup role that is set to
    `db_admin` (or that carries a grant) therefore hands the grants to every self-registered user, and an auth-admin key
    (`mk_adm_…`), which may assign any role, can make a user who sees everything.
  - **A key whose role is `db_admin` (a custom key, a server key) can no longer read a PLS table across partitions with
    `"crossPartitionAccess": true`.** That read was the grant `all-partitions`; the flag is now a pure cost waiver. Give the reader a
    `db_admin` user, a service key, or a role that carries `all-partitions`.
  - **`crossPartitionAccess` waives `PARTITION_FILTER_REQUIRED` and nothing else**, for every credential. It is now accepted on a table
    `subscribe` (`cross_partition_access`, WebSocket and long-poll), a named-query subscribe, a named-query execute and each batch
    item (`crossPartitionAccess`, per call) and by both SDKs (`WithCrossPartitionAccess()` reaches `SubscribeAsync`;
    `withCrossPartitionAccess()` reaches `subscribe()`; `SubscribeOptions.CrossPartitionAccess` / `crossPartitionAccess`; named-query
    options). A named-query definition still cannot set it, and the data-plane listener ignores it. A server that predates this release
    ignores the field and answers `PARTITION_FILTER_REQUIRED`. [Partitioning](guides/partitioning.md#the-crosspartitionaccess-flag-a-cost-waiver-never-a-grant).
  - **The audit kinds `service_key_pls_bypass` and `query_cross_partition` are gone**, replaced by `access_grant_used` (no alias).
    **`Aouda:PlsCrossPartitionRateLimit` and the `429` it produced are gone**; a leftover key in a config file is ignored.
  - **The roles API refuses an unknown `resourceType`** (`400 AUTH_GRANT_INVALID`); up to 0.8.0 it stored any string, which granted
    nothing. A grant on a table the database lacks is `400 AUTH_GRANT_TABLE_NOT_FOUND`, one that would lift nothing (no PLS, no RLS
    resolver) `400 AUTH_GRANT_NOT_APPLICABLE`.
  - **Bulk load asks for the grants.** A table with PLS or RLS is loaded by a caller that holds, at `write`, the grant for each
    restriction the table has — a service key or a `db_admin` user, or a role that carries them — at `:begin` and at every `:append`;
    up to 0.8.0 only an app's service key could.
  - **A resolver on a `jwt-claim` table is refused (BL-1281).** Create and `PUT …/options` answer `400 INVALID_REQUEST`. Schema apply stays HTTP 200 with that change `Failed` and nothing written. The message names `auth-db-rls` and `auth-db-pls`.
  - **`mk_srv_` keys open a linked application database's socket** as they work over HTTP (and hold no grant there), and **a realtime
    subscribe is authorized by the same role check as the HTTP read it mirrors** (`PERMISSION_REVOKED` ends a subscription whose
    role no longer allows it; `stream_open` needs `write`). [Real-time](guides/real-time.md).
  - **A subscription follows the grants:** its snapshot is what an HTTP query by the same credential returns, a holder of
    `all-partitions` receives events of partitions created later, and a grant change re-keys the live session on the first event after it — a widening
    only from then on (rows that became visible are not re-sent; resubscribe).
  - Policy inspect and `aouda.identities.json` identities take `accessGrants`; a `service_key` identity holds the implied pair and refuses
    them; a policy-inspect `sample` is shown only to a caller that holds the grants for it (`sampleReason: "caller_not_granted"`).
    The materialized-query endpoint, graph traversal and vector search lift each half by its own grant.
- **A token opens only the databases it was issued for (BL-1018, 0.9.0; behaviour change).** Databases that share an auth
  database no longer share every sign-in. An application token, its refresh tokens and a native sign-in code carry an **allowance** —
  the databases of the auth database on which the user holds a role — and are refused `401 AUTH_DATABASE_NOT_IN_ALLOWANCE` (new code)
  anywhere else, on HTTP, realtime and `X-User-Token`. Sign-in, password reset and native `authorize` take an optional `databases`
  that narrows it, never widens it (`400` for anything but a non-empty subset). The access token's `iss` is now the auth database's
  URL on every linked database and its `aud` is the allowance, an array — a service that validates tokens itself checks that issuer
  and that `aud` names its database. **What an upgrade changes:** a user with no role on any database of the auth database can no
  longer sign in (`403`), so assign a role to users an administrator creates; a data directory written before the train is refused at
  startup (this build reads catalog format 16 and names the version it found — a format-15 directory included — with no migration); both SDKs end the session on a refresh refused with the new code. Server-auth tokens are unchanged.
  [The token allowance](auth/reference.md#the-token-allowance), one auth database is one trust domain.
- **Embargo: a table seen on a delay (BL-418, 0.9.0).** A role can carry an `embargo` row — one table and a delay in whole
  seconds, up to 31 days — and everyone it is assigned to, `db_admin` users included, then sees a row of that table only once its row
  time (the first cluster column, a `Timestamp` or a `Date`) is at least that old by the server's clock: queries, counts, aggregates,
  joins and named queries all apply the cutoff, and a live subscription releases each change when it comes of age. It narrows and lifts
  nothing, so no grant removes it; an app service key and a server key are never embargoed. Writes to the table — a bulk load's `:begin` and every `:append` included — materialized queries,
  graph traversal, vector search and branch queries over it are refused the holder with the new `403 AUTH_EMBARGO_UNSUPPORTED`; an
  embargoed subscription that holds back more than `Aouda:Streaming:EmbargoHoldMaxEvents` changes (default 100 000), or whose embargo
  changes, ends with the new `SUBSCRIPTION_EMBARGO_RESET`, which `@aouda/client` answers by subscribing again. `GET …/access-grants`
  lists a user's `embargoes`; only a full admin may store one. Embargo.
- **Security: leaks in released servers closed by the grants work (BL-1227, 0.9.0).** Each of these showed one credential data it
  should not have seen, or let it write where HTTP refuses; each is fixed, with no setting to restore the old behaviour:
  - A WebSocket or long-poll subscribe applied none of HTTP's role checks: the anonymous key, a user with no role, or a role holder on a table
    its role does not name could subscribe to a table with no partition or row security (and a materialized result or named query) and
    read it, and `stream_open` accepted writes HTTP refuses (BL-1280) — a server key whose role on the database only reads
    included. Both now ask HTTP's rule.
  - A socket on an **auth database** served its users and keys (password hashes included) to a session that needed no credential or
    to any self-registered user; a server key scoped to one database could open a socket on another; a **public** key could use long-poll
    on the admin listener. Each is now refused as HTTP refuses it.
  - Graph traversal and nearest-neighbour search on a `jwt-claim` PLS table applied no partition security, so one tenant's user could
    read another tenant's edges and vectors. They now return nothing to a credential without `all-partitions` (a tenant's user
    included, until BL-1279 routes the tenant claim there).
  - A fresh subscribe after a partition grant was revoked still snapshotted the revoked partition; removing, renaming or editing a
    role, or removing a user's role, took effect only when some other permission change happened. They now take effect on the next request.
  - A caller refused a protected table by bulk load could still `:append` to another caller's job on it; `:append` now asks the check of
    the credential appending.
  - Policy inspect's `includeSample` returned a secured table's rows to a custom key holding `db_admin` or a server key.
  - Truncate and schema seed on a PLS or RLS table asked only the role check: a custom role carrying `truncate` emptied every
    tenant's partition, and a seed wrote rows no partition or row check saw. Both now need the grants bulk load needs, or answer
    `403 AUTHORIZATION_DENIED` and write nothing (Authorization).
  - An update whose `set` named the partition column moved a row into a partition its writer may not write, and an upsert replaced
    another partition's or another owner's row by key. Both are now held to the write rule of the partition or row they reach
    (§19.4.4).
  - The materialized-query endpoint, for a query over another query's result, returned every row: it took the policy of the result
    it read from, which has none. It now filters by the base table's, as `/query` on the result does. A named-query subscribe whose
    `target` spelled the query's table in another case took its security from the other-cased table; it now reads the query's own.
- **Array columns: one whole array per row (BL-035, 0.9.0).** A column can be `Double[]`, `Float32[]`, `Int32[]`, `Int64[]`,
  `Byte[]` or `String[]` — a curve's 400 points, a fit's residuals — written whole and read whole on every surface: schema,
  named queries and mutations, `/query`, `/rows`, bulk load, subscriptions, `latestPerKey` results, column-batch frames, both SDKs
  (`double[]` … in C#, `Float64Array` … in TypeScript) and Studio. A value holds at most 65,536 elements and 1 MiB of elements, only
  finite numbers, never a null element; `-0` and subnormals survive bit for bit, and null is not empty. An array column can only be
  selected: a `where`, `orderBy`, `groupBy`, aggregate, join key, key, default or subscription filter on one is refused with the new
  `ARRAY_COLUMN_UNSUPPORTED`. New guide [Array columns](guides/array-columns.md); the types are in the
  [HTTP API](reference/http-api.md#data-types), the frame's kind 9 in [the frame grammar](reference/http-api/bulk-load.md#the-column-batch-frame-acb2),
  the cost in [Sizing](guides/sizing.md#array-columns-what-a-value-costs) (a value is its raw bytes plus 32 in memory; the reference
  curve table stores cold at 0.46 × the raw arrays). Two things a client author must know: a client from before this train fails on a
  framed query response with an array column (*"unknown kind 9"*), and an older TypeScript client reads arrays from the JSON
  surfaces as plain values without failing; and a subscription's `column_types` says which columns are arrays — a column it does not name is a scalar. A TypeScript
  `number[]` written in a row object loses `-0` (JSON's rule): write a `Float64Array` to keep it.
- **A `"NaN"` or `"Infinity"` string, or a number past the type's range, is no longer stored in a scalar `Double` / `Float32` column
  (BL-035, 0.9.0; fixed).** Every JSON write path (named mutation parameters, `/rows` and the other JSON write bodies) stored
  such a value as NaN or ±Infinity; they now answer `400` (`NAMED_QUERY_BIND_FAILED` for a parameter, `NAMED_MUTATION_BIND_FAILED` for a literal,
  `INVALID_REQUEST` for a write body) and store nothing.
- **A dropped table's leftover directory is removed at the next open (BL-1255, 0.9.0).** A drop deletes the table's
  directory after the catalog has dropped it; if that delete failed (a file held open, a permission) or the process stopped
  in between, the directory stayed on disk for good, and nothing reported it. The next open now removes a `tables/t{id}`
  directory that no table holds and whose id is below the table-id allocator, except while the database has a branch, a
  restore stopped part-way, or a point-in-time restore is pending. The storage guide also no longer says table
  directories are named after the table: they are `t{id}` ([Storage](guides/storage.md)).
- **A partition grant takes its key verbatim (BL-1192, 0.9.0; behaviour change).** `POST …/auth/admin/users/{id}/partition-grants`
  stores `partitionKey` exactly as sent: `""` grants the empty-string partition, `" "` a different one, and `" a"` is not `"a"`.
  Up to 0.8.0 a blank key was refused and every other key trimmed, so `" a"` was granted as `"a"`. Only a missing or `null` key
  is `400 AUTH_GRANT_INVALID`. Test identities (`policy/inspect`, `--identities` files) follow the same rule; a grant that leaves
  `partitionKey` out is still invalid. A `jwt-claim` table still treats an empty tenant claim as no claim.
  `@aouda/client`'s `createPartitionGrant` no longer refuses a blank key. §19.8.
- **Security: a primary's replication port no longer serves files outside its data root (BL-1193, 0.9.0).** Inside a checkpoint
  session a primary answered a bulk-segment request (checkpoint message `0x20`) with files outside its data root (a sibling
  directory such as `<root>-x`) and with files of databases the peer was not accepted for — without any credential when no
  `Aouda:ReplicaSet:KeyFile` is set. The message, its chunk (`0x21`) and the unused `BulkSegmentFetcher` are removed, and a checkpoint
  session now ends on a message type it does not know. Replication is not supported yet; if you run a replica set, set a `KeyFile`
  and keep the replication port private ([Replication](guides/replication.md#step-1-mint-the-certificates), BL-1210).
- **A table subscription can filter with `in` and `nin` (BL-1226, 0.9.0).** The server turned the array in a subscription filter
  into its JSON text, so every `in` / `nin` filter was refused `INVALID_SUBSCRIPTION_FILTER` ("IN/NIN value must be an array") before the
  snapshot, whichever SDK sent it. The array is kept, each member is converted to the column's type as an `eq` value is, and the snapshot
  and the live events are filtered by it. The two now select the same rows on a nullable column too (a live event with a null matched
  `ne`, `nin`, `lt` and `lte` while the snapshot never did), and a `Bool` column's `eq`, `ne`, `in` and `nin` match live events (they never did). [Client pages](clients/typescript.md#websocket-subscriptions) and the
  [HTTP API](reference/http-api/websocket.md#websocket-streaming-protocol) now say which listener takes a table subscription: only the admin one, and
  the data-plane's refusal (`NAMED_QUERY_SUBSCRIBE_REQUIRED`) names that path.
- **A subscription filter's `or` list is bounded where a null is concerned (BL-1226, 0.9.0).** A null never matches `ne`, `nin`, `lt`
  or `lte`, in a subscription's snapshot or its live events. The server states that for live events by adding `IS NOT NULL` beside each
  such condition, and an `or` list needs a copy of itself per alternative. So one `or` list may hold at most 6 conditions with `ne`, `nin`,
  `lt` or `lte`; one filter may add at most 256 groups and 2048 conditions in all; and groups may not nest past the limit of 5 once the
  copies are added. A filter over a bound is refused `INVALID_SUBSCRIPTION_FILTER` before a snapshot, and the message says what to do:
  fold several `ne` on one column that mean "none of these" into one `nin`, or split the subscription. On a partitioned table with
  partition-level security, an `or` list with `ne` is refused for a user with several grants exactly as an `or` list of `eq` is.
- **A named query's literal conditions match live events as they match the snapshot (BL-1226, 0.9.0).** A named query whose
  definition holds a literal `gt 5` on an `Int32` column compared the literal as text for live events, so a live insert of 10 was never
  delivered although the snapshot held it; a literal `Timestamp` or `Decimal` had the same shape of defect, a literal `in` list matched no
  live event (`nin` every one), and a literal `like` matched none. Literals are now bound to the column's stored form, and a list
  member beyond `Int64` or with more than 15 digits keeps every digit. A bound parameter was never affected.
- **`aouda init` and `aouda databases create` say what to do (BL-1226, 0.9.0).** `aouda init` has never prompted for a password; with
  none supplied it now names `--admin-password-file` and `--admin-password-stdin`, and shows a PowerShell form beside the bash one
  (`printf` is not a command in PowerShell). `aouda-setup` reads its admin password from redirected input instead of failing. A
  `databases create` that returns no keys (the auth database already holds that name's keys; keys are shown once) says so on stderr and
  names the two ways to get a service key afterwards: a named service key, or `regenerate-keys`.

- **A `Timestamp` or a `Date` no longer depends on the time zone of a machine (BL-1225, 0.9.0; Derive's BL-723).** `DateTime.Today` written to a
  `Date` column on a +01:00 machine was stored as the day before, because the server applied the offset and took the UTC day; a `Date` is now the day on the
  value, whatever its offset or kind. A `Timestamp` written as text with no offset (`"2026-03-01"`, `"2026-03-01T00:00:00"`), or as a `DateTime` of kind
  `Unspecified`, was read in the **server's** local zone, so the same insert stored different instants on two servers; it is now UTC. Send an offset (or a
  `Local` / `Utc` `DateTime`) to mean another zone. `Aouda.Client` reads a time given as text in the invariant culture, as UTC. **Data already stored is not
  rewritten:** a `Date` stored from a `Local` or offset input on a server east of UTC is a day early, and a `Timestamp` stored from offset-less text or an
  `Unspecified` `DateTime` on a non-UTC server is shifted by that server's offset. A re-upsert of the same logical value after the upgrade therefore lands on a
  different key and **creates a new row**; repair the table with an `UPDATE` that shifts the affected values (a day; the server's offset), or re-load it. A server in
  UTC is unaffected. Also: a partition key cut from a `Timestamp` is its UTC instant, so a bulk load of `Local` or offset values no longer puts a row in the neighbouring day's
  partition (**rows already written there are not moved**, and a partition-pruned query keeps missing them until they are re-written); a `DateOnly` is a valid
  `Date` and `Timestamp` value in the embedded engine; text that is a time of day alone (`10:30`) is now refused on a `Timestamp` and a `Date` column (it was
  stamped with today's date); and a dot-separated date (`01.03.2026`) is read by the table's culture, as a slash date is, or refused when the table has none
  (the invariant culture read it month-first, so `01.03.2026` on a `nb-NO` table was stored as 3 January). See [Timestamp — time zones](./reference/timestamp.md#which-instant-which-day-time-zones-bl-1225-090).
- **⚠️ The 0.9.0 cannot read table data written by 0.7.1 or earlier (BL-1181, 0.9.0; breaking).** A `Guid` column's
  statistics are now kept in `Guid` value order, the order the flush and every merge sort by; 0.7.1 kept them in the order of the
  value's stored bytes. The bytes on disk look the same either way, so the segment footer moves to v5 and the `.hot` file to v3,
  and a segment or hot file written by an earlier build is refused by name: a read of it fails with `SegmentFormatUnsupportedException`
  ("… its footer '…' is version 4, and this build reads v5 only"). There is no migration: export the data with the build that wrote it and reload it into the new one. The order fix
  itself means a cold merge of a `Guid`-keyed shared bucket, or of a table clustered on a `Guid`, keeps its per-key runs and its
  sort key. No query result was wrong before it.
- **A hot merge no longer reads a partitioned table's rows back with the wrong key (BL-710, 0.9.0).** Background hot
  coalescing merged small hot segments across partitions and dropped a virtual partition key. Every row of the merged segment then
  read the key column's default, and a query filtered on the key (`Where Ticker = 'NVDA'`) returned the whole merged segment with
  that key stamped on every row. A demotion made the loss permanent. A hot merge now stays inside one partition, keeps the key, and
  is written under the partition's directory. Data already merged by 0.7.1 or earlier is not repaired; the format change above
  means it is reloaded anyway.
- **A partition key reads back as itself (BL-1184).** This train reads catalog format 16. An empty-string value of a partition
  key column is a partition like any other: a `Dedicated` table keyed `""` became unreadable after its first cold merge (and at
  once after a bulk load), and with a virtual key its rows read back as null. The string `"_null_"` no longer shares null's
  partition, and a `|` inside a value of a composite key no longer moves the split. Directory names under `partitions/` change for
  keys holding an empty string, `%`, `|`, a path character, a leading `_` or a trailing dot or space (see
  [Partitioning](guides/partitioning.md#27-core-concepts-and-mental-model)). A null of a number, date or `Guid` key column is its
  own partition too (a nullable `Int64` key's nulls shared the key 0's partition, and a virtual key read them back as 0). A
  `Dedicated` key whose value is `"_shared"` is no longer taken for a shared bucket, and `Where key = <guid>` on a `Dedicated` `Guid`
  key returns its rows once they are cold (it returned none). A data directory written before this train is refused at open, with the
  version found and format 16 named: export it with the build that wrote it and load it into a fresh directory.

- **A shared partitioned table no longer has to name its key twice (BL-1180, 0.9.0).** The hot and cold merges, and a bulk load's merge of its spilled runs, now keep a shared bucket in partition-key order, then cluster order, as the flush and the bulk load write it. A key derived by a function such as `TruncateToDay` is not ordered that way: its directories are merged in cluster order, as before. So a per-key history keeps one run per key after a merge with `clusterColumns` on the time column alone. The flush also orders a non-string or multi-column key by value (an `Int64` key's `9` before `10`), and strings sort by code point everywhere, so a bucket whose string keys mix an emoji (or another character above U+FFFF) with characters from U+E000 to U+FFFF no longer loses its per-key runs at the flush. [Partitioning](guides/partitioning.md#should-this-table-have-a-partition-key-p45) and [Market data](guides/market-data.md) now say so, and keep the old layout (the key as the first `clusterColumns` entry) for 0.7.1 and earlier, where it is still needed.
- **Partitioning: the decision to partition is the size of the table, and a million rows per key is the later `Dedicated` line.** [Should this table have a partition key?](guides/partitioning.md#should-this-table-have-a-partition-key-p45) opened by requiring every key to fill a segment (~1 000 000 rows), then showed a 200-million-row table with ~200 rows per key as `Auto`/`Shared`. The first test is now total rows divided by one segment — a result near one means no `partitionKey` — and rows per key chooses `Dedicated` only once that test has passed. The same correction is in [Bulk load](guides/bulk-load.md#choosing-partition-storage-mode), [Build apps](guides/build-apps.md), the chat use case in Data Authorization, and the index blurb. The read chooses the layout those row counts allow: a tick tape (tens of millions of rows per key) is `Dedicated` and clustered on time; a daily per-key history (thousands of rows per key, loaded as a day of every key) is `Auto`/`Shared` with a bucket count near the ceiling and names the key both as `partitionKey` and as the first `clusterColumns` entry, then time — the merge orders by `clusterColumns` only (**BL-1180**), so a partition key alone does not keep per-key runs; a sensor window whose old rows are irrelevant stays unpartitioned, with retention. [Market data](guides/market-data.md) is marked as the tick fixture, including its candle materialized queries, which serve a tail of a time-bucketed result and not one ticker's history across years.

## 0.7.1 — 2026-10-27

**Server / NuGet:** **0.7.1**. `@aouda/client` / Studio remain **0.7.0**. BL-1177 declarative DDL lock. Inline markers name `0.7.1`.

- **A table that schema apply created refuses HTTP DDL in every `InferenceMode`, not only `Extend` (BL-1177, 0.7.1).** In
  `On`, the default, a typed C# client's default reconcile (`AutoReconcileSchema` + `Unsafe`) deleted every column its class did not
  declare from a table the schema file had just applied, such as a derived `SearchText`. The drop is now refused (`400
  DECLARATIVE_SCHEMA_DDL_FORBIDDEN`), as are rename and drop of the table, its options, and a policy change to its temperature or
  retention. Residency tuning (`memoryRowCap`, `targetMemoryBytes`, `memoryFilter`, `hotOnlyBackstop`) stays open in every mode,
  `Extend` included. The lock is logged with the create, so a replica and a point-in-time restore hold it too. A typed client's
  first write therefore fails with `AoudaSchemaException` and the column survives. Set
  `AutoReconcileSchema = false` on clients that write to declarative tables. `InferenceMode` decides only what an insert into a missing
  table does: `On` still does not create one, only `Extend` does. The schema guides now say so, and they also say that bulk load does
  not reconcile. See [Schema § what `InferenceMode` decides](guides/schema.md#schema-evolution).

## 0.7.0 — 2026-10-26

**Server / NuGet / `@aouda/client` / Studio:** all **0.7.0**. BL-1176 — `permissionColumn` on `auth-db-pls`, RLS resolvers without `targetTable`. Inline markers name `0.7.0`. ⚠️ Server NuGet/archives/image for 0.6.0 were not published (pack `NETSDK1094`); this train is the first server tag after 0.5.0 and includes Lead plus BL-1176.

- **An `auth-db-pls` table declares the column its grants filter (BL-1176, 0.7.0; breaking).** A table names
  `permissionDimension` — the grant namespace, an opaque name such as `fx_source` — and `permissionColumn`, the column the grant
  keys are compared with. Both are required, and neither is inferred: a dimension spelled like a column no longer selects it, and
  the partition key is no longer a fallback. One `MORN` grant can now be scoped per product (`fx_source`, `rates_source`) while the
  column stays `Source`. A table created without the column denies per-user access until it declares one. See
  Data Authorization §19.4.
- **An RLS resolver names no table, and its name is unique (BL-1176, 0.7.0; breaking).** `targetTable` is gone from the
  resolver admin API and its list filter; a table binds a resolver by `rlsResolverName`. A `PartitionGrant` rule names its
  dimension (`{"dimension":"team"}`); a bare name is refused. See §19.9.
- **The authorization guide's create-table examples use the real request shape.** They wrapped the auth fields in a `security`
  object, flagged keys with `isPrimaryKey` / `isPartitionKey` and left out `database`, none of which the create-table request
  takes — the server refused them (`MISSING_DATABASE`). They now send `database`, `primaryKeyOrder` / `partitionKeyOrder` and the
  auth fields at the top level.
- **The authorization pages show the dimension and the column as two things (BL-1176).** The feeder and market-data examples
  use a `quote_source` grant against a column named `Source`, and §19.4 adds one grant scoping two tables whose columns differ
  (`Source`, `QuoteSource`). `auth/index.md`, `auth/reference.md` and the AI index now list `permissionColumn`, and the resolver
  rows drop `targetTable`. `AUTH_RESOLVER_NAME_CONFLICT` is documented as the `400` the server returns; the reference said `409`.
  `POST …:create-vector-column` refuses `permissionColumn` without `auth-db-pls` (`400`).

## 0.6.0 — 2026-10-25

**Server / NuGet / `@aouda/client` / Studio:** all **0.6.0**. Lead train (ADR 0064–0066). Inline version markers for what this train ships now name `0.6.0`.


- **An accepted strict load refused for a duplicate key says so (BL-1163, 0.6.0).** A `validation: "strict"` load answered
  `accepted` whose commit finds a duplicate key is reported `failed` / `BULK_LOAD_DUPLICATE_PK` by `GET .../bulk-load/{jobId}`, and the
  SDKs raise their duplicate-key error — it was reported `lost`, which says to load it again. And a restored backup, or a replica
  bootstrapped from its checkpoint image, still answers the idempotency keys of the bulk loads it holds (BL-1165). See
  [Bulk load](guides/bulk-load.md).
- **Bulk loads: what the Lead whole-branch review corrected (0.6.0).** A load at `validation: "strict"` finds a `Date` key the
  table already holds when the body carries the date as text (it was missed, and the key stored twice). A backup, a replica's
  checkpoint image and a branch wait for every `os` load they copy, so a power loss never leaves a copy holding a load the database
  dropped; and a change to a derived column's expression no longer makes a process crash drop an `os` load. A table made `memory` or
  `unlogged` is that on its replicas too. `GET .../bulk-load/{jobId}?waitMs=` waits its full time (it was cut at 30 s with `504`).
  See [Bulk load](guides/bulk-load.md).
- **Bulk loads and `unlogged` tables: what the Lead group 6 review corrected (0.6.0).** In a multi-table load, a value in a
  column the row's own table does not have is refused, even when another table of the job has it (it was dropped). A job that follows
  an `os` job (`afterJobId`) commits only once that job is synced, so a power loss never keeps the follower and drops the job it
  follows; a branch's creation waits for it too. If an `os` job's background sync fails, the database refuses durable writes until a
  restart — now said. An `unlogged` table's after-crash rule holds for a process crash, not a power loss — now said. A `rebuild` query
  may never be current under a steady stream of writes (BL-1149), and a token read of one waits for its rebuild — now said. See
  [Write durability](guides/write-durability.md) and [Materialized queries](guides/materialized.md).
- **A bulk load's own durability, `strict` or `os`; and `unlogged` tables emptied after a crash (Lead S26c, 0.6.0).**
  `:begin` takes `options.durability`: `strict` fsyncs every segment file, its directory and the commit record before the job is
  visible (what every load did); `os` skips the fsync, survives a process crash, and after a power loss is kept whole or dropped
  whole and reported `lost` (`BULK_LOAD_LOST`, `durability: "os"`) — load it again with the same key. Omitted, a load takes `os` in
  an `os` database and `strict` everywhere else. Until the server has synced an `os` job, the database's durable writes wait for it.
  `strict` in an `os` database, and `os` for a multi-table job, a table with vector columns, or an edge or vector table, are refused
  `400 BULK_LOAD_INVALID_OPTIONS`. `:begin`, `:commit` and `GET {jobId}` report `durability`; `BulkLoadOptions.Durability` /
  `BulkLoadJobHandle.Durability`, `@aouda/client`'s `durability` and the CLI's `--durability`. Separately, an open
  that does not follow a clean close now **empties an `unlogged` table that was being changed** (a statement in flight, or rows
  only partly flushed), with a warning naming each: its segments could hold part of a statement. A table that was not keeps its
  flushed rows. See [Bulk Load](guides/bulk-load.md#a-loads-durability-strict-or-os-lead-s26c-060) and
  [`unlogged` after a crash](guides/write-durability.md#unlogged-after-a-crash-lead-s26c-060).
- **One word for what a write survives: `durability` — `strict`, `os`, `unlogged` or `memory` (Lead S26, 0.6.0; ADR 0066).**
  It replaces a database's `enableWal`, the memory-only mode (`dataDurability: MemoryOnly`), the per-table `EnableWal` and the
  schema's `durability.walEnabled`. `strict` (the default, server and embedded) writes the WAL through to disk before a write is
  visible; `os` writes it to the operating system (survives a process crash, not a power loss); `unlogged` has no WAL (the old
  `enableWal: false`); `memory` has no WAL and no data files (the old `MemoryOnly`). A database's level is set at create
  (`POST /api/databases` `durability`, `Aouda:Databases:<db>:Durability`, embedded `Durability`, `--durability`, both SDKs) and read
  at every open; a database with a WAL cannot be reopened without one (BL-1145). A table may name `strict`, `unlogged` or `memory`
  (`"durability": { "level": … }`) or inherit; `GET …/tables/{table}` reports `durability: { level, source }` and
  `GET /api/databases/{db}` `options.durability`. The old names are refused, not aliased (`400 INVALID_REQUEST`, a startup or
  schema validation error, a throwing open), and a data directory from an earlier build is refused (catalog format 12, registry
  format 3). See [Write Path Durability](guides/write-durability.md#durability-levels-lead-s26-060).
- **Pipelined bulk loaders into one table: keep to two on the default lane once jobs fill their queue (Lead S31, 0.6.0;
  BL-1117).** The guide said up to four pipelined loaders into one table finish. That holds while no job's queue
  (`Aouda:BulkLoad:MaxQueuedAppendBytes`, 64 MB) fills; with larger jobs an `:append` waiting for room keeps its lane permit, a
  pipelined loader has two `:append`s, and three loaders can starve the lock holder until the 30 s lock timeout. See
  [the bulk-load guide](guides/bulk-load.md).
- **A committed bulk load is never reported failed, a queued job commits by `:commit`, and a multi-table load commits on every table
  or none (Lead group 5 review, 0.6.0).** A committing body sent again and refused `state=Deferred` or `state=Completed` is past
  its commit point — wait, then `:begin` with the key (both SDKs do; they used to report it aborted). A body whose job is still queued
  behind another load is declined `409 BULK_LOAD_COMMIT_QUEUED`, its frames kept: send `:commit` (both SDKs do) — four such bodies used
  to hold every `:append` lane permit until the lock timeout. A job that loads several tables writes its closing frame on a single
  node too, so a crash cannot leave one table's rows without the other's. `afterJobId` naming a job on other tables waits for its
  outcome. See [`:append`](reference/http-api/bulk-load.md#post-jobidappend) and [the bulk-load guide](guides/bulk-load.md).
- **Database catalog credentials (BL-1128).** `GET /api/databases` and `POST /api/databases` need a server credential
  (`mk_srv_` or a scoped server key). A live application `mk_svc_` / `mk_adm_` on those routes is **403**
  `AUTH_KEY_ROUTE_MISMATCH` (not 401 `AUTH_API_KEY_INVALID` / "Unknown API key"). `GET /api/databases/{name}` accepts a
  read credential for that database, including its `mk_svc_`. A service process checks existence with get-by-name; it
  does not list or create databases. [HTTP API](reference/http-api/databases-and-queries.md#database-catalog-api),
  [Getting Started](getting-started/index.md#creating-databases-via-api).
- **`@aouda/client` on the bulk-load contract of Lead S21a / S21b (Lead S22, 0.6.0).** Its frames are numbered across a job,
  a resume goes by `nextSequence` (refusing a load framed differently, `BULK_LOAD_CURSOR_MISMATCH`), the job's last frame body
  commits it, and a failed `:append` is sent again by the SDK after a keyed `:begin` — a body sent twice is applied once (BL-404).
  `bulkLoadJobs` begins job N+1 with `afterJobId` once N's last body is written (Node), or commits each job by `:commit` while the
  next is sent where the `fetch` cannot say when a body was written. See [the TypeScript client](clients/typescript.md#bulk-load-a-body-sent-again-resume-and-a-committed-job-lead-s14-s22-060).
- **A materialized query names its currency: `current` or `rebuild` (Lead S27b, 0.6.0).** `"currency": "rebuild"` (in
  `aouda.schema.json`, or on `POST …/materialized-queries`) keeps a result by rebuilding it, never incrementally: a change to its
  source leaves it behind and unused for reads until it is rebuilt — once the source is quiet, after a load, or on `:refresh`.
  Omitted is `current`, as before. The status reports `currency`. See [Materialized queries](guides/materialized.md#27-core-concepts-and-mental-model).
- **A bulk load emits no change events on the table it loads — now said (Lead S27b).** A subscriber to the table sees none of
  the load's rows; a subscriber to a materialized query's result sees the result's changes. See [Real-time](guides/real-time.md#27-core-concepts-and-mental-model).
- **A bulk load checks its rows, and names a validation level (Lead S27a, 0.6.0; breaking).** Every load now refuses a
  column its table does not have and a missing primary key — each `:append` frame is checked before any of it is applied, `400
  INVALID_REQUEST` naming the column and the row (BL-1130, BL-1129: the column was dropped, the key stored as `0`). `validation`
  (`coerce`, the default, or `strict`) says what else: `strict` refuses a null in any NOT NULL column and fails the job at its
  commit on a duplicate key (`409 BULK_LOAD_DUPLICATE_PK`), only on a table whose key mode is `Strict`. `pkUniquenessOverride`,
  which nothing applied, is removed and refused. See [A load's validation](guides/bulk-load.md#a-loads-validation-coerce-or-strict-lead-s27a-060).
- **A bulk load checks less than an insert — now said (Lead S22).** A null in a non-nullable column is stored as the type's zero
  (an `Int64` primary key as `0`; BL-1129), a column the table does not have is dropped (BL-1130), and a duplicate key is loaded as
  a second row; an insert refuses all three. See [`:append`](reference/http-api/bulk-load.md#post-jobidappend). (Since **Lead S27a** in the same
  train, a missing key and a column the table does not have are refused at every level, and a duplicate key at `validation: "strict"`;
  see the entry above.)
- **A bulk-load body sent again loads none of its rows twice (Lead S21a, 0.6.0; breaking on the wire).** A job's frames are
  now numbered across all its `:append` bodies, and the server applies each number once: a frame below the job's `nextSequence`
  is acknowledged and skipped, one above it is refused `409 BULK_LOAD_CURSOR_MISMATCH`, and a frame is applied whole or not at all
  (a frame over `maxRowsPerAppend` — now a per-frame limit — or a multi-table frame with one unroutable row is refused with none of
  its rows queued). `nextSequence` replaces the row cursor `resumeFromRow` in `:begin`, and appears in every `:append` response and
  refusal and in `GET {jobId}`; a JSON column-array body carries its frame number as `seq` (refused without it); and a `:commit` may
  name the frames it sent, refusing to commit a job that applied others. The C# SDK now recovers a failed `:append` itself — a
  keyed `:begin`, then the same body — where it used to throw on the first connection error, and resumes a job by frames, refusing
  a resume whose framing changed. `@aouda/client` does the same from Lead S22. See [the frame numbers](reference/http-api/bulk-load.md#a-jobs-frames-are-numbered-lead-s21a-060).
- **A bulk-load job commits in its last body, and a job sent behind a failed one never commits (Lead S21b, 0.6.0).** A
  column-batch `:append` body whose end frame carries `commit` (the `:commit` options) ends the job's rows and commits it, and is
  answered as `:commit` — so a job needs no `:commit` round trip, its segments are finalized while the client sends the next job,
  and only its commit point waits for the jobs before it. Sent again after its answer was lost, such a body commits each row once
  (a job still committing says `state=Committing`; one already committed replays on a keyed `:begin`). `:begin` takes
  `afterJobId`: the job then takes its place after that one and commits only if it committed, else `409
  BULK_LOAD_PREDECESSOR_NOT_COMMITTED` with none of its rows loaded. The C# SDK's `BulkLoadJobsAsync` uses both, so a sequence of
  jobs commits a prefix of them, in order, whatever fails. `:commit` stays for jobs whose last rows are not frames; a JSON body
  that carries `commit` is refused. See [a body that commits its job](reference/http-api/bulk-load.md#a-body-that-commits-its-job-lead-s21b-060).
- **Pipelined loads into one table overlap their commits with the next job's rows (Lead S19, 0.6.0).** A table's bulk-load
  lock now passes to the next queued job when a job's rows end, not when its `:commit` returns, so job N+1's rows load while job N
  drains, writes and commits. Nothing a client sees changes: a `:commit` still returns after its own job is durable and visible,
  commits on a table stay first in, first out (a later job waits at its commit point for the earlier one — the commit line's new
  `commitWaitMs`), and an update, delete or other write waits for every load in flight when it arrived. `lockHoldMs` now ends at
  the hand-over. See [Several jobs into one table](guides/bulk-load.md#several-jobs-into-one-table-pipelined-lead-s18b-060).
- **A replica no longer answers a bulk load's token before it has the load, and `:commit` leaves the `:append` lane (Lead S18a,
  0.6.0).** A read presenting a token on a secondary is served only once that node holds every bulk load committed at or
  below the token: until then it waits, then answers `TOKEN_UNSATISFIED` / `TOKEN_FETCH_PRIMARY`, and
  [`GET /admin/replication/status`](reference/http-api/backup-and-cluster.md#get-adminreplicationstatus) names the load (`bulkLoadHold`,
  `tokenCoveredPosition`). Before, the token was covered the moment the load's closing frame arrived — and no server fetches a
  load's segments to its replicas yet (**BL-1116**), so a replica covered tokens for rows it never had. Separately, `:commit` is on
  no admission lane any more: four `:append`s waiting behind an earlier job on the same table could hold all four permits
  of `Aouda:BulkLoad:MaxConcurrentStreamingRequests` while that job's `:commit` — the one request that would let them drain —
  waited for one, until the waiting jobs failed on the 30 s lock timeout. Run no more loaders into one table at once than that
  setting (**BL-1117**).
- **The TypeScript SDK takes column batches, and speaks the column-array wire (Lead S14, 0.6.0).** Data a TypeScript
  application already holds as columns (Arrow, Parquet, typed arrays) is bulk-loaded and inserted with no row object in between:
  build columns with the `column` factories (`column.int64`, `double`, `bool`, `string`, `dictionary`, `timestamp`, `decimal`, …;
  `null` a null cell, `undefined` an absent one), make a `ColumnBatch`, and pass it to `bulkLoad` or `insert`. On kb2 a million
  rows go through the SDK in 0.32 s as batches against 5.7 s as row objects. The client now speaks Lead S12's column arrays on
  every surface it used to send or read rows on, so it works against a server of this train again; `generatedValues` is
  `{columns, data}` with `forRow(i)`. A bulk load's `:append` is never re-sent, whatever the retry policy (it could duplicate
  rows); a failed load can be resumed by running it again with the same `idempotencyKey`, from the row the server needs next; and
  a key whose job already committed returns that job instead of failing `409`. An insert is re-sent only after a refusal that
  proves it was not applied, never after a timeout. A subscription snapshot with pages missing is an error, not a short snapshot.
  The HTTP reference now documents `resumeFromRow` and `:begin`'s `alreadyCompleted`, and no longer calls `rowsDurablyCommitted`
  the resume offset.
- **The C# SDK takes column batches, and has its own page (Lead S13, 0.6.0).** A .NET application that already holds its
  data as columns (Parquet or Arrow row groups, a data frame, another database's export) can insert and bulk-load it without
  building a dictionary per row: build columns with `ColumnBatchColumn`'s typed factories (`FromInt64s`, `FromDoubles`, `FromBools`,
  `FromTimestamps`, `FromDecimals`, `FromStrings`, `FromDictionary`, …, with optional null and absent bitmaps), make a batch with
  `ColumnBatch.Of`, and pass it to `InsertAsync(batch)` (which returns the inserted count and the generated values as column
  arrays) or a stream of them to `BulkLoadAsync(table, batches)`. Each batch is written as column-batch frames straight from its
  arrays; small batches share an `:append` body, a large one is split across several, and a resumed load skips rows inside a
  batch. A malformed batch is refused before it is sent, naming its column and row. The row and object APIs are unchanged. The
  new [.NET Client](clients/dotnet.md) page documents `Aouda.Client` as a whole — connecting, options, inserts, bulk load, what
  is and is not re-sent after a failure, and errors — which until now was spread across Getting Started and the guides.
- **The REST API speaks column arrays (Lead S12, 0.6.0; breaking on the wire).** Every JSON write body now sends its rows the
  way a query result already arrives: `columns` (the names), `data` (one array per column) and, for a cell that is not given,
  `absent` — which, unlike `null`, lets an auto-increment id be generated or a default apply. That holds for `POST …/rows`, a
  branch insert, a WebSocket `stream_rows`, a named mutation's `batchParam` argument and the schema seed (`aouda.seed.json` too); a
  body that still sends `rows` is refused `400 ROW_OBJECTS_UNSUPPORTED`, naming the shape to send. A bulk-load `:append` takes
  frames or one JSON column-array body — NDJSON is refused `415` — and a JSON body now carries what only NDJSON could (a vector, a
  nested value). On the read side the `format` parameter is gone (`400 INVALID_FORMAT`; results are always column arrays), and the
  materialized-query read, `generatedValues` (one cell per request row), WebSocket `snapshot` pages, vector `:nearest`, graph
  `:khop` and the policy inspector's samples answer column arrays too. A row-shaped body cost a key per value on every row; column
  arrays name each column once and are read by one decoder on every surface. The C# SDK of this train speaks the new wire with
  the same public API; `@aouda/client` and Studio follow in their own 0.6.0s. See
  [the write body](reference/http-api/data-mutation.md#column-arrays-the-write-body).
- **The graph and vector REST endpoints are documented (Pass-10).** The server has long exposed edge tables (create, insert,
  `edges:traverse`, `edges:khop`, `edges:shortest-path`) and vector columns (create, insert, `:nearest`) over HTTP; the graph and
  vector guide said they were not exposed. See [the HTTP reference](reference/http-api/data-mutation.md#graph-and-vector-endpoints).
- **Column-batch frames are version 2, `ACB2` (Lead S09, 0.6.0; breaking on the wire).** Every frame body — a query response
  read as frames, a bulk-load `:append`, a `/rows` insert — ends with an **end frame**, and every frame carries a sequence number.
  A query response's row count, statistics, total matches and warnings now travel in that end frame (the `X-Aouda-Row-Count`,
  `-Stats`, `-Total-Matches` and `-Warnings` headers are gone), so the server streams a whole-table export from its first row
  instead of holding a batch and counting the rows first. A response cut anywhere is an error in both SDKs, never a shorter
  result, and a failure after the response started reaches the caller as its own typed error instead of a dropped connection that
  was retried. The media type is `application/vnd.aouda.column-batch-v2` (`"column-batch-v2"` on `:begin`); an `ACB1` body or the
  old type is refused `415 FRAME_VERSION_UNSUPPORTED`. Upgrade the server and both clients together. See the
  [HTTP reference](reference/http-api/bulk-load.md#the-column-batch-frame-acb2).
- **The server is precompiled in the image, the archives and the `aouda` tool (Lead S06, 0.6.0).** Every published server is
  ReadyToRun, so a fresh or restarted server spends less of its first minute compiling: on the project's test machine the image's
  first-impression run (start, sign-in, schema, a 1 M-row load, three first queries) takes 6.6 s instead of 8.5, and a restart answers
  its first aggregate in 3.2 s instead of 4.2. Steady query speed is unchanged. The image is ~30 MB larger, an unpacked archive ~23 MB. Still
  framework-dependent: nothing to install or configure differently.

## 0.5.0 — 2026-10-19

Docs for **server 0.5.0**, **`@aouda/client` 0.5.0** (the three Horizon changesets, plus the BL-1032 prefix check),
**`Aouda.Client` 0.5.0** and **Studio 0.0.28** (pin `@aouda/client` 0.5.0 after that version is on npm). Every
`(**…, 0.6.0**)` marker for what this train ships now names `0.5.0`.
[compatibility](clients/compatibility.md) has the 0.5.0 row. ⚠️ Merge after the server tag `v0.5.0` and `@aouda/client` 0.5.0
on npm exist. A 0.4.0 data directory does not open (catalog format 10).

- **Named service keys, overlapping rotation, and an auth-admin credential (BL-1032, 0.5.0).** A server key mints
  service keys by name (`POST /api/databases/{db}/service-keys`), lists prefixes, and revokes one name. Rotate and
  `regenerate-keys` take `overlapSeconds` (max 86400); omit it or send `0` to revoke at once, and the response's
  `validUntil` is when the old secret stops. `mk_adm_` (`/auth-admin-keys`) administers users and grants on one
  application auth database and does not bypass PLS / RLS. `Aouda.Client` and `@aouda/client` refuse a key prefix in
  the wrong setting. HTTP API,
  auth reference,
  getting started.
- **Data past its time stops costing anything: windowed materialized queries, table retention, and deleting by dropping
  segments (Horizon, 0.5.0; ADR 0063).** An `aggregate` with a time bucket or a `topNPerGroup` grouped by a time column
  may declare `window: { keep }`: its result keeps only the groups at or after its **horizon** (the server's clock minus `keep`,
  persisted before any reader sees it, never moved back), maintenance and a history load build nothing below it, and **a read
  below it is computed from the source** by the query's own build code (`stats.windowCompletionRows`, in pieces under the read's
  budget) — so a window decides what is fast, never what is returned. Status reports `window` and `horizon`; routing reaches a
  windowed result only inside its window. **Expiry** drops whole segments behind the horizon and writes nothing (one catalog batch
  a round; segments cut by time slice). A table may declare **retention** (`policy.retention: { keep }`): rows below its horizon
  are not returned, not matched by `UPDATE` / `DELETE`, and a write below it is accepted and counted as `expiredRows`; queries
  over it keep their history. **`DELETE … WHERE t < X`** on a table clustered by `t` costs metadata, not rows: an early expiry
  with retention, one log record and whole-segment retirements without. **Deleted rows** stop costing: a segment with no live row
  is retired, `TRUNCATE` drops the table's segments, a cold segment a quarter dead is rewritten whatever its size, and scans skip
  what has no live row. **Subscriptions** get a snapshot that carries its horizon, a `horizon` message when it rises and a
  `range_delete` message for a `DELETE` before a time, instead of a row event per row. Known limitations are named with their
  cards (BL-1059 … BL-1071). ⚠️ A data directory written by 0.4.0 is refused at open (catalog format 10, no migration).
  [Windows](guides/materialized.md#windows), [retention](guides/retention.md),
  [subscriptions](guides/real-time.md#horizons-and-range-deletes), [bulk load](guides/bulk-load.md),
  [sizing](guides/sizing.md#windowed-results), [defaults](guides/defaults-reference.md#horizons),
  [HTTP API](reference/http-api.md).

- **A bulk load into a table with PLS or RLS requires a `service_role` key (BL-1031, 0.5.0).** `:begin` answers
  `403 AUTHORIZATION_DENIED` for every other caller, including one whose grant would allow an insert and a user JWT
  that carries `api_key_kind=service_role`. Those authenticator claim names (`auth_type`, `api_key_kind`, `api_key_id`,
  `api_key_prefix`, `api_key_name`, `aouda_auth_db`) are rejected on `PUT …/claims`. A table with no
  PLS and no RLS policy is unchanged. [Bulk load](guides/bulk-load.md),
  authorization.

## 0.4.0 — 2026-10-13

Docs for **server 0.4.0** (LoadSpeed, NativeClients, the 0.4.0 integration's security review), **`@aouda/client` 0.4.0**,
**`Aouda.Client` 0.4.0** and **Studio 0.0.27**. Every `(**…, 0.6.0**)` marker for what this train ships now names `0.4.0`;
[compatibility](clients/compatibility.md) has the 0.4.0 row. ⚠️ Merge after the server tag `v0.4.0` and `@aouda/client` 0.4.0 on npm exist.

- **A database with no linked auth database needs server credentials on the admin listener once a server auth database exists
  (BL-1017; security, present in 0.3.0 and earlier).** It stayed open to anyone there — reads, writes, DDL, quarantine and
  `DELETE /api/databases/{db}` — while `/api/databases` itself needed server credentials. Now every request to it, WebSocket and
  long-poll included, needs a server user's token, `mk_srv_` or a server key with a role on it, and is authorized by the server
  auth database's grants; an anonymous one is `401`, as for a database that does not exist. Before setup, and on the data-plane
  listener, nothing changes ([databases without authentication](getting-started/index.md#9-databases-without-an-auth-database),
  the auth states,
  how data endpoint auth works). The scenario 4 example in
  [architecture](auth/architecture.md) now uses `/api/auth/admin/api-keys`' actual body (`roles: [{ role, scope }]`).
- **A memory budget derived from the host keeps its heap limit (BL-983's fix).** BL-983 lowers the .NET heap's limit at runtime so
  that an explicit `MaxTotalRamBytes` holds for the whole process. During the release's final gate it did so for a derived budget
  too, which already leaves 30 % of a container's limit outside it: in a 512 MB container the heap's limit fell from 315 to 191 MiB
  within minutes and a materialized query stayed stale for the rest of the run. Now only an explicit ceiling (configured, or set by a
  live resize) lowers it ([sizing](guides/sizing.md)).
- **Databases that share an auth database are one trust domain — documented (BL-1018, open).** A refresh token or a native sign-in
  code issued at one is redeemed at another linked to the same auth database, for a session there; an access token is not. Who
  should share an auth database and who should not: use cases; notes in
  [the auth reference](auth/reference.md#sessions-are-devices) and [Pattern E](auth/architecture.md).

- **Release 0.4.0 preparation: what the integration of NativeClients and its security review changed.** An RLS rule's literal is
  bound to its column's type wherever it is applied — subscriptions, materialized-query rows and the write check, as queries already
  did (BL-1015; authorization). `PUT /admin/backup/schedule` and
  `PATCH /admin/config` answer `503` + `Retry-After` when their save is refused and change nothing (BL-1016;
  [HTTP API](reference/http-api.md)). A WebSocket or long-poll token check refused for capacity is the refusal's code, not
  `AUTH_TOKEN_INVALID` ([`auth_error`](reference/http-api/websocket.md#auth_error)). An MFA challenge, a backup code and a reset OTP are spent
  once, by the first of two concurrent requests ([auth error codes](auth/reference.md)). A native sign-in's `POST …/auth/token`
  refused for capacity leaves the code redeemable. The server's database registry is version 2: an older one is refused at startup,
  as a 0.3.0 data directory is.

- **0.4.0 does not open a data directory, backup or replica checkpoint written by 0.3.0 or earlier (catalog format 7;
  breaking).** 0.3.0 wrote catalog format 6. This train deleted every reader of an older shape and added columns to an auth
  database's sessions table, so a 0.3.0 directory would have been half read; it is now refused at open (and a 0.3.0 backup at
  restore) with `CatalogFormatException`, naming the version found and the one this build reads, like every older format before
  it. There is no migration: reload the data from its source with 0.4.0, and have users sign in again (their sessions and keys lived
  in the old auth database).

- **Links between pages work on the published site (LoadSpeed K55).** The site was built without `jekyll-relative-links`, so
  every link written as a relative `.md` file — about a thousand, on nearly every page — was published as that file name and
  answered 404 (`/guides/defaults-reference/sizing.md`); a directory-style link (`../getting-started/`) resolved one level too
  deep. The plugin is on, the directory-style links are `.md` links, and the leftovers of the engine repo's file names
  (`Getting-Started-Auth.md`, `Auth-Data-Authorization.md`, `../decisions/…`) point at this site's pages or at the engine repo.
  Five anchors that named no heading are fixed. `scripts/check-anchors.py` checks every internal link and anchor of a built
  site (README, "Checking links").

- **A database's memory cap is `maxMemoryShareBytes`; `maxMemoryBytes` is ignored (BL-980, LoadSpeed S10b; breaking).** The
  create-database request (`POST /api/databases`) and every database response's `options` carry `maxMemoryShareBytes` — a cap on
  that database's share of the one server budget, as `maxMemoryBytes` always was. A request that still sends `maxMemoryBytes`
  has it ignored: the database gets no cap. `@aouda/client`'s `databases.create` takes `maxMemoryShareBytes`; the C# SDK's
  `CreateDatabaseOptions.MaxMemoryShareBytes`. The server configuration's `Aouda:Databases:{db}:MaxMemoryBytes` was already
  refused at startup ("no longer supported") — several guides still listed it as the cap; they now name `MaxMemoryShareBytes`.
  Pages: `reference/http-api.md`, `guides/sizing.md`, `guides/storage.md`, `guides/server-multi-database.md`,
  `guides/partitioning.md`, `guides/hot-cold.md`, `getting-started/index.md`.
- **An explicit memory ceiling holds for the whole process, and an explicit 2 GiB is honoured (BL-983, LoadSpeed S10a).**
  `MaxTotalRamBytes` is now an RSS ceiling in full: the server measures the memory outside the .NET heap every 10 s and lowers the
  heap's limit by whatever exceeds its reserve, and caps glibc's malloc arenas at two. The sizing guide's interim advice (a
  container limit ~10 % above the setting, `MALLOC_ARENA_MAX=2`) is removed. `MaxTotalRamBytes` defaults to `0` ("derive it from
  the host"); before, the default was 2 GiB and an explicit 2 GiB was read as "not configured" and replaced by the derivation.
  Pages: `guides/sizing.md`, `guides/defaults-reference.md`, `guides/hot-cold.md`.

- **One decimal: `Decimal(p,s)` only; the undeclared `Decimal` is retired (LoadSpeed S13; breaking).** `Decimal(p,s)`
  (1 ≤ p ≤ 18, 0 ≤ s ≤ p), a scaled 64-bit integer on disk and on the wire, is the only decimal type; the 128-bit
  `System.Decimal` of any scale is gone. `"type": "Decimal"` without `precision` and `scale` — schema documents,
  `POST …/tables`, `POST …/tables/{t}/columns` — is `400` ("A Decimal column declares its precision and scale …"), as is a
  precision above 18. A computed output's `type` and `cast`'s target spell it `"Decimal(18,6)"`; plain `"Decimal"` is
  refused there too. A C# `decimal` property needs `[AoudaDecimal(p, s)]` (`Aouda.Abstractions.Attributes`) for
  `CreateTableAsync<T>()` and the embedded engine, and a table created from its first row no longer infers a decimal column
  from a C# `decimal`. A data directory holding a column of the old type (type 13) is refused at open, naming the column —
  export it with the build that wrote it; there is no migration. On the wire, the column-batch frame's 128-bit `Decimal`
  kind (6) is deleted and refused `400`; decimals travel only as `ScaledDecimal` (kind 8), one scale per column, which the
  C# SDK, `@aouda/client` and the server's NDJSON reader now use throughout, and query results send a decimal column as
  `ScaledDecimal` at its declared scale (JSON gives exactly that many places). Compute is exact: `sum` of a decimal is
  `Decimal(18,s)` and refused past 18 digits in a query as in a materialized query, `avg` is a `Double`, `min` / `max`
  keep the column's scale, and expressions compute at fixed scales (`*` adds them, `/` gives at least 6 places, a literal
  keeps the scale it is written with, `round(x, n)` is scale `n`) with an overflow an error, never a wrap or a silent
  `Double`. [Schema — `Decimal(p,s)`](guides/schema.md#decimalps-a-decimal-stored-as-a-scaled-integer-columnarcore-s13-020),
  [HTTP API — data types](reference/http-api.md#data-types), [the frame](reference/http-api/bulk-load.md#post-jobidappend),
  [Insert-time transforms](guides/insert-transforms.md), [Materialized queries](guides/materialized.md),
  [Query](guides/query.md), [.NET client](clients/index.md), [TypeScript client](clients/typescript.md),
  [Compatibility](clients/compatibility.md).
- **A refusal is answered as one everywhere it was not yet (BL-944, LoadSpeed K46).** A refusal no other code names is
  `503 SERVICE_UNAVAILABLE` with `Retry-After`, never a `500`. `SERVER_STARTING` now carries `Retry-After: 5`;
  `SETUP_REQUIRED` and `SERVER_AUTH_NOT_CONFIGURED` deliberately carry none — an operator ends them, not time. A refused
  `DELETE /admin/notifications/email` or `/sms` is `503` + `Retry-After` and leaves the setting as it was (it answered `2xx`
  and the provider came back at the next start). A refusal wrapped in another error on
  `POST …/materialized-queries/{name}/query` is `503` (or `400 RESULT_TOO_LARGE` for the result ceiling), not
  `400 INVALID_REQUEST`. A self-signup refused part-way is rolled back, so its retry does not find the email taken.
  [HTTP API — server errors](reference/http-api/error-codes.md#server-errors-5xx).
- **`Aouda.Client`: a write stream survives a reconnect, and a `415` on an insert frame is an error (BL-987, BL-980,
  LoadSpeed K42 / K43).** A write or close during a reconnect waits for the stream's re-open instead of failing the stream
  for good; a write already sent when the connection dropped fails with `AoudaConnectionException` — its rows may or may not
  have been written — instead of hanging. A `415` on a frame is an `AoudaException`: the SDK no longer re-sends the insert as
  JSON or stays on JSON for five minutes (that served only an older server behind the same address; `@aouda/client` keeps
  it). [.NET client](clients/index.md), [Real-time](guides/real-time.md).
- **The catalog and schema history read only what this build writes (BL-980, LoadSpeed K42; breaking).** A catalog-WAL record
  in an older layout or of an unknown type, an unknown `PartitionOptions` member, and a table without a data directory (made
  before BL-398) are refused with an error naming what was found, instead of being skipped or guessed. Merging or deleting a
  branch without its `base-catalog.json` (made before F.3) is refused before anything changes — there is no two-way fallback. A
  migration history naming `StartupApply` (or any unknown source) is refused. An aggregate materialized query whose
  `groupByColumns` are plain strings (`AggregateConfig` v1) is refused when read, and a create request in that shape is `400` —
  use `{ "column": "…" }`. `GET /api/tables` always carries `createdAt` / `lastModifiedAt`, and tables a replica or a
  point-in-time replay registers now carry their real timestamps. A database written by an older build is restored from a
  backup taken by this version, or re-created. [Schema — MigrationSource](guides/schema.md#migrationsource),
  [Materialized queries](guides/materialized.md).
- **Older segment, index and bulk-load files are refused, and `rowCountIsExact` is gone (BL-980, LoadSpeed K42; breaking).**
  A `pk_index.spr` of version 1 or 2 is refused, naming the version. A catalog segment entry without a row count is refused,
  so `GET /api/tables`' `rowCount` is always the exact total and **`rowCountIsExact` is removed** from the response, from
  `Aouda.Client` and from `@aouda/client`'s `TableSummary`. A pending bulk-load job record without its commit time is set aside as
  corrupt at open and every materialized query is rebuilt; a pre-P41 `.bulkload.commit` marker is no longer read.
  [HTTP API — tables](reference/http-api/tables.md#get-apidatabasesdbtables), [PK indexing](guides/pk-indexing.md).
- **Replication speaks protocol v4 only, and a replica refuses what it cannot apply (BL-980, LoadSpeed K42; breaking).** A
  primary closes a v1, v2 or v3 handshake without a response — replication has not shipped, so run every node on the same build.
  An election heartbeat missing its profile, hints, hidden or per-database fields is not accepted. A catalog-DDL frame with an
  unknown opcode or payload version, or a DDL record that does not decode, is refused on a replica and aborts a point-in-time
  replay, instead of being skipped. A WAL holding a frame of the retired page-append family is refused at replay.
  [Replication](guides/replication.md#one-build-on-every-member).
- **A point-in-time restore needs the backup's WAL-root incarnation (BL-980, LoadSpeed K42; breaking).** A backup that records
  none — one of a database without a WAL, or one taken by an older build — is refused for a point-in-time restore instead of
  having its epoch inferred from the archive; an exact restore of it is unchanged. A WAL root whose `wal.manifest.json` has no
  root id (only a build before BL-330 / BL-438 wrote one) is refused when it opens. [Backup — PITR](guides/backup.md#4-what-a-point-in-time-restore-returns).
- **Auth databases and tokens from an older build are not upgraded (BL-980, LoadSpeed K41; breaking).** Pre-1.0 nothing is
  kept compatible. An application database's access tokens must carry its URL issuer, `{base}/api/databases/{db}`; the default
  issuer `"aouda"` is no longer accepted beside it (a token carrying it is `401` — sign in again). `"aouda"` stays the issuer
  of the server auth database's own tokens. A refresh token whose stored `aal` is missing or not `aal1` / `aal2` is an invalid
  token (`401`), not an `aal1` session. An RLS resolver rule with no kind denies (fail closed) instead of acting as a read rule.
  Nothing adds tables or columns to an existing auth database at startup, or back-fills `_users.email`'s uniqueness, any more:
  an auth database made by an older build is not upgraded — re-create it. The server JWT's `iss` was documented as
  `{base_url}/api/auth`; it is `"aouda"`.
  Auth defaults, [OIDC discovery](auth/reference.md#discovery-endpoints).
- **A materialized query's result stays in the write buffer while memory allows (BL-910).** A result is rewritten by every load
  that reaches its groups, and sealing it at the small seal size made it a run of small segments, each one more flush and more
  key-index work. While the database's write buffers hold less than half of the write buffer's ceiling (`T11`), a result's buffer
  is no longer sealed at the seal size or flushed on idle; it flushes at its own per-table bound, at a checkpoint, or under memory
  pressure, where the ordinary rules apply. Fewer, larger result segments, more result rows buffered between checkpoints, and
  bulk loads into tables with many queries cost less CPU.
  [Materialized queries](guides/materialized.md#where-a-materialized-querys-result-lives), [Sizing](guides/sizing.md#mq-result-residency).
- **`auto`'s catch-up, two details (LoadSpeed group 2 review).** A load held while its table was loading reported `pending` for
  ever when a query it reaches was in `error`: it now reports `failed` once a pass after its commit has left it owed only by such
  queries, as a load maintained at its commit always did. And the 60 s bound counts from the oldest load no pass has taken in, so the
  last loads of a long migration are caught up 2 s after it stops, not up to a minute later.
  [Bulk load](guides/bulk-load.md#loading-a-lot-of-data-into-tables-with-queries).
- **A materialized query built on another query's result says when it is behind because of it (BL-989).** Its status reports
  `isStale: true` and a `staleReason` naming the query it is built on while that one is behind — for instance while `auto` holds a
  loading table's queries for the catch-up. It used to read `isStale: false` beside `current: false`.
- **`postLoadMqBehavior: "deferred"` is gone; use `"auto"` (LoadSpeed K31; breaking).** With `auto` catching a loading table up in
  one pass and `:commit` not waiting by default (`mqWaitMs` 0), `deferred` differed only in never waiting at `:commit` and in not
  starting a quiet table's maintenance at once. A server from 0.4.0 refuses it at `:begin` with `400 BULK_LOAD_INVALID_OPTIONS`
  (the message says to use `auto`); `mqStatus` and `mqRebuildStatus` are never `deferred`. `Aouda.Client` drops
  `ClientPostLoadMqBehavior.Deferred`, `MqRebuildStatus.Deferred` and `MqCommitStatus.Deferred`; `@aouda/client` drops `"deferred"`
  from `postLoadMqBehavior`, `MqCommitStatus` and `MqRebuildStatusWire`. [Bulk load — deferred loads](guides/bulk-load.md#deferred-loads-and-the-tables-pass).
- **Only a service key bypasses partition- and row-level security (BL-944; breaking).** Up to 0.3.x a server API key
  (`mk_srv_…`) read and wrote past PLS (`jwt-claim`, `auth-db-pls`) and RLS (`auth-db-rls`) on every database it could reach.
  From 0.4.0 only an app's `service_role` key (`mk_svc_…`) does. A server key — and any other key without a user — gets its
  role's grants and, on a protected table, what a request with no user may see: with the usual RLS rules no row (writes
  refused), on a PLS table `403` unless its role is `db_admin` and the read asks for `crossPartitionAccess` (audited). Use the
  database's `mk_svc_` key for whole-database backend access, or `X-User-Token` with a service or server key for one user's
  data. What changed.
- **Sizing: a known gap in the memory ceiling is documented (BL-983).** [Sizing](guides/sizing.md) now says that the process can
  sit 2–5 % above `MaxTotalRamBytes` under load — the memory outside the .NET heap is larger than the server sets aside for it — and
  what to do until it is fixed: a container limit about 10 % above the setting, and `MALLOC_ARENA_MAX=2` on Linux.
- **`@aouda/client` treats a sign-in, sign-up or refresh refused for capacity as retryable (BL-944).** A `503`
  `MEMORY_BUDGET_EXCEEDED` / `WAL_CAPACITY_EXCEEDED` (or `429 SERVER_AT_CAPACITY`) from an auth call is the data calls' error with
  `retryAfterSeconds`, not `AoudaAuthenticationError`; a refused refresh keeps its refresh token and the request that needed it fails
  with the refusal, not its `401`; a refused early refresh keeps using the still-valid token.
- **Refusals on the auth and WebSocket paths are answered as refusals, and leave the retry its token (BL-944).** A JWT check the
  server could not finish for capacity is `503` + `Retry-After` (it was `401 AUTH_TOKEN_INVALID`, which signs a browser user out);
  a password reset refused at the hash, or answered 400 for a weak password, keeps its OTP; an MFA verify refused after its code
  was accepted keeps its challenge (and backup code); WebSocket writes and subscriptions carry `MEMORY_BUDGET_EXCEEDED` /
  `WAL_CAPACITY_EXCEEDED` / `WRITE_CONFLICT` instead of `INVALID_REQUEST`, `SNAPSHOT_FAILED` or `PERMISSION_REVOKED`; the backup
  trigger answers a refusal 503 and other failures 500 (it answered 400). The C# SDK raises `AoudaCapacityException` with the
  server's `Retry-After` for a refused sign-in, sign-up or refresh, keeping the refresh token.
- **`postLoadMqBehavior: "auto"` coalesces while a table is loading (LoadSpeed M.3).** A load into a table that is busy (another
  load in flight, an earlier load still owed, or one committed in the last 2 s) no longer starts its queries' maintenance at its
  commit: they report behind and are caught up in one pass once loading has been quiet for 2 s, or at a 60 s bound while loads keep
  coming. On a 2 GB server with 13 queries the trade load ran at 253 k rows/s (67 k on 0.3.0) and every query was current 440.5 s
  after the load started (650 s) — as fast as the `skip` + pooled-refresh recipe (441.5 s), which the guidance now keeps for when
  you want maintenance off. [Bulk load](guides/bulk-load.md#loading-a-lot-of-data-into-tables-with-queries),
  [defaults](guides/defaults-reference.md).
- **A bulk load's `:commit` does not wait for its materialized queries unless asked (LoadSpeed M.2).** `mqWaitMs` defaults to
  `0` (it was 30000): the commit answers as soon as the load is durable, and a load whose queries are still catching up says
  `mqStatus: "behind"` with `mqFrontierToken`. To go on only once they are current, send `mqWaitMs` (`MqWait` in `Aouda.Client`,
  `mqWaitMs` in `@aouda/client`), or read with the commit's `token`. Neither SDK's code changes; only what the server does when the
  field is left out.
- **Guidance for loading a lot of data into tables with queries (LoadSpeed M.1).** [Bulk load](guides/bulk-load.md#loading-a-lot-of-data-into-tables-with-queries)
  now says, with 0.3.0's measurements: for a migration or initial load, `postLoadMqBehavior: "skip"` and one pooled refresh per
  source table at the end (all queries current 32 % sooner than `auto`, with 42 % less CPU); bulk-load jobs of 10 000 rows or more;
  `InsertMany` for trickles below about 2 000 rows per call. The bulk-load guide's old warning that a refresh after a `skip` load is
  not bounded by the memory governor is corrected: since 0.3.0 it is.
- **An insert of a deleted key is no longer refused as a duplicate after the server evicts and rebuilds segment metadata (BL-954).**
  The duplicate check now follows a segment's replacements, so a delete recorded on the replacement is seen. Nothing was ever
  written wrongly; the insert succeeds now.
- **A large UPDATE or DELETE racing other writers gives up less readily (BL-920).** Its up-to-16 re-runs before
  `409 WRITE_CONFLICT` now pause briefly between them (under a second in all) instead of running back to back.
- **`aouda wal convert` is removed (BL-934).** A data directory holding a single-file `insert.wal` (written before the segmented
  WAL) is refused at open with a message that names the way out: restore from a backup taken by this version, or delete
  `insert.wal` to discard the writes it holds that were never checkpointed. The undocumented `POST /api/databases/{db}/wal/convert`
  is gone too.
- **A capacity refusal's `Retry-After` is at most 30 s (BL-956).** One bulk-load refusal in the 0.3.0 `scale` soak said
  `Retry-After: 300`, and a client that honoured it waited 310 s where the server needed ~15 s. Every `503`
  (`MEMORY_BUDGET_EXCEEDED`, `WAL_CAPACITY_EXCEEDED`) now asks for at most 30 s, and a WAL refusal before the server has measured
  how fast it frees log says 10 s. Ask again then; the next answer carries a fresh estimate. No client change is needed.

- **Native sign-in in both SDKs** (NativeClients S07, Derive ask AQ-7). `createPkcePair()` / `Pkce.CreatePair()`,
  `auth.createAuthorizationCode(...)` for the web front and `auth.exchangeCode(...)` for the native app; recipes for a desktop app
  (loopback) and a phone app (private-use scheme or claimed link) in [Native apps](auth/setup.md#native-apps-sign-in-through-the-browser).
  `guides/build-apps.md` now says what shipped (native sign-in) and what did not (a hosted authorization server, social login, consent).

- **Native apps sign in through the browser** (NativeClients S06, Derive ask AQ-7). A signed-in web front issues a single-use PKCE
  code (`POST .../auth/authorize`); the native app redeems it (`POST .../auth/token`) for its own session at the web session's `aal`
  — MFA done in the browser carries over. Native clients and their redirect URIs (loopback, reverse-DNS scheme, `https`) are registered
  by an administrator. [Native sign-in](auth/reference.md#native-sign-in-through-the-browser).

- **An idle device can still be signed out** (NativeClients group 2 review). A session stays listed, and is ended by `others`,
  `global`, a `DELETE` by id or an admin action, for as long as its refresh token lives — it vanished after 15 idle minutes and kept
  refreshing. An access token from before an MFA step-up is refused once the user's sessions end; a long-poll connection is dropped
  on its next request after a revoke (it was never checked); in Stateful mode a WebSocket opened with an API key is no longer closed
  after a heartbeat; deleting a user refuses every access token they hold; an administrator's MFA factor removal ends the user's
  sessions. SDKs: a refresh refused because the session is over clears the stored tokens (`signedOut`); `signOut` with `others` /
  `global` rejects when nothing was ended; sign-out refreshes an expired token first; TS `auth.refresh()` no longer races an
  automatic refresh into a token reuse.

- **The SDKs tell the app every token change** (NativeClients S05, Derive ask AQ-6). `client.auth.onTokensChanged(listener)` in
  `@aouda/client` (any number of listeners; the WebSocket transport is now one of them) and `client.Auth.TokensChanged` in
  `Aouda.Client`, on sign-in, every refresh — the automatic ones included — and sign-out. Persist the refresh token on each change:
  the server rotates it, and an app restarted with a spent one loses its session.
  Keeping tokens across restarts.

- **Sessions are devices; sign-out signs out this device** (NativeClients S04, Derive ask AQ-5, ADR 0062). A session is one sign-in
  on one device: a refresh updates it instead of adding a row, and it carries the client's `deviceInfo` (≤ 512 UTF-8 bytes) beside
  the user agent and IP the server saw. **`signout` now ends only the calling session** — send `{ "scope": "global" }` to sign out
  everywhere, `"others"` to keep this device. Users list and end their own sessions with `GET` / `DELETE .../auth/sessions`.
  Ending a session refuses its access tokens at once, and a reused refresh token now ends its whole session. Both SDKs:
  `signIn(…, { deviceInfo })`, `signOut({ scope })`, `listSessions()`, `revokeSession(id)`.
  [Sessions are devices](auth/reference.md#sessions-are-devices).

- **Disabling a user ends what they hold** (NativeClients S03, Derive ask AQ-4). Refresh answers `423 AUTH_ACCOUNT_DISABLED`; every
  live access token is refused on the next request, and an open WebSocket closes with `AUTH_TOKEN_REVOKED` within a heartbeat. An
  admin's `DELETE .../admin/sessions/{id}` ends that session's refresh family and access tokens (it deleted the row only), and
  "revoke all", a password change or reset end every session the same way. Each access token is now unique (`jti`): two
  sign-ins in the same second no longer share a token, so ending one session cannot end another.

- **Server-time read bounds** (NativeClients S02, Derive ask AQ-2). A named-query parameter declared
  `{ "serverTime": { "offsetSeconds": -75 } }` is bound by the server to its clock at execute — a presence lease read against
  one clock. One-shot reads only: subscribe refuses it (`NAMED_QUERY_SERVER_TIME_NOT_SUBSCRIBABLE`).
  [Named queries](guides/named-queries.md#server-time-bounds-servertime-parameters).
- **`Date` readable cross-origin**, and both SDKs keep the server-clock offset (`serverClockOffsetMs` / `ServerClockOffset`).
- **`returning` on `insert` and `upsert` named mutations** (AQ-10, BL-639): the rows written — an upsert's one row per key,
  as stored. It was accepted and ignored.
- **Subscription caps and the per-identity quota for several devices** are now in
  [Defaults reference](guides/defaults-reference.md#data-plane-subscriptions-and-the-identity-quota) (AQ-9).

- **Server-time stamps** (NativeClients S01, Derive ask AQ-1). A `Timestamp` column declared
  `derived: { "serverTime": "insert" | "write" }` is stamped by the server's clock on every write path and refuses any
  caller value, so sent-at and last-seen times no longer depend on device clocks.
  [Insert transforms](guides/insert-transforms.md#server-time-stamp-servertime).
  The presence example in [Named queries](guides/named-queries.md) now uses it.
- **Fixed: an upsert of a key that had left the write buffer** (sealed to a hot or cold segment, or any key of a table
  with a `unique` column) **failed with `TRANSFORM_DERIVED_READONLY` on a table with a derived or identity column** (BL-994).
- **Market-data guide: declared `Decimal(p,s)` for quote prices.** The worked `quotes` schema (and the P40 conformance fixture) now declare `bid` / `ask` as `"type": "Decimal"` with `"precision": 18` and `"scale": 2` — the wire form, not a type string `"Decimal(18,2)"`. The named-queries guide's equity-quote example matches. Both are required: the undeclared `Decimal` is refused (S13, above); see [schema](guides/schema.md).

## 0.3.0 — 2026-10-10

Server `0.3.0`, `@aouda/client` `0.3.0`, `Aouda.Client` `0.3.0`.

- ⚠️ **Replication is not supported in this release (BL-839).** A replica cannot catch up after a disconnect: frames the
  primary writes while it is away are never sent to it. Run single-node. See [Replication](guides/replication.md).
- **Every refusal is answered as one (BL-921, BL-881).** A capacity refusal on any endpoint is `503` with `Retry-After`
  (`MEMORY_BUDGET_EXCEEDED`, or `WAL_CAPACITY_EXCEEDED` for a full log) and a write conflict is `409 WRITE_CONFLICT` — some
  endpoints answered `400`, `409` or `500`. A DELETE or UPDATE whose matched rows other writers keep changing gives up after 16
  attempts with nothing applied (`409 WRITE_CONFLICT`; retry); overlapping DELETEs and UPDATEs now commit as if one ran after
  the other, so a DELETE whose row a concurrent upsert moved out of its `WHERE` leaves that row. See
  [HTTP API — error codes](reference/http-api/error-codes.md#error-codes).
- **A query over the result ceiling is `400 RESULT_TOO_LARGE`, with no `Retry-After`.** It was a `503` that a retry could never
  pass. Narrow or page the query, or raise `Aouda:Query:MaxResultRows`.
- **Token refresh (BL-841, BL-850).** A refresh refused for capacity is `503` + `Retry-After` and leaves the refresh token
  live — retry with the same token (it was a `500` that spent the token and signed the user out). Two refreshes with one token
  at once: exactly one succeeds, the other revokes the token family — refresh a shared session from one place. Sign-in, sign-up
  and password changes wait for their hash's memory and answer `503` + `Retry-After` when they cannot get it. See
  [Auth setup](auth/setup.md).
- **Bulk load (BL-831, BL-928, BL-924).** A column-batch `:append` is refused `503` before it decodes when memory is short (the
  session stays open; resume from the cursor). A `:commit` whose merge runs out of memory is `503`, never a `500` or a
  misaligned segment. `mqWaitMs` no longer waits on a query that is behind only because its upstream is being rebuilt. A key
  bulk loaded after its delete survives a crash. See [Bulk load](guides/bulk-load.md).
- **Materialized queries (BL-917, BL-882, BL-884, BL-927, BL-935).** A query over another query's result is stale when that
  upstream is dropped or its routing failed. A rebuild refused by a full WAL is behind and requeued, never `Error`, and a create
  whose first build is refused succeeds with the query behind. A rebuild no longer loses rows to a cold coalesce running under
  it, and a coalescing-window change is durable and safe to run concurrently. See [Materialized queries](guides/materialized.md).
- **Crash recovery (BL-823, BL-891, BL-837, BL-923).** On `Recent` / `BestEffort` tables a delete, update or upsert is replayed
  onto exactly the copies it matched; a deleted row stays deleted in every tier; buffered graph edges and vectors, and a
  branch's edges and vectors, survive a crash. ⚠️ **Clean cut:** the WAL's delete, merge, edge-insert and vector-insert frames
  are a new format, and a log holding an older build's such frames past its checkpoint (a crash with them unflushed) is refused at
  open — open it once with the build that wrote it and close it cleanly, or restore from a backup. A cleanly closed database is
  unaffected. See [Storage — troubleshooting](guides/storage.md#214-troubleshooting-by-symptom).
- ⚠️ **Backups are format 3 and restore the whole catalog (BL-840).** Keys, partitioning, cluster order, nullability and table
  and database policy survive a restore (a restored `Strict` table accepted duplicate keys). A backup taken by an older build
  is refused before the target is touched, naming the version found and 3: restore it with the build that took it. See
  [Backup](guides/backup.md).
- **The WAL's cap follows the disk and the workload, and its ladder is logged (BL-787).** `MaxWalBytes` is recomputed after
  reclaims as the larger of a tenth of the space the WAL can use and twice its largest working set, at most half that space;
  each `T25` / `T26` / `T27` crossing is one `[WAL]` log line. The memory broker also keeps the GC's committed bytes under
  0.90 × the heap limit (BL-914). See [Sizing](guides/sizing.md).
- **Files read at open are written whole (BL-933, BL-935).** A clean close can no longer leave `wal/slots.json`, or a
  materialized query's `definition.json`, empty and the database unopenable.

- **Time windows over bulk-loaded history read only the rows they can hold (ADR 0061).** A bulk load writes each series'
  rows together, so a time window used to decode the time column of every row group. Segments now record each series'
  time every 64 rows, and a filter that bounds the time column (`DateTime >= a AND DateTime < b`) reads only those
  granules — hot and cold alike. Same answers; a two-hour window over 1 M trades ~2.3 → ~1.4 ms. See
  [Bulk load](guides/bulk-load.md).
- **A join onto a table you may read only part of is answered with that part (BL-818).** Your row- and partition-level
  security for every joined table is applied on that join's side — exactly as on a direct read of the table — instead of the
  join being refused with `403`. A join can also carry its own filter on the joined table, `joins[i].where` (`joinWhere()` in
  both SDKs). Its values are read with the joined table's culture, and in a named-query definition its columns must be the
  joined table's — a definition naming a base-table column there is refused when it is applied. See
  [HTTP API — Join Clause](reference/http-api.md).
- **A named query's `selectExpr` names its columns exactly as the table does (BL-799).** A definition whose expression names
  `price` for a column `Price` is refused when it is applied; one stored before answers `400 COLUMN_NOT_FOUND`, as `/query`
  does, instead of `500`.
- **The latest (or first) row per key over HTTP (BL-801).** `/query` takes `perKey: { keys, orderBy, latest }` —
  `LatestPerKey` / `FirstPerKey`, routed to a materialized query of the same shape when one answers it. `latestPerKey()` /
  `firstPerKey()` in both SDKs.
- **Named queries carry `aggregates`, `groupBy` and `perKey` (BL-796).** A definition with them answers its keys and
  aggregates, as `/query` does, and is applied under `/query`'s rules (a shape `/query` would refuse fails `schema/apply`).
  Before, the keys were silently dropped and the named query answered plain rows.
- ⚠️ **`Aouda.Client`: `ClientColumnarResult.Data` holds the public values on both wires (BL-798).** A JSON answer's cells
  were `JsonElement`s and a frame answer's `long` / `DateTime` / `Guid` / `decimal`; now both are the values.
- ⚠️ **A computed column's `colRef` is case-sensitive (BL-799)**, as `where` and `select` are: a mis-cased name is `400
  COLUMN_NOT_FOUND`. It used to read the column in the default answer and `null` with `format=rows`.
- **`reference/timestamp.md` corrected (BL-808).** It said `Timestamp` is stored as Unix milliseconds with a per-column unit;
  it is, and always was, .NET UTC ticks, as the HTTP reference says.
- **Cold pages are checked again in the background (BL-815).** A scrubber re-reads every cold page and checks its CRC: 15
  minutes after open, then daily, under 64 MiB/s. A page corrupted on disk after it was first read is reported in the log and
  fails its reads with a corruption error instead of being returned as wrong values. See [Storage](guides/storage.md#213-operations-and-observability).
- **`AVG` without `groupBy` is answered from the segments' statistics (BL-807).** The same answer as before, without reading
  every row of the column.
- **A schema change's validation reads the table as one snapshot (BL-819).** Adding a primary key or a `NOT NULL`, or narrowing
  a column's type, checks the existing rows through the same read path as queries. A write landing during the check could
  before make it refuse a key that was unique ("duplicate primary-key value"); it no longer can.
- ⚠️ **The column `encoder` option is gone (BL-768).** It named an encoder preference that has changed nothing since columns
  choose an encoding per vector. `PATCH …/columns/{c}` no longer takes it (a request carrying only `encoder` is a `400`),
  column details no longer report it, and a schema file that still carries it applies with the key ignored. `@aouda/client`
  drops it from its types.
- **Removed: `stats.distinctServedFromPartitionMetadata`** on query responses, which no server has set since the
  partition-directory `DISTINCT` was retired; and the `.NET`-only `PartitionOptions.LateArrivalPolicy` /
  `LateArrivalThreshold` (BL-762), which did nothing — a late row is flushed like any other. The metrics endpoint's
  `timeSeries` object keeps only `manifestsRead`, and `partitioning` loses the `autoModePartitions` counter that was always 0.
- ⚠️ **Partition directory names are sanitised the same way on every platform.** A partition-key value containing `:` `*` `?`
  `"` `<` `>` `|` `\` or a control character became a directory of that name on Linux and an underscore on Windows; the Windows
  rule now applies everywhere. A **Linux** data directory written by an earlier build with such a character in a partition key is
  not migrated: a partition-scoped read would miss those rows. Re-load such a table after upgrading.
- **The embedded API refuses a string with an unpaired UTF-16 surrogate (BL-772)**, as HTTP's JSON parsing already did:
  `InsertRowsAsync`, `UpsertRowsAsync`, `UpdateRowsAsync` and `BulkLoadAsync` throw `ArgumentException` naming the row and column.
  Such a string has no UTF-8 form; it was stored as U+FFFD and could make a page's bounds skip a matching row. A valid surrogate
  pair (an emoji) is unaffected.
- **Rows are no longer lost or hidden after a restart beside coalesced, bulk-loaded or vector segments (BL-849).** In those
  layouts the write buffer's row ids could restart at the wrong number: rows inserted after a restart were not returned until they
  flushed, and rows still only in the write-ahead log could be lost in a crash (beside a bulk-loaded segment, or after a vector
  flush ran ahead of the table's own). Fixed; a branch's own inserts after its parent's coalesce are read as well.
- **An UPDATE racing a read no longer shows the old row beside the new one**, when the updated cold segment left memory between
  the read's two steps.
- **A range query no longer misses rows of a hot segment after a column was made derived (BL-770)**: the segment's statistics
  kept the old values.
- **The latest (or first) row per key, read without a materialized query, no longer sorts the table (BL-806).** `perKey` (and
  `LatestPerKey` / `FirstPerKey` in the SDKs) keeps one row per key as it scans: TSBS's `lastpoint` over 1 M rows went from
  3.2 s and 1.4 GB of allocation a query to ~36 ms. Same answers. A materialized query is still the way to keep it current for
  subscribers.
- **String filters (`=`, `IN`, `LIKE`, ranges) and string `groupBy` keys read cold pages without building a string per row.**
  A contains-`LIKE` over a ClickBench column went from ~120 ms to ~19 ms. Same answers.
- **An exported schema document uses LF line endings on every platform**, so the same schema exports as the same bytes on Linux
  and Windows.
- ⚠️ **Joins need a grant on every joined table, a 0.2.x data directory is refused at open, and a clean restore keeps hot
  rows (ColumnarRead architecture review).** A join — ad hoc, `…/query/count` or in a named query — needs the base table's
  grant on every joined table (it read them with no grant check before); the caller's row- and partition-level security on
  a joined table is applied on the join's side (BL-818, above). The catalog format is 6 (5 until the WorkloadCore release review,
  RR-A2-4): a directory of any other catalog format fails at open with `CatalogFormatException` naming the version found and
  version 6 (a 0.2.x directory's cold segments used to read as zero rows), a 0.2.x backup is refused at restore (backup format
  3, BL-840), and a primary and its replicas must run the same build. A clean restore now
  catalogues `.hot` segments, whose rows it lost. `DISTINCT` over partition-key columns is a scan, so deleted or truncated
  partitions no longer appear (the directory-residue and 10,000-tuple refusals are gone, and the
  `stats.distinctServedFromPartitionMetadata` flag is removed, above). `Retry-After` is readable from a browser. The TypeScript `count()` posts `/query/count`
  instead of downloading every row, and both SDKs' counts drop aggregates and GROUP BY. Docs corrected beside it: the
  frame response's JSON fallbacks and its connection abort after the headers, the `Decimal` frame kind, row views in both
  SDKs, and the `Timestamp` unit (ticks, not milliseconds; BL-808, above). See [HTTP API](reference/http-api/databases-and-queries.md#post-apidatabasesdbquery),
  Authorization and [Storage](guides/storage.md#27-core-concepts-and-mental-model).
- **Fixed: wrong answers in routed reads and cold point reads (ColumnarRead group-6 review).** A read of
  a table answered from one of its materialized queries could disagree with the table: after a
  `TRUNCATE`, a column dropped (and added back) or renamed, or a new column default (the result kept the
  old rows; it is now marked stale and rebuilt); for a `SUM` whose group lost its last non-null value
  (0 instead of null); for a string `MIN` / `MAX` (culture order instead of code point); for a
  latest-per-key winner whose order value an update set to null; for a filter on a `Float32` or
  `UInt64` column; and a routed `LatestPerKey` page came back in the result's order rather than key
  order. Separately, a primary-key read of a cold segment holding an updated key twice (the old copy
  deleted) could return no row. See
  [Materialized queries](guides/materialized.md#routing-a-read-to-a-maintained-result).
- **Reads no longer copy the write buffer (ColumnarRead S19).** A read that reached unflushed rows
  flattened all of them into fresh arrays every time; it now reads the buffer where it is. Under a
  steady 50,000 rows/s insert load, a `COUNT` / `SUM` over the table went from 4.4 to 1.5 ms at the
  median, and the inserts' acknowledgement while reads run from 107 to 39 ms. Answers are unchanged.
- ⚠️ **A materialized query answers for its table only while it is current; a stale one no longer
  does (ColumnarRead S18).** A question a materialized query already holds the answer to — rows,
  columns, aggregates, GROUP BY (rolled up from finer time buckets), `COUNT(*)`, `DISTINCT` — is read
  from its result table on every read path and over HTTP (`POST …/query`, `…/query/count`), but only
  when the result is `Ready`, not stale, has nothing queued and has incorporated every write the read
  can see; otherwise the table answers. Before, only the embedded `ToResultAsync` routed, and a stale
  result (a `skip` or `deferred` load, a dropped update) answered for its table without the rows it
  was missing. A routed answer is the table's answer, and says so in `stats.routedTo`. See
  [Materialized queries](guides/materialized.md#routing-a-read-to-a-maintained-result).
- **The latest (or first) row per key, as a question (BL-450, ColumnarRead S18).**
  `TableQuery.LatestPerKey(orderBy, keys…)` / `FirstPerKey(…)` in the embedded API, read from a
  matching materialized query when one is current. Over HTTP and in both SDKs too (BL-801, above). See
  [Query](guides/query.md).
- **Point reads read what they return (ColumnarRead S17).** A filter that pins every series column
  (`Ticker = 'X' AND Source = 'Y'`) reads only that series' rows from each segment's run directory, and
  a primary-key read of a cold segment only the rows the key map located. Also fixed: a keyed read
  could come back empty for a key updated while it ran. See
  [Primary-key indexing](guides/pk-indexing.md).
- **Query results as column-batch frames, and aggregates and GROUP BY over HTTP (ColumnarRead S16).**
  `POST …/query` and a named query's execute answer with column-batch frames when `Accept` lists
  `application/vnd.aouda.column-batch`, with the rest of the envelope in `X-Aouda-*` headers (exposed
  to browsers by CORS); both SDKs ask for them and fall back to JSON. The query message gains
  `aggregates` (`count`, `sum`, `min`, `max`, `avg`, `countDistinct`) and `groupBy` (columns and
  `Timestamp` buckets); `limit`, including its default of 1,000, applies to the groups. The C#
  `RemoteTableQuery` gains `GroupBy`, `Sum`, `Avg`, `CountDistinct` … and `AggregateAsync()`, and the
  TypeScript `sum()` / `min()` / `max()` / `groupBy()` now send them (the server ignored what they sent
  before, and returned plain rows). JSON responses are written from the columns and streamed, with
  the same bytes; a `NaN` or infinite `Double` cell is now a `500 INTERNAL_ERROR` naming the column,
  before anything is sent. In `Aouda.Client`, `ClientColumnarResult.GetColumn<T>()` no longer returns
  `default` for every cell of a JSON answer, and `ToDataTable()` no longer throws on one. See
  [HTTP API](reference/http-api/databases-and-queries.md#aggregates-and-group-by).
- **Total matches counted by the read itself (ColumnarRead S15).** A named query with `count: true`
  counts `totalMatches` in the same read, over the same snapshot as its page; it ran a separate count
  that could disagree with the page under concurrent writes. In the embedded API,
  `TableQuery.WithTotalMatches()`, and `ToListAsync` rows are views over the result's columns rather
  than dictionaries (the members are unchanged).
- **A table query reads a vector column as null (ColumnarRead S14).** A `select`, `orderBy`,
  `distinct` or `count` naming one failed, and so did a DELETE or UPDATE on a table with a non-nullable
  vector column. Vectors are read by the nearest-neighbour operators. See
  [Graph and vector](guides/graph-vector.md).
- **A table's `memoryFilter` now orders demotion on a server (ColumnarRead S14).** It only ever took
  effect in the engine's tests. See [Hot/cold](guides/hot-cold.md).
- ⚠️ **Removed from the embedded .NET API (ColumnarRead S14, S16), unused:** `TableQuery.WhereJoined`,
  `GroupByJoined`, `SelectAll`, `ToJsonAsync`, `ToColumnarJsonAsync`, `ColumnarQueryResult.ToJson()`,
  `EngineInsertResult.FromRowCount` and `HotColdInspector`; `GroupAggregateAsync` on a join is refused.
  The adaptive bloom path is gone: `bloomFilterBytes` in the memory report and
  `bloom_filters.adaptiveBytes` in metrics read 0.
- **`/api/admin/metrics`: five always-zero counters removed, and the deleted scans' counters read 0
  (ColumnarRead S01, S14).** Gone: the `simd` subsystem, `query.fusedAggregateOps`,
  `storage.pageCache.entries`, `io.totalMs`, `timeSeries.segmentSummaryCount`. The `query` subsystem
  lists the read counters; `decodedValues`, `segmentsPrunedByPartitionKey` and `hotSegmentHits` /
  `hotSegmentMisses` move, while `rowsScanned`, `hotScanRows`, `coldScanRows`, `parallelScans`,
  `vectorizedOps` and the page-pruning counters stay at 0. See [Query](guides/query.md).
- **The page cache is on in every resource mode (ColumnarRead S13).** It was off in `Constrained`, the
  mode every database starts in; `Aouda:Memory:PageCacheEnabled = false` turns it off. Large scans
  run on several workers within the query's CPU grant, and a GROUP BY's, top-K's or `DISTINCT`'s
  growing state is charged to the query's budget as it grows. See
  [Server configuration](guides/server-configuration.md) and [Sizing](guides/sizing.md).
- ⚠️ **`SUM` over no value is `null` (BL-757, ColumnarRead S12)** — a filter that matched nothing, or a
  column null in every matching row, on every path; it answered `0` whenever a segment was read. Also:
  `MIN` / `MAX` of a `String` (code-point order) or `Bool` column answer the value instead of `null`;
  `SUM` of a `String`, `Bool`, `Guid`, `Timestamp` or `Date` column is refused; `DISTINCT` keeps a null
  apart from `0` / `false` / `""`; an `orderBy` without a `limit` puts nulls last ascending (a columnar
  answer put them first) and orders strings by code point. GROUP BY in the embedded API:
  `TableQuery.GroupBy(…)` with `GroupAggregateAsync()`; `AggregateAsync()` refuses a grouped query. See
  [Query](guides/query.md).
- **Every read runs on one scan that skips what its statistics rule out (ColumnarRead S11–S14).** Rows,
  columns, `COUNT(*)`, aggregates, GROUP BY, `ORDER BY … LIMIT`, `DISTINCT`, joins' sides and DELETE /
  UPDATE matching read through one pipeline that classifies each 8,192-row row group from its
  statistics and decodes only what a selected row needs. On 1 M cold trades, a full-table aggregate
  went from 74.1 ms to 0.72 ms. See [Query](guides/query.md).
- **Reads, writes and background reorganisation no longer see rows twice, miss them or bring deleted
  ones back (ColumnarRead S02–S17).** Dozens of windows during flushes, coalesces, promotions and
  demotions are closed, each with a test, among them: rows returned two or more times after maintenance
  (BL-751); an UPDATE or upsert that could durably lose its row; a DELETE that could durably delete a
  row inserted again under the same key; a `Strict` table accepting a duplicate unsigned key; nulls read
  as `0` after a promotion; a `Dedicated` partitioned table's partition-key column read as empty.
- **String ranges and null ordering (BL-750, BL-755, ColumnarRead S02).** `gt` / `gte` / `lt` / `lte`
  on a `String` column compare by code point (the server refused a string value; in process they
  matched nothing), and a null sort key sorts last ascending and first descending with a `limit` (it
  sorted as `0`). Also fixed: `COUNT(*)` of a table whose first column is a `Timestamp` (`0`), `MIN` /
  `MAX` of a `Timestamp` or `Date` (`null`), `OR` filters that skipped matching cold pages, and
  (BL-745) a query that met a corrupt page and truncated the column file: it now fails with
  `ColumnPageCorruptException` and leaves the file alone. See [HTTP API](reference/http-api.md).
- **Hot segments carry the same statistics footer, and a hot segment file from an earlier build is
  not read (ColumnarRead S10).** A `.hot` file (now version 2) stores, per 8,192-row slice of every
  column, the statistics a cold page records, plus the segment's sort-key index, series ranges and
  key range, so a restart no longer loses them. A version-1 `.hot` file is refused by name and its
  segment is rebuilt from its cold copy where one exists — as with S08 / S09, export with the earlier
  build and reload. Merging small hot segments now keeps rows in the table's cluster order.
- **A column whose type was widened is skipped by its page statistics again (ColumnarRead S10).**
  Pages written before an order-preserving type change (a wider integer, integer → `Double`,
  `Float32` → `Double`, `Date` → `Timestamp`) prune by their min / max converted to the new type,
  instead of being read in full. A change to `String` still reads every page.
- **Cold segments carry a statistics footer (ColumnarRead S09).** Every cold page records, besides
  min / max and its null count, whether it is constant, sorted or all-null, its run count, first and
  last value, an exact sum for integer and decimal columns, and up to 16 distinct values; every
  segment's `segment.manifest` (v4) holds those for each page, the first and last sort-key value of
  each 8,192-row group, and the row range of each series. Together they stay under 2 % of the
  segment's bytes. The deletion mask (`_deleted.pages`) records its deleted count. Nothing answers
  a query from them yet; later read-path work does. Footers, page headers and deletion masks written
  by an earlier build are refused by name: export with that build and reload.
- ⚠️ **Cold pages are layout v2, and a 0.2.x data directory does not open (ColumnarRead S08).** Every
  cold column is cut into 8,192-row pages, encoded in 2,048-row vectors that each decode on their own
  (frame-of-reference and delta bit-packing, run-length, constants; ALP for doubles; a sorted
  dictionary or plain UTF-8 for strings). Page min / max no longer count nulls, so more pages are
  skipped. Pages written by 0.2.x are refused by name ("a layout-v1 codec"): export with a 0.2.x
  build and reload. A column's `encoder` option no longer changes the encoding, and is removed (BL-768, above). Edge
  tables no longer write `csc_*.col` mirror files (nothing read them; `StoreCsc` still enables
  bidirectional `ShortestPath`). See [Sizing](guides/sizing.md).
- ⚠️ **Delta segments are removed (ColumnarRead S07).** Late-arriving rows are flushed inline with
  on-time rows (`LateArrivalPolicy` is removed, BL-762, above), and nothing writes
  or reads a table's `data/_delta/`. **Rows an older build left under `data/_delta/` are no longer
  read.** `AoudaEngine.SealOrphanedDeltaSegmentsAsync` is removed: a pre-0.1.5 database that still
  needs it (BL-146) must run it before upgrading.
  See [Time-series](guides/time-series.md) and [Partitioning](guides/partitioning.md).
- **A partition key's promotion to a dedicated directory no longer moves its earlier rows (ColumnarRead
  S07).** They stay in the shared bucket and are still read. See
  [Partitioning](guides/partitioning.md).
- **A read is one view (ColumnarRead S07).** A read's segments, deletion masks and unflushed rows are
  fixed at one instant: a concurrent MERGE, UPDATE, flush or coalesce is no longer seen half or
  twice. A read takes its segments from the catalog and never lists a directory; a catalog change is
  visible only once it is durable; and a read that cannot resolve a segment its catalog names fails
  instead of returning short. A restored database's catalog is the backup's own catalog image (BL-840, above);
  the open no longer rebuilds one from `catalog.chk`. See [Query](guides/query.md) and [Backup](guides/backup.md).

## 0.2.0 — 2026-09-30

**.NET 10, `Decimal(p,s)` columns, and writes that travel and land as columns.** Server **0.2.0**, `Aouda.Client` **0.2.0**, `@aouda/client` **0.2.0**, Studio **0.0.26** (pin stays **0.1.25** until Studio moves). See [Compatibility](clients/compatibility.md).

- ⚠️ **Aouda runs on .NET 10 (BL-739).** The server ships framework-dependent, so the **.NET 10
  ASP.NET Core runtime** must be on the machine *before* you upgrade. 0.1.40 and earlier ran on
  .NET 8, and a machine that has only that fails in the .NET host loader, before any Aouda code
  runs and with no Aouda error message. The install scripts check for it, the container image
  carries it (`aspnet:10.0-alpine`), and `aouda doctor` reports the version. See
  [Linux](deployment/linux.md#if-net-10-is-missing) and
  [Windows](deployment/windows.md#if-net-10-is-missing).
- ⚠️ **The .NET packages target `net10.0` (BL-739)** — `Aouda.Client`, `Aouda.Abstractions`,
  `Aouda.Embedded`, `Aouda.Testing` and the `Aouda.Cli` tool. A `net8.0` application cannot restore
  0.2.0: it stays on 0.1.40 until it retargets. .NET 8 leaves support on 2026-11-10.
- ⚠️ **`@aouda/client` 0.2.0 belongs with server 0.2.0.** It sends decimal and fractional columns in
  the frame's new `ScaledDecimal` kind, which a 0.1.40 server refuses with a `400` on a bulk-load
  append. `@aouda/client` 0.1.25 keeps working against 0.2.0. See
  [Compatibility](clients/compatibility.md).
- **`stalenessMs` on a materialized query's status (ColumnarMerge S01).** How old the oldest change
  the result does not yet reflect is, in milliseconds. For "how fresh is this query", read it and
  not `currentLag`, which under a steady insert stream grows for as long as the stream runs. See
  [HTTP API](reference/http-api.md).
- **`maxCoalesceMs`, a freshness knob for `Async` queries (ColumnarMerge S10).** A query's batches
  may wait up to that many milliseconds to be applied together: one write per changed group
  instead of one per commit. `0`–`60000`, default `0`; set in `aouda.schema.json`. See
  [Materialized queries](guides/materialized.md).
- **An insert maintains its aggregates and latest / first per key queries in its own commit
  (ColumnarMerge S11).** Cascades, and queries with a `maxCoalesceMs` window, still follow
  asynchronously.
- ⚠️ **A null is no longer compared or aggregated as `0` (BL-729, BL-734, BL-735).** `x < 5`,
  `x != 5` and `NOT (x = 5)` do not match a null, and `Min`, `Max` and `Count(column)` skip a
  column's nulls, as SQL does. A query that relied on the old answers returns different rows.
  See [HTTP API](reference/http-api.md) and [Query](guides/query.md).
- **Inserts can be sent as a column-batch frame (ColumnarCore S06).** `POST …/tables/{name}/rows`
  also takes one `application/vnd.aouda.column-batch` frame — the binary layout bulk-load `:append`
  already reads — and says so with `Accept-Post` on its responses and `insertColumnBatch` in
  `GET /admin/capabilities`. A frame inserts exactly what the same rows as JSON would. `Aouda.Client`
  and `@aouda/client` send frames once a server has advertised them, and JSON to an older server.
  Two visible differences for JSON callers: a body that is not valid JSON is now
  `400 INVALID_REQUEST`, and an empty body is `400 MISSING_DATABASE`. See
  [HTTP API insert](reference/http-api/data-mutation.md#post-apidatabasesdbtablesnamerows) (revision 2.8).
- **After a `415`, both SDKs stay on JSON for five minutes (BL-716).** A later response advertising
  frames no longer flips them back at once, so a mixed fleet behind one address stops costing an
  upload per flip. A string cell that is not valid UTF-8, or a non-finite `Double` in a frame, is
  now a `400` on every path.
- **`Decimal(p,s)` columns (ColumnarCore S13).** `"type": "Decimal", "precision": 18, "scale": 2`
  stores the column as a scaled 64-bit integer instead of a 16-byte decimal per cell. Values in and
  out carry exactly the declared scale (`10.50`); a value with more places, or too many integer
  digits, is a `400` naming the column. Frames gain a `ScaledDecimal` kind. ⚠️ **An older build
  cannot read a table with a `Decimal(p,s)` column** — upgrade a primary and its replicas together.
  Tables without one are untouched. See [Data types](reference/http-api.md#data-types).
- **An `Auto` bulk load's queries are written in its own commit (ColumnarCore S12)** when every query
  over the table is an aggregate or a latest / first per key. They used to be folded by the table's deferred pass after the commit,
  so the handle came back `pending`. Now `:commit` returns with `mqRebuildStatus: "completed"` and a
  publish backlog of 0 — and takes correspondingly longer. The pass still runs after the commit if
  the fold is refused memory, spills, or the table's queries change during the load. See
  [Bulk load](guides/bulk-load.md).
- **The deferred pass and a load's own fold are charged to the memory governor (BL-690).** A refusal
  halves the pass's later waves (down to a sixteenth) instead of going unseen; a fold that is given
  up releases its memory at once. See [Deferred loads](guides/materialized.md#deferred-loads).
- **Concurrent commits share one durable WAL write (ColumnarCore S07).** A commit is now one write
  and one flush, and commits arriving while one is on disk share the next. The log's frames are
  unchanged, so older logs replay as before.
- **An insert flush writes one segment (ColumnarCore S08).** A table on a high-cardinality `Auto`
  partition key used to flush one small segment per bucket its rows touched; it now writes one, as
  bulk loads already do. Reads return the same rows. A one-series read of such a table opens only
  the hot segments that can hold the series (BL-714).
- **The replay buffer keeps a table's changes only once something listens (ColumnarCore S09).** Writes
  made before a subscription watched the table are not retained, so a `resume_from` from before
  them gets the snapshot rather than an empty replay.
  The events a subscriber receives are unchanged. See [Real-time](guides/real-time.md).
- **A maintained `sum` in an in-commit update event carries the column's type (ColumnarCore S10)** —
  `Int64` for an integer column, as the insert event already did; the JSON is the same (`12`). A
  `sum` of a `Double` column now reads `3` where it read `3.0`.
- **Deletion masks have one layout (ColumnarCore S12, BL-725, BL-726).** A merge appends to a
  segment's mask instead of rewriting it. The version-1 layout is not read — a clean cut, pre-1.0 —
  and a mask that exists but cannot be read now fails the read instead of resurrecting the rows it
  deleted.
- **Materialized-query maintenance follows the server's CPU budget (ColumnarCore S15).** The deferred
  pass's workers come from `Aouda:Cpu:ConfiguredCores` or the probed quota, not the machine's core
  count. See [Sizing](guides/sizing.md#sizing-cpu).

## 0.1.40 — 2026-09-27

**Deferred bulk loads, column-batch bulk ingest, and admin MFA factor management.** Server **0.1.40**, `Aouda.Client` **0.1.40**, `@aouda/client` **0.1.25** (unchanged — the TypeScript side of deferred loads and column-batch appends ships in **0.2.0**), Studio **0.0.26** (pin stays **0.1.25**). This section and its matrix row were written on 2026-09-30, with the 0.2.0 train; the guides were updated when the work landed. See [Compatibility](clients/compatibility.md).

- **Operators can list and delete a user's MFA factors (BL-682).**
  `GET …/auth/admin/users/{id}/mfa/factors` returns the masked factor list, including an empty
  list. `DELETE …/mfa/factors/{factorId}` removes that factor and its challenges. Admin enroll
  still returns 409 while a phone factor exists and still does not change the number; replace a
  number by deleting on the admin route, then enrolling again.
- **Deferred bulk loads (BatchFirst S08 / S09).** `postLoadMqBehavior: "deferred"` writes only the
  table; the table's deferred pass folds the load into its materialized queries once bulk ingest
  into the table has been quiet for 2 s, or after 60 s at most. `pendingDeferredJobs` on a query's
  status counts the loads it still owes. See [Bulk load](guides/bulk-load.md) and
  [Deferred loads](guides/materialized.md#deferred-loads).
- **Bulk loads can be sent as column-batch frames (IngestAtSpeed S09).** `:begin` lists
  `"column-batch"` in `acceptedAppendFormats`, and `:append` then takes one
  `application/vnd.aouda.column-batch` frame per batch. NDJSON works as before. See
  [HTTP API](reference/http-api.md).
- **A default bulk load allocates auto-increment ids (IngestAtSpeed S02).** See
  [Bulk load](guides/bulk-load.md).
- **`GET /api/server/memory` gains `runtime` (IngestAtSpeed S01)**, the process's own counters. See
  [HTTP API](reference/http-api.md).

## 0.1.39 — 2026-09-24

**Materialized-query publishes that drain under a sustained bulk load.** Server **0.1.39**, `Aouda.Client` **0.1.39**, `@aouda/client` **0.1.25** (unchanged), Studio **0.0.26** (pin stays **0.1.25**). This section and its matrix row were written on 2026-09-30, with the 0.2.0 train. See [Compatibility](clients/compatibility.md).

- **Publishes drain during a sustained bulk load again (BL-661 / BL-662 / BL-663 / BL-664).** A
  publish into a query that already has rows uses the result table's primary-key index wherever it
  is authoritative, so it costs roughly what the job touched, whatever the result's size —
  including a result table the server has demoted to cold storage. See
  [Bulk load](guides/bulk-load.md).
- **A primary-key read through the query path skips the segments that cannot hold the key
  (BL-647).** See [Primary-key indexing](guides/pk-indexing.md).
- **The server image runs as `$APP_UID`, uid/gid 1654 (BL-660).** See
  [Docker](deployment/docker.md).

## 0.1.38 — 2026-09-24

**An installable server, and materialized queries that say when they are behind.** Server **0.1.38**, `Aouda.Client` **0.1.38**, `@aouda/client` **0.1.25** (unchanged — this train removes a field the TypeScript client never declared), Studio **0.0.26** (pin stays **0.1.25**). See [Compatibility](clients/compatibility.md).

- **Deployment has real pages now, and they describe what is actually shipped (BL-629).**
  New [Linux (systemd)](deployment/linux.md), [Windows Service](deployment/windows.md) and
  [Docker](deployment/docker.md) guides; [Deployment](deployment/index.md) becomes a router to them;
  `getting-started` §16 is rewritten against what exists rather than what was planned.
  - ⚠️ **Several things these pages used to say were not true.** The deployment index named six
    hosting modes and had a page for one, in a table whose Windows row had three cells and two
    columns. The Windows and systemd examples used **`--contentRoot`**, which is an ASP.NET Core
    switch that does **not** set Aouda's data directory — a server started that way stores its
    databases wherever the process was launched from. The container examples named
    `image: aouda/server`, which was never published under that name; the real image is
    `ghcr.io/aoudadb/aouda-server`, and it is **private**. `Aouda.Setup` was described as
    "zero-dependency … self-contained"; it is neither, and its unit file is not the one
    `aouda service install` writes.
  - **Every install instruction now says where the artefact comes from and that it needs a token.**
    Aouda's artefacts are private: no public download, no `curl | sh`, no anonymous `docker pull`.
    A page that shows a command the reader cannot run is worse than a missing page, because they
    spend their time before they find out.
  - **The .NET 8 prerequisite is stated on every page, with the error you get without it.** Aouda
    ships framework-dependent, so a missing runtime fails in the .NET host loader *before any Aouda
    code runs* — there is no Aouda error message, and there cannot be.
  - **The memory limit is explained as what it actually is.** `MemoryMax` / `docker -m` is not only
    a cap: it creates the cgroup boundary that decides whether Aouda sizes its budget from a grant
    it was given (70 %) or a host it merely measured (40 %). Both figures, and the 2026-09-11
    incident that produced them, are now on the page.
  - **`aouda service install` replaces hand-written unit files**, and the Linux page shows the unit
    it generates — `Type=notify` so `systemctl start` waits for WAL recovery, with no start timeout
    so a long recovery is not killed and restarted from the beginning; a stop timeout covering the
    server's shutdown budget; `LimitNOFILE` because Aouda stores a file per column; and a hardening
    block. The install creates the `aouda` service account and owns the data and log directories
    itself, and `--dry-run` prints every step.
  - ⚠️ **Upgrading an older install: re-run `aouda service install`.** A service registered by the
    old install scripts has no `start` on its command line, and the current binary rejects that —
    so an in-place binary swap leaves a service that will not start. Both deployment pages say how.
  - **`aouda status` and `aouda doctor`** find an installed service from its registration, and the
    exit codes are one table, on the [Linux page](deployment/linux.md#exit-codes). A systemd
    credential (`--admin-password-credential` with `--admin-email`) now creates the first admin on
    the server's first start.
  - ⚠️ **No password appears on a command line in any example.** `create-admin --password` has been
    removed — a command line is world-readable at `/proc/<pid>/cmdline` and is kept by shell
    history and audit logs, so a deprecation warning would arrive after the leak. Use
    `--password-file`, `--password-stdin`, or a systemd `LoadCredential=`.
  - **New:** [Defaults reference § Logging defaults](guides/defaults-reference.md#logging-defaults)
    (BL-633). **The default log level is `Warning`**, and the docs had never said so anywhere — so a
    reader holding a page that says a line exists, and not seeing it, had no way to learn that it
    was filtered out rather than absent.

- **A materialized query that is behind its source says so (BL-642).** `currentLag` is how long it has been behind, or `null` when it is not — including a caught-up query that has been idle. `state: Ready` means the result is readable, not that it is current. Read `isStale`, `staleReason`, and `currentLag`.
- **`workingSetTruncated` is gone (BL-583).** It had been hard-wired `false` and was already omitted from every response. Read `isStale` / `staleReason` instead. `@aouda/client` never declared the field.
- **A materialized query's state bound is read from its definition (BL-623).** A `latestPerKey` is no longer partitioned and spilled because a time-bucketed aggregate on the same table could not be bounded. A time-bucketed build can close groups its sort-prefix watermark has passed; unordered input costs re-opens, not wrong answers.
- **Spill still on disk is a number (BL-624).** `GET /api/server/metrics` carries `mqSpillOutstandingBytes`, `mqSpillCeilingBytes`, `mqSpillCeilingExceeded`, and `mqPublishBacklog`. Crossing the ceiling is reported. It does not fail the load.
- **An upsert accepts the same `Timestamp` and `Date` values an insert does (BL-643).** A boolean or a fractional number is refused, same as insert.
- **Written down for behaviour that already shipped.** How a C# property becomes a column type, including the enum rule (a C# enum binds to its underlying integral type — `Int32` unless the enum declares `: byte`). One WebSocket per client, and the `@aouda/client` **0.1.25** fix (BL-635) where each subscription opened its own socket. Named `upsert`, `409 DUPLICATE_PRIMARY_KEY`, and subscribe-replace were already in the 0.1.37 notes.

## 0.1.37 — 2026-09-22

**NULL survives hot-segment restart; Derive Connect's three answers; memory provenance.** Server **0.1.37**, `Aouda.Client` **0.1.37**, `@aouda/client` **0.1.23** (unchanged), Studio **0.0.26** (unchanged pin). See [Compatibility](clients/compatibility.md).

- **A restart no longer turns every nullable fixed-width `NULL` into the type default (BL-628).** Hot segments now persist validity. This is what locked Derive's lab out after heap exhaustion: `mk_srv_` keys have `user_id = NULL`, which read back as `Guid.Empty` and failed every validation. Segments sealed before 0.1.37 cannot be repaired in place (BL-630).
- **Named mutation `"op": "upsert"` (BL-637), `409 DUPLICATE_PRIMARY_KEY` on insert (BL-636), and a repeat `subscribe` replaces instead of refusing (BL-638).** The three answers Derive Connect needed for presence heartbeats and live room lists.
- **`GET /api/server/memory` reports `budgetDerivation` and `headroom` operands (BL-611, BL-622).** No thresholds moved.
- **Expired auth rows are actually deleted (BL-616).** The sweep worker was never started; `aouda start` also now gets Server GC like `Aouda.Server.dll` (BL-621).

## 0.1.36 — 2026-09-21

**A materialized-query build spills to one file.** Server **0.1.36**, `Aouda.Client` **0.1.36**, `@aouda/client` **0.1.23** (unchanged), Studio **0.0.26** (unchanged pin). See [Compatibility](clients/compatibility.md).

- **A materialized-query build no longer spends one file per partition eviction (BL-620).** A 15.3 M-row load left **173 434 files / 2 578 MB** under `materialized/` — 86 % of the database by size. A spill is now a byte range in one `<buildId>.mqspill` file, and pressure writes the whole working set in a single pass. How much is spilled is unchanged (BL-623). New counters: `MQ Spill Generations` and `MQ Spill Files Created`. A cancelled snapshot read reports cancellation rather than corruption.

## 0.1.35 — 2026-09-21

**NULL stays NULL on filtered and ordered reads; auth databases stay resident.** Server **0.1.35**, `Aouda.Client` **0.1.35**, `@aouda/client` **0.1.23** (unchanged), Studio **0.0.26** (unchanged pin). See [Compatibility](clients/compatibility.md).

- **A filtered read of a cold segment no longer turns a nullable `NULL` into the type's default (BL-613).** A `WHERE` against a demoted segment returned `Guid.Empty`, `0`, `false` or `0001-01-01` for every fixed-width type. The same rows without a filter were correct, and `String` was never affected. Nothing was lost on disk — re-read after upgrading returns `NULL`. This is what made Derive's lab return 401 on every service key after a reclaim: `_api_keys.user_id` is legitimately `NULL`, and a hash lookup read it as `Guid.Empty`.

- **`ORDER BY … LIMIT` no longer does the same thing (BL-615).** The ordered-with-limit fast path discarded validity even on a freshly flushed hot segment. Null sort order is unchanged (a null sort key still sorts as the CLR default).

- **Auth databases keep credential tables in memory (BL-614).** Nineteen of the twenty auth system tables had no residency policy, so an ordinary reclaim could demote `_users`, `_api_keys` and the rest. New auth databases pin them. `_audit_log` stays demotable. `Aouda:Memory:EnableEmergencyDemotion=true` no longer overrides those pins; a per-table `hotOnlyBackstop: DemoteAnyway` still does. **Databases created before this change are not migrated** — recreate them, or pin each table with `storageTemperature: HotOnly`. See [Sizing](guides/sizing.md).

## 0.1.34 — 2026-09-21

**Unused MQ build tables, log-level defaults that ship, no host-specific memory pin.** Server **0.1.34**, `Aouda.Client` **0.1.34**, `@aouda/client` **0.1.23** (unchanged), Studio **0.0.26** (unchanged pin). See [Compatibility](clients/compatibility.md).

- **A bulk load into a non-empty materialized-query result no longer creates a build table it will never write to (BL-609).** Maintenance applies through the ordinary write path. Measured: 2 064 create-and-drop pairs on one 15.3 M-row load became six.

- **Shipped binaries now run at `Warning` by default (BL-610).** `appsettings.json` never reached a Release publish, so every deployment sat at .NET's `Information` default — thousands of framework lines per second. An operator `Logging:LogLevel` still wins. `Aouda.Server.Startup` stays at `Information` (O(1) lifecycle / budget derivation).

- **No shipped configuration file pins an absolute memory budget (BL-612).** `MaxTotalRamBytes` is left unset so the host derives 70 % of a cgroup grant, or 40 % of total clamped by available memory.

## 0.1.33 — 2026-09-20

**P53 ingest admission, MQ-Amplification, crash reattach, and a large correctness train.** Server **0.1.33**, `Aouda.Client` **0.1.33**, `@aouda/client` **0.1.23** (unchanged), Studio **0.0.26** (unchanged pin). See [Compatibility](clients/compatibility.md).

- **A crash no longer rebuilds every materialized query (BL-311, BL-519, BL-495).** Restart reattaches to the result the log restored. A crash in the middle of ingest still rebuilds, deliberately. Databases written by earlier versions rebuild once, then attach on subsequent restarts.

- **Per-class memory admission is now enforced by default (BL-523).** A background rebuild can no longer consume an interactive query's share. Work that succeeds today can now be refused — a refusal names the class, what it holds, and its entitlement. `Aouda:Memory:PerClassAdmissionEnabled=false` restores process-ceiling-only admission. `Aouda:Memory:ClassBoundEnforced` is removed.

- **A `filter` materialized query over a source with no primary key now preserves duplicate rows (BL-515).** Two byte-identical source rows are two result rows. An update that moved a row out of the filter no longer leaves a phantom result row. Existing `_rowid` result tables migrate once at the next open.

- **A materialized query's result table is no longer pinned in RAM because of its query type (BL-586).** `aggregate`, `latestPerKey` and `firstPerKey` results were created `StorageTemperature = HotOnly` on the reasoning — written in the engine source — that they are *"small, frequent access"* and *"usually small"*. They are not bounded that way: an `aggregate` result holds one row per group and a `latestPerKey` one row per key, so both grow with the source's cardinality. A measured eight-query fan-out held **2 199 815 groups**, and per-minute candles over a few thousand instruments is an ordinary shape. **The default is now `Auto`**, the same default an ordinary table has.
  - ⚠️ **This was harmless until a pin became a charged reservation.** Since P53, a pinned table's bytes are subtracted from the ceiling the rest of the hot tier is admitted against, the table is skipped for demotion, and its cold segments are re-promoted. So an *undeclared* residency shrank the very tier ingest is paced against, on the tables producing the most hot bytes — and the drain-harder rung had nothing there it was allowed to reclaim.
  - **Residency is policy, not a property of the query type.** `storage.storageTemperature` on the query's schema entry (`Auto` | `HotOnly` | `ColdPreferred`) is how you choose — `ColdPreferred` for a result keyed by a time bucket, `HotOnly` plus a stated reservation for one keyed by identity, `Auto` plus `residency.memoryRowCap` for recent-hot-historical-cold.
  - 🔎 **The symptom an undeclared pin produced was a `503` on an unrelated write** — the candle result shrank the tier the tick ingest was admitted into. `pinnedHotBytes` on `GET /api/server/memory` is what your declared pins now cost. New guidance on which temperature to pick per query shape: [Materialized queries §2.3.1](guides/materialized.md#where-a-materialized-querys-result-lives), [Market data](guides/market-data.md#mq-residency), [Sizing](guides/sizing.md#mq-result-residency), [Hot/Cold](guides/hot-cold.md#mq-result-tables).

- **A time-bucketed `aggregate` result is now stored in time order, so a row cap bounds what you expect it to (BL-595, closing BL-596).** The result-table schema builder set a primary-key order on the group-by columns and a cluster order on **nothing**, so result rows sat in arrival order while the source table they aggregate was clustered by its timestamp. A derived time bucket (`TruncateToMinute` and friends) is now the result table's cluster column.
  - 🔎 **Why it matters is residency, not read speed.** The hot/cold sweep demotes the least-recently-accessed segment first, which on time-ordered data is a good proxy for *keep recent buckets resident, send historical ones to cold*. Without the ordering the proxy broke: **one still-updating current-bucket row kept its whole segment hot**, year-old buckets included.
  - ✅ **"Keep the last 24 hours hot" is answered by `residency.memoryRowCap`, not by a duration.** A duration cannot be honoured without knowing the arrival rate — at 1.25 MB/s, 24 h is 108 GB, which would have to be refused at declaration time. A count needs no such input and self-scales across a 1 ms feed and a 1-minute candle. Measured: 400 minute-buckets under a 50-row cap stay **queryable, complete and gap-free** while the resident footprint stays bounded.
  - **Only the leading time bucket clusters.** A plain group-by carries no temporal order, so clustering on it costs a sort on every seal and buys nothing. `filter`, `latestPerKey`, `firstPerKey` and `topNPerGroup` are untouched. [Time-series](guides/time-series.md#mq-result-clustering).

- **Every materialized query now reports what it costs, per query (`amplification`).** The engine could say precisely what a *bulk load* cost its materialized queries and nothing at all about what a stream of ordinary inserts cost them — which is the shape most deployments run in. `GET …/materialized-queries/{name}` (and the list route) now carries an `amplification` object: source rows ingested, keys planned, prior rows read, applies, result rows upserted and deleted, rebuild rows scanned and written, and the two ratios — **result rows written per source row ingested** and **source columns decoded per column the query declared it needs**.
  - **Per query, not per process.** An eight-query fan-out reports eight of these; a process total cannot be divided back out.
  - **The read-side ratio is new information.** A materialized query's source scan decodes every column of every row even for a query that declared three — on a twelve-column table feeding a three-column aggregate that is **4×**. Nothing counted it before, so it was an argument from source code rather than a number.
  - ⚠️ **Since process start, never persisted, and omitted entirely for a query that has done nothing** — treat an absent object as "no data yet", not as zero. Nothing about how a query is maintained changed. [Materialized queries §2.11d](guides/materialized.md#amplification), [HTTP API](reference/http-api.md).

- **P53's memory settings are reachable from configuration, and the server prints the ladder it is actually running (BL-594).** Nine settings each named a `Aouda:Memory:<Name>` key in their own documentation and **none of them bound** — a deployment ran the whole ingest-admission ladder at its compiled-in defaults permanently. Rung 1, the rate controller the phase is named for, was not merely off by default but *unsettable*. All nine now bind and reach the engine, and **no default changed**.
  - **One startup line reports the effective ladder**, not the configured one: `Memory ladder: admission=on, rung0=on (T42=60 %), rung1=off (T43=80 %, T44=00:01:00, T45=00:00:30), processHotCeiling=on, flushAlwaysHotFirst=off`. ⚠️ Every non-boolean **self-clamps** — `T43` against `T42`, both durations against their own floors — so a value you set can be silently replaced; printing the effective number is what stops that being invisible.
  - ⚠️ **Rung 1 (ingest pacing) still ships off, and that is now a decision rather than an absence (BL-591).** The safety case is made: it cannot engage below its water mark **by construction**, and a healthy server ingesting 300 000 rows in 1.4 s with the flag on took **0 delays and 0 refusals**. The sizing case is not: two of its three constants are Apache Kudu's rather than Aouda's, and nothing in the engine's suites derives them from a sustained production ingest. What changed is the cost of saying no — "keep it closed" used to mean "unavailable" and now means **opt-in**. Every key, with defaults: [Defaults Reference](guides/defaults-reference.md#hot-tier-and-ingest-admission).

- **A sustained heap-degradation signal, between "within budget" and "terminate" (BL-575).** Termination arms on six *consecutive* samples above 98 % of the heap limit; an observed incident oscillated 91.5 → 98.8 → 91.6 % as the collector worked, so the counter reset every time and the process sat alive-but-wedged for hours — refusing writes, collecting continuously, neither recovering nor dying. `GET /api/server/memory` now carries **`heapSustainedDegradation`**, **`heapDegradedSinceUtc`** and **`heapDegradedForSeconds`**, and the `memory` health component carries two of them in its details.
  - ⚠️ **A window majority rather than a consecutive run, deliberately** — oscillation is a *symptom* of the condition, not evidence against it, and a consecutive rule gets harder to trip the harder the GC is fighting.
  - ⚠️ **This reports and never acts.** Termination's own rule is untouched. 🔎 It is a field rather than only a log line because every other memory figure on that response is instantaneous, and an instantaneous reading cannot tell a spike from an hour. [Sizing](guides/sizing.md), [HTTP API](reference/http-api.md).

- **Documentation corrections.** [Sizing](guides/sizing.md) had four sections duplicated by a bad merge and now has one of each. [Materialized queries §2.3](guides/materialized.md) stated the old per-query-type residency defaults as current fact. The [market-data bulk-load example](guides/market-data.md#bulk-loading-historical-data) used `postLoadMqBehavior: auto` **and** called `:refresh`, which every other page correctly says not to do — with `auto` the refresh queues behind the load's own publication and then re-scans the whole source table. `PUT …/tables/{name}/policy` in the [HTTP API](reference/http-api.md) documented only `storageTemperature`, omitting the four residency fields and the sentinel convention that distinguishes *leave unchanged* from *clear*.

- **Nothing enters the hot tier without asking, and a flush writes exactly one representation (P53).** Five paths created resident in-RAM bytes and not one of them consulted the hot ceiling, while every mechanism that reclaimed them consulted three things — so a ceiling that looked like a bound was really a reporting category. All five now ask first, and each has a defined answer when the answer is no.
  - **A flush writes hot or cold, never both.** Which one is decided when the rows are flushed: hot when the tier can afford them, cold when it cannot, and **cold unconditionally for a `ColdPreferred` table** — that policy previously materialised an in-RAM copy anyway and waited for a sweep to undo it. Measured on 400 000 rows against a 2 MB hot ceiling: resident hot went from **23.6 MB to 0 B**, at a cost of one extra cold segment.
  - ⚠️ **Three named behaviour changes.** A `ColdPreferred` table's just-flushed rows read from disk. A bulk load into an **edge or vector** table writes cold by default (`Aouda:BulkLoad:Temperature: HotAndCold` restores it). Rows flushed cold under pressure read from disk rather than RAM. `Aouda:Memory:FlushAlwaysHotFirst=true` restores the previous flush for every table.
  - **The hot tier is bounded across databases, not only within one.** A per-database ceiling carries a 32 MB floor, so on a small host those floors could sum past what the process would ever commit — 416 MB of ceilings against a 208 MB heap limit at 256 MB with thirteen databases. The new aggregate bound is inert wherever the per-database ceilings already sum correctly and binds only where a floor has broken them. `Aouda:Memory:ProcessHotCeilingEnabled=false` turns it off.
  - **A residency pin is now a reservation with a price.** A `HotOnly` table's pinned bytes come off the ceiling the rest of the tier is admitted against, and such a table is refused on **its own** exhausted reservation rather than because an unrelated database filled the process. Pins that together exceed the process hot ceiling are refused **when they are declared**, naming both numbers.
  - **Backpressure answers in cost order.** Drain harder (I/O only, no writer delayed) → pace the writer against a measured admissible rate → refuse with a typed retryable `503` → and only then touch a declared pin. Draining harder is **on** by default and inert below 60 % hot occupancy. ⚠️ **Writer pacing ships off** (`Aouda:Memory:HotPacingEnabled`) — it is the first response that can slow a healthy workload if a constant is wrong. Enabling it also lets sustained heap pressure pace and drain for a bounded window before it refuses, except within 10 % of the heap hard limit where it refuses straight away.
  - **`GET /api/server/memory` gains the rates that made this diagnosable.** Per database: `hotArrivalBytesPerSecond`, `hotDrainBytesPerSecond`, `hotDrainLatencyP50Ms`, `hotDrainLatencyP90Ms`, `hotDrainAttempted`, `hotDrainSucceeded`, `hotDrainStalled`, `totalHotBytesAdmitted`, `totalHotBytesDrained`, `processHotCeilingShareBytes`, `pinnedHotBytes`. Per process: `hotArrivalBytesPerSecond`, `hotDrainBytesPerSecond`, `hotDrainStalled`, `processHotCeilingBytes`, `processHotResidentBytes`. All additive; no existing field changes meaning. ⚠️ **`hotDrainStalled` is not "drain is zero"** — zero drain is normal at rest; stalled means the drain tried and failed, which has the opposite remedy. See [Sizing](guides/sizing.md).

- **"Should this table have a partition key?" is now its own section, and the answer is often no.** The P45 rule — *partition a key only when each key value holds at least one full segment's worth of rows* — was previously stated only inside "Choosing `initialBucketCount` at scale", where a reader asking whether to partition at all would never find it, and it never named the number. It now leads [Partitioning](guides/partitioning.md#should-this-table-have-a-partition-key-p45), states the figure (**~1 000 000 rows**), and carries a worked example for a table *below* the line — where the right answer is no `partitionKey` and `clusterColumns` on the time column. Linked from the schema decision table in [Build apps](guides/build-apps.md), from [Bulk load](guides/bulk-load.md#choosing-partition-storage-mode), and from [Time-series](guides/time-series.md).
- **Grants do not require a partitioned table.** An `auth-db-rls` rule with `valueSource: "PartitionGrant"` injects the caller's grants as an ordinary `IN` predicate on a named column — it never consults the partition router, so it behaves identically on an unpartitioned table. A grant's `partitionKey` is a key *within the grant document*, not a claim about the table's physical layout. That is what lets a "user belongs to many rooms" application keep grant-based authorization while dropping a partition key its volume does not justify. New worked example: the unpartitioned variant of the chat use case, with the same grant calls unchanged.
- **The chat and per-user-feed examples now check volume first.** Use Case 1 — Chat Application partitions `messages` by `room_id`, which is right only when each room holds ~1 M rows; a typical chat product is orders of magnitude below that. Both it and [live subscriptions](guides/partitioning.md#live-subscriptions-on-a-partitioned-table) now say so and point at the unpartitioned design. The live-subscriptions section gains **Option C** (drop the partition key, authorize with `auth-db-rls`) and two corrections: its schema snippet used `partitionBy`, which is not a field — the property is `partitionKey`, an array of `{ "column": … }` — and it omitted `authMode: "auth-db-pls"`, without which `permissionDimension` validates and then does nothing.
- **Layout and authorization mode are independent choices — and RLS is not the slower one.** The decision tables previously implied the auth mode followed from row count ("big tenants → `auth-db-pls`, small tenants → `auth-db-rls`"). It does not. Volume decides whether a table gets a `partitionKey`; the policy you need decides the mode. Both modes deposit an ordinary predicate into the same `Where` before translation — PLS into `Where.And`/`Where.Or`, RLS into `Where.Groups` — so on a partitioned table an `auth-db-rls` rule constraining the partition key with `Eq`/`In` satisfies the partition-filter guard **and** drives the same exact partition/bucket pruning PLS does. New section Layout and authorization mode are independent choices with the real differences: PLS requires a partition key and can only constrain that column; RLS constrains anything but pre-reads matching rows on `UPDATE`/`DELETE` to evaluate its write check. Pinned in the engine repository by `RlsPartitionGuardAndPruningTests`, which asserts the pruning counters rather than only the row set.
- **Clustering is not partitioning.** [Time-series and clustering](guides/time-series.md) now opens by saying that `clusterColumns` prunes segments on partitioned and unpartitioned tables alike and carries no `RequirePartitionFilter` obligation — for a table below the partitioning line it is the whole layout decision.
- **Corrections.** [Bulk load](guides/bulk-load.md#choosing-partition-storage-mode) said `Auto` starts every key in one of **16** shared buckets; since P45 that is `16` only when every partition-key column carries a bounded time-truncation `partitionFunction`, and **128** otherwise. It also conflated the promotion thresholds (10 M rows / 1 GB) with the partition-or-not line; the two are now distinguished. [Time-series §2.5](guides/time-series.md) said schema apply sets no partition options — since P45 it sets `partitionStorage`, `initialBucketCount`, both promotion thresholds and `pkUniqueness` (late-arrival policy and migration options remain undeclarable).
- **Live subscriptions on a partitioned table are now documented.** The partition-filter rule applies to `subscribe` exactly as it does to reads — a `subscribe` runs its snapshot through the same enforcement — but the guide only ever described queries, so the commonest shape of all (a per-user live feed on a table partitioned by user id) had no coverage anywhere. The failure is late and misleading: the schema applies, the named query deploys, the catalog export lists it, and nothing complains until the first browser subscribes and gets `PARTITION_FILTER_REQUIRED` while a service key works fine. The new section covers the ways to supply the caller's partition value, which to pick, and why `.WithCrossPartitionAccess()` is not one of them on this path. [Partitioning — live subscriptions](guides/partitioning.md#live-subscriptions-on-a-partitioned-table).
- **Insert `autoIncrement`: omitting the column means `0` — generate (BL-429).** The docs had said this since 0.1.21; the engine accepted `0` and rejected an omitted column with `400 INVALID_REQUEST` (`Missing required column '…'`), so a client that simply left the identity column out of its payload got a 400 for following the documentation. Reported by a pilot customer. ⚠️ **Two boundaries are unchanged:** an explicit `null` is not a request to generate, and under `identityInsert: true` omitting the column is still an error. [HTTP API insert](reference/http-api/data-mutation.md#post-apidatabasesdbtablesnamerows), [Named queries — batch insert](guides/named-queries.md#batch-insert-batchparam).
- **Partition-grant `dimension` is case-sensitive (BL-430).** `POST …/partition-grants` `dimension` must match the table `permissionDimension` byte-for-byte (`"source"` ≠ `"Source"`). A casing mismatch still returns `201` and then every insert/query 403s. Data Authorization §19.8. Engine work to case-fold or reject the mismatch is BL-430 (not yet shipped).

## 0.1.32 — 2026-09-17

**Decimal demotion, coalesced bulk-load MQ rebuilds.** Server **0.1.32**, `Aouda.Client` **0.1.32**, `@aouda/client` **0.1.23** (unchanged), Studio **0.0.26** (unchanged pin). See [Compatibility](clients/compatibility.md).

- **A decimal that overflows compact encoding no longer pins the segment in RAM (BL-565).** The page is written as `DecimalPlain` instead of failing the whole demotion.
- **Forced demotion skips a segment already proven unbuildable (BL-566).** Emergency pressure no longer reconstructs the same failing segment dozens of times.
- **A memory refusal names what sits in the untracked gap (BL-567),** including resident hot-segment bytes (`ResidentAttributedBytes`).
- **Overlapping bulk-load materialized-query rebuilds coalesce (BL-568).** At most one in-flight scan-fed generation per source table, plus one queued follow-up.

## 0.1.31 — 2026-09-17

**P52: smaller pieces, not a bigger ceiling.** Server **0.1.31**, `Aouda.Client` **0.1.31** (`CreateBatchWriter`), `@aouda/client` **0.1.23** (unchanged — TS batch-writer parity is BL-543), Studio **0.0.26** (unchanged pin). See [Compatibility](clients/compatibility.md).

- **An over-budget ingest-fed materialized-query build now partitions and keeps going, instead of retiring into a full-table scan (P52 S01–S03).** A memory refusal no longer buys a scan; a hard-limited heap paces ingest instead of killing the process. [HTTP API](reference/http-api.md).
- **Ordinary keyed ingest no longer collapses once the table has cold segments (BL-560, closing BL-415).** Ordinary single-row update no longer 500s as `Duplicate primary key` (BL-529). Insert/update/delete no longer fail with `FileNotFoundException` because compaction unlinked a file mid-decode (BL-559).
- **A materialized query over another query's result table can be maintained (BL-530).** Republishing no longer strands the queries built on top of it (BL-563). A deferred query comes back on its own when the heap recovers (BL-547).
- **`Aouda.Client` gains `CreateBatchWriter()` for one-row-at-a-time producers (BL-542).** No wire change. TypeScript parity is BL-543.
- **Replication on a table that writes no WAL is refused (BL-545).** Elastic-share activity term is on by default (BL-552). A swallowed hot-segment load failure is a retryable activation, not missing rows.

## 0.1.30 — 2026-09-16

**P51 ingest amplification, P50 S09 bounded Filter, and BL-525 freshness.** Server **0.1.30**, `Aouda.Client` **0.1.30**, `@aouda/client` **0.1.23** (pin after npm — published line still **0.1.22**), Studio **0.0.26** (unchanged pin until npm). See [Compatibility](clients/compatibility.md).

- **A bulk load no longer rescans its table once per commit to rebuild materialized queries (BL-517 / P51).** The seed now reads every tier through the engine; a commit publishes incrementally.
- **A `Filter` rebuild is bounded by the shadow's flush trigger, not the match count (BL-503 / P50 S09).** Publication is an atomic two-name swap.
- **A freshness shortfall no longer permanently kills a live subscription (BL-525).** Omitted `onExceeded` is now `wait` on Primary/Standalone (explicit `fetchPrimary` is unchanged). A materialized query that is still building answers `MQ_NOT_READY` (409) instead of an unsatisfiable `TOKEN_FETCH_PRIMARY`. Both SDKs retry `MQ_NOT_READY`. [HTTP API](reference/http-api.md), [Freshness](guides/freshness.md).
- **Unsigned / float / decimal predicates no longer throw or match the wrong rows (BL-521).**
- **A hot segment's primary-key index partition is retired when the segment leaves the hot tier (BL-509).**

## 0.1.29 — 2026-09-15

**P50: a materialized query result is an ordinary table.** Server **0.1.29**, `Aouda.Client` **0.1.29**, `@aouda/client` **0.1.22** (unchanged — `workingSetTruncated` TS parity is a follow-up), Studio **0.0.26** (unchanged pin). See [Compatibility](clients/compatibility.md).

- **Materialized queries now read and write through the engine's ordinary table path.** Incremental result changes emit `update` with `prev` again; `QueryMaterializedAsync` no longer returns empty after a checkpoint or demotion (Timestamp columns arrive as `DateTime`); a rebuild no longer leaves the previous generation beside the new one; deletes work after the result goes cold. `MemoryIntent.Mutable` is no longer forced on result tables.
- **`UpdateMode.Sync` means the update is never dropped for queue backpressure**, not that it runs on the dispatch thread. Neither mode is read-your-write; wait explicitly. [Materialized queries](guides/materialized.md).
- **Opt-in bounded Top-N-per-group rebuild (BL-502).** `Aouda:MaterializedQueries:Rebuild:TopNPartitioningEnabled` (default `false`) plus `TopNPartitioningReserve`. Truncated groups mark the query stale rather than answering short. `GET` MQ status / `Aouda.Client` gain `workingSetTruncated`.
- **Tombstoned primary keys are no longer reported live (BL-508).** Re-insert after delete works once the row has left the write buffer. Phone MFA verify updates in place and never returns a zero-byte 500. Ingest no longer spends minutes backing off 503s that did not fit the arithmetic. A standalone node no longer rejects its own just-issued consistency token.

## 0.1.28 — 2026-09-14

**PR #348 review follow-ups on the 0.1.27 durability train.** Server **0.1.28**, `Aouda.Client` **0.1.28**, `@aouda/client` **0.1.22** (unchanged), Studio **0.0.26** (unchanged pin). See [Compatibility](clients/compatibility.md).

- **Rows deleted just before a flush can no longer come back at the next open (BL-507).** A failed pre-freeze deletion-mask write now fails the flush (rollback + retry) instead of publishing a discoverable segment whose deletions were never on disk. Same defect shape as BL-504 in 0.1.27.
- **Demoted edge tables keep their table kind in the segment manifest, and column-less demoted segments still get a manifest (BL-439 follow-ups).** Closes two holes left in the 0.1.27 demotion-manifest fix.

## 0.1.27 — 2026-09-14

**Durability and MQ correctness: PITR incarnation, demotion recovery, checkpoint sync, flush/horizon row-loss, MQ watermark fixes, and over-budget aggregate partitioning.** Server **0.1.27**, `Aouda.Client` **0.1.27**, `@aouda/client` **0.1.22** (unchanged — no TypeScript surface in this train), Studio **0.0.26** (unchanged pin). See [Compatibility](clients/compatibility.md).

- **A backup now records which WAL-root incarnation it was taken against (BL-330, BL-438).** PITR no longer picks an unrelated recreated local WAL by byte offset alone, and archive restores can place a backup among superseded incarnations. Older backups without the fields keep working (unknown = prior behaviour + warning).
- **Demoted cold segments are recoverable end to end (BL-439, BL-506).** Demotion writes `segment.manifest`, and a legitimately-null rebuild is no longer cached for the life of the process.
- **Checkpoint sync works (BL-328).** Staging is a sibling of the data directory, so apply no longer moves staging away with the parent and fails every attempt.
- **A failed hot-segment write fails the flush (BL-504), and a flush does not advance the redo horizon past an in-flight writer (BL-500).** Closes acknowledged-then-lost row paths on crash recovery.
- **Materialized-query watermark / consistency-token correctness (BL-487, BL-501, BL-498).** Cross-table tokens no longer wedge reads; create publishes the WAL head; a write during build/refresh is reported stale rather than silently omitted; budget-retired queries re-arm when the ceiling rises.
- **An over-budget aggregate materialized query can finish by partitioning (BL-477, BL-491)** instead of retiring permanently. New settings under `Aouda:MaterializedQueries:Rebuild:` (`PartitioningEnabled`, `MaxPartitions`). See [Materialized queries](guides/materialized.md).

## 0.1.26 — 2026-09-13

**Resource governance: work is classified, background yields to live traffic, and a host with headroom gets a faster Aouda.** Server **0.1.26**, `Aouda.Client` **0.1.26**, `@aouda/client` **0.1.22** (unchanged — no TypeScript surface in this train), Studio **0.0.26** (unchanged pin). See [Compatibility](clients/compatibility.md).

- **Work is classified, and that classification is what admission spends (P49).** Every reservation carries a `WorkClass` — `Interactive`, `Streaming`, `Ingest`, `Background`, `Maintenance` — declared per endpoint rather than guessed from an HTTP verb. Background work (compaction, cold merge, WAL archive, MQ rebuild, …) slows while foreground traffic is active and expands when the server is quiet: under a saturating background load, foreground median latency stays at the idle baseline (~6–7 ms) where it previously doubled. Pacing is a delay, never a cancellation. `Aouda:Memory:PerClassAdmissionEnabled` (default `true`) turns the division off.
- **A CPU contract, and one endpoint that answers "what is using my memory and my cores."** `HostCpuProbe` reads a cgroup quota instead of trusting `Environment.ProcessorCount`. New settings: `Aouda:Cpu:ConfiguredCores` (unset) and `Aouda:Cpu:OversubscriptionFactor` (`2.0`). `GET /api/server/memory` gains reserved bytes by class, CPU facts with provenance (read the `source` field), work in flight by class, and `resourceMode` / `headroomRatio`. A climbing `resourceModeTransitions` count is a signal to investigate.
- **A host with large headroom shows higher RSS at the same data volume.** Deliberate: Aouda moves between `Constrained`, `Balanced` and `Abundant`, raising buffering so more RAM buys speed rather than only capacity. **Alert on RSS-versus-configured, not absolute RSS.** `Constrained` is byte-for-byte the pre-P49 behaviour.
- **A `HotOnly` pin now says what happens when honouring it would breach the ceiling.** `residency.hotOnlyBackstop`: `RefuseWrites` (default — writes take a typed retryable `503`) or `DemoteAnyway`. Raw-HTTP `PinAllInMemory` is retired (`400`, use `storageTemperature: HotOnly`). SDKs never sent it.
- **Queries whose result exceeds `Aouda:Query:MaxResultRows` (default 1 000 000), and a `POST …/named-queries/batch` that genuinely exceeds the class ceiling, now refuse with a typed `503`** rather than materialising. The bound existed; nothing enforced it. A `503` may now name which class of work was refused.
- **A named mutation's `values` / `set` entry has exactly three forms, and a typo now fails at schema apply (BL-479).** A literal (any JSON value that is not an object), a `{ "param": "<name>" }` hole, or — new — a `{ "value": <literal> }` constant. Anything else fails apply with `NAMED_MUTATION_VALUE_NODE_INVALID`. Reported by a pilot customer, whose `{ "value": 0 }` on an `autoIncrement` key returned a bare `400 INVALID_REQUEST` from deep inside column conversion. [Named queries — writing `values` and `set`](guides/named-queries.md#writing-values-and-set), [HTTP API — named mutations](reference/http-api/named-queries.md#named-mutations).

## 0.1.25 — 2026-09-12

**Memory ceiling honesty (the Derive OOM-cascade incident) and materialized-query rebuild memory accounting + bulk refresh.** Server **0.1.25**, `Aouda.Client` **0.1.25**, `@aouda/client` **0.1.22** (unchanged — no TypeScript surface in this train), Studio **0.0.26** (unchanged pin). See [Compatibility](clients/compatibility.md).

- **The memory ceiling now reflects what the host can actually have, not its total RAM (P48).** On a host with no container memory limit, Aouda previously derived its budget from total physical memory, ignoring every other co-located process — a 7.6 GB host running 28 containers gave Aouda a ~3 GB budget while only 136–202 MB was actually free, and the process eventually lost its own listener to `OutOfMemoryException`. The budget is now the smaller of a fraction of total and a fraction of real availability; a container/cgroup memory limit is unaffected (it's a promise, not a guess), and an explicit `maxTotalRamBytes` is unaffected. `GET /api/server/memory` and the startup log now show the real host-available figure and where it came from.
- **Admission and health checks can no longer both say "fine" while the process is one allocation from death (P48).** They previously measured only what the engine's own memory governor had *promised* to reserve, not what the .NET runtime had actually committed to the managed heap — decode buffers, aggregate state and result rows all count against the real heap without passing through that ledger. Admission now also refuses when the heap itself is genuinely close to its hard limit (sustained, so a healthy server running comfortably near a low configured limit is never refused), and the memory health check can now report Critical, which affects container/orchestrator readiness.
- **A process that is truly out of memory now exits instead of staying alive and unreachable forever (P48).** Previously, once the accept loop itself failed with an OOM, the process kept holding its port with no way to serve traffic and no way for an orchestrator to know to restart it — `/health` simply stopped responding rather than reporting unhealthy. A new watchdog now exits the process (cleanly, or via a hard fail-safe) once the heap is genuinely exhausted and a forced garbage collection doesn't recover it, so a restart policy can act. The shipped Docker/Compose/Helm configs gain a memory limit and a `/ready`-based health check. A detailed sizing/triage guide exists in the server repo ([`docs/dev/P48-Memory-Sizing-And-Limits.md`](https://github.com/aoudadb/aouda/blob/main/docs/dev/P48-Memory-Sizing-And-Limits.md)); porting it to this site is a follow-up.
- **Materialized-query rebuilds (`:refresh`, restart, schema changes) now account for their own memory and refuse honestly instead of risking an `OutOfMemoryException` (BL-474).** A wide aggregate rebuild previously reserved memory only for its scan batch, not for the per-group accumulator state that actually grows without bound — a 1-minute-bucket rollup over 15 million rows could take the whole process down. An over-budget rebuild can now spill its accumulator to the query's own result table and read groups back on demand (roughly 3× more groups fit in the same budget); if it still doesn't fit, the rebuild retires the largest query first so smaller sibling rollups still complete, and reports exactly which query, how much memory, and which setting to change. See [Materialized queries](guides/materialized.md).
- **Refresh several materialized queries sharing a source table in one call (BL-474).** `POST /api/databases/{db}/materialized-queries:refresh` (`sourceTable` + optional `staleOnly`, or an explicit `names` list) rebuilds every selected query from a single pass over the source table instead of one pass per query. `Aouda.Client` gains `MaterializedQueries.RefreshTableAsync`/`RefreshManyAsync`; the CLI gains `aouda mq refresh --source-table <table> [--stale-only]`. Existing single-query refresh (`{name}:refresh`, `RefreshAsync(name)`) is unchanged. No `@aouda/client` (TypeScript) surface yet.
- **A `PostLoadMqBehavior.Skip` bulk load could leave a materialized query silently serving a result missing that load's rows, even after a restart (BL-474).** It's now marked durably stale, so it reports `isStale`/`staleReason` and — this is a real behavior change — a server restarting before you refresh now rebuilds it at startup instead of reattaching the incomplete result.
- **Segment lifetime correctness fixes (BL-470/471/472, ADR 0047 D-5/D-6).** A hot segment sealed before a later schema change added a column could get permanently stuck unable to demote to cold storage; a background cold-segment merge that hit an already-occupied path could stall forever retrying the identical failure; and — the more serious one — a segment being moved between hot and cold tiers could, under a race with a concurrent background merge, resurrect its old catalog entry as a duplicate that survives a restart. All fixed; no API or documented behavior change.

## 0.1.24 — 2026-09-11

**Opt-in case-insensitive strings, long-poll hardening, and a run of concurrency/auth correctness fixes.** Server **0.1.24**, `Aouda.Client` **0.1.24**, `@aouda/client` **0.1.22** (pin after npm — published line still **0.1.21**), Studio **0.0.25**. See [Compatibility](clients/compatibility.md).

- **Opt-in case-insensitive string comparison (BL-461).** `eq`, `ne`, `in`, `nin`, and `like` accept `"ignoreCase": true` on String columns; default `false`, so existing queries, payloads, and named-query hashes are unaffected. Primary-key/unique-column uniqueness stays always case-sensitive, and a case-insensitive predicate never satisfies the partition-filter rule or zone-map/bloom-filter pruning — same treatment `like` already gets. [HTTP API — query](reference/http-api/databases-and-queries.md#post-apidatabasesdbquery), "Case-insensitive comparison" under Where Clause.
- **Troubleshooting: a data-plane `404 NOT_FOUND` on an artifact that exists.** On the data-plane listener a permission denial is deliberately masked as "not found" so callers cannot enumerate named artifacts. The server now logs the real denial reason, code and subject for every masked 404 — read the server log rather than re-deploying the artifact, which cannot change the outcome. [Partitioning §2.14](guides/partitioning.md#214-troubleshooting-by-symptom).
- **Long-poll sessions on the data-plane listener now carry the caller's real trust level.** A data-plane long-poll session previously defaulted to Admin trust internally, so guards that should apply to it (subscribe-must-name-an-artifact, write-stream denial, table opt-in, identity quota) silently did not run. Also fixed: one caller could hold an unbounded number of concurrent long-polls on a single session; and a session's bearer-token expiry is now enforced on every send/poll, not only at connect (a long-poll session no longer outlives the JWT that created it).
- **Named-artifact execute (named mutations/queries) is now authorized against the tables it actually touches, not the whole database.** Previously only a database-wide grant satisfied it, so running a named mutation that writes one table required write access to every table in the database. A database-wide grant still works exactly as before.
- **Catalog reads (list/get databases) no longer 429 behind data-plane traffic.** These are in-memory lookups, not query work, and now run on their own control-plane lane alongside health probes — this specifically fixes a 429 that could follow immediately after a routine database migration step. A `429`/shed response now also names the lane and budget it exceeded in the server log.
- **A malformed primary-key literal on insert now returns a clean `400`** instead of an empty-body `500` (BL-468). **An RLS zero-grant deny rule on a non-string column now denies correctly** instead of `400`ing the whole query, including any sibling rule it was OR-combined with (BL-469).
- A run of internal concurrency/correctness fixes with no API surface change: a read racing a background segment merge could very rarely return fewer rows than exist (BL-441); the segment discovery cache could get stuck serving a stale pre-write view (BL-448); `ORDER BY` + `LIMIT` on a nullable sort column could 500 (BL-460); and a scan now holds the segment files it is reading against concurrent removal (BL-396).

## 0.1.23 — 2026-09-10

**WebSocket subscribe reliability and long-poll reachability.** Server **0.1.23**, `Aouda.Client` **0.1.23**, `@aouda/client` **0.1.21**, Studio **0.0.25**. See [Compatibility](clients/compatibility.md).

- **A WebSocket `subscribe` is no longer dropped by the server's own snapshot high-water mark.** A healthy client sending a first snapshot of a few thousand ordinary rows could trip `SLOW_CONSUMER` and get disconnected with no backlog at all; the high-water mark is now a real backpressure check rather than a message-size cap.
- **Long-poll streaming is reachable on the data-plane listener.** The documented client fallback previously 404'd there with no body.
- **`/ws` and long-poll no longer hold a general-concurrency permit for the life of the connection.** A batch of streaming clients could no longer starve ordinary request handling; streaming is now exempt from that lane.
- **Two stream-auth paths that could grant a full RLS/partition bypass now fail closed** instead of silently escalating a normal credential to service-key-level access over WebSocket/long-poll.

## 0.1.22 — 2026-09-10

**MQ correctness, P46 bulk-load materialization, bounded lifecycle.** Server **0.1.22**, `Aouda.Client` **0.1.22**, `@aouda/client` **0.1.21**, Studio **0.0.25**. See [Compatibility](clients/compatibility.md).

- **Bulk load materializes affected queries during the load (P46).** With `postLoadMqBehavior: "auto"` (the default), materialized queries of all four types accumulate in the load's own pass and are published at commit — a manual `:refresh` afterwards queues behind that work and re-scans the table. Wait on `mqRebuildStatus` / `MqRebuildCompleted` / `waitForMaterializedQueries()` instead. Reservation floor/ceiling: `Aouda:BulkLoad:MqIngestReservationFloorBytes` (default 1 MB) and `MqIngestReservationCeilingBytes` (default `0` = Transient governor is the bound). [Materialized queries](guides/materialized.md), [Bulk load](guides/bulk-load.md), [Defaults reference](guides/defaults-reference.md), [HTTP API — Bulk Load](reference/http-api/bulk-load.md#bulk-load-api).
- **MQ refresh await and client wait APIs (BL-419).** `:refresh?await=true` uses its own timeout policy; default `Aouda:MaterializedQueries:RefreshAwaitTimeout` is **120 s**. C# `RefreshAsync` / `RefreshAndWaitAsync` / `WaitForMaterializedQueriesAsync`; TS `refreshAndWait` / `waitForMaterializedQueries` (in the **0.1.21** npm cut). Bulk-load commit/status carry `mqRebuildStatus`.
- **`Aouda:MaxConnections` defaults to `0` (unlimited) (BL-419).** Stock deployments shed via the request limiter (`429`) instead of Kestrel silently closing excess connections. Pin a positive ceiling explicitly if you still want a hard cap.
- **MQ queue-drop staleness (BL-427).** Status gains optional `isStale` / `staleReason` (omitted when healthy). The `materializedQueries` health component reports **Degraded** after dropped updates (process-lifetime until restart). Mirrored on `Aouda.Client`; `@aouda/client` type parity is **BL-428**.
- **Derived-column predicate cold/hot scan gap (BL-432).** A `like` / `isNull` (or any predicate) over a column one segment does not carry no longer returns zero rows with an unfiltered `totalMatches`; hot fused aggregates no longer count a full segment when the predicate matched nothing.
- **Hot coalesce row tear (BL-424).** Queries racing background hot-segment coalesce no longer silently return a torn subset of durable rows.
- **Bounded startup/shutdown (BL-423).** `Aouda:ShutdownTimeout` defaults to **120 s**. Compose `stop_grace_period` / Kubernetes `terminationGracePeriodSeconds` must be that plus a margin (reference compose files use **130 s**); a shorter grace SIGKILLs before shutdown finishes. Slow opens stay unbounded (`Aouda:DatabaseOpenTimeout` remains disabled); a Warning fires at 30 s (`Aouda:DatabaseOpenSlowWarning`) — do not restart to unstick a slow open; three killed opens quarantine as `OpenKilled`, recovered with `aouda databases unquarantine --name <db>`. WAL redo horizon and shutdown checkpoint fixes. [Server configuration §8](guides/server-configuration.md#8-startup-shutdown-and-slow-opens), [Deployment](deployment/index.md).
- **WebSocket auth handshake harden.** A transport that dies while sending `auth_ok` / `auth_error` no longer leaves the browser with a bare close that forced long-poll fallback.

## 0.1.21 — 2026-09-08

**Named-mutation batch insert + bulk-load resilience.** Server **0.1.21**, `Aouda.Client` **0.1.21**, `@aouda/client` **0.1.20**, Studio **0.0.24**. See [Compatibility](clients/compatibility.md).

- **Named-mutation batch insert via `batchParam` (BL-416).** An `op: "insert"` named mutation can declare `batchParam`, the name of a parameter carrying an array of row objects, so one `execute` call inserts many rows through the data-plane listener — bounded by a required `maxItems` cap, bound all-or-nothing, with a bind failure naming the offending array index in `rowErrors`. See [HTTP API — Named mutations](reference/http-api/named-queries.md#named-mutations) and [Named queries and mutations — Batch insert](guides/named-queries.md#batch-insert-batchparam).
- **Bulk load: transform intent, deadlines and the admission lane (BL-404/405/406).** A table with any write-time compute requires exactly one of `applyTransforms` or `preTransformed`. Streaming `:append`/`:commit` use a dedicated admission lane (`Aouda:BulkLoad:MaxConcurrentStreamingRequests` / `StreamingRequestQueueLimit`); `:append` is not idempotent and must not be retried. [HTTP API — Bulk Load](reference/http-api/bulk-load.md#bulk-load-api), [Bulk load](guides/bulk-load.md).

## 0.1.20 — 2026-09-07

**P45 spill/merge + OutOfTheBox ingest + column DDL.** Server **0.1.20**, `Aouda.Client` **0.1.20**, `@aouda/client` **0.1.19**, Studio **0.0.24** (pin after npm). See [Compatibility](clients/compatibility.md).

- **A destructive schema apply no longer leaves the table unwritable (BL-382).** After an apply with `allowDestructive: true` dropped a column from a table the server had already written to, every later insert into that table returned **HTTP 500** (`Pending column {name} (id=N) has 0 rows …`) until the server process was restarted. Queries were unaffected, and restarting the client application did not help. Fixed, together with the same class of failure when a schema apply runs concurrently with in-flight writes (`Collection was modified`, `Cannot add column while a transaction is active`, `Unknown column N`).
- **`GET …/tables/{table}/schema` reports each column's catalog `id`.** Engine diagnostics identify columns by id, and a column dropped and re-added under the same name gets a new one. See [HTTP API](reference/http-api.md).
- **Schema guide: a declarative apply drops by omission.** [Schema management](guides/schema.md) now spells out that any column in the catalog but not in your `aouda.schema.json` is planned as a `DropColumn` — including when an older copy of the file is applied — and how to avoid it.

- **Elastic memory shares and single-node bulk-load defaults.** A database at its fair share can borrow idle sibling headroom; fallback host-RAM detection uses a safer default fraction; single-node `LogShipSegments` can skip per-segment WAL frames. See [HTTP API](reference/http-api.md).

## 0.1.19 — 2026-09-04

**Memory governor, Timestamp MQ, table row counts, phone MFA.** Server **0.1.19**, `Aouda.Client` **0.1.19**, `@aouda/client` **0.1.18** (unchanged), Studio **0.0.23**. See [Compatibility](clients/compatibility.md).

- **Per-database memory accounting (BL-366).** PK-cache reservations no longer leak into the governed ceiling; `MEMORY_BUDGET_EXCEEDED` names the database and reservation categories; `GET /api/server/memory` gains `reservedBytes` / `governedCeilingBytes` / `reservedByCategory`.
- **Timestamp Materialized Query build (BL-373).** MQ build/rebuild over `Timestamp` columns no longer throws; `Date`/`Timestamp` key encoding is canonicalised.
- **Bulk-load table row counts (BL-374).** `GET …/tables` `rowCount` is catalog-backed (not residency-dependent); responses gain `rowCountIsExact`.
- **Phone MFA enroll is idempotent (BL-363).** A second phone enroll for the same user returns 409 `AUTH_MFA_FACTOR_ALREADY_ENROLLED` instead of creating a duplicate `_mfa_factors` row. Existing factor id in `detail`. Replace a number with `DELETE .../mfa/factors/{id}` then re-enroll.

## 0.1.18 — 2026-09-02

**BL-362 auth identity integrity.** Server **0.1.18**, `Aouda.Client` **0.1.18**, `@aouda/client` **0.1.18** (unchanged), Studio **0.0.23**. See [Compatibility](clients/compatibility.md).

- **Unique email + id-keyed admin mutations.** `_users.email` is unique on new auth databases (backfilled when duplicate-free). Admin password/disable/enable/PATCH update by user id; DELETE revokes JWTs then cascades by id. Duplicate-email sign-in verifies every matching hash. [Auth reference](auth/reference.md), [HTTP API](reference/http-api.md).

## 0.1.17 — 2026-09-02

**Keyless browser app-auth + auth hardening.** Server **0.1.17**, `Aouda.Client` **0.1.17**, `@aouda/client` **0.1.18**, Studio **0.0.23** (pin `@aouda/client` **0.1.18**). See [Compatibility](clients/compatibility.md).

- **Keyless browser login (BL-355, breaking).** Public app-auth POSTs (signup, signin, refresh, password-reset) no longer require `mk_anon_*`. Construct `@aouda/client` / `Aouda.Client` with the data-plane URL and database name only. Self-registration is **opt-in** (`AllowSelfSignup`, default off — BL-357) and grants `db_writer` unless `selfSignupRole` is set. CORS `*` on the data-plane lets any origin call those routes. `mk_pub_*` is still required for pre-auth named queries (BL-356). [Auth](getting-started/auth.md), [HTTP API](reference/http-api.md), [Direct client access](guides/direct-client-access.md).
- **Self-service signup switch (BL-357, breaking).** Signup is off until an operator enables it (`PUT …/auth/admin/signup-settings` or create-database `allowSelfSignup`). Disabled signup is **403** `AUTH_SIGNUP_DISABLED`. [Auth](getting-started/auth.md), [HTTP API](reference/http-api.md).
- **Trusted-proxy client IP (BL-359).** Per-IP rate limits, lockout attribution, and `_audit_log` client IPs are the proxy's address until you set `Aouda:ForwardedHeaders`. Off by default; enabling with no trust list is a startup error. [Behind a reverse proxy](deployment/reverse-proxy.md).
- **Failed-signin ceiling (BL-360).** Optional `Aouda:Auth:FailedSigninCeiling` (off by default) caps failed sign-ins per auth database — the credential-stuffing shape that per-IP limits and lockout cannot see. Per process; successful logins do not count until the ceiling trips, after which every sign-in on that database is 429 until the window drains. [Auth reference](auth/reference.md#rate-limiting).
- **Data-plane CORS startup warnings (BL-358).** Bound data-plane with `CorsOrigins` `*` or unset logs a warning; policy unchanged.

## 0.1.16 — 2026-09-02

**BL-186 complete — point-in-time recovery is shipped.** Server **0.1.16**, `Aouda.Client` **0.1.16**, `@aouda/client` **0.1.17**, Studio **0.0.22** (pin `@aouda/client` **0.1.17**). See [Compatibility](clients/compatibility.md).

- **PITR over HTTP and both SDKs.** `POST /admin/backup/restore` accepts `targetTime`; list responses gain `pitrEligible`; restore responses gain `targetTime` / `pitr`. Exact restore unchanged. Studio backup UI stays exact-restore-only. [Backup and restore](guides/backup.md), [HTTP API](reference/http-api.md), [TypeScript client](clients/typescript.md).
- **BL-343.** Unfiltered `POST /query` no longer 500s when the catalog is wider than a segment (derived / never-written columns synthesize defaults).

## 0.1.15 — 2026-09-01

**BL-319 Derive pilot gap close + BL-312 + BL-186 progress (mid-stream).** Server **0.1.15**, `Aouda.Client` **0.1.15**, `@aouda/client` **0.1.16** (unchanged), Studio **0.0.21**. See [Compatibility](clients/compatibility.md).

- **Derive pilot fixes (BL-319).** C# fluent `In`/`Nin`; omitted named-query `offsetParam` binds skip **0**; data-plane named-query / named-mutation execute returns `404` (not existence-leaking 401/403); App Auth GET user/roles no longer 500 on empty roles; CLI `start -h` does not boot; MQ `:refresh?await=true` can return 200; creator `db_admin` on new data DBs. [Named queries](guides/named-queries.md), [HTTP API](reference/http-api.md), [Direct client access](guides/direct-client-access.md).
- **Sealed-segment backups (BL-312).** Backups now capture `segment.manifest`; restored cold/sealed data returns rows again.
- **Backup / restore / archive (BL-186 partial).** Exact restore re-bases WAL + catalog; backup WAL position is per-database; archive positions are byte offsets and `WalArchiveWorker` runs when archive is configured; restore divergence handshake (v4). **PITR over HTTP/SDK is still not shipped** — no restore target-time API yet. [Backup and restore](guides/backup.md), [Storage](guides/storage.md).

## 0.1.14 — 2026-08-29

**P41 ingest remainder, P42 metadata at scale, P43 write-side authorization.** Server **0.1.14**, `@aouda/client` **0.1.16**, `Aouda.Client` **0.1.14**, Studio **0.0.21** (pin `@aouda/client` **0.1.16** after npm). See [Compatibility](clients/compatibility.md).

- **Catalog GET is metadata-only; linkage is no longer omitted.** `GET`/`list` `/api/databases` now document `auth.enabled` / `auth.database` (never `mk_*`). `authDatabaseKind: "none"` on a data DB does not mean unlinked. HTTP API v2.6. [HTTP API](reference/http-api/databases-and-queries.md#get-apidatabasesname).
- **Create role contract.** `POST …/auth/admin/roles` requires `name`; `permissions` is optional (empty grants nothing). `actions` is a string, not an array. 400 bodies include `error` / `suggestion`. [Auth reference](auth/reference.md), [Use cases](auth/use-cases.md).
- **Health vs ready.** Wait on `GET /ready` and `GET /api/databases/{name}` `state=Active` before schema apply; `/health` is liveness only. [`/ready` is unchanged](reference/http-api/health-and-metrics.md#get-health) for a `Dropping` sibling database.
- **P43 write-side authorization (docs).** Public pages now name the code's RLS value sources (`UserId`, `Literal`, `PartitionGrant`), admin-API resolver authoring, identity stamp (`"derived": { "identity": "subject" }`), `plsClaimBinding`, `writeCheckRules`, and per-user claims. Conformance fixture: [`examples/p43-write-side/`](https://github.com/aoudadb/aoudadb.github.io/tree/main/examples/p43-write-side).
- **P42 catalog directory (operators).** Live catalog is `catalog.root.json` plus per-table shards. Opening a pre-P42 database migrates forward; there is no downgrade. Lazy catalog residency is the shipped default. [Storage](guides/storage.md).

## 0.1.10 — 2026-08-23

**BL-188 complete — named-query name identity.** Server **0.1.10**, `@aouda/client` **0.1.15**, `Aouda.Client` **0.1.10**, Studio **0.0.20** (pin `@aouda/client` **0.1.15**). See [Compatibility](clients/compatibility.md).

- **Breaking — named-query name identity (BL-188).** The unique schema name is the only identity across HTTP, WebSocket, both SDKs, Studio, and these docs. Execute/batch/subscribe send the name; omitting a name deletes the definition; codegen is types-only (optional Args/Row). Alias surface and `NAMED_QUERY_ALIAS_MISMATCH` are retired. [Named queries](guides/named-queries.md), [HTTP API v2.5](reference/http-api.md).
- **`firstPerKey` / `topNPerGroup` materialized queries (BL-187).** Schema apply and HTTP create. `firstPerKey` is MIN of `orderBy`, not arrival order. `topNPerGroup` maintains at most N rows per group; working set is in-memory (use a compact per-key source). A Top-N whose `sourceTable` is another materialized query (for example `latestPerKey`) follows that source incrementally. Query the result table by name. [Schema management](guides/schema-management.md#materialized-queries-in-the-schema-file), [Materialized queries](guides/materialized.md).
- **P38 — Freshness and replica consistency.** New [Freshness](guides/freshness.md) guide: one 42-hex consistency token (`AtLeast`, not `AsOf`), `GET /api/databases/{db}/token`, named-query alias `freshness`, SDK store (`consistencyTokenStore` / `IConsistencyTokenStore`). HTTP API v2.4: `X-Aouda-Token` / `?at_least=` (query wins), `TOKEN_*` / `FRESHNESS_*` errors, stream `token` alongside `version`, bulk-load commit field `walPosition` → `token`. **Breaking:** `MaxLagSeconds` is measured staleness, not lag-bytes ÷ 1 MB/s. Caveats are first-class: scale-out in-memory store (gate 13), clock skew, `w:1` → `TOKEN_EPOCH_SUPERSEDED`, MQ watermark, token volume leak, blocking `waitMs` (default 250), Hub CP-B4 not shipped. Default read preference remains `Primary`.
- **Local CLI testing for agents.** New [Local CLI testing (agents)](ai/local-cli-testing.md): throwaway `aouda start` recipe (unused ports, temp `--data-dir`, pin CLI, stop with `-s`), plus engine/CLI traps — `aouda start -h` boots on `:5000` into `./data`; data-plane executes named-query **names** (not `POST /query`); `CorsOrigins` is one string; schema `partitionKey` / `where.and` / `offset` cap; columnar bodies; keys returned once. [Direct client access](guides/direct-client-access.md) CORS example corrected from a JSON array to a string. Linked from [llms.txt](llms.txt), [AI quick start](ai/quick-start.md), and [AI Agents](ai/index.md).

## 0.1.8 — 2026-08-19

**Three adoption gaps closed.** Server **0.1.8**, `@aouda/client` **0.1.12**, `Aouda.Client` **0.1.8**, Studio **0.0.17** (pin unchanged). See [Compatibility](clients/compatibility.md).

- **Typed subscribe-by-hash (BL-173).** `client.namedQueries.subscribe(hash, args, { conflate })` and `NamedQueries.SubscribeAsync(hash, args, options)` — the data-plane's only streaming path no longer requires hand-rolled WebSocket frames. Returns the same subscription object as table subscribe, so `gap` resume, reconnect, `re_auth`, and `SLOW_CONSUMER` recovery are unchanged. [Named queries](guides/named-queries.md#subscribe-by-name).
- **Materialized queries in `aouda.schema.json` (BL-174).** Top-level `materializedQueries` map (`latestPerKey`, `aggregate`, `filter`) managed by `schema diff` / `apply` / `export`. **A present map is desired state and drops anything not listed; omitting it leaves MQs unmanaged.** [Schema management](guides/schema-management.md#materialized-queries-in-the-schema-file).
- **String and rounding functions (BL-175).** `ScalarExprNode` gains `type: "call"` with a closed allowlist — `upper`, `lower`, `trim`, `concat`, `substring`, `round`, `roundTo`, `cast` — plus `$upper` … `$cast` operators in the TypeScript `.update()` builder. Normalization can now move out of an ingest service. [Insert-time transforms](guides/insert-transforms.md#call--string-and-rounding-functions), [Bulk mutations](guides/bulk-mutations.md#string-and-rounding-operators).

**New:** [Adopting Aouda in an existing application](guides/adoption.md) — the P37 target architecture for an app that already has a frontend, a gateway, and services: which hops stop earning their keep, an honest SDK coverage table, what direct access does to subscription and quota capacity, and the order to migrate in.

**Corrected:** [Auth architecture](auth/architecture.md) Pattern B described the pre-P37 model — a browser holding `mk_anon_*` and running ad-hoc `table().execute()`. Both are now refused. It documents `mk_pub_*`, the data-plane listener, and named queries.

**Added:** `policy inspect` in Access-surface diff ("what would this user see?"), with a corrected `aouda.identities.json` example — `identities` is an object keyed by name, and grants require `dimension` + `partitionKey` + `accessLevel`. [Insert-time transforms](guides/insert-transforms.md) gains failure semantics: a failed check or unmatched `route` fails **the whole batch**, `route` must be exhaustive, and quarantine is a table plus a catch-all route rather than a built-in dead-letter path. [Client integration](auth/client-integration.md) key tables now list `mk_pub_`.

## 0.1.7 — 2026-08-19

Public docs for **P37 Direct Client Access**: named queries (execute, batch, subscribe-by-hash, codegen), data-plane listener and `mk_pub_*`, insert-time transforms, access-surface diff (`aouda schema diff --access`), and the division-of-responsibility guide. HTTP API v2.3 documents `snapshot_complete`, `gap`, `re_auth`, `values_skipped`, and the credential/listener matrix. OAuth authorization-code + PKCE is **not** documented as available.

Guides: [Named queries](guides/named-queries.md), [Direct client access](guides/direct-client-access.md), [Division of responsibility](guides/division-of-responsibility.md), [Insert-time transforms](guides/insert-transforms.md), Access-surface diff, [HTTP API](reference/http-api.md). Server **0.1.7**, `@aouda/client` **0.1.11**, Studio **0.0.17**. See [Compatibility](clients/compatibility.md).

---

## 0.1.6 — 2026-08-13

Server **0.1.6** treats `MaxTotalRamBytes` as a process RSS ceiling (default ~70% of detected RAM), keeps the write-ahead log bounded, and refuses over-budget ingest with HTTP 503 + `Retry-After`. Studio **0.0.16** shows RSS vs governed budget, reclaimable WAL, and quarantined databases. See [Sizing](guides/sizing.md), [Write durability](guides/write-durability.md), and [Compatibility](clients/compatibility.md).

---

## ✅ P0 — Core Bootstrap (Completed)

**Date:** 2025-Q1
**Scope:** Engine foundations, encoding, and columnar persistence.

### Highlights
- Introduced **typed identifiers**: `TableId`, `ColumnId`, `SegmentId`, `RowId`, `CommitId`.
- Implemented **encoder framework** (`IEncoder`, `IStringEncoder`) with versioning.
- Added numeric encoders:
  - `Int32DeltaBitpackEncoder`
  - `Int64DeltaBitpackEncoder`
  - `GorillaDoubleEncoder`
- Added `StringDictEncoder` with dictionary compression and varint encoding.
- Created **Page system** (`PageMeta`, `PageStats`, `PageAddress`) with CRC validation.
- Built **FilePageStore** with append-only persistence and page indexing.
- Implemented **QueryEngine v0** (projection, filter, aggregation primitives).
- Established **TableDef**, **ColumnDef**, and schema catalog foundations.

### Result
Aouda became capable of ingesting, encoding, and reading columnar pages fully in-memory and on-disk.

📄 *See also:* [P0-COMPLETION.md](https://github.com/aoudadb/aouda/blob/main/docs/tasks/P0-COMPLETION.md)

---

## ✅ P1 — Durability & Recovery (Completed)

**Date:** 2025-Q3
**Scope:** Write-ahead logging, hybrid row buffering, compaction, and crash recovery.

### Highlights
- Added **Write-Ahead Log (WAL)** with frame-based append and CRC validation.
- Implemented **WalSegmentWriter** and **WalReplayer** for safe crash recovery.
- Introduced **Hybrid Row Area (HRA)** for in-memory, row-oriented buffering.
- Integrated **HRA snapshotting** into QueryEngine to unify query visibility across memory and disk.
- Added **CompactionWorker** and **RetentionManager** for background flushing and pruning.
- Introduced **Checkpoint system** ensuring consistency between WAL and column pages.
- All major recovery and durability tests now pass, including torn WAL detection.

### Result
Aouda now provides full **durable write semantics** — all data survives process restarts, and WAL replay guarantees correctness.

📄 *See also:* [P1-COMPLETION.md](https://github.com/aoudadb/aouda/blob/main/docs/tasks/P1-COMPLETION.md)


---

## Historical notes

Versioned releases above are the public record. Engine phases P0–P37 are complete;
see the engine [ROADMAP](https://github.com/aoudadb/aouda/blob/main/docs/ROADMAP.md)
and [CHANGELOG](https://github.com/aoudadb/aouda/blob/main/docs/CHANGELOG.md).
The 2025 P0–P4 “in progress / planned” narrative that used to live here is not current.

