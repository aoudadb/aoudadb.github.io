---
title: "Schema Lifecycle"
nav_order: 2
parent: "Guides"
---

# Aouda Functionality: Schema Lifecycle and Evolution

Document status: Approved baseline
Primary owner: Aouda maintainers
Last updated: 2026-05-22

Coverage phases: P4, P7, P8, P14
Primary task folders: `docs/tasks/P4/`, `docs/tasks/P7/`, `docs/tasks/P8/`, `docs/tasks/P14/`
Related functionality docs: `docs/dev/Functionality-Overview.md`, `docs/dev/Functionality-HotCold-And-Memory.md`, `docs/dev/Functionality-RealTime-Streaming.md`

## Start Here

If your question is "How do I manage schema safely right now?":
- `2.3 Defaults and zero-config behavior`
- `2.10 Configuration and settings reference`
- `2.11 API and CLI coverage reference`
- `2.12 Scenario playbooks`
- **P37:** [Named queries](named-queries.md) (`namedQueries` / `namedMutations` in the schema file), [Insert-time transforms](insert-transforms.md) (`derived`, `checks`, `transforms`). Who may run a name is not in the schema file: [Declared access](declared-access.md).

If your question is "What is shipped vs planned?":
- `2.4 Availability status`
- `2.5 Phase coverage matrix`
- `2.6 Capability coverage matrix`
- `2.11 API and CLI coverage reference` (including missing API matrix)
- `2.18 Known gaps and undone work`

---

## 2.1 Why this functionality exists

Schema lifecycle is where reliability breaks first in fast teams:

- Early development needs velocity (inference and low ceremony).
- Production needs repeatability (reviewed desired state and controlled apply).
- Large datasets need additive evolution without expensive global rewrites.
- Multi-env deployment needs explicit policy for destructive changes.

Aouda's schema lifecycle combines both worlds:

- Start fast with HTTP DDL, the C# client's `AutoCreateSchema`, or `Aouda:Schema:InferenceMode` `Inferred` / `Open` (an insert creates a missing table), on tables whose [`schemaEvolution`](#schema-evolution) lets a write add the columns it names.
- Move to declarative desired-state with schema diff/apply workflows.
- Keep runtime truth in the server catalog.
- Apply destructive changes only by explicit opt-in.

---

## 2.2 Discovery and navigation map

### Question -> section map

| If you need to know... | Go to section |
|---|---|
| What defaults apply if I do nothing? | `2.3 Defaults and zero-config behavior` |
| What is actually available today? | `2.4 Availability status` |
| Which phase delivered what? | `2.5 Phase coverage matrix` |
| Which capabilities are full/partial/missing? | `2.6 Capability coverage matrix` |
| How schema changes execute internally | `2.8 How Aouda implements it` |
| Which configs, flags, and env vars exist | `2.10 Configuration and settings reference` |
| Full API surface and current gaps | `2.11 API and CLI coverage reference` |
| Practical rollout patterns | `2.12 Scenario playbooks` |
| What still needs work | `2.17 Testing gaps and proposed tests`, `2.18 Known gaps and undone work` |

### Role-based map

| Role | Start with |
|---|---|
| App developer | `2.3`, `2.11`, `2.12` |
| Operator / release engineer | `2.10`, `2.12`, `2.13`, `2.14` |
| SDK maintainer | `2.11`, `2.17`, `2.18` |
| Engine contributor | `2.5`, `2.8`, `2.16`, `2.19` |

### Source map

- Task/report evidence:
  - `docs/tasks/P4/P4-EpicA-Task3-SchemaManagementApi-Report.md`
  - `docs/tasks/P7/BL025-Fix2-AddColumnColdBackfill-Report.md`
  - `docs/tasks/P8/P8-DeclarativeSchemaManagement-Tasks.md`
  - `docs/tasks/P8/P8-EpicC-Task4-RestApiEndpoints-Report.md`
  - `docs/tasks/P8/P8-EpicF-Task2-CatalogLevelBranchIsolation-Report.md`
  - `docs/tasks/P8/P8-EpicF-Task3-BranchDiffAndMerge-Report.md`
  - `docs/tasks/P8/P8-EpicF-Task4-CopyOnWriteSegmentSharing-Report.md`
- Core code:
  - `src/Aouda.Server/Controllers/TablesController.cs`
  - `src/Aouda.Server/Controllers/SchemaController.cs`
  - `src/Aouda.Server/Controllers/BranchController.cs`
  - `src/Aouda.Server/Configuration/SchemaOptions.cs`
  - `src/Aouda.Cli/Program.cs`
  - `src/Aouda.Cli/Commands/SchemaCommandHandler.cs`
  - `src/Aouda.Client/SchemaOperations.cs`
  - `src/Aouda.Engine.Schema/Diff/SchemaDiffEngine.cs`
  - `src/Aouda.Engine.Schema/Apply/SchemaApplyEngine.cs`
  - `src/Aouda.Engine.Schema/Export/SchemaExporter.cs`
- Test evidence:
  - `tests/Aouda.Server.Tests/SchemaControllerIntegrationTests.cs`
  - `tests/Aouda.Cli.Tests/SchemaCommandHandlerTests.cs`
  - `tests/Aouda.Client.Tests/Schema/SchemaApiTests.cs`
  - `tests/Aouda.Engine.Schema.Tests/Diff/SchemaDiffEngineTests.cs`
  - `tests/Aouda.Engine.Schema.Tests/Apply/SchemaApplyEngineTests.cs`
  - `tests/Aouda.Engine.Storage.Tests/ColdColumnBackfillTests.cs`
  - `tests/Aouda.Engine.Schema.Tests/Branching/BranchMergeTests.cs`

---

## 2.3 Defaults and zero-config behavior

If you do not configure schema management explicitly:

