---
title: "Replication and Clustering"
nav_order: 9
parent: "Guides"
---

# Aouda Functionality: Replication and Cluster Behavior

{: .warning }
**Replication is not supported in any release of Aouda yet.** A replica cannot catch up after a disconnect, keeps streamed rows only in memory, and a primary's election and failover are not proven; run one node per database and protect data with [backups](backup.md). This page describes the code as it stands.

A replica receives only the WAL frames the primary broadcasts while it is connected: frames written while it is
disconnected — a network blip, a replica restart, the time a checkpoint takes to transfer — are never sent to it, so it
misses those writes. Run single-node (`ReplicationMode: DoNotReplicate`, see [Single-Node Deployment](single-node-deployment.md)).

Document status: Approved baseline
Primary owner: Aouda maintainers
Last updated: 2026-05-22

Coverage phases: P4, P6, P7
Primary task folders: `docs/tasks/P4/`, `docs/tasks/P6/`, `docs/tasks/P7/`
Primary ADRs: `docs/decisions/0010-cluster-membership-replication.md`, `docs/decisions/0016-wal-lifecycle-management.md`
Related functionality docs: `docs/dev/Functionality-Overview.md`, `docs/dev/Functionality-Write-Path-Durability.md`, `docs/dev/Functionality-Backup-And-Restore.md`

## Start Here

If your question is "How do I use replication and clustering now?", start with:
- `2.3 Defaults and zero-config behavior`
- `2.10 Configuration and settings reference`
- `2.10.1 Minimal cluster setup quickstart`
- `2.11 API and CLI coverage reference`

If your question is "What is implemented vs missing?", jump to:
- `2.4 Availability status`
- `2.5 Phase coverage matrix`
- `2.6 Capability coverage matrix`
- `2.11 API and CLI coverage reference` (including missing API matrix)
- `2.15 Verification ledger`
- `2.16 Test coverage matrix`

---

## 2.1 Why this functionality exists

The replication and clustering code is the groundwork for read scaling and stronger durability options without changing the core write path model. None of it is supported yet (see the note at the top of this page).

- Problem the code is aimed at:
  - Scale reads to secondaries and hidden replicas.
  - Choose durability guarantees (`w:1`, `w:majority`, `w:all`) per workload.
- Mechanisms in the code:
  - Heartbeat/election and role transition behavior (not proven).
  - Explicit node roles (`Primary`, `Secondary`, `Hidden`, `Backup`, `Arbiter`, `Standalone`) with safety guards.
  - Observable replication health, lag, topology, and subscription coverage through admin APIs.
- Scope boundaries:
  - This doc covers replica set behavior, WAL streaming, leader election, read preferences, per-database/per-table replication routing, and write concern.
  - This doc does not claim cloud control plane orchestration, dynamic membership reconfiguration, mTLS transport auth, or full client-side smart replica routing as shipped.

## 2.2 Discovery and navigation map

### Question -> section map

| If you need to know... | Go to section |
|---|---|
| What happens with no replica set config? | `2.3 Defaults and zero-config behavior` |
| Which replication pieces are shipped today? | `2.4 Availability status` |
| Which phases delivered what? | `2.5 Phase coverage matrix` |
| Which capabilities are complete vs partial? | `2.6 Capability coverage matrix` |
| How runtime flow works internally | `2.8 How Aouda implements it` |
| Full replication config and defaults | `2.10 Configuration and settings reference` |
| How to stand up a working replica set | `2.10.1 Minimal cluster setup quickstart` |
| .NET / TypeScript / HTTP surface and gaps | `2.11 API and CLI coverage reference` |
| How to roll out safely in production | `2.12 Scenario playbooks` |
| What to monitor and tune | `2.13 Operations and observability` |
| How to debug failures quickly | `2.14 Troubleshooting by symptom` |

### Role-based map

| Role | Start with |
|---|---|
| App developer | `2.11 API and CLI coverage reference`, `2.12 Scenario playbooks` |
| Operator/SRE | `2.10 Configuration and settings reference`, `2.13 Operations and observability`, `2.14 Troubleshooting by symptom` |
| SDK maintainer | `2.11 API and CLI coverage reference`, `2.17 Testing gaps and proposed tests`, `2.18 Known gaps and undone work` |
| Engine contributor | `2.5 Phase coverage matrix`, `2.8 How Aouda implements it`, `2.16 Test coverage matrix`, `2.19 References` |

### Source map

- Task/report evidence:
  - `docs/tasks/P4/P4-EpicE-Task0-ClusterFoundation-Report.md`
  - `docs/tasks/P4/P4-EpicE-Task1-WalStreamingProtocol-Report.md`
  - `docs/tasks/P4/P4-EpicE-Task2-CheckpointSync-Report.md`
  - `docs/tasks/P4/P4-EpicE-Task3-ReplicaStateMachine-Report.md`
  - `docs/tasks/P4/P4-EpicE-Task4-HeartbeatLeaderElection-Report.md`
  - `docs/tasks/P4/P4-EpicE-Task5-WorkloadSpecializedReplicas-Report.md`
  - `docs/tasks/P4/P4-EpicE-Task6-HiddenReplicasReadPreferences-Report.md`
  - `docs/tasks/P4/P4-EpicI-Task4-ReplicationIntegration-Report.md`
  - `docs/tasks/P6/P6-EpicE-Task1-PerDatabaseWalReplication-Report.md`
  - `docs/tasks/P6/P6-EpicE-Task2-ClusterTopologyDatabaseAwareness-Report.md`
  - `docs/tasks/P6/P6-EpicE-Task3-WriteConcernSynchronousReplication-Report.md`
  - `docs/tasks/P6/P6-EpicE-Task4-PerTableReplicationRouting-Report.md`
  - `docs/tasks/P7/P7-Task7-ReplicationScenarios-Report.md`
- Core code:
  - `src/Aouda.Engine.Replication/`
  - `src/Aouda.Server/Startup/ReplicationHostedService.cs`
  - `src/Aouda.Server/Controllers/ReplicationController.cs`
  - `src/Aouda.Server/Controllers/QueryController.cs`
  - `src/Aouda.Server/Controllers/TablesController.cs`
  - `src/Aouda.Server/Services/WriteConcernService.cs`
  - `src/Aouda.Server/Middleware/WriteGuardFilter.cs`
  - `src/Aouda.Engine.Wal/Slots/`
- Client and protocol surfaces:
  - `src/Aouda.Client/AoudaClient.cs`
  - `src/Aouda.Client/RemoteTableQuery.cs`
  - `src/Aouda.Protocol/Messages.cs`
  - `src/Aouda.Protocol/ProtocolConstants.cs`
  - `../aouda-client-ts/src/admin/replication.ts`
  - `../aouda-client-ts/src/admin/replication-types.ts`
- Test evidence:
  - `tests/Aouda.Engine.Replication.Tests/`
  - `tests/Aouda.Server.Tests/ReplicationIntegrationTests.cs`
  - `tests/Aouda.Server.Tests/QueryReadPreferenceTests.cs`
  - `tests/Aouda.Server.Tests/HiddenReplicaQueryTests.cs`
  - `tests/Aouda.Server.Tests/ReplicationControllerTests.cs`
  - `../aouda-client-ts/tests/admin.test.ts`

## 2.3 Defaults and zero-config behavior

If you do nothing:

- Server runs as `Standalone` (`Aouda:ReplicaSet` unset).
- No cross-node replication traffic is started.
- Query reads are accepted locally; read preference is effectively ignored in standalone mode.
- Database replication mode defaults to `Replicate` (relevant only when clustering is enabled).
- Database write concern defaults to `One` with timeout policy present but unused for `w:1`.

| Setting / behavior | Default | Practical impact |
|---|---|---|
| `Aouda:ReplicaSet` | `null` | Server starts in `Standalone` role |
| `ReplicaSet.HeartbeatIntervalMs` | `2000` | Heartbeats every 2s when clustered |
| `ReplicaSet.ElectionTimeoutMs` | `10000` | Primary failure detection threshold |
| `ReplicaSet.ReplicationPort` | `5433` | WAL streaming port; election uses `+1` offset. (**Replication-Build-2, next train**) The election port speaks election protocol 2: each message carries its length, the magic `ELCT`, version 2 and the set's name and members hash; a peer of the previous protocol is refused (`ELECTION_PROTOCOL_REFUSED`), one of another set dropped (`REPLICA_SET_MISMATCH`), and heartbeats go over one kept mutual-TLS connection per peer |
| `NodeConfig.Priority` | `5` | Eligible default election weight |
| `NodeConfig.Hidden` | `false` | Node is visible/read-candidate unless role says otherwise |
| `NodeConfig.Backup` | `false` | No backup-node behavior unless explicitly set |
| `NodeConfig.TemperatureProfile` | `Balanced` | Neutral hot/cold hinting (**Replication-Build-2, next train**) Removed (nothing read it): refused at start, `SETTING_REMOVED`. |
| `NodeConfig.Subscriptions` | empty list | Subscribe to all databases and all tables (**Replication-Build-1, next train**) No longer true: removed — `Aouda:ReplicaSet:ThisNode:Subscriptions` refuses the start (`SETTING_REMOVED`); a member replicates every `Replicate` database whole. |
| `ArchiveConfig.Enabled` | `false` | No standalone archive mode unless enabled |
| `Databases:{db}:ReplicationMode` | `Replicate` | DB participates in replication by default |
| `Databases:{db}:WriteConcern` | `One` | No ACK wait on writes by default |
| `Databases:{db}:WriteConcernTimeoutMs` | `5000` | Timeout used when concern > `One` |
| `Databases:{db}:OnWriteConcernTimeout` | `DegradeAndLog` | Timeout degrades by default when concern > `One` — (**w:majority by membership, next train**) no longer true: unset, it is `Fail` on a replica-set member and `DegradeAndLog` on a standalone |
| Query read preference | `Primary` | Query parameter/header defaults to primary semantics |
| Health threshold `ReplicationLagDegradedBytes` | `10000000` | Degraded health threshold for a database's replication lag, in bytes of the log |
| Health threshold `ReplicationLagUnhealthyBytes` | `60000000` | Unhealthy health threshold for a database's replication lag, in bytes |

## 2.4 Availability status (implementation honesty)

### Available now

- Replica set foundation and role model:
  - `Standalone`, `Primary`, `Secondary`, `Hidden`, `Backup`, `Arbiter`.
  - Role-aware write blocking and fencing-token validation for write endpoints. (**BL-1442, next train**) No longer true: the fencing token is deleted; the term fences writes at each database's log.
