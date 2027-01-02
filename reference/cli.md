---
title: "CLI"
nav_order: 3
parent: "Reference"
---

# CLI (**BL-1464, 0.16.0**)

`aouda` is the server and the admin tool. `aouda --help` lists the commands below. An argument `@file` is replaced by the lines of that file. No option takes a secret: a key, a key root or an identity token is a file or an environment variable, never an argument. A refusal names the variable or the path, never the value. Nothing here prints a key root or a hash of a key except `keys new`, which prints the hash you put in the declaration.

## Exit codes (**Freeze-1, next train**)

One table, for every command. A command returns a code of this table and no other; what a command says about each is on its own section.

| Exit | Name | Meaning |
|---|---|---|
| `0` | Ok | Done. The clean answer: nothing to change, allowed, in sync. |
| `1` | Failure | Refused or failed. The output names the code and the reason. There is no code of its own for "not found", "conflict" or "duplicate key". |
| `2` | Differs | The command ran to its end and the answer is the non-clean one: `plan --server` / `--data-dir` (a reload or a start would change something), `reload` (applied), `schema validate` (the database has drifted from the file), `policy explain` (the policy refuses), `load` (done; the declaration is left to adopt). |
| `64` | UsageError | Misuse on every command: an unknown command or option, a missing required argument, two targets. `aouda start` and `aouda plan` refuse a switch they do not read. |
| `65` | DiagnosticsFailed | `doctor`: at least one check reported `fail`. |
| `69` | Unavailable | The server cannot be reached, is not ready, or answered `5xx`. |
| `70` | NotRunning | `status`: the server is not running (a normal answer). |
| `71` | ServiceManagerFailed | `service`: systemd or the Windows service manager refused. |
| `77` | NotPermitted | The server refused the key; `service`: the operation needs elevation. |
| `78` | ConfigurationError | `start` was refused for its configuration, and restarting with the same configuration fails the same way; `backup restore --to`: the directory is not empty or is in use. |

Within 1.x a code keeps its meaning and a minor may add one. No option takes a secret: an option a command does not have is misuse (`64`), and the refusal never repeats its value.

## Machine output, `--json` (**Freeze-1, next train**)

`--json` (or the global `--output json`) prints one JSON object. An object the CLI composes names its version as its **first member**, `format`: `aouda-<command>/1` (`aouda-status/1`, `aouda-schema-diff/1`, `aouda-keys-new-root/1`; a command with two words joins them with `-`). Within 1.x a format gains members and never loses or renames one; the number changes only in a major release. A list is an object holding it (`aouda-doctor/1`: `findings`; `aouda-schema-history/1`: `entries`).

Composed, with a `format`: `plan`, `version`, `status`, `stop`, `doctor`, `init`, `mq refresh`, `keys new`, `keys new-root`, `keys derive`, `policy explain`, `schema diff`, `schema apply`, `schema export`, `schema validate`, `schema history`, `table backfill`, `table bulk-load`, `bulk-load`, `dump`, `load`, and the object `backup restore --to` and a refusal of `backup` print.

