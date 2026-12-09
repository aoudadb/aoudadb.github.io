---
title: "Named queries and mutations"
nav_order: 8
parent: "Guides"
---

# Named queries and mutations

Document status: Complete (BL-188 S09)  
Last updated: 2026-12-08

A **named query** is a server-authored, parameterized query template. The client sends a **name** plus arguments. It cannot name tables, columns, or functions. Identity is injected from the validated principal — it is never an argument.

(**Query-3, next train**) A named query is a **query spec with holes**: the same `spec` that `POST /query` takes (`from`, `joins`, `where`, `group`, `select`, `orderBy`, `limit`, …), with `param` nodes where the caller's arguments go and `ifParam` nodes around the predicates that are optional. The validator and the binder that check an ad-hoc query check a definition at `schema/apply`, so a definition is refused with the same code, at the same member, as the ad-hoc query would be.

That is the BFF (backend-for-frontend) **minus the deployment unit**. A gateway that only shapes, filters, projects, and authorizes reads is a catalog entry reviewed like any other schema change.

Named **mutations** are the write-side mirror (insert / update / delete templates). They run with **invoker rights only** — there is no `SECURITY DEFINER` / `runAs`.

**Wire contract:** [HTTP API — Named queries](../reference/http-api.md#named-queries) (v2.5). **Limits:** [What a browser-tier read cannot do](browser-tier-read-limits.md).

---

## Start here

| I want to… | Go to |
|---|---|
| Author a named query in `aouda.schema.json` | [Schema](#schema) |
| Call it from TypeScript, C#, or curl | [Execute](#execute) |
| Collapse independent reads into one round trip | [Batch](#batch-one-snapshot) |
| Insert many rows in one call | [Batch insert (`batchParam`)](#batch-insert-batchparam) |
| Subscribe to live results | [Subscribe by name](#subscribe-by-name) |
| See what a definition may and may not hold | [What a definition may hold](#what-a-definition-may-hold) |
| Optional Args/Row types | [Types (optional codegen)](#types-optional-codegen) |
| Page with a total ("1–25 of 412") | [Paging, distinct, and count](#paging-distinct-and-count) |
| See what this surface cannot do | [Browser-tier read limits](browser-tier-read-limits.md) |
| Decide if this belongs in Aouda at all | [Division of responsibility](division-of-responsibility.md) |

<!-- #subscribe-by-hash and #pin-hashes-codegen redirected: subscribe is by name; codegen is optional types. -->

---

## Why this exists

An untrusted caller (a browser, a mobile app) must not compose an arbitrary query spec:

1. **Cost** — a five-way join or an unfiltered scan is unbounded.
2. **Schema coupling** — the UI is welded to physical column names (the PostgREST failure).
3. **Column exposure** — a statement's `where` scopes rows and partitions. The named query's `select` is the only column-level control.
4. **Review** — a query that can leak a tenant is a schema change, not a string in a SPA.

Trusted callers (Studio operators, a backend with `read` statements, on the **admin** listener) still have the ad-hoc query surface. Named queries are **required** on the [data-plane listener](direct-client-access.md).

### Performance: what is actually true

An extra hop inside a datacenter is sub-millisecond. **Do not adopt named queries to save that hop.**

The strong arguments:

| Argument | What it buys |
|---|---|
| **Composition** | A portfolio → positions → quotes waterfall becomes **one** named query with joins. |
| **Batch** | Independent panels (ten unrelated named queries) share **one HTTP request and one read snapshot**. |
| **Deployment** | Adding a field is a schema apply, not a redeploy of a 5 800-line gateway. |
| **Streaming** | Fan-out, gap signalling, and conflation live in the engine. A relay that copies every tick three times is pure loss **after** those features shipped. |

---

## Defaults

| Setting | Default | Notes |
|---|---|---|
| Identity of a definition | Unique name in `aouda.schema.json` | `^[A-Za-z][A-Za-z0-9_.]*$`. Same string on the wire, on disk, and in export. |
| Shape of a definition | `{ spec, params, count, orderByChoices, freshness, version, deprecatedAt, sunsetAt }` | `spec` is required and holds the query ([Schema](#schema)). A member of the retired form is `QUERY_FORM_RETIRED`; any other member is refused ([What an old definition gets](#what-an-old-definition-gets)) |
| Versioning | Explicit names | `quoteByTicker` and `quoteByTickerV2` are two entries. |
| Removal | Omit the name | Destructive `RemoveNamedQuery`. There is no `dropNamedQueries`. |
| `spec.select` | **Required** | A definition names its outputs: no default projection (`NAMED_QUERY_PROJECTION_REQUIRED`). A `select` item is `{ "expr": …, "as"? }`; a bare `colRef` is named by its column. |
| `spec.group` / `spec.having` | Optional | Checked at apply by the validator `/query` runs; a subscription refuses them ([HTTP API, named-query definition](../reference/http-api.md)). |
| A joined source's `filter` | Optional | `joins[i].source.filter` is ANDed with the caller's row security on the joined table. |
| `spec.limit` | Must be capped in the definition | An integer in `1..10000`, or a `param` node whose `params` entry declares a `max` in `1..10000`. Anything else is `NAMED_QUERY_UNCAPPED_LIMIT`. |
| A parameter's place | A literal, `limit` or `offset` | A `param` node never names a table, column or function ([browser-tier limits](browser-tier-read-limits.md#no-parameter-in-identifier-position)). |
| Identity as a parameter | Illegal | `NAMED_QUERY_IDENTITY_PARAM` at apply. |
| Persist-time cost | `1 + joinCount` | Caps: 3 joins, cost 8 (`NAMED_QUERY_TOO_MANY_JOINS` / `NAMED_QUERY_COST_EXCEEDED`). |
| Batch size | 32 | Envelope 400 if empty, over cap, or includes a mutation **name**. |
| Runtime registration | **Does not exist** | That is the GraphQL APQ trap. |
| Fail-safe freshness | Name has no `freshness` block | Primary-only + `readYourWrites`. See [Declared freshness](#declared-freshness). |

### Trade-away

Editing the body under the same name changes behaviour for every deployed frontend at apply time. That is deliberate — a consumer of "the current version" should get the current version. Coexistence, when you need it, is **two names** (`quoteByTicker` + `quoteByTickerV2`).

The mitigation is not a compatibility shim. It is a **review-time signal**: `schema diff` reports `UpdateNamedQuery` when the body under a name changes, plus the `V2` pattern. Nothing fails CI by itself: a reviewer reads it. See [Schema CI/CD](schema-cicd.md).

---

## Declared freshness

Optional `freshness` lives on the **named query**. A budget-only edit is `UpdateNamedQueryFreshness` in `schema diff`, not `UpdateNamedQuery`. Fail-safe (primary-only + `readYourWrites`) applies when that **name** has no `freshness` block.

Call sites may **tighten** (`?maxStalenessMs=500` on a 2 s named query). Loosening is 400 `FRESHNESS_LOOSENED`. A change that loosens a budget and one that tightens it are both `UpdateNamedQueryFreshness`; neither fails CI by itself.

There is no `?alias=` / header / body `alias`. Full contract, caveats, and SDK examples: [Freshness and replica consistency](freshness.md).

---

## Schema

Named queries live in `aouda.schema.json` next to tables. They are **per-database catalog objects**. Hub does not distribute them.

(**Query-3, next train**) A definition is `{ "spec", "params", "count", "orderByChoices", "freshness", "version", "deprecatedAt", "sunsetAt" }`. Only `spec` is required.

<!-- the form of golden: named-apply (spec, params, orderByChoices); the page's own tables and names -->
```json
{
  "$schema": "https://aouda.io/schema/v1.json",
  "database": "trading",
  "tables": {
    "EquityQuote": {
      "columns": {
        "id": { "type": "Int64", "primaryKey": 1 },
        "ticker": { "type": "String" },
        "bid": { "type": "Decimal", "precision": 18, "scale": 2 },
        "ask": { "type": "Decimal", "precision": 18, "scale": 2 },
        "internalSpread": { "type": "Decimal", "precision": 18, "scale": 2 },
        "asOf": { "type": "Timestamp" }
      }
    },
    "Position": {
      "columns": {
        "id": { "type": "Int64", "primaryKey": 1 },
        "accountId": { "type": "Int64" },
        "ticker": { "type": "String" },
        "qty": { "type": "Int64" }
      }
    }
  },
  "namedQueries": {
    "equity.quoteByTicker": {
      "spec": {
        "from": { "table": "EquityQuote" },
        "where": {
          "type": "call", "fn": "eq",
          "args": [{ "type": "colRef", "col": "ticker" }, { "type": "param", "name": "ticker" }]
        },
        "select": [
          { "expr": { "type": "colRef", "col": "ticker" } },
          { "expr": { "type": "colRef", "col": "bid" } },
          { "expr": { "type": "colRef", "col": "ask" } },
          { "expr": { "type": "colRef", "col": "asOf" } }
        ],
        "limit": 1
      },
      "params": {
        "ticker": { "required": true, "maxLength": 8 }
      },
      "version": "v1"
    },
    "equity.stockOverview": {
      "spec": {
        "from": { "table": "Position", "as": "p" },
        "joins": [
          {
            "type": "inner",
            "source": { "table": "EquityQuote", "as": "q" },
            "on": [{ "left": { "type": "colRef", "col": "ticker", "source": "p" },
                     "right": { "type": "colRef", "col": "ticker", "source": "q" } }]
          }
        ],
        "where": {
          "type": "call", "fn": "eq",
          "args": [{ "type": "colRef", "col": "accountId" }, { "type": "param", "name": "accountId" }]
        },
        "select": [
          { "expr": { "type": "colRef", "col": "ticker", "source": "p" } },
          { "expr": { "type": "colRef", "col": "qty" } },
          { "expr": { "type": "colRef", "col": "bid" } },
          { "expr": { "type": "colRef", "col": "ask" } }
        ],
        "limit": 500
      },
      "params": {
        "accountId": { "required": true }
      },
      "version": "v1"
    }
  },
  "namedMutations": {
    "equity.adjustQty": {
      "op": "update",
      "table": "Position",
      "limit": 1,
      "where": {
        "type": "call", "fn": "eq",
        "args": [{ "type": "colRef", "col": "id" }, { "type": "param", "name": "id" }]
      },
      "set": { "qty": { "param": "qty" } },
      "returning": ["id", "qty"],
      "params": {
        "id": { "required": true },
        "qty": { "required": true, "min": 0 }
      },
      "version": "v1"
    }
  }
}
```

Notes:

- **Apply runs the one validator and the one binder `/query` runs.** A definition is refused with the code `/query` would answer, and `path` points into the apply body: an unknown column is `COLUMN_NOT_FOUND`, a joined table that does not exist `TABLE_NOT_FOUND`, a name two sources share `QUERY_COLUMN_AMBIGUOUS`, a type that does not fit `QUERY_EXPR_TYPE`, join keys that do not compare `JOIN_KEY_TYPE_MISMATCH` (for example `/schema/namedQueries/<name>/spec/where/args/1`). Apply also binds each entry of `orderByChoices`, so a choice that names a missing column fails at apply, not at every execute. `NAMED_QUERY_COLUMN_INVALID` and `NAMED_QUERY_PROJECTION_STAR` are gone.
- **Outputs are named by the static schema.** A `select` item's `as` is its name; without `as` a bare `colRef` is named by its column. A joined definition therefore names an output `ticker`, not `Position.ticker`, and two sources that both have a column of the same name need an `as` (or a `source` that picks one). Column names are case-sensitive.
- `equity.stockOverview` does **not** select `internalSpread`. Column exposure is the projection. A later commit that adds `internalSpread` to `select` shows it to every caller who may execute the query, and **nothing but the review stops it**: `schema diff` reports it as `UpdateNamedQuery` ([Schema CI/CD](schema-cicd.md)).
- **A parameter is typed by where it stands**, as a literal is (`D-12`): `ticker` above is a `String` because it is compared with a `String` column. A value that does not fit is `NAMED_QUERY_BIND_FAILED` at `/args/<name>`. Declare `min` / `max` / `enum` / `maxLength` / `maxItems` / `required` on top. **`required` defaults to `true` when omitted**, except for a parameter an `ifParam` names and the parameter of `limit` / `offset` ([optional predicates](#optional-predicates-ifparam)): `"status": { "enum": […] }` alone is a required param when a plain `eq` uses it.
- A table needs no opt-in to be read by a named query, on either listener, and neither does a materialized-query result table. Who may run the definition is an `execute` statement; the removed opt-in member of a table is refused `SCHEMA_UNKNOWN_MEMBER`.
- **The `where` of the caller's `execute` statement scopes the definition's `from` table.** **A joined table is read as the definition wrote it** (**BL-1464, 0.16.0**): the caller's table statements play no part, so put the condition that matters on the primary table, or in the definition. `crossPartitionAccess` on a call is not carried to a joined table. For `anonymous` and sign-up principals the joined tables count: an unconditional `execute` that reaches a table other statements restrict is refused `AUTH_PUBLIC_UNRESTRICTED` ([Public reach](../auth/authorization.md#public-reach)).

### What a definition may hold

(**Query-3, next train**) The `Named` restrictions, generated from the code that enforces them. Everything else in a query spec is legal in a definition; the restrictions of the other surfaces (`Live`, `Maintainable`) are in the [HTTP API](../reference/http-api.md#named-queries).

<!-- generated: docs/generated/query-spec-restrictions.generated.md, the Named table -->
| Stage | Refused | Code |
|---|---|---|
| `joins` | at most 3 joins | `NAMED_QUERY_TOO_MANY_JOINS` |
| `select` | required: a definition names its outputs (no default projection) | `NAMED_QUERY_PROJECTION_REQUIRED` |
| `limit` | required: an integer in 1..10000, or a param whose declaration has a max in 1..10000 | `NAMED_QUERY_UNCAPPED_LIMIT` |
| `offset` | a param offset's declaration has a max (the largest skip) | `NAMED_QUERY_UNCAPPED_LIMIT` |
| `count` | only with one source, no group and no distinct (and, at apply, a covered partition key) | `NAMED_QUERY_COUNT_UNBOUNDED` |
| `orderByChoices` | at most 32 lists, no two equal | `NAMED_QUERY_ORDER_BY_CHOICES_INVALID` |
| `params` | no parameter named as an identity (userId, sub, …, or starting _aouda): a caller never chooses another principal | `NAMED_QUERY_IDENTITY_PARAM` |

A `spec` carries no `database` (the declaring one is meant), no `params` values and no `after`: the arguments bind the parameters, and the caller's `after` continues a page.

### What an old definition gets

(**Query-3, next train**) A definition in the earlier shape is refused at `schema/apply`, `400 QUERY_FORM_RETIRED`, naming the member, what replaces it and protocol 4, with a `path` into the apply body (`/schema/namedQueries/<name>/limit`). Nothing is stored. The retired members are `table`, `where`, `select`, `selectExpr`, `joins`, `orderBy`, `distinct`, `aggregates`, `groupBy`, `perKey`, `limit`, `offset` (all now inside `spec`), `limitParam` and `offsetParam` (now a `param` node in `spec.limit` / `spec.offset`) and a parameter's `serverTime` (now `now()` with `dateAdd`). The same holds for a `where` written as a `WhereClause` in a named mutation. A definition without `spec` is `INVALID_REQUEST`, at its `spec` member.

### Predicates in a definition

A predicate is an expression of type `Bool`, built from `call` nodes. The operator is the `fn` of the call: it is fixed in the definition and never a parameter. A function the server does not know is `SCHEMA_EXPR_UNKNOWN_FUNCTION` at `/…/fn` at apply, so a definition that could not execute is never stored.

| `fn` | Meaning | Arguments |
|------|---------|-----------|
| `eq` / `ne` | Equal / not equal | Two operands. `ignoreCase: true` on the call compares strings without case. |
| `gt` / `gte` / `lt` / `lte` | Ordering comparison | Two operands. |
| `in` / `nin` | Membership | The probe, then the list: literals, or one `param` bound to an array (non-empty, bounded by `maxItems`). `ignoreCase` over strings. |
| `like` | SQL `LIKE` pattern, **String** operands only | The value, then the pattern. `ignoreCase` over strings. |
| `isNull` / `isNotNull` | Null tests | One operand. |
| `and` / `or` / `not` | Logic, three-valued | Two or more / two or more / one. |

A comparison with a `null` **literal** is `QUERY_NULL_COMPARISON` (use `isNull`). `between` is not a function: write `gte` and `lte`. A comparison that meets a null value is UNKNOWN, as in SQL, and an unknown `where` does not keep the row.

**`like` semantics.** `%` matches any sequence of characters including none; `_` matches exactly one; `\` escapes `%`, `_`, or `\`. Matching is **ordinal and case-sensitive** — the same collation as `eq` on a String column — unless the call says `"ignoreCase": true`. A null column value never matches, not even `"%"`. A malformed pattern (a trailing lone `\`, or an escape of anything else) is a `400`. A `like` over a non-String operand is refused at apply. `like` does **not** satisfy the [partition-filter rule](browser-tier-read-limits.md), and it is a scan — there is no index acceleration for patterns.

The caller supplies the pattern, so wrap it on the way in and strip user-supplied wildcards if the search box should not expose them:

<!-- golden: where-like, with the pattern held in an ifParam (named-apply's shape) -->
```json
{ "type": "ifParam", "param": "keywords",
  "then": { "type": "call", "fn": "like",
            "args": [{ "type": "colRef", "col": "searchText" }, { "type": "param", "name": "keywords" }] } }
```

```ts
// The caller decides the pattern shape; the definition fixes the column and the function.
await client.namedQueries.execute("equity.stocks.screener", {
  keywords: `%${userInput.replace(/[%_\\]/g, "")}%`,
});
```

Apply:

```bash
aouda schema apply --file aouda.schema.json
```

Editing a definition **under the same name** changes behaviour for every caller at apply time (see [Trade-away](#trade-away)). Deprecate with `deprecatedAt` / `sunsetAt`; execute still returns 200 plus `warnings: [{ "code": "NAMED_QUERY_DEPRECATED", "name": "…", "sunsetAt": "…" }]`.

---

## Types (optional codegen)

`npx @aouda/client generate` and `aouda generate` emit `Args` / `Row` types only. They do **not** emit name const maps. A frontend that ignores codegen is fully functional — the identity is a string literal from the schema.

```ts
const { rows } = await client.namedQueries.execute("equity.quoteByTicker", { ticker: "AAPL" });
```

```csharp
await client.NamedQueries.ExecuteAsync("equity.quoteByTicker", args);
```

There is **no** `POST /named-queries/register`. Inventory is `GET …/schema/export`.

---

## Array columns (**BL-035, 0.9.0**)

(**BL-035, 0.9.0**) A named query may **select** an [array column](array-columns.md) (`{"expr": {"type": "colRef", "col": "Rates"}}`); the
result gives the array whole, in `types` as `"Double[]"`. It may not use one in `where`, `orderBy`, a group,
an aggregate (`count(col)` included), `distinct`, any other `select` expression, a join key or a `group.pick` key or order: that definition is **refused at `schema apply`** (`ARRAY_COLUMN_UNSUPPORTED`) — its entry is `Failed` with a reason starting `ARRAY_COLUMN_UNSUPPORTED:` — and the other definitions in the document still apply.
A named mutation may write an array column from a parameter or a literal (`upsert` and `update … set` replace the whole array), but
may not use one in its `where`, a `setExpr` or an `orderBy`, or give its parameter a `min` / `max` / `maxLength` / `enum`. See
[Array columns — what is refused](array-columns.md#what-is-refused-and-where).

## Paging, distinct, and count

(**Query-3, next train**) A definition pages with `spec.limit` and `spec.offset`, and a caller continues a page with `after`.

The paging and optional-predicate examples below run golden `named-apply`'s definition, `ordersByCustomer`, on the `shop` fixture (`orders`: `id`, `customerId`, `status`, `amount`, `placedAt`). It is the body of `POST /api/databases/shop/schema/apply`; the same object is the entry `namedQueries.ordersByCustomer` of a schema file.

<!-- golden: named-apply -->
```json
{
  "schema": {
    "namedQueries": {
      "ordersByCustomer": {
        "spec": {
          "from": {"table": "orders"},
          "where": { "type": "call", "fn": "and", "args": [
            {"type": "call", "fn": "eq", "args": [{"type": "colRef", "col": "customerId"}, {"type": "param", "name": "cid"}]},
            {"type": "ifParam", "param": "status", "then": {"type": "call", "fn": "eq", "args": [{"type": "colRef", "col": "status"}, {"type": "param", "name": "status"}]}}
          ] },
          "select": [
            {"expr": {"type": "colRef", "col": "id"}},
            {"expr": {"type": "colRef", "col": "amount"}},
            {"expr": {"type": "colRef", "col": "placedAt"}}
          ],
          "orderBy": [{"expr": {"type": "colRef", "col": "placedAt"}, "descending": true}],
          "limit": {"type": "param", "name": "pageSize"}
        },
        "params": {
          "cid": {"required": true},
          "status": {"enum": ["paid", "open", "cancelled"]},
          "pageSize": {"min": 1, "max": 2}
        },
        "orderByChoices": [
          [{"expr": {"type": "colRef", "col": "placedAt"}, "descending": true}],
          [{"expr": {"type": "colRef", "col": "amount"}, "descending": true}]
        ]
      }
    }
  },
  "options": { "dryRun": false }
}
```

**`limit` and `offset` as parameters.** Every named query needs a cap on `spec.limit` (`NAMED_QUERY_UNCAPPED_LIMIT` at apply): an integer in `1..10000`, or a `param` node whose `params` entry declares a `max` in `1..10000`. The `max` is the cap; the caller may send a smaller page size, and a value outside `min..max` (or `1..max`) is `NAMED_QUERY_BIND_FAILED` at `/args/<name>`. **An unbound `limit` parameter is its declared `max`.** `spec.offset` is likewise an integer or a `param` node, and its `max` is the largest skip; **an unbound `offset` parameter is `0`** (the first page), not the cap. An argument typed wrongly (a page size sent as text) is `NAMED_QUERY_BIND_FAILED` too: an argument is typed by where its parameter stands. A non-zero offset, a fixed one or a bound one, **disqualifies subscribe** (`QUERY_STAGE_NOT_SUBSCRIBABLE`); HTTP execute still pages.

<!-- the fixture of the browser-tier example: examples/p40-browser-tier/aouda.schema.json, listings.screener (limit and offset as params) -->
```json
"limit": { "type": "param", "name": "pageSize" },
"offset": { "type": "param", "name": "pageOffset" }
```

with, in the definition's `params`:

```json
"pageSize":   { "required": false, "min": 1, "max": 25 },
"pageOffset": { "required": false, "min": 0, "max": 1000 }
```

**Cursor paging.** A definition with an `orderBy` that may page answers a page that has more rows after it with `nextCursor`. Send it back as `after`, with the same `args` and the same `orderByIndex`, for the next page. `after` is a member of the execute body and of a batch item, never of the definition; a cursor is bound to the query, its definition and the caller, so one from another query, another version of the definition, another principal or `/query` is `QUERY_CURSOR_INVALID` at `/after`. A definition that fixes an `offset` skips it on the first page only: with `after` the cursor already lies past it. A definition whose order cannot page (no `orderBy`) refuses `after` with `QUERY_STAGE_INVALID`, and a page of it cut by the limit carries the warning `QUERY_PAGE_CUT` instead of a cursor. A named query takes no cursor mode of its own: every ordered definition that may page can.

<!-- golden: named-execute-page-1 (setup named-apply): the first page, pageSize 1 -->
```json
{ "args": { "cid": 1, "pageSize": 1 } }
```

<!-- golden: named-execute-page-1, the answer, cut down -->
```json
{
  "columns": ["id", "amount", "placedAt"],
  "types": ["Int64", "Decimal(18,2)", "Timestamp"],
  "data": [[102], ["80.50"], ["2026-11-30T15:30:00Z"]],
  "rowCount": 1,
  "nextCursor": "<cursor>"
}
```

<!-- golden: named-execute-page-2: the next page -->
```json
{ "args": { "cid": 1, "pageSize": 1 }, "after": "<cursor:named-execute-page-1>" }
```

**`count: true`.** The response includes `totalMatches` (HTTP; omitted when the definition has no `count`) so a footer can render "1–25 of 412" from one round trip. It is the number of rows the bound spec matches before its page, so it is **the same on every page**: it ignores `limit`, `offset` and `after`, and it is taken by the same read as the page, over the same snapshot, so the total and the rows always agree (**ColumnarRead, 0.3.0**). Subscribe snapshots set `total_matches` on `snapshot_complete`. Apply rejects a count whose cost is not bounded (`NAMED_QUERY_COUNT_UNBOUNDED`): more than one source (a join), a `group`, `distinct`, or a partitioned table whose `where` does not cover every partition key with a **required** `eq` / `in`. `POST …/query/count` is retired (`404 QUERY_FORM_RETIRED`); use `count: true`.

**`distinct: true`.** Exists, over the `select` outputs. A subscription refuses it. It meets the partition-filter rule like any read: `eq` / `in` on every partition-key column (the key-only exception of earlier releases is gone; **Query-3, next train**). It is answered on the scan, which skips row groups from their statistics and answers those the filter selects whole from them. Full rule: [browser-tier read limits](browser-tier-read-limits.md#partition-filter-rule).

---

## Optional predicates (`ifParam`)
<a id="optional-predicates-whenparampresent"></a>


(**Query-3, next train**) Wrap a conjunct of the `where` in an `ifParam` node to make it **skip entirely** when the caller leaves that argument out: `{"type": "ifParam", "param": "sector", "then": <predicate>}` is the predicate when `sector` is bound and TRUE when it is not. An argument is unbound when it is absent from `args` or sent as JSON `null`; an empty string or an empty array is bound.

<!-- the fixture of the browser-tier example: listings.screener's where, params (examples/p40-browser-tier/aouda.schema.json); the form of golden named-apply's ifParam -->
```json
"listings.screener": {
  "spec": {
    "from": { "table": "listings" },
    "where": { "type": "call", "fn": "and", "args": [
      { "type": "ifParam", "param": "currency", "then": { "type": "call", "fn": "in", "args": [{ "type": "colRef", "col": "currency" }, { "type": "param", "name": "currency" }] } },
      { "type": "ifParam", "param": "sector",   "then": { "type": "call", "fn": "eq", "args": [{ "type": "colRef", "col": "sector" }, { "type": "param", "name": "sector" }] } },
      { "type": "ifParam", "param": "minMcap",  "then": { "type": "call", "fn": "gte", "args": [{ "type": "colRef", "col": "mcap" }, { "type": "param", "name": "minMcap" }] } }
    ] },
    "select": [
      { "expr": { "type": "colRef", "col": "ticker" } },
      { "expr": { "type": "colRef", "col": "currency" } },
      { "expr": { "type": "colRef", "col": "sector" } },
      { "expr": { "type": "colRef", "col": "mcap" } }
    ],
    "orderBy": [{ "expr": { "type": "colRef", "col": "ticker" }, "descending": false }],
    "limit": { "type": "param", "name": "pageSize" }
  },
  "count": true,
  "params": {
    "currency": { "required": false },
    "sector":   { "required": false, "maxLength": 64 },
    "minMcap":  { "required": false },
    "pageSize": { "required": false, "min": 1, "max": 25 }
  }
}
```

Calling with `{}` returns all rows (no predicate applied). Calling with `{ "sector": "Tech" }` applies only the sector filter. A batch of two calls of `ordersByCustomer` — one with `"status": "open"`, one without — is golden `named-batch`.

Rules:

- An `ifParam` stands only as a **conjunct**: the whole `where` (or a source's `filter`, or `having`), or a direct argument of an `and` that is itself in a conjunct position. Under `or`, `not`, a `conditional`, in a join's `on` or in a `select` it would widen the read, so apply refuses it `NAMED_QUERY_OPTIONAL_PREDICATE_INVALID` at the `ifParam` (golden `refuse-if-param-under-or`). Outside a named definition (an ad-hoc `/query`, a subscription's `spec`) it is refused the same way (golden `refuse-if-param-ad-hoc`).
- **`required`.** A parameter an `ifParam` names, and the parameter of `limit` / `offset`, is optional when `required` is omitted; every other parameter is **required** when `required` is omitted (an `enum` / `min` / `max` / `maxLength` alone does not make a parameter optional). An `ifParam` over a parameter declared `"required": true` is `NAMED_QUERY_OPTIONAL_PREDICATE_INVALID`. Write `"required": false` explicitly to say what you mean.
- **Without an `ifParam`.** An omitted optional argument that is a direct operand of `eq` / `ne` binds as `isNull` / `isNotNull` of the other operand. Anywhere else (`gt`, `gte`, `lt`, `lte`, `in`, `nin`, `like`, an operand of arithmetic) the omission is `NAMED_QUERY_PARAM_REQUIRED` at `/args/<name>`. A required parameter that is missing is the same code.
- A comparison under an `ifParam`, or of an optional parameter, **never** counts as partition-key coverage for `count: true` (or for the partition-filter rule). The table must be unpartitioned, or every partition key must be covered by a required `eq` / `in`.
- The `ifParam` is for a named **query** and a named **mutation**: [a mutation's `where`](#named-mutations) takes the same node, and it is `NAMED_MUTATION_BIND_FAILED` when every conjunct of a `where` is unbound (nothing would be selected).

---

## Server time (`now()`)
<a id="server-time-bounds-servertime-parameters"></a>


(**NativeClients, 0.4.0**; **Query-3, next train**)

A definition reads the server's UTC clock with `now()` and moves it with `dateAdd`. It is how a read asks "seen in the last 75 seconds" against one clock — the server's — instead of each device's. A `param` declared `serverTime` is gone (`QUERY_FORM_RETIRED`, naming `now()` with `dateAdd`):

<!-- the form of golden refuse-not-subscribable-now (now() with no arguments) and ADR 0076 D-12 (dateAdd over now()); the page's own table -->
```json
"connect.presence.online": {
  "spec": {
    "from": { "table": "Presence" },
    "where": { "type": "call", "fn": "gt", "args": [
      { "type": "colRef", "col": "LastHeartbeat" },
      { "type": "call", "fn": "dateAdd", "args": [
        { "type": "call", "fn": "now", "args": [] },
        { "type": "literal", "value": -75 },
        { "type": "literal", "value": "second" }
      ] }
    ] },
    "select": [
      { "expr": { "type": "colRef", "col": "UserId" } },
      { "expr": { "type": "colRef", "col": "State" } },
      { "expr": { "type": "colRef", "col": "LastHeartbeat" } }
    ],
    "limit": 500
  }
}
```

- **`now()` is read once per query**, at plan time, so a batch and a page each see one instant.
- **One-shot reads only**: execute, batch, `count` and aggregate definitions. **A subscription refuses** the query with `QUERY_STAGE_NOT_SUBSCRIBABLE` (stage `now()`, at `/name`) — a row would leave the result because time passed, with no write to report, which is a timer, not a predicate. Subscribe to the table's query without the bound and judge the lease on the client (below), or execute the bounded query on an interval. A materialized query cannot use `now()` either (`QUERY_SHAPE_NOT_MAINTAINABLE`).
- **The caller cannot supply it.** `now()` takes no argument and there is no parameter for it; `args` names only declared parameters.
- **Whose clock.** The node that answers the read binds the clock, and stamps are the primary's clock — a read served by a
  secondary compares the secondary's clock with the primary's stamps, so their skew shifts the lease window. Read leases from the
  primary, or allow for the skew.
- **Pairs with a server-time stamp.** With `LastHeartbeat` declared `derived: { "serverTime": "write" }`
  ([insert transforms](insert-transforms.md#server-time-stamp-servertime)), both
  sides of the comparison are the server's clock.

**Judging a lease on the client.** A subscription delivers the rows; whether a lease has lapsed is a comparison with now.
Use the server's now: every HTTP response carries a `Date` header, readable cross-origin, and both SDKs keep the offset —
`client.serverClockOffsetMs` / `client.serverNow()` in TypeScript, `ServerClockOffset` / `ServerNow()` in C# — good to
about a second.

## Bounded sort choices (`orderByChoices` / `orderByIndex`)

Declare a list of allowed sort permutations in the definition. The caller picks one by index in the execute or subscribe request. (**Query-3, next train**) Each choice is a list of `OrderItem`s (`{ "expr": …, "descending"? }`), as `spec.orderBy` is; at most 32 lists, no two equal (`NAMED_QUERY_ORDER_BY_CHOICES_INVALID`). A choice is bound at apply, so one that names a missing column is refused there.

<!-- the fixture of the browser-tier example: gainers.top (examples/p40-browser-tier/aouda.schema.json) -->
```json
"gainers.top": {
  "spec": {
    "from": { "table": "bars_with_change" },
    "select": [
      { "expr": { "type": "colRef", "col": "ticker" } },
      { "expr": { "type": "colRef", "col": "open" } },
      { "expr": { "type": "colRef", "col": "close" } },
      { "expr": { "type": "colRef", "col": "changePct" } }
    ],
    "orderBy": [{ "expr": { "type": "colRef", "col": "changePct" }, "descending": true }],
    "limit": 20
  },
  "orderByChoices": [
    [{ "expr": { "type": "colRef", "col": "changePct" }, "descending": true }],
    [{ "expr": { "type": "colRef", "col": "ticker" }, "descending": false }]
  ],
  "params": {}
}
```

**Execute with the second sort (index 1):**

```json
{ "args": {}, "orderByIndex": 1 }
```

The chosen list **replaces** `spec.orderBy` (it is not appended to it). Omitting `orderByIndex` uses `spec.orderBy`. An index outside `[0, len(orderByChoices) - 1]`, or any index on a definition with no choices, is `NAMED_QUERY_ORDER_BY_INDEX` at `/orderByIndex` (golden `refuse-named-order-by-index`). `orderByIndex` works the same way in the batch envelope and in subscribe.

An `orderBy` key may be any expression of a sortable type ([ordering by an expression](browser-tier-read-limits.md#ordering-by-an-expression)), but only the definition writes it: the caller sends an index, never an expression.

---

## Execute

`POST /api/databases/{db}/named-queries/{name}/query`

Body is `{ "args": { … }, "orderByIndex"?, "after"?, "crossPartitionAccess"? }` (**Query-3, next train**). No `database` field (the path already has it), and no query: the definition is the query. `args` binds the definition's parameters; an argument name matches its parameter without regard to case, and a refusal names the key the caller wrote (`/args/CID`). `orderByIndex` picks one of the definition's [sort choices](#bounded-sort-choices-orderbychoices--orderbyindex), `after` is the previous page's `nextCursor` ([paging](#paging-distinct-and-count)), and `crossPartitionAccess` is [the admin listener's per-call waiver](#crosspartitionaccess-per-call).

### HTTP

```bash
# Data-plane listener. With no Authorization header the call acts as `anonymous`.
# $AOUDA_TOKEN is a signed-in user's session (or a key) whose statements `execute` this query.
curl -s -X POST \
  -H "Authorization: Bearer $AOUDA_TOKEN" \
  -H "Content-Type: application/json" \
  http://localhost:5434/api/databases/trading/named-queries/equity.quoteByTicker/query \
  -d '{"args":{"ticker":"AAPL"}}'
```

Success looks like any other query result: column arrays (`columns`, `types`, `data`, `rowCount`), plus `totalMatches` when the definition declares `count` and `nextCursor` when more rows follow a page that may be continued (**Query-3, next train**). `types` name an output's static type (`Decimal(18,2)`, `Timestamp`); a decimal's value is a string at its scale and a `Timestamp` is ISO text in UTC (golden `named-execute`). (**Lead S12, 0.6.0**) There is no `format` parameter any more; `?format=` is refused `400 INVALID_FORMAT`. Unknown name → `404 NAMED_QUERY_NOT_FOUND`. On the **data-plane listener**, a caller with no `execute` statement for this name (`anonymous` included) gets the **same** 404 — not 401/403 — so names are not enumerable. The **admin listener** still returns 401 (`AUTH_CREDENTIAL_MISSING`) / 403 (`AUTH_POLICY_DENIED`).

<!-- golden: named-execute (setup named-apply); request {"args":{"cid":1}}, answer cut down -->
```json
{
  "columns": ["id", "amount", "placedAt"],
  "types": ["Int64", "Decimal(18,2)", "Timestamp"],
  "data": [[102, 101], ["80.50", "120.00"], ["2026-11-30T15:30:00Z", "2026-11-24T09:00:00Z"]],
  "rowCount": 2
}
```

An unbound `pageSize` here is its declared `max`, 2: the definition's own cap is the page size when the caller sends none. A required argument left out is `400 NAMED_QUERY_PARAM_REQUIRED` at `/args/cid` (golden `refuse-named-param-required`); an argument outside its declaration is `400 NAMED_QUERY_BIND_FAILED` at `/args/status` (golden `refuse-named-bind-failed`); an unknown name is `404 NAMED_QUERY_NOT_FOUND` (golden `refuse-named-not-found`).

**Permission (BL-1464, 0.16.0).** The caller needs a statement with the action `execute` on `<db>/query/<name>`, or `<db>/query/*` (a named mutation: `<db>/mutation/<name>`). Table `read` / `write` do not run an artifact, and an `execute` statement gives no table access. Of the built-in roles, `reader` may execute every named query, `writer` every named query and mutation, `admin` everything; a principal with no role and no statement may execute none. See [Execute](../auth/authorization.md#execute). Bind failure → `400 NAMED_QUERY_BIND_FAILED` (or `NAMED_QUERY_PARAM_REQUIRED`), each with a `path` into the request body, **before** the engine runs.

### TypeScript (`@aouda/client`)

```typescript
import { AoudaClient } from "@aouda/client";

const client = new AoudaClient({
  serverUrl: "https://data.example.com", // data-plane listener
  database: "trading",
  // no apiKey: a browser holds no key
});
await client.connect();
// until a user signs in, calls act as `anonymous`; then they carry the user's session — do not put identity in args
await client.auth.signIn("trader@example.com", password);

const { rows } = await client.namedQueries.execute("equity.quoteByTicker", {
  ticker: "AAPL",
});
```

### C# (`Aouda.Client`)

```csharp
using Aouda.Client;
using Aouda.Client.Auth;

var client = new AoudaClient(new AoudaClientOptions
{
    ServerUrl = "https://data.example.com",
    DatabaseName = "trading",
    Credential = AoudaCredential.SignIn("trader@example.com", password), // or AoudaCredential.Key(...)
});

var result = await client.NamedQueries.ExecuteAsync(
    "equity.quoteByTicker",
    new Dictionary<string, object?> { ["ticker"] = "AAPL" });
```

Empty or whitespace name throws locally on both SDKs.

On the data-plane, `POST …/query` (ad-hoc) is **404** for every credential. Service keys that need ad-hoc use the admin listener, where the same query is a `QuerySpec` ([HTTP API](../reference/http-api.md)).

---

## Batch (one snapshot)

`POST /api/databases/{db}/named-queries/batch`

A dashboard of independent panels should not issue N sequential executes. A batch of N **names** returns N **positional** results from **one** read snapshot. Cap **32**. (**Query-3, next train**) Each item is `{ "name", "args"?, "orderByIndex"?, "crossPartitionAccess"?, "after"? }`, and a slot is a full answer.

<!-- golden: named-batch (setup named-apply): two calls of one definition; the second binds the status ifParam -->
```json
{
  "queries": [
    { "name": "ordersByCustomer", "args": { "cid": 3 } },
    { "name": "ordersByCustomer", "args": { "cid": 3, "status": "open" } }
  ]
}
```

HTTP **200** means the envelope was accepted. Each slot is the answer of that query, with its own `nextCursor` when it has a next page (pass it back as that item's `after`), or `{ "code", "error", "path" }`: a missing name, a name the caller may not execute, or a bind failure is that slot's `code`, and its `path` is rooted at the body (`/queries/1/args/status`). One `token` covers the batch.

<!-- golden: named-batch, the answer's form; the decimal values as every answer writes them (strings at their scale, as golden named-execute) -->
```json
{
  "results": [
    { "columns": ["id", "amount", "placedAt"], "types": ["Int64", "Decimal(18,2)", "Timestamp"],
      "data": [[107, 104], ["33.25", "200.00"], ["2026-12-01T06:00:00Z", "2026-11-29T23:59:00Z"]], "rowCount": 2 },
    { "columns": ["id", "amount", "placedAt"], "types": ["Int64", "Decimal(18,2)", "Timestamp"],
      "data": [[107], ["33.25"], ["2026-12-01T06:00:00Z"]], "rowCount": 1 }
  ],
  "token": "<token>"
}
```

Envelope **400** (no `results`): empty array (`NAMED_QUERY_BATCH_EMPTY`, at `/queries`; golden `refuse-named-batch-empty`), more than 32 elements, or a **named-mutation** name (`NAMED_QUERY_BATCH_MUTATION`).

**Permission (BL-1417, 0.12.0).** The route needs a credential (a key or a session), and nothing else: `anonymous` cannot run a batch, whatever it may `execute` one at a time. With no credential the whole request is the masked `404 NAMED_QUERY_NOT_FOUND` on the data-plane listener and `401 AUTH_CREDENTIAL_MISSING` on admin, so before sign-in a page executes its queries one by one. Each slot is checked for its own `execute` statement; a slot the caller may not execute is that slot's `NAMED_QUERY_NOT_FOUND`, exactly like an unknown name, on both listeners. A caller who may execute none of the slots therefore gets HTTP 200 with every slot masked, where before 0.12.0 a caller holding only table rights got a route-level 403. (**BL-1417 review, 0.13.0**) In that case the envelope carries `"token": ""`, not a live consistency token.

```typescript
const slots = await client.namedQueries.batch([
  { name: "equity.quoteByTicker", args: { ticker: "AAPL" } },
  { name: "equity.stockOverview", args: { accountId: 42 } },
]);

for (const slot of slots) {
  if (slot.isError) {
    console.error(slot.code, slot.error);
    continue;
  }
  console.log(slot.result!.rows);
}
```

```csharp
var slots = await client.NamedQueries.BatchAsync(new[]
{
    new NamedQueryBatchInput("equity.quoteByTicker", new Dictionary<string, object?> { ["ticker"] = "AAPL" }),
    new NamedQueryBatchInput("equity.stockOverview", new Dictionary<string, object?> { ["accountId"] = 42L }),
});
```

Two sequential single executes under a concurrent writer **may disagree**. The batch must not — that is the correctness upgrade, not only a latency one.

**Composition vs batch:** if panel B's filter is a column from panel A, write **one** named query with joins (composition). Use batch only for **independent** work.

---

## Subscribe by name

On the data-plane, WebSocket `subscribe` **requires** `"name"` (and optional `args`): a subscribe with a `spec` instead of a name, or with neither, is `NAMED_QUERY_SUBSCRIBE_REQUIRED` there. The members of the subscribe message and the stream that follows it are in [Real-time streaming](real-time.md); this section is about what a *definition* must hold to be subscribed and what the subscriber gets of it.

### The message and the answer

(**Query-3, next train**) A named subscription is the `subscribe` message with `name` and `args` and **no `spec`**: the definition is the spec. Its members:

| Member | Meaning |
|---|---|
| `type`, `id` | `"subscribe"`, and the client's id for the subscription (echoed on every message it gets) |
| `name`, `args` | The definition's name and its arguments, bound as an execute binds them (a refused argument is the binder's code — `NAMED_QUERY_BIND_FAILED`, `NAMED_QUERY_PARAM_REQUIRED`, … — at `/args/<name>`) |
| `orderByIndex` | 0-based index into the definition's `orderByChoices`, as in execute; it shapes the snapshot's order |
| `conflate` | `{key?, interval_ms, collapse_inserts?}`: opt-in keyed conflation ([below](#conflation)) |
| `cross_partition_access` | The caller's waiver of the partition-filter guard, **admin listener only**; the data-plane listener ignores it ([browser-tier read limits](browser-tier-read-limits.md#crosspartitionaccess-on-the-data-plane-listener)) |
| `at_least`, `wait_ms`, `on_exceeded` | Freshness, as for a table subscription |
| `resume_from`, `resume_stream` | A resume point; see [Real-time streaming](real-time.md) |

<!-- golden: subscribe-named (setup named-apply) -->
```json
{
  "type": "subscribe",
  "id": "s2",
  "name": "ordersByCustomer",
  "args": { "cid": 3 }
}
```

The answer is a `snapshot` of the definition's rows — its `select`, in its `orderBy` (or the chosen `orderByChoices` entry), cut at its `limit`, with an **unbound `limit` parameter being its declared `max`** (here `pageSize`'s 2) — and a `snapshot_complete`. A `snapshot` carries `columns` and `data` (one array per column) in the answer's value forms: a decimal is a string at its scale, a `Timestamp` is ISO text in UTC.

<!-- golden: subscribe-named, the answer (snapshot_complete's version, token and stream omitted) -->
```json
[
  {
    "type": "snapshot",
    "id": "s2",
    "columns": ["id", "amount", "placedAt"],
    "data": [
      [107, 104],
      ["33.25", "200.00"],
      ["2026-12-01T06:00:00Z", "2026-11-29T23:59:00Z"]
    ]
  },
  { "type": "snapshot_complete", "id": "s2", "row_count": 2 }
]
```

`snapshot_complete` also carries, when they apply:

- **`total_matches`** — the number of rows the bound spec matches before its page, when the definition declared `count: true` (it ignores `limit`; the same number `totalMatches` is on HTTP). A definition with no `count` omits it.
- **`warnings`** — for example `NAMED_QUERY_DEPRECATED` for a deprecated name (the subscribe still succeeds; the SDKs raise their named-artifact warning sink once), and `CONFLATE_NOOP` (below).

After the snapshot, a `change` message follows each insert, update or delete of a row the subscription holds. **A `change`'s `row` and `prev` hold only the definition's declared `select`**, and a definition whose `select` computes an expression (`upper(name)`, `amount * 2`) subscribes: the computed value is delivered on **every** change, evaluated for that change's row.

The server conjoins the definition's own `where` with the `where` of the caller's `execute` statements into one membership predicate at subscribe time, and every `change`, a resume's replay included, is judged by it. A change to the definition, applied while a subscription is open, does not change that subscription. A permission-version bump re-keys the fan-out bucket; revoked rows stop within one event.

### What a definition must be to subscribe (`Live`)

(**Query-3, next train**) A definition is held to the [`Live` restriction](browser-tier-read-limits.md#generated-from-the-validators), the same list a table subscription's `spec` is: `joins`, `group`, `having`, `distinct`, a non-zero `offset` (a fixed one or a bound one), `after` and `now()` are refused **`QUERY_STAGE_NOT_SUBSCRIBABLE` at `/name`**, naming the stage. HTTP execute of those still works; only the live path is restricted. For an aggregate, subscribe to a [materialized query](materialized.md#subscribing-to-a-result) and name it in a definition or a table subscription instead.

Other refusals of a subscribe by name, each a stream `error` message with a code and a `path`:

| Message | Code, `path` | Golden |
|---|---|---|
| `name` and `spec` together | `NAMED_QUERY_SUBSCRIBE_FILTER` at `/spec` — a named subscription takes no spec: send `name` and `args` only | `refuse-named-subscribe-filter` |
| `name` of a named **mutation** | `NAMED_QUERY_SUBSCRIBE_MUTATION` at `/name` | `refuse-named-subscribe-mutation` |
| neither `name` nor `spec` (admin listener) | `INVALID_REQUEST` at `""` | `refuse-subscribe-no-target` |
| `target` (the retired table member) | `QUERY_FORM_RETIRED` at `/target`, naming `spec` | `refuse-form-retired-subscribe-target` |

<!-- golden: refuse-named-subscribe-filter -->
```json
{
  "type": "error",
  "id": "s5",
  "code": "NAMED_QUERY_SUBSCRIBE_FILTER",
  "message": "A named subscription takes no spec: send name and args only.",
  "path": "/spec"
}
```

The codes `NAMED_QUERY_SUBSCRIBE_UNSUPPORTED`, `NAMED_QUERY_SUBSCRIBE_TARGET` and `NAMED_QUERY_SERVER_TIME_NOT_SUBSCRIBABLE` are gone: the first is `QUERY_STAGE_NOT_SUBSCRIBABLE`, the second `QUERY_FORM_RETIRED` or `INVALID_REQUEST`, the third `QUERY_STAGE_NOT_SUBSCRIBABLE` (stage `now()`).

### Conflation

`conflate` is opt-in: with none, every event is delivered. `key` names the columns that identify a row (default: the table's primary key, **required** when it has none; an [array column](array-columns.md) is `ARRAY_COLUMN_UNSUPPORTED`), `interval_ms` is the flush interval (1 to 60 000), and `collapse_inserts: true` holds matching inserts latest-wins per key (the delivered `op` stays `"insert"`).

`conflate` holds only a value `update` visible before **and** after. On an insert-only tick table it does **not** reduce the event rate: set `"collapse_inserts": true` in the conflate object, or point at a latest-per-key materialized query, whose result table updates in place (its changes are `update`s with `prev`). `snapshot_complete.warnings` carries `CONFLATE_NOOP` when the conflate key is not the table's primary key. See [browser-tier read limits](browser-tier-read-limits.md#conflate-is-a-no-op-on-insert-only-streams).

<!-- subscribe-named with the conflate member (ConflateOptions: key, interval_ms, collapse_inserts) -->
```json
{
  "type": "subscribe",
  "id": "lp",
  "name": "quotes.lastPrice",
  "args": { "tickers": ["AAPL"], "source": "nasdaq" },
  "conflate": { "key": ["ticker"], "interval_ms": 100, "collapse_inserts": true }
}
```

### From the SDKs

Both clients expose this directly: you do not hand-roll the frames. `namedQueries.subscribe` returns the **same** subscription object as a table subscribe, so snapshot paging, `gap` to `resume_from`, reconnect, `re_auth`, and `SLOW_CONSUMER` recovery are the paths you already have. Every resend carries the same `name` and `args`; the notices a table subscription gets (`truncated`, `loaded`, `ended`) are the same, and on `ended` the SDK subscribes again with a fresh snapshot ([Real-time streaming](real-time.md)).

```typescript
const sub = client.namedQueries.subscribe<ByTickerRow>(
  "equity.quoteByTicker",
  { ticker: "AAPL" },
  {
    conflate: { key: ["ticker"], interval_ms: 100 },
    orderByIndex: 0,                                   // an orderByChoices entry, if the definition declares them
    onSnapshot: (rows, version) => grid.reset(rows, version),
    onChange: (event) => grid.apply(event),            // event.op: insert | update | delete
    onError: (error) => console.error(error),
  }
);
// later
await sub.unsubscribe();
```

```csharp
await foreach (var evt in client.NamedQueries.SubscribeAsync(
    "equity.quoteByTicker",
    new Dictionary<string, object?> { ["ticker"] = "AAPL" },
    new SubscribeOptions { Conflate = new ConflateOptions(["ticker"], 100) },
    ct))
{
    if (evt.IsSnapshot) { /* current match */ }
    else { /* insert | update | delete */ }
}
```

Endpoint: `wss://{host}/api/databases/{db}/ws`. Snapshot paging, `snapshot_complete`, `gap`, and `re_auth` are in the [HTTP API WebSocket section](../reference/http-api.md#websocket-streaming-protocol) and [Real-time streaming](real-time.md).

Notes that bite:

- **Send no query with a name.** The predicate is the definition plus your `args`; there is no client-side filter on a named subscription (`NAMED_QUERY_SUBSCRIBE_FILTER`). A `client.query(t)…subscribe(…)` sends its own `spec` and works on the **admin** listener only: it is refused on the data-plane.
- An empty or whitespace name throws before anything is sent.
- `conflate` on an insert-only stream is a no-op (see above).

---

## Named mutations

```bash
# Browser-tier JWT on the data-plane. Service keys that mutate via named artifacts
# may use either listener; ad-hoc insert still requires admin.
curl -s -X POST \
  -H "Authorization: Bearer $JWT" \
  -H "Content-Type: application/json" \
  http://localhost:5434/api/databases/trading/named-mutations/equity.adjustQty/execute \
  -d '{"args":{"id":1,"qty":10}}'
```

```typescript
await client.namedMutations.execute("equity.adjustQty", { id: 1, qty: 10 });
```

Response uses the existing mutation counts (`rowsInserted` / `rowsUpdated` / `rowsDeleted`) plus optional `RETURNING` rows. Mutations are **not** allowed in the read batch.

**`returning` on `insert` and `upsert`** (**NativeClients, 0.4.0**; BL-639 — accepted and ignored before). The declared
columns of the rows **written**, under `rows`, as `update` / `delete` return them: an insert's rows in request order, with
their server-computed values (stamps, derived columns, generated ids); an upsert's **one row per key** — the row that won
(the batch's last row for a repeated key), as stored, so an `insert` stamp of an existing key is the stored one, not this
write's. A write that would return more than `MaxReturningRows` rows fails before writing with
`NAMED_MUTATION_RETURNING_OVERFLOW`.

### Choosing `op`

| `op` | Shape | Requires | Result fields |
|---|---|---|---|
| `insert` | row template in `values` | — | `rowsInserted`, `generatedValues`, `RETURNING` rows (**NativeClients, 0.4.0**) |
| `upsert` *(**BL-637, 0.1.37**)* | row template in `values` | the table declares a **primary key** | `rowsInserted`, `rowsUpdated`, `generatedValues`, `RETURNING` rows (**NativeClients, 0.4.0**) |
| `update` | `where` + `set` / `setExpr` | non-empty `where` | `rowsUpdated`, `RETURNING` rows |
| `delete` | `where` (and optionally `orderBy`) | explicit `limit` cap | `rowsDeleted`, `RETURNING` rows |

### `where` and `orderBy` of a mutation (**Query-3, next train**)

A mutation's `where` is an **expression of type `Bool`** over its own table, in the same `call` form as a query's: `{"type": "call", "fn": "eq", "args": [{"type": "colRef", "col": "id"}, {"type": "param", "name": "id"}]}` (golden `write-where` shows the form on the write route). A column reference names no source (`QUERY_SOURCE_NOT_IN_SCOPE`), and a `param` is legal here and in a named mutation only. An `orderBy` is a list of `OrderItem`s, `{ "expr": {"type": "colRef", "col": "amount"}, "descending": true }`, which says which rows a `delete` with a `limit` takes first; an item's `expr` is a plain `colRef` (no parameter, no computed key), and an empty list is refused. The `WhereClause` form (`{"and": [{"column", "op", "value"}]}`) and `orderBy[].column` are retired: a declaration written in them is refused `QUERY_FORM_RETIRED` at the member, and a stored mutation of the earlier shape is refused when the server loads it, naming the file.

An `ifParam` makes a conjunct of the `where` optional, exactly as in a query ([optional predicates](#optional-predicates-ifparam)): it may stand as the whole `where` or as a direct argument of a top-level `and`, never under `or`, in a `setExpr` or an `orderBy` (`NAMED_QUERY_OPTIONAL_PREDICATE_INVALID`). A `where` with **no** conjunct left once the unbound ones are dropped is refused at execute, `NAMED_MUTATION_BIND_FAILED`, and nothing is written. Without an `ifParam`, an absent optional parameter compared by `eq` / `ne` binds as `isNull` / `isNotNull`, and one that is an item of an `in` list is `NAMED_QUERY_PARAM_REQUIRED`.

<!-- the form of golden write-where, with an ifParam conjunct (golden named-apply's form); the page's own table -->
```json
"equity.closeSmallPositions": {
  "op": "delete",
  "table": "Position",
  "limit": 100,
  "where": {
    "type": "call", "fn": "and", "args": [
      { "type": "call", "fn": "eq", "args": [{ "type": "colRef", "col": "accountId" }, { "type": "param", "name": "accountId" }] },
      { "type": "ifParam", "param": "maxQty",
        "then": { "type": "call", "fn": "lte", "args": [{ "type": "colRef", "col": "qty" }, { "type": "param", "name": "maxQty" }] } }
    ]
  },
  "orderBy": [{ "expr": { "type": "colRef", "col": "qty" }, "descending": false }],
  "params": {
    "accountId": { "required": true },
    "maxQty": { "required": false, "min": 0 }
  }
}
```

> **`insert` will not overwrite. For one row per key, use `upsert`.**
>
> An `op: "insert"` that names a primary key a live row already holds fails with **`409
> DUPLICATE_PRIMARY_KEY`**. It does not update, and there is no "insert if absent" mode of
> `insert`.
>
> This matters most for the shape it is easiest to get wrong: **one row per identity, written on
> a timer** — a presence heartbeat, a typing indicator, a last-seen roster. The primary key is
> `derived: { "identity": "subject" }`, so the caller never supplies it and the first call looks
> like it works. Every call after that names the same key. Declared `insert` it succeeds exactly
> once per user and then fails forever; declared `update` it never succeeds at all, because on
> the first call there is no row to match.
>
> ```json
> "Presence": {
>   "columns": {
>     "UserId":        { "type": "String", "primaryKey": 1, "derived": { "identity": "subject" } },
>     "State":         { "type": "String" },
>     "LastHeartbeat": { "type": "Timestamp", "derived": { "serverTime": "write" } }
>   }
> }
> ```
>
> ```json
> "connect.presence.heartbeat": {
>   "op": "upsert",
>   "table": "Presence",
>   "values": { "State": { "param": "state" } },
>   "params": { "state": { "required": true } }
> }
> ```
>
> The server stamps `LastHeartbeat` with its own clock on every heartbeat (a
> [server-time stamp](insert-transforms.md#server-time-stamp-servertime),
> **NativeClients, 0.4.0**), so a lease is judged against one clock, not each device's. The
> mutation does not, and cannot, send it.
>
> ```text
> first call                every call after
> { "rowsInserted": 1,      { "rowsInserted": 0,
>   "rowsUpdated": 0 }        "rowsUpdated": 1 }
> ```
>
> The split is the point of the two counters: an upsert whose `rowsInserted` stays at zero is a
> heartbeat working correctly, and one that *only* ever inserts is a key that is not matching.
>
> **What `upsert` costs.** Matching by key means the target is kept resident as a mutable keyed
> tier, so lookups stay O(1) and an updated key never seals into a hot copy the write path would
> have to tombstone. That is the right trade for a **bounded** keyspace — one row per user, per
> device, per session — and the wrong one for an unbounded stream of new keys, which should stay
> `insert`. The same mechanism backs the upsert write-stream
> ([HTTP API `stream_open`](../reference/http-api.md#stream_open)).
>
> **Apply-time checks.** `upsert` on a table with no primary key is refused at schema apply —
> there would be nothing to match on and every call would silently append.
>
> `upsert` is last-write-wins: the whole row in `values` replaces the stored row. It is not a
> partial merge, so a column you omit from `values` is written as its default, not preserved.
> When you need to change some columns and keep the rest, that is `op: "update"`.


### Writing `values` and `set`

Each entry maps a **column** to one of three things — a literal, a parameter hole, or an explicit constant:

```json
"message.send": {
  "op": "insert",
  "table": "Messages",
  "values": {
    "ConversationId": { "param": "conversationId" },
    "Content":        { "param": "content" },
    "Source":         "web",
    "Id":             { "value": 0 }
  },
  "params": { "conversationId": {}, "content": { "maxLength": 4000 } }
}
```

- **Literal** — any JSON value that is not an object (`"web"`, `0`, `null`, `[0.1, 0.2]`). Stored as written, on every call.
- **`{ "param": "<name>" }`** — filled from the caller's `args`, validated against that parameter's `params` entry.
- **`{ "value": <literal> }`** — the same thing a bare literal does, said out loud. Useful where a constant reads better next to the holes around it, as `"Id"` does above.

The object shape belongs to those two one-key forms and nothing else, because `{ "param": … }` already owns it — a bare object constant would be indistinguishable from a mistyped hole. So a typo is caught at **schema apply**, not on the thousandth execute:

```json
{ "Id": { "valu": 0 } }
```

```text
NAMED_MUTATION_VALUE_NODE_INVALID: Named mutation values column 'Id' is an object node
with key(s) 'valu'; expected a literal, a { "param": "<name>" } hole, or a
{ "value": <literal> } constant.
```

The same goes for `{ "value": 0, "param": "id" }`, `{}`, and an object nested under `value`. A definition deployed before this check existed still loads; its `execute` fails with `NAMED_MUTATION_BIND_FAILED` naming the column (BL-479 — such a node used to be carried into the row and die much later as an untyped `INVALID_REQUEST` from column conversion, naming neither the column nor the mutation).

To put a JSON document in a `String` column, send it as a JSON **string** — `"Meta": "{\"a\":1}"` — not as a bare object.

Identity columns are the one thing `values` may **not** name: a column with `derived: { "identity": "subject" }` is stamped by the engine from the caller's token, and naming it fails apply with `SCHEMA_IDENTITY_COLUMN_NOT_BINDABLE`. Leave it out; it is filled in for you.

### Batch insert (`batchParam`)

An `op: "insert"` definition can accept **many rows in one execute call** instead of a single row. Declare `batchParam` with the name of a parameter that will carry them; `values` stays the per-row template.

(**Lead S12, 0.6.0; breaking**) The batch argument is **column arrays**, like every write body
([HTTP reference](../reference/http-api.md#column-arrays-the-write-body)): `columns` names the parameters, `data` holds one array per
parameter with one value per row, and the optional `absent` lists, per parameter, the rows that do not give it. Row *i*'s values fill
that row's `{ "param": … }` holes, overriding a top-level `args` value of the same name; a parameter a row does not give falls back to
`args`. An array of row objects — the only form before this train — is refused `400 ROW_OBJECTS_UNSUPPORTED`.

```json
"tick.record": {
  "op": "insert",
  "table": "PriceTick",
  "values": {
    "ticker": { "param": "ticker" },
    "px": { "param": "px" }
  },
  "batchParam": "rows",
  "params": {
    "ticker": { "maxLength": 8 },
    "px": {},
    "rows": { "maxItems": 20000 }
  }
}
```

```bash
curl -s -X POST \
  -H "Authorization: Bearer $JWT" \
  -H "Content-Type: application/json" \
  http://localhost:5434/api/databases/trading/named-mutations/tick.record/execute \
  -d '{"args":{"rows":{"columns":["ticker","px"],"data":[["AAPL","MSFT"],[189.2,402.1]]}}}'
```

```typescript
// The SDK sends a batch argument given as rows as column arrays (Lead S14, 0.6.0) — the type the generated client
// declares for it (`Array<{…}>`). A ColumnBatch works too.
await client.namedMutations.execute("tick.record", {
  rows: ticks.map((t) => ({ ticker: t.ticker, px: t.px })),
});
```

`maxItems` on the batch parameter is **required** (it counts rows) — schema apply fails without it (`NAMED_MUTATION_BATCH_MAX_ITEMS_REQUIRED`), the same mechanism that bounds an `in`/`nin` list. `batchParam` is legal on the row-shaped ops, `op: "insert"` and (**BL-637, 0.1.37**) `op: "upsert"`; setting it on `update`/`delete` fails apply (`NAMED_MUTATION_BATCH_NON_INSERT`) — batching those is a separate, still-deferred predicate-shaped question (which row does which predicate identify?).

**autoIncrement primary keys.** The `tick.record` example above has no surrogate PK. If the target table has an `autoIncrement` primary key (e.g. `"Id": { "type": "Int64", "primaryKey": 1, "autoIncrement": true }`), a `values` template that leaves it out gets a generated id on every row, as an insert that leaves the column out does (BL-429; before 0.1.33 that was `400 INVALID_REQUEST`, `Missing required column 'Id'`). To say so explicitly, the constant form states it once in the definition and keeps it out of every call's `args`:

```json
"values": {
  "Id": { "value": 0 },
  "ticker": { "param": "ticker" },
  "px": { "param": "px" }
}
```

For a batch insert where some callers choose the id, bind it instead and send `0` in each row that wants one generated:

```json
"values": {
  "Id": { "param": "id" },
  "ticker": { "param": "ticker" },
  "px": { "param": "px" }
}
```

```json
{ "args": { "rows": { "columns": ["id", "ticker", "px"], "data": [[0], ["AAPL"], [189.2]] } } }
```

`0` still means auto-generate. Leaving the **column** out of the template means the same as `0` — so the constant form is a convenience rather than a requirement — but leaving a bound **parameter** out of a row does not: a required parameter (the default) refuses the call with `400 NAMED_QUERY_PARAM_REQUIRED`, and one declared optional binds `null`, which is not a request for an id. Send `0`. `generatedValues` in the mutation result carries the allocated id (**Lead S12, 0.6.0**: as column arrays, `{ "columns": ["Id"], "data": [[…]] }`, one cell per row). The same rule applies to plain `POST …/tables/{t}/rows`. Under `identityInsert: true`, omitting the column is still an error: you asked to control the identity and then did not supply one.

Bind is **all-or-nothing**, matching the plain multi-row insert path: the cap is checked, then every row is bound, before any row reaches the engine. One malformed row fails the whole call — no partial insert — and the `400` response names the offending row index:

```json
{
  "error": "Required parameter 'px' was not supplied. (batch index 1)",
  "code": "NAMED_QUERY_PARAM_REQUIRED",
  "rowErrors": [{ "index": 1, "code": "NAMED_QUERY_PARAM_REQUIRED", "message": "Required parameter 'px' was not supplied. (batch index 1)" }]
}
```

This is the recommended path for a bounded, continuous-trickle insert feed (e.g. a ~10s-cadence ingest worker) through the data-plane listener, without reaching for the admin-only, exclusive-lock [Bulk Load](bulk-load.md) path. A definition without `batchParam` is unaffected — `args` stays one flat object, exactly as before.

---

## Authorization (always underneath)

Every named-query execute, batch element, mutation, and subscribe is scoped by **the caller's** `execute` statement: its `where` is added to the definition's primary table. A bug in a definition's filter cannot leak a row of that table the `where` does not admit. A table the definition joins is not scoped by it: a join is part of what you review, and `aouda policy explain --action execute --resource <db>/query/<name>` says what a declared principal's statements decide.

Access is **granted**, never implied by the kind of credential. An `execute` statement with no `where` runs the artifact on all its rows; one with a `where` runs it on the rows the condition admits. Keys are for backends, not browsers. A call that an unconditional statement decided, on a table other statements restrict, is audited: one `unconditional_access` row per table and statement per request, and a batch whose slots read one table writes one row per statement, not one per slot. See [Audit](../auth/authorization.md#audit). (**BL-1464, 0.16.0**)

### `crossPartitionAccess` per call

A named-query call on the **admin** listener can send `crossPartitionAccess: true` (an execute body, or one item of a batch; `cross_partition_access` on a [subscribe](#subscribe-by-name)). It waives the partition-filter guard for **every** source of the definition when its `where` binds no partition key, and nothing else: the rows stay what the caller's `execute` statement admits, and a caller without one is still refused. The data-plane listener ignores it. (**Query-3, next train**) A definition may instead carry `from.crossPartitionAccess: true` on a source: that is its author's standing waiver for that source, reviewed with the definition, where the call's flag is the caller's. A browser binds the key in the definition instead (an `execute` statement's `where` scopes the caller's rows but does not satisfy the guard, **Query-3, next train**); see [`crossPartitionAccess` on the data-plane listener](browser-tier-read-limits.md#crosspartitionaccess-on-the-data-plane-listener). (**BL-1227, 0.9.0**)

There is no catalog field, header, or option that runs a named query as someone else.

---

## Troubleshooting

| Symptom | Cause | Action |
|---|---|---|
| `404 NAMED_QUERY_NOT_FOUND` | Name not deployed or typo | Apply schema; use the schema key as a string literal |
| Data-plane execute 404 (no 401/403) | No `execute` statement for the name: `anonymous` has none until you write one, and a table `read` / `write` does not count | Expected on the data-plane. Give `anonymous`, `signup` or the user's role an `execute` statement. The admin listener answers 401/403 (`AUTH_POLICY_DENIED`, whose `remedy` is the statement to grant). `whoami?database=` shows what the caller holds |
| `400 NAMED_QUERY_BIND_FAILED` | Arg type/constraint | Check `params` (`maxLength`, `min`/`max`, `enum`, `maxItems`) |
| Schema apply `QUERY_EXPR_TYPE` on a `param` | A `param` where a function takes a literal-only argument (a `dateTrunc` unit, a `round` digit count) | Write the literal; parameters bind values, never names |
| Schema apply `QUERY_FORM_RETIRED` | A member of the earlier shape (`table`, `where`, `limitParam`, …) or a `WhereClause` | Move it into `spec` as the message says ([What an old definition gets](#what-an-old-definition-gets)) |
| Schema apply `NAMED_QUERY_UNCAPPED_LIMIT` | `spec.limit` missing, or a `param` whose `params` entry has no `max` (the same for `spec.offset` as a `param`) | Set a numeric cap, or give the parameter a `max` in `1..10000` |
| Schema apply `NAMED_QUERY_COUNT_UNBOUNDED` | `count: true` on a join, `distinct`, or uncovered partition keys | Cover every partition key with required `eq`/`in`, or drop `count` |
| Schema apply `NAMED_QUERY_OPTIONAL_PREDICATE_INVALID` | An `ifParam` that is not a conjunct (under `or`, `not`, in a `select`), or over a parameter declared `"required": true` | Move it to a conjunct position, or declare the parameter `"required": false` |
| Execute `400 NAMED_QUERY_PARAM_REQUIRED` for an argument you left out | The parameter is required, or an optional one stands in `gt` / `in` / `like` outside an `ifParam` | Send it, or wrap the predicate in an `ifParam` |
| Execute `400 QUERY_CURSOR_INVALID` at `/after` | The cursor is another query's, another definition's, another principal's, or expired | Page from the first page again, with the same `args` |
| Schema apply `NAMED_QUERY_COST_EXCEEDED` | Too many joins | Split the query or drop a join (cap default 8 = `1 + joins`) |
| Batch HTTP 400 `NAMED_QUERY_BATCH_MUTATION` | Mutation name in `queries` | Mutations have their own execute route |
| Schema apply `NAMED_MUTATION_BATCH_MAX_ITEMS_REQUIRED` | `batchParam` set without `maxItems` on that parameter | Declare `"maxItems"` on the batch parameter's `params` entry |
| Schema apply `NAMED_MUTATION_BATCH_NON_INSERT` | `batchParam` set on `op: "update"` / `"delete"` | Row-shaped ops only (`insert`, `upsert`); update/delete batching is not shipped |
| Execute `409 DUPLICATE_PRIMARY_KEY` *(**BL-636, 0.1.37**)* | An `op: "insert"` named a primary key a live row already holds — most often a per-identity row written on a timer | Switch the definition to [`op: "upsert"`](#choosing-op). Before BL-636 this arrived as `500 INTERNAL_ERROR` with the cause only in the server log |
| Schema apply, `upsert` refused for want of a primary key *(**BL-637, 0.1.37**)* | `op: "upsert"` on a table with no `primaryKey` column | Upsert matches on the key; declare one, or use `op: "insert"` |
| Batch insert HTTP 400 with `rowErrors` | One array element failed to bind | Fix the element at `rowErrors[0].index`; the whole call was rejected, nothing was inserted |
| Insert / named-mutation execute `400` `Missing required column 'Id'` | A non-`autoIncrement` required column is missing, or `identityInsert: true` with the `autoIncrement` column omitted | Supply the column. An **omitted `autoIncrement`** column is not this error — it means `0` (auto-generate) |
| Schema apply `NAMED_MUTATION_VALUE_NODE_INVALID` | A `values` / `set` entry is an object that is neither `{ "param": … }` nor `{ "value": … }` — usually a typo, or a bare object meant as a constant | Use one of the [three entry forms](#writing-values-and-set). A JSON document for a `String` column goes in as a JSON string |
| Execute `400` `NAMED_MUTATION_BIND_FAILED` naming a column | Same bad node, in a definition deployed before apply validated it | Re-apply the schema with a valid node; the error names the column |
| Batch HTTP 200 with a slot `code` | Per-element failure | Handle positional errors; do not retry the whole envelope unless you mean to |
| `NAMED_QUERY_DEPRECATED` warning | Name sunset pending | Log it; migrate callers to the replacement name before `sunsetAt` |
| `NAMED_QUERY_SUBSCRIBE_REQUIRED` | Data-plane subscribe without `"name"` | Call `subscribe(name, args)` |
| `NAMED_QUERY_SUBSCRIBE_FILTER` at `/spec` (**Query-3, next train**) | A subscribe carrying both `name` and `spec` | Send `name` and `args` only, or subscribe to the table with a `spec` on the admin listener |
| `NAMED_QUERY_SUBSCRIBE_MUTATION` at `/name` (**Query-3, next train**) | The name is a named mutation | Only a named query subscribes; call a mutation with execute |
| `QUERY_STAGE_NOT_SUBSCRIBABLE` on a subscribe by name | The definition holds a stage a standing result cannot (`joins`, `group`, `distinct`, a non-zero offset, `now()`) | Subscribe to a simpler definition, or execute this one on an interval ([`Live`](browser-tier-read-limits.md#generated-from-the-validators)) |
| Data-plane `POST /query` 404 | Listener allowlist | Use named-query execute, or connect the backend to the **admin** listener |
| Column rename `409 COLUMN_RENAME_REFERENCED` naming `named query '…'` / `named mutation '…'` ** | A named query reading the table (as its table or a join's) or a named mutation of it names the column; a rename does not rewrite the definition, so every later call would fail `COLUMN_NOT_FOUND` | Drop the definition (or re-apply it without the column), rename, then deploy it again by the new name |
| Table rename `409 TABLE_RENAME_REFERENCED` naming `named query '…'` / `named mutation '…'` ** | A named query reading the table (as its table or a join's) or a named mutation of it names the table; a rename does not rewrite the definition | Drop the definition, rename the table, then deploy it again by the new name |

---

## Not in this release

- SQL-ish authoring surface (definitions are JSON query specs).
- Runtime registration of definitions.
- Named-mutation **update/delete** batching — a separate, predicate-shaped design question (which row does which predicate identify?). Insert batching exists via [`batchParam`](#batch-insert-batchparam). The read [batch envelope](#batch-one-snapshot) stays read-only either way — a named-mutation name is always illegal there.
- Static admissibility of client-composed queries (Firestore-style). Named queries are the browser-tier surface instead.
- Cross-server named-query sharing through Hub (use a shared schema fragment in git).
- OAuth 2.0 authorization code + PKCE — [not shipped](direct-client-access.md#authentication-that-exists).
- A caller-chosen sort expression: the caller picks a declared order by `orderByIndex`; it never sends an expression.

---

## Related

- [How to build apps effortlessly with Aouda](build-apps.md) — where named queries fit in the whole build path
- [Direct client access](direct-client-access.md) — listeners, the browser's credential, quotas
- [What a browser-tier read cannot do](browser-tier-read-limits.md) — operators, allowlist, partition rule, conflation caveat
- [Division of responsibility](division-of-responsibility.md) — what belongs in a service
- [Adopting Aouda](adoption.md) — SDK coverage, capacity, and the order to migrate in
- [Schema CI/CD](schema-cicd.md) and [Plan](plan.md) — reviewing a changed query body, a freshness budget, and who may execute
- [Freshness and replica consistency](freshness.md) — token, `AtLeast`, named-query `freshness`, caveats
- [HTTP API](../reference/http-api.md)
- [TypeScript client](../clients/typescript.md)
