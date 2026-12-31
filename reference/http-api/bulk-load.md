---
title: "HTTP API: the bulk load API"
parent: "HTTP API"
grand_parent: "Reference"
nav_order: 13
---

Part of the [HTTP API reference](../http-api.md): `:begin`, `:append`, `:commit` and the rest of a bulk load.

## Bulk Load API

The Bulk Load API provides high-throughput batch data ingestion with durability guarantees, idempotency, and optional replication barriers. It uses a begin/append/commit pattern over HTTP.

All bulk-load endpoints are under `/api/databases/{db}/bulk-load`. The `:append` request body is the binary column-batch frame (`application/vnd.aouda.column-batch-v2`) or one JSON body of [column arrays](data-mutation.md#column-arrays-the-write-body) (`application/json`); see [`:append`](#post-jobidappend). (**Lead S12, 0.6.0; breaking**) NDJSON (`application/x-ndjson`) is no longer read: it is refused `415 ROW_OBJECTS_UNSUPPORTED`. All other bodies are JSON.

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/databases/{db}/bulk-load:begin` | Begin a new session. Returns `jobId`. |
| `POST` | `/api/databases/{db}/bulk-load/{jobId}:append` | Append rows (column-batch frames, or JSON column arrays). |
| `POST` | `/api/databases/{db}/bulk-load/{jobId}:commit` | Commit the session. |
| `GET` | `/api/databases/{db}/bulk-load/{jobId}` | Get session status and progress. (Listed as `{jobId}:status` until **WorkloadCore, 0.3.0**; the route has always been `{jobId}`.) |
| `POST` | `/api/databases/{db}/bulk-load/{jobId}:abort` | Abort the session. The beginning credential only (**BL-1278, BL-1170, 0.9.0**). |
| `GET` | `/api/databases/{db}/bulk-load:list` | List the sessions this credential began (**BL-1278, BL-1170, 0.9.0**). |
| `POST` | `/api/databases/{db}/bulk-load:force-abort` | Operator abort; the job id is in the body. The principal that began the job, or one that holds `manage` on the database (**BL-1278, BL-1170, 0.9.0**). (Listed under `{jobId}` until **WorkloadCore, 0.3.0**; the route has always been this.) |

---

### `POST :begin`

Allocate a bulk-load session and acquire table locks. Returns a `jobId` that all subsequent requests must reference.

**Request body:**

| Field | Type | Required | Description |
|---|---|---|---|
| `database` | string | Yes | Database name (must match `{db}` in path). |
| `tables` | string[] | Yes | Tables this load writes to. Index 0 is the primary table. Single-element array for single-table loads. When more than one table is listed, each row in `:append` calls must carry a `"_table"` discriminator field naming its destination. Empty array is rejected (400). |
| `options` | object? | No | Load options (see below). |
| `shape` | object? | No | `{ "<column>": "<type>" }`: the columns the job adds to its **one** table at its begin, on an `inferred` or `open` table (the types spelled as an insert's `shape`); a `declarative` table answers `409 SCHEMA_EVOLUTION_FORBIDDEN`, and more than one table is `400 BULK_LOAD_INVALID_OPTIONS`. The job's columns are fixed at its begin: a frame naming any other column its table lacks is refused whole, and a column the job pinned that changes type, or a change of the table's primary key, before `:commit` refuses the commit `409 BULK_LOAD_SCHEMA_CHANGED`. Adding needs an unconditional `write` (which `:begin` already requires), and `409 DECLARED_IN_CONFIGURATION` applies. |
| `idempotencyKey` | string? | No | The job's resume handle. A `:begin` with the key of a job **in flight** resumes it (`nextSequence`); with the key of a job that **committed** within `Aouda:BulkLoad:IdempotencyWindowMinutes` it replays that job (`alreadyCompleted: true`) and loads nothing; with the key of a job that failed or was aborted it starts a new job, for that job's beginner only (another credential: `403 AUTH_POLICY_DENIED`). Scoped to the database. A key belongs to the database **as it is**: a drop and create, a restore in place from a backup taken before the job, or a drop of the job's table frees it — the same key starts a new job; a quarantine and reopen, or a restore from a backup that holds the job, keeps it; `TRUNCATE` and `DELETE` do not free it. See [idempotency keys](#idempotency-keys). (This row read "Not produced (BL-1464…)", the text of an auth row, until **BL-1649**.) |

**Load options:**

| Field | Type | Default | Allowed values | Description |
|---|---|---|---|---|
| `conflictPolicy` | string? | `"block"` | `"block"`, `"failFast"` | How to handle a conflicting in-flight job on the same table. `"block"` waits for it, at most 30 s; `"failFast"` does not wait. A job that cannot have a table is refused `409 BULK_LOAD_TABLE_LOCKED` at its next `:append` or its `:commit` — never at `:begin`, which does not wait for the table: see [a table another load holds](#a-table-another-load-holds-bulk_load_table_locked). Case-insensitive. |
| `afterJobId` | string? | null | a `jobId` a `:begin` returned | (**Lead S21b, 0.6.0**) The job this one follows: a job on the same tables, begun before it. This job takes its place in the tables' commit order after that one — it does not take the tables first, even if that job is still waiting for them behind another loader's job — and **commits only if that job committed**. If that job failed or was aborted, this job's commit is refused `409 BULK_LOAD_PREDECESSOR_NOT_COMMITTED` and none of its rows is loaded. A loader that sends job N+1 while job N commits names N here, so a failure in N leaves every later job uncommitted, and a sequence of jobs commits a prefix of them, in order. A job that follows a job on **other** tables waits, at its commit point, for that job's outcome (**Lead group 5 review, 0.6.0**: it read the outcome at once, and was refused or not by timing). A job that names itself is refused `400 BULK_LOAD_INVALID_OPTIONS`. Not a job id: `400 BULK_LOAD_INVALID_OPTIONS`. Both SDKs' multi-job loaders set it (`@aouda/client` from **Lead S22, 0.6.0**). |
| `validation` | string? | `"coerce"` | `"coerce"`, `"strict"` | (**Lead S27a, 0.6.0**) What the load checks ([Bulk Load — a load's validation](../../guides/bulk-load.md#a-loads-validation-coerce-or-strict-lead-s27a-060)). `"coerce"`: a null or absent cell in a NOT NULL column is stored as the type's default (`0`, `""`) — **except in a primary-key column**, which is refused (see [`:append`](#post-jobidappend)); keys are not checked for uniqueness — except a formula table's (a table with an Expression column), whose keys are checked at every level, as at `"strict"` (**BL-1488, 0.15.0**). (**BL-035, 0.9.0**) **An [array column](../../guides/array-columns.md) has no default, so a NOT NULL array column refuses a null or missing cell at every level, `coerce` included.** `"strict"`: a null or absent cell in any NOT NULL column is refused the same way — except an absent cell of a column with a default, which takes the default at either level (only a null is refused there) — and a primary key the job holds twice, or one the table already holds, fails the job at its commit (`409 BULK_LOAD_DUPLICATE_PK`, nothing committed). Every load refuses a column its table does not have. An auto-increment column is exempt (a missing value takes the next id). Refused `400 BULK_LOAD_INVALID_OPTIONS`: any other value (case-sensitive); `"strict"` on a table whose key mode (`pkUniqueness`) is not `Strict` — a job is never stricter than its table — or with `applyTransforms`. |
| `replicationMode`, `forceSingleNodeReplicationBypass` | — | — | — | **Removed.** Every load is written to the database's log and replicates with it — a byte-identical log cannot skip a member, so there is no mode to choose. Either member, whatever its value (`null` included), is refused `400 BULK_LOAD_OPTION_REMOVED`, the message and `details` (`option=…`) naming it; nothing begins. Until the train they chose `"logShipSegments"` (the default), `"skipReplication"` or `"markForSnapshot"`, none of which changed what a single node wrote. |
| `maxRowsPerSegment` | number? | null | Any positive integer | Override the maximum rows per sealed segment. Null = use server default. |
| `embeddingModelVersion` | string? | null | Any valid model version string | Embedding model version for vector-indexed tables. **Required** when a table of the job has a vector column: its absence is refused at `:begin` with `400 BULK_LOAD_INVALID_OPTIONS` (`EmbeddingModelVersion is required for vector-bearing tables.`); it was accepted there and failed the job at its first `:append` (`409`) and `:commit` (`500 INTERNAL_ERROR`). |
| `postLoadMqBehavior` | string? | `"auto"` | `"auto"`, `"skip"` (`"deferred"` until 0.3.x; refused `400` from the 0.4.0 — use `"auto"`) | Controls materialized-query handling after commit, for **all four** MQ types whose source tables are in this load. `"auto"` (default): the load's queries are brought current by the server, and you wait on `mqRebuildStatus` (below) — **do not** also call `POST .../materialized-queries/{name}:refresh` for these tables: it runs the table's pass that was starting anyway or, once that has run, re-scans the whole source table. (**WorkloadCore S10, 0.3.0**) `"auto"` records a pending job, as `"deferred"` did, and starts the table's **deferred pass** for each table it wrote right after the commit (multi-table and transform loads included): a fold of the load's segments for every query the fold can plan, the load's rows applied as inserts for any other query directly over the table, a rebuild for the rest (**WorkloadCore S17, 0.3.0**: by a background rebuild job after the pass, so the other queries on the table are not held behind one long rebuild), and the queries built on them caught up. The load does no materialized-query work while its rows stream and is not paced to a drain. Until the pass ends its queries read as behind (`isStale: true`, `pendingDeferredJobs` ≥ 1, `current: false`). Before S10, how `"auto"` did it depended on the table: a table of only `aggregate` and `latestPerKey`/`firstPerKey` queries was folded as the load wrote its segments and written by the table's pass after the commit; on any other table the queries accumulated during the load's own pass and published by shadow-swap after the commit (the ingest-fed path). (**WorkloadCore S09, 0.3.0**) Every `"auto"` load's maintenance runs after the commit point, in the background, and `:commit` waits for it only as long as `mqWaitMs` allows (below): on a table of only aggregates and latest / first per key the load used to write its queries before `:commit` returned, with `mqRebuildStatus: "completed"` (**ColumnarCore S12, 0.2.0**). `"skip"`: no pending job, no pass and no rebuild; use for multi-step pipelines that call `:refresh` explicitly themselves. (**LoadSpeed K31, 0.4.0**) `"deferred"` is refused `400 BULK_LOAD_INVALID_OPTIONS` with a message saying to use `"auto"`: it was folded into `"auto"`, which since M.3 leaves a loading table's pass to the quiet period as `"deferred"` did, and which with `mqWaitMs` 0 (the default) does not wait at `:commit`. Until then: `"deferred"` (**BatchFirst S08, 0.1.40**): the load writes only the table, marks its queries behind (`isStale: true`; **WorkloadCore S10, 0.3.0**: owed the pass, not marked stale as `"skip"` leaves them), and records a durable pending job; the table's deferred pass brings them current once bulk ingest into the table has been quiet for 2 s, or once the oldest pending job has waited 60 s, or at once on `:refresh` of any owed query — and an update, delete or upsert of the table brings its queries current before it applies. It was for very large or many back-to-back loads: many loads, one pass (a server before 0.1.40 refused it `400` too). See [Deferred loads](../../guides/materialized.md#deferred-loads). |
| `identityInsert` | bool? | `false` | `true`, `false`, null | Job-scoped identity-insert (same semantics as ordinary insert `identityInsert`). When `true`, every autoIncrement column must be present/non-null on every appended row; values (including literal `0`) are stored as-is with **no** ID allocation; after a **successful job commit** the runtime counter advances to `max(inserted)` per `(table, column)`. Failed or aborted jobs do **not** bump the counter. Null/`false` = default bulk-load path (missing/null autoIncrement values coerce to `0`; bulk-load alone does not allocate IDs or bump the counter). Equivalent to Bond `isAutoIncrementDisabled: true` for large ingest. |
| `applyTransforms` | bool? | null | `true`, `false`, null | **Transform intent.** The server computes every write-time value (derived columns, expression defaults, checks) for the rows you append, and expands the lock set to the transform-graph closure. Mutually exclusive with `preTransformed`. |
| `preTransformed` | bool? | null | `true`, `false`, null | **Transform intent.** The rows are already materialized — every derived column is present in the payload — so the server writes the named tables as-is with no transform pipeline. Mutually exclusive with `applyTransforms`. An identity column is refused `400 BULK_LOAD_IDENTITY_REQUIRES_TRANSFORMS`, the same as a server-time column: use `applyTransforms` (**BL-1278, BL-1170, 0.9.0**). |
| `durability` | string? | the database's level for a load: `"os"` in a database at `os`, else `"strict"` | `"strict"`, `"os"` | (**Lead S26c, 0.6.0**) The job's own durability. `"strict"`: every segment file, its directory and the job's commit record are fsynced before the job is visible, so it survives a power loss — what every load did before. `"os"`: the files are written and renamed and the commit record written, none of it fsynced: it survives a process crash, and after a power loss it is kept whole or dropped whole and reported `"lost"` ([`GET {jobId}`](#get-jobid)). The server syncs an `"os"` job in the background from its commit; until then every durable write on the database waits for it. An `"os"` load writes no WAL frame. A table's own level does not change the default: an `unlogged` table still gets `"strict"`. Refused `400 BULK_LOAD_INVALID_OPTIONS`, the message naming the level: any other value (`"unlogged"` and `"memory"` are table and database levels, not a load's; case-sensitive), and `"os"` for a job of several tables, a table with vector columns, or an edge or vector table — so a multi-table load into an `os` database must name `"strict"`: `"strict"` is allowed in a database at `os`, and the refusal message ends "Name durability 'strict' to load …"; a job whose every table names `strict` defaults to it). On a member of a replica set, an `"os"` job — named, or an `os` database's default — on a database with `replicationMode: "Replicate"` is refused `400 BULK_LOAD_FRAMELESS_ON_REPLICATED_DATABASE`, the message naming the database: an `"os"` load writes no WAL frame, so its rows would reach no replica. Load at `"strict"`. A standalone server is unchanged, and so is a `DoNotReplicate` database. See [Bulk Load — a load's durability](../../guides/bulk-load.md#a-loads-durability-strict-or-os-lead-s26c-060). |

**Transform intent is mandatory for a table with write-time compute.**

If any destination table has a derived column, an expression default, or a check constraint, `:begin`
requires **exactly one** of `applyTransforms` or `preTransformed`. Omitting both is
`BULK_LOAD_TRANSFORM_INTENT_REQUIRED` (400); setting both is `BULK_LOAD_TRANSFORM_INTENT_CONFLICT`
(400). Neither flag is a fallback for the other — the server will not guess whether the numbers you
sent are inputs or results, because both readings silently produce a loaded table.

Both are valid choices:

| | Send | Server does | Use when |
|---|---|---|---|
| `applyTransforms: true` | Only the source columns | Computes derived values, evaluates checks and expression defaults, locks the whole transform-graph closure | The computation belongs to the database — ongoing ingest, several writers, or a formula you do not want duplicated in a client |
| `preTransformed: true` | Every column, derived ones included | Writes the named tables as-is | A one-shot backfill or migration where you already have the values. Cheaper: no per-row planning, and a narrower lock set. You are asserting the values are correct — nothing recomputes them |

A table with no write-time compute needs neither flag.

**Deadlines and sizes.** These are server settings, not request fields.

> **Not in 0.1.20.** Every setting in this table ships in the **next** server train (BL-404 /
> BL-405). On 0.1.20 the `Aouda:BulkLoad:*` keys below are ignored, and `Aouda:MaxConnections: 0`
> is rejected at startup with `MaxConnections must be at least 1` — on that version the value
> must be a positive integer. Check your server version before changing any of them.


| Setting | Default | What it governs |
|---|---|---|
| `Aouda:BulkLoad:StreamingRequestTimeoutMs` | `600000` (10 min) | Request deadline for `:append` and `:commit` only. These two opt out of `Aouda:RequestTimeoutMs` (30 s), which still governs every other endpoint. `0` disables the deadline on them. |
| `Aouda:BulkLoad:SessionIdleTimeoutMinutes` | `10` | How long an in-flight session may make no progress before the sweeper aborts it and releases its table lock. This — not the request deadline — is what bounds a client that walked away: an abandoned job releases its tables **at most this long plus one sweep interval (60 s) after its last activity — 11 minutes by default**. `0` disables idle aborts. |
| `Aouda:BulkLoad:MaxConcurrentStreamingRequests` | `4` | Size of the admission lane `:append` runs in. It does **not** draw on `Aouda:MaxConcurrentRequests` (50), because a multi-minute call would hold one of those permits for its whole duration. `0` = unlimited. (**Lead S18a, 0.6.0**) `:commit` is on no lane, so it never waits behind `:append`s gated on the job it would finish; keep the loaders into one table at or below this setting (**BL-1117**). (**Lead S21b, 0.6.0**) A body that commits its job keeps its permit until its commit answers; a pipelined loader has one job sending rows and one committing, and four such loaders into one table finish on the default lane while no job's queue fills. (**Lead S31, 0.6.0**) An `:append` waiting for room in its job's queue (`Aouda:BulkLoad:MaxQueuedAppendBytes`) keeps its permit, so with jobs larger than that queue three pipelined loaders into one table can starve the lock holder's next `:append`: keep it to half this setting's pipelined loaders a table (**BL-1117**). |
| `Aouda:BulkLoad:StreamingRequestQueueLimit` | `100` | How many streaming requests may wait for a lane slot. Beyond it, 503. Generous by design: a rejected `:append` must be recovered by its client (a keyed `:begin`, then the same body: see [the frame numbers](#a-jobs-frames-are-numbered-lead-s21a-060)), so a rejection costs the load a round of recovery or, in a client that does not recover, the load. |
| `Aouda:MaxConnections` | `0` (unlimited) as of **BL-419, 0.1.22** — was `100` through 0.1.21 | Kestrel's concurrent-connection ceiling. `0` (Kestrel's own default) means the request limiter (`MaxConcurrentRequests` + `RequestQueueLimit`) is the first thing an overloaded server hits, and it sheds with a retryable HTTP status; the old `100` default sat *below* that budget (150) on every stock deployment, so the connection ceiling — which Kestrel enforces by silently closing the socket with **no HTTP response** — bit first instead. If you do set a finite value, keep it above `MaxConcurrentRequests + RequestQueueLimit`. On 0.1.20 and earlier, `0` fails validation at startup (`MaxConnections must be at least 1`) — check your server version before relying on the unlimited default. |


**Response body:**

| Field | Type | Description |
|---|---|---|
| `jobId` | string | Server-assigned job identifier. Include in all subsequent requests for this load. |
| `tables` | string[] | Echo of the requested tables. |
| `acquiredAtUtc` | string | ISO 8601 UTC timestamp when table locks were acquired. |
| `maxRowsPerAppend` | number | The most rows **one frame** of an `:append` body carries (a JSON column-array body is one frame). A larger frame is refused whole. (**Lead S21a, 0.6.0**) It counted across all the frames of one `:append`; a body may now hold any number of frames under it. |
| `nextSequence` | number | (**Lead S21a, 0.6.0**) The number of the job's next frame: `0` for a new job; for a reconnect to a live job, the first frame it has not applied. A job's frames are [numbered across all its bodies](#a-jobs-frames-are-numbered-lead-s21a-060). Send from this frame. |
| `acceptedAppendFormats` | string[]? | (**IngestAtSpeed S09, 0.1.40**) The `:append` body formats this server decodes: `["column-batch-v2", "column-arrays"]` — frames, and one JSON column-array body (**Lead S12, 0.6.0**: it was `["ndjson", "column-batch-v2"]`; `"ndjson"` is gone, and `"column-batch"`, `ACB1`, went in **Lead S09**). Absent from older servers, which read NDJSON only. The SDKs send the frame only when it is listed. |
| `resumedFromDurableCursor` | object? | Present when this `:begin` resumed an in-flight job via idempotency-key match. Null for fresh jobs. Contains `rowsDurablyCommitted` (number), `segmentsCommitted` (number), `perTable` (object mapping table name to durable row count) and `rowsAppended` (number?). **Resume from `nextSequence`** (above): the frames below it are applied, buffered ones included, and `rowsAppended` is the rows they carry — a client that resumes by frames checks that the frames it skips carry exactly that many, so a client whose framing changed (another source, other body bounds) stops instead of loading rows twice or not at all. `rowsDurablyCommitted` counts only the durable rows and is not a position. (**Lead S21a, 0.6.0; breaking**) This replaces `resumeFromRow`, a row cursor, which is gone. ⚠️ No server rebuilds a cursor after a restart yet (BL-067): an open job does not survive one, and a `:begin` with its key afterwards starts a fresh job (`nextSequence: 0`), so the load is sent from its first frame. Both SDKs resume this way (`@aouda/client` from **Lead S22, 0.6.0**). |
| `alreadyCompleted` | bool | `true` when the idempotency key matched a job that already **committed** (within `Aouda:BulkLoad:IdempotencyWindowMinutes`) **in this database as it is** — its rows are there: no session is opened, and `:append` / `:commit` on this `jobId` are refused `409 BULK_LOAD_INVALID_STATE`. Read the job's result from `rowsDurablyCommitted` and `token` below. `false` otherwise. It was also `true` for a job of a database since dropped and created again, restored to before the job, or whose table was dropped, with none of its rows in the table. |
| `rowsDurablyCommitted` | number? | With `alreadyCompleted`: the committed job's rows. |
| `durability` | string | (**Lead S26c, 0.6.0**) The level the job will commit at, `"strict"` or `"os"`; for a replayed completed job (`alreadyCompleted`), the level it committed at. |
| `validation` | string? | (**Lead S27a, 0.6.0**) The job's validation, `"coerce"` or `"strict"`. Omitted for a job answered from its commit record after a restart (the record does not keep it). |
| `token` | string? | With `alreadyCompleted`: the committed job's consistency token — the one its `:commit` returned. (**Lead S20a, 0.6.0**) A single-node job's too: it was `null` for a load that wrote no closing frame, so a client that lost the `:commit` response could not read its own write with a token. |

**Example:**
```
POST /api/databases/my_db/bulk-load:begin
Content-Type: application/json

{
  "database": "my_db",
  "tables": ["events"],
  "options": {"conflictPolicy": "block"},
  "idempotencyKey": "load-2026-05-22-batch-001"
}

200 OK
{
  "jobId": "blj_abc123",
  "tables": ["events"],
  "acquiredAtUtc": "2026-05-22T09:00:00Z",
  "maxRowsPerAppend": 50000,
  "resumedFromDurableCursor": null
}
```

#### Idempotency keys

A key answers for the database's records as they are now — the server opened them, and the key names a job in them — not for the
database's name:

- **Freed** (the same key starts a new job, `alreadyCompleted: false`, `nextSequence: 0`): the database dropped and created again;
  restored in place from a backup taken before the job; dropped and restored from such a backup; the job's table dropped (a table
  created again under its name is another table). A job of a failed or aborted session is no longer reserved for its beginner either.
- **Kept** (the key replays the job): a quarantine and reopen; a restore, in place or after a drop, from a backup that holds the job; a
  server restart within the window; `TRUNCATE` or `DELETE` of the job's rows — the job committed, and the key says so for the window.
- **Refused** (`409 BULK_LOAD_JOB_EXISTS`, nothing loaded): the key's job loaded several tables and some of them have been dropped
  since. Replaying would report rows that are gone, loading again would load the others twice. Load what is missing under a new key.
- A job in flight, or retained, from before a drop and create (or a restore in place, or a reopen) is not the database's: `:append`,
  a body that commits, `:commit`, `:abort`, `:force-abort` and `GET {jobId}` answer `404 BULK_LOAD_JOB_NOT_FOUND`, and `:list` does
  not show it. The one exception is a job the database's own records hold — one that **committed** before a reopen, or one a restore
  brought back with the backup: `GET {jobId}` answers it from those records (`completed`), as after a restart. Before **BL-1649**, the
  new database answered the old job: a `:begin` with its key resumed it, and its `:commit` failed `500 INTERNAL_ERROR`.
- A job in flight **ends** when its database closes — dropped, restored in place, quarantined, or the server
  stopped — before the close returns: a job short of its commit point is cancelled and **nothing of it is committed** (none of its files
  are left), and a job past its commit point finishes first. A request waiting on such a job (a `:commit`, a body that commits, an
  `:append`) answers `404 BULK_LOAD_JOB_NOT_FOUND`, as every later action of the job does; an accepted job is lost. Load it again,
  from `:begin`, once the database is open. A `:begin` during the close is refused as the database's state says (a dropped database is
  `404 DATABASE_NOT_FOUND`). Before **BL-1778**, the job lived on after its database: a later `:commit`, or the idle sweep's abort,
  deleted or appended to the files of the database created in its place, and acknowledged rows of that database were lost.

**Errors** (the key's; the options' are with each option above, and the policy's in the paragraph below):

| Code | Status | When |
|---|---|---|
| `AUTH_POLICY_DENIED` | 403 | The key belongs to a job another credential began — in flight, committed, or failed or aborted inside the window. The message does not carry the job id. |
| `BULK_LOAD_JOB_EXISTS` | 409 | The key's committed job loaded several tables and some of them have been dropped since. Nothing was loaded. `details` is JSON text: `jobId`, `tablesLeft` (the job's tables still there), `tablesGone` (how many are not), `requestTablesGone` (this request's tables the job no longer holds). Not retryable: load what is missing under a new key. The ownership refusal (`403`) comes first. |
| `BULK_LOAD_INVALID_STATE` | 409 | A reconnect to a job in flight whose `:append` did not stop in time: no stable `nextSequence` to give. Retry `:begin`. |

**Authorization (**BL-1464, 0.16.0**).** Every bulk-load route requires a `write` statement on **`<db>/table/*`**: one that names single tables does not open it. `:begin`, every `:append` and `:commit` require besides an unconditional `write` (a statement with no `where`; on `<db>/table/*` it is both) on every table the load writes — the tables in the request, plus transform targets when `applyTransforms` is set. A statement with a `where` admits none of the load: no row check sees the rows. The refusal is `403 AUTH_POLICY_DENIED`, naming each refused table, with remedy `grant` of that unconditional statement (`none` when a credential limit refused it). `AUTHORIZATION_DENIED` is not produced. A table that is gone is `404 TABLE_NOT_FOUND`. A statement with no `where` on a table another statement restricts is audited as [unconditional access](access.md#audit).

---

### `POST {jobId}:append`

Append frames of rows to an in-flight session. The beginning credential only: another credential is `403 AUTH_POLICY_DENIED` with remedy `none`, and nothing is appended (**BL-1278, BL-1170, 0.9.0**; the code is `AUTH_POLICY_DENIED` since **BL-1464, 0.16.0**).

**Each frame is checked against its table before any of it is applied** (**Lead S27a, 0.6.0**). A frame is refused
`400 INVALID_REQUEST` — none of its rows applied, the frames before it credited (`nextSequence` unchanged past them), the job still
open — when it carries:

- **a column the table does not have** (**BL-1130**: it used to be dropped without a word). Names are case-sensitive; the message
  names the column the table does have when only the case differs;
- **no value for a primary-key column** — a null or absent cell, or the column missing (**BL-1129**: it used to be stored as the
  type's zero, an `Int64` key as `0`). An auto-increment key is exempt: a missing value takes the next id;
- at `validation: "strict"`, **no value for any NOT NULL column**. At `"coerce"` (the default) such a cell is stored as the type's
  default (`0`, `""`).

The message names the column, the frame and the row (`details`: `frame=…, row=…, table=…, column=…`). A JSON column-array body is
checked the same way. Key uniqueness is checked at the commit, and only at `"strict"` — and, at every level, in a formula table
(**BL-1488, 0.15.0**) (`409 BULK_LOAD_DUPLICATE_PK`).

#### A job's frames are numbered (**Lead S21a, 0.6.0**)

(**Lead S21a, 0.6.0; breaking**) A job's frames are numbered **across all its `:append` bodies**, from 0: a body's first frame
carries the job's next number, not 0 (a JSON column-array body is one frame and carries its number as `seq`). The server applies
the frame numbered `next`, and:

- **a frame below `next` is acknowledged and not applied again** — so a body sent again after its answer was lost, or after its
  connection dropped part-way, loads each row once. The response's `framesSkipped` counts them;
- **a frame above `next` is refused** `409 BULK_LOAD_CURSOR_MISMATCH` (*Frame 5 of bulk-load job '…' arrived where frame 3 is
  next …*), nothing of the body applied;
- **a frame is applied whole or not at all.** A frame over `maxRowsPerAppend` rows, or a multi-table frame with one row that cannot
  be routed, is refused with none of its rows queued (the frames before it in the body stay applied).

So `nextSequence` is always a frame boundary, and it is the resume point: in the `:begin` response (a reconnect with the job's
idempotency key, which also stops a stale `:append` still reading a cut body), in every `:append` response and refusal (`details:
nextSequence=N`), and in [`GET {jobId}`](#get-jobid). **To recover a failed `:append`**: `:begin` again with the same key, then send
the same body again — or only its frames from `nextSequence` on. The C# SDK does this itself (a bounded number of times), where it
used to give up and hand the caller the key; so does `@aouda/client` (**Lead S22, 0.6.0**), where it left the failure to the
caller. A `:commit` may name the frames it sent (`nextSequence`) and is then refused unless the
job applied exactly those. An end frame still takes the number after its body's last data frame, which is also the next body's
first.

#### A body that commits its job (**Lead S21b, 0.6.0**)

A column-batch body may end the job's rows and commit the job in one request: its **end frame carries `commit`**, an object of the
[`:commit`](#post-jobidcommit) options — `waitForDeferredWork`, `writeConcern`, `writeConcernTimeoutMs` (not read: BL-2096), `mqWaitMs`, each optional
(`{}` takes every default):

```json
{"rowCount": 50000, "status": "ok", "commit": {"mqWaitMs": 0}}
```

Its frames are applied as any body's are, then the job commits, and **the response is the `:commit` response** — the same fields,
the same errors. The job's rows end the moment the body has been read, so its segments are finalized and synced while the client is
already sending its next job; only the commit point waits for the jobs before it on the same tables. Use it for the last body of
every job: it saves the `:commit` round trip and lets the next job overlap this one's commit. Three rules:

- **The end frame's number is the job's frame count.** If the job holds more frames than the body's end frame names (an older body
  sent again with `commit`), nothing is committed: `409 BULK_LOAD_CURSOR_MISMATCH`, `details` naming `nextSequence`. A body of only
  an end frame (`rowCount: 0`, numbered `nextSequence`) commits what the job holds.
- **A bad option commits nothing**: `400 BULK_LOAD_INVALID_OPTIONS`, the body's frames applied and the job still open.
- **Sent again after its answer was lost**, the body is safe: a frame below `nextSequence` is skipped, so if the job had not yet
  read the end frame it commits once with every row once; if it is committing, the body is refused `409 BULK_LOAD_INVALID_STATE`
  with `details: state=Committing` — wait and ask again; once it has committed, a `:begin` with the job's idempotency key replays it
  (`alreadyCompleted`, its `token`). A body refused `state=Deferred` (the job committed and its deferred work is running) or
  `state=Completed` is past its commit point too: its rows are durable — wait, then `:begin` with the key, exactly as for
  `Committing`; never treat it as a failure, and never `:abort` it (**Lead group 5 review, 0.6.0**). Both SDKs do all of this
  themselves (`@aouda/client` from **Lead S22, 0.6.0**).
- **A job still queued behind another load does not commit in its body** (**Lead group 5 review, 0.6.0**): if the job does
  not hold its tables yet — another job's rows are streaming into them, or it is waiting for the job it follows — the commit is
  declined `409 BULK_LOAD_COMMIT_QUEUED`, the body's frames applied (`details` name `nextSequence` and `rowsAppended`) and nothing
  committed. Send [`:commit`](#post-jobidcommit) for the job, and no row again. A commit in a body holds the body's `:append` lane
  permit until it answers; one that waited for another job's rows held a permit that job's next body needed, and four of them
  stalled every loader on the server until the lock timeout. A job just begun is given a moment (1 s) to take its tables before it
  is declined. Both SDKs send `:commit` themselves.

A JSON column-array body cannot commit its job: one that carries `commit` is refused `400 INVALID_REQUEST`, nothing appended; send
it, then `:commit`. A body that commits holds its place on the `:append` lane until its commit answers (see
`Aouda:BulkLoad:MaxConcurrentStreamingRequests`); it waits there only for the jobs before it that are past their rows' end, since a
job that does not hold its tables is declined (above).

**Content-Type:** `application/vnd.aouda.column-batch-v2` (column-batch frames, then an end frame; layout below), or
`application/json` — **one** body of [column arrays](data-mutation.md#column-arrays-the-write-body), `{"columns": […], "data": [[…], …], "absent"?: {…}}`
(**Lead S12, 0.6.0**). The retired `application/vnd.aouda.column-batch` is refused `415 FRAME_VERSION_UNSUPPORTED` (**Lead S09,
0.6.0**).

(**Lead S12, 0.6.0; breaking**) **NDJSON is gone.** A body sent as `application/x-ndjson` (one row object per line) is refused
`415 ROW_OBJECTS_UNSUPPORTED` and nothing is appended. Send the same rows as one JSON column-array body instead: it carries what
only NDJSON could before — a vector, a nested value, a column whose rows disagree on type — and it is read by the same reader as every
other write body. A JSON body is one batch: it is decoded whole before any row of it is queued, so a body that is not valid column
arrays appends nothing (`400 INVALID_REQUEST`, or `400 ROW_OBJECTS_UNSUPPORTED` for a body with `rows`). `maxRowsPerAppend` counts
its rows. (**Lead S21a, 0.6.0; breaking**) It is one frame of its job and carries its number: `"seq": N` beside `columns`
and `data` (`0` for a job's first body). A body without `seq` is refused `400 INVALID_REQUEST` and nothing is appended.

When the session was begun with more than one table, each row must name its destination in a **`_table` column**: a
multi-table body carries `_table` in `columns`, with each row's table name in its slot. The `_table` column is stripped before
inserting. A row whose `_table` is missing (absent or `null`) or names a table outside the job is refused
`400 BULK_LOAD_MISSING_DISCRIMINATOR`: *Row {n} of frame {f} is missing the '_table' discriminator …* or *… references table
'{t}' which is not in this job's table set …*, with `details: frame={f}, row={n}, …` (the row 1-based within its frame). (**Lead
S21a, 0.6.0**) None of that frame's rows is applied — the rows before it in the frame were queued and credited until this
train — and the frames before it stay applied (**Lead S12, 0.6.0**: the message said "Row at line N", with `lineNumber=N`).

#### The column-batch frame (`ACB2`)

(**IngestAtSpeed S09, 0.1.40**; version 2, `ACB2`, since **Lead S09, 0.6.0**.) A binary, column-major body the SDKs send
when `:begin` lists `"column-batch-v2"`, and the body of [`POST …/rows`](data-mutation.md#post-apidatabasesdbtablesnamerows)
and of a [frame query response](databases-and-queries.md#post-apidatabasesdbquery). It carries the same rows, and the server loads the same values from
it, without parsing one JSON document per row. **A body is its data frames, then exactly one end frame.** All integers are
little-endian.

```
frame   := "ACB2" kind:u8 seq:u64 body
kind 0  := data   body := rowCount:u32 columnCount:u16 column*
kind 1  := end    body := length:u32 payload:utf8-json[length]   (at most 1 MiB)
column  := nameLen:u16 name:utf8 kind:u8 flags:u8 [nulls:bitmap] [absent:bitmap] values
flags   := bit 0: a null bitmap follows · bit 1: an absent bitmap follows · bit 2: an Int64 column's values are unsigned (BL-1775)
bitmap  := ceil(rowCount / 8) bytes, bit i = row i (least significant bit first)
kind    := 0 Null (no values) · 1 Int64 · 2 Double · 3 Bool · 4 String · 5 Timestamp · 8 ScaledDecimal · 9 Array · 10 ScaledDecimal128   (6: retired, refused; 7: never on the wire)
values  := Int64, Timestamp : rowCount × i64   (Timestamp: 100-ns ticks since 1970-01-01T00:00:00Z)
         | Double          : rowCount × f64
         | Bool            : bitmap
         | ScaledDecimal   : scale:u8 (≤ 18), then rowCount × i64 — each value v / 10^scale (ColumnarCore S13)
         | ScaledDecimal128: scale:u8 (≤ 18), then rowCount × i128 (16 bytes, little-endian two's complement) — each value v / 10^scale (Query-3 S11)
         | String          : dictCount:u32, then dictCount × (len:u32 utf8), then rowCount × u32 codes
         | Array           : elementKind:u8  offsets:(rowCount + 1) × u32  elements        (BL-035, 0.9.0)
```

**Column flag bit 2 says an `Int64` column's values are unsigned**: each slot is a `UInt64`'s 64 bits, up to
18446744073709551615. A reader refuses it on any other kind, and refuses a flag bit it does not know by name (*unknown flags 8*). The
server sets it on every `UInt64` column it sends (a query response, an export, a dump), and a writer sets it for a column whose values
pass `Int64.MaxValue` (`Aouda.Client`: a `ulong`, `ColumnBatchColumn.FromUInt64s`; `@aouda/client`: a `bigint`, `column.uint64`). An
**unflagged** `Int64` value is signed and is written by value: into a `UInt64` column a negative one is refused (`400`, as a JSON `-1`
is), and a flagged one into another column is refused past that column's range. Up to 0.17.1 a frame did not say, and a `UInt64` column
took every slot as its 64 bits: a client's `-1L` (or `-1n`), and a JSON `-1` on `POST …/rows`, were stored as 18446744073709551615, each a
success. An older `Aouda.Client` refuses a server's flagged column (*Column 'v': unknown flags 4*); an older `@aouda/client` reads it as
before (by the column's type). `aouda load` reads a dump's `UInt64` column as unsigned, so a dump written before the flag loads exactly.

(**BL-035, 0.9.0**) **Kind 9, `Array`**, carries an [array column](../../guides/array-columns.md): one whole array per row.

```
Array   := elementKind:u8  offsets:(rowCount + 1) × u32  elements
elementKind := 1 Int32 · 2 Int64 · 3 Float32 · 4 Double · 5 Byte · 6 String            (0 and anything above 6: refused, naming the number)
offsets     := offsets[0] = 0, never decreasing; row i holds offsets[i+1] − offsets[i] elements
elements    := Int32: total × i32 | Int64: total × i64 | Float32: total × f32 | Double: total × f64 | Byte: total × u8
             | String: byteOffsets:(total + 1) × u32  utf8[byteOffsets[total]]            (total = offsets[rowCount])
```

- **Little-endian, not widened, no padding.** `Float32` elements are 4 bytes each and `Int32` elements 4 (they are not widened to 8
  as the scalar kinds are); `elements` follows `offsets` with no padding. A `String` element `j` is the UTF-8 in
  `byteOffsets[j]` … `byteOffsets[j+1]`.
- **Null, absent and empty.** A null or absent row has count 0 (the bitmaps tell it apart from an empty array, as for every kind); a
  reader refuses a null row whose count is not 0.
- **The reader is strict.** It refuses an element kind of 0 or above 6, offsets that do not start at 0 or that decrease, a `String` element that is not valid UTF-8, a value over 65,536 elements or 1,048,576 bytes of elements, and a `Double` or
  `Float32` element that is NaN or ±Infinity.
- **On insert the element kind must be the column's own** (see `POST …/rows`); a query response carries the element kind of the
  column's type.
- **A reader that does not know kind 9** fails: the C# reader with *"Column '…': unknown kind 9."*, the TypeScript reader with
  *"Malformed column-batch frame: column '…' has unknown kind 9."*.
- The decoded size of a column is charged to the reader's 256 MB budget before its elements are read.

A `Double[]` column of two rows `[1.5, 2.5]` and `null`, and a `String[]` column `["x","y"]` and `[]`, as one data frame (an
excerpt of a real response, kind 9 columns only; the first row's `D` has two elements, the null bitmap `02` marks row 1):

```
D:  09 01 02   04   00000000 02000000 02000000   000000000000f83f 0000000000000440
    kind flags nulls elementKind offsets (0, 2, 2)   1.5   2.5
S:  09 00      06   00000000 02000000 02000000   00000000 01000000 02000000   78 79
    kind flags elementKind offsets (0, 2, 2)     byteOffsets (0, 1, 2)       "x" "y"
```

- **The sequence and the end frame** (**Lead S09, 0.6.0**). Every frame carries `seq`, its number in the body: 0, 1, 2, …
  with no gap or repeat; the end frame takes the number after the last data frame. (**Lead S21a, 0.6.0**) In a bulk load the
  numbers run across the job's bodies, so a body starts at the job's next number ([above](#a-jobs-frames-are-numbered-lead-s21a-060));
  a gap or a repeat *inside* a body is still refused. The end frame's payload is a JSON object:
  `rowCount` (the data frames' rows, checked), `status` (`"ok"`, or `"error"` with `error: { code, message, status }`), and on a
  query response `stats`, `totalMatches` and `warnings`. A request body's end frame is `{"rowCount":N,"status":"ok"}`; a bulk load's
  may add `commit` (**Lead S21b, 0.6.0**: [a body that commits its job](#a-body-that-commits-its-job-lead-s21b-060)). A body that
  ends without an end frame, has bytes after it, carries a frame out of sequence, counts other rows than its frames, or holds an
  unknown frame kind is refused `400 INVALID_REQUEST`, naming what was wrong; so is a request body whose end frame reports an error.
  A body may hold no data frame — one end frame with `rowCount: 0`. ⚠️ **On `:append`, "refused" keeps the frames before the
  fault** (**Lead group 2 review, 0.6.0**: said so): each data frame is queued as it is read, and the rows queued before the
  error stay credited, as for every `:append` that ends in an error. The error's `details` name them (`rowsAppended=N,
  nextSequence=M`). (**Lead S21a, 0.6.0**) Sending the body again is safe — its frames below `nextSequence` are skipped — but
  a body refused for its own content is refused again: fix the frame first. `/rows` is all or nothing and inserts nothing from a
  refused body.
- **`ACB1` is refused by name** (**Lead S09, 0.6.0; breaking**). The version before (`"ACB1" rowCount:u32 columnCount:u16
  column*`, frames back to back, the body ending where the stream ended) and its media type `application/vnd.aouda.column-batch`
  are answered `415 FRAME_VERSION_UNSUPPORTED`: `ACB1 frames are no longer read; this server reads ACB2
  (application/vnd.aouda.column-batch-v2).` Nothing of the request is applied. The column layout inside a data frame is
  unchanged.
- **Absent is not null.** A row whose bit is set in the absent bitmap does not have the column at all,
  exactly like a row listed in a JSON body's `absent`: an absent auto-increment key is allocated. A row in the
  null bitmap has the column with a `null` value. Absent and null rows still occupy their slot.
- **Strings are dictionary-encoded per frame**: each distinct value once, then one code per row.
- **Limits:** 1,000,000 rows and 4,096 columns per frame; a name that is empty or longer than 1,024
  UTF-8 bytes; a string up to 16 MB; a timestamp outside what a `DateTime` holds; or a frame that would
  decode to more than 256 MB (a boolean column decodes to a byte per row) (**BatchFirst S03, 0.1.40**:
  the last two, and the C# SDK no longer writes a name or string the reader refuses).
  `maxRowsPerAppend` is the most rows of one frame (**Lead S21a, 0.6.0**: it applied across all the frames of one `:append`).
- A malformed frame is refused with `400` and code `INVALID_REQUEST`, naming what was wrong. Rows from
  earlier, well-formed frames in the same body are kept and counted, and `nextSequence` names the first frame not applied.
- (**LoadSpeed S13, 0.4.0; breaking**) **Kind 6, the 128-bit `Decimal`, is retired.** It was
  `rowCount × 4 × i32` in the .NET decimal layout. A frame that carries it — on `:append` or on
  `POST …/tables/{name}/rows` — is refused `400`: `Column '<name>': kind 6, the 128-bit Decimal, is retired
  (LoadSpeed S13); send a decimal as ScaledDecimal (kind 8).` Send decimals as `ScaledDecimal`: 64-bit
  unscaled integers and one scale per column.

**A frame loads the same values as the JSON column-array body of the same rows** (the NDJSON body, until **Lead S12, 0.6.0**). Decimals travel as the `ScaledDecimal` kind (8) — what a `Decimal(p ≤ 18, s)` column stores (**ColumnarCore S13, 0.2.0**) — or, (ADR 0077 `D-3`) for a `Decimal(p > 18, s)` column, as `ScaledDecimal128` (kind 10: `scale:u8`, then 16 bytes a row, little-endian two's complement). (**LoadSpeed S13, 0.4.0**) These are the only decimal kinds: up to 0.3.x a decimal could also travel as the 16-byte `Decimal` kind (6), which the C# SDK sent for a .NET `decimal`. **A `Decimal(p > 18, s)` column takes kinds 1 (an integer), 4 (a string of digits), 8 and 10**; kind 8 and 10 values are rescaled exactly — a value with more places than the column's scale, or more integer digits than its precision allows, is refused as in JSON. Both SDKs send a decimal column that fits 64 bits at its largest scale as `ScaledDecimal`, and the C# SDK, like the server's JSON reader, reads a JSON fraction's text straight into that kind at the scale it is written with. A column one of whose values does not fit goes as `ScaledDecimal128` (kind 10), every row widened exactly — never as a double (`Aouda.Client`'s writer; `@aouda/client`'s `column.decimal` picks kind 8 or 10 the same way); only a value whose scale would take the column past 38 digits goes as JSON (before this train, every column that did not fit 64 bits went as JSON; NDJSON before **Lead S12**). A frame carries **one scale per decimal column**, its largest: a value at a smaller scale is scaled up exactly, and a value with more places than the target column's scale is refused, as in JSON. A scaled decimal a frame sends into a `String` column is stored as its shortest text, as a JSON column array's number is stored as written (`1.50` is `"1.5"` from a frame and `"1.50"` from JSON; up to this train a frame gave the frame column's scale, `"1.50"`, and `3` beside `2.50` became `"3.00"`). A caller building a `ColumnBatch` can add a scaled column directly (`ColumnBatchBuilder.SetScaledDecimal`). The C# SDK sends frames to a server that advertises them and NDJSON otherwise; the TypeScript SDK does the same from its next release (earlier releases send NDJSON). (**Lead S12, 0.6.0**) Both SDKs of this train send what a frame cannot carry as a JSON column-array body instead of NDJSON (`@aouda/client` from **Lead S14**); an older client's NDJSON is refused by this server. The C# SDK gives every number the kind its JSON text would take on the server (an integral number is an integer, a fractional one a decimal, one past decimal's range a double), sends a `DateTime` that is not UTC and every `DateTimeOffset` as its JSON text, and sends a row as JSON (NDJSON before **Lead S12**) rather than put in a frame a value the frame would change (an integer past 2^53 in a column that has become double) (**BatchFirst S03, 0.1.40** — before, a double loaded into a decimal column rounded to 15 digits, a `float` was widened, and a timestamp loaded into a text column took the server's culture format). The TypeScript SDK's frame writer follows the same rule: a JavaScript number goes as the kind its JSON text takes (an integer as an integer, a fraction as a decimal, digit for digit), and a batch holding one it cannot write that way (exponent notation, an integer only an unsigned 64-bit value holds) goes as NDJSON — from **Lead S14, 0.6.0**, as a JSON column-array body, since a server of **Lead S12** onwards refuses NDJSON (**BL-704, 0.2.0** — before, a fraction went as a double, which a decimal column could store differently).

**JSON column arrays** are the body for curl and for any client without the frame (**Lead S12, 0.6.0**; NDJSON was, until
this train). The server decodes them straight into a column batch, as it does a frame. A column whose rows mix integers and
fractions is read as decimal for every row — except in a `String` column, whose numbers keep their text as sent
(see [values](data-mutation.md#column-arrays-the-write-body)).

**Example (single table):**
```
POST /api/databases/my_db/bulk-load/blj_abc123:append
Content-Type: application/json

{
  "seq": 0,
  "columns": ["sensor_id", "value", "recorded_at"],
  "data": [
    [1, 2],
    [98.6, 72.1],
    ["2026-05-22T09:00:01Z", "2026-05-22T09:00:01Z"]
  ]
}
```

**Example (multi-table, a `_table` column required):** a column only one table has is `absent` in the other table's rows.
```
{
  "seq": 0,
  "columns": ["_table", "id", "type", "event_id", "browser"],
  "data": [
    ["events", "event_meta"],
    [1, null],
    ["click", null],
    [null, 1],
    [null, "Chrome"]
  ],
  "absent": { "id": [1], "type": [1], "event_id": [0], "browser": [0] }
}
```

**Response body:**

| Field | Type | Description |
|---|---|---|
| `rowsAppended` | number | Rows accepted in **this** append call. Not necessarily durable yet. |
| `framesSkipped` | number | (**Lead S21a, 0.6.0**) Frames of this body below the job's next number: applied by an earlier body, acknowledged and not applied again. |
| `nextSequence` | number | (**Lead S21a, 0.6.0**) The job's next frame once this body was read; every frame below it is applied. |
| `rowsAppendedToBuffer` | number | Cumulative rows accepted into the session buffer since `:begin`. Not necessarily durable (lost on server crash before sealing). |
| `rowsDurablyCommitted` | number | Cumulative rows sealed into segments so far in this session. **Not durable until `:commit` returns**: a server crash before the job commits discards the whole job, these rows included, and the job's idempotency key then loads afresh (**Lead S20b, 0.6.0**: this said "what a crash cannot take away", which no build has done). **Not the resume offset** (**Lead S14, 0.6.0**: this said it was): after a reconnect, send the same `:begin` with the same idempotency key and resume from its `nextSequence` (**Lead S21a, 0.6.0**; it was the cursor's `resumeFromRow`) — see the `:begin` response above. |
| `acceptedAtUtc` | string | ISO 8601 UTC timestamp. |
| `segmentsSealedSoFar` | number | Segments sealed across all tables in this job so far. |

**Errors:**

| Code | Status | When |
|---|---|---|
| `BULK_LOAD_JOB_NOT_FOUND` | 404 | `jobId` not found or session expired, or the job ended because its database closed under this request (nothing committed; load it again), or a job of the database as it was before a drop and create, a restore in place or a reopen — unless the database's own records hold it as committed ([idempotency keys](#idempotency-keys)). |
| `AUTHORIZATION_DENIED` | 403 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](access.md#auth-error-envelope). |
| `BULK_LOAD_INVALID_STATE` | 409 | Job is not in `"appending"` state. |
| `BULK_LOAD_TABLE_LOCKED` | 409 | Another job holds one of the job's tables: at once under `conflictPolicy: "failFast"`, once the job has waited 30 s under `"block"`. `Retry-After` is set; a body that commits is answered the same. See [a table another load holds](#a-table-another-load-holds-bulk_load_table_locked). It was `BULK_LOAD_INVALID_STATE`. |
| `MEMORY_BUDGET_EXCEEDED` / `WAL_CAPACITY_EXCEEDED` | 503 | (**WorkloadCore S16, 0.3.0**) The job's load already failed for capacity — for example its memory wait ran out after `:begin` returned. `Retry-After` is set; it is what `:commit` would answer (it used to be a 409 asking for `:commit`). The job has **failed**: nothing of it was committed, `:status` reads `failed` with this code from the moment its load ended, and every later `:append` (a committing body included) and `:commit` answers the same `503`. Wait `Retry-After` and run the load again from `:begin`: the same idempotency key now begins a **new** job (another `jobId`), from its first frame. Before, the job stayed open: a keyed `:begin` handed back the dead job, whose next `:append` was the same `503`, until the idle sweep aborted it (up to `SessionIdleTimeoutMinutes` + 60 s). Unlike the decode refusal below, a keyed `:begin` that answers another job is how a client tells the two apart. |
| `MEMORY_BUDGET_EXCEEDED` | 503 | (**BL-831, 0.3.0**) A column-batch body could not get the memory to decode its next frame: each column's array is asked of the memory queue before it is allocated, waiting at most one sampling tick. The session stays open and the frames queued before the refusal stay credited: wait `Retry-After` and resume as on any reconnect (the same `:begin`, from its `nextSequence` — **Lead S21a, 0.6.0**; it was `resumeFromRow`). It used to fail on the heap mid-frame and answer `500`. |
| `STATEMENT_TOO_LARGE` | 400 | A frame whose arrays, one or all of them together, need more memory to decode than the server may give any one request, or a JSON body whose decode does: no idle server could decode it. Refused at once, **no `Retry-After`**; `details` is the remedy (smaller frames, or several JSON bodies) followed by the credited rows (`rowsAppended=…, nextSequence=…`): the frames before it stay queued and credited and the job stays open — send the rest from `nextSequence` in smaller frames. Before, a frame waited 10 s and was `503 MEMORY_BUDGET_EXCEEDED` with a `Retry-After`, every time, and a JSON body was `413 INVALID_REQUEST`. |
| `BULK_LOAD_MISSING_DISCRIMINATOR` | 400 | Multi-table job and a row is missing `_table`, or names a table outside the job; none of its frame's rows is applied (**Lead S21a, 0.6.0**). `details: frame={f}, row={n}, …` (**Lead S12, 0.6.0**: was `lineNumber=N`). |
| `ROW_OBJECTS_UNSUPPORTED` | 415 / 400 | (**Lead S12, 0.6.0**) `415`: an NDJSON body (`application/x-ndjson`), no longer read. `400`: a JSON body that carries `rows`. Nothing is appended. Send frames or [column arrays](data-mutation.md#column-arrays-the-write-body). |
| `INVALID_REQUEST` | 400 | A JSON body that is not valid column arrays (it appends nothing), or a malformed frame (the frames before it stay credited). A frame `Double` cell that is NaN or ±Infinity, as `POST …/rows` refuses it: *"Column 'px' row 2 of frame 0 is NaN: a Double cell must be finite (JSON cannot carry NaN or Infinity). None of the frame's rows was applied."* — it was stored. A JSON array or object for a scalar column, naming the column and the row. |
| `BULK_LOAD_CURSOR_MISMATCH` | 409 | (**Lead S21a, 0.6.0**) The body's first frame is above the job's next number: frames between them were never applied. Nothing of the body is applied; `details` name `nextSequence`. (It was documented as "resumed below `rowsDurablyCommitted`", which no server answered.) (**Lead S21b, 0.6.0**) Also a body whose end frame commits and names fewer frames than the job holds: nothing committed. |
| `BULK_LOAD_INVALID_STATE` | 409 | The job is committing, committed, aborted or failed. (**Lead S21b, 0.6.0**) `details` name the state (`state=Committing`, …): a body sent again while its own commit runs reads `Committing` — wait, then `:begin` with the job's key. |
| `BULK_LOAD_SCHEMA_CHANGED` | 409 | A body that commits the job, when a column the job pinned at `:begin` changed type or went away, or the table's primary key changed (`details` is `table` alone; the message names both keys), or a column it pinned was made `unique`, given a `references`, a new `derived` expression or `autoIncrement` (as `:commit`). |
| `BULK_LOAD_PREDECESSOR_NOT_COMMITTED` | 409 | (**Lead S21b, 0.6.0**) A body that commits a job begun with `afterJobId`: the job it follows failed or was aborted, so this one is not committed and none of its rows is loaded. `details` name `afterJobId`. Also answered by `:commit`. |
| `BULK_LOAD_COMMIT_QUEUED` | 409 | (**Lead group 5 review, 0.6.0**) A body whose end frame commits its job, for a job still queued behind another load on its tables: the body's frames were applied (`details`: `nextSequence`, `rowsAppended`), nothing was committed, and the job is open. Send `:commit`; send no row again. |
| `BULK_LOAD_LOST` | — | (**Lead S30, 0.6.0**) Not a response's status: the `errorCode` of a job `GET {jobId}` reports `"lost"` — answered `accepted` by `:commit` (`wait: "accepted"`), then lost before its commit point. Nothing of it is durable; load it again. (**Lead S26c, 0.6.0**) Also an `"os"` job dropped at the open after a power loss (`durability: "os"`): load it again with the same idempotency key. |
| `FRAME_VERSION_UNSUPPORTED` | 415 | (**Lead S09, 0.6.0**) An `ACB1` body, or the retired `application/vnd.aouda.column-batch` type. Nothing is queued. Upgrade the client. |

---

### `POST {jobId}:commit`

Commit the session. The beginning principal only: another is `403 AUTH_POLICY_DENIED` with remedy `none` and nothing is committed (**BL-1278, BL-1170, 0.9.0**). All sealed segments become queryable.

(ADR 0020 `CS-4`) **A commit ends the subscriptions of the tables it wrote.** For each table the job wrote rows into, every subscription of the table (a caller the table's policy denies hears nothing) receives one [`loaded`](websocket.md#loaded) notice `{ type, id, table, job, version, token, ended: true }` and is unregistered; the client subscribes again, without `resume_from`, and its new snapshot is read after the load is visible. No `change` is sent for a loaded row. A job that wrote three tables sends one notice on each; a table it wrote no row into sends none; an aborted job sends nothing. The notice is **published first thing past the commit point — before the write-concern wait**, the commit's other work and the call's return: a load whose write-concern barrier then times out (`writeConcernTimedOut: true`) has already told its subscribers, and the idempotent retry of a committed job, answered from its record, sends nothing more. The notice carries no row count. See [Notices](websocket.md#subscription-notices).

(**Lead S21b, 0.6.0**) A job whose last body is column-batch frames
can [commit in that body's end frame](#a-body-that-commits-its-job-lead-s21b-060) instead, with the same options and the same
answer; `:commit` is for a job whose last rows went as JSON, a resumed job whose bodies the server already holds, or an empty job.
A job begun with `afterJobId` is refused here too, `409 BULK_LOAD_PREDECESSOR_NOT_COMMITTED`, if the job it follows did not commit.

(**Lead S30, 0.6.0**) **`wait: "accepted"` answers before the commit point.** By default `:commit` answers once the job is
committed. With `wait: "accepted"` it answers once the job's rows have ended and it holds its place in its tables' commit order — its
commit then runs on without the caller. That answer says `state: "accepted"`, and **the job is not durable yet and may be lost**: if
the server stops before the job's commit point, or its commit fails, nothing of it is kept. `accepted` never means committed:

- The answer carries the job's `rowsLoaded`, `tables` and a `token`. A read presenting that token **waits until the job is visible**
  (on the primary, for a materialized query over the loading tables, and on a replica), so a client that reads its own load with the
  token never reads it half there. `committedAtUtc` is `null`, `perTableRowCounts` is empty, `segmentsCreated` is `0`,
  `writeConcernAchieved` is `"none"` and `mqStatus` is `"behind"`.
- **The outcome comes from [`GET {jobId}`](#get-jobid)**: `state` is `"accepted"` while the commit runs, then `"completed"` (with the
  job's rows and commit `token`) or `"lost"` (`errorCode` `BULK_LOAD_LOST`) — or, for a `validation: "strict"` job whose commit
  found a duplicate key, `"failed"` with `errorCode` `BULK_LOAD_DUPLICATE_PK` (**BL-1163, 0.6.0**: it read `"lost"`). Ask with
  `waitMs` to be answered when it settles. Both SDKs ask as soon as the accepted answer arrives (**BL-1140, 0.9.0**). After a
  restart that cut the job off, `GET {jobId}` answers `"lost"` (`200`, `errorCode` `BULK_LOAD_LOST`): load it again. Once the server's
  log has moved past the job (a checkpoint), it answers `404 BULK_LOAD_JOB_NOT_FOUND`. A `404` before one hour from the accepted answer is
  still lost: nothing of it is durable, load it again. A `404` at or after that hour is unknown: it cannot tell a lost job from a
  committed one the server has forgotten, and that tick is the first on which a committed header may be forgotten. Both SDKs reject it
  as unknown rather than lost (**BL-1140, 0.9.0**). The server keeps a committed job's
  record for at least an hour after its commit (or `Aouda:BulkLoad:IdempotencyWindowMinutes`, if longer). A `200` `state: "lost"` with
  `BULK_LOAD_LOST` is unchanged: load it again. A job that passed its commit point is never answered `"lost"`, even when work after it
  failed (**Lead group 7 review, 0.6.0**). Don't infer the outcome from the token: a lost job's token reads as covered once the log
  moves past it, and its rows are not there.
- **"Accepted" frees the loader, not the table.** A write into a table the job loads still waits for the job, as it does for any load.
- A job the server cannot accept — one that writes no closing log frame, or a database without a WAL — is answered when committed,
  `state: "committed"`: a stronger answer than asked for, never a weaker one.
- It is not combined with `waitForDeferredWork: true`, `mqWaitMs` above `0` or a `writeConcern` other than `"acknowledged"`, which
  each wait for the commit: those are refused `400 BULK_LOAD_INVALID_OPTIONS`, nothing committed. Both SDKs expose it
  (`BulkLoadOptions.CommitWait = Accepted` / `commitWait: "accepted"`): an accepted handle, and an outcome that completes at the
  job's outcome.

**Request body:**

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `database` | string | Yes | — | Database name. |
| `jobId` | string | Yes | — | Job identifier (also in the path). |
| `nextSequence` | number? | No | — | (**Lead S21a, 0.6.0**) The frames this client sent (the number after its last). When given, the commit is refused `409 BULK_LOAD_CURSOR_MISMATCH` — nothing committed, the job still open — unless the job applied exactly these; `details` name the job's `nextSequence`. Omitted: the job commits what it applied. Both SDKs send it (`@aouda/client` from **Lead S22, 0.6.0**). |
| `waitForDeferredWork` | bool | No | `false` | If `true`, the response is held until all post-processing (PK index rebuild, CSC mirror, RaBitQ encodings) completes. |
| `writeConcern` | string? | No | the table's, else the database's | Replication barrier. Allowed: `"acknowledged"`, `"majority"`, `"all"`. `majority` / `all` on a database at durability `os` is refused `400 WRITE_CONCERN_UNSUPPORTED_FOR_DURABILITY` before anything is committed. A load's write concern is an ordinary write's: resolved from this member, else the table's, else the database's, and waited for at the end of the job's closing frame by the server's one write-concern wait, bounded by the table's or database's `writeConcernTimeoutMs`. A server that is in no replica set waits for nothing and answers `writeConcernAchieved: "one"`, `writeConcernTimedOut: false`. Until the train nothing waited: a `majority` / `all` load on a `Replicate` database was answered `writeConcernTimedOut: true` at once, and on a `DoNotReplicate` one as achieved. (Replication itself is not supported yet — [Replication](../../guides/replication.md).) |
| `writeConcernTimeoutMs` | number? | No | — | **Not read** (**BL-2096**, open): the member is accepted and has no effect. The wait is the table's `writeConcernTimeoutMs`, else the database's (default 5 000 ms), as an ordinary write's is; a client that sends `200` waits that timeout, not 200 ms, and one that relies on a longer wait is not given it. On timeout, `:commit` still answers `200 OK` with `writeConcernTimedOut: true` and `writeConcernAchieved: "one"`: the load is committed and durable on this node. |
| `mqWaitMs` | number? | No | `0` (**LoadSpeed M.2, 0.4.0**; `30000` in 0.3.0) | (**WorkloadCore S09, 0.3.0**) How long `:commit` waits, after the load is durable and its table locks are released, for every materialized query the load's rows reach to be current for the load. `0` = do not wait. `0`–`600000`; outside that, `400 BULK_LOAD_INVALID_OPTIONS`, checked before anything is committed. The answer is `mqStatus` below. |
| `wait` | string? | No | `"visible"` | (**Lead S30, 0.6.0**) `"visible"`: answered once the job is committed. `"accepted"`: answered once the job is accepted, before its commit point — not durable yet (see above). Any other value is refused `400 BULK_LOAD_INVALID_OPTIONS`. Also taken by a body's end frame that commits its job. |

**Response body:**

| Field | Type | Description |
|---|---|---|
| `jobId` | string | Echo of job ID. |
| `state` | string | (**Lead S30, 0.6.0**) `"committed"`: the job is committed, and the fields below are its result. `"accepted"` (only with `wait: "accepted"`): its rows have ended and its commit is running — **not durable yet**; its outcome comes from `GET {jobId}`. |
| `tables` | string[] | Tables involved in the load. |
| `rowsLoaded` | number | Total rows the job loaded across all tables: durably committed when `state` is `"committed"`. When it is `"accepted"` (**Lead S30, 0.6.0**), the rows the job took, **not durable yet**: its outcome (`GET {jobId}`) says whether they are. |
| `expiredRows` | number? | (**Horizon, 0.5.0**) Rows the load sent that were left out because their time lay below their table's [retention](../../guides/retention.md) horizon, or was an explicit `null` — accepted, never written, never visible, not in `rowsLoaded`. **Omitted when 0.** Such a table is loaded one segment per time slice and never spilled ([Bulk Load](../../guides/bulk-load.md#loading-a-table-with-retention)). |
| `scenarioRowsInvalid` | number? | Rows of a **restore** load (`restore: true`, the server operator's) into a [scenario table](../../guides/formulas.md) that name no cell an override may target today — their target table, column or row dropped or changed after the row was written. They are loaded as dumped, counted in `rowsLoaded`, and read back `invalid` by an evaluation or a Keep. Any other load refuses such a row (`400 FORMULA_OVERRIDE_INVALID`). **Omitted when 0.** |
| `perTableRowCounts` | object | Per-table row counts (`{ tableName: count }`). Always present. |
| `segmentsCreated` | number | Total segments created. |
| `committedAtUtc` | string? | ISO 8601 UTC commit timestamp; `null` in an `accepted` answer (**Lead S30, 0.6.0**). (**Lead S20a, 0.6.0**) The time of the job's commit record — its closing `BulkLoadCommitted` frame's when it wrote one, else the catalog record that published its segments — not the time the response was written. |
| `deferredWorkCompleted` | boolean | Whether deferred work completed before this response was sent. |
| `token` | string | Commit consistency token of the closing `BulkLoadCommitted` frame (42-hex). Replaces the former `walPosition` number. Replicas that have applied this token have the complete load (**Lead S18a, 0.6.0**: a replica now covers it only once every segment is fetched; see `bulkLoadHold` on [`GET /admin/replication/status`](backup-and-cluster.md#get-adminreplicationstatus). Since **BL-945** a replica covers it once its apply has catalogued the load, whose files reach it before the closing frame; `bulkLoadHold` names an accepted load not yet visible, not a closing frame). (**WorkloadCore S09, 0.3.0**) On a single node, where a load writes no closing frame, it is the WAL head at the load's commit (it used to carry position 0): a read with it requires the load, and so waits for the load's materialized queries. (**Lead S20a, 0.6.0**) What the token names, exactly: a position at which this node already shows the load — the closing frame's when the load wrote one, else the WAL head read at the commit point, else position 0 on a database without a WAL (covered at once). It is kept in the job's commit record, so a replayed `:begin` returns the same token. |
| `durability` | string | (**Lead S26c, 0.6.0**) The job's level, `"strict"` or `"os"`. Always present, an `accepted` answer included. |
| `validation` | string? | (**Lead S27a, 0.6.0**) The validation the job was checked at, `"coerce"` or `"strict"`. |
| `writeConcernRequested` | string | Echo of `writeConcern` from request. |
| `writeConcernAchieved` | string | Strongest write concern achieved before return. May be weaker than `writeConcernRequested` if `writeConcernTimedOut`. |
| `writeConcernTimedOut` | boolean | `true` when requested write concern was not satisfied within the timeout. The load is still durable. |
| `progress` | object? | Present only when `waitForDeferredWork: true`. Fields: `ivfAssignmentsCompleted`, `ivfAssignmentsTotal`, `raBitQEncodingsCompleted`, `raBitQEncodingsTotal`, `cscMirrorsCompleted`, `cscMirrorsTotal`, `pkIndexRebuildCompleted`, `pkIndexRebuildTotal`. |
| `mqRebuildStatus` | string | **BL-419 (0.1.22).** Materialized Query rebuild status at the moment of commit — same allowed values and meaning as the `:status` field below. For an `"auto"` load that reaches any query it is `"pending"` or `"inProgress"`, never `"completed"` from the commit itself (**WorkloadCore S09, 0.3.0**); it was `"completed"` for an `"auto"` load whose queries were written in its own commit (**ColumnarCore S12, 0.2.0**). Poll `GET {jobId}:status` for this field rather than calling `:refresh`, which would queue behind the already-scheduled rebuild and then re-scan the whole source table a second time. |
| `mqStatus` | string | (**WorkloadCore S09, 0.3.0**) Whether the materialized queries the load's rows reach (over the loaded tables, and every query built on them) were current for the load when `:commit` returned: `"current"` all of them were, within `mqWaitMs`; `"behind"` the wait ended first, and their maintenance is still running — or (**WorkloadCore S16, 0.3.0**) one of them can only be brought current by a rebuild (it is holed, in `Error`, or its rebuild is waiting for memory), which `:commit` does not wait for: it answers `"behind"` as soon as the others are current — (**release blockers, 0.3.0**) and so is a query that is behind only because a query it is built on is being rebuilt; and if the wait itself fails (the heap, say) the commit is still answered as committed, `"behind"`; `"skipped"` a `"skip"` load — the queries are behind until refreshed; `"none"` no query reads the loaded tables. (`"deferred"`, for a `"deferred"` load, until the 0.4.0: **LoadSpeed K31** folded that option into `"auto"`.) |
| `mqFrontierToken` | string? | (**WorkloadCore S09, 0.3.0**) The lowest frontier among the load's queries when `:commit` returned, as a consistency token: a read of those queries with it is served at once. Absent when the load reaches no query. The lowest `coveredThrough` among them, not the lowest frontier: a position each result is proven to hold. With `mqStatus` `"current"` it is at or past the load's `token`; with `"behind"` it is what the results hold now, and can be **older than the load, or the database's first position** (`coveredThrough` is not known again after a restart until the query is first proven current, and does not move while a chain of queries never settles) — a read with it is served at once only while no hole is open and no load is owed on the chain. To wait for the load, wait for its `token`. |
| `mqWaitedMs` | number | (**WorkloadCore S09, 0.3.0**) How long `:commit` waited for the load's queries, in milliseconds. |

**`:commit` waits for the load's queries, bounded** (**WorkloadCore S09, 0.3.0**). After the load is durable and its table locks are released,
`:commit` waits up to `mqWaitMs` for the load's materialized queries to be current for it, then answers either way.
(**LoadSpeed M.2, 0.4.0**) **By default it does not wait:** `mqWaitMs` omitted is `0`, so a load whose queries are still
catching up answers `mqStatus: "behind"` at once; send `mqWaitMs` to wait (it was 30 s by default in 0.3.0). The wait
holds no lock and refuses nothing: the load is durable whatever `mqStatus` says, and `"behind"` is not an error. To read the
queries current, read with the commit's `token` (which waits for them, as for any write), or wait on `mqRebuildStatus`.


**Errors** (**WorkloadCore, 0.3.0**):

| Code | Status | When |
|---|---|---|
| `BULK_LOAD_JOB_NOT_FOUND` | 404 | The job's database closed under this `:commit` — dropped, restored in place, quarantined, or the server stopped — before the job's commit point. Nothing of it was committed and none of its files are left: run the load again from `:begin` once the database is open. It was `500 INTERNAL_ERROR`. Also a job of the database as it was before a drop and create, a restore in place or a reopen ([idempotency keys](#idempotency-keys)), and a job that is not found or whose session expired. |
| `BULK_LOAD_TABLE_LOCKED` | 409 | Another job holds one of the job's tables, as at `:append`; nothing was committed. `Retry-After` is set, and the same `:commit` again answers the same. See [a table another load holds](#a-table-another-load-holds-bulk_load_table_locked). It was `500 INTERNAL_ERROR`. |
| `WRITE_CONFLICT` | 409 | A job whose keys are checked at its commit (`validation: "strict"`, or a table with an Expression column) waited 30 s for the writes in flight on its table and they had not finished. Nothing was committed: send the load again from `:begin`. It was `500 INTERNAL_ERROR`. |
| `BULK_LOAD_SCHEMA_CHANGED` | 409 | A column the job pinned at `:begin` changed type or was dropped, or its table was dropped or created again, or the table's primary key changed at every `validation` (before, such a load could commit a row whose new key the table already held) (`details` is `table` alone; the message names both keys), or a column it pinned was made `unique`, given a `references`, a new `derived` expression or `autoIncrement`; nothing of the job is visible. `details`: `table; column; pinned; now` (`table` alone for a key change). Begin the load again. A column added meanwhile does not refuse the job. |
| `BULK_LOAD_PREDECESSOR_NOT_COMMITTED` | 409 | The job it follows (`afterJobId`) did not commit — or had not taken its tables within the 30 s this one waits for it (it was `500 INTERNAL_ERROR`). Nothing was committed. |
| `BULK_LOAD_DUPLICATE_PK` | 409 | (**Lead S27a, 0.6.0**) A job at `validation: "strict"` — or any job, in a table with an Expression column (**BL-1488, 0.15.0**) — holds a primary key twice, or one the table already holds. Nothing of it was committed; the message names the table and the key, and `details` is `{"table", "sampleKeys", "totalDuplicateCount", "withinJob"}` (the check stops at the first key). Deduplicate the source and load it again, load at `"coerce"`, or upsert the rows. The check waits for the writes that were in flight on the table when the job began to commit, so an insert racing the load and the load never both write one key. |
| `INVALID_REQUEST` | 400 | (**Lead S27a, 0.6.0**) A row the engine refused (a column the table does not have, a missing key): the same rule as `:append`'s frame check, for a row that reached the engine another way. Nothing committed. |
| `IDENTITY_STAMP_REQUIRED` and the other insert-transform codes | 400 | (**BL-1277, 0.9.0**) `:commit` of a row the insert transform refuses. The code is the one a REST insert already returns for that row (`IDENTITY_STAMP_REQUIRED`, `TRANSFORM_DERIVED_READONLY`, `CONSTRAINT_CHECK_VIOLATION`, `TRANSFORM_ROUTE_UNMATCHED`, `TRANSFORM_ROUTE_AMBIGUOUS`, and the other codes the exception carries), with `rowErrors`. `GET {jobId}` shows `state: "failed"` and that `errorCode`. Nothing was committed. Fix the row and run the load again from `:begin`. A failure after the commit point is still the 500 below and must not be sent again. |
| `MEMORY_BUDGET_EXCEEDED` | 503 | The engine refused memory for the load's commit; or (**WorkloadCore S07, 0.3.0**) the load waited its lock-acquisition timeout for its memory before it started — a load asks for its memory before it takes its tables' locks, so a load waiting for memory no longer holds up inserts into them; or the commit's segment write hit the managed heap's hard limit — (**BL-831 / BL-928, 0.3.0**) the spill merge included: a merge that runs out of memory is refused and nothing is applied, never published as a misaligned segment (it answered `500`). `Retry-After` is set. |
| `DISK_FULL` | 507 | The disk filled before the job's commit point (segment files, the closing frame or the commit record). Nothing was committed; `Retry-After: 30`. Free space, then `:begin` the load again. `:append` answers it the same way. |
| `WAL_FAILED` | 503 | The database's WAL stopped after an earlier failed write or sync; nothing was committed, `Retry-After: 60`; it clears at a restart. |
| `WAL_CAPACITY_EXCEEDED` | 503 | The WAL reached its refusal line (`T27`) during the commit. `Retry-After` is set — (**WorkloadCore S16, 0.3.0**) to the server's estimate of when the log will be back under `T26`, from the rate it has been freeing log (1–300 s), not a constant 1 s. (**BL-956, 0.4.0**) At most **30 s** (half of the 60 s a bulk-load request may be refused in a row), and `10` before any rate is measured — it was the time between periodic checkpoints, 300 s by default. |

The session is **failed** either way: the engine has aborted the load, and `GET {jobId}` shows `state: "failed"` with the
same `errorCode`. A repeated `:commit` of that job answers the same 503 rather than a 409. Wait `Retry-After`, then run the
load again from `:begin`. Before this change both refusals answered **500 `INTERNAL_ERROR`** with no `Retry-After`.

⚠️ **A failure after the load's commit point is never a 503** (**WorkloadCore, 0.3.0**). Once a load's rows are durable,
whatever fails after that — the managed heap included — answers **500 `INTERNAL_ERROR`** with the message *"Bulk-load committed,
but work after its commit point failed. The rows are durable: do not send the load again."* and no `Retry-After`. Do not run that
load again: its rows are in the table, and a second load would add them twice.

---

#### A table another load holds (`BULK_LOAD_TABLE_LOCKED`)

One job at a time streams rows into a table. A job that cannot have one of its tables — at once under
`conflictPolicy: "failFast"`, after a 30 s wait that starts when the job begins under `"block"` — is refused **`409
BULK_LOAD_TABLE_LOCKED`** at its next `:append`, at an `:append` whose body commits, and at `:commit`. The job has failed (`GET {jobId}`:
`"failed"`, `errorCode` `BULK_LOAD_TABLE_LOCKED`) and nothing of it was committed; every later `:append` and `:commit` of it answers the
same. **Send the load again from `:begin`** after `Retry-After`: its idempotency key starts a new job.

```json
{
  "error": "Table 'Trades' is locked by bulk-load job '6fada2b6…'; this job waited 30 s for it. Nothing of job '…' was committed: …",
  "code": "BULK_LOAD_TABLE_LOCKED",
  "details": "{\"table\":\"Trades\",\"activeJobId\":\"6fada2b6…\",\"waitedMs\":30000,\"holderState\":\"appending\",\"holderIdleSeconds\":127,\"sweptInSeconds\":533}",
  "requestId": "…"
}
```

`details` is a string of JSON:

| Member | Present | What it is |
|---|---|---|
| `table` | always | The locked table; of a job over several, the one that is held. |
| `activeJobId` | always | The job that holds it. Its beginner may [`:abort`](#post-jobidabort) it, and its beginner or a principal holding `manage` on the database may [`:force-abort`](#post-bulk-loadforce-abort) it. Its id lets nobody else append to, commit or abort it. |
| `waitedMs` | always | How long this job waited; `0` under `"failFast"`. |
| `holderState` | the holder was begun on this server | Its state, as `GET {jobId}` names it. Absent for an embedded load. |
| `holderIdleSeconds` | as above | How long ago it last made progress. |
| `sweptInSeconds` | as above, `holderState` is `"acquired"` or `"appending"`, it has been idle for more than 60 s, and `SessionIdleTimeoutMinutes` is not `0` | If it stays idle, the server aborts it and releases the table within this many seconds. |

`Retry-After` is `10`, or, when `sweptInSeconds` is present, that number (at most `60`).

---

### `GET {jobId}`

_The route is `GET /api/databases/{db}/bulk-load/{jobId}` (no `:status` suffix)._

Get current session state and progress. The beginning principal only: another is `403 AUTH_POLICY_DENIED` with remedy `none` and the body has no `token`, including a committed job whose session is gone (**BL-1278, BL-1170, 0.9.0**).

(**Lead S30, 0.6.0**) **Query parameter `waitMs`** (`0`–`60000`, default `0`; outside that `400 BULK_LOAD_INVALID_OPTIONS`):
for a job whose commit is running — `committing`, or `accepted` — the answer waits up to that long for the job to settle (committed,
failed, lost or aborted), then answers as it stands. This is how a client learns an accepted job's outcome without polling.

A `404 BULK_LOAD_JOB_NOT_FOUND` before one hour from an accepted answer is still lost: nothing of the job is durable, so load it
again. A `404` at or after that hour is unknown. It cannot tell a lost job from a committed one the server has forgotten, and that
tick is the first on which a committed header may be forgotten. Both SDKs treat it as unknown rather than lost (**BL-1140, 0.9.0**).
The server keeps a committed job's record for at least an hour after its commit (or `Aouda:BulkLoad:IdempotencyWindowMinutes`, if longer).

**Response body:**

| Field | Type | Description |
|---|---|---|
| `jobId` | string | Job identifier. |
| `tables` | string[] | Tables being loaded. |
| `state` | string | Current state. Allowed values: `"acquired"`, `"appending"`, `"committing"`, `"deferred"`, `"completed"`, `"failed"`, `"aborted"`; (**Lead S30, 0.6.0**) `"accepted"` — answered `accepted` by `:commit`, its commit running, not durable yet — and `"lost"` — accepted, then lost before its commit point (the server stopped, or its commit failed): nothing of it is durable, `errorCode` is `BULK_LOAD_LOST`. A restart that cut an accepted job off answers `"lost"` for it while the server's log still holds the job. (**Lead S26c, 0.6.0**) `"lost"` is also an `"os"` job dropped at the open after a power loss — its files did not match the length and xxHash128 its commit record names — answered with `durability: "os"`; its idempotency key no longer names a commit, so a `:begin` with the same key loads it again. |
| `durability` | string? | (**Lead S26c, 0.6.0**) The job's level, `"strict"` or `"os"`. Omitted when unknown — an accepted job lost before its commit point. |
| `validation` | string? | (**Lead S27a, 0.6.0**) The job's validation, `"coerce"` or `"strict"`. Omitted when the server no longer knows it (after a restart). |
| `token` | string? | (**Lead S30, 0.6.0**) The job's commit token once `"completed"` (from its commit record after a restart too); the `accepted` answer's token while `"accepted"`. Absent otherwise. |
| `rowsAppendedToBuffer` | number | Rows in buffer (not yet durable). |
| `nextSequence` | number | (**Lead S21a, 0.6.0**) The job's next frame; every frame below it is applied. |
| `rowsDurablyCommitted` | number | Durably committed rows. |
| `segmentsSealed` | number | Segments sealed so far. |
| `startedAtUtc` | string | ISO 8601 session start time. |
| `lastUpdatedUtc` | string | ISO 8601 last state update time. |
| `progress` | object? | Deferred work progress. Same structure as in commit response. Null if no deferred work is in progress. |
| `mqRebuildStatus` | string? | Materialized Query rebuild status after commit. One of `"pending"`, `"inProgress"`, `"completed"`, `"skipped"`, `"failed"`, `"unknown"` (and `"deferred"` until the 0.4.0). Present when the job has committed; null or absent while still in `"appending"` state. `"skipped"` means `postLoadMqBehavior` was `"skip"` or there are no dependent materialized queries. **`"deferred"` (BatchFirst, 0.1.40; gone in the 0.4.0, LoadSpeed K31)** meant the load was `postLoadMqBehavior: "deferred"` and its job was pending the table's deferred pass. An `"auto"` load whose table is still loading is `"pending"` until the catch-up has brought it in (**LoadSpeed M.3**), and `"failed"` if a pass after its commit leaves it owed only by queries in `error` (their rebuild failed; they are retried, or `:refresh` them). **`"unknown"` (BL-419, 0.1.22)** is the answer for a job whose in-memory session is gone (e.g. after a server restart) and is reconstructed from the WAL alone (**Lead S20a, 0.6.0**: from the job's commit record, which keeps its rows past any checkpoint; an aborted job reads as not found after a restart, as an unknown one does) — neither records rebuild progress, so this value is **terminal**: it will not transition to another value for this job. Treat it like `"skipped"`/`"completed"` for polling purposes (stop), not like `"pending"`/`"inProgress"` (keep waiting). |
| `error` | string? | Human-readable error message. Set when `state = "failed"` or `"lost"`. |
| `errorCode` | string? | Error code when `state = "failed"` — `BULK_LOAD_DUPLICATE_PK` for an accepted strict job its commit refused (**BL-1163, 0.6.0**) — or `BULK_LOAD_LOST` when `"lost"`. |

---

### `GET :list`

List the sessions this credential began. Another credential's job is omitted, not a 403 for the list (**BL-1278, BL-1170, 0.9.0**).

**Response body:**

| Field | Type | Description |
|---|---|---|
| `database` | string | Database name. |
| `jobs` | array | Array of status objects (same structure as `:status` response). |
| `snapshotUtc` | string | UTC timestamp of this snapshot. |

---

### `POST {jobId}:abort`

Abort an in-flight session. The beginning principal only: another is `403 AUTH_POLICY_DENIED` with remedy `none` and the job is not aborted (**BL-1278, BL-1170, 0.9.0**). A missing job is `404 BULK_LOAD_JOB_NOT_FOUND` — and so is a job of the database as it was before a drop and create, a restore in place or a reopen.

### `POST bulk-load:force-abort`

Operator abort of an in-flight session. The beginning principal, or one that holds `manage` on the database. Anyone else is `403 AUTH_POLICY_DENIED` and the job is not aborted (**BL-1278, BL-1170, 0.9.0**). Releases table locks and records the abort reason in the WAL.

**Request body:**

| Field | Type | Required | Description |
|---|---|---|---|
| `database` | string? | No | Database name (may also be in path). |
| `jobId` | string? | No | Job identifier (may also be in path). |
| `reason` | string | Yes | Operator-supplied reason, recorded in the WAL frame. |

**Response:** `200 OK` (no body).

**Errors:**

| Code | Status | When |
|---|---|---|
| `BULK_LOAD_JOB_NOT_FOUND` | 404 | Job not found. |
| `ALREADY_TERMINAL` | 409 | Job is already in a terminal state (`completed`, `aborted`, `failed`). |

---