Printed **unchanged from the server**, with no `format` (their shape is the [HTTP API](http-api.md)'s and moves with the client protocol): `whoami`, `login`, `reload`, `budget get` / `set`, `databases …`, `cluster …`, and the `backup` verbs that call the server.

A command that fails may print no object at all: most print the reason as text on standard error. Read the exit code first, then the object if there is one.

## `start`

`aouda start` runs the server in the foreground.

| Flag | Meaning |
|---|---|
| `--port` | Listen port. Code default `5000`. |
| `--data-path` | Data directory. The one spelling, here and on every command that opens a data directory (`doctor`, `service install`, `table backfill`, `databases inspect`, `replication clear-member`, `replication adopt-term`); `--data-dir` and `-d` are not options of any of them. The one exception is `plan --data-dir`, the directory a plan is made *against*, because `plan` also reads `--data-path` as the start would. |
| `--declaration` | `aouda.json`. Also `AOUDA_DECLARATION` and `Aouda:Declaration`. |
| `--env` | Overlay `aouda.<env>.json`. Also `AOUDA_ENVIRONMENT`. |
| `--dev-admin` | Development only. Prints one line, `AOUDA-DEV-ADMIN email=… password=… key=…`. |
| `--output json` | The server's log, one JSON object per line (`Logging:Console:FormatterName=aouda-json`): the fields are on the [Linux page](../deployment/linux.md#logs). `--output text` leaves the configured format as it is. |

A start the declaration refuses exits `78`, or `1` when every error is a file that could not be read yet. Its lines are the plan's: each `error` names its code, and the last line names the status. A configuration the server cannot build with — a bind that is not an address, a port out of range, a `Logging:LogLevel` value that is not a level, a list where one value is expected, an OTLP endpoint that is not a URI — is that refusal too, with the code and the setting `aouda plan` reports. A data directory whose `Server/databases.json` or `Server/pending_jobs.json` is not what it is refuses the start `DATA_DIRECTORY_FILE_INVALID` (78): the file is not repaired, moved or skipped.

<!-- start-codes:begin -->
A start that fails ends with one line, the last on standard error, and the exit status of this table:

```
aouda start: <CODE>: <the cause, one line> (exit status <n>)
```

| Code | When | Exit |
|---|---|---|
| `START_STOPPED` | A stop was asked for (SIGTERM, SIGINT, the service manager) before the server was ready. Whatever the stop interrupted is not reported as a failure. | **0** |
| `START_ADDRESS_IN_USE` | The port or the address is taken. | **1** |
| `START_ADDRESS_UNAVAILABLE` | The address is not one of this host's, or the port needs a right the user lacks (a port below 1024). | **1** |
| `START_DATA_DIRECTORY_IN_USE` | Another Aouda process holds the data directory. The line names the directory and the remedy. | **1** |
| `START_DATA_DIRECTORY_UNUSABLE` | The data directory, its `Server/` folder, its lock or a server file cannot be made, opened or read: the path is a file, a permission, a read-only or full volume. | **1** |
| `START_FILE_UNREADABLE` | Another file the start needs cannot be found or read (a Kestrel certificate). | **1** |
| `START_ALREADY_RUNNING` | The CLI's state file names a server that is running. Stop it with `aouda stop`, or give this server its own state directory (`--state-dir`, `AOUDA_STATE_DIR`). | **1** |
| `START_FAILED` | Anything else before the server was ready. The exception is printed above the line when no log has it (a failure while the host is being built). | **1** |
| `STOP_FAILED` | Anything thrown after the server was ready: a shutdown that failed. | **1** |
<!-- start-codes:end -->

No other status is a start failure. A server that receives SIGTERM before its host is up (the first second) ends with the signal's own status (143; 130 for SIGINT). Exit `134` (SIGABRT, an unhandled exception) is a bug to report.

The CLI records the server it started in a state file (`server-state.json` in `--state-dir`, `AOUDA_STATE_DIR`, or the user's data folder) for `aouda stop` and `aouda status`. A file that names a process which has exited, a reused pid or a zombie (exited, not reaped) is not a running server: the start says so and goes on. A state file that cannot be written is a warning; the server starts, and `aouda stop` will not find it by itself.

## `plan`

`aouda plan` reads what `start` would read and reports every problem. It writes nothing.

| Exit | Meaning |
|---|---|
| `0` | Start would not refuse. |
| `1` | Start would refuse. |
| `2` | With `--server` or `--data-dir`: a reload or a start would change something. |
| `64` | Misuse. |
| `69` | The server could not be planned against, or the data directory is unreadable, held by another process, or needs a start to recover it. |
| `77` | With `--server`: the key was refused. |

| Flag | Meaning |
|---|---|
| `--skip-secrets` | Do not read secret files or variables. |
| `--server URL` | Also ask that server (`POST /api/admin/reload?dryRun=true`). Needs `--key-file` or `--key-env`: the operator's key. |
| `--data-dir PATH` | Plan against a stopped data directory. Probes the lock and creates nothing. Rows and runtime principals need `--server`. |
| `--json` | Machine-readable output. |

`--key` is not a flag. The key is never printed.

## `reload`

`aouda reload` asks a running server to re-read its declaration and converge it. Exit `0` nothing to change, `2` applied, `1` refused or partial. The key is `--key-file` or `--key-env`.

A reload that stops part-way ends with the step, the cause's code and message, and what to do (**Freeze-1, next train**; it said "run aouda reload again" every time, and the reason was in the server's log only):

```text
partial: stopped at schema (app): SCHEMA_CHANGE_REFUSED  Column 'state' not found in 'orders' …
         the steps before it are applied; reloading again cannot help: fix what it names, then run aouda reload.
```

It says `run aouda reload again.` only when the server's `failedStep.retry` is `true` (a capacity refusal, a conflict, the deadline), and
`read the server log first` for `INTERNAL_ERROR`. `--json` prints the server's answer, whose `failedStep` carries `code`, `message` and
`retry` ([the reload endpoint](http-api.md#post-apiadminreload)).

## `keys`

Offline. Nothing is stored or sent.

### `keys new`

Prints a stored key once and the declaration line `{ "id", "sha256" }`.

| Flag | Meaning |
|---|---|
| `--key-file PATH` | Write the key to a new file, mode `0600`, never overwritten, and not to a stream. |
| `--json` | `{ "key", "id", "sha256", "declaration" }` when the key is printed. |

Exit `0`, `1` (the file cannot be created), `64`.

### `keys new-root`

32 random bytes, base64url, 43 characters. Declare it as `keyRoot: { "env": "NAME" }` or `{ "file": "PATH" }`, never by value.

| Flag | Meaning |
|---|---|
| `--root-file PATH` | Write the root to a new `0600` file instead of printing it. |
| `--json` | Machine-readable output. |

Exit `0`, `1`, `64`. The root is not a key and is not a hash.

### `keys derive <authDatabase>/<name>`

The derived key of a declared principal, from the root the server reads.

| Flag | Meaning |
|---|---|
| `--declaration PATH` | `aouda.json`. The principal must declare `derivedKey`. The version is the declared one. |
| `--env NAME` | Overlay. |
| `--version N` | Required when there is no declaration. With a declaration it must be the declared version. |
| `--root-env NAME` / `--root-file PATH` | The root. Otherwise the declaration's `keyRoot`. |
| `--previous` | Use `previousKeyRoot`. |
| `--key-file PATH` | Write the key to a new `0600` file. |
| `--json` | Machine-readable output. |

Exit `0`, `1` (undeclared principal or version, no root, a root that does not read), `64`.

## `whoami`

`aouda whoami` calls `GET /api/auth/whoami`.

| Flag | Meaning |
|---|---|
| `--server URL` | Also `AOUDA_SERVER` / `AOUDA_URL`. |
| `--database NAME` | Only that database's statements. With no credential on the data plane, that database's `anonymous`. |
| `--token TOKEN` | A key or a session. Also `AOUDA_TOKEN`. Prefer a file mode the shell does not keep; the flag exists and the value is not echoed on failure. |
| `--json` | The server's body, unchanged. |

Exit `0`, `77` (the credential was refused: the code, message and remedy are printed), `69` (unreachable or `5xx`), `1`, `64`. A body that is not the refusal payload is not echoed.

## `cluster`

A replica set's operator actions over the admin API. Each takes `--server URL` (also `AOUDA_SERVER`
/ `AOUDA_URL`), `--token TOKEN` (an operator's key; also `AOUDA_TOKEN`) and `--json` (the server's body, unchanged).

| Command | What it does |
|---|---|
| `cluster promote [--down <address>]` | Make this member the primary ([`POST /admin/cluster/promote`](http-api.md#post-adminclusterpromote)). In a set of two data-bearing members with no tie-breaker: by hand when the other member does not answer and `--down` names it — **stop it, or cut it off from its clients, first**; an answer from it makes the promote an ordinary election instead. In any other set: an election started on this member, `--down` refused. Prints the term and each database's end and the primary's end it last heard. A member promoted by hand that restarts while the other is still down needs the promote again. |
| `cluster step-down` | The planned switchover, on the primary ([`POST /admin/cluster/failover`](http-api.md#post-adminclusterfailover)): its writes stop, it waits (`ElectionTimeoutMs` at most) for a replica to hold its every database's end, then steps down and the replica is elected. `STEP_DOWN_REFUSED reason=replica behind`: the replica did not catch up in time; `reason=check failed`: the primary could not read its logs' ends. The printed line says what the node is then: the writer of its term again, or a replica and why. |
| `cluster status` | This member's replication status (`GET /admin/replication/status`): role, term, primary, the write-majority line, each database. |

Exit `0`, `1` (refused — `PROMOTE_REFUSED` / `STEP_DOWN_REFUSED` printed with its reason — or any other answer), `69` (unreachable or `5xx`),
`77` (the credential was refused), `64`.

## `login --oidc`

Exchanges an identity token for a session. `aouda login --oidc` is the only login.

| Flag | Meaning |
|---|---|
| `--server URL` | Required. |
| `--id-token-env NAME` | The variable holding the identity token. |
| `--id-token-file PATH` | A file, for example a projected service-account token. |
| `--id-token-stdin` | Read the token from stdin. |
| `--json` | `{ "accessToken", "expiresAt", "principal" }`. |

Text output prints the access token alone on stdout and `expires` / `principal` on stderr. The command stores nothing. A value that is itself a key is refused before any request. `--id-token <value>` is not a flag.

Exit `0`, `77`, `69`, `1`, `64`.

**GitHub Actions.** The job's `id-token: write` permission, then:

```text
aouda login --oidc --server "$AOUDA_URL" --id-token-env ACTIONS_ID_TOKEN_REQUEST_TOKEN
```

The trust on the principal is `issuer: https://token.actions.githubusercontent.com`, `audience` the audience the workflow requested, `subject` the `repo:owner/name:ref:…` string. The workflow fetches the token into the variable the flag names; the command never sees it as an argument.

**Kubernetes.** Project the service-account token and:

```text
aouda login --oidc --server "$AOUDA_URL" --id-token-file /var/run/secrets/tokens/aouda
```

The trust's `issuer` is the cluster's, `subject` is `system:serviceaccount:<namespace>:<name>`. An issuer the server cannot fetch uses `jwks.file` in the declaration.

## `policy explain`

Offline, from `aouda.json` only. It runs `plan`'s checks first and explains nothing when they refuse.

| Flag | Meaning |
|---|---|
| `--declaration PATH` | Required in practice. Also `AOUDA_DECLARATION`. |
| `--env NAME` | Overlays. |
| `--as <auth>/<name>` | A declared principal, or `<auth>/anonymous`. |
| `--as-signup <auth>` | Instead of `--as`: a principal that signs up there. |
| `--action` | `read`, `write`, `delete`, `execute`, `set-identity`, `manage`. |
| `--resource` | One resource: `<db>/table/<name>`, `<db>/query/<name>`, `<db>/mutation/<name>`, `<db>`, `server`, `<auth>/principal/<name>`, `<auth>/role/<name>`. |
| `--row JSON` | With `read`, `write` or `delete`: one row. |
| `--json` | The answer object. |

| Exit | Meaning |
|---|---|
| `0` | Allowed. With `--row`, the row is admitted. |
| `2` | The policy refuses. The answer is printed. |
| `1` | The declaration is refused, or the principal or resource is not in it, or the principal is declared `"disabled": true`. |
| `64` | Misuse: unknown action, a wildcard resource, an action the resource does not take, `--row` with `execute`, `set-identity` or `manage`, both or neither of `--as` / `--as-signup`. |

It does not know a runtime principal (it names `aouda whoami` and `aouda plan --server`), a credential's limit, or a clock other than now. `--json` includes `principal`, `action`, `resource`, `allowed`, `decidedBy`, and when the target has rows `rows` (`none`, `all`, `filter`, `unresolved`). `row` is present only with `--row`. A refusal includes `remedy`.

## `schema`

`schema diff`, `apply`, `export`, `validate`, `history`, under `schema`. `validate` needs a running server (exit `0` in sync, `2` drift, `1` failed, `69` not reachable, `77` the key refused) (**Freeze-1, next train**). A check with no server is `plan`. `schema diff --access` is not a flag.

## `init`

`aouda init` talks to a running server in setup mode and creates the first operator (`POST /api/auth/setup`), or signs in with `--admin-email` and a password from `--admin-password-file` or `--admin-password-stdin`. It takes no `--token`: a credential goes to the command that uses it (`--token` or `AOUDA_TOKEN`).

## `backup`

`aouda backup` takes, lists, shows, restores and prunes the server's backup sets and reads or sets the retention policy. It
calls the admin API ([HTTP API](http-api.md#backup-and-restore-admin-routes)) with an operator key; `restore --to` needs no server. Concepts:
[Backup and restore](../guides/backup.md).

| Exit | Meaning |
|---|---|
| `0` | Done. |
| `1` | Refused or failed (the server's code and its `remedy` are printed). |
| `64` | Misuse. |
| `69` | The server is unreachable, or answered 5xx. |
| `77` | The key was refused. |
| `78` | With `restore --to`: the directory is not empty or is in use. |

Every verb takes `-s, --server <url>` (default `AOUDA_SERVER` / `AOUDA_URL`), `-t, --token <key>` (default `AOUDA_TOKEN`; prefer the variable, an argument shows in the process list), `--json`, and
`--timeout <duration>` (`7d`, `12h`, `30m`, `90s`; default 1 hour for `create`, `restore` and `prune`, 30 seconds otherwise).

| Verb | What it does |
|---|---|
| `backup create [--full]` | Back up every database as one set (auth databases first); the set record written last commits it. Incremental against the newest set unless `--full`. |
| `backup list` | The sets: `ID  CREATED  COMPLETE  PITR  BYTES  DATABASES`. |
| `backup show <id>` | One set: `complete`, the times, and per database its cut, WAL position, redo-start, manifest version, point-in-time eligibility, files, bytes and branches. |
| `backup restore [<id>] [--target-time <instant>]` | Restore the set exactly, or to the last commit at or before the ISO 8601 instant (UTC when it has no offset). Without `<id>`, the newest complete set at or before `--target-time`. The server's engines stop for the restore. |
| `backup restore <id> --to <dir> --from <destination>` | Restore into a new or empty data directory with **no server running**; start it with `aouda start --data-path <dir>`. `--from` is a path or `s3://bucket/prefix` (AWS credential chain). |
| `backup prune [--dry-run]` | Apply the retention policy: prints each set, kept (with the rules that kept it) or deleted, then carries it out. `--dry-run` deletes nothing. With no policy saved: exit 1, `BACKUP_RETENTION_INVALID`. |
| `backup retention [--keep-last N] [--keep-days N] [--pitr-window <duration>]` | Show the policy, or set it. Setting saves the **whole** policy: a term not given is not kept. No policy means nothing is pruned. |

`restore --to` also takes `--archive <destination>` (with `--target-time`: the WAL archive's destination when it is not `--from`),
`--s3-endpoint <url>` (an S3-compatible endpoint, path-style) and `--s3-region <region>`.

A restore checks every blob against its key as it reads it: a blob that does not match refuses it with `BACKUP_BLOB_DAMAGED` (exit 1),
naming the file and the set: a restore that completes (exit 0) matched every blob, and its output says nothing more about it
(the `verified yes` line and `--json`'s `integrityVerified` are gone). With
`--target-time`, every database's archive window is checked before anything is written: `PITR_WINDOW_UNAVAILABLE` leaves `--to` as it was. A restore that stops part-way leaves the database it stopped in refusing to open (`RESTORE_INCOMPLETE`) — delete
the directory and restore again.

```text
$ aouda backup list
ID                                 CREATED                            COMPLETE  PITR  BYTES  DATABASES
backup-2026-11-21-150851-4bccdc05  2026-11-21T15:08:51.8031954+00:00  yes       yes   87867  _serverauth, _settings, shop

$ aouda backup restore backup-2026-11-21-150851-4bccdc05 --target-time 2026-11-21T15:09:01Z
restored backup set backup-2026-11-21-150851-4bccdc05 to 2026-11-21T15:09:01+00:00
files        53 (87867 bytes read)
pitr         _serverauth: 11 transactions, 13 rows replayed, last commit 2026-11-21T15:08:46.8577356+00:00
pitr         _settings: 0 transactions, 0 rows replayed
pitr         shop: 3 transactions, 3 rows replayed, last commit 2026-11-21T15:08:52.6389213+00:00

$ aouda backup restore backup-2026-11-21-150851-4bccdc05 --target-time 2026-11-21T15:09:01Z --to /srv/aouda-data --from /backups/aouda
restored backup set backup-2026-11-21-150851-4bccdc05 into /srv/aouda-data, staged to 2026-11-21T15:09:01.0000000+00:00 (replayed when the directory is first started)
files        53 (87867 bytes read)
database     _serverauth (Strict, auth)
database     _settings (Strict)
database     shop (Strict)
start it with: aouda start --data-path /srv/aouda-data
```

## `dump`

`aouda dump` writes a server's data databases to a directory in a format that no data-directory format version
touches; [`aouda load`](#load) reads it. A dump is **not a backup** and holds secret-class values: [Dump and load](../guides/dump-load.md).

| Exit | Meaning |
|---|---|
| `0` | The dump is complete. |
| `1` | Refused or failed; the directory has no `dump.json`, so `load` refuses it. |
| `64` | Misuse — a value that is not an Aouda key among them: the line names the reason, never the value, and nothing was sent. |
| `69` | The server is unreachable, or failing. |
| `77` | The key was refused. |

| Flag | Meaning |
|---|---|
| `-s, --server URL` | The server. Default `AOUDA_SERVER`, then `AOUDA_URL`. |
| `--key-file FILE` / `--key-env NAME` | An operator key from a file or an environment variable. `--key` is not a flag. |
| `-o, --out DIR` | The directory to write: new, or empty. |
| `--database NAME` | Dump only this database (repeatable). Default: every data database. |
| `--tables DB.TABLE,…` | Dump only these tables (repeatable). |
| `--allow-writes` | Finish a dump whose database was written while it was dumped (recorded as not consistent). |
| `--json` | Machine-readable output. |

## `load`

`aouda load` loads a directory `aouda dump` wrote into a server of this or another version: databases, schema, rows
(each table verified by row count and digest), materialized queries, then the dump's declaration planned against the server. Run it again to resume:
a table already loaded is skipped. Exit `0` done, `2` done with the declaration left to adopt, `1` refused or failed, `64` misuse (a key that is not an Aouda key included), `69` unreachable, `77` the key
refused (and a table with a stamp column needs the server operator's key, `LOAD_RESTORE_REQUIRES_OPERATOR`). When the data is loaded and only the
declaration's plan fails, `load` ends with the plan's own status (`1`, `69` or `77`) after the line `the data is loaded; …`: read that line before
concluding nothing was written.

| Flag | Meaning |
|---|---|
| `-s, --server URL`, `--key-file`, `--key-env` | As for `dump`. |
| `-i, --in DIR` | The directory `aouda dump` wrote. |
| `--database NAME`, `--tables DB.TABLE,…` | Load only these (repeatable). |
| `--no-verify` | Skip the re-read of each loaded table. |
| `--mq-timeout DURATION` | How long the materialized queries may take to be `Ready`. Default 30 minutes. |
| `--no-declaration` | Do not plan the dump's declaration against the server. |
| `--json` | Machine-readable output. |

## Other commands

| Command | What it does |
|---|---|
| `stop` | Stop the local server recorded in the state directory. |
| `status` | Is it running, where, which version, what memory budget. |
| `doctor` | Findings for an install that will not start. |
| `service install` / `uninstall` | Register with systemd or the Windows service manager. The data directory is not touched on uninstall. |
| `databases` | `list`, `get`, `create`, `drop`, `quarantine`, `unquarantine`, `inspect`. |
| `table backfill --data-path <dir>` | Offline backfill. Takes the data-directory lock. Refused on a replica-set member's data directory (`MEMBER_DATA_DIRECTORY_REFUSED`, exit 1). |
| `replication clear-member --data-path <dir>` | Clear the member mark of a stopped member's data directory, so an offline tool, the embedded engine or a server with no replica-set configuration may write on it. Refused while a server holds the directory. The directory must not rejoin its set as it is: start a member on an empty data directory. Exit 0, 1, 64. |
| `replication adopt-term --data-path <survivor> --from <dir or file>` | A tie-breaker lost for good (a set of two data members and an arbiter or a lease, the primary and the tie-breaker lost together): persist on the stopped survivor the last term the tie-breaker knew — `--from` is the arbiter's data directory, its `replication/election.state`, or the lease object of the set's highest generation (`<key>.g<n>`, downloaded from the store) — so every by-hand term it takes after you reconfigure it to the two-member shape is above every term the old pair could have used. Offline (it takes the data directory's lock); it never lowers a term and changes nothing else. A source this build does not read is refused by name (`FILE_FORMAT_REFUSED: kind=election-state …`, `TIEBREAKER_LEASE_REFUSED reason=…`), and so is a tie-breaker's state that was never seeded: then follow [the runbook](../guides/replication.md)'s re-root branch. Exit 0 (adopted, or nothing to adopt), 1, 64. |
| `table bulk-load` | Load one table from JSONL. Exit `0` done, `64` misuse (an invalid option among them), `69` not reachable, `77` the key refused, `1` anything else (a duplicate key under `--validation strict`, a table locked by another job: the output names which) (**Freeze-1, next train**). |
| `bulk-load` | Load several tables from JSONL, one commit. |
| `mq refresh` | Refresh a materialized query; prints the refresh's `token` (in `--json` too) — wait for the queries to be covered for it ([Waiting for a refresh](../guides/materialized.md#waiting-for-a-refresh)) (**MqConverge, next train**). With one name and `--await`, a `complete` answer is checked against the query's status: a query that ended in `Error` is reported as a failed refresh, with its error (`--json`: `state` and `error`), and the command exits non-zero (**MqConverge, next train**; it printed "completed"). |
| `budget get` / `set` | The process memory budget. |
| `generate <language>` | `typescript` or `csharp`: the argument and row types of a schema file's named queries and mutations. Types only: no hash constants and no request code. An unknown language is `64`. |
| `version` | The version of this build (also `aouda --version`); with `--json` the `aouda-version/1` object. |

The first operator is `init`, the declaration, or `--dev-admin`.

## A deploy, in order

```text
aouda keys new-root --root-file key-root.txt
aouda keys derive auth/rates-feeder --declaration aouda.json --root-file key-root.txt --key-file rates-feeder.key
aouda plan --declaration aouda.json
aouda start --declaration aouda.json
aouda whoami --server http://127.0.0.1:5000 --token-file is not a flag; pass the key by AOUDA_TOKEN
aouda policy explain --declaration aouda.json --as auth/rates-feeder --action write --resource rates/table/DepositQuote --row "{\"source\":\"other\"}"
```

The explain exits `2` when that row is outside the feeder's `where`. A live write of the same row is `403 AUTH_ROW_DENIED`.
