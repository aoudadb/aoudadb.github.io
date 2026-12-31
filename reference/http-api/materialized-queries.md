---
title: "HTTP API: materialized queries"
parent: "HTTP API"
grand_parent: "Reference"
nav_order: 7
---

Part of the [HTTP API reference](../http-api.md): Creating, refreshing and reading the status of a materialized query.

### Materialized query endpoints

Base path: `/api/databases/{db}/materialized-queries`

| Method | Path | Auth (when DB auth enabled) | Description |
|--------|------|------------------------------|-------------|
| GET | `/` | Read | List all materialized queries (array of status objects). `?atLeast=<token>` (a consistency token — a refresh's, a write's): each status then carries `covered`, whether the query is covered for that token ([Status response](#status-response-get-apidatabasesdbmaterialized-queriesname)). A malformed token is `400 TOKEN_MALFORMED`, another database's `400 TOKEN_FOREIGN_DATABASE`, one of a superseded epoch `409 TOKEN_EPOCH_SUPERSEDED`. It does not wait: poll it. |
| GET | `/{name}` | Read | Status for one query; `404` if missing. |
| POST | `/` | Admin | Create a query. Body below. `204 No Content` on success. (**BL-884, 0.3.0**) A create whose first build is refused for capacity (memory, or a full WAL) still answers `204`: the definition is durable, the query exists **behind** (`current: false`) and is built once there is room. It used to answer `503` and leave the query in `Error`, so the retry was refused as "already exists". So does a create whose request is cancelled once its query is built and published — the request timeout (`Aouda:RequestTimeoutMs`, 30 s by default) cutting the second build a create runs when a commit raced its first: the query exists, readable, and its heal brings that commit in. It used to be left in `Error` behind a `504`, and the retry was refused as "already exists". A create whose answer never arrived (the connection dropped) may have created the query: a retry answers `409`; read its status. **A create longer than its request answers `202` and builds on.** The query's first build runs on the server from the moment the query is registered, not under the request: the route waits for it up to its own window (`Aouda:MaterializedQueries:CreateAwaitTimeout`, 20 s by default) and answers `204` when the query is built, or **`202 Accepted`** `{ "status": "building" }` when its build goes on — the query exists, reads `state` `0` (`Building`) until it publishes `1` (`Ready`), or `3` (`Error`, with its message) if its build fails; poll its status. Neither the request's timeout nor a client that goes away stops the build; the server's shutdown (or the database's detach) does, and the query is built at the next start. A request that ends before the query is registered (still being validated) creates nothing, so its `504` is true. The route has its own request timeout (the window plus 30 s), as `:refresh` has. Before, the whole first build ran under the request: a create whose build took longer than the request timeout (30 s) was answered `504 REQUEST_TIMEOUT` ("applied nothing") for a query it left in `Error`, and the retry was refused `409` "already exists". |
| DELETE | `/{name}` | Admin | Drop query and storage; `204` on success. |
| POST | `/{name}/query` | — | **Retired** (`404`): it returned the whole result in one body, with no `limit` and no cursor. Read a result with [`POST …/query`](databases-and-queries.md#post-apidatabasesdbquery) and `"from": { "table": "<name>" }`, a page at a time. |
| POST | `:refresh` | Admin | **Pooled refresh (BL-474)**: rebuild several queries, decoding each shared source table **once**. Select with `sourceTable` (optionally `staleOnly`) **or** `names` — exactly one of the two. Returns per-name outcomes; see below. |
| POST | `/{name}:refresh` | Admin | Trigger a full rebuild of the MQ result table (shadow-build pattern). Both answers carry **`token`**: the database's position when the server accepted the refresh. `await: true` waits up to the server window (`Aouda:MaterializedQueries:RefreshAwaitTimeout`, default 120s — see below) for the rebuild **and then until the query is covered for that token** (until this train: until the rebuild returned): **200** `{ "status": "complete", "token": "…", "refreshId": "…" }` when it is, **202** `{ "status": "scheduled", "token": "…", "refreshId": "…" }` on timeout (refresh **keeps running**; wait for the token with `GET …?atLeast=` — a query that covered the token before the refresh stays covered while the rebuild runs, so `covered: true` there does not say the rebuild finished: for that, wait for the refresh's own record, below). Both answers carry **`refreshId`**, this refresh's own id: the query's status lists its outcome under it (`refreshes`, below) — `pending` until its work has ended, then `complete`, `failed` with **its own** failure, or `refused`. Follow your id, not the query's state: another refresh of the same query, failing or still queued, says nothing about yours. A refresh that ends `failed` ends the wait (`200`; its record says why — a refresh whose own rebuild failed answered `500 INTERNAL_ERROR` until this train, and so did one with another refresh of the query queued behind it). While you wait after a `202`, a query you refreshed out of `Error` reads `state` `3` until its rebuild starts, beside your record's `pending`: that is its old error, not your refresh's outcome — keep waiting. `await: false` is fire-and-forget **202** `scheduled` with the token and the id. Body `{ "await": true, "waitMs": n }`: the longest **you** wait — the server waits the shorter of `waitMs` and its own window, so its `200` or `202` reaches a client whose own deadline is `waitMs` plus a margin; omitted, the server's window alone; `0` answers `202` at once; negative is `400 INVALID_REQUEST`; ignored with `await: false`. Send it whenever your HTTP client's timeout is under the server's window (the C# client sends its `RefreshAwaitTimeout`, 120 s, and waits that plus 30 s; until this train it cut an awaited refresh at its 30 s request timeout and threw though the refresh went on). Result table is readable with stale data throughout. A **202 never cancels the rebuild**, regardless of why the wait ended. |

**Who may read a result (**BL-1464, 0.16.0**).** On `POST …/query` naming it, the caller needs a `read` statement on `<db>/table/<name>`, the result's own name, and gets the rows its `where` admits; statements on the source table play no part ([Who may read a result](../../guides/materialized.md#232-who-may-read-a-result-its-own-statements)). An unconditional statement on a result other statements restrict is audited as a `/query` read (`operation` `query`); the `materialized-query` operation was the retired route's.

#### Create body: a query spec

`POST /api/databases/{db}/materialized-queries` takes the **query spec** the result is the answer of — not a type and a config:

| Member | Type | Meaning |
|--------|------|---------|
| `name` | string | Required. Unique. It is the result table's name, so it follows the [table-name rule](tables.md#table-names), and it may not start with `_` or exceed 100 characters. A name that breaks either is `400 INVALID_REQUEST` and nothing is created; a retry answers the same (**BL-1468, 0.14.0; breaking**) |
| `spec` | `QuerySpec` | Required. `database` is required in it and must equal the path's (`400 INVALID_REQUEST` at `/spec/database` otherwise). It is held to the `Maintainable` restriction ([Restrictions per surface](databases-and-queries.md#restrictions-per-surface)): one source, no `joins`, `having`, `distinct`, `orderBy`, `offset`, `limit`, `after`, `params` or `now()`, and a shape the server can maintain. The server **derives the kind of result from the spec's shape** and the source from `from.table`; nothing of either is sent |
| `window` | `{ "keep", "column"? }` | Optional (**Horizon, 0.5.0**). Keep only the result's groups whose window column lies within `keep` of the server's clock; older ones are computed from the source on read. Only an Aggregate with a time bucket (`dateTrunc` of `minute`, `hour`, `day` or `week`) or a TopNPerGroup grouped by a time column takes one; `keep` is a whole number of `m` / `h` / `d` / `w` and a whole multiple of the bucket; `column` names the bucket's output when there is more than one, and is required on a TopNPerGroup. Every other spec — a Filter, a LatestPerKey or FirstPerKey, no bucket, a month or year bucket, a source with retention — is `400` naming its reason, and nothing is created. Omitted: an unbounded query. See [Materialized Queries](../../guides/materialized.md#windows) |
| `currency` | string | Optional (**Lead S27b, 0.6.0**). How the result is kept: `"current"` (omitted: the default — maintained off each commit) or `"rebuild"` — never maintained incrementally: a change to a source leaves it behind (`current: false`, `isStale: true`, never routed to) until it is rebuilt, once its sources have been quiet for a moment (2 s), after a bulk load into them, or on `:refresh`. A token read (`?at_least=`) waits for the rebuild — give it a `waitMs` above the quiet period. Part of the definition: a change of level is a drop and a create. Any other name is a `400` naming the two |

The shapes, and the kind each one derives:

| The spec is | Kind | Golden |
|---|---|---|
| `where` + `select` of columns | Filter | `mq-filter` |
| `group.by` of columns or `dateTrunc(minute … year, column)` + `aggregates` among `count`, `sum`, `min`, `max`, `avg`, `first`, `last` over columns (`first` / `last` ordered by one column) | Aggregate | `mq-aggregate` |
| `group.by` of columns + `pick` with `n` 1, ordered by one column, descending | LatestPerKey | `mq-latest-per-key` |
| the same, ascending | FirstPerKey | `mq-first-per-key` |
| `pick` with `n` above 1, or with no `by`, ordered by one column | TopNPerGroup | `mq-top-n-per-group` |

A spec of another shape — a `join`, a `having`, a `distinct`, a page, an order, an aggregate of another name, or a group key of a `Decimal` column wider than 18 digits where it would be the result's key — is refused `400 QUERY_SHAPE_NOT_MAINTAINABLE`, `path` at the first member that is not maintainable. The spec's own refusals (an unknown column, a retired member, a type that does not fit) are answered at `/spec/…`; a `select` that is `[]` is `400 INVALID_REQUEST` at `/spec/select` (*needs at least 1 item*): leave `select` out to carry every column (since 0.20.0: the .NET engine's typed creates, which could store an empty list, now refuse it too — [Materialized queries](../../guides/materialized.md#defining-a-materialized-query)). `204` on success, with no body; `202` `{ "status": "building" }` when the query is created and its first build is still running past the route's window (the table above).

A definition the build cannot build — one that carries a `Vector` column (selects it, or keeps the whole row of a source that has one), or groups by more than 64 parts — is refused `400 INVALID_REQUEST`, *Materialized query '<name>' cannot be built: <reason>.*, and nothing is created. Before, a `Vector` column failed the query's first build, after it was created ([Materialized queries §2.11b](../../guides/materialized.md#211b-what-a-rebuild-costs-and-what-bounds-it)).

(ADR 0077 `D-4`) **A result's column types are the spec's output types.** A `sum` of a decimal is a `Decimal(38,s)` column, and so is its `_sum_x`; `min`, `max`, `first` and `last` keep the input's type; a float `sum` over a NaN holds NaN. A group key of a `Decimal(p > 18, s)` column is not maintainable in an Aggregate result or a `latestPerKey` / `firstPerKey` result that is not windowed (its result is keyed by its groups, and a wide value is never a key: `QUERY_SHAPE_NOT_MAINTAINABLE` at `/spec/group/by/<i>`); a `topNPerGroup`, a windowed per-key pick included, grouped by one is maintained (it is keyed by its source).

<!-- golden: mq-latest-per-key -->
```json
{
  "name": "latest_per_key",
  "spec": {
    "database": "shop",
    "from": { "table": "orders" },
    "group": {
      "by": [ { "expr": { "type": "colRef", "col": "customerId" } } ],
      "pick": { "orderBy": [ { "expr": { "type": "colRef", "col": "placedAt" }, "descending": true } ], "n": 1 }
    },
    "select": [
      { "expr": { "type": "colRef", "col": "id" } },
      { "expr": { "type": "colRef", "col": "customerId" } },
      { "expr": { "type": "colRef", "col": "amount" } }
    ]
  }
}
```

<!-- golden: refuse-not-maintainable -->
```json
{
  "error": "A materialized query cannot maintain 'joins' yet (BL-010).",
  "code": "QUERY_SHAPE_NOT_MAINTAINABLE",
  "path": "/spec/joins"
}
```

The members of the earlier create body — `sourceTable`, `type`, `config`, `configJson`, `version` — are refused `400 QUERY_FORM_RETIRED` by name (`path` at the member, a message that says to send `spec`); a member the body never had is `REQUEST_MEMBER_UNKNOWN`:

<!-- golden: refuse-form-retired-mq-config -->
```json
{
  "error": "'sourceTable' belongs to the materialized-query shape retired in protocol 4; send 'spec' (ADR 0076).",
  "code": "QUERY_FORM_RETIRED",
  "path": "/sourceTable"
}
```

**The result's columns are fixed when the query is created** (the maintainer's decision `Q3-Q4`). A `filter`, `latestPerKey`, `firstPerKey` or `topNPerGroup` written with no `select` carries every visible column of its source: the list is filled in at create, in the source's order, and stored with the query, so `GET` shows it as the expanded `select` and a declaration with no `select` is no change against it. What a later change of the source does to a result:

| Change of the source | The result |
|---|---|
| A column **added** | Never reaches the result: its list is fixed |
| A carried column's **type** changed | The result follows: it is rebuilt to the new type and answers `409 MATERIALIZED_QUERY_RESULT_SCHEMA_STALE` until the rebuild publishes — retry |
| A column the result **only carries** dropped | The result loses it: its list is rewritten without the column (so are the lists of results built on it) and it is rebuilt, `409 MATERIALIZED_QUERY_RESULT_SCHEMA_STALE` until it publishes |
| A column the definition **uses** dropped | The drop is **refused**, `409 COLUMN_DROP_REFERENCED`, naming each query; nothing changes. A use is a key or the source's key, a filter predicate, a group key, an aggregate's input, a `first` / `last` order or tie column, a `pick`'s order or tie column, a window column; a drop that would leave the result no output column is refused too |
| A column the definition **names** renamed | Refused, `409 COLUMN_RENAME_REFERENCED`, as before: a rename does not follow |

**Reading the result.** The result is a table named as the query. Read it through [`POST …/query`](databases-and-queries.md#post-apidatabasesdbquery) with `"from": { "table": "<the query's name>" }` and any `where`, `orderBy`, `limit` and `after` — a result is read with its own order, and paged when read (since 0.20.0: its own route, which answered it whole, is retired). While a result is being rebuilt to follow a change of its source (a carried column dropped or retyped, above), the read answers **`409 MATERIALIZED_QUERY_RESULT_SCHEMA_STALE`** (retry once the rebuild has published; a process that stops first rebuilds it at the next open); its `path` is the source's `table` (`/from/table`, `/joins/0/source/table`).

<!-- golden: refuse-result-schema-stale -->
```json
{
  "error": "The materialized result 'filter' is being rebuilt to a new schema; retry when it is current.",
  "code": "MATERIALIZED_QUERY_RESULT_SCHEMA_STALE",
  "path": "/from/table"
}
```

> **BL-419 (0.1.22).** Before this fix, `:refresh` sat under the server's global 30s
> `Aouda:RequestTimeoutMs` default like every other endpoint, and that ambient deadline started
> *before* — and could preempt — the endpoint's own `RefreshAwaitTimeout` wait (30s at the time, so
> the two raced and the ambient one, being first in the pipeline, always won). The preempted
> response could come back with an empty body on a success status. `:refresh` now carries its own
> request-timeout policy derived from `RefreshAwaitTimeout` (`+30s` grace) so the ambient default
> can never again race it, and a success response always carries the body it advertises.
> Every `:refresh` success carries its `token` and `refreshId`; the clients
> refuse an answer without them (an empty `202` included) rather than read it as `"scheduled"`.
> The same train also raises `Aouda:MaterializedQueries:RefreshAwaitTimeout`'s default from 30s to
> **120s** — `202 scheduled` was the normal answer for any MQ worth materializing at 30s, which
> surprised every caller. Non-positive values still skip the wait and return `202` immediately (the
> rebuild still runs).

### Pooled refresh: `POST /api/databases/{db}/materialized-queries:refresh`

Queries over one source table are built from a **single traversal** of it, so three OHLC rollups over
`EquityTrade` decode it once between them rather than three times. Use this instead of calling
`{name}:refresh` once per query.

> With `postLoadMqBehavior: "auto"` (the default) a bulk load already brings its affected
> queries current — after its commit, in the background (**WorkloadCore S09, 0.3.0**) — do not refresh at all. Pooled refresh is for the case where you
> loaded with `"skip"` deliberately.

**Request:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `sourceTable` | string? | one of | Refresh every materialized query over this table. |
| `names` | string[]? | one of | Explicit list. An unknown name is a `404`. |
| `staleOnly` | bool? | no | With `sourceTable`: restrict to queries a `postLoadMqBehavior: "skip"` load (or anything else) left stale. `400` without `sourceTable`. |
| `await` | bool? | no | Same semantics, same window and the same BL-419 guarantees as `{name}:refresh`: waits until every query is covered for the answer's `token` (or ended in `Error`). Default `false`. |
| `waitMs` | int? | no | As on `{name}:refresh`: with `await: true`, the longest the server waits — the shorter of it and `RefreshAwaitTimeout`. `0` answers `202` at once; negative is `400 INVALID_REQUEST`. |

Supplying both `names` and `sourceTable`, or neither, is a `400` naming the conflict.

**Response** — `200` when an `await: true` wait completed, `202` when it is still running:

```json
{
  "status": "complete",
  "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213",
  "refreshId": "9f0c2d4e5a6b4c7d8e9f0a1b2c3d4e5f",
  "sourceGroups": 1,
  "results": [
    { "name": "EquityTradeOhlc1H", "state": 1, "covered": true },
    { "name": "EquityTradeOhlc1M", "state": 3, "error": "Source table 'EquityTrade' column 'Px' was not found …", "covered": false }
  ]
}
```

| Field | Description |
|-------|-------------|
| `status` | `complete` (200) or `scheduled` (202), same vocabulary as `{name}:refresh`. On `scheduled`, `results` lists what was scheduled, not outcomes: the queries the call selected and recorded its `refreshId` on — with `staleOnly`, selected once at acceptance. The source tables are rebuilt one after another, so a query of a later one that was in `Error` still reads `state` `3` until its table's turn — in `results`, and in its status, where the call's own record (its `refreshId`, below) stands `pending` beside it. Both answers carry **`refreshId`**: the call's own id, under which every query it names lists this call's outcome for it (`refreshes`). |
| `token` | The database's position when the refresh was accepted. **Wait for it** — `GET …/materialized-queries?atLeast=<token>` until every query you refreshed says `covered: true` — not for every query to read `current: true` in one poll, which a live writer can make false at any moment. |
| `results[].covered` | On `complete`: whether that query is covered for `token` (`false` for one in `Error`). |
| `sourceGroups` | Source tables traversed. `results.length / sourceGroups` is what the pooled call saved over calling `{name}:refresh` per query. |
| `results[].state` | Raw `MaterializedQueryState`: `0` Building, `1` Ready, `2` Rebuilding, `3` Error — the same encoding `GET /{name}` uses. |
| `results[].error` | Why that query is not `Ready`; absent when it is. |

**A per-query failure is reported, not thrown.** One query that exceeded its memory budget appears as
`state: 3` with its message while its siblings appear as `state: 1`, and the response is still
`200`/`202` — the request was carried out. Check `results`, not the status code. A genuine capacity
refusal (the server could not start the work at all) is `503` with `Retry-After`, as elsewhere.

**Authorization** is `Alter`, as on `{name}:refresh`. With `sourceTable` the check is scoped to that
table, so a caller with no grant on it can neither refresh nor enumerate its materialized queries.

**Create body.** A materialized query is created from a query spec: `{ "name", "spec", "window"?, "currency"? }` — see [Create body: a query spec](#create-body-a-query-spec). The members of the earlier body (`sourceTable`, `type`, `config`, `configJson`, `version`) are `400 QUERY_FORM_RETIRED`.

**Query response** (`POST .../query`) — column arrays (**Lead S12, 0.6.0; breaking**: it was `"rows": [{…}]`, one object per
row):

```json
{
  "columns": ["col1", "col2"],
  "data": [[1, 2], ["a", "b"]],
  "rowCount": 2,
  "stats": {
    "rowsScanned": 2,
    "rowsReturned": 2,
    "executionMs": 0.42
  },
  "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213"
}
```

`data` holds one array per entry of `columns`, each `rowCount` long; row *i* is index *i* of every array. `columns` are the result
table's public columns in their declared order (its maintenance columns are never shown), and an empty result still names them.
Unlike `POST …/query` there is no `types` array.

`token` is the MQ **maintenance watermark** (the source position the MQ has incorporated), not this node's WAL offset. Token-bearing MQ reads wait on that watermark. GET list/status objects include the same field. It is the query's `coveredThrough`: a position the result is proven to hold every change through, which for a query over another query's result is no longer ahead of base writes the query it is built on has not applied.

(**Horizon, 0.5.0**) On a windowed query, the answer is complete for any range, and `stats.windowCompletionRows` counts the
source rows read to compute the part below its horizon (omitted when nothing was computed), as on `POST …/query`.

### Status response: `GET /api/databases/{db}/materialized-queries/{name}`

The list route returns an array of the same object.

```json
{
  "name": "EquityTradeOhlc1M",
  "sourceTable": "EquityTrade",
  "type": 3,
  "state": 1,
  "rowCount": 41200,
  "createdUtc": "2026-09-19T08:14:02.0000000Z",
  "lastUpdatedUtc": "2026-09-19T09:41:55.0000000Z",
  "currentLagMs": null,
  "rebuildProgress": null,
  "errorMessage": null,
  "amplification": {
    "sourceRowsIngested": 1000000,
    "keysPlanned": 1000000,
    "priorRowsRead": 958800,
    "applies": 512,
    "resultRowsUpserted": 1000000,
    "resultRowsDeleted": 0,
    "rebuildSourceRowsScanned": 0,
    "rebuildSourceRowsInWindow": 0,
    "rebuildResultRowsWritten": 0,
    "sourceColumnsDecoded": 12000000,
    "sourceColumnsDeclared": 3000000,
    "resultRowsWritten": 1000000,
    "writeAmplification": 1.0,
    "readAmplification": 4.0,
    "isEmpty": false
  },
  "rebuilds": { "total": 2, "byCause": { "create": 1, "skipLoad": 1 }, "inLast30Minutes": 1, "restartsFromRowZero": 0 },
  "lastRebuild": { "cause": "skipLoad", "startedUtc": "2026-09-19T09:40:11.0000000Z", "publishedUtc": "2026-09-19T09:40:52.0000000Z" },
  "current": true,
  "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213",
  "coveredThrough": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213",
  "currency": "current"
}
```

That is a query that is current. One that is behind also has `isStale`, `staleReason` and `stalenessMs`; a member the table below calls
omitted is not sent as `null` or `false`.

| Field | Type | Description |
|---|---|---|
| `type` | integer | Raw `MaterializedQueryType` enum value (`1` latestPerKey, `2` firstPerKey, `3` aggregate, `4` filter, `5` topNPerGroup). **No `JsonStringEnumConverter` is registered anywhere in the server**, so this is an integer on every enum on every route. |
| `state` | integer | Raw `MaterializedQueryState` enum value (`Building`, `Ready`, `Rebuilding`, `Error`). |
| `rowCount` | integer | Rows currently in the result table. |
| `currentLagMs` | integer? | **How long this query has been behind without a break**, in whole milliseconds; `null` exactly when `isStale` is not `true`. Always sent. It takes the place of `currentLag`, a .NET `TimeSpan` string (`"00:01:30"`), which is **removed**. See the honesty note below (**BL-642, 0.1.38**). |
| `rebuildProgress` | number? | `0.0`–`1.0` while `Building` or `Rebuilding`; `null` otherwise. A real fraction: the source rows the rebuild has read over the rows it estimated it would read before its scan, from the source's statistics (the query's window or filter applied; nothing is read for the estimate, so a row group the statistics cannot decide counts whole and a `filter` query may end below `1.0`), held so it never moves back while one attempt runs. Every attempt starts again from `0`: a rebuild retried after it was refused, or one whose resume point did not hold and that reads its source from the first row, rises from `0` again, and one resumed from its resume point counts only the rows it reads this time, so it ends below `1.0`. It was `0` for the whole of every rebuild. `0` while the estimate is not known. |
| `refreshes` | array? | **The query's recent refreshes, each by its own id**: `[{ "id", "outcome", "error"? }]`, one per `{name}:refresh` or pooled `:refresh` naming the query, in the order they were accepted. `id` is the `refreshId` its answer carried (opaque). `outcome` is `pending` (accepted; its rebuild is queued — behind a rebuild of its source, or behind the pooled refresh's earlier source tables — or running), then `complete` (its rebuild published), `failed` (its rebuild failed, or the refresh failed before it touched the query: `error` is **that refresh's** failure, not the query's current `errorMessage`) or `refused` (refused for memory, the WAL or the heap: it did not happen; the server rebuilds the query later on its own; `error` says why). A query refreshed out of `Error` reads `state` `3` until its rebuild starts: beside your record's `pending` that is its old error, not your refresh's outcome. Once your record has ended, an `Error` is final for you. **Bounded:** the 16 most recently ended records are kept, the one that ended longest ago dropped first; a `pending` one is never dropped. Kept in memory only: none after a restart, and a wait whose record is gone reads the query's `state`. **Omitted** when there is none. |
| `isStale` / `staleReason` | boolean / string? | **The result is readable but is not current**, and why. **Omitted** when it is current. See below. |
| `repair` | object? | **The holes the query owes, summarised** — its repair ledger: an update lost past the maintenance backlog's bound, an apply that failed part-way, a change it could not apply exactly, a commit no memory grant could hold, a `"skip"` load, a query it is built on that is behind, and so on. **Omitted** when it owes none, and on a query that is not `isStale`. `scope` is the coarsest hole's: `"keys"` (some of its groups — a lost or failed update records the groups the commit touched), `"partitions"` (every group of some partition values of its source) or `"whole"` (all of it); `holes` is how many there are; `groupsUnderRepair` (only with `"keys"`) the distinct groups under repair; `partitionsUnderRepair` (only with `"partitions"`) the distinct partition values. The ledger is bounded, and coarsens rather than forgets: past 4,096 groups its groups become their source partition values (when the query groups by its source's plain partition columns) or the whole query, past 256 partition values or 256 holes the whole query. A `filter` query's hole is its source rows' primary keys (`"whole"` over a source without one). A query with a `repair` is `isStale` and not `current`; a `"keys"` or `"partitions"` repair is healed by reading those groups (see `repairs`), a `"whole"` one by a whole-query rebuild. Kept in memory on each node — a replica's ledger is its own. |
| `pendingDeferredJobs` | integer | (**BatchFirst S09, 0.1.40**) How many committed bulk loads this query has not yet incorporated because they are waiting for its table's deferred pass (an `"auto"` load folded by the pass — held while its table goes on loading, **LoadSpeed M.3, 0.4.0**; **WorkloadCore S10, 0.3.0**: every load but a `"skip"` one; until the 0.4.0 also a `"deferred"` load). `0` when none; absent on older servers. While it is above zero the query is also `isStale` (behind) and not `current`, with a `staleReason` like "2 bulk load(s) into its source are pending the table's pass…"; it is owed work, not holed, so `staleOnly` does not select it and `currentLagMs` counts from the oldest owed load's commit (**WorkloadCore S10**). `:refresh` of the query runs the table's pass at once. |
| `stalenessMs` | integer? | (**ColumnarMerge S01, 0.2.0**) **How old the oldest change this result does not yet reflect is**, in milliseconds: a queued insert or update, an unfinished bulk-load publish, a deferred load waiting for its pass, or the hole a lost update left. **Omitted** when the result reflects every commit it has been given (read absent as `0`, on older servers too). This is the number a freshness target means — see below. |
| `current` | boolean | (**WorkloadCore, 0.3.0**) **Whether the result is current for a reader starting now** — the one rule the server uses to route a source-table read to this result and to decide whether a consistency token is covered by it: no lost update (`isStale` for that reason), nothing queued or in flight for it or for a query it is built on (an incremental update, a bulk-load publish, a load past its commit point), no commit to its source still being routed, and its frontier (`token`) at the WAL head. `false` on older servers. It can be `true` while `state` is `Rebuilding` (a `:refresh` of a query that was current, while nothing has been written to the database since it was last proven current: no proof runs while it rebuilds, so any newer write, to any table, makes it `false` until the rebuild publishes): the result it had published is the one read until the rebuild publishes. The rebuild's own writes count too: it commits the rows it builds into a private table before it publishes, so `current` is `true` at most until then, and for the rest of the rebuild it is `false` and a read of the source goes to the table. A token covered before the `:refresh` stays covered (`coveredThrough`). |
| `coveredThrough` | string? | **The position through which the result is proven to hold every source change**, on its whole chain of queries, as a consistency token. It only rises, except that a bulk load committing into a source on the query's chain lowers it below the load's position (a frameless load has no position of its own). The query is **covered for a token `T`** exactly when it is `Ready`, has no `repair`, and `coveredThrough` is at or past `T` — and once covered, it **stays covered while no hole opens**, however many newer commits arrive (a commit in flight no longer makes an older token uncovered). `Rebuilding` counts as `Ready` here when the query had published a result before the rebuild (a `:refresh`): `coveredThrough` does not move while it rebuilds, and that result is the one read until the new one replaces it, so a token covered before the `:refresh` stays covered through it; a first build, or a rebuild out of `Error`, covers no token. **The exception is `currency: "rebuild"`**: every commit to its source opens a hole, so such a query is covered for no token from a commit until a rebuild that no commit interrupted publishes. A hole makes it covered for no token until repaired, and so does a bulk load into a source on its chain that has committed and whose rows are not yet in the result, until they are; a hole does not lower `coveredThrough`. A commit at or below `T` that is not yet routed to the query (a delete's frames written, its change not yet routed) holds it below `T`. For a query over another query's result it is in the positions of the base tables' writes. Omitted before the first proof, and always on a secondary: there a result is covered as far as the frontier its last settled moment read, capped by the position the replica holds the log's history for, which is not this field's position (on a primary it can be past the frontier, by frames that concern no query). Ask a secondary with `?atLeast=` or a token-bearing read, which apply that node's rule. This is what a refresh's `token` is waited for against (`?atLeast=`), and what a token-bearing read of the result is judged by. |
| `covered` | boolean? | Only with the list's `?atLeast=<token>`: whether the query is covered for that token. |
| `frontierLagBytes` | integer? | (**WorkloadCore, 0.3.0**) How many WAL bytes the query's frontier is behind the head ( measured from `coveredThrough`). **Omitted** whenever the query is `current`: the frontier can sit below the head by frames that concern no query. A size, not a position: positions are only ever on the wire as tokens. |
| `amplification` | object? | Per-query write- and read-amplification. **Omitted** when the query has neither ingested nor scanned anything — treat absent as "no data yet", not as zero. Read by both SDKs (`MaterializedQueryInfo.Amplification`, `MaterializedQueryStatus.amplification`). |
| `rebuilds` | object? | **The query's whole rebuilds since the server started, by why**: `total`, `byCause` (each cause below with its count; a cause with none is absent), `inLast30Minutes` (every whole rebuild started in the last thirty minutes; a rebuild that resumed from its resume point is not in it, **0.20.0**. The health check's rebuild loop counts only those the engine started on its own, not a `create`, `refresh` or `skipLoad`, so its number can be lower than this one, **0.20.0**) and `restartsFromRowZero` (rebuilds that ran again from the first row because their resume point was invalid — a segment changed or compacted under them, rows added in the range of a segment read in key order, a definition, window or retention cut that moved, or a resume point written by another version; not counted again in `total`; a batch build's resume point, counted when it had read anything). **Omitted** before the first. Not persisted: a restart zeroes it. |
| `lastRebuild` | object? | The last whole rebuild: its `cause`, `startedUtc` and, once it published, `publishedUtc`. **Omitted** before the first. |
| `repairs` | object? | Repairs of some groups rather than the whole query: `started`, and how each started repair ended — `published`, `gaveBack` (it gave its memory grant back to an apply of the same lanes that was waiting for room, and was asked again once that apply's wait ended; or the log refused its publish above its line, and it was asked again once the log was below it; or the groups it read needed more memory than its grant could grow to, and it was asked again for that much; or the scan it shared with other queries' repairs passed a repair's bound, and it was asked again on a scan of its own), `deferred` (a bulk load owns the query now: the load's pass folds its rows and the repair is asked again after it) and `abandoned` (it failed, or could not publish: the query is healed by a whole rebuild); `started` is their sum, plus one while a repair runs. Then `groupsRepaired` (the groups a repair published, or the partition values of a repair by partition) and `rowsRead`. **Omitted** while none has run. A `started` that keeps rising with `gaveBack` beside it is a repair waiting for memory behind an apply (or for the log), not a stuck one — it does not read the source again while it waits; each end is also a line in the `Aouda.MaterializedQueries` log category, written whenever its `RepairStarted` line was. A hole of groups or partition values is repaired by reading those groups, for every query type (a `filter` query's by its source's primary key; not over a source with retention, a `filter` source without a primary key, or a `topNPerGroup` query that keeps its groups resident); a whole hole is healed by a whole rebuild. |
| `applies` | object? | What its incremental applies' memory did: `waited` (applies whose memory grant waited at all), `waitMsTotal`, `waitMsMax`, `overdrawBytes` and `overdrawMaxBytes` (what their reads held past their share of the grant — the grant less the apply's batch and the result rows it writes back — the estimate's error, never refused), `walWaits` (an apply that waited for the log and ran again) and `refusedForCapacity` (an apply that failed for capacity anyway: `0` by design). **Omitted** while all are `0`. |
| `token` | string? | The query's **frontier** (**WorkloadCore, 0.3.0**; the maintenance watermark before): the WAL position its result incorporates, encoded as a consistency token. A position to wait for, not a claim that the result is current — `current` is the claim. The same position as `coveredThrough` on a primary or a standalone server (it was the raw frontier, which for a query over another query's result could run ahead of base writes not yet applied). On a replica it is no higher than the position the replica has applied and holds the log's history for, as every token a replica returns (a read's, a subscription's snapshot or change). |
| `window` | object? | (**Horizon, 0.5.0**) The query's window as declared — `{ "keep": "7d" }`, with `column` when one was named. Absent for an unbounded query. |
| `horizon` | string? | (**Horizon, 0.5.0**) The result's current horizon (UTC): groups at or after it are stored, older ones are computed from the source on read. It follows the server's clock minus `keep` on the query's bucket, is persisted before any reader sees it, and never moves back. Absent without a window. |
| `currency` | string | (**Lead S27b, 0.6.0**) The query's currency as declared: `"current"` or `"rebuild"`. Always present. A `rebuild` query a change has left behind reads `current: false` and `isStale: true`, with a `staleReason` that names its currency, until its rebuild publishes; a `:commit` that waits for its queries (`mqWaitMs`) does not wait for it. |

#### ⚠️ Is this query current? Read `current`, `isStale`, `staleReason` and `currentLagMs` — not `state`

**`state: Ready` means the query is *readable*. It does not mean it is *current*.** The two are
deliberately separate, and reading `state` alone is the mistake this section exists to prevent.

A materialized query that has fallen behind still holds real rows and still answers reads **by its
own name**. Making it unreadable would turn "slightly stale" into "unavailable", which is strictly
worse — so it stays `Ready`. What it no longer does (**ColumnarRead S18, 0.3.0**) is answer a
read of its **source table**: a query is routed to a result only while the result is current, and
otherwise the table answers, with the same rows as ever. Its currency is reported by these fields:

| Field | Meaning |
|---|---|
| `isStale` | `true` when the result is readable and **not current**: work is queued and unfinished, a bulk load into its source is owed, the query it is built on is behind, an update was lost before it reached the maintainer or a maintenance apply failed part-way, or its `currency` is `rebuild` and a source has changed. **Omitted when `false`.** (**WorkloadCore S09, 0.3.0**) An update is lost only when its query's maintenance backlog is past its bound (64 MiB an update lane; `staleReason` begins "Maintenance backlog past its bound"), and the query is rebuilt (since 0.20.0: the hole it leaves is the groups the commit touched — see `repair`); it used to be dropped after a 250 ms wait for a full queue (BL-427). (**BL-989, 0.4.0**) A query built on another query's result is also `isStale` while that query is behind — its `staleReason` names it ("The query it is built on, 'x', is behind…") and its own `pendingDeferredJobs` stays `0`; before, it read `isStale: false` with `current: false`. |
| `staleReason` | Why, in a sentence meant for a human. Present exactly when `isStale` is. |
| `currentLagMs` | How long the query has **been behind** without a break, in whole milliseconds. **`null` exactly when `isStale` is not `true`** — including for a caught-up query that has been idle for days; `0` is "behind, for less than a millisecond", never "current". A query that is stale by its mark (a `"skip"` load, a lost update, currency `rebuild`) has a lag too: how long ago it was marked. Until this release it read `isStale: true` beside a `null` lag. A query built on another query has at least that one's lag while that one is behind, also when it has queued work of its own: the period does not restart each time the query it is built on hands it an update. |
| `stalenessMs` | (**ColumnarMerge S01, 0.2.0**) How **old** the oldest change the result does not reflect yet is: the freshness number. Omitted when `0`. A change the query it is built on still owes counts whether or not this query has queued work of its own. |
| `current` | (**WorkloadCore, 0.3.0**) The server's own yes/no: current for a reader starting now. It is the answer routing and the token check use, so it can be `false` while `isStale` is `false` — for the moment a commit to the source is being routed, while a bulk load into any table of the database is accepted and not visible yet, or while the query is not `Ready` ( a query `Rebuilding` over a result it had published answers as if `Ready`, from that result). (A query behind only because the query it is built on is behind reports `isStale` too since **BL-989, 0.4.0**.) |

These describe a *readable* result. A query that is `Building`, `Rebuilding` or `Error` says so in `state` and `errorMessage`; its
`isStale` may be absent, which is not a claim that it can be read.

⚠️ **For "how fresh is this query", read `stalenessMs`, not `currentLagMs`.** Under a steady stream of
inserts that never lets a query's queue empty, `currentLagMs` grows for as long as the stream runs — it is
how long the query has been continuously behind — even when every insert is applied within a few hundred
milliseconds. `stalenessMs` stays at the age of the oldest change still owed. A query ingesting 50,000
rows a second and applying each batch promptly reports a `currentLagMs` of minutes and a `stalenessMs` in the
low hundreds.

⚠️ **`currentLagMs` is not "time since the result was last updated".** A caught-up idle query reports
`null`, not a number that grows forever. If you are computing freshness of a `Ready` query, `null` means *current*,
not *unknown*.

**This matters because the previous behaviour was silence (BL-642, 0.1.38).** Before it,
the lag was `null` on every response — the field existed on the wire and was never populated.
On one production deployment, **twelve of thirteen materialized queries reported `state: Ready`,
`errorMessage: null` and a `null` lag while holding 1.7 % of their source rows.** Every consumer
read stale data as current. A client that polls `state` and nothing else will still do so.

**Recommended check:**

```jsonc
// current: read `current` (isStale and staleReason are omitted)
{ "state": 1, "currentLagMs": null, "current": true }

// readable, but behind — act on this (WorkloadCore S10, 0.3.0: a load's queries are owed the table's pass;
// before, this read "3 bulk-load publish(es) for this query have been queued and have not finished. …")
{ "state": 1, "isStale": true, "pendingDeferredJobs": 3, "current": false,
  "staleReason": "3 bulk load(s) into its source are pending the table's pass. The result is readable but is not current; refresh the query, or update the table, to bring it current now.",
  "currentLagMs": 12431, "stalenessMs": 4120 }
```

> **Removed: `workingSetTruncated` (BL-583, 0.1.38).** It was hard-wired `false` from the train
> that removed the working set it described, and — being omitted from JSON when `false` — had
> already stopped appearing in every response, so no shipped server could send `true`. Read
> `isStale` / `staleReason` instead. ⚠️ `@aouda/client` (TypeScript) still carries the field; its
> removal rides that package's own bump.

#### The `amplification` object

| Field | Type | Description |
|---|---|---|
| `sourceRowsIngested` | integer | Source-row changes this query was asked to absorb, on either path. The denominator of `writeAmplification`. A batch dropped for backpressure is **not** counted — it is reported by `SubscriptionDroppedUpdates`, and counting it would make the ratio *fall* exactly when the engine loses data. |
| `keysPlanned` | integer | Result-table keys a maintainer asked to read back before computing its mutation. |
| `priorRowsRead` | integer | Prior result rows that read-back returned (≤ `keysPlanned`). |
| `applies` | integer | Calls into the result applier — batches, not rows. |
| `resultRowsUpserted` / `resultRowsDeleted` | integer | Result rows physically written / removed by incremental maintenance. |
| `rebuildSourceRowsScanned` / `rebuildResultRowsWritten` | integer | The same, for a **rebuild** rather than incremental maintenance. |
| `rebuildSourceRowsInWindow` | integer | The source rows its rebuilds **kept**: those inside its window (every row for a query without one). In a scan shared with an unwindowed query, `rebuildSourceRowsScanned` is the whole scan's rows, credited to every query of it; this is what this query needed. |
| `sourceColumnsDecoded` | integer | Source column *values* materialised on this query's behalf — rows scanned × the width the scan actually decodes. |
| `sourceColumnsDeclared` | integer | Column values the query's **declaration** says it needs, over the same rows. |
| `resultRowsWritten` | integer | `resultRowsUpserted + resultRowsDeleted + rebuildResultRowsWritten` — every result row this query caused to be written. A rebuild's writes are included on purpose: a numerator that excluded them would go *down* as the engine got worse. |
| `writeAmplification` | number? | `resultRowsWritten / sourceRowsIngested`. **`null`** while nothing has been ingested — a ratio over an empty denominator is not zero. |
| `readAmplification` | number? | `sourceColumnsDecoded / sourceColumnsDeclared`. `1.0` once the scan reads only what the query declared; greater while it reads every column. |
| `isEmpty` | boolean | `true` when nothing has been recorded. |

⚠️ **Per query, not per process.** An eight-query fan-out reports eight of these, and a process total
cannot be divided back out.

⚠️ **Since process start, never persisted.** A restart zeroes every counter, and the ratios are not
comparable across one. These are monotonic totals, not rates — poll and difference for a rate.

🔎 `readAmplification` above `1.0` is expected today: a materialized query's source scan decodes every
column of every row even when the query declared three. On a twelve-column table feeding a
three-column aggregate that is `4.0`. Nothing configurable changes it; the field exists so the cost
is a measurement rather than an inference.

See [Materialized queries §2.11d](../../guides/materialized.md#amplification).

#### Why a query was rebuilt: the causes

`rebuilds.byCause` and `lastRebuild.cause` name one cause per rebuild. Only a `create` and a `requeue` name themselves; any other
rebuild is named for the oldest hole it heals (`repair`) — a `:refresh` of a query that owes one too, so a `:refresh` after a `"skip"`
load counts `skipLoad` — and only with no hole for who asked:

| Cause | The rebuild |
|---|---|
| `create` | built the query when it was created (or a schema apply created it) |
| `refresh` | a `:refresh` of a query that owed nothing, or a rebuild asked for no other reason |
| `requeue` | ran again after it was refused memory (the requeue waited for room on its pool) |
| `skipLoad` | healed a `"skip"` bulk load into its source |
| `definition` | healed a change of the query's definition, or of its source's schema, that its result could not follow |
| `restart` | rebuilt the result at a start, its checkpoint missing or unusable |
| `lostResult` | healed an update that never reached the result: a maintenance pass or publish that failed, a lost result |
| `unrouted` | healed a commit that was not shown to have reached its maintainers (a routing failure, or a commit while it was not `Ready`) |
| `currency` | rebuilt a `currency: "rebuild"` query after its sources changed |
| `seedNotAdmitted` | healed a resident state no memory grant could seed |
| `upstream` | followed the query it is built on, republished |
| `load` | a table's bulk-load pass, with no hole to heal |
| `failedApply`, `inexactChange`, `backlogBound`, `commitTooLarge` | healed a hole of some groups (an apply that failed part-way, a change it could not apply exactly, an update past the backlog's bound, a commit no grant could hold) that its repair could not serve, or whose groups cannot be found from the change (see `repairs`) — such a hole is repaired by its groups, not rebuilt, whenever a repair can serve it (since 0.20.0: there is no `ladder` cause) |

### Create body: result-table storage

The schema file's `materializedQueries` entries accept an optional `storage` object:

```json
{ "storage": { "storageTemperature": "ColdPreferred" } }
```

| Field | Values | Default |
|---|---|---|
| `storage.storageTemperature` | `Auto`, `HotOnly`, `ColdPreferred` | **Version-dependent — see below.** |

**The default is `Auto` for every query type** — `aggregate`, `latestPerKey`, `firstPerKey`,
`filter` and `topNPerGroup` alike. Residency is policy, not something inferred from the query type.
An unrecognised value fails **at schema apply**, not at query time:
`Invalid storageTemperature '…' on materialized query '…'`.

⚠️ **`storage` carries temperature only.** `residency` sub-fields (`memoryRowCap`, `memoryFilter`,
`hotOnlyBackstop`, and the [tiers' declarations](tables.md#residency-per-tier) — **0.20.0**) are not accepted here — set them on
the result table via `PUT /api/databases/{db}/tables/{name}/policy` (the result table's name is the query's name); a rebuild carries
them. They do not survive a destructive schema replace.

⚠️ **`storage` is a schema-file field, not an HTTP create field** (**BL-625, 0.1.37**).
This page previously said `POST /api/databases/{db}/materialized-queries` accepted it too. It does
not: the create body has no such member. Up to 0.17 a `storage` key posted to that route was dropped in silence and the result
table created with the engine default; it is now `400 REQUEST_MEMBER_UNKNOWN`. Create the
query through `POST .../schema/apply`, or set the result table's policy afterwards with
`PUT /api/databases/{db}/tables/{name}/policy`.

---
