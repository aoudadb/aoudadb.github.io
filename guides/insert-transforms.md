---
title: "Insert-time transforms"
nav_order: 11
parent: "Guides"
---

# Insert-time transforms and constraints

Document status: Complete (P37)  
Last updated: 2026-08-19

Tier 1 transforms are **declarative**. They run on REST insert/update/upsert and on the WebSocket write-stream path. No user code, no loops, no HTTP calls.

If a hop only normalizes, validates, derives, or routes rows, it belongs here — [division of responsibility](division-of-responsibility.md). If it resolves an ISIN or quarantines a failed lookup, it does not.

---

## Start here

| I want to… | Go to |
|---|---|
| Compute a column at write time | [Derived columns](#derived-columns) |
| Uppercase, trim, concat, round a value | [`call` functions](#call--string-and-rounding-functions) |
| Reject bad rows | [Checks](#check-constraints) |
| Know what happens to the batch when one row fails | [Failure semantics](#failure-semantics-the-batch-fails-the-row-does-not-skip) |
| Send a row to another table | [`route` and `tee`](#route-and-tee) |
| Bulk-load a transformed table | [Bulk load](#bulk-load-is-loud) |
| Enforce unique / FK | [Constraints](#unique-and-references) |
| Delete an ingest service | [Worked example](#worked-example-replace-an-ingest-service) |

---

## Defaults

| Setting | Default |
|---|---|
| Derived / checks / transforms | Absent — existing tables unchanged |
| Mix `route` and `tee` on one table | Schema-apply error |
| Cycles (`A → B → A`) | Schema-apply error (`SCHEMA_TRANSFORM_CYCLE`) |
| Bulk load into a compute-bearing table | **Rejected** unless `applyTransforms` or `preTransformed` |
| Unique / `references` | Opt-in per column; enforced on REST, write-stream, and embedded |

**Invariant (I4):** one committed physical row produces exactly one change event, on the table that now contains it.

- **`route`** — the row lands in **one** target. One row stored, one event (on the target). The source does not keep it.
- **`tee`** — the row lands in the source **and** each matching target. Two (or more) rows stored, two (or more) events.

The change stream describes **storage**, not the request. Materialized-query maintenance and WebSocket subscribers both observe this.

---

## Derived columns

`derived` is an expression evaluated at write time. The result is stored and queryable. Expressions reuse the bulk-mutation `SetExprNode` substrate (no second language). Because the value is a physical catalog column, it is a legal `orderBy` target; a query can also order by the expression itself ([ordering by an expression](browser-tier-read-limits.md#ordering-by-an-expression)).

Expressions are `ScalarExprNode` (same substrate as bulk-mutation `setExpr`). The JSON type discriminator is `"type"`: `literal`, `colRef`, `arithmetic` (`+`, `-`, `*`, `/`), `coalesce`, `conditional`, `param`, and `call`.

```json
{
  "columns": {
    "id": { "type": "Int64", "primaryKey": 1 },
    "qty": { "type": "Int64" },
    "rawTicker": { "type": "String" },
    "ticker": {
      "type": "String",
      "derived": {
        "type": "call",
        "fn": "upper",
        "args": [
          {
            "type": "call",
            "fn": "trim",
            "args": [{ "type": "colRef", "col": "rawTicker" }]
          }
        ]
      }
    },
    "qtyCopy": {
      "type": "Int64",
      "derived": { "type": "colRef", "col": "qty" }
    },
    "qtyPlusTen": {
      "type": "Int64",
      "derived": {
        "type": "arithmetic",
        "op": "+",
        "left": { "type": "colRef", "col": "qty" },
        "right": { "type": "literal", "value": 10 }
      }
    }
  }
}
```

Apply rejects unknown ops and caller-supplied values for derived columns (`TRANSFORM_DERIVED_READONLY`). Derived columns re-evaluate on update/upsert of their inputs.

A derived expression is typed and evaluated as a query's `select` of the same expression is:

- **Its comparisons are typed as a query's**. A literal the column it is compared with cannot hold — a fraction beside an integer in `eq`, a number past the exact reader — is refused at schema apply, `400 QUERY_EXPR_TYPE` at `/tables/<t>/columns/<c>/derived/…`, not stored as a value that never matches.
- **Its value is the value the query answers, stored into the column's type**. `i * 1.1` with `i = 3` is the `Double` `3.3000000000000003` and is stored so in a `Double` column (it stored `3.3`); `i / 2.0` truncates, as the integer division a query makes of it. A derived integer column over a floating expression refuses a row whose product is not whole, and is never rounded. The definition's text is unchanged; only the value written differs.

### Identity stamp (`{ "identity": "subject" }`)

`derived` is either a `ScalarExprNode` **or** `{ "identity": "subject" }` — a sibling, not `type: "identity"`. The engine stamps the validated principal (`ClaimTypes.NameIdentifier` / JWT `sub`) on insert/upsert/bulk-load `applyTransforms`.

Such a column holds a principal id, so the table's column info answers `"holds": "principal"` for it without a marker (see [A column that holds a principal](schema.md#a-column-that-holds-a-principal), which is how a column that is *not* stamped says the same).

| Caller | Omits the column | Supplies the column |
|---|---|---|
| No `set-identity` on the table (an end user) | Stamped as that principal | `TRANSFORM_DERIVED_READONLY` (400) |
| An unconditional [`set-identity`](../auth/authorization.md#actions) statement on the table (a backend that imports rows; the role `admin` holds it) | Stamped as that principal | Stored as supplied; a `null` is `IDENTITY_STAMP_REQUIRED` (400) |

Unknown sources (`claim:…` on a derived identity column that is not bindable, or a misspelled source) fail apply or write with `IDENTITY_SOURCE_UNRESOLVABLE` / `SCHEMA_IDENTITY_COLUMN_NOT_BINDABLE`. Identity in `update` `set` / `setExpr` is not supported.

Worked schema: [write-side fixture](https://github.com/aoudadb/aoudadb.github.io/blob/main/examples/p43-write-side/aouda.schema.json). Authorization for that stamp: the `set-identity` action ([Actions](../auth/authorization.md#actions)), which no other action implies.

### Server-time stamp (`serverTime`)

(**NativeClients, 0.4.0**)

A third sibling of `derived`: a `Timestamp` column the **server** stamps with its own UTC clock, so a sent-at or last-seen
time never comes from a device's clock.

```json
"Messages": {
  "columns": {
    "Id":       { "type": "Int64", "primaryKey": 1 },
    "Body":     { "type": "String" },
    "SentAt":   { "type": "Timestamp", "derived": { "serverTime": "insert" } },
    "EditedAt": { "type": "Timestamp", "derived": { "serverTime": "write" } }
  }
}
```

| Mode | Insert | Update | Upsert, key exists | Upsert, new key |
|---|---|---|---|---|
| `insert` | stamped | kept | kept | stamped |
| `write` | stamped | stamped | stamped | stamped |

- **Every write path stamps it**: insert, named mutations (`insert` / `update` / `upsert`), the row and batch HTTP
  endpoints, the write stream, route / tee targets (each target stamps its own), and bulk load with `applyTransforms`.
- **No caller value, ever.** A write that names the column — with a value or `null`, whoever the caller is —
  fails with `TRANSFORM_DERIVED_READONLY` (400) and writes nothing; `update` `set` / `setExpr` the same. A named mutation
  whose `values` / `set` / `setExpr` names it fails at apply with `SCHEMA_SERVER_TIME_COLUMN_NOT_BINDABLE`. A
  `preTransformed` bulk load into the table is refused with `BULK_LOAD_SERVER_TIME_REQUIRES_TRANSFORMS` — load
  historical times into an ordinary `Timestamp` column instead.
- **No expression reads a stamp.** A `derived` expression that names a server-time column is refused at apply: its value
  would disagree with the stamp on some write paths. Read the stamp itself.
- **One reading per request.** Every row of a batch, every route / tee hop and every row of a bulk-load job hold the same
  value. It is the primary's wall clock: **not monotonic** — two writes can read the same time, and a clock step backwards
  shows. Order by your key or a sequence, not by the stamp, when order matters.
- **Stored, not recomputed.** The value is written like any other cell (the WAL carries it), so a restart, a replay or a
  replica reads exactly what was stamped.
- **Declared on a `Timestamp` column only**, which is not a primary or partition key, not `unique` or `autoIncrement`,
  and has no `default`. An existing column cannot be turned into a stamp (its values were not the server's); add a new
  one. A stamp column added to a table that has rows must be `nullable: true`: the rows that predate it read `null`, and
  an update of such a row keeps it `null` for an `insert` stamp.

The presence pattern in [Named queries](named-queries.md) uses a `write` stamp for `LastHeartbeat`.

### `call` — string and rounding functions

`type: "call"` invokes a function from a **closed allowlist**. Names are lowercase and case-sensitive — `Upper` is unknown, `upper` is the function.

| `fn` | Args | Result |
|---|---|---|
| `upper` / `lower` | 1 | Case-folded with **invariant** culture, not the table's `culture` |
| `trim` | 1 | Leading and trailing whitespace removed |
| `concat` | 1 or more | Arguments stringified and joined |
| `substring` | 2 or 3 | `substring(s, start[, length])`. **`start` is 1-based** and must be ≥ 1; `length` must be ≥ 0. A `start` past the end yields `""` rather than an error |
| `round` | 2 | `round(value, digits)`, `digits` 0–28, **away from zero** (not banker's rounding). (**LoadSpeed S13, 0.4.0**) Of a decimal, a decimal at scale `digits`; of a `Double`, a `Double` |
| `roundTo` | 2 | `roundTo(value, step)`, `step` > 0, away from zero — this is the one for tick sizes and price increments. (**LoadSpeed S13, 0.4.0**) Of a decimal, a decimal at the larger of the two scales; of a `Double`, a `Double` |
| `cast` | 2 | `cast(value, "TypeName")`; the type must be a **string literal**. A decimal target is spelled with its precision and scale, `cast(value, "Decimal(18,6)")`, and rounds half away from zero to that scale (**LoadSpeed S13, 0.4.0**: plain `"Decimal"` is refused) |
| `min` / `max` | 2 or more | (**ADR 0072, 0.14.0**) The smallest or largest number |
| `abs` | 1 | (**ADR 0072, 0.14.0**) The absolute value; `abs` of the smallest `Int64` overflows |
| `eq` / `ne` | 2 | (**ADR 0072, 0.14.0**) Bool. Two `Date`, `Timestamp` or `Guid` values do not compare (an error) |
| `gt` / `gte` / `lt` / `lte` | 2 | (**ADR 0072, 0.14.0**) Bool; numbers or strings. Two `Date`, `Timestamp` or `Guid` values do not compare |
| `if` | 3 | (**ADR 0072, 0.14.0**) `if(condition, then, else)`: only the chosen branch is evaluated |
| `and` / `or` | 2 or more | (**ADR 0072, 0.14.0**) Bool; stops at the first operand that decides it |
| `not` | 1 | (**ADR 0072, 0.14.0**) Bool |

(**ADR 0072, 0.14.0**) The thirteen functions from `min` to `not` are also what a [formula](formulas.md#what-a-formula-may-contain) uses (with `cellRef`, which is valid only there).

```json
{
  "ticker": {
    "type": "String",
    "derived": {
      "type": "call",
      "fn": "upper",
      "args": [{ "type": "call", "fn": "trim", "args": [{ "type": "colRef", "col": "rawTicker" }] }]
    }
  },
  "priceAtTick": {
    "type": "Decimal",
    "precision": 18,
    "scale": 2,
    "derived": {
      "type": "call",
      "fn": "roundTo",
      "args": [{ "type": "colRef", "col": "rawPrice" }, { "type": "literal", "value": 0.05 }]
    }
  }
}
```

Rules worth knowing before you design around it:

- **Null propagates.** If *any* argument evaluates to null, the whole call returns null — it does not throw and does not substitute a default. Wrap in `coalesce` if you want one.
- **Decimals are exact** (**LoadSpeed S13, 0.4.0**). Arithmetic over a `Decimal(p,s)` column or a fractional literal computes at a fixed scale (`+` / `-` the larger, `*` the sum, `/` at least 6 places), a literal keeps the scale it is written with (`0.05` is scale 2), and a result past the type's digits is an error, never a silent `Double`. A computed decimal is `Decimal(38, s′)` whatever its operands' precisions, computed exactly and rounded once; a result of 38 digits or more is `400 EXPRESSION_OVERFLOW` (it was 18 digits). The value is then rounded half away from zero to the derived column's scale, and refused if it does not fit the column's precision (**1–38**). Full rules: [`Decimal(p,s)`](schema.md#decimalps-a-decimal-stored-as-a-scaled-integer-columnarcore-s13-020).
- **Integer arithmetic does not wrap** (**BL-1481, 0.15.0**). `+`, `-` and `*` over integer columns compute in 64 bits; a result that
  does not fit is an error, never a wrapped number. An insert, upsert, update or bulk load whose derived column's expression overflows for
  a row is refused whole with `EXPRESSION_OVERFLOW` (400; `rowErrors[0].index` names the row; nothing is written), and so is an update whose
  `setExpr` overflows for any matched row. A computed `select` item of a query or a formula cell that overflows is null. `UInt16`, `UInt32` and `UInt64`
  operands are numbers (**BL-1424, 0.15.0**): `u + 1` is an `Int64`; a `UInt64` above `Int64`'s maximum is an overflow beside integers
  or decimals and a `Double` beside a floating operand. A result the target column cannot hold (`u - 10` into a `UInt32`) is refused as
  `INVALID_REQUEST`.
- `cast` accepts only `Int32`, `Int64`, `Int16`, `Byte`, `UInt16`, `UInt32`, `UInt64`, `Double`, `Float32`, `Decimal(p,s)` (e.g. `"Decimal(18,6)"`, `p` up to 38; **LoadSpeed S13, 0.4.0** — plain `"Decimal"` is refused), `String`. **`Timestamp`, `Date`, `Guid`, `Bool`, and vector types are not castable.** Float→integer casts truncate toward zero, and a finite value outside the target range is an error rather than a silent wrap.
- Bucketing a timestamp is `dateTrunc` (`{"fn": "dateTrunc", "args": [{"type": "literal", "value": "day"}, <a Timestamp>]}`) or `dateBin`, in a derived column as in a query; `datePart`, `dateAdd` and `dateDiff` are there too (**Query-2**). A partition key's own bucketing is its partition-key function (`TruncateToDay` and friends).
- Unknown `fn`, wrong arity, or a non-literal `cast` type fails **schema apply** with `SCHEMA_EXPR_UNKNOWN_FUNCTION` — not at insert time. The same validation runs on the expressions of `namedQueries[].spec` and on `namedMutations[].setExpr`.

This is deliberately not a general expression language. It covers normalization — the tidying an ingest hop does — so that hop can be deleted. It does not cover lookups, I/O, or cross-row state; those are still [a service's job](division-of-responsibility.md). (**ADR 0072, 0.14.0**) A [formula](formulas.md) — the value of an `Expression` column — is the one place an expression may read another row (`cellRef`, by full primary key); insert-time transforms stay row-local, and a formula is never written through a transform.

---

## Check constraints

Named predicates. An empty `WhereClause` is rejected at apply. Failure → typed error; the row is not stored.

Check `op` values are the **row-evaluator** set only: `eq`, `ne`, `gt`, `gte`, `lt`, `lte`. That is smaller than the `call` set of a query spec's expressions, which `POST /query` and named-query execute use (`in`, `nin`, `like`, …). Apply refuses `in` / `nin` / `like` on a check (`not supported here`) — encode membership as `or` of `eq`. The operator is `ne`, not `neq`.

A null makes a comparison unknown, as in a query. A check rejects a row only when its predicate is false, so a null passes a
check such as `amount gt 0`; declare the column `nullable: false` (or add `{ "column": "amount", "op": "ne", "value": null }`)
to refuse nulls. `eq null` and `ne null` test IS NULL / IS NOT NULL. (**BL-1337, 0.15.0**)

A condition's number is read exactly beside an integer or decimal column, and a condition a query would refuse is refused at schema apply: a number with an exponent past ±1000, or a fraction of more than 18 places beside a `Decimal(p,18)`, is `400 QUERY_EXPR_TYPE` at `/tables/<t>/checks/<c>/…`, where it was stored and compared inexactly. The same holds for a `route` or `tee` `when` ([below](#route-and-tee)).

```json
{
  "checks": {
    "ticker_present": {
      "and": [{ "column": "ticker", "op": "ne", "value": "" }]
    }
  }
}
```

---

## `route` and `tee`

```json
{
  "tables": {
    "Ingest": {
      "columns": {
        "id": { "type": "Int64", "primaryKey": 1 },
        "kind": { "type": "String" },
        "ticker": { "type": "String" },
        "payload": { "type": "String" }
      },
      "transforms": [
        {
          "name": "to_quotes",
          "kind": "route",
          "when": { "and": [{ "column": "kind", "op": "eq", "value": "quote" }] },
          "to": "TradeQuote"
        },
        {
          "name": "to_trades",
          "kind": "route",
          "when": { "and": [{ "column": "kind", "op": "eq", "value": "trade" }] },
          "to": "Trade"
        }
      ]
    },
    "TradeQuote": { "columns": { } },
    "Trade": { "columns": { } }
  }
}
```

All `transforms` on one table must share one `kind`. `A → B → A` fails at **schema apply**, not as a runtime loop on the commit thread.

Insert a `kind=quote` row into `Ingest`: it is stored on `TradeQuote` only; subscribers to `Ingest` do not see it; subscribers to `TradeQuote` see one insert event. `tee` differs: the ingress row **is** stored, and copies go to every matching target.

The landing is an insert by the caller. The `where` of the caller's `write` statements on the target table is checked on the target row after derived columns and the identity stamp, and a refusal is the same `403` and code as `POST …/tables/{target}/rows` of that row. (**BL-1304, 0.9.0**)

`route` predicates must be both **disjoint** and **exhaustive**:

| Rows matched by `when` | Result |
|---|---|
| Exactly one | Routed to that target |
| More than one | `TRANSFORM_ROUTE_AMBIGUOUS` |
| None | `TRANSFORM_ROUTE_UNMATCHED` |

An unmatched row is an **error**, not a fallback — it does not stay on the ingress table. If you want a catch-all, declare it: a last route whose `when` is a condition that always holds, pointing at a quarantine table. `tee` has no such rule; a `tee` that matches nothing simply produces no copy, because the ingress row was stored anyway.

A `when` selects a row only when its predicate is true: a null compared is not selected, so a route with no other match refuses
the row (`TRANSFORM_ROUTE_UNMATCHED`) and a tee does not copy it; a `case when` over a null takes its `else`.

A `when`'s number is read exactly, and one a query would refuse is refused at schema apply, `400 QUERY_EXPR_TYPE` at `/tables/<t>/transforms/<i>/when/…` (the rules are those of [check constraints](#check-constraints)).

**Generated ids come back at the request's rows** (**next train**). When the targets generate `autoIncrement` values, the insert's
[`generatedValues`](../reference/http-api.md#post-apidatabasesdbtablesnamerows) answers each request row with the value its own
target generated, whichever target that was: index *i* is row *i* of the request, as for a plain insert. `columns` is every
generated column of the targets that took rows (a column named alike in two targets is one column), and a row's cell is `null` in a
column its target does not have, or where the row gave its own value. Four rows, the first and third routed to `Small` and the
second and fourth to `Large`, each target with an `autoIncrement` key `Id` that starts at 1, answer:

```json
"generatedValues": { "columns": ["Id"], "data": [[1, 1, 2, 2]] }
```

`Small`'s ids 1 and 2 at rows 0 and 2, `Large`'s ids 1 and 2 at rows 1 and 3. Before, a route
whose rows landed in more than one target answered only the last target's ids, placed by that target's own row positions: the other
targets' ids were missing, and the last's were reported against the wrong request rows. A route whose rows all land in one target
was right before and is unchanged.

**A tee's copy keeps its id spent** (**BL-2198, next train**). On an ingress with [retention](retention.md), a row below the horizon is
not stored in the ingress, but a `tee` still copies it, generated id and all. The ingress's counter never hands that id out again, also
after a restart, so a target keyed by the id never meets it twice; before, the counter recovered from the ingress's stored rows alone, and
after a restart a keyed target could refuse the next row as a duplicate key. An `autoIncrement` id is unique for the table's life
([Schema](schema.md#scenario-5-enable-autoincrement-on-an-existing-integer-column)).

---

## Failure semantics: the batch fails, the row does not skip

This is the operational difference between a transform and the application code it replaces, and it is the thing to design for before you move logic in.

**Transforms are evaluated for the whole batch before anything is written.** The order is derived → checks → route/tee, recursively through hops. The first row that fails any stage throws, and **nothing in the batch is stored** — not the failing row, and not the rows around it. There is no partial success and no per-row skip.

**One exception, for a `tee`:** that all-or-nothing rule covers evaluating the transforms. A `tee` commits the ingress rows first and writes the copies after, so a copy the target table then refuses (its own constraints on the landing write, a missing write grant, or row security) fails the request but leaves the ingress rows stored. A `route` stores no ingress row, but a route to **more than one** table writes its targets one after another, so the same holds there: a later target's refusal leaves the earlier targets' rows stored. On `stream_rows` such a frame is answered with the refusal as the frame's error — `AUTH_ROW_DENIED` for row security — and its ingress rows are stored once (before, the stream re-sent the frame one row at a time and stored every ingress row twice): do not re-send the frame as it is.

**Memory, and the other capacity refusals**. The server admits an insert's memory for the ingress rows **and every copy its routes and tees can make**, before it writes anything. An insert whose copies do not fit is refused whole: `503 MEMORY_BUDGET_EXCEEDED` with `Retry-After`, nothing stored in any table — re-send it after the delay, as for any capacity refusal. Plan the memory for it: a table with two tees asks for three times its rows' size (a chain `A → B → C` of tees, the same), however few rows a tee's `when` selects. A target pinned `HotOnly` whose pin is past its budget with the default backstop `RefuseWrites` ([When a pin cannot be honoured](hot-cold.md#when-a-pin-cannot-be-honoured)) is asked before anything is written too (**BL-1907, next train**): every table that takes rows of the request — each tee target, each route target, and every table those targets' own transforms reach (a chain's later hops) — and such a pin refuses the insert whole with the same `503 MEMORY_BUDGET_EXCEEDED` and `Retry-After`, nothing stored in any table. A direct target whose `when` selects no row of the request is not asked, so its pin refuses only the writes that reach it; the tables beyond a target that takes rows are all asked, whatever their own `when` would select. Before, the pin refused the copy only when it landed — after the ingress commit (or a route's earlier targets, or a chain's first hop) — so the rows before it were stored and the request was answered `500 WRITE_APPLIED_RESPONSE_FAILED`. Once the ingress rows are committed, a copy that fails for a reason no admission can rule out — the WAL's capacity, a full disk, a fault — is answered `500 WRITE_APPLIED_RESPONSE_FAILED`, with no `Retry-After`, on every write surface (`rows`, a branch insert, a named mutation, a seed; on `stream_rows` the error frame carries that code): **do not re-send it**, the ingress rows are stored; read the tables to see what landed. Before, such a refusal was answered `503` with `Retry-After` ("nothing was started") while the ingress rows were stored, and both SDKs re-sent it — a table with no key stored the rows once per attempt. A copy already under way is not cancelled when the request times out or the client goes away.

| Error | Raised when | HTTP |
|---|---|---|
| `CONSTRAINT_CHECK_VIOLATION` | A check predicate is false for a row | 400 |
| `EXPRESSION_OVERFLOW` | (**BL-1481, 0.15.0**) A `setExpr`, or a derived column's expression, overflowed 64-bit integer or 38-digit decimal arithmetic (18 digits before Query-3) for a row; nothing written | 400 |
| `TRANSFORM_DERIVED_READONLY` | Caller supplied a value for a derived column | 400 |
| `TRANSFORM_ROUTE_UNMATCHED` | No `route` matched a row | 400 |
| `TRANSFORM_ROUTE_AMBIGUOUS` | More than one `route` matched a row | 400 |
| `SCHEMA_EXPR_UNKNOWN_FUNCTION` | Schema apply: unknown `call` `fn`, bad arity, or invalid `cast` type literal | 400 |

The error names the **table and the check or transform**, not the row index. With a 5 000-row batch, "check `price_positive` on `TradeQuote` rejected the row" does not tell you which one.

Two consequences worth planning around:

- **A service that used to filter rows now has a batch that fails.** Code that quietly dropped a malformed tick and carried on becomes an ingest that rejects 5 000 good ticks because of one. Decide deliberately: keep the permissive filter in the producer and use checks as an assertion about data that should never occur, or move the strictness in and accept that the feeder must handle a 400 by splitting and retrying.
- **Route exhaustiveness is a schema obligation.** A vendor adding a new `kind` value takes ingestion down at the next batch. A declared catch-all route to a quarantine table turns that into rows you can inspect.

There is no dead-letter mechanism inside Aouda. Quarantine is something you build out of an ordinary table plus a catch-all route.

---

## Bulk load is loud

Bulk load **bypasses** the normal commit path (segment ship). Per-row transforms on that path are a throughput disaster, and silently skipping them is worse.

A table with derived columns, checks, or transforms **rejects** `:begin` unless the caller declares intent:

| Flag | Meaning |
|---|---|
| `applyTransforms: true` | Accept the per-row slow path. Post-load MQ rebuild is the **landing-table** set (transitive closure of the transform graph). |
| `preTransformed: true` | Data already matches the target shape. Rebuild MQs for the **loaded** table only. |

Both flags → `BULK_LOAD_TRANSFORM_INTENT_CONFLICT`. Neither → `BULK_LOAD_TRANSFORM_INTENT_REQUIRED`.

HTTP `:begin` body includes the same flags as the C# client and CLI.

**Backfill** is a separate chunked operation (`aouda table backfill`): create the transform first so live writes are captured, then backfill closed partitions, retryable per chunk. Never ClickHouse-`POPULATE`-shaped.

### Write amplification

Transforms are not free. Small batches pay more; large batches amortize. Treat **batch size as a tuning parameter** (the 2 000-row ingest chunk is in the amortized region). Measure before you put a hot path through three `tee`s.

---

## Unique and `references`

```json
{
  "columns": {
    "email": { "type": "String", "unique": true },
    "orgId": { "type": "Int64", "references": "Org.id" }
  }
}
```

Duplicates on a unique non-PK column are rejected across HRA, hot, and cold. `references` is **runtime** RESTRICT validation (not catalog decoration). Enforced on REST, write-stream, and embedded insert/update/upsert. Cost is opt-in per column.

---

## Worked example: replace an ingest service

**Before:** a .NET worker reads a vendor file, drops empty tickers, keeps `quote` and `trade`, copies timestamps, and inserts in 2 000-row chunks.

**After** (derived uses `ScalarExprNode`; `ne` not `neq`; landing tables declare the same columns):

```json
{
  "tables": {
    "VendorTick": {
      "columns": {
        "id": { "type": "Int64", "primaryKey": 1, "autoIncrement": true },
        "kind": { "type": "String" },
        "ticker": { "type": "String" },
        "ts": { "type": "Timestamp" },
        "tsUtc": { "type": "Timestamp", "derived": { "type": "colRef", "col": "ts" } },
        "volumeRaw": { "type": "Int64" },
        "volume": {
          "type": "Int64",
          "derived": { "type": "colRef", "col": "volumeRaw" }
        }
      },
      "checks": {
        "ticker_nonempty": {
          "and": [{ "column": "ticker", "op": "ne", "value": "" }]
        }
      },
      "transforms": [
        {
          "name": "quotes",
          "kind": "route",
          "when": { "and": [{ "column": "kind", "op": "eq", "value": "quote" }] },
          "to": "EquityQuote"
        },
        {
          "name": "trades",
          "kind": "route",
          "when": { "and": [{ "column": "kind", "op": "eq", "value": "trade" }] },
          "to": "EquityTrade"
        }
      ]
    },
    "EquityQuote": {
      "columns": {
        "id": { "type": "Int64", "primaryKey": 1 },
        "kind": { "type": "String" },
        "ticker": { "type": "String" },
        "ts": { "type": "Timestamp" },
        "tsUtc": { "type": "Timestamp" },
        "volumeRaw": { "type": "Int64" },
        "volume": { "type": "Int64" }
      }
    },
    "EquityTrade": {
      "columns": {
        "id": { "type": "Int64", "primaryKey": 1 },
        "kind": { "type": "String" },
        "ticker": { "type": "String" },
        "ts": { "type": "Timestamp" },
        "tsUtc": { "type": "Timestamp" },
        "volumeRaw": { "type": "Int64" },
        "volume": { "type": "Int64" }
      }
    }
  }
}
```

The worker becomes: parse the file, `InsertAsync` (or write-stream) in 2 000-row batches. Empty tickers fail the check. Other `kind` values stay on `VendorTick` or fail a tighter check — declare that explicitly. Named queries over `EquityQuote` never see ingest leftovers.

HTTP insert (a key of a principal that may `write` the tables, **admin** listener):

```bash
curl -X POST http://localhost:5433/api/databases/trading/tables/VendorTick/rows \
  -H "Authorization: Bearer $AOUDA_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "database": "trading",
    "table": "VendorTick",
    "columns": ["kind", "ticker", "ts", "volumeRaw"],
    "data": [["quote"], ["AAPL"], ["2026-08-14T12:00:00Z"], [100]]
  }'
```

The body's rows are column arrays (**Lead S12, 0.6.0**: `"rows": [{…}]` is refused `400 ROW_OBJECTS_UNSUPPORTED`).

Assert: `GET`/`query` on `VendorTick` does not contain that row; `EquityQuote` does; one change event on `EquityQuote`.

C# (`Aouda.Client`, admin listener, a backend's key — this is ingest, not a browser):

```csharp
await client.GetTable("VendorTick").InsertAsync(
[
    new Dictionary<string, object?>
    {
        ["kind"] = "quote",
        ["ticker"] = "AAPL",
        ["ts"] = "2026-08-14T12:00:00Z",
        ["volumeRaw"] = 100L,
    }
]);

Assert.Equal(0, await client.GetTable("VendorTick").CountAsync());
Assert.Equal(1, await client.GetTable("EquityQuote").CountAsync());
```

TypeScript (same contract):

```typescript
await client.table("VendorTick").insertMany([
  { kind: "quote", ticker: "AAPL", ts: "2026-08-14T12:00:00Z", volumeRaw: 100 },
]);
```

---

## Troubleshooting

| Symptom | Cause | Action |
|---|---|---|
| Schema apply `SCHEMA_TRANSFORM_CYCLE` | `A → B → A` | Break the cycle; use `tee` only when you mean two stored rows |
| Mix of `route` and `tee` rejected | One kind per table | Split tables or pick one kind |
| Bulk load `BULK_LOAD_TRANSFORM_INTENT_REQUIRED` | Compute-bearing table, no flag | Pass exactly one of `applyTransforms` / `preTransformed` |
| MQ over source empty after adding `route` | Events follow storage | Query/subscribe the **target**, or use `tee` |
| Unique violation on upsert | Existing row counted | Upsert excludes the existing PK from the unique check; a **different** row colliding still fails |
| Slow 100-row ingest | Write amplification | Increase batch size; avoid stacking `tee`s on the hot path |
| `SCHEMA_EXPR_UNKNOWN_FUNCTION` on apply | Unknown `fn`, wrong arity, or a `cast` type that is not a string literal | Check the [allowlist](#call--string-and-rounding-functions); names are lowercase (`upper`, not `Upper`). There is no `toLower` / `toUpper` — use `lower` / `upper`. The apply error names those when you send the C# spellings |
| Check apply refuses `in` / `like` | Checks use the row-evaluator operators, not the wire set | Encode membership as `or` of `eq`; keep `like` on named-query execute, not on a check |
| A derived `call` column is unexpectedly null | Any argument was null; calls propagate null | Wrap the argument in `coalesce` |
| Rounded price is off by one at `.5` | `round` / `roundTo` are away-from-zero, not banker's | Expected; adjust the check or the expectation |
| Whole batch rejected for one bad row | Transforms are all-or-nothing per batch | [Failure semantics](#failure-semantics-the-batch-fails-the-row-does-not-skip) — split and retry, or add a catch-all route |

---

## Not in this release

- Loops, branch trees, or calls out of process (embedded functions / Tier 3).
- Transforms that fire on bulk load without an explicit intent flag (deliberately loud).
- Mixing named mutations into a transform graph.
- `cast` to `Timestamp`, `Date`, `Guid`, `Bool`, or a vector type.
- A built-in dead-letter queue. Quarantine is a table plus a catch-all `route`.

---

## Related

- [Division of responsibility](division-of-responsibility.md)
- [Adopting Aouda](adoption.md) — where moving ingest logic sits in a migration
- [Bulk load](bulk-load.md)
- [Bulk mutations](bulk-mutations.md) (expression substrate)
- [HTTP API](../reference/http-api.md)
