---
title: "Defaults Reference"
nav_order: 7.5
parent: "Guides"
---

# Defaults reference

Aouda ships with **zero required configuration** — this page is the two-minute answer to "what did the
server just decide for me, and how do I change it?" Every number below is generated from, or checked
against, `docs/decisions/0039-bounded-durability-and-memory-ceilings.md` (memory) and
`docs/decisions/0009-partitioning-multitenancy.md` (partitioning) in the engine repository, or the
config source itself. If a number here and the running server ever disagree, `GET /api/server/memory`
and the server's own startup log line are authoritative — this page explains what produced them.

---

## Memory: `MaxTotalRamBytes` and what it splits into

The server's memory budget is a fraction of **detected** host (or cgroup) memory, then split into a
governed budget, a per-database share, and per-category ceilings within that share. Two things move the
fraction: whether detection found a **real isolation boundary** (a cgroup v2/v1 limit — you were
explicitly granted this many bytes) or **fell back** (`GCMemoryInfo` or physical RAM — the host merely
*has* this much memory; nothing says you own it alone).

`MaxTotalRamBytes` defaults to **`0`, meaning "derive it from the host"** (the two rows below); any positive value you set is
kept as is, and it is an RSS ceiling for the whole process ([sizing](sizing.md)). (**0.4.0:** the default was 2 GiB, and the
server derived the budget whenever the value equalled it, so an explicit `--max-memory 2147483648` was silently replaced by
70 % of the container's limit, or 40 % of the host's memory where there was none — 26 GB on a 64 GB machine. An explicit 2 GiB
is now honoured.)

