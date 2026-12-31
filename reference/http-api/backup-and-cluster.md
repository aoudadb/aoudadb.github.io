---
title: "HTTP API: backup, replication, cluster, config and node"
parent: "HTTP API"
grand_parent: "Reference"
nav_order: 11
---

Part of the [HTTP API reference](../http-api.md): Backup and restore, replication, cluster, runtime config, capabilities, node info and logs.

### Backup and restore admin routes

All routes live under `/admin/backup/`. Like every `/admin/*` route they need `admin` on the server auth database (**BL-1466, 0.13.1**; the action and resource of each route are [Route actions](access.md#route-actions)).
A backup is one **set**: every database of the server, the auth database first, committed by a set record written last. Every example below is a response captured from a running server, trimmed where an array repeats (a `pitr` entry per member).

#### Summary

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/admin/backup/trigger` | Back up every database as one set; with `async: true`, answer at once with the job |
| `GET` | `/admin/backup/jobs/{id}` | A backup job: phase, progress, outcome |
| `GET` | `/admin/backup/runs` | The run history |
| `POST` | `/admin/backup/destination:test` | Write, read back and delete a probe at the destination |
| `GET` | `/admin/backup/list` | List the sets |
| `GET` | `/admin/backup/{id}` | One set, with each member's cut and branches |
| `POST` | `/admin/backup/restore/{id}` | Restore a set: exactly, or with a `targetTime` in the body |
| `POST` | `/admin/backup/restore` | Restore by `backupId` and/or `targetTime` |
| `POST` | `/admin/backup/prune` | Apply the retention policy; a dry run unless `execute` is `true` |
| `GET` | `/admin/backup/retention` | The saved retention policy |
| `PUT` | `/admin/backup/retention` | Save the retention policy |
| `GET` | `/admin/backup/schedule` | The backup schedule, its next run and the last run |
| `PUT` | `/admin/backup/schedule` | Update the schedule |

#### The error envelope

Every error the backup controller raises is a JSON body with `error` (the message), a `code` from the list below, `details` (or `null`) and **`remedy`, a string that says what to do** (`remedy` on these routes is a string, not the object other routes use). Two kinds of error on these routes do not come from it: a refused key (401 / 403) has the authentication envelope (`error` is the code, `remedy` an object), and a capacity refusal (`MEMORY_BUDGET_EXCEEDED`, `WAL_CAPACITY_EXCEEDED`, 503) has the server's general one. A message that carries a database name or a path is redacted where it names a key-shaped value.

```json
{"error":"Backup 'nope' not found.","code":"BACKUP_NOT_FOUND","details":null,"requestId":null,"remedy":"List the backups (GET /admin/backup/list) and name a set that is listed, or a target time after a complete set's cut."}
```

| Code | Status | Raised by |
|------|--------|-----------|
| `BACKUP_IN_PROGRESS` | 409 | trigger, restore, prune: another backup, restore or prune is running; restore also while a declaration reload runs |
| `BACKUP_NOT_FOUND` | 404 | `{id}`, restore: no such set, or no complete set at or before `targetTime` |
| `BACKUP_SET_INCOMPLETE` | 409 | restore: the set has no completion record, or a member has no manifest |
| `BACKUP_SET_REFUSED` | 400 | restore: the set record is of another version or damaged |
| `BACKUP_MANIFEST_REFUSED` | 400 | restore: a member's manifest is of another backup format (`found=<n> expected=6 backup=<id> path=<manifest>`; a 0.18 backup is `found=5`; a 0.17 backup is `found=4`). A set taken before this release has no set record and gets `BACKUP_SET_INCOMPLETE` first |
| `BACKUP_DESTINATION_UNAVAILABLE` | 400 / 503 | 503: an `azure://` or `gcs://` destination, a provider that is not registered, a destination that cannot be reached; 400: restore, a member's backup cannot be read |
| `BACKUP_ENGINE_NOT_READY` | 503 | the engine is not initialised yet |
| `BACKUP_REQUEST_INVALID` | 400 | restore with neither `backupId` nor `targetTime` |
| `BACKUP_TARGET_TIME_INVALID` | 400 | `targetTime` in the future, or at or before the set's cut; or the set is exact-restore-only (a member recorded no WAL root) |
| `PITR_WINDOW_UNAVAILABLE` | 409 | the local WAL and the archive do not cover the window, or an archived segment of it is not the whole segment its manifest entry spans (cut short, damaged or longer; the message names its seq), or the window replays a bulk load the archive holds no files for (the node that archived it no longer held them; the message names the job and its commit time — **0.20.0**); every member's window is checked before any engine stops, so nothing was changed — except for a segment that can only be read when it is staged: the member's files were restored by then, and the message ends `The database '<db>' refuses to open (RESTORE_INCOMPLETE) until a restore of it completes.` |
| `PITR_BULK_LOAD_UNAVAILABLE` | 409 | a bulk load committed before the target has no files in the store or the archive |
| `PITR_KEYLESS_DELETE_UNRESOLVED` | 409 | (no longer sent — a table without a primary key restores exactly to any target) a delete of a keyless table's row that the restore cannot apply |
| `PITR_FAILED` | 500 | staging or replay failed; the database is quarantined (`POST /api/databases/{db}/unquarantine` after the cause is fixed) |
| `BACKUP_RESTORE_FAILED` | 500 | any other failure in a restore |
| `BACKUP_BLOB_DAMAGED` | 409 | restore: a blob of the set or the WAL archive does not match its key (its SHA-256 or its length); the message names the file, the database and the set, and the members already restored. Nothing was written under that file's name; the database the restore stopped in, if the restore had started changing it, is quarantined with `RESTORE_INCOMPLETE` until a restore of it completes — the message says which |
| `RESTORE_LEAVES_NO_OPERATOR` | 409 | restore (exact and point in time): the set's server auth database — judged on its restored, replayed copy, at a point-in-time restore's target — holds nobody who can sign in and operate the server: no enabled principal that holds `manage` on `server`, or none of them with a credential that signs in by itself (a stored key neither revoked nor expired, a password, an OIDC trust; a limited or a derived key does not count). The message names the set and the auth database and counts what it found (never a name or a key id), and says `Nothing was changed: sign-in is unaffected.` Not answered when the server's declaration declares an operator in `server.principals` and the node accepts writes (the converge after the restore writes it). Remedy: declare such an operator and restart, then restore again; or restore another set or target; or restore offline (`aouda backup restore --to`) and start that directory with the declaration |
| `BACKUP_FAILED` | 500 | a backup or prune failed for another reason; no set was committed |
| `BACKUP_SCHEDULE_INVALID` | 400 | `PUT schedule` with a cron expression that is not five fields |
| `BACKUP_RETENTION_INVALID` | 400 | `PUT retention` out of range, or `prune` with no policy saved |
| `BACKUP_FENCE_TIMEOUT` | 503 | the backup could not take its fence within 5 seconds |
| `BACKUP_BUFFERS_UNSEALED` | 503 | a write buffer could not be sealed for the backup |
| `BACKUP_BRANCH_UNAVAILABLE` | 409 | a branch could not be captured |
| `BACKUP_DATABASE_NOT_OPEN` | 409 | backup: a registered database is not open — listed in `Aouda:SkipDatabases`, or quarantined; the message names it and why, and no set was taken (it was `400 BACKUP_DESTINATION_UNAVAILABLE`) |
| `WRITE_CONCERN_TIMEOUT` | 504 | restore, on a replica set's primary: the restore replaced the set's replicated databases on this member and a majority did not acknowledge the roots the message names in time |
| `BACKUP_JOB_NOT_FOUND` | 404 | `jobs/{id}`: the server process does not know the job — a process keeps its running job and its newest 20 finished ones in memory, and a restart forgets them; the run history (`GET /admin/backup/runs`) has every finished run by the same id |
| `REPLICA_SET_ROOT_BUDGET_EXCEEDED` | 409 | restore, on a member of a replica set: restoring the set makes each of its databases a new replicated root (a replaced database's old one is kept dropped beside it), and that would make a member hold more than the set's root budget (the status route's `rootBudget`). Decided before anything is probed, staged, dropped or stopped: nothing was changed. Remedy: drop a replicated database you no longer need, then restore again; or restore offline (`aouda backup restore --to`) |

#### `POST /admin/backup/trigger`

Back up every database of the server as one set. Returns when the set is committed — or, with `async: true`, as soon as the backup is
admitted.

**Request body** (optional):
```json
{
  "destination": "./backups",
  "incremental": true,
  "baseBackupId": null,
  "async": false
}
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `destination` | string? | null | Override the destination. Null: the schedule's destination, else `Aouda:Archive:Destination`, else `<data path>/backups` |
| `incremental` | bool | true | false = full backup |
| `baseBackupId` | string? | null | Specific base backup ID; null = most recent |
| `async` | bool | false | true = answer `202` with the running job (below) once the backup is admitted; follow it with `GET /admin/backup/jobs/{id}`. An older server refuses the member (`400 REQUEST_MEMBER_UNKNOWN`) |

**Response** (`202 Accepted`):
```json
{
  "backupId": "backup-2026-11-21-150259-e1638d21",
  "createdUtc": "2026-11-21T15:02:59.4266741+00:00",
  "basedOn": null,
  "totalBytes": 87871,
  "newBytes": 87871,
  "fileCount": 53,
  "newFileCount": 53,
  "blobsUploaded": 53,
  "blobsSkipped": 0,
  "durationSeconds": 0.367
}
```

The counts are totals over the members. An incremental backup records its base in `basedOn`.

**Response with `async: true`** (`202 Accepted`) — the job, running (the shape of [`GET /admin/backup/jobs/{id}`](#get-adminbackupjobsid)):
```json
{
  "jobId": "job-20261201-100000-0123456789abcdef",
  "state": "running",
  "trigger": "manual",
  "startedUtc": "2026-12-01T10:00:00+00:00",
  "endedUtc": null,
  "progress": { "phase": "starting", "databasesTotal": 0, "databasesDone": 0, "filesTotal": 0, "filesProcessed": 0, "bytesTotal": 0, "bytesProcessed": 0 },
  "result": null,
  "error": null
}
```

The refusals below are answered the same way with or without `async`, at once: a backup that was not admitted is never a job. A failure
after admission is the job's `error`. There is no cancel (**BL-1773**); a server that stops cancels a running job and waits for it,
within its stop timeout, before it closes the databases — the job ends `failed` and its run is saved in the history.

**Errors:**

| Status | When |
|--------|------|
| 400 Bad Request | `BACKUP_DESTINATION_UNAVAILABLE`: the destination path cannot be created or accessed |
| 409 Conflict | `BACKUP_IN_PROGRESS`, `BACKUP_BRANCH_UNAVAILABLE`, or `BACKUP_DATABASE_NOT_OPEN`: the set takes every registered database, and one is not open (in `Aouda:SkipDatabases`, or quarantined) — open it or drop it, then retry |
| 503 Service Unavailable | `BACKUP_FENCE_TIMEOUT` or `BACKUP_BUFFERS_UNSEALED` (retry); `BACKUP_DESTINATION_UNAVAILABLE` for `azure://` / `gcs://` (**S3 is supported**) or a provider that is not registered; `BACKUP_ENGINE_NOT_READY`; (**BL-944, 0.4.0**) a backup refused for capacity (`MEMORY_BUDGET_EXCEEDED` / `WAL_CAPACITY_EXCEEDED`, with `Retry-After`) |
| 500 Internal Server Error | `BACKUP_FAILED` |

#### `GET /admin/backup/list`

List the sets at the configured destination, newest first.

**Response** (`200 OK`):
```json
{
  "backups": [
    {
      "backupId": "backup-2026-11-21-150259-e1638d21",
      "createdUtc": "2026-11-21T15:02:59.4266741+00:00",
      "basedOn": null,
      "totalBytes": 87871,
      "newBytes": 87871,
      "fileCount": 53,
      "newFileCount": 53,
      "databases": ["_serverauth", "_settings", "shop"],
      "pitrEligible": true,
      "complete": true,
      "members": [
        { "database": "_serverauth", "pitrEligible": true },
        { "database": "_settings", "pitrEligible": true },
        { "database": "shop", "pitrEligible": true }
      ]
    }
  ],
  "warning": null
}
```

- `complete` is `true` when the set's record is present, reads whole, and every database it names has its manifest. An incomplete set is listed and is never restored (`BACKUP_SET_INCOMPLETE`); its `pitrEligible` is `false`. A set taken before this release has no record and lists incomplete.
- `refused` appears (a string) when the set's record could not be read: another version, or damaged.
- `members[].pitrEligible` is `true` when that database's manifest recorded the WAL-root incarnation a point-in-time restore needs. `pitrEligible` on the set is `true` only when every member is. A database without a WAL (`unlogged`, `memory`) has no incarnation, and its backups are exact-restore-only; a backup of a database that has one is eligible even at WAL position `0`. A version-3 backup lists with `pitrEligible: false` and cannot be restored (below).
- `warning` is non-null when the destination is unavailable or some listing failed.

#### `GET /admin/backup/{id}`

One set: its record, and per member the manifest's cut, redo-start position and branches.

**Response** (`200 OK`), abridged to one member:
```json
{
  "backupId": "backup-2026-11-21-150259-e1638d21",
  "complete": true,
  "createdUtc": "2026-11-21T15:02:59.2808837+00:00",
  "completedUtc": "2026-11-21T15:02:59.7414278+00:00",
  "pitrEligible": true,
  "members": [
    {
      "database": "shop",
      "isAuthDatabase": false,
      "authDatabaseKind": "None",
      "linkedAuthDatabaseName": null,
      "isInternal": false,
      "manifestVersion": 4,
      "createdUtc": "2026-11-21T15:02:59.7246936+00:00",
      "walPosition": 406,
      "redoStartPosition": 225,
      "basedOn": null,
      "pitrEligible": true,
      "fileCount": 4,
      "totalBytes": 2054,
      "branches": []
    }
  ],
  "missing": [],
  "unrecorded": []
}
```

`walPosition` is the WAL position at the backup's fence; `redoStartPosition` is the position a point-in-time restore replays from — earlier, so rows that were in a write buffer at the fence come back. `branches[]` lists the branches the member's backup holds: `name`, `from`, `createdUtc`, `durabilityLevel`, `cutUtc`, `fileCount`, `bytes`. `missing` names members the record lists whose manifest is absent; `unrecorded` names manifests under the id that the record does not list. `404 BACKUP_NOT_FOUND` when there is no such set.

#### `POST /admin/backup/restore/{id}`

Restore the set with the given ID. The engines are stopped, restored and restarted: a blocking, server-wide operation.

An optional JSON body may carry `targetTime` for point-in-time recovery (PITR). An absent or empty body is an **exact restore** of that set: the response omits `targetTime` and `pitr`.

**Request body** (optional):
```json
{
  "targetTime": "2026-11-21T15:10:34Z"
}
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `targetTime` | string? (ISO-8601) | null | Restore to the last transaction whose commit time is `<=` this instant. Null = exact restore. Compared in UTC. |

**In a replica set**, both restore routes run on the primary only: on another member they answer `503 READ_ONLY`. A set's replicated databases restore whatever keys their tables have — a keyless table among them (the refusal of such a set is gone). On the primary an exact restore **replaces** each replicated database of the set: the database's current log ends with a drop frame, the restored database is a new log, and the call answers once a majority of the data-bearing members holds both — else `504 WRITE_CONCERN_TIMEOUT`, naming them (the restore is done on that member; a failover before a majority holds it can undo it). A point-in-time recovery on the primary is a replacement too: each replicated database's log is replayed to the target beside it and the recovered database becomes a new log whose first frame opens it in the primary's term; the call answers at a majority as an exact restore does. A point-in-time recovery on any member of a replica set — a set with one data-bearing member included — makes **every** database it recovers a new log, a `DoNotReplicate` database too (only the replicated ones of a set with two or more data-bearing members are also ended with a drop frame), and it never moves the node's term: a consistency token of a write the recovery undid answers `TOKEN_EPOCH_SUPERSEDED`. On a standalone the recovered database keeps its log and the node takes a new term. Every replicated database of the set is restored beside itself before any log is ended with its drop frame: a restore that fails before that answers with nothing dropped or changed.

#### `POST /admin/backup/restore`

Same operation, with both fields in the body. Omitting `backupId` while supplying `targetTime` selects the **newest complete set that lies wholly at or before that time**; `404` when there is none.

**Request body**:
```json
{
  "backupId": "backup-2026-11-21-151032-22d0e575",
  "targetTime": "2026-11-21T15:10:34Z"
}
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `backupId` | string? | null | Set to restore. Null with a `targetTime` selects the newest complete set at or before that time. |
| `targetTime` | string? (ISO-8601) | null | Point-in-time target. Null with a `backupId` is an exact restore. |

At least one of `backupId` or `targetTime` is required.

**Response** (`200 OK`) — exact restore (`targetTime` / `pitr` omitted):
```json
{
  "backupId": "backup-2026-11-21-150449-d1090a91",
  "restoredUtc": "2026-11-21T15:04:56.1835586+00:00",
  "filesRestored": 62,
  "bytesDownloaded": 105587,
  "durationSeconds": 0.3148055,
  "notInSet": [],
  "branches": []
}
```

**Response** (`200 OK`) — point-in-time restore:
```json
{
  "backupId": "backup-2026-11-21-151032-22d0e575",
  "restoredUtc": "2026-11-21T15:10:36.7220017+00:00",
  "filesRestored": 64,
  "bytesDownloaded": 107857,
  "durationSeconds": 0.2210697,
  "targetTime": "2026-11-21T15:10:34+00:00",
  "pitr": [
    { "database": "_serverauth", "replayed": true, "transactionsReplayed": 0, "rowsReplayed": 0, "lastAppliedCommitUtc": null, "stoppedAtTarget": false },
    { "database": "shop", "replayed": true, "transactionsReplayed": 2, "rowsReplayed": 2, "lastAppliedCommitUtc": "2026-11-21T15:10:32.4254192+00:00", "stoppedAtTarget": true }
  ],
  "notInSet": [],
  "branches": []
}
```

- `notInSet` lists registered databases that are not members of the restored set; they are left as they were.
- `branches[]` has one entry per member that has branches: `database`, `restored` (the branches an **exact** restore brought back) and `droppedBranches` (the branches a **point-in-time** restore dropped — a branch's history is not on its parent's timeline).
- `declarationConflict` (**BL-1379, 0.11.0**) is present only when the restored catalog conflicts with the databases declared in `aouda.json`: the restore succeeded and the engines are open, and the next process start fails on the same conflict until the declaration or the catalog is changed. See [Declared databases](../../guides/defaults-reference.md#declared-databases).
- A restore keeps each database's durability level: the level travels with the backup. The first open after an exact restore flushes the restored write buffers and takes longer.

PITR stops at the last transaction whose `TxCommit` is `<= targetTime` (ADR 0044 D-6) — a commit boundary, nothing finer. `lastAppliedCommitUtc` is that commit, in UTC.

**Errors:**

| Status | When |
|--------|------|
| 400 Bad Request | `BACKUP_REQUEST_INVALID` (neither field); `BACKUP_TARGET_TIME_INVALID` (`targetTime` in the future, or at or before the set's cut — the message names both instants — or the set is exact-restore-only); `BACKUP_MANIFEST_REFUSED` or `BACKUP_SET_REFUSED` (another format); `BACKUP_DESTINATION_UNAVAILABLE` (a member's backup cannot be read) |
| 404 Not Found | `BACKUP_NOT_FOUND`: the set does not exist at the destination, or no complete set lies at or before `targetTime` |
| 409 Conflict | `BACKUP_IN_PROGRESS`; `BACKUP_SET_INCOMPLETE`; `PITR_WINDOW_UNAVAILABLE` (the WAL archive does not reach back to the set's replay position, or a PITR from a set that predates an exact restore has no archive, or an archived segment of the window is not whole); `BACKUP_BLOB_DAMAGED`; `PITR_BULK_LOAD_UNAVAILABLE`; `RESTORE_LEAVES_NO_OPERATOR` (the set would leave nobody able to sign in and operate the server; nothing was changed); `REPLICA_SET_ROOT_BUDGET_EXCEEDED` (on a replica set's member, the restore would pass the set's root budget; nothing was changed) |
| 500 Internal Server Error | `PITR_FAILED`: staging or replay failed (**BL-980, 0.4.0**) — among them a replay that meets a WAL frame or catalog-DDL record this build does not read; the body names the database. A failed replay quarantines that database; retry via `POST /api/databases/{db}/unquarantine` (the open resumes the replay where it stopped, and the saved progress covers each schema change it had applied; a keyless table's rows an interrupted open had flushed before their deletes were read cannot be resumed: *Run the restore again; it starts from the backup.*) — except an auth database's, which runs on its staged copy before the swap: a refusal there leaves the auth database in place, unquarantined. `BACKUP_RESTORE_FAILED` for any other failure, among them a member whose files were restored and that did not open — the message names it, its quarantine and its cause, and `Restored and open: <names>` (a point-in-time restore answers this as `PITR_FAILED`) — and a database outside the set that was open before the restore and did not reopen after it: `Not in the set, and did not reopen: '<db>': <state>: <cause>` (one that was not open before — quarantined, skipped — is not named) |
| 503 Service Unavailable | `BACKUP_ENGINE_NOT_READY`; `BACKUP_DESTINATION_UNAVAILABLE` |
| 507 Insufficient Storage | `DISK_FULL`: the data directory's volume cannot hold the restore — what it writes (every member's backed-up files, the copy each auth database is restored into, the WAL a point-in-time restore stages) and a margin of 16 MiB and 5 %. The message names the bytes needed and the bytes free; `Retry-After: 30`; the body has `error` and `code` (no `remedy`: the middleware answers it, as for every `507`). What an in-place restore deletes first is not credited |

The 400s, the 404, the 409s `BACKUP_IN_PROGRESS` and `BACKUP_SET_INCOMPLETE`, `PITR_WINDOW_UNAVAILABLE` and the 507 `DISK_FULL` are decided before any engine stops: nothing was changed. The one exception is the window's last proof: the restore checks every archived segment of the window again as it stages it, and a segment that is not whole is found only then, after that member's backup files were restored — the member is left marked `restore.incomplete`, quarantined with `RESTORE_INCOMPLETE` until a restore of it completes, and the message says so. `BACKUP_BLOB_DAMAGED` says in its message which it was: a damaged catalog root, or a damaged first WAL segment a point-in-time restore checks before it starts, changed nothing (`Nothing of '<db>' was changed.` / `Nothing was changed.`); any other damaged blob, the other `PITR_*` codes and the 500s come after a member's files were changed. A restore over several databases that fails part-way stops there: the message ends `Databases already restored: <names>.` (or `No databases were restored.`) and those databases are at the restore; the database it failed on holds `restore.incomplete` and is quarantined with `RESTORE_INCOMPLETE` — it is not opened on a mixture of its old files and the backup's — until a restore of it completes, which clears the quarantine; `POST /api/databases/{db}/unquarantine` on it answers `503 RESTORE_INCOMPLETE` and leaves it quarantined. **The auth databases are the exception**: `_serverauth` and every other auth database of the set are restored each into a copy beside it, and swapped in by rename, last, only once every member has restored — so a restore that fails anywhere, the auth database included, leaves them as they were (the message says so), and the operator's key still signs in to run the restore again. The copies are restored and opened **before** any other member: a refusal of an auth database's copy — its replay, `RESTORE_LEAVES_NO_OPERATOR` — comes before anything is changed, and its message lists no restored database. A crash during the swap is finished by the next start: the old auth database before the swap's commit, the restored one from it. Fix the cause the `remedy` names, then restore again.

**A `200` is a verified restore**: every blob is checked against its SHA-256 and length as it is read, before the file gets its name, and a mismatch refuses the restore with `BACKUP_BLOB_DAMAGED`. The answer has no member that says so (the `integrityVerified` it carried was always `true`, and is gone).

#### `POST /admin/backup/prune`

Apply the saved retention policy. The body `{ "execute": false }` (the default) is a **dry run**: it returns the plan and deletes nothing. `{ "execute": true }` deletes exactly the plan it returns. With no policy saved the answer is `400 BACKUP_RETENTION_INVALID`.

**Response** (`200 OK`), a dry run with policy `keepLast 3, keepDays 14, pitrWindow 7 days`:
```json
{
  "executed": false,
  "policy": { "keepLast": 3, "keepDays": 14, "pitrWindow": "7.00:00:00" },
  "nowUtc": "2026-11-21T15:04:50.2970824+00:00",
  "sets": [
    { "backupId": "backup-2026-11-21-150449-d1090a91", "createdUtc": "2026-11-21T15:04:50.0405424+00:00", "complete": true, "keep": true, "rules": ["floor", "keepLast", "keepDays"] },
    { "backupId": "backup-2026-11-21-150259-e1638d21", "createdUtc": "2026-11-21T15:02:59.7246936+00:00", "complete": true, "keep": true, "rules": ["keepLast", "keepDays", "baseOf:backup-2026-11-21-150449-d1090a91"] }
  ],
  "databases": [
    { "database": "shop", "backupsDeleted": [], "blobsDeleted": 0, "bytesReclaimed": 0 }
  ]
}
```

`rules` names why a set is kept: `floor` (the newest complete, restorable set is always kept), `keepLast`, `keepDays`, `pitrWindow`, or `baseOf:<id>` (a kept set's incremental base). A set is kept or deleted whole. `blobGcWithheld` appears on a database when blob collection was withheld in its destination for the pass, with the reason (an unreadable kept manifest, or the WAL archive's manifest absent). `409 BACKUP_IN_PROGRESS`, `503`, `500 BACKUP_FAILED` as above.

#### `GET /admin/backup/retention` and `PUT /admin/backup/retention`

The saved policy, persisted in the server's settings. **There is no default: with none saved nothing is pruned** (every field `null`).

```json
{ "keepLast": 3, "keepDays": 14, "pitrWindow": "7.00:00:00" }
```

| Field | Type | Description |
|-------|------|-------------|
| `keepLast` | int? (≥ 1) | Keep the newest N sets |
| `keepDays` | int? (≥ 1) | Keep the sets of the last N days |
| `pitrWindow` | duration? (`d.hh:mm:ss`, > 0) | Keep what a point-in-time restore to any instant of this window needs |

`PUT` saves the **whole** policy: a term not given is not kept, and all `null` clears it. `400 BACKUP_RETENTION_INVALID` names the field in `details` (`"keepLast"`) and the rule in `error` (`"keepLast must be at least 1."`). Retention runs after every successful scheduled backup and on `prune`.

#### `GET /admin/backup/schedule`

Get the current backup schedule.

**Response** (`200 OK`):
```json
{
  "cronExpression": "0 2 * * *",
  "destination": "/var/aouda/archive",
  "incremental": true,
  "nextRunUtc": "2026-12-02T02:00:00+00:00",
  "lastRun": null
}
```

`cronExpression` is null when no schedule is set. `nextRunUtc` is the next occurrence of the cron
expression after now, in UTC (the schedule's zone); null with no schedule. The scheduler checks once a minute, so a run starts within a
minute of it. `lastRun` is the newest run of the [run history](#get-adminbackupruns) that is not running, or null.

#### `PUT /admin/backup/schedule`

Update (or disable) the backup schedule. Saved to the server's `_settings` database before it is applied (**BL-1016, 0.4.0**): a refused save is `503` and nothing changes.

**Request body:**
```json
{
  "cronExpression": "0 2 * * *",
  "destination": "./backups",
  "incremental": true
}
```

Set `cronExpression` to null to disable scheduled backups. The body takes these three members only: `nextRunUtc` and `lastRun`, sent
back from a `GET`, are refused `400 REQUEST_MEMBER_UNKNOWN`.

**Response** (`200 OK`): Returns the updated schedule (same shape as GET).

**Errors:**

| Status | When |
|--------|------|
| 400 Bad Request | `BACKUP_SCHEDULE_INVALID`: `cronExpression` is not a valid 5-field cron expression |
| 503 Service Unavailable | (**BL-1016, 0.4.0**) The save was refused (`WAL_CAPACITY_EXCEEDED`, `MEMORY_BUDGET_EXCEEDED`); `Retry-After` is set and the schedule is unchanged — retry. (0.3.0 answered `200` and the schedule reverted at the next start.) |

#### `GET /admin/backup/jobs/{id}`

A backup run as this server process knows it. Every run that takes the backup lock is a job — an
async trigger's, a synchronous one's and the schedule's — so a run in the [history](#get-adminbackupruns) that is `running` can be
followed here by its `runId`.

**Response** (`200 OK`):
```json
{
  "jobId": "job-20261201-100000-0123456789abcdef",
  "state": "succeeded",
  "trigger": "manual",
  "startedUtc": "2026-12-01T10:00:00+00:00",
  "endedUtc": "2026-12-01T10:00:01.2+00:00",
  "progress": { "phase": "complete", "databasesTotal": 3, "databasesDone": 3, "filesTotal": 53, "filesProcessed": 53, "bytesTotal": 87871, "bytesProcessed": 87871 },
  "result": { "backupId": "backup-2026-12-01-100000-e1638d21", "createdUtc": "2026-12-01T10:00:00.1+00:00", "basedOn": null, "totalBytes": 87871, "newBytes": 87871, "fileCount": 53, "newFileCount": 53, "blobsUploaded": 53, "blobsSkipped": 0, "durationSeconds": 0.9 },
  "error": null
}
```

| Field | Description |
|-------|-------------|
| `state` | `running`, then `succeeded` (with `result`, the synchronous trigger's answer) or `failed` (with `error`: `{ code, message }` — the code the synchronous trigger would have answered, or a server-wide refusal's such as `DISK_FULL`). `succeeded` only for a committed set |
| `trigger` | `manual` or `schedule` |
| `progress.phase` | `starting`; the engine's phase of the database reported last (`creatingCheckpoint`, `buildingManifest`, `uploadingBlobs`, `writingManifest`); `writingSetRecord` once every database is done; `complete`. A failed job keeps the phase it failed in |
| `progress.databasesDone` / `databasesTotal` | The set's progress |
| `progress.files*` / `bytes*` | The **new** files and bytes of the databases that have reached their upload, summed; they grow as databases start |

A process keeps its running job and its newest 20 finished jobs in memory; an id it does not know is `404 BACKUP_JOB_NOT_FOUND`.

#### `GET /admin/backup/runs`

The run history: the newest runs first, at most 50, manual and scheduled. A run is in it once it has
taken the backup lock — a trigger refused before (`BACKUP_IN_PROGRESS`, `BACKUP_ENGINE_NOT_READY`, a provider not registered) is not a
run. Finished runs are kept in the server's `_settings` database and survive a restart; a `running` line is never saved (`_settings` is
in the set being taken), so a run cut off by a restart is not in the history after it. Like the last-backup time of
`GET /health/detailed`, the history is the settings database's: a restore brings back the history as it was when the set was taken.

**Response** (`200 OK`):
```json
{
  "runs": [
    {
      "runId": "job-20261201-020000-89abcdef01234567",
      "trigger": "schedule",
      "async": false,
      "state": "failed",
      "startedUtc": "2026-12-01T02:00:00+00:00",
      "endedUtc": "2026-12-01T02:00:00.4+00:00",
      "durationSeconds": 0.4,
      "result": null,
      "error": { "code": "BACKUP_DESTINATION_UNAVAILABLE", "message": "Backup destination for 'sales' is not accessible: …" }
    }
  ]
}
```

`state` is `running` (this process's run), `succeeded` (with `result`) or `failed` (with `error`).

#### `POST /admin/backup/destination:test`

Test a destination: the server opens it, writes a small probe file at its base
(`.aouda-destination-probe-<id>`, which no backup listing reads), reads it back (the bytes must be the ones written) and deletes it.
Each step is bounded at 15 seconds; the first that fails ends the test. A probe a failed `write` or `read` may have left is deleted,
best effort, before the answer.

**Request body** (optional): `{ "destination": "s3://bucket/backups" }` — absent or null: the destination a trigger would use. An
`s3://` destination uses the server's S3 settings (`Aouda:Archive:S3`, else the AWS SDK's default credentials).

**Response** (`200 OK`), also when the test fails:
```json
{
  "destination": "s3://bucket/backups",
  "provider": "s3",
  "ok": false,
  "steps": [
    { "step": "open", "ok": true, "elapsedMs": 3.1 },
    { "step": "write", "ok": false, "elapsedMs": 118.4 }
  ],
  "failedStep": "write",
  "code": "BACKUP_DESTINATION_UNAVAILABLE",
  "message": "The probe could not be written: Access Denied"
}
```

`ok: true` has the four steps `open`, `write`, `read`, `delete` and null `failedStep`, `code` and `message`. A destination whose provider
this server does not have (`azure://`, `gcs://`, or `s3://` without the provider) fails at `open`. No configured access key id or secret
access key is in the answer or in the server's log line for the test: they are replaced by `[redacted]` wherever they occur.

#### Branch routes during a backup

While a backup captures (or uploads) a database's branches, creating or deleting a branch of that database answers `409 BRANCH_BUSY` with a `remedy`; retry when the backup is done. A create also answers it when it cannot take its cut of the database now (see [`POST …/branches`](schema-and-branches.md#post-apidatabasesdbbranches)).

---

### Replication Endpoints

#### `GET /admin/replication/status`

Get replication status: this node's own, and the replica set's members as this node knows them. Needs `manage` on the server.

**Response** (asked of the primary):

```json
{
  "role": "Primary",
  "currentPrimary": null,
  "walPosition": 1000,
  "lagBytes": 0,
  "term": 3,
  "writeMajority": "available",
  "writeMajorityHeard": ["node-a:5433", "node-b:5433", "node-c:5433"],
  "writeMajorityNeeded": 2,
  "canAcceptWrites": true,
  "leaseGeneration": null,
  "rootBudget": 256,
  "rootsHeld": 4,
  "rootsHeardLargest": 4,
  "perDatabaseLag": {
    "app": {
      "walPosition": 1000,
      "primaryPosition": 1000,
      "lagBytes": 0,
      "tokenCoveredPosition": 1000,
      "bulkLoadHold": null,
      "appliedPosition": null,
      "applyStopped": null,
      "logIntakeStopped": null,
      "historyHead": { "term": 3, "start": 4096, "writer": "6751c41254264939819d677a00990190" }
    }
  },
  "members": [
    {
      "address": "node-a:5433",
      "nodeId": "6751c41254264939819d677a00990190",
      "role": "Primary",
      "isSelf": true,
      "isHidden": false,
      "isReadCandidate": true,
      "recovering": false,
      "perDatabaseStatus": { "app": { "walPosition": 1000, "lagBytes": 0, "acknowledgedPosition": null } }
    },
    {
      "address": "node-b:5433",
      "nodeId": "0b3f6c1e2d4a4f8e9a7c5d3b1e0f2a4c",
      "role": "Secondary",
      "isSelf": false,
      "isHidden": false,
      "isReadCandidate": true,
      "recovering": false,
      "perDatabaseStatus": { "app": { "walPosition": 700, "lagBytes": 300, "acknowledgedPosition": 640 } }
    },
    {
      "address": "node-c:5433",
      "nodeId": null,
      "role": "Unknown",
      "isSelf": false,
      "isHidden": false,
      "isReadCandidate": false,
      "recovering": null,
      "perDatabaseStatus": {}
    }
  ]
}
```

The top-level `lagBytes` is this node's, the largest of its databases; `0` on a primary and on a standalone server. It is `null` on any other node that knows no position its term's primary named (it was `0`).

`term` is this node's durable election term, the one counter a replica set fences with; it replaces `fencingToken`, which carried the same number. `writeMajority` is `"available"` on the primary of a replica set while it hears, within `ElectionTimeoutMs`, enough data-bearing members to achieve a `w:majority` write (`writeMajorityHeard`, itself first, against `writeMajorityNeeded`, ⌊N/2⌋ + 1), and `"unavailable"` while it does not; the primary logs `WRITE_MAJORITY_UNAVAILABLE set=<name> heard=<k> needed=<m>` and `WRITE_MAJORITY_AVAILABLE …` once per change, and the gauge `aouda.replication.write_majority_available_state` follows it. All three are `null` on any other node.

`leaseGeneration` is the lease generation this node uses when its set's tie-breaker is a lease in an S3-compatible store ([form 3](../../guides/replication.md#the-lease-in-an-s3-compatible-store-form-3)): the lease object is `<key>.g<leaseGeneration>`, and you may delete every `<key>.g<n>` below it (below the lower of the two data members' values, when they differ). It is `0` while the node knows no generation yet (a set's first start), and `null` on a node whose set has no lease and on a standalone server.

`rootBudget` is the most replicated databases a member of this replica set may hold — live ones, and dropped ones a member keeps until every member holds the drop and it is forgotten — because every election message carries each one; `rootsHeld` is how many this node holds, and `rootsHeardLargest` the most a member reported in its last heartbeat (`null` until one is heard). A database create, a restore or a declaration reload that would take a member past `rootBudget` is refused with `409 REPLICA_SET_ROOT_BUDGET_EXCEEDED`, nothing changed — counting what each member is bound to hold: this node's databases, plus the dropped ones a member reported that this node no longer keeps (it receives every one this node holds), and never less than the most a member reported; a node-local (`DoNotReplicate`) database does not count. All three are `null` on a standalone server and a one-member set.

`perDatabaseLag` has one entry per database this node has a position for, and is this node's own view. `primaryPosition` is the
primary's position as this node knows it — on a primary and on a standalone server its own (it was `0` there, or
a dead predecessor's after a failover). The positions a node learns from a primary belong to that primary's
term: a node keeps one record of the primary's node id, its term and its ends, every role change clears it, and a dropped database leaves it.
`primaryPosition` and `lagBytes` are **`null` when this node does not know the position its term's primary named** — before it has heard a
primary, and after its term moved past its primary's (it voted in a failover) until the new primary is heard. They were `0`, which read as
"no lag", and a promoted node's lag was measured against its predecessor's last heartbeat. Every replicated database open on the node is
listed (a database used to enter only at its first write or applied frame after a start), and `historyHead` is its log's last epoch —
`{ "term", "start", "writer" }`, the writer's node id, as the history's entry and the `EPOCH_OPENED` log line name it — or `null` when the
log has no history yet. A sampler that collects every member's heads sees two writers of one term without reading a volume. (**Lead S18a, 0.6.0**) `tokenCoveredPosition` is the position a consistency token for that database is covered at here: on a replica its applied
position, and never past an accepted bulk load that is not visible here yet — `bulkLoadHold` names the earliest such load (`position`
is the head it was accepted at, which tokens stop at; `loadsHeld` counts every such load), `null` when there is none. A replica holds an
accepted load from the accept in its log until it has catalogued the load or seen it aborted; the former hold on a load's closing frame
("not fetched all of its segments") is gone, since a load's files now reach a replica before its closing frame. A read presenting a
token past the hold waits, then answers `TOKEN_UNSATISFIED` or `TOKEN_FETCH_PRIMARY` as for any lagging replica.

`appliedPosition` is, on a replica, the end of its last pass — every frame below it is applied and reads are
answered at it — and `null` on a database that is not a replica. `applyStopped` is `null` unless the database's apply is stopped on
this node; then it says where and why, and the node refuses the database's reads with `503 REPLICA_APPLY_STOPPED` until an operator acts:

```json
"applyStopped": {
  "position": 81920,
  "tag": 200,
  "cause": "unknown-tag",
  "detail": "frame 200 at position 81920 is not applied by a replica's pass on this build",
  "sinceUtc": "2026-12-03T03:40:12.5512331Z",
  "retainedWalBytes": 4096
}
```

`cause` is the code of the server's log line `REPLICA_APPLY_STOPPED database=<db> position=<p> tag=<t> cause=<code>`; `tag` is `0` when the
stop is not a frame's (`stream-frame-corrupt`: the stream failed its integrity check twice at that position, which stops the database's
log as well). A stop on an error that is not a frame's refusal (a pass that failed) has `tag` `0`, the error's
type as its `cause` (`NullReferenceException`, say) and its message as `detail`, followed by the method it was thrown in
(`… (at Aouda.Engine.Api.AoudaEngine.SomeMethod(…))`); the server's error log line carries the error with its whole stack, which is what
to send with a report. `retainedWalBytes` is the log the database keeps from its replay position — where a restart of the node replays from — to its end. The replica keeps appending and acknowledging
its log while its apply is stopped. The counter `aouda.replication.apply_stops_total` counts stops since the start.

`logIntakeStopped` is `null` unless the database's **log intake** is stopped on this replica: its
stream received bytes of the database — frames for its log, a bulk load's store files or an image — that the node's disk could not take
because it is full. Nothing past `position` (the end of the node's log of the database) is appended or acknowledged, so the replica falls
behind and counts toward no `w:majority` write, and while its log is behind its peers' it cannot be elected (a vote it casts must be
written to its own disk first, so a full disk can withhold its votes too). It is not a stopped apply (`applyStopped` stays `null`: the apply
refused nothing) and needs no operator action beyond freeing space: the stream retries with a backoff (up to 30 s), and the field is `null`
again once a write succeeds. A full disk can also **stop** the database's log (a failed sync, or a short write that could not be rolled
back): such a log takes nothing until the database is reopened (a restart), so it is not shown here — `GET /health` names it
(`failStoppedDatabases`), and the node logs `LOG_INTAKE_WITHDRAWN database=<db>` if a stop was shown before.

```json
"logIntakeStopped": {
  "reason": "disk-full",
  "position": 974,
  "detail": "The disk holding the WAL is full: the request was not applied. Free space and retry.",
  "sinceUtc": "2026-12-08T00:54:31.5120000Z"
}
```

`reason` is `disk-full`; `sinceUtc` is the first failure of this stop. The node logs `LOG_INTAKE_STOPPED database=<db> reason=disk-full
position=<p>` when the stop begins and `LOG_INTAKE_RESUMED database=<db>` when it ends. Only the member whose disk is full reports it — ask
that member's status; the primary's `members` show it as a member whose `walPosition` does not move.

A member has no `subscriptions` any more: replication is chosen per database (its `replicationMode`), never per table or per replica, and `GET /admin/replication/coverage` is gone (`404`).

(**BL-1466, 0.13.1**) `members` is the topology's member list with what the anonymous topology does not carry. **Which secondary is
behind is read here, and from the primary**: a secondary knows the other members from their heartbeats only. On a standalone node it
holds the node itself.

| Member field | Meaning |
|---|---|
| `address`, `role`, `isSelf`, `isHidden`, `isReadCandidate` | as in the [topology](#get-adminreplicationtopology) |
| `nodeId` | The member's node id, 32 lowercase hex — the one its election messages, its stream and its epochs' writer carry, and `GET /admin/node` answers. This node's own for itself; a member's from its last heartbeat (on the primary, from its stream connection when no heartbeat was heard); `null` when unknown |
| `recovering` | The member says it is recovering: it votes and stands for election only once every replicated database it holds has caught up to the point the set had when it joined or restarted. This node's own for itself, a member's from its last heartbeat; `null` when never heard |
| `perDatabaseStatus` | database name → `{ "walPosition", "lagBytes", "acknowledgedPosition" }`. `walPosition` is where the member is in that database's log; `lagBytes` is how many WAL bytes that is behind the primary, `0` for the primary itself. `lagBytes` is **`null` when this node does not know the primary's position** for the database, and a member this node has not heard from has an **empty** `perDatabaseStatus`: both are *unknown*, not *no lag*. Until this release an unknown lag was `0`, and so was every secondary's when the primary was asked and the asked node's own `acknowledgedPosition` is, on the primary, the end of that database the member acknowledged on its stream connection — the connection its certificate names, joined to the member by node id, never by a network endpoint — and `null` on any other node or before its first acknowledgement |

---

### Cluster Endpoints

All endpoints are under `/admin/cluster/`.

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/admin/cluster/promote` | Make this node the primary: by hand (`down`) in a two-data-member set, else an election started here |
| `POST` | `/admin/cluster/failover` | The planned switchover: this primary hands over to a replica that holds its every end |
| `GET` | `/admin/cluster/config` | Get the cluster configuration this node runs with |

**Membership is static.** A replica set is `Aouda:ReplicaSet` — its `Name`, its `Members` and the
timings — configured identically on every member; a change of members, or of the heartbeat interval or election timeout, is a
configuration change and a restart of every member. The routes that changed it at runtime are removed: `POST /admin/cluster/join`,
`DELETE /admin/cluster/leave` and `POST /admin/cluster/drain/{nodeAddress}` answer `404`, and `PATCH /admin/cluster/config` answers `405`.
A server started with `--join` or `--role` (`Aouda:Join`, `Aouda:Role`), or with `Aouda:ReplicaSet:ThisNode:TemperatureProfile` or
`…:HotTableHints`, is refused at start with `SETTING_REMOVED`, naming the setting. A cluster record saved by an older build's join in the
`_settings` database is not read (`CLUSTER_RECORD_IGNORED` is logged at start). To take a node out of a set, stop it, remove
`Aouda:ReplicaSet` and run `aouda replication clear-member --data-dir <dir>` on its data directory.

#### `POST /admin/cluster/promote`

Make this node the primary. Answered once the outcome is known — before, it answered `200` "Election
started" before anything was known, and in a two-member set with the other member down nothing happened. CLI: `aouda cluster promote
[--down <address>]`.

**Body** (optional): `{ "down": "<member address>" }` — the other member of a set of **two data-bearing members with no tie-breaker**, as
`Aouda:ReplicaSet:Members` names it, **stopped or cut off from its clients**.

- **Two data-bearing members, no tie-breaker.** The node probes the other member. If it answers, the promote is an ordinary election with
  both votes (an answer wins over `down`: a member that answers is not down), or `primary alive` if the other member is the primary — step
  it down first. If it does not answer and `down` names it, the node promotes itself **by hand** in the smallest term above every term it
  knows whose parity is its position among the two members (lower-cased, sorted): the two members' by-hand terms never collide, so
  promotes on both sides of a partition take two terms and, healed, converge on the higher. Every write acknowledged at `w:majority` (both
  members) is on the promoted node. Writes the old primary acknowledged at `w:1` and the new one never received read `TOKEN_EPOCH_SUPERSEDED`
  — and a wrong `down` (the other member was alive and serving its clients) loses every `w:1` write it takes until it hears the new term.
  A node that was promoted by hand and **restarts while the other member is still down needs the promote again**: it cannot tell "the other
  is down" from "the other was promoted while I was down".
- **Any other set** (three or more data-bearing members, or a tie-breaker): the promote is an election started on this node — a pre-vote
  first, so a healthy primary is never deposed by it. `down` is refused (`no by-hand in this shape`).

**Response (200):**

```json
{
  "term": 7,
  "databases": [
    { "name": "orders", "end": 1203344, "primaryEndLastHeard": 1250210 },
    { "name": "archive", "end": null, "primaryEndLastHeard": 88120 }
  ],
  "message": "This node is the primary of term 7. ..."
}
```

`end` is this node's durable end of the database's log when it was promoted; `primaryEndLastHeard` the old primary's end it last heard
(`null` when none) — the difference is a lower bound of the replication lag the promote gave up. A database with `"end": null` is one this
node does not hold: **the old primary drops it when it rejoins** — copy what you need from it before you start it again.

**Refusals:** `409 PROMOTE_REFUSED`, nothing changed, with `details.reason`:

| `details.reason` | Meaning |
|---|---|
| `already primary` | This node is the primary |
| `not eligible` | An arbiter, a hidden, backup or priority-0 member, or no member of a set |
| `not seeded` | The node has not learned the set's term since it lost its election state |
| `not recovered` | The node lost data and has not caught up to what it may have acknowledged; `details.database` names the database |
| `bootstrapping` | A replicated database has no complete copy yet (`details.database`) |
| `apply stopped` | A replicated database's apply is stopped (`details.database`; `REPLICA_APPLY_STOPPED`) |
| `name collision` | Two databases of one name on two roots (`details.database`) |
| `no by-hand in this shape` | `down` given outside two data-bearing members with no tie-breaker |
| `primary alive` | `details.member` answered that a primary is alive: step it down first (`aouda cluster step-down`) |
| `election lost` | The election (its pre-vote or its vote) was lost; `details.voterReason` / `voterReasonText` is the voter's reason |
| `member not named` | The other member (`details.member`) did not answer and `down` did not name it — make sure it is stopped, then repeat with `down` |

```json
{ "error": "reason=member not named: 'db-b:5433' did not answer; ...", "code": "PROMOTE_REFUSED",
  "details": { "reason": "member not named", "member": "db-b:5433", "term": 4 } }
```

---

#### `POST /admin/cluster/failover`

The planned switchover, on the primary (CLI `aouda cluster step-down`): the primary stops taking writes
(a write is refused `NOT_PRIMARY`), flags *stepping down* in its heartbeat and waits — at most `ElectionTimeoutMs` — until one replica has
acknowledged the end of the log of every replicated database (the end is final once writes stop, so an `os` database's writes, acknowledged
`w:1` before their sync, are covered too); then it steps down and the replica is elected in the next term. Nothing
acknowledged is lost, `w:1` included. Before, it stepped down at once and started an election on itself.

**Response (200):** `{ "term": 4, "message": "This node stepped down from term 4; ..." }`

**Refusals:** `409 STEP_DOWN_REFUSED` with `details.reason`: `not primary` (nothing was done); `replica behind` — no replica acknowledged
this node's end on `details.databases` in time; `check failed` — the switchover's fence, or the node's
read of whether a replica holds its ends, failed (a local error; the server's log line `SWITCHOVER_CHECK_FAILED` names it, the answer does not). After `replica behind` or `check failed` the node is never
left without a writer: `details.writable` says what it is now — `true`, the writer of its term again (it takes writes as before; retry once
the replica has caught up or the error is fixed), or `false`, a replica, with `details.demotedBy` naming why: `higher term` (a candidacy or a
later primary reached it meanwhile), `another demotion` (a demotion at its own term) or `reopen failed` (its logs could not be reopened for
writes on this node). A node that is a replica takes no writes; the set elects a primary as it does after any step-down.

---

#### `GET /admin/cluster/config`

Get the cluster configuration this node runs with.

**Standalone response (200):**

```json
{ "mode": "standalone", "heartbeatIntervalMs": 0, "electionTimeoutMs": 0 }
```

**Cluster response (200):**

```json
{
  "mode": "cluster",
  "replicaSetName": "rs0",
  "members": [
    { "address": "node1:5000" },
    { "address": "node2:5000" }
  ],
  "thisNode": { "address": "node1:5000", "priority": 5, "arbiter": false },
  "heartbeatIntervalMs": 2000,
  "electionTimeoutMs": 10000
}
```

---

### Runtime Config Endpoints

All endpoints are under `/admin/config`.

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/admin/config` | Get current runtime mutable config |
| `PATCH` | `/admin/config` | Patch mutable runtime config fields |
| `GET` | `/admin/config/schema` | List mutable vs immutable fields |

#### `GET /admin/config`

Returns current runtime configuration snapshot.

**Response** (`200 OK`):

```json
{
  "memory": {
    "maxTotalRamBytes": 2147483648,
    "maxHotBytes": 0,
    "maxPageCacheBytes": 0
  },
  "backup": {
    "cronExpression": "0 2 * * *",
    "destination": "./backups",
    "incremental": true
  },
  "logging": {
    "level": "Warning",
    "levelSource": "startup",
    "categories": {},
    "effectiveLevels": [
      { "category": "Default", "level": "Warning", "provider": null },
      { "category": "Aouda.Server.Observability.BulkLoadCommitLog", "level": "Information", "provider": null },
      { "category": "Aouda.Server.Startup", "level": "Information", "provider": null }
    ]
  }
}
```

`logging` is the levels in force, read from the filters the server's loggers use:

| Field | Meaning |
|-------|---------|
| `level` | The level written for a category no rule names (the default). Before this change it was the last saved string, `Information` on a server never patched, which logged at `Warning` |
| `levelSource` | `runtime` when `logging.level` was set by `PATCH`; `startup` when the levels the server started with apply (configuration's `Logging:LogLevel`, else the [shipped levels](../../guides/defaults-reference.md#logging-defaults)) |
| `categories` | The per-category levels set by `PATCH`, by category |
| `effectiveLevels` | Every level rule in force, the default first: `category` (a logger-name prefix, `Default` for the fallback), `level`, and `provider` (`null`: every log provider; a name when configuration scoped the rule to one, as `Logging:Console:LogLevel`) |

#### `PATCH /admin/config`

Patch mutable runtime config values.

**Mutable field paths:**
- `memory.maxTotalRamBytes`
- `memory.maxHotBytes`
- `memory.maxPageCacheBytes`
- `backup.cronExpression`
- `backup.destination`
- `backup.incremental`
- `logging.level`
- `logging.categories`

**`memory.maxHotBytes` and `memory.maxPageCacheBytes` govern**. They are the same server-wide caps as
`Aouda:Memory:MaxHotBytes` (`T10`) and `Aouda:Memory:MaxPageCacheBytes` (`T12`): a PATCH takes effect at once on every database,
each getting its share of the figure as the configuration keys do (the slices add up to the value you set), and on every database
opened later. `0` means "derived" (45 % of the governed budget for the hot tier, 10 % of each database's share for the page cache).
They are saved and apply again after a restart; a saved `0` is "not set", so the startup configuration's value stands — a PATCH of
`0` returns a cap to derived until the next restart, and to the configuration file's value after it. A PATCH of
`memory.maxTotalRamBytes` alone saves no cap. If the PATCH also resizes `memory.maxTotalRamBytes` and the resize is rejected, the
caps are put back too. Before, both were validated, saved and echoed by `GET /admin/config`, and changed nothing.

**`logging.level` and `logging.categories` change what the server logs**, at once — every logger, those already
made included — and again after a restart (they are saved in `_settings` before they are applied). Before, `logging.level` was
validated, saved and echoed, and reached no logger; a level saved by such a server is not applied at start (`GET` answered
`Information` whatever the server logged at, so a saved level may not be one anybody chose): set it again.

- `logging.level` is one of `Trace`, `Debug`, `Information`, `Warning`, `Error`, `Critical`, `None` (any case; a number is refused).
  It **replaces every startup level rule** — configuration's `Logging:LogLevel` (a provider's too) and the shipped levels — as any
  `Logging:LogLevel` replaces the shipped ones. `null` removes it: the startup levels apply again.
- `logging.categories` is a merge patch of per-category levels over what is in force: a category with a level sets it, a category
  with `null` removes it, `"categories": null` removes them all. A category is a logger-name prefix matched without case, as in
  `Logging:LogLevel` (`Aouda.Engine` covers `Aouda.Engine.Storage.…`); one `*` is allowed. Refused: a blank or padded name, `Default`
  (set `logging.level`), a control character, more than one `*`, more than 256 characters, more than 100 categories.
- With no runtime `level`, the categories overlay the startup levels, which otherwise stand. With one, they tune it:
  `{"level":"Information","categories":{"Microsoft.AspNetCore":"Warning"}}` keeps the framework's per-request lines out.

**Request body** (all fields optional):

```json
{
  "memory": {
    "maxTotalRamBytes": 1073741824
  },
  "logging": {
    "level": "Warning",
    "categories": { "Aouda.Engine.Storage": "Debug", "Microsoft.AspNetCore": null }
  }
}
```

**Response** (`200 OK`): updated config (same shape as `GET /admin/config`).

**Errors:**

| Status | When |
|--------|------|
| `400 Bad Request` | Unsupported/immutable fields, invalid values (e.g., non-positive memory cap), an invalid log level or category (the message names `logging.level` or `logging.categories`); nothing changes |
| `503 Service Unavailable` | (**BL-1016, 0.4.0**) A save was refused (`WAL_CAPACITY_EXCEEDED`, `MEMORY_BUDGET_EXCEEDED`); `Retry-After` is set. Every section the request sets is saved before any is applied, and one saved before a later refusal is put back, so nothing changes — retry. (0.3.0 applied the change, answered `200` and lost it at the next start; a refused save of `memory.maxTotalRamBytes` was a `409`.) |

#### `GET /admin/config/schema`

Returns mutable and immutable config field paths.

**Response** (`200 OK`):

```json
{
  "mutableFields": [
    "memory.maxTotalRamBytes",
    "memory.maxHotBytes",
    "memory.maxPageCacheBytes",
    "backup.cronExpression",
    "backup.destination",
    "backup.incremental",
    "logging.level",
    "logging.categories"
  ],
  "immutableFields": [
    "dataPath",
    "port",
    "bind",
    "replicaSet",
    "archive",
    "auth",
    "databases"
  ]
}
```

---

### Capability Discovery Endpoint

#### `GET /admin/capabilities`

Returns feature and provider capability metadata for Studio and MCP clients.

**Response** (`200 OK`):

```json
{
  "version": "0.1.0",
  "mode": "standalone",
  "backupProviders": ["local", "s3"],
  "features": {
    "clusterLifecycle": true,
    "backupManagement": true,
    "runtimeConfig": true,
    "capabilityDiscovery": true,
    "nodeInfo": true,
    "nodeLogs": true,
    "nodeLogStream": true,
    "insertColumnBatch": true,
    "queryColumnBatch": true
  }
}
```

`backupProviders` names the destination providers this server can use: `local` always, `s3` when the S3 provider is registered (a
server does that at start). It was `["local"]` whatever the server could do. `azure` and `gcs` are not
implemented.

`features.insertColumnBatch` (**ColumnarCore S06, 0.2.0**): `POST …/tables/{name}/rows` reads the column-batch
frame as well as JSON (see [`POST …/rows`](data-mutation.md#post-apidatabasesdbtablesnamerows)). Absent on a server that predates it.

`features.queryColumnBatch` (**ColumnarRead S16, 0.3.0**): `POST …/query` and a named query's execute answer with
column-batch frames when the request's `Accept` lists them (see [`POST …/query`](databases-and-queries.md#post-apidatabasesdbquery)). Absent on a
server that predates it.

---

### Node Info and Logs Endpoints

All endpoints are under `/admin/node`.

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/admin/node` | Node identity and resource snapshot |
| `GET` | `/admin/node/logs` | Recent in-memory logs with filtering |
| `GET` | `/admin/node/logs/stream` | SSE stream of new log entries |

#### `GET /admin/node`

**Response** (`200 OK`):

```json
{
  "nodeId": "6751c41254264939819d677a00990190",
  "address": "localhost:5000",
  "role": "Standalone",
  "version": "0.1.0",
  "uptimeSeconds": 123,
  "processId": 12345,
  "machineName": "MYMACHINE",
  "osDescription": "Microsoft Windows 10.0.26200",
  "processorCount": 16,
  "workingSetBytes": 180000000,
  "gcHeapBytes": 42000000,
  "disk": {
    "totalBytes": 790487887872,
    "freeBytes": 499797565440,
    "dataBytes": 134305057,
    "dataMeasuredAtUtc": "2026-12-01T23:13:35.86+00:00"
  },
  "cpu": {
    "processPercent": 3.04,
    "coresUsed": 0.853,
    "windowSeconds": 9.98
  }
}
```

`nodeId` is the node id: 32 lowercase hex, kept in the data directory across restarts — the id a
replica set's election and stream carry, every epoch's writer names and `GET /admin/replication/status` shows per member. It was
`<machine>-<pid>`, new at every start.

`disk` and `cpu`. A figure the server cannot read is `null`, never `0`.

| Field | Meaning |
|-------|---------|
| `disk.totalBytes`, `disk.freeBytes` | The volume the data path is on: its size, and the bytes available to the server (the probe the WAL size governor reads; on Linux the mount the data directory is on) |
| `disk.dataBytes` | The sum of the data directory's file sizes (links not followed). Measured at most once every 30 s, off the request; `null` when the walk does not finish within 5 s, and then not tried again for 5 minutes |
| `disk.dataMeasuredAtUtc` | When `dataBytes` was measured |
| `cpu.processPercent` | The server process's CPU time over the window, as a percentage of every core (`processorCount`), 0–100 |
| `cpu.coresUsed` | The same in cores (2.5 = two and a half cores busy on average) |
| `cpu.windowSeconds` | The window: the time since the previous sample, normally at most 10 s |

#### `GET /admin/node/logs`

Query parameters:

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `level` | string | null | Minimum log level filter (`Trace`, `Debug`, `Information`, `Warning`, `Error`, `Critical`) |
| `contains` | string | null | Case-insensitive substring match against category/message |
| `limit` | int | 200 | Max entries returned (1..1000) |

**Response** (`200 OK`):

```json
{
  "entries": [
    {
      "timestampUtc": "2026-04-06T18:22:14.123Z",
      "level": "Warning",
      "category": "Aouda.Server.Startup.AoudaHostedService",
      "message": "Server memory budget: 2,147,483,648 bytes"
    }
  ]
}
```

#### `GET /admin/node/logs/stream`

Server-Sent Events endpoint (`text/event-stream`) that emits `log` events as new entries are written.

(**BL-1001, 0.14.0**) A stream ends when the credential it was opened with stops authenticating, a key and a session token alike: at once when it is revoked on this node, otherwise within one `Aouda:WebSocket:HeartbeatInterval` (default 20 s: an expiry, a session signed out or ended, a principal disabled). Its last event is `auth_error`, with the codes of [a revoked or expired credential](websocket.md#realtime-revoked-credential), and the response then ends:

```text
event: auth_error
data: {"code":"AUTH_CREDENTIAL_REVOKED","message":"Token has been revoked"}
```

Up to 0.13.0 a revoked key's stream stayed open.

**Event shape:**

```text
event: log
data: {"timestampUtc":"...","level":"Information","category":"...","message":"..."}
```

---

#### `POST /admin/replication/bootstrap/{db}`

Re-bootstraps the database `{db}` on this **replica**: the replica's stream to the primary is closed, and the next
one asks the database's image — the primary's backup cut, sent on the replication stream with each file's SHA-256 — whatever the primary
would have answered for it. The image replaces the replica's copy whole, under the primary's WAL root and history (the copy's history is
logged `EPOCH_HISTORY_DISCARDED … reason=re-image` first), is registered with the image's options, and is then followed from the primary's
log. It is the recovery for a stopped apply (`REPLICA_APPLY_STOPPED`), or for any copy an operator no longer trusts. Requires `Manage` on the
server.

| Status | Body | When |
|---|---|---|
| `202` | `{ "database": "<db>", "status": "requested" }` | The image is asked on the next stream. The replica logs `ImageRequest` and, once installed, `REPLICA_IMAGE_INSTALLED`; the primary logs `IMAGE_SENDING` / `IMAGE_SENT`. `GET /admin/replication/status` then shows the database's positions under the primary's root |
| `404` | `{ "error": "…" }` | This replica holds no replicated database of that name (a `DoNotReplicate` database is node-local, never imaged) |
| `409` | `{ "error": "…" }` | This node is a primary or a standalone: there is no primary to ask |

---

#### `GET /admin/replication/topology`

Get cluster topology: the replica set's name, its members (address, role, hidden, read candidate), the
read candidates and the primary. No credential is needed, so it names no
database and carries no WAL position or table subscription (**BL-1466, 0.13.1**). A member has **exactly** the
five fields below: `perDatabaseStatus` and `subscriptions`, sent as `{}` and `null` since 0.13.1, are removed, and so is
`temperatureProfile` — temperature profiles were removed, nothing read them. Per-database positions and
lag are on the admin-only [`GET /admin/replication/status`](#get-adminreplicationstatus) as `members`.

**Response:**

```json
{
  "replicaSetName": "my-cluster",
  "members": [
    {
      "address": "node1:5433",
      "role": "Primary",
      "isSelf": true,
      "isHidden": false,
      "isReadCandidate": true
    }
  ],
  "readCandidates": ["node1:5433"],
  "primary": "node1:5433"
}
```

**A member this node cannot vouch for is not a read candidate.** A member this node has heard
nothing from since it started is `role: "Unknown"`, and one silent past `ElectionTimeoutMs` (measured on this node's clock) is
`role: "Failed"`; neither is in `readCandidates` and neither is `primary`. A member heard only as a deposed primary (a primary of a term
older than this node's, which says it is alive and nothing of its role) is `"Unknown"` too. A member never heard from used to read
`"Standalone"` and be a read candidate, and a member silent for an hour stayed one, so a client could route reads to a node nobody could
reach. A hidden or backup member (its heartbeat's role) is never a read candidate. `primary` is the member heard as the primary of this
node's term, never a deposed one, and `null` when this node knows no live primary of its term.

---