- Every table is **`declarative`** unless it or its database says otherwise: only `schema apply` changes its shape, and every other
  change — an explicit DDL call, or a write that names a column the table lacks — answers `409 SCHEMA_EVOLUTION_FORBIDDEN`. See
  [Schema evolution](#schema-evolution).
- Server `InferenceMode` defaults to `Off`, which answers `404 TABLE_NOT_FOUND` to an insert into a missing table. `Inferred` and `Open`
  create the table from the insert, with that setting.
- The C# client changes no table: there is no reconcile to turn on or off. `AutoCreateSchema` creates the table `inferred`, and a typed
  insert tells the server the types of the columns the table lacks (the write's `shape`). See [Writes add columns](#writes-add-columns).
- Runtime schema truth is always the server catalog, not a file.
- Declarative safety still defaults to non-destructive:
  - API apply defaults to `allowDestructive = false`.
  - CLI apply defaults to no `--allow-destructive`.

| Setting / behavior | Default | Allowed values | Practical impact |
|---|---|---|---|
| Table `schemaEvolution` | the database's, which is `declarative` | `declarative`, `inferred`, `open` | Who may change the table's shape (below). Written into the table when it is created; changing the database's default changes no existing table |
| Database `schemaEvolution` | `declarative` | `declarative`, `inferred`, `open` | The setting a table created without one takes: `POST /api/databases`, the declaration file's `databases.<name>.schemaEvolution`, or an embedded host's database options |
| `Aouda:Schema:InferenceMode` | `Off` | `Off`, `Inferred`, `Open` | What an insert into a missing table does: `Off` answers `404`, `Inferred` and `Open` create the table with that setting. `On` and `Extend` are gone: a server configured with either refuses to start, naming the new values |
| `AOUDA_SCHEMA__INFERENCEMODE` | unset | `Off`, `Inferred`, `Open`; or unset (no override) | No override unless explicitly set |
| Apply option `allowDestructive` | `false` | `true`, `false` | Drop operations are skipped unless explicitly allowed |
| Apply option `dryRun` | `false` | `true`, `false` | Apply executes unless dry-run requested — and refused where the apply would refuse whatever the rows are (**BL-1494, 0.15.0**) |
| CLI `schema history` pagination | `limit=50`, `offset=0` | Any non-negative integer for `limit` and `offset` | Newest-first history default view |
| CLI output mode | human-readable | `human-readable` (default), `json` (via `--json` flag) | Use `--json` when machine parsing is needed |

### Schema evolution

A table's `schemaEvolution` says who may change its shape (ADR 0020 `CS-9`). It is the table's, not the
server's mode, and the engine enforces it, so the HTTP routes, a write stream, a bulk load and the embedded API answer alike.

| `schemaEvolution` | Who may change the table's shape | A write naming a column the table lacks | Explicit DDL (the HTTP routes below) |
|---|---|---|---|
| **`declarative`** (the default) | schema apply only | refused, `409 SCHEMA_EVOLUTION_FORBIDDEN` | refused, `409 SCHEMA_EVOLUTION_FORBIDDEN` |
| **`inferred`** | schema apply, explicit DDL, and writes that **add** a column | the column is added, then the write runs | allowed |
| **`open`** | as `inferred`, and a write may **widen** a column's type | the column is added | allowed |

- **"Explicit DDL" is exactly this set**: `DELETE …/tables/{name}`, `PATCH …/tables/{name}` (rename), `PUT …/tables/{name}/policy`,
  `PUT …/tables/{name}/options`, `POST …/tables/{name}/columns`, `PATCH …/columns/{col}`, `PUT …/columns:order` and
  `DELETE …/columns/{col}`, and the `ISchemaOperations` calls that make them. Nothing else changes with the setting: truncate, a delete,
  an index or a named query on the table are not shape.
- **The refusal is `409 SCHEMA_EVOLUTION_FORBIDDEN`.** Its message names the table, its setting and the change refused (the route, or the
  columns a write named), and what to do. It replaces `400 DECLARATIVE_SCHEMA_DDL_FORBIDDEN` (gone) and the `400 INVALID_REQUEST` a write
  with an unknown column got. A database whose declaration file names a `schema` answers `409 DECLARED_IN_CONFIGURATION` first.
- **Where it is set.**
  - On create: `POST …/tables` takes `schemaEvolution`; omitted, the table takes its database's default, written into the table at
    create. A table created over HTTP with no setting is therefore `declarative`, and **cannot be altered, renamed or dropped over HTTP
    until it is released** (below).
  - The database's default: `schemaEvolution` on `POST /api/databases`, `databases.<name>.schemaEvolution` in the declaration file
    ([Declared databases](declared-databases.md)), or the embedded host's database options. It is not an `Aouda:Databases:<name>:…`
    setting.
  - A schema file: a table's `schemaEvolution` (`declarative` for every table a file declares unless it says otherwise). `schema apply`
    sets it on create and **adopts** it on an existing table the file names: the plan lists `schemaEvolution: open → declarative`.
  - Later: `PUT …/tables/{name}/options` with `{ "schemaEvolution": "inferred" }`. On a `declarative` table that body, **alone**, is the one
    change the route takes (any other member answers `409 SCHEMA_EVOLUTION_FORBIDDEN`); it needs `manage` on the database, is logged, and
    never happens as a side effect of a client. The TypeScript client's `tables.updateTableOptions("t", { schemaEvolution: "inferred" })`
    and Studio's **Schema evolution** card on a table's schema page send it.
  - Read back: `GET …/tables/{name}` returns `schemaEvolution`.
- **The setting is replicated and logged** with the table's create (a replica and a point-in-time restore hold it). The data directory's
  catalog format moved with it: a directory written by an earlier build is refused at start (`DATA_DIRECTORY_FORMAT_REFUSED`); dump it with the
  old build and load it into the new one.

### Writes add columns

On an `inferred` or `open` table, a write that names a column the table lacks adds it (ADR 0020 `CS-10`) — an
insert, an update's `set`, a batch's updates, a write stream's `stream_rows`, and a bulk load at its begin. The column is **nullable** (earlier rows
read null) and is added before the write's rows are validated, in the same request.

- **Its type** is the write's `shape` when it names the column — `{ "At": "Timestamp", "Amount": "Decimal(18,4)" }`, spelled as a column
  definition spells a type, a member of an insert body, `PATCH …/rows`, `stream_open` and a bulk load's `:begin` — and otherwise what the values
  say: a JSON integer is `Int64`, a fraction `Double`, text `String`, all `null` `String`. **A date is text and `1.0` is an integer in JSON**, so name those
  in a `shape`. A `shape` entry for a column the table already has, of another type, is `400 INVALID_REQUEST` (a type mismatch): a shape types only the columns a
  write adds. An array, vector or `Expression` type is refused there, and a write adds none of them (add one first, with `POST …/columns` or schema apply); a column-batch
  frame carries no `shape` and takes its columns' kinds. An update's `setExpr` target the table lacks needs a `shape` entry.
- **Who may add a column by writing**: `write` on the table **without a row condition**. A row-scoped writer gets `403 AUTH_POLICY_DENIED`
  naming the grant, and nothing is added or widened. Setting a table `inferred` or `open` is the `manage` holder's consent that unconditional writers extend it.
- **A column stays** when the write is refused afterwards (a type mismatch in another column, a duplicate key, a row the row rule denies): adding a column is its
  own catalog change, not part of the rows' transaction. Two writers adding one column with one type are both served; with two types the second is `400`.
- **`open` widens**: a number a column cannot hold widens the column to the narrowest of the lossless promotions that holds every value of the write
  (`Int32` → `Int64`, an integer or `Float32` → `Double`, …) — the change `PATCH …/columns/{col}` makes, authorized and refused as an add is. A text value in a number column, a narrowing
  and a conversion that rewrites data are never inferred; on `inferred` the same write is the type mismatch it always was.
- **A bulk load's columns are fixed at its `:begin`.** `:begin` takes a `shape` for a job of one table and adds those columns; a frame naming any other column its table lacks is refused whole.
  A job whose pinned column changed type, or went away, or (**MemExact, MqConverge, next train**) the table's primary key changed (`details` is `table` alone; the message names both keys), or a column it pinned was made `unique`, given a `references`, a new `derived` expression or `autoIncrement`, before `:commit` is refused `409 BULK_LOAD_SCHEMA_CHANGED` (naming table, column and both types — for a rule, what it was and is now), nothing visible — begin it again.
  A column added meanwhile does not refuse it.

**The C# client changes no table.** Its schema reconcile — `AutoReconcileSchema`, `ReconcilePolicy` and their `Safe` / `Unsafe` policies, which
added and dropped columns before a typed insert and retried a `COLUMN_NOT_FOUND` — is deleted. A typed insert tells the server what
its row type has: the first typed insert of a (table, row type) reads the table's columns once and sends the row type's types for the ones the table lacks as the insert's `shape`; every later
insert sends none. A table the client creates (`AutoCreateSchema`) is `inferred`. A row type with an extra property writes to an `inferred` or `open` table and is
`409 SCHEMA_EVOLUTION_FORBIDDEN` on a `declarative` one; a typed update does the same with its set object (`UpdateAsync(new { At = DateTime.UtcNow })`: its first update of a (table, set type) reads the table's columns once and sends the property types of the ones the table lacks, so `At` is added a `Timestamp`, not the `String` its JSON would make it), and **nothing the client does ever drops a column**. A property of a
row type that is an array adds no column (a write adds none); a column the row type does not have is left alone, a derived column included. The client no longer compares the row type's types with the table's: a value that does not fit is the server's refusal.

> **Migrating**. Delete `AutoReconcileSchema` and `ReconcilePolicy` from options and configuration: the C# client reads neither (a configuration that still names them is ignored by
> the binder). A table created without a setting is `declarative`, so a table a client or Studio still alters is created with `schemaEvolution` named, or released afterwards (`PUT …/options` with
> `{"schemaEvolution": "inferred"}`). A database a service creates for tests should say `"schemaEvolution": "inferred"` at `POST /api/databases` (or `CreateDatabaseOptions.SchemaEvolution`).

---

---

## 2.4 Availability status (implementation honesty)

### Available now

- Imperative DDL API for table and column lifecycle (the `/api/databases/{db}/tables` routes).
- Declarative schema API:
  - `POST /schema/diff`
  - `POST /schema/apply`
  - `GET /schema/export`
  - `GET /schema/history`
- .NET client schema wrappers (`DiffAsync`, `ApplyAsync`, `ExportAsync`, `HistoryAsync`).
- .NET CLI schema commands:
  - `schema diff`, `apply`, `export`, `validate`, `history`.
- Add-column invariants from ADR 0018 + follow-up fixes:
  - no on-disk rewrite of historical column files,
  - query-time defaults for missing historical values,
  - cold-page aligned backfill support for new columns.
- Branch lifecycle with schema diff/merge and copy-on-write segment sharing (server-side branch endpoints and engine support).
- `InferenceMode` `Inferred` / `Open`: an insert into a missing table infers and creates it with that `schemaEvolution` (BL-022).
- The per-table `schemaEvolution` (`declarative` by default), enforced by the engine: a `declarative` table refuses explicit DDL and unknown write columns with `409 SCHEMA_EVOLUTION_FORBIDDEN` (it replaces the lock of a table schema apply created, **BL-1177, 0.7.1**).
- **`autoIncrement` toggle on existing columns** — the `UpdateColumnAutoIncrement` change type enables toggling `autoIncrement` on or off for any existing integer-type column via the declarative schema apply path or the Studio "Toggle AutoId" action. The counter recovers from the column's MAX existing value on first insert after enabling. Available via `POST /schema/apply`, Studio UI, and (Studio-internal) schema export→patch→apply pattern. Tracked in BL-126.
- **Identity-insert (request-scoped / job-scoped)** — supply explicit IDs on an `autoIncrement` column **without** flipping the schema flag. Ordinary insert: `identityInsert: true` on `POST …/rows` (BL-130). Large ingest: `options.identityInsert: true` on bulk-load `:begin` (BL-131). Complementary to BL-126 (toggle = permanent Auto↔Manual; identity-insert = one request/job). See [Getting Started](../getting-started/index.md), [HTTP API](../reference/http-api.md), [Bulk Load](../guides/bulk-load.md).

### Planned / proposed

- Richer CI/CD experience around schema governance is documented, but not all convenience surfaces are first-class SDK calls.
- Broader branch ergonomics in client libraries are still expected evolution.

### Reserved / not yet wired

- There is no `aouda schema seed` command (a stub that always failed was deleted, **Freeze-1, next train**); seed through the server endpoint over HTTP.
- First-class branch/seed wrappers on `ISchemaOperations` are not present.
- Dedicated "validate" HTTP endpoint is not present (CLI validate composes diff locally).

---

## 2.5 Phase coverage matrix

| Phase | Tasks/Reports | Delivered capability | Undone/deferred | Backlog link |
|---|---|---|---|---|
| P4 | `P4-EpicA-Task3-SchemaManagementApi-Report.md` | Core imperative table/column/policy HTTP management | Declarative desired-state not yet in this phase | N/A |
| P7 | `BL025-Fix2-AddColumnColdBackfill-Report.md` | Correct add-column behavior over cold segments with aligned backfill | Further performance tuning can continue | N/A |
| P8 | `P8-DeclarativeSchemaManagement-Tasks.md`, C.4 report, F.2/F.3/F.4 reports | Declarative schema diff/apply/export/history, migration history, CLI integration, branch isolation/merge/COW sharing | `InferenceMode` inference deferred (since built: `Inferred` / `Open`); CLI seed command still stub on .NET tool | `docs/BACKLOG.md` (BL-022) |

---

## 2.6 Capability coverage matrix

| Capability | Implemented | Partial | Missing | Primary evidence | Notes |
|---|---|---|---|---|---|
| Insert-time table creation (`Inferred` / `Open`) | Yes | No | No | `SchemaOptions.cs`, `TablesController.cs` | Default is `Off`, which answers `404` to an insert into a missing table; the created table takes the mode's `schemaEvolution` |
| Declarative DDL lock | Yes | No | No | `TablesController.RejectIfDeclarativeSchemaDdlForbidden` | Every mode (**BL-1177, 0.7.1**); only tables apply created |
| Imperative table and column lifecycle APIs | Yes | No | No | `TablesController.cs`, P4 report | Mature and well-tested |
| Declarative schema diff/apply/export/history APIs | Yes | No | No | `SchemaController.cs`, P8 C.4 report | Includes markdown diff format |
| Destructive-change safety gates | Yes | No | No | `SchemaApplyEngine.cs`, `SchemaCommandHandler.cs` | Explicit opt-in required |
| CLI declarative workflow (.NET) | Yes | No | No | `Program.cs`, CLI tests | validate is diff-based check |
| C# client declarative wrappers | Yes | No | No | `ISchemaOperations.cs`, `SchemaOperations.cs` | Diff/apply/export/history available |
| Add-column no-rewrite semantics | Yes | No | No | ADR 0018, P7 fix2 report | Query-time defaults and alignment |
| Cold aligned backfill on add-column | Yes | No | No | P7 fix2 report, storage tests | Prevents cross-column alignment bugs |
| autoIncrement toggle on existing columns (`UpdateColumnAutoIncrement`) | Yes | No | No | BL-126 / P36, `SchemaDiffEngine.cs`, `PATCH …/columns/{c}` | Integer columns only; counter resets from MAX on first insert after enable |
| Column type change (Tier 1 widen / Tier 2 validated) | Yes | No | No | P36 S03–S08, `TypePromotionMatrix`, `ColumnRewrite` jobs | Tier 1 instant metadata + coercion; Tier 2 validate-then-flip + background rewrite |
| Column nullable / rename / references | Yes | No | No | P36 S08–S10, S12 | Imperative PATCH + declarative apply |
| Column default + description | Yes | No | No | P36 S11 | Declarative + catalog; default does not rewrite existing pages |
| Primary key membership change | Yes | No | No | P36 S15 | Uniqueness scan + PK index rebuild; no `col_*.seg` rewrite |
| Durable catalog DDL (WAL envelope, replica-consumed, PITR-replayed) | Yes | No | No | P36 S01–S02, BL-186 S06 | Generic `CatalogDdl` WAL tag; crash recovery still ignores it (catalog comes from the checkpoint) but point-in-time recovery replays it — see [Backup and restore](backup.md#1-what-is-and-is-not-available) |
| Pending jobs HTTP (`GET …/jobs`) | Yes | No | No | P36 S12 | Projects `ColumnRewrite` / `PkIndexRebuild` |
| Studio column alter UI | Yes | No | No | P36 S14 | Alter / PK / reorder / default-description dialogs |
| Identity-insert (ordinary insert + bulk-load) | Yes | No | No | BL-130, BL-131 — see HTTP API / Bulk Load / Getting Started | Request/job-scoped; does not flip schema `autoIncrement` |
| Server seed endpoint | Yes | No | No | `SchemaController.cs` | Endpoint exists |
| .NET CLI seed command | No | Yes | No | `Program.cs` + `RunSeedStub` | Stubbed, intentionally not wired |
| Branch create/list/get/delete/diff/merge APIs | Yes | No | No | `BranchController.cs`, F.2/F.3 reports | Includes conflict handling |
| Copy-on-write branch data sharing | Yes | No | No | F.4 report, branch tests | Branch writes isolated from parent |
| `partitionKey` / `clusterColumns` / `partitionFunction` evolution | No | No | Yes | P36 overview §12 → BACKLOG | Cross-partition / full re-sort — post-P36. (**BL-1199, 0.9.0**) A table's partition key is fixed when it is created: schema apply refuses a document that changes it, and no API drops, renames or adds a key column |

---

## 2.7 Core concepts and mental model

- **Intent truth**: `aouda.schema.json` in your app repo expresses desired state.
- **Runtime truth**: Aouda server catalog is authoritative at runtime.
- **Lifecycle pattern**: bootstrap -> stabilize -> evolve -> harden -> contract.
- **Safety boundary**:
  - Additive changes are normal path.
  - Destructive changes are explicit and separate.
- **Add-column invariant**:
  - old rows are not rewritten in-place,
  - defaults/nulls are synthesized or aligned via backfill path.
- **Branching model**:
  - branch catalogs diverge from parent,
  - data sharing uses copy-on-write semantics,
  - merges are schema-level with conflict detection.

---

## 2.8 How Aouda implements it

High-level flow:

1. Clients or CLI send desired schema to server diff/apply endpoints.
2. Server exports actual catalog state and computes changes (`SchemaDiffEngine`).
3. Apply engine executes safe changes and conditionally executes destructive changes.
4. Migration history records apply operations when effective changes occurred.
5. Table-level add-column operations preserve alignment invariants across hot/cold paths.
6. Branch manager can isolate schema evolution and merge back with conflict checks.

Key anchors:

- Diff/Apply/Export engine:
  - `src/Aouda.Engine.Schema/Diff/SchemaDiffEngine.cs`
  - `src/Aouda.Engine.Schema/Apply/SchemaApplyEngine.cs`
  - `src/Aouda.Engine.Schema/Export/SchemaExporter.cs`
- HTTP integration:
  - `src/Aouda.Server/Controllers/SchemaController.cs`
  - `src/Aouda.Server/Controllers/TablesController.cs`
- Client and CLI:
  - `src/Aouda.Client/SchemaOperations.cs`
  - `src/Aouda.Cli/Program.cs`
  - `src/Aouda.Cli/Commands/SchemaCommandHandler.cs`
- Branching:
  - `src/Aouda.Server/Controllers/BranchController.cs`
  - `src/Aouda.Engine.Schema/Branching/BranchManager.cs`

---

## 2.8.1 Critical path walk-throughs (implementation-level)

### Walk-through A: Declarative diff (CLI -> API -> plan)

1. `dotnet aouda schema diff` resolves server/database/file/env context.
2. CLI discovers and loads schema file (with optional env overlay).
3. Client posts desired schema to `POST /api/databases/{db}/schema/diff`.
4. Server exports actual catalog state, computes `SchemaDiffResult`.
5. Response is returned as JSON or markdown plan.

### Walk-through B: Declarative apply with destructive guard

1. CLI or client sends `{ schema, options }` to `/schema/apply`.
2. Server computes diff and executes via `SchemaApplyEngine`.
3. If `allowDestructive=false`, destructive changes are marked skipped.
4. If at least one change applied and not dry-run, history entry is recorded.
5. Caller receives `SchemaApplyResponse` with result summary and optional `historyId`.

> **A declarative apply drops by omission.** The diff is computed against the *whole* catalog, so any
> column the table currently has and your `aouda.schema.json` does not list is planned as a
> **`DropColumn`** — and executed when `allowDestructive: true`. Nobody has to ask for a drop: deleting
> a field from the schema file, renaming it in a way the differ does not recognise as a rename, or
> applying an **older** copy of the file (a rollback, a stale artifact baked into a deploy image, a
> second service applying its own version) is enough. The same holds for whole tables.
> A document that would leave a table with no columns does not run that drop: it is `400 INVALID_REQUEST`
> and applies nothing (**BL-1178, 0.9.0**). Only a table whose columns the document changes is judged (**next train**).
>
> This matters most in pipelines that hard-set `allowDestructive: true` for an environment. Two
> habits make it safe:
>
> - Run `POST …/schema/diff` (or `dryRun: true`) first and read the plan. `DropColumn` / `DropTable`
>   entries are listed explicitly.
> - Apply exactly one version of a file per database. If two things apply schemas to the same
>   database, an older one will silently undo the newer one's columns.
>
> A dropped column's data is not recoverable from the catalog: re-adding a column of the same name
> creates a **new** column (new `id`, see [`GET …/tables/{name}/schema`](../reference/http-api.md)),
> backfilled with its default for existing rows.

### Walk-through C: Add-column on existing cold segments

1. Table column add request enters `TablesController`.
2. Catalog adds column metadata.
3. Engine triggers cold column backfill for aligned default pages where required.
4. Query paths preserve row alignment and return the column's rule for historical rows: its configured default, else null when it is
   nullable — whatever its type, and whether the rows are in the write buffer, a hot or a cold segment — else the type's default
   (up to 0.17.1 a nullable `String` column read `""`, not null, for the rows in the write buffer when it was
   added, and was flushed so; a derived column whose expression is null read `""` (a `String`) or kept its previous value (any other
   type) for buffered rows). A row already stored as `""` keeps it: repair it with an update `where w eq ""`, or drop and add the column.
5. Existing rows remain immutable (no full historical rewrite).

### Walk-through D: Branch schema lifecycle

1. Create branch from parent catalog snapshot.
2. Apply schema changes in branch scope only.
3. Generate a three-way merge plan from the branch's base snapshot (`base-catalog.json`, written when the branch is created). (**BL-980, 0.4.0**) A branch without one — made by a build before F.3 — is refused at merge and at delete, before anything is deleted; up to 0.3.x a merge fell back to a two-way plan.
4. Conflicts return merge-plan response; `force` can override.
5. Merge execution applies branch changes to parent catalog and records history.

---

## 2.9 Why Aouda is different (differentiators)

- **Runtime/catalog separation is explicit**: schema file is deployment artifact, not runtime dependency.
- **Add-column design is scale-aware**: no historical rewrite + alignment-safe read/backfill behavior.
- **Destructive safety is first-class**: opt-in per apply operation, not hidden default.
- **Schema + branch model is unified**: schema lifecycle includes branch diff/merge with copy-on-write semantics.

---

## 2.10 Configuration and settings reference (complete surface)

### A) Server configuration

| Surface | Key | Default | Effect |
|---|---|---|---|
| startup config | `Aouda:Schema:InferenceMode` | `Off` | What an insert into a missing table does (`Off`, `Inferred`, `Open`). The table's `schemaEvolution` does not depend on it (`On` and `Extend` were deleted) |
| Env var | `AOUDA_SCHEMA__INFERENCEMODE` | unset | Overrides server inference mode |

### B) CLI context resolution

| Input | Option | Env fallback | Used by |
|---|---|---|---|
| Server URL | `--server` | `AOUDA_SERVER` then `AOUDA_URL` | All schema CLI commands |
| Database name | `--database` | `AOUDA_DATABASE` | All schema CLI commands |
| Schema file path | `--file` | none | `diff/apply/validate/seed` |
| Overlay environment | `--env` | `AOUDA_ENVIRONMENT` | file overlay selection |
| Output format | `--json` | none | machine-readable output |

### C) Command-specific options

| Command | Options | Notes |
|---|---|---|
| `schema apply` | `--allow-destructive`, `--dry-run` | safety and planning controls |
| `schema export` | `--output` (required) | writes exported schema file |
| `schema history` | `--limit`, `--offset` | paged history view |

### D) Apply request options (API)

| Field | Default | Behavior |
|---|---|---|
| `options.allowDestructive` | `false` | skip destructive changes unless true |
| `options.dryRun` | `false` | plan only when true — and refused where the apply would refuse whatever the rows are (**BL-1494, 0.15.0**) |

---

## 2.11 API and CLI coverage reference (complete + gap-aware)

### .NET example (programmatic declarative flow)

```csharp
using Aouda.Abstractions.Schema;
using Aouda.Client;
using Aouda.Engine.Schema.Apply;

using var client = new AoudaClient("http://localhost:5433", "myapp");

var schema = SchemaFile.LoadWithOverlay("aouda.schema.json", "staging");
var diff = await client.Schema.DiffAsync(schema);
var apply = await client.Schema.ApplyAsync(
    schema,
    new ApplyOptions(AllowDestructive: false, DryRun: false));

var history = await client.Schema.HistoryAsync(limit: 20, offset: 0);
```

### TypeScript example (CLI-driven)

```bash
npx @aouda/client schema diff --server http://localhost:5433 --database myapp
npx @aouda/client schema apply --server http://localhost:5433 --database myapp
npx @aouda/client schema validate --server http://localhost:5433 --database myapp
npx @aouda/client schema history --server http://localhost:5433 --database myapp
```

### HTTP/protocol examples

```http
POST /api/databases/myapp/schema/diff
Content-Type: application/json

{ "database": "myapp", "tables": { } }
```

```http
POST /api/databases/myapp/schema/apply
Content-Type: application/json

{
  "schema": { "database": "myapp", "tables": { } },
  "options": { "allowDestructive": false, "dryRun": false }
}
```

```http
GET /api/databases/myapp/schema/export
GET /api/databases/myapp/schema/history?limit=50&offset=0
```

```http
PATCH /api/databases/myapp/tables/orders/columns/amount
Content-Type: application/json

{ "database": "myapp", "type": "Int64", "nullable": false }
```

```http
PUT /api/databases/myapp/tables/orders/columns:order
Content-Type: application/json

{ "database": "myapp", "columns": ["id", "amount", "created_at"] }
```

```http
GET /api/databases/myapp/jobs
GET /api/databases/myapp/jobs/{jobId}
```

C# / TypeScript clients expose `AlterColumnAsync` / `alterColumn`, `ReorderColumnsAsync` / `reorderColumns`, and pending-jobs list/get (`ISchemaOperations` / `client.jobs`).

### Complete versioned schema examples (v1 -> v2 -> v3)

This is a full, versioned example set you can keep in git and run end-to-end.

#### v1 (baseline): `aouda.schema.v1.json`

```json
{
  "$schema": "https://aoudadb.github.io/schemas/aouda-schema.v1.json",
  "database": "commerce",
  "tables": {
    "customers": {
      "columns": {
        "id": { "type": "Int64", "primaryKey": 1, "autoIncrement": true },
        "tenant_id": { "type": "String" },
        "email": { "type": "String" },
        "name": { "type": "String", "nullable": true },
        "created_at": { "type": "Timestamp" }
      },
      "partitionKey": [
        { "column": "tenant_id" }
      ],
      "clusterColumns": ["created_at"],
      "policy": { "storageTemperature": "Auto" },
      "durability": { "level": "strict" }
    },
    "orders": {
      "columns": {
        "id": { "type": "Int64", "primaryKey": 1, "autoIncrement": true },
        "tenant_id": { "type": "String" },
        "customer_id": { "type": "Int64", "references": "customers.id" },
        "status": { "type": "String" },
        "total_amount": { "type": "Decimal", "precision": 18, "scale": 2 },
        "created_at": { "type": "Timestamp" }
      },
      "partitionKey": [
        { "column": "tenant_id" }
      ],
      "clusterColumns": ["created_at"],
      "policy": { "storageTemperature": "Auto" },
      "durability": { "level": "strict" }
    }
  }
}
```

#### v2 (expand release): `aouda.schema.v2.json`

Changes from v1:
- Adds nullable `priority` and `fulfilled_at` to `orders`.
- Adds new `payments` table.
- Keeps existing columns/tables for compatibility.

```json
{
  "$schema": "https://aoudadb.github.io/schemas/aouda-schema.v1.json",
  "database": "commerce",
  "tables": {
    "customers": {
      "columns": {
        "id": { "type": "Int64", "primaryKey": 1, "autoIncrement": true },
        "tenant_id": { "type": "String" },
        "email": { "type": "String" },
        "name": { "type": "String", "nullable": true },
        "created_at": { "type": "Timestamp" }
      },
      "partitionKey": [
        { "column": "tenant_id" }
      ],
      "clusterColumns": ["created_at"],
      "policy": { "storageTemperature": "Auto" },
      "durability": { "level": "strict" }
    },
    "orders": {
      "columns": {
        "id": { "type": "Int64", "primaryKey": 1, "autoIncrement": true },
        "tenant_id": { "type": "String" },
        "customer_id": { "type": "Int64", "references": "customers.id" },
        "status": { "type": "String" },
        "total_amount": { "type": "Decimal", "precision": 18, "scale": 2 },
        "priority": { "type": "Int32", "nullable": true },
        "fulfilled_at": { "type": "Timestamp", "nullable": true },
        "created_at": { "type": "Timestamp" }
      },
      "partitionKey": [
        { "column": "tenant_id" }
      ],
      "clusterColumns": ["created_at"],
      "policy": { "storageTemperature": "Auto" },
      "durability": { "level": "strict" }
    },
    "payments": {
      "columns": {
        "id": { "type": "Int64", "primaryKey": 1, "autoIncrement": true },
        "tenant_id": { "type": "String" },
        "order_id": { "type": "Int64", "references": "orders.id" },
        "provider": { "type": "String" },
        "status": { "type": "String" },
        "amount": { "type": "Decimal", "precision": 18, "scale": 2 },
        "created_at": { "type": "Timestamp" }
      },
      "partitionKey": [
        { "column": "tenant_id" }
      ],
      "clusterColumns": ["created_at"],
      "policy": { "storageTemperature": "Auto" },
      "durability": { "level": "strict" }
    }
  }
}
```

#### v3 (contract release): `aouda.schema.v3.json`

Changes from v2:
- Drops `orders.status` after application migration is complete.
- Hardens policy for `payments` to `ColdPreferred`.

```json
{
  "$schema": "https://aoudadb.github.io/schemas/aouda-schema.v1.json",
  "database": "commerce",
  "tables": {
    "customers": {
      "columns": {
        "id": { "type": "Int64", "primaryKey": 1, "autoIncrement": true },
        "tenant_id": { "type": "String" },
        "email": { "type": "String" },
        "name": { "type": "String", "nullable": true },
        "created_at": { "type": "Timestamp" }
      },
      "partitionKey": [
        { "column": "tenant_id" }
      ],
      "clusterColumns": ["created_at"],
      "policy": { "storageTemperature": "Auto" },
      "durability": { "level": "strict" }
    },
    "orders": {
      "columns": {
        "id": { "type": "Int64", "primaryKey": 1, "autoIncrement": true },
        "tenant_id": { "type": "String" },
        "customer_id": { "type": "Int64", "references": "customers.id" },
        "total_amount": { "type": "Decimal", "precision": 18, "scale": 2 },
        "priority": { "type": "Int32", "nullable": true },
        "fulfilled_at": { "type": "Timestamp", "nullable": true },
        "created_at": { "type": "Timestamp" }
      },
      "partitionKey": [
        { "column": "tenant_id" }
      ],
      "clusterColumns": ["created_at"],
      "policy": { "storageTemperature": "Auto" },
      "durability": { "level": "strict" }
    },
    "payments": {
      "columns": {
        "id": { "type": "Int64", "primaryKey": 1, "autoIncrement": true },
        "tenant_id": { "type": "String" },
        "order_id": { "type": "Int64", "references": "orders.id" },
        "provider": { "type": "String" },
        "status": { "type": "String" },
        "amount": { "type": "Decimal", "precision": 18, "scale": 2 },
        "created_at": { "type": "Timestamp" }
      },
      "partitionKey": [
        { "column": "tenant_id" }
      ],
      "clusterColumns": ["created_at"],
      "policy": { "storageTemperature": "ColdPreferred" },
      "durability": { "level": "strict" }
    }
  }
}
```

#### Environment overlays (complete)

Base filename (checked in as current desired state): `aouda.schema.json`
Overlay examples:

`aouda.schema.staging.json`:

```json
{
  "extends": "aouda.schema.json",
  "tables": {
    "payments": {
      "policy": { "storageTemperature": "Auto" }
    }
  }
}
```

`aouda.schema.prod.json`:

```json
{
  "extends": "aouda.schema.json",
  "tables": {
    "payments": {
      "policy": { "storageTemperature": "ColdPreferred" }
    }
  }
}
```

#### Versioned execution sequence

```bash
# v1 baseline
dotnet aouda schema diff --server http://localhost:5433 --database commerce --file aouda.schema.v1.json
dotnet aouda schema apply --server http://localhost:5433 --database commerce --file aouda.schema.v1.json

# v2 expand
dotnet aouda schema diff --server http://localhost:5433 --database commerce --file aouda.schema.v2.json
dotnet aouda schema apply --server http://localhost:5433 --database commerce --file aouda.schema.v2.json

# v3 contract (safe pass first, then destructive pass)
dotnet aouda schema diff --server http://localhost:5433 --database commerce --file aouda.schema.v3.json
dotnet aouda schema apply --server http://localhost:5433 --database commerce --file aouda.schema.v3.json
dotnet aouda schema apply --server http://localhost:5433 --database commerce --file aouda.schema.v3.json --allow-destructive
```

### A) API coverage matrix

| Surface | Capability | Status | Evidence |
|---|---|---|---|
| HTTP | `/schema/diff` | Available | `SchemaController.cs` + integration tests |
| HTTP | `/schema/apply` | Available | `SchemaController.cs` + integration tests |
| HTTP | `/schema/export` | Available | `SchemaController.cs` + integration tests |
| HTTP | `/schema/history` | Available | `SchemaController.cs` + integration tests |
| HTTP | `/schema/seed` | Available | `SchemaController.cs` |
| HTTP | `PATCH …/tables/{t}/columns/{c}` (ALTER COLUMN) | Available | P36 S12 — type/nullable/autoIncrement/references/rename |
| HTTP | `PUT …/tables/{t}/columns:order` | Available | P36 S12 |
| HTTP | `GET …/jobs` (+ `/{id}`) | Available | P36 S12 — `ColumnRewrite`, `PkIndexRebuild` |
| C# SDK | `DiffAsync/ApplyAsync/ExportAsync/HistoryAsync` | Available | `SchemaOperations.cs` + client tests |
| C# SDK | `AlterColumnAsync` / `ReorderColumnsAsync` / pending jobs | Available | P36 S13 |
| TS SDK | `alterColumn` / `reorderColumns` / `client.jobs` / typed `SchemaChangeType` | Available | P36 S13 |
| .NET CLI | diff/apply/export/validate/history | Available | `Program.cs` + CLI tests |
| HTTP | branch create/list/get/delete/diff/merge/query/insert | Available | `BranchController.cs` |
| Studio | Schema view alter / PK / reorder / metadata dialogs | Available | P36 S14 |

### B) Missing API matrix

| Missing / partial surface | Current state | Practical workaround |
|---|---|---|
| C# SDK seed wrapper | Missing on `ISchemaOperations` | call HTTP directly or server tooling path |
| C# SDK branch wrapper | Missing on `ISchemaOperations` | call branch HTTP endpoints directly |
| HTTP validate endpoint | Missing | CLI `schema validate` performs diff and exits `2` on drift |
| .NET CLI `schema seed` | Not a command (**Freeze-1, next train**) | use the seed endpoint via HTTP |
| PATCH fields for default/description/PK | Not on AlterColumnRequest | Declarative apply or Studio metadata/PK dialogs |

### C) Aouda.Schema.Contract NuGet facade

`Aouda.Schema.Contract` is the thin NuGet package external users install to work with schema types in C#. It does not contain the full engine — it recompiles only the schema model and result types from `Aouda.Engine.Schema` under the same namespaces, so you get the exact same types without a dependency on the server-side engine.

When you add `Aouda.Schema.Contract` to your project, you get:

| Type | Namespace | Purpose |
|---|---|---|
| `SchemaDocument` | `Aouda.Engine.Schema.Models` | Root type for `aouda.schema.json`: `$schema`, `version`, `database`, `tables`, `settings`, `extends` |
| `ColumnDefinition` | `Aouda.Engine.Schema.Models` | Per-column: `type`, `primaryKey`, `autoIncrement`, `nullable`, `references`, `default`, `description` |
| `PartitionKeyEntry` | `Aouda.Engine.Schema.Models` | Partition key entry: `column`, `function` |
| `TablePolicyDto` | `Aouda.Engine.Schema.Models` | Table policy: `storageTemperature` |
| `TableDurabilityDto` | `Aouda.Engine.Schema.Models` | Table durability: `level`, `replicationFactor` (**Lead S26, 0.6.0**: `level` replaces `walEnabled`) |
| `SchemaSettings` | `Aouda.Engine.Schema.Models` | Database-level settings container |
| `SchemaSettingsDurability` | `Aouda.Engine.Schema.Models` | Database-level durability: `replicationFactor` (**Lead S26, 0.6.0**: no level — a database's level is set where the database is created) |
| `ApplyOptions` | `Aouda.Engine.Schema.Apply` | Apply request options: `AllowDestructive`, `DryRun` |
| `ApplyStatus` | `Aouda.Engine.Schema.Apply` | Outcome of a single applied change (see section D below) |
| `ApplyResultEntry` | `Aouda.Engine.Schema.Apply` | Per-change apply outcome: `ChangeType`, `TableName`, `ColumnName`, `Status`, `Reason` |
| `ApplyResultSummary` | `Aouda.Engine.Schema.Apply` | Aggregate counts: `TotalChanges`, `Applied`, `Skipped`, `Failed`, `Planned` |
| `SchemaApplyResult` | `Aouda.Engine.Schema.Apply` | Full apply result: `Entries`, `Summary` |
| `SchemaDiffResult` | `Aouda.Engine.Schema.Diff` | Diff output: `Changes`, `Summary`, `Warnings` |
| `SchemaChangeType` | `Aouda.Engine.Schema.Diff` | Classification of a diff change (see section D below) |
| `SchemaChangeWarning` | `Aouda.Engine.Schema.Diff` | Warning for unsupported modification: `TableName`, `ColumnName`, `Property`, `ActualValue`, `DesiredValue`, `Message` |
| `DiffSummary` | `Aouda.Engine.Schema.Diff` | Diff aggregate counts |
| `MigrationHistoryEntry` | `Aouda.Engine.Schema.History` | History record: `Id`, `Timestamp`, `Source`, `SchemaHash`, `Changes`, `AppliedBy` |
| `MigrationSource` | `Aouda.Engine.Schema.History` | Who triggered an apply (see section D below) |

The `Aouda.Client` package depends on `Aouda.Schema.Contract` and re-exports these types through its own `ISchemaOperations` interface, so you do not need to install `Aouda.Schema.Contract` separately if you already have `Aouda.Client`.

Install:

```bash
dotnet add package Aouda.Schema.Contract
```

The namespaces match exactly what the engine uses internally, so code written against `Aouda.Schema.Contract` types is also valid in embedded-mode projects that reference the engine directly.

### D) Schema type reference (ApplyStatus, SchemaChangeType, MigrationSource, DiffSummary, Warnings)

#### ApplyStatus

`ApplyStatus` is the outcome of executing a single change from the diff:

| Value | Meaning |
|---|---|
| `Applied` | Change was successfully executed against the catalog. |
| `Skipped` | Change was skipped — most commonly because `AllowDestructive` is `false` and the change is destructive. Also skipped for `ReplicationFactor`-only durability changes (not yet representable in the engine policy). |
| `Failed` | Change execution threw an exception. The apply continues to the next change (continue-on-error). The `Reason` field on `ApplyResultEntry` contains the exception message. |
| `Planned` | Dry-run mode: the change would be executed but was not. A dry run reports `Failed`, with the apply's own reason, for a change the apply refuses whatever the rows are — an invalid authorization mode, an added array, server-time or identity column that is not nullable (**BL-1427, 0.14.0**), a named query or mutation over a table or column that does not exist (a table or column the same document adds counts), a default its column's type cannot hold, an unparsable `references`, an existing column made a server-time column (**BL-1494, 0.15.0**). A refusal that depends on the rows (a column made non-null over nulls, a type conversion's values, a primary key or unique constraint over duplicates) is not checked: it stays `Planned`. |

#### SchemaChangeType

`SchemaChangeType` classifies what a diff change represents. The apply engine executes changes in the order listed below (creates first, drops last):

| Value | Destructive | Meaning |
|---|---|---|
| `CreateTable` | No | A table exists in desired but not in actual. |
| `AddColumn` | No | A column exists in desired table but not in actual. |
| `UpdatePolicy` | No | The `storageTemperature` in the table's `policy` changed. |
| `UpdateDurability` | No | The `level` (or `replicationFactor`) in the table's `durability` changed (**Lead S26, 0.6.0**: `level` replaces `walEnabled`). A change to or from `memory` is refused — a table's storage is fixed when it is made; `strict` ↔ `unlogged` applies, after the table's writes settle (up to 60 s) and it is flushed — otherwise it is refused as a retryable conflict and reported `Failed` in the apply's result. |
| `UpdateSettings` | No | The database-level `settings.durability` (its `replicationFactor`) changed. |
| `UpdateColumnAutoIncrement` | No | The `autoIncrement` flag on an existing integer column changed. Counted in `DiffSummary.ColumnsAltered`. |
| `UpdateColumnType` | No | Logical type change (Tier 1 instant widen or Tier 2 validated conversion). May schedule a background `ColumnRewrite` job. |
| `UpdateColumnNullable` | No | Nullability flip; nullable→non-null validates that no nulls exist. |
| `RenameColumn` | No | Rename by `ColumnId` — metadata only, no segment I/O. |
| `ReorderColumns` | No | Catalog display order change — metadata only. |
| `UpdateColumnReferences` | No | FK target (`table.column`) set/clear. |
| `UpdateColumnDefault` | No | Configured default literal (metadata; does not rewrite existing pages). |
| `UpdateColumnDescription` | No | Column description metadata. |
| `UpdateColumnHolds` | No | A column's [`holds`](#a-column-that-holds-a-principal) marker added or dropped — metadata only, no row is read or written. Counted in `DiffSummary.ColumnsAltered`. |
| `UpdateTablePrimaryKey` | No | PK membership change; uniqueness scan + PK index rebuild. |
| `UpdateTableCulture` | No | Table culture for locale-aware parsing. |
| `DropColumn` | **Yes** | A column exists in actual but not in desired. Skipped unless `AllowDestructive = true`. |
| `DropTable` | **Yes** | A table exists in actual but not in desired. Skipped unless `AllowDestructive = true`. |

#### SchemaDiffResult.Warnings — unsupported modifications

The diff engine produces `Changes` for operations it can execute and `Warnings` for operations it detects but **cannot** execute. Warnings are returned alongside changes and do not become apply entries.

Operations that still produce warnings (not changes) in v1:

| Changed property | Warning message pattern | Action required |
|---|---|---|
| Table `partitionKey` | `"Partition key change on table '...' is not supported: a table's partition key is fixed when the table is created. Drop and re-create the table to change it."` | Drop table, re-create. (**BL-1199, 0.9.0**) **Apply refuses the whole document** — see below. |
| Column `partitionFunction` (a column outside the key; a key column's function is part of `partitionKey`) | `"Partition function change on '...' from '...' to '...' is not supported: …"` | As above: the apply is refused (**BL-1199, 0.9.0**). |
| Table `clusterColumns` | `"Cluster columns change on table '...' is not supported."` | Drop table, re-create. |
| Type change of a `Float32[]` column with a `vector` declaration (**Freeze-1, next train**) | Tier 3 blocked: a declared column's type cannot be changed, and a document that declares another `vector`, or none, is a warning, never applied | Add a new column. (`Vector` and `MdVector`, named here before, are no types any more.) |
| Column type change into or out of an array type (**BL-035, 0.9.0**) | Tier 3 blocked: `"Changing a column to or from an array type is not supported; add a new column and copy the values."` The column keeps its type. | Add a new column and copy the values. |
| Type change on a partition-key column | Tier 3 blocked | Would reroute rows across partitions. |

> **Note (P36):** Column `type`, `nullable`, `primaryKey`, `references`, rename, default, and description are first-class applyable changes. Imperative parity: `PATCH /api/databases/{db}/tables/{t}/columns/{c}` (type/nullable/autoIncrement/references/rename), `PUT …/columns:order`, and declarative apply for default/description/PK/culture. Non-integer `autoIncrement: true` still warns.
>
> (**MqConverge, next train**) **A primary-key change is safe under writes.** It covers the key's columns, a key column's `type`, and a drop of one of the key's columns. It waits for the table's writes and flush in flight, up to 60 s each, and is refused with nothing changed (`409 WRITE_CONFLICT`; a `Failed` entry in a schema apply) when they do not finish. Writes that arrive meanwhile wait until the key indexes are rebuilt; one that read the table before the change is refused `409 WRITE_CONFLICT`, to be retried. Reads stay right throughout, and a read by key is slower until the rebuild ends. Before, a change made under load could leave an existing key admitted twice: such a table keeps its repeated keys until you delete or update all but one row of each.

(**MemExact, next train**) **A change a write checks or derives by waits for the writes in flight.** A change of a table's primary key, of
a column's type, making a column `unique`, setting a `references` (the referenced table's writes too), setting or changing a `derived`
expression, and turning `autoIncrement` on wait for the table's writes in flight (up to 60 s a table, then `409 WRITE_CONFLICT`, nothing
changed), and a write that read the table before the change is refused `409 WRITE_CONFLICT` (nothing applied; retry it — the retry reads
the table as it is). A primary-key change interrupted by a restart is resumed with the same checks; one the rows written since no longer
allow is abandoned, the key unchanged; and the table's key indexes are rebuilt before the database serves again. Before, a write in
flight could land a duplicate in a column made `unique`, a row without its parent under a new reference, a derived value of the old
expression after the change had rewritten the rest, an id the new auto-increment counter gave out again, or — after a restart in the
middle of a primary-key change — a second row of one key. A `default`, a `checks` entry, a transform and a `holds` marker do not wait: they
apply to writes from the change on and to no stored row, so a write in flight is simply the last one under the old rule.

**A Tier 2 type change converts every live value and keeps nulls.** A `String` column that holds nulls can change to a number, a date, a boolean or a GUID: each null becomes the new type's null — in the write buffer, in hot and cold segments, after a restart or a crash, on a replica, and through a point-in-time restore that replays the change. A change that cannot complete is **refused before anything changes** (the catalog, the log and the data are as they were): a live value that does not convert, or a null in a `NOT NULL` column. The refusal names the value and where it is — `Column 'w' on table 't' cannot change from String to Int32: the value 'xyz' (hot segment 3, row 2) does not convert. Every live value converts or the change is refused; nothing was changed.` Only **live** rows count: a row deleted, or repaired with `UPDATE`, keeps its old value stored until its segment is rewritten, and that value does not block the change (a cold segment holding one is rewritten without its deleted rows first). A change that cannot put such a value out of reach — a coalesce or a tier move of the table still running after 60 s — is refused with *"… Nothing was changed; retry the request."* (`409 WRITE_CONFLICT`); retry it. A segment that still stores the column at a type before an earlier change, which the new type cannot be read from (`Int32` to `String` to `Guid` over a cold segment), is refused too, naming the segment and the type it stores. Writes to the table wait while a column's type changes, for the moment between the catalog change and the write buffer's migration (a key column's, until its key indexes are rebuilt).

Always inspect `SchemaDiffResult.Warnings` after a diff, especially before significant schema migrations. Warnings indicate intent/reality gaps that the apply pass will not carry out.

(**BL-1199, 0.9.0**) **A partition-key warning refuses the apply.** A table's partition key is fixed when the table is
created, so a document whose diff carries a `partitionKey` or `partitionFunction` warning — or that drops, renames or adds a
partition-key column — is refused whole: `POST …/schema/apply` answers `400 PARTITION_KEY_FIXED` naming every reason, and **nothing in
the document is applied** (its other changes neither), with no history entry. A dry run (`dryRun: true`) answers the same `400`, and a
branch merge whose plan changes a key is refused the same way. Until this release the apply ran the column changes the document
implied — the key column was dropped, renamed or added — and returned the warning beside an applied result. To change a key, drop and
re-create the table. Other warnings are still notes: the apply goes on without them.

(**BL-1178, 0.9.0**) **A document that would leave a table with no columns is refused.** `POST …/schema/apply` answers
`400 INVALID_REQUEST`. The message says nothing was applied and names the table, and nothing in the document is applied, a dry run
included. Dropping the table is not this refusal. Dropping every old column and adding one new column is allowed when
`allowDestructive` is true.

**Only a table whose columns the document changes is judged** (**next train**). A table counts when the
document adds, drops or renames one of its columns. A table that already has no columns and that the document leaves alone — an
edge table created with no property column through the .NET engine API, whose source and destination are not columns — no longer
fails the apply. Before, every schema apply on a database that held such a table was refused `400 INVALID_REQUEST`, whatever the
document said.

A key's function may be spelled on its `partitionKey` entry, on its column (`partitionFunction`), or both, and `"None"` is the same as
no function: the diff compares the function the table actually routes by, so re-applying an unchanged document has no partition-key
warning (**BL-1199, 0.9.0**; before, a document spelling it in only one place read as a key change on every apply).

```csharp
var diff = await client.Schema.DiffAsync(schema);

if (diff.Warnings is { Count: > 0 })
{
    foreach (var w in diff.Warnings)
        Console.WriteLine($"WARNING {w.TableName}.{w.ColumnName ?? "(table)"} [{w.Property}]: {w.Message}");

    // Decide: abort, or proceed with apply (warnings are not applied — only changes are).
    // A partitionKey / partitionFunction warning means the apply will be refused (400 PARTITION_KEY_FIXED).
}

Console.WriteLine($"Changes: {diff.Summary.TotalChanges} ({diff.Summary.SafeChanges} safe, {diff.Summary.DestructiveChanges} destructive)");
```

#### DiffSummary fields

`DiffSummary` is returned inside `SchemaDiffResult.Summary`:

| Field | Description |
|---|---|
| `TotalChanges` | `SafeChanges + DestructiveChanges` |
| `SafeChanges` | Non-destructive changes |
| `DestructiveChanges` | Destructive changes (DropColumn, DropTable) |
| `TablesCreated` | Count of `CreateTable` changes |
| `TablesDropped` | Count of `DropTable` changes |
| `ColumnsAdded` | Count of `AddColumn` changes |
| `ColumnsDropped` | Count of `DropColumn` changes |
| `ColumnsAltered` | Count of column-level alteration types (`UpdateColumnAutoIncrement`, type/nullable/references/default/description, rename, reorder, PK, …). |
| `PoliciesUpdated` | Count of `UpdatePolicy` changes |
| `DurabilitiesUpdated` | Count of `UpdateDurability` changes |
| `OptionsUpdated` | Count of `UpdatePartitionLevelSecurity` + `UpdateAuthorizationOptions` changes |
| `SettingsUpdated` | Count of `UpdateSettings` changes |

#### MigrationSource

`MigrationSource` is stored in each `MigrationHistoryEntry` and identifies what triggered the apply. (**BL-980, 0.4.0**) These five are the only values: `StartupApply` is gone (the start-time apply of a declared database is `DeclaredApply`, below), and a migration history naming it — or any other unknown source, or a number — is refused when it is read.

| Value | Meaning |
|---|---|
| `ApiApply` | Schema apply via REST API (`POST /schema/apply`). Primary source under the current model. |
| `ManualDdl` | Change applied directly to the catalog outside of schema apply (e.g. via Studio or direct DDL endpoint). |
| `Inference` | Change applied by inference (auto-create on first insert under `InferenceMode` `Inferred` or `Open`; a write that adds or widens a column). |
| `BranchMerge` | Change applied by merging a branch into the parent catalog. |
| `DeclaredApply` | The server applied the schema file a declared database names (`databases.<db>.schema`), at start (**BL-1388, 0.11.0**). |

### E) Schema JSON field reference (complete)

This section documents every field available in `aouda.schema.json` by type. All fields are optional except `type` on `ColumnDefinition`.

**Only these fields, spelled exactly** (**BL-1460, 0.14.0**). A member that is not listed here, or a listed one in another case (`Nullable`, `PartitionKey`), is refused by every reader —
`aouda plan`, `schema apply` / `diff`, the HTTP endpoints and the start-time apply — with `SCHEMA_UNKNOWN_MEMBER`, naming its JSON
pointer and the member meant. It used to be dropped without a word. The same holds inside named queries (`spec`, `params`, `count`, `orderByChoices`, `freshness`, and inside `spec` the query spec's members;
the retired top-level `table`, `where`, `select`, `selectExpr`, `joins`, `aggregates`, `groupBy`, `perKey`, `limitParam` and `offsetParam` are refused
`QUERY_FORM_RETIRED`), named mutations and expressions. `schemas/aouda-schema.v1.json` lists exactly these
members, for an editor's completion and squiggles.

A rule a table breaks on its own (a partition-key column that does not exist, a `references` to no table, …) refuses the **whole** document
at `schema apply` / `diff` with `400 INVALID_REQUEST`, nothing applied (**BL-1460, 0.14.0**); the notes below that say "schema apply records the change `Failed`"
describe the behaviour before that. A security member of the 0.14 access model is an unknown member (`SCHEMA_UNKNOWN_MEMBER`, **BL-1464, 0.16.0**).

#### SchemaDocument (root)

| Field | JSON key | Type | Required | Notes |
|---|---|---|---|---|
| `$schema` | `$schema` | `string` | No | JSON Schema URL for IDE validation. Use `"https://aoudadb.github.io/schemas/aouda-schema.v1.json"`: the address that serves the schema, and what `aouda schema export` writes (**Freeze-1, next train**; 0.20.x wrote `https://aouda.io/schema/v1.json`, which served nothing, BL-2204). The server reads the member as a hint for editors: any string is accepted, it is never fetched, and a file that names the old address loads as before. |
| `version` | `version` | `integer` | No | (**Freeze-1, next train**) The version of the document format: `1`, the only one. Absent means `1`; any other value (`0`, `2`, `"1"`, `1.5`, `null`) is refused with `SCHEMA_VERSION_UNSUPPORTED` naming the value found. `aouda schema export` and `GET …/schema/export` write it after `$schema`. A later 1.x reads every version from `1` up. |
| `database` | `database` | `string` | Yes (for diff/apply) | Target database name. Must match the `--database` / `AOUDA_DATABASE` value. |
| `tables` | `tables` | `object` | No | Map of table name → `TableDefinition`. Omit tables to leave them untouched. |
| `settings` | `settings` | `SchemaSettings` | No | Database-level settings. |
| `extends` | `extends` | `string` | No (overlay only) | Used in overlay files to identify the base file by name (e.g. `"aouda.schema.json"`). |

#### TableDefinition (entry in `tables`)

| Field | JSON key | Type | Default | Notes |
|---|---|---|---|---|
| `columns` | `columns` | `object` | None | Map of column name → `ColumnDefinition`. Required when creating a table. |
| `partitionKey` | `partitionKey` | `PartitionKeyEntry[]` | None | Ordered list of partition key columns. Omit for non-partitioned tables. |
| `clusterColumns` | `clusterColumns` | `string[]` | None | Ordered list of clustering column names. Each must be a column of this table: `Cluster column 'nope' in table 'orders' is not a column of the table.` (**BL-1460, 0.14.0**; it was dropped). |
| `policy` | `policy` | `TablePolicyDto` | None | Storage policy for this table. |
| `durability` | `durability` | `TableDurabilityDto` | None | Durability level (**Lead S26, 0.6.0**) and replication settings for this table. |
| `culture` | `culture` | `string` | None | IETF culture tag for locale-aware parsing (e.g. `"en-US"`). Null/omit = ISO defaults. |
| `description` | `description` | `string` | None | (**0.15.0**; **0.14.0 refused it** with `SCHEMA_UNKNOWN_MEMBER`) A note on the table: **documentation in the schema file only**. It is checked for shape and then dropped: not stored in the catalog, not diffed, not exported by `aouda schema export`, and never a change in `aouda plan` or a schema apply. Adding, changing or removing one is not drift and needs no migration. It is a member of a table in a schema file only: an **overlay** file still refuses it. (A *column's* `description` is the opposite: stored, diffed, and a change to it is a schema change.) |

#### ColumnDefinition (entry in `columns`)

| Field | JSON key | Type | Default | Notes |
|---|---|---|---|---|
| `type` | `type` | `string` | **Required** | Column data type. See valid values below, including the six [array types](array-columns.md) (**BL-035, 0.9.0**), which never change type. May be changed in place (P36): Tier 1 widens instantly; Tier 2 validates then rewrites. |
| `primaryKey` | `primaryKey` | `int` | None | Ordinal position in composite primary key (1-based). Omit if not a PK column. Membership is changeable via apply. |
| `autoIncrement` | `autoIncrement` | `bool` | `false` | Auto-increment identity column. Only valid on integer columns (`Byte`, `Int16`–`Int64`, `UInt16`–`UInt64`): another type is refused when the document is read, so at `plan`, at a dry run and at the apply, with `Cannot enable autoIncrement on column … (integer types only).` (**Freeze-1, next train**; a document and the embedded API made such a column, which only `ALTER` and `POST …/tables` refused). Allowed values: `true`, `false`. On ordinary insert, `0` or an absent cell (the column left out of the row) auto-generates (**Lead S12, 0.6.0**; it was `400 Missing required column`, BL-429); a named-mutation `values` template may leave it out too, but a bound parameter left out of a call is not a request — see [Named queries](named-queries.md#batch-insert-batchparam) and [HTTP API insert](../reference/http-api.md#post-apidatabasesdbtablesnamerows). |
| `nullable` | `nullable` | `bool` | `false` | Whether the column accepts null values. Allowed values: `true`, `false`. |
| `references` | `references` | `string` | None | Foreign key reference in `"table.column"` format. |
| ~~`encoder`~~ | — | — | — | Removed (**BL-768, 0.3.0**): it named an encoder preference that changed nothing once columns chose an encoding per vector. A schema file that still carries it applies; the key is ignored, as any unknown key is. |
| `default` | `default` | `string` | None | Invariant string literal default for the column type. Does not rewrite already-written pages when changed. |
| `description` | `description` | `string` | None | Human-readable column description (metadata only). |
| `holds` | `holds` | `string` | None | `"principal"`: the column holds a principal id of the database's governing auth database. **Metadata only** — nothing is checked, refused or cascaded because of it. Only on a `Guid` column, never with `references`. See [A column that holds a principal](#a-column-that-holds-a-principal). |
| `derived` | `derived` | object | None | Write-time compute: a `ScalarExprNode` **or** `{ "identity": "subject" }` (P43). An operand the written row omits reads as that column's configured default — the value the row is stored with (up to 0.17.1 it read null: `v + x` over an omitted `x DEFAULT 5` stored null, and a NOT NULL derived column refused the write). Identity columns may be PK / partition key / unique. They cannot be named-mutation `values` / `set` targets. User JWT omit stamps; user JWT supply → `TRANSFORM_DERIVED_READONLY`; service omit → `IDENTITY_STAMP_REQUIRED`. |
| `precision` | `precision` | `int` | None | With `scale`, on `"type": "Decimal"` only: declares `Decimal(p,s)`: **1–38** digits, stored as a scaled 64-bit integer up to 18 and a 128-bit one above (it was 1–18). See below (**ColumnarCore S13, 0.2.0**). (**LoadSpeed S13, 0.4.0**) Required on every `Decimal` column. |
| `scale` | `scale` | `int` | None | Digits after the decimal point of a `Decimal(p,s)` column: 0 to the smaller of `precision` and 18. |
| `drives` | `drives` | `string` | None | (**ADR 0072, 0.14.0**) On `"type": "Expression"` only: the column of the same table this formula column drives. See [Formulas](formulas.md#the-column). |

Valid `type` values: `Int32`, `Int64`, `Int16`, `UInt16`, `UInt32`, `UInt64`, `Bool`, `Byte`, `Float32`, `Double`, `Decimal`, `String`, `Timestamp`, `Date`, `Guid`.

#### A column that holds a principal

A business column that holds an account's id — an order's `createdBy`, a user profile's `principalId` —
can say so: `"holds": "principal"` on a `Guid` column means *this column holds a principal id of the database's governing auth
database*. Clients read it from the table's column info (`GET …/tables/{name}`, `…/schema`: `"holds": "principal"`), so a tool can show
an account where it would show a bare Guid.

```json
"orders": {
  "columns": {
    "id":        { "type": "Int64", "primaryKey": 1 },
    "createdBy": { "type": "Guid", "holds": "principal" }
  }
}
```

It is **metadata only**, and that is the whole rule:

- **No check on write.** An insert, update, upsert or bulk load stores any Guid in the column, including one that names no principal.
- **Never blocks, never cascades.** Deleting a principal is never refused because rows name it, and no row changes when it goes: the rows
  keep the id. This is the difference from [`references`](insert-transforms.md#unique-and-references), which enforces RESTRICT; the two
  cannot be declared on one column.
- **No target to name.** A database has exactly one governing auth database, so the marker names none.

The rules: the value is `principal`, spelled exactly; the column is a `Guid`; it has no `references`. A document that breaks one is
refused at plan and at apply with `400 SCHEMA_HOLDS_INVALID`, naming the column, and so is a `PATCH …/columns/{column}` that would change
a marked column's type or give it a `references` — drop the marker first.

A `derived: { "identity": "subject" }` column stamps the writer's principal id, so it holds one **without** the marker: its column info
answers `"holds": "principal"` whether it is a `String` or a `Guid`. You may also declare the marker on it (a `Guid` one); `aouda schema
export` writes the marker only where it was declared, so either way the export plans again with no change.

Adding or dropping the marker is one `UpdateColumnHolds` change. It is stored in the catalog (data-directory format 28).

A type is spelled by its **name** and nothing else: `"Int32"`, and on `POST …/tables` and `POST …/columns`
also `"int32"` (a name matches without regard to case; an array type is spelled exactly). A number (`"7"`) or a list
(`"Int32, Double"`) is refused as an unknown type; it used to create a `Timestamp` or a `Byte` column. **Two names are reserved** and
refused on every path that declares a type (a schema document, `POST …/tables`, `POST …/columns`, a type change, the declaration file,
a materialized query's computed output, a `cast`), in any case:

| Name | Refused with | Use instead |
|---|---|---|
| `Json` | *Type 'Json' is reserved and not yet built (ADR 0077 D-8): store JSON text in a String column; a list of numbers or strings is an array type — Double[], Float32[], Int32[], Int64[], Byte[] or String[].* | a `String` column for the text, or an [array type](array-columns.md) for a list |
| `ZonedTimestamp` | *Type 'ZonedTimestamp' is reserved and not yet built (ADR 0077 D-9): store the instant in a Timestamp column and the IANA zone in a String column.* | a `Timestamp` column for the instant and a `String` column for the zone (`"Europe/Copenhagen"`) |

In a schema document the refusal names the column: *Column 'c' of table 't': Type 'Json' is reserved …*. A `Timestamp` is always an
instant; both names are held for later releases and no column of them can exist now.

(**ADR 0072, 0.14.0**) And `Expression`, a [formula column](formulas.md#the-column), which names the column it drives in `drives`
and must say `"nullable": true`: `"formula": { "type": "Expression", "nullable": true, "drives": "value" }`. A document that leaves out
`nullable` (or says `false`) is refused `400 FORMULA_COLUMN_INVALID` (*Expression column 'pnl.formula' must be nullable*); the other rules of
the column are on [Formulas](formulas.md#the-column). A seed row gives an Expression column its formula as a JSON object (or a string
holding one); its driven value must then be null or absent.

(**BL-035, 0.9.0**) And the six [array types](array-columns.md), spelled exactly: `Double[]`, `Float32[]`, `Int32[]`, `Int64[]`, `Byte[]`, `String[]`.
An array column cannot be a key, an index or a rule, a non-nullable one is allowed at create, and one added to an existing table is
nullable (the rows that were there read null; `schema apply` refuses a non-nullable one, `POST …/columns` adds it nullable): see [Array columns](array-columns.md#declaring-an-array-column).

#### `Decimal(p,s)`: a decimal stored as a scaled integer (**ColumnarCore S13, 0.2.0**)

A `Decimal` column declares `precision` (total digits, 1–38; it was 1–18) and `scale` (digits after the point, 0 to the smaller of `precision` and 18):

```json
"Price": { "type": "Decimal", "precision": 18, "scale": 2 }
```

A declared decimal of up to 18 digits is stored, logged, compared, aggregated and encoded as a **64-bit integer scaled by 10^scale**
(`123.45` is stored as `12345`) — as ClickHouse's and DuckDB's `Decimal(18,2)` are. It is 8 bytes instead of 16, its
pages encode like an `Int64`, and filters, sorts, keys, `min` / `max` / `sum` run as integer operations.

**A decimal of 19 to 38 digits** (`Decimal(38,4)` holds a notional of up to 34 integer digits) is the same
type with a **128-bit** scaled integer: the declared precision picks the width, and a client never has to. It costs 16 bytes a value in
memory (see [Sizing](sizing.md#wide-decimals)), its pages narrow to the 64-bit form when every value of a vector fits it, and it
filters, sorts, groups and aggregates exactly like the 64-bit one, with values compared by value across scales (`1.5` equals `1.50`).
A wide decimal is not a key: it cannot be a **primary-key, unique, cluster or partition** column, an array element, or the source
or target of a type change, and a column of it declared in one of those roles is refused *Column 'x': a Decimal(p,s) column with p > 18
cannot be a primary-key, unique, cluster or partition column; use Decimal(18,s) or a String.* A `group.by`, `distinct`, `orderBy`,
join key or paging cursor of a wide decimal in a **query** is fine; a [materialized query](materialized.md) that would key its own
result by one is refused (`QUERY_SHAPE_NOT_MAINTAINABLE`).

**`Decimal(p,s)` is the only decimal type** (**LoadSpeed S13, 0.4.0; breaking**). Up to 0.3.x a `Decimal` column
could leave out `precision` and `scale` and was then a 128-bit `System.Decimal` with any scale per value; that type is
retired:

- `"type": "Decimal"` without `precision` and `scale` — in a schema document, `POST …/tables` or
  `POST …/tables/{t}/columns` — is refused with `400`: *A Decimal column declares its precision and scale (Decimal(p,s),
  1 ≤ p ≤ 38, 0 ≤ s ≤ min(p, 18)); the undeclared Decimal is retired.* A precision above 38 is refused: *Decimal precision
  above 38 is not supported (got N).* (the limit was 18. A value that needs more than 38 digits belongs in a
  `Double` or a `String` column.) A precision below 1 is *Decimal precision must be between 1 and 38 (got N).*, and a scale outside 0 to
  `min(precision, 18)` is *Decimal scale must be between 0 and 18 and at most the precision P (got N).*
- Where a type is named by a string alone, with no `precision` / `scale` beside it — a materialized query's computed
  output `type` and `cast(x, …)`'s target type — spell it `"Decimal(p,s)"`, e.g. `"Decimal(18,6)"`. Plain `"Decimal"`
  there is refused the same way.
- A C# `decimal` property declares its column with `[AoudaDecimal(p, s)]` (namespace `Aouda.Abstractions.Attributes`),
  e.g. `[AoudaDecimal(18, 6)] public decimal Price { get; set; }`. Without it, `CreateTableAsync<T>()` and the embedded
  engine refuse the type with a message naming the property. A table created implicitly from its first inserted row no
  longer infers a column from a C# `decimal` value: create the table with a `Decimal(p,s)` column first. (A JSON number
  with a fraction already inferred `Double` there.)
- A data directory whose catalog names a column of the old type (type 13), or that holds a segment, WAL record or cold
  page of it, is refused when the database opens, naming the column: *… has type 13, the undeclared 128-bit Decimal
  retired by LoadSpeed S13; this build has no reader for it … Export the data with the build that wrote it.* There is no
  migration: export with the old build, declare the column `Decimal(p,s)`, and load it into a new database.

| | Declared `Decimal(p,s)` |
|---|---|
| Writing `10` | means `10.00` (every value is its decimal value, whatever JSON or frame kind carries it) |
| More decimal places than `scale` | refused (`400`), except trailing zeros: `1.50` into scale 1 is `1.5` |
| More than `p − s` integer digits | refused (`400`) |
| Derived columns / computed outputs | computed as decimals, then rounded half away from zero to the scale |
| Reading | a decimal with exactly `scale` places (`10.50`, not `10.5`). In a JSON answer it is a **string** at its scale, `"10.50"`, never a number, and an answer's `types` names it `Decimal(p,s)` (`Decimal(18,2)`); a column's details report `Decimal` with `precision` / `scale` |
| Filters | exact: `> 10.555` on scale 2 is `> 10.55`, `= 10.555` matches nothing. Values are compared by value across both widths and every scale (`1.5` equals `1.50`). A literal in a request is a JSON number or a string of the same digits |
| `sum` | **`Decimal(38,s)`** whatever the column's precision, exact in any order. A total of 38 digits or more (an absolute value of 10^38 or more, scaled) is `400 QUERY_AGGREGATE_OVERFLOW` naming the aggregate, never a wrap. In a materialized query the `sum` result column is the same `Decimal(38,s)` and is checked at every fold: *A Decimal sum does not fit Decimal(38,s).* A running total that passes 10^38 on its way back to a smaller answer is refused there and answered by a query. Before this train it answered the source column's `Decimal(18,s)`, bounded at 10^18 (LoadSpeed S13, 0.4.0) |
| `min`, `max`, `first`, `last`, `pick`, `percentileDisc` | the column's own type `Decimal(p,s)`, exact |
| `avg`, `stddev`, `median`, `percentile` | `Double` (an exact average is `sum` over `count`, with a `cast` to a `Decimal(p,s)`) |
| `countDistinct` | `Int64`, by value |

A column cannot be changed to or from `Decimal(p,s)`, nor to another precision or scale (not `Decimal(18,s)` to `Decimal(38,s)` either),
in place: add a new column and copy. A `Decimal(p,s)` column cannot be a partition key. Schema export writes the declaration back, so an exported
schema diffs to nothing.

**Expressions over decimals are exact** (**LoadSpeed S13, 0.4.0**) — in a derived column, a materialized query's
computed output, a `SET` expression and a query's computed `select` item:

| Expression | Result |
|---|---|
| `a + b`, `a - b` | at the larger of the two scales |
| `a * b` | at the sum of the scales; above 18 places, rounded half away from zero to 18. `Decimal(18,4) × Int64` is `Decimal(38,4)`, the product never loses a digit |
| `a / b` | at scale max(6, scale of `a`, scale of `b`), rounded half away from zero (at most 18) |
| A fractional literal | keeps the scale it is written with: `0.005` is scale 3 |
| `round(x, n)` | scale `n` |
| `roundTo(x, step)` | the larger of the two scales |
| `cast(x, "Decimal(p,s)")` | rounded half away from zero to scale `s` |
| An integer `SUM / COUNT` in a computed output | 6 places |
| Any of these with a `Double` or `Float32` operand | `Double` — `round` / `roundTo` of a `Double` stay `Double` |
| `min`, `max`, `abs` | (**ADR 0072, 0.14.0**) widen like arithmetic |
| `eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `and`, `or`, `not` | (**ADR 0072, 0.14.0**) Bool |
| `if(c, a, b)` | (**ADR 0072, 0.14.0**) the type of `a` and `b` when they agree; otherwise no type is inferred |

**Every computed decimal is `Decimal(38, s′)`**, `s′` the scale in the table, whatever the precisions of its
operands, so a client never predicts a width: the answer's `types` says `Decimal(38,4)`, and the value is a string at that scale. (A
bare column and a `cast` to `Decimal(p,s)` keep their own `p`.) It is computed exactly and rounded once, half away from zero, to `s′`.
A result of 38 digits or more (`|value × 10^s′| ≥ 10^38`) is an error, never a wrapped value and never a silent `Double`: **null** in a
query (an error in a row is null), `400 EXPRESSION_OVERFLOW` in a write's `SET`, derived column or formula. A computed value stored in a
`Decimal(p,s)` column is then rounded half away from zero to that column's scale, or refused if it does not fit its `p` (table above).

**Common mistake:** Using `"Integer"`, `"Long"`, `"Float"`, or `"DateTime"` as type names — these are not valid. Use `Int32`, `Int64`, `Float32`, and `Timestamp` respectively.

**Declaring the column for a C# enum.** A C# enum binds to its **underlying** integral type, which
is `Int32` unless the enum says otherwise — so `enum RoomType { Direct, Group, Public }` needs
`"type": "Int32"`, not `"Byte"`, however small its values are. Declaring `Byte` there leaves the
schema and the model permanently disagreeing: a typed insert of a value that does not fit the column is the
server's refusal rather than a silent narrowing, and nothing migrates the column on its own. Either declare `Int32`, or give the enum a `: byte` base. Full mapping table and the
reasoning: [Getting started § how a C# property becomes a column
type](../getting-started/index.md#how-a-c-property-becomes-a-column-type).


#### PartitionKeyEntry (entry in `partitionKey`)

| Field | JSON key | Type | Required | Notes |
|---|---|---|---|---|
| `column` | `column` | `string` | Yes | Name of the partition key column. Must match a column in `columns`: (**BL-1199, 0.9.0**) a document whose entry names no column is refused `400 INVALID_REQUEST` ("Partition key column '…' in table '…' is not a column of the table."). Before, the entry was ignored, and a create made the table unpartitioned. |
| `function` | `function` | `string` | No | Partition function to apply to the column value. See valid values below. |

Valid `function` values: `TruncateToDay`, `TruncateToHour`, `TruncateToMinute`, `TruncateToWeek`, `TruncateToMonth`, `TruncateToYear`. Omit the `function` field (or use `"None"`) to use the column value as-is for routing.

**Common mistake:** Using `"Hash"` as a partition function — this is not a valid schema-file `function` value; the reader refuses it
with the list above (**BL-1460, 0.14.0**: the JSON Schema offered it and the reader accepted it until the apply refused it). Partition hashing for storage routing (XxHash64) is applied internally by the storage engine when `partitionStorage = "Shared"` or `"Auto"`. You do not need to, and cannot, configure it via the schema file.

**Example — time-partitioned table (partition by day):**

```json
{
  "events": {
    "columns": {
      "id":         { "type": "Int64", "primaryKey": 1, "autoIncrement": true },
      "ts":         { "type": "Timestamp" },
      "tenant_id":  { "type": "String" },
      "payload":    { "type": "String", "nullable": true }
    },
    "partitionKey": [
      { "column": "ts", "function": "TruncateToDay" }
    ],
    "clusterColumns": ["ts"],
    "policy": { "storageTemperature": "Auto" },
    "durability": { "level": "strict" }
  }
}
```

**Example — tenant-partitioned table (string key, no function):**

```json
{
  "orders": {
    "columns": {
      "id":         { "type": "Int64", "primaryKey": 1, "autoIncrement": true },
      "tenant_id":  { "type": "String" },
      "status":     { "type": "String" },
      "amount":     { "type": "Decimal", "precision": 18, "scale": 2 },
      "created_at": { "type": "Timestamp" }
    },
    "partitionKey": [
      { "column": "tenant_id" }
    ],
    "clusterColumns": ["created_at"],
    "policy": { "storageTemperature": "Auto" },
    "durability": { "level": "strict" }
  }
}
```

#### TablePolicyDto (value of `policy`)

| Field | JSON key | Type | Default | Notes |
|---|---|---|---|---|
| `storageTemperature` | `storageTemperature` | `string` | `"Auto"` | Storage temperature policy. Valid values: `"Auto"`, `"HotOnly"`, `"ColdPreferred"`. |

#### TableDurabilityDto (value of `durability`)

| Field | JSON key | Type | Default | Notes |
|---|---|---|---|---|
| `level` | `level` | `string` | `null` (inherit) | (**Lead S26, 0.6.0**) The table's durability level: `"strict"`, `"unlogged"` or `"memory"`; omitted or `null` = inherit the database's level. `"os"` is refused (a database level only); `"strict"` is refused unless the database has a WAL (`strict` or `os`; in an `os` database a `strict` table's writes are synced to the WAL up to each commit); a change to or from `"memory"` after the table exists is refused. A table created while its database is at `memory` records `memory`. See [Write Path Durability](write-durability.md#durability-levels-lead-s26-060). The retired `walEnabled` is a validation error naming `durability.level`. |
| `replicationFactor` | `replicationFactor` | `int` | `null` (inherit) | Replication factor. Note: changing this via schema apply is currently skipped by the apply engine (see `ApplyStatus.Skipped`). Allowed values: non-negative integer, or `null` (inherit database default). |

#### SchemaSettings (value of `settings`)

| Field | JSON key | Type | Notes |
|---|---|---|---|
| `durability` | `durability` | `SchemaSettingsDurability` | Database-level durability settings. |

#### SchemaSettingsDurability (value of `settings.durability`)

(**Lead S26, 0.6.0**) No durability level here: a database's level is set where the database is created (`durability` on
`POST /api/databases`, `databases.<db>.durability`, the embedded options) and read at every open. A `walEnabled` in
`settings.durability` is a schema validation error saying so. Export no longer writes `settings`.

| Field | JSON key | Type | Default | Notes |
|---|---|---|---|---|
| `replicationFactor` | `replicationFactor` | `int` | `null` (inherit) | Database-level replication factor. Informational in schema; not currently applied by the apply engine. Allowed values: non-negative integer, or `null` (inherit engine default). |

---

## 2.12 Scenario playbooks (minimum three)

### Scenario 1: Inference-first prototype -> declarative baseline

1. Use server `InferenceMode=Inferred` (or `Open`) in development (or HTTP DDL with `"schemaEvolution": "inferred"`, or the C# client's `AutoCreateSchema`).
2. Build and iterate with inferred table creation.
3. Export schema:
   - `dotnet aouda schema export --server http://localhost:5433 --database myapp --output aouda.schema.json`
4. Commit exported schema to git.
5. Switch production/shared environments to `InferenceMode=Off`, apply the file there: its tables are `declarative`, so no client or
   Studio changes their shape, and a write naming an unknown column is `409 SCHEMA_EVOLUTION_FORBIDDEN` (see [Schema evolution](#schema-evolution)).

Expected result:
- Teams keep prototyping speed early.
- Shared environments become controlled by reviewed schema intent.

### Scenario 2: Safe additive rollout

1. Add new table/column in `aouda.schema.json`.
2. Run `schema diff` and review plan in PR.
3. Apply without destructive flag.
4. Deploy app version using new schema.

Expected result:
- Additive changes apply with low risk.
- Existing binaries remain compatible during rollout window.

### Scenario 3: Expand -> deploy -> contract release

1. Keep old field/table in schema while adding new structure (expand).
2. Deploy application using new structure.
3. After old code is retired, remove legacy field/table.
4. First apply without destructive opt-in (expected skip), then approved apply with `--allow-destructive`.

Expected result:
- No accidental data-loss during mixed-version deployments.

### Scenario 5: Enable autoIncrement on an existing integer column

**Context:** You have a `customers` table where `id` was inserted manually. You want the server to manage auto-increment from now on without dropping and re-creating the column.

**Constraint:** Only integer types (`Int16`, `Int32`, `Int64`, `UInt16`, `UInt32`, `UInt64`, `Byte`) may have `autoIncrement: true`. The server enforces this; the Studio UI additionally hides the toggle for non-integer columns.

**Via schema file:**

1. In your `aouda.schema.json`, change the column from:
   ```json
   "id": { "type": "Int64", "primaryKey": 1 }
   ```
   to:
   ```json
   "id": { "type": "Int64", "primaryKey": 1, "autoIncrement": true }
   ```
2. Diff to verify the plan:
   ```bash
   dotnet aouda schema diff --server http://localhost:5433 --database commerce
   # Output: 1 column altered (UpdateColumnAutoIncrement: customers.id)
   ```
3. Apply (no `--allow-destructive` needed — this change is safe):
   ```bash
   dotnet aouda schema apply --server http://localhost:5433 --database commerce
   ```

**Via Studio UI:**

1. Open the table schema view for `customers`.
2. In the **Columns** table, click the `⋮` (actions menu) on the `id` row.
3. Click **Toggle AutoId**. The dialog shows the direction: "Manual → Auto".
4. Read the warning: "The counter will recover from the MAX existing value in this column on first insert."
5. Click **Apply**.

**Counter recovery behavior:**

The auto-increment counter does **not** start at 1. On first server-managed insert after enabling, `AutoIncrementService` reads the MAX existing value in the column and resumes from `MAX + 1`. This means existing manually-inserted IDs are never overwritten.

(**BL-2198, next train**) **An `autoIncrement` id is unique for the table's whole life**, as a PostgreSQL sequence or a SQL Server identity is: the server never hands out the same id twice — not after a restart, not after the row that held it was deleted, removed by `TRUNCATE`, left out or dropped below a [retention](retention.md) horizon, or only ever stored as a `tee`'s copy in another table. Ids may have **gaps**: an aborted write or a failed batch spends its ids, and the server reserves ids in blocks of 1,000 (a thousandth of a narrower type's range), so a crash can skip up to one block; a clean restart continues where the counter stopped. `TRUNCATE` does not restart the counter, and there is no reset. A replica promoted to primary, and a point-in-time restore, continue above every id the primary had reserved; an id handed out by a write the failover lost (one that never reached the replica) may be handed out again.

**Disabling autoIncrement:**

Set `autoIncrement: false` in the schema file and apply, or use the Studio toggle (direction will show "Auto → Manual"). After disabling, inserts must supply an explicit value for the column.

Expected result:
- `DiffSummary.ColumnsAltered === 1` in the apply response.
- Future inserts without an explicit `id` value use the server-managed counter.
- The `isAutoIncrement` badge appears on the column in Studio.

**When not to use the toggle:** for one-shot seed/reseed of reserved IDs while keeping the column autoIncrement, use **identity-insert** instead (`identityInsert: true` on insert or bulk-load) — see Scenario 6.

### Scenario 6: Seed reserved IDs without disabling autoIncrement

**Context:** `orders.id` is `autoIncrement: true`. You need to load historical rows with their original IDs (including `0`) and then continue generating new IDs above the seeded max — without flipping the column to Manual.

**Ordinary insert (small batches):**

```http
POST /api/databases/commerce/tables/orders/rows
Content-Type: application/json

{
  "database": "commerce",
  "table": "orders",
  "identityInsert": true,
  "columns": ["id", "status"],
  "data": [[1000, 0], ["seeded", "literal-zero"]]
}
```

The rows are column arrays (**Lead S12, 0.6.0**: `"rows": [{…}]` is refused `400 ROW_OBJECTS_UNSUPPORTED`; see the
[HTTP reference](../reference/http-api.md#column-arrays-the-write-body)).

**Bulk-load (large jobs):** set `options.identityInsert: true` on `:begin` and give every autoIncrement column on every appended row (not absent, not `null`). The counter advances only after a successful commit.

**Contrast with Scenario 5:**
| Approach | Schema change? | Counter bump | Best for |
|----------|----------------|--------------|----------|
| Identity-insert (BL-130/131) | No | After successful insert/commit to `max(inserted)` | Temporary seed/reseed |
| Toggle Auto→Manual (BL-126) | Yes | N/A (column no longer auto-generates) | Permanent manual ID ownership |

**Not the same as IDENTITY seed configuration:** custom *starting* counter values (seed/increment knobs) remain unimplemented (ADR 0013 — runtime MAX only). Identity-insert supplies *row values*; it does not configure a persistent seed.

### Scenario 4: Branch-based schema experiment

1. Create branch in database.
2. Apply schema changes on branch only.
3. Run branch-scoped query/insert tests.
4. Generate merge plan and review conflicts.
5. Merge (or force merge if approved) and delete branch.

Expected result:
- Parent schema/data remains stable until merge decision.

---

## 2.13 Operations and observability

- Use `schema diff` as primary pre-apply control signal.
- Treat migration history as applied-state audit trail:
  - timestamp, source, hash, and change list.
- Prefer `dryRun=true` or CLI dry-run in higher-risk environments.
- For branch workflows:
  - monitor branch count and branch lifecycle cleanup,
  - verify branch deletion cleanup for catalog/tables/WAL branch paths.
- Key operational checks:
  - `InferenceMode` and the databases' `schemaEvolution` are set intentionally per environment,
  - destructive applies are gated by process, not ad-hoc CLI usage,
  - schema history is reviewed as part of release diagnostics.

---

## 2.14 Troubleshooting by symptom

| Symptom | Likely cause | What to do |
|---|---|---|
| Insert fails with "table does not exist... InferenceMode is Off" | Inference disabled on server | Create via schema apply or direct DDL endpoint, or set `Aouda:Schema:InferenceMode` to `Inferred` |
| `409 SCHEMA_EVOLUTION_FORBIDDEN` on a table or column call, or on a write naming a column | The table is `declarative` (the default of a table created without a setting; every table a schema file declares): only schema apply changes its shape | Change the schema file and re-apply, or release the table: `PUT …/tables/{name}/options` with `{"schemaEvolution": "inferred"}` (`manage`) |
| A typed insert is `409 SCHEMA_EVOLUTION_FORBIDDEN` for a property the table lacks | The table is `declarative` and the row type has a property it does not | Add the column in the schema file, or release the table as above |
| An insert naming a new column is `403 AUTH_POLICY_DENIED` | The principal's `write` carries a `where`; adding or widening a column needs `write` without one | Grant `write` on the table without a condition, or add the column first |
| `409 BULK_LOAD_SCHEMA_CHANGED` at `:commit` | A column the job pinned at `:begin` changed type or was dropped meanwhile, or (**MemExact, MqConverge, next train**) the table's primary key changed (`details` is `table` alone; the message names both keys), or a column it pinned was made `unique`, given a `references`, a new `derived` expression or `autoIncrement`; nothing of the job is visible | Begin the load again |
| A typed insert is `400` for an array property the table lacks | A write adds scalar columns only | Add the array column first: `POST …/columns` or schema apply |
| `schema apply` reports skipped operations | Destructive changes present without opt-in | Re-run only after approval with `--allow-destructive` |
| `schema validate` returns drift | Desired file and runtime catalog differ | Run `schema diff`, then apply or reconcile |
| CLI says no schema file found | discovery path mismatch | run from repo root or pass `--file` |
| Branch merge returns conflict | parent and branch changed overlapping schema | resolve plan, re-run merge, or use force only with review |
| New column reads appear misaligned in old datasets | stale build or regression around add-column fixes | verify P7 add-column backfill tests and runtime version |

---

## 2.15 Verification ledger

| Claim | Verification type | Evidence |
|---|---|---|
| Declarative diff/apply/export/history endpoints are shipped | Code + integration tests | `SchemaController.cs`, `SchemaControllerIntegrationTests.cs` |
| .NET CLI schema commands work for diff/apply/export/validate/history | Code + unit tests | `Program.cs`, `SchemaCommandHandlerTests.cs` |
| C# client wrappers exist for diff/apply/export/history | Code + unit tests | `ISchemaOperations.cs`, `SchemaOperations.cs`, `SchemaApiTests.cs` |
| Destructive guard defaults to opt-in behavior | Code | `SchemaApplyEngine.cs`, `SchemaCommandHandler.cs` |
| Add-column no-rewrite + alignment behavior is implemented | ADR + report + tests | ADR 0018, `BL025-Fix2-AddColumnColdBackfill-Report.md`, `ColdColumnBackfillTests.cs` |
| Branch schema lifecycle and COW sharing are implemented | Task reports + tests | F.2/F.3/F.4 reports, branch test suites |
| `UpdateColumnAutoIncrement` toggle is a first-class schema change | Code + tests | `AutoIncrementService.cs`, `SchemaDiffEngine.cs`, `SchemaDiffEngineTests.cs`, `AutoIncrementServiceTests.cs`, BL-126 |

---

## 2.16 Test coverage matrix

| Area | Tests | Coverage depth |
|---|---|---|
| Schema diff engine | `SchemaDiffEngineTests.cs` | change classification, summary, comparison behavior, `UpdateColumnAutoIncrement` detection |
| Schema apply engine | `SchemaApplyEngineTests.cs` | destructive handling, dry-run, execution outcomes |
| AutoIncrement toggle | `AutoIncrementServiceTests.cs` | counter invalidation on toggle, integer-type enforcement |
| Schema REST endpoints | `SchemaControllerIntegrationTests.cs` | 200/400/404 paths, apply/history behavior |
| C# schema API client | `SchemaApiTests.cs` | endpoint path mapping and response contracts |
| CLI schema command handling | `SchemaCommandHandlerTests.cs` | command behavior, exit semantics, output modes |
| Add-column cold backfill | `ColdColumnBackfillTests.cs` | aligned page creation, idempotence, recovery |
| Branch lifecycle | `BranchCatalogTests.cs`, `BranchMergeTests.cs`, `BranchSegmentSharingTests.cs` | branch create/diff/merge/isolation/COW/read-through |

---

## 2.17 Testing gaps and proposed tests

- Add explicit integration tests for schema apply + branch merge interaction in one workflow.
- Add end-to-end tests for auth metadata fields inside declarative schema apply/diff/export paths.
- Add regression test ensuring .NET CLI seed command remains intentionally stubbed until endpoint wiring lands (to avoid silent behavior changes).
- Add performance tests around large schema plans and large history pages.

---

## 2.18 Known gaps and undone work

- The declarative DDL lock covers only tables that schema apply created. A table HTTP DDL created and an apply later extended stays
  open to HTTP DDL.
- No HTTP `/schema/validate` endpoint (validate is currently a CLI composition over diff).
- The .NET CLI has no `schema seed` command (**Freeze-1, next train**); the server `schema/seed` endpoint is the way.
- C# high-level schema interface does not yet include seed and branch convenience wrappers.
- IDENTITY seed configuration (starting value / increment knobs for the auto-increment counter) is not yet exposed; the counter recovers from `MAX(column) + 1` on first use, and (**BL-2198, next train**) never below an id it handed out before (ADR 0013, amended: an id is unique for the table's life; ids may have gaps). **Supplying explicit IDs** without a schema flip is available via identity-insert (BL-130 ordinary insert; BL-131 bulk-load) — do not confuse that with IDENTITY seed configuration.
- Table `partitionKey` / `clusterColumns` / column `partitionFunction` evolution, non-PK `unique` constraints, declarative `PkUniquenessMode`, and a vector column's type or declaration changes remain out of scope (see engine `docs/BACKLOG.md` BL-148+ / P36 overview §12).
- Imperative `PATCH …/columns/{c}` does not yet carry `default` / `description` / PK (use declarative apply or Studio’s schema-apply dialogs).

---

## 2.19 References

### ADRs

- `docs/decisions/0018-alter-add-column-no-backfill.md`
- `docs/decisions/0019-declarative-schema-management.md`

### Task/report evidence

- `docs/tasks/P4/P4-EpicA-Task3-SchemaManagementApi-Report.md`
- `docs/tasks/P7/BL025-Fix2-AddColumnColdBackfill-Report.md`
- `docs/tasks/P8/P8-DeclarativeSchemaManagement-Tasks.md`
- `docs/tasks/P8/P8-EpicC-Task4-RestApiEndpoints-Report.md`
- `docs/tasks/P8/P8-EpicF-Task2-CatalogLevelBranchIsolation-Report.md`
- `docs/tasks/P8/P8-EpicF-Task3-BranchDiffAndMerge-Report.md`
- `docs/tasks/P8/P8-EpicF-Task4-CopyOnWriteSegmentSharing-Report.md`
- `docs/tasks/P14/P14-TaskC1-TableSchemaExtension.md`

### Core implementation and tests

- `src/Aouda.Server/Controllers/SchemaController.cs`
- `src/Aouda.Server/Controllers/TablesController.cs`
- `src/Aouda.Server/Controllers/BranchController.cs`
- `src/Aouda.Cli/Program.cs`
- `src/Aouda.Cli/Commands/SchemaCommandHandler.cs`
- `src/Aouda.Client/SchemaOperations.cs`
- `src/Aouda.Engine.Schema/Diff/SchemaDiffEngine.cs`
- `src/Aouda.Engine.Schema/Apply/SchemaApplyEngine.cs`
- `src/Aouda.Engine.Schema/Export/SchemaExporter.cs`
- `tests/Aouda.Server.Tests/SchemaControllerIntegrationTests.cs`
- `tests/Aouda.Cli.Tests/SchemaCommandHandlerTests.cs`
- `tests/Aouda.Client.Tests/Schema/SchemaApiTests.cs`
- `tests/Aouda.Engine.Storage.Tests/ColdColumnBackfillTests.cs`

---

## 2.20 What is missing from this document? (meta completeness)

- Full per-field schema JSON reference examples for every advanced table option are still split across ADR/task docs; a dedicated reference appendix could centralize these.
- TypeScript client library parity details live cross-repo and should be mirrored here once a unified capability table across repos is maintained.
- A dedicated "schema + auth lifecycle" deep-dive doc may be warranted as P14+ authorization workflows expand.

