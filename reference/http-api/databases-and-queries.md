---
title: "HTTP API: databases and the query"
parent: "HTTP API"
grand_parent: "Reference"
nav_order: 3
---

Part of the [HTTP API reference](../http-api.md): The database catalog, the query spec, its answer and the column-batch frames.

### Database Catalog API

#### `GET /api/databases`

Lists databases visible to the caller.

**Credentials:** `manage` on `server`. No credential on the admin listener is `401 AUTH_CREDENTIAL_MISSING`. A credential whose statements do not include that `manage` is `403 AUTH_POLICY_DENIED`. `AUTH_KEY_ROUTE_MISMATCH` is not produced.

**Query Parameters:**

| Param | Values | Description |
|-------|--------|-------------|
| `include` | _(omitted)_ | **Default.** Returns only operator-facing databases (`isInternal == false`). Hides internal infrastructure databases such as `_serverauth` and `_settings`. |
| `include` | `internal` | Returns **all** databases including internal infrastructure databases. Used by the Admin → Databases management view. |

**Response body** (`200 OK`):

```json
{
  "databases": [
    {
      "name": "myapp",
      "state": "Active",
      "createdAt": "2026-06-26T10:00:00.0000000Z",
      "options": {
        "maxMemoryShareBytes": null,
        "memoryWeight": 1,
        "defaultTemperature": "Auto",
        "durability": "strict",
        "replicationMode": "Replicate"
      },
      "isInternal": false,
      "isAuthDatabase": false,
      "authDatabaseKind": "none",
      "auth": {
        "enabled": false,
        "database": null
      }
    }
  ],
  "count": 1
}
```

**Response metadata fields:**

