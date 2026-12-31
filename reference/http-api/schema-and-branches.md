---
title: "HTTP API: schema, branches and seed"
parent: "HTTP API"
grand_parent: "Reference"
nav_order: 5
---

Part of the [HTTP API reference](../http-api.md): Schema apply and export, branches, and the schema seed.

### Schema and branches

`apply` and the branch create, delete and merge need `manage` on the database; `diff`, `export` and the list, get and diff of branches need `read` on
`<db>/table/*` (a statement that names one table does not cover it); a branch query needs `read` on the table, a branch insert `write` on `<db>/table/*`.

#### `POST /api/databases/{db}/schema/apply`

(**BL-1178, 0.9.0**) A document that would leave a table with no columns is `400 INVALID_REQUEST`. The message says nothing
was applied and names the table. That includes `dryRun: true`. Nothing in the document is applied. Dropping the table is not this
refusal. Dropping every old column and adding one new column is allowed when `allowDestructive` is true. Only a table whose
columns the document adds, drops or renames is judged: a table that already has no columns and
that the document leaves alone (an edge table created with no property column through the .NET engine API) no longer fails the
apply. Before, such a table made every apply on its database `400 INVALID_REQUEST`.

**The body is read strictly** (**BL-1460, 0.14.0**). The body is `{ "schema": { … }, "options": { "allowDestructive": false,
"dryRun": false } }` and nothing else; `options` and both flags are optional, and a flag is `true` or `false` (a string is refused).
In the document, a member the schema format does not have, or a known member in another case, is refused, never ignored:
`400 SCHEMA_UNKNOWN_MEMBER`, every such member named with its JSON pointer and, when one is close, the member meant:

```json
{ "error": "Invalid schema: unknown member 'nulable' at /tables/orders/columns/status; did you mean 'nullable'?", "code": "SCHEMA_UNKNOWN_MEMBER" }
```

Before, the member was dropped (`"nulable": true` made a non-nullable column; a misspelt `"dryrun"` applied for real). A security member of the
0.14 access model is an unknown member (**BL-1464, 0.16.0**).

**Document-level errors refuse the whole document** (**BL-1460, 0.14.0**). The checks that need no catalog run first, with the
server's named-query ceilings: partition and `pkUniqueness` values, column defaults, the shape and ceilings of named queries and mutations, and the
document rules (column types, a `partitionKey` or `clusterColumns` entry that is not a column of the table, …). Any of them is
`400 INVALID_REQUEST` naming each `<JSON pointer>: <reason>`, and **nothing is applied**, `dryRun` or not. Before, the valid tables beside
the error were created and the bad one came back as a `Failed` entry in a `200`. What needs the catalog (a named query that names a
missing column, a reference to another table) is still found per change during the apply.

A table of the document whose `columns` hold two names equal without case (`Region` and `region`) is a
document-level error (`400 INVALID_REQUEST`, nothing applied, `dryRun` too); adding a column whose name the live table holds in another
case is that change's failed entry (`COLUMN_EXISTS`'s message).

**The response names its enums**. Each of `result.entries` is `{ "changeType", "tableName", "columnName",
"status", "reason" }`; `changeType` is the change's name (`"AddColumn"`, `"UpdatePkUniqueness"`, … — the names `schema/diff` answers as a
change's `type`), and `status` is `"Applied"`, `"Skipped"`, `"Failed"` or, in a dry run, `"Planned"`. `result.summary` counts them
(`totalChanges`, `applied`, `skipped`, `failed`, `planned`); `historyId` is the migration recorded, or `null`.

```json
{ "result": { "entries": [ { "changeType": "AddColumn", "tableName": "orders", "columnName": "note", "status": "Applied", "reason": null } ],
              "summary": { "totalChanges": 1, "applied": 1, "skipped": 0, "failed": 0, "planned": 0 } },
  "historyId": 7, "warnings": null }
```

