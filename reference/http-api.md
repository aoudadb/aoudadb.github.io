---
title: "HTTP API"
nav_order: 1
parent: "Reference"
---

# Aouda Wire Protocol — protocol version 5

> **Canonical location.** This file is the public wire / HTTP API reference (formerly multi-repo `WIRE-PROTOCOL.md`). Prefer the client SDKs (`Aouda.Client`, `@aouda/client`) for application code; use this document for endpoint shapes and protocol details. Do not recreate `WIRE-PROTOCOL.md` copies in other Aouda repos.

This document specifies the JSON-based wire protocol for Aouda client-server communication.

## Overview

- **Transport**: HTTP/1.1 and HTTP/2
- **Format**: JSON for all messages
- **Rows on the wire**: column arrays — `columns` and `data`, one array per column — in every JSON result and every JSON write body (**Lead S12, 0.6.0**: the row-object forms, `format=rows` and `"rows": [{…}]` bodies, are gone); binary [column-batch frames](#the-column-batch-frame-acb2) on request
- **Content Type**: `application/json`

## Protocol Version

The protocol version is **one number, `5`** (**MqConverge, next train**; `4` in 0.19.0 — the wire moved after it: a materialized query's repair, rebuild and coverage status, the refresh's token and record), for every transport: the `X-Aouda-Protocol-Version` header on
HTTP and long poll, the realtime `auth` message's `protocol_version` member, and `auth_ok.protocol.version`. It moves by one for every
release whose wire contract changed since the last, additive or not. **There is no window and no negotiation**: a server speaks one
version, and a request naming another is refused. The client SDKs send it on every request; use the SDK release published with the
server.

The read surfaces of protocol 4 take the [query spec](#post-apidatabasesdbquery): `POST …/query`, the branch query, a named query's `spec`, a materialized query's `spec` and a subscription's `spec` are one document, and a write's `where` is the same expression. A member of the query shape protocol 3 used is refused `400 QUERY_FORM_RETIRED`, naming the member and its replacement ([Retired members](#retired-members)).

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

A browser cannot set a header on a WebSocket upgrade, so the version also travels in the [`auth` message](#websocket-auth):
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
| `X-Aouda-Protocol-Version` | No | The protocol version the client speaks: `5` (**MqConverge, next train**; `4` in 0.19.0). None named is served; any other value is `400 PROTOCOL_VERSION_UNSUPPORTED` ([Protocol Version](#protocol-version)). |
| `X-Request-Id` | No | Correlation ID (echoed in response) |
| `Idempotency-Key` | Never | **Refused**: any request that carries it, on any route and method (a WebSocket upgrade included), is `400 IDEMPOTENCY_KEY_HEADER_UNSUPPORTED` and nothing of it is applied (**Freeze-1, next train**). Aouda honours no such header: a retried write is not made safe by it, and before, a request carrying one was served as if it did not. Where a route takes an idempotency key it is a member of the request body — today a bulk load's `:begin` ([`idempotencyKey`](#idempotency-keys)). To retry a write whose response was lost, read the data first (`WRITE_APPLIED_RESPONSE_FAILED`). |
| `X-Read-Preference` | No | Read preference for query routing |
| `X-Aouda-Token` | No | Consistency token (`AtLeast`). 66-character lowercase hex (42 before). Query `at_least` **wins** when both are sent. Empty value is `TOKEN_MALFORMED`. **Not** the fencing header `X-Aouda-Current-Token`. No longer true: the fencing header is removed — a write in a replica set carries no fencing token. |
| `X-Aouda-Wait-Ms` | No | Freshness wait budget in milliseconds (query `waitMs` wins). Default 250 when a token or lag budget is in play. Cap 30 000. |
| `X-Aouda-On-Exceeded` | No | `wait` \| `fetchPrimary` \| `fail` (query `onExceeded` wins). Default is **role-aware** (BL-525): `wait` on `Primary`/`Standalone`, `fetchPrimary` on a secondary. An explicit value is never rewritten. |
| `Authorization` | On the admin listener, yes. On the data-plane listener, no: no credential acts as `anonymous`. (**BL-1464, 0.16.0**) | `Bearer` one key (`aouda_<id>_<secret>`) or one session token. Sign-up, sign-in, refresh and password reset take no credential; a bearer on those routes is ignored. |

## Standard Response Headers

All API responses include:

| Header | Description |
|--------|-------------|
| `X-Aouda-Protocol-Version` | The server's protocol version (`5`; **MqConverge, next train**), on every response, refusals included |
| `X-Served-By` | Address of the server that handled the request |
| `X-Server-Role` | Current role (Primary, Secondary, Hidden, Standalone) |
| `X-Request-Id` | Echoed from request if provided |
| `X-Auth-Database` | **On 401 auth errors only (optional).** Legacy/discovery hint. Clients should use the same auth context as the request: server auth → `POST /api/auth/signin`; app auth → `POST /api/databases/{db}/auth/signin`. Omitted when not applicable. |
| `X-Aouda-Token` | Observed consistency token (66-hex; 42 before). Set on mutation and read success **and** on `TOKEN_*` errors. Same value as JSON `token`. Distinct from `X-Aouda-Current-Token` (integer fencing token on writes in a replica set). No longer true: the fencing header is removed — a write in a replica set carries no fencing token. |

<a id="access-principals-credentials-and-policy"></a>

### Access: principals, credentials and policy (**BL-1464, 0.16.0**)

A request is decided in one way. The credential resolves to one principal. The principal's statements decide. The route's action and resource are the table below. A credential never grants; it can only narrow.

<a id="credentials-in-a-request"></a>

#### Credentials in a request

| Header | Required | Value |
|---|---|---|
| `Authorization` | On the admin listener, yes. On the data-plane listener, no: a request with no credential acts as `anonymous`. | `Bearer` followed by one key or one session token. |

There is no second credential header. Sign-up, sign-in, refresh, password-reset request and password reset take no credential; a bearer on those routes is ignored.

A key is `aouda_<id>_<secret><checksum>`, 72 characters. `<id>` is 16 lower-case base32 characters and is public. The secret is 43 base62 characters. The checksum is 6 base62 characters, the IEEE CRC-32 of the first 66. A value that is not a key is `401 AUTH_KEY_MALFORMED` before any lookup. `remedy` is `fix-key` with `reason` `shape`, `checksum`, or `retired-format`.

<a id="listeners"></a>

#### Listeners

One process, up to two listeners. The listener is a property of the connection.

| Listener | Bind | No credential | Surface |
|---|---|---|---|
| Admin | `Aouda:Bind` / `Aouda:Port` | `401 AUTH_CREDENTIAL_MISSING` | The full API |
| Data plane | `Aouda:Listeners:DataPlane:Bind` (`host:port`). Unset: there is no data-plane listener. | The `anonymous` principal of the database's governing auth database | Named queries and mutations, auth routes except `auth/admin`, the realtime socket, the probes. Everything else is `404`. |

An unlinked database on the data plane is governed by `_serverauth`. Its anonymous principal is `_serverauth/anonymous`, which holds nothing until a statement is given to it. A credential of an auth database that does not govern the target is `403 AUTH_WRONG_AUTH_DATABASE`.

<a id="get-apiauthwhoami"></a>

#### `GET /api/auth/whoami`

Both listeners. Never `403`. Optional query `database` keeps statements whose resource is `*`, names that database, or begins with it. `server` is not filtered out by a database name.

A `?database=` that no auth database governs (only possible on a server with no server auth database) has no `anonymous`: `401 AUTH_CREDENTIAL_MISSING`. On the admin listener, a path the server does not serve answers a presented credential's own refusal, and a credential that resolves gets an empty `404`.

No credential on the admin listener: `401 AUTH_CREDENTIAL_MISSING` with remedy `sign-in`. No credential on the data plane with `?database=`: `200` as that database's `anonymous`, `"credential": null`, and **no** `remedy` member. No credential on the data plane without `database`: `400 INVALID_REQUEST`.

```json
{
  "principal": {
    "name": "rates-feeder",
    "authDatabase": "auth",
    "id": "00000000-0000-0000-0000-000000000000",
    "source": "declared",
    "disabled": false
  },
  "credential": { "type": "derived-key", "id": "aouda_exampleexampleex" },
  "database": null,
  "listener": "admin",
  "policy": {
    "roles": ["rates-feeder"],
    "attributes": {},
    "statements": [
      {
        "actions": ["write"],
        "resources": ["rates/table/DepositQuote"],
        "where": { "and": [ { "column": "source", "op": "in", "value": ["tullett"] } ] },
        "from": "role:rates-feeder"
      }
    ]
  },
  "permissionVersion": 1
}
```

`credential.type` is `key`, `derived-key`, `limited-key`, or `session`. A session adds `signedInWith` (`password` or `oidc`), `aal`, and for `oidc` also `issuer` and `subject`, and `signupEntries` for one that signed up through `signup.oidc`. `from` is `principal`, `role:<name>`, or `signup`. A stored key's `id` is the public id. Nothing in the body is a secret.

<a id="access-routes"></a>

#### Access routes

Prefix `/api/auth/{authDatabase}` on the admin listener. `{authDatabase}` is compared without regard to case. Every write goes through the store rules: the caller must hold `manage` on the object and must cover every statement it grants. A declared object is `409 DECLARED_IN_CONFIGURATION` (below) after `manage` is checked and before the body is judged. Order: `401`, then `403`, then `409`, then `400`, then the store's other refusals.

| Method | Path | Asks | Body | Result |
|---|---|---|---|---|
| `GET` | `…/principals` | `manage` on `<auth>/principal/*` | | A page: [Principal list](#principal-list) |
| `POST` | `…/principals` | `manage` on `<auth>/principal/*` | `{ "name", "description"?, "roles"?, "statements"?, "attributes"?, "password"? }` | `201`. `password` only when `name` is an email. `description` is a string or null. `roles` is an array of names or null. |
| `GET` | `…/principals/{name}` | `manage` on `<auth>/principal/<name>` | | The principal |
| `PATCH` | `…/principals/{name}` | the same | The members it names, replaced | A rename keeps the id. A refused rename writes nothing. `anonymous` takes `statements` and `attributes` only. |
| `PATCH` | `…/principals/{name}/attributes/{attr}` | the same, and coverage of everything the principal holds | `{ "add"?: [v…], "remove"?: [v…] }`, at least one | `{ "attributes": { … } }`: [attribute values](#attribute-values) |
| `DELETE` | `…/principals/{name}` | the same | | `204` |
| `GET` | `…/principals/{name}/sessions` | `manage` on `<auth>/principal/<name>` | | A page of the principal's sessions: [Sessions of a principal](#principal-sessions) |
| `DELETE` | `…/principals/{name}/sessions/{id}` | the same, and coverage of everything the principal holds | | `204`: the session ends (its refresh family and its live access tokens) |
| `DELETE` | `…/principals/{name}/sessions` | the same | | `204`: every session of the principal ends |
| `GET` | `…/audit-log` | `manage` on `<auth>/principal/*`; with `principal=<name>`, `manage` on that principal | | A page: [Audit log](#audit-log) |
| `PUT` | `…/principals/{name}/password` | `manage` on `<auth>/principal/<name>`, and coverage of everything the principal holds | `{ "password", "forcePasswordChange"? }` | `204`: [Administering a principal's account](#principal-account) |
| `POST` | `…/principals/{name}/invite` | the same | | `{ "ok": true }`: a reset code emailed to the principal |
| `POST` | `…/principals/{name}/mfa/enroll` | the same | `{ "type": "phone", "phone" }` | `{ "factorId", "type" }`; application auth databases only |
| `GET` | `…/principals/{name}/mfa/factors` | `manage` on `<auth>/principal/<name>` | | `{ "factors": [ … ] }`; application auth databases only |
| `DELETE` | `…/principals/{name}/mfa/factors/{factorId}` | the same, and coverage of everything the principal holds | | `{ "ok": true }`; application auth databases only |
| `GET` | `…/principals/{name}/credentials` | `manage` on the principal | | `{ id, type, name, source, createdAt, createdBy, expiresAt, parent, revoked, revokedAt }`. A password is `{ "type": "password", "set": true }`. No hash, no key, no root. |
| `POST` | `…/principals/{name}/oidc` | `manage` on the principal; a `jwks.file` also needs `manage` on `server` | `{ "issuer", "audience", "subject", "claims"?, "jwks"? }` | `201`, or `409 AUTH_OIDC_TRUST_OVERLAP`, or `409 AUTH_OIDC_JWKS_CONFLICT`; on the caller's own principal with an active MFA factor and an `aal1` session (or a limited key it minted), `403 AUTH_MFA_STEP_UP_REQUIRED` |
| `DELETE` | `…/credentials/{id}` | `manage` on the owner and coverage, or the caller's own credential | | `aouda_<id>` or `oidc_<guid>`. A declared credential or a derived key is `409`. A caller without `manage` on the owner gets the unknown id's `404 AUTH_CREDENTIAL_NOT_FOUND`, never a refusal naming the owner. |
| `GET` | `…/roles` | `manage` on `<auth>/role/*` | | Built-ins included, `source: builtin`, read-only |
| `POST` | `…/roles` | the same | `{ "name", "description"?, "statements" }` | `201` |
| `GET` | `…/roles/{name}` | `manage` on `<auth>/role/<name>` | | |
| `PATCH` | `…/roles/{name}` | the same | members replaced | A `name` that is not a string is `400`. A rename is one write. |
| `DELETE` | `…/roles/{name}` | the same | | Built-ins are `409 AUTH_BUILTIN_READ_ONLY` |
| `GET` | `…/signup` | `manage` on `<auth>` | | `{ "enabled": false, "roles": [], "statements": [], "oidc": [] }` is the default |
| `PUT` | `…/signup` | the same | `{ "enabled", "roles"?, "statements"?, "oidc"? }` | The whole setting. `enabled` is required. `oidc`: [`signup.oidc` entries](../reference/declaration.md#signupoidc): `400 AUTH_SIGNUP_OIDC_UNPINNED`, `409 AUTH_OIDC_TRUST_OVERLAP`, `409 AUTH_OIDC_JWKS_CONFLICT`. |

<a id="attribute-values"></a>

**Attribute values**. `PATCH /api/auth/{authDatabase}/principals/{name}/attributes/{attr}` adds and removes values of **one** attribute. The server applies the change to the value stored at the moment of the write, inside the principal store's write lock: two services adding values to one principal at once both land. `PATCH …/principals/{name}` with `attributes` replaces the whole object, so two writers using it lose one write; use this route when more than one writer changes a principal's attributes.

- `{attr}` is the attribute's exact name, `^[a-z][a-z0-9_]{0,62}$`. It is never folded: `Region` is `400 INVALID_REQUEST`, as it is in a `PATCH`'s `attributes`. It is not echoed.
- `add` and `remove` are arrays of strings and numbers, each at most 1 000 values (an attribute holds no more; a longer one is `400 AUTH_ATTRIBUTE_CAP`). At least one is given. An empty array changes nothing.
- The values are a set. Adding a present value or removing an absent one (or a value of an attribute the principal does not have) changes nothing. A string equals a string of the same text, with case (`"EU"` is not `"eu"`). A number is compared **as written** when it is added and **by value** when it is removed: `add: [1]` beside a stored `1.0` adds `1` (a statement binds a number as written — against a `String` column `1.0` is `"1.0"` and `1` is `"1"` — so the two open different rows), and `remove: [1]` takes `1`, `1.0` and `1e0` alike, so no equal spelling is left behind. A string never equals a number (`"1"` is not `1`).
- Kept values keep their order. Added values follow, in the order given. An attribute left with no value is removed; it is not stored as `[]`.
- The caps are checked on the result: `400 AUTH_ATTRIBUTE_CAP`, and nothing is written.
- The answer is `200 { "attributes": { … } }`: the principal's attributes after the change.
- A change that changes nothing is still checked (`manage`, coverage) and writes nothing.

Refusals, in this order: `404 NOT_FOUND` for an unknown auth database; `400 INVALID_REQUEST` for a `{name}` or `{attr}` that fails its grammar; `403 AUTH_POLICY_DENIED` without `manage` on `<auth>/principal/<name>`, the same answer whether or not the principal exists; `404 AUTH_PRINCIPAL_NOT_FOUND`; `409 DECLARED_IN_CONFIGURATION` for a declared principal (and a declared `anonymous`); `400 REQUEST_MEMBER_UNKNOWN` for a member other than `add` and `remove`; `400 INVALID_REQUEST` for a body with neither; `400 AUTH_ATTRIBUTE_CAP` for a list of more than 1 000 values; `400 INVALID_REQUEST` for a member that is not an array of strings and numbers, or a value in both lists; then the store's refusals below. `403 AUTH_POLICY_DENIED` with remedy `grant` when the writer does not cover everything the principal holds, as for every other write to a principal ([Grant only what you hold](../auth/authorization.md#grant-only-what-you-hold)). Changing an attribute needs, unconditionally, every statement of the principal whose `where` reads an attribute. `anonymous` takes this route.

A principal whose attributes come from a `signup.oidc` entry's `attributesFromClaims` gets them rewritten at its next exchange; a value changed here does not survive it.

Store refusals: `403 AUTH_POLICY_DENIED` when `manage` or coverage fails; `400 AUTH_PUBLIC_UNRESTRICTED` for public reach; `400 AUTH_POLICY_INVALID` for a strict-reader problem, the governance rule, or an unknown role; `400 AUTH_ATTRIBUTE_CAP` for an attribute cap; `409 AUTH_NAME_TAKEN` when the name is taken without regard to case; `404 AUTH_PRINCIPAL_NOT_FOUND`, `AUTH_ROLE_NOT_FOUND`, or `AUTH_CREDENTIAL_NOT_FOUND`. A path segment that fails its grammar is `400` and is not echoed. A `2xx` that wrote a statement naming a column its table lacks carries `warnings: [{ "code": "AUTH_STATEMENT_COLUMN_UNKNOWN" | "AUTH_STATEMENT_ARRAY_COLUMN", "pointer", "message" }]`.

<a id="principal-list"></a>

#### Principal list

`GET /api/auth/{authDatabase}/principals?q=&id=&role=&source=&disabled=&limit=&cursor=`

Asks `manage` on `<auth>/principal/*`, for `_serverauth` and an application auth database alike. Every parameter is optional; they are ANDed.

| Parameter | Meaning |
|---|---|
| `q` | Matches the name or the description, without regard to case, as a substring. Empty is no filter. |
| `id` | A principal id (a GUID). Repeatable, at most 100. How a client resolves an id without listing. An id no principal has is simply not in the page. |
| `role` | The holders of this role. The name is compared without regard to case. An unknown role answers an empty page. |
| `source` | `declared`, `runtime`, `signup` or `builtin`. |
| `disabled` | `true` or `false`. |
| `limit` | 1 to 1 000. Default 100. |
| `cursor` | The previous page's `nextCursor`. Opaque. It is a position, not bound to the filters. |

`200`:

```json
{
  "principals": [
    { "id": "6f1c2b9e-4d1a-4c3e-9b7a-2f0e8d5c1a3b", "name": "ann@example.com", "description": null, "source": "runtime", "disabled": false, "roles": ["viewer"] }
  ],
  "total": 1312,
  "nextCursor": "MTo2ZjFjMmI5ZTRkMWE0YzNlOWI3YTJmMGU4ZDVjMWEzYjphbm5AZXhhbXBsZS5jb20"
}
```

The order is the name compared without regard to case (the principal's name key), then the id. A walk of `nextCursor` over principals that do not change meanwhile visits each exactly once. The cursor is a position, so a principal created behind it during the walk is not seen, and one renamed across it is seen twice or not at all; `total` is counted afresh on each page. `nextCursor` is `null` on the last page. `total` counts every principal the filters select, on every page, whatever the cursor. `anonymous` is listed (`source: builtin`). A summary carries no statement, attribute, credential or secret; `GET …/principals/{name}` has those.

Refusals, in this order: an unknown auth database `404 NOT_FOUND`; `403 AUTH_POLICY_DENIED` without `manage` on `<auth>/principal/*`, whatever the parameters; then `400 INVALID_REQUEST` for `limit` outside 1 to 1 000 or not a number, more than 100 `id` values, an `id` that is not a GUID, a `cursor` this route did not answer, `disabled` other than `true` / `false`, an unknown `source`, or any parameter other than `id` given twice. The message names the parameter and never repeats its value. A page, and the `total` counted with it, are read under the memory budget: with too little memory at that moment the answer is `503 MEMORY_BUDGET_EXCEEDED` with `Retry-After`, as for any capacity refusal ([Limits and memory](#limits-and-memory)); nothing changed, so ask again after `Retry-After`. A page with `role` is one query of the principals and the role's holders, held to `Aouda:Query:MaxResultRows` like any read: it reads `limit + 1` rows (the extra one says whether a next page exists), so where an operator set that ceiling under `limit + 1` the answer is `400 RESULT_TOO_LARGE` (no `Retry-After`; ask for a smaller `limit`). The default ceiling (1 000 000) is never reached.

There is no unpaged form. Before **BL-2102** the route answered an array of every principal; that answer is gone, and a client that reads an array (`@aouda/client` 0.18 and earlier, Studio pinned to 0.16) breaks against a server with this change.

<a id="principal-sessions"></a>

#### Sessions of a principal

An administrator lists a principal's sessions and ends one or all of them, for `_serverauth` and an application auth database alike. A session is one sign-in on one device ([Sessions are devices](#sessions-are-devices)).

| Method | Path | Result |
|---|---|---|
| `GET` | `/api/auth/{authDatabase}/principals/{name}/sessions?limit=&cursor=` | `200` `{ "sessions": [ { "id", "deviceInfo", "ipAddress", "userAgent", "createdAt", "expiresAt", "lastSeenAt", "aal" } ], "nextCursor" }`, newest first (by `createdAt`, then `id`). `limit` 1 to 500, default 50. `id` is the session's `sid`. No token or hash. |
| `DELETE` | `/api/auth/{authDatabase}/principals/{name}/sessions/{id}` | `204`. The session's refresh family is revoked and every access token it issued is refused on its next request (`401 AUTH_CREDENTIAL_REVOKED`). A session whose row was swept (an idle device) is found by its refresh family and ended too. An `id` that is no session **of this principal** is `404 AUTH_SESSION_NOT_FOUND`, and nothing ends. |
| `DELETE` | `/api/auth/{authDatabase}/principals/{name}/sessions` | `204`. Every session of the principal ends. |

Every route asks `manage` on `<auth>/principal/<name>` **before** it looks anything up, so a caller without it gets the same `403 AUTH_POLICY_DENIED` whether or not the principal exists. Ending a session also needs coverage of everything the principal holds, asked before the session is looked up ([Grant only what you hold](../auth/authorization.md#grant-only-what-you-hold)): a caller that may not change the principal's account learns nothing about its sessions. An end waits for the auth database's write concern and writes an audit row (`session_ended` or `sessions_ended`) naming the caller. Sessions are a person's own state: a declared principal's sessions are ended here like any other's.

Refusals, in this order: `404 NOT_FOUND` for an unknown auth database; `400 INVALID_REQUEST` for a `{name}` that fails its grammar; `403 AUTH_POLICY_DENIED` without `manage`; `400 INVALID_REQUEST` for `limit` outside 1 to 500 or not a number, a `cursor` this route did not answer, a parameter given twice, or an `{id}` that is not a GUID (8-4-4-4-12); `404 AUTH_PRINCIPAL_NOT_FOUND`; `403 AUTH_POLICY_DENIED` without coverage; `404 AUTH_SESSION_NOT_FOUND`. A refused parameter is named and never echoed. The listing is read under the memory budget: with too little memory at that moment it answers `503 MEMORY_BUDGET_EXCEEDED` with `Retry-After` (nothing changed; ask again after it).

These replace `GET /api/auth/admin/sessions`, `DELETE /api/auth/admin/sessions/{id}` and `DELETE /api/auth/admin/sessions/user/{userId}`, which served `_serverauth` only and are gone (`404`); there is no alias.

<a id="principal-account"></a>

#### Administering a principal's account

An administrator sets a principal's password, sends it an invite, and enrols, lists and removes its phone MFA factors, through one route set keyed by the principal's **name**, for `_serverauth` and an application auth database alike (MFA: application auth databases only).

| Method | Path | Body | Result |
|---|---|---|---|
| `PUT` | `/api/auth/{authDatabase}/principals/{name}/password` | `{ "password", "forcePasswordChange"? }` | `204`. The password is set and every session of the principal ends (its refresh families and live access tokens). `forcePasswordChange: true` asks for a change at the next sign-in: an application auth database's sign-in answers `requiresPasswordChange: true`; a later set without it clears it. (`_serverauth`'s sign-in stores the flag but does not answer it yet.) |
| `POST` | `/api/auth/{authDatabase}/principals/{name}/invite` | none | `200 { "ok": true }`. The principal's unused reset codes are deleted and a new six-digit code, valid for 15 minutes, is emailed to it with the invite text ([Notifications](../auth/notifications.md)). The code is never in an answer. The person redeems it at its auth database's [`reset-password`](#redeem-an-invite). |
| `POST` | `/api/auth/{authDatabase}/principals/{name}/mfa/enroll` | `{ "type": "phone", "phone": "+4712345678" }` | `200 { "factorId", "type": "phone" }`. An administrator enrols phone factors only (a TOTP secret is the person's to receive). `409 AUTH_MFA_FACTOR_ALREADY_ENROLLED` when the principal has a phone factor: its id is in `detail`, and `suggestion` names the `DELETE` below. |
| `GET` | `/api/auth/{authDatabase}/principals/{name}/mfa/factors` | none | `200 { "factors": [ { "id", "type", "maskedPhone", "status", "createdAt" } ] }`, pending factors included. A phone is masked (`+***-***-5678`); `maskedPhone` is `null` for TOTP. Never a number or a secret. |
| `DELETE` | `/api/auth/{authDatabase}/principals/{name}/mfa/factors/{factorId}` | none | `200 { "ok": true }`. Every session of the principal ends first (the ones the factor stepped up included), then the factor goes. An id that is no factor **of this principal** is `404 AUTH_MFA_FACTOR_NOT_FOUND`. |

Every route asks `manage` on `<auth>/principal/<name>` **before** it looks anything up, so a caller without it gets the same `403 AUTH_POLICY_DENIED` whether or not the principal exists. Every write (password, invite, enrol, remove) also needs coverage of everything the principal holds, asked after the lookup and before anything changes ([Grant only what you hold](../auth/authorization.md#grant-only-what-you-hold)); listing the factors does not. Only a principal named by an email address (a person) takes a password, an invite or a phone factor. MFA on `_serverauth` is `400 AUTH_MFA_UNSUPPORTED`: server sign-in never asks a second factor, so a factor would protect nothing. The password, enrol and remove wait for the auth database's write concern. Each write leaves one audit row naming the caller as `actor` (`admin_set_password`, `admin_send_invite`, `admin_mfa_enroll`, `mfa_factor_deleted`), never a password, a code or a number. A declared principal is administered here like any other (a declared password is a seed, never re-applied). Password, invite, MFA enrol and factor removal **refuse the caller's own principal** (the same auth database, the name compared without case): `400 AUTH_SELF_SERVICE_REQUIRED`, whose `suggestion` names the self-service route. These routes ask neither the current password nor an `aal2` session, so a principal changes its own password at `PUT /api/auth/password` (`_serverauth`) or `PUT /api/databases/{db}/auth/password` (an application), with the current one, and enrols or removes its own factor at `POST /api/databases/{db}/auth/mfa/enroll` or `DELETE /api/databases/{db}/auth/mfa/factors/{id}`, with an `aal2` session (an administrator's enrol writes an active factor, so on oneself it would let a password-only session step itself up). Listing one's own factors is served.

Refusals, in this order: `404 NOT_FOUND` for an unknown auth database; `400 INVALID_REQUEST` for a `{name}` that fails its grammar; `401` / `403 AUTH_POLICY_DENIED` without `manage`; `400 AUTH_MFA_UNSUPPORTED` (MFA on `_serverauth`); `400 AUTH_SELF_SERVICE_REQUIRED` for the caller's own principal (password, invite, enrol, remove); `400 INVALID_REQUEST` for a `{name}` that is not an email address (password, invite, enrol), an MFA `type` other than `phone`, a phone that is not E.164, or a `{factorId}` that is not a GUID; `400 REQUEST_MEMBER_UNKNOWN` for a body member the route does not take; `400 AUTH_PASSWORD_TOO_WEAK` for a missing password; `404 AUTH_PRINCIPAL_NOT_FOUND`; `403 AUTH_POLICY_DENIED` without coverage; then `400 AUTH_PASSWORD_TOO_WEAK` (the policy) or `404 AUTH_MFA_FACTOR_NOT_FOUND`. A refused value is never echoed.

These replace `PUT /api/databases/{db}/auth/admin/users/{id}/password`, `POST …/users/{id}/invite`, `POST …/users/{id}/mfa/enroll`, `GET …/users/{id}/mfa/factors` and `DELETE …/users/{id}/mfa/factors/{factorId}`, which served application auth databases only, by user id, and are gone (`404`); there is no alias. (`…/auth/admin/native-clients` stays.)

<a id="redeem-an-invite"></a>

**Redeem an invite.** An application auth database's person redeems the code at `POST /api/databases/{db}/auth/reset-password` ([Password reset](../auth/setup.md#password-reset)). A `_serverauth` operator redeems it at `POST /api/auth/reset-password` with `{ "email", "otp", "newPassword" }`: public, limited as sign-in ([Rate limits](#rate-limits)); it sets the password, ends every session of the operator and answers `204` with **no token** — the operator then signs in at `POST /api/auth/signin`. The code keeps the application's rules: one use; 15 minutes (`400 AUTH_RESET_TOKEN_EXPIRED`); five wrong tries (`400 AUTH_RESET_TOKEN_EXHAUSTED`); a wrong code and an unknown email are the same `400 AUTH_RESET_TOKEN_INVALID`; a password the policy refuses is `400 AUTH_PASSWORD_TOO_WEAK` and the code stays usable. `databases` is not taken (`400 INVALID_REQUEST`). `_serverauth` has no `request-password-reset`: its codes come only from an administrator's invite.

<a id="audit-log"></a>

#### Audit log

`GET /api/auth/{authDatabase}/audit-log?principal=&actor=&action=&from=&to=&limit=&cursor=`

Every auth database keeps an audit log for a year: sign-ins (and failed ones), refreshes, sign-outs, MFA and password resets, and — since **BL-2103** — every change to its access model, each with who made it. Asks `manage` on `<auth>/principal/*`; with `principal`, `manage` on that principal is enough (a user page's recent activity). Every parameter is optional; they are ANDed.

| Parameter | Meaning |
|---|---|
| `principal` | A principal's name: the rows **about** it (its `userId`). Resolved after `manage` on it. An unknown name is `404 AUTH_PRINCIPAL_NOT_FOUND`; a deleted principal's rows are still listed without the filter, by their `userId`. |
| `actor` | Who acted: `<authDatabase>/<name>` (needs `manage` on that principal, which is asked and never looked up) or `declaration`. Compared exactly. |
| `action` | An action, exactly: `signin`, `principal_created`, `session_ended`, … |
| `from`, `to` | ISO 8601 times, inclusive. A time with no offset is UTC. |
| `limit` | 1 to 500. Default 50. |
| `cursor` | The previous page's `nextCursor`. Opaque: a position (a row's time and id), not bound to the filters. |

`200`:

```json
{
  "entries": [
    {
      "id": "5c0c2a3e-8b1f-4f0e-9d7a-3b2c1d0e9f8a",
      "timestamp": "2026-12-10T08:12:44.1234567Z",
      "action": "attribute_values_changed",
      "userId": "6f1c2b9e-4d1a-4c3e-9b7a-2f0e8d5c1a3b",
      "resource": "ann@example.com",
      "actor": "shop_auth/ops@example.com",
      "detail": "{\"attribute\":\"region\",\"added\":1,\"removed\":0}",
      "ipAddress": null
    }
  ],
  "nextCursor": "MTo2Mzg2OTg4..."
}
```

The order is newest first: the row's time, then its id. A walk of `nextCursor` visits each row exactly once, rows written in the same instant included. `nextCursor` is `null` on the last page. There is no `total`: a page reads at most `limit` rows and the rows that share its last time, never the whole log.

- `userId` is the principal the event is about, or `null` (a role, the sign-up setting, a failed sign-in of an unknown email). `resource` is what it names, as text.
- `actor` is who acted: `<authDatabase>/<name>` of the principal that made the change, as it was named then (a server operator acting on an application auth database is `_serverauth/<name>`); `declaration` when the declaration file's converge made it; `null` for the server itself and for a sign-in's own rows (the principal is `userId`). An actor the caller may not manage is answered as `hidden`, and that row's `ipAddress` (the address the actor acted from) as `null`.
- `detail` is a small JSON object as text, or `null`: names, kinds and counts, **never** a statement, an attribute's value, a key, a hash, a token or a subject.

The access-model actions, one row per change:

| Action | `userId` | `detail` |
|---|---|---|
| `principal_created`, `principal_deleted` | the principal | `source` (created) |
| `principal_changed` | the principal | `members`: the members the write set (`description`, `statements`, `roles`, `attributes`, `derivedKeyVersion`), never their values |
| `principal_renamed` | the principal | `from`, `to` |
| `principal_disabled`, `principal_enabled` | the principal | |
| `attribute_values_changed` | the principal | `attribute`, and how many values were `added` and `removed` — not the values |
| `role_created`, `role_changed`, `role_renamed`, `role_deleted` | `null` | `source`, `members`, or `from` / `to` |
| `key_minted`, `key_revoked`, `credential_deleted` | the principal | the credential's `kind` and its public id (`aouda_<id>`) |
| `oidc_trust_added` | the principal | its `issuer` (never the subject) |
| `signup_changed` | `null` | `enabled` |
| `session_ended`, `sessions_ended` | the principal | the session's id (`session_ended`) |
| `admin_set_password` | the principal | `forcePasswordChange` when set (**BL-2106**) |
| `admin_send_invite` | the principal | (**BL-2106**) |
| `admin_mfa_enroll`, `mfa_factor_deleted` | the principal | the factor's id (`factor`), never the number (**BL-2106**) |

A `PATCH` that renames a principal and changes its roles writes `principal_renamed` and `principal_changed`. A change that changes nothing (adding a value already there) writes nothing. The declaration's converge writes these rows with `actor: "declaration"`, beside its own `declared_access_changed` rows (whose `userId` is `null`). The reload's caller — a principal of the server auth database — is in the `detail` of `_serverauth`'s rows as `caller`, and on no application auth database's row.

Refusals, in this order: `404 NOT_FOUND` for an unknown auth database; `400 INVALID_REQUEST` for a `principal` given twice or that fails the name grammar; `403 AUTH_POLICY_DENIED` without `manage` (on the principal named, or on every principal), the same answer whether or not the principal exists; `400 INVALID_REQUEST` for an `actor` that is neither form, `403 AUTH_POLICY_DENIED` for an `actor` the caller may not manage; `400 INVALID_REQUEST` for an `action` that is empty or over 128 characters, a `from` / `to` that is not a time, `limit` outside 1 to 500, a `cursor` this route did not answer, or a parameter given twice; `404 AUTH_PRINCIPAL_NOT_FOUND`. A refused parameter is named and never echoed. A page is read under the memory budget: with too little memory at that moment the answer is `503 MEMORY_BUDGET_EXCEEDED` with `Retry-After` (nothing changed; ask again after it).

This replaces `GET /api/auth/admin/audit-log`, which served `_serverauth` only, read the whole log for every page, and is gone (`404`). Its `userId`, `offset` and `total` and its entries' `userEmail` have no successor: page by `cursor`, and resolve ids with [the principal list](#principal-list)'s `id=`.

<a id="stored-keys"></a>

#### Stored keys

`POST /api/auth/{authDatabase}/principals/{name}/keys`

Asks `manage` on the principal and coverage of its whole policy. Body `{ "name"?, "expiresAt"? }`. `201` `{ "key", "id", "principal", "name", "createdAt", "expiresAt" }`, `Cache-Control: no-store`. The key is in this response once. `anonymous` is `400`. A declared principal is `409`. A past `expiresAt` is `400`. Unknown principal is `404`. `manage` on `<auth>/principal/<name>` is asked **before** the principal is looked up, as on every route above: a caller without it gets the same `403 AUTH_POLICY_DENIED` whether or not the principal exists, and only a caller with it sees the `404`. A key for the caller's **own** principal, when that principal has an active MFA factor, needs a session that completed MFA (`aal2`): an `aal1` session (a password-only or OIDC sign-in) is `403 AUTH_MFA_STEP_UP_REQUIRED`, and nothing is minted. Verify an MFA challenge (`POST /api/databases/{db}/auth/mfa/challenge`, then `…/mfa/verify`) and retry with the `aal2` token. A limited key that such a session minted (`POST /api/auth/keys`) carries no `aal` and is refused the same way. A principal with no factor, a stored key (or a limited key minted by one) minting for its own principal, and every caller acting on another principal are unchanged; `_serverauth` principals hold no factor. Released servers (0.16.0 –) minted the key.

The declaration records `{ "id": "aouda_exampleexampleex", "sha256": "<64 hex>" }`, never the key.

<a id="limited-keys"></a>

#### Limited keys

`POST /api/auth/keys`

Any authenticated principal, on itself. Body:

```json
{ "name": "one-call", "expiresIn": "PT2H", "limit": { "statements": [ { "actions": ["read"], "resources": ["shop/table/orders"] } ] } }
```

`expiresIn` is required, at most `Aouda:Auth:LimitedKeys:MaxLifetime` (default `PT24H`) and not longer than the parent has left. The chain is at most 4 limited keys deep. `201` `{ "key", "id", "principal", "expiresAt", "limit", "parent" }`. `parent` is the key presented or `session:<sid>`. The effective policy is the principal's policy intersected with the limit and every ancestor's limit, on every request and every row.

<a id="revoke"></a>

#### Revoke

`POST /api/auth/{authDatabase}/credentials/{id}/revoke`

`manage` on the owner and coverage, or the caller's own credential. `200` `{ "id", "principal", "revokedAt", "warnings" }`. A derived key's warning names the next version to declare. An id that is not shaped like an id is `400` and is not echoed. An id that no credential of the auth database has is `404 NOT_FOUND`. A caller without `manage` on the owner (and not revoking its own credential) gets that same `404`, not a `403`: the refusal would name the owner and tell that the id is live. A caller with `manage` that does not cover the owner's policy is `403 AUTH_POLICY_DENIED`.

Open sockets end as [Revocation](../auth/credentials.md#revocation) describes: on this node, when the revoke answers; elsewhere, within one heartbeat (default 20 seconds).

<a id="oidc-exchange"></a>

#### OIDC exchange

`POST /api/auth/oidc/token` on both listeners, rate-limited as a sign-in. No credential. Body `{ "token": "<the issuer's JWT>" }`. `200` `{ "accessToken", "expiresAt", "principal" }`. The session lasts until the token's `exp`, at most one hour, and has no refresh token. Every refusal is `401` with a fixed message that does not quote the token. A trust that matches two principals is refused. A token that no named trust matches and a `signup.oidc` entry does signs up, or finds, the principal of its issuer and subject.

#### Token verification: discovery and keys

An application auth database publishes what a service needs to verify its session tokens. Both routes need no credential and answer
on both listeners; a database that does not exist or has no application auth is `404 DATABASE_NOT_FOUND`.

| Method | Path | Answer |
|---|---|---|
| `GET` | `/api/databases/{db}/auth/.well-known/openid-configuration` | `200` the OIDC discovery document: `issuer` (`{base}/api/databases/{authDb}` — the auth database's, for a linked database), `jwks_uri`, `token_endpoint`, `revocation_endpoint`, `registration_endpoint` and the `*_supported` lists |
| `GET` | `/api/databases/{db}/auth/.well-known/jwks.json` | `200` `{ "keys": [ … ] }`, the public keys that sign the database's tokens |

The discovery document sits one segment deeper than the OIDC convention (`…/auth/.well-known/…`, not `{issuer}/.well-known/…`): a
verifier that derives the metadata address from the issuer finds nothing, so set it explicitly (in ASP.NET Core, `MetadataAddress`).

<a id="sessions"></a>

#### Sessions

| Method | Path | Body | Result |
|---|---|---|---|
| `POST` | `/api/databases/{db}/auth/signup` | `{ "email", "password" }` | Creates a `source: signup` principal. Closed: `403 AUTH_SIGNUP_DISABLED`. |
| `POST` | `/api/databases/{db}/auth/signin` | `{ "email", "password", "databases"? }` | A token pair. Omitted `databases` means the session has no database limit. |
| `POST` | `/api/auth/signin` | `{ "email", "password", "deviceInfo"? }` | A token pair for a `_serverauth` principal; the body has no `databases` (see the allowance below). |
| `POST` | `…/auth/refresh` | the refresh token | A new pair at the same `aal`. |
| `POST` | `…/auth/signout` | | Revokes the session. Idempotent: repeating it with the same token answers `200` again. |
| `PATCH` | `/api/auth/me`, `/api/databases/{db}/auth/me` | `{ "displayName" }` | The caller's own display name. `200` `{ "ok": true }`; `401` without a session, `404` when the principal is gone. |
| `GET` | `/api/databases/{db}/auth/mfa/factors` | | The caller's own MFA factors: `200` `{ "factors": [ { "id", "type", "maskedPhone", "status", "createdAt" } ] }`. |
| `GET` | `/api/auth/setup/status` | | No credential. `200` `{ "setupMode", "serverAuthConfigured", "adminBootstrapRequired", "allowedActions", "nextStep" }`: in setup mode `allowedActions` is `["postSetup"]` and `nextStep` `POST /api/auth/setup`; otherwise `["signin", "createDatabases", "createServerAdminKeys"]` and `POST /api/auth/signin`. |

A session token carries `iss`, `sub` (the principal id), `email`, `sid`, `aal`, `exp`, `iat`, `jti`, and `aud` from its limit. An omitted `databases` on sign-in (no limit) is `aud: ["*"]` — not the auth database name. The library may also write `nbf`. It does not carry a role list or a permission list.

A password change (`PUT …/auth/password`) that answers `503` or `409` changed nothing: the old password still signs in. So does a redeem of a reset or invite code (`POST /api/databases/{db}/auth/reset-password`, `POST /api/auth/reset-password`) and an administrator's `PUT /api/auth/{authDatabase}/principals/{name}/password`: refused after it wrote the new password (its credential row, or ending the principal's sessions), it puts the previous one back, the code stays usable, and the retry sets the password and ends the sessions. An administrator's `DELETE /api/auth/{authDatabase}/principals/{name}/sessions/{id}` ends a session by its id whether or not it still has a row (`204`); `404` when neither a session row nor a refresh family has that id, or it is not that principal's.

Password reset and MFA stay on the routes in [Setup and flows](../auth/setup.md). The admin path segment `users/{id}` takes the principal's id.

An access token lives 15 minutes and a refresh token 30 days. The server has no setting for either; `expiresIn` in a sign-in or refresh answer is the access token's life in seconds (`900`). `POST …/auth/refresh` takes `{ "refreshToken" }` (`400 INVALID_REQUEST` when it is missing) and rotates it: the old one is spent. A refresh token that is spent, expired or revoked is `401 AUTH_REFRESH_TOKEN_INVALID`.

<a id="sessions-are-devices"></a>

#### Sessions are devices (**NativeClients, 0.4.0**)

A **session** is one sign-in on one device. Its refresh tokens are one family, and every access token minted in it carries the family's id as `sid`. A refresh updates the session's `lastSeenAt`, `ipAddress` and `userAgent` and does not make a new session, so a principal with a laptop and a phone has two.

Sign-up, sign-in, MFA verify and the native `token` call take an optional `deviceInfo`: the client's own description of the device, at most 512 UTF-8 bytes, stored as given and never trusted. More is `400 AUTH_DEVICE_INFO_TOO_LONG` and nothing is minted. `userAgent` (cut to 512 characters) and `ipAddress` are what the server saw.

| Method | Path | Body | Result |
|---|---|---|---|
| `GET` | `/api/databases/{db}/auth/sessions`, `/api/auth/sessions` | | `200` `{ "sessions": [ { "id", "deviceInfo", "userAgent", "ipAddress", "createdAt", "lastSeenAt", "aal", "current" } ] }`, the most recently used first. `id` is the `sid`; `current` is true for the session of the token presented. |
| `DELETE` | `…/auth/sessions/{id}` | | `204`: that session is ended, another device signed out. A session that is not the caller's, or no session: `404 AUTH_SESSION_NOT_FOUND`. |
| `POST` | `…/auth/signout` | `{ "scope"? }` | `200` `{ "ok": true, "scope": "local" }`. `scope` is `local` (the default: this session), `others` (every other session of the principal; this one stays) or `global` (all of them), compared without regard to case. Any other value is `400 INVALID_REQUEST`. |

These routes act on the caller's own session: the bearer is the session's access token. `…` is `/api/databases/{db}/auth` for an application auth database and `/api/auth` for `_serverauth`.

**What ends a session.** Ending a session revokes its refresh family and refuses every access token it issued, on the next request: `401 AUTH_CREDENTIAL_REVOKED`, remedy `none`. Its refresh token is `401 AUTH_REFRESH_TOKEN_INVALID`. A session ends when:

- it signs out, or the principal signs out of another device (`DELETE …/auth/sessions/{id}`) or with `others` or `global`;
- an administrator ends it, in any auth database: `DELETE /api/auth/{authDatabase}/principals/{name}/sessions/{id}` (`204`; `404 AUTH_SESSION_NOT_FOUND` when neither a session row nor a refresh family has that id, or it is another principal's), or every session of the principal with `DELETE /api/auth/{authDatabase}/principals/{name}/sessions` (`204`). `GET …/principals/{name}/sessions` lists them. Each asks `manage` on `<auth>/principal/<name>`, and ending a session also needs coverage of that principal's whole policy: [Sessions of a principal](#principal-sessions). The old `_serverauth`-only `/api/auth/admin/sessions…` routes are gone;
- a spent refresh token is presented again. It is read as stolen: the whole session ends, the access token it last issued included. A client keeps the refresh token each refresh returns, not the one it first stored;
- the principal's password is changed (`PUT …/auth/password`), reset (`…/auth/reset-password`) or set by an administrator (`PUT /api/auth/{authDatabase}/principals/{name}/password`): every session of the principal ends. A change that answers `503` or `409` changed nothing;
- an administrator removes one of the principal's MFA factors (`DELETE /api/auth/{authDatabase}/principals/{name}/mfa/factors/{factorId}`): every session ends, the stepped-up ones that factor made included;
- the principal is disabled or deleted.

An open WebSocket or long-poll session is held to the same rule: [Realtime: a revoked or expired credential](#realtime-revoked-credential).

> **Signing out is per device.** A client that signs a principal out everywhere sends `{ "scope": "global" }`.

<a id="the-token-allowance"></a>

#### The token allowance (**BL-1018, 0.9.0**; a limit since **BL-1464, 0.16.0**)

Every application session token, its refresh family and every native sign-in code carry an **allowance**: the databases the session may open, at most 64, or no limit. It is the session's *limit* in the sense of [limited keys](#limited-keys): a narrowing, never a grant. What the session may do inside an allowed database is still the principal's statements.

- **On the token.** `aud` is the allowance, always a JSON array: `["shop", "reports"]`, or `["*"]` when there is no limit. `iss` is the **auth database's** URL, `{base}/api/databases/{authDb}`, whichever database's path minted or refreshed the token. `{base}` is `Aouda:BaseUrl` when it is set, else the scheme and host of the request.
- **Sign-in and password reset.** `databases` is optional. Omitted, the session has **no limit**: nothing is derived from roles, and the principal's statements alone decide. Given, it is the allowance: each name must be the auth database itself or a database linked to it, compared without regard to case and written in the registry's spelling, with duplicates removed. A name the auth database does not govern (it does not exist, or is linked elsewhere) is `400 INVALID_REQUEST`; so is an empty array, a blank name, and more than 64 names. Nothing is dropped silently and nothing is minted. The names are checked after the password is verified, so the refusal says nothing about an account to a caller who has not proved it, and a reset's checks run before its code is spent, so a corrected retry still works.
- **Sign-up.** The session's allowance is the database signed up on, and only that one. A `databases` member is not read.
- **`_serverauth`.** `POST /api/auth/signin` takes `email`, `password` and `deviceInfo`, and no `databases`. Its tokens carry no allowance, and keep the issuer `aouda` and the auth database's name as audience.
- **Refresh** keeps the family's allowance. A refresh at a database outside it (the auth database itself is always inside) is refused before the refresh token is spent, so the same token still refreshes where it belongs.
- **MFA verify** keeps the session's allowance and never widens it. The `aal2` session replaces the one verified from: the same device, its `deviceInfo` kept unless the request gives one.
- **Native sign-in.** `authorize` stores the caller's allowance on the code, or the part of it `databases` names. See [Native sign-in](#native-sign-in-through-the-browser).
- **A database outside the allowance** is `403 AUTH_POLICY_DENIED` with `remedy` `{ "kind": "none", "reason": "credential-limit" }`: granting the principal more would not help. Sign in again naming the database. The same on a refresh, on a code redeemed outside its allowance, and on the WebSocket handshake and `re_auth`. `AUTH_DATABASE_NOT_IN_ALLOWANCE` is not produced.
- **Unlinking** a database from its auth database takes it out of every allowance that names it: the session no longer opens it. Stored allowances are not rewritten. A database linked later is in no existing allowance: sign in again to reach it.

One sign-in that covers several applications is the allowance doing its job: name the databases in `databases`, or leave it out for no limit.

<a id="rate-limits"></a>

#### Rate limits on the auth routes

Two limits per client IP address, each a sliding window of one minute in four segments. They count the client address the server sees (behind a proxy that is `X-Forwarded-For` only when `Aouda:ForwardedHeaders` trusts it: [reverse proxy](../deployment/reverse-proxy.md)), and are fixed: there is no setting. Calls with no address share one count.

| Limit | Per IP and minute | Routes |
|---|---|---|
| Sign-up | 5 | `POST /api/databases/{db}/auth/signup` |
| Sign-in | 20 | `POST /api/databases/{db}/auth/signin`, `POST /api/auth/signin`, `POST /api/auth/reset-password`, and on `/api/databases/{db}/auth` only (`_serverauth` has none of these) `POST …/request-password-reset`, `POST …/reset-password`, `POST …/authorize`, `POST …/token`; `POST /api/auth/oidc/token` |

Over the limit: `429 AUTH_RATE_LIMITED` with `Retry-After` in whole seconds (at least 1):

```json
{ "error": "AUTH_RATE_LIMITED", "message": "Too many requests. Please slow down.", "suggestion": "Retry after 12 seconds.", "requestId": "00000000000000000000000000000000" }
```

A client waits `Retry-After` and then tries again; the official SDKs do. The body has no `remedy`. Refresh, sign-out, MFA and the other auth routes are not in these two limits. Two other limits sit beside them:

- **Account lockout.** Ten wrong passwords for one account (counted until its next successful sign-in) lock it for 15 minutes. A sign-in on a locked account, the right password included, is `423 AUTH_ACCOUNT_LOCKED` with `Retry-After` set to the seconds left. The numbers are fixed.
- **The failed-sign-in ceiling** (optional, off by default): `Aouda:Auth:FailedSigninCeiling` with `Enabled` (`false`), `PermitLimit` (`100`) and `WindowSeconds` (`300`). Failed sign-ins on one auth database are counted in a sliding window per process; a successful sign-in does not count. When the ceiling is over, every sign-in on that auth database is `429 AUTH_RATE_LIMITED` with `Retry-After`, including one with the right password, until the window drains. It is checked before the password is hashed, so a tripped ceiling cannot be used to lock accounts. The first trip writes one audit row, `signin_ceiling_tripped`. It covers `POST …/auth/signin` and `POST /api/auth/signin` only. N server processes mean N times the ceiling.

The data plane has a quota of its own per identity, `429 IDENTITY_QUOTA_EXCEEDED` ([defaults](../guides/defaults-reference.md)).

<a id="native-sign-in-through-the-browser"></a>

#### Native sign-in through the browser (**NativeClients, 0.4.0**)

A native app (a desktop app, a phone app) signs a principal in by handing off to the browser, where the application's own web front is already signed in, MFA included, and comes back with a session of its own. Aouda serves no login page and no consent screen: the web front asks. The flow is [Native apps](../auth/setup.md#native-apps-sign-in-through-the-browser); the routes are these. `{db}` is a database the auth database governs, or the auth database.

| Method | Path | Credential | Asks |
|---|---|---|---|
| `POST` | `/api/databases/{db}/auth/admin/native-clients` | a key or session of a principal | `manage` on `{db}` |
| `GET` | `/api/databases/{db}/auth/admin/native-clients` | the same | the same |
| `DELETE` | `/api/databases/{db}/auth/admin/native-clients/{id}` | the same | the same |
| `POST` | `/api/databases/{db}/auth/authorize` | the signed-in principal's session token | nothing more: it acts on that session |
| `POST` | `/api/databases/{db}/auth/token` | none | nothing |

The admin routes are on the admin listener only; `authorize` and `token` are on both.

**Register a client** (once). `POST …/auth/admin/native-clients` with `{ "name", "redirectUris" }`. `201`:

```json
{ "id": "7c1e4f9a-2b0d-4c58-9a4e-1f2d3c4b5a69", "name": "MyApp desktop", "redirectUris": ["http://127.0.0.1/callback", "com.example.myapp:/oauth"], "createdAt": "2026-11-27T09:30:00Z" }
```

`GET` answers `{ "clients": [ … ] }`, oldest first. `DELETE` answers `204`, or `404 AUTH_NATIVE_CLIENT_UNKNOWN`; the codes it had issued stop redeeming. A blank `name` is `400 INVALID_REQUEST`; no redirect URI, or one that cannot be registered, is `400 AUTH_REDIRECT_URI_INVALID`. A redirect URI is one of:

- a **loopback** URL, `http://127.0.0.1/path` or `http://[::1]/path` (RFC 8252 §7.3), registered **without a port** and in exactly that written form: any port matches at `authorize` and `token`, the path and query exactly. `localhost`, `127.1`, `0x7f000001`, an empty port, `..` or an escaped character in the path are refused;
- a **private-use scheme** in reverse-DNS form, one with a dot: `com.example.myapp:/oauth` (RFC 8252 §7.1), matched exactly;
- a claimed **`https`** link with a host (RFC 8252 §7.2), matched exactly.

No fragment, no `*`, no user information, no other `http`. Duplicates are stored once.

**Step 1: `POST …/auth/authorize`**, from the web front, with `Authorization: Bearer <the principal's session token>`. Body:

```json
{
  "clientId": "7c1e4f9a-2b0d-4c58-9a4e-1f2d3c4b5a69",
  "redirectUri": "http://127.0.0.1:53114/callback",
  "codeChallenge": "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM",
  "codeChallengeMethod": "S256",
  "state": "opaque",
  "databases": ["shop"]
}
```

`codeChallenge` is the base64url of the SHA-256 of the app's `codeVerifier`: exactly 43 characters. `codeChallengeMethod` is `S256` and only `S256`. `state` (at most 512 characters) is echoed back. `databases` narrows the code's allowance to part of the session's own (a name outside it, an empty array or a blank name is `400 INVALID_REQUEST`); omitted, the code carries the whole of it. `200`:

```json
{ "code": "…43 characters…", "state": "opaque", "redirectTo": "http://127.0.0.1:53114/callback?code=…&state=opaque", "expiresIn": 60, "aal": "aal2" }
```

The code is 32 random bytes in base64url, single use, valid for **60 seconds**, kept only as its SHA-256, and carries the web session's `aal`, never more. The caller sends the browser to `redirectTo` (`redirectUri` with `code` and `state`, `&` when it already has a query).

**Step 2: `POST …/auth/token`**, from the native app. Body `{ "grantType": "authorization_code", "code", "codeVerifier", "clientId", "redirectUri", "deviceInfo"? }`, with `codeVerifier` 43 to 128 characters of `A-Z a-z 0-9 - . _ ~`, and `clientId` and `redirectUri` exactly as at `authorize`. The answer is the sign-in answer, a **new session** at the code's `aal`, listed under the principal's devices:

```json
{ "user": { "id": "…", "email": "ann@example.com" }, "accessToken": "eyJ…", "refreshToken": "…", "expiresIn": 900, "aal": "aal2" }
```

The code is consumed first, in one atomic update, before anything else is checked. A wrong verifier, client or redirect URI, or an expired code, therefore each spend it: start again. A second redemption of one code is treated as theft: it is refused `AUTH_CODE_REUSED` and the session the first redemption opened is ended. A refusal after the consume for capacity (`503`) puts the code back, so the retry the `503` asks for works. A code lives on as a row for 10 minutes so that a reuse is recognised.

| Code | Status | Where | Meaning |
|---|---|---|---|
| `AUTH_NATIVE_CLIENT_UNKNOWN` | 400 (`404` on `DELETE`) | all three | No client with that `clientId` (or none given); at `token`, also a client removed after the code was issued |
| `AUTH_REDIRECT_URI_INVALID` | 400 | register | Not a loopback, reverse-DNS scheme or `https` URI, or none given |
| `AUTH_REDIRECT_URI_NOT_REGISTERED` | 400 | `authorize` | `redirectUri` is not one of the client's |
| `AUTH_PKCE_METHOD_UNSUPPORTED` | 400 | `authorize` | `codeChallengeMethod` is not `S256` |
| `AUTH_PKCE_CHALLENGE_INVALID` | 400 | `authorize` | `codeChallenge` is not 43 base64url characters |
| `AUTH_UNSUPPORTED_GRANT_TYPE` | 400 | `token` | `grantType` is not `authorization_code` |
| `AUTH_CODE_INVALID` | 400 | `token` | `code` is missing or unknown, the session that issued it has ended, or its principal no longer exists |
| `AUTH_CODE_EXPIRED` | 400 | `token` | The code is older than 60 seconds |
| `AUTH_CODE_REUSED` | 400 | `token` | The code was already redeemed; the session that redemption opened is ended |
| `AUTH_REDIRECT_URI_MISMATCH` | 400 | `token` | `clientId` or `redirectUri` differs from the code's. The code is spent |
| `AUTH_PKCE_VERIFIER_INVALID` | 400 | `token` | `codeVerifier` does not answer the code's challenge. The code is spent |
| `AUTH_POLICY_DENIED` | 403 | `token` | The code's allowance does not include the database `token` was called on, remedy `none`, `reason: credential-limit`. The code is spent |
| `AUTH_ACCOUNT_DISABLED` | 423 | `token` | The principal was disabled |
| `AUTH_DEVICE_INFO_TOO_LONG` | 400 | `token` | `deviceInfo` is over 512 UTF-8 bytes |
| `AUTH_RATE_LIMITED` | 429 | `authorize`, `token` | [The sign-in limit](#rate-limits) |

All of these carry `{ "error", "message", "requestId" }`, except `AUTH_POLICY_DENIED`, which is the [envelope](#auth-error-envelope). A session token that `authorize` cannot read is the credential's own `401`.

⚠️ **The web front must ask before it calls `authorize`.** Aouda shows no consent screen. A page that calls it as soon as it loads hands a session, at `aal2` if the principal did MFA, to whatever app opened it with its own challenge, and on a phone another app can register the same private-use scheme (RFC 8252 §8.6). A claimed `https` link reaches only the app that owns it.

<a id="auth-error-envelope"></a>

#### The auth error envelope

Every code in this table uses one body. Null members are omitted. `suggestion`, `detail` and `details` are not written.

```json
{
  "error": "AUTH_POLICY_DENIED",
  "message": "auth/rates-feeder may not write rates/table/DepositQuote.",
  "requestId": "00000000000000000000000000000000",
  "remedy": {
    "kind": "grant",
    "principal": "auth/rates-feeder",
    "statement": { "actions": ["write"], "resources": ["rates/table/DepositQuote"] },
    "owner": "declaration"
  }
}
```

| Status | Code | When | `remedy.kind` |
|---|---|---|---|
| 401 | `AUTH_CREDENTIAL_MISSING` | No credential. The data plane omits `remedy`. | `sign-in` |
| 401 | `AUTH_KEY_MALFORMED` | Not a key: `shape`, `checksum`, or `retired-format`. | `fix-key` |
| 401 | `AUTH_CREDENTIAL_INVALID` | Unknown id, secret mismatch, bad session signature, issuer or audience. | `fix-key` |
| 401 | `AUTH_CREDENTIAL_EXPIRED` | Key or session past `exp`. | `renew` |
| 401 | `AUTH_CREDENTIAL_REVOKED` | Revoked, disabled, ended parent, signed out. | `none` |
| 403 | `AUTH_WRONG_AUTH_DATABASE` | Credential is valid and governs a different database. | `use-credential-of` |
| 403 | `AUTH_POLICY_DENIED` | The statements do not allow it. | `grant` |
| 403 | `AUTH_POLICY_DENIED` | The statements allow it and the credential's limit does not. | `none`, `reason: credential-limit` |
| 403 | `AUTH_ROW_DENIED` | A written row the `where` does not admit. | `grant` or `none` |
| 403 | `AUTH_EMBARGO_UNSUPPORTED` | The surface cannot honour `embargoSeconds`. | `none` |
| 403 | `AUTH_TABLE_READ_ONLY` | A data route asked to write a table of an auth database (or run a named mutation of one). Every caller. See [Auth databases' tables](../auth/authorization.md#auth-databases-tables). Also any write, named mutation or `manage` of `_settings` ([Internal databases](../auth/authorization.md#internal-databases)). | `none` |
| 403 | `AUTH_TABLE_SECRET` | A data route asked to read an auth table that holds a secret column (or run a named query of an auth database). Every caller. Also any read of `_settings`. | `none` |
| 400 | `AUTH_PUBLIC_UNRESTRICTED` | Public reach refused the policy write. | `add-where` or `none` |

A `403` is logged once at Information with the code, the principal, the action, the resource and the remedy. Values in a `where` are not logged. A string shaped like a key is logged as `<redacted>`.

On the data plane, a named artifact the caller may not `execute` is `404` `NAMED_QUERY_NOT_FOUND` or `NAMED_MUTATION_NOT_FOUND`. That `404` is logged as the refusal.

<a id="audit"></a>

#### Audit: `unconditional_access`

A statement with no `where` on a table that another statement restricts writes an audit row of kind `unconditional_access` when it is used. The detail names the principal, the action and the resource. It is a record of a wide statement, not a second grant.

<a id="row-rules-on-data-routes"></a>

#### Row rules on data routes

A `read` is filtered by the caller's `read` statements. A row the `where` does not admit is absent from the response. It is not a `403`.

A `write` or `delete` of a row the `write` statement's `where` does not admit is `403 AUTH_ROW_DENIED`. An update's scope is that `where` alone. `returning` includes only rows the caller's `read` admits.

`embargoSeconds` applies to `read` and `execute`. It does not refuse a write.

`set-identity` is its own action. No other action implies it.

<a id="get-apiadmindeclaration"></a>

#### The declaration view and its export

(**BL-1463, 0.16.0**) Two reads, `manage` on `server` (an operator), on the admin listener,
answered `Cache-Control: no-store`; neither writes anything, takes the reload's gate or is rate limited:

| Method | Path | Result |
|--------|------|--------|
| GET | `/api/admin/declaration` | The declaration the server runs on: `source` (`file`, `code` for databases an embedding host set in code, `none`), `file`, `overlay`, `environment`, `planHash` (the same as `aouda plan` prints for the same files), `declaration` (the canonical document the plan hash is the hash of: a credential by its public id, a password seed only as set, never a key, hash, root or secret), `databases` (`name`, `kind`, `authDatabase`, `declaresSchema`, `pointer`), and `last` — the last start or reload: `origin` (`start` or `reload`), `at`, `outcome`, `applied` (a boolean), `failedStep` (`{ "step", "entry" }` for a reload that stopped part-way — it wrote its earlier steps, so `applied` is `true` — and `null` for a whole reload and for the start; as on `GET /api/admin/reload`), `summary`, and every `finding` in the plan's shape |
| GET | `/api/admin/declaration/export` | The server's state as declaration text: `{ "declaration": "<aouda.json>", "schemaFiles": { "schema/<db>.aouda.schema.json": "<text>" }, "origins": { "<pointer>": "declared" \| "runtime" }, "notes": [ { "code", "pointer", "message" } ] }` |

`last` moves only when the declaration does: a reload that writes replaces it (and `declaration` and `planHash`); a dry run, a reload
refused for an error and a reload on a node that does not accept writes leave it as it was. At start it holds the offline plan's
findings and those of the start's own check of the access section (a runtime override of a declared principal,
`DECLARED_OBJECT_OVERRIDDEN`, is there).

The export is **everything the server has**, declared and runtime: every database (its `kind`, `authDatabase` and each per-database
field that differs from its default), each data database's live schema (tables, named queries and mutations, materialized queries) as a
schema file, and per auth database its `signup`, roles and principals with their credentials — a stored key as `{ "id", "sha256" }`, a
derived key as `{ "derivedKey": { "version" } }`, an OIDC trust as is — the server auth database's as `server`, and the running
declaration's `keyRoot` by reference (a variable name or a path). `origins` says which object the running declaration already declares.
**The stored keys' `sha256` are the only secret-class values in the answer** (a SHA-256 of a 256-bit key is no key, and the file needs
them); each export is recorded as one `declaration_exported` audit row with counts only, so a node that does not accept writes (a secondary) answers `503 READ_ONLY`: export from the primary. Never exported, each named in `notes`: a password,
its hash or a seed reference (`EXPORT_PASSWORDS_OMITTED`), a revoked key (`EXPORT_REVOKED_KEYS_OMITTED`), a limited key
(`EXPORT_LIMITED_KEYS_OMITTED`), a key with an expiry — the file's keys have none, so it would outlive it (`EXPORT_EXPIRING_KEYS_OMITTED`),
a principal that signed itself up (`EXPORT_SIGNUP_PRINCIPALS_OMITTED`), a session, and the key root (`EXPORT_KEY_ROOT_NEEDED` when a
derived key needs a `keyRoot` the running declaration does not name). Written to a directory and planned against the same server
(`aouda plan --server`), the databases, schemas and declared objects have no changes; a principal or role created at runtime is
`PRINCIPAL_RUNTIME_CONFLICT` / `ROLE_RUNTIME_CONFLICT` there, because a declaration never adopts a runtime object of the same name
(`EXPORT_RUNTIME_NOT_ADOPTED` says so): start a new server from the files, or delete the runtime objects and reload.

#### One writer per declared object

(**BL-1463, 0.16.0**) What the declaration file declares is changed by changing the file and
running `aouda reload` — not through the API. A call that would change a declared object is refused **`409 DECLARED_IN_CONFIGURATION`**
before anything is written, with the message *"{Kind} '{name}' is declared in {file} at {pointer}; change the declaration, then run
`aouda reload`."* (the name as the server spells it, the file and the JSON pointer of the member; the code is in `code` on the data and
admin routes and in `error` on the `/api/auth/...` routes; there is no `remedy` object):

| Declared object | Refused | Still allowed |
|---|---|---|
| A database the file declares | `DELETE /api/databases/{db}`; `POST /api/databases` with its name (in any case) | quarantine, unquarantine, backup, restore; rows |
| The schema of a database whose declaration names a `schema` | `POST .../schema/apply` (unless `options.dryRun: true`), every table, column, edge-table and materialized-query create, change or drop, `POST .../branches/{name}/merge` with `execute: true`, and a row insert into a missing table that `Aouda:Schema:InferenceMode = Extend` would create | a dry-run apply, `schema/diff`, `schema/seed`, a merge plan, row writes, truncate, `:refresh` |
| A declared principal (and `anonymous`, when the file declares it) | any member but `disabled` (statements, roles, attributes, description, a rename), its deletion, a key minted or an OIDC trust added for it, deleting one of its declared credentials | `disabled` on its own (the emergency action; clearing it is refused when the file itself declares `"disabled": true`), revoking a credential (`POST .../credentials/{id}/revoke`), a limited key it mints, a person's own password change (a declared password is a seed) |
| A declared role | its change, rename and deletion; creating its name | giving it to a runtime principal |
| The `signup` setting the file declares | `PUT /api/auth/{authDatabase}/signup` | — |

A caller that may not change the object gets `403` first and never learns that it is declared; on a declared object the `409` comes
before the body is judged. A database an embedding host declares in code (an in-process test server, the dev server) is not declared in
a file and keeps every route. The emergency actions are reported as `DECLARED_OBJECT_OVERRIDDEN` at every start and reload while the
file disagrees.

<a id="post-apiadminreload"></a>

#### Reload: `POST /api/admin/reload` and `GET /api/admin/reload` (**BL-1427, 0.14.0**)

`POST /api/admin/reload` re-reads the server's declaration and converges it without a restart. It asks `manage` on `server` (an operator), on the admin listener only; the dry run and the `GET` ask the same. `aouda reload` is the command ([CLI reference](cli.md#reload)). What a reload applies and what takes a restart is [one table](../guides/server-configuration.md#reload-or-restart); the declaration it reads is [the file](declaration.md), from the path the process started with.

A reload runs in two phases. **Phase 1** reads the declaration and validates it exactly as `aouda start` does, then checks it against the running server (the plan of [`aouda plan`](../guides/plan.md), finding codes in [Declaration finding codes](plan-codes.md)). A finding of severity `error` stops here: nothing was changed. **Phase 2** converges, in the start's order and one step at a time: `databases` (declared databases are created, and linked to their auth database), `schema` (each declared schema file, never destructively) and `roles` (the access section: roles, `signup`, principals and `anonymous`, removals last; **BL-1464, 0.16.0**). A setting a reload cannot apply is listed under `restartRequired` and the rest proceeds.

| Method | Path | Result |
|---|---|---|
| `POST` | `/api/admin/reload` | `200` applied, or there was nothing to change. `422 RELOAD_REFUSED`: the declaration has an `error` finding and nothing was changed. `207 RELOAD_PARTIAL`: a step failed part-way. |
| `POST` | `/api/admin/reload?dryRun=true` | The same plan, and nothing is written: not a row, not an audit row. |
| `POST` | `/api/admin/reload?dryRun=true` with a body | The plan of a **posted** declaration, a candidate (below), instead of the server's files. Nothing is written. `200`, or `422 RELOAD_REFUSED` with the findings. |
| `GET` | `/api/admin/reload` | `{ "last": null }`, or the last reload that ran since the process started (below). |

**Parameters and order.** `dryRun` without a body is `true` or `false`, in any case; any other value, or the parameter twice, is `400 INVALID_REQUEST`. With a body it is exactly `true`; otherwise the answer is `400 RELOAD_CANDIDATE_NOT_APPLIED` (**BL-1463, 0.14.0**) and the body is not read. A body must be `Content-Type: application/json` (`400 INVALID_REQUEST` otherwise). The checks run in this order, each only when the ones before it passed: the credential, whether there is a body, `dryRun`, the content type, the body (read before the reconcile gate is taken, so a slow body never holds it).

**One at a time, taking turns** (**0.16.0**). A reload or dry run that finds another reload running, or a restore reconciling, waits for it, up to 120 seconds, and then runs. Only a wait that outlasts the 120 seconds is `409 RELOAD_IN_PROGRESS` with `Retry-After: 120`. There is **no rate limit**: two calls in a row are ordinary use (up to 0.15 a reload was limited to one per 5 s and a dry run to one per 1 s, `429 RELOAD_RATE_LIMITED`; that code is gone). A reload that has started applying finishes its step whoever hangs up, and is stopped at 120 seconds (`207`). Before the server is ready, every route but the probes is `503` with `Retry-After: 5` and the body `{ "error": "Server is starting up, please retry.", "code": "SERVER_STARTING" }` ([the start window](../guides/upgrading.md)).

**The answer** is the plan of `aouda plan` with `target.kind` `"self"`, `changes` filled, and the reload's own members. It names entries, kinds and fingerprints, never a key, a hash, a password or a secret file's content:

```json
{
  "format": "aouda-plan/1",
  "aoudaVersion": "0.17.1",
  "declaration": { "file": "/etc/aouda/aouda.json", "environment": null, "overlay": null, "schemaFiles": 1, "planHash": "sha256:…" },
  "target": { "kind": "self" },
  "outcome": "changes",
  "summary": { "errors": 0, "warnings": 0, "info": 0, "changes": 2 },
  "stages": [ { "name": "read", "status": "passed", "errors": 0, "warnings": 0 } ],
  "findings": [],
  "changes": {
    "databases": { "created": [], "linked": [], "orphaned": [] },
    "bootstrap": null,
    "schema": [ { "database": "shop", "file": "/etc/aouda/shop.aouda.schema.json", "changes": [ { "type": "AddColumn", "table": "orders", "column": "note" } ], "summary": "1 change", "refusedDestructive": [] } ],
    "roles": { "created": [], "updated": [], "removed": [] },
    "principals": { "created": [ { "authDatabase": "auth", "principal": "checkout" } ], "updated": [], "removed": [] },
    "signup": [],
    "restartRequired": [ { "setting": "Aouda:Port", "from": "5433", "to": "5434" } ]
  },
  "notChecked": [ "settings outside the Aouda section and the bound server options (Aouda:WebSocket, …): a change to them needs a restart. Kestrel's section is not read by the reload: the framework rebinds it when its file changes, and refuses every connection on a listener it adds" ],
  "dryRun": false,
  "applied": true,
  "valid": true,
  "role": "standalone",
  "writes": "applied",
  "completedSteps": ["databases", "schema", "roles"],
  "failedStep": null,
  "durationMs": 41
}
```

`stages` lists all eight stages in the start's order (`read`, `settings`, `principals`, `databases`, `bootstrap`, `schema`, `roles`, `principalRows`; the example shows one), each `passed`, `warnings`, `failed` or `skipped`; `bootstrap` in `changes` is always `null`. `updated` members of `roles` and `principals` are `{ "authDatabase", "role" | "principal", "members": [ … ] }`, the member names that change and never a statement's text. `outcome` is `clean`, `changes` or `errors`.

- `dryRun` is `true` for a dry run. `applied` is a boolean on every route that carries it: `true` when the reload wrote (a reload that stopped part-way wrote its earlier steps: `applied` is `true`, and `207`, `failedStep` and `reload_failed` say it stopped; it was the string `"partial"`), `false` for a dry run, a refusal and a call that changed nothing. `valid` is `false` only on `422`.
- `role` is this node's role in lower case (`standalone`, `primary`, `secondary`, `hidden`). `writes` is `applied`, or `skipped` for a dry run, a refusal and **a node that does not accept writes**: such a node validates, takes the declaration's access section and key roots in memory and writes nothing, and `completedSteps` is empty.
- `completedSteps` lists the phase-2 steps done, in order. `failedStep` is `{ "step", "entry", "code", "message", "retry" }` on `207` (`entry` is the database, role or principal named, or `null`) and `null` otherwise. (**Freeze-1, next train**) `code` and `message` say why the step stopped: the first error of a declaration the step refused (for example `SCHEMA_CHANGE_REFUSED` and `Column 'state' not found in 'orders'`, with "(and N more; the server log names them)" when there are more), a capacity or conflict refusal's code and sentence (`MEMORY_BUDGET_EXCEEDED`, `WRITE_CONFLICT`, …), `REQUEST_TIMEOUT` for the reload's deadline, or `INTERNAL_ERROR` with a fixed sentence when the server failed (the server log has the cause; no exception text is sent). `retry` is `true` only when the same reload can succeed later with nothing changed (a capacity refusal, a conflict, the deadline); a refused declaration needs a fix first, and the answer's `message` then says "Fix what it names, then reload." instead of "Reload again.". Before, `failedStep` was `{ "step", "entry" }` and the reason was in the server log only.
- A non-`200` answer that carries a plan also carries `error` (the code), `message` and `requestId`. `409` carries only those three and no plan; so do the `400`s.
- On `207 RELOAD_PARTIAL` the steps in `completedSteps` are applied and `failedStep` is not. `GET /ready` says `reload_failed` ([the probes](#get-ready)) until a reload completes; a refused reload adds none. Every step is idempotent: once what `failedStep` names is fixed (or, when `retry` is `true`, as it is), reload again.
- A reload that is not a dry run writes an audit row, a refused one included, on a node that accepts writes.

**`GET /api/admin/reload`**:

```json
{
  "last": {
    "time": "2026-11-27T09:41:12.5123456+00:00",
    "outcome": "changes",
    "applied": true,
    "planHash": "sha256:…",
    "summary": { "errors": 0, "warnings": 1, "changes": 2 },
    "failedStep": null,
    "callerKeyId": "00000000-0000-0000-0000-000000000000"
  }
}
```

`last` is the last non-dry reload that ran since this process started, refused ones included (a `409` or `503` is not a reload); it is kept in memory only. Here `applied` is a boolean, as on the `POST` answer (it was the string `"true"`, `"false"` or `"partial"`), and `failedStep` is set when the reload stopped part-way. `callerKeyId` is the id of the caller's principal.

**Planning a posted declaration** (**BL-1463, 0.14.0**). `POST /api/admin/reload?dryRun=true` with a JSON body plans that declaration against this server: what [`aouda plan --server`](../guides/plan.md) does. The server runs phase 1 over the body instead of its own files: every offline check under **its own** process settings (named-query limits, `SkipDatabases`, the dev-admin flag, the hosting environment: a body cannot set them), then every check that needs the data directory against a planned view. It writes nothing, takes the same gate, and **opens no path the body names**: paths are labels for the findings' locations. The answer is the plan above with `dryRun: true`. A body is only ever planned, never applied: what a reload applies is the server's own files.

```json
{
  "format": "aouda-candidate/1",
  "declaration": {
    "databases": {
      "auth": { "kind": "auth" },
      "shop": { "kind": "data", "authDatabase": "auth", "schemaFile": "/etc/aouda/shop.aouda.schema.json" }
    },
    "access": { "databases": { "auth": { "signup": { "enabled": false } } } }
  },
  "schemaFiles": { "shop": { "document": { "tables": { "orders": { "columns": { "id": { "type": "Int64", "primaryKey": 1 } } } } } } }
}
```

- `format`, `declaration` and `schemaFiles` are required; `declaration.databases` is required and `declaration.access` is optional. A database entry takes the members of a declared database in camelCase: `kind`, `authDatabase`, `schemaFile`, `schemaAllowDestructive`, `durability`, `maxMemoryShareBytes`, `memoryWeight`, `replicationMode`, `writeConcern`, `writeConcernTimeoutMs` and `onWriteConcernTimeout`. A declared `schemaFile` has its merged document under `schemaFiles.<database>.document`, and a document needs a database that names it. `access` is the declaration's access section as written (`server`, and per auth database `signup`, `roles` and `principals`), read with the file's own grammar: a stored key as its public id and SHA-256, a password seed as the marker `{ "seeded": true }` and nothing else.
- Every member is **case-sensitive** and given once. A member nobody has is `400 INVALID_REQUEST` naming the JSON pointer, never the value; the 0.14 and 0.15 members for the identities file, its keys, the bootstrap key and the first admin are among them: those have no counterpart in the posted access section (**BL-1464, 0.16.0**). Database names are compared without regard to case.
- Limits, fixed: 16 MiB (counted as the body is read: `413 INVALID_REQUEST`), JSON nested at most 64 deep, at most 4096 databases, labels of at most 4096 characters with no control character.
- A schema document the schema reader refuses is a **finding** at its label (`SCHEMA_UNKNOWN_MEMBER`, `SCHEMA_INVALID`; `422`), not a malformed body.
- The body carries no key, no password and no secret file's content. Send it over `https` beyond a private network all the same: the bearer is an operator's key.


#### Route actions

The route table is the action and resource each route asks. A principal is allowed when one of its statements covers that pair. Reads of rows then apply the `where`. The [policy page](../auth/authorization.md#actions) is the meaning of each action.

| Route family | Action | Resource |
|---|---|---|
| A row read: `POST …/query` (rows, count, aggregate, a `nearest` source), a subscription, a graph read | `read` | `<db>/table/<table>` |
| `POST` rows, update, upsert, `rows/batch` | `write` | `<db>/table/<table>` |
| Bulk load, seed, a branch insert, `POST …/edge-tables` | `write` | `<db>/table/*`: a statement naming one table does not cover it |
| List tables, `GET /api/databases/{db}`, schema diff, export and history, list branches, materialized queries and jobs | `read` | `<db>/table/*`: a statement naming one table does not cover it |
| Schema apply, table and column DDL, materialized-query create / drop / refresh, branch create / delete / merge | `manage` | `<db>` |
| `DELETE` rows, truncate (a `delete` with no `where`) | `delete` | `<db>/table/<table>` |
| Named query, including batch slots and subscribe-by-name | `execute` | `<db>/query/<name>` |
| Named mutation | `execute` | `<db>/mutation/<name>` |
| `/admin/*`, `/api/admin/*`, `/api/server/*`, `POST /api/databases` | `manage` | `server` |
| Principals and roles | `manage` | `<auth>/principal/…`, `<auth>/role/…` |
| A column the table stamps from the caller | `set-identity` | the table |

`GET /api/auth/whoami` is `[AuthorizedInHandler]`: it answers for any resolved credential, including one whose policy is empty.

#### A missing database answers 401

On `/api/databases/{db}/…`, a request whose credential is not one the target accepts is `401` — and **a database that does not exist is
one of those cases**, for a key as for any other credential. This is deliberate: a `404` for a missing database and a `401` for
a present one would tell anyone holding any key which database names exist. The response is the same for both and says nothing about the
database (**BL-1585**, documented; the public answer is unchanged).

To tell a bad key from a missing database, use what only the operator can see:

- the server log's `Auth failure` warning for the request now ends with *the database in the path does not exist on this server: not
  created yet, still starting, or misspelt; see /ready* when it is the database (**BL-1585, 0.16.0**); the same line without that
  note means the key;
- `GET /ready` lists `database_pending` (declared in `Aouda:Databases`, not created yet) and `database_not_open` (registered, not
  open) with the database as `subject`, and answers `503` until they are gone;
- `GET /api/databases` with a credential that holds `manage` on `server` lists the databases that exist.

A start-up script should wait for `/ready` to be `200` before it uses a key, and treat a `401` after that as the key.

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
- **Invalid values**: (**Freeze-1, next train**) refused `400 INVALID_REQUEST` before the read, the message naming `readPreference` and the seven values. An absent or empty value is `Primary`. Each value has one spelling, the one in the table above, matched exactly: another case is another value (`secondary` is refused; send `Secondary`); the underscore spellings the server also took (`PRIMARY_PREFERRED`, `SECONDARY_PREFERRED`, `SECONDARY_WITH_MAX_LAG`) are refused like any other. Before, an unknown value was read as `Primary` and served.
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
| Materialized query | (**WorkloadCore, 0.3.0**) A token-bearing read of a materialized query (`POST …/query` naming it — (**MemExact, next train**) its own route `POST …/materialized-queries/{name}/query` is retired — and subscribe) is covered only when the query is **current** for that token by the one rule its status reports as `current`: no lost update, nothing queued or in flight for it or for the queries it is built on, no commit to its source still being routed, and its frontier at or past the token. (**MqConverge, next train**) **Per position**: the query covers `T` when it is `Ready`, has no hole, and its `coveredThrough` is at or past `T` — the conditions above are what raise `coveredThrough`, not conditions of every answer, so once a token is covered it stays covered while no hole opens, though newer commits keep arriving (a hole, or a committed bulk load into a source on its chain whose rows are not yet in the result, makes it covered for no token until it settles). (**MqConverge CT1, next train**) A rebuild does not uncover it either: a query `Rebuilding` over a result it had published (a `:refresh` of a `Ready` query) covers `T` by the same rule, since that result is the one read until the rebuild publishes, and a commit during the rebuild is covered once it does; a first build, or a rebuild of a query in `Error`, covers no token. A `currency: "rebuild"` query is the exception: every commit to its source opens a hole, so under steady writes it is covered for no token except between a rebuild's publish and the next commit. A `:refresh` returns the token to wait for. Before, the frontier alone was compared, so a query that had lost an update, or whose bulk load or routed commit was not yet in its result, answered a token its frontier covered. The same rule judges a named query whose table or join side is a result (execute and batch) and a `/query` whose join side is a result; a read of several results is covered by the lowest of them, and its response token is no higher. |
| Formula table | (**ADR 0072, 0.14.0**) A token on any read of a table that has an `Expression` column (`/query`, a join side, a named query, subscribe) — input rows included — is judged by the **formula maintainer's progress**: it is covered once every commit up to the token has been recomputed, and a commit that left a value unchanged covers it. A lapse is `409 TOKEN_UNSATISFIED` whatever `onExceeded` says (`fetchPrimary` does not turn it into a `421`; `fail` answers `409` at once). A replica answers `421 FORMULA_TOKEN_REQUIRES_PRIMARY`; a node whose maintainer is not running, `503 FORMULA_NOT_MAINTAINED`. A read joining a formula table and a materialized query's result is covered as far as both are; a materialized query built over a formula table is not yet judged by the formula maintainer (BL-1486). A snapshot's token and a change event's token are covers (keep the highest), a notice's is not. See [Formulas](../guides/formulas.md#when-values-change-eventual-consistency-and-tokens). |
| Bulk-load commit | Field is `token`, **not** `walPosition` |
| Streaming | Optional `token` on `snapshot`, `snapshot_complete`, `change`, `heartbeat` alongside `version`. `resume_from` remains the change-event sequence. Subscribe may send `at_least` / `wait_ms` / `on_exceeded`. Heartbeat `version` is **not** a WAL sequence. |

Admin replication `walPosition` on `GET /admin/replication/status` is lag observability, not this token.

MQ list/status stamp `token` as the **maintenance watermark** (`D-9`), not a raw WAL offset. A token-bearing MQ read waits on that watermark.

(**MemExact, next train**) `POST …/materialized-queries/{name}/query` is **retired**: it read a result whole — every row into memory, no `limit`, no cursor — which is what a server that never runs out of memory cannot do. A result is read as the table it is, with [`POST …/query`](#post-apidatabasesdbquery) and `"from": { "table": "<the query's name>" }`, a page at a time (`limit`, and `after` from `nextCursor`), under the same rules, token gate and refusals. The route now answers `404`. `@aouda/client`'s `materializedQueries.query` is removed with it.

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

A refusal of a [query spec](#post-apidatabasesdbquery), of a write's `where` or `orderBy`, and of a materialized-query create adds two members. A named execute's or a batch's refusal carries `path` too (into its own body: `/args/<name>`, `/queries/1/args/<name>`), as does a refused `schema/apply` of a named query (`/schema/namedQueries/<name>/…`); a refusal of no member has neither.

| Member | Meaning |
|---|---|
| `path` | A JSON pointer ([RFC 6901](https://www.rfc-editor.org/rfc/rfc6901)) into the **request body**, at the member at fault: the most specific one (`/select/1/as`, `/joins/0/on/0/left`, `/where/args/1`). For a member that is missing, where it would be (`/database`). For a stage refused as a whole while the query runs (`STATEMENT_TOO_LARGE`, `MEMORY_BUDGET_EXCEEDED`, `QUERY_AGGREGATE_OVERFLOW`, `QUERY_SPILL_LIMIT_EXCEEDED`), the stage (`/group`, `/group/aggregates/0`, `/joins/0`). A named-query batch slot's path is rooted at the batch body (`/queries/1/args/cid`); a write batch's at the operation (`/operations/2/where`); a materialized-query create's at the create body (`/spec/joins`). Absent when the refusal belongs to no member of the body: the retired `…/query/count` route, an unknown named query |
| `errors` | When the validator found **more than one** refusal: every one as `{ "code", "error", "path" }`, in document order. The first is also the envelope's own `code`, `error` and `path`. Absent when there is one refusal |

A refusal is raised by one **layer**, and the layers run in this order; the first that refuses answers, and `errors` lists that layer's refusals only: the strict reader (malformed JSON, a member written twice, a [retired member or form](#retired-members), an unknown member, a missing `database`), the route (the body's `database` against the path's), the validator (the shape of the query: names, types, stages, limits), the binding (the catalog and the caller: `TABLE_NOT_FOUND`, `COLUMN_NOT_FOUND`, `PARTITION_FILTER_REQUIRED`, the cursor) and the run (`QUERY_AGGREGATE_OVERFLOW`, the memory refusals). Nothing is read until the binding has passed.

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
[Client → Server Messages](#client--server-messages)).

**What an old client gets.** Up to 0.17 a member a body did not take was dropped and a repeated member kept its last copy: a misspelt
member read **every row**, and `"limt": 1` on `DELETE …/rows` deleted every match. A client that sends a stray member — a misspelling, a
field of another version, a response's field echoed back — now gets `400 REQUEST_MEMBER_UNKNOWN` instead, and nothing is applied.
`@aouda/client` and `Aouda.Client` send no member the server does not read; `@aouda/client`'s `MaterializedQueryDefinition` lost
`storage` and `updateMode`, which the server never read. A client that sends the **query shape of protocol 3** gets
`400 QUERY_FORM_RETIRED` naming the member and its replacement — see [Retired members](#retired-members).

### Error Codes

#### Request Validation Errors (4xx)

| Code | HTTP Status | Description |
|------|-------------|-------------|
| `INVALID_REQUEST` | 400 | Request body is malformed or missing required fields; or request body `database` does not match URL path. On a query spec: a missing `from`, a member of the wrong JSON type, a value outside an enum (`joins[].type`), an alias that is not an identifier, a `literal` that is an object or an array; on a write, a missing `where` (`path` `/where`). Every body or value that does not bind is this code, with its `path`, in the route's own envelope — never the framework's validation body |
| `REQUEST_MEMBER_UNKNOWN` | 400 / WS error | A request body — or a realtime client message — has a member its route or message does not take, at any depth. `error` names the member and its JSON path; `remedy` lists the names that object takes (on a query spec, a write's `where` and `orderBy` and a materialized-query create, `path` points at the member and names are exact). Nothing is read or written. Not retryable: remove the member or spell it as the route does. See [Request bodies are read strictly](#request-bodies-are-read-strictly). Up to 0.17 the member was dropped without a word |
| `REQUEST_CONTENT_TYPE_UNSUPPORTED` | 415 | A request body was sent with a content type its route does not read — `text/plain`, or none, where the route reads JSON. `error` names the type sent. Nothing is read or written. Not retryable: send the body with `Content-Type: application/json` (or the column-batch type where a route names it). Up to 0.17 it was the framework's ProblemDetails, with no `code` |
| `REQUEST_MEMBER_DUPLICATE` | 400 / WS error | A request body — or a realtime client message — gives one member twice in one object, also in another case (not on a query spec, whose names are exact), also inside a `set` or `args` map or a value (`path` points at the second). `error` names it and its path. Nothing is read or written. Not retryable: give each member once. Up to 0.17 the last copy won |
| `INVALID_FORMAT` | 400 | (**Lead S12, 0.6.0**) The request names the `format` query parameter (`/query`, a named query's execute or batch). It is no longer read: every JSON result is column arrays (`columns`, `data`), and the binary form is asked for with `Accept: application/vnd.aouda.column-batch-v2`. Any value is refused, `columnar` included, so an old client asking for `rows` is told rather than handed a body it misreads. Drop the parameter |
| `ROW_OBJECTS_UNSUPPORTED` | 400 / 415 | (**Lead S12, 0.6.0**) A write body carries row objects (`rows`, or a named mutation's batch argument given as an array of objects), which no surface reads any more: `POST …/rows`, a branch insert, a named mutation's `batchParam`, the schema seed and `aouda.seed.json`, and a WebSocket `stream_rows` (as its `error` code). A bulk-load `:append` sent as NDJSON (`application/x-ndjson`) is refused the same way with `415`. Send [column arrays](#column-arrays-the-write-body) — `columns`, `data` and, for a cell that is not given, `absent` — or upgrade the client library. Nothing was written |
| `MISSING_DATABASE` | 400 | Database name is missing or empty in request (v2: set the `database` field in the request body) |
| `INVALID_COLUMN` | 400 | Invalid column name or reference |
| `FRAME_VERSION_UNSUPPORTED` | 415 | (**Lead S09, 0.6.0**) A column-batch body of a version this server no longer reads: an `ACB1` frame, or the retired media type `application/vnd.aouda.column-batch`. The message names the version found and the one expected (`ACB2`, `application/vnd.aouda.column-batch-v2`). Upgrade the client; nothing of the request was applied |
| `RESULT_TOO_LARGE` | 400 | (**release blockers, 0.3.0**) A result exceeds `Aouda:Query:MaxResultRows` (default 1 000 000). Only a page of the [principal list](#principal-list) with `role` whose `limit + 1` passes the setting can reach it now (**MemExact, next train**: a frame export is never held, so it no longer can): a query spec answers a page, bounded by `limit` and by `offset + limit` (`QUERY_LIMIT_OUT_OF_RANGE`), and a whole table is read with [`POST …/tables/{name}/export`](#post-apidatabasesdbtablesnameexport). The message names the row count, the ceiling and its key. (**MqConverge, next train**) A whole read — of a windowed result, which computes its rows below the horizon as it gathers them, and of a stored one — is stopped as soon as its rows pass the ceiling — before a memory refusal the rest of its rows would meet — and its message says "more than N rows (stopped at N + 1)". No `Retry-After`: the same read is refused the same way. Read the result through `POST …/query` with `limit` and `after`, or have the operator raise the setting. It was `503 MEMORY_BUDGET_EXCEEDED` with a `Retry-After` a retry could not honour. (**MemExact, next train**) (The whole-result read of a materialized query that reached it is retired.) Both SDKs also use this code for a refusal of their own, client-side and with no HTTP status: a result the client holds whole passed its byte bound — `Aouda.Client`'s `MaxResultBytes` (a table handle's read with no `Limit`, a subscription's snapshot) and `@aouda/client`'s `maxResultBytes` (a subscription's snapshot), 64 MiB by default; the message names the bytes held and the bound |
| `STATEMENT_TOO_LARGE` | 400 | The statement **alone** needs more memory than the read path may ever hold on this database — its transient budget (`T15`, a fraction of the database's governed share), the ceiling a read has when no other work is running. A `DELETE` or `UPDATE` (on `…/rows`, in a `rows/batch` — as its first operation — or as a named mutation) whose matched rows, or a read (`/query`, a named query, a branch query, a subscription's snapshot) whose held result, cannot fit it. **No `Retry-After`: the same statement is refused the same way on an idle server.** On a query spec the refusal's `path` names the stage that was refused when it has a member of its own (`/group`, `/distinct`, `/orderBy`); a join's build, a page and the other stages carry none. Nothing was applied. The message names the bytes the statement needs and the ceiling; `details` says what to do: narrow the statement (a tighter `where`, a `limit`, a `DELETE` in pieces) or have the operator raise the database's share. On a WebSocket it is the `error` frame's `code`, its message ending with that remedy instead of "retry after N s"; in a column-batch frame response it is the error end frame's `code` with `status` 400; an auth endpoint (sign-in, sign-up, refresh, MFA) answers it `400` in the auth error payload, `error: STATEMENT_TOO_LARGE`. Before, it was `503 MEMORY_BUDGET_EXCEEDED` with a `Retry-After`, every time, and a client that honoured it (both SDKs do) retried to its own bound. A statement that fits alone and was refused because other work held the memory is still `MEMORY_BUDGET_EXCEEDED`. Also a **request** whose own estimated bytes exceed the most the server may give any one request — the memory room, the database's (or the server's, when smaller) memory budget less the reserve it holds for small writes and auth: an insert or upsert on any route (`…/rows`, a named mutation, a branch insert, `schema/seed`, `stream_rows`; a column body is estimated at 256 bytes a row), a request body's decode (below), a bulk load's `:append` frame or JSON body and its `:begin`, and a password hash on a server whose room is under 64 MiB. It is refused **at once**, no `Retry-After`; the message names the bytes the request needs and that room (*"Memory refused in database 'shop': this request needs an estimated 70,720,256 bytes and the most any one request may take is 70,464,308 (…), so retrying cannot succeed."*), and `details` is the remedy for a write: send fewer rows in one request (a bulk load's: smaller frames, or several JSON bodies), or have the operator raise the database's memory share or the server's memory budget. A read that meets the same bound is told to narrow its statement; a bulk load's `:begin` (its 8 MiB opening grant) and a `:refresh` (its rebuild's memory floor) are told the operator's settings, since the client cannot send them in pieces. Before, such a request waited 10 s and was refused `503 MEMORY_BUDGET_EXCEEDED` with a `Retry-After`, on an idle server, every time; a JSON `:append` body was `413 INVALID_REQUEST` |
| `ARRAY_COLUMN_UNSUPPORTED` | 400 | (**BL-035, 0.9.0**) An [array column](../guides/array-columns.md) is used where it cannot be: in a primary key, `unique`, `references`, partition or cluster column, `autoIncrement`, a `default` given as text, `derived`, a check, a transform predicate, the permission column or a `memoryFilter`; in a query's `where` (a null test included), `orderBy`, `group.by`, an aggregate's argument (`count(col)` included), `distinct`, a `select` expression's input, a join key or a `pick` key; in a `setExpr`, a named mutation's `where` or `orderBy`, or a `min` / `max` / `maxLength` / `enum` constraint on a parameter it is written from; in an row conditions rule (on `/query` and a join side, a named query, at subscribe, and on an update or delete: `PATCH` / `DELETE …/rows`, `POST …/rows/batch`, a named mutation's `update` or `delete` — an insert checked against such a rule is denied with `403`); in a `DELETE …/rows` or `rows/batch` delete's `orderBy`; in a subscription's `where` or `conflate.key` (an `error` message with this code); in a bulk-load route or tee under `applyTransforms` that copies it into a column of another type or a scalar into it; or as an edge table's source, destination or label column: an array **property**
of an edge table is accepted at create and at `POST …/tables/{name}/columns` — it was refused, with the clause "a column of an edge
table", since 0.9.0). The `error` names the column, its type and the clause: `ARRAY_COLUMN_UNSUPPORTED: column 'Samples.D' is Double[]; an array column cannot be used in a where (an array column can only be selected — ADR 0067 D-5).` In a named query or materialized definition applied with `schema apply`, the entry is `Failed` and its reason starts with the code, instead of a `400`. A bad **value** (a non-finite or null element, an over-limit array) is not this code: it is the surface's own invalid-value code, `NAMED_QUERY_BIND_FAILED`, `NAMED_MUTATION_BIND_FAILED` or `INVALID_REQUEST` |

#### Query spec refusals (4xx)

What a [query spec](#post-apidatabasesdbquery) — on `POST …/query`, the branch query, a materialized query's create, a named definition, a subscription, and a write's `where` — is refused with. Each is `400` unless the table says otherwise, carries `path` (a JSON pointer into the request body, [above](#error-response-format)) unless it says `—`, and is **not** satisfied by a retry: fix the body. "Layer" is who raises it: the strict reader, the route, the validator (the shape, no catalog), the binding (the catalog and the caller) or the run (the data and the memory). Where a code has its own row elsewhere in this section, that row says more.

| Code | HTTP | Layer | `path` names | Meaning |
|------|------|-------|--------------|---------|
| `QUERY_FORM_RETIRED` | 400; a realtime `error` | reader, router | the retired member, or the value in a retired form; `—` on the route | A member or form of protocol 3's query shape. The message names its replacement and protocol 4. See [Retired members](#retired-members) |
| `REQUEST_MEMBER_UNKNOWN` | 400 | reader | the member | A member the spec does not have. Names are exact |
| `REQUEST_MEMBER_DUPLICATE` | 400 | reader | the member | A member written twice in one object |
| `MISSING_DATABASE` | 400 | reader | `/database` | `database` is absent |
| `INVALID_REQUEST` | 400; a realtime `error` | reader, route | the member; `/database` when it is not the route's | Not JSON, a missing `from`, a member of the wrong JSON type, a value outside an enum (`joins[].type: "outer"`), an alias that is not an identifier, the body's `database` that is not the path's |
| `QUERY_SOURCE_ALIAS_DUPLICATE` | 400 | validator | the second `as` | Two sources with one alias (compared ignoring case) |
| `QUERY_SOURCE_NOT_IN_SCOPE` | 400 | validator | the `colRef`'s `source` | A `source` that names no alias in scope (a write's `where` names no source at all) |
| `QUERY_COLUMN_AMBIGUOUS` | 400 | binding | the `colRef` | An unqualified column that more than one source has; write `source` |
| `QUERY_COLUMN_NOT_GROUPED` | 400 | validator | the `colRef` | A `colRef` after a `group` that is not one of its outputs; an `orderBy` key under `distinct` that is not an output |
| `QUERY_OUTPUT_NAME_REQUIRED` | 400 | validator | the item | A `select` item or an aggregate that needs an `as` (anything but a bare `colRef`) |
| `QUERY_OUTPUT_NAME_DUPLICATE` | 400 | validator | the second name | Two outputs with one name, ignoring case |
| `QUERY_EXPR_TYPE` | 400 | validator, binding | the node | An expression of the wrong type: a non-`Bool` predicate, a comparison of types that never compare, a `param` or any non-literal node where a function takes a literal, `ignoreCase` on another function, a `Guid` or an array as an `orderBy` key, a text that is no time |
| `QUERY_EXPR_TOO_LARGE` | 400 | validator | the expression's root | More than 32 levels deep, or more than 4 096 nodes in a spec |
| `QUERY_NULL_COMPARISON` | 400 | validator | the null operand | A comparison, `in`, `nin` or `like` with a `null` literal (or a parameter bound to `null`): write `isNull` / `isNotNull` |
| `SCHEMA_EXPR_UNKNOWN_FUNCTION` | 400 | validator | `fn` | A function that is not in the allowlist, or has the wrong number of arguments. The one code for an unknown *operator* too |
| `EXPR_CELLREF_NOT_ALLOWED` | 400 | validator | the node | A `cellRef`, which only a formula may hold |
| `QUERY_PARAM_UNBOUND` | 400 | validator | the `param` node | A parameter the spec references and `params` does not bind; on a table write, any `param` |
| `QUERY_PARAM_UNUSED` | 400 | validator | `/params/<name>` | A value in `params` that nothing references |
| `QUERY_JOIN_KEY_SIDE` | 400 | validator | the key | A pair's `left` that reads the joined source, or `right` that reads an earlier one |
| `JOIN_KEY_TYPE_MISMATCH` | 400 | binding | the pair | Key columns of types that can never compare |
| `QUERY_TOO_MANY_JOINS` | 400 | validator | `/joins` | More than 8 joins |
| `QUERY_CROSS_JOIN_TOO_LARGE` | 400 | run | the join | A `cross` join that emits more than 10 000 000 pairs of rows the caller may read. The message names no count |
| `QUERY_AGGREGATE_INVALID` | 400 | validator | the aggregate | An unknown aggregate, a missing or extra `arg` / `orderBy` / `fraction`, a type it cannot take |
| `QUERY_STAGE_INVALID` | 400 | validator, binding | the stage member | A stage used wrongly: `aggregates` and `pick` together, a `group` with neither, a `having` without `aggregates`, an `offset` above 0 without `orderBy`, `after` without `orderBy` or beside an `offset`, a `join` with no `on` (or a `cross` with one), `after` on a spec that cannot page, more than 8 `orderBy` keys; and on the branch route any stage the `Branch` restriction refuses |
| `QUERY_LIMIT_OUT_OF_RANGE` | 400 | validator | `/limit`; `/offset` past `MaxResultRows` | `limit` below 1 or above 10 000 (never capped); `offset + limit` above `Aouda:Query:MaxResultRows` |
| `QUERY_CURSOR_INVALID` | 400 | binding | `/after` | A cursor that does not open: unknown, expired, longer than 8 192 characters, or bound to another query, definition, caller, rule or table |
| `QUERY_CURSOR_TOO_LARGE` | 400 | run | the `orderBy` item | A page whose last row's order key is too long to seal in a cursor |
| `QUERY_FEATURE_RESERVED` | 400 | validator | the member | A reserved stage, source, join type, join `op`, node or function ([The members](#post-apidatabasesdbquery)) |
| `QUERY_STAGE_NOT_SUBSCRIBABLE` | a realtime `error` | subscribe | `/spec/<stage>`, or `/name` | A stage a standing subscription cannot hold (the `Live` restriction) |
| `QUERY_SHAPE_NOT_MAINTAINABLE` | 400 | create, apply | `/spec/<stage>` | A materialized query's spec that is not one of the maintainable shapes (the `Maintainable` restriction) |
| `ARRAY_COLUMN_UNSUPPORTED` | 400 | validator | the `colRef` | An array column where only a scalar can be |
| `COLUMN_NOT_FOUND` | 400 | binding | `col` | A column the source does not have |
| `TABLE_NOT_FOUND` | **404** | binding | `table` | A table that does not exist, a joined one included |
| `PARTITION_FILTER_REQUIRED` | 400 | binding | the source | A partitioned source with no partition filter and no `crossPartitionAccess` |
| `QUERY_AGGREGATE_OVERFLOW` | 400 | run | the aggregate | An exact `sum` outside its type |
| `QUERY_SPILL_LIMIT_EXCEEDED` | 400 | run | the join whose spill file met the bound; (**MemExact, next train**) none when it was the group's or distinct's | A query's spill files passed `Aouda:Query:MaxSpillBytes` — its joins' and (**MemExact, next train**) its group's or distinct's together, counted by the disk they reserve (2 MiB at a time) |
| `RESULT_TOO_LARGE` | 400 | run | — | Only a principal-list page with `role` over the setting can reach it now ((**MemExact, next train**) a frame export is never held); no query spec does ((**MemExact, next train**) the whole-result read of a materialized query that did is retired) |
| `STATEMENT_TOO_LARGE` | 400 | run | `/group`, `/distinct` or `/orderBy`; none for another stage | A stage that alone exceeds what one request may hold. No `Retry-After` |
| `MEMORY_BUDGET_EXCEEDED` | **503** + `Retry-After` | run | as `STATEMENT_TOO_LARGE` | Other work holds the memory; retry after `Retry-After` |
| `MATERIALIZED_QUERY_RESULT_SCHEMA_STALE` | **409** | binding | the source's `table` ((**MemExact, next train**) the result's own route, where it was `—`, is retired) | A materialized result is being **rebuilt** to a new schema — a carried column of its source was dropped or retyped (a column added never reaches it). **Retry** once the rebuild has published; there is nothing to drop or re-create, and a process that stops first rebuilds it at the next open. Not a `Retry-After` |
| `NAMED_QUERY_OPTIONAL_PREDICATE_INVALID` | 400 | validator, apply | the `ifParam` | An `ifParam` outside a named definition, or not in a conjunct position (under `or`, `not`, `conditional`, an `on`, a `select`) |
| `NAMED_QUERY_PROJECTION_REQUIRED` | 400 | apply | `/…/spec` | A named definition with no `select` |
| `NAMED_QUERY_UNCAPPED_LIMIT` | 400 | apply | `/…/spec/limit` | A definition with no `limit`, or a `limit` parameter with no `max` of 1 to 10 000 |
| `NAMED_QUERY_TOO_MANY_JOINS` | 400 | apply | `/…/spec/joins` | More than 3 joins in a definition |
| `NAMED_QUERY_COUNT_UNBOUNDED` | 400 | apply | `/…/count` | `count: true` on a definition that is not cost-bounded |
| `NAMED_QUERY_IDENTITY_PARAM` | 400 | apply | the parameter | A parameter named as an identity |
| `NAMED_QUERY_PARAM_REQUIRED` | 400 | bind | `/args/<name>` | A required argument is missing |
| `NAMED_QUERY_BIND_FAILED` | 400 | bind | `/args/<name>` | An argument fails its declaration or its type |
| `NAMED_QUERY_ORDER_BY_INDEX` | 400 | bind | `/orderByIndex` | `orderByIndex` out of range, or the definition has no `orderByChoices` |
| `NAMED_QUERY_NOT_FOUND` | **404** | binding | — | No such named query, or the caller may not execute it |
| `NAMED_QUERY_BATCH_EMPTY` | 400 | batch | `/queries` | `queries` is missing or empty |
| `NAMED_QUERY_SUBSCRIBE_FILTER` | a realtime `error` | subscribe | `/spec` | A subscribe that carries both `name` and `spec` |
| `NAMED_QUERY_SUBSCRIBE_MUTATION` | a realtime `error` | subscribe | `/name` | A subscribe that names a named mutation |

`QUERY_PAGE_CUT` is a **warning** in `warnings[]`, not a refusal: a page of a spec that cannot page was cut by `limit`. `INVALID_OPERATOR` is no code any more ((**Freeze-1, next train**), deleted with ten other codes no server sent: `MISSING_TABLE`, `INVALID_VALUE`, `MERGE_CONFLICT`, `UNKNOWN_OPERATION`, `WRITE_NOT_ALLOWED`, `TIMEOUT`, `OVERLOADED`, `AUTH_INVALID_EMAIL`, `MALFORMED_REQUEST`, `DUPLICATE_SUBSCRIPTION_ID`): an operator in a query or a write is a `call.fn`, and an unknown one is `SCHEMA_EXPR_UNKNOWN_FUNCTION`. Kept and unchanged by the spec: `NAMED_QUERY_ORDER_BY_CHOICES_INVALID`, `NAMED_QUERY_COST_EXCEEDED`, `NAMED_QUERY_BATCH_TOO_LARGE`, `NAMED_QUERY_BATCH_MUTATION`, `NAMED_QUERY_SUBSCRIBE_REQUIRED` and the warning `NAMED_QUERY_DEPRECATED`. **Deleted:** `NAMED_QUERY_SUBSCRIBE_UNSUPPORTED`, `NAMED_QUERY_SUBSCRIBE_TARGET`, `NAMED_QUERY_SERVER_TIME_INVALID`, `NAMED_QUERY_SERVER_TIME_NOT_SUBSCRIBABLE`, `NAMED_QUERY_PROJECTION_STAR` (a `"*"` item is the retired string form), `NAMED_QUERY_COLUMN_INVALID` (a named definition runs the one validator: `TABLE_NOT_FOUND`, `COLUMN_NOT_FOUND`, `QUERY_COLUMN_AMBIGUOUS`, `QUERY_EXPR_TYPE`) and `NAMED_QUERY_IDENTIFIER_PARAM` (a parameter is a value, never a name; a `param` where a function takes a literal is `QUERY_EXPR_TYPE`).

#### Resource Errors (4xx)

| Code | HTTP Status | Description |
|------|-------------|-------------|
| `VECTOR_DIMENSION_MISMATCH` | 400 | (**Freeze-1, next train**) A value written to a `Float32[]` column with a `vector` declaration has another number of elements than its `dimensions`. The `error` starts with the code and names the row, the column and both lengths. Every write refuses it: `POST …/rows`, `PATCH …/rows`, a batch, an upsert, a named mutation, a `stream_rows` frame (its `error` frame's `code`), a bulk load's `:append` (the frame whole). Nothing is written. Send exactly `dimensions` elements, or `null` for a row with no vector. |
| `VECTOR_ZERO_UNDER_COSINE` | 400 | (**Freeze-1, next train**) An all-zero value written to a column whose `vector` declaration's metric is `cosine`: it has no direction, so no cosine distance. Refused by every write, as `VECTOR_DIMENSION_MISMATCH`; nothing is written. Write `null` for a row with no vector. A [nearest source](#nearest-sources)'s all-zero query vector under `cosine` too, at `/…/nearest/vector` (**Freeze-1, next train**) |
| `VECTOR_NOT_DECLARED` | 400 | (**Freeze-1, next train**) A query's [nearest source](#nearest-sources) names a column that is not a `Float32[]` column with a `vector` declaration (another type, or a `Float32[]` with none); `path` is `/…/nearest/column`. Nothing is read. Search a declared vector column. |
| `TABLE_NOT_FOUND` | 404 | The specified table does not exist — a join's table included. Also a read whose table was dropped after its name was resolved and before it was read, on every read route — `/query`, a named query, the graph routes and a subscribe's snapshot (an `error` message with this code) — with `details` "The table was dropped while this read was starting; nothing was read.". A read that had already started reads the table to its end: a `DROP TABLE` keeps the files a running read holds until it is done, on the primary and on a replica that replays the drop |
| `COLUMN_NOT_FOUND` | 404 / 400 | The specified column does not exist: `404` on a column route (`PATCH` / `DELETE …/tables/{name}/columns/{column}`), `400` when a read (`/query`, a join's key, a named query's column — execute, batch and a batch slot alike) or a `rows/batch` operation names a column the table does not have (a column found missing while a batch operation runs, with the `failedOperation` line) |
| `FILE_FORMAT_REFUSED` | 503 | A table cannot be read or written because one of its files is of another version or is damaged: the answer names the file (`Table <id> cannot be read: FILE_FORMAT_REFUSED: found=<n> expected=<m> file=<name>.`; the path is not shown), is `503` with **no `Retry-After`** (a retry meets the same file), and stays until the directory is restored from a backup or opened by the build that wrote it ([Upgrading](../guides/upgrading.md#other-refusals)). The server has not changed anything. Before, such a table answered `500 INTERNAL_ERROR` with the refusal in `details` |
| `TABLE_EXISTS` | 409 | A table with the specified name already exists |
| `COLUMN_EXISTS` | 409 | A column with the specified name already exists. Names are compared without case: `region` exists in a table that has `Region`, so `POST …/columns` with `region` and a rename (`PATCH …/columns/{c}` with `newName`) of another column to `REGION` are refused, the message naming the spelling the table holds; a column renamed to its own name in another case is not. A schema apply's add of such a name is a failed entry. Before, only an exact match was refused, and a grant whose `where` read `region` (matched without case) silently read the new, empty column |
| `SCHEMA_EVOLUTION_FORBIDDEN` | 409 | The table's `schemaEvolution` refuses the change: a `declarative` table (the default; every table a schema file declares) refuses HTTP DDL and a write naming a column it lacks. The message names the table, its setting and the change. Change it through `POST …/schema/apply`, or release the table: `PUT …/tables/{name}/options` with `{"schemaEvolution": "inferred"}`. It replaces `DECLARATIVE_SCHEMA_DDL_FORBIDDEN` (400, **BL-1177, 0.7.1**), which is gone, and the `400 INVALID_REQUEST` of a write with an unknown column. See [Schema evolution](../guides/schema.md#schema-evolution) |
| `BULK_LOAD_SCHEMA_CHANGED` | 409 | A bulk load's `:commit` (or the body that commits): a column the job pinned at `:begin` changed type or was dropped, or its table was dropped or created again, or (**MemExact, MqConverge, next train**) the table's primary key changed (`details` is `table` alone; the message names both keys), or a column it pinned was made `unique`, given a `references`, a new `derived` expression or `autoIncrement`. Nothing of the job is visible; `details` is `table; column; pinned type; current type` (for a rule, `pinned` and `now` name it: `not unique` / `unique`, …). Begin the load again |
| `PARTITION_KEY_FIXED` | 400 | (**BL-1199, 0.9.0**) A table's partition key is fixed when the table is created. Refused: dropping (`DELETE …/columns/{c}`) or renaming (`PATCH …/columns/{c}` with `newName`) a partition-key column, and a schema document (`POST …/schema/apply`, its dry run, or a branch merge) that changes a table's `partitionKey` or a column's `partitionFunction`, or drops, renames or adds a key column. The message names every reason; nothing was applied. Drop and re-create the table to change its key. Before, schema apply ran the column changes and returned a warning beside the result, and the column routes applied them |
| `DATABASE_NOT_FOUND` | 404 | The specified database does not exist |
| `DATABASE_EXISTS` | 409 | A database with the specified name already exists |
| `BRANCH_EXISTS` | 409 | A branch with the specified name already exists, compared without regard to case; or a branch of that name is still being deleted — its name stays reserved until the delete's cleanup (engine shutdown, segment references, files) is done, so retry the create afterwards |
| `BRANCH_BUSY` | 409 | A branch create or delete could not run now — a backup capturing the branch set (or, a delete, uploading the branch), a create or delete of the same branch that is still running (a delete of a branch another request is still creating or deleting is this), or a create that could not take its cut of the database: a flush still running, an open write, the cut past its hold, segment retirements that kept moving. The message names which; nothing was changed; no `Retry-After`. Retry |
| `BRANCH_SET_DAMAGED` | 500 | `branches.json` or `branch-segment-refs.json` in the database's catalog is damaged (not JSON, `{}`, `null`, a row without a name, a key that is not `table:segment`); the message names the file. Every branch route refuses rather than read it as "no branches", and the database keeps every segment a branch may read. No retry helps: restore the file from a backup, or repair it |
| `EXACT_RESTORE_REFUSED` | 500 | The first open after an exact restore, or a branch's first query or insert, cannot load the write buffers it holds (a damaged file); the files are kept. For a branch: delete it and create it again. For a restore: restore the backup again |
| `NOT_FOUND` | 404 | Generic not-found (used when a more specific code is not available) |
| `PARTITION_FILTER_REQUIRED` | 400 | A source that is a partitioned table is missing the required partition-key filter. The guard is applied **per source**, and `path` is the source (`/from`, `/joins/0/source`): `crossPartitionAccess` on that source (`from.crossPartitionAccess`, `source.crossPartitionAccess`; on a named-query call or an export, `crossPartitionAccess` in the body) waives it for that source and nothing else; on the data-plane listener it is not accepted and the guard decides (**BL-1227, 0.9.0**) |
| `NAMED_QUERY_NOT_FOUND` | 404 | Named-query name is unknown. On the **data-plane listener**, a caller who may not `execute` it (no credential included) also uses this code (same `ProtocolError` envelope as unknown). On the admin listener that refusal is `403 AUTH_POLICY_DENIED`; no credential there is `401 AUTH_CREDENTIAL_MISSING`. A table `read` does not `execute` the artifact (**BL-1464, 0.16.0**). A batch slot the caller may not execute is this code in that slot, on both listeners. |
| `NAMED_QUERY_BIND_FAILED` | 400 | Argument bind failed (type or constraint). `path` is `/args/<name>`; an argument is typed by where its parameter stands |
| `NAMED_QUERY_PARAM_REQUIRED` | 400 | A required named-query parameter was omitted (`path` `/args/<name>`) |
| `NAMED_QUERY_BATCH_EMPTY` | 400 | `queries` is missing or empty (`path` `/queries`) |
| `NAMED_QUERY_ORDER_BY_INDEX` | 400 | A call's `orderByIndex` is out of range, or the definition has no `orderByChoices` (`path` `/orderByIndex`) |
| `NAMED_QUERY_ORDER_BY_CHOICES_INVALID` | 400 (schema apply) | `orderByChoices` is invalid: an empty list, more than 32 lists, an empty key, or two equal lists |
| `NAMED_QUERY_BATCH_TOO_LARGE` | 400 | Batch exceeds 32 elements (`ProtocolConstants.MaxNamedQueryBatchSize`) |
| `NAMED_QUERY_BATCH_MUTATION` | 400 | Batch included a named-mutation name (read-only envelope) |
| `NAMED_MUTATION_NOT_FOUND` | 404 | Named-mutation name is unknown. On the **data-plane listener**, a caller who may not `execute` it also uses this code. On the admin listener that refusal is `403 AUTH_POLICY_DENIED`; no credential there is `401 AUTH_CREDENTIAL_MISSING`. A table `write` does not `execute` the artifact (**BL-1464, 0.16.0**). |
| `NAMED_MUTATION_BIND_FAILED` | 400 | Named-mutation argument bind failed |
| `NAMED_MUTATION_RETURNING_OVERFLOW` | 400 | `RETURNING` would exceed `MaxReturningRows`; the call fails closed (no `rowsTruncated`) |
| `SNAPSHOT_TOO_LARGE` | 400 | Subscribe snapshot would exceed `MaxSnapshotRows` (default 100 000) — more member rows than that with no `limit` (the message names `limit` and `orderBy`), or a spec `limit` above it, refused before anything is read |
| `SNAPSHOT_OVERFLOW` | 400 | Change-event buffer overflowed while paging the snapshot; subscribe fails (not a mid-snapshot `gap`) |
| `BULK_LOAD_TRANSFORM_INTENT_REQUIRED` | 400 | Bulk load into a table with derived columns, checks, or transforms without `applyTransforms` or `preTransformed` |
| `BULK_LOAD_TRANSFORM_INTENT_CONFLICT` | 400 | Both transform-intent flags set |
| `BULK_LOAD_SERVER_TIME_REQUIRES_TRANSFORMS` | 400 | `preTransformed` load into a table with a server-time column; use `applyTransforms` (**NativeClients, 0.4.0**) |
| `BULK_LOAD_IDENTITY_REQUIRES_TRANSFORMS` | 400 | `preTransformed` load into a table with an identity column; use `applyTransforms` (**BL-1278, BL-1170, 0.9.0**) |

#### Authentication Errors (4xx)

Auth errors use the shape of [the auth error envelope](#auth-error-envelope), where the `"error"` field is the machine-readable code.

| Code | HTTP Status | Description |
|------|-------------|-------------|
| `AUTH_TOKEN_MISSING` | 401 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_TOKEN_INVALID` | 401 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_TOKEN_EXPIRED` | 401 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_DATABASE_NOT_IN_ALLOWANCE` | — | Not produced (**BL-1464, 0.16.0**). A session used outside its allowance is `403 AUTH_POLICY_DENIED` with remedy `none` and `reason: credential-limit`. See [the auth error envelope](#auth-error-envelope) |
| `AUTH_TOKEN_REVOKED` | 401 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_API_KEY_INVALID` | 401 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_API_KEY_REQUIRED` | 401 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `UNAUTHORIZED` | 401 | Not produced (**BL-1464, 0.16.0**). No credential on the admin listener is `AUTH_CREDENTIAL_MISSING` |
| `NOT_AUTHENTICATED` | 401 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTHORIZATION_DENIED` | 403 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `INSUFFICIENT_PERMISSIONS` | 403 | Not produced (**BL-1464, 0.16.0**). A refused action is `AUTH_POLICY_DENIED`. |
| `AUTH_KEY_ROUTE_MISMATCH` | 403 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_INVALID_CREDENTIALS` | 401 | Signin credentials are invalid (wrong password or non-existent email) |
| `AUTH_ACCOUNT_LOCKED` | 423 | Account is temporarily locked due to too many failed attempts. `Retry-After` header is set. |
| `AUTH_ACCOUNT_DISABLED` | 423 | A refresh presented with the newest, unexpired refresh token of a family of a principal an administrator disabled (a rotated or expired token is `401 AUTH_REFRESH_TOKEN_INVALID`). The body is the auth payload and includes `suggestion` (not the remedy envelope). That principal's access token is `401 AUTH_CREDENTIAL_REVOKED`. Disabling the principal ends its open sessions |
| `AUTH_RATE_LIMITED` | 429 | Too many auth requests: the per-IP sign-up or sign-in limit, or the optional failed-sign-in ceiling. `Retry-After` header is set. See [Rate limits on the auth routes](#rate-limits). |
| `AUTH_SESSION_NOT_FOUND` | 404 | `DELETE …/auth/sessions/{id}` named a session that is not the caller's, or none (**NativeClients, 0.4.0**); an administrator's `DELETE /api/auth/{authDatabase}/principals/{name}/sessions/{id}` named one that is not that principal's, or none. See [Sessions are devices](#sessions-are-devices) |
| `AUTH_PRINCIPAL_NOT_FOUND` | 404 | An administration route named a principal that does not exist: `/api/auth/{authDatabase}/principals/{name}/…` (the account, sessions and MFA routes, the audit log's `principal=`), asked only after `manage` on that name. Before **BL-2106** the application auth database's `…/auth/admin/users/{id}/…` routes answered it for an unknown user id (and, before Operability S15, `404 DATABASE_NOT_FOUND`) |
| `AUTH_MFA_UNSUPPORTED` | 400 | An administrator's MFA route (`…/principals/{name}/mfa/…`) was asked of `_serverauth`, whose sign-in never asks a second factor; remedy `none`, asked after `manage` and before any lookup. See [Administering a principal's account](#principal-account) |
| `AUTH_SELF_SERVICE_REQUIRED` | 400 | An administrator's password, invite, MFA-enrol or MFA-removal route (`…/principals/{name}/password`, `…/invite`, `…/mfa/enroll`, `…/mfa/factors/{factorId}`) was asked of the caller's own principal; `suggestion` names the self-service route, which asks for the current password or an `aal2` session. Remedy `none`, asked after `manage` and before any lookup. See [Administering a principal's account](#principal-account) |
| `AUTH_DEVICE_INFO_TOO_LONG` | 400 | `deviceInfo` (sign-up, sign-in, MFA verify, native `token`) is over 512 UTF-8 bytes. Nothing was minted (**NativeClients, 0.4.0**) |
| `AUTH_NATIVE_CLIENT_UNKNOWN` | 400 / 404 | Native sign-in: no registered client with that `clientId`; `404` on `DELETE …/native-clients/{id}` (**NativeClients, 0.4.0**). See [Native sign-in](#native-sign-in-through-the-browser) |
| `AUTH_REDIRECT_URI_INVALID` | 400 | Registering a native client: a redirect URI that is not a loopback, reverse-DNS scheme or `https` URI, or none (**NativeClients, 0.4.0**) |
| `AUTH_REDIRECT_URI_NOT_REGISTERED` | 400 | `authorize`: `redirectUri` is not one of the client's (**NativeClients, 0.4.0**) |
| `AUTH_PKCE_METHOD_UNSUPPORTED` | 400 | `authorize`: `codeChallengeMethod` is not `S256` (**NativeClients, 0.4.0**) |
| `AUTH_PKCE_CHALLENGE_INVALID` | 400 | `authorize`: `codeChallenge` is not 43 base64url characters (**NativeClients, 0.4.0**) |
| `AUTH_UNSUPPORTED_GRANT_TYPE` | 400 | `…/auth/token` serves `grantType: "authorization_code"` only (**NativeClients, 0.4.0**) |
| `AUTH_CODE_INVALID` | 400 | `token`: the code is missing or unknown, the session that issued it has ended, or its principal no longer exists (**NativeClients, 0.4.0**) |
| `AUTH_CODE_EXPIRED` | 400 | `token`: the code is older than 60 seconds (**NativeClients, 0.4.0**) |
| `AUTH_CODE_REUSED` | 400 | `token`: the code was already redeemed; the session that redemption opened has been ended (**NativeClients, 0.4.0**) |
| `AUTH_REDIRECT_URI_MISMATCH` | 400 | `token`: `clientId` or `redirectUri` differ from the ones the code was issued for. The code is spent (**NativeClients, 0.4.0**) |
| `AUTH_PKCE_VERIFIER_INVALID` | 400 | `token`: `codeVerifier` does not answer the code's challenge. The code is spent (**NativeClients, 0.4.0**) |
| `RELOAD_REFUSED` | 422 | (**BL-1427, 0.14.0**) `POST /api/admin/reload`: the declaration has an `error` finding (what the next start would refuse); nothing was changed. The body is the plan with every finding |
| `RELOAD_PARTIAL` | 207 | (**BL-1427, 0.14.0**) A reload stopped part-way (`failedStep`); the steps before it are applied, `/ready` says `reload_failed`. `failedStep.code` and `message` say why, and `retry` whether reloading again as it is can help (**Freeze-1, next train**); otherwise fix what it names, then reload |
| `RELOAD_IN_PROGRESS` | 409 | (**BL-1427, 0.14.0**) A reload or a restore was still reconciling the declaration when this call's 120 s wait ran out (a reload or dry run waits its turn; a restore is refused at once). `Retry-After` is set |
| `RELOAD_CANDIDATE_NOT_APPLIED` | 400 | (**BL-1463, 0.14.0**) `POST /api/admin/reload` with a body and without `dryRun=true`: a posted declaration is only ever planned. The body is not read and nothing changes. Add `dryRun=true` to plan it, or reload without a body to apply the server's own files |
| `MEMORY_BUDGET_EXCEEDED` | 503 | (**BL-850, 0.3.0**) Sign-in, sign-up, password set / change / reset and an admin's create-user: the password hash (Argon2id, 64 MiB while it runs) could not get its memory from the server's queue within 10 s. Nothing was changed; `Retry-After` is the queue's estimate. Hashes queue for memory rather than run unbounded, so a burst of sign-ins waits instead of exhausting the heap (it answered `500` before). An admin's user edit, API-key revoke or row conditions-statements create refused for capacity answers this (or `WAL_CAPACITY_EXCEEDED`) too, where it used to read as a 400 or a 409 "email exists" (WorkloadCore group 6 review). A token **refresh** refused for capacity answers this too (**BL-841, 0.3.0**; it was a `500`), and the refresh token stays live: retry with the same token. A hash the server can never afford — its memory room is under 64 MiB, which takes a `MaxTotalRamBytes` under about 122 MiB — is `400 STATEMENT_TOO_LARGE` in the auth error payload, no `Retry-After` (it was this `503`, for ever). |
| `AUTH_SIGNUP_FAILED` | 400 | Signup could not be completed (generic message to prevent information leakage) |
| `AUTH_SIGNUP_DISABLED` | 403 | Self-service registration is disabled for this database (``signup.enabled`` is false) |
| `AUTH_REFRESH_TOKEN_INVALID` | 401 | Refresh token is invalid, expired, or revoked. Also the losing call of two concurrent refreshes presenting one token (**BL-841, 0.3.0**): exactly one refresh succeeds, and the other revokes the token family — including the token the winner just received. Refresh a shared session from one place |
| `AUTH_EMAIL_ALREADY_EXISTS` | 409 | Email is already registered in this auth database |
| `AUTH_PASSWORD_TOO_WEAK` | 400 | Password does not meet the minimum password policy |
| `AUTH_PLS_TENANT_CLAIM_MISSING` | 403 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_PLS_TENANT_CLAIM_MISMATCH` | 403 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_PLS_WRITE_SCOPE_VIOLATION` | 403 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_ENTITLEMENT_NOT_FOUND` | 403 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_ENTITLEMENT_INSUFFICIENT_ACCESS` | 403 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_PLS_UNSUPPORTED_OR_SHAPE` | 403 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_KEY_LISTENER_MISMATCH` | 401 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `CLIENT_CONSUMER_OVERFLOW` | none (client side) | Never on the wire: `Aouda.Client` ends one subscription consumer that left more than `SubscriptionConsumerQueueCapacity` (default 10 000) events unread, as an `AoudaRequestException` with this `ErrorCode` (**BL-1421, 0.12.0**). Only that consumer ends; there is no resume, subscribe again for a fresh snapshot. The raising options are `AoudaClientOptions.SubscriptionConsumerQueueCapacity` and `SubscribeOptions.ConsumerQueueCapacity`; see the [.NET client](../clients/dotnet.md). `@aouda/client` has the same code in its next release (not yet published) |
| `IDENTITY_QUOTA_EXCEEDED` | 429 | Data-plane per-identity request quota exceeded. `Retry-After` is set. |
| `CONNECTION_LIMIT_EXCEEDED` | WS `error` frame before auth / 429 | The server's global connection pool (`Aouda:WebSocket:MaxConnections`) is full. Retry later. |
| `IDENTITY_CONNECTION_LIMIT_EXCEEDED` | WS `auth_error` / 429 | (**BL-1383, 0.11.0**) The identity already holds `MaxConnectionsPerIdentity` (default 16) connections, WebSocket and long-poll together. Sent inside the handshake, after identity resolution and before `auth_ok`; long-poll `connect` answers 429. A client must not reconnect in a loop. |
| `SUBSCRIBE_RATE_EXCEEDED` | WS error | (**BL-1383, 0.11.0**) The identity's subscribe token bucket is empty (an attempt refused for another reason still costs a token). The frame carries `retry_after_ms`; a long-poll `/send` also sets `Retry-After`. |
| `MESSAGE_TOO_LARGE` | WS `auth_error` / WS `error` / 413 | A realtime client message larger than the server reads in one: **64 KiB before authentication** (the first message, `auth`; a long-poll `connect` body), **`Aouda:WebSocket:MaxMessageBytes` after** (default 4 MiB; a WebSocket message with all its fragments, a long-poll `…/send` body). It is refused as it arrives, never kept: before authentication `auth_error` and the socket closed `1009` (Message Too Big); after it an `error` frame with the message's own `id`, nothing of the message done, and the connection stays open (a write stream refused this way ends, and the frame after it is refused for its sequence); on long-poll `413` in `{ "code", "message" }`, before the body is read further. No retry can satisfy it: send fewer rows in one `stream_rows` frame, or have the operator raise the setting. Refused at the handshake (the `auth_error`, a long-poll `connect` `413`), it ends both SDKs' client after that one refusal, with no reconnect and no fallback to long poll. Up to 0.17 a message of any size was read whole, the first one before authentication. |
| `AUTH_GRANT_INVALID` | 400 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_GRANT_TABLE_NOT_FOUND` | 400 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_GRANT_NOT_APPLICABLE` | 400 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_EMBARGO_UNSUPPORTED` | 403 / WS error | Every statement that admits the caller carries `embargoSeconds`, and the surface cannot apply its cutoff: a materialized result (its query endpoint, a `/query` or named query that reads it, a subscription to it, a branch query of it), graph traversal, or a named mutation whose `execute` statements are all embargoed (**Freeze-1, next train**: the vector `:nearest` route this listed is removed). A read of a table is cut, not refused (a branch query of a base table too; **BL-1161, BL-1298, 0.9.0**). **A write is not refused** (**BL-1464, 0.16.0**; up to 0.15 it was): it is the `write` or `delete` statement's question. Another statement without an embargo lifts the refusal. Not retryable with the same credential (**BL-418, 0.9.0**) |
| `AUTH_GRANT_DIMENSION_CAP` | 400 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_GRANT_PRINCIPAL_CAP` | 400 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_RESOLVER_INVALID` | 400 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `AUTH_CLAIM_INVALID` | 400 | Custom user claim key is blank or invalid |
| `IDENTITY_SOURCE_UNRESOLVABLE` | 400 | Identity derived source could not be resolved from the principal |
| `IDENTITY_STAMP_REQUIRED` | 400 | Service role omitted a required identity-stamped column |
| `SCHEMA_IDENTITY_COLUMN_NOT_BINDABLE` | 400 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `SCHEMA_SERVER_TIME_COLUMN_NOT_BINDABLE` | 400 | A named mutation's `values` / `set` / `setExpr` names a server-time column (**NativeClients, 0.4.0**) |
| `SCHEMA_VERSION_UNSUPPORTED` | 400 | (**Freeze-1, next train**) A schema document (`schema/apply`, `schema/diff`, a schema file read by the CLI or at start, an `--env` overlay, a dump's schema) carries a `version` that is not the integer `1` (`0`, `2`, `"1"`, `1.5`, `null`). A document with no `version` is version `1`. Nothing is applied. `error` names the value found, its pointer (`/version`) and the version this build reads. It is checked before the document's other members are read. Fix: write `"version": 1`, or use the server and CLI that match the document. |
| `SCHEMA_UNKNOWN_MEMBER` | 400 | (**BL-1460, 0.14.0**) A schema document (`schema/apply`, `schema/diff`, their request bodies, a schema file read by the CLI or at start, an `--env` overlay) has a member the format does not have, or a known member in another case: member names are case-sensitive. Nothing is applied. `error` names every such member with its JSON pointer and, when one is close, the member meant: `unknown member 'nulable' at /tables/orders/columns/status; did you mean 'nullable'?`. At most 20 are listed, then `and N more.`; a name over 64 characters is cut to 64 plus `…` and gets no suggestion. Fix: rename or remove the member. Before, it was dropped without a word. A member of a request body outside a schema document — a table create, a materialized-query create, a removed access-model member — is `REQUEST_MEMBER_UNKNOWN` |
| `SCHEMA_OVERLAY_MEMBER_NOT_ALLOWED` | — | (**BL-1460, 0.14.0**) An environment overlay (`<base>.<env>.json`) carries a member the merge does not apply: anything but `$schema`, `extends`, `settings.durability` and an existing table's `policy` and `durability`. Raised where an overlay is read (`aouda plan`, the CLI's `--env`, the start's `SchemaEnvironment`), not by an HTTP endpoint; `aouda plan` and the start report it as the finding `SCHEMA_OVERLAY_INVALID` ([Declaration Finding Codes](plan-codes.md)). Fix: move the member to the base file. Before, it was dropped |
| `WRITE_CONCERN_UNSUPPORTED_FOR_DURABILITY` | 400 | `writeConcern` `majority` or `all` (asked, or the table's or database's default) on a database at durability `os`; `details`: `database=… writeConcern=… durability=os`. Nothing is inserted |
| `EXPRESSION_OVERFLOW` | 400 | (**BL-1481, 0.15.0**) A `setExpr`, or a derived column's expression, overflowed 64-bit integer or 18-digit decimal arithmetic for a row; nothing written |
| `TRANSFORM_DERIVED_READONLY` | 400 | Caller supplied a value for a derived column (including an identity or server-time stamp). At `…/bulk-load/:append`, also when `set-identity` was removed from a table's transform since `:begin` and a frame carries a value in such a column |

#### State Errors (4xx)

| Code | HTTP Status | Description |
|------|-------------|-------------|
| `MISDIRECTED_REQUEST` | 421 | Request sent to wrong server based on **role** (read preference). Distinct from `TOKEN_FETCH_PRIMARY`. |
| `READ_ONLY` | 503 | A write reached a node that does not accept writes (a replica). Send it to the primary. (**Freeze-1, next train**) This is the code every write route answers on a replica; `WRITE_NOT_ALLOWED`, which this reference listed, was never sent and is deleted. |
| `NOT_PRIMARY` | 421 | Server is not the primary |
| `PROMOTE_REFUSED` | 409 | An operator's promote changed nothing; `details.reason` says why ([promote](#post-adminclusterpromote)) |
| `STEP_DOWN_REFUSED` | 409 | A switchover did not step down: `not primary`, `replica behind` with `details.databases`, or `check failed`; `details.writable` says whether the node is still the writer of its term, `details.demotedBy` why not |
| `REPLICA_APPLY_STOPPED` | 503 | This node's copy of the database is a replica whose apply is stopped: a frame of its log could not be applied, or its stream failed its integrity check twice at one position. Every read of the database is refused here — no answer is served from a state the node knows is behind a frame it cannot apply. The message names the database, the position and the cause; no `Retry-After`, and the SDKs do not retry it: read from the primary or another member. An operator removes the cause and restarts the node (the apply retries from its replay position), or bootstraps the database again. [`GET /admin/replication/status`](#get-adminreplicationstatus) shows the stop, and `/health` reports the node unhealthy. |
| `REPLICATION_MODE_CHANGE_REFUSED` | 409 | On a member of a replica set, a declaration would change an existing database's `replicationMode`. The message names the database and both modes. Drop it and create it again in the mode you want. |
| `REPLICA_SET_ROOT_BUDGET_EXCEEDED` | 409 | On a member of a replica set, a database create (`POST /api/databases`), a restore or a declaration reload would make a member hold more replicated databases — live ones, and dropped ones a member still keeps until every member holds the drop — than every election message can carry (the status route's `rootBudget`, 256). The message names the change and the counts (this node's, and the most another member reported). Nothing was changed. Drop a replicated database you no longer need, or create the new one node-local (`replicationMode: DoNotReplicate`); a declaration reload answers it as the finding of `422 RELOAD_REFUSED` ([plan codes](plan-codes.md)). |
| `WRITE_CONCERN_TIMEOUT` | 504 | A write's concern was not achieved in its timeout. Also a database's drop or create, or a restore, on a replica set's primary that a majority did not acknowledge in time: it is done on that member, and a failover before a majority holds it can undo it. Every data route waits for its concern — a row write, a named mutation, edges, a seed — and so does an operator's change to the access model, at its auth database's concern: a principal, role, OIDC trust, native client or signup setting written, a key or limited key minted, a credential revoked or deleted, an administrator ending a user's sessions or setting a user's password or MFA factor — and a holder's own revocation: a sign-out, one of the caller's sessions ended, the caller's own password changed; a sign-in flow's own records (a session begun or refreshed, the holder's own profile, an MFA step, a password-reset or invite token) are not waited for — and on the WebSocket write stream it is the `error` that ends the stream: the frame it names was written, and is not acknowledged. |
| `WRITE_CONCERN_UNSUPPORTED_FOR_DURABILITY` | 400 | A write asked `writeConcern` `majority` or `all` on a database at durability `os` (or a table's or the database's default is so); nothing was written. A table created or altered with such a default in an `os` database is refused the same way, and a declared `os` database with one refuses the start. |
| `TOKEN_MALFORMED` | 400 | Consistency token undecodable, empty, or wrong version (a 42-character version-1 token: `version 1 found, 2 expected`). Error body/header carry the node's observed token. Both SDKs forget the stored token. |
| `TOKEN_FOREIGN_DATABASE` | 400 | Token issued for a different database. Do not retry the same string. |
| `TOKEN_EPOCH_SUPERSEDED` | 409 | The token is not on the branch this node holds: failover or a crash lost the write, a point-in-time recovery undid it, or the database was restored, wiped or re-created (another WAL root). (a token of a future term is no longer superseded — it waits like any token not yet applied.) **Never waited.** Do not retry the same token; both SDKs forget it. |
| `TOKEN_UNSATISFIED` | 409 | Token or lag budget still unmet after `waitMs` (or immediately when `onExceeded=fail`). Never a stale answer. (**ADR 0072, 0.14.0**) On a read of a table with an `Expression` column the wait is for the formula maintainer to recompute every commit up to the token, and it is `TOKEN_UNSATISFIED` whatever `onExceeded` says. |
| `TOKEN_FETCH_PRIMARY` | 421 | Replica cannot satisfy the freshness contract; retry against the current primary (`GET /admin/replication/topology`). Server does not proxy. |
| `FORMULA_TOKEN_REQUIRES_PRIMARY` | 421 | (**ADR 0072, 0.14.0**) A consistency token on a read or subscribe of a table with an `Expression` column reached a replica, which computes no formulas and cannot judge it. Send the read to the primary, or read without a token. |
| `FORMULA_NOT_MAINTAINED` | 503 | (**ADR 0072, 0.14.0**) This node's formula maintainer is not running (a branch, a server whose replication role is not resolved yet, a promoted node until BL-1441 is fixed), so it cannot wait for the formulas. Read here; wait on the primary. Not a sign of overload: the SDKs do not retry it. `explain` is refused too on a node that serves a replica's rows — a replica, or a promoted node until BL-1441 is fixed (**BL-1511, 0.15.0**). Explain on the primary. The [what-if evaluation](#evaluate-a-what-if-formula-cells) is refused on a node that serves a replica's rows or does not maintain formulas, before its body and before any token is judged. |
| `EXPR_CELLREF_NOT_ALLOWED` | 400 | (**ADR 0072, 0.14.0**) A `cellRef` node outside a formula (the value of an `Expression` column): in a `setExpr`, a derived column, a named query or mutation, a `select` expression or a materialized query's output. |
| `FORMULA_COLUMN_INVALID` | 400 | (**ADR 0072, 0.14.0**) An `Expression` column's declaration, or a later change to its table, breaks a rule of the column type (the Expression column nullable and plain; its driven column a nullable scalar of the same table that nothing else computes or drives; the table with a strict primary key, an ordinary table). The message names the table, the column and the rule; nothing was changed. See [Formulas](../guides/formulas.md#the-column). |
| `FORMULA_INVALID` | 400 | (**ADR 0072, 0.14.0**) A formula is not one valid expression: it does not parse, uses a `param`, an unknown function or operator, a type its driven column cannot hold without loss (the message says what to write, e.g. `round(x, 2)`), is computed by a `setExpr`, or arrives through a transform. The message names the row; nothing was written. |
| `FORMULA_REFERENCE_INVALID` | 400 | (**ADR 0072, 0.14.0**) A formula's `cellRef` names a table that does not exist or a formula may not read (an edge table, an engine table, a materialized query's result over a formula table), a column that does not exist or is an `Expression` column, or a key value no row can hold. |
| `FORMULA_REFERENCE_NOT_PRIMARY_KEY` | 400 | (**ADR 0072, 0.14.0**) A `cellRef`'s key, after the shorthands are resolved against the formula's own row, is not exactly its table's full strict primary key; the message names the key. |
| `FORMULA_CYCLE` | 400 | (**ADR 0072, 0.14.0**) The formulas would read each other in a cycle; the message names its members in order. |
| `FORMULA_DEPTH_EXCEEDED` | 400 | (**ADR 0072, 0.14.0**) A chain of formulas, each reading the next, would be longer than 16; the message names it. |
| `FORMULA_LIMIT_EXCEEDED` | 400 | (**ADR 0072, 0.14.0**) The database would hold more than 100 000 formula cells. Remove formulas, or keep inputs as plain values. |
| `FORMULA_OVERRIDE_INVALID` | 400 | A [what-if evaluation](#evaluate-a-what-if-formula-cells) cannot take one of its overrides: an `Expression` column; a table or column that does not exist or that no formula may read; a row that does not exist **or that the caller may not read** (answered alike); a key that is not the table's full primary key; a value the column cannot hold unchanged (a `Decimal` as a JSON string, too many decimals), or `null` for a column that is not nullable; the same cell twice in a set. The message names the set and the override. Nothing was evaluated: fix or drop the override and send the whole draft again. |
| `SCENARIO_TABLE_INVALID` | 400 | A [scenario table](#the-scenario-table)'s declaration, or a change to one, breaks its fixed shape (a missing or mistyped fixed column, a primary key that is not `scenario, key, table, column`, an `Expression` column, a table that is not `Strict`, an edge or engine-owned table) or the attribute (it is fixed at create); or a scenario route names a table that is not a scenario table. The message names the rule. Nothing was changed. |
| `SCHEMA_HOLDS_INVALID` | 400 | A column's [`holds`](../guides/schema.md#a-column-that-holds-a-principal) marker breaks one of its rules: its value is not `principal` (spelled exactly), its column is not a `Guid`, or the column also declares `references`. Refused at `schema/diff` (plan) and `schema/apply` alike, naming the column; and by `PATCH …/tables/{name}/columns/{column}` when a type change or a `references` would break the rule on a column that holds a principal. Nothing was changed. Fix: declare `holds` on a `Guid` column without `references`, or drop the marker first (a schema apply). |
| `SCENARIO_LIVE_LIMIT` | 409 | A write would open a 17th **[live scenario](#live-scenario-tables)** in the database (16 at most, across all its live scenario tables; a name in two live tables counts twice). Nothing was written. Discard a live scenario you no longer need, or keep the draft in a scenario table that is not live. Not retried by the SDKs: waiting does not make room. |
| `FORMULA_EVALUATE_TOO_LARGE` | 400 | A [what-if evaluation](#evaluate-a-what-if-formula-cells) past a bound: more than 16 sets in a call, more than 1 000 overrides in a set, more than 100 000 formula cells to evaluate in a call (each refused before anything is evaluated), or its 10 s deadline (the call is stopped and nothing of it is answered). The message names the bound. Send fewer sets or overrides, or evaluate a smaller part of the model. |
| `FORMULA_REFERENCE_NOT_READABLE` | 403 | (**ADR 0072, 0.14.0**) A formula reads a row its writer may not read (no read access to the table, a row outside the writer's row or partition conditions, or a row that does not exist and cannot be judged on its key); also a server write that set a formula with no caller to check. The message names the formula row and the reference, never whether the row exists; nothing was written. Also a write of a row of a **[live scenario table](#live-scenario-tables)** by a caller who may not read a row the override's closure reads: the message names the override, never the hidden row. |
| `FORMULA_VALUE_WRITE_REFUSED` | 409 | (**ADR 0072, 0.14.0**) A write sets the driven column of a row whose formula is set after the write (a formula row's value is computed), or gives a formula and a value in one row. The whole statement is refused, naming the row. Write the formula as null in the same write to make the row an input. Also **any** write to a live scenario table's [values table](#live-scenario-tables) (insert, upsert, update, merge, delete, truncate, delete-before, bulk load): only the maintainer writes it; change the scenario's overrides instead. |
| `FORMULA_TABLE_REFERENCED` | 409 | (**ADR 0072, 0.14.0**) A DDL would break a formula's reference — drop or rename a table a formula reads, drop, rename or retype a column one reads, change such a table's primary key or loosen its uniqueness, change a formula table's key while it has formula cells, add an Expression column to a source table of a materialized query whose result a formula reads (any table on the query's chain, its upstream queries' sources included) — or change a driven column's type so a formula no longer fits. The message names the cells (through the table routes and `schema/apply`, where it is a failed entry). `TRUNCATE` is allowed. |
| `COLUMN_DROP_REFERENCED` | 409 | (unit S09g) A column drop (`DELETE …/columns/{c}`, Embedded's drop, or a schema apply's drop, where it is the drop's failed entry) is refused, **before anything changes**, because a **materialized query uses the column**: it is a key or the source's key, a filter predicate, a group key, an aggregate's input, a `first` / `last` order or tie column, a `pick`'s order or tie column or the window column — or the drop would leave a result with **no output column** — or (**Freeze-1, next train**) because an **access-policy statement's `where` reads it** (the same statements, in the same auth database, that refuse a rename: see `COLUMN_RENAME_REFERENCED`). A column a result only **carries** is not refused: the drop removes it from the result's list and the result is rebuilt without it (`409 MATERIALIZED_QUERY_RESULT_SCHEMA_STALE` until it publishes). The message names each definition and why (a statement by its holder, never by its `where` values; at most the first few, then *"and N more"*). Nothing was changed: drop, redefine or edit each definition named, then drop the column. |
| `SCHEMA_PK_DUPLICATES` | 409 | (**MqConverge, next train**) A drop of one of the primary key's columns (`DELETE …/columns/{c}`, Embedded's drop) is refused, **before anything changes**, because the key would become the rest of its columns and two rows share them. The message names the key it would become and one repeated key. Delete or update all but one row of each repeated key, or change the primary key, then drop the column again. In a schema apply it is the drop's `Failed` entry, whose reason begins with the code (the apply's own change of `primaryKey`, made before the drop, fails on the same rows: "Cannot set primary key on 'orders': …"). The code is also the `Failed` entry of a change of a table's key mode to `Strict` over repeated keys ([Primary-key indexing](../guides/pk-indexing.md)). (**MqConverge, next train**) Also a change of a primary-key column's type (`PATCH …/columns/{c}`, a schema apply, Embedded's `AlterColumnAsync`) in a `Strict` table, refused before anything changes, when two rows' keys would be one key at the new type (an `Int64` past 2^53 as a `Double`, `"1"` and `"01"` as an `Int64`). The message names the column, both types and one key at the new type. Delete or update all but one row of each such key, or keep the type. |
| `COLUMN_RENAME_REFERENCED` | 409 | A column rename (`PATCH …/columns/{c}` with `newName`, Embedded's `AlterColumnAsync` / `RenameColumnAsync`, or a schema apply's or branch merge's rename, where it is the rename's failed entry) is refused while a definition stored outside the catalog reads the column: a materialized query that names it (a query with no `select` is stored with its expanded column list, so it names each column it carries), a named query or named mutation that names it, or an access-policy statement whose `where` reads it or the new name. Nothing was changed (on the `PATCH` route, no other field of the request either). The message names each definition, a statement by its holder (role, principal, limited key's principal, the signup setting) and never by its `where` values. A rename does not rewrite these definitions: drop or redefine each, rename the column, then re-create them by the new name. |
| `TABLE_RENAME_REFERENCED` | 409 | A table rename (`PATCH …/tables/{name}`, Embedded's `RenameTableAsync`) is refused while a definition stored outside the catalog names the table: a materialized query that reads it or whose result it is, a named query that reads it (as its table or a join's), a named mutation of it, or an access-policy statement whose resource is `<db>/table/<name>` (a wildcard resource does not count) — the table's name, or the new one. Nothing was changed. The message names each definition, a statement by its holder. A table rename rewrites other tables' `references` and transforms' `to`, not these definitions: drop or redefine each, rename the table, then re-create them by the new name. |
| `DECLARED_IN_CONFIGURATION` | 409 | (**BL-1463, 0.16.0**) The call would change an object the declaration file declares — a declared database, the schema of a database that declares one, a declared principal, role, credential or `signup` setting. Nothing was changed; the message names the file and the JSON pointer. Change the declaration, then run `aouda reload`. See [One writer per declared object](#one-writer-per-declared-object) |
| `MQ_NOT_READY` | 409 | Token-bearing read or subscribe against a materialized query that is not `Ready` (building, rebuilding, or error). Distinct from `TOKEN_*`: retry with backoff; do not discard the token. (**MqConverge CT1, next train**) Not for a token the query covers: a query `Rebuilding` over a result it had published covers every token its `coveredThrough` reaches, and a read with such a token is served from that result at once; a newer token is still refused `MQ_NOT_READY` until the rebuild publishes. It is also the answer to any read of a result that is `Building` or `Error` — the result's own route, `/query`'s `from`, a join's source — with or without a token; a `Rebuilding` result is read. |
| `MQ_RESULT_REPLACED` | 409 | A read of a materialized query's result (`/query` naming it, a subscribe's snapshot as an `error` message) whose result was replaced while the read was starting and which could not follow it: the query was dropped and re-created with other columns, or its result was rebuilt more often than one read re-binds (four times). Nothing was read. Read again: the next read is bound to the query's current result. `@aouda/client` (`AoudaConflictError`) and `Aouda.Client` retry it under their retry policy. A subscription whose subscribe is refused it subscribes again, fresh, in both SDKs — five times (250 ms doubling) between two snapshots, then the code reaches the caller (before, the subscription ended). A query dropped and re-created under a subscription is another table: that subscription ends `TABLE_NOT_FOUND`, and is not subscribed again. Before, `/query` answered it `500 INTERNAL_ERROR` and the materialized endpoint `400 INVALID_REQUEST` |
| `FRESHNESS_CONTRACT_INVALID` | 400 | Unknown `onExceeded` (including `serveStaleAndRevalidate`), `waitMs` negative or above 30 000. |
| `FRESHNESS_LOOSENED` | 400 | Call site weaker than the named query’s declared budget, or non-`Primary` on fail-safe (name with no `freshness` block). |

#### Server Errors (5xx)

| Code | HTTP Status | Description |
|------|-------------|-------------|
| `SERVICE_UNAVAILABLE` | 503 | Service is temporarily unavailable. (**BL-944, 0.4.0**) Also the answer to a refusal no other code names: a request the server refused for capacity with no more specific code (`MEMORY_BUDGET_EXCEEDED`, `WAL_CAPACITY_EXCEEDED`, `WRITE_CONFLICT`) is `503 SERVICE_UNAVAILABLE` with `Retry-After: 10`, never a `500` — nothing was applied; retry after `Retry-After`. One `503 SERVICE_UNAVAILABLE` carries **no** `Retry-After`: a `DELETE`, `PATCH` or batch on an edge table whose buffered edges could not be sealed first (a flush failed) — nothing was changed, the server log names the failure, and no wait heals it |
| `SERVER_STARTING` | 503 | The server is still starting (replaying each database's log, then the auth bootstrap, the declared schema files, roles, keys and replication) and is not serving yet. (**BL-944, 0.4.0**) Carries `Retry-After: 5`; poll again after it (`GET /startup` is the probe for this). (**BL-1462, 0.14.0**) The port is open for the whole start, and this answers every caller but the health probes, loopback included |
| `SETUP_REQUIRED` | 503 | The server's data directory has never been set up and nothing is declared (no server key, no `a declared principal`), so it is in setup mode: only setup status, a local `POST /api/auth/setup` and the health endpoints (**BL-1462, 0.14.0**) are served. **No `Retry-After`**, deliberately — an operator ends setup mode, not time; create the first admin |
| `INTERNAL_ERROR` | 500 | An internal error occurred. Also the answer to a read of a cold segment whose column file is missing or short: it is refused instead of answered with nulls, and the server log carries `COLD_SEGMENT_UNREADABLE: table=<id> segment=<id> file=<path> found=<missing | n bytes | no pages> expected=<…>`; restore the database from a backup ([Backup and restore](../guides/backup.md)) |
| `WRITE_APPLIED_RESPONSE_FAILED` | 500 | (**Lead group 3 review, 0.6.0**) The server **applied** the write — an insert, update, delete or upsert on a table's `rows`, a `rows/batch`, a named mutation, a branch insert — and then failed while answering it: waiting for the write concern, building the answer, or running out of heap on the way out — and, for an update, a delete, a truncate or a merge, a failure to write its deletion masks (a full disk) **after** it committed: the write is durable and visible, and the next open replays its log frame — and, for an insert through an insert transform, a `tee`'s copy (or a route's second or later target) that failed after the ingress rows were committed: the ingress rows are stored, the copy may not be (`guides/insert-transforms.md`, "Failure semantics"); on `stream_rows` the error frame carries this code. No `Retry-After`. **Do not re-send the request as-is**: it would apply the write again. Read the data to see its effect, and quote the `requestId` when reporting it. Such a failure used to be answered as a capacity refusal (`503 MEMORY_BUDGET_EXCEEDED` with `Retry-After`, "not applied"), which both SDKs re-send, so an insert could land twice. Also the answer when the request timeout fires after the write was applied — a `504 REQUEST_TIMEOUT` there said "not applied" — including a `rows/batch` whose timeout fired after some of its operations were applied (read the data to see which), and an edge insert (`…/edges`), which this code now covers too (**Freeze-1, next train**: the vector insert route this named is removed; a vector is a column of its row) |
| `MEMORY_BUDGET_EXCEEDED` | 503 | The server could not fit the request in memory now: the memory budget's queue refused it (`Retry-After` is the queue's estimate), or the managed heap hit its hard limit while serving it (`Retry-After: 10`, one sampling tick). The request was not applied; retry after `Retry-After`. (**WorkloadCore S17, 0.3.0**) Never a constant `Retry-After: 1`: every memory refusal carries the governor's estimate for its bytes at the queue's measured service rate, or `10` (the memory broker's next look, `T6`) before any rate is measured or when it has no estimate. (**BL-956, 0.4.0**) The estimate is at most **30 s** (it was 300 s): ask again then, and the next answer carries a fresh estimate. (**WorkloadCore S07, 0.3.0**: a heap exhaustion inside any request, and a query the read path refused, answered `500 INTERNAL_ERROR` before.) A bulk load's `:commit` whose failure came **after** the load's commit point is never this code: see the bulk-load `:commit` errors. (**BL-921, 0.3.0**) **Every endpoint answers a capacity refusal this way** — this code, or `WAL_CAPACITY_EXCEEDED` for the WAL's — never as the client's mistake or a server failure: inserting edges or vectors, reordering a table's columns or seeding a schema while the WAL was full answered `400 INVALID_REQUEST`, and other endpoints' catch-alls `500`. A statement that alone exceeds the read path's ceiling — one no retry can satisfy — is `400 STATEMENT_TOO_LARGE` instead, with no `Retry-After`; this code is the transient refusal, which a retry can satisfy once other work releases its memory. So is any request larger than the memory room itself (a write, a body, a bulk load's frame or opening grant): `STATEMENT_TOO_LARGE` at once, never this code. A request body that carries rows — `POST`, `PATCH` and `DELETE …/rows`, `rows/batch`, a named mutation, a branch insert, `schema/seed`, `…/edges` — is read under the memory budget **before it is parsed** (its buffer, and a JSON body's parse by its tokens, as an `:append` body is): with too little memory now it is this `503` + `Retry-After` before the body is decoded, nothing applied; a body of at most 64 KiB is asked for nothing, so a one-row write is still admitted from the reserve. It was parsed whole first, whatever its size. (**MqConverge, next train**) A table first read or written since the server started, whose hot segments the memory budget cannot load now, answers this code too, nothing applied; it answered `500` before. |
| `WAL_CAPACITY_EXCEEDED` | 503 | The WAL is at its refusal line (`T27`): writes to source tables are refused until retention brings it back under `T26`; a materialized result's maintenance is still admitted up to `MaxWalBytes`, so a result that is behind catches up and releases its WAL. Nothing was applied; `Retry-After` is the server's estimate from the measured reclaim rate. Retry after it. (**BL-956, 0.4.0**) It is at most **30 s**, and `10` before any reclaim is measured (it was up to 300 s). (**BL-921, 0.3.0**) Answered as this on every endpoint, where some answered `400` or `500` before. |
| `DISK_FULL` | 507 | The disk the request had to write to is full — the WAL, a bulk load's files, the backup target, (**MemExact, next train**) a `/query`'s spill directory (no room past `Aouda:Spill:FloorBytes`; only that query is refused). The request was **not applied** (a WAL write is cut back to where it started; a bulk load stops before its commit point; a backup publishes nothing). `Retry-After: 30`; there is no estimate of when an operator frees space. Answered by every write endpoint, a bulk load's `:commit` and `:append` (an `:append` once the job has failed with it), `POST /admin/backup/trigger`, and `POST /admin/backup/restore` before it changes anything, naming the bytes it needs and the bytes free, with no database name in the message. Retry after freeing space; no restart is needed — except when the full disk failed a WAL `fsync` (or the cut-back itself): the log then stops and answers `WAL_FAILED` until a restart. A **schema change** (a create, an added or altered column, a policy) refused by a full disk at its WAL append is the other exception: the catalog already holds it, so the log stops (`WAL_FAILED` for every later write) and the restart logs the change before the database serves — the change is there after the restart; read the schema before applying it again. The SDKs do not re-send a write refused with a `507` (a write is re-sent only after a refusal that proves it was not applied — the memory, WAL-capacity, server-at-capacity and start-up refusals — or a connection that never opened): it surfaces as the error; retry after `Retry-After`. (**MemExact, next train**) Nor do they re-send a read refused with a `507`, though a `/query` is otherwise re-sent after a transient failure: another attempt would fill the spill directory again. A `507` does not count towards an SDK's circuit breaker. |
| `RESIDENCY_PIN_REFUSED` | 409 | (**MemExact, next train**) A residency `pin` declared on a table's policy (a create's or a change's, `residency.<tier>.pin`) does not fit beside every other pin and reserve in the database's memory budget. `error` names the table, the tier, the bytes asked, the binding account, its charge and its limit. **Nothing was written** (a create: no table). Not retryable as it is: lower the pin, release another, or raise the database's budget. See [Residency per tier](#residency-per-tier). |
| `WAL_FAILED` | 503 | A write or an `fsync` of the database's WAL failed earlier, and the log refuses every write until the database is reopened — a later sync cannot prove the failed range reached the disk. The request was **not applied**. `Retry-After: 60`. Clears only at a restart of the server (or of the database); read the log for the first failure. The SDKs do not re-send a write refused with it (it is not among the refusals that prove "not applied" to them, above); retry after `Retry-After`. |
| `PROMOTION_INCOMPLETE` | 409 | `POST /api/databases/{db}/tables/{name}/promote-all-cold-for-update`: some of the table's cold segments were not promoted for update (a segment whose rows could not be loaded, or that a coalesce replaced meanwhile). The message gives the counts and `details` each segment's status; the segments that were promoted **stay promoted**, and a second call is idempotent. Before, such a call answered `200 { "promoted": n }` counting every attempt. A capacity refusal part-way keeps its own status and code and says how many were promoted before it |
| `DEMOTION_INCOMPLETE` | 409 | `POST /api/databases/{db}/tables/{name}:demote`: at least one of the table's eligible hot segments could not be demoted (its cold copy or its catalog change failed). The message gives the counts and `details` each segment's status and a failed one's reason; the segments that were demoted **stay demoted**, and a second call asks what is still hot |
| `MAINTENANCE_NOT_APPLICABLE` | 409 | A maintenance operation does not apply to its target and nothing was done: a flush or a demotion of a table of durability `memory` (its rows are never written to segments), a demotion of a `HotOnly` table (the demotion sweep would promote its segments back), a checkpoint of a database with no WAL. The message says which |
| `MAINTENANCE_TIMED_OUT` | 503 | A flush, demotion or checkpoint did not finish within the request's `timeoutSeconds` (default 30, at most 120) and was stopped there, with `Retry-After`. What it did stays done — rows flushed stay flushed, segments demoted stay demoted; a checkpoint stopped before its write moved no redo start. The message says what was done. Retry, with a longer `timeoutSeconds` if the work is large |
| `BATCH_PARTIALLY_APPLIED` | 503 | (**Lead group 3 review, 0.6.0**) `POST …/tables/{name}/rows/batch` only: operation `k` (`k` ≥ 1) was refused for capacity. Operations `0` to `k − 1` **were applied**; operation `k` and the ones after it were not. `details` names `appliedOperations=k`, `totalOperations=n` and the refusal's own code. **No `Retry-After`**, deliberately: re-sending the whole batch would apply its first `k` operations twice. Re-send only the remaining operations (`operations[k..]`) as a new batch. A refusal of operation `0` is still the plain `MEMORY_BUDGET_EXCEEDED` / `WAL_CAPACITY_EXCEEDED` with `Retry-After`: nothing was applied. It used to be that plain refusal whatever `k` was, which both SDKs re-send |
| `BATCH_ROW_DENIED_PREFIX_APPLIED` | 403 | (**BL-1303, 0.9.0; BL-1464, 0.16.0**, the renamed code) `POST …/tables/{name}/rows/batch` only: the row condition of the caller's statements refused operation `k` (`k` ≥ 1) after operations `0` to `k − 1` were applied. The refused row was not written; later operations did not run. `details` names `appliedOperations=k`, `totalOperations=n` and `refusalCode=AUTH_ROW_DENIED`. **No `Retry-After`**. Do not re-send the batch as-is. A refusal of operation 0 is `403 AUTH_ROW_DENIED` and applies nothing |
| `REQUEST_TIMEOUT` | 504 | The request ran past the server's request timeout (`Aouda:RequestTimeoutMs`, 30 s by default; the bulk-load `:append` / `:commit` and `:refresh` endpoints have their own, and (**MqConverge, next train**) so does a materialized query's create, which answers `202` rather than time out). A data write answered `504` — an insert, update, delete or upsert on a table's `rows`, a `rows/batch`, a named mutation, a branch insert, an edge insert — **applied nothing**: the timeout is honoured only before the write's commit point, so it is safe to retry. A write the server had already applied when the timeout fired is answered `500 WRITE_APPLIED_RESPONSE_FAILED` instead (do not re-send it). Before, a timeout inside a table, branch, database, graph, vector or query endpoint was answered `500 INTERNAL_ERROR` "Failed to …", which a client could not tell from a bug, and an applied write that then timed out was answered `504`. (This row used to name the code `TIMEOUT`; the server has always sent `REQUEST_TIMEOUT`.) |

**`Retry-After` is readable from a browser (**architecture review, 0.3.0**).** Every CORS policy exposes it, so a
browser client can honour it on a 429 or 503 as a server-side client does — the back-off the ingest and capacity
design relies on. Before, it was not exposed and a browser read `null`.

#### Named-query, streaming, and data-plane errors

These also appear as WebSocket `error` `code` values where noted.

(**BL-944, 0.4.0**) **A refusal on a WebSocket is its own code.** A `stream_rows` write, a subscription's snapshot and a
subscription's permission read that the server refused for capacity answer `MEMORY_BUDGET_EXCEEDED`, `WAL_CAPACITY_EXCEEDED`, `DISK_FULL` or `WAL_FAILED`
(message ending "retry after N s"), and a write conflict `WRITE_CONFLICT` — wherever the refusal arose. A snapshot or a
`stream_rows` statement that alone exceeds the read path's ceiling answers `STATEMENT_TOO_LARGE`, its message ending with the remedy
and no "retry after". Before, a wrapped refusal
or a heap exhaustion was `INVALID_REQUEST`, a refused snapshot `SNAPSHOT_FAILED` and a refused permission read `PERMISSION_REVOKED`
(the subscription is still denied when its permissions cannot be read; only the code changed).

| Code | HTTP / WS | Description |
|------|-----------|-------------|
| `NAMED_QUERY_DEPRECATED` | 200 warning | Hash is deprecated; execute/subscribe still succeeds. `warnings[]` includes `hash` and optional `sunsetAt`. |
| `NAMED_MUTATION_DEPRECATED` | 200 warning | Same for named mutations |
| `NAMED_MUTATION_UNCAPPED_DELETE` | 400 (schema apply) | Named-mutation delete is missing a numeric `limit` cap |
| `NAMED_MUTATION_RETURNING_STAR` | 400 (schema apply) | Named-mutation `returning` contains `*` |
| `NAMED_MUTATION_VALUE_NODE_INVALID` | 400 (schema apply) | A `values` / `set` entry is an object node that is neither `{ "param": "<name>" }` nor `{ "value": <literal> }` |
| `NAMED_MUTATION_RETURNING_OVERFLOW` | 400 | `RETURNING` would exceed `MaxReturningRows` (execute-time; fail closed) |
| `DUPLICATE_PRIMARY_KEY` | 409 | *BL-636, 0.1.37.* An insert named a primary key a live row already holds. `details` carries the offending key. Use `op: "upsert"` (named mutation) or `mode: "upsert"` (write-stream) when the write is meant to replace. Previously surfaced as `500 INTERNAL_ERROR` |
| `UPSERT_REQUIRES_PRIMARY_KEY` | 400 | (**Freeze-1, next train**) An upsert named a table that has no primary key: a named mutation's `op: "upsert"` (refused at schema apply too, with this code), a write stream opened in `mode: "upsert"` (an `error` message at the open), the SDKs' `UpsertAsync`. Nothing was written. It was an insert, and two upserts of one key left two rows. Give the table a primary key, or insert |
| `WRITE_CONFLICT` | 409 | (**BL-881, 0.3.0**) A DELETE or UPDATE (table `PATCH` / `DELETE` rows, `rows/batch`, a named mutation) did not commit: it re-checks the rows it matched at its commit and runs again from its scan when another writer changed one, and another writer kept deleting or rewriting them through all 16 of its attempts. Nothing of it was applied (in `rows/batch`, the operations before it were). Retry the request with backoff. Also answered when a write read a table's key mode while an ALTER of that mode began ("… read its key mode as …"); when a write read a column's name or nullability before a rename or a nullability change of it (`PATCH …/columns/{c}`) and was admitted after it ("… read its columns before column 'k' was renamed 'kk'"), when that change itself waited 60 s for the table's writes in flight ("… waited 60s for the writes in flight on it"); (**MqConverge, next train**) when a write read a column's type or the table's primary key before a change of it ("… read its columns before its primary key was changed", "… read its columns before column 'k' changed type from Int32 to Int64"), and when a primary-key change (its columns, a key column's type, or a drop of one of its columns) waited 60 s for the table's writes in flight or for its flush in flight ("… waited 60s for the flush in flight on it"); when a write found the table's write buffer still busy with an earlier batch, so a column added or changed could not be brought level in it within 5 s ("… is still writing an earlier batch …"; it was `500 INTERNAL_ERROR`); and when a table that names its rows by logged id holds buffered rows whose logged ids are not known and flushing them was refused ("… logged ids are not known …"); and when a change of a column's default or nullability could not flush the rows the table buffered before it in four attempts ("… still holds rows buffered before this change after four flushes …" — the change first writes them to segments by the rule they hold, so a crash cannot replay them by the new one): nothing was applied; retry. Previously surfaced as `500 INTERNAL_ERROR`. The C# SDK raises it as `AoudaRequestException` (`StatusCode` 409, `ErrorCode` `WRITE_CONFLICT`) and does not retry it itself. An admin auth write that keeps conflicting answers it in the auth payload shape |
| `NAMED_QUERY_UNCAPPED_LIMIT` | 400 (schema apply) | Named query has no capped `limit`: `spec.limit` is neither an integer in 1–10 000 nor a `param` whose declaration has a `max` in that range; likewise an `offset` parameter with no `max` |
| `NAMED_QUERY_COUNT_UNBOUNDED` | 400 (schema apply) | `count: true` but the definition is not cost-bounded (joins, a `group`, `distinct`, or uncovered partition keys) |
| `NAMED_QUERY_OPTIONAL_PREDICATE_INVALID` | 400 | An `ifParam` outside a named definition (`path` at it: on `POST …/query`, or in a write's `where` outside a named mutation), or not in a conjunct position — under `or`, `not`, `conditional`, a join's `on` or a `select`. **`params.<name>.required` defaults to `true` when omitted**, except for a parameter that only an `ifParam` names or that is the `limit` / `offset` parameter: write `"required": false` explicitly for any other optional argument. See [Optional predicates](../guides/named-queries.md#optional-predicates-ifparam) |
| `NAMED_QUERY_IDENTITY_PARAM` | 400 (schema apply) | Parameter name collides with an identity-derived value |
| `NAMED_QUERY_PROJECTION_REQUIRED` | 400 (schema apply) | Named query's `spec` omitted `select`: a definition names its outputs |
| `NAMED_QUERY_TOO_MANY_JOINS` | 400 (schema apply) | Join count exceeds cap (default 3), at `/…/spec/joins` |
| `JOIN_KEY_TYPE_MISMATCH` | 400 | A join's two key columns have types that can never compare (see [Joins](#joins)). Also raised by `schema apply` for a named query, and by a named-query subscribe as an `error` message. Join on comparable types, or store the key in one type on both tables. |
| `MATERIALIZED_QUERY_NEEDS_SOURCE_KEY` | — (schema apply) | A primary-key change would leave a `topNPerGroup` materialized query without a source key. In schema apply it is a `Failed` entry whose `reason` starts with the code. No retry satisfies it: drop the named `topNPerGroup` queries first, or keep a primary key. |
| `BRANCH_TABLE_UNAVAILABLE` | 409 | A branch query or insert named a table the database dropped (or, for a materialized query's result, rebuilt into a new table) after the branch was created. Create a new branch to read the current table; the branch's other tables answer as before. |
| `NAMED_QUERY_COST_EXCEEDED` | 400 (schema apply) | Persist-time cost `1 + joins` exceeds cap (default 8) |
| `NAMED_QUERY_SUBSCRIBE_REQUIRED` | WS error | Data-plane `subscribe` without a named-query `"name"`. By design: the data-plane cannot compose a query (ADR 0040 C-2). Subscribe by name, or send the table subscription (`spec`) to the **admin** listener with a credential whose statements allow it |
| `NAMED_QUERY_SUBSCRIBE_FILTER` | WS error | A subscribe carries both a named query's `name` and an ad hoc `spec`: a named subscribe takes no ad hoc query |
| `NAMED_QUERY_SUBSCRIBE_MUTATION` | WS error | Subscribe `"name"` addresses a named mutation |
| `DATA_PLANE_WRITE_STREAM` | WS error | Data-plane `stream_open` / `stream_rows` / `stream_close` |
| `SUBSCRIPTION_LIMIT_EXCEEDED` | WS error | Per-connection 32, per-identity 128, the same cap for every principal (**BL-1464, 0.16.0**; the numbers are **BL-1383, 0.11.0**). There is no larger cap for one kind of credential. The message names the cap, the count and the setting. A `subscribe` that re-sends a held `id` replaces it and is never refused by the cap (**BL-1383, 0.11.0**) |
| `SUBSCRIPTION_EMBARGO_RESET` | WS error | (**BL-418, 0.9.0**) An embargoed subscription ended and was removed: more changes were held back than `Aouda:Streaming:EmbargoHoldMaxEvents` (default 100 000) — at subscribe, the rows still inside the embargo already exceed it (narrow the filter) — or the caller's embargo on the table changed. Subscribe again, fresh (no `resume_from`); `@aouda/client` does this once per snapshot it receives |
| `RESUME_STREAM_NOT_CURRENT` | `resume_outcome` reason | (**Freeze-1, next train**) Not an error: a resume named a `resume_stream` that is not the database engine's stream now (the engine was opened again since, or the string is no stream this server issued). A fresh snapshot follows. See [`resume_outcome`](#resume_outcome) |
| `RESUME_EXPIRED` | `resume_outcome` reason | (**Freeze-1, next train**) Not an error: the stream is current, but the table's history no longer holds the resume point (below its history floor, or before the oldest event the replay buffer keeps). A fresh snapshot follows |
| `RESUME_EMBARGOED` | `resume_outcome` reason | (**Freeze-1, next train**) Not an error: the caller has an embargo on the table, whose events are held by row time, not by version, so no point can be replayed. A fresh snapshot follows |
| `DURABLE_SUBSCRIPTION_RESERVED` | WS error / long-poll 400 | (**Freeze-1, next train**) A name durable subscriptions (a later 1.x release, ADR 0020 `CS-7`) will take: the `subscribe` member `slot`, the `unsubscribe` member `drop_slot`, or the client message type `ack`. Refused by name, at its `path` for a member; nothing is registered, and an `unsubscribe` refused so leaves its subscription live. Not retryable: resume with `resume_from` and `resume_stream` |
| `SUBSCRIPTION_DATABASE_REPLACED` | WS error | The subscription ended because its database's engine was replaced: a set restore (sent when the restore has finished, whether it succeeded, failed or was cancelled), an unquarantine, a drop and create, or a replica's checkpoint install. Sent once, after the last snapshot page (instead of `snapshot_complete` when the snapshot was still being sent, or right after a `snapshot_complete` already on its way); the code is the database's state when the end is sent, so a quarantine or a drop that is undone at once can end with this code too; the connection stays open and the subscription's limit slot is free. Subscribe again with **no** `resume_from`: a fresh snapshot, whose versions may be lower than those held. `@aouda/client` and `Aouda.Client` do this by themselves, five times at most between two snapshots (0, 250, 500, 1000, 2000 ms). See [When the database is replaced](../guides/real-time.md#when-the-database-is-replaced) |
| `DATABASE_QUARANTINED` | WS error | At a `subscribe`: refused, the database is quarantined. On a live subscription: it ended — its database was quarantined, or did not open after a restore. Not sent again; the connection stays open |
| `DATABASE_NOT_FOUND` | WS error | At a `subscribe`: refused, the database is not open. On a live subscription: it ended — its database was dropped, or (a replica's checkpoint) did not open again within 60 seconds. The connection stays open |
| `TABLE_NOT_FOUND` | WS error | At a `subscribe`: refused, the table does not exist. On a live subscription: it ended — its table was dropped or renamed, or its materialized query dropped. Sent once, after the last snapshot page; the connection stays open. A table made again under the name is another table: subscribe again once it exists. A materialized query's publication never sends it |
| `SLOW_CONSUMER` | WS close / long-poll `error` | Buffered-bytes high-water mark; reconnect and subscribe fresh (not a `gap`). The frame has no `id`: it ends the connection, and every subscription on it. Over long-poll it is the last message a poll hands over when the session's queue (`LongPollMaxQueuedMessages`) is full, after everything queued before it; the next poll is `404 SESSION_NOT_FOUND`, and a message sent to `…/send` once the session has ended is answered `202` and not handled (a write stream's frame is not written). Both SDKs reconnect and subscribe fresh. Up to 0.17 a full long-poll queue dropped its oldest message silently. A snapshot's pages and its `snapshot_complete` are not what fills that queue: they are counted apart, against what the session's subscriptions may need at once (`MaxSubscriptionsPerConnection` × (`MaxSnapshotRows` / `SnapshotPageSize`, rounded up, + 1) messages), so resubscribing every subscription after a reconnect, or a small `SnapshotPageSize`, no longer ends the session; changes, acks and errors are still bounded by `LongPollMaxQueuedMessages` — and (**MemExact, next train**) by `SlowConsumerMaxBufferedBytes` (1 MiB), the WebSocket's byte bound: a change that would take the queued changes, acks and errors past it waits for a poll to take messages, and ends the session the same way when no poll takes anything for `LongPollWaitTimeout` (25 s), so a client that does not poll is no longer held a thousand wide rows, and one that polls is not cut by one large commit; with nothing queued a message of any size is queued |
| `CONFLATE_NOOP` | `snapshot_complete` warning | `conflate` is set without `collapse_inserts` and the key is not the table PK (insert-only no-op). Subscribe still registers. |
| `MQ_NOT_READY` | 409 / WS error | Materialized query is not `Ready`; watermark cannot satisfy a token. Retry; do not treat as a dead token. A read of a result that is `Building` or `Error` is refused it, token or not. A subscription refused it subscribes again by itself in both SDKs, five times (250 ms doubling) between two snapshots, then the code reaches the caller (`Aouda.Client` now; `@aouda/client` before). |

#### Protocol Errors

| Code | HTTP Status | Description |
|------|-------------|-------------|
| `PROTOCOL_VERSION_UNSUPPORTED` | 400 | The request named another protocol version than the server's, or named one badly (empty, repeated, not a plain integer). No `Retry-After`; terminal for both SDKs. Was `UNSUPPORTED_VERSION` |
| `IDEMPOTENCY_KEY_HEADER_UNSUPPORTED` | 400 | The request carried an `Idempotency-Key` header, which this server does not honour; nothing of it was read or applied (**Freeze-1, next train**). No `Retry-After`; never retried by either SDK. Remove the header. A route that takes an idempotency key takes it as the body member `idempotencyKey` (a bulk load's `:begin`). |

---

## Endpoints

### Database Catalog API

#### `GET /api/databases`

Lists databases visible to the caller.

**Credentials:** `manage` on `server`. No credential on the admin listener is `401 AUTH_CREDENTIAL_MISSING`. A credential whose statements do not include that `manage` is `403 AUTH_POLICY_DENIED`. `AUTH_KEY_ROUTE_MISMATCH` is not produced.

**Query Parameters:**

| Param | Values | Description |
|-------|--------|-------------|
| `include` | _(omitted)_ | **Default.** Returns only operator-facing databases (`isInternal == false`). Hides internal infrastructure databases such as `_serverauth` and `_settings`. |
| `include` | `internal` | Returns **all** databases including internal infrastructure databases. Used by the Admin → Databases management view. |

**Response body** (`200 OK`):

```json
{
  "databases": [
    {
      "name": "myapp",
      "state": "Active",
      "createdAt": "2026-06-26T10:00:00.0000000Z",
      "options": {
        "maxMemoryShareBytes": null,
        "memoryWeight": 1,
        "durability": "strict",
        "replicationMode": "Replicate"
      },
      "isInternal": false,
      "isAuthDatabase": false,
      "authDatabaseKind": "none",
      "auth": {
        "enabled": false,
        "database": null
      }
    }
  ],
  "count": 1
}
```

**Response metadata fields:**

| Field | Type | Description |
|-------|------|-------------|
| `isInternal` | `boolean` | `true` for Aouda-owned infrastructure databases (`_serverauth`, `_settings`). These are hidden from the default list and are not data-explorer targets: no wildcard statement (`*`, `*/*`, `*/table/*`, `*/query/*`, …) reaches their tables or named artifacts, and no data route reads or writes `_settings` for any caller, `admin` included (`403 AUTH_TABLE_SECRET` / `403 AUTH_TABLE_READ_ONLY`). Up to 0.18.0 the built-in `reader` read `_settings` (the email and SMS providers' API keys) and `writer` wrote it. See [Internal databases](../auth/authorization.md#internal-databases). |
| `isAuthDatabase` | `boolean` | `true` if this database holds an auth database's tables (`_principals`, `_roles`, …). Application auth databases (`_auth`, `auth`, …) have `isInternal: false`. **Their tables are not ordinary tables**: no wildcard statement reaches them (only one that names the auth database, `auth/*` or `auth/table/…`), a table that holds a secret column is read by no data route (`403 AUTH_TABLE_SECRET`), no data route writes one (`403 AUTH_TABLE_READ_ONLY`), and their schema cannot be changed. Up to 0.18.0 they were browsable and writable like any table. See [Auth databases' tables](../auth/authorization.md#auth-databases-tables). |
| `authDatabaseKind` | `"none"` \| `"server"` \| `"application"` | Identifies whether **this** database is an auth store. `"server"` is the server-level admin auth database (`/api/auth/_serverauth/...`). `"application"` is an end-user auth database. `"none"` for regular data databases — this does **not** mean the data DB is unlinked. |
| `auth.enabled` | `boolean` | `true` when this database is linked to an auth database. Always present on list/get/create. |
| `auth.database` | `string` \| `null` | Linked auth database name, or `null` when unlinked. |
| `auth.keys` | omitted | Create, get and list omit `keys`. Linking a database mints no key (**BL-1464, 0.16.0**). A key is minted on a principal. |
| `options.memoryWeight` | `number` | The database's relative weight in the split of the server's memory budget between databases: `1` unless a declaration or [`PATCH /api/databases/{db}`](#patch-apidatabasesdb) set it. |
| `options.durability` | `string` | The level the database **runs at** while it is open, else the one it will open at (the registry's). A declared level is in force from the restart that reads it; before, the engine kept the last start's level for one more restart while this member already said the new one. |

**Internal database definition:**

Aouda-owned infrastructure storage that is not an operator or application data target. Managed via dedicated admin APIs (`/api/auth/_serverauth/...`, `/admin/config`, `/admin/notifications`), not the data-explorer dropdown.

| Database name | `isInternal` | `isAuthDatabase` | `authDatabaseKind` | Admin surface |
|---------------|:-----------:|:-----------------:|:-----------------:|---------------|
| `_serverauth` | `true` | `true` | `"server"` | `/api/auth/_serverauth/...` ([Access routes](#access-routes)); its data routes answer `401` |
| `_settings` | `true` | `false` | `"none"` | `/admin/config`, `/admin/cluster`, `/admin/notifications`, the backup routes. No data route reads or writes it, whoever asks |
| `myapp` (data) | `false` | `false` | `"none"` | Data explorer |
| `auth` (app auth) | `false` | `true` | `"application"` | `/api/auth/auth/...`; the tables without a secret column through a statement that names `auth` |

**Filtering rule:**

```
Default list: include iff isInternal == false
?include=internal: include all (no filter)
```

**Breaking change note:** Clients that previously listed `_serverauth` or `_settings` from the default `GET /api/databases` response will no longer see them. Use `?include=internal` to retrieve the full catalog.

---

#### `GET /api/databases/{name}`

Direct lookup of a specific database by name. Returns the database if it exists and is still serving, regardless of `isInternal`, except `_settings`, which no caller reads through a data route (`403 AUTH_TABLE_SECRET`; it is listed by `?include=internal`).

**Credentials:** `read` on every table of that database. A wildcard statement no longer gives it for an auth or internal database ([Auth databases' tables](../auth/authorization.md#auth-databases-tables), [Internal databases](../auth/authorization.md#internal-databases)). Listing databases is a different ask (`manage` on `server`). No credential on the admin listener is `401 AUTH_CREDENTIAL_MISSING`.

**Metadata-only.** `auth` is always an object — `enabled` and `database`. `keys` is omitted. `auth.enabled: false` means unlinked; do not treat a missing or null `auth` as the signal (older servers omitted it).

**Success (200):**

```json
{
  "name": "myapp",
  "state": "Active",
  "createdAt": "2026-06-26T10:00:00.0000000Z",
  "options": {
    "maxMemoryShareBytes": null,
    "memoryWeight": 1,
    "durability": "strict",
    "replicationMode": "Replicate"
  },
  "auth": {
    "enabled": true,
    "database": "auth"
  },
  "isInternal": false,
  "isAuthDatabase": false,
  "authDatabaseKind": "none"
}
```

`options.durability` is the database's durability level — `strict`, `os`, `unlogged` or `memory` (**Lead S26, 0.6.0**; it replaces the boolean `options.enableWal`, which is gone). See [Write Path Durability](../guides/write-durability.md).

`authDatabaseKind: "none"` on this payload is expected for a **data** database. Linkage is `auth.enabled` / `auth.database`.

**Waiting for a database to be usable:** poll this endpoint until **200** and `state=Active` (or use `/ready` for process readiness, then this for the named DB). Do not wait on `GET /health`.

**Error responses:**

| Status | Code | Condition |
|--------|------|-----------|
| `404` | `DATABASE_NOT_FOUND` | Unknown name, already dropped, or `Dropping` (engine already unrouted). You cannot poll `state` on a dropping name — 404 means it is gone from serving. List may still show `Dropping` until background cleanup finishes. |
| `401` | `AUTH_CREDENTIAL_MISSING` | No credential on the admin listener. A bad credential is `AUTH_KEY_MALFORMED` or `AUTH_CREDENTIAL_INVALID`. `UNAUTHORIZED` is not produced |

---

#### `GET /api/databases/{db}/token`

This node's current consistency token for the database (what a subsequent `AtLeast` read would wait for).

**Success (200):**

```http
HTTP/1.1 200 OK
X-Aouda-Token: 01a1b2c3d4e5f60708090a0b0c0d0e0f10111213
```

```json
{
  "database": "appdb",
  "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213"
}
```

Unknown database → 404 `DATABASE_NOT_FOUND`. Requires read authorization when the database has auth enabled.

---

#### `POST /api/databases`

Creates a new operator-facing database. The `isInternal` flag cannot be set by clients — it is always `false` for user-created databases. Internal databases are only created by Aouda bootstrap services.

**Credentials:** `manage` on `server`, the same ask as [`GET /api/databases`](#get-apidatabases). A credential without it is `403 AUTH_POLICY_DENIED`. `AUTH_KEY_ROUTE_MISMATCH` is not produced. Declaring the database in `aouda.json` is how a process creates one without this call.

**Request body:**

```json
{
  "name": "myapp",
  "durability": "strict",
  "replicationMode": "Replicate",
  "maxMemoryShareBytes": null,
  "schemaEvolution": "inferred",
  "kind": "data",
  "auth": { "enabled": true }
}
```

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| `name` | string | Yes | Database name. |
| `durability` | string | No | The database's durability level (**Lead S26, 0.6.0**): `strict` (default — WAL written through before a write is visible), `os` (WAL written to the operating system, not forced to disk), `unlogged` (no WAL; (**Lead S26c, 0.6.0**) emptied by an open that does not follow a clean close if it was being changed), `memory` (no WAL, no data files). Lower case, exactly these four: anything else — `"Strict"`, `"MemoryOnly"`, `"everysec"` — is **400** `INVALID_REQUEST` naming the four levels. Read at every open; tables that name no level inherit it. See [Write Path Durability](../guides/write-durability.md#durability-levels-lead-s26-060). |
| `replicationMode` | string | No | `Replicate` (default) or `DoNotReplicate`. |
| `maxMemoryShareBytes` | number \| null | No | Cap on this database's share of the server's memory budget, in bytes (null: no cap). Responses carry it as `options.maxMemoryShareBytes`. |
| `schemaEvolution` | string | No | The setting a table created in this database without one takes: `declarative` (default), `inferred` or `open`; anything else is `400`. See [Schema evolution](../guides/schema.md#schema-evolution). Responses carry it as `options.schemaEvolution`. |
| `kind` | string | No | `"auth"` creates a standalone auth database. `"data"` or omit for a data database; both may include `auth`. `kind: "auth"` together with an `auth` object is rejected (400). |
| `auth.enabled` | bool | No | Shorthand: link to the single existing auth database (400 if none or more than one). |
| `auth.database` | string | No | Link to (or create) a named auth database. |

`defaultTemperature` is no longer a member of this body (**Freeze-1, next train**): no table create ever read it, so the option is
deleted, and a body that names it is **400** `REQUEST_MEMBER_UNKNOWN` and creates nothing. Responses no longer carry
`options.defaultTemperature`. A table's temperature is its own policy.

A member this body does not have — the retired `enableWal` and `dataDurability` (the level is `durability`: `"unlogged"`, `"memory"`), the old name of the memory cap, and the old signup members among them — is **400** `REQUEST_MEMBER_UNKNOWN`, naming the member, with a `remedy` that lists the members the body takes (before, each of those had its own `400 INVALID_REQUEST`, and a `null` was accepted).

Sign-up is not a member of this body. Set it with `PUT /api/auth/{authDatabase}/signup`. Create mints no key (**BL-1464, 0.16.0**).

**Success (201):** the same shape as GET. `auth` is `{ "enabled", "database" }` and has no `keys` member.

**409 `DATABASE_EXISTS`:** a database of that name exists. Names compare **without case**: after a restart as before it, `Bond` beside
a registered `bond` is this refusal, and `GET /api/databases/Bond` answers `bond` (a create in another case after a
restart replaced the registered database's entry, and its rows were served by nothing). It is also the answer when the name's directory
under `Databases/` holds files no registered database owns — what an interrupted drop leaves; the message names the directory, and
nothing is created or deleted.

```json
{
  "name": "myapp",
  "state": "Active",
  "auth": {
    "enabled": true,
    "database": "auth"
  },
  "isInternal": false,
  "isAuthDatabase": false,
  "authDatabaseKind": "none"
}
```

Poll `GET /api/databases/{name}` until `state=Active` before schema apply.

On the primary of a replica set, a replicated database's create answers `201` once a majority of the data-bearing members holds it; else `504 WRITE_CONCERN_TIMEOUT` — the database is created on that member, and a failover before a majority holds it can lose it. A standalone, a one-member set and a `DoNotReplicate` database answer at once.

**409 `REPLICA_SET_ROOT_BUDGET_EXCEEDED`:** on a member of a replica set, a replicated database's create that would make a member hold more replicated databases — live, and dropped ones still kept — than the set's root budget (the [status route](#get-adminreplicationstatus)'s `rootBudget`, 256: every election message carries each one). Nothing is created. Drop a replicated database you no longer need, or create this one with `replicationMode: DoNotReplicate`.

---

#### `PATCH /api/databases/{db}`

Changes a database's memory share cap or memory weight after create.

**Credentials:** `manage` on `server`, as [`POST /api/databases`](#post-apidatabases): the split of the server's memory between databases
is a server resource, and raising one database's weight or cap takes memory from every other. `manage` on the database alone is refused.
Refused on a read-only node (`503 READ_ONLY`), as drop and quarantine are.

**Request body** — every member optional, at least one present; a member left out (or `null`) is unchanged:

```json
{ "maxMemoryShareBytes": 1073741824, "memoryWeight": 2 }
```

| Field | Type | Notes |
|-------|------|-------|
| `maxMemoryShareBytes` | number | Cap on the database's share of the server's memory budget, in bytes. `0` removes the cap; negative is `400`. |
| `memoryWeight` | number | The database's relative weight in the split of the server's memory budget between databases: greater than `0`, at most `1000000`. |

Any other member — `durability`, `replicationMode`, the write concern — is `400 REQUEST_MEMBER_UNKNOWN`: those are set at create or by
the declaration. An empty body or a value out of range is `400 INVALID_REQUEST`; an unknown (or dropping) database `404
DATABASE_NOT_FOUND`; an internal database (`_serverauth`, `_settings`) `400`; a database that is not `Active` (quarantined) `400`.

**Success (200):**

```json
{
  "database": { "name": "myapp", "state": "Active", "options": { "maxMemoryShareBytes": 1073741824, "memoryWeight": 2, "durability": "strict", "replicationMode": "Replicate" }, "…": "…" },
  "effects": { "maxMemoryShareBytes": "live", "memoryWeight": "live" },
  "restartRequired": []
}
```

`database` is the database as [`GET /api/databases/{name}`](#get-apidatabasesname) answers it, after the change. `effects` says, for
each member the request named, what it did:

| Effect | Meaning |
|--------|---------|
| `live` | In force now. The database is open: every database's share of the server's memory was recomputed and pushed (each one's budget, read cache cap, hot-byte budget and ceiling). Usage above a smaller share is brought down by the server's memory pass over the next seconds, not by this request. |
| `restartRequired` | Saved; in force when the database next opens (a server start). Listed in `restartRequired` too. |
| `unchanged` | The request restated the current value; nothing was written. |

**409 `DECLARED_IN_CONFIGURATION`:** the database is declared in the declaration file, and the start writes every operational member
of a declared database from the file, so a runtime change would not survive a restart. A member whose value would change is refused,
the message's pointer naming it (`/databases/myapp/memoryWeight`); a member that restates the current value passes. Change the file
instead (a reload lists the change under `restartRequired`; a restart applies it).

---

#### `DELETE /api/databases/{db}`

Drops a database. Returns `204 No Content` immediately after the foreground switch. Needs `manage` on that database. No credential on the admin listener is `401 AUTH_CREDENTIAL_MISSING`. A credential without that `manage` is `403 AUTH_POLICY_DENIED`.

**How it works (async, crash-safe):**

The endpoint performs a fast foreground switch, then returns `204`. All cleanup happens in the background via the persistent job queue:

1. **Foreground (synchronous, completes before 204):**
   - Verifies the database is in `Active` state (→ `404` if not found).
   - Refuses while a restore of that database runs: `409 BACKUP_IN_PROGRESS`, the message naming the backup set; nothing was changed — drop it when the restore has ended (**Freeze-1, next train**). A restore waits for a drop that was already pending (above, `BACKUP_IN_PROGRESS`).
   - Removes the engine from query routing.
   - Persists `Dropping` state in `databases.json` (atomic write).
   - Writes a `DropDatabase` job record to `pending_jobs.json` (atomic write, crash-safe).
   - Returns `204 No Content`.

2. **Background (asynchronous, via `PendingOpsWorker` + `DropDatabaseJobHandler`):**
   - Phase 1: Engine `DropDisposeAsync` — the database's branch opens still in flight end first, then its branch engines, then its engine (a branch's bulk load past the close's bounds is retried before the database goes; every step of a drop dispose runs even when one fails, the first failure reported after the last; **MemExact, next train**); skips HRA snapshot (data is discarded, not persisted).
   - Phase 2: Directory delete — `Directory.Delete(path, recursive)` with exponential-backoff retry (1 s → 2 s → … → 30 s cap).
   - Phase 3: Registry completion — removes the database from `databases.json` entirely.

   An entry leaves `databases.json` only when its directory is gone. A directory that cannot be deleted —
   by the job, or by a start that finds the database still `Dropping` — keeps the entry, the name stays taken (a create of it is `409
   DATABASE_EXISTS`), the start's log says why, and the next start retries.

**Crash safety:** the job record in `pending_jobs.json` is written before `204` is returned. On any restart, `PendingOpsWorker.StartAsync` loads all `Running`/`Interrupted` jobs and re-executes them. On the recovery path, engine dispose (Phase 1) is skipped because the engine is no longer in memory; the worker proceeds directly to directory delete and registry completion.

**Idempotency:** Re-issuing `DELETE` while a drop is already in progress returns `204` without enqueuing a second job.

**On the primary of a replica set**, a replicated database is dropped by a frame: its log's last frame (`DatabaseDropped`), written through, after which the database's files go and its name is free on that member; every member drops it when its apply reaches that frame. The call answers `204` once a majority of the data-bearing members holds the drop — whatever the database's write concern — else `504 WRITE_CONCERN_TIMEOUT`: the database is dropped on that member, and a failover before a majority holds the drop can bring it back (then drop it again). A quarantined replicated database is refused there (`400`: unquarantine it first). A standalone, a one-member set and a `DoNotReplicate` database drop as described above.

**Error responses:**

| Status | Code | Condition |
|--------|------|-----------|
| `404` | `DATABASE_NOT_FOUND` | Database does not exist or is already dropped |
| `401` | `AUTH_CREDENTIAL_MISSING` | No credential on the admin listener. A bad credential is `AUTH_KEY_MALFORMED` or `AUTH_CREDENTIAL_INVALID`. `UNAUTHORIZED` is not produced |
| `403` | `AUTH_POLICY_DENIED` | The credential's statements do not `manage` this database. `FORBIDDEN` is not produced |
| `504` | `WRITE_CONCERN_TIMEOUT` | On a replica set's primary: dropped on that member, the drop not acknowledged by a majority in time |

---

#### `POST /api/databases/{db}/quarantine`

Takes a database out of service on purpose. Returns `204 No Content`; the database stops being served and the decision is persisted: a restart keeps it quarantined. Needs `manage` on that database. The declaration does not declare quarantine: it is operator state. A database the server itself quarantined (a failed open, a failed point-in-time restore, a restore that did not complete) is in the same state; `GET /api/databases/{name}` shows it.

| Status | Code | Condition |
|--------|------|-----------|
| `404` | `DATABASE_NOT_FOUND` | Database does not exist |
| `400` | `INVALID_REQUEST` | The request was refused as invalid (the message says why) |

---

#### `POST /api/databases/{db}/unquarantine`

Clears the quarantine and reopens the database: `204 No Content` when it opens. Needs `manage` on that database. Fix the cause first: the reopen runs the same checks as any open, so a database that was quarantined for a reason that still holds is refused again and **stays quarantined**.

| Query parameter | Default | Meaning |
|---|---|---|
| `salvagePastCorruptWal` | `false` | Open past a damaged write-ahead-log frame: the damaged frame is skipped by its length and the frames after it are applied; **the skipped frame's writes are lost**. The choice is logged and counted. Leave it `false` unless the message of the refusal told you to and you accept the loss (the alternative is a restore from a backup) |

| Status | Code | Condition |
|--------|------|-----------|
| `404` | `DATABASE_NOT_FOUND` | Database does not exist |
| `400` | `INVALID_REQUEST` | The request was refused as invalid (the message says why) |
| `503` | `LEGACY_WAL_PRESENT` | A leftover `insert.wal` from an older layout is in the database; it is refused again and the database stays quarantined |
| `503` | `RESTORE_INCOMPLETE` | A restore of this database did not complete; it stays quarantined until a restore of it completes |
| `503` | `DATABASE_QUARANTINED` | The reopen was refused again and the database stays quarantined; the message says why. For a damaged WAL segment it is the coded refusal `FILE_FORMAT_REFUSED: kind=wal-segment`, naming the segment and the position and the way on: `salvagePastCorruptWal=true`, or a restore |

---

#### `POST /api/databases/{db}/checkpoint`

Flushes every table of the database into segments and writes a checkpoint **now** — what the
server's own checkpoint does when its log grows or its interval passes — so the next open replays the write-ahead log from a later
position. Needs `manage` on that database; refused on a node that cannot accept writes (`503 READ_ONLY`). No body.

| Query parameter | Default | Meaning |
|---|---|---|
| `timeoutSeconds` | `30` | The longest the server works on the request, `1`–`120`. Past it the checkpoint is stopped: `503 MAINTENANCE_TIMED_OUT`; the tables it flushed stay flushed and no checkpoint is written |

**Response:**

```json
{
  "database": "mydb",
  "redoStartBefore": 1024,
  "redoStartAfter": 90210,
  "walHeadPosition": 90400,
  "durationMs": 33,
  "asOf": "2026-12-02T10:00:02Z"
}
```

`redoStart*` is the write-ahead-log position the next open replays from; `walHeadPosition` is the log's head when the checkpoint
returned. **The checkpoint frees no log space by itself:** retention deletes the log below the redo start once the next flush has
moved its delete boundary, one flush behind the checkpoint (BL-1707) — the log of a database shrinks after its next flush, not after
this call.

| Status | Code | Condition |
|--------|------|-----------|
| `400` | `INVALID_REQUEST` | `timeoutSeconds` outside `1`–`120` |
| `404` | `DATABASE_NOT_FOUND` | Database does not exist |
| `409` | `MAINTENANCE_NOT_APPLICABLE` | The database has no write-ahead log; nothing was done |
| `503` | `MAINTENANCE_TIMED_OUT` | Stopped at `timeoutSeconds` (with `Retry-After`) |
| `503` | `READ_ONLY` | This node does not accept writes; checkpoint on the primary |

#### `GET /api/databases/{db}/inspect`

(**StudioControl S15**; the route is older) A **catalog-only** report on one database: it reads the catalog and the write-ahead-log
manifest, never opens an engine and never replays the log, so it answers for a database that is **quarantined** or will not open. Needs
`manage` on that database. No body, no query parameters.

**Response** `200 OK` (a member that does not apply is absent, not `null`):

```json
{
  "name": "mydb",
  "root": "primary",
  "state": "Quarantined",
  "quarantineReason": "OpenFailed",
  "quarantinedAtUtc": "2026-12-02T09:15:00Z",
  "quarantineMessage": "FILE_FORMAT_REFUSED: kind=wal-segment …",
  "tableCount": 2,
  "tableNames": ["orders", "customers"],
  "legacyWalBytes": 0,
  "walBytesOnDisk": 67108864,
  "walBytesReclaimable": 33554432,
  "earliestRecoverablePitrPosition": 1048576,
  "segmentCount": 12,
  "walHeadPosition": 90400,
  "redoStartPosition": 90210,
  "resumePosition": 90210,
  "corruptPosition": 90300,
  "projectedRecoveryBytes": 190,
  "slots": [{ "name": "backup", "type": "Backup", "lastConsumedPosition": 1048576 }],
  "openAttempts": { "attemptCount": 3, "inProgress": false, "lastError": "…", "lastAttemptUtc": "2026-12-02T09:15:00Z", "resumePosition": 90210, "reason": "…" },
  "branches": []
}
```

| Field | Type | Description |
|---|---|---|
| `name`, `root` | string | The database, and which log the report describes: `primary` for the database's own, a branch's name for a report in `branches`. |
| `state` | string | The registry's state (for example `Active`, `Quarantined`). Absent in a branch's report. |
| `quarantineReason`, `quarantinedAtUtc`, `quarantineMessage` | string, string, string | Why and when the database was quarantined, and the message the refusal gave. Absent when it is not quarantined (a branch's report carries none). |
| `tableCount`, `tableNames` | number, string[] | The tables in the catalog. |
| `legacyWalBytes` | number | Bytes of a leftover `insert.wal` from an older layout (such a file makes an unquarantine refuse with `LEGACY_WAL_PRESENT`). |
| `walBytesOnDisk` | number | Bytes of write-ahead-log segments on disk. |
| `walBytesReclaimable` | number | Bytes of whole segments below the lowest slot position, which retention may delete; `0` when there are no slots (an empty slot list does not mean everything is reclaimable). |
| `earliestRecoverablePitrPosition` | number, optional | The backup slot's position: the earliest log position a point-in-time restore can reach. Absent when no backup slot exists. |
| `segmentCount` | number | WAL segments in the manifest. |
| `walHeadPosition`, `redoStartPosition`, `resumePosition`, `corruptPosition` | number, optional | The log's head, where the next open replays from, where an interrupted open resumes, and the first damaged position. Each is absent when the catalog does not hold it. |
| `projectedRecoveryBytes` | number | The log bytes the next open would replay (head less redo start). |
| `slots` | array | The WAL slots (`name`, `type`, `lastConsumedPosition`) that hold the log. `type` is `System`, `Replication`, `Backup` or `Archive`; `Subscriber` is reserved for durable subscriptions, a later 1.x release (**Freeze-1, next train**). |
| `openAttempts` | object, optional | When the server tried to open the database: `attemptCount`, `inProgress`, `lastError`, `lastAttemptUtc`, `resumePosition`, `reason`. |
| `branches` | array | The same report for each branch's own log. |

| Status | Code | Condition |
|---|---|---|
| `404` | `DATABASE_NOT_FOUND` | The database does not exist |

SDK: `client.databases.inspect(db)` ([TypeScript client](../clients/typescript.md)).

#### `GET /api/databases/{db}/jobs` and `GET /api/databases/{db}/jobs/{jobId}`

(**StudioControl S15**; the routes are older) The server's persisted background jobs that belong to a database, as `PendingJobStore`
holds them: a column rewrite after a type change, a database drop that survives a crash, and the like. They are read-only; there is no
route that starts, cancels or retries a job. (**Bulk-load** sessions are not here: see [Bulk Load](#bulk-load-api); backup jobs are
`GET /admin/backup/jobs/{id}`.) Needs `read` on every table of the database (`<db>/table/*`; a statement naming one table does not
cover it).

`GET …/jobs` answers `200 OK`:

```json
{
  "database": "mydb",
  "jobs": [
    {
      "id": "0b6f3c5e-6a4e-4f52-9a49-0a8f5f4f6a10",
      "type": "ColumnRewrite",
      "state": "Running",
      "createdAt": "2026-12-02T09:00:00Z",
      "startedAt": "2026-12-02T09:00:01Z",
      "params": { "databaseName": "mydb", "tableName": "orders" }
    }
  ]
}
```

`GET …/jobs/{jobId}` answers one such job object (`jobId` is a GUID).

| Field | Type | Description |
|---|---|---|
| `id` | string | The job's GUID. |
| `type` | string | The job type, for example `ColumnRewrite`, `PkIndexRebuild` or `DropDatabase`. |
| `state` | string | `Pending`, `Running`, `Done`, `Failed` or `Interrupted` (cut off by a shutdown; it is run again at the next start). |
| `createdAt` | string | When it was queued (UTC). |
| `startedAt`, `completedAt` | string, optional | When it started and ended; absent until then. |
| `error` | string, optional | Why a `Failed` job failed. |
| `params` | object or string | The job's parameters as the server stored them: the parsed JSON object, or the raw text when it is not JSON. Its members depend on `type`. |

Which jobs a database lists: a `ColumnRewrite` or `DropDatabase` job only when its parameters name this database (a job whose
parameters are missing or malformed is left out, not shown under every database); a job of another type whose parameters name no database
is listed under every database.

| Status | Code | Condition |
|---|---|---|
| `404` | `DATABASE_NOT_FOUND` | The database does not exist |
| `404` | `NOT_FOUND` | (`…/jobs/{jobId}`) No such job, or the job belongs to another database |

---



#### `POST /api/databases/{db}/query`

Run a **query spec**: one JSON document that names the sources a read draws from, how they join, how rows are filtered, grouped and projected, and how the result is ordered and paged. Only `database` and `from` are required. One spec is the body of this route, of the [branch query](#post-apidatabasesdbbranchesnamequery), of a [materialized query's create](#materialized-query-endpoints), of a stored [named query](#named-queries) and of a realtime `subscribe`; each of those surfaces refuses the stages it cannot serve ([Restrictions per surface](#restrictions-per-surface)). A spec is read strictly: a member it does not have is `400 REQUEST_MEMBER_UNKNOWN`, and a member of the shape that protocol 3 used is `400 QUERY_FORM_RETIRED` naming its replacement ([Retired members](#retired-members)).

**Query Parameters:**

| Param | Default | Description |
|-------|---------|-------------|
| `format` | — | (**Lead S12, 0.6.0**) **Removed.** Any `format=` (even `columnar`) is refused `400 INVALID_FORMAT`; the JSON result is always column arrays (below), and frames are asked for with `Accept` |
| `readPreference` | `Primary` | Read preference (overrides header) |
| `at_least` | _(omitted)_ | Consistency token. Wins over `X-Aouda-Token`. |
| `waitMs` | 250 when gate active | Freshness wait; cap 30 000 |
| `onExceeded` | role-aware (`wait` on Primary/Standalone; `fetchPrimary` on a secondary) | `wait` \| `fetchPrimary` \| `fail` |
| `maxLagBytes` / `maxLagSeconds` / `maxStalenessMs` | unset | Lag budget (time is measured staleness) |
| `readYourWrites` | _(alias / fail-safe)_ | Call-site tighten only |

**Request Body:**

A left join, two tables, the joined column renamed:

<!-- golden: join-left -->
```json
{
  "database": "shop",
  "from": { "table": "customers", "as": "c" },
  "joins": [
    {
      "type": "left",
      "source": { "table": "regions", "as": "r" },
      "on": [
        {
          "left":  { "type": "colRef", "col": "regionId", "source": "c" },
          "right": { "type": "colRef", "col": "id", "source": "r" }
        }
      ]
    }
  ],
  "select": [
    { "expr": { "type": "colRef", "col": "name", "source": "c" } },
    { "expr": { "type": "colRef", "col": "name", "source": "r" }, "as": "region" }
  ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "id", "source": "c" } } ]
}
```

<!-- golden: join-left -->
```json
{
  "columns": ["name", "region"],
  "types": ["String", "String"],
  "data": [
    ["Ada", "Bo", "Cy", "Di", "Ed"],
    ["North", "South", "North", null, "East"]
  ],
  "rowCount": 5
}
```

Every member is camelCase and exact, and absent when not used. Stages run in this order: `from` and `joins` (each source filtered, then joined), `where`, `group`, `having`, `select`, `distinct`, `orderBy`, then the page (`offset`, `limit`, `after`).

| Member | Type | Default | Meaning and refusals |
|--------|------|---------|----------------------|
| `database` | string | — (required) | Database name; must equal the path's `{db}` (compared exactly). Missing: `400 MISSING_DATABASE` at `/database`. Another database: `400 INVALID_REQUEST`, `details` `pathDatabase=… bodyDatabase=…` |
| `from` | `Source` | — (required) | The first source: a table, or a materialized query's result by its name. Missing: `400 INVALID_REQUEST` |
| `joins` | `Join[]` | none | At most **8**, applied left to right in the order written (`QUERY_TOO_MANY_JOINS`). See [Joins](#joins) |
| `where` | `Expr` of type `Bool` | every row | A predicate over every source that contributes columns. See [Where Clause](#where-clause). Not `Bool`: `QUERY_EXPR_TYPE` |
| `group` | `Group` | none | `by` + `aggregates`, or `by` + `pick`. See [Aggregates and GROUP BY](#aggregates-and-group-by). Otherwise `QUERY_STAGE_INVALID` |
| `having` | `Expr` of type `Bool` | every group | A predicate over the group's outputs; only with `group.aggregates` (`QUERY_STAGE_INVALID`) |
| `select` | `SelectItem[]`, at least 1 | the [default projection](#select-and-output-names) | The output columns, in order. Names unique ignoring case (`QUERY_OUTPUT_NAME_REQUIRED`, `QUERY_OUTPUT_NAME_DUPLICATE`) |
| `distinct` | boolean | `false` | One row per distinct `select` output row |
| `orderBy` | `OrderItem[]`, at least 1 | no order | At most **8** keys (`ProtocolConstants.MaxOrderByColumns`; more is `QUERY_STAGE_INVALID`). A key of type `Guid`, an array or a vector is `QUERY_EXPR_TYPE` |
| `offset` | integer, or a `param` node | `0` | Rows to skip. `≥ 0`; above 0 needs `orderBy` and excludes `after` (`QUERY_STAGE_INVALID`) |
| `limit` | integer, or a `param` node | `1000` | `1` to `10000`. `0`, a negative number and a larger value are refused, **never capped**: `400 QUERY_LIMIT_OUT_OF_RANGE` at `/limit`. `offset + limit` may not pass `Aouda:Query:MaxResultRows` (default 1 000 000; `QUERY_LIMIT_OUT_OF_RANGE` at `/offset`) |
| `after` | string | none | The previous page's `nextCursor`. Needs `orderBy`; excludes `offset` above 0. See [Pages](#order-distinct-and-pages) |
| `params` | object of scalars (and arrays for `in` / `nin`) | none | Values for the spec's `param` nodes. Every parameter referenced must be bound (`QUERY_PARAM_UNBOUND`) and every value given must be referenced (`QUERY_PARAM_UNUSED`) |
| `window`, `with`, `union` | — | — | **Reserved**: parsed, then refused `400 QUERY_FEATURE_RESERVED` with `path` at the member |

A server whose `Aouda:Query:MaxResultRows` is set to a positive value below 1000 refuses a spec **without** a `limit`: the default of 1000 would pass the ceiling (`400 QUERY_LIMIT_OUT_OF_RANGE`, at `/limit`). Send a `limit` within the ceiling.

**Sources.** A `Source` names where rows come from:

| Member | Type | Meaning |
|--------|------|---------|
| `table` | string | A table, or a materialized query's result by its name. Names are exact: `orders` and `ORDERS` are two tables (`TABLE_NOT_FOUND`, 404, `path` at the member) |
| `as` | string | The source's alias, `^[A-Za-z_][A-Za-z0-9_]{0,63}$` (no dot). Default: the table's name. Unique among the query's sources, compared ignoring case (`QUERY_SOURCE_ALIAS_DUPLICATE`), matched exactly. The same table twice is two sources with two aliases |
| `filter` | `Expr` of type `Bool` | A predicate on this source alone, applied **before** any join. On the null-supplying side of an outer join it removes rows from the side, not from the result |
| `crossPartitionAccess` | boolean | Waives the [partition guard](#the-partition-guard) for this source only. Default `false` |
| `nearest` | object | (**Freeze-1, next train**) A vector search over a table: [Nearest sources](#nearest-sources) |
| `query`, `search`, `traverse`, `ref` | — | **Reserved** source kinds (`QUERY_FEATURE_RESERVED`). `search` is read with its reserved members `k` (integer), `match` (`"all"` or `"any"`; any other string `400 INVALID_REQUEST`) and `scoreAs` (1..128 characters), and refused as reserved whatever they hold (**Freeze-1, next train**) |

**Nearest sources.** (**Freeze-1, next train**)
{: #nearest-sources}

`{"nearest": {"table", "column", "vector", "k", "exact"?, "distanceAs"?}, "as"?, "filter"?, "crossPartitionAccess"?}` reads the `k` rows of
`table` nearest to `vector` under the metric `column` declares — a `Float32[]` column with a
[`vector` declaration](#a-float32-columns-vector-declaration). It is a source like a table source: `from`, or a join's `source`.

| Member | Type | Required | Rule | Refusal |
|---|---|---|---|---|
| `table` | string | yes | A table, by its exact name. A materialized result's columns carry no `vector` declaration, so a `nearest` over a result is `400 VECTOR_NOT_DECLARED` (at `/…/nearest/column`) | `404 TABLE_NOT_FOUND` at `/…/nearest/table`; a result being rebuilt `409 MATERIALIZED_QUERY_RESULT_SCHEMA_STALE`, one in `Building` / `Error` `409 MQ_NOT_READY`, at the same path |
| `column` | string | yes | A `Float32[]` column with a `vector` declaration, by its exact name | `400 COLUMN_NOT_FOUND`; any other column (another type, or a `Float32[]` with no declaration) `400 VECTOR_NOT_DECLARED`, at `/…/nearest/column` |
| `vector` | array of numbers, at least one | yes | Exactly the declaration's `dimensions` elements, each rounded **once** from its JSON text to the nearest `Float32` (as a written value is); not all zero under `cosine` | another length `400 VECTOR_DIMENSION_MISMATCH` at `/…/nearest/vector` (naming both lengths); an element past `Float32`'s range `400 QUERY_EXPR_TYPE` at `/…/nearest/vector/<i>`; all zero under `cosine` `400 VECTOR_ZERO_UNDER_COSINE`; a `param` node `400 INVALID_REQUEST` |
| `k` | integer | yes | 1 … 10 000; refused outside it, never capped | `400 QUERY_LIMIT_OUT_OF_RANGE` at `/…/nearest/k` |
| `exact` | boolean | no, default `false` | `true`: the exact top-`k` of the candidates. `false`: the approximate contract — still `min(k, candidates)` rows, every one a candidate, each with its true distance; *which* candidates may differ from `true`'s. Over an `l2` or `cosine` column, `false` scores a cold segment's rows near `vector` only, in an index the engine builds in the background, and reads every row when that leaves fewer than `k` candidates (**Freeze-1, next train**); rows in the write buffer and in hot segments are scored whole, and over `dot` it answers exactly. Two equal calls can answer different rows when the index changes between them, and which rows an approximate answer holds may change between releases | `400 INVALID_REQUEST` when not a boolean |
| `distanceAs` | string, 1..128 | no, default `distance` | The distance column's name; equal, ignoring case, to no column of the table | `400 QUERY_OUTPUT_NAME_DUPLICATE` at `/…/nearest/distanceAs` |

Any other member is `400 REQUEST_MEMBER_UNKNOWN` at it — `metric` included: the metric is the column's.

- **Candidates (a pre-filter).** The rows of `table` that the caller's row conditions on it admit, **and** that the source's `filter` holds
  true, **and** whose `column` is not null. They are decided in the scan, before any distance, so the answer holds `k` rows whenever `k`
  candidates exist — a row the caller may not read never takes a place. A `where` after the source filters its `k` rows afterwards
  (a **post-filter**, which can leave fewer than `k`): put a condition in `filter` to filter first. The [partition guard](#the-partition-guard)
  reads the source's `filter` only.
- **The distance.** A `Double`, smaller nearer, after the table's columns (the default `select` ends with it): `l2` the **squared** Euclidean
  distance `Σ (qᵢ − vᵢ)²`; `cosine` `1 − (q·v) / (|q| |v|)`; `dot` the **negated** inner product `−q·v`. It is computed in double precision
  from the `Float32` elements, so it is finite for every pair of finite vectors; its last bits are not a contract across releases.
- **Order.** The source has none of its own: order by the distance (`"orderBy": [{"expr": {"type": "colRef", "col": "distance"}}]`). The `k`-th
  place is decided by the table's primary key ascending (a keyless table: the row's position in the read).
- **Pages.** A spec over a `nearest` source pages with `after` like any other (ordered, over a `Strict`-keyed table). Each page is its own
  read of its own top-`k`: a row inserted nearer between two pages is not shown later and takes a place of the top-`k`.
- **Surfaces.** `/query`, the embedded engine and [named queries](../guides/named-queries.md) (a literal `vector` and `k`; a definition
  with `count` over it is refused `NAMED_QUERY_COUNT_UNBOUNDED`). A subscription refuses it `QUERY_STAGE_NOT_SUBSCRIBABLE`, a materialized
  query `400 QUERY_SHAPE_NOT_MAINTAINABLE`, the branch route `400 QUERY_STAGE_INVALID` — each at `/…/from/nearest` (a subscription to a named query over it, at `/name`). It is never routed
  to a materialized result.
- **Stored definitions.** While a named query searches a column, renaming the column, or renaming another column **to** its
  distance's name (or adding a column so named, any case), is refused `409 COLUMN_RENAME_REFERENCED`, naming the query. Dropping the
  column is not refused, as dropping a column a named query's expression names is not: the query then answers `400 COLUMN_NOT_FOUND`.
  (**Freeze-1, next train**) A schema apply's dry run (`"dryRun": true`) reports such an added column `Failed` with the sentence the apply
  gives, as it does every refusal that does not depend on the rows. In one apply that both renames the query's `distanceAs` and adds the
  column, the add is refused by the dry run and the apply alike (it meets the definition as stored) while the query's change is applied;
  the same document applied again adds the column.
- **Memory.** The `k` rows are held while the query runs, and charged to it (ADR 0076 `D-14`): the columns the query reads from them and the
  distance, **not** the vector column they were ranked by unless the query selects it. A `select` of `id` and
  `distance` over `k` = 10,000 of 4,096-dimension vectors holds a few hundred kilobytes, not 164 MB (**Freeze-1, next train**).

Example — the five documents nearest to a query vector, among tenant `acme`'s:

```json
{
  "database": "shop",
  "from": {
    "nearest": { "table": "docs", "column": "embedding", "vector": [0.12, -0.4, 0.33], "k": 5 },
    "filter": { "type": "call", "fn": "eq", "args": [{ "type": "colRef", "col": "tenant" }, { "type": "literal", "value": "acme" }] }
  },
  "select": [{ "expr": { "type": "colRef", "col": "id" } }, { "expr": { "type": "colRef", "col": "title" } }, { "expr": { "type": "colRef", "col": "distance" } }],
  "orderBy": [{ "expr": { "type": "colRef", "col": "distance" } }]
}
```

**The partition guard.**
{: #the-partition-guard}

A source that is a partitioned table needs every partition-key column constrained by `eq` or `in` in the source's own predicates — its `filter`, and the `where` conjuncts that name that source alone (a [`nearest` source](#nearest-sources): its `filter` alone, since `where` runs after it) — or `"crossPartitionAccess": true` on that source (the caller's row rule is not a filter the caller wrote and does not satisfy it): without either, the read is refused `400 PARTITION_FILTER_REQUIRED` with `path` at the source (`/from`, `/joins/0/source`). The guard is applied **per source** — a joined source is guarded as the first one is ([partition-filter rule](../guides/partitioning.md#partition-filter-rule-p40)). It is a **cost waiver and nothing else**: it never widens what the caller sees. A caller whose `read` statement has a `where` sees exactly the rows it admits, with the flag or without; one with no `read` statement on the table is still refused. The flag is honoured on the admin listener only; the data-plane listener serves no ad hoc spec, and on a named query's call it is ignored there (**BL-1227, 0.9.0**; [browser-tier rule](../guides/browser-tier-read-limits.md#crosspartitionaccess-on-the-data-plane-listener)).

<!-- golden: cross-partition-access -->
```json
{
  "database": "shop",
  "from": { "table": "events", "crossPartitionAccess": true },
  "select": [ { "expr": { "type": "colRef", "col": "id" } } ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "id" } } ]
}
```

Without the flag, and with no filter on `tenant`, the same body is refused:

<!-- golden: refuse-partition-filter -->
```json
{
  "error": "Table 'events' is partitioned by tenant: filter on it, or set crossPartitionAccess on this source.",
  "code": "PARTITION_FILTER_REQUIRED",
  "path": "/from"
}
```

**Where Clause:**
{: #where-clause}

`where` — and a source's `filter`, `having`, a join's `on` and every other place a query tests a row — is an **expression** (`Expr`) of type `Bool`. A row is kept only when the predicate is **true**: unknown is not kept. An `Expr` is an object with a `type`:

| `type` | Members (required in **bold**) | Meaning |
|--------|--------------------------------|---------|
| `literal` | **`value`** | A JSON scalar: string, number, boolean or `null`. An object or an array is never a value (`400 INVALID_REQUEST`) |
| `colRef` | **`col`**, `source` | A column. `col` is matched exactly (case-sensitive); `source` is an alias, optional when the column is unique among the sources in scope |
| `param` | **`name`** | A value from the spec's `params`; also the value of `limit` and `offset` |
| `arithmetic` | **`op`** (`+` `-` `*` `/`), **`left`**, **`right`** | Arithmetic over numbers |
| `coalesce` | **`args`** (at least 1) | The first argument that is not null |
| `conditional` | **`when`** (an `Expr` of type `Bool`), **`then`**, **`else`** | `then` where `when` is true; `else` where it is false **or unknown** (SQL `CASE`) |
| `call` | **`fn`**, **`args`**, `ignoreCase` | A function (below). Comparisons, logic and null tests are calls |
| `ifParam` | **`param`**, **`then`** | An optional predicate: true when the parameter is not given, else `then`. Only in a [named query's](#named-queries) or a named mutation's definition, as a conjunct; anywhere else `400 NAMED_QUERY_OPTIONAL_PREDICATE_INVALID` |
| `cellRef` | **`table`**, **`key`**, **`column`** | A [formula's](../guides/formulas.md#references) read of another cell. Anywhere else: `400 EXPR_CELLREF_NOT_ALLOWED` |

An expression is at most 32 nodes deep, and a spec holds at most 4 096 nodes in all (`400 QUERY_EXPR_TOO_LARGE`). A function whose name is not in the table, or with the wrong number of arguments, is `400 SCHEMA_EXPR_UNKNOWN_FUNCTION` at the node's `fn`.

One predicate, `in` over strings without regard to case:

<!-- golden: where-in-ignore-case -->
```json
{
  "database": "shop",
  "from": { "table": "customers" },
  "where": {
    "type": "call", "fn": "in", "ignoreCase": true,
    "args": [
      { "type": "colRef", "col": "tier" },
      { "type": "literal", "value": "GOLD" }
    ]
  },
  "select": [ { "expr": { "type": "colRef", "col": "id" } } ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "id" } } ]
}
```

**Functions** (`call.fn`; names are case-sensitive). An argument marked *literal* must be a `literal` node: a `param` or any other node there is `400 QUERY_EXPR_TYPE`.

| `fn` | Arguments | Result |
|------|-----------|--------|
| `eq`, `ne`, `gt`, `gte`, `lt`, `lte` | 2 | `Bool`. `ignoreCase` on `eq` and `ne` over strings |
| `and`, `or` | at least 2 `Bool` | `Bool` (three-valued) |
| `not` | 1 `Bool` | `Bool` |
| `isNull`, `isNotNull` | 1 | `Bool`; never unknown |
| `in`, `nin` | at least 2: the probe, then the list (literals, or one `param` bound to an array) | `Bool`; `ignoreCase` over strings |
| `like` | 2: String, String pattern | `Bool`; `ignoreCase` |
| `upper`, `lower`, `trim` | 1 String | String |
| `concat` | at least 1 | String; a null argument makes the result null |
| `substring` | 2–3: String, Int start, Int length | String |
| `round` | 2: number, *literal* Int digits | the input type |
| `roundTo` | 2: number, *literal* number step | the input type |
| `cast` | 2: value, *literal* type name — `Int32` `Int64` `Double` `Float32` `Byte` `Int16` `UInt16` `UInt32` `UInt64` `String` `Timestamp` `Date` or `Decimal(p,s)` | the named type |
| `min`, `max` (scalar) | at least 2 numbers | the widened numeric type |
| `abs` | 1 number | the input type |
| `if` | 3: `Bool`, then, else | the branches' type |
| `dateTrunc` | 2: *literal* unit, Timestamp or Date | the input type |
| `dateBin` | 3–4: Timestamp, *literal* positive Int amount, *literal* fixed unit, *literal* Timestamp origin | Timestamp |
| `datePart` | 2: *literal* part, Timestamp or Date | Int32 |
| `dateAdd` | 3: Timestamp or Date, Int amount (any expression), *literal* unit | the input type |
| `dateDiff` | 3: *literal* unit, start, end | Int64 |
| `now` | 0 | Timestamp: the server's UTC clock, read **once per query** |

Units: `millisecond`, `second`, `minute`, `hour`, `day`, `week`, `month`, `quarter`, `year` (`dateBin`: `millisecond` to `week`). Parts: `year`, `quarter`, `month`, `week`, `day`, `dayOfWeek`, `dayOfYear`, `hour`, `minute`, `second`, `millisecond`. Weeks are ISO weeks, from Monday. Every date function works in UTC; a third argument naming a zone is reserved. `arrayContains`, `arrayLength`, `element`, window-function names and `textMatch` (full-text search's predicate, (**Freeze-1, next train**)) are reserved (`QUERY_FEATURE_RESERVED`).

**Values and types.** A literal or a parameter takes the type of what it meets: `"2026-11-30T00:00:00Z"` compared with a `Timestamp` column is a `Timestamp`, `"12.50"` or `12.50` compared with a `Decimal(18,2)` column is a decimal. A `Timestamp` literal is ISO-8601 text (any offset; none means UTC), a `Date` is `yyyy-MM-dd`; text that is no time of its column's type is `400 QUERY_EXPR_TYPE` naming it. A literal with no typed operand is an `Int64` (an integral number), a `Double` (any other number), a `String` or a `Bool`. In a float context the strings `"NaN"`, `"Infinity"` and `"-Infinity"` are accepted. Arithmetic on two integers is `Int64` (an overflow is null), with a `Double` is `Double`, with a decimal is `Decimal(38,s)`; types that never compare are `QUERY_EXPR_TYPE`. Integers compare exactly at any width; strings by Unicode code point (ordinal, case-sensitive: `"Z"` sorts before `"a"`); `Guid` and `Bool` by equality only. A float compares in the order the sort uses: `NaN` equals `NaN` and is greater than every number.

**Nulls (three-valued logic).** A comparison, `like`, `in` or `nin` with a null operand is **unknown**, not false: `eq`, `ne`, `gt`, `gte`, `lt`, `lte` and `nin` all leave out rows whose column is null. `and` is false if any argument is false, `or` is true if any is true, `not` keeps unknown. To select nulls write `isNull` / `isNotNull`: comparing with a `null` literal (or a parameter bound to `null`) is `400 QUERY_NULL_COMPARISON`, "use `isNull`". An error inside a row — a division by zero, an overflow, a cast that does not parse, a date out of range — makes that **value null** (a predicate that meets one is unknown for that row); it never refuses the query, and so can never tell a caller that a row it may not read exists.

<!-- golden: where-is-null -->
```json
{
  "database": "shop",
  "from": { "table": "customers" },
  "where": { "type": "call", "fn": "isNull", "args": [ { "type": "colRef", "col": "tier" } ] },
  "select": [ { "expr": { "type": "colRef", "col": "id" } } ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "id" } } ]
}
```

**Case-insensitive comparison (`ignoreCase`).** `eq`, `ne`, `in`, `nin` and `like` take `"ignoreCase": true` on the `call`, **over strings only** (any other function, or a non-string operand, is `QUERY_EXPR_TYPE`). Default `false`. Matching is ordinal and case-insensitive (`StringComparison.OrdinalIgnoreCase`), not a locale collation. It does not change that primary-key and unique-column uniqueness stays case-sensitive, so a case-insensitive `eq` against such a column can return more than one row; it never satisfies the [partition-filter rule](../guides/browser-tier-read-limits.md); and it skips zone-map and bloom-filter pruning for that predicate.

**`like` semantics:**
{: #like-semantics}

- `%` matches any sequence of characters, including none. `_` matches exactly one character.
- `\` escapes `%`, `_`, or `\` itself. A pattern that ends in a lone `\`, or escapes anything else, is `400 QUERY_EXPR_TYPE`.
- Matching is **ordinal and case-sensitive** by default, the same as `eq` on a String column — add `"ignoreCase": true` for a case-insensitive match.
- A **null** value never matches — not even `"%"` (`NULL LIKE x` is unknown).
- The pattern is a *pattern*, not a comparand: `like` over a non-String operand is `QUERY_EXPR_TYPE`.
- `like` does **not** satisfy the [partition-filter rule](../guides/browser-tier-read-limits.md), even for a pure prefix pattern, and there is no index acceleration: it is a scan of the column.

An `in` / `nin` list needs at least one item, and an item is never null (`QUERY_NULL_COMPARISON`).

**Parameters.** A `param` node stands for any literal, and for the value of `limit` and `offset`; the spec's `params` binds it. A parameter is typed by its context as a literal is, and a JSON array is legal only as an `in` / `nin` list. A parameter binds **values**, never names: a column, an alias, a function or a table is never a parameter.

<!-- golden: params-ad-hoc -->
```json
{
  "database": "shop",
  "from": { "table": "customers" },
  "where": {
    "type": "call", "fn": "and",
    "args": [
      { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "tier" }, { "type": "param", "name": "t" } ] },
      { "type": "call", "fn": "in", "args": [ { "type": "colRef", "col": "regionId" }, { "type": "param", "name": "rs" } ] }
    ]
  },
  "select": [ { "expr": { "type": "colRef", "col": "id" } } ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "id" } } ],
  "params": { "t": "silver", "rs": [1, 3] }
}
```

**Select and output names.**
{: #select-and-output-names}

`select` is a list of `{ "expr", "as" }`: any expression is an output, including after a join, a group or `distinct`. `as` is 1 to 128 characters and may be left out only on a bare `colRef`, whose name is then the column's (any other expression without `as` is `400 QUERY_OUTPUT_NAME_REQUIRED`). Two outputs whose names are equal ignoring case are `400 QUERY_OUTPUT_NAME_DUPLICATE`. A computed output is nullable and typed from its expression; a column that does not exist is `400 COLUMN_NOT_FOUND` at its `col`.

When `select` is absent the **default projection** answers: with one source, every column of it in catalog order under its own name; with joins, the columns of every source that contributes columns (not a `semi` or `anti` source), in source order then catalog order, each named **`<alias>.<column>`** (`c.id`, `r.name`: the alias is the table's name when none is given); with a `group`, its outputs in order (keys, then aggregates).

<!-- golden: join-inner-default-projection -->
```json
{
  "columns": ["c.id", "c.name", "c.regionId", "c.tier", "r.id", "r.name"],
  "types": ["Int64", "String", "Int64", "String", "Int64", "String"],
  "data": [
    [1, 2, 3, 5],
    ["Ada", "Bo", "Cy", "Ed"],
    [1, 2, 1, 3],
    ["gold", null, "silver", "silver"],
    [1, 2, 1, 3],
    ["North", "South", "North", "East"]
  ],
  "rowCount": 4
}
```

That is the answer to an inner join of `customers as c` and `regions as r` on `c.regionId = r.id`, with no `select`. A [named query's](#named-queries) definition must write its `select`: it has no default projection.

**Joins.**
{: #joins}

A `Join` adds a source to the rows so far:

| Member | Type | Meaning |
|--------|------|---------|
| `type` | `inner` (default), `left`, `right`, `full`, `cross`, `semi`, `anti` | `asof` is reserved (`QUERY_FEATURE_RESERVED`) |
| `source` | `Source` | The joined source, with its own `as`, `filter` and `crossPartitionAccess` |
| `on` | `{ "left", "right" }[]`, at least 1 | The equality keys. Each pair's `left` is an expression over the sources **before** this join, its `right` an expression over the joined `source`; a pair that reads the wrong side is `400 QUERY_JOIN_KEY_SIDE`. A pair's `op` is reserved. Absent on a join that is not `cross`, or present on `cross`: `QUERY_STAGE_INVALID` |

- `inner`, `left`, `right` and `full` are SQL's. `cross` pairs every row. `semi` keeps a left row that has at least one match, once, with the left columns only; `anti` keeps a left row that has none (including a row whose key is null: SQL's `NOT EXISTS`). A `semi` or `anti` source contributes **no columns**: it can be named only in its own `filter` and `on`.
- Joins are **left-deep, in the order written**: `((from ⋈ j₁) ⋈ j₂) …`. At most **8** (`400 QUERY_TOO_MANY_JOINS` at `/joins`).
- A **null key never matches**. An outer join answers the unmatched row with nulls for the other side.
- **Join keys of two numeric types join by value**: an `Int32` key meets a `Double` `2.0`, an `Int64` a `Decimal(p,s)` `2.00`, an `Int64` a `UInt64` of the same value. Two key types that can never compare — a string with a number, a `Timestamp` with a `Date`, a `Guid` with a string, a `Bool` with a number, a `Double` / `Float32` with a `Decimal(p,s)`, an array or a vector — are refused `400 JOIN_KEY_TYPE_MISMATCH`, naming both columns and their types, with `path` at the pair. A key column that does not exist is `COLUMN_NOT_FOUND`.
- A source's `filter` applies to its rows **before** they join: an inner or cross join drops a row the filter rejects, a left join answers the base row with nulls in that source's columns. The query's `where` applies after the joins, over every source that contributes columns.
- A `cross` join may emit at most 10 000 000 pairs of rows the caller may read; past it the query is `400 QUERY_CROSS_JOIN_TOO_LARGE` (the message names no count: the number of rows a caller cannot read is not an answer).
- A join's build state is held in memory and **spills to disk** when the memory grant is short, so a join is refused for size only by `STATEMENT_TOO_LARGE` or `MEMORY_BUDGET_EXCEEDED` ([Limits and memory](#limits-and-memory)). (**MemExact, next train**) A `group` whose aggregates are `count`, `sum`, `avg`, `min`, `max`, `first` or `last`, and a `distinct`, spill the same way. The bytes written are `stats.spilledBytes`; past `Aouda:Query:MaxSpillBytes` (default 16 GiB) the query is `400 QUERY_SPILL_LIMIT_EXCEEDED`, its `path` at the join whose spill met the bound — (**MemExact, next train**) the join's, the group's and the distinct's spill files counted together, and no `path` when the group's or the distinct's met it.

Customers who placed an order since a date, as a `semi` join with a parameter in the joined source's `filter`:

<!-- golden: join-semi -->
```json
{
  "database": "shop",
  "from": { "table": "customers", "as": "c" },
  "joins": [
    {
      "type": "semi",
      "source": {
        "table": "orders", "as": "o",
        "filter": { "type": "call", "fn": "gte", "args": [ { "type": "colRef", "col": "placedAt" }, { "type": "param", "name": "weekStart" } ] }
      },
      "on": [
        {
          "left":  { "type": "colRef", "col": "id", "source": "c" },
          "right": { "type": "colRef", "col": "customerId", "source": "o" }
        }
      ]
    }
  ],
  "select": [
    { "expr": { "type": "colRef", "col": "id" } },
    { "expr": { "type": "colRef", "col": "name" } }
  ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "id" } } ],
  "params": { "weekStart": "2026-11-30T00:00:00Z" }
}
```

#### Aggregates and GROUP BY

The `group` stage turns rows into groups. It has two forms, never both: `group.aggregates` computes one row of aggregates per group, `group.pick` keeps whole rows. (**ColumnarRead S16, 0.3.0** added aggregates to `/query`; the spec replaces the old `aggregates`, `groupBy` and `perKey` members and the `/query/count` route.)

| `group` member | Type | Meaning |
|---|---|---|
| `by` | `{ "expr", "as" }[]` | The group keys: any expression (a column, or `dateTrunc("day", ts)`). `as` is the output name and may be left out only on a bare `colRef`. Absent or empty: **one group** over every row |
| `aggregates` | `Aggregate[]`, at least 1 | The aggregates to compute. The output is the keys, then the aggregates, in the order written |
| `pick` | `{ "orderBy", "n" }` | Instead of `aggregates`: keep the first `n` whole rows of each group in `orderBy` (`n` defaults to 1; `1` to `10000`, else `QUERY_STAGE_INVALID`). The output is the rows' columns, as without a group |

`aggregates` and `pick` together, a `group` with neither, and a `having` with no `aggregates` are `400 QUERY_STAGE_INVALID`.

An `Aggregate` is `{ "fn", "arg", "as", "orderBy", "fraction" }`:

| Member | Meaning |
|---|---|
| `fn` | The function (case-sensitive), below. An unknown name is `400 QUERY_AGGREGATE_INVALID` |
| `arg` | The expression aggregated (`sum(price * qty)` is an `arg` of `price * qty`). Needed by every function but `count`, whose absent `arg` counts rows |
| `as` | The output name. **Required**: there is no name the server derives (`400 QUERY_OUTPUT_NAME_REQUIRED`) |
| `orderBy` | `OrderItem[]`, only on `first` and `last` (which need it) |
| `fraction` | A number in `[0, 1]`, only on `percentile` and `percentileDisc` (which need it) |

| `fn` | `arg` | Result type | Notes |
|---|---|---|---|
| `count` | none (rows) or any | `Int64` | Never null. With an `arg`, its non-null values |
| `countDistinct` | any but arrays and vectors | `Int64` | The distinct non-null values |
| `sum` | integers up to `Int64` | `Int64` | Exact; a total outside `Int64` is `400 QUERY_AGGREGATE_OVERFLOW` |
| `sum` | `UInt64` | `UInt64` | As above, checked to `UInt64` |
| `sum` | `Decimal(p,s)` | `Decimal(38,s)` | Exact; past 38 digits `QUERY_AGGREGATE_OVERFLOW` |
| `sum` | `Float32`, `Double` | `Double` | IEEE: a NaN input makes NaN |
| `avg` | any number | `Double` | For a decimal, the exact sum ÷ 10^s ÷ count |
| `min`, `max` | numbers, `String`, `Timestamp`, `Date` | the input type | `Bool` and `Guid` are `QUERY_AGGREGATE_INVALID`; NaN ignored |
| `first`, `last` | any but arrays and vectors | the input type | The value at the least / greatest `orderBy` key; ties by the source's primary key. A row whose order key is null is no candidate |
| `stddev` (sample), `stddevPop` | any number | `Double` | Null over fewer than 2 (`stddev`) or 1 (`stddevPop`) values |
| `median` | any number | `Double` | `percentile` at 0.5 |
| `percentile` | any number | `Double` | Continuous (linear interpolation); exact; NaN ignored |
| `percentileDisc` | numbers, `String`, `Timestamp`, `Date` | the input type | The least value whose cumulative share reaches `fraction` |

A null input is ignored by every aggregate. Over no non-null input `count` and `countDistinct` are `0` and every other aggregate is `null`; a grouped query over no row answers no row, and a query with no `by` answers **one row**. `sum`, `avg`, `stddev*`, `median` and `percentile` over a non-number, and any aggregate over an array or a vector, are refused when the query is built (`QUERY_AGGREGATE_INVALID`; an array column is `ARRAY_COLUMN_UNSUPPORTED`). A floating NaN or infinity is a value, not a null: `sum`, `avg` and `stddev` of a NaN are NaN. `min`, `max`, `median` and `percentile*` ignore a NaN.

`having` is a predicate over the group's **outputs** (each key's name and each aggregate's `as`); `select` and `orderBy` read them too, and a `source` member there, or a source column that is not a key, is `400 QUERY_COLUMN_NOT_GROUPED`. Groups come in no defined order unless `orderBy` says one: a client that needs an order writes it. `limit` applies to the groups, **including its default of 1000**: a query that can make more groups than that sets `limit` (up to 10 000) and pages with `after`.

Orders per customer with their count and total, kept when the total passes 100, largest first:

<!-- golden: group-having -->
```json
{
  "database": "shop",
  "from": { "table": "orders" },
  "group": {
    "by": [ { "expr": { "type": "colRef", "col": "customerId" } } ],
    "aggregates": [
      { "fn": "count", "as": "orders" },
      { "fn": "sum", "arg": { "type": "colRef", "col": "amount" }, "as": "total" }
    ]
  },
  "having": {
    "type": "call", "fn": "gt",
    "args": [ { "type": "colRef", "col": "total" }, { "type": "literal", "value": 100 } ]
  },
  "orderBy": [ { "expr": { "type": "colRef", "col": "total" }, "descending": true } ]
}
```

<!-- golden: group-having -->
```json
{
  "columns": ["customerId", "orders", "total"],
  "types": ["Int64", "Int64", "Decimal(38,2)"],
  "data": [[3, 1], [2, 2], ["233.25", "200.50"]],
  "rowCount": 2
}
```

A null key is a value: every row whose key is null forms **one** group. The count of rows is an aggregate with no `by`; it is the replacement of the retired `…/query/count` route:

<!-- golden: group-global-count -->
```json
{
  "database": "shop",
  "from": { "table": "orders" },
  "where": {
    "type": "call", "fn": "eq",
    "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "paid" } ]
  },
  "group": { "aggregates": [ { "fn": "count", "as": "count" } ] }
}
```

<!-- golden: group-global-count -->
```json
{ "columns": ["count"], "types": ["Int64"], "data": [[5]], "rowCount": 1 }
```

A time bucket is `dateTrunc("day", ts)` (units `minute` … `year`, ISO weeks from Monday) or `dateBin(ts, 15, "minute")` for any fixed width; the key is the bucket's start. Joins, a computed key and an aggregate over an expression compose in one query — volume-weighted average price by sector and day:

<!-- golden: join-aggregate-vwap -->
```json
{
  "database": "derive",
  "from": { "table": "trades", "as": "t" },
  "joins": [
    {
      "type": "inner",
      "source": { "table": "instruments", "as": "i" },
      "on": [
        {
          "left":  { "type": "colRef", "col": "instrumentId", "source": "t" },
          "right": { "type": "colRef", "col": "id", "source": "i" }
        }
      ]
    }
  ],
  "where": {
    "type": "call", "fn": "gte",
    "args": [ { "type": "colRef", "col": "ts", "source": "t" }, { "type": "param", "name": "since" } ]
  },
  "group": {
    "by": [
      { "expr": { "type": "colRef", "col": "sector", "source": "i" }, "as": "sector" },
      {
        "expr": { "type": "call", "fn": "dateTrunc", "args": [ { "type": "literal", "value": "day" }, { "type": "colRef", "col": "ts", "source": "t" } ] },
        "as": "day"
      }
    ],
    "aggregates": [
      {
        "fn": "sum", "as": "notional",
        "arg": { "type": "arithmetic", "op": "*", "left": { "type": "colRef", "col": "price" }, "right": { "type": "colRef", "col": "qty" } }
      },
      { "fn": "sum", "arg": { "type": "colRef", "col": "qty" }, "as": "volume" }
    ]
  },
  "select": [
    { "expr": { "type": "colRef", "col": "sector" } },
    { "expr": { "type": "colRef", "col": "day" } },
    {
      "expr": { "type": "arithmetic", "op": "/", "left": { "type": "colRef", "col": "notional" }, "right": { "type": "colRef", "col": "volume" } },
      "as": "vwap"
    }
  ],
  "orderBy": [
    { "expr": { "type": "colRef", "col": "day" } },
    { "expr": { "type": "colRef", "col": "sector" } }
  ],
  "params": { "since": "2026-11-01T00:00:00Z" }
}
```

<!-- golden: join-aggregate-vwap -->
```json
{
  "columns": ["sector", "day", "vwap"],
  "types": ["String", "Timestamp", "Decimal(38,6)"],
  "data": [
    ["Energy", "Tech", "Energy", "Tech", null],
    ["2026-11-02T00:00:00Z", "2026-11-02T00:00:00Z", "2026-11-03T00:00:00Z", "2026-11-03T00:00:00Z", "2026-11-03T00:00:00Z"],
    ["50.000000", "111.400000", "51.000000", "101.000000", "150.000000"]
  ],
  "rowCount": 5
}
```

Every aggregate function in one answer (`avg`, `median`, `percentile`, `stddev` and `stddevPop` are `Double`; `min`, `max` and `percentileDisc` keep the column's type; the `sum` of a `Decimal(18,2)` is `Decimal(38,2)`):

<!-- golden: aggregates-every-function -->
```json
{
  "database": "shop",
  "from": { "table": "orders" },
  "where": {
    "type": "call", "fn": "eq",
    "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "paid" } ]
  },
  "group": {
    "aggregates": [
      { "fn": "count", "as": "n" },
      { "fn": "countDistinct", "arg": { "type": "colRef", "col": "customerId" }, "as": "customers" },
      { "fn": "sum", "arg": { "type": "colRef", "col": "amount" }, "as": "total" },
      { "fn": "avg", "arg": { "type": "colRef", "col": "amount" }, "as": "mean" },
      { "fn": "min", "arg": { "type": "colRef", "col": "amount" }, "as": "lo" },
      { "fn": "max", "arg": { "type": "colRef", "col": "amount" }, "as": "hi" },
      { "fn": "median", "arg": { "type": "colRef", "col": "amount" }, "as": "med" },
      { "fn": "percentile", "arg": { "type": "colRef", "col": "amount" }, "as": "p90", "fraction": 0.9 },
      { "fn": "percentileDisc", "arg": { "type": "colRef", "col": "amount" }, "as": "p50d", "fraction": 0.5 },
      { "fn": "stddev", "arg": { "type": "colRef", "col": "amount" }, "as": "sd" },
      { "fn": "stddevPop", "arg": { "type": "colRef", "col": "amount" }, "as": "sdp" },
      {
        "fn": "first", "arg": { "type": "colRef", "col": "id" }, "as": "firstId",
        "orderBy": [ { "expr": { "type": "colRef", "col": "placedAt" } } ]
      },
      {
        "fn": "last", "arg": { "type": "colRef", "col": "id" }, "as": "lastId",
        "orderBy": [ { "expr": { "type": "colRef", "col": "placedAt" } } ]
      }
    ]
  }
}
```

**`pick`: whole rows per group.** `group.by` names the key; `pick.orderBy` ranks the rows within each key; the first `n` stay. A row whose first `pick.orderBy` key is null is no candidate. Ties are broken by each source's primary key, so the answer is deterministic. The latest order of each customer (`n` of 1 and a descending order is "latest per key"; `n` above 1, or a `pick` with no `by`, is "top *n*"):

<!-- golden: group-pick-latest -->
```json
{
  "database": "shop",
  "from": { "table": "orders" },
  "group": {
    "by": [ { "expr": { "type": "colRef", "col": "customerId" } } ],
    "pick": { "orderBy": [ { "expr": { "type": "colRef", "col": "placedAt" }, "descending": true } ], "n": 1 }
  },
  "select": [
    { "expr": { "type": "colRef", "col": "id" } },
    { "expr": { "type": "colRef", "col": "customerId" } }
  ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "customerId" } } ]
}
```

A `select` that follows a `group.aggregates` may name only the group's outputs; after a `pick` it names the picked rows' columns as without a group. A current [materialized query](../guides/materialized.md#routing-a-read-to-a-maintained-result) that holds the answer serves the read (`stats.routedTo`); the answer is the same either way.

**Refused (`400`):** an unknown aggregate, or one given a member it does not take (`QUERY_AGGREGATE_INVALID`); an `as` that is missing (`QUERY_OUTPUT_NAME_REQUIRED`) or repeats a name (`QUERY_OUTPUT_NAME_DUPLICATE`); a `select` or `orderBy` that names a column the group does not output (`QUERY_COLUMN_NOT_GROUPED`); an unknown column (`COLUMN_NOT_FOUND`). A caller denied the table gets the zero-row answer with the group's output columns. Named-query definitions carry `group` like any spec (and `count` is refused beside it: `NAMED_QUERY_COUNT_UNBOUNDED`).

#### Order, distinct and pages

**`distinct`** keeps one row per distinct `select` row; two nulls are equal. After a join or a group it is the last stage before the order. With `distinct`, `orderBy` may name only the `select` outputs (a key that is no output is `400 QUERY_COLUMN_NOT_GROUPED`: one distinct row can stand for source rows with different values of it).

<!-- golden: distinct -->
```json
{
  "database": "shop",
  "from": { "table": "customers" },
  "select": [ { "expr": { "type": "colRef", "col": "tier" } } ],
  "distinct": true,
  "orderBy": [ { "expr": { "type": "colRef", "col": "tier" } } ]
}
```

**`orderBy`** is a list of `{ "expr", "descending" }` (`descending` defaults to `false`): any expression over what is in scope, or an output of `select` by its name. The first key is the primary sort, the next ones break its ties; at most 8. An output name that is also a source column must be the same column selected under its own name, else `400 QUERY_COLUMN_AMBIGUOUS`. Ordering rules:

- **Nulls are the largest value**: last when ascending, first when descending.
- Strings order by Unicode code point (ordinal, case-sensitive); a `Double` NaN orders above every number and below null; `false` before `true`. A `Guid`, an array or a vector cannot be a key (`400 QUERY_EXPR_TYPE`).
- **Ties are broken for you.** After the keys you wrote the server appends, ascending, the primary key of each source that contributes columns (for a group, the group keys; after `distinct`, every output). So the order is total, and two reads of one snapshot answer one order. Without `orderBy` the order is **unspecified**.

<!-- golden: order-by-nulls-ascending -->
```json
{
  "database": "shop",
  "from": { "table": "customers" },
  "select": [
    { "expr": { "type": "colRef", "col": "id" } },
    { "expr": { "type": "colRef", "col": "tier" } }
  ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "tier" } } ]
}
```

<!-- golden: order-by-nulls-ascending -->
```json
{
  "columns": ["id", "tier"],
  "types": ["Int64", "String"],
  "data": [[1, 4, 3, 5, 2], ["gold", "gold", "silver", "silver", null]],
  "rowCount": 5
}
```

**Pages.** `limit` defaults to 1000 and is `1` to `10000`; a `limit` of `0` is an error, never "all rows". There are two ways to the next page:

- **`offset`**: skip rows. Needs `orderBy`, and `offset + limit` may not pass `Aouda:Query:MaxResultRows`. Each page is a fresh read, so pages are not consistent with each other.
- **`after`** (a keyset cursor): pass the previous answer's **`nextCursor`** as `after`, with the same spec otherwise. It needs `orderBy`, excludes `offset` above 0, and has no row ceiling: this is how a result of more than 10 000 rows is read. (**MemExact, next train**) A page after the first reads from its cursor on: the row groups whose first order key lies wholly before the cursor are skipped, and the part of a windowed result below its horizon is computed from the cursor's first key on, not from the start, when that key is the window's time bucket or a column the query groups by (not a decimal or a float) ([Materialized Queries](../guides/materialized.md#reads-below-the-horizon)). Ordered by a windowed result's key whose first column is an integer group column the source keeps apart (partitioned or clustered by it), a page computes only the groups of its page.

A page's answer carries `nextCursor` **exactly when** more rows follow it and the spec can page (the server reads `limit + 1` rows and returns `limit`); on the last page it is absent, and an absent `nextCursor` always means "no more rows". It is an opaque string (base64url): do not parse it. In a frame answer it is the header `X-Aouda-Next-Cursor`.

<!-- golden: page-after-1 -->
```json
{
  "database": "shop",
  "from": { "table": "regions" },
  "select": [ { "expr": { "type": "colRef", "col": "name" } } ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "name" } } ],
  "limit": 2
}
```

<!-- golden: page-after-1 -->
```json
{
  "columns": ["name"],
  "types": ["String"],
  "data": [["East", "North"]],
  "rowCount": 2,
  "nextCursor": "<cursor>"
}
```

The same body with `"after"` set to that cursor answers the next page (`"<cursor>"` stands for the string the first answer returned):

<!-- golden: page-after-2 -->
```json
{
  "database": "shop",
  "from": { "table": "regions" },
  "select": [ { "expr": { "type": "colRef", "col": "name" } } ],
  "orderBy": [ { "expr": { "type": "colRef", "col": "name" } } ],
  "limit": 2,
  "after": "<cursor>"
}
```

<!-- golden: page-after-2 -->
```json
{
  "columns": ["name"],
  "types": ["String"],
  "data": [["South", "West"]],
  "rowCount": 2
}
```

**Which specs can page.** A cursor continues "after a row", so the order must be unique and stable between two reads. A spec can page when it has an `orderBy` and every source that contributes columns has a primary key of `Strict` uniqueness (or the spec groups with `aggregates`, or is `distinct`, whose rows are unique by construction). A table with no primary key, or a `BestEffort` or `Recent` key, cannot page with `after`:

- `after` on such a spec is `400 QUERY_STAGE_INVALID` at `/after`, naming the source;
- a read that such a spec cuts at `limit` carries no `nextCursor`; the answer has the **warning** `QUERY_PAGE_CUT` instead (`"More rows matched than this page holds; page with an orderBy over keyed sources, or with offset."`) — it is how an unordered read learns that it is only a page. Page it with `offset`.

<!-- golden: page-cannot-page -->
```json
{
  "columns": ["id", "sym"],
  "types": ["Int64", "String"],
  "data": [[1, 2], ["A", "B"]],
  "rowCount": 2,
  "warnings": [
    { "code": "QUERY_PAGE_CUT", "message": "More rows matched than this page holds; page with an orderBy over keyed sources, or with offset." }
  ]
}
```

(The answer of `ticks`, a table with a `BestEffort` key, ordered by `id` with a `limit` of 2.) The refusal of the same spec with an `after`:

<!-- golden: refuse-stage-after-cannot-page -->
```json
{
  "error": "This query cannot page with 'after': table 'ticks' has a BestEffort key, which may name two rows. Page with offset.",
  "code": "QUERY_STAGE_INVALID",
  "path": "/after"
}
```

**The cursor** is sealed (encrypted and authenticated with a key derived from the server's key root; a server with no declared key root issues cursors that do not survive a restart): a client cannot read it, edit it or make one. It is bound to **the query it came from** — the spec without its page members, with its `params`; the route and database; the principal that read it; the row rule each source was read under; each source's table and the types of its columns; and, when the spec calls `now()`, the first page's value of `now()`. A cursor presented with any other binding, an expired one (`Aouda:Query:CursorLifetime`, default 24 hours), an `after` of more than 8 192 characters, or one that does not open is `400 QUERY_CURSOR_INVALID` at `/after`: start again from the first page. A page whose last row's order key — a very long string — is too long to seal is `400 QUERY_CURSOR_TOO_LARGE`, naming the key: order by a shorter key, or page with `offset`.

**What a page sequence guarantees.** Each page is a read of the snapshot at its own time. A row that exists, and whose order keys do not change, from the first page to the last is shown **exactly once**. A row inserted after the cursor's position is shown, one inserted before it is not, a deleted row is not shown once the delete is visible; a row whose order key changes in between can be shown twice or never. A client that needs one consistent set reads it in one request (up to `limit` 10 000), or as a subscription's snapshot.

(**MemExact, next train**) An order key that is a `sum` or `avg` of a `Float32` or `Double` column holds to this too: its value is the same to the last bit at any degree and on every page, whatever order the scan's workers finish in. A `stddev` or `stddevPop` of a `Float32` or `Double` column does not yet: its last bits can differ between two pages' reads, so a group whose value lies at a page's boundary can be shown twice or never (BL-2162); read such a sequence in one request when every group must be shown once. Over an integer or decimal column every aggregate is the same at any degree, and holds.

A `limit` that is a `param`: the page size is the parameter's value.

<!-- golden: limit-param -->
```json
{
  "database": "shop",
  "from": { "table": "regions" },
  "orderBy": [ { "expr": { "type": "colRef", "col": "id" } } ],
  "limit": { "type": "param", "name": "n" },
  "params": { "n": 2 }
}
```

A whole table too large for pages — an export of every row — is not a query: it is [`POST …/tables/{name}/export`](#post-apidatabasesdbtablesnameexport).

#### The answer

The answer is a `QueryResult`: column arrays as JSON, or [column-batch frames](#column-batch-frame-response) when the request accepts them. Every output's type is **static** — it is known from the spec and the catalog before a row is read — so a read the caller may not see is still answered with the right columns and types (and no rows).

| Member | Meaning |
|--------|---------|
| `columns` | The output names, in order |
| `types` | Each output's type: `Int64`, `String`, `Boolean`, `Timestamp`, `Date`, `Guid`, an array as `Double[]`, and a decimal as **`Decimal(p,s)`** in full — a column keeps its declared `Decimal(18,2)`; a `sum` and every decimal arithmetic result is `Decimal(38,s)`; `min`, `max`, `first`, `last`, `percentileDisc` and `pick` keep the input's type |
| `data` | **One array per column**, in the order of `columns`, all `rowCount` long: row *i* is index *i* of every array |
| `rowCount` | Rows in this answer |
| `totalMatches` | Only on a [named query](#named-queries) that declares `count`: the rows the query matches before its page, the same on every page |
| `nextCursor` | The cursor of the next page, present exactly when more rows follow and the spec can page (see [Order, distinct and pages](#order-distinct-and-pages)); in frames, the header `X-Aouda-Next-Cursor` |
| `stats` | `rowsScanned`, `rowsReturned`, `segmentsAccessed`, `executionMs`; `routedTo`, `windowCompletionRows` and `spilledBytes` when they apply (below) |
| `warnings` | `QUERY_PAGE_CUT` when a page that cannot page was cut; a named query's `NAMED_QUERY_DEPRECATED` |
| `token` | The consistency token, as on every response |

**Values in an answer.** A decimal is a **string** holding the exact value with exactly its scale (`"187.5000"`, `"-0.000100"`; the `types` entry gives the scale). A `Timestamp` is ISO-8601 text in UTC with `Z`, with as many fraction digits as the value needs, at most seven (`"2026-11-30T15:30:00Z"`, `"2026-11-30T15:30:00.1234567Z"`). A `Date` is `yyyy-MM-dd`. A `Float32` / `Double` is a number, or — when it is not finite — the string `"NaN"`, `"Infinity"` or `"-Infinity"`. `Bool` is named `Boolean` in `types`. Integers are JSON numbers. A computed column is typed by its expression, and a `Decimal` or `Timestamp` an aggregate or arithmetic yields follows the same forms.

A denied read — the caller's statements admit no row of a source — is an answer too: the `columns` and `types` of the spec, no `data` rows, `rowCount` 0 and zeroed `stats`.

(**Freeze-1, next train**) A read under a **row condition** — a statement whose `where` admits some rows of a source and not others
(on `/query`, a named query's call, a branch's query) — answers `stats` that are its answer's: `rowsScanned` is the rows returned
(`rowsReturned`), `segmentsAccessed` is 0 and `windowCompletionRows` is omitted. The scan's own counts are taken over every row of the
segments and row groups it reads, rows the caller may not read included, and the segments and row groups it reads are chosen by keys
and values of those rows too — so they told a caller whether a key or a value it may not read exists (a read of a hidden key scanned
rows, a read of a key no row has scanned none). A read with no row condition keeps the scan's counts. `executionMs` is the server's
time to answer and is not masked: it remains a timing channel.

`stats.spilledBytes` is the bytes the query's joins (and, **MemExact, next train**, its group or distinct) wrote to temporary files when memory was short; it is omitted when nothing spilled.

(**BL-035, 0.9.0**) **An [array column](../guides/array-columns.md)** is named in `types` by its array type (`"Double[]"`), and
its cell in `data` is a JSON array, `null` for a null cell and `[]` for an empty one (a `Byte[]` cell is a base64 string, `""` when
empty). Numbers are written in the shortest form that reads back to the same value; `-0` is written `-0`; an `Int64[]` element is a
JSON integer (above 2^53 a plain `JSON.parse` loses digits, as it does for a scalar `Int64`); a **`Float32[]` element is written as
the shortest text of the value widened to `double`** (`0.1f` is `0.10000000149011612`), which a JavaScript reader turns back into
the same float:

```json
{
  "columns": ["CurveId", "Tenors", "Rates", "Residuals"],
  "types": ["Int32", "Int32[]", "Double[]", "Float32[]"],
  "data": [
    [1, 2],
    [[90, 180, 365, 730], []],
    [[0.0412, 0.0398, 0.0377, 0.0361], [-0, 5E-324, 1.7976931348623157E+308, 0.1]],
    [[0.10000000149011612, -0.25, 0, 0.5], null]
  ],
  "rowCount": 2
}
```

(**Lead S12, 0.6.0; breaking**) **This is the only JSON shape.** The row-object response (`format=rows`, `{"rows": [{…}]}`)
is gone, and with it the `format` parameter: a request that still sends `format=` — any value, `columnar` included — is refused
`400 INVALID_FORMAT`, so an old client is told instead of being handed a body it would misread. To get row objects, zip the
arrays on the client (both SDKs do this for you); for the binary form, ask for frames with `Accept` (below).

**`stats.routedTo` (**ColumnarRead S18, 0.3.0**):** the materialized query the answer was read from instead of the table,
when it was — a read of rows, columns, aggregates or a per-key `pick` is routed to a current result that holds the
answer ([routing](../guides/materialized.md#routing-a-read-to-a-maintained-result)); omitted when the table was read. The
answer is the same either way. It is in the frame response's end frame too (**Lead S09, 0.6.0**: it was the
`X-Aouda-Stats` header).

**`stats.windowCompletionRows` (**Horizon, 0.5.0**):** a read of a windowed materialized query's result that reached below
its horizon — the number of source rows read to compute that part with the query's own build code. Omitted when nothing was
computed. It counts the source rows the computation folded — those the read's predicate, pushed to the source, selected — not every
row its scan decoded. (**MemExact, next train**) On a page after the first it counts the rows from the cursor's first key on; on a page
ordered by an integer group key the source keeps apart, the rows of the groups the page needed (about one page's worth), not the whole
history. A read of a windowed result through `POST …/query` ((**MemExact, next train**) its own route is retired) is complete for any range: groups at or after the horizon come from the result, the rest from
the source ([Materialized Queries](../guides/materialized.md)).

**JSON written from the columns (**ColumnarRead, 0.3.0**):** the JSON answer is written straight from the query's columns into the response and sent as they are written (chunked), instead of being built whole first. A `Double` / `Float32` result cell that is `NaN` or infinite, which a JSON number cannot be, is the string `"NaN"`, `"Infinity"` or `"-Infinity"` — a finite value is a number and a null is `null`, and the column's `types` entry says the column is a float. Before, such a cell was a `500 INTERNAL_ERROR`. Column-batch frames carry these values as they are.

#### Column-batch frame response

(**ColumnarRead, 0.3.0**; `ACB2` since **Lead S09, 0.6.0**) A request whose `Accept`
header lists `application/vnd.aouda.column-batch-v2` gets the result as **column-batch frames**: the same binary format
`POST …/rows` and bulk-load `:append` accept, described under [the column-batch frame](#the-column-batch-frame-acb2). Both SDKs
ask for it by default. Send `Accept: application/vnd.aouda.column-batch-v2, application/json;q=0.5` and **branch on the
response's `Content-Type`**. A result the frame cannot carry answers JSON as before, and so does a request whose `Accept` names
only the retired `application/vnd.aouda.column-batch` (`ACB1`). A frame cannot carry a computed or joined
column whose values are not its declared type, more than 4,096 columns, a column name it cannot hold (empty, or over 1,024 UTF-8
bytes), a single row that would decode past half the reader's 256 MB frame budget, a string value over 16 MB of UTF-8, or **a page whose
`X-Aouda-Column-Types` and `X-Aouda-Next-Cursor` headers would together pass 3,072 bytes** (**Freeze-1, next train**; about 380 `Int64` columns,
about 180 `Decimal(38,18)` ones, or fewer beside a long cursor — see the header table below). (**BL-035, 0.9.0**) An array column **is** carried, as kind 9 — a vector too, which is a `Float32[]` column (**Freeze-1, next train**); the `Vector` column, whose cells a frame could not carry, is gone. A stored non-finite array element (reachable only through a defect) answers `500` before the first byte, or an error end frame on a streamed export. Errors
before the response starts are JSON `ProtocolError`s with their status. **An error after the response has started is the body's
end frame** (**Lead S09, 0.6.0**): `status: "error"` with the code, the message and the status the JSON error would have had,
after the frames already sent — which are not a result. Both SDKs drop those frames and raise the same typed error the JSON error
body raises, retried or not by its code as any error is (before, the server aborted the connection and both SDKs retried it as a
connection error, failing again at the same place). The request timeout (`Aouda:RequestTimeoutMs`, 30 s by default) still bounds a
streamed export: reached after the first frame, it is an error end frame `REQUEST_TIMEOUT` with status 504, as its JSON answer is.
Only a server that dies mid-body still cuts a response, and a body without its end frame is an error in both SDKs.
The same applies to `POST …/named-queries/{name}/query`; the named-query batch stays JSON.

- **Body:** data frames, each at most 65,536 rows — fewer for a wide result, so that no frame decodes past the reader's 256 MB a
  frame — then **one end frame** (**Lead S09, 0.6.0**). There is always at least one data frame: an empty result is one frame
  of 0 rows that still names every column. Every frame carries every column, in result order. A result that names a column twice
  is answered as JSON. The end frame's `rowCount` is the frames' rows, checked by the reader: a body cut anywhere — between two
  frames included — is an error, not a shorter answer.
- **A whole table is exported by its own route**. A `POST …/query` answers a page, held whole and bounded by `limit` (at most 10 000 rows), as JSON or as frames; it is no longer streamed from its first row, and `limit: 0` is `QUERY_LIMIT_OUT_OF_RANGE`. Every row of a table, streamed while it is read and refused by no ceiling, is [`POST …/tables/{name}/export`](#post-apidatabasesdbtablesnameexport).
- **Headers** carry only what is known before the first frame (**Lead S09, 0.6.0**); the rest of the JSON envelope is the
  end frame's:

| Header | Content |
|---|---|
| `X-Aouda-Column-Types` | JSON array of the logical type names, the JSON body's `types` (e.g. `["Int64","Decimal(18,2)","Timestamp"]`; a decimal is named `Decimal(p,s)` in full). **This header and `X-Aouda-Next-Cursor` carry at most 3,072 bytes together** (**Freeze-1, next train**): a page whose two values would be longer is answered as JSON, which carries `types` and `nextCursor` in the body, and neither header is sent. The bound keeps a response's whole header block under 4,096 bytes, what the strictest thing between a server and a client accepts — nginx reads an upstream's header block into one `proxy_buffer_size`, a memory page (4 KiB on x86-64) by default, and answers `502` past it; Node's `fetch` refuses a block past 16,384 bytes before the first frame (`UND_ERR_HEADERS_OVERFLOW`), which 2,048 `Int64` columns (a 16,385-byte value) reached, and .NET's `HttpClient` 65,536, which 4,096 `Decimal(38,18)` columns (69,624) passed. A client never tests the width: it branches on `Content-Type`, as it does for every other result the frame cannot carry |
| `X-Aouda-Next-Cursor` | The page's `nextCursor`, when the page can be continued: a frame has no JSON envelope to carry it. Absent on the last page. A cursor grows with the page's `orderBy` key (up to 8,039 bytes); one that would take this header and `X-Aouda-Column-Types` past 3,072 bytes together makes the page a JSON answer, with `nextCursor` in the body (**Freeze-1, next train**) |
| `X-Aouda-Token` | The consistency token, as on every response |

| End frame field | Content |
|---|---|
| `rowCount` | Total rows across the data frames (the JSON body's `rowCount`) |
| `status` | `"ok"`, or `"error"` when the read failed after the response started |
| `error` | When `status` is `"error"`: `{ "code", "message", "status" }` — what the JSON error body would have said, and its HTTP status |
| `stats` | The JSON body's `stats` object, taken after the last frame |
| `totalMatches` | `totalMatches`, when the query asked for it (a named query with `count: true`) |
| `warnings` | The JSON body's `warnings` array, when there are any |

`X-Aouda-Row-Count`, `X-Aouda-Total-Matches`, `X-Aouda-Stats` and `X-Aouda-Warnings` are gone (**Lead S09, 0.6.0**).
Every CORS policy lists these headers in `Access-Control-Expose-Headers`, so a browser client reads them cross-origin —
together with `X-Request-Id`, `X-Aouda-Protocol-Version`, `Accept-Post` and `Retry-After` (before,
a browser read `Retry-After` as `null` on every 429 / 503).

- **Column kinds by logical type.** A null is the frame's null bit.

| Logical type | Frame kind | Value |
|---|---|---|
| `Int64`, `Int32`, `Int16`, `Byte`, `UInt16`, `UInt32` | `Int64` (1) | The value, widened |
| `UInt64` | `Int64` (1), flagged unsigned (column flag 4) | The value's 64 bits, unsigned (the column flag says so) |
| `Double`, `Float32` | `Double` (2) | The value, widened (exact) |
| `Boolean` | `Bool` (3) | Bitmap |
| `String` | `String` (4) | A dictionary per frame |
| `Guid` | `String` (4) | The `D` form (`0f8fad5b-d9cb-469f-a165-70867728950e`) |
| `Timestamp` | `Timestamp` (5) | 100-ns ticks since the Unix epoch, UTC. The JSON body carries ISO-8601 text in UTC |
| `Date` | `Int64` (1) | Days since the Unix epoch. The JSON body carries `yyyy-MM-dd` text |
| An output typed `Decimal(p,s)` with **`p ≤ 18`** (a declared column; a `min`, `max`, `first`, `last` or `pick` of one) | `ScaledDecimal` (8) | `scale:u8` (`s`), then each unscaled value as an `i64`: the value is `v / 10^s` |
| An output typed `Decimal(p,s)` with **`p > 18`**: a wide column, and **every computed decimal** — a `sum` and an arithmetic result are `Decimal(38,s)` | `ScaledDecimal128` (10) | `scale:u8` (`s`), then each unscaled value as 16 bytes, an `i128` little-endian two's complement: the value is `v / 10^s` |
| `Double[]`, `Float32[]`, `Int32[]`, `Int64[]`, `Byte[]`, `String[]` (**BL-035, 0.9.0**) | `Array` (9) | The array, with the column's own element kind; **elements are not widened** |
| A column with no value of its own | `Null` (0) | — (**Freeze-1, next train**) its example, a `Vector` column a table query read as null, is gone: a vector is a `Float32[]` column, kind 9 |

(ADR 0077 `D-3`, `D-4`) **A decimal goes out at its output's type, never by its values** (the answer's `types` and `X-Aouda-Column-Types` name it): kind 8 at the scale `s` for an output typed `Decimal(p ≤ 18, s)`, kind 10 at `s` for one typed `Decimal(p > 18, s)` — a wide column, and **every computed decimal**: a `sum` and every decimal arithmetic result is `Decimal(38,s)`, so kind 10 — and a table export writes a wide column as kind 10. A decimal answer never falls back to JSON for want of a kind (the one reason a decimal is answered as JSON is a result too wide for the header, above). A frame reader must therefore read kind 10 (a reader that knows only kind 8 meets it for every `sum`). (**LoadSpeed S13, 0.4.0**) The 128-bit `System.Decimal` kind (6) is retired and never sent; up to 0.3.x a decimal column's kind was chosen from the values it held, and an empty or all-null `Decimal(p,s)` column, or an undeclared `Decimal`, could come as kind 6; up to this train a computed decimal went at its largest value's scale, or as JSON when no 64-bit integer held it.

`X-Aouda-Column-Types` tells a reader how to narrow a cell back to its type: `Int32`, `UInt64`, `Float32`, `Date`, `Guid`, and a decimal as `Decimal(p,s)` in full (the frame itself carries the scale only). A frame carries IEEE values for a non-finite float, and no text form: the JSON body's `"NaN"` strings and ISO text belong to JSON. (**BL-035, 0.9.0**) It names an array column by its array type (`["Int64","Double[]","String[]"]`).

**After 1.0: which kinds a response may carry** (**Freeze-1, next train**; ADR 0092 `D-3`). The set a reader can rely on is
[the frozen set](#what-acb2-freezes-at-10): column kinds `{0, 1, 2, 3, 4, 5, 8, 9, 10}`, element kinds `{1 … 6}`, flag bits `{0, 1, 2}`, frame kinds
`{0, 1}`. A later 1.x release may add a column kind, an element kind, a flag bit or a frame kind, or raise a reader limit (a narrower integer kind, a
16-byte `Guid`, a zoned timestamp). The server sends one **only to a request that names a protocol version whose frame defines it**:

- A request that names **no** protocol version (no `X-Aouda-Protocol-Version`) gets the 1.0 set. A frame reader written against this page keeps
  working.
- A column the request's set cannot carry is answered as **JSON** on a route that has a JSON form — the rule above, "a result the frame cannot
  carry answers JSON" — and refused `406` naming the column on [`POST …/tables/{name}/export`](#post-apidatabasesdbtablesnameexport), which answers frames only.
  A client branching on the response's `Content-Type` reads either.
- On a write, a kind a server does not know is refused by number (an unknown kind, element kind or flag), as above: loud, never misread.
- The version gates the kinds because it already moves with every wire change; there is no second version axis and no media-type parameter. A server
  serving a version below its own is the compatibility policy's rule for 1.x ([the protocol window](../clients/compatibility.md#clients-the-protocol-window)): **today a server speaks
  one protocol version and refuses a request that names another** ([Protocol Version](#protocol-version)), so there is no kind outside the 1.0 set to send yet.

`GET /admin/capabilities` lists `queryColumnBatch: true`.

#### Who reads which rows

Every source of a spec — `from` and each joined source, a `semi` or `anti` one included — is read under the caller's own rules for **that table**:

- **Before the read**, the caller needs `read` on every source's table (a table the caller has no `read` statement on at all is `403 AUTH_POLICY_DENIED`). Table names are exact in every lookup.
- **Rows**: each source is read under the `where` of the caller's `read` statements on that table ([row conditions](../auth/authorization.md#row-conditions)), together with its `filter` and the conjuncts of `where` that name it alone, **before** any join, group or page. A join onto a table the caller may read only in part answers with that part; one whose statements admit no row joins against no rows of it (an inner join answers nothing, a left join answers nulls). A source that admits nothing is not read.
- **A row the caller may not read never changes an answer.** `where`, `having`, `select` and `orderBy` see only rows every source's rule admitted, and an expression error is a null, never an error. An outer join whose null-supplying side the caller reads only in part answers the rows it may not read as **unmatched**; an `anti` join therefore keeps a left row whose only matches the caller may not see, which is the answer the caller could compute from what it may read; a `cross` join's size limit counts only pairs of readable rows.
- **A materialized result** is read under its own `read` statements; a caller whose only statements carry an embargo cannot read it (`AUTH_EMBARGO_UNSUPPORTED`).
- An unconditional statement that admits a read of a row-scoped table is recorded as `unconditional_access` (`operation` `query`), once per source. A [named query](#named-queries) is different: its joined tables are read as the definition wrote them ([Execute](../auth/authorization.md#execute)).

#### Limits and memory

| Limit | Value | Refusal |
|-------|-------|---------|
| `limit` | 1 to 10 000, default 1 000 | `400 QUERY_LIMIT_OUT_OF_RANGE` at `/limit` |
| `offset + limit` | at most `Aouda:Query:MaxResultRows` (default 1 000 000) | `400 QUERY_LIMIT_OUT_OF_RANGE` at `/offset`, or at `/limit` when there is no offset |
| joins | 8 (3 in a named query) | `QUERY_TOO_MANY_JOINS`, `NAMED_QUERY_TOO_MANY_JOINS` |
| `orderBy` keys | 8 | `QUERY_STAGE_INVALID` |
| an expression | 32 deep; 4 096 nodes in a spec | `QUERY_EXPR_TOO_LARGE` |
| a `cross` join | 10 000 000 pairs of readable rows | `QUERY_CROSS_JOIN_TOO_LARGE` |
| a query's spill files | `Aouda:Query:MaxSpillBytes`, default 16 GiB (**MemExact, next train**: its joins', its group's and its distinct's files together, counted by the disk they reserve, 2 MiB at a time) | `QUERY_SPILL_LIMIT_EXCEEDED`, `path` at the join (**MemExact, next train**: none when the group's or the distinct's met it); (**MemExact, next train**) a spill directory with no room past `Aouda:Spill:FloorBytes`: `507 DISK_FULL` |
| a cursor | 24 hours (`Aouda:Query:CursorLifetime`); 8 192 characters | `QUERY_CURSOR_INVALID`, `QUERY_CURSOR_TOO_LARGE` |

A page is bounded by `limit`, so a spec's answer never reaches `RESULT_TOO_LARGE`. (**MemExact, next train**) Nor does any other query surface: the whole-result read of a [materialized query](#materialized-query-endpoints), which did, is retired.

**Memory.** One query is one memory grant, and every stage of it — each source's scan, a join's build side, a group's accumulators, a `distinct` set, a top-*k* sort, the rows of the result — is charged against it as it grows. A join that does not fit **spills to disk** and runs on; a group, a `distinct` or a sort that does not fit is refused, by why it was refused:

- **`400 STATEMENT_TOO_LARGE`** — the stage alone is more than the most one request may hold on an idle server. No `Retry-After`: the same query is refused the same way. Narrow it (a tighter `where`, a smaller `limit`, fewer groups).
- **`503 MEMORY_BUDGET_EXCEEDED`** with **`Retry-After`** — other work holds the memory now, and a retry can succeed. Ask again after `Retry-After`, as both SDKs do.

Both carry `path` at the stage that was refused when it is `group`, `distinct` or `orderBy` (`/group`); a join's build, a page and the admission door carry none. A group over every row of a table, while other work holds the memory:

<!-- golden: refuse-memory-budget -->
```json
{
  "error": "The server is short of memory for this query now; retry after the interval in Retry-After.",
  "code": "MEMORY_BUDGET_EXCEEDED",
  "path": "/group"
}
```

#### Retired members

Protocol 4 reads one query shape. Each member of the shape protocol 3 used is refused **`400 QUERY_FORM_RETIRED`**, with `path` at the member and a message that names its replacement and protocol 4 — an old client is told what to send, not just that it failed. No retired member is read, kept as an alias or shimmed.

| Surface | Retired member | Replacement |
|---------|----------------|-------------|
| `POST …/query`, the branch query, a table subscription's `spec`, a materialized query's `spec` | top-level `table` | `from.table` |
| | `selectExpr`; a `select` item that is a string | `select[i] = { "expr", "as" }` |
| | top-level `aggregates` and `groupBy` (`func`, `column`, `alias`, `bucket`) | `group.aggregates`, `group.by`, `dateTrunc` |
| | `perKey` | `group.pick` |
| | top-level `crossPartitionAccess` | `from.crossPartitionAccess`, `source.crossPartitionAccess` |
| | `joins[i].table`, `leftColumn`, `leftColumns`, `rightColumn`, `rightColumns`, `joins[i].where` | `joins[i].source`, `joins[i].on`, `source.filter` |
| | a `where` (also `having`, a `filter`, an `on` side, a `conditional`'s `when`) written as `and` / `or` / `groups`, or as a condition (`column`, `op`, `value`, `param`, `whenParamPresent`, `ignoreCase`) | an `Expr`; `ifParam`; `call.ignoreCase` |
| | `orderBy[i].column` | `orderBy[i].expr` |
| `subscribe` | `target`, `filter`; `cross_partition_access` together with `spec` | `spec`; `spec.from.crossPartitionAccess` |
| `POST …/materialized-queries` | `sourceTable`, `type`, `config`, `configJson`, `version` | `spec` |
| the declaration's `namedQueries.<name>` | `table`, `where`, `select`, `selectExpr`, `joins`, `orderBy`, `distinct`, `aggregates`, `groupBy`, `perKey`, `limit`, `offset`, `limitParam`, `offsetParam`; `params.<p>.serverTime` | `spec`; `spec.limit` / `spec.offset` as a `param`; `now()` with `dateAdd` |
| the declaration's `materializedQueries.<name>` | `type`, `sourceTable`, `groupBy`, `orderBy`, `descending`, `select`, `aggregates`, `predicate`, `computed`, `n` | `spec` |
| a write: `PATCH` / `DELETE …/rows`, a `rows/batch` operation, a named mutation | a `where` in the `and` / `or` / `groups` form; `orderBy[i].column` | an `Expr`; an `OrderItem` |

A retired **member** is recognised by its name. A retired **form of a value** has no name of its own, so it is recognised by its shape, at the position of the value: an object with no `type` where an `Expr` is expected (`where`, `having`, a `filter`, an `on` side, a `conditional`'s `when`, a write's `where`) that has `and`, `or`, `groups`, `column` or `op` is the old where clause; a string where a `select` or an `orderBy` item is expected is the old string form. Any other object there is `400 INVALID_REQUEST`.

What an old client sends, and what it gets:

<!-- golden: refuse-form-retired-table -->
```json
{
  "database": "shop",
  "table": "orders",
  "where": { "and": [ { "column": "status", "op": "eq", "value": "paid" } ] }
}
```

<!-- golden: refuse-form-retired-table -->
```json
{
  "error": "'table' belongs to the query shape retired in protocol 4; send 'from': {\"table\": ...} (ADR 0076).",
  "code": "QUERY_FORM_RETIRED",
  "path": "/table"
}
```

A body that uses `from` but still the old `where` is refused at the `where`:

<!-- golden: refuse-form-retired-where -->
```json
{
  "error": "'where' is written as a WhereClause ('and' / 'or' / 'groups' / 'column'), the form retired in protocol 4; write an expression: {\"type\": \"call\", \"fn\": \"eq\", \"args\": [...]} (ADR 0076).",
  "code": "QUERY_FORM_RETIRED",
  "path": "/where"
}
```

**The count route.** `POST /api/databases/{db}/query/count` is gone. A count is an aggregate (see [Aggregates and GROUP BY](#aggregates-and-group-by), the `group-global-count` example above). (**Freeze-1, next train**) The path is no route any more: it answers `404` like any other, no longer its own `QUERY_FORM_RETIRED` (the freeze deleted every refusal that only named a retired shape).

A policy's, a check's, a transform's and a route's `when` keep the `where`-clause form (`{ "and": [{ "column", "op", "value" }] }`): they are declared conditions, not query surfaces.

#### Restrictions per surface

A spec is the same document on every surface; a surface refuses the stages it cannot serve, with one code per restriction. The lists below are generated from the server's own restriction lists, so they are what the validator enforces.

<!-- BEGIN GENERATED QUERY-SPEC-RESTRICTIONS -->
<!-- Generated from Aouda.Protocol.Query.QuerySpecRestrictions (Query-2 S06, ADR 0076 D-16). Do not edit by hand: AOUDA_RESTRICTIONS_DOCS=write tools/dev/t QuerySpecRestrictionTests regenerates it. -->

### `Named` — a named query's definition (declaration file, schema apply)

Code: `NAMED_QUERY_*`.

| Stage | Refused | Code |
|---|---|---|
| `joins` | at most 3 joins | `NAMED_QUERY_TOO_MANY_JOINS` |
| `select` | required: a definition names its outputs (no default projection) | `NAMED_QUERY_PROJECTION_REQUIRED` |
| `limit` | required: an integer in 1..10000, or a param whose declaration has a max in 1..10000 | `NAMED_QUERY_UNCAPPED_LIMIT` |
| `offset` | a param offset's declaration has a max (the largest skip) | `NAMED_QUERY_UNCAPPED_LIMIT` |
| `count` | only with one source, no group and no distinct (and, at apply, a covered partition key) | `NAMED_QUERY_COUNT_UNBOUNDED` |
| `orderByChoices` | at most 32 lists, no two equal | `NAMED_QUERY_ORDER_BY_CHOICES_INVALID` |
| `params` | no parameter named as an identity (userId, sub, …, or starting _aouda): a caller never chooses another principal | `NAMED_QUERY_IDENTITY_PARAM` |

### `Live` — a subscription's spec (table or named query)

Code: `QUERY_STAGE_NOT_SUBSCRIBABLE`.

| Stage | Refused | Code |
|---|---|---|
| `joins` | a per-event join would be a second live evaluator (BL-170) | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `group` | aggregates are a materialized query's | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `having` | follows group | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `distinct` | a distinct row set is a materialized query's | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `offset` | a non-zero offset; the snapshot is the matching set (up to its limit) | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `after` | a subscription does not page | `QUERY_STAGE_NOT_SUBSCRIBABLE` |
| `now()` | read once per query, so a standing subscription cannot keep it current | `QUERY_STAGE_NOT_SUBSCRIBABLE` |

### `Maintainable` — a materialized query's spec (create body, declaration)

Code: `QUERY_SHAPE_NOT_MAINTAINABLE`. Two shapes are refused at the member that makes them: an aggregate or computed output whose `as` starts with `_` (the result's own columns are reserved), and a top-n over a source that has no key.

| Stage | Refused | Code |
|---|---|---|
| `joins` | no join in a maintained result yet (BL-010) | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `having` | a result maintains its groups, not a filter over them | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `distinct` | not a maintained shape | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `orderBy` | a result is read with its own order | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `offset` | a result is the whole set; it is paged when read | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `limit` | a result is the whole set; it is paged when read | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `after` | a result is the whole set; it is paged when read | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `params` | a result is maintained with no caller to bind a parameter | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `now()` | read once per query, so a maintained result cannot keep it current | `QUERY_SHAPE_NOT_MAINTAINABLE` |
| `the spec` | one of: Filter (where + select of columns); Aggregate (group.by of columns or dateTrunc(minute \| hour \| day \| week \| month \| year, column), aggregates count, sum, min, max, avg, first, last over columns, first / last ordered by one column); LatestPerKey / FirstPerKey (group.by of columns, pick n = 1 ordered by one column, descending / ascending); TopNPerGroup (pick n > 1 or no group.by, ordered by one column) | `QUERY_SHAPE_NOT_MAINTAINABLE` |

### `Branch` — the branch route (POST …/branches/{name}/query)

Code: `QUERY_STAGE_INVALID`.

| Stage | Refused | Code |
|---|---|---|
| `joins` | one source | `QUERY_STAGE_INVALID` |
| `group` | where, select, orderBy and a page only | `QUERY_STAGE_INVALID` |
| `having` | where, select, orderBy and a page only | `QUERY_STAGE_INVALID` |
| `distinct` | where, select, orderBy and a page only | `QUERY_STAGE_INVALID` |

### `RowPredicate` — a write's where (update, delete, batch, named mutation)

Code: `per line`.

| Stage | Refused | Code |
|---|---|---|
| `colRef.source` | one table: a column reference names no source | `QUERY_SOURCE_NOT_IN_SCOPE` |
| `param` | only in a named mutation | `QUERY_PARAM_UNBOUND` |
| `ifParam` | only in a named mutation, and only as a conjunct | `NAMED_QUERY_OPTIONAL_PREDICATE_INVALID` |
| `params` | a named mutation's parameter (declared or referenced) named as an identity (userId, sub, …, or starting _aouda) | `NAMED_QUERY_IDENTITY_PARAM` |

<!-- END GENERATED QUERY-SPEC-RESTRICTIONS -->

#### `POST /api/databases/{db}/tables/{name}/export`

Export **every row of one table** as column-batch frames, streamed while the scan reads them. A query never answers more than a page (`limit` is at most 10 000, and a whole result past `Aouda:Query:MaxResultRows` is refused); this route is where a whole table is read, and `aouda dump` reads it. It was `POST …/query` with `limit: 0` and frames.

**Request body** (every member optional; the path names the database and the table, so the body has no `database`, and a member it does not take is `400 REQUEST_MEMBER_UNKNOWN`):

<!-- no golden: the request type TableExportRequest (Aouda.Protocol) -->
```json
{
  "columns": ["id", "name"],
  "crossPartitionAccess": true
}
```

| Member | Type | Meaning |
|--------|------|---------|
| `columns` | string[] | The columns to export, in this order. Absent or empty: every column of the table, in its order. A column the table does not have is `COLUMN_NOT_FOUND`. (**MemExact, next train**) A column a frame cannot carry is `400 INVALID_COLUMN` before anything is read, the message naming the column and the rule: a name over 1,024 UTF-8 bytes, more than 4,096 columns, a column named twice in `columns`, a type no frame kind carries |
| `crossPartitionAccess` | boolean | Reads every partition of a partitioned table. Without it a partitioned table is refused `400 PARTITION_FILTER_REQUIRED`: the export has no `where` to satisfy the [partition guard](#the-partition-guard). Default `false` |

**The answer is frames only.** The request must accept them — `Accept: application/vnd.aouda.column-batch-v2` — or it is refused `406 INVALID_FORMAT` (a JSON read is `POST …/query`, a page at a time). The frame format, its headers and its end frame are those of [the column-batch frame response](#column-batch-frame-response), with one difference: the export has no JSON form to fall back to, so **a table whose `X-Aouda-Column-Types` would pass 3,072 bytes is exported without that header** (an export has no cursor) (**Freeze-1, next train**) — the frames are the same, and the types are the table's (`GET …/tables/{name}`); `aouda dump` never read the header; the freshness parameters (`at_least`, `waitMs`, `onExceeded`) are read as on `POST …/query`.

**The rows are the caller's.** The route needs `read` on the table, and exports the rows the caller's `read` statements admit ([row conditions](../auth/authorization.md#row-conditions)): a caller who may read none gets the columns it asked for and zero rows, built and never scanned. An unknown table is `404 TABLE_NOT_FOUND`.

**It is streamed, not held.** The server writes the frames while it reads the table, a batch at a time (tens of MB, sized to a quarter of the read path's memory ceiling), and states the row count and the statistics in the end frame. Such a read is **not refused** at the read path's memory ceiling (`503 MEMORY_BUDGET_EXCEEDED`, or `400 STATEMENT_TOO_LARGE`) or at `Aouda:Query:MaxResultRows`: both bound a result the server holds. A batch is sized from what the rows' frames actually cost — the first is one row group, so long strings are measured before they are batched — and the size only grows with what it meets: a table whose rows become much wider partway through can still pass the ceiling in one batch, and the read then ends with an error end frame (`STATEMENT_TOO_LARGE`, status 400, when that batch alone exceeds the ceiling; `MEMORY_BUDGET_EXCEEDED`, status 503, when other work held the memory). Frames are cut per row group (at most 65 536 rows, never past half the reader's 256 MB frame budget). `stats.rowsScanned` in the end frame is the rows the scan read (the rows of the row groups no statistic ruled out) and `executionMs` the time to the last frame; (**Freeze-1, next train**) under a row condition, `rowsScanned` is the rows exported and `segmentsAccessed` 0, as for [a query answer](#the-answer) (the scan's counts include rows the caller may not read). A string value over 16 MB fails the streamed read with an error end frame. (**MemExact, next train**) An export is always streamed: a column a frame cannot carry is refused `400 INVALID_COLUMN` up front (`columns`, above), where it used to make the read **held** instead — the whole table, up to `Aouda:Query:MaxResultRows`, held on the server.

---

### Named queries

Named queries are **server-authored [query specs](#post-apidatabasesdbquery) with holes** — a spec that carries `param` nodes (and optional `ifParam` predicates) — identified by the unique schema name (`^[A-Za-z][A-Za-z0-9_.]*$`). Browser-tier callers on the data-plane listener **cannot compose a query** — they send the name plus arguments. Identity is injected from the validated principal; it is never an argument. The closed list of what that surface cannot do is [What a browser-tier read cannot do](../guides/browser-tier-read-limits.md).

There is **no HTTP route that registers a definition** and **no inventory list** besides `GET …/schema/export` (already name-keyed). Definitions deploy through declarative schema apply (`namedQueries` in `aouda.schema.json`) or the declaration file. Clients send the name. Codegen (`npx @aouda/client generate` / `aouda generate`) is **optional** and emits Args/Row types only. See [Named queries](../guides/named-queries.md).

**A definition** (a `namedQueries.<name>` entry) has these members; the older top-level query members — `table`, `where`, `select`, `selectExpr`, `joins`, `orderBy`, `distinct`, `aggregates`, `groupBy`, `perKey`, `limit`, `offset`, `limitParam`, `offsetParam` — are [retired](#retired-members) and refused by name:

| Field | Notes |
|---|---|
| `spec` | The query: a [query spec](#post-apidatabasesdbquery) **without** `database` (it is the declaring database), without `params` values and without `after`. Holes are `{ "type": "param", "name": … }` nodes and `ifParam` predicates. A definition is held to the `Named` restriction ([Restrictions per surface](#restrictions-per-surface)): at most 3 joins; `select` required (there is no default projection); a `limit` that is an integer in 1–10 000 or a `param` whose declaration has a `max` in that range (`NAMED_QUERY_UNCAPPED_LIMIT`), and an `offset` parameter's `max` is the largest skip. `now()` with `dateAdd` is the server's clock for a one-shot read |
| `params` | Per-argument constraints: `required`, `min` / `max`, `enum`, `maxLength`, `maxItems`. **`required` is `true` when omitted**, except for a parameter that only an `ifParam` names or that is the `limit` / `offset` parameter: write `"required": false` explicitly for any other optional argument. A parameter named as an identity (`userId`, `sub`, … or starting `_aouda`) is refused at apply (`NAMED_QUERY_IDENTITY_PARAM`): a caller never chooses another principal. The `serverTime` constraint is gone |
| `count` | Boolean. When true, execute returns `totalMatches`. Apply rejects a count that is not bounded — one source, no `group`, no `distinct`, a covered partition key (`NAMED_QUERY_COUNT_UNBOUNDED`) |
| `orderByChoices` | Up to 32 lists of `OrderItem[]`, no two equal (`NAMED_QUERY_ORDER_BY_CHOICES_INVALID` at apply). A call's `orderByIndex` picks one; it **replaces** `spec.orderBy` |
| `freshness` | Declared on the named query: `readYourWrites`, `maxLagBytes`, `maxStalenessMs`, `waitMs`, `onExceeded`. See [Freshness](../guides/freshness.md). Budget-only edits do not fire `named_query_body_changed`. A name with no `freshness` block is fail-safe (primary-only + `readYourWrites`). |
| `version`, `deprecatedAt`, `sunsetAt` | The definition's version and its deprecation window |
| `ifParam` (in `spec`) | `{ "type": "ifParam", "param": "status", "then": <predicate> }` is true when the parameter is not given, else `then`. It may stand only as a **conjunct** — the whole of a `where`, `filter` or `having`, or a direct argument of an `and` that is itself a conjunct — never under `or`, `not`, `conditional`, a join's `on` or a `select` (`NAMED_QUERY_OPTIONAL_PREDICATE_INVALID` at apply). See [Optional predicates](../guides/named-queries.md#optional-predicates-ifparam) |

A definition applied through `schema/apply`:

<!-- golden: named-apply -->
```json
{
  "schema": {
    "namedQueries": {
      "ordersByCustomer": {
        "spec": {
          "from": { "table": "orders" },
          "where": {
            "type": "call", "fn": "and",
            "args": [
              { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "customerId" }, { "type": "param", "name": "cid" } ] },
              {
                "type": "ifParam", "param": "status",
                "then": { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "status" }, { "type": "param", "name": "status" } ] }
              }
            ]
          },
          "select": [
            { "expr": { "type": "colRef", "col": "id" } },
            { "expr": { "type": "colRef", "col": "amount" } },
            { "expr": { "type": "colRef", "col": "placedAt" } }
          ],
          "orderBy": [ { "expr": { "type": "colRef", "col": "placedAt" }, "descending": true } ],
          "limit": { "type": "param", "name": "pageSize" }
        },
        "params": {
          "cid": { "required": true },
          "status": { "enum": ["paid", "open", "cancelled"] },
          "pageSize": { "min": 1, "max": 2 }
        },
        "orderByChoices": [
          [ { "expr": { "type": "colRef", "col": "placedAt" }, "descending": true } ],
          [ { "expr": { "type": "colRef", "col": "amount" }, "descending": true } ]
        ]
      }
    }
  },
  "options": { "dryRun": false }
}
```

**A refused definition.** A definition the validator refuses is `400`, with `path` into the apply body (`/schema/namedQueries/<name>/spec/limit`); a definition that is well formed but names a column or table the catalog does not have is that entry's `Failed` result in the answer, its reason starting with the code. Only `NAMED_QUERY_*` apply refusals are listed in [Error Codes](#named-query-streaming-and-data-plane-errors).

There is no `?alias=` / `X-Aouda-Named-Query-Alias` / body `alias`. Freshness is keyed by the path, batch, or subscribe **name**.

Base path: `/api/databases/{db}/named-queries`

The execute and batch bodies are path-scoped. They do **not** require a `database` field (unlike ad-hoc `POST …/query`).

| Method | Path |
|--------|------|
| `POST` | `/api/databases/{db}/named-queries/{name}/query` |
| `POST` | `/api/databases/{db}/named-queries/batch` with `{ "queries": [{ "name", "args" }, …] }` |
| `POST` | `/api/databases/{db}/named-mutations/{name}/execute` |

#### `POST /api/databases/{db}/named-queries/{name}/query`

Execute one named query by unique name.

**Request body:**

| Member | Type | Meaning |
|---|---|---|
| `args` | object | The arguments, by parameter name; names are matched without case. May be omitted or `{}` when the definition has no required parameter |
| `orderByIndex` | integer | Picks `orderByChoices[i]` in place of the spec's `orderBy`. Out of range, or a definition with no choices: `400 NAMED_QUERY_ORDER_BY_INDEX` at `/orderByIndex` |
| `after` | string | The previous answer's `nextCursor`; continues the page |
| `crossPartitionAccess` | boolean | Omit when `false`. See below |

<!-- golden: named-execute -->
```json
{ "args": { "cid": 1 } }
```

An argument is **typed by where its parameter stands**, as a literal is: a `Timestamp` column's argument is ISO-8601 text (a tick number is refused), a page-size argument is an integer (text is refused) — `400 NAMED_QUERY_BIND_FAILED` at `/args/<name>`. A required argument that is missing is `400 NAMED_QUERY_PARAM_REQUIRED` at `/args/<name>`. An argument is checked against its declaration (`min`, `max`, `enum`, `maxLength`, `maxItems`); an `ifParam` is its predicate when its argument was given (a JSON `null` is not given) and drops out when it was not. An optional argument that was not given and is compared by `eq` / `ne` reads as `isNull` / `isNotNull`. A `limit` parameter that is not given is its declared `max`; an `offset` parameter that is not given is `0`.

<!-- golden: refuse-named-bind-failed -->
```json
{
  "error": "Argument 'status' must be one of paid, open, cancelled.",
  "code": "NAMED_QUERY_BIND_FAILED",
  "path": "/args/status"
}
```

**`crossPartitionAccess`** (boolean, optional, camelCase, omit when `false`; **BL-1227, 0.9.0**). A named query whose definition binds no partition key on a partitioned table is refused `PARTITION_FILTER_REQUIRED` (on the admin listener the message reads `Named query '<name>' reads table '<table>', partitioned by <keys>, without binding every partition key. Pass crossPartitionAccess with the call. In the definition, bind every partition key with eq or in (in its source's filter or its where), or set its source's crossPartitionAccess (the author's standing waiver). A waiver waives this guard only: the rows are still the credential's grants.`, with no `path` and `details` `Table: <table>, Missing partition keys: <keys>`; the data-plane listener's text is in [Partitioning](../guides/partitioning.md#the-crosspartitionaccess-flag-a-cost-waiver-never-a-grant)). Send `"crossPartitionAccess": true` in the body of the call to waive that guard. It is per call, the caller's: it waives the guard for **every** source of the definition (a definition's own `source.crossPartitionAccess` is the author's standing waiver). It waives the guard only, so the rows are still the credential's access grants. It is honoured on the **admin listener only**; the data-plane listener ignores it and the guard decides ([the browser tier's rule](../guides/browser-tier-read-limits.md#crosspartitionaccess-on-the-data-plane-listener)).

```json
{ "args": { "ticker": "AAPL" }, "crossPartitionAccess": true }
```

**Query parameters:** `readPreference` as on ad-hoc query. (**Lead S12, 0.6.0**) There is no `format` parameter any more: any `format=` is refused `400 INVALID_FORMAT`, and the result is always column arrays. Freshness: `at_least`, `waitMs`, `onExceeded`, `maxLagBytes`, `maxLagSeconds`, `maxStalenessMs`, `readYourWrites`. The named query’s declared `freshness` is keyed by `{name}`. A name with no `freshness` block is fail-safe: primary-only + `readYourWrites`. Loosening (call site weaker than the declared budget, or non-`Primary` on fail-safe) is 400 `FRESHNESS_LOOSENED`.

**Success (200):** the [answer of `POST …/query`](#the-answer) (`columns`, `types`, `data`, `rowCount`, `stats`, **`token`**), run through the same entry.

- `nextCursor` is present when more rows follow the page and the definition can page (an ordered one over `Strict`-keyed sources); pass it as `after` to read the next page. `limit` is the definition's, or the `limit` parameter's argument, and may change from page to page. A definition's fixed `offset` applies to the **first page only**: with `after` it is not applied.
- A cursor is bound to **the query, its definition and the caller**: another query's cursor, one of a definition that has changed since, another principal's, or `POST …/query`'s is `400 QUERY_CURSOR_INVALID` at `/after`.
- When the definition declared `count: true`, `totalMatches` is present: the rows the bound spec answers **before** its page (`offset`, `limit` and `after` ignored), under the caller's rule — **the same number on every page**.
- `types` name a decimal `Decimal(p,s)` and its values are strings at the scale; a joined output is named as the definition's `select` names it (a bare column by its `col`, not `table.col`).
- When the name is deprecated, `warnings` is present.

The first page of `ordersByCustomer` with `pageSize` 1, and the second with `after`:

<!-- golden: named-execute-page-1 -->
```json
{ "args": { "cid": 1, "pageSize": 1 } }
```

<!-- golden: named-execute-page-1 -->
```json
{
  "columns": ["id", "amount", "placedAt"],
  "types": ["Int64", "Decimal(18,2)", "Timestamp"],
  "data": [[102], ["80.50"], ["2026-11-30T15:30:00Z"]],
  "rowCount": 1,
  "nextCursor": "<cursor>"
}
```

<!-- golden: named-execute-page-2 -->
```json
{ "args": { "cid": 1, "pageSize": 1 }, "after": "<cursor>" }
```

<!-- golden: named-execute-page-2 -->
```json
{
  "columns": ["id", "amount", "placedAt"],
  "types": ["Int64", "Decimal(18,2)", "Timestamp"],
  "data": [[101], ["120.00"], ["2026-11-24T09:00:00Z"]],
  "rowCount": 1
}
```

With a deprecated name:

```json
{
  "columns": ["ticker", "qty"],
  "types": ["String", "Int64"],
  "data": [["AAPL"], [10]],
  "rowCount": 1,
  "stats": { "rowsScanned": 2, "rowsReturned": 1, "segmentsAccessed": 1, "executionMs": 1 },
  "warnings": [
    { "code": "NAMED_QUERY_DEPRECATED", "name": "equity.quoteByTicker", "sunsetAt": "2026-12-01T00:00:00Z" }
  ]
}
```

**Errors** (every one that names a member carries `path`):

| Status | Code | When |
|--------|------|------|
| 404 | `NAMED_QUERY_NOT_FOUND` | No such named query, or the caller may not `execute` it on the data plane (the same answer). No `path` |
| 400 | `NAMED_QUERY_PARAM_REQUIRED` | A required argument is missing; `path` `/args/<name>` |
| 400 | `NAMED_QUERY_BIND_FAILED` | An argument fails its declaration or its type; `path` `/args/<name>` |
| 400 | `NAMED_QUERY_ORDER_BY_INDEX` | `orderByIndex` out of range; `path` `/orderByIndex` |
| 400 | `QUERY_CURSOR_INVALID` | `after` is not a cursor of this query, definition and caller, or has expired; `path` `/after` |
| 400 | `PARTITION_FILTER_REQUIRED` | A source needs a partition filter the definition does not bind |
| 409 | `MATERIALIZED_QUERY_RESULT_SCHEMA_STALE` | A materialized result the definition reads is being rebuilt to a new schema (a carried column of its source was dropped or retyped); **retry** once the rebuild has published. No `path` |
| 429 | `IDENTITY_QUOTA_EXCEEDED` | Data-plane quota |

<!-- golden: refuse-named-order-by-index -->
```json
{
  "error": "orderByIndex 5 is out of range: the definition has 2 orderByChoices.",
  "code": "NAMED_QUERY_ORDER_BY_INDEX",
  "path": "/orderByIndex"
}
```

A refusal that comes from inside the stored definition (a member the caller did not write) carries no `path`. A named query runs under the caller's `execute` statement: there is no definer / `runAs` field. The statement's `where` is added to the definition's primary table (`from`). The tables it joins are read as the definition wrote them, whatever the caller's table statements say (**BL-1464, 0.16.0**; [Execute](../auth/authorization.md#execute)).

#### `POST /api/databases/{db}/named-queries/batch`

Read-only batch envelope. Every element is evaluated against **one read snapshot**. HTTP **200 means the envelope was accepted** — a per-element policy deny or bind failure is a positional `{ code, error, path }` and does **not** fail the other slots.

**Request body:** `queries` is a list of `{ "name", "args", "orderByIndex", "crossPartitionAccess", "after" }`, each member as on a single execute.

<!-- golden: named-batch -->
```json
{
  "queries": [
    { "name": "ordersByCustomer", "args": { "cid": 3 } },
    { "name": "ordersByCustomer", "args": { "cid": 3, "status": "open" } }
  ]
}
```

Each element may also carry **`crossPartitionAccess`** (boolean, camelCase, omit when `false`; **BL-1227, 0.9.0**), with the same meaning as on a single call: it waives `PARTITION_FILTER_REQUIRED` for that element only, never widens what the credential sees, is honoured on the admin listener only, and is ignored on the data-plane listener. There is no flag on the envelope: set it on each element that needs it.

```json
{ "queries": [ { "name": "equity.allQuotes", "args": {}, "crossPartitionAccess": true } ] }
```

**Cap:** 32 (`MaxNamedQueryBatchSize`). Named-mutation names are illegal in this envelope.

**Success (200)** — positional `results` (same length as `queries`) and one `token`. A slot that succeeded is the answer of a single execute, with its own `nextCursor` and `totalMatches`; a slot that was refused is `{ "code", "error", "path" }`, with `path` rooted at the **batch body** (`/queries/1/args/status`, `/queries/0/after`):

<!-- golden: named-batch (its decimals as strings, as appendix 2.5 and the server have them; the golden file writes numbers) -->
```json
{
  "results": [
    {
      "columns": ["id", "amount", "placedAt"],
      "types": ["Int64", "Decimal(18,2)", "Timestamp"],
      "data": [[107, 104], ["33.25", "200.00"], ["2026-12-01T06:00:00Z", "2026-11-29T23:59:00Z"]],
      "rowCount": 2
    },
    {
      "columns": ["id", "amount", "placedAt"],
      "types": ["Int64", "Decimal(18,2)", "Timestamp"],
      "data": [[107], ["33.25"], ["2026-12-01T06:00:00Z"]],
      "rowCount": 1
    }
  ],
  "token": "<token>"
}
```

A refused slot:

```json
{
  "results": [
    {
      "code": "NAMED_QUERY_NOT_FOUND",
      "error": "Named query 'equity.unknown' was not found."
    }
  ]
}
```

**Envelope 400** (no `results`). Same `ProtocolError` shape as other HTTP errors (`code` + `error`, and `path` where it names a member):

Empty `queries`:

```http
POST /api/databases/trading/named-queries/batch
Content-Type: application/json

{ "queries": [] }
```

<!-- golden: refuse-named-batch-empty -->
```json
{
  "error": "A batch needs at least one query.",
  "code": "NAMED_QUERY_BATCH_EMPTY",
  "path": "/queries"
}
```

Over cap (33 names):

```json
{ "code": "NAMED_QUERY_BATCH_TOO_LARGE", "error": "Named query batch exceeds 32 elements.", "path": "/queries" }
```

A named-mutation name in `queries`:

```json
{ "code": "NAMED_QUERY_BATCH_MUTATION", "error": "Named query batch must not include a named mutation.", "path": "/queries/1/name" }
```

(**BL-1417, 0.12.0**) The route needs a credential and nothing else (`anonymous` cannot run a batch, whatever it may `execute` one at a time); each slot is authorised separately, and a slot the caller may not execute (no `execute` statement for its name) is that slot's `NAMED_QUERY_NOT_FOUND` on both listeners, the same as an unknown name. A caller who may execute none gets HTTP 200 with every slot masked, not a 403. An unsigned data-plane caller keeps the **request-level 404** `NAMED_QUERY_NOT_FOUND`, and the admin listener keeps 401 for it. (**BL-1417 review, 0.13.0**) When no slot is admitted the response is `{ "results": [ …NAMED_QUERY_NOT_FOUND slots… ], "token": "" }`; a slot naming a mutation is `NAMED_QUERY_BATCH_MUTATION` only for a caller that may execute that mutation, and an unknown slot for anyone else.

`INVALID_FORMAT` when the request names `?format=` at all (**Lead S12, 0.6.0**: every slot is column arrays; it used to choose `columnar` or `rows`).

Do **not** reuse `POST …/tables/{name}/rows/batch` (`BatchMutationMessage`) — that is ad-hoc update/delete on one table.

### Named mutations

Named mutations are the write-side mirror: name-addressed insert/update/delete templates over ADR 0037 expressions. **Invoker rights only.** They are **not** members of the read batch.

**`op`** is one of `insert`, `upsert` (**BL-637, 0.1.37**), `update`, `delete`.

**An `update` or `delete` finds its rows with a `where` expression**: the definition's `where` is an [`Expr` of type `Bool`](#where-clause) over the target table (the `RowPredicate` restriction of a write), and a delete's `orderBy` is a list of order items (`{ "expr": { "type": "colRef", "col": "ts" }, "descending": true }`, the expression a bare column of the table). The definition's `limit` and `limitParam` keep their meaning. A `where` may hold:

- **`param` nodes** — `{ "type": "param", "name": "id" }`, a value from `args` at execute, typed by the column it is compared with and checked against the parameter's declaration (`min`, `max`, `enum`, `maxLength`, `maxItems`) as a named query's argument is;
- **`ifParam` conjuncts** — `{ "type": "ifParam", "param": "status", "then": <predicate> }`: the predicate when the argument is given, dropped when it is not; only as a conjunct (`NAMED_QUERY_OPTIONAL_PREDICATE_INVALID`). A `where` left with **no** conjunct at execute is refused `NAMED_MUTATION_BIND_FAILED`: the mutation would reach every row.

<!-- no golden: the RowPredicate form of write-where, with a param hole -->
```json
{
  "op": "update",
  "table": "orders",
  "where": {
    "type": "call", "fn": "eq",
    "args": [ { "type": "colRef", "col": "id" }, { "type": "param", "name": "id" } ]
  },
  "set": { "status": { "param": "status" } }
}
```

A parameter named as an identity (`userId`, `sub`, … or starting `_aouda`) is refused at apply (`NAMED_QUERY_IDENTITY_PARAM`). The old `where` in the `and` / `or` / `groups` form, with `column` / `op` / `value` / `param` / `whenParamPresent` conditions, is `QUERY_FORM_RETIRED` in a declaration, and a definition stored in that form is refused when the catalog is loaded, by name: define the mutation again.


**`insert` never overwrites.** An `op: "insert"` that names a primary key a live row already holds
answers **`409 DUPLICATE_PRIMARY_KEY`** (**BL-636, 0.1.37**; before that it arrived as
`500 INTERNAL_ERROR` with the real cause only in the server log). The `details` field carries the
engine's own sentence, including the offending key.

**`op: "upsert"`** (**BL-637, 0.1.37**) is write-or-replace by primary key: same `values` row
template as `insert`, same `batchParam` support, and a result carrying both `rowsInserted` and
`rowsUpdated`. It requires the table to declare a primary key — `upsert` on a keyless table is
refused at schema apply, since there would be nothing to match on, and its execute is refused `400 UPSERT_REQUIRES_PRIMARY_KEY` with
nothing written if the table has no key by then (**Freeze-1, next train**; it inserted the rows). It is last-write-wins on the
whole row, not a partial merge. A key named twice in one batch is written once, holding the later
row's values (**ColumnarMerge S07, 0.2.0** — before it, a key new to the table and repeated in
one batch was stored twice). This is the op for a row written repeatedly under a key the caller
does not choose — a presence heartbeat or typing indicator keyed by
`derived: { "identity": "subject" }` — where `insert` succeeds exactly once and `update` never
succeeds at all. See [Named mutations § choosing
`op`](../guides/named-queries.md#choosing-op).

(**BL-1227, 0.9.0; BL-1464, 0.16.0**) An upsert that finds a row under the key replaces it only if the `where` of the caller's `execute`
statement admits **that** row too, else `403 AUTH_ROW_DENIED` and no row of
the call is written. The message names the key, not the stored row's partition. A caller whose statement has no `where` is not
checked. See [Row conditions](../auth/authorization.md#row-conditions).


**What a `values` / `set` entry may be.** Exactly three forms:

| Form | Meaning |
|------|---------|
| `"Qty": 10`, `"Note": null`, `"Vec": [0.1, 0.2]` | A **bare literal** — any JSON value that is not an object. |
| `"Qty": { "param": "qty" }` | A **parameter hole**, filled from `args` at execute. |
| `"Qty": { "value": 10 }` | A **constant**, spelled explicitly. The wrapped value may be a scalar, `null`, or an array — but not an object. |

The object shape is reserved for those two one-key forms, because `{ "param": … }` already claims it: a bare object constant would be indistinguishable from a mistyped hole. Any other object node — an unknown key (`{ "valu": 0 }`), both keys at once, an empty object, or an object nested under `value` — fails **schema apply** with `NAMED_MUTATION_VALUE_NODE_INVALID`, naming the field (`values` / `set`), the column, and the keys it actually found. A definition stored before that check existed still loads, and its `execute` fails with `NAMED_MUTATION_BIND_FAILED` naming the column (BL-479 — previously such a node was carried into the row and surfaced as an untyped `INVALID_REQUEST` from deep in column conversion).

(**BL-035, 0.9.0**) **A parameter or a literal bound to an [array column](../guides/array-columns.md)** takes the column's JSON
form: an array (`"Rates": { "param": "rates" }` with `"rates": [0.0412, 0.0398]`, or the literal `"Tenors": [30, 90, 180]`), a base64
string for a `Byte[]`, `null` for a null cell. A bad value is refused `400 NAMED_QUERY_BIND_FAILED` for a parameter and
`NAMED_MUTATION_BIND_FAILED` for a literal, naming the parameter, the column and the element (*"Parameter 'd' (Double[] column 'D'):
Element 0 of the Double[] value is NaN; array elements must be finite numbers (NaN and ±Infinity are refused)."*). `upsert` and
`update … set` write the whole array. Refused when the definition is applied (that entry is `Failed`, reason starting
`ARRAY_COLUMN_UNSUPPORTED:`): a `setExpr` that targets or reads an array column, an `orderBy` on one, and a `min` / `max` /
`maxLength` / `enum` constraint on a parameter written to one. A `batchParam` row's array is one JSON array in the parameter's slot
of the column arrays.

To store a JSON document in a `String` column, send it as a JSON **string** (`"Meta": "{\"a\":1}"`), not as a bare object.

**Batch insert (`batchParam`, BL-416).** An `op: "insert"` definition may declare `batchParam`, the name of a parameter carrying **many rows of arguments**, so one `execute` call inserts many rows. (**Lead S12, 0.6.0; breaking**) That argument is **column arrays**: `columns` names parameters, `data` holds one array per parameter (all the same length, one value per row), and the optional `absent` lists, per parameter, the rows that do not give it. Row *i*'s given cells fill that row's `{"param": …}` holes, overriding the top-level `args` of the same name, exactly as a row object's keys did before; a parameter a row does not give falls back to `args`. An **array of row objects is refused `400 ROW_OBJECTS_UNSUPPORTED`** (it was the only form before). `values` stays the per-row template. The batch parameter's `NamedQueryParamConstraint` **must** declare `maxItems` — schema apply rejects a `batchParam`-bearing definition without one (`NAMED_MUTATION_BATCH_MAX_ITEMS_REQUIRED`) and rejects `batchParam` on `update` / `delete` (`NAMED_MUTATION_BATCH_NON_INSERT` — `upsert` is allowed, being row-shaped; batching those is a separate, still-deferred predicate-shaped question — see [Named mutations](../guides/named-queries.md#named-mutations)). Bind is **all-or-nothing**: the cap (`maxItems` counts rows) and every row are checked before any row is inserted — one bad row fails the whole call and names its row index in `rowErrors`, the same shape as insert-transform per-row errors.

Definition:

```json
{
  "op": "insert",
  "table": "PriceTick",
  "values": {
    "ticker": { "param": "ticker" },
    "px": { "param": "px" }
  },
  "batchParam": "rows",
  "params": {
    "ticker": { "maxLength": 8 },
    "px": {},
    "rows": { "maxItems": 20000 }
  }
}
```

Execute:

```json
{
  "args": {
    "rows": {
      "columns": ["ticker", "px"],
      "data": [["AAPL", "MSFT"], [189.2, 402.1]]
    }
  }
}
```

A definition without `batchParam` is unaffected — `args` stays one flat object of parameter values, exactly as before.

**autoIncrement primary keys.** Omitting an `autoIncrement` column means the same as sending `0` — auto-generate — and `generatedValues` carries the allocated id either way. Any of the three entry forms works when you want to be explicit:

- `"Id": 0` — the shortest, when every call auto-generates.
- `"Id": { "value": 0 }` — the same constant, spelled explicitly.
- `"Id": { "param": "id" }` with `0` sent per row — when the caller decides.

⚠️ **Two boundaries did not change.** An explicit `null` is still not a request to generate — validation decides, and nothing new is claimed about nullability. And under `identityInsert: true`, omitting the column is **still an error**: you asked to control the identity and then did not supply one.

See [Insert rows](#post-apidatabasesdbtablesnamerows).

#### `POST /api/databases/{db}/named-mutations/{name}/execute`

**Request body:** `{ "args": { … } }`. For a `batchParam` definition, `args[batchParam]` is the rows as column arrays (`{columns, data, absent?}`, **Lead S12, 0.6.0**; it was an array of row objects, now refused `ROW_OBJECTS_UNSUPPORTED`); every other field is unchanged.

**Success (200):** the same mutation result the corresponding ad-hoc insert/update/delete returns (`rowsInserted` / `rowsUpdated` / `rowsDeleted`, optional `rows` for `RETURNING`, in a read's value forms and with `Decimal(p,s)` types — [`returning`](#patch-apidatabasesdbtablesnamerows--extended-fields-p27)), plus optional `warnings` (`NAMED_MUTATION_DEPRECATED`). A batch insert's `rowsInserted` is the number of batch rows bound. `insert` and `upsert` return `rows` too when the definition declares `returning` — the rows written, an upsert's one per key as stored (**NativeClients, 0.4.0**; BL-639).
(**Horizon, 0.5.0**) On a table with [retention](../guides/retention.md), `insert` and `upsert` results carry `expiredRows` —
rows whose time lies below the table's horizon or is an explicit `null` — omitted when 0. Such a row is left out before it is logged,
except an upsert row that replaces a key a read returns: it is logged and buffered, hidden by every read and dropped by the next
flush (the key disappears from reads), and counted in `rowsUpdated` **and** in `expiredRows`. The two counts overlap only for such a
row, so `rowsInserted + rowsUpdated + expiredRows` can exceed the rows sent.

A named mutation waits for its **write concern** as every write does: its table's, else its
database's (the execute body has no `writeConcern` of its own). On a replica-set member, `majority` or `all` is answered only once that
many members hold the write durably, and the result carries `writeConcernStatus` (an `upsert`'s too) as an
[insert's](#post-apidatabasesdbtablesnamerows) does; a concern that does not hold in time is answered by `onWriteConcernTimeout` —
`504 WRITE_CONCERN_TIMEOUT` for `Fail`, the write applied and not acknowledged. On a database at durability `os`, a `majority` or `all`
default is refused `400 WRITE_CONCERN_UNSUPPORTED_FOR_DURABILITY` before anything is written. A standalone server waits for nothing. Until
the train a named mutation waited for no concern: on a member it was answered before any replica held it. An `update` or `delete` that
matched no row answers the position the database had reached and waits for its concern there, as the table routes do; one whose `execute`
statement's `where` admits no row answers the token of the state the caller can read. Both answered a token at position 0 before, which a
reader takes for the database's first term.

**Errors:** `NAMED_MUTATION_NOT_FOUND` (404), `NAMED_MUTATION_BIND_FAILED` (400), `NAMED_QUERY_PARAM_REQUIRED` (400 — a required arg was omitted, including a missing `batchParam`), `NAMED_MUTATION_RETURNING_OVERFLOW` (400), `MEMORY_BUDGET_EXCEEDED` (503 + `Retry-After` — a DELETE / UPDATE whose matches do not fit the read budget now, nothing changed; **BL-817, 0.3.0**), `STATEMENT_TOO_LARGE` (400, no `Retry-After` — a DELETE / UPDATE whose matches alone exceed the read path's ceiling, which no retry can satisfy; nothing changed; narrow the statement), `WRITE_CONFLICT` (409 — a DELETE / UPDATE whose matched rows other writers kept changing through 16 attempts, nothing changed, retry; **BL-881, 0.3.0**), `IDENTITY_QUOTA_EXCEEDED` (429), `WRITE_CONCERN_TIMEOUT` (504 — applied, its write concern not met in time; do not re-send it as-is) and `WRITE_CONCERN_UNSUPPORTED_FOR_DURABILITY` (400, nothing written). On the data-plane listener, a caller with no `execute` statement for the name (`anonymous` included) gets 404 `NAMED_MUTATION_NOT_FOUND` (same envelope as unknown); the admin listener answers 401 / 403. A batch-element bind failure's 400 body includes `rowErrors: [{ "index", "code", "message" }]` naming the offending row index — the whole call fails, no row is inserted. `NAMED_MUTATION_BIND_FAILED` also covers a `values` / `set` entry that is an unrecognised object node, naming the column. Schema apply also rejects `NAMED_MUTATION_UNCAPPED_DELETE`, `NAMED_MUTATION_RETURNING_STAR`, `NAMED_MUTATION_VALUE_NODE_INVALID`, `NAMED_MUTATION_BATCH_NON_INSERT`, and `NAMED_MUTATION_BATCH_MAX_ITEMS_REQUIRED`.

### Schema and branches

`apply` and the branch create, delete and merge need `manage` on the database; `diff`, `export` and the list, get and diff of branches need `read` on
`<db>/table/*` (a statement that names one table does not cover it); a branch query needs `read` on the table, a branch insert `write` on `<db>/table/*`.

#### `POST /api/databases/{db}/schema/apply`

(**BL-1178, 0.9.0**) A document that would leave a table with no columns is `400 INVALID_REQUEST`. The message says nothing
was applied and names the table. That includes `dryRun: true`. Nothing in the document is applied. Dropping the table is not this
refusal. Dropping every old column and adding one new column is allowed when `allowDestructive` is true. Only a table whose
columns the document adds, drops or renames is judged (**next train**): a table that already has no columns and
that the document leaves alone (an edge table created with no property column through the .NET engine API) no longer fails the
apply. Before, such a table made every apply on its database `400 INVALID_REQUEST`.

**The body is read strictly** (**BL-1460, 0.14.0**). The body is `{ "schema": { … }, "options": { "allowDestructive": false,
"dryRun": false } }` and nothing else; `options` and both flags are optional, and a flag is `true` or `false` (a string is refused).
In the document, a member the schema format does not have, or a known member in another case, is refused, never ignored:
`400 SCHEMA_UNKNOWN_MEMBER`, every such member named with its JSON pointer and, when one is close, the member meant:

```json
{ "error": "Invalid schema: unknown member 'nulable' at /tables/orders/columns/status; did you mean 'nullable'?", "code": "SCHEMA_UNKNOWN_MEMBER" }
```

Before, the member was dropped (`"nulable": true` made a non-nullable column; a misspelt `"dryrun"` applied for real). A security member of the
0.14 access model is an unknown member (**BL-1464, 0.16.0**).

**Document-level errors refuse the whole document** (**BL-1460, 0.14.0**). The checks that need no catalog run first, with the
server's named-query ceilings: partition and `pkUniqueness` values, column defaults, the shape and ceilings of named queries and mutations, and the
document rules (column types, a `partitionKey` or `clusterColumns` entry that is not a column of the table, …). Any of them is
`400 INVALID_REQUEST` naming each `<JSON pointer>: <reason>`, and **nothing is applied**, `dryRun` or not. Before, the valid tables beside
the error were created and the bad one came back as a `Failed` entry in a `200`. What needs the catalog (a named query that names a
missing column, a reference to another table) is still found per change during the apply.

A table of the document whose `columns` hold two names equal without case (`Region` and `region`) is a
document-level error (`400 INVALID_REQUEST`, nothing applied, `dryRun` too); adding a column whose name the live table holds in another
case is that change's failed entry (`COLUMN_EXISTS`'s message).

**The response names its enums**. Each of `result.entries` is `{ "changeType", "tableName", "columnName",
"status", "reason" }`; `changeType` is the change's name (`"AddColumn"`, `"UpdatePkUniqueness"`, … — the names `schema/diff` answers as a
change's `type`), and `status` is `"Applied"`, `"Skipped"`, `"Failed"` or, in a dry run, `"Planned"`. `result.summary` counts them
(`totalChanges`, `applied`, `skipped`, `failed`, `planned`); `historyId` is the migration recorded, or `null`.

```json
{ "result": { "entries": [ { "changeType": "AddColumn", "tableName": "orders", "columnName": "note", "status": "Applied", "reason": null } ],
              "summary": { "totalChanges": 1, "applied": 1, "skipped": 0, "failed": 0, "planned": 0 } },
  "historyId": 7, "warnings": null }
```

`GET …/schema/history?limit=&offset=` answers the recorded migrations, newest first: `{ "id", "timestamp", "source", "schemaHash",
"changes", "appliedBy" }`, `source` one of `"ApiApply"`, `"ManualDdl"`, `"Inference"`, `"BranchMerge"`, `"DeclaredApply"` (the [migration sources](../guides/schema.md#migrationsource)), and each change `{ "changeType", "tableName",
"columnName", "status", "reason" }` by the same names. Before, the apply's `changeType` and `status`, a diff change's `type` and the
history's `source` were the enums' integers (`"status": 2` for a failed entry); a client that read those numbers reads names now.

`GET …/schema/export` writes the document as `schema apply` reads it: no `null` members (it used to write `"or": null` in a `where`),
so an export applies back as no change.

#### `POST /api/databases/{db}/schema/diff`

The body is the `SchemaDocument` alone, read as strictly as by `schema/apply` (**BL-1460, 0.14.0**): an unknown or wrong-case member is
`SCHEMA_UNKNOWN_MEMBER`, and a document-level error is `INVALID_REQUEST` before any plan is
computed, so a diff never shows a plan for a document `schema/apply` would refuse whole. (A named query that names a missing column is
found only by the apply, against the catalog.) `?format=markdown` answers the plan as text. A changed named query or mutation is
`UpdateNamedQuery` / `UpdateNamedMutation`. `?access` and the members of the removed access-surface diff are refused `400 INVALID_REQUEST`
(**BL-1464, 0.16.0**).

#### Branch routes

(**BL-1209, 0.9.0**) A branch name is one segment of 1–64 ASCII letters, digits, or hyphens, not `main` and not a Windows device name. `/`, `\`, `..`, a drive, a rooted name, a trailing dot or space, and `_` are refused. Every branch route answers `400 INVALID_REQUEST` and writes nothing.

#### `POST /api/databases/{db}/branches`

Create a branch of the database as it is now. The body is `{ "name", "from" }`; `from` is optional and only `"main"` is accepted.
**`201`** answers the branch (`name`, `from`, `createdAt`, `diff`).

**What a new branch holds**. The create takes one cut of the database under its commit fence, as a backup
does: every write the database acknowledged before the request is in the branch whole — rows still in the write buffer included, and
both halves of an update — and a write that races the create is in it whole or not at all. Before, a branch was made from a catalog
snapshot alone and lacked every buffered row, both versions of a flushed row whose update was buffered, and could name a segment
already deleted (BL-1713). A create is therefore the catalog plus a copy of the database's buffered rows, not metadata only; the copy
is written into the branch's own directory and moved into its own segments when the branch is first used.

One kind of table is not copied: a table at durability `memory` is **empty** in the branch, as after a restore (its rows end with the
process). An **edge table** is copied whole — its buffered edges and its buffered ordinary rows: the create seals the database's edge buffers into segments, as a backup does, so the branch
inherits them (an earlier draft of this release left an edge table's buffered edges and rows out).

**A branch writes over what it inherited**. An `UPDATE`, a `DELETE`, an insert of a keyed table and
an edge delete on a branch apply to the rows the branch inherited from the database, in a cold segment too; the database's rows are
not changed (copy on write). Before, every such write over a row the branch inherited in a cold segment — an edge table's sealed
edges included — failed with `500`. (**Freeze-1, next train**) A vector is a column of its row, so a branch holds the vectors of the rows it inherited, as every other column; the branch's query route refuses a [nearest source](#nearest-sources) (`400 QUERY_STAGE_INVALID`). The vector search the embedded engine offered a branch is gone with the side store.

**A branch keeps the values of its create**. What the database rewrites in its stored rows after the
create — a derived column's changed expression recomputed over its rows, a column's stored pages rewritten for a new type — does not
reach the branch: the branch reads every segment it inherited as it was at the create, and the database keeps those files while a
branch still reads them (disk the database frees only once the branch is deleted). Before, the branch read the database's rewritten
values under its own older schema, with no error, and a column the branch then added or recomputed froze them into the branch's own
copy.

**A failed create leaves nothing**. The branch is listed only once its files are whole: a create that fails,
or a server that crashes inside one, leaves no branch of that name, and a create of the name succeeds afterwards. A leftover
directory of the same name is removed by the next create rather than reused. Before, a crash inside a create left a listed branch
that opened with no tables and could be neither deleted nor created again.

| Status | Code | When |
|--------|------|------|
| `409` | `BRANCH_EXISTS` | The name is taken (without regard to case), being deleted, or being created by another request |
| `409` | `BRANCH_BUSY` | The create could not take its cut now: a backup is capturing the branch set; or a flush still running in the database (an edge flush included), an edge buffer that could not be sealed (the message names the table, and the `remedy` says that a flush which keeps failing is settled only by a restart of the database), an open write, the cut past the few seconds the commit fence may stay closed, or segment retirements that kept moving. The message names which, and the `remedy` names a backup only when one held it. Nothing was changed; no `Retry-After` — retry the create |
| `500` | `BRANCH_SET_DAMAGED` | The database's branch list or branch segment references file is damaged; the message names it. No retry helps: restore the file from a backup or repair it. Every branch route answers the same |

#### List, read and drop a branch

| Method | Path | Answer |
|---|---|---|
| `GET` | `/api/databases/{db}/branches` | `200` every branch but `main`: `[ { "name", "from", "createdAt", "diff" } ]` |
| `GET` | `/api/databases/{db}/branches/{name}` | `200` the branch, with `diff` its schema's difference from its parent; `404` when there is none |
| `DELETE` | `/api/databases/{db}/branches/{name}` | `204`; the branch's data is deleted. `404` when there is none |

A name that breaks the branch-name rule is `400` on each.

#### `POST /api/databases/{db}/branches/{name}/diff`

The body is empty (`{}`); the answer is structural.

#### `POST /api/databases/{db}/branches/{name}/query`

Query a branch with a [query spec](#post-apidatabasesdbquery). The body is a `QuerySpec` (`database` is required and must equal the path's; any other member is `400 REQUEST_MEMBER_UNKNOWN`; names are exact), held to the **`Branch`** restriction: **one source** (no `joins`) and only `where`, `select`, `orderBy` and the page (`offset`, `limit`, `after`) and `params` — a `group`, `having`, `distinct` or `joins` is `400 QUERY_STAGE_INVALID` naming the stage ([Restrictions per surface](#restrictions-per-surface)). A branch answers a page like any other read: `limit` defaults to 1 000, so a read of a whole branch pages with `orderBy` and `after` (a branch of a table with a `Strict` primary key pages with `after`; any other pages with `offset`). A cursor is the branch's own: it is not `POST …/query`'s, nor another branch's.

<!-- golden: branch-query -->
```json
{
  "database": "shop",
  "from": { "table": "regions" },
  "orderBy": [ { "expr": { "type": "colRef", "col": "id" } } ],
  "limit": 2
}
```

`200` is the [answer of `POST …/query`](#the-answer): `columns`, `types`, `data`, `rowCount`, `nextCursor`, `stats`, `token`. The body has no `clrType`.

<!-- golden: branch-query -->
```json
{
  "columns": ["id", "name"],
  "types": ["Int64", "String"],
  "data": [[1, 2], ["North", "South"]],
  "rowCount": 2,
  "nextCursor": "<cursor>"
}
```

The caller is authorized for `read` on that table of the **parent** (a branch is not a resource of its own), then the rows are filtered as a `/query` of the same table: the row condition, and the embargo cutoff on a base table. A table that requires a partition-key filter is `400 PARTITION_FILTER_REQUIRED` unless the spec's own `where` (or the source's `filter`) has `eq` / `in` on every partition-key column, or the source sets `crossPartitionAccess` (`from.crossPartitionAccess`), as on `/query`: the row condition scopes the rows and does not count. A branch table whose partition key, or whether a key filter is required, differs from the live table's is `403 AUTH_POLICY_DENIED` with remedy `none`, and nothing is scanned: a guard turned on after the branch was cut is refused rather than full-scanned. A materialized result the live database has dropped or replaced is refused the same way. An unknown branch is `404 NOT_FOUND`, an unknown table `404 TABLE_NOT_FOUND` at `/from/table`. A caller who may not read the table is refused before the branch is opened.

A branch's first query or insert moves the buffered rows its create copied into the branch's segments. If that copy cannot be read
(a damaged file), both routes answer `500 EXACT_RESTORE_REFUSED` and keep the files; the remedy is to delete the branch and create it
again (it was `500 INTERNAL_ERROR`).

#### `POST /api/databases/{db}/branches/{name}/insert`

Insert rows into a table on a branch; they are written to the branch's own segments only. The body is the table and the rows as
[column arrays](#column-arrays-the-write-body) (**Lead S12, 0.6.0; breaking**: it was `{"table", "rows": [{…}]}`, now refused
`400 ROW_OBJECTS_UNSUPPORTED`). The rows are inserted as `POST …/tables/{name}/rows` inserts them, including the row conditions and the identity stamp, and a refusal uses that route's status and code (**BL-1278, BL-1170, 0.9.0**).

```json
{ "table": "orders", "columns": ["id", "status"], "data": [[1, 2], ["pending", "shipped"]] }
```

**Response:** `200` `{ "table": "orders", "rowsInserted": 2 }`. A body without `table` or without a row is `400 INVALID_REQUEST`.
A key the branch already holds — one it inherited from the database included — is `409 DUPLICATE_PRIMARY_KEY`, as on
`POST …/tables/{name}/rows`, nothing written (it was `500 INTERNAL_ERROR`).

---

### Explain a formula cell

(**ADR 0072, 0.14.0**) `POST /api/databases/{db}/tables/{table}/explain` says why a [formula](../guides/formulas.md) cell has the
value it has. It evaluates the cell **again now** and answers its formula, every reference with its resolved key and current value, the
value or the reason it has none, the value the row stores, and the formula cells that read it. It writes nothing, but it reads this
node's own tables, so a node that serves a replica's rows — a replica, or a promoted node until BL-1441 is fixed — refuses it with
`503 FORMULA_NOT_MAINTAINED` (**BL-1511, 0.15.0**); explain on the primary. A primary, a standalone node and a branch answer it.
It needs read access to the table.

```json
{ "key": { "dept": "Online", "line": "Margin", "year": 2028 }, "column": "amount" }
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `key` | object | Yes | The row's **full** primary key, column → value (typed as a `/query` filter value is). |
| `column` | string | Yes | The driven column, or the `Expression` column that drives it. |

**Response:** `200`

```json
{
  "table": "pnl",
  "key": { "dept": "Online", "line": "Margin", "year": 2028 },
  "column": "amount",
  "expressionColumn": "formula",
  "kind": "formula",
  "formula": { "type": "call", "fn": "round", "args": [ … ] },
  "references": [
    { "table": "pnl", "key": { "dept": "Online", "line": "Revenue", "year": 2028 }, "column": "amount",
      "readable": true, "value": "0.00", "isFormulaCell": false, "error": null },
    { "table": "pnl", "key": { "dept": "Online", "line": "EBIT", "year": 2028 }, "column": "amount",
      "readable": true, "value": "-830.00", "isFormulaCell": true, "error": null }
  ],
  "value": null,
  "reason": "division by zero.",
  "storedValue": null,
  "readBy": [
    { "table": "pnl", "key": { "dept": "Online", "line": "MarginGap", "year": 2028 }, "column": "amount" },
    { "table": "pnl", "key": { "dept": "Online", "line": "Tax", "year": 2028 }, "column": "amount" }
  ]
}
```

| Field | Description |
|-------|-------------|
| `table`, `key`, `column`, `expressionColumn` | The cell: its row's key, its driven column and the Expression column that drives it. |
| `kind` | `formula` (the row carries a formula), `input` (its formula is null: `value` is the stored input, `references` is empty) or `noRow`. |
| `formula` | The row's formula as a JSON object; `null` for an input or no row. |
| `references` | Each cell the formula reads: `table`, the **resolved** `key` (the shorthands filled in from the row), `column`; `readable`; and, when readable, its current `value`, `isFormulaCell` and `error` (why it could not be read, else `null`). |
| `value` | The value the formula computes now, as the driven column holds it, in a `/query` answer's form; `null` when it has none. |
| `reason` | Why there is no value — a division by zero, an overflow, a value the column cannot hold, a value a check refused (the one the last write met), a broken reference — or `null`. When any reference is not `readable` and there is a reason, it is `"withheld: the formula reads a row you may not read."` instead: the reason can print a value it read. |
| `storedValue` | The value the row stores now, in the same form. |
| `readBy` | The formula cells that read this one. |

**Values are written by their column's type, as a `/query` answer writes them** ([Values in a JSON answer](#data-types)): `value`, `storedValue` and each reference's `value` — a `Decimal(18,2)` is its string at its scale (`"-830.00"`, it was a JSON number), a `Timestamp` ISO text, a `Date` `yyyy-MM-dd`, a NaN `"NaN"` (it answered `500 INTERNAL_ERROR`). The request's `key` takes a value as a `/query` filter does.

**What the caller sees** is what it may read, by the same rule as a `/query` of each table: a row it may not read answers exactly as a key
with no row (`kind: "noRow"`); a reference to a row it may not read keeps its `table`, `key` and `column` with `readable: false`, and its
`value`, `isFormulaCell` and `error` are `null`, and a `reason` is withheld (above); readers it may not read are left out. The cell's own value is shown to whoever may read its row.
`explain` takes no consistency token (`at_least` is not read) and stamps none: `value` is computed now, and `storedValue` may not yet show a
write the caller just made.

**Refusals.** `400 INVALID_REQUEST` when `key` or `column` is missing, the key is not the table's full primary key or holds a value its
column cannot, or `column` is neither an Expression column nor a column one drives; `404 TABLE_NOT_FOUND` / `DATABASE_NOT_FOUND`;
`503 FORMULA_NOT_MAINTAINED` — on a node that serves a replica's rows (**BL-1511, 0.15.0**). Not retried by the SDKs; no
`Retry-After`.

The SDKs: `ExplainAsync` (C#) and `table.explain(key, column)` (TypeScript).

---

### Evaluate a what-if (formula cells)

`POST /api/databases/{db}/formulas/evaluate` answers "what would change if these cells held these
values?" for the [formula](../guides/formulas.md#what-if-evaluate-without-writing) cells of a database. The request carries one or more
**sets** of **overrides**; each set is a whole draft, evaluated together against the stored values, and the answer says which formula
cells would change and how. **It writes nothing**: no row, no WAL record, no change event, no consistency token or formula watermark
moves, and no formula cell is woken. The route is the database's, not a table's, because an override may name any table.

The caller needs to be authenticated; what it may see is decided by the tables' own security ([below](#evaluate-what-the-caller-sees)).

```json
{
  "sets": [
    { "name": "low",   "overrides": [ { "table": "pnl", "key": { "Field": "Revenue", "Period": 2026 }, "column": "value", "value": 900.00, "basedOn": 1000.00 } ] },
    { "name": "typed", "overrides": [ { "table": "pnl", "key": { "Field": "Profit",  "Period": 2026 }, "column": "value", "value": 500.00 } ] }
  ],
  "explain": false
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `sets` | array | Yes | One or more sets (at most 16). The sets are independent of each other: each is evaluated against the stored values, never against another set. The answer has one entry per set, in this order. |
| `sets[].name` | string | No | Your name for the set, echoed in the answer. |
| `sets[].overrides` | array | Yes — except for a set that names a stored scenario | The set's overrides (at most 1 000), applied **together**. A draft is the whole of what the user changed so far, not the latest edit; nothing is remembered between calls. For a set that names a [stored scenario](#scenarios-set-evaluate-discard-and-keep), only the edit not yet saved: it wins over the scenario's override of the same cell. |
| `sets[].scenarioTable`, `sets[].scenario` | string | Both or neither | The set is a [stored scenario](#scenarios-set-evaluate-discard-and-keep): the overrides **the caller may read** of `scenario` in the scenario table `scenarioTable`, then `overrides`. One without the other is `400 FORMULA_OVERRIDE_INVALID`; so is a table that does not exist, that the caller may not read as a row of, or that is not a scenario table. |
| `…overrides[].table` | string | Yes | The table of the row. |
| `…overrides[].key` | object | Yes | The row's **full** primary key, column → value (typed as a `/query` filter value is). |
| `…overrides[].column` | string | Yes | The column that holds the value instead. |
| `…overrides[].value` | any | Yes | The value the cell holds in this evaluation, exactly as the column holds it — never rounded. **`null` is a value** of a nullable column (of a column that is not nullable it is `400 FORMULA_OVERRIDE_INVALID`, as a write refuses it); a member that is left out is `400 INVALID_REQUEST`. |
| `…overrides[].basedOn` | any | No | The stored value your draft started from. The answer says `stale` when the stored value is no longer this. Left out says nothing; **`null` says the stored value was null**. |
| `explain` | bool | No | Default `false`. `true` gives each changed cell its [explanation](#explain-a-formula-cell) as this evaluation computed it. |

**What an override may target.** Any column a formula may read: an input row's driven column, **a formula row's driven column** ("typing
over" a computed figure — the cell is then not evaluated, and the cells that read it compute from your value), or any other column that
is not an `Expression` column. A call is refused whole, `400 FORMULA_OVERRIDE_INVALID` naming the set and the override, for: an
`Expression` column (a changed formula is a different kind of question, and not answered); a table or column that does not exist, or that
no formula may read (an edge table, an engine-owned table, a materialized query's result over a formula table, a result's maintenance
column); a row that does not exist (a new row is not answered either) **or that the caller may not read**; a key that is not the table's full primary key;
a value the column cannot hold unchanged (too many decimals, out of range, a string with an unpaired surrogate) or `null` for a column that is not
nullable (a write refuses it, so a set and a Keep would too); the same cell twice in one set. A `Decimal` override, `basedOn` or key part is a JSON number, read from its text exactly at any width, or a string of the same grammar (`"1500.00"`), as an answer writes it — so a value or a key read from an answer is sent back as it is (a JSON string was refused).

**Response:** `200`

```json
{
  "sets": [
    {
      "name": "low",
      "position": "02eab762a03fd979a0000000000000000100000000000008af41d4571d125343c1",
      "changed": [
        { "table": "pnl", "key": { "Field": "Profit", "Period": 2026 }, "column": "value",
          "stored": "400.00", "value": "300.00", "reason": null, "withheld": false, "explain": null },
        { "table": "pnl", "key": { "Field": "Tax", "Period": 2026 }, "column": "value",
          "stored": "88.00", "value": "66.00", "reason": null, "withheld": false, "explain": null }
      ],
      "overrides": [
        { "table": "pnl", "key": { "Field": "Revenue", "Period": 2026 }, "column": "value",
          "value": "900.00", "stored": "1000.00", "stale": false, "formulaCell": false }
      ]
    },
    {
      "name": "typed",
      "position": "02eab762a03fd979a0000000000000000100000000000008af41d4571d125343c1",
      "changed": [
        { "table": "pnl", "key": { "Field": "Tax", "Period": 2026 }, "column": "value",
          "stored": "88.00", "value": "110.00", "reason": null, "withheld": false, "explain": null }
      ],
      "overrides": [
        { "table": "pnl", "key": { "Field": "Profit", "Period": 2026 }, "column": "value",
          "value": "500.00", "stored": "400.00", "formulaCell": true }
      ]
    }
  ]
}
```

| Field | Description |
|-------|-------------|
| `name` | The set's name as sent; `null` when none. |
| `position` | A [consistency token](#consistency-tokens-and-freshness) for the position the stored values were read at, **never above what the stored formula values reflect**. Hold it as you would a read's token. |
| `changed[]` | Every formula cell the caller may see whose value, **or reason for having none**, would differ from what is stored: `table`, `key`, `column` (the driven column), `stored`, `value` (`null` when the cell would have none) and `reason`. "Differs" is the formula maintainer's own comparison. Empty when nothing changes. The order is the order the cells were computed; do not rely on it beyond that. A formula cell you typed over is **not** listed here: it is in `overrides[]`. |
| `changed[].reason` | Why `value` is null, in [`explain`](#explain-a-formula-cell)'s words (`"division by zero."`, a value the column cannot hold, a value a check of the table refused), or `null`. A cell that is null only because an operand is null has no reason, as in `explain`. |
| `changed[].withheld` | `true` when the cell's computation reads a row the caller may not read ([below](#evaluate-what-the-caller-sees)): `stored`, `value`, `reason` and `explain` are then `null`. |
| `changed[].explain` | With `"explain": true` and not withheld: `references` (each cell the formula read, with the value **in this evaluation** — an override, a value computed here, or the stored one — and `isFormulaCell`) and `readBy` (the formula cells that read this one, those the caller may read). `null` otherwise. |
| `overrides[]` | One entry per override, in the set's order: the cell, the `value` it held, the `stored` value it replaced, and `formulaCell` (`true` when it typed over a formula cell). |
| `overrides[].fromScenario` | `true` for an override read from the set's stored scenario; absent for one the request carried. A scenario set's stored overrides answer first, in the scenario's order, then the request's. |
| `invalid[]` | A scenario set's stored overrides that name **no cell today** — their table or column was dropped, their row deleted or **a row the caller may not read** (one text for both) — each `table`, `key` (the scenario row's key **text**, as stored: the table may be gone), `column` and `reason`. They were not evaluated; the rest were. Absent when there are none. |
| `overrides[].stale` | Present only when the override gave `basedOn`: `true` when the stored value differs from it — the saved value moved under the draft — and `false` when it is equal. Absent otherwise. A `basedOn` the column cannot hold is `stale: true`, not an error. |

Every value is written by its cell's declared type, as [`explain`](#explain-a-formula-cell) writes it (a decimal was a JSON
number): a `Decimal` is a **string at the column's scale** (`"400.00"`, every digit of a `Decimal(38,4)`), a `Date` its ISO text
(`"2026-12-31"`), a `Timestamp` and a `Guid` their text, a number a number. The scenario routes' answers (set, Keep) write theirs the same way. An override of a `Date` or a `Timestamp` column is its text, as a write takes it.

**The same computation as a write.** An evaluation runs the formula maintainer's own steps — the cells that read an overridden cell, in
dependency order, each computed by the evaluator `explain` uses — up to the point where the maintainer would write. For a set of overrides
of input cells it answers what the maintainer publishes after the same values are written as ordinary writes. A table's **check** on a driven column is judged as the write would judge it: a value the check refuses is `null`
with the refusal as the `reason`; a check that refuses null too leaves the stored value, and the cell is not listed. **Not predicted:** a
unique key or foreign key on a driven column (they depend on other rows' writes: the answer is the computed value, which a real write could
see refused); a **derived** or **server-time** column that a real write would recompute (read as stored: BL-2065); and a formula over the
result of a [materialized query](../guides/materialized.md) (an override of a row the query reads does not reach it: BL-2067).

**Bounds.** At most **16 sets** a call, **1 000 overrides** a set, and **100 000 formula cells** evaluated a call (the sum of the sets'
closures — the database's cell cap), each refused before anything is evaluated; and a **10 s deadline**, past which the call is stopped and
refused — nothing partial is answered. All are `400 FORMULA_EVALUATE_TOO_LARGE`, naming the bound; there is no configuration key. The
message never counts cells the caller may not see.

**Freshness.** Cells outside the closure are read **as stored**, and a stored formula value can be behind the maintainer. Without a token the
call reads what is stored, as a read does. To evaluate against your own write, send the write's token as an ordinary
[`at_least`](#consistency-tokens-and-freshness): the call waits up to `waitMs` for the formula maintainer to have recomputed **every**
formula table of the database up to the token (the closure is known only after the wait), and answers `409 TOKEN_UNSATISFIED` when it has
not. The response carries `X-Aouda-Token` as a read's does. The SDKs present their last write's token themselves.

**Where it runs.** An evaluation reads this node's own tables, so a node that does not maintain formulas — a replica, a server whose
replication role is not resolved yet, a promoted node until BL-1441 is fixed — refuses it `503 FORMULA_NOT_MAINTAINED`, **before the body
and before any token is judged** (a token on a replica gets this, not `421 FORMULA_TOKEN_REQUIRES_PRIMARY`). Send it to the primary. A
branch computes no formulas (BL-1436): `POST /api/databases/{db}/branches/{name}/formulas/evaluate` exists and, after the access every
branch read asks (`read` on every table, else `403`), answers `404 NOT_FOUND` for a branch that does not exist and `503
FORMULA_NOT_MAINTAINED` for one that does. It never blocks a commit or the formula maintainer.

<a id="evaluate-what-the-caller-sees"></a>
**What the caller sees.** Security is the tables': an evaluation needs `read`, and tells the caller nothing it could not compute by
reading. An override is a **probe** — with a formula `if(x > hidden, 1, 0)`, varying the override of `x` and watching the result
finds `hidden` by bisection, which the stored values alone never show — so:

- **An override on a row the caller may not read is refused exactly as a row that does not exist is**: the same `400 FORMULA_OVERRIDE_INVALID`
  with the same wording, the key apart. An override naming a **table** the caller may not read is the table's policy's `403`
  (`AUTH_POLICY_DENIED`), the same whatever the table holds or whether it exists.
- **A changed cell on a row the caller may not read is left out** of `changed[]`.
- **A cell whose computation reads, directly or through another evaluated cell, a row the caller may not read is `withheld: true`**, with no
  `stored`, `value`, `reason` or `explain` — **whether or not its value would change**. Listing only the changed ones would give the probe its
  answer through the entry's presence. On a table with a check, a cell is withheld too when a cell of its own row computed before it is
  (the check judges the row with that cell's value in it).
- A caller who may read everything sees every value.

What stays visible is the model's **structure**: the size of a closure, hidden cells included, shows through the cells bound and a call's time.
A caller whose statements carry a row condition costs the call one read of each table's keys, not a read per row.

The same evaluation as a caller with a row condition (Retail and Group rows readable, Online's not), the override of Retail's revenue; the
cell that reads Online's revenue is withheld and Online's own cell is left out:

```json
{
  "sets": [ { "name": "draft",
    "position": "0264879f7d6b960a0100000000000000010000000000000b5f2e135621858a4571",
    "changed": [
      { "table": "fin", "key": { "dept": "Group", "line": "Total" }, "column": "amount",
        "stored": null, "value": null, "reason": null, "withheld": true, "explain": null },
      { "table": "fin", "key": { "dept": "Retail", "line": "Double" }, "column": "amount",
        "stored": "2000.00", "value": "3000.00", "reason": null, "withheld": false, "explain": null }
    ],
    "overrides": [ { "table": "fin", "key": { "dept": "Retail", "line": "Revenue" }, "column": "amount",
      "value": "1500.00", "stored": "1000.00", "stale": false, "formulaCell": false } ] } ]
}
```

**Refusals,** in the order they are made: `404 DATABASE_NOT_FOUND`; `503 FORMULA_NOT_MAINTAINED` (above); `400 INVALID_REQUEST` (no `sets`, a
set with no `overrides` list, a null override, an override without `value`; an empty `overrides` list is answered, with nothing changed);
`403 AUTH_POLICY_DENIED` for the first table an override or a set's `scenarioTable` names that the caller may not read; `409 TOKEN_UNSATISFIED` (or the gate's other
token codes); `400 FORMULA_EVALUATE_TOO_LARGE` for more than 16 sets or more than 1 000 overrides in a set — counted before any override is
looked at, so a call past these bounds gets this even when an override is also invalid; `400 FORMULA_OVERRIDE_INVALID`; then
`400 FORMULA_EVALUATE_TOO_LARGE` for the 100 000 cells bound (counted once every override's row is known to exist and be readable) and the
deadline. Nothing is evaluated in any of them. The SDKs: `EvaluateAsync` (C#) and `client.evaluate(…)` (TypeScript).

---

### Scenarios: set, evaluate, discard and keep

A **stored scenario** is a draft the database keeps: the rows of a **scenario table** that carry one scenario's name.
A scenario table is an ordinary table you create with `"scenarios": true` ([below](#the-scenario-table)); the routes here write and read its rows
**as the caller**, and an [evaluation](#evaluate-a-what-if-formula-cells) can name a scenario instead of listing its overrides. The
[guide](../guides/formulas.md#scenarios-a-draft-the-database-keeps) walks through all of it with one model; every JSON answer below is output
of a real server.

| Method | Path | Needs | Does |
|--------|------|-------|------|
| `PUT` | `/api/databases/{db}/scenarios/{scenarioTable}/{scenario}/overrides` | `write` on the scenario table | Sets overrides, recording each one's `basedOn`. |
| `POST` | `/api/databases/{db}/formulas/evaluate` | `read` | A set may name the scenario ([above](#evaluate-a-what-if-formula-cells)). |
| `DELETE` | `/api/databases/{db}/scenarios/{scenarioTable}/{scenario}` | `delete` on the scenario table | Discards the scenario. |
| `POST` | `/api/databases/{db}/scenarios/{scenarioTable}/{scenario}/keep` | `delete` on the scenario table, and the caller's own writes | Keeps the scenario. **Not atomic.** |

Listing the scenarios of a table, and the overrides of one, is an ordinary [query](#post-apidatabasesdbquery) of the scenario table (`distinct scenario`, or
`where scenario = "plan"`); nothing else is offered. The three routes take the database's write concern as an ordinary write of the scenario
table does, answer `token` (and `writeConcernStatus` when the concern reports one), and are refused `503 FORMULA_NOT_MAINTAINED` — set and
Keep — on a node that does not maintain formulas (a replica, a branch): a stored formula value there is no `basedOn` to rely on.

#### The scenario table

Create it with [`POST /api/databases/{db}/tables`](#post-apidatabasesdbtables) and `"scenarios": true`; the response, `GET …/tables/{name}` and
`…/schema` show `"scenarios": true` (a [live](#live-scenario-tables) table's shows its object). The attribute is **fixed at create** (rows written before it would never have been validated): a change
that would add it, remove it or break the shape is `400 SCENARIO_TABLE_INVALID`. The shape is exact; other columns (an owner, a note, a
time) may be added:

| Column | Type | |
|---|---|---|
| `scenario` | `String` | primary key 1 — the scenario's name |
| `key` | `String` | primary key 2 — the overridden row's key as the formula index writes it (`s:Revenue` U+001F `i:2026`: each part typed, joined by U+001F, in key order) |
| `table` | `String` | primary key 3 — the overridden cell's table, spelled exactly as the table is |
| `column` | `String` | primary key 4 — the overridden cell's column, spelled exactly |
| `value` | `String` | not null — the override as its column holds it, in its JSON text (`1500.00` is `1500`; a string is its quoted JSON text; a null override is the text `null`) |
| `basedOn` | `String` | nullable — the stored value when the override was set, in the same text; SQL null exactly when `basedOnKnown` is `false` (a recorded stored null is the text `null`) |
| `basedOnKnown` | `Bool` | not null — whether `basedOn` was recorded |

The names are ordinal, the primary key is `Strict` and exactly those four columns in that order, no fixed column is computed or
auto-increment, and the table holds no `Expression` column, is not an edge table and is not engine-owned. Any number of scenario tables may
exist (one per project, private drafts in one and shared cases in another); **no formula may read one**, so a scenario write wakes no formula
cell and counts against no cap. A scenario table may be [partitioned](../guides/partitioning.md) (by `key`, say): a scenario is read by its name
across partitions — by set, evaluate, Keep, discard and a live table's values — so the routes need no partition filter, and the caller's row
policy decides which rows are its scenario as it does on any table.

**Rows are validated at commit, on every write path** — a raw `POST …/rows`, an upsert, a load, a named mutation, a WebSocket write — with the
routes' own rules: the table and column exist and may be overridden (an `Expression` column may not), the key is the table's full primary key
in its canonical text, the value is canonical text for the column's type (the text `null` only for a nullable column). A row that is not is `400 FORMULA_OVERRIDE_INVALID`. A raw write is
allowed and records what it writes: **an override written without a `basedOn` (`basedOnKnown: false`) is not tracked for staleness**. A target
dropped or changed *later* fails nothing: the override is reported `invalid` ([evaluate](#evaluate-a-what-if-formula-cells), [Keep](#keep-a-scenario)).

**Security is the table's.** A private draft is a row condition on an owner column, a shared "low" or "high" case a grant: the statements are
the [ordinary ones](#access-principals-credentials-and-policy-bl-1464-0160). A scenario is **the rows of it the caller may read**; a row the caller may not read is never reported
(not even as `invalid`: that would tell it exists). Table names are matched ordinally, as everywhere in a security decision. **Two callers'
private drafts that share a scenario name share each cell's row** (the key is `scenario, key, table, column`): the second caller's set of a cell
the first holds is refused `403 AUTH_ROW_DENIED`, which tells it the cell is held by a draft of that name — the ordinary upsert's property. Name
private drafts apart (one per user, or a user's prefix).

#### Live scenario tables

A scenario table created with `"scenarios": { "live": true, "values": "<values table>" }` is **live**: the formula maintainer keeps every
scenario in it **computed**, in the values table. The [guide](../guides/formulas.md#live-scenarios-the-values-table) walks through it with real output; this
is the contract.

**The declaration.** `scenarios` is `true` (a stored scenario table), or the object `{ "live": true, "values": "<table>" }` — nothing else: `live` is `true`
(`false` with no `values` reads as a stored table), `values` is a table's exact name, and no other member. The create-table response, `GET …/tables/{name}` and
`…/schema` answer the object for a live table and `true` for a stored one. Fixed at create. The **values table must exist** when the live table is created; it
belongs to that one live table and cannot be dropped while it exists.

**The values table's shape is exact**, nothing else in it (only the maintainer writes it), `Strict`, no table check, not itself a scenario table:

| Column | Type | |
|---|---|---|
| `scenario` | `String` | primary key 1 |
| `key` | `String` | primary key 2 — the cell's key text, as in the scenario table's `key` |
| `table` | `String` | primary key 3 |
| `column` | `String` | primary key 4 |
| `value` | `String`, nullable | the cell's value in the scenario, in its JSON text; SQL null when the value is null there |
| `reason` | `String`, nullable | why it is null there (as [`explain`](#explain-a-formula-cell) says it); SQL null otherwise |

A rule broken is `400 SCENARIO_TABLE_INVALID`, naming it (a missing values table, a column outside the shape, a mistyped or mis-keyed one). The key columns are the scenario
table's, in its order, so a row of each names a cell alike. No formula may read a values table (`400 FORMULA_REFERENCE_INVALID`).

**What it holds.** For each live scenario, **only the cells whose value under the scenario's overrides differs from the stored value** — the `changed` cells of an
[evaluation](#evaluate-a-scenario) of the same scenario, by the same computation, as the database (an evaluation answers a caller their own rows of the scenario, and
`withheld` for a cell that reads a row they may not read; the values table does neither). A cell back at its stored value has no row. A cell whose value is null in the
scenario has `value` null and its `reason`. A stored override that names no cell today is left out, as in an evaluation.

**When it is computed.** After the write that changed it, by the maintainer — never on the commit path: a commit does not wait for it. A scenario is recomputed when its override
rows change (set, Keep, discard, a raw write or a load), when a commit changes a cell its closure reads, when a formula is added, edited or removed, and at every start; a
bulk load, restore or truncate of the live table recomputes every scenario its rows bring. It is **eventual**, as a formula's value is: a read that carries the write's `token`
(`X-Aouda-Token`) waits for it (`409 TOKEN_UNSATISFIED` when `waitMs` runs out); a replica serves the replicated rows and refuses the token `421 FORMULA_TOKEN_REQUIRES_PRIMARY`;
a read without a token may be a step behind. The values table's token cover is its own live table's, not another's. A change event of a values table carries the position its values reflect.

**Who writes it.** Only the maintainer. Every other write — insert, upsert, update, merge, delete, truncate, delete-before, bulk load — is `409 FORMULA_VALUE_WRITE_REFUSED`, nothing written.
Reading and subscribing are the ordinary [query](#post-apidatabasesdbquery) and [`subscribe`](#subscribe) calls under the values table's policy: **whoever may read it sees
every scenario's computed figures**, whether or not they may read the rows the figures came from.

**The override writer's rule.** A write of a live table's rows (every path the scenario table's row check covers: the route, a raw write, an upsert, a merge, a load — not a restore load, the
server operator's) is refused **`403 FORMULA_REFERENCE_NOT_READABLE`** when the writer may not read a row the override's closure reads — its own row, each closure cell's row and each row a closure cell
references. The message names the override, **never the hidden row**. A write by the server with no caller is refused. It is held at the write: a grant or formula changed later does not re-check a stored override.

**The cap.** A database keeps at most **16 live scenarios** (counted per live scenario table: a name in two live tables is two; a limit, not a setting). A write that would open another is
`409 SCENARIO_LIVE_LIMIT`, nothing written; a scenario that already exists is never a new one, and a discard makes room once the maintainer has computed it (a read of the values table with the discard's token waits for that). The cost is linear in the live scenarios a commit reaches (about 35 ms a
scenario per commit at a 1 000-cell closure, 100–155 ms at 5 000 — a measurement on 8 vCPUs, not a promise); the commit itself never waits.

**Dump and load.** `aouda dump` does not write a values table's rows (`DUMP_SCENARIO_VALUES_NOT_DUMPED`); `aouda load` creates it empty and the maintainer computes it after the load.

#### Set overrides

`PUT /api/databases/{db}/scenarios/{scenarioTable}/{scenario}/overrides`

```json
{ "overrides": [
  { "table": "pnl",   "key": { "Field": "Revenue", "Period": 2026 }, "column": "value", "value": 1500.00 },
  { "table": "pnl",   "key": { "Field": "Profit",  "Period": 2026 }, "column": "value", "value": 700.00 },
  { "table": "capex", "key": { "Item": "Pump" },                      "column": "value", "value": 130000.00 } ] }
```

Each override is `{ table, key, column, value }` with the [evaluate rules](#evaluate-a-what-if-formula-cells) for what it may target and what
value it may hold. **There is no `basedOn` in the request**: the route reads each cell's stored value **as the caller** and stores it as the
override's `basedOn` with `basedOnKnown: true`; one given is `400 INVALID_REQUEST`. **Setting a cell again re-bases it**, and replaces its row
whole (a note column goes back to its default; an owner column is stamped again). `value` is required; `null` is a value.

**Response:** `200`

```json
{ "overrides": [
    { "table": "pnl",   "key": { "Field": "Revenue", "Period": 2026 }, "column": "value", "value": "1500.00", "basedOn": "1000.00", "formulaCell": false },
    { "table": "pnl",   "key": { "Field": "Profit",  "Period": 2026 }, "column": "value", "value": "700.00",  "basedOn": "400.00",  "formulaCell": true },
    { "table": "capex", "key": { "Item": "Pump" },                      "column": "value", "value": "130000.00", "basedOn": "120000.00", "formulaCell": false } ],
  "token": "02eab762…0e44" }
```

One entry per override, in the request's order: `value` as the column holds it, `basedOn` the stored value read (**`null` is a stored null**), and
`formulaCell` — `true` when it types over a formula cell. **One call is one write:** when any override is refused, nothing is written. The
request holds at most **1 000 overrides**, and a scenario whose overrides (the caller's rows of it — every row counts, one that names no cell
today too) pass that bound is refused wherever it is used, evaluate as Keep. Refusals: `400 INVALID_REQUEST` (no `overrides`, a null override, no `value`, a `basedOn`); `403` — the policy's, for a table an override
names that the caller may not read or for a scenario table the caller may not write — `AUTH_POLICY_DENIED`, answered alike whatever the table
holds; `404 TABLE_NOT_FOUND` for a scenario table that does not exist; `400 SCENARIO_TABLE_INVALID` for a table that is not a scenario table
(`"Table 'pnl' is not a scenario table (ADR 0079 D-9)."`); `400 FORMULA_OVERRIDE_INVALID` naming the override (a row that is missing **or that the
caller may not read** — alike —, an `Expression` column, a partial key, a value the column cannot hold, a cell twice) with `"remedy": "Nothing
was written. Fix or drop the override and set the overrides again."`; `400 FORMULA_EVALUATE_TOO_LARGE`; `403 AUTH_ROW_DENIED` for a cell another
caller's draft of the same name holds; `503 FORMULA_NOT_MAINTAINED`.

#### Evaluate a scenario

A set of [`POST …/formulas/evaluate`](#evaluate-a-what-if-formula-cells) names the scenario:

```json
{ "sets": [
  { "name": "low",  "scenarioTable": "drafts", "scenario": "low" },
  { "name": "plan", "scenarioTable": "drafts", "scenario": "plan",
    "overrides": [ { "table": "pnl", "key": { "Field": "Cost", "Period": 2026 }, "column": "value", "value": 640.00 } ] } ] }
```

The answer is a step-1 answer: `changed[]`, `overrides[]` — the scenario's overrides first, each with **`fromScenario: true`**, then the
request's — and the staleness of each stored override **from the `basedOn` recorded when it was set**, including a recorded stored null
(`stale: true` when the stored value is now another). A stored override that names no cell today is not an error:

```json
{ "name": "low", "position": "02eab762…", "changed": [ … ],
  "overrides": [ { "table": "pnl", "key": { "Field": "Revenue", "Period": 2026 }, "column": "value",
                   "value": "900.00", "stored": "1000.00", "stale": false, "formulaCell": false, "fromScenario": true } ],
  "invalid": [ { "table": "capex", "key": "s:Crane", "column": "value",
                 "reason": "no row of 'capex' has the key (Crane): an override names a cell that exists (a new row is a structural what-if)." } ] }
```

A request override, in contrast, still refuses the call. Everything else — the answer's `withheld` and left-out cells, the bounds (the merged
overrides count against the 1 000), the token, the replica and branch refusals — is [the evaluation's](#evaluate-a-what-if-formula-cells). **It
writes nothing**, the scenario's rows included.

#### Discard a scenario

`DELETE /api/databases/{db}/scenarios/{scenarioTable}/{scenario}` — no body. Deletes the scenario's rows **the caller's `delete` statements
admit** and no other scenario's, and answers `{ "rowsDeleted": 2, "token": "…" }`. Discarding a scenario that has no rows (or none the caller may
delete) is `200` with `rowsDeleted: 0`. A table that is **not a scenario table** is `400 SCENARIO_TABLE_INVALID` whatever the caller's `delete`
statements admit — it is refused before they are asked.

#### Keep a scenario

`POST /api/databases/{db}/scenarios/{scenarioTable}/{scenario}/keep` — no body (an empty object is read as none). Applies the caller's overrides
of the scenario as **ordinary writes, as the caller**, one conditional write per override:

- **an input cell:** `set <column> = value where <key> and <column> = basedOn` (`is null` for a recorded stored null);
- **a formula row's driven column** (typing over a formula): the same write that also **sets the row's `Expression` column to null in the same
  row write**, conditional on the formula text Keep read — the row becomes an input, as typing over a formula does in a spreadsheet, and the
  answer says so (`formulaRemoved: true`);
- **an override with no recorded `basedOn`:** written unconditionally, and the answer says so (`unconditional: true`).

> **Keep is not atomic.** There is no transaction. Each override is its own write and its own commit, answered on its own; a reader may see
> figures computed from a partly kept scenario (the formula maintainer often folds writes that land together into one pass, but that is not a
> guarantee); and a Keep that fails midway leaves the overrides it kept kept. **Keep again continues**: an override whose cell already holds its
> value is `kept` with no write, and overrides are literal values, so nothing is ever written twice. Read the answer: a `200` does not say that
> everything was kept.

**Response:** `200`

```json
{ "overrides": [
    { "table": "capex", "key": { "Item": "Pump" }, "column": "value", "value": "130000.00", "outcome": "stale",
      "basedOn": "120000.00", "stored": "125000.00", "written": false,
      "reason": "the stored value of 'capex.value' moved since the override was set; nothing was written and the override stays in the scenario. Set it again to re-base it, or delete it." },
    { "table": "pnl", "key": { "Field": "Profit", "Period": 2026 }, "column": "value", "value": "700.00", "outcome": "kept",
      "basedOn": "400.00", "stored": "400.00", "written": true, "formulaRemoved": true },
    { "table": "pnl", "key": { "Field": "Revenue", "Period": 2026 }, "column": "value", "value": "1500.00", "outcome": "kept",
      "basedOn": "1000.00", "stored": "1000.00", "written": true } ],
  "invalid": [],
  "token": "02eab762…9e" }
```

Every override of the scenario the caller may read is in **exactly one** of the two lists, in the scenario's order (table, key, column):

| Outcome | Meaning |
|---|---|
| `kept` | The cell holds the value and the override has left the scenario. `written: true` when this Keep wrote it; `written: false` when the cell already held it (another writer, or a Keep that was cut off after its write, continued). On a driven column "already holding it" also needs no formula on the row. |
| `stale` | The condition matched nothing because the stored value moved since the override was set (`basedOn` ≠ `stored`): **nothing is written and the override stays in the scenario**, to be set again (which re-bases it) or discarded. A formula written or removed on the row meanwhile makes it stale too. |
| `refused` | The write was refused — `code` is the write's own error (`AUTH_ROW_DENIED` for a row the caller's `write` statements do not admit, or a scenario row its `delete` statements do not admit — **checked before the write**, so Keep writes nothing it could not then take out of the scenario —, a check, a transform, a formula refusal) and `reason` says why. Nothing is written and the override stays. |
| (`invalid[]`) | The override names no cell today — its table or column was dropped, its row deleted, or it is a row the caller may not read (answered alike, the missing row's text): `table`, `key` (the scenario row's key text), `column`, `reason`. Not written, left in the scenario. |

Fields of an `overrides[]` entry: `table`, `key`, `column`, `value` (the override), `outcome`, `basedOn` (the recorded value the write was
conditional on; `null` for a recorded stored null **or** for none — `unconditional: true` tells them apart), `stored` (the value Keep found when it came to the cell: for `stale`,
the value that moved under the override), `written`, and — only when they say something — `formulaRemoved`, `unconditional`, `code`, `reason`.

**The order.** Keep writes the overrides of formula cells first, each before the cells it reads, and the input cells after, so its own writes do
not move a cell it still has to keep (the maintainer recomputes between Keep's commits): `stale` means *another* writer moved the cell. The
answer keeps the scenario's order. **Authority is the writes' own**: `delete` on the scenario table (the route's), the policy's `read` on it
first (`403` as `/query`), and on each target the caller's `write` statements — the rows the update may match and the check of the new image —
exactly as `PATCH …/rows` takes them; Keep reads a target as the caller, and a row the caller may not read is `invalid`. Keep takes **only the
caller's rows** of the scenario and refuses with `400 FORMULA_EVALUATE_TOO_LARGE` — before any write — a scenario of more than 1 000 of them.

**While Keep runs.** A target dropped, or its `Expression` column dropped, between Keep's read and its write is answered, never an exception:
an override on a dropped table is `invalid`, a write refused on a table whose columns changed meanwhile is `stale` (Keep again decides on the
table as it is). A **scenario table dropped during Keep** stops it: the override whose write landed is `kept`, each one after it is `invalid`
(`scenario table 'drafts' does not exist.`) and nothing more is written. A failure that ends the call **after some writes landed** (a
capacity refusal on a later override, a write conflict) is `500 WRITE_APPLIED_RESPONSE_FAILED` — no list, no `Retry-After`, and a `remedy`
that says *Keep again*: the kept overrides are the ones gone from the scenario, and **Keep again is the remedy**. Neither SDK re-sends it. A failure **before the
first write** — a target's update, or the removal of the row of an override its target already holds — is the ordinary refusal (`503 MEMORY_BUDGET_EXCEEDED` with
`Retry-After`, nothing applied), which the SDKs re-send. The SDKs never re-send a scenario
write after an outcome that proves nothing.

**Response codes.** `400 SCENARIO_TABLE_INVALID` (not a scenario table), `404 TABLE_NOT_FOUND` (no such table), `403` (the policy's, for the
scenario table; or the caller's `delete`), `400 FORMULA_EVALUATE_TOO_LARGE`, `503 FORMULA_NOT_MAINTAINED`, and `500 WRITE_APPLIED_RESPONSE_FAILED` after some writes landed (above). The answer's `token` is the last commit
Keep made (the log's position when it wrote nothing).

The SDKs: `client.Scenario(table, name)` with `SetAsync`, `EvaluateAsync`, `DiscardAsync`, `KeepAsync` (C#) and `client.scenario(table, name)`
with `set`, `evaluate`, `discard`, `keep` (TypeScript).

---

### Materialized query endpoints

Base path: `/api/databases/{db}/materialized-queries`

| Method | Path | Auth (when DB auth enabled) | Description |
|--------|------|------------------------------|-------------|
| GET | `…/materialized-queries` | Read | List all materialized queries (array of status objects). (**MqConverge, next train**) `?atLeast=<token>` (a consistency token — a refresh's, a write's): each status then carries `covered`, whether the query is covered for that token ([Status response](#status-response-get-apidatabasesdbmaterialized-queriesname)). A malformed token is `400 TOKEN_MALFORMED`, another database's `400 TOKEN_FOREIGN_DATABASE`, one of a superseded epoch `409 TOKEN_EPOCH_SUPERSEDED`. It does not wait: poll it. |
| GET | `…/materialized-queries/{name}` | Read | Status for one query; `404` if missing. |
| POST | `…/materialized-queries` | Admin | Create a query. Body below. `204 No Content` on success. (**BL-884, 0.3.0**) A create whose first build is refused for capacity (memory, or a full WAL) still answers `204`: the definition is durable, the query exists **behind** (`current: false`) and is built once there is room. It used to answer `503` and leave the query in `Error`, so the retry was refused as "already exists". (**MqConverge, next train**) So does a create whose request is cancelled once its query is built and published — the request timeout (`Aouda:RequestTimeoutMs`, 30 s by default) cutting the second build a create runs when a commit raced its first: the query exists, readable, and its heal brings that commit in. It used to be left in `Error` behind a `504`, and the retry was refused as "already exists". A create whose answer never arrived (the connection dropped) may have created the query: a retry answers `409`; read its status. (**MqConverge, next train**) **A create longer than its request answers `202` and builds on.** The query's first build runs on the server from the moment the query is registered, not under the request: the route waits for it up to its own window (`Aouda:MaterializedQueries:CreateAwaitTimeout`, 20 s by default) and answers `204` when the query is built, or **`202 Accepted`** `{ "status": "building" }` when its build goes on — the query exists, reads `state` `0` (`Building`) until it publishes `1` (`Ready`), or `3` (`Error`, with its message) if its build fails; poll its status. Neither the request's timeout nor a client that goes away stops the build; the server's shutdown (or the database's detach) does, and the query is built at the next start. A request that ends before the query is registered (still being validated) creates nothing, so its `504` is true. The route has its own request timeout (the window plus 30 s), as `:refresh` has. Before, the whole first build ran under the request: a create whose build took longer than the request timeout (30 s) was answered `504 REQUEST_TIMEOUT` ("applied nothing") for a query it left in `Error`, and the retry was refused `409` "already exists". |
| DELETE | `…/materialized-queries/{name}` | Admin | Drop query and storage; `204` on success. |
| POST | `/{name}/query` | — | (**MemExact, next train**) **Retired** (`404`): it returned the whole result in one body, with no `limit` and no cursor. Read a result with [`POST …/query`](#post-apidatabasesdbquery) and `"from": { "table": "<name>" }`, a page at a time. |
| POST | `:refresh` | Admin | **Pooled refresh (BL-474)**: rebuild several queries, decoding each shared source table **once**. Select with `sourceTable` (optionally `staleOnly`) **or** `names` — exactly one of the two. Returns per-name outcomes; see below. |
| POST | `/{name}:refresh` | Admin | Trigger a full rebuild of the MQ result table (shadow-build pattern). (**MqConverge, next train**) Both answers carry **`token`**: the database's position when the server accepted the refresh. `await: true` waits up to the server window (`Aouda:MaterializedQueries:RefreshAwaitTimeout`, default 120s — see below) for the rebuild **and then until the query is covered for that token** (until this train: until the rebuild returned): **200** `{ "status": "complete", "token": "…", "refreshId": "…" }` when it is, **202** `{ "status": "scheduled", "token": "…", "refreshId": "…" }` on timeout (refresh **keeps running**; wait for the token with `GET …?atLeast=` — (**MqConverge, next train**) a query that covered the token before the refresh stays covered while the rebuild runs, so `covered: true` there does not say the rebuild finished: for that, wait for the refresh's own record, below). (**MqConverge, next train**) Both answers carry **`refreshId`**, this refresh's own id: the query's status lists its outcome under it (`refreshes`, below) — `pending` until its work has ended, then `complete`, `failed` with **its own** failure, or `refused`. Follow your id, not the query's state: another refresh of the same query, failing or still queued, says nothing about yours. A refresh that ends `failed` ends the wait (`200`; its record says why — (**MqConverge, next train**) a refresh whose own rebuild failed answered `500 INTERNAL_ERROR` until this train, and so did one with another refresh of the query queued behind it). While you wait after a `202`, a query you refreshed out of `Error` reads `state` `3` until its rebuild starts, beside your record's `pending`: that is its old error, not your refresh's outcome — keep waiting. `await: false` is fire-and-forget **202** `scheduled` with the token and the id. (**MqConverge, next train**) Body `{ "await": true, "waitMs": n }`: the longest **you** wait — the server waits the shorter of `waitMs` and its own window, so its `200` or `202` reaches a client whose own deadline is `waitMs` plus a margin; omitted, the server's window alone; `0` answers `202` at once; negative is `400 INVALID_REQUEST`; ignored with `await: false`. Send it whenever your HTTP client's timeout is under the server's window (the C# client sends its `RefreshAwaitTimeout`, 120 s, and waits that plus 30 s; until this train it cut an awaited refresh at its 30 s request timeout and threw though the refresh went on). Result table is readable with stale data throughout. A **202 never cancels the rebuild**, regardless of why the wait ended. |

**Who may read a result (**BL-1464, 0.16.0**).** On `POST …/query` naming it, the caller needs a `read` statement on `<db>/table/<name>`, the result's own name, and gets the rows its `where` admits; statements on the source table play no part ([Who may read a result](../guides/materialized.md#232-who-may-read-a-result-its-own-statements)). An unconditional statement on a result other statements restrict is audited as a `/query` read (`operation` `query`); (**MemExact, next train**) the `materialized-query` operation was the retired route's.

#### Create body: a query spec

`POST /api/databases/{db}/materialized-queries` takes the **query spec** the result is the answer of — not a type and a config:

| Member | Type | Meaning |
|--------|------|---------|
| `name` | string | Required. Unique. It is the result table's name, so it follows the [table-name rule](#table-names), and it may not start with `_` or exceed 100 characters. A name that breaks either is `400 INVALID_REQUEST` and nothing is created; a retry answers the same (**BL-1468, 0.14.0; breaking**) |
| `spec` | `QuerySpec` | Required. `database` is required in it and must equal the path's (`400 INVALID_REQUEST` at `/spec/database` otherwise). It is held to the `Maintainable` restriction ([Restrictions per surface](#restrictions-per-surface)): one source, no `joins`, `having`, `distinct`, `orderBy`, `offset`, `limit`, `after`, `params` or `now()`, and a shape the server can maintain. The server **derives the kind of result from the spec's shape** and the source from `from.table`; nothing of either is sent |
| `window` | `{ "keep", "column"? }` | Optional (**Horizon, 0.5.0**). Keep only the result's groups whose window column lies within `keep` of the server's clock; older ones are computed from the source on read. Only an Aggregate with a time bucket (`dateTrunc` of `minute`, `hour`, `day` or `week`) or a TopNPerGroup grouped by a time column takes one; `keep` is a whole number of `m` / `h` / `d` / `w` and a whole multiple of the bucket; `column` names the bucket's output when there is more than one, and is required on a TopNPerGroup. Every other spec — a Filter, a LatestPerKey or FirstPerKey, no bucket, a month or year bucket, a source with retention — is `400` naming its reason, and nothing is created. Omitted: an unbounded query. See [Materialized Queries](../guides/materialized.md#windows) |
| `currency` | string | Optional (**Lead S27b, 0.6.0**). How the result is kept: `"current"` (omitted: the default — maintained off each commit) or `"rebuild"` — never maintained incrementally: a change to a source leaves it behind (`current: false`, `isStale: true`, never routed to) until it is rebuilt, once its sources have been quiet for a moment (2 s), after a bulk load into them, or on `:refresh`. A token read (`?at_least=`) waits for the rebuild — give it a `waitMs` above the quiet period. Part of the definition: a change of level is a drop and a create. Any other name is a `400` naming the two |

The shapes, and the kind each one derives:

| The spec is | Kind | Golden |
|---|---|---|
| `where` + `select` of columns | Filter | `mq-filter` |
| `group.by` of columns or `dateTrunc(minute … year, column)` + `aggregates` among `count`, `sum`, `min`, `max`, `avg`, `first`, `last` over columns (`first` / `last` ordered by one column) | Aggregate | `mq-aggregate` |
| `group.by` of columns + `pick` with `n` 1, ordered by one column, descending | LatestPerKey | `mq-latest-per-key` |
| the same, ascending | FirstPerKey | `mq-first-per-key` |
| `pick` with `n` above 1, or with no `by`, ordered by one column | TopNPerGroup | `mq-top-n-per-group` |

A spec of another shape — a `join`, a `having`, a `distinct`, a page, an order, an aggregate of another name, or a group key of a `Decimal` column wider than 18 digits where it would be the result's key — is refused `400 QUERY_SHAPE_NOT_MAINTAINABLE`, `path` at the first member that is not maintainable. The spec's own refusals (an unknown column, a retired member, a type that does not fit) are answered at `/spec/…`; a `select` that is `[]` is `400 INVALID_REQUEST` at `/spec/select` (*needs at least 1 item*): leave `select` out to carry every column (**next train**: the .NET engine's typed creates, which could store an empty list, now refuse it too — [Materialized queries](../guides/materialized.md#defining-a-materialized-query)). `204` on success, with no body; (**MqConverge, next train**) `202` `{ "status": "building" }` when the query is created and its first build is still running past the route's window (the table above).

(**MqConverge, next train**) A definition the build cannot build — one that groups by more than 64 parts — is refused `400 INVALID_REQUEST`, *Materialized query '<name>' cannot be built: <reason>.*, and nothing is created ([Materialized queries §2.11b](../guides/materialized.md#211b-what-a-rebuild-costs-and-what-bounds-it)). (**Freeze-1, next train**) A `Vector` column, which this refused too, is gone: a vector is a `Float32[]` column, carried through the build as any array column (the result's column carries no `vector` declaration).

(ADR 0077 `D-4`) **A result's column types are the spec's output types.** A `sum` of a decimal is a `Decimal(38,s)` column, and so is its `_sum_x`; `min`, `max`, `first` and `last` keep the input's type; a float `sum` over a NaN holds NaN. A group key of a `Decimal(p > 18, s)` column is not maintainable in an Aggregate result or a `latestPerKey` / `firstPerKey` result that is not windowed (its result is keyed by its groups, and a wide value is never a key: `QUERY_SHAPE_NOT_MAINTAINABLE` at `/spec/group/by/<i>`); a `topNPerGroup`, a windowed per-key pick included, grouped by one is maintained (it is keyed by its source).

<!-- golden: mq-latest-per-key -->
```json
{
  "name": "latest_per_key",
  "spec": {
    "database": "shop",
    "from": { "table": "orders" },
    "group": {
      "by": [ { "expr": { "type": "colRef", "col": "customerId" } } ],
      "pick": { "orderBy": [ { "expr": { "type": "colRef", "col": "placedAt" }, "descending": true } ], "n": 1 }
    },
    "select": [
      { "expr": { "type": "colRef", "col": "id" } },
      { "expr": { "type": "colRef", "col": "customerId" } },
      { "expr": { "type": "colRef", "col": "amount" } }
    ]
  }
}
```

<!-- golden: refuse-not-maintainable -->
```json
{
  "error": "A materialized query cannot maintain 'joins' yet (BL-010).",
  "code": "QUERY_SHAPE_NOT_MAINTAINABLE",
  "path": "/spec/joins"
}
```

The members of the earlier create body — `sourceTable`, `type`, `config`, `configJson`, `version` — are refused `400 QUERY_FORM_RETIRED` by name (`path` at the member, a message that says to send `spec`); a member the body never had is `REQUEST_MEMBER_UNKNOWN`:

<!-- golden: refuse-form-retired-mq-config -->
```json
{
  "error": "'sourceTable' belongs to the materialized-query shape retired in protocol 4; send 'spec' (ADR 0076).",
  "code": "QUERY_FORM_RETIRED",
  "path": "/sourceTable"
}
```

**The result's columns are fixed when the query is created** (the maintainer's decision `Q3-Q4`). A `filter`, `latestPerKey`, `firstPerKey` or `topNPerGroup` written with no `select` carries every visible column of its source: the list is filled in at create, in the source's order, and stored with the query, so `GET` shows it as the expanded `select` and a declaration with no `select` is no change against it. What a later change of the source does to a result:

| Change of the source | The result |
|---|---|
| A column **added** | Never reaches the result: its list is fixed |
| A carried column's **type** changed | The result follows: it is rebuilt to the new type and answers `409 MATERIALIZED_QUERY_RESULT_SCHEMA_STALE` until the rebuild publishes — retry |
| A column the result **only carries** dropped | The result loses it: its list is rewritten without the column (so are the lists of results built on it) and it is rebuilt, `409 MATERIALIZED_QUERY_RESULT_SCHEMA_STALE` until it publishes |
| A column the definition **uses** dropped | The drop is **refused**, `409 COLUMN_DROP_REFERENCED`, naming each query; nothing changes. A use is a key or the source's key, a filter predicate, a group key, an aggregate's input, a `first` / `last` order or tie column, a `pick`'s order or tie column, a window column; a drop that would leave the result no output column is refused too |
| A column the definition **names** renamed | Refused, `409 COLUMN_RENAME_REFERENCED`, as before: a rename does not follow |

**Reading the result.** The result is a table named as the query. Read it through [`POST …/query`](#post-apidatabasesdbquery) with `"from": { "table": "<the query's name>" }` and any `where`, `orderBy`, `limit` and `after` — a result is read with its own order, and paged when read ((**MemExact, next train**): its own route, which answered it whole, is retired). While a result is being rebuilt to follow a change of its source (a carried column dropped or retyped, above), the read answers **`409 MATERIALIZED_QUERY_RESULT_SCHEMA_STALE`** (retry once the rebuild has published; a process that stops first rebuilds it at the next open); its `path` is the source's `table` (`/from/table`, `/joins/0/source/table`).

<!-- golden: refuse-result-schema-stale -->
```json
{
  "error": "The materialized result 'filter' is being rebuilt to a new schema; retry when it is current.",
  "code": "MATERIALIZED_QUERY_RESULT_SCHEMA_STALE",
  "path": "/from/table"
}
```

> **BL-419 (0.1.22).** Before this fix, `:refresh` sat under the server's global 30s
> `Aouda:RequestTimeoutMs` default like every other endpoint, and that ambient deadline started
> *before* — and could preempt — the endpoint's own `RefreshAwaitTimeout` wait (30s at the time, so
> the two raced and the ambient one, being first in the pipeline, always won). The preempted
> response could come back with an empty body on a success status. `:refresh` now carries its own
> request-timeout policy derived from `RefreshAwaitTimeout` (`+30s` grace) so the ambient default
> can never again race it, and a success response always carries the body it advertises.
> (**MqConverge, next train**) Every `:refresh` success carries its `token` and `refreshId`; the clients
> refuse an answer without them (an empty `202` included) rather than read it as `"scheduled"`.
> The same train also raises `Aouda:MaterializedQueries:RefreshAwaitTimeout`'s default from 30s to
> **120s** — `202 scheduled` was the normal answer for any MQ worth materializing at 30s, which
> surprised every caller. Non-positive values still skip the wait and return `202` immediately (the
> rebuild still runs).

### Pooled refresh: `POST /api/databases/{db}/materialized-queries:refresh`

Queries over one source table are built from a **single traversal** of it, so three OHLC rollups over
`EquityTrade` decode it once between them rather than three times. Use this instead of calling
`{name}:refresh` once per query.

> With `postLoadMqBehavior: "auto"` (the default) a bulk load already brings its affected
> queries current — after its commit, in the background (**WorkloadCore S09, 0.3.0**) — do not refresh at all. Pooled refresh is for the case where you
> loaded with `"skip"` deliberately.

**Request:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `sourceTable` | string? | one of | Refresh every materialized query over this table. |
| `names` | string[]? | one of | Explicit list. An unknown name is a `404`. |
| `staleOnly` | bool? | no | With `sourceTable`: restrict to queries a `postLoadMqBehavior: "skip"` load (or anything else) left stale. `400` without `sourceTable`. |
| `await` | bool? | no | Same semantics, same window and the same BL-419 guarantees as `{name}:refresh`: (**MqConverge, next train**) waits until every query is covered for the answer's `token` (or ended in `Error`). Default `false`. |
| `waitMs` | int? | no | (**MqConverge, next train**) As on `{name}:refresh`: with `await: true`, the longest the server waits — the shorter of it and `RefreshAwaitTimeout`. `0` answers `202` at once; negative is `400 INVALID_REQUEST`. |

Supplying both `names` and `sourceTable`, or neither, is a `400` naming the conflict.

**Response** — `200` when an `await: true` wait completed, `202` when it is still running:

```json
{
  "status": "complete",
  "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213",
  "refreshId": "9f0c2d4e5a6b4c7d8e9f0a1b2c3d4e5f",
  "sourceGroups": 1,
  "results": [
    { "name": "EquityTradeOhlc1H", "state": 1, "covered": true },
    { "name": "EquityTradeOhlc1M", "state": 3, "error": "Source table 'EquityTrade' column 'Px' was not found …", "covered": false }
  ]
}
```

| Field | Description |
|-------|-------------|
| `status` | `complete` (200) or `scheduled` (202), same vocabulary as `{name}:refresh`. On `scheduled`, `results` lists what was scheduled, not outcomes: (**MqConverge, next train**) the queries the call selected and recorded its `refreshId` on — with `staleOnly`, selected once at acceptance. (**MqConverge, next train**) The source tables are rebuilt one after another, so a query of a later one that was in `Error` still reads `state` `3` until its table's turn — in `results`, and in its status, where the call's own record (its `refreshId`, below) stands `pending` beside it. (**MqConverge, next train**) Both answers carry **`refreshId`**: the call's own id, under which every query it names lists this call's outcome for it (`refreshes`). |
| `token` | (**MqConverge, next train**) The database's position when the refresh was accepted. **Wait for it** — `GET …/materialized-queries?atLeast=<token>` until every query you refreshed says `covered: true` — not for every query to read `current: true` in one poll, which a live writer can make false at any moment. |
| `results[].covered` | (**MqConverge, next train**) On `complete`: whether that query is covered for `token` (`false` for one in `Error`). |
| `sourceGroups` | Source tables traversed. `results.length / sourceGroups` is what the pooled call saved over calling `{name}:refresh` per query. |
| `results[].state` | Raw `MaterializedQueryState`: `0` Building, `1` Ready, `2` Rebuilding, `3` Error — the same encoding `GET /{name}` uses. |
| `results[].error` | Why that query is not `Ready`; absent when it is. |

**A per-query failure is reported, not thrown.** One query that exceeded its memory budget appears as
`state: 3` with its message while its siblings appear as `state: 1`, and the response is still
`200`/`202` — the request was carried out. Check `results`, not the status code. A genuine capacity
refusal (the server could not start the work at all) is `503` with `Retry-After`, as elsewhere.

**Authorization** is `Alter`, as on `{name}:refresh`. With `sourceTable` the check is scoped to that
table, so a caller with no grant on it can neither refresh nor enumerate its materialized queries.

**Create body.** A materialized query is created from a query spec: `{ "name", "spec", "window"?, "currency"? }` — see [Create body: a query spec](#create-body-a-query-spec). The members of the earlier body (`sourceTable`, `type`, `config`, `configJson`, `version`) are `400 QUERY_FORM_RETIRED`.

**Query response** (`POST .../query`) — column arrays (**Lead S12, 0.6.0; breaking**: it was `"rows": [{…}]`, one object per
row):

```json
{
  "columns": ["col1", "col2"],
  "data": [[1, 2], ["a", "b"]],
  "rowCount": 2,
  "stats": {
    "rowsScanned": 2,
    "rowsReturned": 2,
    "executionMs": 0.42
  },
  "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213"
}
```

`data` holds one array per entry of `columns`, each `rowCount` long; row *i* is index *i* of every array. `columns` are the result
table's public columns in their declared order (its maintenance columns are never shown), and an empty result still names them.
Unlike `POST …/query` there is no `types` array.

`token` is the MQ **maintenance watermark** (the source position the MQ has incorporated), not this node's WAL offset. Token-bearing MQ reads wait on that watermark. GET list/status objects include the same field. (**MqConverge, next train**) It is the query's `coveredThrough`: a position the result is proven to hold every change through, which for a query over another query's result is no longer ahead of base writes the query it is built on has not applied.

(**Horizon, 0.5.0**) On a windowed query, the answer is complete for any range, and `stats.windowCompletionRows` counts the
source rows read to compute the part below its horizon (omitted when nothing was computed), as on `POST …/query`.

### Status response: `GET /api/databases/{db}/materialized-queries/{name}`

The list route returns an array of the same object.

```json
{
  "name": "EquityTradeOhlc1M",
  "sourceTable": "EquityTrade",
  "type": 3,
  "state": 1,
  "rowCount": 41200,
  "createdUtc": "2026-09-19T08:14:02.0000000Z",
  "lastUpdatedUtc": "2026-09-19T09:41:55.0000000Z",
  "currentLagMs": null,
  "rebuildProgress": null,
  "errorMessage": null,
  "amplification": {
    "sourceRowsIngested": 1000000,
    "keysPlanned": 1000000,
    "priorRowsRead": 958800,
    "applies": 512,
    "resultRowsUpserted": 1000000,
    "resultRowsDeleted": 0,
    "rebuildSourceRowsScanned": 0,
    "rebuildSourceRowsInWindow": 0,
    "rebuildResultRowsWritten": 0,
    "sourceColumnsDecoded": 12000000,
    "sourceColumnsDeclared": 3000000,
    "resultRowsWritten": 1000000,
    "writeAmplification": 1.0,
    "readAmplification": 4.0,
    "isEmpty": false
  },
  "rebuilds": { "total": 2, "byCause": { "create": 1, "skipLoad": 1 }, "inLast30Minutes": 1, "restartsFromRowZero": 0 },
  "lastRebuild": { "cause": "skipLoad", "startedUtc": "2026-09-19T09:40:11.0000000Z", "publishedUtc": "2026-09-19T09:40:52.0000000Z" },
  "current": true,
  "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213",
  "coveredThrough": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213",
  "currency": "current"
}
```

That is a query that is current. One that is behind also has `isStale`, `staleReason` and `stalenessMs`; a member the table below calls
omitted is not sent as `null` or `false`.

| Field | Type | Description |
|---|---|---|
| `type` | integer | Raw `MaterializedQueryType` enum value (`1` latestPerKey, `2` firstPerKey, `3` aggregate, `4` filter, `5` topNPerGroup). **No `JsonStringEnumConverter` is registered anywhere in the server**, so this is an integer on every enum on every route. |
| `state` | integer | Raw `MaterializedQueryState` enum value (`Building`, `Ready`, `Rebuilding`, `Error`). |
| `rowCount` | integer | Rows currently in the result table. |
| `currentLagMs` | integer? | **How long this query has been behind without a break**, in whole milliseconds; `null` exactly when `isStale` is not `true`. Always sent. It takes the place of `currentLag`, a .NET `TimeSpan` string (`"00:01:30"`), which is **removed**. See the honesty note below (**BL-642, 0.1.38**). |
| `rebuildProgress` | number? | `0.0`–`1.0` while `Building` or `Rebuilding`; `null` otherwise. (**MqConverge, next train**) A real fraction: the source rows the rebuild has read over the rows it estimated it would read before its scan, from the source's statistics (the query's window or filter applied; nothing is read for the estimate, so a row group the statistics cannot decide counts whole and a `filter` query may end below `1.0`), held so it never moves back while one attempt runs. Every attempt starts again from `0`: a rebuild retried after it was refused, or one whose resume point did not hold and that reads its source from the first row, rises from `0` again, and one resumed from its resume point counts only the rows it reads this time, so it ends below `1.0`. It was `0` for the whole of every rebuild. `0` while the estimate is not known. |
| `refreshes` | array? | (**MqConverge, next train**) **The query's recent refreshes, each by its own id**: `[{ "id", "outcome", "error"? }]`, one per `{name}:refresh` or pooled `:refresh` naming the query, in the order they were accepted. `id` is the `refreshId` its answer carried (opaque). `outcome` is `pending` (accepted; its rebuild is queued — behind a rebuild of its source, or behind the pooled refresh's earlier source tables — or running), then `complete` (its rebuild published), `failed` (its rebuild failed, or the refresh failed before it touched the query: `error` is **that refresh's** failure, not the query's current `errorMessage`) or `refused` (refused for memory, the WAL or the heap: it did not happen; the server rebuilds the query later on its own; `error` says why). A query refreshed out of `Error` reads `state` `3` until its rebuild starts: beside your record's `pending` that is its old error, not your refresh's outcome. Once your record has ended, an `Error` is final for you. **Bounded:** the 16 most recently ended records are kept, the one that ended longest ago dropped first; a `pending` one is never dropped. Kept in memory only: none after a restart, and a wait whose record is gone reads the query's `state`. **Omitted** when there is none. |
| `isStale` / `staleReason` | boolean / string? | **The result is readable but is not current**, and why. **Omitted** when it is current. See below. |
| `repair` | object? | (**MqConverge, next train**) **The holes the query owes, summarised** — its repair ledger: an update lost past the maintenance backlog's bound, an apply that failed part-way, a change it could not apply exactly, a commit no memory grant could hold, a `"skip"` load, a query it is built on that is behind, and so on. **Omitted** when it owes none, and on a query that is not `isStale`. `scope` is the coarsest hole's: `"keys"` (some of its groups — a lost or failed update records the groups the commit touched), `"partitions"` (every group of some partition values of its source) or `"whole"` (all of it); `holes` is how many there are; `groupsUnderRepair` (only with `"keys"`) the distinct groups under repair; `partitionsUnderRepair` (only with `"partitions"`) the distinct partition values. The ledger is bounded, and coarsens rather than forgets: past 4,096 groups its groups become their source partition values (when the query groups by its source's plain partition columns) or the whole query, past 256 partition values or 256 holes the whole query. A `filter` query's hole is its source rows' primary keys (`"whole"` over a source without one). A query with a `repair` is `isStale` and not `current`; a `"keys"` or `"partitions"` repair is healed by reading those groups (see `repairs`), a `"whole"` one by a whole-query rebuild. Kept in memory on each node — a replica's ledger is its own. |
| `pendingDeferredJobs` | integer | (**BatchFirst S09, 0.1.40**) How many committed bulk loads this query has not yet incorporated because they are waiting for its table's deferred pass (an `"auto"` load folded by the pass — held while its table goes on loading, **LoadSpeed M.3, 0.4.0**; **WorkloadCore S10, 0.3.0**: every load but a `"skip"` one; until the 0.4.0 also a `"deferred"` load). `0` when none; absent on older servers. While it is above zero the query is also `isStale` (behind) and not `current`, with a `staleReason` like "2 bulk load(s) into its source are pending the table's pass…"; it is owed work, not holed, so `staleOnly` does not select it and `currentLagMs` counts from the oldest owed load's commit (**WorkloadCore S10**). `:refresh` of the query runs the table's pass at once. |
| `stalenessMs` | integer? | (**ColumnarMerge S01, 0.2.0**) **How old the oldest change this result does not yet reflect is**, in milliseconds: a queued insert or update, an unfinished bulk-load publish, a deferred load waiting for its pass, or the hole a lost update left. **Omitted** when the result reflects every commit it has been given (read absent as `0`, on older servers too). This is the number a freshness target means — see below. |
| `current` | boolean | (**WorkloadCore, 0.3.0**) **Whether the result is current for a reader starting now** — the one rule the server uses to route a source-table read to this result and to decide whether a consistency token is covered by it: no lost update (`isStale` for that reason), nothing queued or in flight for it or for a query it is built on (an incremental update, a bulk-load publish, a load past its commit point), no commit to its source still being routed, and its frontier (`token`) at the WAL head. `false` on older servers. (**MqConverge CT1, next train**) It can be `true` while `state` is `Rebuilding` (a `:refresh` of a query that was current, while nothing has been written to the database since it was last proven current: no proof runs while it rebuilds, so any newer write, to any table, makes it `false` until the rebuild publishes): the result it had published is the one read until the rebuild publishes. (**MqConverge CT1f, next train**) The rebuild's own writes count too: it commits the rows it builds into a private table before it publishes, so `current` is `true` at most until then, and for the rest of the rebuild it is `false` and a read of the source goes to the table. A token covered before the `:refresh` stays covered (`coveredThrough`). |
| `coveredThrough` | string? | (**MqConverge, next train**) **The position through which the result is proven to hold every source change**, on its whole chain of queries, as a consistency token. It only rises, except that a bulk load committing into a source on the query's chain lowers it below the load's position (a frameless load has no position of its own). The query is **covered for a token `T`** exactly when it is `Ready`, has no `repair`, and `coveredThrough` is at or past `T` — and once covered, it **stays covered while no hole opens**, however many newer commits arrive (a commit in flight no longer makes an older token uncovered). (**MqConverge CT1, next train**) `Rebuilding` counts as `Ready` here when the query had published a result before the rebuild (a `:refresh`): `coveredThrough` does not move while it rebuilds, and that result is the one read until the new one replaces it, so a token covered before the `:refresh` stays covered through it; a first build, or a rebuild out of `Error`, covers no token. **The exception is `currency: "rebuild"`**: every commit to its source opens a hole, so such a query is covered for no token from a commit until a rebuild that no commit interrupted publishes. A hole makes it covered for no token until repaired, and so does a bulk load into a source on its chain that has committed and whose rows are not yet in the result, until they are; a hole does not lower `coveredThrough`. A commit at or below `T` that is not yet routed to the query (a delete's frames written, its change not yet routed) holds it below `T`. For a query over another query's result it is in the positions of the base tables' writes. Omitted before the first proof, and (**MqConverge CT1, next train**) always on a secondary: there a result is covered as far as the frontier its last settled moment read, capped by the position the replica holds the log's history for, which is not this field's position (on a primary it can be past the frontier, by frames that concern no query). Ask a secondary with `?atLeast=` or a token-bearing read, which apply that node's rule. This is what a refresh's `token` is waited for against (`?atLeast=`), and what a token-bearing read of the result is judged by. |
| `covered` | boolean? | (**MqConverge, next train**) Only with the list's `?atLeast=<token>`: whether the query is covered for that token. |
| `frontierLagBytes` | integer? | (**WorkloadCore, 0.3.0**) How many WAL bytes the query's frontier is behind the head ((**MqConverge, next train**) measured from `coveredThrough`). **Omitted** whenever the query is `current`: the frontier can sit below the head by frames that concern no query. A size, not a position: positions are only ever on the wire as tokens. |
| `amplification` | object? | Per-query write- and read-amplification. **Omitted** when the query has neither ingested nor scanned anything — treat absent as "no data yet", not as zero. (**MqConverge, next train**) Read by both SDKs (`MaterializedQueryInfo.Amplification`, `MaterializedQueryStatus.amplification`). |
| `rebuilds` | object? | (**MqConverge, next train**) **The query's whole rebuilds since the server started, by why**: `total`, `byCause` (each cause below with its count; a cause with none is absent), `inLast30Minutes` (every whole rebuild started in the last thirty minutes; a rebuild that resumed from its resume point is not in it, **MqConverge, next train**. The health check's rebuild loop counts only those the engine started on its own, not a `create`, `refresh` or `skipLoad`, so its number can be lower than this one, **MqConverge, next train**) and `restartsFromRowZero` (rebuilds that ran again from the first row because their resume point was invalid — a segment changed or compacted under them, rows added in the range of a segment read in key order, a definition, window or retention cut that moved, or a resume point written by another version; not counted again in `total`; a batch build's resume point, counted when it had read anything). **Omitted** before the first. Not persisted: a restart zeroes it. |
| `lastRebuild` | object? | (**MqConverge, next train**) The last whole rebuild: its `cause`, `startedUtc` and, once it published, `publishedUtc`. **Omitted** before the first. |
| `repairs` | object? | (**MqConverge, next train**) Repairs of some groups rather than the whole query: `started`, and how each started repair ended (**MqConverge, next train**) — `published`, `gaveBack` (it gave its memory grant back to an apply of the same lanes that was waiting for room, and was asked again once that apply's wait ended; or the log refused its publish above its line, and it was asked again once the log was below it; or the groups it read needed more memory than its grant could grow to, and it was asked again for that much; or the scan it shared with other queries' repairs passed a repair's bound, and it was asked again on a scan of its own), `deferred` (a bulk load owns the query now: the load's pass folds its rows and the repair is asked again after it) and `abandoned` (it failed, or could not publish: the query is healed by a whole rebuild); `started` is their sum, plus one while a repair runs. Then `groupsRepaired` (the groups a repair published, or the partition values of a repair by partition) and `rowsRead`. **Omitted** while none has run. A `started` that keeps rising with `gaveBack` beside it is a repair waiting for memory behind an apply (or for the log), not a stuck one — it does not read the source again while it waits; each end is also a line in the `Aouda.MaterializedQueries` log category, written whenever its `RepairStarted` line was. A hole of groups or partition values is repaired by reading those groups, for every query type (a `filter` query's by its source's primary key; not over a source with retention, a `filter` source without a primary key, or a `topNPerGroup` query that keeps its groups resident); a whole hole is healed by a whole rebuild. |
| `applies` | object? | (**MqConverge, next train**) What its incremental applies' memory did: `waited` (applies whose memory grant waited at all), `waitMsTotal`, `waitMsMax`, `overdrawBytes` and `overdrawMaxBytes` (what their reads held past their share of the grant — the grant less the apply's batch and the result rows it writes back — the estimate's error, never refused), `walWaits` (an apply that waited for the log and ran again) and `refusedForCapacity` (an apply that failed for capacity anyway: `0` by design). **Omitted** while all are `0`. |
| `token` | string? | The query's **frontier** (**WorkloadCore, 0.3.0**; the maintenance watermark before): the WAL position its result incorporates, encoded as a consistency token. A position to wait for, not a claim that the result is current — `current` is the claim. (**MqConverge, next train**) The same position as `coveredThrough` on a primary or a standalone server (it was the raw frontier, which for a query over another query's result could run ahead of base writes not yet applied). On a replica it is no higher than the position the replica has applied and holds the log's history for, as every token a replica returns (a read's, a subscription's snapshot or change). |
| `window` | object? | (**Horizon, 0.5.0**) The query's window as declared — `{ "keep": "7d" }`, with `column` when one was named. Absent for an unbounded query. |
| `horizon` | string? | (**Horizon, 0.5.0**) The result's current horizon (UTC): groups at or after it are stored, older ones are computed from the source on read. It follows the server's clock minus `keep` on the query's bucket, is persisted before any reader sees it, and never moves back. Absent without a window. |
| `currency` | string | (**Lead S27b, 0.6.0**) The query's currency as declared: `"current"` or `"rebuild"`. Always present. A `rebuild` query a change has left behind reads `current: false` and `isStale: true`, with a `staleReason` that names its currency, until its rebuild publishes; a `:commit` that waits for its queries (`mqWaitMs`) does not wait for it. |

#### ⚠️ Is this query current? Read `current`, `isStale`, `staleReason` and `currentLagMs` — not `state`

**`state: Ready` means the query is *readable*. It does not mean it is *current*.** The two are
deliberately separate, and reading `state` alone is the mistake this section exists to prevent.

A materialized query that has fallen behind still holds real rows and still answers reads **by its
own name**. Making it unreadable would turn "slightly stale" into "unavailable", which is strictly
worse — so it stays `Ready`. What it no longer does (**ColumnarRead S18, 0.3.0**) is answer a
read of its **source table**: a query is routed to a result only while the result is current, and
otherwise the table answers, with the same rows as ever. Its currency is reported by these fields:

| Field | Meaning |
|---|---|
| `isStale` | `true` when the result is readable and **not current**: work is queued and unfinished, a bulk load into its source is owed, the query it is built on is behind, an update was lost before it reached the maintainer or a maintenance apply failed part-way, or its `currency` is `rebuild` and a source has changed. **Omitted when `false`.** (**WorkloadCore S09, 0.3.0**) An update is lost only when its query's maintenance backlog is past its bound (64 MiB an update lane; `staleReason` begins "Maintenance backlog past its bound"), and the query is rebuilt (**MqConverge, next train**: the hole it leaves is the groups the commit touched — see `repair`); it used to be dropped after a 250 ms wait for a full queue (BL-427). (**BL-989, 0.4.0**) A query built on another query's result is also `isStale` while that query is behind — its `staleReason` names it ("The query it is built on, 'x', is behind…") and its own `pendingDeferredJobs` stays `0`; before, it read `isStale: false` with `current: false`. |
| `staleReason` | Why, in a sentence meant for a human. Present exactly when `isStale` is. |
| `currentLagMs` | How long the query has **been behind** without a break, in whole milliseconds. **`null` exactly when `isStale` is not `true`** — including for a caught-up query that has been idle for days; `0` is "behind, for less than a millisecond", never "current". A query that is stale by its mark (a `"skip"` load, a lost update, currency `rebuild`) has a lag too: how long ago it was marked. Until this release it read `isStale: true` beside a `null` lag. A query built on another query has at least that one's lag while that one is behind, also when it has queued work of its own: the period does not restart each time the query it is built on hands it an update. |
| `stalenessMs` | (**ColumnarMerge S01, 0.2.0**) How **old** the oldest change the result does not reflect yet is: the freshness number. Omitted when `0`. A change the query it is built on still owes counts whether or not this query has queued work of its own. |
| `current` | (**WorkloadCore, 0.3.0**) The server's own yes/no: current for a reader starting now. It is the answer routing and the token check use, so it can be `false` while `isStale` is `false` — for the moment a commit to the source is being routed, while a bulk load into any table of the database is accepted and not visible yet, or while the query is not `Ready` ((**MqConverge CT1, next train**) a query `Rebuilding` over a result it had published answers as if `Ready`, from that result). (A query behind only because the query it is built on is behind reports `isStale` too since **BL-989, 0.4.0**.) |

These describe a *readable* result. A query that is `Building`, `Rebuilding` or `Error` says so in `state` and `errorMessage`; its
`isStale` may be absent, which is not a claim that it can be read.

⚠️ **For "how fresh is this query", read `stalenessMs`, not `currentLagMs`.** Under a steady stream of
inserts that never lets a query's queue empty, `currentLagMs` grows for as long as the stream runs — it is
how long the query has been continuously behind — even when every insert is applied within a few hundred
milliseconds. `stalenessMs` stays at the age of the oldest change still owed. A query ingesting 50,000
rows a second and applying each batch promptly reports a `currentLagMs` of minutes and a `stalenessMs` in the
low hundreds.

⚠️ **`currentLagMs` is not "time since the result was last updated".** A caught-up idle query reports
`null`, not a number that grows forever. If you are computing freshness of a `Ready` query, `null` means *current*,
not *unknown*.

**This matters because the previous behaviour was silence (BL-642, 0.1.38).** Before it,
the lag was `null` on every response — the field existed on the wire and was never populated.
On one production deployment, **twelve of thirteen materialized queries reported `state: Ready`,
`errorMessage: null` and a `null` lag while holding 1.7 % of their source rows.** Every consumer
read stale data as current. A client that polls `state` and nothing else will still do so.

**Recommended check:**

```jsonc
// current: read `current` (isStale and staleReason are omitted)
{ "state": 1, "currentLagMs": null, "current": true }

// readable, but behind — act on this (WorkloadCore S10, 0.3.0: a load's queries are owed the table's pass;
// before, this read "3 bulk-load publish(es) for this query have been queued and have not finished. …")
{ "state": 1, "isStale": true, "pendingDeferredJobs": 3, "current": false,
  "staleReason": "3 bulk load(s) into its source are pending the table's pass. The result is readable but is not current; refresh the query, or update the table, to bring it current now.",
  "currentLagMs": 12431, "stalenessMs": 4120 }
```

> **Removed: `workingSetTruncated` (BL-583, 0.1.38).** It was hard-wired `false` from the train
> that removed the working set it described, and — being omitted from JSON when `false` — had
> already stopped appearing in every response, so no shipped server could send `true`. Read
> `isStale` / `staleReason` instead. ⚠️ `@aouda/client` (TypeScript) still carries the field; its
> removal rides that package's own bump.

#### The `amplification` object

| Field | Type | Description |
|---|---|---|
| `sourceRowsIngested` | integer | Source-row changes this query was asked to absorb, on either path. The denominator of `writeAmplification`. A batch dropped for backpressure is **not** counted — it is reported by `SubscriptionDroppedUpdates`, and counting it would make the ratio *fall* exactly when the engine loses data. |
| `keysPlanned` | integer | Result-table keys a maintainer asked to read back before computing its mutation. |
| `priorRowsRead` | integer | Prior result rows that read-back returned (≤ `keysPlanned`). |
| `applies` | integer | Calls into the result applier — batches, not rows. |
| `resultRowsUpserted` / `resultRowsDeleted` | integer | Result rows physically written / removed by incremental maintenance. |
| `rebuildSourceRowsScanned` / `rebuildResultRowsWritten` | integer | The same, for a **rebuild** rather than incremental maintenance. |
| `rebuildSourceRowsInWindow` | integer | (**MqConverge, next train**) The source rows its rebuilds **kept**: those inside its window (every row for a query without one). In a scan shared with an unwindowed query, `rebuildSourceRowsScanned` is the whole scan's rows, credited to every query of it; this is what this query needed. |
| `sourceColumnsDecoded` | integer | Source column *values* materialised on this query's behalf — rows scanned × the width the scan actually decodes. |
| `sourceColumnsDeclared` | integer | Column values the query's **declaration** says it needs, over the same rows. |
| `resultRowsWritten` | integer | `resultRowsUpserted + resultRowsDeleted + rebuildResultRowsWritten` — every result row this query caused to be written. A rebuild's writes are included on purpose: a numerator that excluded them would go *down* as the engine got worse. |
| `writeAmplification` | number? | `resultRowsWritten / sourceRowsIngested`. **`null`** while nothing has been ingested — a ratio over an empty denominator is not zero. |
| `readAmplification` | number? | `sourceColumnsDecoded / sourceColumnsDeclared`. `1.0` once the scan reads only what the query declared; greater while it reads every column. |
| `isEmpty` | boolean | `true` when nothing has been recorded. |

⚠️ **Per query, not per process.** An eight-query fan-out reports eight of these, and a process total
cannot be divided back out.

⚠️ **Since process start, never persisted.** A restart zeroes every counter, and the ratios are not
comparable across one. These are monotonic totals, not rates — poll and difference for a rate.

🔎 `readAmplification` above `1.0` is expected today: a materialized query's source scan decodes every
column of every row even when the query declared three. On a twelve-column table feeding a
three-column aggregate that is `4.0`. Nothing configurable changes it; the field exists so the cost
is a measurement rather than an inference.

See [Materialized queries §2.11d](../guides/materialized.md#amplification).

#### Why a query was rebuilt: the causes (**MqConverge, next train**)

`rebuilds.byCause` and `lastRebuild.cause` name one cause per rebuild. Only a `create` and a `requeue` name themselves; any other
rebuild is named for the oldest hole it heals (`repair`) — a `:refresh` of a query that owes one too, so a `:refresh` after a `"skip"`
load counts `skipLoad` — and only with no hole for who asked:

| Cause | The rebuild |
|---|---|
| `create` | built the query when it was created (or a schema apply created it) |
| `refresh` | a `:refresh` of a query that owed nothing, or a rebuild asked for no other reason |
| `requeue` | ran again after it was refused memory (the requeue waited for room on its pool) |
| `skipLoad` | healed a `"skip"` bulk load into its source |
| `definition` | healed a change of the query's definition, or of its source's schema, that its result could not follow |
| `restart` | rebuilt the result at a start, its checkpoint missing or unusable |
| `lostResult` | healed an update that never reached the result: a maintenance pass or publish that failed, a lost result |
| `unrouted` | healed a commit that was not shown to have reached its maintainers (a routing failure, or a commit while it was not `Ready`) |
| `currency` | rebuilt a `currency: "rebuild"` query after its sources changed |
| `seedNotAdmitted` | healed a resident state no memory grant could seed |
| `upstream` | followed the query it is built on, republished |
| `load` | a table's bulk-load pass, with no hole to heal |
| `failedApply`, `inexactChange`, `backlogBound`, `commitTooLarge` | healed a hole of some groups (an apply that failed part-way, a change it could not apply exactly, an update past the backlog's bound, a commit no grant could hold) that its repair could not serve, or whose groups cannot be found from the change (see `repairs`) — such a hole is repaired by its groups, not rebuilt, whenever a repair can serve it (**MqConverge, next train**: there is no `ladder` cause) |

### Create body: result-table storage

The schema file's `materializedQueries` entries accept an optional `storage` object:

```json
{ "storage": { "storageTemperature": "ColdPreferred" } }
```

| Field | Values | Default |
|---|---|---|
| `storage.storageTemperature` | `Auto`, `HotOnly`, `ColdPreferred` | **Version-dependent — see below.** |

**The default is `Auto` for every query type** — `aggregate`, `latestPerKey`, `firstPerKey`,
`filter` and `topNPerGroup` alike. Residency is policy, not something inferred from the query type.
An unrecognised value fails **at schema apply**, not at query time:
`Invalid storageTemperature '…' on materialized query '…'`.

⚠️ **`storage` carries temperature only.** `residency` sub-fields (`memoryRowCap`, `memoryFilter`,
`hotOnlyBackstop`, and the [tiers' declarations](#residency-per-tier) — **MemExact, next train**) are not accepted here — set them on
the result table via `PUT /api/databases/{db}/tables/{name}/policy` (the result table's name is the query's name); a rebuild carries
them. They do not survive a destructive schema replace.

⚠️ **`storage` is a schema-file field, not an HTTP create field** (**BL-625, 0.1.37**).
This page previously said `POST /api/databases/{db}/materialized-queries` accepted it too. It does
not: the create body has no such member. Up to 0.17 a `storage` key posted to that route was dropped in silence and the result
table created with the engine default; it is now `400 REQUEST_MEMBER_UNKNOWN`. Create the
query through `POST .../schema/apply`, or set the result table's policy afterwards with
`PUT /api/databases/{db}/tables/{name}/policy`.

---

### Schema seed

#### `POST /api/databases/{db}/schema/seed`

Apply idempotent seed data. Tables must already exist. A row whose primary key already exists in any tier — the write buffer, a
hot segment or a cold one — is skipped and counted as `skipped` (**BL-1489, 0.15.0**).

**Request:** seed document root — the same format as `aouda.seed.json`. Each table's rows are
[column arrays](#column-arrays-the-write-body) (**Lead S12, 0.6.0; breaking**: they were `"rows": [{…}]`, which is now refused
`400 ROW_OBJECTS_UNSUPPORTED`):

```json
{
  "tables": {
    "orders": {
      "columns": ["id", "status"],
      "data": [[1, 2], ["pending", "shipped"]]
    }
  }
}
```

A table may carry `absent` as any write body does; a cell left absent is not part of that row's seed.

**A seed's cell is read as an insert's cell is.** A `Date` or `Timestamp` cell takes the text forms an insert takes, read in the table's `culture` from the schema document; a malformed one is `400`, naming the row and the column. An integer outside its column's range — `Byte` 300, `Int16` 40000, `UInt64` -1 — is refused the same way, `400` naming the row and the column, and nothing of the seed is applied.

**Response:** `200 OK` — `SeedApplyResult` with per-table `insertedCount` and `skippedCount` (existing primary keys skipped).

A seed waits for the **write concern** of every table it names (each table's, else the database's)
after its rows are written: on a replica-set member a `majority` / `all` not achieved in time under `onWriteConcernTimeout: Fail` is
`504 WRITE_CONCERN_TIMEOUT` — the seed is applied; send it again and its rows are skipped by key. A seed that inserted nothing waits for
nothing. Its result carries no `writeConcernStatus`. Before, it was answered before any replica held its rows.

**Authorization.** A `write` statement on **`<db>/table/*`** — one that names single tables does not open this route — and, for every table the document
names, a `write` with no `where` (**BL-1227, 0.9.0; BL-1464, 0.16.0**): a seed of those tables is not a per-row write, so their rows pass no row check. An
unconditional `write` on `<db>/table/*` is both. Otherwise the answer is `403 AUTH_POLICY_DENIED` with the statement to grant as its `remedy`, and nothing from the document is written. A table that does not exist is left to the apply's own `400 TABLE_NOT_FOUND`. A
seed over a table other statements restrict writes one `unconditional_access` row per table and statement (operation `seed`) before the first row. (**BL-1304, 0.9.0**)
A transform that lands on any other table is the caller's per-row insert check, on the target row after derived columns. Seed does
not stamp identity, so a stamp column is not filled before that check. A refusal is the same `403` and code as
`POST …/tables/{target}/rows` of that row, and that landing is not written when it is refused.

---

### Tables Endpoints

(**StudioControl S15**) The server serves every table route under `/api/databases/{db}`. This page used to head four of them `GET /api/tables`, `GET /api/tables/{name}`, `GET /api/tables/{name}/schema` and `GET /api/schema/relationships`; those paths were never served (they answer `404`), and the SDKs and Studio have always called the `/api/databases/{db}/…` form.

🔒 **A `declarative` table refuses HTTP DDL** (ADR 0020 `CS-9`; it replaces the lock on a table schema apply created, **BL-1177, 0.7.1**). Every table has a
`schemaEvolution` — `declarative` (the default), `inferred` or `open` — and the engine, not the route, enforces it. On a `declarative` table `DELETE` and `PATCH` of the table, `PUT …/options`
(except the setting alone, below), add, alter, reorder or drop of a column, and a `PUT …/policy` that changes `storageTemperature` or `retention` answer
`409 SCHEMA_EVOLUTION_FORBIDDEN`; so does a write that names a column the table lacks. A `PUT …/policy` that restates the current temperature and changes only `memoryRowCap`,
`residency`, `memoryFilter` or `hotOnlyBackstop` is served, because the schema file declares no residency. A database whose declaration file names a `schema` answers
`409 DECLARED_IN_CONFIGURATION` first. See [Schema evolution](../guides/schema.md#schema-evolution). `Aouda:Schema:InferenceMode` decides only what an insert into a
missing table does: `Off` (the default) answers `404 TABLE_NOT_FOUND`, `Inferred` and `Open` create the table with that setting (`On` and `Extend` are refused at start). Creating the table needs an unconditional `write` on it: a `write` with a `where` is `403 AUTH_POLICY_DENIED` and nothing is created.

#### `GET /api/databases/{db}/tables`

List all tables with statistics.

**Query Parameters:**

| Param | Default | Description |
|-------|---------|-------------|
| `includeSystemTables` | `false` | Include system tables (e.g., materialized query result tables). A materialized query's build table (`__mqbuild_<query>_<id>`, present while it rebuilds) is never listed, with either value (**BL-1468, 0.14.0**); nor is any table whose name starts with `__`, the engine's own (**Freeze-1, next train**) |

**Response:**

```json
{
  "tables": [
    {
      "name": "orders",
      "columnCount": 5,
      "rowCount": 12500,
      "createdAt": "2026-02-04T10:30:00.0000000Z",
      "lastModifiedAt": "2026-02-04T14:25:30.0000000Z",
      "sizeBytes": 1048576,
      "policy": {
        "storageTemperature": "Auto"
      }
    }
  ],
  "count": 1
}
```

| Field | Type | Description |
|-------|------|-------------|
| `name` | string | Table name |
| `columnCount` | number | Number of columns |
| `rowCount` | number | Total row count across all segments — always the exact total. (**BL-980, 0.4.0**) `rowCountIsExact` is gone: a catalog segment entry without a row count (only an older build wrote one) is refused rather than counted as a lower bound, so the flag had nothing left to say. Both SDKs drop it (`TableSummary.rowCountIsExact` in `@aouda/client`). (**Horizon, 0.5.0**) It is the stored count: on a table with [retention](../guides/retention.md) it includes rows hidden below the horizon until they leave the table. |
| `createdAt` | string | ISO 8601 timestamp when table was created. (**BL-980, 0.4.0**) Always set — including for a table a replica or a point-in-time replay registered from the log, which carried none before |
| `lastModifiedAt` | string | ISO 8601 timestamp when table/data was last modified. (**BL-980, 0.4.0**) Always set, as `createdAt` |
| `sizeBytes` | number | The on-disk size of the table's **resident** segments only (**BL-375**): it under-reports, or is `0`, for a table whose segment metadata the server evicted, so show it only when it is above `0`. For what a table holds in memory and on disk use [`GET …/tables/{name}/stats`](#get-apidatabasesdbtablesnamestats) |
| `policy` | object | Storage policy |
| `kind` | string | `tabular`, or `edge` for an edge table (created by `POST …/edge-tables`) |
| `keyMapResident` | boolean, optional | (**ColumnarMerge S05, 0.2.0**) `true` when the table's key map covers every tier, so an insert or upsert checks whether a key exists without reading a segment; `false` while it is still loading, when the server's memory governor refused it, or when it evicted part of the map to make room (**WorkloadCore, 0.3.0**) — existence is then checked by reading segments, correctly and more slowly. Absent for a table without a key map (no primary key, or a `pkUniqueness` other than `Strict`). |

#### `GET /api/databases/{db}/tables/{name}`

Get table detail with columns.

**Response:**

```json
{
  "name": "orders",
  "columns": [
    {
      "name": "id",
      "type": "Int64",
      "isNullable": false,
      "isAutoIncrement": true,
      "primaryKeyOrder": 1
    },
    {
      "name": "customer_id",
      "type": "Int64",
      "isNullable": false,
      "reference": {
        "targetTable": "customers",
        "targetColumn": "id",
        "source": "declared"
      }
    },
    {
      "name": "total",
      "type": "Double",
      "isNullable": true
    }
  ],
  "policy": {
    "storageTemperature": "Auto",
    "residency": {
      "hotOnlyBackstop": "RefuseWrites"
    }
  },
  "durability": {
    "level": "strict",
    "source": "database"
  },
  "schemaEvolution": "declarative"
}
```

`schemaEvolution` is the table's setting — `declarative`, `inferred` or `open` — always present; see [Schema evolution](../guides/schema.md#schema-evolution).

(**Lead S26, 0.6.0**) `durability` is the level the table's writes actually get — `strict`, `os`, `unlogged` or `memory` —
and `source` says where it came from: `table` when the table named its own level, `database` when it inherits the database's. It
is the effective level, not the requested one: a table that named `strict` in a database at `os` reads `os`. A table that inherits
from a database since reopened at `memory` reads `unlogged`. `policy.residency.dataDurability` is gone (its `MemoryOnly` is the
`memory` level). See [Write Path Durability](../guides/write-durability.md#durability-levels-lead-s26-060).

(**Horizon, 0.5.0**) A table with [retention](../guides/retention.md) reports `policy.retention` (`{ "keep": "90d" }`) and
`policy.horizon` — the instant (UTC) below which its rows are gone. Both are omitted for a table without retention.

**Column Detail Fields:**

| Field | Type | Description |
|-------|------|-------------|
| `name` | string | Column name |
| `type` | string | Aouda data type |
| `isNullable` | boolean | Whether column allows null values |
| `isAutoIncrement` | boolean | Whether column has server-assigned auto-increment values |
| `primaryKeyOrder` | number? | Position in composite primary key (null if not PK) |
| `partitionKeyOrder` | number? | Position in composite partition key |
| `clusterOrder` | number? | Position in cluster columns for storage ordering |
| `partitionFunction` | string? | Function to derive partition key (TruncateToDay, TruncateToHour, etc.) |
| `reference` | object? | Reference to another table's column (see below) |
| `precision` / `scale` | number? | A `Decimal(p,s)` column's declaration; omitted for every other column (**ColumnarCore S13, 0.2.0**) |
| `vector` | object? | A `Float32[]` column's vector declaration, `{ "dimensions": 768, "metric": "cosine" }` (`metric` is `l2`, `cosine` or `dot`); omitted for every other column (**Freeze-1, next train**) |
| `holds` | string? | `"principal"` when the column holds a principal id of the database's governing auth database: a column declared [`"holds": "principal"`](../guides/schema.md#a-column-that-holds-a-principal) in the schema file, or a `derived: { identity: "subject" }` column (which holds one without the marker, `String` or `Guid`). Metadata only — nothing is checked against it. Omitted otherwise |

**Reference Info:**

| Field | Type | Description |
|-------|------|-------------|
| `targetTable` | string | Name of the table this column references |
| `targetColumn` | string | Name of the column in the target table |
| `source` | string | `"declared"` (explicit) or `"inferred"` (from naming conventions) |

#### `GET /api/databases/{db}/tables/{name}/schema`

Get enhanced schema introspection with aggregated key arrays and relationships.
This endpoint is optimized for schema exploration tools like Aouda Studio.

**Response:**

```json
{
  "name": "orders",
  "columns": [
    {
      "name": "id",
      "id": 1,
      "type": "Int64",
      "isNullable": false,
      "isAutoIncrement": true,
      "primaryKeyOrder": 1
    },
    {
      "name": "customer_id",
      "id": 2,
      "type": "Int64",
      "isNullable": false,
      "partitionKeyOrder": 1,
      "reference": {
        "targetTable": "customers",
        "targetColumn": "id",
        "source": "declared"
      }
    },
    {
      "name": "order_date",
      "id": 3,
      "type": "Timestamp",
      "isNullable": false,
      "clusterOrder": 1
    }
  ],
  "primaryKey": ["id"],
  "partitionKey": ["customer_id"],
  "clusterColumns": ["order_date"],
  "indexes": [],
  "relationships": [
    {
      "from": { "column": "customer_id" },
      "to": { "table": "customers", "column": "id" },
      "source": "declared",
      "cardinality": "many-to-one"
    }
  ]
}
```

| Field | Type | Description |
|-------|------|-------------|
| `name` | string | Table name |
| `columns` | array | Column definitions with full metadata |
| `primaryKey` | string[] | Column names forming the primary key, in order |
| `partitionKey` | string[] | Column names forming the partition key, in order |
| `clusterColumns` | string[] | Column names for cluster ordering, in order |
| `indexes` | array | Secondary indexes (placeholder for future) |
| `relationships` | array? | Relationships to other tables (both declared and inferred) |

**Column fields**

| Field | Type | Description |
|-------|------|-------------|
| `name` | string | Column name — what request and response bodies use |
| `id` | number | **Catalog column id.** Stable for the life of the column, unique within the table, assigned in creation order and never reused after a drop. Absent on servers older than the release that added it (deserializes to `0`, never a valid id). |
| `type` | string | Aouda data type |
| `isNullable` | bool | Whether the column accepts null |
| `isAutoIncrement` | bool? | Omitted when false |
| `primaryKeyOrder` / `partitionKeyOrder` / `clusterOrder` | number? | 1-based position in the respective key; omitted when not part of it |
| `partitionFunction` | string? | Partition function, when the column is part of a partition key |
| `reference` | object? | Foreign-key target (`targetTable`, `targetColumn`, `source`) |
| `precision` / `scale` | number? | A `Decimal(p,s)` column's declaration; omitted for every other column (**ColumnarCore S13, 0.2.0**) |
| `holds` | string? | `"principal"` for a column that holds a principal id — declared with [`"holds": "principal"`](../guides/schema.md#a-column-that-holds-a-principal), or a `derived: { identity: "subject" }` column; omitted otherwise. Metadata only |

**Why `id` matters.** Storage, the write-ahead log and engine diagnostics identify columns by id, not
by name — an engine message can name `id=34` where the schema shows only names. A column that is
dropped and re-added under the **same name** gets a **new** id, so `id` is what tells you whether the
column you are looking at is the same column the engine is talking about. Note that the response
carries names and keys but not the declarative `derived` expression or check constraints; for the
full declarative document use `GET /api/databases/{db}/schema/export` (see
[Schema management](../guides/schema.md)).

#### `GET /api/databases/{db}/schema/relationships`

Get all tables and relationships for ERD visualization.

**Response:**

```json
{
  "tables": [
    {
      "name": "orders",
      "columns": [
        { "name": "id", "type": "Int64", "isPrimaryKey": true },
        { "name": "customer_id", "type": "Int64", "isReference": true },
        { "name": "total", "type": "Double" }
      ]
    },
    {
      "name": "customers",
      "columns": [
        { "name": "id", "type": "Int64", "isPrimaryKey": true },
        { "name": "name", "type": "String" }
      ]
    }
  ],
  "relationships": [
    {
      "from": { "table": "orders", "column": "customer_id" },
      "to": { "table": "customers", "column": "id" },
      "source": "declared",
      "cardinality": "many-to-one"
    }
  ]
}
```

**Relationship Info:**

| Field | Type | Description |
|-------|------|-------------|
| `from` | object | Source endpoint (`table` optional for single-table context, `column` required) |
| `to` | object | Target endpoint (`table` and `column` required) |
| `source` | string | `"declared"` or `"inferred"` |
| `cardinality` | string | `"many-to-one"`, `"one-to-one"`, or `"one-to-many"` |

#### `GET /api/databases/{db}/schema/typescript`

Generate TypeScript interfaces for all tables. (**BL-035, 0.9.0**: the route was written here as `GET /api/schema/typescript`,
which the server never served — it answers `401` without a database in the path.)

**Query Parameters:**

| Param | Default | Description |
|-------|---------|-------------|
| `comments` | `true` | Include JSDoc comments in output |
| `schema` | `true` | Include Schema interface and TableName type |
| `namespace` | - | Optional namespace wrapper for generated types |

**Response:** `text/plain` with TypeScript code. (**BL-035, 0.9.0**) An [array column](../guides/array-columns.md) is typed
`Float64Array` (`Double[]`), `Float32Array`, `Int32Array`, `BigInt64Array` (`Int64[]`), `Uint8Array` (`Byte[]`) or `string[]` in a table
interface and a named query's row, and a named mutation's argument takes `Float64Array | number[]`, `Float32Array | number[]`,
`Int32Array | number[]`, `BigInt64Array | bigint[] | number[]`, `Uint8Array` or `string[]`. (**BL-1496, 0.15.0**) A row type is the union of
what every path that reads or writes a row gives, so no read needs a cast it cannot make: every read gives a `Timestamp` as ISO text and a `Date` as `yyyy-MM-dd`, and a write takes the text or a `Date`, so a `Timestamp` or `Date` column is `string | Date`, and a decimal, which every read gives as its exact text, is `string`. A named query's argument keeps the one value it takes: `Date` for a `Timestamp` or a `Date` column.
A column the table declares nullable is `T | null` in its interface (`c_Bool: boolean | null`): a read gives
`null` for an unset nullable cell. An Expression column was already `Formula | null`; a key column is never nullable.

```typescript
/**
 * Auto-generated TypeScript types from Aouda schema.
 * Generated at: 2026-02-05T10:30:00Z
 *
 * WARNING: Int64/UInt64 values exceeding 2^53 may lose precision in JavaScript.
 */

/** orders table */
export interface Orders {
  /** Primary key (auto-increment) */
  id: number;
  /** References customers.id */
  customer_id: number;
  total: number;
  created_at: string | Date;
}

/** customers table */
export interface Customers {
  /** Primary key (auto-increment) */
  id: number;
  name: string;
  email: string;
}

/** Type-safe table schemas for AoudaClient */
export interface Schema {
  tables: {
    orders: Orders;
    customers: Customers;
  };
}

/** Table names as a union type */
export type TableName = 'orders' | 'customers';
```

#### `GET /api/databases/{db}/tables/{name}/stats`

One table's rows, memory, segments by tier and residency policy — what it costs now and where
its data lives.

**Who may call it:** `read` on the table **on every row** — a statement with no `where` and no embargo. The numbers are whole-table
totals, so a caller whose read is row-conditional (or embargoed) is refused `403 AUTH_POLICY_DENIED` here, although it may read the
table's rows and schema. No credential: `401`. A table that does not exist (names are exact, case included): `404 TABLE_NOT_FOUND`.

**Response:**

```json
{
  "name": "orders",
  "kind": "tabular",
  "rowCount": 2000,
  "memory": { "hotBytes": 0, "writeBufferBytes": 0, "cacheBytes": 65536, "totalBytes": 65536 },
  "storage": {
    "hotSegments": 0,
    "coldSegments": 2,
    "coldBytesOnDisk": 18432,
    "coldSegmentsSized": 2,
    "lastDemotedUtc": "2026-12-01T10:00:00Z"
  },
  "policy": { "storageTemperature": "Auto", "residency": { "hotOnlyBackstop": "RefuseWrites" } },
  "asOf": "2026-12-01T10:00:01Z"
}
```

| Field | Type | Description |
|-------|------|-------------|
| `name`, `kind` | string | The table, and `tabular` or `edge`. |
| `rowCount` | number | The total live row count — the same number as `GET …/tables`. |
| `memory.hotBytes` | number | Bytes of the table's hot (in-memory) segments. |
| `memory.writeBufferBytes` | number | Bytes of rows written and not yet flushed to a segment. |
| `memory.cacheBytes` | number | Bytes of the table's pages in the database's read cache: since **MemExact, next train** the pool memory each occupies — a slot of 256 B … 2 KiB in a shared 4 KiB pool page for a page of up to 2 KiB, else the smallest pool page (4 KiB … 2 MiB) that holds it. |
| `memory.totalBytes` | number | The sum of the three. `0` means nothing of the table is resident. The database-wide consumers the server charges per kind (primary-key index, key map, bloom filters, dictionaries) are **not** in it; `GET /api/server/memory` has them per database. |
| `storage.hotSegments` | number | Hot segments (in memory, also flushed to disk). |
| `storage.coldSegments` | number | Cold segments (compressed, on disk). |
| `storage.coldBytesOnDisk` | number | The compressed column bytes of the `coldSegmentsSized` cold segments whose size the server holds. |
| `storage.coldSegmentsSized` | number | How many cold segments `coldBytesOnDisk` covers. When it is below `coldSegments`, `coldBytesOnDisk` is a **lower bound**: the catalog records no byte size per segment, and a segment whose metadata the server evicted contributes nothing. |
| `storage.lastDemotedUtc` | string, optional | The newest demotion to cold; absent when no cold segment records one. |
| `policy` | object | The table's residency policy, the shape of `GET …/tables/{name}`'s `policy` (and of `PUT …/policy`'s answer). |
| `asOf` | string | When the numbers were read (UTC). They are a moment's reading: memory moves with every write, flush and demotion. |

Reading the stats changes nothing: it reads no segment, rebuilds no metadata and does not mark any metadata as used (so a dashboard
polling it does not keep a table resident).

#### `GET /api/databases/{db}/tables:stats`

The same answer for every table of the database the caller may read on every row, in one call.

**Query Parameters:**

| Param | Default | Description |
|-------|---------|-------------|
| `includeSystemTables` | `false` | Also list materialized query result tables (as `GET …/tables`). |

**Who may call it:** any credential the database's auth database accepts (no credential: `401`; a disabled principal's:
`401 AUTH_CREDENTIAL_REVOKED`; another auth database's: `403 AUTH_WRONG_AUTH_DATABASE`). The list holds only the tables the caller may read on every row (as the one-table route decides
it); a table it may not read is not named and not counted, and a caller who may read none gets an empty list.

**Response:**

```json
{
  "database": "mydb",
  "tables": [
    {
      "name": "orders",
      "kind": "tabular",
      "rowCount": 2000,
      "memory": { "hotBytes": 0, "writeBufferBytes": 0, "cacheBytes": 65536, "totalBytes": 65536 },
      "storage": { "hotSegments": 0, "coldSegments": 2, "coldBytesOnDisk": 18432, "coldSegmentsSized": 2, "lastDemotedUtc": "2026-12-01T10:00:00Z" },
      "policy": { "storageTemperature": "Auto", "residency": { "hotOnlyBackstop": "RefuseWrites" } },
      "asOf": "2026-12-01T10:00:01Z"
    }
  ],
  "count": 1,
  "asOf": "2026-12-01T10:00:01Z"
}
```

Each entry is the one-table route's answer. An operator who wants these numbers for every database calls this route per database
(`GET /api/databases` lists them); `GET /api/server/memory` has the per-database budget, usage and pressure.

#### `GET /api/databases/{db}/tables/{name}/auto-increment`

(**BL-2198, next train**) Each `autoIncrement` column of the table with its **high-water mark**: every id its counter ever handed out is at
or below it, also one no stored row holds (an expired, deleted or truncated row's, a tee's copy). `aouda dump` reads it. Needs `read` on the
table. The table name is exact (case-sensitive).

```json
{ "table": "orders", "columns": [ { "column": "id", "highWater": 1042 } ] }
```

`columns` is empty for a table with no `autoIncrement` column; a mark is `0` for a counter that never handed out an id on an empty table.

| Status | Code | Condition |
|--------|------|-----------|
| `404` | `TABLE_NOT_FOUND` | No table of that exact name |

#### `POST /api/databases/{db}/tables/{name}/auto-increment:raise`

(**BL-2198, next train**) Raises each named column's counter to **at least** its mark, durably, before the answer — the counter never hands
out an id at or below it afterwards. Never lowers a counter (a mark below it changes nothing). `aouda load` sends the marks a dump carried.
Needs `manage` on the table's database; refused on a node that cannot accept writes (`503 READ_ONLY`). Every column is checked before any
counter moves. The answer is the `GET` route's, after the raise.

```json
{ "columns": [ { "column": "id", "highWater": 1042 } ] }
```

| Status | Code | Condition |
|--------|------|-----------|
| `400` | `INVALID_REQUEST` | No `columns`, or a mark below `0` or past the column type's largest value |
| `400` | `INVALID_COLUMN` | A named column is not `autoIncrement` |
| `404` | `TABLE_NOT_FOUND` / `COLUMN_NOT_FOUND` | No table, or no column, of that name |

#### `POST /api/databases/{db}/tables/{name}:flush`

Flushes the table's write buffer into segments **now**, whatever its flush thresholds — the whole
buffer in one flush, as the server's own checkpoint does. Needs `manage` on the table's database (a table takes no `manage`; every
table administration route is gated so); refused on a node that cannot accept writes (`503 READ_ONLY`). No body. The table name is
exact (case-sensitive).

| Query parameter | Default | Meaning |
|---|---|---|
| `timeoutSeconds` | `30` | The longest the server works on the request, `1`–`120`. Past it the flush is stopped: `503 MAINTENANCE_TIMED_OUT`; the rows it flushed stay flushed |

**Response:**

```json
{
  "database": "mydb",
  "table": "orders",
  "rowsBufferedBefore": 50000,
  "rowsBufferedAfter": 0,
  "complete": true,
  "durationMs": 412,
  "asOf": "2026-12-02T10:00:00Z"
}
```

`complete` is `true` when every buffer of the table (rows, and an edge table's edge buffers) is empty and no flush of it is writing.
Rows written while the flush ran stay buffered (`rowsBufferedAfter`), as do rows of a flush the memory budget refused; the background
flush takes them later. The flush first waits for the database's flushes running now (never for queued ones).

| Status | Code | Condition |
|--------|------|-----------|
| `400` | `INVALID_REQUEST` | `timeoutSeconds` outside `1`–`120` |
| `404` | `TABLE_NOT_FOUND` | No table of that exact name |
| `409` | `MAINTENANCE_NOT_APPLICABLE` | The table's durability is `memory`: its rows are never written to segments; nothing was done |
| `503` | `MAINTENANCE_TIMED_OUT` | Stopped at `timeoutSeconds` (with `Retry-After`) |
| `503` | `READ_ONLY` | This node does not accept writes |

#### `POST /api/databases/{db}/tables/{name}:demote`

Demotes the table's eligible hot segments to cold **now**: every segment the catalog records as
sealed and hot, oldest first, through the server's own demotion (the one its sweep and its memory broker use). Each segment is
answered. Same gate, refusal and `timeoutSeconds` as `:flush`; past the bound no further segment is demoted, and those demoted stay
demoted.

**Response:**

```json
{
  "database": "mydb",
  "table": "orders",
  "eligible": 2,
  "demoted": 1,
  "notDemoted": 1,
  "bytesReleased": 65536,
  "segments": [
    { "segmentId": 3, "status": "Pinned", "bytesReleased": 0, "message": "Segment is pinned and cannot be demoted." },
    { "segmentId": 4, "status": "Success", "bytesReleased": 65536 }
  ],
  "durationMs": 40,
  "asOf": "2026-12-02T10:00:01Z"
}
```

`status` is the server's: `Success` and `AlreadyCold` (another demotion moved it meanwhile) count as `demoted`; `Pinned`,
`SupersededByMerge` (merged into another segment meanwhile; its rows are there), `NotFound` and `Unsealed` are left as they are and
count as `notDemoted` — not failures. Rows still in the write buffer are in no segment yet: flush first. `ColdManifestUnavailable`,
`CatalogUpdateFailed` and `Failed` (the demotion threw) are failures and make the call `409 DEMOTION_INCOMPLETE`. A demoted segment's
rows are read from disk afterwards, and the table's policy may promote a segment back as it is read.

| Status | Code | Condition |
|--------|------|-----------|
| `400` | `INVALID_REQUEST` | `timeoutSeconds` outside `1`–`120` |
| `404` | `TABLE_NOT_FOUND` | No table of that exact name |
| `409` | `DEMOTION_INCOMPLETE` | A segment could not be demoted; `details` names each segment; the demoted ones stay demoted |
| `409` | `MAINTENANCE_NOT_APPLICABLE` | The table is `HotOnly` (the sweep would promote it back: set `storageTemperature` first) or of durability `memory` (no segments); nothing was done |
| `503` | `MAINTENANCE_TIMED_OUT` | Stopped at `timeoutSeconds` (with `Retry-After`) |
| `503` | `READ_ONLY` | This node does not accept writes |

There is no "compact now": the server merges small hot segments and cold partitions in the background by its own thresholds; an
operator merge with rules of its own is not available (BL-2044).

#### `POST /api/databases/{db}/tables`

Create a new table. Its column names are unique without case: `Region` and `region` in one request are
`400 INVALID_REQUEST` (`Columns 'Region' and 'region' of table 'orders' differ only in case: …`), as a name given twice is.

**Request:**

```json
{
  "database": "mydb",
  "name": "orders",
  "columns": [
    {
      "name": "id",
      "type": "Int64",
      "primaryKeyOrder": 1,
      "isAutoIncrement": true
    },
    {
      "name": "customer_id",
      "type": "Int64",
      "reference": {
        "targetTable": "customers",
        "targetColumn": "id"
      }
    },
    {
      "name": "total",
      "type": "Double"
    }
  ],
  "policy": {
    "storageTemperature": "Auto"
  },
  "schemaEvolution": "inferred"
}
```

`schemaEvolution` (`declarative`, `inferred` or `open`; anything else is `400 INVALID_REQUEST`) is the new table's setting. Omitted, the table takes its
database's default (`declarative` unless the database names another), written into the table at create. A `declarative` table cannot be altered, renamed or dropped over HTTP until
it is released with `PUT …/options`.

A `Decimal` column carries `"precision"` and `"scale"` — `1 ≤ precision ≤ 38`, `0 ≤ scale ≤ min(precision, 18)` — to declare
`Decimal(p,s)` (**ColumnarCore S13, 0.2.0**; precision above 18 **Query-3**; see [Data types](#data-types)). (**LoadSpeed S13, 0.4.0; breaking**)
Both are required: `"type": "Decimal"` without them is `400` — *A Decimal column declares its precision and scale
(Decimal(p,s), 1 ≤ p ≤ 38, 0 ≤ s ≤ min(p, 18)); the undeclared Decimal is retired.* — a precision above 38 is `400`
*Decimal precision above 38 is not supported (got N).* and a scale outside 0 – min(p, 18) is `400` *Decimal scale must be between 0 and 18 and at most the precision P (got S).* A `Decimal(p,s)` partition key is refused, and so is a primary-key, unique or cluster column of `Decimal(p > 18, s)` (*"Column 'x': a Decimal(p,s) column with p > 18 cannot be a primary-key, unique, cluster or partition column; use Decimal(18,s) or a String."*). A type is a name: `"Json"` and `"ZonedTimestamp"` are reserved and refused with their own messages, and `"7"` or `"Int32, Double"` is an unknown type ([Data types](#data-types)).

`"scenarios": true` creates a **[scenario table](#the-scenario-table)**: a table whose rows are stored what-if overrides, with the fixed columns `scenario`, `key`, `table`, `column`, `value`, `basedOn` and `basedOnKnown` (others may be added), validated at commit. A table that breaks the shape is `400 SCENARIO_TABLE_INVALID`. The attribute is fixed at create; it is shown as `"scenarios": true` in the response, the table detail and the schema (absent otherwise). `"scenarios": { "live": true, "values": "<table>" }` creates a **[live scenario table](#live-scenario-tables)**: the formula maintainer keeps every scenario in it computed, in the named values table (create it first, with the fixed six columns), which only the maintainer writes; the response, the table detail and the schema show the object. A database keeps 16 live scenarios (`409 SCENARIO_LIVE_LIMIT`).

(**ADR 0072, 0.14.0**) **An `Expression` column** holds a [formula](../guides/formulas.md) per row and names the column it drives:
`{ "name": "formula", "type": "Expression", "drives": "amount" }`. It is nullable whether or not `isNullable` says so (a row with no formula
is an input), and the response, the column listing and `…/schema` show it with `"type": "Expression"` and `drives`. The table must have a
`Strict` primary key and be an ordinary table; the Expression column is not a key, partition or cluster column and has no default,
`unique`, reference, check or derivation; the driven column is a nullable scalar of the same table that is not a key, partition or cluster
column, not derived, identity, server time or auto-increment, not a vector or an array, and driven by no other Expression column. A
violation is `400 FORMULA_COLUMN_INVALID` naming the rule. A query answers the column's type as `"Expression"` and each row's formula as a
JSON object (`null` for an input row). (**BL-1512, 0.15.0**) (**BL-1491, 0.15.0**) So does every other JSON body that carries rows
of the table: the `returning` rows of a `PATCH` or `DELETE` of its rows and of a named mutation (insert,
upsert, update and delete) — which wrote the canonical text as a string of escaped JSON until this train — a named query's body and a
policy-inspect sample. Two reads keep the stored text, on purpose: a **group-by** whose key is the Expression column answers the key as a
`String` (`"types": ["String", …]`), as a grouped value and not a table row; and a **materialized query** over the table copies the column
into its result as a plain `String` column (a result is an ordinary table, never an Expression column), so its body holds the text.

(**Horizon, 0.5.0**) `policy.retention` — `{ "keep": "90d" }`, a whole number of minutes, hours, days or weeks (`m` / `h` /
`d` / `w`) — declares [retention](../guides/retention.md): rows whose first cluster column is older than the server's clock minus
`keep` are not returned, not written (counted as `expiredRows`) and dropped by whole segments. The table's first cluster column
(lowest `clusterOrder`) must be a `Timestamp` or `Date`; it may be nullable. A refused declaration — no such column, a `keep` that is
not a duration, an edge table — is `400` naming its reason. (**Freeze-1, next train**) A table with a vector column is not refused: a vector is a column of its row, dropped with it. The response's `policy` carries `retention` and `horizon`.

(**Freeze-1, next train**) `Vector` and `MdVector` are no types: a column of either type is `400 INVALID_REQUEST` (an invalid column type, the message listing the valid ones), nothing created. A vector is a `Float32[]` column with a `vector` declaration (below).

<a id="a-float32-columns-vector-declaration"></a>
(**Freeze-1, next train**) **A vector is a `Float32[]` column with a `vector` declaration**: `{ "name": "embedding", "type": "Float32[]",
"isNullable": true, "vector": { "dimensions": 768, "metric": "cosine" } }`. `dimensions` (1 to 65,536) is the length of every value of
the column; `metric` — `l2` (squared Euclidean), `cosine` (1 − cos) or `dot` (the negated inner product), spelled exactly — is the
distance a nearest-neighbour search ranks it by. Both are required and fixed at create. A declaration on any other type, `dimensions`
outside 1–65,536, a `metric` this server does not know (`"L2"` is not `"l2"`; a number is not a name) or a member it does not have is
`400 INVALID_REQUEST`, naming what it refused; nothing is created. Every write of the column — `POST …/rows`, `PATCH …/rows`, a batch, an
upsert, a named mutation, a `stream_rows` frame, the bulk load — refuses a value of another length (`400 VECTOR_DIMENSION_MISMATCH`, naming the column, the row
and both lengths) and an all-zero value under `cosine`, which has no direction (`400 VECTOR_ZERO_UNDER_COSINE`); a `null` is a row with
no vector. The column is read as any `Float32[]` column, and the table's description answers the declaration as the column's `vector`.

**A table carries no security (**BL-1464, 0.16.0**).** `POST …/tables`, `PUT …/tables/{name}/options`, edge-table create and materialized-query create refuse a body that sends a security member with `400 REQUEST_MEMBER_UNKNOWN` (`SCHEMA_UNKNOWN_MEMBER` up to 0.17), naming the member and what replaces it, whatever its value. `PUT …/options` sets `culture` only. Who may read or write the table is a statement. See [Policy](../auth/authorization.md).

```json
{
  "database": "markets",
  "name": "SpotQuote",
  "columns": [
    { "name": "SecurityId", "type": "String", "primaryKeyOrder": 1, "partitionKeyOrder": 1 },
    { "name": "Source", "type": "String", "primaryKeyOrder": 2, "partitionKeyOrder": 2 },
    { "name": "Bid", "type": "Double", "isNullable": true }
  ]
}
```

**Response:** `201 Created` with table detail

<a id="table-names"></a>**Table names** (**BL-1468, 0.14.0; breaking**). One rule for every way a table gets a name: this
create, the rename below, `POST …/edge-tables`, the embedded API, every table a schema file declares, and
every materialized query (over HTTP or in a schema file's `materializedQueries`), whose name is its result table's.
A table name:

- is not empty and not whitespace only, and is not `.` or `..`;
- contains none of `/ \ : * ? " < > |`;
- does not start or end with a period (`.`) or a space;
- does not start with `__` (two underscores), which is reserved for the engine's own tables (**Freeze-1, next train**); until then the reserved prefix was
  `__mqbuild_`, the materialized-query build tables'. One underscore (`_users`) or two anywhere else (`a__b`) is an ordinary name.

<a id="engine-tables"></a>**The engine's own tables** (**Freeze-1, next train**). A table whose name starts with `__` is the engine's: no user creates
one, no table list, statistics, schema export or generated type shows one, and **every user-facing way to name a table answers it as a
table that does not exist** — a route whose path names it (`…/tables/{name}…`, `…/scenarios/{scenarioTable}/…`, rows, batch, export, a
rename, a drop, a create by path included) is `404 TABLE_NOT_FOUND` whether or not such a table exists; a query's `from`, a join, a
`nearest` source, a subscription, a named query's or a materialized query's source, a named mutation's table, a write stream's `stream_open`, a bulk load's
`:begin`, a branch insert and a column `reference` answer it as missing; so does the embedded API. A later release keeps engine state in
such tables (a write's idempotency key, for one); a server of this release that meets one — replayed, restored or received as a replica —
keeps it, hidden.

Anything else (letters, digits, `_`, `-`, other Unicode) is allowed. Matching is exact (`orders` and `Orders` are two tables). A
name that breaks the rule is `400 INVALID_REQUEST` and the message names the rule it broke, for example *Table name cannot start or
end with a period or space (invalid for directory names).* Before, only the embedded create applied this rule; the HTTP create and
rename, the graph and vector creates (the vector create is removed, **Freeze-1, next train**) and the schema apply accepted any name.

#### `DELETE /api/databases/{db}/tables/{name}`

Delete a table. A name starting with `__` is `404 TABLE_NOT_FOUND` ([the engine's own tables](#engine-tables); `__mqbuild_*` since
**BL-1468, 0.14.0**, every `__` name (**Freeze-1, next train**)): an engine table is not addressable. Refused `409 SCHEMA_EVOLUTION_FORBIDDEN` on a `declarative` table (it was `400 DECLARATIVE_SCHEMA_DDL_FORBIDDEN` on a table schema apply created, **BL-1177, 0.7.1**). To drop
such a table, remove it from the schema file and apply with `allowDestructive: true`, or release it first (`PUT …/options`). Needs `manage` on the database.

An edge table's edges still in their write buffers go with it. Before, they stayed: every flush of them
failed, so every [backup](../guides/backup.md) was refused `BACKUP_BUFFERS_UNSEALED` naming the dropped table, the WAL could not be
checkpointed past their frames, and the close wrote no clean-shutdown marker — until the server restarted. An edge insert that
was under way when the table was dropped is answered `404 TABLE_NOT_FOUND`.

**Response:** `204 No Content`

#### `PATCH /api/databases/{db}/tables/{name}`

Rename a table. `newName` follows the [table-name rule](#table-names): breaking it is `400 INVALID_REQUEST`. A `{name}` starting with `__` is `404 TABLE_NOT_FOUND` ([the engine's own tables](#engine-tables); `__mqbuild_*` before (**Freeze-1, next train**)).

The rename rewrites every definition in the catalog that names the table, in the same change: other tables'
`references` to it (its own self-references too) and every table's `tee` / `route` transform whose `to` is it. A point-in-time restore
and a replica replay the rename the same way. Before, both kept the old name: a tee into the renamed table failed each insert it
matched, and once another table took the old name the reference and the tee resolved to that table — rows copied into it, a child's key
checked against it.

A table a stored definition outside the catalog names is not renamed: the request is refused `409 TABLE_RENAME_REFERENCED`, and nothing
changes, while

- a **materialized query** reads the table (its `sourceTable`), or the table is a materialized query's **result**;
- a **named query** reads the table (as its `table` or a join's) or a **named mutation** is of the table;
- an **access-policy statement** whose resource names the table — `<db>/table/<name>` — is a role's, a principal's, a limited key's
  (one that has not expired or been revoked) or the signup setting's, in the auth database that governs the database and (**Freeze-1, next train**) the server auth database's, whose statements reach every database. A wildcard
  resource (`*`, `<db>/*`, `<db>/table/*`) follows the table and does not refuse. If that auth database exists and is not open, the
  rename is refused too: its statements cannot be checked;
- an **access-policy statement** names the **new name**: it admits nothing while no table has that name, and a table
  renamed into it would start being granted by it. A table *created* under that name is not a rename and is not refused.

The message names each definition (a statement by its holder). Drop or redefine each, rename the table, then re-create them by the new
name. Table names match exactly: a definition naming the table in another case names another table. Before, the rename went through:
the query's maintenance and every named call kept the old name, and a statement granted the table under a name nothing had any more —
and granted it again to a table created later under that name.

A `newName` that is a table's, or a materialized query's — one being created included, before its result table exists — is
`409 TABLE_EXISTS` (the query's name was not checked, so a table renamed into a query's create was taken for
the query's result).

**Request:**

```json
{
  "database": "mydb",
  "newName": "orders_archive"
}
```

**Response:** `200 OK` with table detail

#### `PUT /api/databases/{db}/tables/{name}/options`

Change a table's options: its `culture` and its `schemaEvolution`. Needs `manage` on the database; a database whose declaration names a `schema`
answers `409 DECLARED_IN_CONFIGURATION`. A security member is `400 REQUEST_MEMBER_UNKNOWN` (a table carries no security).

**Request:**

```json
{ "database": "mydb", "schemaEvolution": "inferred" }
```

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| `database` | string | Yes | Database name; must match the path. |
| `culture` | string \| null | No | IETF culture tag; `null` clears it; omitted leaves it. |
| `schemaEvolution` | string | No | The table's new setting — `declarative`, `inferred` or `open` (anything else is `400 INVALID_REQUEST`); omitted leaves it. |

**On a `declarative` table the setting, sent alone, is the one change this route takes** — it releases the table. Any other member beside it, or no
`schemaEvolution` at all, is `409 SCHEMA_EVOLUTION_FORBIDDEN`, and nothing is applied. Leaving `declarative` is therefore an explicit, privileged act of a principal that holds `manage`,
never the side effect of a client; a `schema apply` that names the table sets it back (the plan lists `schemaEvolution: inferred → declarative`). The change is logged and
replicated. It is also how a table created by `POST …/tables` without a setting (so `declarative`, in a database that names no other default) is made alterable over HTTP.

**Response:** `200 OK` with the table detail, `schemaEvolution` included.

#### `PUT /api/databases/{db}/tables/{name}/policy`

Update table storage policy and per-table residency. Works on **any** table, including a
materialized query's result table (whose name is the query's name). The one limit (**BL-1177, 0.7.1**): on a table schema apply
created, or on any `declarative` table, a request that **changes** `storageTemperature` or `retention` is refused `409 SCHEMA_EVOLUTION_FORBIDDEN` (it was `400 DECLARATIVE_SCHEMA_DDL_FORBIDDEN`), because the
schema file owns both. Restate them and change only the residency fields, or change them in the file.

**Request:**

```json
{
  "database": "mydb",
  "storageTemperature": "Auto",
  "memoryRowCap": 50000,
  "memoryFilter": "{\"and\":[{\"column\":\"status\",\"op\":\"eq\",\"value\":\"open\"}]}",
  "hotOnlyBackstop": "RefuseWrites",
  "residency": {
    "hot": { "pin": 67108864, "floor": "5%", "ceiling": 536870912, "priority": 10 },
    "keyMap": { "pin": "all" }
  }
}
```

| Field | Type | Description |
|---|---|---|
| `database` | string | Required. |
| `storageTemperature` | string? | `Auto`, `HotOnly` or `ColdPreferred`. Omitted = unchanged when the body sets any other policy member (see below). |
| `retention` | object? | (**Horizon, 0.5.0**) `{ "keep": "30d" }`: declares or changes the table's [retention](../guides/retention.md). Omitted = unchanged. A body that sets only `retention` may leave `storageTemperature` out (the temperature is kept). Once declared, retention **cannot be removed**: an omitted or `null` `retention` leaves it as it is (only the embedded `SetTablePolicyAsync` refuses a policy without it); a longer `keep` leaves the horizon where it is. Refused (`400`) on a table whose first cluster column is not a `Timestamp` or `Date`, on a table a windowed query completes from, and on a table a query reads that does not group by the retention column (BL-1060). |
| `memoryRowCap` | integer? | Cap on resident (hot) rows for this table. |
| `residency` | object? | (**MemExact, next train**) The table's residency declared per tier — `hot` (its hot segments), `keyMap` (its cold key map), `keyCache` (its write path's key cache), `writeBuffer` (its rows not yet flushed: `pin`, `ceiling`) — each `{ "pin", "floor", "ceiling", "priority" }`, and `table` (the whole table: `pin`); see [Residency per tier](#residency-per-tier) below. A tier given replaces that tier's declaration, `{}` clears it, a tier not given is unchanged. |
| `memoryFilter` | string? | JSON predicate naming which rows are preferred-hot. Operators: `eq`, `ne`, `lt`, `lte`, `gt`, `gte`. Affects demotion *ordering* only: a segment whose statistics rule out every row for the filter is demoted first. (**ColumnarRead S14, 0.3.0**: the server now applies it; before, the preference only ever took effect in the engine's tests.) |
| `hotOnlyBackstop` | string? | What happens when honouring a `HotOnly` pin would breach the ceiling: `RefuseWrites` (default) or `DemoteAnyway`. |
| `memoryIntent` | string? | The in-memory representation intent: `Auto` (default — the engine keeps a mutation-heavy table's write buffer mutable and seals an append-mostly one), `Mutable` (never sealed to immutable hot segments) or `Immutable` (sealed eagerly), any case. |
| `sealRows` | integer? | The write-buffer row count at which an append-mostly table is sealed to an immutable hot segment (default `2000`). `0` returns it to the default. |
| `sealBytes` | integer? | The write-buffer size in bytes at which it is sealed, checked before `sealRows` (default `1048576`). `0` returns it to the default. |

A member the body does not have is `400 REQUEST_MEMBER_UNKNOWN`, naming it — **`targetMemoryBytes` among them** (**MemExact, next train**: the per-table hot-byte target is removed, with no alias; its two meanings, an `Auto` table's demotion target and a `HotOnly` table's own budget, are `residency.hot.ceiling`). To keep every row of a table resident, set `storageTemperature: "HotOnly"`; to guarantee a number of bytes, declare a pin.

**A request that changes only a residency member may leave `storageTemperature` out** (it was `400 INVALID_REQUEST`, S08's finding). A body that sets `memoryRowCap`, `residency`, `memoryFilter` or `hotOnlyBackstop` without `storageTemperature` keeps the table's temperature, as a body that sets `retention`, `sealRows`, `sealBytes` or `memoryIntent` does; on a table schema apply created it is served, since the temperature the file owns is not changed. A body that sets no member at all still needs `storageTemperature` (`400 INVALID_REQUEST`, `Invalid storageTemperature ''. Valid values: Auto, HotOnly, ColdPreferred.`).

A body that sets `sealRows`, `sealBytes` or `memoryIntent` may leave `storageTemperature` out, as
one that sets only `retention` may. The three take effect at once — the running server seals by the new thresholds from the next
check, not from the next start — and are not owned by a schema file (BL-1177's limit does not cover them). A table an upsert write
stream feeds stays mutable while it does, whatever the thresholds; an explicit `memoryIntent` replaces that. A negative threshold or an
intent that is not one of the three names is `400 INVALID_REQUEST`.

⚠️ **Sentinel convention — omitted is not the same as cleared.** `null` / omitted means *leave
unchanged*. `0` **clears** a `memoryRowCap`; `""` clears a `memoryFilter`; `{}` clears a `residency` tier. A
`0` or negative value is rejected as a *setting* (`400`) precisely so it can be a safe clear
sentinel.

<a id="residency-per-tier"></a>
**Residency per tier** (**MemExact, next train**; ADR 0083 `D-2`, `D-5`). Each table is an account of its own in the server's memory
tree, and each of its tiers an account under it (`pool/<database>/table.<id>`, and `…/table.<id>/hot`, `…/key-map`, `…/key-cache`,
`…/write-buffer`), so the table's bytes and each tier's are exact, and a declaration acts on that account. (A flush that seals cold
builds its segment on `…/table.<id>/flush`, which is no tier and takes no declaration: under the table and its pin, outside the write
buffer's ceiling and pin.)

A branch's own accounts are under `pool/<database>/branch.<name>`: every table's `hot` tier (its copy of the database's hot segments and its
own flushes), and every tier of a table the branch created, or inherited and the database has since dropped. No residency declaration applies
there, and the database's budget bounds them: a branch flush the database has no room for seals cold, and nothing releases a branch's hot
segments before its close, its drop or its table's drop. A branch's inherited tables' write buffer, key map and key cache share the database's
`table.<id>` (**MemExact, next train**).

| Member | Form | What it does |
|---|---|---|
| `pin` | `"all"` or a number of bytes | **Bytes**: a reservation — the tier account's minimum, charged against the database at once, which nothing else may take; the broker's release never takes the tier below it. **Admitted or refused at the declaration**, the policy as a whole: what a change gives up counts as given up (a pin moved from one tier to another needs room for the move, not for both), and a refused change keeps every pin as it was. A pin that does not fit beside every other pin and reserve is `409 RESIDENCY_PIN_REFUSED`, naming the table, the tier, the bytes asked, the binding account, its charge and its limit, and nothing is written (a create: the table is not created). **`"all"`**: nothing the tier holds is released or demoted (a hot tier's segments are pinned as a `HotOnly` table's are; unlike `HotOnly`, it does not load what is on disk), not even under the `HotOnly` backstop. At the next open, on a replica with less memory, or when a change is replayed from the log (a point-in-time restore), a pin that no longer fits is not held and shows `refused` on the accounts endpoint — never forced over the room, and never a failed replay; it is asked again whenever room comes back (a table dropped, a pin lowered, the budget raised). |
| `floor` | a number of bytes or `"<n>%"` of the database's budget | The broker releases this tier below its floor only after **every** tier's bytes above its floor in the same cost class are gone. A floor is not a pin: the second pass reaches it. |
| `ceiling` | a number of bytes or `"<n>%"` | The tier account's **limit**: its next page past it is refused where the tier already handles a refusal — a hot flush seals the segment cold (`Auto`; on a `HotOnly` table it is not a limit but the table's own write budget: its writes meet its `hotOnlyBackstop` when its hot bytes reach it), a key-map partition is a miss the segment probe answers, a key cache does not cache (a committed row's entry is still taken — at its write, and when an open, a point-in-time restore or a replica puts the row back, so a table buffered past its ceiling still opens). On the hot tier it is also the maintenance sweep's demotion target. |
| `priority` | an integer (default `0`) | The order inside a release cost class: lower first, then the oldest. |

A percentage is of the database's memory budget, resolved when declared, at open and when the budget moves. A `pin` is not a percentage;
`floor` and `ceiling` are not `"all"`; a floor above its ceiling, a pin above its ceiling, and `pin: "all"` with a ceiling are `400`; a
`ColdPreferred` table declares no `hot` tier (`400`).

Two declarations are not a released tier's, and take fewer members:

| Declaration | Members | What it does |
|---|---|---|
| `writeBuffer` | `pin` (bytes), `ceiling` (bytes or `"<n>%"`) | The rows not yet flushed. **`pin`**: room reserved for them, admitted or refused at the declaration like any pin; a write to the table is admitted into that room first, so it is not refused or kept waiting for memory while its rows fit there, even when the database is otherwise full. **`ceiling`**: where the table's flush starts, on the buffer's exact bytes — whatever its seal thresholds and `memoryIntent` say (a `Mutable` table's too), one flush batch a maintenance cycle until the buffer is back under it. It refuses no write: a write past it is paced by the flush debt as every write is. The write buffer is emptied by its flush, which is what makes its rows durable in segments, never released by the broker, so `pin: "all"`, `floor` and `priority` are `400`. |
| `table` | `pin` (bytes) | The whole table: the table's account's minimum, kept across all its tiers — the broker's release of its hot tier, key map or key cache never takes the table's pages below it, its write buffer's pages counted in, and neither does the maintenance sweep's demotion (**MemExact, next train**: the sweep kept only the hot tier's own pin, so an `Auto` table was demoted below its table pin). Pages a release already let go but a read still open holds (a demoted segment a long scan still sees) are on their way out: they are not released again and do not count toward the pin. Admitted or refused (`409 RESIDENCY_PIN_REFUSED`) like any pin; a tier's own pin sits inside it. `pin: "all"`, a percentage, `floor`, `ceiling` and `priority` are `400`: declare them on the tiers. |

A [materialized query](../guides/materialized.md)'s residency is its result table's: declare it here, on the result's
name; a rebuild carries it (the build table reserves nothing of its own: the result's pin is held by the generation readers see, and by the new one once the old has gone). [`GET /api/server/memory/accounts`](#get-apiservermemoryaccounts-memexact-next-train) explains each table's tiers.

⚠️ **`memoryRowCap` and `memoryFilter` are enforced on `Auto` tables only.** On
a `HotOnly` or `ColdPreferred` table they validate and persist, and the maintenance sweep ignores
them — so a row cap set on a pinned table does nothing and reports no error. This catches people most
often on materialized query result tables, where the temperature was declared on the query rather
than here: see [Hot/Cold Storage](../guides/hot-cold.md#mq-result-tables).

🔎 **Enforcement is a convergence target reached by a periodic sweep, not an instantaneous ceiling**
— a burst can exceed the target between sweeps. The process ceiling is the hard one.

(**Horizon, 0.5.0**) The policy detail carries `retention` and `horizon` (the instant, UTC, below which the table's rows are
gone) when the table has retention; both are omitted otherwise. It always carries `memoryIntent`,
`sealRows` and `sealBytes` — here, on `GET …/tables/{name}` and on the stats routes.

**Response:** `200 OK` with policy detail

#### `POST /api/databases/{db}/tables/{name}/columns`

Add a column to a table.

**Request:**

```json
{
  "database": "mydb",
  "name": "total",
  "type": "Double"
}
```

`"precision"` / `"scale"` beside `"type": "Decimal"` add a `Decimal(p,s)` column, as on create (**ColumnarCore S13,
0.2.0**); (**LoadSpeed S13, 0.4.0**) they are required, and a `Decimal` without them is refused `400` as on create. A
column cannot be changed to or from `Decimal(p,s)`, or to another precision or scale (`Decimal(18,s)` to `Decimal(38,s)` included): add a new column and copy. A `Decimal(p > 18, s)` column is never a key: it is refused as on create.

(**ADR 0072, 0.14.0**) `"type": "Expression"` with `"drives": "<column>"` adds an [Expression column](#post-apidatabasesdbtables), by the
same rules as on create. No column becomes or stops being an Expression column, and an Expression column does not change what it drives:
add a new one and drop the old. Dropping an Expression column leaves its driven column's values as inputs; a driven column cannot be
dropped while it is driven. Adding an Expression column to a source table of a materialized query whose result a formula reads (any table on the query's chain,
its upstream queries' sources included) is
`409 FORMULA_TABLE_REFERENCED`, naming those formula cells: a formula may not read a query over a formula table (the dependency cannot be
followed through the query), so the table may not become one under such a reader. The same holds for a schema document's added Expression
column (a failed entry) and a branch merge.

(**Freeze-1, next train**) `Vector` and `MdVector` are no types: a column of either type is `400 INVALID_REQUEST`, nothing changed (it was `400 VECTOR_COLUMN_UNSUPPORTED`, a code nothing sends now).

(**Freeze-1, next train**) An added `Float32[]` column may carry a `vector` declaration, `{ "database": "markets", "name": "embedding",
"type": "Float32[]", "vector": { "dimensions": 768, "metric": "cosine" } }`, as at a [table's create](#post-apidatabasesdbtables) and
refused as there (`400 INVALID_REQUEST`, nothing added); the response's column carries it. It is fixed from then on: a declared column's
type cannot be changed (`PATCH …/columns/{column}` is refused), and a schema document that declares another is a warning, never applied.

**No two columns of a table are equal without case.** A write matches column names without case, and so does
an access-policy statement's `where`, so a second column `region` beside `Region` would be the same column to them and another to the
catalog. A name the table holds in any case is refused `409 COLUMN_EXISTS`, the message naming the spelling it holds:
`Column 'region' already exists in table 'orders' as 'Region': column names are unique without regard to case.` A data directory whose
catalog holds such a pair (made before this rule) is refused at open, naming the table and both columns.

**Response:** `201 Created` with column detail

#### `PATCH /api/databases/{db}/tables/{name}/columns/{columnName}`

Alter a column: `type`, `nullable`, `autoIncrement`, `references`, and/or `newName` (rename) — at least one, or `400`. The
`encoder` field is gone (**BL-768, 0.3.0**): it changed nothing since columns choose an encoding per vector, and a
request carrying only `encoder` is now refused as having nothing to alter. The example renames a column.

(**BL-1199, 0.9.0**) A partition-key column is not renamed: `newName` on one is refused `400 PARTITION_KEY_FIXED`, before
any other field of the request is applied (it was renamed; on a composite key a rename to or from `tenant_id` changed which column,
and which JWT claim, partition-level security filters on).

A rename (`newName`), a change of `nullable` and (**MemExact, next train**) a change of `type`, `autoIncrement` turned on and a
`references` set (which holds the referenced table's writes out too) hold the table's writes out while they switch: the
request waits for the writes already in flight on the table, and a write that arrives meanwhile waits for the change or is refused
`409 WRITE_CONFLICT` (nothing applied; retry it — the retry reads the table as it is now). If the writes in flight have not finished
within 60 s (on each table, for a `references`), the alter is refused `409 WRITE_CONFLICT` and nothing is changed; retry it. (**MemExact, next train**) Before, a write
in flight across a `type` change failed half-done or with `500`; one across a `references` landed a row whose parent did not exist (or a
delete of a parent left its children without one) under a reference whose check had passed; and one across `autoIncrement` stored an
id the counter later gave out again — two rows of one key. A column of a materialized query's result
table keeps its name and nullability: `newName` or `nullable` on one is refused `400 INVALID_REQUEST` naming the query (its
definition names the column; change the query instead). Before, a rename did not reach the rows still in the table's write buffer
until the server restarted: an update or upsert of those rows stored `0` (or `null`) in the renamed column, an update or delete
filtered on the new name matched none of them, a `unique` column admitted a duplicate of one, and change events carried the old name.
On 0.17.x and earlier, restart the server after a rename, before writing to the table.

A rename changes every place the table's definition names the column, in the same change: a
derived column's expression, the table's `checks`, its transforms' `when`, an edge table's `srcColumn`, `dstColumn` and `edgeLabel` column, and
every column's `references` (in any table, this one included) whose `targetTable` is this table's exact name. A name there is renamed when it reads the
renamed column — the exact spelling, or else the one column whose name matches it without regard to case. Still refused: renaming a
column a formula reads (`409 FORMULA_TABLE_REFERENCED`), and one a materialized query, a named query or mutation or an
access-policy statement reads (`409 COLUMN_RENAME_REFERENCED`, below): those definitions are stored outside the catalog and are
not rewritten. The table's memory filter (`policy.residency.memoryFilter`) is rewritten with the others.
Before, the rename changed the one column: a derived column computed from a missing value (a `case when` on it took its `else`), a
check on it passed every row, a transform's `when` on it matched none, a foreign key to it refused every child row and no longer
refused deleting a parent row a child named, and an edge table whose endpoint or label column was renamed refused every edge insert
and, after a crash, read its buffered edges' endpoint as `0`. On 0.17.x and earlier, do not rename such a column; if you did, check
the rows written since.

A column a stored definition reads is not renamed: `newName` is refused
`409 COLUMN_RENAME_REFERENCED`, before any other field of the request is applied, while

- a **materialized query** over the table names the column — its `where`, its `select`, its `group`, an aggregate's input or order, the
  order or tie-break of a `pick`, its window. A query written with no `select` is stored with its list of columns,
  so it names each column it carries, and a column added after the query was created is renamed freely;
- a **named query** that reads the table (as its table or a join's) or a **named mutation** of the table names the column;
- an **access-policy statement** whose `where` reads the column — or reads the **new name** — and whose
  resource reaches the table (`*`, `<db>/*`, `<db>/table/<name or *>`, or a query or mutation of the database) — a role's, a
  principal's, a limited key's (one that has not expired or been revoked) or the signup setting's,
  in the auth database that governs the database and (**Freeze-1, next train**) the server auth database's, whose statements reach every database. Names are compared without case: a `where` spelled `region` reads a column named
  `Region`, and renaming another column to a name the table lacks that a statement reads would make the statement read that column
  instead, so it is refused. (Renaming another column to `region` beside `Region` is refused first, `409 COLUMN_EXISTS`: column names
  are unique without case.) If that auth database exists and is not open, the rename is refused too: its
  statements cannot be checked.

The message names each definition (a statement by its holder, never its `where` values). A rename rewrites the table's own definitions
in the catalog — derived expressions, checks, transforms, references — but not these: drop or redefine
each, rename the column, then re-create them by the new name. Before, the rename went through: a `filter` query over the renamed column
answered an **empty** result and reported itself current, a query selecting it (or holding the whole row) went to `Error`, every call of
a named query or mutation naming it failed `COLUMN_NOT_FOUND`, and a statement on it granted no row of the table.

(**Freeze-1, next train**) A statement written while a column or table rename runs is ordered against it: the rename holds the auth
database's writes of roles, principals, keys and the signup setting from its check of the statements to its change of the name, so a
statement is either written first — and the rename is refused, naming it — or written after the new name is in place, and a role's,
principal's or signup setting's write of a statement on the table by name then answers the `AUTH_STATEMENT_COLUMN_UNKNOWN` warning
for the old column name. Such a write waits for the rename's check and its change of the name. Before, a statement written in that
window named a column the table no longer had, with no warning, and granted no row of the table. A column drop is ordered the same way.

A `type` change that converts values (a Tier 2 change, such as `String` to `Int32`) is refused before anything changes when a **live** value does not convert, or a null sits in a `NOT NULL` column — *Column 'w' on table 't' cannot change from String to Int32: the value 'xyz' (hot segment 3, row 2) does not convert. Every live value converts or the change is refused; nothing was changed.* A deleted row's old value does not count. While a coalesce or a tier move of the table runs past 60 s the change is refused `409 WRITE_CONFLICT` and can be sent again. (**MqConverge, next train**) A `type` change of a **primary-key column** also waits for the table's writes and flush in flight, up to 60 s each, and is refused the same way; and a write that read any column's old type before the change is refused `409 WRITE_CONFLICT` (nothing applied; retry it). See [Schema: column type changes](../guides/schema.md#schemadiffresultwarnings--unsupported-modifications).

**Request:**

```json
{
  "database": "mydb",
  "newName": "total_amount"
}
```

**Response:** `200 OK` with column detail

#### `PUT /api/databases/{db}/tables/{name}/columns:order`

(**StudioControl S15**; the route is older) Reorder a table's columns: the order `GET …/tables/{name}` lists and `SELECT *` returns.
Needs `manage` on the database. Like every table and column DDL it is refused `400 DECLARATIVE_SCHEMA_DDL_FORBIDDEN` on a table schema
apply created, and refused on a node that does not accept writes.

**Request:**

```json
{
  "database": "mydb",
  "columns": ["id", "customer_id", "total", "created_at"]
}
```

| Field | Type | Description |
|---|---|---|
| `database` | string | Required; must be the database in the path. |
| `columns` | string[] | Required, non-empty: **every** column of the table, once each, in the new order. |

**Response:** `204 No Content`.

| Status | Code | Condition |
|---|---|---|
| `400` | `MISSING_DATABASE` | `database` is missing from the body |
| `400` | `INVALID_REQUEST` | `database` differs from the path; `columns` missing or empty; a name that is not a column of the table, a name twice, or a list that omits a column (the message says which) |
| `400` | `DECLARATIVE_SCHEMA_DDL_FORBIDDEN` | The table was created by schema apply |
| `404` | `TABLE_NOT_FOUND` | The table does not exist |
| `503` | `MEMORY_BUDGET_EXCEEDED`, `WAL_CAPACITY_EXCEEDED` | A capacity refusal; retry as the answer says |

#### `DELETE /api/databases/{db}/tables/{name}/columns/{columnName}`

Drop a column. Refused `409 SCHEMA_EVOLUTION_FORBIDDEN` on a `declarative` table (it was `400 DECLARATIVE_SCHEMA_DDL_FORBIDDEN` on a table schema apply created, **BL-1177, 0.7.1**).
No client issues this DELETE by itself: the C# client's reconcile, which issued it for each non-key column a row type omitted, is deleted.

(**BL-1178, 0.9.0**) Dropping the last column is `400 INVALID_REQUEST`. The message names the table and the column
(`Dropping column 'n' would leave table 't' with no columns.`), and the column stays. A primary key is dropped when another
column remains (`204`). A partition-key column stays `400 PARTITION_KEY_FIXED`, including when it is the only column.

(**MqConverge, next train**) **Dropping one column of a composite primary key changes the key to the rest.** When two rows share that rest, the drop is
refused `409 SCHEMA_PK_DUPLICATES` and nothing is changed: delete or update all but one row of each repeated key, or change the primary key,
then drop the column again. Like any primary-key change it waits for the table's writes and flush in flight, up to 60 s each, and is
`409 WRITE_CONFLICT`, nothing changed, when they do not finish; retry it. Dropping the key's only column leaves the table without a key, as
before. Before, the drop was made whatever the rows held: a table with cold segments then admitted an existing key again and could miss rows
in a read by key. A table this happened to keeps its repeated keys: look for them, and delete or update all but one row of each.

(**BL-1199, 0.9.0**) A partition-key column is not dropped: refused `400 PARTITION_KEY_FIXED` (it was dropped, leaving the
table's stored partitions keyed by a column it no longer had). Drop and re-create the table to change its key. (**Freeze-1, next train**) A
column that an access-policy statement's `where` reads is not dropped either: `409 COLUMN_DROP_REFERENCED`, naming the statement's holder (see below).
Before, the drop went through and the statement admitted no row of the table, silently.

**A column a materialized query uses is not dropped**: `409 COLUMN_DROP_REFERENCED`, the message naming each query and why, and nothing changed. (**Freeze-1, next train**) Nor is a column that an **access-policy statement** reads: a statement whose `where` reads the column (names are compared without case) and whose resource reaches the table (`*`, `<db>/*`, `<db>/table/<name or *>`, or a query or mutation of the database) — a role's, a principal's, a limited key's (one that has not expired or been revoked), the signup setting's or a `signup.oidc` entry's, in the auth database that governs the database and in the server auth database, whose statements reach every database — refuses the drop, the message naming the statement's holder (and the server auth database when the statement is there) and never a `where` value. If such an auth database exists and is not open, the drop is refused too: its statements cannot be checked. Edit or remove the statement, then drop the column; a primary-key column is refused before the key is changed. The drop holds the auth database's statement writes from its check to its change, as a rename does (below), so a statement written meanwhile either is seen by the check or is written after the column is gone and answers the `AUTH_STATEMENT_COLUMN_UNKNOWN` warning. A schema apply's drop of such a column is the drop's `Failed` entry, and its dry run says so. A [declared](../guides/declaration.md) schema file is applied at start **before** the declared access section; when the declaration has an access section, a drop that only such statements refuse waits for it and is applied once more after it has converged, so a declaration that drops the column and, in the same change, edits or removes the declared statement that reads it converges in **one** start. A statement the declaration does not manage (a runtime role, a limited key), or one it leaves reading the column, still refuses the start at that second pass (`SCHEMA_CHANGE_REFUSED`, naming the statement); a drop a materialized query refuses refuses the start at once, before the access section. A reload and `aouda plan --server` judge such a drop the same way, against the statements as the declaration's access section leaves them; a reload never drops a column itself (`SCHEMA_DESTRUCTIVE_REFUSED`). A column a result only carries **is** dropped, and the result loses it: its column list is rewritten without the column (so are the lists of results built on it) and it is rebuilt, answering `409 MATERIALIZED_QUERY_RESULT_SCHEMA_STALE` until the rebuild publishes. See [the result's columns](#create-body-a-query-spec).

**Response:** `204 No Content`

---

### Data Mutation Endpoints

#### Column arrays: the write body

(**Lead S12, 0.6.0; breaking**) **Every JSON write body sends its rows as column arrays** — the shape a query result already
has. It is read the same way on every surface: `POST …/tables/{name}/rows`, a bulk-load [`:append`](#post-jobidappend) sent as JSON,
a WebSocket [`stream_rows`](#stream_rows), a [branch insert](#post-apidatabasesdbbranchesnameinsert), a named mutation's
[`batchParam`](#named-mutations) argument, and the [schema seed](#schema-seed) (`aouda.seed.json` too). Each surface keeps its own
fields beside these three:

```json
{
  "columns": ["id", "ts", "price"],
  "data": [
    [1, 2, null],
    ["2026-10-18T09:00:00Z", "2026-10-18T09:00:01Z", "2026-10-18T09:00:02Z"],
    [1.5, 2.5, 3.5]
  ],
  "absent": { "id": [2] }
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `columns` | string[] | Yes | The column names: distinct, non-empty. |
| `data` | array[] | Yes | **One array per column**, in the order of `columns`, all the same length — that length is the row count. Row *i* is index *i* of every array. |
| `absent` | object? | No | Per column, the row indexes whose cell is **not given**: `{"<column>": [rowIndex, …]}`. The `data` slot of an absent cell must be `null`. |

**Absent is not null.** An absent cell is what a key left out of a row object used to be: an absent `autoIncrement` cell is
generated, and an absent column that has a default takes its default. An explicit `null` is a null — an `autoIncrement` cell sent as `null` is not generated. In the example,
rows 0 and 1 give their ids and row 2's is generated. A column absent in **every** row can simply be left out of `columns`; `absent`
is only needed when some rows give a column and others do not. **A bulk-load `:append` applies defaults
too**, for a JSON body as for a frame and at either `validation` level: an absent cell takes its column's default, and an absent
`autoIncrement` cell is generated. Until then a bulk load stored an absent cell as null (a NOT NULL column: the type's default, `""`
or `0`).

**Values** are read as before: an integer is an integer, a fraction keeps the scale it is written with, a string is a string, and an
array (a vector, an array column's value) is converted the way the column's type takes it. A value is judged exactly as the same
cell sent in a [column-batch frame](#the-column-batch-frame-acb2) — the same conversions, the same errors.

**One rule per value, on every write surface** — `POST …/rows`, a branch insert, the
`set` of `PATCH …/rows` and `rows/batch`, `stream_rows`, `:append`, a named mutation's parameter, literal and `batchParam` rows, a
seed, and the embedded engine:

- **A number written to a `String` column is stored as its text as sent**: `2.50` is `"2.50"`, `1E+17` is `"1E+17"`, and `1`
  beside `2.5` in one column is `"1"`. Until then the text was rebuilt from the number's value (`"1.0"`, `"100000000000000000"`,
  `"2.5"`, depending on the surface). A seed keeps refusing a number for a `String` column (*"expected string for type String, got
  number"*).
- **A JSON array or object written to a scalar column is refused** — a `String` column included; an array column and a vector take
  an array. It is `400 INVALID_REQUEST` naming the column (and the row, where the body has rows): *"Column 'note': a JSON array is
  not a String value — send text as a JSON string (an array goes in an array column)."*; on a named mutation it is
  `400 NAMED_QUERY_BIND_FAILED` naming the parameter (*"Parameter 'v' expected a scalar value for its String column, got Array
  …"*); on `stream_rows`, an `error` naming the row and the column. Until then a `String` column stored the value's JSON text or a
  type name (`System.Collections.Generic.List`1[System.Object]`), and `PATCH` of an array into a number column answered
  `500 INTERNAL_ERROR`. A read follows the same rule: a `literal` that is an array or an object is never a value
  (`400 INVALID_REQUEST` at the `literal`'s `value`), whatever it is compared with; `in` / `nin` take their list as arguments — see
  [Where Clause](#where-clause).
- **A scalar `-0` is stored as `0`** in a `Double` and a `Float32` column, whatever carried it: a JSON body always stored `0`; a
  frame's cell, a named mutation's parameter, literal or `setExpr`, a seed and the embedded engine kept the sign. An
  [array column](../guides/array-columns.md)'s element keeps its `-0`.
- **A numeric string written to an integer column stays accepted** (`"0012"` is `12`), except for a named mutation's integer
  parameter, which refuses a string (*"Parameter 'id' expected integer, got String"*).

(**BL-035, 0.9.0**) **An [array column](../guides/array-columns.md)'s slot holds one JSON array per row** (the data is nested
twice), `null` for a null cell, `[]` for an empty one, and a `Byte[]` cell is a base64 string. Numbers are read from their text
(`-0` is kept; a `Float32` is rounded to a float once); an `Int32[]` / `Int64[]` element is an integral number in any notation
(`2.0`, `1e3`), never a fraction or a string; NaN, ±Infinity and the strings `"NaN"` / `"Infinity"` are refused, and so are a null
element, a nested array and a number out of the type's range. At most 65,536 elements and 1,048,576 bytes of elements a value. A
bad value is `400 INVALID_REQUEST` naming the column (`Column 'D': Element 0 of the Double[] value is NaN; …`), or on a named
mutation `NAMED_QUERY_BIND_FAILED` naming the parameter:

```json
{
  "database": "acdocs",
  "columns": ["Id", "D", "B", "S"],
  "data": [
    [100, 101],
    [[1.5, 2.5], null],
    ["AQID", ""],
    [["x", "y"], []]
  ]
}
```

**Refused (`400`, nothing written):** `columns` and `data` that do not match (a different number of arrays, arrays of different
lengths, a name given twice), an `absent` that names a column `columns` does not, a row past the body, a row twice, or a cell whose
`data` slot is not `null`. The message names the column and the row. **A body that still carries `rows`** — row objects, the shape
every write surface took up to this train — is refused **`400 ROW_OBJECTS_UNSUPPORTED`**, naming the shape to send. There is no
fallback: upgrade the client. The SDKs' insert helpers keep taking rows and pivot them for you — `Aouda.Client` from this train,
`@aouda/client` from **Lead S14** (the same train).

To turn row objects into this shape: collect every key any row has as `columns` (in first-seen order), give each column an array
with one slot per row, and put a row's value in its slot — or, when that row has no such key, `null` in the slot and the row's index
in `absent[column]`.

#### `POST /api/databases/{db}/tables/{name}/rows`

Insert one or more rows into a table.

**Request Body** (**Lead S12, 0.6.0**: [column arrays](#column-arrays-the-write-body); it was `"rows": [{…}]`, now refused
`400 ROW_OBJECTS_UNSUPPORTED`):

```json
{
  "database": "mydb",
  "table": "orders",
  "columns": ["status", "price"],
  "data": [["pending", "shipped"], [100.50, 200.00]],
  "writeConcern": "majority",
  "identityInsert": false
}
```

The `id` column (an `autoIncrement` key) is left out of `columns`, so both rows' ids are generated.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `database` | string | Yes (v2) | Database name; must match URL path `{db}` |
| `table` | string | Yes | Table name (should match URL path `{name}`) |
| `columns` | string[] | Yes | (**Lead S12, 0.6.0**) The column names. See [column arrays](#column-arrays-the-write-body). |
| `data` | array[] | Yes | (**Lead S12, 0.6.0**) One array of values per column, all the same length. |
| `absent` | object? | No | (**Lead S12, 0.6.0**) Per column, the rows whose cell is not given (not null). |
| `writeConcern` | string? | No | Write-concern override for this request. Allowed: `"one"`, `"majority"`, `"all"`. Null/omitted = use table/database default. On a replica-set member, `majority` waits until ⌊N/2⌋ + 1 of the set's voting members (`Members`, the arbiter included), counted among the data-bearing ones and the primary included, hold the write durably in their logs — a number fixed by the configuration, never by which replicas are connected; `all` waits for every data-bearing member. A standalone server waits for nothing (`writeConcernStatus` is null). On a database at durability `os`, `majority` and `all` are refused `400 WRITE_CONCERN_UNSUPPORTED_FOR_DURABILITY` before anything is written (an `os` member's writes are durable in the page cache only, so no majority holds them through a power loss); `one` is accepted. |
| `shape` | object? | No | `{ "<column>": "<type>" }`: the type of each column this insert **adds** to an `inferred` or `open` table, spelled as a column definition spells it (`"Int64"`, `"Timestamp"`, `"Decimal(18,4)"`; an array, vector or `Expression` type is `400`). A column the insert names that the table lacks and this does not name is typed by its values. An entry for a column the table has, of another type, is `400 INVALID_REQUEST` (a type mismatch). A column-batch frame has no `shape`: its columns take the frame's kinds. See [Writes add columns](../guides/schema.md#writes-add-columns). |
| `identityInsert` | bool? | No | When `true`, enable **identity-insert** for this request (SQL Server `IDENTITY_INSERT` / Bond `isAutoIncrementDisabled: true`). Every `autoIncrement` column must be given (not absent) and non-null on every row; values (including literal `0`) are stored as-is with **no** ID allocation; after a **successful** insert the runtime counter advances to `max(inserted)` per autoIncrement column so subsequent normal inserts do not collide. Null/`false` = default behavior: `0` means auto-generate and `generatedValues` returns the allocated id; **omitting** the column (leaving it out of `columns`, or listing the row in `absent`) means the same as `0`. An explicit non-zero id without the flag is stored, and the counter moves past it before the insert commits, so a later generated id cannot repeat it (**ColumnarMerge S02, 0.2.0**) — as a JSON integer, a numeric string (`"300"`) or an integral number (`5.0`, `1e2`) alike, each stored as that integer (**BL-703, 0.2.0**; a string id used to be stored without moving the counter, and a fractional form failed with a `500`). |

**Response:** `200 OK`

```json
{
  "rowsInserted": 2,
  "executionMs": 5,
  "generatedValues": {
    "columns": ["id"],
    "data": [[42, 43]]
  },
  "writeConcernStatus": {
    "requested": "majority",
    "achieved": "majority",
    "acksReceived": 2,
    "acksRequired": 2,
    "wasDegraded": false
  }
}
```

| Field | Type | Description |
|-------|------|-------------|
| `rowsInserted` | number | Number of rows successfully inserted |
| `executionMs` | number | Server-side execution time in milliseconds |
| `generatedValues` | object? | Generated values for auto-increment columns, as column arrays (**Lead S12, 0.6.0; breaking**: it was an object keyed by row index, `{"0": {"id": 42}}`): `columns` names the generated columns and `data` holds one array per column with **one cell per request row** — the value generated for that row, or `null` where the row gave its own value. Row *i* of the request is index *i*. Only present when the server allocated IDs — so not under `identityInsert: true`, where client-supplied values are stored as-is. (**BL-2198, next train**) A generated id is unique for the table's life: the server never returns it again, also after a restart and when the row that held it was deleted, truncated, expired below a retention horizon or stored only as a `tee`'s copy; ids may have gaps (ids are reserved in blocks of 1,000, so a crash can skip up to one block; a clean restart does not) ([Schema — counter recovery](../guides/schema.md#scenario-5-enable-autoincrement-on-an-existing-integer-column)). (**next train**) On a table whose `route` sends the rows to several targets, each request row carries the value **its own target** generated, and `columns` is every generated column of those targets (a row's cell is `null` in a column its target does not have); before, only the last target's values came back, placed by that target's own row positions ([Insert transforms](../guides/insert-transforms.md#route-and-tee)). |
| `writeConcernStatus` | object? | Write-concern acknowledgement details. Null when `writeConcern` is `"one"` (no replication wait). See `WriteConcernStatus` below. |
| `expiredRows` | number? | (**Horizon, 0.5.0**) Rows of the request accepted and left out because their time lay below the table's [retention](../guides/retention.md) horizon, or was an explicit `null` in a nullable time column — never stored, never returned, not in `rowsInserted`. A row that omits the column is not counted (it is stored, hidden by every read and dropped by the next flush). **Omitted when 0** (always, on a table without retention). Not reported by `POST …/rows/batch` or the WebSocket write stream. An insert or upsert whose every row expired writes nothing to its table (a [tee](../guides/retention.md#writes-below-the-horizon-expiredrows)'s copies still land in their targets, **BL-1070, next train**), and answers a token at the position the database had reached; on a replica-set member it waits for its write concern there. It answered a token at position 0 and waited for nothing. |

**Materialized queries follow the insert, off its commit (**WorkloadCore S09, 0.3.0**).** An insert hands its change batch to its
table's queries' maintainers at its commit, in the table's commit order and without waiting, and they apply it in the
background. The `200` does not wait for them, so right after it a query may be a moment behind: read with the insert's
consistency token (`token` / `X-Aouda-Token`) to wait for them, as for any other write. In 0.2.0 (**ColumnarMerge
S11**) an insert wrote its table's aggregate and latest / first-per-key queries inside its own commit, before the
`200`. See [Materialized queries](../guides/materialized.md#27-core-concepts-and-mental-model).

**Identity-insert (`identityInsert: true`):**

```json
{
  "database": "mydb",
  "table": "orders",
  "identityInsert": true,
  "columns": ["id", "status"],
  "data": [[1000, 0], ["seeded", "zero-is-literal"]]
}
```

- Stores client-supplied autoIncrement values as-is (including literal `0` — does **not** mean “please generate”).
- Requires every autoIncrement column on every row; missing, absent or `null` → `400` / clear error; no partial insert.
- After success, the next normal insert with `id: 0` receives `max(inserted) + 1`. Omitting the column is still `400` (BL-429).
- Does **not** flip catalog `autoIncrement` (use schema apply / Studio Toggle AutoId for that — BL-126).
- For large seed/reseed jobs, prefer bulk-load `options.identityInsert` (see [Bulk Load API](#bulk-load-api)).

**The column-batch frame body** (**BL-695 / ColumnarCore S06, 0.2.0**):

The same endpoint also accepts **one column-batch frame** — `Content-Type: application/vnd.aouda.column-batch-v2` (`ACB2`,
**Lead S09, 0.6.0**: one data frame, then the body's end frame), the binary layout bulk-load
[`:append`](#the-column-batch-frame-acb2) takes. An `ACB1` body or the retired `application/vnd.aouda.column-batch` type is
`415 FRAME_VERSION_UNSUPPORTED`, and nothing is inserted. The rows
insert exactly as the same rows sent as JSON would: the same values, defaults, generated ids, errors and messages. A
frame carries values, not JSON text, so where the text matters the server reads the frame's rows as JSON: a number sent
into a `String` column is stored as its JSON text (`2.50`, not a culture's `2,50`), whatever the server's culture.
(**LoadSpeed S13, 0.4.0**) A frame's decimal column has one scale, its largest, so such a number is stored at that
scale in a `Decimal(p,s)` column: `3` sent beside `2.50` is stored as `3.00`. (the maintainer's decision `Q3-Q6`) **A scaled decimal frame column (kind 8 or 10) stored into a `String` column is the value's shortest text**: `1.50` is stored `1.5`, `3` beside `2.50` is stored `"3"` and `"2.5"`, and `1.2345` beside `1.5000` is `"1.2345"` and `"1.5"` — the frame column's scale (up to this train `1.5000`) does not show in the text. A client
that writes its own frames should send a number whose JSON text uses an exponent (`1E+17`) as JSON instead: the frame
cannot say which text it had. **A JSON body keeps each number's text as sent**, trailing zeros included: `3` beside `2.50` is
stored `"3"` and `"2.50"` there (see [values](#column-arrays-the-write-body)).

- (**BL-035, 0.9.0**) **An array column's frame column (kind 9) must carry the column's own element kind**: nothing is widened
  (an `Int32` run for a `Double[]` column, or an array column sent to a scalar column, is `400 INVALID_REQUEST` naming the column —
  *"Column 'D' is Double[]; the frame sends Int32 elements (an array column's frame carries its own element kind, Double; nothing is
  widened)."*). The JSON body is more forgiving: an integral number is accepted in a `Double[]` column.
- A frame has no envelope: the **database and table are the URL's**, and `identityInsert` / `writeConcern` are query
  parameters — `POST /api/databases/mydb/tables/orders/rows?identityInsert=true&writeConcern=majority`. (On a JSON body
  those query parameters are ignored; the body's own fields apply.)
- **One data frame per request.** A body holding two is `400 INVALID_REQUEST`; so is a body that is not a valid `ACB2` body
  (no end frame, a frame out of sequence, an end frame that counts other rows).
- The response is the JSON above.

**How a client knows.** Every response the endpoint itself returns — success or error — carries
`Accept-Post: application/json, application/vnd.aouda.column-batch-v2` (a request refused before it, by authentication or an
unsupported `Content-Type`, gets none; browsers can read the header through CORS), and `GET /admin/capabilities` lists
`insertColumnBatch: true`. A server that predates this does not send the header, and answers a frame with
`415 Unsupported Media Type`. The official SDKs send JSON until they have seen the header (see [.NET](../clients/dotnet.md)
and [TypeScript](../clients/typescript.md)). A `415` on a frame is an error like any other, in both SDKs — `Aouda.Client`
since (**BL-980, 0.4.0**), `@aouda/client` since (**Freeze-1 FZ6, next train**): a fallback to JSON, with a five-minute cool-down,
existed only for an older server behind the same address (**BL-716, 0.2.0**), and a server of another protocol version is refused before
any insert is sent. The advertisement itself is unchanged.

**JSON is read into columns too.** A JSON body is not deserialized into one dictionary per row: the server reads each
array of `data` straight into the table's typed columns (**Lead S12, 0.6.0**: the arrays are the body's own, where it located
`rows` before), with the same conversions as before (a number in a `String` column is stored as its JSON text; `"12"` in an integer
column is parsed). It accepts `application/json`, `text/json` and `application/*+json`, with or without a UTF-8
byte-order mark. Two visible differences: a body that is not valid JSON is now a `ProtocolError` `400 INVALID_REQUEST`,
like every other error of this endpoint, and an empty body is `400 MISSING_DATABASE`.

**`WriteConcernStatus` object:**

| Field | Type | Description |
|-------|------|-------------|
| `requested` | string | The write concern level that was requested. |
| `achieved` | string | The write concern level that was actually achieved. |
| `acksReceived` | number | Number of secondary ACKs received. Members whose acknowledgement counts: each counts once, and only for the stream connection it was made on. |
| `acksRequired` | number | Number of secondary ACKs required. By membership: ⌊N/2⌋ for `majority` (the primary is the one more), every other data-bearing member for `all`. |
| `wasDegraded` | boolean | Whether the write was degraded due to timeout. A concern not met is answered by the table's or database's `onWriteConcernTimeout`: `Degrade` / `DegradeAndLog` degrade it here, `Fail` answers `504 WRITE_CONCERN_TIMEOUT` instead — `Fail` is the default on a replica-set member, `DegradeAndLog` on a standalone. A primary demoted or shut down while the write waits answers the same way at once, never `achieved`. |

**Errors:**

| Code | Status | When |
|------|--------|------|
| `TABLE_NOT_FOUND` | 404 | Table does not exist |
| `ROW_OBJECTS_UNSUPPORTED` | 400 | (**Lead S12, 0.6.0**) A JSON body with `rows` (row objects). Send [column arrays](#column-arrays-the-write-body). Nothing is inserted |
| `INVALID_REQUEST` | 400 | Missing `columns` / `data`, column arrays that do not match (see [column arrays](#column-arrays-the-write-body)), invalid column name, schema mismatch, `identityInsert: true` with a missing, absent or `null` autoIncrement column, a body that is not valid JSON, a frame body that is not one valid column-batch frame, a frame `Double` cell that is NaN or ±Infinity (**BL-716, 0.2.0** — JSON cannot carry them either), a string cell that is not valid UTF-8 (**BL-716, 0.2.0**), a JSON array or object for a scalar column (see [values](#column-arrays-the-write-body)), or a frame column of the retired 128-bit `Decimal` kind 6 (**LoadSpeed S13, 0.4.0**; see [the frame](#post-jobidappend)) |
| — | 415 | A `Content-Type` other than `application/json`, `text/json`, `application/*+json` or `application/vnd.aouda.column-batch-v2` |
| `FRAME_VERSION_UNSUPPORTED` | 415 | (**Lead S09, 0.6.0**) An `ACB1` frame body, or the retired `application/vnd.aouda.column-batch` type. The message names the version found and the one expected. Nothing is inserted |

#### `PATCH /api/databases/{db}/tables/{name}/rows`

Update rows matching a `where` expression.

**A write's `where` is an expression**. On `PATCH` and `DELETE …/rows`, on each `rows/batch` operation and in a named mutation, `where` is an [`Expr` of type `Bool`](#where-clause) over the target table's columns, the same expression a read takes — same functions, same three-valued logic, same literal typing — under the **`RowPredicate`** restriction: a `colRef` names no `source` (`400 QUERY_SOURCE_NOT_IN_SCOPE`), there is no aggregate, and `param` and `ifParam` exist only in a named mutation (`400 QUERY_PARAM_UNBOUND`, `400 NAMED_QUERY_OPTIONAL_PREDICATE_INVALID`). A `where` is required (`400 INVALID_REQUEST` at `/where`); the literal `{"type": "literal", "value": true}` is an explicit "every row". The rows a write reaches are exactly the rows the read of the same `where` returns, and a `where` the read refuses is refused the same way, with the same code and `path` (`/where/args/0/col`; `/operations/2/where` in a batch), **before any row is touched**. The old `{"and": […]}`, `{"or": […]}` and `{"column", "op", "value"}` forms are `400 QUERY_FORM_RETIRED` at `/where` ([Retired members](#retired-members)); `orderBy` is a list of `{ "expr", "descending" }` items, and `{"column": …}` is retired too.

<!-- golden: write-where -->
```json
{
  "database": "shop",
  "where": {
    "type": "call", "fn": "eq",
    "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "cancelled" } ]
  }
}
```

That body is the `DELETE …/tables/orders/rows` of the golden `write-where`: it deletes the cancelled orders — the rows a read of `orders` with the same `where` returns.


**Request Body:**

```json
{
  "database": "mydb",
  "where": {
    "type": "call", "fn": "and",
    "args": [
      { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "pending" } ] },
      { "type": "call", "fn": "gt", "args": [ { "type": "colRef", "col": "price" }, { "type": "literal", "value": 100 } ] }
    ]
  },
  "set": {
    "status": "shipped",
    "updated_at": "2026-02-06T12:00:00Z"
  },
  "writeConcern": "majority"
}
```

A `set` that names a column an `inferred` or `open` table lacks adds it (nullable), typed by the optional `"shape": { "<column>": "<type>" }` — the same spelling as an insert's — or, for a plain value, by the value; a `setExpr` target the table lacks needs a `shape` entry (`400` otherwise). A `declarative` table answers `409 SCHEMA_EVOLUTION_FORBIDDEN`. The batch route's updates (`POST …/rows/batch`) add by their `set` values only: they have no `shape`. See [Writes add columns](../guides/schema.md#writes-add-columns).

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `database` | string | Yes (v2) | Database name; must match URL path `{db}` |
| `where` | `Expr` | Yes | A `Bool` expression over the table's columns, the query spec's (see above and [Where Clause](#where-clause)). Missing: `400 INVALID_REQUEST` at `/where`. The old and/or form: `400 QUERY_FORM_RETIRED` |
| `set` | object | Yes | Column values to update. Keys are column names, values are new values. Server returns 400 if missing or empty. Server validates column names exist in schema. |
| `writeConcern` | string? | No | Write-concern override. Allowed: `"one"`, `"majority"`, `"all"`. Null/omitted = use table/database default. |

**Response:** `200 OK`

```json
{
  "rowsUpdated": 3,
  "executionMs": 12,
  "writeConcernStatus": null
}
```

| Field | Type | Description |
|-------|------|-------------|
| `rowsUpdated` | number | Number of rows affected by the update |
| `executionMs` | number | Server-side execution time in milliseconds |
| `writeConcernStatus` | object? | Write-concern acknowledgement details. Null when `writeConcern` is `"one"`. Same structure as in insert response. |
| `token` | string | The update's consistency token: its commit position, in the epoch that wrote it. An update that matched no row answers the position the database had reached and, on a replica-set member, waits for its write concern there, as a delete that matched nothing does. It answered a token at position 0, which a reader takes for the database's first term, and waited for nothing. |

**Note:** `where` is the compare. Returns `rowsUpdated: 0` with 200 status when the predicate matches no rows, on the first scan or on the scan the update runs again after another writer changed a matched row (**BL-1120, 0.6.0**). That 0 is not an error: this call leaves the row unchanged. A predicate that matches N rows updates those N rows in the one transaction and returns N.

**Errors:**

| Code | Status | When |
|------|--------|------|
| `QUERY_FORM_RETIRED`, `QUERY_EXPR_TYPE`, `COLUMN_NOT_FOUND`, `SCHEMA_EXPR_UNKNOWN_FUNCTION`, `QUERY_NULL_COMPARISON`, `QUERY_SOURCE_NOT_IN_SCOPE`, `QUERY_PARAM_UNBOUND` | 400 | The `where` is refused as a read refuses it, with the same code and a `path` into it (`/where/args/0/col`); nothing is applied |
| `TABLE_NOT_FOUND` | 404 | Table does not exist |
| `INVALID_REQUEST` | 400 | Missing `where`, missing/empty SET, or invalid column name in SET; a JSON array or object in SET for a scalar column — for a number column it was `500 INTERNAL_ERROR`, a `String` column stored it as a type name) |
| `AUTH_ROW_DENIED` | 403 | (**BL-1464, 0.16.0**) The row a `set` or `setExpr` would commit is outside the `where` of the caller's `write` statements. Nothing is changed. A row the `where` does not admit to begin with is not matched, and is no refusal. See [Row conditions](../auth/authorization.md#row-conditions) |
| `MEMORY_BUDGET_EXCEEDED` | 503 | The rows the WHERE matches do not fit the read budget now, as the same `SELECT` would not (**BL-817, 0.3.0**) — other work holds the memory they need. Nothing is changed; `Retry-After` is set. |
| `STATEMENT_TOO_LARGE` | 400 | The rows the WHERE matches alone exceed the most the read path may hold on this database, so no retry can satisfy it (it was this `503` with a `Retry-After`, every time). Nothing is changed; no `Retry-After`. Narrow the predicate and mutate in pieces. |
| `WRITE_CONFLICT` | 409 | (**BL-881, 0.3.0**) Other writers kept changing the matched rows through all 16 attempts, and every attempt's scan still matched `where` (**BL-1120, 0.6.0** — a compare that has stopped matching is 200 with `rowsUpdated: 0`, not 409). Each attempt re-checks its matches at commit and rescans if one changed; (**BL-920, 0.4.0**) with a short pause between attempts — 1 ms doubling to 64 ms, jittered, under a second in all — so a large DELETE under a stream of writes no longer spends them in a burst. Nothing is changed; retry with backoff. See [`WRITE_CONFLICT`](#named-query-streaming-and-data-plane-errors). |

#### `DELETE /api/databases/{db}/tables/{name}/rows`

Delete rows matching a `where` expression (the expression is [`PATCH`'s](#patch-apidatabasesdbtablesnamerows)).

**Request Body (JSON body on DELETE):**

```json
{
  "database": "mydb",
  "where": {
    "type": "call", "fn": "and",
    "args": [
      { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "cancelled" } ] },
      { "type": "call", "fn": "lt", "args": [ { "type": "colRef", "col": "created_at" }, { "type": "literal", "value": "2025-01-01" } ] }
    ]
  },
  "writeConcern": "majority"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `database` | string | Yes (v2) | Database name; must match URL path `{db}` |
| `where` | `Expr` | Yes | A `Bool` expression over the table's columns, as on `PATCH` (see above). Missing: `400 INVALID_REQUEST` at `/where`. The old and/or form: `400 QUERY_FORM_RETIRED` |
| `writeConcern` | string? | No | Write-concern override. Allowed: `"one"`, `"majority"`, `"all"`. Null/omitted = use table/database default. |

**Response:** `200 OK`

```json
{
  "rowsDeleted": 5,
  "executionMs": 8,
  "writeConcernStatus": null
}
```

| Field | Type | Description |
|-------|------|-------------|
| `rowsDeleted` | number | Number of rows deleted |
| `executionMs` | number | Server-side execution time in milliseconds |
| `writeConcernStatus` | object? | Write-concern acknowledgement details. Null when `writeConcern` is `"one"`. Same structure as in insert response. On a replica-set member a delete now waits for its write concern at its own commit, as an insert and an update do, and reports it here; a `majority` or `all` that does not hold in time is `504 WRITE_CONCERN_TIMEOUT` by `onWriteConcernTimeout`. It never waited: the answer had no status and was sent before any replica held the delete, so an acknowledged `majority` delete could be lost in a failover. |
| `token` | string | The delete's consistency token. It names the delete's commit position, in the epoch that wrote it; it was at position 0. A delete that matched nothing answers the position the database had reached, as an update does. |

**Note:** Returns `rowsDeleted: 0` with 200 status when the `where` matches no rows. This is not an error.

**Errors:**

| Code | Status | When |
|------|--------|------|
| `TABLE_NOT_FOUND` | 404 | Table does not exist |
| `QUERY_FORM_RETIRED`, `QUERY_EXPR_TYPE`, `COLUMN_NOT_FOUND`, `SCHEMA_EXPR_UNKNOWN_FUNCTION`, `QUERY_NULL_COMPARISON`, `QUERY_SOURCE_NOT_IN_SCOPE`, `QUERY_PARAM_UNBOUND` | 400 | The `where` is refused as a read refuses it, with the same code and a `path` into it; nothing is deleted |
| `INVALID_REQUEST` | 400 | Missing `where` (`path` `/where`) |
| `MEMORY_BUDGET_EXCEEDED` | 503 | The rows the WHERE matches do not fit the read budget now, as the same `SELECT` would not (**BL-817, 0.3.0**) — other work holds the memory they need. Nothing is changed; `Retry-After` is set. |
| `STATEMENT_TOO_LARGE` | 400 | The rows the WHERE matches alone exceed the most the read path may hold on this database, so no retry can satisfy it (it was this `503` with a `Retry-After`, every time). Nothing is changed; no `Retry-After`. Narrow the predicate and mutate in pieces. |
| `WRITE_CONFLICT` | 409 | (**BL-881, 0.3.0**) Other writers kept changing the matched rows through all 16 attempts. Nothing is deleted; retry with backoff. |

**Concurrent writers (**BL-881, 0.3.0**).** A DELETE or UPDATE that overlaps another write to the same rows commits as if the
two ran one after the other: at its commit it re-checks every row it matched and, if one was deleted or rewritten meanwhile, runs
again from its scan. One answer changes with it: a DELETE whose `WHERE` a concurrent upsert moved a row out of (`WHERE k = 'a'`, the
upsert set `k = 'b'`) now **leaves that row**, where it used to delete it.

**Deleting everything before a time (**Horizon, 0.5.0**).** A `DELETE` whose whole `where` is one `lt` or `lte` comparison of
the table's first cluster column (a `Timestamp` or `Date`) with a literal — with no `limit`, `orderBy` or `returning`, on a tabular table (an
edge table takes the row path) that no foreign key references — a table with a vector column too (**Freeze-1, next train**: it took the row path) — does not delete row by row:

```json
{
  "database": "market",
  "where": {
    "type": "call", "fn": "lt",
    "args": [ { "type": "colRef", "col": "Ts" }, { "type": "literal", "value": "2026-07-01T00:00:00Z" } ]
  }
}
```

- On a table **with retention** it is an *early expiry*: the table's horizon rises to the cutoff and the segments wholly below it are
  retired; one catalog record (`AdvanceTableHorizon`: the table and the cutoff, a few dozen bytes) is logged for replicas and
  point-in-time restore, no data byte is written, and a later write below the cutoff is counted as `expiredRows`. A cutoff past the
  server's clock takes the row path. While a rebuild of a materialized query over the table holds its horizon, the statement waits,
  and answers `409 WRITE_CONFLICT` after 30 s (BL-1072); retry it.
- On **any other table** it is a delete of the rows that exist when it runs: one log record, the segments wholly below the cutoff
  retired whole, mask bits for the matching rows of the segments that straddle it, the table's materialized queries rebuilt. It
  installs no horizon — a row written later with an older time is visible. A null time is not deleted.

For `lte` the cutoff is the successor of the literal (one tick for a `Timestamp`, one day for a `Date`). `rowsDeleted` is exact. Any other
shape — a second condition, a `limit` — runs as before. Subscribers receive one `horizon` or `range_delete` message, not a `change`
per row (see [`horizon`](#horizon) and [`range_delete`](#range_delete)). See [Retention](../guides/retention.md#deleting-everything-before-a-time).

#### `PATCH /api/databases/{db}/tables/{name}/rows` — Extended fields (P27)

The following optional fields extend the standard update request:

| Field | Type | Description |
|-------|------|-------------|
| `setExpr` | `object?` | Expression-based SET values. Keys are column names; values are expression nodes. Evaluated server-side per row. Can be combined with `set` — literal `set` wins on collision. |
| `returning` | `string[]?` | List of column names (or `["*"]` for all) to return after update. Returns post-update values in columnar format under `rows`. |

An expression whose 64-bit integer or 18-digit decimal arithmetic overflows for any matched row refuses the whole update with
`EXPRESSION_OVERFLOW` (**BL-1481, 0.15.0**); `POST …/rows/batch` answers it, and `TRANSFORM_DERIVED_READONLY`, as a 400 (it
answered 500).

#### Expression node format

Each value in `setExpr` is an expression node: the **same `Expr`** a [query spec](#where-clause) takes in `where`, `select` and everywhere else — one grammar, one evaluator. It is evaluated server-side, per matched row, over the table's columns. A computed output of a read is a `select` item whose `expr` is such a node.

```json
{ "type": "arithmetic", "op": "+|-|*|/", "left": <node>, "right": <node> }
{ "type": "colRef", "col": "columnName" }
{ "type": "literal", "value": <scalar or null> }
{ "type": "coalesce", "args": [<node>, ...] }
{ "type": "conditional", "when": <node of type Bool>, "then": <node>, "else": <node> }
{ "type": "call", "fn": "<name>", "args": [<node>, ...], "ignoreCase": <bool> }
{ "type": "cellRef", "table": "t", "key": { "col": { "type": "literal", "value": <v> }, ... }, "column": "c" }
```

`call` takes every function of [the query spec's table](#where-clause): `upper`, `lower`, `trim`, `concat`, `substring`, `round`, `roundTo`, `cast`, `min`, `max`, `abs`, `if`, the comparisons `eq` `ne` `gt` `gte` `lt` `lte`, `and`, `or`, `not`, `isNull`, `isNotNull`, `in`, `nin`, `like` and the date functions. `if`, `and` and `or` evaluate only the operands they need. A `literal`'s `value` is a JSON scalar; an object or an array is never a value. Nothing binds a parameter on a table route: a `param` node in a `setExpr` is `400 INVALID_REQUEST`.

**A literal in a write's arithmetic is typed as on `/query`** (ADR 0076 `D-4`, `D-6`; ADR 0077 `D-5`). A `literal` that is an operand of an `arithmetic` node, or an argument of `roundTo`, `min` or `max`, takes its type from what it meets, by the rule of [Values and types](#where-clause), on the update route, the batch (`POST …/rows/batch`), a named mutation's `setExpr` and the embedded engine's update alike — so a write stores what a `select` of the same expression answers:

- **A number's value does not depend on how it is spelled.** An integral number stays an integer, `1e0` is `1` and `2.5e-1` is `0.25` (a derived column's or a formula's expression reads a number the same way). A fraction beside a decimal operand is that decimal, at its own scale and exactly (`d + 1.1e0` on a `Decimal(38,18)` cell holding `1.123456789012345678` stores `2.223456789012345678`, not a rounded `Double`). A fraction beside an integer, a float or another literal is a `Double`: `Count * 1.1` with `Count = 3` stores `3.3000000000000003` in a `Double` column, as `/query` answers, not `3.3`.
- **A decimal's text is that decimal.** Beside a decimal operand, a string literal that spells a number is that number exactly (here `d + "0.25"` is an `arithmetic` node whose `right` is the `literal` `"0.25"`): `d + "0.25"` and `min(d, "12345678901234567890.123456")` use the decimal, not a null and not a refusal (an SDK's `$inc: "0.25"` on a decimal column sends exactly this). Beside a `Double` or `Float32` operand only `"NaN"`, `"Infinity"` and `"-Infinity"` are read as the float.
- **A text that spells no number for its operand is refused.** `d + "abc"`, any text beside an integer operand (`i + "2"`) and `min(d, "abc")` are `400 QUERY_EXPR_TYPE` with `/query`'s message, at the `path` of the arithmetic or the call (`/setExpr/<column>`; `/operations/<i>/setExpr/<column>` in a batch; `(at /namedMutations/<name>/setExpr/<column>)` in the message when a named mutation is applied), before any row is read or written. Up to this train such an arithmetic stored `null` and answered `200`, and `min` / `max` with a decimal's text were refused `400 SCHEMA_EXPR_UNKNOWN_FUNCTION`.

A literal that is not an operand of those — the whole of a `setExpr` value, a `coalesce` or `conditional` branch — is typed by the column it is written to, so `12345678901234567890.123456` written into a `Decimal(38,6)` column keeps every digit. A **declared** derived or formula column is not a write: its expression still refuses a text argument to `min` and `max` (`SCHEMA_EXPR_UNKNOWN_FUNCTION`).

A written number is read from its text on every write surface, whatever its spelling: an integer column refuses a fraction however many places it has (`400 INVALID_REQUEST` on an update's `set`, a named mutation's `set` and a stream's row), and a number that carries an exponent is the number it spells. The rest of the literal rules, which the write shares with `/query`: a number literal with an exponent past ±1000 beside a decimal or an integer operand is refused `400 QUERY_EXPR_TYPE`; a fraction of more than 18 places beside a decimal is compared exactly (and refused beside a scale-18 operand, where no exact comparison exists); and a double an expression writes into a decimal column is rounded once, half away from zero, at the column's scale — one that does not fit a `Decimal(18,s)` is `400 INVALID_REQUEST` at every magnitude, never a value that wrapped. A write's `where` deeper than 32 levels or past 4 096 nodes is `400 QUERY_EXPR_TOO_LARGE` at `/where` (`/operations/<i>/where` in a batch), as on `/query`.

**A `conditional`'s `when` is an expression node of type `Bool`**: a comparison (`{"type":"call","fn":"gt","args":[{"type":"colRef","col":"score"},{"type":"literal","value":100}]}`, and `eq`, `ne`, `gte`, `lt`, `lte`), `and` / `or` (two or more arguments) and `not` over predicates, `isNull`, `isNotNull`, `in`, `nin` and `like` (`"ignoreCase": true` over strings), a `Bool` column or literal, or an `if` / `coalesce` that yields one. `then` is taken where it is TRUE; `else` where it is FALSE **or UNKNOWN** — a comparison with a null is unknown, and `and` / `or` / `not` are three-valued (SQL `CASE`). A `when` that is no predicate (a number, a string, arithmetic, `upper(…)`) is `400 QUERY_EXPR_TYPE`; an unknown function in it is `400 SCHEMA_EXPR_UNKNOWN_FUNCTION`; a comparison with a `null` literal is `400 QUERY_NULL_COMPARISON` (write `isNull`). A derived column whose `when` is a column declared other than `Bool` is refused at apply (`QUERY_EXPR_TYPE`); a `when` whose value in a row is no Boolean fails that write (`400`).

A `conditional`'s `when` compares a `Timestamp` or `Date` column as a time, as the same predicate in a `where` does: the literal is ISO-8601 text (an instant with any offset for a `Timestamp`, `yyyy-MM-dd` for a `Date`); text that is no time of the column's type (`"yesterday"`) is refused naming the column, **before any row is read** in a request's `setExpr` and `select` expression, and when a definition that holds it is applied — a derived column's `conditional`, a table's `checks`, a route's or a tee's `when`, a named query's or mutation's `where`, a filter materialized query's `where`: `schema/apply` (and its dry run) answers `400` and applies nothing, and `POST …/materialized-queries` answers `400`. A row policy's `where` is not checked when it is defined (its resource may be a wildcard), and a value there that is no time of its column matches no row.

(**ADR 0072, 0.14.0**) `cellRef` reads one value: the `column` of the row of `table` whose full strict primary key is `key` (literal values only). It is valid only in a [formula](../guides/formulas.md#references), the value of an `Expression` column; in a `setExpr`, a derived column, a named query or mutation, a `select` expression or a materialized query's output it is `400 EXPR_CELLREF_NOT_ALLOWED`, well-formed or not; in a formula, a malformed one is `400 FORMULA_REFERENCE_INVALID`. In a formula, `table` may be left out (or `""`: the formula's own table), a key column may be left out (the formula row's own primary-key value of that name), and a `colRef` reads a column of the formula's own row. (**ADR 0072, 0.14.0**) A formula's `call` takes `min`, `max`, `abs`, `eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `if`, `and`, `or`, `not` (listed in [Formulas](../guides/formulas.md#what-a-formula-may-contain)) beside `upper`, `lower`, `trim`, `concat`, `substring`, `round`, `roundTo`, `cast`.

**Extended response when `returning` is set:**

```json
{
  "rowsUpdated": 3,
  "executionMs": 9,
  "rows": {
    "columns": ["id", "status"],
    "types":   ["Int64", "String"],
    "data":    [[1, 2, 3], ["shipped", "shipped", "shipped"]],
    "rowCount": 3
  }
}
```

**`returning` is a read, in a read's forms.** `rows` is a columnar body whose cells are written as a `/query` answer writes them ([Values in a JSON answer](#data-types)): a decimal a string at its declared scale, a `Timestamp` ISO-8601 text in UTC with `Z`, a `Date` `yyyy-MM-dd`, a non-finite float `"NaN"` / `"Infinity"` / `"-Infinity"`; and `types` names a decimal by its declared type, `Decimal(p,s)` (it named a bare `Decimal`, and wrote ticks, day numbers and JSON numbers). The same holds for the `rows` of a named mutation's `returning`.

<!-- no golden: the answer form of returning (shop orders 104, as subscribe-named reads it) -->
```json
{
  "rowsUpdated": 1,
  "executionMs": 6,
  "rows": {
    "columns": ["id", "amount", "placedAt"],
    "types":   ["Int64", "Decimal(18,2)", "Timestamp"],
    "data":    [[104], ["210.00"], ["2026-11-29T23:59:00Z"]],
    "rowCount": 1
  }
}
```

**Additional errors for extended fields:**

| Code | Status | When |
|------|--------|------|
| `COLUMN_NOT_FOUND` | 400 | A `colRef` column name in `setExpr` does not exist in the table schema |

---

#### `DELETE /api/databases/{db}/tables/{name}/rows` — Extended fields (P27)

The following optional fields extend the standard delete request:

| Field | Type | Description |
|-------|------|-------------|
| `limit` | `number?` | Maximum number of rows to delete. When set, engine selects the bounded row set first. |
| `orderBy` | `OrderItem[]?` | The query spec's order items: `[{ "expr": <a column of the table>, "descending": false }]`. An item's `expr` must be a bare `colRef` of the table (another expression is `400 QUERY_STAGE_INVALID` at `/orderBy/<i>/expr`); `{"column": …}` is retired. Controls which rows are selected for deletion when `limit` is set. Omitting `orderBy` with a `limit` selects an arbitrary subset and emits a warning. |
| `returning` | `string[]?` | List of column names (or `["*"]` for all) to return. Returns **pre-delete** values in columnar format under `rows`. |

**Extended request with limit, orderBy, and returning:**

```json
{
  "database": "appdb",
  "where": {
    "type": "call", "fn": "lt",
    "args": [ { "type": "colRef", "col": "createdAt" }, { "type": "literal", "value": "2026-01-01T00:00:00Z" } ]
  },
  "orderBy": [ { "expr": { "type": "colRef", "col": "createdAt" }, "descending": false } ],
  "limit": 1000,
  "returning": ["id", "userId"]
}
```

**Extended response:**

```json
{
  "rowsDeleted": 1000,
  "hasMore": true,
  "executionMs": 18,
  "rows": {
    "columns": ["id", "userId"],
    "types":   ["Int64", "String"],
    "data":    [[...], [...]],
    "rowCount": 1000
  }
}
```

| Field | Type | Description |
|-------|------|-------------|
| `rowsDeleted` | number | Number of rows deleted in this call |
| `hasMore` | boolean | `true` when `limit` was set and more matching rows remain |
| `executionMs` | number | Server-side execution time |
| `rows` | columnar? | Pre-delete values when `returning` was specified, in a read's value forms and with `Decimal(p,s)` types (above); null otherwise |

---

#### `POST /api/databases/{db}/tables/{name}/truncate`

Truncate (clear) all rows from a table. Schema is preserved. Requires an **unconditional** `delete` statement (no `where`) on the
table; the built-in roles `writer` and `admin` hold one (**BL-1227, 0.9.0; BL-1464, 0.16.0**). Without it the answer is `403 AUTH_POLICY_DENIED` naming the table,
and nothing is truncated; delete the rows you may delete with a `WHERE` instead. A truncate of a table other statements restrict writes one `unconditional_access`
row per statement (operation `truncate`) before the table is emptied. See [Row conditions](../auth/authorization.md#row-conditions).
(**Freeze-1, next train**) A vector is a column of its row, so a truncate removes it with its row; the `Vector` column's separate vectors, which `rowsDeleted` did not count, are gone with the side store.

**Request Body:**

```json
{
  "database": "appdb",
  "writeConcern": "majority"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `database` | string | Yes (v2) | Database name; must match URL path `{db}` |
| `writeConcern` | string? | No | Write-concern override. Null/omitted = use default. |

**Response:** `200 OK`

```json
{
  "rowsDeleted": 15000,
  "executionMs": 3,
  "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213"
}
```

A truncate answers its consistency token (`token`, at its commit), as a delete does — it answered
none — and on a replica-set member it waits for its write concern at that commit and reports `writeConcernStatus` (same structure as the
insert's); it never waited.

(**Horizon, 0.5.0**) A truncate retires the table's segments instead of writing a deletion mask over every row, so the disk
is freed at once; it is still one log record and atomic for readers. (BL-1066) Subscribers receive **one [`truncated`](#truncated) notice**, inside the truncate's commit: each drops every row it holds and goes on. No `change` is sent per row. A subscriber of a materialized result whose **source** was truncated hears nothing: the result is rebuilt, and they see the rebuild's changes. Up to this train a truncate notified nobody and a subscriber kept showing rows that were gone.

**Errors:**

| Code | Status | When |
|------|--------|------|
| `TABLE_NOT_FOUND` | 404 | Table does not exist |
| `AUTH_POLICY_DENIED` | 403 | The caller holds no `delete` statement without a `where` on the table |

---

#### `POST /api/databases/{db}/tables/{name}/rows/batch`

Execute multiple update and/or delete operations against the same table in a single request.
All operations are applied sequentially in the order given. ⚠️ **A batch is not one transaction: each operation commits on its
own** (**BL-843**). When an operation fails, the operations before it have been applied and stay applied, so a retry of the
whole batch applies them again. Make operations that a retry may repeat idempotent (literal `set`, not `setExpr` arithmetic), or
retry from the failed operation. (**Freeze-1, next train**) **A later version may make the batch one transaction** — every operation applied or none —
so do not build on operations before a failure staying applied: treat them as this version's behaviour, not a promise. What each answer means for what was applied:

- **`400 INVALID_REQUEST` for the request's shape** (see Errors below), a policy `403`, a scope that admits nothing, and a row-condition
  refusal of operation 0 (`403 AUTH_ROW_DENIED`): nothing was applied. Those checks run before the first operation
  commits. (**BL-1303, 0.9.0**)
  So does the check of every operation against the table's schema: a `set` value its column refuses
  (`"many"` into an `Int32`, 40000 into an `Int16`) or a `null` for a column that is not nullable is `400 INVALID_REQUEST` *Operation[i] …*, nothing applied; a delete's `orderBy`
  column the table does not have is `400 COLUMN_NOT_FOUND` at `/operations/<i>/orderBy/<j>/expr/col`, nothing applied; a delete's `orderBy` array column is
  `400 ARRAY_COLUMN_UNSUPPORTED`, nothing applied. An update's `set` column the table does not have follows the table's
  `schemaEvolution`: on an `inferred` or `open` table it is added (typed by its value; a batch has no
  `shape`) and the operations apply; on a `declarative` table the batch is `409 SCHEMA_EVOLUTION_FORBIDDEN`, nothing applied, the message
  naming the table, the setting and the column (not the operation's index). The `400`s above were
  refused while operation `i` ran, after operations `0` to `i − 1` were applied. A delete's `orderBy` column is matched without case, as
  every column a write names (`id` for `Id`; it was refused as an unknown column). A column found missing while an operation runs (the
  table changed under the batch) is `400 COLUMN_NOT_FOUND` with the `failedOperation` line (it was `404 TABLE_NOT_FOUND`).
- **`403 BATCH_ROW_DENIED_PREFIX_APPLIED`**, no `Retry-After`: the row condition refused operation `k` ≥ 1. Operations `0` to `k − 1`
  were applied, operation `k` and the later ones were not, and the row that check refused was not written. `details` names
  `appliedOperations` and `totalOperations` (and `refusalCode=AUTH_ROW_DENIED`). **Do not re-send the batch as-is.**
  Each update is checked against the rows the earlier operations of this batch left. (**BL-1303, 0.9.0**)
- **`503 MEMORY_BUDGET_EXCEEDED` / `WAL_CAPACITY_EXCEEDED`**, with `Retry-After`: the **first** operation was refused for capacity
  and nothing was applied. Retry the whole batch after `Retry-After` (**0.3.0**).
- **`400 STATEMENT_TOO_LARGE`**, no `Retry-After`: the **first** operation's matches alone exceed the read path's ceiling,
  so no retry can satisfy it; nothing was applied. Narrow that operation's `where` or split it. (Operation `k` ≥ 1 refused this way is
  `503 BATCH_PARTIALLY_APPLIED` with `refusalCode=STATEMENT_TOO_LARGE` in `details`.)
- **`503 BATCH_PARTIALLY_APPLIED`**, no `Retry-After`: operation `k` ≥ 1 was refused for capacity. Operations `0` to `k − 1` were
  applied, operation `k` and the later ones were not; `details` names `appliedOperations=k` and `totalOperations=n`. Re-send only
  `operations[k..]` (**Lead group 3 review, 0.6.0**; it was the plain capacity refusal, which re-sent the whole batch).
- **`409 WRITE_CONFLICT`** (**BL-881, 0.3.0**) and **`409 DUPLICATE_PRIMARY_KEY`**: the refused operation applied nothing, the
  operations before it stand and the ones after it did not run. `details` names `failedOperation`, `appliedOperations` and `totalOperations`: retry from
  the failed operation, or read the data first.
- **`500 WRITE_APPLIED_RESPONSE_FAILED`**: every operation was applied and the server failed while answering. Do not re-send the
  batch (**Lead group 3 review, 0.6.0**). A `504 WRITE_CONCERN_TIMEOUT` likewise comes after every operation was applied.
- **`507 DISK_FULL` and `503 WAL_FAILED`** follow the capacity rule: for operation 0 they are
  the plain refusal, nothing applied; for operation `k` ≥ 1 the answer is `503 BATCH_PARTIALLY_APPLIED` with `refusalCode=DISK_FULL` or `WAL_FAILED`.

**Which operation failed**. Every `400`, `409` and `500` an operation of the batch answers while the batch runs carries
`failedOperation=k; appliedOperations=k; totalOperations=n` at the end of `details`, where `k` is the zero-based index of the
operation that failed: operations `0` to `k − 1` were applied and stay applied, status and code unchanged. (A request refused before any operation runs — an empty or over-long list, a malformed operation — carries no such line: nothing was applied.) A `400` or `409` refused
operation `k` before it applied; on a `500` that is not `WRITE_APPLIED_RESPONSE_FAILED` the line ends `; failedOperationOutcome=applied` when the engine knows operation `k` committed before the failure (a durable update whose deletion-mask write failed: do not re-send it) and `; failedOperationOutcome=unknown` when it cannot say (read the row
before re-sending it). **A batch is still not one transaction.**

**Request Body:**

```json
{
  "database": "appdb",
  "operations": [
    {
      "where": { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "pending" } ] },
      "set":   { "status": "processing" }
    },
    {
      "where": { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "cancelled" } ] },
      "delete": true
    },
    {
      "where": { "type": "call", "fn": "gte", "args": [ { "type": "colRef", "col": "attempts" }, { "type": "literal", "value": 5 } ] },
      "setExpr": {
        "attempts": { "type": "arithmetic", "op": "+", "left": { "type": "colRef", "col": "attempts" }, "right": { "type": "literal", "value": 1 } }
      }
    }
  ]
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `database` | string | Yes (v2) | Database name; must match URL path `{db}` |
| `operations` | object[] | Yes | Ordered list of mutation operations |
| `operations[].where` | `Expr` | Yes | The `Bool` expression of this operation, as on `PATCH` / `DELETE …/rows`: refused as a read refuses it, with `path` `/operations/<i>/where/…`. The old and/or form: `400 QUERY_FORM_RETIRED`. Every operation is checked before the first one runs |
| `operations[].set` | object? | No | Literal SET values (UPDATE operation) |
| `operations[].setExpr` | object? | No | Expression SET values (UPDATE operation) |
| `operations[].delete` | bool? | No | `true` for a DELETE operation |
| `operations[].limit` | number? | No | A DELETE operation only: delete at most this many matching rows (`0` deletes none; at most 10,000). `hasMore` in its result says rows were left |
| `operations[].orderBy` | `OrderItem[]`? | No | A DELETE operation only: the order in which `limit` picks its rows (`[{ "expr": { "type": "colRef", "col": "createdAt" }, "descending": false }]`, up to the `DELETE …/rows` limit of columns) |

Each operation must specify either (`set` or `setExpr`) or `delete: true`, not both. **An update operation takes no `limit` and no
`orderBy`**: one with either (a non-empty `orderBy`) is `400 INVALID_REQUEST` — *Operation[i] update operation
cannot include limit/orderBy: they bound a delete.* — before any operation runs. Up to 0.17 both were read by no one, and the update
changed every row its `where` matched with a `200`. A delete operation with `set` or `setExpr` is refused too.

**Response:** `200 OK`

```json
{
  "operationResults": [
    { "rowsAffected": 12 },
    { "rowsAffected": 3 },
    { "rowsAffected": 2 }
  ],
  "executionMs": 18
}
```

**Errors:**

| Code | Status | When |
|------|--------|------|
| `INVALID_REQUEST` | 400 | Empty operations list, or an operation missing both `set`/`setExpr` and `delete`, or missing `where`; a JSON array or object in a `set` for a scalar column; an update with `limit` or `orderBy`; a `set` that names one column in two spellings |
| `QUERY_FORM_RETIRED`, `QUERY_EXPR_TYPE`, `COLUMN_NOT_FOUND`, `SCHEMA_EXPR_UNKNOWN_FUNCTION`, `QUERY_NULL_COMPARISON`, `QUERY_SOURCE_NOT_IN_SCOPE`, `QUERY_PARAM_UNBOUND` | 400 | An operation's `where` is refused as a read refuses it, with a `path` under `/operations/<i>/where`; the batch is refused whole, before its first operation runs |
| `MEMORY_BUDGET_EXCEEDED` / `WAL_CAPACITY_EXCEEDED` | 503 | The first operation was refused for capacity; nothing was applied. `Retry-After` is set |
| `STATEMENT_TOO_LARGE` | 400 | The first operation's matches alone exceed the read path's ceiling; nothing was applied. No `Retry-After`: narrow or split the operation. See [`STATEMENT_TOO_LARGE`](#request-validation-errors-4xx) |
| `BATCH_PARTIALLY_APPLIED` | 503 | (**Lead group 3 review, 0.6.0**) Operation `k` ≥ 1 was refused for capacity (`MEMORY_BUDGET_EXCEEDED`, `WAL_CAPACITY_EXCEEDED`, `DISK_FULL`, `WAL_FAILED`); operations before it were applied. No `Retry-After`; re-send only the remaining operations. See [above](#post-apidatabasesdbtablesnamerowsbatch) |
| `BATCH_ROW_DENIED_PREFIX_APPLIED` | 403 | (**BL-1303, 0.9.0**) Operation `k` ≥ 1 was refused by the row condition of the caller's statements; operations before it were applied. No `Retry-After`; do not re-send the batch as-is. See [above](#post-apidatabasesdbtablesnamerowsbatch) |
| `WRITE_CONFLICT` | 409 | (**BL-881, 0.3.0**) One operation's matched rows kept changing; it and the later ones were not applied, the earlier ones were. `details` ends `failedOperation=k; appliedOperations=k; totalOperations=n`, as does every `400`, `409` and `500` an operation answers while the batch runs |
| `WRITE_APPLIED_RESPONSE_FAILED` | 500 | (**Lead group 3 review, 0.6.0**) The batch was applied; the answer failed. Do not re-send |

---

**Common Notes for All Mutation Endpoints:**

- All mutation endpoints require write permissions (`[RequireWritePermission]` on the server). A request to a replica is `503 READ_ONLY` before it is read; a writer fenced while it writes answers `421 NOT_PRIMARY`. (**Freeze-1, next train**) This said `WRITE_NOT_ALLOWED` (403), a code no server sent.
- All mutation endpoints use `encodeURIComponent()` for the table name in the URL path.
- Standard error codes (`INTERNAL_ERROR`, `SERVICE_UNAVAILABLE`, etc.) apply as described in the Error Codes section above.
- For the full user guide with SDK examples and patterns, see [guides/bulk-mutations.md](../guides/bulk-mutations.md).

---

<a id="graph-and-vector-endpoints"></a>

### Graph endpoints

> **Graph is not frozen at 1.0.** (**Freeze-1, next train**) The graph routes below (`edge-tables`, `…/edges`, `edges:traverse`, `edges:khop`,
> `edges:shortest-path`), the edge table's write frames and their request and answer shapes are an **experimental surface**: a 1.x release
> may change them — the node id's type, a property slot on an edge, a `traverse` source in the query spec — with a changelog entry and no
> compatibility window. Everything else in this reference follows the [compatibility policy](../clients/compatibility.md).

(**Pass-10**: these routes have existed since the graph and vector stage; this reference did not list them.) Edge tables are
created, written and queried over REST under `/api/databases/{db}`. All bodies and answers are JSON. They are
admin-listener routes: on the data-plane listener they are `404`. A write needs `write` on the table. A read needs `read` and is filtered by the caller's `read` statements ([graph and vector](../guides/graph-vector.md)). The reads honour the [freshness parameters](#consistency-tokens-and-freshness). An unconditional `read` is audited as `unconditional_access` (**BL-1464, 0.16.0**).

| Method | Path | Body | Answer |
|---|---|---|---|
| `POST` | `/api/databases/{db}/edge-tables` | `{ name, srcColumn, dstColumn, edgeLabel?, storeCsc?, srcIsPartitionKey?, rlsColumn? }` | `201` `{ "name" }` |
| `POST` | `/api/databases/{db}/tables/{name}/edges` | `{ srcs, dsts, edgeLabels? }` | `200` `{ "edgesInserted", "token" }` |
| `POST` | `/api/databases/{db}/tables/{name}/edges:traverse` | `{ startNodeId, hops? }` (`hops` at most `1`) | `200` `{ "neighborIds", "executionMs" }` |
| `POST` | `/api/databases/{db}/tables/{name}/edges:khop` | `{ startNodeId, k }` | `200` `{ "nodeIds", "hops", "executionMs" }` |
| `POST` | `/api/databases/{db}/tables/{name}/edges:shortest-path` | `{ a, b }` | `200` `{ "path", "executionMs" }` |

(**Freeze-1, next train**) **The vector routes are removed**, with the vector side store (ADR 0090 `D-6`; no compatibility, pre-1.0):
`POST …/tables/{name}:create-vector-column`, `POST …/tables/{name}/vectors/{column}`, `POST …/tables/{name}/vectors/{column}:nearest` and
`GET …/tables/{name}/vectors/{column}:export` answer `404` (no such route), and their request and answer shapes are gone. So are the codes
`VECTOR_EXPORT_UNSEALED`, `VECTOR_EXPORT_ROWS_RESTRICTED` and `VECTOR_COLUMN_UNSUPPORTED`, which nothing sends. A vector is a `Float32[]`
column with a [`vector` declaration](#a-float32-columns-vector-declaration), declared with its table (`POST …/tables`,
`POST …/tables/{name}/columns`, a schema document), written and read as every row (the rows routes, [bulk load](#bulk-load-api),
`aouda dump` / `aouda load`), and searched by a [nearest source](#nearest-sources) on `POST /api/databases/{db}/query`, pre-filtered by the
caller's row conditions.

#### `POST /api/databases/{db}/edge-tables`

Create an edge table: two `Int64` columns, the source and the destination node ids (and the `rlsColumn`, when given). An edge
table stores every column it has (ADR 0027): add **property** columns with `POST …/tables/{name}/columns` — a scalar or an array — and write them with the [bulk load](../guides/bulk-load.md) or `POST …/tables/{name}/rows`. What each
write path stores in them is under [`POST …/edges`](#post-apidatabasesdbtablesnameedges) below.

| Field | Type | Required | Description |
|---|---|---|---|
| `name` | string | Yes | The edge table's name. |
| `srcColumn` / `dstColumn` | string | Yes | The source and destination columns' names. |
| `edgeLabel` | string? | No | A label for the table's edges. |
| `storeCsc` | bool | No | Also keep the reverse (destination → source) index, which lets a shortest path search from both ends. Default `false`. |
| `srcIsPartitionKey` | bool | No | Make the source column the partition key. |
| `rlsColumn` | string? | No | Adds a nullable `String` column (for example `org`), for a statement's `where` to compare. |

The column names (`srcColumn`, `dstColumn`, `rlsColumn`) are unique without case: two equal without case are
`400 INVALID_REQUEST`, naming both, and no table is made. Before, the table was made with both, which a write and a policy
statement read as one column.

Needs an unconditional `write` statement on `<db>/table/*` (the table is named in the body, so a statement on that one table does not cover it). `400 INVALID_REQUEST` for a missing field, `400 REQUEST_MEMBER_UNKNOWN` for a security
member (**BL-1464, 0.16.0**); `409 TABLE_EXISTS` when the name is taken.

```json
{ "name": "follows", "srcColumn": "src_id", "dstColumn": "dst_id", "edgeLabel": "follows", "storeCsc": true }
```

#### `POST /api/databases/{db}/tables/{name}/edges`

Insert edges: `srcs[i]` → `dsts[i]`. The two arrays must be non-empty and the same length (`400 INVALID_REQUEST` otherwise);
`edgeLabels`, when given, holds one label per edge. The answer carries the write's consistency `token`.

This route carries the source, the destination and the label, and nothing else. A **property** column — any
other column of the table — reads **`null`** in an edge inserted here, buffered and after the flush. A property that cannot read
`null` — `NOT NULL`, with a `default`, or computed on write (`derived`, an identity, a server-time stamp, `autoIncrement`) — makes
the route refuse the whole call before anything is written: `400 INVALID_REQUEST`, the message naming the columns:
`Edge table 'follows' has column(s) 'weight' that an edge insert (POST …/edges) cannot fill: NOT NULL, with a default, or computed on
write. Insert these edges through POST …/rows, which takes every column.` Write such edges with `POST …/tables/{name}/rows` (or a
bulk load), which take every column. Before, this route stored the column type's default — `0`, `false`, an empty GUID — in every
property, `null` only in a string. The `rlsColumn` of `POST …/edge-tables` is nullable with no default, so it reads `null` and is
never refused.

```json
{ "srcs": [1, 1, 2], "dsts": [2, 3, 3] }
```

```json
{ "edgesInserted": 3, "token": "…" }
```

An edge insert waits for its **write concern** as a row insert does: the edge table's, else its
database's. On a replica-set member a `majority` / `all` concern is acknowledged only once that many members hold the edges durably, and
the answer carries `writeConcernStatus` (as an insert's); one not achieved in time is `504 WRITE_CONCERN_TIMEOUT` by
`onWriteConcernTimeout` — the edges are written, do not re-send them as unwritten. Before, the answer was sent before any replica held them.

Every edge must satisfy the `where` of the caller's `write` statements, checked on the source and destination columns as stored: else `403 AUTH_ROW_DENIED`, and none of the batch is written (**BL-1204, 0.9.0; BL-1464, 0.16.0**).

#### `POST /api/databases/{db}/tables/{name}/edges:traverse`

Breadth-first traversal: every node one hop from `startNodeId` (`hops`, default `1`), each once, the start node not included.
(**Freeze-1, next train**) A `hops` above `1` is refused `400 INVALID_REQUEST`, the message naming `hops` and `edges:khop`, which answers several hops;
it answered `500 INTERNAL_ERROR` ("Traversal failed.") before. A traversal of several hops may come later, with graph's own decision. Only the edges the `where` of the caller's `read` statements admits are followed. (**BL-1279, 0.9.0; BL-1464, 0.16.0**)

(**MemExact, next train**) A traversal counts what it holds — the nodes it visited, each hop's frontier and the edges it read (a shortest
path also each node's parent) — against the request's memory as it grows. Past it the request is refused `503 MEMORY_BUDGET_EXCEEDED`
with `Retry-After`, or `400 STATEMENT_TOO_LARGE` when the traversal alone passes what one request may hold on an idle server, the message
naming its `traverse` stage; the server goes on.

```json
{ "startNodeId": 1, "hops": 1 }
```

```json
{ "neighborIds": [2, 3], "executionMs": 1 }
```

#### `POST /api/databases/{db}/tables/{name}/edges:khop`

The k-hop neighbourhood: every node reachable from `startNodeId` within `k` hops (`k` > 0), with its smallest hop distance
(from 1; the start node not included), ordered by distance and then node id. The answer is column arrays: `nodeIds[i]` is at
`hops[i]` hops (**Lead S12, 0.6.0; breaking**: it was `"nodes": [{"nodeId", "hops"}]`, one object per node). Only the edges the `where`
of the caller's `read` statements admits are followed. (**BL-1279, 0.9.0; BL-1464, 0.16.0**) Its memory is counted and refused as a
traversal's (above; **MemExact, next train**).

```json
{ "startNodeId": 1, "k": 2 }
```

```json
{ "nodeIds": [2, 3, 4], "hops": [1, 1, 2], "executionMs": 1 }
```

#### `POST /api/databases/{db}/tables/{name}/edges:shortest-path`

The shortest path from node `a` to node `b`: the node ids along it, both ends included, or `[]` when there is none. A table
created with `storeCsc: true` is searched from both ends. Only the edges the `where` of the caller's `read` statements admits are
followed. (**BL-1279, 0.9.0; BL-1464, 0.16.0**) Its memory is counted and refused as a traversal's (above; **MemExact, next train**): a
search with no path to find reads every node it can reach, so on a large graph it can be refused where it found nothing.

```json
{ "a": 1, "b": 4 }
```

```json
{ "path": [1, 3, 4], "executionMs": 1 }
```

**Errors:** on the routes under `tables/{name}`, `404 TABLE_NOT_FOUND` for an unknown table or column and `400 INVALID_REQUEST` for
an operation the table does not support (for example a traversal of a table that is not an edge table); on every route, the
capacity refusals every endpoint answers (`503` + `Retry-After`).

---

### Health Endpoints

#### `GET /`

Service information.

**Response:**

```json
{
  "service": "Aouda Server",
  "version": "0.1.0",
  "status": "running",
  "tables": 5,
  "databases": 2
}
```

A browser (an `Accept` that prefers `text/html`) gets the same facts as an HTML status page; `?format=json` asks for the JSON whatever
the `Accept`. It needs no credential.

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
| `materializedQueries` | no | each open database's materialized queries (`aouda.materialized.lag_ms`, `queued_updates_count`) | the largest lag or the most queued updates of any one database is over `MqLagDegradedMs` / `MqLagUnhealthyMs` or `MqQueueDegradedDepth` / `MqQueueUnhealthyDepth`; the reason names the database. Also `degraded` for as long as a dropped update is on record (BL-427). (**MqConverge, next train**) Also `degraded` while any query has started **three whole rebuilds in thirty minutes on the engine's own account** (a rebuild loop; fixed constants, no setting; a `create` or a client's `:refresh` — causes `create`, `refresh`, `skipLoad` — does not count, **MqConverge, next train**): the reason names the query with the most and its database, and says how many queries loop; it clears once the window passes with fewer, and the query's `rebuilds.byCause` says why. The `unhealthy` thresholds outrank it. `details` has `db:<name>` for each database with queries — with its `rebuildLoops` and (**MqConverge, next train**) `maintenance`: `appliesRefusedForCapacity`, `commitsTooLargeToApply`, `seedsNotAdmitted`, `applyOverdrawMaxBytes`, `applyWalWaits`, `applyReserveBytes`, `applyReserveHeldBytes`, `applyReserveAdmissions`, `rebuildsRefusedForGood`, `heapDriveWaits`, `requeuedRebuildsAbandoned` (since the database opened) — and `rebuildLoops` in all |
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

The response is large and has grown with every memory-related release; this section documents the **hot-tier fields** added in P53. For what the rest of the fields mean and what to do about them, see [Sizing](../guides/sizing.md). All P53 fields are **additive**: no existing field changed meaning, and reading them changes no behaviour.

**Top level** (the process as a whole):

| Field | Type | Meaning |
|---|---|---|
| `hotArrivalBytesPerSecond` | number | Resident hot bytes **created** per second, summed across every database — flushes, promotions, segment loads. |
| `hotDrainBytesPerSecond` | number | Resident hot bytes **released** per second by hot→cold demotion, across every database. |
| `hotDrainStalled` | boolean | `true` when any database's drain **tried and failed** in the last sampling interval. |
| `processHotCeilingBytes` | integer | The hot ceiling across every open database. **Not** the sum of the per-database ceilings: each database's ceiling has a 32 MB floor, so that sum grows with the database count and can exceed what the runtime will commit. |
| `processHotResidentBytes` | integer | Resident hot bytes across every open database — the figure `processHotCeilingBytes` bounds. (**MemExact, next train**) A hot segment's bytes are the pages it holds in the database's `hot-tier` account, exact; they were an estimate (a loaded segment its file's length). |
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
formula in every deployment — see [Sizing](../guides/sizing.md#the-buffering-thresholds-are-one-formula-in-every-deployment-workloadcore-s17-030).
To see room the ledger does not hold, read `managedHeapBytes`, `ledgerBytes`, `untrackedHeadroomBytes` and `rssBytes`.

#### The ledger: leases and consumer charges (**WorkloadCore, 0.3.0**)

The governor's ledger covers every holder the engine keeps on purpose. Besides the reservations (`reservedBytes`, by category
in `reservedByCategory`), each database charges its caches, registries and queues to it as **consumers**: the page cache, the
bloom store, segment handles, cold segment metadata, catalog shards, flushed hot segments, change rings, materialized-query
update queues, the sparse primary-key index, the L3 key map, graph buffers, and what a table keeps between merges.
Consumer charges are sampled on the governor's reconciliation tick (every 10 s) and on every pass of the memory broker — except the
page cache's, which is not sampled (**MemExact, next train**): it is the pool pages its account holds, exact at every page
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
| `reservedByCategory` | per database | object | `reservedBytes` by category: `HraAppend`, `HotLoad`, `RecoveryWindow`, `PkIndexLoad`, `Transient` (reads, bulk-load ingest buffers, materialized-query applies, repairs and passes: the transient pool `T15` sizes a read's ceiling and a load's buffer against it), `ResidentQueryState`, and `BatchBuild` (**MqConverge, next train**: a materialized query's batch build — its workers' grants, the room its output draws and its result write — which until then was charged to `Transient`, so a build read as many times the pool and left a load beside it at its 8 MiB floor). Zero entries may be omitted. |
| `chargedByConsumer` | top level, per database | object | `chargedBytes` by consumer: `PageCache`, `BloomFilters`, `SegmentHandles`, `ColdMetadata`, `CatalogShards`, `HotSegments`, `ChangeRings`, `MqUpdateQueues`, `SparsePkIndex`, `L3KeyMap`, `HraScratch`, `BulkLoadQueues` (bulk-load slices queued past a refused reservation), `PasswordHashing` (password hashes running now: Argon2id holds 64 MiB per sign-in or password set while it runs), `UnitWorkingMemory` (a unit of work's own working memory while it runs: a cold segment's keys read back to index it, an update's copy of the table's buffered rows; counted when a reservation is decided since **WorkloadCore S06**) (both **WorkloadCore, 0.3.0**), `KeyMaps` (the cold key maps) and `L2KeyCaches` (the write buffer's and hot segments' key caches) — each its database's account's pool pages, `key-maps` and `key-cache`, exact; neither takes a `PkIndexLoad` reservation any more (**MemExact, next train**). Zero entries are omitted. |
| `ledgerBytes` | top level, per database | integer | `reservedBytes + chargedBytes`: the whole ledger. |
| `releasableBytes` | top level, per database | integer | What the consumers could release now by dropping cached data or demoting (re-read from disk on next use), at the last sample. Part of `ledgerBytes` (it may cover a loaded hot segment's reservation). (**MemExact, next train**) The page cache's part is its pages, read when the response is built, as `ledgerBytes` is, rather than at the last sample: a page the cache takes is room for a reservation at once, and releasing the cache makes no room that was not already counted. |
| `liveHeapAtLastGen2Bytes` | top level | integer | The live heap of the most recent gen-2 collection (below), recorded when it ended (**WorkloadCore, 0.3.0**). `0` before the first. |
| `ledgerAtLastGen2Bytes` | top level | integer | `ledgerBytes` as it stood when that collection ended, consumer charges sampled then. |
| `untrackedAtLastGen2Bytes` | top level | integer | `liveHeapAtLastGen2Bytes − ledgerAtLastGen2Bytes`, never negative: the live heap the ledger did not hold, both read at the same collection. |
| `lastGen2Index` | top level | integer | The collection's index (`runtime.lastGen2.index`), so a reader can keep one row per collection. |

#### The heap is the ceiling for maintenance (**MqConverge, next train**)

Under a GC hard limit the governed budget (`governedBudgetBytes`) is at most the hard limit less the GC's measured overhead, never
below half the configured budget (see [sizing](../guides/sizing.md)). That floor is the foreground's: a client's write, a read, an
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
| `heapFit.maintenanceRoomBytes` | top level | integer | The room a maintenance grant is tested against now, before what the ledger already holds: the smaller of the ceiling and the line, less the held reserve, the apply reserve, the maintenance reserve (**MqConverge B2, next train**) and `heapFit.maintenanceUntrackedBytes`. (**MqConverge, next train**) Of the apply and maintenance reserves only the part their pots do not hold is subtracted, and of the held reserve only the part no small write on the ledger holds: a grant a pot serves and a small write the reserve admitted are already on the ledger, so the room rises by what they hold and the free room (this less the ledger) counts each held byte once. |
| `heapOutOfMemoryByComponent` | top level | object | Heap out-of-memory errors since the server started, each counted once, by the engine component that was allocating when it was thrown (not again where an `await` or a catch passed it on) (`other` past 64 names, `unattributed` with none). An out-of-memory error lands on whoever allocates next: this says where the heap ran out, not what filled it. |
| `minimumCeiling.minimumBytes` | top level | integer | (**MqConverge, next train**) The smallest explicit ceiling at which a heavy materialized-query load ran without the process dying, for this server's GC shape (the [sizing guide](../guides/sizing.md)'s minimum: 1.5 GiB on 16 cores, carried to other core counts by the GC's working room). |
| `minimumCeiling.ceilingBytes` | top level | integer | The ceiling it is judged against: the one in force (`serverMaxBytes`, after a live resize, and capped by the process's cgroup where that is lower — `budget` below, **MemExact, next train**). |
| `minimumCeiling.ceilingIsExplicit` | top level | boolean | Whether the ceiling is the operator's (`Aouda:Memory:MaxTotalRamBytes`, `--max-memory`, or a live resize, persisted or not) rather than derived from the host. A derived ceiling is never judged; the cgroup's cap (`budget.source` `memory.max` / `memory.high`) leaves it as it was (**MemExact, next train**). |
| `minimumCeiling.materializedQueries` | top level | integer | The materialized queries the open databases hold. |
| `minimumCeiling.below` | top level | boolean | `true` when an explicit ceiling is under `minimumBytes` and at least one materialized query is defined. The server then logs a warning at start and at every create of a materialized query; it refuses nothing. |

#### The governed budget follows the runtime's reserve (**BL-1007, next train**)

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
client recover are admitted while the rest waits. (**MqConverge, next train**) A small write the reserve admitted is on the ledger and counted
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
- (**MemExact, next train**) `heapHardLimitBytes` is `T4'`, the managed heap's limit **the server sheds at** (its memory broker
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

#### The readings and the budget's source (**MemExact, next train**)

Three blocks on `GET /api/server/memory`, absent from an older server:

**`reconciliation`** — three readings taken every sampling tick (10 s), each with its tolerance and its breaches since start (a breach
is also logged as a warning, at most one a second):

| Field | Type | Meaning |
|---|---|---|
| `reconciliation.pool` | object | The page pool's own arithmetic: `exact`, `committedBytes`, `usedBytes`, `creditBytes`, `deferredBytes`, `freeBytes`, `quarantinedBytes`, `orphanBytes`, `returningBytes`, `differenceBytes`, `errors` (strings), `breaches`. Tolerance **0**: `differenceBytes` is 0 and `errors` empty, always. |
| `reconciliation.kernel` | object | The kernel's count of the pool's memory against its committed bytes: `method` (`pagemap`, `smaps`, or `weak` where the OS has no per-mapping count — Windows), `committedBytes`, `residentBytes`, `swappedBytes`, `gapBytes`, `toleranceBytes` (one 2 MiB extent), `withinTolerance`, `breaches`. |
| `reconciliation.process` | object | Anonymous RSS against the pool + the GC's resident memory + the runtime's native memory: `method` (`smaps`, or `weak`), `rssAnonBytes`, `poolResidentBytes`, `gcCommittedBytes` (what the runtime counts against its heap limit: the GC's committed bytes and its card, brick and mark tables (**MemExact, next train**) — reported, not subtracted), `gcResidentBytes` (the GC's resident memory: its regions range and its card, brick and mark tables, read from `smaps` at this sample — the term), `gcRun` (how the GC's memory was found: `reservations` — the GC's regions range and its tables' reservation — or `adjacent`, the unnamed mappings next to a managed object, for a GC without a regions range — or `none`, the reading then `weak`; null when no walk was taken), `runtimeBytes` (read from `smaps` at this sample, every 10 s: `runtimeStacksBytes`, `runtimeCodeBytes`, `runtimeMallocBytes`, `runtimeOtherBytes`), `runtimeHighWaterBytes` (its highest over the last ten minutes — what the heap's limit leaves room for), `unexplainedBytes` (`rssAnonBytes − poolResidentBytes − gcResidentBytes − runtimeBytes`; negative when the terms count more than the process holds; reported, not a breach), `toleranceBytes` (`max(16 MiB, 2 %)` of the configured total), `withinTolerance`, `breaches`. |
| `reconciliation.atUtc` | string | When the readings were taken. |

**`budget`** — the effective total and where it came from ([sizing](../guides/sizing.md#the-budget-follows-the-cgroup-memexact-next-train)):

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
of any size are returned to the operating system first, **MemExact, next train**) — the cgroup's headroom, or the operating system
refusing to commit memory or to map the pool's reservation, as under `vm.overcommit_memory=2` (**MemExact, next train**)) is
refused **503 `MEMORY_BUDGET_EXCEEDED`** with a `Retry-After`, as every memory refusal is.

#### `GET /api/server/memory/accounts` (**MemExact, next train**)

The server's memory as a tree of accounts with exact numbers. Server-admin only, like the rest of `/api/server/*`. Every byte the
server's page pool holds belongs to exactly one account and a parent's bytes are the sum of its children's; the reservations and
charges of the parts not yet on pages are accounts too, each saying what its number is (`basis`).

| Field | Type | Meaning |
|---|---|---|
| `configuredBytes` | integer | The configured (or derived) `MaxTotalRamBytes`. |
| `process.rssAnonBytes` / `process.runtimeBytes` / `process.managedCommittedBytes` / `process.heapHardLimitBytes` | integer | The process's anonymous RSS, the runtime's native memory (its high-water), the GC's committed bytes and the heap's hard limit `T4'`. |
| `process.runtimeHeapLimitBytes` (**MemExact, next train**) | integer | The limit the .NET runtime itself is bound to, where an allocation throws: a backstop above `T4'` by the GC's working room, kept inside the container's limit when one is read. `T4'` is where the server sheds memory; this is where the runtime would stop. Equal to `heapHardLimitBytes` when no limit is bound. |
| `pool` | account | The pool's root and every account below it (below). |
| `reserves` / `databaseReserves` | array / object | The server's reserves and each database's (`name`: `foreground`, `apply`, `maintenance`; `bytes`, `heldBytes`). |
| `admission.waiters` | array | Every request waiting for memory now, in order: `workClass`, `database`, `kind` (`grant`, `admission`), `minimumBytes`, `desiredBytes`, `category`, `sinceUtc`, `waitedMilliseconds`, `place` (1 is the head of its class), `aheadBytes`, `blockedBy` (`root`: the process's room; `ownCap`: its database's cap), `pot` (`maintenance`, `apply` or null). |
| `admission.counters` | array | Per class since start: `waits`, `waitMilliseconds`, `refusals` (waits that ended `503 MEMORY_BUDGET_EXCEEDED`), `waiting`. |
| `reconciliation`, `budget` | object | As on `GET /api/server/memory` (above). `reconciliation` and `process.rssAnonBytes` / `runtimeBytes` / `managedCommittedBytes` are the readings of the last sampling tick (every 10 s), not taken for the request (**MemExact, next train**): `reconciliation.atUtc` says when, and `timestamp` less it is their age. A request walks the process's memory map only before the server's first tick (and keeps that reading for the next request), so polling the endpoint faster than the tick costs the server nothing and returns the same readings until the next tick. `process.heapHardLimitBytes` and `process.runtimeHeapLimitBytes` are the limits in force when the response is built. |
| `timestamp` | string | When the tree was read. |
| `residency` | object | (**MemExact, next train**; ADR 0083 `D-5`) Per database, every table with a [residency declaration](#residency-per-tier) or bytes on a tier: `table`, `tableId`, `tiers` (below). |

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
`database`: sums; `pages`: an owner's pages, exact — the page cache's `page-cache` account under each database, whose `consumer` is `PageCache` (**MemExact, next train**), and the hot tier's `hot-tier` account, whose `consumer` is `HotSegments` (**MemExact, next train**: no `consumer.HotSegments` sampled account any more), and the write buffer's `write-buffer.<class>` accounts, whose `category` is `HraAppend` and `workClass` the class that wrote the rows (**MemExact, next train**: every column of the buffer, exact), a running query's `query-state.<n>` account (kind `operator`) and its `query-spill.<n>`, under the read's own `read.<n>` account (kind `owner`, `category` `Transient`, `workClass` the read's class: its reservations and its pages, charged as the larger of the two) — its `group`'s tables, its `distinct`'s set and its join builds, exact, closed when the query ends (**MemExact, next train**), and a table's `flush` account (`table.<id>/flush`), whose `category` is `Transient` and `workClass` `Maintenance` (**MemExact, next train**: the segment a flush that seals cold builds, exact, given back as soon as the cold segment is written; it was on the write buffer's account), and the key read-back's `key-build` account, whose `consumer` is `UnitWorkingMemory` (**MemExact, next train**: the keys of a segment whose key sidecars are being written or rebuilt, or whose key map is being decoded, exact, empty between builds), and the segment writers' `segment-write` account, whose `consumer` is `UnitWorkingMemory` (**MemExact, next train**: the fixed-width page buffers of a cold merge, a bulk load's segment writes and an edge flush — the page being built and the pages queued for a parallel write — and a text column's values as UTF-8, what each page is encoded into, a page copied whole from a source segment and the values a copied page's footer or a computed column's fill decodes, exact, given back as each set of pages is written, empty between writes), and a backup's `backup-read` account, whose `consumer` is `UnitWorkingMemory` (**MemExact, next train**: the 1 MiB read buffer of each file a backup hashes, given back after the file), the `merge-read` account, whose `consumer` is `UnitWorkingMemory` (**MemExact, next train**: the input pages a cold merge reads that the page cache does not keep, and each input page's fixed-width values and array cells decoded for the merge; a bulk load's merge pass reads onto its own `bulk.merge-read` account under the load's grant instead, or `bulk.merge-read.short` under the database when the grant cannot cover it, closed when the pass ends — a page each input's text column holds while its rows are merged, the others while they are decoded — given back once read), the `page-read` account, whose `consumer` is `UnitWorkingMemory` (**MemExact, next train**: a page the page cache does not keep, read by a reader that names no account of its own — a scan, the deferred pass, a type change's check, a column rewrite, a derived column's fill, a promotion, the scrubber's frame check — held while it is decoded, given back after), and the `row-identities` account, whose `consumer` is `UnitWorkingMemory` (**MemExact, next train**: a flush's row identities, 8 bytes a row flushed, held while the flush runs and, in a restart's replay, until the replay ends); a write's own state — its bound columns, keys, pending rows and log record — is on its `write-buffer.<class>` account while it runs (**MemExact, next train**); `grant`: a running unit's granted memory — its minimum and its limit; `lease`: a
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
| `mqRebuildScans` | object | What whole-query materialized-query rebuild scans have read, **once per scan** (**MqConverge, next train**): `scans` (scans that started reading; one scan serves every query rebuilt with it), `rowsStreamed` (source rows the scans streamed, counted as they stream, so a scan that failed or was refused part-way shows what it read), `rowsDecoded` (rows decoded from row groups, added when a scan finishes), and `bySource` — the same per source table, keyed by table name and summed over databases. A query's own `amplification.rebuildSourceRowsScanned` credits a shared scan to every query in it, so the sum over a table's queries is a multiple of what was read; `rowsStreamed` is what was read. `batchBuilds` (in the totals and in each `bySource` entry; **MqConverge, next train**) says whether the batch builds read on the workers they were granted, summed over the builds that finished their fold (a build that fails, is refused for memory or is cancelled part-way adds nothing here; the rows it streamed still count in `rowsStreamed`): `builds`, `workers` (the workers granted, each build's share of the cores), `scanWorkers` (the workers the build's scan fanned out to: fewer when the CPU grant, the memory or a small source allowed fewer), `workersThatRead` (workers that folded at least one row), `morsels` (row groups the workers began), `busiestWorkerMorsels` (each build's busiest worker's, summed: ÷ `morsels` is the busiest worker's share, about 1 ÷ the workers when they share the scan and 1 when one worker read everything) and `readOnOneWorker` (builds whose scan fanned out to two workers or more over two row groups or more and whose every row group one worker read). Counters since process start: take the difference of two readings. |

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

SDK: `client.admin.server.shutdown()` ([TypeScript client](../clients/typescript.md)).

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
  `docker compose build`), whose context leaves `.git` out. (**MqConverge, next train**) The published image carries its commit: the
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
| ~~`aouda.materialized.spill_bytes`~~, ~~`aouda.materialized.spill_ceiling_bytes`~~ | — | — | **Removed (MqConverge, next train)** with the in-memory build whose spill they measured: every rebuild is a batch build ([Materialized queries §2.11b](../guides/materialized.md#211b-what-a-rebuild-costs-and-what-bounds-it)) |
| `aouda.materialized.updates_dropped_total` | counter | — | updates lost (the query is marked stale) |
| `aouda.materialized.update_errors_total` | counter | — | updates that failed |
| `aouda.materialized.rebuilds_total` | counter | `result` | builds and rebuilds that ended: `completed` or `failed`. (**MqConverge, next train**) A rebuild its caller cancels, which leaves its query as it was, is neither. |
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

### Backup and restore admin routes

All routes live under `/admin/backup/`. Like every `/admin/*` route they need `admin` on the server auth database (**BL-1466, 0.13.1**; the action and resource of each route are [Route actions](#route-actions)).
A backup is one **set**: every database of the server, the auth database first, committed by a set record written last. Every example below is a response captured from a running server, trimmed where an array repeats (a `pitr` entry per member).

#### Summary

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/admin/backup/trigger` | Back up every database as one set; with `async: true`, answer at once with the job |
| `GET` | `/admin/backup/jobs/{id}` | A backup job: phase, progress, outcome |
| `GET` | `/admin/backup/runs` | The run history |
| `POST` | `/admin/backup/destination:test` | Write, read back and delete a probe at the destination |
| `GET` | `/admin/backup/list` | List the sets |
| `GET` | `/admin/backup/{id}` | One set, with each member's cut and branches |
| `POST` | `/admin/backup/restore/{id}` | Restore a set: exactly, or with a `targetTime` in the body |
| `POST` | `/admin/backup/restore` | Restore by `backupId` and/or `targetTime` |
| `POST` | `/admin/backup/prune` | Apply the retention policy; a dry run unless `execute` is `true` |
| `GET` | `/admin/backup/retention` | The saved retention policy |
| `PUT` | `/admin/backup/retention` | Save the retention policy |
| `GET` | `/admin/backup/schedule` | The backup schedule, its next run and the last run |
| `PUT` | `/admin/backup/schedule` | Update the schedule |

#### The error envelope

Every error the backup controller raises is a JSON body with `error` (the message), a `code` from the list below, `details` (or `null`) and **`remedy`, a string that says what to do** (`remedy` on these routes is a string, not the object other routes use). Two kinds of error on these routes do not come from it: a refused key (401 / 403) has the authentication envelope (`error` is the code, `remedy` an object), and a capacity refusal (`MEMORY_BUDGET_EXCEEDED`, `WAL_CAPACITY_EXCEEDED`, 503) has the server's general one. A message that carries a database name or a path is redacted where it names a key-shaped value.

```json
{"error":"Backup 'nope' not found.","code":"BACKUP_NOT_FOUND","details":null,"requestId":null,"remedy":"List the backups (GET /admin/backup/list) and name a set that is listed, or a target time after a complete set's cut."}
```

| Code | Status | Raised by |
|------|--------|-----------|
| `BACKUP_IN_PROGRESS` | 409 | trigger, restore, prune: another backup, restore or prune is running; restore also while a declaration reload runs; restore also while a drop of a database it restores is still finishing after the restore's 30 s wait (nothing was changed; retry when the drop has ended — **Freeze-1, next train**); `DELETE /api/databases/{db}` while a restore of that database runs (nothing was changed; drop it when the restore has ended — **Freeze-1, next train**) |
| `BACKUP_NOT_FOUND` | 404 | `{id}`, restore: no such set, or no complete set at or before `targetTime` |
| `BACKUP_SET_INCOMPLETE` | 409 | restore: the set has no completion record, or a member has no manifest |
| `BACKUP_SET_REFUSED` | 400 | restore: the set record is of another version or damaged |
| `BACKUP_MANIFEST_REFUSED` | 400 | restore: a member's manifest is of another backup format (`found=<n> expected=6 backup=<id> path=<manifest>`; a 0.18 backup is `found=5`; a 0.17 backup is `found=4`). A set taken before this release has no set record and gets `BACKUP_SET_INCOMPLETE` first |
| `BACKUP_DESTINATION_UNAVAILABLE` | 400 / 503 | 503: an `azure://` or `gcs://` destination, a provider that is not registered, a destination that cannot be reached; 400: restore, a member's backup cannot be read |
| `BACKUP_ENGINE_NOT_READY` | 503 | the engine is not initialised yet |
| `BACKUP_REQUEST_INVALID` | 400 | restore with neither `backupId` nor `targetTime` |
| `BACKUP_TARGET_TIME_INVALID` | 400 | `targetTime` in the future, or at or before the set's cut; or the set is exact-restore-only (a member recorded no WAL root) |
| `PITR_WINDOW_UNAVAILABLE` | 409 | the local WAL and the archive do not cover the window, or an archived segment of it is not the whole segment its manifest entry spans (cut short, damaged or longer; the message names its seq), or the window replays a bulk load the archive holds no files for (the node that archived it no longer held them; the message names the job and its commit time — **MqConverge, next train**); every member's window is checked before any engine stops, so nothing was changed — except for a segment that can only be read when it is staged: the member's files were restored by then, and the message ends `The database '<db>' refuses to open (RESTORE_INCOMPLETE) until a restore of it completes.` |
| `PITR_BULK_LOAD_UNAVAILABLE` | 409 | a bulk load committed before the target has no files in the store or the archive |
| `PITR_KEYLESS_DELETE_UNRESOLVED` | 409 | (no longer sent — a table without a primary key restores exactly to any target) a delete of a keyless table's row that the restore cannot apply |
| `PITR_FAILED` | 500 | staging or replay failed; the database is quarantined (`POST /api/databases/{db}/unquarantine` after the cause is fixed) |
| `BACKUP_RESTORE_FAILED` | 500 | any other failure in a restore |
| `BACKUP_BLOB_DAMAGED` | 409 | restore: a blob of the set or the WAL archive does not match its key (its SHA-256 or its length); the message names the file, the database and the set, and the members already restored. Nothing was written under that file's name; the database the restore stopped in, if the restore had started changing it, is quarantined with `RESTORE_INCOMPLETE` until a restore of it completes — the message says which |
| `RESTORE_LEAVES_NO_OPERATOR` | 409 | restore (exact and point in time): the set's server auth database — judged on its restored, replayed copy, at a point-in-time restore's target — holds nobody who can sign in and operate the server: no enabled principal that holds `manage` on `server`, or none of them with a credential that signs in by itself (a stored key neither revoked nor expired, a password, an OIDC trust; a limited or a derived key does not count). The message names the set and the auth database and counts what it found (never a name or a key id), and says `Nothing was changed: sign-in is unaffected.` Not answered when the server's declaration declares an operator in `server.principals` and the node accepts writes (the converge after the restore writes it). Remedy: declare such an operator and restart, then restore again; or restore another set or target; or restore offline (`aouda backup restore --to`) and start that directory with the declaration |
| `BACKUP_FAILED` | 500 | a backup or prune failed for another reason; no set was committed |
| `BACKUP_SCHEDULE_INVALID` | 400 | `PUT schedule` with a cron expression that is not five fields |
| `BACKUP_RETENTION_INVALID` | 400 | `PUT retention` out of range, or `prune` with no policy saved |
| `BACKUP_FENCE_TIMEOUT` | 503 | the backup could not take its fence within 5 seconds |
| `BACKUP_BUFFERS_UNSEALED` | 503 | a write buffer could not be sealed for the backup |
| `BACKUP_BRANCH_UNAVAILABLE` | 409 | a branch could not be captured |
| `BACKUP_DATABASE_NOT_OPEN` | 409 | backup: a registered database is not open — listed in `Aouda:SkipDatabases`, or quarantined; the message names it and why, and no set was taken (it was `400 BACKUP_DESTINATION_UNAVAILABLE`) |
| `WRITE_CONCERN_TIMEOUT` | 504 | restore, on a replica set's primary: the restore replaced the set's replicated databases on this member and a majority did not acknowledge the roots the message names in time |
| `BACKUP_JOB_NOT_FOUND` | 404 | `jobs/{id}`: the server process does not know the job — a process keeps its running job and its newest 20 finished ones in memory, and a restart forgets them; the run history (`GET /admin/backup/runs`) has every finished run by the same id |
| `REPLICA_SET_ROOT_BUDGET_EXCEEDED` | 409 | restore, on a member of a replica set: restoring the set makes each of its databases a new replicated root (a replaced database's old one is kept dropped beside it), and that would make a member hold more than the set's root budget (the status route's `rootBudget`). Decided before anything is probed, staged, dropped or stopped: nothing was changed. Remedy: drop a replicated database you no longer need, then restore again; or restore offline (`aouda backup restore --to`) |

#### `POST /admin/backup/trigger`

Back up every database of the server as one set. Returns when the set is committed — or, with `async: true`, as soon as the backup is
admitted.

**Request body** (optional):
```json
{
  "destination": "./backups",
  "incremental": true,
  "baseBackupId": null,
  "async": false
}
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `destination` | string? | null | Override the destination. Null: the schedule's destination, else `Aouda:Archive:Destination`, else `<data path>/backups` |
| `incremental` | bool | true | false = full backup |
| `baseBackupId` | string? | null | Specific base backup ID; null = most recent |
| `async` | bool | false | true = answer `202` with the running job (below) once the backup is admitted; follow it with `GET /admin/backup/jobs/{id}`. An older server refuses the member (`400 REQUEST_MEMBER_UNKNOWN`) |

**Response** (`202 Accepted`):
```json
{
  "backupId": "backup-2026-11-21-150259-e1638d21",
  "createdUtc": "2026-11-21T15:02:59.4266741+00:00",
  "basedOn": null,
  "totalBytes": 87871,
  "newBytes": 87871,
  "fileCount": 53,
  "newFileCount": 53,
  "blobsUploaded": 53,
  "blobsSkipped": 0,
  "durationSeconds": 0.367
}
```

The counts are totals over the members. An incremental backup records its base in `basedOn`.

**Response with `async: true`** (`202 Accepted`) — the job, running (the shape of [`GET /admin/backup/jobs/{id}`](#get-adminbackupjobsid)):
```json
{
  "jobId": "job-20261201-100000-0123456789abcdef",
  "state": "running",
  "trigger": "manual",
  "startedUtc": "2026-12-01T10:00:00+00:00",
  "endedUtc": null,
  "progress": { "phase": "starting", "databasesTotal": 0, "databasesDone": 0, "filesTotal": 0, "filesProcessed": 0, "bytesTotal": 0, "bytesProcessed": 0 },
  "result": null,
  "error": null
}
```

The refusals below are answered the same way with or without `async`, at once: a backup that was not admitted is never a job. A failure
after admission is the job's `error`. There is no cancel (**BL-1773**); a server that stops cancels a running job and waits for it,
within its stop timeout, before it closes the databases — the job ends `failed` and its run is saved in the history.

**Errors:**

| Status | When |
|--------|------|
| 400 Bad Request | `BACKUP_DESTINATION_UNAVAILABLE`: the destination path cannot be created or accessed |
| 409 Conflict | `BACKUP_IN_PROGRESS`, `BACKUP_BRANCH_UNAVAILABLE`, or `BACKUP_DATABASE_NOT_OPEN`: the set takes every registered database, and one is not open (in `Aouda:SkipDatabases`, or quarantined) — open it or drop it, then retry |
| 503 Service Unavailable | `BACKUP_FENCE_TIMEOUT` or `BACKUP_BUFFERS_UNSEALED` (retry); `BACKUP_DESTINATION_UNAVAILABLE` for `azure://` / `gcs://` (**S3 is supported**) or a provider that is not registered; `BACKUP_ENGINE_NOT_READY`; (**BL-944, 0.4.0**) a backup refused for capacity (`MEMORY_BUDGET_EXCEEDED` / `WAL_CAPACITY_EXCEEDED`, with `Retry-After`) |
| 500 Internal Server Error | `BACKUP_FAILED` |

#### `GET /admin/backup/list`

List the sets at the configured destination, newest first.

**Response** (`200 OK`):
```json
{
  "backups": [
    {
      "backupId": "backup-2026-11-21-150259-e1638d21",
      "createdUtc": "2026-11-21T15:02:59.4266741+00:00",
      "basedOn": null,
      "totalBytes": 87871,
      "newBytes": 87871,
      "fileCount": 53,
      "newFileCount": 53,
      "databases": ["_serverauth", "_settings", "shop"],
      "pitrEligible": true,
      "complete": true,
      "members": [
        { "database": "_serverauth", "pitrEligible": true },
        { "database": "_settings", "pitrEligible": true },
        { "database": "shop", "pitrEligible": true }
      ]
    }
  ],
  "warning": null
}
```

- `complete` is `true` when the set's record is present, reads whole, and every database it names has its manifest. An incomplete set is listed and is never restored (`BACKUP_SET_INCOMPLETE`); its `pitrEligible` is `false`. A set taken before this release has no record and lists incomplete.
- `refused` appears (a string) when the set's record could not be read: another version, or damaged.
- `members[].pitrEligible` is `true` when that database's manifest recorded the WAL-root incarnation a point-in-time restore needs. `pitrEligible` on the set is `true` only when every member is. A database without a WAL (`unlogged`, `memory`) has no incarnation, and its backups are exact-restore-only; a backup of a database that has one is eligible even at WAL position `0`. A version-3 backup lists with `pitrEligible: false` and cannot be restored (below).
- `warning` is non-null when the destination is unavailable or some listing failed.

#### `GET /admin/backup/{id}`

One set: its record, and per member the manifest's cut, redo-start position and branches.

**Response** (`200 OK`), abridged to one member:
```json
{
  "backupId": "backup-2026-11-21-150259-e1638d21",
  "complete": true,
  "createdUtc": "2026-11-21T15:02:59.2808837+00:00",
  "completedUtc": "2026-11-21T15:02:59.7414278+00:00",
  "pitrEligible": true,
  "members": [
    {
      "database": "shop",
      "isAuthDatabase": false,
      "authDatabaseKind": "None",
      "linkedAuthDatabaseName": null,
      "isInternal": false,
      "manifestVersion": 4,
      "createdUtc": "2026-11-21T15:02:59.7246936+00:00",
      "walPosition": 406,
      "redoStartPosition": 225,
      "basedOn": null,
      "pitrEligible": true,
      "fileCount": 4,
      "totalBytes": 2054,
      "branches": []
    }
  ],
  "missing": [],
  "unrecorded": []
}
```

`walPosition` is the WAL position at the backup's fence; `redoStartPosition` is the position a point-in-time restore replays from — earlier, so rows that were in a write buffer at the fence come back. `branches[]` lists the branches the member's backup holds: `name`, `from`, `createdUtc`, `durabilityLevel`, `cutUtc`, `fileCount`, `bytes`. `missing` names members the record lists whose manifest is absent; `unrecorded` names manifests under the id that the record does not list. `404 BACKUP_NOT_FOUND` when there is no such set.

#### `POST /admin/backup/restore/{id}`

Restore the set with the given ID. The engines are stopped, restored and restarted: a blocking, server-wide operation.

An optional JSON body may carry `targetTime` for point-in-time recovery (PITR). An absent or empty body is an **exact restore** of that set: the response omits `targetTime` and `pitr`.

**Request body** (optional):
```json
{
  "targetTime": "2026-11-21T15:10:34Z"
}
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `targetTime` | string? (ISO-8601) | null | Restore to the last transaction whose commit time is `<=` this instant. Null = exact restore. Compared in UTC. |

**In a replica set**, both restore routes run on the primary only: on another member they answer `503 READ_ONLY`. A set's replicated databases restore whatever keys their tables have — a keyless table among them (the refusal of such a set is gone). On the primary an exact restore **replaces** each replicated database of the set: the database's current log ends with a drop frame, the restored database is a new log, and the call answers once a majority of the data-bearing members holds both — else `504 WRITE_CONCERN_TIMEOUT`, naming them (the restore is done on that member; a failover before a majority holds it can undo it). A point-in-time recovery on the primary is a replacement too: each replicated database's log is replayed to the target beside it and the recovered database becomes a new log whose first frame opens it in the primary's term; the call answers at a majority as an exact restore does. A point-in-time recovery on any member of a replica set — a set with one data-bearing member included — makes **every** database it recovers a new log, a `DoNotReplicate` database too (only the replicated ones of a set with two or more data-bearing members are also ended with a drop frame), and it never moves the node's term: a consistency token of a write the recovery undid answers `TOKEN_EPOCH_SUPERSEDED`. On a standalone the recovered database keeps its log and the node takes a new term. Every replicated database of the set is restored beside itself before any log is ended with its drop frame: a restore that fails before that answers with nothing dropped or changed.

#### `POST /admin/backup/restore`

Same operation, with both fields in the body. Omitting `backupId` while supplying `targetTime` selects the **newest complete set that lies wholly at or before that time**; `404` when there is none.

**Request body**:
```json
{
  "backupId": "backup-2026-11-21-151032-22d0e575",
  "targetTime": "2026-11-21T15:10:34Z"
}
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `backupId` | string? | null | Set to restore. Null with a `targetTime` selects the newest complete set at or before that time. |
| `targetTime` | string? (ISO-8601) | null | Point-in-time target. Null with a `backupId` is an exact restore. |

At least one of `backupId` or `targetTime` is required.

**Response** (`200 OK`) — exact restore (`targetTime` / `pitr` omitted):
```json
{
  "backupId": "backup-2026-11-21-150449-d1090a91",
  "restoredUtc": "2026-11-21T15:04:56.1835586+00:00",
  "filesRestored": 62,
  "bytesDownloaded": 105587,
  "durationSeconds": 0.3148055,
  "notInSet": [],
  "branches": []
}
```

**Response** (`200 OK`) — point-in-time restore:
```json
{
  "backupId": "backup-2026-11-21-151032-22d0e575",
  "restoredUtc": "2026-11-21T15:10:36.7220017+00:00",
  "filesRestored": 64,
  "bytesDownloaded": 107857,
  "durationSeconds": 0.2210697,
  "targetTime": "2026-11-21T15:10:34+00:00",
  "pitr": [
    { "database": "_serverauth", "replayed": true, "transactionsReplayed": 0, "rowsReplayed": 0, "lastAppliedCommitUtc": null, "stoppedAtTarget": false },
    { "database": "shop", "replayed": true, "transactionsReplayed": 2, "rowsReplayed": 2, "lastAppliedCommitUtc": "2026-11-21T15:10:32.4254192+00:00", "stoppedAtTarget": true }
  ],
  "notInSet": [],
  "branches": []
}
```

- `notInSet` lists registered databases that are not members of the restored set; they are left as they were.
- `branches[]` has one entry per member that has branches: `database`, `restored` (the branches an **exact** restore brought back) and `droppedBranches` (the branches a **point-in-time** restore dropped — a branch's history is not on its parent's timeline).
- `declarationConflict` (**BL-1379, 0.11.0**) is present only when the restored catalog conflicts with the databases declared in `aouda.json`: the restore succeeded and the engines are open, and the next process start fails on the same conflict until the declaration or the catalog is changed. See [Declared databases](../guides/defaults-reference.md#declared-databases).
- A restore keeps each database's durability level: the level travels with the backup. The first open after an exact restore flushes the restored write buffers and takes longer.

PITR stops at the last transaction whose `TxCommit` is `<= targetTime` (ADR 0044 D-6) — a commit boundary, nothing finer. `lastAppliedCommitUtc` is that commit, in UTC.

**Errors:**

| Status | When |
|--------|------|
| 400 Bad Request | `BACKUP_REQUEST_INVALID` (neither field); `BACKUP_TARGET_TIME_INVALID` (`targetTime` in the future, or at or before the set's cut — the message names both instants — or the set is exact-restore-only); `BACKUP_MANIFEST_REFUSED` or `BACKUP_SET_REFUSED` (another format); `BACKUP_DESTINATION_UNAVAILABLE` (a member's backup cannot be read) |
| 404 Not Found | `BACKUP_NOT_FOUND`: the set does not exist at the destination, or no complete set lies at or before `targetTime` |
| 409 Conflict | `BACKUP_IN_PROGRESS`; `BACKUP_SET_INCOMPLETE`; `PITR_WINDOW_UNAVAILABLE` (the WAL archive does not reach back to the set's replay position, or a PITR from a set that predates an exact restore has no archive, or an archived segment of the window is not whole); `BACKUP_BLOB_DAMAGED`; `PITR_BULK_LOAD_UNAVAILABLE`; `RESTORE_LEAVES_NO_OPERATOR` (the set would leave nobody able to sign in and operate the server; nothing was changed); `REPLICA_SET_ROOT_BUDGET_EXCEEDED` (on a replica set's member, the restore would pass the set's root budget; nothing was changed) |
| 500 Internal Server Error | `PITR_FAILED`: staging or replay failed (**BL-980, 0.4.0**) — among them a replay that meets a WAL frame or catalog-DDL record this build does not read; the body names the database. A failed replay quarantines that database; retry via `POST /api/databases/{db}/unquarantine` (the open resumes the replay where it stopped, and the saved progress covers each schema change it had applied; a keyless table's rows an interrupted open had flushed before their deletes were read cannot be resumed: *Run the restore again; it starts from the backup.*) — except an auth database's, which runs on its staged copy before the swap: a refusal there leaves the auth database in place, unquarantined. `BACKUP_RESTORE_FAILED` for any other failure, among them a member whose files were restored and that did not open — the message names it, its quarantine and its cause, and `Restored and open: <names>` (a point-in-time restore answers this as `PITR_FAILED`) — and a database outside the set that was open before the restore and did not reopen after it: `Not in the set, and did not reopen: '<db>': <state>: <cause>` (one that was not open before — quarantined, skipped — is not named) |
| 503 Service Unavailable | `BACKUP_ENGINE_NOT_READY`; `BACKUP_DESTINATION_UNAVAILABLE` |
| 507 Insufficient Storage | `DISK_FULL`: the data directory's volume cannot hold the restore — what it writes (every member's backed-up files, the copy each auth database is restored into, the WAL a point-in-time restore stages) and a margin of 16 MiB and 5 %. The message names the bytes needed and the bytes free; `Retry-After: 30`; the body has `error` and `code` (no `remedy`: the middleware answers it, as for every `507`). What an in-place restore deletes first is not credited |

The 400s, the 404, the 409s `BACKUP_IN_PROGRESS` and `BACKUP_SET_INCOMPLETE`, `PITR_WINDOW_UNAVAILABLE` and the 507 `DISK_FULL` are decided before any engine stops: nothing was changed. The one exception is the window's last proof: the restore checks every archived segment of the window again as it stages it, and a segment that is not whole is found only then, after that member's backup files were restored — the member is left marked `restore.incomplete`, quarantined with `RESTORE_INCOMPLETE` until a restore of it completes, and the message says so. `BACKUP_BLOB_DAMAGED` says in its message which it was: a damaged catalog root, or a damaged first WAL segment a point-in-time restore checks before it starts, changed nothing (`Nothing of '<db>' was changed.` / `Nothing was changed.`); any other damaged blob, the other `PITR_*` codes and the 500s come after a member's files were changed. A restore over several databases that fails part-way stops there: the message ends `Databases already restored: <names>.` (or `No databases were restored.`) and those databases are at the restore; the database it failed on holds `restore.incomplete` and is quarantined with `RESTORE_INCOMPLETE` — it is not opened on a mixture of its old files and the backup's — until a restore of it completes, which clears the quarantine; `POST /api/databases/{db}/unquarantine` on it answers `503 RESTORE_INCOMPLETE` and leaves it quarantined. **The auth databases are the exception**: `_serverauth` and every other auth database of the set are restored each into a copy beside it, and swapped in by rename, last, only once every member has restored — so a restore that fails anywhere, the auth database included, leaves them as they were (the message says so), and the operator's key still signs in to run the restore again. The copies are restored and opened **before** any other member: a refusal of an auth database's copy — its replay, `RESTORE_LEAVES_NO_OPERATOR` — comes before anything is changed, and its message lists no restored database. A crash during the swap is finished by the next start: the old auth database before the swap's commit, the restored one from it. Fix the cause the `remedy` names, then restore again.

**A `200` is a verified restore**: every blob is checked against its SHA-256 and length as it is read, before the file gets its name, and a mismatch refuses the restore with `BACKUP_BLOB_DAMAGED`. The answer has no member that says so (the `integrityVerified` it carried was always `true`, and is gone).

#### `POST /admin/backup/prune`

Apply the saved retention policy. The body `{ "execute": false }` (the default) is a **dry run**: it returns the plan and deletes nothing. `{ "execute": true }` deletes exactly the plan it returns. With no policy saved the answer is `400 BACKUP_RETENTION_INVALID`.

**Response** (`200 OK`), a dry run with policy `keepLast 3, keepDays 14, pitrWindow 7 days`:
```json
{
  "executed": false,
  "policy": { "keepLast": 3, "keepDays": 14, "pitrWindow": "7.00:00:00" },
  "nowUtc": "2026-11-21T15:04:50.2970824+00:00",
  "sets": [
    { "backupId": "backup-2026-11-21-150449-d1090a91", "createdUtc": "2026-11-21T15:04:50.0405424+00:00", "complete": true, "keep": true, "rules": ["floor", "keepLast", "keepDays"] },
    { "backupId": "backup-2026-11-21-150259-e1638d21", "createdUtc": "2026-11-21T15:02:59.7246936+00:00", "complete": true, "keep": true, "rules": ["keepLast", "keepDays", "baseOf:backup-2026-11-21-150449-d1090a91"] }
  ],
  "databases": [
    { "database": "shop", "backupsDeleted": [], "blobsDeleted": 0, "bytesReclaimed": 0 }
  ]
}
```

`rules` names why a set is kept: `floor` (the newest complete, restorable set is always kept), `keepLast`, `keepDays`, `pitrWindow`, or `baseOf:<id>` (a kept set's incremental base). A set is kept or deleted whole. `blobGcWithheld` appears on a database when blob collection was withheld in its destination for the pass, with the reason (an unreadable kept manifest, or the WAL archive's manifest absent). `409 BACKUP_IN_PROGRESS`, `503`, `500 BACKUP_FAILED` as above.

#### `GET /admin/backup/retention` and `PUT /admin/backup/retention`

The saved policy, persisted in the server's settings. **There is no default: with none saved nothing is pruned** (every field `null`).

```json
{ "keepLast": 3, "keepDays": 14, "pitrWindow": "7.00:00:00" }
```

| Field | Type | Description |
|-------|------|-------------|
| `keepLast` | int? (≥ 1) | Keep the newest N sets |
| `keepDays` | int? (≥ 1) | Keep the sets of the last N days |
| `pitrWindow` | duration? (`d.hh:mm:ss`, > 0) | Keep what a point-in-time restore to any instant of this window needs |

`PUT` saves the **whole** policy: a term not given is not kept, and all `null` clears it. `400 BACKUP_RETENTION_INVALID` names the field in `details` (`"keepLast"`) and the rule in `error` (`"keepLast must be at least 1."`). Retention runs after every successful scheduled backup and on `prune`.

#### `GET /admin/backup/schedule`

Get the current backup schedule.

**Response** (`200 OK`):
```json
{
  "cronExpression": "0 2 * * *",
  "destination": "/var/aouda/archive",
  "incremental": true,
  "nextRunUtc": "2026-12-02T02:00:00+00:00",
  "lastRun": null
}
```

`cronExpression` is null when no schedule is set. `nextRunUtc` is the next occurrence of the cron
expression after now, in UTC (the schedule's zone); null with no schedule. The scheduler checks once a minute, so a run starts within a
minute of it. `lastRun` is the newest run of the [run history](#get-adminbackupruns) that is not running, or null.

#### `PUT /admin/backup/schedule`

Update (or disable) the backup schedule. Saved to the server's `_settings` database before it is applied (**BL-1016, 0.4.0**): a refused save is `503` and nothing changes.

**Request body:**
```json
{
  "cronExpression": "0 2 * * *",
  "destination": "./backups",
  "incremental": true
}
```

Set `cronExpression` to null to disable scheduled backups. The body takes these three members only: `nextRunUtc` and `lastRun`, sent
back from a `GET`, are refused `400 REQUEST_MEMBER_UNKNOWN`.

**Response** (`200 OK`): Returns the updated schedule (same shape as GET).

**Errors:**

| Status | When |
|--------|------|
| 400 Bad Request | `BACKUP_SCHEDULE_INVALID`: `cronExpression` is not a valid 5-field cron expression |
| 503 Service Unavailable | (**BL-1016, 0.4.0**) The save was refused (`WAL_CAPACITY_EXCEEDED`, `MEMORY_BUDGET_EXCEEDED`); `Retry-After` is set and the schedule is unchanged — retry. (0.3.0 answered `200` and the schedule reverted at the next start.) |

#### `GET /admin/backup/jobs/{id}`

A backup run as this server process knows it. Every run that takes the backup lock is a job — an
async trigger's, a synchronous one's and the schedule's — so a run in the [history](#get-adminbackupruns) that is `running` can be
followed here by its `runId`.

**Response** (`200 OK`):
```json
{
  "jobId": "job-20261201-100000-0123456789abcdef",
  "state": "succeeded",
  "trigger": "manual",
  "startedUtc": "2026-12-01T10:00:00+00:00",
  "endedUtc": "2026-12-01T10:00:01.2+00:00",
  "progress": { "phase": "complete", "databasesTotal": 3, "databasesDone": 3, "filesTotal": 53, "filesProcessed": 53, "bytesTotal": 87871, "bytesProcessed": 87871 },
  "result": { "backupId": "backup-2026-12-01-100000-e1638d21", "createdUtc": "2026-12-01T10:00:00.1+00:00", "basedOn": null, "totalBytes": 87871, "newBytes": 87871, "fileCount": 53, "newFileCount": 53, "blobsUploaded": 53, "blobsSkipped": 0, "durationSeconds": 0.9 },
  "error": null
}
```

| Field | Description |
|-------|-------------|
| `state` | `running`, then `succeeded` (with `result`, the synchronous trigger's answer) or `failed` (with `error`: `{ code, message }` — the code the synchronous trigger would have answered, or a server-wide refusal's such as `DISK_FULL`). `succeeded` only for a committed set |
| `trigger` | `manual` or `schedule` |
| `progress.phase` | `starting`; the engine's phase of the database reported last (`creatingCheckpoint`, `buildingManifest`, `uploadingBlobs`, `writingManifest`); `writingSetRecord` once every database is done; `complete`. A failed job keeps the phase it failed in |
| `progress.databasesDone` / `databasesTotal` | The set's progress |
| `progress.files*` / `bytes*` | The **new** files and bytes of the databases that have reached their upload, summed; they grow as databases start |

A process keeps its running job and its newest 20 finished jobs in memory; an id it does not know is `404 BACKUP_JOB_NOT_FOUND`.

#### `GET /admin/backup/runs`

The run history: the newest runs first, at most 50, manual and scheduled. A run is in it once it has
taken the backup lock — a trigger refused before (`BACKUP_IN_PROGRESS`, `BACKUP_ENGINE_NOT_READY`, a provider not registered) is not a
run. Finished runs are kept in the server's `_settings` database and survive a restart; a `running` line is never saved (`_settings` is
in the set being taken), so a run cut off by a restart is not in the history after it. Like the last-backup time of
`GET /health/detailed`, the history is the settings database's: a restore brings back the history as it was when the set was taken.

**Response** (`200 OK`):
```json
{
  "runs": [
    {
      "runId": "job-20261201-020000-89abcdef01234567",
      "trigger": "schedule",
      "async": false,
      "state": "failed",
      "startedUtc": "2026-12-01T02:00:00+00:00",
      "endedUtc": "2026-12-01T02:00:00.4+00:00",
      "durationSeconds": 0.4,
      "result": null,
      "error": { "code": "BACKUP_DESTINATION_UNAVAILABLE", "message": "Backup destination for 'sales' is not accessible: …" }
    }
  ]
}
```

`state` is `running` (this process's run), `succeeded` (with `result`) or `failed` (with `error`).

#### `POST /admin/backup/destination:test`

Test a destination: the server opens it, writes a small probe file at its base
(`.aouda-destination-probe-<id>`, which no backup listing reads), reads it back (the bytes must be the ones written) and deletes it.
Each step is bounded at 15 seconds; the first that fails ends the test. A probe a failed `write` or `read` may have left is deleted,
best effort, before the answer.

**Request body** (optional): `{ "destination": "s3://bucket/backups" }` — absent or null: the destination a trigger would use. An
`s3://` destination uses the server's S3 settings (`Aouda:Archive:S3`, else the AWS SDK's default credentials).

**Response** (`200 OK`), also when the test fails:
```json
{
  "destination": "s3://bucket/backups",
  "provider": "s3",
  "ok": false,
  "steps": [
    { "step": "open", "ok": true, "elapsedMs": 3.1 },
    { "step": "write", "ok": false, "elapsedMs": 118.4 }
  ],
  "failedStep": "write",
  "code": "BACKUP_DESTINATION_UNAVAILABLE",
  "message": "The probe could not be written: Access Denied"
}
```

`ok: true` has the four steps `open`, `write`, `read`, `delete` and null `failedStep`, `code` and `message`. A destination whose provider
this server does not have (`azure://`, `gcs://`, or `s3://` without the provider) fails at `open`. No configured access key id or secret
access key is in the answer or in the server's log line for the test: they are replaced by `[redacted]` wherever they occur.

#### Branch routes during a backup

While a backup captures (or uploads) a database's branches, creating or deleting a branch of that database answers `409 BRANCH_BUSY` with a `remedy`; retry when the backup is done. A create also answers it when it cannot take its cut of the database now (see [`POST …/branches`](#post-apidatabasesdbbranches)).

---

### Replication Endpoints

#### `GET /admin/replication/status`

Get replication status: this node's own, and the replica set's members as this node knows them. Needs `manage` on the server.

**Response** (asked of the primary):

```json
{
  "role": "Primary",
  "currentPrimary": null,
  "walPosition": 1000,
  "lagBytes": 0,
  "term": 3,
  "writeMajority": "available",
  "writeMajorityHeard": ["node-a:5433", "node-b:5433", "node-c:5433"],
  "writeMajorityNeeded": 2,
  "canAcceptWrites": true,
  "leaseGeneration": null,
  "rootBudget": 256,
  "rootsHeld": 4,
  "rootsHeardLargest": 4,
  "perDatabaseLag": {
    "app": {
      "walPosition": 1000,
      "primaryPosition": 1000,
      "lagBytes": 0,
      "tokenCoveredPosition": 1000,
      "bulkLoadHold": null,
      "appliedPosition": null,
      "applyStopped": null,
      "logIntakeStopped": null,
      "historyHead": { "term": 3, "start": 4096, "writer": "6751c41254264939819d677a00990190" }
    }
  },
  "members": [
    {
      "address": "node-a:5433",
      "nodeId": "6751c41254264939819d677a00990190",
      "role": "Primary",
      "isSelf": true,
      "isHidden": false,
      "isReadCandidate": true,
      "recovering": false,
      "perDatabaseStatus": { "app": { "walPosition": 1000, "lagBytes": 0, "acknowledgedPosition": null } }
    },
    {
      "address": "node-b:5433",
      "nodeId": "0b3f6c1e2d4a4f8e9a7c5d3b1e0f2a4c",
      "role": "Secondary",
      "isSelf": false,
      "isHidden": false,
      "isReadCandidate": true,
      "recovering": false,
      "perDatabaseStatus": { "app": { "walPosition": 700, "lagBytes": 300, "acknowledgedPosition": 640 } }
    },
    {
      "address": "node-c:5433",
      "nodeId": null,
      "role": "Unknown",
      "isSelf": false,
      "isHidden": false,
      "isReadCandidate": false,
      "recovering": null,
      "perDatabaseStatus": {}
    }
  ]
}
```

The top-level `lagBytes` is this node's, the largest of its databases; `0` on a primary and on a standalone server. It is `null` on any other node that knows no position its term's primary named (it was `0`).

`term` is this node's durable election term, the one counter a replica set fences with; it replaces `fencingToken`, which carried the same number. `writeMajority` is `"available"` on the primary of a replica set while it hears, within `ElectionTimeoutMs`, enough data-bearing members to achieve a `w:majority` write (`writeMajorityHeard`, itself first, against `writeMajorityNeeded`, ⌊N/2⌋ + 1), and `"unavailable"` while it does not; the primary logs `WRITE_MAJORITY_UNAVAILABLE set=<name> heard=<k> needed=<m>` and `WRITE_MAJORITY_AVAILABLE …` once per change, and the gauge `aouda.replication.write_majority_available_state` follows it. All three are `null` on any other node.

`leaseGeneration` is the lease generation this node uses when its set's tie-breaker is a lease in an S3-compatible store ([form 3](../guides/replication.md#the-lease-in-an-s3-compatible-store-form-3)): the lease object is `<key>.g<leaseGeneration>`, and you may delete every `<key>.g<n>` below it (below the lower of the two data members' values, when they differ). It is `0` while the node knows no generation yet (a set's first start), and `null` on a node whose set has no lease and on a standalone server.

`rootBudget` is the most replicated databases a member of this replica set may hold (256, a 1.0 limit: raising it needs a new election
protocol version, **Freeze-1, next train**) — live ones, and dropped ones a member keeps until every member holds the drop and it is forgotten — because every election message carries each one; `rootsHeld` is how many this node holds, and `rootsHeardLargest` the most a member reported in its last heartbeat (`null` until one is heard). A database create, a restore or a declaration reload that would take a member past `rootBudget` is refused with `409 REPLICA_SET_ROOT_BUDGET_EXCEEDED`, nothing changed — counting what each member is bound to hold: this node's databases, plus the dropped ones a member reported that this node no longer keeps (it receives every one this node holds), and never less than the most a member reported; a node-local (`DoNotReplicate`) database does not count. All three are `null` on a standalone server and a one-member set.

`perDatabaseLag` has one entry per database this node has a position for, and is this node's own view. `primaryPosition` is the
primary's position as this node knows it — on a primary and on a standalone server its own (it was `0` there, or
a dead predecessor's after a failover). The positions a node learns from a primary belong to that primary's
term: a node keeps one record of the primary's node id, its term and its ends, every role change clears it, and a dropped database leaves it.
`primaryPosition` and `lagBytes` are **`null` when this node does not know the position its term's primary named** — before it has heard a
primary, and after its term moved past its primary's (it voted in a failover) until the new primary is heard. They were `0`, which read as
"no lag", and a promoted node's lag was measured against its predecessor's last heartbeat. Every replicated database open on the node is
listed (a database used to enter only at its first write or applied frame after a start), and `historyHead` is its log's last epoch —
`{ "term", "start", "writer" }`, the writer's node id, as the history's entry and the `EPOCH_OPENED` log line name it — or `null` when the
log has no history yet. A sampler that collects every member's heads sees two writers of one term without reading a volume. (**Lead S18a, 0.6.0**) `tokenCoveredPosition` is the position a consistency token for that database is covered at here: on a replica its applied
position, and never past an accepted bulk load that is not visible here yet — `bulkLoadHold` names the earliest such load (`position`
is the head it was accepted at, which tokens stop at; `loadsHeld` counts every such load), `null` when there is none. A replica holds an
accepted load from the accept in its log until it has catalogued the load or seen it aborted; the former hold on a load's closing frame
("not fetched all of its segments") is gone, since a load's files now reach a replica before its closing frame. A read presenting a
token past the hold waits, then answers `TOKEN_UNSATISFIED` or `TOKEN_FETCH_PRIMARY` as for any lagging replica.

`appliedPosition` is, on a replica, the end of its last pass — every frame below it is applied and reads are
answered at it — and `null` on a database that is not a replica. `applyStopped` is `null` unless the database's apply is stopped on
this node; then it says where and why, and the node refuses the database's reads with `503 REPLICA_APPLY_STOPPED` until an operator acts:

```json
"applyStopped": {
  "position": 81920,
  "tag": 200,
  "cause": "unknown-tag",
  "detail": "frame 200 at position 81920 is not applied by a replica's pass on this build",
  "sinceUtc": "2026-12-03T03:40:12.5512331Z",
  "retainedWalBytes": 4096
}
```

`cause` is the code of the server's log line `REPLICA_APPLY_STOPPED database=<db> position=<p> tag=<t> cause=<code>`; `tag` is `0` when the
stop is not a frame's (`stream-frame-corrupt`: the stream failed its integrity check twice at that position, which stops the database's
log as well). (**BL-2150, next train**) A stop on an error that is not a frame's refusal (a pass that failed) has `tag` `0`, the error's
type as its `cause` (`NullReferenceException`, say) and its message as `detail`, followed by the method it was thrown in
(`… (at Aouda.Engine.Api.AoudaEngine.SomeMethod(…))`); the server's error log line carries the error with its whole stack, which is what
to send with a report. `retainedWalBytes` is the log the database keeps from its replay position — where a restart of the node replays from — to its end. The replica keeps appending and acknowledging
its log while its apply is stopped. The counter `aouda.replication.apply_stops_total` counts stops since the start.

`logIntakeStopped` is `null` unless the database's **log intake** is stopped on this replica: its
stream received bytes of the database — frames for its log, a bulk load's store files or an image — that the node's disk could not take
because it is full. Nothing past `position` (the end of the node's log of the database) is appended or acknowledged, so the replica falls
behind and counts toward no `w:majority` write, and while its log is behind its peers' it cannot be elected (a vote it casts must be
written to its own disk first, so a full disk can withhold its votes too). It is not a stopped apply (`applyStopped` stays `null`: the apply
refused nothing) and needs no operator action beyond freeing space: the stream retries with a backoff (up to 30 s), and the field is `null`
again once a write succeeds. A full disk can also **stop** the database's log (a failed sync, or a short write that could not be rolled
back): such a log takes nothing until the database is reopened (a restart), so it is not shown here — `GET /health` names it
(`failStoppedDatabases`), and the node logs `LOG_INTAKE_WITHDRAWN database=<db>` if a stop was shown before.

```json
"logIntakeStopped": {
  "reason": "disk-full",
  "position": 974,
  "detail": "The disk holding the WAL is full: the request was not applied. Free space and retry.",
  "sinceUtc": "2026-12-08T00:54:31.5120000Z"
}
```

`reason` is `disk-full`; `sinceUtc` is the first failure of this stop. The node logs `LOG_INTAKE_STOPPED database=<db> reason=disk-full
position=<p>` when the stop begins and `LOG_INTAKE_RESUMED database=<db>` when it ends. Only the member whose disk is full reports it — ask
that member's status; the primary's `members` show it as a member whose `walPosition` does not move.

A member has no `subscriptions` any more: replication is chosen per database (its `replicationMode`), never per table or per replica, and `GET /admin/replication/coverage` is gone (`404`).

(**BL-1466, 0.13.1**) `members` is the topology's member list with what the anonymous topology does not carry. **Which secondary is
behind is read here, and from the primary**: a secondary knows the other members from their heartbeats only. On a standalone node it
holds the node itself.

| Member field | Meaning |
|---|---|
| `address`, `role`, `isSelf`, `isHidden`, `isReadCandidate` | as in the [topology](#get-adminreplicationtopology) |
| `nodeId` | The member's node id, 32 lowercase hex — the one its election messages, its stream and its epochs' writer carry, and `GET /admin/node` answers. This node's own for itself; a member's from its last heartbeat (on the primary, from its stream connection when no heartbeat was heard); `null` when unknown |
| `recovering` | The member says it is recovering: it votes and stands for election only once every replicated database it holds has caught up to the point the set had when it joined or restarted. This node's own for itself, a member's from its last heartbeat; `null` when never heard |
| `perDatabaseStatus` | database name → `{ "walPosition", "lagBytes", "acknowledgedPosition" }`. `walPosition` is where the member is in that database's log; `lagBytes` is how many WAL bytes that is behind the primary, `0` for the primary itself. `lagBytes` is **`null` when this node does not know the primary's position** for the database, and a member this node has not heard from has an **empty** `perDatabaseStatus`: both are *unknown*, not *no lag*. Until this release an unknown lag was `0`, and so was every secondary's when the primary was asked and the asked node's own `acknowledgedPosition` is, on the primary, the end of that database the member acknowledged on its stream connection — the connection its certificate names, joined to the member by node id, never by a network endpoint — and `null` on any other node or before its first acknowledgement |

---

### Cluster Endpoints

All endpoints are under `/admin/cluster/`.

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/admin/cluster/promote` | Make this node the primary: by hand (`down`) in a two-data-member set, else an election started here |
| `POST` | `/admin/cluster/failover` | The planned switchover: this primary hands over to a replica that holds its every end |
| `GET` | `/admin/cluster/config` | Get the cluster configuration this node runs with |

**Membership is static.** A replica set is `Aouda:ReplicaSet` — its `Name`, its `Members` and the
timings — configured identically on every member; a change of members, or of the heartbeat interval or election timeout, is a
configuration change and a restart of every member. The routes that changed it at runtime are removed: `POST /admin/cluster/join`,
`DELETE /admin/cluster/leave` and `POST /admin/cluster/drain/{nodeAddress}` answer `404`, and `PATCH /admin/cluster/config` answers `405`.
A server started with `--join` or `--role` (`Aouda:Join`, `Aouda:Role`), or with `Aouda:ReplicaSet:ThisNode:TemperatureProfile` or
`…:HotTableHints`, is refused at start with `SETTING_REMOVED`, naming the setting. (**Freeze-1, next train**: a cluster record an older
build's join saved in the `_settings` database can no longer be met — the data-directory format refuses every older directory — and
`CLUSTER_RECORD_IGNORED` is no longer logged.) To take a node out of a set, stop it, remove
`Aouda:ReplicaSet` and run `aouda replication clear-member --data-path <dir>` on its data directory.

#### `POST /admin/cluster/promote`

Make this node the primary. Answered once the outcome is known — before, it answered `200` "Election
started" before anything was known, and in a two-member set with the other member down nothing happened. CLI: `aouda cluster promote
[--down <address>]`.

**Body** (optional): `{ "down": "<member address>" }` — the other member of a set of **two data-bearing members with no tie-breaker**, as
`Aouda:ReplicaSet:Members` names it, **stopped or cut off from its clients**.

- **Two data-bearing members, no tie-breaker.** The node probes the other member. If it answers, the promote is an ordinary election with
  both votes (an answer wins over `down`: a member that answers is not down), or `primary alive` if the other member is the primary — step
  it down first. If it does not answer and `down` names it, the node promotes itself **by hand** in the smallest term above every term it
  knows whose parity is its position among the two members (lower-cased, sorted): the two members' by-hand terms never collide, so
  promotes on both sides of a partition take two terms and, healed, converge on the higher. Every write acknowledged at `w:majority` (both
  members) is on the promoted node. Writes the old primary acknowledged at `w:1` and the new one never received read `TOKEN_EPOCH_SUPERSEDED`
  — and a wrong `down` (the other member was alive and serving its clients) loses every `w:1` write it takes until it hears the new term.
  A node that was promoted by hand and **restarts while the other member is still down needs the promote again**: it cannot tell "the other
  is down" from "the other was promoted while I was down".
- **Any other set** (three or more data-bearing members, or a tie-breaker): the promote is an election started on this node — a pre-vote
  first, so a healthy primary is never deposed by it. `down` is refused (`no by-hand in this shape`).

**Response (200):**

```json
{
  "term": 7,
  "databases": [
    { "name": "orders", "end": 1203344, "primaryEndLastHeard": 1250210 },
    { "name": "archive", "end": null, "primaryEndLastHeard": 88120 }
  ],
  "message": "This node is the primary of term 7. ..."
}
```

`end` is this node's durable end of the database's log when it was promoted; `primaryEndLastHeard` the old primary's end it last heard
(`null` when none) — the difference is a lower bound of the replication lag the promote gave up. A database with `"end": null` is one this
node does not hold: **the old primary drops it when it rejoins** — copy what you need from it before you start it again.

**Refusals:** `409 PROMOTE_REFUSED`, nothing changed, with `details.reason`:

| `details.reason` | Meaning |
|---|---|
| `already primary` | This node is the primary |
| `not eligible` | An arbiter, a hidden, backup or priority-0 member, or no member of a set |
| `not seeded` | The node has not learned the set's term since it lost its election state |
| `not recovered` | The node lost data and has not caught up to what it may have acknowledged; `details.database` names the database |
| `bootstrapping` | A replicated database has no complete copy yet (`details.database`) |
| `apply stopped` | A replicated database's apply is stopped (`details.database`; `REPLICA_APPLY_STOPPED`) |
| `name collision` | Two databases of one name on two roots (`details.database`) |
| `no by-hand in this shape` | `down` given outside two data-bearing members with no tie-breaker |
| `primary alive` | `details.member` answered that a primary is alive: step it down first (`aouda cluster step-down`) |
| `election lost` | The election (its pre-vote or its vote) was lost; `details.voterReason` / `voterReasonText` is the voter's reason |
| `member not named` | The other member (`details.member`) did not answer and `down` did not name it — make sure it is stopped, then repeat with `down` |

```json
{ "error": "reason=member not named: 'db-b:5433' did not answer; ...", "code": "PROMOTE_REFUSED",
  "details": { "reason": "member not named", "member": "db-b:5433", "term": 4 } }
```

---

#### `POST /admin/cluster/failover`

The planned switchover, on the primary (CLI `aouda cluster step-down`): the primary stops taking writes
(a write is refused `NOT_PRIMARY`), flags *stepping down* in its heartbeat and waits — at most `ElectionTimeoutMs` — until one replica has
acknowledged the end of the log of every replicated database (the end is final once writes stop, so an `os` database's writes, acknowledged
`w:1` before their sync, are covered too); then it steps down and the replica is elected in the next term. Nothing
acknowledged is lost, `w:1` included. Before, it stepped down at once and started an election on itself.

**Response (200):** `{ "term": 4, "message": "This node stepped down from term 4; ..." }`

**Refusals:** `409 STEP_DOWN_REFUSED` with `details.reason`: `not primary` (nothing was done); `replica behind` — no replica acknowledged
this node's end on `details.databases` in time; `check failed` — the switchover's fence, or the node's
read of whether a replica holds its ends, failed (a local error; the server's log line `SWITCHOVER_CHECK_FAILED` names it, the answer does not). After `replica behind` or `check failed` the node is never
left without a writer: `details.writable` says what it is now — `true`, the writer of its term again (it takes writes as before; retry once
the replica has caught up or the error is fixed), or `false`, a replica, with `details.demotedBy` naming why: `higher term` (a candidacy or a
later primary reached it meanwhile), `another demotion` (a demotion at its own term) or `reopen failed` (its logs could not be reopened for
writes on this node). A node that is a replica takes no writes; the set elects a primary as it does after any step-down.

---

#### `GET /admin/cluster/config`

Get the cluster configuration this node runs with.

**Standalone response (200):**

```json
{ "mode": "standalone", "heartbeatIntervalMs": 0, "electionTimeoutMs": 0 }
```

**Cluster response (200):**

```json
{
  "mode": "cluster",
  "replicaSetName": "rs0",
  "members": [
    { "address": "node1:5000" },
    { "address": "node2:5000" }
  ],
  "thisNode": { "address": "node1:5000", "priority": 5, "arbiter": false },
  "heartbeatIntervalMs": 2000,
  "electionTimeoutMs": 10000
}
```

---

### Runtime Config Endpoints

All endpoints are under `/admin/config`.

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/admin/config` | Get current runtime mutable config |
| `PATCH` | `/admin/config` | Patch mutable runtime config fields |
| `GET` | `/admin/config/schema` | List mutable vs immutable fields |

#### `GET /admin/config`

Returns current runtime configuration snapshot.

**Response** (`200 OK`):

```json
{
  "memory": {
    "maxTotalRamBytes": 2147483648,
    "maxHotBytes": 0,
    "maxPageCacheBytes": 0
  },
  "backup": {
    "cronExpression": "0 2 * * *",
    "destination": "./backups",
    "incremental": true
  },
  "logging": {
    "level": "Warning",
    "levelSource": "startup",
    "categories": {},
    "effectiveLevels": [
      { "category": "Default", "level": "Warning", "provider": null },
      { "category": "Aouda.Server.Observability.BulkLoadCommitLog", "level": "Information", "provider": null },
      { "category": "Aouda.Server.Startup", "level": "Information", "provider": null }
    ]
  }
}
```

`logging` is the levels in force, read from the filters the server's loggers use:

| Field | Meaning |
|-------|---------|
| `level` | The level written for a category no rule names (the default). Before this change it was the last saved string, `Information` on a server never patched, which logged at `Warning` |
| `levelSource` | `runtime` when `logging.level` was set by `PATCH`; `startup` when the levels the server started with apply (configuration's `Logging:LogLevel`, else the [shipped levels](../guides/defaults-reference.md#logging-defaults)) |
| `categories` | The per-category levels set by `PATCH`, by category |
| `effectiveLevels` | Every level rule in force, the default first: `category` (a logger-name prefix, `Default` for the fallback), `level`, and `provider` (`null`: every log provider; a name when configuration scoped the rule to one, as `Logging:Console:LogLevel`) |

#### `PATCH /admin/config`

Patch mutable runtime config values.

**Mutable field paths:**
- `memory.maxTotalRamBytes`
- `memory.maxHotBytes`
- `memory.maxPageCacheBytes`
- `backup.cronExpression`
- `backup.destination`
- `backup.incremental`
- `logging.level`
- `logging.categories`

**`memory.maxHotBytes` and `memory.maxPageCacheBytes` govern**. They are the same server-wide caps as
`Aouda:Memory:MaxHotBytes` (`T10`) and `Aouda:Memory:MaxPageCacheBytes` (`T12`): a PATCH takes effect at once on every database,
each getting its share of the figure as the configuration keys do (the slices add up to the value you set), and on every database
opened later. `0` means "derived" (45 % of the governed budget for the hot tier, 10 % of each database's share for the page cache).
They are saved and apply again after a restart; a saved `0` is "not set", so the startup configuration's value stands — a PATCH of
`0` returns a cap to derived until the next restart, and to the configuration file's value after it. A PATCH of
`memory.maxTotalRamBytes` alone saves no cap. If the PATCH also resizes `memory.maxTotalRamBytes` and the resize is rejected, the
caps are put back too. Before, both were validated, saved and echoed by `GET /admin/config`, and changed nothing.

**`logging.level` and `logging.categories` change what the server logs**, at once — every logger, those already
made included — and again after a restart (they are saved in `_settings` before they are applied). Before, `logging.level` was
validated, saved and echoed, and reached no logger; a level saved by such a server is not applied at start (`GET` answered
`Information` whatever the server logged at, so a saved level may not be one anybody chose): set it again.

- `logging.level` is one of `Trace`, `Debug`, `Information`, `Warning`, `Error`, `Critical`, `None` (any case; a number is refused).
  It **replaces every startup level rule** — configuration's `Logging:LogLevel` (a provider's too) and the shipped levels — as any
  `Logging:LogLevel` replaces the shipped ones. `null` removes it: the startup levels apply again.
- `logging.categories` is a merge patch of per-category levels over what is in force: a category with a level sets it, a category
  with `null` removes it, `"categories": null` removes them all. A category is a logger-name prefix matched without case, as in
  `Logging:LogLevel` (`Aouda.Engine` covers `Aouda.Engine.Storage.…`); one `*` is allowed. Refused: a blank or padded name, `Default`
  (set `logging.level`), a control character, more than one `*`, more than 256 characters, more than 100 categories.
- With no runtime `level`, the categories overlay the startup levels, which otherwise stand. With one, they tune it:
  `{"level":"Information","categories":{"Microsoft.AspNetCore":"Warning"}}` keeps the framework's per-request lines out.

**Request body** (all fields optional):

```json
{
  "memory": {
    "maxTotalRamBytes": 1073741824
  },
  "logging": {
    "level": "Warning",
    "categories": { "Aouda.Engine.Storage": "Debug", "Microsoft.AspNetCore": null }
  }
}
```

**Response** (`200 OK`): updated config (same shape as `GET /admin/config`).

**Errors:**

| Status | When |
|--------|------|
| `400 Bad Request` | Unsupported/immutable fields, invalid values (e.g., non-positive memory cap), an invalid log level or category (the message names `logging.level` or `logging.categories`); nothing changes |
| `503 Service Unavailable` | (**BL-1016, 0.4.0**) A save was refused (`WAL_CAPACITY_EXCEEDED`, `MEMORY_BUDGET_EXCEEDED`); `Retry-After` is set. Every section the request sets is saved before any is applied, and one saved before a later refusal is put back, so nothing changes — retry. (0.3.0 applied the change, answered `200` and lost it at the next start; a refused save of `memory.maxTotalRamBytes` was a `409`.) |

#### `GET /admin/config/schema`

Returns mutable and immutable config field paths.

**Response** (`200 OK`):

```json
{
  "mutableFields": [
    "memory.maxTotalRamBytes",
    "memory.maxHotBytes",
    "memory.maxPageCacheBytes",
    "backup.cronExpression",
    "backup.destination",
    "backup.incremental",
    "logging.level",
    "logging.categories"
  ],
  "immutableFields": [
    "dataPath",
    "port",
    "bind",
    "replicaSet",
    "archive",
    "auth",
    "databases"
  ]
}
```

---

### Capability Discovery Endpoint

#### `GET /admin/capabilities`

Returns feature and provider capability metadata for Studio and MCP clients.

**Response** (`200 OK`):

```json
{
  "version": "0.1.0",
  "mode": "standalone",
  "backupProviders": ["local", "s3"],
  "features": {
    "backupManagement": true,
    "runtimeConfig": true,
    "nodeInfo": true,
    "nodeLogs": true,
    "nodeLogStream": true,
    "insertColumnBatch": true,
    "queryColumnBatch": true
  }
}
```

`backupProviders` names the destination providers this server can use: `local` always, `s3` when the S3 provider is registered (a
server does that at start). It was `["local"]` whatever the server could do. `azure` and `gcs` are not
implemented.

`features` names each feature this server serves, with `true`; a feature a server does not serve is **absent**, never `false`, so a
later server adds a flag and an older one simply lacks it. (**Freeze-1, next train**) `clusterLifecycle` (its join, leave and drain routes are gone) and
`capabilityDiscovery` (the answer is the discovery) are no longer sent; they were always `true`.

`features.insertColumnBatch` (**ColumnarCore S06, 0.2.0**): `POST …/tables/{name}/rows` reads the column-batch
frame as well as JSON (see [`POST …/rows`](#post-apidatabasesdbtablesnamerows)). Absent on a server that predates it.

`features.queryColumnBatch` (**ColumnarRead S16, 0.3.0**): `POST …/query` and a named query's execute answer with
column-batch frames when the request's `Accept` lists them (see [`POST …/query`](#post-apidatabasesdbquery)). Absent on a
server that predates it.

---

### Notification settings

The email and SMS providers a server sends one-time codes with, and the outbox of the `capture` provider. Every route needs `manage` on
`server`; in setup mode a settings route answers `503` and a test send `{ "success": false, "error": "Server is in setup mode." }`. The
guide is [Email, SMS and notifications](../auth/notifications.md).

| Method | Path | Body | Answer |
|---|---|---|---|
| `GET` | `/admin/notifications` | — | `200` `{ "email", "sms", "availableEmailProviders", "availableSmsProviders" }`; each channel `{ "provider", "source" (`db`, `env` or `none`), "apiKeyMasked", "fromAddress", "fromName", "inviteUrl", "passwordResetUrl", "sender", "baseUrl" }` |
| `PUT` | `/admin/notifications/email` | `{ "provider", "apiKey"?, "fromAddress"?, "fromName"?, "inviteUrl"?, "passwordResetUrl"?, "acknowledgeDevCapture"? }` | `200` the settings. An absent `apiKey` keeps the stored one; an empty one is `400`. `console` cannot be set here; `capture` on a Production host needs `acknowledgeDevCapture: true` (`400` otherwise) |
| `DELETE` | `/admin/notifications/email` | — | `200` the settings: the stored provider is cleared, so the environment's applies |
| `PUT` | `/admin/notifications/sms` | `{ "provider", "apiKey"?, "sender"?, "baseUrl"?, "acknowledgeDevCapture"? }` | As for email |
| `DELETE` | `/admin/notifications/sms` | — | As for email |
| `POST` | `/admin/notifications/email/test` | `{ "to" }` | `200` `{ "success", "error"? }`: a test message through the provider in use |
| `POST` | `/admin/notifications/sms/test` | `{ "to" }` | As for email |
| `GET` | `/admin/notifications/outbox?channel=&limit=` | — | `200` `{ "entries": [ { "id", "channel", "kind", "to", "subject", "body", "otp", "createdAtUtc" } ] }`, newest first; `channel` is `email` or `sms` |
| `DELETE` | `/admin/notifications/outbox` | — | `200` `{ "entries": [] }`: every entry cleared |

A `DELETE` of a provider refused for capacity answers `503` with `Retry-After` and changes nothing.

---

### Node Info and Logs Endpoints

All endpoints are under `/admin/node`.

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/admin/node` | Node identity and resource snapshot |
| `GET` | `/admin/node/logs` | Recent in-memory logs with filtering |
| `GET` | `/admin/node/logs/stream` | SSE stream of new log entries |

#### `GET /admin/node`

**Response** (`200 OK`):

```json
{
  "nodeId": "6751c41254264939819d677a00990190",
  "address": "localhost:5000",
  "role": "Standalone",
  "version": "0.1.0",
  "uptimeSeconds": 123,
  "processId": 12345,
  "machineName": "MYMACHINE",
  "osDescription": "Microsoft Windows 10.0.26200",
  "processorCount": 16,
  "workingSetBytes": 180000000,
  "gcHeapBytes": 42000000,
  "disk": {
    "totalBytes": 790487887872,
    "freeBytes": 499797565440,
    "dataBytes": 134305057,
    "dataMeasuredAtUtc": "2026-12-01T23:13:35.86+00:00"
  },
  "cpu": {
    "processPercent": 3.04,
    "coresUsed": 0.853,
    "windowSeconds": 9.98
  }
}
```

`nodeId` is the node id: 32 lowercase hex, kept in the data directory across restarts — the id a
replica set's election and stream carry, every epoch's writer names and `GET /admin/replication/status` shows per member. It was
`<machine>-<pid>`, new at every start.

`disk` and `cpu`. A figure the server cannot read is `null`, never `0`.

| Field | Meaning |
|-------|---------|
| `disk.totalBytes`, `disk.freeBytes` | The volume the data path is on: its size, and the bytes available to the server (the probe the WAL size governor reads; on Linux the mount the data directory is on) |
| `disk.dataBytes` | The sum of the data directory's file sizes (links not followed). Measured at most once every 30 s, off the request; `null` when the walk does not finish within 5 s, and then not tried again for 5 minutes |
| `disk.dataMeasuredAtUtc` | When `dataBytes` was measured |
| `cpu.processPercent` | The server process's CPU time over the window, as a percentage of every core (`processorCount`), 0–100 |
| `cpu.coresUsed` | The same in cores (2.5 = two and a half cores busy on average) |
| `cpu.windowSeconds` | The window: the time since the previous sample, normally at most 10 s |

#### `GET /admin/node/logs`

Query parameters:

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `level` | string | null | Minimum log level filter (`Trace`, `Debug`, `Information`, `Warning`, `Error`, `Critical`) |
| `contains` | string | null | Case-insensitive substring match against category/message |
| `limit` | int | 200 | Max entries returned (1..1000) |

**Response** (`200 OK`):

```json
{
  "entries": [
    {
      "timestampUtc": "2026-04-06T18:22:14.123Z",
      "level": "Warning",
      "category": "Aouda.Server.Startup.AoudaHostedService",
      "message": "Server memory budget: 2,147,483,648 bytes"
    }
  ]
}
```

#### `GET /admin/node/logs/stream`

Server-Sent Events endpoint (`text/event-stream`) that emits `log` events as new entries are written.

(**BL-1001, 0.14.0**) A stream ends when the credential it was opened with stops authenticating, a key and a session token alike: at once when it is revoked on this node, otherwise within one `Aouda:WebSocket:HeartbeatInterval` (default 20 s: an expiry, a session signed out or ended, a principal disabled). Its last event is `auth_error`, with the codes of [a revoked or expired credential](#realtime-revoked-credential), and the response then ends:

```text
event: auth_error
data: {"code":"AUTH_CREDENTIAL_REVOKED","message":"Token has been revoked"}
```

Up to 0.13.0 a revoked key's stream stayed open.

**Event shape:**

```text
event: log
data: {"timestampUtc":"...","level":"Information","category":"...","message":"..."}
```

---

#### `POST /admin/replication/bootstrap/{db}`

Re-bootstraps the database `{db}` on this **replica**: the replica's stream to the primary is closed, and the next
one asks the database's image — the primary's backup cut, sent on the replication stream with each file's SHA-256 — whatever the primary
would have answered for it. The image replaces the replica's copy whole, under the primary's WAL root and history (the copy's history is
logged `EPOCH_HISTORY_DISCARDED … reason=re-image` first), is registered with the image's options, and is then followed from the primary's
log. It is the recovery for a stopped apply (`REPLICA_APPLY_STOPPED`), or for any copy an operator no longer trusts. Requires `Manage` on the
server. Replication itself stays documented as not supported until the replica-set phase's gate.

| Status | Body | When |
|---|---|---|
| `202` | `{ "database": "<db>", "status": "requested" }` | The image is asked on the next stream. The replica logs `ImageRequest` and, once installed, `REPLICA_IMAGE_INSTALLED`; the primary logs `IMAGE_SENDING` / `IMAGE_SENT`. `GET /admin/replication/status` then shows the database's positions under the primary's root |
| `404` | `{ "error": "…" }` | This replica holds no replicated database of that name (a `DoNotReplicate` database is node-local, never imaged) |
| `409` | `{ "error": "…" }` | This node is a primary or a standalone: there is no primary to ask |

---

#### `GET /admin/replication/topology`

Get cluster topology: the replica set's name, its members (address, role, hidden, read candidate), the
read candidates and the primary. No credential is needed, so it names no
database and carries no WAL position or table subscription (**BL-1466, 0.13.1**). A member has **exactly** the
five fields below: `perDatabaseStatus` and `subscriptions`, sent as `{}` and `null` since 0.13.1, are removed, and so is
`temperatureProfile` — temperature profiles were removed, nothing read them. Per-database positions and
lag are on the admin-only [`GET /admin/replication/status`](#get-adminreplicationstatus) as `members`.

**Response:**

```json
{
  "replicaSetName": "my-cluster",
  "members": [
    {
      "address": "node1:5433",
      "role": "Primary",
      "isSelf": true,
      "isHidden": false,
      "isReadCandidate": true
    }
  ],
  "readCandidates": ["node1:5433"],
  "primary": "node1:5433"
}
```

**A member this node cannot vouch for is not a read candidate.** A member this node has heard
nothing from since it started is `role: "Unknown"`, and one silent past `ElectionTimeoutMs` (measured on this node's clock) is
`role: "Failed"`; neither is in `readCandidates` and neither is `primary`. A member heard only as a deposed primary (a primary of a term
older than this node's, which says it is alive and nothing of its role) is `"Unknown"` too. A member never heard from used to read
`"Standalone"` and be a read candidate, and a member silent for an hour stayed one, so a client could route reads to a node nobody could
reach. A hidden or backup member (its heartbeat's role) is never a read candidate. `primary` is the member heard as the primary of this
node's term, never a deposed one, and `null` when this node knows no live primary of its term.

---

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
| `Expression` with `drives` (**ADR 0072, 0.14.0**) | A [formula](../guides/formulas.md) per row, driving another column of the same table; stored as the formula's text. JSON: the formula's object (`null` for an input row); in a column-batch frame, its canonical text. The SDKs write a `Formula` and read either form (`Formula.FromValue` / `Formula.fromValue`). See [create table](#post-apidatabasesdbtables) |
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

Before this train a `Timestamp` was a JSON number of .NET ticks, a `Date` a number of days since the Unix epoch and a decimal a JSON number, and a non-finite float was `500 INTERNAL_ERROR`. A client built for those forms reads the new ones as text: use the SDKs of this train (the [compatibility matrix](../clients/compatibility.md)). A column the schema declares `String` is text, whatever it holds. The type of every output is in the answer: a columnar answer's `types` (`Decimal(p,s)` in full), the `X-Aouda-Column-Types` header, the materialized-query body's `columnTypes` and a stream message's `column_types`.

(**BL-035, 0.9.0**) The six array names are matched exactly (`"double[]"`, `"Double []"`, `"Double[][]"`, `"DoubleArray"` and the
type's number are refused). An array value holds at most **65,536 elements** and **1,048,576 bytes of elements** (so a `Byte[]` is at
most 64 KiB, `Float32[]` / `Int32[]` 256 KiB, `Double[]` / `Int64[]` 512 KiB), a nullable column keeps `null` and `[]` apart, and an
element is never null, NaN or infinite. An array column can only be selected: see `ARRAY_COLUMN_UNSUPPORTED`. A non-nullable array
column is allowed at create; one added with `POST …/columns` is always added nullable. A type change into or out of an array type
is refused by `PATCH …/columns/{name}` (`400 INVALID_REQUEST`, *"Changing a column to or from an array type is not supported; add a new
column and copy the values."*); a `schema apply` that asks for it answers `200` with that sentence as a warning, and the column keeps its type. Details: [Array columns](../guides/array-columns.md).

### Timestamp semantics

`Timestamp` values are **UTC instants** stored as **Int64** (.NET UTC ticks). Insert payloads may use ISO-8601 strings or numeric forms accepted by the server; **text with no offset is read as UTC, never in the time zone of the server or the client, and a time of day with no date (`"10:30"`) is refused (BL-1225, 0.9.0)**; **the original timezone offset is not stored** and is **not** round-tripped on read (unlike SQL Server `datetimeoffset`). Clients should expect results in **UTC**.

**On a JSON read a `Timestamp` is ISO-8601 text in UTC with `Z`, and a `Date` is `yyyy-MM-dd` text** (`A-22`). The text carries as many fraction digits as the value needs, at most seven, so it is exact to the 100-ns tick: `"2026-11-09T15:30:32.625Z"`, `"2026-11-09"`. That holds in a `/query` columnar `data` array, a subscription `snapshot` page or `change` row, a materialized query's body, a `returning` body and a named query's rows alike, and a request takes the same text. Up to this train a `Timestamp` was a number: .NET ticks, 100 ns units since `0001-01-01T00:00:00Z` (`639298350326250000` is `2026-11-09T15:30:32.625Z`), and a `Date` a number of days since the Unix epoch; a client that read the number must read the text. A **column-batch frame** keeps its own kinds: a `Timestamp` is kind 5, 100-ns ticks since the **Unix** epoch, and a `Date` an `Int64` count of days ([the frame table](#column-batch-frame-response)). A column the schema declares `String` is text, whatever it holds, so two feeds can differ in shape because their tables differ in column type, not because the server formats them differently. The type is named, so no client has to guess: a columnar response's `types`, the `X-Aouda-Column-Types` header, and a subscription `snapshot`'s `column_types` (`{"DateTime":"Timestamp"}`) all say `Timestamp`, and `"Date"` for a day. The SDKs read the text: `Aouda.Client` hands a UTC `DateTime` (a `Timestamp`) and a `DateOnly` (a `Date`); `@aouda/client` keeps the text by default and gives a JavaScript `Date` or a `Temporal` value when its `dates` option asks ([TypeScript client](../clients/typescript.md)). For full detail and CLR mapping notes, see [Timestamp Type](./timestamp.md) (corrected: it said Unix milliseconds — **BL-808, 0.3.0**). An **upsert** — `"op": "upsert"` on a named mutation, or an upsert on the write stream — accepts exactly the `Timestamp` and `Date` values an insert does, and refuses the ones an insert refuses (a boolean, a fractional number); a table's `culture` applies to a `Date` string on upsert as it does on insert (**BL-643, 0.1.38**).

---

## Known Limitations

The following features are not yet supported:

1. **NULLS FIRST/LAST**: Custom null ordering is not supported. A null sorts as the largest value — last ascending, first descending — for every type and on every path, and ties break by the primary key ascending in both directions (ADR 0076 `D-10`; goldens `order-by-nulls-ascending`, `order-by-nulls-descending`). Up to Query-3 a numeric, `Date`, `Timestamp` or `Bool` null sorted as its type's default on some paths (**BL-755, 0.3.0**; **ColumnarRead, 0.3.0**).

An `orderBy` key is any sortable expression in the order scope — a column, an output name, a computed expression ([Order, distinct and pages](#order-distinct-and-pages)); a stored [`derived`](../guides/insert-transforms.md#derived-columns) column is no longer the only way to sort by a computed value. A `where` nests `and` / `or` / `not` calls to any depth within the expression size limit (`QUERY_EXPR_TOO_LARGE`); the retired `WhereClause` and its `groups` are refused `QUERY_FORM_RETIRED` ([Retired members](#retired-members)).

Remaining limitations are tracked in the backlog for future enhancement.

---

## Future Extensions

The following are candidates for future versions:

- Protobuf binary protocol support (MessagePack is already implemented — see [WebSocket Streaming Protocol](#websocket-streaming-protocol) below)
- Ad-hoc (client-composed) multi-query HTTP batch — independent **named** queries already batch via [Named queries](#named-queries) (`POST …/named-queries/batch`, cap 32, one snapshot)
- GraphQL endpoint

---

## WebSocket Streaming Protocol

Aouda provides a full-duplex WebSocket API for real-time table subscriptions and high-throughput streaming writes.

### Endpoint

`GET /api/databases/{db}/ws` with a WebSocket upgrade:

```
ws://{host}/api/databases/{db}/ws
wss://{host}/api/databases/{db}/ws   (TLS)
```

The database name is in the **path**. The `auth` message still includes `database` and it must match the path (same rule as HTTP v2).

On the **data-plane** listener this upgrade is allowed; a table `subscribe` (a `spec`, no `"name"`) returns `NAMED_QUERY_SUBSCRIBE_REQUIRED`. Write-stream messages return `DATA_PLANE_WRITE_STREAM`.

### Long-poll fallback

Where a WebSocket cannot connect, the same messages travel over four HTTP routes (JSON only; the SDKs fall back to them on their own).
Their errors are `{ "code", "message" }`.

| Method | Path | Body | Answer |
|---|---|---|---|
| `POST` | `/api/databases/{db}/stream/longpoll/connect` | `{ "token", "wireMode"? }` (`"json"`) | `200` `{ "sessionId", "wireMode" }`: the session is authenticated. No credential where one is required is `401 AUTH_CREDENTIAL_MISSING`; a refused one is `401` (`AUTH_KEY_MALFORMED`, `AUTH_CREDENTIAL_INVALID`, `AUTH_CREDENTIAL_EXPIRED`, `AUTH_CREDENTIAL_REVOKED`); `500 AUTH_DB_UNAVAILABLE` is retryable; another wire mode is `400 AUTH_UNSUPPORTED_WIRE_MODE`; `429 CONNECTION_LIMIT_EXCEEDED` (the server's connection limit) or `429 IDENTITY_CONNECTION_LIMIT_EXCEEDED` (the credential's, as on a WebSocket) |
| `POST` | `/api/databases/{db}/stream/longpoll/{sessionId}/send` | one client message (`subscribe`, `unsubscribe`, `stream_open`, …) | `202`, no body; its answers arrive by poll. A second `auth` is `400 AUTH_ALREADY_COMPLETED` |
| `GET` | `/api/databases/{db}/stream/longpoll/{sessionId}/poll?wait_ms=` | — | `200` `{ "messages": [ … ] }` once a message is queued or `wait_ms` passes; one poll at a time (`409 POLL_ALREADY_IN_FLIGHT`). A session the server ended (its credential expired or was revoked) answers `401` with the end's code and remedy: authenticate again and open a new session |
| `DELETE` | `/api/databases/{db}/stream/longpoll/{sessionId}` | — | `204`: the session and its subscriptions end |

An unknown session is `404 SESSION_NOT_FOUND`, one left unpolled past its idle timeout `404 SESSION_EXPIRED`, and a WebSocket session's id
`400 INVALID_SESSION_TYPE`: connect again.

### Connection and Wire Modes

Upon connecting, the client **must** immediately send an `auth` message. All non-auth messages sent before authentication completes are rejected.

Messages default to JSON encoding. MessagePack binary encoding can be negotiated by setting `"wire_mode": "msgpack"` in the `auth` message. The server echoes the accepted mode in `auth_ok`. Once negotiated, all messages in both directions use the agreed wire mode. **MessagePack carries the JSON forms of a value**: a message is the same document in either mode, so a decimal is a string at its scale, a `Timestamp` and a `Date` are text, and a non-finite float is `"NaN"`, `"Infinity"` or `"-Infinity"` ([Values in a JSON answer](#data-types)); only the encoding of the document differs.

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
| `protocol_version` | number? | No | The protocol version the client speaks: the integer `5` (**MqConverge, next train**; `4` in 0.19.0). Any other value (`2`, `4`, `"5"`, `null`, `5.0`) is `auth_error` `PROTOCOL_VERSION_UNSUPPORTED` before anything else of the message is looked at; omitted, the handshake goes on. Both SDKs send it. |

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

(**breaking**) **A table subscription carries a query spec.** `spec` is the same document `POST …/query` takes ([the query spec](#post-apidatabasesdbquery)), held to the **`Live`** restriction below. The members `target` and `filter`, and `cross_partition_access` beside a `spec`, are gone: each is refused `QUERY_FORM_RETIRED` ([below](#subscribe-retired-members)).

**What a table subscription is.** A row **belongs** to the subscription when the caller's own rule for the table, `spec.from.filter` and `spec.where` all hold. That is **one membership predicate**: it decides the snapshot, every live `change` and the replay of a resume, by the same evaluator a query uses, so a row's membership is the same in each; a comparison with a null is unknown, and an unknown row is not a member (use `isNull`). The spec is read and bound by the query spec's own reader and binder, so its refusals — and its limits — are a query's, each answered as an `error` message whose `path` is the pointer into the subscribe message (`/spec/where/args/0/col`).

- `select` shapes the **snapshot's columns and every change's `row` and `prev`**: columns, renames (`as`) and row-local expressions (`upper(name)`, `amount * 2`). Without a `select` the subscription carries every column of the table in its order. A delete's `key` is the deleted row's primary key, as the table has it, not a projection.
- `orderBy` and `limit` shape the **snapshot only**: `orderBy` orders the snapshot's rows and `limit` keeps the first N of them. The live events are not limited: every later change of a member row is delivered. With no `limit` the snapshot is every member row, up to `MaxSnapshotRows` (default 100 000, `Aouda:WebSocket:MaxSnapshotRows`); more is `SNAPSHOT_TOO_LARGE` (the message names `limit` and `orderBy`), and a `limit` above `MaxSnapshotRows` is `SNAPSHOT_TOO_LARGE` before anything is read.
- `spec.database` must be the connection's database (`INVALID_REQUEST` at `/spec/database`). `spec.from.crossPartitionAccess` waives the `PARTITION_FILTER_REQUIRED` guard for the snapshot of a subscription with no partition filter on a partitioned table; it waives that guard only: the snapshot and every live event are what the credential's access grants allow, no more. It is not honoured on the data-plane listener, where the guard decides.
- **The `Live` restriction.** A standing subscription cannot hold the stages below; each is refused `QUERY_STAGE_NOT_SUBSCRIBABLE` at the stage's pointer in the message (`/spec/group`), the message naming the stage. The same list is checked for a named query's stored definition (`path` `/name`). It is generated from the server's own list ([Restrictions per surface](#restrictions-per-surface)):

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
| `resume_from` | number? | No | Resume from this **change-event sequence** version. Three outcomes (unchanged): at-current / buffer replay / expired → **fresh complete snapshot**; (**Freeze-1, next train**) the server names which first, in a [`resume_outcome`](#resume_outcome). Feed `gap.last_seq` here after a `gap`. **Not** the consistency token. Sent **only with** `resume_stream` (**Freeze-1, next train**): without it the subscribe is refused `INVALID_REQUEST` (`path` `/resume_stream`; it was a fresh subscribe). Below 0, or above the current sequence of the stream `resume_stream` names (a number that stream never issued): refused `INVALID_REQUEST` (`path` `/resume_from`, naming both numbers). A refused resume point registers nothing and replaces no live subscription of the same `id`. `null` is absent. **Never feed it the `version` of a notice that ended the subscription** ([Notices](#subscription-notices)). |
| `resume_stream` | string? | No | The `stream` of the last `snapshot_complete` or `resume_outcome` this subscription received — the change stream `resume_from` is a number of. When it is not the stream the database's engine has now (the engine was replaced, or reopened by a restart or after a crash), the answer is a **fresh complete snapshot**, never an error: `resume_outcome` `snapshot` / `RESUME_STREAM_NOT_CURRENT` first (**Freeze-1, next train**). Without `resume_from`, or empty: refused `INVALID_REQUEST` (**Freeze-1, next train**) (it was ignored). Opaque: compare it for equality only. |
| `slot` | — | — | Reserved for durable subscriptions, a later 1.x release (ADR 0020 `CS-7`) (**Freeze-1, next train**): refused `DURABLE_SUBSCRIPTION_RESERVED` (`path` `/slot`), nothing registered. |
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

(**BL-035, 0.9.0**) A spec that reads an [array column](../guides/array-columns.md) in `where`, `from.filter` or a stage is refused `ARRAY_COLUMN_UNSUPPORTED` (the query spec binder's message, `path` at the column's `/spec/…` pointer), and a `conflate.key` that names one is refused with the same code (*"… cannot be a conflation key (conflate.key) …"*); the subscription is not created. Selecting one is fine.

Default `conflate` holds only **value `update` events** where the row was visible both before and after. `insert`, `delete`, enter-scope, and leave-scope **flush** any pending update for that key and are delivered immediately. Therefore on an **insert-only** (append-only) stream default `conflate` reduces the event rate by zero and `values_skipped` never appears. That subscribe still registers; `snapshot_complete` includes a `CONFLATE_NOOP` warning when the conflate key is not the table PK. Set `collapse_inserts: true` to collapse matching inserts. A `latestPerKey` MQ result table (PK = group key) conflates via `prev` on `update` without the flag. Conflated `change` messages set `values_skipped` (count of dropped intermediate value events, including collapsed inserts). That marker is **intentional loss** and is not a `gap`. A [notice](#subscription-notices) is **never conflated away**: the conflater sends everything it holds for the subscription first, then the notice. See [browser-tier read limits](../guides/browser-tier-read-limits.md#conflate-is-a-no-op-on-insert-only-streams).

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

Its answer is the two rows of the snapshot in the `select`'s columns — a decimal is a string at its scale ([Values](#data-types)) — and `snapshot_complete`:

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
formula maintainer's progress, as on a read. See [Formulas](../guides/formulas.md#live-subscriptions).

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

**Server responds with:** one or more `snapshot` pages (same `version`), then `snapshot_complete`, then `change` messages. Over `MaxSnapshotRows` the subscribe fails with `SNAPSHOT_TOO_LARGE` (above). Overflow during paging fails with `SNAPSHOT_OVERFLOW` (not a `gap`). (**MemExact, next train**) The server reads the snapshot **a page at a time from one snapshot of the table**: the first page with the number of member rows counted on that snapshot when the spec sets no `limit` (so `SNAPSHOT_TOO_LARGE` is decided before any page is sent, and its message names the true count) or its named query declares `count`; a snapshot with a `limit` reads at most that many rows and counts nothing more, each next page only after the one before was sent. It holds a page, not the whole snapshot, and the rows are the same as one read's: a write between two pages is in none of them and follows as a `change`. A snapshot whose order is not unique (a table with no primary key, or an `orderBy` that ties) is read in one read of that snapshot, as before, and sent a page at a time. (**MemExact, next train**) Over long-poll a page is "sent" when a poll takes it: each next page of a subscription's snapshot is made only once a poll has taken the one before (at most one page queued and one waiting, per subscription), and the subscribe's `…/send` is answered `202` as soon as its snapshot waits — the rest of the snapshot, `snapshot_complete` and the changes after it come through polls. (**MemExact, next train**) The same holds for every `…/send`: it is answered `202` once a message it makes waits for a poll — a resume's missed changes past `SlowConsumerMaxBufferedBytes`, an ack or a `pong` with no room in the queued bytes — and the rest follows through polls, so a client may await a `…/send` before it polls again (the .NET client resubscribes after a reconnect that way) without the session ending `SLOW_CONSUMER`. A session that subscribes and never polls holds a page, not its snapshot (it used to be read whole inside the `/send`), and is removed as idle.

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
  (**MemExact, next train**) Over long-poll an `unsubscribe` sent while the subscribe of its `id` is still being handled — its snapshot
  waiting for polls to take its pages, or a resume's missed changes waiting for room — ends that subscribe at once and answers
  `unsubscribed`; it no longer waits until the rest of the snapshot was polled.

> **One connection per client, please.** Subscriptions are multiplexed over a single WebSocket.
> Opening a socket per subscription gives you one server session per socket, each with its own
> `id` space and its own idle timeout, and makes the resubscribe behaviour above much harder to
> reason about. The official clients hold exactly one transport per `(server, database)` — see
> [TypeScript client](../clients/typescript.md).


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
| `drop_slot` | — | — | Reserved for durable subscriptions, a later 1.x release (ADR 0020 `CS-7`) (**Freeze-1, next train**): refused `DURABLE_SUBSCRIPTION_RESERVED` (`path` `/drop_slot`), and the subscription is **not** unsubscribed. |

The client message type `ack` is reserved the same way (**Freeze-1, next train**): `{"type":"ack", …}` is refused `DURABLE_SUBSCRIPTION_RESERVED` with
the message's `id` (no `path`), not `UNKNOWN_MESSAGE_TYPE`. On a long-poll `…/send` each of the three is `400` with that code.

**Example:**
```json
{"type": "unsubscribe", "id": "sub-orders-1"}
```

**Server responds with:** `unsubscribed`. (**MemExact, next train**) Over long-poll, an `unsubscribe` of a subscription whose snapshot or
resume is still being sent ends it at once (the pages already queued are still handed over, then `unsubscribed`).

---

#### `stream_open`

Open a write stream to a table for continuous high-throughput inserts without per-batch HTTP round-trips.

| Field | Type | Required | Description |
|---|---|---|---|
| `type` | string | Yes | Always `"stream_open"` |
| `id` | string | Yes | Client-assigned stream ID. Must be unique per connection. |
| `table` | string | Yes | Target table name. |
| `mode` | string | Yes | `"insert"` or `"upsert"`. An `upsert` stream on a table without a primary key is refused at the open, an `error` message coded `UPSERT_REQUIRES_PRIMARY_KEY` (**Freeze-1, next train**; its rows were inserted). |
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

**Authorization** (**BL-1227, 0.9.0; BL-1464, 0.16.0**). `stream_open` needs a `write` statement on the table, as `POST …/tables/{name}/rows` does; the check runs before the table is looked up, so a credential without it learns nothing about which tables exist. A refusal is an `error` message for the stream `id` with HTTP's code (`AUTH_POLICY_DENIED`). Every row must then satisfy the `where` of the caller's `write` statements, read again for each batch: a refused row is acked `AUTH_ROW_DENIED` and the admitted rows persist. An unconditional statement that decides a stream on a table other statements restrict is audited once per stream, with the first batch of rows it decides, and again only when the statements that decide it change ([Audit](#audit)).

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

The batch is [column arrays](#column-arrays-the-write-body), the same body the HTTP insert takes (**Lead S12, 0.6.0; breaking**:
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
| `code` | string | The machine-readable code: a credential code of [the auth error envelope](#auth-error-envelope). Also sent to an **open** session whose credential is revoked (`AUTH_CREDENTIAL_REVOKED`) or expires (`AUTH_CREDENTIAL_EXPIRED`), before the server closes it ([a revoked or expired credential](#realtime-revoked-credential)). `AUTH_DB_UNAVAILABLE`: the auth database could not be read, or the session's permissions could not be resolved, and the handshake is refused rather than left open; it is **retryable**: reconnect after a short wait with the same credential. A check the server refused for capacity is the refusal's own code (`MEMORY_BUDGET_EXCEEDED`, `WAL_CAPACITY_EXCEEDED`, `SERVICE_UNAVAILABLE`): reconnect after a short wait with the same credential; it is not invalid. |
| `message` | string | Human-readable error description. Match on `code`. |
| `remedy` | object? | The one thing to do about a credential refusal ([the auth error envelope](#auth-error-envelope)); omitted for an unauthenticated data-plane caller. |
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
| `path` | string? | A JSON pointer (RFC 6901) into the **`subscribe` message** of the member at fault: `/spec/group`, `/spec/where/args/1`, `/spec/database`; `/name` for a named subscribe whose stored definition is not `Live` (the message names the stage); `/target`, `/filter` for a retired member. `""` for a message that names nothing to subscribe to. Omitted when the refusal is not a member's. The same field the HTTP error envelope carries ([Error Response Format](#error-response-format)) |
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
| `data` | array[] | (**Lead S12, 0.6.0**) The page's rows as column arrays: one array per column, one value per row, **each value in its type's JSON form** ([Values in a JSON answer](#data-types): a decimal a string at its scale, a `Timestamp` ISO text in UTC, a `Date` `yyyy-MM-dd`, a non-finite float `"NaN"` / `"Infinity"` / `"-Infinity"`) — in MessagePack too. May be empty (a page of no rows may also name no columns). |
| `version` | number | Pinned snapshot **change-event** version. Store this; pass as `resume_from` on reconnect, with `snapshot_complete.stream` as `resume_stream`. |
| `token` | string? | Consistency token of the snapshot cut (same string on every page and `snapshot_complete`). |
| `column_types` | object? | A map from column name to type name for every column whose values' form does not say its type. **Always named:** each `Timestamp` (`"Timestamp"`: ISO text), each `Date` (`"Date"`: `yyyy-MM-dd`), each decimal by its declared type (`"Decimal(18,2)"`: a string at the scale `s`), each [array column](../guides/array-columns.md) (`"Double[]"`: **BL-035, 0.9.0**) and each `Expression` column (`"Expression"`: the formula's JSON object, **BL-1495, 0.15.0**). **Named by the value**, because the writer does not always know a column's type: a float column (`Double` / `Float32`) **only when the message carries a non-finite value** (its cell is then the string `"NaN"`, `"Infinity"` or `"-Infinity"`, which a reader takes as a float because the column says so), and an `Int64` / `UInt64` column **only when the message carries a value past ±(2⁵³ − 1)** (its cell is the integer in full, which a plain `JSON.parse` would round: a reader that can takes it from the value's source text, a C# reader as `long` / `ulong`). The same on every page that names a column (a page with no rows may name columns it does not hold), on an empty snapshot and on a subscriber denied by an embargo. **Omitted when the message has none of these**: a column that is not named holds another scalar — a `Bool`, `String`, `Guid`, an integer within ±(2⁵³ − 1) or a finite float. A `change` names the same for the columns its `row`, `prev` or `key` carries; read each message by its own `column_types`. MessagePack carries the same names. `Aouda.Client` reads a `Timestamp` as a UTC `DateTime`, a `Date` as a `DateOnly` and a decimal as a `decimal` (precision up to 28) or a `Decimal128`; `@aouda/client` keeps the text by default and reads a decimal exactly ([Timestamp semantics](#timestamp-semantics)). |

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

#### `resume_outcome`

(**Freeze-1, next train**; ADR 0020 `CS-7` as amended) The answer to a `subscribe` that carried a resume point (`resume_from` with
`resume_stream`): sent **once**, after every check that can refuse the subscribe has passed and the subscription is registered, and
**before** its first snapshot page, replayed event or live event. A fresh subscribe (no resume point) never gets one. It is not the
subscription's last word: `SNAPSHOT_OVERFLOW`, a plan refusal while the snapshot runs, or `SUBSCRIPTION_DATABASE_REPLACED` can still end the
subscription after it, as they end a fresh subscribe; the client then discards the outcome with the subscription. Sent on the WebSocket in
JSON and MessagePack, and through long-poll.

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"resume_outcome"` |
| `id` | string | Subscription ID |
| `outcome` | string | `"resumed"`: the subscription continues the client's history — the events after `version` follow (replayed, then live) and **no snapshot** comes. `"snapshot"`: the resume point was not served — a complete fresh snapshot follows (`snapshot` pages, then `snapshot_complete`), and the client discards every row it holds for the subscription when that `snapshot_complete` arrives. |
| `reason` | string? | When `outcome` is `"snapshot"`, why (absent otherwise): `RESUME_STREAM_NOT_CURRENT` (`resume_stream` is not the engine's stream now — a restart, a restore, an unquarantine, a drop and create, a replica's checkpoint install, a crash that re-issued numbers, or a string this server never issued), `RESUME_EMBARGOED` (the caller has an embargo on the table: its events are held by row time, not by version, so no point can be replayed), `RESUME_EXPIRED` (the table's history no longer holds the point: below its history floor, or before the oldest event the replay buffer keeps — 60 s / 10 000 events per table; writes made before any subscription watched the table are not kept). When more than one holds, the first in that order. The list is closed for protocol 6; read it as a string all the same. |
| `stream` | string | The change stream the subscription's events are numbers of from now on. On `"resumed"` it is `resume_stream`. On `"snapshot"` it is the stream the following `snapshot_complete` names. |
| `version` | number? | When `outcome` is `"resumed"` (absent otherwise): the sequence the subscription continues **after** — every later event of it has a greater `version`. Take it as your last applied version and `stream` as your stream; it equals `resume_from`. |

```json
{ "type": "resume_outcome", "id": "s1", "outcome": "resumed", "stream": "7d0c3f5e9a2b4c61b8e0f1a2d3c4b5a6", "version": 100040 }
```

```json
{ "type": "resume_outcome", "id": "s1", "outcome": "snapshot", "reason": "RESUME_EXPIRED", "stream": "7d0c3f5e9a2b4c61b8e0f1a2d3c4b5a6" }
```

Durable subscriptions (a later 1.x release) will report through this message too, with members only a client that names a `slot`
receives. Both SDKs read it: on `"resumed"` they take `stream` and `version`; on `"snapshot"` the snapshot event carries the reason
(`SubscriptionEvent.ResumeNotServed` in .NET, `SubscriptionSnapshotEvent.resumeNotServed` in TypeScript).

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

Incremental row change on an active subscription. Sent whenever a row that **belongs to the subscription** — the membership predicate of its spec ([`subscribe`](#subscribe)) — is inserted, updated, or deleted; an update that moves a row into or out of the membership is delivered as an `update`. `row` and `prev` are projected to the spec's `select` (a named-query subscription's, to the definition's `select`, computed outputs included), each value in its type's JSON form ([Values in a JSON answer](#data-types)).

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

**An embargoed subscription's notice** goes through its embargo hold ([Embargo](../auth/authorization.md#embargo)): a `truncated` drops every held change and is sent; a held change a `horizon` or `range_delete` covers is never released after it; the notice's time is at most the subscriber's cutoff (`now − embargoSeconds` plus one tick, for a `Date` column the first day at or after it). A hold that releases nothing sends none — except a notice that **ends** the subscription, which is sent with its time clamped to the earliest instant (the hold has released no row and must show no time), and nothing held is released after it.

A client that does not know a notice type ignores it ([Type Discriminator](#type-discriminator)) and keeps rows the server no longer returns until it subscribes again. See [Real-time Streaming — Horizons and range deletes](../guides/real-time.md#horizons-and-range-deletes).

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
| `job` | string | The bulk-load job id as the [bulk-load API](#bulk-load-api) spells it (`jobId`): an identifier only |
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
- **`GET /admin/node/logs/stream`:** a last `auth_error` event ([above](#get-adminnodelogsstream)), without `remedy`.

A client that holds a refresh token refreshes it and opens a new session on `AUTH_CREDENTIAL_EXPIRED`; on `AUTH_CREDENTIAL_REVOKED` there is nothing to renew: an operator has to act. `message` is for people: match on `code`.

---

## Bulk Load API

The Bulk Load API provides high-throughput batch data ingestion with durability guarantees, idempotency, and optional replication barriers. It uses a begin/append/commit pattern over HTTP.

All bulk-load endpoints are under `/api/databases/{db}/bulk-load`. The `:append` request body is the binary column-batch frame (`application/vnd.aouda.column-batch-v2`) or one JSON body of [column arrays](#column-arrays-the-write-body) (`application/json`); see [`:append`](#post-jobidappend). (**Lead S12, 0.6.0; breaking**) NDJSON (`application/x-ndjson`) is no longer read: it is refused `415 ROW_OBJECTS_UNSUPPORTED`. All other bodies are JSON.

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/databases/{db}/bulk-load:begin` | Begin a new session. Returns `jobId`. |
| `POST` | `/api/databases/{db}/bulk-load/{jobId}:append` | Append rows (column-batch frames, or JSON column arrays). |
| `POST` | `/api/databases/{db}/bulk-load/{jobId}:commit` | Commit the session. |
| `GET` | `/api/databases/{db}/bulk-load/{jobId}` | Get session status and progress. (Listed as `{jobId}:status` until **WorkloadCore, 0.3.0**; the route has always been `{jobId}`.) |
| `POST` | `/api/databases/{db}/bulk-load/{jobId}:abort` | Abort the session. The beginning credential only (**BL-1278, BL-1170, 0.9.0**). |
| `GET` | `/api/databases/{db}/bulk-load:list` | List the sessions this credential began (**BL-1278, BL-1170, 0.9.0**). |
| `POST` | `/api/databases/{db}/bulk-load:force-abort` | Operator abort; the job id is in the body. The principal that began the job, or one that holds `manage` on the database (**BL-1278, BL-1170, 0.9.0**). (Listed under `{jobId}` until **WorkloadCore, 0.3.0**; the route has always been this.) |

---

### `POST :begin`

Allocate a bulk-load session and acquire table locks. Returns a `jobId` that all subsequent requests must reference.

**Request body:**

| Field | Type | Required | Description |
|---|---|---|---|
| `database` | string | Yes | Database name (must match `{db}` in path). |
| `tables` | string[] | Yes | Tables this load writes to. Index 0 is the primary table. Single-element array for single-table loads. When more than one table is listed, each row in `:append` calls must carry a `"_table"` discriminator field naming its destination. Empty array is rejected (400). |
| `options` | object? | No | Load options (see below). |
| `shape` | object? | No | `{ "<column>": "<type>" }`: the columns the job adds to its **one** table at its begin, on an `inferred` or `open` table (the types spelled as an insert's `shape`); a `declarative` table answers `409 SCHEMA_EVOLUTION_FORBIDDEN`, and more than one table is `400 BULK_LOAD_INVALID_OPTIONS`. The job's columns are fixed at its begin: a frame naming any other column its table lacks is refused whole, and a column the job pinned that changes type, or (**MqConverge, next train**) a change of the table's primary key, before `:commit` refuses the commit `409 BULK_LOAD_SCHEMA_CHANGED`. Adding needs an unconditional `write` (which `:begin` already requires), and `409 DECLARED_IN_CONFIGURATION` applies. |
| `idempotencyKey` | string? | No | The job's resume handle. A `:begin` with the key of a job **in flight** resumes it (`nextSequence`); with the key of a job that **committed** within `Aouda:BulkLoad:IdempotencyWindowMinutes` it replays that job (`alreadyCompleted: true`) and loads nothing; with the key of a job that failed or was aborted it starts a new job, for that job's beginner only (another credential: `403 AUTH_POLICY_DENIED`). Scoped to the database. A key belongs to the database **as it is**: a drop and create, a restore in place from a backup taken before the job, or a drop of the job's table frees it — the same key starts a new job; a quarantine and reopen, or a restore from a backup that holds the job, keeps it; `TRUNCATE` and `DELETE` do not free it. See [idempotency keys](#idempotency-keys). (This row read "Not produced (BL-1464…)", the text of an auth row, until **BL-1649**.) |

**Load options:**

| Field | Type | Default | Allowed values | Description |
|---|---|---|---|---|
| `conflictPolicy` | string? | `"block"` | `"block"`, `"failFast"` | How to handle a conflicting in-flight job on the same table. `"block"` waits for it, at most 30 s; `"failFast"` does not wait. A job that cannot have a table is refused `409 BULK_LOAD_TABLE_LOCKED` at its next `:append` or its `:commit` — never at `:begin`, which does not wait for the table: see [a table another load holds](#a-table-another-load-holds-bulk_load_table_locked). Case-insensitive. |
| `afterJobId` | string? | null | a `jobId` a `:begin` returned | (**Lead S21b, 0.6.0**) The job this one follows: a job on the same tables, begun before it. This job takes its place in the tables' commit order after that one — it does not take the tables first, even if that job is still waiting for them behind another loader's job — and **commits only if that job committed**. If that job failed or was aborted, this job's commit is refused `409 BULK_LOAD_PREDECESSOR_NOT_COMMITTED` and none of its rows is loaded. A loader that sends job N+1 while job N commits names N here, so a failure in N leaves every later job uncommitted, and a sequence of jobs commits a prefix of them, in order. A job that follows a job on **other** tables waits, at its commit point, for that job's outcome (**Lead group 5 review, 0.6.0**: it read the outcome at once, and was refused or not by timing). A job that names itself is refused `400 BULK_LOAD_INVALID_OPTIONS`. Not a job id: `400 BULK_LOAD_INVALID_OPTIONS`. Both SDKs' multi-job loaders set it (`@aouda/client` from **Lead S22, 0.6.0**). |
| `validation` | string? | `"coerce"` | `"coerce"`, `"strict"` | (**Lead S27a, 0.6.0**) What the load checks ([Bulk Load — a load's validation](../guides/bulk-load.md#a-loads-validation-coerce-or-strict-lead-s27a-060)). `"coerce"`: a null or absent cell in a NOT NULL column is stored as the type's default (`0`, `""`) — **except in a primary-key column**, which is refused (see [`:append`](#post-jobidappend)); keys are not checked for uniqueness — except a formula table's (a table with an Expression column), whose keys are checked at every level, as at `"strict"` (**BL-1488, 0.15.0**). (**BL-035, 0.9.0**) **An [array column](../guides/array-columns.md) has no default, so a NOT NULL array column refuses a null or missing cell at every level, `coerce` included.** `"strict"`: a null or absent cell in any NOT NULL column is refused the same way — except an absent cell of a column with a default, which takes the default at either level (only a null is refused there) — and a primary key the job holds twice, or one the table already holds, fails the job at its commit (`409 BULK_LOAD_DUPLICATE_PK`, nothing committed). Every load refuses a column its table does not have. An auto-increment column is exempt (a missing value takes the next id). Refused `400 BULK_LOAD_INVALID_OPTIONS`: any other value (case-sensitive); `"strict"` on a table whose key mode (`pkUniqueness`) is not `Strict` — a job is never stricter than its table — or with `applyTransforms`. |
| `replicationMode`, `forceSingleNodeReplicationBypass` | — | — | — | **Removed.** Every load is written to the database's log and replicates with it — a byte-identical log cannot skip a member, so there is no mode to choose. Either member, whatever its value (`null` included), is refused `400 BULK_LOAD_OPTION_REMOVED`, the message and `details` (`option=…`) naming it; nothing begins. Until the train they chose `"logShipSegments"` (the default), `"skipReplication"` or `"markForSnapshot"`, none of which changed what a single node wrote. |
| `maxRowsPerSegment` | number? | null | Any positive integer | Override the maximum rows per sealed segment. Null = use server default. |
| ~~`embeddingModelVersion`~~ | — | — | — | (**Freeze-1, next train**) **Removed** with the vector side store: a table with a vector column loads as any table. The member is unknown: `:begin` refuses it `400` as any unknown member of `options`, nothing begun. |
| `postLoadMqBehavior` | string? | `"auto"` | `"auto"`, `"skip"` (`"deferred"` until 0.3.x; refused `400` from the 0.4.0 — use `"auto"`) | Controls materialized-query handling after commit, for **all four** MQ types whose source tables are in this load. `"auto"` (default): the load's queries are brought current by the server, and you wait on `mqRebuildStatus` (below) — **do not** also call `POST .../materialized-queries/{name}:refresh` for these tables: it runs the table's pass that was starting anyway or, once that has run, re-scans the whole source table. (**WorkloadCore S10, 0.3.0**) `"auto"` records a pending job, as `"deferred"` did, and starts the table's **deferred pass** for each table it wrote right after the commit (multi-table and transform loads included): a fold of the load's segments for every query the fold can plan, the load's rows applied as inserts for any other query directly over the table, a rebuild for the rest (**WorkloadCore S17, 0.3.0**: by a background rebuild job after the pass, so the other queries on the table are not held behind one long rebuild), and the queries built on them caught up. The load does no materialized-query work while its rows stream and is not paced to a drain. Until the pass ends its queries read as behind (`isStale: true`, `pendingDeferredJobs` ≥ 1, `current: false`). Before S10, how `"auto"` did it depended on the table: a table of only `aggregate` and `latestPerKey`/`firstPerKey` queries was folded as the load wrote its segments and written by the table's pass after the commit; on any other table the queries accumulated during the load's own pass and published by shadow-swap after the commit (the ingest-fed path). (**WorkloadCore S09, 0.3.0**) Every `"auto"` load's maintenance runs after the commit point, in the background, and `:commit` waits for it only as long as `mqWaitMs` allows (below): on a table of only aggregates and latest / first per key the load used to write its queries before `:commit` returned, with `mqRebuildStatus: "completed"` (**ColumnarCore S12, 0.2.0**). `"skip"`: no pending job, no pass and no rebuild; use for multi-step pipelines that call `:refresh` explicitly themselves. (**LoadSpeed K31, 0.4.0**) `"deferred"` is refused `400 BULK_LOAD_INVALID_OPTIONS` with a message saying to use `"auto"`: it was folded into `"auto"`, which since M.3 leaves a loading table's pass to the quiet period as `"deferred"` did, and which with `mqWaitMs` 0 (the default) does not wait at `:commit`. Until then: `"deferred"` (**BatchFirst S08, 0.1.40**): the load writes only the table, marks its queries behind (`isStale: true`; **WorkloadCore S10, 0.3.0**: owed the pass, not marked stale as `"skip"` leaves them), and records a durable pending job; the table's deferred pass brings them current once bulk ingest into the table has been quiet for 2 s, or once the oldest pending job has waited 60 s, or at once on `:refresh` of any owed query — and an update, delete or upsert of the table brings its queries current before it applies. It was for very large or many back-to-back loads: many loads, one pass (a server before 0.1.40 refused it `400` too). See [Deferred loads](../guides/materialized.md#deferred-loads). |
| `identityInsert` | bool? | `false` | `true`, `false`, null | Job-scoped identity-insert (same semantics as ordinary insert `identityInsert`). When `true`, every autoIncrement column must be present/non-null on every appended row; values (including literal `0`) are stored as-is with **no** ID allocation; after a **successful job commit** the runtime counter advances to `max(inserted)` per `(table, column)`. Failed or aborted jobs do **not** bump the counter. Null/`false` = default bulk-load path (missing/null autoIncrement values coerce to `0`; bulk-load alone does not allocate IDs or bump the counter). Equivalent to Bond `isAutoIncrementDisabled: true` for large ingest. |
| `applyTransforms` | bool? | null | `true`, `false`, null | **Transform intent.** The server computes every write-time value (derived columns, expression defaults, checks) for the rows you append, and expands the lock set to the transform-graph closure. Mutually exclusive with `preTransformed`. |
| `preTransformed` | bool? | null | `true`, `false`, null | **Transform intent.** The rows are already materialized — every derived column is present in the payload — so the server writes the named tables as-is with no transform pipeline. Mutually exclusive with `applyTransforms`. An identity column is refused `400 BULK_LOAD_IDENTITY_REQUIRES_TRANSFORMS`, the same as a server-time column: use `applyTransforms` (**BL-1278, BL-1170, 0.9.0**). |
| `durability` | string? | the database's level for a load: `"os"` in a database at `os`, else `"strict"` | `"strict"`, `"os"` | (**Lead S26c, 0.6.0**) The job's own durability. `"strict"`: every segment file, its directory and the job's commit record are fsynced before the job is visible, so it survives a power loss — what every load did before. `"os"`: the files are written and renamed and the commit record written, none of it fsynced: it survives a process crash, and after a power loss it is kept whole or dropped whole and reported `"lost"` ([`GET {jobId}`](#get-jobid)). The server syncs an `"os"` job in the background from its commit; until then every durable write on the database waits for it. An `"os"` load writes no WAL frame. A table's own level does not change the default: an `unlogged` table still gets `"strict"`. Refused `400 BULK_LOAD_INVALID_OPTIONS`, the message naming the level: any other value (`"unlogged"` and `"memory"` are table and database levels, not a load's; case-sensitive), and `"os"` for a job of several tables or an edge table (**Freeze-1, next train**: a table with a vector column is not refused: it is a tabular table) — so a multi-table load into an `os` database must name `"strict"`: `"strict"` is allowed in a database at `os`, and the refusal message ends "Name durability 'strict' to load …"; a job whose every table names `strict` defaults to it). On a member of a replica set, an `"os"` job — named, or an `os` database's default — on a database with `replicationMode: "Replicate"` is refused `400 BULK_LOAD_FRAMELESS_ON_REPLICATED_DATABASE`, the message naming the database: an `"os"` load writes no WAL frame, so its rows would reach no replica. Load at `"strict"`. A standalone server is unchanged, and so is a `DoNotReplicate` database. See [Bulk Load — a load's durability](../guides/bulk-load.md#a-loads-durability-strict-or-os-lead-s26c-060). |

**Transform intent is mandatory for a table with write-time compute.**

If any destination table has a derived column, an expression default, or a check constraint, `:begin`
requires **exactly one** of `applyTransforms` or `preTransformed`. Omitting both is
`BULK_LOAD_TRANSFORM_INTENT_REQUIRED` (400); setting both is `BULK_LOAD_TRANSFORM_INTENT_CONFLICT`
(400). Neither flag is a fallback for the other — the server will not guess whether the numbers you
sent are inputs or results, because both readings silently produce a loaded table.

Both are valid choices:

| | Send | Server does | Use when |
|---|---|---|---|
| `applyTransforms: true` | Only the source columns | Computes derived values, evaluates checks and expression defaults, locks the whole transform-graph closure | The computation belongs to the database — ongoing ingest, several writers, or a formula you do not want duplicated in a client |
| `preTransformed: true` | Every column, derived ones included | Writes the named tables as-is | A one-shot backfill or migration where you already have the values. Cheaper: no per-row planning, and a narrower lock set. You are asserting the values are correct — nothing recomputes them |

A table with no write-time compute needs neither flag.

**Deadlines and sizes.** These are server settings, not request fields.

> **Not in 0.1.20.** Every setting in this table ships in the **next** server train (BL-404 /
> BL-405). On 0.1.20 the `Aouda:BulkLoad:*` keys below are ignored, and `Aouda:MaxConnections: 0`
> is rejected at startup with `MaxConnections must be at least 1` — on that version the value
> must be a positive integer. Check your server version before changing any of them.


| Setting | Default | What it governs |
|---|---|---|
| `Aouda:BulkLoad:StreamingRequestTimeoutMs` | `600000` (10 min) | Request deadline for `:append` and `:commit` only. These two opt out of `Aouda:RequestTimeoutMs` (30 s), which still governs every other endpoint. `0` disables the deadline on them. |
| `Aouda:BulkLoad:SessionIdleTimeoutMinutes` | `10` | How long an in-flight session may make no progress before the sweeper aborts it and releases its table lock. This — not the request deadline — is what bounds a client that walked away: an abandoned job releases its tables **at most this long plus one sweep interval (60 s) after its last activity — 11 minutes by default**. `0` disables idle aborts. |
| `Aouda:BulkLoad:MaxConcurrentStreamingRequests` | `4` | Size of the admission lane `:append` runs in. It does **not** draw on `Aouda:MaxConcurrentRequests` (50), because a multi-minute call would hold one of those permits for its whole duration. `0` = unlimited. (**Lead S18a, 0.6.0**) `:commit` is on no lane, so it never waits behind `:append`s gated on the job it would finish; keep the loaders into one table at or below this setting (**BL-1117**). (**Lead S21b, 0.6.0**) A body that commits its job keeps its permit until its commit answers; a pipelined loader has one job sending rows and one committing, and four such loaders into one table finish on the default lane while no job's queue fills. (**Lead S31, 0.6.0**) An `:append` waiting for room in its job's queue (`Aouda:BulkLoad:MaxQueuedAppendBytes`) keeps its permit, so with jobs larger than that queue three pipelined loaders into one table can starve the lock holder's next `:append`: keep it to half this setting's pipelined loaders a table (**BL-1117**). |
| `Aouda:BulkLoad:StreamingRequestQueueLimit` | `100` | How many streaming requests may wait for a lane slot. Beyond it, 503. Generous by design: a rejected `:append` must be recovered by its client (a keyed `:begin`, then the same body: see [the frame numbers](#a-jobs-frames-are-numbered-lead-s21a-060)), so a rejection costs the load a round of recovery or, in a client that does not recover, the load. |
| `Aouda:MaxConnections` | `0` (unlimited) as of **BL-419, 0.1.22** — was `100` through 0.1.21 | Kestrel's concurrent-connection ceiling. `0` (Kestrel's own default) means the request limiter (`MaxConcurrentRequests` + `RequestQueueLimit`) is the first thing an overloaded server hits, and it sheds with a retryable HTTP status; the old `100` default sat *below* that budget (150) on every stock deployment, so the connection ceiling — which Kestrel enforces by silently closing the socket with **no HTTP response** — bit first instead. If you do set a finite value, keep it above `MaxConcurrentRequests + RequestQueueLimit`. On 0.1.20 and earlier, `0` fails validation at startup (`MaxConnections must be at least 1`) — check your server version before relying on the unlimited default. |


**Response body:**

| Field | Type | Description |
|---|---|---|
| `jobId` | string | Server-assigned job identifier. Include in all subsequent requests for this load. |
| `tables` | string[] | Echo of the requested tables. |
| `acquiredAtUtc` | string | ISO 8601 UTC timestamp when table locks were acquired. |
| `maxRowsPerAppend` | number | The most rows **one frame** of an `:append` body carries (a JSON column-array body is one frame). A larger frame is refused whole. (**Lead S21a, 0.6.0**) It counted across all the frames of one `:append`; a body may now hold any number of frames under it. |
| `nextSequence` | number | (**Lead S21a, 0.6.0**) The number of the job's next frame: `0` for a new job; for a reconnect to a live job, the first frame it has not applied. A job's frames are [numbered across all its bodies](#a-jobs-frames-are-numbered-lead-s21a-060). Send from this frame. |
| `acceptedAppendFormats` | string[]? | (**IngestAtSpeed S09, 0.1.40**) The `:append` body formats this server decodes: `["column-batch-v2", "column-arrays"]` — frames, and one JSON column-array body (**Lead S12, 0.6.0**: it was `["ndjson", "column-batch-v2"]`; `"ndjson"` is gone, and `"column-batch"`, `ACB1`, went in **Lead S09**). Absent from older servers, which read NDJSON only. The SDKs send the frame only when it is listed. |
| `resumedFromDurableCursor` | object? | Present when this `:begin` resumed an in-flight job via idempotency-key match. Null for fresh jobs. Contains `rowsDurablyCommitted` (number), `segmentsCommitted` (number), `perTable` (object mapping table name to durable row count) and `rowsAppended` (number?). **Resume from `nextSequence`** (above): the frames below it are applied, buffered ones included, and `rowsAppended` is the rows they carry — a client that resumes by frames checks that the frames it skips carry exactly that many, so a client whose framing changed (another source, other body bounds) stops instead of loading rows twice or not at all. `rowsDurablyCommitted` counts only the durable rows and is not a position. (**Lead S21a, 0.6.0; breaking**) This replaces `resumeFromRow`, a row cursor, which is gone. ⚠️ No server rebuilds a cursor after a restart yet (BL-067): an open job does not survive one, and a `:begin` with its key afterwards starts a fresh job (`nextSequence: 0`), so the load is sent from its first frame. Both SDKs resume this way (`@aouda/client` from **Lead S22, 0.6.0**). |
| `alreadyCompleted` | bool | `true` when the idempotency key matched a job that already **committed** (within `Aouda:BulkLoad:IdempotencyWindowMinutes`) **in this database as it is** — its rows are there: no session is opened, and `:append` / `:commit` on this `jobId` are refused `409 BULK_LOAD_INVALID_STATE`. Read the job's result from `rowsDurablyCommitted` and `token` below. `false` otherwise. It was also `true` for a job of a database since dropped and created again, restored to before the job, or whose table was dropped, with none of its rows in the table. |
| `rowsDurablyCommitted` | number? | With `alreadyCompleted`: the committed job's rows. |
| `durability` | string | (**Lead S26c, 0.6.0**) The level the job will commit at, `"strict"` or `"os"`; for a replayed completed job (`alreadyCompleted`), the level it committed at. |
| `validation` | string? | (**Lead S27a, 0.6.0**) The job's validation, `"coerce"` or `"strict"`. Omitted for a job answered from its commit record after a restart (the record does not keep it). |
| `token` | string? | With `alreadyCompleted`: the committed job's consistency token — the one its `:commit` returned. (**Lead S20a, 0.6.0**) A single-node job's too: it was `null` for a load that wrote no closing frame, so a client that lost the `:commit` response could not read its own write with a token. |

**Example:**
```
POST /api/databases/my_db/bulk-load:begin
Content-Type: application/json

{
  "database": "my_db",
  "tables": ["events"],
  "options": {"conflictPolicy": "block"},
  "idempotencyKey": "load-2026-05-22-batch-001"
}

200 OK
{
  "jobId": "blj_abc123",
  "tables": ["events"],
  "acquiredAtUtc": "2026-05-22T09:00:00Z",
  "maxRowsPerAppend": 50000,
  "resumedFromDurableCursor": null
}
```

#### Idempotency keys

A key answers for the database's records as they are now — the server opened them, and the key names a job in them — not for the
database's name:

- **Freed** (the same key starts a new job, `alreadyCompleted: false`, `nextSequence: 0`): the database dropped and created again;
  restored in place from a backup taken before the job; dropped and restored from such a backup; the job's table dropped (a table
  created again under its name is another table). A job of a failed or aborted session is no longer reserved for its beginner either.
- **Kept** (the key replays the job): a quarantine and reopen; a restore, in place or after a drop, from a backup that holds the job; a
  server restart within the window; `TRUNCATE` or `DELETE` of the job's rows — the job committed, and the key says so for the window.
- **Refused** (`409 BULK_LOAD_JOB_EXISTS`, nothing loaded): the key's job loaded several tables and some of them have been dropped
  since. Replaying would report rows that are gone, loading again would load the others twice. Load what is missing under a new key.
- A job in flight, or retained, from before a drop and create (or a restore in place, or a reopen) is not the database's: `:append`,
  a body that commits, `:commit`, `:abort`, `:force-abort` and `GET {jobId}` answer `404 BULK_LOAD_JOB_NOT_FOUND`, and `:list` does
  not show it. The one exception is a job the database's own records hold — one that **committed** before a reopen, or one a restore
  brought back with the backup: `GET {jobId}` answers it from those records (`completed`), as after a restart. Before **BL-1649**, the
  new database answered the old job: a `:begin` with its key resumed it, and its `:commit` failed `500 INTERNAL_ERROR`.
- A job in flight **ends** when its database closes — dropped, restored in place, quarantined, or the server
  stopped — before the close returns: a job short of its commit point is cancelled and **nothing of it is committed** (none of its files
  are left), and a job past its commit point finishes first. A request waiting on such a job (a `:commit`, a body that commits, an
  `:append`) answers `404 BULK_LOAD_JOB_NOT_FOUND`, as every later action of the job does; an accepted job is lost. Load it again,
  from `:begin`, once the database is open. A `:begin` during the close is refused as the database's state says (a dropped database is
  `404 DATABASE_NOT_FOUND`). Before **BL-1778**, the job lived on after its database: a later `:commit`, or the idle sweep's abort,
  deleted or appended to the files of the database created in its place, and acknowledged rows of that database were lost.

**Errors** (the key's; the options' are with each option above, and the policy's in the paragraph below):

| Code | Status | When |
|---|---|---|
| `AUTH_POLICY_DENIED` | 403 | The key belongs to a job another credential began — in flight, committed, or failed or aborted inside the window. The message does not carry the job id. |
| `BULK_LOAD_JOB_EXISTS` | 409 | The key's committed job loaded several tables and some of them have been dropped since. Nothing was loaded. `details` is JSON text: `jobId`, `tablesLeft` (the job's tables still there), `tablesGone` (how many are not), `requestTablesGone` (this request's tables the job no longer holds). Not retryable: load what is missing under a new key. The ownership refusal (`403`) comes first. |
| `BULK_LOAD_INVALID_STATE` | 409 | A reconnect to a job in flight whose `:append` did not stop in time: no stable `nextSequence` to give. Retry `:begin`. |

**Authorization (**BL-1464, 0.16.0**).** Every bulk-load route requires a `write` statement on **`<db>/table/*`**: one that names single tables does not open it. `:begin`, every `:append` and `:commit` require besides an unconditional `write` (a statement with no `where`; on `<db>/table/*` it is both) on every table the load writes — the tables in the request, plus transform targets when `applyTransforms` is set. A statement with a `where` admits none of the load: no row check sees the rows. The refusal is `403 AUTH_POLICY_DENIED`, naming each refused table, with remedy `grant` of that unconditional statement (`none` when a credential limit refused it). `AUTHORIZATION_DENIED` is not produced. A table that is gone is `404 TABLE_NOT_FOUND`. A statement with no `where` on a table another statement restricts is audited as [unconditional access](#audit).

---

### `POST {jobId}:append`

Append frames of rows to an in-flight session. The beginning credential only: another credential is `403 AUTH_POLICY_DENIED` with remedy `none`, and nothing is appended (**BL-1278, BL-1170, 0.9.0**; the code is `AUTH_POLICY_DENIED` since **BL-1464, 0.16.0**).

**Each frame is checked against its table before any of it is applied** (**Lead S27a, 0.6.0**). A frame is refused
`400 INVALID_REQUEST` — none of its rows applied, the frames before it credited (`nextSequence` unchanged past them), the job still
open — when it carries:

- **a column the table does not have** (**BL-1130**: it used to be dropped without a word). Names are case-sensitive; the message
  names the column the table does have when only the case differs;
- **no value for a primary-key column** — a null or absent cell, or the column missing (**BL-1129**: it used to be stored as the
  type's zero, an `Int64` key as `0`). An auto-increment key is exempt: a missing value takes the next id;
- at `validation: "strict"`, **no value for any NOT NULL column**. At `"coerce"` (the default) such a cell is stored as the type's
  default (`0`, `""`).

The message names the column, the frame and the row (`details`: `frame=…, row=…, table=…, column=…`). A JSON column-array body is
checked the same way. Key uniqueness is checked at the commit, and only at `"strict"` — and, at every level, in a formula table
(**BL-1488, 0.15.0**) (`409 BULK_LOAD_DUPLICATE_PK`).

#### A job's frames are numbered (**Lead S21a, 0.6.0**)

(**Lead S21a, 0.6.0; breaking**) A job's frames are numbered **across all its `:append` bodies**, from 0: a body's first frame
carries the job's next number, not 0 (a JSON column-array body is one frame and carries its number as `seq`). The server applies
the frame numbered `next`, and:

- **a frame below `next` is acknowledged and not applied again** — so a body sent again after its answer was lost, or after its
  connection dropped part-way, loads each row once. The response's `framesSkipped` counts them;
- **a frame above `next` is refused** `409 BULK_LOAD_CURSOR_MISMATCH` (*Frame 5 of bulk-load job '…' arrived where frame 3 is
  next …*), nothing of the body applied;
- **a frame is applied whole or not at all.** A frame over `maxRowsPerAppend` rows, or a multi-table frame with one row that cannot
  be routed, is refused with none of its rows queued (the frames before it in the body stay applied).

So `nextSequence` is always a frame boundary, and it is the resume point: in the `:begin` response (a reconnect with the job's
idempotency key, which also stops a stale `:append` still reading a cut body), in every `:append` response and refusal (`details:
nextSequence=N`), and in [`GET {jobId}`](#get-jobid). **To recover a failed `:append`**: `:begin` again with the same key, then send
the same body again — or only its frames from `nextSequence` on. The C# SDK does this itself (a bounded number of times), where it
used to give up and hand the caller the key; so does `@aouda/client` (**Lead S22, 0.6.0**), where it left the failure to the
caller. A `:commit` may name the frames it sent (`nextSequence`) and is then refused unless the
job applied exactly those. An end frame still takes the number after its body's last data frame, which is also the next body's
first.

#### A body that commits its job (**Lead S21b, 0.6.0**)

A column-batch body may end the job's rows and commit the job in one request: its **end frame carries `commit`**, an object of the
[`:commit`](#post-jobidcommit) options — `waitForDeferredWork`, `writeConcern`, `writeConcernTimeoutMs` (not read: BL-2096), `mqWaitMs`, each optional
(`{}` takes every default):

```json
{"rowCount": 50000, "status": "ok", "commit": {"mqWaitMs": 0}}
```

Its frames are applied as any body's are, then the job commits, and **the response is the `:commit` response** — the same fields,
the same errors. The job's rows end the moment the body has been read, so its segments are finalized and synced while the client is
already sending its next job; only the commit point waits for the jobs before it on the same tables. Use it for the last body of
every job: it saves the `:commit` round trip and lets the next job overlap this one's commit. Three rules:

- **The end frame's number is the job's frame count.** If the job holds more frames than the body's end frame names (an older body
  sent again with `commit`), nothing is committed: `409 BULK_LOAD_CURSOR_MISMATCH`, `details` naming `nextSequence`. A body of only
  an end frame (`rowCount: 0`, numbered `nextSequence`) commits what the job holds.
- **A bad option commits nothing**: `400 BULK_LOAD_INVALID_OPTIONS`, the body's frames applied and the job still open.
- **Sent again after its answer was lost**, the body is safe: a frame below `nextSequence` is skipped, so if the job had not yet
  read the end frame it commits once with every row once; if it is committing, the body is refused `409 BULK_LOAD_INVALID_STATE`
  with `details: state=Committing` — wait and ask again; once it has committed, a `:begin` with the job's idempotency key replays it
  (`alreadyCompleted`, its `token`). A body refused `state=Deferred` (the job committed and its deferred work is running) or
  `state=Completed` is past its commit point too: its rows are durable — wait, then `:begin` with the key, exactly as for
  `Committing`; never treat it as a failure, and never `:abort` it (**Lead group 5 review, 0.6.0**). Both SDKs do all of this
  themselves (`@aouda/client` from **Lead S22, 0.6.0**).
- **A job still queued behind another load does not commit in its body** (**Lead group 5 review, 0.6.0**): if the job does
  not hold its tables yet — another job's rows are streaming into them, or it is waiting for the job it follows — the commit is
  declined `409 BULK_LOAD_COMMIT_QUEUED`, the body's frames applied (`details` name `nextSequence` and `rowsAppended`) and nothing
  committed. Send [`:commit`](#post-jobidcommit) for the job, and no row again. A commit in a body holds the body's `:append` lane
  permit until it answers; one that waited for another job's rows held a permit that job's next body needed, and four of them
  stalled every loader on the server until the lock timeout. A job just begun is given a moment (1 s) to take its tables before it
  is declined. Both SDKs send `:commit` themselves.

A JSON column-array body cannot commit its job: one that carries `commit` is refused `400 INVALID_REQUEST`, nothing appended; send
it, then `:commit`. A body that commits holds its place on the `:append` lane until its commit answers (see
`Aouda:BulkLoad:MaxConcurrentStreamingRequests`); it waits there only for the jobs before it that are past their rows' end, since a
job that does not hold its tables is declined (above).

**Content-Type:** `application/vnd.aouda.column-batch-v2` (column-batch frames, then an end frame; layout below), or
`application/json` — **one** body of [column arrays](#column-arrays-the-write-body), `{"columns": […], "data": [[…], …], "absent"?: {…}}`
(**Lead S12, 0.6.0**). The retired `application/vnd.aouda.column-batch` is refused `415 FRAME_VERSION_UNSUPPORTED` (**Lead S09,
0.6.0**).

(**Lead S12, 0.6.0; breaking**) **NDJSON is gone.** A body sent as `application/x-ndjson` (one row object per line) is refused
`415 ROW_OBJECTS_UNSUPPORTED` and nothing is appended. Send the same rows as one JSON column-array body instead: it carries what
only NDJSON could before — a vector, a nested value, a column whose rows disagree on type — and it is read by the same reader as every
other write body. A JSON body is one batch: it is decoded whole before any row of it is queued, so a body that is not valid column
arrays appends nothing (`400 INVALID_REQUEST`, or `400 ROW_OBJECTS_UNSUPPORTED` for a body with `rows`). `maxRowsPerAppend` counts
its rows. (**Lead S21a, 0.6.0; breaking**) It is one frame of its job and carries its number: `"seq": N` beside `columns`
and `data` (`0` for a job's first body). A body without `seq` is refused `400 INVALID_REQUEST` and nothing is appended.

When the session was begun with more than one table, each row must name its destination in a **`_table` column**: a
multi-table body carries `_table` in `columns`, with each row's table name in its slot. The `_table` column is stripped before
inserting. A row whose `_table` is missing (absent or `null`) or names a table outside the job is refused
`400 BULK_LOAD_MISSING_DISCRIMINATOR`: *Row {n} of frame {f} is missing the '_table' discriminator …* or *… references table
'{t}' which is not in this job's table set …*, with `details: frame={f}, row={n}, …` (the row 1-based within its frame). (**Lead
S21a, 0.6.0**) None of that frame's rows is applied — the rows before it in the frame were queued and credited until this
train — and the frames before it stay applied (**Lead S12, 0.6.0**: the message said "Row at line N", with `lineNumber=N`).

#### The column-batch frame (`ACB2`)

(**IngestAtSpeed S09, 0.1.40**; version 2, `ACB2`, since **Lead S09, 0.6.0**.) A binary, column-major body the SDKs send
when `:begin` lists `"column-batch-v2"`, and the body of [`POST …/rows`](#post-apidatabasesdbtablesnamerows)
and of a [frame query response](#post-apidatabasesdbquery). It carries the same rows, and the server loads the same values from
it, without parsing one JSON document per row. **A body is its data frames, then exactly one end frame.** All integers are
little-endian.

```
frame   := "ACB2" kind:u8 seq:u64 body
kind 0  := data   body := rowCount:u32 columnCount:u16 column*
kind 1  := end    body := length:u32 payload:utf8-json[length]   (at most 1 MiB)
column  := nameLen:u16 name:utf8 kind:u8 flags:u8 [nulls:bitmap] [absent:bitmap] values
flags   := bit 0: a null bitmap follows · bit 1: an absent bitmap follows · bit 2: an Int64 column's values are unsigned (BL-1775)
bitmap  := ceil(rowCount / 8) bytes, bit i = row i (least significant bit first)
kind    := 0 Null (no values) · 1 Int64 · 2 Double · 3 Bool · 4 String · 5 Timestamp · 8 ScaledDecimal · 9 Array · 10 ScaledDecimal128   (6: retired, refused; 7: never on the wire)
values  := Int64, Timestamp : rowCount × i64   (Timestamp: 100-ns ticks since 1970-01-01T00:00:00Z)
         | Double          : rowCount × f64
         | Bool            : bitmap
         | ScaledDecimal   : scale:u8 (≤ 18), then rowCount × i64 — each value v / 10^scale (ColumnarCore S13)
         | ScaledDecimal128: scale:u8 (≤ 18), then rowCount × i128 (16 bytes, little-endian two's complement) — each value v / 10^scale (Query-3 S11)
         | String          : dictCount:u32, then dictCount × (len:u32 utf8), then rowCount × u32 codes
         | Array           : elementKind:u8  offsets:(rowCount + 1) × u32  elements        (BL-035, 0.9.0)
```

**Column flag bit 2 says an `Int64` column's values are unsigned**: each slot is a `UInt64`'s 64 bits, up to
18446744073709551615. A reader refuses it on any other kind, and refuses a flag bit it does not know by name (*unknown flags 8*). The
server sets it on every `UInt64` column it sends (a query response, an export, a dump), and a writer sets it for a column whose values
pass `Int64.MaxValue` (`Aouda.Client`: a `ulong`, `ColumnBatchColumn.FromUInt64s`; `@aouda/client`: a `bigint`, `column.uint64`). An
**unflagged** `Int64` value is signed and is written by value: into a `UInt64` column a negative one is refused (`400`, as a JSON `-1`
is), and a flagged one into another column is refused past that column's range. Up to 0.17.1 a frame did not say, and a `UInt64` column
took every slot as its 64 bits: a client's `-1L` (or `-1n`), and a JSON `-1` on `POST …/rows`, were stored as 18446744073709551615, each a
success. An older `Aouda.Client` refuses a server's flagged column (*Column 'v': unknown flags 4*); an older `@aouda/client` reads it as
before (by the column's type). `aouda load` reads a dump's `UInt64` column as unsigned, so a dump written before the flag loads exactly.

(**BL-035, 0.9.0**) **Kind 9, `Array`**, carries an [array column](../guides/array-columns.md): one whole array per row.

```
Array   := elementKind:u8  offsets:(rowCount + 1) × u32  elements
elementKind := 1 Int32 · 2 Int64 · 3 Float32 · 4 Double · 5 Byte · 6 String            (0 and anything above 6: refused, naming the number)
offsets     := offsets[0] = 0, never decreasing; row i holds offsets[i+1] − offsets[i] elements
elements    := Int32: total × i32 | Int64: total × i64 | Float32: total × f32 | Double: total × f64 | Byte: total × u8
             | String: byteOffsets:(total + 1) × u32  utf8[byteOffsets[total]]            (total = offsets[rowCount])
```

- **Little-endian, not widened, no padding.** `Float32` elements are 4 bytes each and `Int32` elements 4 (they are not widened to 8
  as the scalar kinds are); `elements` follows `offsets` with no padding. A `String` element `j` is the UTF-8 in
  `byteOffsets[j]` … `byteOffsets[j+1]`.
- **Null, absent and empty.** A null or absent row has count 0 (the bitmaps tell it apart from an empty array, as for every kind); a
  reader refuses a null row whose count is not 0.
- **The reader is strict.** It refuses an element kind of 0 or above 6, offsets that do not start at 0 or that decrease, a `String` element that is not valid UTF-8, a value over 65,536 elements or 1,048,576 bytes of elements, and a `Double` or
  `Float32` element that is NaN or ±Infinity.
- **On insert the element kind must be the column's own** (see `POST …/rows`); a query response carries the element kind of the
  column's type.
- **A reader that does not know kind 9** fails: the C# reader with *"Column '…': unknown kind 9."*, the TypeScript reader with
  *"Malformed column-batch frame: column '…' has unknown kind 9."*.
- The decoded size of a column is charged to the reader's 256 MB budget before its elements are read.

A `Double[]` column of two rows `[1.5, 2.5]` and `null`, and a `String[]` column `["x","y"]` and `[]`, as one data frame (an
excerpt of a real response, kind 9 columns only; the first row's `D` has two elements, the null bitmap `02` marks row 1):

```
D:  09 01 02   04   00000000 02000000 02000000   000000000000f83f 0000000000000440
    kind flags nulls elementKind offsets (0, 2, 2)   1.5   2.5
S:  09 00      06   00000000 02000000 02000000   00000000 01000000 02000000   78 79
    kind flags elementKind offsets (0, 2, 2)     byteOffsets (0, 1, 2)       "x" "y"
```

- **The sequence and the end frame** (**Lead S09, 0.6.0**). Every frame carries `seq`, its number in the body: 0, 1, 2, …
  with no gap or repeat; the end frame takes the number after the last data frame. (**Lead S21a, 0.6.0**) In a bulk load the
  numbers run across the job's bodies, so a body starts at the job's next number ([above](#a-jobs-frames-are-numbered-lead-s21a-060));
  a gap or a repeat *inside* a body is still refused. The end frame's payload is a JSON object:
  `rowCount` (the data frames' rows, checked), `status` (`"ok"`, or `"error"` with `error: { code, message, status }`), and on a
  query response `stats`, `totalMatches` and `warnings`. A request body's end frame is `{"rowCount":N,"status":"ok"}`; a bulk load's
  may add `commit` (**Lead S21b, 0.6.0**: [a body that commits its job](#a-body-that-commits-its-job-lead-s21b-060)). A body that
  ends without an end frame, has bytes after it, carries a frame out of sequence, counts other rows than its frames, or holds an
  unknown frame kind is refused `400 INVALID_REQUEST`, naming what was wrong; so is a request body whose end frame reports an error.
  A body may hold no data frame — one end frame with `rowCount: 0`. ⚠️ **On `:append`, "refused" keeps the frames before the
  fault** (**Lead group 2 review, 0.6.0**: said so): each data frame is queued as it is read, and the rows queued before the
  error stay credited, as for every `:append` that ends in an error. The error's `details` name them (`rowsAppended=N,
  nextSequence=M`). (**Lead S21a, 0.6.0**) Sending the body again is safe — its frames below `nextSequence` are skipped — but
  a body refused for its own content is refused again: fix the frame first. `/rows` is all or nothing and inserts nothing from a
  refused body.
- **`ACB1` is refused by name** (**Lead S09, 0.6.0; breaking**). The version before (`"ACB1" rowCount:u32 columnCount:u16
  column*`, frames back to back, the body ending where the stream ended) and its media type `application/vnd.aouda.column-batch`
  are answered `415 FRAME_VERSION_UNSUPPORTED`: `ACB1 frames are no longer read; this server reads ACB2
  (application/vnd.aouda.column-batch-v2).` Nothing of the request is applied. The column layout inside a data frame is
  unchanged.
- **Absent is not null.** A row whose bit is set in the absent bitmap does not have the column at all,
  exactly like a row listed in a JSON body's `absent`: an absent auto-increment key is allocated. A row in the
  null bitmap has the column with a `null` value. Absent and null rows still occupy their slot.
- **Strings are dictionary-encoded per frame**: each distinct value once, then one code per row.
- **A null or absent row's value slot is never read** (**Freeze-1, next train**: said so). It holds whatever the writer left there —
  a string code past the dictionary, a timestamp outside the range below — and a reader neither decodes nor checks it. A row whose
  bit is set in **both** bitmaps is refused (**Freeze-1, next train**: it was accepted, read as null by one reader and as absent by another): *Column 'n': row 1 is both null and absent.* Both SDKs'
  writers refuse to write one. The bits of a bitmap past its last row are padding: a reader does not look at them (a body may have them set, in both bitmaps too).
- **UTF-8 is checked** (**Freeze-1, next train**). A column name or a string value (a dictionary entry) that is not valid UTF-8 is
  refused, naming the column — *Column 's': dictionary entry 0 is not valid UTF-8.* — as an array's `String` element already was; it
  is never read as U+FFFD. Until this train both readers read it as U+FFFD, and a frame write stored the replacement.
- **Limits:** 1,000,000 rows and 4,096 columns per frame; a name that is empty or longer than 1,024
  UTF-8 bytes; a string up to 16 MB; a timestamp outside what a `DateTime` holds; or a frame that would
  decode to more than 256 MB (a boolean column decodes to a byte per row) (**BatchFirst S03, 0.1.40**:
  the last two, and the C# SDK no longer writes a name or string the reader refuses).
  `maxRowsPerAppend` is the most rows of one frame (**Lead S21a, 0.6.0**: it applied across all the frames of one `:append`).
- A malformed frame is refused with `400` and code `INVALID_REQUEST`, naming what was wrong. Rows from
  earlier, well-formed frames in the same body are kept and counted, and `nextSequence` names the first frame not applied.
- (**LoadSpeed S13, 0.4.0; breaking**) **Kind 6, the 128-bit `Decimal`, is retired.** It was
  `rowCount × 4 × i32` in the .NET decimal layout. A frame that carries it — on `:append` or on
  `POST …/tables/{name}/rows` — is refused `400`: `Column '<name>': kind 6, the 128-bit Decimal, is retired
  (LoadSpeed S13); send a decimal as ScaledDecimal (kind 8).` Send decimals as `ScaledDecimal`: 64-bit
  unscaled integers and one scale per column.

<a id="what-acb2-freezes-at-10"></a>
**What 1.0 freezes** (**Freeze-1, next train**; ADR 0092 `D-2`). At 1.0 the column-batch frame is the one binary encoding of rows on HTTP:
the default of both SDKs, the body of every frame write and the row format of `aouda dump`. Its layout is frozen as it is written above,
and **nothing in this list changes within 1.x**:

| Frozen | At 1.0 |
|---|---|
| The head | `"ACB2"`, `kind:u8`, `seq:u64` — 13 bytes; frame kinds `0` (data) and `1` (end) |
| The column layout | Exactly the grammar above: name, kind, flags, the null bitmap (**a set bit means null**), the absent bitmap, the values. A column's values carry no byte length, so a reader finds the next column only by knowing the kind's layout |
| Column kinds | `{0, 1, 2, 3, 4, 5, 8, 9, 10}` — `Null`, `Int64`, `Double`, `Bool`, `String`, `Timestamp`, `ScaledDecimal`, `Array`, `ScaledDecimal128`. `6` is retired and refused by name; `7` is never on the wire |
| Array element kinds | `{1, 2, 3, 4, 5, 6}` — `Int32`, `Int64`, `Float32`, `Double`, `Byte`, `String` |
| Flag bits | `{0, 1, 2}` — nulls, absent, unsigned; a reader refuses any other bit by number (*unknown flags 8*) |
| The end frame | Its required fields `rowCount` (a JSON integer, written with no fraction and no exponent: `0.0` and `1e3` are not integers — **Freeze-1, next train**: C# refused them and `@aouda/client` accepted them, and a writer must not send one), `status` and, when `status` is `"error"`, `error.code` and `error.message`; `status` is `"ok"` or `"error"`, and a reader refuses any other value. **A reader keeps every other field and ignores one it does not know**, so the end frame can gain a field and never one an older reader must refuse. `error.status`, the HTTP status the error would have had, is sent by every server; an error that names none (or not as an integer) is raised by both SDKs as HTTP 500 |
| The reader's limits | 1,000,000 rows and 4,096 columns a frame; a column name of 1 to 1,024 UTF-8 bytes; a string value up to 16 MiB (16,777,216 bytes); 256 MiB (268,435,456 bytes) decoded a frame, by the server's own decode accounting, checked before any allocation; an end frame payload up to 1 MiB (1,048,576 bytes); an array value up to 65,536 elements and 1,048,576 bytes of elements; a timestamp within what a .NET `DateTime` holds, 0001-01-01T00:00:00Z to 9999-12-31T23:59:59.9999999Z — as frame ticks, −621,355,968,000,000,000 to 2,534,023,007,999,999,999 inclusive. **A writer never exceeds them**, and raising one is gated as a new kind is ([below](#column-batch-frame-response)). (**Freeze-1, next train**) **They are the server's defence against a client's body.** A client reading a server's response may rely on the server not to exceed them: `@aouda/client` does not check the rows, columns, name and string lengths, the decoded size, a repeated or empty column name, a timestamp's range, a dictionary larger than the frame's rows or a code past it; the server's reader (and `Aouda.Client`'s, the same code) checks every one. The array limits and everything else on this page are checked by every reader |
| The refusals | An unknown column kind, element kind, flag bit or frame kind is refused naming the number; an `ACB1` body is refused `415 FRAME_VERSION_UNSUPPORTED`; a column name or string that is not valid UTF-8 is refused (**Freeze-1, next train**) |
| Names | The media type `application/vnd.aouda.column-batch-v2` and the format name `column-batch-v2` (`:begin`'s `acceptedAppendFormats`) |
| Logical types | `X-Aouda-Column-Types` carries them when it and the page's cursor fit in **3,072 bytes** (a page whose headers would be longer is answered as JSON; on the table export the header is left out), and the logical type → frame kind table under [the frame response](#column-batch-frame-response) is part of the freeze. The 3,072-byte bound is the server's, not the format's: a client branches on `Content-Type` and never tests the width |

**Not frozen:** the 65,536-row bound of one *response* frame. A response is cut into frames at or below it, which is below the reader's
1,000,000, so it may move within the reader's limit.

**Every reader keeps reading `ACB2` for the life of 1.x.** A dump written by `aouda dump` holds `ACB2` bytes, and a dump exists to outlive
the data directory's format, so a later `aouda load` reads it. A third frame version, if one is ever wanted, is an addition beside `ACB2`
chosen by its own media type — never a replacement that refuses `ACB2`.

**A frame reader written against this page can rely on the set above:** a server sends a kind outside it only under the rule in
[the frame response](#column-batch-frame-response).

**A frame loads the same values as the JSON column-array body of the same rows** (the NDJSON body, until **Lead S12, 0.6.0**). Decimals travel as the `ScaledDecimal` kind (8) — what a `Decimal(p ≤ 18, s)` column stores (**ColumnarCore S13, 0.2.0**) — or, (ADR 0077 `D-3`) for a `Decimal(p > 18, s)` column, as `ScaledDecimal128` (kind 10: `scale:u8`, then 16 bytes a row, little-endian two's complement). (**LoadSpeed S13, 0.4.0**) These are the only decimal kinds: up to 0.3.x a decimal could also travel as the 16-byte `Decimal` kind (6), which the C# SDK sent for a .NET `decimal`. **A `Decimal(p > 18, s)` column takes kinds 1 (an integer), 4 (a string of digits), 8 and 10**; kind 8 and 10 values are rescaled exactly — a value with more places than the column's scale, or more integer digits than its precision allows, is refused as in JSON. Both SDKs send a decimal column that fits 64 bits at its largest scale as `ScaledDecimal`, and the C# SDK, like the server's JSON reader, reads a JSON fraction's text straight into that kind at the scale it is written with. A column one of whose values does not fit goes as `ScaledDecimal128` (kind 10), every row widened exactly — never as a double (`Aouda.Client`'s writer; `@aouda/client`'s `column.decimal` picks kind 8 or 10 the same way); only a value whose scale would take the column past 38 digits goes as JSON (before this train, every column that did not fit 64 bits went as JSON; NDJSON before **Lead S12**). A frame carries **one scale per decimal column**, its largest: a value at a smaller scale is scaled up exactly, and a value with more places than the target column's scale is refused, as in JSON. A scaled decimal a frame sends into a `String` column is stored as its shortest text, as a JSON column array's number is stored as written (`1.50` is `"1.5"` from a frame and `"1.50"` from JSON; up to this train a frame gave the frame column's scale, `"1.50"`, and `3` beside `2.50` became `"3.00"`). A caller building a `ColumnBatch` can add a scaled column directly (`ColumnBatchBuilder.SetScaledDecimal`). The C# SDK sends frames to a server that advertises them and NDJSON otherwise; the TypeScript SDK does the same from its next release (earlier releases send NDJSON). (**Lead S12, 0.6.0**) Both SDKs of this train send what a frame cannot carry as a JSON column-array body instead of NDJSON (`@aouda/client` from **Lead S14**); an older client's NDJSON is refused by this server. The C# SDK gives every number the kind its JSON text would take on the server (an integral number is an integer, a fractional one a decimal, one past decimal's range a double), sends a `DateTime` that is not UTC and every `DateTimeOffset` as its JSON text, and sends a row as JSON (NDJSON before **Lead S12**) rather than put in a frame a value the frame would change (an integer past 2^53 in a column that has become double) (**BatchFirst S03, 0.1.40** — before, a double loaded into a decimal column rounded to 15 digits, a `float` was widened, and a timestamp loaded into a text column took the server's culture format). The TypeScript SDK's frame writer follows the same rule: a JavaScript number goes as the kind its JSON text takes (an integer as an integer, a fraction as a decimal, digit for digit), and a batch holding one it cannot write that way (exponent notation, an integer only an unsigned 64-bit value holds) goes as NDJSON — from **Lead S14, 0.6.0**, as a JSON column-array body, since a server of **Lead S12** onwards refuses NDJSON (**BL-704, 0.2.0** — before, a fraction went as a double, which a decimal column could store differently).

**JSON column arrays** are the body for curl and for any client without the frame (**Lead S12, 0.6.0**; NDJSON was, until
this train). The server decodes them straight into a column batch, as it does a frame. A column whose rows mix integers and
fractions is read as decimal for every row — except in a `String` column, whose numbers keep their text as sent
(see [values](#column-arrays-the-write-body)).

**Example (single table):**
```
POST /api/databases/my_db/bulk-load/blj_abc123:append
Content-Type: application/json

{
  "seq": 0,
  "columns": ["sensor_id", "value", "recorded_at"],
  "data": [
    [1, 2],
    [98.6, 72.1],
    ["2026-05-22T09:00:01Z", "2026-05-22T09:00:01Z"]
  ]
}
```

**Example (multi-table, a `_table` column required):** a column only one table has is `absent` in the other table's rows.
```
{
  "seq": 0,
  "columns": ["_table", "id", "type", "event_id", "browser"],
  "data": [
    ["events", "event_meta"],
    [1, null],
    ["click", null],
    [null, 1],
    [null, "Chrome"]
  ],
  "absent": { "id": [1], "type": [1], "event_id": [0], "browser": [0] }
}
```

**Response body:**

| Field | Type | Description |
|---|---|---|
| `rowsAppended` | number | Rows accepted in **this** append call. Not necessarily durable yet. |
| `framesSkipped` | number | (**Lead S21a, 0.6.0**) Frames of this body below the job's next number: applied by an earlier body, acknowledged and not applied again. |
| `nextSequence` | number | (**Lead S21a, 0.6.0**) The job's next frame once this body was read; every frame below it is applied. |
| `rowsAppendedToBuffer` | number | Cumulative rows accepted into the session buffer since `:begin`. Not necessarily durable (lost on server crash before sealing). |
| `rowsDurablyCommitted` | number | Cumulative rows sealed into segments so far in this session. **Not durable until `:commit` returns**: a server crash before the job commits discards the whole job, these rows included, and the job's idempotency key then loads afresh (**Lead S20b, 0.6.0**: this said "what a crash cannot take away", which no build has done). **Not the resume offset** (**Lead S14, 0.6.0**: this said it was): after a reconnect, send the same `:begin` with the same idempotency key and resume from its `nextSequence` (**Lead S21a, 0.6.0**; it was the cursor's `resumeFromRow`) — see the `:begin` response above. |
| `acceptedAtUtc` | string | ISO 8601 UTC timestamp. |
| `segmentsSealedSoFar` | number | Segments sealed across all tables in this job so far. |

**Errors:**

| Code | Status | When |
|---|---|---|
| `BULK_LOAD_JOB_NOT_FOUND` | 404 | `jobId` not found or session expired, or the job ended because its database closed under this request (nothing committed; load it again), or a job of the database as it was before a drop and create, a restore in place or a reopen — unless the database's own records hold it as committed ([idempotency keys](#idempotency-keys)). |
| `AUTHORIZATION_DENIED` | 403 | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| `BULK_LOAD_INVALID_STATE` | 409 | Job is not in `"appending"` state. |
| `BULK_LOAD_TABLE_LOCKED` | 409 | Another job holds one of the job's tables: at once under `conflictPolicy: "failFast"`, once the job has waited 30 s under `"block"`. `Retry-After` is set; a body that commits is answered the same. See [a table another load holds](#a-table-another-load-holds-bulk_load_table_locked). It was `BULK_LOAD_INVALID_STATE`. |
| `MEMORY_BUDGET_EXCEEDED` / `WAL_CAPACITY_EXCEEDED` | 503 | (**WorkloadCore S16, 0.3.0**) The job's load already failed for capacity — for example its memory wait ran out after `:begin` returned. `Retry-After` is set; it is what `:commit` would answer (it used to be a 409 asking for `:commit`). The job has **failed**: nothing of it was committed, `:status` reads `failed` with this code from the moment its load ended, and every later `:append` (a committing body included) and `:commit` answers the same `503`. Wait `Retry-After` and run the load again from `:begin`: the same idempotency key now begins a **new** job (another `jobId`), from its first frame. Before, the job stayed open: a keyed `:begin` handed back the dead job, whose next `:append` was the same `503`, until the idle sweep aborted it (up to `SessionIdleTimeoutMinutes` + 60 s). Unlike the decode refusal below, a keyed `:begin` that answers another job is how a client tells the two apart. |
| `MEMORY_BUDGET_EXCEEDED` | 503 | (**BL-831, 0.3.0**) A column-batch body could not get the memory to decode its next frame: each column's array is asked of the memory queue before it is allocated, waiting at most one sampling tick. The session stays open and the frames queued before the refusal stay credited: wait `Retry-After` and resume as on any reconnect (the same `:begin`, from its `nextSequence` — **Lead S21a, 0.6.0**; it was `resumeFromRow`). It used to fail on the heap mid-frame and answer `500`. |
| `STATEMENT_TOO_LARGE` | 400 | A frame whose arrays, one or all of them together, need more memory to decode than the server may give any one request, or a JSON body whose decode does: no idle server could decode it. Refused at once, **no `Retry-After`**; `details` is the remedy (smaller frames, or several JSON bodies) followed by the credited rows (`rowsAppended=…, nextSequence=…`): the frames before it stay queued and credited and the job stays open — send the rest from `nextSequence` in smaller frames. Before, a frame waited 10 s and was `503 MEMORY_BUDGET_EXCEEDED` with a `Retry-After`, every time, and a JSON body was `413 INVALID_REQUEST`. |
| `BULK_LOAD_MISSING_DISCRIMINATOR` | 400 | Multi-table job and a row is missing `_table`, or names a table outside the job; none of its frame's rows is applied (**Lead S21a, 0.6.0**). `details: frame={f}, row={n}, …` (**Lead S12, 0.6.0**: was `lineNumber=N`). |
| `ROW_OBJECTS_UNSUPPORTED` | 415 / 400 | (**Lead S12, 0.6.0**) `415`: an NDJSON body (`application/x-ndjson`), no longer read. `400`: a JSON body that carries `rows`. Nothing is appended. Send frames or [column arrays](#column-arrays-the-write-body). |
| `INVALID_REQUEST` | 400 | A JSON body that is not valid column arrays (it appends nothing), or a malformed frame (the frames before it stay credited). A frame `Double` cell that is NaN or ±Infinity, as `POST …/rows` refuses it: *"Column 'px' row 2 of frame 0 is NaN: a Double cell must be finite (JSON cannot carry NaN or Infinity). None of the frame's rows was applied."* — it was stored. A JSON array or object for a scalar column, naming the column and the row. |
| `BULK_LOAD_CURSOR_MISMATCH` | 409 | (**Lead S21a, 0.6.0**) The body's first frame is above the job's next number: frames between them were never applied. Nothing of the body is applied; `details` name `nextSequence`. (It was documented as "resumed below `rowsDurablyCommitted`", which no server answered.) (**Lead S21b, 0.6.0**) Also a body whose end frame commits and names fewer frames than the job holds: nothing committed. |
| `BULK_LOAD_INVALID_STATE` | 409 | The job is committing, committed, aborted or failed. (**Lead S21b, 0.6.0**) `details` name the state (`state=Committing`, …): a body sent again while its own commit runs reads `Committing` — wait, then `:begin` with the job's key. |
| `BULK_LOAD_SCHEMA_CHANGED` | 409 | A body that commits the job, when a column the job pinned at `:begin` changed type or went away, or (**MemExact, MqConverge, next train**) the table's primary key changed (`details` is `table` alone; the message names both keys), or a column it pinned was made `unique`, given a `references`, a new `derived` expression or `autoIncrement` (as `:commit`). |
| `BULK_LOAD_PREDECESSOR_NOT_COMMITTED` | 409 | (**Lead S21b, 0.6.0**) A body that commits a job begun with `afterJobId`: the job it follows failed or was aborted, so this one is not committed and none of its rows is loaded. `details` name `afterJobId`. Also answered by `:commit`. |
| `BULK_LOAD_COMMIT_QUEUED` | 409 | (**Lead group 5 review, 0.6.0**) A body whose end frame commits its job, for a job still queued behind another load on its tables: the body's frames were applied (`details`: `nextSequence`, `rowsAppended`), nothing was committed, and the job is open. Send `:commit`; send no row again. |
| `BULK_LOAD_LOST` | — | (**Lead S30, 0.6.0**) Not a response's status: the `errorCode` of a job `GET {jobId}` reports `"lost"` — answered `accepted` by `:commit` (`wait: "accepted"`), then lost before its commit point. Nothing of it is durable; load it again. (**Lead S26c, 0.6.0**) Also an `"os"` job dropped at the open after a power loss (`durability: "os"`): load it again with the same idempotency key. |
| `FRAME_VERSION_UNSUPPORTED` | 415 | (**Lead S09, 0.6.0**) An `ACB1` body, or the retired `application/vnd.aouda.column-batch` type. Nothing is queued. Upgrade the client. |

---

### `POST {jobId}:commit`

Commit the session. The beginning principal only: another is `403 AUTH_POLICY_DENIED` with remedy `none` and nothing is committed (**BL-1278, BL-1170, 0.9.0**). All sealed segments become queryable.

(ADR 0020 `CS-4`) **A commit ends the subscriptions of the tables it wrote.** For each table the job wrote rows into, every subscription of the table (a caller the table's policy denies hears nothing) receives one [`loaded`](#loaded) notice `{ type, id, table, job, version, token, ended: true }` and is unregistered; the client subscribes again, without `resume_from`, and its new snapshot is read after the load is visible. No `change` is sent for a loaded row. A job that wrote three tables sends one notice on each; a table it wrote no row into sends none; an aborted job sends nothing. The notice is **published first thing past the commit point — before the write-concern wait**, the commit's other work and the call's return: a load whose write-concern barrier then times out (`writeConcernTimedOut: true`) has already told its subscribers, and the idempotent retry of a committed job, answered from its record, sends nothing more. The notice carries no row count. See [Notices](#subscription-notices).

(**Lead S21b, 0.6.0**) A job whose last body is column-batch frames
can [commit in that body's end frame](#a-body-that-commits-its-job-lead-s21b-060) instead, with the same options and the same
answer; `:commit` is for a job whose last rows went as JSON, a resumed job whose bodies the server already holds, or an empty job.
A job begun with `afterJobId` is refused here too, `409 BULK_LOAD_PREDECESSOR_NOT_COMMITTED`, if the job it follows did not commit.

(**Lead S30, 0.6.0**) **`wait: "accepted"` answers before the commit point.** By default `:commit` answers once the job is
committed. With `wait: "accepted"` it answers once the job's rows have ended and it holds its place in its tables' commit order — its
commit then runs on without the caller. That answer says `state: "accepted"`, and **the job is not durable yet and may be lost**: if
the server stops before the job's commit point, or its commit fails, nothing of it is kept. `accepted` never means committed:

- The answer carries the job's `rowsLoaded`, `tables` and a `token`. A read presenting that token **waits until the job is visible**
  (on the primary, for a materialized query over the loading tables, and on a replica), so a client that reads its own load with the
  token never reads it half there. `committedAtUtc` is `null`, `perTableRowCounts` is empty, `segmentsCreated` is `0`,
  `writeConcernAchieved` is `"none"` and `mqStatus` is `"behind"`.
- **The outcome comes from [`GET {jobId}`](#get-jobid)**: `state` is `"accepted"` while the commit runs, then `"completed"` (with the
  job's rows and commit `token`) or `"lost"` (`errorCode` `BULK_LOAD_LOST`) — or, for a `validation: "strict"` job whose commit
  found a duplicate key, `"failed"` with `errorCode` `BULK_LOAD_DUPLICATE_PK` (**BL-1163, 0.6.0**: it read `"lost"`). Ask with
  `waitMs` to be answered when it settles. Both SDKs ask as soon as the accepted answer arrives (**BL-1140, 0.9.0**). After a
  restart that cut the job off, `GET {jobId}` answers `"lost"` (`200`, `errorCode` `BULK_LOAD_LOST`): load it again. Once the server's
  log has moved past the job (a checkpoint), it answers `404 BULK_LOAD_JOB_NOT_FOUND`. A `404` before one hour from the accepted answer is
  still lost: nothing of it is durable, load it again. A `404` at or after that hour is unknown: it cannot tell a lost job from a
  committed one the server has forgotten, and that tick is the first on which a committed header may be forgotten. Both SDKs reject it
  as unknown rather than lost (**BL-1140, 0.9.0**). The server keeps a committed job's
  record for at least an hour after its commit (or `Aouda:BulkLoad:IdempotencyWindowMinutes`, if longer). A `200` `state: "lost"` with
  `BULK_LOAD_LOST` is unchanged: load it again. A job that passed its commit point is never answered `"lost"`, even when work after it
  failed (**Lead group 7 review, 0.6.0**). Don't infer the outcome from the token: a lost job's token reads as covered once the log
  moves past it, and its rows are not there.
- **"Accepted" frees the loader, not the table.** A write into a table the job loads still waits for the job, as it does for any load.
- A job the server cannot accept — one that writes no closing log frame, or a database without a WAL — is answered when committed,
  `state: "committed"`: a stronger answer than asked for, never a weaker one.
- It is not combined with `waitForDeferredWork: true`, `mqWaitMs` above `0` or a `writeConcern` other than `"acknowledged"`, which
  each wait for the commit: those are refused `400 BULK_LOAD_INVALID_OPTIONS`, nothing committed. Both SDKs expose it
  (`BulkLoadOptions.CommitWait = Accepted` / `commitWait: "accepted"`): an accepted handle, and an outcome that completes at the
  job's outcome.

**Request body:**

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `database` | string | Yes | — | Database name. |
| `jobId` | string | Yes | — | Job identifier (also in the path). |
| `nextSequence` | number? | No | — | (**Lead S21a, 0.6.0**) The frames this client sent (the number after its last). When given, the commit is refused `409 BULK_LOAD_CURSOR_MISMATCH` — nothing committed, the job still open — unless the job applied exactly these; `details` name the job's `nextSequence`. Omitted: the job commits what it applied. Both SDKs send it (`@aouda/client` from **Lead S22, 0.6.0**). |
| `waitForDeferredWork` | bool | No | `false` | If `true`, the response is held until all post-processing (PK index rebuild, CSC mirror) completes. (**Freeze-1, next train**) There are no RaBitQ encodings any more. |
| `writeConcern` | string? | No | the table's, else the database's | Replication barrier. Allowed: `"acknowledged"`, `"majority"`, `"all"`. `majority` / `all` on a database at durability `os` is refused `400 WRITE_CONCERN_UNSUPPORTED_FOR_DURABILITY` before anything is committed. A load's write concern is an ordinary write's: resolved from this member, else the table's, else the database's, and waited for at the end of the job's closing frame by the server's one write-concern wait, bounded by the table's or database's `writeConcernTimeoutMs`. A server that is in no replica set waits for nothing and answers `writeConcernAchieved: "one"`, `writeConcernTimedOut: false`. Until the train nothing waited: a `majority` / `all` load on a `Replicate` database was answered `writeConcernTimedOut: true` at once, and on a `DoNotReplicate` one as achieved. (Replication itself is not supported yet — [Replication](../guides/replication.md).) |
| `writeConcernTimeoutMs` | number? | No | — | **Not read** (**BL-2096**, open): the member is accepted and has no effect. The wait is the table's `writeConcernTimeoutMs`, else the database's (default 5 000 ms), as an ordinary write's is; a client that sends `200` waits that timeout, not 200 ms, and one that relies on a longer wait is not given it. On timeout, `:commit` still answers `200 OK` with `writeConcernTimedOut: true` and `writeConcernAchieved: "one"`: the load is committed and durable on this node. |
| `mqWaitMs` | number? | No | `0` (**LoadSpeed M.2, 0.4.0**; `30000` in 0.3.0) | (**WorkloadCore S09, 0.3.0**) How long `:commit` waits, after the load is durable and its table locks are released, for every materialized query the load's rows reach to be current for the load. `0` = do not wait. `0`–`600000`; outside that, `400 BULK_LOAD_INVALID_OPTIONS`, checked before anything is committed. The answer is `mqStatus` below. |
| `wait` | string? | No | `"visible"` | (**Lead S30, 0.6.0**) `"visible"`: answered once the job is committed. `"accepted"`: answered once the job is accepted, before its commit point — not durable yet (see above). Any other value is refused `400 BULK_LOAD_INVALID_OPTIONS`. Also taken by a body's end frame that commits its job. |

**Response body:**

| Field | Type | Description |
|---|---|---|
| `jobId` | string | Echo of job ID. |
| `state` | string | (**Lead S30, 0.6.0**) `"committed"`: the job is committed, and the fields below are its result. `"accepted"` (only with `wait: "accepted"`): its rows have ended and its commit is running — **not durable yet**; its outcome comes from `GET {jobId}`. |
| `tables` | string[] | Tables involved in the load. |
| `rowsLoaded` | number | Total rows the job loaded across all tables: durably committed when `state` is `"committed"`. When it is `"accepted"` (**Lead S30, 0.6.0**), the rows the job took, **not durable yet**: its outcome (`GET {jobId}`) says whether they are. |
| `expiredRows` | number? | (**Horizon, 0.5.0**) Rows the load sent that were left out because their time lay below their table's [retention](../guides/retention.md) horizon, or was an explicit `null` — accepted, never written, never visible, not in `rowsLoaded`. **Omitted when 0.** Such a table is loaded one segment per time slice and never spilled ([Bulk Load](../guides/bulk-load.md#loading-a-table-with-retention)). |
| `scenarioRowsInvalid` | number? | Rows of a **restore** load (`restore: true`, the server operator's) into a [scenario table](../guides/formulas.md) that name no cell an override may target today — their target table, column or row dropped or changed after the row was written. They are loaded as dumped, counted in `rowsLoaded`, and read back `invalid` by an evaluation or a Keep. Any other load refuses such a row (`400 FORMULA_OVERRIDE_INVALID`). **Omitted when 0.** |
| `perTableRowCounts` | object | Per-table row counts (`{ tableName: count }`). Always present. |
| `segmentsCreated` | number | Total segments created. |
| `committedAtUtc` | string? | ISO 8601 UTC commit timestamp; `null` in an `accepted` answer (**Lead S30, 0.6.0**). (**Lead S20a, 0.6.0**) The time of the job's commit record — its closing `BulkLoadCommitted` frame's when it wrote one, else the catalog record that published its segments — not the time the response was written. |
| `deferredWorkCompleted` | boolean | Whether deferred work completed before this response was sent. |
| `token` | string | Commit consistency token of the closing `BulkLoadCommitted` frame (42-hex). Replaces the former `walPosition` number. Replicas that have applied this token have the complete load (**Lead S18a, 0.6.0**: a replica now covers it only once every segment is fetched; see `bulkLoadHold` on [`GET /admin/replication/status`](#get-adminreplicationstatus). Since **BL-945** a replica covers it once its apply has catalogued the load, whose files reach it before the closing frame; `bulkLoadHold` names an accepted load not yet visible, not a closing frame). (**WorkloadCore S09, 0.3.0**) On a single node, where a load writes no closing frame, it is the WAL head at the load's commit (it used to carry position 0): a read with it requires the load, and so waits for the load's materialized queries. (**Lead S20a, 0.6.0**) What the token names, exactly: a position at which this node already shows the load — the closing frame's when the load wrote one, else the WAL head read at the commit point, else position 0 on a database without a WAL (covered at once). It is kept in the job's commit record, so a replayed `:begin` returns the same token. |
| `durability` | string | (**Lead S26c, 0.6.0**) The job's level, `"strict"` or `"os"`. Always present, an `accepted` answer included. |
| `validation` | string? | (**Lead S27a, 0.6.0**) The validation the job was checked at, `"coerce"` or `"strict"`. |
| `writeConcernRequested` | string | Echo of `writeConcern` from request. |
| `writeConcernAchieved` | string | Strongest write concern achieved before return. May be weaker than `writeConcernRequested` if `writeConcernTimedOut`. |
| `writeConcernTimedOut` | boolean | `true` when requested write concern was not satisfied within the timeout. The load is still durable. |
| `progress` | object? | Present only when `waitForDeferredWork: true`. Fields: `cscMirrorsCompleted`, `cscMirrorsTotal`, `pkIndexRebuildCompleted`, `pkIndexRebuildTotal`. (**Freeze-1, next train**) `ivfAssignmentsCompleted`, `ivfAssignmentsTotal`, `raBitQEncodingsCompleted` and `raBitQEncodingsTotal` are removed. |
| `mqRebuildStatus` | string | **BL-419 (0.1.22).** Materialized Query rebuild status at the moment of commit — same allowed values and meaning as the `:status` field below. For an `"auto"` load that reaches any query it is `"pending"` or `"inProgress"`, never `"completed"` from the commit itself (**WorkloadCore S09, 0.3.0**); it was `"completed"` for an `"auto"` load whose queries were written in its own commit (**ColumnarCore S12, 0.2.0**). Poll `GET {jobId}:status` for this field rather than calling `:refresh`, which would queue behind the already-scheduled rebuild and then re-scan the whole source table a second time. |
| `mqStatus` | string | (**WorkloadCore S09, 0.3.0**) Whether the materialized queries the load's rows reach (over the loaded tables, and every query built on them) were current for the load when `:commit` returned: `"current"` all of them were, within `mqWaitMs`; `"behind"` the wait ended first, and their maintenance is still running — or (**WorkloadCore S16, 0.3.0**) one of them can only be brought current by a rebuild (it is holed, in `Error`, or its rebuild is waiting for memory), which `:commit` does not wait for: it answers `"behind"` as soon as the others are current — (**release blockers, 0.3.0**) and so is a query that is behind only because a query it is built on is being rebuilt; and if the wait itself fails (the heap, say) the commit is still answered as committed, `"behind"`; `"skipped"` a `"skip"` load — the queries are behind until refreshed; `"none"` no query reads the loaded tables. (`"deferred"`, for a `"deferred"` load, until the 0.4.0: **LoadSpeed K31** folded that option into `"auto"`.) |
| `mqFrontierToken` | string? | (**WorkloadCore S09, 0.3.0**) The lowest frontier among the load's queries when `:commit` returned, as a consistency token: a read of those queries with it is served at once. Absent when the load reaches no query. (**MqConverge, next train**) The lowest `coveredThrough` among them, not the lowest frontier: a position each result is proven to hold. With `mqStatus` `"current"` it is at or past the load's `token`; with `"behind"` it is what the results hold now, and can be **older than the load, or the database's first position** (`coveredThrough` is not known again after a restart until the query is first proven current, and does not move while a chain of queries never settles) — a read with it is served at once only while no hole is open and no load is owed on the chain. To wait for the load, wait for its `token`. |
| `mqWaitedMs` | number | (**WorkloadCore S09, 0.3.0**) How long `:commit` waited for the load's queries, in milliseconds. |

**`:commit` waits for the load's queries, bounded** (**WorkloadCore S09, 0.3.0**). After the load is durable and its table locks are released,
`:commit` waits up to `mqWaitMs` for the load's materialized queries to be current for it, then answers either way.
(**LoadSpeed M.2, 0.4.0**) **By default it does not wait:** `mqWaitMs` omitted is `0`, so a load whose queries are still
catching up answers `mqStatus: "behind"` at once; send `mqWaitMs` to wait (it was 30 s by default in 0.3.0). The wait
holds no lock and refuses nothing: the load is durable whatever `mqStatus` says, and `"behind"` is not an error. To read the
queries current, read with the commit's `token` (which waits for them, as for any write), or wait on `mqRebuildStatus`.


**Errors** (**WorkloadCore, 0.3.0**):

| Code | Status | When |
|---|---|---|
| `BULK_LOAD_JOB_NOT_FOUND` | 404 | The job's database closed under this `:commit` — dropped, restored in place, quarantined, or the server stopped — before the job's commit point. Nothing of it was committed and none of its files are left: run the load again from `:begin` once the database is open. It was `500 INTERNAL_ERROR`. Also a job of the database as it was before a drop and create, a restore in place or a reopen ([idempotency keys](#idempotency-keys)), and a job that is not found or whose session expired. |
| `BULK_LOAD_TABLE_LOCKED` | 409 | Another job holds one of the job's tables, as at `:append`; nothing was committed. `Retry-After` is set, and the same `:commit` again answers the same. See [a table another load holds](#a-table-another-load-holds-bulk_load_table_locked). It was `500 INTERNAL_ERROR`. |
| `WRITE_CONFLICT` | 409 | A job whose keys are checked at its commit (`validation: "strict"`, or a table with an Expression column) waited 30 s for the writes in flight on its table and they had not finished. Nothing was committed: send the load again from `:begin`. It was `500 INTERNAL_ERROR`. |
| `BULK_LOAD_SCHEMA_CHANGED` | 409 | A column the job pinned at `:begin` changed type or was dropped, or its table was dropped or created again, or (**MemExact, MqConverge, next train**) the table's primary key changed at every `validation` (before, such a load could commit a row whose new key the table already held) (`details` is `table` alone; the message names both keys), or a column it pinned was made `unique`, given a `references`, a new `derived` expression or `autoIncrement`; nothing of the job is visible. `details`: `table; column; pinned; now` (`table` alone for a key change). Begin the load again. A column added meanwhile does not refuse the job. |
| `BULK_LOAD_PREDECESSOR_NOT_COMMITTED` | 409 | The job it follows (`afterJobId`) did not commit — or had not taken its tables within the 30 s this one waits for it (it was `500 INTERNAL_ERROR`). Nothing was committed. |
| `BULK_LOAD_DUPLICATE_PK` | 409 | (**Lead S27a, 0.6.0**) A job at `validation: "strict"` — or any job, in a table with an Expression column (**BL-1488, 0.15.0**) — holds a primary key twice, or one the table already holds. Nothing of it was committed; the message names the table and the key, and `details` is `{"table", "sampleKeys", "totalDuplicateCount", "withinJob"}` (the check stops at the first key). Deduplicate the source and load it again, load at `"coerce"`, or upsert the rows. The check waits for the writes that were in flight on the table when the job began to commit, so an insert racing the load and the load never both write one key. |
| `INVALID_REQUEST` | 400 | (**Lead S27a, 0.6.0**) A row the engine refused (a column the table does not have, a missing key): the same rule as `:append`'s frame check, for a row that reached the engine another way. Nothing committed. |
| `IDENTITY_STAMP_REQUIRED` and the other insert-transform codes | 400 | (**BL-1277, 0.9.0**) `:commit` of a row the insert transform refuses. The code is the one a REST insert already returns for that row (`IDENTITY_STAMP_REQUIRED`, `TRANSFORM_DERIVED_READONLY`, `CONSTRAINT_CHECK_VIOLATION`, `TRANSFORM_ROUTE_UNMATCHED`, `TRANSFORM_ROUTE_AMBIGUOUS`, and the other codes the exception carries), with `rowErrors`. `GET {jobId}` shows `state: "failed"` and that `errorCode`. Nothing was committed. Fix the row and run the load again from `:begin`. A failure after the commit point is still the 500 below and must not be sent again. |
| `MEMORY_BUDGET_EXCEEDED` | 503 | The engine refused memory for the load's commit; or (**WorkloadCore S07, 0.3.0**) the load waited its lock-acquisition timeout for its memory before it started — a load asks for its memory before it takes its tables' locks, so a load waiting for memory no longer holds up inserts into them; or the commit's segment write hit the managed heap's hard limit — (**BL-831 / BL-928, 0.3.0**) the spill merge included: a merge that runs out of memory is refused and nothing is applied, never published as a misaligned segment (it answered `500`). `Retry-After` is set. |
| `DISK_FULL` | 507 | The disk filled before the job's commit point (segment files, the closing frame or the commit record). Nothing was committed; `Retry-After: 30`. Free space, then `:begin` the load again. `:append` answers it the same way. |
| `WAL_FAILED` | 503 | The database's WAL stopped after an earlier failed write or sync; nothing was committed, `Retry-After: 60`; it clears at a restart. |
| `WAL_CAPACITY_EXCEEDED` | 503 | The WAL reached its refusal line (`T27`) during the commit. `Retry-After` is set — (**WorkloadCore S16, 0.3.0**) to the server's estimate of when the log will be back under `T26`, from the rate it has been freeing log (1–300 s), not a constant 1 s. (**BL-956, 0.4.0**) At most **30 s** (half of the 60 s a bulk-load request may be refused in a row), and `10` before any rate is measured — it was the time between periodic checkpoints, 300 s by default. |

The session is **failed** either way: the engine has aborted the load, and `GET {jobId}` shows `state: "failed"` with the
same `errorCode`. A repeated `:commit` of that job answers the same 503 rather than a 409. Wait `Retry-After`, then run the
load again from `:begin`. Before this change both refusals answered **500 `INTERNAL_ERROR`** with no `Retry-After`.

⚠️ **A failure after the load's commit point is never a 503** (**WorkloadCore, 0.3.0**). Once a load's rows are durable,
whatever fails after that — the managed heap included — answers **500 `INTERNAL_ERROR`** with the message *"Bulk-load committed,
but work after its commit point failed. The rows are durable: do not send the load again."* and no `Retry-After`. Do not run that
load again: its rows are in the table, and a second load would add them twice.

---

#### A table another load holds (`BULK_LOAD_TABLE_LOCKED`)

One job at a time streams rows into a table. A job that cannot have one of its tables — at once under
`conflictPolicy: "failFast"`, after a 30 s wait that starts when the job begins under `"block"` — is refused **`409
BULK_LOAD_TABLE_LOCKED`** at its next `:append`, at an `:append` whose body commits, and at `:commit`. The job has failed (`GET {jobId}`:
`"failed"`, `errorCode` `BULK_LOAD_TABLE_LOCKED`) and nothing of it was committed; every later `:append` and `:commit` of it answers the
same. **Send the load again from `:begin`** after `Retry-After`: its idempotency key starts a new job.

```json
{
  "error": "Table 'Trades' is locked by bulk-load job '6fada2b6…'; this job waited 30 s for it. Nothing of job '…' was committed: …",
  "code": "BULK_LOAD_TABLE_LOCKED",
  "details": "{\"table\":\"Trades\",\"activeJobId\":\"6fada2b6…\",\"waitedMs\":30000,\"holderState\":\"appending\",\"holderIdleSeconds\":127,\"sweptInSeconds\":533}",
  "requestId": "…"
}
```

`details` is a string of JSON:

| Member | Present | What it is |
|---|---|---|
| `table` | always | The locked table; of a job over several, the one that is held. |
| `activeJobId` | always | The job that holds it. Its beginner may [`:abort`](#post-jobidabort) it, and its beginner or a principal holding `manage` on the database may [`:force-abort`](#post-bulk-loadforce-abort) it. Its id lets nobody else append to, commit or abort it. |
| `waitedMs` | always | How long this job waited; `0` under `"failFast"`. |
| `holderState` | the holder was begun on this server | Its state, as `GET {jobId}` names it. Absent for an embedded load. |
| `holderIdleSeconds` | as above | How long ago it last made progress. |
| `sweptInSeconds` | as above, `holderState` is `"acquired"` or `"appending"`, it has been idle for more than 60 s, and `SessionIdleTimeoutMinutes` is not `0` | If it stays idle, the server aborts it and releases the table within this many seconds. |

`Retry-After` is `10`, or, when `sweptInSeconds` is present, that number (at most `60`).

---

### `GET {jobId}`

_The route is `GET /api/databases/{db}/bulk-load/{jobId}` (no `:status` suffix)._

Get current session state and progress. The beginning principal only: another is `403 AUTH_POLICY_DENIED` with remedy `none` and the body has no `token`, including a committed job whose session is gone (**BL-1278, BL-1170, 0.9.0**).

(**Lead S30, 0.6.0**) **Query parameter `waitMs`** (`0`–`60000`, default `0`; outside that `400 BULK_LOAD_INVALID_OPTIONS`):
for a job whose commit is running — `committing`, or `accepted` — the answer waits up to that long for the job to settle (committed,
failed, lost or aborted), then answers as it stands. This is how a client learns an accepted job's outcome without polling.

A `404 BULK_LOAD_JOB_NOT_FOUND` before one hour from an accepted answer is still lost: nothing of the job is durable, so load it
again. A `404` at or after that hour is unknown. It cannot tell a lost job from a committed one the server has forgotten, and that
tick is the first on which a committed header may be forgotten. Both SDKs treat it as unknown rather than lost (**BL-1140, 0.9.0**).
The server keeps a committed job's record for at least an hour after its commit (or `Aouda:BulkLoad:IdempotencyWindowMinutes`, if longer).

**Response body:**

| Field | Type | Description |
|---|---|---|
| `jobId` | string | Job identifier. |
| `tables` | string[] | Tables being loaded. |
| `state` | string | Current state. Allowed values: `"acquired"`, `"appending"`, `"committing"`, `"deferred"`, `"completed"`, `"failed"`, `"aborted"`; (**Lead S30, 0.6.0**) `"accepted"` — answered `accepted` by `:commit`, its commit running, not durable yet — and `"lost"` — accepted, then lost before its commit point (the server stopped, or its commit failed): nothing of it is durable, `errorCode` is `BULK_LOAD_LOST`. A restart that cut an accepted job off answers `"lost"` for it while the server's log still holds the job. (**Lead S26c, 0.6.0**) `"lost"` is also an `"os"` job dropped at the open after a power loss — its files did not match the length and xxHash128 its commit record names — answered with `durability: "os"`; its idempotency key no longer names a commit, so a `:begin` with the same key loads it again. |
| `durability` | string? | (**Lead S26c, 0.6.0**) The job's level, `"strict"` or `"os"`. Omitted when unknown — an accepted job lost before its commit point. |
| `validation` | string? | (**Lead S27a, 0.6.0**) The job's validation, `"coerce"` or `"strict"`. Omitted when the server no longer knows it (after a restart). |
| `token` | string? | (**Lead S30, 0.6.0**) The job's commit token once `"completed"` (from its commit record after a restart too); the `accepted` answer's token while `"accepted"`. Absent otherwise. |
| `rowsAppendedToBuffer` | number | Rows in buffer (not yet durable). |
| `nextSequence` | number | (**Lead S21a, 0.6.0**) The job's next frame; every frame below it is applied. |
| `rowsDurablyCommitted` | number | Durably committed rows. |
| `segmentsSealed` | number | Segments sealed so far. |
| `startedAtUtc` | string | ISO 8601 session start time. |
| `lastUpdatedUtc` | string | ISO 8601 last state update time. |
| `progress` | object? | Deferred work progress. Same structure as in commit response. Null if no deferred work is in progress. |
| `mqRebuildStatus` | string? | Materialized Query rebuild status after commit. One of `"pending"`, `"inProgress"`, `"completed"`, `"skipped"`, `"failed"`, `"unknown"` (and `"deferred"` until the 0.4.0). Present when the job has committed; null or absent while still in `"appending"` state. `"skipped"` means `postLoadMqBehavior` was `"skip"` or there are no dependent materialized queries. **`"deferred"` (BatchFirst, 0.1.40; gone in the 0.4.0, LoadSpeed K31)** meant the load was `postLoadMqBehavior: "deferred"` and its job was pending the table's deferred pass. An `"auto"` load whose table is still loading is `"pending"` until the catch-up has brought it in (**LoadSpeed M.3**), and `"failed"` if a pass after its commit leaves it owed only by queries in `error` (their rebuild failed; they are retried, or `:refresh` them). **`"unknown"` (BL-419, 0.1.22)** is the answer for a job whose in-memory session is gone (e.g. after a server restart) and is reconstructed from the WAL alone (**Lead S20a, 0.6.0**: from the job's commit record, which keeps its rows past any checkpoint; an aborted job reads as not found after a restart, as an unknown one does) — neither records rebuild progress, so this value is **terminal**: it will not transition to another value for this job. Treat it like `"skipped"`/`"completed"` for polling purposes (stop), not like `"pending"`/`"inProgress"` (keep waiting). |
| `error` | string? | Human-readable error message. Set when `state = "failed"` or `"lost"`. |
| `errorCode` | string? | Error code when `state = "failed"` — `BULK_LOAD_DUPLICATE_PK` for an accepted strict job its commit refused (**BL-1163, 0.6.0**) — or `BULK_LOAD_LOST` when `"lost"`. |

---

### `GET :list`

List the sessions this credential began. Another credential's job is omitted, not a 403 for the list (**BL-1278, BL-1170, 0.9.0**).

**Response body:**

| Field | Type | Description |
|---|---|---|
| `database` | string | Database name. |
| `jobs` | array | Array of status objects (same structure as `:status` response). |
| `snapshotUtc` | string | UTC timestamp of this snapshot. |

---

### `POST {jobId}:abort`

Abort an in-flight session. The beginning principal only: another is `403 AUTH_POLICY_DENIED` with remedy `none` and the job is not aborted (**BL-1278, BL-1170, 0.9.0**). A missing job is `404 BULK_LOAD_JOB_NOT_FOUND` — and so is a job of the database as it was before a drop and create, a restore in place or a reopen.

### `POST bulk-load:force-abort`

Operator abort of an in-flight session. The beginning principal, or one that holds `manage` on the database. Anyone else is `403 AUTH_POLICY_DENIED` and the job is not aborted (**BL-1278, BL-1170, 0.9.0**). Releases table locks and records the abort reason in the WAL.

**Request body:**

| Field | Type | Required | Description |
|---|---|---|---|
| `database` | string? | No | Database name (may also be in path). |
| `jobId` | string? | No | Job identifier (may also be in path). |
| `reason` | string | Yes | Operator-supplied reason, recorded in the WAL frame. |

**Response:** `200 OK` (no body).

**Errors:**

| Code | Status | When |
|---|---|---|
| `BULK_LOAD_JOB_NOT_FOUND` | 404 | Job not found. |
| `ALREADY_TERMINAL` | 409 | Job is already in a terminal state (`completed`, `aborted`, `failed`). |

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
| 2.9 | 0.3.0 (ColumnarRead) | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| 2.10 | 0.3.0 (WorkloadCore) | **WorkloadCore S09:** materialized-query maintenance is off the commit — an insert's `200` and an `"auto"` load's `:commit` no longer wait for their queries to be written. Bulk-load `:commit` gains `mqWaitMs` (a bounded wait for the load's queries, default 30000) and answers `mqStatus`, `mqFrontierToken` and `mqWaitedMs`; `mqRebuildStatus` is never `"completed"` from the commit itself; a single-node load's `token` is the WAL head at its commit. **WorkloadCore S10:** every load but a `"skip"` one is a pending job brought in by the table's pass (`"auto"` starts it at the commit); the ingest-fed path is gone; a query owing a load reports `isStale: true`, `pendingDeferredJobs` ≥ 1 and `current: false` with a new `staleReason` wording, and is not selected by `staleOnly`; a rebuild refused memory waits for room instead of being retried on timers. No field added or removed. **WorkloadCore S17:** `GET /api/server/memory` loses `resourceMode`, `headroomRatio`, `resourceModeTransitions` and the `headroom` block (the resource mode is deleted); a memory refusal's `Retry-After` is the queue's estimate, or 10 s, never a constant 1 s. **Release blockers:** every endpoint answers a capacity refusal `503` + `Retry-After` (`MEMORY_BUDGET_EXCEEDED` / `WAL_CAPACITY_EXCEEDED`) and a write conflict `409 WRITE_CONFLICT` — some answered `400`, `409` or `500` before (BL-921, BL-881); the result ceiling is `400 RESULT_TOO_LARGE` with no `Retry-After` (it was `503`); a token refresh refused for capacity is `503` and keeps its token, and of two concurrent refreshes with one token exactly one succeeds (BL-841); a materialized-query create whose first build is refused for capacity answers `204` with the query behind (BL-884); bulk-load `:append` is refused `503` before it decodes when memory is short (BL-831). No field added or removed. |
| 2.11 | 0.4.0 (LoadSpeed) | **LoadSpeed M.2:** bulk-load `:commit`'s `mqWaitMs` defaults to `0` (it was `30000`) — a commit with queries answers `mqStatus: "behind"` at once unless the request asks to wait. No field added or removed. **LoadSpeed K31 (breaking):** `postLoadMqBehavior: "deferred"` is refused `400 BULK_LOAD_INVALID_OPTIONS` (use `"auto"`); `mqStatus` and `mqRebuildStatus` lose `"deferred"`. **LoadSpeed K5 (BL-980, BL-944; breaking):** `GET /api/tables` drops `rowCountIsExact` (`rowCount` is always exact) and always carries `createdAt` / `lastModifiedAt`; an aggregate materialized query whose `groupByColumns` are plain strings is `400`; an application database accepts only its URL issuer on access tokens; a point-in-time restore of a backup without a WAL-root incarnation fails at staging. Refusals: a refusal no other code names is `503 SERVICE_UNAVAILABLE` + `Retry-After`, `SERVER_STARTING` carries `Retry-After: 5`, a refused notification-provider `DELETE` is `503`, and a wrapped refusal on `POST …/materialized-queries/{name}/query` is `503` (or `400 RESULT_TOO_LARGE`), not `400 INVALID_REQUEST`. **LoadSpeed S13 (breaking):** `Decimal(p,s)` is the only decimal type — `"type": "Decimal"` without `precision` / `scale` is `400`, as is a precision above 18; a computed output's `type` and `cast`'s target spell it `"Decimal(p,s)"`; the column-batch frame's 128-bit `Decimal` kind (6) is deleted and refused `400`, and query results send a decimal column as `ScaledDecimal` at its declared scale; a decimal `sum` past 18 digits is refused in a query as in a materialized query. |
| 2.12 | 0.5.0 (Horizon) | **Horizon (additive on the wire):** materialized-query create takes `window` (`{ keep, column? }`) and the status reports `window` and `horizon`; `stats.windowCompletionRows` on `/query` and the MQ query endpoint; table create and `PUT …/policy` take `policy.retention` (`{ keep }`; a retention-only `PUT` needs no `storageTemperature`; it cannot be removed — an omitted or `null` `retention` leaves it as it is), and the policy detail and table detail report `retention` and `horizon`; insert, named-mutation insert / upsert and bulk-load `:commit` responses carry `expiredRows` (omitted when 0); a `DELETE …/rows` whose whole `where` is the first cluster column `lt` / `lte` a time runs as an early expiry (with retention) or a range delete (without); `snapshot_complete` gains `horizon` / `horizon_column` / `horizon_column_type`, and two server messages are added, `horizon` and `range_delete` (each with `column_type` on a `Date` column). A windowed result's subscription snapshot is its stored part. |
| 2.13 | 0.6.0 (Lead) | **Lead S09 (breaking on the wire):** the column-batch frame is `ACB2` (`application/vnd.aouda.column-batch-v2`, `:begin`'s `"column-batch-v2"`): every frame carries a kind and a sequence number, and every body ends with one end frame. A frame query response's row count, `stats`, `totalMatches` and `warnings` move from the `X-Aouda-Row-Count` / `-Stats` / `-Total-Matches` / `-Warnings` headers into the end frame, and an error after the response started is an error end frame rather than a cut connection. `ACB1` bodies and the old media type are refused `415 FRAME_VERSION_UNSUPPORTED`; a query asking only for the old type gets JSON. |
| 2.14 | 0.6.0 (Lead) | **Lead S12 (breaking on the wire): the REST API as column arrays.** Every JSON write body sends its rows as [column arrays](#column-arrays-the-write-body) — `columns`, `data` (one array per column), optional `absent` (per column, the rows whose cell is not given, which is not null) — on `POST …/tables/{name}/rows`, a branch insert, WebSocket `stream_rows`, a named mutation's `batchParam` argument and the schema seed / `aouda.seed.json`; a body with `rows` (row objects) is refused `400 ROW_OBJECTS_UNSUPPORTED` (new code). Bulk-load `:append` takes frames or one JSON column-array body; NDJSON is refused `415 ROW_OBJECTS_UNSUPPORTED`, `:begin`'s `acceptedAppendFormats` is `["column-batch-v2", "column-arrays"]`, and an unroutable multi-table row is named "Row {n} of this :append" with `details: row={n}`. Reads: the `format` query parameter is removed from `/query` and the named-query execute and batch routes (any `format=` is `400 INVALID_FORMAT`; results are always `{columns, types, data, rowCount, …}`); the materialized-query `POST …/{name}/query` answers `{columns, data, rowCount, stats, token}`; `generatedValues` is `{columns, data}` with one cell per request row; a WebSocket `snapshot` page is `{type, id, columns, data, version, token?}` (`snapshot_complete` and `change` unchanged); vector `:nearest` answers `{rowKeys, distances, executionMs, token}` and graph `:khop` `{nodeIds, hops, executionMs}`; the policy inspector's table and materialized-query `sample` is `{columns, data}`. **Pass-10 (documentation only):** the [graph and vector endpoints](#graph-and-vector-endpoints) are documented. |
| 2.15 | 0.9.0 (ArrayColumns, BL-035) | **ArrayColumns (BL-035, 0.9.0; additive on the wire):** six [array column](../guides/array-columns.md) types in schema and on every surface — `Double[]`, `Float32[]`, `Int32[]`, `Int64[]`, `Byte[]`, `String[]` (JSON: an array, a base64 string for `Byte[]`; `types` and `X-Aouda-Column-Types` name them); one new error code, `ARRAY_COLUMN_UNSUPPORTED` (400), for an array column used where it cannot be; a new frame column kind, **9 `Array`** (an older client reading it fails with its *"unknown kind 9"* error; a query response with an array column is a frame when the client accepts frames; an older TypeScript client reading arrays from JSON — subscriptions, the materialized query endpoint, `returning` — does not fail, and gives plain arrays, a `Byte[]` as base64 text and `Int64[]` elements past 2^53 rounded); `column_types` on subscription `snapshot` and `change` messages and `columnTypes` on the materialized query endpoint's body; the generator route is `GET /api/databases/{db}/schema/typescript`. A server binary from before this train that opens a data directory holding an array column refuses it by the type's number (*"has type 514, which this build does not define"*). `X-Aouda-Protocol-Version` stays `2`. |
| 2.16 | 0.9.0 (Grants) | Not produced (**BL-1464, 0.16.0**). See [the auth error envelope](#auth-error-envelope). |
| 2.17 | 0.9.0 (Hardening, BL-418) | **Embargo (additive on the wire):** role permissions take `resourceType` `embargo` (`resourceName` one table with a row time, `actions` whole seconds 1–2678400). A holder's reads see only rows whose row time is at least that old at the server's clock; its table subscriptions deliver each change when it comes of age; writes, materialized queries, graph traversal and vector search on the table are refused `403 AUTH_EMBARGO_UNSUPPORTED` (new code). A branch query of a base table applies the cutoff; a branch query of a materialized result over an embargoed source is refused the same way (**BL-1161, BL-1298, 0.9.0**). An embargoed subscription can end with the new WebSocket error `SUBSCRIPTION_EMBARGO_RESET`. `GET …/users/{id}/`whoami`` gains `embargoes`. New setting `Aouda:Streaming:EmbargoHoldMaxEvents`. `X-Aouda-Protocol-Version` stays `2`. |
| 2.18 | 0.9.0 (Hardening, BL-1018) | **Token allowance (breaking on the wire):** an application access token's `iss` is its auth database's URL on every linked database, and `aud` is an array — the [allowance](#the-token-allowance), the databases the token may open (it was the auth database's name). Sign-in and password reset give the databases on which the user holds a role (none: `403`); their new optional `databases` field, and native `authorize`'s, narrows it (`400 INVALID_REQUEST` for anything but a non-empty subset). A token, refresh or native code used outside its allowance is `401 AUTH_DATABASE_NOT_IN_ALLOWANCE` (new code). The OIDC discovery document at a linked database names the auth database's issuer. Server-auth tokens are unchanged. `X-Aouda-Protocol-Version` stays `2`. |
| 2.19 | 0.14.0 (ADR 0072) | **Formulas (additive on the wire):** the column type `Expression` with `drives` (create table, add column, the column listing, `…/schema`, schema documents); a formula is the column's value, a JSON object in JSON rows (the canonical text in column-batch frames); the `cellRef` expression node (valid only in a formula, with its shorthands) and thirteen new functions; [`POST …/tables/{table}/explain`](#explain-a-formula-cell); a token read of a table with an `Expression` column judged by the formula maintainer's progress; new codes `FORMULA_COLUMN_INVALID`, `FORMULA_INVALID`, `FORMULA_REFERENCE_INVALID`, `FORMULA_REFERENCE_NOT_PRIMARY_KEY`, `FORMULA_CYCLE`, `FORMULA_DEPTH_EXCEEDED`, `FORMULA_LIMIT_EXCEEDED` (400), `FORMULA_REFERENCE_NOT_READABLE` (403), `FORMULA_VALUE_WRITE_REFUSED`, `FORMULA_TABLE_REFERENCED` (409), `FORMULA_TOKEN_REQUIRES_PRIMARY` (421), `FORMULA_NOT_MAINTAINED` (503), `EXPR_CELLREF_NOT_ALLOWED`, `EXPR_CELLREF_INVALID`. `X-Aouda-Protocol-Version` stays `2`. A server of an earlier train refuses the `Expression` type and has no `explain` route (`404`). |
| 2.20 | 0.18.0 (Operability S19, **BL-1830**) | **The protocol version means something (breaking on the wire):** one number, `3`, for every transport — the `X-Aouda-Protocol-Version` header and the realtime `auth` message's new `protocol_version`, echoed in `auth_ok.protocol.version` (which was a separate streaming `1`). There is no window: a request naming another version, or naming one badly (empty, repeated, `+3`, `03`, `3.0`, text), is `400 PROTOCOL_VERSION_UNSUPPORTED` with a `remedy` and no `Retry-After` on every route, readable by a cross-origin caller; on the socket `auth_error` with that code and the server's `protocol_version`, before the credential is looked at. A request that names no version is served. `UNSUPPORTED_VERSION` and the range check (1–2) are gone. Both SDKs send it on every request, treat the refusal as terminal, and refuse an `auth_ok` of another version. **An old client** (`Aouda.Client` ≤ 0.17.1 sends `2`, `@aouda/client` ≤ 0.17.0 and Studio ≤ 0.16.0 send `1`) **is refused on every data call**. |
| 2.21 | after 0.18.0 (StudioControl) | **StudioControl's routes and answers (breaking on the wire; protocol `3` → `4`):** the wire gains `PATCH /api/databases/{db}`, the table `stats`, `flush`, `demote` and database `checkpoint` routes, the backup `jobs`, `runs` and `destination:test` routes, the seal-threshold and memory-intent members of the table policy, and the backup schedule answers `BackupScheduleStatusDto`. `X-Aouda-Protocol-Version`, the realtime `auth` message's `protocol_version` and `auth_ok.protocol.version` are `4`. A client that names protocol `3` (`Aouda.Client` and `@aouda/client` of 0.18.0) is refused `400 PROTOCOL_VERSION_UNSUPPORTED` naming both versions on every request, and on the socket with `auth_error` of that code. |
| 2.22 | after 0.18.0 (Scenarios, **BL-2063**) | **What-if evaluation (additive on the wire):** [`POST /api/databases/{db}/formulas/evaluate`](#evaluate-a-what-if-formula-cells) (and its branch twin, which always answers `503 FORMULA_NOT_MAINTAINED`) takes sets of overrides and answers, per set, the formula cells whose value would change and each override's stored value and `stale` flag; it writes nothing. New codes `FORMULA_OVERRIDE_INVALID` and `FORMULA_EVALUATE_TOO_LARGE` (400); `FORMULA_NOT_MAINTAINED` gains the evaluate case. An older server has no route (`404`). (**Scenarios step 2**) **Stored scenarios (additive on the wire):** the table attribute `scenarios` (create table, the table detail and schema; `SCENARIO_TABLE_INVALID`, 400), [`PUT …/scenarios/{scenarioTable}/{scenario}/overrides`](#scenarios-set-evaluate-discard-and-keep), `DELETE …/scenarios/{scenarioTable}/{scenario}` and `POST …/scenarios/{scenarioTable}/{scenario}/keep` (**not atomic**); an evaluate set may name `scenarioTable` and `scenario`, and the answer gains `invalid[]` and `overrides[].fromScenario`. (**Scenarios step 3**) **Live scenarios (additive on the wire):** `scenarios` may be the object `{ "live": true, "values": "<table>" }` ([live scenario tables](#live-scenario-tables)); the maintainer writes the named values table, every other write to it is `FORMULA_VALUE_WRITE_REFUSED`; new code `SCENARIO_LIVE_LIMIT` (409, 16 live scenarios a database); `FORMULA_REFERENCE_NOT_READABLE` also for a live table's override write. |
| 2.23 | after 0.19.0 (MqConverge, **MqConverge, next train**) | **MqConverge's materialized-query answers (protocol `4` → `5`):** a query's status gains `coveredThrough`, `repair`, `repairs`, `rebuilds`, `lastRebuild`, `applies` and `refreshes`, and `covered` with the list's `?atLeast=`; a refresh's and a bulk refresh's answer carry `token` and `refreshId`, and their request `waitMs`; a create answers `202` with its `status`; `/api/server/memory` gains the heap-fit, minimum-ceiling and batch-build-worker rows; `/api/admin/metrics`' `server.commit` may be `null`. A client of protocol 4 is refused `400 PROTOCOL_VERSION_UNSUPPORTED`. |

