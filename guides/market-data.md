---
title: "Market Data and Stock Quotes"
nav_order: 21
parent: "Guides"
---

# Market Data and Stock Quotes

Document status: Approved baseline  
Primary owner: Aouda maintainers  
Last updated: 2026-12-08

This guide walks through a complete financial market-data workload on Aouda: quote ticks, OHLC candles, a paged screener, and real-time ranking — all from a **browser-tier caller** on the data-plane listener, holding no key. Every recipe in §§2–8 is executable against the published conformance fixture.

**Related guides:**

- [Named queries](named-queries.md) — `ifParam`, `orderByChoices`, subscribe by name
- [Browser-tier read limits](browser-tier-read-limits.md) — partition-filter rule, what you can and cannot do
- [Materialized Queries](materialized.md) — MQ lifecycle, `latestPerKey`, `aggregate`, computed outputs
- [Partitioning and Multi-tenancy](partitioning.md) — partition filters, cross-partition opt-in
- [Insert-time transforms](insert-transforms.md) — replace a quote ingest worker with `route` / derived columns
- [Division of responsibility](division-of-responsibility.md) — what stays in a workflow service

**Conformance fixture:** `examples/p40-browser-tier/` in this repo — `aouda.schema.json`, `seed.json`, `expected.json`. Run the fixture against a live engine with `POST .../schema/apply` (see §3). CI exercises it in `P40BrowserTierConformanceTests`.

---

## 1. Audience and scope

