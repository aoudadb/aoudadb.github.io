---
title: "HTTP API: named queries and mutations"
parent: "HTTP API"
grand_parent: "Reference"
nav_order: 4
---

Part of the [HTTP API reference](../http-api.md): Server-side queries and mutations a caller runs by name.

### Named queries

Named queries are **server-authored [query specs](databases-and-queries.md#post-apidatabasesdbquery) with holes** — a spec that carries `param` nodes (and optional `ifParam` predicates) — identified by the unique schema name (`^[A-Za-z][A-Za-z0-9_.]*$`). Browser-tier callers on the data-plane listener **cannot compose a query** — they send the name plus arguments. Identity is injected from the validated principal; it is never an argument. The closed list of what that surface cannot do is [What a browser-tier read cannot do](../../guides/browser-tier-read-limits.md).

There is **no HTTP route that registers a definition** and **no inventory list** besides `GET …/schema/export` (already name-keyed). Definitions deploy through declarative schema apply (`namedQueries` in `aouda.schema.json`) or the declaration file. Clients send the name. Codegen (`npx @aouda/client generate` / `aouda generate`) is **optional** and emits Args/Row types only. See [Named queries](../../guides/named-queries.md).

**A definition** (a `namedQueries.<name>` entry) has these members; the older top-level query members — `table`, `where`, `select`, `selectExpr`, `joins`, `orderBy`, `distinct`, `aggregates`, `groupBy`, `perKey`, `limit`, `offset`, `limitParam`, `offsetParam` — are [retired](databases-and-queries.md#retired-members) and refused by name:

| Field | Notes |
|---|---|
| `spec` | The query: a [query spec](databases-and-queries.md#post-apidatabasesdbquery) **without** `database` (it is the declaring database), without `params` values and without `after`. Holes are `{ "type": "param", "name": … }` nodes and `ifParam` predicates. A definition is held to the `Named` restriction ([Restrictions per surface](databases-and-queries.md#restrictions-per-surface)): at most 3 joins; `select` required (there is no default projection); a `limit` that is an integer in 1–10 000 or a `param` whose declaration has a `max` in that range (`NAMED_QUERY_UNCAPPED_LIMIT`), and an `offset` parameter's `max` is the largest skip. `now()` with `dateAdd` is the server's clock for a one-shot read |
| `params` | Per-argument constraints: `required`, `min` / `max`, `enum`, `maxLength`, `maxItems`. **`required` is `true` when omitted**, except for a parameter that only an `ifParam` names or that is the `limit` / `offset` parameter: write `"required": false` explicitly for any other optional argument. A parameter named as an identity (`userId`, `sub`, … or starting `_aouda`) is refused at apply (`NAMED_QUERY_IDENTITY_PARAM`): a caller never chooses another principal. The `serverTime` constraint is gone |
| `count` | Boolean. When true, execute returns `totalMatches`. Apply rejects a count that is not bounded — one source, no `group`, no `distinct`, a covered partition key (`NAMED_QUERY_COUNT_UNBOUNDED`) |
| `orderByChoices` | Up to 32 lists of `OrderItem[]`, no two equal (`NAMED_QUERY_ORDER_BY_CHOICES_INVALID` at apply). A call's `orderByIndex` picks one; it **replaces** `spec.orderBy` |
| `freshness` | Declared on the named query: `readYourWrites`, `maxLagBytes`, `maxStalenessMs`, `waitMs`, `onExceeded`. See [Freshness](../../guides/freshness.md). Budget-only edits do not fire `named_query_body_changed`. A name with no `freshness` block is fail-safe (primary-only + `readYourWrites`). |
| `version`, `deprecatedAt`, `sunsetAt` | The definition's version and its deprecation window |
| `ifParam` (in `spec`) | `{ "type": "ifParam", "param": "status", "then": <predicate> }` is true when the parameter is not given, else `then`. It may stand only as a **conjunct** — the whole of a `where`, `filter` or `having`, or a direct argument of an `and` that is itself a conjunct — never under `or`, `not`, `conditional`, a join's `on` or a `select` (`NAMED_QUERY_OPTIONAL_PREDICATE_INVALID` at apply). See [Optional predicates](../../guides/named-queries.md#optional-predicates-ifparam) |

A definition applied through `schema/apply`:

<!-- golden: named-apply -->
```json
{
  "schema": {
    "namedQueries": {
      "ordersByCustomer": {
        "spec": {
          "from": { "table": "orders" },
          "where": {
            "type": "call", "fn": "and",
            "args": [
              { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "customerId" }, { "type": "param", "name": "cid" } ] },
              {
                "type": "ifParam", "param": "status",
                "then": { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "status" }, { "type": "param", "name": "status" } ] }
              }
            ]
          },
          "select": [
            { "expr": { "type": "colRef", "col": "id" } },
            { "expr": { "type": "colRef", "col": "amount" } },
            { "expr": { "type": "colRef", "col": "placedAt" } }
          ],
          "orderBy": [ { "expr": { "type": "colRef", "col": "placedAt" }, "descending": true } ],
          "limit": { "type": "param", "name": "pageSize" }
        },
        "params": {
          "cid": { "required": true },
          "status": { "enum": ["paid", "open", "cancelled"] },
          "pageSize": { "min": 1, "max": 2 }
        },
        "orderByChoices": [
          [ { "expr": { "type": "colRef", "col": "placedAt" }, "descending": true } ],
          [ { "expr": { "type": "colRef", "col": "amount" }, "descending": true } ]
        ]
      }
    }
  },
  "options": { "dryRun": false }
}
```

**A refused definition.** A definition the validator refuses is `400`, with `path` into the apply body (`/schema/namedQueries/<name>/spec/limit`); a definition that is well formed but names a column or table the catalog does not have is that entry's `Failed` result in the answer, its reason starting with the code. Only `NAMED_QUERY_*` apply refusals are listed in [Error Codes](error-codes.md#named-query-streaming-and-data-plane-errors).

There is no `?alias=` / `X-Aouda-Named-Query-Alias` / body `alias`. Freshness is keyed by the path, batch, or subscribe **name**.

Base path: `/api/databases/{db}/named-queries`

The execute and batch bodies are path-scoped. They do **not** require a `database` field (unlike ad-hoc `POST …/query`).

| Method | Path |
|--------|------|
| `POST` | `/api/databases/{db}/named-queries/{name}/query` |
| `POST` | `/api/databases/{db}/named-queries/batch` with `{ "queries": [{ "name", "args" }, …] }` |
| `POST` | `/api/databases/{db}/named-mutations/{name}/execute` |

#### `POST /api/databases/{db}/named-queries/{name}/query`

Execute one named query by unique name.

**Request body:**

| Member | Type | Meaning |
|---|---|---|
| `args` | object | The arguments, by parameter name; names are matched without case. May be omitted or `{}` when the definition has no required parameter |
| `orderByIndex` | integer | Picks `orderByChoices[i]` in place of the spec's `orderBy`. Out of range, or a definition with no choices: `400 NAMED_QUERY_ORDER_BY_INDEX` at `/orderByIndex` |
| `after` | string | The previous answer's `nextCursor`; continues the page |
| `crossPartitionAccess` | boolean | Omit when `false`. See below |

<!-- golden: named-execute -->
```json
{ "args": { "cid": 1 } }
```

An argument is **typed by where its parameter stands**, as a literal is: a `Timestamp` column's argument is ISO-8601 text (a tick number is refused), a page-size argument is an integer (text is refused) — `400 NAMED_QUERY_BIND_FAILED` at `/args/<name>`. A required argument that is missing is `400 NAMED_QUERY_PARAM_REQUIRED` at `/args/<name>`. An argument is checked against its declaration (`min`, `max`, `enum`, `maxLength`, `maxItems`); an `ifParam` is its predicate when its argument was given (a JSON `null` is not given) and drops out when it was not. An optional argument that was not given and is compared by `eq` / `ne` reads as `isNull` / `isNotNull`. A `limit` parameter that is not given is its declared `max`; an `offset` parameter that is not given is `0`.

<!-- golden: refuse-named-bind-failed -->
```json
{
  "error": "Argument 'status' must be one of paid, open, cancelled.",
  "code": "NAMED_QUERY_BIND_FAILED",
  "path": "/args/status"
}
```

**`crossPartitionAccess`** (boolean, optional, camelCase, omit when `false`; **BL-1227, 0.9.0**). A named query whose definition binds no partition key on a partitioned table is refused `PARTITION_FILTER_REQUIRED` (on the admin listener the message reads `Named query '<name>' reads table '<table>', partitioned by <keys>, without binding every partition key. Pass crossPartitionAccess with the call. In the definition, bind every partition key with eq or in (in its source's filter or its where), or set its source's crossPartitionAccess (the author's standing waiver). A waiver waives this guard only: the rows are still the credential's grants.`, with no `path` and `details` `Table: <table>, Missing partition keys: <keys>`; the data-plane listener's text is in [Partitioning](../../guides/partitioning.md#the-crosspartitionaccess-flag-a-cost-waiver-never-a-grant)). Send `"crossPartitionAccess": true` in the body of the call to waive that guard. It is per call, the caller's: it waives the guard for **every** source of the definition (a definition's own `source.crossPartitionAccess` is the author's standing waiver). It waives the guard only, so the rows are still the credential's access grants. It is honoured on the **admin listener only**; the data-plane listener ignores it and the guard decides ([the browser tier's rule](../../guides/browser-tier-read-limits.md#crosspartitionaccess-on-the-data-plane-listener)).

```json
{ "args": { "ticker": "AAPL" }, "crossPartitionAccess": true }
```

**Query parameters:** `readPreference` as on ad-hoc query. (**Lead S12, 0.6.0**) There is no `format` parameter any more: any `format=` is refused `400 INVALID_FORMAT`, and the result is always column arrays. Freshness: `at_least`, `waitMs`, `onExceeded`, `maxLagBytes`, `maxLagSeconds`, `maxStalenessMs`, `readYourWrites`. The named query’s declared `freshness` is keyed by `{name}`. A name with no `freshness` block is fail-safe: primary-only + `readYourWrites`. Loosening (call site weaker than the declared budget, or non-`Primary` on fail-safe) is 400 `FRESHNESS_LOOSENED`.

**Success (200):** the [answer of `POST …/query`](databases-and-queries.md#the-answer) (`columns`, `types`, `data`, `rowCount`, `stats`, **`token`**), run through the same entry.

- `nextCursor` is present when more rows follow the page and the definition can page (an ordered one over `Strict`-keyed sources); pass it as `after` to read the next page. `limit` is the definition's, or the `limit` parameter's argument, and may change from page to page. A definition's fixed `offset` applies to the **first page only**: with `after` it is not applied.
- A cursor is bound to **the query, its definition and the caller**: another query's cursor, one of a definition that has changed since, another principal's, or `POST …/query`'s is `400 QUERY_CURSOR_INVALID` at `/after`.
- When the definition declared `count: true`, `totalMatches` is present: the rows the bound spec answers **before** its page (`offset`, `limit` and `after` ignored), under the caller's rule — **the same number on every page**.
- `types` name a decimal `Decimal(p,s)` and its values are strings at the scale; a joined output is named as the definition's `select` names it (a bare column by its `col`, not `table.col`).
- When the name is deprecated, `warnings` is present.

The first page of `ordersByCustomer` with `pageSize` 1, and the second with `after`:

<!-- golden: named-execute-page-1 -->
```json
{ "args": { "cid": 1, "pageSize": 1 } }
```

<!-- golden: named-execute-page-1 -->
```json
{
  "columns": ["id", "amount", "placedAt"],
  "types": ["Int64", "Decimal(18,2)", "Timestamp"],
  "data": [[102], ["80.50"], ["2026-11-30T15:30:00Z"]],
  "rowCount": 1,
  "nextCursor": "<cursor>"
}
```

<!-- golden: named-execute-page-2 -->
```json
{ "args": { "cid": 1, "pageSize": 1 }, "after": "<cursor>" }
```

<!-- golden: named-execute-page-2 -->
```json
{
  "columns": ["id", "amount", "placedAt"],
  "types": ["Int64", "Decimal(18,2)", "Timestamp"],
  "data": [[101], ["120.00"], ["2026-11-24T09:00:00Z"]],
  "rowCount": 1
}
```

With a deprecated name:

```json
{
  "columns": ["ticker", "qty"],
  "types": ["String", "Int64"],
  "data": [["AAPL"], [10]],
  "rowCount": 1,
  "stats": { "rowsScanned": 2, "rowsReturned": 1, "segmentsAccessed": 1, "executionMs": 1 },
  "warnings": [
    { "code": "NAMED_QUERY_DEPRECATED", "name": "equity.quoteByTicker", "sunsetAt": "2026-12-01T00:00:00Z" }
  ]
}
```

**Errors** (every one that names a member carries `path`):

| Status | Code | When |
|--------|------|------|
| 404 | `NAMED_QUERY_NOT_FOUND` | No such named query, or the caller may not `execute` it on the data plane (the same answer). No `path` |
| 400 | `NAMED_QUERY_PARAM_REQUIRED` | A required argument is missing; `path` `/args/<name>` |
| 400 | `NAMED_QUERY_BIND_FAILED` | An argument fails its declaration or its type; `path` `/args/<name>` |
| 400 | `NAMED_QUERY_ORDER_BY_INDEX` | `orderByIndex` out of range; `path` `/orderByIndex` |
| 400 | `QUERY_CURSOR_INVALID` | `after` is not a cursor of this query, definition and caller, or has expired; `path` `/after` |
| 400 | `PARTITION_FILTER_REQUIRED` | A source needs a partition filter the definition does not bind |
| 409 | `MATERIALIZED_QUERY_RESULT_SCHEMA_STALE` | A materialized result the definition reads is being rebuilt to a new schema (a carried column of its source was dropped or retyped); **retry** once the rebuild has published. No `path` |
| 429 | `IDENTITY_QUOTA_EXCEEDED` | Data-plane quota |

<!-- golden: refuse-named-order-by-index -->
```json
{
  "error": "orderByIndex 5 is out of range: the definition has 2 orderByChoices.",
  "code": "NAMED_QUERY_ORDER_BY_INDEX",
  "path": "/orderByIndex"
}
```

A refusal that comes from inside the stored definition (a member the caller did not write) carries no `path`. A named query runs under the caller's `execute` statement: there is no definer / `runAs` field. The statement's `where` is added to the definition's primary table (`from`). The tables it joins are read as the definition wrote them, whatever the caller's table statements say (**BL-1464, 0.16.0**; [Execute](../../auth/authorization.md#execute)).

#### `POST /api/databases/{db}/named-queries/batch`

Read-only batch envelope. Every element is evaluated against **one read snapshot**. HTTP **200 means the envelope was accepted** — a per-element policy deny or bind failure is a positional `{ code, error, path }` and does **not** fail the other slots.

**Request body:** `queries` is a list of `{ "name", "args", "orderByIndex", "crossPartitionAccess", "after" }`, each member as on a single execute.

<!-- golden: named-batch -->
```json
{
  "queries": [
    { "name": "ordersByCustomer", "args": { "cid": 3 } },
    { "name": "ordersByCustomer", "args": { "cid": 3, "status": "open" } }
  ]
}
```

Each element may also carry **`crossPartitionAccess`** (boolean, camelCase, omit when `false`; **BL-1227, 0.9.0**), with the same meaning as on a single call: it waives `PARTITION_FILTER_REQUIRED` for that element only, never widens what the credential sees, is honoured on the admin listener only, and is ignored on the data-plane listener. There is no flag on the envelope: set it on each element that needs it.

```json
{ "queries": [ { "name": "equity.allQuotes", "args": {}, "crossPartitionAccess": true } ] }
```

**Cap:** 32 (`MaxNamedQueryBatchSize`). Named-mutation names are illegal in this envelope.

**Success (200)** — positional `results` (same length as `queries`) and one `token`. A slot that succeeded is the answer of a single execute, with its own `nextCursor` and `totalMatches`; a slot that was refused is `{ "code", "error", "path" }`, with `path` rooted at the **batch body** (`/queries/1/args/status`, `/queries/0/after`):

<!-- golden: named-batch (its decimals as strings, as appendix 2.5 and the server have them; the golden file writes numbers) -->
```json
{
  "results": [
    {
      "columns": ["id", "amount", "placedAt"],
      "types": ["Int64", "Decimal(18,2)", "Timestamp"],
      "data": [[107, 104], ["33.25", "200.00"], ["2026-12-01T06:00:00Z", "2026-11-29T23:59:00Z"]],
      "rowCount": 2
    },
    {
      "columns": ["id", "amount", "placedAt"],
      "types": ["Int64", "Decimal(18,2)", "Timestamp"],
      "data": [[107], ["33.25"], ["2026-12-01T06:00:00Z"]],
      "rowCount": 1
    }
  ],
  "token": "<token>"
}
```

A refused slot:

```json
{
  "results": [
    {
      "code": "NAMED_QUERY_NOT_FOUND",
      "error": "Named query 'equity.unknown' was not found."
    }
  ]
}
```

**Envelope 400** (no `results`). Same `ProtocolError` shape as other HTTP errors (`code` + `error`, and `path` where it names a member):

Empty `queries`:

```http
POST /api/databases/trading/named-queries/batch
Content-Type: application/json

{ "queries": [] }
```

<!-- golden: refuse-named-batch-empty -->
```json
{
  "error": "A batch needs at least one query.",
  "code": "NAMED_QUERY_BATCH_EMPTY",
  "path": "/queries"
}
```

Over cap (33 names):

```json
{ "code": "NAMED_QUERY_BATCH_TOO_LARGE", "error": "Named query batch exceeds 32 elements.", "path": "/queries" }
```

A named-mutation name in `queries`:

```json
{ "code": "NAMED_QUERY_BATCH_MUTATION", "error": "Named query batch must not include a named mutation.", "path": "/queries/1/name" }
```

(**BL-1417, 0.12.0**) The route needs a credential and nothing else (`anonymous` cannot run a batch, whatever it may `execute` one at a time); each slot is authorised separately, and a slot the caller may not execute (no `execute` statement for its name) is that slot's `NAMED_QUERY_NOT_FOUND` on both listeners, the same as an unknown name. A caller who may execute none gets HTTP 200 with every slot masked, not a 403. An unsigned data-plane caller keeps the **request-level 404** `NAMED_QUERY_NOT_FOUND`, and the admin listener keeps 401 for it. (**BL-1417 review, 0.13.0**) When no slot is admitted the response is `{ "results": [ …NAMED_QUERY_NOT_FOUND slots… ], "token": "" }`; a slot naming a mutation is `NAMED_QUERY_BATCH_MUTATION` only for a caller that may execute that mutation, and an unknown slot for anyone else.

`INVALID_FORMAT` when the request names `?format=` at all (**Lead S12, 0.6.0**: every slot is column arrays; it used to choose `columnar` or `rows`).

Do **not** reuse `POST …/tables/{name}/rows/batch` (`BatchMutationMessage`) — that is ad-hoc update/delete on one table.

### Named mutations

Named mutations are the write-side mirror: name-addressed insert/update/delete templates over ADR 0037 expressions. **Invoker rights only.** They are **not** members of the read batch.

**`op`** is one of `insert`, `upsert` (**BL-637, 0.1.37**), `update`, `delete`.

**An `update` or `delete` finds its rows with a `where` expression**: the definition's `where` is an [`Expr` of type `Bool`](databases-and-queries.md#where-clause) over the target table (the `RowPredicate` restriction of a write), and a delete's `orderBy` is a list of order items (`{ "expr": { "type": "colRef", "col": "ts" }, "descending": true }`, the expression a bare column of the table). The definition's `limit` and `limitParam` keep their meaning. A `where` may hold:

- **`param` nodes** — `{ "type": "param", "name": "id" }`, a value from `args` at execute, typed by the column it is compared with and checked against the parameter's declaration (`min`, `max`, `enum`, `maxLength`, `maxItems`) as a named query's argument is;
- **`ifParam` conjuncts** — `{ "type": "ifParam", "param": "status", "then": <predicate> }`: the predicate when the argument is given, dropped when it is not; only as a conjunct (`NAMED_QUERY_OPTIONAL_PREDICATE_INVALID`). A `where` left with **no** conjunct at execute is refused `NAMED_MUTATION_BIND_FAILED`: the mutation would reach every row.

<!-- no golden: the RowPredicate form of write-where, with a param hole -->
```json
{
  "op": "update",
  "table": "orders",
  "where": {
    "type": "call", "fn": "eq",
    "args": [ { "type": "colRef", "col": "id" }, { "type": "param", "name": "id" } ]
  },
  "set": { "status": { "param": "status" } }
}
```

A parameter named as an identity (`userId`, `sub`, … or starting `_aouda`) is refused at apply (`NAMED_QUERY_IDENTITY_PARAM`). The old `where` in the `and` / `or` / `groups` form, with `column` / `op` / `value` / `param` / `whenParamPresent` conditions, is `QUERY_FORM_RETIRED` in a declaration, and a definition stored in that form is refused when the catalog is loaded, by name: define the mutation again.


**`insert` never overwrites.** An `op: "insert"` that names a primary key a live row already holds
answers **`409 DUPLICATE_PRIMARY_KEY`** (**BL-636, 0.1.37**; before that it arrived as
`500 INTERNAL_ERROR` with the real cause only in the server log). The `details` field carries the
engine's own sentence, including the offending key.

**`op: "upsert"`** (**BL-637, 0.1.37**) is write-or-replace by primary key: same `values` row
template as `insert`, same `batchParam` support, and a result carrying both `rowsInserted` and
`rowsUpdated`. It requires the table to declare a primary key — `upsert` on a keyless table is
refused at schema apply, since there would be nothing to match on. It is last-write-wins on the
whole row, not a partial merge. A key named twice in one batch is written once, holding the later
row's values (**ColumnarMerge S07, 0.2.0** — before it, a key new to the table and repeated in
one batch was stored twice). This is the op for a row written repeatedly under a key the caller
does not choose — a presence heartbeat or typing indicator keyed by
`derived: { "identity": "subject" }` — where `insert` succeeds exactly once and `update` never
succeeds at all. See [Named mutations § choosing
`op`](../../guides/named-queries.md#choosing-op).

(**BL-1227, 0.9.0; BL-1464, 0.16.0**) An upsert that finds a row under the key replaces it only if the `where` of the caller's `execute`
statement admits **that** row too, else `403 AUTH_ROW_DENIED` and no row of
the call is written. The message names the key, not the stored row's partition. A caller whose statement has no `where` is not
checked. See [Row conditions](../../auth/authorization.md#row-conditions).


**What a `values` / `set` entry may be.** Exactly three forms:

| Form | Meaning |
|------|---------|
| `"Qty": 10`, `"Note": null`, `"Vec": [0.1, 0.2]` | A **bare literal** — any JSON value that is not an object. |
| `"Qty": { "param": "qty" }` | A **parameter hole**, filled from `args` at execute. |
| `"Qty": { "value": 10 }` | A **constant**, spelled explicitly. The wrapped value may be a scalar, `null`, or an array — but not an object. |

The object shape is reserved for those two one-key forms, because `{ "param": … }` already claims it: a bare object constant would be indistinguishable from a mistyped hole. Any other object node — an unknown key (`{ "valu": 0 }`), both keys at once, an empty object, or an object nested under `value` — fails **schema apply** with `NAMED_MUTATION_VALUE_NODE_INVALID`, naming the field (`values` / `set`), the column, and the keys it actually found. A definition stored before that check existed still loads, and its `execute` fails with `NAMED_MUTATION_BIND_FAILED` naming the column (BL-479 — previously such a node was carried into the row and surfaced as an untyped `INVALID_REQUEST` from deep in column conversion).

(**BL-035, 0.9.0**) **A parameter or a literal bound to an [array column](../../guides/array-columns.md)** takes the column's JSON
form: an array (`"Rates": { "param": "rates" }` with `"rates": [0.0412, 0.0398]`, or the literal `"Tenors": [30, 90, 180]`), a base64
string for a `Byte[]`, `null` for a null cell. A bad value is refused `400 NAMED_QUERY_BIND_FAILED` for a parameter and
`NAMED_MUTATION_BIND_FAILED` for a literal, naming the parameter, the column and the element (*"Parameter 'd' (Double[] column 'D'):
Element 0 of the Double[] value is NaN; array elements must be finite numbers (NaN and ±Infinity are refused)."*). `upsert` and
`update … set` write the whole array. Refused when the definition is applied (that entry is `Failed`, reason starting
`ARRAY_COLUMN_UNSUPPORTED:`): a `setExpr` that targets or reads an array column, an `orderBy` on one, and a `min` / `max` /
`maxLength` / `enum` constraint on a parameter written to one. A `batchParam` row's array is one JSON array in the parameter's slot
of the column arrays.

To store a JSON document in a `String` column, send it as a JSON **string** (`"Meta": "{\"a\":1}"`), not as a bare object.

**Batch insert (`batchParam`, BL-416).** An `op: "insert"` definition may declare `batchParam`, the name of a parameter carrying **many rows of arguments**, so one `execute` call inserts many rows. (**Lead S12, 0.6.0; breaking**) That argument is **column arrays**: `columns` names parameters, `data` holds one array per parameter (all the same length, one value per row), and the optional `absent` lists, per parameter, the rows that do not give it. Row *i*'s given cells fill that row's `{"param": …}` holes, overriding the top-level `args` of the same name, exactly as a row object's keys did before; a parameter a row does not give falls back to `args`. An **array of row objects is refused `400 ROW_OBJECTS_UNSUPPORTED`** (it was the only form before). `values` stays the per-row template. The batch parameter's `NamedQueryParamConstraint` **must** declare `maxItems` — schema apply rejects a `batchParam`-bearing definition without one (`NAMED_MUTATION_BATCH_MAX_ITEMS_REQUIRED`) and rejects `batchParam` on `update` / `delete` (`NAMED_MUTATION_BATCH_NON_INSERT` — `upsert` is allowed, being row-shaped; batching those is a separate, still-deferred predicate-shaped question — see [Named mutations](../../guides/named-queries.md#named-mutations)). Bind is **all-or-nothing**: the cap (`maxItems` counts rows) and every row are checked before any row is inserted — one bad row fails the whole call and names its row index in `rowErrors`, the same shape as insert-transform per-row errors.

Definition:

```json
{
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

Execute:

```json
{
  "args": {
    "rows": {
      "columns": ["ticker", "px"],
      "data": [["AAPL", "MSFT"], [189.2, 402.1]]
    }
  }
}
```

A definition without `batchParam` is unaffected — `args` stays one flat object of parameter values, exactly as before.

**autoIncrement primary keys.** Omitting an `autoIncrement` column means the same as sending `0` — auto-generate — and `generatedValues` carries the allocated id either way. Any of the three entry forms works when you want to be explicit:

- `"Id": 0` — the shortest, when every call auto-generates.
- `"Id": { "value": 0 }` — the same constant, spelled explicitly.
- `"Id": { "param": "id" }` with `0` sent per row — when the caller decides.

⚠️ **Two boundaries did not change.** An explicit `null` is still not a request to generate — validation decides, and nothing new is claimed about nullability. And under `identityInsert: true`, omitting the column is **still an error**: you asked to control the identity and then did not supply one.

See [Insert rows](data-mutation.md#post-apidatabasesdbtablesnamerows).

#### `POST /api/databases/{db}/named-mutations/{name}/execute`

**Request body:** `{ "args": { … } }`. For a `batchParam` definition, `args[batchParam]` is the rows as column arrays (`{columns, data, absent?}`, **Lead S12, 0.6.0**; it was an array of row objects, now refused `ROW_OBJECTS_UNSUPPORTED`); every other field is unchanged.

**Success (200):** the same mutation result the corresponding ad-hoc insert/update/delete returns (`rowsInserted` / `rowsUpdated` / `rowsDeleted`, optional `rows` for `RETURNING`, in a read's value forms and with `Decimal(p,s)` types — [`returning`](data-mutation.md#patch-apidatabasesdbtablesnamerows--extended-fields-p27)), plus optional `warnings` (`NAMED_MUTATION_DEPRECATED`). A batch insert's `rowsInserted` is the number of batch rows bound. `insert` and `upsert` return `rows` too when the definition declares `returning` — the rows written, an upsert's one per key as stored (**NativeClients, 0.4.0**; BL-639).
(**Horizon, 0.5.0**) On a table with [retention](../../guides/retention.md), `insert` and `upsert` results carry `expiredRows` —
rows whose time lies below the table's horizon or is an explicit `null` — omitted when 0. Such a row is left out before it is logged,
except an upsert row that replaces a key a read returns: it is logged and buffered, hidden by every read and dropped by the next
flush (the key disappears from reads), and counted in `rowsUpdated` **and** in `expiredRows`. The two counts overlap only for such a
row, so `rowsInserted + rowsUpdated + expiredRows` can exceed the rows sent.

A named mutation waits for its **write concern** as every write does: its table's, else its
database's (the execute body has no `writeConcern` of its own). On a replica-set member, `majority` or `all` is answered only once that
many members hold the write durably, and the result carries `writeConcernStatus` (an `upsert`'s too) as an
[insert's](data-mutation.md#post-apidatabasesdbtablesnamerows) does; a concern that does not hold in time is answered by `onWriteConcernTimeout` —
`504 WRITE_CONCERN_TIMEOUT` for `Fail`, the write applied and not acknowledged. On a database at durability `os`, a `majority` or `all`
default is refused `400 WRITE_CONCERN_UNSUPPORTED_FOR_DURABILITY` before anything is written. A standalone server waits for nothing. Until
the train a named mutation waited for no concern: on a member it was answered before any replica held it. An `update` or `delete` that
matched no row answers the position the database had reached and waits for its concern there, as the table routes do; one whose `execute`
statement's `where` admits no row answers the token of the state the caller can read. Both answered a token at position 0 before, which a
reader takes for the database's first term.

**Errors:** `NAMED_MUTATION_NOT_FOUND` (404), `NAMED_MUTATION_BIND_FAILED` (400), `NAMED_QUERY_PARAM_REQUIRED` (400 — a required arg was omitted, including a missing `batchParam`), `NAMED_MUTATION_RETURNING_OVERFLOW` (400), `MEMORY_BUDGET_EXCEEDED` (503 + `Retry-After` — a DELETE / UPDATE whose matches do not fit the read budget now, nothing changed; **BL-817, 0.3.0**), `STATEMENT_TOO_LARGE` (400, no `Retry-After` — a DELETE / UPDATE whose matches alone exceed the read path's ceiling, which no retry can satisfy; nothing changed; narrow the statement), `WRITE_CONFLICT` (409 — a DELETE / UPDATE whose matched rows other writers kept changing through 16 attempts, nothing changed, retry; **BL-881, 0.3.0**), `IDENTITY_QUOTA_EXCEEDED` (429), `WRITE_CONCERN_TIMEOUT` (504 — applied, its write concern not met in time; do not re-send it as-is) and `WRITE_CONCERN_UNSUPPORTED_FOR_DURABILITY` (400, nothing written). On the data-plane listener, a caller with no `execute` statement for the name (`anonymous` included) gets 404 `NAMED_MUTATION_NOT_FOUND` (same envelope as unknown); the admin listener answers 401 / 403. A batch-element bind failure's 400 body includes `rowErrors: [{ "index", "code", "message" }]` naming the offending row index — the whole call fails, no row is inserted. `NAMED_MUTATION_BIND_FAILED` also covers a `values` / `set` entry that is an unrecognised object node, naming the column. Schema apply also rejects `NAMED_MUTATION_UNCAPPED_DELETE`, `NAMED_MUTATION_RETURNING_STAR`, `NAMED_MUTATION_VALUE_NODE_INVALID`, `NAMED_MUTATION_BATCH_NON_INSERT`, and `NAMED_MUTATION_BATCH_MAX_ITEMS_REQUIRED`.
