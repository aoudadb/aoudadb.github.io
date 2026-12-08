---
title: "Bulk Mutations"
nav_order: 16
parent: "Guides"
---

# Bulk Mutations — UPDATE, DELETE, TRUNCATE, RETURNING, and Computed Columns

_Status: Shipped (P27 — S1 through S7)_
_Primary phases: P27_
_Primary task folder: `docs/tasks/BulkMutations-*.md`_
_ADR: `docs/decisions/0037-bulk-mutation-expressions.md`_

---

## Start Here

| If you want to... | Go to |
|---|---|
| Set `col = col + 1` without reading first | §3 Expression SET values |
| Delete all rows from a table | §4 TRUNCATE |
| Delete at most N rows safely | §5 DELETE with LIMIT |
| Know which rows changed after an update/delete | §6 RETURNING |
| Send multiple updates in one round-trip | §7 Batch mutation |
| Compute columns server-side without storing them | §8 Expression SELECT |
| Run bulk mutations from Studio | §9 Studio bulk mutation panel |
| See working code for common scenarios | §10 Common patterns |
| See all endpoints and client methods | §11 API coverage matrix |
| Diagnose an error | §12 Troubleshooting |

---

## 1. What Bulk Mutations Are (and Why They Exist)

A **bulk mutation** changes zero or more rows that match a WHERE predicate in a single server-
side operation. Aouda has supported WHERE-based `UPDATE` and `DELETE` since its initial
release — this guide covers the extended surfaces added in P27:

| Gap before P27 | P27 solution |
|---|---|
| `SET col = col + 1` required read → compute → write (two round-trips) | Expression SET: `col = col + 1` evaluated server-side |
| Could not `DELETE` more than N rows safely without looping in application code | `LIMIT` on DELETE with `hasMore` sentinel |
| No way to clear a table without a WHERE clause (safety guard blocked it) | Explicit `TRUNCATE` with its own authorization scope |
| No way to see which rows changed without a follow-up query | `RETURNING` clause: returns affected rows in the mutation response |
| Multiple update/delete calls → multiple round-trips | Batch mutation: multiple operations in one HTTP call |
| `SELECT price * 0.9 AS discounted` required client-side math | Expression SELECT: computed columns evaluated server-side |

All mutations go through Aouda's write-ahead log (WAL) and are fully crash-safe and
replication-aware. Expression SET values are resolved to concrete values before the WAL record
is written — no expression AST is ever stored in WAL.

---

## 2. Safety Guardrails

### WHERE is required by default

`UPDATE` and `DELETE` require a `where`. A request with none returns `400 INVALID_REQUEST` at `/where`. This guard is enforced
at both the client and server. A `where` of the literal `true` is an explicit "every row" and is accepted; an `and` or `or` with no
arguments is not a `where` (below).

`TRUNCATE` is the intentional escape hatch for table-wide clears and has its own distinct
authorization scope to prevent accidental use.

### A write's `where` is a query expression

(**Query-3, next train**) The `where` of `PATCH` and `DELETE …/tables/{name}/rows`, of each operation of
`POST …/tables/{name}/rows/batch` and of a named mutation is an **expression of type `Bool`** over the table's columns: the node a
query's `where` is (see [Query execution](query.md#filtering-with-where)). A delete's `orderBy` is a list of order items,
`{expr, descending?}`.

<!-- golden: write-where -->
```json
{
  "database": "shop",
  "where": {"type": "call", "fn": "eq", "args": [{"type": "colRef", "col": "status"}, {"type": "literal", "value": "cancelled"}]}
}
```

That is the body of `DELETE /api/databases/shop/tables/orders/rows`: it deletes every order whose `status` is `cancelled`.

- **The rows a write reaches are the rows a read of the same `where` returns**, in the same three-valued logic: a comparison
  with a null operand is UNKNOWN and keeps no row, so `ne(status, 'paid')` does not reach a row whose `status` is null. Name
  nulls with `isNull` / `isNotNull`; comparing with a `null` literal is `400 QUERY_NULL_COMPARISON`.
- **A refusal is a read's refusal**, with its code and a `path` into the body (`/where/args/0/col`,
  `/operations/2/where`): `COLUMN_NOT_FOUND`, `QUERY_EXPR_TYPE`, `SCHEMA_EXPR_UNKNOWN_FUNCTION`, and so on. It comes before any row
  is touched. A batch is checked whole before its first operation runs.
- **A write's `where` names its table's columns only.** A `source` on a `colRef` is `QUERY_SOURCE_NOT_IN_SCOPE`, a `param` is
  `QUERY_PARAM_UNBOUND` and an `ifParam` is `NAMED_QUERY_OPTIONAL_PREDICATE_INVALID`, except in a named mutation (below).
- **`and` and `or` take at least two arguments.** An `and` with none is refused like any call with the wrong arity:
  `400 SCHEMA_EXPR_UNKNOWN_FUNCTION` at `/where/fn`. The old empty clause is not a way to say "every row"; `true` is.
