---
title: "Sizing memory and WAL"
nav_order: 7
parent: "Guides"
---

# Sizing the server budget

Aouda treats `MaxTotalRamBytes` as a **process RSS ceiling**, not an advisory subtotal. Leave it unset and the server derives it from detected host (or cgroup) memory: **70%** when detection found a real cgroup isolation boundary, **40%** when it fell back to physical RAM (a fallback result proves nothing about how much of the host Aouda actually owns). Set it explicitly when you need a pinned number. Resize live from Studio (Settings → Server), `PATCH /admin/config`, or `aouda budget`. See the [Defaults Reference](defaults-reference.md) for every downstream number this derives (governed budget, per-database shares, the L2 cache ceiling, the bulk-load ingest buffer budget) worked at several host sizes.

> **The ceiling holds for the whole process (BL-983, 0.4.0).** It used to hold for the .NET heap only, with a fixed reserve
> of about 6 % for the memory outside it (the runtime's native allocations, glibc's per-thread malloc arenas, JIT code, thread
> stacks) — measured at 150–200 MiB under a bulk load with materialized queries, so the process could sit 2–5 % above
> `MaxTotalRamBytes` and a container limit equal to it killed the server. The server now measures that memory every 10 s (anonymous
> RSS less the GC's committed bytes) and lowers the heap's limit by whatever exceeds the reserve, and on glibc it caps the malloc
> arenas at two at startup (an operator's `MALLOC_ARENA_MAX` or `GLIBC_TUNABLES` is left alone; the Alpine image's allocator has no
> per-thread arenas). Measured: a bulk load OOM-killed at 1 GiB on the previous build completes with anonymous RSS at most 994 MiB;
> at 2 GiB both builds hold. A container or cgroup limit equal to `MaxTotalRamBytes` is now safe — the earlier advice (a limit ~10 %
> above the setting, `MALLOC_ARENA_MAX=2`) is no longer needed. The startup log states the reserve and the arena cap, and every
> lowering of the heap's limit is logged with the reading behind it. (**MqConverge, next train**) With materialized-query rebuilds
> that memory is larger than under a load alone: 319 MiB at a 1 GiB ceiling and 367 MiB at 2.3 GiB in the 50-million-row Rates load
> (the GC's bookkeeping, malloc arenas, thread stacks and the JIT). The server measures it and lowers the heap's limit, so nothing
> needs setting, but count it when you size the host or the container around a small ceiling. (**BL-1007, next train**) For an explicit
> ceiling the page pool's budget is lowered by the same excess once it has held for 30 s (three 10 s readings), and given back
> in 32 MiB steps every 10 s when the runtime shrinks, so the heap, the pool and the runtime together stay within
> `MaxTotalRamBytes`. A lowered budget takes effect before the heap's limit is lowered, a raise after it is raised; over the
> lowered budget the pool refuses new pages and releases its cheapest pages first. A derived budget is not cut.
>
> **What "outside the heap" is measured as (MemExact, next train).** The memory outside the GC heap is no longer read as
> anonymous RSS less the GC's committed bytes — which would count Aouda's own page pool as overhead and lower the heap twice for
> every page it commits. The server reads `/proc/self/smaps` every 10 s and adds up the runtime's own mappings by class (thread
> stacks, JIT code, malloc arenas and the rest), leaving out the page pool's named mappings and the GC's two reservations (its regions range and its tables); the heap's limit is
> the ceiling less that reading's high-water (plus slack) less the pool's committed bytes. The governed budget also gives up that reading's excess over
> its planned share `T33`, for an explicit ceiling once the excess has held 30 s (**BL-1007, next train**). Every 10 s anonymous RSS is reconciled
> against the three — the GC's as the memory its regions and its card, brick and mark tables hold resident, read in the same walk (**MemExact, next train**)
> (`reconciliation.process` on `GET /api/server/memory`): more than `max(16 MiB, 2 %)` of the ceiling unexplained
> is counted as a breach and logged as a warning.
>
> (**MqConverge, next train**) **The heap's limit is never lowered into the GC's working room.** On .NET 10.0.16 a Server GC
> collecting at its heap hard limit can crash the process with a segfault inside the runtime (a runtime bug, not Aouda's): after a
> collection it needs a fresh memory region for each generation it emptied, on each of its heaps, and at the limit it cannot get one.
> The room it needs therefore depends on the GC's shape, not on the size of the heap: three regions for each GC heap, plus 16 MiB, at
> least 32 MiB. It is kept above what the runtime itself counts against its limit, which is more than the committed bytes the GC
> reports: the runtime also counts its own bookkeeping (card, brick and mark tables, about 1 % of the heap), so the server adds 1/64
> of the committed bytes to them. The GC has one heap per core (the most it can use; the Workstation GC has one) and 4 MiB regions on any host with
> more than about 40 MiB of memory per core. The startup line "Runtime GC configuration" states the room, its heap count and its region
> size. The server lowers the heap's limit only as far as leaves that room above what the GC has committed (and, for the native
> reserve, at least 5 % of it, the heap watchdog's headroom), and it no longer forces a collection with less than that room free.
> A live shrink is held to the same line. (**MqConverge, next train**) That holds for every collection the server forces — the native
> reserve's, a requeued rebuild's wait for memory, a live shrink's drain and the heap watchdog's — and all of them together force at
> most one a minute. The watchdog forces its collection at 98 % of the limit, which is inside the room on any server below about
> 10 GiB with 16 cores; there it forces none, logs why once, and decides on the GC's own full collection instead (the runtime runs
> one before an allocation fails), so it still ends a process that is out of memory.
>
> (**MemExact, next train**) **The runtime's limit is a backstop above the server's line.** The heap's limit `T4'` above is where the
> server sheds memory; the .NET runtime itself is bound to `T4'` plus the GC's working room, so a heap the server keeps at its line
> never collects against the runtime's limit. Inside a container the backstop takes at most the room the container's limit leaves
> above the configured total, so the process stays inside the container; on a host with no container limit, anonymous RSS can exceed
> the configured total by at most the working room while the server sheds. `GET /api/server/memory` reports both
> (`heapHardLimitBytes` is `T4'`, `runtimeHeapLimitBytes` the backstop), and the heap watchdog measures exhaustion against the backstop.
>
> What the heap's limit keeps free, as a part of the limit when the heap fills it (the room, and the bookkeeping's 1/64):
>
> | GC shape | Room | At a 448 MiB ceiling | At 1 GiB | At 16 GiB | At 100 GiB |
> |---|---|---|---|---|---|
> | 16 cores, Server GC (4 MiB regions) | 209.5 MiB | 48 % of it | 22 % | 2.8 % | 1.8 % |
> | 4 cores | 64.4 MiB | 16 % | 7.8 % | 2.0 % | 1.6 % |
> | 2 cores | 40.2 MiB | 10.5 % | 5.5 % | 1.8 % | 1.6 % |
> | Workstation GC | 32 MiB | 8.7 % | 4.7 % | 1.8 % | 1.6 % |
>
> At a large heap this holds back far less than the fifth of the limit the first version of this guard kept. At a small ceiling on a
> many-core host it can hold back more than the native reserve may lower: the heap's limit then stays where it is, and the process may
> run above an explicit ceiling rather than put the GC where it can crash. Below about 1 GiB on such a host, memory outside the heap
> (with the Server GC, mostly the GC's own per-heap bookkeeping) can take half an explicit ceiling, so the heap runs at its limit and
> the process can still die there. This was reproduced at 448 MiB with a heavy materialized-query load: keep such a load at or
> above the minimum below (BL-2147).
>
> (**MqConverge, next train**) **The minimum explicit ceiling for a materialized-query load is 1.5 GiB on a 16-core host.** It
> was measured with a heavy load on a 16-core machine with the shipped Server GC: 50 million rows bulk-loaded into three tables whose
> twelve materialized queries (a latest row per key, and 1-minute, 1-hour and 1-day candles) all build at once, under a live trickle
> of writes, each result then compared with a refresh of itself.
>
> | Explicit ceiling | Runs | The process died | Every query current |
> |---|---|---|---|
> | 448 MiB | 4 | 4 (a segfault inside the .NET 10.0.16 GC) | — |
> | 768 MiB | 2 | 0 | in none: queries gave up after hundreds of heap out-of-memory errors |
> | 1 GiB | 5 | 0 | in 4 of 5: in one run a table's four queries gave up, their rebuild asking more heap than this ceiling can give; in the last (on the final code) two builds ran the heap out, each became a refusal that waited and ran again, and every query was current 198 s after the refresh |
> | **1.5 GiB** | **5** | **0** | **in 5 of 5** |
> | 2 GiB | 1 | 0 | yes |
>
> On another host the minimum moves with the GC's working room above (the rest of what the load needs is held as measured), rounded
> up to 64 MiB:
>
> | Cores (GC heaps) | 1 or the Workstation GC | 2 | 4 | 8 | 16 | 32 | 64 |
> |---|---|---|---|---|---|---|---|
> | Minimum explicit ceiling | 1408 MiB | 1408 MiB | 1408 MiB | 1472 MiB | 1.5 GiB | 1792 MiB | 2176 MiB |
>
> A run that converges at 1 GiB does not move the minimum (**MqConverge, next train**): there the heap still runs out under the
> builds — each time a refusal, never a crash or a lost write — and a build that runs out reads its table again (in the last 1 GiB
> run a small table's queries read it 1.9 times), so below the minimum the time to current depends on where the heap runs out.
>
> It was measured on 16 cores only: on a host with more, treat it as a floor; and it is for a load like this one — a heavier one
> (more queries, wider rows) needs more. **A server below it says so.** When an explicit `MaxTotalRamBytes` (or `--max-memory`) is
> below the minimum for its GC and a materialized query is defined, the server logs a warning at start and at every create of a
> materialized query, naming the ceiling and the minimum, and `GET /api/server/memory` reports it (`minimumCeiling`, with
> `below: true`). **Nothing is refused**: what kills the process is a large build or refresh at a small ceiling, not the presence of a
> query, and a small server with a few small queries runs. A ceiling the server derives from the host (the default) is not judged;
> a live resize makes the ceiling the operator's, and from then on it is (on the endpoint and at the next create). The ceiling
> judged is the one in force: under a cgroup it is the cgroup's cap where that is lower ([below](#the-budget-follows-the-cgroup-memexact-next-train)),
> and the cgroup's cap does not make a derived ceiling the operator's (**MemExact, next train**).
> The process's anonymous memory peaked a little above the ceiling at 1 GiB (1,099 MiB) and at 1.5 GiB (1,539 MiB), because
> the heap's limit is not lowered into the GC's working room: a container limit there wants about 10 % more than the ceiling. At
> 2 GiB it stayed under the ceiling (1,828 MiB).
>
> **More rows need more when the results grow with them** (**MqConverge, next train**). The same load at 100 and 200 million rows
> still converged at 1.5 GiB, but what it keeps resident grew: mostly the results' key maps (about 90 bytes per result row while
> resident; here about 380 MiB at 50 million rows and 610–705 MiB at 200 million, as the minute and hour candles gained rows). The
> 1.5 GiB minimum also holds at 200 million rows (**MqConverge, next train**): run alone on a 16-core host, the load, all twelve
> builds at once (each source read once, every query current 144 s after the refresh) and six minutes of steady trickle ran with
> no heap out-of-memory error and no write refused for memory, while the native reserve lowered the heap's limit to 1,216 MiB and
> the key maps held up to 705 MiB of it. Leave room above the minimum for your results' rows, not only for the source's: at this
> load and ceiling the key maps held more than half of the heap's limit.
>
> **Only an explicit ceiling is held this way (BL-983, 0.4.0).** The heap's limit is lowered at runtime only when
> `MaxTotalRamBytes` is set — in configuration, with `--max-memory`, or by a live resize. A budget the server derives from the host
> (the default) already leaves the rest of the grant outside it (30 % of a container's limit), and its heap limit stays fixed for
> the process's life: lowering it as well left a 512 MB container's heap too small for materialized-query maintenance. The startup log
> says which applies.

## The budget follows the cgroup (**MemExact, next train**)

At a cgroup's `memory.max` the kernel does not fail an allocation — it runs the OOM killer — and at `memory.high` it throttles. So
the server stays under the lower of the two **by its own count**, and reads them as they change, not once at boot:

- The **effective total** is `MaxTotalRamBytes` (or the derived 70 % of the cgroup's limit) capped by the lowest `memory.max` /
  `memory.high` on the process's cgroup path less a headroom of `max(64 MiB, 5 %)` of the limit. The cgroup is re-read every 10 s
  and when its `memory.events` changes; a lowered limit shrinks the budget through the same drain a live resize uses (caches
  released, running work spilling, new work waiting), and a raised one gives the room back (up to the configured total the
  server started with; a configured total raised past it takes effect at the next restart — **MemExact, next train**). A shrink
  the GC refuses at first is retried every tick until it lands — the cgroup's limit is the promise. Nothing of it is persisted:
  the configured value stays what you set.
- **Lowering a running container's limit** (**MemExact, next train**): set it above what the process holds at that moment
  (`memory.current` less its page cache), or lower `memory.high` first and `memory.max` once the use is under it. Without swap the
  kernel kills a process at once when `memory.max` is set below memory it cannot reclaim, before any program can give it back;
  above it, the budget is at its new size at the next reading, about 10 s later.
- The server's **page pool** commits memory only while the cgroup's limit less what the kernel cannot reclaim (`memory.current` less
  its page cache, which the kernel reclaims before it kills) keeps that headroom free.
- **Strict overcommit** (`vm.overcommit_memory=2`): at its first page the page pool reserves address space of **twice the
  configured total plus 20 MiB** (`MaxTotalRamBytes`, or the derived one, at least 64 MiB), and in this mode the kernel charges
  all of it against `CommitLimit` at once (in the default mode 0 it charges nothing until a page is used). On a host whose
  `CommitLimit` less `Committed_AS` cannot cover it, a page the pool is asked for is refused by name instead of failing with an
  out-of-memory error — a request gets `503 MEMORY_BUDGET_EXCEEDED`, whose message names the reservation, its bytes and the
  kernel's error — and the next page asked for tries the reservation again. Raise `vm.overcommit_ratio` (or `vm.overcommit_kbytes`), lower `MaxTotalRamBytes`, or use mode 0 (**MemExact, next
  train**).
- **PSI**: `memory.pressure`'s `some avg10` at 10 % or more wakes the memory broker to release caches early. It refuses nothing.

`GET /api/server/memory`'s `budget` says which number is in force and why (`configured`, `derived`, `memory.max`, `memory.high`),
the last change, and the cgroup's `memory.events` (`high`, `max`, `oom`, `oom_kill`). On Windows and without a cgroup v2 the
configured or derived total applies as before.

**Who waits for memory.** Work asks for memory before it starts; what does not fit waits in its class's queue, bounded by its timeout
and then refused `503 MEMORY_BUDGET_EXCEEDED` with a `Retry-After`. `GET /api/server/memory/accounts` lists every waiter — its
class, database, minimum and desired bytes, since when, its place and whether the process's room or its database's cap holds it —
and each class's waits, total wait time and refusals since start. It also shows the server's memory as a **tree of accounts**: the
page pool, each database, and below it every running unit's grant, the reservations by category and class, and the sampled charges
of the parts not yet on pages.

**The page cache is on pages** (**MemExact, next train**): the first owner whose data lives in the page pool. Each database's cache is
its account `page-cache`, and a cached page is read from its file straight into pool memory: a page of up to 2 KiB into a slot — 256,
512, 1,024 or 2,048 bytes — of a 4 KiB pool page it shares with cached pages of the same slot size, a larger one into a pool page of its
own, the smallest of the ten sizes from 4 KiB to 2 MiB (each a power of two) that holds it. The account's number is the pool pages it
holds, exact (a page a running read still holds counts until the read lets it go; a shared pool page is given back with its last slot),
and its cached pages are held to the cache's `T12`. The cache's index — a 64-byte record per cached page and a hash table — is pool
pages of the same account, counted beside `T12` (**MemExact, next train**): about 75 to 130 bytes beside each cached page — up to half a
256-byte slot, 2 % to 3 % of a 4 KiB page. Because a cached page occupies a whole slot or pool page,
the same `T12` holds fewer cached pages than their raw sizes add up to — the account's numbers are what the memory costs. A cached page
larger than 2 MiB is read but not kept.

**The hot tier is on pages** (**MemExact, next train**): the second owner in the page pool, and the largest by its cap. Each database's
flushed and loaded hot segments are its account `hot-tier`: a column's values are packed into 64 KiB pool pages, the rest of the column
into a few smaller ones (under 4 KiB of a column is left unused); a text column is stored as the same compressed string pages a cold
segment uses (a dictionary of the distinct values where that is smaller), so a text column of a few hundred tickers costs about a byte
or two a row; an array column is its payloads and four bytes a row. A hot segment loads from its file straight into those pages. The account's number is the pages, exact — what was an estimate
(a string at two bytes a character, a hot segment loaded from disk counted at its file's length) is gone — and the ledger's
`HotSegments` charge is that account (`GET /api/server/memory/accounts`: `basis: pages`). A page the account cannot get — the
database's cap reached — seals that flush cold, as a refused hot admission does (a `HotOnly` table's flush is retried instead), refuses
a load (the activation is retried), and leaves a promotion, a hot coalesce, a column type rewrite or a bulk load's hot copy undone: the
rows stay where they were, and a read never answers fewer rows. A segment the broker demotes, a coalesce merges or a retirement drops gives its pages
back when the last read that could still see it ends — not when the garbage collector next runs.

**The key maps and the key cache are on pages** (**MemExact, next train**): the third owner in the page pool, and at a small budget the
largest in steady state. Each database's cold key maps are its account `key-maps` and its write-buffer and hot-segment key caches its
account `key-cache` (`GET /api/server/memory/accounts`: `basis: pages`; the ledger's `KeyMaps` and `L2KeyCaches` charges are those
accounts). A key is one 32-byte entry of a hash table made of 4–64 KiB pool pages (24 bytes in the key cache), plus 16 bytes in its
cold segment's key list: a full table holds an entry in three quarters of a slot or more, one just grown in three eighths, so budget
**about 60–100 bytes per cold key** and **35–65 per buffered or hot key**. A table never grows by allocating a copy of itself: a full page
splits into two, so no single step asks for more than a 64 KiB page — what made a large map's growth the first allocation to fail at a
small budget is gone. A segment's keys the account cannot take are not loaded (the segment is checked by reading it, as when the
governor refused it); an evicted or removed segment gives its pages back at once. A write's new keys take their pages just before the
write is logged, even past the account's room — they are part of a write that is happening — and are counted the moment they are taken;
only a pool or cgroup with no page left refuses them, and then the write is refused before anything is logged (a `503` to retry), never
half applied after it.

**A segment's key read-back is on pages** (**MemExact, next train**): writing a segment's primary-key sidecars (the sparse index, the
key map file, the key bloom — when a segment is sealed cold, coalesced or bulk-loaded), rebuilding them (a primary-key or key-type change,
a replica's apply of one, a damaged sidecar's repair at open), and decoding a cold segment's keys for a key map read the key columns a
few thousand rows at a time; no key column is held whole any more. What grows with the segment is one 16-byte key a row (plus 4 bytes a
row while the keys of an unordered segment are sorted), held on the database's account `key-build` (`GET /api/server/memory/accounts`:
`basis: pages`, `consumer: UnitWorkingMemory`) only while that segment is built, and only for a `Strict` table's key map or a key-map
decode — so budget **about 20 bytes per row of the largest segment being built**, not the 56 to 72 bytes a row (and a text key's strings
on top, uncounted) the old estimate held. The ledger's `UnitWorkingMemory` charge is those pages, exact. A seal that cannot get them (the
pool or the cgroup full) is written without its key sidecars: the segment is then probed by reading it,
correctly and more slowly. Sealing a hot segment to cold also no longer copies each of its columns whole before writing it. A key-map
load and a merge's key lookup keep a segment's decoded keys on those pages until they have added or looked them up, instead of copying
them into managed arrays.

