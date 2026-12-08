---
title: "What a browser-tier read cannot do"
nav_order: 8.5
parent: "Guides"
---

# What a browser-tier read cannot do

Document status: Complete (P40 S09)  
Last updated: 2026-12-08

A **browser-tier** caller is `anonymous` (no credential) or an end user's session on the **data-plane listener**. It cannot compose an ad-hoc query spec. It sends a named-query **name** plus arguments. (**Query-3, next train**) A named query is a [query spec](../reference/http-api.md#named-queries) with parameters; every limit below is a rule about what that spec may hold, checked at `schema/apply`. This page is the list that page should have been: what that surface refuses, why, and what to do instead.

Enumerable tables below are generated from the validators that enforce them. If a table and the engine disagree, the engine wins and this page is stale — pinned by `BrowserTierReadLimitsDocsTests`.

**Related:** [How to build apps effortlessly with Aouda](build-apps.md) · [Named queries](named-queries.md) · [Direct client access](direct-client-access.md) · [Partitioning](partitioning.md) · [Policy](../auth/authorization.md)

---

## Start here

| I want to… | Go to |
|---|---|
| See the allowed operators / routes / subscribe refusals | [Generated tables](#generated-from-the-validators) |
| Know why my watchlist `in` filter is legal | [Partition-filter rule](#partition-filter-rule) |
| Make a facet optional, or let the caller choose a page size | [Optional predicates](#optional-predicates-ifparam) and [Page size and offset](#what-you-can-do) |
| Know why `crossPartitionAccess` does nothing in the browser tier | [`crossPartitionAccess` on the data-plane listener](#crosspartitionaccess-on-the-data-plane-listener) |
| Page a list with "1–25 of 412" | [What you can do](#what-you-can-do) (`count` / `totalMatches`) |
| Sort by a computed value | [An expression in `orderBy`](#ordering-by-an-expression) |
| Last-price at ~10 Hz | [Conflation](#conflate-is-a-no-op-on-insert-only-streams) |

---

## Generated from the validators

Hand-written rationale is in the sections after this block. Do not edit the tables by hand.

<!-- BEGIN GENERATED BROWSER-TIER-LIMITS -->

### Filter operators (`WhereClause.op`)

| `op` |
|------|
| `eq` |
| `ne` |
| `gt` |
| `gte` |
| `lt` |
| `lte` |
| `in` |
| `nin` |
| `like` |

### `orderBy` targets (sortable catalog column types)

| `DataType` |
|------------|
| `Byte` |
| `Int16` |
| `Int32` |
| `Int64` |
| `UInt16` |
| `UInt32` |
| `UInt64` |
| `Bool` |
| `Float32` |
| `Double` |
| `Decimal` |
| `Timestamp` |
| `Date` |
| `String` |

### Subscription restrictions (`Live`)

| Stage | Rule | Code |
|-------|------|------|
| `joins` | a per-event join would be a second live evaluator (BL-170) | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `group` | aggregates are a materialized query's | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `having` | follows group | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `distinct` | a distinct row set is a materialized query's | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `offset` | a non-zero offset; the snapshot is the matching set (up to its limit) | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `after` | a subscription does not page | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `now()` | read once per query, so a standing subscription cannot keep it current | `QUERY_STAGE_NOT_SUBSCRIBABLE` |

### Data-plane route allowlist

| Method | Path | Notes |
|--------|------|-------|
| `GET` | `/health` | Liveness probe |
| `GET` | `/ready` | Readiness probe |
| `GET` | `/startup` | Startup probe |
| `GET` | `/api/databases/{db}/auth/.well-known/openid-configuration` | OIDC discovery |
| `GET` | `/api/databases/{db}/auth/.well-known/jwks.json` | JWKS |
| `*` | `/api/databases/{db}/auth` | App-auth root; any HTTP method |
| `*` | `/api/databases/{db}/auth/*` | App auth except /auth/admin and /auth/admin/*; any HTTP method |
| `POST` | `/api/databases/{db}/named-queries/{name}/query` | Named-query execute |
| `POST` | `/api/databases/{db}/named-queries/batch` | Named-query batch |
| `POST` | `/api/databases/{db}/named-mutations/{name}/execute` | Named-mutation execute |
| `*` | `/api/databases/{db}/ws` | WebSocket (subscribe by name); method not checked |
| `*` | `/api/databases/{db}/stream/longpoll/*` | WebSocket long-poll fallback (connect / send / poll / disconnect); method not checked |
| `POST` | `/api/auth/oidc/token` | OIDC token exchange (Principals S08a, ADR 0071 D-18): a browser or a workload signs in |
| `GET` | `/api/auth/whoami` | whoami (Principals S09a, ADR 0071 D-23): who the caller is and what it may do; anonymous without a credential |

<!-- END GENERATED BROWSER-TIER-LIMITS -->


(**Query-3, next train**) An `orderBy` key is an expression (`{"expr": …, "descending"?}`) whose static type is one of those types. `Byte`, `Bool` and `Float32` are sortable (**BL-1774, 0.17.1**). `Guid` and vectors are valid column types and are **not** sortable. So are the six [array types](array-columns.md), which are valid column types that cannot be sorted on at all: such a key is `QUERY_EXPR_TYPE`. (**BL-035, 0.9.0**)

A subscription refuses what the `Live` table lists, with `QUERY_STAGE_NOT_SUBSCRIBABLE`. (**Query-3, next train**) The code names the stage in its `path` (`/spec/<stage>`, or `/name` for a named subscription whose stored definition is not `Live`). A subscription whose `conflate.key` names an [array column](array-columns.md) is refused with `ARRAY_COLUMN_UNSUPPORTED` (a named query that filters on one is already refused at `schema apply`). HTTP execute of the same name still works: the `Live` restriction is about a standing result, not about the query.

`POST /api/databases/{db}/query` is **not** on the allowlist. On the data-plane it is **404**. `POST /api/databases/{db}/query/count` is retired: on the data-plane it is the allowlist's empty `404`, on the admin listener `404 QUERY_FORM_RETIRED`; a count of matches on a paged list is the named query's `count: true` and its `totalMatches` (see below). (**Query-3, next train**)

The restrictions of a named query's *definition* are in [Named queries](named-queries.md#what-a-definition-may-hold) and in the [HTTP API](../reference/http-api.md#named-queries).

---

## Partition-filter rule

**Rule.** On a partitioned table (`RequirePartitionFilter` defaults **on**, including tables created by `schema/apply` with a `partitionKey`), a query must include `eq` or `in` on **every** partition-key column. `in` lowers to OR-of-equality and **does** satisfy the guard.

**Watchlist.** `Ticker in [~30 tickers] AND Source eq 'nasdaq'` is **one** named query / **one** subscription when `Ticker` and `Source` are the partition keys. The 32-per-connection cap is not a problem for that shape.

**Does not satisfy the guard:** `nin`, ranges (`gt` / `lt` / `gte` / `lte`), `between` (which is `gte ∧ lte`), and `like` — including a pure prefix pattern such as `Ticker like 'EQN%'`, which looks prunable but is not: the guard is an access gate, and a pattern is not an enumeration of key values. A **prefix** of a composite key on a query that **reads rows** is refused — there is no prefix exception for scans.

**No exception for a key-only `distinct`** (**Query-3, next train**). The guard is per source and has no exception: a `distinct` over partition-key columns needs `eq` / `in` on **every** partition-key column too, or its source's `crossPartitionAccess`. Before the query spec, a key-only DISTINCT with one key constrained passed (the "which sources exist for this ticker?" query); a definition of that query binds every key.

Pinned by `PartitionFilterRuleTests` (engine, per operator, including the watchlist `in`+`eq` shape) and `PartitionFilterRuleDataPlaneTests` (named query HTTP + subscribe on the data-plane).

**Why.** The guard is an access gate, not a pruner. Segment discovery is not partition-pruned, so a prefix on a row scan is `crossPartitionAccess` by another name.

**Instead of a prefix on a row query:** pass the free key's values as an `in` parameter (a list the client already holds, or one read from an MQ keyed the other way); or give the definition its own `from.crossPartitionAccess`, its author's standing waiver. (**Query-3, next train**) A key-only DISTINCT is held to the same rule (above), and an `execute` statement's `where` scopes the caller's rows but does not satisfy the guard: only the definition's own `where` does.

---

### `crossPartitionAccess` on the data-plane listener

**Rule.** `crossPartitionAccess` is a per-call field on the **admin** listener: a named-query execute or batch item takes it, and so does a subscribe message. The **data-plane listener (the browser tier) ignores it**, so the partition-filter guard decides, and the `PARTITION_FILTER_REQUIRED` message says so. A named-query *definition* may carry `from.crossPartitionAccess: true` itself, as its author's standing waiver: it is part of the reviewed definition (appendix `A-10`), where the per-call flag is the caller's. A browser could not use the per-call flag anyway: data-plane `/query` is 404; no credential on the admin listener is 401; an ad-hoc WS subscribe (a `spec` rather than a `name`) is `NAMED_QUERY_SUBSCRIBE_REQUIRED`. (**BL-1227, 0.9.0**; **Query-3, next train**)

**Why.** The flag is a **cost guard**, not a confidentiality boundary: it waives the partition-filter guard and nothing else, so it never changes which rows a credential sees. It is unreachable from the browser by design.

**Instead:** bind the partition key in the named query's own `where` (a parameter the caller's `execute` statement then pins to `principal.id` or an attribute's values; the statement alone scopes rows and does not satisfy the guard, **Query-3, next train**); the definition's own `from.crossPartitionAccess`; an aggregate / latest-per-key MQ over the universe, with a named query over its result; or `in` covering every partition key.

Admin analytics still set `from.crossPartitionAccess` in the spec (`Source.Table(...).WithCrossPartitionAccess()` in C#) or `crossPartitionAccess: true` on a named call, on the **admin** listener. That is not a browser-tier recipe.

---

## No parameter in identifier position

**Rule.** Table, column, function, unit and sort-direction names are fixed at definition time (`D-3`). A `param` node stands for a **literal** (or for `limit` / `offset`, below), never for a name. A `param` where a function takes a literal-only argument (the unit of `dateTrunc`, the digits of `round`, a `cast` type) is refused `QUERY_EXPR_TYPE` at apply. (**Query-3, next train**) `NAMED_QUERY_IDENTIFIER_PARAM` is gone: the spec has no identifier position that takes an expression, so there is nothing for it to refuse.

**Why.** The name is reviewable and the cost is boundable only if identifiers are static.

**Instead:** one definition per shape (new name). For bounded sort choice, declare `orderByChoices` in the definition and pass `orderByIndex` in the execute/subscribe request — that **is** shipped (`D-35`).

---

## Aggregates on the data plane: declared in the definition, not built by the caller

**Rule.** A named query is a parameterized query spec. A definition may declare a `group` (its `by` keys with `aggregates`, or a `pick`) and a `having`, checked at `schema/apply` by the same validator as `/query` ([HTTP API](../reference/http-api.md)); the browser passes parameters, never a new aggregate. (**Query-3, next train**) A subscription refuses `group`, `having` and `distinct` (the `Live` table above). Ad-hoc `POST …/query` takes a `group` on the admin listener; that route stays 404 on the data plane. The C# `Agg` builder and the TypeScript `agg` builder stay **engine / admin** APIs.

**Why.** The cost is the definition's, reviewed at apply — not the caller's.

**Instead, when the answer must stay current as rows arrive:** an aggregate materialized query, then a named query over that result table (`D-24`). For a **count of matches** on a paged list, set `count: true` on the named query and read `totalMatches` (see below) — `count: true` beside a `group` is refused (`NAMED_QUERY_COUNT_UNBOUNDED`).

---

## Optional predicates (`ifParam`)
<a id="optional-predicates-whenparampresent"></a>


**Rule.** (**Query-3, next train**) A predicate wrapped in an `ifParam` node, `{"type": "ifParam", "param": "sector", "then": …}`, is **skipped entirely** when the caller leaves that argument out (or sends JSON `null`): the conjunct disappears and the rest of the `where` stands. An `ifParam` stands only as a **conjunct**: the whole `where` / `filter` / `having`, or a direct argument of an `and` that is itself a conjunct. Under `or`, `not`, `conditional`, in a join's `on` or in a `select` it would widen the read, so apply refuses it `NAMED_QUERY_OPTIONAL_PREDICATE_INVALID` (golden `refuse-if-param-under-or`). Outside a named definition (`/query`, a subscription's `spec`) it is refused the same way (golden `refuse-if-param-ad-hoc`).

**`required` for an optional parameter.** A parameter an `ifParam` names, and the parameter of the spec's `limit` / `offset`, is optional when `required` is omitted. Every other declared parameter is **required** when `required` is omitted. An `ifParam` over a parameter declared `"required": true` is refused `NAMED_QUERY_OPTIONAL_PREDICATE_INVALID`. Writing `"required": false` on the parameter anyway is allowed and says what is meant.

**An optional parameter outside an `ifParam`.** An omitted optional argument that is a direct operand of `eq` / `ne` binds as `isNull` / `isNotNull` of the other operand. Anywhere else (`gt`, `in`, `like`, an arithmetic operand, …) the omission is `NAMED_QUERY_PARAM_REQUIRED` at `/args/<name>`.

**Partition coverage.** A comparison under an `ifParam`, or of an optional parameter, never counts as partition-key coverage, for the [partition-filter rule](#partition-filter-rule) and for `count: true`.

**Example — optional facets, one definition** (the `listings.screener` definition of the browser-tier example, `examples/p40-browser-tier/aouda.schema.json`, cut down to its `where` and `params`):

```json
"where": {
  "type": "call", "fn": "and", "args": [
    { "type": "ifParam", "param": "currency",
      "then": { "type": "call", "fn": "in", "args": [{ "type": "colRef", "col": "currency" }, { "type": "param", "name": "currency" }] } },
    { "type": "ifParam", "param": "sector",
      "then": { "type": "call", "fn": "eq", "args": [{ "type": "colRef", "col": "sector" }, { "type": "param", "name": "sector" }] } }
  ]
},
"params": {
  "currency": { "required": false },
  "sector":   { "required": false, "maxLength": 64 }
}
```

Calling with `{}` omits both predicates and returns all rows. Calling with `{ "sector": "Tech" }` applies only the sector filter.

**Instead:** send the full `in` list on every request, or ship one definition per facet combination — still valid, just more names.

---

## Ordering by an expression

**Rule.** (**Query-3, next train**; closes BL-183) An `orderBy` key is any expression of a sortable type (the table above), in the scope the stage allows: the source columns, or the `select` outputs by name. `orderBy: [{"expr": {"type": "colRef", "col": "changePct"}, "descending": true}]` is the common case; a computed key (`amount - coalesce(discount, 0)`) is legal. A key of type `Guid`, array or vector is `QUERY_EXPR_TYPE`. Every order is made total by appending the primary keys of the contributing sources, so the same query answers one order and can page with a cursor.

**For a caller-chosen sort,** the definition lists the permitted orders in `orderByChoices` and the caller passes `orderByIndex`; a caller never sends an expression. A stored [`derived`](insert-transforms.md#derived-columns) column or a [`computed` output](materialized.md#top-gainers-by-change-percent) on an aggregate materialized query is still the choice for a ranking that must be answered from a stored, ordered value.

---

## `select` result types

**Rule.** (**Query-3, next train**) Every output of a spec has a **static type**, known before any row is read, and the answer's `types` array reports it. A computed output has no declaration, so the type comes from the expression:

| Node | Result |
|------|--------|
| `colRef` | That column's catalog type |
| `literal` | typed by its context: `"2026-11-30T00:00:00Z"` beside a `Timestamp` is a `Timestamp`; `12.50` beside a `Decimal(18,2)` is a decimal. With no typed operand: an integral JSON number is `Int64`, any other number `Double`, then `String` and `Bool` |
| `arithmetic` | both integers → `Int64` (`/` truncates toward zero); either a float → `Double`; a `Decimal` with an integer or a decimal → `Decimal(38,s′)` (ADR 0077 `D-4`); anything else is `QUERY_EXPR_TYPE` |
| `coalesce` / `conditional` | the common type of the arms |
| `call` | `upper` / `lower` / `trim` / `concat` / `substring` → `String`; `round` / `roundTo` / `abs` / `min` / `max` → the input type; `cast` → the named type; `dateTrunc` / `dateAdd` → the input's type; `dateBin` / `now` → `Timestamp`; `datePart` → `Int32`; `dateDiff` → `Int64`; comparisons and logic → `Bool` (named `Boolean` in `types`) |
| `param` | the type of its context |

Golden `select-expressions-and-dates` shows `types` for a mix of these; it reports `Decimal(38,2)` for `amount - coalesce(discount, 0)` over a `Decimal(18,2)` column. A computed error (division by zero, an overflow, a cast that does not parse) makes **that value null**, in a `select` as in a `where`. How a decimal, a `Timestamp` or a non-finite float is written in an answer is on the value-type pages and in the [HTTP API](../reference/http-api.md).

**Instead** for a stored, orderable typed column: [`derived`](insert-transforms.md#derived-columns) on a base table, or [`computed`](materialized.md#top-gainers-by-change-percent) on an aggregate materialized query.

---

## `conflate` is a no-op on insert-only streams

**Rule.** Default conflation holds only a value `update` visible **before and after**. `insert`, `delete`, enter-scope, and leave-scope flush immediately (`D-15`). On an append-only tick table, default `conflate` (no `collapse_inserts`) reduces the event rate by **zero** and `values_skipped` never fires. The subscribe still registers; `snapshot_complete` includes a `CONFLATE_NOOP` warning when the conflate key is not the table PK.

**Why.** A client that misses an enter- or leave-scope event has a permanently wrong grid. That rule is not relaxed.

**Instead:**

- Set `collapse_inserts: true` on the same `conflate` object. Matching inserts are held latest-wins per declared key; delivered `op` stays `"insert"`; `values_skipped` counts collapsed inserts. Transitions still flush.
- Or declare a `latestPerKey` materialized query (no imperative HTTP create), and subscribe to a named query over that result table. A latest-per-key result updates a key in place, so its changes are `update`s that carry `prev`, and a pinned-predicate subscribe conflates them without `collapse_inserts`.

Do not point a 10 Hz last-price grid at an insert-only table plus default `conflate` and expect throttling.

---

## Top-N and first-per-key results

**Rule.** (**Query-3, next train**) There is no `type` to declare: a [materialized query](materialized.md) is a spec, and the server derives its maintained shape from it. A `group.pick` of one row per key ordered by one column is a **latest-per-key** result (`descending: true`) or a **first-per-key** result (ascending); a `pick` of `n > 1` rows per group, or with no `group.by`, is a **top-N-per-group** result. A first-per-key result is the **minimum of its order**, not the first row that arrived: use a different order column if you need chronological first arrival. A top-N result keeps at most N rows per group (or the global top N when `by` is omitted). The source table must have a primary key. The maintainer holds every observed source row in process memory so a demotion can promote `#N+1` without a refresh — point it at a compact per-key table, not a million-row fact table. Query / subscribe the result table by name; the planner does not auto-route Top-N.

**Instead of ranking a full per-group aggregate at read time:** declare a `pick` so the result table and its subscription are size N (or groups × N).

---

## There is no access gate in `schema diff`

**Rule.** `aouda schema diff --access` and `POST …/schema/diff?access=true` are removed (**BL-1464, 0.16.0**); the second is refused `400 INVALID_REQUEST`. Nothing fails a build because a change widens what a browser may read.

**Why.** A table carries no security, so a schema change cannot open a row to anyone. What a browser may read is a statement in `aouda.json` (the rows) and a named query's `select` (the columns).

**Instead:** review both diffs. `schema diff` (both CLIs) reports a changed named query as `UpdateNamedQuery`; `aouda plan` and `aouda policy explain` (the C# tool) check the declaration. See [Schema CI/CD](schema-cicd.md).

---

## What you can do

These are true on the current train (P40 S01–S09, and the query spec of **Query-3, next train**). They were missing from docs, not from the engine.

| Capability | How |
|---|---|
| Watchlist `in` on a partition key | `Ticker in $tickers AND Source eq $source` — one named query, one subscribe |
| A latest-per-key result without an imperative create | `materializedQueries` map: `{ "spec": … }` with a `group.pick` of one row, descending (**Query-3, next train**) |
| Browser-tier read of an MQ result table | A named query over the result table, and an `execute` statement on it. Nothing is set on the MQ entry |
| Candle columns named `high` / `open` | An aggregate's `as` is its public column name on every read path (`D-31`) |
| Distinct source list | `distinct: true` over partition-key columns, with **every** key constrained by `eq` / `in` like any read (no key-only exception since the query spec; **Query-3, next train**). Answered on the scan, which skips row groups from their statistics |
| Page size and offset | `spec.limit` is an integer, or a `param` node whose `params` entry declares a `max` (the cap; `NAMED_QUERY_UNCAPPED_LIMIT` without one). `spec.offset` likewise. An unbound `limit` parameter is its `max`, an unbound `offset` parameter is `0`. A non-zero offset **disqualifies subscribe** (`QUERY_STAGE_NOT_SUBSCRIBABLE`). A page continues with `after` and the answer's `nextCursor` (**Query-3, next train**) |
| "1–25 of 412" | `"count": true` on the definition → `totalMatches` on HTTP (omitted when false) and `total_matches` on `snapshot_complete`. Unbounded count fails apply (`NAMED_QUERY_COUNT_UNBOUNDED`). `POST …/query/count` is retired (`404 QUERY_FORM_RETIRED`) |
| Optional facets in one definition | An `ifParam` node around each optional conjunct (`D-34`; **Query-3, next train**). An omitted argument skips the predicate. An `ifParam` stands only as a conjunct, and over a parameter not declared `"required": true` ([rule](#optional-predicates-ifparam)) |
| Bounded sort choice | Declare `orderByChoices` in the definition; pass `orderByIndex` (0-based) in execute or subscribe (`D-35`). `orderBy` takes an expression, but only the definition writes it ([ordering by an expression](#ordering-by-an-expression)). |
| Insert-only stream conflation | `"conflate": { "interval_ms": 100, "collapse_inserts": true }` on the subscribe message (`D-32`; `interval_ms` is required, 1 to 60 000). Without this flag, default conflate is a no-op on insert-only ticks. |
| Server-side ranking | A computed `select` output of an aggregate MQ's spec — physically stored in the result table, orderable as a first-class column (`D-36`; **Query-3, next train**). The `derived` alternative works on base tables. |

---

## BL-146 — ColdPreferred `rowCount: 0` after partitioned bulk

**Fixed in 0.1.5** (2026-08-10). Not an open engine item. If a pre-0.1.5 database still shows `rowCount: 0` on the base table after partitioned historical bulk into `ColdPreferred` while MQs have data, run `AoudaEngine.SealOrphanedDeltaSegmentsAsync` on a build that still has it, before upgrading — it is a recovery, not a temperature change. The method is removed and `_delta` is no longer read (**ColumnarRead, 0.3.0**). See [Hot/cold](hot-cold.md#bl-146--coldpreferred-rowcount-0-after-partitioned-bulk).
