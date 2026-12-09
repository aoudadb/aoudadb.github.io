---
title: "Partitioning and Multi-tenancy"
nav_order: 10
parent: "Guides"
---

# Aouda Functionality: Partitioning and Multitenancy

Document status: Approved baseline
Primary owner: Aouda maintainers
Last updated: 2026-10-27

Coverage phases: P4, P6, P7, P12, P14, P45
Primary task folders: `docs/tasks/P4/`, `docs/tasks/P6/`, `docs/tasks/P7/`, `docs/tasks/P12/`, `docs/tasks/P14/`, `docs/tasks/P45/`
Related functionality docs: `docs/dev/Functionality-Overview.md`, `docs/dev/Functionality-Auth-And-Authorization.md`, `docs/dev/Functionality-Storage-And-Persistence.md`, `docs/tasks/P45/P45-PruningAndShape-Overview.md`, `docs/dev/Partitioning-Ingest-And-Pruning-Analysis.md` (both in the `aouda` engine repository)

## Start Here

If your question is "Should this table be partitioned at all?" — start there, because it is the decision
every other section on this page assumes you have already made:
- [`Should this table have a partition key?`](#should-this-table-have-a-partition-key-p45)

If your question is "How do I use partitioning and multitenancy right now?", start with:
- `2.3 Defaults and zero-config behavior`
- `2.10 Configuration and settings reference`
- `2.11 API and CLI coverage reference`

If your question is "What is implemented vs missing?", jump to:
- `2.4 Availability status`
- `2.5 Phase coverage matrix`
- `2.6 Capability coverage matrix`
- `2.11 API and CLI coverage reference` (including missing API matrix)
- `2.18 Known gaps and undone work`

---

## 2.1 Why this functionality exists

Partitioning and multitenancy exist to make a single Aouda deployment practical for many independent workloads without giving up correctness or operational control.

- User problem solved:
  - Isolate tenant/workload data with partition keys and explicit query scoping rules.
  - Host multiple logical databases under one server process while preserving isolation.
  - Keep read/write APIs explicit about the database boundary (no accidental cross-database routing).
- Operational outcomes:
  - Better storage layout for skewed tenant distributions (`Auto`, `Shared`, `Dedicated`).
  - Per-database lifecycle, memory budgets, health, and metrics.
  - Clear security envelope: database-level routing, and row conditions (a statement's `where`) that scope a principal to the partitions it may reach.
- Scope boundaries:
  - This document covers partition key modeling, partition storage/routing/enforcement, database isolation/routing, and partition-level authorization interactions.
  - It does not claim fully shipped "all-language parity" for every advanced admin/security surface.
  - It does not claim all retrospective-partitioning phase-2 strategies are production-wired.

## 2.2 Discovery and navigation map

### Question -> section map

| If you need to know... | Go to section |
|---|---|
| **Should this table be partitioned at all?** | [`Should this table have a partition key?`](#should-this-table-have-a-partition-key-p45) — read this before anything else on the page |
| What defaults apply if I do nothing? | `2.3 Defaults and zero-config behavior` |
| How do I build a per-user live feed on a partitioned table? | [`Live subscriptions on a partitioned table`](#live-subscriptions-on-a-partitioned-table) |
| What is shipped vs planned vs reserved? | `2.4 Availability status` |
| Which phase delivered which capability? | `2.5 Phase coverage matrix` |
| Overall feature completeness | `2.6 Capability coverage matrix` |
| How partitioning and multidb fit together conceptually | `2.7 Core concepts and mental model` |
| Runtime implementation paths | `2.8 How Aouda implements it` |
| Full setting and option surface | `2.10 Configuration and settings reference` |
| .NET / TypeScript / HTTP coverage | `2.11 API and CLI coverage reference` |
| Operator guidance and diagnostics | `2.13 Operations and observability`, `2.14 Troubleshooting by symptom` |
| Explicit undone work | `2.18 Known gaps and undone work` |

### Role-based map

| Role | Start with |
|---|---|
| App developer | `2.3`, `2.11`, `2.12` |
| Platform operator / DBA | `2.10`, `2.13`, `2.14`, `2.18` |
| SDK maintainer (.NET/TS) | `2.11`, `2.16`, `2.17` |
| Engine contributor | `2.5`, `2.6`, `2.8`, `2.19` |

### Source map

- Task/report evidence:
  - `docs/tasks/P4/P4-EpicF-Task1-PartitionStorageInfrastructure-Report.md`
  - `docs/tasks/P4/P4-EpicF-Task2-PartitionQueryEnforcement-Report.md`
  - `docs/tasks/P4/P4-EpicF-Task3-AutoPromotionSharedPartitions-Report.md`
  - `docs/tasks/P4/P4-EpicG-BL005-RetrospectivePartitioning-Report.md`
  - `docs/tasks/P6/P6-EpicA-Task2-DatabaseRegistryAndMetadata-Report.md`
  - `docs/tasks/P6/P6-EpicA-Task3-DatabaseManager-Report.md`
  - `docs/tasks/P6/P6-EpicB-Task1-ServerStartupAndDatabaseScopedRoutes-Report.md`
  - `docs/tasks/P6/P6-EpicB-Task3-ServerConfigurationForMultipleDatabases-Report.md`
  - `docs/tasks/P6/P6-EpicC-Task1-WireProtocolDatabaseField-Report.md`
  - `docs/tasks/P6/P6-EpicC-Task2-CSharpClientMultiDatabase-Report.md`
  - `docs/tasks/P6/P6-EpicF-Task1-PerDatabaseMemoryBudgets-Report.md`
  - `docs/tasks/P6/P6-EpicF-Task2-PerDatabaseMonitoringAndMetrics-Report.md`
  - `docs/tasks/P7/P7-Task8-MultiDatabaseScenarios-Report.md`
  - `docs/tasks/P12/P12-TaskG1-PLSFlagAndConfiguration-Report.md`
  - `docs/tasks/P12/P12-TaskG2-PlsEnforcement-TokenClaimToPartitionRouting-Report.md`
  - `docs/tasks/P12/P12-TaskG4-PlsCrossPartitionRateLimiting-Report.md` (history: the limiter it describes is gone, **BL-1227, 0.9.0**)
  - `docs/tasks/P14/P14-TaskS4-EnhancedPLS.md`
- Design references:
  - `docs/decisions/0009-partitioning-multitenancy.md`
- Core code:
  - `src/Aouda.Engine.Catalog/Policies.cs`
  - `src/Aouda.Engine.Catalog/CatalogModels.cs`
  - `src/Aouda.Engine.Api/Query/PartitionEnforcer.cs`
  - `src/Aouda.Engine.Api/Query/PartitionKeyExtractor.cs`
  - `src/Aouda.Engine.Api/TableQuery.cs`
  - `src/Aouda.Engine.Storage/Partition/PartitionRouter.cs`
  - `src/Aouda.Engine.Storage/Partition/PartitionVolumeTracker.cs`
  - `src/Aouda.Engine.Storage/Partition/PartitionPromoter.cs`
  - `src/Aouda.Engine.Storage/Registry/DatabaseRegistry.cs`
  - `src/Aouda.Engine.Api/DatabaseManager.cs`
  - `src/Aouda.Server/Controllers/DatabasesController.cs`
  - `src/Aouda.Server/Controllers/QueryController.cs`
  - `src/Aouda.Server/Controllers/TablesController.cs`
  - `src/Aouda.Protocol/Messages.cs`
  - `src/Aouda.Protocol/Schema/TableMessages.cs`
  - `src/Aouda.Server/Configuration/AoudaServerOptions.cs`
  - `src/Aouda.Server/Configuration/DatabaseConfigSection.cs`
- Client code:
  - `.NET`: `src/Aouda.Client/RemoteTableQuery.cs`
  - TypeScript: `../aouda-client-ts/src/client.ts`, `../aouda-client-ts/src/query-builder.ts`, `../aouda-client-ts/src/tables.ts`, `../aouda-client-ts/src/databases.ts`
- Test evidence:
  - `tests/Aouda.Engine.Api.Read.Tests/TableQueryPartitionTests.cs`
  - `tests/Aouda.Server.Tests/PartitionEnforcementIntegrationTests.cs`
  - `tests/Aouda.Server.Tests/NestedPartitionIntegrationTests.cs`
  - `tests/Aouda.Server.Tests/PartitionLevelSecurityEnforcementIntegrationTests.cs`
  - `tests/Aouda.Testing.Tests/AoudaTestServer_MultiDatabase.cs`

## 2.3 Defaults and zero-config behavior

If you create a table/database without tuning partition or multidb options:

- Partitioning:
  - No partition key means standard non-partitioned storage path.
  - If partitioned, `PartitionOptions` defaults are active (`StorageMode = Auto`, `RequirePartitionFilter = true`, promotion thresholds enabled). Out-of-order (late) rows need no setting: they are flushed like any other row and visible at once.
- Query safety:
  - Partition-filter enforcement is on by default for partitioned tables unless explicitly disabled.
  - Reading a partitioned table without a filter on its partition key requires an explicit opt-in: `crossPartitionAccess` on that source (**Query-3, next train**: `from.crossPartitionAccess` or `joins[i].source.crossPartitionAccess`, `.WithCrossPartitionAccess()` on a C# `Source`, `source(…).crossPartitionAccess()` in the TypeScript client; per call on a named query; `cross_partition_access` on a named subscribe). The flag is a **cost waiver** for the scan guard, never a grant (**BL-1227, 0.9.0**): it is ignored on the data-plane listener, so a browser cannot use it. See [the flag](#the-crosspartitionaccess-flag-a-cost-waiver-never-a-grant) and the browser-tier rule [partition-filter rule](#partition-filter-rule-p40).
- Multitenancy:
  - Database-scoped HTTP routes are the default API shape.
  - Database creation defaults to durability `strict` (WAL written through; **Lead S26, 0.6.0**), replication mode `Replicate`, default temperature `Auto`.
  - Per-database memory cap is unlimited unless configured (`MaxMemoryShareBytes = null`).

| Setting / behavior | Default | Allowed values | Practical impact |
|---|---|---|---|
| `PartitionOptions.StorageMode` | `Auto` | `Auto`, `Dedicated`, `Shared` | Starts shared, can promote heavy partitions to dedicated paths |
| `PartitionOptions.RequirePartitionFilter` | `true` | `true`, `false` | Safer and usually faster partitioned-table queries by default |
| `PartitionOptions.PromotionRowThreshold` | `10_000_000` | Non-negative integer | Auto-promotion can trigger at high row volume. Declarable on the schema (`promotionRowThreshold`) and mutable after table creation. |
| `PartitionOptions.PromotionByteThreshold` | `1_000_000_000` | Non-negative integer (bytes) | Auto-promotion can trigger at high byte volume. Declarable on the schema (`promotionByteThreshold`) and mutable after table creation. |
| `PartitionOptions.InitialBucketCount` | `16` when every partition-key column carries a bounded time-truncation `partitionFunction`; **`128`** otherwise (P45) | Integer ≥ 1 | Shared-partition hashing starts with this many buckets. Declarable on the schema (`initialBucketCount`, `Auto`/`Shared` tables only) but **fixed for the life of the table** — see [Choosing `initialBucketCount` at scale](#choosing-initialbucketcount-at-scale-p45). |
| `TableOptions.PkUniqueness` | `Strict` | `Strict`, `Recent`, `BestEffort` | Not a `PartitionOptions` field, but declarable on the schema (`pkUniqueness`, any table) and mutable after creation as of P45 — previously only reachable per bulk-load job. |
| ~~`PartitionOptions.LateArrivalPolicy` / `LateArrivalThreshold`~~ | — | — | Deleted (**BL-762, 0.3.0**): `Delta` behaved as `Inline` and `Reject` was never enforced. A late row is flushed like any other |
| ~~`MigrationOptions.Strategy`~~ | — | — | Removed (**WorkloadCore S17, 0.3.0**): the retrospective migration workers it configured were never started by any production path. A catalog that still carries `"Migration"` loads; the property is ignored |
| `DatabaseOptions.DefaultTemperature` | `Auto` | `Auto`, `HotOnly`, `ColdPreferred` | New tables in that DB inherit auto temperature |
| `DatabaseOptions.Durability` | `strict` | `strict`, `os`, `unlogged`, `memory` | (**Lead S26, 0.6.0**; replaces `EnableWal`) DB writes its WAL through before a write is visible unless set otherwise; see [durability levels](write-durability.md#durability-levels-lead-s26-060) |
| `DatabaseOptions.ReplicationMode` | `Replicate` | `Replicate`, `DoNotReplicate` | DB participates in replication by default |
| `DatabaseOptions.MaxMemoryShareBytes` | `null` | `null` (no cap); or any non-negative `long` (bytes) | No explicit per-database cap unless set |

### Partition-filter rule (P40)

On a partitioned table the guard defaults **on**. A query must include `eq` or `in` on **every** partition-key column. `in` lowers to OR-of-equality and satisfies the guard.

(**Query-3, next train**) The guard is checked **per source**. `from` and every join's `source` must each constrain every partition-key column of **its own table**, in that source's own `filter` or in a `where` conjunct that names that source alone (a `where` that is an `and` is read conjunct by conjunct, whether or not the plan pushes the conjunct into the scan). A joined table is guarded like any other. It is refused at the path of the source at fault, before anything is read. **The caller's row rule never satisfies it**: a role statement's `where` is not a filter the caller wrote, and the refusal is the same for every caller, whatever its grants.

| Shape | Guard |
|---|---|
| `call` `eq` on every partition key | Passes |
| `call` `in` on a partition key (single or composite, with `eq`/`in` on the rest) | Passes |
| Watchlist `Ticker in […] AND Source eq '…'` | Passes — **one** named query |
| `nin`, a range (`gt`, `gte`, `lt`, `lte`), `like` | Fails |
| Composite **prefix** on a query that reads rows | Fails |

A table `events` partitioned by `tenant`, read without a filter, answers `400 PARTITION_FILTER_REQUIRED` with `path` at the source:

<!-- golden: refuse-partition-filter -->
```json
{
  "error": "Table 'events' is partitioned by tenant: filter on it, or set crossPartitionAccess on this source.",
  "code": "PARTITION_FILTER_REQUIRED",
  "path": "/from"
}
```

Pinned by `PartitionFilterRuleTests`, `PartitionFilterRuleDataPlaneTests` and `Query3S06PartitionTests`. The error names the table and its partition key; the engine's own message names the **missing** columns and the satisfying operators.

On the data-plane listener (the browser tier) the guard always decides: the listener ignores `crossPartitionAccess`. Browser-tier alternatives: the watchlist `in` shape, a named query whose own `where` binds the partition key to a parameter, with an `execute` statement that pins that parameter to the caller (below), or an MQ over the universe. Full page: [What a browser-tier read cannot do](browser-tier-read-limits.md#partition-filter-rule).

### The `crossPartitionAccess` flag: a cost waiver, never a grant

(**BL-1227, 0.9.0**) The guard above exists to stop an accidental scan of every partition. `crossPartitionAccess` is how a caller says the scan is intended. It
does one thing, for every credential, on every admin-listener surface: it waives `PARTITION_FILTER_REQUIRED`. It **never widens what the credential
sees**:

- A caller whose `read` statements admit some partitions reads exactly those, with the flag or without it. The statement's `where`
  scopes the rows; it is not a filter the caller wrote, so it does not satisfy the guard (**Query-3, next train**): such a caller filters
  on every partition key in its own query, or sends the flag, and gets the same rows.
- A caller with no `read` statement on the table is refused as before, with or without the flag: `403 AUTH_POLICY_DENIED`. Up to 0.8.0 an
  administrator's credential could read every partition of a protected table by sending the flag, as an audited exception; that read is gone.
  The read of every partition is now a `read` statement with no `where`, such as the built-in roles `reader`, `writer` and `admin` hold.
- A holder of such an unconditional statement still needs the flag to scan a partitioned table without a filter on its key: the statement
  admits the rows, the flag lifts the cost guard.
- It writes no audit row of its own. What is audited is the use of an unconditional statement on a table other statements restrict
  ([`unconditional_access`](../auth/authorization.md#audit)).

Where it is accepted:

| Surface | How | Notes |
|---|---|---|
| HTTP query, branch query | `"crossPartitionAccess": true` **on a source**: `from.crossPartitionAccess`, `joins[i].source.crossPartitionAccess` (**Query-3, next train**) | Per source: each source asks for itself. A top-level `crossPartitionAccess` is refused `400 QUERY_FORM_RETIRED`; `POST …/query/count` is gone (`404`; count with `group.aggregates`) |
| Frame export `POST …/tables/{name}/export` | `"crossPartitionAccess": true` in the body (**Query-3, next train**) | The whole table, under the caller's row rule; frames only |
| Named query: execute and each batch item | `"crossPartitionAccess": true`, **per call** | It waives the guard for **every** source of the definition. In a batch each item asks for itself; there is no batch-wide flag. (**Query-3, next train**) A definition may also carry `crossPartitionAccess` on its own source: that is the author's standing waiver |
| WebSocket and long-poll subscribe, **table** (a `spec`) | `"crossPartitionAccess": true` **on the spec's source**, `spec.from.crossPartitionAccess` (**Query-3, next train**) | Waives the guard for the snapshot. A `cross_partition_access` member on a subscribe that carries a `spec` is refused `QUERY_FORM_RETIRED` (path `/cross_partition_access`): *'cross_partition_access' with 'spec' belongs to the subscribe shape retired in protocol 4; set spec.from.crossPartitionAccess (ADR 0076).* |
| WebSocket and long-poll subscribe, **named query** | `"cross_partition_access": true` on the `subscribe` message | Waives the guard for the snapshot; the one subscribe that still has the message-level member, because a named subscribe sends no spec |
| .NET client | `Source.Table("events").WithCrossPartitionAccess()` in `Query.From(…)` (a `Source` per table; **Query-3, next train**), `.WithCrossPartitionAccess()` on a table query (it reaches `SubscribeAsync` too, as `spec.from.crossPartitionAccess`), `SubscribeOptions.CrossPartitionAccess` (the same member of the spec), `NamedQueriesApi.ExecuteAsync(…, crossPartitionAccess)`, `NamedQueryBatchInput(…, crossPartitionAccess)` | The builder or the options ask; neither cancels the other |
| TypeScript client | `source('events').crossPartitionAccess()` in `client.query(…)`, a table subscription's waiver too (**Query-3, next train**; `SubscribeOptions.crossPartitionAccess` is removed and refused by name), `NamedQueryExecuteOptions`, `NamedQuerySubscribeOptions`, `NamedQueryBatchItem.crossPartitionAccess` | Sent only when `true` |
| Data-plane listener (the browser tier) | **Ignored** | The guard decides; the error says so |

A server that predates this release ignores the field on a subscribe or a named-query call and answers `PARTITION_FILTER_REQUIRED`.

**What the error tells you, per surface** (the engine's message, then the surface's own remedy):

- *Ad-hoc query, admin listener* (**Query-3, next train**): "Table 'events' is partitioned by tenant: filter on it, or set crossPartitionAccess on this source." with `path` at the source (`/from`, or the joined source's own path).

- *Table subscribe, admin listener* (**Query-3, next train**): the ad-hoc query's message, "Table 'events' is partitioned by tenant:
  filter on it, or set crossPartitionAccess on this source.", with `path` at the spec's source (`/spec/from`). The remedy is the
  source's waiver, `spec.from.crossPartitionAccess`, not a member of the message.
- *Named-query call or subscribe, admin listener* (**Query-3, next train**): "Named query '<name>' reads table '<table>', partitioned by
  <keys>, without binding every partition key. Pass crossPartitionAccess with the call (cross_partition_access on the subscribe
  message). In the definition, bind every partition key with eq or in (in its source's filter or its where), or set its source's
  crossPartitionAccess (the author's standing waiver). A waiver waives this guard only: the rows are still the credential's grants."
  The sentence in parentheses is the subscribe's alone.
- *Data-plane listener* (**Query-3, next train**): the same lead, then "crossPartitionAccess with the call is not accepted on the
  data-plane listener (the browser tier, ADR 0009)." and the definition's two remedies as above (its `eq` / `in`, or its source's
  `crossPartitionAccess`: the author's waiver counts on both listeners, the call's flag only on the admin one). The message ends "A role
  statement's where does not satisfy this guard: it reads only the definition's own predicates (ADR 0076 D-13)." A statement's `where`
  is not a remedy ([Option A](#the-per-user-feed) is the way to give a browser its partition key).
- *Where the named refusals point:* a named call's refusal is `400` with no `path`, and `details` reads "Table: <table>, Missing
  partition keys: <keys>"; a named subscribe's `error` message carries no `path` and no `details`. The definition is not the request
  body, so there is no pointer into it (the ad-hoc query and a table subscribe point at `/from` and `/spec/from`).

### Live subscriptions on a partitioned table

**The rule above applies to subscriptions exactly as it does to reads.** A `subscribe` runs a snapshot query first, and that snapshot goes through the same enforcement as `POST /named-queries/{name}/query` — the same code, the same guard. A named query that cannot execute cannot be subscribed to either.

This catches people out because the failure is **late**. The schema applies. The named query deploys. A catalog export lists it. Nothing complains until the first browser subscribes, and then every subscribe fails with `PARTITION_FILTER_REQUIRED`. It reads like a transport bug. It is not one.

**A backend's key is held to the same rule** (**BL-1227, 0.9.0**). An unconditional `read` statement lets it see every partition, but the partition filter is a cost guard and not part of the policy: on a table that requires a partition filter (`PartitionOptions.RequirePartitionFilter`, `true` by default), its `subscribe` needs an `eq` / `in` on every partition-key column in its filter, or a named query that binds them, exactly as a browser's does — or the waiver (`spec.from.crossPartitionAccess` on a table subscribe, `cross_partition_access` on a named one), which waives the guard (a browser's cannot: the data-plane listener ignores it). It then receives every change event that filter admits, in every partition (**BL-1219, 0.9.0**).

#### The per-user feed

The common shape is a table partitioned by the user's own id:

<!-- golden: named-apply (the form) -->
```jsonc
// RoomMembers, partition key: UserId
{ "namedQueries": { "rooms.mine": { "spec": {
    "from": { "table": "RoomMembers" },
    "select": [ { "expr": { "type": "colRef", "col": "RoomId" } } ],
    "limit": 500 } } } }   // fails at first call or subscribe
```

(**Query-3, next train**) A named query is a `spec` plus its `params`. It binds no partition key here, so the guard refuses it however the caller's role is written.

**First check whether this table should be partitioned at all.** A membership, roster, inbox or
presence table typically holds a handful of rows per user and a few thousand rows in total — orders of
magnitude below the line in [Should this table have a partition key?](#should-this-table-have-a-partition-key-p45).
At that size the partition key buys no pruning worth having, and it is the direct cause of this failure.
**Option C removes it**, and for a table of that shape it is the right answer rather than a fallback.

If the table *is* partitioned for volume reasons, every user should still see only their own rows — so
the partition value **is** the caller's identity, and you need Option A or Option B to say so.

**Option A — the definition names the key, the statement pins it to the caller.** (**Query-3, next train**) The definition takes the partition key as a parameter and compares it in its own `where`: that is what satisfies the guard, because the guard reads only what the query itself says, never the caller's row rule. Then give the caller's role an `execute` statement whose `where` binds the same column to the caller. The condition is added to every query, snapshot and subscription of that named query, so a client that sends another user's id gets no rows:

<!-- golden: named-apply (the form) -->
```jsonc
{ "namedQueries": { "rooms.mine": {
    "spec": {
      "from": { "table": "RoomMembers" },
      "where": { "type": "call", "fn": "eq",
                 "args": [ { "type": "colRef", "col": "UserId" }, { "type": "param", "name": "member" } ] },
      "select": [ { "expr": { "type": "colRef", "col": "RoomId" } } ],
      "limit": 500 },
    "params": { "member": { "required": true } } } } }
```

The parameter cannot be called `userId`, `sub` or the like: a name that reads as an identity is refused `NAMED_QUERY_IDENTITY_PARAM` at apply, because a caller never chooses another principal. The role's statement:

<!-- declaration-example -->
```json
{
  "version": 1,
  "databases": {
    "auth": {
      "kind": "auth",
      "roles": {
        "member": {
          "statements": [
            { "actions": ["execute"], "resources": ["chat/query/rooms.mine"],
              "where": { "and": [ { "column": "UserId", "op": "eq", "principal": "id" } ] } }
          ]
        }
      }
    },
    "chat": { "kind": "data", "authDatabase": "auth", "schema": "schema/chat.aouda.schema.json" }
  }
}
```

Three things that are easy to get wrong here:

- The **definition** has to constrain **every** partition-key column with `eq` or `in` (the statement's condition scopes the rows and does
  not count). One on another column leaves the guard unsatisfied.
- **A named query reads its `execute` statement, a table read its `read` statement.** A `read` statement on the table does nothing for
  `rooms.mine`, and the `execute` statement does nothing for an ad-hoc query. A backend that queries the table directly needs the same
  `where` on a `read` statement.
- A missing attribute, a value that does not bind to the column's type, or several values under `eq` match **no row**: the answer is empty, not
  an error. With a list, write `"op": "in"` and `"principal": "attributes.<name>"`.

**Option B — bind it in the definition, without the statement.** Take the partition key as a parameter the caller supplies, as in Option A but with no pinning statement. Simpler to set up, but the value now comes from the client, so authorization has to come from somewhere else (the `where` of the `execute` statement) — otherwise any user can pass another user's id.

**Option C — drop the partition key and authorize by row.** Remove `partitionKey` entirely, put
`clusterColumns` on the table's time column if reads are time-ordered, and keep Option A's statement as it is. The guard
disappears with the partition key, so `params: {}` on the named query is legal again, and the statement's `where` scopes every read
*and* every subscribe:

```jsonc
{
  "tables": {
    "RoomMembers": {
      "clusterColumns": ["JoinedAt"]
    }
  }
}
```

The statement is **in `aouda.json`** (or written through the [access routes](../reference/http-api.md#access-routes)), not in the schema
file: a table carries no security of its own. See [Row conditions](../auth/authorization.md#row-conditions).

**A row condition does not require a partitioned table.** This is the part that surprises people: a `where` with
`"principal": "attributes.<name>"` reads the caller's attribute and adds an
ordinary `IN` predicate on a named column. It never consults the partition router, so it works exactly the
same on an unpartitioned table. An attribute's values are values *within the principal* — they are
not a claim about the table's physical layout. That is what lets a "user belongs to many rooms" app keep
attribute-based authorization while dropping partitioning it does not have the volume to justify.

Without one of these three, the definition can never execute for a user-token caller. That is worth stating plainly, because the runtime error suggests a flag. On the admin listener a named query takes the flag **per call** (`crossPartitionAccess` on the call or batch item, `cross_partition_access` on its subscribe) and a table subscribe takes it on its spec's source (`spec.from.crossPartitionAccess`; **Query-3, next train**), and the error names whichever applies (**BL-1227, 0.9.0**; see [the flag](#the-crosspartitionaccess-flag-a-cost-waiver-never-a-grant)). A browser-tier caller cannot use it: the data-plane listener ignores it, so those three options are the only ways to a runnable definition there.

#### Which one you want

| You want | Use |
|---|---|
| A small membership / roster / inbox table, whatever the policy | **Option C** — no partition key, a `where` on the user column; the guard never applies |
| Each user sees only their own rows, on a table partitioned for volume | **Option A** — the definition names the key, the statement pins it to the caller; the client cannot override it. **Option C also works here** — see below |
| A caller legitimately reads several partitions they own | Option B with an `in` over a list parameter, plus an `execute` statement whose `where` checks the values — or Option A / C with `"op": "in"` and an attribute that lists them |
| A trusted backend reads across all partitions | A principal with an unconditional `read` statement, with `crossPartitionAccess`: an ad-hoc query, a named-query call or a `subscribe` with the waiver set — or a filter on every partition key (or a named query binding them). The statement admits the rows, the flag lifts the partition filter (**BL-1227, 0.9.0**) |
| A browser reads across all partitions | Not available — see [browser-tier read limits](browser-tier-read-limits.md#partition-filter-rule) |

**Option C is not the "small table" option.** It is listed first for small tables because there the
partition key should not exist at all. On a table that *is* partitioned, a statement's condition on the
partition key scopes the rows and is no filter the caller wrote: since Query-3 it does not satisfy the guard (**Query-3, next
train**), so the query itself still has to bind the key (Option A). Choose the layout on volume and the statements on
policy — they are independent.

See [Access control](../auth/authorization.md) for identity sources and how the injected predicate is resolved.

### A subscription that spans partitions

(**BL-1227, 0.9.0**) A `subscribe` on a partitioned table with no filter on its partition key is refused with `PARTITION_FILTER_REQUIRED`, as a query is. To
subscribe across partitions on purpose, set **`crossPartitionAccess: true` on the spec's source**, `spec.from.crossPartitionAccess`
(**Query-3, next train**; it was `cross_partition_access: true` on the `subscribe` message, which a subscribe that carries a `spec` now
refuses `QUERY_FORM_RETIRED`). In the SDKs: `.WithCrossPartitionAccess()` or `SubscribeOptions.CrossPartitionAccess` in the .NET client,
`source('events').crossPartitionAccess()` in `client.query(…)` in the TypeScript client. A **named**-query subscribe still takes
`cross_partition_access: true` on its message (`crossPartitionAccess` in `NamedQuerySubscribeOptions`), because it sends no spec. The
waiver covers the guard for the snapshot and nothing else, so
what the subscription sees is decided by the caller's `read` statements (for a named query, its `execute` statements):

| The statement's `where` | Snapshot and events with the flag |
|---|---|
| None (unconditional; the built-in roles) | Every partition of the table. Events of partitions **created after** the subscription started are delivered too |
| `in` / `eq` on the partition column, from an attribute or a literal | Exactly the partitions it admits; an event in another partition is not delivered |
| `eq` on the partition column, from `principal.id` | The caller's own partition only |
| No statement on the table or query | Refused, as for the same query; the flag does not change that |
| Any, on the data-plane listener (a browser) | The flag is ignored: the guard decides |

A subscription's snapshot is what an HTTP query by the same credential returns, and every live event follows the same rule. If a
caller's statements change while it is subscribed, the session is re-keyed on the first event after the change; a **widening is
not re-snapshotted** — rows that became visible are not pushed, events from the re-key on are — so resubscribe to read them. See
[Real-time](real-time.md) and [Row conditions](../auth/authorization.md#row-conditions).

### Partition and bucket pruning (P45)

The rule above decides whether a query on a partitioned table is **allowed**. This section decides how
much of the table it actually **reads**.

As of P45, a query against a partitioned table eliminates every segment its predicate proves cannot
match — *before* that segment is opened — whenever the predicate constrains the partition key with `eq`
or `in` (including a constrained prefix of a composite partition key):

- **This is exact, not a probabilistic narrowing.** A segment that is eliminated is a proven non-match,
  not a low-probability one — the same guarantee whether the table is in `Dedicated` storage (one
  directory per key) or `Auto`/`Shared` storage (a hash bucket shared by many keys).
- **A range predicate (`gt`, `lt`, `between`, and similar) never eliminates a hash bucket.** Hashing
  destroys the ordering a range comparison depends on, so a shared-bucket table gets no extra pruning from
  a range condition on the partition key — this is a correctness property of hashing, not a current
  limitation. Only an `eq`/`in`-constrained key can eliminate a bucket.
- **A key that is promoted to its own dedicated directory while a query is already running is still
  found.** Pruning always consults the table's current routing state, never a value fixed when the query
  started.
- **A promoted key's earlier rows stay in its shared bucket** (**ColumnarRead, 0.3.0**). Promotion
  no longer migrates a key's historical rows into its dedicated directory; only rows written after the
  promotion land there. The bucket's rows are still read, so a query on that key returns both.
- **Every key type prunes** (**BL-1194, 0.9.0**). An `eq` or `in` on a `Guid`, `UInt16`, `UInt32`,
  `UInt64` or `Float32` partition key used to read every partition (the rows were right, the read was
  not narrowed); it now reads only the partitions its values name, like a string or integer key. One
  exception, on purpose: a floating-point key's `-0.0` and `0.0` are two partitions that compare equal,
  so an equality on a zero reads every partition rather than guess which one holds its rows.
- An `eq` or `in` on a key column with a time function prunes by the function's partition name (the day, hour, minute, week, month, or year the writer stored), and a query for one timestamp reads that partition's rows and still drops every other cold partition (**BL-1205, 0.9.0**).
- This is a distinct mechanism from cluster-column pruning (physical column statistics on non-partition
  columns) — the two operate on different inputs and are reported separately (see `2.13`).

**What this changes in practice:** a single-key lookup on a partitioned table used to scan every segment
in the table regardless of storage mode. It now reads only the one partition directory (`Dedicated`) or
the one hash bucket (`Auto`/`Shared`) that key routes to — see [Choosing `initialBucketCount` at
scale](#choosing-initialbucketcount-at-scale-p45) for how many segments that bucket actually holds, which
is a separate question pruning alone does not answer.

A query on a partitioned table that scans without this elimination firing — no partition-key filter, a
range predicate on the partition key, or an unsupported predicate shape — logs one advisory warning naming
the reason, unless the scan was an explicit, intentional cross-partition read (see `2.13`).


## 2.4 Availability status (implementation honesty)

### Available now

- Partition key model:
  - Composite partition keys via `PartitionKeyOrder`.
  - Partition metadata persisted in catalog models.
- Partition storage/routing:
  - `PartitionStorage` modes (`Auto`, `Dedicated`, `Shared`).
  - Nested partition directory routing and shared-bucket hashing (`XxHash64`).
  - Auto-promotion pipeline with queue/in-progress tracking and WAL hooks.
- Partition query enforcement:
  - Partition-filter required by default for partitioned tables.
  - Explicit cross-partition flag (a cost waiver, **BL-1227, 0.9.0**), per source since **Query-3, next train**, in the protocol and both SDKs' builders, on queries, named queries and subscriptions.
- Multi-database architecture:
  - `DatabaseRegistry` persisted metadata under server scope.
  - `DatabaseManager` runtime engine-per-database orchestration.
  - Database-scoped server routes (`/api/databases/{db}/...`) for data and schema operations.
  - Required `database` field in database-scoped protocol messages.
- Per-database operations:
  - Per-db options (`MaxMemoryShareBytes`, temperature default, WAL, replication mode) through startup config and create-db API.
  - Per-db memory coordination and server memory view.
  - Per-db monitoring/health surfaces from P6.
- Access interaction:
  - A statement's `where` on a partition column scopes reads and writes and prunes partitions (**BL-1464, 0.16.0**). (**Query-3, next train**) It no longer satisfies the partition-filter guard: the guard reads only the query's own predicates ([Option A](#the-per-user-feed)).
  - A table has no security options of its own (`SCHEMA_UNKNOWN_MEMBER` in a schema document).
  - Audit logging of every use of an unconditional statement on a restricted table (`unconditional_access`); there is no cross-partition rate limiter.

### Planned / proposed

- Broader SDK parity for complex query-shape helpers remains iterative.
- Retrospective partition migration: the never-started migration workers and `MigrationOptions` were removed (**WorkloadCore S17, 0.3.0**); the supported route is the manual one (BL-300).

### Reserved / not yet wired

- No reserved option on this page.

## 2.5 Phase coverage matrix

| Phase | Tasks/Reports | Delivered capability | Undone/deferred | Backlog link |
|---|---|---|---|---|
| P4 | Epic F Task1/2/3 reports, Epic G BL005 report | Partition metadata model, storage router, query enforcement, auto-promotion, retrospective partitioning baseline | Advanced retrospective migration strategy wiring (phase-2 strategy intents) | `docs/BACKLOG.md` (retrospective follow-up context + BL-044 related helper scope) |
| P6 | Epic A/B/C/F reports | Multi-database registry/manager/routes, database field in protocol, client multidb wiring, per-db config/memory/metrics | Further API ergonomics and parity surfaces continue in follow-up work | `docs/BACKLOG.md` |
| P7 | `P7-Task8-MultiDatabaseScenarios-Report.md` | Scenario validation of multi-db lifecycle, isolation, WAL recovery, memory budget, route behavior | Some scenario breadth noted as partial in report (table durability override limitations) | `docs/BACKLOG.md` |
| P45 | `docs/tasks/P45/P45-PruningAndShape-Overview.md` (sessions S01–S08) | Exact partition-key and hash-bucket segment pruning; cached segment discovery; background cold-segment coalescing so streaming-write segment shape stops decaying; declarable `initialBucketCount`/promotion thresholds/`pkUniqueness` with a cardinality-derived default; byte-sized page splitting for cheaper materialization | Bucket-count rebalancing of an existing table; partial-bucket accrual across a bulk-load `:commit` boundary | `docs/BACKLOG.md` BL-300 (manual migration route), BL-381 (deferred) |

## 2.6 Capability coverage matrix

| Capability | Implemented | Partial | Missing | Primary evidence | Notes |
|---|---|---|---|---|---|
| Composite partition key declaration (`PartitionKeyOrder`) | Yes | No | No | P4 F1 report + `CatalogModels.cs` + schema DTOs | Works for single and multi-column partition keys |
| Partition storage modes (`Auto`/`Dedicated`/`Shared`) | Yes | No | No | P4 F1 report + `Policies.cs` + `PartitionRouter.cs` | Publicly configurable in create-table protocol field |
| Shared-bucket routing + nested dedicated paths | Yes | No | No | `PartitionRouter.cs` + P4 F1 report | Dedicated path supports multi-level directories |
| Auto-promotion shared -> dedicated | Yes | No | No | P4 F3 report + `PartitionVolumeTracker.cs` + `PartitionPromoter.cs` | Queue/in-progress/wal-callback flow implemented |
| Partition-filter-required query guard | Yes | No | No | P4 F2 report + `PartitionEnforcer.cs` + `TableQuery.cs` | Default safety on partitioned tables |
| Explicit cross-partition query opt-in (a cost waiver, **BL-1227, 0.9.0**) | Yes | No | No | `from.crossPartitionAccess` and `joins[i].source.crossPartitionAccess` in the query spec (**Query-3, next train**), a `Source` waiver in both SDKs; per call on named queries; a table subscribe's is `spec.from.crossPartitionAccess`, a named subscribe's `cross_partition_access` on the message | Never widens what a credential sees |
| Retrospective partitioning baseline | Yes | Yes | No | P4 BL005 report + policy model | Strategy surface exists; some strategy fields remain phase-2 intent |
| Multi-database registry and lifecycle state machine | Yes | No | No | P6 A2 report + `DatabaseRegistry.cs` | Persistent registry with create/drop transitions |
| Multi-engine routing per database | Yes | No | No | P6 A3 report + `DatabaseManager.cs` | One active engine per active database |
| Database-scoped HTTP routes | Yes | No | No | P6 B1 report + server controllers | Flat pre-P6 routes removed from primary path |
| Required `database` field in protocol requests | Yes | No | No | P6 C1 report + `Messages.cs` + `TableMessages.cs` | Guarded by route/body consistency checks |
| Per-db config and startup auto-provisioning | Yes | No | No | P6 B3 report + `AoudaServerOptions.cs` + `DatabaseConfigSection.cs` | Supports memory/temp/WAL/replication config keys |
| Per-db memory budget coordination | Yes | No | No | P6 F1 report + server memory manager wiring | Works with server-wide cap model |
| Partition-key and hash-bucket segment pruning | Yes | No | No | P45 overview + S02 report | Exact for `eq`/`in`/constrained composite prefix; never prunes a bucket on a range predicate |
| Background cold-segment coalescing | Yes | No | No | P45 overview + S05 report | Steady-state, not a one-off repair; keeps streaming-write segment shape from decaying indefinitely |

## 2.7 Core concepts and mental model

- Database boundary:
  - A Aouda server hosts multiple named databases; each database has its own catalog/tables/WAL area and runtime engine instance.
- Partition boundary:
  - A partitioned table groups rows by one or more partition key columns (`PartitionKeyOrder`).
- Storage mode:
  - `Dedicated`: each partition gets its own directory.
  - `Shared`: partitions hash to shared buckets.
  - `Auto`: starts shared and promotes high-volume partitions to dedicated.
- Partition key values (**BL-1184, 0.9.0**):
  - Every value of the key columns is a partition, including null (of any type) and the empty string, and each reads back as
    itself. Before, an empty-string key was taken for "no partition" (a `Dedicated` table keyed `""` became unreadable after its
    first cold merge), the string `"_null_"` shared null's partition, a null of a number key shared the partition of 0, and a `|`
    inside a value of a composite key moved the split.
  - Under `partitions/`, a partition's directory is its key, one level per key column. A null is `_null_`, the empty string
    `_empty_`, and `%`, `|`, `/`, `\`, `:`, `*`, `?`, `"`, `<`, `>`, control characters, a leading `_` and a trailing dot or space are
    written as `%XX` (UTF-8). Ordinary values (tickers, numbers, the time functions' dates) are written as they are.
  - (**BL-1189, 0.9.0**) A key is the value the column stores, however a write gives it. A bulk load keyed a key column by
    the value as sent, so a `DateTime` for a `Timestamp` or `Date` key landed in a partition named by its text
    (`01/02/2026 03:04:05`, to the second; an ISO-8601 string by the string) rather than the one an insert of the same value uses,
    and an equality on the key did not find those rows; with a time function, a `DateTimeOffset` was truncated on its own clock
    (`01:00+02:00` on 2 January into `2026-01-02`, where an insert of it lands in `2026-01-01`) and an ISO-8601 string was refused. It
    now keys them by the stored value (UTC ticks, days). A `UInt64` key's values above the `Int64` range were named by their signed
    bits (`18446744073709551615` as `-1`). A `Double` key's `-0.0` and `0.0` are two partitions; an equality on either now reads both,
    as the comparison says it should, where a cold read found only one. The same holds for an equality whose constant is of another
    type than the key (`Key = 1` on a `Bool` key, a `double` on a `UInt64` or `Int64` key): it reads every partition rather than the
    one named by the constant's text, which a cold read could miss.
  - A data directory of any other catalog format than the build's is refused at start with both versions named, and there is no migration (export with the build that wrote it, load into a fresh directory). The current format is stated in [Storage](storage.md#27-core-concepts-and-mental-model).
- Query safety boundary:
  - Partitioned-table queries usually must include full partition-key equality filters unless explicit cross-partition access is requested.
- Security boundary:
  - A statement's `where` adds identity-derived scoping on top of query enforcement: a literal, `principal.id` / `principal.name`, or an attribute's values.
  - The condition is compiled into the query's own predicate, so it prunes as a filter the caller wrote would.
- Runtime invariants:
  - Route database must match body database for scoped request DTOs.
  - Partition enforcement decisions occur before table query execution.
  - Reads that an unconditional statement admits on a restricted table are explicit and observable (`unconditional_access`); the cross-partition flag is a cost waiver and changes no one's visibility.

### Should this table have a partition key? (P45)

Answer this before choosing a storage mode or a bucket count — those questions only arise once this one
is settled, and for a large share of application tables the answer here is **no**.

A full segment is on the order of **1 000 000 rows**. Two divisions use that number, and they answer
different questions. The first decides whether to partition at all:

> **Partition only when the table's total row count, divided by one full segment, is comfortably more
> than one.** That quotient is the most buckets the table can hold before a bucket is only a fraction of
> a segment. A result near one means a partition key buys no pruning: the whole table is already a
> handful of segments.

Use the size the table will actually reach, not the size on the day it is created — `partitionKey` cannot
be added later without a drop and a reload. A quotient that is still only a handful at that size is no:
there is nothing for the buckets to separate.

**Rows per key is not this test.** A key that holds a few hundred rows, or a few thousand, is a normal
shared-bucket key once the table is large enough for those keys to share full segments. The
million-rows-per-key figure is the next question, and it chooses a storage mode:

> **Give a key its own directory (`Dedicated`) only when every key will hold at least one full segment's
> worth of rows.** Below that, a directory per key is a small segment per key. Background coalescing
> (`2.13`) merges segments that share a bucket, or that share one dedicated key. It cannot merge across
> buckets, and it cannot merge across partition keys, so a key that never reaches a full segment stays a
> small segment however the loads are sized. `Auto`/`Shared` avoids that by hashing many small keys into
> one bucket — provided the bucket count stays under the quotient above.

| Table shape | Rows per key | Full buckets the table can hold | Right choice |
|---|---|---|---|
| **1 million rows, 20 thousand distinct keys** (a chat app's rooms, a SaaS app's small tenants, a membership or roster table) | **~50** | **~1** | **No `partitionKey`.** Add `clusterColumns` on the time column if reads are time-ordered. See below |
| 200 million rows, 1 million distinct keys | ~200 | ~200 | Partition; `Auto`/`Shared` with a moderate bucket count. Each key is far short of a segment; the buckets are not |
| 10 billion rows, 10 thousand distinct keys | ~1 000 000 | ~10 000 | Partition; `Dedicated`. Each key is itself about one full segment |

A key that clears the first line still has to be one the reads name. Pruning on it is exact for `eq` and
`in`, and a range does not select a hash bucket. The same row counts justify three different layouts,
depending on what is read:

| What you read | The shape | Layout |
|---|---|---|
| A time window, naming no key. Or the whole table is only a handful of segments | A chat room, a screener, "the last hour of every sensor" | **No `partitionKey`.** `clusterColumns` on the time column. If rows older than a window are irrelevant, declare [retention](retention.md) — its time column has to lead the cluster list |
| One key's history, and the recent tail of it, and each key holds thousands of rows rather than millions. The load is a day of every key | A daily close or a curve: 20 000 keys, one row a day, 7 000 days — 140 million rows | **Partition, `Auto`/`Shared`, bucket count near the ceiling** (here about 140, so the default 128). `clusterColumns` on the time column (**BL-1180, 0.9.0**; up to 0.7.1, list the key and then the time column, so the key is in both lists). See below |
| Tens of millions of rows in a single key | An FX or equity tick tape, per ticker | **Partition, and `Dedicated`** — or leave `Auto`, which promotes a key past 10 million rows or 1 GB. `clusterColumns` on the time column only. [Market data](market-data.md) is this fixture |

A partition key is not a cluster column, but on a shared bucket it orders the rows first. Declaring `partitionKey` routes a row to a directory or a bucket. A shared bucket holds many keys, so it is written and merged in partition-key order (by the key's value) and then cluster order, and each key keeps one run (**BL-1180, 0.9.0**). A dedicated directory of a plain key is already one key, so its order is the cluster order. A key derived by a function (`TruncateToDay` and the like) is not the column's value, so its directories and buckets are merged in cluster order alone. Either way the time column is the only cluster column you need. Up to 0.7.1 the background merge ordered by `clusterColumns` alone, and the flush ordered a non-string or multi-column key by its text. A shared table whose chart is one key's history on those versions names the key twice: as `partitionKey`, and as the first `clusterColumns` entry, followed by the time column. That layout still works.

**A daily history is not "cluster on the key and skip the partition."** A load of one day of every key
seals as its own segment. Merging combines small segments and then stops, so one key's days sit together
inside each chunk, and every chunk still holds every key. The run directory finds that key's rows
([Query](query.md)), but the read opens every chunk, and each chunk's directory lists every key. At the
20 000-key shape that is thousands of segments for one chart. A shared bucket holds a share of the keys,
so the same chart opens only that bucket's chunks, and each directory lists only those keys. `Dedicated`
is the wrong fix there: a key of 7 000 rows never fills a segment, and a day of every key creates one
segment per key for the merger to clean up. The merge keeps the bucket in key order, so the per-key
runs survive it (**BL-1180, 0.9.0**). Up to 0.7.1, partitioning without the key in `clusterColumns`
lost them: the merge rewrote the bucket into time order, and the chart read every row in the bucket.

**Ticks are the other way round.** A ticker with tens of millions of rows fills its own segments, so a
directory per ticker costs nothing and a chart of that ticker reads that directory. Clustering on time
only is right there: the directory is one ticker, and the merge keeps the tail in the latest segments.
Copying that layout onto the daily-history shape — or the daily-history layout onto a tick tape — is how
a table comes out slow. The market-data schema is the tick shape; it says so.

**Sensors, where old rows do not matter,** follow the first row. Retention drops whole segments only when
the time column leads `clusterColumns`, which gives up a per-key run. A partition key belongs on that
table only when a recent window of every sensor is still many segments and every read names the sensor. A
"last minute of everything" read names no key, and the filter guard would reject it.

**What you give up by not partitioning: less than you would guess.**

- **Pruning still happens.** `clusterColumns` gives segment elimination from per-segment min/max
  statistics on a physical column — a "last 50 messages in this room" or "this month's rows" read skips
  the segments that provably cannot contain a match. It is best-effort rather than exact, but on a table
  that fails the first line above, the whole table is a handful of segments anyway.
- **Row isolation still works.** A statement's `where` needs no partition key, with an attribute's values
  included — see [Live subscriptions on a partitioned table](#live-subscriptions-on-a-partitioned-table).

**What you avoid:** `RequirePartitionFilter`. On an unpartitioned table there is no guard, so a named
query with `params: {}` is legal, a subscribe works, and `PARTITION_FILTER_REQUIRED` cannot occur. On a
partitioned table every read must pin every partition key with `eq`/`in` — a real constraint on
browser-tier reads, and one paid on every query for the life of the table.

**Partitioning cannot be added or removed later.** `partitionKey` and `clusterColumns` are both
drop-and-recreate changes (`schema apply` reports them as warnings and refuses to migrate). Both
directions cost the same migration, so an unpartitioned table is not the timid choice — it is no harder to
undo than the partitioned one. The volume lines and the read shape above are what should decide between them.

### Choosing `initialBucketCount` at scale (P45)

Once the first line above says to partition, this decides the fan-out. It is that same ceiling, now as a
count of buckets:

> **A table cannot usefully have more buckets than its total row count divided by the row count of one
> full segment.** Beyond that ceiling, a bucket holds a fraction of a segment no matter how the count is
> set, and the small-segment problem returns — background coalescing (`2.13`) can tidy up *within* a
> bucket, but it cannot merge across bucket boundaries.

Worked examples, for a table with one high-cardinality identity column and everything else held constant.
Each has already cleared the first line above — a table that has not does not appear here, because its
answer is no partition key at all. The first two are still far short of a full segment per key, which is
why they are `Auto`/`Shared` rather than `Dedicated`:

| Table shape | Rows per key | Right choice | Why |
|---|---|---|---|
| 200 million rows, 1 million distinct keys | ~200 | `Auto`/`Shared`, moderate bucket count | Each key is far short of a full segment. `Dedicated` (one directory per key) would produce a directory holding ~200 rows each — thousands of times smaller than a full segment, for every one of a million keys. |
| 1 billion rows, 100 thousand distinct keys | ~10 000 | `Auto`/`Shared`, higher bucket count | Still well short of a full segment per key — `Dedicated` remains the wrong call — but the ceiling above now supports meaningfully more buckets than the previous shape before a bucket starts holding a fractional segment. |
| 10 billion rows, 10 thousand distinct keys | ~1 000 000 | `Dedicated` | Each key is now, on its own, roughly one full segment. `Dedicated` and a well-chosen bucket count produce the same file count here — `Dedicated` is free at this crossover, and simpler. |
| 1 000 billion rows, 1 thousand distinct keys | ~1 000 000 000 | `Dedicated` (storage mode stops being the interesting question) | Each key is now many full segments regardless of layout — the conversation moves to sharding, not partitioning. |

**The default bucket count for a newly created `Auto`/`Shared` table now reflects this**, instead of a
flat `16` regardless of shape: `16` when every partition-key column carries a bounded time-truncation
`partitionFunction`, `128` otherwise. `128` sits under the ceiling once the table holds on the order of
128 million rows or more. A smaller table that still partitions states a lower `initialBucketCount`; a
count above the ceiling never fills (`2.10`). **This number cannot be changed
after the table is created** — there is no bucket-count rebalancer yet, so pick it deliberately for a
table you expect to grow into a high-cardinality shape. If a table is stuck with the wrong storage mode
or bucket count today, see [Choosing partition storage mode](bulk-load.md#choosing-partition-storage-mode)
for the supported (manual) migration route.

## 2.8 How Aouda implements it

High-level architecture path:

1. Server route resolves `{db}` and validates protocol body `database`.
2. `DatabaseManager` resolves the target engine for that database.
3. Query/mutation paths use catalog metadata (`TableEntry`, partition options) and the caller's compiled row conditions.
4. Partition enforcement runs on the combined predicate (the query's own filter and the caller's row condition).
5. Storage routing resolves physical partition paths (`PartitionRouter`) and promotion workflow (`PartitionPromoter`) as data volume evolves.

Core modules:

- Partition metadata and defaults:
  - `src/Aouda.Engine.Catalog/Policies.cs`
  - `src/Aouda.Engine.Catalog/CatalogModels.cs`
- Query enforcement:
  - `src/Aouda.Engine.Api/Query/PartitionEnforcer.cs`
  - `src/Aouda.Engine.Api/Query/PartitionKeyExtractor.cs`
  - `src/Aouda.Engine.Api/TableQuery.cs`
- Partition storage/autopromotion:
  - `src/Aouda.Engine.Storage/Partition/PartitionRouter.cs`
  - `src/Aouda.Engine.Storage/Partition/PartitionVolumeTracker.cs`
  - `src/Aouda.Engine.Storage/Partition/PartitionPromoter.cs`
- Multidb engine orchestration:
  - `src/Aouda.Engine.Storage/Registry/DatabaseRegistry.cs`
  - `src/Aouda.Engine.Api/DatabaseManager.cs`
  - `src/Aouda.Server/Controllers/DatabasesController.cs`
- Security and query endpoint integration:
  - `src/Aouda.Server/Auth/Policy/ReadRowPolicy.cs`
  - `src/Aouda.Server/Controllers/QueryController.cs`
  - `src/Aouda.Server/Controllers/TablesController.cs`
- Protocol/DTO contracts:
  - `src/Aouda.Protocol/Messages.cs`
  - `src/Aouda.Protocol/Schema/TableMessages.cs`

## 2.8.1 Critical path walk-throughs (implementation-level)

### Walk-through A: Partitioned query enforcement path

1. Entry point (**Query-3, next train**): a query spec reaches the plan; `PartitionGuard.Check(plan)` runs once per source, before anything is read.
2. For each source, it reads the source's own predicates (its `filter` and the `where` conjuncts that name it alone) and calls `PartitionEnforcer.Validate(...)`.
3. Decision branches:
   - Not partitioned -> valid.
   - `RequirePartitionFilter == false` -> valid.
   - The source's `crossPartitionAccess == true` -> valid cross-partition.
   - Otherwise requires equality or `in` filters for all partition key columns (`in` lowers to OR-of-equality). A composite prefix does not satisfy the guard for row-reading queries. The caller's row rule is not among the predicates read — see [partition-filter rule](#partition-filter-rule-p40). Test anchors also: `tests/Aouda.Engine.Api.Tests/Query/PartitionFilterRuleTests.cs`, `tests/Aouda.Server.Tests/P40/PartitionFilterRuleDataPlaneTests.cs`.
4. Failure path refuses `400 PARTITION_FILTER_REQUIRED` at the source's path.
5. Observability: cross-partition executions increment `Perf.CrossPartitionQueries`.
6. Test anchors: `tests/Aouda.Engine.Api.Read.Tests/TableQueryPartitionTests.cs`, `tests/Aouda.Server.Tests/PartitionEnforcementIntegrationTests.cs`, `tests/Aouda.Server.Tests/QuerySpec/Query3S06PartitionTests.cs`.

### Walk-through B: Shared partition auto-promotion to dedicated storage

1. Entry path: writes/query signals are recorded in `PartitionVolumeTracker`.
2. `PartitionPromoter.ShouldPromote(...)` evaluates row/byte thresholds when storage mode is `Auto`.
3. Promotion is queued; `BeginPromotionAsync(...)` transitions state:
   - removes queue entry,
   - creates dedicated directory path,
   - records in-progress state,
   - calls `OnBeginPromotion` WAL callback when configured.
4. `CompletePromotionAsync(...)` persists completion via callback and updates counters.
5. State mutation outcome: partition can be treated as dedicated in catalog/router. Rows the key received before
   the promotion stay in the shared bucket and are still read; the historical row migration is removed
   (**ColumnarRead, 0.3.0**).
6. Test anchors: partition promotion behavior covered by P4 Task3 report and storage/path integration tests including `tests/Aouda.Server.Tests/NestedPartitionIntegrationTests.cs`.

### Walk-through C: Database-scoped query HTTP path with row conditions

1. Entry point: `POST /api/databases/{db}/query` in `QueryController.ExecuteQuery`.
2. Controller validates request shape:
   - body `database` required,
   - body `database` must match route `{db}`.
3. Engine resolution: `DatabaseManager` resolves `{db}` engine.
4. Security scope:
   - `PolicyAuthorizer` asks the caller's statements for `read` on the table (`403 AUTH_POLICY_DENIED` with none).
   - `ReadRowPolicy` compiles the `where`s of the granting statements into one predicate (their union).
5. Cross-partition and unconditional access:
   - an unconditional statement adds no predicate, and its use on a restricted table is recorded as `unconditional_access` once per request,
   - `crossPartitionAccess` waives the partition-filter guard only: there is no limiter and no audit row for the flag itself.
6. Query translation and execution proceeds through `TableQuery`.
7. Test anchors: `tests/Aouda.Server.Tests/Authorization/Principals/PrincipalsS04ReadTests.cs`.

### Walk-through D: Database create + engine bootstrap path

1. Entry point: `POST /api/databases` in `DatabasesController.CreateDatabase`.
2. Request validation parses replication mode, default temperature, memory constraints.
3. `DatabaseManager.CreateDatabaseAsync(...)` runs lifecycle under mutation lock:
   - registry create (`Creating -> Active`) with persisted metadata,
   - directory layout creation,
   - engine open using derived budget options,
   - engine registration in manager and server budget coordinator.
4. Optional auth-linking path can bind application DB to auth DB.
5. Response returns database metadata and options.
6. Test anchors: `tests/Aouda.Testing.Tests/AoudaTestServer_MultiDatabase.cs`, P6/P7 reports.

## 2.9 Why Aouda is different (differentiators)

| Capability question | Typical systems | Aouda approach | User impact |
|---|---|---|---|
| Is partition safety "best effort" or enforced by default? | Often advisory patterns or optional optimizer hints | Default partition-filter enforcement (`RequirePartitionFilter = true`) with an explicit cost waiver (`crossPartitionAccess`) | Fewer accidental full-partition scans; safer multi-tenant access patterns |
| Can one server host many isolated DBs without hidden global coupling? | Varies; some systems are single-db engines with external orchestration | First-class `DatabaseRegistry` + `DatabaseManager` with per-db engines and routes | Cleaner tenant/workload isolation inside one Aouda server |
| How explicit is database routing in API contracts? | Some APIs infer db from connection/session context | Database-scoped routes plus required body `database` fields | Lower risk of wrong-db writes/queries |
| How does partition storage adapt to skew? | Static partition strategy is common | `Auto` mode with tracked volume thresholds and promotion to dedicated storage | Better balance for mixed-size tenant populations |
| Is partition auth only token-claim matching? | Frequently app-layer only | Statements with a row condition: a literal, the principal's id or name, or an attribute's list | One policy language for a single tenant, many tenants, or a user's own rows |

## 2.10 Configuration and settings reference (complete surface)

{: .note }
**Precedence:** [Server configuration](server-configuration.md) — startup config (code defaults, optional appsettings, `AOUDA_*`, CLI).

| Setting | Type | Default | Allowed values | Where set | Notes |
|---|---|---|---|---|---|
| `CreateColumnRequest.partitionKeyOrder` | int? | `null` | positive ordinal | table create payload | Declares column as partition key and order in composite key |
| `CreateTableRequest.partitionStorage` | string? | `null` (engine uses `Auto`) | `Auto`, `Dedicated`, `Shared` | table create payload | Controls partition storage mode |
| `CreateTableRequest.initialBucketCount` / `TableDefinition.initialBucketCount` (P45) | int? | `null` (engine derives `16` or `128` — see `2.7`) | `>= 1`; `Auto`/`Shared` only | table create payload / declarative schema | **Immutable after table creation.** Declaring it alongside `partitionStorage: "Dedicated"` is rejected — a dedicated table has no bucket count. A differing value against an *existing* table is reported as drift by `aouda schema diff` and never auto-applied. |
| `CreateTableRequest.promotionRowThreshold` / `TableDefinition.promotionRowThreshold` (P45) | long? | `null` (engine uses `10_000_000`) | `>= 0` | table create payload / declarative schema | Mutable after creation — takes effect at the next promotion check. |
| `CreateTableRequest.promotionByteThreshold` / `TableDefinition.promotionByteThreshold` (P45) | long? | `null` (engine uses `1_000_000_000`) | `>= 0` | table create payload / declarative schema | Mutable after creation — takes effect at the next promotion check. |
| `CreateTableRequest.pkUniqueness` / `TableDefinition.pkUniqueness` (P45) | string? | `null` (engine uses `Strict`) | `Strict`, `Recent`, `BestEffort` | table create payload / declarative schema | Not partition-key-scoped — valid on any table. Mutable after creation — takes effect on the next insert; an ALTER **from** `Strict` first waits for the table's writes in flight (up to 60 s) and flushes the table, and is refused (retryable, nothing changed) if it cannot; an ALTER **to** `Strict` waits for the table's writes and loads in flight, checks every live key, and is refused `SCHEMA_PK_DUPLICATES` (nothing changed) when the table holds a key twice; see [Primary-key indexing](pk-indexing.md). (A bulk-load job's own check is `validation`.) |
| `PartitionOptions.StorageMode` | enum | `Auto` | `Auto`, `Dedicated`, `Shared` | catalog policy | Core partition routing mode |
| `PartitionOptions.RequirePartitionFilter` | bool | `true` | `true/false` | catalog policy | Query guard for partitioned tables |
| `PartitionOptions.PromotionRowThreshold` | long | `10_000_000` | `>= 0` | catalog policy | Auto-promotion row trigger |
| `PartitionOptions.PromotionByteThreshold` | long | `1_000_000_000` | `>= 0` | catalog policy | Auto-promotion byte trigger |
| `PartitionOptions.InitialBucketCount` | int | `16` (engine-level constant; see the row above for the value a new table actually gets) | `>= 1` | catalog policy | Shared mode initial bucket fanout. Resolved to `16` or `128` at table-create time per the rule in `2.7` before this field is ever persisted. |
| ~~`PartitionOptions.LateArrivalPolicy` / `LateArrivalThreshold`~~ | — | — | — | — | Deleted (**BL-762, 0.3.0**): `Delta` behaved as `Inline` and `Reject` was never enforced. A late row is flushed like any other. |
| ~~`PartitionOptions.Migration`~~ | — | — | — | — | Removed (**WorkloadCore S17, 0.3.0**) with `MigrationOptions` (its workers were never started by a production path); an old catalog's property is ignored on load |
| `databases.<db>.maxMemoryShareBytes` | long? | `null` | null or non-negative | `aouda.json` (**BL-1463, 0.16.0**) | Cap on the db's share of the server budget (`MaxMemoryBytes` is refused at startup: "no longer supported") |
| `databases.<db>.defaultTemperature` | string | `Auto` | `Auto`, `HotOnly`, `ColdPreferred` | `aouda.json` (**BL-1463, 0.16.0**) | Default table temperature in DB |
| `databases.<db>.durability` | string | `strict` | `strict`, `os`, `unlogged`, `memory` | `aouda.json` (**BL-1463, 0.16.0**) | Per-db durability level (**Lead S26, 0.6.0**; replaces `EnableWal`) |
| `databases.<db>.replicationMode` | string | `Replicate` | `Replicate`, `DoNotReplicate` | `aouda.json` (**BL-1463, 0.16.0**) | Per-db replication mode |
| `databases.<db>.writeConcern` | string | `One` | `One`, `Majority`, `All` | `aouda.json` (**BL-1463, 0.16.0**) | Per-db write concern |
| `databases.<db>.writeConcernTimeoutMs` | int | `5000` | `>=100` | `aouda.json` (**BL-1463, 0.16.0**) | Per-db write concern timeout |
| `databases.<db>.onWriteConcernTimeout` | string | unset: `Fail` on a replica-set member, `DegradeAndLog` on a standalone (**w:majority by membership, next train**) | `Fail`, `Degrade`, `DegradeAndLog` | `aouda.json` (**BL-1463, 0.16.0**) | Per-db timeout behavior |
| `CreateDatabaseRequest.durability` | string? | `null` (`strict`) | `strict`, `os`, `unlogged`, `memory` | create-db API | DB create-time durability level (**Lead S26, 0.6.0**; replaces `enableWal`, now refused) |
| `CreateDatabaseRequest.replicationMode` | string | `Replicate` | `Replicate`, `DoNotReplicate` | create-db API | DB create-time operational setting |
| `CreateDatabaseRequest.maxMemoryShareBytes` | long? | `null` | null or non-negative | create-db API | DB create-time cap on its share of the server budget (**BL-980, 0.4.0:** was `maxMemoryBytes`) |
| `CreateDatabaseRequest.defaultTemperature` | string? | `null` (`Auto` in options) | `Auto`, `HotOnly`, `ColdPreferred` | create-db API | DB create-time default table temp |

Precedence and operational notes:

- Precedence:
  - Route `{db}` plus required body `database` define request scope at runtime.
  - Table-level partition settings override database defaults for table behavior.
  - Request-level `crossPartitionAccess` waives the partition-filter requirement and nothing else: it never widens what the credential is authorized to see (**BL-1227, 0.9.0**).
- Dynamic vs restart-required:
  - The `databases` of `aouda.json` are read at start (**BL-1463, 0.16.0**; before, the `Aouda:Databases` settings, now refused): treat a change to an operational field as restart-required, and a new database, a schema file and roles as `aouda reload`able. The `Aouda:PlsCrossPartitionRateLimit` keys no longer exist (**BL-1227, 0.9.0**); a leftover key in a config file is ignored.
  - Table partition options and table auth mode updates are runtime API operations.
- Safety-gated settings:
  - Database name validation rejects invalid/reserved names.
  - Route/body database mismatch is rejected.
  - Partitioned query without required filter is rejected unless `crossPartitionAccess` waives the guard.
- Deprecated/reserved:
  - `PartitionOptions.Migration` and its phase-2 fields were removed (**WorkloadCore S17, 0.3.0**).

## 2.11 API and CLI coverage reference (complete + gap-aware)

### .NET example (database-scoped query with explicit cross-partition access)

(**Query-3, next train**) A read is a query spec; the waiver belongs to the source it waives.

```csharp
using Aouda.Abstractions.Query;
using static Aouda.Abstractions.Query.Ex;

var client = new AoudaClient(new AoudaClientOptions
{
    ServerUrl = "http://localhost:5000",
    DatabaseName = "appdb",
});

var result = await client.QueryAsync(
    Query.From(Source.Table("orders").WithCrossPartitionAccess())
        .Where(Eq(Col("status"), Literal("open")))
        .Build());
```

Expected result: query can run on a partitioned table without explicit partition key filter because cross-partition access is explicitly requested for the `orders` source.

Common mistake: using cross-partition access for all app traffic; this should stay an admin/analytics exception path. The flag only waives the scan guard: a caller still sees only what its grants allow (**BL-1227, 0.9.0**).

### TypeScript example (multidb + partitioned query)

```typescript
const client = createAoudaClient({
  serverUrl: "http://localhost:5000",
  database: "appdb",
});

await client.databases.create("tenantdb", { maxMemoryShareBytes: 536870912 });

const orders = await client
  .query("orders")
  .where(fx.eq(fx.col("tenant_id"), fx.lit("tenant-a")))
  .where(fx.eq(fx.col("status"), fx.lit("open")))
  .execute();
```

Expected result: request is sent to `/api/databases/appdb/query` with explicit `database` in body and partition-safe filter (the two `where` calls are ANDed). `fx` and `source` are imported from `@aouda/client`.

To read across partitions deliberately, put the flag on the source (**BL-1227, 0.9.0** for its subscribe and named-query halves; the source's own member is **Query-3, next train**):

```typescript
const all = await client
  .query(source("orders").crossPartitionAccess())
  .where(fx.eq(fx.col("status"), fx.lit("open")))
  .execute();
```

The flag waives the partition-filter guard and nothing else: a caller whose statement names its own partitions gets those, and only one with an unconditional `read` statement reads every partition.

### HTTP/protocol examples

```http
POST /api/databases/appdb/tables
Content-Type: application/json

{
  "database": "appdb",
  "name": "orders",
  "columns": [
    { "name": "id", "type": "Int64", "primaryKeyOrder": 1 },
    { "name": "tenant_id", "type": "String", "partitionKeyOrder": 1 },
    { "name": "status", "type": "String" }
  ],
  "partitionStorage": "Auto"
}
```

```http
POST /api/databases/appdb/query
Content-Type: application/json

{
  "database": "appdb",
  "from": { "table": "orders" },
  "where": {
    "type": "call", "fn": "eq",
    "args": [ { "type": "colRef", "col": "tenant_id" }, { "type": "literal", "value": "tenant-a" } ]
  },
  "select": [ { "expr": { "type": "colRef", "col": "id" } } ]
}
```

(**Query-3, next train**) The body is a query spec; the `where` is an expression (the form of golden `write-where`, on a read).

Expected result: table is created with partition settings, and query executes within partition scope. Who may read which partition is not a member of this body: it is a statement's `where`.

Common mistake: omitting `database` in request body or mismatching route/body database.

### A) API coverage matrix

| Capability | .NET API | TypeScript API | HTTP/Protocol | Status | Notes |
|---|---|---|---|---|---|
| Create partitioned table (partition key + storage mode) | Table create DTOs / schema APIs | `tables.createTable(...)` with partition fields | `POST /api/databases/{db}/tables` | Implemented | End-to-end available |
| Query partitioned table with required filters | `client.QueryAsync(Query.From(…).Where(…).Build())` | `client.query(…).where(…).execute()` | `POST /api/databases/{db}/query` | Implemented | Guarded per source by server/engine partition enforcement (**Query-3, next train**) |
| Explicit cross-partition opt-in (a cost waiver; **BL-1227, 0.9.0**) | `Source.WithCrossPartitionAccess()` (**Query-3, next train**), `.WithCrossPartitionAccess()` (`RemoteTableQuery`; it reaches `SubscribeAsync`), `SubscribeOptions.CrossPartitionAccess`, named-query execute / batch input | `source(…).crossPartitionAccess()` (a table subscription's too), `NamedQueryExecuteOptions` / `NamedQuerySubscribeOptions` / per-item `crossPartitionAccess` | `from.crossPartitionAccess` / `joins[i].source.crossPartitionAccess` (query), `crossPartitionAccess = true` (named-query call and batch item); `spec.from.crossPartitionAccess` on a table `subscribe`, `cross_partition_access` on a named one | Implemented | Ignored on the data-plane listener |
| Database CRUD | `.Databases` client surface (P6 C2) | `client.databases.list/create/get/drop` | `/api/databases` endpoints | Implemented | Database-scoped operations shipped |
| Database-scoped data/schema routes | .NET client routes with `DatabaseName` | Client paths built from configured `database` | `/api/databases/{db}/...` | Implemented | Flat route era replaced |
| Who may reach which partition | `client.Access` (principals, roles) | `client.access.authDatabase(name)` | `/api/auth/{authDatabase}/principals`, `/roles` | Implemented | A statement's `where` on the partition column (**BL-1464, 0.16.0**) |

### B) Missing API matrix

| Intended capability | Missing API surface | Current workaround | Planned source | Priority |
|---|---|---|---|---|
| Full retrospective migration strategy parity | `Eager`/`Blocking` strategy intent fields not fully wired as shipped behavior | Use `None`/`Background` baseline behavior | P4 BL005 phase-2 follow-up work | Medium |

## 2.12 Scenario playbooks (minimum three)

### Scenario 1: First-run partitioned table with safety defaults

When to use:
- new table in a multitenant app where accidental broad scans must be prevented.

Steps:
1. Create table with `partitionKeyOrder` on `tenant_id`, no explicit partition options.
2. Insert rows for two tenants.
3. Run query without tenant filter.
4. Run query with tenant filter.

Expected result checks:
- Unfiltered query is rejected with partition-filter-required error.
- Filtered query succeeds and returns only requested partition rows.

### Scenario 2: Create and route multiple databases safely

When to use:
- one server hosts multiple isolated app environments or tenants.

Steps:
1. `POST /api/databases` for `app_a` and `app_b`.
2. Create same table name in both databases.
3. Insert distinct rows per database.
4. Query each database route independently.

Expected result checks:
- Data does not bleed across databases.
- Route/body database mismatch requests are rejected.
- Database list endpoint reports both as active.

### Scenario 3: A trusted backend reads every partition on purpose

(**BL-1227, 0.9.0**)

When to use:
- a backend job (analytics, export) legitimately reads across many partitions of a table whose other readers are scoped by a `where`.

Steps:
1. Give the job's principal a `read` statement on the table with no `where` (or the built-in role `reader`), and a key.
2. Send the query with `"crossPartitionAccess": true` on its source (`from.crossPartitionAccess`; **Query-3, next train**). The statement decides whose rows the caller may see; the flag lifts the partition-filter guard.
3. Read the audit rows: action `unconditional_access` in the `_audit_log` table of the auth database that governs the database. Reading it takes a `read` statement that **names** that auth database (`<auth>/table/_audit_log`); `*`, `*/table/*` and the built-in `reader` and `admin` do not reach an auth database's tables (**BL-2107, next train**).

Expected result checks:
- Every partition's rows come back. Without the flag the same query is `PARTITION_FILTER_REQUIRED`; with the flag but without a `read` statement it is `403 AUTH_POLICY_DENIED`, and with a conditional one only the admitted partitions come back.
- One `unconditional_access` row per request, naming the principal, the statement, the table and the `operation`.
- There is no rate limit: a cost limiter for waived fan-out reads is not part of this release.

## 2.13 Operations and observability

Monitor first:

- Database lifecycle and routing:
  - DB create/drop success/failure rates
  - database resolution errors (`DatabaseNotFound`/mismatch paths)
- Partitioning behavior:
  - partition promotion queue depth / in-progress counts
  - dedicated partition growth and promotion byte counters
  - **(P45)** per-query segment counts: how many segments were eliminated by partition key, how many by
    hash bucket, and — when neither fired — why (no partition-key filter, a range predicate on the
    partition key, or an unsupported predicate shape). A slow query on a partitioned table is
    self-diagnosing from these counts alone. The reason is never set for a scan made under explicit
    cross-partition access — that is an intentional unfiltered read, not a missed optimization.
  - **(P45)** segment-discovery cache hit/miss counts — repeated queries against an unchanged table stop
    paying the filesystem-walk cost after the first one; a concurrent flush, commit, or promotion is
    visible to the very next query regardless of the cache.
- Query enforcement and grants:
  - partition-filter-required rejections
  - cross-partition counts (`Perf.CrossPartitionQueries`)
- Security-audit signals:
  - `unconditional_access` actions in the auth audit table (HTTP reads and writes, named queries, bulk load, subscriptions and write streams); read them per database and table to see who used a statement with no `where`
- Per-database resource signals:
  - server memory endpoint per-db snapshots
  - per-db metrics/health endpoints from P6 monitoring work

Recovery expectations:

- Database registry state is persisted; startup rehydrates active DBs and performs creating-state cleanup.
- Partition layout metadata persists through catalog and partition registry paths.
- In-progress promotion paths use callback hooks designed for WAL recording/recovery workflows.

Suggested tuning sequence:

1. Confirm the table should be partitioned at all — [the rule](#should-this-table-have-a-partition-key-p45). Steps 2 and 3 apply only to tables that clear it.
2. Start with partition filter requirement enabled and explicit tenant filters in app queries.
3. Choose `Auto` partition storage first unless workload shape is clearly known.
4. Add per-db memory caps when multiple high-volume databases share one server.
5. Review who holds an unconditional `read` (a principal's statements and roles: `GET /api/auth/{authDatabase}/principals/{name}`) before granting broad access.

| Question | Practical answer |
|---|---|
| How do I quickly confirm DB isolation? | Create same table name in two DBs and verify query results differ per route |
| How do I confirm partition query safety is active? | Run an unfiltered query on a partitioned table and verify it is rejected |
| What should I monitor before enabling cross-partition analytics? | `unconditional_access` volume per principal, database and table |

## 2.14 Troubleshooting by symptom

| Symptom | Likely cause | What to do |
|---|---|---|
| `400` saying body database must match path database | Route/body mismatch | Ensure request body `database` equals `/api/databases/{db}` segment |
| Query on partitioned table fails with partition filter required | Missing `eq`/`in` on every partition-key column (ranges and prefixes do not count) and the flag is not set | Add `eq`/`in` on the missing keys of that source (named in the error), or set `crossPartitionAccess` on that source (the data-plane listener ignores it, so the browser tier cannot). See [partition-filter rule](#partition-filter-rule-p40) |
| A named artifact returns `404 NOT_FOUND` to a user token, but exists in the catalog export | On the data-plane listener a permission denial is deliberately masked as "not found", so callers cannot enumerate artifacts | Read the **server** log: it records the real denial reason, code and subject for every masked 404. Grant the caller access — re-deploying the artifact will not change it |
| A named query deploys fine, then every `subscribe` fails with `PARTITION_FILTER_REQUIRED` — but a backend's key works | The table is partitioned and the definition binds no partition key (the caller's `execute` statement does not count, **Query-3, next train**). The backend's own call sets the waiver (`cross_partition_access` on a named subscribe), which waives the guard, so it hides the gap; the browser tier cannot send the flag | First ask whether the table clears [the partitioning rule](#should-this-table-have-a-partition-key-p45) — on a membership or roster table it usually does not, and dropping `partitionKey` removes the guard outright. Otherwise bind the key in the definition as a parameter, with an `execute` statement whose `where` pins it to the caller (a statement alone does not satisfy the guard since Query-3). See [live subscriptions on a partitioned table](#live-subscriptions-on-a-partitioned-table) |
| An unconditional read is not in the audit log | The table is not row-scoped (no statement of the auth database restricts it), the caller's statement has a `where`, the request was refused first, or the audit write failed (best-effort; check the server log) | Read the action `unconditional_access` in the governing auth database's `_audit_log`; a conditional statement, or a table nothing restricts, writes none |

## 2.15 Verification ledger

Last verification date (UTC): `2026-09-10`.

| Verification scope | Command | Result | Date (UTC) | Notes |
|---|---|---|---|---|
| Partition query enforcement behavior | N/A (test evidence referenced) | Not run in this doc pass | 2026-03-31 | Covered by `TableQueryPartitionTests` and `PartitionEnforcementIntegrationTests` |
| Multi-database lifecycle/isolation scenarios | N/A (test evidence referenced) | Not run in this doc pass | 2026-03-31 | Covered by P7 scenario report and multi-db testing suites |

## 2.16 Test coverage matrix

| Capability | Test files / suites | Current status | Coverage strength | Notes |
|---|---|---|---|---|
| Partition key filter enforcement and the cross-partition flag | `tests/Aouda.Engine.Api.Read.Tests/TableQueryPartitionTests.cs`, `tests/Aouda.Server.Tests/PartitionEnforcementIntegrationTests.cs` | Pass (historical/phase evidence) | Strong | Covers required-filter and cross-partition execution paths |
| Partition storage path behavior (including nested paths) | `tests/Aouda.Server.Tests/NestedPartitionIntegrationTests.cs` | Pass (historical/phase evidence) | Medium/Strong | Validates nested partition routing semantics |
| Multi-database lifecycle and isolation scenarios | `tests/Aouda.Testing.Tests/AoudaTestServer_MultiDatabase.cs` + P7 scenario report | Pass (historical/phase evidence) | Medium/Strong | Covers create/list/drop/isolation/recovery classes of behavior |
| Protocol serialization for database-scoped messages | `tests/Aouda.Protocol.Tests/SerializationTests.cs` | Pass (historical/phase evidence) | Medium | Verifies DTO field serialization contracts |

## 2.17 Testing gaps and proposed tests

| Gap | Why it matters | Proposed test | Priority |
|---|---|---|---|
| Retrospective migration phase-2 strategy behavior not covered end-to-end | Operators may assume Eager/Blocking are fully active | Add strategy-specific integration tests once those paths are fully wired | Medium |

## 2.18 Known gaps and undone work

- Retrospective partitioning phase-2 strategy gap:
  - `Eager`/`Blocking` strategy fields are defined but not documented as fully shipped behavior.
  - User impact: treat these as reserved/planned rather than production-ready guarantees.
- `initialBucketCount` has no rebalancer (P45):
  - The bucket count is fixed for the life of a table; there is no automated way to change it once data
    has been written under it.
  - User impact: a customer who under- or over-provisions a table's bucket count must migrate to a new
    table under a different name — the same manual route already used for a `Dedicated`-mode table stuck
    with the wrong storage mode. See [Choosing partition storage mode](bulk-load.md#choosing-partition-storage-mode).
- Partial-bucket accrual across `:commit` is deferred (P45, `BL-381`):
  - A commit-per-batch bulk-load client still caps its largest possible segment at the batch size divided
    by the routing keys it spans, even with steady-state coalescing and spill-and-merge both in place.
  - User impact: for that client shape, prefer fewer, longer bulk-load sessions (see [Sizing a
    session](bulk-load.md#sizing-a-session-fewer-longer-one-commit)) over relying on this to be fixed
    automatically.
- The 64 KB page-size default is validated on one measured shape (P45):
  - The default was chosen by measuring a ten-`Int64`-column segment; a table with wide `String` columns
    will cut pages at a different row count for the same byte target.
  - User impact: the default is a reasonable starting point, not a universal optimum — it stays
    configurable for a table where measurement shows it should move.

## 2.19 References

- ADRs:
  - `docs/decisions/0009-partitioning-multitenancy.md`, including its "Amendment (P45 S01 — pruning is
    exact, and what the schema can now declare)" section — the normative source for the pruning
    guarantees and declarable fields on this page
- P45 — Query Pruning and Segment Shape:
  - `docs/tasks/P45/P45-PruningAndShape-Overview.md`
  - `docs/dev/Partitioning-Ingest-And-Pruning-Analysis.md` — the engineering analysis this phase
    implements (internal; the material on this page is its public restatement)
- Task docs/reports:
  - `docs/tasks/P4/P4-EpicF-Task1-PartitionStorageInfrastructure.md`
  - `docs/tasks/P4/P4-EpicF-Task1-PartitionStorageInfrastructure-Report.md`
  - `docs/tasks/P4/P4-EpicF-Task2-PartitionQueryEnforcement.md`
  - `docs/tasks/P4/P4-EpicF-Task2-PartitionQueryEnforcement-Report.md`
  - `docs/tasks/P4/P4-EpicF-Task3-AutoPromotionSharedPartitions.md`
  - `docs/tasks/P4/P4-EpicF-Task3-AutoPromotionSharedPartitions-Report.md`
  - `docs/tasks/P4/P4-EpicG-BL005-RetrospectivePartitioning.md`
  - `docs/tasks/P4/P4-EpicG-BL005-RetrospectivePartitioning-Report.md`
  - `docs/tasks/P6/P6-MultiDatabase-Analysis-And-Tasks.md`
  - `docs/tasks/P6/P6-EpicA-Task2-DatabaseRegistryAndMetadata-Report.md`
  - `docs/tasks/P6/P6-EpicA-Task3-DatabaseManager-Report.md`
  - `docs/tasks/P6/P6-EpicB-Task1-ServerStartupAndDatabaseScopedRoutes-Report.md`
  - `docs/tasks/P6/P6-EpicB-Task3-ServerConfigurationForMultipleDatabases-Report.md`
  - `docs/tasks/P6/P6-EpicC-Task1-WireProtocolDatabaseField-Report.md`
  - `docs/tasks/P6/P6-EpicC-Task2-CSharpClientMultiDatabase-Report.md`
  - `docs/tasks/P6/P6-EpicF-Task1-PerDatabaseMemoryBudgets-Report.md`
  - `docs/tasks/P6/P6-EpicF-Task2-PerDatabaseMonitoringAndMetrics-Report.md`
  - `docs/tasks/P7/P7-Task8-MultiDatabaseScenarios-Report.md`
  - `docs/tasks/P12/P12-TaskG1-PLSFlagAndConfiguration-Report.md`
  - `docs/tasks/P12/P12-TaskG2-PlsEnforcement-TokenClaimToPartitionRouting-Report.md`
  - `docs/tasks/P12/P12-TaskG3-PlsCrossPartitionAccessControl-Report.md`
  - `docs/tasks/P12/P12-TaskG4-PlsCrossPartitionRateLimiting-Report.md` (history: the limiter is gone, **BL-1227, 0.9.0**)
  - `docs/tasks/P14/P14-TaskS4-EnhancedPLS.md`
- Code:
  - `src/Aouda.Engine.Catalog/Policies.cs`
  - `src/Aouda.Engine.Catalog/CatalogModels.cs`
  - `src/Aouda.Engine.Api/Query/PartitionEnforcer.cs`
  - `src/Aouda.Engine.Api/Query/PartitionKeyExtractor.cs`
  - `src/Aouda.Engine.Api/TableQuery.cs`
  - `src/Aouda.Engine.Storage/Partition/PartitionRouter.cs`
  - `src/Aouda.Engine.Storage/Partition/PartitionVolumeTracker.cs`
  - `src/Aouda.Engine.Storage/Partition/PartitionPromoter.cs`
  - `src/Aouda.Engine.Storage/Registry/DatabaseRegistry.cs`
  - `src/Aouda.Engine.Api/DatabaseManager.cs`
  - `src/Aouda.Server/Controllers/DatabasesController.cs`
  - `src/Aouda.Server/Controllers/QueryController.cs`
  - `src/Aouda.Server/Controllers/TablesController.cs`
  - `src/Aouda.Protocol/Messages.cs`
  - `src/Aouda.Protocol/Schema/TableMessages.cs`
  - `src/Aouda.Server/Configuration/AoudaServerOptions.cs`
  - `src/Aouda.Server/Configuration/DatabaseConfigSection.cs`
  - `src/Aouda.Client/RemoteTableQuery.cs`
  - `../aouda-client-ts/src/client.ts`
  - `../aouda-client-ts/src/query-builder.ts`
  - `../aouda-client-ts/src/tables.ts`
  - `../aouda-client-ts/src/databases.ts`
- Tests:
  - `tests/Aouda.Engine.Api.Read.Tests/TableQueryPartitionTests.cs`
  - `tests/Aouda.Server.Tests/PartitionEnforcementIntegrationTests.cs`
  - `tests/Aouda.Server.Tests/NestedPartitionIntegrationTests.cs`
  - `tests/Aouda.Server.Tests/PartitionLevelSecurityEnforcementIntegrationTests.cs`
  - `tests/Aouda.Protocol.Tests/SerializationTests.cs`
  - `tests/Aouda.Testing.Tests/AoudaTestServer_MultiDatabase.cs`

## 2.20 What is missing from this document? (meta completeness)

- This document is capability-complete at feature level, but it does not enumerate every DTO property for every server/client method.
- Verification ledger is evidence-referenced rather than fresh command execution in this doc-writing pass.
- If BL-044 is completed, sections `2.4`, `2.17`, and `2.18` should be updated in the same PR as the code changes. (BL-041 updates landed 2026-04-04.)