- **The old form is refused by name.** A `where` written as `{"and": [...]}`, `{"or": [...]}`, `{"groups": [...]}` or a single
  `{"column", "op", "value"}`, and a delete's `orderBy` item written `{"column": ...}`, answer `400 QUERY_FORM_RETIRED` with the
  `path` of the value (`/where`, `/operations/1/where`, `/orderBy/0/column`), naming the replacement and protocol 4. Nothing is
  written. (A policy statement's `where` keeps the old form: this is the write request.)
- **A delete's `orderBy` names columns.** Each item is `{"expr": {"type": "colRef", "col": "createdAt"}, "descending": false}` with
  no `source`: any other expression is `400 QUERY_STAGE_INVALID` at `/orderBy/{i}/expr`, an unknown column `COLUMN_NOT_FOUND`, and
  an empty `orderBy` list is refused.

**Named mutations.** A declared mutation's `where` and `orderBy` take the same shapes ([Named queries](named-queries.md#named-mutations)).
Its `where` may also hold `param` nodes, typed by the column they are compared with, and `ifParam` conjuncts: an
`{"type": "ifParam", "param": "status", "then": …}` that is a top-level `and` argument applies when the caller gave the parameter
and is dropped when the caller did not. A `where` left with no conjunct at all is refused (`NAMED_MUTATION_BIND_FAILED`): it would
reach every row. An optional parameter the caller left out and that a comparison names binds as `isNull` (`eq`) or
`isNotNull` (`ne`) of the column; one left out of an `in` list is `NAMED_QUERY_PARAM_REQUIRED`.

### Authorization

- `UPDATE` requires a **`write`** statement on the table, `DELETE` a **`delete`** statement.
- `TRUNCATE` requires a **`delete`** statement with **no `where`**: it empties the whole table. A principal whose `delete` statement has a
  `where` receives 403. The built-in roles `writer` and `admin` hold an unconditional one.

### Row conditions

- **A statement's `where` is checked on every mutation**, including expression SET values: the rows an update or delete can match are
  scoped by the `where` of the caller's `write` / `delete` statements, and an update's new row must satisfy a `write` statement's
  `where`, else the mutation returns `403 AUTH_ROW_DENIED`, regardless of the expression type.
- **A condition on the partition column** scopes a mutation to the partitions it admits. An expression SET value
  cannot move a row outside them.

---

## 3. Expression SET Values

### What it does

Instead of reading a value, modifying it on the client, and writing it back, expression SET
lets the server evaluate the mutation in place:

```sql
-- Classic two-round-trip pattern (before P27):
-- 1. SELECT price FROM orders WHERE status = 'active'
-- 2. UPDATE orders SET price = <client-computed> WHERE status = 'active'

-- P27 single-round-trip:
UPDATE orders SET price = price * 0.9 WHERE status = 'active'
```

### Operator map

| Operator | Meaning | Wire representation |
|---|---|---|
| `$inc` | Add a literal to the column | `{ "$inc": N }` |
| `$dec` | Subtract a literal from the column | `{ "$dec": N }` |
| `$mul` | Multiply the column by a literal | `{ "$mul": N }` |
| `$div` | Divide the column by a literal | `{ "$div": N }` |
| `$col` | Copy the value from another column | `{ "$col": "colName" }` |
| `$ifNull` | Return first non-null value (COALESCE) | `{ "$ifNull": ["$colName", fallback] }` |

#### String and rounding operators

These map onto the same `call` allowlist the schema uses for [derived columns](insert-transforms.md#call--string-and-rounding-functions), so the semantics are identical in both places.

| Operator | Meaning | Example |
|---|---|---|
| `$upper` / `$lower` | Case-fold, invariant culture | `{ ticker: { $upper: true } }` |
| `$trim` | Strip leading/trailing whitespace | `{ ticker: { $trim: true } }` |
| `$concat` | Join parts (columns and literals) | `{ key: { $concat: [{ $col: "venue" }, "-", { $col: "ticker" }] } }` |
| `$substring` | `start` (1-based), or `[start, length]` | `{ prefix: { $substring: [1, 3] } }` |
| `$round` | Round to N decimal places, away from zero | `{ price: { $round: 2 } }` |
| `$roundTo` | Round to a step — tick sizes | `{ price: { $roundTo: 0.05 } }` |
| `$cast` | Convert to a named type | `{ qty: { $cast: "Int64" } }` |

`$upper`, `$lower`, and `$trim` take `true` to operate on the column itself. The unary and single-argument forms default to the column being set, so `{ price: { $round: 2 } }` means "round `price` to 2 places".

Null propagates: if any argument is null the result is null. `$cast` accepts only the numeric types plus `String` — not `Timestamp`, `Date`, `Guid`, `Bool`, or vectors; a decimal is named with its precision and scale, `{ price: { $cast: "Decimal(18,2)" } }` (**LoadSpeed S13, 0.4.0**: plain `"Decimal"` is refused). An unknown operator throws client-side before any request is sent.

Operators can be combined with literal values in the same `.update()` call. Literal values
(unchanged keys) continue to use the existing `set` wire field and are unaffected by the new
expression path.

### TypeScript client

```ts
import { createAoudaClient, fx } from '@aouda/client';

const client = createAoudaClient({ serverUrl: 'http://localhost:5433', database: 'shop' });

// Apply 10% discount to all active products: the rows are an expression, the values follow
await client.table('products').update(
  fx.eq(fx.col('status'), fx.lit('active')),
  {
    price:     { $mul: 0.9 },           // price * 0.9
    discount:  { $inc: 10 },            // discount + 10
    updatedAt: new Date(),              // literal — unchanged path
    note:      { $ifNull: ['$note', 'Price adjusted'] }, // COALESCE(note, 'Price adjusted')
  });

// Increment attempts counter and copy lastError from prevError
await client.table('jobQueue').update(
  fx.eq(fx.col('status'), fx.lit('retrying')),
  {
    attempts: { $inc: 1 },
    lastError: { $col: 'prevError' },   // lastError = prevError
  });
```

### .NET client

```csharp
using Aouda.Abstractions;
using Aouda.Client;
using static Aouda.Abstractions.Query.Ex;

var client = new AoudaClient("http://localhost:5433", "shop");

// The rows are an expression (Ex); the values come from a fluent SetExprBuilder
await client.GetTable("products").UpdateAsync(
    Eq(Col("status"), Literal("active")),
    set => set
        .Set("price",     s => s.Mul(0.9))                // price * 0.9
        .Set("discount",  s => s.Inc(10))                 // discount + 10
        .Set("updatedAt", DateTime.UtcNow)                // literal is still fine
        .Set("note",      s => ExprBuilder.Coalesce(ExprBuilder.Col("note"), ExprBuilder.Literal("Price adjusted"))));

// Or pass a dictionary for pure literal updates:
await client.GetTable("orders").UpdateAsync(
    Gt(Col("id"), Literal(10)),
    new Dictionary<string, object?> { ["status"] = "shipped" });
```

### HTTP

The `PATCH /api/databases/{db}/tables/{name}/rows` endpoint now accepts an optional `setExpr`
field alongside the existing `set` field. Each `setExpr` value is a query-spec expression, the same nodes a `select` item or a
`where` is made of (**Query-3, next train**).

```http
PATCH /api/databases/shop/tables/products/rows HTTP/1.1
Content-Type: application/json

{
  "database": "shop",
  "where": {"type": "call", "fn": "eq", "args": [{"type": "colRef", "col": "status"}, {"type": "literal", "value": "active"}]},
  "set": {
    "updatedAt": "2026-06-23T12:00:00Z"
  },
  "setExpr": {
    "price":    { "type": "arithmetic", "op": "*", "left": { "type": "colRef", "col": "price" },    "right": { "type": "literal", "value": 0.9 } },
    "discount": { "type": "arithmetic", "op": "+", "left": { "type": "colRef", "col": "discount" }, "right": { "type": "literal", "value": 10 } },
    "note":     { "type": "coalesce", "args": [{ "type": "colRef", "col": "note" }, { "type": "literal", "value": "Price adjusted" }] }
  }
}
```

**Response:**

```json
{
  "rowsUpdated": 47,
  "executionMs": 14
}
```

When both `set` and `setExpr` target the same column, the literal `set` value wins.

### How it works internally

1. The server deserializes `setExpr` nodes and validates that all `$col` / `ColRef` references
   name columns that exist in the table schema. Unknown column names → 400.
2. For each matching row, the engine evaluates each expression node against the current row
   snapshot, producing a concrete value.
3. The concrete values are written to the HRA and WAL — no expression AST is stored in the
   WAL. Crash recovery and replication replay see only resolved values.
4. The row conditions are checked on the row the update commits, the same as for literal SET values.

### Limitations

- Division by zero in an expression returns `null` for that row's column value (no exception).
- `$col` can only reference columns in the same row — no subqueries or cross-table references.
- **A write whose `where` is an equality on a `Timestamp` or `Date` key** (**Query-3, next train**) is a documented trade-off, not a
  fault: it does not take the keyed-buffer delete or the partition pruning that an equality on another key type takes, and the scan
  answers instead. The rows reached are the same; only the speed differs.
- `LIMIT` on `UPDATE` is not supported (only `DELETE` supports `LIMIT` and `ORDER BY`). It is **refused**, not ignored: a .NET or
  embedded update on a table handle narrowed by `Limit` (or `Select`, `OrderBy`, `Skip`) throws `InvalidOperationException`, and a
  batch update operation with `limit` or `orderBy` is `400 INVALID_REQUEST` (before, an embedded update and a batch update with a
  limit updated every match).

---

## 4. TRUNCATE

### What it does

`TRUNCATE` clears all rows from a table in a single atomic operation, leaving the table schema
intact. It is faster than a `DELETE` whose `where` is `true` because it does not evaluate a predicate and
does not log individual row deletions.

```ts
// TypeScript
await client.table('auditLog').truncate();
```

`truncate()` is the whole table: the TypeScript table handle has no condition to attach to it, and the .NET client and the embedded
package refuse it on a handle narrowed by a condition, a `limit` or any other narrowing (`InvalidOperationException`; before, an
embedded narrowed `TruncateAsync()` emptied the table). Use `delete()` with a `where` for some of the rows.

(**Query-3, next train**) A committed `TRUNCATE` is one **`truncated`** notice in the table's change stream, between the changes around it: a subscriber's SDK drops every row it holds and goes on with the changes that follow. Before, a subscriber was told nothing and kept showing the rows that were gone. See [Real-time streaming](real-time.md).

```csharp
// .NET
await client.GetTable("auditLog").TruncateAsync();
```

```http
POST /api/databases/appdb/tables/auditLog/truncate HTTP/1.1
Content-Type: application/json

{
  "database": "appdb"
}
```

**Response:**

```json
{
  "rowsDeleted": 15000,
  "executionMs": 3
}
```

### Authorization requirement

`TRUNCATE` requires an unconditional `delete` statement on the table (no `where`). A principal without one
receives `403 AUTH_POLICY_DENIED`, whose `remedy` is the statement to grant. Give it that statement,
or use a principal with the role `writer` or `admin`.

```bash
# Attempt with a conditional statement only → 403
curl -X POST http://localhost:5433/api/databases/appdb/tables/auditLog/truncate \
  -H "Authorization: Bearer $AOUDA_KEY" \
  -H "Content-Type: application/json" \
  -d '{ "database": "appdb" }'
# → 403 AUTH_POLICY_DENIED
```

### Durability and crash safety

`TRUNCATE` is fully durable. It emits a single WAL record inside a mini-transaction envelope.
If the server crashes immediately after `TRUNCATE` completes, the table will be empty on
restart — the schema is intact and data loss is intentional. Replication propagates the
truncate to all replicas.

Tables with no primary key are correctly truncated. The WAL record is table-wide and does not
depend on primary key values.

### ⚠ Irreversibility warning

`TRUNCATE` is not undoable. There is no `ROLLBACK`. Studio prompts for explicit confirmation.
Use branches if you need a safety net:

```ts
// Create a branch before truncating in production
await client.branches.create({ name: 'pre-truncate-backup', from: 'main' });
await client.table('auditLog').truncate();
```

The branch holds every row the table had when it was created, including rows still in the write buffer (
before, a branch lacked the buffered rows, so a safety net taken right after a write missed it). The rows stay readable **through
the branch** (`POST …/branches/{name}/query`) after the truncate. A branch merge applies schema changes only: it does not bring
the rows back into `main` — copy them back yourself if you need them there. A table at durability `memory` is empty in a branch.

### TRUNCATE vs DELETE … WHERE

| Aspect | TRUNCATE | DELETE … WHERE |
|---|---|---|
| Requires WHERE | No | Yes |
| Authorization | `Truncate` scope | Write permission |
| Speed | O(1) | O(rows scanned) |
| Selective deletion | No — always all rows | Yes |
| Schema preserved | Yes | Yes |
| Crash-safe | Yes | Yes |
| WAL records | 1 (table-wide) | 1 per deleted row |
| `hasMore` sentinel | N/A | Yes (when LIMIT used) |

---

## 5. DELETE with LIMIT (Safe Rolling Delete)

### What it does

Giving a `delete` a `limit` of `N` instructs the server to delete at most `N` of the rows its `where` selects, in the
`orderBy` order. The `response.hasMore` field indicates whether additional matching rows remain.

This enables **safe rolling deletes** — a common pattern for archiving or purging large
datasets without overwhelming the WAL or blocking other writes.

### TypeScript client

```ts
const cutoff = new Date(Date.now() - 30 * 24 * 60 * 60 * 1000); // 30 days ago

let hasMore = true;
while (hasMore) {
  const result = await client.table('auditLog').delete(
    fx.lt(fx.col('createdAt'), fx.lit(cutoff)),
    {
      orderBy: [fx.col('createdAt')],   // deterministic order (an expression, or desc(...) for descending)
      limit: 1000,
    });

  console.log(`Deleted ${result.rowsAffected} rows`);
  hasMore = result.hasMore;

  if (hasMore) {
    await new Promise(r => setTimeout(r, 100)); // brief pause between chunks
  }
}
```

### .NET client

```csharp
var cutoff = DateTime.UtcNow.AddDays(-30);
bool hasMore = true;

while (hasMore)
{
    var result = await client.GetTable("auditLog").DeleteAsync(
        Lt(Col("createdAt"), Literal(cutoff)),
        orderBy: new[] { Col("createdAt").Asc() },
        limit: 1000);

    Console.WriteLine($"Deleted {result.RowsDeleted} rows");
    hasMore = result.HasMore;

    if (hasMore)
        await Task.Delay(100);
}
```

### HTTP

```http
DELETE /api/databases/appdb/tables/auditLog/rows HTTP/1.1
Content-Type: application/json

{
  "database": "appdb",
  "where": {"type": "call", "fn": "lt", "args": [{"type": "colRef", "col": "createdAt"}, {"type": "literal", "value": "2026-01-01T00:00:00Z"}]},
  "orderBy": [{"expr": {"type": "colRef", "col": "createdAt"}, "descending": false}],
  "limit": 1000
}
```

**Response:**

```json
{
  "rowsDeleted": 1000,
  "hasMore": true,
  "executionMs": 22
}
```

When `hasMore` is `false`, no more rows match the predicate.

### Ordering and determinism

- `orderBy` is a list of order items whose expressions are columns of the table (see above for what else is refused). When it is
  provided, the engine identifies the lowest-N matching row IDs by ordered
  scan, then deletes exactly those rows. The `limit` count guarantee is strict — never more
  than `limit` rows are deleted.
- When `orderBy` is **omitted**, the engine deletes an arbitrary subset of matching rows. This
  is non-deterministic but still bounded by `limit`. The server emits a warning in this case.
  **Always provide `orderBy` for production rolling-delete loops.**

---

## 6. RETURNING Clause

### What it does

`RETURNING` returns data about the rows that were affected by an `UPDATE` or `DELETE`, in the
same response that reports the mutation result. This avoids a follow-up `SELECT` when you need
to know what changed.

### Semantics

| Operation | RETURNING returns |
|---|---|
| `UPDATE` | **Post-update** values (the new values after the SET is applied) |
| `DELETE` | **Pre-delete** values (the values that existed before deletion) |

### TypeScript client

```ts
// Update sessions and get back which user IDs were affected
const result = await client.table('sessions').update(
  fx.lt(fx.col('expiresAt'), fx.lit(new Date())),
  { status: 'expired' },
  { returning: ['id', 'userId', 'expiresAt'] }
);

for (const row of result.rows) {
  console.log(`Expired session ${row.id} for user ${row.userId}`);
}
console.log(`Total expired: ${result.rowsAffected}`);
```

```ts
// Delete and capture what was removed
const result = await client.table('sessions').delete(
  fx.lt(fx.col('expiresAt'), fx.lit(new Date())),
  { returning: ['id', 'userId'] });

for (const row of result.rows) {
  await auditLog.record('session_deleted', row);
}
```

### .NET client

```csharp
// Update and capture affected rows
var result = await client.GetTable("sessions").UpdateAsync(
    Lt(Col("expiresAt"), Literal(DateTime.UtcNow)),
    new Dictionary<string, object?> { ["status"] = "expired" },
    returning: ["id", "userId", "expiresAt"]);

foreach (var row in result.Rows)
    Console.WriteLine($"Expired session {row["id"]} for user {row["userId"]}");

// Delete with RETURNING
var deleted = await client.GetTable("sessions").DeleteAsync(
    Lt(Col("expiresAt"), Literal(DateTime.UtcNow)),
    returning: ["id", "userId"]);
```

### HTTP

```http
PATCH /api/databases/appdb/tables/sessions/rows HTTP/1.1
Content-Type: application/json

{
  "database": "appdb",
  "where": {"type": "call", "fn": "lt", "args": [{"type": "colRef", "col": "expiresAt"}, {"type": "literal", "value": "2026-06-23T12:00:00Z"}]},
  "set": { "status": "expired" },
  "returning": ["id", "userId", "expiresAt"]
}
```

**Response:**

```json
{
  "rowsUpdated": 3,
  "executionMs": 9,
  "rows": {
    "columns": ["id", "userId", "expiresAt"],
    "types":   ["Int64", "String", "Timestamp"],
    "data":    [[101, 102, 103], ["u1", "u2", "u3"], ["2026-06-23T11:00:00Z", "...", "..."]],
    "rowCount": 3
  }
}
```

RETURNING responses use the same columnar format as query results. Specify `["*"]` to return
all columns:

```json
{ "returning": ["*"] }
```

**Values in `rows`** (**Query-3, next train**). A `returning` cell is written in the forms an answer of `POST …/query` uses, and `types` names each
column as that answer does: a `Decimal(p,s)` column is `"Decimal(18,2)"` (never the bare `Decimal`) and its cells are **strings at the
column's scale**, a `Timestamp` is ISO text in UTC with a `Z`, a `Date` is `yyyy-MM-dd`, and a `Float32` / `Double` that is not finite is
`"NaN"`, `"Infinity"` or `"-Infinity"`. Before, a decimal was a JSON number and a `Timestamp` was a number of ticks, which a reader had to
know how to turn back. For example, raising an order's amount:

```json
{
  "rowsUpdated": 1,
  "executionMs": 4,
  "rows": {
    "columns": ["id", "amount", "placedAt"],
    "types":   ["Int64", "Decimal(18,2)", "Timestamp"],
    "data":    [[7], ["1250.00"], ["2026-12-01T06:00:00Z"]],
    "rowCount": 1
  }
}
```

The SDKs read these forms by `types`: the C# client gives a `decimal` (a `Decimal128` for a column of more than 28 digits) and a `DateTime`, and `@aouda/client` gives a decimal as a
string, never a `number`. An **embedded** engine hands back its own values (a `decimal`, a `DateTime`) and names the same `Decimal(p,s)` in its types.

### When RETURNING returns 0 rows

When the `where` matches no rows, `rowsUpdated` / `rowsDeleted` is `0` and `rows` is
an empty columnar result (with the correct column schema but zero rows). This is not an error.

### Performance note

RETURNING uses a secondary scan of the affected row IDs after the mutation. For result sets up
to 10,000 rows, the overhead is typically less than 2× the base mutation time. For very large
RETURNING sets, consider whether a follow-up query with the same `where` would be more
appropriate.

---

## 7. Batch Mutation

### What it does

Batch mutation executes multiple update/delete operations against the same table in a single
HTTP round-trip. All operations are applied sequentially in the order given. Each operation has its own `where` (an expression, as
above) and SET values.

⚠️ **A batch is not one transaction** (**BL-843**): each operation commits on its own, so when one fails, the operations before it
stay applied. Re-sending the whole batch applies them again — which matters for `$mul` / `$inc`-style expression SETs like the
ones below. [HTTP API — `rows/batch`](../reference/http-api.md#post-apidatabasesdbtablesnamerowsbatch) lists what each answer
means for what was applied, and what to re-send.

This is useful when different subsets of rows need different transformations:

```ts
// Apply different discounts to different customer tiers — one round-trip
await client.table('products')
  .batch([
    {
      where: fx.eq(fx.col('tier'), fx.lit('gold')),
      update: { price: { $mul: 0.8 } },       // 20% off for gold tier
    },
    {
      where: fx.eq(fx.col('tier'), fx.lit('silver')),
      update: { price: { $mul: 0.9 } },       // 10% off for silver tier
    },
    {
      where: fx.lt(fx.col('expiresAt'), fx.lit(new Date())),
      delete: true,                            // purge expired products
    },
  ]);
```

### TypeScript client

Each operation's `where` is an expression; a delete's `limit` and `orderBy` are members of the operation, and
anything `batch()` would not carry is refused before it is sent ([what each call carries](../clients/typescript.md#update)).

```ts
const result = await client.table('orders')
  .batch([
    {
      where: fx.eq(fx.col('status'), fx.lit('pending')),
      update: { status: 'processing', processedAt: new Date().toISOString() },
    },
    {
      where: fx.eq(fx.col('status'), fx.lit('processing')),
      update: { attempts: { $inc: 1 } },
    },
  ]);

// result.operationResults[0].rowsAffected — rows updated by operation 0
// result.operationResults[1].rowsAffected — rows updated by operation 1
console.log(result.executionMs);
```

### .NET client

```csharp
using Aouda.Abstractions;                          // BatchMutationOperationRequest
using Aouda.Protocol;                              // ScalarExprNode
using static Aouda.Abstractions.Query.Ex;

var result = await client.GetTable("orders").BatchAsync(new[]
{
    new BatchMutationOperationRequest
    {
        Kind = BatchMutationOperationKind.Update,
        Where = Eq(Col("status"), Literal("pending")),
        Set = new Dictionary<string, object?> { ["status"] = "processing" }
    },
    new BatchMutationOperationRequest
    {
        Kind = BatchMutationOperationKind.Update,
        Where = Eq(Col("status"), Literal("processing")),
        SetExpr = new Dictionary<string, ScalarExprNode> { ["attempts"] = Add(Col("attempts"), Literal(1)) }
    }
});

foreach (var op in result.OperationResults)
    Console.WriteLine($"Affected: {op.RowsAffected}");
```

### HTTP

```http
POST /api/databases/appdb/tables/orders/rows/batch HTTP/1.1
Content-Type: application/json

{
  "database": "appdb",
  "operations": [
    {
      "where": {"type": "call", "fn": "eq", "args": [{"type": "colRef", "col": "status"}, {"type": "literal", "value": "pending"}]},
      "set":   { "status": "processing" }
    },
    {
      "where": {"type": "call", "fn": "eq", "args": [{"type": "colRef", "col": "status"}, {"type": "literal", "value": "processing"}]},
      "setExpr": {
        "attempts": { "type": "arithmetic", "op": "+", "left": { "type": "colRef", "col": "attempts" }, "right": { "type": "literal", "value": 1 } }
      }
    }
  ]
}
```

**Response:**

```json
{
  "operationResults": [
    { "rowsAffected": 12 },
    { "rowsAffected": 5 }
  ],
  "executionMs": 18
}
```

**What an operation carries**. A delete operation takes `where`, `limit` and `orderBy`; an update
operation takes `where`, `set` and `setExpr`. Every operation's `where` is checked, and refused with its code and a `path` under
`/operations/{i}/where`, before the first operation runs. An update operation with `limit` or a non-empty `orderBy` is refused with
`400 INVALID_REQUEST` — *Operation[i] update operation cannot include limit/orderBy: they bound a delete.* — before any operation runs;
before, the server ignored both and updated every row the `where` matched. A delete operation with `set` / `setExpr` is refused too. Both
SDKs refuse either before sending; the embedded package refuses them with the same words and binds every operation's `where` against the
table before the first runs. It also checks there what the server checks — a delete's negative `limit` or an
`orderBy` column empty or named twice, an update's `setExpr` naming a column the table does not have — so a refused operation leaves the
operations before it unapplied on both surfaces.

### When to use batch vs multiple calls

| Prefer batch when... | Prefer individual calls when... |
|---|---|
| Multiple WHERE groups get different SET values (e.g. tier pricing) | Simple single-predicate mutations |
| One round-trip for several operations matters more than all-or-nothing (a batch is not one transaction) | You need the result of one mutation to inform the next |
| Minimizing round-trips matters (high-latency network, tight SLA) | Operations span different tables |

---

## 8. Expression SELECT — Computed Columns

### What it does

(**Query-3, next train**) A query's `select` item is `{expr, as}`, and the expression may be arithmetic, `coalesce`, a `conditional`
or a function call over the row's columns. The server computes it as the rows are read; nothing is stored. This avoids
client-side post-processing for common projection math:

```ts
// Without a computed column: the client computes the net amount
const { rows } = await client.query('orders').execute();
const result = rows.map(r => ({ ...r, net: r.amount - (r.discount ?? 0) }));

// With one: the server computes it
const result = await client.query('orders')
  .select(
    fx.col('id'),
    fx.sub(fx.col('amount'), fx.coalesce(fx.col('discount'), fx.lit(0))).as('net'))
  .execute();
// result.rows[0].net is already computed
```

`selectExpr` is retired. A query that still sends it is refused `400 QUERY_FORM_RETIRED` at `/selectExpr`, naming
`select[i] = {expr, as}` as the replacement; so is a `select` item written as a bare string.

### Expressions

The expression nodes are the query spec's ([Query execution](query.md#computed-columns)); there is no `$`-operator form of a
projection. The ones a computed column uses most:

| Node | Meaning | Example |
|---|---|---|
| `arithmetic` | `+`, `-`, `*`, `/` | `{"type": "arithmetic", "op": "*", "left": {"type": "colRef", "col": "price"}, "right": {"type": "literal", "value": 0.9}}` |
| `colRef` | A column | `{"type": "colRef", "col": "total"}` |
| `coalesce` | The first non-null argument | `{"type": "coalesce", "args": [{"type": "colRef", "col": "note"}, {"type": "literal", "value": "default"}]}` |
| `conditional` | CASE WHEN: `when` is a Bool expression, then `then`, else `else` | `{"type": "conditional", "when": <Bool expression>, "then": <expr>, "else": <expr>}` |
| `call` | A function: `upper`, `lower`, `trim`, `concat`, `substring`, `round`, `roundTo`, `cast`, `abs`, the date functions, … | `{"type": "call", "fn": "round", "args": [<expr>, {"type": "literal", "value": 2}]}` |

### TypeScript client

```ts
import { fx } from '@aouda/client';

const result = await client.query('orders')
  .where(fx.lte(fx.col('id'), fx.lit(103)))
  .select(
    fx.col('id'),                                                                          // a physical column
    fx.sub(fx.col('amount'), fx.coalesce(fx.col('discount'), fx.lit(0))).as('net'),        // computed
    fx.cond(fx.gt(fx.col('amount'), fx.lit(100)), fx.lit('big'), fx.lit('small')).as('size'))
  .orderBy(fx.col('id'))
  .execute();

// result.rows[0].id               — physical column
// result.rows[0].net, .size       — computed columns
```

### .NET client

```csharp
using Aouda.Abstractions.Query;
using static Aouda.Abstractions.Query.Ex;

var result = await client.QueryAsync(
    Query.From("orders")
        .Where(Lte(Col("id"), Literal(103)))
        .Select(
            Col("id"),
            Sub(Col("amount"), Coalesce(Col("discount"), Literal(0))).As("net"),
            Conditional(Gt(Col("amount"), Literal(100)), Literal("big"), Literal("small")).As("size"))
        .OrderBy(Col("id").Asc())
        .Build());
```

### HTTP

Put the computed columns in `select`, beside the physical ones (`POST /api/databases/shop/query`):

<!-- golden: select-expressions-and-dates (cut down to the page's columns) -->
```json
{
  "database": "shop",
  "from": {"table": "orders"},
  "where": {"type": "call", "fn": "lte", "args": [{"type": "colRef", "col": "id"}, {"type": "literal", "value": 103}]},
  "select": [
    {"expr": {"type": "colRef", "col": "id"}},
    {
      "expr": {
        "type": "arithmetic",
        "op": "-",
        "left": {"type": "colRef", "col": "amount"},
        "right": {"type": "coalesce", "args": [{"type": "colRef", "col": "discount"}, {"type": "literal", "value": 0}]}
      },
      "as": "net"
    },
    {
      "expr": {
        "type": "conditional",
        "when": {"type": "call", "fn": "gt", "args": [{"type": "colRef", "col": "amount"}, {"type": "literal", "value": 100}]},
        "then": {"type": "literal", "value": "big"},
        "else": {"type": "literal", "value": "small"}
      },
      "as": "size"
    }
  ],
  "orderBy": [{"expr": {"type": "colRef", "col": "id"}}]
}
```

**Response** (columnar format):

<!-- golden: select-expressions-and-dates (cut down to the page's columns) -->
```json
{
  "columns": ["id", "net", "size"],
  "types": ["Int64", "Decimal(38,2)", "String"],
  "data": [[101, 102, 103], ["120.00", "75.50", "40.00"], ["big", "small", "small"]],
  "rowCount": 3
}
```

`amount` is a `Decimal(18,2)` column and `discount` a nullable one: `amount - coalesce(discount, 0)` is a `Decimal(38,2)`, computed
exactly and answered as a string with its two places. A decimal times a decimal has the sum of their scales
([`Decimal(p,s)`](schema.md#decimalps-a-decimal-stored-as-a-scaled-integer-columnarcore-s13-020)).

### How Expression SELECT works

1. The server checks the whole spec before it reads a row: an unknown column is `400 COLUMN_NOT_FOUND`, an expression of the wrong
   type `QUERY_EXPR_TYPE`, a missing or repeated output name `QUERY_OUTPUT_NAME_REQUIRED` / `QUERY_OUTPUT_NAME_DUPLICATE`, each with
   a `path` to the item.
2. Every output has a static type, known without running the query, so `types` in the answer is exact (a computed decimal is
   `Decimal(38, s)`).
3. The expression is evaluated in the scan, per row. It may read any column of the source, not only the ones the `select` lists.
4. Computed values are written to the answer in the order of the `select` list.

### Rules

| Rule | Notes |
|---|---|
| A bare column needs no `as`; any other expression needs one | `QUERY_OUTPUT_NAME_REQUIRED` otherwise |
| Two outputs may not share a name, ignoring case | `QUERY_OUTPUT_NAME_DUPLICATE` |
| A computed output may be named by `orderBy`, or an `orderBy` key may be an expression | The same grammar everywhere |
| An expression is legal in a joined, grouped or `distinct` query | A join's `select` may hold expressions over every source that contributes columns, and an aggregate's `arg` may be an expression (`sum(price * 0.9)`) |
| Division by zero is `null` | No exception: the row's computed value is `null` |
| An overflow, a `cast` that does not fit and a date out of range are `null` | The same rule in every expression a query evaluates |

---

## 9. Studio Bulk Mutation Panel

### Data Explorer — Bulk Mutation tab

In the table data view, click the **Bulk Mutation** tab in the toolbar. The panel provides a
guided flow:

1. **WHERE predicate builder** — same visual builder used for read queries; all engine
   operators are available. A preview row count is displayed before executing.
2. **Operation selector** — choose UPDATE, DELETE, or TRUNCATE.
3. **SET editor (UPDATE only)** — per-column editor. Each column toggles between:
   - **Literal mode** — type a value directly.
   - **Expression mode** — select an operator from a dropdown (`$inc`, `$mul`, `$dec`, `$div`,
     `$col`, `$ifNull`) and enter the operand(s).
4. **RETURNING selector** — multi-select column checklist to include in the response.
5. **LIMIT (DELETE only)** — optional; enables the rolling-delete `hasMore` loop pattern.
6. **Preview count** — click **Preview** to execute `COUNT(*) WHERE …` and show how many rows
   will be affected before committing.
7. **Confirm and execute** — prominent confirmation dialog: _"You are about to UPDATE / DELETE
   N rows. This cannot be undone."_ Optional sample of first 5 affected rows (read query).

After execution, the panel shows `rowsUpdated / rowsDeleted`, `executionMs`, and the
RETURNING rows (if requested) in a compact data grid.

### Query Worksheet — Expression SELECT

In the Query Worksheet, the **Projection** section now offers a computed column editor
alongside physical column selection:

1. Click **+ Computed column**.
2. Enter an alias.
3. Build the expression using the expression dropdown (arithmetic, coalesce, conditional).
4. Run the query — computed columns appear as additional columns in the result grid.

---

## 10. Common Patterns

### Pattern 1: Increment a counter atomically

```ts
// Increment view count for a page without read → compute → write
await client.table('pageViews').update(
  fx.eq(fx.col('pageId'), fx.lit(pageId)),
  { viewCount: { $inc: 1 }, lastViewedAt: new Date().toISOString() });
```

No race condition: the increment is evaluated server-side as an atomic read-modify-write on
each matching row.

### Pattern 2: Expire sessions with audit trail

```ts
// Mark expired sessions and capture which ones were affected
const now = new Date();
const result = await client.table('sessions').update(
  fx.lt(fx.col('expiresAt'), fx.lit(now)),
  { status: 'expired', expiredAt: now.toISOString() },
  { returning: ['id', 'userId', 'createdAt'] }
);

// Write audit records from the RETURNING rows
for (const session of result.rows) {
  await auditLog.insert({ event: 'session_expired', sessionId: session.id, userId: session.userId });
}
```

### Pattern 3: Tiered price adjustment in one round-trip

```ts
// Apply different discount rates to different customer segments — one batch call
await client.table('prices')
  .batch([
    {
      where: fx.eq(fx.col('segment'), fx.lit('vip')),
      update: { price: { $mul: 0.70 }, updated: new Date().toISOString() },  // 30% off
    },
    {
      where: fx.eq(fx.col('segment'), fx.lit('loyal')),
      update: { price: { $mul: 0.85 }, updated: new Date().toISOString() },  // 15% off
    },
    {
      where: fx.eq(fx.col('segment'), fx.lit('new')),
      update: { price: { $mul: 0.95 }, updated: new Date().toISOString() },  // 5% off
    },
  ]);
```

### Pattern 4: Rolling delete of old audit logs

```ts
const retentionCutoff = new Date(Date.now() - 90 * 24 * 60 * 60 * 1000); // 90 days
let totalDeleted = 0;
let hasMore = true;

while (hasMore) {
  const result = await client.table('auditLogs').delete(
    fx.lt(fx.col('createdAt'), fx.lit(retentionCutoff)),
    { orderBy: [fx.col('createdAt')], limit: 5000 });

  totalDeleted += result.rowsAffected;
  hasMore = result.hasMore;

  if (hasMore) {
    await new Promise(r => setTimeout(r, 200)); // yield between chunks
  }
}

console.log(`Deleted ${totalDeleted} audit log entries older than 90 days`);
```

### Pattern 5: Computed reporting column

```ts
// Add gross margin as a computed column without storing it
const report = await client.query('sales')
  .where(fx.eq(fx.col('month'), fx.lit('2026-06')))
  .select(
    fx.col('product'), fx.col('revenue'), fx.col('cost'),
    fx.sub(fx.col('revenue'), fx.col('cost')).as('margin'),
    fx.div(fx.sub(fx.col('revenue'), fx.col('cost')), fx.col('revenue')).as('marginPct'))
  .execute();
```

### Pattern 6: Safe table reset in CI/CD

```ts
// In tests or staging: reset a table between runs
// Branch first for safety, then truncate
const backup = `backup-${Date.now()}`;
await client.branches.create({ name: backup, from: 'main' });

await client.table('testEvents').truncate(); // requires Truncate scope

// After the run: the old rows are still readable through the branch (a merge does not copy rows back); delete it when done
await client.branches.delete(backup);
```

---

## 11. API Coverage Matrix

| Capability | .NET API | TypeScript API | HTTP endpoint | Studio |
|---|---|---|---|---|
| Literal UPDATE (basic) | `.UpdateAsync(where, dict)` | `.update(where, values)` | `PATCH .../rows` (`where`, `set`) | Bulk Mutation → SET editor → Literal mode |
| Expression SET | `.UpdateAsync(where, setBuilder)` | `.update(where, { col: { $inc: 1 } })` | `PATCH .../rows` (`where`, `setExpr`) | Bulk Mutation → SET editor → Expression mode |
| TRUNCATE | `.TruncateAsync()` | `.truncate()` | `POST .../truncate` | Bulk Mutation → TRUNCATE operation |
| DELETE with LIMIT | `.DeleteAsync(where, orderBy, limit)` | `.delete(where, { orderBy, limit })` | `DELETE .../rows` (`where`, `limit`, `orderBy`) | Bulk Mutation → DELETE + LIMIT field |
| RETURNING on UPDATE | `.UpdateAsync(where, ..., returning: [...])` | `.update(where, values, { returning: [...] })` | `PATCH .../rows` (`returning`) | Bulk Mutation → RETURNING selector |
| RETURNING on DELETE | `.DeleteAsync(where, returning: [...])` | `.delete(where, { returning: [...] })` | `DELETE .../rows` (`returning`) | Bulk Mutation → RETURNING selector |
| Batch mutation | `.BatchAsync([...])` | `.batch([...])` | `POST .../rows/batch` | Not yet in Studio UI |
| Expression SELECT (computed columns) | `Query.From(...).Select(expr.As("alias"))` | `client.query(...).select(expr.as('alias'))` | `POST .../query` (`select` items `{expr, as}`) | Query Worksheet → + Computed column |

### Missing API surface

| Capability | Status | Notes |
|---|---|---|
| LIMIT on UPDATE | Not supported | Only DELETE supports LIMIT in v1 |
| Studio batch mutation UI | Deferred | Batch mutations are available over HTTP and SDK only |

---

## 12. Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| `400 INVALID_REQUEST` on UPDATE or DELETE, `path` `/where` | No `where` — safety guard enforced | Add a `where` expression; `{"type": "literal", "value": true}` is the explicit "every row" |
| `400 QUERY_FORM_RETIRED` on a write | The `where` is written `{"and": [...]}` / `{"or": ...}` / `{"column", "op", "value"}`, or a delete's `orderBy` item is `{"column": ...}` | Send an expression (`{"type": "call", "fn": "eq", "args": [...]}`) and `{"expr": {...}, "descending": false}` items (**Query-3, next train**) |
| `400 SCHEMA_EXPR_UNKNOWN_FUNCTION` at `/where/fn` | An `and` or `or` with fewer than two arguments, or an unknown function | Give `and` / `or` two or more arguments, or drop the call |
| `400 INVALID_REQUEST` on `set` / `setExpr` | `set` is empty, or `setExpr` references an unknown column | Check that SET contains at least one key; verify column names exist in table schema |
| `400 COLUMN_NOT_FOUND` on expression | A `$col` / `colRef` name in `setExpr`, a `where` or a `select` does not exist in the schema | Correct the column name; use `GET /api/databases/{db}/tables/{name}` to inspect the schema |
| `400 QUERY_OUTPUT_NAME_REQUIRED` / `QUERY_OUTPUT_NAME_DUPLICATE` on a `select` | A computed item has no `as`, or two outputs share a name (ignoring case) | Give every computed item a distinct `as` |
| `400 QUERY_FORM_RETIRED` on `selectExpr` | The retired member | Put the expression in `select` as `{expr, as}` |
| `403 AUTH_POLICY_DENIED` on TRUNCATE | The caller's `delete` statement has a `where`, or there is none | Give the principal an unconditional `delete` statement on the table |
| `403 AUTH_ROW_DENIED` on expression SET | The row the update would commit is outside the `where` of the caller's `write` statements | Read the `remedy`; write the statement the caller needs, or another value |
| `hasMore: true` loop never terminates | ORDER BY column is not the same column as the WHERE filter | Ensure `orderBy` targets a column with monotonically increasing or decreasing values relative to the predicate; add a time-based cutoff |
| RETURNING returns unexpected columns | `["*"]` was used and the schema has more columns than expected | Enumerate explicit column names instead of `"*"` |
| Computed column value is `null` | Division by zero, an overflow or a `cast` that does not fit in the expression for that row | Guard with `$ifNull` / `coalesce` or check denominator values before querying; this is intentional behavior |
| Batch operation fails partway through | One operation in the batch returned an error | A batch is not one transaction: the operations before the failing one were applied and stay applied, and the later ones did not run. Do not re-send the whole batch unless its operations are idempotent; see [HTTP API — `rows/batch`](../reference/http-api.md#post-apidatabasesdbtablesnamerowsbatch) for what each answer means (`503 BATCH_PARTIALLY_APPLIED` names how many were applied, and `403 BATCH_ROW_DENIED_PREFIX_APPLIED` does the same when a later operation's row condition refuses — do not re-send that batch as-is) (**BL-1303, 0.9.0**) |

---

## 13. Phase Coverage Matrix

| Session | Tasks | Delivered capability | Status |
|---|---|---|---|
| S1 | A.1–A.4 | Expression SET values — Protocol (`setExpr`), engine evaluator (`ExpressionSetEvaluator`), server validation, C# client `SetExprBuilder`, TS client `$`-operator map | Complete |
| S2 | B.1–B.3 | TRUNCATE — `POST .../truncate`, `DatabaseOperation.Truncate` scope, C# `TruncateAsync()`, TS `.truncate()`; DELETE with LIMIT — `limit`/`orderBy` on `DeleteMessage`, `hasMore` response, C# `.Limit().DeleteAsync()`, TS `.limit().delete()` | Complete |
| BL-106 | — | First-class TRUNCATE WAL frame (`WalTag.TruncateTable = 24`); crash recovery and replica replay; O(1) WAL records regardless of row count; no-PK table durability fix | Complete |
| S3 | C.1–C.3 | RETURNING clause — `returning` field on `UpdateMessage`/`DeleteMessage`, secondary scan after mutation, post-update / pre-delete semantics, columnar response, C# `returning:` param, TS `{ returning: [...] }` option | Complete |
| S4 | D.1 | Batch mutation — `POST .../rows/batch`, sequential execution (each operation commits on its own — not one transaction, BL-843), `operationResults` response, C# `.BatchAsync()`, TS `.batch()` | Complete |
| S5 | E.1–E.3 | Studio bulk mutation panel — predicate builder, SET editor (literal + expression modes), preview count, confirm dialog, RETURNING selector, LIMIT field, result display | Complete |
| S6 | F.1–F.2 | User documentation — this guide; cross-links in `query.md`, `getting-started/index.md`, `http-api.md`, `studio.md` | Complete |
| S7 | BL-080 | Expression SELECT projections — computed columns beside the physical ones, server schema validation (unknown column, alias collision); since the query spec (**Query-3, next train**) they are `select` items `{expr, as}` of the one query, and `selectExpr` is retired | Complete |

---

## 14. References

- `docs/decisions/0037-bulk-mutation-expressions.md` — primary ADR for bulk mutation design
- `docs/dev/BulkMutations-Developer-Guide.md` — engine-level implementation guide
- `docs/tasks/BulkMutations-Overview.md` — phase overview and session index
- `docs/tasks/BulkMutations-S1-Expression-SET.md`
- `docs/tasks/BulkMutations-S2-Truncate-And-Limit.md`
- `docs/tasks/BulkMutations-S3-Returning.md`
- `docs/tasks/BulkMutations-S4-Batch-Mutation.md`
- `docs/tasks/BulkMutations-S5-Studio.md`
- `docs/tasks/BulkMutations-S7-Expression-SELECT.md`
- `docs/tasks/BL/BL-106-TruncateWalFrameAndReplay.md`
- `src/Aouda.Protocol/Messages.cs` — `UpdateMessage`, `DeleteMessage`, `TruncateMessage`, `BatchMutationOperation`
- `src/Aouda.Engine.Api/Internal/ExpressionSetEvaluator.cs` — the evaluator of `setExpr` values
- `guides/query.md` — query execution guide (the query spec: `where`, `select`, `orderBy`, pages)
- `guides/studio.md` — Studio management console guide
- `reference/http-api.md` — complete HTTP endpoint reference
