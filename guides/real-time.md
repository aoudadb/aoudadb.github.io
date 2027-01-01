---
title: "Real-time Streaming"
nav_order: 7
parent: "Guides"
---

# Aouda Functionality: Real-Time Streaming

Document status: Approved baseline
Primary owner: Aouda maintainers
Last updated: 2026-12-08

## Start Here

If your question is "How do I use streaming now?", start with:
- `2.3 Defaults and zero-config behavior`
- `2.5 Subscribing: the spec, the Live restriction and the membership predicate`
- `2.7 Core concepts and mental model` (who may subscribe, the notices, the value forms)
- `2.10 Configuration and settings reference`
- `2.11 API and CLI coverage reference`
- `2.12 Scenario playbooks`
- **P37 (current):** [HTTP API WebSocket](../reference/http-api.md#websocket-streaming-protocol) — path is `/api/databases/{db}/ws`; snapshots page then `snapshot_complete`; overflow is a server `gap` (`last_seq`, `discarded`), not client `seq > last + 1`; opt-in `conflate` sets `values_skipped` (distinct from `gap`) **on value updates only** — it is a no-op on insert-only streams; `re_auth` keeps subscriptions through token refresh. Browser-tier callers subscribe **by named-query name**. See [Named queries](named-queries.md#subscribe-by-name), [Direct client access](direct-client-access.md), and [browser-tier read limits](browser-tier-read-limits.md).
- (**breaking**) **A table subscription carries a query spec**, not a `target` and a `filter`: the `subscribe` message's `spec` is the object `POST /query` takes, held to the `Live` restriction ([2.5](#25-subscribing-the-spec-the-live-restriction-and-the-membership-predicate)). A TRUNCATE and a bulk load are announced to subscribers (`truncated`, `loaded`), and a notice can end a subscription (`ended`) ([Notices](#notices-truncated-loaded-and-ended)). A `Timestamp`, a `Date` and a decimal are text on the stream ([Values in a subscription](#values-in-a-subscription)).

(**ADR 0072, 0.14.0**) **Subscribing to a formula table.** A table with a [formula column](formulas.md#live-subscriptions) is subscribed to like any table, with a `where` on its own columns: no new message. After an input edit the subscription receives the input's change and then each formula row that changed, once, at its final value; a recompute that left a value unchanged sends nothing. A row's formula is its JSON object in `row`, `prev` and a snapshot page (a map in MessagePack). A change event's `token` never claims an input the event's values do not reflect; tokens are not ordered across events, so keep the highest. A subscribe with `at_least` on a formula table waits for the formulas, as a read does.

If your question is "What is implemented vs missing?", jump to:
- `2.4 Availability status`
- `2.6 Capability coverage matrix`
- `2.11 API and CLI coverage reference` (including missing API matrix)
- `2.15 Known gaps and undone work`

---

## 2.1 Why this functionality exists

Aouda streaming exists to make data movement and data observation first-class primitives, rather than requiring polling loops and per-request write overhead.

- User problem solved:
  - Clients need live table updates without periodic `query` polling.
  - High-throughput writes should avoid per-request HTTP round-trips.
  - Reconnects should recover continuity without forcing full refresh every time.
- Operational outcomes:
  - Snapshot plus incremental `change` event model for subscribers.
  - Bidirectional stream path for `insert` and `upsert` ingest.
  - Auth-aware event delivery and write validation in the streaming path.
  - Optional fallback transport (long-poll) when WebSocket is blocked.
- Scope boundaries:
  - This domain covers database-scoped table subscriptions, write streams, reconnect/resume, MessagePack wire mode, and long-poll fallback.
  - It does not provide broker-style consumer groups, exactly-once guarantees, cross-database subscriptions, or transaction-scoped streaming writes.

## 2.2 Discovery and navigation map

### Question -> section map

| If you need to know... | Go to section |
|---|---|
| What happens by default with no tuning? | `2.3 Defaults and zero-config behavior` |
| What is shipped vs planned vs reserved? | `2.4 Availability status` |
| What a subscription is, what `Live` refuses, and what makes a row a member | `2.5 Subscribing: the spec, the Live restriction and the membership predicate` |
| End-to-end feature completeness | `2.6 Capability coverage matrix` |
| Protocol and semantics mental model, the notices, the value forms | `2.7 Core concepts and mental model` |
| How snapshot, resume, write streams and long-poll work | `2.8 How delivery, resume and fallback work` |
| All knobs and defaults | `2.10 Configuration and settings reference` |
| .NET, TypeScript, and HTTP/protocol mapping | `2.11 API and CLI coverage reference` |
| Ops checks and incident response | `2.13 Operations and observability`, `2.14 Troubleshooting by symptom` |
| What remains incomplete | `2.15 Known gaps and undone work` |

### Role-based map

| Role | Start with |
|---|---|
| App developer | `2.5`, `2.11 API and CLI coverage reference`, `2.12 Scenario playbooks` |
| Operator/SRE | `2.10 Configuration and settings reference`, `2.13 Operations and observability`, `2.14 Troubleshooting by symptom` |
| SDK or client author | `2.5`, `2.7` (the notices and the value forms), `2.11` |

## 2.3 Defaults and zero-config behavior

If you do nothing:

- No streaming connection is created; normal request/response APIs work as usual.
- If you call streaming APIs on server mode clients, transport defaults to WebSocket JSON mode with reconnect behavior.
- If WebSocket connect fails, both .NET and TypeScript clients default to enabling long-poll fallback.

| Setting / behavior | Default | Practical impact |
|---|---|---|
| Server `Aouda:WebSocket:EnableCompression` | `true` | Accepts permessage-deflate on WebSocket upgrades |
| Server `Aouda:WebSocket:EnableMessagePack` | `true` | Allows auth-time `wire_mode=msgpack` negotiation |
| Server `Aouda:WebSocket:MaxConnections` | `10000` | Global concurrent streaming connection cap |
| Server `Aouda:WebSocket:HeartbeatInterval` | `20s` | Server heartbeat cadence; also the longest an open session outlives a credential that expired or whose user was disabled (a key revoked on the node ends its sessions there at once; **BL-1001, 0.14.0**, see [Realtime authorization](../reference/http-api.md#realtime-revoked-credential)) |
| Server `Aouda:WebSocket:IdleTimeout` | `5m` | Idle WebSocket auto-close threshold |
| Server `Aouda:WebSocket:LongPollWaitTimeout` | `25s` | Default long-poll wait horizon |
| Server `Aouda:WebSocket:LongPollSessionIdleTimeout` | `2m` | Long-poll session expiry window: a session no request has touched for this long is removed, with its connection slot, its identity's slot and its subscriptions, within a quarter of the window more (at most 30 s); a poll in flight holds it. Its next request is `404` |
| Server `Aouda:WebSocket:LongPollMaxQueuedMessages` | `1000` | Queue bound per long-poll session. A message that finds it full is not queued: the session ends with `SLOW_CONSUMER` after everything already queued, and the poll after it is `404`; the client reconnects and subscribes fresh. Up to 0.17 the oldest queued message was dropped without a word. A snapshot's pages and its `snapshot_complete` are counted apart, against `MaxSubscriptionsPerConnection` × (`MaxSnapshotRows` / `SnapshotPageSize`, rounded up, + 1) messages, so resubscribing every subscription after a reconnect does not fill it. (**MemExact, next train**) The rest is held to `SlowConsumerMaxBufferedBytes` too, below |
| Server `Aouda:WebSocket:SlowConsumerMaxBufferedBytes` | `1048576` (1 MiB) | The bytes a session may hold for a client that has not taken them: on a WebSocket the bytes pending behind a send, on long-poll (**MemExact, next train**) the queued changes, acks and errors (a snapshot's pages are counted apart). On a WebSocket a message that would take them past it ends the session with `SLOW_CONSUMER`. On long-poll it waits for a poll to take messages — a client that polls is not cut by one large commit — and the session ends with `SLOW_CONSUMER`, as when `LongPollMaxQueuedMessages` is full, only when no poll takes anything for `LongPollWaitTimeout`. (**MemExact, next train**) The messages waiting for room count with the queued ones against `LongPollMaxQueuedMessages`: a client that keeps sending without polling ends `SLOW_CONSUMER` once queued and waiting reach it. With nothing pending a message of any size is sent. `0` turns the byte check off. Before, long-poll was bounded by the count alone, whatever each change's row weighed |
| Server `Aouda:WebSocket:LongPollMaxBatchSize` | `128` | Max messages returned per long-poll poll response |
| Server `Aouda:WebSocket:StreamingWrites:AckInterval` | `500ms` | Periodic write-stream ack cadence |
| Server `Aouda:WebSocket:StreamingWrites:SoftPendingRows` | `5000` | Above this threshold, rows can be rejected as `STREAM_PAUSED` |
| Server `Aouda:WebSocket:StreamingWrites:HardPendingRows` | `10000` | Above this threshold, stream is closed |
| .NET `WebSocketTransportOptions.WireMode` | `Json` | Starts in text JSON unless negotiated otherwise |
| .NET `WebSocketTransportOptions.EnableCompression` | `true` | Enables client-side compression when supported |
| .NET `WebSocketTransportOptions.EnableLongPollFallback` | `true` | Automatic fallback to long-poll on WebSocket connect failure |
| .NET `WebSocketTransportOptions.ReconnectBaseDelay` | `1s` | Reconnect exponential backoff base |
| .NET `WebSocketTransportOptions.ReconnectMaxDelay` | `30s` | Reconnect backoff cap |
| TypeScript `streaming.wireMode` | `"json"` | Uses JSON frames unless MessagePack is selected |
| TypeScript `streaming.wsFactory` | the platform `WebSocket` | Makes the socket; compression is the socket's own (**NativeClients, 0.4.0**: replaces `streaming.enableCompression`, which reached only the `ws` package) |
| TypeScript `streaming.enableLongPollFallback` | `true` | Uses fallback transport wrapper by default |
| TypeScript `streaming.longPollWaitMs` | `25000` | Long-poll wait on TS fallback transport |

## 2.4 Availability status (implementation honesty)

### Available now

- Streaming foundation:
  - Structured engine change events and sequence tracking.
  - Protocol message contracts and serializer support for JSON and MessagePack modes.
- Server WebSocket path:
  - `/api/databases/{db}/ws` endpoint with auth handshake and heartbeat.
  - Connection manager/session state with per-connection subscriptions and write streams.
- Subscription behavior:
  - Snapshot + incremental delivery.
  - A table subscription is a [query spec](../reference/http-api.md#post-apidatabasesdbquery) under the `Live` restriction: one source, `from.filter` and `where` as **one membership predicate**, `select` shaping the snapshot and every change, `orderBy` and `limit` shaping the snapshot ([2.5](#25-subscribing-the-spec-the-live-restriction-and-the-membership-predicate)). A named query is subscribed by `name` and `args`.
  - Row filtering of snapshots and events by the caller's `read` statements, and a re-read of the statements on every subscribe and resume (**BL-1227, 0.9.0**: see [Who may subscribe, and what a subscription sees](#who-may-subscribe-and-what-a-subscription-sees)).
  - Resume semantics with `resume_from` and change-buffer replay/fallback.
  - Change notices that name no row: `truncated` and `loaded` beside `horizon` and `range_delete`, each sequenced against the token, replayed on a resume and never conflated away; `ended` says the notice ended the subscription ([Notices](#notices-truncated-loaded-and-ended)).
- Write-stream behavior:
  - `stream_open`, `stream_rows`, `stream_ack`, `stream_close`.
  - `insert` and `upsert` modes.
  - Backpressure thresholds, per-row authorization errors in `stream_ack.errors`.
- Client surfaces:
  - .NET: `SubscribeAsync` on a table handle, `AoudaClient.SubscribeAsync(QuerySpec)`, typed `SubscribeAsync`, `OpenWriteStreamAsync`, shared streaming transport.
  - TypeScript: `client.query(...).subscribe(...)`, `client.namedQueries.subscribe(...)`, async iteration, `openWriteStream(...)`.
- Extended transport:
  - MessagePack wire-mode negotiation and binary framing support.
  - HTTP long-poll fallback server endpoint plus .NET/TypeScript fallback transports.
- Materialized query streaming:
  - Subscribe via table path to result tables with incremental updates.
- Horizon notices (**Horizon, 0.5.0**):
  - `snapshot_complete` carries `horizon` / `horizon_column` for a windowed result or a table with retention; `horizon` and
    `range_delete` messages tell a client what to drop. See [Horizons and range deletes](#horizons-and-range-deletes).

### Planned / proposed

Documented intent that is not currently fully productized:

- Cross-database subscription surfaces.
- Exactly-once delivery model and consumer-group semantics.
- Broker-style stream partition management semantics.
- A join in a subscription (BL-170): a `Live` spec has one source.

### Reserved / not yet wired

- Dedicated error code for "materialized query exists but not yet ready" is not wired as a separate protocol code path (tracked as BL-053).
- Client-side hot cache / `Live()` / SSE `SubscriptionController` withdrawn (BL-162, 2026-08-13). Local materialization returns on named queries (BL-164).

## 2.5 Subscribing: the spec, the `Live` restriction and the membership predicate

(**breaking**) A **table subscription is a query spec**: the `subscribe` message's `spec` is the object
[`POST …/query`](../reference/http-api.md#post-apidatabasesdbquery) takes, and the server reads and binds it with the same reader and
binder a query uses. A **named subscription** carries `name`, `args` and `orderByIndex` instead and runs the definition the schema declared
([Named queries](named-queries.md#subscribe-by-name)). A `subscribe` names one of the two: with neither it is `INVALID_REQUEST`, with both
`NAMED_QUERY_SUBSCRIBE_FILTER` at `/spec`, and a name that is a named mutation `NAMED_QUERY_SUBSCRIBE_MUTATION` at `/name`.

A table subscription is accepted on the **admin listener**. The data-plane listener (the browser tier) refuses it
`NAMED_QUERY_SUBSCRIBE_REQUIRED`: its callers send a name and arguments ([Direct client access](direct-client-access.md)).

### The `subscribe` message

| Member | Meaning |
|---|---|
| `type`, `id` | `"subscribe"`, and the client's id for the subscription: every message about it carries it. Sending the id again on the connection replaces that subscription |
| `spec` | A table subscription: a query spec held to the `Live` restriction below. `spec.database` must be the connection's database (`INVALID_REQUEST` at `/spec/database`) |
| `name`, `args`, `orderByIndex` | A named subscription: the definition's name, its arguments, and a choice among its `orderByChoices` |
| `resume_from`, `resume_stream` | Resume after a reconnect ([2.8](#resume-from-a-reconnect)) |
| `conflate` | Opt-in keyed conflation: `{ "key": [...], "interval_ms": 1..60000, "collapse_inserts": false }` |
| `at_least`, `wait_ms`, `on_exceeded` | A consistency token the snapshot must reach, and what to do when it cannot ([Freshness](freshness.md)) |
| `cross_partition_access` | **A named subscription only.** A table subscription's waiver is `spec.from.crossPartitionAccess` |

The wire reference for every member is [HTTP API: WebSocket Streaming Protocol](../reference/http-api.md#websocket-streaming-protocol).

<!-- golden: subscribe-table, the request -->
```json
{
  "type": "subscribe",
  "id": "s1",
  "spec": {
    "database": "shop",
    "from": { "table": "orders" },
    "where": { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "paid" } ] },
    "select": [ { "expr": { "type": "colRef", "col": "id" } }, { "expr": { "type": "colRef", "col": "amount" } } ],
    "orderBy": [ { "expr": { "type": "colRef", "col": "amount" }, "descending": true } ],
    "limit": 2
  }
}
```

The server answers with the snapshot, one `snapshot` message a page, and then `snapshot_complete`. The `amount` column is a `Decimal(18,2)`: its
values are strings at their scale, and the message names the column in `column_types` ([Values in a subscription](#values-in-a-subscription)).

<!-- golden: subscribe-table, the snapshot (the golden does not compare the version, token and column_types the server adds) -->
```json
{ "type": "snapshot", "id": "s1", "columns": ["id", "amount"], "data": [[104, 101], ["200.00", "120.00"]],
  "version": 456, "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213", "column_types": { "amount": "Decimal(18,2)" } }
```

<!-- golden: subscribe-table, snapshot_complete (the golden does not compare version, stream and token) -->
```json
{ "type": "snapshot_complete", "id": "s1", "version": 456, "row_count": 2, "stream": "7d0c3f5e9a2b4c61b8e0f1a2d3c4b5a6",
  "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213" }
```

### One membership predicate

A row **belongs** to a table subscription when the caller's own rule for the table (its `read` statements), the source's `from.filter` and
the spec's `where` are all TRUE. That is **one membership predicate**, compiled once, and it decides the snapshot, every live `change` and the
replay of a resume, so a row's membership is the same in each. It is evaluated three-valued, as a query's
`where` is: a comparison with a null is unknown, and an unknown row is not a member (use `isNull`). A row enters or leaves the
subscription as its values change:

- an `insert` is delivered when the new row belongs;
- a `delete` is delivered when the deleted row belonged;
- an `update` is delivered when the row **before** it or the row **after** it belongs, with `prev` and `row` both given.

`from.table` may name a materialized result: it is a table subscription like any other, delivering the result's merged rows under the result's
own `read` statements.

### What a spec's stages do on a subscription

| Spec member | On a subscription |
|---|---|
| `from` | One source: `table`, `filter` (a Bool expression, part of the membership predicate) and `crossPartitionAccess` (the waiver, below) |
| `where` | Part of the membership predicate |
| `select` | Shapes the snapshot's columns **and every change's `row` and `prev`**: columns, renames (`as`) and row-local expressions (`upper(name)`, `amount * 2`). With no `select`, every column of the table in its order. A delete's `key` is the deleted row's primary key as the table has it, not a projection |
| `orderBy`, `limit` | Shape the **snapshot only**: its order and its row cap, not a page. The live events are not limited: every later change of a member row is delivered, whether or not the snapshot held it. With no `orderBy` the snapshot is in primary-key order |
| the rest of the `Live` list below | Refused |

With no `limit` the snapshot is every member row, up to `Aouda:WebSocket:MaxSnapshotRows` (default 100 000); more is `SNAPSHOT_TOO_LARGE`, the
message naming `limit` and `orderBy`. A `limit` above `MaxSnapshotRows` is `SNAPSHOT_TOO_LARGE` before anything is read. A snapshot is paged
(`Aouda:WebSocket:SnapshotPageSize` rows a `snapshot` message), and `snapshot_complete.row_count` is the total. (**MemExact, next train**) The server
reads it a page at a time from one snapshot of the table, each next page only once the one before was sent, so it holds a page of it, not the
whole snapshot; the rows are those one read gives (a write between two pages follows as a `change`). Over long-poll a page is sent when
a poll takes it: each next page is made only once a poll has taken the one before, and the subscribe's `/send` is answered `202` as soon as
the snapshot waits, the rest following through polls (it used to read the whole snapshot inside the `/send`); any other `/send` is answered
the same way once what it sends waits for a poll, a resume's missed changes past the byte bound among them. Both SDKs hand the snapshot to you
whole, as one event, and hold it to a byte bound: past `MaxResultBytes` (`Aouda.Client`) or `maxResultBytes` (`@aouda/client`), 64 MiB by
default, the subscription ends with `RESULT_TOO_LARGE` instead of buffering without end. Narrow it with `where` or `limit`.

### The `Live` restriction

A standing subscription cannot hold every stage a query can. The server refuses each of these `QUERY_STAGE_NOT_SUBSCRIBABLE`, at the stage's
pointer into the `subscribe` message (`/spec/group`), the message naming the stage. The same list is checked for a **named** subscription's
stored definition (`path` is `/name`), and a materialized query is the way to subscribe to an aggregate. The list is generated from the server's
own ([Restrictions per surface](../reference/http-api.md#restrictions-per-surface)):

<!-- generated from the server's Live list: docs/generated/query-spec-restrictions.generated.md -->

| Stage | Refused because | Code |
|---|---|---|
| `joins` | a per-event join would be a second live evaluator (BL-170) | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `group` | aggregates are a materialized query's | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `having` | follows group | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `distinct` | a distinct row set is a materialized query's | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `offset` | a non-zero offset; the snapshot is the matching set (up to its limit) | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `after` | a subscription does not page | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `now()` | read once per query, so a standing subscription cannot keep it current | `QUERY_STAGE_NOT_SUBSCRIBABLE` |

<!-- golden: refuse-not-subscribable-group -->
```json
{
  "type": "error",
  "id": "s3",
  "code": "QUERY_STAGE_NOT_SUBSCRIBABLE",
  "message": "A subscription cannot maintain 'group'; subscribe to a materialized query instead.",
  "path": "/spec/group"
}
```

<!-- golden: refuse-not-subscribable-now -->
```json
{
  "type": "error",
  "id": "s4",
  "code": "QUERY_STAGE_NOT_SUBSCRIBABLE",
  "message": "now() is read once per query, so a subscription cannot keep it current.",
  "path": "/spec/where/args/1"
}
```

An array column in a spec's `where` or `from.filter`, or a `conflate.key` on one, is refused `ARRAY_COLUMN_UNSUPPORTED` at its pointer
([Array columns](array-columns.md#subscriptions-long-poll-and-materialized-queries)). Any other refusal is the query spec's own: a column that
does not exist is `COLUMN_NOT_FOUND` at `/spec/where/args/0/col`, a comparison with a `null` literal `QUERY_NULL_COMPARISON`, and the error's
`path` names the member at fault.

### A named subscription

A named subscription runs the declared definition: its bound `spec` is the membership predicate (with the caller's row rule), its `select`
shapes every message, its `orderBy` (or the chosen `orderByChoices` entry) and capped `limit` shape the snapshot, and `snapshot_complete`
carries `total_matches` when the definition declared `count`. The definition must itself be `Live`: a definition with a join, a group, a
`distinct`, an offset or `now()` is `QUERY_STAGE_NOT_SUBSCRIBABLE` at `/name`. The message takes **no** `spec`.

<!-- golden: subscribe-named, the request -->
```json
{ "type": "subscribe", "id": "s2", "name": "ordersByCustomer", "args": { "cid": 3 } }
```

The answer is the snapshot the definition's `select`, `orderBy` and `limit` describe (golden `named-apply` declares `ordersByCustomer`):

<!-- golden: subscribe-named, the snapshot (the golden does not compare the version, token and column_types the server adds) -->
```json
{ "type": "snapshot", "id": "s2", "columns": ["id", "amount", "placedAt"],
  "data": [[107, 104], ["33.25", "200.00"], ["2026-12-01T06:00:00Z", "2026-11-29T23:59:00Z"]],
  "version": 457, "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213",
  "column_types": { "amount": "Decimal(18,2)", "placedAt": "Timestamp" } }
```

<!-- golden: subscribe-named, snapshot_complete (the golden does not compare version, stream and token) -->
```json
{ "type": "snapshot_complete", "id": "s2", "version": 457, "row_count": 2, "stream": "7d0c3f5e9a2b4c61b8e0f1a2d3c4b5a6",
  "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213" }
```

<!-- golden: refuse-named-subscribe-filter -->
```json
{
  "type": "error",
  "id": "s5",
  "code": "NAMED_QUERY_SUBSCRIBE_FILTER",
  "message": "A named subscription takes no spec: send name and args only.",
  "path": "/spec"
}
```

<!-- golden: refuse-named-subscribe-mutation -->
```json
{
  "type": "error",
  "id": "s6",
  "code": "NAMED_QUERY_SUBSCRIBE_MUTATION",
  "message": "'cancelOrder' is a named mutation; only a named query can be subscribed to.",
  "path": "/name"
}
```

### What an old client gets

`target` and `filter` are not members of a `subscribe` any more, and neither is `cross_partition_access` beside a `spec`. A `subscribe` that
still carries one is refused `QUERY_FORM_RETIRED`, naming the member, its replacement and protocol 4, at the member's pointer; nothing is
subscribed. A `subscribe` with none of `spec`, `name` is `INVALID_REQUEST`. There is no alias for the old shape
([the retired members](../reference/http-api.md#subscribe-retired-members)).

<!-- golden: refuse-form-retired-subscribe-target, the answer to a subscribe with only `target` -->
```json
{
  "type": "error",
  "id": "s9",
  "code": "QUERY_FORM_RETIRED",
  "message": "'target' belongs to the subscribe shape retired in protocol 4; send 'spec' (ADR 0076).",
  "path": "/target"
}
```

<!-- golden: refuse-form-retired-subscribe-waiver, the old waiver beside a spec -->
```json
{
  "type": "subscribe",
  "id": "s11",
  "spec": { "database": "shop", "from": { "table": "events" } },
  "cross_partition_access": true
}
```

<!-- golden: refuse-form-retired-subscribe-waiver, the answer -->
```json
{
  "type": "error",
  "id": "s11",
  "code": "QUERY_FORM_RETIRED",
  "message": "'cross_partition_access' with 'spec' belongs to the subscribe shape retired in protocol 4; set spec.from.crossPartitionAccess (ADR 0076).",
  "path": "/cross_partition_access"
}
```

<!-- golden: refuse-subscribe-no-target -->
```json
{
  "type": "error",
  "id": "s10",
  "code": "INVALID_REQUEST",
  "message": "A subscribe names what it subscribes to: 'spec' (a table) or 'name' (a named query).",
  "path": ""
}
```

### Subscribing across partitions

A subscription on a partitioned table needs the same partition filter as a read: a `where` that names the partition, or the waiver. The
waiver for a table subscription is **`spec.from.crossPartitionAccess`**; for a named subscription it is the message's `cross_partition_access`
(sent only when `true`). It waives the `PARTITION_FILTER_REQUIRED` guard for a subscription that names no partition (a table subscription with
no partition filter, or a named query that binds no partition key), and it is a **cost waiver, not a grant**: the snapshot and every later
event are still what the caller's `read` statements admit — one whose `where` names the partition column receives only the partitions it
admits, and a caller with no `read` statement on the table is refused as before. The data-plane listener ignores the waiver, so a browser still
binds the partition key in a named query. The choice between a per-partition filter, a named query and the waiver is in
[A subscription that spans partitions](partitioning.md#a-subscription-that-spans-partitions).

<!-- golden: refuse-form-retired-subscribe-waiver, its spec with the waiver where the spec reads it -->
```json
{
  "type": "subscribe",
  "id": "s11",
  "spec": { "database": "shop", "from": { "table": "events", "crossPartitionAccess": true } }
}
```

## 2.6 Capability coverage matrix

| Capability | Status | Notes |
|---|---|---|
| Snapshot + incremental table subscriptions | Implemented | Snapshot first, with its version; live changes after it |
| A table subscription as a query spec (`Live`) | Implemented | One membership predicate; `select` shapes snapshot and changes; `orderBy` / `limit` shape the snapshot |
| Named-query subscriptions | Implemented | The definition must be `Live`; browser-tier callers subscribe this way |
| Resume from version (`resume_from`, `resume_stream`) | Implemented | At-least-once replay; answered first by `resume_outcome` — `resumed`, or `snapshot` with its reason (**Freeze-1, next train**) |
| Notices: `horizon`, `range_delete`, `truncated`, `loaded`, and `ended` | Implemented for `truncated`, `loaded` and `ended` | Sequenced, replayed on a resume, never conflated away |
| Streaming writes (`insert`/`upsert`) | Implemented | Includes per-row rejection reporting |
| Write-stream backpressure and ack cadence | Implemented | Soft reject, hard close thresholds |
| .NET streaming API surface | Implemented | Embedded mode intentionally throws not-supported |
| TypeScript streaming API surface | Implemented | Callback + async iteration + write stream |
| MessagePack streaming wire mode | Implemented | Carries the same value forms as JSON; long-poll remains JSON-only |
| HTTP long-poll fallback transport | Implemented | Fallback selected on WS connect failure |
| A join, a group or a `distinct` in a subscription | Not available | Refused `QUERY_STAGE_NOT_SUBSCRIBABLE`; subscribe to a materialized query |
| Hot cache sync + C# `Live()` collection | Not available | Withdrawn (BL-162); rebuild on named queries (BL-164) |
| Exactly-once delivery semantics | Not available | At-least-once with version dedup model |
| Cross-database streaming subscription | Not available | One database per streaming connection path |

## 2.7 Core concepts and mental model

- `snapshot`:
  - Initial result set of a subscription at a specific version: the rows of its membership predicate, shaped by its `select`.
- `change`:
  - Incremental event with operation (`insert`, `update`, `delete`, `upsert`) and monotonic version.
- `resume_from`:
  - Client-provided last seen **change-event sequence** used to recover after reconnect. Unchanged by P38.
- `stream` / `resume_stream`:
  - A version is a number of **one** change stream, which the server starts again at every open of the database's engine (a restart, a
    restore, an unquarantine, a drop and create, a replica's checkpoint). `snapshot_complete.stream` names it (opaque); a resume sends it
    back as `resume_stream` beside `resume_from`. A resume of another stream is answered with a fresh snapshot, never an error, and the
    server says so first: `resume_outcome` `snapshot` with the reason `RESUME_STREAM_NOT_CURRENT` (**Freeze-1, next train**). The two are sent together or not
    at all: a `resume_from` with no `resume_stream`, a `resume_stream` with no `resume_from`, an empty `resume_stream`, a negative
    `resume_from`, or one above the named stream's current sequence is refused `INVALID_REQUEST` at the member's `path` (**Freeze-1, next train**).
- `resume_outcome` (**Freeze-1, next train**):
  - The server's answer to a `subscribe` that carried a resume point, before anything else of it: `resumed` (no snapshot comes; `stream` and
    `version` are what the subscription continues after) or `snapshot` with a `reason` — `RESUME_STREAM_NOT_CURRENT`, `RESUME_EXPIRED` or
    `RESUME_EMBARGOED` — and a fresh snapshot follows. A fresh subscribe never gets one ([2.8](#resume-from-a-reconnect)).
- `token` (P38):
  - Optional 42-hex consistency token on `snapshot` / `snapshot_complete` / `change` / heartbeat, **alongside** `version`. Hand it to HTTP `?at_least=` or subscribe `at_least`. Heartbeat `version` is **not** a WAL sequence. See [Freshness](freshness.md).
- `at-least-once`:
  - Clients may see replayed events; version-based dedup is required for idempotent reducers.
- Notices:
  - A change-stream message that names no row — `horizon`, `range_delete`, `truncated`, `loaded` — and says what to do with the rows a client holds ([Notices](#notices-truncated-loaded-and-ended), [Horizons and range deletes](#horizons-and-range-deletes)).
- What decides whether a row reaches a subscription:
  - the caller's own rule for the table (its `read` statements, and its partition),
  - the spec's `from.filter` and `where`, with the rule: the one membership predicate ([2.5](#one-membership-predicate)),
  - the spec's table.
- Write stream lifecycle:
  - open -> rows (sequence increasing) -> ack progression -> close.
  - (.NET, **BL-987, 0.4.0**) On a reconnect `Aouda.Client` re-opens each write stream before anything else is sent on it:
    a `WriteAsync` or `CloseAsync` during the reconnect waits for the re-open (a stream being closed is re-opened too, so its
    close is delivered). A write already sent when the connection dropped fails with `AoudaConnectionException` — its rows may
    or may not have been written, so check before re-sending them — and the stream carries on on the new connection. Up to
    0.3.x such a write could race the re-open and fail the stream for good ("No open stream with id …"), or hang.
  - (TypeScript) `@aouda/client` pipelines: `write()` resolves when the frame was sent, and `close()` only when
    the server acknowledged every frame. A refusal, a refused row (`stream_ack` with `errors`) or a connection lost with a frame
    unacknowledged **ends the stream** with an `AoudaWriteStreamError`, which the next `write()` and every `close()` reject with; no
    frame is sent again. With every frame acknowledged the stream re-opens on the new connection and goes on. See
    [write streams](../clients/typescript.md#write-streams).
  - A frame the server wrote part of and could not finish is answered with an `error` frame
    `WRITE_APPLIED_RESPONSE_FAILED`, never a capacity code with "retry after": a row refused for capacity after earlier rows of the
    frame were written (a frame refused for row security is written one row at a time, so its other rows are stored), or an insert
    transform's copy that failed after the frame's rows were committed. **Do not re-send the frame**: read the table to see what was written.
- Transport strategy:
  - primary WebSocket, optional long-poll fallback for restricted environments. Over the fallback `@aouda/client` sends one stream's
    frames, and one subscription id's `subscribe` and `unsubscribe`, one after another in the order they were made, so they reach the
    server in order; everything else is sent at once. A client that calls `/send` itself must do the same:
    the server handles one stream's frames in the order their requests arrive.
- Bulk loads and TRUNCATE:
  - **A committed TRUNCATE and a committed bulk load are announced**: a `truncated` notice (the client empties its copy of the table) and a
    `loaded` notice (the subscription ends; the client subscribes again, fresh). See [Notices](#notices-truncated-loaded-and-ended). A bulk
    load still emits **no `change` event per row** on the table it loads: the notice is the signal. Up to the previous train a load and a
    TRUNCATE sent a subscriber nothing, and it kept rows that were gone and never saw the loaded ones.
  - A subscriber to a **materialized query's result** does see a load's effect as ordinary `change` events: when the load's pass folds it in,
    or a rebuild publishes, the result's changed groups arrive (a rebuild announces the difference between the old result and the new one).
    A result's subscribers are not sent the `truncated` or `loaded` notice of its source.

Invariants:

- Snapshot-first contract is preserved before incremental delivery.
- Sequence/version continuity is monotonic and is the basis for resume and dedup.
- Authorization filtering is enforced in subscription delivery and write validation paths.
- Long-poll transport negotiates JSON wire mode only.

### Many readers of one subscription (**BL-1384, 0.11.0**)

The official SDKs share identical subscriptions on one client: every subscribe with the same spec (or the same name and canonical arguments) and options
(`conflate`, `orderByIndex`, `atLeast` / `waitMs` / `onExceeded`, a named subscription's `crossPartitionAccess`) reads one server subscription, and the last
reader to leave closes it. The server sees one subscription, so the per-connection and per-identity caps count distinct
feeds, not widgets. A subscribe with `resume_from` never shares, and sharing does not merge subscriptions whose specs or arguments differ. See
[C#](../clients/dotnet.md) and [TypeScript](../clients/typescript.md) for the details (late joiners, per-consumer queues).

### Who may subscribe, and what a subscription sees

A subscription is a read, and it is held to the rules of the HTTP read it mirrors (**BL-1227, 0.9.0**):

- **The same check.** `subscribe` is authorized as `POST /query` is: the principal needs a `read` statement on the table, and for a
  named-query subscription an `execute` statement on **the named query**. A refusal is the code HTTP answers (`AUTH_POLICY_DENIED`,
  `AUTH_CREDENTIAL_MISSING`), sent as an `error` frame for that subscription.
  A write stream (`stream_open`) needs `write` on the table. Up to 0.8.0 a subscribe and a `stream_open` asked nothing of the
  kind, so a credential HTTP refused (a keyless caller, a user who may read nothing) could read, and write, a table over the socket.
- **The same rows.** A subscription's snapshot returns what an HTTP query by the same credential returns — the rows its `read`
  statements' `where`s admit, with the spec's `from.filter` and `where` — and its change events are judged by the same compiled condition the snapshot
  scans with (the [one membership predicate](#one-membership-predicate)), so a live event is delivered exactly when the snapshot would have returned its row. A
  statement whose condition the server cannot evaluate at all admits no row, live as in the snapshot. A live event the server
  cannot judge ends that subscription with an `error` frame `INTERNAL_ERROR` (it was dropped for every subscriber of the table).
  Access is described in [Authorization](../auth/authorization.md).
- **Permissions are re-read on every `subscribe`**, a first subscribe included. A subscribe whose permissions cannot be read is
  **refused** (`PERMISSION_REVOKED`), or refused with a retryable capacity code (`SERVICE_UNAVAILABLE`, `MEMORY_BUDGET_EXCEEDED`, …)
  when the read is refused for capacity — never admitted on a stale answer.
- **A policy change reaches an open subscription on the next event.** After a statement, role or attribute changes, the next event on any table the
  session subscribes to (or its next `subscribe` or `re_auth`) re-keys all of that session's subscriptions before the event is
  delivered: a narrowed one stops receiving what it may no longer see, and one narrowed to nothing, or that no longer passes the
  check, ends with an `error` frame `PERMISSION_REVOKED`. A subscription that is **widened** (a statement added) is
  **not re-snapshotted**: rows that became visible are not pushed, only events from the re-key on. Resubscribe to read the rows
  that were already there.
- **A resume whose policy admits no row is an open stream.** A `subscribe` with `resume_from` whose statements admit no row of the
  table is not refused: it continues offered no event, as a fresh `subscribe` with the same statements gets an empty snapshot and
  stays open, and it widens when the statements do (up to 0.16.0 it ended with `PERMISSION_REVOKED`).
  `PERMISSION_REVOKED` ends a stream when a re-key takes away the rows it admitted — a resumed stream included. The server keeps
  nothing of a closed connection, so a stream whose rows were taken away while it was disconnected resumes open and is offered no
  row, like one that never had any.
- **Audit.** When an unconditional statement decides what a subscription or a write stream reaches, on a table that another statement
  restricts with a `where`, one `unconditional_access` row is written: once per subscribe or resume (operation `subscribe`), once per write stream
  (operation `insert`, on the first batch the statement decides, and again if the deciding statements change), and once for a re-key that newly uses one (operation `rekey`) — **never one per
  event**. The partition waiver alone writes nothing. See [Audit](../auth/authorization.md#audit).

A subscription on a partitioned table needs the same partition filter as a read, or the waiver (`spec.from.crossPartitionAccess`;
[Subscribing across partitions](#subscribing-across-partitions), and
[a subscription that spans partitions](partitioning.md#a-subscription-that-spans-partitions)).

### When the user changes

A realtime connection belongs to the principal that opened it: what is subscribed on it was read as that principal, and the server refuses
another's `re_auth`. In the TypeScript client a sign-in as another user, or a sign-out, therefore ends every subscription
and write stream with `AUTH_SESSION_REPLACED`, and what is made after it is on a new connection; a new token of the same user re-authenticates
the connection, on both transports. See
[When the user changes](../clients/typescript.md#with-authentication). The .NET client does the same: its
subscriptions and write streams end with `AoudaSessionReplacedException` (`AUTH_SESSION_REPLACED`) — see
[When the user changes](../clients/dotnet.md#when-the-user-changes).

### When the database is replaced

A subscription belongs to the database as it was when it subscribed. When the server replaces that database's engine while it runs, the
subscription ends with an `error` frame naming it, on the open connection: the connection, its other subscriptions and its write streams
stay open, and the subscription's slot under the connection and identity limits is free again. Over WebSocket and long-poll alike.

| What happened to the database | The code | Sent |
|---|---|---|
| A set restore (`POST /admin/backup/restore/{id}`), and the database is open after it | `SUBSCRIPTION_DATABASE_REPLACED` | when the restore has finished — the databases reopened, the restored members registered, the declared access converged — so a subscribe sent at once is admitted. A restore that failed or was cancelled after it stopped the engines ends them too |
| A restore after which the database did not open (it is quarantined) | `DATABASE_QUARANTINED` | when the restore has finished |
| Quarantined (`POST /api/databases/{db}/quarantine`) | `DATABASE_QUARANTINED` | at the quarantine; an unquarantine does not bring the subscription back |
| Dropped (and perhaps created again) | `DATABASE_NOT_FOUND` | at the drop |
| A replica's checkpoint install | `SUBSCRIPTION_DATABASE_REPLACED` | when the database opens again; `DATABASE_NOT_FOUND` if it has not 60 seconds after it closed |

The code is the database's state when the end is sent, not the operation's name: a quarantine followed at once by an unquarantine, or a
drop followed at once by a create, can end the subscription with `SUBSCRIPTION_DATABASE_REPLACED`, because the database is open again by
then. Handle all three codes at any point of a subscription's life.

- **Once per subscription, after the last snapshot page it was sent.** A subscription still receiving its snapshot gets the end instead
  of `snapshot_complete` — or right after it, when the replacement came while `snapshot_complete` was being sent; the snapshot it
  completed is the replaced engine's, so treat the two alike. One caught before it was registered gets the end instead of its snapshot.
  Nothing of the replaced engine follows it.
- **On `SUBSCRIPTION_DATABASE_REPLACED`, subscribe again with no `resume_from`**: a fresh snapshot of the new engine. Its versions may be
  lower than the ones you held — a version belongs to one engine's stream — so do not drop a snapshot or a change for a lower version.
  Both SDKs do this by themselves: [`@aouda/client`](../clients/typescript.md#when-the-database-is-replaced) and
  [`Aouda.Client`](../clients/dotnet.md#limits-refusals-and-reconnects-bl-1383-0110).
- **On `DATABASE_QUARANTINED` or `DATABASE_NOT_FOUND`** the database has no engine any more: whether and when it comes back is the
  operator's. Both SDKs end the subscription with the code.
- **A subscription opened after the replacement hears every change.** Up to 0.17.1 every subscription of a database whose engine was
  replaced — and every one opened on it afterwards — got its snapshot and then no change until the server restarted, and one open across
  the replacement stayed open and silent.
- **A resume names its stream**. A `resume_from` with the `resume_stream` of an engine closed since — a
  replaced one, or one reopened by a server restart — is answered with a **fresh snapshot** of what the database holds now, under the new
  stream; it is never told "current" any more. Up to 0.17.1 a bare `resume_from` into such an engine was answered as current or as an
  empty replay, so what the client missed was lost and rows a restore removed were kept. Both SDKs keep and send the stream by themselves.
- **A subscription ends with its table**. A `DROP TABLE`, a rename (the old name) and a materialized query's
  drop end every subscription of the name — the table's, a named query's on it, the result's — with `TABLE_NOT_FOUND`, once, after
  the last snapshot page; the connection stays open. A table made again under the name is another table: subscribe to it again. A
  materialized result's **publication** ends nothing. Up to 0.17.1 a subscription received the recreated table's rows (judged by the
  dropped table's policy), and a renamed table's subscription went silent. A `TRUNCATE` does not end a subscription: it is a `truncated`
  notice ([Notices](#notices-truncated-loaded-and-ended), BL-1066).

### Notices: `truncated`, `loaded` and `ended`

A **notice** is a change-stream message that names no row. Four exist: `horizon` and `range_delete`
([below](#horizons-and-range-deletes)) and the two a TRUNCATE and a bulk load send, `truncated` and `loaded`. One set of rules covers
all four:

| Rule | What it means |
|---|---|
| **Sequenced** | A notice takes the next change-event sequence of the database and goes through the table's resume buffer. Its `version` is that sequence; a client resumes from a notice as from a `change` (except an ended one, below). |
| **Tokened** | It carries `token` when the server can encode one: the consistency token of the log at or past the commit that made it, so a read at that token observes what the notice announces. |
| **Past the filter, not past the deny** | It goes to every subscription of the table that is not denied the table, whatever its `where`, `from.filter` or row rule: it names no row, so there is nothing to filter. It therefore carries nothing computed from rows — no count, no value, no key — only what the statement or the job named (a column, a time, a job id). |
| **Replayed** | A resume replays it in order, and an embargo release delivers it. |
| **Never conflated away** | A conflated subscription sends everything it holds before it sends a notice, so a held update is never delivered after the notice that removed its row. |
| **Not a materialized query's** | A materialized result reacts to its source's TRUNCATE or load as it always did (marked stale, rebuilt); its subscribers see the rebuild's difference as `change` events, and are sent no `truncated` or `loaded`. |

A notice whose `version` is not above the subscriber's snapshot is never sent to it: the snapshot already reflects it. Where each sits in the
stream, and what a read at its token sees:

| Message | Position in the table's change stream | A read at its `token` sees | A resume from an earlier version |
|---|---|---|---|
| `change` | its commit's | the change | replays it |
| `range_delete` | inside its statement's commit | the rows below the cutoff gone | replays it |
| `horizon` | after the horizon's publish | the rows below the horizon gone | replays it |
| `truncated` | inside the TRUNCATE's commit, between the changes committed before it and after it | an empty table, plus what committed after it | replays it; applied in place |
| `loaded` | after the load's commit point, before its call returns | the loaded rows | replays it; it ends the subscription |

#### `truncated`

One per committed TRUNCATE (an edge table's TRUNCATE sends it too). A TRUNCATE that fails sends nothing.

```json
{ "type": "truncated", "id": "sub-1", "table": "quotes", "version": 46, "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213" }
```

| Member | Meaning |
|---|---|
| `type`, `id` | `"truncated"`, and the subscription |
| `table` | the table that was truncated (the subscription's own table) |
| `version` | the notice's change-event sequence |
| `token` | the notice's consistency token, omitted when the server cannot encode one |
| `ended` | `true` only when the subscription ended with it (below); omitted otherwise. A `truncated` notice is applied in place on every subscription a `Live` spec can make, so it is not sent ended today |

**What a client does:** empty its copy of that table, and stay subscribed. Its horizon floor is unchanged (a TRUNCATE does not move a horizon).
Every `change` with a larger `version` applies as usual: a row inserted after the TRUNCATE arrives after the notice and stays.

#### `loaded`

One per committed bulk load **and table it wrote rows into**: a load into three tables sends one `loaded` on each, a table it wrote no row into
gets none, an aborted job sends nothing, and an idempotent retry answered from the journal commits nothing and sends nothing.

```json
{ "type": "loaded", "id": "sub-1", "table": "trades", "job": "6f1c0b9e8a7d4c5b9a3e2d1c0b9a8f7e", "version": 47, "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213", "ended": true }
```

| Member | Meaning |
|---|---|
| `type`, `id` | `"loaded"`, and the subscription |
| `table` | the table the job wrote |
| `job` | the bulk-load job id, as [`:begin`](bulk-load.md) answers it (`jobId`): an identifier only, which grants nothing |
| `version`, `token` | as `truncated`; the token is at or past the job's closing frame |
| `ended` | always `true` |

A `loaded` notice carries **no row count**: it reaches every subscriber not denied the table, whatever its row rule, so a count would tell a
subscriber who is allowed one tenant's rows how many rows every tenant loaded. The fresh snapshot gives each subscriber its own.

**It is published first thing past the load's commit point** — the closing frame durable and the rows visible to a read — **before** the
write-concern wait and before `:commit` answers. A load whose write-concern wait then times out has published it; its idempotent retry
publishes nothing more. (A load whose catalog registration is still being retried publishes when its record lands, because its rows are not
visible before.) A caller that commits a load and then writes a row sees `loaded` before that row's `change`.

**Why the subscription ends, and what it costs.** A `change` per loaded row through the resume buffer would be millions of events for one job
and would evict every other subscriber's resume window. A notice that left the subscription open would leave every client that does not
handle it holding a silently incomplete set. So the subscription ends, visibly, and the client subscribes again. Every subscriber of a loaded
table therefore takes a fresh snapshot after a job: it is bounded by the snapshot cap (`SNAPSHOT_TOO_LARGE`) and the read governor, paged, and
spread by the subscribe rate limit (`SUBSCRIBE_RATE_EXCEEDED`, after which the SDKs retry at the `retry_after_ms` the server names).

#### `ended`: the server ended the subscription

Every notice can carry `ended` (a boolean, written only when `true`). **`ended: true` means the server has unregistered the subscription
after this message**, as it does after a `gap`: no further message comes for this `id`, and its place under the per-connection and
per-identity limits is free again, so the client's new `subscribe` cannot meet `SUBSCRIPTION_LIMIT_EXCEEDED` for its own sake.

| Notice | `ended` |
|---|---|
| `loaded` | always `true` |
| `horizon`, `range_delete` | `true` when the subscription's `select` does not keep the notice's column **under its own name**: the column is not selected, it is renamed (`Ts` as `T`), or an output that is not that column carries its name (`dateTrunc('day', Ts)` as `Ts`). The client applies a notice by comparing the named column of each row it holds with the notice's time, and a value that is not the column's would drop the wrong rows. A named subscription is judged by its definition's `select`, with names compared as written (ordinal). Otherwise omitted |
| `truncated` | omitted: it needs no column |

The decision is made for each subscription, so two subscriptions of one table can receive the same notice with a different `ended`.

```json
{ "type": "horizon", "id": "sub-candles", "column": "Minute", "horizon": "2026-10-09T00:01:00Z", "version": 100057, "ended": true }
```

**What a client does after an ended notice: discard the rows it holds and subscribe again, fresh — with no `resume_from`.** This is not a
`gap`'s recovery, which resumes. **An ended notice's `version` is not a resume point**: a client that resumed from it would be served the
buffer's events after the notice and never the rows the notice announced (for `loaded`, the whole load). The server cannot tell such a resume
from a legitimate one, so the rule is the client's. A resume that replays an ended notice stops there: the notice is the last message of that
subscription.

**Both SDKs do this for you.** On a notice with `ended: true`, `Aouda.Client` delivers the notice and then subscribes again fresh by itself (as
it does on `SLOW_CONSUMER`), and `@aouda/client` does the same with the same id; the application sees the notice and then a new `snapshot`. The
shared subscriptions clear their held rows on a `truncated` and forget their snapshot on an ended notice, so a late joiner waits for the fresh
one. See [C#](../clients/dotnet.md) and [TypeScript](../clients/typescript.md).

| A client receives | It does |
|---|---|
| `truncated` | empties its copy of that table; stays subscribed |
| `horizon`, `range_delete` without `ended` | drops the rows the notice names ([below](#horizons-and-range-deletes)); stays subscribed |
| any notice with `ended: true`, `loaded` included | discards its rows; subscribes again with no `resume_from`; uses the new snapshot |

### Horizons and range deletes

(**Horizon, 0.5.0**) Some tables drop old rows without a row event per row: a **windowed materialized query's result**
(its window, see [Materialized Queries](materialized.md)) and a **table with retention** ([Retention](retention.md)). Each has a
**horizon** — an instant below which its rows are gone — and it only rises. And a `DELETE` before a time on a table **without**
retention deletes a whole range in one statement. A subscriber learns about all three from **notices**: messages that name a
column and a time, not rows.

**The snapshot carries its horizon.** When the subscribed table has a horizon, `snapshot_complete` gains `horizon` (ISO-8601 UTC, in the column's row
form, [below](#the-time-of-a-notice)) and `horizon_column`. The horizon is read after the snapshot, so for a moment the snapshot can hold a row
below it; a `horizon` message then follows. Apply the snapshot's horizon to its rows as you would a notice — drop every row whose
column lies below it or is null. Both fields are omitted for any other table.

```json
{
  "type": "snapshot_complete",
  "id": "sub-candles",
  "version": 100040,
  "row_count": 2880,
  "stream": "7d0c3f5e9a2b4c61b8e0f1a2d3c4b5a6",
  "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213",
  "horizon": "2026-10-09T00:00:00Z",
  "horizon_column": "Minute"
}
```

**A windowed result's snapshot is its stored part** — the rows at or after its horizon. Nothing below the horizon is computed for a
subscription: no change event would ever maintain it (maintenance builds nothing below the horizon), and computing it was unbounded
at subscribe. A named-query subscription's `total_matches` counts the same stored part. An HTTP read of the result is still complete:
the part below the horizon is computed from the source there (`stats.windowCompletionRows`).

**`horizon` — the floor rose.** Sent once per published advance of the table's horizon: a windowed result's clock advance, a
retention table's clock advance, or a `DELETE` before a time on a table with retention (an early expiry).

```json
{ "type": "horizon", "id": "sub-candles", "column": "Minute", "horizon": "2026-10-09T00:01:00Z", "version": 100057 }
```

Drop every held row whose `column` is below `horizon` **or is null**, and keep no later row below it. No row event is sent for the
expired rows.

**`range_delete` — rows below a time were deleted.** Sent once for a `DELETE` whose whole predicate was `column lt X` (`before` is
`X`) or `column lte X` (`before` is the successor of `X` at the column's resolution — one tick for a `Timestamp`, one day for a
`Date`) on a table **without** retention.

```json
{ "type": "range_delete", "id": "sub-trades", "column": "Ts", "before": "2026-07-01T00:00:00Z", "version": 100060 }
```

Drop every held row whose `column` is below `before`. A row with a null time was **not** deleted — keep it. No horizon is installed:
rows that arrive after the notice are live whatever their time, so do not filter later rows by it. No per-row delete event is sent.

**Ordering and resume.** Both notices take a change-event sequence number (`version`) and are ordered in the table's change stream
like any `change`: a `range_delete` is emitted inside the statement's commit, so a row inserted after the statement — even with a time
below `before` — arrives after the notice. Both carry `token` when the server can encode one. Both are kept by the resume buffer and
replayed in order on `resume_from`; a resume that falls back to a fresh snapshot gets one that carries the current horizon.

**Who receives them.** Every subscriber of the table that is not denied it. A notice names no row, so the subscription's `from.filter` and
`where`, a named query's bound `where` and row-level security do not apply to it.

**A notice can end the subscription.** A subscription whose `select` does not keep the notice's column under its
own name cannot apply it to the rows it holds, so the notice carries `ended: true` and the server has unregistered the subscription: the
client subscribes again, fresh ([Notices](#ended-the-server-ended-the-subscription)).

**Conflation.** A conflated subscription sends what it holds before it sends a notice, so a held change from before a range delete
never arrives after it.

**Embargo.** A subscription read through an embargoed statement (`embargoSeconds`, see
[Authorization](../auth/authorization.md#embargo)) holds each change until its row time is old enough, and its notices go through the
same hold. A held change the notice covers is never released after it: a held insert is dropped, and a held
change to a row you hold is dropped when the notice covers your copy too, or becomes a `delete` of your copy when the statement removed
the row. The notice's time is never inside the embargo window: when it is later than your cutoff — `now − embargoSeconds` plus one
tick at the send (for a `Date` column, the next day at midnight UTC) — it is sent with the cutoff instead. Every row you were given
lies below the cutoff, so you drop exactly the rows the statement's time would have dropped. A subscription whose embargo releases
nothing (a table with no row time) gets no notice that leaves it open (no `truncated`, `horizon` or `range_delete`); one that ends it is sent, with its time at the earliest instant. Up to 0.16.0 the notice was sent at once with the statement's time, and a held row
it covered could arrive after it — a row the server no longer had.

The other notices go through the hold too. A `truncated` notice drops every change the hold still holds for the
subscription, and is sent. A notice that **ends** the subscription (`loaded`, or a `horizon` or `range_delete` that carries `ended: true`)
is sent even by a hold that releases nothing, with its time clamped to the earliest instant, since the hold has released no row and must
show no time; nothing held is released after it.

<a id="the-time-of-a-notice"></a>
**Times.** A notice's time is written as the rows carry the column. A `Timestamp` is ISO-8601 text in UTC with `Z` and
the shortest fraction (`"2026-10-01T00:30:00.123Z"`; up to seven places, exact to the tick), and a `Date` is `yyyy-MM-dd`: **the first day at or
after the cutoff**, so that a held row whose day is below the text is exactly a row whose midnight is below the cutoff. Rows carry the
same forms ([Values in a subscription](#values-in-a-subscription)), so a client compares a row's value with a notice's time as the same
kind of text, at full precision — the SDK helpers below do. So that a client can tell a day from an instant, a notice on a `Date` column
carries `"column_type": "date"` (and `snapshot_complete` `"horizon_column_type": "date"`); both are omitted for a `Timestamp`.

**Dropping rows in the client.** `Aouda.Client`: a `SubscriptionEvent` has `Type` `"horizon"`, `"range_delete"`, `"truncated"` or `"loaded"` (`IsHorizon`,
`IsRangeDelete`, `IsTruncated`, `IsLoaded`), `Horizon` (a snapshot's, or a `horizon` event's), `Before` (a `range_delete`'s), `Column` and `ColumnType`
(`"date"` on a `Date` column), `Table` and `Job` (a `truncated`'s and a `loaded`'s) and `Ended`; `evt.Removes(row)` says whether a held row goes
(every row, on a `truncated` and on any notice that ended the subscription). The typed `SubscriptionEvent<T>` carries the same, with `Removes(row, r => r.Ts)`.

```csharp
await foreach (var evt in client.GetTable("trades").SubscribeAsync())
{
    if (evt.IsSnapshot)
        held = evt.Rows!.Where(row => !evt.Removes(row)).ToList();   // drop what lies below evt.Horizon, when the table has one
    else if (evt.IsHorizon || evt.IsRangeDelete || evt.IsTruncated)
        held.RemoveAll(row => evt.Removes(row));                    // a truncated notice removes every row
    else if (evt.IsLoaded)
        held.Clear();                             // the subscription ended: the client has subscribed again, and a snapshot follows
    else
        Apply(held, evt);                         // insert / update / delete, as before
}
```

`@aouda/client`: the `subscribe` options take `onHorizon(event)`, `onRangeDelete(event)`, `onTruncated(event)` and `onLoaded(event)`
(`SubscriptionHorizonEvent`, `SubscriptionRangeDeleteEvent`, and the two **Query-3** notices); the async iterator yields the same
events (`type: "horizon"`, `"range_delete"`, `"truncated"`, `"loaded"`), and its snapshot
event carries `horizon` and `horizonColumn` (and `horizonColumnType: "date"` on a `Date` column; the notices carry `columnType`).
`applyNotice(rows, event)` returns the rows a notice keeps (none, for a `truncated`); `noticeRemoves(row, event)` answers for one row. Apply it to the
snapshot too (`applyNotice(rows, snapshotEvent)` in the async iterator). In the callback style the fourth argument of `onSnapshot(rows, version, totalMatches, snapshot)` is that snapshot event, with `horizon`,
`horizonColumn` and `horizonColumnType` (before it the callback received no horizon, and a callback-only client
dropped those rows at the next `horizon` message instead).

```typescript
import { applyNotice } from "@aouda/client";

let rows: Trade[] = [];
const sub = client.query("trades").subscribe({
  onSnapshot: (snapshot, _version, _total, event) => { rows = applyNotice(snapshot, event); },
  onChange: (event) => { /* insert / update / delete, as before */ },
  onHorizon: (event) => { rows = applyNotice(rows, event); },
  onRangeDelete: (event) => { rows = applyNotice(rows, event); },
  onTruncated: (event) => { rows = applyNotice(rows, event); },   // [] : empty your copy
  onLoaded: () => { rows = []; },                                  // the SDK subscribes again; onSnapshot follows
});
```

**An older client** ignores messages it does not know (both SDKs drop a `type` they do not know), so its cache keeps rows the server no longer
returns until it subscribes again. There is no compatibility shim: upgrade the client with the server.

**A `TRUNCATE` is a notice too**: `truncated`, applied in place ([Notices](#notices-truncated-loaded-and-ended)).

### Values in a subscription

(**breaking**) A `snapshot` page and a `change` carry the **same value forms as a query's answer** (HTTP API:
[value forms](../reference/http-api.md#data-types)), in JSON and in MessagePack alike. A client reads each message by its own
`column_types`, a map from a column's name (an output name, when the spec has a `select`) to its type, which names every type that the form of
the value alone does not make clear:

| Type | The value on the wire | `column_types` names the column |
|---|---|---|
| `Byte`, `Int16`, `Int32`, `UInt16`, `UInt32` | a JSON number | no |
| `Int64`, `UInt64` | a JSON number; its digits are exact on the wire | **only when a value in the message lies outside ±(2⁵³ − 1)**: a reader that parses JSON numbers as doubles rounds such a value, so the message says to take it from its text. MessagePack carries it as a 64-bit integer |
| `Float32`, `Double` | a JSON number when finite; **`"NaN"`, `"Infinity"` or `"-Infinity"`** (a JSON string) when not. A null is `null` | **only when a value in the message is non-finite** (`Double` or `Float32`), so a reader knows the string is a float |
| `Decimal(p,s)`, any `p` up to 38 | a **string** of the exact value with exactly `s` places and no exponent: `"200.00"`, `"-0.000100"` | always, as `Decimal(p,s)` (`"Decimal(18,2)"`), never a bare `Decimal` |
| `Timestamp` | ISO-8601 text **in UTC with `Z`**, the fraction as long as the value needs and at most seven places (exact to the 100-ns tick): `"2026-12-01T06:00:00Z"`, `"2026-11-30T15:30:00.1234567Z"`. It is not a tick count | always, as `Timestamp` |
| `Date` | `yyyy-MM-dd` text. It is not a day number | always, as `Date` |
| `Bool`, `String`, `Guid` | `true` / `false`, a string, the canonical string | no |
| an array column | a JSON array (a `Byte[]` as one base64 string), by element type | always, as its type (`"Double[]"`) |
| an `Expression` (formula) column | the formula's JSON object | always, as `Expression` |

A message with none of these columns has no `column_types`, so a table of plain integers and strings is unchanged. **A column named there
holds that type; a column not named holds a scalar of the form its value shows.** A delete's `key` is typed the same way: a primary key that
is a `Timestamp` is named. This holds on a named subscription, on a table subscription with a `select`, and on a held change an embargoed
subscription releases as a delete.

```json
{ "type": "change", "id": "sub-orders", "op": "insert",
  "row": { "id": 108, "amount": "75.50", "placedAt": "2026-12-01T06:00:00.5Z" }, "version": 458,
  "column_types": { "amount": "Decimal(18,2)", "placedAt": "Timestamp" } }
```

**MessagePack carries these same forms.** It is converted from the JSON ones: a decimal is a `str`, a `Timestamp` and a `Date` are `str`, and a
non-finite float is `"NaN"`, `"Infinity"` or `"-Infinity"` as in JSON. Only a column-batch frame (a query answer, a bulk load) carries IEEE
values, which need no string. An array element stays finite: a `NaN` or an infinity inside an array is refused, as it is on a write.

The SDKs read each message by these names and give typed values; a cell that is not its type's form ends the subscription with an error that
names the column.

- **`Aouda.Client`**: a `Timestamp` is a `DateTime` of kind `Utc`, exact to the tick, in the snapshot and in each
  change's `Row`, `PreviousRow` and a delete's `Key` — also after a reconnect, a resume or a fresh subscribe, and on a named subscription; a
  `Date` is a `DateOnly` (a typed `DateOnly`, `DateOnly?`, `DateTime` or `DateTimeOffset` property takes it, a `DateTime` at 00:00:00 UTC); a
  decimal is a `decimal` when `p ≤ 28` and a `Decimal128` otherwise (a typed property takes either: a narrowing that does not fit is an
  `OverflowException` naming the column); a non-finite float is `double.NaN` or `±double.PositiveInfinity` in a float column and nowhere else.
  A typed subscription (`GetTable<T>().SubscribeAsync()`) fills `DateTime`, `DateTime?` and `DateTimeOffset` (offset zero) properties from a
  `Timestamp`; a `long` property for a `Timestamp` column no longer reads, and a tick count is refused.
- **`@aouda/client`**: a `Timestamp` and a `Date` are kept as **text** by default; a decimal is a string; a
  non-finite float is `NaN` or `±Infinity`; an `Int64` or `UInt64` outside ±(2⁵³ − 1) is a `bigint` (when the message names the column, in both
  wire modes). An option, `dates: 'text' | 'date' | 'temporal'`, chooses the representation of a `Timestamp` and a `Date` alike for reads, frames
  and subscriptions. The helpers `applyNotice` and `noticeRemoves` compare times exactly (a `Date` at its millisecond: a row the server keeps
  is never removed because a `Date` rounded its time down).

Details per SDK: [C#](../clients/dotnet.md), [TypeScript](../clients/typescript.md). The forms of a query's answer are the HTTP API's
[Timestamp semantics](../reference/http-api.md#timestamp-semantics).

### Array columns in a subscription (**BL-035, 0.9.0**)

(**BL-035, 0.9.0**) A table or named-query subscription delivers an [array column](array-columns.md) as an array, a `Byte[]` as base64
text (MessagePack and long-poll alike) and **tells the client which columns are arrays**: every `snapshot` and `change` message that holds an array
column names it in `column_types`, a map from the column's name to its type (`{"Rates":"Double[]"}`; the table above). **A column named there holds an
array of that type; a column not named holds a scalar.** A `where` or `from.filter` on an array column, or a `conflate.key` on one, is
refused with an `error` message, code `ARRAY_COLUMN_UNSUPPORTED`. The SDKs read `column_types` and give typed arrays (`Float64Array`,
`double[]`, …). Details: [Array columns — reading](array-columns.md#subscriptions-long-poll-and-materialized-queries).

## 2.8 How delivery, resume and fallback work

High-level runtime flow:

1. Each commit publishes **one change batch** to the table's change stream; the table's resume buffer keeps whole batches, and per-row events
   are built from a batch only when a subscriber or a resume reads them (**ColumnarCore S09, 0.2.0**).
2. The server fans each event out to a per-subscription queue.
3. A subscription's membership predicate (the caller's row rule, `from.filter` and `where`, [2.5](#one-membership-predicate)) decides whether
   the event reaches it, and `select` shapes the `change` it receives.
4. A write stream's frames are validated for mode, sequence and security, written, and acknowledged with `stream_ack`.
5. Client transports maintain reconnect behavior and re-subscribe or re-open.

### Subscribe: a snapshot, then live changes

1. The client sends `subscribe` with an `id` and a `spec` or a `name`.
2. The server reads and binds the spec (the `Live` restriction, the caller's `read` statements), and **registers the subscription before it reads
   the snapshot**, so no change committed during the read is lost.
3. It captures the current change sequence and reads the snapshot under the membership predicate, in `Aouda:WebSocket:SnapshotPageSize`
   pages: `snapshot` messages sharing one `version` and `token`, then `snapshot_complete` with `version`, `row_count`, `stream` and, for a
   table with a horizon, `horizon` and `horizon_column`.
4. The subscription then receives live `change` messages with a higher sequence only.

### Resume from a reconnect

1. A re-subscribe includes `resume_from` and `resume_stream` (the `stream` of the last `snapshot_complete` or `resume_outcome`), both or
   neither. Either alone, an empty `resume_stream`, a negative `resume_from`, or a `resume_from` above the named stream's current sequence
   (a number that stream never issued) is refused `INVALID_REQUEST` at its `path`, before anything is registered: a live subscription of
   the same `id` stays live (**Freeze-1, next train**).
2. The server re-reads the caller's statements if the permission version changed.
3. A `resume_stream` that is not the engine's stream now is a fresh subscribe: `resume_outcome` `snapshot` / `RESUME_STREAM_NOT_CURRENT`,
   then the snapshot. A caller with an embargo on the table never resumes (its events are held by row time): `resume_outcome` `snapshot` /
   `RESUME_EMBARGOED`, then the snapshot. A `resume_from` below the table's history floor — the stream's opening sequence, or where a drop
   of the name forgot its buffer — is expired (step 4) (**Freeze-1, next train**).
4. The server compares the resume version with the current sequence, and says which it chose in one `resume_outcome` message before
   anything else of the subscription (**Freeze-1, next train**):
   - at-current -> `resume_outcome` `resumed` (`stream`, and `version` = your `resume_from`), then live changes only,
   - replay available -> `resume_outcome` `resumed`, then the buffered events (changes **and notices**, in order), then live,
   - replay expired -> `resume_outcome` `snapshot` / `RESUME_EXPIRED`, then a fresh snapshot.
     A server keeps a table's changes for replay only once a subscription on that server has watched the table;
     writes before that are not retained, so a `resume_from` older than them is expired and gets the snapshot
     rather than an empty replay (**ColumnarCore S09, 0.2.0**); on an embedded engine the same holds until an
     `OnTableChange` handler (or `NoteExternalChangeListener`) listens to the table. A single write larger than the replay buffer's
     capacity is not retained either: a `resume_from` from before its end gets the snapshot (**BL-723, 0.2.0**).
5. The consumer continues with a sequence gate that avoids duplicates across the boundary — within one stream: a fresh snapshot of another
   stream has lower numbers, and is never dropped for them.

A replayed notice that ends the subscription (`ended: true`) ends the replay: it is the subscription's last message, and the client
subscribes again fresh ([Notices](#ended-the-server-ended-the-subscription)).

`resume_outcome` is not the subscription's last word: what can end a fresh subscribe after it is admitted (`SNAPSHOT_OVERFLOW`, a plan
refusal while the snapshot runs, `SUBSCRIPTION_DATABASE_REPLACED`) still ends a resume after the outcome, and a client discards the outcome
with the subscription. Its `reason` list is closed for protocol 6; read it as a string all the same. Both SDKs read the message: on a served
resume they take its `stream` and `version`, and on one that was not served the snapshot event carries the reason (`ResumeNotServed` in
.NET, `resumeNotServed` in TypeScript) (**Freeze-1, next train**).

### Streaming write frames

1. The client opens a stream (`stream_open`) with a mode (`insert` / `upsert`).
2. The server validates the stream id and the target table.
3. Each `stream_rows` frame is read as column arrays (**Lead S12, 0.6.0**; a frame with `rows` is refused `ROW_OBJECTS_UNSUPPORTED`), and the
   server enforces:
   - batch limits and payload limits,
   - sequence continuity,
   - the backpressure decision (accept, reject, close),
   - the `write` statements' row conditions, on every row.
4. Accepted rows are inserted or upserted; the server emits `stream_ack` with `through` and optional row errors.
5. `stream_close` closes the stream and removes its state, answering `stream_closed`.

### Long-poll fallback

1. The client's fallback transport calls `POST /api/databases/{db}/stream/longpoll/connect`.
2. The server authenticates as it does for a WebSocket handshake and creates a long-poll session.
3. The client sends streaming messages to `/send`; the server routes them as it routes a socket's. (**MemExact, next train**) A `subscribe`'s
   `/send` is answered once its snapshot waits for a poll to take a page; the rest of the snapshot comes through polls, a page at a time.
   Every `/send` is answered once a message it makes waits for a poll (a resume's missed changes past `SlowConsumerMaxBufferedBytes`, an
   ack): a client that awaits a `/send` before it polls again is not cut `SLOW_CONSUMER`. An `unsubscribe` sent while its subscription's
   snapshot or resume is still being sent ends it and is answered `unsubscribed` at once.
4. The client polls `/poll` to receive batched server messages or a heartbeat.
5. On disconnect or expiry the session is removed, and the client's reconnect logic establishes the transport again.

## 2.9 Why Aouda is different (differentiators)

| Capability question | Typical systems | Aouda approach | User impact |
|---|---|---|---|
| Is live data push a first-class query/write path? | Often separate event bus or polling add-on | Built-in bidirectional streaming protocol tied to table operations | Fewer moving parts for app-level real-time behavior |
| How does reconnect continuity work? | Often opaque reconnect, app-level patching required | Versioned events + `resume_from` + buffer replay/fallback snapshot | Predictable client recovery model |
| Is multi-transport support built in? | Usually WebSocket only or external gateway needed | WebSocket primary with built-in long-poll fallback and MessagePack mode | More deployment compatibility with constrained networks |
| Are client SDKs symmetric for streaming primitives? | Often one SDK gets full support first | .NET and TypeScript both expose subscribe + write stream with reconnect support | Easier multi-platform app parity |

## 2.10 Configuration and settings reference (complete surface)

| Setting | Type | Default | Allowed values | Where set | Notes |
|---|---|---|---|---|---|
| `Aouda:WebSocket:EnableCompression` | bool | `true` | `true/false` | server config | Enables compressed WS accept context |
| `Aouda:WebSocket:EnableMessagePack` | bool | `true` | `true/false` | server config | If `false`, `wire_mode=msgpack` auth is rejected |
| `Aouda:WebSocket:MaxConnections` | int | `10000` | `>=1` | server config | Global connection cap (`CONNECTION_LIMIT_EXCEEDED`, a plain `error` frame before authentication; long-poll `connect` 429) |
| `Aouda:WebSocket:MaxConnectionsPerIdentity` (**BL-1383, 0.11.0**) | int | `16` | `>=1` | server config | Live connections (WebSocket and long-poll) per identity; enforced in the handshake, after identity resolution and before `auth_ok`, as an `auth_error` with `IDENTITY_CONNECTION_LIMIT_EXCEEDED` (long-poll `connect`: 429, same code). A public-key identity includes the remote address; a no-auth database has no limit |
| `Aouda:WebSocket:SubscribeRate:Burst` / `RefillPerSecond` (**BL-1383, 0.11.0**) | int / number | `512` / `32` | `>=1` / `>=0` | server config | Per-identity token bucket on subscribe attempts (one refused for another reason still costs a token); both listeners and long-poll `/send`; independent of `IdentityQuota:Enabled`. Over it: `SUBSCRIBE_RATE_EXCEEDED` with `retry_after_ms` |
| `Aouda:WebSocket:IdleTimeout` | timespan | `00:05:00` | positive | server config | Idle close threshold |
| `Aouda:WebSocket:LongPollWaitTimeout` | timespan | `00:00:25` | positive | server config | Max long-poll block |
| `Aouda:WebSocket:LongPollSessionIdleTimeout` | timespan | `00:02:00` | positive | server config | Session expiry threshold; an abandoned session is swept |
| `Aouda:WebSocket:LongPollMaxQueuedMessages` | int | `1000` | `>=1` | server config | Queue size per long-poll session; past it `SLOW_CONSUMER` and the session ends. Snapshot pages are not counted in it. (**MemExact, next train**) Also bounded by bytes: `SlowConsumerMaxBufferedBytes` |
| `Aouda:WebSocket:SlowConsumerMaxBufferedBytes` | int | `1048576` | `0` (off) or more | server config | Bytes held per session for a client that has not taken them — a WebSocket's pending sends; long-poll's queued changes, acks and errors (**MemExact, next train**), snapshot pages apart; past it `SLOW_CONSUMER` and the session ends (on long-poll once no poll has taken anything for `LongPollWaitTimeout`; until then the message waits); a single message larger than it is sent when nothing is pending |
| `Aouda:WebSocket:LongPollMaxBatchSize` | int | `128` | `>=1` | server config | Max messages per poll response |
| `Aouda:WebSocket:StreamingWrites:SoftPendingRows` | int | `5000` | positive | server config | Soft row backpressure threshold |
| `Aouda:WebSocket:StreamingWrites:ResumePendingRows` | int | `2500` | positive | server config | Unpause row threshold |
| `Aouda:WebSocket:StreamingWrites:HardPendingRows` | int | `10000` | positive | server config | Hard stream close threshold |
| `Aouda:WebSocket:StreamingWrites:SoftPendingBytes` | int | `4194304` | positive | server config | Soft byte backpressure threshold |
| `Aouda:WebSocket:StreamingWrites:ResumePendingBytes` | int | `2097152` | positive | server config | Unpause byte threshold |
| `Aouda:WebSocket:StreamingWrites:HardPendingBytes` | int | `8388608` | positive | server config | Hard byte close threshold |
| `Aouda:WebSocket:MaxSnapshotRows` | int | `100000` | an integer | server config | Hard cap on a subscription's snapshot rows: more member rows than this (or a spec `limit` above it) fails the subscribe `SNAPSHOT_TOO_LARGE` rather than truncating |
| `Aouda:WebSocket:SnapshotPageSize` | int | `10000` | an integer | server config | Rows in one `snapshot` message |
| `Aouda:WebSocket:MaxMessageBytes` | int | `4194304` | `>=65536` | server config | Max bytes of one client message after authentication (a WebSocket message, a long-poll `/send` body); past it `MESSAGE_TOO_LARGE`, never read. Before authentication the bound is 64 KiB, fixed. Raise it with `MaxBatchBytes` |
| `Aouda:WebSocket:StreamingWrites:MaxBatchRows` | int | `1000` | positive | server config | Max rows per `stream_rows` |
| `Aouda:WebSocket:StreamingWrites:MaxBatchBytes` | int | `1048576` | positive | server config | Max payload bytes per `stream_rows` |
| `Aouda:WebSocket:StreamingWrites:AckInterval` | timespan | `00:00:00.500` | positive | server config | Ack interval |
| `.NET WebSocketTransportOptions.WireMode` | enum | `Json` | `Json`,`MessagePack` | client options | Preferred mode in auth handshake |
| `.NET WebSocketTransportOptions.EnableCompression` | bool | `true` | `true/false` | client options | Client compression request behavior |
| `.NET WebSocketTransportOptions.EnableLongPollFallback` | bool | `true` | `true/false` | client options | Fallback enabled |
| `.NET WebSocketTransportOptions.ReconnectBaseDelay` | timespan | `1s` | positive | client options | Reconnect backoff base |
| `.NET WebSocketTransportOptions.ReconnectMaxDelay` | timespan | `30s` | positive | client options | Reconnect delay cap |
| `.NET WebSocketTransportOptions.ReconnectMaxAttempts` | int | `0` | `0` or positive | client options | `0` means unlimited |
| `.NET WebSocketTransportOptions.KeepAliveInterval` | timespan | `30s` | positive | client options | Client WS keepalive |
| `.NET WebSocketTransportOptions.ReceiveBufferSize` | int | `65536` | positive | client options | Receive buffer |
| `.NET WebSocketTransportOptions.LongPollWaitTimeout` | timespan | `25s` | positive | client options | Long-poll wait in fallback |
| `TS streaming.wsFactory` | function | platform `WebSocket` | `(url) => WebSocket` | `AoudaClientOptions.streaming` | Makes the socket (**NativeClients, 0.4.0**; `enableCompression` removed) |
| `TS streaming.wireMode` | string | `"json"` | `"json"`, `"msgpack"` | `AoudaClientOptions.streaming` | WS wire mode |
| `TS streaming.enableLongPollFallback` | bool | `true` | `true/false` | `AoudaClientOptions.streaming` | Enables fallback wrapper |
| `TS streaming.longPollWaitMs` | number | `25000` | positive | `AoudaClientOptions.streaming` | TS long-poll wait |

Configuration precedence and operational notes:

- Server:
  - Bound from `Aouda:WebSocket` and `Aouda:WebSocket:StreamingWrites` config sections.
  - Treated as startup configuration for server processes.
- Client:
  - .NET options set via `AoudaClientOptions.WebSocketTransportOptions`.
  - TypeScript options set via `AoudaClientOptions.streaming`.
- Dynamic vs restart-required:
  - Server config is effectively restart-required.
  - Per-subscription `spec` (or `name` and `args`) and resume values are dynamic request-level values.
- Safety-gated:
  - Unsupported wire modes are rejected at auth handshake.
  - Another protocol version is rejected first, before the credential (`PROTOCOL_VERSION_UNSUPPORTED`).
  - Batch size/bytes and sequence continuity are validated per frame.
- Deprecated/reserved:
  - None flagged as deprecated in current code for streaming options.

## 2.11 API and CLI coverage reference (complete + gap-aware)

### .NET example

A table subscription is a query spec built with `Query.From(…)` (the builder `QueryAsync` takes), or a table handle's
`SubscribeAsync()`, which sends the handle's `Where` calls as the spec's `where`.

```csharp
using Aouda.Client;
using Aouda.Abstractions.Query;                 // Query
using Aouda.Abstractions.Streaming;
using static Aouda.Abstractions.Query.Ex;       // Col, Literal, Eq, …

await using var client = new AoudaClient(new AoudaClientOptions
{
    ServerUrl = "http://localhost:5000",
    DatabaseName = "shop",
    WebSocketTransportOptions = new WebSocketTransportOptions
    {
        WireMode = Aouda.Protocol.Streaming.WireMode.Json
    }
});

// golden: subscribe-table
var paid = Query.From("orders")
    .Where(Eq(Col("status"), Literal("paid")))
    .Select(Col("id"), Col("amount"))
    .OrderBy(Col("amount").Desc())
    .Limit(2)                                   // the snapshot's cap: later changes are not limited
    .Build();                                   // no database: the client sends its own

await foreach (var evt in client.SubscribeAsync(paid))
{
    if (evt.IsSnapshot)
        Console.WriteLine($"snapshot version={evt.Version} rows={evt.Rows!.Count}");
    else if (evt.IsTruncated)
        { /* a TRUNCATE committed: empty your copy of the table and carry on */ }
    else if (evt.IsLoaded)
        Console.WriteLine($"load {evt.Job} ended the subscription; the next event is a fresh snapshot");
    else
        Console.WriteLine($"{evt.Type} version={evt.Version}");
}

await using var ws = await client.GetTable("orders")
    .OpenWriteStreamAsync(WriteMode.Upsert);
await ws.WriteAsync(new Dictionary<string, object?> { ["id"] = 1, ["status"] = "open" });
await ws.CloseAsync();
```

Expected result: the snapshot event is delivered, then changes and notices; the write stream accepts rows and acknowledges progression. After a
notice with `Ended` (`loaded` always) the client subscribes again by itself, fresh, and the application sees the notice and then a new
snapshot.

Common mistake: calling streaming APIs from embedded tables; embedded streaming intentionally throws not-supported.

### TypeScript example

```typescript
import { createAoudaClient, fx, desc } from "@aouda/client";

const client = createAoudaClient({
  serverUrl: "http://localhost:5000",
  database: "shop",
  streaming: {
    wireMode: "json",
    enableLongPollFallback: true,
  },
});

// golden: subscribe-table
const sub = client.query("orders")
  .where(fx.eq(fx.col("status"), fx.lit("paid")))
  .select(fx.col("id"), fx.col("amount"))
  .orderBy(desc(fx.col("amount")))
  .limit(2)                                      // the snapshot's cap: later changes are not limited
  .subscribe({
    onSnapshot: (rows, version) => console.log("snapshot", version, rows.length),
    onChange: (evt) => console.log(evt.type, evt.version),
    onTruncated: () => { /* a TRUNCATE committed: empty your copy; the subscription goes on */ },
    onLoaded: () => { /* a bulk load ended it: the SDK subscribes again, and onSnapshot follows */ },
    onError: (err) => console.error(err),
  });

const stream = await client.table("orders").openWriteStream({ mode: "upsert" });
await stream.write({ id: 1, status: "open" });
await stream.close();
await sub.unsubscribe();
```

Expected result: the callback receives the snapshot and subsequent changes; write stream returns ack progression via `lastAcknowledgedSeq`, and
`close()` resolves once every frame is acknowledged. A subscription is a **query spec**: `client.table(name)` is the write handle and has no
`subscribe`. A named query is subscribed with `client.namedQueries.subscribe(name, args, options)`.

Common mistake: expecting exactly-once semantics and not deduping by version after reconnect.

### HTTP/protocol examples

```http
GET /api/databases/shop/ws
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Version: 13
Sec-WebSocket-Key: <key>
```

**Step 1 — authenticate (client → server):**

```json
{"type":"auth","token":"<key-or-session-token>","database":"shop","wire_mode":"json","protocol_version":4}
```

**Step 1 response — `auth_ok` (server → client on success):**

```json
{"type":"auth_ok","user_id":"user-123","expires_at":"2026-06-01T00:00:00Z","wire_mode":"json",
 "limits":{"max_subscriptions_per_connection":1024,"max_subscriptions_per_identity":2048,"max_connections_per_identity":16,"subscribe_burst":512,"subscribe_refill_per_second":32},
 "protocol":{"version":4,"capabilities":[]}}
```

Fields: `user_id` (null for a key), `expires_at` (null when no expiry), `wire_mode` (the negotiated wire mode), `limits`, and
`protocol.version` — the server's protocol version, the same number as the HTTP header's.

**The protocol version**. `protocol_version` in `auth` names the version the client speaks, `5` (**MqConverge, next train**; `4` in 0.19.0). A server of
another version answers `auth_error` `PROTOCOL_VERSION_UNSUPPORTED` with its own `protocol_version`, then closes the socket — before it
looks at the database, the wire mode or the credential. Omitted, the handshake goes on. Both SDKs send it, end for good on that refusal
(no reconnect, no fallback to long poll: long poll is the same server and carries the version in its header), and refuse an `auth_ok`
whose `protocol.version` is another, or missing. See [HTTP API: Protocol Version](../reference/http-api.md#protocol-version).

**Which credentials the socket accepts** (**BL-1464, 0.16.0**). The ones an HTTP request to that database accepts: a key or a session of
a principal of the auth database that governs the database, or of `_serverauth`. A credential resolves by itself to one principal (a key by
its id, a session by its issuer); a valid credential of another auth database is refused `AUTH_WRONG_AUTH_DATABASE`. A socket and a
long-poll connect need a credential on both listeners: an empty `token` is refused `AUTH_CREDENTIAL_MISSING`, so `anonymous` runs named
queries over HTTP and does not subscribe. `re_auth`, sign-out and revocation reach the open
socket ([Revocation](../auth/credentials.md#revocation)). The handshake proves who; what the session may do is asked at each `subscribe` and
`stream_open`, from the principal's statements, so a socket opens for a principal that may read nothing.

**Step 1 response — `auth_error` (server → client on failure):**

```json
{"type":"auth_error","code":"AUTH_CREDENTIAL_INVALID","message":"..."}
```

**Step 2 — subscribe (client → server).** A table subscription is the spec of [2.5](#25-subscribing-the-spec-the-live-restriction-and-the-membership-predicate):

<!-- golden: subscribe-table -->
```json
{
  "type": "subscribe",
  "id": "s1",
  "spec": {
    "database": "shop",
    "from": { "table": "orders" },
    "where": { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "paid" } ] },
    "select": [ { "expr": { "type": "colRef", "col": "id" } }, { "expr": { "type": "colRef", "col": "amount" } } ],
    "orderBy": [ { "expr": { "type": "colRef", "col": "amount" }, "descending": true } ],
    "limit": 2
  }
}
```

On a reconnect the same message carries `resume_from` and `resume_stream`:

```json
{"type":"subscribe","id":"s1","spec":{"database":"shop","from":{"table":"orders"}},"resume_from":123,"resume_stream":"7d0c3f5e9a2b4c61b8e0f1a2d3c4b5a6"}
```

`resume_from` is optional. Omit it on a fresh subscription; include the last seen version on reconnect, with `resume_stream`, the
`stream` of the last `snapshot_complete`. The server answers `resume_outcome` first (**Freeze-1, next train**):

```json
{"type":"resume_outcome","id":"s1","outcome":"resumed","stream":"7d0c3f5e9a2b4c61b8e0f1a2d3c4b5a6","version":123}
{"type":"resume_outcome","id":"s1","outcome":"snapshot","reason":"RESUME_STREAM_NOT_CURRENT","stream":"1f0e9d8c7b6a59483726150413f2e1d0"}
```

With another stream's `resume_stream` it is `snapshot` and a fresh snapshot follows; without `resume_stream` the subscribe is refused
`INVALID_REQUEST` (`path` `/resume_stream`) (**Freeze-1, next train**). **Never send the `version` of a notice that ended the subscription as `resume_from`** ([Notices](#ended-the-server-ended-the-subscription)).

**Step 2 response — `snapshot`, `snapshot_complete`, then `change` (server → client):**

```json
{"type":"snapshot","id":"s1","columns":["id","amount"],"data":[[104,101],["200.00","120.00"]],"version":456,"column_types":{"amount":"Decimal(18,2)"}}
```

(**Lead S12, 0.6.0; breaking**) A `snapshot` page is column arrays — `columns`, and `data` with one array per column — as a
query result is; it was `"rows": [{…}]`. A `change` still carries one row, as an object. The columns are the spec's `select` outputs.

```json
{"type":"change","id":"s1","op":"insert","row":{"id":105,"amount":"75.50"},"prev":null,"key":null,"version":457,"column_types":{"amount":"Decimal(18,2)"}}
```

`op` values: `"insert"`, `"update"`, `"delete"`. For `update`, `prev` carries the previous row state — but only when the row was inside the subscription's rows (its filter and the reader's row policy) both before and after the write: an update that moves a row **into** them arrives as an `insert` of the new row, and one that moves it **out** as a `delete` keyed by the row, each only when the reader's rule admits the image it shows, so a reader never sees a row, a `prev` or a key its policy hides. For `delete`, `key` carries the primary-key payload and `row` is null.

**A notice** names no row ([Notices](#notices-truncated-loaded-and-ended)):

```json
{"type":"truncated","id":"s1","table":"orders","version":458,"token":"01a1b2c3d4e5f60708090a0b0c0d0e0f10111213"}
```

**Unsubscribe (client → server) and confirmation (server → client):**

```json
{"type":"unsubscribe","id":"s1"}
```

```json
{"type":"unsubscribed","id":"s1"}
```

**Write stream lifecycle:**

```json
{"type":"stream_open","id":"stream-1","table":"orders","mode":"upsert"}
```

Server acknowledges with `stream_ready` before the client may send rows:

```json
{"type":"stream_ready","id":"stream-1"}
```

```json
{"type":"stream_rows","id":"stream-1","seq":1,"columns":["id","status"],"data":[[1],["open"]]}
```

(**Lead S12, 0.6.0; breaking**) A `stream_rows` batch is column arrays (`columns`, `data`, and `absent` for a cell that is not
given), the same body as an HTTP insert; it was `"rows": [{…}]`, which is now answered with an `error` coded
`ROW_OBJECTS_UNSUPPORTED`. See the [HTTP reference](../reference/http-api.md#column-arrays-the-write-body).

```json
{"type":"stream_ack","id":"stream-1","through":1,"errors":null}
```

`through` is the highest sequence number durably acknowledged. `errors` is null or a list of `{index, code, message}` objects for per-row rejections.

```json
{"type":"stream_close","id":"stream-1"}
```

```json
{"type":"stream_closed","id":"stream-1"}
```

**Heartbeat (server → client, periodic):**

```json
{"type":"heartbeat","version":460}
```

`version` carries the current global change sequence. Clients can use this to detect lag.

**Ping / pong (client liveness check):**

```json
{"type":"ping"}
```

```json
{"type":"pong"}
```

**Long-poll connect:**

```http
POST /api/databases/shop/stream/longpoll/connect
Content-Type: application/json

{"token":"<key-or-session-token>","wireMode":"json"}
```

There is one credential and no second token: a body that carries the old second-token member is `400 INVALID_REQUEST`. To act as a user, send that user's
session, or a [limited key](../auth/credentials.md#limited-keys) minted from it. A refused credential answers `401` with `{ "code", "message" }` (`AUTH_KEY_MALFORMED`,
`AUTH_CREDENTIAL_INVALID`, `AUTH_CREDENTIAL_EXPIRED`, `AUTH_CREDENTIAL_REVOKED`); `500` with `AUTH_DB_UNAVAILABLE` means the auth database could not be read or the
session's permissions could not be resolved — no session is created, and it is **retryable** (**BL-1223, 0.9.0**).

Expected result: `auth_ok` is returned for valid auth, then `snapshot`/`change` messages flow over the chosen transport.

Common mistake: sending `wireMode: "msgpack"` on long-poll; long-poll supports JSON mode only.

### A) API coverage matrix

| Capability | .NET API | TypeScript API | HTTP/Protocol | Status | Notes |
|---|---|---|---|---|---|
| Subscribe to a table (a query spec) | `AoudaClient.SubscribeAsync(QuerySpec)`; a table handle's `SubscribeAsync()` | `client.query(...).subscribe()` | `subscribe` message with `spec` over WS/long-poll | Implemented | Snapshot then incremental; the `Live` restriction; admin listener |
| Subscribe to a named query | `NamedQueries.SubscribeAsync(name, args)` | `client.namedQueries.subscribe(name, args)` | `subscribe` message with `name`, `args` | Implemented | The browser tier's only subscription |
| Typed subscriptions | `ITableOperations<T>.SubscribeAsync()` | Generic `client.query<T>(...).subscribe()` typing | Same protocol payload, typed client mapping only | Implemented | Type mapping is client-side |
| Resume from version | Automatic in subscription implementation | Automatic re-subscribe with `resume_from` | `resume_from` + `resume_stream` in the subscribe message | Implemented | At-least-once replay semantics |
| Notices: `truncated`, `loaded`, `ended` | `SubscriptionEvent.IsTruncated`, `IsLoaded`, `Ended` | `onTruncated`, `onLoaded`; event `type` | `truncated`, `loaded`; `ended` on a notice | Implemented | An ended notice: the SDK subscribes again, fresh |
| Subscribe across partitions (waive `PARTITION_FILTER_REQUIRED`) | table: the handle's `WithCrossPartitionAccess()` or `SubscribeOptions.CrossPartitionAccess`; named: `SubscribeOptions.CrossPartitionAccess` | table: `source(t).crossPartitionAccess()`; named: `NamedQuerySubscribeOptions.crossPartitionAccess` | table: `spec.from.crossPartitionAccess`; named: `cross_partition_access` in the subscribe message | Implemented (**BL-1227, 0.9.0**; the table form **Query-3**) | A cost waiver, not a grant; ignored on the data-plane listener |
| Open write stream | `OpenWriteStreamAsync(mode)` | `openWriteStream({ mode })` | `stream_open`, `stream_rows`, `stream_ack`, `stream_close` | Implemented | Insert/upsert supported |
| MessagePack wire mode | `.NET WireMode.MessagePack` | `streaming.wireMode = "msgpack"` | auth `wire_mode` negotiation | Implemented | Long-poll is JSON-only |
| Long-poll fallback | `.NET EnableLongPollFallback` | `streaming.enableLongPollFallback` | `/stream/longpoll/connect|send|poll|{id}` | Implemented | Fallback used when WS connect fails |
| Embedded streaming support | Not supported (throws) | n/a | n/a | Partial | Server mode only |

### B) Missing API matrix

| Intended capability | Missing API surface | Current workaround | Planned source | Priority |
|---|---|---|---|---|
| Exactly-once stream processing contract | No exactly-once mode in server/protocol/SDKs | Use version-based dedup and idempotent reducers | Future architecture decision | Medium |
| Cross-database subscriptions on single connection | No cross-db subscription targeting in protocol path | Open separate client/connection per database | Future clustering/distribution roadmap work | Medium |
| A join or an aggregate in a subscription | `Live` refuses `joins`, `group`, `having`, `distinct` | Subscribe to a materialized query for an aggregate; join in the client | BL-170 | Medium |
| Distinct MQ "not ready" error code | No dedicated protocol error; currently generic not-found style | Treat missing/not-ready uniformly and retry after MQ setup | BL-053 | Low/Medium |
| TS equivalent of C# `Live()` hot collection abstraction | Withdrawn with C# `Live()` (BL-162) | Use `subscribe()` and local reducer state in app layer | BL-164 named-query materialization | — |

## 2.12 Scenario playbooks

### Scenario 1: First production subscription rollout

When to use:
- You are enabling real-time reads for an existing table-first application.

Steps:
1. Keep default WebSocket/server streaming config.
2. Add one table subscription (a query spec with a `where`) in .NET or TS and log snapshot version plus change versions.
3. Perform known inserts/updates/deletes through normal APIs.
4. Verify events and version progression.

Expected result checks:
- First event is snapshot.
- Changes arrive in version order after snapshot.
- No auth bypass occurs for unauthorized principals.

### Scenario 2: Reconnect and resume validation

When to use:
- You need confidence that reconnects do not silently lose events.

Steps:
1. Start a subscription and record last seen version.
2. Force transport drop (network interruption or test harness socket abort).
3. Continue writes while disconnected.
4. Let client reconnect and observe resume behavior.

Expected result checks:
- Reconnect path uses `resume_from` with `resume_stream`.
- Either missed buffered changes replay or fresh snapshot fallback occurs; after a server restart it is always the snapshot (a new
  stream).
- Client reducer remains consistent via version-based dedup.

### Scenario 3: WebSocket-restricted environment fallback

When to use:
- Corporate proxy/network blocks WebSocket upgrade.

Steps:
1. Keep client `EnableLongPollFallback` / `enableLongPollFallback` enabled.
2. Block or fail WebSocket connection path.
3. Re-run subscription and write-stream operations.
4. Observe long-poll connect/send/poll traffic.

Expected result checks:
- Streaming functions continue over long-poll.
- Snapshot/change and write ack semantics remain consistent.
- Long-poll session expiry and reconnect behavior are observable and recoverable.

### Scenario 4: A TRUNCATE or a bulk load while clients are subscribed

When to use:
- You TRUNCATE a table or reload it with a [bulk load](bulk-load.md) while clients hold it open.

Steps:
1. Subscribe a client to the table and note what it holds.
2. TRUNCATE the table, and then run a bulk load into it.
3. Watch the messages the subscription receives.

Expected result checks:
- The TRUNCATE is one `truncated` notice; the client's copy of the table is empty, and the subscription stays open. Rows inserted afterwards arrive as `change` events.
- The load is one `loaded` notice (`ended: true`) for each table it wrote rows into; the subscription ends, the SDK subscribes again by itself, fresh, and a `snapshot` holding the loaded rows follows. A client of your own subscribes again with no `resume_from`.
- A client that handles neither notice keeps showing rows that are gone and never shows the loaded ones.

## 2.13 Operations and observability

Monitor first:

- Protocol/session health:
  - connection count vs `MaxConnections`,
  - auth error rates (`AUTH_*` codes),
  - stream error codes (`INVALID_STREAM_SEQUENCE`, `STREAM_PAUSED`, `STREAM_BACKPRESSURE_LIMIT_EXCEEDED`).
- Subscription/write throughput and pressure:
  - `Perf.SubscriptionUpdatesEnqueued`,
  - `Perf.SubscriptionUpdatesProcessed`,
  - `Perf.SubscriptionDroppedUpdates`,
  - `Perf.SubscriptionQueueDepth`,
  - `Perf.SubscriptionLagMs`.
- Storage impact signals during streaming traffic:
  - query rows scanned/returned and page-cache hit/miss metrics in server metrics endpoints.

Recovery/restart expectations:

- Active WS/long-poll sessions are runtime state and are not persisted across restart.
- Clients should reconnect and re-subscribe after restart.
- A `resume_from` after a restart is answered with a fresh snapshot: the restart opened a new change stream, and a resume names the stream it
  resumes ([When the database is replaced](#when-the-database-is-replaced)). The server says so first: `resume_outcome` `snapshot` /
  `RESUME_STREAM_NOT_CURRENT` (**Freeze-1, next train**).
- A restore, a quarantine, a drop or a replica's checkpoint ends each subscription of the database by name, on the open connection: `SUBSCRIPTION_DATABASE_REPLACED` (subscribe again, fresh), `DATABASE_QUARANTINED` or `DATABASE_NOT_FOUND`.

Suggested tuning sequence:

1. Keep defaults and measure baseline event throughput, lag, and error codes.
2. Tune write-stream backpressure thresholds only when sustained `STREAM_PAUSED` or hard-limit closures occur.
3. Adjust transport mode/compression settings for network constraints (including long-poll fallback).

| Question | Practical answer |
|---|---|
| Which metric best indicates subscriber pressure? | `Perf.SubscriptionQueueDepth` and `Perf.SubscriptionDroppedUpdates` |
| How do I confirm stream continuity after reconnect? | Compare version progression and observe `resume_from` behavior in client logs/tests |
| Which fallback keeps streaming alive when WS is blocked? | HTTP long-poll fallback (`/stream/longpoll/...`) |

## 2.14 Troubleshooting by symptom

| Symptom | Likely cause | What to do |
|---|---|---|
| First subscription message gets `AUTH_REQUIRED`/`AUTH_TIMEOUT` | Auth-required DB without valid first `auth` message | Send valid `auth` message as first frame with matching database |
| `AUTH_DATABASE_MISMATCH` on auth | Auth payload database does not match route DB | Align `auth.database` with `/api/databases/{db}/ws` |
| Duplicate-looking changes after reconnect | At-least-once replay path | Deduplicate by event version in client reducer |
| Resume returns fresh snapshot | Buffer replay expired for requested version | Accept snapshot fallback or increase practical reconnect cadence |
| `QUERY_STAGE_NOT_SUBSCRIBABLE` on a subscribe | The spec (or the named definition, `path` `/name`) holds a join, a group, `having`, `distinct`, a non-zero `offset`, `after` or `now()` | Remove the stage the error's `path` names; for an aggregate subscribe to a materialized query ([2.5](#the-live-restriction)) |
| `QUERY_FORM_RETIRED` at `/target`, `/filter` or `/cross_partition_access` | An old-shape `subscribe` | Send `spec`: the filter's conditions become `where` (and `from.filter`), the waiver is `spec.from.crossPartitionAccess` ([2.5](#what-an-old-client-gets)) |
| `INVALID_REQUEST` at `/spec/database` | The spec's `database` is not the connection's | Send the connection's database; the SDKs fill it |
| `SNAPSHOT_TOO_LARGE` on a subscribe | More than `MaxSnapshotRows` rows are members, or the spec's `limit` is above it | Narrow `where`, or give the spec a `limit` |
| After an `ended: true` notice the client resumed, and either the loaded or truncated rows never arrive or the subscription ends again at once | It resumed from the ended notice's `version` (the buffer's events after it, never the rows the notice announced) or from an earlier one (the notice is replayed and ends it again) | Subscribe again with no `resume_from`; an ended notice's `version` is no resume point ([Notices](#ended-the-server-ended-the-subscription)) |
| `SUBSCRIBE_RATE_EXCEEDED` for many clients right after a bulk load | Every subscriber of the loaded table subscribes again | Retry after `retry_after_ms`; the SDKs do |
| A `Timestamp` or `Date` arrives as text, a decimal as a string | Protocol 4's value forms | Read them as text; see [Values in a subscription](#values-in-a-subscription) |
| `SUBSCRIPTION_DATABASE_REPLACED` | The database was restored, unquarantined, dropped and created, or replaced by a replica's checkpoint | Subscribe again with no `resume_from`; the SDKs do it. See [When the database is replaced](#when-the-database-is-replaced) |
| `INVALID_STREAM_SEQUENCE` during writes | Client sequence gap/out-of-order `stream_rows` frames | Ensure contiguous per-stream sequence numbers |
| Stream closes with backpressure limit code | Pending rows/bytes exceeded hard limit | Reduce batch rate/size; tune streaming write thresholds |
| Long-poll connect rejects `msgpack` | Long-poll supports JSON mode only | Use `wireMode: "json"` for long-poll |

## 2.15 Known gaps and undone work

**Closed in P37 (do not treat as current):** silent `DropOldest` without a wire signal; subscription snapshots silently capped at `DefaultLimit` (1 000) with no truncation flag; client-side gap inference from a per-database sequence (impossible — the server now emits `gap`). Durable subscriber cursors beyond the 60 s / 10 000-event buffer remain ADR 0027 / P25.

- Durable subscriber cursors (a resume beyond the 60 s / 10 000-event buffer, across a restart) are built in a later 1.x release (ADR 0020
  `CS-7`). Their names are reserved now (**Freeze-1, next train**): the `subscribe` member `slot`, the `unsubscribe` member `drop_slot` and the client message
  `ack` are refused `DURABLE_SUBSCRIPTION_RESERVED` at their pointer — never read as an unknown member — and an `unsubscribe` refused so
  leaves its subscription live. A durable resume will report through the same `resume_outcome` message, with members only a client that
  names a slot receives; `resume_from` and `resume_stream` keep their meaning.
  - User impact: a client that is away longer than the buffer takes the snapshot (`RESUME_EXPIRED`); it is told why.

- Cross-database subscriptions are not a shipped streaming feature.
  - User impact: multi-database consumers must maintain separate subscriptions/connections per database.
- Exactly-once semantics are not provided.
  - User impact: applications must implement version-based dedup/idempotent state transitions.
- Distinct materialized-query "not ready" error code is not yet surfaced as a dedicated protocol contract.
  - User impact: client error handling for MQ-not-ready vs not-found remains coarse.
- Long-poll fallback uses a bounded outbox — a count, `LongPollMaxQueuedMessages`, and (**MemExact, next train**) bytes, `SlowConsumerMaxBufferedBytes`: when it is full the session ends with `SLOW_CONSUMER`; WebSocket overflow is `gap` then unregister (or `SLOW_CONSUMER` on the send-path HWM).
- A subscription holds one source: a join, an aggregate and a `distinct` set are refused (`Live`, BL-170); subscribe to a materialized query for an aggregate.
  - User impact: a client that needs joined rows joins them itself, from two subscriptions.


## 2.16 Related pages

- [HTTP API: WebSocket Streaming Protocol](../reference/http-api.md#websocket-streaming-protocol): every message, member and code.
- [Named queries: Subscribe by name](named-queries.md#subscribe-by-name) and [browser-tier read limits](browser-tier-read-limits.md).
- [Materialized queries](materialized.md): subscribe to an aggregate, a result's rebuilds, windows.
- [Bulk load](bulk-load.md): the load that ends its tables' subscriptions with `loaded`.
- [Retention](retention.md) and [Horizons and range deletes](#horizons-and-range-deletes).
- [Authorization](../auth/authorization.md): `read` and `write` statements, embargo, audit. [Freshness](freshness.md): tokens and `at_least`.
- [Array columns](array-columns.md), [Formulas](formulas.md#live-subscriptions), [Partitioning](partitioning.md#a-subscription-that-spans-partitions).
- [.NET client](../clients/dotnet.md) and [TypeScript client](../clients/typescript.md).