- WAL streaming and catch-up:
  - Streaming protocol with CRC over mutual TLS (no HMAC: **BL-1546, next train**), **version 7** (6 since 0.16.0, the v4 message layouts since
    **BL-980, 0.4.0**). A replica and its primary speak one version: a primary closes a handshake of any other version without a
    response and logs one warning naming both (`Refusing a replication handshake of protocol version 6 from <endpoint>: this
    primary speaks version 7 only`). There is no rolling upgrade — run every node on the same build.
  - A replica **skips** a definition change in the stream — a materialized query's create, coalescing
    window or drop, a named query's or named mutation's put, drop, freshness budget or deprecation — by name, and applies nothing
    of it. Its materialized queries, named queries and named mutations are the ones its checkpoint brought: one created, changed or
    dropped on the primary after the replica bootstrapped is not on the replica (BL-2022). The result tables' rows still replicate.
    (**Replication-Build-1, next train**) No longer true: a materialized query's create and drop reach a replica at their place in the log, and the replica maintains the query's result itself, from the rows it replicates — the primary's result rows are not
    applied on a replica, and a replica writes nothing to its log doing so.
  - (**BL-980, 0.4.0**) A replica **refuses** what it cannot apply instead of skipping it: a catalog-DDL frame with an
    unknown opcode or payload version, a DDL record that does not decode, or a frame of the retired page-append family (no
    current build writes one) fails the apply with an error naming it. A skipped DDL is a catalog that silently differs from the
    log. Tables a replica registers from the log carry their real `createdAt` / `lastModifiedAt`.
  - Checkpoint transfer bootstrap for too-far-behind replicas.
  - Replica state machine applying WAL frames with transaction ordering safeguards.
  - (**Durability-1, next train**) A replica's write buffer follows a replicated column change — a column's type or
    nullability, an added or dropped column, a primary-key change — by the rule a point-in-time restore's replay follows, so the
    replica reads what its primary reads (a key only a widened key type holds, a null, an added column's value); a replicated
    key-column type change also rebuilds the replica's own key indexes, and a column rename reaches its buffer. A replica
    started from a checkpoint image reads what the primary sends after the image: its state machine starts from the catalog the
    image carries (and a restarted replica knows the tables created or changed since), and its buffer numbers rows after the
    image's segments. A replicated keyed delete or update of a row the image brought reaches the image's segments too; because
    the image is written while the primary takes writes, the delete waits until the stream has passed the image's rows (a
    table that receives no row after the image applies it at its next row, and a bulk-loaded copy is not marked: **BL-1951**).
