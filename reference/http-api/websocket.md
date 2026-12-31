---
title: "HTTP API: the realtime (WebSocket) protocol"
parent: "HTTP API"
grand_parent: "Reference"
nav_order: 12
---

Part of the [HTTP API reference](../http-api.md): Subscriptions, snapshots, change events, write streams.

## WebSocket Streaming Protocol

Aouda provides a full-duplex WebSocket API for real-time table subscriptions and high-throughput streaming writes.

### Endpoint

```
ws://{host}/api/databases/{db}/ws
wss://{host}/api/databases/{db}/ws   (TLS)
```

The database name is in the **path**. The `auth` message still includes `database` and it must match the path (same rule as HTTP v2).

On the **data-plane** listener this upgrade is allowed; a table `subscribe` (a `spec`, no `"name"`) returns `NAMED_QUERY_SUBSCRIBE_REQUIRED`. Write-stream messages return `DATA_PLANE_WRITE_STREAM`.

### Connection and Wire Modes

Upon connecting, the client **must** immediately send an `auth` message. All non-auth messages sent before authentication completes are rejected.

Messages default to JSON encoding. MessagePack binary encoding can be negotiated by setting `"wire_mode": "msgpack"` in the `auth` message. The server echoes the accepted mode in `auth_ok`. Once negotiated, all messages in both directions use the agreed wire mode. **MessagePack carries the JSON forms of a value**: a message is the same document in either mode, so a decimal is a string at its scale, a `Timestamp` and a `Date` are text, and a non-finite float is `"NaN"`, `"Infinity"` or `"-Infinity"` ([Values in a JSON answer](../http-api.md#data-types)); only the encoding of the document differs.

**Serialization:** All field names on the wire are `snake_case` (e.g., `wire_mode`, `resume_from`, `stream_open`).

**Wire mode values:**

| Wire mode string | Description |
|---|---|
| `"json"` | JSON text (default) |
| `"msgpack"` | MessagePack binary |

### Type Discriminator

Every message is a JSON object (or MessagePack map) with a top-level `"type"` field. The receiver peeks `"type"` to dispatch to the correct deserializer.

**A client message is read strictly.** The server answers a client message it cannot read with an `error`
frame carrying the message's own `id` when the text has one: a member the message does not take — at any depth, a `conflate` object
or a `spec` included — is `REQUEST_MEMBER_UNKNOWN`, and a member given twice, in a `spec` too, is `REQUEST_MEMBER_DUPLICATE`, each naming the
member and its path. Nothing of the message is done: a `subscribe` refused this way delivers nothing. `UNKNOWN_MESSAGE_TYPE` is only for
a `type` the server has no message of; a known type whose body does not read is `INVALID_MESSAGE`, naming the type. A first `auth` that
does not read is answered `auth_error` with the same codes, not *First message must be auth*. On a long-poll `…/send` the refusal is the
send's `400`, `{ "code", "message" }`. The retired second credential member is no member of `auth` or `re_auth` any more:
`REQUEST_MEMBER_UNKNOWN`, its value never shown. Up to 0.17 an unknown member was dropped — `{"type": "subscribe", "filtre": …}`
subscribed to **every row** — and a known type that did not read was answered *Unknown message type* with no `id`. Server messages
stay lenient on the client side: an older SDK still reads a newer server's frames.

**A client message has a bound, and its memory is asked for before it is read.** The first message — the
`auth` — may be at most **64 KiB**; every message after authentication at most `Aouda:WebSocket:MaxMessageBytes` (default
**4 MiB**: a `stream_rows` frame's `data` is at most `StreamingWrites:MaxBatchBytes`, 1 MiB, besides — raise both together). The
server reads no further than the bound: a message past it is `MESSAGE_TOO_LARGE` — before authentication `auth_error` and the socket
closed with status `1009` (Message Too Big) — terminal for the client, since every reconnect sends the same first message: both SDKs
stop after it, with no fallback to long poll; after it an `error` frame carrying the message's own `id` (read from its first bytes, so
put `type` and `id` first, as both SDKs do), its remaining bytes read and dropped, and the connection stays open. Every fragment of one
message must arrive within `Aouda:WebSocket:IdleTimeout` (5 minutes; the auth timeout, 10 s, for the first). A message larger than
64 KiB is read under the database's memory budget, as an HTTP row body is: with too little memory now it is answered `error`
`MEMORY_BUDGET_EXCEEDED`, *"… retry after N s"*, with its `id` and nothing of it done; one no idle server could take is
`STATEMENT_TOO_LARGE` with the remedy. A message of at most 64 KiB is asked for nothing. The long-poll bodies are the same message:
`connect` at most 64 KiB and `…/send` at most `MaxMessageBytes`, past it `413 MESSAGE_TOO_LARGE`, a memory refusal `503` +
`Retry-After` (or `400 STATEMENT_TOO_LARGE`), each in `{ "code", "message" }` and before anything is handled. A `…/send` whose
session id names no long-poll session of the database is answered `404 SESSION_NOT_FOUND` (or `400 INVALID_SESSION_TYPE`) before a byte
of its body is read: the session id is its only credential. A `…/send` or `…/poll` on a session idle past
`Aouda:WebSocket:LongPollSessionIdleTimeout` (2 minutes), or one the idle sweep removed while the request looked it up, is
answered `404 SESSION_EXPIRED` and the session is gone: connect again (both SDKs do on any `404`). Up to 0.17 a message
of any size was read whole — the first one before authentication — and nothing asked the memory budget for it.

---

### Client → Server Messages

#### `auth` {#websocket-auth}

Authenticate the connection and optionally negotiate wire mode.

| Field | Type | Required | Description |
|---|---|---|---|
| `type` | string | Yes | Always `"auth"` |
| `token` | string | Yes | The caller's own credential: one key or one session token. A second credential field is `auth_error` `REQUEST_MEMBER_UNKNOWN` (`INVALID_REQUEST` up to 0.17) and the value is not read. |
| `database` | string | Yes | Database name this connection is scoped to. |
| `wire_mode` | string? | No | Requested encoding: `"json"` (default) or `"msgpack"`. |
| `protocol_version` | number? | No | The protocol version the client speaks: the integer `5` (since 0.20.0; `4` in 0.19.0). Any other value (`2`, `4`, `"5"`, `null`, `5.0`) is `auth_error` `PROTOCOL_VERSION_UNSUPPORTED` before anything else of the message is looked at; omitted, the handshake goes on. Both SDKs send it. |

**Example:**
```json
{
  "type": "auth",
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "database": "my_db",
  "wire_mode": "json",
  "protocol_version": 5
}
```

A second credential field is `400 INVALID_REQUEST`. To act as another principal, send that principal's own credential, or a limited key minted from it (`POST /api/auth/keys`).

**Server responds with:** `auth_ok` or `auth_error`.

---

#### `subscribe`

Subscribe to a table **or** to a named query (unique name). The server pages a consistent snapshot (`snapshot` pages sharing one `version`, then `snapshot_complete`), then streams `change` messages.

Until `snapshot_complete` arrives, the client **must not** treat accumulated snapshot rows as the full match.

(**breaking**) **A table subscription carries a query spec.** `spec` is the same document `POST …/query` takes ([the query spec](databases-and-queries.md#post-apidatabasesdbquery)), held to the **`Live`** restriction below. The members `target` and `filter`, and `cross_partition_access` beside a `spec`, are gone: each is refused `QUERY_FORM_RETIRED` ([below](#subscribe-retired-members)).

**What a table subscription is.** A row **belongs** to the subscription when the caller's own rule for the table, `spec.from.filter` and `spec.where` all hold. That is **one membership predicate**: it decides the snapshot, every live `change` and the replay of a resume, by the same evaluator a query uses, so a row's membership is the same in each; a comparison with a null is unknown, and an unknown row is not a member (use `isNull`). The spec is read and bound by the query spec's own reader and binder, so its refusals — and its limits — are a query's, each answered as an `error` message whose `path` is the pointer into the subscribe message (`/spec/where/args/0/col`).

- `select` shapes the **snapshot's columns and every change's `row` and `prev`**: columns, renames (`as`) and row-local expressions (`upper(name)`, `amount * 2`). Without a `select` the subscription carries every column of the table in its order. A delete's `key` is the deleted row's primary key, as the table has it, not a projection.
- `orderBy` and `limit` shape the **snapshot only**: `orderBy` orders the snapshot's rows and `limit` keeps the first N of them. The live events are not limited: every later change of a member row is delivered. With no `limit` the snapshot is every member row, up to `MaxSnapshotRows` (default 100 000, `Aouda:WebSocket:MaxSnapshotRows`); more is `SNAPSHOT_TOO_LARGE` (the message names `limit` and `orderBy`), and a `limit` above `MaxSnapshotRows` is `SNAPSHOT_TOO_LARGE` before anything is read.
- `spec.database` must be the connection's database (`INVALID_REQUEST` at `/spec/database`). `spec.from.crossPartitionAccess` waives the `PARTITION_FILTER_REQUIRED` guard for the snapshot of a subscription with no partition filter on a partitioned table; it waives that guard only: the snapshot and every live event are what the credential's access grants allow, no more. It is not honoured on the data-plane listener, where the guard decides.
- **The `Live` restriction.** A standing subscription cannot hold the stages below; each is refused `QUERY_STAGE_NOT_SUBSCRIBABLE` at the stage's pointer in the message (`/spec/group`), the message naming the stage. The same list is checked for a named query's stored definition (`path` `/name`). It is generated from the server's own list ([Restrictions per surface](databases-and-queries.md#restrictions-per-surface)):

| Stage | Why |
|---|---|
| `joins` | a per-event join would be a second live evaluator (BL-170) |
| `group`, `having` | aggregates are a materialized query's: subscribe to its result instead |
| `distinct` | a distinct row set is a materialized query's |
| `offset` (non-zero), `after` | the snapshot is the matching set (up to its `limit`); a subscription does not page |
| `now()` | read once per query, so a standing subscription cannot keep it current |

The data-plane requires `"name"` (`NAMED_QUERY_SUBSCRIBE_REQUIRED`). The subscription pin is the bound spec, not an identity string.

| Field | Type | Required | Description |
|---|---|---|---|
| `type` | string | Yes | Always `"subscribe"` |
| `id` | string | Yes | Client-assigned subscription ID, scoped to the connection. Re-sending it on the same connection **replaces** that subscription — see below. |
| `spec` | object? | Conditional | A table subscription: a query spec under the `Live` restriction (above). **One of `spec` or `name` is required**: a `subscribe` with neither is `INVALID_REQUEST`, *"A subscribe names what it subscribes to: 'spec' (a table) or 'name' (a named query)."*, `path` `""`. **Illegal** together with `name` (`NAMED_QUERY_SUBSCRIBE_FILTER`, `path` `/spec`). |
| `name` | string? | Conditional | Named-query unique name. **Required on the data-plane listener.** A named mutation is `NAMED_QUERY_SUBSCRIBE_MUTATION` (`path` `/name`) to a caller who may execute it, `NAMED_QUERY_NOT_FOUND` to anyone else. |
| `args` | object? | No | Bind arguments for `name` subscribe. Same shape as HTTP execute `args`; an argument's refusal is the spec binder's, at `/args/<name>`. |
| `orderByIndex` | number? | No | A named subscribe's choice among the definition's `orderByChoices`, as on HTTP execute. Out of range, or a definition with no choices: `NAMED_QUERY_ORDER_BY_INDEX`. |
| `resume_from` | number? | No | Resume from this **change-event sequence** version. Three outcomes (unchanged): at-current / buffer replay / expired → **fresh complete snapshot**. Feed `gap.last_seq` here after a `gap`. **Not** the consistency token. A resume only with `resume_stream`: without it the subscribe is a fresh one. **Never feed it the `version` of a notice that ended the subscription** ([Notices](#subscription-notices)). |
| `resume_stream` | string? | No | The `stream` of the last `snapshot_complete` this subscription received — the change stream `resume_from` is a number of. When it is not the stream the database's engine has now (the engine was replaced, or reopened by a restart or after a crash), the answer is a **fresh complete snapshot**, never an error. Ignored without `resume_from`. Opaque: compare it for equality only. |
| `at_least` | string? | No | Consistency-token pin: snapshot at at least this token. Optional `wait_ms` / `on_exceeded` (same values as HTTP). Omitted `at_least` leaves `resume_from` byte-for-byte today's path. |
| `wait_ms` | number? | No | Subscribe freshness wait (with `at_least`). |
| `on_exceeded` | string? | No | `wait` \| `fetchPrimary` \| `fail`. |
| `conflate` | object? | No | Opt-in keyed conflation. Omitted = every visible event. See below. |
| `cross_partition_access` | boolean? | No | **A named subscribe only.** Waives the `PARTITION_FILTER_REQUIRED` guard for the snapshot of a named subscription (and its count) whose definition binds no partition key on a partitioned table. Omitted when `false`. It waives that guard only: the snapshot and every live event are what the credential's access grants allow, no more. Not accepted on the data-plane listener, where the guard decides. The long-poll transport takes it on the same `subscribe` message sent to `…/stream/longpoll/{sessionId}/send` (**BL-1227, 0.9.0**). Beside a `spec` it is `QUERY_FORM_RETIRED`: set `spec.from.crossPartitionAccess`. |

<a id="subscribe-retired-members"></a>

**Retired members**. A `subscribe` that still carries `target` or `filter`, or `cross_partition_access` beside a `spec`, is answered with an `error` message `QUERY_FORM_RETIRED` naming the member, its replacement and protocol 4, `path` at the member (`/target`, `/filter`, `/cross_partition_access`). Nothing is subscribed and an existing subscription of that `id` is untouched. `NAMED_QUERY_SUBSCRIBE_UNSUPPORTED`, `NAMED_QUERY_SUBSCRIBE_TARGET`, `NAMED_QUERY_SERVER_TIME_NOT_SUBSCRIBABLE` and `INVALID_SUBSCRIPTION_FILTER` are gone: a stage a subscription cannot hold is `QUERY_STAGE_NOT_SUBSCRIBABLE`, and a filter's refusals are the query spec binder's codes (`COLUMN_NOT_FOUND`, `QUERY_EXPR_TYPE`, `QUERY_NULL_COMPARISON`, …) at their `/spec/where/…` pointers.

<!-- golden: refuse-form-retired-subscribe-target (the message) -->
```json
{ "type": "subscribe", "id": "s9", "target": "orders" }
```

<!-- golden: refuse-form-retired-subscribe-target (its answer) -->
```json
{
  "type": "error",
  "id": "s9",
  "code": "QUERY_FORM_RETIRED",
  "message": "'target' belongs to the subscribe shape retired in protocol 4; send 'spec' (ADR 0076).",
  "path": "/target"
}
```

<!-- golden: refuse-form-retired-subscribe-waiver (the message) -->
```json
{
  "type": "subscribe",
  "id": "s11",
  "spec": { "database": "shop", "from": { "table": "events" } },
  "cross_partition_access": true
}
```

<!-- golden: refuse-form-retired-subscribe-waiver (its answer) -->
```json
{
  "type": "error",
  "id": "s11",
  "code": "QUERY_FORM_RETIRED",
  "message": "'cross_partition_access' with 'spec' belongs to the subscribe shape retired in protocol 4; set spec.from.crossPartitionAccess (ADR 0076).",
  "path": "/cross_partition_access"
}
```

**`conflate`:**

| Field | Type | Required | Description |
|---|---|---|---|
| `key` | string[]? | Conditional | Columns that form the conflation key. Default: table primary key. Required when the table has no PK. |
| `interval_ms` | number | Yes | Flush interval in milliseconds. Valid range 1…60_000. |
| `collapse_inserts` | bool | No | When true, matching in-scope inserts are held latest-wins per key. Default `false` (omitted on the wire). Delivered `op` stays `"insert"`. |

(**BL-035, 0.9.0**) A spec that reads an [array column](../../guides/array-columns.md) in `where`, `from.filter` or a stage is refused `ARRAY_COLUMN_UNSUPPORTED` (the query spec binder's message, `path` at the column's `/spec/…` pointer), and a `conflate.key` that names one is refused with the same code (*"… cannot be a conflation key (conflate.key) …"*); the subscription is not created. Selecting one is fine.

Default `conflate` holds only **value `update` events** where the row was visible both before and after. `insert`, `delete`, enter-scope, and leave-scope **flush** any pending update for that key and are delivered immediately. Therefore on an **insert-only** (append-only) stream default `conflate` reduces the event rate by zero and `values_skipped` never appears. That subscribe still registers; `snapshot_complete` includes a `CONFLATE_NOOP` warning when the conflate key is not the table PK. Set `collapse_inserts: true` to collapse matching inserts. A `latestPerKey` MQ result table (PK = group key) conflates via `prev` on `update` without the flag. Conflated `change` messages set `values_skipped` (count of dropped intermediate value events, including collapsed inserts). That marker is **intentional loss** and is not a `gap`. A [notice](#subscription-notices) is **never conflated away**: the conflater sends everything it holds for the subscription first, then the notice. See [browser-tier read limits](../../guides/browser-tier-read-limits.md#conflate-is-a-no-op-on-insert-only-streams).

**Table example** — a spec under `Live`: the paid orders, their `id` and `amount`, the two largest in the snapshot:

<!-- golden: subscribe-table -->
```json
{
  "type": "subscribe",
  "id": "s1",
  "spec": {
    "database": "shop",
    "from": { "table": "orders" },
    "where": {
      "type": "call", "fn": "eq",
      "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "paid" } ]
    },
    "select": [
      { "expr": { "type": "colRef", "col": "id" } },
      { "expr": { "type": "colRef", "col": "amount" } }
    ],
    "orderBy": [ { "expr": { "type": "colRef", "col": "amount" }, "descending": true } ],
    "limit": 2
  }
}
```

Its answer is the two rows of the snapshot in the `select`'s columns — a decimal is a string at its scale ([Values](../http-api.md#data-types)) — and `snapshot_complete`:

<!-- golden: subscribe-table (a message as sent: the golden leaves out version, column_types and stream) -->
```json
{ "type": "snapshot", "id": "s1", "columns": ["id", "amount"], "data": [[104, 101], ["200.00", "120.00"]], "version": 100040, "column_types": { "amount": "Decimal(18,2)" } }
```

<!-- golden: subscribe-table (a message as sent: the golden leaves out version and stream) -->
```json
{ "type": "snapshot_complete", "id": "s1", "row_count": 2, "version": 100040, "stream": "7d0c3f5e9a2b4c61b8e0f1a2d3c4b5a6" }
```

**Named-query example (required on the data-plane).** The definition is `Live`; its `select`, `orderBy` and capped `limit` shape the snapshot, its outputs (computed ones included) project every change:

<!-- golden: subscribe-named (with a conflate member) -->
```json
{
  "type": "subscribe",
  "id": "s2",
  "name": "ordersByCustomer",
  "args": { "cid": 3 },
  "conflate": { "key": ["id"], "interval_ms": 100 }
}
```

(**ADR 0072, 0.14.0**) **A formula table** is subscribed to like any table, filtered on its own columns:

<!-- golden: subscribe-table (the form; the page's own table and filter) -->
```json
{
  "type": "subscribe",
  "id": "retail-2026",
  "spec": {
    "database": "finance",
    "from": { "table": "pnl" },
    "where": {
      "type": "call", "fn": "and",
      "args": [
        { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "dept" }, { "type": "literal", "value": "Retail" } ] },
        { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "year" }, { "type": "literal", "value": 2026 } ] }
      ]
    }
  }
}
```

After an input edit the subscription receives the input's `change` and then each formula row that changed, once, at its final value; an
unchanged recompute sends nothing. An `Expression` column's value is the formula's JSON object in a snapshot page's `data` and in a
change's `row` and `prev` (a map in MessagePack); (**BL-1495, 0.15.0**) a snapshot's `column_types` names it `"Expression"`, as it
names a `Timestamp`, so a typed client can read the object as a formula — and so does a change's. `at_least`, `wait_ms` and `on_exceeded` are judged by the
formula maintainer's progress, as on a read. See [Formulas](../../guides/formulas.md#live-subscriptions).

**Refusals** are `error` messages with the subscription's `id`, and — for a spec's own refusals — a `path` into the subscribe message ([`error`](#error)). A stage the `Live` restriction names:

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

`now()` anywhere in the spec is the same code at its pointer (`/spec/where/args/1`; golden `refuse-not-subscribable-now`). A `spec` beside a `name`, and a subscribe to a named mutation:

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

**Server responds with:** one or more `snapshot` pages (same `version`), then `snapshot_complete`, then `change` messages. Over `MaxSnapshotRows` the subscribe fails with `SNAPSHOT_TOO_LARGE` (above). Overflow during paging fails with `SNAPSHOT_OVERFLOW` (not a `gap`). The server reads the snapshot **a page at a time from one snapshot of the table**: the first page with the number of member rows counted on that snapshot when the spec sets no `limit` (so `SNAPSHOT_TOO_LARGE` is decided before any page is sent, and its message names the true count) or its named query declares `count`; a snapshot with a `limit` reads at most that many rows and counts nothing more, each next page only after the one before was sent. It holds a page, not the whole snapshot, and the rows are the same as one read's: a write between two pages is in none of them and follows as a `change`. A snapshot whose order is not unique (a table with no primary key, or an `orderBy` that ties) is read in one read of that snapshot, as before, and sent a page at a time. Over long-poll a page is "sent" when a poll takes it: each next page of a subscription's snapshot is made only once a poll has taken the one before (at most one page queued and one waiting, per subscription), and the subscribe's `…/send` is answered `202` as soon as its snapshot waits — the rest of the snapshot, `snapshot_complete` and the changes after it come through polls. The same holds for every `…/send`: it is answered `202` once a message it makes waits for a poll — a resume's missed changes past `SlowConsumerMaxBufferedBytes`, an ack or a `pong` with no room in the queued bytes — and the rest follows through polls, so a client may await a `…/send` before it polls again (the .NET client resubscribes after a reconnect that way) without the session ending `SLOW_CONSUMER`. A session that subscribes and never polls holds a page, not its snapshot (it used to be read whole inside the `/send`), and is removed as idle.

**Limits:** per-connection 32 subscriptions, per-identity 128, the same cap for every principal (**BL-1464, 0.16.0**; the numbers are **BL-1383, 0.11.0**). There is no larger cap for one kind of credential. Exceed → `SUBSCRIPTION_LIMIT_EXCEEDED`. A re-sent `id` replaces and never trips the cap. The limits that apply to the connection (`limits`: `max_subscriptions_per_connection`, `max_subscriptions_per_identity`, `max_connections_per_identity`, `subscribe_burst`, `subscribe_refill_per_second`) and the server's `protocol` (`version`, `capabilities`) arrive in `auth_ok` (**BL-1383, 0.11.0**). A subscribe is also bounded per identity by a token bucket: over it, `SUBSCRIBE_RATE_EXCEEDED` with `retry_after_ms`.

**The `id` contract, in full.** An `id` identifies a subscription **on one connection**; it is not
global, and it is not a resource the client has to garbage-collect.

- A `subscribe` naming an `id` the connection **already holds replaces** that subscription
  (**BL-638, 0.1.37**): the old registration is dropped and the new one answers with its own
  `snapshot` / `snapshot_complete`. This is the intended way to re-state a subscription after a
  `gap`, and it is harmless if the client sends one redundantly.
- The replace happens **after** every other check on the `subscribe` passes. A `subscribe` refused
  for any other reason — unknown `name`, `QUERY_STAGE_NOT_SUBSCRIBABLE`, `PERMISSION_REVOKED`,
  a freshness shortfall — leaves the existing subscription of that `id` untouched and delivering.
  A client can therefore retry a `subscribe` without first proving it will succeed.
- Servers **before** BL-638 refused the second `subscribe` with `DUPLICATE_SUBSCRIPTION_ID`
  instead. That error is informational, not fatal: seeing it means the `id` is registered and
  delivering, so a client should keep the subscription rather than tearing it down. A client that
  treats every subscription `error` as fatal will strand a live view on a benign retry.
- After a **reconnect** the `id` is free again, because the previous connection's registrations
  died with it. Reuse the same `id` on the new socket with `resume_from`; there is no need to mint
  a fresh one, and nothing to clean up on the server.
- A [notice](#subscription-notices) that **ends** the subscription (`ended: true`) has already unregistered it: the `id` is free before the client subscribes again, and the new subscribe cannot meet the subscription caps for its own sake.
- `unsubscribe` frees the `id` on that connection immediately and answers `unsubscribed`;
  unsubscribing an `id` the connection does not hold answers `SUBSCRIPTION_NOT_FOUND`.
  Over long-poll an `unsubscribe` sent while the subscribe of its `id` is still being handled — its snapshot
  waiting for polls to take its pages, or a resume's missed changes waiting for room — ends that subscribe at once and answers
  `unsubscribed`; it no longer waits until the rest of the snapshot was polled.

> **One connection per client, please.** Subscriptions are multiplexed over a single WebSocket.
> Opening a socket per subscription gives you one server session per socket, each with its own
> `id` space and its own idle timeout, and makes the resubscribe behaviour above much harder to
> reason about. The official clients hold exactly one transport per `(server, database)` — see
> [TypeScript client](../../clients/typescript.md).


---

#### `re_auth`

Re-authenticate an open session with a new token of the **same principal** (a refreshed JWT, the token of a repeat sign-in or exchange, or a key) **without** tearing down subscriptions. Not valid as the first message — the first message remains `auth`. Over long-poll it is sent with `/send`, and its answer (`auth_ok` or `auth_error`) comes with the next poll.

| Field | Type | Required | Description |
|---|---|---|---|
| `type` | string | Yes | Always `"re_auth"` |
| `token` | string | Yes | The caller's own credential, of the principal the session is for. A second credential field is refused with `INVALID_REQUEST`. |

A **failed** `re_auth` answers `auth_error` and closes the socket (fail-closed). So does another principal's token (`AUTH_CREDENTIAL_INVALID`: "The principal cannot change on re_auth"): when the user changes, open a new connection, and do not resume on it what the earlier user subscribed to. Over long-poll a failed `re_auth` answers `auth_error` in the next poll, and that ends the session: the poll after it is `401` with the same code, and the session is gone; nothing sent on it after the refusal is handled (up to 0.17 the session stayed open as the old credential and its polls answered at once). A successful one does **not** re-snapshot. Without `re_auth`, the token's expiry ends the session (`AUTH_CREDENTIAL_EXPIRED`) and every browser re-snapshots.

```json
{ "type": "re_auth", "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..." }
```

---

#### `unsubscribe`

Cancel an active subscription.

| Field | Type | Required | Description |
|---|---|---|---|
| `type` | string | Yes | Always `"unsubscribe"` |
| `id` | string | Yes | Subscription ID to cancel. |

**Example:**
```json
{"type": "unsubscribe", "id": "sub-orders-1"}
```

**Server responds with:** `unsubscribed`. Over long-poll, an `unsubscribe` of a subscription whose snapshot or
resume is still being sent ends it at once (the pages already queued are still handed over, then `unsubscribed`).

---

#### `stream_open`

Open a write stream to a table for continuous high-throughput inserts without per-batch HTTP round-trips.

| Field | Type | Required | Description |
|---|---|---|---|
| `type` | string | Yes | Always `"stream_open"` |
| `id` | string | Yes | Client-assigned stream ID. Must be unique per connection. |
| `table` | string | Yes | Target table name. |
| `mode` | string | Yes | `"insert"` or `"upsert"`. |
| `shape` | object? | No | `{ "<column>": "<type>" }`: the types of the columns the stream's frames add to an `inferred` or `open` table (as an insert's `shape`). A frame naming a column the table lacks adds it, typed by this entry or by the frame's values; on a `declarative` table the frame is refused with an `error` message coded `SCHEMA_EVOLUTION_FORBIDDEN`. |

**Example:**
```json
{
  "type": "stream_open",
  "id": "stream-metrics-1",
  "table": "metrics",
  "mode": "insert"
}
```

**Server responds with:** `stream_ready`.

**Authorization** (**BL-1227, 0.9.0; BL-1464, 0.16.0**). `stream_open` needs a `write` statement on the table, as `POST …/tables/{name}/rows` does; the check runs before the table is looked up, so a credential without it learns nothing about which tables exist. A refusal is an `error` message for the stream `id` with HTTP's code (`AUTH_POLICY_DENIED`). Every row must then satisfy the `where` of the caller's `write` statements, read again for each batch: a refused row is acked `AUTH_ROW_DENIED` and the admitted rows persist. An unconditional statement that decides a stream on a table other statements restrict is audited once per stream, with the first batch of rows it decides, and again only when the statements that decide it change ([Audit](access.md#audit)).

---

#### `stream_rows`

Send a batch of rows on an open write stream.

| Field | Type | Required | Description |
|---|---|---|---|
| `type` | string | Yes | Always `"stream_rows"` |
| `id` | string | Yes | Stream ID (must match a prior `stream_open`). |
| `seq` | number | Yes | Monotonically increasing sequence number for this batch. Must start at 1 and increment by 1 per batch. The server uses this to detect gaps and for acknowledgement. |
| `columns` | string[] | Yes | (**Lead S12, 0.6.0**) The column names. |
| `data` | array[] | Yes | (**Lead S12, 0.6.0**) One array of values per column, all the same length (at least one row). |
| `absent` | object? | No | (**Lead S12, 0.6.0**) Per column, the rows whose cell is not given (not null). |

The batch is [column arrays](data-mutation.md#column-arrays-the-write-body), the same body the HTTP insert takes (**Lead S12, 0.6.0; breaking**:
it was `"rows": [{…}]`). A message that still carries `rows` gets an `error` with code `ROW_OBJECTS_UNSUPPORTED`; column arrays that
do not match get `INVALID_STREAM_ROWS`. Either way nothing of that batch is written. The long-poll fallback's `stream_rows` is read the same way. Rows are still applied and acknowledged one by
one (a `stream_ack` error's `index` is the row's index in the batch).

**Example:**
```json
{
  "type": "stream_rows",
  "id": "stream-metrics-1",
  "seq": 1,
  "columns": ["sensor_id", "value", "recorded_at"],
  "data": [
    [42, 42],
    [98.6, 99.1],
    ["2026-05-22T11:00:00Z", "2026-05-22T11:00:05Z"]
  ]
}
```

**Server responds with:** `stream_ack` after durable write, or `error` on failure. A row whose primary key a live row already holds is an `error` with `DUPLICATE_PRIMARY_KEY` (the same refusal as `POST …/rows`; an upsert is the write that replaces).

---

#### `stream_close`

Signal end of a write stream. The client must not send further `stream_rows` on this ID after sending this message.

| Field | Type | Required | Description |
|---|---|---|---|
| `type` | string | Yes | Always `"stream_close"` |
| `id` | string | Yes | Stream ID to close. |

**Example:**
```json
{"type": "stream_close", "id": "stream-metrics-1"}
```

**Server responds with:** `stream_closed`.

---

#### `ping`

Liveness check. The server responds immediately with `pong`.

| Field | Type | Required | Description |
|---|---|---|---|
| `type` | string | Yes | Always `"ping"` |

**Example:**
```json
{"type": "ping"}
```

---

### Server → Client Messages

#### `auth_ok`

Successful authentication acknowledgement.

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"auth_ok"` |
| `user_id` | string? | Authenticated user ID. Null for keys or unauthenticated connections. |
| `expires_at` | string? | ISO 8601 UTC token expiry. Null if the token does not expire. |
| `wire_mode` | string? | Negotiated wire mode: `"json"` or `"msgpack"`. Null means `"json"`. |
| `limits` | object | The limits that apply to this connection's identity: `max_subscriptions_per_connection`, `max_subscriptions_per_identity`, `max_connections_per_identity`, `subscribe_burst`, `subscribe_refill_per_second`. `0` means that limit does not apply to this connection (a database with no auth has no per-identity limit). |
| `protocol` | object | `version` — the server's protocol version, `5`, the same number as the HTTP header's (it was a separate streaming number, `1`, that nothing refused on) — and `capabilities`, the optional message types the server takes (none yet). **An SDK refuses an `auth_ok` whose `protocol.version` is another, or that has no `protocol`**, and ends the connect with its protocol-version error. |

**Example:**
```json
{
  "type": "auth_ok",
  "user_id": "usr_abc123",
  "expires_at": "2026-05-23T11:00:00Z",
  "wire_mode": "json",
  "limits": {
    "max_subscriptions_per_connection": 1024,
    "max_subscriptions_per_identity": 2048,
    "max_connections_per_identity": 8,
    "subscribe_burst": 512,
    "subscribe_refill_per_second": 32
  },
  "protocol": { "version": 4, "capabilities": [] }
}
```

---

#### `auth_error`

Authentication failure. The server closes the connection after sending this message.

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"auth_error"` |
| `code` | string | The machine-readable code: a credential code of [the auth error envelope](access.md#auth-error-envelope). Also sent to an **open** session whose credential is revoked (`AUTH_CREDENTIAL_REVOKED`) or expires (`AUTH_CREDENTIAL_EXPIRED`), before the server closes it ([a revoked or expired credential](#realtime-revoked-credential)). `AUTH_DB_UNAVAILABLE`: the auth database could not be read, or the session's permissions could not be resolved, and the handshake is refused rather than left open; it is **retryable**: reconnect after a short wait with the same credential. A check the server refused for capacity is the refusal's own code (`MEMORY_BUDGET_EXCEEDED`, `WAL_CAPACITY_EXCEEDED`, `SERVICE_UNAVAILABLE`): reconnect after a short wait with the same credential; it is not invalid. |
| `message` | string | Human-readable error description. Match on `code`. |
| `remedy` | object? | The one thing to do about a credential refusal ([the auth error envelope](access.md#auth-error-envelope)); omitted for an unauthenticated data-plane caller. |
| `protocol_version` | number? | The server's protocol version, with `PROTOCOL_VERSION_UNSUPPORTED` only. |

**Example:**
```json
{
  "type": "auth_error",
  "code": "AUTH_CREDENTIAL_EXPIRED",
  "message": "Token has expired",
  "remedy": { "kind": "renew" }
}
```

The protocol-version refusal, then the close (`1008`). Terminal for both SDKs: no reconnect, no fallback to long poll.

```json
{
  "type": "auth_error",
  "code": "PROTOCOL_VERSION_UNSUPPORTED",
  "message": "This server speaks protocol version 5; the auth message names 4. Use a client of protocol version 5 — the SDK release published with this server — or send \"protocol_version\": 5 in auth.",
  "protocol_version": 5
}
```

---

#### `heartbeat`

Periodic liveness signal carrying the current **per-database change-event sequence** (`version`) and this node's consistency `token`. Clients **must not** infer a gap from `heartbeat.version` or from holes in `change.version` — the sequence is shared by all tables on the database, so a subscriber to table A legitimately sees holes from table B. Unintentional loss is a server-emitted `gap` message (below). `version` is **not** a WAL sequence; freshness for a later HTTP read is `token`.

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"heartbeat"` |
| `version` | number | Current change-event sequence (monotonically increasing). |
| `token` | string? | This node's current C-1 consistency token (42-hex). |

**Example:**
```json
{"type": "heartbeat", "version": 100042, "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213"}
```

---

#### `error`

General error, optionally scoped to a subscription or stream ID.

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"error"` |
| `id` | string? | Subscription or stream ID this error is scoped to. Null for connection-level errors. |
| `code` | string | Error code (see Error Codes section). |
| `message` | string | Human-readable error description. |
| `path` | string? | A JSON pointer (RFC 6901) into the **`subscribe` message** of the member at fault: `/spec/group`, `/spec/where/args/1`, `/spec/database`; `/name` for a named subscribe whose stored definition is not `Live` (the message names the stage); `/target`, `/filter` for a retired member. `""` for a message that names nothing to subscribe to. Omitted when the refusal is not a member's. The same field the HTTP error envelope carries ([Error Response Format](../http-api.md#error-response-format)) |
| `errors` | array? | A write stream's per-row rejections (`index`, `code`, `message`), as on `stream_ack`. Not a spec's refusals: a stream message carries one refusal at a time |

**Example:**
```json
{
  "type": "error",
  "id": "sub-orders-1",
  "code": "TABLE_NOT_FOUND",
  "message": "Table 'orders' does not exist"
}
```

A refusal of the subscribe's spec carries `path`:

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

---

#### `pong`

Liveness reply to a client `ping`.

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"pong"` |

---

#### `snapshot`

One page of a subscription's current data. Pages share one pinned `version`. More pages may follow until `snapshot_complete`.

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"snapshot"` |
| `id` | string | Subscription ID this snapshot belongs to. |
| `columns` | string[] | (**Lead S12, 0.6.0**) The page's column names: the spec's `select` outputs, or every column of the table. |
| `data` | array[] | (**Lead S12, 0.6.0**) The page's rows as column arrays: one array per column, one value per row, **each value in its type's JSON form** ([Values in a JSON answer](../http-api.md#data-types): a decimal a string at its scale, a `Timestamp` ISO text in UTC, a `Date` `yyyy-MM-dd`, a non-finite float `"NaN"` / `"Infinity"` / `"-Infinity"`) — in MessagePack too. May be empty (a page of no rows may also name no columns). |
| `version` | number | Pinned snapshot **change-event** version. Store this; pass as `resume_from` on reconnect, with `snapshot_complete.stream` as `resume_stream`. |
| `token` | string? | Consistency token of the snapshot cut (same string on every page and `snapshot_complete`). |
| `column_types` | object? | A map from column name to type name for every column whose values' form does not say its type. **Always named:** each `Timestamp` (`"Timestamp"`: ISO text), each `Date` (`"Date"`: `yyyy-MM-dd`), each decimal by its declared type (`"Decimal(18,2)"`: a string at the scale `s`), each [array column](../../guides/array-columns.md) (`"Double[]"`: **BL-035, 0.9.0**) and each `Expression` column (`"Expression"`: the formula's JSON object, **BL-1495, 0.15.0**). **Named by the value**, because the writer does not always know a column's type: a float column (`Double` / `Float32`) **only when the message carries a non-finite value** (its cell is then the string `"NaN"`, `"Infinity"` or `"-Infinity"`, which a reader takes as a float because the column says so), and an `Int64` / `UInt64` column **only when the message carries a value past ±(2⁵³ − 1)** (its cell is the integer in full, which a plain `JSON.parse` would round: a reader that can takes it from the value's source text, a C# reader as `long` / `ulong`). The same on every page that names a column (a page with no rows may name columns it does not hold), on an empty snapshot and on a subscriber denied by an embargo. **Omitted when the message has none of these**: a column that is not named holds another scalar — a `Bool`, `String`, `Guid`, an integer within ±(2⁵³ − 1) or a finite float. A `change` names the same for the columns its `row`, `prev` or `key` carries; read each message by its own `column_types`. MessagePack carries the same names. `Aouda.Client` reads a `Timestamp` as a UTC `DateTime`, a `Date` as a `DateOnly` and a decimal as a `decimal` (precision up to 28) or a `Decimal128`; `@aouda/client` keeps the text by default and reads a decimal exactly ([Timestamp semantics](../http-api.md#timestamp-semantics)). |

**Example** (a named subscription's snapshot: a decimal and a `Timestamp` column, both named):

<!-- golden: subscribe-named (a message as sent: the golden leaves out version and column_types) -->
```json
{
  "type": "snapshot",
  "id": "s2",
  "columns": ["id", "amount", "placedAt"],
  "data": [
    [107, 104],
    ["33.25", "200.00"],
    ["2026-12-01T06:00:00Z", "2026-11-29T23:59:00Z"]
  ],
  "version": 100040,
  "column_types": { "amount": "Decimal(18,2)", "placedAt": "Timestamp" }
}
```

(**Lead S12, 0.6.0; breaking**) A page is column arrays, as a query result is; it was `"rows": [{…}]`, one object per row.
`snapshot_complete` and `change` are unchanged: a change event still carries one row.

---

#### `snapshot_complete`

Marks the end of the paged snapshot. Clients must not treat accumulated `snapshot` rows as the full match until this arrives. Change events are held until this message; overflow during paging fails the subscribe (`SNAPSHOT_OVERFLOW`), not a mid-snapshot `gap`.

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"snapshot_complete"` |
| `id` | string | Subscription ID |
| `version` | number | Same pinned version as every preceding `snapshot` page |
| `row_count` | number | Total rows delivered across all snapshot pages |
| `total_matches` | number? | Present when the named query declared `count: true` — total matching rows, ignoring limit/offset |
| `warnings` | object[]? | Optional (e.g. `NAMED_QUERY_DEPRECATED` on a deprecated named query; `CONFLATE_NOOP` when default `conflate` cannot collapse inserts) |
| `token` | string? | Same C-1 string as every preceding snapshot page |
| `horizon` | string? | (**Horizon, 0.5.0**) The subscribed table's horizon, when it has one — a windowed materialized query's result or a table with retention. It is written as the rows carry the column: a `Timestamp` as ISO-8601 text in UTC with `Z` and the shortest fraction (`"2026-10-11T12:34:00Z"`; it was seven fractional digits), a `Date` as `yyyy-MM-dd`, the first day at or after the cutoff. It is read after the snapshot, so for a moment the snapshot can hold a row below it; a `horizon` message then follows. Apply it to the snapshot as to a notice: drop every row whose `horizon_column` lies below it or is null. Omitted for any other table. A windowed result's snapshot (and a named-query subscribe's `total_matches`) is its **stored** part: nothing below the horizon is computed for a subscription. |
| `horizon_column` | string? | (**Horizon, 0.5.0**) The column `horizon` applies to; present with it. |
| `horizon_column_type` | string? | (**Horizon, 0.5.0**) `"date"` when `horizon_column` is a `Date` column — its row values are `yyyy-MM-dd` text, and `horizon` is a day in that form (it was a day number, days since the Unix epoch). Omitted for a `Timestamp`. |
| `stream` | string | The change stream `version` and every later change's `version` are numbers of: 32 hex characters, made at each open of the database's engine, never persisted. Send it back as `resume_stream` with `resume_from`. A version is comparable only within one stream: a fresh snapshot of another stream has lower numbers — do not drop it for them. |

<!-- golden: subscribe-table (a message as sent: the golden leaves out version and stream) -->
```json
{
  "type": "snapshot_complete",
  "id": "s1",
  "version": 100040,
  "row_count": 2,
  "stream": "7d0c3f5e9a2b4c61b8e0f1a2d3c4b5a6",
  "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213"
}
```

---

#### `gap`

Server-emitted per-subscription overflow signal. The sequence number is **per-database**, so the client cannot infer a gap from `seq > last + 1`. On the first drop after a clean period the server emits exactly one `gap` on the affected subscription and unregisters it. Other subscriptions on the same connection are unaffected.

Feed `last_seq` to a new `subscribe` as `resume_from`, with the subscription's `resume_stream` (existing three-outcome path). This is **unintentional** loss. Distinguish from `change.values_skipped` (intentional conflation). A `gap` is a resume's; a notice that sets `ended` is not ([Notices](#subscription-notices)).

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"gap"` |
| `id` | string | Subscription that overflowed (already unregistered) |
| `last_seq` | number | Last successfully delivered change version, or the snapshot version if none |
| `discarded` | number | Events dropped in this clean period |

```json
{
  "type": "gap",
  "id": "sub-orders-1",
  "last_seq": 100041,
  "discarded": 17
}
```

---

#### `change`

Incremental row change on an active subscription. Sent whenever a row that **belongs to the subscription** — the membership predicate of its spec ([`subscribe`](#subscribe)) — is inserted, updated, or deleted; an update that moves a row into or out of the membership is delivered as an `update`. `row` and `prev` are projected to the spec's `select` (a named-query subscription's, to the definition's `select`, computed outputs included), each value in its type's JSON form ([Values in a JSON answer](../http-api.md#data-types)).

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"change"` |
| `id` | string | Subscription ID this change belongs to. |
| `op` | string | Operation: `"insert"`, `"update"`, or `"delete"`. |
| `row` | object? | New row values, by output name. Present for `"insert"` and `"update"`. Null for `"delete"`. |
| `prev` | object? | Previous row values before update. Present for `"update"` only. |
| `key` | object? | Primary key of the affected row, as the table has it (not a projection). Present for `"delete"`. |
| `version` | number | Per-database sequence version of this change. Do not infer gaps from holes. |
| `values_skipped` | number? | Present on conflated value updates: count of intermediate updates dropped. **Not** a `gap`. |
| `token` | string? | C-1 token of **this event's** WAL position. Hand to HTTP `?at_least=` to be sure the read sees this change. |
| `column_types` | object? | As on `snapshot`, for the columns `row`, `prev` or `key` carries: its `Timestamp`, `Date`, `Decimal(p,s)`, array and `Expression` columns, and a float or 64-bit integer column whose value needs the name (above); omitted when there is none. An embargoed subscription's held update that is released as a delete names its key's typed columns too. |

**Example — insert** (a change of `subscribe-table`'s subscription: `id` and `amount`):
<!-- no golden: an insert of subscribe-table's subscription (the golden holds its snapshot only) -->
```json
{
  "type": "change",
  "id": "s1",
  "op": "insert",
  "row": {"id": 108, "amount": "75.00"},
  "version": 100041,
  "column_types": {"amount": "Decimal(18,2)"}
}
```

**Example — update:**
<!-- no golden: an update of subscribe-table's subscription (the golden holds its snapshot only) -->
```json
{
  "type": "change",
  "id": "s1",
  "op": "update",
  "row":  {"id": 104, "amount": "210.00"},
  "prev": {"id": 104, "amount": "200.00"},
  "version": 100042,
  "column_types": {"amount": "Decimal(18,2)"}
}
```

**Example — delete:**
<!-- no golden: a delete of subscribe-table's subscription (the golden holds its snapshot only) -->
```json
{
  "type": "change",
  "id": "s1",
  "op": "delete",
  "key": {"id": 102},
  "version": 100043
}
```

---

<a id="subscription-notices"></a>

#### Notices: `truncated`, `loaded`, `horizon`, `range_delete`

(ADR 0020 `CS-1`–`CS-5`) A **notice** is a change event that names **no row**: the table's rows changed in a way one `change` per row would not say, or would say at a cost no stream bears. There are four. `horizon` and `range_delete` (**Horizon, 0.5.0**) say that rows below a time are gone; `truncated` says that every row is; `loaded` says that a bulk load committed rows. They share one set of rules:

| Rule | What it means |
|---|---|
| **Sequenced** | A notice takes the next change-event sequence of the database and goes through the table's resume buffer. Its `version` is that sequence; a client resumes from it as from a `change` — **except an `ended` notice's** (below). A notice whose `version` is not above the subscriber's snapshot sequence is never sent to it: the snapshot already reflects it. |
| **Tokened** | `token` is the consistency token of the log head when the notice is published, at or past the commit that made it: a read at it sees what the notice announces. Omitted when the server cannot encode one. |
| **Past the filter, not past the deny** | A notice goes to every subscription of the table whose caller is not denied the table, whatever its spec's `where`, `from.filter`, row rule or a named query's bound `where`: it names no row, so there is nothing to filter and nothing to leak but the fact. It therefore carries **nothing computed from rows** — no count, no value, no key — only what the statement, the horizon or the job named (a column, a time, a job id). |
| **Replayed** | A resume replays it in order. An embargo release delivers it. |
| **Never conflated away** | A conflated subscription sends what it holds for the subscription first, so a held update is never delivered after the notice that removed its row. |
| **Never to maintenance** | A materialized query's maintenance never sees a notice. A `truncated` or `loaded` of a materialized result's **source** sends no notice to the result's subscribers: the result is rebuilt, and they see the rebuild's `change` events. |

**The order against a token** (a subscriber holds a snapshot at token `T₀`):

| Event | Position in the stream | A read at its `token` sees | On a resume from an earlier `version` |
|---|---|---|---|
| `change` | its commit's | the change | replayed |
| `range_delete` | inside its statement's commit, so a row inserted after it arrives after it | the rows below the cutoff gone | replayed |
| `horizon` | after the horizon's publish | the rows below the horizon gone | replayed |
| `truncated` | inside the truncate's commit, under the table's commit lock | an empty table (plus what committed after it) | replayed; applied in place |
| `loaded` | after the job's commit point, before the commit call returns | the loaded rows | replayed, and ends the subscription |

**`ended`: whether the subscription survives the notice.** Every notice has `ended` (a boolean, written only when `true`). A notice is applied **in place** when the rows the client holds can be corrected by the notice's own rule: the subscription's rows are one source's rows, filtered, with the notice's column among them **under its own name**. Otherwise the notice says `"ended": true`:

- **The server has unregistered the subscription** before sending it (as after a `gap`), after the conflater sent what it held. No further message comes for that `id`. Its place under the per-connection and per-identity caps is free before the client asks again.
- **The client discards every row it holds and subscribes again without `resume_from`**: a fresh snapshot. **An ended notice's `version` is not a resume point.** A client that resumed from it would be served the buffer's events after it and never the rows the notice announced (for `loaded`, the whole load), and the server cannot tell such a resume from a legitimate one: the rule is the client's. After a `gap` a client resumes; after `ended` it must not. Both SDKs subscribe again themselves, fresh, and hand the application the notice followed by the new snapshot.
- A resume that **replays** an ended notice sends it and stops: nothing after it is replayed.

`ended` is `true` for every **`loaded`**, and for a **`horizon`** or **`range_delete`** of a subscription whose projection does not hold the notice's column under its own name — the `select` leaves the column out, renames it (`ts` selected as `t`), or computes an output that carries its name (`dateTrunc('day', ts)` as `ts`: its value is not the column's), and a named subscription's `select` is read the same way. It is also `true` for any notice on a subscription of more than one source or with a stage over rows outside the held set (`group`, `having`, `distinct`), which `Live` does not admit today. **`truncated`** needs no column and is applied in place for every subscription of one source. `limit` and `orderBy` never set `ended`: they shape the snapshot, and a held row stays correct under a notice whether or not the snapshot was capped.

**A notice's time** (`horizon`, `range_delete`, `snapshot_complete`'s `horizon`) is written as the rows carry the column: a `Timestamp` as ISO-8601 text in UTC with `Z` and the shortest fraction, at most seven places (`"2026-10-01T00:30:00.123Z"`; it was always seven, `"2026-10-01T00:30:00.1230000Z"`), a `Date` as `yyyy-MM-dd` — **the first day at or after the cutoff**, so "a held row's day is below the text" is exactly "its midnight is below the cutoff". `column_type: "date"` names a `Date` column, as before.

**An embargoed subscription's notice** goes through its embargo hold ([Embargo](../../auth/authorization.md#embargo)): a `truncated` drops every held change and is sent; a held change a `horizon` or `range_delete` covers is never released after it; the notice's time is at most the subscriber's cutoff (`now − embargoSeconds` plus one tick, for a `Date` column the first day at or after it). A hold that releases nothing sends none — except a notice that **ends** the subscription, which is sent with its time clamped to the earliest instant (the hold has released no row and must show no time), and nothing held is released after it.

A client that does not know a notice type ignores it ([Type Discriminator](#type-discriminator)) and keeps rows the server no longer returns until it subscribes again. See [Real-time Streaming — Horizons and range deletes](../../guides/real-time.md#horizons-and-range-deletes).

---

#### `truncated`

(ADR 0020 `CS-3`, BL-1066) One per committed `TRUNCATE` of the subscribed table, in the table's change stream **inside the truncate's commit**: between the last change committed before it and the first committed after. A truncate that aborts sends nothing; an edge table's truncate sends it too. The client **drops every row it holds** for the subscription and goes on: its horizon floor is unchanged, and every `change` with a larger `version` is applied as usual — an insert committed after the truncate arrives after the notice and stays. A notice of the rules above; **applied in place** unless `ended`.

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"truncated"` |
| `id` | string | Subscription ID |
| `table` | string | The table that was truncated: the subscription's source |
| `version` | number | Change-event sequence of the notice; resume from it as from a `change` |
| `token` | string? | Consistency token of the notice, when the server can encode one: a read at it sees the table empty (plus what committed after the truncate) |
| `ended` | boolean? | `true` when the subscription was unregistered with this message (above); omitted when false |

```json
{ "type": "truncated", "id": "s1", "table": "orders", "version": 100046, "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213" }
```

---

#### `loaded`

(ADR 0020 `CS-4`, BL-1160) A bulk-load job committed rows into the subscribed table. **No `change` is sent for them**: the subscription has **ended**. The server unregistered it after this message; the client discards its rows and **subscribes again without `resume_from`** — a fresh snapshot, read after the load is visible. One `loaded` per job **and table it wrote rows into** (a job that loaded three tables sends one on each; a table it wrote no row into gets none), sent to every subscriber the table's policy does not deny and replayed on a resume. An aborted job sends nothing; an idempotent retry answered from the job's record commits nothing and sends nothing.

It is **published first thing past the job's commit point — before the write-concern wait** and before the commit call returns. A load whose write-concern barrier then times out (its `:commit` answers `writeConcernTimedOut: true`) has already published it: its rows are committed and visible, and its subscribers are told. A write the caller makes after `:commit` returns arrives after the notice.

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"loaded"` |
| `id` | string | Subscription ID |
| `table` | string | The table the job wrote |
| `job` | string | The bulk-load job id as the [bulk-load API](bulk-load.md#bulk-load-api) spells it (`jobId`): an identifier only |
| `version` | number | Change-event sequence of the notice. **Not a resume point**: the subscription ended |
| `token` | string? | Consistency token of the notice, when the server can encode one: at or past the job's closing frame, so a read at it sees the loaded rows |
| `ended` | boolean | Always `true` |

It carries **no row count**: a notice reaches every subscriber not denied the table, whatever its row rule, so a count of the job's rows would tell a subscriber whose rule shows it one tenant how many rows every tenant loaded. The new snapshot gives each subscriber its own.

```json
{ "type": "loaded", "id": "s1", "table": "orders", "job": "6f1c0a9d2e3b4c5d8e7f1a2b3c4d5e6f", "version": 100047, "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213", "ended": true }
```

**The cost**, stated: every subscriber of a loaded table subscribes again after a job. The snapshots are bounded by `MaxSnapshotRows` and the read governor and are paged, and the per-identity subscribe rate (`SUBSCRIBE_RATE_EXCEEDED`, which both SDKs retry after) spreads a burst.

---

#### `horizon`

(**Horizon, 0.5.0**) The subscribed table's horizon rose — a windowed materialized query's result, or a table with retention
(the server's clock advanced, or a `DELETE` before a time expired rows early). Every row whose `column` lies below `horizon`, or is
null there, is gone: drop what you hold below it and keep no later row below it. No `change` is sent for those rows. One per published
advance. A notice of the rules above.

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"horizon"` |
| `id` | string | Subscription ID |
| `column` | string | The column the horizon applies to (a windowed result's window column; a table's first cluster column) |
| `horizon` | string | The new horizon in the column's row form: a `Timestamp` as ISO-8601 UTC text with `Z` and the shortest fraction (`"2026-10-09T00:01:00Z"`), a `Date` as `yyyy-MM-dd`, the first day at or after the cutoff |
| `version` | number | Change-event sequence of the notice; resume from it as from a `change` (not an `ended` one's) |
| `token` | string? | Consistency token of the notice, when the server can encode one |
| `column_type` | string? | `"date"` when `column` is a `Date` column (its row values are `yyyy-MM-dd` text); omitted for a `Timestamp` |
| `ended` | boolean? | `true` when the subscription's projection does not hold `column` under its own name, so the client cannot apply the notice to its rows: the subscription was unregistered after this message — discard the rows and subscribe again. Omitted when false |

```json
{ "type": "horizon", "id": "sub-candles", "column": "Minute", "horizon": "2026-10-09T00:01:00Z", "version": 100057 }
```

---

#### `range_delete`

(**Horizon, 0.5.0**) On a table **without** retention, one `DELETE` whose whole predicate was `column lt X` (`before` = `X`) or
`column lte X` (`before` = the successor of `X` at the column's resolution) deleted every row whose `column` lay below `before`, at
this point of the stream. Drop what you hold below it; a row with a null time was not deleted. No horizon is installed: rows that
arrive after this message are live whatever their time. No per-row `change` is sent. A notice of the rules above.

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"range_delete"` |
| `id` | string | Subscription ID |
| `column` | string | The time column the statement compared |
| `before` | string | The exclusive cutoff in the column's row form: a `Timestamp` as ISO-8601 UTC text with `Z` and the shortest fraction, a `Date` as `yyyy-MM-dd`, the first day at or after the cutoff |
| `version` | number | Change-event sequence of the notice |
| `token` | string? | Consistency token of the notice, when the server can encode one |
| `column_type` | string? | `"date"` when `column` is a `Date` column (its row values are `yyyy-MM-dd` text); omitted for a `Timestamp` |
| `ended` | boolean? | As on `horizon`. Omitted when false |

```json
{ "type": "range_delete", "id": "sub-trades", "column": "Ts", "before": "2026-07-01T00:00:00Z", "version": 100060 }
```

(**Horizon, 0.5.0**) A `range_delete` is emitted inside the statement's commit, so a row inserted after it arrives after it.

---

#### `unsubscribed`

Confirms a subscription has been cancelled.

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"unsubscribed"` |
| `id` | string | Subscription ID that was cancelled. |

**Example:**
```json
{"type": "unsubscribed", "id": "sub-orders-1"}
```

---

#### `stream_ready`

Confirms a write stream is open and ready to receive rows.

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"stream_ready"` |
| `id` | string | Stream ID that is ready. |

**Example:**
```json
{"type": "stream_ready", "id": "stream-metrics-1"}
```

---

#### `stream_ack`

Acknowledges durable receipt of rows through the given sequence number. May include per-row rejection details.

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"stream_ack"` |
| `id` | string | Stream ID. |
| `through` | number | All rows in batches with `seq ≤ through` have been durably written, except the rows of batch `through` that `errors` names. |
| `errors` | array? | Per-row rejection details. Null or absent when all rows were accepted. |
| `write_concern_status` | object? | Frame `through`'s write concern — its table's, else its database's (a stream names none of its own) — on a replica-set member for `majority` / `all`: `requested`, `achieved` (`one` when degraded), `acks_received`, `acks_required`, `was_degraded`, as an HTTP write's `writeConcernStatus`. Absent on a standalone and for `one`. |

**Per-row error:**

| Field | Type | Description |
|---|---|---|
| `index` | number | 0-based row index within the rejected batch. |
| `code` | string | Error code. |
| `message` | string | Human-readable description. |

**Example — all rows accepted:**
```json
{"type": "stream_ack", "id": "stream-metrics-1", "through": 3}
```

**Example — partial rejection:**
```json
{
  "type": "stream_ack",
  "id": "stream-metrics-1",
  "through": 3,
  "errors": [
    {"index": 1, "code": "AUTH_ROW_DENIED", "message": "The row is outside what the caller may write."}
  ]
}
```

**A frame waits for its write concern.** On a replica-set member a frame to a table whose concern
is `majority` or `all` is acknowledged only once that many members hold it durably, and the `stream_ack` carries `write_concern_status`. A
frame whose concern is not achieved in time under `onWriteConcernTimeout: Fail` is **never acknowledged**: the server sends `error` with
`WRITE_CONCERN_TIMEOUT` for the stream and closes it (`stream_closed`). That frame **was written** — its rows are applied; do not send it
again as unwritten — and the frames sent behind it were not (the stream is gone: they get `STREAM_NOT_FOUND`). Before, every frame was
acknowledged before any replica held it, whatever its table's concern. A standalone waits for nothing.

`AUTH_ROW_DENIED` at an index is a row outside the `where` of every write statement of the caller; the frame's other rows are written. (**BL-1227, 0.9.0**) With
`mode: "upsert"` that includes a row whose key names a stored row the caller may not write (another partition, another row conditions
owner): an upsert may replace only a row the caller may write.

---

#### `stream_closed`

Confirms a write stream has been closed.

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"stream_closed"` |
| `id` | string | Stream ID that was closed. |

**Example:**
```json
{"type": "stream_closed", "id": "stream-metrics-1"}
```

---

### WebSocket Session Lifecycle

**Subscription lifecycle:**
```
Client                                  Server
  ──── auth ──────────────────────────►
  ◄─── auth_ok ────────────────────────
  ──── subscribe (id="sub1") ──────────►
  ◄─── snapshot (id="sub1") ─────────── (current rows)
  ◄─── change   (id="sub1", op=insert)  (as rows change)
  ◄─── change   (id="sub1", op=update)
  ◄─── truncated (id="sub1")            (a notice: drop every row, go on)
  ──── unsubscribe (id="sub1") ────────►
  ◄─── unsubscribed (id="sub1") ────────
```

A notice with `"ended": true` (always `loaded`) ends the subscription from the server's side: no `unsubscribed` follows, the `id` is free, and the client discards its rows and sends `subscribe` again without `resume_from` ([Notices](#subscription-notices)):

```
  ◄─── loaded (id="sub1", ended=true)   (the server unregistered "sub1")
  ──── subscribe (id="sub1", spec=…) ──► (no resume_from: a fresh snapshot)
  ◄─── snapshot (id="sub1") …
```

**Write stream lifecycle:**
```
Client                                  Server
  ──── stream_open (id="s1") ──────────►
  ◄─── stream_ready (id="s1") ─────────
  ──── stream_rows (id="s1", seq=1) ───►
  ◄─── stream_ack  (id="s1", through=1)
  ──── stream_rows (id="s1", seq=2) ───►
  ──── stream_rows (id="s1", seq=3) ───►
  ◄─── stream_ack  (id="s1", through=3)
  ──── stream_close (id="s1") ─────────►
  ◄─── stream_closed (id="s1") ─────────
```

<a id="realtime-revoked-credential"></a>

### Realtime: a revoked or expired credential (**BL-1001, 0.14.0**; **BL-1464, 0.16.0**)

An open WebSocket or long-poll session ends when the credential it authenticated with stops authenticating over HTTP. That holds for every credential: a stored, derived or limited key, and a session token. A limited key also ends with its parent. Up to 0.13.0 a session opened with a key was never re-checked: a revoked key's socket kept receiving changes, accepting subscribes and writing rows until it closed.

**When.**

- **At once, on the node where it happens.** A credential is revoked (`POST …/credentials/{id}/revoke`) or deleted (`DELETE …/credentials/{id}`), and a reload that removes a declared one does the same; a principal is disabled or deleted (every credential of it); an OIDC trust is removed (the sessions exchanged through it). From the moment the answer is sent, the session handles no further message: a `subscribe` gets no answer, and a `stream_rows` that arrives after that is not written and gets no `stream_ack`. The WebSocket then receives `auth_error` and is closed; a long-poll whose poll is waiting answers `401` at once. A session on a **replica**, which applies the revoke from replication and announces nothing, ends within one heartbeat instead.
- **Within one heartbeat, for everything else.** The interval is `Aouda:WebSocket:HeartbeatInterval`, default 20 s. That covers a credential whose expiry passes (a key's `expiresAt`, a session token's `exp`, including an expiry set after the connect), a session that is signed out, ended or revoked (a session has no push), a refresh token that was reused, and a password that was changed. The WebSocket checks at every heartbeat. A long-poll session checks its expiry on every request and everything else at its next `poll` or `send`, at most once per interval. A write stream also checks before it writes a frame batch. A check the server cannot complete (a read refused for capacity) is made again at the next interval; it never ends the session.

**A write in flight may or may not have been written.** Rows with a `stream_ack` are written. A `stream_rows` the server was already writing when the credential ended may still commit, and its `stream_ack` may never arrive because the socket closes. Treat a `stream_rows` without a `stream_ack` as **unknown**, not as unwritten: re-send it idempotently with a valid credential (in `upsert` mode, or with rows whose primary key makes a repeat harmless), or read the table before re-sending. Re-sending it in `insert` mode can duplicate rows or fail on a duplicate key.

**What the client receives.** The same two codes on every transport:

| Cause | `code` | `remedy` |
|---|---|---|
| A key revoked or deleted; a key whose principal is disabled or deleted; a limited key whose parent ended; a session that is signed out, ended or revoked; a session exchanged through an OIDC trust that was removed | `AUTH_CREDENTIAL_REVOKED` | `{ "kind": "none" }` |
| A key past its `expiresAt`; a session token past its `exp` | `AUTH_CREDENTIAL_EXPIRED` | `{ "kind": "renew" }` |

- **WebSocket:** an [`auth_error`](#auth_error) frame with that `code`, `message` and `remedy`, then a close with status `1008` (policy violation) and the code as the close reason.
- **Long-poll:** `401` with `{ "code", "message", "remedy" }`; the session is removed, so the request after that is `404 SESSION_NOT_FOUND`. Open a new session with a valid credential.
- **`GET /admin/node/logs/stream`:** a last `auth_error` event ([above](backup-and-cluster.md#get-adminnodelogsstream)), without `remedy`.

A client that holds a refresh token refreshes it and opens a new session on `AUTH_CREDENTIAL_EXPIRED`; on `AUTH_CREDENTIAL_REVOKED` there is nothing to renew: an operator has to act. `message` is for people: match on `code`.

---
