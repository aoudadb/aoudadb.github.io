---
title: "Freshness and replica consistency"
nav_order: 8.5
parent: "Guides"
---

# Freshness and replica consistency

Document status: Complete (P38 S07)
Last updated: 2026-08-21

Aouda issues **one** consistency token on every write, returns it on every read, and accepts it on every read. A node that has not applied that position does not answer — it waits, forwards, or returns a typed error. Freshness is also a **declared** property of a named query, reviewable in `aouda schema diff` (`UpdateNamedQueryFreshness`).

**Wire contract:** [HTTP API — Consistency tokens](../reference/http-api.md#consistency-tokens-and-freshness). **ADR:** [0042](https://github.com/aoudadb/aouda/blob/main/docs/decisions/0042-freshness-and-replica-consistency.md).

This is a **lower bound** (`AtLeast`), not a point-in-time pin. Aouda retains no row versions. Cross-read consistency is the named-query [batch envelope](named-queries.md#batch-one-snapshot).

---

## Start here

| I want to… | Go to |
|---|---|
| Understand the token | [The one token](#the-one-token) |
| Read from a regional replica without losing my write | [Managed regional replica](#managed-regional-replica) |
| Declare a per-query staleness budget | [Declared freshness](#declared-freshness-on-the-named-query) |
| Carry the token in TypeScript or C# | [SDKs](#sdks) |
| See what can still go wrong | [Caveats](#caveats) |
| Map an error code | [Troubleshooting](#troubleshooting) |

---

## The one token

The token is an opaque, sortable, **66-character** lowercase hex string (**consistency token 2, next train**: version 2; it was 42 characters). Callers compare tokens for ordering and never parse them. Internally it carries a database fingerprint, the **epoch** — the term of the branch of the database's log the position lies on — the WAL byte offset, and the database's **WAL root** (its incarnation: a restore, a wiped data directory or a re-created database is a new root).

| Surface | How |
|---|---|
| Write response | JSON `token` + header `X-Aouda-Token` |
| Read response | Same (the position the node had applied when it read) |
| Next read | Header `X-Aouda-Token` or query `?at_least=` (query **wins** if both are sent) |
| Fetch current | `GET /api/databases/{db}/token` |

```http
POST /api/databases/appdb/tables/orders/rows HTTP/1.1
Content-Type: application/json

{ "database": "appdb", "columns": ["id", "status"], "data": [[1], ["open"]] }
```

(The insert body's rows are column arrays since **Lead S12, 0.6.0**; see [the write body](../reference/http-api.md#column-arrays-the-write-body).)

```http
HTTP/1.1 200 OK
X-Aouda-Token: 021c168adb00d208e40000000000000007000000000001e2405e1f0c2a9b8d4c7e

{ "rowsInserted": 1, "token": "021c168adb00d208e40000000000000007000000000001e2405e1f0c2a9b8d4c7e" }
```

```http
POST /api/databases/appdb/query?at_least=021c168adb00d208e40000000000000007000000000001e2405e1f0c2a9b8d4c7e HTTP/1.1
Content-Type: application/json

{ "database": "appdb", "from": { "table": "orders" } }
```

(**Query-3, next train**) The body is a query spec; the token travels in the query string and the header, as before.

Empty `at_least` or `X-Aouda-Token` is `TOKEN_MALFORMED`. This is **not** the fencing header `X-Aouda-Current-Token` (an integer on writes in a replica set). (**BL-1442, next train**) No longer true: the fencing header is removed — a write in a replica set carries no fencing token.

### What a token survives (**consistency token 2, next train**) {#what-a-token-survives}

A token names a **branch** of the database's log: every node that opens a database for writes starts a new **epoch** in it (a term, recorded in the log at the position where it starts). A token is covered only on its own branch, at or below the position the node has applied:

- **A restart of a standalone server** starts a new epoch at every database's recovered end (the server takes a new term at every start). A token from before the restart lies below that point and stays covered.
- **A write lost by a crash** — on an `os` database, the tail of the log the operating system had not yet written to disk — lies past the restart's branch point: its token is `409 TOKEN_EPOCH_SUPERSEDED`, also after later writes have passed its byte offset. (Before, the same epoch reused the offsets, and the token read as covered by writes that were not its own.)
- **A point-in-time recovery** opens a new epoch at its target: a token of a write the recovery undid is `TOKEN_EPOCH_SUPERSEDED`; a token at or before the target stays covered.
- **A restore, a wiped data directory, a re-created database** is a new WAL root: every token issued before it is `TOKEN_EPOCH_SUPERSEDED`. Both SDKs forget a superseded token and take the server's.
- **A token of an epoch this node has not seen yet** (a replica behind its primary's newest epoch) is *not yet applied*: the read waits up to `waitMs`, then `onExceeded` — it is no longer `TOKEN_EPOCH_SUPERSEDED`. A node that still calls itself the primary answers such a token `409 TOKEN_UNSATISFIED`, even under `onExceeded: fetchPrimary`: the token is valid on the primary that opened that epoch, so the client keeps it.
- **A 42-character token** (version 1, from a server before this change) is `400 TOKEN_MALFORMED` (`version 1 found, 2 expected`). Both SDKs forget it and take the server's token from the response, so an upgraded server costs a held token one refused read.

Default read preference remains **`Primary`**. Replica reads are *safe when you present a token*; they are not turned on for existing traffic.

---

## Formula tables (**ADR 0072, 0.14.0**) {#formula-tables}

A table with an `Expression` column holds [formulas](formulas.md) whose values the database computes **after** the commit that changed
what they read. A read or a subscribe of such a table with a token is therefore judged by the **formula maintainer's progress**, not by the
node's position: it is answered once every commit up to the token has been recomputed, and a commit that left a value unchanged satisfies
it. This holds for every read of the table, input rows included — a token from an input edit waits until the formulas over it have caught
up, which is what "read your own write" means for such a table. A wait that runs out is `409 TOKEN_UNSATISFIED`, never an older value.

- A token read of a formula table on a **replica** is refused `421 FORMULA_TOKEN_REQUIRES_PRIMARY`: a replica computes no formulas and cannot
  judge the token. A read without a token is served there from the replicated rows.
- A node whose formula maintainer is not running (a branch; a promoted node until BL-1441 is fixed) refuses the wait
  `503 FORMULA_NOT_MAINTAINED`.
- A token read of a formula table whose formulas read a materialized query's result waits until the query has applied the write the token
  names and those formulas are recomputed. A token read of a formula table waits only for the formulas its own values depend on — the
  queries and tables they read, directly or through other formula tables: while a query a formula reads cannot catch up (rebuilding,
  stale, in error), token reads of the formula tables that read it wait, and the others do not (**BL-1505, 0.15.0**).
- A token read joining a formula table and a materialized query's result is covered as far as both are, and waits for whichever is behind. A
  materialized query **built over** a formula table is not yet judged by the formula maintainer (BL-1486).
- A change event's token on a formula table never claims an input its values do not reflect; tokens are not ordered across events, so keep
  the highest. A notice's token (`horizon`, `range_delete`) is not a cover.

There is no atomic read of an input and the values computed from it. See [Formulas](formulas.md#when-values-change-eventual-consistency-and-tokens).

## Managed regional replica

Pointing reads at a nearby secondary used to trade latency for a silent bug: the user's own write could be invisible. With the token, that read either sees the write, waits up to `waitMs` (default **250 ms**), or returns a typed error. It never returns the pre-write state.

The gate on the receiving node, in order:

1. **Caller token** — if presented and not yet applied, wait then `onExceeded`. Honoured regardless of the staleness budget.
2. **Budget** — `maxLagBytes` / `maxStalenessMs` (`MaxLagSeconds`) on a non-primary.
3. **Answer**, stamping the observed token.

`onExceeded`:

| Value | After the wait |
|---|---|
| `wait` (then timeout) | HTTP 409 `TOKEN_UNSATISFIED` |
| `fetchPrimary` | HTTP 421 `TOKEN_FETCH_PRIMARY` — **the server does not proxy**; the client retries against the current primary from topology |
| `fail` | HTTP 409 immediately (no wait) |

Omitted `onExceeded` is **role-aware** (BL-525): `wait` on `Primary`/`Standalone`, `fetchPrimary` on a secondary. An explicit value is never rewritten. That is why a standalone subscribe no longer dies with 421 `TOKEN_FETCH_PRIMARY` the first time the token is momentarily ahead.

On the **primary** a token that is already covered is a no-op. `Standalone` serves every preference.

---

## Declared freshness on the named query

The budget lives on the named query. A name with no `freshness` block is fail-safe: `readYourWrites: true`, primary-only. Changing a budget does not fire `named_query_body_changed` (that finding is for the query body).

(**Query-3, next train**) A named query is a `spec` (the query, without `database`) and its `params`; `freshness` sits beside them.

<!-- golden: named-apply (the form) -->
```json
"namedQueries": {
  "portfolio.positionsWithQuotes": {
    "spec": {
      "from": { "table": "Position" },
      "where": { "type": "call", "fn": "eq",
                 "args": [ { "type": "colRef", "col": "accountId" }, { "type": "param", "name": "accountId" } ] },
      "select": [ { "expr": { "type": "colRef", "col": "symbol" } },
                  { "expr": { "type": "colRef", "col": "quantity" } },
                  { "expr": { "type": "colRef", "col": "lastPrice" } } ],
      "limit": 500
    },
    "params": { "accountId": { "required": true } },
    "freshness": {
      "readYourWrites": true,
      "maxLagBytes": 4194304,
      "maxStalenessMs": 2000,
      "waitMs": 250,
      "onExceeded": "fetchPrimary"
    }
  }
}
```

| Rule | Behaviour |
|---|---|
| Name with no `freshness` block | Fail-safe: `readYourWrites: true`, primary-only. `X-Read-Preference: Secondary` is 400 `FRESHNESS_LOOSENED` |
| Call site | May **tighten** (`?maxStalenessMs=500` on a 2 s named query). May **not** loosen (400 `FRESHNESS_LOOSENED`) |
| `serveStaleAndRevalidate` | Schema-apply and request 400 `FRESHNESS_CONTRACT_INVALID` (no local copy yet) |
| Omitted `waitMs` | 250. Cap 30 000; over-cap is `FRESHNESS_CONTRACT_INVALID` |
| Loosen in a branch | `aouda schema diff` reports `UpdateNamedQueryFreshness`, for a loosening and a tightening alike. Nothing fails CI by itself: review the change |

Freshness is keyed by the path, batch, or subscribe **name**. There is no `?alias=` / `X-Aouda-Named-Query-Alias` / body `alias`.

---

## SDKs

Both `Aouda.Client` and `@aouda/client` capture `X-Aouda-Token` after every data-plane response and present the last-observed value on the next request. The store is **injectable**. The default is in-memory **per client instance**. A store keeps the ordinally greatest token per database and never parses one; the client forgets the stored token when the server answers `TOKEN_EPOCH_SUPERSEDED` or (**consistency token 2, next train**) `TOKEN_MALFORMED`, and takes the server's token from that response.

### TypeScript

```ts
import { AoudaClient, MemoryConsistencyTokenStore } from "@aouda/client";

const store = new MemoryConsistencyTokenStore(); // share this across instances

const client = new AoudaClient({
  serverUrl: "http://localhost:5433",
  database: "appdb",
  consistencyTokenStore: store,
});
await client.connect();

await client.table("orders").insert({ id: 1, status: "open" });
// subsequent reads send X-Aouda-Token automatically

const pinned = await client.query("orders").atLeast(store.get("appdb")!).execute();
const current = await client.getConsistencyToken();
```

### C#

```csharp
using Aouda.Client;
using Aouda.Client.Consistency;

var store = new MemoryConsistencyTokenStore();
await using var client = new AoudaClient(new AoudaClientOptions
{
    ServerUrl = "http://localhost:5433",
    DatabaseName = "appdb",
    ConsistencyTokenStore = store,
});

await client.GetTable("orders").InsertAsync(new Dictionary<string, object?>
{
    ["id"] = 1L, ["status"] = "open"
});

var rows = await client.GetTable("orders")
    .AtLeast(client.GetObservedConsistencyToken()!)
    .ToListAsync();

var current = await client.GetConsistencyTokenAsync();
```

Subscribe `snapshot` / `change` / heartbeat carry the same `token` string. Hand it to an HTTP read or to `at_least` on subscribe. `resume_from` stays the change-event sequence.

---

## Caveats

These are load-bearing. Do not treat replica reads as "always current" because a token exists.

### Scale-out — the default store is not enough

The default in-memory store is **insufficient for a horizontally scaled application tier**. Recreating the client (new process, new pod, new tab) **loses** read-your-writes unless you inject a **shared** store (Redis, a cookie you round-trip, an Aouda table — application-owned). Aouda does **not** ship a Redis adapter. A test asserts the recreate-without-shared-store failure ([gate 13](https://github.com/aoudadb/aouda/blob/main/docs/dev/P38-Phase-Acceptance.md)).

The **application** holds the token, not the engine. For a BFF: inject one store (or put the string on a cookie/header you name). For a browser talking to the data plane: persist `get()` after writes and `observe()` on load. The SDK **never** sets `Set-Cookie`.

### Clock skew — seconds are measured, not magic

`maxStalenessMs` / `MaxLagSeconds` compare the replica's clock to `commitUtcTicks` in the log. Time sync is an **operator requirement**. Observed skew is a metric. **Time is never the read-your-writes gate** — that is the token.

### `MaxLagSeconds` changed meaning

It used to be lag-bytes ÷ 1 MB/s (so `MaxLagSeconds = 5` meant "lag below 5 MB"). It is now measured staleness. If you tuned the old knob as a byte bound, set `MaxLagBytes` instead.

### `w:1` failover is loud

A write acknowledged with default write concern can be lost if the primary dies before replicating. Presenting that token after promotion returns **`TOKEN_EPOCH_SUPERSEDED` (409)**. It does not wait forever, and it is not satisfied because the new primary's byte offset later grew past that number. Strengthen write concern if the caller must read the write after a failover.

### MQ watermark

A node can be fully caught up while a materialized query has not incorporated the write. A token-bearing MQ read waits on the **MQ's** watermark, not the node's.

### Token leak

The 42-hex string encodes epoch and position. Write volume is visible to anyone who sees the token. A coarsened encoding is **not scheduled**.

### A read can block

When a token or lag budget is in play, the read may wait up to `waitMs` (default 250 ms) before `onExceeded`. Existing traffic with neither is unchanged.

### A token from an accepted bulk load (**Lead S30, 0.6.0**)

A bulk load answered `accepted` ([Bulk Load](bulk-load.md#answered-before-the-commit-accepted-lead-s30-060)) hands out a token
before its rows are visible. A read presenting it — or any later write's token — waits until the job is visible: the primary, every
materialized query over the loading tables and every replica hold their covered position below the job until then. That wait is head
of line behind the load's commit; a read without a token is not held. If the job is then lost, its token reads as covered once the
log moves past it, with none of its rows: the job's outcome, not the token, says whether they are there.

### Hub cannot provision the replica yet

This engine work makes a regional replica *safe*. Hub region-aware scheduling (`CP-B4`) is a commercial dependency, not shipped here.

### Store wiped or recreated — the mirror image of scale-out

[Scale-out](#scale-out--the-default-store-is-not-enough) is a **new client** with no token talking to an **unchanged** store. This is the reverse: an **existing client** holding a valid-looking token talks to a store that was wiped and recreated — a standalone node reset, a replica set restored from backup, a test fixture that drops and recreates data between runs. The fresh store's WAL starts at a lower epoch/offset than the token names, so that position is never reached, not on the current primary and not on any future one.

(**consistency token 2, next train**: a wiped or recreated store is a new WAL root, so the old token is `409 TOKEN_EPOCH_SUPERSEDED` and both SDKs forget it on that first refusal — [what a token survives](#what-a-token-survives). What follows describes the current release.) Every read that presents the old token gets `421 TOKEN_FETCH_PRIMARY` (or `409 TOKEN_UNSATISFIED` under `onExceeded: wait`/`fail`), and it does not stop: retrying against "the real primary" does not help, because the token itself is stale, not the node's role. Nothing in the response distinguishes this from ordinary replication lag — the error code is identical either way.

The fix is client-side and one-time: clear the token from the client's [consistency-token store](#sdks) (the in-memory default, or an injected shared store) so the next write or `GET …/token` mints a fresh one against the recreated store. There is no server-side signal for this case — if a wipe/recreate is part of your deploy or test-reset flow, clear the token store as part of that same flow rather than waiting for clients to loop.

---

## Not in this release

- Local materialization tier (BL-164)
- `serveStaleAndRevalidate` as a real `onExceeded` action
- MVCC / true `AsOf` point-in-time reads
- A packaged distributed token store
- Re-keying `resume_from` onto the token (BL-169)

---

## Troubleshooting

| Symptom | Cause | Action |
|---|---|---|
| 400 `TOKEN_MALFORMED` | Corrupt, empty, or wrong-version string | Obtain a new token from a write or `GET …/token`. Do not retry the junk |
| 400 `TOKEN_FOREIGN_DATABASE` | Token issued for another database | Same; tokens are per database |
| 409 `TOKEN_EPOCH_SUPERSEDED` | Failover lost the write, or future term | Do not retry the same token; write again or fetch `GET …/token` |
| 409 `TOKEN_UNSATISFIED` | Token or budget unmet after `waitMs` (or `onExceeded=fail`) | Retry later, or use `fetchPrimary`, or read the primary |
| 409 `MQ_NOT_READY` | Token-bearing read/subscribe against a materialized query that is not `Ready` — (**MqConverge, next train**) not one rebuilding after it was `Ready` that already covers the token, which is served | Retry with backoff. Do not discard the token — the query is still building |
| 421 `TOKEN_FETCH_PRIMARY` | Replica declared `fetchPrimary` | Retry against the current primary (`GET /admin/replication/topology`). Distinct from 421 `MISDIRECTED_REQUEST` (wrong **role**) |
| 421 `TOKEN_FETCH_PRIMARY` forever, on a **standalone** node or right after all replicas were wiped/recreated | The client's token references a WAL position the fresh store can never reach — [store wiped or recreated](#store-wiped-or-recreated--the-mirror-image-of-scale-out), the mirror image of the scale-out caveat | Clear the client's consistency-token store once, then let it mint a fresh token. Retrying against "the primary" does not help — there is nothing wrong with the primary |
| 400 `FRESHNESS_LOOSENED` | Call site weaker than the named query’s declared budget, or Secondary on fail-safe | Drop the looser param, or use Primary |
| 400 `FRESHNESS_CONTRACT_INVALID` | Unknown `onExceeded`, `waitMs` out of range, `serveStaleAndRevalidate` | Fix the contract. Default wait is 250; cap is 30 000 |
| Recreated client "forgets" the write | Default in-memory store | Share the store or persist the string ([scale-out](#scale-out--the-default-store-is-not-enough)) |
| Replica read "about 5 seconds stale" but rows are huge | Old `MaxLagSeconds` was a byte threshold | Re-tune; use `MaxLagBytes` if you meant bytes |
| MQ read misses a write the node has | MQ maintenance lag | Wait or refresh; the MQ `token` is the watermark |
