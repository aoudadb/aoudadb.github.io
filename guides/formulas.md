---
title: "Formulas"
nav_order: 12.5
parent: "Guides"
---

# Formulas: computed cells in ordinary tables (**ADR 0072, 0.14.0**)

Document status: written for the 0.14.0. Everything on this page is **new** and marked **(ADR 0072, 0.14.0)**; none of it is in a
released build.

A table may declare an **`Expression` column** that drives another column of the same table. In a row whose formula is null the driven
column is an ordinary **input**, written like any value. In a row with a **formula** — an expression that may read other rows, of this
table or of others — the database computes the driven column and keeps it current whenever a row the formula reads changes. A P&L, a
budget, a pricing sheet: inputs and formulas live together, one number per row, in a table you own, query, secure and subscribe to like
any other.

**On this page:** [The model](#the-model-on-one-screen) · [The column](#the-column) · [Input and formula rows](#input-rows-and-formula-rows) ·
[Writing a formula](#writing-a-formula) · [References](#references) · [What a formula may contain](#what-a-formula-may-contain) ·
[Types](#types-the-driven-column-decides) · [When values change](#when-values-change-eventual-consistency-and-tokens) ·
[Null and explain](#a-cell-that-cannot-be-computed-null-and-explain) · [What if?](#what-if-evaluate-without-writing) · [Scenarios](#scenarios-a-draft-the-database-keeps) · [Live scenarios](#live-scenarios-the-values-table) ·
[Live](#live-subscriptions) · [Security](#security) ·
[DDL](#changing-the-schema) · [Restart, replicas, branches, backup](#restart-replicas-branches-and-backup) ·
[Limits](#limits-and-what-is-not-there) · [Known issues](#known-issues) · [Troubleshooting](#troubleshooting)

Related: [Build a live financial model](financial-model.md) (a walk-through of everything here) ·
[HTTP API: explain](../reference/http-api.md#explain-a-formula-cell) · [HTTP API: what-if](../reference/http-api.md#evaluate-a-what-if-formula-cells) · [HTTP API: scenarios](../reference/http-api.md#scenarios-set-evaluate-discard-and-keep) · [Expression nodes](../reference/http-api.md#expression-node-format) ·
[Freshness](freshness.md) · [Real-time streaming](real-time.md) · [Materialized queries](materialized.md) · [.NET client](../clients/dotnet.md#8c-formula-tables-adr-0072-0140) ·
[TypeScript client](../clients/typescript.md#13a-formula-tables-adr-0072-0140).

---

## The model on one screen

(**ADR 0072, 0.14.0**)

```json
"pnl": {
  "columns": {
    "Field":   { "type": "String",     "primaryKey": 1 },
    "Period":  { "type": "Int32",      "primaryKey": 2 },
    "value":   { "type": "Decimal", "precision": 18, "scale": 2, "nullable": true },
    "formula": { "type": "Expression", "nullable": true, "drives": "value" }
  }
}
```

| Field | Period | value | formula |
|---|---|---|---|
| Revenue | 2026 | 1000.00 | |
| Cost | 2026 | 600.00 | |
| Profit | 2026 | 400.00 | `Revenue − Cost` |
| Tax | 2026 | 88.00 | `round(Profit × 0.22, 2)` |

- **Revenue and Cost are input rows** (no formula). Typing 1000 into Revenue is an ordinary update of `value`.
- **Profit and Tax are formula rows.** The database keeps their `value` current; a hand-written value there is refused.
- **Everything else is the table's**: read it, query it, join it, subscribe to it, put a row condition on `Field` or `Period`, grant it,
  back it up, build a materialized query over it, reference it from another table's formula.

(`Revenue − Cost` is notation for this page. On the wire a formula is [expression JSON](#what-a-formula-may-contain); the SDKs have
builders that write it.)

**Formula or materialized query?** A [materialized query](materialized.md) maintains a **set of rows** from a query (joins, groups,
aggregates). A formula maintains **one value in one row** from other values. They compose: a formula may read a row of a materialized
query's result — that is how a `SUM` over many rows becomes a formula's input — unless that query is built over a formula table (below).

---

## The column

(**ADR 0072, 0.14.0**) Declare an Expression column with `"type": "Expression"` and the column it drives in `drives`. Over HTTP
(`POST …/tables`, `POST …/tables/{name}/columns`):

```json
{ "name": "formula", "type": "Expression", "drives": "value" }
```

In a [schema document](schema.md#columndefinition-entry-in-columns) the same column is
`"formula": { "type": "Expression", "nullable": true, "drives": "value" }` — a document must say `nullable: true` (it is compared with the
server's export, which says it); over HTTP and in the SDKs an Expression column is nullable whether or not you say so. A column listing,
a table's `…/schema` and a schema export show `"type": "Expression"` with `drives`.

A formula is stored as text in the column; to you it is a type. Its rules, each refused with **`400 FORMULA_COLUMN_INVALID`** naming the
rule, when you declare it or later change the table:

| Of | Rule |
|---|---|
| The table | Has a primary key with `Strict` uniqueness (a formula addresses a row by its key), and is an ordinary table: not a materialized query's result, not an edge table. While it has an Expression column its key is not loosened. |
| The Expression column | Nullable; not a primary-key, partition or cluster column; not derived, identity or server time; no default, `unique`, reference or check. |
| The driven column | A nullable scalar column of the same table; not a key, partition or cluster column; not derived, identity or server time; not auto-increment; not a vector or an array; driven by no other Expression column. |

A table may have several Expression columns, each driving its own column (a wide layout: `Year`, `Revenue`, `Cost`, `Profit` with
`ProfitFormula`). A column never **becomes** or **stops being** an Expression column, and an Expression column does not change what it
drives: add a new one and drop the old. A driven column cannot be dropped while it is driven. **Dropping an Expression column** is allowed:
its driven column keeps its last values, now as inputs.

---

## Input rows and formula rows

(**ADR 0072, 0.14.0**) Each row is one or the other, by its own Expression value, per Expression column:

- **Formula null — an input row.** The driven column is written like any column, by any write.
- **Formula set — a formula row.** The database computes the driven column. A write that would set the driven column of a row whose
  formula is set **after** the write is refused whole with **`409 FORMULA_VALUE_WRITE_REFUSED`**, naming the row: an update's `set` of the
  value (null included), and an insert, upsert, bulk load or seed row that gives both a formula and a non-null value.
- **A new formula row's value is null until it is first computed**, a moment after the commit.
- **A formula becomes an input** when you write its Expression column to null. The same write may set the value
  (`"set": { "formula": null, "value": 250.00 }`); without one, the row **keeps its last computed value** as its input.
- **An input becomes a formula** when you write a formula into it. Its value is computed again by the next pass.
- **An upsert replaces the whole row**, so an upsert of a formula row leaves its value null until the database computes it again.
- **Deleting a row is ordinary**, input or formula. A formula that read it now reads null. Nothing is "in use": a formula reads a key, not
  a row that must exist.

---

## Writing a formula

(**ADR 0072, 0.14.0**) A formula is written by an ordinary write — insert, upsert, update by `where` (an expression, **Query-3, next train**) or by key, a named mutation, a
WebSocket write stream, a bulk load, a schema seed — as the value of the Expression column. In a JSON body it is the expression's JSON
**object**; a string holding that JSON is accepted too.

```json
{
  "database": "finance",
  "columns": ["Field", "Period", "formula"],
  "data": [ ["Profit"], [2026],
            [ { "type": "arithmetic", "op": "-",
                "left":  { "type": "cellRef", "key": { "Field": { "type": "literal", "value": "Revenue" } }, "column": "value" },
                "right": { "type": "cellRef", "key": { "Field": { "type": "literal", "value": "Cost" } },    "column": "value" } } ] ]
}
```

Every write that changes a formula **validates it before it commits**, and a refusal refuses the whole write, naming the row and the rule:

| Check | Refused with |
|---|---|
| It is one valid expression: known nodes and functions, the right number of arguments, no `param`, an arithmetic `op` of `+ - * /` | `400 FORMULA_INVALID` |
| Every reference names a table that exists and may be read by a formula, a column that exists and is not an Expression column, and a key value of the key column's type | `400 FORMULA_REFERENCE_INVALID` |
| Every reference gives the table's **full** primary key (after the [shorthands](#references)), no other column | `400 FORMULA_REFERENCE_NOT_PRIMARY_KEY`, naming the key |
| The type it computes fits the driven column ([Types](#types-the-driven-column-decides)) | `400 FORMULA_INVALID`, saying what to write instead |
| Over every formula in the database, across tables: no cycle | `400 FORMULA_CYCLE`, naming its members in order |
| No chain of formulas, each reading the next, longer than 16 | `400 FORMULA_DEPTH_EXCEEDED` |
| The database holds at most 100 000 formula cells | `400 FORMULA_LIMIT_EXCEEDED` |
| Over HTTP: the writer may read every row the formula reads ([Security](#security)) | `403 FORMULA_REFERENCE_NOT_READABLE` |

**A batch is validated as a whole.** One insert, one bulk load or one seed may add every edge of a cycle at once; it is refused as a whole.
Formula writes are serialized database-wide, so two concurrent writes cannot each add half of a cycle. A write that changes no formula —
an input edit — is not serialized, except an update that changes a formula table's primary-key columns (it moves formulas) and a bulk load
into a formula table (below).

**A formula is a value, never a computation.** A `setExpr` that names an Expression column is `400 FORMULA_INVALID` (write the formula with
`set`). A formula is never written through a [transform](insert-transforms.md) — a route or tee hop, a transform backfill, a bulk load's
transform landing: refused. And a `cellRef` is valid only inside a formula: in a `setExpr`, a derived column, a named query or mutation, a
query's `select` item (**Query-3, next train**) or a materialized query's output it is `400 EXPR_CELLREF_NOT_ALLOWED`, well-formed or not, with `path` at the node (`/select/0/expr` for a `select` item; golden `refuse-cellref`). Inside a formula a malformed one
(no column, a key part that is not a non-null literal, a key column named twice) is `400 FORMULA_REFERENCE_INVALID`.

**Bulk load.** A bulk load into a formula table loads that table alone (a multi-table load that includes one is refused) and checks its
formulas as one batch at `:commit`, under the database's formula lock, which it takes only then; a load refused there ends `failed` with the
rule's code. While it streams, the rest of the database's formulas are computed as usual; writes into the table being loaded wait for the
load, as for any table, and so do the formula cells of that table: one woken meanwhile gets its new value once the load commits or is
aborted, and until then a token read past the edit that woke it waits — of that table and of the formula tables that read it (**BL-1505,
0.15.0**: of any formula table before). Keep loads into a formula table short. See [Known issues](#known-issues) for BL-1488.

---

## References

(**ADR 0072, 0.14.0**) A formula reads another value with a `cellRef`: a `table`, a `key` of literal values by key column, and a
`column`.

```json
{ "type": "cellRef", "table": "pnl",
  "key": { "Field": { "type": "literal", "value": "Revenue" }, "Period": { "type": "literal", "value": 2026 } },
  "column": "value" }
```

**The key is the table's full strict primary key.** That makes every read a point lookup, never a scan. A table whose key is a surrogate
`Id` cannot be read by `(Field, Period)`: declare the columns you look up by as the primary key. A declared unique key is not served yet
(BL-1405). A key column the table does not have is `400 FORMULA_REFERENCE_NOT_PRIMARY_KEY`. **A row that does not exist reads as null**;
the formula computes again when it appears.

Three **shorthands** keep formulas short, resolved against the formula's own row:

| Shorthand | Means | Example on the row `(Profit, 2027)` |
|---|---|---|
| `table` left out | The formula's own table | `{ "type": "cellRef", "key": {…}, "column": "value" }` |
| A key column left out | The formula row's **own primary-key value** of the column of that name — *relative* | `"key": { "Field": … "Revenue" }` reads `(Revenue, 2027)` |
| `colRef` | The same row's column: `{ "type": "colRef", "col": "Revenue" }` | in a wide layout, `Revenue − Cost` of the same year |

A relative key part comes **only** from the formula row's primary key, matched by column name, also across tables: a `balance` row
`(Retail, RetainedEarnings, 2027)` reading `pnl` with `"key": { "line": … "NetIncome" }` reads `pnl (Retail, NetIncome, 2027)`. So a
formula copied to the next period's row is the same JSON. The stored formula keeps the shorthand as written (a read shows an omitted table
as `"table": ""`); it is resolved again when the row's key changes.

- **A formula reads values, not formulas.** A reference to an Expression column is `400 FORMULA_REFERENCE_INVALID`. A reference to a driven
  column reads its current value — an input, or a value the database computed.
- **What a formula may read:** an ordinary table with a strict primary key, a formula table, or the result of a [materialized query](materialized.md)
  that is **not** built over a formula table (one whose source chain holds a formula table is refused: the dependency between them cannot be
  followed through the query). Not an edge table, not an engine-owned table.
- **A `conditional`'s `when`** is an expression of type `Bool` (**ADR 0076 D-4, next train**): it reads columns of the formula's own row
  with `colRef`, and may read a cell with `cellRef`, as any operand does.

---

## What a formula may contain

(**ADR 0072, 0.14.0**) The [expression nodes](../reference/http-api.md#expression-node-format) of `setExpr`, with `cellRef`:

| Node | Use |
|---|---|
| `literal` | A constant: `{ "type": "literal", "value": 0.22 }`. |
| `cellRef` | A value of a row, by key ([References](#references)). |
| `colRef` | A column of the formula's own row: `{ "type": "colRef", "col": "Revenue" }`. |
| `arithmetic` | `+ - * /` over two nodes: `{ "type": "arithmetic", "op": "-", "left": …, "right": … }`. |
| `coalesce` | The first non-null argument. |
| `conditional` | `{ "when": <predicate>, "then": …, "else": … }` — `when` is an expression of type `Bool`: `{ "type": "call", "fn": "gt", "args": [{ "type": "colRef", "col": "Revenue" }, { "type": "literal", "value": 0 }] }` (**ADR 0076 D-4, next train**; it was a where clause). `then` where it is TRUE, `else` where it is FALSE or unknown. |
| `call` | A function, below. |

Not `param`: a formula has no parameters (`400 FORMULA_INVALID`).

**Functions** (`call`): `round(x, digits)`, `roundTo`, `cast(x, type)`, `concat`, `upper`, `lower`, `trim`, `substring` (see
[Insert transforms](insert-transforms.md#call--string-and-rounding-functions)) and these thirteen:

| Function | Arguments | Result |
|---|---|---|
| `min`, `max` | two or more numbers | The smallest or largest. |
| `abs` | one number | The absolute value. |
| `eq`, `ne` | two values | Bool. |
| `gt`, `gte`, `lt`, `lte` | two numbers, or two strings | Bool. |
| `if` | condition, then, else | The chosen branch; only it is evaluated. A null condition takes the `else` branch. |
| `and`, `or` | two or more Bool | Bool; evaluation stops at the first operand that decides it. |
| `not` | one Bool | Bool. |

A null operand makes arithmetic and a comparison null. Comparing two `Date`, `Timestamp` or `Guid` values is an error (the cell is null);
a literal of the wrong kind in a call (`eq("a", 1)`) is refused when the formula is written.

The SDKs build these: C# `FormulaExpr` (`CellHere`, `Cell`, `Col`, `Add`, `Sub`, …) and TypeScript `fx` (`fx.cellHere`, `fx.cell`,
`fx.col`, `fx.add`, …); see the [.NET](../clients/dotnet.md#8c-formula-tables-adr-0072-0140) and
[TypeScript](../clients/typescript.md#13a-formula-tables-adr-0072-0140) client pages.

---

## Types: the driven column decides

(**ADR 0072, 0.14.0**) The driven column's type is the formula's type. **Nothing is ever rounded for you**, and the type is checked
twice:

1. **When the formula is written**, against the type the formula computes. It must fit without loss: no narrower scale, no fraction into an
   integer, no exact number into a floating column or back, no change of kind. The refusal (`400 FORMULA_INVALID`) says what to write: a
   division of two `Decimal(18,2)` values computes `Decimal(·,6)`, so into a `Decimal(18,2)` column write `round(x, 2)`; a product of two
   of them computes `Decimal(·,4)`; an exact number into a `Double` column, or back, needs `cast`.
2. **When the value is computed**, against the actual number. A value the column cannot hold **unchanged** — too many integer digits, or a
   number outside an integer type's range — makes the cell [null](#a-cell-that-cannot-be-computed-null-and-explain), never a rounded or clamped
   value.

⚠️ **An `Int64` overflow wraps today (BL-1481).** `+`, `-` and `*` on two `Int64` values are not checked: a sum past the largest `Int64`
comes out as a large negative number, not null. Until that is fixed, keep an `Int64` formula well inside the range, or use a `Decimal`
column, whose overflow makes the cell null as it should.

One type per driven column: a different type is a different driven column (or table).

---

## When values change: eventual consistency and tokens

(**ADR 0072, 0.14.0**) **A formula's value is written after the commit that changed what it reads, in a separate step**, by the
database's formula maintainer. Your commit never waits for it.

> **There is no atomic read of an input and the values computed from it.** A read right after a write can show the old value (or null, for
> a formula row just written). The window is usually short, and it is not a promise.

What the maintainer does promise:

- **Every formula woken by a commit is computed once**, in dependency order, from the other formulas' new values: a value read in a
  "diamond" (a cell reached two ways) is computed once, never from a stale operand. A value that did not change is not written, and
  publishes nothing.
- A formula is woken by **any** change to a row it reads — an input, another formula's new value, a row created or deleted, in any table —
  and by a write to its own row.
- A **derived column over a driven value** recomputes with it; the table's **checks** apply to the computed value (see [below](#a-cell-that-cannot-be-computed-null-and-explain)).
- A **concurrent write** to another column of a formula row is never lost; a formula changed while its value was being computed gets no value
  from the old formula.

**To read your own write, read with its token.** Every write answers a consistency token (`X-Aouda-Token`, or `token` in the body). A read
of a table that has an Expression column with `at_least=<token>` is answered once the maintainer has **recomputed every commit up to the
token** — this holds for every read of such a table, input rows included: an input edit's token waits until the formulas over it have
caught up. A commit that left a value unchanged satisfies it too.

- The wait is `waitMs` (default 250 ms, at most 30 000). Past it the answer is `409 TOKEN_UNSATISFIED`, never an old value: read again.
- The SDKs send their last write's token on a read by themselves and use the server's default wait; neither retries a `409
  TOKEN_UNSATISFIED`, so read again in a short bounded loop (the [guide](financial-model.md#step-4-read-the-statement) shows one).
- A read with a token on a **replica** is refused `421 FORMULA_TOKEN_REQUIRES_PRIMARY`: a replica computes no formulas, so it cannot judge
  the token. Send it to the primary, or read without a token.
- A read joining a formula table and a [materialized query](materialized.md)'s result is covered only as far as both are. A materialized
  query **built over** a formula table, read with a token, is not yet judged by the formula maintainer (BL-1486).
- A token read of a formula table whose formulas read a materialized query's result waits until the query has applied the write the token
  names and those formulas are recomputed. A token read of a formula table waits only for the formulas its own values depend on — the
  queries and tables they read, directly or through other formula tables: while a query a formula reads cannot catch up (rebuilding,
  stale, in error), token reads of the formula tables that read it wait, and the others do not (**BL-1505, 0.15.0**).

See [Freshness](freshness.md#formula-tables).

---

## A cell that cannot be computed: null, and `explain`

(**ADR 0072, 0.14.0**) A formula that cannot be computed does not fail anything. Its value is **null**, the other formulas still
settle, and the cell computes again when what it reads changes. There is no error column. The reasons:

- a division by zero;
- a value the driven column cannot hold unchanged (too many digits, out of an integer type's range — but see BL-1481 for `Int64`);
- a check of the table that refuses the value (a check, a unique key or a foreign key);
- a comparison of two dates, timestamps or Guids;
- a reference whose table or column is gone;
- any other error while computing it (a failed `cast`, `abs` of the smallest `Int64`).

A formula reading a null value computes with null (arithmetic over a null is null; `if` takes the `else` branch; `coalesce` skips it).

⚠️ **A check on a driven column should admit null.** A check that refuses null as well as the bad value (`value gte 0` refuses null) cannot
make the cell null; the cell then **keeps its stored value**, and `explain` says why. The check also refuses a new formula row, whose value is
null until it is first computed. Write such a check as "null, or ≥ 0".

**`explain`** says why a cell has the value it has. It evaluates the formula again now and answers its formula, every reference with its
**resolved** key and current value, the value computed now or the **reason** it has none, the stored value, and the formula cells that read
this one:

```bash
curl -s -X POST "$AOUDA/api/databases/finance/tables/pnl/explain" -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{ "key": { "dept": "Online", "line": "Margin", "year": 2028 }, "column": "amount" }'
# {"kind":"formula","formula":{…},"references":[{…"value":"0.00"…},{…"value":"-830.00"…}],"value":null,"reason":"division by zero.",
#  "storedValue":null,"readBy":[…]}
```

`column` names the driven column or its Expression column. `kind` is `formula`, `input` (the row has no formula) or `noRow`. It needs read
access to the table and shows only what the caller may read: a row the caller may not read answers `noRow`, exactly like a key with no row; a
reference to a row the caller may not read keeps its address and `readable: false`, with `value`, `isFormulaCell` and `error` null, and the
`reason` is then `"withheld: the formula reads a row you may not read."` (the reason can print a value it read); readers the caller may
not read are left out. `explain` takes no consistency token: `value` is computed now, and `storedValue` may not yet show a
write you just made. The full contract is in the [HTTP reference](../reference/http-api.md#explain-a-formula-cell); the SDKs have `ExplainAsync`
(C#) and `table.explain(key, column)` (TypeScript). A grid that wants Excel's `#DIV/0!` calls `explain` for a null formula cell.

---

## What if? Evaluate without writing

(**BL-2063, next train**) *What happens to Profit and Tax if Revenue is 1500?* An **evaluation** answers it **without writing anything**:
you send the cells you would change and the values you would give them, and the database computes every formula cell that reads them —
the same cells, in the same order, with the same functions and the same null rules the formula maintainer uses — and says which would
change. Nothing is stored. No row, no event, no [consistency token](#when-values-change-eventual-consistency-and-tokens) moves, and no formula
cell is woken, so other users see nothing of it. It is how a sheet shows a figure moving as someone types.

```bash
curl -s -X POST "$AOUDA/api/databases/finance/formulas/evaluate" -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" -d '{
  "sets": [ { "name": "growth", "overrides": [
    { "table": "pnl", "key": { "Field": "Revenue", "Period": 2026 }, "column": "value", "value": 1500.00, "basedOn": 1000.00 } ] } ]
}'
```

On the [model above](#the-model-on-one-screen):

```json
{ "sets": [ { "name": "growth", "position": "02eab762…8af9c15c29dbbca40eb",
  "changed": [
    { "table": "pnl", "key": { "Field": "Profit", "Period": 2026 }, "column": "value", "stored": "400.00", "value": "900.00",
      "reason": null, "withheld": false, "explain": null },
    { "table": "pnl", "key": { "Field": "Tax", "Period": 2026 }, "column": "value", "stored": "88.00", "value": "198.00",
      "reason": null, "withheld": false, "explain": null } ],
  "overrides": [
    { "table": "pnl", "key": { "Field": "Revenue", "Period": 2026 }, "column": "value", "value": "1500.00", "stored": "1000.00",
      "stale": false, "formulaCell": false } ] } ] }
```

Profit and Tax would change; each says what it holds now (`stored`) and what it would hold (`value`). Every value is written by its cell's declared type,
as [`explain`](#a-cell-that-cannot-be-computed-null-and-explain) writes it (**Query-3 S03o, next train**): a decimal is a **string at the
column's scale** — `"900.00"`, and every digit of a `Decimal(38,4)` — a number a number, a timestamp its ISO text. An override, a
`basedOn` or a key part you send may be a JSON number or that same string, so a value or a key read from an answer can be sent back as it is. The scenario answers below
(set, evaluate, Keep) write their values the same way. The override says what it replaces
(`stored`) and, because the call gave `basedOn`, whether that is still the value you started from (`stale`). The route and every field are in
the [HTTP reference](../reference/http-api.md#evaluate-a-what-if-formula-cells); the SDKs' calls are below.

### The rules

- **A set is the whole draft.** All the overrides of a set apply **together**, against the stored values: send everything the user has
  changed since they started, not the latest edit. Nothing is remembered between calls. Several sets in one call are independent drafts
  evaluated side by side — a `low` and a `high` case in one request, one answer each.
- **Type over a formula.** An override may name a formula row's driven column, as typing over a computed figure does in a spreadsheet: that
  cell is **not** computed in this evaluation, it holds your value, and the cells that read it compute from it. It is not in `changed`;
  its `overrides` entry says `formulaCell: true`. Overriding `Profit` with 500.00 above changes Tax to 110.00.
- **`stale`** tells you the saved value moved under your draft. Give `basedOn` — the value the user saw when they began — and the answer says
  `true` when the stored value is now different, `false` when it is the same, and says nothing when you gave no `basedOn`. **`null` is a value
  in both places**: `"basedOn": null` says the stored value was null, and leaving `basedOn` out says nothing. A nullable cell can be
  overridden with `"value": null`.
- **A null and its reason.** A cell that would have no value is listed with `"value": null`, and `reason` says why when something went wrong
  (`"division by zero."`; a value the column cannot hold; a value a check of the table refused), as [`explain`](#a-cell-that-cannot-be-computed-null-and-explain)
  does. A cell that is null only because an input is null has no reason. Overriding `Revenue` with 0.00 in a model that also has
  `Margin = round(Profit / Revenue, 2)` lists Margin with `"value": null, "reason": "division by zero."`.
- **What may be overridden.** Any column a formula may read — an input, a formula row's driven column, any other column except an
  `Expression` column. A changed formula, a new row and a new column are **not** answered: a row that does not exist, an `Expression`
  column, a column or table that does not exist, a key that is not the full primary key, a value the column cannot hold **unchanged** (a
  `Decimal` with more decimals than the column's scale — it is never rounded; `null` for a column that is not
  nullable, which a write refuses too), or the same cell twice in a set is `400 FORMULA_OVERRIDE_INVALID`, naming the override; nothing is
  evaluated.
- **A check on a driven column** is judged on the computed value as a write would judge it. **Not predicted:** a unique key or a foreign key
  on a driven column (they depend on other rows' writes: the answer is the computed value, which a real write could see refused), a **derived**
  or **server-time** column that a write would recompute (it is read as stored: BL-2065), and a formula over a
  [materialized query](materialized.md)'s result (an override of a row the query reads does not reach it: BL-2067).
- **Bounds.** At most 16 sets a call, 1 000 overrides a set, and 100 000 formula cells evaluated a call, each refused before anything is
  evaluated (`400 FORMULA_EVALUATE_TOO_LARGE`); a call that runs past 10 seconds is stopped and refused, never answered in part.
- **It reads what is stored.** Cells outside the overrides' closures are read as stored, and a stored formula value can be a moment behind the
  maintainer. To evaluate on top of your own write, send its [token](#when-values-change-eventual-consistency-and-tokens) (`at_least`, and
  `waitMs`): the call waits until the maintainer has recomputed every formula table of the database up to it, as a token read does, and
  answers `409 TOKEN_UNSATISFIED` when it has not. The SDKs send their last write's token themselves.
- **Where it runs.** On the primary. A replica, a branch and a node whose formula maintainer is not running refuse it
  `503 FORMULA_NOT_MAINTAINED` — before the request is read, with or without a token ([Restart, replicas, branches](#restart-replicas-branches-and-backup)).
  It never blocks a commit or the maintainer.
- **Cost.** One set over a closure of 5 008 cells took 65 ms at the median and 106 ms at the 99th percentile on an idle 8-vCPU machine
  (200 calls); about 2 400 cells meet a 50 ms target. That is a measurement, not a promise: it grows with the closure, not with the
  database. A caller whose statements carry a row condition pays for one extra read of each table's keys.

### Security: an override is a probe

(**BL-2063, next train**) An evaluation needs `read`; **it tells a caller nothing the caller could not have computed by reading**. The care is
needed because an override can be used to *measure*: with a formula `if(x > hidden, 1, 0)`, overriding `x` with different numbers and watching
the result finds the value of `hidden` — a row the caller may not read — by bisection. So:

- **An override on a row the caller may not read is answered exactly as a row that does not exist**: the same `400 FORMULA_OVERRIDE_INVALID`
  and the same wording, the key apart. An override naming a **table** the caller may not read is the table's policy's `403 AUTH_POLICY_DENIED`,
  as a read of it is, whatever the table holds or whether it exists.
- **A changed cell on a row the caller may not read is left out.**
- **A cell whose computation reads a row the caller may not read — directly, or through other cells that do — is `withheld`**: it is listed
  with `"withheld": true` and no `stored`, `value`, `reason` or `explain`. It is listed **whether or not its value would change**: if only
  the changed ones were listed, the entry's presence would be the bit the probe wants.
- A caller who may read every row involved sees every value.

A viewer who may read the Retail and Group rows of a table, not Online's, overriding Retail's revenue, where `Group/Total = Retail + Online`,
`Retail/Double = Retail × 2` and `Online/Mirror = Retail × 2`:

```json
"changed": [
  { "table": "fin", "key": { "dept": "Group", "line": "Total" }, "column": "amount",
    "stored": null, "value": null, "reason": null, "withheld": true, "explain": null },
  { "table": "fin", "key": { "dept": "Retail", "line": "Double" }, "column": "amount",
    "stored": "2000.00", "value": "3000.00", "reason": null, "withheld": false, "explain": null } ]
```

`Total` reads Online's revenue, so it is withheld; `Online/Mirror` is on a row the viewer may not read, so it is not there; the administrator,
who may read everything, gets all three with their values. What an evaluation cannot hide is the model's **structure**: how many cells a
change reaches, hidden ones included, shows through the cells bound and the time a call takes.

### From the SDKs

C# `AoudaClient.EvaluateAsync` and TypeScript `client.evaluate` take the overrides as typed values and answer the same fields; see the
[.NET](../clients/dotnet.md#what-if-evaluation-bl-2063-next-train) and [TypeScript](../clients/typescript.md#what-if-evaluation-bl-2063-next-train) client pages.

---

## Scenarios: a draft the database keeps

(**BL-2063, next train**) A [what-if](#what-if-evaluate-without-writing) holds the draft in the caller: close the tab and it is gone, and nobody
else can see it. A **scenario** is the same draft **stored in the database**, as rows of a table you own — so it survives a reload, can be
shared (a `low` and a `high` case the whole team evaluates), is secured by the table's own statements, and can be **kept**: applied to the model as
ordinary writes. Every JSON answer below is output of a real server, run on the model of [the first sections](#the-model-on-one-screen) plus a `capex`
table; keys and tokens are shortened where marked.

There is **no scenario column on the model** and no copy of it. A "low" case does not double the formula cells: it is a handful of rows in a
scenario table that no formula reads, evaluated on demand by the very computation a write would run. (A key column that multiplies every formula
cell by the number of cases is the shape this replaces.)

### The scenario table

An ordinary table you create with `"scenarios": true` and the fixed columns below; others (an owner, a note) may be added. The table is yours:
**its security is the table's**, and a database may hold as many as you like — one per project, private drafts in one and shared cases in another.

```bash
curl -s -X POST "$AOUDA/api/databases/finance/tables" "${A[@]}" -d '{
  "database": "finance", "name": "drafts", "scenarios": true,
  "columns": [
    { "name": "scenario",     "type": "String", "primaryKeyOrder": 1 },
    { "name": "key",          "type": "String", "primaryKeyOrder": 2 },
    { "name": "table",        "type": "String", "primaryKeyOrder": 3 },
    { "name": "column",       "type": "String", "primaryKeyOrder": 4 },
    { "name": "value",        "type": "String" },
    { "name": "basedOn",      "type": "String", "isNullable": true },
    { "name": "basedOnKnown", "type": "Bool" }
  ]
}'
```

| Column | Holds |
|---|---|
| `scenario` | The scenario's name. |
| `key` | The overridden row's key as the formula index writes it: each part typed (`s:Revenue`, `i:2026`), joined by the character U+001F. |
| `table`, `column` | The overridden cell. |
| `value` | The override, as its column holds it, in its JSON text. |
| `basedOn`, `basedOnKnown` | The stored value when the override was set, and whether it was recorded (a recorded stored null and "not recorded" differ). |

The shape is checked when the table is created or changed, and the attribute is **fixed at create**. A table that breaks it is refused,
naming the rule; a scenario route on a table that is not a scenario table is refused the same way:

```json
{"error":"Scenario table 'broken' has the column 'key' (String, primary key 2) (ADR 0079 D-9).","code":"SCENARIO_TABLE_INVALID","details":null,"requestId":null}
{"error":"Table 'pnl' is not a scenario table (ADR 0079 D-9).","code":"SCENARIO_TABLE_INVALID","details":null,"requestId":"…","remedy":"Nothing was written. Name a table created with \"scenarios\": true (a scenario table), or create one."}
```

A scenario table may be partitioned (by `key`, say) (**BL-2063, next train**): every scenario route reads a scenario by its name across
partitions, under the caller's row policy, and needs no partition filter.

You do not write the rows by hand: the routes below write them with the right texts. A raw write is allowed — the table is an ordinary one — but its
rows are **validated at commit** on every write path (the cell must exist and be overridable, the texts canonical), and **an override written
without a `basedOn` is not tracked for staleness**. Listing scenarios is an ordinary read of the table:

```json
{"columns":["scenario","key","table","column","value","basedOn","basedOnKnown"],"data":[
  ["low","low","plan","plan","plan"], ["s:Revenue\u001Fi:2026","s:Crane","s:Revenue\u001Fi:2026","s:Profit\u001Fi:2026","s:Pump"],
  ["pnl","capex","pnl","pnl","capex"], ["value","value","value","value","value"],
  ["900","90000","1500","700","130000"], ["1000","80000","1000","400","120000"], [true,true,true,true,true]],"rowCount":5, …}
```

### Set: record the draft, and what it was based on

`PUT /api/databases/finance/scenarios/drafts/plan/overrides`, one or more `{ table, key, column, value }`. **You do not send `basedOn`**: the
server reads each cell's stored value *as you* and records it, so the draft knows what it started from. Setting a cell again re-bases it.

```json
{ "overrides": [
  { "table": "pnl",   "key": { "Field": "Revenue", "Period": 2026 }, "column": "value", "value": 1500.00 },
  { "table": "pnl",   "key": { "Field": "Profit",  "Period": 2026 }, "column": "value", "value": 700.00 },
  { "table": "capex", "key": { "Item": "Pump" },                      "column": "value", "value": 130000.00 } ] }
```

```json
{"overrides":[
  {"table":"pnl","key":{"Field":"Revenue","Period":2026},"column":"value","value":"1500.00","basedOn":"1000.00","formulaCell":false},
  {"table":"pnl","key":{"Field":"Profit","Period":2026},"column":"value","value":"700.00","basedOn":"400.00","formulaCell":true},
  {"table":"capex","key":{"Item":"Pump"},"column":"value","value":"130000.00","basedOn":"120000.00","formulaCell":false}],"token":"02eab762…435b"}
```

`Profit` is a formula cell: typing over it is allowed here as in an evaluation (`formulaCell: true`). One call is **one write** — when any override
is refused (a row that does not exist, a value the column cannot hold, a cell twice), nothing is written and the answer is the evaluation's
`400 FORMULA_OVERRIDE_INVALID`. Setting a cell **replaces its row whole**: a note column you added goes back to its default. A `basedOn` in the
request is refused, because it would be a claim, not a reading:

```json
{"error":"Override 0 gives a 'basedOn': a scenario's basedOn is the stored value as you read it when the override is set, which the set records itself. Leave it out.","code":"INVALID_REQUEST","details":null,"requestId":null}
```

### Evaluate a scenario

A set of the [evaluation](#what-if-evaluate-without-writing) names the scenario — and may add the edit not yet saved, which wins on the same cell.
Several scenarios side by side are several sets:

```json
{ "sets": [
  { "name": "low",  "scenarioTable": "drafts", "scenario": "low" },
  { "name": "plan", "scenarioTable": "drafts", "scenario": "plan",
    "overrides": [ { "table": "pnl", "key": { "Field": "Cost", "Period": 2026 }, "column": "value", "value": 640.00 } ] } ] }
```

The answer is the evaluation's, with three differences. The scenario's overrides are in `overrides` first, each marked **`fromScenario: true`**,
and **`stale` follows the `basedOn` recorded when each was set** — here, after another writer changed the pump from 120 000 to 125 000, and after a
row of the `low` case (the crane) was deleted:

```json
{"sets":[
  {"name":"plan","position":"02eab762…","changed":[{"table":"pnl","key":{"Field":"Tax","Period":2026},"column":"value","stored":"88.00","value":"154.00","reason":null,"withheld":false,"explain":null}],
   "overrides":[
    {"table":"capex","key":{"Item":"Pump"},"column":"value","value":"130000.00","stored":"125000.00","stale":true,"formulaCell":false,"fromScenario":true},
    {"table":"pnl","key":{"Field":"Profit","Period":2026},"column":"value","value":"700.00","stored":"400.00","stale":false,"formulaCell":true,"fromScenario":true},
    {"table":"pnl","key":{"Field":"Revenue","Period":2026},"column":"value","value":"1500.00","stored":"1000.00","stale":false,"formulaCell":false,"fromScenario":true}]},
  {"name":"low","position":"02eab762…","changed":[ … Profit 400 → 300, Tax 88 → 66 … ],
   "overrides":[{"table":"pnl","key":{"Field":"Revenue","Period":2026},"column":"value","value":"900.00","stored":"1000.00","stale":false,"formulaCell":false,"fromScenario":true}],
   "invalid":[{"table":"capex","key":"s:Crane","column":"value","reason":"no row of 'capex' has the key (Crane): an override names a cell that exists (a new row is a structural what-if)."}]}]}
```

- **`invalid`** lists a stored override that names no cell today — its table or column dropped, its row deleted, or a row you may not read — and the
  rest of the scenario is evaluated. (A scenario outlives the model it was written against; an override of the *request* that names no cell
  still refuses the call.) `invalid` and `fromScenario` are left out when empty or false, so a plain what-if's answer is unchanged.
- **Naming half of the pair** — `scenarioTable` without `scenario` — is `400 FORMULA_OVERRIDE_INVALID`, as is a scenario table that does not exist or is
  not one.
- Everything else is the evaluation: the bounds (the scenario's overrides and the request's together count against the 1 000), the token, the
  primary only, and `withheld`. Evaluating **writes nothing**, the scenario's rows included.

### Keep: apply it as ordinary writes

`POST /api/databases/finance/scenarios/drafts/plan/keep`, no body. Each of your overrides is applied as **your own** conditional update of its
cell — *only if the cell still holds the value the override was set over* — and a kept override leaves the scenario. Typing over a formula is kept
the way a spreadsheet does it: the **formula is removed** (the row becomes an input) in the same write, and the answer says so.

> **Keep is not atomic.** There is no transaction. Each override is its own write, answered on its own; someone reading in between may see figures
> computed from a partly kept scenario; and a Keep that fails midway leaves the overrides it already kept kept. **Keep again continues** — an
> override whose cell already holds its value is `kept` with no write — and never writes a value twice. Read the answer: a `200` does not say
> that everything was kept.

The pump moved while the plan was a draft, so its override is stale. The answer, in the scenario's order:

```json
{"overrides":[
  {"table":"capex","key":{"Item":"Pump"},"column":"value","value":"130000.00","outcome":"stale","basedOn":"120000.00","stored":"125000.00","written":false,
   "reason":"the stored value of 'capex.value' moved since the override was set; nothing was written and the override stays in the scenario. Set it again to re-base it, or delete it."},
  {"table":"pnl","key":{"Field":"Profit","Period":2026},"column":"value","value":"700.00","outcome":"kept","basedOn":"400.00","stored":"400.00","written":true,"formulaRemoved":true},
  {"table":"pnl","key":{"Field":"Revenue","Period":2026},"column":"value","value":"1500.00","outcome":"kept","basedOn":"1000.00","stored":"1000.00","written":true}],
 "invalid":[],"token":"02eab762…435b"}
```

| Outcome | What happened |
|---|---|
| **`kept`** | The cell holds the value and the override is gone from the scenario. `written: false` means it already held it. `formulaRemoved: true`: the row's formula was set null in the same write. |
| **`stale`** | The stored value moved since the override was set. **Nothing was written; the override stays**, to be set again (which re-bases it on what is there now) or discarded. |
| **`refused`** | Your write was refused — `code` says why: your `write` statements do not admit the row (`AUTH_ROW_DENIED`), a check of the table, a transform. Nothing written; the override stays. Also an override whose scenario row your `delete` statements would not let you remove: Keep writes nothing it could not then take out of the scenario. |
| **`invalid`** (the second list) | The override names no cell today. Not written, left in the scenario. |

In the model afterwards: Revenue is 1 500, Profit is 700 **and has no formula** (an input from now on; Tax computes from it, 154.00), and the
pump is still 125 000 — the other writer's value was not written over. The scenario holds exactly what was not kept:

```json
{"columns":["scenario","key","table","column","value","basedOn","basedOnKnown"],"data":[["plan"],["s:Pump"],["capex"],["value"],["130000"],["120000"],[true]],"rowCount":1, …}
```

**Keep again** changes nothing it has already done: the stale pump is still stale and nothing is written (`"overrides":[{"…Pump…","outcome":"stale",…}]`).
Set the pump again — it re-bases on 125 000 — and Keep: `outcome: "kept"`, `basedOn: 125000.00`, `written: true`, and the scenario is empty.
The `low` case, kept afterwards, shows the other two answers: its revenue is `stale` (the plan kept 1 500 over the 1 000 it was based on) and the
crane's row is gone, so that override is in `invalid` and stays.

A few rules worth knowing:

- **A typed-over formula goes stale when anything it reads moves.** Its `basedOn` is the value the formula had computed when you typed over it
  (Profit, 400); if another writer changes Cost, the formula recomputes and its stored value is no longer the one your draft started from, so the
  override is `stale` (and Keep leaves it) even though nobody wrote Profit. That is the same question as for an input — "is what is stored still
  what you saw?" — and the answer is safe: Keep never writes a typed-over figure over a number you have not seen.
- **The order.** Keep writes the overrides of formula cells first, each before the cells it reads, then the input cells. The maintainer
  recomputes between Keep's commits, so in any other order Keep's own write of an input would move a formula cell it still had to keep and make it
  `stale` for good. In this order `stale` always means *someone else* moved the cell.
- **Authority is yours.** The writes are your updates: your `write` statements decide which rows they may match and whether the new row passes; your
  `delete` statements decide whether a kept override may leave the scenario. Nobody can keep what they could not write.
- **The model may change under a Keep.** A table or column dropped meanwhile makes that override `invalid`; a scenario table dropped during Keep
  stops it (the one whose write landed is `kept`, the rest `invalid`); a table changed between Keep's read and its write answers `stale`. Never
  an error after a write.
- A Keep that ends in a server failure **after some writes landed** (a capacity refusal on a later override) answers `500 WRITE_APPLIED_RESPONSE_FAILED`
  with no `Retry-After` (**BL-2063, next train**): the earlier writes are applied, and neither SDK re-sends it. The scenario table tells what was kept
  (those overrides are gone): run **Keep again**. A failure before the first write (a target's update, or the removal of the row of an override its target
  already holds) is the ordinary refusal — `503 MEMORY_BUDGET_EXCEEDED` with a `Retry-After`, nothing applied — which the SDKs re-send.

### Discard

`DELETE /api/databases/finance/scenarios/drafts/low` deletes the scenario's rows — **that scenario's only**, and only those your `delete`
statements admit — and answers how many: `{"rowsDeleted":1,"token":"…"}`. Discarding a scenario with no rows answers `rowsDeleted: 0`. A table that is
not a scenario table is `400 SCENARIO_TABLE_INVALID`, whatever your `delete` statements admit (**BL-2063, next train**).

### Private drafts and shared cases

A scenario is **the rows of the table you may read**; the table's statements decide:

- **A private draft:** add an `owner` column to the scenario table and give users `read`, `write` and `delete` statements whose row condition names
  themselves — `{ "and": [ { "column": "owner", "op": "eq", "principal": "id" } ] }` (the same condition as [Build apps](build-apps.md#3-apply-it)
  uses). Each user then sets, evaluates, discards and keeps only their own rows; another's draft is not in their scenario and never reported
  — not even as `invalid`.
- **A shared case:** a grant on the table (`read` for everyone who may look at "low" and "high", `write` and `delete` for those who maintain
  them).
- **Name private drafts apart.** The key of a row is `scenario, key, table, column`, so **two users' private drafts with the same scenario name share
  each cell's row**: the second user's set of a cell the first holds is refused `403 AUTH_ROW_DENIED` — which also tells them that some draft of
  that name holds the cell (the ordinary upsert's property: a write to a row you may not read says so). Give each user their own scenario
  name — their id as a prefix — and the question does not arise.
- **A value you could not have read is not shown.** The [evaluation's security rules](#security-an-override-is-a-probe) apply to a scenario
  unchanged: an override on a row you may not read is a missing row, a cell that reads one is `withheld`, and a table you may not read is the
  policy's `403`.

### From the SDKs

C# `client.Scenario("drafts", "plan")` and TypeScript `client.scenario("drafts", "plan")` give the scenario `set`, `evaluate`, `discard` and `keep`;
the scenario's table is declared with `scenarios: true` in `createTable`. Neither SDK re-sends a scenario write after an outcome that proves
nothing — a timeout, a plain 503: call it again, which for Keep is safe. See the [.NET](../clients/dotnet.md#stored-scenarios-bl-2063-next-train) and
[TypeScript](../clients/typescript.md#stored-scenarios-bl-2063-next-train) client pages.
A scenario table declared **live** adds nothing to those calls: the SDKs declare it (`ScenariosDeclaration.LiveInto` in C#, `scenarios: { live: true, values }` in
TypeScript), type the values table's row (`ScenarioValueRow`) and type its one new refusal, `SCENARIO_LIVE_LIMIT`; [live scenarios](#live-scenarios-the-values-table) below says the rest.

---

## Live scenarios: the values table

(**BL-2063, next train**) A stored scenario is **evaluated when you ask**. A **live** scenario is evaluated **for you, all the time**: the database
keeps each live scenario's computed figures in a table, so a grid can subscribe to "the low case" and see every dependent number move when an input
of the model — or an override of the case — changes. You do not call anything to see them. Every JSON answer below is output of a real server, run on
the model of [the first sections](#the-model-on-one-screen) (`pnl` with `Profit`, `Tax` and `Margin` as formula rows) and a `cases` scenario table;
a request or an answer is shortened where marked.

A live scenario costs the maintainer work on **every commit that reaches its cells** ([the cost](#the-cap-and-the-cost)), and a values table is a **copy
of computed figures that readers see under that table's own policy** ([security](#security-of-a-live-scenario)): both are reasons it is a choice made per
scenario table, not the default of a scenario.

### Declare it: the values table first

A live scenario table is a [scenario table](#the-scenario-table) with `"scenarios": { "live": true, "values": "<table>" }` instead of `true`. The
**values table** is an ordinary table you create **first**, with a fixed shape — and nothing else in it, because only the formula maintainer writes it:

| Column | Type | |
|---|---|---|
| `scenario` | `String` | primary key 1 — the live scenario's name |
| `key` | `String` | primary key 2 — the cell's key as the formula index writes it (`s:Profit` U+001F `i:2026`: each part typed, joined by U+001F) |
| `table` | `String` | primary key 3 — the cell's table |
| `column` | `String` | primary key 4 — the cell's column (a formula row's driven column) |
| `value` | `String`, nullable | the cell's value in the scenario, as its JSON text (`"300"`, `"0.33"`); SQL null when the value is null in the scenario |
| `reason` | `String`, nullable | why it is null there (`"division by zero."`, as [`explain`](#a-cell-that-cannot-be-computed-null-and-explain) says it); SQL null otherwise |

```bash
curl -s -X POST "$AOUDA/api/databases/finance/tables" "${A[@]}" -d '{
  "database": "finance", "name": "casevalues",
  "columns": [
    { "name": "scenario", "type": "String", "primaryKeyOrder": 1 }, { "name": "key",    "type": "String", "primaryKeyOrder": 2 },
    { "name": "table",    "type": "String", "primaryKeyOrder": 3 }, { "name": "column", "type": "String", "primaryKeyOrder": 4 },
    { "name": "value",    "type": "String", "isNullable": true },   { "name": "reason", "type": "String", "isNullable": true } ] }'

curl -s -X POST "$AOUDA/api/databases/finance/tables" "${A[@]}" -d '{
  "database": "finance", "name": "cases", "scenarios": { "live": true, "values": "casevalues" },
  "columns": [ …the seven columns of a scenario table… ] }'
```

The table detail (`GET …/tables/cases`) and the schema read `"scenarios":{"live":true,"values":"casevalues"}` back (a stored scenario table says `true`). The
attribute is **fixed at create**, like a stored one's. A live declaration that breaks a rule is `400 SCENARIO_TABLE_INVALID`, naming it — the values
table must exist, have exactly these columns, be `Strict`, and belong to one live table:

```json
{"error":"Scenario table 'cases' names its values table 'casevalues', which does not exist; create the values table first (ADR 0079 D-9).","code":"SCENARIO_TABLE_INVALID","details":null,"requestId":null}
{"error":"Values table 'badvalues' has the columns scenario, key, table, column, value and reason and no other ('note' is one): only the formula maintainer writes it (ADR 0079 D-15).","code":"SCENARIO_TABLE_INVALID","details":null,"requestId":null}
```

A values table cannot be dropped while its live table exists, and **a formula may not read a values table** (`400 FORMULA_REFERENCE_INVALID`: its rows are
the maintainer's output, an edge the formulas' dependency graph cannot see, so a formula over one could not settle). A live table needs a **formula table to
compute from**: with none, there is nothing to evaluate and a token read of its values table waits until `409 TOKEN_UNSATISFIED`.
Declare a live table over an **empty** values table (**BL-2063, next train**): rows the values table already holds when the live table is created —
your own, or a dropped live table's — are not checked then, and readers see them as computed figures until the server's next start, which
deletes the rows of every scenario the live table does not hold. To reuse a values table after dropping its live table, truncate it first
(once its live table is gone it is an ordinary table).

### What it holds, and when it changes

Set and discard scenarios with the [routes you already have](#set-record-the-draft-and-what-it-was-based-on). The first read of the values table after
setting `low` (revenue 900) answers the cells that now differ from the stored model:

```json
{"columns":["scenario","key","table","column","value","reason"],"types":["String","String","String","String","String","String"],
 "data":[["low","low","low"],["s:Profit\u001Fi:2026","s:Margin\u001Fi:2026","s:Tax\u001Fi:2026"],["pnl","pnl","pnl"],["value","value","value"],["300","0.33","66"],[null,null,null]],"rowCount":3, …}
```

It holds **only the cells whose value in the scenario differs from the stored one**: three rows here, not the model's whole size, and no row for `Revenue`
itself (an override on an input is not a computed cell). Several scenarios share the table, told apart by `scenario`; one read of the whole table answers all of them.

- **A cell back at its stored value loses its row.** Setting `low`'s revenue to what the model holds (1000) makes nothing differ; the next read of
  `low` answers `"rowCount":0`.
- **A cell that cannot be computed in the scenario has a null value and a reason.** With revenue overridden to `0` the margin is a division by zero:
  `"data":[["zero","zero","zero"],["s:Profit\u001Fi:2026","s:Margin\u001Fi:2026","s:Tax\u001Fi:2026"],…,["-650",null,"-143"],[null,"division by zero.",null]]`.
- **The scenario follows the model.** A scenario is recomputed when its overrides change (set, [Keep](#keep-apply-it-as-ordinary-writes) or discard), **when
  a commit changes a cell its overrides' closure reads** — another writer moving `Cost` from 600 to 650 moved `low`'s answers (`Profit` 300 → 250, `Tax` 66 → 55, `Margin`
  0.33 → 0.28) with nothing sent to the scenario — when a formula is added, edited or removed, and at every restart.
- **An override that names no cell today** (its row deleted, its table or column dropped) is left out of the computation, as in an [evaluation](#evaluate-a-scenario);
  it takes effect again if the row comes back.
- **Its values follow its override rows.** A discard empties them: after `DELETE …/scenarios/cases/high` the next read of `high` answers no rows. A
  [Keep](#keep-apply-it-as-ordinary-writes) takes out the overrides it kept — their cells now hold those values in the model, so they no longer differ — and an
  override it leaves (`stale`, `refused`, `invalid`) keeps its figures in the values table. Keep is still not atomic: a live scenario is the same stored scenario, computed.

The values are exactly what [evaluating the same scenario](#evaluate-a-scenario) answers as `changed` to a caller who may read every row of the scenario and of what
its cells read — one computation, the formula maintainer's, not a second implementation — so a keystroke-by-keystroke draft (an evaluation) and a shared case everyone
watches (a live scenario) never disagree. A caller with less access evaluates their own rows of the scenario and sees a cell that reads a row they may not read as
`withheld` ([the probe rule](#security-an-override-is-a-probe)); the values table is computed as the database ([below](#security-of-a-live-scenario)).

### Read it, subscribe to it, and what "eventually" means

The values table is an **ordinary table**: query it, filter it, and subscribe to it like any table (a grid subscribes to `scenario = "low"` — the
[same subscribe message](#live-subscriptions), its `spec` reading `casevalues`). There is no other call.

```json
{ "type": "subscribe", "id": "low-case",
  "spec": { "database": "finance", "from": { "table": "casevalues" },
            "where": { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "scenario" }, { "type": "literal", "value": "low" } ] } } }
```

*(a shape, not output: the subscribe message of the section below, aimed at the values table)*

A subscriber receives the maintainer's rows as it writes them: a cell that differs arrives as an insert or an update, a cell back at its stored value as a delete
(a cell may be written more than once while a burst of commits settles: the last row is the answer). **A live value is eventual, as a formula's is** ([When values change](#when-values-change-eventual-consistency-and-tokens)): the maintainer computes the scenario
*after* the write that changed it, in the pass that follows the commit, so a plain read right after a write may still show the figures of before.

- **A read that carries the write's consistency token waits** for the maintainer: the `token` of the write is sent as `X-Aouda-Token` (both SDKs do it for
  you) and the read answers once the live values reflect it. The reads above did exactly that. When the wait runs out (`waitMs`, default 250 ms, at most 30 000)
  the answer is `409 TOKEN_UNSATISFIED`; wait again.
- **A values table has a cover of its own**: its token read waits for the live computation of **its** live table's scenarios and for the base formulas those read, not
  for another live table's. A live computation that fails again and again holds its values table's cover, and the database's formula watermark, until it succeeds.
- **A replica** serves the replicated values rows and computes none; a token read of a values table there is refused `421 FORMULA_TOKEN_REQUIRES_PRIMARY`, as for a
  formula table. A change event of a values table carries what its values reflect, so a subscriber can keep the highest token it has seen.

### Nobody writes it but the maintainer

Every other write to a values table is refused **`409 FORMULA_VALUE_WRITE_REFUSED`** and nothing is written — an insert, an upsert, an update, a merge, a delete, a
truncate, a delete-before and a bulk load alike, from any caller (the server's operator included):

```json
{"error":"table 'casevalues' is a live scenario table's values table: the formula maintainer computes its rows from the scenarios' overrides, and a write to it is refused (ADR 0079 D-15). Change the overrides in the scenario table instead.","code":"FORMULA_VALUE_WRITE_REFUSED","details":"Nothing was written. A computed value is the formula maintainer's to write: write a formula row's formula as null to make it an input; a live scenario's values follow its overrides.","requestId":"…"}
```

The rows are the maintainer's output; to change a figure, change the scenario's overrides (or the model).

### Security of a live scenario

A live value is computed **as the database does** — every formula value is (see [Security](#security)) — and **read under the values table's policy**. Two rules follow, and
neither is optional:

- **Who may set an override in a live table.** The override's **writer must be able to read every row its closure reads** — its own row, every formula cell that
  depends on it, and every row those read — because what is written is a value computed from them, shown to readers of the values table. A writer who may not is
  refused **`403 FORMULA_REFERENCE_NOT_READABLE`**, which names the **override**, never the hidden row (what the writer learns is that the override's closure reads a row they
  may not read: structure, which an [evaluation's](#security-an-override-is-a-probe) cells bound already shows). This is the rule a formula's writer is held to, applied to the
  override; it is checked **at the write**, on every path that writes the live table's rows, and a grant or a formula changed *later* does not re-check an override already stored.
  *(The refusal's code and rule are stated here; this page's run used the server's operator, who may read everything, so it shows no output of it.)*
- **Who may read the values table.** Whoever may read it sees the computed figures of every scenario in it, **whether or not they may read the rows those figures were computed from**.
  Give `read` on a values table to the people who may see the model's figures, the way you would on a [materialized query's result](materialized.md); a private draft in a live
  table is therefore not private from a reader of its values table. A row condition on the values table's `scenario` column restricts it, as on any table.

The [evaluation's](#security-an-override-is-a-probe) probe rule — a cell that reads a row you may not read is `withheld` — does **not** apply to a live scenario: its figures are
the database's, readable by exactly those the values table's policy admits, and that is why the writer's rule above is what keeps a hidden row from reaching them.

### The cap, and the cost

A database keeps at most **16 live scenarios**, counted per live scenario table: a scenario name in two live tables is two live scenarios (each is its own
computation). A write that would open a 17th is refused **`409 SCENARIO_LIVE_LIMIT`** and writes nothing; changing a scenario that already exists is never a new one,
and discarding one makes room **once the maintainer has computed the discard** (a read of the values table with the discard's token waits for that; a write sent
straight after the discard may still be refused):

```json
{"error":"a database keeps at most 16 live scenarios (ADR 0079 D-16); this write to live scenario table 'cases' would open more than that.","code":"SCENARIO_LIVE_LIMIT","details":"Nothing was written. Discard a live scenario you no longer need, or keep the draft in a scenario table that is not live (ADR 0079 D-16).","requestId":"…"}
```

The cap is a limit, not a setting. A scenario you do not need computed all the time belongs in a scenario table that is **not** live — evaluate it when you look.

**The cost is a measurement, not a promise.** The maintainer recomputes a live scenario **whole** each time a commit reaches its cells, and writes the values rows that changed.
Measured on an 8-vCPU, 30 GB server with nothing else running, on a model where every commit moves every cell of every scenario (the worst case: every figure differs):

| The scenario's closure | One live scenario costs a commit about | The base pass for the same cells |
|---|---|---|
| 1 000 formula cells | 30–35 ms | about 0.25 s |
| 5 000 | 100–155 ms | about 2.5 s |
| 20 000 | 400 ms | about 19 s |

It is **linear in the live scenarios a commit reaches** — at the cap of 16 and 5 000 cells the formulas' own lag behind a commit grew from 2.5 s to 6.7 s — so a model of thousands of cells with
many live scenarios is the case to size, not a handful of named cases (low, base, high). A commit never waits for it: the cost is **lag in the figures**, never a slower write. See
[Sizing](sizing.md#formula-tables-what-they-cost) for the formula cells themselves.

### Restart, crash, restore and dump

- **Every start recomputes every live scenario** — a restart, a crash recovery, a promoted replica — after the base formulas; a values table needs no repair, and rows of a scenario the live table no longer holds are deleted.
- **A bulk load or restore into a live table** (or a truncate of it) recomputes every scenario its rows bring.
- **`aouda dump` does not write the values table's rows** (`DUMP_SCENARIO_VALUES_NOT_DUMPED`: they are computed output that may move while the dump runs), and `aouda load` creates the values table empty; the
  maintainer computes it after the load. A [backup](backup.md) is an exact copy and carries both.

---

## Live subscriptions

(**ADR 0072, 0.14.0**) A formula table is subscribed to like any table, by its own columns. (**Query-3, next train**) The subscribe carries
a query `spec` under the `Live` restriction, and the membership predicate is its `where`:

<!-- the `subscribe-table` golden's shape, on this page's table -->
```json
{ "type": "subscribe", "id": "retail-2026",
  "spec": {
    "database": "finance",
    "from": { "table": "pnl" },
    "where": {
      "type": "call", "fn": "and",
      "args": [
        { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "dept" }, { "type": "literal", "value": "Retail" } ] },
        { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "year" }, { "type": "literal", "value": 2026 } ] }
      ]
    }
  } }
```

- After an input edit the subscription receives the input's change, then **each formula row that changed, once**, at its final value. A
  recompute that left a value unchanged sends nothing. A value computed before you subscribed is in the snapshot.
- A row's formula is its JSON object in a snapshot page's `data` and in a change's `row` and `prev` (a map in MessagePack).
  (**BL-1495, 0.15.0**) A snapshot's `column_types` names the column `"Expression"`.
- A change event's `token` is a valid cover for a later token read: it never claims an input the event's values do not reflect. Tokens are
  not ordered across events: **keep the highest you have seen.** A notice's token (`horizon`, `range_delete`) is not a cover.
- `at_least` on a subscribe of a formula table waits for the maintainer exactly as a read does, with the same `409 TOKEN_UNSATISFIED` and
  `421 FORMULA_TOKEN_REQUIRES_PRIMARY`.

See [Real-time streaming](real-time.md) for the protocol.

---

## Security

(**ADR 0072, 0.14.0**) **A formula table's security is the table's own**, set by its owner like any table's: who may read, write and
subscribe, which rows (a statement's `where`), what a browser may run. There is no special grant, role
or default. The [guide](financial-model.md#step-9-who-may-see-and-write-what) puts a department row condition on two formula tables.

One rule is added:

> **Whoever writes a formula must be allowed to read every row it reads.** Without it, a user who may write one table could read any row
> of any table by writing a formula over it and reading its value. With it, a formula discloses only what its writer could have copied by
> hand.

- The server checks it **when the formula is written**, as the writing caller, for every row the formula reads: the caller's read access to
  the table, its row and partition conditions, a materialized query result's source security — exactly what a `/query` of that table by the
  same caller with `where <primary key> = <key>` would return. A refusal is **`403 FORMULA_REFERENCE_NOT_READABLE`**, naming the formula
  row and the reference, never whether the referenced row exists.
- **A row that does not exist yet** is judged on its key when the conditions name only key columns, and refused otherwise.
- **A row the same write gives whole** (an insert's other rows, a bulk load's formula rows) is the writer's own. An update never counts as
  giving a row whole, and a seed's rows count only to the formula each carries.
- What is checked is every formula the write sets or moves: a new or changed formula, one an upsert writes again, a formula row whose key
  change moves its references. An input edit or a removal checks nothing.
- **The embedded engine** has no caller and is trusted, as for every embedded call.

What follows from security being the table's:

- **A formula is visible to whoever may read its row.** There are no private formulas.
- **A value is computed as the database**, once, and shared with everyone who may read its row — even when it reads rows a viewer cannot,
  exactly as a number the writer had copied by hand. **A writer who later loses access** to a row a formula reads does not invalidate the
  formula, as a copied number is not recalled.

---

## Changing the schema

(**ADR 0072, 0.14.0**) A DDL that would break a formula's reference is refused with **`409 FORMULA_TABLE_REFERENCED`**, naming the
cells (through the table routes and `schema/apply`, where it is a failed entry):

- dropping or renaming a table a formula reads — or a source table of a materialized query whose result a formula reads. A formula
  table that only its own formulas read, each leaving the `table` out, may be renamed: those formulas follow the rename;
- dropping, renaming or changing the type of a column a formula reads — the driven column included, when formulas read it;
- any change to the primary key of a table a formula reads, or a looser uniqueness; a formula table's own key does not change while it has
  formula cells;
- changing a driven column's type so a formula in it, or one reading it, would no longer [fit](#types-the-driven-column-decides);
- adding an Expression column to a source table of a materialized query whose result a formula reads. The table would become a formula
  table under a query a formula reads, which a formula may [not read](#references); its formulas could then close a loop through the
  query that no check can see.

A *source table* of a query, in this list, is any table on its chain: the table it reads, and when it reads another query's
result, that query's source too.

Allowed: `TRUNCATE` (formulas reading the table compute from the empty table; a truncated formula table's formulas are gone), deleting rows,
dropping an Expression column (its values stay, as inputs), adding columns — an Expression column too, on any table that is not a source table of
a query a formula reads.

---

## Restart, replicas, branches and backup

(**ADR 0072, 0.14.0**)

- **Every open recomputes every formula**: a restart, a crash recovery, an exact restore. Until that has finished a token read waits (and
  answers `409 TOKEN_UNSATISFIED` if the wait runs out); a read without a token may still show a value from before. At 100 000 formula
  cells the open takes several seconds longer — 7 to 21 s measured on 8 vCPUs, plus about 5 s of recompute (see [Sizing](sizing.md#formula-tables-what-they-cost)).
- A **replica** applies the primary's computed values as ordinary rows and computes none. It serves reads without a token; a token read of a
  formula table is refused `421 FORMULA_TOKEN_REQUIRES_PRIMARY`. A replica refuses
  [`explain`](../reference/http-api.md#explain-a-formula-cell) with `503 FORMULA_NOT_MAINTAINED`: it would read the replica's own tables,
  which do not hold the replicated rows, and an index replication never updates (**BL-1511, 0.15.0**). Explain on the primary.
- A node whose formula maintainer is not running refuses a wait for it with **`503 FORMULA_NOT_MAINTAINED`**: a branch, a server in the
  moment before its replication role is resolved, and a promoted node until BL-1441 is fixed. Read there; wait on the primary. The SDKs do
  not retry it: it is the node's state, not overload.
- A **branch** validates formulas written on it like the main database (its index of formulas is built when it opens) but computes none: it
  shows the values it inherited, and a formula written on the branch has a null value (BL-1436). `explain` still works on a branch: it
  shows what the formula computes now from the branch's rows, beside the null the branch stores.
- **Live scenarios** (**BL-2063, next train**): a restart or crash recomputes every live scenario; a replica serves the replicated values table and computes none, and refuses a
  token read of it `421 FORMULA_TOKEN_REQUIRES_PRIMARY`; `aouda dump` does not carry a values table's rows (the maintainer computes them after a load). See
  [the live section](#restart-crash-restore-and-dump).
- **Point-in-time restore**: see BL-1485 under [Known issues](#known-issues) before restoring a database that has formula tables to a point in
  time.

---

## Limits, and what is not there

(**ADR 0072, 0.14.0**)

| Limit | Value |
|---|---|
| Formula cells per database | 100 000 (`FORMULA_LIMIT_EXCEEDED`); a write that does not add cells past it is allowed |
| A chain of formulas, each reading the next | 16 (`FORMULA_DEPTH_EXCEEDED`) |
| A reference's key | The full strict primary key. A declared unique key is not served (BL-1405). |
| Token wait | `waitMs` default 250 ms, at most 30 000 ms |
| A what-if evaluation (**BL-2063, next train**) | 16 sets a call, 1 000 overrides a set, 100 000 formula cells evaluated a call, a 10 s deadline (`FORMULA_EVALUATE_TOO_LARGE`) |
| A stored scenario (**BL-2063, next train**) | 1 000 overrides (a set, an evaluation of it, a Keep — the rows you may read); scenario overrides count against no formula cap and wake nothing |
| Live scenarios (**BL-2063, next train**) | 16 a database, across all its live scenario tables, a name in two live tables counting twice (`SCENARIO_LIVE_LIMIT`, 409); a limit, not a setting. A values table is written by the maintainer alone (`FORMULA_VALUE_WRITE_REFUSED`) |

There is no configuration key for any of this.

**Not there, by decision:** a text formula syntax (`= Revenue - Cost`: the SDK builders write the JSON); history of values or formulas;
column-level security (private formulas); a variant type (one type per driven column); ranges or aggregation across rows in a formula (a
`SUM` is a [materialized query](materialized.md) whose result row a formula reads); a structural what-if (**BL-2063, next train**: an
[evaluation](#what-if-evaluate-without-writing) answers changed *values*, not new rows, changed formulas or new columns); an **atomic Keep**
(**BL-2063, next train**: a [Keep](#keep-apply-it-as-ordinary-writes) is one write per override and **not atomic**; a transaction across tables is BL-1122); a scenario on a branch (a branch computes no formulas, BL-1436); a live scenario that is not eventual (its values follow the write that changed them, as a formula's do), or one computed incrementally (the maintainer recomputes a woken scenario whole, which is why the cap is 16); an
evaluation as of a past point; Excel compatibility or `A1` addressing; a
grid or UI component; values computed per viewer.

---

## Known issues

(**ADR 0072, 0.14.0**)

- **BL-1481** — `Int64` arithmetic in a formula wraps on overflow instead of making the cell null ([Types](#types-the-driven-column-decides)).
  The same is true of `setExpr` and transforms today.
- **BL-1485** — a point-in-time restore whose target is after a table was created (the table did not exist at the backup) can keep both
  versions of a row updated before the target. On a formula table the database then meets two formulas for one cell and **refuses to open**
  rather than pick one. Restore such a database exactly, or to a point before its formula tables were created, until this is fixed.
- **BL-1441** — after a promotion the promoted node keeps reading through the replica overlay, so it keeps its formula maintainer stopped
  (`503 FORMULA_NOT_MAINTAINED`). Do not rely on a failover for live values.
- **BL-1436** — a branch computes no formulas.
- **BL-1486** — a token read of a materialized query built over a formula table is not judged by the formula maintainer and may answer
  before the formulas have caught up.
- **BL-1482** — a derived-column or server-time DDL on a formula table is not checked for a cycle through the driven value, and does not
  wake the formulas over it.
- **BL-1488** — a bulk load in the default `coerce` validation that names an existing formula row's key can leave a second formula row for
  the cell.
- **BL-1492** — in the C# SDK a typed (POCO) read gives a non-nullable property its type's default for a null: map a driven column as
  `decimal?`, or a null formula cell reads as `0`.
- **BL-2065**, **BL-2067** (**BL-2063, next train**) — a [what-if evaluation](#what-if-evaluate-without-writing) reads a **derived** or
  **server-time** column as stored (a write would recompute it), and does not carry an override through a [materialized query](materialized.md)'s
  result to a formula that reads it.
- **BL-1449**, **BL-1450** — in the TypeScript client: two first `subscribe` calls on a fresh client can race the WebSocket opening (wait for
  the first one's snapshot); every HTTP request leaves an `abort` listener on a long-lived client.

---

## Troubleshooting

(**ADR 0072, 0.14.0**)

| You see | Why | What to do |
|---|---|---|
| `400 FORMULA_COLUMN_INVALID` | An Expression column's declaration, or a change to its table, breaks a rule of [the column](#the-column) | Read the message: it names the rule |
| `400 FORMULA_INVALID` | Not one valid expression; a `param`; a type the driven column cannot hold without loss; a `setExpr` on an Expression column; a formula through a transform | Fix the formula; for a type, the message says what to write (`round(x, 2)`, `cast`) |
| `400 FORMULA_REFERENCE_INVALID` | A reference names a missing or unreadable table or column, an Expression column, or a key value of the wrong type | Fix the reference; read the driven column, not the formula |
| `400 FORMULA_REFERENCE_NOT_PRIMARY_KEY` | A key that is not the table's full strict primary key | Give every key column (or leave it out to take the row's own), or declare the lookup columns as the key |
| `400 FORMULA_CYCLE` | Formulas would read each other in a loop | Break the loop; the message lists it |
| `400 FORMULA_DEPTH_EXCEEDED` | A chain longer than 16 | Shorten it |
| `400 FORMULA_LIMIT_EXCEEDED` | More than 100 000 formula cells in the database | Remove formulas, or keep inputs as plain values |
| `403 FORMULA_REFERENCE_NOT_READABLE` | The formula reads a row its writer may not read | Reference rows the writer can read, or have a writer who can read them write it |
| `409 FORMULA_VALUE_WRITE_REFUSED` | A hand-written value in a formula row, or a formula and its value in one row | Write the formula as null in the same write to make the row an input |
| `409 FORMULA_TABLE_REFERENCED` | DDL on a table or column a formula reads, or an Expression column added to the source of a materialized query a formula reads | Change those formulas first (`TRUNCATE` is allowed) |
| `409 TOKEN_UNSATISFIED` on a read | The formulas did not catch up with your token within `waitMs` — or a materialized query a formula **of this table** (or of a formula table it reads) reads cannot catch up (**BL-1505, 0.15.0**) | Read again, with a longer wait for a large model; check the queries your formulas read |
| `421 FORMULA_TOKEN_REQUIRES_PRIMARY` | A token read of a formula table went to a replica | Send it to the primary, or read without a token |
| `503 FORMULA_NOT_MAINTAINED` | This node's formula maintainer is not running (a branch, a role not resolved yet, a promoted node: BL-1441), or a what-if evaluation (**BL-2063, next train**) was sent to a replica | Wait or evaluate on the primary |
| `400 EXPR_CELLREF_NOT_ALLOWED` | A `cellRef` outside a formula | Move it into a formula |
| `400 FORMULA_OVERRIDE_INVALID` (**BL-2063, next train**) | An override of a [what-if](#what-if-evaluate-without-writing) names an `Expression` column, a missing table, column or row (a row the caller may not read is a missing row), a partial key, a value the column cannot hold unchanged, or a cell twice | The message names the set and the override: fix or drop it and send the whole draft again |
| `400 FORMULA_EVALUATE_TOO_LARGE` (**BL-2063, next train**) | A what-if past 16 sets, 1 000 overrides a set, 100 000 cells, or its 10 s deadline | Send fewer sets or overrides, or evaluate a smaller part of the model |
| `400 SCENARIO_TABLE_INVALID` (**BL-2063, next train**) | A [scenario table](#the-scenario-table)'s columns break its fixed shape, or a scenario route names a table that is not one | The message names the rule; keep the seven columns as they are, or create a new table |
| `403 AUTH_ROW_DENIED` on a scenario's set (**BL-2063, next train**) | A draft of the same name, by another user, holds that cell ([private drafts](#private-drafts-and-shared-cases)) | Give your draft its own name |
| A Keep answers `stale`, `refused` or `invalid` for some overrides (**BL-2063, next train**) | Keep is **not atomic**: those overrides were not written and stay in the scenario | Read each answer; set a stale override again to re-base it, fix a refusal's cause, drop an invalid one, then **Keep again** |
| A formula cell is null | It cannot be computed | `explain` it |
| A formula cell keeps an old value | A check on the driven column refuses null as well as the new value | `explain` it; let the check admit null |
