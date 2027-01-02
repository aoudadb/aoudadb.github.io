---
title: "Schema Management"
nav_order: 3
parent: "Guides"
---

# Schema Management Guide

This guide explains how to add declarative schema management to your project and how to move from inference-based schema to a file-based workflow.

---

## NuGet package: Aouda.Schema.Contract

When writing C# code that works with schema types (`SchemaDocument`, `ApplyOptions`, `SchemaDiffResult`, etc.), install `Aouda.Schema.Contract`:

```bash
dotnet add package Aouda.Schema.Contract
```

This is a thin facade package that exposes only the schema model types and result types — not the full server engine. If you already have `Aouda.Client` installed, you do not need `Aouda.Schema.Contract` separately; `Aouda.Client` depends on it and re-exports its types through `ISchemaOperations`. For a full type reference, see the [Schema Lifecycle guide](schema.md).

---

## Quick Start: Add Schema Management in 5 Minutes

You can get schema management working with a single JSON file and one of two CLIs: **.NET** (`dotnet aouda`) or **TypeScript** (`npx @aouda/client`).

### 1. Create a schema file

In your project root, create `aouda.schema.json`:

```json
{
  "$schema": "https://aoudadb.github.io/schemas/aouda-schema.v1.json",
  "database": "myapp",
  "tables": {
    "users": {
      "columns": {
        "id": { "type": "Int64", "primaryKey": 1, "autoIncrement": true },
        "name": { "type": "String" },
        "created_at": { "type": "Timestamp" }
      }
    }
  },
  "settings": {
    "durability": { "replicationFactor": 1 }
  }
}
```