**A segment writer's page buffers are on pages** (**MemExact, next train**): a cold merge, a bulk load's segment writes and an edge
flush buffer each fixed-width column's page — the one being built and, for a bulk load's writer, up to sixteen more queued for a
parallel write — on the database's account `segment-write` (`GET /api/server/memory/accounts`: `basis: pages`, `consumer:
UnitWorkingMemory`): the values' bytes (up to 8,192 rows a page, 1 to 16 bytes a value) a column a page, exact, given back as each set of
pages is written, and empty between writes. A text column's page buffer is its values' UTF-8 on the same account (**MemExact, next
train**: the bytes of the page's strings, at most a few bytes more a row for its slot, no longer a reference to each string kept alive
while the page waits); what each page is encoded into before it is written to its file, a page copied whole from a source segment, the
decoded sort key of a copied page and, when a column added since the rows were written is computed for them, the page's values the
expression reads are pages there too (**MemExact, next train**), so a writer's account counts every byte it encodes, exact, and still
holds nothing between writes. An array column's page buffer — a `Float32[]` vector's included — is its cells' encoded elements on the same
account (**MemExact, next train**), no longer a reference to each cell kept alive while the page waits. (**Freeze-1, next train**) The `Vector` column, whose
page buffer was still an array of references, is gone. An array column's encoder builds each page on the writer's `segment-write`
pages too (**MemExact, next train**).

**A backup's file hashes read through a page** (**MemExact, next train**): each file a backup hashes is read 1 MiB at a time into a page
of the database's account `backup-read` (`GET /api/server/memory/accounts`: `basis: pages`, `consumer: UnitWorkingMemory`), held while
that file is hashed and given back after it. A restore in a server hashes the files already in place through the server's `backup-read`
account (**MemExact, next train**).

**A merge reads its input pages where they lie** (**MemExact, next train**): a cold merge and a bulk load's merge passes read each input
page through the page cache — the cache's page, held while it is read — or, for a page the cache does not keep, into a page of the
database's account `merge-read` (`GET /api/server/memory/accounts`: `basis: pages`, `consumer: UnitWorkingMemory`), given back once read;
a merge larger than the cache adds at most half the cache. A text column of an input page is kept as its page (one page a text column an
input) and its values go to the writer as their UTF-8, never as strings; a fixed-width column of an input page (the integers, floats,
`Bool`, `Date`, `Timestamp`, `Guid` and both decimals) is decoded onto a page of `merge-read` (up to 8,192 values a page, 1 to 16 bytes a
value; 65,536 at a bulk load's page) held while its page's rows are merged, and its values go to the writer page to page, never as a
managed array or a value at a time. An array column of an input page is decoded onto pages of `merge-read` as its cells' encoded
elements (**MemExact, next train**), held while its page's rows are merged, and each cell goes to the writer as its bytes, never as a
managed value a row.

**A bulk load's merge pass reads within the load's memory grant** (**MemExact, next train**): a pass reads onto an account of its own,
`bulk.merge-read`, under the load's grant — not onto `merge-read`, which no grant bounds. Before it runs it takes from the grant what its
readers hold at once, read from its inputs' page sizes (each input's largest page's fixed-width values, array slots and text pages, and the
largest page of any input): of the bytes the grant already holds and nothing uses — the load's buffer is empty when it merges — and, past
them, by growing the grant. A page past that — an array column's elements, whose size is known only once read — is taken the same way. A
pass the grant cannot cover is **narrowed**: it merges fewer inputs at a time, down to two, in more passes over disk (logged: *a
spill-merge pass of N input(s) … does not fit the job's memory grant; narrowed to M input(s) a pass*). A two-input pass the grant still
cannot cover runs one at a time for the load, its pages on `bulk.merge-read.short` under the database, counted as working memory; an array
column's page the grant cannot grow by goes there too. (**Freeze-1, next train**) The `Vector` column, whose cells were budgeted apart, is gone.

**Every page read is the cache's page or a page of an account** (**MemExact, next train**): a page the page cache does not keep — the
cache is off, full of pages readers hold, or a scan larger than the cache has used its share — is read into a page of the account its
reader names (a merge's `merge-read`, a key rebuild's `key-build`) or of the database's `page-read` (`GET /api/server/memory/accounts`:
`basis: pages`, `consumer: UnitWorkingMemory`): a scan's pages, the deferred pass's, a type change's check, a column rewrite, a derived
column's fill, a cold segment's promotion and the scrubber's check of each frame (a `nearest` source is a scan). Each is held
while its page is decoded (a scan's text page for its row group) and given back, and the account's idle room with it at the next memory
sample; no read copies a page into memory the server's accounts do not see. A page larger than 2 MiB
(a page of very long strings) is the one exception: it is read into memory of its own while it is read.

**The derived vector index** (**Freeze-1, next train**) reads its pages the same way. What its build keeps besides is bounded and on no
account: a sample of at most 32,768 vectors and 16 MiB (so at 4,096 dimensions 1,024 vectors, and at most 128 cells, one per 8 sampled
vectors), at most 8 MiB of centroids per partition and column, and one cell number (4 bytes) per row of the segment it indexes. One build
runs at a time in a database, as maintenance work, and its training uses at most a quarter of the cores the server schedules work on.
What reads keep between them is on no account either, and bounded for the whole server, not per database: at most 8 MiB of centroids and
16 MiB of per-segment index files (4 bytes an indexed row), the oldest let go first. A `nearest` read asks its query's budget for each
index file before it reads it (twice the file's size while it is read) and holds the rows of its probed cells (8 bytes each) while it
reads. When the budget has no room for a segment's index, that segment is read whole, as if it had no index; when the narrowed read then
finds no room for its scan, the read is done again whole. A query the whole read would answer is not refused for its index.

**The write buffer is on pages** (**MemExact, next train**): a table's buffered rows of every column are pool pages, in chunks of 4,096
rows. A fixed-width column — the integers, floats, `Bool`, `Date`, `Timestamp`, `Guid` and both decimals — is one page per chunk (4 KiB
for a `Bool` or `Byte`, 32 KiB for an 8-byte value, 64 KiB for a `Guid` or a `Decimal(p > 18, s)`). A text column holds each string as
its UTF-8 bytes and an array column each cell as its encoded elements, in 4 KiB pages a chunk, beside one 16 KiB page of the rows'
offsets (a short string costs its bytes and one or two more; a null costs nothing beyond its offset). The pages are on the database's
account `write-buffer.<class>` of the class that wrote them (`Ingest`, `Interactive`, `Bulk`, …; `GET /api/server/memory/accounts`:
`basis: pages`, `category: HraAppend`), and the ledger's `HraAppend` charge is those pages, exact: the estimates it replaced (a value's
size times the rows; a string at 24 bytes plus two a character) are gone. A read shares the pages instead of copying them, and a write to
rows a read is using copies their page (for text and arrays, only the page of offsets) first, so a read sees the rows it started with;
the page it replaced goes back when the last read that could still see it ends. An update of a buffered string or array writes the new
value beside the old one, and a chunk whose replaced values outweigh its live ones is rewritten, at the next write that touches it. A
write is admitted where it always was — its request, before anything is logged — and its pages, for the bytes of the values it writes,
are then taken even past the account's room, as its charge always was; only a pool or cgroup with no page left refuses them, before
anything is logged. A flush does not copy the rows it writes (**MemExact, next train**): it moves them, with their pages, out of the
buffer into the flush — still on the write buffer's own accounts, still read by every query until the flush publishes them —
and builds the segment from those pages a row group (8,192 rows) at a time, straight onto the table's hot-tier pages; a sort by the
cluster columns reads those columns whole, the rest a group at a time. So while a flush runs, its rows are counted once in the buffer's
pages and, as the segment is built, once more in the hot tier's — never on the process's managed heap (the copy it used to make, charged
beside the pages, is gone). A flush that seals cold builds its segment on the table's own `flush` account instead (`table.<id>/flush`,
`basis: pages`, `category: Transient`, `workClass: Maintenance`; **MemExact, next train**: it was the write buffer's account) — under the
table and its pin, outside the write buffer's ceiling and pin — and gives those pages back as soon as the cold segment is written. That
holds in a restart's log replay too, which flushes in portions: each portion's build goes back before the next (it used to wait for the replay's
end, so the whole log's builds piled up). A flush that fails puts its rows back in front of the buffer, with their pages. When a flush
completes it gives the pages of the rows it wrote back, and a buffer the flush emptied holds no page — also when a read was running
during the flush: its pages go back within the governor's next sample, once the read has ended. A buffer
restored at a restart from its shutdown snapshot is charged its pages, every column (it used to be charged nothing until its flush).

**An edge table's buffers are on pages** (**MemExact, next train**): the edges waiting to be flushed are pool pages of
the same account (`write-buffer.<class>`, `category: HraAppend`), exact; the estimate that counted them (`GraphVectorBuffers` in
`chargedByConsumer`, `graph_vector_buffers` in `aouda.memory.charged_bytes`' `consumer` label) is gone. An edge costs 24 bytes and its
label's UTF-8, in chunks of 4,096 edges, so a small buffer holds about 116 KiB once it has an edge with a label. A query reads them where
they lie and keeps the pages it reads until it ends. An edge insert takes its pages after it is admitted and before it is logged, even past
the account's room; only a pool or cgroup with no page left refuses them, and then the write has changed nothing, now or after a restart
(a `503` to retry). A delete of a buffered edge takes pages for the chunks it rewrites by the same rule. (**Freeze-1, next train**) A
vector is a `Float32[]` column of its row, buffered in the table's write buffer as any array column; the vector buffers, their flush and
its working state are gone with the vector side store.

**A write's own state is on pages** (**MemExact, next train**): while a plain insert (or an upsert's new rows) runs, what it holds of its
own — its rows bound to the table's columns (each value in its stored form; a text column's distinct values as UTF-8, and a 4-byte code a
row), its primary keys (16 bytes a row), its pending rows (the bound columns themselves, not a copy) and its log record — is pages on the
write buffer's account of the class that writes (`write-buffer.<class>`, above), taken after the write is admitted and before it is
logged, even past the account's room (only a pool or cgroup with no page left refuses them, and then before anything is logged), and
given back when the write ends. So budget, for the duration of one large insert, about the size of its values plus 16 bytes a row on that
account, beside the buffer's pages the rows land in; none of it is on the process's managed heap any more. A record larger than 64 KiB is
written as several log frames of consecutive rows (a row larger than that alone is a frame of its own), and a group of writes goes to the
log from the frames themselves, with no copy of the group. A flush's row identities — 8 bytes a row flushed (every table's rows carry one: the id each row's log frame wrote) — are pages
of the database's account `row-identities` (`GET /api/server/memory/accounts`: `basis: pages`, `consumer: UnitWorkingMemory`), held while
the flush runs and, during a restart's log replay, for the replay's flushes until the replay ends; they were an uncounted array.

**A batch build's workers are on pages** (**MemExact, next train**): a worker of a materialized query's batch build folds into group
tables made of pool pages on its account `fold.worker.<i>`, a child of its grant's account, limited to the worker's share (4 MiB at
most) less what it holds beside them; the account's number is its pages, and they count inside the grant, not beside it. Its group keys'
strings and its string and array values are UTF-8 bytes on those pages too (**MemExact, next train**) — a group of a text key costs its
key's bytes once, not a managed string — and a top-N's candidates are reserved with each batch, so a worker never holds more than its
share. A worker that
runs out of pages writes its groups to its spill files and goes on ([Materialized queries §2.11b](materialized.md#211b-what-a-rebuild-costs-and-what-bounds-it)).
The build's **finished rows** waiting for the writer are pages too (**MemExact, next train**): each worker's on `fold.worker.<i>.output`,
beside its fold account under the same grant and limited to the output's share of it (a quarter of the worker's share), so they count
inside the grant as well; room the governor grants the output beyond those shares is an account under that grant
(`fold.output.extra`); the batches on their way to the result's writer stay on those same pages until the writer has read them (no copy), and a build whose share is full waits for its batches to be written; and the
groups of the rows still in the source's write buffer, which a build reads first, are on `fold.probe` under a grant of their own, sized
before they are read. None of them is held as objects on the heap; each account's number is its pages, and every page goes back when the
build ends, whether it published or failed.

## Small hosts (under 1 GB)

Give the process only what remains after the OS. Flush and hot-tier thresholds scale with the budget, so many tables do not each assume a large in-memory buffer. Prefer `ColdPreferred` for archival tables. Ingest will throttle sooner than on a large box — that is the process staying up, not a crash.

Two costs do not scale with the budget (**WorkloadCore, 0.3.0**). The server itself — the runtime, ASP.NET, pooled buffers —
holds 10–20 MB of managed heap that no reservation covers. And **every sign-in or password change holds 64 MiB while its
password hash runs** (Argon2id, a few hundred milliseconds): a burst of sign-ins on a 512 MB container is a real share of its
heap. (**BL-850, 0.3.0**) Each hash now asks the memory queue for its 64 MiB before it runs: as many run at once as there
is room for, the rest wait, and one that waits 10 s is refused with `503 MEMORY_BUDGET_EXCEEDED` and `Retry-After` instead of
exhausting the heap. Both are visible on `GET /api/server/memory` (`chargedByConsumer.PasswordHashing`; the rest of the gap in
`untrackedAtLastGen2Bytes`). Token refreshes do not hash.

**A password needs at least 122 MiB of budget**. One hash takes its 64 MiB in one grant, and one grant
can hold at most the governed budget less its reserve: under `Aouda:Memory:MaxTotalRamBytes = 127926272` (122 MiB) no sign-in,
sign-up or password change can ever run, and each is refused `400 STATEMENT_TOO_LARGE` (no retry helps). The server still starts —
API keys, service keys and tokens work, and that is how a small embedded host or a memory test runs — but it says so once at the
start, in a warning that names the setting and this minimum. Under `BudgetEnforcement: Advisory` nothing is refused and nothing
is said.

## Typical (~2 GB)

A 2 GiB cap is a reasonable **explicit** choice, not a hidden default. Hot data stays in RAM; colder segments demote. Watch RSS versus the governed budget in Studio Settings and Monitoring.

## Large hosts

Set an explicit ceiling so Aouda does not grow into all remaining RAM. Per-database `maxMemoryShareBytes` on HTTP create (config: `MaxMemoryShareBytes`) is a **cap on that database's share** of the one server budget, not a second independent heap. The old name, `maxMemoryBytes`, is a member the create body does not have: `400 REQUEST_MEMBER_UNKNOWN` (from 0.4.0 it was refused with `400 INVALID_REQUEST`).

## Sizing CPU

Aouda sizes its query parallelism from the cores it believes it has, and **a container with CPU shares but no CPU limit does not have the cores it appears to have.** With no quota to read, the process falls back to the machine's core count — which on a shared node describes the node, not your share. Every scan then plans for hardware you do not own, and the symptom is latency under co-tenancy rather than an error, which is why it is easy to miss.

Set a limit: Kubernetes `resources.limits.cpu`, `docker --cpus`, or `Aouda:Cpu:ConfiguredCores` if neither is available. The server states what it found in one startup line:

```
CPU budget derivation: machine=28, quota=none, configured=none, schedulable=28,
  source=ProcessorCount — no CPU quota found; sizing from the machine's cores.
  Set a CPU limit or Aouda:Cpu:ConfiguredCores if this process is co-tenanted.
