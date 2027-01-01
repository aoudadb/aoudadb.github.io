---
title: "Materialized Queries"
nav_order: 12
parent: "Guides"
---

# Aouda Functionality: Materialized Queries

Document status: Approved baseline
Primary owner: Aouda maintainers
Last updated: 2026-09-09

Coverage phases: P4, P10, P11, P28, P31, P46
Primary task folders: `docs/tasks/P4/`, `docs/tasks/P10/`, `docs/tasks/P11/`, `docs/tasks/P28/`, `docs/tasks/P31/`, `docs/tasks/P46/`
Primary ADRs: `docs/decisions/0015-materialized-queries.md`, `docs/decisions/0020-real-time-streaming.md`, `docs/decisions/0036-bulk-load-mq-refresh.md`
Related functionality docs: `docs/dev/Functionality-Overview.md`, `docs/dev/Functionality-Query-Execution.md`, `docs/dev/Functionality-RealTime-Streaming.md`, `docs/dev/Functionality-Storage-And-Persistence.md`

## Start Here

> **A materialized query is a query spec.** You define one with the same `QuerySpec` that `POST …/query` takes — `from`, `where`, `group`, `select` — and the server **derives** what kind of result it is (a filter, an aggregate, a latest- or first-row per key, a top-N per group) from the spec's shape: [2.1.3](#defining-a-materialized-query). The create body is `{name, spec, window?, currency?}`; the members of the earlier shape (`sourceTable`, `type`, `config`, `configJson`, `version`) are refused `400 QUERY_FORM_RETIRED`.
>
> **Declaring MQs in `aouda.schema.json`.** Materialized queries can be declared under a top-level `materializedQueries` map and managed by `schema diff` / `apply` / `export`, as well as created over HTTP. That is the recommended path for new work — it puts MQ definitions under the same review and CI gate as tables and named queries. An entry is `{spec, updateMode, storage, maxCoalesceMs, window, currency}`; the syntax and the drop-on-omit semantics are in [Schema management](schema-management.md#materialized-queries-in-the-schema-file).

> **One cell, not a result set?** (**ADR 0072, 0.14.0**) A [formula](formulas.md) — the value of an `Expression` column — maintains one value in one row from other rows' values. A formula may read a row of a materialized query's result, which is how a `SUM` over many rows feeds a formula. The other direction is closed at the formula: a materialized query may be built over a formula table (its driven values are ordinary typed columns), but no formula may read the result of a query whose source chain holds a formula table (`400 FORMULA_REFERENCE_INVALID`), and a token read of such a query is not yet judged by the formula maintainer (BL-1486). Dropping a materialized query whose result a formula reads is `409 FORMULA_TABLE_REFERENCED`.

If you are new to materialized queries, start with:
- `2.1 Why this functionality exists` (plain-language explanation)
- `2.1.1 What a materialized query is (in plain language)`
- `2.1.2 How it works in Aouda (step-by-step)`

If your question is "How do I use materialized queries now?", start with:
- `2.3 Defaults and zero-config behavior`
- `2.11 API and CLI coverage reference`
- `2.12 Scenario playbooks`

If your question is "What is implemented vs missing?", jump to:
- `2.4 Availability status`
- `2.5 Phase coverage matrix`
- `2.6 Capability coverage matrix`
- `2.11 API and CLI coverage reference` (including missing API matrix)
- `2.18 Known gaps and undone work`

---

## 2.1 Why this functionality exists

Materialized queries in Aouda are for "compute once, keep fresh, read instantly" workloads.

### 2.1.1 What a materialized query is (in plain language)

A materialized query is a saved query result that Aouda keeps up to date for you.

Without a materialized query:
- each read request re-runs the full query logic against source data.

With a materialized query:
- Aouda computes the result once,
- stores that result as a table,
- and updates that result incrementally as source rows change.

Simple example:
- Source table: `orders`
- Query idea: "latest order per customer"
- Materialized query table: `latest_order_per_customer`
- Reads now hit the precomputed table instead of rebuilding the answer each time.

### 2.1.2 How it works in Aouda (step-by-step)

At a high level, Aouda does this:

1. You define a materialized query as a query spec (for example a filter, an aggregate, or the latest row per key); Aouda derives its kind from the spec ([2.1.3](#defining-a-materialized-query)).
2. Aouda performs an initial build from the source table.
3. Aouda stores the result as a normal catalog table (same namespace as other tables).
4. New writes to the source table emit change events.
5. The materialized-query maintainer applies only incremental changes to the result table.
6. Reads query the result table directly (`POST …/query` with `from.table` set to the query's name; (**MemExact, next train**) the route `POST …/materialized-queries/{name}/query`, which answered it whole, is retired), or a read of the source is auto-routed there when a match exists. A result is read in its **public vocabulary**: for an **aggregate** MQ the columns are its group keys and the `as` names of its aggregates and computed outputs, never the maintenance state (`_count`, `_max_*`, `_first_*_val`) — a query that names one is refused as an unknown column.

What is different in Aouda vs many systems:
- The result is a regular table, not a special hidden object type.
- The query name is the table name (unified namespace; no `_mq_` prefix), so it follows the
  [table-name rule](../reference/http-api.md#table-names), and may not start with `_` or exceed 100 characters. `aouda schema
  check`, the start and `POST …/materialized-queries` refuse a name that breaks it before anything is created (**BL-1468, 0.14.0**).
- A result is subscribed as any table is: a `subscribe` message whose `spec` has `from.table` set to the query's name
  ([Subscribing to a result](#subscribing-to-a-result)), not a custom protocol target.
  **A rebuild is announced too (**BL-702, 0.2.0**):** when a change can only be applied by rebuilding the result
  (for example, deleting the source row that held an aggregate's `last`), a subscriber of the result receives the
  difference between the old and new result as ordinary `Insert` / `Update` / `Delete` events on the result table,
  instead of seeing the changed rows only through a later event.
  **A maintained `sum` carries the column's type in update events too (**ColumnarCore S10, 0.2.0**):** an
  update event's `sum` of an integer column (the maintainer's event since **WorkloadCore S09, 0.3.0**; the
  insert's in-commit event before) is an `Int64`, as its insert event and every read already were
  (the JSON is the same, `12`), and a `sum` of a `Double` column is a `double` — `3` where it was `3.0`.
  **A decimal `sum` is a string in a change, as in a read:** `"1250.00"`, with the result's `column_types` naming the column
  `Decimal(38,2)`; a `Timestamp` key (a time bucket) is ISO text in UTC and a `Date` key `yyyy-MM-dd`. A result subscription's messages are a table's.

- User problem solved:
  - Avoid re-running expensive query logic (for example aggregates, latest-per-key projections) on every read.
  - Keep query reads low-latency while source table writes continue.
- Operational outcomes:
  - Predictable read path for precomputed results.
  - Incremental maintenance through source-table change events.
  - Unified table semantics: materialized results are regular catalog tables.
- Scope boundaries:
  - This functionality does not currently provide JOIN-based materialized queries: a spec with `joins` is refused `400 QUERY_SHAPE_NOT_MAINTAINABLE` at `/spec/joins` (BL-010).
  - This functionality does not currently resolve the known MQ result-table duplicate-row bug after flush (P11 handoff).

### 2.1.3 Defining a materialized query: a spec, and the kind the server derives {#defining-a-materialized-query}

A materialized query is defined by a **query spec** — the `QuerySpec` that `POST …/query` takes, limited to the
shapes a result can maintain incrementally (the `Maintainable` restriction). You write the query you want kept; the server reads its shape
and **derives the kind of result** from it. There is no `type` to choose.

`POST /api/databases/{db}/materialized-queries` takes four members and answers `204` once the first build has published, or
(**MqConverge, next train**) `202 {"status":"building"}` when that build outlasts the server's window
(`Aouda:MaterializedQueries:CreateAwaitTimeout`): the build goes on, and the query reads `Building` until it publishes (`Ready`) or
fails (`Error`). The C# client's `CreateAsync` answers `Created` or `Building`, the TypeScript client's `create()` `"created"` or `"building"`:

| Member | Meaning |
|---|---|
| `name` | Required. The query's name; its result is a table of that name ([table-name rule](../reference/http-api.md#table-names)). |
| `spec` | Required. The query. `spec.database` is required (`MISSING_DATABASE` at `/spec/database` without it) and must be the route's database (`INVALID_REQUEST` at `/spec/database` otherwise). The source is one table, `spec.from.table`. |
| `window` | Optional. `{ "keep": "7d", "column": "…" }`: keep only the recent groups ([2.11e](#windows)). |
| `currency` | Optional. `"current"` (the default) or `"rebuild"` ([2.7](#27-core-concepts-and-mental-model)). |

A member of the earlier body — `sourceTable`, `type`, `config`, `configJson`, `version` — is refused `400 QUERY_FORM_RETIRED`, naming the
member, its replacement and protocol 4; nothing is created. In a declaration file the same holds for `type`, `sourceTable`, `groupBy`,
`orderBy`, `descending`, `select`, `aggregates`, `predicate`, `computed` and `n` at the top of a `materializedQueries` entry: the query is its
`spec`.

<!-- golden: refuse-form-retired-mq-config -->
```json
{
  "name": "latest",
  "sourceTable": "orders",
  "type": "LatestPerKey",
  "config": { "groupByColumns": ["customerId"], "orderByColumn": "placedAt", "descending": true }
}
```

<!-- golden: refuse-form-retired-mq-config (answer) -->
```json
{
  "error": "'sourceTable' belongs to the materialized-query shape retired in protocol 4; send 'spec' (ADR 0076).",
  "code": "QUERY_FORM_RETIRED",
  "path": "/sourceTable"
}
```

#### The kind is derived from the spec

| The spec has | The server derives | The result holds |
|---|---|---|
| no `group`: `from` (optionally `where`, `from.filter`, `select`) | **Filter** | The source's rows that satisfy the predicate, and the selected columns |
| `group.by` and `group.aggregates` | **Aggregate** | One row per group, with the aggregates |
| `group.by` and `group.pick` of **one** row (`n` is 1 or absent), `orderBy` **descending** | **LatestPerKey** | The row with the greatest order value per key |
| `group.by` and `group.pick` of one row, `orderBy` **ascending** | **FirstPerKey** | The row with the least order value per key |
| `group.pick` with `n` above 1, or with no `group.by` | **TopNPerGroup** | The first `n` rows of each group in the order |
| a `pick` of one row per key **with a `window`** | **TopNPerGroup** with `n` 1 | A windowed top-1: a per-key result takes no window, so this is the top-N's window rule ([2.11e](#declaring-a-window)) |

`GET …/materialized-queries/{name}` reports the derived kind as `type` (`1` LatestPerKey, `2` FirstPerKey, `3` Aggregate, `4` Filter,
`5` TopNPerGroup). One spec has one kind: the embedded engine's typed `CreateTopNPerGroupAsync` with `n: 1`, keys and no window is
refused, because that spec is a per-key result — create it as one, or declare a window — and its typed `CreateLatestPerKeyAsync` with
`descending: false` is stored as a `FirstPerKey`.

<!-- golden: mq-filter -->
```http
POST /api/databases/shop/materialized-queries
Content-Type: application/json

{
  "name": "filter",
  "spec": {
    "database": "shop",
    "from": { "table": "orders" },
    "where": {
      "type": "call", "fn": "eq",
      "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "paid" } ]
    },
    "select": [
      { "expr": { "type": "colRef", "col": "id" } },
      { "expr": { "type": "colRef", "col": "amount" } }
    ]
  }
}
```

<!-- golden: mq-aggregate -->
```json
{
  "name": "aggregate",
  "spec": {
    "database": "shop",
    "from": { "table": "orders" },
    "group": {
      "by": [
        {
          "expr": {
            "type": "call", "fn": "dateTrunc",
            "args": [ { "type": "literal", "value": "day" }, { "type": "colRef", "col": "placedAt" } ]
          },
          "as": "day"
        },
        { "expr": { "type": "colRef", "col": "customerId" } }
      ],
      "aggregates": [
        { "fn": "count", "as": "n" },
        { "fn": "sum", "arg": { "type": "colRef", "col": "amount" }, "as": "total" }
      ]
    }
  }
}
```

<!-- golden: mq-latest-per-key -->
```json
{
  "name": "latest_per_key",
  "spec": {
    "database": "shop",
    "from": { "table": "orders" },
    "group": {
      "by": [ { "expr": { "type": "colRef", "col": "customerId" } } ],
      "pick": {
        "orderBy": [ { "expr": { "type": "colRef", "col": "placedAt" }, "descending": true } ],
        "n": 1
      }
    },
    "select": [
      { "expr": { "type": "colRef", "col": "id" } },
      { "expr": { "type": "colRef", "col": "customerId" } },
      { "expr": { "type": "colRef", "col": "amount" } }
    ]
  }
}
```

The other two kinds differ from the last body in the `pick` alone (goldens `mq-first-per-key` and `mq-top-n-per-group`):
`"orderBy": [ { "expr": { "type": "colRef", "col": "placedAt" } } ]` with `"n": 1` is a **FirstPerKey** named `first_per_key`, and
`"orderBy": [ { "expr": { "type": "colRef", "col": "amount" }, "descending": true } ]` with `"n": 3` is a **TopNPerGroup** named `top_n_per_group`.

**Filter.** `where` is **any row-local expression** — comparisons, `and` / `or` / `not`, `in`, `like`, `isNull`, arithmetic, functions,
`conditional` — evaluated by the same engine and with the same three-valued logic as a read of the table: a row whose predicate is unknown is
not kept. A Filter's `where` is no longer refused for being a filter: it is refused only as a read's would be, a reserved function or node included (`QUERY_FEATURE_RESERVED`). A `Timestamp` or `Date` literal is **ISO text** (`"2026-01-01T00:02:00Z"`,
`"2026-01-01"`); a number compared with such a column is `400 QUERY_EXPR_TYPE` at the comparison, as in a read. A spec with no `where` keeps
every row. `select` items are bare columns under their own names.

**Aggregate.** `group.by` is required (a keyless aggregate is not maintainable) and its items are bare columns or
`dateTrunc(unit, column)` with `unit` one of `minute`, `hour`, `day`, `week`, `month`, `year`. The aggregates are `count` (of rows, or of a
column), `sum`, `min`, `max`, `avg`, `first` and `last` over bare columns, each with an `as`; `first` and `last` take an `orderBy` of one
bare column (below, [2.7](#27-core-concepts-and-mental-model)). A time bucket's output has its source column's type: a bucket of a `Timestamp` column is a `Timestamp`, of a `Date` column a `Date`.

**Computed outputs.** A `select` item of an Aggregate that is neither a key nor an aggregate is a **computed output**: an expression over
the group's outputs, with an `as`, kept in the result and maintained with it ([an example](#top-gainers-by-change-percent)). It is typed as the
same expression is in a read. An integer `sum` divided by a `count` is an integer division, and an error in one output — an overflow, a
division by zero, a `cast` that does not fit — is **that value's `null`**; it does not fail the query or the commit. For an exact average,
write `cast(total, 'Decimal(18,2)') / n`, or `cast(total, 'Double') / n`. A computed output holds `Int64`, `Double`, `String`, `Timestamp`,
`Date` or a `Decimal(p,s)`: a `cast` to another type (`Int32`, `Float32`, …) is `QUERY_SHAPE_NOT_MAINTAINABLE` at `/spec/select/<i>`.

**A result is read in its public columns only.** Its keys and the `as` names of its outputs — never the maintenance state a maintainer
keeps beside them. **An array column cannot be a key, an order, an aggregate input or an operand of a Filter's `where`**
([2.12a](#array-columns-in-a-materialized-result)); a Filter, per-key or top-N result may carry one in its `select`.

**The column list is fixed when the query is created.** A Filter, per-key or top-N spec with no `select` carries every column its source has
**at that moment**: the server expands it and stores the list (`schema export` writes it back as the spec's `select`), and the result's
columns change only when you redefine the query. A column added to the source later never reaches it. A declaration with no `select` is no
change against its stored list. (What a type change or a drop of a column the result holds does: [2.7](#27-core-concepts-and-mental-model).)

**An empty column list is refused; leave the list out to carry every column** (**next train**). A result carries at least one
column. A spec whose `select` is `[]` is refused by the spec reader, as before: `POST …/materialized-queries` answers
`400 INVALID_REQUEST` at `/spec/select` (*needs at least 1 item*), and a schema document's query is refused by the same reader at
its own path. The .NET engine's typed creates —
`CreateFilterQueryAsync`, `CreateLatestPerKeyAsync`, `CreateFirstPerKeyAsync` and `CreateTopNPerGroupAsync` with
`selectColumns: []`, and `CreateMaterializedQueryAsync` with a spec built in code whose `Select` is empty — now throw
`ArgumentException`: *Materialized query '&lt;name&gt;': selectColumns is empty, and a result carries at least one column. Leave it out
to carry every column of the source.* Nothing is created. A registration or a replacement of a definition with an empty list
throws `InvalidOperationException` (*… names an empty column list; a result carries at least one column.*), and a stored
definition with one is refused when it is read, as one with no list at all already was. Before, the empty list was stored as given
and read two ways: the result table held only the source's key, while the maintainers wrote every column, so the rows did not fit
their result.

#### What a spec may not be (`QUERY_SHAPE_NOT_MAINTAINABLE`)

A spec that is none of the shapes above is refused `400 QUERY_SHAPE_NOT_MAINTAINABLE` at the member that breaks it, as `/spec/<stage>`,
and nothing is created.

| Stage | Refused because |
|---|---|
| `joins` | No join in a maintained result yet (BL-010) |
| `having` | A result maintains its groups, not a filter over them |
| `distinct` | Not a maintained shape |
| `orderBy` | A result is read with its own order |
| `offset`, `limit`, `after` | A result is the whole set; it is paged when it is read |
| `params` | A result is maintained with no caller to bind a parameter |
| `now()` | Read once per query, so a maintained result cannot keep it current |
| the spec as a whole | It is not a Filter, an Aggregate, a per-key pick or a top-N, as above: for instance a `group.by` item that is an expression other than `dateTrunc` of a column, an aggregate over an expression, a `first` with no `orderBy`, or a pick ordered by two columns, or a `group.by` item that is a `Decimal(p,s)` column with `p` over 18 in an Aggregate, LatestPerKey or FirstPerKey (see *Decimals in an aggregate result*, below) |

<!-- golden: refuse-not-maintainable -->
```json
{
  "error": "A materialized query cannot maintain 'joins' yet (BL-010).",
  "code": "QUERY_SHAPE_NOT_MAINTAINABLE",
  "path": "/spec/joins"
}
```

**Reading the result.** `POST …/query` with `from.table` set to the query's name reads it as any table — with `where`, `orderBy`, `limit`
and `after`, a page at a time. (**MemExact, next train**) `POST …/materialized-queries/{name}/query`, which answered the whole result in one body with no
`limit` and no cursor, is retired (`404`), and `@aouda/client`'s `materializedQueries.query` with it: a server and its clients hold a page of a
result, not all of it. A **windowed** result read through `/query` is
read whole too: its part below the horizon is computed from the source ([2.11e](#reads-below-the-horizon)).

<!-- golden: refuse-result-schema-stale (request) -->
```json
{
  "database": "shop",
  "from": { "table": "filter" }
}
```

**An old database.** A query stored before this train holds a type and a config, not a spec. The open refuses it —
`FILE_FORMAT_REFUSED: kind=mq-definition found=3 expected=4 path=<definition>` — and the query does not load; drop it and create it again from a spec.

## 2.2 Discovery and navigation map

### Question -> section map

| If you need to know... | Go to section |
|---|---|
| What is a materialized query in simple terms? | `2.1.1 What a materialized query is (in plain language)` |
| How does Aouda's approach work end-to-end? | `2.1.2 How it works in Aouda (step-by-step)` |
| How do I define one, and what kind is it? | [`2.1.3 Defining a materialized query`](#defining-a-materialized-query) |
| What happens by default? | `2.3 Defaults and zero-config behavior` |
| What is shipped vs planned vs reserved? | `2.4 Availability status` |
| Which phase delivered what? | `2.5 Phase coverage matrix` |
| End-to-end capability completeness | `2.6 Capability coverage matrix` |
| Runtime model and invariants | `2.7 Core concepts and mental model` |
| Engine internals and critical paths | `2.8 How Aouda implements it` |
| Full settings and defaults | `2.10 Configuration and settings reference` |
| API parity and missing surfaces | `2.11 API and CLI coverage reference` |
| What is verified now | `2.15 Verification ledger`, `2.16 Test coverage matrix` |
| Current known limits and backlog items | `2.18 Known gaps and undone work` |
| How do I keep only the recent candles, and what does a read of older ones do? | [`2.11e Windows`](#windows) (**Horizon, 0.5.0**) |

### Role-based map

| Role | Start with |
|---|---|
| App developer | `2.3`, `2.11`, `2.12` |
| Operator/SRE | `2.10`, `2.13`, `2.14` |
| SDK maintainer | `2.11`, `2.17`, `2.18` |
| Engine contributor | `2.5`, `2.8`, `2.16`, `2.19` |

### Source map

- Task/report evidence:
  - `docs/tasks/P4/P4-EpicH-MaterializedQueries-Tasks.md`
  - `docs/tasks/P4/P4-EpicH-Task1-MaterializedQueryInfrastructure-Report.md`
  - `docs/tasks/P4/P4-EpicH-Task2-LatestPerKeyPattern-Report.md`
  - `docs/tasks/P4/P4-EpicH-Task4-FilterPattern-Report.md`
  - `docs/tasks/P4/P4-EpicH-Task5-IncrementalUpdateSubscription-Report.md`
  - `docs/tasks/P4/P4-EpicH-Refactoring-Completion.md`
  - `docs/tasks/P4/P4-EpicH-BL020-QueryPlannerAutoRouting-Report.md`
  - `docs/tasks/P4/P4-EpicH-BL021-UnifiedTableNamespace-Report.md`
  - `docs/tasks/P4/P4-EpicH-R10.4-QueryUnflushedHraTableData-Report.md`
  - `docs/tasks/P10/P10-S10-MaterializedQuerySubscriptions.md`
  - `docs/tasks/P11/P11-Fix-R8-MaterializedQueryFlushIntegrationTests-Report.md`
- Core code:
  - `src/Aouda.Engine.Api/AoudaEngine.cs`
  - `src/Aouda.Engine.Api/Query/Plan/QueryPlanRunner.Routing.cs`
  - `src/Aouda.Engine.Query/MaterializedQueryRouter.cs`
  - `src/Aouda.Engine.Storage/Materialized/MaterializedQuerySpecs.cs`
  - `src/Aouda.Engine.Storage/Materialized/MaterializedQueryDefinition.cs`
  - `src/Aouda.Engine.Storage/Materialized/MaterializedQuerySubscriptionManager.cs`
  - `src/Aouda.Engine.Storage/Materialized/MaterializedResultTableManager.cs`
  - `src/Aouda.Server/Controllers/TablesController.cs`
  - `src/Aouda.Engine.Diagnostics/Perf.cs`
- TypeScript client code (cross-repo):
  - `../aouda-client-ts/src/query-builder.ts`
  - `../aouda-client-ts/src/materialized.ts`
  - `../aouda-client-ts/src/streaming/subscription.ts`
  - `../aouda-client-ts/src/tables.ts`
- Test evidence:
  - `tests/Aouda.Engine.Api.Materialized.Tests/MaterializedQueryApiTests.cs`
  - `tests/Aouda.Engine.Api.Read.Tests/LatestPerKeyApiTests.cs`
  - `tests/Aouda.Engine.Api.Read.Tests/AggregateApiTests.cs`
  - `tests/Aouda.Engine.Api.Read.Tests/FilterApiTests.cs`
  - `tests/Aouda.Engine.Api.Materialized.Tests/MaterializedQueryAutoRoutingTests.cs`
  - `tests/Aouda.Engine.Api.Tests/IncrementalUpdateSubscriptionTests.cs`
  - `tests/Aouda.Engine.Storage.Tests/Materialized/`
  - `tests/Aouda.Engine.Query.Tests/MaterializedQueryMatcherTests.cs`
  - `tests/Aouda.Client.Tests/Streaming/MaterializedQuerySubscriptionApiTests.cs`
  - `../aouda-client-ts/tests/streaming/subscription.test.ts`

## 2.3 Defaults and zero-config behavior

If you create a materialized query from a spec and no other options:

- `UpdateMode` defaults to `Async`.
- `CreatedUtc` is auto-set if omitted.
- Result table naming uses unified namespace (`result table name == MQ name`).
- A read of the source through `POST …/query` (or `QueryAsync` in the embedded engine and the C# client) attempts MQ auto-routing when a
  compatible MQ is `Ready` **and current** (**ColumnarRead S18, 0.3.0**; the spec's router since **Query-3**;
  [routing](#routing-a-read-to-a-maintained-result)).
- Result-table storage temperature defaults to **`Auto`** — for **every** query type, the same
  default an ordinary table has. Residency is policy, not something inferred from the query type.
  Declare `storage.storageTemperature` to choose; see
  [2.3.1](#where-a-materialized-querys-result-lives).
- Subscription manager defaults:
  - `MaxLag = 1s`
  - `MaxQueueDepth = 10000`
  - `ProcessingBatchSize = 100`
  - `MaintenanceBacklogMaxBytes = 64 MiB` per update lane (**WorkloadCore S09, 0.3.0**)

| Setting / behavior | Default | Practical impact |
|---|---|---|
| `MaterializedQueryDefinition.UpdateMode` | `Async` | Base writes usually stay fast; result visibility can lag |
| `MaterializedQueryDefinition.CreatedUtc` | set to `DateTime.UtcNow` when missing | Definitions always have creation timestamp |
| `MaterializedQueryDefinition.ResultTableName` | `Name` (BL-021) | Query/subscription uses normal table name |
| `window` | none — every group is kept | (**Horizon, 0.5.0**) An `aggregate` with a time bucket or a `topNPerGroup` grouped by a time column may keep only its groups at or after a horizon; a read of anything older is computed from the source. [2.11e](#windows) |
| Routing of a read of the source | auto-routing enabled | A compatible single-source spec — rows, a `group` of aggregates, or a `pick` of one row per key, over HTTP, in the C# client and in the embedded engine alike — is served from an MQ result table that holds every commit the read can see. Routing never changes an answer, only its cost, and there is no per-read switch ([routing](#routing-a-read-to-a-maintained-result)) |
| Result table temperature (**every** query type) | `Auto` | Hot while the tier has room, cold when it does not — the same default an ordinary table has. Declare `storage.storageTemperature` to choose instead. [2.3.1](#where-a-materialized-querys-result-lives) |
| `SubscriptionManagerOptions.MaxLag` | `1 second` | Threshold for lag/backpressure signaling |
| `SubscriptionManagerOptions.MaxQueueDepth` | `10000` | Queue bound for async MQ update processing; past it a query's batches go to its lane's backlog (**WorkloadCore S09, 0.3.0**) |
| `SubscriptionManagerOptions.ProcessingBatchSize` | `100` | Batch size for update queue drain |
| `SubscriptionManagerOptions.MaintenanceBacklogMaxBytes` | `64 MiB` per update lane | (**WorkloadCore S09, 0.3.0**) The backlog a lagging query's batches wait in, charged on the memory budget. Only past it is an update lost: the query is marked stale and rebuilt |
| `BulkLoadOptions.PostLoadMqBehavior` | `Auto` | Affected MQs of all four types are brought current by the server after the commit, in the background, by the table's deferred pass, started at the commit — while the table is loading, once it is quiet (2 s) or at the 60 s bound (**LoadSpeed M.3, 0.4.0**) (**WorkloadCore S10, 0.3.0**; a query the pass cannot fold or replay is rebuilt by a background job after it, **WorkloadCore S17, 0.3.0**); `:commit` waits for them up to `mqWaitMs` (30 s in 0.3.0; **0 — no wait — from the 0.4.0**, LoadSpeed M.2) and reports `mqStatus` (**WorkloadCore S09, 0.3.0**) — in 0.2.0 such a table's queries were written in the load's own commit, before `:commit` returned (**ColumnarCore S12**); wait, do not `:refresh`. `Deferred` left them behind until the table's pass ([Bulk load — deferred loads](bulk-load.md#deferred-loads-and-the-tables-pass)); (**LoadSpeed K31, 0.4.0**) it is folded into `Auto` and refused `400` |

### 2.3.1 Where a materialized query's result lives {#where-a-materialized-querys-result-lives}

**A result table is an ordinary table** (that is the whole point of P50), so it lives in the same hot
tier, obeys the same `storageTemperature`, and is charged against the same per-database and
process-wide hot ceilings as any table you declared yourself.

**A rebuild no longer holds its whole result in memory** (**WorkloadCore S14, 0.3.0**): the table a rebuild writes
flushes into segments while it is written, for every query type (until 0.2.0 only a filter's did), so a large aggregate's
rebuild fits a share far smaller than its result. **An `aggregate`, `latestPerKey`, `firstPerKey` or `filter` rebuild now
writes its result straight into segments, as a bulk load does** (**MqConverge, next train**): its rows never pass through
the table's write buffer or its key index, and nothing is spilled and merged for them; each segment is written with its key
files before the new result is published, and the result's key map is loaded when a keyed write or read first needs it,
as a bulk-loaded table's is. A `topNPerGroup` rebuild does too (**MqConverge, next train**; until then it wrote through the buffer,
flushing as above).

**An `aggregate`, `latestPerKey`, `firstPerKey`, `topNPerGroup` or `filter` rebuild is a batch build** (**MqConverge, next train**): a create, a
`:refresh`, a pooled refresh, a requeued or a restart's rebuild reads the source in its one scan, and a few workers fold it, each
holding a fixed few MB whatever the result's size — no accumulator of every group and nothing written to `_build_runs/`; groups
that do not fit a worker go to partition files, removed when the build ends (and at the next open after a crash that left no resume
point, below). (**MemExact, next train**) They are written where every query spills — the database's `tmp/spill`, or
`Aouda:Spill:Directories` — through the same spill facility: their disk reserved 2 MiB at a time before it is written, the floor
`Aouda:Spill:FloorBytes` kept free for the database's own writes, a full directory failing the build with `DISK_FULL` by name, at
the reservation of the extent it could not have (not part-way through a write), and the bytes counted on the memory accounts. Before, they were
files of the build's own under `tmp/batchfold/`, pre-sized to 256 KiB only. A `filter` folds nothing: its workers hand the rows the scan selects (its predicate is the scan's) to its
writer, projected to its `selectColumns` and the source's key, as its build always wrote them. A `topNPerGroup` keeps each group's best
`n` rows in its workers (ranked as it is maintained: the order value, then the source's key) and writes them once each. The rows a worker has finished and
not yet written are held inside its fixed share too (a quarter of it), plus the memory the budget grants at once for the rows that keep a
result in few segments; when the budget refuses that, the rows are handed to the writer there, never held past the grant. A worker's
rows cut there go on in the segments they were filling; only the small pieces the build keeps to write together at its end can become a
few segments of their own. A build holds no more than its workers' shares and what the budget granted.
The finished groups and rows are written into segments as above. An `aggregate` with no computed output has its finished groups handed to the writer as columns, straight from the workers' fold (**MqConverge BO2, next train**): no row is built for a group on the way and the writer copies a column at a time, so a build whose groups are nearly its rows (a minute candle with no window over years of history) allocates about a quarter of the memory for each group that it did; any other query's rows are handed one at a time, as before. A result without a window has **each segment in its key order**, whichever worker or partition finished them (**MqConverge, next train**; until then a build on more than one worker wrote its workers' groups mixed, and its segments carried no key order for a read to use). The build reads the source's segments in the order of their keys (**MqConverge, next train**), so when their key ranges do not overlap each worker's result segments continue one another: a few segments a worker. **Rows still in the source's write buffer** — a trickle of commits landing during the build — are read first and their groups noted, and the segments are still folded in order: a group the buffer also holds is finished together with the buffer's rows (**MqConverge, next train**; until then one buffered row made every group fold by its key's hash, and a daily candle of two million groups was written in about a thousand segments). A buffer of more rows than a worker holds groups is not read first, and the build folds by hash. A build that folds by hash (overlapping segments, a grouping that skips the sort's first column, a large buffer) writes each of its partitions in key order as one run of segments — a few segments a partition, not one for each table of groups it merged (**MqConverge, next train**). A windowed result, whose segments are cut by time, is still written a segment a time slice in no key order, and so is a `topNPerGroup`'s, which is keyed by its source's key (or by its content, below). Every query of these types over one source shares the scan.
**A batch build resumes** (**MqConverge, next train**). It reads its source a few million rows at a time, and after each such
chunk it checkpoints: the groups its workers hold go to their partition files, the result rows written so far are committed, and
a resume point naming both and the source segments read is written under `tmp/batchfold/cursors/`. (**MemExact, next train**) The
partition files a resume point names are sealed at the checkpoint — each file's pages listed in it, checked by checksum, synced to disk —
and are kept in the spill directory (a directory `durable-…` of the build's own) across a close or a crash while a resume point names
them; a file whose list does not check makes the resume point unusable, and the build reads from the first row. A resume point of the
format before this one is not used. A build stopped for capacity
(refused memory, out of managed heap, the log full), by a close or by a crash keeps them, and its next attempt — the requeue, a
`:refresh`, or the rebuild after a restart — reads only the segments it had not read. After a memory failure that attempt runs on
at most half the workers. The resume point is not used, and the build reads its source from the first row (counted in
`restartsFromRowZero`, [below](#rebuild-loop)), when a segment it read has changed since (a row deleted from it, or compacted or
merged into another) or an older segment was compacted away (the source's segments moved under the ones it read), when a segment was
added since — a flush of the write buffer, a load — whose rows fall in the key range of a segment it folded in key order, when the source's
write buffer now holds rows of a group a segment it folded in key order already wrote (that segment wrote the
group without them, **MqConverge, next train**). A segment folded in key order leaves its first and last group open for the rest of the
source, so a trickle into new groups does not stop a resume, nor does a trickle at the newest time into a table partitioned by series
(each segment holds one series, and a candle's open bucket is its segment's last group): the buffer's rows are folded with the rest.
Nor does a flush of the trickle between two attempts: the resume point names the segments it read by id, and a segment added since
outside those ranges is read as one it had not read, wherever it sorts (**MqConverge RC1, next train**; before, such a flush made every
build of the source start over). A write buffer of more rows than a worker's residual table holds is not probed, and then a segment folded
in key order can no longer be shown to hold its groups alone: the build starts over, and its line says so. A group with a null key, or one of a grouping whose queries are top-N with no
aggregate (a top-N's result is keyed by its source's key or its content), counts as written. The resume point is also not used when a query's definition,
result columns, window or retention cut moved, or when the queries rebuilt together over the source are no longer the same set. A
resume point written by another version is never read: the server discards it when it opens, counted in `restartsFromRowZero` for each
of its queries, with their line. A build that publishes, or fails for any other reason, removes it.
**A load into a source that held nothing before it is a batch build too** (the first load into a fresh table): the table's pass
hands the query to the rebuild rather than folding the load's every group itself. Any later load is folded, or applied as inserts,
by the pass, as before — also into a result that is still empty, such as a `filter` whose predicate matches nothing yet or a
windowed query while history below its window loads, which a whole build at every load would have read in full each time. A
query built on such a query's result (a `topNPerGroup` over a rollup) is rebuilt from the new result once it publishes, as after any
whole build of its upstream: until then it is behind, and a `:commit` that waits for the load's queries (`mqWaitMs`) does not wait
for it — `mqStatus` is `"behind"` as soon as the others are current (**MqConverge, next train**). Every
column type a query can group, order or aggregate by is folded (**MqConverge, next train**; until then a group-by over a `Double`, a `min`,
`max` or order over a string or a bool, an unsigned, `Date`, `Guid` or `Decimal128` column and more than four group-by parts were not).
A query over another query's windowed result is a batch build too (**MqConverge, next train**): its source's stored segments and
the part computed from the source below them are folded once, in one scan with the result's other readers; so is a query that
selects an array column, whose values are carried through the fold as they are stored. A query the batch build cannot build — one
that groups by more than 64 parts — is
refused at create (`400 INVALID_REQUEST`, `cannot be built: <reason>`; [§2.11b](#211b-what-a-rebuild-costs-and-what-bounds-it));
(**Freeze-1, next train**) a `Vector` column, which was refused too, is gone: a vector is a `Float32[]` column, carried as any array column (its result column
carries no `vector` declaration, so a `nearest` source does not search a result);
until this release those kept an older build that partitioned
and spilled. Ties on the order column (`first`, `last`, latest- and first-per-key) are
broken by the source's primary key, as on every other path.

**A maintained result's own write buffer flushes on the same triggers as
any table's** (**WorkloadCore S17a, 0.3.0**): in 0.2.0 the maintenance pinned it in memory between checkpoints, whatever
its `storageTemperature`, so a large result held its rows in the buffer until the next checkpoint.

**While memory allows, a result's write buffer is not sealed early** (**BL-910, 0.4.0**). A result is rewritten by
every load that reaches its groups, so sealing it at the small seal size an append-only table is sealed at made it a run
of small segments — one more flush, more key-index work and one more segment for every later write to look through, and
a group rewritten after its flush written again. While the database's write buffers hold **less than half of its
write-buffer ceiling** (`T11`, 15 % of the database's budget — [defaults](defaults-reference.md#memory-maxtotalrambytes-and-what-it-splits-into)),
a result's buffer is **not sealed at the seal size or flushed on idle**: it flushes at its own per-table bound (`T16`, or
the per-table row trigger), at a checkpoint, or under memory pressure — at half of `T11` and above, the ordinary rules
apply. Expect fewer, larger result segments, and more result rows in the write buffer between checkpoints. Nothing is
pinned and nothing is refused: the buffer's bytes are charged and governed as before, and `storageTemperature` still
decides where a flush writes. [Sizing](sizing.md#mq-result-residency) says the same from the memory side.

**Residency is policy, not a property of the query type.** With no declaration, every result table —
`aggregate`, `latestPerKey`, `firstPerKey`, `filter`, `topNPerGroup` alike — defaults to **`Auto`**:
hot while the tier has room, cold when it does not, demoted and promoted by the ordinary sweep.

That is a default, not a recommendation. **`Auto` is the right answer when you do not know; it is
rarely the best answer when you do**, and the table below is how to decide.

#### Choosing a temperature

`storage.storageTemperature` on the query's schema entry takes `Auto`, `HotOnly` or `ColdPreferred`:

<!-- form of golden: mq-aggregate, as a declaration (no `database`) -->
```json
"materializedQueries": {
  "candles_bid_1m": {
    "spec": {
      "from": { "table": "quotes" },
      "group": {
        "by": [
          { "expr": { "type": "colRef", "col": "ticker" } },
          {
            "expr": {
              "type": "call", "fn": "dateTrunc",
              "args": [ { "type": "literal", "value": "minute" }, { "type": "colRef", "col": "time" } ]
            },
            "as": "time"
          }
        ],
        "aggregates": [ /* … */ ]
      }
    },
    "storage": { "storageTemperature": "ColdPreferred" }
  }
}
```

Valid values are `Auto`, `HotOnly` and `ColdPreferred`; an unrecognised one fails **at schema apply**
with `Invalid storageTemperature '…' on materialized query '…'`, not at query time.

| Your result is… | Declare | What you get |
|---|---|---|
| **Large, historical, append-shaped** — candles, rollups, daily aggregates, anything keyed by a time bucket | **`ColdPreferred`** | No hot segment is ever created, at any ceiling. The bytes are on disk; the page cache serves the recent end. This is the right default for most analytical results. |
| **Genuinely small and read on every request** — a few thousand keys at most, a dashboard header, a per-user summary | **`HotOnly`**, bounded by `residency.hot.ceiling`, or a **`residency.hot.pin`** (**MemExact, next train**) | A pin of bytes is a reservation, admitted or refused `409 RESIDENCY_PIN_REFUSED` with the numbers when you declare it on the result table ([sizing](sizing.md#declaring-residency-in-bytes-memexact-next-train)). A result's maintenance is **never refused** for its pin (**WorkloadCore S14, 0.3.0**; a refusal used to leave the query stale until a rebuild): past its budget it keeps being maintained, and under heap pressure its segments are demoted last, as `hotOnlyBackstop: DemoteAnyway` would. |
| **Recent hot, historical cold** — a live feed whose tail is queried constantly and whose history is queried rarely | **`Auto`** + `residency.memoryRowCap` | The maintenance sweep demotes least-recently-accessed segments first, so the cap self-scales without your knowing the arrival rate. |
| **You genuinely do not know** | **`Auto`** (or declare nothing) | Hot while the tier has room, cold when it does not. The engine decides per flush. |

🔎 **`ColdPreferred` creates no hot segment at all**, at any ceiling. A flush writes exactly **one**
representation and decides which at flush time, so the cost is avoided rather than deferred to a
sweep.

#### Residency is not declarable in the schema file — only temperature is

⚠️ The `storage` block on a `materializedQueries` entry accepts **`storageTemperature` only**. There
is no `residency` key there, so `memoryRowCap`, `memoryFilter`, `hotOnlyBackstop` and the tiers' declarations (`residency.hot`,
`.keyMap`, `.keyCache` — **MemExact, next train**) cannot be declared alongside the query.

Set them on the **result table** afterwards, through the ordinary table-policy endpoint — the result
table's name is the query's name:

```http
PUT /api/databases/finance/tables/candles_bid_1m/policy
Content-Type: application/json

{
  "storageTemperature": "Auto",
  "memoryRowCap": 50000
}
```

Sentinel convention applies as it does on any table: omitted means *leave unchanged*, `0` **clears**
a `memoryRowCap`, `""` clears a `memoryFilter`, `{}` clears a residency tier. A declaration on the result table is the query's: a
rebuild or a refresh builds the result again and carries it (**MemExact, next train**). See
[Hot/Cold Storage](hot-cold.md#211-api-and-cli-coverage-reference-complete--gap-aware).

⚠️ **A destructive schema replace recreates the result table**, and the policy you set by hand does
not survive it — changing a query's definition at the same name is a drop-then-create. Re-apply the
policy after any such change, or keep the result at `ColdPreferred` via `storage`, which *is* carried
in the schema.

#### Why a row cap is the right bound for a candle table

A **count** bound is the right shape for *"keep the recent window resident"*, and a **duration** is
the wrong one: a duration cannot be honoured without knowing the arrival rate — at 1.25 MB/s, "keep
24 hours" is **108 GB**, which would have to be refused when you declared it. A count needs no such
input and self-scales across a 1 ms tick feed and a 1-minute candle alike.

**What makes it work is the ordering underneath.** A time-bucketed `aggregate` result table is
clustered by its leading derived time bucket, and the maintenance sweep demotes the
least-recently-accessed segment first — so on time-ordered data that is a good proxy for *keep recent
buckets resident, send historical ones to cold*. Measured end to end: **400 minute-buckets under a
50-row cap stay queryable, complete and gap-free** while the resident footprint stays bounded.

🔎 **Only the leading time bucket clusters.** A plain group-by carries no temporal order, so
clustering on it would cost a sort on every seal and buy nothing; a second bucket over the same
column is already ordered by the first. `filter`, `latestPerKey`, `firstPerKey` and `topNPerGroup`
results are keyed by identity rather than time, and are not clustered.
(**Horizon, 0.5.0**) A **windowed** result is the exception both ways: it is clustered by its window column alone — an
aggregate's window bucket even when another bucket comes first, a `topNPerGroup`'s window column — and its segments are cut by
time slice ([2.11e](#window-expiry)).

### 2.3.2 Who may read a result: its own statements

(**BL-1464, 0.16.0**) **A materialized result is a table of its own for access.** A read of it — the materialized-query endpoint, a `/query`
on the result — needs a `read` statement on `<db>/table/<result>`, and its rows are the ones that statement's `where` admits; a named query
over it needs an `execute` statement on the query. **The source table's statements play no part:** a statement on the source alone admits
nothing of the result, and a caller whose `read` on the source has a `where` is not scoped by it on the result. So write the result's
statements when you declare the query, with a `where` on a column the result carries (for example the tenant as a `group.by` key); a wildcard
(`<db>/table/*`, as the built-in roles hold) covers the results too. Up to 0.15 a result carried its source's security. An
unconditional statement on a result that another statement restricts is audited as `unconditional_access` (`operation` `materialized-query`).
See [Row conditions](../auth/authorization.md#row-conditions).

**A materialized query declares no security of its own**, and neither does a table (**BL-1464, 0.16.0**). A security member in either is
`400 SCHEMA_UNKNOWN_MEMBER` (`aouda plan`: the same finding, with the JSON pointer of the member). Delete the member, and write a statement.

(**BL-418, 0.9.0**) **An embargoed caller cannot read a result.** A result is computed once for every
reader, so it cannot be cut by one caller's delay: its query endpoint, a `/query` or named query that names it, and a subscription to
it answer `403 AUTH_EMBARGO_UNSUPPORTED` when every statement that admits the caller to the result carries
[`embargoSeconds`](../auth/authorization.md#embargo); another statement without one lifts it.
The caller's reads of the source table itself work, with the cutoff applied as any read's row condition is — and a read that is
restricted by a row condition is not routed to a result at all ([routing](#routing-a-read-to-a-maintained-result)):
the source answers it.

## 2.4 Availability status (implementation honesty)

### Available now

- Core infrastructure:
  - MQ definition/catalog/store/status lifecycle (`Building`, `Ready`, `Rebuilding`, `Error`).
  - Create/drop/list/status over HTTP (`POST` / `DELETE` / `GET …/materialized-queries`), in the C# client and the TypeScript client, and in the .NET engine.
- Implemented query patterns (defined by a spec, the kind derived — [2.1.3](#defining-a-materialized-query)):
  - `Filter`, `Aggregate`, `LatestPerKey`, `FirstPerKey`, `TopNPerGroup`.
- Aggregate MQ extensions (P28):
  - `first` / `last` aggregates with an `orderBy` of one column, enabling OHLC (Open/High/Low/Close) candle patterns ([2.7](#27-core-concepts-and-mental-model)).
  - Time-bucket group-by items: `dateTrunc` of a column with the unit `minute`, `hour`, `day`, `week`, `month` or `year`, alongside plain column group-by. A bucket's output has its source column's type: a bucket of a `Timestamp` column is a `Timestamp`, of a `Date` column a `Date`.
  - The stored definition holds the spec (format 4). A definition stored in the earlier form (a type and a config) is refused when it is read — `FILE_FORMAT_REFUSED: kind=mq-definition found=3 expected=4` — and there is no migration: drop and re-create the query from a spec.
- Incremental maintenance:
  - Update routing via `MaterializedQuerySubscriptionManager` with `Async` and `Sync` modes.
  - Guard against infinite loops for result-table events.
- Table-based result storage:
  - MQ results are regular catalog tables (compaction/hot-cold/persistence integration).
  - Unified namespace (no `_mq_` prefix).
- Windows (**Horizon, 0.5.0**): an aggregate with a time bucket or a top-N (or a pick of one row per key) grouped by a time column may declare
  `window: { keep }`. Its result keeps only the groups at or after its horizon, maintenance builds nothing below it, a read below it
  is computed from the source, and expiry drops whole segments without writing. See [2.11e](#windows).
- Planner integration:
  - Auto-routing from a read of the source table (a spec read, `POST …/query`) to a matching MQ in `Ready` state — and, since **ColumnarRead S18**, only when it is current ([routing](#routing-a-read-to-a-maintained-result)). (**MqConverge CT1, next train**) A query `Rebuilding` over a result it had published counts as `Ready` here, by the same rule as a token's. The answer says where it came from: `stats.routedTo`.
  - Routing decision visibility: the engine's `ExplainRoutingAsync`. A read has no per-read routing switch, because a routed answer is the table's answer.
- Streaming behavior:
  - Subscribe to MQ results through normal table subscription path.
  - No protocol-level MQ target-kind required.
- MQ rebuild (P31 / ADR 0036, ingest-fed path P46):
  - `engine.RefreshMaterializedQueryAsync(name, ct)`: explicit on-demand full rebuild using a shadow-build pattern (still a scan of the source). The result table remains readable throughout (with stale data). State transitions `Rebuilding` → `Ready`; errors transition to `Error` (never left in `Rebuilding`). (**MqConverge, next train**) A rebuild its `ct` cancels is no error: each query it was rebuilding goes back to the state it left — `Ready` over the result it served, with the holes it had and one for any commit that landed while it ran, which its heal owns (or `Error`, with its own message) — and the call throws the cancellation. Its `ct` cancels the rebuild only when the call started its source's scan; one that joined a running scan stops only its wait (one scan of a source at a time, [2.11b](#211b-what-a-rebuild-costs-and-what-bounds-it)). Before, the query was left in `Error`, and nothing rebuilt it but another `:refresh`. Background work that was waiting on the rebuild the call started — a refused rebuild's requeue, a bulk load's pass — asks for a rebuild again rather than ending with it, so an `Auto` load's `MqRebuildCompleted` does not fail for another caller's cancellation (**MqConverge, next train**).
  - Auto after `BulkLoadAsync`: (**WorkloadCore S10, 0.3.0**) when `PostLoadMqBehavior.Auto` (the default), the load records a pending job and the table's [deferred pass](#deferred-loads) starts at its commit and brings affected materialized queries of **all four types** (`Aggregate`, `Filter`, `LatestPerKey`/`FirstPerKey`, `TopNPerGroup`) current: a fold of the load's segments for every query the fold can plan, the load's rows applied as inserts for any other query directly over the table, a rebuild for the rest (**WorkloadCore S17, 0.3.0**: a background rebuild job, started after the pass, not inside it). (**MqConverge, next train**) An `Aggregate`, `LatestPerKey`, `FirstPerKey` or `Filter` query over a table that held nothing before the loads the pass applies — the first load after its create over an empty table — is not folded: a load into an empty source is a whole build, and the pass hands it to that rebuild job, which builds it by the [batch build](#where-a-materialized-querys-result-lives). A result that stays empty over a table that holds rows (a filter that matches nothing yet) is maintained by the pass like any other. Multi-table and transform loads take the same path. The load does no materialized-query work while its rows stream and is not paced to a drain. Before S10 the queries accumulated during the load's own pass over rows and were published by shadow-swap at commit (the ingest-fed path, P46), with the exception that follows. (**BatchFirst S12, 0.1.40**) When every query over the table is an `Aggregate` or `LatestPerKey`/`FirstPerKey` the engine can fold, the load was folded after its commit by the table's [deferred pass](#deferred-loads) instead, started at once — from the fold the load made while its segments were written (gone in **WorkloadCore S10**: the pass reads the load's segments), or, for a load whose fold the memory governor refused, that spilled, or whose table's queries changed during it, from its segments. (**WorkloadCore S09, 0.3.0**) Every `Auto` load's maintenance runs after the commit point, in the background, and `mqRebuildStatus` at commit is `Pending` or `InProgress`; `:commit` waits for the queries up to `mqWaitMs` and reports `mqStatus`. In 0.2.0 (**ColumnarCore S12**) such a load wrote its queries before it returned, with `mqRebuildStatus` `completed`. `MqRebuildCompleted` waits for it and for the queries built on the results, and each query is visibly behind (`isStale`, `currentLagMs`, `pendingDeferredJobs`, `current: false`) until it is done. The work under `MqRebuildStatus.InProgress` reads only the load's segments, not a second full scan of the table; a query the pass can neither fold nor apply is rebuilt, by a background rebuild job after the pass (**WorkloadCore S17, 0.3.0**), and `MqRebuildCompleted` waits for that rebuild too. Source tables at durability `memory` (`MemoryOnly` before **Lead S26, 0.6.0**) are a no-op — a bulk load into one is refused. **Do not** also call `:refresh` for those tables — wait on `MqRebuildCompleted` / `mqRebuildStatus` instead ([Bulk load — do not hand-refresh](bulk-load.md)).
  - `BulkLoadJobHandle.MqRebuildStatus` enum (`Pending / InProgress / Completed / Skipped / Failed`) and `MqRebuildCompleted` Task for callers that need to await completion before querying.
  - Replica rebuild: `BulkLoadReplicaCoordinator.MqRebuildScheduler` delegate triggers rebuild after all bulk-load segments are fetched on the replica.
  - HTTP: `POST /api/databases/{db}/materialized-queries/{name}:refresh` with `?await=true/false`.
  - C# client: `client.MaterializedQueries.RefreshAsync(name, awaitCompletion, ct)` — (**MqConverge, next train**) it returns the outcome and the refresh's `Token`; wait for it with `WaitUntilCoveredAsync(names, token)`.
  - TypeScript client: `client.materializedQueries.refresh(name, { await: true })`.
  - CLI: `aouda mq refresh <name> [--await]`; `--skip-mq-refresh` flag on `aouda table bulk-load`.
  - **Pooled refresh (BL-474)**: several queries over one source table are rebuilt from a *single*
    traversal of it. `POST /api/databases/{db}/materialized-queries:refresh` (collection-level),
    `engine.RefreshMaterializedQueriesForTableAsync(sourceTable, staleOnly, ct)` /
    `RefreshMaterializedQueriesAsync(names, ct)`,
    `client.MaterializedQueries.RefreshTableAsync(...)` / `RefreshManyAsync(...)`, and
    `aouda mq refresh --source-table <table> [--stale-only]`. See
    [§2.11a](#211a-refreshing-several-queries-at-once-pooled-refresh). No TypeScript client surface
    yet. The refresh finishes current, including commits that land while it scans, and does not read the source
    table a second time. A commit already in the snapshot that scan read is not applied again; a commit that becomes
    visible after it is applied once, in order, before the refresh returns. A maintenance-feed failure during the scan
    still leaves the query stale. The frontier is that snapshot's position and the commits the new result actually
    applies, not the database log head. A bulk-load job the snapshot did not read stays owed, and the refresh does not claim
    current over it.
  - **Memory budget**: a rebuild's workers hold a fixed share each, and groups that do not fit go to partition files
    (**MqConverge, next train**: every rebuild is a batch build; until then a build that outgrew its grant partitioned and
    spilled through its build table, **WorkloadCore S12, 0.3.0**), so it is never retired for its size; a rebuild
    refused for capacity leaves the query readable, stale and requeued, never in `Error` — unless it can never fit, which
    is `Error` with the reason (**MqConverge, next train**). See
    [§2.11b](#211b-what-a-rebuild-costs-and-what-bounds-it).

### Planned / proposed

- Explicit roadmap/backlog items still open:
  - BL-010: JOIN support in materialized queries. A read joins in its spec; a materialized query's spec with `joins` is refused `QUERY_SHAPE_NOT_MAINTAINABLE` at `/spec/joins`.
  - BL-053: Distinct `MATERIALIZED_QUERY_NOT_READY` subscription error code.
  - Incremental MQ rebuild (segment-scoped) — P31 implements full rebuild only; incremental deferred.
  - Cross-MQ dependency ordering (MQ whose source is another MQ result table).
  - WebSocket/SSE rebuild progress stream — callers currently poll `mqRebuildStatus`.

### Reserved / not yet wired

- None for MQ pattern types: `FirstPerKey` (the least order value per key, not arrival order) and `TopNPerGroup` (N rows per group; in-memory working set) are implemented. Query / subscribe the Top-N result table by name — the router does not route a read of the source to it.
- **A `TopNPerGroup` over another query's result keeps its groups in memory (**ColumnarMerge S04, 0.2.0**).**
  When the source of a top-N is another materialized query (the "leaders over daily volume" shape), the
  query holds every member of each group it has seen, ranked, and needs no read-back per commit: a deleted
  winner, a winner whose value gets worse and a row that moves to another group are all answered exactly,
  where before they marked the query stale and rebuilt it. The memory is reserved with the server's memory
  governor; if it is refused, the query keeps working the previous way (correct, slower). A top-N directly
  over a source table is unchanged.

Note: TypeScript and HTTP management surfaces for MQ lifecycle (create/drop/list/status) were shipped in P16 Epic H (task H.3) and are no longer reserved. See §2.11 for the API reference.

## 2.5 Phase coverage matrix

| Phase | Tasks/Reports | Delivered capability | Undone/deferred | Backlog link |
|---|---|---|---|---|
| P4 | Epic H tasks/reports (`Task1`, `Task2`, `Task4`, `Task5`, refactor completion) | Core MQ infra, latest/aggregate/filter, table-based storage, incremental updates | FirstPerKey/TopN shipped later as BL-187 | `docs/BACKLOG.md` BL-010, BL-009 |
| P4 | BL-020 report | Auto-routing matcher + planner integration + route telemetry | No cost-based or JOIN-aware routing | `docs/BACKLOG.md` BL-010 |
| P4 | BL-021 report | Unified table namespace and bidirectional name-collision checks | N/A (landed) | `docs/BACKLOG.md` BL-021 complete |
| P4 | R10.4 report | Immediate query visibility for unflushed HRA data | Does not by itself solve post-flush duplicate bug in P11 handoff | `docs/tasks/P11/P11-Fix-R8-MaterializedQueryFlushIntegrationTests-Report.md` |
| P10 | S10 spec/report intent | Standard table subscription path for MQ result tables | Distinct not-ready error code deferred | `docs/BACKLOG.md` BL-053 |
| P11 | R8 fix report (handoff) | Honest documentation of unresolved duplicate-row issue; test-relaxation reverted | Engine-side fix still pending | `docs/BACKLOG.md` BL-019 |
| P28 (S2) | `docs/tasks/P28/MarketData-Gaps-S2-MQ-OHLC-Candles.md` | `FIRST`/`LAST` aggregate functions with `orderByColumn`; derived time-bucket group-by expressions (`TruncateToHour`, `TruncateToMinute`); `AggregateConfig` v2 (backward-compatible); `TimeBucketTruncator` | OHLC quantile/volume aggregates deferred | P28-COMPLETION |
| P31 (S1+S2) | `docs/tasks/P31/` | `RefreshMaterializedQueryAsync`, shadow-build, auto-trigger after `BulkLoadAsync`, `BulkLoadJobHandle.MqRebuildStatus`/`MqRebuildCompleted`, replica rebuild hook, HTTP refresh endpoint, C# + TS + CLI surfaces | Incremental rebuild from cold-segment arrival outside a bulk load; cross-MQ dependency ordering; WebSocket rebuild progress | ADR 0036 |
| P46 | `docs/tasks/P46/` | Ingest-fed materialization: `Auto` bulk loads accumulate all four MQ types during the load's own pass; scan-fed path retained for `:refresh`, fallback, restore (**WorkloadCore S10, 0.3.0**: replaced by the table's pass) | Incremental maintenance from cold-segment arrival outside a bulk load; cross-MQ dependency ordering | ADR 0036 D-9…D-15 |

## 2.6 Capability coverage matrix

| Capability | Implemented | Partial | Missing | Primary evidence | Notes |
|---|---|---|---|---|---|
| Define/register/drop materialized queries | Yes | No | No | P4 Task1 report, `AoudaEngine.CreateMaterializedQueryAsync(name, spec, …)` | A query spec; the kind is derived ([2.1.3](#defining-a-materialized-query)). HTTP, C#, TypeScript and the .NET engine |
| Latest-per-key materialization | Yes | No | No | P4 Task2 report, `LatestPerKeyApiTests` | Includes initial build and incremental updates |
| Aggregate materialization | Yes | No | No | `AggregateApiTests`, storage maintainer tests | Grouping logic has known BL-019 investigations |
| Filter materialization | Yes | No | No | P4 Task4 report, `FilterApiTests` | Incremental updates handle insert/update/delete paths |
| Async/sync update modes | Yes | No | No | P4 Task5 report, subscription manager code | `Async` default; `Sync` commit-path updates |
| Auto-routing of base queries to MQ | Yes | No | No | BL-020 report, `MaterializedQueryAutoRoutingTests` | A spec read of the source; no per-read bypass (a routed answer is the table's answer) |
| Unified namespace (MQ name == table name) | Yes | No | No | BL-021 report, `ResultTableName`, table listing behavior | Applies to query and subscription paths |
| Subscribe to MQ result streams via table API | Yes | No | No | P10-S10, client streaming tests | No special protocol field required |
| FirstPerKey maintainer/runtime | Yes | No | No | BL-187; a `pick` of one row ordered ascending | The least order value per key, not chronological first-arrival |
| TopNPerGroup maintainer/runtime | Yes | No | No | BL-187; a `pick` of `n` rows; working set in memory | Query the result table by name; no planner auto-route. Source must have a PK. |
| HTTP/TS API for MQ lifecycle management | Yes | No | No | `MaterializedQueriesController`; P16 SH2; C# `MaterializedQueriesApi.CreateAsync`; TS `materializedQueries.create(name, spec, options)` | Create from a spec, drop, list, status, refresh |
| Correct no-duplicate result-table reads after flush | No | Yes | No | P11 R8 handoff report | Known engine bug |
| `first` / `last` aggregate functions with ordering | Yes | No | No | P28 S2, `AggregateMaintainer` | Enables OHLC candle patterns; an `orderBy` of one column; the source's key breaks an order tie ([2.7](#27-core-concepts-and-mental-model)) |
| Derived time-bucket group-by expressions | Yes | No | No | P28 S2, `TimeBucketTruncator` | `dateTrunc` of a column: `minute`, `hour`, `day`, `week`, `month`, `year`; a bucket's output is a `Timestamp` |
| Explicit on-demand MQ rebuild | Yes | No | No | P31 S1, `engine.RefreshMaterializedQueryAsync(name, ct)` | Shadow-build; result readable with stale data throughout; state `Rebuilding` → `Ready` |
| Auto-rebuild after `BulkLoadAsync` | Yes | No | No | P31 S1 + P46, `PostLoadMqBehavior.Auto`, the table's pass (WorkloadCore S10) | All four MQ types brought current by the table's pass, started at the commit (**WorkloadCore S10, 0.3.0**; they accumulated during the load before); queries it cannot fold or apply are rebuilt. `memory` sources skipped (`MemoryOnly` before Lead S26) |
| `BulkLoadJobHandle.MqRebuildStatus` / `MqRebuildCompleted` | Yes | No | No | P31 S1, `BulkLoadJobHandle.cs` | Enum: Pending/InProgress/Completed/Skipped/Failed; awaitable Task |
| Replica MQ rebuild after bulk-load | Yes | No | No | P31 S1, `BulkLoadReplicaCoordinator.MqRebuildScheduler` | Triggered after all segments fetched; factory via `engine.CreateReplicaMqRebuildScheduler()` |
| HTTP `POST .../materialized-queries/{name}:refresh` | Yes | No | No | P31 S2, `MaterializedQueriesController` | `?await=true` waits; `?await=false` fire-and-forget |
| C# client `MaterializedQueries.RefreshAsync` | Yes | No | No | P31 S2, `src/Aouda.Client/MaterializedQueriesApi.cs` | `awaitCompletion` parameter |
| TypeScript `materializedQueries.refresh(name, {await})` | Yes | No | No | P31 S2, `aouda-client-ts/src/materialized.ts` | — |
| CLI `aouda mq refresh <name> [--await]` | Yes | No | No | P31 S2, `src/Aouda.Cli/Commands/MqCommand.cs` | Also `--skip-mq-refresh` on `aouda table bulk-load` |

## 2.7 Core concepts and mental model

- `MaterializedQueryDefinition`:
  - Durable definition: the query's **spec**, update mode, storage preferences, window and currency. The source table, the kind and the maintainer's configuration are derived from the spec each time the definition is loaded; none of them is stored ([2.1.3](#defining-a-materialized-query)).
- `MaterializedQueryEntry`:
  - Runtime catalog entry with current state and status metadata.
- Result table:
  - A normal Aouda table produced/maintained for an MQ definition.
  - Under BL-021, its name is the MQ name.
- Maintainer:
  - Pattern-specific logic that builds initial state and applies incremental updates.
- Update mode:
  - `Async`: enqueue and apply later — every commit, insert included (**WorkloadCore S09, 0.3.0**); in 0.2.0 an insert's
    aggregates and latest/first-per-key queries were maintained inside its own commit (**ColumnarMerge S11**; see below).
  - `Sync`: fed exactly as `Async` (**WorkloadCore S09, 0.3.0**): both are queued at the commit and neither is dropped below the backlog's
    bound. A `Sync` query only ignores `maxCoalesceMs`.
- Freshness knob, `maxCoalesceMs` (**ColumnarMerge S10, 0.2.0**):
  - How long an `Async` query's incremental batches may wait so that they are applied together — one write per
    changed group instead of one per commit. `0` (the default) applies each batch as it comes. Staleness is bounded
    by the knob plus one commit; a flush (and a clean shutdown) applies what is held at once. Set it on the query in
    `aouda.schema.json` (`"maxCoalesceMs": 100`; 0 to 60000; part of the query's body, so changing it replaces the
    query) or in place with `SetMaterializedQueryMaxCoalesceMsAsync`. Ignored by a `Sync` query.
- Currency, `currency` (**Lead S27b, 0.6.0**; ADR 0066 `D-4`) — how the result is kept, declared per query:
  - `current` (the default): maintained off each commit, as everything above describes.
  - `rebuild`: **never maintained incrementally.** A commit to a source marks the query behind — `current: false`,
    `isStale: true` with a `staleReason` naming its currency — and it is not routed to, so a read of the source is answered
    from the source (never from a stale result). It is rebuilt, one scan of the source for every `rebuild` query over it,
    once the source has been quiet for 2 s, after a bulk load into it (the load's pass rebuilds it rather than folding the load
    in), or on `:refresh`. ⚠️ **Under a steady stream of writes it may never be current** (**Lead group 6 review, 0.6.0**):
    a rebuild also starts at most 60 s after the first change, but a commit that lands while it runs leaves the query behind
    again, so a source written more often than a rebuild takes keeps a `rebuild` query behind — and rebuilding about once a
    minute (BL-1149). Choose `current` for a source that never goes quiet. A restart rebuilds it if its
    source changed after its checkpoint, rather than folding the change forward. It is meant for a query over a table that
    takes its data in bursts — loads, batch jobs — where readers can wait for the burst to settle (DuckDB's "rebuild after the
    load"). It is **not yet the cheaper level on a bulk load** (**Lead S27c, 0.6.0**): one 1 M-row load into the six
    Equity trade results cost 59.1 CPU-s per million rows at `rebuild` against 36.4 at `current`, because a rebuild reads the
    source row by row and writes the whole result through the insert path (BL-1148).
  - A `:commit` that waits for its queries (`mqWaitMs`) does not wait for a `rebuild` query: its rebuild runs after the commit,
    when the source is quiet. (**MqConverge CT1, next train**) For the same reason a `rebuild` query is not covered for a token once
    a newer commit has landed, until a rebuild publishes with no commit during it ([waiting for a refresh](#waiting-for-a-refresh)).
    A read that presents a token (`?at_least=`) to a `rebuild` query waits until the query is current,
    which takes the quiet period (2 s) plus the rebuild: with the default `waitMs` (250 ms) such a read right after a write answers
    `409 TOKEN_UNSATISFIED`, so give it a `waitMs` above that. A read of the result with no token still answers from the
    result while it is behind, with the token of what the result holds — honest, and between a change and its rebuild that is the
    normal state. `updateMode: "sync"` and `maxCoalesceMs` are refused beside `rebuild` (there is no incremental
    batch to shape). Declared in `aouda.schema.json` (`"currency": "rebuild"`) or `currency` on `POST …/materialized-queries`;
    the status reports it (`currency`). A change of level replaces the query.
  - (**BL-935, 0.3.0**) A change in place is durable and safe to run concurrently: the query's `definition.json` is
    written whole to a temp file of its own, fsynced and renamed into place, one writer at a time. Before, two changes of
    one query at once failed one of them, and a cancelled change could leave the definition empty — and the next open
    refused the database.
  - Measured: 150 commits of 10 rows into 5 groups wrote 134× fewer result rows with a 500 ms window; at 50,000 rows/s across the nine Equity queries a 100 ms window cut maintenance CPU by a third (111 → 76 CPU-s per million rows) and the worst staleness p99 from 23 s to 13 s.
- Maintenance off the commit (**WorkloadCore S09, 0.3.0**): every commit — insert, upsert, update, delete, merge — hands its change
  batch to its queries' maintainers at the commit, in the table's commit order and without waiting, and they apply it in
  the background. A query is current for a reader only once its maintainer has applied every commit the reader may see
  ([the one rule](#routing-a-read-to-a-maintained-result)), so right after an insert returns its queries may be a moment
  behind: read with the insert's consistency token (`token` / `X-Aouda-Token`) to wait for them, as for any other write.
  A lagging query's batches are not dropped: what its queue cannot take waits in a backlog charged on the memory budget,
  and only past the backlog's bound (64 MiB an update lane) is the query marked behind (`isStale`, reason "Maintenance
  backlog past its bound …") and rebuilt. Before, an update waited 250 ms for room in a full queue and was then dropped,
  leaving the query stale until a rebuild (BL-427). This replaces maintenance inside the insert's commit (**ColumnarMerge
  S11, 0.2.0**), in which an insert wrote its table's aggregate and latest/first-per-key queries before it returned —
  current at the acknowledgement, paid for in the insert's own latency and in one commit at a time per table.
- Resident state (**ColumnarMerge S10, 0.2.0**): an aggregate's and a latest/first-per-key query's result rows
  stay in RAM between commits, so a commit takes the rows it changes from memory instead of reading them back
  (up to 262,144 keys per query, charged to the memory governor; a refusal falls back to reading back, correct
  and slower). A group that is not held — new, or evicted — is looked up in the key map and read only if it exists.
  The copy is also given back when memory is needed (**WorkloadCore, 0.3.0**): the server drops whole copies, the
  query applied least recently first (never one whose update is running), and the next commit reads back the rows it
  needs. A top-N over another query's result keeps that result's rows resident the same way, and reloads them from the
  result after a release.
- Routing decision:
  - Planner result that says "serve from MQ result table" or "scan base table."
- Group keys (P28):
  - A `group.by` item is a plain column, or a derived time-bucket expression: `dateTrunc(unit, column)` with `unit` one of `minute`, `hour`, `day`, `week`, `month`, `year`. A bucket's output has its source column's type (a `Timestamp` column's bucket is a `Timestamp`, a `Date` column's a `Date`), so candle result tables remain first-class time-series tables (range-queryable, partitionable).
  - **A null group is a group of its own (**BL-691, 0.2.0**).** Grouping by a nullable column gives the rows with a null value their own result row, whose key reads back as `null` — it no longer shares a row (or a key) with the rows whose value is `0` / the type's default. A result created before this release keeps a non-nullable key column; drop and re-create it to get the null group.
- `first` / `last` aggregate (P28):
  - An aggregate with an `orderBy` of one column that returns the value of its `arg` at the row with the least (`first`) or the greatest (`last`) value of that column. The aggregate maintainer tracks the running extreme value of the order column alongside each group's aggregate state. This enables OHLC candle patterns: Open = `first(bid)` ordered by `time`, Close = `last(bid)` ordered by `time`.
  - **Ties and nulls.** A maintained `first` / `last` decides as the same query does when it is read: when two rows have the same order value, **the source's primary key breaks the tie** — `first` takes the row with the least key, `last` the row with the greatest, and a null part of the key sorts as the largest. A row whose order value is `null` is no candidate. A floating-point `NaN` is above every number. The same order and tie rule hold on every path — incremental maintenance, a bulk load, `:refresh` and a rebuild after a restart.
  - **Strings are compared by code point** in a maintained `first` / `last` order, in a `pick`'s order (latest, first, top-N) and in the key parts of a tie, as the query compares them. `min` and `max` of a **string** in an aggregate are the exception: a result still orders them by the server's culture, where a query orders by code point, so a read of the source with such a `min` / `max` is not routed to the result ([routing](#routing-a-read-to-a-maintained-result)).
- Shadow-build rebuild (P31):
  - When `RefreshMaterializedQueryAsync` is called, a new maintainer is constructed from scratch and the result table is rebuilt via a full source-table scan. The old result table remains readable (with stale data) throughout. After rebuild, the new maintainer atomically replaces the old one and state transitions to `Ready`. Errors transition to `Error`; the rebuild window is never left as `Rebuilding` on any code path. (**MqConverge, next train**) A rebuild its caller cancels goes back to the state it left instead.

Invariants:

- Result-table writes must not recursively re-trigger the maintainer pipeline.
- Name collisions are checked in both directions:
  - table create cannot reuse existing MQ name,
  - MQ create cannot reuse existing table name.
- Auto-routing only applies when a matching MQ is found, `Ready` (**MqConverge CT1, next train**: or `Rebuilding` over a result it had published) and current; otherwise the query reads its table. A routed
  answer is the table's answer, to the last cell ([routing](#routing-a-read-to-a-maintained-result)).

### Routing a read to a maintained result

(**ColumnarRead S18, 0.3.0**) A question a materialized query already holds the answer to is answered from its result
table. The question is a read of a query spec — `POST …/query`, or `QueryAsync` in the C# client and the
embedded engine — and the one router decides for every read path: rows, a `group` of aggregates, or a `group.pick` of one row per key.
It answers the spec's source relation, and every later stage (`having`, `select`, `orderBy`, `distinct`, the page) runs on it as on a
scan's. A spec is routed only when it reads **one source** (a spec with `joins` is never routed, BL-010), the caller's statements do not
restrict the source's rows (**a row rule restricts the source, and a result keeps every row**, so the source answers), and the source has no
retention. There is no per-read switch to turn routing off: it changes only the cost of a read.

**The rule: a routed answer is the table's answer**, names, types and rows. Routing is taken only where that is provable,
and the cases below are what is provable:

| Result | Answers | When |
|---|---|---|
| **Filter** | any single-source spec — rows, a `group` of aggregates, a `pick` — with its `select` expressions, `orderBy` and page | the result's filter is a conjunction of comparisons of a column with a literal (`eq`, `ne`, `gt`, `gte`, `lt`, `lte`, no `ignoreCase`, no `null`), the question's predicate contains **every one of them** as a top-level `and` term (so every row the question can see is in the result), the result holds every column the question reads at the source's type, and the source has a primary key. A result whose filter has an `or`, a `not`, a `like` or a function is not routed to. A filter term on a `String` column counts only as an equality, and none on a decimal, `Float32` or `UInt64` column counts at all: the router declines those. Since Query-3 S10 the result's filter and a query evaluate a predicate alike, so these declines are a precaution, not a difference |
| **Aggregate** | a `group`, or aggregates with none, whose keys are the result's keys or **coarser time buckets of them** (minute → hour → day → week / month → year; month → year) — keys the question leaves out are **rolled up** | `count(*)`, `count(col)` (when the result counts that column), `sum` of an integer or a `Decimal(p,s)` column (`p` up to 18; the result keeps the sum as `Decimal(38,s)`, the type a query's `sum` answers, so it is routed; a wider `p` is not) that is not nullable (a maintained sum reads 0 where the table's `sum` is null once a group's last value goes), `min` / `max` of an integer, `Decimal(p,s)` (`p` up to 18), `Date`, `Timestamp` or floating-point column (**Query-3 S13**: a result's `min` / `max` ignore a `NaN`, as a query's do) — read from the result's maintained state; a predicate only on plain group keys, or `t >= c` / `t < c` on the bucketed time column with `c` a literal on a bucket boundary. Not `first` / `last`, `avg`, `countDistinct`, the spread and order statistics, a `sum` of a floating-point column (its last bits depend on the order it was added in), or a `min` / `max` of a `String` (a result orders strings by culture, a query by code point) |
| **LatestPerKey / FirstPerKey** | a `group.pick` of **one** row per key (a `LatestPerKey` answers a descending order, a `FirstPerKey` an ascending one) with the same keys (bare columns) and order column | the predicate only on the keys (filtering anything else does not commute with "the latest row per key"), the source has a primary key the result breaks ties by, and the order column and every column of the source key are of a type the result orders as a query does: an integer, `Timestamp`, `Date`, floating-point or `Decimal(p,s)` (`p` up to 18) — not a `String`. (**Query-3 S10**) A floating-point order (`NaN` above every number) and a source key with a nullable part (a null sorts as the largest) are routed: the result orders them as the query does |
| **TopNPerGroup** | — | never routed; read it by name |

(**Horizon, 0.5.0**) **A windowed result is not routed to**: the router declines it, and the source answers the
question. Read a windowed result by its name, and every read is complete ([2.11e](#reads-below-the-horizon)). A read of a table with
retention is not routed at all (**Known limitation (BL-1061)**, [2.11e](#queries-over-a-table-with-retention)).

**Only a current result is read.** A result is written after its source's commit becomes visible — by its maintainer, off the
commit (**WorkloadCore S09, 0.3.0**; an insert used to write some inside its own commit) — and after a bulk load's
publish later still. A query is routed to a result only when
the result is `Ready`, not stale, has nothing queued, and has incorporated every WAL record that can change a table's rows up
to the moment the read starts. (**MqConverge CT1, next train**) A result `Rebuilding` over one it had published is read by the same rule
(the published result is the one read until the rebuild publishes), but no proof runs while it rebuilds, so it is current only until
something is written to the log — any write to the database, or the rebuild's own: it commits the rows it builds into a private table
before it publishes. A read that starts after that goes to the table until the rebuild publishes. A result that is behind is not read — **the table is** — so a routed read never misses a commit
another read could see. On a database without a WAL nothing is routed (there is no position to prove a result current by).
Under a continuous write load a result is often a few milliseconds behind and the read goes to the table: routing then costs a
check, not an answer.

A **stale** result (a `Skip` load, a dropped update) is readable by name and is **no longer routed to** until a
refresh clears the mark (it was before: a stale result answered for its source without the rows it was missing).

(**MqConverge, next train**) **Staleness is a ledger of holes.** A query's stale mark is a list of holes, each a WAL position
and a scope: the groups a lost or failed update touched (a commit past the maintenance backlog's bound, an apply that failed
part-way, a change it could not apply exactly, a commit no memory grant could hold), the source partition values those groups
fall in, or the whole query (a `"skip"` load, a query it is built on that is behind). A `filter` query's hole is the source
rows' primary keys (**MqConverge, next train**; it was always the whole query), and whole over a source without one or whose key
does not name one row (`pkUniqueness` `recent` / `bestEffort`). `isStale` is
the ledger not being empty, the query's frontier stops at its first hole, and it is not `current` until the ledger is empty.
The status's `repair` summarises it (`scope`, `holes`, `groupsUnderRepair` / `partitionsUnderRepair`;
[Status response](../reference/http-api.md)). The ledger is bounded — past 4,096 groups they become their partition values or
the whole query, past 256 partition values or 256 holes the whole query — and charged on the memory budget, never refused: it
coarsens, it never forgets a hole. The ledger is held in memory on each node, so a replica's is its own.

(**MqConverge, next train**) **A hole of groups is repaired by reading those groups.** When every hole of a query is a set of
groups or of partition values, the engine reads the source rows of just those — a plain group column by its value (a null one as
`IS NULL`), a `truncateTo*` bucket as its time range, inside the query's window — and rewrites them, deleting any group that no
longer has a row. Every type is repaired: an `aggregate`, `latestPerKey` or `firstPerKey` query by its groups, a `topNPerGroup`
query by its groups (re-ranked; a row that fell out of a group's top N is removed — over a source whose key does not name one row,
each copy of a key ranked and written on its own, **MqConverge, next train**), a `filter` query by its source's primary key
(a row that left the filter is removed), and a hole that coarsened to partition values by those partitions. The repairs of one
source that are due together share **one** scan, each still writing only its own groups. A query built on a repaired result is
brought current by the repair's changes, as by any write, not rebuilt; a change it cannot apply exactly (a deleted maximum) is a
hole of its own groups, repaired in turn once the result it reads is current. Commits to other groups keep being applied, and are readable,
while it runs; a commit to a group under repair waits and is applied once, after it (as does every later commit, once one
arrives whose groups cannot be worked out, or once the repair is holding more than 4,096 groups). The query stays stale (`isStale: true`,
`current: false`, its frontier at the hole) until the repair and the commits it held have landed. A repair that cannot be
done exactly — a whole hole, a `filter` query over a source without a primary key or whose key does not name one row, a source with retention, a `topNPerGroup`
query that keeps its groups resident — is healed by a whole-query rebuild; so is a repair that fails. A query whose rebuild is
already running is left to that rebuild (if a hole lands after its snapshot, it finishes stale and the hole is healed after it — by a
repair of that hole's groups when it is one, not a second whole rebuild: the rebuild heals every hole recorded before its snapshot,
**MqConverge, next train**), and a
query a `skip` load left stale waits for your `:refresh` even when an apply to it fails: the refresh heals every hole at once. A repair
that is waiting for memory waits (it is not turned into a whole rebuild). A repair's memory is its grant (**MqConverge, next train**): the
groups it reads and the rows it will write are charged to it as they grow, and one whose groups need more than its grant can grow to while
other work waits for memory gives the grant back and is asked again for what it measured. A repair whose groups pass 65,536, or whose state
passes 64 MiB — a hole that coarsened to partition values selects every group of those partitions, and a `topNPerGroup` repair holds every
row of its groups while it ranks them — stops reading at once and is healed by a whole rebuild (a disk-first build); until then it read
its whole scope first and found out only when it wrote. Repairs of several queries over one source share one scan, and each reads the
others' groups too, so a repair stopped there is first asked again on a scan of its own: it is rebuilt whole only for its own groups, never
for its neighbour's. A holed query a bulk load is bringing current — a load at
its commit point, or a load its table's [deferred pass](#deferred-loads) still owes it — is left to the load: the pass folds the load
into the result like any other batch (a holed query keeps taking them), and the hole's groups are repaired after the pass, with the
load's rows in (**MqConverge, next train**; until then such a query was rebuilt whole, the load's rows with it, for a hole of a few
groups). The status's `repairs` counts them
(`started`, `groupsRepaired`, `rowsRead`; [Status response](../reference/http-api.md)) beside the whole rebuilds, and how each
started repair ended (**MqConverge, next train**): `published`, `gaveBack` (it gave its memory grant back to an apply waiting for
room, and is asked again once that apply's wait for memory has ended; or the log refused its publish above its line, and it is asked
again once the log is below it; or the groups it read needed more memory than its grant could grow to, and it is asked again for that
much; or the scan it shared with other queries' repairs passed a repair's bound, and it is asked again on a scan of its own,
**MqConverge, next train** — it never waits for any of these holding its grant, and never reads the source again while the apply
waits; a repair refused its grant at its start behind an apply of its own queue likewise asks again once that apply's wait has ended), `deferred` (a load owns the query; asked again after the load's pass) or `abandoned` (healed by a whole
rebuild). `started` is their sum, plus one while a repair runs.

**One rule, and the status says its answer** (**WorkloadCore, 0.3.0**). Routing, a consistency token on a read of the
query (`at_least`), and the status's `current` field all ask the same question: is the result current for a reader at this
position? It is when the result is `Ready` and not stale; nothing is queued or in flight for it or for a query it is built on
(an incremental update, a bulk-load publish, **a load past its commit point whose maintenance has not finished**); **no commit
to its source is still being routed**; and its **frontier** — the WAL position the result incorporates, the status's `token` —
is at or past the reader's. The two bolded conditions are new: a load between its commit point and its publish, and a commit
written to the log but not yet routed, each left a moment in which a token read was answered without them. The token check is
the bigger change: it compared the frontier alone, so a query that had **lost an update** answered any token its frozen
frontier covered. Now it waits for the query to be current, or answers `TOKEN_UNSATISFIED` as for any behind node.

After a log record that no commit follows (a flush, a column added to another table) a result reads as behind until it is
claimed current again: by the next commit anywhere, or by the next result-checkpoint round (every 15 s). (**BL-607, 0.3.0**)
A commit the change dispatcher failed to route to a query marks that query stale and puts it in `Error`, rather than letting
it be read as current past the commit (**0.3.0**) — and (**BL-882, 0.3.0**) every query built over its result is
marked stale too: before, the stale mark was missing, so the queries over it kept reading current. Dropping a query marks the
queries built over its result stale the same way (**BL-917, 0.3.0**); they read current over a source that no longer
existed. Refresh them to bring them back.

A change no maintenance sees — a **TRUNCATE**, a source column **dropped** or **renamed**, a new column **default** — marks every
result of the table stale and schedules its rebuild (**ColumnarRead group-6 review, 0.3.0**). Before, a result kept the
rows as they were, and once its watermark moved past the change a routed read answered with them: a truncated table's rows,
a dropped column's old values under a new column of the same name.
DROP COLUMN, RENAME COLUMN and a changed column default mark the results stale **before** the change and rebuild them
after it, so a crash in between cannot bring the old column back (**BL-810, 0.3.0**). A new expression for a derived
column, and a column's new type, do the same: both rewrite stored values no change event carries. (**0.3.0**)

**What a source's column change does to a result's columns**. A result's column list is
fixed when the query is created ([2.1.3](#defining-a-materialized-query)), so the source's later changes reach it as follows:

| The source changes | The result |
|---|---|
| A column is **added** | Nothing. An added column never reaches a result, however the result was declared; a carry-all result keeps the list it was created with. To have it, redefine the query (drop, then create) |
| The **type** of a source column a result column is derived from changes (a carried column, or an aggregate's or a key's input) | The result follows: it is rebuilt with the column at the new type. Until the rebuild publishes, every read of it that goes through a table is `409 MATERIALIZED_QUERY_RESULT_SCHEMA_STALE` (below), and a read of the source is not routed to it |
| A column the result **only carries** is dropped (a `select` item that is a bare column, or a column of a carry-all list, that no key, filter, group, aggregate, order or window uses) | The drop goes through and the column leaves the result: the stored definition is rewritten without it, then the result is rebuilt without it (stale in the same way until it publishes). A result built over this one follows too |
| A column the definition **uses** is dropped (a key or a source-key part, a filter predicate, a group key, an aggregate's input, a `first` / `last` or `pick` order or tie column, a window column), or the drop would leave a result with no output column | **Refused**, before anything changes: `409 COLUMN_DROP_REFERENCED` on the drop, naming each query and why. Drop or redefine each query, then drop the column. In a schema apply the drop is a `Failed` entry, in a dry run too |
| A column the definition **names** is renamed | **Refused**: `409 COLUMN_RENAME_REFERENCED`, naming the query (below) |

A type change and a carried-only drop leave the result **schema-stale** while it is rebuilt to the new columns: a read of
it through `POST …/query` (at the pointer of its source, `/from/table` or `/joins/<i>/source/table`) — and a `subscribe` to it, as an `error` message at `/spec/from/table` — is
`409 MATERIALIZED_QUERY_RESULT_SCHEMA_STALE` — *the materialized result 'name' is being rebuilt to a new schema; retry when it is current* — and
reading again once the rebuild has published answers. If the process stops meanwhile, the result is rebuilt when the database next opens. Retry such a read. A result the change does not reach (it neither carries nor derives from the column) is not rebuilt.

A **redeclared** query is compared with its stored list, not with the source: a declaration of a carry-all (no `select`) is **no change** against the stored
definition whose list was filled in at create, and a declaration whose `select` differs from the stored list is a change (a replace: drop, then create).
`schema export` shows the stored list as the spec's `select`; `GET …/materialized-queries/{name}` is the status and shows no spec.

A source column a materialized query reads is **not renamed** while the query exists: the rename is
`409 COLUMN_RENAME_REFERENCED`, naming the query, and nothing changes. A query reads a column it names in its definition (a filter,
`select`, a group-by, an aggregate's input or order, an order or tie-break) — and the list a `filter`, `latestPerKey`, `firstPerKey` or
`topNPerGroup` carries when it was created with no `select` names every column its source had then. Drop the query, rename the column, and
create the query again by the new name. Before, the rename went through and rebuilt the result from the stored definition, which still
named the old column: a filter on it answered an **empty** result reported current, and a query selecting it went to `Error`.

Likewise, a query's **source table** is not renamed while the query exists, and neither is its **result
table** (the query's name): the rename is `409 TABLE_RENAME_REFERENCED`, naming the query, and nothing changes. Drop the query, rename
the table, and create the query again over the new name.

A **primary-key change** of the source — a key cleared, changed or gained through a schema apply — marks every result of the table stale and rebuilds it too, because a result's identity follows its source's. A `filter` whose source loses its key rebuilds key-less (rows are then identified by their content), and a key column the result lacks is added. A change that would leave a `topNPerGroup` result without a source key is **refused** with `MATERIALIZED_QUERY_NEEDS_SOURCE_KEY` (a `Failed` entry in a schema apply, whose `reason` starts with the code; the code has no HTTP status of its own): no retry satisfies it — drop the `topNPerGroup` queries first, or keep a primary key.

**A source whose key does not name one row** (**MqConverge, next train**). A `filter`'s and a `topNPerGroup`'s result is keyed by its
source's key only when that key names one row — a `strict` table ([PK indexing](pk-indexing.md)). Over a `recent` or `bestEffort`
source the result has no key and identifies a row by its content, so a key the source holds twice (two bulk loads of it, a
`bestEffort` insert, a copy sealed cold under `recent`) is two result rows, exactly as the source's own read returns them; an insert, a
bulk load, an upsert, an update or a delete of one copy changes the result as it changes that read, and a `:refresh` writes the same
rows. A `topNPerGroup` ranks each copy on its own; two copies with one order value rank by the result's other columns next, so a
build, a `:refresh` and maintenance keep the same copy at the `n`-th place. (Before, the build wrote both copies and maintenance kept one of them, upserting by
key: the result held one row fewer than the source's read after the first write to that key.) A **uniqueness change** of the source
(`pkUniqueness` from `strict` to `recent` / `bestEffort`, or back) marks its `filter` and `topNPerGroup` results stale and rebuilds
them under the identity the new mode gives, as a primary-key change does. A change away from `strict` that would leave a
`topNPerGroup` over a `filter` result without a key is refused with `MATERIALIZED_QUERY_NEEDS_SOURCE_KEY`, as above. An aggregate and
a per-key query are keyed by their groups and do not change: a copy is one more row of its group's fold, as in the source's read.

The answer says where it came from: `QueryStats.RoutedToMaterializedQuery` / `MaterializedQueryName` in the .NET API,
`stats.routedTo` over HTTP (JSON, and the frame response's end frame — **Lead S09, 0.6.0**: it was the `X-Aouda-Stats` header), `ClientQueryStats.RoutedTo` in the C# SDK,
`result.stats.routedTo` in the TypeScript SDK.
`ExplainRoutingAsync` gives the decision with its reason, every candidate's included.
- A `Rebuilding` MQ state means a rebuild is in progress; reads from the result table return stale but consistent data.
- A read that starts while the query is dropped and re-created with other columns (or rebuilt more than four times during that one read) is refused `409 MQ_RESULT_REPLACED`: nothing was read, and reading again answers from the current result; both SDKs retry it. A read that starts while the query is dropped is `404 TABLE_NOT_FOUND`.
- Source tables at durability `memory` (`MemoryOnly` before **Lead S26, 0.6.0**) are never subject to MQ auto-rebuild after bulk-load: a bulk load into one is refused.

## 2.8 How Aouda implements it

High-level flow:

1. A definition is created from a spec: the `Maintainable` restriction and the binder check it, the server derives the kind, the source and the maintainer's configuration, and the definition is stored with the spec.
2. Initial build scans source table and populates result table via maintainer.
3. MQ state transitions to `Ready`.
4. Source-table commits emit row changes.
5. Subscription manager routes changes to maintainers (`Sync` immediate or `Async` queue).
6. Reads use either:
   - a read of the result table by its name (a spec with `from.table` = the query's name), or
   - an auto-routed read of the source.

Token-bearing HTTP reads of an MQ wait on the MQ **maintenance watermark**, not the node's WAL position. A fully caught-up replica can still be stale through an MQ that has not incorporated the write (ADR 0042 `D-9`). Status and query JSON `token` is that watermark. See [Freshness](freshness.md#mq-watermark).

Key implementation anchors:

- Definition + status + runtime state:
  - `src/Aouda.Engine.Storage/Materialized/MaterializedQueryDefinition.cs`
  - `src/Aouda.Engine.Storage/Materialized/MaterializedQueryStatus.cs`
  - `src/Aouda.Engine.Storage/Materialized/MaterializedQueryCatalog.cs`
- Creation (the spec, the derived kind):
  - `src/Aouda.Engine.Api/AoudaEngine.cs`
  - `src/Aouda.Engine.Storage/Materialized/MaterializedQuerySpecs.cs`
- Result table lifecycle:
  - `src/Aouda.Engine.Storage/Materialized/MaterializedResultTableManager.cs`
- Incremental update path:
  - `src/Aouda.Engine.Storage/Materialized/MaterializedQuerySubscriptionManager.cs`
- Planner routing:
  - `src/Aouda.Engine.Query/MaterializedQueryRouter.cs`
  - `src/Aouda.Engine.Api/Query/Plan/QueryPlanRunner.Routing.cs`

## 2.8.1 Critical path walk-throughs (implementation-level)

### Walk-through A: Create aggregate MQ and reach Ready state

1. Entry point: `POST …/materialized-queries` with an Aggregate spec (golden `mq-aggregate`), which calls `AoudaEngine.CreateMaterializedQueryAsync(name, spec, …)`.
2. Validation:
   - the `Maintainable` restriction and the binder: the source table, the group keys, the aggregates and their input columns (a numeric column for `sum` and `avg`) — a refusal is its code at `/spec/…`,
   - the server derives the kind (an Aggregate: `group.by` with `group.aggregates`),
   - runs BL-021 name-collision checks.
3. State and persistence:
   - registers definition in catalog/store,
   - scans base table,
   - creates result table via `MaterializedResultTableManager`,
   - creates maintainer and registers with catalog + subscription manager,
   - updates state to `Ready` and updates row count.
4. Observability:
   - materialized query counters and pattern counters in `Perf`.
5. Tests:
   - `AggregateApiTests.cs`
   - storage materialized tests (`AggregateMaintainerTests.cs`).

### Walk-through B: Incremental update routing after source write

1. Entry point: source table change event -> `MaterializedQuerySubscriptionManager.OnChangeEvent(...)`.
2. Validation/branching:
   - converts event to row payload and routes through `OnRowsCommitted`,
   - exits early if event table is itself an MQ result table (`_catalog.Exists(tableName)` guard).
3. State mutation:
   - finds maintainers subscribed to source table,
   - if `Sync`, applies immediately,
   - if `Async`, enqueues for background processing.
4. Observability:
   - `SubscriptionUpdatesEnqueued`, `SubscriptionUpdatesProcessed`,
   - `SubscriptionQueueDepth`, `SubscriptionLagMs`, update error/drop counters.
5. Tests:
   - `IncrementalUpdateSubscriptionTests.cs`
   - `tests/Aouda.Engine.Storage.Tests/Materialized/MaterializedQuerySubscriptionManager*.cs`.

### Walk-through C: Auto-routing query to MQ result table

1. Entry point: a spec read — HTTP `POST …/query`, `QueryAsync` in the C# client and in the embedded engine — of one source (**ColumnarRead S18, 0.3.0**; the spec's router since **Query-3**, which also ended `…/query/count`: a count is an aggregate).
2. Routing check:
   - the router (`MaterializedQueryRouter`) runs before the scan, with the WAL position the read must cover.
3. Branching:
   - a current result that holds the answer -> read the result table and record the routed decision,
   - no such result (none matches, or the match is stale, has work queued or is behind the WAL position) -> record the
     not-routed reason and scan the table.
4. Observability:
   - `MaterializedQueryRoutes`, `MaterializedQueryRouteMisses`.
5. Tests:
   - `MaterializedQueryAutoRoutingTests.cs`
   - `MaterializedQueryMatcherTests.cs`.

### Walk-through D: Subscription to MQ via standard table API

1. Entry point:
   - .NET: `client.GetTable(queryName).SubscribeAsync(ct)`, or `client.SubscribeAsync(spec)` with a spec whose `from.table` is the name,
   - TypeScript: `client.query(queryName).subscribe(...)`.
2. Protocol path:
   - the standard streaming `subscribe` message with `spec` = `{database, from: {table: queryName}, …}`: the same message as for a table.
3. Runtime behavior:
   - snapshot sent first,
   - incremental changes follow when result-table rows change,
   - (**Horizon, 0.5.0**) for a windowed result the snapshot is its stored part and carries its horizon, and a `horizon`
     message follows each advance ([2.11e](#window-subscriptions)).
4. Observability:
   - standard streaming subsystem counters/events, plus MQ update counters.
5. Tests:
   - `tests/Aouda.Client.Tests/Streaming/MaterializedQuerySubscriptionApiTests.cs`
   - `../aouda-client-ts/tests/streaming/subscription.test.ts`.

### Walk-through E: Full rebuild of an Aggregate MQ (shadow-build)

1. Entry point: `engine.RefreshMaterializedQueryAsync("candles_bid_1h", ct)` — the scan-fed path, also used on fallback. A bulk load with `PostLoadMqBehavior.Auto` does **not** take this path for queries the table's pass can fold or apply (**WorkloadCore S10, 0.3.0**; before, it accumulated during ingest and published the same shadow swap at commit); the rest are rebuilt this way, by a background rebuild job the pass schedules once it has finished (**WorkloadCore S17, 0.3.0**; the pass used to rebuild them itself, inline).
2. State transition:
   - MQ state immediately changes to `Rebuilding`.
   - The current result table remains readable throughout with stale data.
   - A read that began before the swap answers the previous generation or the new one, whole; the previous generation's files are kept until the reads holding them end. A read whose query is dropped as it starts fails with the not-found error.
3. Shadow build:
   - A new `MaterializedQueryMaintainer` is constructed from scratch.
   - A full-table scan of the source populates the new result table (`:refresh`, restart restore, and a fallback rebuild). A query an `Auto` bulk load's pass folds or applies never opens this scan.
4. Atomic swap:
   - New maintainer atomically replaces the old one.
   - MQ state transitions to `Ready`.
5. Error handling:
   - If the rebuild fails, state transitions to `Error`. A rebuild **refused memory** is the exception: the queries stay `Ready`, marked stale and deferred (**IngestAtSpeed S03, 0.1.40**; see 2.11c). (**MqConverge, next train**) So is a rebuild its caller cancels (an embedded `RefreshMaterializedQueryAsync(name, ct)`, a create's second build): each query goes back to the state it left.
   - The rebuild window is never left in `Rebuilding` on any code path.
6. Observability:
   - `BulkLoadJobHandle.MqRebuildStatus` tracks rebuild state.
   - `BulkLoadJobHandle.MqRebuildCompleted` task resolves on completion.
7. Tests:
   - `BulkLoadMqRefreshTests.cs` (12 tests, `tests/Aouda.Engine.Api.Durability.Tests/BulkLoad/`)
   - `BulkLoadReplicaCoordinatorMqTests.cs` (6 tests)

## 2.9 Why Aouda is different (differentiators)

| Capability question | Typical systems | Aouda approach | User impact |
|---|---|---|---|
| Do materialized results use a special hidden path? | Often special object namespaces and API paths | Result is a normal table in unified namespace | One mental model for query + subscribe |
| Can planner routing happen automatically? | Often manual hinting or explicit query rewrite | Router-based auto-routing that proves the routed answer equal, with a fallback to the table | Better default performance without a change of answer |
| Is incremental maintenance tied to change events? | Varies; sometimes coarse refresh jobs | Source-table events feed maintainers in sync/async modes | Lower recomputation cost and fresher reads |
| Are hot/cold/flush semantics reused? | Sometimes separate custom storage stack | MQ results use normal table/compaction/hot-cold pipeline | Operational consistency and less feature drift |
| Is implementation status explicit? | Docs often blur planned and shipped | This domain is split into available/planned/reserved with backlog links | Lower risk of assuming unavailable capability |

## 2.10 Configuration and settings reference (complete surface)

| Setting | Type | Default | Allowed values | Where set | Notes |
|---|---|---|---|---|---|
| `spec` | `QuerySpec` | none (required) | the `Maintainable` shapes ([2.1.3](#defining-a-materialized-query)) | `POST …/materialized-queries`; `aouda.schema.json`; `CreateAsync` in both SDKs; `CreateMaterializedQueryAsync` in the engine | The query. The kind (`Filter`, `Aggregate`, `LatestPerKey`, `FirstPerKey`, `TopNPerGroup`), the source and the maintainer's configuration are derived from it; there is no `type` or `config` to set. All five kinds ship end-to-end |
| `MaterializedQueryDefinition.UpdateMode` (`updateMode`) | enum | `Async` | `Async`, `Sync` | `aouda.schema.json`; .NET definition/helper APIs | (**WorkloadCore S09, 0.3.0**) No longer changes how updates are fed: both are queued at the commit and never dropped below the backlog's bound. A `Sync` query ignores `maxCoalesceMs` |
| `MaterializedQueryDefinition.MaxCoalesceMs` (`maxCoalesceMs`) | int | `0` | `0`–`60000` | `aouda.schema.json`; `SetMaterializedQueryMaxCoalesceMsAsync` | **ColumnarMerge S10, 0.2.0.** Batches of an `Async` query coalesce this long before one apply |
| `window` (`keep`, `column`) | object | none (no window) | `keep`: `<n>m` / `h` / `d` / `w`, a multiple of the bucket; `column`: the window column | `aouda.schema.json`; `window` beside `spec` on `POST …/materialized-queries`; both SDKs | (**Horizon, 0.5.0**) `aggregate` with a time bucket and `topNPerGroup` only; part of the definition, so changing it replaces the query. [2.11e](#windows) |
| `currency` | string | `current` | `current`, `rebuild` | `aouda.schema.json`; `currency` beside `spec` on `POST …/materialized-queries`; both SDKs' `CreateAsync` / `create` | (**Lead S27b, 0.6.0**) `rebuild`: never maintained incrementally; rebuilt once its sources are quiet, after a load, or on `:refresh`; routed only when current. Not with `Sync` or `maxCoalesceMs`. Part of the definition, so changing it replaces the query |
| `MaterializedQueryDefinition.Storage.StorageTemperature` (`storage.storageTemperature`) | enum | `Auto` | `Auto`, `HotOnly`, `ColdPreferred` | `aouda.schema.json`; .NET definition/helper APIs | Optional override; the default is `Auto` for every kind ([2.3.1](#where-a-materialized-querys-result-lives)) |
| `SubscriptionManagerOptions.MaxLag` | `TimeSpan` | `1s` | positive | Engine wiring | Lag threshold/backpressure signal |
| `SubscriptionManagerOptions.MaxQueueDepth` | int | `10000` | positive | Engine wiring | Async queue upper bound; past it, a lane's backlog (**WorkloadCore S09, 0.3.0**) |
| `SubscriptionManagerOptions.MaintenanceBacklogMaxBytes` | long | `64 MiB` | positive | Engine wiring | (**WorkloadCore S09, 0.3.0**) Per update lane; charged on the memory budget. Past it a commit's batch is lost and the query is marked stale and rebuilt |
| `SubscriptionManagerOptions.ProcessingBatchSize` | int | `100` | positive | Engine wiring | Async queue processing granularity |
| `TablesController includeSystemTables` | query flag | `false` | `true/false` | HTTP table list request | MQ result tables hidden by default |

Configuration precedence and operational notes:

- Precedence:
  - Explicit definition fields (the spec, update mode, storage) override defaults; the kind is always the one derived from the spec.
- Dynamic vs restart-required:
  - MQ create/drop/list/status operations are dynamic at runtime.
  - Subscription manager options are engine construction-time concerns.
- Safety-gated:
  - BL-021 name-collision checks prevent ambiguous namespace behavior.
- Deprecated/reserved:
  - No public "deprecated" MQ settings currently; no kind is reserved — all five (`Filter`, `Aggregate`, `LatestPerKey`, `FirstPerKey`, `TopNPerGroup`) are wired.

### Declare in `aouda.schema.json`

Materialized queries of every kind can be declared next to tables in `aouda.schema.json` under `materializedQueries`. Identity is the **name** (the result table is that name). `schema diff` / `apply` / `export` treat a present map as desired state:

- Omit `materializedQueries` to leave live MQs unmanaged (including ones created over HTTP).
- `"materializedQueries": {}` drops every MQ (requires `--allow-destructive`).
- Changing a definition at the same name is a destructive **replace** (drop then create).

Admin HTTP `POST /api/databases/{db}/materialized-queries` remains; schema apply of a present map will drop HTTP-created names that are not listed.

An entry is `{spec, updateMode, storage, maxCoalesceMs, window, currency}`:

| Member | Meaning |
|---|---|
| `spec` | Required. The query, in the form `POST …/query` takes but with **no `database`** (the declaring database's own) and no `params` or `after`; the same `Maintainable` shapes as the create body ([2.1.3](#defining-a-materialized-query)). |
| `updateMode` | `async` (the default) or `sync` ([2.7](#27-core-concepts-and-mental-model)). |
| `storage` | `{ "storageTemperature": "Auto" }`; the value is `Auto`, `HotOnly` or `ColdPreferred` ([2.3.1](#where-a-materialized-querys-result-lives)). |
| `maxCoalesceMs` | `0`–`60000`; a `sync` query ignores it ([2.7](#27-core-concepts-and-mental-model)). |
| `window` | `{ "keep": "7d", "column": "…" }` ([2.11e](#windows)). |
| `currency` | `current` (the default) or `rebuild`. |

<!-- form of golden: mq-latest-per-key, as a declaration (no `database`) -->
```json
"materializedQueries": {
  "latest_quote": {
    "spec": {
      "from": { "table": "EquityQuote" },
      "group": {
        "by": [ { "expr": { "type": "colRef", "col": "ticker" } } ],
        "pick": {
          "orderBy": [ { "expr": { "type": "colRef", "col": "eventTime" }, "descending": true } ],
          "n": 1
        }
      }
    },
    "storage": { "storageTemperature": "ColdPreferred" }
  }
}
```

The earlier members of an entry — `type`, `sourceTable`, `groupBy`, `orderBy`, `descending`, `select`, `aggregates`, `predicate`, `computed`,
`n` — are refused `QUERY_FORM_RETIRED`, naming the member at `/materializedQueries/<name>/<member>`; a spec the restriction or the reader refuses
answers its code at `/materializedQueries/<name>/spec/…`. A spec over a column the source does not have passes the document's validation and
**fails its entry in the apply**, naming the column, as a named query's does. The `schema export` of a query gives its stored spec back, and
an unchanged spec is no change in a diff. This entry has no `select`, so it carries every column of `EquityQuote` **as it is when the query is
created**; the export writes that list as the spec's `select`, and a declaration with no `select` is no change against it.

**`storage.storageTemperature`** is the one residency field declarable here — `Auto`, `HotOnly` or
`ColdPreferred`. Omitting it means the engine picks, and *which* default it picks changed between
server versions, so declaring it is the portable choice. `residency` sub-fields (`memoryRowCap`,
`memoryFilter`, `hotOnlyBackstop`, the tiers' declarations) are **not** accepted here — set them on the
result table through the table-policy endpoint, and re-apply them after any destructive replace. Full
treatment in [2.3.1](#where-a-materialized-querys-result-lives).

See [Schema Management](schema-management.md).

## 2.11 API and CLI coverage reference (complete + gap-aware)

### C# example (create from a spec, read, status)

```csharp
using Aouda.Abstractions.Query;
using static Aouda.Abstractions.Query.Ex;

// golden mq-latest-per-key: the latest order per customer. The client fills in the spec's database.
await client.MaterializedQueries.CreateAsync(
    "latest_per_key",
    Query.From("orders")
        .GroupBy(Col("customerId"))
        .Pick(1, Col("placedAt").Desc())
        .Select(Col("id"), Col("customerId"), Col("amount"))
        .Build());

var status = await client.MaterializedQueries.GetStatusAsync("latest_per_key");

// the result is a table of that name: read it with a spec
var latest = await client.QueryAsync(
    Query.From("latest_per_key").Where(Eq(Col("customerId"), Literal(1L))).Build());

// a read of the source is answered from a result when the router can prove the answer equal:
// Stats.RoutedTo names that result, and is null when the table answered
```

Expected result: the query is created (`204`) and eventually `Ready`. (**MqConverge, next train**) A create whose first build outlasts the server's wait window (`Aouda:MaterializedQueries:CreateAwaitTimeout`, 20 s) answers `202` and builds on: `CreateAsync` returns `MaterializedQueryCreateOutcome.Building`, the query reads `Building` until it publishes, and `CreateAndWaitAsync(name, spec, …, timeout)` creates and waits for `Ready` (it throws `MaterializedQueryCreateFailedException` if the build ends in `Error`). The build runs on the server, so neither the request's timeout nor the client's cancellation stops it; a server's shutdown does, and the query is built at the next start. `CreateAsync(name, spec, window, currency)` takes the window and the
currency as members of the create body; a spec the `Maintainable` restriction refuses is an `AoudaException` with its code and its path
(`/spec/…`). The embedded engine's `CreateMaterializedQueryAsync(name, spec, …)` takes the same spec. There is no switch that turns routing
off for a read; a routed answer is the table's answer.

Common mistake: assuming the kind is chosen. It is derived from the spec's shape; the same body with `.Pick(1, Col("placedAt").Asc())` is a
`FirstPerKey`.

### C# example (OHLC candle aggregate MQ with time-bucket group-by — P28)

```csharp
// first / last with an order, min / max, grouped by a symbol and an hour bucket (the form of golden mq-aggregate)
await client.MaterializedQueries.CreateAsync(
    "candles_bid_1h",
    Query.From("quotes")
        .GroupBy(Col("symbol"), DateTrunc("hour", Col("time")).As("time_bucket_hour"))
        .Aggregate(
            Agg.First(Col("bid"), Col("time").Asc()).As("open"),
            Agg.Last(Col("bid"), Col("time").Asc()).As("close"),
            Agg.Min(Col("bid")).As("low"),
            Agg.Max(Col("bid")).As("high"))
        .Build());
```

Expected result: each row in `candles_bid_1h` is keyed by `(symbol, time_bucket_hour)` and contains open/close/low/high for that hour. The `time_bucket_hour` group key is a `Timestamp` column of the result (a bucket of a `Date` column would be a `Date`).

### Top gainers by change percent

An aggregate materialized query may carry **computed outputs** — physical, always-nullable public columns of the result table whose value is an expression over that row's group-by and aggregate `as` names. They are maintained at write time, so a table-shaped read can `orderBy` them with the same TopK path as any other column. A computed output is a `select` item of the spec with an `as`; its type is the target of its top-level `cast`.

<!-- form of golden: mq-aggregate, as a declaration; the select item is the form of its computed outputs -->
```json
"barsWithChange": {
  "spec": {
    "from": { "table": "trades" },
    "group": {
      "by": [
        { "expr": { "type": "colRef", "col": "ticker" } },
        {
          "expr": {
            "type": "call", "fn": "dateTrunc",
            "args": [ { "type": "literal", "value": "hour" }, { "type": "colRef", "col": "ts" } ]
          },
          "as": "ts"
        }
      ],
      "aggregates": [
        { "fn": "first", "arg": { "type": "colRef", "col": "price" }, "as": "open",
          "orderBy": [ { "expr": { "type": "colRef", "col": "ts" } } ] },
        { "fn": "last", "arg": { "type": "colRef", "col": "price" }, "as": "close",
          "orderBy": [ { "expr": { "type": "colRef", "col": "ts" } } ] }
      ]
    },
    "select": [
      { "expr": { "type": "colRef", "col": "ticker" } },
      { "expr": { "type": "colRef", "col": "ts" } },
      { "expr": { "type": "colRef", "col": "open" } },
      { "expr": { "type": "colRef", "col": "close" } },
      {
        "expr": {
          "type": "call", "fn": "cast",
          "args": [
            {
              "type": "arithmetic", "op": "/",
              "left": {
                "type": "arithmetic", "op": "-",
                "left": { "type": "colRef", "col": "close" },
                "right": { "type": "colRef", "col": "open" }
              },
              "right": { "type": "colRef", "col": "open" }
            },
            { "type": "literal", "value": "Double" }
          ]
        },
        "as": "changePct"
      }
    ]
  }
}
```

A read of `barsWithChange` can then order by the computed column — a catalog column, not a read-path expression:

<!-- form of golden: refuse-result-schema-stale (request), with orderBy and limit -->
```json
{
  "database": "market",
  "from": { "table": "barsWithChange" },
  "orderBy": [ { "expr": { "type": "colRef", "col": "changePct" }, "descending": true } ],
  "limit": 20
}
```

For sorts on a **base** table, use a stored `derived` column instead.

A computed output is typed as the same expression is in a query, and an error in one row — an overflow, a division by zero, a `cast` that does not fit — is that value's `null`, not a failure ([2.1.3](#defining-a-materialized-query)). A result holds a computed output as `Int64`, `Double`, `String`, `Timestamp`, `Date` or `Decimal(p,s)`.

**Decimals in an aggregate result** (**LoadSpeed S13, 0.4.0**; the types below **Query-3**, ADR 0077 `D-4`). A decimal computed output is spelled with its precision and scale in the `cast`: `"Decimal(18,6)"`, or any `Decimal(p,s)` with `p` up to 38. The expression is computed exactly and then rounded half away from zero to that scale: `+` / `-` at the
larger scale, `*` at the sum of the scales, `/` at max(6, either scale) — an integer `SUM / COUNT` is at 6 places; no scale is past 18. An
expression with no top-level `cast` that has a decimal operand is a `Decimal(38,s)` at that scale. A value that does not fit its type is an
error and never a `Double` — **that value's `null`** in a computed output ([2.1.3](#defining-a-materialized-query); see
[`Decimal(p,s)`](schema.md#decimalps-a-decimal-stored-as-a-scaled-integer-columnarcore-s13-020)).

The aggregates themselves:

| Aggregate | Over a `Decimal(p,s)` column | The result column |
|---|---|---|
| `sum` | any `p` | **`Decimal(38,s)`** — the source's scale, and a `Decimal(18,s)` source's too. Exact, in any order. A total of 10^38 (unscaled) or more is refused as an overflow: *A Decimal sum does not fit Decimal(38,s).* when a result is maintained, and `QUERY_AGGREGATE_OVERFLOW` naming the aggregate when a query asks for it |
| `min`, `max`, `first`, `last`, and a `pick` | any `p` | the **input type**, `Decimal(p,s)`, exact |
| `avg` | any `p` | `Double` |

A **floating-point `sum`** that meets a `NaN` is `NaN`, as a query's is, and stays `NaN` until the row that held it is deleted (the group is then rebuilt); `min` and
`max` ignore a `NaN`. A group key that is a **`Decimal(p,s)` with `p` over 18** cannot be maintained by an **Aggregate** result or a **LatestPerKey** / **FirstPerKey** result that is not windowed
(a windowed one is keyed by its source): such a result is keyed by its groups, and a decimal of more than 18 digits is never a persisted key ([`schema.md`](schema.md)). The create is
`400 QUERY_SHAPE_NOT_MAINTAINABLE` at `/spec/group/by/<i>`. Group by a `Decimal(18,s)` or a `String`, or use a top-N result with `n` above 1, which is keyed by its source and
carries a wide group as payload.

### .NET example (wait for bulk-load materialization — P31 / P46)

```csharp
// Explicit on-demand rebuild (a scan). Use this when you changed the definition,
// not after a bulk load — Auto starts the table's pass at the commit.
await engine.RefreshMaterializedQueryAsync("candles_bid_1h", ct);

// Bulk-load with automatic materialization (default Auto). Wait; do not :refresh.
var handle = await engine.BulkLoadAsync(options, ct);
await handle.MqRebuildCompleted; // the table's pass, over the load's segments

Console.WriteLine(handle.MqRebuildStatus); // Completed
```

### TypeScript example (lifecycle management via `client.materializedQueries`)

The TypeScript management API was shipped in P16 (Epic H, task H.3). Use `client.materializedQueries` to create, drop, list, check status, and query MQ results. `create(name, spec, { window?, currency? })` takes a query spec — the one `client.query(…).build()` writes — and the server derives the kind from it.

```typescript
import { agg, asc, createAoudaClient, desc, fx } from "@aouda/client";

const client = createAoudaClient({
  serverUrl: "http://localhost:5000",
  database: "shop",
});

// Create a latest-per-key MQ (golden mq-latest-per-key): the spec is a pick of one row per customer, newest first
await client.materializedQueries.create(
  "latest_per_key",
  client
    .query("orders")
    .groupBy(fx.col("customerId"))
    .pick(1, desc(fx.col("placedAt")))
    .select(fx.col("id"), fx.col("customerId"), fx.col("amount"))
    .build()
);

// A windowed, per-minute aggregate: the window and the currency are options beside the spec
await client.materializedQueries.create(
  "candles_bid_1m",
  client
    .query("quotes")
    .groupBy(fx.col("ticker"), fx.dateTrunc("minute", fx.col("time")).as("time"))
    .aggregate(
      agg.first(fx.col("bid"), asc(fx.col("time"))).as("open"),
      agg.max(fx.col("bid")).as("high"),
      agg.min(fx.col("bid")).as("low"),
      agg.last(fx.col("bid"), asc(fx.col("time"))).as("close")
    )
    .build(),
  { window: { keep: "7d" } }
);

// Check status (state: 0=Building, 1=Ready, 2=Rebuilding, 3=Error)
const status = await client.materializedQueries.status("latest_per_key");
console.log(status.state, status.rowCount);

// List all materialized queries for the database
const all = await client.materializedQueries.list();

// Read the MQ result set as a table, a page at a time (MemExact: materializedQueries.query is removed)
const result = await client.query("latest_per_key").limit(1000).execute();
console.log(result.rows);

// Drop the MQ and its result table
await client.materializedQueries.drop("latest_per_key");

// Explicit on-demand rebuild (P31)
await client.materializedQueries.refresh("candles_bid_1m", { await: true });
```

Expected result: MQ is created, transitions to `state: 1` (Ready), and the result set is queryable directly or as a normal table.

For the OHLC candle aggregate MQ, group by the symbol and a `dateTrunc` bucket and add `first` / `last` aggregates with an order, as the second `create` above does. A spec the `Maintainable` restriction refuses is an `AoudaError` carrying its code and its `path` (`/spec/…`).

`status.type` is the kind the server derived, as its numeric wire value; the `MaterializedQueryType` constant object maps names to them: `{ LatestPerKey: 1, FirstPerKey: 2, Aggregate: 3, Filter: 4, TopNPerGroup: 5 }`. All five are shipped end-to-end, and none is chosen: the spec's shape decides ([2.1.3](#defining-a-materialized-query)).

### TypeScript example (query and subscribe MQ result as table)

```typescript
const client = createAoudaClient({
  serverUrl: "http://localhost:5000",
  database: "shop",
});

// the result is a table of the query's name: read it with a spec
const mqResult = await client
  .query("latest_per_key")
  .where(fx.eq(fx.col("customerId"), fx.lit(1)))
  .execute();

// and subscribe to it: the same builder, held to the Live restriction (a source, where, select, orderBy and limit)
const sub = client.query("latest_per_key").subscribe({
  onSnapshot: (rows) => console.log("snapshot", rows.length),
  onChange: (evt) => console.log("change", evt.op, evt.version),
});
```

Expected result: query and subscription both work through regular table APIs.

Common mistake: the dedicated `client.materializedQueries.*` API is for lifecycle management (create/drop/list/status); reading result rows uses the normal query or subscribe path (`client.query(name)`; (**MemExact, next train**) `client.materializedQueries.query(name)`, which read it whole, is removed).

### HTTP / protocol examples

**MQ lifecycle management (shipped in P16 SH2; the body is a spec since Query-3):**

<!-- golden: mq-latest-per-key -->
```http
POST /api/databases/shop/materialized-queries
Content-Type: application/json

{
  "name": "latest_per_key",
  "spec": {
    "database": "shop",
    "from": { "table": "orders" },
    "group": {
      "by": [ { "expr": { "type": "colRef", "col": "customerId" } } ],
      "pick": {
        "orderBy": [ { "expr": { "type": "colRef", "col": "placedAt" }, "descending": true } ],
        "n": 1
      }
    },
    "select": [
      { "expr": { "type": "colRef", "col": "id" } },
      { "expr": { "type": "colRef", "col": "customerId" } },
      { "expr": { "type": "colRef", "col": "amount" } }
    ]
  }
}
```

The answer is `204`. `window` (`{ "keep": "7d" }`) and `currency` (`"rebuild"`) are members of this body beside `name` and `spec`; the earlier
members `sourceTable`, `type`, `config`, `configJson` and `version` answer `400 QUERY_FORM_RETIRED`.

```http
GET /api/databases/shop/materialized-queries
```

```http
GET /api/databases/shop/materialized-queries/latest_per_key
```

```http
DELETE /api/databases/shop/materialized-queries/latest_per_key
```

**Read the result** — as the table it is, through `/query` (**MemExact, next train**: the route
`POST …/materialized-queries/{name}/query`, which answered the whole result in one body, is retired and answers `404`):

```http
POST /api/databases/shop/query
Content-Type: application/json

{ "database": "shop", "from": { "table": "latest_per_key" }, "limit": 1000 }
```

The answer is `/query`'s: column arrays — `{ "columns": [...], "data": [[...], ...], "rowCount": N, ... }`, one array per column in the
result's declared order — a page at a time. A result of more than one page is read with an `orderBy` on its key and `after` from each page's
`nextCursor`. See the [HTTP reference](../reference/http-api.md#post-apidatabasesdbquery).

**The cells are `/query`'s value forms**: a decimal is a **string** at its column's scale (`"187.5000"`), a `Timestamp` is
ISO text in UTC with a `Z` (`"2026-11-30T15:30:00Z"`), a `Date` is `yyyy-MM-dd`, a `Float32` / `Double` that is not finite is `"NaN"`, `"Infinity"` or
`"-Infinity"`, and an array column is a JSON array. The body names, in a **`columnTypes`** object (column name to type), each column a reader
could not tell from its values: every array column (`"Int32[]"`), `Timestamp`, `Date` and `Decimal(p,s)` column (`"Decimal(38,6)"`), a float column that
holds a non-finite value (`"Double"`), and an `Int64` / `UInt64` column that holds a value past ±(2⁵³ − 1) (`"Int64"`, so a reader takes it from the value's
text, not through a `double`). `columnTypes` is absent when there is none, so a result of plain scalars has no such member. A materialized `sum`
of a decimal is a `Decimal(38,s)` column.

**Query MQ result table via standard query endpoint (same as normal table):**

<!-- golden: refuse-result-schema-stale (request body), with a limit -->
```http
POST /api/databases/shop/query
Content-Type: application/json

{
  "database": "shop",
  "from": { "table": "latest_per_key" },
  "limit": 100
}
```

The result is a table of the query's name, so `where`, `select`, `orderBy`, `limit` and `after` apply as to any table. It needs a `read`
statement on the result ([2.3.2](#232-who-may-read-a-result-its-own-statements)); a windowed result is read whole, its part below the
horizon computed from the source ([2.11e](#reads-below-the-horizon)).

#### Subscribing to a result {#subscribing-to-a-result}

A result is a table, so it is subscribed with the table `subscribe` message: a **`spec`** whose `from.table` is the
query's name. `target` and `filter` are retired (an `error` message with code `QUERY_FORM_RETIRED`, golden `refuse-form-retired-subscribe-target`).

<!-- golden: subscribe-table (the message, with from.table the result's name and no where / select / orderBy) -->
```json
{
  "type": "subscribe",
  "id": "sub-1",
  "spec": {
    "database": "shop",
    "from": { "table": "latest_per_key" }
  }
}
```

Expected result: a `snapshot` (the result's rows; `columns` and `data` as an answer's, one array per column) and `snapshot_complete`, then a
`change` for each row of the result that is inserted, updated or deleted. `where`, `from.filter`, `select`, `orderBy` and `limit` apply as to
any table subscription ([the stream's page](real-time.md)): `orderBy` and `limit` shape the snapshot only.

What a subscription to a result does not take:

- **The `Live` restriction holds.** `joins`, `group`, `having`, `distinct`, `offset`, `after` and `now()` are refused on the stream with
  `QUERY_STAGE_NOT_SUBSCRIBABLE` at their `/spec/…` pointer (golden `refuse-not-subscribable-group`, whose message says *subscribe to a
  materialized query instead*): the maintained result **is** the subscribable form of a group.
- **A read only through embargoed statements** (a role statement with `embargo`) is refused `AUTH_EMBARGO_UNSUPPORTED`: a result folds rows
  of every age together, so it cannot be held back by age.
- It needs `read` on the result's own name (ordinal, as for any table), and the spec's `database` must be the connection's.
- A windowed result's snapshot is its stored part and carries its horizon ([2.11e](#window-subscriptions)).

Common mistake: expecting a protocol field like `target_kind = materialized_query` (not part of shipped design).

**Trigger an on-demand MQ rebuild (P31):**

```http
POST /api/databases/appdb/materialized-queries/candles_bid_1h:refresh?await=true
```

Response (await=true): waits for rebuild to complete.
Response (await=false): fire-and-forget; poll job status to check `mqRebuildStatus`.

**Bulk-load with automatic MQ refresh control (P31):**

```http
POST /api/databases/appdb/bulk-load:begin
Content-Type: application/json

{
  "database": "appdb",
  "tables": ["quotes"],
  "options": { "postLoadMqBehavior": "skip" }
}
```

The `mqRebuildStatus` field is returned in `GET /api/databases/appdb/bulk-load/{jobId}/status`.

### A) API coverage matrix

| Capability | .NET API | TypeScript API | HTTP/Protocol | Status | Notes |
|---|---|---|---|---|---|
| Create a latest-per-key MQ (a `pick` of one row per key, descending) | `client.MaterializedQueries.CreateAsync(name, spec, window, currency)`; engine `CreateMaterializedQueryAsync(name, spec, …)` | `client.materializedQueries.create(name, spec, { window, currency })` | `POST /api/databases/{db}/materialized-queries` `{name, spec, window?, currency?}` | Implemented | TS and HTTP management surfaces shipped in P16; the body is a spec, and the kind is derived |
| Create an aggregate MQ (`group.by` and `group.aggregates`) | Same | Same | Same endpoint | Implemented | The kind is derived from the spec |
| Create a filter MQ (a `where`, no `group`) | Same | Same | Same endpoint | Implemented | The kind is derived from the spec |
| Create a first-per-key or top-N MQ (ascending `pick` of one row; `pick` of `n`) | Same | Same | Same endpoint | Implemented | The kind is derived from the spec |
| Declare MQs in schema file | `schema apply` of `materializedQueries` | `npx @aouda/client schema apply` (raw JSON) | `POST /schema/diff` and `/schema/apply` | Implemented (BL-174) | Name identity; omit map = unmanaged; `{}` drops all; replace is drop+create |
| Generic create/drop/list/status | `CreateMaterializedQueryAsync(name, spec, …)`, `DropMaterializedQueryAsync`, `ListMaterializedQueriesAsync`, `GetMaterializedQueryStatusAsync` | `client.materializedQueries.create/drop/list/status` | `GET/POST/DELETE /api/databases/{db}/materialized-queries[/{name}]` | Implemented | Full TS + HTTP surface shipped in P16 |
| Query MQ results | `QueryAsync(Query.From(queryName)…)` and `QueryMaterializedAsync(...)` | `client.query(queryName)…execute()` / `.pages()` | `POST /api/databases/{db}/query` (`from.table` = the name) | Implemented | A spec read of the result as a table, a page at a time ((**MemExact, next train**): the dedicated MQ query endpoint, which read the whole result, and `materializedQueries.query` are retired) |
| Subscribe MQ results | `GetTable(queryName).SubscribeAsync()`, or `SubscribeAsync(spec)` | `client.query(queryName).subscribe(...)` | the table `subscribe` message with `spec` = `{database, from: {table: queryName}}` | Implemented | No MQ-specific target type; the spec is held to the `Live` restriction ([above](#subscribing-to-a-result)) |
| Auto-routing base query to MQ | `QueryAsync(spec)` routes; `ClientQueryStats.RoutedTo` | `result.stats.routedTo` reports a route | `POST …/query` routes automatically; `stats.routedTo` (**ColumnarRead S18, 0.3.0**) | Partial | Routing logic is server-side engine behavior; no surface has a flag to bypass it, since routing never changes an answer. `…/query/count` is gone: a count is an aggregate of the spec |
| Explain routing decision | `ExplainRoutingAsync(...)` | Missing | Missing | Partial | .NET diagnostic API only |
| Explicit on-demand MQ rebuild | `engine.RefreshMaterializedQueryAsync(name, ct)` | `client.materializedQueries.refresh(name, {await})` | `POST /api/databases/{db}/materialized-queries/{name}:refresh?await=true/false` | Implemented (P31) | Shadow-build; result readable throughout with stale data |
| OHLC `first` / `last` aggregate | `Agg.First(expr, orderBy…)` / `Agg.Last(…)` in the spec | `agg.first(expr, orderBy…)` / `agg.last(…)` | Same `POST /api/databases/{db}/materialized-queries` | Implemented (P28) | An `aggregates` item with `fn` `first` or `last` and an `orderBy` of one column |
| Derived time-bucket group-by | `DateTrunc(unit, column).As(name)` in `GroupBy` | `fx.dateTrunc(unit, column).as(name)` | Same endpoint | Implemented (P28) | `dateTrunc` of a column: `minute`, `hour`, `day`, `week`, `month`, `year`; the key is a `Timestamp` |

### B) Missing API matrix

| Intended capability | Missing API surface | Current workaround | Planned source | Priority |
|---|---|---|---|---|
| Distinct not-ready subscription error | No `MATERIALIZED_QUERY_NOT_READY` protocol/server code | Current `TABLE_NOT_FOUND` handling | `docs/BACKLOG.md` BL-053 | Low |
| JOIN-based MQ definitions | A spec with `joins` is refused `QUERY_SHAPE_NOT_MAINTAINABLE` at `/spec/joins` | Build denormalized source table first | `docs/BACKLOG.md` BL-010 | Medium |

## 2.11a Refreshing several queries at once (pooled refresh)

**If several materialized queries share a source table, refresh them in one call.** Queries over one
source table are built from a single traversal of it, so `EquityTradeOhlc1M`, `…1H` and `…1D` decode
`EquityTrade` **once between them**, not three times. Calling `{name}:refresh` three times decodes it
three times.

**This is the recommended shape whenever you refresh by hand.**

### Waiting for a refresh: wait for its `token` (**MqConverge, next train**) {#waiting-for-a-refresh}

**Both `:refresh` forms return a `token`** — the database's position when the server accepted the refresh — and a query is
**covered** for it once its result holds every change up to that position (its status's `coveredThrough` is at or past it, it is
`Ready` and has no hole). Covered **stays** covered while no hole opens: a commit that arrives after the refresh does not undo it,
and neither does a rebuild — a `:refresh` of a query that was already covered for a token leaves it covered for that token while the
rebuild runs, since the result it had published stays the one that is read until the new one replaces it (**MqConverge CT1, next
train**; before, a rebuild made the query covered for no token until it published). A first build, or the rebuild of a query in
`Error`, has no published result and covers no token until it is `Ready`.
Two things make a query covered for **no** token until they settle: a hole, and a bulk load into one of its sources (or into the
source of a query it is built on) that has committed and whose rows are not yet in the result. A hole leaves `coveredThrough` where
it is; a load's commit lowers it below the load's position, so the load's own token waits for the load's rows.
A query over another query's result is covered only for what its upstream has applied: while the upstream rebuilds (a `:refresh`
of it, say) or holds a hole, the query above it keeps its `coveredThrough` and is covered for no newer token until the upstream
publishes and the query applies what the publish wrote.
**A `currency: "rebuild"` query is the exception to "stays covered"** (**MqConverge CT1, next train**): every commit to its source opens
a hole (it is never maintained from the commit), so it is covered for no token from that commit until a rebuild that no commit
interrupted publishes. Under steady writes that is never, or only for the moment between a publish and the next commit: waiting for its
refresh's token (`?atLeast=`, `"await": true`, `WaitUntilCoveredAsync` / `waitUntilCovered`) ends only once its writers pause. Wait for a
`rebuild` query only across a burst you know ends, or choose `current`.
So a client that refreshes while writers keep committing waits like this:

```http
POST /api/databases/{db}/materialized-queries:refresh
{ "sourceTable": "FraQuote", "staleOnly": true }

→ 202 { "status": "scheduled", "token": "01a1…", "refreshId": "…", "results": [ … ] }

GET /api/databases/{db}/materialized-queries?atLeast=01a1…     (poll every second or two)
→ [ { "name": "FraQuoteCandle1M", "covered": true, … }, { "name": "FraQuoteCandle1D", "covered": false, … }, … ]
```

until every query you refreshed says `covered: true`. With `"await": true` the server does that wait for you, up to its window
(`200` when all are covered, `202` with the token otherwise). The C# client's `WaitUntilCoveredAsync(names, token)` and the
TypeScript client's `waitUntilCovered(names, token)` are the same loop.

**Covered is not "the rebuild finished".** Covered says the result holds every change up to the token, and a query that already
covered the token when you refreshed it stays covered while its rebuild runs (above), so the list says `covered: true` — and a `202`
can come with every query covered — before that rebuild has published. To know your refresh itself is done, follow its own id
(**MqConverge, next train**): both `:refresh` forms answer a `refreshId`, and each query's status lists its recent refreshes by id
(`refreshes`: `pending`, then `complete`, `failed` with that refresh's own failure, or `refused`). Wait until your record is `complete`
and the query is `covered: true` — or send `"await": true` and take its `200`. `RefreshAndWaitAsync` (C#) waits so; `refreshAndWait`
(TypeScript) waits so too (**MqConverge, next train**).

**A query you refresh out of `Error` reads `Error` until its rebuild starts** (**MqConverge, next train**). `:refresh` is the way out
of `Error`, but its rebuild can wait — behind a rebuild of the same source table, or behind a pooled refresh's earlier source tables —
and until it starts the status still says `state` `3` with the old `errorMessage`. Beside it your refresh's record says `pending`:
that `Error` is not your refresh's outcome, so keep waiting. Once your record has ended it says what happened — `failed` with **your**
refresh's failure, though another refresh of the query is still queued behind it, or `complete`. Another refresh's record says nothing
about yours, so overlapping refreshes of a query that keeps failing do not keep a waiter waiting. A `{name}:refresh` with `"await": true` whose rebuild fails answers `200` with its record
`failed` (it answered `500` before, also when another refresh of the query was queued behind it). `RefreshAndWaitAsync` /
`WaitUntilCoveredAsync(…, refreshId)` (C#) and `refreshAndWait` / `waitUntilCovered(…, { refreshId })` (TypeScript) read it.

⚠️ **Do not wait for every query to read `current: true` in the same poll.** `current` is "current for a reader starting *now*":
under a live trickle a commit is in flight a share of the time, a poll that lands then sees that query not current, and with
several queries the chance that all of them are current in one poll falls with every query and every writer. A client that gates
on it can wait for ever while every query is in fact caught up to its refresh. The token is the condition that does not race.

### First: check whether you need to refresh at all

With `PostLoadMqBehavior.Auto` — the default — a bulk load brings its affected queries current
itself, after its commit, in the background (**WorkloadCore S09, 0.3.0**), by the table's pass (**WorkloadCore S10, 0.3.0**; until S10 most of the work happened during the load's own pass). You do not need to call refresh, and calling it makes the engine do
the work twice. Wait on `MqRebuildCompleted` / `mqRebuildStatus` instead. See
[Bulk load — do not hand-refresh](bulk-load.md).

Pooled refresh is for the case where you deliberately loaded with `PostLoadMqBehavior.Skip`, because
you wanted ingestion to finish fast and will materialize later.

**That was the recommended shape for a migration or an initial load on 0.3.0** (**LoadSpeed M.1, 0.4.0**): load every job with
`skip`, then, once the last job has committed, one pooled refresh per source table (`{ "sourceTable": "…", "staleOnly": true }`).
(**LoadSpeed M.3, 0.4.0**) `auto` now coalesces while a table loads and reaches the same time on the same load — all 13 queries
current 440.5 s after the start, against the recipe's 441.5 s — so keep `auto` unless you want maintenance off for the whole load;
the recipe still uses less CPU (28.1 against 37.4 CPU-s per million rows).
Measured on 0.3.0 (2 GB, 15.3 M trades and 30 M quotes, 13 queries): all 13 queries current 441 s after the load started against
650 s with `auto`, 42 % less CPU, 42 % fewer bytes written, the load itself at the rate it has with no queries, and identical results.
Most of `auto`'s extra cost is memory pressure: while results do not fit in memory, groups that each new job touches are written
again. A table you keep loading into stays on `auto`, since each refresh reads the whole source table. Below about 2 000 rows per
call, write with `InsertMany` rather than bulk load; from about 10 000 rows per job, bulk load. The numbers and the reasoning are in
[Bulk load — loading a lot of data into tables with queries](bulk-load.md#loading-a-lot-of-data-into-tables-with-queries).
A refresh, single or pooled, runs under the memory governor (since 0.3.0): it takes its workers' grants before it starts
(**MqConverge, next train**: each holds its worker's fold and its scan's decode buffers, and the text the scan decodes is charged
beside them while the scan runs), spills the groups that do not fit them to partition files (**MqConverge, next train**: a batch
build's), and is refused `503` with `Retry-After` — its queries left readable and behind — when memory is short.

### What a `Skip` load leaves behind

A `Skip` load marks every affected query **stale**: `GET …/materialized-queries/{name}` reports
`isStale: true` with a `staleReason` naming what happened. The query stays readable by name — it is
behind, not broken — and `staleOnly` selects exactly this set. It is not routed to while it is stale
(**ColumnarRead S18, 0.3.0**): a read of the table reads the table.

(**WorkloadCore S03, 0.3.0**) A query over another query's result (a `TopNPerGroup` over an
aggregate, say) is stale whenever that result is, with a `staleReason` naming it — whatever made the
upstream stale, except a [deferred load](#deferred-loads), whose pass feeds the queries above it. It is
rebuilt when the upstream's rebuild publishes; a `:refresh` of it alone, while the upstream is still
stale, leaves it stale. Refresh the upstream first.

Two more causes mark such a query stale (**BL-917, BL-882, 0.3.0**): its upstream query was **dropped**, or a commit's
routing to the upstream **failed** (the upstream is then in `Error`). The `staleReason` names the upstream; the stale mark
cascades through every level above it. Before, both left the queries above `Ready` and current over a result that was gone or
missing a commit.

Staleness is durable. If the server restarts before you refresh, the query is **rebuilt from source
after startup** rather than being restored with the loaded rows missing (a query that is behind has no
checkpoint — **ColumnarMerge S08**; (**WorkloadCore S11, 0.3.0**) the rebuild runs once the database is open, not
inside the open — see [recovery](#recovery-restart)). That is deliberate: serving
a result that silently omits a committed load is worse than doing the rebuild you deferred. If you
would rather control when that work happens, refresh before restarting — which is what `staleOnly`
is for.

### Deferred loads

(**LoadSpeed K31, 0.4.0**) **`PostLoadMqBehavior.Deferred` (`"deferred"`) is gone; use `Auto`.** With `Auto` coalescing while a
table loads (below) and `:commit` not waiting by default (`mqWaitMs` 0), the two differed only in that a `Deferred` `:commit` never
waited even when asked to, and that a `Deferred` load into a quiet table waited for the quiet period instead of starting its pass. A
request naming `deferred` is refused `400 BULK_LOAD_INVALID_OPTIONS`, saying to use `auto`; `mqStatus` and `mqRebuildStatus` are never
`deferred`; the C# SDK's `ClientPostLoadMqBehavior.Deferred`, `MqRebuildStatus.Deferred` and `MqCommitStatus.Deferred` and the
TypeScript client's `"deferred"` are removed. This section describes how every load whose pass has not run yet is maintained — the
"deferred loads" it names are those.

(**BatchFirst S08, 0.1.40**) `PostLoadMqBehavior.Deferred` (`"deferred"` on the wire) was for loads
large enough that keeping every query current during the load costs more than the load: the load
writes only its table, fast, and the queries catch up afterwards.

(**WorkloadCore S10, 0.3.0**) Every load but a `Skip` one now works this way: it records a pending job, and the
table's pass below is its maintenance. `Auto` starts the pass for each table it wrote as soon as it commits (multi-table and
transform loads included), and `:commit` waits for it up to `mqWaitMs`; `Deferred` left it to the quiet period. So
everything in this section applies to an `Auto` load too, except when its pass runs (and, since **LoadSpeed K31**, only to `Auto`).

(**LoadSpeed M.3, 0.4.0**) **`Auto` coalesces while its table loads.** An `Auto` load into a table that is busy — another load
in flight on it, an earlier load's job still pending, or a load into it committed within the quiet period (2 s) — leaves its job to
the table's pass as a `Deferred` one did: the queries report behind (`mqStatus: "behind"` at `:commit`) and are caught up in one pass
once the table has been quiet for 2 s, or when the oldest waiting job has waited 60 s while loads keep arriving (the server logs
such a pass as caught up at the bound). The 60 s count from the oldest load no pass has taken in, so the last loads of a long
migration are caught up 2 s after it stops, not up to 60 s later. `MqRebuildCompleted` resolves when that pass has brought the load
in — or fails, with `mqRebuildStatus: "failed"`, once a pass after the commit has left the load owed only by queries in `Error` (a
failed rebuild): they cannot take it in until they are rebuilt, which the server goes on retrying, or `:refresh` does. A load into a
quiet table starts its pass at its commit as before. On a 2 GB server loading 15.3 M trades and 30 M quotes with 13 queries, the trade load
ran at 253 k rows/s (67 k on 0.3.0) and all 13 queries were current 440.5 s after it started (650 s on 0.3.0).

- Every query over the loaded table is **behind** — readable by name (not routed to while behind, **ColumnarRead S18**),
  `isStale: true` with a `staleReason`, `pendingDeferredJobs` at least 1, `current: false` — and rebuilt at startup if the
  server restarts first. (**WorkloadCore S11, 0.3.0**) Not rebuilt any more: a query that owes a load is restored from its
  checkpoint at startup with the load still owed, and the table's pass brings the load in once the database is open. (**WorkloadCore S10, 0.3.0**) It is **owed work, not holed**: the query is not marked stale
  the way a `Skip` load leaves it, so `staleOnly` does not select it, and the reason reads "N bulk load(s) into its source
  are pending the table's pass…" (before: "A bulk load committed with PostLoadMqBehavior.Deferred; its rows are pending the
  deferred pass…"). `currentLagMs` counts from the commit of the oldest load it owes.
- The job is recorded as **pending**: which load, which table, which segments. Those segments are not
  merged by compaction while the job is pending, so the rows a query still owes stay where the load put
  them.
- `:refresh` on a query brings it current now. An **update, delete or upsert** of the table first brings
  its queries current, because applying that change to a result that does not yet hold the rows it
  changes would be wrong.
- A load that aborts records nothing.

**The deferred pass** (**BatchFirst S09, 0.1.40**). The engine brings a table's queries current in
one pass over the pending jobs' segments: the rows are read once, every aggregate and latest/first-per-key
query on the table is folded from them together, and each result is written through the ordinary
maintenance path, so a query downstream of it (a top-N over an aggregate) follows as it would after any
write. A filter, or a top-N directly over the table, takes the jobs' rows as the inserts they are through its own
maintenance (**ColumnarMerge S09, 0.2.0** — it used to be refreshed, a scan of the whole table on every pass);
a query neither path handles (an extreme or ordering over a string column), or one the replay cannot serve
exactly, is rebuilt from the table. So is a query that was already behind for another reason when the load committed — a
`Skip` load, an update dropped under back-pressure, a refused rebuild, a query in `Error` or mid-rebuild — because folding the
load's rows cannot bring back what it is missing (**WorkloadCore, 0.3.0**: the pass used to fold such a query and report
it current without those rows). Every write a pass makes to a result is one batch in the log
(**ColumnarMerge S09**), not a user write per row. The pass runs on its own once bulk loading into the table has been
quiet for 2 seconds — no load in flight, and none committed in that time (**ColumnarMerge S01,
0.2.0**: a load still streaming used to count as quiet once 2 seconds had passed since the last commit, so
a pass could start in the middle of a large load) — or once the oldest pending job has waited 60 seconds,
however busy the table is; `:refresh` on any owing query, or an update of the table, runs it at once.
Many jobs, one pass. Each query's status reports `pendingDeferredJobs` until it is current, and
`stalenessMs` says how long ago the oldest load it owes committed. The pass's workers come from the server's CPU
budget (`Aouda:Cpu:ConfiguredCores` or the probed quota), not the machine's core count (**ColumnarCore S15,
0.2.0** — see [sizing](sizing.md#sizing-cpu)).

(**WorkloadCore S17, 0.3.0**) **Those rebuilds run after the pass, not inside it.** The pass folds and replays what it
can, releases the table and its memory grant, and hands the queries it could not bring current to a background rebuild job —
one scan of the source table for all of them. Each such query keeps owing its loads (`pendingDeferredJobs`, `current: false`)
until its rebuild publishes, so nothing reads as current early; the table's other queries are current as soon as the pass
ends, instead of waiting behind one long rebuild. `:refresh` and an `Auto` load's `MqRebuildCompleted` still wait for the
rebuilds; `:commit`'s `mqWaitMs` wait is unchanged (it never waited for a query only a rebuild can bring current,
**WorkloadCore S16**). A later pass that finds a query still mid-rebuild for the same loads joins that rebuild rather than
starting another. A rebuild refused memory waits for room, as any refused rebuild does (2.11c).

**What the pass holds in memory** (**BL-690, 0.2.0**). The pass folds its jobs in waves of about a million rows,
and each wave's folded state is now reserved with the memory governor while its queries are written — before, the pass
reserved nothing, so the governor never saw it. A refusal does not fail the pass: the wave already folded is written,
and every wave after it is half the size, down to a sixteenth. (**WorkloadCore S10, 0.3.0**) An `Auto` load's
pass folds in the same waves: the fold an `Auto` load used to build as its segments were written — reserved the same way,
given up when refused or spilled, and past 256 MB on an embedded engine with no governor — is gone, and the load holds no
materialized-query memory while it streams.

The wave's reservation is made **before** it folds, from what the earlier waves measured; a refusal shrinks that wave before it folds (down to a sixteenth, which still runs), and what the fold holds beyond its reservation is charged after it. A result whose key map the budget refuses is still written at full speed: the pass reads the result's cold segments once per wave, and a refused key-map load is retried only after the memory ledger is resampled (about every 10 s).

(**MemExact, next train**) A wave's fold is on pages the memory budget admitted, and is counted as the wave's own — its pages
and its strings — while its queries are written, whatever else holds memory of the same kind. The smallest wave (one segment)
waits for a grant instead of folding past its room: at most 30 s, then the pass's queries are deferred by name and rebuilt.
Until a wave has measured what its rows fold into, the grant it waits for may be as small as the grant floor — the first
wave's estimate is the worst case, a group a row, which a small database's budget could never grant whole — and a wave that
needs more than it was granted is folded again with what it measured; only that measured need is refused.

(**WorkloadCore S09, 0.3.0**) **Maintenance asks for its memory before it takes a lock** (BL-859). Each maintenance unit — a queued
apply, an ingest-fed drain (gone in **WorkloadCore S10**), a deferred pass — asks the memory budget for a grant (a queued apply in the `Streaming` class,
ahead of waiting loads whose memory its backlog holds; a load's drain or pass in `Background`) before it takes its
queries' locks, and waits in the queue; it is never refused part-way through an apply. An apply's own queued changes count toward its minimum grant, so a backlog that fills the budget still drains. A load's maintenance that cannot
get memory within 30 s is refused before it starts, and its queries are left behind and rebuilt.

If a pass fails while writing a query, that query is left behind and owes nothing further (it is not
folded twice); refresh it, or a restart rebuilds it.

A query created after a load whose pass has not run, or rebuilt since, already holds the load's rows and owes it
nothing.

### HTTP

```http
POST /api/databases/appdb/materialized-queries:refresh
Content-Type: application/json

{ "sourceTable": "EquityTrade", "staleOnly": true, "await": true }
```

Supply **either** `sourceTable` **or** `names`, never both:

```json
{ "names": ["EquityTradeOhlc1M", "EquityTradeOhlc1H"], "await": true }
```

| Field | Meaning |
|---|---|
| `sourceTable` | Refresh every materialized query over this table, from one traversal. |
| `staleOnly` | With `sourceTable`: only the queries that are stale — a `PostLoadMqBehavior.Skip` load leaves them so (a query that only owes a load whose pass has not run is behind, not stale, and is not selected). Rejected without `sourceTable`. |
| `names` | Explicit list. An unknown name is a `404`. |
| `await` | `true` waits up to the server's await window; `false` returns immediately. A wait timeout does **not** cancel the rebuild. |

Response — `200` when the wait completed, `202` when it is still running:

```json
{
  "status": "complete",
  "sourceGroups": 1,
  "results": [
    { "name": "EquityTradeOhlc1H", "state": 1 },
    { "name": "EquityTradeOhlc1M", "state": 3, "error": "Source table 'EquityTrade' column 'Px' was not found …" }
  ]
}
```

`state` is the raw `MaterializedQueryState` value (`0` Building, `1` Ready, `2` Rebuilding,
`3` Error), matching the status endpoint's encoding. `sourceGroups` is the number of source tables
traversed — the ratio of `results` to `sourceGroups` is what the pooled call saved you.

**A query in `Error` is reported, not thrown.** The response is still `200`/`202`, because the
request was carried out; one query that could not be built does not deny you the news that its
siblings succeeded. Check the `results` list rather than relying on the status code.

**A rebuild refused for capacity is a `503` with `Retry-After`, never a `200`** (**WorkloadCore
release review, 0.3.0**). When the server refuses a rebuild for memory, WAL capacity or a
full heap (`MEMORY_BUDGET_EXCEEDED` or `WAL_CAPACITY_EXCEEDED`), on this route and on
`{name}:refresh`, the refused query is not in `Error`: it stays readable with the result it had,
is reported stale, and its rebuild is requeued for when there is room (**MqConverge, next train**: a rebuild that can never fit
is `400 STATEMENT_TOO_LARGE` and the query is in `Error` with the reason, not requeued). The `503` tells you the
refresh you asked for did not happen; retry after the `Retry-After` interval. A refusal anywhere in
the request answers the whole request with `503`, even if other queries in it were rebuilt, because
refreshing is safe to repeat.

### C# client

```csharp
var result = await client.MaterializedQueries.RefreshTableAsync(
    sourceTable: "EquityTrade", staleOnly: true, awaitCompletion: true);

foreach (var entry in result.Results)
{
    if (entry.State == MaterializedQueryState.Error)
        Console.WriteLine($"{entry.Name}: {entry.Error}");
}

// Or by explicit name:
await client.MaterializedQueries.RefreshManyAsync(
    new[] { "EquityTradeOhlc1M", "EquityTradeOhlc1H" }, awaitCompletion: true);
```

`RefreshAsync(name)` is unchanged and still refreshes exactly one query.

### CLI

```bash
aouda mq refresh --source-table EquityTrade --stale-only --await
aouda mq refresh EquityTradeOhlc1M,EquityTradeOhlc1H --await
aouda mq refresh EquityTradeOhlc1M --await     # one name: the single-query route, as before
```

`--json` prints per-name outcomes. The command exits non-zero if any query ended in `Error` — (**MqConverge, next train**) the
one-name form too: its `complete` is checked against the query's status, and a refresh that ended in `Error` is a failure (`--json`
adds `state` and `error`).

---

## 2.11b What a rebuild costs, and what bounds it

A scan-fed rebuild — `:refresh`, restart restore, or a schema-change rebuild — reads the **whole
source table**, not just rows added since the last build.

(**MqConverge, next train**) **Every rebuild is a batch build** ([§2.3.1](#where-a-materialized-querys-result-lives)), and its
memory does not grow with the result: each of its workers holds a fixed share (4 MB at most, less under a small budget), and the
groups that do not fit a worker go to partition files in the database's spill directory (**MemExact, next train**: `tmp/spill` or
`Aouda:Spill:Directories`, as a query's; before, `tmp/batchfold/`), removed when the build ends. The
first one or two workers may be drawn from the maintenance reserve, which holds two workers from a 128 MB share and one from 64 MB;
with no room for the first, the rebuild is refused before it starts and requeued, as any rebuild is, and without room for a second
it runs on one. (**MqConverge, next train**) That requeue waits for the first worker the way the worker itself asks: from the
ordinary room **or** the maintenance reserve, so it runs as soon as a running build returns a worker, even while foreground work
holds the rest of the budget; refused at that worker again, it asks for the same worker again, not twice as much. The rebuild after
a restart waits the same way before it starts. Either also waits for a small amount of ordinary memory beside that worker (64 KB), for
the build's own bookkeeping, which the reserve does not cover: with every byte of the budget held, it waits rather than starting a
build that would be refused at once. A requeue that follows any other refusal still waits for the room that refusal lacked (below). A rebuild whose first worker can never fit the database's budget is not retried: the query goes to `Error` with
the remedy (raise the database's share). A `topNPerGroup`'s workers hold up to `n` rows a group, so a large `n` over many groups
holds more than that share.

**High group cardinality costs disk and time, not memory**: a 1-minute-bucket rollup over years of ticks has one group per
minute per symbol, and its groups pass through the partition files once — and, where a partition holds more groups than a worker merges at once, through its sorted runs once more (a few times for a very large one), merged in key order (**MqConverge, next train**). An hourly or daily rollup over the same data is 60× or
1440× smaller.

(**MemExact, next train**) **A worker's share is a limit the memory pool keeps, not a promise.** A worker's group tables are pool
pages on its own account, `fold.worker.<i>`, under its grant's account in `GET /api/server/memory/accounts`; the account's limit is the
worker's share less what the worker holds beside its tables (its part of the finished rows waiting for the writer — pages of its own
account beside it, `fold.worker.<i>.output` (**MemExact, next train**) — its spill files' buffers, the rows it is folding), and its pages
count inside the grant once. When the account has no page left for the groups a worker
is about to fold, the worker writes its groups out to its spill files there and goes on — it never holds more than its share; a table
that cannot take one batch's groups even empty has the worker write out its other tables too, their pages given back. If even then it
cannot, the rebuild is refused for memory and requeued, resuming from its last checkpoint on fewer
workers, as any rebuild refused for capacity is. String values and group keys and a carried array column's cells are still held
outside the pages; a `topNPerGroup`'s kept rows are pages of the worker's account (**MemExact, next train**), taken as rows are offered
and never refused — but they count on the account, so a worker whose kept rows fill its share writes its groups out sooner.

### Removed with the in-memory build (**MqConverge, next train**)

Until this release a query over another query's windowed result, a query that selected an array column and a grouping of more
than 64 parts were rebuilt by an older build that held one entry per group in a growing grant, split its groups into partitions
past it and spilled them to the query's `_build_runs/` directory. That build is deleted: a windowed result is a batch build's
source (its stored segments and the part computed from its source, folded once), an array column is carried through the fold as
it is stored, and a definition the batch build cannot build — one that groups by more than 64 parts (and, until **Freeze-1, next train**, one that carried a `Vector` column)
— is **refused at create** with `400 INVALID_REQUEST`, `Materialized query '<name>' cannot be built: <reason>.`, and nothing is
registered. What went with it:

| Removed | What it was |
|---|---|
| `Aouda:MaterializedQueries:Rebuild:ReservationFloorBytes`, `…:Rebuild:MaxPartitions`, `…:Rebuild:MaxOutstandingSpillBytes` | The in-memory build's first grant, its partition count and its spill-ceiling report. A configuration that still sets them starts, and the server logs `Aouda:MaterializedQueries:Rebuild` as an unknown key at boot. (`ReservationCeilingBytes`, `SpillEnabled` and `PartitioningEnabled` went in **WorkloadCore S12, 0.3.0**.) |
| `<data>/materialized/<query>/_build_runs/<buildId>.mqspill` | Its spill file; an engine open no longer looks for the directory. A data directory from 0.19.0 or earlier may still hold one (a rebuild refused for memory kept it across a restart): nothing reads it or removes it, so delete `_build_runs/` by hand with the server stopped. |
| `aouda.materialized.spill_bytes`, `aouda.materialized.spill_ceiling_bytes` on `GET /api/admin/metrics` | The spill on disk and its ceiling. `aouda.materialized.pending_jobs_count` (the bulk loads a pass owes) stays. |
| `MqRebuildBytesReserved`, `MqAccumulatorGrowthsRefused`, `MqAccumulatorExcessCharged`, `MqBuildPartitioningAdopted`, `MqBuildPartitionsEvicted`, `MqBuildRunsWritten`, `MqBuildRunsFolded`, `MqBuildRunBytesWritten`, `MqBuildSpillGenerations`, `MqBuildSpillFilesCreated`, `MqBuildSpillCeilingExceeded`, `MqBuildsCompletedByPartitioning`, `MqRebuildScanBudgetGrowths`, `MqRebuildScanBudgetHighWaterBytes`, `MqAccumulatorSlackReleasedBytes` | Its counters. |

### Counters

| Counter | What it tells you |
|---|---|
| `MqBuildFoldGroupsClosed` | Groups a time-bucketed fold finished and closed because its **sort-prefix watermark** passed them (**BL-623, 0.1.38**). |
| `MqBuildFoldOutOfOrderRows` / `MqBuildFoldPrefixReturns` | How badly the input's order fits the fold: rows that arrived behind the watermark within one group prefix, and prefixes that came back after the watermark had left them (**BL-623, 0.1.38**). ⚠️ **Both are quality signals, never correctness ones** — the engine merges rather than overwrites, so disorder costs work and never a wrong answer. They are separate because a time-major stream scores `0` on the first and everything on the second. |
| `MqRebuildPooledRequests` / `MqRebuildPooledQueries` / `MqRebuildSourceGroups` | Pooled refresh usage. `PooledQueries / SourceGroups` is how many queries each traversal served. |
| ~~`MqRebuildSinksRetiredByBudget`~~ | **Removed (WorkloadCore S12, 0.3.0)**: nothing is retired for its size. |

`aouda.materialized.pending_jobs_count` on `GET /api/admin/metrics` counts the database's pending bulk-load jobs: loads whose
table's pass has not yet run (it was `mqPublishBacklog` on `GET /api/server/metrics`, gone; **BL-624, 0.1.38**).

---

### Why it ran, how far it is, and whether it loops (**MqConverge, next train**) {#rebuild-loop}

Each query's status says what its whole rebuilds were for and where the one running is:

- **`rebuilds`** — every whole rebuild since the server started, by cause (`byCause`: `create`, `refresh`, `skipLoad`, `restart`,
  `requeue`, `definition`, `lostResult`, … — the full list is in the [HTTP reference](../reference/http-api.md)), `inLast30Minutes`,
  and `restartsFromRowZero` (a rebuild whose resume point no longer held — a segment it had read changed or was compacted, among the
  cases in [§2.3.1](#where-a-materialized-querys-result-lives) — read again from the first row: one rebuild, not two; **MqConverge,
  next train**: a batch build's resume point, counted when it had read anything). A rebuild that heals a hole is named for the hole, so a `:refresh` after a `"skip"` load counts `skipLoad`, not `refresh`.
- **`lastRebuild`** — the last one's `cause`, `startedUtc` and `publishedUtc`.
- **`rebuildProgress`** — the rows read over the rows the rebuild estimated it would read, before it began, from the source's statistics
  (its window or filter applied, so a windowed query's 100 % is its window, not the table; the estimate reads no row, so a row group the
  statistics cannot decide counts whole, and a `filter` query's progress may end below 100 %). It never moves back while one attempt
  runs; every attempt starts again from 0 — a rebuild retried after a refusal, or read again from the first row, rises from 0 again, and
  one resumed from its resume point counts only the rows it reads this time, so it ends below 100 %. It was `0` from start to end before.
- **`amplification.rebuildSourceRowsInWindow`** beside `rebuildSourceRowsScanned` — what a windowed query kept of a scan it shared
  with an unwindowed one (see [2.11d](#amplification)). A windowed query rebuilt alone reads its window: a 35-day query over 120 days
  of source reads about 35 days of rows.

(**MqConverge, next train**) **One scan of a source at a time, for every whole rebuild over it.** Every whole rebuild — a `:refresh`
(single or [pooled](#211a-refreshing-several-queries-at-once-pooled-refresh)), a rebuild refused for capacity and retried, the restart's
rebuild after an open, a load's [deferred pass](#deferred-loads), a hole's heal, the `rebuild`-currency coordinator — joins its source's
next scan. While one scan of a source runs, every whole rebuild asked for a query over it waits, and the next scan rebuilds them all
together: a source is never read by two whole rebuilds at once, and however many callers ask during a scan, they cost one more scan.
Before, a `:refresh`, a retried rebuild and the restart's rebuild each scanned on their own, beside any other (a lab run had five build
tables of one source at once). Each query is still counted under its own cause in `rebuilds.byCause` (a retried rebuild that joins a
`:refresh` is a `requeue`), and a `:refresh` that joins a scan still answers its own query's capacity refusal (`503`), not another's.
Cancelling a `:refresh` stops its wait, not the scan, which other callers share — unless the refresh started that scan itself (its source
idle) and runs it under its own cancellation, as an embedded caller of `RefreshMaterializedQueryAsync(name, ct)` and a create's second
build do: then the cancellation stops the scan. (**MqConverge, next train**) Each query that scan was rebuilding is left as it was before it
began — its previous result still served, its holes its heal's (a query that was in `Error` stays in `Error` with its own message, its
`:refresh`'s) — and a commit that landed while it ran, which the scan held for the result it did not publish, is a hole that heal brings
in; the query is not current for that commit meanwhile. Before, each was left in `Error`, and nothing rebuilt it. A create whose second
build is cancelled returns — or whose wait for the source's next scan is, when the source was busy: its query exists, built and
published, stale until that heal or that scan. (**MqConverge, next train**) An embedded create cancelled **before** its first build published leaves nothing: the query is dropped, its result table with it, and the same create again works — before, it was left in `Error` and the retry was refused "already exists". A create over HTTP runs its first build with no cancellation once the query is registered (it answers `202` if the build outlasts its window). (**MqConverge, next train**) The engine's close (`DisposeAsync`, or a database's detach) ends every create still in its first build, an embedded caller's as well as a server's, and returns only once it has ended: the create throws `OperationCanceledException` and the query is built at the next open. Before, an embedded create whose caller never cancelled kept building after the close had returned and published into the closed engine. The HTTP `:refresh` routes run with no cancellation. **What a group's scan publishes, and when:** one scan
feeds every query of the group, and each query is published once its own result is written, one after another; each is current at the
scan's snapshot, plus the commits that landed while it ran, which were held and are applied to the new result once, at its publish. A
commit during the scan does not restart it. (**MqConverge, next train**) A load's deferred pass that finds its queries in a scan already
running waits for that scan rather than queuing another behind it, and a load the scan did not read — one that committed after its
snapshot — is folded into the published result by the table's next pass, not read by a second scan of the source (until then the
pass queued a second whole scan of the source, and a load that committed during a scan sent its queries to one). (**MqConverge, next
train**) The same holds when the scan was a hole's heal: its publish waits for the load it did not read, but heals the holes it did,
and a load recorded while it runs owes no second scan for the hole that scan heals (until then such a query was read whole again by the
next pass, and a key hole the scan had read was repaired again after it).

**Three whole rebuilds of one query in thirty minutes that the engine started on its own is a loop.** It writes a `Warning` line
(below, 2.13) and the `materializedQueries` component of `GET /health/detailed` reads `degraded`, naming the query, until the thirty
minutes pass with fewer. A rebuild a client asked for — a `create`, a `:refresh` of a query that owed nothing, the `:refresh` after a
`Skip` load (causes `create`, `refresh`, `skipLoad`) — does not count (**MqConverge, next train**; before, every start counted, so a
migration's create, `Skip` load refresh and check refresh read as a loop): it is still counted under its cause in `rebuilds.byCause`
and in `rebuilds.inLast30Minutes`. A `:refresh` that heals a hole counts under the hole's cause, so it is the engine's own. A rebuild that resumes from its resume point (a build refused for capacity and retried,
[§2.3.1](#where-a-materialized-querys-result-lives)) does not, and is not in `rebuilds.inLast30Minutes`: it reads only what it had not
read, not the source again (**MqConverge, next train**; it is still counted under its cause in `rebuilds.byCause`). One whose resume point turns out not to hold when the build begins (`restartsFromRowZero`) reads its source from the first row, and counts. The numbers are fixed (no setting): a query rebuilt that often is reading its whole source again and
again, and `rebuilds.byCause` says what keeps causing it.

## 2.11c When a query lands in `Error`

`GET /api/databases/{db}/materialized-queries/{name}` returns the reason in `errorMessage`.

(**WorkloadCore S12, 0.3.0**) **A query no longer lands in `Error` because its build outgrew its memory** — the build
partitions and spills instead (2.11b; **MqConverge, next train**: a batch build's workers hold a fixed share and spill to partition files). The `Error` this section used to describe ("…was retired from its rebuild because the
build exceeded its memory budget…", with the `ReservationCeilingBytes` key to raise) is gone with that key. A rebuild refused
memory before it starts is deferred, below; what reaches `Error` is a failure that is not about memory.

### A rebuild refused memory outright is deferred, not failed (**IngestAtSpeed S03, 0.1.40**)

A rebuild can also be refused before any single query has been singled out: the rebuild's own
reservation is denied, for instance. That used to leave every query in the rebuild in `Error`, which
nothing cleared. Those queries now stay **`Ready` and stale**, readable with the result they had, and
their provenance (`lastRebuildSource`) reads `DeferredMemoryPressure`. The engine retries them when
memory recovers, and `:refresh` rebuilds them at once. (**WorkloadCore S12, 0.3.0**: there is no retirement any
more; a build's own grant, refused before it starts, is deferred the same way.)

(**WorkloadCore S10, 0.3.0**) **"When memory recovers" now means: when the memory budget has room of the size it
was refused.** The rebuild is no longer re-driven on timers — a heap-recovered or resource-mode-rise edge, a 30 s look and
a 15 min slow look, up to an attempt cap, each a full rescan whatever memory had done meanwhile. Instead the query stays
readable and behind, and its rebuild waits in the memory grant queue, in the lowest class (`Maintenance`), for room of the
size it was refused. When it is served, the rebuild runs; refused again, it asks for twice as much next time. Once that
exceeds the database's governed budget it stops asking, logs a Warning naming the query and the budget, and the query stays
behind — `:refresh` still rebuilds it, for instance once the budget is larger. A rebuild refused while it was being
prepared (the result's prior state read back) is handled the same way; it used to put the query in `state: "error"`, where
reads of it threw and nothing cleared it.

(**BL-884, 0.3.0**) **A rebuild refused by a full WAL is behind and requeued, never `Error`.** When the log is at its
refusal line (`T27`), a rebuild's build writes are refused like any source write. That used to put the query in
`Error` (reads threw, routing dropped it, nothing cleared it), where a memory refusal of the same write was a deferral. Both are
capacity refusals now: the query stays readable and behind, and its rebuild is requeued. A WAL-refused rebuild waits for the
log to fall back under `T26` before it runs again, and does not double its memory ask. A **create** whose first build is
refused this way (memory or WAL) succeeds: the definition is durable, so the query exists behind and is built once there is
room — it used to answer `503` and leave the query in `Error`, so the retry was refused as "already exists".

(**MqConverge, next train**) **A rebuild refused memory to load its source's hot segments is behind and requeued, never
`Error`.** The first access to a table since the server started loads its hot segments, under the memory budget. A rebuild
refused that memory used to put the query in `Error`, with "hot segment(s) of table N could not be loaded". It is now a capacity
refusal like any other: the query stays readable and behind, and its rebuild runs again once there is room. A refusal by the
hot tier's own ceiling (`T10`, or this database's share of `T41`) waits for that tier's headroom, not for the memory budget, and
the query's `RequeueWaiting` line says so; a source hot segment larger than the hot ceiling could ever admit leaves the query behind at once,
with a `GaveUp` line naming the segment's bytes and the ceiling. A rebuild also loads
only the tables it reads. Before, every rebuild's result write made every table of the database resident and charged their hot
segments, so a small server could refuse a query over one table for another table's memory.

A result's ordinary
**maintenance** — the apply of a source's change, a deferred pass — is no longer refused there: its derived writes are admitted up to
`MaxWalBytes`, so a result that is behind at a full WAL catches up by its apply, checkpoints, and releases the WAL it was pinning,
without a rebuild; only a rebuild still waits.

(**MqConverge, next train**) **An apply waits for a full log and for memory; it is not refused.** If the log is at `MaxWalBytes`
when an apply is about to write, the apply waits, without holding its query's lock, until the log is back under `T26`, then
applies; the query is not marked stale. An apply's memory is one grant that covers its batch and the result rows it reads back,
asked before it takes the query's lock; it waits for that grant rather than being refused (see
[Sizing](sizing.md)). So a failed apply's follow-up no longer requeues a rebuild "for capacity": an apply that still fails leaves a
hole of the groups its batch touched, and its source's heal repairs those groups by reading them — or rebuilds the query whole when a
repair cannot serve them — as it heals any hole (see "a hole of groups is repaired by reading those groups" under
[routing](#routing-a-read-to-a-maintained-result)). A `topNPerGroup` over another query's result loads that result once
into memory; if that load is larger than any grant could hold, the query is rebuilt once and is maintained without the in-memory
copy from then on (until the server restarts): correct, and slower.

(**BL-785, 0.3.0**) The same holds when a [deferred pass](#deferred-loads) is refused memory part-way
through writing a query. The query is deferred, not rebuilt in the same pass: it stays readable and stale, and later
passes leave it alone until the retry rebuilds it. A refused rebuild no longer fails the pass for the
other queries. (**WorkloadCore S10, 0.3.0**) The retry is a **grant wait**, not a timer: the refused rebuild waits in the
lowest work class (`Maintenance`) for a grant of the room its refusal lacked, and rebuilds once the memory broker can serve it.
Refused again, it asks for twice as much; once the ask exceeds the governed budget it stops, and the query stays behind (stale,
readable) for a `:refresh` or a larger budget, with the reason in the log. So it is retried only when the room exists, at most
log₂(budget ÷ floor) times, never from row 0 on a schedule. A requeued rebuild that waits past a sampling tick logs why once a minute (no room, higher-priority work ahead, the WAL, or no rebuild slot).
(**MqConverge, next train**) Once a whole rebuild of the query has published since the refusal (the retry's own, or one that published
while it waited, such as a `:refresh`), the retry ends: a hole that opened after that rebuild's snapshot (an apply of the commits held
during it that failed, or that could not be applied exactly) is healed as any other hole, a group's hole by a repair of its groups, not by
the retry rebuilding the whole query again.

(**MqConverge, next train**) **A refused rebuild waits for what refused it.** The retry above waited for a grant of governed room
whatever had refused the rebuild, so a rebuild refused by something a grant cannot fix was served at once and refused again. Now
it waits on the resource that refused it: a refusal for **room** waits in the grant queue as above; a refusal by the **managed
heap** (the process ran out of memory while the budget had room) waits until the heap is back under the memory broker's line
(80 % of the heap limit live, 90 % committed), checked every sampling tick, and asks for no grant; a refusal by the **log**
waits for the log to fall back under `T26` and asks for no memory; a refusal by the **read path's ceiling** (`T15`, the
transient budget) waits until reads hold less of that ceiling. A later refusal of the same query moves the wait to the newer
resource. Each time the same rebuild is refused again, what it waits for doubles — room under the heap's line, room under the
read path's ceiling, or the grant — and once that is more than the resource could ever give (the largest grant, or the whole
`T15`, or the heap's room — below), the query is left stale and readable, counted as abandoned, until a `:refresh` rebuilds it (an
insert into its source does not: a stale query applies every update as a current one does, and an applied update asks for no rebuild). The largest grant is read at the budget's ceiling with no measured GC overhead, not as the overhead holds the
budget down for a moment (**MqConverge `GB1`, next train**; before, a heap ask over the lowered budget was abandoned while the
overhead was high, and nothing asked for the query again). A heap refusal that itself asked more than the heap's room could ever be on this server — the broker's line at the
heap limit the server bound (80 % of it live, 90 % committed or the GC's working room below the limit), with nothing live — is
**`Error`** at once with the reason; it waited for ever before (**MqConverge, next train**). A moment when the room is smaller — the
limit as the native reserve lowered it, or the limit less the GC overhead measured at the last compacting collections — is a **wait**,
never `Error`: the requeue says what it waits for and is served when the limit or the overhead moves back. Until `GB1` that moving
reading was the bound, and at a 768 MiB ceiling four queries went to `Error` when it dipped under their 64 MiB for a moment
(**MqConverge `GB1`, next train**). Two of the figures that wait reads come only from the GC's **compacting** full collections —
the bytes it kept committed after the last one, and the overhead measured over the last twelve — and an idle server may have none
for an hour, so the wait never ended though the live heap had room (at a 768 MiB ceiling eight requeues waited 20 minutes and more
each, on free memory the GC kept committed). A requeue — or a failed apply's wait to be rebuilt whole (**MqConverge `HD1`, next train**) — that has waited a minute on those figures, with the live heap leaving room
for what it asks under both of those lines (so that a collection, which gives back no more than what is not live, could serve it),
now asks for **one compacting collection** — at most one a minute for the whole server — and reads them again; the server
logs each one it forces (`heap wait: forced one compacting collection …`). None is forced while the GC's committed bytes leave
less than its working room below the heap limit (or the runtime has just refused a lower limit, counting more than it reports), where
a forced collection can crash the runtime: there, and so on a server below
the [minimum ceiling](sizing.md) for its load, the wait lasts until the GC gives that memory back on its own, and the requeue's
log line says no collection was forced and why (**MqConverge `GC1`, next train**). A batch build that ran out of heap asks what it held — its workers'
grants, or, when more, what its workers' state and its finished rows held, measured from their arrays — never what the whole heap
grew by while it ran (other work's allocations are not its own: a load beside it no longer makes it ask more and give up sooner), and
never more than the heap's room, since its next attempt runs on at most half the workers (**MqConverge, next train**). A rebuild that **can never fit** — its memory floor is larger than any grant the database's (or the server's) budget
could hold, the `STATEMENT_TOO_LARGE` case — is no longer retried and then left stale: the query goes to **`Error`** with the
reason, and a `:refresh` once the budget or the rebuild's settings change clears it. An apply that ran out of heap has the
groups it was writing repaired at once, by reading them: the repair asks for its own memory, which waits while the heap has no
room, so nothing is rebuilt from row 0 into the same heap. Only a hole that has to be rebuilt whole (a query whose groups cannot
be repaired, or whose repair ran out of heap too) waits for the heap to recover first, and that wait asks for the same one compacting collection as a requeued rebuild
does, so it ends on an idle heap; while it waits, any hole of the query that can be repaired is repaired (**MqConverge `HD1`, next
train**).

(**MqConverge, next train**) **Maintenance does not meet the read path's ceiling.** A deferred pass reads the rows it folds
into inside its own memory grant, as an apply does, so its reads are charged to the grant and never refused part-way. A
rebuild's writes into its new result are covered by the rebuild's grant and are not refused part-way through the build, and a
rebuild's scan, when another query's apply is waiting for memory, lets it go first (it releases what its sinks do not need) and
then carries on rather than failing and starting again from row 0.

### After a restart, a query is stale until it is rebuilt (**BL-786, 0.3.0**)

When a restart finds no checkpoint it can use for a query's result, it rebuilds the result from the
source, and the query reports **stale** until that rebuild finishes. If the rebuild is refused memory,
the query stays stale and readable and is retried like any deferred rebuild. A load in the meantime
adds its rows but does not make the query current. A stale query is never used to answer a query on
its source table (automatic routing) and never checkpointed. Before this, a refused rebuild at open
could leave a query reporting `Ready` and current while missing most of its rows.

### Only a rebuild from the source clears "stale" (**IngestAtSpeed S03, 0.1.40**)

A query marked stale is missing rows that are not in its result: a load that was deferred for
memory, a `Skip` load, a maintenance apply that failed part-way. A later bulk load's maintenance
adds exactly its own rows and does not repair that. It therefore **no longer clears the mark**.
Before this release it did, and the query then read as current while missing whole loads. Only a
rebuild that scans the source table clears it: `:refresh`, a fallback rebuild, or the automatic retry
of a deferred query (**WorkloadCore S10, 0.3.0**: the requeued rebuild, served when the memory budget has room) — or, for a hole of some
groups such as a failed apply's, a repair that reads those groups from the source (**MqConverge, next train**). If a query stays stale after a load, that is the reason, and `:refresh` (pooled
with `staleOnly`) is the remedy.

A query whose maintenance **failed to apply** a change is healed by the engine, not left for `:refresh`. (**MqConverge, next train**) The groups its batch touched are repaired by reading them, or the query is rebuilt whole when a repair cannot serve them; an apply is not refused for memory or the log (it waits for them), and one the managed heap gave out in has its groups repaired at once, behind a grant the heap is held to — only a hole that a whole rebuild must heal waits for the heap to recover. Before, a memory or WAL refusal waited for room as a refused rebuild does, and any other failure was rebuilt whole at once. A whole rebuild that publishes but cannot clear a hole recorded under it is followed by that hole's heal — a repair of its groups when it is one, else another whole rebuild, a bounded number of times; a query still stale after them logs "still stale after N rebuild attempt(s)" and needs a `:refresh`.

## 2.11d What a query costs to maintain: the `amplification` object {#amplification}

A materialized query trades write cost for read cost. Until now you could see only half of that
trade: the engine could say precisely what a **bulk load** cost its materialized queries and nothing
at all about what a **stream of ordinary inserts** cost them — which is the shape most deployments
actually run in, and the shape the remaining cost is worst on.

`GET /api/databases/{db}/materialized-queries/{name}` (and the list route) now carries an
`amplification` object **per query**:

```json
{
  "name": "candles_bid_1m",
  "state": 1,
  "rowCount": 41200,
  "amplification": {
    "sourceRowsIngested": 1000000,
    "keysPlanned": 1000000,
    "priorRowsRead": 958800,
    "applies": 512,
    "resultRowsUpserted": 1000000,
    "resultRowsDeleted": 0,
    "rebuildSourceRowsScanned": 0,
    "rebuildResultRowsWritten": 0,
    "sourceColumnsDecoded": 12000000,
    "sourceColumnsDeclared": 3000000,
    "resultRowsWritten": 1000000,
    "writeAmplification": 1.0,
    "readAmplification": 4.0,
    "isEmpty": false
  }
}
```

| Field | What it counts |
|---|---|
| `sourceRowsIngested` | Source-row changes this query was asked to absorb, on either path. The denominator of `writeAmplification`. |
| `keysPlanned` | Result-table keys the maintainer asked to read back before computing its mutation |
| `priorRowsRead` | Prior result rows that read-back actually returned (≤ `keysPlanned`) |
| `applies` | Calls into the result applier — the batch count, not the row count |
| `resultRowsUpserted` / `resultRowsDeleted` | Result rows physically written or removed by maintenance |
| `rebuildSourceRowsScanned` / `rebuildResultRowsWritten` | The same, for a **rebuild** rather than incremental maintenance |
| `rebuildSourceRowsInWindow` | (**MqConverge, next train**) The source rows its rebuilds **kept**: those inside its window, every row without one. Queries rebuilt together share one scan, and each is credited the whole scan's rows in `rebuildSourceRowsScanned`; this is what the query needed of it |
| `sourceColumnsDecoded` | Source column *values* materialised on this query's behalf — rows scanned × the width the scan actually decodes |
| `sourceColumnsDeclared` | Column values the query's **declaration** says it needs, over the same rows |
| `resultRowsWritten` | Every result row this query caused to be written, maintenance **and** rebuild |
| `writeAmplification` | `resultRowsWritten / sourceRowsIngested`. `null` while nothing has been ingested |
| `readAmplification` | `sourceColumnsDecoded / sourceColumnsDeclared`. `1.0` once the scan reads only what the query declared; greater while it reads everything |
| `isEmpty` | `true` when nothing has been recorded |

### Reading the two ratios

**`writeAmplification` — result rows written per source row ingested.** A `latestPerKey` over a
high-rate feed sits near `1.0`: every tick upserts one row. An `aggregate` over a coarse bucket
should sit *below* `1.0` once buckets start being revisited rather than created. A ratio climbing
well above `1.0` means each source row is provoking several result writes — usually a bucket too
fine for the arrival rate, or a rebuild firing repeatedly.

⚠️ **A rebuild's writes are in the numerator on purpose.** A rebuild provoked by an ingest is exactly
the amplification this number exists to expose, and a numerator that excluded it would go *down* as
the engine got worse.

**`readAmplification` — source column values decoded per column value the query declared.** A
materialized query's source scan currently decodes **every column of every row**, even for a query
that declared which three it needs. On a twelve-column table feeding a three-column aggregate that is
`4.0` — four times more column values than the query reads. There is nothing you can configure to
change that today; the number exists so the cost is a measurement rather than an argument from source
code, and so a future improvement is checkable.

### What it is not

- ⚠️ **Not a process total, and not summable into one.** An eight-query fan-out reports eight of
  these. A process total cannot be divided back out, and it is the per-query figure an operator can
  act on.
- ⚠️ **Not persisted, and not comparable across a restart.** Every counter is since **process
  start**. A restart zeroes them.
- ⚠️ **Not a rate.** These are monotonic totals plus two ratios over them. To get a rate, poll and
  difference.
- 🔎 **Omitted entirely for a query that has done nothing**, so an idle query's response bytes are
  unchanged — treat an absent `amplification` as "no data yet", not as zero.

### What it does not change

Nothing about how a query is maintained. The counters are a handful of interlocked adds per commit
batch — never per row — on a path that has just done a keyed read-back and an engine write.

## 2.11e Windows: keep the recent part, compute the rest (**Horizon, 0.5.0**) {#windows}

A time-bucketed `aggregate` keeps one group per series per bucket **for ever**. Minute candles over 1,634 instruments and 60
days are 26.3 million groups; over ten years they would be billions — every one built by a history load and stored, and almost
none of them read. A **window** bounds that. A windowed query keeps and maintains only the groups whose time lies at or after
its **horizon** `H` — the server's clock minus `keep` — and a read of anything older is **computed from the source** by the
query's own build code.

**A window decides what is fast, never what is returned.** A read of a windowed result returns, for any range, what the same
query without a window returns. Choosing too short a window makes old ranges slower to read, not wrong.

### Declaring a window {#declaring-a-window}

`"window": { "keep": …, "column"? }` on the query's entry in `aouda.schema.json`, or beside `spec` in
`POST /api/databases/{db}/materialized-queries` (the entry is `{spec, window, …}`):

<!-- form of golden: mq-aggregate, as a declaration (no `database`), with a window -->
```json
"EquityTradeOhlc1M": {
  "spec": {
    "from": { "table": "EquityTrade" },
    "group": {
      "by": [
        { "expr": { "type": "colRef", "col": "Ticker" } },
        {
          "expr": {
            "type": "call", "fn": "dateTrunc",
            "args": [ { "type": "literal", "value": "minute" }, { "type": "colRef", "col": "Ts" } ]
          },
          "as": "Minute"
        }
      ],
      "aggregates": [ /* open, high, low, close, volume */ ]
    }
  },
  "window": { "keep": "7d" }
}
```

- **`keep`** is a whole number (1–100000, no leading zero) of minutes, hours, days or weeks: `"90m"`, `"36h"`, `"7d"`,
  `"2w"` — and a whole multiple of the query's bucket.
- **An aggregate** takes a window when its `group.by` has a time bucket: `dateTrunc` of a column with the unit `minute`, `hour`,
  `day` or `week`. The window column is that bucket's output; with more than one bucket,
  `window.column` names the one the window sits on.
- **A top-N** takes a window when its `group.by` includes a time column of its source (a `Timestamp` or `Date`);
  `window.column` is required and names it. A `Date` column needs a `keep` of whole days or weeks. **A `pick` of one row per key with a
  window is a windowed top-1**: the server derives a top-N with `n` 1, because a per-key result takes no window, and it
  takes this rule — `window.column` names the time column. Without a window, the same `pick` is a latest- or first-per-key result.
- `schema export` writes the window. **Changing it changes the definition**: a replace (drop, then create), rebuilt for the
  new window. Nothing is migrated.
- A windowed result is **clustered by its window column alone** — an aggregate's window bucket even when another bucket comes
  first, a top-N's window column — so that each of its segments covers one stretch of time ([expiry](#window-expiry)).

### What is refused {#window-refusals}

Each of these is refused at create, with the reason in the error:

| Declaration | Why |
|---|---|
| A window on a Filter (a spec with a `where` and no `group`) | Its rows have no time key. A window there could only mean "rows idle for longer than `keep` are gone", which drops rows from the answer instead of caching part of it |
| A window on an aggregate with no time bucket, or on a `dateTrunc` of `month` or `year` | Nothing to window; months and years have no fixed width |
| A `keep` that is not a whole number of `m` / `h` / `d` / `w`, or not a multiple of the bucket | The horizon sits on a bucket boundary, so that each group lies wholly on one side of it |
| Two time buckets and no `window.column`, or a `window.column` that is not a bucket output; a top-N (a windowed pick of one row per key included) whose window column is missing, not in its `group.by`, or not a `Timestamp` / `Date` | No window column to apply the horizon to |
| A query over a windowed result that declares **no** window, or a longer `keep` than its upstream's | Below its upstream's horizon the upstream ignores late rows and deletes, so a group kept there would go stale unseen. For the same reason a Filter, or an unwindowed pick of one row per key (a latest- or first-per-key result) — which cannot declare a window — is refused over a windowed result |
| A window over a source with **retention** (for a query over a windowed result: the first table up the chain that is not one) — and retention on a table that such a window computes from | A read below the window is computed from the source; once the source has dropped a range nothing can recompute it, and the window would change the answer ([below](#queries-over-a-table-with-retention)) |

The window rule is checked again when an upstream is **created again** under queries that read it: an upstream re-created narrower than a dependant is refused (`400 INVALID_REQUEST`), not rebuilt to the new reach, and a schema apply that would break the rule is refused whole, before any change.

### The horizon {#the-horizon}

`H = floor_to_bucket(server clock − keep)`: a `7d` window on minute candles keeps every minute from seven days ago, rounded
down to the minute.

- **The clock is the server's, not the data's.** A history loaded oldest-first does not drag the horizon through every year,
  and a row stamped in the future does not expire anything. Weekends and holidays are covered by `keep`'s margin and, past
  it, by the computed read.
- **Persisted, then published.** The first `H` is written to the catalog when the query is created, before anything is built
  into its result. A `horizon-advance` housekeeping job then raises it — every one slice / 8, at least every minute
  ([defaults](defaults-reference.md#horizons)) — and writes each new value to the catalog **before** any reader is given it.
  Readers use only that persisted value, so the result stores up to one tick beyond `keep` (for a `7d` window three hours,
  for `35d` 21 hours).
- **It never moves back** — not for a clock stepped back, a crash, or a rebuild's table swap (the horizon follows the query's
  name). A clock that jumps forward expires early; for a windowed result that is only a cache miss.
- **Pinned per read.** A read uses the horizon of the snapshot it captured; an advance that lands while it plans does not
  change its answer.
- A `topNPerGroup`'s horizon is floored to its `keep`'s unit (its groups carry the exact time). A query over a windowed result
  never has a horizon below its upstream's: it takes the higher of its own and its upstream's, raised to its own bucket — hour
  candles over minute candles have an hour-aligned horizon.

### Maintenance builds nothing below the horizon {#window-maintenance}

- A commit's rows whose bucket lies below `H` are dropped before the query computes. A delete or update of a row below it
  changes nothing in the result; an update that moves a row across it is the insert or the delete it is for the window.
- The deferred pass after a bulk load skips a loaded segment whose time column lies wholly below `H` without decoding it, and
  folds only the window's rows of the rest. Every rebuild — create, `:refresh`, the restart's — scans its source with
  `time ≥ H`, so segments, row groups and granules below it are not read.
- So **a history load costs a windowed query only metadata.** On a Derive-shaped history load the three windowed queries'
  share fell from 39.7 to 0.0 CPU-seconds per million rows, and the whole load's from 51.0 to 11.1 — what it costs with
  those three queries left out (11.3).
- A late row inside the window updates its group exactly. A row below it stays in the source table and is in the answer of
  any read of that range. A row whose window time is **null** is outside every window and answered the same way.

### Every read is complete: the part below the horizon is computed {#reads-below-the-horizon}

Every read of a windowed result — rows, `count`, aggregates, `group`, `distinct`, `orderBy` with `limit` / `offset`,
a stream, `POST …/query` with `from.table` set to its name, a named query — is answered in two parts, by one scan into
one result (a windowed result read through `/query` is read whole, with the read's own predicate pushed to the source):

1. **At or after `H`, from the result table.** The read carries `window column ≥ H` (its snapshot's `H`), so a group still
   stored below it — built before the horizon last moved, waiting for expiry — is never returned.
2. **Below `H`, computed from the source** by the same batch fold a rebuild of the query runs (**MqConverge, next train**: it was
   the query's group accumulator), so a computed group is the group a rebuild would have stored. The read's predicate is pushed to the source through the bucket (`Minute >= a` becomes `Ts >= a`
   rounded up to the minute; a ticker condition carries over), so one series' day below `H` reads that series' day. A
   condition on an aggregate output (`close > 100`) is applied to the computed groups. A read whose time bound lies at or
   after `H` computes nothing.

What it costs is the caller's question, and visible:

- **`stats.windowCompletionRows`** on `POST …/query` and on the materialized-query endpoint is the number of source rows the
  computation folded (those the read's predicate, pushed to the source, selected — not every row its scan decoded); it is absent
  when nothing was computed.
- **A read with no time bound computes the whole history below `H`** — it asked for everything.
- **The computed groups are charged to the read's memory budget.** (**MqConverge, next train**) The read is charged for everything a
  piece holds at once: the fold's fixed working memory (a few MB at most, its scan's decode buffers among them, and no more than a
  quarter of the piece's share unless the query's plan needs more; past it the fold spills to temporary files), the text the piece's
  scan decodes beyond those buffers, as it decodes it, the piece's groups as they are written, and the copy the read scans. Before, the fold's state
  was charged but its groups were then written a second time into an uncharged copy, and at 100 million rows that copy ran the
  server out of heap. (**MqConverge, next train**) The part is computed from **one** scan of a pinned view of the source, however
  long its history, folded as a rebuild folds it (a segment that holds its series' rows in time order is grouped as it is read, and a
  segment larger than one piece is read a row group at a time, a piece handed between two (**MqConverge, next train**): a segment of
  many series no longer goes to temporary files whole, and a segment whose every row is at or above `H` — a live trickle's, flushed —
  no longer stops the others from being grouped; nor, once it ages below `H`, do such small segments of many series' rows, however
  many a live trickle has left there: the read first notes their groups in a compact filter (about 10 bits a group, within a quarter of
  the read's share and charged to it — millions of rows at a read's share), groups the other segments as it reads them, and sends
  only the groups the filter may hold — the small segments' own, and about one in a hundred others — to temporary files, to be merged
  with the small segments' rows (**MqConverge, next train**); rows in no such order, a row group whose groups alone outgrow a piece,
  and every segment of a source whose small segments below `H` hold more rows than that filter — until a merge folds them — go to
  temporary files past the fold's working memory and are merged), and
  handed to the read **in pieces** as its groups are finished — each scanned into the read's result and let go before the next, a
  piece cut at half of what the read may still grow to beside the fold's working memory — so a long history holds one piece at a
  time, as a stored read holds one segment. Before, a part too large for one piece was cut into bucket-aligned ranges of the source's
  time and each range was a scan of its own; on a source partitioned by series, whose every segment spans the whole history, each range
  read the whole source again, and the minute candles' history of 22 million rows took 20 minutes to read. Only a read ordered by the
  window column with a `LIMIT` (below) still cuts by time. A single bucket that alone outgrows the read's ceiling is refused
  `400 STATEMENT_TOO_LARGE` with no `Retry-After`, as a stored read of that size is; one refused only because other work holds the
  memory is `503` + `Retry-After` ([sizing](sizing.md#windowed-results)). (**MqConverge, next train**) The rows the read gathers
  from the pieces are charged as they are gathered, beside the piece it holds: a read of the whole history that cannot fit its
  ceiling is refused the same way part-way through its pieces, where it used to gather them uncharged and, at 200 million rows on a
  1.5 GiB server, run the server out of heap. Page such a read with `orderBy` on the window column and a `limit`.
  (**MqConverge, next train**) What else the read keeps while a piece is folded — a `distinct` read's set of values, a group's or an
  aggregate's running state, the rows of a page — is charged beside the piece, and a piece is cut to half of what is left
  beside it, so the read is held to one ceiling for everything at once (embedded reads too, outside a request). (**MemExact, next
  train**) The materialized-query endpoint that read a result whole (`POST …/materialized-queries/{name}/query`) is retired (`404`):
  read the result as a table, page by page with its cursor; a client's whole read is held to its byte bound and refused
  `RESULT_TOO_LARGE` past it, never cut.
  (**MqConverge, next train**) The same holds for a whole read of an unwindowed result: its rows are charged as they are gathered, and
  the answer's arrays before they are built from them (the build holds the gathered rows and each built column at once), so a result
  that cannot fit is refused part-way, `400 STATEMENT_TOO_LARGE`. Before, such a read gathered its rows uncharged, and at 200 million rows
  on a 1.5 GiB server the read of a day-candle result ran the server out of heap building its answer (`503`).
- **A read ordered by the window column with a `LIMIT`** (a keyset page) computes only the pieces it needs, in its own
  direction: bucket-aligned ranges of the source's time, each a scan of its own. An unordered `LIMIT` that the stored part satisfies computes nothing.
- (**MemExact, next train**) **A page after the first** (`after`) computes from its cursor's first key on when that key is the
  window's time bucket or a column the query groups by (not a decimal or a float): the groups before it are not folded again. **A page ordered by the result's key** — what a client that streams a result asks for — whose first
  column is an integer group column (`SecurityId`) computes the groups of its page: pieces of that column from the cursor, one
  value wide and doubling, stopping once the page is full. It does so where the source's statistics keep that column apart (a
  source partitioned or clustered by it, as the Rates quote tables are partitioned by `SecurityId`, `Source`); on a source whose
  every row group holds every value it computes the part once a page, as before. A first key that is a string group column is
  not cut: the page computes from its cursor's value to the end. A first key that is a decimal or a float group column, an
  aggregate output or a computed value does not narrow the part: every page computes the whole part below `H`, as before. Before, every page of such a read computed the whole
  history below `H` — on a 50 M-row Rates load, 13–20 s a page.
- A windowed query over another windowed result computes its part below `H` from its upstream's answer, which is complete by
  the same rule.

Measured on the Derive-shaped `lab` soak: one ticker's trading day of minute candles, three days below a `7d` horizon, was read
in **38.1 ms p50** for the largest ticker and **15.7 ms** for the median — against 42.3 and 36.4 ms for the same day read from
a stored, unwindowed result.

### A read of the source is not routed to a windowed result {#routing-inside-the-window}

A question on the source is **not** [routed](#routing-a-read-to-a-maintained-result) to a windowed result:
the spec's router declines it, whatever its time bound, and the source answers. (Before, a question whose lower time bound on the
window's source column lay at or after `H` was routed to it.) Read the windowed result by its name and every read is complete, as
[above](#reads-below-the-horizon). Answering one question partly from the result and partly from the source (a routed union across `H`)
is not built.

### Expiry: whole segments, nothing written {#window-expiry}

So that old data can leave without being rewritten, a windowed result keeps its segments inside **time slices** of its window
column: the largest of hour, day, week or month that is at most `keep / 4`, never smaller than the bucket — a day for a `7d`
window, a week for `35d`. Every flush writes one segment per slice its rows fall in, and leaves out every row below `H` and
every null time; a rebuild's output is cut the same way. The hot and cold coalescers merge only one slice's segments, and never
a segment that reaches below `H` — that one is left whole for expiry.

After each horizon round the engine **retires every segment whose newest time lies below the published `H`** — from the
catalog's time facts alone, all of a table's in one catalog batch, with no row read and **no data byte written**. The files go
once no reader that pinned the segment still holds it, with its key partitions and its deletion mask. A round that retires
writes two catalog records — the horizon's and the batch — however many rows or segments go.

- When a result's write buffer holds **a quarter** of its rows below `H`, its flush is asked for, and writes none of them.
- A segment with no time facts on the window column is kept and reported (unknown keeps).
- A crash between the catalog batch and the files loses nothing and brings nothing back; the restart removes the leftover files.
- **Replicas:** a replica maintains its materialized results itself, from the rows it replicates, and advances a windowed
  result's horizon on its own clock as a primary does; it logs nothing doing so, and takes no result horizon from its primary
  (before, a replica took its primary's result rows and horizon).
  (A table's [retention](retention.md#replicas) horizon advances on each engine's own clock; an early expiry reaches replicas as a
  logged record.) An engine that is not a replica also logs every horizon once when it opens, so a table's horizon saved just
  before a crash still reaches replicas and point-in-time restores; a result's horizon is each node's own, and a restored result is
  rebuilt.
- **What is stored:** the window, plus at most about one slice (a quarter of `keep`), plus whatever segments a pinned snapshot
  still holds. Measured at steady state: **1.140 ×** the groups in `keep` for `7d` minute candles, **1.028 ×** for a `1d`
  window — and 3.1 × and growing with expiry taken out. Retiring 120 segments took one catalog batch and about 30 ms; an hour
  of expiry on the real clock removed 92 files and wrote nothing beside a removal.
- **Nothing to configure** — no slice width, no cadence ([defaults](defaults-reference.md#horizons)).

Counters: `MqHorizonRowsDropped` and `MqHorizonSegmentsSkipped` (maintenance below `H`), `WindowCompletionPieces` and
`WindowCompletionSplits` (computed reads), `ExpiredSegments`, `ExpiredRows`, `ExpiryUnknownFactsKept`,
`ExpiryFlushesRequested`, and `ExpiryDataBytesWritten`, which stays `0`.

### Status {#window-status}

`GET /api/databases/{db}/materialized-queries[/{name}]` reports **`window`** (the declaration, `{ "keep": "7d" }`, with
`column` when declared) and **`horizon`** (the current `H`, UTC) beside `current` and the frontier; both are absent for a query
without a window. The C# SDK's `MaterializedQueryInfo.Window` / `.Horizon` and the TypeScript client's `MaterializedQueryStatus`
carry them. `current` keeps its [one rule](#routing-a-read-to-a-maintained-result) for the stored part; the computed part is read
from the source at the reader's snapshot, so it is never behind.

### Subscribing to a windowed result {#window-subscriptions}

A subscription to a windowed result gets its **stored part**: the snapshot holds the groups at or after `H` and nothing below
it, and `snapshot_complete` carries `horizon` and `horizon_column`. Nothing below `H` is computed for a subscription, because
no change event would ever maintain it (`total_matches` of a named-query subscribe counts the same stored part); an HTTP read of
the result is still complete. When the horizon rises the subscriber receives one **`horizon`** message, and no row event for the
groups that left; the client drops every row it holds below the new horizon. The messages, their order in the stream and what
an older client does: [real-time — horizons and range deletes](real-time.md#horizons-and-range-deletes).

A notice's time is written as the column's rows are: a `Timestamp` as ISO-8601 UTC with a `Z` (`"2026-10-01T00:30:00.123Z"`), a `Date` as
`yyyy-MM-dd` (the first day at or after the cutoff). A subscription whose `select` does **not** carry the horizon column under its own name (a renamed
column, a computed output of that name, or a projection without it) cannot apply the notice to its rows, so the notice is marked
`ended: true`: the server has closed that subscription, and the SDK subscribes again and delivers a fresh `snapshot`.

### Queries over a table with retention {#queries-over-a-table-with-retention}

A table can declare **retention** ([retention](retention.md)): its rows older than `keep` stop being returned and leave by whole
segments. A materialized query over such a table is **not** windowed — it **keeps its history** below the table's horizon:

- **Expiry is not a change to the source**, so nothing is retracted from its results — the downsampling pattern: raw rows for
  90 days, daily candles for ever. A `DELETE` before a time on such a table is an early expiry, and is treated the same way.
- **A rebuild keeps the history.** It reads the table from its horizon, rounded up to the query's bucket, and copies the old
  result's groups below that cut into the new result as they were — across a `:refresh` and a restart's rebuild alike. A
  query's **first** build carries nothing: it computes every group from the rows the table holds, so a query created after the
  table has expired rows starts without them, and its group straddling the horizon counts only the rows at or after it.
- **`TRUNCATE`** (**Horizon, 0.5.0**) empties the table; its results are rebuilt and keep their history below the cut, as
  every rebuild over the table does, and the group straddling the horizon is carried as it was (BL-1063, below), so it may still
  count truncated rows from between the horizon and the cut. The groups at or after the cut are recomputed from the empty table,
  so they are gone. An unfiltered `DELETE` instead retracts exactly the visible rows. Use `TRUNCATE` to empty the table and keep the
  history; no statement also clears a result's history — drop the query and create it again.
- **Known limitation (BL-1060):** a query over such a table must split its groups by the retention column — an `aggregate`
  grouped by a time bucket of it (or by the column itself), or a `topNPerGroup` grouped by it; a `latestPerKey`, `firstPerKey`,
  `filter` or any other query is refused at create, and retention is refused on a table such a query reads. Incremental
  maintenance would keep their history and a rebuild drop it.
- **Known limitation (BL-1063):** every rebuild over the table, whatever caused it, recomputes every group at or after the cut `K`
  (the horizon rounded up to the query's bucket) and carries every group below it — the one straddling the horizon included — as
  the old result held it (its rows below the horizon are gone, so it cannot be recomputed). A change to a carried group that only a
  rebuild picks up — a deleted minimum or maximum, a bulk load folded by the rebuild rather than incrementally, a `TRUNCATE` — is
  not reflected in it, its count and sum included. A straddling group exists only for a bucket coarser than a minute (an hour,
  day, week, month or year) when the horizon is not on its boundary. A result that is behind when it is rebuilt — it had not yet
  absorbed a change, such as a bulk load whose deferred pass had not run — loses below `K` whatever it had not absorbed.
- **Known limitation (BL-1061):** a read of a table with retention is not routed to a materialized result; it reads the table.
- No window over such a table (refused, above): use raw retention plus **unwindowed** results.

On a table **without** retention, a `DELETE` before a time is a statement-time delete, and every result over the table is rebuilt
when it deleted anything ([retention](retention.md)).

### Derive's shape: minute and hour candles {#derive-windows}

The Derive app reads minute candles only for its one-day chart (up to five days back), hour candles for its five-day chart (up to
a month back), and daily candles for everything longer. Its windows follow:

<!-- form of golden: mq-aggregate, as a declaration (no `database`), with a window -->
```json
"materializedQueries": {
  "EquityTradeOhlc1M": {
    "spec": {
      "from": { "table": "EquityTrade" },
      "group": {
        "by": [
          { "expr": { "type": "colRef", "col": "Ticker" } },
          { "expr": { "type": "colRef", "col": "Source" } },
          { "expr": { "type": "call", "fn": "dateTrunc", "args": [ { "type": "literal", "value": "minute" }, { "type": "colRef", "col": "Ts" } ] }, "as": "DateTime" }
        ],
        "aggregates": [ /* open, high, low, close, volume */ ]
      }
    },
    "window": { "keep": "7d" }
  },
  "EquityTradeOhlc1H": {
    "spec": {
      "from": { "table": "EquityTrade" },
      "group": {
        "by": [
          { "expr": { "type": "colRef", "col": "Ticker" } },
          { "expr": { "type": "colRef", "col": "Source" } },
          { "expr": { "type": "call", "fn": "dateTrunc", "args": [ { "type": "literal", "value": "hour" }, { "type": "colRef", "col": "Ts" } ] }, "as": "DateTime" }
        ],
        "aggregates": [ /* … */ ]
      }
    },
    "window": { "keep": "35d" }
  },
  "EquityTradeOhlc1D": {
    "spec": {
      "from": { "table": "EquityTrade" },
      "group": {
        "by": [
          { "expr": { "type": "colRef", "col": "Ticker" } },
          { "expr": { "type": "colRef", "col": "Source" } },
          { "expr": { "type": "call", "fn": "dateTrunc", "args": [ { "type": "literal", "value": "day" }, { "type": "colRef", "col": "Ts" } ] }, "as": "DateTime" }
        ],
        "aggregates": [ /* … */ ]
      }
    }
  }
}
```

- **Minute candles, `7d`:** five days of reads plus a weekend's margin; day slices, the horizon advanced every three hours. A
  chart that reaches further back is still answered — computed from the trades for the range it asks for.
- **Hour candles, `35d`:** a month of reads plus margin; week slices, advanced every 21 hours.
- **Daily candles: no window.** They answer every range longer than a month, so their whole history is read; a history load
  still folds into them.

A history migration into `EquityTrade` then builds no minute or hour candle older than its window.

## 2.12 Scenario playbooks (minimum three)

### Scenario 1: First-run baseline MQ (latest-per-key)

When to use:
- You need fast "latest row per entity" reads.

Steps:
1. Create base table `orders`.
2. Create the query from a spec: a `pick` of one row per `customerId`, newest first (`POST …/materialized-queries` with the body of golden `mq-latest-per-key`, named `latest_per_key`; see [2.1.3](#defining-a-materialized-query)).
3. Insert base rows.
4. Query `latest_per_key` as a normal table.

Expected checks:
- MQ status transitions to `Ready`.
- Query result has one row per `customerId`.
- Reads come back without building aggregations at read time.

**Ties on the order column (**BL-588, 0.2.0**).** When two rows of one key have the same order value (a
coarse timestamp, a version), the row with the **lowest source primary key** wins — for a latest- and a first-per-key result
alike (a descending order does not reverse it), and the same on every path: incremental maintenance, a bulk load, `:refresh` and a rebuild after a restart. A
null part of the key sorts as the largest. An
update of the winning row that leaves its order value alone keeps it the winner. For this the result table **always
carries the source's primary-key columns**, even when the spec's `select` leaves them out (as a `topNPerGroup` result always
has). A source table with no primary key has no tie-break. A maintained `first` / `last` aggregate breaks its ties by the same key, in its own direction: `first` takes the row with the least key, `last` the row with the greatest ([2.7](#27-core-concepts-and-mental-model)).

### Scenario 2: Production-safe rollout with async lag control

When to use:
- Write-heavy workload where synchronous maintenance would increase commit latency.

Steps:
1. Create MQ with default `UpdateMode.Async`.
2. Monitor `SubscriptionQueueDepth` and `SubscriptionLagMs`.
3. If lag is unacceptable, evaluate switching selected queries to `Sync` mode.

Expected checks:
- Write path latency remains stable with async.
- Queue/lag counters stay within acceptable limits.
- Result table converges quickly after bursts.

### Scenario 3: Real-time subscriber on MQ result table

When to use:
- Dashboard/notification workload over precomputed result stream.

Steps:
1. Start `client.query(queryName).subscribe(...)` (.NET `client.GetTable(queryName).SubscribeAsync()`).
2. Confirm initial snapshot arrives.
3. Insert/update source-table rows.
4. Ensure maintainer updates are flushed (`FlushSubscriptionsAsync` in .NET integration path). It returns only once the updates it
   waited for are applied (or recorded stale); a cancelled token, or an engine that is closing, makes it throw instead of returning
   with an update still in flight (**MqConverge, next train**).

Expected checks:
- Subscriber receives snapshot then incremental changes.
- No need for separate MQ-specific subscription protocol.
- If MQ/result table is missing, subscriber gets normal table-not-found behavior.

## 2.12a Array columns in a materialized result (**BL-035, 0.9.0**) {#array-columns-in-a-materialized-result}

(**BL-035, 0.9.0**) A `latestPerKey` result carries [array columns](array-columns.md) as
**payload**: the newest row's curve, with the rate array whole. A `topNPerGroup` and a `filter` result carry them the same way. This
is the shape of "the latest curve per curve id" (the `LatestCurve` entry has the form of golden `mq-latest-per-key`, as a declaration):

```json
{
  "tables": {
    "RateCurves": {
      "columns": {
        "CurveId": { "type": "Int32", "primaryKey": 1 },
        "AsOf": { "type": "Timestamp", "primaryKey": 2 },
        "Tenors": { "type": "Int32[]", "nullable": true },
        "Rates": { "type": "Double[]", "nullable": true }
      },
      "clusterColumns": ["AsOf"]
    }
  },
  "materializedQueries": {
    "LatestCurve": {
      "spec": {
        "from": { "table": "RateCurves" },
        "group": {
          "by": [ { "expr": { "type": "colRef", "col": "CurveId" } } ],
          "pick": { "orderBy": [ { "expr": { "type": "colRef", "col": "AsOf" }, "descending": true } ], "n": 1 }
        }
      }
    }
  }
}
```

- **An array column is never a key.** A `group.by` item, a `pick`'s order, an aggregate's input or an operand of a Filter's `where`
  (inside a `conditional` or a `coalesce` too) on an array column is refused when the query is declared: at `schema apply` that entry is `Failed` with `ARRAY_COLUMN_UNSUPPORTED: column 'T.V' is Double[]; an
  array column cannot be a materialized query's group key …`, and `POST …/materialized-queries` answers `400`.
- **A `filter` result over a table without a primary key cannot carry an array column**, because such a result identifies its
  rows by every column. Give the table a key, or leave the array out of `select`.
- **The values survive** the build, incremental maintenance, a rebuild and a restart, bit for bit.
- **Reading it.** `POST …/query` with `from.table` set to the result reads it as a table, and its `types` name every column
  (`Int32[]`, `Double[]`, `Timestamp`, `Decimal(p,s)` …), as for any table. (**MemExact, next train**) The result's own route, whose body named them
  in a `columnTypes` object, is retired. A subscription to the result is an
  ordinary table subscription: its `snapshot` and `change` messages carry `column_types`, and a client treats a column not named
  there as a scalar. See [Array columns](array-columns.md#subscriptions-long-poll-and-materialized-queries).
- **Latency of "the curve changed" to "the subscriber has it"** — *measured on `d03-aouda-kb`, 2026-10-29, by `Ar2CurveLatencyTests`:
  six curves, one row per curve per second (100 measured ticks each), each row 6.9 KB of arrays, written by a named mutation and
  delivered to a C# SDK subscription on a `latestPerKey` result over WebSocket JSON; loopback, the server pinned to four cores,
  shipped defaults*: from sending the insert to the push, **p50 21.4 ms, p99 29.6 ms, maximum 51.5 ms** (the insert's own
  acknowledgement took a p50 of 9.1 ms of that). The first calls after a server start take up to about 0.45 s while connections
  and the JIT warm up.
- **A table with retention cannot feed a `latestPerKey`.** A `latestPerKey` (or `firstPerKey`, or `filter`) over a table that
  declares retention is refused when the query is created (BL-1060, a limit that is not specific to arrays):

  ```text
  Materialized query 'Latest' reads 'Tick', which declares retention (keep 30d) on 'Time': a query over it keeps its history
  below the source's horizon, rebuilds included, which needs its groups split by that time … (ADR 0063 D-10).
  ```

  So "keep 30 days of curves **and** a latest-curve view over the same table" cannot be declared today. Choose one: the view over
  a table without retention, or retention on the table and no view. Retention on its own works for a table with array columns,
  and drops whole segments as for any table.

## 2.13 Operations and observability

Monitor first:

- Lifecycle and pattern activity:
  - `MaterializedQueriesCreated`, `MaterializedQueriesDropped`, `MaterializedQueriesActive`
  - `LatestPerKeyQueries`, `AggregateQueries`, `FilterQueries`
- Incremental pipeline health:
  - `SubscriptionUpdatesEnqueued`, `SubscriptionUpdatesProcessed`, `SubscriptionDroppedUpdates`, `SubscriptionUpdateErrors`
  - `SubscriptionQueueDepth`, `SubscriptionLagMs`
- Routing outcomes:
  - `MaterializedQueryRoutes`, `MaterializedQueryRouteMisses`
- A windowed query's reach — `window` and `horizon` on the status route (**Horizon, 0.5.0**); `stats.windowCompletionRows`
  on a read says what its part below the horizon read from the source. See [2.11e](#window-status).
- Per-query cost — `amplification` on the status route, not a counter. `writeAmplification` and
  `readAmplification`, plus the totals behind them. See [2.11d](#amplification).
- Why a query rebuilds, and whether it loops — `rebuilds`, `lastRebuild` and `rebuildProgress` on the status route; the
  `materializedQueries` health component is `degraded` while a query has three whole rebuilds in thirty minutes that the engine started
  on its own, not a `create` or a client's `:refresh` (**MqConverge, next train**). See [2.11b](#rebuild-loop).
- What its applies' memory did — `applies` on the status route (waits for a memory grant, the overdraw past its reads' share of it), and the database's
  maintenance counters in `/health/detailed`'s `materializedQueries` details, `maintenance` (**MqConverge, next train**).
- **The log category `Aouda.MaterializedQueries`** (**MqConverge, next train**) — one line per transition of a query, held at
  `Information` by the shipped defaults (beside startup and the `:commit` line; every other category is at `Warning`):
  `HoleRecorded` (its cause and scope), `RebuildStarted` (its cause) and `RebuildPublished`, `RebuildRestartedFromRowZero` (why the
  build's resume point did not hold — the segment that changed or moved, the segment folded in key order that another now reaches into,
  a write buffer that was not probed, a resume point of another version — one line for each query counted in `restartsFromRowZero`),
  `ApplyWaited` (an apply's memory grant waited more than one sampling tick), `RequeueWaiting` (a rebuild refused memory, waiting on
  its pool), `RepairStarted` (the groups or partitions a repair reads, and its holes' causes) and one of its four ends —
  `RepairPublished`, `RepairGaveBack` (its grant given back to an apply waiting for room, asked again once that apply's wait has
  ended; or to the log, which refused its publish, asked again once the log is below its line; or because the groups it read needed more
  memory than its grant could grow to, asked again for that much; or because the scan it shared passed a repair's bound, asked again on a
  scan of its own), `RepairDeferred` (a load owns
  the query; asked again after the load) or `RepairAbandoned` (why it did not publish; healed by a whole rebuild), so a repair's start
  is never its last line (**MqConverge, next train**; the three ends that do not publish wrote nothing before) — and at `Warning` `RebuildLoop` (three whole rebuilds in thirty minutes that the engine started on its own) and `GaveUp` (a rebuild refused for good, a
  requeue abandoned, or a heal that stopped after three of its rounds failed in a row, for each query it left stale — **MqConverge, next train**; before, those queries were dropped with no line). Each names the database, the query and its fields as a message template; a cause, a hole's or a rebuild's, is
  spelled as the status spells causes: `failedApply`, `lostResult`, `skipLoad`. At most one line per query and kind every 10 seconds,
  except that a repair's end goes with its start: it is written whenever its `RepairStarted` was, and held back with it, so a written
  start always has its end (until the engine closes: a repair the close cuts short writes no end). The next line of a kind says how
  many it held back. Before, these were trace lines under `Aouda.EngineTrace`, held at `Warning`
  by the defaults: a query rebuilding in a loop wrote nothing. An embedded engine with no logger narrates them through `Trace`.
- What the results are holding in RAM — `pinnedHotBytes` on `GET /api/server/memory` is the
  per-database total of declared residency pins, including any result table you declared `HotOnly`.
  See [2.3.1](#where-a-materialized-querys-result-lives).

<a id="recovery-restart"></a>Recovery/restart expectations (**ColumnarMerge S08, 0.2.0**):

- Definitions are persisted and restored through catalog/store.
- Result tables are normal catalog tables and survive restart. Their changes are logged as one batch per
  apply, and **those log records are for replicas**: a replica applies them and does not recompute. No longer
  true: a replica skips them and maintains its results itself, from the rows it replicates (see **Replicas** under the windowed
  results).
- On the primary, a result is restored from its **checkpoint** — its content at a known position in the log,
  taken every 15 seconds while the query is current and at every clean shutdown — and the source's appends
  since then are folded in from the log. Recovery work is therefore proportional to what was written since the
  last checkpoint, not to the size of the source. (Measured: 200,000 rows since the checkpoint over a
  400,000-row source, four queries — 5.7 s to open against 8.0 s rebuilding them.)
- A query is **rebuilt from its source** instead when that cannot be exact: it has no checkpoint
  yet (created, or rebuilt, less than one checkpoint ago), it was behind when the server stopped, the source took
  a delete, a replacing upsert, a truncate, a bulk load or a schema change since the checkpoint, or the result's own
  stored rows changed since it (a compaction, or a stored row replaced since; (**WorkloadCore S11, 0.3.0**) a flush
  alone no longer counts — the checkpoint is retaken when the result's segments move). A query over another query's result
  is rebuilt from that result whenever its upstream took writes after the checkpoint. A database without a log restores
  results only after a clean shutdown. A `filter` over a table without a primary key
  is restored from its checkpoint only when its source took no write since it; otherwise it is rebuilt (its rows have no key, so
  they cannot be rewritten idempotently on a replica) (**ColumnarMerge S08, 0.2.0**).
- (**WorkloadCore S11, 0.3.0**) **Opening a database never rebuilds a query.** Before, the open rebuilt every query it
  could not restore, one after another, before the database came up — so a restart took as long as scanning every
  source once per query. Now the open restores what it can and returns; the others come back **behind and `Building`**
  (`state: "Building"`, `current: false`, not routed; any read of it — by name, by `/query`, as a join's source, with a consistency
  token or without — answers `MQ_NOT_READY` while it is `Building` or in `Error`) and are rebuilt **after** the open, one source table at a time (one scan per source for all its
  queries), each once memory for it is free. Watch `state` and `current` on the status endpoint; a client that needs the
  result waits for `current` (or passes a consistency token and retries `MQ_NOT_READY`).
- (**WorkloadCore S11, 0.3.0**) **A query that owes a bulk load restores from its checkpoint** (the load's pending job
  says which rows it lacks) and the table's pass brings the load in after the open — instead of a rebuild.
- (**WorkloadCore S11, 0.3.0**) **A rebuild of aggregate, latest-per-key and first-per-key queries resumes where it
  stopped.** It reads its source in chunks of about 2 million rows and records, after each, which source segments its
  partial state already holds. A rebuild interrupted by a crash, a shutdown or a memory refusal continues from its last
  chunk — provided none of those segments changed (a compaction that merged them, or a delete in them, starts it over). A
  group that includes a top-N query, or a filter without a predicate, rebuilds from the start; a filter with a predicate rebuilds on a
  scan of its own, from the start, and the rest of its group resumes.
- (**BL-927, 0.3.0**) **A rebuild no longer loses source rows to a cold coalesce running under it.** A rebuild reads one
  pinned view of its source; segments a coalesce merges meanwhile keep their files until the rebuild's read ends. Before, when
  memory pressure had released the table's catalog shard and it was loaded again, those files could be deleted under the
  rebuild, which then published short and reported current. A read that finds a segment of its view with rows but no pages
  now fails instead of returning nothing.
- The log is kept from the oldest checkpoint forward (a system WAL slot, `mq-checkpoints`), so a checkpoint's
  log is never pruned under it. (**BL-787, 0.3.0**) Only checkpoints that still exist and can be folded forward
  hold it. A query that goes stale, rebuilds or errors has its checkpoint dropped, and from the next round
  (15 seconds) it holds no log. A checkpoint that falls more than `T28` behind the log head is dropped too, so that
  query is rebuilt at the next startup instead. That is the bound every other WAL slot has. Before, a stale query's
  old position kept the whole log until the query was dropped, and could fill the WAL to its cap so that every
  bulk-load commit was refused.
- A database created before this release has no checkpoints, so it rebuilds its results once, at the first open.

Suggested tuning sequence:
1. Start with default async mode and observe lag/queue metrics.
2. Tune queue depth/batch size only if lag remains sustained.
3. Use `Sync` mode selectively for strict freshness paths.

| Question | Practical answer |
|---|---|
| How to confirm routing is helping? | Watch `MaterializedQueryRoutes` rising with stable miss rate |
| How to detect update backlog? | `SubscriptionQueueDepth` and `SubscriptionLagMs` rising together |
| How to hide MQ internals from app table listings? | Keep `includeSystemTables=false` (default) on list-tables calls |

## 2.14 Troubleshooting by symptom

| Symptom | Likely cause | What to do |
|---|---|---|
| Query against MQ name returns table not found | MQ not created, not ready, or dropped; same error shape as missing table | Verify MQ status in .NET host and table presence in catalog |
| A filter MQ over a `Timestamp` or `Date` column is empty (up to 0.17.1) | Its value was written as ISO-8601 text (`"2026-01-01T00:02:00Z"`, `"2026-01-01"`), which a filter compared with the stored ticks or days as values of another type and never matched — built, maintained and rebuilt alike, with no error | A filter's literal is typed by its column, as in a read: ISO-8601 text (an instant with any offset for a `Timestamp`, `yyyy-MM-dd` for a `Date`). A number against such a column — ticks, or days since 1970-01-01 — is `400 QUERY_EXPR_TYPE` at the comparison. A result built by an earlier version still lacks the rows it missed: refresh it once (`POST …/materialized-queries/{name}:refresh`) |
| A filter MQ does not answer a read whose constant looks the same | A filter result answers a read only when the read's constant **is** the filter's, as a value of the column's type: a `Double` as doubles (`0.3` is not `0.30000000000000004`, `0` is not `1e-40`), an integer, `Timestamp` or `Date` as exact 64-bit integers (a filter written `1e18` is not an integer and does not route), a `Bool`, a `String` (by `eq`) or a `Guid` by value; any other column type does not route | Write the filter's constant as the reads write it. Up to 0.17.1 the two were compared as decimals: a result `d eq 0` answered `d eq 1e-40` with no row, `d lt 0.3` answered `d lt 0.30000000000000004` without a row, and `d gt 1e29` answered `500` |
| Base query does not auto-route | No compatible MQ, MQ not ready, or predicate/shape mismatch ([the rules](#routing-a-read-to-a-maintained-result): one source, no `joins`, no row rule on the caller, a source without retention, not a windowed or a top-N result) — or (**ColumnarRead S18, 0.3.0**) the MQ is stale, has updates queued, or has not yet incorporated the newest writes (under a continuous write load it often has not), or the database has no WAL | Use `ExplainRoutingAsync` and inspect the router's conditions; `stats.routedTo` says when a read was routed. A read that goes to the table returns the same answer |
| MQ result update lag spikes | Async queue pressure or maintainer exceptions | Check queue/lag/error counters and consider `Sync` for critical flows |
| Duplicate rows after compaction/flush on MQ result table | Known unresolved engine bug from P11 R8 | Track/fix through P11 handoff; do not relax correctness assertions |
| A create is refused `400 QUERY_SHAPE_NOT_MAINTAINABLE` | The spec is none of the shapes a result maintains (a `joins`, `having`, `distinct`, `orderBy`, `limit`, `params`, an aggregate with no `group.by`, a pick ordered by two columns, …); the error's `path` names the stage, `/spec/<stage>` | Write the query as one of the five shapes ([2.1.3](#defining-a-materialized-query)); read the result with the `orderBy` and the page you want |
| A create is refused `400 QUERY_FORM_RETIRED` naming `sourceTable`, `type`, `config`, `configJson` or `version` | The body is the earlier shape (a type and a config) | Send `{name, spec, window?, currency?}`; the server derives the type |
| Subscription loops or floods unexpectedly | Incorrect result-table re-routing would cause loops, but guard prevents this | Confirm `_catalog.Exists(tableName)` guard remains intact and unmodified |
| Hot tier is fuller than your declared tables account for | A result table is an ordinary table in the same tier, and an `aggregate` / `latestPerKey` result grows with the source's cardinality | Declare `storage.storageTemperature` — `ColdPreferred` for historical results, `Auto` + a row cap for recent-hot. [2.3.1](#where-a-materialized-querys-result-lives) |
| Writes on an unrelated table are refused with a retryable `503` while that database's own share had room | Pinned result tables shrank the elastic hot tier; the process was full, your database was not the one holding it | Read `processHotCeilingBytes` / `processHotResidentBytes` / `pinnedHotBytes`, then un-pin the results that do not need pinning. [Sizing](sizing.md#mq-result-residency) |
| A `memoryRowCap` on a result table does nothing | Caps are enforced on `Auto` tables only — on a `HotOnly` or `ColdPreferred` result they validate, persist and are ignored by the sweep | Set the temperature to `Auto` if you want a cap to bind. [2.3.1](#where-a-materialized-querys-result-lives) |
| A result's `storageTemperature` reverted after a schema change | Changing a definition at the same name is a **destructive replace** — drop then create | Re-apply the table policy, or declare the temperature in `storage` where the schema carries it |
| `writeAmplification` well above `1.0` on an `aggregate` | Bucket too fine for the arrival rate, or a rebuild firing repeatedly | Coarsen the bucket, or check `rebuildSourceRowsScanned` for a rebuild loop. [2.11d](#amplification) |

## 2.15 Verification ledger

Last verification date (UTC): `2026-03-31`.

| Verification scope | Command | Result | Date (UTC) | Notes |
|---|---|---|---|---|
| Engine API MQ feature suites | `dotnet test tests/Aouda.Engine.Api.Tests --no-build --filter "FullyQualifiedName~MaterializedQueryApiTests|FullyQualifiedName~LatestPerKeyApiTests|FullyQualifiedName~AggregateApiTests|FullyQualifiedName~FilterApiTests|FullyQualifiedName~MaterializedQueryAutoRoutingTests|FullyQualifiedName~IncrementalUpdateSubscriptionTests" --verbosity minimal` | Pass (`99/99`) | 2026-03-31 | Covers create/build/update/routing flows |
| Storage-layer MQ tests | `dotnet test tests/Aouda.Engine.Storage.Tests --no-build --filter "FullyQualifiedName~Materialized" --verbosity minimal` | Pass (`267/267`) | 2026-03-31 | Covers maintainers/catalog/store/subscription manager internals |
| Query matcher/routing logic | `dotnet test tests/Aouda.Engine.Query.Tests --no-build --filter "FullyQualifiedName~MaterializedQueryMatcherTests" --verbosity minimal` | Pass (`21/21`) | 2026-03-31 | Confirms matcher contract and routing eligibility logic |
| .NET client streaming MQ subscription tests | `dotnet test tests/Aouda.Client.Tests --no-build --filter "FullyQualifiedName~MaterializedQuerySubscriptionApiTests" --verbosity minimal` | Pass (`2/2`) | 2026-03-31 | Confirms standard table subscription path for MQ result names |
| TypeScript streaming subscription tests | `npm test -- tests/streaming/subscription.test.ts` (in `../aouda-client-ts`) | Pass (`5/5`) | 2026-03-31 | Confirms TS subscribe flow behavior and message handling |
| Known unresolved correctness issue | `tests/Aouda.Engine.Api.Materialized.Tests/MaterializedQueryFlushIntegrationTests.cs` (tracked via P11 report) | Fail (known bug) | 2026-03-31 | Duplicate-row bug after flush; engine fix pending |

## 2.16 Test coverage matrix

| Capability | Test files / suites | Current status | Coverage strength | Notes |
|---|---|---|---|---|
| Core lifecycle (create/drop/status/list) | `MaterializedQueryApiTests.cs`, `CompactionIntegrationTests.cs` | Pass | Strong | Includes restart/drop and status behavior |
| Latest-per-key pattern | `LatestPerKeyApiTests.cs`, `LatestPerKeyMaintainerTests.cs` | Pass | Strong | Includes incremental behavior and rebuild-related checks |
| Aggregate pattern | `AggregateApiTests.cs`, `AggregateMaintainerTests.cs` | Pass | Medium/Strong | Strong on core behavior; BL-019 signals deeper grouping edge cases |
| Filter pattern | `FilterApiTests.cs`, `FilterMaintainerTests.cs` | Pass | Strong | Includes insert/update/delete maintenance paths |
| Subscription manager queue/routing | `IncrementalUpdateSubscriptionTests.cs`, `MaterializedQuerySubscriptionManager*.cs`, `MaterializedQueryUpdateQueueTests.cs` | Pass | Strong | Includes sync/async routing and queue mechanics |
| Auto-routing and matcher | `MaterializedQueryAutoRoutingTests.cs`, `MaterializedQueryMatcherTests.cs` | Pass | Strong | Includes route/miss conditions and bypass behavior |
| Streaming subscription to MQ result | `MaterializedQuerySubscriptionApiTests.cs`, `../aouda-client-ts/tests/streaming/subscription.test.ts` | Pass | Medium | Good protocol-path coverage; TS tests are transport-level, not full server E2E |
| Flush correctness (no duplicates) | `MaterializedQueryFlushIntegrationTests.cs` | Fail (known bug) | Weak (currently red) | P11 handoff explicitly tracks unresolved engine issue |

## 2.17 Testing gaps and proposed tests

| Gap | Why it matters | Proposed test | Priority |
|---|---|---|---|
| No passing guardrail test for "no duplicate rows after flush" | Correctness regression risk on production read paths | Keep strict `MaterializedQueryFlushIntegrationTests` assertions and fix engine path | High |
| No HTTP API contract tests for MQ lifecycle endpoints | Management API gap remains opaque | Add server contract tests when endpoints are implemented | Medium |
| Limited long-run stress tests for async queue saturation | Backpressure behavior can regress under bursty writes | Add deterministic load test asserting queue/lag/drop/error counters | Medium |

## 2.18 Known gaps and undone work

- BL-019 (open):
  - MQ result-table query path can return duplicate rows after flush/compaction in specific scenarios.
  - User impact: strict correctness expectations for some flush-integration scenarios are not yet met.
- BL-010 (open):
  - JOIN-based materialized queries are not supported: a spec with `joins` is refused `QUERY_SHAPE_NOT_MAINTAINABLE` at `/spec/joins`.
  - User impact: multi-table precomputation requires manual denormalized source table or other workarounds.
- BL-053 (open):
  - No distinct error code for MQ-not-ready subscriptions (`TABLE_NOT_FOUND` is used).
  - User impact: clients cannot distinguish "table missing" vs "MQ exists but not ready" from error code alone.
- Windows and retention (**Horizon, 0.5.0**):
  - A windowed result is not routed to at all (before, a question that stayed inside its window was); a routed union across the horizon is not built.
  - Known limitation (BL-1060): only a query that splits its groups by the retention column may read a table with retention.
  - Known limitation (BL-1061): a read of a table with retention is not routed to a materialized result.
  - Known limitation (BL-1063): a rebuild over a table with retention recomputes only the groups at or after its cut and carries
    every group below it, the straddling one included, as the old result held it, so a change to a carried group that only a rebuild
    picks up (a deleted minimum or maximum, a bulk load folded by the rebuild, a `TRUNCATE`) is not reflected. See [2.11e](#queries-over-a-table-with-retention).
- P31 deferred items:
  - Incremental MQ rebuild (segment-scoped): P31 implements full rebuild only; incremental approach is backlogged.
  - Cross-MQ dependency ordering: rebuilding an MQ whose source is another MQ result table is not handled.
  - WebSocket/SSE rebuild progress stream: callers currently poll `BulkLoadJobHandle.MqRebuildStatus` or HTTP status endpoint.
  - `REFRESH CONCURRENTLY` (swap without any stale-read window): post-v1 optimization, not yet scheduled.

## 2.19 References

- ADRs:
  - `docs/decisions/0015-materialized-queries.md`
  - `docs/decisions/0020-real-time-streaming.md`
  - `docs/decisions/0036-bulk-load-mq-refresh.md` (P31 shadow-build rebuild)
- Tasks/reports:
  - `docs/tasks/P4/P4-EpicH-MaterializedQueries-Tasks.md`
  - `docs/tasks/P4/P4-EpicH-Task1-MaterializedQueryInfrastructure-Report.md`
  - `docs/tasks/P4/P4-EpicH-Task2-LatestPerKeyPattern-Report.md`
  - `docs/tasks/P4/P4-EpicH-Task4-FilterPattern-Report.md`
  - `docs/tasks/P4/P4-EpicH-Task5-IncrementalUpdateSubscription-Report.md`
  - `docs/tasks/P4/P4-EpicH-Refactoring-Completion.md`
  - `docs/tasks/P4/P4-EpicH-BL020-QueryPlannerAutoRouting-Report.md`
  - `docs/tasks/P4/P4-EpicH-BL021-UnifiedTableNamespace-Report.md`
  - `docs/tasks/P4/P4-EpicH-R10.4-QueryUnflushedHraTableData-Report.md`
  - `docs/tasks/P10/P10-S10-MaterializedQuerySubscriptions.md`
  - `docs/tasks/P11/P11-Fix-R8-MaterializedQueryFlushIntegrationTests-Report.md`
  - `docs/tasks/P28/MarketData-Gaps-S2-MQ-OHLC-Candles.md` (P28 FIRST/LAST + derived group-by)
  - `docs/tasks/P28-COMPLETION.md`
  - `docs/tasks/P31/BulkLoad-MQ-Refresh-S1-Engine-Core.md`
  - `docs/tasks/P31/BulkLoad-MQ-Refresh-S2-HTTP-Clients-Docs.md`
  - `docs/tasks/P31-COMPLETION.md`
- Backlog:
  - `docs/BACKLOG.md` (BL-019, BL-009, BL-010, BL-053, BL-003)
- Code paths:
  - `src/Aouda.Engine.Api/AoudaEngine.cs`
  - `src/Aouda.Engine.Api/AoudaEngine.MaterializedQuery.cs` (P31 refresh)
  - `src/Aouda.Engine.Api/AoudaEngine.BulkLoad.cs` (P31 auto-trigger)
  - `src/Aouda.Engine.Api/BulkLoadJobHandle.cs` (P31 `MqRebuildStatus`)
  - `src/Aouda.Engine.Api/Query/Plan/QueryPlanRunner.Routing.cs`
  - `src/Aouda.Engine.Query/MaterializedQueryRouter.cs`
  - `src/Aouda.Engine.Storage/Materialized/MaterializedQuerySpecs.cs` (the spec → the kind and the maintainer's configuration)
  - `src/Aouda.Engine.Storage/Materialized/MaterializedQueryDefinition.cs`
  - `src/Aouda.Engine.Storage/Materialized/MaterializedQueryStatus.cs`
  - `src/Aouda.Engine.Storage/Materialized/MaterializedQueryCatalog.cs`
  - `src/Aouda.Engine.Storage/Materialized/MaterializedQuerySubscriptionManager.cs`
  - `src/Aouda.Engine.Storage/Materialized/MaterializedResultTableManager.cs`
  - `src/Aouda.Engine.Storage/Materialized/AggregateMaintainer.cs` (P28 FIRST/LAST, time-bucket)
  - `src/Aouda.Engine.Replication/Replay/BulkLoadReplicaCoordinator.cs` (P31 replica hook)
  - `src/Aouda.Server/Controllers/TablesController.cs`
  - `src/Aouda.Server/Controllers/MaterializedQueriesController.cs` (P31 refresh endpoint)
  - `src/Aouda.Client/MaterializedQueriesApi.cs` (P31 C# client refresh)
  - `src/Aouda.Cli/Commands/MqCommand.cs` (P31 CLI)
  - `src/Aouda.Engine.Diagnostics/Perf.cs`
  - `../aouda-client-ts/src/query-builder.ts`
  - `../aouda-client-ts/src/streaming/subscription.ts`
  - `../aouda-client-ts/src/tables.ts`
  - `../aouda-client-ts/src/materialized.ts` (P31 TS refresh)
- Tests:
  - `tests/Aouda.Engine.Api.Materialized.Tests/MaterializedQueryApiTests.cs`
  - `tests/Aouda.Engine.Api.Read.Tests/LatestPerKeyApiTests.cs`
  - `tests/Aouda.Engine.Api.Read.Tests/AggregateApiTests.cs`
  - `tests/Aouda.Engine.Api.Read.Tests/FilterApiTests.cs`
  - `tests/Aouda.Engine.Api.Materialized.Tests/MaterializedQueryAutoRoutingTests.cs`
  - `tests/Aouda.Engine.Api.Tests/IncrementalUpdateSubscriptionTests.cs`
  - `tests/Aouda.Engine.Api.Materialized.Tests/MaterializedQueryFlushIntegrationTests.cs`
  - `tests/Aouda.Engine.Api.Tests/BulkLoad/BulkLoadMqRefreshTests.cs` (P31 — 12 tests)
  - `tests/Aouda.Engine.Replication.Tests/BulkLoadReplicaCoordinatorMqTests.cs` (P31 — 6 tests)
  - `tests/Aouda.Engine.Storage.Tests/Materialized/`
  - `tests/Aouda.Engine.Query.Tests/MaterializedQueryMatcherTests.cs`
  - `tests/Aouda.Client.Tests/Streaming/MaterializedQuerySubscriptionApiTests.cs`
  - `../aouda-client-ts/tests/streaming/subscription.test.ts`
  - `../aouda-client-ts/tests/materialized.test.ts` (P31 — 27 tests)

## 2.20 What is missing from this document? (meta completeness)

_Updated 2026-06-23 after P28 + P31 completion._

- This document does not include a serialized spec for every pattern permutation; it documents the callable surfaces and behavior boundaries. See [2.1.3](#defining-a-materialized-query) for the five kinds and the `C# example (OHLC candle aggregate MQ)` in §2.11 for an aggregate with a time bucket.
- ~~This document does not claim HTTP/TypeScript lifecycle APIs for MQ management because those surfaces are not shipped.~~ — ✅ **Resolved (P16 Epic H, task H.3)**: TypeScript client now provides `client.materializedQueries.list()`, `.create(spec)`, `.drop(name)`, `.status(name)`, `.query(name, queryOptions)`. Full reference: `docs/dev/Functionality-TypeScript-Client.md` §13. Server-side routes for materialized query endpoints implemented as part of P16 SH2.
- ~~Studio has no materialized query UI~~ — ✅ **Resolved (P16 Epic D, task D.16)**: Studio materialized queries browser lists queries with freshness status, allows querying results and dropping queries. See `docs/dev/Functionality-Studio.md` §11.
- This document intentionally keeps the P11 duplicate-row bug visible as unresolved; once fixed, `2.4`, `2.15`, `2.16`, and `2.18` must be updated together.
- ~~No MQ refresh surface (engine, HTTP, C# client, TypeScript, CLI)~~ — ✅ **Resolved (P31)**: `RefreshMaterializedQueryAsync`, `POST .../materialized-queries/{name}:refresh`, `client.MaterializedQueries.RefreshAsync`, `client.materializedQueries.refresh()`, `aouda mq refresh` all shipped. See §2.11 and §2.8.1 Walk-through E.
- ~~No OHLC/candle aggregate support~~ — ✅ **Resolved (P28)**: `first` / `last` aggregates with an order, derived time-bucket group-by (`dateTrunc`). See §2.11 and §2.7.
- The `2.16 Test coverage matrix` does not yet include P28 and P31 test entries; this is a gap for a future documentation pass.