(**Lead S26, 0.6.0**) `settings.durability` carries only `replicationFactor`. A database's durability level (`strict`, `os`,
`unlogged` or `memory`) is set where the database is created, not in the schema; a table may name its own with
`"durability": { "level": "unlogged" }` (`strict`, `unlogged` or `memory`; `strict` is allowed in a database at `os`). A change between `unlogged` and a WAL level waits for the table's writes to settle, flushes it, then applies — refused as a retryable conflict, nothing changed, if it cannot. The retired `walEnabled` is a validation error. See
[Write Path Durability](write-durability.md#durability-levels-lead-s26-060).

Set `database` to the database name your Aouda server uses. Your IDE can validate and autocomplete if `$schema` points to the JSON Schema (see [ADR 0019](https://github.com/aoudadb/aouda/blob/main/docs/decisions/0019-declarative-schema-management.md)).

### 2. Choose your CLI

#### Option A: .NET (C# / F# / VB projects)

Install the Aouda CLI as a global or local tool:

```bash
dotnet tool install Aouda.Cli -g
```

From your repo root (where `aouda.schema.json` lives):

```bash
# Preview what would change (no writes)
dotnet aouda schema diff --server http://localhost:5433 --database myapp

# Apply schema to the server
dotnet aouda schema apply --server http://localhost:5433 --database myapp
```

If you omit `--server` and `--database`, the CLI uses `AOUDA_SERVER` and `AOUDA_DATABASE` environment variables.

**Against an auth-enabled database, pass a token** (**BL-464, 0.1.37**). Every `schema`
subcommand — `diff`, `apply`, `export`, `validate`, `history`, `seed` — takes `--token` / `-t`, and
falls back to the `AOUDA_TOKEN` environment variable when the flag is omitted, the same way
`--server` falls back to `AOUDA_SERVER`:

```bash
export AOUDA_SERVER=http://localhost:5433
export AOUDA_DATABASE=myapp
export AOUDA_TOKEN="$(cat operator.key)"   # a key (aouda_...) or a session token of a principal with manage on myapp

dotnet aouda schema diff                # no flags needed
dotnet aouda schema apply --token "$OPERATOR_KEY"   # or pass it explicitly
```

Without one, these commands exit `2` with `AUTH_CREDENTIAL_MISSING`.

#### Option B: TypeScript / JavaScript / Node

No install required; use npx:

```bash
npx @aouda/client schema diff --server http://localhost:5433 --database myapp
npx @aouda/client schema apply --server http://localhost:5433 --database myapp
```

Config and env vars (e.g. `AOUDA_SERVER`, `AOUDA_DATABASE`) work the same way as in the .NET CLI.

### 3. Verify

- **Diff**: Shows a human-readable plan (add table, add column, a changed named query or mutation, etc.). Use it on every PR to review schema changes; who may run a name is in `aouda.json`, reviewed with [`aouda plan`](plan.md). Named queries live under `namedQueries` in the same file ([Named queries](named-queries.md)); optional `freshness` on the named query is keyed by name ([Freshness](freshness.md)). Omitting a name deletes the definition (there is no `dropNamedQueries`). Materialized queries live under [`materializedQueries`](#materialized-queries-in-the-schema-file).
- **Apply**: Sends the desired schema to the server; the server computes and applies the necessary DDL. Destructive changes (drop table/column) are **refused by default**; use `--allow-destructive` only when intentional.
- **Check**: Use `aouda plan` in CI before anything is running — it validates a *declared* schema file with no server (exit 0 valid, 1 invalid; **BL-1463, 0.14.0**; it replaced `aouda schema check`, **BL-1419, 0.12.0**). See [Plan a declaration](plan.md). A schema file that is not declared is checked against a server with `schema diff`.
- **Validate**: Use `schema validate` in CI — it needs a running server and exits 0 if the server matches the file, 2 if there is drift (1 if it could not check).

### Diff warnings vs applyable column changes

**Column evolution (P36):** changing a column's `type`, `nullable`, `primaryKey`, `references`, `default`, `description`, rename, or reorder is now an applyable **change** (not a warning). Safe type widening (e.g. `Int32` → `Int64`) is an instant metadata flip with read-time coercion; lossy conversions validate all values first, then flip and rewrite column files in the background (`GET …/jobs`).

**A rename takes the table's definitions with it.** Renaming a **column** rewrites, in the same catalog change as the new name, every definition of the table that names it — derived expressions, checks, insert transforms (`tee` / `route` conditions), an edge table's source and destination columns, a memory filter — and other tables' `references` to it. Renaming a **table** rewrites other tables' (and its own) `references` to it and every `tee` / `route` transform whose `to` is it. A crash recovery, a point-in-time restore across the rename and a replica end with the same definitions: the rewrite is a function of the catalog and the rename, not of anything logged beside it. A definition stored **outside** the catalog is not rewritten, so a rename is **refused** while one names the column or the table — `409 COLUMN_RENAME_REFERENCED` / `409 TABLE_RENAME_REFERENCED`, naming each definition, nothing changed: a materialized query (or, for a table, its result), a named query or named mutation, an access-policy statement. In a declared schema the refused rename is that change's `Failed` entry, a dry run included, so `apply` refuses the document before applying anything; drop or redefine each definition, rename, then create them again by the new name. See [the HTTP reference](../reference/http-api.md#patch-apidatabasesdbtablesnamecolumnscolumnname). Writes to the table in flight finish before a column rename takes its gate and new ones wait for it; a rename refuses, changing nothing, if a write stays open for 5 s.

**Still warnings only:** changing table `clusterColumns`, which requires dropping and re-creating the table (or a future migration phase), and (**Freeze-1, next train**) a vector column's `vector` declaration: add a new column instead. (The `Vector` / `MdVector` type changes this named are gone with those types.)

**Refused, not warned past** (**BL-1199, 0.9.0**): a table's partition key is fixed when the table is created. A document that
changes a table's `partitionKey` or a column's `partitionFunction`, or drops, renames or adds a partition-key column, is refused
whole — `schema apply` (and `--dry-run`) fails with `400 PARTITION_KEY_FIXED` naming every reason, and nothing in the document is
applied. `schema diff` still shows the change as a `partitionKey` / `partitionFunction` warning. Until this release the apply ran the
column changes such a document implied (the key column was dropped, renamed or added) and printed the warning beside the result. To
change a key, drop and re-create the table.

Always inspect warnings before applying — a warning means the diff cannot close that gap automatically:

```bash
# View warnings in human-readable diff output
dotnet aouda schema diff --server http://localhost:5433 --database myapp

# View warnings in JSON format (top-level "warnings" array)
dotnet aouda schema diff --server http://localhost:5433 --database myapp --json
```

See the [Schema Lifecycle guide](schema.md) §2.6 / §2.11 for the full capability and change-type matrices.

That’s it. Your schema is now in code, and you can run diff/apply in CI/CD. See [Schema CI/CD Guide](schema-cicd.md) for GitHub Actions and automation.

---

## Materialized queries in the schema file

Materialized queries are declared under a top-level `materializedQueries` map, keyed by name. The name **is** the identity, and it is also the result table you query.
An entry is a query **spec** plus its settings: the spec says what is kept, and the server derives the kind of result from the spec's shape.

```json
{
  "$schema": "https://aoudadb.github.io/schemas/aouda-schema.v1.json",
  "database": "trading",
  "tables": { },
  "materializedQueries": {
    "latest_quote": {
      "spec": {
        "from": { "table": "EquityQuote" },
        "group": {
          "by": [{ "expr": { "type": "colRef", "col": "ticker" } }],
          "pick": { "orderBy": [{ "expr": { "type": "colRef", "col": "ts" }, "descending": true }], "n": 1 }
        },
        "select": [
          { "expr": { "type": "colRef", "col": "ticker" } },
          { "expr": { "type": "colRef", "col": "price" } },
          { "expr": { "type": "colRef", "col": "ts" } }
        ]
      }
    },
    "ohlc_1m": {
      "spec": {
        "from": { "table": "EquityQuote" },
        "group": {
          "by": [
            { "expr": { "type": "colRef", "col": "ticker" } },
            { "expr": { "type": "call", "fn": "dateTrunc", "args": [{ "type": "literal", "value": "minute" }, { "type": "colRef", "col": "ts" }] }, "as": "bucket" }
          ],
          "aggregates": [
            { "fn": "first", "arg": { "type": "colRef", "col": "price" }, "as": "open",  "orderBy": [{ "expr": { "type": "colRef", "col": "ts" } }] },
            { "fn": "max",   "arg": { "type": "colRef", "col": "price" }, "as": "high" },
            { "fn": "min",   "arg": { "type": "colRef", "col": "price" }, "as": "low" },
            { "fn": "last",  "arg": { "type": "colRef", "col": "price" }, "as": "close", "orderBy": [{ "expr": { "type": "colRef", "col": "ts" } }] },
            { "fn": "count", "as": "ticks" }
          ]
        }
      },
      "updateMode": "async"
    }
  }
}
```

A declared spec names no `database` (the declaring one) and carries no `params` or `after`. The entry's other members are `updateMode` (`async` | `sync`), `storage`, `maxCoalesceMs`, `window` and `currency`.
The old members (`type`, `sourceTable`, `groupBy`, `orderBy`, `descending`, `select` as names, `aggregates`, `predicate`, `computed`, `n`) are refused `QUERY_FORM_RETIRED`, naming the member and its replacement;
a spec the maintainer cannot keep is refused `QUERY_SHAPE_NOT_MAINTAINABLE` at its member under `/spec`.

Five shapes of spec are kept; the server derives which from the spec:

| The spec has | The result is | Use for |
|---|---|---|
| a `where` and a `select` of columns, no `group` | a filter | A maintained subset of a table |
| `group.by` and `group.aggregates` (`count`, `sum`, `min`, `max`, `avg`, `first`, `last`) | an aggregate | Rollups — OHLC candles, per-tenant counts |
| `group.by` and `pick` of one row, in **descending** order of one column | latest per key | Current-value tables — latest quote per ticker |
| `group.by` and `pick` of one row, in **ascending** order of one column | first per key | One row per group: the **minimum** of the order column, not the first row that arrived |
| `pick` of `n` > 1 rows (`group.by` optional) | top `n` per group | At most **N rows per group** (or the global top N when `group.by` is omitted). Result PK is the source PK |

A `group.by` term is a column, or `dateTrunc` of a column to `minute`, `hour`, `day`, `week`, `month` or `year` with an `as` name (the time bucketing); `first` / `last` take an `orderBy` of one column. A maintained
spec has one source, no `having`, `distinct`, `orderBy`, `limit`, `offset`, `after` or `params`, and no `now()`; the generated list of what each kind accepts is in
[the query reference](../reference/http-api.md#post-apidatabasesdbquery). All five accept `updateMode` (`async` | `sync`), **`maxCoalesceMs`** (the freshness knob, 0–60000 ms, default 0: how long an `async` query's batches may coalesce before one apply — **ColumnarMerge S10, 0.2.0**; changing it replaces the query) and `storage.storageTemperature`. A browser reads a result table through a named query it may `execute`; nothing is set on the MQ entry.

**`window`** (**Horizon, 0.5.0**) — `"window": { "keep": "7d" }` (plus `"column"` where it must be named) on an aggregate with a `dateTrunc` bucket of `minute`, `hour`, `day` or `week`, or on a top-`n` grouped by a time column (a windowed `pick` of one is a top-1 per group): the result keeps only its groups at or after the horizon (the server's clock minus `keep`), and a read of anything older is computed from the source, so the answer does not change. Every other declaration is refused at apply with its reason — the full list is in [Materialized queries — what is refused](materialized.md#window-refusals). `schema export` writes it, and changing it replaces the query.

**`currency`** (**Lead S27b, 0.6.0**) — `"currency": "rebuild"` on any materialized query: never maintained incrementally; a change to its source leaves it behind (not routed to) until it is rebuilt, once the source is quiet, after a load, or on `:refresh`. Omitted is `"current"` (maintained off each commit). Not with `"updateMode": "sync"` or `maxCoalesceMs`. Part of the query's body, so changing it replaces the query. See [Materialized queries](materialized.md#27-core-concepts-and-mental-model).

**Public columns are the spec's output names** (the group keys, then each aggregate's `as`; a filter's `select`), on every read path — `POST /query` over the result table, named query, subscribe. Physical state columns (`_count`, `_max_bid`, `_first_open_val`, …) are not selectable. A named query over `ohlc_1m` selects `high` / `open`, not `_max_price`.

A first-per-key result is the minimum of its order column (the same maintainer as latest per key, ascending). It is **not** chronological first-arrival. A top-`n` result keeps a working set of every observed source row in process memory so ranks can demote without a refresh; point it at a compact per-key table (a latest-per-key or aggregate result), not a million-row fact table. Result-table commits on that source MQ feed the Top-N maintainer incrementally. Query / subscribe the result table by name — the planner does not auto-route Top-N. The source table must have a primary key. Changing `n` or the order is a Replace (drop+create).

### The map is desired state — and omitting it is not the same as emptying it

This is the one behaviour to get right before you add the map to an existing project:

| In the file | Effect on apply |
|---|---|
| `materializedQueries` **omitted** (or null) | Live MQs are left **unmanaged** — nothing is created, changed, or dropped |
| `"materializedQueries": { … }` | Desired state. Anything live and not listed is **dropped** |
| `"materializedQueries": {}` | **Drops every MQ** in the database |

So the safe first step on an existing database is `schema export`, which now writes live MQs into the map (an empty catalog exports as `{}`), rather than hand-adding a partial map and discovering the rest were dropped.

**Changing a definition is a replace, and a replace is drop + create.** It therefore requires `--allow-destructive`, and the result table is rebuilt from the source rather than migrated. Renaming an MQ is a drop and a create for the same reason — the name is the identity.

The admin HTTP create endpoint still exists and takes the same spec (`POST …/materialized-queries` with `{name, spec, window?, currency?}`; `spec` carries a `database`); the schema file is now the recommended path because it puts MQ definitions under the same review, diff, and CI gate as everything else.

---

## Let the server apply it at start

*(**BL-1388, 0.11.0**)*

If you declare your databases in the declaration file (`aouda.json`, **BL-1463, 0.16.0**; before, in the `Aouda:Databases` settings, which are refused now: [Declare a server in one file](declaration.md)), the server can apply each database's schema file itself, so a wipe of the data directory followed by a plain start gives you the databases, their auth links, their keys **and** their tables, with no per-database script. It is **opt-in**: a database without a `schema` is not touched, and the server never looks for a file on its own.

```json
{
  "version": 1,
  "databases": {
    "derive_auth": { "kind": "auth" },
    "ledger": {
      "kind": "data",
      "authDatabase": "derive_auth",
      "schema": "schemas/ledger.json"
    }
  }
}
```

in `/etc/aouda/aouda.json`, started with `Aouda__Declaration=/etc/aouda/aouda.json` and `AOUDA_ENVIRONMENT=prod`. A relative `schema` path is relative to the directory of `aouda.json` (**BL-1463, 0.16.0**; before, to the working directory), so the example reads `/etc/aouda/schemas/ledger.json`.

What happens, in this order: **every `schema` file is read and validated before anything opens** (**BL-1463, 0.14.0**: before a declared database is created, together with every other check of the declaration), the declared databases and their links are reconciled, `_serverauth` and its declared operators start, **then each `schema` file is applied**, and only then is the server ready. The apply runs inside the server with its own privileges, so no key is needed, and it goes through the same code as `POST .../schema/apply`.

| You want to know | Answer |
|---|---|
| Is it safe to restart? | Yes. A file already in effect gives an empty diff: nothing is written, no history entry. A changed file applies only the difference. |
| What if the file is wrong? | The start **fails**, naming the database and the file: missing, not JSON, an invalid schema (an unknown or wrong-case member included, **BL-1460, 0.14.0**), an overlay that adds a table. A change that cannot be applied fails the start too. (**BL-1463, 0.14.0**) Every bad file is reported at once, each with its code and a JSON pointer into the file (`SCHEMA_INVALID`, `SCHEMA_UNKNOWN_MEMBER`, `SCHEMA_OVERLAY_INVALID`, `SCHEMA_CHANGE_REFUSED`, ...; see [Declaration Finding Codes](../reference/plan-codes.md)); a file or an overlay that cannot be read (`SCHEMA_FILE_UNREADABLE`, `OVERLAY_UNREADABLE`) exits with status 1, so a supervisor retries it once the volume is mounted, and an invalid one exits 78. |
| What about a drop? | Destructive changes (drop table, drop column) are **refused** unless the declaration says `"schemaAllowDestructive": true`. A refusal does not stop the start: it is logged as a warning and the catalog keeps the table. (**Freeze-1, next train**) A drop of a column that an access-policy statement reads is applied, when the declaration has an access section, once more after that section has converged, so a file that drops the column and an access section that, in the same change, edits or removes the statement converge in one start; a statement the declaration does not manage, or one it leaves reading the column, still refuses the start (`SCHEMA_CHANGE_REFUSED`, naming the statement; [see the drop](../reference/http-api.md)). |
| Which tables can I still change over HTTP? | None that the file created: a table schema apply creates refuses HTTP DDL in every inference mode, whether the CLI, the API or the start-time apply created it. |
| Where is the history? | `GET /api/databases/{db}/schema/history`, with the source `DeclaredApply`. |
| Do the CLI and the API still work? | Yes, unchanged. The catalog is the runtime truth; the next start applies the file again, and does not remove what you added through the API unless the file omits it **and** `schemaAllowDestructive` is set. |

The process setting `Aouda:Environment` (`--env`, `AOUDA_ENVIRONMENT`; **BL-1463, 0.16.0**, one per server; it replaces the per-database `SchemaEnvironment`) is the CLI's `--env`: the overlay next to the file is merged over it when it exists. The overlay is named after the
file: `<file without .json>.<env>.json`, so `aouda.schema.json` → `aouda.schema.prod.json` and `rates.aouda.schema.json` →
`rates.aouda.schema.prod.json` (**BL-1460, 0.14.0**; before, every file in one directory shared `aouda.schema.<env>.json`). An
overlay that is there but cannot be read, or is empty, fails the start naming the file (**BL-1460, 0.14.0**; it was skipped). An overlay can override settings and per-table policy and durability, and cannot add or remove tables. `schema` is refused on a `"kind": "auth"` database, and `schemaAllowDestructive` without `schema` is refused at start.

Custom roles can be declared the same way on a `"kind": "auth"` database (`roles`, see [Server and Multi-Database](server-multi-database.md#per-database-settings-databases-in-aoudajson)) and are applied right after the schema (**BL-1392, 0.11.0**). Seed files are not applied at start.

---

## Moving from Inference to Declarative Schema

Aouda can create tables automatically when you insert data (**inference mode**). For production and team workflows, we recommend moving to **declarative schema**: a single `aouda.schema.json` in git, applied via CLI or CI.

### What changes when you switch?

| Aspect | Inference (before) | Declarative (after) |
|--------|-------------------|----------------------|
| **Source of truth** | Server infers from first inserts | `aouda.schema.json` in your repo |
| **New tables** | Created on first insert | Created by `schema apply` (or DDL) |
| **Schema changes** | Add column by inserting with new column | Edit JSON, run `schema apply` |
| **Review** | No built-in review | PR = diff of schema file; CI can post plan as comment |
| **Environments** | Same or manual | One file + overlays (e.g. `aouda.schema.prod.json`) |

### Step 1: Export current schema (optional)

If you already have tables created by inference or by hand, export the server’s current schema into a file:

**.NET:**

```bash
dotnet aouda schema export --server http://localhost:5433 --database myapp --output aouda.schema.json
```

**TypeScript:**

```bash
npx @aouda/client schema export --server http://localhost:5433 --database myapp --output aouda.schema.json
```

Then add `"$schema": "https://aoudadb.github.io/schemas/aouda-schema.v1.json"` at the top and set `database` to your database name. Commit this file; it becomes your desired state.

### Step 2: Choose `InferenceMode`, and keep the file's tables `declarative`

`InferenceMode` decides one thing: what an insert into a missing table does. See [Schema evolution](schema.md#schema-evolution)
and [ADR 0019](https://github.com/aoudadb/aouda/blob/main/docs/decisions/0019-declarative-schema-management.md) (its inference table is superseded by
[ADR 0020](https://github.com/aoudadb/aouda/blob/main/docs/decisions/0020-real-time-streaming.md) `CS-9`–`CS-11`). With **`Off`** (the default):

- Inserts to a **non-existent table** return `404`.
- **New tables** must be created by running `schema apply` (or by direct DDL).
- Your schema file is the single place you define tables and columns.

**`Inferred`** and **`Open`** create a missing table from the first insert's rows, with that `schemaEvolution`. That helps in development. It does not suit an
environment whose tables the file owns.

**What keeps a client from changing a table the file owns is the table's `schemaEvolution`, which is `declarative` for every table the file declares** (
a table's `schemaEvolution` in the file says otherwise). Dropping or renaming the table, changing its options, its policy's temperature or retention, and adding, altering,
reordering or dropping a column are all answered `409 SCHEMA_EVOLUTION_FORBIDDEN`, and so is a write that names a column the table lacks. Residency tuning (`memoryRowCap` and the
rest) is not in the file, and it stays open. It replaces the lock of **BL-1177, 0.7.1**, which was `400 DECLARATIVE_SCHEMA_DDL_FORBIDDEN`. A `schema apply` that names a table adopts the
file's setting (the plan lists `schemaEvolution: inferred → declarative`), so a table released by hand is declarative again at the next apply.

> **The C# client no longer needs switching off.** It has no reconcile: a typed insert sends the types of the columns the table lacks, and a `declarative` table answers an extra
> property of the row type `409 SCHEMA_EVOLUTION_FORBIDDEN` (an `AoudaException` with that `ErrorCode`), where it used to add the column or drop one. Nothing a client does drops a column.
> A row type that has only the table's columns writes as before. Delete `AutoReconcileSchema` and `ReconcilePolicy` from your options and configuration.

### Step 3: Use the file for all changes

From here on:

1. Edit `aouda.schema.json` (and overlays like `aouda.schema.prod.json` if you use them).
2. Run `schema diff` to preview changes.
3. Run `schema apply` to apply them (in CI or by hand).
4. Use `schema validate` in CI to fail if someone changed the server without updating the file.

### Environment overlays

Use overlays to keep one schema definition and vary only settings (e.g. replication, a table's durability level) per environment:

- `aouda.schema.json` — base (dev defaults).
- `aouda.schema.staging.json` — staging overrides.
- `aouda.schema.prod.json` — production overrides.

Overlays can only change **database-level settings** (`settings.durability`) and **per-table policy and durability** (`policy`, `durability`). They may not add or remove tables, and may not specify columns, partition keys, or cluster columns. The structural definition (columns, partitionKey, clusterColumns) always comes from the base file. Select overlay with `--env staging` or `AOUDA_ENVIRONMENT=prod`. See ADR 0019 for the exact merge rules.

The overlay's name comes from the base file's: `<base without .json>.<env>.json` beside it (`orders.schema.json` with `--env prod` reads
`orders.schema.prod.json`). An overlay is read as strictly as the base file: an unknown or wrong-case member is refused
(`SCHEMA_UNKNOWN_MEMBER`), and an overlay that exists but cannot be read, or is empty, is an error naming it (**BL-1460, 0.14.0**).

**Exactly these members may appear in an overlay** (**BL-1460, 0.14.0**):

| Where | Members |
|---|---|
| Root | `$schema`, `extends`, `settings`, `tables` |
| `settings` | `durability` (`replicationFactor`) |
| `tables.<a table of the base file>` | `policy` (`storageTemperature`, `retention`), `durability` (`level`, `replicationFactor`) |

Any other member, including one the base file may carry (`columns`, `partitionKey`, `clusterColumns`,
`namedQueries`, `database`, `settings.allowTruncatingTimestampToDate`, …), is refused, never ignored:

```text
SCHEMA_OVERLAY_MEMBER_NOT_ALLOWED: member 'columns' at /tables/orders is not allowed in an overlay: an overlay overrides only settings.durability and an existing table's policy and durability. Move it to the base file.
```

Before, the merge dropped such a member without a word: an overlay turning partition-level security on applied with it off.

### Member names are exact (**BL-1460, 0.14.0**)

Every path reads a schema document with one reader: `aouda plan` (**BL-1463, 0.14.0**), `schema apply` / `diff` / `validate` (the `aouda` CLI reads the file
and its overlay before sending anything; `npx @aouda/client` sends the base file as written, so the server refuses an unknown member in
it, and merges an `--env` overlay itself, refusing the same overlay members), `POST …/schema/apply` and `…/schema/diff`, and the start-time apply. A member the format does not have, or a known
member in another case, is **refused**, never ignored:

```text
400 SCHEMA_UNKNOWN_MEMBER
Invalid schema: unknown member 'nulable' at /tables/orders/columns/status; did you mean 'nullable'?
```

Every such member is listed, each with its JSON pointer and, when one is close, the member meant (`… did you mean 'nullable'? Member
names are case-sensitive.` for a wrong case). Nothing is applied. Before, the server dropped the member: `"nulable": true` made a
non-nullable column and `"partitionLevelSecurty": true` left partition-level security off. A table's `description` was refused in 0.14.0 and is accepted from 0.15.0: documentation in the file only, not stored and not diffed; a column's `description` is stored and diffed. A table carries no security members, and neither does a materialized query: access is a principal's statements ([Access](../auth/index.md), **BL-1464, 0.16.0**). Run [`aouda plan`](plan.md) with each file declared (and its overlay, `--env`) to list unknown members.

### Summary

- **Quick start**: Add `aouda.schema.json`, run `schema diff` / `schema apply` with either `dotnet aouda` or `npx @aouda/client`.
- **Migration**: Export existing schema → optionally set InferenceMode to Off → name `"schemaEvolution": "declarative"` for the tables the file owns (the default) → do all changes via the file and `schema apply`.
- **CI/CD**: See [Schema CI/CD Guide](schema-cicd.md) for workflows (PR diff comment, apply on merge/release).
