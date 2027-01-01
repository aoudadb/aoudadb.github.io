---
title: "Graph and Vector"
nav_order: 18
parent: "Guides"
---

# Aouda Functionality: Graph and Vector Storage

Document status: Complete
Primary owner: Engineering
Last updated: 2027-01-01

Coverage phases: P20, Freeze-1 (`V1`, `V2`, `V4`)
Primary task folders: `docs/tasks/P20/`, `docs/tasks/Freeze-1/`
Primary ADRs: `docs/decisions/0027-columnar-native-graph-and-vector.md` (edge tables), `docs/decisions/0090-vectors-before-1-0.md` (vectors)
Related functionality docs: `docs/dev/Functionality-Storage-And-Persistence.md`, `docs/dev/Functionality-HotCold-And-Memory.md`, `docs/dev/Functionality-Write-Path-Durability.md`, `docs/dev/Functionality-Auth-And-Authorization.md`

---

## Start Here

If your question is "How do I store and query graph edges?", start with:
- §2.7 Core concepts (edge table primitive)
- §2.11 API coverage: `.NET` edge examples
- §2.12 Scenario: Build and traverse a social graph

If your question is "How do I do this over HTTP, from a language without the .NET engine?", start with:
- §2.11 [REST endpoints](#rest-endpoints)

If your question is "How do I store embeddings and run nearest-neighbour search?", start with:
- [Vectors](#vectors) below: a `Float32[]` column with a `vector` declaration, searched by a `nearest` source in a query
  ([Query — nearest rows](query.md#nearest-rows)).

| If you need to know… | Go to section |
|---|---|
| How vectors are stored and searched | [Vectors](#vectors) |
| Zero-config defaults | §2.3 |
| What is shipped vs planned | §2.4 |
| Phase-by-phase delivery history | §2.5 |
| Comprehensive capability table | §2.6 |
| Mental model and invariants | §2.7 |
| Storage architecture and critical paths | §2.8 |
| Config settings table | §2.10 |
| Full API reference with examples | §2.11 |
| Scenario playbooks | §2.12 |
| Monitoring and operations | §2.13 |
| Troubleshooting | §2.14 |
| Test coverage | §2.16 |
| Known gaps and open backlog items | §2.18 |

---

## Vectors

(**Freeze-1, next train**) **A vector is a column of its row.** An embedding is a `Float32[]` column with a `vector` declaration —
`{ "type": "Float32[]", "vector": { "dimensions": 768, "metric": "cosine" } }`, `metric` one of `l2`, `cosine`, `dot` — declared in a
schema document, `POST …/tables` or `POST …/tables/{name}/columns` ([Array columns](array-columns.md#a-vector-a-float32-column-with-a-vector-declaration),
[HTTP reference](../reference/http-api.md#a-float32-columns-vector-declaration)).

- **Written and read as every row**: the rows routes, a batch, an upsert, a named mutation, a realtime `stream_rows` frame and the
  [bulk load](bulk-load.md#vector-values) (a JSON array per row, or a `Float32[]` column in an ACB2 frame). Every write refuses a value of
  another length (`400 VECTOR_DIMENSION_MISMATCH`) and an all-zero value under `cosine` (`400 VECTOR_ZERO_UNDER_COSINE`); a `null` is a
  row with no vector. A row's delete deletes its vector, a `TRUNCATE` removes every one, and a backup, a restore, a branch and
  [dump and load](dump-load.md) carry it with its row.
- **Searched by a `nearest` source in a query** —
  `{"from": {"nearest": {"table", "column", "vector", "k"}}, ...}` on `POST /api/databases/{db}/query`, the embedded engine and
  [named queries](named-queries.md); C# `Source.Nearest(...)`, TypeScript `nearest(...)`. It answers `k` near rows with the
  table's columns and a `distance` column: by default (`exact: false`) near rows from an index the engine builds and keeps by itself
  over an `l2` or `cosine` column, each with its true distance; `exact: true` answers the exact `k` nearest. See
  [Query — nearest rows](query.md#nearest-rows) and the [reference](../reference/http-api.md#nearest-sources).
- **Pre-filtered by row conditions.** The caller's `read` statements and the source's `filter` decide the candidates before any distance
  is computed, so a row-scoped reader gets `k` rows it may read whenever `k` candidates exist.
- **Governed as any column.** Retention (`policy.retention`) and delete-before apply to a table with a vector column as to any table
  ([Retention](retention.md)).

**The side store is removed** (**Freeze-1, next train**; ADR 0090 `D-6`; no compatibility, pre-1.0). The `Vector` and `MdVector` column
types, `VectorColumnConfig` / `MdVectorColumnConfig` (quantization — RaBitQ, PQ, SQ —, IVF cells, embedding model and version, Matryoshka
dimensions, FDE), the engine's `InsertVectorsAsync` / `DeleteVectorAsync` / `NearestNeighborsAsync` and vector export, and the routes
`POST …/tables/{name}:create-vector-column`, `POST …/tables/{name}/vectors/{column}`, `POST …/vectors/{column}:nearest` and
`GET …/vectors/{column}:export` are deleted: the routes answer `404`, and the codes `VECTOR_EXPORT_UNSEALED`,
`VECTOR_EXPORT_ROWS_RESTRICTED` and `VECTOR_COLUMN_UNSUPPORTED` are sent by nothing. A schema document's `mdVector` member, and a
`vector` object's `distance`, `quantization`, `ivfCells`, `embeddingModel`, `embeddingModelVersion` and `matryoshkaDims`, are unknown members,
refused. The bulk load's `embeddingModelVersion` option is gone (an unknown member of `:begin`'s `options`, refused `400`), and so are its
progress's IVF and RaBitQ counters. A data directory that holds a `Vector` or `MdVector` column is refused by this release's build (the
data-directory format moves: [Upgrading](upgrading.md)); a `dump.json` of version 2 is refused `DUMP_VERSION_REFUSED`.

---

## 2.1 Why this functionality exists

### User problem

AI applications require three data modalities — structured rows, graph relationships, and embeddings — with a single permission model, a single tiering policy, and zero ETL between them. The standard alternative is stacking Postgres, a graph database, and a vector database: three on-call rotations, duplicated identity models, brittle ETL, and no cross-modal authorization guarantee.

### Operational outcome

A single Aouda engine instance can store tabular fact rows, graph edge relationships, and dense vector embeddings in the same physical storage tree, served by the same WAL, replicated by the same replication substrate, and governed by the same policy (statements with row conditions). A vector is a column of its row ([Vectors](#vectors)); an edge table is a table whose rows are edges.

### Scope boundaries (Stage 1)

Stage 1 (P20) delivers the edge-table storage primitive and method-level traversal operators. It does not deliver:
- SQL/PGQ graph query language (Stage 2)
- Distributed graph traversal across replicas

---

## 2.2 Discovery and navigation map

**Role-based map:**

| Role | Where to start |
|---|---|
| App developer (graph) | §2.11 `.NET` edge examples → §2.12 Scenario 1 |
| App developer (vector search) | [Vectors](#vectors) → [Query — nearest rows](query.md#nearest-rows) |
| Operator (monitoring/troubleshooting) | §2.13 Observability → §2.14 Troubleshooting |
| SDK maintainer | §2.8 Architecture → §2.8.1 Critical paths |
| Engine contributor | §2.8.1 paths → §2.16 Test coverage → §2.17 Gaps |

**Source map:**

| Source | Location |
|---|---|
| Primary implementation record | `docs/tasks/P20-COMPLETION.md` |
| Storage primitive ADR | `docs/decisions/0027-columnar-native-graph-and-vector.md` |
| Vectors ADR | `docs/decisions/0090-vectors-before-1-0.md` |
| Core schema types | `src/Aouda.Engine.Core/Schema/TableKind.cs` (`TableKind`, `EdgeTableConfig`), `src/Aouda.Engine.Core/Schema/VectorDeclaration.cs` |
| Engine API | `src/Aouda.Engine.Api/AoudaEngine.cs` |
| Edge storage | `src/Aouda.Engine.Storage/Edge/`, `src/Aouda.Engine.Storage/Hra/EdgeHraBuffer.cs` |
| Query operators | `src/Aouda.Engine.Query/Operators/` |
| Segment manifest | `src/Aouda.Engine.Storage/Manifest/SegmentManifest.cs` |

---

## 2.3 Defaults and zero-config behavior

| Setting / behavior | Default | Practical impact |
|---|---|---|
| Edge table CSC mirror (`StoreCsc`) | `false` | Backward traversal (e.g. reverse `ShortestPath` with bidirectional BFS) requires `StoreCsc: true` at table creation. With `false`, `ShortestPath` uses unidirectional BFS. |
| Edge table label (`EdgeLabel`) | `null` | No label filter on traversal operators; all edges in the table are considered one type. |
| `PkUniqueness` on edge tables | `PkUniquenessMode.Strict` | An edge insert (`POST …/edges`, `InsertEdgesAsync`) checks no key, so on an edge table a primary key does not name one row, whatever the mode: a `DELETE`, `UPDATE`, upsert or batch on an edge table removes exactly the rows it matched (logged by row, as on a `Recent` / `BestEffort` table), never every row that shares a matched key (before, a keyed delete replayed after a crash also removed a copy of the key inserted after it). |

---

## 2.4 Availability status

### Available now (Stage 1 — P20)

**Edge tables:**
- `TableKind.EdgeTable` catalog kind with `EdgeTableConfig` (`SrcColumn`, `DstColumn`, `EdgeLabel`, `StoreCsc`)
- Edge WAL frames: `WalTag.EdgeInsertV2`, `WalTag.EdgeDelete` — **replayed at open** (**BL-837, 0.3.0**): an edge still in the write buffer when the process stops without a clean shutdown, and a delete of a buffered edge, survive the crash. Each edge buffer holds the WAL checkpoint below its oldest unflushed frame, every edge takes an edge row id in its frame, and replay skips the frames whose edges a sealed segment already holds. An edge table's ordinary rows (`POST …/rows`, the new version an `UPDATE` writes) and its edges take ids in **two spaces**, each with its own end in the catalog, and each kind of frame is skipped by its own end only: before, a flush of either kind made the replay skip the other kind's unflushed rows — an edge flush lost an acknowledged `UPDATE` or `POST …/rows` row after a crash, a row flush lost buffered edges, and because every [backup](backup.md) seals the edge buffers, an exact or point-in-time restore of an edge table that held both kinds lost rows with no crash at all. ⚠️ Data-directory format 23 (a clean cut): a directory an older build wrote is refused at open (`DATA_DIRECTORY_FORMAT_REFUSED: found=22 expected=23`); dump it with the old build and load it into the new one. Before, edge frames were written but not replayed, and a crash lost every buffered edge. ⚠️ **Format change (clean cut):** the edge-insert frame is format 2 (`EdgeInsertV2`, tag 68; it was `EdgeInsert`, tag 40). A log holding a format-1 edge-insert frame past its checkpoint — an older build that crashed with edges buffered — is refused at open, naming both formats: open it once with the build that wrote it and close it cleanly, or restore from a backup. A cleanly closed database is unaffected. See [Storage — troubleshooting](storage.md#214-troubleshooting-by-symptom).
- `EdgeHraBuffer` — in-memory hot write area; freeze-and-swap flush to sealed CSR segments
- `EdgeSegmentFlusher` — produces sealed segments with `(src, dst)` CSR layout
- `CscMirrorWriter` — optional CSC companion segments (`csc_*` files) for bidirectional traversal
- Late-arriving edges are flushed inline; the edge `_delta/` merge is removed (**ColumnarRead, 0.3.0**)
- Partition routing by source-node partition key
- `CreateEdgeTableAsync`, `InsertEdgesAsync`, `DeleteEdgeAsync` on `AoudaEngine`
- Graph traversal operators: `TraverseAsync` (BFS k-hop reachability), `KHopNeighborhoodAsync` (BFS with hop distance), `ShortestPathAsync` (bidirectional BFS with CSC; unidirectional without). (**BL-813, 0.3.0**) Each call reads one consistent view of the edge table — its sealed segments with their deletions, and the edges still in the write buffer — so an edge is traversable as soon as `InsertEdgesAsync` returns, and an edge deleted is gone from the next call, whether or not it had been sealed. Before, the operators read sealed segments only: a buffered edge was not found and a delete of a sealed edge was not applied.
- `DeleteEdgeAsync(src, dst)` removes **every** copy of the edge `(src, dst)`, whatever its label, sealed or buffered; an edge inserted again afterwards is a new edge. (**BL-813, 0.3.0**) `SELECT` / `COUNT` over an edge table see the buffered edges too. A generic `DELETE` / `UPDATE` (`DELETE …/rows`, `PATCH …/rows`, a batch, a named mutation) over an edge table reaches its buffered edges too, and a `TRUNCATE` removes them (before, a buffered edge was reported as not matched and stayed, and a `TRUNCATE` left every buffered edge): the statement first seals the table's edge buffers, then runs as it does on sealed edges. A seal that fails — a flush of the edge buffer failed; the server log names why — refuses the statement with nothing changed: `503 SERVICE_UNAVAILABLE` with **no** `Retry-After` (no wait is known to heal it; fix the cause and send the statement again). On a table at durability `memory` the buffered edges are edited in place, which takes a predicate only (no `limit`, order or `RETURNING` on a `DELETE`) and a `SET` of the source, destination or label only (no `SET` expression or `RETURNING` on an `UPDATE` that matches a buffered edge); a statement that asks for more is refused `400 INVALID_REQUEST` with a remedy, nothing changed.
- **A new branch and the parent's buffers:** a branch create copies the parent's buffered rows (see
  [`POST …/branches`](../reference/http-api.md#post-apidatabasesdbbranches)), an edge table's buffered edges and ordinary rows
  included: the create seals every edge buffer into segments, as a backup does. A branch's generic `UPDATE` / `DELETE` and
  `DeleteEdgeAsync` apply to the edges it inherited sealed (they failed).
- **Branches (BL-923, 0.3.0):** a branch's edges survive a crash and a clean close. A branch's open replays its edge frames, and a branch flushes its edge buffers like the main database. Before, nothing flushed them — not even a clean close — so a branch's edges were lost on any restart.
- A flush's segments reach the catalog in one journal record, all or none (**BL-601, 0.15.0**) — the segments of an edge flush. A failure the catalog provably did not record is undone and the rows are flushed again; one it may have recorded is completed and logged (a failed catalog journal write already stops the table's reads until the database is reopened).
- Row conditions for edge traversal: the caller's `read` statements, as one `TableReadPolicy` (**BL-1464, 0.16.0**; ADR 0071)

**Vectors:** a `Float32[]` column with a `vector` declaration, searched by `nearest` — see [Vectors](#vectors) (**Freeze-1, next train**).

### Planned / proposed (committed in shape)

| Planned capability | Stage | ADR / source |
|---|---|---|
| SQL/PGQ graph query language | Stage 2 | ADR 0027 (columnar) §Stage-2 |
| Materialized retrieval queries (k-hop neighborhoods) | Stage 3 | ADR 0027 (columnar) §Stage-3; ADR 0015 |
| Optional Cypher subset for ecosystem compatibility | Stage 3 | ADR 0027 (columnar) §Alternatives-G |
| GraphAr import/export format support | Backlog | BL-064 |
| Iceberg-style bulk-load time travel for graph segments | Backlog | BL-065 |

---

## 2.5 Phase coverage matrix

| Phase | Tasks / reports | Delivered capability | Undone / deferred | Backlog |
|---|---|---|---|---|
| P20 Epic A | `docs/tasks/P20/` P20-S1 | `TableKind.EdgeTable`, `EdgeTableConfig`, catalog WAL framing | — | — |
| P20 Epic B | `docs/tasks/P20/` P20-S2–S4 | Edge WAL/HRA (`EdgeHraBuffer`), `EdgeSegmentFlusher` (CSR), `CscMirrorWriter` (CSC), edge delta merge | CSC-based traversal acceleration limited by WAL replay coverage at Stage 1 | — |
| P20 Epic D | `docs/tasks/P20/` P20-S8 | `TraverseOperator`, `KHopNeighborhoodOperator`, `ShortestPathOperator`; public `AoudaEngine` methods | SQL/PGQ deferred | BL-064 (GraphAr) |
| P20 Epic E | `docs/tasks/P20/` P20-S9–S11 | `BulkLoadAsync` engine primitive; HTTP protocol (`:begin/:append/:commit/:abort/:status/list/force-abort`); C# and TS client surfaces; CLI bulk-load commands | Peer-to-peer segment fan-out, persistent bulk-load sessions across restart | BL-066, BL-067 |
| Freeze-1 `V1`, `V2`, `V4` | `docs/tasks/Freeze-1/` | A vector is a `Float32[]` column with a `vector` declaration (`V1`), searched by a `nearest` source (`V2`); the P20 vector side store (Epic C) deleted (`V4`) | — | — |

---

## 2.6 Capability coverage matrix

| Capability | Implemented | Partial | Missing | Primary evidence | Notes |
|---|---|---|---|---|---|
| Edge table catalog kind (`TableKind.EdgeTable`) | Yes | — | — | `src/Aouda.Engine.Core/Schema/TableKind.cs`; P20-COMPLETION §2 #1 | — |
| Edge WAL frames (insert/delete) | Yes | — | — | `src/Aouda.Engine.Wal/WalPayloads.cs`; P20-COMPLETION §4.1 | — |
| Edge HRA buffer (`EdgeHraBuffer`) | Yes | — | — | `src/Aouda.Engine.Storage/Hra/EdgeHraBuffer.cs` | — |
| Sealed CSR edge segments (`EdgeSegmentFlusher`) | Yes | — | — | `src/Aouda.Engine.Storage/Edge/EdgeSegmentFlusher.cs` | — |
| CSC mirror segments (`CscMirrorWriter`) | Yes | — | — | `src/Aouda.Engine.Storage/Edge/CscMirrorWriter.cs` | Enabled by `EdgeTableConfig.StoreCsc = true` |
| Edge delta merge (`_delta/`) | — | — | Yes | P20-COMPLETION §2 #4 | Removed with delta segments (**ColumnarRead, 0.3.0**) |
| Edge partition routing by source key | Yes | — | — | `src/Aouda.Engine.Api/AoudaEngine.cs` `InsertEdgesAsync`; P20-COMPLETION §4.1 | — |
| `TraverseAsync` operator (BFS k-hop) | Yes | — | — | `src/Aouda.Engine.Query/Operators/TraverseOperator.cs`; P20-COMPLETION §2 #8 | — |
| `KHopNeighborhoodAsync` operator (BFS with hop distance) | Yes | — | — | `src/Aouda.Engine.Query/Operators/KHopNeighborhoodOperator.cs` | — |
| `ShortestPathAsync` operator (bidirectional BFS w/ CSC) | Yes | — | — | `src/Aouda.Engine.Query/Operators/ShortestPathOperator.cs` | Bidirectional only when `StoreCsc: true` |
| SQL/PGQ graph query language | — | — | Yes | ADR 0027 (columnar) §Stage-2 | Stage 2 |
| Row conditions for edges (`TableReadPolicy`) | Yes | — | — | `src/Aouda.Engine.Api/AoudaEngine.cs` (the overloads that take `TableReadPolicy`); ADR 0071 | The overloads without one are the embedded, no-policy path |
| Vector column and `nearest` search | Yes | — | — | ADR 0090; [Vectors](#vectors) | (**Freeze-1, next train**) |
| Embedded-mode parity (edge tables, vectors, bulk load) | Yes | — | — | ADR 0022; `Aouda.Embedded` + `Aouda.Engine.Api` shared binary | No engine-binary divergence |

---

## 2.7 Core concepts and mental model

### 2.7.1 First-class storage primitives

Aouda extends its columnar storage model with the edge table alongside the existing tabular table:

**Tabular table** (`TableKind.Tabular`) — unchanged. Column-per-file, HRA, hot/cold, partitioning, WAL, MQ.

**Edge table** (`TableKind.EdgeTable`) — a specialization of a tabular table where two columns are declared as `(src, dst)` endpoints. The engine:
- Enforces cluster ordering by `(src, dst)` at seal time, producing CSR-shaped segment pages.
- Optionally maintains a CSC mirror (sorted by `(dst, src)`) for backward traversal.
- Routes insert batches by source-node partition key (edges from the same source live in the same partition).
- Builds and exposes adjacency-aware traversal operators over the table — its sealed CSR segments (pruned by their `src` / `dst` statistics) and its write buffer, on one snapshot per traversal (**BL-813, 0.3.0**).
- Late-arriving edges are flushed inline like any other edge; `_delta/` segments are removed (**ColumnarRead, 0.3.0**).
- Stores **edge properties** — every column besides the source, destination and label — as ordinary columns (ADR 0027), scalars
  and arrays alike. What each write path stores in them:

  | Write path | A property column |
  |---|---|
  | Bulk load (`BulkLoadAsync`, `:append` JSON rows or ACB2 frames) | what the row sent; an absent or null cell as on a tabular table (the column's `default`, else `null`; under `coerce` a `NOT NULL` column with no default takes its type's default) |
  | Row API (`InsertRowsAsync`, `POST …/rows`; `PATCH`, `POST …/rows/batch` to change one) | what the row sent, as on a tabular table |
  | `InsertEdgesAsync`, `POST …/edges` (source, destination and label only) | `null`. A table with a property that cannot be `null` — `NOT NULL`, with a `default`, or computed on write — refuses the call (`400 INVALID_REQUEST`, nothing written): write those edges through the row API or a bulk load |

  Before, a bulk load stored every property at its type's default (`0`, `false`, an empty GUID, `null` for a string) whatever the
  row sent, and so did `InsertEdgesAsync` / `POST …/edges`; only the row API kept them.

  An edge inserted through `POST …/edges` keeps the `null` it was stored with when a property's `default` or nullability changes
  later: the change first writes the table's buffered rows and edges to segments, so it reaches only edges
  written after it — in the running server and after a crash replays the log. If they cannot be written out at that moment, the
  change is refused with nothing changed; retry it. A property **added** after an edge was stored reads as on a tabular table (the
  column's `default` at the change, else `null`).

**A vector is a column**, not a primitive of its own (**Freeze-1, next train**): a `Float32[]` column with a `vector` declaration on any
tabular table, stored, logged, flushed and read as every column of its row. See [Vectors](#vectors).

- **A flush that failed does not lose the buffer**. A graceful restart after an edge flush failed replays the WAL for those rows — the
  open is slower, nothing is lost; before, the clean-shutdown marker was written before the last flush and a failed one lost the buffered
  edges. An edge flush takes its segment ids from the catalog's allocator like every other producer, so a flush can no longer mint an id
  another segment holds.

**Key invariant:** Edge storage reuses all existing engine primitives (column-per-file, HRA freeze-and-swap, WAL replay, hot/cold tiering, partition pruning, zone maps). It is not a parallel subsystem.

### 2.7.2 HRA freeze-and-swap is the same for edges and rows

`EdgeHraBuffer` uses the same freeze-and-swap mechanism as the tabular `HraTable` (ADR 0021): a live buffer is frozen (made immutable), a new empty buffer is swapped in, and the frozen snapshot is asynchronously flushed by `HraManager`. Writers never block on flush.

### 2.7.3 Row conditions compose with graph queries

On the server, traversal (`edges:traverse`, `edges:khop`, `edges:shortest-path`) needs a `read` statement on the edge table, and reads
only the rows its `where` admits (**BL-1464, 0.16.0**):
- The condition runs in the scan of every hop of a traversal: an edge it does not admit is not followed.
- A condition that admits nothing (a missing attribute, a column the table lacks) returns an empty result without a read. No statement at
  all is `403 AUTH_POLICY_DENIED`.
- The engine API's overloads without a `TableReadPolicy` are embedded mode, with no policy: every row.
- An unconditional statement on a table other statements restrict writes one `unconditional_access` row (`operation` `graph` for a
  traversal, `edge-insert` for an edge insert; the edge table, once per request). (**BL-1289, 0.9.0**) (**Freeze-1, next train**: the
  `vector` and `vector-insert` operations went with the vector routes; a `nearest` source is audited as any query.)
- A caller whose only `read` statements on the table carry [`embargoSeconds`](../auth/authorization.md#embargo)
  is refused `403 AUTH_EMBARGO_UNSUPPORTED`: traversal (`edges:traverse`, `edges:khop`, `edges:shortest-path`) on an embargoed edge table.
  These reads have no row time to cut by. (**BL-418, 0.9.0**)

A vector search is a query: its row conditions are the query's ([Vectors](#vectors)).

---

## 2.8 How Aouda implements it

### Architecture overview

```
InsertEdgesAsync
    │
    ├─ WAL frame append (EdgeInsertV2)
    │
    ├─ EdgeHraBuffer  (hot write area)
    │       │
    │       └─ HraManager: freeze-and-swap trigger
    │               │
    │               └─ EdgeSegmentFlusher → CSR segments + csc_* files
    │
    └─ Cold segment registry & manifest updated → operator visibility

TraverseAsync / KHopNeighborhoodAsync / ShortestPathAsync
    └─ TraverseOperator / KHopNeighborhoodOperator / ShortestPathOperator
           └─ Scans CSR sealed segments; optional CSC for bidirectional BFS
           └─ Row conditions of the caller's read statements (TableReadPolicy), in the scan of every hop
```

### 2.8.1 Critical path walk-throughs

**Walk-through 1: Edge insert → CSR sealed segment → traversal**

1. Caller invokes `AoudaEngine.InsertEdgesAsync("relations", srcs, dsts, ...)`.
2. Engine resolves table entry; validates `Kind == EdgeTable`.
3. `AwaitBulkLoadLockReleaseAsync` blocks if a bulk-load job holds the table lock.
4. Edges grouped by source-node partition key (if partitioned); each group dispatched to its `EdgeHraBuffer`.
5. WAL frame `WalTag.EdgeInsertV2` written before buffer mutation (each edge with its edge row id; **BL-837, 0.3.0**).
6. `EdgeHraBuffer.InsertEdges` appends `(src, dst)` pairs.
7. `HraManager` checks row/byte thresholds; when threshold met → freeze-and-swap.
8. `EdgeSegmentFlusher` sorts by `(src, dst)`, writes CSR column pages; if `StoreCsc = true`, `CscMirrorWriter` writes CSC companion (`csc_*`).
9. `SegmentManifest` written (version 6; the edge label and `StoreCsc` are the table's `EdgeTableConfig` in the catalog, not manifest fields — **Freeze-1, next train**).
10. Cold segment registry updated; segment becomes visible to `TraverseOperator`.
11. `TraverseAsync` reads CSR pages to enumerate neighbors; uses bidirectional BFS with CSC when available.

Key observability: `Perf.CompactionFloorSuppressed` (if flush suppressed by floor); WAL replay reconstructs `EdgeHraBuffer` on crash recovery.

Relevant tests: `tests/Aouda.Engine.Storage.Tests/Edge/SealedEdgeSegmentTests.cs`, `tests/Aouda.Engine.Storage.Tests/Hra/EdgeHraBufferTests.cs`, `tests/Aouda.Engine.Query.Tests/Operators/TraverseOperatorTests.cs`, `tests/Aouda.Engine.Api.Tests/InsertEdgesApiTests.cs`.

**Walk-through 2: WAL replay after crash**

1. On `AoudaEngine.OpenAsync`, WAL log is replayed frame by frame.
2. `WalTag.EdgeInsertV2` and `EdgeDelete` frames re-feed `EdgeHraBuffer` (restores in-flight hot edge data; frames a sealed segment already holds are skipped) — (**BL-837, 0.3.0**) before, edge frames were not replayed. A branch replays its own edge frames too. A format-1 `EdgeInsert` frame past the checkpoint is refused at open.
3. Sealed segments already on disk are registered via cold segment registry (not replayed).
4. After replay, HRA and cold registry both reflect the last durable state.

Relevant tests: `tests/Aouda.Engine.Wal.Tests/` (WAL replay); `tests/Aouda.Engine.Storage.Tests/Hra/EdgeHraBufferTests.cs` (restart scenarios).

**Walk-through 3: `ShortestPathAsync` bidirectional BFS**

1. Engine validates `Kind == EdgeTable`.
2. `ShortestPathOperator.ShortestPathAsync` is invoked with `tableDef`.
3. If `tableDef.EdgeConfig.StoreCsc == true`: bidirectional BFS — forward BFS from node `a` over CSR segments + backward BFS from node `b` over CSC segments. Both fronts advance alternately until they meet.
4. If `StoreCsc == false`: unidirectional BFS over CSR only (potentially slower for long paths).
5. Returns node sequence `[a, ..., b]`; empty if no path exists.

Relevant test: `tests/Aouda.Engine.Query.Tests/Operators/ShortestPathOperatorTests.cs`.

---

## 2.9 Why Aouda is different

| Capability question | Typical systems | Aouda approach | User impact |
|---|---|---|---|
| Store graphs, vectors, and rows together | Requires Postgres + Neo4j + Pinecone (3 systems) | All three in one engine; same WAL, same tiering, same auth | Zero ETL between modalities; one on-call rotation |
| Unified authorization across modalities | Each system enforces its own model; joins across ACLs require bespoke glue | One policy: a statement's row condition governs rows, edge traversal and a `nearest` search | Row-level access composes with graph traversal and vector search at query time; a search is pre-filtered, so a row-scoped reader still gets `k` rows |
| A vector is a column of its row | Vector databases keep vectors in a store beside the rows | A `Float32[]` column with a `vector` declaration: one write, one delete, one security rule with its row | No second store to keep in step; a search joins, groups and pages like any query source |
| Graph/vector in embedded mode | Embedded graph and vector engines are separate products | Edge tables, vector columns and `nearest`, and `BulkLoadAsync` work identically in `Aouda.Embedded` and the server (ADR 0022) | Agentic loops and local AI apps use the same storage API as the server deployment |

---

## 2.10 Configuration and settings reference

### EdgeTableConfig fields

| Field | Type | Required | Allowed values | Notes |
|---|---|---|---|---|
| `SrcColumn` | `string` | Yes | Column name | Column name (not ID) of the source-node endpoint |
| `DstColumn` | `string` | Yes | Column name | Column name of the destination-node endpoint |
| `EdgeLabel` | `string?` | No | Any string | Stored in the table's catalog entry; not used by traversal operators for filtering in Stage 1 |
| `StoreCsc` | `bool` | No | `true`/`false` (default `false`) | When `true`, `CscMirrorWriter` produces CSC companion segment files. Required for bidirectional `ShortestPathAsync`. Has storage cost (~same as CSR). |

A vector column's only configuration is its `vector` declaration, `dimensions` and `metric` ([Vectors](#vectors)).

---

## 2.11 API and CLI coverage reference

### API coverage matrix

| Capability | .NET API | TypeScript API | HTTP/Protocol | Status |
|---|---|---|---|---|
| Create edge table | `AoudaEngine.CreateEdgeTableAsync` | Not documented (see §2.20) | `POST …/edge-tables` | Implemented |
| Insert edges | `AoudaEngine.InsertEdgesAsync` | Not documented | `POST …/tables/{name}/edges` | Implemented |
| Delete edge | `AoudaEngine.DeleteEdgeAsync` | Not documented | No route | Implemented |
| BFS traversal | `AoudaEngine.TraverseAsync` | Not documented | `POST …/tables/{name}/edges:traverse` | Implemented |
| K-hop neighborhood | `AoudaEngine.KHopNeighborhoodAsync` | Not documented | `POST …/tables/{name}/edges:khop` | Implemented |
| Shortest path | `AoudaEngine.ShortestPathAsync` | Not documented | `POST …/tables/{name}/edges:shortest-path` | Implemented |
| Vector search | `Source.Nearest(...)` in a query spec | `nearest(...)` in a query | `POST …/query` with a `nearest` source | Implemented (**Freeze-1, next train**) |
| Bulk load (edge tables, tables with vector columns) | `AoudaEngine.BulkLoadAsync`, `AoudaClient.BulkLoadAsync` | `client.table(name).bulkLoad(...)` | `POST .../bulk-load:begin` etc. | Implemented — see §2.18 |

### Missing API matrix

| Intended capability | Missing API surface | Current workaround | Planned source | Priority |
|---|---|---|---|---|
| SQL/PGQ graph queries | No SQL graph query endpoint | Use method-level operators | ADR 0027 (columnar) Stage 2 | High |
| TypeScript graph method APIs | No TS SDK surface for `TraverseAsync` etc. | Call the [REST endpoints](#rest-endpoints) directly | Not yet planned | Medium |
| HTTP edge delete | No route for `DeleteEdgeAsync` | Engine API, or a generic `DELETE …/rows` on the edge table | Not yet planned | Low |
| GraphAr import | No CLI or API import command | Manual edge `InsertEdgesAsync` | BL-064 | Low |

### REST endpoints

(**Pass-10**: these routes exist on the server; earlier revisions of this guide said the operators were not exposed over REST.)
Every graph operation above except the delete is an HTTP route under `/api/databases/{db}`, on the admin listener (the data-plane
listener answers `404`). Neither SDK wraps them yet, so a client calls them directly with JSON. The full request and response
fields are in the [HTTP reference](../reference/http-api.md#graph-endpoints).

| Operation | Route | Body → answer |
|---|---|---|
| Create edge table | `POST …/edge-tables` | `{ name, srcColumn, dstColumn, edgeLabel?, storeCsc?, … }` → `201 { name }` |
| Insert edges | `POST …/tables/{name}/edges` | `{ srcs, dsts, edgeLabels? }` → `{ edgesInserted, token }` |
| BFS traversal | `POST …/tables/{name}/edges:traverse` | `{ startNodeId, hops? }` → `{ neighborIds, executionMs }` |
| K-hop neighborhood | `POST …/tables/{name}/edges:khop` | `{ startNodeId, k }` → `{ nodeIds, hops, executionMs }` |
| Shortest path | `POST …/tables/{name}/edges:shortest-path` | `{ a, b }` → `{ path, executionMs }` |

(**Freeze-1, next train**) The vector routes — `POST …/tables/{name}:create-vector-column`, `POST …/tables/{name}/vectors/{column}`,
`POST …/vectors/{column}:nearest`, `GET …/vectors/{column}:export` — are removed and answer `404`. Declare a vector column with the
table, write it with the rows routes, and search it with a `nearest` source on `POST …/query` ([Vectors](#vectors)).

The answers that list several results are **column arrays**, like every row-shaped answer of the API: `:khop` answers `nodeIds`
and `hops` with node *i* at index *i* of both (**Lead S12, 0.6.0; breaking**: it was `"nodes": [{"nodeId", "hops"}]`, one
object per result).

```bash
# The follow graph of Scenario 1, over HTTP
curl -X POST "$AOUDA/api/databases/social/edge-tables" -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{ "name": "follows", "srcColumn": "src_id", "dstColumn": "dst_id", "storeCsc": true }'

curl -X POST "$AOUDA/api/databases/social/tables/follows/edges" -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{ "srcs": [1, 1, 2], "dsts": [2, 3, 4] }'

curl -X POST "$AOUDA/api/databases/social/tables/follows/edges:khop" -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{ "startNodeId": 1, "k": 2 }'
# → { "nodeIds": [2, 3, 4], "hops": [1, 1, 2], "executionMs": 1 }
```

The reads (`edges:traverse`, `edges:khop`, `edges:shortest-path`) take the same freshness parameters as `POST …/query`
(`at_least`, `waitMs`, …), and the caller's row conditions apply to them as in §2.7.3.

### .NET examples

**Create an edge table:**

```csharp
using Aouda.Engine.Core.Schema;
using Aouda.Engine.Api;

var tableId = await engine.CreateEdgeTableAsync(
    name: "follows",
    edgeConfig: new EdgeTableConfig(
        SrcColumn: "src_id",
        DstColumn: "dst_id",
        EdgeLabel: "follows",
        StoreCsc: true),            // enable bidirectional BFS
    columns: new[]
    {
        ("src_id", DataType.Int64, false, /*pk order*/1, /*partition*/null, /*cluster*/1, /*partFn*/null),
        ("dst_id", DataType.Int64, false, null, null, 2, null),
    });
```

(**Freeze-1, next train**) The edge columns' tuples have no encoder element (0.20.x's third, `EncoderPreference.Auto`); the type is followed by `isAutoIncrement` (BL-768).

**Insert edges:**

```csharp
// Insert edges: node 1 follows nodes 2 and 3; node 2 follows node 4
await engine.InsertEdgesAsync(
    tableName: "follows",
    srcs: new long[] { 1, 1, 2 },
    dsts: new long[] { 2, 3, 4 });
```

**Traverse 1-hop neighbors:**

```csharp
long[] oneHopNeighbors = await engine.TraverseAsync(
    tableName: "follows",
    startNodeId: 1,
    hops: 1);
// Returns [2, 3]
```

**K-hop neighborhood with hop distances:**

```csharp
var neighborhood = await engine.KHopNeighborhoodAsync(
    tableName: "follows",
    startNodeId: 1,
    k: 2);
// Returns [(NodeId: 2, Hops: 1), (NodeId: 3, Hops: 1), (NodeId: 4, Hops: 2)]
```

**Shortest path:**

```csharp
long[] path = await engine.ShortestPathAsync(
    tableName: "follows",
    a: 1,
    b: 4);
// Returns [1, 2, 4] when StoreCsc: true (bidirectional BFS)
// or unidirectional BFS result when StoreCsc: false
```

**Common mistake (edge table):** Calling `InsertEdgesAsync` on a tabular table throws `InvalidOperationException("Table '...' is not an edge table (Kind=Tabular).")`.

**A vector search** is a query source, in either SDK and the embedded engine: see [.NET client — nearest rows](../clients/dotnet.md#nearest-rows-freeze-1-next-train) and
[Query — nearest rows](query.md#nearest-rows).

---

### TypeScript examples

TypeScript graph method APIs (Traverse, etc.) are not yet exposed in `@aouda/client`: call the [REST endpoints](#rest-endpoints) with `fetch`. A vector search is `nearest(...)` in `client.query(...)` ([TypeScript client](../clients/typescript.md#nearest-rows--nearest-freeze-1-next-train)). Evidence for TS bulk-load surfaces (`client.table(name).bulkLoad(...)`) is documented in `P20-COMPLETION.md §5.2` via cross-repo task reports; see §2.20 for the source-evidence status of TS surfaces.

---

## 2.12 Scenario playbooks

### Scenario 1: Build and traverse a social follow graph

**When to use:** You have a user-follow relationship and want to recommend second-degree connections.

**Steps:**

```csharp
// 1. Create edge table with CSC for bidirectional lookups
await engine.CreateEdgeTableAsync(
    name: "follows",
    edgeConfig: new EdgeTableConfig("src", "dst", StoreCsc: true),
    columns: new[]
    {
        ("src", DataType.Int64, false, 1, null, 1, null),
        ("dst", DataType.Int64, false, null, null, 2, null),
    });

// 2. Bulk-load initial graph (or use InsertEdgesAsync for online writes)
// Bulk-load path: see docs/dev/Functionality-Bulk-Load.md

// 3. Query 2-hop neighborhood for user 42
var hood = await engine.KHopNeighborhoodAsync("follows", startNodeId: 42, k: 2);
var secondDegree = hood.Where(n => n.Hops == 2).Select(n => n.NodeId);

// 4. Find shortest path between users 42 and 99
long[] path = await engine.ShortestPathAsync("follows", 42, 99);
```

**Expected result checks:**
- `hood` is ordered by `(Hops ascending, NodeId ascending)`.
- `path` is `[42, ..., 99]` (both endpoints included) or empty if unreachable.
- Traversal reads the edges still in `EdgeHraBuffer` as well as the sealed CSR segments (**BL-813, 0.3.0**): an edge is traversable as soon as `InsertEdgesAsync` returns.

For semantic search over embeddings, see [Query — nearest rows](query.md#nearest-rows): its example searches a `docs` table's
`embedding` column among one tenant's rows.

---

## 2.13 Operations and observability

### What to monitor first

| Question | Practical answer |
|---|---|
| Are edges becoming visible to traversal? | An edge is traversable when its insert returns: traversal reads the write buffer (**BL-813, 0.3.0**); WAL replay re-populates `EdgeHraBuffer` on restart |
| Are flush threshold events happening? | `Perf.CompactionFloorSuppressed` — incremented when a triggered flush was held back by the compaction floor (see `Functionality-HotCold-And-Memory.md`) |

### Key events and signals

| Event / metric | Location | When it fires |
|---|---|---|
| Edge flush triggered | `HraManager.RegisterEdge` → `CompactionWorker` threshold | Edge HRA hits `MaxBufferedRowsPerTable` or `MaxBufferedBytesPerTable` |
| Compaction floor suppressed | `Perf.CompactionFloorSuppressed` | HRA triggered but below `MinFlushRows` / `MinFlushBytes` |
| WAL replay edge frames | WAL replay log | On `AoudaEngine.OpenAsync` after crash |
| Policy deny-early | `AoudaEngine` (empty result returned) | `TableReadPolicy.AdmitsNothing` |

### Recovery expectations

- **Crash during edge insert:** WAL replay reconstructs `EdgeHraBuffer` up to the last durable WAL frame. Unflushed rows in HRA that were not WAL-framed are lost.
- **Crash during bulk-load:** In-flight bulk-load segments are discarded; caller restarts the load from its upstream source. `BulkLoadResumeWatchdog` and `rowsDurablyCommitted` cursor support safe resume. See `docs/dev/Functionality-Bulk-Load.md`.
- **Cold segment remains after crash:** Sealed segments on disk are registered from the manifest at open time; not replayed from WAL.

### Tuning sequence

1. **CSC mirror cost:** `StoreCsc: true` doubles sealed edge segment storage. Only enable if `ShortestPathAsync` bidirectional speed or backward traversal is needed.

---

## 2.14 Troubleshooting by symptom

| Symptom | Likely cause | What to do |
|---|---|---|
| `TraverseAsync` returns empty even though edges were inserted | Not the flush: traversal reads buffered edges (**BL-813, 0.3.0**) | Check the start node, the edge's partition, and the caller's `read` statements |
| `InvalidOperationException: Table '...' is not an edge table` | Called `InsertEdgesAsync` on a tabular table | Confirm table was created with `TableKind.EdgeTable` (use `CreateEdgeTableAsync`) |
| `ShortestPathAsync` is slow or returns a long path | `StoreCsc: false`; using unidirectional BFS | Re-create the edge table with `StoreCsc: true` for bidirectional BFS (requires data reload) |
| Edge traversal returns unexpected nodes | Cross-partition traversal not supported in Stage 1; edges from other partitions not reachable from a cross-partition query | Ensure the start node's partition is accessible and edges are routed to the same partition as their source |
| Traversal returns nothing | The caller's `read` statement has a `where` that admits no edge row: a missing attribute, a value of another partition | `whoami` shows the statement and the principal's attributes. No statement at all is `403 AUTH_POLICY_DENIED`, not an empty `200` |
| `404` on `…:create-vector-column`, `…/vectors/{column}`, `…:nearest` or `…:export` (**Freeze-1, next train**) | The vector side store's routes are removed | Declare a `Float32[]` column with a `vector` declaration, write it as rows, search it with a `nearest` source ([Vectors](#vectors)) |

---

## 2.15 Verification ledger

| Verification scope | Command | Result | Date (UTC) | Notes |
|---|---|---|---|---|
| Edge write/flush/traverse path (all tests) | `dotnet test tests/Aouda.Engine.Storage.Tests --filter "FullyQualifiedName~Edge" --no-build --verbosity minimal` | Pass | 2026-05-19 | Covers `EdgeHraBufferTests`, `SealedEdgeSegmentTests`, `EdgeDeltaMergeTests` |
| Query operator tests | `dotnet test tests/Aouda.Engine.Query.Tests --filter "FullyQualifiedName~Operators" --no-build --verbosity minimal` | Pass | 2026-05-19 | Covers `TraverseOperatorTests`, `KHopNeighborhoodOperatorTests`, `ShortestPathOperatorTests` |
| Engine API integration (edge insert) | `dotnet test tests/Aouda.Engine.Api.Tests --filter "InsertEdgesApiTests" --no-build --verbosity minimal` | Pass | 2026-05-19 | — |

---

## 2.16 Test coverage matrix

| Capability | Test files / suites | Current status | Coverage strength | Notes |
|---|---|---|---|---|
| `EdgeHraBuffer` insert/delete/replay | `tests/Aouda.Engine.Storage.Tests/Hra/EdgeHraBufferTests.cs` | Pass | Strong | — |
| Edge sealed CSR segments | `tests/Aouda.Engine.Storage.Tests/Edge/SealedEdgeSegmentTests.cs` | Pass | Strong | — |
| `TraverseAsync` BFS | `tests/Aouda.Engine.Query.Tests/Operators/TraverseOperatorTests.cs` | Pass | Strong | — |
| `KHopNeighborhoodAsync` BFS with hop distances | `tests/Aouda.Engine.Query.Tests/Operators/KHopNeighborhoodOperatorTests.cs` | Pass | Strong | — |
| `ShortestPathAsync` bidirectional BFS | `tests/Aouda.Engine.Query.Tests/Operators/ShortestPathOperatorTests.cs` | Pass | Strong | Both CSC and non-CSC paths covered |
| `InsertEdgesAsync` engine API (round-trip) | `tests/Aouda.Engine.Api.Tests/InsertEdgesApiTests.cs` | Pass | Medium | Insert + traverse; CSC path not directly tested at API level |

---

## 2.17 Testing gaps and proposed tests

| Gap | Why it matters | Proposed test | Priority |
|---|---|---|---|
| Bidirectional BFS path correctness with CSC | `ShortestPathAsync` correctness for asymmetric graphs (directed edges) | Add directed-graph test case in `ShortestPathOperatorTests.cs` where CSR-only path would differ from bidirectional BFS | Medium |

---

## 2.18 Known gaps and undone work

| ID | Status | User-visible impact | Detail |
|---|---|---|---|
| BL-064 | Open | No GraphAr import from Neo4j or Apache GraphAr format | Manual edge `InsertEdgesAsync` only; no batch import onboarding tool |
| BL-065 | Open | No Iceberg-style time travel for bulk-loaded graph segments | Retry may duplicate segment rows; no multi-version query |
| BL-066 | Open | Bulk-load segments replicated from primary only (no peer-to-peer fan-out) | Primary replica egress bottleneck at very high replication fan-out |
| BL-067 | Open | Bulk-load session state is in-memory; restarting the server loses in-flight session metadata | Clients must restart interrupted bulk-load jobs from scratch after server restart |
| Stage 2 | Planned | No SQL/PGQ | — |
| TypeScript graph method APIs | Missing | TS SDK consumers cannot traverse edges natively | Evidence in P20-COMPLETION §5.2 is cross-repo only; no TS source confirmed in this workspace |
| HTTP REST graph endpoints | Partial | An HTTP client can create edge tables, insert edges, traverse, take a k-hop neighborhood or a shortest path ([REST endpoints](#rest-endpoints)); it cannot delete an edge by its pair | No route for `DeleteEdgeAsync`. (**Pass-10**: this row said the operators had no controller; `GraphVectorController` exposes them) |
| Edge and vector bulk load | Available | `BulkLoadAsync` (and `:begin` / `:append` / `:commit`) loads an edge table — every column, properties included. (**Freeze-1, next train**) A table with a vector column loads as any table: its `Float32[]` column is a JSON array per row or a `Float32[]` column of an ACB2 frame, on the batch or ingest path, spilling when it must, sorted by its cluster key | A load's segments are visible only once it commits |

---

## 2.19 References

### ADRs

- ADR 0027 (columnar) — `docs/decisions/0027-columnar-native-graph-and-vector.md` — primary design authority for edge tables
- ADR 0090 — `docs/decisions/0090-vectors-before-1-0.md` — a vector is a `Float32[]` column with a declaration (`D-1`), searched by `nearest` (`D-5`); the side store deleted (`D-6`)
- ADR 0001 — column-per-file storage (foundation)
- ADR 0007 — hot/cold tiering
- ADR 0009 — partitioning (source-node routing for edges)
- ADR 0021 — HRA freeze-and-swap (same mechanism for `EdgeHraBuffer`)
- ADR 0022 — licensing (embedded parity for graph/vector)
- ADR 0071 — principals and policy (row conditions on edges and rows)
- ADR 0030 — bulk-load replication (covers `BulkLoadAsync` write path)

### Task docs

- `docs/tasks/P20-COMPLETION.md` — P20 forensic record
- `docs/tasks/Freeze-1/Freeze-1-V1-Vector-Declaration.md`, `Freeze-1-V2-Nearest.md`, `Freeze-1-V4-The-Vector-Cut.md` — vectors before 1.0
- `docs/tasks/BL-COMPLETION.md` — backlog item registry

### Code paths

| Symbol | File |
|---|---|
| `EdgeTableConfig`, `TableKind` | `src/Aouda.Engine.Core/Schema/TableKind.cs` |
| `VectorDeclaration` | `src/Aouda.Engine.Core/Schema/VectorDeclaration.cs` |
| `EdgeHraBuffer` | `src/Aouda.Engine.Storage/Hra/EdgeHraBuffer.cs` |
| `HraManager.RegisterEdge` | `src/Aouda.Engine.Storage/HraBg/HraManager.cs` |
| `EdgeSegmentFlusher` | `src/Aouda.Engine.Storage/Edge/EdgeSegmentFlusher.cs` |
| `CscMirrorWriter` | `src/Aouda.Engine.Storage/Edge/CscMirrorWriter.cs` |
| `ManifestSerializer` | `src/Aouda.Engine.Storage/Manifest/ManifestSerializer.cs` |
| `TraverseOperator` | `src/Aouda.Engine.Query/Operators/TraverseOperator.cs` |
| `KHopNeighborhoodOperator` | `src/Aouda.Engine.Query/Operators/KHopNeighborhoodOperator.cs` |
| `ShortestPathOperator` | `src/Aouda.Engine.Query/Operators/ShortestPathOperator.cs` |
| `AoudaEngine` (public methods: CreateEdgeTableAsync, InsertEdgesAsync, Traverse*, ShortestPathAsync, DeleteEdgeAsync) | `src/Aouda.Engine.Api/AoudaEngine.cs` |

### Test suites

- `tests/Aouda.Engine.Storage.Tests/Edge/` — edge flusher
- `tests/Aouda.Engine.Storage.Tests/Hra/EdgeHraBufferTests.cs`
- `tests/Aouda.Engine.Query.Tests/Operators/` — the graph operators
- `tests/Aouda.Engine.Api.Tests/InsertEdgesApiTests.cs`

---

## 2.20 What is missing from this document?

The following evidence could not be fully verified from local source materials and should be resolved before marking this document authoritative for those areas:

1. **TypeScript SDK surface for graph** — `P20-COMPLETION.md §5.2` states `client.table(name).bulkLoad(...)` etc. are shipped in `aouda-client-ts`, but the TypeScript client repo was not inspected for this document. TypeScript graph method APIs (Traverse) were not confirmed and are listed as Missing in the API coverage matrix. A follow-up pass against `aouda-client-ts` is needed to confirm or add those surfaces.

2. **HTTP REST graph endpoints** — Resolved (**Pass-10**). Earlier revisions said no controller exposed the operators; `src/Aouda.Server/Controllers/GraphVectorController.cs` does, and the routes are documented in §2.11 [REST endpoints](#rest-endpoints) and the [HTTP reference](../reference/http-api.md#graph-endpoints). Only the delete has no route.
