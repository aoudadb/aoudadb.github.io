---
title: "Upgrading and the data-directory format"
nav_order: 2.8
parent: "Guides"
---

# Upgrading and the data-directory format

Aouda is 0.x and keeps **no backward compatibility** between releases. That ends at 1.0.0: from then on an upgrade within 1.x is in
place, by the [1.x compatibility policy](../clients/compatibility.md#the-1x-compatibility-policy) (**Freeze-1, next train**); this page
describes the 0.x releases and the crossing to 1.0. A data directory carries one **catalog format version**; a build that
reads another version refuses the **whole directory** at start, older and newer alike, and there is no migration. This page lists every format
bump and the exact line a build prints when it meets the previous one, so a deploy script or an operator can recognise it. Source: the Aouda
repository's `docs/dev/Upgrade-Notes.md`.

To keep the data across a bump: **`aouda dump` it from the server that wrote it, start the new build on a new, empty data directory, and `aouda load` the dump** ([Dump and load](dump-load.md)). A dump is not a backup: take [backups](backup.md) too.

Status: the refusal code described here is shipped in **0.12.0**. The format version is **17** in 0.11.0 and 0.12.0, so a 0.11.0
directory starts on 0.12.0 unchanged. Server **0.13.0** writes format **18** and refuses a 17 directory. Server **0.14.0** and **0.15.0** do not bump the format (it stays **18**): a 0.13.x data directory starts on 0.14.0 and on 0.15.0. Server **0.16.0** writes format **19**. Server **0.17.0** writes format **21** (format 20 was never shipped alone): see [Upgrading from 0.16 to 0.17](#upgrading-from-016-to-017). Server **0.18.0** writes format **23** (format 22 is never shipped alone): a 0.17 data directory is refused (`found=21 expected=23`), and the data crosses by the old release's `aouda dump` and the new release's `aouda load` (see [Protocol version](#protocol-version)). Server **0.19.0** writes format **28** (24–27 were development builds only): a 0.18 data directory is refused (`found=23 expected=28`) and crosses the same way; a 0.18 dump with a materialized or named query in the old form is refused `QUERY_FORM_RETIRED` at load. The declaration and the probes changed in 0.14.0; see [Upgrading from 0.13 to 0.14](#upgrading-from-013-to-014-0140). Access from the principals release is [Moving from 0.14](../auth/migrating-from-0-14.md).

## Detecting a refusal: `DATA_DIRECTORY_FORMAT_REFUSED`

When the catalog root declares another format version, the refusal starts with a fixed first line, then the prose:

```text
DATA_DIRECTORY_FORMAT_REFUSED: found=<n> expected=<m> path=<catalog root file>
<path>: catalog root declares format version <n>; this build reads format version <m> only. ...
```

- `found` is the version the directory declares, `expected` the version this build reads, `path` the catalog root that declared it (it runs to
  the end of the line).
- The server also logs the whole message at **critical** level before the start fails, so the code is the first token of that log line, and the
  exception that stops the host starts with the same line.
- From **0.14.0**, `aouda start` exits with status **78** (`EX_CONFIG`), the status of a start refused for its
  configuration ([exit statuses](../deployment/linux.md#when-the-start-is-refused)), and prints the refusal as a finding on standard error
  (`error    DATA_DIRECTORY_FORMAT_REFUSED`, then the line above); the systemd unit does not restart it. Until then there was no distinct
  exit status (the process aborted), so match the code in the output with 0.13.0 and earlier. `aouda doctor` and `aouda status` never
  load the catalog and do not report it.
- A shard or journal that disagrees with its root, a root that is not JSON, and a format-1 flat catalog are different refusals (corruption or a
  very old directory) and carry **no code**.
- A catalog record that carries a member this build does not know — in the catalog root, a table's shard, a catalog journal record or a
  branch's base snapshot — is refused at open, and the message names the member and the record that carries it (for example
  `The JSON property 'X' could not be mapped to any .NET member contained in type '…ColumnEntry'`); the member is never dropped and the
  catalog never written back without it (**Freeze-1, next train**). It carries no code either. A member a later release adds to a catalog
  record is written only when it is set, so a directory that does not use it reads unchanged.
- Builds released before the code existed (0.11.0 and earlier) print the prose only; its first sentence is `<path>: catalog root declares format
  version <n-1>; this build reads format version <n> only.`, with the same version numbers.

For a directory written by 0.9.x or 0.10.0 and opened by 0.11.0 or later, the first line is:

```text
DATA_DIRECTORY_FORMAT_REFUSED: found=16 expected=17 path=<data>/Databases/<db>/catalog/catalog.json
```

## The bumps

The last column is the first line a server that **reads that version and carries the code** prints when it meets the previous version.

| Format | First written by | What changed | First line for the previous version |
|---|---|---|---|
| 6 | 0.3.0 | every other version refused at open, a clean cut | `DATA_DIRECTORY_FORMAT_REFUSED: found=5 expected=6 path=<root file>` |
| 7 | 0.4.0 | auth tables 0.3.0 lacks | `DATA_DIRECTORY_FORMAT_REFUSED: found=6 expected=7 path=<root file>` |
| 8 | development builds only | windowed result's persisted horizon | `found=7 expected=8` |
| 9 | development builds only | `TableEntry.RowIdFloor` | `found=8 expected=9` |
| 10 | 0.5.0 | `TablePolicy.Retention` | `found=9 expected=10` |
| 11 | development builds only | bulk load commit record (journal kind 8) | `found=10 expected=11` |
| 12 | development builds only | per-table `durability` level | `found=11 expected=12` |
| 13 | 0.6.0 and 0.7.x | bulk load commit header names its level; settle record (journal kind 9) | `found=12 expected=13` |
| 14 | 0.8.0 | one encoding for a partition key | `found=13 expected=14` |
| 15 | development builds only | allowance on `_refresh_tokens` and `_authorization_codes` | `found=14 expected=15` |
| 16 | 0.9.x and 0.10.0 | bulk-load commit header carries the beginning principal | `found=15 expected=16` |
| 17 | 0.11.0 (and 0.12.0) | `source` on `_api_keys` and the per-user permission table | `DATA_DIRECTORY_FORMAT_REFUSED: found=16 expected=17 path=<root file>` |
| 18 | 0.13.0 | the per-user permission table is renamed (`_user_partition_grants` is `_user_entitlements`) | `found=17 expected=18` |
| 19 | 0.16.0 | principals: `_users` is `_principals`; roles carry statements; the built-in `anonymous` principal and `admin`, `writer`, `reader` roles | `found=18 expected=19` |
| 20 | 0.17.0 development (never shipped alone; folded into 21) | negative-zero key cut for `Double` / `Float32` | `DATA_DIRECTORY_FORMAT_REFUSED: found=19 expected=20 path=<root file>` |
| 21 | 0.17.0 | Durability-1: pending PITR (`PITR_TARGET` v2), `wal.manifest.json` v1, `catalog.chk` v6 (no longer written or read since), exact-restore and bulk-load markers, `{db}/bulk-wal/`, key-sidecar checksums, new catalog frame ops, restore-incomplete marker | `DATA_DIRECTORY_FORMAT_REFUSED: found=20 expected=21 path=<root file>` (a 0.16.0 directory: `found=19 expected=21`) |
| 22 | 0.18.0 development (never shipped alone; folded into 23) | Durability-1's second round: the WAL archive manifest version 3 (each entry proves a point-in-time window), the WAL segment header version 2 (a DDL change closed by a timed `DdlCommit` frame; edge and vector frames carry their own time), a pending point-in-time restore's progress in the catalog root | `found=21 expected=22` |
| 23 | 0.18.0 | an edge table's two row id spaces recorded apart; a vector delete's frame carries its row id cut; a branch pins each segment it inherits, `inherited.pin` | `DATA_DIRECTORY_FORMAT_REFUSED: found=22 expected=23 path=<root file>` (a 0.17 directory: `found=21 expected=23`) |
| 24 | 0.19.0 development (Query-2) | a `conditional` expression's `when` is an expression of type `Bool`, where format 23 held a filter clause (a derived column's expression, a stored definition) | `DATA_DIRECTORY_FORMAT_REFUSED: found=23 expected=24 path=<root file>` |
| 25 | 0.19.0 development (Replication-Build-1) | every database's WAL root carries its **epoch history** (`wal.manifest.json` version 2); the node's election state, `replication/election.state` | `DATA_DIRECTORY_FORMAT_REFUSED: found=24 expected=25 path=<root file>` |
| 26 | 0.19.0 development | a table's catalog entry says whether it is a **scenario table** (rows validated at commit), and the catalog log has an op for it | `DATA_DIRECTORY_FORMAT_REFUSED: found=25 expected=26 path=<root file>` |
| 27 | 0.19.0 development | every tabular and edge table keeps each row's **identity** in its segments (a storage column no read returns), and a keyless table's delete names its rows by it (WAL tags 82 and 84; 72, 77 and 83 retired) — what lets keyless tables replicate; the election state is version 3 | `DATA_DIRECTORY_FORMAT_REFUSED: found=26 expected=27 path=<root file>` (a directory of the release before: `found=23 expected=27`) |
| 28 | 0.19.0 | a column's catalog entry can carry the [`holds: "principal"`](schema.md#a-column-that-holds-a-principal) marker, and the catalog log has an op for it; every auth database's `_audit_log` has the `actor` column | `DATA_DIRECTORY_FORMAT_REFUSED: found=27 expected=28 path=<root file>` |
| 29 | 0.20.0 development (never shipped alone; folded into 30) | a table policy's residency declarations per tier (`residency.hot`, `residency.keyMap`, `residency.keyCache`, `residency.writeBuffer`, `residency.table`), replacing the per-table hot-byte target | `DATA_DIRECTORY_FORMAT_REFUSED: found=28 expected=29 path=<root file>` |
| 30 | 0.20.0 (and 0.20.1) | a table's catalog entry carries each auto-increment counter's reserved high-water mark, and the catalog log has an op for it, so an id is never handed out twice in a table's life | `DATA_DIRECTORY_FORMAT_REFUSED: found=29 expected=30 path=<root file>` |
| 31 | (**Freeze-1, next train**) | the write-ahead log's 1.0 baseline: WAL segment header version 5 — a transaction's begin, commit and abort records carry only what replay reads (the begin and the abort the transaction id, the commit the id and its time), an epoch's start and a database's drop record carry its term and writer and no longer its time, the names of retired frame types are deleted and their numbers reserved, a frame type this build does not define is refused by every reader that applies the log (never skipped), and a header's reserved bytes must be zero. A log of header 4 is refused (`FILE_FORMAT_REFUSED: kind=wal-segment found=4 expected=5 path=<segment>`), but the directory is refused first. The vector side store is deleted (Freeze-1 `V4`): column types 16 (`Vector`) and 17 (`MdVector`) are refused by number, the WAL's vector frames (78, 79) and the bulk load's segment-commit frame of format 1 (60) are retired (format 2 is type 85, with no embedding-model version), the segment manifest is version 6 (its vector, edge-label, CSC, writer and frozen-tier fields gone; a version-5 footer is refused), and a backup manifest naming file type 11 is refused. A vector is a `Float32[]` column with a `vector` declaration. The database registry (`Server/databases.json`) is version 4 (a database no longer records the deleted `defaultTemperature`) and refuses another version, a member it does not know and a member named twice; the pending-job list (`Server/pending_jobs.json`) is `{"version": 1, "jobs": [...]}` in place of a bare array, and a bare array (0.20.x) or another version is refused `DATA_DIRECTORY_FILE_INVALID` (exit 78) at start, so a 0.20.x `Server/` directory is refused too. A branch's base snapshot records the catalog format (31) as its version, and every persisted JSON file refuses a member it does not know. A column has no encoder preference (Freeze-1 `FZ1d`): the catalog's column entry has no `Encoder` member (a root that names one is refused as an unknown member), the catalog log's `AddColumn` record has no encoder field, and catalog operation 9 (`SetColumnEncoder`) is reserved and refused by number | `DATA_DIRECTORY_FORMAT_REFUSED: found=30 expected=31 path=<root file>` |

In the shortened rows the line is the same as in the first two, with `path=<root file>`. Formats 1 to 5 (0.2.x and earlier) are not listed: a build
with the code refuses a root declaring 2 to 5 under the same line with that `found`, and the format-1 flat catalog and an interrupted format-1
migration marker are refused by name without a code. Formats 8, 9, 11, 12, 15 and 20 were only ever written by development builds.
(pre-1.0): **no alias, no migration, no reader of the old shapes.** One wipe, then edit your schema files, scripts and clients.

**What an old data directory gets.** Format 17 (written by 0.11.0 and 0.12.0) is refused whole, every database in the directory, with the first line

```text
DATA_DIRECTORY_FORMAT_REFUSED: found=17 expected=18 path=<catalog root file>
```

A replica refuses a primary of the other format the same way.

| What | Before | Now | What the old form gets |
|---|---|---|---|
| Body and item fields | `partitionKey`, `accessLevel` | `key`, `level` (`dimension`, `grantedBy`, `validFrom`, `validTo`, `id`, `userId`, `createdAt` unchanged) | the old names are not read: `key` missing is `400 AUTH_GRANT_INVALID` |
| Error codes | `AUTH_PLS_GRANT_NOT_FOUND`, `AUTH_PLS_GRANT_INSUFFICIENT_ACCESS` | `AUTH_ENTITLEMENT_NOT_FOUND`, `AUTH_ENTITLEMENT_INSUFFICIENT_ACCESS` (both `403`) | code that matches the old strings never fires. The `AUTH_PLS_TENANT_*`, `AUTH_PLS_WRITE_SCOPE_VIOLATION`, `AUTH_PLS_UNSUPPORTED_OR_SHAPE` and `AUTH_GRANT_*` codes are unchanged |
| Auth database storage | table `_user_partition_grants`, columns `partition_key`, `access_level` | table `_user_entitlements`, columns `entitlement_key`, `level` | refused by the format check above |
| `Aouda.Client` (.NET) | no typed wrapper | no typed wrapper (the public API names nothing from this list) | none |

Roles live in the auth database, so after the wipe declare them again as before.

## Upgrading from 0.13 to 0.14 (**0.14.0**)

No data-directory format change (the format stays **18**), so no export and no wipe. The breaking items are in what a start accepts, what it answers while it starts, and
the commands and codes around it. Each row says what the old form gets now. Source: the server changelog, section 0.14.0.

**Read this first if you deploy with a health check.** **`GET /health` answers `200` to every caller in every state**, setup mode included. In 0.13.x it answered
`503 SETUP_REQUIRED` to a caller off the server's host while the server was in setup mode, so a deploy script or an orchestrator that waited for `/health` to turn `200`
**now passes at once**, before the start has finished. The probes now mean one thing each:

| Probe | 0.13.x | 0.14.0 | Use it for |
|---|---|---|---|
| `GET /health` | `200`, but `503 SETUP_REQUIRED` off the host in setup mode | `200` to every caller in every state | the process is alive (a liveness probe) |
| `GET /startup` | `503` for as long as setup mode lasted (the Helm chart's startupProbe restarted the pod every five minutes) | `503` while the start sequence runs (databases, auth, declared schema files, roles, grants, keys, replication), `200` once all of it has run, setup mode included | the start has finished |
| `GET /ready` | `503 setup_required` in setup mode, else the component checks | unchanged meaning; new reasons `schema_applying` (with `progress: { "done": 4, "total": 11 }`), `not_initialized`, `server_starting`, `root_user_unusable` | the server can serve application traffic |

**Change a deploy gate that waited on `/health` to wait on `/ready`** (and a Docker `HEALTHCHECK` or a compose `depends_on: condition: service_healthy` already does: the image's
healthcheck is `/ready`). Full table: [HTTP API: the probes](../reference/http-api.md#the-probes-one-meaning-each), [Docker](../deployment/docker.md#health-checks).

| Area | 0.13.x | 0.14.0 | What the old form gets |
|---|---|---|---|
| Overlay file name | `aouda.schema.<env>.json` for every file in one directory | `<file without .json>.<env>.json` beside the file: `aouda.schema.json` + `prod` reads `aouda.schema.prod.json`; `rates.aouda.schema.json` + `prod` reads `rates.aouda.schema.prod.json` | the old name is not read: with several schema files in one directory each now needs its own overlay. An overlay that exists but cannot be read, or is empty, fails the start naming the file (it was skipped) |
| Strict members | an unknown member in a schema file, an overlay or a `schema/apply` / `schema/diff` body was dropped; names were read without case | refused with `400 SCHEMA_UNKNOWN_MEMBER`, every one named with its JSON pointer and the member meant; member names are case-sensitive; an `aouda plan` reports it as an error and the start fails | a file that "worked" because a slip was dropped now fails. Also refused in 0.14.0: a table's `description` (**accepted again from the 0.15.0**: documentation in the file only, see below), and on a materialized query **four** members, `authMode`, `permissionDimension`, `permissionColumn` and `rlsResolverName` (never read: a materialized query's result is always filtered by its **source table's** partition-level and row-level security, ADR 0040 D-9; the 0.14.0 changelog names the first three, `rlsResolverName` is refused too). **Delete the four members; to secure a result, set security on the source table.** From the 0.15.0 the refusal's message says this |
| Overlay content | any member was accepted and most were dropped | only `$schema`, `extends`, `settings.durability` and an existing table's `policy` and `durability` | `SCHEMA_OVERLAY_MEMBER_NOT_ALLOWED` (reported by a plan and a start as `SCHEMA_OVERLAY_INVALID`): move the member to the base file |
| `clusterColumns` | an entry naming no column was dropped | refused: `Cluster column 'nope' in table 'orders' is not a column of the table.` | the schema file or the apply is refused |
| Schema apply | a document-level error applied the valid tables and reported the bad one as a failed entry | `POST …/schema/apply` and `…/schema/diff` run the document-level checks first: one error is `400` and **nothing is applied** | a client that read a partial apply must read the `400` |
| Table names | `POST …/tables`, rename, graph and vector creates, the catalog API and the schema apply accepted any name | no `/ \ : * ? " < > \|`, no leading or trailing period or space, not empty, `.` or `..`, no `__mqbuild_` prefix: `400 INVALID_REQUEST` naming the rule; `DELETE` / `PATCH` of a `__mqbuild_*` name is `404 TABLE_NOT_FOUND` | **a schema file that declares such a table now fails `aouda plan` and the start.** The remedy is a clean cut: read the rows out, give the table a legal name in the file, start once with `SchemaAllowDestructive: true` (or on a fresh data directory), then load the rows into the new table |
| Finding codes | one coded line: `CONFIGURED_KEYS_INVALID`, `DECLARED_DATABASES_REFUSED`, `DECLARED_SCHEMA_REFUSED`, `DECLARED_ROLES_REFUSED` | those four are **gone**; a start prints every finding with its per-problem code (`SCHEMA_INVALID`, `ROLE_BUILTIN_NAME`, ...) on standard error, one `error    <CODE>  <setting or file>` line each. `CONFIGURATION_INVALID`, `DEV_ADMIN_REFUSED`, `SERVER_HAS_NO_OPERATOR` and `DATA_DIRECTORY_FORMAT_REFUSED` stay. `ROLE_SYSTEM_NAME` is not a code: the built-in roles are `ROLE_BUILTIN_NAME` | a script that matched a removed code matches nothing: see [Declaration finding codes](../reference/plan-codes.md) |
| `aouda keys check`, `aouda schema check` | the offline checks | **deleted**: unknown subcommands, exit `64`, no alias | use `aouda plan` ([the table](plan.md#replacing-aouda-keys-check-and-aouda-schema-check)); a schema that is not declared is checked with `aouda schema diff`. Their exit `2` ("could not check") is gone |
| Exit status of a refused start | an unhandled exception: stack trace, SIGABRT, exit `134` | exit **78** (`EX_CONFIG`) and the findings on standard error; a start that only could not read a file (a volume not yet mounted) exits `1` | a supervisor that treated `134` as "refused" must treat `78` so. Docker's `restart:` policies cannot exempt a status: a refused container still restarts, and `docker compose logs` names the setting |
| Exit status of `aouda service` | `78` for a service-manager failure | **71** (`78` now means a configuration refusal) | a script that branches on the service commands' `78` must read `71`. The unit `aouda service install` writes gains `RestartPreventExitStatus=78`: re-run the install on an existing host |
| Setup mode | a declared server key was inert until a human created an admin | a declared server key (`Aouda:Auth:Bootstrap:ServerKey`, `ServerKeyFile`, the credential `aouda-server-key`, or a `server_admin` identity) **ends setup mode**: `_serverauth` is created with no user and the key operates the server. Setup mode exists only for a data directory never set up that declares nothing | a deploy that created an admin to get past setup mode needs no admin now. A data directory that has been set up **never re-enters setup mode**: with no user, no active server key and nothing declared the start is refused, `SERVER_HAS_NO_OPERATOR` (exit 78) |
| `Aouda:Auth:RequireFirstAdmin` | failed the start of a server with no admin | **removed**; `AOUDA_AUTH__REQUIREFIRSTADMIN` is ignored | nothing: delete it from your compose file. `docker-compose.yml` passes `AOUDA_SERVER_KEY` through and no longer defaults the root email |
| The start window | the port opened only after every start step, so callers met a closed port (71 s on an 11-file declaration) | the port opens first; the health endpoints answer and **every other request, loopback included, is `503 SERVER_STARTING` with `Retry-After: 5`** until the start has finished | a client that treated a refused connection as "not up yet" now sees `503`: retry on it and honour `Retry-After` |
| `aouda create-admin` | wrote to the data directory of a running server, which stayed in setup mode until a restart | refuses a data directory a running server holds (exit `1`, naming the remedy): call `POST /api/auth/setup` from the server's host, or stop the server first | a script that ran `create-admin` against a live container: stop the container, or use the setup route ([Docker](../deployment/docker.md#the-first-admin)) |
| `POST /api/admin/reload` with a body | `400 INVALID_REQUEST` | without `dryRun=true`: `400 RELOAD_CANDIDATE_NOT_APPLIED` (a posted declaration is only ever planned); a `dryRun` other than `true` / `false` is `400 INVALID_REQUEST` | a client that matched the old code |
| Realtime sessions | an open WebSocket or long-poll session was never re-checked for an API key | ends when the key is revoked, expires or is retracted (`AUTH_CREDENTIAL_REVOKED`, or `AUTH_CREDENTIAL_EXPIRED` when it expires) | a service that kept a stream open on a revoked key must reconnect with a live one |

**After 0.14.0: on `main`, not yet released** (**0.15.0**). Nothing here is breaking.

- **A table's `description` is accepted** in a schema file (documentation in the file only; not stored, not diffed, not exported; a change is never drift and needs no migration). An overlay file still refuses it. A column's `description` is unchanged.
- **A table carries no security members**, and neither does a materialized query. Access is statements on a principal or a role ([Access](../auth/index.md), **BL-1464, 0.16.0**).
- **The declaration file is `aouda.json`, named by `Aouda:Declaration`.** There is no default path, no `AOUDA_CONFIG_FILE` and no `--config`. `Aouda:Databases` is refused (`SETTING_REMOVED`). [Declare a server in one file](declaration.md).
- **Helm:** `declaration.file` (not `declaration.config`), `declaration.restartOnChange`, `extraEnv`, `extraEnvFrom`, `extraVolumes`, `extraVolumeMounts` ([Kubernetes and Helm](../deployment/kubernetes.md#declare-the-databases-bl-1463-0160)).
- **.NET client:** `WaitUntilReadyAsync`, `GetReadinessAsync`, the package `Aouda.Client.Extensions.DependencyInjection` with `AddAouda`, and `AoudaClientOptions.ApiKey` now trims surrounding white space (in 0.14.0 and earlier a key read from a file with a trailing newline made every request throw `FormatException`). A server that is still starting, `503 SERVER_STARTING`, no longer opens the circuit breaker or trips `AuthFailurePolicy.FailFast`: [.NET client](../clients/dotnet.md#waiting-for-the-server-to-start).

**In-process hosts only** (tests, an embedding): `ConfiguredKeyStore` is no longer a DI service; resolve `ConfiguredKeyStoreHolder` and read `Current`. Nothing changes for an HTTP or SDK client.

**New and not breaking:** `aouda plan` ([Plan a declaration](plan.md)) and `aouda reload`, which re-reads `aouda.json` (databases, schema files, roles, principals and credentials) of a running server without a restart; the `Expression` column type ([Formulas](formulas.md)). The complete list is the [changelog](../CHANGELOG.md).

**A checklist for a compose deployment:** (1) wait on `/ready`, not `/health`; (2) rename each schema overlay to `<file>.<env>.json`; (3) run `aouda plan` on every schema file and fix every
`SCHEMA_UNKNOWN_MEMBER`, table-name and `description` finding; (4) retry on `503 SERVER_STARTING`; (5) replace `aouda keys check` / `aouda schema check` with `aouda plan`; (6) drop `AOUDA_AUTH__REQUIREFIRSTADMIN`;
(7) match exit status `78`, not `134`, for a refused start.

## Upgrading from 0.16 to 0.17

This release changes the formats the single-node durability work depends on. **There is no migration and no reader of the old files**; each old file is
refused with a line that names it, and the procedure is the dump.

| What | Before | Now | What the old file gets |
|---|---|---|---|
| Data-directory format | 19 | **21** | `DATA_DIRECTORY_FORMAT_REFUSED: found=19 expected=21 path=<catalog root file>`; `aouda start` exits 78 |
| Backup manifest | 3 | **4** (the redo-start position, the durability level, the branches) | a version-3 backup is listed (`pitrEligible: false`, `complete: false`) and refused at restore, before anything is written: a set taken before this release has no set record, so the refusal is `409 BACKUP_SET_INCOMPLETE` (a version-3 manifest under a set record would be `BACKUP_MANIFEST_REFUSED: found=3 expected=4 backup=<id> path=<manifest>`). Restore it with the build that took it, or take a new backup after the upgrade |
| Server backup set | none | a set record written last | a set taken before has no record: listed `complete: false`, restore is `409 BACKUP_SET_INCOMPLETE`. Take a new backup |
| WAL archive manifest | 1 | **2** (each entry names its WAL root) | `FILE_FORMAT_REFUSED: kind=wal-archive-manifest found=1 expected=2 path=<destination>:<key>`. Point the server at a **new destination** and take a new backup. A backup or WAL archived by an older build cannot be restored to a point in time by this one; while the archive refuses, the archive worker logs it on every pass and the local WAL is kept (nothing is lost, the disk grows) |
| `wal.manifest.json`, a pending restore and every other versioned file (a replica image's `catalog.chk` is no longer written or read) | read tolerantly | refused when damaged or of another version | `FILE_FORMAT_REFUSED: kind=<kind> found=<n or the reason> expected=<m> path=<file>` or `WAL_MANIFEST_REFUSED`, `PITR_TARGET_REFUSED`; a start over such a directory exits 78 |
| `aouda backup`, `aouda dump`, `aouda load` | none | new commands | — |

**The procedure** — the data directory is refused whole, so the data crosses by dump:

1. On the old server, with its writers stopped: `aouda dump --server <old> --key-env AOUDA_KEY --out <dir>` (run the `aouda` of the new build).
2. Keep the old data directory until step 4 has passed.
3. Start the new build on a new, empty data directory (with the dump's declaration when a dumped database is linked to an auth database).
4. `aouda load --server <new> --key-env AOUDA_KEY --in <dir>`; every table is verified by row count and digest.
5. Take a new backup with the new build, and point it at a new archive destination if the old one refused (above).

Details, options and what a dump does not carry: [Dump and load](dump-load.md). Other single-node durability changes in this release — what each level
loses, level changes, backups that need no quiesce, retention, restore to a new host — are in [Write durability](write-durability.md),
[Backup and restore](backup.md) and [Restore to a new host](restore-to-a-new-host.md).

### Other refusals

| Line | Meaning |
|---|---|
| `DATA_DIRECTORY_FORMAT_REFUSED: found=<n> expected=<m> path=<file>` | the first line of every refused start: the catalog root, or a file of the directory, is of another format or damaged; exit 78 |
| `FILE_FORMAT_REFUSED: kind=<kind> found=<n or the reason> expected=<m> path=<file>` | a versioned file is damaged or of another version; the file is named. At a start it is the **second** line, under `DATA_DIRECTORY_FORMAT_REFUSED` naming the same file; exit 78. A **damaged** WAL segment (`kind=wal-segment` with `found=checksum mismatch`, `length mismatch`, `truncated` or `missing`) is that database's, not the data directory's: the database stays quarantined and the server starts. A table that opens on its first use and meets such a file refuses the request that reached it: `503 FILE_FORMAT_REFUSED`, the file named, no `Retry-After` (before, `500 INTERNAL_ERROR`) |
| `FILE_FORMAT_REFUSED: kind=hot-segment found=row-group:<g>@<first row>+<rows> expected=row-groups:8192 path=<file>` | (**Freeze-1, next train**) a hot segment's file (`<id>.hot`) whose footer records its row groups at other rows than this build reads: a hot segment's row groups are 8,192 rows each, the last the rest, and the footer's statistics are read against those rows. `found` names the first other cut (row group `<g>` starting at row `<first row>`, `<rows>` rows), or `found=row-groups:<n>` when the footer records fewer row groups than the segment's rows make. A later build that cuts row groups another way wrote the file. A segment with a cold copy is rebuilt from it (the server log says so) and nothing is refused; one without is refused like any other file of another version: open the data directory with the build that wrote it |
| `COLD_SEGMENT_UNREADABLE: table=<id> segment=<id> file=<path> …` | not a start: a **read** of a cold segment whose column file is missing or short is refused (HTTP 500 `INTERNAL_ERROR`; this line is in the server log) instead of answered with nulls; restore the database from a backup |

## Upgrading from 0.17 to 0.18 and 0.19

What an old client now gets from a server of 0.18.0 or 0.19.0. Upgrade the clients with the server; there is no alias and no window.

| What | Before | Now | What an old reader gets |
|---|---|---|---|
| A write larger than the server's memory room | `503 MEMORY_BUDGET_EXCEEDED` + `Retry-After`, after a 10 s wait, every time; a JSON bulk-load `:append` body no server could decode: `413 INVALID_REQUEST` | `400 STATEMENT_TOO_LARGE` at once, no `Retry-After`; `details` is the remedy (send fewer rows in one request) | An old client stops re-sending it: both SDKs already end on a `400`. The TypeScript client of this train throws it as `AoudaValidationError` (an older one: a plain `AoudaApiError`); the C# client as `AoudaRequestException` |
| A row body under memory pressure | parsed whole, then refused or applied | `503 MEMORY_BUDGET_EXCEEDED` + `Retry-After` **before** it is parsed when the memory is not there now; a body of at most 64 KiB is asked for nothing | the same code it re-sends today, sooner |
| A materialized query's lag | `currentLag`, a .NET `TimeSpan` string | `currentLagMs`, a whole number of milliseconds, always sent; non-null exactly when `isStale` is `true` | No `currentLag`: `undefined` in TypeScript, `null` in C#, which those versions take for *not behind*. A new client on an old server reads no `currentLagMs`: not supported |
| `GET /admin/replication/topology` members | `perDatabaseStatus: {}` and `subscriptions: null` on every member | neither field | `undefined` where it was `{}`. Read `members` of `GET /admin/replication/status`, which needs `manage` on the server |
| `lagBytes` in the status's `members` | an integer; `0` when not known | an integer or `null`; `null` when not known | a reader that adds it up meets a `null` |
| The server's own lags in `GET /admin/replication/status` | `lagBytes`, `perDatabaseLag[db].primaryPosition` and `perDatabaseLag[db].lagBytes` `0` when the server knew no position of its term's primary | `null` then (a lag is read only against the record of the node's current term) | a reader that took `0` for "caught up" now meets a `null`: unknown, never "no lag" |
| The cluster routes | `POST /admin/cluster/join`, `DELETE /admin/cluster/leave`, `POST /admin/cluster/drain/{nodeAddress}`, `PATCH /admin/cluster/config`; `--join` and `--role` at start | gone: `404` (and `405` for the patch); `--join` / `--role` refused at start, `SETTING_REMOVED` — membership is static, `Aouda:ReplicaSet` identical on every member | `@aouda/client`'s `admin.cluster.join`, `leave`, `drain` and `patchConfig` are gone with them; an old client calling them gets the `404` / `405` |
| `POST /admin/cluster/promote` and `POST /admin/cluster/failover` | `200 { message }` whatever happened (a promote could change nothing) | `200 { term, databases, message }` / `200 { term, message }` once the outcome is known, or `409 PROMOTE_REFUSED` / `STEP_DOWN_REFUSED` with `details.reason` when nothing changed | an old client reads the `200`s as before; it sees a refusal as a plain `409` (`@aouda/client` of this train throws `AoudaClusterRefusedError`) |
| A replica set of mixed builds | — | the election speaks protocol 2 and the stream protocol 9 in 0.19.0, 10 from the next train (**MqConverge, next train**: a primary sends an imaged replica the closing record of a bulk load its store has released, without the load's files, which a 0.19.0 replica cannot take) | a member of the release before is refused at its first message on both ports (`ELECTION_PROTOCOL_REFUSED found=bad length`, `STREAM_PROTOCOL_REFUSED`; a 0.19.0 member on the stream: `STREAM_PROTOCOL_REFUSED found=9 expected=10`): stop every member, upgrade them all, start them; there is no rolling upgrade |
| A request body's member the route does not take | dropped without a word (a misspelt `where` read every row; `"limt"` on a `DELETE` deleted every match) | `400 REQUEST_MEMBER_UNKNOWN`, naming the member and its JSON path; nothing is read or written | An old client that sends a stray member — a misspelling, a field of another version, a response field echoed back — is refused. `@aouda/client`'s `MaterializedQueryDefinition` lost `storage` and `updateMode`, which the server never read |
| A member given twice in one object of a request body | the last copy won (two `and` lists kept the second) | `400 REQUEST_MEMBER_DUPLICATE`, naming it | refused; give each member once |
| A body that does not bind | the framework's validation body (`errors`, `traceId`, no `code`) outside the auth routes | `400 INVALID_REQUEST` with the path, in the route's own envelope | a reader of `errors` finds `error` and `code` instead |
| A realtime client message with a member it does not take, or one given twice | dropped (`filtre` subscribed to every row) | an `error` frame (or `auth_error`, or a long-poll `400`) `REQUEST_MEMBER_UNKNOWN` / `REQUEST_MEMBER_DUPLICATE` with the message's `id`; the retired second credential member of `auth` / `re_auth` is one | the subscribe or the stream is refused by name |
| A WAL archive destination an earlier build archived to | one archive manifest for every WAL root (format 2 in 0.17.1) | one record per WAL root (`wal-archive/<walRootId>.json`, format 5: each entry also records the bulk loads it shipped without their files, **MqConverge, next train**) | every reader refuses the destination: `FILE_FORMAT_REFUSED: kind=wal-archive-manifest found=2 expected=5 path=<destination>:<key>` — the archive worker archives nothing (the local WAL is kept, the disk grows), a point-in-time restore from it is refused. Point the server at a **new** archive destination or key prefix and take a new backup there |
| A backup taken by 0.17 | backup manifest version 4: no materialized query, named query or named mutation in it, so a restore onto a new host had none of them | version **5**: the three definition stores at the backup's cut, which a restore writes back | listed (`pitrEligible: false`), refused at restore before anything is written: `BACKUP_MANIFEST_REFUSED: found=4 expected=5 backup=<id> path=<manifest>`. Restore it with the 0.17 build, or take a new backup after the upgrade; the first incremental backup after it is taken full |
| A backup taken by 0.18 | backup manifest version 5: a `fencingToken` and a `durabilityLevel` | version **6**: the database's `term`, its WAL history with each epoch's writer (`walHistory`) and its logical `options` | listed, refused at restore before anything is written: `BACKUP_MANIFEST_REFUSED: found=5 expected=6 backup=<id> path=<manifest>`. Restore it with the 0.18 build, or take a new backup after the upgrade |
| The protocol version | `X-Aouda-Protocol-Version: 2`, accepting `1`–`2`, and nothing moved it on a wire change; the socket named none (its `auth_ok` said a separate `1`) | one number, `3`, on HTTP, long poll and in `auth` (`protocol_version`) and `auth_ok.protocol.version`; another value, or one named badly (empty, repeated, `+3`, `03`, `3.0`), is `400 PROTOCOL_VERSION_UNSUPPORTED` (on the socket `auth_error`), with a remedy and no `Retry-After`; no header is served | **An old client is refused on every data call**: `Aouda.Client` ≤ 0.17.1 sends `2`, `@aouda/client` ≤ 0.17.0 and Studio ≤ 0.16.0 send `1`. Upgrade the server, both SDKs and Studio's `@aouda/client` pin together. A new SDK on an old server gets `400 UNSUPPORTED_VERSION` on HTTP and ends its socket (the old `auth_ok` says `1`). `curl` and probes, which name none, are unaffected; the `aouda` CLI of this train names `3`, so against an older server its commands print the refusal and exit `1` — see [Protocol version](#protocol-version) |
| A known realtime message type that does not read | `UNKNOWN_MESSAGE_TYPE`, no `id` | `INVALID_MESSAGE`, with the `id` | a client keyed on the old code sees the new one |
| `GET /api/admin/metrics` | nested subsystem objects (`query`, `storage`, `wal`, …), `uptimeSeconds`, numbers that were constants or another database's (BL-1841) | the [admin metrics contract](../reference/http-api.md#admin-metrics): `server` and `metrics`, an object keyed by `aouda.<subsystem>.<name>_<unit>`, each `{ type, unit, points }`; an unknown value has no point | every old member is absent: `undefined` in TypeScript (`@aouda/client` ≤ 0.17 typed the old shape; this train's `snapshot()` types the new one), and Studio ≤ 0.16 shows empty tabs. A monitor that alerted on `lastBackupHoursAgo`, a p99, `activeConnections` or `replicationLagMs` was alerting on a constant: read `aouda.backup.last_success_age_ms`, the `aouda.http.request_duration_ms` buckets, `aouda.realtime.connections_count` and `aouda.replication.lag_bytes` |
| `GET /api/admin/metrics/summary`, `GET /api/admin/metrics/{subsystem}`, `GET /api/server/metrics`, `GET /api/server/databases/{db}/metrics` | the same numbers four more ways | gone | `404`; `@aouda/client`'s `summary()`, `subsystem()`, `admin.server.metrics()` and `admin.server.databaseMetrics()` are gone with them |
| `GET /api/admin/metrics/history` | 1 h of 1 s samples; a range out of bounds clamped without a word | 24 h of 10 s samples, `series` by metric name; `interval` 10–3600, `minutes` 1–1440, else `400 INVALID_REQUEST` naming the parameter | `interval=5` (or any below 10) is refused |

The wire rows above change no data-directory, WAL or backup format (the server's settings gain one key, `server.backup.lastRun`: the
last backup's outcome). A replica set's members run one build: there is no joining across versions (
`--join` is refused, membership is static), so upgrade every member together.

## Table names and the `Idempotency-Key` header at the 1.0 baseline (**Freeze-1, next train**)

- **A table name starting with `__` (two underscores) is the engine's.** No create or rename accepts one (`400 INVALID_REQUEST`, *Table
  name cannot start with '__': the prefix is reserved for the engine's own tables.*), and every other use answers it as a table that does
  not exist (`404 TABLE_NOT_FOUND`; [the engine's own tables](../reference/http-api.md#engine-tables)). Until now only `__mqbuild_` was
  reserved. A data directory of 0.20.x is refused by format 31 anyway and crosses by dump and load, so a table named `__…` in a dump is
  refused by the load's create: rename it (`PATCH …/tables/{name}` on the old server) before you dump. A schema file that declares one fails
  `aouda plan` and the start.
- **An `Idempotency-Key` request header is refused** on every route (`400 IDEMPOTENCY_KEY_HEADER_UNSUPPORTED`); before, it was ignored.
  A client or proxy that adds it to every request must stop. A bulk load's key stays the `:begin` body's `idempotencyKey`.

## A resume is answered by name (**Freeze-1, next train**)

A realtime `subscribe` that carries a resume point (`resume_from` with `resume_stream`) is answered first by a
[`resume_outcome`](../reference/http-api.md#resume_outcome) message: `resumed`, or `snapshot` with its reason, then what it announced. The
names durable subscriptions will take in a later 1.x release (`slot`, `drop_slot`, `ack`) are refused `DURABLE_SUBSCRIPTION_RESERVED`.

| What | Gets |
|---|---|
| A client of protocol 5 (0.20.x) | refused at `auth` by the protocol number (the phase's one bump to 6) |
| A `subscribe` with `resume_from` and no `resume_stream` (or the other way round, an empty `resume_stream`, a negative `resume_from`, or one above the stream's current sequence) | `INVALID_REQUEST` at the member's `path`, nothing registered; it was a fresh snapshot (or, for `resume_stream` alone, ignored). Both SDKs send the pair or nothing |
| A client that does not read `resume_outcome` | nothing changes: an unknown server message type is discarded, as the protocol documents |



The two replication ports move once, to the numbers 1.0 freezes: the stream protocol to **11** and the election protocol to **3**. Each
now names a version **range** — on the stream, for the stream protocol, the WAL segment header and the data-directory format; on the
election port, for the election protocol — and a pair of members answers with the highest version both speak, or refuses naming both
ranges ([Replication](replication.md#one-build-on-every-member)). In this release every range holds one value, so the upgrade is as
before: stop every member, upgrade them all, start them.

| What | Gets |
|---|---|
| A 0.20.x member's stream `Hello` (protocol 10) at a primary of this release | `STREAM_PROTOCOL_REFUSED found=10 expected=11-11`; the old member logs it and stops streaming until it restarts |
| This release's `Hello` (protocol 11) at a 0.20.x primary | that primary's own `STREAM_PROTOCOL_REFUSED found=11 expected=10`; this member stops streaming until it restarts |
| A 0.20.x member's election message (protocol 2) | `ELECTION_PROTOCOL_REFUSED found=2 expected=3-3` here, and `found=3 expected=2` on the 0.20.x member: no vote or heartbeat crosses |
| A 0.20.x data directory or WAL | refused at open by format 31 ([the bumps](#the-bumps)) |
| HTTP clients, both SDKs, Studio | nothing changes |

What is new is that from this release on a **later** release can be rolled through a set one member at a time: from 1.0.0 the
[compatibility policy](../clients/compatibility.md#replica-sets-one-member-at-a-time) promises it from one minor to the next, and each
release's notes say in which order.

## From 0.20 or 0.19 to this release: dump and load (**Freeze-1, next train**)

A 0.20.x or 0.19.x data directory is refused at open (format 31), so the data crosses by dump and load, with **two CLIs**:

1. On the old server, with its writers stopped, **the old release's own `aouda`**: `aouda dump --server <old> --key-env AOUDA_KEY --out
   <dir>`. This release's `aouda` cannot read it: it names protocol 6, and the old server refuses it (`400 PROTOCOL_VERSION_UNSUPPORTED`).
2. Keep the old data directory until the load has passed.
3. Start this release on a new, empty data directory.
4. **This release's `aouda`**: `aouda load --server <new> --key-env AOUDA_KEY --in <dir>`. It reads the dump of 0.20.x (`dump.json`
   version 2) and of 0.19.x (version 1) as well as its own: a side-store `Vector` column becomes a `Float32[]` column with its vectors in
   their rows (or the load is refused `LOAD_VECTORS_NOT_CONVERTED`, nothing written, when a vector has no single row), and a 0.19.x
   dump's auto-increment marks are its highest ids ([which dumps a load reads](dump-load.md#which-dumps-a-load-reads)).

The dump's declaration declares a side-store `Vector` column as the old release did, which this release refuses: before you start a server
with it or adopt it, declare each such column as the `LOAD_VECTORS_CONVERTED` notes of step 4 say (`load` plans a copy so declared).

**0.19.x to 0.20.x had no such way**, whatever 0.20.0's notes said: 0.20.x's `aouda load` refuses a 0.19.x dump (`DUMP_VERSION_REFUSED:
found=1 expected=2`), and 0.20.x's `aouda dump` cannot read a 0.19.x server. A 0.19.x server's data goes straight to this release.

## Protocol version

From 0.18.0 the protocol version is one number (`3` in 0.18.0, `4` from 0.19.0; **BL-1830**), and **an SDK and a server of different numbers do not
talk**: there is no window. A server refuses a request that names another version (`400 PROTOCOL_VERSION_UNSUPPORTED`, or the realtime
`auth_error` of that code) and both SDKs end for good on it — `AoudaProtocolVersionException` in C#, `AoudaProtocolVersionError` in
TypeScript: no retry, no reconnect, no fallback. So an upgrade moves together:

1. the server;
2. `Aouda.Client` and `@aouda/client`, the releases published with it;
3. Studio, whose `@aouda/client` pin moves with them (a hosted Studio that still pins an older client cannot use the new server).

What an old client gets from the new server: `400 PROTOCOL_VERSION_UNSUPPORTED` on every HTTP call, with the server's version in the
message and the response header; its socket opens only when it names no version in `auth` (no SDK before this train does), and its
data calls are refused anyway. What a new client gets from an old server: `400 UNSUPPORTED_VERSION` ("Supported versions: 1-2") on
HTTP, and its socket is ended by the client because the old `auth_ok` names `1`. A caller that names no version — `curl`, a probe, a
replica join — is served by both. The `aouda` CLI and the installer name their release's version (`3` in 0.18.0, `4` in 0.19.0, `5` from the next train): run the CLI of
the server's release, since against another a command prints the server's refusal and exits `1`. Across this train's format bump that means **two CLIs**: the old release's `aouda dump` against the old server, and this
release's `aouda load` against the new one ([Dump and load](dump-load.md)); this release's `aouda dump` against a 0.17 server is refused
(`UNSUPPORTED_VERSION`, exit `1`). The protocol moves by one for every release whose wire contract changed since the last;
[compatibility](../clients/compatibility.md#the-protocol-version-one-rule) has the table of releases.

## What every release's notes carry

Each changelog entry that bumps the format quotes the line a server prints when it meets the previous version, with the real numbers, says what
an old directory now gets, and says the data must be dumped from the server that wrote it (`aouda dump`) and loaded into the new one (`aouda load`). If a release's notes do not quote the line, the
format did not change.

## See also

- [Storage and persistence](storage.md), [Backup and restore](backup.md) and [Dump and load](dump-load.md).
- [Declared databases](declared-databases.md): after a wipe, a plain start recreates the declared set, empty of data.