**Browser-tier caller** (this guide's primary audience): a web app or mobile client with no key on the data-plane — `anonymous`, or a signed-in user's session (a subscription needs the session). You can:

- Execute named queries (by name) and read columnar results.
- Subscribe to named queries over WebSocket for real-time updates.
- Run only the named queries that `anonymous`, or the user's statements, `execute`.

You cannot (data-plane restrictions):

- Call `POST .../query` ad-hoc — 404 on the data-plane.
- Create tables, MQs, or named queries via HTTP.
- Use `crossPartitionAccess` — the data-plane listener ignores it from a caller. A named-query call accepts it only on the admin listener; a definition may carry `from.crossPartitionAccess: true` as its author's standing waiver, which is reviewed at apply. (**BL-1227, 0.9.0**; **Query-3, next train**)
- Select internal MQ accumulator columns (`_max_bid`, `_first_open_val`, …) — the `as` names of a materialized query's `group` and `select` are the public surface.

**Admin / operator** paths (ingest servers, Studio, workflow services) are covered in the [Admin appendix](#admin-appendix) at the end of this guide.

---

## 2. One schema file

All tables, materialized queries, and named queries for the market-data fixture live in one declarative file. Apply it once; the engine maintains all MQs automatically.

```json
{
  "$schema": "https://aouda.io/schema/v1.json",
  "database": "finance",
  "tables": {
    "quotes": {
      "columns": {
        "id":     { "type": "Int64",      "primaryKey": 1 },
        "ticker": { "type": "String" },
        "source": { "type": "String" },
        "time":   { "type": "Timestamp" },
        "bid":    { "type": "Decimal", "precision": 18, "scale": 2, "nullable": true },
        "ask":    { "type": "Decimal", "precision": 18, "scale": 2, "nullable": true }
      },
      "partitionKey":   [{ "column": "ticker" }, { "column": "source" }],
      "clusterColumns": ["time"]
    },
    "trades": {
      "columns": {
        "id":     { "type": "Int64",   "primaryKey": 1 },
        "ticker": { "type": "String" },
        "source": { "type": "String" },
        "time":   { "type": "Timestamp" },
        "price":  { "type": "Double" },
        "size":   { "type": "Int64" }
      },
      "partitionKey":   [{ "column": "ticker" }, { "column": "source" }],
      "clusterColumns": ["time"]
    },
    "listings": {
      "columns": {
        "ticker":   { "type": "String", "primaryKey": 1 },
        "currency": { "type": "String" },
        "sector":   { "type": "String" },
        "country":  { "type": "String" },
        "mcap":     { "type": "Int64" }
      }
    }
  },
  "materializedQueries": {
    "latest_quote": {
      "spec": {
        "from": { "table": "quotes" },
        "group": {
          "by": [ { "expr": { "type": "colRef", "col": "ticker" } }, { "expr": { "type": "colRef", "col": "source" } } ],
          "pick": { "orderBy": [ { "expr": { "type": "colRef", "col": "time" }, "descending": true } ], "n": 1 }
        },
        "select": [
          { "expr": { "type": "colRef", "col": "ticker" } }, { "expr": { "type": "colRef", "col": "source" } },
          { "expr": { "type": "colRef", "col": "bid" } },    { "expr": { "type": "colRef", "col": "ask" } },
          { "expr": { "type": "colRef", "col": "time" } }
        ]
      },
      "updateMode": "sync",
      "storage":    { "storageTemperature": "HotOnly" }
    },
    "candles_bid_1h": {
      "spec": {
        "from": { "table": "quotes" },
        "group": {
          "by": [
            { "expr": { "type": "colRef", "col": "ticker" } },
            { "expr": { "type": "call", "fn": "dateTrunc", "args": [ { "type": "literal", "value": "hour" }, { "type": "colRef", "col": "time" } ] }, "as": "time" }
          ],
          "aggregates": [
            { "fn": "max",   "arg": { "type": "colRef", "col": "bid" }, "as": "high" },
            { "fn": "min",   "arg": { "type": "colRef", "col": "bid" }, "as": "low" },
            { "fn": "first", "arg": { "type": "colRef", "col": "bid" }, "as": "open",  "orderBy": [ { "expr": { "type": "colRef", "col": "time" } } ] },
            { "fn": "last",  "arg": { "type": "colRef", "col": "bid" }, "as": "close", "orderBy": [ { "expr": { "type": "colRef", "col": "time" } } ] }
          ]
        }
      },
      "updateMode": "sync",
      "storage":    { "storageTemperature": "ColdPreferred" }
    },
    "bars_with_change": {
      "spec": {
        "from": { "table": "trades" },
        "group": {
          "by": [ { "expr": { "type": "colRef", "col": "ticker" } } ],
          "aggregates": [
            { "fn": "first", "arg": { "type": "colRef", "col": "price" }, "as": "open",  "orderBy": [ { "expr": { "type": "colRef", "col": "time" } } ] },
            { "fn": "last",  "arg": { "type": "colRef", "col": "price" }, "as": "close", "orderBy": [ { "expr": { "type": "colRef", "col": "time" } } ] }
          ]
        },
        "select": [
          { "expr": { "type": "colRef", "col": "ticker" } },
          { "expr": { "type": "colRef", "col": "open" } },
          { "expr": { "type": "colRef", "col": "close" } },
          { "expr": { "type": "call", "fn": "cast", "args": [
              { "type": "arithmetic", "op": "/",
                "left":  { "type": "arithmetic", "op": "-", "left": { "type": "colRef", "col": "close" }, "right": { "type": "colRef", "col": "open" } },
                "right": { "type": "colRef", "col": "open" } },
              { "type": "literal", "value": "Double" } ] },
            "as": "changePct" }
        ]
      },
      "updateMode": "sync",
      "storage":    { "storageTemperature": "HotOnly" }
    }
  },
  "namedQueries": {
    "quotes.watchlist": {
      "spec": {
        "from": { "table": "quotes" },
        "where": { "type": "call", "fn": "and", "args": [
          { "type": "call", "fn": "in", "args": [ { "type": "colRef", "col": "ticker" }, { "type": "param", "name": "tickers" } ] },
          { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "source" }, { "type": "param", "name": "source" } ] }
        ] },
        "select": [
          { "expr": { "type": "colRef", "col": "ticker" } }, { "expr": { "type": "colRef", "col": "source" } },
          { "expr": { "type": "colRef", "col": "time" } },   { "expr": { "type": "colRef", "col": "bid" } },
          { "expr": { "type": "colRef", "col": "ask" } }
        ],
        "orderBy": [ { "expr": { "type": "colRef", "col": "time" }, "descending": true } ],
        "limit": 100
      },
      "count": true,
      "params": {
        "tickers": { "required": true, "maxItems": 64 },
        "source":  { "required": true, "maxLength": 32 }
      }
    },
    "quotes.lastPrice": {
      "spec": {
        "from": { "table": "latest_quote" },
        "where": { "type": "call", "fn": "and", "args": [
          { "type": "call", "fn": "in", "args": [ { "type": "colRef", "col": "ticker" }, { "type": "param", "name": "tickers" } ] },
          { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "source" }, { "type": "param", "name": "source" } ] }
        ] },
        "select": [
          { "expr": { "type": "colRef", "col": "ticker" } }, { "expr": { "type": "colRef", "col": "source" } },
          { "expr": { "type": "colRef", "col": "bid" } },    { "expr": { "type": "colRef", "col": "ask" } },
          { "expr": { "type": "colRef", "col": "time" } }
        ],
        "limit": 32
      },
      "params": {
        "tickers": { "required": true, "maxItems": 64 },
        "source":  { "required": true, "maxLength": 32 }
      }
    },
    "candles.byTicker": {
      "spec": {
        "from": { "table": "candles_bid_1h" },
        "where": { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "ticker" }, { "type": "param", "name": "ticker" } ] },
        "select": [
          { "expr": { "type": "colRef", "col": "ticker" } }, { "expr": { "type": "colRef", "col": "time" } },
          { "expr": { "type": "colRef", "col": "open" } },   { "expr": { "type": "colRef", "col": "high" } },
          { "expr": { "type": "colRef", "col": "low" } },    { "expr": { "type": "colRef", "col": "close" } }
        ],
        "orderBy": [ { "expr": { "type": "colRef", "col": "time" }, "descending": false } ],
        "limit": 500
      },
      "params": {
        "ticker": { "required": true, "maxLength": 16 }
      }
    },
    "listings.screener": {
      "spec": {
        "from": { "table": "listings" },
        "where": { "type": "call", "fn": "and", "args": [
          { "type": "ifParam", "param": "currency", "then": { "type": "call", "fn": "in", "args": [ { "type": "colRef", "col": "currency" }, { "type": "param", "name": "currency" } ] } },
          { "type": "ifParam", "param": "sector",   "then": { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "sector" },   { "type": "param", "name": "sector" } ] } },
          { "type": "ifParam", "param": "minMcap",  "then": { "type": "call", "fn": "gte", "args": [ { "type": "colRef", "col": "mcap" },    { "type": "param", "name": "minMcap" } ] } },
          { "type": "ifParam", "param": "country",  "then": { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "country" },  { "type": "param", "name": "country" } ] } }
        ] },
        "select": [
          { "expr": { "type": "colRef", "col": "ticker" } },   { "expr": { "type": "colRef", "col": "currency" } },
          { "expr": { "type": "colRef", "col": "sector" } },   { "expr": { "type": "colRef", "col": "country" } },
          { "expr": { "type": "colRef", "col": "mcap" } }
        ],
        "orderBy": [ { "expr": { "type": "colRef", "col": "ticker" }, "descending": false } ],
        "offset": { "type": "param", "name": "pageOffset" },
        "limit":  { "type": "param", "name": "pageSize" }
      },
      "count": true,
      "params": {
        "currency":   { "required": false },
        "sector":     { "required": false, "maxLength": 64 },
        "minMcap":    { "required": false },
        "country":    { "required": false, "maxLength": 8 },
        "pageSize":   { "required": false, "min": 1, "max": 25 },
        "pageOffset": { "required": false, "min": 0, "max": 1000 }
      }
    },
    "gainers.top": {
      "spec": {
        "from": { "table": "bars_with_change" },
        "select": [
          { "expr": { "type": "colRef", "col": "ticker" } }, { "expr": { "type": "colRef", "col": "open" } },
          { "expr": { "type": "colRef", "col": "close" } },  { "expr": { "type": "colRef", "col": "changePct" } }
        ],
        "orderBy": [ { "expr": { "type": "colRef", "col": "changePct" }, "descending": true } ],
        "limit": 20
      },
      "orderByChoices": [
        [ { "expr": { "type": "colRef", "col": "changePct" }, "descending": true } ],
        [ { "expr": { "type": "colRef", "col": "ticker" },    "descending": false } ]
      ],
      "params": {}
    }
  }
}
```

(**Query-3, next train**) A materialized query and a named query are each a `spec`: the same [query spec](../reference/http-api.md#post-apidatabasesdbquery) an ad-hoc read takes, with no `database` (the declaring database's). A materialized query's spec is held to its `Maintainable` shapes (here a pick of one per key, and two aggregates over a time bucket or a ticker), and the engine derives its type from the spec: `latest_quote` is a LatestPerKey, the other two are Aggregates. A named query's spec has holes: a `param` node stands for a value, `ifParam` makes a conjunct optional, and `limit` / `offset` are `{"type": "param"}` nodes whose declaration has a `max`. A body of the retired shape (a `type` / `sourceTable` / `groupBy` / `computed` MQ, a named query with a top-level `table` / `where`, `whenParamPresent`, `limitParam` / `offsetParam`) is refused `400 QUERY_FORM_RETIRED`, naming the member.

Key design decisions:

- **This schema is a tick tape, and that is the layout to copy only for a tick tape.** `quotes` and `trades` partition on `(ticker, source)` and cluster on `time`, because one ticker holds a great many ticks and every read names the ticker and the source. `partitionStorage` is left unset, so the table is `Auto`: a pair that reaches 10 million rows or 1 GB is promoted to its own directory, and a chart of that ticker reads that directory. A daily series (one row per security per day, plotted across years) partitions on the security, uses a shared bucket and clusters on the date. A shared bucket is written and merged in key order and then time order, so each security keeps one run (**BL-1180, 0.9.0**). Up to 0.7.1 the merge ordered by `clusterColumns` only, so on those versions such a series lists the security again as the first `clusterColumns` entry, before the date. A tick tape needs neither: a promoted ticker is its own directory, and clustering on `time` alone keeps that directory in time order. A sensor feed whose old rows are irrelevant is a third layout. All three are in [Should this table have a partition key?](partitioning.md#should-this-table-have-a-partition-key-p45). Copying the tick schema onto either of the others is the mistake that page is there to prevent.
- **`bid`/`ask` as declared `Decimal(18,2)`** — not a `price_type` partition key. The partition key is the `(ticker, source)` pair, the same columns the candles group by. Wire form is `"type": "Decimal"` with sibling `"precision"` and `"scale"` — not a type string `"Decimal(18,2)"`. Both are required: an undeclared `"Decimal"` is refused (**LoadSpeed S13, 0.4.0**). See [schema](schema.md).
- **`listings` is unpartitioned** — `count: true` + optional facets (`ifParam`) is legal only on tables where every predicate covers the partition key or the table has no partition key. An unpartitioned reference table is the right shape for a screener.
- **An `execute` statement for every named query** — a name the caller may not execute returns 404 from `POST .../named-queries/{name}/query` on the data-plane. The statements are in `aouda.json`; nothing is set on a table or an MQ.

---

## 3. Apply, then ingest

Schema and data are separate steps. Schema objects enter only via `schema/apply`. Data enters via `POST .../rows`.

### Apply the schema

```http
POST /api/databases/finance/schema/apply
Content-Type: application/json
Authorization: Bearer <service-key>

{
  "schema": { ... },
  "options": { "allowDestructive": false, "dryRun": false }
}
```

One apply creates all three tables, all three MQs, and all five named queries in the right order (MQs at priority 8, named queries at priority 9 — so an NQ over an MQ result table applies in the same request).

### Ingest seed rows

```http
POST /api/databases/finance/tables/quotes/rows
Content-Type: application/json
Authorization: Bearer <service-key>

{
  "database": "finance",
  "table": "quotes",
  "columns": ["id", "ticker", "source", "time", "bid", "ask"],
  "data": [[1], ["AAPL"], ["nasdaq"], ["2023-11-15T10:00:00Z"], [150.0], [150.5]]
}
```

The rows travel as column arrays — one array per column (**Lead S12, 0.6.0**: `"rows": [{…}]` is refused
`400 ROW_OBJECTS_UNSUPPORTED`; see [the write body](../reference/http-api.md#column-arrays-the-write-body)).

No `updateMode` makes an insert wait for its queries (**WorkloadCore S09, 0.3.0**): `sync` and `async` queries alike are applied by
their maintainer after the commit, so read with the insert's consistency token to see its rows in them. For bulk loads, `updateMode: "async"` + an explicit refresh call after the load completes is more efficient (see [§11 — Bulk loading historical data](#bulk-loading-historical-data)).

---

## 4. Watchlist

`quotes.watchlist` accepts a list of tickers (`in`) and a required source (`eq`). Both predicates cover the composite partition key — the partition-filter rule is satisfied with one named query and one subscribe.

```json
{
  "args": {
    "tickers": ["AAPL", "MSFT"],
    "source": "nasdaq"
  }
}
```

**Execute (HTTP):**

```http
POST /api/databases/finance/named-queries/quotes.watchlist/query
Content-Type: application/json
Authorization: Bearer <session-token>

{ "args": { "tickers": ["AAPL", "MSFT"], "source": "nasdaq" } }
```

Response includes `totalMatches` (from `count: true`), `columns`, `types`, `rowCount`, and columnar `data`. (**Query-3, next train**) A decimal is a **string** at its column's scale, never a number: `bid` and `ask` are `Decimal(18,2)`, so `"153.00"`, and `time` is a `Timestamp`, ISO text in UTC (`"2023-11-15T10:00:00Z"`). Cut down, from the fixture's `expected.json`:

```json
{
  "columns": ["ticker", "source", "time", "bid", "ask"],
  "types":   ["String", "String", "Timestamp", "Decimal(18,2)", "Decimal(18,2)"],
  "data": [
    ["AAPL", "AAPL", "MSFT", "MSFT", "AAPL", "AAPL"],
    ["nasdaq", "nasdaq", "nasdaq", "nasdaq", "nasdaq", "nasdaq"],
    ["…"],
    ["153.00", "152.00", "300.00", "299.00", "151.00", "150.00"],
    ["…"]
  ],
  "rowCount": 6,
  "totalMatches": 6
}
```

**Subscribe (WebSocket):**

```json
{ "type": "subscribe", "id": "wl", "name": "quotes.watchlist",
  "args": { "tickers": ["AAPL", "MSFT"], "source": "nasdaq" } }
```

(**Query-3, next train**) The server sends the snapshot, then `snapshot_complete`, then a `change` for each tick inserted into the watchlist's partitions. The snapshot has the columns of the definition's `select`, in the answer's value forms (a decimal a string at its scale, a `Timestamp` ISO text in UTC), and `snapshot_complete` carries `total_matches` because `quotes.watchlist` declares `count: true` (it counts every row the watchlist matches, not the page):

```json
{ "type": "snapshot", "id": "wl",
  "columns": ["ticker", "source", "time", "bid", "ask"],
  "data": [
    ["AAPL", "AAPL", "MSFT", "MSFT", "AAPL", "AAPL"],
    ["nasdaq", "nasdaq", "nasdaq", "nasdaq", "nasdaq", "nasdaq"],
    ["…"],
    ["153.00", "152.00", "300.00", "299.00", "151.00", "150.00"],
    ["…"]
  ] }
{ "type": "snapshot_complete", "id": "wl", "row_count": 6, "total_matches": 6 }
```

A `change` carries `op` (`insert`, `update`, `delete`), a `row` (and, for an update, a `prev`) holding the same columns, and `column_types` where a column's values do not say their type (`bid` and `ask`, decimals, and the `Timestamp`). A `Timestamp` arrives as text in every case. `@aouda/client` keeps a `Timestamp` and a `Date` as text by default and takes a `dates` option (`'text'`, `'date'` or `'temporal'`) for reads, frames and streams alike (**Query-3, next train**).

{: .note }
A prefix of the composite partition key is not sufficient. `ticker in ["AAPL"]` alone — without `source eq "nasdaq"` — is refused on the data-plane with a partition-filter error. Both columns must be covered. See [browser-tier read limits — partition filter rule](browser-tier-read-limits.md#partition-filter-rule).

---

## 5. Latest price that throttles

Default `conflate` does not throttle an insert-only tick table. When new ticks are inserted (not upserted), the conflict key is never matched — `CONFLATE_NOOP` on every tick. Two patterns provide real throttling:

### Pattern A — `latestPerKey` MQ + named-query subscribe (recommended)

Declare a latest-per-key MQ over `quotes` (a `pick` of one row per key; the engine derives the type `latestPerKey` from the spec). The MQ maintains one row per `(ticker, source)` pair, and a new tick for a pair **updates that row in place**: the subscriber's `change` is an `update` carrying `row` and `prev`. `conflate` holds a value `update` visible before and after, so the default `conflate` (key: the result's key `(ticker, source)`) holds each pair's updates for the interval and delivers the latest, whatever the tick rate; `values_skipped` counts the updates it held back.

(**Query-3, next train**) The query is a `pick` of one row per `(ticker, source)`, the newest by `time`:

<!-- golden: mq-latest-per-key (the form; this page's table and columns) -->
```json
"latest_quote": {
  "spec": {
    "from": { "table": "quotes" },
    "group": {
      "by": [ { "expr": { "type": "colRef", "col": "ticker" } }, { "expr": { "type": "colRef", "col": "source" } } ],
      "pick": { "orderBy": [ { "expr": { "type": "colRef", "col": "time" }, "descending": true } ], "n": 1 }
    },
    "select": [
      { "expr": { "type": "colRef", "col": "ticker" } }, { "expr": { "type": "colRef", "col": "source" } },
      { "expr": { "type": "colRef", "col": "bid" } },    { "expr": { "type": "colRef", "col": "ask" } },
      { "expr": { "type": "colRef", "col": "time" } }
    ]
  },
  "updateMode": "sync"
}
```

The named query `quotes.lastPrice` reads `latest_quote` by the same partition predicates. Subscribe to it for a conflated real-time price feed. The snapshot columns are public names (`bid`, `ask`, `time`) — not accumulator state names from the MQ internals.

### Pattern B — Insert-only ticks + `collapse_inserts: true`

When you cannot change to an MQ (legacy schema, or you specifically want raw ticks stored), opt in on the subscribe call:

```json
{
  "type": "subscribe", "id": "lp", "name": "quotes.lastPrice",
  "args": { "tickers": ["AAPL"], "source": "nasdaq" },
  "conflate": { "interval_ms": 100, "collapse_inserts": true }
}
```

With `collapse_inserts: true`, the server collapses multiple in-flight tick inserts into a single notification. `interval_ms` is required whenever `conflate` is sent (1 to 60 000; `CONFLATE_INVALID` otherwise), and `key` defaults to the table's primary key. Without `collapse_inserts`, default `conflate` on an insert-only table is a no-op. See [browser-tier read limits — conflate is a no-op on insert-only streams](browser-tier-read-limits.md#conflate-is-a-no-op-on-insert-only-streams).

{: .warning }
Do **not** rely on default `conflate` (no `collapse_inserts`) for last-price on an insert-only tick table. Each tick insert will deliver its own notification.

---

## 6. Candle chart

Query or subscribe to `candles.byTicker` — a named query over the `candles_bid_1h` MQ result table. Columns are the `as` names the MQ's `group` declares (`open`, `high`, `low`, `close`). Internal accumulator names (`_max_bid`, `_first_open_val`) are not selectable and not exposed on the data-plane.

**Execute:**

```http
POST /api/databases/finance/named-queries/candles.byTicker/query
Content-Type: application/json
Authorization: Bearer <session-token>

{ "args": { "ticker": "AAPL" } }
```

Response columns: `["ticker", "time", "open", "high", "low", "close"]`. (**Query-3, next train**) The `time` column is the start of each hour bucket, a `Timestamp`: ISO text in UTC (`"2023-11-15T10:00:00Z"`). `open`, `high`, `low` and `close` are `Decimal(18,2)` strings (`"150.00"`). Candles are ordered ascending by time (as defined in the NQ).

{: .important }
**Ad-hoc `POST .../query` is 404 on the data-plane.** All browser-tier access goes through named-query names. Both the MQ (`candles_bid_1h`) and the named query (`candles.byTicker`) must be declared in the schema file; the caller needs an `execute` statement on the named query.

### Day and minute intervals

Add separate MQs:

<!-- golden: mq-aggregate (the form; this page's table and columns) -->
```json
"candles_bid_1d": {
  "spec": {
    "from": { "table": "quotes" },
    "group": {
      "by": [
        { "expr": { "type": "colRef", "col": "ticker" } },
        { "expr": { "type": "call", "fn": "dateTrunc", "args": [ { "type": "literal", "value": "day" }, { "type": "colRef", "col": "time" } ] }, "as": "time" }
      ],
      "aggregates": [ … ]
    }
  },
  "storage": { "storageTemperature": "ColdPreferred" }
}
```

And separate named queries `candles.byTickerDay`, `candles.byTickerMinute`. Same select shape — only the MQ name and the `dateTrunc` unit differ (`"minute"`, `"hour"`, `"day"`, `"week"`, `"month"` or `"year"` in a materialized query).

{: .warning }
**A minute-interval candle MQ is the one to think hardest about.** One row per `(ticker, minute)` is
1 440 rows per ticker per day — over 5 000 tickers, **7.2 million rows a day**, growing without
bound. Decide where that result table lives before deploying one: see the next section.

`candles.byTicker` reads a **tail** of that result (`limit` 500). The result is clustered by its time
bucket, which you do not declare — the engine does — so a recent window skips older buckets. A chart of
one ticker across years of minute candles is a different read: one ticker's rows are a single row in each
time bucket, and the history opens every bucket. Serve that chart from a table laid out for a per-key
history ([partitioning](partitioning.md#should-this-table-have-a-partition-key-p45)), and keep this
materialized query for the live tail.

---

## Where each MQ result lives — RAM or disk {#mq-residency}

Every materialized query in this schema produces a **result table**, and a result table is an
ordinary table: it sits in the same hot tier, obeys the same `storageTemperature`, and is charged
against the same memory ceiling as `quotes` and `trades`. The `storage` lines in
[section 2](#2-one-schema-file) are not decoration — they are the difference between a market-data
database that fits on a 2 GB host and one that does not.

### The default is `Auto`, and for market data that is rarely the best answer

With no `storage` block a result table defaults to **`Auto`** — hot while the tier has room, cold
when it does not — for every query type. Residency is policy, not something inferred from whether
the query is a `latestPerKey` or an `aggregate`.

That is a safe default and a weak one here, because market-data results split cleanly into two very
different shapes. An `aggregate` keyed by a **time bucket** holds one row per group and grows
forever: a per-minute candle over a few thousand instruments is millions of groups within a day. A
`latestPerKey` keyed by **identity** holds one row per instrument and stops growing.

⚠️ **Declaring `HotOnly` is a charge, not a hint.** A pinned table's bytes are subtracted from the
ceiling everything else is admitted against, the table is skipped for demotion, and its cold segments
are re-promoted. Pin the candle series and you shrink the tier your *tick ingest* is admitted into —
and the symptom is a `503` on an `insert into quotes`, not on the candle table.

### What to declare, per query in this schema

| Query | Shape | Declare | Why |
|---|---|---|---|
| `latest_quote` | One row per `(ticker, source)` — bounded by your instrument count, read on every page load | **`HotOnly`** | A few thousand rows that back a live price feed. This is what a pin is *for*: small, hot, and now declared rather than assumed. |
| `candles_bid_1h` | One row per `(ticker, hour)` — grows forever | **`ColdPreferred`** | Historical and append-shaped. The recent end is served from the page cache; nothing needs the whole series resident. |
| `candles_bid_1d` | One row per `(ticker, day)` — grows forever, 24× slower | **`ColdPreferred`** | Same reasoning. Small enough that `Auto` is also defensible. |
| `candles_bid_1m` | One row per `(ticker, minute)` — millions per day | **`ColdPreferred`** | The one that will hurt. See the warning above. |
| `bars_with_change` | One row per ticker, current session | **`HotOnly`** | Bounded by instrument count and read by every screener call. |

🔎 **The rule of thumb: does the group key contain a time bucket?** If it does, the result grows
without bound and belongs on disk — `ColdPreferred`. If the group key is pure identity (ticker, user,
account), the result is bounded by your entity count and a pin is honest.

### Keeping the recent window hot without pinning the history

If you do want the last N candles resident — a chart that reloads constantly — use `Auto` plus a
**row cap** on the result table rather than a pin. The cap is set on the result table (the result
table's name is the query's name), not in the schema file:

```http
PUT /api/databases/finance/tables/candles_bid_1m/policy
Content-Type: application/json

{
  "storageTemperature": "Auto",
  "memoryRowCap": 50000
}
```

The hot/cold sweep demotes least-recently-accessed segments first, so the cap self-scales: you do not
have to know your tick rate, and the same number works for a 1 ms feed and a 1-minute candle.

🔎 **What makes the cap mean what you want is the ordering underneath.** A time-bucketed result
table is clustered by its leading time bucket, so "demote the least recently used segment" amounts
to "demote the oldest candles". Without that ordering one still-updating current-minute row would
keep its whole segment resident, buckets from months ago included.

⚠️ **A row cap does not survive a destructive schema replace.** Changing an MQ's definition at the
same name is a drop-then-create, and the new result table starts with default policy. `storage` in
the schema file *is* carried; a policy you set over HTTP is not.

🔎 **Why a row count and not "keep 24 hours".** A duration cannot be honoured without knowing the
arrival rate — at a busy feed's byte rate, "24 hours" can be over 100 GB, which would have to be
refused when you declared it. A count needs no such input.

### Checking what you actually have

```http
GET /api/server/memory
```

- **`pinnedHotBytes`** (per database) — bytes held by declared residency pins, including any
  result table you declared `HotOnly`. This is what your pins are costing the elastic tier.
- **`hotArrivalBytesPerSecond` vs `hotDrainBytesPerSecond`** — the gap, not either number, says
  whether the tier is filling faster than it empties.
- **`processHotCeilingBytes` / `processHotResidentBytes`** — the process-wide bound. A refusal while
  your own database's share still had room is read here.

Per query, `GET /api/databases/finance/materialized-queries/{name}` carries an `amplification` object
with `writeAmplification` (result rows written per source row ingested) and `readAmplification`. A
candle query whose `writeAmplification` sits well above `1.0` has a bucket too fine for its arrival
rate.

Full treatment: [Materialized queries §2.3.1](materialized.md#where-a-materialized-querys-result-lives)
and [Sizing](sizing.md#mq-result-residency).

---

## 7. Paged screener

`listings.screener` demonstrates the full optional-predicate + pagination pattern. It sits on the unpartitioned `listings` table so `count: true` is legal without required partition predicates.

**Four optional facets — one definition:** (**Query-3, next train**)

```json
"where": { "type": "call", "fn": "and", "args": [
  { "type": "ifParam", "param": "currency", "then": { "type": "call", "fn": "in",  "args": [ { "type": "colRef", "col": "currency" }, { "type": "param", "name": "currency" } ] } },
  { "type": "ifParam", "param": "sector",   "then": { "type": "call", "fn": "eq",  "args": [ { "type": "colRef", "col": "sector" },   { "type": "param", "name": "sector" } ] } },
  { "type": "ifParam", "param": "minMcap",  "then": { "type": "call", "fn": "gte", "args": [ { "type": "colRef", "col": "mcap" },     { "type": "param", "name": "minMcap" } ] } },
  { "type": "ifParam", "param": "country",  "then": { "type": "call", "fn": "eq",  "args": [ { "type": "colRef", "col": "country" },  { "type": "param", "name": "country" } ] } }
] }
```

`ifParam` is TRUE when the caller leaves its param unbound, so the conjunct disappears; if the arg is supplied, its `then` applies. It stands only as a conjunct (a whole `where`, or an argument of `and`): under `or` or `not` it would widen or flip the predicate when unbound, and is refused `NAMED_QUERY_OPTIONAL_PREDICATE_INVALID`, as it is outside a named query's definition. Those params must not declare `"required": true` (one that does not declare it is optional): an `ifParam` over a required param is refused the same way. A required param with no `ifParam` still throws `NAMED_QUERY_PARAM_REQUIRED` when the caller omits it. A conjunct under `ifParam` never counts as partition-key coverage for `count: true`.

**Execute with no filter (all listings, page 0):**

```json
{ "args": { "pageOffset": 0 } }
```

Response: `rowCount: 5`, `totalMatches: 5`.

**Execute with two facets:**

```json
{ "args": { "currency": ["USD"], "sector": "Tech", "pageOffset": 0 } }
```

Response: `rowCount: 3`, `totalMatches: 3`.

**Pagination:** (**Query-3, next train**) the definition's `limit` is `{"type": "param", "name": "pageSize"}`, so the caller chooses the page size, and the param's declared `max` (25) is the cap; a caller who sends none gets that cap. Its `offset` is `{"type": "param", "name": "pageOffset"}`, so the caller skips rows, up to the declared `max` (1000). Omitting `pageOffset` (or sending null) binds skip **0** — first page. You do not have to send `0` to avoid an empty page; the cap is a maximum skip, not the default. A `limit` or `offset` param with no `max` is refused at apply (`NAMED_QUERY_UNCAPPED_LIMIT`).

{: .note }
`count: true` on a **partitioned** table requires required `eq`/`in` on every partition-key column. A conjunct under `ifParam` never satisfies that requirement. Use an unpartitioned reference table (like `listings`) for optional-facet screeners, or require the partition key in the NQ params.

---

## 8. Top gainers

`gainers.top` selects from `bars_with_change` — an aggregate MQ over `trades` whose `select` computes a column from the group's own outputs (**Query-3, next train**):

```json
{ "expr": { "type": "call", "fn": "cast", "args": [
    { "type": "arithmetic", "op": "/",
      "left":  { "type": "arithmetic", "op": "-", "left": { "type": "colRef", "col": "close" }, "right": { "type": "colRef", "col": "open" } },
      "right": { "type": "colRef", "col": "open" } },
    { "type": "literal", "value": "Double" } ] },
  "as": "changePct" }
```

The default sort is `changePct` descending. A caller can pick an alternative sort using `orderByIndex`:

**Default (changePct desc):**

```json
{ "args": {} }
```

**Alternative sort (ticker asc) — `orderByIndex: 1`:**

```json
{ "args": {}, "orderByIndex": 1 }
```

`orderByChoices` in the schema declares the allowed sort lists (0-indexed), each a list of `{"expr", "descending"?}` items. `orderByIndex` selects one, and it replaces the spec's own `orderBy`. The engine rejects an index outside the declared list: `400 NAMED_QUERY_ORDER_BY_INDEX`, at `/orderByIndex`. A caller never sends an `orderBy`: every order the data-plane can run is one the definition wrote, in its `orderBy` or in a choice. (**Query-3, next train**)

{: .note }
`bars_with_change.changePct` is a column of the result table, computed by the materialized query's `select` as each group changes, so it is orderable and selectable as a first-class column. The `derived` expression (a base-table computed column) is the fallback for ranking on raw tables.

---

## 9. Row conditions

### Pattern 1 — one attribute value (single ticker per user)

Each user's principal carries an attribute (for example `ticker: ["AAPL"]`), and the `execute` statement's `where` binds the partition key to it, with the condition `{ "column": "ticker", "op": "eq", "principal": "attributes.ticker" }`. The condition is added to the query and scopes its rows. (**Query-3, next train**) It does not satisfy the partition filter: the definition's own `where` binds the partition key to a parameter (`quotes.watchlist`'s `in`), and the statement pins that parameter's rows to the caller. Ideal for apps where each end user watches one symbol.

See [Row conditions](../auth/authorization.md#row-conditions).

### Pattern 2 — a list in an attribute (multi-ticker watchlists)

When a user may access many tickers (watchlist, portfolio), list them in the attribute and write `"op": "in"`. A named-query subscription then covers every listed ticker. Changing the attribute takes effect on the next request, without a new sign-in.

See [Attributes](../auth/principals.md#attributes), [Partitioning](partitioning.md#live-subscriptions-on-a-partitioned-table) and [Division of responsibility](division-of-responsibility.md).

---

## 10. Browser-tier checklist

| Step | Detail |
|------|--------|
| Schema file includes MQs | `materializedQueries` section in `aouda.schema.json` |
| `execute` statements for every named query the browser runs | In `aouda.json`, for `anonymous`, `signup` or a role; not on the table or MQ |
| Named queries select the MQ's `as` columns | `open`, `high`, `low`, `close` — not `_max_bid` / `_first_open_val` |
| No `crossPartitionAccess` in NQ params | A caller cannot set it on the data-plane listener, which ignores it; bind the partition keys in the where clause. A definition's own `from.crossPartitionAccess` is its author's standing waiver (**BL-1227, 0.9.0**; **Query-3, next train**) |
| Watchlist: both partition keys required | `ticker in $tickers` + `source eq $source` (not just ticker) |
| Last-price: use `latestPerKey` MQ or `collapse_inserts` | Default `conflate` is a no-op on insert-only streams |
| Screener: `ifParam` on optional facets | A required param with no `ifParam` throws `NAMED_QUERY_PARAM_REQUIRED` when omitted |
| Apply is the only DDL step | No `POST /tables`, no `POST /materialized-queries`, no table-options PATCH |

---

## Admin appendix

The following patterns require **admin / service-key** access on the admin listener. They are the correct path for ingest services, Studio operators, and CI pipelines — not for browser-tier app code.

### Imperative MQ creation (.NET)

(**Query-3, next train**) A materialized query is created from a query spec: build it with the same builder a read uses, and hand it to `CreateAsync`. The engine derives the query's type (here an Aggregate) from the spec; there is no type, source or config to pass.

```csharp
using Aouda.Abstractions.Query;   // Query, Ex, Agg

await client.MaterializedQueries.CreateAsync(
    "candles_bid_1h",
    Query.From("quotes")
        .GroupBy(Ex.Col("ticker"), Ex.DateTrunc("hour", Ex.Col("time")).As("time"))
        .Aggregate(
            Agg.Max(Ex.Col("bid")).As("high"),
            Agg.Min(Ex.Col("bid")).As("low"),
            Agg.First(Ex.Col("bid"), Ex.Col("time")).As("open"),
            Agg.Last(Ex.Col("bid"), Ex.Col("time")).As("close"))
        .Build());
```

`CreateAsync` also takes `window` (keep only the groups of the last `"7d"`, say) and `currency`. The spec names this client's database, or none.

### Imperative MQ creation (TypeScript)

```typescript
import { agg, fx } from "@aouda/client";

await client.materializedQueries.create(
  "candles_bid_1h",
  client.query("quotes")
    .groupBy(fx.col("ticker"), fx.dateTrunc("hour", fx.col("time")).as("time"))
    .aggregate(
      agg.max(fx.col("bid")).as("high"),
      agg.min(fx.col("bid")).as("low"),
      agg.first(fx.col("bid"), fx.col("time")).as("open"),
      agg.last(fx.col("bid"), fx.col("time")).as("close"),
    )
    .build(),
);
```

### Imperative MQ creation (HTTP)

The body is `{name, spec, window?, currency?}`; the spec names the database. The answer is `204`.

<!-- golden: mq-aggregate (the form; this page's table and columns) -->
```http
POST /api/databases/finance/materialized-queries
Content-Type: application/json
Authorization: Bearer <admin-token>

{
  "name": "candles_bid_1h",
  "spec": {
    "database": "finance",
    "from": { "table": "quotes" },
    "group": {
      "by": [
        { "expr": { "type": "colRef", "col": "ticker" } },
        { "expr": { "type": "call", "fn": "dateTrunc", "args": [ { "type": "literal", "value": "hour" }, { "type": "colRef", "col": "time" } ] }, "as": "time" }
      ],
      "aggregates": [
        { "fn": "max",   "arg": { "type": "colRef", "col": "bid" }, "as": "high" },
        { "fn": "min",   "arg": { "type": "colRef", "col": "bid" }, "as": "low" },
        { "fn": "first", "arg": { "type": "colRef", "col": "bid" }, "as": "open",  "orderBy": [ { "expr": { "type": "colRef", "col": "time" } } ] },
        { "fn": "last",  "arg": { "type": "colRef", "col": "bid" }, "as": "close", "orderBy": [ { "expr": { "type": "colRef", "col": "time" } } ] }
      ]
    }
  }
}
```

A body in the retired shape (`sourceTable`, `type`, `config`, `configJson`, `version`) is refused `400 QUERY_FORM_RETIRED`, naming the member.

### Cross-partition analytics (admin)

(**Query-3, next train**) One hour-bar per ticker over every source, from the raw ticks. `from.crossPartitionAccess: true` waives the partition-filter guard for that source. `first` and `last` take the order they are first and last in.

<!-- golden: cross-partition-access, aggregates-every-function (first / last with orderBy) -->
```http
POST /api/databases/finance/query
Content-Type: application/json
Authorization: Bearer <admin-token>

{
  "database": "finance",
  "from": { "table": "quotes", "crossPartitionAccess": true },
  "where": { "type": "call", "fn": "gte", "args": [ { "type": "colRef", "col": "time" }, { "type": "literal", "value": "2023-11-15T00:00:00Z" } ] },
  "group": {
    "by": [
      { "expr": { "type": "colRef", "col": "ticker" } },
      { "expr": { "type": "call", "fn": "dateTrunc", "args": [ { "type": "literal", "value": "hour" }, { "type": "colRef", "col": "time" } ] }, "as": "hour" }
    ],
    "aggregates": [
      { "fn": "max",   "arg": { "type": "colRef", "col": "bid" }, "as": "high" },
      { "fn": "min",   "arg": { "type": "colRef", "col": "bid" }, "as": "low" },
      { "fn": "first", "arg": { "type": "colRef", "col": "bid" }, "as": "open",  "orderBy": [ { "expr": { "type": "colRef", "col": "time" } } ] },
      { "fn": "last",  "arg": { "type": "colRef", "col": "bid" }, "as": "close", "orderBy": [ { "expr": { "type": "colRef", "col": "time" } } ] }
    ]
  },
  "orderBy": [ { "expr": { "type": "colRef", "col": "ticker" } }, { "expr": { "type": "colRef", "col": "hour" } } ]
}
```

The same in .NET:

```csharp
var startOfDay = new DateTime(2023, 11, 15, 0, 0, 0, DateTimeKind.Utc);
var bars = await client.QueryAsync(
    Query.From(Source.Table("quotes").WithCrossPartitionAccess())
        .Where(Ex.Gte(Ex.Col("time"), Ex.Literal(startOfDay)))
        .GroupBy(Ex.Col("ticker"), Ex.DateTrunc("hour", Ex.Col("time")).As("hour"))
        .Aggregate(
            Agg.Max(Ex.Col("bid")).As("high"),
            Agg.Min(Ex.Col("bid")).As("low"),
            Agg.First(Ex.Col("bid"), Ex.Col("time")).As("open"),
            Agg.Last(Ex.Col("bid"), Ex.Col("time")).As("close"))
        .OrderBy(Ex.Col("ticker"), Ex.Col("hour"))
        .Build());
```

And in TypeScript, on the admin listener:

```typescript
import { agg, asc, fx, source } from "@aouda/client";

const startOfDay = "2023-11-15T00:00:00Z";   // a Timestamp is its ISO text, in UTC
const { rows } = await client.query(source("quotes").crossPartitionAccess())
  .where(fx.gte(fx.col("time"), fx.lit(startOfDay)))
  .groupBy(fx.col("ticker"), fx.dateTrunc("hour", fx.col("time")).as("hour"))
  .aggregate(
    agg.max(fx.col("bid")).as("high"),
    agg.min(fx.col("bid")).as("low"),
    agg.first(fx.col("bid"), fx.col("time")).as("open"),
    agg.last(fx.col("bid"), fx.col("time")).as("close"),
  )
  .orderBy(asc(fx.col("ticker")), asc(fx.col("hour")))
  .execute();
```

`crossPartitionAccess` is honoured on the admin listener only: the data-plane listener ignores it from a caller. The flag waives the partition-filter guard (a scan cost guard) and nothing else. It never widens what the caller sees, so the caller still needs its `read` statement. A named query accepts it per call on the admin listener (`crossPartitionAccess` in the execute body or a batch item), and waives the guard for every source of the definition; a definition may carry `from.crossPartitionAccess: true` itself as its author's standing waiver. (**BL-1227, 0.9.0**; **Query-3, next train**)

### Ad-hoc query on a candle table (admin HTTP)

<!-- the spec form of the goldens; no golden reads a materialized result, this page's table -->
```http
POST /api/databases/finance/query
Content-Type: application/json
Authorization: Bearer <admin-token>

{
  "database": "finance",
  "from": { "table": "candles_bid_1h" },
  "where": { "type": "call", "fn": "and", "args": [
    { "type": "call", "fn": "eq",  "args": [ { "type": "colRef", "col": "ticker" }, { "type": "literal", "value": "AAPL" } ] },
    { "type": "call", "fn": "gte", "args": [ { "type": "colRef", "col": "time" },   { "type": "literal", "value": "2025-06-03T14:00:00Z" } ] }
  ] }
}
```

A materialized query's result is read as a table: `from.table` is its name. With no `select` the answer carries every column of the result, under the default projection.

### Bulk-loading historical data {#bulk-loading-historical-data}

Bulk-loaded rows bypass **incremental** MQ maintenance by design. What happens instead is decided by
`postLoadMqBehavior`, and the two settings want opposite follow-up calls.

**`auto` (the default) — the table's pass, started at the commit.** (**WorkloadCore S10, 0.3.0**) The load
records a pending job and the table's pass brings its queries current right after the commit, from the load's segments;
before S10 the queries accumulated during the load's own pass and were published after the commit. `:commit` waits
for that up to `mqWaitMs` and says in `mqStatus` whether it finished (**WorkloadCore S09, 0.3.0**; the default wait was 30 s in
0.3.0 and is **0 — no wait — from the 0.4.0**, LoadSpeed M.2: send `mqWaitMs`, or read with the commit's `token`); wait for it; **do not also call `:refresh`.** A `:refresh` either runs the pass
that was starting anyway or, once it has run, re-scans the whole source table, so it buys nothing and can cost a
second full pass.

```csharp
var handle = await client.BulkLoadAsync("quotes", rows, new BulkLoadOptions
{
    PostLoadMqBehavior = ClientPostLoadMqBehavior.Auto   // default
});
// Wait on the load's own mqRebuildStatus / MqRebuildCompleted. No :refresh call.
```

```typescript
await client.bulkLoad("quotes", rows, { postLoadMqBehavior: "auto" });
// Poll the job's mqRebuildStatus. No refresh call.
```

**`skip` — no pending job, no pass and no rebuild.** Use it in a multi-step pipeline that loads several
tables and refreshes once at the end. Then, and only then, `:refresh` is the right call:

```http
POST /api/databases/finance/materialized-queries/candles_bid_1h:refresh
Content-Type: application/json

{ "await": true }
```

⚠️ **A `skip` load leaves the query durably stale until you refresh it.** It reports `isStale` with a
`staleReason`, and a server that restarts before the refresh rebuilds the query at startup rather
than reattaching an incomplete result. That is a correctness guard, not a bug — but it means a `skip`
you forgot to follow up costs a full rebuild at the next restart.

{: .note }
**Loading years of history is the case where result residency bites hardest.** A historical load of
`quotes` regenerates every candle bucket in the range at once. Under `Auto` that is a large burst of
hot admissions all at once; under a declared `HotOnly` none of it can be demoted at all. Declare
`storageTemperature: "ColdPreferred"` on historical candle MQs *before* the load, not after. See
[Where each MQ result lives](#mq-residency).

🔎 **Ordinary tabular bulk loads write cold only** and always have. It is the *materialized query
results* they feed that land hot, which is why the residency declaration is what matters here rather
than a bulk-load setting. (Graph and vector bulk loads are a separate case — those now default to
`Aouda:BulkLoad:Temperature: ColdDirect`.)

---

## References

- Conformance fixture: `examples/p40-browser-tier/` — `aouda.schema.json`, `seed.json`, `expected.json`
- ADRs: [0040 direct-client-access and trust boundary](https://github.com/aoudadb/aouda/blob/main/docs/decisions/0040-direct-client-access-and-the-trust-boundary.md) (D-3, D-5, D-15, D-20, D-30–D-36), [0015 materialized queries](https://github.com/aoudadb/aouda/blob/main/docs/decisions/0015-materialized-queries.md), [0009 partitioning](https://github.com/aoudadb/aouda/blob/main/docs/decisions/0009-partitioning-multitenancy.md)
- Engine tests: `tests/Aouda.Server.Tests/P40/P40BrowserTierConformanceTests.cs`, `tests/Aouda.Server.Tests/P40/PartitionFilterRuleDataPlaneTests.cs`
- Memory and residency: [Materialized queries §2.3.1](materialized.md#where-a-materialized-querys-result-lives) (where a result lives), [§2.11d](materialized.md#amplification) (what a query costs), [Sizing](sizing.md#mq-result-residency) (the hot tier and the reclaim ladder), [Hot/Cold Storage](hot-cold.md) (per-table residency policy), [Defaults Reference](defaults-reference.md#hot-tier-and-ingest-admission) (every `Aouda:Memory:` key)