| Value | Formula | Restoring key |
|---|---|---|
| `MaxTotalRamBytes` (explicit) | the value set, kept as is — also exactly 2 GiB (**0.4.0**) | `Aouda:Memory:MaxTotalRamBytes`, `--max-memory`; `0` (the default) derives |
| Minimum explicit ceiling for a materialized-query load (**MqConverge, next train**) | **1.5 GiB** on 16 cores (1408 MiB on 1–4, 1472 MiB on 8, 1792 MiB on 32, 2176 MiB on 64): the measured 1.5 GiB (at 50 M source rows, and held at 200 M), moved by the GC's working room, rounded up to 64 MiB. Below it a heavy build or refresh ran the heap at its limit, where .NET 10 can end the process. An explicit `MaxTotalRamBytes` below it with a materialized query defined is **warned** at start and at every create, and reported on `GET /api/server/memory` (`minimumCeiling.below`); nothing is refused, and a derived ceiling is not judged (a live resize makes it the operator's). See [Sizing](sizing.md) | derived from the GC's shape, not settable |
| `MaxTotalRamBytes` (cgroup-bounded) | `0.70 × detected`, floor 256 MB | `Aouda:Memory:MaxTotalRamBytes` (set explicitly to skip detection) |
| `MaxTotalRamBytes` (fallback) | `min(0.40 × detected, 0.70 × available)` at this boot, floor 256 MB. No grant: every boot under `BackPressure` logs one warning, and nothing is remembered across boots (**WorkloadCore, 0.3.0**) | same — or a container memory limit, which makes it the cgroup row |
| `RuntimeOverheadReserve` | `0.15 × configured`, floor `min(192 MB, 0.40 × configured)`, ceiling 4 GB | derived, not directly settable |
| Governed budget | `configured − RuntimeOverheadReserve`; less, under an explicit ceiling, the runtime's measured reserve above `T33` (after 30 s above it; given back 32 MiB every 10 s) (**BL-1007, next train**) | derived |
| Per-database share (`T19`) | `governed × yourWeight / Σ everyone's weight` | `databases.<name>.memoryWeight` in `aouda.json` (default `1`; **BL-1463, 0.16.0**, before `Aouda:Databases:<name>:MemoryWeight`) |
| Page cache (`T12`) | `0.10 ×` each database's own share, floor 8 MB, and it follows the share when it is recomputed (**Lead S10, 0.6.0**). **On** (**ColumnarRead, 0.3.0** — it was off in `Constrained`, the resource mode a database started in; the modes are deleted, **WorkloadCore S17, 0.3.0**). A read whose pages are more than the cache holds admits at most half of it (**Lead S10, 0.6.0**). **Counted in pool pages** (**MemExact, next train**): the cap bounds the pool pages its cached pages occupy (a page of up to 2 KiB a slot of 256 B … 2 KiB in a shared 4 KiB pool page, a larger one the smallest of the ten pool page sizes, 4 KiB … 2 MiB, that holds it), pages a running read still holds, and the account's idle credits — so it holds fewer cached pages than their raw sizes suggest; a cached page larger than 2 MiB is read, never kept; the account also holds the cache's index (a 64-byte record per cached page and its table), counted beside the cap (**MemExact, next train**) | `Aouda:Memory:MaxPageCacheBytes` (the server's total, scaled to each database's share — **Lead S10, 0.6.0**), or `memory.maxPageCacheBytes` in `PATCH /admin/config` at runtime; `Aouda:Memory:PageCacheEnabled = false` turns the cache off |
| L2 hot-key cache ceiling (`T13`) | `0.05 × governed`, floor 4 MB, enforced as one **aggregate** across every keyed table in the database | derived — raise the database's share (above) or its `MemoryWeight` |
| Transient pool (`T15`) | `clamp(0.04 × governed, 4 MB, T9)`, `T9` being 90 % of the governed budget. One formula on every host (**WorkloadCore S17, 0.3.0** — `Abundant` raised the fraction to 0.15) | derived |
| Apply reserve (**MqConverge, next train**) | `min(max(8 MiB, 0.005 × ceiling), 64 MiB, ceiling / 16)` of each governor's ceiling, below the small-write reserve. `Background` and `Maintenance` grants and steps are tested without it; a queued apply's `Streaming` grant that finds no room is served its minimum from it. | derived |
| Maintenance reserve (**MqConverge B2, next train**) | Whole 4 MiB batch-fold workers' fixed memory, as many as a sixteenth of each governor's ceiling holds, at most two: none below a 64 MiB ceiling, 4 MiB from 64 MiB, 8 MiB from 128 MiB, beside the apply reserve. Below 64 MiB nothing is set aside, so a small database's recovery and rebuilds keep the room they had (**MqConverge B2f, next train**). `Background` and `Maintenance` grants and steps are tested without it too; a batch-fold worker's grant that finds no room is served its 4 MiB from it, even above the heap's measured line and ahead of other `Background` work waiting for room (which the reserve never serves). (**MqConverge, next train**) A worker's grant also holds its scan's decode buffers (one row group of every column the build reads, about 64 KiB a column), so a build whose fold's smallest tables do not fit beside them asks more than 4 MiB a worker — a pooled build of many queries over a wide source a little more, a filter that keeps whole rows of a hundred-column table about twice as much. The reserve serves a worker only its whole ask: no such worker below a 128 MiB ceiling, at most one from there up. | derived |
| Per-table flush trigger (`T16`) | `clamp(T11 / max(n, 4), min(1 MB, T11 / n), 64 MB)` — `T11` the write buffer's ceiling (15 % of governed, floor 16 MB), `n` the tables sharing it (**WorkloadCore S17, 0.3.0** — `Abundant` raised the ceiling to 1 GB) | derived |
| Per-table hot budget (`T18`) | `clamp(T10 / max(n, 4), min(8 MB, T10 / n), 1 GB)` — `T10` the hot ceiling (45 % of governed, floor 32 MB) (**WorkloadCore S17, 0.3.0** — `Abundant` raised the ceiling to 16 GB) | `Aouda:Memory:MaxHotBytes` sets `T10`, or `memory.maxHotBytes` in `PATCH /admin/config` at runtime |
| The cgroup's cap (**MemExact, next train**) | Under a cgroup v2 limit — the lowest `memory.max` and `memory.high` on the process's cgroup path — the effective total is the configured (or derived) total capped by that limit less a headroom of `max(64 MiB, 5 %)` of it. Re-read every 10 s and when `memory.events` changes; a change resizes the budget as a live resize does, and is not persisted. A derived budget is re-derived as 70 % of the new limit | none: follows the cgroup |
| Pool commit headroom (**MemExact, next train**) | The page pool commits memory only while, at **every** level of the process's cgroup path that has a limit, that level's limit less its own **unreclaimable** use (its `memory.current` less its page cache) keeps `max(64 MiB, 5 %)` of that limit free after it — an ancestor with a higher limit but less room (its use includes sibling cgroups') refuses as the process's own cgroup does; else the page is refused by name. A `memory.high` or `memory.max` of `0` is a limit of 0 (every commit refused), not `max` | derived |
| PSI wake (**MemExact, next train**) | `memory.pressure`'s `some avg10` at or above **10 %** wakes the memory broker to release caches; it refuses nothing | derived |
| Process reading tolerance (**MemExact, next train**) | Anonymous RSS may exceed the pool + the GC's committed bytes + the runtime's native memory (read from `smaps` once a minute, its high-water over ten readings) by `max(16 MiB, 2 %)` of the configured total before a breach is counted | derived |
| Heap hard limit `T4'` (**MemExact, next train**) | configured − the runtime's reserve (`T33`, or its high-water plus `max(16 MiB, 1/8)` in 8 MiB steps, at most half) − the page pool's committed bytes, at least 64 MiB. Lowered at runtime only for an explicit ceiling (configured, or set by a live resize), as before; a derived budget stays derived when the cgroup's limit moves it | derived |
| Bulk-load ingest buffer budget | `max(0.04 × yourDatabaseShare, 8 MB)`, growing with headroom in the server's shared memory governor instead of stopping at a fixed number (P45). The headroom is the transient pool (`T15`) less what reads and other loads hold; a materialized query's batch build no longer counts against it (**MqConverge, next train**: its memory is its own `BatchBuild` category), so a load beside a first build is no longer held at the 8 MB floor | `Aouda:BulkLoad:IngestBufferBudgetFraction`, or `Aouda:BulkLoad:MaxIngestBufferBudgetBytes` to pin an explicit ceiling in bytes |

Worked at three detected host sizes, both branches (all figures in MB unless marked GB; rounded to the
nearest whole MB):

| Detected host | 2 GB | 8 GB | 32 GB |
|---|---|---|---|
| `MaxTotalRamBytes` — cgroup-bounded (`0.70×`) | 1434 | 5734 | 22938 (22.4 GB) |
| `MaxTotalRamBytes` — fallback (`0.40×`) | 819 | 3277 | 13107 (12.8 GB) |
| `RuntimeOverheadReserve` — cgroup-bounded | 215 | 860 | 3441 |
| `RuntimeOverheadReserve` — fallback | 192 (floor binds) | 492 | 1966 |
| Governed budget — cgroup-bounded | 1219 | 4874 | 19497 (19.0 GB) |
| Governed budget — fallback | 627 | 2785 | 11141 (10.9 GB) |
| `T13` (L2 cache ceiling) — cgroup-bounded | 61 | 244 | 975 |
| `T13` — fallback | 31 | 139 | 557 |
| Per-DB share at 4 equal-weight databases — cgroup-bounded | 305 | 1219 | 4874 (4.8 GB) |
| Per-DB share at 4 equal-weight databases — fallback | 157 | 696 | 2785 (2.7 GB) |
| Ingest buffer budget — cgroup-bounded | 12 | 49 | 195 |
| Ingest buffer budget — fallback | 8 (floor binds) | 28 | 111 |

The per-database-share and ingest-buffer-budget rows assume four equal-weight databases on the server,
matching the worked-example convention in ADR 0039 §4 itself — with a different database count or
`MemoryWeight` set, the share scales accordingly (`GET /api/server/memory` reports the real number for
your actual registration, per database, alongside `memoryWeight` and `l2KeyCacheCeilingBytes`).

**Why the floor binds more often on the fallback branch.** A fallback-detected host derives a smaller
`configured` value for the same detected memory, so downstream floors (`RuntimeOverheadReserve`'s
192 MB, the ingest buffer budget's 8 MB) are reached at a larger detected-host size than on the
cgroup-bounded branch. This is expected, not a bug — the smaller fraction is the point.

**The ingest-buffer-budget row above is unaffected at all three host sizes in the table.** P45 removed
the old fixed 256 MB ceiling, but every figure in the row (8–195 MB) was already well under it — the
change only matters once `0.04 × yourDatabaseShare` itself exceeds 256 MB, which needs a considerably
larger governed budget than 32 GB affords at these weights.

---

## Hot tier and ingest admission

(**BL-914, 0.3.0**) The memory broker frees memory when the live heap passes **0.80 × the heap limit (`T4`)** — and now
also when what the GC has committed after a compacting full collection passes **0.90 × `T4`**. (**MqConverge, next train**) The
committed line is never closer to `T4` than the GC's working room at its limit (the room under [the minimum ceiling](sizing.md),
220 MB on 16 cores): at a 1.5 GiB ceiling that is `T4` less the room, not 0.90 × `T4`. Neither is configurable, and
neither refuses a write: both evict (key maps first). See [Sizing — when the GC heap gets tight](sizing.md#what-happens-when-the-gc-heap-gets-tight).

The reclaim ladder from [Sizing](sizing.md#what-happens-when-the-hot-tier-fills), key by key. The
server prints the ladder **as it is actually in force** in one startup line — read that rather than
your own configuration, because every non-boolean here self-clamps.

| Setting | Default | Config key | Notes |
|---|---|---|---|
| ~~Hot admission seam~~ | — | ~~`Aouda:Memory:HotAdmissionEnabled`~~ | **Removed**: a flush always asks the hot ceiling before it creates a hot segment. The key only restored the flush before P53; a configuration that still sets it gets a start-up warning that nothing reads it. |
| ~~Rung 0 — drain acceleration~~ | — | ~~`Aouda:Memory:HotDrainAccelerationEnabled`~~ | **Removed (WorkloadCore S17, 0.3.0)** with rung 0: the hot tier is drained by the memory broker's hot-segment demotion under pressure and the demotion sweep at its plain interval. It ran the sweep up to 4× as often, to a lower target, above `T42`. |
| ~~`T42` — rung 0 water mark~~ | — | ~~`Aouda:Memory:HotDrainAccelerationWaterMark`~~ | **Removed (WorkloadCore S17, 0.3.0)** with rung 0. It was `0.60`. |
| `T43` — hot debt's soft line | `0.80` | `Aouda:Memory:HotPacingWaterMark` | (**WorkloadCore S16, 0.3.0**) The fraction of the hot ceiling above which hot bytes count as debt for the ingest stall curve (its hard line is the ceiling). `0` means the default. **Clamped to `[0.10, 1.0]` by the engine** (**WorkloadCore S17, 0.3.0**; it was `[T42, 1.0]`). |
| `T44` — stall horizon | `60 s` | `Aouda:Memory:IngestStallHorizon` | (**WorkloadCore S16, 0.3.0**) The ingest stall curve's horizon: a paced writer is never held below *(hard line − soft line) / T44*. Was `Aouda:Memory:HotControlHorizon`. Unset means the default. |
| `T45` — rate EWMA half-life | `30 s` | `Aouda:Memory:HotRateEwmaHalfLife` | Half-life of the arrival- and drain-rate averages. A time constant, not a share — every database samples on the same tick and must decay on the same half-life, or two databases' rates are not comparable. |
| `T41` — process hot ceiling | `true` | `Aouda:Memory:ProcessHotCeilingEnabled` | Bounds the **sum** of every database's hot tier, not only each one. Inert wherever the per-database ceilings already sum correctly; binds only where the 32 MB per-database floor has broken the sum. `false` bounds each database by its own ceiling alone. |
| ~~Hot-first flush~~ | — | ~~`Aouda:Memory:FlushAlwaysHotFirst`~~ | **Removed**: a flush always builds the one representation the ceiling admits (ADR 0050 `D-9`). The key only switched in the old hot-first flush, which the engine keeps for its own measurement and no operator setting reaches; a configuration that still sets it gets a start-up warning that nothing reads it. |
| Graph bulk-load temperature | `ColdDirect` | `Aouda:BulkLoad:Temperature` | An edge-table bulk load writes cold only. `HotAndCold` also keeps a hot copy of each segment it writes, as far as the hot ceiling admits it, for an edge table that is read right after its load; the copies take hot-tier memory from the moment each segment is written, not from the commit (**MemExact, next train**). Ordinary **tabular** bulk loads were always cold-only and are unaffected — (**Freeze-1, next train**) a table with a vector column among them: it loads as any tabular table (the setting applied to its vector segments, which are gone). |

⚠️ **`T41` itself, and each database's share of it, are not configurable — only the switch is.** Both
are computed by the server's budget manager from the governed budget; an operator setting them by
hand could contradict the arithmetic the ceiling exists to enforce.

(**WorkloadCore S16, 0.3.0**) **`Aouda:Memory:HotPacingEnabled` is gone**, with the hot-only pacer it switched: the ingest
stall curve (sizing guide, *Debt slows the writer*) paces on hot bytes and on three other debts, is
always on, and is inert below every soft line — nothing is computed there, so a healthy server is never
slowed by it (300 000 rows on a healthy server: **0 waits**).

🔎 **Two keys are absent on purpose**, not missing: `ProcessHotCeilingAggregateBytes` and
`ProcessHotCeilingShareBytes`, for the reason in the first warning above.

⚠️ **An unknown key under `Aouda:Memory` is logged at boot** (**WorkloadCore S17, 0.3.0**). The configuration binder
ignores a key nothing reads, so a deployment still carrying a removed key — `HotDrainAccelerationEnabled`,
`HotDrainAccelerationWaterMark`, `ResourceMode`, `HotPacingEnabled`, `HotControlHorizon`, `PerClassAdmissionEnabled`,
`ElasticShares` — or a misspelt one would believe it governed something. The server now logs one warning per such key,
naming its full path (`Aouda:Memory:HotDrainAccelerationEnabled is not a known setting and is ignored: nothing reads it. …`).
The server starts as before; remove the key.

### A table's residency (**MemExact, next train**) {#residency}

What a table's tiers do when its policy declares no `residency.<tier>` — the default for every table. A declaration is per table, in
its policy (`PUT …/tables/{name}/policy`, or a create's `policy`), not server configuration; see
[Residency per tier](../reference/http-api.md#residency-per-tier) for what each member does.

| Declaration | Default | Notes |
|---|---|---|
| `pin` (every tier, and `table`) | none | Nothing is reserved: the tier's bytes take no room ahead of other work, and the broker may release all of them. |
| `floor` | none | No tier is kept back from the broker's first pass. |
| `priority` | `0` | Inside a release cost class, equal priorities are released oldest first. |
| `hot.ceiling` | none: an `Auto` table's demotion target is the per-table hot budget `T18` ([Memory](#memory-maxtotalrambytes-and-what-it-splits-into), above); a `HotOnly` table's own write budget is the database's hot ceiling `T10` | With no ceiling the tier account has no limit of its own; the database's hot ceiling still admits each flush. |
| `keyMap.ceiling`, `keyCache.ceiling` | none | No limit of the tier's own; a key cache is still bounded by the database's `T13` aggregate. |
| `writeBuffer.ceiling` | none | The table's flush starts at its seal thresholds and `memoryIntent`, as before. |

---

## Durability (**Lead S26, 0.6.0**)

What a write survives is one level per database, optionally narrowed per table. See
[Write Path Durability — durability levels](write-durability.md#durability-levels-lead-s26-060).

| Value | Default | Allowed | Key |
|---|---|---|---|
| Database durability | **`strict`** — WAL frames written through (fsync) before a write is visible; survives a power loss. Server and embedded alike | `strict`, `os`, `unlogged`, `memory` | `POST /api/databases` `durability`; `databases.<db>.durability` in `aouda.json` (**BL-1463, 0.16.0**); embedded `AoudaEmbeddedOptions.Durability` / `Aouda:Durability`; `aouda databases create --durability` |
| Bulk-load durability (**Lead S26c, 0.6.0**) | **inherits** the database's level for a load: `strict` (an `unlogged` table included); `os` in a database at `os`, unless every table of the job names `strict` | `strict`, `os` — `os` not for a multi-table job or an edge table (such a job in an `os` database names `strict`; **Freeze-1, next train**: a table with a vector column is no longer refused) | `:begin` `options.durability`; `BulkLoadOptions.Durability`; `@aouda/client` `durability`; CLI `--durability` |
| Table durability | **inherits** the database's level | `strict` (in a database with a WAL: `strict` or `os`), `unlogged`, `memory`; `os` is a database level only | Declarative schema `"durability": { "level": … }`; engine `TableDurabilityOptions.Level` |

The database's level is read at every open; one with a WAL (`strict`, `os`) reopened at `unlogged` or `memory` flushes everything and **retires its WAL** at that open — refused (`WAL_RETIREMENT_REFUSED`) when it cannot finish ([Changing a level](write-durability.md#changing-a-level)). A table's
change to or from `memory` after creation is refused. These replace `enableWal` / `EnableWal` (default `true`), `dataDurability`
(`DiskBacked`) and `durability.walEnabled`, which are now refused by name. (**Lead S26c, 0.6.0**) An open that does not
follow a clean close empties an `unlogged` table that was being changed ([`unlogged` after a crash](write-durability.md#unlogged-after-a-crash-lead-s26c-060)).

---

## WAL size ladder

Per WAL root, derived — none of these is a configuration key. See [Sizing — the WAL's cap](sizing.md#the-wals-cap-follows-the-disk-and-the-workload-bl-787-030)
and [Storage](storage.md) (walk-through D).

| Value | Formula | Notes |
|---|---|---|
| `MaxWalBytes` (`T23`) at open | `clamp(free / 10, min(256 MB, free / 4), 4 GiB)`, `free` the free bytes of the volume the database's directory is on, a mount below `/` included (on Linux it read `/`'s) (256 MB when it cannot be read) | The opening cap. |
| `MaxWalBytes` (`T23`) after a reclaim | `max(clamp(A / 10, min(256 MB, A / 4), 4 GiB), min(2 × W, A / 2))`, `A` = free bytes + the WAL's own, `W` = the largest log size seen when retention reclaimed | (**BL-787, 0.3.0**) Recomputed at most once a minute, applied when it moves more than 5 %, and logged (`[WAL] MaxWalBytes … -> …`). Before, the open's value held for the life of the process. |
| `T24` — segment size | `clamp(T23 / 16, 8 MB, 64 MB)` | Fixed at open. |
| `T25` — force checkpoint | `0.70 × T23` | Also the WAL debt's soft line for the ingest stall curve. Moves with `T23`. |
| `T26` — run retention now | `0.85 × T23` | Moves with `T23`. |
| `T27` — refuse source writes | `0.95 × T23` | `503 WAL_CAPACITY_EXCEEDED` + `Retry-After` from the measured reclaim rate — (**BL-956, 0.4.0**) at most 30 s, 10 s before any reclaim is measured. Moves with `T23`. A **source** write, a bulk-load commit and a DDL frame are refused here; a materialized result's maintenance (its derived writes) is admitted up to `T23`, and at `T23` everything is refused but (**Freeze-1, next train**) the frames an open needs: its epoch and the close of a transaction or a bulk-load job the log left open are admitted at any size, so a database whose log is full opens and reclaims it. A rebuild's build writes are not admitted: a rebuild still waits. (**MqConverge, next train**) A queued apply refused at `T23` before it has written anything waits, without its query's lock, until the log is under `T26`, then applies; its query is not marked stale. |
| `T28` — `MaxSlotWalKeepBytes` | `clamp(T23 / 2, 128 MB, 2 GiB)` | Fixed at open: a slot lagging further behind the head is invalidated. |

(**BL-787, 0.3.0**) Each crossing of `T25`, `T26` and `T27`, in either direction, and the end of a refuse episode (its
length and how many writes it refused) is one line in the server log, prefixed `[WAL]`.

---

## Bulk load

| Setting | Default | Config key | Notes |
|---|---|---|---|
| Segment seal size | 64 MB | `Aouda:BulkLoad:TargetSegmentBytes` | Fixed — matches every other segment the engine writes. Not derived from host size. |
| Concurrent segment-write I/O budget | `1` | `Aouda:BulkLoad:FlushConcurrency` | A **fixed constant**, not core-scaled. Measured: a higher value buys commit latency the phase does not need, at the expense of concurrent-query p95 during the load. |
| Job-shape warning — segment count | `64` | `Aouda:BulkLoad:JobShapeWarnSegmentThreshold` | Advisory only, never blocks a commit. See [Bulk Load — Reading `:commit completed`](bulk-load.md#reading-commit-completed-and-the-job-shape-warning). |
| Job-shape warning — median rows/segment | `1000` | `Aouda:BulkLoad:JobShapeWarnMedianRowsPerSegmentThreshold` | Same. |
| Post-load Materialized Query | `Auto` | `BulkLoadOptions.PostLoadMqBehavior` | (**WorkloadCore S10, 0.3.0**) Every load but a `Skip` one records a pending job, and the table's pass brings its queries current: `Auto` starts it at the commit (multi-table and transform loads included) — while the table is loading, after the quiet period like `Deferred` (**LoadSpeed M.3, 0.4.0**: coalesced while loading) — `Deferred`, until the 0.4.0, after the quiet period (2 s quiet, at most 60 s); (**LoadSpeed K31, 0.4.0**) `Deferred` is refused `400` — use `Auto`. A load does no materialized-query work while it streams. Before S10, `Auto` accumulated affected MQs of all four types during the load and published after the commit, or, for a table whose every query is an aggregate or latest / first per key, the table's pass wrote them from a fold the load built (**WorkloadCore S09**); in 0.2.0 they were written in the load's own commit, before it returned (**ColumnarCore S12**). Wait on `mqRebuildStatus` / `MqRebuildCompleted`, or read with the commit's `token`; do not also `:refresh`. Set `Skip` to defer in a multi-step pipeline. |
| `:commit`'s wait for the load's queries | `0` ms (**LoadSpeed M.2, 0.4.0**; `30000` in 0.3.0) | `mqWaitMs` on `:commit` (`BulkLoadOptions.MqWait` in `Aouda.Client`) | (**WorkloadCore S09, 0.3.0**) How long `:commit` waits, after the load is durable and its locks are released, for the load's materialized queries to be current; `0` does not wait, at most `600000`. Holds no lock and refuses nothing; the response's `mqStatus` says whether they were current. |
| ~~Ingest-fed MQ reservation floor~~ | — | ~~`Aouda:BulkLoad:MqIngestReservationFloorBytes`~~ | **Removed (WorkloadCore S10, 0.3.0)** with the ingest-fed feed: a load's queries are brought current by the table's pass, which reserves its own waves. It was the opening `Transient` reservation per destination table (1 MB). |
| ~~Ingest-fed MQ reservation ceiling~~ | — | ~~`Aouda:BulkLoad:MqIngestReservationCeilingBytes`~~ | **Removed (WorkloadCore S10, 0.3.0)** with the ingest-fed feed. It capped the feed's live accumulator bytes (`0` = no dedicated cap). |
| ~~Ingest-fed MQ accumulator budget~~ | — | ~~`Aouda:Memory:MqIngestAccumulatorBytes`~~ | **Removed (WorkloadCore S10, 0.3.0)** with the ingest-fed feed; it was meaningful only to the feed's accumulators. |

---

## Materialized-query maintenance

| Setting | Default | Config key | Notes |
|---|---|---|---|
| ~~In-commit maintenance of an insert~~ | — | — | **Removed (WorkloadCore S09, 0.3.0)**: every commit hands its batch to its queries' maintainers and they apply it in the background; read with the write's consistency token to wait for them. In 0.2.0 (**ColumnarMerge S11**) an insert wrote its table's aggregate and latest / first-per-key queries before it returned. |
| Maintenance backlog bound | 64 MiB per update lane | — (`SubscriptionManagerOptions.MaintenanceBacklogMaxBytes`, engine wiring) | (**WorkloadCore S09, 0.3.0**) A lagging query's batches wait in a backlog charged on the memory budget, never dropped below this bound; past it the query is marked stale (`Maintenance backlog past its bound …`) and rebuilt. Replaces the 250 ms wait and drop at a full queue (BL-427). |
| Freshness window | `0` ms | `maxCoalesceMs` on the query (`aouda.schema.json`) | 0–60000. How long an `Async` query's batches may wait to be applied together (**ColumnarMerge S10, 0.2.0**). See [Materialized queries](materialized.md#27-core-concepts-and-mental-model). |
| Resident result rows | 262,144 keys per query | — | An aggregate's or latest / first-per-key query's rows kept in RAM between commits, charged to the memory governor, least recently touched evicted (**ColumnarMerge S10, 0.2.0**). |
| Result checkpoint | every 15 s, and at clean shutdown | — | What a restart restores a current result from (**ColumnarMerge S08, 0.2.0**). |
| Rebuild workers | 4 MB a worker at most (less under a small budget: a sixteenth of the governed budget) | — | (**MqConverge, next train**) Every rebuild is a batch build: its workers hold a fixed share each, and what does not fit goes to partition files in the database's spill directory (**MemExact, next train**: `Aouda:Spill:Directories`, default `tmp/spill`, as a query's spill; before, `tmp/batchfold/`). See [Materialized queries](materialized.md#211b-what-a-rebuild-costs-and-what-bounds-it). |
| ~~Rebuild grant, partitions, spill ceiling~~ | — | ~~`Aouda:MaterializedQueries:Rebuild:ReservationFloorBytes`~~, ~~`…:MaxPartitions`~~, ~~`…:MaxOutstandingSpillBytes`~~ | **Removed (MqConverge, next train)** with the in-memory build they sized; a configuration that still sets them starts and logs `Aouda:MaterializedQueries:Rebuild` as an unknown key. (`ReservationCeilingBytes`, `SpillEnabled` and `PartitioningEnabled` went in **WorkloadCore S12, 0.3.0**.) |
| Create wait window | 20 s | `Aouda:MaterializedQueries:CreateAwaitTimeout` | (**MqConverge, next train**) How long `POST …/materialized-queries` waits for the new query's first build before it answers `202` `building` instead of `204`; the build goes on on the server either way, and the request never cuts it. Keep it below your clients' request timeouts (the C# client's is 30 s): a client that gives up first does not learn the query was created. `0` or less answers `202` as soon as the query is registered. The route's own request timeout is this plus 30 s. |
| Refresh wait window | 120 s | `Aouda:MaterializedQueries:RefreshAwaitTimeout` | How long a `:refresh` with `"await": true` (the single and the pooled form) waits before it answers `202` `scheduled` instead of `200` `complete`; the rebuild goes on either way. (**MqConverge, next train**) A request's `waitMs` shortens it for that call (the server waits the shorter of the two), and both clients send theirs (default 120 s) and give the call a deadline of that plus 30 s, so the answer — with its `token` and `refreshId` — arrives before they give up. The route's own request timeout is this plus 30 s. |
| Rebuild loop (health) | 3 whole rebuilds of one query in 30 min | — (constants: `MqRebuildLoop.Threshold` / `Window`) | (**MqConverge, next train**) While a query has started this many whole rebuilds within the window on the engine's own account — every cause but the three a client asks for (`create`, `refresh`, `skipLoad`: a migration's create, its `Skip` load's `:refresh` and a check's `:refresh` are not a loop, **MqConverge, next train**), and not a rebuild that resumed from its resume point and skipped what an earlier attempt had read — `GET /health/detailed`'s `materializedQueries` is `degraded`, naming it, and a `RebuildLoop` line is written at `Warning`. Not configurable. See [Materialized queries](materialized.md#rebuild-loop). |
| Materialized-query event lines | at most one per query and kind every 10 s | — (constant: `MqEventLog.RateLimitInterval`) | (**MqConverge, next train**) The `Aouda.MaterializedQueries` lines (below, [Logging defaults](#logging-defaults)); a line after held-back ones says how many it held back. A repair's end goes with its start: written whenever its `RepairStarted` was, held back with it. Not configurable. |
| Deferred-pass quiet window | 2 s with no load in flight or committed; 60 s bound | — (constants: `DeferredPassCoordinator.QuietPeriod` / `MaxLag`, `src/Aouda.Engine.Api/Internal/DeferredPassCoordinator.cs`) | (**ColumnarMerge S01, 0.2.0** — a load still streaming no longer counts as quiet.) (**LoadSpeed M.3, 0.4.0**) Also when an `Auto` load into a busy table is caught up: a table is busy while a load is in flight on it, an earlier load's job on it is pending, or a load into it committed within the 2 s; its queries are caught up in one pass once it has been quiet for 2 s, or when the oldest waiting job has waited 60 s (logged as caught up at the bound). Not configurable. |
| Deferred-pass workers | the CPU budget | `Aouda:Cpu:ConfiguredCores` (or the probed quota) | Read when the work starts (**ColumnarCore S15, 0.2.0**); was the machine's core count capped at 16 / 8. An insert no longer writes queries side by side: in-commit maintenance is deleted (**WorkloadCore S09, 0.3.0**). See [Sizing CPU](sizing.md#sizing-cpu). |

---

## Horizons: windows, retention and expiry {#horizons}

A windowed materialized query's result and a table with retention each have a **horizon**: rows older than it are not returned,
and leave by whole segments. Its physical rules are constants of the engine, not settings — there is no knob for any row below.
See [Materialized queries — windows](materialized.md#windows) and [Retention](retention.md).

| Setting | Default | Config key | Notes |
|---|---|---|---|
| Time-slice width | the largest of hour, day, week or month that is at most `keep / 4`, never smaller than the bucket (the bucket itself when none fits) — a day for `7d`, a week for `35d` | — (not configurable) | (**Horizon, 0.5.0**) Every segment of a table with a horizon lies in one slice of its time column, and the coalescers merge only within one slice; a slice that falls behind the horizon is dropped whole. A table with retention uses the minute as its bucket, so a `keep` under four hours slices by the minute. At most about one slice is stored beyond `keep`. |
| Horizon advance cadence | one slice / 8, at least 1 minute (a month counts 30 days) — every 3 h for a `7d` window, 21 h for `35d` | — (not configurable) | (**Horizon, 0.5.0**) The `horizon-advance` housekeeping job raises each horizon to the clock's value, persists it, then publishes it, and runs expiry for the table in the same round. Readers use only the persisted horizon, so up to one tick beyond `keep` is still stored (a windowed result) or still returned (a table with retention). |
| Windowed result's horizon | `server clock − keep`, rounded down to the query's bucket (a `topNPerGroup`: to its `keep`'s unit) | `window.keep` on the query | (**Horizon, 0.5.0**) Never moves back. A query over a windowed result takes the higher of its own and its upstream's, raised to its own bucket. |
| Retention horizon | `server clock − keep`, on the minute | `policy.retention.keep` on the table | (**Horizon, 0.5.0**) Persisted with the declaration, raised by the same job, never lowered — a longer `keep` leaves it where it is. A `DELETE` before a time on the table can raise it early. |
| Expiry's forced flush | a quarter of the table's buffered committed rows below its horizon | — (not configurable) | (**Horizon, 0.5.0**) At that point expiry asks for the table's flush, which writes none of those rows (a partitioned table's flush does not yet leave them out, BL-1069). |
| Cold rewrite of a partly deleted segment | at least 25 % of its rows deleted, whatever its size | — (not configurable) | (**Horizon, 0.5.0**) Rewritten alone within one cold-coalescer tick, when the segment's metadata is resident (one not loaded is judged when it is next loaded); before, only segments under 65,536 rows were ever merged. On a table with a horizon only a segment wholly inside the window (one slice, at or after the horizon) is rewritten; one reaching below it is expiry's to drop. Rows below a retention horizon do not count as deleted here (BL-1059). A segment with no live row is retired whole, with no rewrite. |

---

## Array limits (**BL-035, 0.9.0**)

[Array columns](array-columns.md) have two limits, on every surface, with **no configuration key**: **65,536 elements** and
**1,048,576 bytes (1 MiB) of elements** a value. See [the table of what that means per type](array-columns.md#limits).

## Query limits {#query-limits}

Four keys under `Aouda:Query:` bound a query on the [query spec](../reference/http-api.md#post-apidatabasesdbquery).
The start checks the last three: a value it refuses stops the server and names the key.

| Setting | Default | Config key | Valid | What it does |
|---|---|---|---|---|
| Result row ceiling | `1 000 000` | `Aouda:Query:MaxResultRows` | not checked | The most rows one read may reach: a spec's `offset + limit` may not pass it. A spec that does is refused `400 QUERY_LIMIT_OUT_OF_RANGE` at `/offset` (at `/limit` when there is no offset), before it runs, and the message tells the client to page with `after`. `0` holds a spec to the default `1 000 000`. (**MemExact, next train**) The whole-result read of a [materialized query](materialized.md) it also bounded (`POST …/materialized-queries/{name}/query`) is retired: a result is read through `/query`, a page at a time. The SDKs' own bound on a result they hold whole is in bytes, not rows: `Aouda.Client`'s `MaxResultBytes` and `@aouda/client`'s `maxResultBytes`, 64 MiB. **A value below `1 000` refuses every `/query` that leaves out `limit`**: the default `limit` is `1000`, and `0 + 1000` passes the ceiling (`QUERY_LIMIT_OUT_OF_RANGE` at `/limit`). A frame export of a whole table, `POST …/tables/{name}/export`, is not held to it |
| Batch byte bound | `4 MiB` (`4194304`) | `Aouda:Query:MaxBatchBytes` | at least `65536` (64 KiB) | The upper bound of the variable-width bytes (strings) one batch of a query's stage may hold. The plan lowers it, to 64 KiB and then the degree of parallelism, until a query's batches in flight are at most a quarter of what the request may hold; a row wider than the bound is a batch of one. A smaller value trades speed for a smaller footprint. See [Sizing — a query's memory](sizing.md#query-memory) |
| Spill ceiling | `16 GiB` (`17179869184`) | `Aouda:Query:MaxSpillBytes` | `0` or more | The most **one query** may hold in its spill files — its joins' and (**MemExact, next train**) its group's or distinct's together, counted by the disk they reserve, 2 MiB at a time. Past it the query is refused `400 QUERY_SPILL_LIMIT_EXCEEDED`, naming this key; a retry meets it again. The bound is per query, so disk for concurrent spilling queries is the bound times their number. Below 2 MiB (`0` included) no spill is allowed at all: a join, a group or a distinct that does not fit its grant is refused |
| Spill directories (**MemExact, next train**) | the database's `tmp/spill` | `Aouda:Spill:Directories` | a list of directories | Where a query's spill files are written, a file at a time in turn over the list; each open database keeps a directory of its own under each — made when it first spills there, removed when it closes — and what a crash left is swept when the next instance first spills there (the database's own `tmp/spill` at its open). A directory that is full refuses the query `507 DISK_FULL` with `Retry-After`, naming the directory by its place in the list (never its path); the server goes on. See [Sizing — a query's memory](sizing.md#query-memory) |
| Spill floor (**MemExact, next train**) | the larger of `1 GiB` and 5 % of the volume | `Aouda:Spill:FloorBytes` | `0` or more | What a spill leaves free on a spill directory that shares a database's data volume, for the database's own writes (the WAL, segments, checkpoints): a spill that would go below it is refused `507 DISK_FULL`. A directory on another volume keeps no floor; the data volume reached through a symlink or a bind mount is the data volume (Linux: compared by the filesystem's device after resolving the path), and keeps it |
| Cursor lifetime | `24 hours` (`24:00:00`) | `Aouda:Query:CursorLifetime` | more than `0` | How long a page's `nextCursor` stays valid after the server issued it. An older cursor in `after` is refused `400 QUERY_CURSOR_INVALID` (at `/after`): start again from the first page. A cursor is also invalid after the server restarts without a `keyRoot`, from another server, or for another query, principal or database |

All four are read at start; none changes at runtime. See [Query results — paging](../reference/http-api.md#post-apidatabasesdbquery) for `nextCursor` and `after`, and
[Server configuration](server-configuration.md) for where a key is set.

## Column types {#column-types}

A column's type is spelled by its **name**, and the names are a fixed list, among them `Int16`, `Int32`, `Int64`,
`UInt16`, `UInt32`, `UInt64`, `Byte`, `Bool`, `Float32`, `Double`, `Decimal`, `String`, `Guid`, `Timestamp`, `Date` and the six
[array types](array-columns.md) (`Double[]`, `Float32[]`, `Int32[]`, `Int64[]`, `Byte[]`, `String[]`). The rules below hold on every
path that declares a type (HTTP create and add-column, a schema document, the declaration file, the embedded engine, a materialized
query's computed output, `cast`), except where a row names the path:

| Rule | What the server does |
|---|---|
| `Decimal` is `Decimal(p,s)` | `precision` **1–38**, `scale` **0–min(p, 18)**. `"type": "Decimal"` with `precision` and `scale` beside it in a declaration, or `"Decimal(18,6)"` where the type is a name alone. `p` or `s` left out is an error: *A Decimal column declares its precision and scale (Decimal(p,s), 1 ≤ p ≤ 38, 0 ≤ s ≤ min(p, 18)); the undeclared Decimal is retired.* A precision above 38 is *Decimal precision above 38 is not supported (got 40).* |
| A `Decimal(p,s)` with `p` above 18 is never a key | not a primary-key, unique, cluster or partition column: *Column 'x': a Decimal(p,s) column with p > 18 cannot be a primary-key, unique, cluster or partition column; use Decimal(18,s) or a String.* It cannot be an array element, nor the source or target of a type change (add a column and copy) |
| A name is matched without case | `"int32"` is `Int32` on the HTTP create and add-column paths; an array type is spelled exactly (`Double[]`) |
| A name only | a number (`"7"`) or a list (`"Int32, Double"`) is refused as an unknown type; it used to create a `Timestamp` or a `Byte` column |
| `Json` is reserved | refused on every declaration path, in any case: *Type 'Json' is reserved and not yet built (ADR 0077 D-8): store JSON text in a String column; a list of numbers or strings is an array type — Double[], Float32[], Int32[], Int64[], Byte[] or String[].* Use a `String` column for JSON text, or an array type for a list |
| `ZonedTimestamp` is reserved | refused the same way: *Type 'ZonedTimestamp' is reserved and not yet built (ADR 0077 D-9): store the instant in a Timestamp column and the IANA zone in a String column.* A `Timestamp` is an instant; keep the zone in a `String` column beside it |

Where each value of these types goes in an answer is in [HTTP API — value types](../reference/http-api.md#data-types) and
[Timestamp semantics](../reference/timestamp.md). What a wide decimal costs is in [Sizing](sizing.md#wide-decimals).

## Partitioning

| Setting | Default | Config key | Notes |
|---|---|---|---|
| `PartitionOptions.StorageMode` | `Auto` | `partitionStorage` in the table's schema | Starts every partition key in a shared bucket; promotes a key to its own dedicated directory only if it individually crosses the thresholds below. |
| **Legacy-table exception** | implicit `Dedicated` | — | Applies only to a table created **before** the `Auto` default was introduced. Nothing migrates it automatically today — no automated tool exists yet. The supported route is manual: export, drop, re-create under a **different name** with the desired mode, reload. See [Bulk Load — Choosing partition storage mode](bulk-load.md#choosing-partition-storage-mode). |
| `PromotionRowThreshold` | 10,000,000 rows | `PartitionOptions.PromotionRowThreshold` | Auto-promotion trigger, per key. |
| `PromotionByteThreshold` | 1 GB | `PartitionOptions.PromotionByteThreshold` | Auto-promotion trigger, per key. |
| `InitialBucketCount` | `16` if the partition key is time-bounded, `128` otherwise (P45) | `PartitionOptions.InitialBucketCount` / schema `initialBucketCount` | Number of shared buckets `Auto`/`Shared` routing starts with. Fixed for the life of the table. See [Partitioning and Multi-tenancy](partitioning.md#choosing-initialbucketcount-at-scale-p45) for the full rule. |

See [Partitioning and Multi-tenancy](partitioning.md) for the full storage-mode and promotion reference.

---

## Work classes

Every memory reservation carries a work class — `Interactive`, `Streaming`, `Ingest`, `Background`, `Maintenance` — and
that is the order the memory grant queue serves them in: first in, first out within a class, and a running unit's next step
is taken only if nothing of the same or a higher class is waiting — a read's only if nothing of a higher class is, and a
request blocked by its own database's cap holds back only that database (**BL-861, WorkloadCore S18, 0.3.0**; see
[Sizing](sizing.md#memory-is-granted-before-work-starts-and-small-writes-have-a-reserve-workloadcore-s06-030)).

(**WorkloadCore S06, 0.3.0**) **Classes no longer have shares of their own.** The per-class shares of the transient budget
(`Interactive` 0.35, `Streaming` 0.05, `Ingest` 0.25, `Background` 0.25, `Maintenance` 0.10, with different fractions in
the `Abundant` resource mode), borrowing of idle headroom between classes, and `Aouda:Memory:PerClassAdmissionEnabled` are
removed; a class orders the queue and does not cap what it may hold. The resource modes those fractions differed by are
deleted too (**WorkloadCore S17, 0.3.0**).

(**MqConverge, next train**) **`Background` and `Maintenance` never take the apply reserve** (nor, **MqConverge B2, next train**, the maintenance reserve kept for a batch build's workers — two from a 128 MiB ceiling, one from 64 MiB, none below). Their grants and steps are tested against the room less both reserves (the [table above](#memory-maxtotalrambytes-and-what-it-splits-into) gives their formulas), so a queued apply in `Streaming` is served while rebuilds hold everything else. (**MqConverge, next train**) What an apply or a worker holds from a reserve is counted once: it is on the ledger, so only the part of each reserve nobody holds is taken off their room. A materialized query's rebuild or pass that is refused waits on what refused it — the queue, the heap, the write-ahead log or the read path's ceiling — and one that can never fit is not retried (see [Materialized queries](materialized.md)).

## Background page scrubber

The cold-page CRC scrubber (**BL-815, 0.3.0**) is maintenance work: it takes the `Maintenance` class above and yields while queries are waiting. Not configurable. See [Storage](storage.md#213-operations-and-observability) for what it reports.

| Setting | Default | What it means |
|---|---|---|
| First pass | 15 minutes after the database opens | Open and recovery are left alone, and a short-lived process does no scrubbing |
| Pass interval | 24 hours, start to start | Each pass reads every cold page of the tables currently loaded |
| Read rate | at most 64 MiB/s | A 100 GB database is checked in about half an hour |

## Logging defaults

⚠️ **Aouda's default log level is `Warning`.** Nothing below that is emitted unless you ask for it — so on a server with no `appsettings.json` and no `Logging__LogLevel__*` environment variable, `Information` and `Debug` lines simply are not there.

That is worth stating plainly, because **a line the documentation says exists and that you cannot see is far more likely to mean "filtered out" than "it did not happen"**.

| Category | Default level | Why |
|---|---|---|
| Everything, unless listed below | `Warning` | A production server should be quiet. A chatty default costs disk and buries the lines that matter |
| Startup narration (`Aouda.Server.Startup.*`) | `Information` | The memory and CPU budget derivations, the database inventory, and the readiness transition. You cannot diagnose a sizing problem from a log that does not say what was derived |
| The bulk-load commit line | `Information` | `BulkLoad :commit completed …` is how a loader confirms a session landed, and it is documented as such in [Bulk Load](bulk-load.md) |
| The engine's own lines (`Aouda.EngineTrace`) | `Warning` | The storage engine's warnings and errors — a materialized query's failed apply, a compaction or checkpoint failure — each one line at its own level. (**MqConverge, next train**: before it, an engine warning or error that carried values was written at `Information`, as two lines, and the default filtered it out) |
| Materialized-query events (`Aouda.MaterializedQueries`) | `Information` | (**MqConverge, next train**) One line per transition of a query: a hole recorded, a whole rebuild started (with its cause) and published, a rebuild read again from row 0, an apply that waited for memory, a requeued rebuild waiting, a repair started and how it ended (published, gave its grant back, deferred to a load, abandoned; **MqConverge, next train**) — and at `Warning` a rebuild loop and a rebuild given up. Its volume follows holes and rebuilds, not requests, and each query and kind writes at most one line every 10 s (a repair's end goes with its start). Before, they were `Aouda.EngineTrace` lines below its `Warning`: a query rebuilding in a loop said nothing. See [Materialized queries](materialized.md#213-operations-and-observability) |

### The log format

The console writes text. **`Logging__Console__FormatterName=aouda-json`** (or `aouda start --output json`) writes one JSON object per line instead, with a `timestamp`, a `level`, a `category`, the `message` and its named values under `properties`. The name is `aouda-json`; `json` is the .NET framework's formatter, whose lines carry no timestamp. The fields, an example line, and the one line a refused request writes at `Warning` are on [Linux](../deployment/linux.md#logs) and [Docker](../deployment/docker.md#logs).

| Setting | Default | |
|---|---|---|
| `Logging:Console:FormatterName` | the console's text format | `aouda-json` selects Aouda's JSON lines |
| `Logging:Console:FormatterOptions:*` | UTC timestamp, camelCase names, scopes, event ids and exceptions on, one line per entry | The JSON formatter's options |
| A refused request | one `Warning` line per refusal, at most ten a second for each code | The rest of a storm is written at `Information` |

### Turning it up

Standard ASP.NET Core configuration — no Aouda-specific mechanism:

```bash
# Everything at Information
AOUDA__LOGGING__LOGLEVEL__DEFAULT=Information

# Or one category, which is usually what you want - restating the shipped levels beside it (below)
Logging__LogLevel__Default=Warning
Logging__LogLevel__Aouda.Server.Startup=Information
Logging__LogLevel__Aouda.Server.Observability.BulkLoadCommitLog=Information
Logging__LogLevel__Aouda.MaterializedQueries=Information
Logging__LogLevel__Aouda.Engine.Storage=Debug
```

⚠️ **Any `Logging:LogLevel` setting replaces the shipped levels as a whole**, not just its own category: the moment one key is
set, from `appsettings.json`, an environment variable or the command line, the server applies none of the defaults in the table
above, and every category you did not name falls to .NET's own default, `Information` — four ASP.NET lines for every request
among them. Restate `Default` and the three `Information` categories beside the one you turn up, as above (the
benchmarks were found running this way).

```json
{
  "Logging": {
    "LogLevel": {
      "Default": "Warning",
      "Aouda.Server.Startup": "Information"
    }
  }
}
```

⚠️ **Turn one category up, not `Default`.** `Default=Debug` on a busy server produces a volume that is hard to read and expensive to keep, and the line you are looking for is usually in one namespace.

### Changing levels while the server runs

`PATCH /admin/config` (or Studio's server settings) changes the levels at once, without a restart, and they are saved and applied
again at every start (before, `logging.level` was saved and echoed and changed nothing, and a level saved then
is not applied: set it again). The caller needs `manage` on `server`.

```json
{ "logging": { "categories": { "Aouda.Engine.Storage": "Debug" } } }
```

- **`logging.categories`** raises or lowers one category (a logger-name prefix, as in `Logging:LogLevel`) over the levels the server
  started with, which otherwise stand: the shipped levels above, or your configuration's. A category given `null` is removed;
  `"categories": null` removes them all. At most 100; `Default` is not a category (use `logging.level`), and a name holds at most one `*`.
- **`logging.level`** replaces **every** startup level, as any `Logging:LogLevel` replaces the shipped ones: `"Debug"` is Debug for
  every category, the startup narration and `Microsoft.AspNetCore` included, until you tune it with `categories` (for example
  `{"Microsoft.AspNetCore": "Warning"}`). `"level": null` removes it and the startup levels apply again.
- `GET /admin/config` answers the levels in force: `logging.level` (the level of a category no rule names), `levelSource` (`runtime`
  or `startup`), `categories`, and `effectiveLevels`, every rule in force. See [the HTTP API](../reference/http-api.md#patch-adminconfig).

### Where the lines go

Aouda logs to the console, structured as JSON. Under systemd that is `journalctl -u aouda`; under Docker it is `docker logs`; under the Windows SCM it is the service's stdout. There is no file sink by default and no log rotation to configure, because there is no file.

## Data-plane subscriptions and the identity quota

| Value | Default | Key |
|---|---|---|
| Live subscriptions on one WebSocket connection | `32` | `Aouda:WebSocket:MaxSubscriptionsPerConnection` |
| Live subscriptions for one identity, across every connection | `128` | `Aouda:WebSocket:MaxSubscriptionsPerIdentity` |
| Live connections (WebSocket and long-poll) for one identity (**BL-1383, 0.11.0**) | `16` | `Aouda:WebSocket:MaxConnectionsPerIdentity` |
| Bytes one connection holds for a client that has not taken them — a WebSocket's pending sends; long-poll's queued changes, acks and errors (**MemExact, next train**; a snapshot's pages apart) — before it ends with `SLOW_CONSUMER` (on long-poll, a message past it first waits up to `LongPollWaitTimeout` for a poll) | `1048576` (1 MiB) | `Aouda:WebSocket:SlowConsumerMaxBufferedBytes` |
| Subscribe attempts: bucket size per identity (**BL-1383, 0.11.0**) | `512` | `Aouda:WebSocket:SubscribeRate:Burst` |
| Subscribe attempts: refill per second (**BL-1383, 0.11.0**) | `32` | `Aouda:WebSocket:SubscribeRate:RefillPerSecond` |
| Data-plane permits per identity per window | `60` | `Aouda:IdentityQuota:PermitLimit` |
| The window | `60` s | `Aouda:IdentityQuota:WindowSeconds` |
| Changes held back for one [embargoed](../auth/authorization.md#embargo) subscription before it ends with `SUBSCRIPTION_EMBARGO_RESET` (**BL-418, 0.9.0**) | `100000` | `Aouda:Streaming:EmbargoHoldMaxEvents` |

The identity quota and the subscription caps are **per identity**, not per device: a user signed in on a browser tab, a desktop agent and a phone shares one
quota and one subscription budget. Size them from the per-device sum. One permit is one named-query execute, one batch
envelope or one named-mutation execute; a subscribe attempt spends **no** permit (**BL-1383, 0.11.0**; before it, a subscribe spent one,
and a reconnect replay of 60 subscriptions exhausted the window). A heartbeat every 30 s is 2 permits a minute per device, so
three devices heartbeating spend 6 of the default 60 (each **key** of a principal has a window of its own; `anonymous` one per remote address) — leave room for page loads (batch them) and typing indicators, and
measure before raising.

A subscribe is bounded by its own **token bucket per identity** (**BL-1383, 0.11.0**): every attempt costs one token, one the server then refuses for another reason included; an attempt the bucket itself refuses costs nothing and is told when to retry,
on both listeners and on long-poll `/send`, and `Aouda:IdentityQuota:Enabled=false` does not switch it off.
Over the bound the server answers `SUBSCRIBE_RATE_EXCEEDED` with `retry_after_ms` (a `Retry-After` header on a long-poll
`/send`). The connection limit counts WebSocket and long-poll sessions together and refuses inside the handshake with
`IDENTITY_CONNECTION_LIMIT_EXCEEDED`. For these socket limits the identity is the principal, whatever credential it presents (`anonymous` opens no socket). The request quota counts
`anonymous` per visitor's remote address, so anonymous visitors of one app do not share it. **Behind a reverse proxy** the visitor's address
is known only if `Aouda:ForwardedHeaders` is configured: without it every anonymous visitor shares the proxy's address, so
one window. Configure it before relying on per-visitor limits.
The server refuses to start on a cap below 1, a burst below 1 or a negative refill. `auth_ok.limits` reports `0` for a limit
that does not apply. The numbers `16`, `512` and `32` are the current defaults and are provisional. See [Direct client access](direct-client-access.md) (**NativeClients, 0.4.0** — the keys were
in no guide before).

## Runtime: GC and thread pool

Set in the server's `runtimeconfig.json`; nothing needs setting. .NET's own `DOTNET_*` variables override them (their numbers
are hexadecimal). See [Sizing — garbage collection and the thread pool](sizing.md#garbage-collection-and-the-thread-pool-columnarcore-s14-020-loadscan-050).

| Setting | Default | Override | Why |
|---|---|---|---|
| Server GC | on | `DOTNET_gcServer=0` | one heap per core; the write and read paths allocate in parallel |
| Heap hard limit | 85 % of the memory the process may use | — (the memory budget lowers it further) | a second ceiling under the governed budget. (**MqConverge, next train**) It is never lowered so far that it leaves less than the GC's working room above what the runtime counts (what the GC has committed, and 1/64 of it for the runtime's bookkeeping): three regions for each GC heap, plus 16 MiB, at least 32 MiB (209.5 MiB on a 16-core Server GC, 40.2 MiB on 2 cores; the startup line states it). A .NET 10 Server GC at its hard limit can crash the process |
| DATAS (dynamic adaptation) | on | `DOTNET_GCDynamicAdaptationMode=0` | the heap count and gen-0 budget follow the load, not the core count; off is cheaper on a bulk load but keeps one heap per visible core |
| Thread-pool spin limit | **10** (.NET's default 70) (**LoadScan, 0.5.0**) | `DOTNET_ThreadPool_UnfairSemaphoreSpinLimit=46` (hexadecimal) | idle workers spin less before they sleep: 6–11 % less CPU per row on a steady bulk load, 15–20 % on a fresh server's first million; reads within ±10 % |

The startup line `Runtime GC configuration: serverGC=…, dynamicAdaptation(DATAS)=…` reports what is in force.

## Configured API keys: refused (**BL-1464, 0.16.0**) {#configured-api-keys}

The settings that declared keys and the first admin (**BL-1377, 0.10.0**; **BL-1378, 0.11.0**) are **removed**. Keys and operators
are principals of the declaration file (`aouda.json`, named by `Aouda:Declaration`; no default path) with their `credentials`:
[Declared access](declared-access.md), [Keys that survive a wipe](keys-that-survive-a-wipe.md). Every setting below that is set, from
any configuration source, is a `SETTING_REMOVED` finding: the start is refused before any database opens (exit status `78`), and
the message names the replacement and never the value. An **empty** value (a compose `${VAR:-}` pass-through of a variable that is
not set) counts as not set and is not refused.

| Removed | Replacement |
|---|---|
| The keys-file setting (the identities file) and every setting under `Aouda:Auth:Keys` | Declare each key's principal in the declaration file: `databases.<auth>.principals` or `server.principals`, with its `credentials` (a `derivedKey` from the file's `keyRoot`, or a stored key `{ "id", "sha256" }` under `keys`) |
| `Aouda:Auth:Bootstrap:ServerKey` and every setting under `Aouda:Auth:Bootstrap` | Declare the operator: a `server.principals` entry holding the role `admin`, with a `derivedKey` (from the file's `keyRoot`) or a stored key `{ "id", "sha256" }` |
| The first-admin email and password settings | Declare the first admin: a `server.principals` entry named by the email, holding the role `admin`, with a password seed `{ "file": "<path>" }`, `{ "env": "<NAME>" }` or `{ "hash": ... }`. The seed is applied only when the principal is created, with a forced password change at the first sign-in, never again |
| The systemd credentials `aouda-server-key` and `aouda-admin-password` (present in `$CREDENTIALS_DIRECTORY`) | Remove the unit's `LoadCredential=` line and declare as above |

A first admin by password seed, and a key-only operator whose key root comes from a secret:

```json
{ "version": 1, "server": { "principals": { "you@example.com": { "roles": ["admin"],
    "credentials": { "password": { "env": "AOUDA_ADMIN_PASSWORD" } } } } } }
```

```json
{ "version": 1, "keyRoot": { "env": "AOUDA_KEY_ROOT" },
  "server": { "principals": { "ops": { "roles": ["admin"], "credentials": { "derivedKey": { "version": 1 } } } } } }
```

Not settings, and unchanged: (**BL-1427, 0.14.0**) a reload is limited to one per 5 s and a dry run to one per 1 s, with a 120 s
deadline; `aouda.auth.rejected_keys_total` on `GET /api/admin/metrics` counts refused keys by transport and reason (it was
`rejectedApiKeysByTransport` and `rejectedApiKeysByReason` on `GET /api/server/metrics`, gone; **BL-1428, BL-1430, 0.12.0**;
[counting refused keys](keys-that-survive-a-wipe.md#counting-refused-keys)).

## First admin (**BL-1423, 0.12.0**)

| Setting | Default | What it means |
|---|---|---|
| `Aouda:Auth:DevAdmin:Enabled` (`AOUDA_DEV_ADMIN`, `aouda start --dev-admin`) | `false` | Development and tests only: a random throwaway admin and its key at every start, printed once on stdout (`AOUDA-DEV-ADMIN email=... password=... key=...`). Refused in Production, and next to a declared server operator's credentials (`SERVER_KEY_DEV_ADMIN_CONFLICT`, **BL-1464, 0.16.0**) |
| `Aouda:Auth:DevAdmin:Email` | `admin@aouda.local` | The throwaway admin's email |

Full rules and the exact refusals: [Development admin](development-admin.md).

## Formulas (limits, no settings) (**ADR 0072, 0.14.0**) {#formula-limits}

[Formulas](formulas.md) (an `Expression` column's values) add **no configuration key**. The numbers you may meet are limits:

| Limit | Value |
|-------|-------|
| Formula cells per database | 100 000 (`FORMULA_LIMIT_EXCEEDED`) |
| A chain of formulas, each reading the next | 16 (`FORMULA_DEPTH_EXCEEDED`) |
| `waitMs` on a token read of a table with an Expression column | default 250 ms, cap 30 000 ms; the SDKs use the default and do not retry `409 TOKEN_UNSATISFIED` |
| Live scenarios | 16 a database, across all its live scenario tables, a name in two live tables counting twice (`SCENARIO_LIVE_LIMIT`, 409) — a named constant, **not a setting**. Each is recomputed whole whenever a commit reaches its cells: about 35 ms a scenario at a 1 000-cell closure, 100–155 ms at 5 000 (a measurement, [not a promise](formulas.md#the-cap-and-the-cost)) |

## Schema evolution {#schema-evolution}

Who may change a table's shape is **the table's setting**, not a server mode: `declarative` (the default), `inferred` or `open`. The full rules are in
[Schema](schema.md#schema-evolution).

| Setting | Default | Allowed | What it decides |
|---|---|---|---|
| Table `schemaEvolution` | the database's | `declarative`, `inferred`, `open` | `declarative`: only `schema apply` changes the table; explicit DDL and a write naming an unknown column answer `409 SCHEMA_EVOLUTION_FORBIDDEN`. `inferred`: DDL allowed, and a write adds the columns it names (nullable). `open`: as `inferred`, and a write widens a column along the lossless promotions. Set at create (`POST …/tables`), changed by `PUT …/tables/{name}/options` with the setting alone (`manage`), adopted by `schema apply` from the file's table |
| Database `schemaEvolution` | `declarative` | `declarative`, `inferred`, `open` | The setting a table created without one takes, written into the table at create (never looked up later). `POST /api/databases`, `databases.<name>.schemaEvolution` in the declaration, or an embedded host's database options |
| `Aouda:Schema:InferenceMode` (`AOUDA_SCHEMA_INFERENCE_MODE`) | `Off` | `Off`, `Inferred`, `Open` | What an insert into a missing table does: `Off` answers `404 TABLE_NOT_FOUND`; `Inferred` and `Open` create the table from the insert with that setting. `On` and `Extend` are refused at start, naming these values |
| A write's `shape` | none | `{ "<column>": "<type>" }` | The types of the columns a write adds (`"Timestamp"`, `"Decimal(18,4)"`); a column it names without an entry is typed by its values. An entry for a column the table has is a `400` type mismatch |
| C# `AutoReconcileSchema`, `ReconcilePolicy` | deleted | — | The C# client changes no table. `AutoCreateSchema` creates an `inferred` table; a typed insert sends its row type's `shape` for the columns the table lacks |

A write that adds or widens a column needs `write` on the table **without a row condition** (a row-scoped writer is `403 AUTH_POLICY_DENIED`, nothing changed), and is
`409 DECLARED_IN_CONFIGURATION` on a database whose declaration names a `schema`. A bulk load's `:begin` takes a `shape` for its one table; its commit is refused
`409 BULK_LOAD_SCHEMA_CHANGED` when a column it pinned changed type or went away, or (**MemExact, MqConverge, next train**) the table's primary key changed (`details` is `table` alone; the message names both keys), or a column it pinned was made `unique`, given a `references`, a new `derived` expression or `autoIncrement`.

## Declared databases (**BL-1379, 0.11.0**) {#declared-databases}

The full reference, a worked example and the wipe-and-start walkthrough are on [Declared databases](declared-databases.md).

Databases, application auth databases and the links between them, declared in the `databases` of `aouda.json` (**BL-1463, 0.16.0**; the file is named by the process setting `Aouda:Declaration`, see [Declare a server in one file](declaration.md)) so that a wipe of the data
directory and a plain start bring back the same set; only schema and data need re-applying. Nothing is declared by default: with no
`Aouda:Declaration` there is no file and no default path. The old `Aouda:Databases` settings are **no longer read**: one in any
configuration source refuses the start (`SETTING_REMOVED`, naming the member that replaces it).

| Process setting | Default | What it means |
|---|---|---|
| `Aouda:Declaration` (`--declaration`, `AOUDA_DECLARATION`; **BL-1463, 0.16.0**) | none | The path of `aouda.json`. Absolute or relative to the working directory. Unset or empty: nothing is declared. Set to a file that is missing, a directory or empty: the start is refused |
| `Aouda:Environment` (`--env`, `AOUDA_ENVIRONMENT`; **BL-1463, 0.16.0**) | none | The environment whose overlay is read: `aouda.<env>.json` beside the declaration and `<stem>.<env>.json` beside each schema file. A name (letters, digits, `_`, `.`, `-`), not a path |

| Member of `databases.<db>` | Default | What it means |
|---|---|---|
| `kind` (**BL-1379, 0.11.0**; required since **BL-1463, 0.16.0**) | none | `"data"`, or `"auth"` for an application auth database (created like `POST /api/databases` with `kind: auth`, but not linked to itself and with no keys; always `strict` durability, so `durability` on an `auth` entry must be absent or `"strict"`) |
| `schema`, `schemaAllowDestructive` (**BL-1388, 0.11.0**) | none, `false` | With `"kind": "data"`: a schema file the server applies at start (relative to the directory of `aouda.json`; its overlay follows `Aouda:Environment`), and permission for destructive changes. Opt-in. See [Schema management](schema-management.md#let-the-server-apply-it-at-start) |
| `authDatabase` (**BL-1379, 0.11.0**) | none | With `"kind": "data"`: the name of the application auth database to link this database to. Declared in the same file or already in the catalog; it is never created for you |

The file is wherever `Aouda:Declaration` points. There is no well-known path and no `AOUDA_CONFIG_FILE`. A reload re-reads that path; changing the setting itself takes a restart ([Server configuration §4a](server-configuration.md#declaration-file)).

```json
{
  "version": 1,
  "databases": {
    "derive_auth": { "kind": "auth" },
    "ledger":      { "kind": "data", "authDatabase": "derive_auth" },
    "reports":     { "kind": "data", "authDatabase": "derive_auth", "durability": "os" }
  }
}
```

**The rule:** the declaration owns the operational fields of a database it declares (`maxMemoryShareBytes`, `memoryWeight`,
`schemaEvolution`, `durability`, `replicationMode`, `writeConcern`, `writeConcernTimeoutMs`, `onWriteConcernTimeout`), and
re-applies them at every start; the catalog owns everything else, including the signup settings (`signup-settings` is not
declarable, and a change made through it survives every restart). A declaration creates what is missing, converges what it owns, and
refuses what it cannot reconcile; it never overwrites a field it does not name. The passes run in the same order whatever the order
in the file: auth databases, then data databases, then links. Before **BL-1379, 0.11.0** a restart replaced a declared
database's whole record, which dropped its auth link, signup settings and auth-database flags.

The start **fails**, naming the entry and changing nothing, when: a declared `auth` entry is a data database in the catalog, or the
reverse, or an internal database such as `_serverauth`; a declared `authDatabase` differs from the link already recorded for that
database; the auth database it names is neither declared nor existing; a declared database is registered but not open (list it in
`Aouda:SkipDatabases` to start without it; a link to a skipped database fails the start). The exception is a declared database an
**operator quarantined** (`aouda databases quarantine`): quarantine is a deliberate isolation, so it is skipped with a warning
(and a link to it fails the start); a quarantine for any other reason still fails the start. The check of every entry is
read-only, but a failure partway through a pass can leave the auth databases already created; the next start converges them
without change. Databases created from configuration skip the replication hook, as before. `DELETE` of a declared database is
undone by the next start, which creates it again, empty. After a backup restore the same reconcile runs as the last step, once the restored databases are open (a declared database deleted since the backup comes back from it, with its files and auth options); a conflict there does
not stop the server (engines open, memory evaluation resumes): it is logged and returned as `declarationConflict` on the restore
response, and the next process start fails on it until the declaration or the catalog is changed. A declaration cannot say "must be
unlinked" or "must not exist", and a database removed from the file is left alone. The names `_serverauth`,
`_auth` and `_settings` are never declarable (`_serverauth` is created by an operator declared in `server.principals`, the dev
admin, or setup; **BL-1464, 0.16.0**).

**A declarative link creates no key**, and neither does a `POST /api/databases` that links (**BL-1464, 0.16.0**). A key that must survive a
wipe is a declared principal's credential. Startup order after a wipe: declared databases and links, then `_serverauth` (its declared operators, or setup), then each
declared `SchemaFile` (**BL-1388, 0.11.0**), then declared roles (**BL-1392, 0.11.0**) and principals with their credentials
(**BL-1464, 0.16.0**; they replace the configured keys that came last). `GET /api/databases` lists each declared database with `auth.database` and `authDatabaseKind`, and the startup log
has one line per entry (created, converged or unchanged; linked or already linked).

## Related docs

- [Keys that survive a wipe](keys-that-survive-a-wipe.md) (**BL-1377, 0.10.0**) - declared credentials (**BL-1464, 0.16.0**: in the declaration file)
- [Sizing memory and WAL](sizing.md) — the mental model this page's numbers plug into
- [Materialized queries](materialized.md#where-a-materialized-querys-result-lives) — where a query's result table lives, and why the default changed
- [Server configuration](server-configuration.md) — where each of these keys is set (`appsettings.json`, `AOUDA_*` env vars, CLI flags) and what survives a restart
- [Bulk Load](bulk-load.md) — sizing a session, choosing partition storage mode, reading `:commit completed`
- [Single-Node Deployment](single-node-deployment.md) — the one setting that changes bulk load's WAL-frame default, and what changes when a second node joins
- [Partitioning and Multi-tenancy](partitioning.md) — the full `PartitionOptions` reference