| Field | Type | Description |
|-------|------|-------------|
| `isInternal` | `boolean` | `true` for Aouda-owned infrastructure databases (`_serverauth`, `_settings`). These are hidden from the default list and are not data-explorer targets: no wildcard statement (`*`, `*/*`, `*/table/*`, `*/query/*`, …) reaches their tables or named artifacts, and no data route reads or writes `_settings` for any caller, `admin` included (`403 AUTH_TABLE_SECRET` / `403 AUTH_TABLE_READ_ONLY`). Up to 0.18.0 the built-in `reader` read `_settings` (the email and SMS providers' API keys) and `writer` wrote it. See [Internal databases](../../auth/authorization.md#internal-databases). |
| `isAuthDatabase` | `boolean` | `true` if this database holds an auth database's tables (`_principals`, `_roles`, …). Application auth databases (`_auth`, `auth`, …) have `isInternal: false`. **Their tables are not ordinary tables**: no wildcard statement reaches them (only one that names the auth database, `auth/*` or `auth/table/…`), a table that holds a secret column is read by no data route (`403 AUTH_TABLE_SECRET`), no data route writes one (`403 AUTH_TABLE_READ_ONLY`), and their schema cannot be changed. Up to 0.18.0 they were browsable and writable like any table. See [Auth databases' tables](../../auth/authorization.md#auth-databases-tables). |
| `authDatabaseKind` | `"none"` \| `"server"` \| `"application"` | Identifies whether **this** database is an auth store. `"server"` is the server-level admin auth database (`/api/auth/_serverauth/...`). `"application"` is an end-user auth database. `"none"` for regular data databases — this does **not** mean the data DB is unlinked. |
| `auth.enabled` | `boolean` | `true` when this database is linked to an auth database. Always present on list/get/create. |
| `auth.database` | `string` \| `null` | Linked auth database name, or `null` when unlinked. |
| `auth.keys` | omitted | Create, get and list omit `keys`. Linking a database mints no key (**BL-1464, 0.16.0**). A key is minted on a principal. |
| `options.memoryWeight` | `number` | The database's relative weight in the split of the server's memory budget between databases: `1` unless a declaration or [`PATCH /api/databases/{db}`](#patch-apidatabasesdb) set it. |
| `options.durability` | `string` | The level the database **runs at** while it is open, else the one it will open at (the registry's). A declared level is in force from the restart that reads it; before, the engine kept the last start's level for one more restart while this member already said the new one. |

**Internal database definition:**

Aouda-owned infrastructure storage that is not an operator or application data target. Managed via dedicated admin APIs (`/api/auth/_serverauth/...`, `/admin/config`, `/admin/notifications`), not the data-explorer dropdown.

| Database name | `isInternal` | `isAuthDatabase` | `authDatabaseKind` | Admin surface |
|---------------|:-----------:|:-----------------:|:-----------------:|---------------|
| `_serverauth` | `true` | `true` | `"server"` | `/api/auth/_serverauth/...` ([Access routes](access.md#access-routes)); its data routes answer `401` |
| `_settings` | `true` | `false` | `"none"` | `/admin/config`, `/admin/cluster`, `/admin/notifications`, the backup routes. No data route reads or writes it, whoever asks |
| `myapp` (data) | `false` | `false` | `"none"` | Data explorer |
| `auth` (app auth) | `false` | `true` | `"application"` | `/api/auth/auth/...`; the tables without a secret column through a statement that names `auth` |

**Filtering rule:**

```
Default list: include iff isInternal == false
?include=internal: include all (no filter)
```

**Breaking change note:** Clients that previously listed `_serverauth` or `_settings` from the default `GET /api/databases` response will no longer see them. Use `?include=internal` to retrieve the full catalog.

---

#### `GET /api/databases/{name}`

Direct lookup of a specific database by name. Returns the database if it exists and is still serving, regardless of `isInternal`, except `_settings`, which no caller reads through a data route (`403 AUTH_TABLE_SECRET`; it is listed by `?include=internal`).

**Credentials:** `read` on every table of that database. A wildcard statement no longer gives it for an auth or internal database ([Auth databases' tables](../../auth/authorization.md#auth-databases-tables), [Internal databases](../../auth/authorization.md#internal-databases)). Listing databases is a different ask (`manage` on `server`). No credential on the admin listener is `401 AUTH_CREDENTIAL_MISSING`.

**Metadata-only.** `auth` is always an object — `enabled` and `database`. `keys` is omitted. `auth.enabled: false` means unlinked; do not treat a missing or null `auth` as the signal (older servers omitted it).

**Success (200):**

```json
{
  "name": "myapp",
  "state": "Active",
  "createdAt": "2026-06-26T10:00:00.0000000Z",
  "options": {
    "maxMemoryShareBytes": null,
    "memoryWeight": 1,
    "defaultTemperature": "Auto",
    "durability": "strict",
    "replicationMode": "Replicate"
  },
  "auth": {
    "enabled": true,
    "database": "auth"
  },
  "isInternal": false,
  "isAuthDatabase": false,
  "authDatabaseKind": "none"
}
```

`options.durability` is the database's durability level — `strict`, `os`, `unlogged` or `memory` (**Lead S26, 0.6.0**; it replaces the boolean `options.enableWal`, which is gone). See [Write Path Durability](../../guides/write-durability.md).

`authDatabaseKind: "none"` on this payload is expected for a **data** database. Linkage is `auth.enabled` / `auth.database`.

**Waiting for a database to be usable:** poll this endpoint until **200** and `state=Active` (or use `/ready` for process readiness, then this for the named DB). Do not wait on `GET /health`.

**Error responses:**

| Status | Code | Condition |
|--------|------|-----------|
| `404` | `DATABASE_NOT_FOUND` | Unknown name, already dropped, or `Dropping` (engine already unrouted). You cannot poll `state` on a dropping name — 404 means it is gone from serving. List may still show `Dropping` until background cleanup finishes. |
| `401` | `AUTH_CREDENTIAL_MISSING` | No credential on the admin listener. A bad credential is `AUTH_KEY_MALFORMED` or `AUTH_CREDENTIAL_INVALID`. `UNAUTHORIZED` is not produced |

---

#### `GET /api/databases/{db}/token`

This node's current consistency token for the database (what a subsequent `AtLeast` read would wait for).

**Success (200):**

```http
HTTP/1.1 200 OK
X-Aouda-Token: 01a1b2c3d4e5f60708090a0b0c0d0e0f10111213
```

```json
{
  "database": "appdb",
  "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213"
}
```

Unknown database → 404 `DATABASE_NOT_FOUND`. Requires read authorization when the database has auth enabled.

---

#### `POST /api/databases`

Creates a new operator-facing database. The `isInternal` flag cannot be set by clients — it is always `false` for user-created databases. Internal databases are only created by Aouda bootstrap services.

**Credentials:** `manage` on `server`, the same ask as [`GET /api/databases`](#get-apidatabases). A credential without it is `403 AUTH_POLICY_DENIED`. `AUTH_KEY_ROUTE_MISMATCH` is not produced. Declaring the database in `aouda.json` is how a process creates one without this call.

**Request body:**

```json
{
  "name": "myapp",
  "durability": "strict",
  "replicationMode": "Replicate",
  "maxMemoryShareBytes": null,
  "defaultTemperature": "Auto",
  "schemaEvolution": "inferred",
  "kind": "data",
  "auth": { "enabled": true }
}
```

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| `name` | string | Yes | Database name. |
| `durability` | string | No | The database's durability level (**Lead S26, 0.6.0**): `strict` (default — WAL written through before a write is visible), `os` (WAL written to the operating system, not forced to disk), `unlogged` (no WAL; (**Lead S26c, 0.6.0**) emptied by an open that does not follow a clean close if it was being changed), `memory` (no WAL, no data files). Lower case, exactly these four: anything else — `"Strict"`, `"MemoryOnly"`, `"everysec"` — is **400** `INVALID_REQUEST` naming the four levels. Read at every open; tables that name no level inherit it. See [Write Path Durability](../../guides/write-durability.md#durability-levels-lead-s26-060). |
| `replicationMode` | string | No | `Replicate` (default) or `DoNotReplicate`. |
| `maxMemoryShareBytes` | number \| null | No | Cap on this database's share of the server's memory budget, in bytes (null: no cap). Responses carry it as `options.maxMemoryShareBytes`. |
| `defaultTemperature` | string | No | `Auto`, `HotOnly`, `ColdPreferred`. |
| `schemaEvolution` | string | No | The setting a table created in this database without one takes: `declarative` (default), `inferred` or `open`; anything else is `400`. See [Schema evolution](../../guides/schema.md#schema-evolution). Responses carry it as `options.schemaEvolution`. |
| `kind` | string | No | `"auth"` creates a standalone auth database. `"data"` or omit for a data database; both may include `auth`. `kind: "auth"` together with an `auth` object is rejected (400). |
| `auth.enabled` | bool | No | Shorthand: link to the single existing auth database (400 if none or more than one). |
| `auth.database` | string | No | Link to (or create) a named auth database. |

A member this body does not have — the retired `enableWal` and `dataDurability` (the level is `durability`: `"unlogged"`, `"memory"`), the old name of the memory cap, and the old signup members among them — is **400** `REQUEST_MEMBER_UNKNOWN`, naming the member, with a `remedy` that lists the members the body takes (before, each of those had its own `400 INVALID_REQUEST`, and a `null` was accepted).

Sign-up is not a member of this body. Set it with `PUT /api/auth/{authDatabase}/signup`. Create mints no key (**BL-1464, 0.16.0**).

**Success (201):** the same shape as GET. `auth` is `{ "enabled", "database" }` and has no `keys` member.

**409 `DATABASE_EXISTS`:** a database of that name exists. Names compare **without case**: after a restart as before it, `Bond` beside
a registered `bond` is this refusal, and `GET /api/databases/Bond` answers `bond` (a create in another case after a
restart replaced the registered database's entry, and its rows were served by nothing). It is also the answer when the name's directory
under `Databases/` holds files no registered database owns — what an interrupted drop leaves; the message names the directory, and
nothing is created or deleted.

```json
{
  "name": "myapp",
  "state": "Active",
  "auth": {
    "enabled": true,
    "database": "auth"
  },
  "isInternal": false,
  "isAuthDatabase": false,
  "authDatabaseKind": "none"
}
```

Poll `GET /api/databases/{name}` until `state=Active` before schema apply.

On the primary of a replica set, a replicated database's create answers `201` once a majority of the data-bearing members holds it; else `504 WRITE_CONCERN_TIMEOUT` — the database is created on that member, and a failover before a majority holds it can lose it. A standalone, a one-member set and a `DoNotReplicate` database answer at once.

**409 `REPLICA_SET_ROOT_BUDGET_EXCEEDED`:** on a member of a replica set, a replicated database's create that would make a member hold more replicated databases — live, and dropped ones still kept — than the set's root budget (the [status route](backup-and-cluster.md#get-adminreplicationstatus)'s `rootBudget`, 256: every election message carries each one). Nothing is created. Drop a replicated database you no longer need, or create this one with `replicationMode: DoNotReplicate`.

---

#### `PATCH /api/databases/{db}`

Changes a database's memory share cap or memory weight after create.

**Credentials:** `manage` on `server`, as [`POST /api/databases`](#post-apidatabases): the split of the server's memory between databases
is a server resource, and raising one database's weight or cap takes memory from every other. `manage` on the database alone is refused.
Refused on a read-only node (`503 READ_ONLY`), as drop and quarantine are.

**Request body** — every member optional, at least one present; a member left out (or `null`) is unchanged:

```json
{ "maxMemoryShareBytes": 1073741824, "memoryWeight": 2 }
```

| Field | Type | Notes |
|-------|------|-------|
| `maxMemoryShareBytes` | number | Cap on the database's share of the server's memory budget, in bytes. `0` removes the cap; negative is `400`. |
| `memoryWeight` | number | The database's relative weight in the split of the server's memory budget between databases: greater than `0`, at most `1000000`. |

Any other member — `durability`, `replicationMode`, the write concern — is `400 REQUEST_MEMBER_UNKNOWN`: those are set at create or by
the declaration. So is `defaultTemperature`: a database's default temperature does not decide the temperature of a new table yet (a
table created without one is `Auto`), so a change here would do nothing. An empty body or a value out of range is `400 INVALID_REQUEST`; an unknown (or dropping) database `404
DATABASE_NOT_FOUND`; an internal database (`_serverauth`, `_settings`) `400`; a database that is not `Active` (quarantined) `400`.

**Success (200):**

```json
{
  "database": { "name": "myapp", "state": "Active", "options": { "maxMemoryShareBytes": 1073741824, "memoryWeight": 2, "defaultTemperature": "Auto", "durability": "strict", "replicationMode": "Replicate" }, "…": "…" },
  "effects": { "maxMemoryShareBytes": "live", "memoryWeight": "live" },
  "restartRequired": []
}
```

`database` is the database as [`GET /api/databases/{name}`](#get-apidatabasesname) answers it, after the change. `effects` says, for
each member the request named, what it did:

| Effect | Meaning |
|--------|---------|
| `live` | In force now. The database is open: every database's share of the server's memory was recomputed and pushed (each one's budget, read cache cap, hot-byte budget and ceiling). Usage above a smaller share is brought down by the server's memory pass over the next seconds, not by this request. |
| `restartRequired` | Saved; in force when the database next opens (a server start). Listed in `restartRequired` too. |
| `unchanged` | The request restated the current value; nothing was written. |

**409 `DECLARED_IN_CONFIGURATION`:** the database is declared in the declaration file, and the start writes every operational member
of a declared database from the file, so a runtime change would not survive a restart. A member whose value would change is refused,
the message's pointer naming it (`/databases/myapp/memoryWeight`); a member that restates the current value passes. Change the file
instead (a reload lists the change under `restartRequired`; a restart applies it).

---

#### `DELETE /api/databases/{db}`

Drops a database. Returns `204 No Content` immediately after the foreground switch. Needs `manage` on that database. No credential on the admin listener is `401 AUTH_CREDENTIAL_MISSING`. A credential without that `manage` is `403 AUTH_POLICY_DENIED`.

**How it works (async, crash-safe):**

The endpoint performs a fast foreground switch, then returns `204`. All cleanup happens in the background via the persistent job queue:

1. **Foreground (synchronous, completes before 204):**
   - Verifies the database is in `Active` state (→ `404` if not found).
   - Removes the engine from query routing.
   - Persists `Dropping` state in `databases.json` (atomic write).
   - Writes a `DropDatabase` job record to `pending_jobs.json` (atomic write, crash-safe).
   - Returns `204 No Content`.

2. **Background (asynchronous, via `PendingOpsWorker` + `DropDatabaseJobHandler`):**
   - Phase 1: Engine `DropDisposeAsync` — the database's branch opens still in flight end first, then its branch engines, then its engine (a branch's bulk load past the close's bounds is retried before the database goes; every step of a drop dispose runs even when one fails, the first failure reported after the last; **0.20.0**); skips HRA snapshot (data is discarded, not persisted).
   - Phase 2: Directory delete — `Directory.Delete(path, recursive)` with exponential-backoff retry (1 s → 2 s → … → 30 s cap).
   - Phase 3: Registry completion — removes the database from `databases.json` entirely.

   An entry leaves `databases.json` only when its directory is gone. A directory that cannot be deleted —
   by the job, or by a start that finds the database still `Dropping` — keeps the entry, the name stays taken (a create of it is `409
   DATABASE_EXISTS`), the start's log says why, and the next start retries.

**Crash safety:** the job record in `pending_jobs.json` is written before `204` is returned. On any restart, `PendingOpsWorker.StartAsync` loads all `Running`/`Interrupted` jobs and re-executes them. On the recovery path, engine dispose (Phase 1) is skipped because the engine is no longer in memory; the worker proceeds directly to directory delete and registry completion.

**Idempotency:** Re-issuing `DELETE` while a drop is already in progress returns `204` without enqueuing a second job.

**On the primary of a replica set**, a replicated database is dropped by a frame: its log's last frame (`DatabaseDropped`), written through, after which the database's files go and its name is free on that member; every member drops it when its apply reaches that frame. The call answers `204` once a majority of the data-bearing members holds the drop — whatever the database's write concern — else `504 WRITE_CONCERN_TIMEOUT`: the database is dropped on that member, and a failover before a majority holds the drop can bring it back (then drop it again). A quarantined replicated database is refused there (`400`: unquarantine it first). A standalone, a one-member set and a `DoNotReplicate` database drop as described above.

**Error responses:**

| Status | Code | Condition |
|--------|------|-----------|
| `404` | `DATABASE_NOT_FOUND` | Database does not exist or is already dropped |
| `401` | `AUTH_CREDENTIAL_MISSING` | No credential on the admin listener. A bad credential is `AUTH_KEY_MALFORMED` or `AUTH_CREDENTIAL_INVALID`. `UNAUTHORIZED` is not produced |
| `403` | `AUTH_POLICY_DENIED` | The credential's statements do not `manage` this database. `FORBIDDEN` is not produced |
| `504` | `WRITE_CONCERN_TIMEOUT` | On a replica set's primary: dropped on that member, the drop not acknowledged by a majority in time |

---

#### `POST /api/databases/{db}/quarantine`

Takes a database out of service on purpose. Returns `204 No Content`; the database stops being served and the decision is persisted: a restart keeps it quarantined. Needs `manage` on that database. The declaration does not declare quarantine: it is operator state. A database the server itself quarantined (a failed open, a failed point-in-time restore, a restore that did not complete) is in the same state; `GET /api/databases/{name}` shows it.

| Status | Code | Condition |
|--------|------|-----------|
| `404` | `DATABASE_NOT_FOUND` | Database does not exist |
| `400` | `INVALID_REQUEST` | The request was refused as invalid (the message says why) |

---

#### `POST /api/databases/{db}/unquarantine`

Clears the quarantine and reopens the database: `204 No Content` when it opens. Needs `manage` on that database. Fix the cause first: the reopen runs the same checks as any open, so a database that was quarantined for a reason that still holds is refused again and **stays quarantined**.

| Query parameter | Default | Meaning |
|---|---|---|
| `salvagePastCorruptWal` | `false` | Open past a damaged write-ahead-log frame: the damaged frame is skipped by its length and the frames after it are applied; **the skipped frame's writes are lost**. The choice is logged and counted. Leave it `false` unless the message of the refusal told you to and you accept the loss (the alternative is a restore from a backup) |

| Status | Code | Condition |
|--------|------|-----------|
| `404` | `DATABASE_NOT_FOUND` | Database does not exist |
| `400` | `INVALID_REQUEST` | The request was refused as invalid (the message says why) |
| `503` | `LEGACY_WAL_PRESENT` | A leftover `insert.wal` from an older layout is in the database; it is refused again and the database stays quarantined |
| `503` | `RESTORE_INCOMPLETE` | A restore of this database did not complete; it stays quarantined until a restore of it completes |
| `503` | `DATABASE_QUARANTINED` | The reopen was refused again and the database stays quarantined; the message says why. For a damaged WAL segment it is the coded refusal `FILE_FORMAT_REFUSED: kind=wal-segment`, naming the segment and the position and the way on: `salvagePastCorruptWal=true`, or a restore |

---

#### `POST /api/databases/{db}/checkpoint`

Flushes every table of the database into segments and writes a checkpoint **now** — what the
server's own checkpoint does when its log grows or its interval passes — so the next open replays the write-ahead log from a later
position. Needs `manage` on that database; refused on a node that cannot accept writes (`503 READ_ONLY`). No body.

| Query parameter | Default | Meaning |
|---|---|---|
| `timeoutSeconds` | `30` | The longest the server works on the request, `1`–`120`. Past it the checkpoint is stopped: `503 MAINTENANCE_TIMED_OUT`; the tables it flushed stay flushed and no checkpoint is written |

**Response:**

```json
{
  "database": "mydb",
  "redoStartBefore": 1024,
  "redoStartAfter": 90210,
  "walHeadPosition": 90400,
  "durationMs": 33,
  "asOf": "2026-12-02T10:00:02Z"
}
```

`redoStart*` is the write-ahead-log position the next open replays from; `walHeadPosition` is the log's head when the checkpoint
returned. **The checkpoint frees no log space by itself:** retention deletes the log below the redo start once the next flush has
moved its delete boundary, one flush behind the checkpoint (BL-1707) — the log of a database shrinks after its next flush, not after
this call.

| Status | Code | Condition |
|--------|------|-----------|
| `400` | `INVALID_REQUEST` | `timeoutSeconds` outside `1`–`120` |
| `404` | `DATABASE_NOT_FOUND` | Database does not exist |
| `409` | `MAINTENANCE_NOT_APPLICABLE` | The database has no write-ahead log; nothing was done |
| `503` | `MAINTENANCE_TIMED_OUT` | Stopped at `timeoutSeconds` (with `Retry-After`) |
| `503` | `READ_ONLY` | This node does not accept writes; checkpoint on the primary |

#### `GET /api/databases/{db}/inspect`

(**StudioControl S15**; the route is older) A **catalog-only** report on one database: it reads the catalog and the write-ahead-log
manifest, never opens an engine and never replays the log, so it answers for a database that is **quarantined** or will not open. Needs
`manage` on that database. No body, no query parameters.

**Response** `200 OK` (a member that does not apply is absent, not `null`):

```json
{
  "name": "mydb",
  "root": "primary",
  "state": "Quarantined",
  "quarantineReason": "OpenFailed",
  "quarantinedAtUtc": "2026-12-02T09:15:00Z",
  "quarantineMessage": "FILE_FORMAT_REFUSED: kind=wal-segment …",
  "tableCount": 2,
  "tableNames": ["orders", "customers"],
  "legacyWalBytes": 0,
  "walBytesOnDisk": 67108864,
  "walBytesReclaimable": 33554432,
  "earliestRecoverablePitrPosition": 1048576,
  "segmentCount": 12,
  "walHeadPosition": 90400,
  "redoStartPosition": 90210,
  "resumePosition": 90210,
  "corruptPosition": 90300,
  "projectedRecoveryBytes": 190,
  "slots": [{ "name": "backup", "type": "Backup", "lastConsumedPosition": 1048576 }],
  "openAttempts": { "attemptCount": 3, "inProgress": false, "lastError": "…", "lastAttemptUtc": "2026-12-02T09:15:00Z", "resumePosition": 90210, "reason": "…" },
  "branches": []
}
```

| Field | Type | Description |
|---|---|---|
| `name`, `root` | string | The database, and which log the report describes: `primary` for the database's own, a branch's name for a report in `branches`. |
| `state` | string | The registry's state (for example `Active`, `Quarantined`). Absent in a branch's report. |
| `quarantineReason`, `quarantinedAtUtc`, `quarantineMessage` | string, string, string | Why and when the database was quarantined, and the message the refusal gave. Absent when it is not quarantined (a branch's report carries none). |
| `tableCount`, `tableNames` | number, string[] | The tables in the catalog. |
| `legacyWalBytes` | number | Bytes of a leftover `insert.wal` from an older layout (such a file makes an unquarantine refuse with `LEGACY_WAL_PRESENT`). |
| `walBytesOnDisk` | number | Bytes of write-ahead-log segments on disk. |
| `walBytesReclaimable` | number | Bytes of whole segments below the lowest slot position, which retention may delete; `0` when there are no slots (an empty slot list does not mean everything is reclaimable). |
| `earliestRecoverablePitrPosition` | number, optional | The backup slot's position: the earliest log position a point-in-time restore can reach. Absent when no backup slot exists. |
| `segmentCount` | number | WAL segments in the manifest. |
| `walHeadPosition`, `redoStartPosition`, `resumePosition`, `corruptPosition` | number, optional | The log's head, where the next open replays from, where an interrupted open resumes, and the first damaged position. Each is absent when the catalog does not hold it. |
| `projectedRecoveryBytes` | number | The log bytes the next open would replay (head less redo start). |
| `slots` | array | The WAL slots (`name`, `type`, `lastConsumedPosition`) that hold the log. |
| `openAttempts` | object, optional | When the server tried to open the database: `attemptCount`, `inProgress`, `lastError`, `lastAttemptUtc`, `resumePosition`, `reason`. |
| `branches` | array | The same report for each branch's own log. |

| Status | Code | Condition |
|---|---|---|
| `404` | `DATABASE_NOT_FOUND` | The database does not exist |

SDK: `client.databases.inspect(db)` ([TypeScript client](../../clients/typescript.md)).

#### `GET /api/databases/{db}/jobs` and `GET /api/databases/{db}/jobs/{jobId}`

(**StudioControl S15**; the routes are older) The server's persisted background jobs that belong to a database, as `PendingJobStore`
holds them: a column rewrite after a type change, a database drop that survives a crash, and the like. They are read-only; there is no
route that starts, cancels or retries a job. (**Bulk-load** sessions are not here: see [Bulk Load](bulk-load.md#bulk-load-api); backup jobs are
`GET /admin/backup/jobs/{id}`.) Needs `read` on every table of the database (`<db>/table/*`; a statement naming one table does not
cover it).

`GET …/jobs` answers `200 OK`:

```json
{
  "database": "mydb",
  "jobs": [
    {
      "id": "0b6f3c5e-6a4e-4f52-9a49-0a8f5f4f6a10",
      "type": "ColumnRewrite",
      "state": "Running",
      "createdAt": "2026-12-02T09:00:00Z",
      "startedAt": "2026-12-02T09:00:01Z",
      "params": { "databaseName": "mydb", "tableName": "orders" }
    }
  ]
}
```

`GET …/jobs/{jobId}` answers one such job object (`jobId` is a GUID).

| Field | Type | Description |
|---|---|---|
| `id` | string | The job's GUID. |
| `type` | string | The job type, for example `ColumnRewrite`, `PkIndexRebuild` or `DropDatabase`. |
| `state` | string | `Pending`, `Running`, `Done`, `Failed` or `Interrupted` (cut off by a shutdown; it is run again at the next start). |
| `createdAt` | string | When it was queued (UTC). |
| `startedAt`, `completedAt` | string, optional | When it started and ended; absent until then. |
| `error` | string, optional | Why a `Failed` job failed. |
| `params` | object or string | The job's parameters as the server stored them: the parsed JSON object, or the raw text when it is not JSON. Its members depend on `type`. |

Which jobs a database lists: a `ColumnRewrite` or `DropDatabase` job only when its parameters name this database (a job whose
parameters are missing or malformed is left out, not shown under every database); a job of another type whose parameters name no database
is listed under every database.

| Status | Code | Condition |
|---|---|---|
| `404` | `DATABASE_NOT_FOUND` | The database does not exist |
| `404` | `NOT_FOUND` | (`…/jobs/{jobId}`) No such job, or the job belongs to another database |

---



#### `POST /api/databases/{db}/query`

Run a **query spec**: one JSON document that names the sources a read draws from, how they join, how rows are filtered, grouped and projected, and how the result is ordered and paged. Only `database` and `from` are required. One spec is the body of this route, of the [branch query](schema-and-branches.md#post-apidatabasesdbbranchesnamequery), of a [materialized query's create](materialized-queries.md#materialized-query-endpoints), of a stored [named query](named-queries.md#named-queries) and of a realtime `subscribe`; each of those surfaces refuses the stages it cannot serve ([Restrictions per surface](#restrictions-per-surface)). A spec is read strictly: a member it does not have is `400 REQUEST_MEMBER_UNKNOWN`, and a member of the shape that protocol 3 used is `400 QUERY_FORM_RETIRED` naming its replacement ([Retired members](#retired-members)).

**Query Parameters:**

| Param | Default | Description |
|-------|---------|-------------|
| `format` | — | (**Lead S12, 0.6.0**) **Removed.** Any `format=` (even `columnar`) is refused `400 INVALID_FORMAT`; the JSON result is always column arrays (below), and frames are asked for with `Accept` |
| `readPreference` | `Primary` | Read preference (overrides header) |
| `at_least` | _(omitted)_ | Consistency token. Wins over `X-Aouda-Token`. |
| `waitMs` | 250 when gate active | Freshness wait; cap 30 000 |
| `onExceeded` | role-aware (`wait` on Primary/Standalone; `fetchPrimary` on a secondary) | `wait` \| `fetchPrimary` \| `fail` |
| `maxLagBytes` / `maxLagSeconds` / `maxStalenessMs` | unset | Lag budget (time is measured staleness) |
| `readYourWrites` | _(alias / fail-safe)_ | Call-site tighten only |

**Request Body:**

A left join, two tables, the joined column renamed:

<!-- golden: join-left -->
```json
{
  "database": "shop",
  "from": { "table": "customers", "as": "c" },
  "joins": [
    {
      "type": "left",
      "source": { "table": "regions", "as": "r" },
      "on": [
        {
          "left":  { "type": "colRef", "col": "regionId", "source": "c" },
          "right": { "type": "colRef", "col": "id", "source": "r" }
        }
      ]
    }
  ],
  "select": [
    { "expr": { "type": "colRef", "col": "name", "source": "c" } },
    { "expr": { "type": "colRef", "col": "name", "source": "r" }, "as": "region" }
  ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "id", "source": "c" } } ]
}
```

<!-- golden: join-left -->
```json
{
  "columns": ["name", "region"],
  "types": ["String", "String"],
  "data": [
    ["Ada", "Bo", "Cy", "Di", "Ed"],
    ["North", "South", "North", null, "East"]
  ],
  "rowCount": 5
}
```

Every member is camelCase and exact, and absent when not used. Stages run in this order: `from` and `joins` (each source filtered, then joined), `where`, `group`, `having`, `select`, `distinct`, `orderBy`, then the page (`offset`, `limit`, `after`).

| Member | Type | Default | Meaning and refusals |
|--------|------|---------|----------------------|
| `database` | string | — (required) | Database name; must equal the path's `{db}` (compared exactly). Missing: `400 MISSING_DATABASE` at `/database`. Another database: `400 INVALID_REQUEST`, `details` `pathDatabase=… bodyDatabase=…` |
| `from` | `Source` | — (required) | The first source: a table, or a materialized query's result by its name. Missing: `400 INVALID_REQUEST` |
| `joins` | `Join[]` | none | At most **8**, applied left to right in the order written (`QUERY_TOO_MANY_JOINS`). See [Joins](#joins) |
| `where` | `Expr` of type `Bool` | every row | A predicate over every source that contributes columns. See [Where Clause](#where-clause). Not `Bool`: `QUERY_EXPR_TYPE` |
| `group` | `Group` | none | `by` + `aggregates`, or `by` + `pick`. See [Aggregates and GROUP BY](#aggregates-and-group-by). Otherwise `QUERY_STAGE_INVALID` |
| `having` | `Expr` of type `Bool` | every group | A predicate over the group's outputs; only with `group.aggregates` (`QUERY_STAGE_INVALID`) |
| `select` | `SelectItem[]`, at least 1 | the [default projection](#select-and-output-names) | The output columns, in order. Names unique ignoring case (`QUERY_OUTPUT_NAME_REQUIRED`, `QUERY_OUTPUT_NAME_DUPLICATE`) |
| `distinct` | boolean | `false` | One row per distinct `select` output row |
| `orderBy` | `OrderItem[]`, at least 1 | no order | At most **8** keys (`ProtocolConstants.MaxOrderByColumns`; more is `QUERY_STAGE_INVALID`). A key of type `Guid`, an array or a vector is `QUERY_EXPR_TYPE` |
| `offset` | integer, or a `param` node | `0` | Rows to skip. `≥ 0`; above 0 needs `orderBy` and excludes `after` (`QUERY_STAGE_INVALID`) |
| `limit` | integer, or a `param` node | `1000` | `1` to `10000`. `0`, a negative number and a larger value are refused, **never capped**: `400 QUERY_LIMIT_OUT_OF_RANGE` at `/limit`. `offset + limit` may not pass `Aouda:Query:MaxResultRows` (default 1 000 000; `QUERY_LIMIT_OUT_OF_RANGE` at `/offset`) |
| `after` | string | none | The previous page's `nextCursor`. Needs `orderBy`; excludes `offset` above 0. See [Pages](#order-distinct-and-pages) |
| `params` | object of scalars (and arrays for `in` / `nin`) | none | Values for the spec's `param` nodes. Every parameter referenced must be bound (`QUERY_PARAM_UNBOUND`) and every value given must be referenced (`QUERY_PARAM_UNUSED`) |
| `window`, `with`, `union` | — | — | **Reserved**: parsed, then refused `400 QUERY_FEATURE_RESERVED` with `path` at the member |

A server whose `Aouda:Query:MaxResultRows` is set to a positive value below 1000 refuses a spec **without** a `limit`: the default of 1000 would pass the ceiling (`400 QUERY_LIMIT_OUT_OF_RANGE`, at `/limit`). Send a `limit` within the ceiling.

**Sources.** A `Source` names where rows come from:

| Member | Type | Meaning |
|--------|------|---------|
| `table` | string | A table, or a materialized query's result by its name. Names are exact: `orders` and `ORDERS` are two tables (`TABLE_NOT_FOUND`, 404, `path` at the member) |
| `as` | string | The source's alias, `^[A-Za-z_][A-Za-z0-9_]{0,63}$` (no dot). Default: the table's name. Unique among the query's sources, compared ignoring case (`QUERY_SOURCE_ALIAS_DUPLICATE`), matched exactly. The same table twice is two sources with two aliases |
| `filter` | `Expr` of type `Bool` | A predicate on this source alone, applied **before** any join. On the null-supplying side of an outer join it removes rows from the side, not from the result |
| `crossPartitionAccess` | boolean | Waives the [partition guard](#the-partition-guard) for this source only. Default `false` |
| `query`, `nearest`, `search`, `traverse`, `ref` | — | **Reserved** source kinds (`QUERY_FEATURE_RESERVED`) |

**The partition guard.**
{: #the-partition-guard}

A source that is a partitioned table needs every partition-key column constrained by `eq` or `in` in the source's own predicates — its `filter`, and the `where` conjuncts that name that source alone — or `"crossPartitionAccess": true` on that source (the caller's row rule is not a filter the caller wrote and does not satisfy it): without either, the read is refused `400 PARTITION_FILTER_REQUIRED` with `path` at the source (`/from`, `/joins/0/source`). The guard is applied **per source** — a joined source is guarded as the first one is ([partition-filter rule](../../guides/partitioning.md#partition-filter-rule-p40)). It is a **cost waiver and nothing else**: it never widens what the caller sees. A caller whose `read` statement has a `where` sees exactly the rows it admits, with the flag or without; one with no `read` statement on the table is still refused. The flag is honoured on the admin listener only; the data-plane listener serves no ad hoc spec, and on a named query's call it is ignored there (**BL-1227, 0.9.0**; [browser-tier rule](../../guides/browser-tier-read-limits.md#crosspartitionaccess-on-the-data-plane-listener)).

<!-- golden: cross-partition-access -->
```json
{
  "database": "shop",
  "from": { "table": "events", "crossPartitionAccess": true },
  "select": [ { "expr": { "type": "colRef", "col": "id" } } ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "id" } } ]
}
```

Without the flag, and with no filter on `tenant`, the same body is refused:

<!-- golden: refuse-partition-filter -->
```json
{
  "error": "Table 'events' is partitioned by tenant: filter on it, or set crossPartitionAccess on this source.",
  "code": "PARTITION_FILTER_REQUIRED",
  "path": "/from"
}
```

**Where Clause:**
{: #where-clause}

`where` — and a source's `filter`, `having`, a join's `on` and every other place a query tests a row — is an **expression** (`Expr`) of type `Bool`. A row is kept only when the predicate is **true**: unknown is not kept. An `Expr` is an object with a `type`:

| `type` | Members (required in **bold**) | Meaning |
|--------|--------------------------------|---------|
| `literal` | **`value`** | A JSON scalar: string, number, boolean or `null`. An object or an array is never a value (`400 INVALID_REQUEST`) |
| `colRef` | **`col`**, `source` | A column. `col` is matched exactly (case-sensitive); `source` is an alias, optional when the column is unique among the sources in scope |
| `param` | **`name`** | A value from the spec's `params`; also the value of `limit` and `offset` |
| `arithmetic` | **`op`** (`+` `-` `*` `/`), **`left`**, **`right`** | Arithmetic over numbers |
| `coalesce` | **`args`** (at least 1) | The first argument that is not null |
| `conditional` | **`when`** (an `Expr` of type `Bool`), **`then`**, **`else`** | `then` where `when` is true; `else` where it is false **or unknown** (SQL `CASE`) |
| `call` | **`fn`**, **`args`**, `ignoreCase` | A function (below). Comparisons, logic and null tests are calls |
| `ifParam` | **`param`**, **`then`** | An optional predicate: true when the parameter is not given, else `then`. Only in a [named query's](named-queries.md#named-queries) or a named mutation's definition, as a conjunct; anywhere else `400 NAMED_QUERY_OPTIONAL_PREDICATE_INVALID` |
| `cellRef` | **`table`**, **`key`**, **`column`** | A [formula's](../../guides/formulas.md#references) read of another cell. Anywhere else: `400 EXPR_CELLREF_NOT_ALLOWED` |

An expression is at most 32 nodes deep, and a spec holds at most 4 096 nodes in all (`400 QUERY_EXPR_TOO_LARGE`). A function whose name is not in the table, or with the wrong number of arguments, is `400 SCHEMA_EXPR_UNKNOWN_FUNCTION` at the node's `fn`.

One predicate, `in` over strings without regard to case:

<!-- golden: where-in-ignore-case -->
```json
{
  "database": "shop",
  "from": { "table": "customers" },
  "where": {
    "type": "call", "fn": "in", "ignoreCase": true,
    "args": [
      { "type": "colRef", "col": "tier" },
      { "type": "literal", "value": "GOLD" }
    ]
  },
  "select": [ { "expr": { "type": "colRef", "col": "id" } } ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "id" } } ]
}
```

**Functions** (`call.fn`; names are case-sensitive). An argument marked *literal* must be a `literal` node: a `param` or any other node there is `400 QUERY_EXPR_TYPE`.

| `fn` | Arguments | Result |
|------|-----------|--------|
| `eq`, `ne`, `gt`, `gte`, `lt`, `lte` | 2 | `Bool`. `ignoreCase` on `eq` and `ne` over strings |
| `and`, `or` | at least 2 `Bool` | `Bool` (three-valued) |
| `not` | 1 `Bool` | `Bool` |
| `isNull`, `isNotNull` | 1 | `Bool`; never unknown |
| `in`, `nin` | at least 2: the probe, then the list (literals, or one `param` bound to an array) | `Bool`; `ignoreCase` over strings |
| `like` | 2: String, String pattern | `Bool`; `ignoreCase` |
| `upper`, `lower`, `trim` | 1 String | String |
| `concat` | at least 1 | String; a null argument makes the result null |
| `substring` | 2–3: String, Int start, Int length | String |
| `round` | 2: number, *literal* Int digits | the input type |
| `roundTo` | 2: number, *literal* number step | the input type |
| `cast` | 2: value, *literal* type name — `Int32` `Int64` `Double` `Float32` `Byte` `Int16` `UInt16` `UInt32` `UInt64` `String` `Timestamp` `Date` or `Decimal(p,s)` | the named type |
| `min`, `max` (scalar) | at least 2 numbers | the widened numeric type |
| `abs` | 1 number | the input type |
| `if` | 3: `Bool`, then, else | the branches' type |
| `dateTrunc` | 2: *literal* unit, Timestamp or Date | the input type |
| `dateBin` | 3–4: Timestamp, *literal* positive Int amount, *literal* fixed unit, *literal* Timestamp origin | Timestamp |
| `datePart` | 2: *literal* part, Timestamp or Date | Int32 |
| `dateAdd` | 3: Timestamp or Date, Int amount (any expression), *literal* unit | the input type |
| `dateDiff` | 3: *literal* unit, start, end | Int64 |
| `now` | 0 | Timestamp: the server's UTC clock, read **once per query** |

Units: `millisecond`, `second`, `minute`, `hour`, `day`, `week`, `month`, `quarter`, `year` (`dateBin`: `millisecond` to `week`). Parts: `year`, `quarter`, `month`, `week`, `day`, `dayOfWeek`, `dayOfYear`, `hour`, `minute`, `second`, `millisecond`. Weeks are ISO weeks, from Monday. Every date function works in UTC; a third argument naming a zone is reserved. `arrayContains`, `arrayLength`, `element` and window-function names are reserved (`QUERY_FEATURE_RESERVED`).

**Values and types.** A literal or a parameter takes the type of what it meets: `"2026-11-30T00:00:00Z"` compared with a `Timestamp` column is a `Timestamp`, `"12.50"` or `12.50` compared with a `Decimal(18,2)` column is a decimal. A `Timestamp` literal is ISO-8601 text (any offset; none means UTC), a `Date` is `yyyy-MM-dd`; text that is no time of its column's type is `400 QUERY_EXPR_TYPE` naming it. A literal with no typed operand is an `Int64` (an integral number), a `Double` (any other number), a `String` or a `Bool`. In a float context the strings `"NaN"`, `"Infinity"` and `"-Infinity"` are accepted. Arithmetic on two integers is `Int64` (an overflow is null), with a `Double` is `Double`, with a decimal is `Decimal(38,s)`; types that never compare are `QUERY_EXPR_TYPE`. Integers compare exactly at any width; strings by Unicode code point (ordinal, case-sensitive: `"Z"` sorts before `"a"`); `Guid` and `Bool` by equality only. A float compares in the order the sort uses: `NaN` equals `NaN` and is greater than every number.

**Nulls (three-valued logic).** A comparison, `like`, `in` or `nin` with a null operand is **unknown**, not false: `eq`, `ne`, `gt`, `gte`, `lt`, `lte` and `nin` all leave out rows whose column is null. `and` is false if any argument is false, `or` is true if any is true, `not` keeps unknown. To select nulls write `isNull` / `isNotNull`: comparing with a `null` literal (or a parameter bound to `null`) is `400 QUERY_NULL_COMPARISON`, "use `isNull`". An error inside a row — a division by zero, an overflow, a cast that does not parse, a date out of range — makes that **value null** (a predicate that meets one is unknown for that row); it never refuses the query, and so can never tell a caller that a row it may not read exists.

<!-- golden: where-is-null -->
```json
{
  "database": "shop",
  "from": { "table": "customers" },
  "where": { "type": "call", "fn": "isNull", "args": [ { "type": "colRef", "col": "tier" } ] },
  "select": [ { "expr": { "type": "colRef", "col": "id" } } ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "id" } } ]
}
```

**Case-insensitive comparison (`ignoreCase`).** `eq`, `ne`, `in`, `nin` and `like` take `"ignoreCase": true` on the `call`, **over strings only** (any other function, or a non-string operand, is `QUERY_EXPR_TYPE`). Default `false`. Matching is ordinal and case-insensitive (`StringComparison.OrdinalIgnoreCase`), not a locale collation. It does not change that primary-key and unique-column uniqueness stays case-sensitive, so a case-insensitive `eq` against such a column can return more than one row; it never satisfies the [partition-filter rule](../../guides/browser-tier-read-limits.md); and it skips zone-map and bloom-filter pruning for that predicate.

**`like` semantics:**
{: #like-semantics}

- `%` matches any sequence of characters, including none. `_` matches exactly one character.
- `\` escapes `%`, `_`, or `\` itself. A pattern that ends in a lone `\`, or escapes anything else, is `400 QUERY_EXPR_TYPE`.
- Matching is **ordinal and case-sensitive** by default, the same as `eq` on a String column — add `"ignoreCase": true` for a case-insensitive match.
- A **null** value never matches — not even `"%"` (`NULL LIKE x` is unknown).
- The pattern is a *pattern*, not a comparand: `like` over a non-String operand is `QUERY_EXPR_TYPE`.
- `like` does **not** satisfy the [partition-filter rule](../../guides/browser-tier-read-limits.md), even for a pure prefix pattern, and there is no index acceleration: it is a scan of the column.

An `in` / `nin` list needs at least one item, and an item is never null (`QUERY_NULL_COMPARISON`).

**Parameters.** A `param` node stands for any literal, and for the value of `limit` and `offset`; the spec's `params` binds it. A parameter is typed by its context as a literal is, and a JSON array is legal only as an `in` / `nin` list. A parameter binds **values**, never names: a column, an alias, a function or a table is never a parameter.

<!-- golden: params-ad-hoc -->
```json
{
  "database": "shop",
  "from": { "table": "customers" },
  "where": {
    "type": "call", "fn": "and",
    "args": [
      { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "tier" }, { "type": "param", "name": "t" } ] },
      { "type": "call", "fn": "in", "args": [ { "type": "colRef", "col": "regionId" }, { "type": "param", "name": "rs" } ] }
    ]
  },
  "select": [ { "expr": { "type": "colRef", "col": "id" } } ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "id" } } ],
  "params": { "t": "silver", "rs": [1, 3] }
}
```

**Select and output names.**
{: #select-and-output-names}

`select` is a list of `{ "expr", "as" }`: any expression is an output, including after a join, a group or `distinct`. `as` is 1 to 128 characters and may be left out only on a bare `colRef`, whose name is then the column's (any other expression without `as` is `400 QUERY_OUTPUT_NAME_REQUIRED`). Two outputs whose names are equal ignoring case are `400 QUERY_OUTPUT_NAME_DUPLICATE`. A computed output is nullable and typed from its expression; a column that does not exist is `400 COLUMN_NOT_FOUND` at its `col`.

When `select` is absent the **default projection** answers: with one source, every column of it in catalog order under its own name; with joins, the columns of every source that contributes columns (not a `semi` or `anti` source), in source order then catalog order, each named **`<alias>.<column>`** (`c.id`, `r.name`: the alias is the table's name when none is given); with a `group`, its outputs in order (keys, then aggregates).

<!-- golden: join-inner-default-projection -->
```json
{
  "columns": ["c.id", "c.name", "c.regionId", "c.tier", "r.id", "r.name"],
  "types": ["Int64", "String", "Int64", "String", "Int64", "String"],
  "data": [
    [1, 2, 3, 5],
    ["Ada", "Bo", "Cy", "Ed"],
    [1, 2, 1, 3],
    ["gold", null, "silver", "silver"],
    [1, 2, 1, 3],
    ["North", "South", "North", "East"]
  ],
  "rowCount": 4
}
```

That is the answer to an inner join of `customers as c` and `regions as r` on `c.regionId = r.id`, with no `select`. A [named query's](named-queries.md#named-queries) definition must write its `select`: it has no default projection.

**Joins.**
{: #joins}

A `Join` adds a source to the rows so far:

| Member | Type | Meaning |
|--------|------|---------|
| `type` | `inner` (default), `left`, `right`, `full`, `cross`, `semi`, `anti` | `asof` is reserved (`QUERY_FEATURE_RESERVED`) |
| `source` | `Source` | The joined source, with its own `as`, `filter` and `crossPartitionAccess` |
| `on` | `{ "left", "right" }[]`, at least 1 | The equality keys. Each pair's `left` is an expression over the sources **before** this join, its `right` an expression over the joined `source`; a pair that reads the wrong side is `400 QUERY_JOIN_KEY_SIDE`. A pair's `op` is reserved. Absent on a join that is not `cross`, or present on `cross`: `QUERY_STAGE_INVALID` |

- `inner`, `left`, `right` and `full` are SQL's. `cross` pairs every row. `semi` keeps a left row that has at least one match, once, with the left columns only; `anti` keeps a left row that has none (including a row whose key is null: SQL's `NOT EXISTS`). A `semi` or `anti` source contributes **no columns**: it can be named only in its own `filter` and `on`.
- Joins are **left-deep, in the order written**: `((from ⋈ j₁) ⋈ j₂) …`. At most **8** (`400 QUERY_TOO_MANY_JOINS` at `/joins`).
- A **null key never matches**. An outer join answers the unmatched row with nulls for the other side.
- **Join keys of two numeric types join by value**: an `Int32` key meets a `Double` `2.0`, an `Int64` a `Decimal(p,s)` `2.00`, an `Int64` a `UInt64` of the same value. Two key types that can never compare — a string with a number, a `Timestamp` with a `Date`, a `Guid` with a string, a `Bool` with a number, a `Double` / `Float32` with a `Decimal(p,s)`, an array or a vector — are refused `400 JOIN_KEY_TYPE_MISMATCH`, naming both columns and their types, with `path` at the pair. A key column that does not exist is `COLUMN_NOT_FOUND`.
- A source's `filter` applies to its rows **before** they join: an inner or cross join drops a row the filter rejects, a left join answers the base row with nulls in that source's columns. The query's `where` applies after the joins, over every source that contributes columns.
- A `cross` join may emit at most 10 000 000 pairs of rows the caller may read; past it the query is `400 QUERY_CROSS_JOIN_TOO_LARGE` (the message names no count: the number of rows a caller cannot read is not an answer).
- A join's build state is held in memory and **spills to disk** when the memory grant is short, so a join is refused for size only by `STATEMENT_TOO_LARGE` or `MEMORY_BUDGET_EXCEEDED` ([Limits and memory](#limits-and-memory)). A `group` whose aggregates are `count`, `sum`, `avg`, `min`, `max`, `first` or `last`, and a `distinct`, spill the same way. The bytes written are `stats.spilledBytes`; past `Aouda:Query:MaxSpillBytes` (default 16 GiB) the query is `400 QUERY_SPILL_LIMIT_EXCEEDED`, its `path` at the join whose spill met the bound — the join's, the group's and the distinct's spill files counted together, and no `path` when the group's or the distinct's met it.

Customers who placed an order since a date, as a `semi` join with a parameter in the joined source's `filter`:

<!-- golden: join-semi -->
```json
{
  "database": "shop",
  "from": { "table": "customers", "as": "c" },
  "joins": [
    {
      "type": "semi",
      "source": {
        "table": "orders", "as": "o",
        "filter": { "type": "call", "fn": "gte", "args": [ { "type": "colRef", "col": "placedAt" }, { "type": "param", "name": "weekStart" } ] }
      },
      "on": [
        {
          "left":  { "type": "colRef", "col": "id", "source": "c" },
          "right": { "type": "colRef", "col": "customerId", "source": "o" }
        }
      ]
    }
  ],
  "select": [
    { "expr": { "type": "colRef", "col": "id" } },
    { "expr": { "type": "colRef", "col": "name" } }
  ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "id" } } ],
  "params": { "weekStart": "2026-11-30T00:00:00Z" }
}
```

#### Aggregates and GROUP BY

The `group` stage turns rows into groups. It has two forms, never both: `group.aggregates` computes one row of aggregates per group, `group.pick` keeps whole rows. (**ColumnarRead S16, 0.3.0** added aggregates to `/query`; the spec replaces the old `aggregates`, `groupBy` and `perKey` members and the `/query/count` route.)

| `group` member | Type | Meaning |
|---|---|---|
| `by` | `{ "expr", "as" }[]` | The group keys: any expression (a column, or `dateTrunc("day", ts)`). `as` is the output name and may be left out only on a bare `colRef`. Absent or empty: **one group** over every row |
| `aggregates` | `Aggregate[]`, at least 1 | The aggregates to compute. The output is the keys, then the aggregates, in the order written |
| `pick` | `{ "orderBy", "n" }` | Instead of `aggregates`: keep the first `n` whole rows of each group in `orderBy` (`n` defaults to 1; `1` to `10000`, else `QUERY_STAGE_INVALID`). The output is the rows' columns, as without a group |

`aggregates` and `pick` together, a `group` with neither, and a `having` with no `aggregates` are `400 QUERY_STAGE_INVALID`.

An `Aggregate` is `{ "fn", "arg", "as", "orderBy", "fraction" }`:

| Member | Meaning |
|---|---|
| `fn` | The function (case-sensitive), below. An unknown name is `400 QUERY_AGGREGATE_INVALID` |
| `arg` | The expression aggregated (`sum(price * qty)` is an `arg` of `price * qty`). Needed by every function but `count`, whose absent `arg` counts rows |
| `as` | The output name. **Required**: there is no name the server derives (`400 QUERY_OUTPUT_NAME_REQUIRED`) |
| `orderBy` | `OrderItem[]`, only on `first` and `last` (which need it) |
| `fraction` | A number in `[0, 1]`, only on `percentile` and `percentileDisc` (which need it) |

| `fn` | `arg` | Result type | Notes |
|---|---|---|---|
| `count` | none (rows) or any | `Int64` | Never null. With an `arg`, its non-null values |
| `countDistinct` | any but arrays and vectors | `Int64` | The distinct non-null values |
| `sum` | integers up to `Int64` | `Int64` | Exact; a total outside `Int64` is `400 QUERY_AGGREGATE_OVERFLOW` |
| `sum` | `UInt64` | `UInt64` | As above, checked to `UInt64` |
| `sum` | `Decimal(p,s)` | `Decimal(38,s)` | Exact; past 38 digits `QUERY_AGGREGATE_OVERFLOW` |
| `sum` | `Float32`, `Double` | `Double` | IEEE: a NaN input makes NaN |
| `avg` | any number | `Double` | For a decimal, the exact sum ÷ 10^s ÷ count |
| `min`, `max` | numbers, `String`, `Timestamp`, `Date` | the input type | `Bool` and `Guid` are `QUERY_AGGREGATE_INVALID`; NaN ignored |
| `first`, `last` | any but arrays and vectors | the input type | The value at the least / greatest `orderBy` key; ties by the source's primary key. A row whose order key is null is no candidate |
| `stddev` (sample), `stddevPop` | any number | `Double` | Null over fewer than 2 (`stddev`) or 1 (`stddevPop`) values |
| `median` | any number | `Double` | `percentile` at 0.5 |
| `percentile` | any number | `Double` | Continuous (linear interpolation); exact; NaN ignored |
| `percentileDisc` | numbers, `String`, `Timestamp`, `Date` | the input type | The least value whose cumulative share reaches `fraction` |

A null input is ignored by every aggregate. Over no non-null input `count` and `countDistinct` are `0` and every other aggregate is `null`; a grouped query over no row answers no row, and a query with no `by` answers **one row**. `sum`, `avg`, `stddev*`, `median` and `percentile` over a non-number, and any aggregate over an array or a vector, are refused when the query is built (`QUERY_AGGREGATE_INVALID`; an array column is `ARRAY_COLUMN_UNSUPPORTED`). A floating NaN or infinity is a value, not a null: `sum`, `avg` and `stddev` of a NaN are NaN. `min`, `max`, `median` and `percentile*` ignore a NaN.

`having` is a predicate over the group's **outputs** (each key's name and each aggregate's `as`); `select` and `orderBy` read them too, and a `source` member there, or a source column that is not a key, is `400 QUERY_COLUMN_NOT_GROUPED`. Groups come in no defined order unless `orderBy` says one: a client that needs an order writes it. `limit` applies to the groups, **including its default of 1000**: a query that can make more groups than that sets `limit` (up to 10 000) and pages with `after`.

Orders per customer with their count and total, kept when the total passes 100, largest first:

<!-- golden: group-having -->
```json
{
  "database": "shop",
  "from": { "table": "orders" },
  "group": {
    "by": [ { "expr": { "type": "colRef", "col": "customerId" } } ],
    "aggregates": [
      { "fn": "count", "as": "orders" },
      { "fn": "sum", "arg": { "type": "colRef", "col": "amount" }, "as": "total" }
    ]
  },
  "having": {
    "type": "call", "fn": "gt",
    "args": [ { "type": "colRef", "col": "total" }, { "type": "literal", "value": 100 } ]
  },
  "orderBy": [ { "expr": { "type": "colRef", "col": "total" }, "descending": true } ]
}
```

<!-- golden: group-having -->
```json
{
  "columns": ["customerId", "orders", "total"],
  "types": ["Int64", "Int64", "Decimal(38,2)"],
  "data": [[3, 1], [2, 2], ["233.25", "200.50"]],
  "rowCount": 2
}
```

A null key is a value: every row whose key is null forms **one** group. The count of rows is an aggregate with no `by`; it is the replacement of the retired `…/query/count` route:

<!-- golden: group-global-count -->
```json
{
  "database": "shop",
  "from": { "table": "orders" },
  "where": {
    "type": "call", "fn": "eq",
    "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "paid" } ]
  },
  "group": { "aggregates": [ { "fn": "count", "as": "count" } ] }
}
```

<!-- golden: group-global-count -->
```json
{ "columns": ["count"], "types": ["Int64"], "data": [[5]], "rowCount": 1 }
```

A time bucket is `dateTrunc("day", ts)` (units `minute` … `year`, ISO weeks from Monday) or `dateBin(ts, 15, "minute")` for any fixed width; the key is the bucket's start. Joins, a computed key and an aggregate over an expression compose in one query — volume-weighted average price by sector and day:

<!-- golden: join-aggregate-vwap -->
```json
{
  "database": "derive",
  "from": { "table": "trades", "as": "t" },
  "joins": [
    {
      "type": "inner",
      "source": { "table": "instruments", "as": "i" },
      "on": [
        {
          "left":  { "type": "colRef", "col": "instrumentId", "source": "t" },
          "right": { "type": "colRef", "col": "id", "source": "i" }
        }
      ]
    }
  ],
  "where": {
    "type": "call", "fn": "gte",
    "args": [ { "type": "colRef", "col": "ts", "source": "t" }, { "type": "param", "name": "since" } ]
  },
  "group": {
    "by": [
      { "expr": { "type": "colRef", "col": "sector", "source": "i" }, "as": "sector" },
      {
        "expr": { "type": "call", "fn": "dateTrunc", "args": [ { "type": "literal", "value": "day" }, { "type": "colRef", "col": "ts", "source": "t" } ] },
        "as": "day"
      }
    ],
    "aggregates": [
      {
        "fn": "sum", "as": "notional",
        "arg": { "type": "arithmetic", "op": "*", "left": { "type": "colRef", "col": "price" }, "right": { "type": "colRef", "col": "qty" } }
      },
      { "fn": "sum", "arg": { "type": "colRef", "col": "qty" }, "as": "volume" }
    ]
  },
  "select": [
    { "expr": { "type": "colRef", "col": "sector" } },
    { "expr": { "type": "colRef", "col": "day" } },
    {
      "expr": { "type": "arithmetic", "op": "/", "left": { "type": "colRef", "col": "notional" }, "right": { "type": "colRef", "col": "volume" } },
      "as": "vwap"
    }
  ],
  "orderBy": [
    { "expr": { "type": "colRef", "col": "day" } },
    { "expr": { "type": "colRef", "col": "sector" } }
  ],
  "params": { "since": "2026-11-01T00:00:00Z" }
}
```

<!-- golden: join-aggregate-vwap -->
```json
{
  "columns": ["sector", "day", "vwap"],
  "types": ["String", "Timestamp", "Decimal(38,6)"],
  "data": [
    ["Energy", "Tech", "Energy", "Tech", null],
    ["2026-11-02T00:00:00Z", "2026-11-02T00:00:00Z", "2026-11-03T00:00:00Z", "2026-11-03T00:00:00Z", "2026-11-03T00:00:00Z"],
    ["50.000000", "111.400000", "51.000000", "101.000000", "150.000000"]
  ],
  "rowCount": 5
}
```

Every aggregate function in one answer (`avg`, `median`, `percentile`, `stddev` and `stddevPop` are `Double`; `min`, `max` and `percentileDisc` keep the column's type; the `sum` of a `Decimal(18,2)` is `Decimal(38,2)`):

<!-- golden: aggregates-every-function -->
```json
{
  "database": "shop",
  "from": { "table": "orders" },
  "where": {
    "type": "call", "fn": "eq",
    "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "paid" } ]
  },
  "group": {
    "aggregates": [
      { "fn": "count", "as": "n" },
      { "fn": "countDistinct", "arg": { "type": "colRef", "col": "customerId" }, "as": "customers" },
      { "fn": "sum", "arg": { "type": "colRef", "col": "amount" }, "as": "total" },
      { "fn": "avg", "arg": { "type": "colRef", "col": "amount" }, "as": "mean" },
      { "fn": "min", "arg": { "type": "colRef", "col": "amount" }, "as": "lo" },
      { "fn": "max", "arg": { "type": "colRef", "col": "amount" }, "as": "hi" },
      { "fn": "median", "arg": { "type": "colRef", "col": "amount" }, "as": "med" },
      { "fn": "percentile", "arg": { "type": "colRef", "col": "amount" }, "as": "p90", "fraction": 0.9 },
      { "fn": "percentileDisc", "arg": { "type": "colRef", "col": "amount" }, "as": "p50d", "fraction": 0.5 },
      { "fn": "stddev", "arg": { "type": "colRef", "col": "amount" }, "as": "sd" },
      { "fn": "stddevPop", "arg": { "type": "colRef", "col": "amount" }, "as": "sdp" },
      {
        "fn": "first", "arg": { "type": "colRef", "col": "id" }, "as": "firstId",
        "orderBy": [ { "expr": { "type": "colRef", "col": "placedAt" } } ]
      },
      {
        "fn": "last", "arg": { "type": "colRef", "col": "id" }, "as": "lastId",
        "orderBy": [ { "expr": { "type": "colRef", "col": "placedAt" } } ]
      }
    ]
  }
}
```

**`pick`: whole rows per group.** `group.by` names the key; `pick.orderBy` ranks the rows within each key; the first `n` stay. A row whose first `pick.orderBy` key is null is no candidate. Ties are broken by each source's primary key, so the answer is deterministic. The latest order of each customer (`n` of 1 and a descending order is "latest per key"; `n` above 1, or a `pick` with no `by`, is "top *n*"):

<!-- golden: group-pick-latest -->
```json
{
  "database": "shop",
  "from": { "table": "orders" },
  "group": {
    "by": [ { "expr": { "type": "colRef", "col": "customerId" } } ],
    "pick": { "orderBy": [ { "expr": { "type": "colRef", "col": "placedAt" }, "descending": true } ], "n": 1 }
  },
  "select": [
    { "expr": { "type": "colRef", "col": "id" } },
    { "expr": { "type": "colRef", "col": "customerId" } }
  ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "customerId" } } ]
}
```

A `select` that follows a `group.aggregates` may name only the group's outputs; after a `pick` it names the picked rows' columns as without a group. A current [materialized query](../../guides/materialized.md#routing-a-read-to-a-maintained-result) that holds the answer serves the read (`stats.routedTo`); the answer is the same either way.

**Refused (`400`):** an unknown aggregate, or one given a member it does not take (`QUERY_AGGREGATE_INVALID`); an `as` that is missing (`QUERY_OUTPUT_NAME_REQUIRED`) or repeats a name (`QUERY_OUTPUT_NAME_DUPLICATE`); a `select` or `orderBy` that names a column the group does not output (`QUERY_COLUMN_NOT_GROUPED`); an unknown column (`COLUMN_NOT_FOUND`). A caller denied the table gets the zero-row answer with the group's output columns. Named-query definitions carry `group` like any spec (and `count` is refused beside it: `NAMED_QUERY_COUNT_UNBOUNDED`).

#### Order, distinct and pages

**`distinct`** keeps one row per distinct `select` row; two nulls are equal. After a join or a group it is the last stage before the order. With `distinct`, `orderBy` may name only the `select` outputs (a key that is no output is `400 QUERY_COLUMN_NOT_GROUPED`: one distinct row can stand for source rows with different values of it).

<!-- golden: distinct -->
```json
{
  "database": "shop",
  "from": { "table": "customers" },
  "select": [ { "expr": { "type": "colRef", "col": "tier" } } ],
  "distinct": true,
  "orderBy": [ { "expr": { "type": "colRef", "col": "tier" } } ]
}
```

**`orderBy`** is a list of `{ "expr", "descending" }` (`descending` defaults to `false`): any expression over what is in scope, or an output of `select` by its name. The first key is the primary sort, the next ones break its ties; at most 8. An output name that is also a source column must be the same column selected under its own name, else `400 QUERY_COLUMN_AMBIGUOUS`. Ordering rules:

- **Nulls are the largest value**: last when ascending, first when descending.
- Strings order by Unicode code point (ordinal, case-sensitive); a `Double` NaN orders above every number and below null; `false` before `true`. A `Guid`, an array or a vector cannot be a key (`400 QUERY_EXPR_TYPE`).
- **Ties are broken for you.** After the keys you wrote the server appends, ascending, the primary key of each source that contributes columns (for a group, the group keys; after `distinct`, every output). So the order is total, and two reads of one snapshot answer one order. Without `orderBy` the order is **unspecified**.

<!-- golden: order-by-nulls-ascending -->
```json
{
  "database": "shop",
  "from": { "table": "customers" },
  "select": [
    { "expr": { "type": "colRef", "col": "id" } },
    { "expr": { "type": "colRef", "col": "tier" } }
  ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "tier" } } ]
}
```

<!-- golden: order-by-nulls-ascending -->
```json
{
  "columns": ["id", "tier"],
  "types": ["Int64", "String"],
  "data": [[1, 4, 3, 5, 2], ["gold", "gold", "silver", "silver", null]],
  "rowCount": 5
}
```

**Pages.** `limit` defaults to 1000 and is `1` to `10000`; a `limit` of `0` is an error, never "all rows". There are two ways to the next page:

- **`offset`**: skip rows. Needs `orderBy`, and `offset + limit` may not pass `Aouda:Query:MaxResultRows`. Each page is a fresh read, so pages are not consistent with each other.
- **`after`** (a keyset cursor): pass the previous answer's **`nextCursor`** as `after`, with the same spec otherwise. It needs `orderBy`, excludes `offset` above 0, and has no row ceiling: this is how a result of more than 10 000 rows is read. A page after the first reads from its cursor on: the row groups whose first order key lies wholly before the cursor are skipped, and the part of a windowed result below its horizon is computed from the cursor's first key on, not from the start, when that key is the window's time bucket or a column the query groups by (not a decimal or a float) ([Materialized Queries](../../guides/materialized.md#reads-below-the-horizon)). Ordered by a windowed result's key whose first column is an integer group column the source keeps apart (partitioned or clustered by it), a page computes only the groups of its page.

A page's answer carries `nextCursor` **exactly when** more rows follow it and the spec can page (the server reads `limit + 1` rows and returns `limit`); on the last page it is absent, and an absent `nextCursor` always means "no more rows". It is an opaque string (base64url): do not parse it. In a frame answer it is the header `X-Aouda-Next-Cursor`.

<!-- golden: page-after-1 -->
```json
{
  "database": "shop",
  "from": { "table": "regions" },
  "select": [ { "expr": { "type": "colRef", "col": "name" } } ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "name" } } ],
  "limit": 2
}
```

<!-- golden: page-after-1 -->
```json
{
  "columns": ["name"],
  "types": ["String"],
  "data": [["East", "North"]],
  "rowCount": 2,
  "nextCursor": "<cursor>"
}
```

The same body with `"after"` set to that cursor answers the next page (`"<cursor>"` stands for the string the first answer returned):

<!-- golden: page-after-2 -->
```json
{
  "database": "shop",
  "from": { "table": "regions" },
  "select": [ { "expr": { "type": "colRef", "col": "name" } } ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "name" } } ],
  "limit": 2,
  "after": "<cursor>"
}
```

<!-- golden: page-after-2 -->
```json
{
  "columns": ["name"],
  "types": ["String"],
  "data": [["South", "West"]],
  "rowCount": 2
}
```

**Which specs can page.** A cursor continues "after a row", so the order must be unique and stable between two reads. A spec can page when it has an `orderBy` and every source that contributes columns has a primary key of `Strict` uniqueness (or the spec groups with `aggregates`, or is `distinct`, whose rows are unique by construction). A table with no primary key, or a `BestEffort` or `Recent` key, cannot page with `after`:

- `after` on such a spec is `400 QUERY_STAGE_INVALID` at `/after`, naming the source;
- a read that such a spec cuts at `limit` carries no `nextCursor`; the answer has the **warning** `QUERY_PAGE_CUT` instead (`"More rows matched than this page holds; page with an orderBy over keyed sources, or with offset."`) — it is how an unordered read learns that it is only a page. Page it with `offset`.

<!-- golden: page-cannot-page -->
```json
{
  "columns": ["id", "sym"],
  "types": ["Int64", "String"],
  "data": [[1, 2], ["A", "B"]],
  "rowCount": 2,
  "warnings": [
    { "code": "QUERY_PAGE_CUT", "message": "More rows matched than this page holds; page with an orderBy over keyed sources, or with offset." }
  ]
}
```

(The answer of `ticks`, a table with a `BestEffort` key, ordered by `id` with a `limit` of 2.) The refusal of the same spec with an `after`:

<!-- golden: refuse-stage-after-cannot-page -->
```json
{
  "error": "This query cannot page with 'after': table 'ticks' has a BestEffort key, which may name two rows. Page with offset.",
  "code": "QUERY_STAGE_INVALID",
  "path": "/after"
}
```

**The cursor** is sealed (encrypted and authenticated with a key derived from the server's key root; a server with no declared key root issues cursors that do not survive a restart): a client cannot read it, edit it or make one. It is bound to **the query it came from** — the spec without its page members, with its `params`; the route and database; the principal that read it; the row rule each source was read under; each source's table and the types of its columns; and, when the spec calls `now()`, the first page's value of `now()`. A cursor presented with any other binding, an expired one (`Aouda:Query:CursorLifetime`, default 24 hours), an `after` of more than 8 192 characters, or one that does not open is `400 QUERY_CURSOR_INVALID` at `/after`: start again from the first page. A page whose last row's order key — a very long string — is too long to seal is `400 QUERY_CURSOR_TOO_LARGE`, naming the key: order by a shorter key, or page with `offset`.

**What a page sequence guarantees.** Each page is a read of the snapshot at its own time. A row that exists, and whose order keys do not change, from the first page to the last is shown **exactly once**. A row inserted after the cursor's position is shown, one inserted before it is not, a deleted row is not shown once the delete is visible; a row whose order key changes in between can be shown twice or never. A client that needs one consistent set reads it in one request (up to `limit` 10 000), or as a subscription's snapshot.

An order key that is a `sum` or `avg` of a `Float32` or `Double` column holds to this too: its value is the same to the last bit at any degree and on every page, whatever order the scan's workers finish in. A `stddev` or `stddevPop` of a `Float32` or `Double` column does not yet: its last bits can differ between two pages' reads, so a group whose value lies at a page's boundary can be shown twice or never (BL-2162); read such a sequence in one request when every group must be shown once. Over an integer or decimal column every aggregate is the same at any degree, and holds.

A `limit` that is a `param`: the page size is the parameter's value.

<!-- golden: limit-param -->
```json
{
  "database": "shop",
  "from": { "table": "regions" },
  "orderBy": [ { "expr": { "type": "colRef", "col": "id" } } ],
  "limit": { "type": "param", "name": "n" },
  "params": { "n": 2 }
}
```

A whole table too large for pages — an export of every row — is not a query: it is [`POST …/tables/{name}/export`](#post-apidatabasesdbtablesnameexport).

#### The answer

The answer is a `QueryResult`: column arrays as JSON, or [column-batch frames](#column-batch-frame-response) when the request accepts them. Every output's type is **static** — it is known from the spec and the catalog before a row is read — so a read the caller may not see is still answered with the right columns and types (and no rows).

| Member | Meaning |
|--------|---------|
| `columns` | The output names, in order |
| `types` | Each output's type: `Int64`, `String`, `Boolean`, `Timestamp`, `Date`, `Guid`, an array as `Double[]`, and a decimal as **`Decimal(p,s)`** in full — a column keeps its declared `Decimal(18,2)`; a `sum` and every decimal arithmetic result is `Decimal(38,s)`; `min`, `max`, `first`, `last`, `percentileDisc` and `pick` keep the input's type |
| `data` | **One array per column**, in the order of `columns`, all `rowCount` long: row *i* is index *i* of every array |
| `rowCount` | Rows in this answer |
| `totalMatches` | Only on a [named query](named-queries.md#named-queries) that declares `count`: the rows the query matches before its page, the same on every page |
| `nextCursor` | The cursor of the next page, present exactly when more rows follow and the spec can page (see [Order, distinct and pages](#order-distinct-and-pages)); in frames, the header `X-Aouda-Next-Cursor` |
| `stats` | `rowsScanned`, `rowsReturned`, `segmentsAccessed`, `executionMs`; `routedTo`, `windowCompletionRows` and `spilledBytes` when they apply (below) |
| `warnings` | `QUERY_PAGE_CUT` when a page that cannot page was cut; a named query's `NAMED_QUERY_DEPRECATED` |
| `token` | The consistency token, as on every response |

**Values in an answer.** A decimal is a **string** holding the exact value with exactly its scale (`"187.5000"`, `"-0.000100"`; the `types` entry gives the scale). A `Timestamp` is ISO-8601 text in UTC with `Z`, with as many fraction digits as the value needs, at most seven (`"2026-11-30T15:30:00Z"`, `"2026-11-30T15:30:00.1234567Z"`). A `Date` is `yyyy-MM-dd`. A `Float32` / `Double` is a number, or — when it is not finite — the string `"NaN"`, `"Infinity"` or `"-Infinity"`. `Bool` is named `Boolean` in `types`. Integers are JSON numbers. A computed column is typed by its expression, and a `Decimal` or `Timestamp` an aggregate or arithmetic yields follows the same forms.

A denied read — the caller's statements admit no row of a source — is an answer too: the `columns` and `types` of the spec, no `data` rows, `rowCount` 0 and zeroed `stats`.

`stats.spilledBytes` is the bytes the query's joins (and, **0.20.0**, its group or distinct) wrote to temporary files when memory was short; it is omitted when nothing spilled.

(**BL-035, 0.9.0**) **An [array column](../../guides/array-columns.md)** is named in `types` by its array type (`"Double[]"`), and
its cell in `data` is a JSON array, `null` for a null cell and `[]` for an empty one (a `Byte[]` cell is a base64 string, `""` when
empty). Numbers are written in the shortest form that reads back to the same value; `-0` is written `-0`; an `Int64[]` element is a
JSON integer (above 2^53 a plain `JSON.parse` loses digits, as it does for a scalar `Int64`); a **`Float32[]` element is written as
the shortest text of the value widened to `double`** (`0.1f` is `0.10000000149011612`), which a JavaScript reader turns back into
the same float:

```json
{
  "columns": ["CurveId", "Tenors", "Rates", "Residuals"],
  "types": ["Int32", "Int32[]", "Double[]", "Float32[]"],
  "data": [
    [1, 2],
    [[90, 180, 365, 730], []],
    [[0.0412, 0.0398, 0.0377, 0.0361], [-0, 5E-324, 1.7976931348623157E+308, 0.1]],
    [[0.10000000149011612, -0.25, 0, 0.5], null]
  ],
  "rowCount": 2
}
```

(**Lead S12, 0.6.0; breaking**) **This is the only JSON shape.** The row-object response (`format=rows`, `{"rows": [{…}]}`)
is gone, and with it the `format` parameter: a request that still sends `format=` — any value, `columnar` included — is refused
`400 INVALID_FORMAT`, so an old client is told instead of being handed a body it would misread. To get row objects, zip the
arrays on the client (both SDKs do this for you); for the binary form, ask for frames with `Accept` (below).

**`stats.routedTo` (**ColumnarRead S18, 0.3.0**):** the materialized query the answer was read from instead of the table,
when it was — a read of rows, columns, aggregates or a per-key `pick` is routed to a current result that holds the
answer ([routing](../../guides/materialized.md#routing-a-read-to-a-maintained-result)); omitted when the table was read. The
answer is the same either way. It is in the frame response's end frame too (**Lead S09, 0.6.0**: it was the
`X-Aouda-Stats` header).

**`stats.windowCompletionRows` (**Horizon, 0.5.0**):** a read of a windowed materialized query's result that reached below
its horizon — the number of source rows read to compute that part with the query's own build code. Omitted when nothing was
computed. It counts the source rows the computation folded — those the read's predicate, pushed to the source, selected — not every
row its scan decoded. On a page after the first it counts the rows from the cursor's first key on; on a page
ordered by an integer group key the source keeps apart, the rows of the groups the page needed (about one page's worth), not the whole
history. A read of a windowed result through `POST …/query` ( its own route is retired) is complete for any range: groups at or after the horizon come from the result, the rest from
the source ([Materialized Queries](../../guides/materialized.md)).

**JSON written from the columns (**ColumnarRead, 0.3.0**):** the JSON answer is written straight from the query's columns into the response and sent as they are written (chunked), instead of being built whole first. A `Double` / `Float32` result cell that is `NaN` or infinite, which a JSON number cannot be, is the string `"NaN"`, `"Infinity"` or `"-Infinity"` — a finite value is a number and a null is `null`, and the column's `types` entry says the column is a float. Before, such a cell was a `500 INTERNAL_ERROR`. Column-batch frames carry these values as they are.

#### Column-batch frame response

(**ColumnarRead, 0.3.0**; `ACB2` since **Lead S09, 0.6.0**) A request whose `Accept`
header lists `application/vnd.aouda.column-batch-v2` gets the result as **column-batch frames**: the same binary format
`POST …/rows` and bulk-load `:append` accept, described under [the column-batch frame](bulk-load.md#the-column-batch-frame-acb2). Both SDKs
ask for it by default. Send `Accept: application/vnd.aouda.column-batch-v2, application/json;q=0.5` and **branch on the
response's `Content-Type`**. A result the frame cannot carry answers JSON as before, and so does a request whose `Accept` names
only the retired `application/vnd.aouda.column-batch` (`ACB1`). A frame cannot carry a non-null vector cell, a computed or joined
column whose values are not its declared type, more than 4,096 columns, a column name it cannot hold (empty, or over 1,024 UTF-8
bytes), a single row that would decode past half the reader's 256 MB frame budget, or a string value over 16 MB of UTF-8. (**BL-035, 0.9.0**) An array column **is** carried, as kind 9. A stored non-finite array element (reachable only through a defect) answers `500` before the first byte, or an error end frame on a streamed export. Errors
before the response starts are JSON `ProtocolError`s with their status. **An error after the response has started is the body's
end frame** (**Lead S09, 0.6.0**): `status: "error"` with the code, the message and the status the JSON error would have had,
after the frames already sent — which are not a result. Both SDKs drop those frames and raise the same typed error the JSON error
body raises, retried or not by its code as any error is (before, the server aborted the connection and both SDKs retried it as a
connection error, failing again at the same place). The request timeout (`Aouda:RequestTimeoutMs`, 30 s by default) still bounds a
streamed export: reached after the first frame, it is an error end frame `REQUEST_TIMEOUT` with status 504, as its JSON answer is.
Only a server that dies mid-body still cuts a response, and a body without its end frame is an error in both SDKs.
The same applies to `POST …/named-queries/{name}/query`; the named-query batch stays JSON.

- **Body:** data frames, each at most 65,536 rows — fewer for a wide result, so that no frame decodes past the reader's 256 MB a
  frame — then **one end frame** (**Lead S09, 0.6.0**). There is always at least one data frame: an empty result is one frame
  of 0 rows that still names every column. Every frame carries every column, in result order. A result that names a column twice
  is answered as JSON. The end frame's `rowCount` is the frames' rows, checked by the reader: a body cut anywhere — between two
  frames included — is an error, not a shorter answer.
- **A whole table is exported by its own route**. A `POST …/query` answers a page, held whole and bounded by `limit` (at most 10 000 rows), as JSON or as frames; it is no longer streamed from its first row, and `limit: 0` is `QUERY_LIMIT_OUT_OF_RANGE`. Every row of a table, streamed while it is read and refused by no ceiling, is [`POST …/tables/{name}/export`](#post-apidatabasesdbtablesnameexport).
- **Headers** carry only what is known before the first frame (**Lead S09, 0.6.0**); the rest of the JSON envelope is the
  end frame's:

| Header | Content |
|---|---|
| `X-Aouda-Column-Types` | JSON array of the logical type names, the JSON body's `types` (e.g. `["Int64","Decimal(18,2)","Timestamp"]`; a decimal is named `Decimal(p,s)` in full) |
| `X-Aouda-Next-Cursor` | The page's `nextCursor`, when the page can be continued: a frame has no JSON envelope to carry it. Absent on the last page |
| `X-Aouda-Token` | The consistency token, as on every response |

| End frame field | Content |
|---|---|
| `rowCount` | Total rows across the data frames (the JSON body's `rowCount`) |
| `status` | `"ok"`, or `"error"` when the read failed after the response started |
| `error` | When `status` is `"error"`: `{ "code", "message", "status" }` — what the JSON error body would have said, and its HTTP status |
| `stats` | The JSON body's `stats` object, taken after the last frame |
| `totalMatches` | `totalMatches`, when the query asked for it (a named query with `count: true`) |
| `warnings` | The JSON body's `warnings` array, when there are any |

`X-Aouda-Row-Count`, `X-Aouda-Total-Matches`, `X-Aouda-Stats` and `X-Aouda-Warnings` are gone (**Lead S09, 0.6.0**).
Every CORS policy lists these headers in `Access-Control-Expose-Headers`, so a browser client reads them cross-origin —
together with `X-Request-Id`, `X-Aouda-Protocol-Version`, `Accept-Post` and `Retry-After` (before,
a browser read `Retry-After` as `null` on every 429 / 503).

- **Column kinds by logical type.** A null is the frame's null bit.

| Logical type | Frame kind | Value |
|---|---|---|
| `Int64`, `Int32`, `Int16`, `Byte`, `UInt16`, `UInt32` | `Int64` (1) | The value, widened |
| `UInt64` | `Int64` (1), flagged unsigned (column flag 4) | The value's 64 bits, unsigned (the column flag says so) |
| `Double`, `Float32` | `Double` (2) | The value, widened (exact) |
| `Boolean` | `Bool` (3) | Bitmap |
| `String` | `String` (4) | A dictionary per frame |
| `Guid` | `String` (4) | The `D` form (`0f8fad5b-d9cb-469f-a165-70867728950e`) |
| `Timestamp` | `Timestamp` (5) | 100-ns ticks since the Unix epoch, UTC. The JSON body carries ISO-8601 text in UTC |
| `Date` | `Int64` (1) | Days since the Unix epoch. The JSON body carries `yyyy-MM-dd` text |
| An output typed `Decimal(p,s)` with **`p ≤ 18`** (a declared column; a `min`, `max`, `first`, `last` or `pick` of one) | `ScaledDecimal` (8) | `scale:u8` (`s`), then each unscaled value as an `i64`: the value is `v / 10^s` |
| An output typed `Decimal(p,s)` with **`p > 18`**: a wide column, and **every computed decimal** — a `sum` and an arithmetic result are `Decimal(38,s)` | `ScaledDecimal128` (10) | `scale:u8` (`s`), then each unscaled value as 16 bytes, an `i128` little-endian two's complement: the value is `v / 10^s` |
| `Double[]`, `Float32[]`, `Int32[]`, `Int64[]`, `Byte[]`, `String[]` (**BL-035, 0.9.0**) | `Array` (9) | The array, with the column's own element kind; **elements are not widened** |
| A column with no value of its own (e.g. a vector column, which a table query reads as null) | `Null` (0) | — |

(ADR 0077 `D-3`, `D-4`) **A decimal goes out at its output's type, never by its values** (the answer's `types` and `X-Aouda-Column-Types` name it): kind 8 at the scale `s` for an output typed `Decimal(p ≤ 18, s)`, kind 10 at `s` for one typed `Decimal(p > 18, s)` — a wide column, and **every computed decimal**: a `sum` and every decimal arithmetic result is `Decimal(38,s)`, so kind 10 — and a table export writes a wide column as kind 10. A decimal answer never falls back to JSON. A frame reader must therefore read kind 10 (a reader that knows only kind 8 meets it for every `sum`). (**LoadSpeed S13, 0.4.0**) The 128-bit `System.Decimal` kind (6) is retired and never sent; up to 0.3.x a decimal column's kind was chosen from the values it held, and an empty or all-null `Decimal(p,s)` column, or an undeclared `Decimal`, could come as kind 6; up to this train a computed decimal went at its largest value's scale, or as JSON when no 64-bit integer held it.

`X-Aouda-Column-Types` tells a reader how to narrow a cell back to its type: `Int32`, `UInt64`, `Float32`, `Date`, `Guid`, and a decimal as `Decimal(p,s)` in full (the frame itself carries the scale only). A frame carries IEEE values for a non-finite float, and no text form: the JSON body's `"NaN"` strings and ISO text belong to JSON. (**BL-035, 0.9.0**) It names an array column by its array type (`["Int64","Double[]","String[]"]`).
`GET /admin/capabilities` lists `queryColumnBatch: true`.

#### Who reads which rows

Every source of a spec — `from` and each joined source, a `semi` or `anti` one included — is read under the caller's own rules for **that table**:

- **Before the read**, the caller needs `read` on every source's table (a table the caller has no `read` statement on at all is `403 AUTH_POLICY_DENIED`). Table names are exact in every lookup.
- **Rows**: each source is read under the `where` of the caller's `read` statements on that table ([row conditions](../../auth/authorization.md#row-conditions)), together with its `filter` and the conjuncts of `where` that name it alone, **before** any join, group or page. A join onto a table the caller may read only in part answers with that part; one whose statements admit no row joins against no rows of it (an inner join answers nothing, a left join answers nulls). A source that admits nothing is not read.
- **A row the caller may not read never changes an answer.** `where`, `having`, `select` and `orderBy` see only rows every source's rule admitted, and an expression error is a null, never an error. An outer join whose null-supplying side the caller reads only in part answers the rows it may not read as **unmatched**; an `anti` join therefore keeps a left row whose only matches the caller may not see, which is the answer the caller could compute from what it may read; a `cross` join's size limit counts only pairs of readable rows.
- **A materialized result** is read under its own `read` statements; a caller whose only statements carry an embargo cannot read it (`AUTH_EMBARGO_UNSUPPORTED`).
- An unconditional statement that admits a read of a row-scoped table is recorded as `unconditional_access` (`operation` `query`), once per source. A [named query](named-queries.md#named-queries) is different: its joined tables are read as the definition wrote them ([Execute](../../auth/authorization.md#execute)).

#### Limits and memory

| Limit | Value | Refusal |
|-------|-------|---------|
| `limit` | 1 to 10 000, default 1 000 | `400 QUERY_LIMIT_OUT_OF_RANGE` at `/limit` |
| `offset + limit` | at most `Aouda:Query:MaxResultRows` (default 1 000 000) | `400 QUERY_LIMIT_OUT_OF_RANGE` at `/offset`, or at `/limit` when there is no offset |
| joins | 8 (3 in a named query) | `QUERY_TOO_MANY_JOINS`, `NAMED_QUERY_TOO_MANY_JOINS` |
| `orderBy` keys | 8 | `QUERY_STAGE_INVALID` |
| an expression | 32 deep; 4 096 nodes in a spec | `QUERY_EXPR_TOO_LARGE` |
| a `cross` join | 10 000 000 pairs of readable rows | `QUERY_CROSS_JOIN_TOO_LARGE` |
| a query's spill files | `Aouda:Query:MaxSpillBytes`, default 16 GiB (since 0.20.0: its joins', its group's and its distinct's files together, counted by the disk they reserve, 2 MiB at a time) | `QUERY_SPILL_LIMIT_EXCEEDED`, `path` at the join (since 0.20.0: none when the group's or the distinct's met it); a spill directory with no room past `Aouda:Spill:FloorBytes`: `507 DISK_FULL` |
| a cursor | 24 hours (`Aouda:Query:CursorLifetime`); 8 192 characters | `QUERY_CURSOR_INVALID`, `QUERY_CURSOR_TOO_LARGE` |

A page is bounded by `limit`, so a spec's answer never reaches `RESULT_TOO_LARGE`. Nor does any other query surface: the whole-result read of a [materialized query](materialized-queries.md#materialized-query-endpoints), which did, is retired.

**Memory.** One query is one memory grant, and every stage of it — each source's scan, a join's build side, a group's accumulators, a `distinct` set, a top-*k* sort, the rows of the result — is charged against it as it grows. A join that does not fit **spills to disk** and runs on; a group, a `distinct` or a sort that does not fit is refused, by why it was refused:

- **`400 STATEMENT_TOO_LARGE`** — the stage alone is more than the most one request may hold on an idle server. No `Retry-After`: the same query is refused the same way. Narrow it (a tighter `where`, a smaller `limit`, fewer groups).
- **`503 MEMORY_BUDGET_EXCEEDED`** with **`Retry-After`** — other work holds the memory now, and a retry can succeed. Ask again after `Retry-After`, as both SDKs do.

Both carry `path` at the stage that was refused when it is `group`, `distinct` or `orderBy` (`/group`); a join's build, a page and the admission door carry none. A group over every row of a table, while other work holds the memory:

<!-- golden: refuse-memory-budget -->
```json
{
  "error": "The server is short of memory for this query now; retry after the interval in Retry-After.",
  "code": "MEMORY_BUDGET_EXCEEDED",
  "path": "/group"
}
```

#### Retired members

Protocol 4 reads one query shape. Each member of the shape protocol 3 used is refused **`400 QUERY_FORM_RETIRED`**, with `path` at the member and a message that names its replacement and protocol 4 — an old client is told what to send, not just that it failed. No retired member is read, kept as an alias or shimmed.

| Surface | Retired member | Replacement |
|---------|----------------|-------------|
| `POST …/query`, the branch query, a table subscription's `spec`, a materialized query's `spec` | top-level `table` | `from.table` |
| | `selectExpr`; a `select` item that is a string | `select[i] = { "expr", "as" }` |
| | top-level `aggregates` and `groupBy` (`func`, `column`, `alias`, `bucket`) | `group.aggregates`, `group.by`, `dateTrunc` |
| | `perKey` | `group.pick` |
| | top-level `crossPartitionAccess` | `from.crossPartitionAccess`, `source.crossPartitionAccess` |
| | `joins[i].table`, `leftColumn`, `leftColumns`, `rightColumn`, `rightColumns`, `joins[i].where` | `joins[i].source`, `joins[i].on`, `source.filter` |
| | a `where` (also `having`, a `filter`, an `on` side, a `conditional`'s `when`) written as `and` / `or` / `groups`, or as a condition (`column`, `op`, `value`, `param`, `whenParamPresent`, `ignoreCase`) | an `Expr`; `ifParam`; `call.ignoreCase` |
| | `orderBy[i].column` | `orderBy[i].expr` |
| `POST …/query/count` | the route: `404 QUERY_FORM_RETIRED`, no body is read, no `path` | `group.aggregates: [{ "fn": "count", "as": "count" }]` |
| `subscribe` | `target`, `filter`; `cross_partition_access` together with `spec` | `spec`; `spec.from.crossPartitionAccess` |
| `POST …/materialized-queries` | `sourceTable`, `type`, `config`, `configJson`, `version` | `spec` |
| the declaration's `namedQueries.<name>` | `table`, `where`, `select`, `selectExpr`, `joins`, `orderBy`, `distinct`, `aggregates`, `groupBy`, `perKey`, `limit`, `offset`, `limitParam`, `offsetParam`; `params.<p>.serverTime` | `spec`; `spec.limit` / `spec.offset` as a `param`; `now()` with `dateAdd` |
| the declaration's `materializedQueries.<name>` | `type`, `sourceTable`, `groupBy`, `orderBy`, `descending`, `select`, `aggregates`, `predicate`, `computed`, `n` | `spec` |
| a write: `PATCH` / `DELETE …/rows`, a `rows/batch` operation, a named mutation | a `where` in the `and` / `or` / `groups` form; `orderBy[i].column` | an `Expr`; an `OrderItem` |

A retired **member** is recognised by its name. A retired **form of a value** has no name of its own, so it is recognised by its shape, at the position of the value: an object with no `type` where an `Expr` is expected (`where`, `having`, a `filter`, an `on` side, a `conditional`'s `when`, a write's `where`) that has `and`, `or`, `groups`, `column` or `op` is the old where clause; a string where a `select` or an `orderBy` item is expected is the old string form. Any other object there is `400 INVALID_REQUEST`.

What an old client sends, and what it gets:

<!-- golden: refuse-form-retired-table -->
```json
{
  "database": "shop",
  "table": "orders",
  "where": { "and": [ { "column": "status", "op": "eq", "value": "paid" } ] }
}
```

<!-- golden: refuse-form-retired-table -->
```json
{
  "error": "'table' belongs to the query shape retired in protocol 4; send 'from': {\"table\": ...} (ADR 0076).",
  "code": "QUERY_FORM_RETIRED",
  "path": "/table"
}
```

A body that uses `from` but still the old `where` is refused at the `where`:

<!-- golden: refuse-form-retired-where -->
```json
{
  "error": "'where' is written as a WhereClause ('and' / 'or' / 'groups' / 'column'), the form retired in protocol 4; write an expression: {\"type\": \"call\", \"fn\": \"eq\", \"args\": [...]} (ADR 0076).",
  "code": "QUERY_FORM_RETIRED",
  "path": "/where"
}
```

**The count route.** `POST /api/databases/{db}/query/count` is gone. A count is an aggregate (see [Aggregates and GROUP BY](#aggregates-and-group-by), the `group-global-count` example above). The old path answers by name, so an old client reads what to send:

<!-- golden: refuse-form-retired-count-route -->
```json
{
  "error": "POST /query/count is retired in protocol 4: send POST /query with group.aggregates [{\"fn\": \"count\", \"as\": \"count\"}].",
  "code": "QUERY_FORM_RETIRED"
}
```

A policy's, a check's, a transform's and a route's `when` keep the `where`-clause form (`{ "and": [{ "column", "op", "value" }] }`): they are declared conditions, not query surfaces.

#### Restrictions per surface

A spec is the same document on every surface; a surface refuses the stages it cannot serve, with one code per restriction. The lists below are generated from the server's own restriction lists, so they are what the validator enforces.

<!-- BEGIN GENERATED QUERY-SPEC-RESTRICTIONS -->
<!-- Generated from Aouda.Protocol.Query.QuerySpecRestrictions (Query-2 S06, ADR 0076 D-16). Do not edit by hand: AOUDA_RESTRICTIONS_DOCS=write tools/dev/t QuerySpecRestrictionTests regenerates it. -->

### `Named` — a named query's definition (declaration file, schema apply)

Code: `NAMED_QUERY_*`.

| Stage | Refused | Code |
|---|---|---|
| `joins` | at most 3 joins | `NAMED_QUERY_TOO_MANY_JOINS` |
| `select` | required: a definition names its outputs (no default projection) | `NAMED_QUERY_PROJECTION_REQUIRED` |
| `limit` | required: an integer in 1..10000, or a param whose declaration has a max in 1..10000 | `NAMED_QUERY_UNCAPPED_LIMIT` |
| `offset` | a param offset's declaration has a max (the largest skip) | `NAMED_QUERY_UNCAPPED_LIMIT` |
| `count` | only with one source, no group and no distinct (and, at apply, a covered partition key) | `NAMED_QUERY_COUNT_UNBOUNDED` |
| `orderByChoices` | at most 32 lists, no two equal | `NAMED_QUERY_ORDER_BY_CHOICES_INVALID` |
| `params` | no parameter named as an identity (userId, sub, …, or starting _aouda): a caller never chooses another principal | `NAMED_QUERY_IDENTITY_PARAM` |

### `Live` — a subscription's spec (table or named query)

Code: `QUERY_STAGE_NOT_SUBSCRIBABLE`.

| Stage | Refused | Code |
|---|---|---|
| `joins` | a per-event join would be a second live evaluator (BL-170) | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `group` | aggregates are a materialized query's | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `having` | follows group | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `distinct` | a distinct row set is a materialized query's | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `offset` | a non-zero offset; the snapshot is the matching set (up to its limit) | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `after` | a subscription does not page | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `now()` | read once per query, so a standing subscription cannot keep it current | `QUERY_STAGE_NOT_SUBSCRIBABLE` |

### `Maintainable` — a materialized query's spec (create body, declaration)

Code: `QUERY_SHAPE_NOT_MAINTAINABLE`. Two shapes are refused at the member that makes them: an aggregate or computed output whose `as` starts with `_` (the result's own columns are reserved), and a top-n over a source that has no key.

| Stage | Refused | Code |
|---|---|---|
| `joins` | no join in a maintained result yet (BL-010) | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `having` | a result maintains its groups, not a filter over them | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `distinct` | not a maintained shape | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `orderBy` | a result is read with its own order | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `offset` | a result is the whole set; it is paged when read | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `limit` | a result is the whole set; it is paged when read | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `after` | a result is the whole set; it is paged when read | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `params` | a result is maintained with no caller to bind a parameter | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `now()` | read once per query, so a maintained result cannot keep it current | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `the spec` | one of: Filter (where + select of columns); Aggregate (group.by of columns or dateTrunc(minute \| hour \| day \| week \| month \| year, column), aggregates count, sum, min, max, avg, first, last over columns, first / last ordered by one column); LatestPerKey / FirstPerKey (group.by of columns, pick n = 1 ordered by one column, descending / ascending); TopNPerGroup (pick n > 1 or no group.by, ordered by one column) | `QUERY_SHAPE_NOT_MAINTAINABLE` |

### `Branch` — the branch route (POST …/branches/{name}/query)

Code: `QUERY_STAGE_INVALID`.

| Stage | Refused | Code |
|---|---|---|
| `joins` | one source | `QUERY_STAGE_INVALID` |
| `group` | where, select, orderBy and a page only | `QUERY_STAGE_INVALID` |
| `having` | where, select, orderBy and a page only | `QUERY_STAGE_INVALID` |
| `distinct` | where, select, orderBy and a page only | `QUERY_STAGE_INVALID` |

### `RowPredicate` — a write's where (update, delete, batch, named mutation)

Code: `per line`.

| Stage | Refused | Code |
|---|---|---|
| `colRef.source` | one table: a column reference names no source | `QUERY_SOURCE_NOT_IN_SCOPE` |
| `param` | only in a named mutation | `QUERY_PARAM_UNBOUND` |
| `ifParam` | only in a named mutation, and only as a conjunct | `NAMED_QUERY_OPTIONAL_PREDICATE_INVALID` |
| `params` | a named mutation's parameter (declared or referenced) named as an identity (userId, sub, …, or starting _aouda) | `NAMED_QUERY_IDENTITY_PARAM` |

<!-- END GENERATED QUERY-SPEC-RESTRICTIONS -->

#### `POST /api/databases/{db}/tables/{name}/export`

Export **every row of one table** as column-batch frames, streamed while the scan reads them. A query never answers more than a page (`limit` is at most 10 000, and a whole result past `Aouda:Query:MaxResultRows` is refused); this route is where a whole table is read, and `aouda dump` reads it. It was `POST …/query` with `limit: 0` and frames.

**Request body** (every member optional; the path names the database and the table, so the body has no `database`, and a member it does not take is `400 REQUEST_MEMBER_UNKNOWN`):

<!-- no golden: the request type TableExportRequest (Aouda.Protocol) -->
```json
{
  "columns": ["id", "name"],
  "crossPartitionAccess": true
}
```

| Member | Type | Meaning |
|--------|------|---------|
| `columns` | string[] | The columns to export, in this order. Absent or empty: every column of the table, in its order. A column the table does not have is `COLUMN_NOT_FOUND`. A column a frame cannot carry is `400 INVALID_COLUMN` before anything is read, the message naming the column and the rule: a name over 1,024 UTF-8 bytes, more than 4,096 columns, a column named twice in `columns`, a type no frame kind carries |
| `crossPartitionAccess` | boolean | Reads every partition of a partitioned table. Without it a partitioned table is refused `400 PARTITION_FILTER_REQUIRED`: the export has no `where` to satisfy the [partition guard](#the-partition-guard). Default `false` |

**The answer is frames only.** The request must accept them — `Accept: application/vnd.aouda.column-batch-v2` — or it is refused `406 INVALID_FORMAT` (a JSON read is `POST …/query`, a page at a time). The frame format, its headers and its end frame are those of [the column-batch frame response](#column-batch-frame-response); the freshness parameters (`at_least`, `waitMs`, `onExceeded`) are read as on `POST …/query`.

**The rows are the caller's.** The route needs `read` on the table, and exports the rows the caller's `read` statements admit ([row conditions](../../auth/authorization.md#row-conditions)): a caller who may read none gets the columns it asked for and zero rows, built and never scanned. An unknown table is `404 TABLE_NOT_FOUND`.

**It is streamed, not held.** The server writes the frames while it reads the table, a batch at a time (tens of MB, sized to a quarter of the read path's memory ceiling), and states the row count and the statistics in the end frame. Such a read is **not refused** at the read path's memory ceiling (`503 MEMORY_BUDGET_EXCEEDED`, or `400 STATEMENT_TOO_LARGE`) or at `Aouda:Query:MaxResultRows`: both bound a result the server holds. A batch is sized from what the rows' frames actually cost — the first is one row group, so long strings are measured before they are batched — and the size only grows with what it meets: a table whose rows become much wider partway through can still pass the ceiling in one batch, and the read then ends with an error end frame (`STATEMENT_TOO_LARGE`, status 400, when that batch alone exceeds the ceiling; `MEMORY_BUDGET_EXCEEDED`, status 503, when other work held the memory). Frames are cut per row group (at most 65 536 rows, never past half the reader's 256 MB frame budget). `stats.rowsScanned` in the end frame is the rows the scan read (the rows of the row groups no statistic ruled out) and `executionMs` the time to the last frame. A string value over 16 MB fails the streamed read with an error end frame. An export is always streamed: a column a frame cannot carry is refused `400 INVALID_COLUMN` up front (`columns`, above), where it used to make the read **held** instead — the whole table, up to `Aouda:Query:MaxResultRows`, held on the server.

---