```

`GET /api/server/memory` carries the same facts under `cpu`, with `source` naming where `schedulableCores` came from: `Configured`, `CgroupV2`, `CgroupV1` or `ProcessorCount`. **`source` is the field to read** — a core count alone cannot tell a real 8-core allocation from 8 cores you are sharing with twenty-eight other containers.

Aouda's Helm chart sets `limits.cpu` and is therefore safe by default; `docker-compose` sets nothing, so a compose deployment on a shared host should set `--cpus` or `ConfiguredCores`.

**Materialized-query maintenance follows the same budget (**ColumnarCore S15, 0.2.0**).** The deferred pass's
workers (and its fold chunks) come from this CPU budget (**WorkloadCore S09, 0.3.0**: an insert no longer writes
queries side by side — its queries are maintained in the background, after its commit) —
`Aouda:Cpu:ConfiguredCores` or the probed quota, read when the work starts — instead of the machine's core count capped
at 16 / 8. A server given four cores no longer schedules sixteen workers on them, and one given sixteen of twenty uses
them.

**Background work shares one scheduler per server, and takes its share of that budget, not all of it (**WorkloadCore S15,
0.3.0**).** Flushes, cold merges, the hot tier's demotion, WAL and result checkpoints, WAL retention and archiving, the
segment scrubber, and every materialized-query pass and rebuild run as jobs of one scheduler per server process — shared by
all its databases — in six classes, each with half the CPU budget's cores (at least two) as concurrent slots. A running job
holds a degree of parallelism from the same CPU admission queries use, so a deferred pass no longer takes every core of the
budget: an `Auto` load's pass, which the client's `:commit` waits on, gets ingest's share (half the cores); a pass nobody
waits on gets background's (three quarters of the cores when the server is otherwise idle, one while client requests are
running). Background work yields to client requests in proportion to its own cost, and work that frees memory or log —
flushes, demotion, checkpoints — is never slowed by memory pressure. Cold merges and WAL archiving run in the housekeeping
class, so a long merge or upload on one database never holds up another database's flushes or checkpoints, and a checkpoint
waits only for flushes already running (**WorkloadCore group 5 review, 0.3.0**). Many databases on one server therefore no longer each
run their own background loops at full width; nothing needs configuring.

### Garbage collection and the thread pool (**ColumnarCore S14, 0.2.0**; **LoadScan, 0.5.0**)

The server runs .NET's **Server GC with DATAS** (dynamic adaptation) and a heap hard limit of 85 % of the memory it may
use, and (**LoadScan, 0.5.0**) its **thread pool's spin limit is 10** (.NET's default is 70): an idle worker spins less before
it sleeps. All of it is in the server's `runtimeconfig`, so nothing needs setting. Measured on 4 pinned cores, the spin limit cut the
server's steady bulk load by 6–11 % (about 3.15 to 2.8–3.0 CPU-s per million rows) and, in four of five measurements, a fresh
server's first million by 15–20 %, with memory unchanged and reads within ±10 % (a young server's first passes up to 8 % slower,
selective scans 10 % faster); an idle server with materialized queries wakes less. The 2 GB lab soak passed with it.
(**LoadScan, 0.5.0**) The segment writer then stopped copying each page, rebuilding its encoders and reopening its files per page: on the same
4 cores the server's steady bulk load measured about 2.65 → 2.0 CPU-s per million rows (≈ 300 k → 370 k rows/s) and a fresh
server's first million 9.7 → 5.4, with no change to the files it writes. (**LoadScan, 0.5.0**) Then an `:append` stopped
copying each column a second time as it is read, and a load's buffers stopped being allocated per job (they are reused, by the
next part of the job and the next job): the steady load about 1.9 → 1.1 CPU-s per million rows, a fresh server's first million
5.0 → 4.3, and a plain bulk load's allocation about 320 → 170 bytes per row over HTTP (in process about 220 → 35).
(**MemExact, next train**) A load's buffers are no longer kept between loads: each load's rows wait in pages of its own memory account,
under its memory grant, counted exactly (the pages it holds, not an estimate per row) and given back when the load ends, whichever way
it ends — nothing waits for the next job, and the memory report's `chargedByConsumer` has no `BulkLoadAccrual` key any more (nor
`aouda.memory.charged_bytes` a `bulk_load_accrual` label). An edge table's loads buffer the same way (and, **Freeze-1, next train**, a table with a vector column is an ordinary table): their
rows are no longer held as the request's own objects and counted by an estimate. A load that reaches its
grant writes its largest buffer to disk (a spill run, merged at the commit) and goes on; a row too large to fit in the grant on its own is
refused by name (`503 MEMORY_BUDGET_EXCEEDED`, with `Retry-After`). With the write
paths allocating about 0.2–2.4 KB per row (a plain bulk load ~0.2 KB), GC pauses stay under 5 % of wall time on bulk loads,
inserts and inserts with nine materialized queries (0.9–4.9 %).

(**LoadScan, 0.5.0**) Where the train's work ends, measured once on the same 4 pinned cores with the C# client on 4 others:
a steady bulk load costs about **1.3–1.4 CPU-s per million rows** (~470 k rows/s), a fresh server's first million about 4.1 (most
of it the runtime compiling its code), and a load allocates about 180 bytes per row. At 100 M rows the load runs at about 510 k rows/s
for 1.3 CPU-s per million rows, and loading 100 M rows, then reading every one of them back three ways (a full GROUP BY, an export of
every column, a selective scan), costs about 1.6 CPU-s per million rows end to end. The wall of a load from one client is mostly the
client's: the server spends much of it waiting for the next rows.

Workstation GC, two heaps, a larger gen-0 budget (`DOTNET_GCgen0size`), concurrent GC off, a spin limit of 0, tiered-compilation
and PGO settings, and ReadyToRun were measured beside them; each was slower on the load or on the reads, or saved no CPU. **DATAS
off** was cheaper still on the load (about 2.4 CPU-s per million rows with the spin limit) but it keeps one GC heap per core the
process can see — peak memory 41–61 % higher on four cores, and on a host with many cores and no CPU limit, one heap per core of
the host — so DATAS stays on.

To override, use .NET's own variables, which take precedence over the `runtimeconfig`: `DOTNET_ThreadPool_UnfairSemaphoreSpinLimit`
sets the spin limit (the value is hexadecimal: `46` is .NET's 70), `DOTNET_GCDynamicAdaptationMode=0` turns DATAS off — on a host
whose CPU limit is set and where memory is plentiful. The startup line `Runtime GC configuration: serverGC=…,
dynamicAdaptation(DATAS)=…` says what is in force; before LoadScan it read `False` whenever DATAS came from the `runtimeconfig`.

**If you embed the engine in your own process** (the embedded package, or `AoudaEngine` directly), your application's
GC settings apply, and .NET's default is Workstation GC. Turn Server GC on (`<ServerGarbageCollection>true</ServerGarbageCollection>`
in the project, or `DOTNET_gcServer=1`): an in-process insert of 2,000-row batches measured 1.8 CPU-s per million rows
with it and 2.5 without, with GC pauses at 0 % instead of 4 %.

## Open files (**IngestAtSpeed S02, 0.1.40**)

Aouda keeps a file per column per segment, plus the WAL, key maps and spill runs, so a large load
can reach the common soft limit of **1024 open files**. The symptom is `No file descriptors
available` on whatever file came next. On Derive's lab it was a `pk_keymap.dat`, just before the
process ran out of memory.

At startup the server raises its own soft `RLIMIT_NOFILE` to the hard limit (capped at 1,048,576)
and logs one line:

```
Open-file limit: soft 1024 -> 1048576 (hard 1048576).
```

**The hard limit is yours to set.** A process cannot raise its hard limit. For a container, pass
`--ulimit nofile=1048576:1048576` (Docker) or set it in the runtime. A systemd install already sets
`LimitNOFILE`. If the log line reports a hard limit near 1024, raise it there.

**An embedded engine does not raise it** (**MemExact, next train**): the process is yours. A host whose soft limit is 1024 — Docker's
default for a .NET console application — runs out at a large load: a rebuild then fails with `Could not open … (errno 24)` and its
materialized query stays in `Error` until it is refreshed. Start the host with `--ulimit nofile=65536:65536` (Docker), `LimitNOFILE=`
(systemd) or `ulimit -n 65536`.

`GET /api/admin/metrics` reports current usage as `aouda.process.open_files_count` and the soft limit as
`aouda.process.open_files_limit_count`, which has no point on Windows, where there is no such limit (the
`process` block of `GET /api/server/metrics`, gone with that route, also had the hard limit).

## Inserts and their materialized queries (**BatchFirst S13, 0.1.40**)

An insert is cheap; what it costs you is the materialized queries over its table, which are brought
up to date with every commit. Size for the queries, not for the insert.

Measured on the reference benchmark — four cores, insert-many into a trade table in batches of 2,000,
nine queries over it (six aggregates, a latest-per-key, two top-Ns over an aggregate's result):

| Offered rate | Held | CPU per million rows | Query lag / staleness p99 |
|---|---|---|---|
| 10,000 rows/s | yes | ~80 CPU-s | < 0.1 s |
| 50,000 rows/s | in one of two runs (~40,000 rows/s achieved otherwise) | 67–73 CPU-s | ~0.1 s |

The 50,000 rows/s row is **ColumnarMerge S11 / S11b (0.2.0)**; before it, the same rate was accepted while the
queries fell ~34 s behind during the burst. (**WorkloadCore S09, 0.3.0**) Both rows were measured with the insert maintaining its queries
inside its own commit, which is removed (next bullet).

- **The queries follow the insert, off its commit (**WorkloadCore S09, 0.3.0**).** An insert hands its change batch to its
  queries' maintainers at the commit and returns; they apply it in the background, so right after an insert its
  queries may be a moment behind (read with its consistency token to wait for them). A rate above what the queries
  can keep up with shows up as lag and as a maintenance backlog charged on the memory budget; past the backlog's
  bound (64 MiB an update lane) a query is marked stale and rebuilt. In 0.2.0 (**ColumnarMerge S11**) an insert
  maintained its table's aggregates and latest / first-per-key queries inside its own commit: they were current when
  it returned, and a rate above what the writer plus its queries could do showed up as a lower achieved rate. Watch
  `stalenessMs` on `GET /api/databases/{db}/materialized-queries/{name}` — how old the oldest change the query does
  not yet reflect is (**ColumnarMerge S01, 0.2.0**); `currentLagMs` is how long it has been behind without a
  break, which under a steady stream grows however promptly each commit is applied.
- **Batch.** 1,000–5,000 rows per call. Each commit is maintained as one batch per query, so small
  commits pay the per-commit cost many times over.
- **Fewer, narrower queries are cheaper than a bigger machine.** Cost is per query per commit; a query
  nobody reads still costs its share.
- **A load, not a stream, is better done as a bulk load.** Bulk loads fold their rows into the queries
  in one pass (see [bulk load](bulk-load.md)); at the same four cores that is ~50k
  rows/s end to end *with the queries current*. (**WorkloadCore S10, 0.3.0**) An `Auto` load's queries are brought
  current by the table's pass, started at the commit — the load itself does no materialized-query work while it
  streams — and `:commit` waits for them up to `mqWaitMs` (30 s by default in 0.3.0; **no wait — `0` — by default from the
  0.4.0**, LoadSpeed M.2); in 0.2.0 (**ColumnarCore S12**) the load
  folded them while it wrote its segments and returned with them written. A query the pass cannot fold or replay is
  rebuilt by a background job after the pass (**WorkloadCore S17, 0.3.0**).
- A table keyed by an increasing id (an `autoIncrement` column, a sequence) no longer pays a
  uniqueness probe per stored segment per row: since BatchFirst S13 a batch's key range is checked
  against each segment once. (**ColumnarMerge S02, 0.2.0**) An id the engine allocates is not
  probed at all: it is unique by construction.

### Auto-increment ids on time series (**ColumnarMerge S02, 0.2.0**)

An `autoIncrement` id costs almost nothing on write: ids are allocated as one range per batch and
stored delta-bit-packed, about 2 bits a row. On a bulk load of column batches it is written as a column;
before this train it cost ~0.7–1 CPU-second per million rows. It is still a column: it takes storage and
a primary-key index, and on a time series it is rarely what anyone reads by. **Where the data has a
natural key — `(series, time)` — prefer it as the primary key.** Keep the id where you need one (many
setups default to it; it is fully supported).

An **explicit** value in an `autoIncrement` column now moves the column's counter before it is stored,
so the engine never allocates it again (an explicit `100` followed by an automatic id gives `101`). An
explicit value at or below the counter — reusing a freed id — makes that table's automatic inserts
probe for uniqueness again until the next restart.

### The key map: RAM for keyed writes (**ColumnarMerge S05, 0.2.0**)

A table with a primary key and `pkUniqueness: Strict` (the default) keeps its keys in memory across every
tier, so an insert, upsert or materialized-query update learns whether a key exists without reading a
segment. Budget **60–110 bytes per key** of the table's cold data — about 60 when the map's dictionary is full, up to
~110 right after it doubles (1 million keys ≈ 60–110 MB; the write buffer and hot segments were already covered).
The map is charged what it actually holds, its dictionary's capacity included (**WorkloadCore, 0.3.0**; it was charged a
flat 64 bytes per key, which a heap census measured at 84 on a working load). (**MemExact, next train**) The map is pool pages now
(about 60–100 bytes per key, exact: see [the budget follows the cgroup](#the-budget-follows-the-cgroup-memexact-next-train), "the key maps and the key cache are on pages", above), not a dictionary. The memory comes from the same governed budget as the rest
of the key index, and more RAM means more tables answered from memory: when the governor refuses, a table
simply keeps checking keys by reading its segments — correct, and slower — and `keyMapResident: false` on
`GET /api/databases/{db}/tables` says so. The map is rebuilt in the background after a restart; nothing is stored on disk.

The map is also memory the server takes back when something else needs it (**WorkloadCore, 0.3.0**): under
pressure it evicts the map's partitions — one per cold segment — **least recently used first, across every table of the
database**, after the page cache, bloom filters and metadata and before demoting hot segments (which writes data); a
background load stops when that happens rather than evict what it has just loaded. A key in an evicted segment
is checked by reading that segment, as before the map covered it, and the next check schedules the segment's partition to
load again; `keyMapResident` reads `false` meanwhile. An upsert or a materialized-query update that meets one decodes the
segment's key columns and covers it before it writes — a one-off cost per segment, much less than checking key by key.
The old limit that stopped a map growing once key maps and resident query state held 40 % of the database's budget is
gone: what bounds the map is the memory budget itself.

(**MqConverge, next train**; replaced by the pages above in **MemExact, next train**, which grow a page at a time and leave nothing
to pay for twice) **A map's growth is paid for before it happens.** When loading a segment's keys makes the map's
dictionaries grow, they hold their old arrays and their new ones at once until the next collection; the load now asks the governor
for both before it allocates anything, grows each dictionary once to the size it needs, and gives the old arrays' share back when
it is done. For that moment a load needs room for the dictionaries it grows at about **one and a half times their new size** (a
dictionary doubles, so its old arrays are half the new ones), not only the size after it; refused, it adds nothing and the segment is checked by reading it, as before. A load made by background
work — a materialized-query rebuild writing its result, a demotion, the background load after a restart or a keyed read — is
admitted only below the heap's measured line, as other maintenance is ([below](#what-happens-when-the-gc-heap-gets-tight)); a client's
own write keeps the floored room.

### Declared decimals are half the size (**ColumnarCore S13, 0.2.0**)

A `Decimal(p,s)` column (`"precision"` / `"scale"`, p ≤ 18 — see the [schema guide](schema.md)) is a scaled 64-bit integer: 8 bytes
in memory, and encoded like an `Int64` in segments — frame-of-reference or delta bit-packing chosen per 2,048-row vector
(**ColumnarRead, 0.3.0**) (a price column of cents typically takes 2–3 bytes per value on disk). Declare prices, amounts and rates
that have a fixed number of places this way.

(**LoadSpeed S13, 0.4.0**) It is the only decimal: the undeclared 16-byte `Decimal` is retired and refused. A decimal with p ≤ 18
travels as 8 bytes a value in a column-batch frame and loads without a per-value allocation: a bulk load's decimal column takes as
much of the ingest buffer as an `Int64` column.

#### A wide decimal costs 16 bytes a value {#wide-decimals}

A `Decimal(p,s)` column with **19 ≤ p ≤ 38** is a scaled 128-bit integer. The 8-byte rule above holds only
for p ≤ 18; a column pays the width only when it declares the digits.

| Where a wide decimal value sits | Bytes |
|---|---|
| the write buffer, the WAL, the snapshot, a hot segment | **16** a value |
| a column-batch frame | a `scale` byte, then **16** a row (frame kind 10) |
| a cold page | what its values need: a 2,048-row vector whose every value fits 64 bits is stored narrow, exactly as an `Int64` vector of the same values would be (plus one mode byte), and a vector with one value past 64 bits is stored plain at 16 bytes a value. A `Decimal(38,4)` of prices and notionals is narrow in practice |

Size memory for 16 bytes a value; size disk for what the values need. A decimal that a query **computes** (`a * b`, `round`, a
decimal `sum`, …) is `Decimal(38, s)` whatever it was computed from, so it travels as kind 10. It is stored only in a materialized
query's result: a `sum` over a decimal column is a `Decimal(38,s)` result column (and its `_sum_x` state), 16 bytes a value in the
tiers above where it was 8 for a `Decimal(18,s)` source. A wide decimal column cannot be a primary-key, unique, cluster or
partition column; see [Schema](schema.md#decimalps-a-decimal-stored-as-a-scaled-integer-columnarcore-s13-020).

### Array columns: what a value costs (**BL-035, 0.9.0**) {#array-columns-what-a-value-costs}

(**BL-035, 0.9.0**) An [array column](array-columns.md) stores each value's elements as they are, in the tiers that hold
rows, and compresses them only on disk.

**In memory** (the write buffer, the hot tier, a materialized result that carries the column, the WAL's buffer) a value costs
its **raw payload plus 32 bytes**, and a null costs 8:

| Cell | Bytes charged to the memory budget |
|---|---|
| a null (**BL-035, 0.9.0**) | 8 |
| `Double[]`, `Int64[]` of *n* elements (**BL-035, 0.9.0**) | 8 + 24 + 8*n* |
| `Float32[]`, `Int32[]` of *n* (**BL-035, 0.9.0**) | 8 + 24 + 4*n* |
| `Byte[]` of *n* (**BL-035, 0.9.0**) | 8 + 24 + *n* |
| `String[]` of *n* elements, *u* bytes of UTF-8 in all (**BL-035, 0.9.0**) | 8 + 24 + 4 + 4*n* + *u* |

There is no validity bitmap and no compression in these tiers: **size memory for the raw bytes.** A row of ten array cells costs
their raw bytes plus 320. A curve table whose rows hold about 6.9 KB of arrays (the reference workload below) charges about
7.2 KB a row, so 100,000 such rows resident are about 720 MB of the hot budget. A read's memory budget counts the payload bytes
too, so a query that selects a wide array column from many rows asks for as much as the rows weigh.

**On disk** (cold segments) the elements are encoded per page, and the engine chooses the encoding; nothing is configurable
(an array column takes `Auto`). The ceiling is the raw bytes plus a few bytes per 2,048 elements for data that does not
compress (random full-precision `Float32` values store at 1.00 × their bytes). What compresses is data that repeats or moves
little from one row to the next: the same curve a second later, a grid or an id list that is constant per series, values rounded
to a few decimals, small integers and bytes.

Measured on the reference workload — *measured on `d03-aouda-kb`, 2026-10-29, on the seeded reference generator
(`ReferenceCurveGenerator`, seed 2026: 6 curves, one row per curve per second for 600 s = 3,600 rows of 15 columns, 6,925 raw bytes
a row: 6,900 of array elements, 25 of scalars), stored cold and merged* — the table takes **3,171 bytes a row, 0.458 × the raw row**, and
**0.453 × the same rows stored as base64 `String` columns** (7,003 bytes a row), the way a table without array columns would
hold them:

| Column (kind) | Bytes a row on disk | The same as base64 `String` |
|---|---|---|
| `Fwd3m`, 200 `Double`, a smooth forward curve (**BL-035, 0.9.0**) | 989.9 | 2,140.3 |
| `Basis36`, 150 `Double` (**BL-035, 0.9.0**) | 925.1 | 1,604.3 |
| `FitModel`, 100 `Double` (**BL-035, 0.9.0**) | 498.8 | 1,072.3 |
| `FitMarket`, 100 `Double` rounded to 1e-6 (**BL-035, 0.9.0**) | 121.7 | 1,072.3 |
| `StubDf`, 50 `Double` (**BL-035, 0.9.0**) | 219.0 | 540.3 |
| `FitDistanceBp`, 100 `Float32` (**BL-035, 0.9.0**) | 400.3 | 540.3 |
| `NodeDays`, `FitIds` (`Int32[]`), `FitBandBp` (`Float32[]`), `FitGrade` (`Byte[]`), constant or tiny (**BL-035, 0.9.0**) | 5.0 · 3.1 · 1.9 · 1.0 | 11.4 · 6.1 · 6.1 · 1.4 |

These are the numbers of one generator's data. Your arrays compress as well as they resemble it, and not better than their raw
size by more than the repetition they hold.

**A cold page is cut by bytes as well as rows.** A table with an array column ends a page before the row that would take any array
column past 1 MiB of array payload (a constant, not a setting), otherwise at 8,192 rows, and every column of the table is cut at
the same rows. A column of 400-element `Double[]` values (3.2 KB each) gets pages of about 300 rows; a numeric value is at most 512 KiB, so the largest fit two a page, and a `String[]` of about 1 MiB holds one value a page; and a table whose arrays are small keeps the 8,192-row pages. Wide array rows make short pages for every column of the table.

**Retention and merges** treat an array table like any other: retention drops whole segments, and a compaction or merge carries
the values bit for bit.

## The buffering thresholds are one formula in every deployment (**WorkloadCore S17, 0.3.0**)

A server's buffering is sized by the same formulas on every host:

| Threshold | Formula |
|---|---|
| `T15` — the transient pool | `clamp(0.04 × governed, 4 MB, T9)` |
| `T16` — a table's flush trigger | `clamp(T11 / max(n, 4), min(1 MB, T11 / n), 64 MB)` |
| `T18` — a table's hot budget | `clamp(T10 / max(n, 4), min(8 MB, T10 / n), 1 GB)` |

`n` is the number of tables sharing the budget, `T9` the target RAM (90 % of the governed budget), `T10` the hot ceiling
(45 %) and `T11` the write buffer's ceiling (15 %).

Until this change Aouda measured its own headroom — the governed budget over a decayed maximum of the process's resident
set — and moved between three **resource modes**, `Constrained`, `Balanced` and `Abundant`; `Abundant` raised the transient
pool to 15 % of the governed budget, the flush trigger's ceiling to 1 GB and a table's hot budget's to 16 GB. That
second, host-driven sizing is **deleted**: the grants work asks for and the memory broker's weights size memory now (see
*Memory is granted before work starts* below), and a host with headroom no longer gets larger buffers. Gone from `GET /api/server/memory` with it: `resourceMode`, `headroomRatio`, `resourceModeTransitions` and the
whole `headroom` block; from the `memory` health component's details: `resourceMode`, `headroomRatio`,
`headroomGovernedBytes`, `workingSetHighWaterBytes` and `workingSetSource`; and the `Aouda:Memory:ResourceMode` key, which
pinned the mode. A dashboard or alert reading any of them reads nothing now.

🔎 **What to read instead**, when the server seems to have more room than it is using: `reservedBytes` and `ledgerBytes`
(what the ledger holds), `managedHeapBytes` and `untrackedHeadroomBytes` (the live heap, and what of it the ledger does not
hold), `rssBytes`, and `grants` (what is waiting for memory).

## Where the budget itself came from (**BL-611, 0.1.37**)

`GET /api/server/memory` now carries a `budgetDerivation` block recording how `MaxTotalRamBytes` was
arrived at: `source`, `isCgroupBounded`, the `fractionApplied`, both host readings, whether the
availability clamp bound, and a one-sentence `explanation`. The same facts appear in the `memory`
health component's `details`.

⚠️ **`availabilityClampBound: true` is the one worth alerting on.** It means the budget was
decided by what happened to be free at the instant the process started — a moving measurement —
rather than by a grant. Aouda says so once, in a startup warning; the block is how you check it on a
server whose startup logs have long since rotated. The remedy is a container memory limit, after
which Aouda derives **70 % of a number nobody else can spend** instead of 40 % of a machine it
shares.

⚠️ **Nothing re-derives the budget.** `derivedAtUtc` is always startup. On an unbounded host that
means the ceiling is fixed from a reading that has since moved; restart to re-derive it.

⚠️ **A grant is a deployment requirement for `BackPressure`** (**WorkloadCore, 0.3.0**; ADR 0060 `D-6`). Production
enforcement needs either a container memory limit or `Aouda:Memory:MaxTotalRamBytes`. Without one, the budget is the
boot's sample — `min(0.40 × total, 0.70 × available)` — **every boot logs one warning** saying so and naming both remedies,
and nothing is remembered across boots: a restart while a neighbour is busy can derive a smaller budget. That is the honest
consequence of running without a grant, and the warning is there so it is not a hidden one. An over-committed host stays a
refusal inside Aouda rather than a kernel OOM kill. `Advisory` enforcement (embedded, `aouda dev`) enforces nothing and does
not warn.

(**BL-784, 0.3.0**) **A runtime shrink checks the live heap first.** A shrink is refused when its heap limit would put
the live heap above 85 % of it, and a shrink that cannot drain within 10 minutes is rejected and the budget restored. Before,
such a shrink stayed `Pending` for ever.
(**MqConverge, next train**) At its end, after the drain, a shrink is also rejected when the new heap limit would leave less
than the GC's working room above what the runtime counts (above: three regions a GC heap, plus 16 MiB, above what the GC has
committed and 1/64 of it for the runtime's bookkeeping; before, only a limit below committed was rejected), and the budget is restored: the rejection gives the reason and the committed bytes.
(**MqConverge, next train**) While a shrink drains, the server forces at most one compacting collection a minute (it forced one
a second), never with less than the GC's working room free below the heap limit still in force. Its end waits for the memory
budget's reservations to fit the new budget **and** for the GC's committed heap to leave its working room below the new heap limit
(the rule above), whichever collection brings it there — the next one the server may force, or the GC's own. A shrink that still
does not fit at its 10 minutes is rejected with that reason and the budget restored.

(**BL-783, 0.3.0**) The bloom-index cache shows in `bloomFilterBytes`, counts in the database's usage, and its size scales
with the budget.

⚠️ **If you resize `MaxTotalRamBytes` at runtime, the block keeps describing startup.** That is
deliberate — you chose the new number, so there is no host derivation to record — but it means
`effectiveBytes` (the startup decision) and `currentEffectiveBytes` (the budget running now) can
differ. `isStillInForce` is `false` when they do, and the `explanation` says `Superseded:`. Gate any
alert on `availabilityClampBound` behind `isStillInForce`, or you will keep alerting on how a
budget was sized before you replaced it.

## Is the hot tier filling faster than it empties?

`GET /api/server/memory` reports two rates, per database and for the process as a whole:

| Field | What it is |
|---|---|
| `hotArrivalBytesPerSecond` | resident hot bytes being **created** — flushes, promotions, segment loads |
| `hotDrainBytesPerSecond` | resident hot bytes being **released** by hot→cold demotion |
| `hotDrainLatencyP50Ms` / `hotDrainLatencyP90Ms` | how long a demotion takes |
| `hotDrainAttempted` / `hotDrainSucceeded` | demotions that spent real work, and the ones that freed a segment |
| `hotDrainStalled` | the drain **tried and failed** in the last sampling interval |

Both rates are exponentially weighted with a 30-second half-life, sampled on the server's existing
five-second evaluation tick. `totalHotBytesAdmitted` and `totalHotBytesDrained` are the monotonic
totals behind them.

**The number to watch is the difference.** A level — how many hot bytes are resident right now —
cannot distinguish a tier that is full and stable from one that is filling. Sustained
`hotArrivalBytesPerSecond` above `hotDrainBytesPerSecond` says the hot tier is being filled faster
than it empties, and says it while there is still headroom to act in.

⚠️ **`hotDrainBytesPerSecond == 0` is not a problem on its own.** A server with nothing to demote
drains nothing, which is the healthy resting state. The condition worth alerting on is
`hotDrainStalled`: the engine attempted demotions across the interval and none of them released a
segment. The two readings look similar and have opposite remedies, which is why they are separate
fields rather than one.

(**MqConverge, next train**) A demotion can also **stand down for a moment** without counting as an attempt. When a write
into a table — a materialized query's apply into its result, or a keyed upsert — has just had a round of key placement undone
by a demotion of that same table's hot segments, each of its later rounds holds that table's demotions until the round commits
(one round of key placement: usually under a second, longer for a large batch over many cold segments). The broker and the sweep
skip the table meanwhile and demote elsewhere; a stood-down segment is asked again at the next release or sweep. Without the hold, a broker that was demoting
a result's hot tier one segment at a time could undo every round, and the apply then wrote its rows one at a time (minutes
for a few thousand rows with disk sync on). A demotion you ask for (`POST …/tables/{name}:demote`) and an emergency one are
never held. (**MqConverge, next train**) Nor does the broker undo a round by releasing the table's in-memory key index for its hot
segments while the round runs, which it does at a small budget: the round reads those segments' keys from memory as it commits
and still places every new key, where before every key the index had vouched for went back, and after four such rounds the rest
was written one row at a time. A key one of those segments already holds still goes round again, as it always did.

## What happens when the hot tier fills

Aouda answers hot-tier pressure in cost order, and **the first answer costs the writer nothing**.

| Rung | What it does | Cost to the writer | Default | Key |
|---|---|---|---|---|
| ~~**0 — drain harder**~~ | (**WorkloadCore S17, 0.3.0**) **Removed** — see below | — | — | ~~`Aouda:Memory:HotDrainAccelerationEnabled`~~ |
| **0.5 — seal cold** | The flush writes a cold segment instead of a hot one | A read of those rows comes from disk | **on** (always) | — (`Aouda:Memory:HotAdmissionEnabled` is removed) |
| **1 — pace the writer** | (**WorkloadCore S16, 0.3.0**) The ingest stall curve: hot bytes past 80 % of the ceiling are one of its debts | Latency, bounded (≤ 10 s a write; never for a write of 64 KiB or less) | **on**, inert below 80 % | `Aouda:Memory:HotPacingWaterMark` |
| **2 — refuse** | Typed retryable `503` with `Retry-After` | The write fails and must be retried | **on** | — |
| **3 — break a pin** | Demotes a `HotOnly` table's segments anyway | Only if you asked for it | per table | `residency.hotOnlyBackstop` |

Each rung is tried before the one below it, and a rung that is off is skipped rather than substituted
for. (Rung 1 can no longer be turned off (**WorkloadCore S16, 0.3.0**); it is inert below its line.)

(**WorkloadCore S17, 0.3.0**) **Rung 0, drain acceleration, is deleted.** Above 60 % of a database's hot ceiling
(`T42`) it ran the hot/cold maintenance sweep up to four times as often and demoted to a lower per-table target. The hot
tier is now drained by two things only: the **memory broker**, which demotes hot segments when the database's ledger, the
process's, or the live heap is over its line, and the **demotion sweep** at its plain interval. What slows a writer while
the tier is filling is rung 1's `hot` signal, from `HotPacingWaterMark` (`T43`, 80 %). Its keys
`Aouda:Memory:HotDrainAccelerationEnabled` and `Aouda:Memory:HotDrainAccelerationWaterMark`, and the
`hotDrainAccelerationSweeps` / `hotDrainAccelerationDemotions` counters, are gone; a server still configured with either
key logs a warning for it at boot (see [Defaults Reference](defaults-reference.md#hot-tier-and-ingest-admission)). The
pair to watch is still `hotArrivalBytesPerSecond` against `hotDrainBytesPerSecond`, and `hotDrainStalled`.

## Where flushed rows go

A flush writes **one** representation — hot or cold — and decides which at flush time.

| Table policy | What a flush writes |
|---|---|
| `ColdPreferred` | **Always cold.** No hot segment is ever created, at any ceiling. |
| `Auto` (the default) | Hot while the tier has room; **cold when it does not**. |
| `HotOnly` | **Always hot.** A declared pin is never re-routed behind your back; `residency.hotOnlyBackstop` governs what happens when it cannot be honoured. |

⚠️ **`ColdPreferred` now does what its name says.** Until this release the flush built a hot segment
regardless of the policy and left a background sweep to undo it, so choosing `ColdPreferred` on a
small host bought a *deferred* cost rather than an avoided one. If you set it on archival tables
because the sizing guidance told you to, that advice is now true.

**A flush is never refused.** Under pressure it changes representation; it does not decline, because
the flush is what empties the write buffer and declining it would turn a memory problem into a
durability one.

**The trade, stated plainly:** rows that flush cold are on disk rather than in RAM, so the first read
of very recent data may be slower. The page cache is the tier for exactly that, and the condition
only arises when the alternative was approaching the hot ceiling.

**A pass over cold data asks the operating system to read ahead** (**LoadScan, 0.5.0**). When a read
goes through every row group of a cold segment — a full GROUP BY, an export, a predicate's own column —
the server tells the OS, before it starts, which pages of each column file it will read next
(`posix_fadvise(WILLNEED)` on Linux), for this segment and the next one, so the disk reads overlap the
decode instead of waiting one page at a time. A read that selects a few rows does not read its other
columns ahead. Pages the server's own page cache holds, and ranges the OS already holds, are skipped. What
the OS reads ahead lands in its file cache — the host's, or the container's, which a cgroup memory limit
counts like any file read and reclaims under pressure; it is not part of `MaxTotalRamBytes`. Measured with
nothing in any cache, on 1 M trades: a full GROUP BY 38 → 32 ms, an export of every row 8–38 % faster; at
100 M trades a two-hour range over every segment 11–23 % faster. With the data already in a cache it changes
nothing.

**A read larger than the page cache keeps half of it** (**Lead S10, 0.6.0**). Each read plans the cold pages
it will touch before it reads them. If they fit in the database's page cache (`T12`), every page it reads is kept,
as before. If they do not — a full pass over a table many times the cache, such as a GROUP BY over 100 M rows —
the read keeps pages until it **holds** half the cache and reads the rest into buffers it hands back as soon as
each page is decoded (half counted in the cache's own unit — the slot or pool page each cached page occupies — **MemExact, next train**). The pages it finds already cached count toward that half (**Lead S22a, 0.6.0**), so
repeating the read hits the half its first run kept and keeps nothing more; the other half keeps what other reads
had. An export streamed as column-batch frames (a `/query` with no page that asks for frames with `Accept`) is one
read for this rule, however many batches the server scans it in (**Lead S22a, 0.6.0**: before, each batch counted as a read
of its own and always fitted, so an export of a large table cycled every page it read through the cache). The
server no longer allocates a new array for every page of such a read, which the garbage collector then had to hold
and collect and which showed as resident memory well above the cache's size: at 100 M rows a full export now
allocates about 0.4 GB a call (it was 1 GB), and a server that loads 100 M rows and reads them back peaks at about
0.7 GB of resident memory (it was 2 GB). A read that fits behaves as before.
The answers are the same either way.

Promotions and restart-time segment loads ask the same question. A promotion that would not fit is
simply not made — the rows are already readable from cold, so nothing is lost but the speed-up.

**Every published segment is on disk before it is visible** (**BL-771, 0.3.0**). A flush, a coalesce, a demotion and a
bulk-load segment fsync their files and directory entries before the catalog names them, so a power loss cannot leave the
catalog naming a segment whose pages were never written. That costs each flush the device's fsync time: on d03's virtual
disk, a few milliseconds per hot flush and up to tens of milliseconds per cold one. A DELETE or UPDATE that marks rows in a
segment adds one fsync of a small mask file. Inserts are unaffected. On a slow or network-backed volume this is the cost to
watch: `SegmentPublishFsyncMicros` in the engine's counters is the total.

An eager open (an embedded engine opened with lazy residency off; a server always opens lazily) that finds the hot tier too small for a Hot segment now **demotes** that segment to a
cold copy; it used to leave the table unreadable until a restart. A `HotOnly` table is exempt and keeps the old behaviour,
with a warning. (**BL-767, 0.3.0**)

`Aouda:Memory:FlushAlwaysHotFirst` and `Aouda:Memory:HotAdmissionEnabled`, which made every flush build a hot segment first or stop
consulting the ceiling, are removed; a configuration that still sets one gets a start-up warning that
nothing reads it.

### Bulk loads into graph and vector tables

`Aouda:BulkLoad:Temperature` now defaults to `ColdDirect`: an edge-table bulk load writes cold
only (**Freeze-1, next train**: a table with a vector column loads as any tabular table; its separate vector segments, which this setting also
covered, are gone). Previously edge and vector loads built a hot segment for every segment written, without consulting the hot
ceiling — one of the ways a large historical load could fill RAM. Set `HotAndCold` to restore the
previous behaviour; the bytes are still checked against the ceiling. A load's hot copies take hot-tier memory
from the moment each segment is written, not from the commit, and a load that fails gives them back
(**MemExact, next train**).

🔎 Ordinary **tabular** bulk loads were always cold-only and are unaffected.

## Debt slows the writer: the ingest stall curve (**WorkloadCore S16, 0.3.0**)

Four kinds of **debt** can build up behind a fast writer, and each used to be answered on its own or
not at all. Each database now has **one stall curve** fed by all four, each with a soft and a hard line:

| Debt | Soft line | Hard line | What lies past the hard line |
|---|---|---|---|
| **WAL fill** — the database's log on disk | 70 % of `MaxWalBytes` (a checkpoint is forced) | 95 % | source writes refused, `WAL_CAPACITY_EXCEEDED` (a result's maintenance is admitted to 100 %) |
| **Maintenance lag** — the fullest materialized-query maintenance lane's backlog | half the backlog bound (32 MiB) | the bound (64 MiB) | a query marked behind, rebuilt from its source |
| **Flush debt** — the write buffer's unflushed bytes | `T11` (15 % of the database's budget) | 2 × `T11` | the memory budget's queue |
| **Hot bytes** — the hot tier | 80 % of the hot ceiling (`HotPacingWaterMark`) | the ceiling | flushes seal cold |

Below every soft line **nothing is paced**: the curve does not compute a rate there. Past one, client
writes — inserts, upserts, and each batch of a bulk load's `:append` — are admitted
through a per-database token bucket whose rate starts at the writer's own recent rate and falls toward
zero as the worst debt approaches its hard line (never below what would carry the debt from soft to
hard line over `Aouda:Memory:IngestStallHorizon`, 60 s). Ingest then settles at the rate the debt
drains, between the lines, instead of running into the refusal or the rebuild behind the hard line.

- **The wait happens before the write takes any lock**, so a paced write never holds up another writer
  of the same table. (The WAL's old 85 % throttle was a fixed delay *inside* the commit.)
- **One write waits at most 10 s** and is never refused by the curve.
- **An `UPDATE` or `DELETE` is not paced** (**WorkloadCore group 5 review, 0.3.0**) — the curve does not see a statement's size before
  it scans, so a very large update still runs into the WAL's refusal line rather than slowing (BL-904).
- **A write of 64 KiB or less is never paced** — the small writes and auth requests the held reserve
  keeps admitted.
- **Every batch of a bulk load's `:append` is paced whatever its size** (**WorkloadCore group 5 review, 0.3.0**): the 64 KiB exemption is
  for single small writes, and a load sent as small frames was never slowed.
- **Maintenance, flushes and rebuilds are never paced**: they are what clears the debt.

`GET /api/server/memory` shows each database's curve under `ingestStall`: `engaged`, `pressure` (0 below
every soft line, 1 at a hard line), `binding` (which debt), `rateBytesPerSecond`, `waits`, `waitedMs`,
and every signal with its `value`, `soft` and `hard`. A curve that stays engaged on `wal` means the log
is not being freed — look at the slots holding it; on `maintenance`, materialized queries are not keeping
up with ingest; on `hot`, the drain (`hotDrainStalled`, `hotDrainLatencyP90Ms`).

Removed with it: `Aouda:Memory:HotPacingEnabled` and the hot-only pacer it switched, its "Hot ingest rate
exceeded" refusal, and a bulk load's fixed 10 ms pause per 10,000 rows under heap pressure.

### The WAL's cap follows the disk and the workload (**BL-787, 0.3.0**)

The WAL-fill debt above is measured against `MaxWalBytes` (`T23`), and its rungs are fractions of it: `T25` = 0.70 (a
checkpoint is forced, and the stall curve starts slowing writers), `T26` = 0.85 (retention runs now), `T27` = 0.95 (**source
writes** are refused, `503 WAL_CAPACITY_EXCEEDED`; a materialized result's own maintenance is still admitted up to `MaxWalBytes`, so a
result that is behind catches up and releases its WAL instead of pinning it — at `MaxWalBytes` everything is refused but the
frames an open needs, below). A schema change (a create, an added or altered column, a policy) is refused at `T27` the same way, before
anything of it changes (it was saved in the catalog and then refused by the log). A **definition** change —
a materialized query's create or coalescing window, a named query's or named mutation's create, change, freshness budget,
deprecation or drop — is one small frame and is admitted up to `MaxWalBytes`, as a result's maintenance is, so a materialized query
created under a full WAL exists and its build waits for room. At `MaxWalBytes` it is refused before
anything of it changes. A materialized query's drop also drops its result table, a schema change, and is refused at `T27`. The cap is not configurable; it is derived:

- **At open:** a tenth of the volume's free space, at least `min(256 MB, free / 4)` and at most 4 GiB. The volume is the one the
  database's directory is on — a data directory on its own mount (a container's volume) reads that mount's free space ( on Linux it read the free space of `/`, so a small data volume got a cap the disk could not hold and a large one a cap too
  small).
- **After a reclaim** (at most once a minute): the larger of that bootstrap — now over the free space **plus the WAL's own
  files** — and **twice the largest working set** the log has held when retention reclaimed it, never more than half that
  space. A change of more than 5 % is applied, with `T25`–`T27`, and logged. The segment size (`T24`) and the slot keep
  (`MaxSlotWalKeepBytes`, `T28`) stay as they were opened.

The basis: in steady state the log grows by what is appended between two reclaims. A working set above `T25` forces a
checkpoint every cycle, and one near `T27` refuses writes every cycle **with the disk free** (a lab ran 2 h 52 min of refused
commits with 86 GB free behind a fixed 4 GiB cap). Twice the working set keeps it at half the cap, below `T25`; the half-of-the-
volume ceiling leaves the rest of the disk to the tables. Before, the cap was computed once at open, a tenth of the free disk
up to 4 GiB.

**What frees the log** (**Freeze-1, next train**). A table's log floor, the lowest position its buffered rows still need, moves
after every flush to the floor of the rows the flush left; an `unlogged` table's rows have no frame in the log and hold none. It used to move only when a flush left the buffer empty with no write
in flight, so writers that never paused held the whole log at their first frame: the log reached `T27` and every write was
refused for good, with the rows long flushed. A flush that moves a floor writes a checkpoint, and the `system` slot, retention's
delete boundary, follows each checkpoint's redo start (it used to trail it by one flush): once the rows are flushed, the log is
reclaimed without another write. And a database whose log is at `T27`, or past `MaxWalBytes`, opens: the frames an open needs
(its epoch, and the frames that close a transaction a crash cut off inside its commit and a bulk-load job the log left open) are
admitted at any size, and nothing else is admitted with them; the open then reclaims its log by itself. Before, a restart of such a database failed its open and quarantined it, reads included, and `unquarantine` failed
the same way.

**The ladder is in the server log** — one line per crossing, in each direction, never one per write:

```
[WAL] Crossed T25 upward: 2,912 MiB on disk of MaxWalBytes 4,096 MiB (T25 2,867 MiB, T26 3,482 MiB, T27 3,891 MiB). A checkpoint is forced; the ingest stall curve starts slowing writers.
[WAL] Crossed T26 upward: … Retention runs now.
[WAL] Refusing source writes: … Each is answered 503 WAL_CAPACITY_EXCEEDED with Retry-After 12 s (reclaim rate 41.0 MiB/s); retention is running. A maintenance unit's derived writes are admitted up to MaxWalBytes (T23); a rebuild refused at this rung is deferred, not failed. …
[WAL] Accepting writes again: …, after 95 s at the refuse rung, 1,204 write(s) refused.
[WAL] Back under T25: ….
[WAL] MaxWalBytes 4,096 MiB -> 6,144 MiB: the larger of a tenth of the … MiB the WAL can use (free + its own, 256 MiB-4 GiB) and twice the largest working set at a reclaim (3,072 MiB), at most half of it. T27 (refuse) is now 5,837 MiB.
```

The upward crossings, the refuse episode and a resize are Warnings; "Back under" is Information. A refusal used to be
visible only in the HTTP answer. (The figures above are illustrative.)

### The bulk-load store: what `bulk-wal` keeps on disk (**MqConverge, next train**) {#bulk-wal}

Every `strict` bulk load, and every materialized query's build (it writes its result as bulk segments), keeps its segment files in the
database's bulk-load store, `{db}/bulk-wal/`, so that a point-in-time restore, a replica or the WAL archive can still find them. The
files are **hard links** to the table's own files, so while a segment lives they cost no disk. A `du` that reaches `bulk-wal/` first
counts the shared bytes there, but they are the tables' bytes. Only each segment's small manifest is a copy.

The store costs disk only once a segment is gone and the store still holds its files. A segment goes when a cold merge combines it,
when it or its table is dropped or truncated, when a horizon retires it, or when a rebuild replaces a result. The store releases a job's
files **once every WAL slot is past the job's closing frame**, at the next retention pass (after every checkpoint). Those slots are
the only readers of the files:

- **`system`**, which crash recovery uses. It moves when the hot tier flushes, to the oldest write still unflushed.
- **The backup slot**, at the newest backup's redo start. A point-in-time restore from that backup needs every load committed after its
  cut, so the files of loads and builds after the last backup stay until the next backup moves the slot, or until the slot is dropped
  at `MaxSlotWalKeepBytes`. The slot pins only the newest backup: a point-in-time restore from an **older** backup, to a time after a
  load the store has since released, reads the WAL archive (which shipped the load's files with its log segment), or is refused up
  front by the window rule when the archive does not hold that span. It never restores part of the way and then refuses the load.
- **Each replica's slot**, held until the replica has applied the load. A replica that joins from an image replays from the
  image's redo start, which is always past every load the store has released. A cut that would start below one is abandoned and a new
  one taken, never sent. The stream still sends the replica the log from the start of the WAL segment that holds the redo start, so
  it can meet the closing record of a load the store has released: the replica keeps that record without the load's files, because
  it never replays it, and its own store records that it does not hold them, so a point-in-time restore on the replica reads the
  archive there. The store keeps how far it has released in `bulk-wal/released-through.json`. If that file cannot be read (damage,
  or another version), a point-in-time restore treats every load as released and reads the archive. A replica's image is still cut
  in that case, because the release rule alone keeps the image's redo start past every released load, and the server logs a warning
  that names the file (**MqConverge, next train**).
- **The archive's slot**, held until the archive has shipped the WAL segment and the files with it. (**Freeze-1, next train**) An archive
  that has shipped nothing yet holds its slot where the log starts, made when the database opens, so the log it has not shipped is
  kept for it as well as the loads; it used to have no slot until its first shipment, and a segment sealed in between could be deleted
  before the archive saw it.

A branch never reads the store or its database's log: it is cut from the database as it is now, so it holds a released load's rows
in the segments it shares with the database.

Each retention pass reads only the jobs it releases. The store keeps a count of what every job names in memory (about 60 bytes a
stored file: some 16 MiB for 280,000 files), so a pass that releases one job of a thousand no longer reads the other jobs' indexes or lists every file. The first
pass after a restart reads them all once (**MqConverge, next train**).

So the store's own disk is what was merged, dropped or rebuilt within a backup's point-in-time window, a replica's lag or the archive's
lag. With none of those, it is what was replaced since the hot tier last flushed.

Before this train, a job's files went only when retention deleted the WAL segment holding its closing frame. A segment is deleted only
after it fills (64 MiB) and only once it is no longer the active one. A load's frames carry its rows by reference, so a database written
mostly by loads and builds fills its log slowly, and it kept every merged, dropped or rebuilt segment's bytes for hours (on a quiet
database, for good). Here is the Rates shape at 50 M rows (1.5 GiB, three tables at once, one commit a second, cold merges on):

| | Before this train | This train |
|---|---|---|
| Bytes only the store held after the load, the 12 builds, 16 minutes of trickle and cold merges, and the comparison's 12 dropped twin results | 227 MB (7,990 files); the WAL was 7.9 MB into its first 64 MiB segment, so nothing had been released in 32 minutes | 0 from the first flush that moved `system` past the builds, and through the 16 minutes of trickle and cold merges; at the run's end 14 MB (1,145 files) of the dropped twin results, waiting for the next flush |

## The hot tier is bounded across databases, not only within one

Each database has its own hot ceiling, derived from its share of the memory budget. **On a small
host with many databases those ceilings used to sum to more than the process could hold.**

The per-database ceiling has a 32 MB floor, so a database with a small share still gets a workable
hot tier. That floor was not capped: at a 256 MB budget with thirteen databases the per-database
ceilings summed to **416 MB against a 208 MB heap limit** — 2.7× what the runtime will commit.

Aouda now also bounds the **sum**. `processHotCeilingBytes` on `GET /api/server/memory` is that
bound, and `processHotResidentBytes` is what is resident against it. Each database is limited by
whichever is smaller: its own ceiling, or its share of the aggregate
(`processHotCeilingShareBytes`).

⚠️ **If a write is refused while your database's own share still had room, these are the fields to
read.** The process was full; your database was simply not the one holding most of it.

**A refusal names which ceiling bound it, because the two have opposite fixes.** Bound by the
database's **own** ceiling, that database wants a larger share of the budget or a faster drain. Bound
by the **process aggregate**, it is already inside its own share and is being held down by what the
other databases hold — giving it a bigger share alone would change nothing, and the fix is to reclaim
elsewhere.

🔎 **On a healthy server this changes nothing**, and that is by construction rather than by
tuning: the aggregate is the same fraction the per-database ceilings are derived from, so the two
agree exactly wherever no floor is binding. It is the small-host, many-database case — where the
floor *is* binding — that it exists for. Counter-intuitively that is the smallest deployments, not
the largest: the floor binds from three databases at 256 MB and from ninety-eight at 8 GB.

Set `Aouda:Memory:ProcessHotCeilingEnabled=false` to bound each database only by its own ceiling.

## Pinning a table in memory has a price, and you pay it

A `HotOnly` table is pinned: the engine will not demote it to make room. **That pin is now a
reservation rather than a preference**, and three things follow.

**It shrinks the elastic tier.** The hot bytes your pin holds come off the ceiling everything else
is admitted against. `pinnedHotBytes` on `GET /api/server/memory` is how much, per database.

**It is refused on its own budget.** A pinned table's writes are refused when *its own* budget is exhausted — never because another
database filled the process. Declare that budget as the hot tier's ceiling (**MemExact, next train**: it was `targetMemoryBytes`,
removed with no alias):

```json
{
  "storageTemperature": "HotOnly",
  "hotOnlyBackstop": "RefuseWrites",
  "residency": { "hot": { "ceiling": 268435456 } }
}
```

A `HotOnly` table with no ceiling still works: it declares intent without a number and is bounded by the hot tier it lives in.
`hotOnlyBackstop: "DemoteAnyway"` is unchanged — such a table yields its segments under pressure instead of refusing writes.

### Declaring residency in bytes (**MemExact, next train**)

`HotOnly` says "keep it all, if it fits". To **guarantee** bytes, declare a **pin** on a table's tier — the hot tier, its cold key map,
its key cache (`residency.hot`, `.keyMap`, `.keyCache` on `PUT …/policy` or a create's `policy`; the
[HTTP reference](../reference/http-api.md#residency-per-tier) has every member):

```json
{
  "database": "sales",
  "residency": {
    "hot":    { "pin": 268435456, "floor": "10%", "ceiling": 1073741824, "priority": 10 },
    "keyMap": { "pin": "all" }
  }
}
```

- **A pin is a reservation, admitted or refused when you declare it.** Each table's tier is an account of its own in the server's memory
  tree, and a pin of bytes is that account's minimum: charged against the database at once, whatever the tier holds yet, and never taken
  by anything else. A pin that does not fit beside every other pin and reserve is refused `409 RESIDENCY_PIN_REFUSED` with the numbers
  (the binding account, its charge, its limit), and nothing is written. The pinned bytes come off the room every other write, query and
  cache is admitted against — the price, stated up front. `"all"` keeps everything the tier holds; it reserves nothing ahead.
- **A floor and a priority order what the broker releases** under pressure, inside a cost class: every tier's bytes above its floor go
  before any below one, the lower priority first, then the oldest; the bytes between a floor and a pin go only after that; a pin's never.
- **A ceiling caps a tier**: its account's limit. Past it a hot flush seals the segment cold (an `Auto` table) and a key-map partition is
  not loaded; on the hot tier it is also the maintenance sweep's demotion target (what `targetMemoryBytes` was).
- **A whole table, and its write buffer.** `residency.table: { "pin": <bytes> }` keeps that many bytes of the table across all its tiers
  (a tier's own pin sits inside it): neither the broker's release nor the maintenance sweep's demotions take the table below it
  (**MemExact, next train**: the sweep used to keep only the hot tier's own pin). Pages a release already let go but a read still open
  holds (a demoted segment a long scan still sees) count as on their way out: the broker does not release for them again, and they do not
  count toward the table's pin. `residency.writeBuffer: { "pin": <bytes>,
  "ceiling": <bytes or "<n>%"> }` reserves room for the table's rows not yet flushed — its writes are admitted into that room first, so
  ingest into that table is not refused or kept waiting for memory while its rows fit there — and starts the table's flush when the
  buffer's exact bytes reach the ceiling (a `Mutable` table's too); a ceiling refuses no write. The write buffer is emptied by its flush,
  not released, so it takes no `"all"`, floor or priority.
- **What would keeping it cost?** `GET /api/server/memory/accounts`' `residency` shows each table's tiers with their exact bytes, the
  pin held, the state (`pinned`, `aboveFloor`, `atCeiling`, `refused`, …), the last release and what releases have taken since the
  database opened — read it before declaring a pin.

The old over-subscription check against the aggregate hot ceiling, which summed the `targetMemoryBytes` of `HotOnly` tables, is gone: the
pin's own admission is exact. A materialized query's residency is its result table's (declare it on the result's name).

## Auth databases are resident, and you size for them (**BL-614, 0.1.35**)

An **auth database is a system tier**: every table it holds except `_audit_log` is pinned `HotOnly`,
so an authenticated request never waits on disk for a credential, a role, a permission or a signing
key. This applies to the server auth database (`_serverauth`) and to every application auth database.

**Budget for it.** The resident cost is bounded by identity volume, not by data volume — users,
roles, permissions, grants, API keys, plus the live sessions and unexpired tokens. It is small on any
realistic deployment and it is **not elastic**: those bytes are charged to `pinnedHotBytes` and come
off the ceiling the rest of the hot tier is admitted against, exactly as the section above describes
for any declared pin. On a small host, an auth database with a large user table is one of the few
things that can meaningfully narrow the elastic tier.

`_audit_log` is deliberately **not** pinned. It is never read to authorize a request, it is the
fastest-growing table in the database, and it pages to disk like ordinary data.

⚠️ **The embedded engine's `EnableEmergencyDemotion` option does not reach an auth database.** (A server
has no such key: `Aouda:Memory:EnableEmergencyDemotion` is not read, and is warned about at boot as an
unknown key (**WorkloadCore S17, 0.3.0**); use a table's `hotOnlyBackstop` instead.) That switch is a
process-wide answer to heap pressure; applying it to credential tables trades an out-of-memory risk
for a cluster-wide loss of authentication, which is not a trade an operator is making knowingly when
they set it. There is no setting that turns the auth rule off. A per-table
`hotOnlyBackstop: DemoteAnyway` still overrides the pin, because that names one table explicitly.

An auth database's tables take their pins when the database is created, and every one of them is `schemaEvolution: declarative`: its temperature and retention are not changed through `PUT /api/databases/{db}/tables/{name}/policy` (`409`; neither are its schema and rows through the data routes, see [Auth databases' tables](../auth/authorization.md#auth-databases-tables)). Check a table's pin with `GET /api/databases/{db}/tables/{name}/policy`, with a statement that names the auth database. A data directory written before the pins existed is refused by the format check, not migrated ([Upgrading](upgrading.md)).

## Materialized query results live in this tier too {#mq-result-residency}

A materialized query's result is an **ordinary table** with the query's name. It is in the same hot
tier, obeys the same `storageTemperature`, is demoted and promoted by the same sweep, and is charged
against the same per-database and process-wide ceilings as the tables you declared yourself.

**With no declaration it defaults to `Auto`** — for every query type. Residency is policy, not
something inferred from the query's shape.

⚠️ **`Auto` is the right answer when you do not know; it is rarely the best one when you do.** An
`aggregate` result holds **one row per group** and a `latestPerKey` result **one row per key**, so
both grow with the source's cardinality — a measured eight-query fan-out held **2 199 815 groups**,
and per-minute candles over a few thousand instruments is an ordinary shape, not a pathological one.
A result table you never thought about is a common reason a hot tier is fuller than its owner
expects.

⚠️ **A pin here costs what any pin costs.** If you declare `HotOnly` on a result table, its bytes
come off the ceiling everything else is admitted against, the table is skipped for demotion, and its
cold segments are re-promoted — so the drain has nothing it is allowed to demote there. That is the
bargain a declared pin makes, and it is worth making deliberately on a small result and not by
accident on a large one.

🔎 **While memory allows, a result's rows stay in the write buffer longer** (**BL-910, 0.4.0**). A
result is rewritten by every load that reaches its groups, so it is not sealed at the small seal size
an append-only table is: while the database's write buffers hold less than half of the write buffer's
ceiling (`T11`, 15 % of the database's budget — below the flush-debt soft line of the
[stall curve](#debt-slows-the-writer-the-ingest-stall-curve-workloadcore-s16-030)), a result's buffer
is not sealed at the seal size or flushed on idle. It flushes at its own per-table bound (`T16`, or
the per-table row trigger), at a checkpoint, or under memory pressure — at half of `T11` and above,
the ordinary rules apply. What you see: fewer, larger result segments, and more result rows in the
write buffer between checkpoints. Nothing is pinned; the buffer's bytes are charged against the
database's budget as before.

### Declaring a temperature

`storage.storageTemperature` on the query's schema entry:

<!-- form of golden: mq-aggregate, as a declaration (no `database`) -->
```json
"materializedQueries": {
  "candles_bid_1m": {
    "spec": {
      "from": { "table": "quotes" },
      "group": {
        "by": [
          { "expr": { "type": "colRef", "col": "ticker" } },
          {
            "expr": {
              "type": "call", "fn": "dateTrunc",
              "args": [ { "type": "literal", "value": "minute" }, { "type": "colRef", "col": "time" } ]
            },
            "as": "time"
          }
        ],
        "aggregates": [ /* … */ ]
      }
    },
    "storage": { "storageTemperature": "ColdPreferred" }
  }
}
```

| Your result is… | Declare | Why |
|---|---|---|
| Large, historical, append-shaped — candles, rollups, anything keyed by a time bucket | **`ColdPreferred`** | It never creates a hot segment at all, at any ceiling. The bytes stay on disk and the page cache serves the recent end. |
| Genuinely small and read on every request — a few thousand keys at most | **`HotOnly`**, or a **`residency.hot.pin`** (**MemExact, next train**) | `HotOnly` keeps it hot, bounded by `residency.hot.ceiling` (its own budget); a pin of bytes is a reservation admitted or refused `409 RESIDENCY_PIN_REFUSED` when you declare it. |
| Somewhere in between, or you want *recent hot, historical cold* | **`Auto` + `residency.memoryRowCap`** | The sweep demotes least-recently-accessed segments first, so a row cap self-scales without your knowing the arrival rate. |

🔎 **What makes the third row work is the ordering underneath.** A time-bucketed `aggregate` result
table is clustered by its leading derived time bucket, and the sweep demotes the
least-recently-accessed segment first — so on time-ordered data that is a good proxy for *keep recent
buckets resident, send historical ones to cold*. Measured: 400 minute-buckets under a 50-row cap stay
queryable, complete and gap-free while the resident footprint stays bounded.

🔎 **`memoryRowCap` is the answer to "keep the last 24 hours hot", and it is a better one than a time
window.** A *duration* cannot be honoured without knowing the arrival rate — at 1.25 MB/s, "24 h" is
108 GB, which would have to be refused when you declared it. A *count* bound needs no such input and
self-scales across a 1 ms feed and a 1-minute candle alike.

⚠️ **`residency` is not declarable next to the query** — `storage` carries `storageTemperature` only.
Set `memoryRowCap` / `residency` (**MemExact, next train**: the tiers' pins, floors, ceilings and priorities) on the result table via
`PUT /api/databases/{db}/tables/{name}/policy`, and re-apply after a destructive schema replace.

Full treatment, including the amplification counters that say what a query costs:
[Materialized queries](materialized.md#where-a-materialized-querys-result-lives).

### A windowed result holds its window, not its history (**Horizon, 0.5.0**) {#windowed-results}

A [window](materialized.md#windows) bounds what a time-bucketed result stores at all; `storageTemperature` and a row cap still
decide where what it stores lives. Unlike the duration above, a window needs no arrival rate: it counts **groups**, and every row
that arrives in a bucket folds into that bucket's one group.

- **Groups ≈ series × buckets in `keep`**, plus at most about one time slice (a quarter of `keep`) and one horizon tick. It does not
  grow with history. On the soak's `scale` shape, minute candles over 60 days are 26.3 M groups unwindowed and **2,098,324** in
  the last seven days — what a `7d` window holds, after ten years as after one week.
- **Measured at steady state** (in process, the clock moved through several windows): **1.140 ×** the groups in `keep` for `7d`
  minute candles with day slices, **1.028 ×** for a `1d` window with hour slices — and **3.1 ×**, growing, with expiry taken out.
- **Disk:** one segment per time slice, so more, smaller segments than an unwindowed result; on the Derive-shaped runs their
  metadata was 1.37 % (`lab`) and 1.03 % (`scale`, 2 GB) of the column bytes. A slice that falls behind the horizon leaves whole,
  with nothing rewritten.
- **A rebuild folds only the window** — it reads its source from the horizon — so its grant ([§ rebuilds](materialized.md#211b-what-a-rebuild-costs-and-what-bounds-it))
  is sized by the window's groups, not the history's.
- **A read below the horizon is charged to the read's budget**, as its computed groups grow. (**MqConverge, next train**) That
  charge is everything the piece holds: the fold's fixed working memory (the batch build's few MB, its scan's decode buffers among
  them, at most a quarter of the piece's share unless the plan needs more; it spills to the database's temporary directory past that),
  the text its scan decodes beyond those buffers, as it decodes it, the groups written, and the copy the read scans, which was
  uncharged before. A part whose groups and their copy fit beside the fold's working memory in half of what the read may still grow to is folded at once; a larger one in bucket-aligned pieces, one held at a time, as a stored read holds one
  segment. A single bucket that alone outgrows the read-path ceiling is refused, as a stored read of that size is —
  `400 STATEMENT_TOO_LARGE` with no `Retry-After`; it was `503` + `Retry-After`, which no retry could satisfy. The rows the read
  gathers from its pieces are charged as they are gathered, beside the piece it holds, so a whole history that does not fit the
  read-path ceiling is refused the same way part-way through, rather than gathered uncharged until the heap ran out (200 M rows at
  1.5 GiB did). `stats.windowCompletionRows` says how many source rows the part read. Before the pieces, reading one ticker's minute-candle
  history keyset-paged 10,000 at a time needed 8.5 MB against a 512 MB server's 4 MB read ceiling, and was refused on every retry.

## Formula tables: what they cost (**ADR 0072, 0.14.0**) {#formula-tables-what-they-cost}

A [formula](formulas.md) is a value in a row of your own table, so a formula table sits in the tiers like any table: a recomputed row moves
into the hot tier as any updated row does, and leaves it like any other.

- **Cells.** At most 100 000 formula cells per database. Every formula cell has an entry in an in-memory index (its parsed formula and the
  cells it reads), built when the database opens; an input row has none.
- **Per write.** A write to a table with an Expression column is checked against the rows it writes (a formula row's value is refused
  there); after it commits, the index is updated for each written row. A write that sets a formula or changes a formula table's key is
  validated against the whole graph and serialized database-wide; an input edit is not serialized. A bulk load into a formula table takes
  it only at its `:commit`.
- **Per commit.** A commit to a row some formula reads wakes those formulas and everything downstream of them, in one pass, each once; only
  a changed value is written, as an ordinary update of that one column. There is no cost limiter.
- **A cold row.** A formula reads a value by its row's primary key, from any tier. When the row's copy is cold, or the table holds vectors,
  the read is a counted scan of that one key rather than an index probe.
- **Restart.** Every open rebuilds the index from the formula rows (a row group whose statistics show no formula is skipped) and
  recomputes every formula. At the cap — 100 000 formula cells in one table — the open took 7 s and 21 s in two runs on an 8-vCPU machine,
  the recompute after it about 5 s more. A token read waits for it.

## Memory is granted before work starts, and small writes have a reserve (**WorkloadCore S06, 0.3.0**)

Work asks for memory before it starts — at least what it needs, at most what it can use — and waits in its class's queue if it
does not fit, instead of being refused part-way. A client's insert or upsert waits at most one 10-second sampling tick, and
then is refused with a `Retry-After` that the queue estimates. `grants` on `GET /api/server/memory` shows what is waiting.
(**WorkloadCore S17, 0.3.0**) **A memory refusal's `Retry-After` is never a constant 1 s**, wherever it is raised —
a read growing past its budget, a write decided under a lock, a heap exhausted mid-request included: it is the queue's
estimate for the refused bytes at its measured service rate, or **10 s** (the memory broker's next look, `T6`) before any
rate has been measured or when the refusal carries no estimate. (**BL-956, 0.4.0**) Whichever it is, it is at most **30 s**
(it was up to 300 s): ask again then, and the next answer carries a fresh estimate.

The top **`max(32 MB, 3 %)` of the budget** (at most an eighth of it) is **held** for small writes (≤ 64 KiB) and sign-ins.
Everything else is admitted against the budget less that reserve, so a budget of 512 MB gives ordinary work 480 MB. Size for
it: on a 256 MB budget the reserve is 32 MB. (**MqConverge, next train**) A small write that the reserve admitted is counted once: while it is
held, ordinary work still has the 480 MB, and once that frees, small writes are admitted up to the whole budget. Before, its bytes
were taken off ordinary work's room twice, so up to 32 MB of the budget sat unused and a small write could be refused below it.
(**MqConverge, next train**) A small write's own memory while it runs (its key-index entry, for one) is served from the slice of the
reserve its admission holds, not from a second slice, so the reserve admits as many small writes at once as its size says: 512
writes of 64 KiB in 32 MB. Before, a write in flight could hold two slices, so the reserve admitted fewer, by the share of a
write's own memory in its admission: half as many when the two were the same size.

**A database is no longer held to its share.** Each database's ceiling is the server's budget unless you capped it (a
database budget, or `MaxMemoryShare`); its weighted share (`MemoryWeight`) decides who gives memory back first when the server
needs it — the database furthest over its share. Elastic share lending, and `Aouda:Memory:ElasticShares` /
`ElasticShareActivityWeighted`, are removed.

(**WorkloadCore S07, 0.3.0**) **The big consumers ask too.** A bulk load asks for its memory before it takes its tables'
locks and waits there (up to its lock-acquisition timeout, 30 s by default), so a load waiting for memory does not stall the
inserts into its tables. Once work is running, its next step — a load's buffer doubling, a read growing past 1 MiB, a
materialized-query build's accumulators, a deferred pass's wave — is taken only if nothing of the same or a higher class is
waiting: a load spills sooner, a build spills, a pass takes smaller waves, a read is refused with the queue's `Retry-After`.
(**MqConverge, next train**) A materialized-query build no longer grows by steps: it is a batch fold whose workers each hold a
fixed grant and write their folded state to partition files when it is full ([the batch build](materialized.md)), so it takes
no step for a waiting request to refuse.
(**BL-861, WorkloadCore S18, 0.3.0**) Two narrowings: a request waiting only because **its own database** has reached its
memory cap holds back that database alone, not the others; and a **read**, which cannot adapt to a refused step, yields only
to a waiting request of a *higher* class than its own — so an `Interactive` read that has started is not refused part-way
because an `Interactive` write queued after it. A read is still refused (503 + `Retry-After`) when its bytes do not fit.
A bulk load's segment writes take their working memory (about twice the bucket being written) from the load's memory and
run one at a time when it has no more, and a flush charges the page builders it encodes with — both used to be invisible to
the budget. Recovery after a crash waits up to 10 s for its replay window rather than quarantining the database at once.

(**WorkloadCore S09, 0.3.0**) **Materialized-query maintenance asks too** (BL-859). Each maintenance unit — a queued apply, an ingest-fed
drain (gone in **WorkloadCore S10**: a load's maintenance is its table's pass), a deferred pass — asks for its grant before it takes its queries' locks, and waits in the queue (a queued apply in the
`Streaming` class, ahead of waiting loads whose memory its backlog holds; a load's drain or pass in `Background`);
it is never refused part-way through an apply. A load's maintenance that cannot get memory within 30 s is refused before it
starts, and its queries are left behind and rebuilt. A query's update backlog (up to 64 MiB an update lane) is charged on
the budget as memory already held.

(**MqConverge, next train**) **An apply's reads are in its grant.** A queued apply's grant now covers what the apply will read, not
only its batch: the prior result rows its query reads back for the commit (one window of a result segment where a key has to be
found by a scan), and, for a top-N over another query's result, the one-off read of that result it keeps in memory. Everything the
apply reads is charged to that grant and is never refused, whatever the rest of the server holds; a read that goes past its share
of the grant — the grant less the batch and the result rows it writes back, which the apply holds too — is charged on the budget and
counted (`applies.overdrawBytes`), not refused. Applies always run in the `Streaming` class. Under a full budget an apply waits for its grant
in the queue — before it takes its query's lock, so a rebuild's publication is never stuck behind it — and is applied once there is
room, in commit order. It used to be refused when rebuilds held the read budget, which marked the query stale and started a rebuild
whose scans refused the next apply. Only a commit whose apply would need more than any grant here can hold is still marked stale and
rebuilt.

(**MqConverge, next train**) **An apply counts its own batch, not the other lanes'.** A queued apply's batch is already on the budget,
so its grant may count that batch as room. It no longer counts the other update lanes' backlogs, which only their own applies free:
one apply could be admitted past the budget by all of them. When the lanes' backlogs together fill the budget and no apply is
running, one apply at a time may still count them, so the lanes never wait for each other; while such an apply waits for the running
ones to end, the applies queued after it wait behind it, so it is not passed over for as long as other lanes have work.

(**MqConverge, next train**) **A queued batch stays on the budget until its apply holds it, and databases do not wait on each other.**
A batch past an update lane's queue (its backlog) used to leave the budget when the apply took it, before the apply's grant was
served: while that apply waited for memory — under the very pressure that filled the queue — or a query's `maxCoalesceMs` window
held the batch, it was held and counted nowhere. It is now charged until the apply's grant holds it, and it counts as that apply's
own batch. On a server with several databases, the applies' last resort above also works across them: when the databases' queued
batches together fill the server's budget and no apply is running on any of them, one apply at a time may count them all. Before,
two databases whose backlogs together filled the server could each wait for the other's applies for good.

(**MqConverge, next train**) **Applies have a reserve of their own.** Below the small-write reserve, the next
**`min(max(8 MiB, 0.5 %), 64 MiB, 1/16)` of the budget** is kept from `Background` and `Maintenance` grants and steps — a
materialized query's rebuild, a deferred pass — so rebuilds holding the room never keep an apply waiting: a queued apply that
finds no room is served its minimum from that reserve and gives it back when it is done. Everything else (reads, writes, the
other classes' grants) is admitted against the full room, as before. On a 512 MB budget the reserve is 8 MiB, on 4 GB about
20 MiB, from about 13 GB up 64 MiB. Size for it: a background grant can take at most the budget less both reserves.

(**MqConverge, next train**) **A rebuild runs in its workers' fixed grants.** A materialized query's rebuild is a batch build: its
memory is its workers' grants (each a fixed minimum, served first from the maintenance reserve), and room beyond them is taken only
when it is free. A draw that is refused cuts the worker's run there and hands it to its writer; it never fails the build or grows
past the budget, so a rebuild finishes in a small fixed memory instead of failing and starting over. Each grant also holds its
worker's scan's decode buffers (one row group of every column the build reads: about 64 KiB a column, 96 KiB a text column), taken
out of the 4 MiB before its fold's tables. When the fold's smallest tables no longer fit beside them the worker asks more than
4 MiB: a pooled build of many queries over a wide source a little more, a filter that keeps whole rows of a table of a hundred
columns about twice as much. The maintenance reserve serves a worker only its whole grant, so it serves no such worker below a
128 MiB budget and at most one from there up. The text its scan decodes, whose size no plan knows before it reads it, is charged
as it is decoded, beside the grants, and given back when the scan ends; a value repeated on many rows is counted on each. It is
charged and never refused, since a refusal there could only fail the build part-way: for a row group a worker it can take the
ledger past the budget, where the next admission sees it. Before, a build's scan charged neither its buffers (about a megabyte a
worker over a wide source) nor its text. (**MqConverge, next train**) The merge that follows a build's scan holds its partition
tables in the room its workers' grants held: the workers' own tables are released before it begins, where before they stayed
beside the merge's, up to about twice the grants. A build's result write is charged what its open segments' page buffers hold
beyond its 8 MiB floor, measured as it writes, charged and never refused, and given back as the segments are sealed: a
time-sliced result keeps a segment open for each slice it writes, about 64 KiB a column each, and all of them sat on the one 8 MiB
charge before. A restart's rebuild waits for the room its build's first worker will ask, not for the 4 MiB minimum, so a wide
build no longer starts and is refused a moment later. A first worker larger than the database may give any one request is not
waited for: the rebuild is refused as one that can never fit (the query is in `Error`, still readable, until a `:refresh` on a
larger budget succeeds), and the restart goes on to the next source's queries.

**The budget is the deployment's.** It is never lowered in-process any more: a host running short of memory, RSS above the
budget or a full heap do not shrink it (the 512 MB host-availability floor and "tightening" are gone). Give the server a
container memory limit and it derives its budget from that grant.

## A query's memory: a join spills, the other stages refuse {#query-memory}

One `/query` (a named query, a batch slot, a materialized-query read) is **one grant**: every stage of its
plan charges the same read budget, so the stages add up. A client read runs in the `Interactive` work class. What a stage does when its
next step does not fit the grant depends on the stage:

| Stage | What it holds | When its step is refused |
|---|---|---|
| a **join's build side** (and the key set of a `semi` / `anti` join) | the build input's projected key and payload columns, and the hash index over the keys. Held until the probe ends | **it spills to disk and still answers.** A join is never refused for its memory grant (only past `MaxSpillBytes`, below) |
| a `cross` join's held side | that side's columns | spills block by block; refused `400 QUERY_CROSS_JOIN_TOO_LARGE` past 10 000 000 emitted row pairs (a count of the rows the caller may read) |
| `group` | the groups seen | (**MemExact, next train**) **it spills to disk and still answers**, whatever its aggregates (below): `count`, `sum`, `avg`, `min`, `max`, `first`, `last`, `stddev`, `stddevPop`, `countDistinct`, `median`, `percentile`, `percentileDisc`, and a `pick`'s chosen rows. A single group whose `countDistinct` values or percentile values do not fit the grant on their own is refused (below): a group is not split by its key |
| `distinct` | the distinct rows seen | (**MemExact, next train**) **it spills to disk and still answers** (below) |
| `orderBy` with a page | `offset + limit` rows | refused (below) |
| the result | the page's rows | refused (below) |

**A join spills while it reads, not after.** When the build side's charge would pass what the query is granted, the join switches to a
partitioned (Grace) join: it splits the build rows into 64 partitions by the hash of the key, writes them to files, and does the
same for the probe rows; then it joins one partition pair at a time. A partition that still does not fit is split again (at most three
levels) and one key's rows that do not fit are joined block by block, the other side read past each block. A join therefore **answers
under a small grant**; the cost is disk I/O, not an error, and the answer is the one a join that never spilled gives (every join
type, `inner` to `anti`).

- **The files** (**MemExact, next train**) are in the database's spill directory — `tmp/spill` under the database, or each directory of
  `Aouda:Spill:Directories` in turn — under a directory of the open database's own, are not synced, and are deleted when the query ends
  (an answer, a refusal or a cancellation); what a killed process left is deleted when the engine opens. Their disk is reserved 2 MiB at a
  time before it is written, so a full disk refuses the query `507 DISK_FULL` (with `Retry-After`) at a reservation, never part-way
  through a write, and a spill leaves `Aouda:Spill:FloorBytes` (default the larger of 1 GiB and 5 % of the volume) free on a directory
  that shares the database's volume, for the database's own writes. A symlink or a bind mount of the data volume keeps the floor;
  a container's overlay root beside a volume on the same host disk reads as another volume and keeps none, so in such a layout point
  `Aouda:Spill:Directories` at the data volume or set `Aouda:Spill:FloorBytes` yourself. Only that query is refused; the server goes on.
- **`stats.spilledBytes`** in the answer is the bytes the query wrote to those files (whole pages); it is absent when nothing spilled.
  A query that reports it is paying I/O for a grant too small for its build side: narrow the build side (a `filter` on the joined
  source, a `where`, fewer `select` columns), or give the server more memory.
- **`Aouda:Query:MaxSpillBytes`** (default 16 GiB) bounds what **one query** holds on disk — its joins' and its group's files
  together, counted by the space they reserve (**MemExact, next train**: 2 MiB at a time, so a bound below 2 MiB allows no spill). Past it
  the query is refused `400 QUERY_SPILL_LIMIT_EXCEEDED`, naming the setting; the same data spills as much again, so a retry does not help.
  Plan the disk for the bound times the number of queries you let spill at once: the bound is per query, not shared.
  See the [defaults reference](defaults-reference.md#query-limits).
- **A batch is bounded** in rows and in bytes of variable-width values (`Aouda:Query:MaxBatchBytes`, default 4 MiB, at least 64 KiB).
  The plan lowers it, and then the degree of parallelism, until the batches in flight are at most a quarter of what the request
  may hold, so a small grant makes a join slower, not larger.

**A group spills while it reads, too** (**MemExact, next train**). When its groups would pass their share of the grant (a quarter of what the
request's ceiling leaves, divided among the scan's workers) — or a step is refused — a worker writes the groups it holds, keys and each
aggregate's running state, to 64 partitions by the hash of the key, and goes on with an empty table. After the scan each partition is read
back and merged alone, and a partition that does not fit — its groups, or its groups and the answer made from them (a text key's strings
take about twice its stored bytes) — is split on the next bits of the hash (at most three levels). The answer is
the one a group that never spilled gives; the cost is disk I/O: plan about twice the groups' size in spill files, more under a small
grant. Reading them back is part of the request: past `Aouda:RequestTimeoutMs` (30 s by default) it stops there and the answer is
`504 REQUEST_TIMEOUT`, so give a query meant to run longer than that a longer timeout. A worker whose step the grant cannot cover first has its sibling workers
write out the groups they hold — a finished worker's at once, a running one's before its next step, while it waits (at most 30 s) — and is
refused only when no worker of the stage holds groups it could write, at once, or when that wait ends (**MemExact, next train**): a worker that started late, after the others had
filled the grant, was refused `400 STATEMENT_TOO_LARGE` though the others could spill. A `distinct` and a join's build do the same. (**MemExact, next train**) A `countDistinct` writes each group's distinct
values with it, a `median` / `percentile` / `percentileDisc` each group's kept values, and a `pick` each group's chosen rows (up to its
`n`): they come back with their group and are combined as two workers' partial groups are. A `distinct` spills the same way, each row with the place it was first
read: an ordered `distinct` ranks every partition's first rows by its order, an unordered one keeps the rows first read — the same rows
in the same order as a `distinct` that never spilled.

**A group's tables, a `distinct`'s set and a join's build are memory pages of their query** (**MemExact, next train**). A `group`'s keys'
values and hash tables, each aggregate's running state, its workers' merge maps and the order of its answer; a `distinct`'s distinct rows
(each value, a string's characters, a row of several columns as one key) and where each was first read; and a join's build side — its
rows' keys (a string key's bytes), its columns' values and null bits, and the index the probe looks rows up in — are pages of the query's
own account — `query-state.<n>`, an `operator` account under the read's own `read.<n>` account (kind `owner`, `category` `Transient`,
`workClass` the read's class: its reservations and its pages, charged as the larger of the two) in
[`GET /api/server/memory/accounts`](../reference/http-api.md#get-apiservermemoryaccounts-memexact-next-train) — counted exactly as they grow
(what the stage says it holds is those pages) and given back to the pool when the stage spills, when it is done, or when the query ends,
never kept on the managed heap after it. A join build's string columns are the one part still on the managed heap, charged to the read
budget by their real size as they arrive. An embedded `Distinct(...)` read holds its set the same way, on an account of its own read's.

**A graph traversal is charged, and refused by name** (**MemExact, next train**). `edges:traverse`, `edges:khop` and `edges:shortest-path`
count what they hold — the nodes visited, each hop's frontier, the parent of each node a shortest path keeps, and the edges each hop read —
against the request's memory as they grow; a traversal past it is refused like a stage that cannot spill (below), naming its `traverse`
stage, and nothing else on the server is affected. Before, a traversal over a large graph held all of it with no limit.

(**MqConverge, next train**) **Every read sizes its workers to what it may hold**, a plain `where` read of a table or of a
materialized query's result included. Each worker holds a page of every column it reads (about 64 KiB a column, and 32 KiB more for a
string column), and a read runs no more workers than three quarters of the most it may hold on an idle server can carry. A read of a
few rows at a small share is then answered on fewer workers. Before, it ran a worker a core and could be refused
`400 STATEMENT_TOO_LARGE` for those pages alone: at a 64 MiB share, an hour of one ticker (30 rows) of a minute-candle result was refused.
(**MqConverge, next train**) A **whole** read — every row of a table or of a materialized query's result, no `where` — keeps every row it
reads until it answers, so it first sets aside what its rows will hold at least (a cell a row for each column: a value's width, 8 bytes for a
`long` or for a string's reference), and runs no more workers than a quarter of what is left can carry. A worker's page of a column is freed when the worker finishes, before the workers' rows are put
together, and a string shared by many rows (a ticker, a partition's name) is counted once, not once a row. Before, on a machine with many
cores, the read of a 72,000-group result at a 256 MiB share was refused `400 STATEMENT_TOO_LARGE`: sixteen workers' pages beside its rows,
each row's string counted as if it were its own, came to more than the read may hold, though the rows and their answer fit.

**A stage that cannot spill is refused with one of two codes**, by why: `400 STATEMENT_TOO_LARGE` (no `Retry-After`) when the stage's
state alone passes the most one request may hold on an idle server, so the same query is refused the same way on any retry;
`503 MEMORY_BUDGET_EXCEEDED` with `Retry-After` when other work holds the memory and a retry can succeed. A client that honours
`Retry-After` retries the second and fixes the first (a narrower `where`, a smaller `limit`, fewer `group.by` keys, or more memory).
The embedded engine's `Advisory` enforcement refuses nothing: it charges and counts every stage, and a join still spills at the
point a step would have been refused.

## What happens when the GC heap gets tight

Aouda watches the managed heap separately from its own memory ledger, because they are different
quantities: the ledger says what has been promised, the heap says what will actually throw. A process
can sit at 39 % of its ledger and at its heap limit simultaneously.

(**IngestAtSpeed S08, 0.1.40**) The heap figure is the heap **in use after the most recent
collection**, not the heap the GC has committed. A fast load produces garbage in gigabytes, and the GC
keeps most of that memory committed after sweeping it. Read as pressure, it throttled the pipeline for
being fast: on an 8 GB box with ~800 MB live, admission refused a 64 KB rebuild for minutes. The
`runtime.lastGen2LiveBytes` field on `GET /api/server/memory` is the closest external reading.

(**WorkloadCore S06, 0.3.0**) **Heap pressure no longer refuses writes.** When the live heap passes 80 % of the GC hard
limit, the memory broker is woken and frees memory — caches first, then hot segments, then, if nothing else is left, it takes
back memory granted to background work that can checkpoint and resume. Writes are not refused for the heap: the 503 with a
30-second `Retry-After`, the 60-second grace window it had under `HotPacingEnabled`, and `heapPressureGraceExpired` are gone.
Sustained heap pressure (90 % for three samples) still slows a bulk load's row loop and holds back a post-load rebuild, as
before. The exhaustion watchdog's last line (98 %) is unchanged.

(**BL-914, 0.3.0**) **The broker also watches what the GC has committed.** The heap limit (`T4`) binds on committed
bytes, and the GC keeps its allocation budget committed above the live heap — 280–400 MB on a 2 GB soak, where allocations
failed at 73 % live with 93 % committed while the broker, reading the live heap only, never acted. It now also keeps the
committed bytes measured after a **compacting** full collection under **0.90 × `T4`** (the live-heap line stays 0.80 × `T4`),
evicting reload-cost memory — key maps first — when they pass it. It never refuses on that figure. The headroom is sized for the
largest single allocations seen: a tenth of `T4` is about 141 MB at 2 GB.

(**MqConverge, next train**) **The broker leaves the GC its working room.** The committed line is never closer to `T4` than the
GC's working room at its limit (three regions a GC heap and their mark arrays, plus a margin: 220 MB on 16 cores). A tenth of `T4` is less than that room below about
2.2 GB on 16 cores: at a 1.5 GiB ceiling with 200 M rows the key maps held 680 MB, the live heap sat under its line, and the GC's
committed bytes stayed inside its room for minutes, a full collection a second, until an apply ran out of heap. The broker now
evicts key maps there, and a server that ran out of heap anyway writes the exception's stack to its log once (one line a throw site
a minute) with the refusal it became. In the same fix, a key map is charged by its arrays'
capacity and gives the slack back when a partition is evicted, and its first-copy dictionary is split into 64 shards, so no
single growth step allocates hundreds of MB.

(**release blockers, 0.3.0**) **The governed budget is capped at runtime by the GC's measured overhead.** Under a hard
heap limit, each broker pass measures the GC's overhead — the bytes it holds committed above the live heap at the last
compacting full collection — and caps the governed budget at **`T4` minus the largest of its last 12 readings** (about a
minute's worth), never below half the configured budget. So the ledger can no longer approve memory the heap cannot hold. At
2 GB, with 302 MB of measured overhead, the governed budget goes from about 1.28 GB to about 1.11 GB, and every derived share
and pool scales with it. Nothing changes until a hard limit is bound and a compacting collection has been seen, so an embedded
host without a heap limit is unaffected. `governedBudgetBytes` on `GET /api/server/memory` reports the capped value, and can
therefore sit below the configured budget; the broker logs each change.
(**BL-1007, next train**) Under an explicit ceiling the runtime's native memory above its planned share holds the budget down
too: `runtimeReserveCutBytes` on the same response is that cut and `nominalGovernedBudgetBytes` the budget before either, so
`governedBudgetBytes` ≤ `nominalGovernedBudgetBytes − runtimeReserveCutBytes` (exact JSON in the
[HTTP API reference](../reference/http-api.md#the-governed-budget-follows-the-runtimes-reserve-bl-1007-next-train)).

(**MqConverge, next train**) **Maintenance is held to the line itself.** The floor of half the configured budget is kept for
client writes, reads and materialized-query applies. Background and maintenance work — rebuilds, compaction, merges, and a key map's
load made by them — is admitted
only below the measured line (the hard limit less the GC's overhead), less the live heap the ledger did not hold at the last
full collection (`untrackedAtLastGen2Bytes`). At a governed 1 GiB the floor had held the budget above the line for minutes before
each out-of-memory error while rebuilds kept being granted; such work now waits for room instead (a rebuild whose wait times out is
requeued and asks again). `heapFit` on
`GET /api/server/memory` shows the line, the floor, how long the floor has bound and the room maintenance has now.

### The state between "within budget" and "terminate"

A heap can be tight for hours without ever satisfying the termination rule. The watchdog arms
termination on six **consecutive** samples above 98 % of the heap limit — but a process fighting its
collector oscillates (one observed incident ran 91.5 → 98.8 → 91.6 %), so the consecutive counter
reset every time and the process sat alive-but-wedged: refusing writes, collecting continuously,
neither recovering nor dying.

Three fields on `GET /api/server/memory` report that state, and two of them also appear in the
`memory` health component's details:

| Field | What it is |
|---|---|
| `heapSustainedDegradation` | `true` when a **majority of a sliding window** of samples was above 90 % of the heap limit |
| `heapDegradedSinceUtc` | when that began; `null` while healthy |
| `heapDegradedForSeconds` | how long it has been true — the number to alert on |

⚠️ **This reports; it never acts.** Termination's own rule is untouched, and nothing here refuses,
delays or reroutes a write.

⚠️ **A window majority rather than a consecutive run, deliberately.** Oscillation is a *symptom* of
the condition, not evidence against it — a consecutive rule gets harder to trip the harder the
collector is fighting, which is precisely backwards.

🔎 **Why a field and not just a log line.** Every other memory figure on these surfaces is
instantaneous, and an instantaneous reading cannot tell a spike the next collection resolves from a
process that has been unable to make room for an hour. Alert on `heapDegradedForSeconds` crossing a
threshold you choose; a log line is gone from a polling system the moment it scrolls past.

## When ingest outruns flush

Writes that do not fit **wait** for memory — before they take any lock, for up to one 10-second sampling tick — and then return **HTTP 503** with `MEMORY_BUDGET_EXCEEDED` and a `Retry-After` estimated from the queue they waited in (**WorkloadCore S06, 0.3.0**), or `WAL_CAPACITY_EXCEEDED` and `Retry-After` from the WAL. Retry; the process stays up. (**MqConverge, next train**) While a materialized query's apply waits for its memory grant, it keeps its place ahead of client writes (the class order: an apply is served before them), so a write larger than the small-write reserve admits is refused with that `503` and `Retry-After` for the whole of the apply's wait, where it used to slip in at a sampling tick now and then. Small writes (≤ 64 KiB) and sign-ins are admitted from a held reserve whatever else holds the memory, an apply's wait included. **How large one write may be:** no write larger than the database's memory room — its budget less the reserve held for small writes (`max(32 MB, 3 %)` of it, at most an eighth: 10 MB of a 128 MiB server's 80 MB budget) — can ever be admitted, and one that is (a column body is estimated at 256 bytes a row, so about 275,000 rows on a 128 MiB server) is refused at once with `400 STATEMENT_TOO_LARGE` and no `Retry-After`: send it in smaller requests, or give the database more memory. It waited 10 s and was `503` + `Retry-After` for ever. A body that carries rows is charged to the same budget before it is parsed — its buffer, and a JSON body's parse by its tokens — so a body too large for the memory free now is `503` + `Retry-After` before it is decoded rather than parsed whole first. An insert into a table with [insert transforms](insert-transforms.md) asks for the ingress **and an upper bound of every copy its transforms can make** before it takes any lock: a table that tees is 1 plus the sum of its tee targets' bounds, a table that routes is its largest route target's bound, a table with no transform is 1 (a chain `A → B → C` of tees asks for three times the body). A write that lands as a tee's copy or a route's target is inside that admission and is not asked again. A request whose copies do not fit is refused whole, before anything is written, with the `503` above ([Insert transforms](insert-transforms.md#failure-semantics-the-batch-fails-the-row-does-not-skip) has the rest). After flush and checkpoint, WAL segments below every consumer slot are deleted. The local point-in-time-recovery window is that same bound — **write volume** since the last backup (`MaxSlotWalKeepBytes`), not a number of days; enable WAL archiving to recover further back. Studio Inspect shows bytes on disk versus reclaimable, and `earliestRecoverablePitrPosition`. A database that cannot open (including leftover `insert.wal`) is **quarantined** — inspect it, then drop it if you do not need it (**BL-934, 0.4.0**: `aouda wal convert` is removed; restore from a backup or delete the leftover `insert.wal`). The rest of the server keeps serving.
(**WorkloadCore S06, 0.3.0**) A refusal no longer names a **class** that hit its own share: the per-class ceilings and `Aouda:Memory:PerClassAdmissionEnabled` are removed. A refusal now says how long the request waited, what was queued ahead of it, and the budget less the held reserve it was measured against. `reservedByClass` on `GET /api/server/memory` still says who was holding the budget, and `grants` what was waiting.

Two refusals are new in this release and are worth knowing before you meet them. (a `/query` is held to the ceiling before it runs: `offset + limit` past `Aouda:Query:MaxResultRows` is `400 QUERY_LIMIT_OUT_OF_RANGE` at `/offset`, and `RESULT_TOO_LARGE` below was then the answer of a whole-result materialized-query read alone — (**MemExact, next train**) a read that is retired, so no query reaches it; see the [defaults reference](defaults-reference.md#query-limits).) A query whose result exceeds `Aouda:Query:MaxResultRows` (default 1 000 000) is refused rather than materialised (**LoadScan, 0.5.0**: a `/query` with no page that asks for column-batch frames is streamed and holds one batch of frames, so neither this nor the read budget refuses an export of a whole table in the cases measured; but the server's read-path ceiling, a fraction of the memory it governs, still refused one: a dump of a 15.3 million-row table failed on a server with 2 GB and passed on one with 4 GB, **BL-1763**, [Dump and load](dump-load.md#memory-time-and-secrets)); and a `POST …/named-queries/batch` whose results genuinely exceed its read budget (the transient pool `T15`, less what other reads hold — the class ceiling it was measured against is gone, **WorkloadCore S06, 0.3.0**) is refused, where it previously succeeded while holding far more memory than it had reserved. The batch's refusal is the typed
retryable `503`; the result ceiling is the client's to fix and answers `400 RESULT_TOO_LARGE` with no `Retry-After` (**release
blockers, 0.3.0**; it was the same `503`, and a client that honoured its `Retry-After` was refused the same way every time). The result ceiling does not hold the server's own reads of who is asking — a credential, a principal's standing, the principal store — so a value below the number of principals or roles locks no one out. An authenticated request is not refused for the reads that check its credential and its policy: those are charged to the budget and never refused.
(**ColumnarRead, 0.3.0**) A large scan's decode buffers and a GROUP BY's, top-K's or `DISTINCT`'s growing state are now
charged to the query's read budget as they grow, so a GROUP BY with more groups than its budget holds fails with the typed
retryable error while it grows, rather than after.
(**MqConverge, next train**) So is what a scan's filter holds, and a long list in a filter no longer holds memory a term. Every
scan thread compiles the filter for itself, and a compiled filter used to keep about 4 KB a condition for its life, charged to
nothing: about 210 MB a thread for an `in` (or `nin`, or an `or` / `and` list) of 50,000 values, in a `where`, a row condition or a
subscription's filter. Now a run of 16 or more equalities of one column (an `in`, or an `or` of `eq` on one column) is one set test
— one lookup a row, however long the list — and a list of other conditions on columns (comparisons with constants or with each
other, null tests) holds the same few kilobytes whatever its length, the conditions still tested in their order. What a filter holds
beyond that grows with its terms — each expression's working arrays, each `like`'s memory of the dictionary codes it has tested — and
is charged with the scan's own buffers, so a filter too large for the budget is refused with the same typed errors. The same holds for an
expression a `select` item, an order key or a join key computes for each row: its working arrays (one for each step of the
expression) are charged with the stage that computes it, where only one array of the result was charged before, whatever the
expression's size. Both are charged **before** the expression first runs, not after: what a filter or a computed column will hold over
a row group is known when the query is compiled, so a scan thread reserves it before its first row group (a filter of 200 additions
holds 53 MB a thread at a row group's 8,192 rows, and 4,096 of them about 1 GB, which used to run for one row group before the charge
could refuse it), and a scan runs on fewer threads when each thread's copy of the filter would not fit beside the others.

Two more join them in 0.3.0 (**BL-817, BL-776, 0.3.0**). A `DELETE` or `UPDATE` whose matched rows do not fit the read
budget is refused with the same `503` / `MEMORY_BUDGET_EXCEEDED` and changes nothing — it used to hold every matched row, charged to
nothing (691 MB for a 300,000-row delete under a 64 MB budget that refused the same `SELECT`); narrow the predicate and delete or
update in pieces. **A statement that alone exceeds the read path's ceiling** — its matches, or a read's held result,
more than the database's transient budget (`T15`) even with nothing else running — is refused `400 STATEMENT_TOO_LARGE` with **no
`Retry-After`**, because the same statement is refused the same way on an idle server; it was the `503`, and a client that honoured its
`Retry-After` looped. The `503` is now only the refusal a retry can satisfy: other work held the memory. A materialized query's result is read
through `/query`, a page at a time ((**MemExact, next train**): its own route, which read it whole, is retired). Embedded hosting (`Advisory`) records both and refuses
neither. The cold-metadata figure in `/server/memory` now also counts the read path's segment handles (each cold segment's footer,
page indexes and deletion mask), which its eviction rung releases under pressure (**BL-816, 0.3.0**). Until the next train an
evicted footer was not always freed: once a read had decided segments from their footers' statistics, the table's version kept every
footer it had read them from — about 0.3 bytes a source row (some 60 MB at 200 million rows), outside the figure — and a read that
plans all its segments before reading them (fewer than 64 segments, a top-N, or one worker) kept each one's footer and page indexes
until its last segment was read. A version now keeps none, and such a read lets go of a segment once it has read it; the segments it
has planned and not yet read are still held while it runs (**MqConverge, next train**). A materialized query's build of 64 segments or
more on one worker — which is when memory is short: its second worker was refused, or it resumed on half its workers — no longer plans
them all first: it plans each segment as it reaches it, as a build on several workers does, and holds one segment's page indexes at a
time; so does a read of a windowed result's history below its horizon, which folds each piece of time from the source on one worker
(**MqConverge, next train**).

## Which rungs are actually running

Every rung above has a config key, and the server prints the ladder **as it is actually in force** in
one startup line:

```
Memory ladder: admission=on, stall curve (T43=80 %, T44=00:01:00, T45=00:00:30),
  processHotCeiling=on, flushAlwaysHotFirst=off
```

(**WorkloadCore S17, 0.3.0**: `rung0=…` and `T42` are gone with rung 0, and the stall curve is always on, so it has
no on/off.)

⚠️ **Read the effective values here, not the ones you set.** Every non-boolean on this line
**self-clamps** — `T43` to `[0.10, 1.0]` (**WorkloadCore S17, 0.3.0**; it was `[T42, 1.0]`), both durations against
their own floors and ceilings — so a
value you configured can be silently replaced by a different one. That is exactly why the line prints
the effective number rather than the configured one.

⚠️ **On servers before this line existed, these settings were not merely off — they were
unreachable.** The engine held them, but nothing bound them from configuration, so a deployment ran
the whole ladder at its compiled-in defaults permanently. If you set one of these keys and the
behaviour did not change, check for this line before assuming the key is wrong.

Every key, with its default and what it restores, is in the
[Defaults Reference](defaults-reference.md#hot-tier-and-ingest-admission).

