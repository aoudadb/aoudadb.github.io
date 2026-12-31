---
title: "HTTP API: formulas and scenarios"
parent: "HTTP API"
grand_parent: "Reference"
nav_order: 6
---

Part of the [HTTP API reference](../http-api.md): Explaining a formula cell, what-if evaluation, scenarios.

### Explain a formula cell

(**ADR 0072, 0.14.0**) `POST /api/databases/{db}/tables/{table}/explain` says why a [formula](../../guides/formulas.md) cell has the
value it has. It evaluates the cell **again now** and answers its formula, every reference with its resolved key and current value, the
value or the reason it has none, the value the row stores, and the formula cells that read it. It writes nothing, but it reads this
node's own tables, so a node that serves a replica's rows — a replica, or a promoted node until BL-1441 is fixed — refuses it with
`503 FORMULA_NOT_MAINTAINED` (**BL-1511, 0.15.0**); explain on the primary. A primary, a standalone node and a branch answer it.
It needs read access to the table.

```json
{ "key": { "dept": "Online", "line": "Margin", "year": 2028 }, "column": "amount" }
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `key` | object | Yes | The row's **full** primary key, column → value (typed as a `/query` filter value is). |
| `column` | string | Yes | The driven column, or the `Expression` column that drives it. |

**Response:** `200`

```json
{
  "table": "pnl",
  "key": { "dept": "Online", "line": "Margin", "year": 2028 },
  "column": "amount",
  "expressionColumn": "formula",
  "kind": "formula",
  "formula": { "type": "call", "fn": "round", "args": [ … ] },
  "references": [
    { "table": "pnl", "key": { "dept": "Online", "line": "Revenue", "year": 2028 }, "column": "amount",
      "readable": true, "value": "0.00", "isFormulaCell": false, "error": null },
    { "table": "pnl", "key": { "dept": "Online", "line": "EBIT", "year": 2028 }, "column": "amount",
      "readable": true, "value": "-830.00", "isFormulaCell": true, "error": null }
  ],
  "value": null,
  "reason": "division by zero.",
  "storedValue": null,
  "readBy": [
    { "table": "pnl", "key": { "dept": "Online", "line": "MarginGap", "year": 2028 }, "column": "amount" },
    { "table": "pnl", "key": { "dept": "Online", "line": "Tax", "year": 2028 }, "column": "amount" }
  ]
}
```

| Field | Description |
|-------|-------------|
| `table`, `key`, `column`, `expressionColumn` | The cell: its row's key, its driven column and the Expression column that drives it. |
| `kind` | `formula` (the row carries a formula), `input` (its formula is null: `value` is the stored input, `references` is empty) or `noRow`. |
| `formula` | The row's formula as a JSON object; `null` for an input or no row. |
| `references` | Each cell the formula reads: `table`, the **resolved** `key` (the shorthands filled in from the row), `column`; `readable`; and, when readable, its current `value`, `isFormulaCell` and `error` (why it could not be read, else `null`). |
| `value` | The value the formula computes now, as the driven column holds it, in a `/query` answer's form; `null` when it has none. |
| `reason` | Why there is no value — a division by zero, an overflow, a value the column cannot hold, a value a check refused (the one the last write met), a broken reference — or `null`. When any reference is not `readable` and there is a reason, it is `"withheld: the formula reads a row you may not read."` instead: the reason can print a value it read. |
| `storedValue` | The value the row stores now, in the same form. |
| `readBy` | The formula cells that read this one. |

**Values are written by their column's type, as a `/query` answer writes them** ([Values in a JSON answer](../http-api.md#data-types)): `value`, `storedValue` and each reference's `value` — a `Decimal(18,2)` is its string at its scale (`"-830.00"`, it was a JSON number), a `Timestamp` ISO text, a `Date` `yyyy-MM-dd`, a NaN `"NaN"` (it answered `500 INTERNAL_ERROR`). The request's `key` takes a value as a `/query` filter does.

**What the caller sees** is what it may read, by the same rule as a `/query` of each table: a row it may not read answers exactly as a key
with no row (`kind: "noRow"`); a reference to a row it may not read keeps its `table`, `key` and `column` with `readable: false`, and its
`value`, `isFormulaCell` and `error` are `null`, and a `reason` is withheld (above); readers it may not read are left out. The cell's own value is shown to whoever may read its row.
`explain` takes no consistency token (`at_least` is not read) and stamps none: `value` is computed now, and `storedValue` may not yet show a
write the caller just made.

**Refusals.** `400 INVALID_REQUEST` when `key` or `column` is missing, the key is not the table's full primary key or holds a value its
column cannot, or `column` is neither an Expression column nor a column one drives; `404 TABLE_NOT_FOUND` / `DATABASE_NOT_FOUND`;
`503 FORMULA_NOT_MAINTAINED` — on a node that serves a replica's rows (**BL-1511, 0.15.0**). Not retried by the SDKs; no
`Retry-After`.

The SDKs: `ExplainAsync` (C#) and `table.explain(key, column)` (TypeScript).

---

### Evaluate a what-if (formula cells)

`POST /api/databases/{db}/formulas/evaluate` answers "what would change if these cells held these
values?" for the [formula](../../guides/formulas.md#what-if-evaluate-without-writing) cells of a database. The request carries one or more
**sets** of **overrides**; each set is a whole draft, evaluated together against the stored values, and the answer says which formula
cells would change and how. **It writes nothing**: no row, no WAL record, no change event, no consistency token or formula watermark
moves, and no formula cell is woken. The route is the database's, not a table's, because an override may name any table.

The caller needs to be authenticated; what it may see is decided by the tables' own security ([below](#evaluate-what-the-caller-sees)).

```json
{
  "sets": [
    { "name": "low",   "overrides": [ { "table": "pnl", "key": { "Field": "Revenue", "Period": 2026 }, "column": "value", "value": 900.00, "basedOn": 1000.00 } ] },
    { "name": "typed", "overrides": [ { "table": "pnl", "key": { "Field": "Profit",  "Period": 2026 }, "column": "value", "value": 500.00 } ] }
  ],
  "explain": false
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `sets` | array | Yes | One or more sets (at most 16). The sets are independent of each other: each is evaluated against the stored values, never against another set. The answer has one entry per set, in this order. |
| `sets[].name` | string | No | Your name for the set, echoed in the answer. |
| `sets[].overrides` | array | Yes — except for a set that names a stored scenario | The set's overrides (at most 1 000), applied **together**. A draft is the whole of what the user changed so far, not the latest edit; nothing is remembered between calls. For a set that names a [stored scenario](#scenarios-set-evaluate-discard-and-keep), only the edit not yet saved: it wins over the scenario's override of the same cell. |
| `sets[].scenarioTable`, `sets[].scenario` | string | Both or neither | The set is a [stored scenario](#scenarios-set-evaluate-discard-and-keep): the overrides **the caller may read** of `scenario` in the scenario table `scenarioTable`, then `overrides`. One without the other is `400 FORMULA_OVERRIDE_INVALID`; so is a table that does not exist, that the caller may not read as a row of, or that is not a scenario table. |
| `…overrides[].table` | string | Yes | The table of the row. |
| `…overrides[].key` | object | Yes | The row's **full** primary key, column → value (typed as a `/query` filter value is). |
| `…overrides[].column` | string | Yes | The column that holds the value instead. |
| `…overrides[].value` | any | Yes | The value the cell holds in this evaluation, exactly as the column holds it — never rounded. **`null` is a value** of a nullable column (of a column that is not nullable it is `400 FORMULA_OVERRIDE_INVALID`, as a write refuses it); a member that is left out is `400 INVALID_REQUEST`. |
| `…overrides[].basedOn` | any | No | The stored value your draft started from. The answer says `stale` when the stored value is no longer this. Left out says nothing; **`null` says the stored value was null**. |
| `explain` | bool | No | Default `false`. `true` gives each changed cell its [explanation](#explain-a-formula-cell) as this evaluation computed it. |

**What an override may target.** Any column a formula may read: an input row's driven column, **a formula row's driven column** ("typing
over" a computed figure — the cell is then not evaluated, and the cells that read it compute from your value), or any other column that
is not an `Expression` column. A call is refused whole, `400 FORMULA_OVERRIDE_INVALID` naming the set and the override, for: an
`Expression` column (a changed formula is a different kind of question, and not answered); a table or column that does not exist, or that
no formula may read (an edge table, an engine-owned table, a materialized query's result over a formula table, a result's maintenance
column); a row that does not exist (a new row is not answered either) **or that the caller may not read**; a key that is not the table's full primary key;
a value the column cannot hold unchanged (too many decimals, out of range, a string with an unpaired surrogate) or `null` for a column that is not
nullable (a write refuses it, so a set and a Keep would too); the same cell twice in one set. A `Decimal` override, `basedOn` or key part is a JSON number, read from its text exactly at any width, or a string of the same grammar (`"1500.00"`), as an answer writes it — so a value or a key read from an answer is sent back as it is (a JSON string was refused).

**Response:** `200`

```json
{
  "sets": [
    {
      "name": "low",
      "position": "02eab762a03fd979a0000000000000000100000000000008af41d4571d125343c1",
      "changed": [
        { "table": "pnl", "key": { "Field": "Profit", "Period": 2026 }, "column": "value",
          "stored": "400.00", "value": "300.00", "reason": null, "withheld": false, "explain": null },
        { "table": "pnl", "key": { "Field": "Tax", "Period": 2026 }, "column": "value",
          "stored": "88.00", "value": "66.00", "reason": null, "withheld": false, "explain": null }
      ],
      "overrides": [
        { "table": "pnl", "key": { "Field": "Revenue", "Period": 2026 }, "column": "value",
          "value": "900.00", "stored": "1000.00", "stale": false, "formulaCell": false }
      ]
    },
    {
      "name": "typed",
      "position": "02eab762a03fd979a0000000000000000100000000000008af41d4571d125343c1",
      "changed": [
        { "table": "pnl", "key": { "Field": "Tax", "Period": 2026 }, "column": "value",
          "stored": "88.00", "value": "110.00", "reason": null, "withheld": false, "explain": null }
      ],
      "overrides": [
        { "table": "pnl", "key": { "Field": "Profit", "Period": 2026 }, "column": "value",
          "value": "500.00", "stored": "400.00", "formulaCell": true }
      ]
    }
  ]
}
```

| Field | Description |
|-------|-------------|
| `name` | The set's name as sent; `null` when none. |
| `position` | A [consistency token](../http-api.md#consistency-tokens-and-freshness) for the position the stored values were read at, **never above what the stored formula values reflect**. Hold it as you would a read's token. |
| `changed[]` | Every formula cell the caller may see whose value, **or reason for having none**, would differ from what is stored: `table`, `key`, `column` (the driven column), `stored`, `value` (`null` when the cell would have none) and `reason`. "Differs" is the formula maintainer's own comparison. Empty when nothing changes. The order is the order the cells were computed; do not rely on it beyond that. A formula cell you typed over is **not** listed here: it is in `overrides[]`. |
| `changed[].reason` | Why `value` is null, in [`explain`](#explain-a-formula-cell)'s words (`"division by zero."`, a value the column cannot hold, a value a check of the table refused), or `null`. A cell that is null only because an operand is null has no reason, as in `explain`. |
| `changed[].withheld` | `true` when the cell's computation reads a row the caller may not read ([below](#evaluate-what-the-caller-sees)): `stored`, `value`, `reason` and `explain` are then `null`. |
| `changed[].explain` | With `"explain": true` and not withheld: `references` (each cell the formula read, with the value **in this evaluation** — an override, a value computed here, or the stored one — and `isFormulaCell`) and `readBy` (the formula cells that read this one, those the caller may read). `null` otherwise. |
| `overrides[]` | One entry per override, in the set's order: the cell, the `value` it held, the `stored` value it replaced, and `formulaCell` (`true` when it typed over a formula cell). |
| `overrides[].fromScenario` | `true` for an override read from the set's stored scenario; absent for one the request carried. A scenario set's stored overrides answer first, in the scenario's order, then the request's. |
| `invalid[]` | A scenario set's stored overrides that name **no cell today** — their table or column was dropped, their row deleted or **a row the caller may not read** (one text for both) — each `table`, `key` (the scenario row's key **text**, as stored: the table may be gone), `column` and `reason`. They were not evaluated; the rest were. Absent when there are none. |
| `overrides[].stale` | Present only when the override gave `basedOn`: `true` when the stored value differs from it — the saved value moved under the draft — and `false` when it is equal. Absent otherwise. A `basedOn` the column cannot hold is `stale: true`, not an error. |

Every value is written by its cell's declared type, as [`explain`](#explain-a-formula-cell) writes it (a decimal was a JSON
number): a `Decimal` is a **string at the column's scale** (`"400.00"`, every digit of a `Decimal(38,4)`), a `Date` its ISO text
(`"2026-12-31"`), a `Timestamp` and a `Guid` their text, a number a number. The scenario routes' answers (set, Keep) write theirs the same way. An override of a `Date` or a `Timestamp` column is its text, as a write takes it.

**The same computation as a write.** An evaluation runs the formula maintainer's own steps — the cells that read an overridden cell, in
dependency order, each computed by the evaluator `explain` uses — up to the point where the maintainer would write. For a set of overrides
of input cells it answers what the maintainer publishes after the same values are written as ordinary writes. A table's **check** on a driven column is judged as the write would judge it: a value the check refuses is `null`
with the refusal as the `reason`; a check that refuses null too leaves the stored value, and the cell is not listed. **Not predicted:** a
unique key or foreign key on a driven column (they depend on other rows' writes: the answer is the computed value, which a real write could
see refused); a **derived** or **server-time** column that a real write would recompute (read as stored: BL-2065); and a formula over the
result of a [materialized query](../../guides/materialized.md) (an override of a row the query reads does not reach it: BL-2067).

**Bounds.** At most **16 sets** a call, **1 000 overrides** a set, and **100 000 formula cells** evaluated a call (the sum of the sets'
closures — the database's cell cap), each refused before anything is evaluated; and a **10 s deadline**, past which the call is stopped and
refused — nothing partial is answered. All are `400 FORMULA_EVALUATE_TOO_LARGE`, naming the bound; there is no configuration key. The
message never counts cells the caller may not see.

**Freshness.** Cells outside the closure are read **as stored**, and a stored formula value can be behind the maintainer. Without a token the
call reads what is stored, as a read does. To evaluate against your own write, send the write's token as an ordinary
[`at_least`](../http-api.md#consistency-tokens-and-freshness): the call waits up to `waitMs` for the formula maintainer to have recomputed **every**
formula table of the database up to the token (the closure is known only after the wait), and answers `409 TOKEN_UNSATISFIED` when it has
not. The response carries `X-Aouda-Token` as a read's does. The SDKs present their last write's token themselves.

**Where it runs.** An evaluation reads this node's own tables, so a node that does not maintain formulas — a replica, a server whose
replication role is not resolved yet, a promoted node until BL-1441 is fixed — refuses it `503 FORMULA_NOT_MAINTAINED`, **before the body
and before any token is judged** (a token on a replica gets this, not `421 FORMULA_TOKEN_REQUIRES_PRIMARY`). Send it to the primary. A
branch computes no formulas (BL-1436): `POST /api/databases/{db}/branches/{name}/formulas/evaluate` exists and, after the access every
branch read asks (`read` on every table, else `403`), answers `404 NOT_FOUND` for a branch that does not exist and `503
FORMULA_NOT_MAINTAINED` for one that does. It never blocks a commit or the formula maintainer.

<a id="evaluate-what-the-caller-sees"></a>
**What the caller sees.** Security is the tables': an evaluation needs `read`, and tells the caller nothing it could not compute by
reading. An override is a **probe** — with a formula `if(x > hidden, 1, 0)`, varying the override of `x` and watching the result
finds `hidden` by bisection, which the stored values alone never show — so:

- **An override on a row the caller may not read is refused exactly as a row that does not exist is**: the same `400 FORMULA_OVERRIDE_INVALID`
  with the same wording, the key apart. An override naming a **table** the caller may not read is the table's policy's `403`
  (`AUTH_POLICY_DENIED`), the same whatever the table holds or whether it exists.
- **A changed cell on a row the caller may not read is left out** of `changed[]`.
- **A cell whose computation reads, directly or through another evaluated cell, a row the caller may not read is `withheld: true`**, with no
  `stored`, `value`, `reason` or `explain` — **whether or not its value would change**. Listing only the changed ones would give the probe its
  answer through the entry's presence. On a table with a check, a cell is withheld too when a cell of its own row computed before it is
  (the check judges the row with that cell's value in it).
- A caller who may read everything sees every value.

What stays visible is the model's **structure**: the size of a closure, hidden cells included, shows through the cells bound and a call's time.
A caller whose statements carry a row condition costs the call one read of each table's keys, not a read per row.

The same evaluation as a caller with a row condition (Retail and Group rows readable, Online's not), the override of Retail's revenue; the
cell that reads Online's revenue is withheld and Online's own cell is left out:

```json
{
  "sets": [ { "name": "draft",
    "position": "0264879f7d6b960a0100000000000000010000000000000b5f2e135621858a4571",
    "changed": [
      { "table": "fin", "key": { "dept": "Group", "line": "Total" }, "column": "amount",
        "stored": null, "value": null, "reason": null, "withheld": true, "explain": null },
      { "table": "fin", "key": { "dept": "Retail", "line": "Double" }, "column": "amount",
        "stored": "2000.00", "value": "3000.00", "reason": null, "withheld": false, "explain": null }
    ],
    "overrides": [ { "table": "fin", "key": { "dept": "Retail", "line": "Revenue" }, "column": "amount",
      "value": "1500.00", "stored": "1000.00", "stale": false, "formulaCell": false } ] } ]
}
```

**Refusals,** in the order they are made: `404 DATABASE_NOT_FOUND`; `503 FORMULA_NOT_MAINTAINED` (above); `400 INVALID_REQUEST` (no `sets`, a
set with no `overrides` list, a null override, an override without `value`; an empty `overrides` list is answered, with nothing changed);
`403 AUTH_POLICY_DENIED` for the first table an override or a set's `scenarioTable` names that the caller may not read; `409 TOKEN_UNSATISFIED` (or the gate's other
token codes); `400 FORMULA_EVALUATE_TOO_LARGE` for more than 16 sets or more than 1 000 overrides in a set — counted before any override is
looked at, so a call past these bounds gets this even when an override is also invalid; `400 FORMULA_OVERRIDE_INVALID`; then
`400 FORMULA_EVALUATE_TOO_LARGE` for the 100 000 cells bound (counted once every override's row is known to exist and be readable) and the
deadline. Nothing is evaluated in any of them. The SDKs: `EvaluateAsync` (C#) and `client.evaluate(…)` (TypeScript).

---

### Scenarios: set, evaluate, discard and keep

A **stored scenario** is a draft the database keeps: the rows of a **scenario table** that carry one scenario's name.
A scenario table is an ordinary table you create with `"scenarios": true` ([below](#the-scenario-table)); the routes here write and read its rows
**as the caller**, and an [evaluation](#evaluate-a-what-if-formula-cells) can name a scenario instead of listing its overrides. The
[guide](../../guides/formulas.md#scenarios-a-draft-the-database-keeps) walks through all of it with one model; every JSON answer below is output
of a real server.

| Method | Path | Needs | Does |
|--------|------|-------|------|
| `PUT` | `/api/databases/{db}/scenarios/{scenarioTable}/{scenario}/overrides` | `write` on the scenario table | Sets overrides, recording each one's `basedOn`. |
| `POST` | `/api/databases/{db}/formulas/evaluate` | `read` | A set may name the scenario ([above](#evaluate-a-what-if-formula-cells)). |
| `DELETE` | `/api/databases/{db}/scenarios/{scenarioTable}/{scenario}` | `delete` on the scenario table | Discards the scenario. |
| `POST` | `/api/databases/{db}/scenarios/{scenarioTable}/{scenario}/keep` | `delete` on the scenario table, and the caller's own writes | Keeps the scenario. **Not atomic.** |

Listing the scenarios of a table, and the overrides of one, is an ordinary [query](databases-and-queries.md#post-apidatabasesdbquery) of the scenario table (`distinct scenario`, or
`where scenario = "plan"`); nothing else is offered. The three routes take the database's write concern as an ordinary write of the scenario
table does, answer `token` (and `writeConcernStatus` when the concern reports one), and are refused `503 FORMULA_NOT_MAINTAINED` — set and
Keep — on a node that does not maintain formulas (a replica, a branch): a stored formula value there is no `basedOn` to rely on.

#### The scenario table

Create it with [`POST /api/databases/{db}/tables`](tables.md#post-apidatabasesdbtables) and `"scenarios": true`; the response, `GET …/tables/{name}` and
`…/schema` show `"scenarios": true` (a [live](#live-scenario-tables) table's shows its object). The attribute is **fixed at create** (rows written before it would never have been validated): a change
that would add it, remove it or break the shape is `400 SCENARIO_TABLE_INVALID`. The shape is exact; other columns (an owner, a note, a
time) may be added:

| Column | Type | |
|---|---|---|
| `scenario` | `String` | primary key 1 — the scenario's name |
| `key` | `String` | primary key 2 — the overridden row's key as the formula index writes it (`s:Revenue` U+001F `i:2026`: each part typed, joined by U+001F, in key order) |
| `table` | `String` | primary key 3 — the overridden cell's table, spelled exactly as the table is |
| `column` | `String` | primary key 4 — the overridden cell's column, spelled exactly |
| `value` | `String` | not null — the override as its column holds it, in its JSON text (`1500.00` is `1500`; a string is its quoted JSON text; a null override is the text `null`) |
| `basedOn` | `String` | nullable — the stored value when the override was set, in the same text; SQL null exactly when `basedOnKnown` is `false` (a recorded stored null is the text `null`) |
| `basedOnKnown` | `Bool` | not null — whether `basedOn` was recorded |

The names are ordinal, the primary key is `Strict` and exactly those four columns in that order, no fixed column is computed or
auto-increment, and the table holds no `Expression` column, is not an edge table and is not engine-owned. Any number of scenario tables may
exist (one per project, private drafts in one and shared cases in another); **no formula may read one**, so a scenario write wakes no formula
cell and counts against no cap. A scenario table may be [partitioned](../../guides/partitioning.md) (by `key`, say): a scenario is read by its name
across partitions — by set, evaluate, Keep, discard and a live table's values — so the routes need no partition filter, and the caller's row
policy decides which rows are its scenario as it does on any table.

**Rows are validated at commit, on every write path** — a raw `POST …/rows`, an upsert, a load, a named mutation, a WebSocket write — with the
routes' own rules: the table and column exist and may be overridden (an `Expression` column may not), the key is the table's full primary key
in its canonical text, the value is canonical text for the column's type (the text `null` only for a nullable column). A row that is not is `400 FORMULA_OVERRIDE_INVALID`. A raw write is
allowed and records what it writes: **an override written without a `basedOn` (`basedOnKnown: false`) is not tracked for staleness**. A target
dropped or changed *later* fails nothing: the override is reported `invalid` ([evaluate](#evaluate-a-what-if-formula-cells), [Keep](#keep-a-scenario)).

**Security is the table's.** A private draft is a row condition on an owner column, a shared "low" or "high" case a grant: the statements are
the [ordinary ones](access.md#access-principals-credentials-and-policy-bl-1464-0160). A scenario is **the rows of it the caller may read**; a row the caller may not read is never reported
(not even as `invalid`: that would tell it exists). Table names are matched ordinally, as everywhere in a security decision. **Two callers'
private drafts that share a scenario name share each cell's row** (the key is `scenario, key, table, column`): the second caller's set of a cell
the first holds is refused `403 AUTH_ROW_DENIED`, which tells it the cell is held by a draft of that name — the ordinary upsert's property. Name
private drafts apart (one per user, or a user's prefix).

#### Live scenario tables

A scenario table created with `"scenarios": { "live": true, "values": "<values table>" }` is **live**: the formula maintainer keeps every
scenario in it **computed**, in the values table. The [guide](../../guides/formulas.md#live-scenarios-the-values-table) walks through it with real output; this
is the contract.

**The declaration.** `scenarios` is `true` (a stored scenario table), or the object `{ "live": true, "values": "<table>" }` — nothing else: `live` is `true`
(`false` with no `values` reads as a stored table), `values` is a table's exact name, and no other member. The create-table response, `GET …/tables/{name}` and
`…/schema` answer the object for a live table and `true` for a stored one. Fixed at create. The **values table must exist** when the live table is created; it
belongs to that one live table and cannot be dropped while it exists.

**The values table's shape is exact**, nothing else in it (only the maintainer writes it), `Strict`, no table check, not itself a scenario table:

| Column | Type | |
|---|---|---|
| `scenario` | `String` | primary key 1 |
| `key` | `String` | primary key 2 — the cell's key text, as in the scenario table's `key` |
| `table` | `String` | primary key 3 |
| `column` | `String` | primary key 4 |
| `value` | `String`, nullable | the cell's value in the scenario, in its JSON text; SQL null when the value is null there |
| `reason` | `String`, nullable | why it is null there (as [`explain`](#explain-a-formula-cell) says it); SQL null otherwise |

A rule broken is `400 SCENARIO_TABLE_INVALID`, naming it (a missing values table, a column outside the shape, a mistyped or mis-keyed one). The key columns are the scenario
table's, in its order, so a row of each names a cell alike. No formula may read a values table (`400 FORMULA_REFERENCE_INVALID`).

**What it holds.** For each live scenario, **only the cells whose value under the scenario's overrides differs from the stored value** — the `changed` cells of an
[evaluation](#evaluate-a-scenario) of the same scenario, by the same computation, as the database (an evaluation answers a caller their own rows of the scenario, and
`withheld` for a cell that reads a row they may not read; the values table does neither). A cell back at its stored value has no row. A cell whose value is null in the
scenario has `value` null and its `reason`. A stored override that names no cell today is left out, as in an evaluation.

**When it is computed.** After the write that changed it, by the maintainer — never on the commit path: a commit does not wait for it. A scenario is recomputed when its override
rows change (set, Keep, discard, a raw write or a load), when a commit changes a cell its closure reads, when a formula is added, edited or removed, and at every start; a
bulk load, restore or truncate of the live table recomputes every scenario its rows bring. It is **eventual**, as a formula's value is: a read that carries the write's `token`
(`X-Aouda-Token`) waits for it (`409 TOKEN_UNSATISFIED` when `waitMs` runs out); a replica serves the replicated rows and refuses the token `421 FORMULA_TOKEN_REQUIRES_PRIMARY`;
a read without a token may be a step behind. The values table's token cover is its own live table's, not another's. A change event of a values table carries the position its values reflect.

**Who writes it.** Only the maintainer. Every other write — insert, upsert, update, merge, delete, truncate, delete-before, bulk load — is `409 FORMULA_VALUE_WRITE_REFUSED`, nothing written.
Reading and subscribing are the ordinary [query](databases-and-queries.md#post-apidatabasesdbquery) and [`subscribe`](websocket.md#subscribe) calls under the values table's policy: **whoever may read it sees
every scenario's computed figures**, whether or not they may read the rows the figures came from.

**The override writer's rule.** A write of a live table's rows (every path the scenario table's row check covers: the route, a raw write, an upsert, a merge, a load — not a restore load, the
server operator's) is refused **`403 FORMULA_REFERENCE_NOT_READABLE`** when the writer may not read a row the override's closure reads — its own row, each closure cell's row and each row a closure cell
references. The message names the override, **never the hidden row**. A write by the server with no caller is refused. It is held at the write: a grant or formula changed later does not re-check a stored override.

**The cap.** A database keeps at most **16 live scenarios** (counted per live scenario table: a name in two live tables is two; a limit, not a setting). A write that would open another is
`409 SCENARIO_LIVE_LIMIT`, nothing written; a scenario that already exists is never a new one, and a discard makes room once the maintainer has computed it (a read of the values table with the discard's token waits for that). The cost is linear in the live scenarios a commit reaches (about 35 ms a
scenario per commit at a 1 000-cell closure, 100–155 ms at 5 000 — a measurement on 8 vCPUs, not a promise); the commit itself never waits.

**Dump and load.** `aouda dump` does not write a values table's rows (`DUMP_SCENARIO_VALUES_NOT_DUMPED`); `aouda load` creates it empty and the maintainer computes it after the load.

#### Set overrides

`PUT /api/databases/{db}/scenarios/{scenarioTable}/{scenario}/overrides`

```json
{ "overrides": [
  { "table": "pnl",   "key": { "Field": "Revenue", "Period": 2026 }, "column": "value", "value": 1500.00 },
  { "table": "pnl",   "key": { "Field": "Profit",  "Period": 2026 }, "column": "value", "value": 700.00 },
  { "table": "capex", "key": { "Item": "Pump" },                      "column": "value", "value": 130000.00 } ] }
```

Each override is `{ table, key, column, value }` with the [evaluate rules](#evaluate-a-what-if-formula-cells) for what it may target and what
value it may hold. **There is no `basedOn` in the request**: the route reads each cell's stored value **as the caller** and stores it as the
override's `basedOn` with `basedOnKnown: true`; one given is `400 INVALID_REQUEST`. **Setting a cell again re-bases it**, and replaces its row
whole (a note column goes back to its default; an owner column is stamped again). `value` is required; `null` is a value.

**Response:** `200`

```json
{ "overrides": [
    { "table": "pnl",   "key": { "Field": "Revenue", "Period": 2026 }, "column": "value", "value": "1500.00", "basedOn": "1000.00", "formulaCell": false },
    { "table": "pnl",   "key": { "Field": "Profit",  "Period": 2026 }, "column": "value", "value": "700.00",  "basedOn": "400.00",  "formulaCell": true },
    { "table": "capex", "key": { "Item": "Pump" },                      "column": "value", "value": "130000.00", "basedOn": "120000.00", "formulaCell": false } ],
  "token": "02eab762…0e44" }
```

One entry per override, in the request's order: `value` as the column holds it, `basedOn` the stored value read (**`null` is a stored null**), and
`formulaCell` — `true` when it types over a formula cell. **One call is one write:** when any override is refused, nothing is written. The
request holds at most **1 000 overrides**, and a scenario whose overrides (the caller's rows of it — every row counts, one that names no cell
today too) pass that bound is refused wherever it is used, evaluate as Keep. Refusals: `400 INVALID_REQUEST` (no `overrides`, a null override, no `value`, a `basedOn`); `403` — the policy's, for a table an override
names that the caller may not read or for a scenario table the caller may not write — `AUTH_POLICY_DENIED`, answered alike whatever the table
holds; `404 TABLE_NOT_FOUND` for a scenario table that does not exist; `400 SCENARIO_TABLE_INVALID` for a table that is not a scenario table
(`"Table 'pnl' is not a scenario table (ADR 0079 D-9)."`); `400 FORMULA_OVERRIDE_INVALID` naming the override (a row that is missing **or that the
caller may not read** — alike —, an `Expression` column, a partial key, a value the column cannot hold, a cell twice) with `"remedy": "Nothing
was written. Fix or drop the override and set the overrides again."`; `400 FORMULA_EVALUATE_TOO_LARGE`; `403 AUTH_ROW_DENIED` for a cell another
caller's draft of the same name holds; `503 FORMULA_NOT_MAINTAINED`.

#### Evaluate a scenario

A set of [`POST …/formulas/evaluate`](#evaluate-a-what-if-formula-cells) names the scenario:

```json
{ "sets": [
  { "name": "low",  "scenarioTable": "drafts", "scenario": "low" },
  { "name": "plan", "scenarioTable": "drafts", "scenario": "plan",
    "overrides": [ { "table": "pnl", "key": { "Field": "Cost", "Period": 2026 }, "column": "value", "value": 640.00 } ] } ] }
```

The answer is a step-1 answer: `changed[]`, `overrides[]` — the scenario's overrides first, each with **`fromScenario: true`**, then the
request's — and the staleness of each stored override **from the `basedOn` recorded when it was set**, including a recorded stored null
(`stale: true` when the stored value is now another). A stored override that names no cell today is not an error:

```json
{ "name": "low", "position": "02eab762…", "changed": [ … ],
  "overrides": [ { "table": "pnl", "key": { "Field": "Revenue", "Period": 2026 }, "column": "value",
                   "value": "900.00", "stored": "1000.00", "stale": false, "formulaCell": false, "fromScenario": true } ],
  "invalid": [ { "table": "capex", "key": "s:Crane", "column": "value",
                 "reason": "no row of 'capex' has the key (Crane): an override names a cell that exists (a new row is a structural what-if)." } ] }
```

A request override, in contrast, still refuses the call. Everything else — the answer's `withheld` and left-out cells, the bounds (the merged
overrides count against the 1 000), the token, the replica and branch refusals — is [the evaluation's](#evaluate-a-what-if-formula-cells). **It
writes nothing**, the scenario's rows included.

#### Discard a scenario

`DELETE /api/databases/{db}/scenarios/{scenarioTable}/{scenario}` — no body. Deletes the scenario's rows **the caller's `delete` statements
admit** and no other scenario's, and answers `{ "rowsDeleted": 2, "token": "…" }`. Discarding a scenario that has no rows (or none the caller may
delete) is `200` with `rowsDeleted: 0`. A table that is **not a scenario table** is `400 SCENARIO_TABLE_INVALID` whatever the caller's `delete`
statements admit — it is refused before they are asked.

#### Keep a scenario

`POST /api/databases/{db}/scenarios/{scenarioTable}/{scenario}/keep` — no body (an empty object is read as none). Applies the caller's overrides
of the scenario as **ordinary writes, as the caller**, one conditional write per override:

- **an input cell:** `set <column> = value where <key> and <column> = basedOn` (`is null` for a recorded stored null);
- **a formula row's driven column** (typing over a formula): the same write that also **sets the row's `Expression` column to null in the same
  row write**, conditional on the formula text Keep read — the row becomes an input, as typing over a formula does in a spreadsheet, and the
  answer says so (`formulaRemoved: true`);
- **an override with no recorded `basedOn`:** written unconditionally, and the answer says so (`unconditional: true`).

> **Keep is not atomic.** There is no transaction. Each override is its own write and its own commit, answered on its own; a reader may see
> figures computed from a partly kept scenario (the formula maintainer often folds writes that land together into one pass, but that is not a
> guarantee); and a Keep that fails midway leaves the overrides it kept kept. **Keep again continues**: an override whose cell already holds its
> value is `kept` with no write, and overrides are literal values, so nothing is ever written twice. Read the answer: a `200` does not say that
> everything was kept.

**Response:** `200`

```json
{ "overrides": [
    { "table": "capex", "key": { "Item": "Pump" }, "column": "value", "value": "130000.00", "outcome": "stale",
      "basedOn": "120000.00", "stored": "125000.00", "written": false,
      "reason": "the stored value of 'capex.value' moved since the override was set; nothing was written and the override stays in the scenario. Set it again to re-base it, or delete it." },
    { "table": "pnl", "key": { "Field": "Profit", "Period": 2026 }, "column": "value", "value": "700.00", "outcome": "kept",
      "basedOn": "400.00", "stored": "400.00", "written": true, "formulaRemoved": true },
    { "table": "pnl", "key": { "Field": "Revenue", "Period": 2026 }, "column": "value", "value": "1500.00", "outcome": "kept",
      "basedOn": "1000.00", "stored": "1000.00", "written": true } ],
  "invalid": [],
  "token": "02eab762…9e" }
```

Every override of the scenario the caller may read is in **exactly one** of the two lists, in the scenario's order (table, key, column):

| Outcome | Meaning |
|---|---|
| `kept` | The cell holds the value and the override has left the scenario. `written: true` when this Keep wrote it; `written: false` when the cell already held it (another writer, or a Keep that was cut off after its write, continued). On a driven column "already holding it" also needs no formula on the row. |
| `stale` | The condition matched nothing because the stored value moved since the override was set (`basedOn` ≠ `stored`): **nothing is written and the override stays in the scenario**, to be set again (which re-bases it) or discarded. A formula written or removed on the row meanwhile makes it stale too. |
| `refused` | The write was refused — `code` is the write's own error (`AUTH_ROW_DENIED` for a row the caller's `write` statements do not admit, or a scenario row its `delete` statements do not admit — **checked before the write**, so Keep writes nothing it could not then take out of the scenario —, a check, a transform, a formula refusal) and `reason` says why. Nothing is written and the override stays. |
| (`invalid[]`) | The override names no cell today — its table or column was dropped, its row deleted, or it is a row the caller may not read (answered alike, the missing row's text): `table`, `key` (the scenario row's key text), `column`, `reason`. Not written, left in the scenario. |

Fields of an `overrides[]` entry: `table`, `key`, `column`, `value` (the override), `outcome`, `basedOn` (the recorded value the write was
conditional on; `null` for a recorded stored null **or** for none — `unconditional: true` tells them apart), `stored` (the value Keep found when it came to the cell: for `stale`,
the value that moved under the override), `written`, and — only when they say something — `formulaRemoved`, `unconditional`, `code`, `reason`.

**The order.** Keep writes the overrides of formula cells first, each before the cells it reads, and the input cells after, so its own writes do
not move a cell it still has to keep (the maintainer recomputes between Keep's commits): `stale` means *another* writer moved the cell. The
answer keeps the scenario's order. **Authority is the writes' own**: `delete` on the scenario table (the route's), the policy's `read` on it
first (`403` as `/query`), and on each target the caller's `write` statements — the rows the update may match and the check of the new image —
exactly as `PATCH …/rows` takes them; Keep reads a target as the caller, and a row the caller may not read is `invalid`. Keep takes **only the
caller's rows** of the scenario and refuses with `400 FORMULA_EVALUATE_TOO_LARGE` — before any write — a scenario of more than 1 000 of them.

**While Keep runs.** A target dropped, or its `Expression` column dropped, between Keep's read and its write is answered, never an exception:
an override on a dropped table is `invalid`, a write refused on a table whose columns changed meanwhile is `stale` (Keep again decides on the
table as it is). A **scenario table dropped during Keep** stops it: the override whose write landed is `kept`, each one after it is `invalid`
(`scenario table 'drafts' does not exist.`) and nothing more is written. A failure that ends the call **after some writes landed** (a
capacity refusal on a later override, a write conflict) is `500 WRITE_APPLIED_RESPONSE_FAILED` — no list, no `Retry-After`, and a `remedy`
that says *Keep again*: the kept overrides are the ones gone from the scenario, and **Keep again is the remedy**. Neither SDK re-sends it. A failure **before the
first write** — a target's update, or the removal of the row of an override its target already holds — is the ordinary refusal (`503 MEMORY_BUDGET_EXCEEDED` with
`Retry-After`, nothing applied), which the SDKs re-send. The SDKs never re-send a scenario
write after an outcome that proves nothing.

**Response codes.** `400 SCENARIO_TABLE_INVALID` (not a scenario table), `404 TABLE_NOT_FOUND` (no such table), `403` (the policy's, for the
scenario table; or the caller's `delete`), `400 FORMULA_EVALUATE_TOO_LARGE`, `503 FORMULA_NOT_MAINTAINED`, and `500 WRITE_APPLIED_RESPONSE_FAILED` after some writes landed (above). The answer's `token` is the last commit
Keep made (the log's position when it wrote nothing).

The SDKs: `client.Scenario(table, name)` with `SetAsync`, `EvaluateAsync`, `DiscardAsync`, `KeepAsync` (C#) and `client.scenario(table, name)`
with `set`, `evaluate`, `discard`, `keep` (TypeScript).

---
