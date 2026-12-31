---
title: "HTTP API: health and metrics"
parent: "HTTP API"
grand_parent: "Reference"
nav_order: 10
---

Part of the [HTTP API reference](../http-api.md): Health, readiness, server memory and the metrics routes.

### Health Endpoints

#### `GET /`

Service information.

**Response:**

```json
{
  "service": "Aouda Server",
  "version": "0.1.0",
  "status": "running",
  "tables": 5
}
```

#### The probes: one meaning each

(**BL-1462, 0.14.0**) Three probes, each answering one question, to **every caller** (no credential, loopback or not) in
every state the process can answer in. None of them is gated by setup mode.

**The port opens before the start sequence runs.** The listener comes up first, and WAL replay, the auth bootstrap, the declared
schema files, roles, keys and replication run behind it, so the probes can watch the start. Every other request, loopback
included, is `503 SERVER_STARTING` with `Retry-After: 5` until the start has finished. (Before, the port stayed closed until the
whole start was over, so a caller saw connection refused and then the final state.)

| Probe | Question | Use it for |
|---|---|---|
| `GET /health` | Is the process alive? | Kubernetes `livenessProbe`. Never a deploy gate. |
| `GET /startup` | Has the start sequence finished? | Kubernetes `startupProbe`. |
| `GET /ready` | Can the server serve application traffic? | Kubernetes `readinessProbe`, a load balancer, a deploy gate, a Docker `HEALTHCHECK`, and therefore Compose `depends_on: condition: service_healthy`. |

What each answers, by state:

| State | `/health` | `/startup` | `/ready` |
|---|---|---|---|
| Opening databases (WAL replay) | `200` `{"status":"healthy"}` | `503` `{"status":"starting","reason":"The engine has not finished opening its databases."}` | `503`, `not_initialized` |
| Start sequence running (auth, declared schema files, roles, grants, keys) | `200` | `503` `{"status":"starting","reason":"The start sequence has not finished ..."}` | `503`, `server_starting`; during the schema apply also `schema_applying` (with `progress`) and `schema_pending` |
| Setup mode (a data directory never set up, nothing declared) | `200` | `200` `{"status":"started","reason":null}` | `503`, `setup_required` |
| Serving | `200` | `200` | `200` `{"ready":true,"reasons":[]}` |
| Serving, a critical component unhealthy | `200` | `200` | `503`, `component_unhealthy` |
| Shutting down | The listener closes first: new connections are refused and requests already in flight finish. There is no "draining" answer. | | |

**Docker Compose.** `depends_on: condition: service_healthy` waits for the dependency's healthcheck, so that healthcheck must
be `/ready`: the dependent service then starts once the server can serve it (started, not in setup mode, declared schemas
applied). The image's `HEALTHCHECK` and the repository's `docker-compose.yml` use `/ready`. A service that must start while the
server is still in setup mode (a tool that creates the first admin) uses `condition: service_started` and polls `/startup`.

Before this, `/health` answered `503 SETUP_REQUIRED` to a caller off the server's host while the server was in setup mode, and
`/startup` answered `503` for as long as setup mode lasted, so a Kubernetes `startupProbe` restarted a server that had finished
starting, every five minutes, for ever. `/startup` also turned `200` as soon as the databases were open, before the declared
schema files were applied; it now waits for the whole start sequence.

#### `GET /health`

Liveness probe. **Always 200** if the process is running, to every caller, in setup mode too (**BL-1462, 0.14.0**). Fast, no
I/O. Use as a Kubernetes `livenessProbe`.

This is **not** “ready for schema apply or traffic”. A database can be `Dropping` or `Creating` while `/health` returns 200.

**Response:**

```json
{
  "status": "healthy"
}
```

#### `GET /ready`

Readiness probe: 200 when nothing is missing, 503 with **everything** that is still missing (**BL-1393, 0.11.0**). No credential is needed, and the route is answered in setup mode and while the server is starting, to any caller (not only loopback).

```json
{
  "ready": false,
  "reasons": [
    { "code": "setup_required", "message": "The server is in setup mode: nothing is declared and no admin account exists. ..." },
    { "code": "database_pending", "message": "Declared database 'ledger' (declaration file) does not exist yet.", "subject": "ledger" }
  ]
}
```

During a start-time schema apply (**BL-1462, 0.14.0**):

```json
{
  "ready": false,
  "reasons": [
    { "code": "server_starting", "message": "The server is still starting: the auth bootstrap has not completed." },
    { "code": "schema_applying", "message": "Applying the schema file of declared database 'orders' (declaration file): 4 of 11 done.", "subject": "orders", "progress": { "done": 4, "total": 11 } },
    { "code": "schema_pending", "message": "Declared database 'reports' (declaration file) has a schema file that has not been applied yet.", "subject": "reports" }
  ]
}
```

`reasons` is always present, and empty when `ready` is `true`. Switch on `code`; `message` is a sentence for a person and may be reworded. `subject` names the database, configured key or component the reason is about, and is absent when it is about the server. `progress` (`done`, `total`, integers) is present only on `schema_applying` (**BL-1462, 0.14.0**).