- Election and failover mechanics:
  - Heartbeat protocol and failure detection. (**BL-980, 0.4.0**) An election heartbeat must carry its profile, hints,
    hidden flag and per-database fields; one missing any of them is not accepted. (**Replication-Build-2, next train**) Election protocol 2: a heartbeat carries
    the sender's role, flags, priority, lease generation and its databases' roots (last term, end) — no profile, no hints, no timestamp
    (silence is measured on the receiver's clock) — and one that does not decode, names another set or claims another member is dropped
    before anything reads it.
  - Priority-based election with quorum and fencing token step-down. (**BL-1442, next train**) The fencing token is deleted: the term is the one fence.
  - Role transition wiring in server startup service.
- Routing controls:
  - Query endpoint supports `readPreference` query parameter and `X-Read-Preference` header.
  - Hidden replica behavior enforced (`421 Misdirected Request` when preference cannot be served).
  - Topology endpoint exposes `ReadCandidates` and hidden flags.
- Per-database and per-table replication:
  - Per-database broadcasters, subscriptions, and per-database ACKs. (**Replication-Build-1, next train**) No longer true: the stream is protocol 8 — the primary reads each database's log from disk for each member (no broadcaster), there are no subscriptions, and a replica that is too far behind is sent to bootstrap (not `TooFarBehind`).
  - Per-table subscription filtering (`All`, `Include`, `Exclude`) with coverage endpoint. (**Replication-Build-1, next train**) No longer true: replication is per database only (its `replicationMode`); per-table filtering, the table option `EnableReplication` and `GET /admin/replication/coverage` (now `404`) are removed. A table that must stay on one node goes in a `DoNotReplicate` database. (**Replication-Build-2, next train**) Every table of a replicated database replicates — a table without a primary key (the default), one with a `Recent`/`BestEffort` key and an edge table included; nothing is refused for its key.
  - Per-database lag tracking in status/topology and health checks.
  - (**Lead S26, 0.6.0**) Only tables at durability `strict` or `os` replicate: a table at `unlogged` or `memory` writes no
    WAL frames, so a replica receives none of its inserts, and asking for per-table replication on one is refused. The level is (**Replication-Build-1, next train**) (The per-table option itself is removed.)
    the primary's promise to the writer; see [durability levels](write-durability.md#durability-levels-lead-s26-060).
- Write concern:
  - Database-level defaults + table-level durability overrides + per-request override.
  - `w:1`, `w:majority`, `w:all` with timeout behavior (`Fail`, `Degrade`, `DegradeAndLog`).
  - `writeConcernStatus` surfaced in write responses when concern > `w:1`.
- WAL retention integration:
  - Replication slot creation/update on stream connections and ACKs. (**Replication-Build-1, next train**) One slot per member in each database, named `replica-<node id>` (the member's node id, 32 hex), created at the member's durable end and advanced by its acknowledgements only.
  - Slot reconnect behavior preserves slots across disconnect/reconnect.

### Planned / proposed

- Dynamic cluster membership changes without restart.
- Cloud control plane orchestration (layered model in ADR, not server-shipped).
- Temperature-aware read routing as end-to-end server/client behavior.
- Client-side topology caching and automated replica routing decisions.
- Explicit named-replica targeting (`Specific`) from ADR intent.

### Reserved / not yet wired

- Catch-up from the primary's WAL files: a replica receives frames broadcast while it is connected, so frames written while it is
  disconnected — including during a checkpoint transfer — are not sent to it (**BL-839**). This is why replication is not
  supported (see the note at the top of this page). Streamed rows are held in memory on the
  replica and are not re-applied after a replica restart (**BL-839**).
- ⚠️ (**Lead S20, 0.6.0**) **Bulk loads are not yet replicated** (**BL-1116**): no server wires a replica's side of a bulk load
  (the coordinator, the segment fetch, the registration), so a replica does not receive a load's segments when it commits. Its
  tokens stop below the load (a read presenting one waits, then answers `TOKEN_UNSATISFIED` / `TOKEN_FETCH_PRIMARY`), and the rows
  reach it only with a checkpoint re-bootstrap. Load into the primary and read loaded rows there. See
  [Bulk load](bulk-load.md).
- Public admin API for WAL slot inspection/listing (proposed in task follow-up notes).
- Per-replica slot-lag metrics endpoint (proposed in task follow-up notes).
- TS/.NET first-class write concern request API (protocol field exists; SDK convenience surface incomplete).
- TS read preference query API (no equivalent to `.WithReadPreference()`).
- Lag-threshold input path for `SecondaryWithMaxLag` at query endpoint (enum exists, but endpoint currently only parses preference string).

## 2.5 Phase coverage matrix

| Phase | Tasks/Reports | Delivered capability | Undone/deferred | Backlog link |
|---|---|---|---|---|
| P4 (Epic E) | Task0-Task6 reports | Cluster config/roles, write guard, WAL streaming, checkpoint sync, replica state machine, election/fencing, hidden/read preferences, temperature hints in heartbeat/topology | Dynamic membership, mTLS, cloud plane, temperature-aware routing remain deferred | ADR 0010 + task-level deferred sections |
| P4 (Epic I) | Task1/3/4/5 reports | Slot infrastructure, retention worker, replication slot integration, backup/system slot updates | Archive worker task not covered here; slot admin/lag endpoints not shipped | `docs/tasks/P4/P4-EpicI-Task4-ReplicationIntegration-Report.md` follow-up notes |
| P6 (Epic E) | Task1-Task4 reports | Per-database WAL replication, topology DB awareness, write concern, per-table subscriptions + coverage API | Full per-db checkpoint transfer deferred; client API parity for write concern/subscriptions deferred | Task reports (deferred sections) |
| P7 | `P7-Task7-ReplicationScenarios-Report.md` | Harness-level replication scenario framework (`ReplicationServerGroup`, `ReplicationVerifier`) | Scenarios still skip in harness flow due test setup assumptions and stale capability assumptions | `docs/BACKLOG.md` BL-024 (stale relative to current server capabilities) |

## 2.6 Capability coverage matrix

| Capability | Implemented | Partial | Missing | Primary evidence | Notes |
|---|---|---|---|---|---|
| Replica set roles and write gating | Yes | No | No | P4 E0 report + `WriteGuardFilter` + server tests | Secondary/hidden/backup reject writes |
| Heartbeat, election, fencing failover loop | Exists in code; not supported | No | No | P4 E4 report + election tests | Election port is replication port + 1; not proven end to end |
| WAL stream replication (steady-state) | Yes | No | No | P4 E1 report + streaming tests | CRC + ACK paths, over mutual TLS 1.3 (**BL-1546, next train**) |
| Too-far-behind checkpoint bootstrap | Yes | Yes | No | P4 E2 report + checkpoint tests; `ReplicaCheckpointBootstrapTests` (two nodes) | Every open database, per-database positions (**BL-763, 0.3.0**) |
| Replica WAL replay into storage/catalog | Yes | No | No | P4 E3 report + replica state machine code/tests | Includes DDL and Tx frame handling |
| Hidden replica read preference behavior | Yes | No | No | P4 E6 report + `HiddenReplicaQueryTests` | Non-hidden cannot serve `Hidden` preference |
| Per-database replication subscriptions | Yes | No | No | P6 E1 report + multi-db tests | Protocol version 7 only; a handshake of another version is closed unanswered |
| Per-table subscription routing | Yes | No | No | P6 E4 report + table filter tests | O(1) table-id filtering at server (**Replication-Build-1, next train**) Removed: replication is per database. |
| Per-database lag/topology visibility | Yes | No | No | P6 E2 report + admin endpoints | Status + topology + health check |
| Write concern wait/degrade/fail behavior | Yes | No | No | P6 E3 report + tracker/service tests | Hierarchy: request -> table -> DB |
| SDK read preference parity (.NET + TS) | No | Yes | No | `.NET` `RemoteTableQuery.WithReadPreference`, TS no equivalent | TS gap |
| SDK write concern request parity (.NET + TS) | No | Yes | No | Protocol field exists, SDK APIs do not expose typed option | Raw HTTP workaround |
| Slot observability API | No | No | Yes | P4 I4 report follow-up items | No `/admin/replication/slots` endpoint |
| Full process-level failover E2E scenarios | No | Yes | No | P7 Task7 report + BL-024 | Harness exists; server-process scenario remains incomplete, so failover is not proven |

## 2.7 Core concepts and mental model

- Replica set:
  - A statically configured member list plus local `ThisNode` behavior.
- Server role:
  - Runtime state (`Primary`/`Secondary`/etc.) that determines write acceptance and read eligibility.
- WAL replication:
  - Aouda replicates WAL frames, not reconstructed table state snapshots.
- Fencing token:
  - Monotonic token used to prevent stale-primary writes in split-brain-like conditions. (**BL-1442, next train**) Deleted: the election term is the one fence, reported as `term` in `/admin/replication/status`.
- Read preference:
  - Query-time routing intent (`Primary`, `Secondary`, `Hidden`, etc.) validated by serving node role.
- Write concern:
  - Write durability target based on secondary ACK counts (`One`, `Majority`, `All`). (**w:majority by membership, next train**) Counted by membership — ⌊N/2⌋ + 1 voting members among the data-bearing ones, never the connected replicas; refused on an `os` database (**BL-1167, next train**).
- Database subscriptions:
  - Secondary can choose which databases and tables it receives. (**Replication-Build-1, next train**) No longer true: a member receives every `Replicate` database whole; `_settings` and every `DoNotReplicate` database are node-local. A database's drop is the last frame of its log, followed by every member; a database's `replicationMode` cannot change on a member (`REPLICATION_MODE_CHANGE_REFUSED`).
- Replication slots:
  - Retention cursors that keep WAL segments until consumers have acknowledged positions.

Invariants:

- Non-primary roles do not accept writes (`RequireWritePermission`).
- Hidden members do not serve default reads; they require explicit `Hidden` preference.
- `w:1` does not register pending tracker waits.
- ACK position updates advance slot positions; disconnect does not auto-delete replication slots. (**Replication-Build-1, next train**) The slot is the member's (`replica-<node id>`), one per member and database.
- **A primary and its replicas run the same build** (**architecture review, 0.3.0**). A replica checkpoint now
  carries each segment's footer and its deletion masks — a new checkpoint file type, `DeletionMask`, which an older
  build does not know — and the two builds cannot read each other's segments. Upgrade every
  member together; a 0.2.x replica set moves by export and reload ([Storage — upgrading from 0.2.x](storage.md#27-core-concepts-and-mental-model)).
- In standalone mode, read preference checks are bypassed by design.

## 2.8 How Aouda implements it

High-level architecture path:

1. Server startup (`ReplicationHostedService`) decides initial role from `ReplicaSetConfig`.
2. Election subsystem (`ClusterHeartbeat`, `ElectionManager`, `FailureDetector`, `FencingGuard`) starts for clustered nodes.
3. Primary nodes create per-database WAL broadcasters and run `WalStreamServer`. (**Replication-Build-1, next train**) No longer true: no broadcasters; `WalStreamServer` reads each database's log from disk (protocol 8).
4. Secondary/hidden/backup nodes start `WalStreamClient` and apply received frames through `ReplicaStateMachine`.
5. Query and write endpoints consult `ReplicationState` for role/read/write rules.
6. Slot integration updates retention positions from ACK flow, linking replication to WAL lifecycle.

Key implementation anchors:

- Replication core:
  - `src/Aouda.Engine.Replication/ReplicationState.cs`
  - `src/Aouda.Engine.Replication/Streaming/WalStreamServer.cs`
  - `src/Aouda.Engine.Replication/Streaming/WalStreamClient.cs`
  - `src/Aouda.Engine.Replication/Replay/ReplicaStateMachine.cs`
  - `src/Aouda.Engine.Replication/Election/`
- Server orchestration:
  - `src/Aouda.Server/Startup/ReplicationHostedService.cs`
  - `src/Aouda.Server/Controllers/ReplicationController.cs`
  - `src/Aouda.Server/Controllers/QueryController.cs`
  - `src/Aouda.Server/Controllers/TablesController.cs`
- Durability and retention:
  - `src/Aouda.Server/Services/WriteConcernService.cs`
  - `src/Aouda.Engine.Replication/Streaming/PendingWriteTracker.cs`
  - `src/Aouda.Engine.Wal/Slots/WalSlotManager.cs`

## 2.8.1 Critical path walk-throughs (implementation-level)

### Walk-through A: Secondary bootstrap when too far behind

1. Entry point:
   - Secondary `WalStreamClient` handshake to primary `WalStreamServer`.
2. Key decisions:
   - Server compares requested position with minimum streamable WAL position.
   - If too far behind, server responds with `TooFarBehind`. (**Replication-Build-1, next train**) No longer true: a database whose position is not retained is answered bootstrap.
3. State mutations and persistence:
   - Secondary requests checkpoint transfer. The primary writes an **image** of every open database — its catalog (tables with
     their keys, partitioning and policy, and every catalogued segment) and exactly the files of those segments, after flushing
     every buffered row — and serves it; the image is deleted when the transfer ends (**BL-763, 0.3.0**).
   - `CheckpointApplier` verifies every CRC, then, database by database, closes the database's engine, replaces its directory
     with the image's and opens it again (registering a database the secondary did not have).
   - Secondary reconnects; each database continues streaming from **its own** position in the checkpoint. Every write
     acknowledged before the checkpoint began is on the secondary; frames written during the transfer are not (**BL-839**).
   - ⚠️ Primary and secondaries must run the same version: the checkpoint manifest carries each database's position, and
     the stream speaks one protocol version (7).
4. Observability:
   - Checkpoint transfer logs and replication lag position transitions.
5. Proving tests:
   - `CheckpointTransferTests`
   - `CheckpointProtocolTests`

### Walk-through B: Primary write with `w:majority`

1. Entry point:
   - HTTP write endpoint in `TablesController` (`insert/update/delete`) with optional `writeConcern`.
2. Key decisions:
   - Resolve effective concern in `WriteConcernService` using precedence:
     - per-request override -> table durability -> database options -> `One`.
   - If concern is `One` or WAL position invalid, skip wait.
3. State mutations and persistence:
   - Engine commit writes WAL and returns WAL position.
   - Pending write is registered in `PendingWriteTracker`.
   - ACKs from secondaries flow through `WalStreamServer.ReadAcks*` and notify tracker.
   - Tracker resolves success, degradation, or throws timeout exception.
4. Observability:
   - `WriteConcernWaitsTotal`, `WriteConcernSuccessful`, `WriteConcernTimeouts`, `WriteConcernDegradations`.
5. Proving tests:
   - `PendingWriteTrackerTests`
   - `WriteConcernServiceTests`
   - `WriteConcernConfigTests`

### Walk-through C: Query with read preference on hidden node

1. Entry point:
   - `POST /api/databases/{db}/query` with `readPreference` query param or `X-Read-Preference` header.
2. Key decisions:
   - Query parameter wins over header.
   - Server computes `isHidden` from `ReplicaSet.ThisNode.Hidden`.
   - `ReadPreferenceExtensions.CanServe` validates `(preference, role, hidden)`.
3. State mutations and persistence:
   - No replication state mutation on this path; request is either rejected (`421`) or executed.
4. Observability:
   - Error payload includes role and hidden state for misdirected requests.
   - Response headers include serving metadata (`X-Served-By`, `X-Server-Role`).
5. Proving tests:
   - `QueryReadPreferenceTests`
   - `HiddenReplicaQueryTests`

### Walk-through D: Admin topology and coverage inspection (**Replication-Build-1, next train**) `GET /admin/replication/coverage` is removed (`404`); topology and status no longer carry subscriptions.

1. Entry point:
   - `GET /admin/replication/topology` and `GET /admin/replication/coverage`.
2. Key decisions:
   - Standalone mode returns single-member topology with no primary.
   - Cluster mode combines static config with heartbeat/stream runtime state.
   - Coverage computes per-table subscribers and warns on replicated tables with zero subscribers.
3. State mutations and persistence:
   - Read-only path; snapshots derived from `ReplicationState`, `ClusterHeartbeatAccessor`, and `ReplicationStreamAccessor`.
4. Observability:
   - Topology includes read candidates, hidden flags, per-database positions, and subscriptions.
5. Proving tests:
   - `ReplicationControllerTests`
   - `ReplicationIntegrationTests`

## 2.9 Why Aouda is different (differentiators)

| Capability question | Typical systems | Aouda approach | User impact |
|---|---|---|---|
| How is replication state transferred? | Mix of snapshot/state shipping and log paths | WAL-first replication model plus checkpoint bootstrap fallback | Clearer durability model and predictable catch-up path |
| Can workload-specialized replicas be represented directly? | Usually external routing metadata only | `TemperatureProfile` and `HotTableHints` embedded in node config + heartbeat/topology (**Replication-Build-2, next train**) Removed: nothing read them | Better placement signals for future smart routing |
| Are subscriptions coarse or fine-grained? | Often DB-level only | Per-database + per-table filtering in the (v4) handshake and coverage API | Reduce replica traffic and tailor read replicas |
| Is write concern integrated with server config hierarchy? | Often request-only or static-only | Request -> table -> database hierarchy with timeout behavior and explicit status response | Stronger durability control per workload without full cluster-wide defaults |
| Is replication observability first-class? | External tooling required for many details | Built-in `status`, `topology`, `coverage`, health thresholds, and counters | Faster diagnosis and safer operations |

## 2.10 Configuration and settings reference (complete surface)

{: .note }
**Precedence and restart:** [Server configuration](server-configuration.md). Keys below bind at **startup** from code defaults, optional `appsettings.json`, `AOUDA_*` env vars, or CLI flags (CLI wins). After API cluster join, `{DataPath}/cluster-state.json` overrides static `Aouda:ReplicaSet` on restart. (**Replication-Build-2, next train**) No longer: membership is static — `Aouda:ReplicaSet`, identical on every member; the join and leave routes and `--join` are removed, and a saved cluster record is not read.

| Setting | Type | Default | Allowed values | Where set | Notes |
|---|---|---|---|---|---|
| `Aouda:ReplicaSet:Name` | string | `""` | non-empty for cluster mode | appsettings/env | Empty/null means standalone |
| `Aouda:ReplicaSet:Members` | string[] | `[]` | `host:port` entries | appsettings/env | Static membership list. Each member on its own host: two members on one host are refused, `SETTING_INVALID` (a certificate names a host; **BL-1546, next train**) |
| `Aouda:ReplicaSet:ThisNode:ServerId` | Guid? | `null` | valid GUID | appsettings/env | Auto-generated if unset |
| `Aouda:ReplicaSet:ThisNode:Address` | string? | `null` | `host:port` | appsettings/env | Should match member list entry (**Replication-Build-2, next train**) Must be one of `Members`, written as `Members` writes it (case included): otherwise the start is refused, `SETTING_INVALID` at `Aouda:ReplicaSet:ThisNode:Address` |
| `Aouda:ReplicaSet:TieBreaker:Lease:Uri` | string | none | `s3://<bucket>/<key>` | appsettings/env | (**Replication-Build-2, next train**) The set's tie-breaker is a lease object in an S3-compatible store ([form 3](#the-lease-in-an-s3-compatible-store-form-3)); identical on both data members; only with exactly two data-bearing members and no arbiter (`SETTING_INVALID` otherwise). The lease of generation `g` is the object `<key>.g<g>` |
| `Aouda:ReplicaSet:TieBreaker:Lease:S3:{Region, ServiceUrl, ForcePathStyle, AccessKeyId, SecretAccessKey}` | object | none | as the archive's `S3` settings | appsettings/env | (**Replication-Build-2, next train**) The lease's store. `ServiceUrl` (a store that is not AWS S3) must be `https`: an `http` one is refused at start, `TIEBREAKER_LEASE_REFUSED reason=plaintext store`. The credentials are node-local, never shown; without them the SDK's chain (environment, instance role) is used |
| `Aouda:ReplicaSet:ThisNode:Priority` | int | `5` | `0..100` | appsettings/env | Higher number is more preferred for primary election; `0` means never candidate |
| `Aouda:ReplicaSet:ThisNode:Hidden` | bool | `false` | true/false | appsettings/env | Hidden cannot serve default reads |
| `Aouda:ReplicaSet:ThisNode:Backup` | bool | `false` | true/false | appsettings/env | Backup role startup behavior |
| `Aouda:ReplicaSet:ThisNode:TemperatureProfile` | enum/string | `Balanced` | `Balanced`, `OLTP`, `OLAP`, `Custom` | appsettings/env | Unknown values parse to `Balanced` (**Replication-Build-2, next train**) Removed: refused at start, `SETTING_REMOVED`. |
| `Aouda:ReplicaSet:ThisNode:HotTableHints` | string[] | `[]` | table names | appsettings/env | Hinting signal only (**Replication-Build-2, next train**) Removed: refused at start, `SETTING_REMOVED`. |
| `Aouda:ReplicaSet:ThisNode:Subscriptions` | list | empty | per-db filter list | appsettings/env | Empty means all DBs/tables (**Replication-Build-1, next train**) Removed: refused at start, `SETTING_REMOVED`. |
| `...Subscriptions[*].DatabaseName` | string | n/a | existing DB names | appsettings/env | Secondary subscription scope (**Replication-Build-1, next train**) Removed with `Subscriptions`. |
| `...Subscriptions[*].Tables.Mode` | enum | `All` | `All`, `Include`, `Exclude` | appsettings/env | Include/Exclude require names (**Replication-Build-1, next train**) Removed with `Subscriptions`. |
| `...Subscriptions[*].Tables.TableNames` | string[] | `[]` | non-empty for Include/Exclude | appsettings/env | Resolved to `TableId` at connect (**Replication-Build-1, next train**) Removed with `Subscriptions`. |
| `Aouda:ReplicaSet:ThisNode:Archive:*` | object | n/a | see archive fields | appsettings/env | Effective archive config on a backup node; starts `WalArchiveWorker` when enabled + destinationed |
| `Aouda:ReplicaSet:Tls:CertFile` | path | none | PEM: this node's certificate (and intermediates) | appsettings/env | **Required** when a replica set is configured (or the node will join one). TLS 1.3, both the TLS server and client authentication key usages, a SAN naming this node's host (`ThisNode:Address`) and no other member's, no wildcard, issued by `Tls:CAFile`. Re-read every 60 s when it changes (**BL-1546, next train**) |
| `Aouda:ReplicaSet:Tls:PrivateKeyFile` | path | none | PEM, unencrypted | appsettings/env | **Required**. The key of `CertFile`: ECDSA P-256 / P-384 or RSA ≥ 2048. A file readable by group or others is a warning (**BL-1546, next train**) |
| `Aouda:ReplicaSet:Tls:CAFile` | path | none | PEM: one or two CA certificates | appsettings/env | **Required**. The set's whole trust (never the system store); two during a CA rotation (**BL-1546, next train**) |
| `Aouda:ReplicaSet:ListenAddress` | IP literal | none | `10.0.0.5`, `::1`, `0.0.0.0` | appsettings/env | **Required**. The interface both replication listeners bind (the stream port and `ReplicationPort + 1`); a host name is refused (**BL-1546, next train**) |
| `Aouda:ReplicaSet:KeyFile` | — | — | — | — | **Removed** (**BL-1546, next train**): the start is refused with `SETTING_REMOVED`, naming the three `Tls` settings. A saved cluster state that still carries it refuses the start too. The three paths are read as the other secret files are ([secret files](keys-that-survive-a-wipe.md#secret-files)) and a pasted key is shown as `<redacted>` |
| `Aouda:ReplicaSet:HeartbeatIntervalMs` | int | `2000` | positive | appsettings/env | Heartbeat period |
| `Aouda:ReplicaSet:ElectionTimeoutMs` | int | `10000` | positive | appsettings/env | Failure/election threshold |
| `Aouda:ReplicaSet:ReplicationPort` | int | `5433` | `1..65535` | appsettings/env | WAL stream port; election uses `+1` |
| `Aouda:Archive:Enabled` | bool | `false` | true/false | appsettings/env | Starts a WAL archive worker when a destination is also set — see [Backup and restore §1](backup.md#1-what-is-and-is-not-available) |
| `Aouda:Archive:Destination` | string | `""` | URI/path | appsettings/env | Required when archive enabled |
| `Aouda:Archive:WalRetentionDays` | int | `7` | `>=1` | appsettings/env | How long archived WAL is kept (not the local PITR window) |
| `databases.<db>.replicationMode` | string | `Replicate` | `Replicate`, `DoNotReplicate` | `aouda.json` (**BL-1463, 0.16.0**) | Source-side DB replication switch |
| `databases.<db>.writeConcern` | string | `One` | `One`, `Majority`, `All` | `aouda.json` (**BL-1463, 0.16.0**) | DB write concern default |
| `databases.<db>.writeConcernTimeoutMs` | int | `5000` | `>=100` | `aouda.json` (**BL-1463, 0.16.0**) | Used for concern > `One` |
| `databases.<db>.onWriteConcernTimeout` | string | `DegradeAndLog` ((**w:majority by membership, next train**) unset: `Fail` on a replica-set member, `DegradeAndLog` on a standalone) | `Fail`, `Degrade`, `DegradeAndLog` | `aouda.json` (**BL-1463, 0.16.0**) | Timeout behavior |
| `Aouda:Health:Thresholds:ReplicationLagDegradedBytes` | long | `10000000` | positive | appsettings/env | Health degraded threshold: bytes a database may be behind the primary (it was `…DegradedSeconds`, `10`, which compared the bytes at an assumed 1 MB/s) |
| `Aouda:Health:Thresholds:ReplicationLagUnhealthyBytes` | long | `60000000` | positive | appsettings/env | Health unhealthy threshold, in bytes (it was `…UnhealthySeconds`, `60`) |
| Query parameter `readPreference` | string | `Primary` behavior | `Primary`, `PrimaryPreferred`, `Secondary`, `SecondaryPreferred`, `Nearest`, `Hidden`, `SecondaryWithMaxLag` (case-insensitive; unknown values silently default to `Primary`) | per request | Overrides header when both set |
| Header `X-Read-Preference` | string | unset | same values as `readPreference` query parameter | per request | Used when query param absent |
| Header `X-Aouda-Fencing-Token` | int string | unset | integer token | per request | Validated on write endpoints — (**BL-1442, next train**) no longer: the fencing token is deleted |

Configuration precedence and operational notes:

- Read preference precedence:
  - query parameter `readPreference` -> header `X-Read-Preference` -> implicit `Primary`.
- Write concern precedence:
  - request body `writeConcern` -> table durability override -> database config -> `One`.
- Dynamic vs restart-required:
  - `ReplicaSet` and node-role settings are startup-bound (restart required).
  - Per-request read preference/write concern are dynamic.
  - Database write concern defaults are currently startup config behavior.
- Safety-gated validation:
  - `AoudaServerOptionsValidator` enforces enum validity and range constraints.
- Deprecated/reserved:
  - No deprecated replication config keys are currently marked; several planned capabilities remain unexposed.

Election priority rule:

- Primary preference is **higher numeric priority** (for example `10` is preferred over `5`).
- `Priority = 0` means the node is not eligible to become primary.
- Tie-break and safety rule: WAL freshness can override priority; a more up-to-date lower-priority candidate can still win to avoid electing a stale primary.

### 2.10.1 Minimal cluster setup quickstart

This is a concrete 3-node local setup to get replication communication working.

#### Step 1: mint the certificates

The members authenticate each other with mutual TLS 1.3; a member refuses to start without its certificate, its key, the set's CA and
a listen address, and there is no unauthenticated mode (**BL-1546, next train**). Each member is on its own host: here three loopback
addresses (all of `127.0.0.0/8` is loopback). Mint a CA and one certificate per member, each naming its member's host:

```bash
aouda replication certs --member 127.0.0.1:5433 --member 127.0.0.2:5434 --member 127.0.0.3:5435 --out ./replication-tls
```

This writes `replication-tls/ca.crt` (every node), `replication-tls/<host>/node.crt` and `node.key` (that node only) and
`replication-tls/ca-private/ca.key` (keep it off the nodes). The certificates are valid 90 days (`--days`); `/health` degrades 14 days
before they expire, and a renewed file is used without a restart. A peer without a valid certificate gets a TLS alert and nothing else,
and the node logs `replication peer refused: <REASON> from <endpoint>`.

#### Step 2: create per-node configs

Node 1 (`appsettings.node1.json`, preferred primary):

```json
{
  "Aouda": {
    "Port": 5001,
    "DataPath": "./data-node1",
    "ReplicaSet": {
      "Name": "local-rs",
      "Members": [
        "127.0.0.1:5433",
        "127.0.0.2:5434",
        "127.0.0.3:5435"
      ],
      "ListenAddress": "127.0.0.1",
      "Tls": {
        "CertFile": "./replication-tls/127.0.0.1/node.crt",
        "PrivateKeyFile": "./replication-tls/127.0.0.1/node.key",
        "CAFile": "./replication-tls/ca.crt"
      },
      "ReplicationPort": 5433,
      "HeartbeatIntervalMs": 2000,
      "ElectionTimeoutMs": 10000,
      "ThisNode": {
        "Address": "127.0.0.1:5433",
        "Priority": 10,
        "Hidden": false,
        "Backup": false
      }
    }
  }
}
```

Node 2 (`appsettings.node2.json`, secondary):

```json
{
  "Aouda": {
    "Port": 5002,
    "DataPath": "./data-node2",
    "ReplicaSet": {
      "Name": "local-rs",
      "Members": [
        "127.0.0.1:5433",
        "127.0.0.2:5434",
        "127.0.0.3:5435"
      ],
      "ListenAddress": "127.0.0.2",
      "Tls": {
        "CertFile": "./replication-tls/127.0.0.2/node.crt",
        "PrivateKeyFile": "./replication-tls/127.0.0.2/node.key",
        "CAFile": "./replication-tls/ca.crt"
      },
      "ReplicationPort": 5434,
      "HeartbeatIntervalMs": 2000,
      "ElectionTimeoutMs": 10000,
      "ThisNode": {
        "Address": "127.0.0.2:5434",
        "Priority": 5,
        "Hidden": false,
        "Backup": false
      }
    }
  }
}
```

Node 3 (`appsettings.node3.json`, secondary):

```json
{
  "Aouda": {
    "Port": 5003,
    "DataPath": "./data-node3",
    "ReplicaSet": {
      "Name": "local-rs",
      "Members": [
        "127.0.0.1:5433",
        "127.0.0.2:5434",
        "127.0.0.3:5435"
      ],
      "ListenAddress": "127.0.0.3",
      "Tls": {
        "CertFile": "./replication-tls/127.0.0.3/node.crt",
        "PrivateKeyFile": "./replication-tls/127.0.0.3/node.key",
        "CAFile": "./replication-tls/ca.crt"
      },
      "ReplicationPort": 5435,
      "HeartbeatIntervalMs": 2000,
      "ElectionTimeoutMs": 10000,
      "ThisNode": {
        "Address": "127.0.0.3:5435",
        "Priority": 5,
        "Hidden": false,
        "Backup": false
      }
    }
  }
}
```

#### Step 3: start each node

Start each server with its node-specific config using your normal server start command.
Example pattern:

```powershell
dotnet run --project src/Aouda.Server -- --config appsettings.node1.json
dotnet run --project src/Aouda.Server -- --config appsettings.node2.json
dotnet run --project src/Aouda.Server -- --config appsettings.node3.json
```

#### Step 4: verify cluster election and communication

1. Confirm topology from any node:

```http
GET http://127.0.0.1:5001/admin/replication/topology
```

Expected:
- `replicaSetName = "local-rs"`
- exactly one member with `role = "Primary"`
- secondaries present in `members`.

2. Write to primary (the rows as column arrays, **Lead S12, 0.6.0**):

```http
POST http://127.0.0.1:5001/api/databases/appdb/tables/orders/rows
Content-Type: application/json

{
  "database": "appdb",
  "table": "orders",
  "columns": ["id", "total"],
  "data": [[1], [100.0]]
}
```

3. Read from secondary explicitly:

```http
POST http://127.0.0.1:5002/api/databases/appdb/query?readPreference=Secondary
Content-Type: application/json

{
  "database": "appdb",
  "table": "orders",
  "select": ["id", "total"],
  "limit": 10
}
```

Expected:
- write succeeds on primary,
- read succeeds on secondary and returns inserted row,
- `GET /admin/replication/status` on secondary shows non-negative lag and `canAcceptWrites=false`.

Common setup mistakes:
- `ThisNode.Address` does not match the exact entry in `Members`.
- A certificate whose SAN is not the node's host in `Members`, or one issued by another CA than the others' `Tls:CAFile` (the peers log `PEER_NOT_A_MEMBER` / `CERT_NOT_TRUSTED`; **BL-1546, next train**).
- Two members on one host (refused at start, `SETTING_INVALID` naming `Aouda:ReplicaSet:Members`).
- Mismatched `ReplicaSet.Name`.
- Reused `DataPath` between nodes.

## 2.11 API and CLI coverage reference (complete + gap-aware)

### .NET example

```csharp
using Aouda.Client;
using Aouda.Protocol;

await using var client = new AoudaClient("http://localhost:5000", "appdb");

var topology = await client.GetTopologyAsync();
Console.WriteLine($"Primary: {topology?.Primary}");

var status = await client.GetReplicationStatusAsync();
Console.WriteLine($"Role={status?.Role}, LagBytes={status?.LagBytes}");

var rows = await client.GetTable("orders")
    .WithReadPreference(ReadPreference.Secondary)
    .Limit(10)
    .ToListAsync();
```

Expected result: topology/status calls return admin replication information; query includes read preference header and is accepted only if serving node can satisfy the requested preference.

Lag budgets (`maxLagBytes` / `maxLagSeconds` / `maxStalenessMs`) and consistency tokens are enforced at **request time**. `SecondaryWithMaxLag` is on the public `Aouda.Protocol.ReadPreference` enum. `MaxLagSeconds` is **measured staleness** (`now(replica) − commitUtcTicks`), not lag-bytes ÷ 1 MB/s. Present `X-Aouda-Token` / `?at_least=` so a regional replica cannot answer before it has seen the caller's write. See [Freshness and replica consistency](freshness.md).

### TypeScript example

```typescript
import { createAoudaClient } from "@aouda/client";

const client = createAoudaClient({
  serverUrl: "http://localhost:5000",
  database: "appdb",
});

const status = await client.admin.replication.status();
const topology = await client.admin.replication.topology();
const coverage = await client.admin.replication.coverage(); 

console.log(status.role, topology.primary);
```

Expected result: TS client fetches status/topology through `admin.replication`. (**Replication-Build-1, next train**) The coverage call is removed with its route.

Common mistake: expecting TS query builder to expose read preference or write concern options; those are currently missing in TS client APIs.

### HTTP/protocol examples

```http
POST /api/databases/appdb/query?readPreference=Secondary
Content-Type: application/json

{
  "database": "appdb",
  "table": "orders",
  "select": ["id", "total"],
  "limit": 20
}
```

```http
POST /api/databases/appdb/tables/orders/rows
Content-Type: application/json

{
  "database": "appdb",
  "table": "orders",
  "columns": ["id", "total"],
  "data": [[101], [42.5]],
  "writeConcern": "majority"
}
```

Expected result: first request is validated against node role/read preference; second request waits for majority ACK (or degrades/fails by timeout policy) and may return `writeConcernStatus`.

Common mistake: passing invalid writeConcern strings (for example `w:majority`) instead of accepted values (`one`, `majority`, `all`).

### A) API coverage matrix

| Capability | .NET API | TypeScript API | HTTP/Protocol | Status | Notes |
|---|---|---|---|---|---|
| Replication status, with per-member and per-database lag (`members`, `perDatabaseLag`) | `AoudaClient.GetReplicationStatusAsync()` | `client.admin.replication.status()` | `GET /admin/replication/status` | Implemented | Surface parity (`Aouda.Client` read neither before, `@aouda/client` no `members`) |
| Topology discovery | `AoudaClient.GetTopologyAsync()` | `client.admin.replication.topology()` | `GET /admin/replication/topology` | Implemented | Surface parity |
| Coverage discovery | No first-class method | `client.admin.replication.coverage()` | `GET /admin/replication/coverage` | Partial | .NET gap (**Replication-Build-1, next train**) No longer true: the route is removed (`404`) and `@aouda/client`'s `coverage()` with it: replication is per database (`replicationMode`), with no subscriptions or table filters to cover. |
| Query read preference | `RemoteTableQuery.WithReadPreference(...)` | No first-class support | `readPreference` param / `X-Read-Preference` header | Partial | TS gap; server supports HTTP path |
| Hidden replica targeting | `ReadPreference.Hidden` | No first-class support | `readPreference=Hidden` | Partial | TS gap |
| Per-request write concern | No first-class support | No first-class support | `Insert/Update/Delete` `writeConcern` field | Partial | Protocol supports, SDKs lag |
| Write concern result visibility | Raw response DTO only via direct protocol use | Raw transport only | `writeConcernStatus` in mutation responses | Partial | No SDK convenience model |
| Automatic client-side replica routing | Manual preference usage | Manual endpoint usage | n/a | Missing | Planned but unshipped |

### B) Missing API matrix

| Intended capability | Missing API surface | Current workaround | Planned source | Priority |
|---|---|---|---|---|
| TS query read preferences | TS table/query API option for read preference | Use direct HTTP/transport with query/header | Follow-up after P4 E6 | High |
| SDK write concern options | `.NET`/TS mutation API option for write concern | Use raw HTTP payload with `writeConcern` | Follow-up after P6 E3 | High |
| `.NET` coverage endpoint wrapper | `AoudaClient.GetReplicationCoverageAsync()` | Call raw transport to `/admin/replication/coverage` | Client enhancement task (not yet created) | Medium (**Replication-Build-1, next train**) No longer true: nothing to wrap: the route is removed (`404`). |
| Lag-threshold + token on replica reads | *(shipped P38)* `maxLagBytes` / `maxLagSeconds` / `maxStalenessMs` / `at_least` | Use [Freshness](freshness.md). `MaxLagSeconds` is measured staleness | P38 | — |
| Slot diagnostics endpoint | `/admin/replication/slots` and per-slot lag metrics | Infer indirectly from logs/counters | P4 I4 follow-up notes | Medium |
| Specific named-replica targeting | `Specific` read preference + target member input | Route request directly to chosen node URL | ADR 0010 future scope | Medium |

## 2.12 Scenario playbooks (minimum three)

### Scenario 1: First clustered rollout (3-node baseline)

When to use:
- Initial production deployment of basic primary/secondary replication.

Steps:
1. Configure the same `ReplicaSet.Name` and full `Members` list on all nodes, and run the same Aouda build on all of them.
2. Set each node `ThisNode.Address`; keep one node with highest `Priority`.
3. Configure `Tls:CertFile`, `Tls:PrivateKeyFile`, `Tls:CAFile` and `ListenAddress` on all nodes (`aouda replication certs` mints them; **BL-1546, next train**).
4. Start servers and call:
   - `GET /admin/replication/topology`
   - `GET /admin/replication/status` on each node.

Expected result checks:
- Exactly one primary appears in topology.
- Secondary nodes report non-negative lag and `CanAcceptWrites=false`.
- Read candidates exclude hidden/backup members.

### Scenario 2: Hidden analytics replica

When to use:
- Dedicated analytics/reporting node should not receive default read traffic.

Steps:
1. Set analytics node config:
   - `ThisNode.Hidden=true`
   - `ThisNode.Priority=0`
2. Restart that node.
3. Validate:
   - `GET /admin/replication/topology` shows `isHidden=true`.
4. Query that node:
   - once with default read preference,
   - once with `readPreference=Hidden`.

Expected result checks:
- Default read returns `421 Misdirected Request`.
- Explicit `Hidden` preference succeeds.
- Hidden node is absent from `ReadCandidates`.

### Scenario 3: Write concern hardening for critical tables

When to use:
- A subset of writes requires stronger cross-node durability guarantees.

Steps:
1. Set DB default write concern to `Majority` for critical DB.
2. Optionally set table durability overrides for specific hot-path tables.
3. For selected requests, send per-write override (`writeConcern=all`) via HTTP.
4. Monitor timeout/degradation counters and API response `writeConcernStatus`.

Expected result checks:
- `writeConcernStatus` appears for concern > `one`.
- Under healthy conditions, `acksReceived >= acksRequired`.
- Timeout behavior matches config (`Fail` or degrade mode).

### Scenario 4: Subscription-based replica traffic reduction

(**Replication-Build-1, next train**) No longer true: `ThisNode.Subscriptions` refuses the start (`SETTING_REMOVED`) and `GET /admin/replication/coverage` is removed (`404`): a member replicates every `Replicate` database whole. Keep a database on one node with `replicationMode: DoNotReplicate`.

When to use:
- Replicas should consume only selected DB/table subsets.

Steps:
1. Set `ThisNode.Subscriptions` for secondaries using `All`/`Include`/`Exclude`.
2. Restart secondary to apply subscription changes.
3. Inspect `GET /admin/replication/coverage`.

Expected result checks:
- Coverage table subscriber counts match subscription intent.
- Warnings appear for replicated tables with zero subscribers.
- Replication traffic counters reflect filtered frames.

### Scenario 5: Two data members — failover by hand, the switchover, restoring a set

(**Replication-Build-2, next train**) A set of **two data-bearing members and no tie-breaker** never fails over by itself: an election needs
both votes, so while one member is silent the other moves no term and logs, once per outage,
`PRIMARY_UNREACHABLE set=<name> primary=<address> failover=by-hand: run 'aouda cluster promote --down <address>' on <self> once <address> is stopped`.
The primary keeps taking writes while its replica is gone (a `w:majority` write waits for both members, and then does what
`OnWriteConcernTimeout` says).

**Failover by hand** (the primary is lost):
1. Make sure the old primary is **stopped, or cut off from its clients**. A wrong `--down` — the old primary alive and serving clients —
   loses every `w:1` write it takes until it hears the new term; no `w:majority` write is lost either way.
2. On the replica: `aouda cluster promote --down <old primary's address>` (`POST /admin/cluster/promote` with `{"down"}`). If the old
   primary answers after all, the promote is an ordinary election (or `PROMOTE_REFUSED reason=primary alive`: step it down first). The answer
   names the new term and, per database, the replica's end and the old primary's end it last heard — the replication lag the promote gave
   up. A database listed with `"end": null` is one the replica does not hold: **the old primary drops it when it rejoins**, so copy what you
   need from it before you start it again.
3. Move the clients to the new primary.
4. Start the old primary: it adopts the new term, follows, and re-images a tail past the branch point (`EPOCH_TAIL_DISCARDED`); its
   unreplicated `w:1` writes read `TOKEN_EPOCH_SUPERSEDED`.

The two members' by-hand terms never collide (each takes a term of its own parity), so promotes on both sides of a partition give two
terms, and the set converges on the higher when it heals. A member promoted by hand that **restarts while the other is still down needs
the promote again**. A set with a tie-breaker, or with three or more data members, refuses `--down` (`no by-hand in this shape`): there the
promote is an election started on the member, and failover is automatic.

**The planned switchover** (maintenance on the primary): `aouda cluster step-down` on the primary (`POST /admin/cluster/failover`). It stops
taking writes (`NOT_PRIMARY`), waits — at most `ElectionTimeoutMs` — for the replica to hold every database's end, steps down, and the replica
is elected in the next term. Nothing acknowledged is lost, `w:1` included. `STEP_DOWN_REFUSED reason=replica behind` (naming the databases)
when the replica did not catch up in time: the primary keeps its term; retry once it has.

**Restoring a set** (a backup or a point-in-time recovery): run the restore **on the primary**. It replaces each replicated database with a
new root and answers once a majority holds it; the other members follow the new root. On any other member a restore is refused
(`503 READ_ONLY`).

## The tie-breaker

(**Replication-Build-2, next train**) A set has **D data-bearing members and at most one tie-breaker**: a voting member that holds no data.
Every voter — a data member, the arbiter, and the lease — answers through one interface with one rule: one vote per term,
recorded on disk before it is sent. The shapes, checked at start on every member (`SETTING_INVALID` at `Aouda:ReplicaSet:TieBreaker`
otherwise):

| Shape | Failover | What it cannot survive |
|---|---|---|
| One data member | none (a standalone, or a one-member set); a tie-breaker is refused | the member |
| Two data members, no tie-breaker | **by hand**: the replica never promotes itself; the operator promotes it once the primary is stopped | — automatic failover is not offered |
| Two data members **and a tie-breaker** | automatic: the survivor wins with the tie-breaker's vote | the tie-breaker lost together with one data member (see *A tie-breaker lost for good*) |
| Three or more data members | automatic; a tie-breaker is refused when D is odd (it makes the voters even: the majority grows and no extra failure is tolerated) | a majority of the voters |

A `w:majority` write is acknowledged by a majority of the **voters**, counted among the **data** members only: the tie-breaker never
acknowledges a write, never holds one and never becomes primary.

### The arbiter (form 1)

An `aouda` server whose `ThisNode:Address` is the set's `Aouda:ReplicaSet:TieBreaker:Arbiter` — named identically on every member, and one of
`Members`. It votes and sends heartbeats over the election port, keeps its election state (`replication/election.state`, 72 bytes) in its
data directory, subscribes to no stream, serves none and never stands. Members configured with a different tie-breaker (or none) do not
vote together (`REPLICA_SET_MISMATCH`).

- **Configure it** like any member: the set's settings, its own `ThisNode:Address`, its certificate (minted with the others by
  `aouda replication certs`) and listen address. It needs a few MB and no disk beyond its data directory.
- **Run exactly one, on a host of its own.** Two processes answering as the arbiter — a clone, a copy of its data directory, a container
  platform's rolling update that starts the new one before the old is gone — can grant two candidates the same term. Never start one from a
  copy or a backup of an arbiter's directory. An arbiter that lost its directory is safe: it starts unseeded and votes again only after every
  other member answered it. The Helm chart runs it as a one-replica `StatefulSet` on a small persistent volume, never a `Deployment`.
- **It cannot survive** sharing a failure domain with a data member: losing that domain loses two of the three voters, and with them
  automatic failover.

### The Hub as the arbiter (form 2; contract only)

The Hub (after 1.0) is the tie-breaker of the sets it manages **by running form 1**: one `aouda` arbiter process per set, never a
re-implementation of the vote. Its contract:

- **H-1** One arbiter process per set, with its own data directory; its address is a member of that set and its `TieBreaker:Arbiter`, with a
  certificate for that address; the Hub's host is distinct from every data member's in each set.
- **H-2** **At most one instance per set, anywhere, ever running at once.** A Hub that moves an arbiter stops the old process (or proves it is
  gone) before it starts the new one, and moves its data directory with it or starts it empty. It never starts one from a copy or a backup of
  an arbiter's directory.
- **H-3** The Hub's own state (which sets it serves) never decides a vote; only the arbiter's election state does.

It cannot survive the Hub down at the same time as one data member of a set, nor a split Hub that runs a set's arbiter twice. Aouda ships
nothing Hub-specific: form 1 is the whole of its side.

### The lease in an S3-compatible store (form 3)

(**Replication-Build-2, next train**) A single object in a bucket **is the third vote** of a set of two data members — no third machine. It
holds the highest term the lease has voted or abstained in and the member it voted for; a vote is one **conditional write** (`If-Match` on the
version just read), so of two members asking in one term at most one wins, whatever their timing. Nothing in it is a time: no clock decides a
vote, and no member compares its clock with another's or the store's.

```bash
export AOUDA_REPLICASET__TIEBREAKER__LEASE__URI=s3://aouda-ha/prod/orders-set.lease
export AOUDA_REPLICASET__TIEBREAKER__LEASE__S3__REGION=eu-west-1
# a store that is not AWS S3: an https endpoint, path style
# export AOUDA_REPLICASET__TIEBREAKER__LEASE__S3__SERVICEURL=https://s3.internal.example:9000
# export AOUDA_REPLICASET__TIEBREAKER__LEASE__S3__FORCEPATHSTYLE=true
```

- **What it does.** The primary renews the object every `HeartbeatIntervalMs` (one conditional write); the other member reads it (one
  read). A renewal that succeeded within `ElectionTimeoutMs` counts as hearing the tie-breaker, so a primary that loses its replica keeps
  writing while it renews, and one that hears neither steps down. When the primary is gone its renewals stop: after `ElectionTimeoutMs` the
  survivor's pre-vote and vote are granted by the lease and it becomes primary. A primary whose renewal finds a higher term steps down.
- **Generations.** The lease of generation `g` lives at `<key>.g<g>`; each member keeps the generation it uses in its election state, and the
  two learn each other's from every heartbeat. Generation `g` is created once, by one member (they take turns), after the other has
  recorded it. When a generation's object is missing for `ElectionTimeoutMs` — deleted, or its create lost — the next generation is created at
  the highest term either member holds, abstained (`TIEBREAKER_LEASE_GENERATION from=… to=… reason=absent`, then
  `TIEBREAKER_LEASE_RESEEDED generation=… term=…`): a deleted lease never lets a term be voted twice, and a delayed request lands on a key
  nobody reads. Objects of older generations stay in the bucket: you may delete every `<key>.g<n>` below the current one, which each data member's
  `GET /admin/replication/status` shows as `leaseGeneration` (**Replication-Build-2, next train**). When the two members show different
  generations, a generation round is under way or not yet heard by one of them: delete only below the lower of the two.
- **At start** each member probes the store on `<key>.probe-<node id>`: a second create with `If-None-Match: *` and a write with an `If-Match`
  no object has must both be refused (412). A store that accepts either **refuses the start**: `TIEBREAKER_LEASE_REFUSED reason=no conditional
  write`. A store that does not answer does not refuse the start; the lease counts as down until it answers.
- **One request per write.** Every lease write is sent once — SDK retries off, no connection reused — and a write whose answer was lost is
  read back and decided from what is read, never sent again.
- **Refusals** (`TIEBREAKER_LEASE_REFUSED reason=…`, the tie-breaker counts as down, the object is **never overwritten** — delete it, and the
  next generation replaces it): `truncated`, `length mismatch`, `bad magic`, `version <v> expected 1`, `flags <hex>`, `checksum mismatch`,
  `other set` (another set's object: its members, `Uri` or `ServiceUrl` differ), `generation`, and `term went back` (the object holds a lower
  term than this member wrote: it was rolled back).
- **What it assumes of the store**, and the probe checks only in part: (R-1) a conditional `PutObject` on one key is atomic — of two writes with
  the same `If-Match` at most one succeeds; (R-2) a read returns the last successful write. **Tested:** the lab's store (LocalStack 4.4) — the
  probe, the held-request cases (a create released after its object was used and deleted, a renewal held across a vote and across a delete)
  and 1 000 rounds of two members racing one term, with writes cut off after the store applied them: never two winners. AWS S3 documents
  both properties (strong read-after-write consistency, conditional writes) but was not tested by us; any other store is your assumption.
- **Costs:** one conditional write by the primary and one read by the replica per `HeartbeatIntervalMs` — about 2.6 million requests a month
  at the 2 s default — and a store round trip in each election; credentials on both data members.
- **It cannot survive:** a store without R-1 / R-2; an object **rolled back** (bucket versioning restoring an old version) or written by
  anything else holding the credentials; the store unreachable from the survivor when the primary dies (no automatic failover, and no
  by-hand promote in a set with a tie-breaker — see below). Do not let a lifecycle rule expire the key (an expired generation is replaced, but
  the tie-breaker is down until it is). Changing the `Uri` or the `ServiceUrl` makes it another set's lease: change it on both members.

### A tie-breaker lost for good

In a set of two data members and a tie-breaker, the primary and the tie-breaker lost **together** leave the survivor no automatic and no
by-hand path: it cannot win alone, and a by-hand promote is not offered in a set with a tie-breaker. The recourse is to reconfigure the
survivor to the two-member, by-hand shape. Two conditions make that safe, and both are needed:

1. **The old primary and the old tie-breaker never run again under the old configuration** — power the old primary off, stop the arbiter
   (or, for the lease, delete its object). While both can run, they can still elect each other.
2. **The survivor's first by-hand term is above every term the old pair used.** The old pair may have won terms with the tie-breaker's vote
   that the survivor never heard, and one of them may carry the term the survivor's promote would take: two writers of one term. The
   tie-breaker's state holds its last term.

The runbook, on the survivor:

1. Make sure of condition 1. Stop the survivor (`aouda stop`).
2. **If the arbiter's data directory can be read** (its disk, its volume, a copy made after it stopped): adopt its last term on the stopped
   survivor —
   ```bash
   aouda replication adopt-term --data-dir /var/lib/aouda --from /mnt/old-arbiter/data
   ```
   It reads the arbiter's `replication/election.state` (a file of another version is refused by name, `FILE_FORMAT_REFUSED: kind=election-state …`),
   writes its term on the survivor with the vote cleared, never lowers a term, and is refused while a server holds the directory. An
   arbiter's file that is **not seeded** — it had lost its directory and not yet heard every member again — is refused too: its term is no
   bound on the terms the old pair won before the loss, so follow the branch below.
   For **the lease**, give `--from` the object of the set's **highest** generation (the higher `leaseGeneration` the two members' status
   last showed, or the highest `<key>.g<n>` in the bucket), downloaded from the store (for example
   `aws s3 cp s3://aouda-ha/prod/orders-set.lease.g7 lease.g7`); its term is adopted the same way, and an object the build cannot read is
   refused by name (`TIEBREAKER_LEASE_REFUSED reason=…`). Then delete the lease's objects, so the old pair can never vote with it again.
3. Reconfigure the survivor: `Members` the two data-bearing addresses (the old primary's stays named: it is the member that will be replaced),
   no `TieBreaker`. Start it; it opens as a replica.
4. Promote it by hand, naming the old primary down: `aouda cluster promote --down <old primary>`. Its term is above every term the old pair
   used.
5. Bring a new second member in on an **empty** data directory, under the two-member configuration (it bootstraps from the survivor). The old
   primary's directory must never rejoin as it is.

**If the tie-breaker's state cannot be read** (the arbiter's directory, or the lease's object), no term is known to be high enough. Promote by hand (steps 3–4) with no client writing, then make
every replicated database a new root before any client writes: take a backup of the survivor and restore it on the survivor — in a set, a
restore on the primary drops each database's old root and brings it back as a new one. Writes the old pair acknowledged that the survivor
never held then read `TOKEN_EPOCH_SUPERSEDED` by their root, and the old primary can rejoin only on an empty data directory.

## 2.13 Operations and observability

Monitor first:

- Topology and role health:
  - `GET /admin/replication/topology`
  - `GET /admin/replication/status`
  - Health endpoint replication component status
- Lag and stream behavior:
  - `SubscriptionLagMs`
  - `ReplicationPerDbLagMaxBytes`
  - `ReplicationHeartbeatsWithDbPositions`
- Subscription and filtering:
  - `ReplicationDatabaseSubscriptions`
  - `ReplicationFramesFilteredTableSubscription`
- Write concern outcomes:
  - `WriteConcernWaitsTotal`
  - `WriteConcernSuccessful`
  - `WriteConcernTimeouts`
  - `WriteConcernDegradations`
  - `WriteConcernFailures`
- WAL lifecycle and retention interaction:
  - `ReplicationSlotsCreatedTotal`
  - `ReplicationSlotUpdatesTotal`
  - `ReplicationSlotReconnectsTotal`
  - `wal.slotCount` and `wal.slotMaxLagBytes` (process aggregates in the metrics `wal` object; per-database figures are in `wal.databases[]`)

Recovery/restart expectations:

- Replica set config changes require restart.
- (**IR-M3, next train**) A member's start marks its data directory a member's (`replication/election.state`, version 2). A stopped
  member's directory is then refused by every open that would write on it as a standalone — `aouda table backfill`, the embedded engine,
  a server started without its replica-set configuration — with `MEMBER_DATA_DIRECTORY_REFUSED`, because such an open takes a term no
  election granted. To make the directory a standalone's for good, stop the server and run
  `aouda replication clear-member --data-dir <dir>`; it must not rejoin its set as it is — start the member on an empty data directory
  and let it bootstrap. An `election.state` written by a development build before this (version 1) is refused
  (`FILE_FORMAT_REFUSED: kind=election-state found=1 expected=2`): delete it, and the node starts as a new, unseeded one.
- Secondary reconnect should resume from retained slot position when possible.
- If WAL history is unavailable, checkpoint bootstrap path is used.

Suggested tuning sequence:
1. Stabilize replica set membership, mutual TLS between members, and role behavior first.
2. Tune write concern defaults (`One` -> `Majority`) for critical DBs.
3. Apply per-table subscriptions to reduce unnecessary replica traffic.
4. Tune health thresholds for operational alerting sensitivity.

| Question | Practical answer |
|---|---|
| Which endpoint tells me who can serve reads? | `GET /admin/replication/topology` (`readCandidates`) |
| Which secondary is behind, per database? | `GET /admin/replication/status` on the primary (`members[].perDatabaseStatus[db].lagBytes`; `null` is unknown) |
| How far behind is this node, per database? | `GET /admin/replication/status` on it (`perDatabaseLag`) |
| Why is write latency suddenly higher? | Check write concern level and `WriteConcernWait*` counters |
| How do I detect stale-primary write attempts? | Look for fencing token conflicts (`409 STALE_FENCING_TOKEN`) — (**BL-1442, next train**) no longer: a deposed primary's writes are refused `421 NOT_PRIMARY` at its log |

## 2.14 Troubleshooting by symptom

| Symptom | Likely cause | What to do |
|---|---|---|
| Writes return `503 READ_ONLY` | Request hit non-primary node | Route writes to current primary; inspect topology |
| Writes return `409 STALE_FENCING_TOKEN` | Client's fencing token is older than the node's current one (for example after a primary change) | Refresh token/state and target current primary — (**BL-1442, next train**) no longer returned: the fencing token is deleted |
| Query returns `421 Misdirected Request` | Requested read preference not satisfiable on node | Use topology read candidates or adjust preference |
| Hidden node does not serve default reads | Expected behavior (`Hidden` requires explicit preference) | Query with `readPreference=Hidden` only for hidden workloads |
| `writeConcern=majority` frequently degrades | Insufficient ACK quorum or timeout too short | Check subscriber counts, lag, timeout config |
| Secondary repeatedly reboots/catches up via checkpoint | WAL retention boundary too aggressive or prolonged disconnect | Inspect slots/retention settings and replica stability |
| A rolling upgrade from 0.2.x: members on different builds | Not supported (**architecture review, 0.3.0**: the checkpoint carries deletion masks as a new file type, and 0.2.x segments are not readable by this build) | Run the same build on every member; move a 0.2.x replica set by export and reload |
| Coverage warns "replicated but no subscriber" | Table is replicated but all secondaries filtered it out | Adjust `Subscriptions` include/exclude rules |
| Health endpoint marks replication degraded | Lag exceeds configured threshold | Check per-db lag, network path, and replica load |
| `aouda table backfill`, the embedded engine or a standalone start fails with `MEMBER_DATA_DIRECTORY_REFUSED` (**IR-M3, next train**) | The data directory is a replica-set member's: its terms are its election's | Run the work against the set's primary, or start the node with its replica-set configuration; to leave the set for good, `aouda replication clear-member --data-dir <dir>` on the stopped node |

## 2.15 Verification ledger

Last verification date (UTC): `2026-03-31`.

| Verification scope | Command | Result | Date (UTC) | Notes |
|---|---|---|---|---|
| Engine replication suite | `dotnet test tests/Aouda.Engine.Replication.Tests --no-build --verbosity minimal` | Pass (`586/586`) | 2026-03-31 | Includes streaming, election, replay, write concern, per-db/per-table routing |
| Server replication/read-preference suite | `dotnet test tests/Aouda.Server.Tests --no-build --filter "FullyQualifiedName~ReplicationIntegrationTests|FullyQualifiedName~QueryReadPreferenceTests|FullyQualifiedName~HiddenReplicaQueryTests|FullyQualifiedName~ReplicationControllerTests" --verbosity minimal` | Pass (`39/39`) | 2026-03-31 | Validates admin APIs, role behavior, read preference enforcement |
| TypeScript admin replication bindings | `npm test -- tests/admin.test.ts` (in `../aouda-client-ts`) | Pass (`20/20`) | 2026-03-31 | Validates TS `admin.replication` client contract |
| Historical harness replication scenarios | `P7-Task7-ReplicationScenarios-Report.md` results | Skip-by-design (historical) | 2026-03-31 review | Reported skips are now partially stale versus current server capabilities |

## 2.16 Test coverage matrix

| Capability | Test files / suites | Current status | Coverage strength | Notes |
|---|---|---|---|---|
| WAL streaming protocol and transport behavior | `WalStreamProtocolTests.cs`, `WalStreamIntegrationTests.cs`, `WalStreamProtocolV2Tests.cs`, `WalStreamProtocolV4Tests.cs` | Pass | Strong | Covers the v4 handshake (older versions closed unanswered, **BL-980, 0.4.0**), auth, CRC, integration |
| Checkpoint bootstrap flow | `CheckpointProtocolTests.cs`, `CheckpointCoordinatorTests.cs`, `CheckpointTransferTests.cs` | Pass | Strong | Includes atomic apply and corruption checks |
| Election and failover mechanics | `ElectionManagerTests.cs`, `ClusterIntegrationTests.cs`, `FailureDetectorTests.cs`, `FencingGuardTests.cs` | Pass | Strong | Priority, quorum, fencing, transitions |
| Replica replay and ordering correctness | `ReplicaStateMachine*` tests | Pass | Medium/Strong | Includes out-of-order and transaction frame handling (**Replication-Build-1, next train**) No longer true: the replica-only applier is deleted; a replica applies its durable log with crash recovery's own replay, in passes. |
| Read preference and hidden behavior | `QueryReadPreferenceTests.cs`, `HiddenReplicaQueryTests.cs` | Pass | Strong | Includes 421 paths and hidden explicit reads |
| Admin status/topology/coverage endpoints | `ReplicationIntegrationTests.cs`, `ReplicationControllerTests.cs` | Pass | Medium/Strong | Contract and wiring behavior covered (**Replication-Build-1, next train**) No longer true: the coverage endpoint is removed (`404`). |
| Write concern waiting and timeout behavior | `PendingWriteTrackerTests.cs`, `WriteConcernServiceTests.cs`, `WriteConcernConfigTests.cs` | Pass | Strong | Quorum math, timeout behavior, config validation |
| TS admin replication client surface | `../aouda-client-ts/tests/admin.test.ts` | Pass | Medium | Contract-level tests, not server E2E |

## 2.17 Testing gaps and proposed tests

| Gap | Why it matters | Proposed test | Priority |
|---|---|---|---|
| Multi-process failover scenario still not validated end-to-end in harness style | Most realistic operator scenario (kill primary, promote, continue writes) | Add process-level integration test that boots 3 servers with real `ReplicaSet` config and exercises a primary change | High |
| No dedicated API test for slot inspection endpoints (because endpoint is absent) | Operators cannot audit slot lag/positions directly | Add `/admin/replication/slots` endpoint + controller tests + TS client tests | High |
| TS client lacks read preference query support tests (feature absent) | Causes API parity drift and manual HTTP workarounds | Add TS query API option + integration tests against read preference behavior | High |
| SDK write concern request/response model not covered (feature absent in SDK APIs) | Limits adoption of durable writes from SDK workflows | Add typed SDK writeConcern options and response mapping tests in `.NET` and TS clients | High |
| `SecondaryWithMaxLag` endpoint behavior not threshold-validated | Feature appears available by enum but threshold path is not externally usable | Add explicit server tests for lag-threshold request shape after API is introduced | Medium |

## 2.18 Known gaps and undone work

_Updated 2026-04-08 after P16 completion._

### Resolved gaps

- ~~Dynamic cluster membership~~ — ✅ **Resolved (P16 Epic A, task A.3)**: full cluster lifecycle REST APIs at `/admin/cluster/` — join, leave, promote, failover, drain, config. Runtime cluster state persists to `cluster-state.json`. Join-on-startup via `--join` CLI flag. See `docs/tasks/P16/P16-SA3-Cluster-Lifecycle-APIs-And-Witness.md`. (**Replication-Build-2, next train**) Membership is static again, on purpose: join, leave, drain and the config patch are removed (`404` / `405`), `--join` and `--role` refuse the start (`SETTING_REMOVED`), and a set is changed by reconfiguring and restarting every member.
- ~~Witness/arbiter node role~~ — ✅ **Resolved (P16 Epic A, task A.8)**: `NodeConfig.Arbiter = true`, participates in elections but stores no data. CLI: `--role witness` (**Replication-Build-2, next train**) (removed with `--join`, `SETTING_REMOVED`). (**w:majority by membership, next train**) `ThisNode:Arbiter` is removed (refused at start, `SETTING_REMOVED`): the set names its arbiter, identically on every member, `Aouda:ReplicaSet:TieBreaker:Arbiter`, and a set's shape is checked at start (one data-bearing member takes no tie-breaker; nor do three or more when odd).
- ~~Cloud control plane orchestration~~ — ✅ **Resolved (P16 Epics F)**: Hub control plane with `IClusterProvisioner`, K8s operator reconciling `AoudaCluster` CRD objects. See `docs/tasks/P16/P16-Completion-Report.md` §7.
- ~~No first-class cluster management from Studio~~ — ✅ **Resolved (P16 Epic C)**: Studio cluster ops (add/remove node, promote, failover), topology visualization, node detail views.
- ~~No Kubernetes deployment~~ — ✅ **Resolved (P16 Epic E)**: Helm chart (`charts/aouda-cluster/`) with StatefulSet, replication bootstrap settings, witness support (chart reference only; `replicaCount > 1` is not supported). See `docs/dev/Functionality-Cloud-And-Hub.md` §5.

### Remaining gaps

- BL-024 is stale relative to current server capabilities: treat as harness/process-testing debt.
- No catch-up from the primary's WAL files, and replica rows held in memory only (**BL-839**); the checkpoint covers every database since **BL-763 (0.3.0)**.
- API parity gaps:
  - TS query read preference support missing.
  - `.NET`/TS write concern request ergonomics missing.
- Slot observability gaps: no first-class endpoint to inspect slot positions and lag.
- Planned architecture items from ADR 0010 that remain unshipped:
  - mTLS, named replica targeting, temperature-aware read routing.

## 2.19 References

- ADRs:
  - `docs/decisions/0010-cluster-membership-replication.md`
  - `docs/decisions/0016-wal-lifecycle-management.md`
- Tasks/reports:
  - `docs/tasks/P4/P4-EpicE-Task0-ClusterFoundation-Report.md`
  - `docs/tasks/P4/P4-EpicE-Task1-WalStreamingProtocol-Report.md`
  - `docs/tasks/P4/P4-EpicE-Task2-CheckpointSync-Report.md`
  - `docs/tasks/P4/P4-EpicE-Task3-ReplicaStateMachine-Report.md`
  - `docs/tasks/P4/P4-EpicE-Task4-HeartbeatLeaderElection-Report.md`
  - `docs/tasks/P4/P4-EpicE-Task5-WorkloadSpecializedReplicas-Report.md`
  - `docs/tasks/P4/P4-EpicE-Task6-HiddenReplicasReadPreferences-Report.md`
  - `docs/tasks/P4/P4-EpicI-Task1-WalSlotInfrastructure-Report.md`
  - `docs/tasks/P4/P4-EpicI-Task3-RetentionWorker-Report.md`
  - `docs/tasks/P4/P4-EpicI-Task4-ReplicationIntegration-Report.md`
  - `docs/tasks/P4/P4-EpicI-Task5-BackupIntegration-Report.md`
  - `docs/tasks/P6/P6-EpicE-Task1-PerDatabaseWalReplication-Report.md`
  - `docs/tasks/P6/P6-EpicE-Task2-ClusterTopologyDatabaseAwareness-Report.md`
  - `docs/tasks/P6/P6-EpicE-Task3-WriteConcernSynchronousReplication-Report.md`
  - `docs/tasks/P6/P6-EpicE-Task4-PerTableReplicationRouting-Report.md`
  - `docs/tasks/P7/P7-Task7-ReplicationScenarios-Report.md`
- Backlog:
  - `docs/BACKLOG.md` (BL-024)
- Code paths:
  - `src/Aouda.Engine.Replication/ReplicaSetConfig.cs`
  - `src/Aouda.Engine.Replication/NodeConfig.cs`
  - `src/Aouda.Engine.Replication/ReadPreference.cs`
  - `src/Aouda.Engine.Replication/Streaming/WalStreamServer.cs`
  - `src/Aouda.Engine.Replication/Streaming/WalStreamClient.cs`
  - `src/Aouda.Engine.Replication/Replay/ReplicaStateMachine.cs`
  - `src/Aouda.Server/Startup/ReplicationHostedService.cs`
  - `src/Aouda.Server/Controllers/ReplicationController.cs`
  - `src/Aouda.Server/Controllers/QueryController.cs`
  - `src/Aouda.Server/Controllers/TablesController.cs`
  - `src/Aouda.Server/Services/WriteConcernService.cs`
  - `src/Aouda.Server/Middleware/WriteGuardFilter.cs`
  - `src/Aouda.Protocol/Messages.cs`
  - `src/Aouda.Protocol/ProtocolConstants.cs`
  - `src/Aouda.Client/AoudaClient.cs`
  - `src/Aouda.Client/RemoteTableQuery.cs`
  - `../aouda-client-ts/src/admin/replication.ts`
  - `../aouda-client-ts/src/admin/replication-types.ts`
- Tests:
  - `tests/Aouda.Engine.Replication.Tests/`
  - `tests/Aouda.Server.Tests/ReplicationIntegrationTests.cs`
  - `tests/Aouda.Server.Tests/QueryReadPreferenceTests.cs`
  - `tests/Aouda.Server.Tests/HiddenReplicaQueryTests.cs`
  - `tests/Aouda.Server.Tests/ReplicationControllerTests.cs`
  - `../aouda-client-ts/tests/admin.test.ts`

## 2.20 What is missing from this document? (meta completeness)

- This document does not include complete multi-node deployment manifests (container/Kubernetes examples); it focuses on implementation behavior and API/config truth.
- This document calls out stale backlog drift (BL-024) but does not update backlog entries itself.
- Client ergonomics for write concern and lag-aware read preference thresholds are documented as missing; once SDK/API surfaces land, sections `2.10` and `2.11` should be updated immediately.
