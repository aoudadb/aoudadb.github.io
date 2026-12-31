---
title: "HTTP API: access"
parent: "HTTP API"
grand_parent: "Reference"
nav_order: 1
---

Part of the [HTTP API reference](../http-api.md): Principals, credentials, sessions and policy: the routes of an auth database.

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
| `PUT` | `…/signup` | the same | `{ "enabled", "roles"?, "statements"?, "oidc"? }` | The whole setting. `enabled` is required. `oidc`: [`signup.oidc` entries](../../reference/declaration.md#signupoidc): `400 AUTH_SIGNUP_OIDC_UNPINNED`, `409 AUTH_OIDC_TRUST_OVERLAP`, `409 AUTH_OIDC_JWKS_CONFLICT`. |

<a id="attribute-values"></a>

**Attribute values**. `PATCH /api/auth/{authDatabase}/principals/{name}/attributes/{attr}` adds and removes values of **one** attribute. The server applies the change to the value stored at the moment of the write, inside the principal store's write lock: two services adding values to one principal at once both land. `PATCH …/principals/{name}` with `attributes` replaces the whole object, so two writers using it lose one write; use this route when more than one writer changes a principal's attributes.

- `{attr}` is the attribute's exact name, `^[a-z][a-z0-9_]{0,62}$`. It is never folded: `Region` is `400 INVALID_REQUEST`, as it is in a `PATCH`'s `attributes`. It is not echoed.
- `add` and `remove` are arrays of strings and numbers, each at most 1 000 values (an attribute holds no more; a longer one is `400 AUTH_ATTRIBUTE_CAP`). At least one is given. An empty array changes nothing.
- The values are a set. Adding a present value or removing an absent one (or a value of an attribute the principal does not have) changes nothing. A string equals a string of the same text, with case (`"EU"` is not `"eu"`). A number is compared **as written** when it is added and **by value** when it is removed: `add: [1]` beside a stored `1.0` adds `1` (a statement binds a number as written — against a `String` column `1.0` is `"1.0"` and `1` is `"1"` — so the two open different rows), and `remove: [1]` takes `1`, `1.0` and `1e0` alike, so no equal spelling is left behind. A string never equals a number (`"1"` is not `1`).
- Kept values keep their order. Added values follow, in the order given. An attribute left with no value is removed; it is not stored as `[]`.
- The caps are checked on the result: `400 AUTH_ATTRIBUTE_CAP`, and nothing is written.
- The answer is `200 { "attributes": { … } }`: the principal's attributes after the change.
- A change that changes nothing is still checked (`manage`, coverage) and writes nothing.

Refusals, in this order: `404 NOT_FOUND` for an unknown auth database; `400 INVALID_REQUEST` for a `{name}` or `{attr}` that fails its grammar; `403 AUTH_POLICY_DENIED` without `manage` on `<auth>/principal/<name>`, the same answer whether or not the principal exists; `404 AUTH_PRINCIPAL_NOT_FOUND`; `409 DECLARED_IN_CONFIGURATION` for a declared principal (and a declared `anonymous`); `400 REQUEST_MEMBER_UNKNOWN` for a member other than `add` and `remove`; `400 INVALID_REQUEST` for a body with neither; `400 AUTH_ATTRIBUTE_CAP` for a list of more than 1 000 values; `400 INVALID_REQUEST` for a member that is not an array of strings and numbers, or a value in both lists; then the store's refusals below. `403 AUTH_POLICY_DENIED` with remedy `grant` when the writer does not cover everything the principal holds, as for every other write to a principal ([Grant only what you hold](../../auth/authorization.md#grant-only-what-you-hold)). Changing an attribute needs, unconditionally, every statement of the principal whose `where` reads an attribute. `anonymous` takes this route.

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

Refusals, in this order: an unknown auth database `404 NOT_FOUND`; `403 AUTH_POLICY_DENIED` without `manage` on `<auth>/principal/*`, whatever the parameters; then `400 INVALID_REQUEST` for `limit` outside 1 to 1 000 or not a number, more than 100 `id` values, an `id` that is not a GUID, a `cursor` this route did not answer, `disabled` other than `true` / `false`, an unknown `source`, or any parameter other than `id` given twice. The message names the parameter and never repeats its value. A page, and the `total` counted with it, are read under the memory budget: with too little memory at that moment the answer is `503 MEMORY_BUDGET_EXCEEDED` with `Retry-After`, as for any capacity refusal ([Limits and memory](databases-and-queries.md#limits-and-memory)); nothing changed, so ask again after `Retry-After`. A page with `role` is one query of the principals and the role's holders, held to `Aouda:Query:MaxResultRows` like any read: it reads `limit + 1` rows (the extra one says whether a next page exists), so where an operator set that ceiling under `limit + 1` the answer is `400 RESULT_TOO_LARGE` (no `Retry-After`; ask for a smaller `limit`). The default ceiling (1 000 000) is never reached.

There is no unpaged form. Before **BL-2102** the route answered an array of every principal; that answer is gone, and a client that reads an array (`@aouda/client` 0.18 and earlier, Studio pinned to 0.16) breaks against a server with this change.

<a id="principal-sessions"></a>

#### Sessions of a principal

An administrator lists a principal's sessions and ends one or all of them, for `_serverauth` and an application auth database alike. A session is one sign-in on one device ([Sessions are devices](#sessions-are-devices)).

| Method | Path | Result |
|---|---|---|
| `GET` | `/api/auth/{authDatabase}/principals/{name}/sessions?limit=&cursor=` | `200` `{ "sessions": [ { "id", "deviceInfo", "ipAddress", "userAgent", "createdAt", "expiresAt", "lastSeenAt", "aal" } ], "nextCursor" }`, newest first (by `createdAt`, then `id`). `limit` 1 to 500, default 50. `id` is the session's `sid`. No token or hash. |
| `DELETE` | `/api/auth/{authDatabase}/principals/{name}/sessions/{id}` | `204`. The session's refresh family is revoked and every access token it issued is refused on its next request (`401 AUTH_CREDENTIAL_REVOKED`). A session whose row was swept (an idle device) is found by its refresh family and ended too. An `id` that is no session **of this principal** is `404 AUTH_SESSION_NOT_FOUND`, and nothing ends. |
| `DELETE` | `/api/auth/{authDatabase}/principals/{name}/sessions` | `204`. Every session of the principal ends. |

Every route asks `manage` on `<auth>/principal/<name>` **before** it looks anything up, so a caller without it gets the same `403 AUTH_POLICY_DENIED` whether or not the principal exists. Ending a session also needs coverage of everything the principal holds, asked before the session is looked up ([Grant only what you hold](../../auth/authorization.md#grant-only-what-you-hold)): a caller that may not change the principal's account learns nothing about its sessions. An end waits for the auth database's write concern and writes an audit row (`session_ended` or `sessions_ended`) naming the caller. Sessions are a person's own state: a declared principal's sessions are ended here like any other's.

Refusals, in this order: `404 NOT_FOUND` for an unknown auth database; `400 INVALID_REQUEST` for a `{name}` that fails its grammar; `403 AUTH_POLICY_DENIED` without `manage`; `400 INVALID_REQUEST` for `limit` outside 1 to 500 or not a number, a `cursor` this route did not answer, a parameter given twice, or an `{id}` that is not a GUID (8-4-4-4-12); `404 AUTH_PRINCIPAL_NOT_FOUND`; `403 AUTH_POLICY_DENIED` without coverage; `404 AUTH_SESSION_NOT_FOUND`. A refused parameter is named and never echoed. The listing is read under the memory budget: with too little memory at that moment it answers `503 MEMORY_BUDGET_EXCEEDED` with `Retry-After` (nothing changed; ask again after it).

These replace `GET /api/auth/admin/sessions`, `DELETE /api/auth/admin/sessions/{id}` and `DELETE /api/auth/admin/sessions/user/{userId}`, which served `_serverauth` only and are gone (`404`); there is no alias.

<a id="principal-account"></a>

#### Administering a principal's account

An administrator sets a principal's password, sends it an invite, and enrols, lists and removes its phone MFA factors, through one route set keyed by the principal's **name**, for `_serverauth` and an application auth database alike (MFA: application auth databases only).

| Method | Path | Body | Result |
|---|---|---|---|
| `PUT` | `/api/auth/{authDatabase}/principals/{name}/password` | `{ "password", "forcePasswordChange"? }` | `204`. The password is set and every session of the principal ends (its refresh families and live access tokens). `forcePasswordChange: true` asks for a change at the next sign-in: an application auth database's sign-in answers `requiresPasswordChange: true`; a later set without it clears it. (`_serverauth`'s sign-in stores the flag but does not answer it yet.) |
| `POST` | `/api/auth/{authDatabase}/principals/{name}/invite` | none | `200 { "ok": true }`. The principal's unused reset codes are deleted and a new six-digit code, valid for 15 minutes, is emailed to it with the invite text ([Notifications](../../auth/notifications.md)). The code is never in an answer. The person redeems it at its auth database's [`reset-password`](#redeem-an-invite). |
| `POST` | `/api/auth/{authDatabase}/principals/{name}/mfa/enroll` | `{ "type": "phone", "phone": "+4712345678" }` | `200 { "factorId", "type": "phone" }`. An administrator enrols phone factors only (a TOTP secret is the person's to receive). `409 AUTH_MFA_FACTOR_ALREADY_ENROLLED` when the principal has a phone factor: its id is in `detail`, and `suggestion` names the `DELETE` below. |
| `GET` | `/api/auth/{authDatabase}/principals/{name}/mfa/factors` | none | `200 { "factors": [ { "id", "type", "maskedPhone", "status", "createdAt" } ] }`, pending factors included. A phone is masked (`+***-***-5678`); `maskedPhone` is `null` for TOTP. Never a number or a secret. |
| `DELETE` | `/api/auth/{authDatabase}/principals/{name}/mfa/factors/{factorId}` | none | `200 { "ok": true }`. Every session of the principal ends first (the ones the factor stepped up included), then the factor goes. An id that is no factor **of this principal** is `404 AUTH_MFA_FACTOR_NOT_FOUND`. |

Every route asks `manage` on `<auth>/principal/<name>` **before** it looks anything up, so a caller without it gets the same `403 AUTH_POLICY_DENIED` whether or not the principal exists. Every write (password, invite, enrol, remove) also needs coverage of everything the principal holds, asked after the lookup and before anything changes ([Grant only what you hold](../../auth/authorization.md#grant-only-what-you-hold)); listing the factors does not. Only a principal named by an email address (a person) takes a password, an invite or a phone factor. MFA on `_serverauth` is `400 AUTH_MFA_UNSUPPORTED`: server sign-in never asks a second factor, so a factor would protect nothing. The password, enrol and remove wait for the auth database's write concern. Each write leaves one audit row naming the caller as `actor` (`admin_set_password`, `admin_send_invite`, `admin_mfa_enroll`, `mfa_factor_deleted`), never a password, a code or a number. A declared principal is administered here like any other (a declared password is a seed, never re-applied). Password, invite, MFA enrol and factor removal **refuse the caller's own principal** (the same auth database, the name compared without case): `400 AUTH_SELF_SERVICE_REQUIRED`, whose `suggestion` names the self-service route. These routes ask neither the current password nor an `aal2` session, so a principal changes its own password at `PUT /api/auth/password` (`_serverauth`) or `PUT /api/databases/{db}/auth/password` (an application), with the current one, and enrols or removes its own factor at `POST /api/databases/{db}/auth/mfa/enroll` or `DELETE /api/databases/{db}/auth/mfa/factors/{id}`, with an `aal2` session (an administrator's enrol writes an active factor, so on oneself it would let a password-only session step itself up). Listing one's own factors is served.

Refusals, in this order: `404 NOT_FOUND` for an unknown auth database; `400 INVALID_REQUEST` for a `{name}` that fails its grammar; `401` / `403 AUTH_POLICY_DENIED` without `manage`; `400 AUTH_MFA_UNSUPPORTED` (MFA on `_serverauth`); `400 AUTH_SELF_SERVICE_REQUIRED` for the caller's own principal (password, invite, enrol, remove); `400 INVALID_REQUEST` for a `{name}` that is not an email address (password, invite, enrol), an MFA `type` other than `phone`, a phone that is not E.164, or a `{factorId}` that is not a GUID; `400 REQUEST_MEMBER_UNKNOWN` for a body member the route does not take; `400 AUTH_PASSWORD_TOO_WEAK` for a missing password; `404 AUTH_PRINCIPAL_NOT_FOUND`; `403 AUTH_POLICY_DENIED` without coverage; then `400 AUTH_PASSWORD_TOO_WEAK` (the policy) or `404 AUTH_MFA_FACTOR_NOT_FOUND`. A refused value is never echoed.

These replace `PUT /api/databases/{db}/auth/admin/users/{id}/password`, `POST …/users/{id}/invite`, `POST …/users/{id}/mfa/enroll`, `GET …/users/{id}/mfa/factors` and `DELETE …/users/{id}/mfa/factors/{factorId}`, which served application auth databases only, by user id, and are gone (`404`); there is no alias. (`…/auth/admin/native-clients` stays.)

<a id="redeem-an-invite"></a>

**Redeem an invite.** An application auth database's person redeems the code at `POST /api/databases/{db}/auth/reset-password` ([Password reset](../../auth/setup.md#password-reset)). A `_serverauth` operator redeems it at `POST /api/auth/reset-password` with `{ "email", "otp", "newPassword" }`: public, limited as sign-in ([Rate limits](#rate-limits)); it sets the password, ends every session of the operator and answers `204` with **no token** — the operator then signs in at `POST /api/auth/signin`. The code keeps the application's rules: one use; 15 minutes (`400 AUTH_RESET_TOKEN_EXPIRED`); five wrong tries (`400 AUTH_RESET_TOKEN_EXHAUSTED`); a wrong code and an unknown email are the same `400 AUTH_RESET_TOKEN_INVALID`; a password the policy refuses is `400 AUTH_PASSWORD_TOO_WEAK` and the code stays usable. `databases` is not taken (`400 INVALID_REQUEST`). `_serverauth` has no `request-password-reset`: its codes come only from an administrator's invite.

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

Open sockets end as [Revocation](../../auth/credentials.md#revocation) describes: on this node, when the revoke answers; elsewhere, within one heartbeat (default 20 seconds).

<a id="oidc-exchange"></a>

#### OIDC exchange

`POST /api/auth/oidc/token` on both listeners, rate-limited as a sign-in. No credential. Body `{ "token": "<the issuer's JWT>" }`. `200` `{ "accessToken", "expiresAt", "principal" }`. The session lasts until the token's `exp`, at most one hour, and has no refresh token. Every refusal is `401` with a fixed message that does not quote the token. A trust that matches two principals is refused. A token that no named trust matches and a `signup.oidc` entry does signs up, or finds, the principal of its issuer and subject.

<a id="sessions"></a>

#### Sessions

| Method | Path | Body | Result |
|---|---|---|---|
| `POST` | `/api/databases/{db}/auth/signup` | `{ "email", "password" }` | Creates a `source: signup` principal. Closed: `403 AUTH_SIGNUP_DISABLED`. |
| `POST` | `/api/databases/{db}/auth/signin` | `{ "email", "password", "databases"? }` | A token pair. Omitted `databases` means the session has no database limit. |
| `POST` | `/api/auth/signin` | `{ "email", "password", "deviceInfo"? }` | A token pair for a `_serverauth` principal; the body has no `databases` (see the allowance below). |
| `POST` | `…/auth/refresh` | the refresh token | A new pair at the same `aal`. |
| `POST` | `…/auth/signout` | | Revokes the session. Idempotent: repeating it with the same token answers `200` again. |

A session token carries `iss`, `sub` (the principal id), `email`, `sid`, `aal`, `exp`, `iat`, `jti`, and `aud` from its limit. An omitted `databases` on sign-in (no limit) is `aud: ["*"]` — not the auth database name. The library may also write `nbf`. It does not carry a role list or a permission list.

A password change (`PUT …/auth/password`) that answers `503` or `409` changed nothing: the old password still signs in. So does a redeem of a reset or invite code (`POST /api/databases/{db}/auth/reset-password`, `POST /api/auth/reset-password`) and an administrator's `PUT /api/auth/{authDatabase}/principals/{name}/password`: refused after it wrote the new password (its credential row, or ending the principal's sessions), it puts the previous one back, the code stays usable, and the retry sets the password and ends the sessions. An administrator's `DELETE /api/auth/{authDatabase}/principals/{name}/sessions/{id}` ends a session by its id whether or not it still has a row (`204`); `404` when neither a session row nor a refresh family has that id, or it is not that principal's.

Password reset and MFA stay on the routes in [Setup and flows](../../auth/setup.md). The admin path segment `users/{id}` takes the principal's id.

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

An open WebSocket or long-poll session is held to the same rule: [Realtime: a revoked or expired credential](websocket.md#realtime-revoked-credential).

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

Two limits per client IP address, each a sliding window of one minute in four segments. They count the client address the server sees (behind a proxy that is `X-Forwarded-For` only when `Aouda:ForwardedHeaders` trusts it: [reverse proxy](../../deployment/reverse-proxy.md)), and are fixed: there is no setting. Calls with no address share one count.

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

The data plane has a quota of its own per identity, `429 IDENTITY_QUOTA_EXCEEDED` ([defaults](../../guides/defaults-reference.md)).

<a id="native-sign-in-through-the-browser"></a>

#### Native sign-in through the browser (**NativeClients, 0.4.0**)

A native app (a desktop app, a phone app) signs a principal in by handing off to the browser, where the application's own web front is already signed in, MFA included, and comes back with a session of its own. Aouda serves no login page and no consent screen: the web front asks. The flow is [Native apps](../../auth/setup.md#native-apps-sign-in-through-the-browser); the routes are these. `{db}` is a database the auth database governs, or the auth database.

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
| 403 | `AUTH_TABLE_READ_ONLY` | A data route asked to write a table of an auth database (or run a named mutation of one). Every caller. See [Auth databases' tables](../../auth/authorization.md#auth-databases-tables). Also any write, named mutation or `manage` of `_settings` ([Internal databases](../../auth/authorization.md#internal-databases)). | `none` |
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
| The schema of a database whose declaration names a `schema` | `POST .../schema/apply` (unless `options.dryRun: true`), every table, column, edge-table, vector-column and materialized-query create, change or drop, `POST .../branches/{name}/merge` with `execute: true`, and a row insert into a missing table that `Aouda:Schema:InferenceMode = Extend` would create | a dry-run apply, `schema/diff`, `schema/seed`, a merge plan, row writes, truncate, `:refresh` |
| A declared principal (and `anonymous`, when the file declares it) | any member but `disabled` (statements, roles, attributes, description, a rename), its deletion, a key minted or an OIDC trust added for it, deleting one of its declared credentials | `disabled` on its own (the emergency action; clearing it is refused when the file itself declares `"disabled": true`), revoking a credential (`POST .../credentials/{id}/revoke`), a limited key it mints, a person's own password change (a declared password is a seed) |
| A declared role | its change, rename and deletion; creating its name | giving it to a runtime principal |
| The `signup` setting the file declares | `PUT /api/auth/{authDatabase}/signup` | — |

A caller that may not change the object gets `403` first and never learns that it is declared; on a declared object the `409` comes
before the body is judged. A database an embedding host declares in code (an in-process test server, the dev server) is not declared in
a file and keeps every route. The emergency actions are reported as `DECLARED_OBJECT_OVERRIDDEN` at every start and reload while the
file disagrees.

<a id="post-apiadminreload"></a>

#### Reload: `POST /api/admin/reload` and `GET /api/admin/reload` (**BL-1427, 0.14.0**)

`POST /api/admin/reload` re-reads the server's declaration and converges it without a restart. It asks `manage` on `server` (an operator), on the admin listener only; the dry run and the `GET` ask the same. `aouda reload` is the command ([CLI reference](../cli.md#reload)). What a reload applies and what takes a restart is [one table](../../guides/server-configuration.md#reload-or-restart); the declaration it reads is [the file](../declaration.md), from the path the process started with.

A reload runs in two phases. **Phase 1** reads the declaration and validates it exactly as `aouda start` does, then checks it against the running server (the plan of [`aouda plan`](../../guides/plan.md), finding codes in [Declaration finding codes](../plan-codes.md)). A finding of severity `error` stops here: nothing was changed. **Phase 2** converges, in the start's order and one step at a time: `databases` (declared databases are created, and linked to their auth database), `schema` (each declared schema file, never destructively) and `roles` (the access section: roles, `signup`, principals and `anonymous`, removals last; **BL-1464, 0.16.0**). A setting a reload cannot apply is listed under `restartRequired` and the rest proceeds.

| Method | Path | Result |
|---|---|---|
| `POST` | `/api/admin/reload` | `200` applied, or there was nothing to change. `422 RELOAD_REFUSED`: the declaration has an `error` finding and nothing was changed. `207 RELOAD_PARTIAL`: a step failed part-way. |
| `POST` | `/api/admin/reload?dryRun=true` | The same plan, and nothing is written: not a row, not an audit row. |
| `POST` | `/api/admin/reload?dryRun=true` with a body | The plan of a **posted** declaration, a candidate (below), instead of the server's files. Nothing is written. `200`, or `422 RELOAD_REFUSED` with the findings. |
| `GET` | `/api/admin/reload` | `{ "last": null }`, or the last reload that ran since the process started (below). |

**Parameters and order.** `dryRun` without a body is `true` or `false`, in any case; any other value, or the parameter twice, is `400 INVALID_REQUEST`. With a body it is exactly `true`; otherwise the answer is `400 RELOAD_CANDIDATE_NOT_APPLIED` (**BL-1463, 0.14.0**) and the body is not read. A body must be `Content-Type: application/json` (`400 INVALID_REQUEST` otherwise). The checks run in this order, each only when the ones before it passed: the credential, whether there is a body, `dryRun`, the content type, the body (read before the reconcile gate is taken, so a slow body never holds it).

**One at a time, taking turns** (**0.16.0**). A reload or dry run that finds another reload running, or a restore reconciling, waits for it, up to 120 seconds, and then runs. Only a wait that outlasts the 120 seconds is `409 RELOAD_IN_PROGRESS` with `Retry-After: 120`. There is **no rate limit**: two calls in a row are ordinary use (up to 0.15 a reload was limited to one per 5 s and a dry run to one per 1 s, `429 RELOAD_RATE_LIMITED`; that code is gone). A reload that has started applying finishes its step whoever hangs up, and is stopped at 120 seconds (`207`). Before the server is ready, every route but the probes is `503` with `Retry-After: 5` and the body `{ "error": "Server is starting up, please retry.", "code": "SERVER_STARTING" }` ([the start window](../../guides/upgrading.md)).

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
  "notChecked": [ "settings outside the Aouda section and the bound server options (Kestrel, Aouda:WebSocket, …): a change to them needs a restart" ],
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
- `completedSteps` lists the phase-2 steps done, in order. `failedStep` is `{ "step", "entry" }` on `207` (`entry` is the database, role or principal named, or `null`) and `null` otherwise.
- A non-`200` answer that carries a plan also carries `error` (the code), `message` and `requestId`. `409` carries only those three and no plan; so do the `400`s.
- On `207 RELOAD_PARTIAL` the steps in `completedSteps` are applied and `failedStep` is not. `GET /ready` says `reload_failed` ([the probes](health-and-metrics.md#get-ready)) until a reload completes; a refused reload adds none. Every step is idempotent: reload again.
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

**Planning a posted declaration** (**BL-1463, 0.14.0**). `POST /api/admin/reload?dryRun=true` with a JSON body plans that declaration against this server: what [`aouda plan --server`](../../guides/plan.md) does. The server runs phase 1 over the body instead of its own files: every offline check under **its own** process settings (named-query limits, `SkipDatabases`, the dev-admin flag, the hosting environment: a body cannot set them), then every check that needs the data directory against a planned view. It writes nothing, takes the same gate, and **opens no path the body names**: paths are labels for the findings' locations. The answer is the plan above with `dryRun: true`. A body is only ever planned, never applied: what a reload applies is the server's own files.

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

- `format`, `declaration` and `schemaFiles` are required; `declaration.databases` is required and `declaration.access` is optional. A database entry takes the members of a declared database in camelCase: `kind`, `authDatabase`, `schemaFile`, `schemaAllowDestructive`, `durability`, `maxMemoryShareBytes`, `memoryWeight`, `defaultTemperature`, `replicationMode`, `writeConcern`, `writeConcernTimeoutMs` and `onWriteConcernTimeout`. A declared `schemaFile` has its merged document under `schemaFiles.<database>.document`, and a document needs a database that names it. `access` is the declaration's access section as written (`server`, and per auth database `signup`, `roles` and `principals`), read with the file's own grammar: a stored key as its public id and SHA-256, a password seed as the marker `{ "seeded": true }` and nothing else.
- Every member is **case-sensitive** and given once. A member nobody has is `400 INVALID_REQUEST` naming the JSON pointer, never the value; the 0.14 and 0.15 members for the identities file, its keys, the bootstrap key and the first admin are among them: those have no counterpart in the posted access section (**BL-1464, 0.16.0**). Database names are compared without regard to case.
- Limits, fixed: 16 MiB (counted as the body is read: `413 INVALID_REQUEST`), JSON nested at most 64 deep, at most 4096 databases, labels of at most 4096 characters with no control character.
- A schema document the schema reader refuses is a **finding** at its label (`SCHEMA_UNKNOWN_MEMBER`, `SCHEMA_INVALID`; `422`), not a malformed body.
- The body carries no key, no password and no secret file's content. Send it over `https` beyond a private network all the same: the bearer is an operator's key.


#### Route actions

The route table is the action and resource each route asks. A principal is allowed when one of its statements covers that pair. Reads of rows then apply the `where`. The [policy page](../../auth/authorization.md#actions) is the meaning of each action.

| Route family | Action | Resource |
|---|---|---|
| A row read: `POST …/query` (rows, count, aggregate), a subscription, a graph read, a vector read, `GET …/vectors/{column}:export` | `read` | `<db>/table/<table>` |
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
