---
title: "HTTP API"
nav_order: 1
parent: "Reference"
has_children: true
---

# Aouda Wire Protocol — protocol version 5

> **Canonical location.** This file is the public wire / HTTP API reference (formerly multi-repo `WIRE-PROTOCOL.md`). Prefer the client SDKs (`Aouda.Client`, `@aouda/client`) for application code; use this document for endpoint shapes and protocol details. Do not recreate `WIRE-PROTOCOL.md` copies in other Aouda repos.

**This reference is in parts.** Each part is a page; every anchor of the earlier single page is on one of them.

See the list of parts under [Endpoints](#endpoints).

This document specifies the JSON-based wire protocol for Aouda client-server communication.

## Overview

- **Transport**: HTTP/1.1 and HTTP/2
- **Format**: JSON for all messages
- **Rows on the wire**: column arrays — `columns` and `data`, one array per column — in every JSON result and every JSON write body (**Lead S12, 0.6.0**: the row-object forms, `format=rows` and `"rows": [{…}]` bodies, are gone); binary [column-batch frames](http-api/bulk-load.md#the-column-batch-frame-acb2) on request
- **Content Type**: `application/json`

## Protocol Version

The protocol version is **one number, `5`** (since 0.20.0; `4` in 0.19.0 — the wire moved after it: a materialized query's repair, rebuild and coverage status, the refresh's token and record), for every transport: the `X-Aouda-Protocol-Version` header on
HTTP and long poll, the realtime `auth` message's `protocol_version` member, and `auth_ok.protocol.version`. It moves by one for every
release whose wire contract changed since the last, additive or not. **There is no window and no negotiation**: a server speaks one
version, and a request naming another is refused. The client SDKs send it on every request; use the SDK release published with the
server.

The read surfaces of protocol 4 take the [query spec](http-api/databases-and-queries.md#post-apidatabasesdbquery): `POST …/query`, the branch query, a named query's `spec`, a materialized query's `spec` and a subscription's `spec` are one document, and a write's `where` is the same expression. A member of the query shape protocol 3 used is refused `400 QUERY_FORM_RETIRED`, naming the member and its replacement ([Retired members](http-api/databases-and-queries.md#retired-members)).

### Request Header
```
X-Aouda-Protocol-Version: 5
```

### Response Header
All responses, refusals included, carry the server's version (a browser may read it: it is a CORS-exposed header):
```
X-Aouda-Protocol-Version: 5
```

### What the server does with it

| The request names | Server behavior |
|---|---|
| Nothing (no header) | Served. `curl`, probes, a browser's OIDC redirect and a replica join name none. The `aouda` CLI and the installer name `4`: against a server of another version a command prints the server's refusal and exits `1`. |
| `4` exactly | Served. |
| Anything else — another number (`1`, `2`, `3`), an empty value, `+4`, `04`, `4.0`, text, two values (`4, 4`) or two header lines | `400 Bad Request`, code `PROTOCOL_VERSION_UNSUPPORTED`, no `Retry-After`: no retry can succeed. |

The refusal is checked on every route (data, auth, admin, long poll, `/health`, `/ready`, an unknown path) on both listeners, before
setup mode, the WebSocket upgrade, authentication and the controllers: a refused request reads and writes nothing. On the data-plane
listener a route that listener does not serve keeps its own `404`. It is checked **after** CORS, so a cross-origin caller (Studio, a
browser app) reads the refusal; before this change a browser saw a network error. A preflight names no version and is answered as before.

The body is the protocol error envelope with a `remedy` and the request's id (the caller's `X-Request-Id`, else the correlation id);
the server's log has one line for the refusal: `Request refused.` at `Warning`, with the code, the caller's
`X-Request-Id` as `requestId` (`-` when it sent none) and the correlation id as `correlationId`, bounded like every refusal line
([Logs](../deployment/linux.md#logs): at most ten a second per code at `Warning`, so a fleet of old clients after an upgrade does not
flood the log). The version the request named is a `Debug` line of the category `Aouda.Server.Middleware.ProtocolVersionCheckMiddleware`,
off by default; `Logging__LogLevel__Aouda.Server.Middleware.ProtocolVersionCheckMiddleware=Debug` shows it. The body:

```json
{
  "error": "This server speaks protocol version 5; the request names 4.",
  "code": "PROTOCOL_VERSION_UNSUPPORTED",
  "requestId": "6f1c0a2b9d3e4f50",
  "remedy": "Use a client of protocol version 5 — the SDK release published with this server — or send X-Aouda-Protocol-Version: 5."
}
```

A value that is not a plain integer of at most nine digits is never named back, in the body or in a log line ("the request names a
value that is not a version"): it is a caller-chosen string.

### On the realtime connection

A browser cannot set a header on a WebSocket upgrade, so the version also travels in the [`auth` message](http-api/websocket.md#websocket-auth):
`"protocol_version": 5`. Absent, the handshake goes on (as a request with no header is served); `5` (the JSON integer) is served;
anything else — `2`, `4`, `"5"`, `null`, `5.0`, a MessagePack float — is answered `auth_error` with code `PROTOCOL_VERSION_UNSUPPORTED`
and the server's `protocol_version`, then the close (`1008`), before the database, the wire mode or the credential are looked at (no
failed key is counted for it). The check reads the raw message, so an `auth` that also has a member the server does not take is told
its version first. `auth_ok.protocol.version` is the same number; an SDK refuses a server whose `auth_ok` names another, or none. Long
poll is HTTP and carries the header. The server logs each such refusal on one line (the code, the version named and its own), at
`Warning` for at most ten a second and at `Information` past that, the next `Warning` line saying how many went below
(`Suppressed=`), as it does for an HTTP refusal: a fleet that keeps reconnecting with another version does not flood the log.

### Database context

The protocol requires a **`database`** field in all request bodies that target a database (query, insert, update, delete, create table, and table/schema operations). The field must be a non-empty string and must match the database name in the URL path (e.g. `POST /api/databases/{db}/query` → body must include `"database": "{db}"`). Matching is **case-sensitive** (ordinal string comparison). Missing or empty `database` returns `400 Bad Request` with code `MISSING_DATABASE`. If `database` does not match the path, the server returns `400` with `INVALID_REQUEST` and may include `details` with `pathDatabase` and `bodyDatabase` for debugging.

## Standard Request Headers

| Header | Required | Description |
|--------|----------|-------------|
| `Content-Type` | Yes (for POST/PUT) | Must be `application/json` |
| `X-Aouda-Protocol-Version` | No | The protocol version the client speaks: `5` (since 0.20.0; `4` in 0.19.0). None named is served; any other value is `400 PROTOCOL_VERSION_UNSUPPORTED` ([Protocol Version](#protocol-version)). |
| `X-Request-Id` | No | Correlation ID (echoed in response) |
| `X-Read-Preference` | No | Read preference for query routing |
| `X-Aouda-Token` | No | Consistency token (`AtLeast`). 66-character lowercase hex (42 before). Query `at_least` **wins** when both are sent. Empty value is `TOKEN_MALFORMED`. **Not** the fencing header `X-Aouda-Current-Token`. No longer true: the fencing header is removed — a write in a replica set carries no fencing token. |
| `X-Aouda-Wait-Ms` | No | Freshness wait budget in milliseconds (query `waitMs` wins). Default 250 when a token or lag budget is in play. Cap 30 000. |
| `X-Aouda-On-Exceeded` | No | `wait` \| `fetchPrimary` \| `fail` (query `onExceeded` wins). Default is **role-aware** (BL-525): `wait` on `Primary`/`Standalone`, `fetchPrimary` on a secondary. An explicit value is never rewritten. |
| `Authorization` | On the admin listener, yes. On the data-plane listener, no: no credential acts as `anonymous`. (**BL-1464, 0.16.0**) | `Bearer` one key (`aouda_<id>_<secret>`) or one session token. Sign-up, sign-in, refresh and password reset take no credential; a bearer on those routes is ignored. |

## Standard Response Headers

All API responses include:

| Header | Description |
|--------|-------------|
| `X-Aouda-Protocol-Version` | The server's protocol version (`5`; **0.20.0**), on every response, refusals included |
| `X-Served-By` | Address of the server that handled the request |
| `X-Server-Role` | Current role (Primary, Secondary, Hidden, Standalone) |
| `X-Request-Id` | Echoed from request if provided |
| `X-Auth-Database` | **On 401 auth errors only (optional).** Legacy/discovery hint. Clients should use the same auth context as the request: server auth → `POST /api/auth/signin`; app auth → `POST /api/databases/{db}/auth/signin`. Omitted when not applicable. |
| `X-Aouda-Token` | Observed consistency token (66-hex; 42 before). Set on mutation and read success **and** on `TOKEN_*` errors. Same value as JSON `token`. Distinct from `X-Aouda-Current-Token` (integer fencing token on writes in a replica set). No longer true: the fencing header is removed — a write in a replica set carries no fencing token. |

<a id="access-principals-credentials-and-policy"></a>

## Read Preferences

Read preferences control which replica serves a read request.

### Header
```
X-Read-Preference: Primary
```

### Query Parameter (takes precedence over header)
```
POST /api/databases/mydb/query?readPreference=Secondary
```

### Valid Values

| Value | Description |
|-------|-------------|
| `Primary` | Read from primary only (**default** — unchanged) |
| `PrimaryPreferred` | Prefer primary, fall back to secondary |
| `Secondary` | Read from any secondary (not hidden) |
| `SecondaryPreferred` | Prefer secondary, fall back to primary |
| `Nearest` | Read from lowest-latency member |
| `Hidden` | Explicitly target hidden replica |
| `SecondaryWithMaxLag` | Secondary that also satisfies the lag budget (`maxLagBytes` / `maxLagSeconds` / `maxStalenessMs`). Enforced at **request time** on the receiving node. |

Lag query parameters (AND-ed when both byte and time bounds are set): `maxLagBytes`, `maxLagSeconds` (measured staleness of the last applied commit-class WAL frame — **not** lag-bytes ÷ 1 MB/s), `maxStalenessMs` (bound as `maxLagSeconds = maxStalenessMs / 1000.0`). `MaxLagBytes` is unchanged. On a replica the staleness is measured from the later of the last commit it applied and the last heartbeat of its primary whose position it had applied: a caught-up replica of an idle primary is not stale (before, a time budget was never met on a replica). See [Freshness](../guides/freshness.md).

### Behavior

- **Standalone mode**: Ignores read preference (serves all requests)
- **Hidden replicas**: Only serve `Hidden` preference, reject all others with `421 Misdirected Request` (`MISDIRECTED_REQUEST`) **before** any freshness wait
- **Invalid values**: Default to `Primary`
- **Lag / token gate**: when a consistency token or lag budget is presented, a behind node waits up to `waitMs` then applies `onExceeded`. Role mismatch stays `MISDIRECTED_REQUEST`. Freshness miss on a replica that *can* serve the role is `TOKEN_UNSATISFIED` / `TOKEN_FETCH_PRIMARY`.

---

## Consistency tokens and freshness

User guide: [Freshness and replica consistency](../guides/freshness.md).

The token is an opaque sortable **66-character lowercase hex** string (version 2 — it was 42 characters, version 1, which is now refused `400 TOKEN_MALFORMED`, `version 1 found, 2 expected`). Semantics are `AtLeast` (lower bound), never point-in-time `AsOf`. It names the database's **branch** — its WAL root and the term of the epoch its position lies in — so it is covered only on that branch, at or below the position the node has applied: a token from before a restore, a wiped data directory or a re-created database, of a write a crash lost from an `os` database's unsynced tail, or of a write a point-in-time recovery undid is `TOKEN_EPOCH_SUPERSEDED`; a token of an epoch the node has not seen yet waits (`onExceeded`). A standalone server opens a new epoch at every start. See [what a token survives](../guides/freshness.md#what-a-token-survives).

| Mechanism | Details |
|-----------|---------|
| Present | Request header `X-Aouda-Token` or query `at_least`. **Query wins.** Empty is `TOKEN_MALFORMED`. |
| Return | Response header `X-Aouda-Token` and JSON `token` on mutation/read success and on `TOKEN_*` errors |
| Current | `GET /api/databases/{db}/token` → `{ "database", "token" }` |
| Wait | `waitMs` / `X-Aouda-Wait-Ms` (default 250, cap 30 000) |
| Action | `onExceeded` / `X-Aouda-On-Exceeded`: `wait` → 409 `TOKEN_UNSATISFIED`; `fetchPrimary` → 421 `TOKEN_FETCH_PRIMARY` (server does **not** proxy); `fail` → 409 immediately. **Omitted default is role-aware** (BL-525): `wait` on `Primary`/`Standalone`, `fetchPrimary` on a secondary. Explicit `fetchPrimary` is still 421 on every role. |
| Named-query freshness | Declared on the named query, keyed by the path/batch/subscribe **name**. A name with no `freshness` block is fail-safe (primary-only + `readYourWrites`). Loosening is 400 `FRESHNESS_LOOSENED`. |
| Materialized query | (**WorkloadCore, 0.3.0**) A token-bearing read of a materialized query (`POST …/query` naming it — its own route `POST …/materialized-queries/{name}/query` is retired — and subscribe) is covered only when the query is **current** for that token by the one rule its status reports as `current`: no lost update, nothing queued or in flight for it or for the queries it is built on, no commit to its source still being routed, and its frontier at or past the token. **Per position**: the query covers `T` when it is `Ready`, has no hole, and its `coveredThrough` is at or past `T` — the conditions above are what raise `coveredThrough`, not conditions of every answer, so once a token is covered it stays covered while no hole opens, though newer commits keep arriving (a hole, or a committed bulk load into a source on its chain whose rows are not yet in the result, makes it covered for no token until it settles). A rebuild does not uncover it either: a query `Rebuilding` over a result it had published (a `:refresh` of a `Ready` query) covers `T` by the same rule, since that result is the one read until the rebuild publishes, and a commit during the rebuild is covered once it does; a first build, or a rebuild of a query in `Error`, covers no token. A `currency: "rebuild"` query is the exception: every commit to its source opens a hole, so under steady writes it is covered for no token except between a rebuild's publish and the next commit. A `:refresh` returns the token to wait for. Before, the frontier alone was compared, so a query that had lost an update, or whose bulk load or routed commit was not yet in its result, answered a token its frontier covered. The same rule judges a named query whose table or join side is a result (execute and batch) and a `/query` whose join side is a result; a read of several results is covered by the lowest of them, and its response token is no higher. |
| Formula table | (**ADR 0072, 0.14.0**) A token on any read of a table that has an `Expression` column (`/query`, a join side, a named query, subscribe) — input rows included — is judged by the **formula maintainer's progress**: it is covered once every commit up to the token has been recomputed, and a commit that left a value unchanged covers it. A lapse is `409 TOKEN_UNSATISFIED` whatever `onExceeded` says (`fetchPrimary` does not turn it into a `421`; `fail` answers `409` at once). A replica answers `421 FORMULA_TOKEN_REQUIRES_PRIMARY`; a node whose maintainer is not running, `503 FORMULA_NOT_MAINTAINED`. A read joining a formula table and a materialized query's result is covered as far as both are; a materialized query built over a formula table is not yet judged by the formula maintainer (BL-1486). A snapshot's token and a change event's token are covers (keep the highest), a notice's is not. See [Formulas](../guides/formulas.md#when-values-change-eventual-consistency-and-tokens). |
| Bulk-load commit | Field is `token`, **not** `walPosition` |
| Streaming | Optional `token` on `snapshot`, `snapshot_complete`, `change`, `heartbeat` alongside `version`. `resume_from` remains the change-event sequence. Subscribe may send `at_least` / `wait_ms` / `on_exceeded`. Heartbeat `version` is **not** a WAL sequence. |

Admin replication `walPosition` on `GET /admin/replication/status` is lag observability, not this token.

MQ list/status stamp `token` as the **maintenance watermark** (`D-9`), not a raw WAL offset. A token-bearing MQ read waits on that watermark.

`POST …/materialized-queries/{name}/query` is **retired**: it read a result whole — every row into memory, no `limit`, no cursor — which is what a server that never runs out of memory cannot do. A result is read as the table it is, with [`POST …/query`](http-api/databases-and-queries.md#post-apidatabasesdbquery) and `"from": { "table": "<the query's name>" }`, a page at a time (`limit`, and `after` from `nextCursor`), under the same rules, token gate and refusals. The route now answers `404`. `@aouda/client`'s `materializedQueries.query` is removed with it.

Query parameter **wins** over the header when both are sent:

```http
POST /api/databases/appdb/query?at_least=01aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa HTTP/1.1
X-Aouda-Token: 01bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
```

The gate uses the `at_least` value.

---

## Error Response Format

All errors return a JSON body with this structure:

```json
{
  "error": "Human-readable error message",
  "code": "ERROR_CODE",
  "details": "Optional additional information",
  "requestId": "echoed-request-id"
}
```

A refusal of a [query spec](http-api/databases-and-queries.md#post-apidatabasesdbquery), of a write's `where` or `orderBy`, and of a materialized-query create adds two members. A named execute's or a batch's refusal carries `path` too (into its own body: `/args/<name>`, `/queries/1/args/<name>`), as does a refused `schema/apply` of a named query (`/schema/namedQueries/<name>/…`); a refusal of no member has neither.

| Member | Meaning |
|---|---|
| `path` | A JSON pointer ([RFC 6901](https://www.rfc-editor.org/rfc/rfc6901)) into the **request body**, at the member at fault: the most specific one (`/select/1/as`, `/joins/0/on/0/left`, `/where/args/1`). For a member that is missing, where it would be (`/database`). For a stage refused as a whole while the query runs (`STATEMENT_TOO_LARGE`, `MEMORY_BUDGET_EXCEEDED`, `QUERY_AGGREGATE_OVERFLOW`, `QUERY_SPILL_LIMIT_EXCEEDED`), the stage (`/group`, `/group/aggregates/0`, `/joins/0`). A named-query batch slot's path is rooted at the batch body (`/queries/1/args/cid`); a write batch's at the operation (`/operations/2/where`); a materialized-query create's at the create body (`/spec/joins`). Absent when the refusal belongs to no member of the body: the retired `…/query/count` route, an unknown named query |
| `errors` | When the validator found **more than one** refusal: every one as `{ "code", "error", "path" }`, in document order. The first is also the envelope's own `code`, `error` and `path`. Absent when there is one refusal |

A refusal is raised by one **layer**, and the layers run in this order; the first that refuses answers, and `errors` lists that layer's refusals only: the strict reader (malformed JSON, a member written twice, a [retired member or form](http-api/databases-and-queries.md#retired-members), an unknown member, a missing `database`), the route (the body's `database` against the path's), the validator (the shape of the query: names, types, stages, limits), the binding (the catalog and the caller: `TABLE_NOT_FOUND`, `COLUMN_NOT_FOUND`, `PARTITION_FILTER_REQUIRED`, the cursor) and the run (`QUERY_AGGREGATE_OVERFLOW`, the memory refusals). Nothing is read until the binding has passed.

A refusal of a column that does not exist, from `POST …/query`:

<!-- golden: refuse-column-not-found -->
```json
{
  "error": "Column 'nope' not found in 'orders'.",
  "code": "COLUMN_NOT_FOUND",
  "path": "/select/0/expr/col"
}
```

`details` keeps its meaning (free text, for example `pathDatabase=… bodyDatabase=…` on a `database` that is not the route's). `requestId` is on every refusal, as before.

### Request bodies are read strictly

Every JSON request body on every route — both listeners — is read strictly, at any depth, and a body the server cannot read is
refused before anything is read or written:

- **A member the route does not take is `400 REQUEST_MEMBER_UNKNOWN`** — `"hvaing"` for `"having"`, `"limt"` for `"limit"`, a member
  in a nested object or a list item. The `error` names the member and its place; `path` points at it. On a query spec, a write's `where` and `orderBy`, and a materialized-query create, member names are **exact**: they are camelCase, and `"Limit"` is another, unknown, member.

  <!-- golden: refuse-member-unknown -->
  ```json
  {
    "error": "Unknown member 'hvaing'.",
    "code": "REQUEST_MEMBER_UNKNOWN",
    "path": "/hvaing"
  }
  ```

- **A member given twice in one object is `400 REQUEST_MEMBER_DUPLICATE`**, with `path` at the second. On a query spec the names are compared exactly; on the other routes also in another case (`"name"` and `"NAME"` are one member), inside a `set` or `args` map, and inside a cell's object value. `error` names it: *Member 'limit' appears twice.*

  <!-- golden: refuse-member-duplicate -->
  ```json
  {
    "error": "Member 'limit' appears twice.",
    "code": "REQUEST_MEMBER_DUPLICATE",
    "path": "/limit"
  }
  ```

- **A literal is a JSON scalar.** An object or an array is never a value: a query's `literal` holds a string, a number, a boolean or `null` (`400 INVALID_REQUEST`, *there is no array literal*), and a list for `in` / `nin` is written as arguments, or as one `param` bound to an array.
- **The routes that read their body by hand keep the case**: `POST …/rows`, a JSON `:append`, the branch routes (create, diff, merge, insert) and
  `schema/seed` take their member names exactly as written — `"Columns"` is `REQUEST_MEMBER_UNKNOWN` there, and so is `"TABLE"` beside
  `"table"`.
- **Any other body that cannot be read is `400 INVALID_REQUEST`** with the path: not JSON, a value of the wrong type, an empty body,
  a query or route value that does not parse. No refusal shows a .NET type name, and the framework's validation body
  (`type`, `title`, `errors`, `traceId`) is never sent.
- **A body sent with a content type the route does not read is `415 REQUEST_CONTENT_TYPE_UNSUPPORTED`** —
  `text/plain`, or no `Content-Type` at all, where the route reads JSON. `error` names the type that was sent; `remedy` says to send
  `Content-Type: application/json`. It is in the route's envelope, like the codes above; up to 0.17 it was the framework's
  ProblemDetails (`type`, `title`, `status`, `traceId`), with no `code`.

A name that looks like a key, a hash or a session token is never echoed (the `error` gives the path of its object only), and a name
is cut to 64 characters. Both codes are never satisfied by a retry: fix the body. The refusal is in the route's own envelope:
`ProtocolError` (above) on the data and admin routes, the auth envelope (`error` = the code, `message`, `suggestion`) under
`/api/auth/` and `/api/databases/{db}/auth/`, and `{ "code", "message" }` under `…/stream/longpoll/`. A table named `auth` is not an
auth route.

Three readers keep their own code for an unknown member, because the CLI and the start read the same documents: a **schema
document** and its `schema/apply` envelope (`SCHEMA_UNKNOWN_MEMBER`), and a **posted declaration** (`POST /api/admin/reload`,
`INVALID_REQUEST` with the JSON pointer). A member given twice in a schema document is `REQUEST_MEMBER_DUPLICATE`
(`"options": {"dryRun": true, "dryRun": false}` applied for real before). A body sent to a route that reads none (`:abort`,
`promote`, `unquarantine`, …) is ignored, as before. Realtime client messages follow the same rule (see
[Client → Server Messages](http-api/websocket.md#client--server-messages)).

**What an old client gets.** Up to 0.17 a member a body did not take was dropped and a repeated member kept its last copy: a misspelt
member read **every row**, and `"limt": 1` on `DELETE …/rows` deleted every match. A client that sends a stray member — a misspelling, a
field of another version, a response's field echoed back — now gets `400 REQUEST_MEMBER_UNKNOWN` instead, and nothing is applied.
`@aouda/client` and `Aouda.Client` send no member the server does not read; `@aouda/client`'s `MaterializedQueryDefinition` lost
`storage` and `updateMode`, which the server never read. A client that sends the **query shape of protocol 3** gets
`400 QUERY_FORM_RETIRED` naming the member and its replacement — see [Retired members](http-api/databases-and-queries.md#retired-members).

## Endpoints

**This reference is in parts.** Each part is a page; every anchor of the earlier single page is on one of them.

- [access](http-api/access.md): Principals, credentials, sessions and policy: the routes of an auth database
- [error codes](http-api/error-codes.md): Every error code, its status and what it means
- [databases and the query](http-api/databases-and-queries.md): The database catalog, the query spec, its answer and the column-batch frames
- [named queries and mutations](http-api/named-queries.md): Server-side queries and mutations a caller runs by name
- [schema, branches and seed](http-api/schema-and-branches.md): Schema apply and export, branches, and the schema seed
- [formulas and scenarios](http-api/formulas.md): Explaining a formula cell, what-if evaluation, scenarios
- [materialized queries](http-api/materialized-queries.md): Creating, refreshing and reading the status of a materialized query
- [tables](http-api/tables.md): Tables, columns, policy, statistics and exports
- [writes, graph and vector](http-api/data-mutation.md): Insert, update, upsert, delete, batch, and the graph and vector routes
- [health and metrics](http-api/health-and-metrics.md): Health, readiness, server memory and the metrics routes
- [backup, replication, cluster, config and node](http-api/backup-and-cluster.md): Backup and restore, replication, cluster, runtime config, capabilities, node info and logs
- [the realtime (WebSocket) protocol](http-api/websocket.md): Subscriptions, snapshots, change events, write streams
- [the bulk load API](http-api/bulk-load.md): `:begin`, `:append`, `:commit` and the rest of a bulk load


## Data Types

| Type | Description |
|------|-------------|
| `Bool` | Boolean (true/false). Named `Boolean` in an answer's `types` |
| `Byte` | 8-bit unsigned integer |
| `Int16` | 16-bit signed integer |
| `Int32` | 32-bit signed integer |
| `Int64` | 64-bit signed integer |
| `UInt16` | 16-bit unsigned integer |
| `UInt32` | 32-bit unsigned integer |
| `UInt64` | 64-bit unsigned integer |
| `Float32` | 32-bit floating point |
| `Double` | 64-bit floating point |
| `Decimal` with `precision` / `scale` | `Decimal(p,s)`, **1 ≤ p ≤ 38, 0 ≤ s ≤ min(p, 18)** (**ColumnarCore S13, 0.2.0**; precision above 18 **Query-3**, ADR 0077 `D-2`). Declared with `"precision"` and `"scale"` beside `"type": "Decimal"` in create-table / add-column bodies and schema documents; reported with the same two fields in column details. Where a type is a name alone (a computed output's `type`, `cast`'s target, an insert's `shape`) it is spelled `"Decimal(18,6)"`. **Storage follows the precision:** `p ≤ 18` is a 64-bit integer scaled by 10^s (8 bytes a value); `19 ≤ p ≤ 38` is a 128-bit scaled integer (16 bytes a value in the write buffer, the WAL, snapshots and hot segments; a cold page narrows to 64 bits when its values fit). A value is written as a JSON number with at most `s` places and at most `p − s` integer digits; more of either is `400`. In an answer a decimal is a **string** at its scale (below). A decimal `sum` is an exact `Decimal(38,s)` and every decimal arithmetic result is `Decimal(38,s′)`; `avg` returns a `Double`. **A decimal is never a partition key, and a `Decimal(p,s)` with `p > 18` is never a primary-key, unique, cluster or partition column**: it is refused `400 INVALID_REQUEST` with *"Column 'x': a Decimal(p,s) column with p > 18 cannot be a primary-key, unique, cluster or partition column; use Decimal(18,s) or a String."* A column cannot be changed to or from a decimal, to another precision or scale, or from `Decimal(18,s)` to `Decimal(38,s)`: add a new column and copy. A precision above 38 is *"Decimal precision above 38 is not supported (got N)."*, a precision below 1 *"Decimal precision must be between 1 and 38 (got N)."*, and a scale outside the range *"Decimal scale must be between 0 and 18 and at most the precision P (got S)."*, each `400 INVALID_REQUEST`. See the [schema guide](../guides/schema.md#decimalps-a-decimal-stored-as-a-scaled-integer-columnarcore-s13-020) |
| ~~`Decimal`~~ (undeclared) | (**LoadSpeed S13, 0.4.0; breaking**) Retired: the 128-bit `System.Decimal` of any scale. `"type": "Decimal"` without `precision` and `scale` is refused `400`, plain `"Decimal"` as a type name is refused, and a data directory holding a column of it (type 13) is refused at open, naming the column — export it with the build that wrote it |
| `String` | UTF-8 string |
| `Timestamp` | UTC instant; text with no offset is UTC (see note below). On a JSON read: ISO-8601 text in UTC with `Z` |
| `Date` | A calendar day (days since the Unix epoch). The day written is the day stored: an offset or a `Z` on the text is not applied (**BL-1225, 0.9.0**). On a JSON read: `yyyy-MM-dd` text |
| `Guid` | UUID/GUID |
| `Double[]` (**BL-035, 0.9.0**) | An [array column](../guides/array-columns.md): one whole array of finite 64-bit floats per row. JSON: an array of numbers; C# `double[]`, TypeScript `Float64Array` |
| `Float32[]` (**BL-035, 0.9.0**) | One array of finite 32-bit floats per row. JSON: an array of numbers (written as the value widened to `double`); `float[]`, `Float32Array` |
| `Int32[]` (**BL-035, 0.9.0**) | One array of 32-bit integers per row. JSON: an array of integers; `int[]`, `Int32Array` |
| `Int64[]` (**BL-035, 0.9.0**) | One array of 64-bit integers per row. JSON: an array of integers; `long[]`, `BigInt64Array` |
| `Byte[]` (**BL-035, 0.9.0**) | One byte string per row. JSON: **one base64 string**, not an array of numbers; `byte[]`, `Uint8Array` |
| `String[]` (**BL-035, 0.9.0**) | One array of strings per row (an element is never null, and must be valid Unicode). JSON: an array of strings; `string[]`, `string[]` |
| `Expression` with `drives` (**ADR 0072, 0.14.0**) | A [formula](../guides/formulas.md) per row, driving another column of the same table; stored as the formula's text. JSON: the formula's object (`null` for an input row); in a column-batch frame, its canonical text. The SDKs write a `Formula` and read either form (`Formula.FromValue` / `Formula.fromValue`). See [create table](http-api/tables.md#post-apidatabasesdbtables) |
| ~~`Json`~~, ~~`ZonedTimestamp`~~ (ADR 0077 `D-8`, `D-9`) | **Reserved, not built.** Declaring either, on any path (create table, add column, a schema document, the declaration file, the embedded engine, a computed output, a `cast`), is refused with its own message and a column of it is never created. `Json`: *"Type 'Json' is reserved and not yet built (ADR 0077 D-8): store JSON text in a String column; a list of numbers or strings is an array type — Double[], Float32[], Int32[], Int64[], Byte[] or String[]."* `ZonedTimestamp`: *"Type 'ZonedTimestamp' is reserved and not yet built (ADR 0077 D-9): store the instant in a Timestamp column and the IANA zone in a String column."* The two names are matched without case and with surrounding white space trimmed (`"json"` is told it is reserved, not unknown). On the HTTP create and add-column routes the refusal is `400 INVALID_REQUEST` and the message begins *"Column 'c': …"*; in a query spec a `cast` to either is `400 QUERY_EXPR_TYPE` at the type's path. A data directory that holds a column of either (a newer build wrote it) is refused at open, naming the type |

**A type is named, and only named** (ADR 0077 `D-11`). A column's `type` is the type's **name** — `"Int32"`, `"Double[]"`, `"Decimal"` with `precision` and `scale` — matched without regard to case (the array names exactly: `"Double[]"`). A type given as a number (`"7"`, which used to create a `Timestamp` column) or as a list (`"Int32, Double"`, which used to create a `Byte` one) is refused as an unknown type on every path that took one: create table and add column (`400 INVALID_REQUEST`, *"Invalid data type '7'. Valid types: …"*), a column-type change, a materialized query's computed output and a column-rewrite job's `fromType` / `toType`. A name the server has no type for is refused the same way.

**Values in a JSON answer** (ADR 0076 appendix §2.5, `A-22`, `A-23`; ADR 0077 `D-5`). Every JSON body that carries values of a column — a `/query` answer, a named execute and each batch slot, a materialized query's read body, every `returning` body, the formula `explain` route, a subscription's `snapshot` and `change` rows (both wire modes) — writes a type in one form:

| Type | JSON value in an answer |
|---|---|
| `Byte`, `Int16`, `Int32`, `UInt16`, `UInt32` | A JSON integer |
| `Int64`, `UInt64` | A JSON integer, written in full. A plain `JSON.parse` rounds one past ±(2⁵³ − 1): a stream message names such a column in `column_types` (below), and a reader that can reads the integer from its text. Column-batch frames carry the 64 bits exactly |
| `Float32`, `Double` | A JSON number when finite; **`"NaN"`, `"Infinity"` or `"-Infinity"`** (JSON strings) when not. MessagePack carries the same strings; column-batch frames carry IEEE values. An array element is never non-finite |
| `Decimal(p,s)` | A **string** with exactly `s` places and no exponent: `"187.5000"`, `"-0.000100"`. Exact at both widths in every JSON reader. A request writes a number; a query's literal or parameter also takes a string of the same grammar |
| `Timestamp` | ISO-8601 text **in UTC with `Z`**, with as many fraction digits as the value needs, at most seven (exact to the 100-ns tick): `"2026-11-30T15:30:00Z"`, `"2026-11-30T15:30:00.1234567Z"` |
| `Date` | `yyyy-MM-dd` |
| `Bool`, `String`, `Guid` | `true` / `false`; a string; the canonical string |
| array types, `Expression` | As in the table above |

Before this train a `Timestamp` was a JSON number of .NET ticks, a `Date` a number of days since the Unix epoch and a decimal a JSON number, and a non-finite float was `500 INTERNAL_ERROR`. A client built for those forms reads the new ones as text: use the SDKs that match your server (the [compatibility matrix](../clients/compatibility.md)). A column the schema declares `String` is text, whatever it holds. The type of every output is in the answer: a columnar answer's `types` (`Decimal(p,s)` in full), the `X-Aouda-Column-Types` header, the materialized-query body's `columnTypes` and a stream message's `column_types`.

(**BL-035, 0.9.0**) The six array names are matched exactly (`"double[]"`, `"Double []"`, `"Double[][]"`, `"DoubleArray"` and the
type's number are refused). An array value holds at most **65,536 elements** and **1,048,576 bytes of elements** (so a `Byte[]` is at
most 64 KiB, `Float32[]` / `Int32[]` 256 KiB, `Double[]` / `Int64[]` 512 KiB), a nullable column keeps `null` and `[]` apart, and an
element is never null, NaN or infinite. An array column can only be selected: see `ARRAY_COLUMN_UNSUPPORTED`. A non-nullable array
column is allowed at create; one added with `POST …/columns` is always added nullable. A type change into or out of an array type
is refused by `PATCH …/columns/{name}` (`400 INVALID_REQUEST`, *"Changing a column to or from an array type is not supported; add a new
column and copy the values."*); a `schema apply` that asks for it answers `200` with that sentence as a warning, and the column keeps its type. Details: [Array columns](../guides/array-columns.md).

### Timestamp semantics

`Timestamp` values are **UTC instants** stored as **Int64** (.NET UTC ticks). Insert payloads may use ISO-8601 strings or numeric forms accepted by the server; **text with no offset is read as UTC, never in the time zone of the server or the client, and a time of day with no date (`"10:30"`) is refused (BL-1225, 0.9.0)**; **the original timezone offset is not stored** and is **not** round-tripped on read (unlike SQL Server `datetimeoffset`). Clients should expect results in **UTC**.

**On a JSON read a `Timestamp` is ISO-8601 text in UTC with `Z`, and a `Date` is `yyyy-MM-dd` text** (`A-22`). The text carries as many fraction digits as the value needs, at most seven, so it is exact to the 100-ns tick: `"2026-11-09T15:30:32.625Z"`, `"2026-11-09"`. That holds in a `/query` columnar `data` array, a subscription `snapshot` page or `change` row, a materialized query's body, a `returning` body and a named query's rows alike, and a request takes the same text. Before 0.19.0 a `Timestamp` was a number: .NET ticks, 100 ns units since `0001-01-01T00:00:00Z` (`639298350326250000` is `2026-11-09T15:30:32.625Z`), and a `Date` a number of days since the Unix epoch; a client that read the number must read the text. A **column-batch frame** keeps its own kinds: a `Timestamp` is kind 5, 100-ns ticks since the **Unix** epoch, and a `Date` an `Int64` count of days ([the frame table](http-api/databases-and-queries.md#column-batch-frame-response)). A column the schema declares `String` is text, whatever it holds, so two feeds can differ in shape because their tables differ in column type, not because the server formats them differently. The type is named, so no client has to guess: a columnar response's `types`, the `X-Aouda-Column-Types` header, and a subscription `snapshot`'s `column_types` (`{"DateTime":"Timestamp"}`) all say `Timestamp`, and `"Date"` for a day. The SDKs read the text: `Aouda.Client` hands a UTC `DateTime` (a `Timestamp`) and a `DateOnly` (a `Date`); `@aouda/client` keeps the text by default and gives a JavaScript `Date` or a `Temporal` value when its `dates` option asks ([TypeScript client](../clients/typescript.md)). For full detail and CLR mapping notes, see [Timestamp Type](./timestamp.md) (corrected: it said Unix milliseconds — **BL-808, 0.3.0**). An **upsert** — `"op": "upsert"` on a named mutation, or an upsert on the write stream — accepts exactly the `Timestamp` and `Date` values an insert does, and refuses the ones an insert refuses (a boolean, a fractional number); a table's `culture` applies to a `Date` string on upsert as it does on insert (**BL-643, 0.1.38**).

---

## Known Limitations

The following features are not yet supported:

1. **NULLS FIRST/LAST**: Custom null ordering is not supported. A null sorts as the largest value — last ascending, first descending — for every type and on every path, and ties break by the primary key ascending in both directions (ADR 0076 `D-10`; goldens `order-by-nulls-ascending`, `order-by-nulls-descending`). Up to Query-3 a numeric, `Date`, `Timestamp` or `Bool` null sorted as its type's default on some paths (**BL-755, 0.3.0**; **ColumnarRead, 0.3.0**).

An `orderBy` key is any sortable expression in the order scope — a column, an output name, a computed expression ([Order, distinct and pages](http-api/databases-and-queries.md#order-distinct-and-pages)); a stored [`derived`](../guides/insert-transforms.md#derived-columns) column is no longer the only way to sort by a computed value. A `where` nests `and` / `or` / `not` calls to any depth within the expression size limit (`QUERY_EXPR_TOO_LARGE`); the retired `WhereClause` and its `groups` are refused `QUERY_FORM_RETIRED` ([Retired members](http-api/databases-and-queries.md#retired-members)).

Remaining limitations are tracked in the backlog for future enhancement.

---

## Future Extensions

The following are candidates for future versions:

- Protobuf binary protocol support (MessagePack is already implemented — see [WebSocket Streaming Protocol](http-api/websocket.md#websocket-streaming-protocol) below)
- Ad-hoc (client-composed) multi-query HTTP batch — independent **named** queries already batch via [Named queries](http-api/named-queries.md#named-queries) (`POST …/named-queries/batch`, cap 32, one snapshot)
- GraphQL endpoint

---

## Version History

The numbers in this table are **this document's revisions**, not the protocol version: the protocol version is the
`X-Aouda-Protocol-Version` header's number ([Protocol Version](#protocol-version)), `3` since the row marked **BL-1830**. A row that says
the header "stays `2`" was a wire change the old header did not move for — which is what BL-1830 ended.

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2026-01-11 | Initial release |
| 1.1 | 2026-02-05 | Enhanced TableSummary (rowCount, createdAt, lastModifiedAt, sizeBytes), schema introspection endpoint, relationships endpoint, TypeScript generation endpoint, reference metadata in columns |
| 1.2 | 2026-02-06 | Data mutation endpoints: insert (POST), update (PATCH), delete (DELETE) for /api/tables/{name}/rows |
| 1.3 | 2026-03-19 | Comprehensive authentication section: credential types, auth enforcement flow, a second header, server and app auth endpoint reference |
| 2.0 | 2026-05-22 | WebSocket streaming protocol documented; Bulk Load API documented; `crossPartitionAccess`, `joins`, WhereClause `groups`; write concern on mutation messages; Known Limitations updated; Future Extensions corrected |
| 2.1 | 2026-06-23 | P27: `setExpr` expression SET, `TRUNCATE`, DELETE `limit`/`orderBy`, `RETURNING`, batch mutations (`/rows/batch`), expression SELECT (`selectExpr`). P28: `TruncateToMinute` partition function. P31: `postLoadMqBehavior` on bulk-load `:begin`; `mqRebuildStatus` in `:status` response; `POST .../materialized-queries/{name}:refresh`. P33: password reset endpoints, MFA enroll/challenge/verify/factors/delete, admin password override, invite resend, `requiresPasswordChange`/`mfaRequired`/`mfaFactors`/`aal` in signin response. |
| 2.2 | 2026-07-31 | BL-130: `identityInsert` on `POST …/tables/{name}/rows`. BL-131: `options.identityInsert` on bulk-load `:begin` (commit-only counter floor). |
| 2.2 | 2026-06-26 | **P17 (breaking):** `GET /api/databases` default response now excludes internal infrastructure databases (`_serverauth`, `_settings`). Use `?include=internal` to retrieve the full catalog. All database responses now include `isInternal` (bool), `isAuthDatabase` (bool), and `authDatabaseKind` (`"none"` \| `"server"` \| `"application"`) metadata fields. Application auth databases (`isInternal: false`) remain in the default list. |
| 2.3 | 2026-08-19 | **P37 / server 0.1.7:** named-query execute + read-only batch (cap 32, one snapshot, positional errors); named-mutation execute; a key*` + data-plane listener (404 not 403); WebSocket path `/api/databases/{db}/ws`; `subscribe.hash` / `args` / `conflate`; `snapshot_complete`; server `gap` (`last_seq`, `discarded`); `change.values_skipped`; `re_auth`; access-surface `?access=true`. Additive on the wire. |
| 2.4 | 2026-08-21 | **P38:** consistency token (`X-Aouda-Token` / `?at_least=` / envelope `token` / `GET …/token`); named-query alias `freshness`; `TOKEN_*` / `FRESHNESS_*` errors; stream `token` alongside `version`; bulk-load commit `walPosition` → `token`. **Breaking:** `MaxLagSeconds` is measured staleness, not lag-bytes ÷ 1 MB/s. Default read preference remains `Primary`. |
| 2.5 | 2026-08-22 | **BL-188:** named-query identity is the unique schema name. **Breaking:** `{name}` routes and batch/subscribe/warning `"name"`; alias surface (`?alias=`, `X-Aouda-Named-Query-Alias`, body `alias`) and `NAMED_QUERY_ALIAS_MISMATCH` retired; omitting a name deletes the definition; codegen is types-only (optional Args/Row). Historical 2.3 / 2.4 shipped content-hash identity. |
| 2.6 | 2026-08-29 | **Catalog GET/list auth linkage:** `auth.enabled` / `auth.database` on every database response (never a key*` on GET). GET `{name}` documented as metadata-only; 404 while `Dropping`. Health probe split (`/health` liveness vs `/ready` / GET `state=Active`). Create-role `permissions` optional; 400 `INVALID_REQUEST` with `suggestion`. |
| 2.7 | 2026-09-07 | **BL-406 (documentation only, no wire change):** bulk-load `:begin` options table gains `applyTransforms` / `preTransformed`, with the rule that a table carrying any write-time compute requires exactly one of them, and guidance on which to pick. Adds the bulk-load deadline, append-size and admission-lane settings (`Aouda:BulkLoad:StreamingRequestTimeoutMs`, `SessionIdleTimeoutMinutes`, `MaxConcurrentStreamingRequests`, `StreamingRequestQueueLimit`, `Aouda:MaxConnections: 0`) — **not yet released**: BL-404 / BL-405 are on `Unreleased` and ship in the **next** server train, after 0.1.20. |
| 2.8 | 2026-09-30 (0.2.0) | **ColumnarCore S06 / S13, BL-716 (additive on the wire):** `POST …/tables/{name}/rows` also accepts one column-batch frame (`Content-Type: application/vnd.aouda.column-batch`; database and table from the URL, `identityInsert` / `writeConcern` as query parameters), advertised by `Accept-Post: application/json, application/vnd.aouda.column-batch` on the endpoint's responses and by `features.insertColumnBatch` in `GET /admin/capabilities`; an older server answers a frame with `415`. Column-batch frames gain the `ScaledDecimal` kind (`8`). `Decimal` columns may declare `precision` / `scale` (`Decimal(p,s)`, `1 ≤ p ≤ 18`, `0 ≤ s ≤ p`) on create-table, add-column and column details. Insert errors: a body that is not valid JSON is `400 INVALID_REQUEST` (was MVC's validation problem), an empty body is `400 MISSING_DATABASE`; a string cell that is not valid UTF-8, or a non-finite `Double` in a frame, is a `400`. |
| 2.9 | 0.3.0 (ColumnarRead) | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](http-api/access.md#auth-error-envelope). |
| 2.10 | 0.3.0 (WorkloadCore) | **WorkloadCore S09:** materialized-query maintenance is off the commit — an insert's `200` and an `"auto"` load's `:commit` no longer wait for their queries to be written. Bulk-load `:commit` gains `mqWaitMs` (a bounded wait for the load's queries, default 30000) and answers `mqStatus`, `mqFrontierToken` and `mqWaitedMs`; `mqRebuildStatus` is never `"completed"` from the commit itself; a single-node load's `token` is the WAL head at its commit. **WorkloadCore S10:** every load but a `"skip"` one is a pending job brought in by the table's pass (`"auto"` starts it at the commit); the ingest-fed path is gone; a query owing a load reports `isStale: true`, `pendingDeferredJobs` ≥ 1 and `current: false` with a new `staleReason` wording, and is not selected by `staleOnly`; a rebuild refused memory waits for room instead of being retried on timers. No field added or removed. **WorkloadCore S17:** `GET /api/server/memory` loses `resourceMode`, `headroomRatio`, `resourceModeTransitions` and the `headroom` block (the resource mode is deleted); a memory refusal's `Retry-After` is the queue's estimate, or 10 s, never a constant 1 s. **Release blockers:** every endpoint answers a capacity refusal `503` + `Retry-After` (`MEMORY_BUDGET_EXCEEDED` / `WAL_CAPACITY_EXCEEDED`) and a write conflict `409 WRITE_CONFLICT` — some answered `400`, `409` or `500` before (BL-921, BL-881); the result ceiling is `400 RESULT_TOO_LARGE` with no `Retry-After` (it was `503`); a token refresh refused for capacity is `503` and keeps its token, and of two concurrent refreshes with one token exactly one succeeds (BL-841); a materialized-query create whose first build is refused for capacity answers `204` with the query behind (BL-884); bulk-load `:append` is refused `503` before it decodes when memory is short (BL-831). No field added or removed. |
| 2.11 | 0.4.0 (LoadSpeed) | **LoadSpeed M.2:** bulk-load `:commit`'s `mqWaitMs` defaults to `0` (it was `30000`) — a commit with queries answers `mqStatus: "behind"` at once unless the request asks to wait. No field added or removed. **LoadSpeed K31 (breaking):** `postLoadMqBehavior: "deferred"` is refused `400 BULK_LOAD_INVALID_OPTIONS` (use `"auto"`); `mqStatus` and `mqRebuildStatus` lose `"deferred"`. **LoadSpeed K5 (BL-980, BL-944; breaking):** `GET /api/tables` drops `rowCountIsExact` (`rowCount` is always exact) and always carries `createdAt` / `lastModifiedAt`; an aggregate materialized query whose `groupByColumns` are plain strings is `400`; an application database accepts only its URL issuer on access tokens; a point-in-time restore of a backup without a WAL-root incarnation fails at staging. Refusals: a refusal no other code names is `503 SERVICE_UNAVAILABLE` + `Retry-After`, `SERVER_STARTING` carries `Retry-After: 5`, a refused notification-provider `DELETE` is `503`, and a wrapped refusal on `POST …/materialized-queries/{name}/query` is `503` (or `400 RESULT_TOO_LARGE`), not `400 INVALID_REQUEST`. **LoadSpeed S13 (breaking):** `Decimal(p,s)` is the only decimal type — `"type": "Decimal"` without `precision` / `scale` is `400`, as is a precision above 18; a computed output's `type` and `cast`'s target spell it `"Decimal(p,s)"`; the column-batch frame's 128-bit `Decimal` kind (6) is deleted and refused `400`, and query results send a decimal column as `ScaledDecimal` at its declared scale; a decimal `sum` past 18 digits is refused in a query as in a materialized query. |
| 2.12 | 0.5.0 (Horizon) | **Horizon (additive on the wire):** materialized-query create takes `window` (`{ keep, column? }`) and the status reports `window` and `horizon`; `stats.windowCompletionRows` on `/query` and the MQ query endpoint; table create and `PUT …/policy` take `policy.retention` (`{ keep }`; a retention-only `PUT` needs no `storageTemperature`; it cannot be removed — an omitted or `null` `retention` leaves it as it is), and the policy detail and table detail report `retention` and `horizon`; insert, named-mutation insert / upsert and bulk-load `:commit` responses carry `expiredRows` (omitted when 0); a `DELETE …/rows` whose whole `where` is the first cluster column `lt` / `lte` a time runs as an early expiry (with retention) or a range delete (without); `snapshot_complete` gains `horizon` / `horizon_column` / `horizon_column_type`, and two server messages are added, `horizon` and `range_delete` (each with `column_type` on a `Date` column). A windowed result's subscription snapshot is its stored part. |
| 2.13 | 0.6.0 (Lead) | **Lead S09 (breaking on the wire):** the column-batch frame is `ACB2` (`application/vnd.aouda.column-batch-v2`, `:begin`'s `"column-batch-v2"`): every frame carries a kind and a sequence number, and every body ends with one end frame. A frame query response's row count, `stats`, `totalMatches` and `warnings` move from the `X-Aouda-Row-Count` / `-Stats` / `-Total-Matches` / `-Warnings` headers into the end frame, and an error after the response started is an error end frame rather than a cut connection. `ACB1` bodies and the old media type are refused `415 FRAME_VERSION_UNSUPPORTED`; a query asking only for the old type gets JSON. |
| 2.14 | 0.6.0 (Lead) | **Lead S12 (breaking on the wire): the REST API as column arrays.** Every JSON write body sends its rows as [column arrays](http-api/data-mutation.md#column-arrays-the-write-body) — `columns`, `data` (one array per column), optional `absent` (per column, the rows whose cell is not given, which is not null) — on `POST …/tables/{name}/rows`, a branch insert, WebSocket `stream_rows`, a named mutation's `batchParam` argument and the schema seed / `aouda.seed.json`; a body with `rows` (row objects) is refused `400 ROW_OBJECTS_UNSUPPORTED` (new code). Bulk-load `:append` takes frames or one JSON column-array body; NDJSON is refused `415 ROW_OBJECTS_UNSUPPORTED`, `:begin`'s `acceptedAppendFormats` is `["column-batch-v2", "column-arrays"]`, and an unroutable multi-table row is named "Row {n} of this :append" with `details: row={n}`. Reads: the `format` query parameter is removed from `/query` and the named-query execute and batch routes (any `format=` is `400 INVALID_FORMAT`; results are always `{columns, types, data, rowCount, …}`); the materialized-query `POST …/{name}/query` answers `{columns, data, rowCount, stats, token}`; `generatedValues` is `{columns, data}` with one cell per request row; a WebSocket `snapshot` page is `{type, id, columns, data, version, token?}` (`snapshot_complete` and `change` unchanged); vector `:nearest` answers `{rowKeys, distances, executionMs, token}` and graph `:khop` `{nodeIds, hops, executionMs}`; the policy inspector's table and materialized-query `sample` is `{columns, data}`. **Pass-10 (documentation only):** the [graph and vector endpoints](http-api/data-mutation.md#graph-and-vector-endpoints) are documented. |
| 2.15 | 0.9.0 (ArrayColumns, BL-035) | **ArrayColumns (BL-035, 0.9.0; additive on the wire):** six [array column](../guides/array-columns.md) types in schema and on every surface — `Double[]`, `Float32[]`, `Int32[]`, `Int64[]`, `Byte[]`, `String[]` (JSON: an array, a base64 string for `Byte[]`; `types` and `X-Aouda-Column-Types` name them); one new error code, `ARRAY_COLUMN_UNSUPPORTED` (400), for an array column used where it cannot be; a new frame column kind, **9 `Array`** (an older client reading it fails with its *"unknown kind 9"* error; a query response with an array column is a frame when the client accepts frames; an older TypeScript client reading arrays from JSON — subscriptions, the materialized query endpoint, `returning` — does not fail, and gives plain arrays, a `Byte[]` as base64 text and `Int64[]` elements past 2^53 rounded); `column_types` on subscription `snapshot` and `change` messages and `columnTypes` on the materialized query endpoint's body; the generator route is `GET /api/databases/{db}/schema/typescript`. A server binary from before this train that opens a data directory holding an array column refuses it by the type's number (*"has type 514, which this build does not define"*). `X-Aouda-Protocol-Version` stays `2`. |
| 2.16 | 0.9.0 (Grants) | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](http-api/access.md#auth-error-envelope). |
| 2.17 | 0.9.0 (Hardening, BL-418) | **Embargo (additive on the wire):** role permissions take `resourceType` `embargo` (`resourceName` one table with a row time, `actions` whole seconds 1–2678400). A holder's reads see only rows whose row time is at least that old at the server's clock; its table subscriptions deliver each change when it comes of age; writes, materialized queries, graph traversal and vector search on the table are refused `403 AUTH_EMBARGO_UNSUPPORTED` (new code). A branch query of a base table applies the cutoff; a branch query of a materialized result over an embargoed source is refused the same way (**BL-1161, BL-1298, 0.9.0**). An embargoed subscription can end with the new WebSocket error `SUBSCRIPTION_EMBARGO_RESET`. `GET …/users/{id}/`whoami`` gains `embargoes`. New setting `Aouda:Streaming:EmbargoHoldMaxEvents`. `X-Aouda-Protocol-Version` stays `2`. |
| 2.18 | 0.9.0 (Hardening, BL-1018) | **Token allowance (breaking on the wire):** an application access token's `iss` is its auth database's URL on every linked database, and `aud` is an array — the [allowance](http-api/access.md#the-token-allowance), the databases the token may open (it was the auth database's name). Sign-in and password reset give the databases on which the user holds a role (none: `403`); their new optional `databases` field, and native `authorize`'s, narrows it (`400 INVALID_REQUEST` for anything but a non-empty subset). A token, refresh or native code used outside its allowance is `401 AUTH_DATABASE_NOT_IN_ALLOWANCE` (new code). The OIDC discovery document at a linked database names the auth database's issuer. Server-auth tokens are unchanged. `X-Aouda-Protocol-Version` stays `2`. |
| 2.19 | 0.14.0 (ADR 0072) | **Formulas (additive on the wire):** the column type `Expression` with `drives` (create table, add column, the column listing, `…/schema`, schema documents); a formula is the column's value, a JSON object in JSON rows (the canonical text in column-batch frames); the `cellRef` expression node (valid only in a formula, with its shorthands) and thirteen new functions; [`POST …/tables/{table}/explain`](http-api/formulas.md#explain-a-formula-cell); a token read of a table with an `Expression` column judged by the formula maintainer's progress; new codes `FORMULA_COLUMN_INVALID`, `FORMULA_INVALID`, `FORMULA_REFERENCE_INVALID`, `FORMULA_REFERENCE_NOT_PRIMARY_KEY`, `FORMULA_CYCLE`, `FORMULA_DEPTH_EXCEEDED`, `FORMULA_LIMIT_EXCEEDED` (400), `FORMULA_REFERENCE_NOT_READABLE` (403), `FORMULA_VALUE_WRITE_REFUSED`, `FORMULA_TABLE_REFERENCED` (409), `FORMULA_TOKEN_REQUIRES_PRIMARY` (421), `FORMULA_NOT_MAINTAINED` (503), `EXPR_CELLREF_NOT_ALLOWED`, `EXPR_CELLREF_INVALID`. `X-Aouda-Protocol-Version` stays `2`. A server of an earlier train refuses the `Expression` type and has no `explain` route (`404`). |
| 2.20 | 0.18.0 (Operability S19, **BL-1830**) | **The protocol version means something (breaking on the wire):** one number, `3`, for every transport — the `X-Aouda-Protocol-Version` header and the realtime `auth` message's new `protocol_version`, echoed in `auth_ok.protocol.version` (which was a separate streaming `1`). There is no window: a request naming another version, or naming one badly (empty, repeated, `+3`, `03`, `3.0`, text), is `400 PROTOCOL_VERSION_UNSUPPORTED` with a `remedy` and no `Retry-After` on every route, readable by a cross-origin caller; on the socket `auth_error` with that code and the server's `protocol_version`, before the credential is looked at. A request that names no version is served. `UNSUPPORTED_VERSION` and the range check (1–2) are gone. Both SDKs send it on every request, treat the refusal as terminal, and refuse an `auth_ok` of another version. **An old client** (`Aouda.Client` ≤ 0.17.1 sends `2`, `@aouda/client` ≤ 0.17.0 and Studio ≤ 0.16.0 send `1`) **is refused on every data call**. |
| 2.21 | after 0.18.0 (StudioControl) | **StudioControl's routes and answers (breaking on the wire; protocol `3` → `4`):** the wire gains `PATCH /api/databases/{db}`, the table `stats`, `flush`, `demote` and database `checkpoint` routes, the backup `jobs`, `runs` and `destination:test` routes, the seal-threshold and memory-intent members of the table policy, and the backup schedule answers `BackupScheduleStatusDto`. `X-Aouda-Protocol-Version`, the realtime `auth` message's `protocol_version` and `auth_ok.protocol.version` are `4`. A client that names protocol `3` (`Aouda.Client` and `@aouda/client` of 0.18.0) is refused `400 PROTOCOL_VERSION_UNSUPPORTED` naming both versions on every request, and on the socket with `auth_error` of that code. |
| 2.22 | after 0.18.0 (Scenarios, **BL-2063**) | **What-if evaluation (additive on the wire):** [`POST /api/databases/{db}/formulas/evaluate`](http-api/formulas.md#evaluate-a-what-if-formula-cells) (and its branch twin, which always answers `503 FORMULA_NOT_MAINTAINED`) takes sets of overrides and answers, per set, the formula cells whose value would change and each override's stored value and `stale` flag; it writes nothing. New codes `FORMULA_OVERRIDE_INVALID` and `FORMULA_EVALUATE_TOO_LARGE` (400); `FORMULA_NOT_MAINTAINED` gains the evaluate case. An older server has no route (`404`). (**Scenarios step 2**) **Stored scenarios (additive on the wire):** the table attribute `scenarios` (create table, the table detail and schema; `SCENARIO_TABLE_INVALID`, 400), [`PUT …/scenarios/{scenarioTable}/{scenario}/overrides`](http-api/formulas.md#scenarios-set-evaluate-discard-and-keep), `DELETE …/scenarios/{scenarioTable}/{scenario}` and `POST …/scenarios/{scenarioTable}/{scenario}/keep` (**not atomic**); an evaluate set may name `scenarioTable` and `scenario`, and the answer gains `invalid[]` and `overrides[].fromScenario`. (**Scenarios step 3**) **Live scenarios (additive on the wire):** `scenarios` may be the object `{ "live": true, "values": "<table>" }` ([live scenario tables](http-api/formulas.md#live-scenario-tables)); the maintainer writes the named values table, every other write to it is `FORMULA_VALUE_WRITE_REFUSED`; new code `SCENARIO_LIVE_LIMIT` (409, 16 live scenarios a database); `FORMULA_REFERENCE_NOT_READABLE` also for a live table's override write. |
| 2.23 | after 0.19.0 (MqConverge, **0.20.0**) | **MqConverge's materialized-query answers (protocol `4` → `5`):** a query's status gains `coveredThrough`, `repair`, `repairs`, `rebuilds`, `lastRebuild`, `applies` and `refreshes`, and `covered` with the list's `?atLeast=`; a refresh's and a bulk refresh's answer carry `token` and `refreshId`, and their request `waitMs`; a create answers `202` with its `status`; `/api/server/memory` gains the heap-fit, minimum-ceiling and batch-build-worker rows; `/api/admin/metrics`' `server.commit` may be `null`. A client of protocol 4 is refused `400 PROTOCOL_VERSION_UNSUPPORTED`. |