| `code` | Meaning | `subject` |
|---|---|---|
| `not_initialized` | The engine has not finished opening its databases. | none |
| `server_starting` | The auth bootstrap has not completed, so the server is not accepting requests yet. | none |
| `startup_delay` | `Aouda:Health:StartupDelaySeconds` has not elapsed. | none |
| `setup_required` | The server is in setup mode: nothing is declared and no admin account exists. Create the first admin with `POST /api/auth/setup` from the server's own host, or declare an operator in `server.principals` (the role `admin` and a credential) and restart. A declared operator alone is not setup mode, and a data directory that has been set up never re-enters it (**BL-1462, 0.14.0**). | none |
| `root_user_unusable` | Not produced (**BL-1464, 0.16.0**). The setting it described is refused at start. | none |
| `database_pending` | A database in the declaration file (`aouda.json`) does not exist yet. | the database |
| `database_not_open` | A database in the declaration file is registered and not open (failed to open, or quarantined by something other than an operator). | the database |
| `database_reconcile_failed` | The reconcile of the declared databases after a restore was refused; the server keeps running. | the database, when one is named |
| `access_converge_failed` | The declared access section could not be converged after the last restore. Where the node writes, what the declaration file removed (a principal, a role, a credential) is removed and the rest waits. Cleared by the next converge that completes (a reload or a restore). | the auth database |
| `reload_failed` | (**BL-1427, 0.14.0**) The last `POST /api/admin/reload` stopped part-way; the steps before it are applied. Cleared by the next reload that completes; a refused reload adds none. | the entry (a database, role or key name), when one is named |
| `schema_pending` | A declared database's `SchemaFile` has not been applied yet (**BL-1406, 0.11.0**). | the database |
| `schema_applying` | (**BL-1462, 0.14.0**) The start-time apply is applying this declared database's `SchemaFile` now. `progress.done` is the declared databases with a schema file whose apply has finished, `progress.total` all of them; the ones not reached yet are each `schema_pending`. Databases are applied one at a time, in name order. | the database |
| `schema_drift` | The start-time apply of a declared `SchemaFile` refused a change (a destructive one without `SchemaAllowDestructive`, or one the engine does not apply), so the catalog is not what the file says; the start went on. `503` until you allow the change or update the file, and restart. A failed apply fails the start instead, so there is no `/ready` to ask (**BL-1406, 0.11.0**). | the database |
| `configured_key_inactive` | Not produced (**BL-1464, 0.16.0**). | none |
| `component_unhealthy` | A critical component (catalog, memory, ...) is not healthy; every such component is listed. The message is generic (it names the component, never an exception's text); `/health/detailed` and the server log have the detail. | the component |

A database an operator quarantined, or listed in `Aouda:SkipDatabases`, is a decision and is not listed. A reason never contains a key, a hash or fingerprint of one, a password, or an exception message; the server log has the detail. The single `reason` string of earlier versions is gone. A deploy script waits for `200`, and prints `reasons` when it gives up. `aouda status` prints every reason.

`/ready` does **not** fail because an operator database is `Creating` or `Dropping` — that would take the whole node out of a load balancer for a long drop. Per-database readiness is `GET /api/databases/{name}` (`state=Active`) and `/health/detailed`.

The `memory` component is critical too. Either of these makes `/ready` return 503: the managed heap at 75 % or more of its
limit, or a database holding more than 110 % of what it was granted. A database's grant is its **governed ceiling** — the
process's budget, or its hard cap where it has one — not its nominal share, so using room it was given never fails readiness
(**BL-788, 0.3.0**; WorkloadCore S06 deleted elastic lending and the "tightened" verdict). Before that, a database inside
its ceiling could hold `/ready` at 503 for as long as it used it. The reason (`component_unhealthy`, subject `memory`) names the database, its usage and its grant, and the `memory` component's details carry them as
`overBudgetDatabase`, `overBudgetUsedBytes` and `overBudgetGrantBytes`.

Use as a Kubernetes `readinessProbe`.

#### `GET /startup`

Startup probe. `200` `{"status":"started","reason":null}` once the whole start sequence has finished: databases opened, then
the auth bootstrap, the declared schema files, roles, grants and keys. **Setup mode included**: a server waiting for its first
admin has finished starting, and restarting it changes nothing (**BL-1462, 0.14.0**; before, it was `200` as soon as the
databases were open, and `503` for as long as setup mode lasted). `503` `{"status":"starting","reason":"..."}` before that; `GET
/ready` says which step. Use as a Kubernetes `startupProbe`, with a `failureThreshold` × `periodSeconds` that covers WAL recovery
plus any start-time schema apply; once it returns 200, switch to liveness + readiness.

#### `GET /health/detailed`

Component-by-component status (catalog, WAL, replication, backup, materialized queries, memory, per-database `state`). HTTP 200 for healthy/degraded, 503 for unhealthy (critical failure). Degraded responses include `X-Health-Status: degraded`. Admin listener only (404 on the data-plane). Answered in setup mode to every caller, like the three probes (**BL-1462, 0.14.0**).

The `memory` component's `hotBytesLimit` and `cacheBytesLimit` are the engine's own hot ceiling (`T10`, 0.45 × governed) and page-cache ceiling (`T12`, 0.10 × governed) (**WorkloadCore, 0.3.0** — they were 0.7× and 0.2× of `MaxTotalRamBytes` when unset, so the check could say healthy while hot admission refused). A full hot tier and a full page cache have no verdict (**WorkloadCore S03, 0.3.0**): a hot tier at its ceiling is back-pressure, not a threat to the process, and `hotPercent` reports how full it is. The `memory` component is critical, so `/ready` fails whenever it is **degraded or unhealthy**: the managed heap at 75 % of the GC limit or more, or a database holding more than 110 % of its ceiling. (**WorkloadCore S06, 0.3.0**: the budget is never tightened in-process any more, so there is no "tightening" verdict; a database's ceiling is the server's budget unless it has a hard cap.)

**What each component reads**. Each is judged from the numbers its own database or the server keeps, never from a process gauge several databases write:

| Component | Critical | Reads | Not healthy when |
|---|---|---|---|
| `wal` | no | each open database's log | `degraded`, naming every database whose log stopped after a failed write or sync (it refuses every write until the database is reopened). One database's stopped log does not take the node out of a load balancer, so the component is **not critical** (before this it was, and reported `healthy` for a stopped log: it read queue counters nothing wrote). `details`: `databasesWithALog`, `failStoppedDatabases`, and `db:<name>` per database. The queue thresholds `WalQueueCapacity`, `WalQueueDegradedPercent` and `WalQueueUnhealthyPercent` are gone |
| `materializedQueries` | no | each open database's materialized queries (`aouda.materialized.lag_ms`, `queued_updates_count`) | the largest lag or the most queued updates of any one database is over `MqLagDegradedMs` / `MqLagUnhealthyMs` or `MqQueueDegradedDepth` / `MqQueueUnhealthyDepth`; the reason names the database. Also `degraded` for as long as a dropped update is on record (BL-427). Also `degraded` while any query has started **three whole rebuilds in thirty minutes on the engine's own account** (a rebuild loop; fixed constants, no setting; a `create` or a client's `:refresh` — causes `create`, `refresh`, `skipLoad` — does not count, **0.20.0**): the reason names the query with the most and its database, and says how many queries loop; it clears once the window passes with fewer, and the query's `rebuilds.byCause` says why. The `unhealthy` thresholds outrank it. `details` has `db:<name>` for each database with queries — with its `rebuildLoops` and `maintenance`: `appliesRefusedForCapacity`, `commitsTooLargeToApply`, `seedsNotAdmitted`, `applyOverdrawMaxBytes`, `applyWalWaits`, `applyReserveBytes`, `applyReserveHeldBytes`, `applyReserveAdmissions`, `rebuildsRefusedForGood`, `heapDriveWaits`, `requeuedRebuildsAbandoned` (since the database opened) — and `rebuildLoops` in all |
| `replication` | no | on a secondary, each database's bytes behind the primary (`aouda.replication.lag_bytes`) | a database is behind by `ReplicationLagDegradedBytes` (default 10 000 000) or `ReplicationLagUnhealthyBytes` (default 60 000 000); the reason names it. A database whose primary position is not known is not judged, and the detail's `lagBytes` (the largest known lag) is absent when no database's is known (it read `0`). There is no seconds figure: `lagSeconds` and `ReplicationLag…Seconds` are gone. On a replica-set member (any role) also its replication certificate: `degraded` within 14 days of its expiry and `unhealthy` past it (every peer refuses an expired certificate), the reason naming the date; `details.certificateNotAfter` (ISO 8601, UTC) and `details.peerRefusals` (each refusal reason seen since the start, with its count: `TLS_HANDSHAKE_FAILED`, `CERT_NOT_TRUSTED`, …) |
| `memory` | yes | the governor's ledger: every database's part and the process total | as above; `budgetManagerInitialized` is `false` and the usage zero before the databases are open |
| `backup` | no | the server's backup record, kept over a restart (`aouda.backup.last_success_age_ms`, `last_failure_age_ms`) | `degraded` when the last set failed and none has succeeded since, or the last success is `BackupIntervalHours` old (default 24); `unhealthy` at twice that. `not_configured` before any set has run. `details`: `lastBackupUtc`, `hoursAgo`, `lastFailureUtc`, `runsSucceeded`, `runsFailed` |

The `archive` component judges **each open database's own WAL archive** and names the databases that are
behind: `degraded` when a database's oldest sealed segment not archived was sealed `Aouda:Health:Thresholds:ArchiveStaleCycleMinutes`
(default 10) or more minutes ago — a destination that hangs, a worker that stopped, a segment that cannot be shipped — or when its last
archive step failed more recently than a pass last succeeded. Each database's `details` entry (`db:<name>`) has `archiveLagMinutes`,
`minutesSinceLastError` and `minutesSinceLastSuccess`. It is never critical. It judged the server's archive counters as a whole, so one
database whose archive had stopped was hidden while another's cycled cleanly. The same numbers are `aouda.wal.archive_lag_ms` and
`aouda.wal.archive_last_error_age_ms` on `GET /api/admin/metrics`.

**Operator wait (create / schema apply):** wait for `GET /ready` 200 **and** `GET /api/databases/{name}` 200 with `state=Active`. After `DELETE`, GET `{name}` 404 means the database is gone from serving.

#### `GET /api/server/memory`

Server-wide memory usage with a per-database breakdown. Lightweight and safe to poll from a dashboard. Server-admin only, like the rest of `/api/server/*`.

The response is large and has grown with every memory-related release; this section documents the **hot-tier fields** added in P53. For what the rest of the fields mean and what to do about them, see [Sizing](../../guides/sizing.md). All P53 fields are **additive**: no existing field changed meaning, and reading them changes no behaviour.

**Top level** (the process as a whole):

| Field | Type | Meaning |
|---|---|---|
| `hotArrivalBytesPerSecond` | number | Resident hot bytes **created** per second, summed across every database — flushes, promotions, segment loads. |
| `hotDrainBytesPerSecond` | number | Resident hot bytes **released** per second by hot→cold demotion, across every database. |
| `hotDrainStalled` | boolean | `true` when any database's drain **tried and failed** in the last sampling interval. |
| `processHotCeilingBytes` | integer | The hot ceiling across every open database. **Not** the sum of the per-database ceilings: each database's ceiling has a 32 MB floor, so that sum grows with the database count and can exceed what the runtime will commit. |
| `processHotResidentBytes` | integer | Resident hot bytes across every open database — the figure `processHotCeilingBytes` bounds. A hot segment's bytes are the pages it holds in the database's `hot-tier` account, exact; they were an estimate (a loaded segment its file's length). |
| `heapSustainedDegradation` | boolean | `true` when a **majority of a sliding window** of samples was above 90 % of the heap limit. |
| `heapDegradedSinceUtc` | string? | When that began (ISO 8601), or `null` while healthy. |
| `heapDegradedForSeconds` | number? | How long it has been true. **The field to alert on.** |

⚠️ **The three heap-degradation fields report; they never act.** Nothing here refuses, delays or
reroutes a write, and the termination watchdog's own rule (six consecutive samples above 98 % of the
heap limit) is untouched.

⚠️ **They exist because every other memory figure on this response is instantaneous.** An
instantaneous reading cannot distinguish a spike the next collection resolves from a process that has
been unable to make room for an hour — which is the state an observed incident sat in while
oscillating 91.5 → 98.8 → 91.6 %, resetting the consecutive counter every time. A window majority is
used precisely because oscillation is a *symptom* of the condition rather than evidence against it.

🔎 `heapSustainedDegradation` and `heapDegradedForSeconds` also appear in the `memory` health
component's `details`, so an orchestrator can key on them without polling this route.

**Per database** (each entry of `perDatabaseUsage`):

| Field | Type | Meaning |
|---|---|---|
| `hotArrivalBytesPerSecond` | number | Resident hot bytes created per second (exponentially weighted, 30-second half-life). |
| `hotDrainBytesPerSecond` | number | Resident hot bytes released per second by demotion (same weighting). |
| `hotDrainLatencyP50Ms` / `hotDrainLatencyP90Ms` | number | Median / 90th-percentile wall time of a demotion, in milliseconds. |
| `hotDrainAttempted` | integer | Demotions that spent real work. Excludes pinned, already-cold and merged-away segments. |
| `hotDrainSucceeded` | integer | Of those, the ones that released their segment. |
| `hotDrainStalled` | boolean | This database's drain tried and failed across the last sampling interval. |
| `totalHotBytesAdmitted` / `totalHotBytesDrained` | integer | The monotonic totals (since process start) behind the two rates. |
| `processHotCeilingShareBytes` | integer | This database's slice of `processHotCeilingBytes`. The ceiling it is actually bound by is the lower of its own derived ceiling and this — read both when a write is refused while this database's own share still had room. |
| `pinnedHotBytes` | integer | Bytes held by this database's declared residency pins (`residency` on a `HotOnly` table). **Subtracted** from the ceiling the elastic hot tier is admitted against: a pin shrinks the tier, and this is by how much. |

⚠️ **`hotDrainBytesPerSecond == 0` is not a problem on its own.** A server with nothing to demote drains nothing, which is the healthy resting state. The condition worth alerting on is `hotDrainStalled`: demotions were attempted across the interval and none released a segment. Sustained `hotArrivalBytesPerSecond` above `hotDrainBytesPerSecond` says the hot tier is being filled faster than it empties, while there is still headroom to act in.


**Provenance: where the budget came from** (**BL-611, 0.1.37**)

An additive block. It changes no threshold, default or byte count — it says where the numbers beside it came from.
(**WorkloadCore S17, 0.3.0**: its companion, the `headroom` block, is removed — below.)

`budgetDerivation` answers *"is this budget a grant or a guess?"*, the way the `cpu` block already
answers it for cores. It is `null` under embedded hosting, where nothing derived one.

| Field | Type | Meaning |
|---|---|---|
| `isDerived` | boolean | `false` when you pinned `Aouda:Memory:MaxTotalRamBytes`. The rest of the block then describes the host, not the decision. |
| `source` | string | `CgroupV2`, `CgroupV1`, `ProcMemInfo`, `WindowsGlobalMemoryStatus`, `GcMemoryInfo` or `Sentinel`. |
| `isCgroupBounded` | boolean | **The field that decides everything else.** A cgroup limit is a *promise*; anything else is an observation about a machine that may have other tenants on it. |
| `detectedTotalBytes` | integer | The cgroup limit, or the machine's physical RAM. |
| `availableBytes` | integer? | What was measurably free. `null` when the probe reports capacity only. |
| `fractionApplied` | number | `0.70` under a cgroup, `0.40` otherwise. |
| `totalAnchorBytes` | integer | `fractionApplied × detectedTotalBytes`, before any clamp. |
| `availabilityHeadroomFraction` | number | `0.70` of what is free — the ceiling on optimism. `0` on the cgroup path, where the clamp is not a term at all. |
| `availabilityBoundBytes` | integer? | What that term came to, or `null` when it did not apply. |
| `availabilityClampBound` | boolean | **The one field to alert on.** `true` means the budget was decided by a *moving measurement* rather than a grant. |
| `derivedBytes` | integer | What the derivation produced, before the floor and ceiling clamp. On the configured path (`isDerived: false`) this is **what you asked for**, before the host clamp — the only place that figure survives. |
| `effectiveBytes` | integer | `MaxTotalRamBytes` as **this decision** left it — the budget at startup. |
| `currentEffectiveBytes` | integer | The budget **in force now** — always equal to `serverMaxBytes`. |
| `isStillInForce` | boolean | `false` when a runtime resize has moved the budget since startup, so the block above no longer describes the budget you are running. |
| `floorBound` / `detectedCeilingBound` | boolean | Whether the 256 MB floor raised it, or the detected total capped it. |
| `settlingEvidence` | string? | How the availability figure was settled across several samples, when settling ran. `null` on a healthy host. |
| `derivedAtUtc` | string | When it was decided — **always startup**. Nothing re-derives it. |
| `explanation` | string | The whole derivation in one sentence, suitable for an alert body. |

⚠️ **`availabilityClampBound: true` is actionable and the remedy is one line.** It means Aouda is
sharing a host nobody promised it a share of, and sized itself from whatever happened to be free at
the instant it started. Set a container memory limit — `docker run -m 2g`, compose
`deploy.resources.limits.memory`, Kubernetes `resources.limits.memory` — and the budget derives from
a guaranteed grant instead. Aouda already logs this once at startup; the block is how you check it
afterwards, on a server whose startup logs have rotated.

⚠️ **A runtime resize does not re-derive the budget, and `isStillInForce` is how you see that.**
Resizing `MaxTotalRamBytes` — through the admin config route, or by restoring persisted settings at
startup — sets the budget directly, because you chose the number and there is nothing to derive from
the host. `budgetDerivation` keeps describing the **startup** decision, `currentEffectiveBytes`
carries the figure actually running, and `explanation` appends a `Superseded:` clause when the two
differ. If you are alerting on `availabilityClampBound`, gate it on `isStillInForce` as well:
a clamp that bound at startup says nothing about a budget you have since set by hand.

**Removed: the resource mode and its headroom** (**WorkloadCore S17, 0.3.0**). `resourceMode`, `headroomRatio`,
`resourceModeTransitions` and the whole `headroom` block (`ratio`, `scope`, `governedBytes`, `workingSetHighWaterBytes`,
`workingSetSource`, `mode`, `transitions` and the four entry / exit ratios) are gone, with the `Constrained` / `Balanced` /
`Abundant` classification they reported: the engine no longer sizes its pools from the process's measured headroom, and
`Abundant` no longer raises them. The transient pool, the per-table flush trigger and the per-table hot budget are one
formula in every deployment — see [Sizing](../../guides/sizing.md#the-buffering-thresholds-are-one-formula-in-every-deployment-workloadcore-s17-030).
To see room the ledger does not hold, read `managedHeapBytes`, `ledgerBytes`, `untrackedHeadroomBytes` and `rssBytes`.

#### The ledger: leases and consumer charges (**WorkloadCore, 0.3.0**)

The governor's ledger covers every holder the engine keeps on purpose. Besides the reservations (`reservedBytes`, by category
in `reservedByCategory`), each database charges its caches, registries and queues to it as **consumers**: the page cache, the
bloom store, segment handles, cold segment metadata, catalog shards, flushed hot segments, change rings, materialized-query
update queues, the sparse primary-key index, the L3 key map, graph and vector buffers, and what a table keeps between merges.
Consumer charges are sampled on the governor's reconciliation tick (every 10 s) and on every pass of the memory broker — except the
page cache's, which is not sampled: it is the pool pages its account holds, exact at every page
(`GET /api/server/memory/accounts`, below); the key maps' and key caches' are their accounts' pages the same way.

Each consumer also reports what it could **release** on request — the page cache, bloom indexes, segment handles, cold segment
metadata, catalog shards and cold sparse-PK entries by dropping them (they are re-read from disk on next use), hot segments by
demoting them — and the broker frees those bytes, cheapest first, when a database's ledger passes its target, when the
process's does, or when the live heap passes 80 % of the managed heap's limit `T4'` (`heapHardLimitBytes`). **A reservation is refused when
`reservedBytes + chargedBytes − releasableBytes` would pass the ceiling**: a full cache makes room instead of refusing work; a
full queue, which nothing can release, refuses it. Ordinary work meets the ceiling **less the held reserve** (below)
(**WorkloadCore S06, 0.3.0**: the budget is no longer tightened under host pressure, and `tighteningActive` is removed).

| Field | Where | Type | Meaning |
|---|---|---|---|
| `chargedBytes` | top level, per database | integer | Consumer charges at the last sample — at the top level, every database's. |
| `reservedByCategory` | per database | object | `reservedBytes` by category: `HraAppend`, `HotLoad`, `RecoveryWindow`, `PkIndexLoad`, `Transient` (reads, bulk-load ingest buffers, materialized-query applies, repairs and passes: the transient pool `T15` sizes a read's ceiling and a load's buffer against it), `ResidentQueryState`, and `BatchBuild` (since 0.20.0: a materialized query's batch build — its workers' grants, the room its output draws and its result write — which until then was charged to `Transient`, so a build read as many times the pool and left a load beside it at its 8 MiB floor). Zero entries may be omitted. |
| `chargedByConsumer` | top level, per database | object | `chargedBytes` by consumer: `PageCache`, `BloomFilters`, `SegmentHandles`, `ColdMetadata`, `CatalogShards`, `HotSegments`, `ChangeRings`, `MqUpdateQueues`, `SparsePkIndex`, `L3KeyMap`, `HraScratch`, `BulkLoadQueues` (bulk-load slices queued past a refused reservation), `PasswordHashing` (password hashes running now: Argon2id holds 64 MiB per sign-in or password set while it runs), `UnitWorkingMemory` (a unit of work's own working memory while it runs: a cold segment's keys read back to index it, an update's copy of the table's buffered rows; counted when a reservation is decided since **WorkloadCore S06**) (both **WorkloadCore, 0.3.0**), `KeyMaps` (the cold key maps) and `L2KeyCaches` (the write buffer's and hot segments' key caches) — each its database's account's pool pages, `key-maps` and `key-cache`, exact; neither takes a `PkIndexLoad` reservation any more. Zero entries are omitted. |
| `ledgerBytes` | top level, per database | integer | `reservedBytes + chargedBytes`: the whole ledger. |
| `releasableBytes` | top level, per database | integer | What the consumers could release now by dropping cached data or demoting (re-read from disk on next use), at the last sample. Part of `ledgerBytes` (it may cover a loaded hot segment's reservation). The page cache's part is its pages, read when the response is built, as `ledgerBytes` is, rather than at the last sample: a page the cache takes is room for a reservation at once, and releasing the cache makes no room that was not already counted. |
| `liveHeapAtLastGen2Bytes` | top level | integer | The live heap of the most recent gen-2 collection (below), recorded when it ended (**WorkloadCore, 0.3.0**). `0` before the first. |
| `ledgerAtLastGen2Bytes` | top level | integer | `ledgerBytes` as it stood when that collection ended, consumer charges sampled then. |
| `untrackedAtLastGen2Bytes` | top level | integer | `liveHeapAtLastGen2Bytes − ledgerAtLastGen2Bytes`, never negative: the live heap the ledger did not hold, both read at the same collection. |
| `lastGen2Index` | top level | integer | The collection's index (`runtime.lastGen2.index`), so a reader can keep one row per collection. |

#### The heap is the ceiling for maintenance

Under a GC hard limit the governed budget (`governedBudgetBytes`) is at most the hard limit less the GC's measured overhead, never
below half the configured budget (see [sizing](../../guides/sizing.md)). That floor is the foreground's: a client's write, a read, an
apply. **Background and maintenance work** — a materialized query's rebuild, compaction, a merge — is held to the measured line
itself, and its room also deducts the live heap the ledger did not hold at the last gen-2 (`untrackedAtLastGen2Bytes`). Below that
line such work **waits** in its queue and is served when a collection shows more room; a request that waited its whole timeout is
refused as any queued request is (a rebuild is then requeued and asks again), but never as one that "can never fit": that bound stays
the floored budget.

| Field | Where | Type | Meaning |
|---|---|---|---|
| `heapFit.ceilingBytes` | top level | integer or `null` | The heap-fit ceiling: the line below, floored at `heapFit.floorBytes`. `null` until a hard limit is bound and a compacting collection has been seen. |
| `heapFit.lineBytes` | top level | integer or `null` | The measured line: the GC hard limit less `heapFit.measuredGcOverheadBytes`, before the floor. `null` until measured. |
| `heapFit.measuredGcOverheadBytes` | top level | integer | What the GC held committed above the live heap: the largest of the last 12 compacting full collections. |
| `heapFit.floorBytes` | top level | integer | Half the configured governed budget: the floor the foreground's ceiling keeps. |
| `heapFit.floorBindingSeconds` | top level | number | How long, in total since the server started, the floor has held the ceiling above the measured line. |
| `heapFit.maintenanceUntrackedBytes` | top level | integer | What background and maintenance work's room deducts now: `untrackedAtLastGen2Bytes` while a hard limit is bound, else `0`. |
| `heapFit.maintenanceRoomBytes` | top level | integer | The room a maintenance grant is tested against now, before what the ledger already holds: the smaller of the ceiling and the line, less the held reserve, the apply reserve, the maintenance reserve and `heapFit.maintenanceUntrackedBytes`. Of the apply and maintenance reserves only the part their pots do not hold is subtracted, and of the held reserve only the part no small write on the ledger holds: a grant a pot serves and a small write the reserve admitted are already on the ledger, so the room rises by what they hold and the free room (this less the ledger) counts each held byte once. |
| `heapOutOfMemoryByComponent` | top level | object | Heap out-of-memory errors since the server started, each counted once, by the engine component that was allocating when it was thrown (not again where an `await` or a catch passed it on) (`other` past 64 names, `unattributed` with none). An out-of-memory error lands on whoever allocates next: this says where the heap ran out, not what filled it. |
| `minimumCeiling.minimumBytes` | top level | integer | The smallest explicit ceiling at which a heavy materialized-query load ran without the process dying, for this server's GC shape (the [sizing guide](../../guides/sizing.md)'s minimum: 1.5 GiB on 16 cores, carried to other core counts by the GC's working room). |
| `minimumCeiling.ceilingBytes` | top level | integer | The ceiling it is judged against: the one in force (`serverMaxBytes`, after a live resize, and capped by the process's cgroup where that is lower — `budget` below, **0.20.0**). |
| `minimumCeiling.ceilingIsExplicit` | top level | boolean | Whether the ceiling is the operator's (`Aouda:Memory:MaxTotalRamBytes`, `--max-memory`, or a live resize, persisted or not) rather than derived from the host. A derived ceiling is never judged; the cgroup's cap (`budget.source` `memory.max` / `memory.high`) leaves it as it was. |
| `minimumCeiling.materializedQueries` | top level | integer | The materialized queries the open databases hold. |
| `minimumCeiling.below` | top level | boolean | `true` when an explicit ceiling is under `minimumBytes` and at least one materialized query is defined. The server then logs a warning at start and at every create of a materialized query; it refuses nothing. |

#### The governed budget follows the runtime's reserve

Under an explicit `MaxTotalRamBytes`, the runtime's own native memory (thread stacks, JIT code, malloc arenas, the GC's bookkeeping)
has a planned share of the ceiling, `T33`. When its measured reserve (the reading's high-water plus slack, the reading behind
`heapHardLimitBytes`) outgrows that share, the excess comes off the heap's limit and, since this change, off the page pool's
governed budget too, so the runtime, the heap and the pool stay inside `MaxTotalRamBytes` together. The budget is cut only after
the excess has held for 30 s (three 10 s ticks), by all of it at once. It comes back 32 MiB every 10 s once the runtime has stayed
lower for 30 s. A cut below what the pool holds makes the server release cached and hot pages down to it, and refuse a page above
it, which the work that asked for it spills or waits for. A derived budget (no `MaxTotalRamBytes`) takes no cut.

```json
{
  "serverMaxBytes": 1073741824,
  "governedBudgetBytes": 592445850,
  "nominalGovernedBudgetBytes": 872415232,
  "runtimeReserveCutBytes": 279969382
}
```

| Field | Where | Type | Meaning |
|---|---|---|---|
| `nominalGovernedBudgetBytes` | top level | integer (bytes) | The governed budget `T3` before anything holds it down: the configured total less `T2`. |
| `runtimeReserveCutBytes` | top level | integer (bytes) | What the runtime's measured reserve holds above `T33`, taken off the governed budget. `0` while the runtime fits its share, before an excess has held 30 s, and under a derived budget. |
| `governedBudgetBytes` | top level | integer (bytes) | The budget in force: at most `nominalGovernedBudgetBytes − runtimeReserveCutBytes`, and at most the heap-fit ceiling (`heapFit.ceilingBytes`, above). |

Both fields are absent from an older server: a missing `runtimeReserveCutBytes` means no cut, and a missing `nominalGovernedBudgetBytes` means the nominal budget is not reported.

#### Grants, the queue and the held reserve (**WorkloadCore S06, 0.3.0**)

Work asks for memory **before it starts**. A request that does not fit waits in its class's queue — first in, first out
within a class; `Interactive`, `Streaming`, `Ingest`, `Background`, `Maintenance` in that order — and is served the moment
memory frees. A client's insert or upsert is admitted this way **before it takes any lock**: one that does not fit waits up
to one sampling tick (10 s), and is then refused with **503 `MEMORY_BUDGET_EXCEEDED`** and a `Retry-After` the queue
estimates (the bytes ahead of it over the rate the queue has been served at, never less than it already waited) — never a
constant. (**WorkloadCore S17, 0.3.0**) The same holds for every other memory refusal — a read growing past its
budget, a write decided under a lock: its `Retry-After` is the queue's estimate for the refused bytes, or 10 s (the
broker's next look, `T6`) before any service rate has been measured or when the refusal has no estimate. None is a
constant 1 s any more. A write that runs under a lock (an update, a write inside a named-query batch) is decided at once and never waits.

The top `max(32 MB, 3 %)` of each database's and the server's budget (at most an eighth of it) is a **held reserve**: small
(≤ 64 KiB, `Aouda:Memory:SmallRequestBytes`) `Interactive` and `Ingest` writes, and any small request on the auth database,
are admitted from it when everything else is full. Nothing else draws on it, so the write and the token refresh that let a
client recover are admitted while the rest waits. A small write the reserve admitted is on the ledger and counted
there once: the room ordinary work is tested against rises by what such writes hold of the reserve, so the work outside the reserve
still has the ceiling less the reserve, and once the rest of memory frees, small writes are admitted up to the ceiling itself.
Before, those bytes were counted against the room and taken off it as reserve at the same time: while they were held, the top of
the ceiling was unusable and a small write could be refused with the reserve's worth of memory free. The largest request that can
ever be admitted is still the ceiling less the whole reserve.

| Field | Where | Type | Meaning |
|---|---|---|---|
| `grants.waiting` | top level | object | Requests waiting for memory now, per class (non-zero only). |
| `grants.queuedBytes` | top level | object | The minimums they wait for, per class. |
| `grants.served` / `grants.timedOut` / `grants.revoked` | top level | integer | Since start: waiters served from the queue; refused after their wait (each a 503 with the queue's `Retry-After`); grants the memory broker took back because the heap was over its line. |
| `grants.serviceRateBytesPerSecond` | top level | number | The rate the queue has been served at recently — what its `Retry-After` estimates divide by. |
| `reserve.bytes` / `reserve.heldBytes` / `reserve.admissions` | top level | integer | The server's held reserve, what small writes hold from it now, and how many were admitted from it since start. |

**Removed** (**WorkloadCore S06, 0.3.0**): `tighteningActive`, `admissionDenials`, `admissionThrottles`,
`heapPressureDenials`, `ceilingCountedByClass`, and per database `elasticCeilingBytes`. A database's `governedCeilingBytes` is
the server's governed budget unless it has a hard cap (a budget it was registered with, or `MaxMemoryShare`);
`nominalShareBytes` is its weighted share, which is now the memory broker's weight — when the server needs memory back, it
is taken first from the database furthest over its share — and no longer a limit.

Two fields **changed meaning**:

- `managedHeapBytes` is the **live heap after the last gen-2 collection** — what that collection traced live, never more than
  the heap less its free space — the one reading memory decisions take, as of the last reconciliation (every 10 s). It used to
  be the heap after the most recent collection of any kind, which counted every object that died since the last gen-2 as
  live. A **background** gen-2's heap less free space also counts everything allocated while it ran, untraced; the traced
  figure leaves that out (**WorkloadCore, 0.3.0**). For a blocking gen-2 the two are equal.
- `untrackedHeadroomBytes` is `managedHeapBytes − ledgerBytes` (never negative): the live heap the ledger does not account
  for. It used to subtract `reservedBytes` only.
- `heapHardLimitBytes` is `T4'`, the managed heap's limit **the server sheds at** (its memory broker
  keeps the heap under lines below it), and `heapPressureRatio` is measured against it. A new field, `runtimeHeapLimitBytes`, is
  the limit the .NET runtime is bound to — where an allocation actually throws — a backstop above `T4'` by the GC's working room
  (inside a container, at most the room the container leaves above the configured total). Before, the two were one number, and
  the heap lived at the runtime's limit.

🔎 **The completeness of the ledger** is `untrackedAtLastGen2Bytes / liveHeapAtLastGen2Bytes`, taken at the collections with
the largest live heap. A large share is worth reporting: it is memory held outside anything the engine can release or refuse.
⚠️ Not `untrackedHeadroomBytes / managedHeapBytes`: that compares the heap at the last gen-2 with the ledger now. Under load
the gen-2 is usually a full collection forced at a peak, while work held its reservations, and seconds later the work has
released them; the difference reads two to three times the real gap (**WorkloadCore, 0.3.0**). Expect a share of
10–20 MB that no reservation can own on any server: the runtime, ASP.NET's caches and pooled buffers.

#### The readings and the budget's source

Three blocks on `GET /api/server/memory`, absent from an older server:

**`reconciliation`** — three readings taken every sampling tick (10 s), each with its tolerance and its breaches since start (a breach
is also logged as a warning, at most one a second):

| Field | Type | Meaning |
|---|---|---|
| `reconciliation.pool` | object | The page pool's own arithmetic: `exact`, `committedBytes`, `usedBytes`, `creditBytes`, `deferredBytes`, `freeBytes`, `quarantinedBytes`, `orphanBytes`, `returningBytes`, `differenceBytes`, `errors` (strings), `breaches`. Tolerance **0**: `differenceBytes` is 0 and `errors` empty, always. |
| `reconciliation.kernel` | object | The kernel's count of the pool's memory against its committed bytes: `method` (`pagemap`, `smaps`, or `weak` where the OS has no per-mapping count — Windows), `committedBytes`, `residentBytes`, `swappedBytes`, `gapBytes`, `toleranceBytes` (one 2 MiB extent), `withinTolerance`, `breaches`. |
| `reconciliation.process` | object | Anonymous RSS against the pool + the GC's resident memory + the runtime's native memory: `method` (`smaps`, or `weak`), `rssAnonBytes`, `poolResidentBytes`, `gcCommittedBytes` (what the runtime counts against its heap limit: the GC's committed bytes and its card, brick and mark tables — reported, not subtracted), `gcResidentBytes` (the GC's resident memory: its regions range and its card, brick and mark tables, read from `smaps` at this sample — the term), `gcRun` (how the GC's memory was found: `reservations` — the GC's regions range and its tables' reservation — or `adjacent`, the unnamed mappings next to a managed object, for a GC without a regions range — or `none`, the reading then `weak`; null when no walk was taken), `runtimeBytes` (read from `smaps` at this sample, every 10 s: `runtimeStacksBytes`, `runtimeCodeBytes`, `runtimeMallocBytes`, `runtimeOtherBytes`), `runtimeHighWaterBytes` (its highest over the last ten minutes — what the heap's limit leaves room for), `unexplainedBytes` (`rssAnonBytes − poolResidentBytes − gcResidentBytes − runtimeBytes`; negative when the terms count more than the process holds; reported, not a breach), `toleranceBytes` (`max(16 MiB, 2 %)` of the configured total), `withinTolerance`, `breaches`. |
| `reconciliation.atUtc` | string | When the readings were taken. |

**`budget`** — the effective total and where it came from ([sizing](../../guides/sizing.md#the-budget-follows-the-cgroup)):

| Field | Type | Meaning |
|---|---|---|
| `budget.effectiveBytes` | integer | The total in force. |
| `budget.operatorBytes` | integer | The configured (or derived) total before the cgroup's cap. |
| `budget.source` | string | `configured`, `derived`, `memory.max` or `memory.high` — what set `effectiveBytes`. |
| `budget.cgroupHeadroomBytes` | integer or null | `max(64 MiB, 5 %)` of the cgroup's limit; null without one. |
| `budget.lastChange` | object or null | `fromBytes`, `toBytes`, `atUtc`, `reason`, `status` (`Applied`, `Pending` while draining, `Rejected` — retried every tick when the cgroup asked). |
| `budget.cgroup` | object or null | The last reading of the process's cgroup v2: `maxBytes`, `highBytes`, `limitBytes` (the lower), `currentBytes`, `fileBytes` (page cache), `unreclaimableBytes`, `eventsHigh`, `eventsMax`, `eventsOom`, `eventsOomKill`, `pressureSomeAvg10`, `atUtc`. Null without a cgroup v2 (or on Windows). |

**`admission`** — every request waiting for memory now and each class's counters since start: the same object as
`GET /api/server/memory/accounts`' `admission` (below).

A page the server's page pool cannot give (an account at its limit, the pool full — its capacity held by pages in use (free pages
of any size are returned to the operating system first, **0.20.0**) — the cgroup's headroom, or the operating system
refusing to commit memory or to map the pool's reservation, as under `vm.overcommit_memory=2`) is
refused **503 `MEMORY_BUDGET_EXCEEDED`** with a `Retry-After`, as every memory refusal is.

#### `GET /api/server/memory/accounts`

The server's memory as a tree of accounts with exact numbers. Server-admin only, like the rest of `/api/server/*`. Every byte the
server's page pool holds belongs to exactly one account and a parent's bytes are the sum of its children's; the reservations and
charges of the parts not yet on pages are accounts too, each saying what its number is (`basis`).

| Field | Type | Meaning |
|---|---|---|
| `configuredBytes` | integer | The configured (or derived) `MaxTotalRamBytes`. |
| `process.rssAnonBytes` / `process.runtimeBytes` / `process.managedCommittedBytes` / `process.heapHardLimitBytes` | integer | The process's anonymous RSS, the runtime's native memory (its high-water), the GC's committed bytes and the heap's hard limit `T4'`. |
| `process.runtimeHeapLimitBytes` | integer | The limit the .NET runtime itself is bound to, where an allocation throws: a backstop above `T4'` by the GC's working room, kept inside the container's limit when one is read. `T4'` is where the server sheds memory; this is where the runtime would stop. Equal to `heapHardLimitBytes` when no limit is bound. |
| `pool` | account | The pool's root and every account below it (below). |
| `reserves` / `databaseReserves` | array / object | The server's reserves and each database's (`name`: `foreground`, `apply`, `maintenance`; `bytes`, `heldBytes`). |
| `admission.waiters` | array | Every request waiting for memory now, in order: `workClass`, `database`, `kind` (`grant`, `admission`), `minimumBytes`, `desiredBytes`, `category`, `sinceUtc`, `waitedMilliseconds`, `place` (1 is the head of its class), `aheadBytes`, `blockedBy` (`root`: the process's room; `ownCap`: its database's cap), `pot` (`maintenance`, `apply` or null). |
| `admission.counters` | array | Per class since start: `waits`, `waitMilliseconds`, `refusals` (waits that ended `503 MEMORY_BUDGET_EXCEEDED`), `waiting`. |
| `reconciliation`, `budget` | object | As on `GET /api/server/memory` (above). `reconciliation` and `process.rssAnonBytes` / `runtimeBytes` / `managedCommittedBytes` are the readings of the last sampling tick (every 10 s), not taken for the request: `reconciliation.atUtc` says when, and `timestamp` less it is their age. A request walks the process's memory map only before the server's first tick (and keeps that reading for the next request), so polling the endpoint faster than the tick costs the server nothing and returns the same readings until the next tick. `process.heapHardLimitBytes` and `process.runtimeHeapLimitBytes` are the limits in force when the response is built. |
| `timestamp` | string | When the tree was read. |
| `residency` | object | (since 0.20.0; ADR 0083 `D-5`) Per database, every table with a [residency declaration](tables.md#residency-per-tier) or bytes on a tier: `table`, `tableId`, `tiers` (below). |

A **tier** of `residency`: `tier` (`hot`, `keyMap`, `keyCache`, `writeBuffer`, or `table` — the whole table's account, its `heldBytes`
the sum of its tiers'; every table with an account has one), `declared` (the declaration, as on the policy; null when none),
`heldBytes`, `minimumBytes` (the pin held), `limitBytes` (the ceiling; null when none) and `peakBytes` — the tier account's, exact —
`floorBytes` and `ceilingBytes` (resolved: a percentage in bytes), `state` — why it is or is not resident: `default` (nothing declared:
the temperature decides), `pinned` (it holds no more than its pin), `pinnedAll`, `withinFloor` (released only after every tier above its
floor), `aboveFloor` (its bytes above the floor or pin go first, by priority then age), `atCeiling` (its next page is refused; the write buffer's: its flush has started),
`refused` (its pin did not fit when last applied, at an open or on a replica: not held) — `lastRelease` (`cost`: `free`, `reload`,
`recompute`; `needBytes`, the need it served; `freedBytes`; `at`), `lastRefusal` (the last pin refused, at its declaration or an apply:
`requestedBytes`, `bindingAccount`, `chargedBytes`, `limitBytes`, `at`), `releasedBytes` and `releasedTimes` since the server opened the
database — what keeping the tier resident would have cost — and `account` (its path).

An **account**: `name`, `path` (`pool/<database>/<name>`), `kind` (`pool`, `database`, `owner`, `operator`), `basis` (`pool` and
`database`: sums; `pages`: an owner's pages, exact — the page cache's `page-cache` account under each database, whose `consumer` is `PageCache`, and the hot tier's `hot-tier` account, whose `consumer` is `HotSegments` (since 0.20.0: no `consumer.HotSegments` sampled account any more), and the write buffer's `write-buffer.<class>` accounts, whose `category` is `HraAppend` and `workClass` the class that wrote the rows (since 0.20.0: every column of the buffer, exact), a running query's `query-state.<n>` account (kind `operator`) and its `query-spill.<n>`, under the read's own `read.<n>` account (kind `owner`, `category` `Transient`, `workClass` the read's class: its reservations and its pages, charged as the larger of the two) — its `group`'s tables, its `distinct`'s set and its join builds, exact, closed when the query ends, and a table's `flush` account (`table.<id>/flush`), whose `category` is `Transient` and `workClass` `Maintenance` (since 0.20.0: the segment a flush that seals cold builds, exact, given back as soon as the cold segment is written; it was on the write buffer's account), and the key read-back's `key-build` account, whose `consumer` is `UnitWorkingMemory` (since 0.20.0: the keys of a segment whose key sidecars are being written or rebuilt, or whose key map is being decoded, exact, empty between builds), and the segment writers' `segment-write` account, whose `consumer` is `UnitWorkingMemory` (since 0.20.0: the fixed-width page buffers of a cold merge, a bulk load's segment writes and an edge or vector flush — the page being built and the pages queued for a parallel write — and a text column's values as UTF-8, what each page is encoded into, a page copied whole from a source segment and the values a copied page's footer or a computed column's fill decodes, exact, given back as each set of pages is written, empty between writes), and a backup's `backup-read` account, whose `consumer` is `UnitWorkingMemory` (since 0.20.0: the 1 MiB read buffer of each file a backup hashes, given back after the file), the `merge-read` account, whose `consumer` is `UnitWorkingMemory` (since 0.20.0: the input pages a cold merge reads that the page cache does not keep, and each input page's fixed-width values and array cells decoded for the merge; a bulk load's merge pass reads onto its own `bulk.merge-read` account under the load's grant instead, or `bulk.merge-read.short` under the database when the grant cannot cover it, closed when the pass ends — a page each input's text column holds while its rows are merged, the others while they are decoded — given back once read), the `page-read` account, whose `consumer` is `UnitWorkingMemory` (since 0.20.0: a page the page cache does not keep, read by a reader that names no account of its own — a scan, the deferred pass, a type change's check, a column rewrite, a derived column's fill, a promotion, a vector export, a nearest-neighbour search, the scrubber's frame check — held while it is decoded, given back after), and the `row-identities` account, whose `consumer` is `UnitWorkingMemory` (since 0.20.0: a flush's row identities, 8 bytes a row flushed, held while the flush runs and, in a restart's replay, until the replay ends); a write's own state — its bound columns, keys, pending rows and log record — is on its `write-buffer.<class>` account while it runs; `grant`: a running unit's granted memory — its minimum and its limit; `lease`: a
reservation by category and class; `consumer`: a sampled charge of a part not yet on pages), `usedBytes`, `creditBytes`, `heldBytes`,
`chargedBytes`, `minimumBytes`, `limitBytes` (null when unbounded), `peakBytes`, `spillBytes`, `subtreeSpillBytes`, `spillPeakBytes`,
`spillLimitBytes` (null when unbounded), `category` and `workClass` (a lease's or a grant's), `consumer` (a consumer's kind), and
`children`.

#### `runtime` — the process's own counters (**IngestAtSpeed S01, 0.1.40**)

Additive. Cumulative since process start, except the two heap figures. Take the difference between
two samples to measure a piece of work in units that do not depend on the host: CPU-seconds per
million rows, bytes allocated per row, share of wall time paused for GC.

| Field | Type | Meaning |
|---|---|---|
| `processCpuSeconds` | number | User + kernel CPU of every thread, garbage collection included. |
| `allocatedBytesTotal` | integer | Managed bytes allocated since start. |
| `gcPauseTotalMs` | number | Total time the runtime paused threads for garbage collection. |
| `gen0Collections` / `gen1Collections` / `gen2Collections` | integer | Collections of each generation since start. |
| `lastGen2LiveBytes` | integer | Live bytes after the most recent gen-2 collection (heap minus fragmentation), or `-1` before the first one. Read when the response is built; `managedHeapBytes` is the same reading as of the last reconciliation (**WorkloadCore, 0.3.0**: before, `managedHeapBytes` counted garbage not yet collected, and under a fast ingest the two differed by gigabytes). |
| `heapSizeBytes` | integer | Heap size as of the most recent collection of any generation. |
| `jitCompiledMethods` | integer | Methods the JIT has compiled since start, every tier and on-stack replacement included (**Lead group 2 review, 0.6.0**). A precompiled (ReadyToRun) method counts when it is recompiled at tier 1. Its difference across a piece of work says whether the process was still compiling: the benchmark's steady reads start where it stops growing. |
| `jitCompilationMs` | number | Time spent in the JIT since start, every thread (**Lead group 2 review, 0.6.0**). |
| `lastGen2` | object | The most recent gen-2 collection as the runtime reports it (**WorkloadCore, 0.3.0**): `index`, `kind` (`Background` or `FullBlocking`), `compacted`, `concurrent`, `heapSizeBytes`, `fragmentedBytes`, `promotedBytes` (what it traced live), `totalCommittedBytes`, `pinnedObjectsCount`, `finalizationPendingCount`, and per generation — 0, 1, 2, the large-object heap, the pinned-object heap — `generationSizeAfterBytes`, `generationFragmentationAfterBytes` and `generationSizeBeforeBytes`. `null` before the first. |
| `mqRebuildScans` | object | What whole-query materialized-query rebuild scans have read, **once per scan**: `scans` (scans that started reading; one scan serves every query rebuilt with it), `rowsStreamed` (source rows the scans streamed, counted as they stream, so a scan that failed or was refused part-way shows what it read), `rowsDecoded` (rows decoded from row groups, added when a scan finishes), and `bySource` — the same per source table, keyed by table name and summed over databases. A query's own `amplification.rebuildSourceRowsScanned` credits a shared scan to every query in it, so the sum over a table's queries is a multiple of what was read; `rowsStreamed` is what was read. `batchBuilds` (in the totals and in each `bySource` entry; **0.20.0**) says whether the batch builds read on the workers they were granted, summed over the builds that finished their fold (a build that fails, is refused for memory or is cancelled part-way adds nothing here; the rows it streamed still count in `rowsStreamed`): `builds`, `workers` (the workers granted, each build's share of the cores), `scanWorkers` (the workers the build's scan fanned out to: fewer when the CPU grant, the memory or a small source allowed fewer), `workersThatRead` (workers that folded at least one row), `morsels` (row groups the workers began), `busiestWorkerMorsels` (each build's busiest worker's, summed: ÷ `morsels` is the busiest worker's share, about 1 ÷ the workers when they share the scan and 1 when one worker read everything) and `readOnOneWorker` (builds whose scan fanned out to two workers or more over two row groups or more and whose every row group one worker read). Counters since process start: take the difference of two readings. |

🔎 All six provenance fields also appear in the `memory` health component's `details` —
`budgetIsDerived`, `budgetSource`, `budgetIsCgroupBounded`, `budgetFractionApplied`,
`budgetAvailabilityClampBound`, `budgetStartupEffectiveBytes`, `budgetIsStillInForce` and
`budgetDerivation` — so an orchestrator can key on them without polling this route. (**WorkloadCore S17, 0.3.0**)
`resourceMode`, `headroomRatio`, `headroomGovernedBytes`, `workingSetHighWaterBytes` and `workingSetSource` are removed from
those details with the resource mode.

#### `POST /api/server/shutdown`

(**StudioControl S15**; the route is older) Asks the server to stop gracefully (the host's stop: databases close, an async backup job is
waited for within the stop timeout). It is what `aouda stop` calls. No body.

**Two gates, both must pass:** the caller needs `manage` on `server` (like the rest of `/api/server/*`), **and** the request must come
from **this machine** — its remote address a loopback address (or, when the server cannot tell, its accepted socket bound to a loopback
address). A request through a reverse proxy on another host, or from another machine, is `403 AUTH_POLICY_DENIED` with the message *The
shutdown route takes requests from this machine only.* and the server keeps running. There is no way to enable it for a remote caller.

**Response:** `202 Accepted`

```json
{ "status": "shutting down" }
```

`202` means the stop was requested, not that the process has ended: the connection may drop while the server finishes. Poll
`GET /health` until it stops answering.

| Status | Code | Condition |
|---|---|---|
| `401` | `AUTH_CREDENTIAL_MISSING` | No credential (when a server auth database exists) |
| `403` | `AUTH_POLICY_DENIED` | The credential does not hold `manage` on `server`, or the caller is not on this machine |

SDK: `client.admin.server.shutdown()` ([TypeScript client](../../clients/typescript.md)).

---

### Admin metrics

The metrics contract Studio and monitoring read (server ADR 0073). Two routes, on the **admin listener** only (the data-plane listener
answers both `404` with no body), under `manage` on `server`, on the control-plane admission lane — a server that sheds its data plane
still answers them.

| Route | What |
|---|---|
| `GET /api/admin/metrics` | every metric, in one answer |
| `GET /api/admin/metrics/history?minutes=&interval=` | a closed set of series for charts |

Refusals: `401 AUTH_CREDENTIAL_MISSING` (and the other credential refusals), `403 AUTH_POLICY_DENIED`, `429 SERVER_AT_CAPACITY`,
`503 SERVER_STARTING` before the databases are open, `503 SETUP_REQUIRED` in setup mode, `400 INVALID_REQUEST` for a history range out of
bounds. `GET /api/admin/metrics/summary`, `GET /api/admin/metrics/{subsystem}`, `GET /api/server/metrics` and
`GET /api/server/databases/{db}/metrics` are gone: they answer `404`. `GET /api/server/memory` stays, a diagnostic (its `walBytesOnDisk`
is the open databases' own logs, summed, and its `walBytesReclaimable` the open databases' own last retention runs, summed: both were the
last database's number).

#### The answer

```json
{
  "timestamp": "2026-11-24T22:40:00.123Z",
  "server": {
    "version": "0.18.0",
    "commit": null,
    "protocolVersion": 4,
    "dataDirectoryFormat": 23,
    "runtime": ".NET 10.0.1",
    "os": "Linux 7.0.0",
    "architecture": "x64",
    "startedAt": "2026-11-24T08:00:00.000Z"
  },
  "metrics": {
    "aouda.wal.size_bytes": {
      "type": "gauge",
      "unit": "bytes",
      "points": [ { "labels": { "database": "app" }, "value": 67108864 } ]
    },
    "aouda.backup.last_success_age_ms": { "type": "gauge", "unit": "ms", "points": [] },
    "aouda.http.request_duration_ms": {
      "type": "histogram",
      "unit": "ms",
      "bounds": [1, 2, 5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000, 30000],
      "points": [
        {
          "labels": { "group": "query", "result": "ok" },
          "count": 3,
          "sum": 41.7,
          "buckets": [0, 1, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0]
        }
      ]
    }
  }
}
```

What a reader can rely on:

- **Every metric the server serves is in every answer**, keyed by its name, with an empty `points` when it has none. A name a reader does
  not know is to be ignored: adding a metric is not a break.
- **`server`** does not change while the process runs. `version` is the release; `commit` is the git commit the server was built from,
  or `null` when its build knew none — a build from a source archive with no git, or an image built locally (`docker build`,
  `docker compose build`), whose context leaves `.git` out. The published image carries its commit: the
  release hands the image's build the commit it was built from (until now the image answered `null`). A build in a git worktree whose
  branch git had packed (`git pack-refs`, which `git gc` runs) also said `null`: the SDK's source-revision lookup misses a packed branch
  in a worktree, and the server's build now asks git itself, so a build in any git checkout is stamped.
- **Unknown is not zero.** A value the server does not know has **no point** (no backup yet, no checkpoint yet, no archive destination,
  no heap limit, no replication). A `0` was measured. A counter whose labels are a closed set sends every combination, zero included,
  unless the table says *sparse*; in a sparse metric an absent combination is zero.
- A point's `labels` has exactly the keys the table names, every value a string; a metric with no labels has one point with `{}`. Values
  are JSON numbers: counts and bytes whole, milliseconds may carry a fraction. A counter can pass 2^53 in a process's life; the server
  writes the exact integer and a JavaScript reader holds it to within a few units.
- `buckets` has one more entry than `bounds`; entry *i* counts the observations in `(bounds[i-1], bounds[i]]`, the last those above the
  last bound. They are **not** cumulative. A quantile is read from the difference of two answers' buckets.
- **The labels are a closed set**, bounded at 287 points plus 59 per listed database. `database` is a database the registry lists now,
  in the registry's spelling, **at most the first 100 by ordinal name** (`aouda.metrics.databases_omitted_count` says how many were left
  out); a dropped database's points are gone with it. `group` is `query`, `write`, `bulk_load`, `graph_vector`, `schema`,
  `materialized`, `realtime`, `auth`, `admin`, `health` or `other`; an HTTP `result` is `ok` (below 400), `refused` (another 4xx),
  `unavailable` (429, 503, 507), `timeout` (408, 504), `error` (another 5xx) or `cancelled` (the client went away, or the response
  broke off after it started; a frame response whose end frame carries an error counts by that frame's status).
- A database that is not open has only its `aouda.database.lifecycle_state` and `aouda.database.open_state` (`0`) points.
- **Resets.** A counter starts at `0` when the process starts and only rises; a different `server.startedAt` means it was reset, and a
  reader takes the new value as the increase. `aouda.wal.appended_bytes_total` is the log's position, which a restart keeps. The *since
  open* counters (the scrubber's, the stall's, the log's syncs) start over when their database opens again: a lower value is a reset.
- **Polling.** The server builds the answer at most once a second and gives every poll within that second the same body. Studio polls
  every 10 s while a monitoring view is open, never faster than 5 s. No rate, ratio or percentile is computed by the server: a rate is
  `(v2 − v1) / (t2 − t1)` over two answers with the same `startedAt`.
- The answer is not a health verdict: that is `GET /health/detailed`.

#### The metrics

| Name | Type | Labels | What it says |
|---|---|---|---|
| `aouda.process.uptime_ms` | gauge | — | since `startedAt` |
| `aouda.process.cpu_ms_total` | counter | — | user and system time |
| `aouda.process.open_files_count` | gauge | — | open handles |
| `aouda.process.open_files_limit_count` | gauge | — | the soft limit; no point where the platform has none |
| `aouda.process.thread_pool_threads_count` | gauge | — | thread-pool threads |
| `aouda.process.thread_pool_queue_count` | gauge | — | work items waiting for a thread |
| `aouda.process.gc_collections_total` | counter | `generation` | collections; a generation counts those of the higher ones, as the runtime does |
| `aouda.process.gc_pause_ms_total` | counter | — | time paused for collections |
| `aouda.process.allocated_bytes_total` | counter | — | managed bytes allocated |
| `aouda.http.requests_total` | counter | `group`, `result` | requests answered, once each, by their final result. *Sparse* |
| `aouda.http.request_duration_ms` | histogram | `group`, `result` | from the first middleware to the end of the response. *Sparse*; never `group=realtime` (a connection's or a parked poll's length is not a latency) |
| `aouda.http.in_flight_count` | gauge | `work_class` | units of foreground work running now: HTTP requests (a WebSocket upgrade not), and for `streaming` also a subscription's dispatch burst, as the foreground monitor counts them |
| `aouda.http.shed_total` | counter | `lane` | refused at the door, `SERVER_AT_CAPACITY` |
| `aouda.auth.rejected_keys_total` | counter | `transport`, `reason` | credentials refused; `reason` is `credential`, `malformed` or `retired_format` |
| `aouda.realtime.connections_count` | gauge | `transport` | open sessions; `websocket` or `longpoll` only. An abandoned long-poll session is removed after `LongPollSessionIdleTimeout` |
| `aouda.realtime.subscriptions_count` | gauge | `database` | live subscriptions |
| `aouda.realtime.slow_consumer_disconnects_total` | counter | — | sessions ended because the client did not keep up (WebSocket and long-poll) |
| `aouda.realtime.events_dropped_total` | counter | — | change events not delivered (the client is told by a gap) |
| `aouda.realtime.gaps_sent_total` | counter | — | gap messages sent |
| `aouda.query.rows_scanned_total` | counter | `tier` | rows the scans looked at after pruning |
| `aouda.query.row_groups_read_total` | counter | — | row groups read |
| `aouda.query.row_groups_pruned_total` | counter | — | row groups skipped by their statistics |
| `aouda.query.segments_pruned_total` | counter | `reason` | segments skipped whole; `statistics` or `partition` |
| `aouda.query.parallel_scans_total` | counter | — | scans that took more than one thread |
| `aouda.query.materialized_routes_total` | counter | `result` | queries the router looked at; `routed` to a result or `missed` |
| `aouda.write.transactions_total` | counter | `result` | `committed` or `aborted`. Counts the transactions a log replay settles when a database opens |
| `aouda.write.transactions_open_count` | gauge | — | begun and not settled |
| `aouda.write.rows_committed_total` | counter | — | rows inserted or updated by committed transactions; not deletes, not bulk loads |
| `aouda.bulk_load.jobs_open_count` | gauge | `database`, `state` | jobs not ended; `acquired`, `appending`, `committing` or `deferred` |
| `aouda.bulk_load.jobs_total` | counter | `result` | HTTP jobs (`:begin`) ended, once each: `committed`, `failed` or `aborted`. A replayed `:begin` of a committed job is not a job |
| `aouda.bulk_load.rows_committed_total` | counter | — | rows a committed load put in segments (embedded and over HTTP) |
| `aouda.bulk_load.appended_bytes_total` | counter | — | decoded bytes accepted from `:append` |
| `aouda.wal.appended_bytes_total` | counter | `database` | the log's position: bytes ever appended (kept over a restart); no `wal` point for a database without a log |
| `aouda.wal.frames_total` | counter | — | frames appended |
| `aouda.wal.group_writes_total` | counter | — | contiguous writes; frames ÷ writes is the group-commit size |
| `aouda.wal.fsyncs_total` | counter | `database` | times the log was made durable: a sync, or a write-through write. At `os` a commit of an `os` table is none (the operating system writes it out); a `strict` table's commit and a segment's seal are one each. Since open |
| `aouda.wal.fsync_ms_total` | counter | `database` | time in those. Since open |
| `aouda.wal.size_bytes` | gauge | `database` | bytes of segment files on disk (preallocated ones included; without durable branches) |
| `aouda.wal.segments_count` | gauge | `database` | segment files |
| `aouda.wal.reclaimable_bytes` | gauge | `database` | bytes below every slot and the redo floor at the last retention run |
| `aouda.wal.fail_stopped_state` | gauge | `database` | `1` when a write or sync failed and the log refuses appends until the database is reopened |
| `aouda.wal.refusals_total` | counter | `reason` | writes refused: `capacity` (`WAL_CAPACITY_EXCEEDED`, one per write) or `disk_full` (one per group write, whatever the number of commits in it) |
| `aouda.wal.corrupt_frames_total` | counter | — | frames a reader stopped at |
| `aouda.wal.slots_count` | gauge | `database` | slots that hold log |
| `aouda.wal.slot_lag_bytes` | gauge | `database` | the log's position minus its lowest slot; no point without slots |
| `aouda.wal.slots_invalidated_total` | counter | — | slots dropped because they held too much log |
| `aouda.wal.archive_lag_bytes` | gauge | `database` | the log's position minus the archived prefix; no point without an archive destination. The unsealed segment always counts |
| `aouda.wal.archive_lag_ms` | gauge | `database` | age of the oldest sealed segment not archived; `0` when none |
| `aouda.wal.archive_last_error_age_ms` | gauge | `database` | since the last failed archive step; no point when none since open |
| `aouda.wal.archived_bytes_total` | counter | — | bytes uploaded |
| `aouda.wal.archive_errors_total` | counter | — | failed archive steps |
| `aouda.checkpoint.age_ms` | gauge | `database` | since the last durable checkpoint; **no point before the first** (the coordinator's own clock starts at open and would read as fresh) |
| `aouda.checkpoint.writes_total` | counter | — | checkpoints written |
| `aouda.checkpoint.failures_total` | counter | — | background and shutdown checkpoints that failed |
| `aouda.backup.last_success_age_ms` | gauge | — | since the last backup set that succeeded on this server, by hand or by the schedule; **kept over a restart**; no point when none is known |
| `aouda.backup.last_failure_age_ms` | gauge | — | since the last one that failed; kept over a restart; no point when none |
| `aouda.backup.last_duration_ms` | gauge | — | how long the last set that succeeded took; kept over a restart |
| `aouda.backup.runs_total` | counter | `result` | sets: `succeeded`, `failed` (one that threw included) or `skipped` (another ran, or the server was not ready) |
| `aouda.backup.uploaded_bytes_total` | counter | — | bytes written to destinations |
| `aouda.backup.restores_total` | counter | `result` | restores: `succeeded` or `failed` |
| `aouda.storage.hot_bytes` | gauge | `database` | resident hot segments |
| `aouda.storage.pinned_hot_bytes` | gauge | `database` | the part a pin keeps resident |
| `aouda.storage.cold_bytes` | gauge | `database` | on-disk bytes of the cold segments registered now (a table whose metadata is not resident is not in it) |
| `aouda.storage.cold_segments_count` | gauge | `database` | those segments |
| `aouda.storage.page_cache_hits_total` | counter | — | pages found |
| `aouda.storage.page_cache_misses_total` | counter | — | pages read |
| `aouda.storage.page_cache_evictions_total` | counter | — | pages dropped |
| `aouda.storage.page_reads_total` | counter | — | pages read from disk |
| `aouda.storage.page_read_bytes_total` | counter | — | bytes of them |
| `aouda.storage.key_filter_probes_total` | counter | `result` | key-filter lookups: `hit` (may hold the key) or `miss` |
| `aouda.storage.demotions_total` | counter | — | segments moved to cold |
| `aouda.storage.promotions_total` | counter | — | segments moved to hot |
| `aouda.storage.disk_free_bytes` | gauge | — | free bytes on the volume the data directory is on; no point when it cannot be read |
| `aouda.maintenance.jobs_running_count` | gauge | `job_class` | background runs now |
| `aouda.maintenance.jobs_queued_count` | gauge | `job_class` | waiting for a slot |
| `aouda.maintenance.jobs_finished_total` | counter | `job_class` | runs that ended, failed ones included (a failure most jobs catch themselves, so there is no `failed` here) |
| `aouda.maintenance.retries_total` | counter | — | flushes and demotions put off after a failure |
| `aouda.maintenance.cold_merge_failures_total` | counter | — | merge cohorts that failed |
| `aouda.memory.rss_bytes` | gauge | — | the process, or its cgroup where there is one |
| `aouda.memory.managed_heap_bytes` | gauge | — | the managed heap |
| `aouda.memory.heap_limit_bytes` | gauge | — | its hard limit; no point when none |
| `aouda.memory.governed_budget_bytes` | gauge | — | the governor's ceiling in force |
| `aouda.memory.ledger_bytes` | gauge | — | leases plus charges: the occupancy |
| `aouda.memory.releasable_bytes` | gauge | — | the part that can be given up |
| `aouda.memory.reserved_bytes` | gauge | `work_class` | leases by who holds them |
| `aouda.memory.charged_bytes` | gauge | `consumer` | charges by what holds them |
| `aouda.memory.untracked_bytes` | gauge | — | what the runtime holds that the ledger does not know |
| `aouda.memory.host_available_bytes` | gauge | — | free on the host; no point before the first sample |
| `aouda.memory.heap_degraded_state` | gauge | — | `1` while the heap has been near its limit for the watchdog's window |
| `aouda.memory.grants_waiting_count` | gauge | `work_class` | requests in the grant queue |
| `aouda.memory.grants_total` | counter | `result` | grant-queue events, not one outcome per request: `served` (from the queue; a grant made on arrival is not counted), `timed_out` (refused after its wait), `revoked` (a grant the broker took back, which was counted when it was made) |
| `aouda.memory.refusals_total` | counter | `work_class` | memory refusals answered `MEMORY_BUDGET_EXCEEDED`, once each, by the class that asked. Not a statement no retry can satisfy (`STATEMENT_TOO_LARGE`, a `400`) |
| `aouda.memory.database_ledger_bytes` | gauge | `database` | a database's part of the ledger |
| `aouda.memory.database_budget_bytes` | gauge | `database` | its ceiling; no point without one |
| `aouda.memory.ingest_stall_state` | gauge | `database` | `1` while writes are being slowed |
| `aouda.memory.ingest_stall_ms_total` | counter | `database` | the waits it decided for writes. Since open |
| `aouda.materialized.queries_count` | gauge | `database`, `state` | `building`, `ready`, `rebuilding` or `error` |
| `aouda.materialized.stale_count` | gauge | `database` | queries whose status is `isStale` |
| `aouda.materialized.lag_ms` | gauge | `database` | **the largest `currentLagMs`** of its queries, the number `S22` puts on their status; `0` when none is behind (on a query's status `0` is "behind for under a millisecond": `stale_count` tells the two apart); no point with no query |
| `aouda.materialized.staleness_ms` | gauge | `database` | the largest `stalenessMs`: the age of the oldest change a result lacks |
| `aouda.materialized.queued_updates_count` | gauge | `database` | incremental updates not applied |
| `aouda.materialized.pending_jobs_count` | gauge | `database` | bulk loads a pass owes |
| ~~`aouda.materialized.spill_bytes`~~, ~~`aouda.materialized.spill_ceiling_bytes`~~ | — | — | **Removed** with the in-memory build whose spill they measured: every rebuild is a batch build ([Materialized queries §2.11b](../../guides/materialized.md#211b-what-a-rebuild-costs-and-what-bounds-it)) |
| `aouda.materialized.updates_dropped_total` | counter | — | updates lost (the query is marked stale) |
| `aouda.materialized.update_errors_total` | counter | — | updates that failed |
| `aouda.materialized.rebuilds_total` | counter | `result` | builds and rebuilds that ended: `completed` or `failed`. A rebuild its caller cancels, which leaves its query as it was, is neither. |
| `aouda.replication.role_state` | gauge | `role` | `1` for this node's role, `0` for the others |
| `aouda.replication.lag_bytes` | gauge | `database` | how far this node is behind the primary it hears; only on a node that is not `primary` or `standalone`; **no point when the primary's position is not known** (`S22`'s rule: unknown is not zero) |
| `aouda.replication.connected_secondaries_count` | gauge | — | streams open; only on a primary |
| `aouda.replication.election_handshakes_total` | counter | — | election-channel connections this node dialed since the start, its heartbeats' and its vote requests', each counted as its dial starts (a failed dial counts too); with one kept connection per peer it stays flat while the members stay up and hear each other, so its rate is the handshakes per second a restart costs; while a member is cut off, each peer dials it again once a heartbeat interval (each failed dial counts), and a kept connection that carried nothing for an election timeout is dialed again (`ELECTION_HEARTBEAT_REDIAL`), so a pause longer than an election timeout costs one dial on each side; `0` on a standalone |
| `aouda.scrubber.passes_total` | counter | `database` | passes completed since open |
| `aouda.scrubber.checked_bytes_total` | counter | `database` | bytes whose checksum was checked, since open |
| `aouda.scrubber.checked_frames_total` | counter | `database` | frames checked, since open |
| `aouda.scrubber.corrupt_frames_count` | gauge | `database` | bad frames found since open, each once; not capped at the 1,024 findings kept |
| `aouda.scrubber.last_pass_age_ms` | gauge | `database` | since the last pass ended; no point before the first (15 min after open) |
| `aouda.scrubber.failed_passes_total` | counter | `database` | passes abandoned, since open |
| `aouda.database.lifecycle_state` | gauge | `database`, `state` | **one point per listed database**, value `1`, its `state`: `creating`, `active`, `dropping` or `quarantined` |
| `aouda.database.open_state` | gauge | `database` | `1` when its engine is open |
| `aouda.database.tables_count` | gauge | `database` | tables in its catalog |
| `aouda.database.requests_total` | counter | `database`, `group` | requests under `/api/databases/{db}/…` by group: `query`, `write`, `bulk_load`, `graph_vector`, `schema` or `materialized`. *Sparse* |
| `aouda.database.request_ms_total` | counter | `database`, `group` | their time. *Sparse* |
| `aouda.database.open_failures_total` | counter | — | opens that failed |
| `aouda.metrics.databases_omitted_count` | gauge | — | databases over D-4's 100 |

#### History

`GET /api/admin/metrics/history` gives a chart its first paint. The server samples every 10 s from the start of the process into a ring of
24 hours, in memory only (a restart empties it). `minutes` is 1–1440 (default 60), `interval` 10–3600 seconds (default 60); a value out of
range is `400 INVALID_REQUEST` naming the parameter and its range. A point of an interval is the **last sample in it**; a counter stays
cumulative. A value the server did not know at that sample is **`null`**, never `0`: `aouda.memory.rss_bytes`
and `aouda.memory.managed_heap_bytes` before the memory governor's first sample, about 10 s after a start (they were written as `0`, so
every chart started at 0 MB). A chart leaves a `null` out.

```json
{
  "startedAt": "2026-11-24T08:00:00.000Z",
  "sampleIntervalMs": 10000,
  "retentionMs": 86400000,
  "timestamps": ["2026-11-24T22:39:50.000Z", "2026-11-24T22:40:00.000Z"],
  "series": [
    { "name": "aouda.http.requests_total", "labels": { "group": "query" }, "values": [1200, 1260] }
  ]
}
```

The series, always: `aouda.http.requests_total` summed over `result` for `group` `query`, `write` and `bulk_load`;
`aouda.query.rows_scanned_total` summed over `tier`; `aouda.storage.page_cache_hits_total`; `aouda.storage.page_cache_misses_total`;
`aouda.memory.rss_bytes`; `aouda.memory.managed_heap_bytes`; `aouda.memory.ledger_bytes`.

In `@aouda/client`: `client.admin.metrics.snapshot()` and `.history(options)`, the catalogue `METRICS` (each metric's type, unit, labels
and sentence), `MetricName`, and the helpers `metricValue`, `metricIncrease` and `metricQuantile`. `Aouda.Client` (C#) has no metrics API.

---