`GET …/schema/history?limit=&offset=` answers the recorded migrations, newest first: `{ "id", "timestamp", "source", "schemaHash",
"changes", "appliedBy" }`, `source` one of `"ApiApply"`, `"ManualDdl"`, `"Inference"`, `"BranchMerge"`, `"DeclaredApply"` (the [migration sources](../../guides/schema.md#migrationsource)), and each change `{ "changeType", "tableName",
"columnName", "status", "reason" }` by the same names. Before, the apply's `changeType` and `status`, a diff change's `type` and the
history's `source` were the enums' integers (`"status": 2` for a failed entry); a client that read those numbers reads names now.

`GET …/schema/export` writes the document as `schema apply` reads it: no `null` members (it used to write `"or": null` in a `where`),
so an export applies back as no change.

#### `POST /api/databases/{db}/schema/diff`

The body is the `SchemaDocument` alone, read as strictly as by `schema/apply` (**BL-1460, 0.14.0**): an unknown or wrong-case member is
`SCHEMA_UNKNOWN_MEMBER`, and a document-level error is `INVALID_REQUEST` before any plan is
computed, so a diff never shows a plan for a document `schema/apply` would refuse whole. (A named query that names a missing column is
found only by the apply, against the catalog.) `?format=markdown` answers the plan as text. A changed named query or mutation is
`UpdateNamedQuery` / `UpdateNamedMutation`. `?access` and the members of the removed access-surface diff are refused `400 INVALID_REQUEST`
(**BL-1464, 0.16.0**).

#### Branch routes

(**BL-1209, 0.9.0**) A branch name is one segment of 1–64 ASCII letters, digits, or hyphens, not `main` and not a Windows device name. `/`, `\`, `..`, a drive, a rooted name, a trailing dot or space, and `_` are refused. Every branch route answers `400 INVALID_REQUEST` and writes nothing.

#### `POST /api/databases/{db}/branches`

Create a branch of the database as it is now. The body is `{ "name", "from" }`; `from` is optional and only `"main"` is accepted.
**`201`** answers the branch (`name`, `from`, `createdAt`, `diff`).

**What a new branch holds**. The create takes one cut of the database under its commit fence, as a backup
does: every write the database acknowledged before the request is in the branch whole — rows still in the write buffer included, and
both halves of an update — and a write that races the create is in it whole or not at all. Before, a branch was made from a catalog
snapshot alone and lacked every buffered row, both versions of a flushed row whose update was buffered, and could name a segment
already deleted (BL-1713). A create is therefore the catalog plus a copy of the database's buffered rows, not metadata only; the copy
is written into the branch's own directory and moved into its own segments when the branch is first used.

One kind of table is not copied: a table at durability `memory` is **empty** in the branch, as after a restore (its rows end with the
process). An **edge table** is copied whole — its buffered edges and its buffered ordinary rows — and so are buffered vectors: the create seals the database's edge and vector buffers into segments, as a backup does, so the branch
inherits them (an earlier draft of this release left an edge table's buffered edges and rows out).

**A branch writes over what it inherited**. An `UPDATE`, a `DELETE`, an insert of a keyed table and
an edge delete on a branch apply to the rows the branch inherited from the database, in a cold segment too; the database's rows are
not changed (copy on write). Before, every such write over a row the branch inherited in a cold segment — an edge table's sealed
edges included — failed with `500`. A branch's vector search finds the vectors the database had at the create ( it found none of the sealed ones).

**A branch keeps the values of its create**. What the database rewrites in its stored rows after the
create — a derived column's changed expression recomputed over its rows, a column's stored pages rewritten for a new type — does not
reach the branch: the branch reads every segment it inherited as it was at the create, and the database keeps those files while a
branch still reads them (disk the database frees only once the branch is deleted). Before, the branch read the database's rewritten
values under its own older schema, with no error, and a column the branch then added or recomputed froze them into the branch's own
copy.

**A failed create leaves nothing**. The branch is listed only once its files are whole: a create that fails,
or a server that crashes inside one, leaves no branch of that name, and a create of the name succeeds afterwards. A leftover
directory of the same name is removed by the next create rather than reused. Before, a crash inside a create left a listed branch
that opened with no tables and could be neither deleted nor created again.

| Status | Code | When |
|--------|------|------|
| `409` | `BRANCH_EXISTS` | The name is taken (without regard to case), being deleted, or being created by another request |
| `409` | `BRANCH_BUSY` | The create could not take its cut now: a backup is capturing the branch set; or a flush still running in the database (an edge or vector flush included), an edge or vector buffer that could not be sealed (the message names the table, and the `remedy` says that a flush which keeps failing is settled only by a restart of the database), an open write, the cut past the few seconds the commit fence may stay closed, or segment retirements that kept moving. The message names which, and the `remedy` names a backup only when one held it. Nothing was changed; no `Retry-After` — retry the create |
| `500` | `BRANCH_SET_DAMAGED` | The database's branch list or branch segment references file is damaged; the message names it. No retry helps: restore the file from a backup or repair it. Every branch route answers the same |

#### `POST /api/databases/{db}/branches/{name}/diff`

The body is empty (`{}`); the answer is structural.

#### `POST /api/databases/{db}/branches/{name}/query`

Query a branch with a [query spec](databases-and-queries.md#post-apidatabasesdbquery). The body is a `QuerySpec` (`database` is required and must equal the path's; any other member is `400 REQUEST_MEMBER_UNKNOWN`; names are exact), held to the **`Branch`** restriction: **one source** (no `joins`) and only `where`, `select`, `orderBy` and the page (`offset`, `limit`, `after`) and `params` — a `group`, `having`, `distinct` or `joins` is `400 QUERY_STAGE_INVALID` naming the stage ([Restrictions per surface](databases-and-queries.md#restrictions-per-surface)). A branch answers a page like any other read: `limit` defaults to 1 000, so a read of a whole branch pages with `orderBy` and `after` (a branch of a table with a `Strict` primary key pages with `after`; any other pages with `offset`). A cursor is the branch's own: it is not `POST …/query`'s, nor another branch's.

<!-- golden: branch-query -->
```json
{
  "database": "shop",
  "from": { "table": "regions" },
  "orderBy": [ { "expr": { "type": "colRef", "col": "id" } } ],
  "limit": 2
}
```

`200` is the [answer of `POST …/query`](databases-and-queries.md#the-answer): `columns`, `types`, `data`, `rowCount`, `nextCursor`, `stats`, `token`. The body has no `clrType`.

<!-- golden: branch-query -->
```json
{
  "columns": ["id", "name"],
  "types": ["Int64", "String"],
  "data": [[1, 2], ["North", "South"]],
  "rowCount": 2,
  "nextCursor": "<cursor>"
}
```

The caller is authorized for `read` on that table of the **parent** (a branch is not a resource of its own), then the rows are filtered as a `/query` of the same table: the row condition, and the embargo cutoff on a base table. A table that requires a partition-key filter is `400 PARTITION_FILTER_REQUIRED` unless the spec's own `where` (or the source's `filter`) has `eq` / `in` on every partition-key column, or the source sets `crossPartitionAccess` (`from.crossPartitionAccess`), as on `/query`: the row condition scopes the rows and does not count. A branch table whose partition key, or whether a key filter is required, differs from the live table's is `403 AUTH_POLICY_DENIED` with remedy `none`, and nothing is scanned: a guard turned on after the branch was cut is refused rather than full-scanned. A materialized result the live database has dropped or replaced is refused the same way. An unknown branch is `404 NOT_FOUND`, an unknown table `404 TABLE_NOT_FOUND` at `/from/table`. A caller who may not read the table is refused before the branch is opened.

A branch's first query or insert moves the buffered rows its create copied into the branch's segments. If that copy cannot be read
(a damaged file), both routes answer `500 EXACT_RESTORE_REFUSED` and keep the files; the remedy is to delete the branch and create it
again (it was `500 INTERNAL_ERROR`).

#### `POST /api/databases/{db}/branches/{name}/insert`

Insert rows into a table on a branch; they are written to the branch's own segments only. The body is the table and the rows as
[column arrays](data-mutation.md#column-arrays-the-write-body) (**Lead S12, 0.6.0; breaking**: it was `{"table", "rows": [{…}]}`, now refused
`400 ROW_OBJECTS_UNSUPPORTED`). The rows are inserted as `POST …/tables/{name}/rows` inserts them, including the row conditions and the identity stamp, and a refusal uses that route's status and code (**BL-1278, BL-1170, 0.9.0**).

```json
{ "table": "orders", "columns": ["id", "status"], "data": [[1, 2], ["pending", "shipped"]] }
```

**Response:** `200` `{ "table": "orders", "rowsInserted": 2 }`. A body without `table` or without a row is `400 INVALID_REQUEST`.
A key the branch already holds — one it inherited from the database included — is `409 DUPLICATE_PRIMARY_KEY`, as on
`POST …/tables/{name}/rows`, nothing written (it was `500 INTERNAL_ERROR`).

---

### Schema seed

#### `POST /api/databases/{db}/schema/seed`

Apply idempotent seed data. Tables must already exist. A row whose primary key already exists in any tier — the write buffer, a
hot segment or a cold one — is skipped and counted as `skipped` (**BL-1489, 0.15.0**).

**Request:** seed document root — the same format as `aouda.seed.json`. Each table's rows are
[column arrays](data-mutation.md#column-arrays-the-write-body) (**Lead S12, 0.6.0; breaking**: they were `"rows": [{…}]`, which is now refused
`400 ROW_OBJECTS_UNSUPPORTED`):

```json
{
  "tables": {
    "orders": {
      "columns": ["id", "status"],
      "data": [[1, 2], ["pending", "shipped"]]
    }
  }
}
```

A table may carry `absent` as any write body does; a cell left absent is not part of that row's seed.

**A seed's cell is read as an insert's cell is.** A `Date` or `Timestamp` cell takes the text forms an insert takes, read in the table's `culture` from the schema document; a malformed one is `400`, naming the row and the column. An integer outside its column's range — `Byte` 300, `Int16` 40000, `UInt64` -1 — is refused the same way, `400` naming the row and the column, and nothing of the seed is applied.

**Response:** `200 OK` — `SeedApplyResult` with per-table `insertedCount` and `skippedCount` (existing primary keys skipped).

A seed waits for the **write concern** of every table it names (each table's, else the database's)
after its rows are written: on a replica-set member a `majority` / `all` not achieved in time under `onWriteConcernTimeout: Fail` is
`504 WRITE_CONCERN_TIMEOUT` — the seed is applied; send it again and its rows are skipped by key. A seed that inserted nothing waits for
nothing. Its result carries no `writeConcernStatus`. Before, it was answered before any replica held its rows.

**Authorization.** A `write` statement on **`<db>/table/*`** — one that names single tables does not open this route — and, for every table the document
names, a `write` with no `where` (**BL-1227, 0.9.0; BL-1464, 0.16.0**): a seed of those tables is not a per-row write, so their rows pass no row check. An
unconditional `write` on `<db>/table/*` is both. Otherwise the answer is `403 AUTH_POLICY_DENIED` with the statement to grant as its `remedy`, and nothing from the document is written. A table that does not exist is left to the apply's own `400 TABLE_NOT_FOUND`. A
seed over a table other statements restrict writes one `unconditional_access` row per table and statement (operation `seed`) before the first row. (**BL-1304, 0.9.0**)
A transform that lands on any other table is the caller's per-row insert check, on the target row after derived columns. Seed does
not stamp identity, so a stamp column is not filled before that check. A refusal is the same `403` and code as
`POST …/tables/{target}/rows` of that row, and that landing is not written when it is refused.

---
