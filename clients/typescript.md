---
title: "TypeScript Client"
nav_order: 1
parent: "Clients"
---

# Aouda TypeScript Client SDK (`@aouda/client`)

_Domain: TypeScript client library, CLI_
_Status: MVP Complete (2026-04-08)_
_Primary Phases: P5, P10, P12, P14, P15, P16_
_Repo: `aouda-client-ts`_

---

## 1) What This Covers

`@aouda/client` is the official TypeScript client library for Aouda. It provides:

- **Type-safe query builder** — one composable query spec: `client.query(...)` with `fx` expressions, `agg` aggregates, joins, paging and `subscribe()`
- **CRUD operations** — insert, update, delete with full type safety
- **Schema management** — create/alter tables, type generation CLI
- **Branch operations** — create, delete, diff, merge via `client.branches.*`
- **Real-time streaming** — WebSocket subscriptions for live data
- **Admin API coverage** — health, metrics, replication, cluster, backup, config, node
- **Authentication and access** — one credential (a key or a session), `client.auth` for sign-in and sessions, `client.whoami()`, `client.access` for principals, roles and credentials
- **CLI** — type generation, schema seed, and more

---

## 2) Start Here

| I want to... | Go to |
|---|---|
| Install and connect | §3 Getting Started |
| Query data with filters | §4 Query Builder (`client.query(...).where(...)`) |
| Run joins across tables | §5 Joins |
| Run aggregate queries | §6 Aggregates |
| Insert/update/delete data | §7 CRUD |
| Manage schemas | §8 Schema |
| Work with branches | §9 Branches |
| Stream real-time changes | §10 Streaming |
| Execute named queries / batch | §4 [Named queries](#named-queries-execute-page-and-batch) and the [guide](../guides/named-queries.md) — `client.namedQueries.execute(name, args, { after })`, `.batch([{ name, args, after }])`, `subscribe(name)` |
| Execute named mutations | [Named queries](../guides/named-queries.md#named-mutations) — `client.namedMutations.execute(name, args)` |
| Manage cluster via API | §11 Admin APIs |
| Know what 1.x keeps: the API report, how an unknown error code is read | §12 The surface 1.x keeps |

---

## 3) Getting Started

### Installation

```bash
npm install @aouda/client
```

Runs in browsers, on React Native (below) and on Node 22+ (**NativeClients, 0.4.0**: Node 22 is the floor, because the client
uses the platform's `WebSocket` and no longer ships the `ws` package; on an older Node, pass `streaming.wsFactory`).

### React Native (**NativeClients, 0.4.0**)

`@aouda/client` runs on React Native with Hermes — no Node built-in is reachable from it, and it assumes nothing Hermes lacks
(`TextDecoder`, `crypto.subtle`, `AbortSignal.timeout`). Install it as on the web; Metro bundles it as it is. One thing the app
supplies:

- **`crypto.getRandomValues`, for `createPkcePair()`** (native sign-in): install
  [`react-native-get-random-values`](https://github.com/LinusU/react-native-get-random-values) (or use `expo-crypto`) and import it
  once, before `@aouda/client`. Without it the pair is refused with an error that says so — the verifier is never made from
  `Math.random`. The S256 hash needs nothing: where `crypto.subtle` is missing, the client hashes in JavaScript.

```typescript
import "react-native-get-random-values";
import { AoudaClient } from "@aouda/client";

const client = new AoudaClient({
  serverUrl: "https://db.example.com",
  database: "myapp",
  // Optional on React Native, which has both globally — pass your own to pin certificates or to test:
  fetch: pinnedFetch,
  streaming: { wsFactory: (url) => new WebSocket(url) },
});
client.auth.onTokensChanged((t) => SecureStore.setItemAsync("aouda", JSON.stringify(t)));   // keep the rotated refresh token
```

`fetch` (every HTTP call: data, auth, the long-poll fallback) and `streaming.wsFactory` (the streaming socket) work on every
platform; both default to the platform's own.

`streaming.wireMode: "msgpack"` needs a global `TextDecoder` (the MessagePack codec builds one when it loads): install a polyfill such
as `fast-text-encoding`, or keep the default `"json"` — without one, connecting fails with an `AoudaConnectionError` that says so.
Nothing else needs a polyfill: the client brings its own UTF-8, base64 and SHA-256.

What does not work on React Native, because its `fetch` has no streaming response body: `client.admin.node` log tailing. Iterating a
subscription with `for await` needs `Symbol.asyncIterator`, which Hermes may not define — use the `onSnapshot` / `onChange`
callbacks there. CI runs a smoke on Hermes (sign in, a named query, a subscription, a refresh, PKCE) against every change.

### Basic Connection

```typescript
import { AoudaClient } from '@aouda/client';

const client = new AoudaClient({
  serverUrl: 'http://localhost:5000',
  database: 'mydb',
});
await client.connect();
```

### Consistency token (read-your-writes)

The client captures `X-Aouda-Token` after every data-plane response and presents it on the next request. The default store is **in-memory per instance**. Recreating the client without sharing `consistencyTokenStore` **loses** read-your-writes. Pin a token with `.atLeast(token)`; fetch this node's current token with `getConsistencyToken()`. `client.forgetConsistencyTokens()` discards the client's tokens for every database (a custom `ConsistencyTokenStore` implements `forget(database)` and `forgetAll()`; a successful `admin.backup.restore` calls it for you). Full caveats: [Freshness](../guides/freshness.md).

```typescript
import { AoudaClient, MemoryConsistencyTokenStore } from '@aouda/client';

const store = new MemoryConsistencyTokenStore(); // share across instances / tabs
const client = new AoudaClient({
  serverUrl: 'http://localhost:5000',
  database: 'mydb',
  consistencyTokenStore: store,
});
await client.connect();

await client.table('orders').insert({ id: 1, status: 'open' });
const rows = await client.query('orders').atLeast(store.get('mydb')!).execute();
const current = await client.getConsistencyToken();

// What the client holds for its own database, and a way to drop it
client.observeConsistencyToken(current);             // record a token you got elsewhere
const held: string | undefined = client.getObservedConsistencyToken();
client.forgetConsistencyTokens();                    // every database
```

`getConsistencyToken()` is `GET /api/databases/{db}/token`; `observeConsistencyToken(token)` and `getObservedConsistencyToken()` touch only the
local store and make no request.

### A failing server: the circuit breaker

After enough consecutive failures the client stops sending (`AoudaCircuitBreakerOpenError`) until its reset window passes. Call
`client.resetCircuitBreaker()` once you know the server is healthy again; it makes no request.

### The server's clock (**NativeClients, 0.4.0**)

Every response's `Date` header tells the client how far the server's clock is from the device's. `client.serverClockOffsetMs`
holds the last difference (undefined before the first response; about one second of resolution) and `client.serverNow()`
applies it. Use it to judge a lease the server stamped — a `derived: { serverTime: "write" }` column such as `lastSeen` —
against the server's clock, not the device's:

```typescript
const online = rows.filter((r) => client.serverNow().getTime() - Date.parse(r.lastSeen) < 75_000);
```

`namedMutations.execute()` returns `op: "upsert"` (and `rowsAffected` = inserted + replaced) for an upsert, and `returning`
rows for `insert` and `upsert` definitions that declare them (**NativeClients, 0.4.0**).

### With Authentication

```typescript
// A browser app: URL and database only, no key. Until a user signs in, its calls act as `anonymous`.
const client = new AoudaClient({
  serverUrl: 'http://localhost:5000',
  database: 'mydb',
});
await client.connect();
await client.auth.signIn('user@example.com', 'secret', { deviceInfo: 'Ann’s laptop — MyApp' });

// Sessions are devices (NativeClients, 0.4.0): signOut() ends this one; listSessions / revokeSession manage the others
await client.auth.signOut({ scope: 'others' });
const devices = await client.auth.listSessions();

// A backend: a principal's key. `apiKey` takes a key of any kind: stored, derived or limited
const backend = new AoudaClient({
  serverUrl: 'http://localhost:5000',
  database: 'mydb',
  apiKey: process.env.AOUDA_KEY, // 'aouda_...'
});
await backend.connect();

// An operator, for server/admin calls: a key of a `_serverauth` principal, in the same option
const admin = new AoudaClient({
  serverUrl: 'http://localhost:5000',
  database: 'mydb',
  apiKey: process.env.AOUDA_OPERATOR_KEY,
});
await admin.connect();
```

`client.auth.changePassword(currentPassword, newPassword)` changes the signed-in user's own password (`PUT …/auth/password`); it resolves
with nothing.

**MFA and password reset**. A password sign-in of an account that holds an active factor answers an `aal1`
session with `mfaRequired: true` and `mfaFactors` (each `{ id, type, maskedPhone?, status, createdAt }`). Step it up with a challenge
and a code; `verifyFactor` adopts the new `aal2` session and reports it to `onTokensChanged` as `"signedIn"`, as `signIn` does:

```typescript
const result = await client.auth.signIn('user@example.com', 'secret');
if (result.mfaRequired) {
  const { challengeId } = await client.auth.challengeFactor(result.mfaFactors![0].id);
  await client.auth.verifyFactor(challengeId, codeFromTheAuthenticatorApp, { deviceInfo: 'Ann’s laptop — MyApp' });
}

// Enrol a TOTP factor (needs an aal2 session): show totpUri as a QR code, and the recovery codes once
const { factorId, totpUri, recoveryCodes } = await client.auth.enrollTotpFactor();
const { challengeId } = await client.auth.challengeFactor(factorId);
await client.auth.verifyFactor(challengeId, firstCode); // activates the factor
const factors = await client.auth.listFactors();
await client.auth.removeFactor(factorId);              // needs an aal2 session too
```

An `aal1` session's `enrollTotpFactor` or `removeFactor` rejects with `AoudaApiError` code `AUTH_MFA_STEP_UP_REQUIRED`.
`client.auth.requestPasswordReset(email)` asks for a code by e-mail and resolves the same way whether or not the address is known;
`client.auth.resetPassword(email, code, newPassword)` sets the password, ends every session of the user and adopts the new one (an
`aal1` session when the user holds an active factor: check `listFactors()` and step up). A wrong or spent code rejects with
`AUTH_RESET_TOKEN_INVALID`, `AUTH_RESET_TOKEN_EXPIRED` or `AUTH_RESET_TOKEN_EXHAUSTED`. These seven calls are for an app's users: a
client built with `apiKey`, and a client of the server's own auth (`scope: 'server'`), refuse them before any request. No error they
raise carries the code, the password or the session's token.

**Keeping tokens across restarts** (**NativeClients, 0.4.0**): `client.auth.onTokensChanged(({ accessToken, refreshToken,
reason }) => …)` is called on sign-in, on every refresh (automatic ones too) and on sign-out (`reason`: `"signedIn"` /
`"refreshed"` / `"signedOut"`); it returns the unsubscribe, and any number of listeners may subscribe. Persist the pair each time
and seed a restarted client with `session: { token, refreshToken }` — the server rotates the refresh token on every refresh, and a
spent one ends the session.

**One session at a time** (BL-1014). `signIn`, `signUp`, `exchangeCode` and `exchangeOidcToken` replace the session
the client holds, and a call in flight belongs to the session it was made in:

- A refresh of the earlier session that ends after a sign-in, an exchange or a sign-out changes nothing and reports nothing to
  `onTokensChanged`; `client.auth.refresh()` rejects with `AoudaSessionReplacedError` (`code` `AUTH_REFRESH_SUPERSEDED`; it is not an
  `AoudaAuthenticationError`: nothing was refused, so do not answer it by signing the user out). Before, it put the earlier user's tokens back,
  or cleared the new ones.
- `signOut()` ends, on the server and here, the session it was called in; one a sign-in stored meanwhile stays.
- A request answered 401 after its session was replaced or ended is thrown, not sent again, and a `retryPolicy` sends nothing again once the
  session changed (the last failure is thrown). A call that was waiting for a refresh when another session was stored is rejected with
  `AUTH_REFRESH_SUPERSEDED`, unsent. Make it again if it is meant for the new session.
- An insert whose frame the server refused (`415`) is thrown as that refusal, and nothing is sent again: there is no second request to
  send as another user (**Freeze-1 FZ6, next train**; before it, the rows were sent again as JSON, and in another session were rejected
  with `AUTH_REFRESH_SUPERSEDED`).
- A `bulkLoadJobs` sequence is the user's who made the call (or, when nobody was signed in, the user's who is when its
  first job begins). Once another user is signed in, or nobody, nothing more is sent for it — no further job, and no rows, commit or abort of
  the one under way: it ends, after every earlier job's handle, with an `AoudaSessionReplacedError` whose `code` is `AUTH_SESSION_REPLACED`.
  The rest of one `bulkLoad` whose job has begun is the same. The server ends such a job, uncommitted, at its idle timeout; until then it
  holds its tables' load locks. A request already on its way goes on as the user it was sent as: if it commits the job, the rows are loaded.

**When the user changes** everything realtime of the earlier user ends, at once and by name, on the WebSocket and on
long-poll, open or not (connecting, falling back, waiting to reconnect). It ends when another principal's session replaces the one held
(`signIn`, `signUp`, `exchangeCode`, `exchangeOidcToken`), and when the session ends (`signOut()`, `signOut({ scope: 'global' })`, a refresh the
server refuses for good):

- A subscription's `onError` gets an `AoudaSessionReplacedError` (`code` `AUTH_SESSION_REPLACED`; its message says whether the session was
  replaced or ended), and its iterator throws it. Events it had queued and you had not read are **not** handed out. It is not resumed.
- A write stream's `write()` and `close()` reject with an `AoudaWriteStreamError` whose `code` is `AUTH_SESSION_REPLACED` (`cause`: the error
  above); `lastAcknowledgedSeq` and `unacknowledgedFrames` say what is known of its frames, as for a lost connection.
- A subscription that was still connecting ends the same way, and an `openWriteStream` that was rejects with the same code.
- A node's log stream (`admin.node.streamLogs`) throws the same `AoudaSessionReplacedError`; entries not handed out are dropped.
- What you make from then on — in that `onError`, in an `onTokensChanged` listener, after the `signIn` — is on a new connection, as the user
  signed in then, and shares nothing with what there was. After a sign-out, with nobody signed in, it is refused as any realtime call without
  a credential is (`AUTH_CREDENTIAL_MISSING`).

Rows your callbacks and queries already gave you are yours to clear. The code is not an authentication failure — nothing was refused — so do not
answer it by signing the user out: subscribe again if somebody is signed in. When the server ends the session first (it checks an open
connection every heartbeat, 20 s by default, so it can during a `signOut()`), the code is its own, `AUTH_CREDENTIAL_REVOKED`: handle both.

```typescript
import { AUTH_SESSION_REPLACED, type Subscription } from '@aouda/client';

let orders: Subscription | null = null;

function bind(): void {
  orders = client.query('orders').subscribe({
    onSnapshot: show,
    onChange: apply,
    onError: (err) => {
      const code = (err as { code?: string }).code;
      if (code !== AUTH_SESSION_REPLACED && code !== 'AUTH_CREDENTIAL_REVOKED') return report(err);
      orders = null;
      clear(); // the earlier user's rows
    },
  });
}

// The subscription has ended before any listener hears of the change. A repeat sign-in of the same user leaves it running.
client.auth.onTokensChanged(({ reason }) => {
  if (reason === 'signedIn' && orders === null) bind();
});
```

**The same user's new token keeps the connection**: after a refresh, a repeat sign-in or an OIDC exchange of the same
principal (the same issuer and subject), and after `signOut({ scope: 'others' })`, subscriptions and streams go on, and the connection — the
WebSocket and long-poll alike — is re-authenticated with the new token. Before, only a refresh over the WebSocket did that: after a repeat
sign-in or an exchange, and always over long-poll, everything ended when the token the connection was opened with expired.

**An access token that expires on an open connection is renewed**. The server ends a realtime session when its
token expires and nothing re-authenticated it (`auth_error` or a poll's `401` `AUTH_CREDENTIAL_EXPIRED`, remedy `renew`); an application that
only subscribes makes no call that would refresh the token first. The client now reconnects, refreshing the token before it does (even when the
token's own expiry says it is still valid: the server's clock decides), and what was open resumes. A credential that cannot renew — a key past its
expiry, a refresh the server refuses, an OIDC session (no refresh token) — is refused at that reconnect and ends every subscription and stream by
name, once. A revoke, a sign-out elsewhere or a disabled user still ends everything at once. Before, every subscription and write stream ended
with `AUTH_CREDENTIAL_EXPIRED` at the access token's lifetime (15 minutes by default). The C# client renews it too.

Before this, an open connection was neither replaced by a sign-in nor closed by `signOut()`: the earlier user's subscriptions, and new ones
made after the next sign-in, delivered the earlier user's rows and their streams wrote as that user, until the connection was lost; then the
earlier user's subscriptions resumed as the next one. On those versions, `await client.disconnect()` and make a new client when the user changes
— once the first connect has ended: with the long-poll fallback on (the default), a `disconnect()` during it fell back to long-poll and went on.

**Native sign-in through the browser** (**NativeClients, 0.4.0**): `createPkcePair()` (needs `crypto.getRandomValues` — on
React Native, `react-native-get-random-values`; see [React Native](#react-native-nativeclients-040)), then
`web.auth.createAuthorizationCode({ clientId, redirectUri, codeChallenge, state })` in the signed-in web front and
`app.auth.exchangeCode({ code, codeVerifier, clientId, redirectUri, deviceInfo })` in the native app — a new session at the web
session's `aal`. Recipes: [Native apps](../auth/setup.md#native-apps-sign-in-through-the-browser).

**Which databases a sign-in opens** (**BL-1464, 0.16.0**): omit `databases` and the session has no database limit. `client.auth.signIn(email, password, { databases: ['orders', 'reports'] })` limits the session to those databases, and so does `createAuthorizationCode({ …, databases })` for native sign-in.
An empty list, a blank name, or a name the auth database does not govern is `400 INVALID_REQUEST`.
A token used elsewhere is `403 AUTH_POLICY_DENIED` with remedy `none` and `reason: credential-limit` (**BL-1464, 0.16.0**). `AUTH_DATABASE_NOT_IN_ALLOWANCE` is not produced. A refresh refused for that limit ends the session
like `AUTH_REFRESH_TOKEN_INVALID` — the client clears its tokens, reports `"signedOut"` and does not retry, and the realtime transports
stop reconnecting. See [Sessions](../reference/http-api.md#sessions).

**One credential (BL-1464, 0.16.0, breaking).** `apiKey` takes a key of any kind (stored, derived or limited; all have the one format
`aouda_<id>_<secret>`), `session` a signed-in session. The 0.15 options for a user's session, a server user's session and a second user token
are gone, with no alias: the constructor throws, naming what replaces each ([Moving from 0.14](../auth/migrating-from-0-14.md)). A key goes out as `Authorization: Bearer <key>` to the same URLs and the server resolves it to
its principal; nothing about the key's text says what it may do. The client checks the key at construction (shape, checksum, the retired
format) and the error never contains the value. `client.whoami()` says which principal the credential is and what it may do.
`client.databases.list()` and `create()` need `manage` on `server`, which only a principal of `_serverauth` can hold: one without it
is refused `403 AUTH_POLICY_DENIED`, a principal of an application auth database `403 AUTH_WRONG_AUTH_DATABASE`.

**Auth option rules:**
- `apiKey` cannot be combined with a `session` that holds a token: a key and a signed-in session are two credentials, refused at
  construction. With neither, the client is keyless: `client.auth` signs a user in, and until then its calls act as `anonymous` on the
  [data-plane listener](../guides/direct-client-access.md) (the admin listener answers `401 AUTH_CREDENTIAL_MISSING`).
- `session.scope` says where sign-in, refresh and sign-out go: `"database"` (the default) is the auth database that governs the client's
  database, `"server"` is `_serverauth`, for an operator with a password. A key has no such option.
- `refreshToken` requires `token` to also be set.
- A client with `apiKey` does not sign in: `client.auth.signIn` and the other calls that make a session throw. Use one client per user.

**Common mistake:** sending a backend's key and a user's token together. A request carries one credential. To act as a user, use a client
that holds that user's session, or a [limited key](../auth/credentials.md#limited-keys) minted from it (`client.auth.createLimitedKey`).

**A refused credential (BL-1386, 0.11.0).** The client never retries a 401 or a credential-refusing 403, but a writer that treats
the error as "try again later" drops or re-buffers every row while the key is bad. Opt in with `authFailurePolicy`:

```typescript
const client = new AoudaClient({
  serverUrl, database, apiKey,
  authFailurePolicy: {
    failFast: true,                       // throw AoudaAuthenticationFatalError (an AoudaAuthenticationError; `cause` is the original)
    sustainedAfter: 3,                    // default 3
    onSustained: (info) => alert(info),   // once per streak: { errorCode, statusCode, consecutiveFailures, firstSeenAt, lastSeenAt, requestId }
  },
});
```

Fatal is HTTP 401 (`AUTH_CREDENTIAL_MISSING`, `AUTH_KEY_MALFORMED`, `AUTH_CREDENTIAL_INVALID`, `AUTH_CREDENTIAL_EXPIRED`,
`AUTH_CREDENTIAL_REVOKED`, ...), and HTTP 403 with `AUTH_WRONG_AUTH_DATABASE` or `AUTH_ACCOUNT_DISABLED`; not `AUTH_POLICY_DENIED` or
`AUTH_ROW_DENIED` (the credential is valid, and another table or operation may be allowed). A streak is consecutive such failures with no successful request between them, counted over HTTP requests (queries, inserts,
bulk load, schema calls); a realtime socket's own handshake is not counted, an authentication failure stays out of the circuit
breaker, and neither the error nor `info` carries the key. The SDK has no batch writer: a loop of `insert` / `bulkLoad` calls should
stop on `AoudaAuthenticationFatalError`.

**Refusals that say what to do (BL-1464, 0.16.0).** A refusal of the credential or the policy (`AUTH_CREDENTIAL_*`, `AUTH_KEY_MALFORMED`,
`AUTH_WRONG_AUTH_DATABASE`, `AUTH_POLICY_DENIED`, `AUTH_ROW_DENIED`, `AUTH_PUBLIC_UNRESTRICTED`) carries the server's
[`remedy`](../auth/whoami.md#remedy) as a typed value on the error. The error's `message` is the server's, then the remedy as a sentence, and for
`sign-in` and `fix-key` the option to set (`apiKey` or `session`) with the
kind of credential the client was sending, a key by its public id. `code`, `statusCode` and `requestId` are unchanged; a data error (404, 400, ...) keeps the
server's message exactly. The `/ready` reason codes `schema_pending` and `schema_drift` are documented in the [HTTP API](../reference/http-api.md#get-ready).

**Named queries and mutations need an `execute` statement (BL-1464, 0.16.0).** The client sends named-artifact calls as before. A `403
AUTH_POLICY_DENIED` (admin listener) or a data-plane `404 NAMED_QUERY_NOT_FOUND` / `NAMED_MUTATION_NOT_FOUND` on a call that worked before
means the caller's statements do not `execute` that artifact; a batch answers `NAMED_QUERY_NOT_FOUND` in the slot. `INSUFFICIENT_PERMISSIONS` is not produced. See
[Execute](../auth/authorization.md#execute).

### Managing access — `client.access` (**BL-1464, 0.16.0**)

`client.access` calls the [access routes](../reference/http-api.md#access-routes): principals, roles, the `signup` setting and credentials
of one auth database. The caller needs `manage` on what it changes and must itself hold every statement it grants
([Grant only what you hold](../auth/authorization.md#grant-only-what-you-hold)). What a user may reach is an attribute of the principal that a
statement's `where` reads, where 0.13 to 0.15 had calls for per-user rows of their own on `client.auth` (gone).

```ts
const access = client.access.authDatabase('auth');

await access.roles.create({
  name: 'member',
  statements: [{
    actions: ['read', 'write'],
    resources: ['chat/table/messages'],
    where: { and: [ { column: 'room', op: 'in', principal: 'attributes.rooms' } ] },
  }],
});
await access.principals.create({ name: 'ann@example.com', roles: ['member'], attributes: { rooms: ['room_42'] } });
await access.principals.update('ann@example.com', { attributes: { rooms: ['room_42', 'room_43'] } });   // replaces the member

// One page at a time: at most `limit` (default 100), walked by `nextCursor`.
const page = await access.principals.list({ q: 'ann', role: 'member', limit: 50 });
const next = page.nextCursor ? await access.principals.list({ q: 'ann', role: 'member', limit: 50, cursor: page.nextCursor }) : null;
const { principals: [byId] } = await access.principals.list({ ids: ['6f1c2b9e-4d1a-4c3e-9b7a-2f0e8d5c1a3b'] });

await access.principals.create({ name: 'feeder', roles: ['writer'] });
const { key, id } = await access.credentials('feeder').mintKey({ name: 'first' });   // `key` is in this answer once
await access.credentials.revoke(id);
```

| Call | Route |
|---|---|
| `principals.list(options?)` / `get` / `create` / `update` / `delete` | `/api/auth/{authDatabase}/principals[/{name}]`. `list` answers one page, `{ principals, total, nextCursor }`, and takes `q`, `ids`, `role`, `source`, `disabled`, `limit` and `cursor` ([Principal list](../reference/http-api.md#principal-list)) |
| `roles.list` / `get` / `create` / `update` / `delete` | `/api/auth/{authDatabase}/roles[/{name}]` |
| `signup.get` / `set` | `/api/auth/{authDatabase}/signup` |
| `credentials(name).list` / `mintKey` / `addOidcTrust` | `…/principals/{name}/credentials`, `/keys`, `/oidc` |
| `credentials.delete(id)` / `revoke(id)` | `…/credentials/{id}`, `…/credentials/{id}/revoke` |
| `principals.changeAttributeValues(name, attribute, { add?, remove? })` | `PATCH …/principals/{name}/attributes/{attribute}`: one attribute's values, applied to the stored value, so concurrent writers both land; answers `{ attributes }` ([Attribute values](../reference/http-api.md#attribute-values)). .NET: `client.Access.ChangeAttributeValuesAsync` |
| `principals.sessions(name).list(options?)` / `end(id)` / `endAll()` | `GET` / `DELETE …/principals/{name}/sessions[/{id}]`, for `_serverauth` and an application auth database: one page of the principal's sessions (`{ sessions, nextCursor }`, `limit` and `cursor`), one session ended (its refresh family and its live access tokens) or all ([Sessions of a principal](../reference/http-api.md#principal-sessions)) |
| `auditLog.list(options?)` | `GET …/audit-log`: one page, newest first, `{ entries, nextCursor }`, filtered by `principal`, `actor`, `action`, `from`, `to` ([Audit log](../reference/http-api.md#audit-log)) |
| `principals.setPassword(name, { password, forcePasswordChange? })` / `invite(name)` | `PUT …/principals/{name}/password` (every session of the principal ends) and `POST …/principals/{name}/invite` (a reset code by email), for `_serverauth` and an application auth database; the caller's own principal is `400 AUTH_SELF_SERVICE_REQUIRED` ([Administering a principal's account](../reference/http-api.md#principal-account)) |
| `principals.mfa(name).enrollPhone(phone)` / `list()` / `delete(factorId)` | `POST …/principals/{name}/mfa/enroll`, `GET` / `DELETE …/principals/{name}/mfa/factors[/{factorId}]`, on an application auth database (`_serverauth`: `400 AUTH_MFA_UNSUPPORTED`; `enrollPhone` and `delete` on the caller's own principal: `400 AUTH_SELF_SERVICE_REQUIRED`) |

A write to an object the declaration file owns is refused `409 DECLARED_IN_CONFIGURATION`. In .NET the same calls are on `client.Access` (the sessions and the audit log: `ListSessionsAsync`, `EndSessionAsync`, `EndSessionsAsync`, `ListAuditLogAsync`; a principal's account: `SetPasswordAsync`, `InviteAsync`, `EnrollMfaPhoneAsync`, `ListMfaFactorsAsync`, `DeleteMfaFactorAsync`).

---

## 4) Query Builder

(**breaking**) One composable query (ADR 0076):
`client.query(...)` writes the one request every read takes, a **query spec**, and runs it. `execute()` reads one page, `pages()` reads
every page, `subscribe()` opens a live view ([Real-Time Streaming](#10-real-time-streaming)). A builder is **immutable**: every method
returns a new builder, so a base query can be branched, and `build()` gives the spec it would send. Nothing is evaluated in the client.
The server validates the spec and refuses what it will not run with a code and the `path` of the member at fault (`error.path`; `error.errors`
when it found more than one). Every member, rule and code of the spec: [HTTP API: `POST …/query`](../reference/http-api.md#post-apidatabasesdbquery)
and the [query guide](../guides/query.md).

```typescript
import { createAoudaClient, agg, asc, desc, fx, on, source } from '@aouda/client';
```

| Builder | Spec member |
|---|---|
| `client.query('orders')`, `client.query('orders', 'o')`, `client.query(source('orders', 'o'))` | `from` (`table`, `as`, `filter`, `crossPartitionAccess`) |
| `.innerJoin(source, on(left, right), …)`, `.leftJoin`, `.rightJoin`, `.fullJoin`, `.semiJoin`, `.antiJoin`, `.crossJoin(source)` | `joins[]` |
| `.where(expression)` (repeated calls are ANDed) | `where` |
| `.groupBy(...keys)`, `.aggregate(...aggregates)`, `.pick(n, ...order)`, `.having(expression)` | `group.by`, `group.aggregates`, `group.pick`, `having` |
| `.select(...items)`, `.distinct()` | `select`, `distinct` |
| `.orderBy(...keys)` with `asc(e)` / `desc(e)` | `orderBy` |
| `.offset(n)`, `.limit(n)`, `.after(cursor)` | `offset`, `limit`, `after` |
| `.param(name, value)`, `.params({ … })` | `params` |
| `.build(database?)` | the whole spec (`database` is the client's own by default) |
| `.execute()`, `.pages()`, `.toColumnar()`, `.subscribe(options)` | the routes that take it |

### Basic Query

Expressions come from `fx`: a column is `fx.col('name')` (with an alias, `fx.col('name', 'c')`), a constant is `fx.lit(value)`, and a
comparison is `fx.eq`, `ne`, `gt`, `gte`, `lt` or `lte`.

```typescript
const result = await client.query('customers')
  .where(fx.isNull(fx.col('tier')))
  .select(fx.col('id'))
  .orderBy(fx.col('id'))
  .execute();
// result.rows: the page; result.stats; result.nextCursor when more rows follow; result.warnings; result.token
```

The request body `build()` writes, and the route sends:

<!-- golden: where-is-null -->
```json
{
  "database": "shop",
  "from": {"table": "customers"},
  "where": {"type": "call", "fn": "isNull", "args": [{"type": "colRef", "col": "tier"}]},
  "select": [{"expr": {"type": "colRef", "col": "id"}}],
  "orderBy": [{"expr": {"type": "colRef", "col": "id"}}]
}
```

The answer:

<!-- golden: where-is-null -->
```json
{"columns": ["id"], "types": ["Int64"], "data": [[2]], "rowCount": 1}
```

A query with no `select` answers the source's columns, in catalog order, under their own names. A query with no `limit` answers at most
**1 000 rows**; the largest `limit` is 10 000 (`0`, a negative and a larger value are refused `QUERY_LIMIT_OUT_OF_RANGE`, not capped).
Without an `orderBy` the order of the rows is unspecified. A read of more rows pages ([Pagination](#pagination)).

### Projection

`select()` takes expressions as rest arguments (not an array) and appends. A bare column keeps its name; **any other expression needs a
name**, given with `.as(name)`:

```typescript
const rows = (await client.query('orders')
  .where(fx.lte(fx.col('id'), fx.lit(103)))
  .select(
    fx.col('id'),
    fx.sub(fx.col('amount'), fx.coalesce(fx.col('discount'), fx.lit(0))).as('net'),
    fx.dateTrunc('week', fx.col('placedAt')).as('week'),
  )
  .orderBy(fx.col('id'))
  .execute()).rows;
```

An expression with no name is refused `QUERY_OUTPUT_NAME_REQUIRED` at its `path`, and two outputs whose names are equal ignoring case,
`QUERY_OUTPUT_NAME_DUPLICATE`:

<!-- golden: refuse-output-name-required -->
```json
{
  "error": "An expression in select needs 'as': only a bare column takes its column's name.",
  "code": "QUERY_OUTPUT_NAME_REQUIRED",
  "path": "/select/0"
}
```

`.distinct()` keeps one row per distinct `select` output row, and then `orderBy` may name only those outputs.

### Pagination

`limit` and `offset` take an integer or `fx.param(name)`. An `offset` above 0 needs an `orderBy`.

```typescript
const page2 = await client.query('orders')
  .orderBy(asc(fx.col('id')))
  .limit(20)
  .offset(20)
  .execute();
```

An ordered read whose order is unique pages by **cursor**: a page that is followed by more rows carries `nextCursor`, and `after(cursor)`
takes the page after it. `pages()` does this for you and ends at the first page with no `nextCursor`:

```typescript
for await (const page of client.query('orders').orderBy(fx.col('id')).limit(500).pages()) {
  handle(page.rows);                 // each page's nextCursor is the next request's `after`
}
```

By hand, two region names a page:

```typescript
const first = await client.query('regions').select(fx.col('name')).orderBy(fx.col('name')).limit(2).execute();
const second = await client.query('regions').select(fx.col('name')).orderBy(fx.col('name')).limit(2)
  .after(first.nextCursor!).execute();
```

The first request:

<!-- golden: page-after-1 -->
```json
{
  "database": "shop",
  "from": {"table": "regions"},
  "select": [{"expr": {"type": "colRef", "col": "name"}}],
  "orderBy": [{"expr": {"type": "colRef", "col": "name"}}],
  "limit": 2
}
```

The first page, with its cursor:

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

and the second, which sends it back as `after`:

<!-- golden: page-after-2 -->
```json
{
  "database": "shop",
  "from": {"table": "regions"},
  "select": [{"expr": {"type": "colRef", "col": "name"}}],
  "orderBy": [{"expr": {"type": "colRef", "col": "name"}}],
  "limit": 2,
  "after": "<cursor:page-after-1>"
}
```

A frame answer carries the cursor in the header `X-Aouda-Next-Cursor`; `result.nextCursor` is the same either way. `after` needs an
`orderBy` and excludes an `offset` above 0. A cursor the server did not write, one of another query or principal, or an expired one
(`Aouda:Query:CursorLifetime`) is refused `QUERY_CURSOR_INVALID`. A read that cannot page (no `orderBy`, or a source whose primary key does
not name one row) answers **no** `nextCursor` and, when `limit` cut the page, the warning `QUERY_PAGE_CUT` in `result.warnings`; page it
with `offset`. `pages()` of such a read yields its one page.

### Count

There is no `count()`. A count is an aggregate:

```typescript
const { rows: [{ count }] } = await client.query('orders')
  .where(fx.eq(fx.col('status'), fx.lit('paid')))
  .aggregate(agg.count().as('count'))
  .execute();
```

<!-- golden: group-global-count -->
```json
{
  "database": "shop",
  "from": {"table": "orders"},
  "where": {
    "type": "call",
    "fn": "eq",
    "args": [{"type": "colRef", "col": "status"}, {"type": "literal", "value": "paid"}]
  },
  "group": {"aggregates": [{"fn": "count", "as": "count"}]}
}
```

The server counts and returns only the number. `agg.count(expression)` counts the rows where the expression is not null.
(`POST …/query/count` is no route (**Freeze-1, next train**).)

### Nearest rows — `nearest(...)` (**Freeze-1, next train**)

`nearest(table, column, vector, k, alias?)` is a source: the `k` rows of `table` nearest to `vector` under the metric the
`Float32[]` column declares, with the distance as a `Double` column (`distance`, or `.distanceAs(name)`; smaller nearer). Its
`.filter(...)` — and the caller's row conditions — decide the candidates before any distance; a `.where(...)` after it filters the
`k` rows it answered. `vector` is a `number[]` or a `Float32Array` (sent as its elements' exact values). `.exact()` asks for the
exact top-`k`; without it the server promises `min(k, candidates)` candidates with their true distances, not which ones.

```typescript
import { fx, nearest } from '@aouda/client';

const similar = await client.query(nearest('docs', 'embedding', queryVector, 10).filter(fx.eq(fx.col('tenant'), fx.lit('acme'))))
  .select(fx.col('id'), fx.col('title'), fx.col('distance'))
  .orderBy(fx.col('distance'))
  .execute();
```

It joins like any source (`.innerJoin(nearest(...), on(...))`). `Source` is `TableSource | NearestSourceSpec`: code that read
`source.table` narrows it first. `.exact()` and `.distanceAs()` on a table source throw. A column with no `vector` declaration is
refused `400 VECTOR_NOT_DECLARED` ([reference](../reference/http-api.md#nearest-sources)).

### Reading across partitions — `source(...).crossPartitionAccess()`

A table with a partition key refuses a read that names no partition (`PARTITION_FILTER_REQUIRED`, with the `path` of the source),
because it would scan every partition. `crossPartitionAccess()` on the **source** asks the server to skip that guard for that source. It
works on `execute()`, `pages()` and `subscribe()` alike, and a join's source takes it on its own.

```typescript
// A trusted backend reads every partition of events
const events = await client.query(source('events').crossPartitionAccess())
  .select(fx.col('id'))
  .orderBy(fx.col('id'))
  .execute();
```

<!-- golden: cross-partition-access -->
```json
{
  "database": "shop",
  "from": {"table": "events", "crossPartitionAccess": true},
  "select": [{"expr": {"type": "colRef", "col": "id"}}],
  "orderBy": [{"expr": {"type": "colRef", "col": "id"}}]
}
```

**The flag is a cost waiver, not a grant.** It waives `PARTITION_FILTER_REQUIRED` and nothing else: what the query returns is what
the caller's `read` statements admit, with the flag or without it. A statement with no `where` admits every partition; one whose `where`
names the partition column, only the partitions it admits; and a caller with no `read` statement on the table is still refused
(`403 AUTH_POLICY_DENIED`). See [Row conditions](../auth/authorization.md#row-conditions).
The **data-plane** listener (the browser tier) ignores the flag. For subscriptions and named queries see
[A subscription that spans partitions](#a-subscription-that-spans-partitions) and
[Named queries and the flag](#named-queries-and-the-flag).

### Filters — `fx`

`where(expression)` takes an expression of type Bool and adds an AND predicate: the spec's `where` is one `and` over every call, in call
order (one call is written as itself). The comparison and logic functions:

```typescript
// Equality / comparison
.where(fx.gt(fx.col('age'), fx.lit(18)))                    // gt, gte, lt, lte, eq, ne
.where(fx.eq(fx.col('name'), fx.lit('Alice')))
.where(fx.ne(fx.col('name'), fx.lit('Bob')))

// Sets, patterns, nulls
.where(fx.in(fx.col('role'), fx.lit('admin'), fx.lit('owner')))
.where(fx.nin(fx.col('status'), fx.lit('deleted'), fx.lit('archived')))
.where(fx.like(fx.col('name'), fx.lit('A%')))
.where(fx.isNull(fx.col('email')))                          // isNotNull

// Logic: and, or, not (three-valued, as SQL's)
.where(fx.or(fx.eq(fx.col('role'), fx.lit('admin')), fx.eq(fx.col('tier'), fx.lit('enterprise'))))
.where(fx.ignoreCase(fx.eq(fx.col('name'), fx.lit('alice'))))   // ignoreCase: eq, ne, in, nin, like over strings
```

There is no `between`: write `fx.and(fx.gte(c, lo), fx.lte(c, hi))`. Arithmetic is `fx.add`, `sub`, `mul`, `div`; the other functions are
`fx.coalesce`, `cond`, `upper`, `lower`, `trim`, `concat`, `substring`, `round`, `roundTo`, `cast`, `min`, `max`, `abs` and the date
functions `dateTrunc`, `dateBin`, `datePart`, `dateAdd`, `dateDiff` and `now`. The function list, each one's argument kinds and types:
[HTTP API: `POST …/query`](../reference/http-api.md#post-apidatabasesdbquery).

**Nulls are three-valued.** A comparison with a null operand is unknown, and a `where` keeps only the rows where it is true, so
`fx.not(fx.eq(fx.col('tier'), fx.lit('gold')))` does not keep a row whose `tier` is null. **A comparison with a `null` literal is refused**
(`QUERY_NULL_COMPARISON`, at the literal's `path`): write `fx.isNull(...)` or `fx.isNotNull(...)`.

<!-- golden: refuse-null-comparison -->
```json
{
  "error": "eq with null is never true; use isNull / isNotNull.",
  "code": "QUERY_NULL_COMPARISON",
  "path": "/where/args/1"
}
```

**`like`** takes a SQL `LIKE` pattern and works on **String columns only**:

- `%` matches any sequence of characters including none; `_` matches exactly one.
- `\` escapes `%`, `_`, or `\` itself. A pattern ending in a lone `\`, or escaping anything else, is refused (`QUERY_EXPR_TYPE`) — it is
  never reinterpreted as a literal.
- Matching is **ordinal and case-sensitive**, the same as `eq` on a String column. Wrap the call in `fx.ignoreCase(...)` for a
  case-insensitive search.
- A null column value never matches, not even `'%'`.
- Strip user-supplied wildcards before wrapping, or a search box lets callers write their own patterns:

```ts
const safe = userInput.replace(/[%_\\]/g, '');
const { rows } = await client.query('instruments')
  .where(fx.like(fx.col('searchText'), fx.lit(`%${safe}%`)))
  .execute();
```

`like` does not satisfy the partition-filter rule and is not index-accelerated — it scans the column.

A filter on a **source** (`source('orders').filter(...)`) is applied to that source's rows before they join: [Joins](#5-joins).

### Parameters

`fx.param(name)` stands for a literal anywhere in the spec, and for `limit` and `offset`. `.param(name, value)` (or `.params({ … })`) binds
it. A `bigint` is sent exactly, a `Date` as its ISO text, and an array only where the parameter is an `in` / `nin` list. A parameter an
expression names and no value binds is `QUERY_PARAM_UNBOUND`; a value no expression names is `QUERY_PARAM_UNUSED`, so a misspelt name never
silently widens a query.

```typescript
const rows = (await client.query('customers')
  .where(fx.and(
    fx.eq(fx.col('tier'), fx.param('t')),
    fx.in(fx.col('regionId'), fx.param('rs')),
  ))
  .select(fx.col('id'))
  .orderBy(fx.col('id'))
  .param('t', 'silver')
  .param('rs', [1, 3])
  .execute()).rows;
```

<!-- golden: params-ad-hoc -->
```json
{
  "database": "shop",
  "from": {"table": "customers"},
  "where": {
    "type": "call",
    "fn": "and",
    "args": [
      {
        "type": "call",
        "fn": "eq",
        "args": [{"type": "colRef", "col": "tier"}, {"type": "param", "name": "t"}]
      },
      {
        "type": "call",
        "fn": "in",
        "args": [{"type": "colRef", "col": "regionId"}, {"type": "param", "name": "rs"}]
      }
    ]
  },
  "select": [{"expr": {"type": "colRef", "col": "id"}}],
  "orderBy": [{"expr": {"type": "colRef", "col": "id"}}],
  "params": {"t": "silver", "rs": [1, 3]}
}
```

### When a query is refused

A spec the server will not run is an `AoudaApiError` (an `AoudaValidationError` for a `400`) whose `code` names the refusal and whose
`path` is a JSON pointer into the body at the member at fault, for example `QUERY_COLUMN_AMBIGUOUS` at `/select/0/expr`. When the
validator found several, `error.errors` lists each as `{ code, error, path }`. **Reserved members** (a subquery source, a window, an
`asof` join, a `with` or `union`) have no builder method; a body that names one is refused `QUERY_FEATURE_RESERVED`.

### Values in an answer (**breaking**) {#values-in-an-answer}

A value has **one form per type, on every way it reaches you**: a page of `execute()` or `pages()` (a JSON body or [column-batch frames](#query-responses-are-column-batch-frames-columnarread-s16-030)),
`toColumnar()`, a named execute, a batch slot, a materialized-query read, a `returning` row, and a subscription's `snapshot` and `change` rows (the JSON
and the MessagePack wire modes alike). The client reads each value from what the server wrote, by the type in the answer's `types` (or a stream message's
`column_types`), and keeps it exact. The server's side of it: [HTTP API: Data Types](../reference/http-api.md#data-types).

| Type | The value you get | Exact because |
|---|---|---|
| `Decimal(p,s)` | a `string` with **exactly `s` places** and no exponent: `"187.5000"`, `"-0.000100"`; up to 38 digits | never a `number`, which would round it; `ResultColumn.exact()` gives `{ unscaled, scale }` |
| `Timestamp` | the **ISO 8601 text in UTC, as sent**, up to seven fraction places: `"2026-11-30T15:30:00Z"`, `"2026-11-30T15:30:00.1234567Z"` | the text keeps every 100-ns tick; a JavaScript `Date` holds milliseconds, so turning it into one is your choice (the [`dates` option](#dates-option)) |
| `Date` | the text `"yyyy-MM-dd"` | no time zone to shift it |
| `Int64`, `UInt64` | a `number` up to 2^53 − 1 in magnitude, a **`bigint`** past it | the client reads the integer from the source text of the JSON, never through a `double` |
| `Float32`, `Double` | a `number`; the strings `"NaN"`, `"Infinity"` and `"-Infinity"` are `NaN`, `Infinity` and `-Infinity` | JSON has no such numbers, so the server writes the three strings, and only in a float column |
| `Guid`, `String` | a `string` | |
| `Boolean` | a `boolean` | |
| an array type (`Double[]` …) | a typed array ([Array columns](#array-columns)) | |
| `Expression` | a `Formula` ([Formula tables](#13a-formula-tables-adr-0072-0140)) | |

A cell that is **not its type's form** throws an `AoudaError` that names the column and the row (`Column 'at', row 3: a Timestamp is its text…`): a number in a
`Decimal(p,s)` column, a decimal with the wrong number of places, a tick count in a `Timestamp` column, a day number in a `Date` column, any other string in a
float column (the same three strings in a `String` column stay strings). The bare type name `Decimal` is refused too: the server names a decimal
`Decimal(p,s)`, always. In a subscription the error ends the subscription and names the column. A server that has not taken Query-3 writes decimals as numbers and
a `Timestamp` as ticks, so this client refuses its answers by that name rather than guess.

`ResultColumn` (a frame answer's `result.typedColumns[i]`; see [Query responses are column-batch frames](#query-responses-are-column-batch-frames-columnarread-s16-030)) reads one
cell three ways. `get(row)` is the value in the table above, as a row holds it. `raw(row)` is the cell as the JSON body's `data` carries it (text for a
decimal, a `Timestamp` and a `Date`; `"NaN"` for a non-finite float). `exact(row)` is the value itself, where a type has one:

| Type | `exact(row)` |
|---|---|
| `Int64`, `UInt64` | the same as `get`: a `number` up to ±(2^53 − 1), a `bigint` past it |
| `Timestamp` | the .NET tick count (100 ns since 0001-01-01 UTC) as a `bigint` |
| `Decimal(p,s)` | `{ unscaled: bigint, scale: number }` (an `ExactDecimal`): the value is `unscaled / 10^scale` |
| every other type | `raw(row)` |

`ResultColumn.scale` is a decimal column's scale (`undefined` for any other type). `ResultColumn.values` holds the column's typed array: a `Float64Array` for the integer types,
`Date` (days since 1970-01-01) and floats, a `BigInt64Array` of ticks since 1970 for a `Timestamp`, and a `bigint[]` of unscaled integers for a decimal of any precision.
`scaledToNumber` is gone: there is no number form of a decimal. `toColumnar().data` holds the answer's cells as the server wrote them (text for a decimal, a `Timestamp`
and a `Date`, a non-finite float as its string, a `bigint` for a 64-bit integer past 2^53 − 1); the rows are the values in the table.

#### Dates as objects — the `dates` option {#dates-option}

Text is the default, on purpose: it is lossless (an Aouda `Timestamp` has 100-ns precision, a `Date` object keeps milliseconds), it has no calendar-date shift
across time zones, and it is unchanged when an application publishes a feed it consumed. For an application that expects objects, the client option `dates` converts
on request, **alike for reads, frames and streams**:

```typescript
const client = new AoudaClient({ serverUrl: 'http://localhost:5000', database: 'mydb', dates: 'date' });
```

| `dates` | A `Timestamp` | A `Date` |
|---|---|---|
| `'text'` (the default) | the ISO text, as above | `"yyyy-MM-dd"` |
| `'date'` | a JavaScript `Date`; the places past the third (the milliseconds) are dropped | a JavaScript `Date` at **00:00:00 UTC** of the day: read it with `getUTCFullYear()` / `getUTCMonth()` / `getUTCDate()`, because it shows as the day before west of UTC in the local-time getters |
| `'temporal'` | a `Temporal.Instant`, exact to the 100 ns | a `Temporal.PlainDate`, with no time zone |

`'temporal'` needs a runtime that has the `Temporal` global: without it the client refuses at construction with an `AoudaError` that says to use a runtime that has it or to install a
polyfill (`@js-temporal/polyfill`) and assign it to `globalThis.Temporal`. The client takes no dependency on one.

What the option covers, and what it leaves as the wire has it:

- **It converts** the rows of a read, a frame, a `returning` list (update and delete, and a named mutation's), a named query's rows, and a
  **materialized query's `rows`**; a subscription's snapshot, and a change's `row`, `prev` and `key`, on both wire modes.
- **It leaves the wire's form** in `ResultColumn.raw()` (the text) and `exact()` (the ticks of a `Timestamp`), in `toColumnar().data`, and in a
  materialized answer's `data`: read these for a value to compare or store exactly. A notice's cutoff (`horizon`, `before`) stays **text** in every mode.
- **One mode per client.** The option is read when the client is built; a program that wants two forms builds two clients, each with its own
  streaming connection.
- **A value read in any mode writes back**: a `Temporal.Instant` is written to the tick, a `Date` within its millisecond, a `Temporal.PlainDate` as
  its day. That holds for an insert's body, a frame written to the server, an expression literal (`fx.lit`) and the arguments of a named subscribe
  (on both wire modes, JSON and MessagePack).
- **A shared subscription's keys are held exactly in every mode**. The rows a client keeps for a later subscriber of
  the same query are identified by the text the server sent, so two `Timestamp` keys 100 ns apart are two rows even with `dates: 'date'`; a
  later subscriber is handed them as `Date`s, which read as the same millisecond.

### Named queries: execute, page and batch

A named query is a query spec with holes, declared in the schema document
([below](#named-queries-named-mutations-and-materialized-queries-in-a-schema-document)) and run by name. There is no call that creates one.
`client.namedQueries.execute(name, args, options?)` binds `args` to the definition's parameters; the options are `orderByIndex` (which of the
definition's `orderByChoices` replaces its `orderBy`), `after`, `crossPartitionAccess`, `atLeast` and `signal`. The guide:
[Named queries](../guides/named-queries.md).

```typescript
const first = await client.namedQueries.execute('ordersByCustomer', { cid: 1, pageSize: 1 });
// first.rows, first.nextCursor, first.totalMatches (when the definition declares `count`)

const second = await client.namedQueries.execute('ordersByCustomer', { cid: 1, pageSize: 1 }, { after: first.nextCursor });
```

<!-- golden: named-execute-page-1 -->
```json
{"args": {"cid": 1, "pageSize": 1}}
```

A definition whose order may page answers `nextCursor`, and `after` takes the same `args` and the page after it:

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

`client.namedQueries.batch(items)` runs up to **32** named queries in one request. Each item is `{ name, args?, orderByIndex?, after?,
crossPartitionAccess? }`, and each answer is a slot: `{ isError: false, result }` (with the result's `nextCursor`) or `{ isError: true, code,
error, path }` for the item the server refused. One slot failing does not fail the others.

```typescript
const slots = await client.namedQueries.batch([
  { name: 'ordersByCustomer', args: { cid: 3 } },
  { name: 'ordersByCustomer', args: { cid: 3, status: 'open' } },
]);
for (const slot of slots) {
  if (slot.isError) console.error(slot.code, slot.path);
  else handle(slot.result!.rows, slot.result!.nextCursor);
}
```

<!-- golden: named-batch -->
```json
{
  "queries": [
    {"name": "ordersByCustomer", "args": {"cid": 3}},
    {"name": "ordersByCustomer", "args": {"cid": 3, "status": "open"}}
  ]
}
```

`client.namedMutations.execute(name, args)` runs a named mutation.

### What was removed (**breaking**)

The fluent read on a table handle is gone: `client.table(name)` is a table's **writes** ([CRUD Operations](#7-crud-operations)), and its
`where(column, operator, value)`, `whereGroup`, `orderBy`, `limit`, `select`, `selectExpr`, `join` and the other joins, `joinWhere`,
`groupBy`, `sum` and the other aggregates, `latestPerKey`, `firstPerKey`, `count()`, `withCrossPartitionAccess()`, `execute()` and
`toColumnar()` are replaced by the builder above. `QueryRequest`, `WherePredicate`, `JoinClause`, `QueryAggregate`, `QueryGroupKey`,
`PerKeyClause`, `OrderByClause`, `ComputedColumnDef`, `buildSubscriptionFilter`, `MaterializedQueryDefinition` and the
`FILTER_OPERATORS`, `AGGREGATE_FUNCTIONS` and `TIME_BUCKET_FUNCTIONS` vocabularies are gone with them. A table subscription's options
`filter` and `crossPartitionAccess` throw an error that names the replacement (`filter was removed (aouda ADR 0076 D-16; a table
subscription's options): …`). A server of this train refuses the old body of any other client with `400 QUERY_FORM_RETIRED`, naming the
member, what replaces it and protocol 4; the `@aouda/client` of this train and the server of this train go together
([SDK Compatibility](compatibility.md#the-protocol-version-one-rule)).

---

## 5) Joins

Seven join types are supported: `innerJoin`, `leftJoin`, `rightJoin`, `fullJoin`, `semiJoin`, `antiJoin` and
`crossJoin`. A source is a table name or `source(table, alias)`; the **alias** is how an expression says which source a column is of
(`fx.col('name', 'c')`), and it is needed when two sources share a column name or a table is joined to itself. A join takes one or more
`on(left, right)` pairs, **all of which must match**; `crossJoin` takes none. `left` is an expression over the sources before the join and
`right` an expression over the joined source (the other way round is `QUERY_JOIN_KEY_SIDE`).

An ad hoc query has at most **8** joins; a named query, 3. The joins associate in the order written. After a join the default
projection names a column `<alias>.<column>` (`<table>.<column>` when the source has no alias); give `select` to name the outputs.

### Inner Join

```typescript
const orders = (await client.query(source('customers', 'c'))
  .innerJoin(source('regions', 'r'), on(fx.col('regionId', 'c'), fx.col('id', 'r')))
  .orderBy(fx.col('id', 'c'))
  .execute()).rows;     // columns c.id, c.name, …, r.id, r.name
```

<!-- golden: join-inner-default-projection -->
```json
{
  "database": "shop",
  "from": {"table": "customers", "as": "c"},
  "joins": [
    {
      "type": "inner",
      "source": {"table": "regions", "as": "r"},
      "on": [
        {
          "left": {"type": "colRef", "col": "regionId", "source": "c"},
          "right": {"type": "colRef", "col": "id", "source": "r"}
        }
      ]
    }
  ],
  "orderBy": [{"expr": {"type": "colRef", "col": "id", "source": "c"}}]
}
```

### Left Join

```typescript
const all = await client.query(source('customers', 'c'))
  .leftJoin(source('regions', 'r'), on(fx.col('regionId', 'c'), fx.col('id', 'r')))
  .select(fx.col('name', 'c'), fx.col('name', 'r').as('region'))
  .orderBy(fx.col('id', 'c'))
  .execute();
```

<!-- golden: join-left -->
```json
{
  "database": "shop",
  "from": {"table": "customers", "as": "c"},
  "joins": [
    {
      "type": "left",
      "source": {"table": "regions", "as": "r"},
      "on": [
        {
          "left": {"type": "colRef", "col": "regionId", "source": "c"},
          "right": {"type": "colRef", "col": "id", "source": "r"}
        }
      ]
    }
  ],
  "select": [
    {"expr": {"type": "colRef", "col": "name", "source": "c"}},
    {"expr": {"type": "colRef", "col": "name", "source": "r"}, "as": "region"}
  ],
  "orderBy": [{"expr": {"type": "colRef", "col": "id", "source": "c"}}]
}
```

A customer with no region comes back with `null` as `region`; a null key never matches.

### Right Join

```typescript
const result = await client.query(source('customers', 'c'))
  .rightJoin(source('regions', 'r'), on(fx.col('regionId', 'c'), fx.col('id', 'r')))
  .select(fx.col('name', 'r').as('region'), fx.col('name', 'c').as('customer'))
  .orderBy(fx.col('id', 'r'))
  .execute();
```

### Full Outer Join

```typescript
const result = await client.query(source('orders', 'o'))
  .fullJoin(source('customers', 'c'), on(fx.col('customerId', 'o'), fx.col('id', 'c')))
  .select(fx.col('id', 'o').as('orderId'), fx.col('name', 'c').as('customer'))
  .orderBy(fx.col('orderId'))
  .execute();
```

### Cross Join

Every pair. A cross join that would emit more than 10 000 000 rows is refused `QUERY_CROSS_JOIN_TOO_LARGE`.

```typescript
const result = await client.query(source('regions', 'r'))
  .crossJoin(source('regions', 'r2').filter(fx.eq(fx.col('id'), fx.lit(1))))
  .select(fx.col('name', 'r').as('name'), fx.col('name', 'r2').as('other'))
  .orderBy(fx.col('id', 'r'))
  .execute();
```

<!-- golden: join-cross-self -->
```json
{
  "database": "shop",
  "from": {"table": "regions", "as": "r"},
  "joins": [
    {
      "type": "cross",
      "source": {
        "table": "regions",
        "as": "r2",
        "filter": {
          "type": "call",
          "fn": "eq",
          "args": [{"type": "colRef", "col": "id"}, {"type": "literal", "value": 1}]
        }
      }
    }
  ],
  "select": [
    {"expr": {"type": "colRef", "col": "name", "source": "r"}, "as": "name"},
    {"expr": {"type": "colRef", "col": "name", "source": "r2"}, "as": "other"}
  ],
  "orderBy": [{"expr": {"type": "colRef", "col": "id", "source": "r"}}]
}
```

### Semi and anti joins

A **semi** join keeps each left row that has at least one match, once, with the left columns only; an **anti** join keeps the rows that
have none (a row whose key is null included). The joined source contributes no columns, so it is in scope only in its own `filter` and in
`on`.

```typescript
const active = await client.query(source('customers', 'c'))
  .semiJoin(
    source('orders', 'o').filter(fx.gte(fx.col('placedAt'), fx.param('weekStart'))),
    on(fx.col('id', 'c'), fx.col('customerId', 'o')))
  .select(fx.col('id'), fx.col('name'))
  .orderBy(fx.col('id'))
  .param('weekStart', '2026-11-30T00:00:00Z')
  .execute();
```

<!-- golden: join-semi -->
```json
{
  "database": "shop",
  "from": {"table": "customers", "as": "c"},
  "joins": [
    {
      "type": "semi",
      "source": {
        "table": "orders",
        "as": "o",
        "filter": {
          "type": "call",
          "fn": "gte",
          "args": [{"type": "colRef", "col": "placedAt"}, {"type": "param", "name": "weekStart"}]
        }
      },
      "on": [
        {
          "left": {"type": "colRef", "col": "id", "source": "c"},
          "right": {"type": "colRef", "col": "customerId", "source": "o"}
        }
      ]
    }
  ],
  "select": [{"expr": {"type": "colRef", "col": "id"}}, {"expr": {"type": "colRef", "col": "name"}}],
  "orderBy": [{"expr": {"type": "colRef", "col": "id"}}],
  "params": {"weekStart": "2026-11-30T00:00:00Z"}
}
```

`antiJoin` takes the same arguments (golden `join-anti`).

### Several keys and chained joins

Give several `on` pairs for a multi-column key, and chain joins in the order they associate:

```typescript
const result = await client.query(source('sales', 's'))
  .innerJoin(source('stores', 'st'), on(fx.col('storeId', 's'), fx.col('id', 'st')))
  .innerJoin(source('products', 'p'), on(fx.col('productId', 's'), fx.col('id', 'p')))
  .select(fx.col('id', 's').as('sale'), fx.col('region', 'st'), fx.col('category', 'p'))
  .execute();

const shipped = await client.query(source('orders', 'o'))
  .innerJoin(source('shipments', 'sh'),
    on(fx.col('orderId', 'o'), fx.col('orderId', 'sh')),
    on(fx.col('warehouseId', 'o'), fx.col('warehouseId', 'sh')))
  .execute();
```

### Post-join operations

Everything the single-table builder does works on the joined rows: `where` over any contributing source (qualify a column two sources
share, or the query is refused `QUERY_COLUMN_AMBIGUOUS`), `select`, `distinct`, `orderBy`, `limit` / `offset` / `after`, and
`groupBy` / `aggregate` ([Aggregates](#6-aggregates)).

```typescript
const paidGold = await client.query(source('customers', 'c'))
  .innerJoin(source('orders', 'o'), on(fx.col('id', 'c'), fx.col('customerId', 'o')))
  .where(fx.and(fx.eq(fx.col('status', 'o'), fx.lit('paid')), fx.eq(fx.col('tier', 'c'), fx.lit('gold'))))
  .select(fx.col('name', 'c').as('customer'), fx.col('id', 'o').as('orderId'))
  .orderBy(fx.col('orderId'))
  .execute();
```

<!-- golden: where-after-join -->
```json
{
  "database": "shop",
  "from": {"table": "customers", "as": "c"},
  "joins": [
    {
      "type": "inner",
      "source": {"table": "orders", "as": "o"},
      "on": [
        {
          "left": {"type": "colRef", "col": "id", "source": "c"},
          "right": {"type": "colRef", "col": "customerId", "source": "o"}
        }
      ]
    }
  ],
  "where": {
    "type": "call",
    "fn": "and",
    "args": [
      {
        "type": "call",
        "fn": "eq",
        "args": [{"type": "colRef", "col": "status", "source": "o"}, {"type": "literal", "value": "paid"}]
      },
      {
        "type": "call",
        "fn": "eq",
        "args": [{"type": "colRef", "col": "tier", "source": "c"}, {"type": "literal", "value": "gold"}]
      }
    ]
  },
  "select": [
    {"expr": {"type": "colRef", "col": "name", "source": "c"}, "as": "customer"},
    {"expr": {"type": "colRef", "col": "id", "source": "o"}, "as": "orderId"}
  ],
  "orderBy": [{"expr": {"type": "colRef", "col": "orderId"}}]
}
```

### Filtering a joined source — `source(...).filter()`

`where()` filters the joined rows. `source(table, alias).filter(expression)` filters **one source's own rows before they join**: a joined
row it rejects takes part in no match (an inner join drops it, a left join answers the base row with nulls on that side). The server
applies your row- and partition-level security to each joined source in the same way, so a join onto a table you may read only part of is
answered with that part.

```typescript
const euOrders = await client.query(source('orders', 'o'))
  .leftJoin(source('owners', 'w').filter(fx.eq(fx.col('region'), fx.lit('EU'))),
    on(fx.col('ownerId', 'o'), fx.col('id', 'w')))
  .execute();
```

---

## 6) Aggregates

An aggregate is an entry of the spec's `group.aggregates`, and **every aggregate is named**: `agg.sum(e).as('total')`
(an aggregate with no name is refused `QUERY_OUTPUT_NAME_REQUIRED`). The answer's columns are the group keys, then the aggregates, in the
order written. Aggregates combine with `where`, joins, `having`, `select`, `distinct`, `orderBy` and the page.

### Simple Aggregates

Without `groupBy` the answer is one row: one column per aggregate.

```typescript
const { rows: [totals] } = await client.query('orders')
  .where(fx.eq(fx.col('status'), fx.lit('paid')))
  .aggregate(
    agg.count().as('n'),                         // COUNT(*)
    agg.sum(fx.col('amount')).as('total'),
    agg.min(fx.col('placedAt')).as('first'),
    agg.max(fx.col('amount')).as('hi'),
    agg.avg(fx.col('amount')).as('mean'),
    agg.count(fx.col('discount')).as('discounted'),     // COUNT(discount): non-null values
    agg.countDistinct(fx.col('customerId')).as('customers'),
  )
  .execute();
```

The functions are `agg.count`, `countDistinct`, `sum`, `avg`, `min`, `max`, `median`, `stddev`, `stddevPop`, `percentile(e, fraction)`,
`percentileDisc(e, fraction)`, and `first(e, ...orderBy)` / `last(e, ...orderBy)`, which take the value in the first (last) row of the
group in the order they are given. An aggregate's argument is any expression (`agg.sum(fx.mul(fx.col('price'), fx.col('qty')))`); an
exact sum of integers or decimals that does not fit its type is refused `QUERY_AGGREGATE_OVERFLOW`. Result types and null rules:
[HTTP API: aggregates](../reference/http-api.md#post-apidatabasesdbquery). Golden `aggregates-every-function` runs every one.

### Group By

`groupBy()` takes expressions: a column, or any expression with its name, such as a date bucket.

```typescript
const { rows } = await client.query(source('trades', 't'))
  .innerJoin(source('instruments', 'i'), on(fx.col('instrumentId', 't'), fx.col('id', 'i')))
  .where(fx.gte(fx.col('ts', 't'), fx.param('since')))
  .groupBy(fx.col('sector', 'i').as('sector'), fx.dateTrunc('day', fx.col('ts', 't')).as('day'))
  .aggregate(
    agg.sum(fx.mul(fx.col('price'), fx.col('qty'))).as('notional'),
    agg.sum(fx.col('qty')).as('volume'))
  .select(fx.col('sector'), fx.col('day'), fx.div(fx.col('notional'), fx.col('volume')).as('vwap'))
  .orderBy(fx.col('day'), fx.col('sector'))
  .param('since', '2026-11-01T00:00:00Z')
  .execute();
```

<!-- golden: join-aggregate-vwap -->
```json
{
  "database": "derive",
  "from": {"table": "trades", "as": "t"},
  "joins": [
    {
      "type": "inner",
      "source": {"table": "instruments", "as": "i"},
      "on": [
        {
          "left": {"type": "colRef", "col": "instrumentId", "source": "t"},
          "right": {"type": "colRef", "col": "id", "source": "i"}
        }
      ]
    }
  ],
  "where": {
    "type": "call",
    "fn": "gte",
    "args": [{"type": "colRef", "col": "ts", "source": "t"}, {"type": "param", "name": "since"}]
  },
  "group": {
    "by": [
      {"expr": {"type": "colRef", "col": "sector", "source": "i"}, "as": "sector"},
      {
        "expr": {
          "type": "call",
          "fn": "dateTrunc",
          "args": [{"type": "literal", "value": "day"}, {"type": "colRef", "col": "ts", "source": "t"}]
        },
        "as": "day"
      }
    ],
    "aggregates": [
      {
        "fn": "sum",
        "arg": {
          "type": "arithmetic",
          "op": "*",
          "left": {"type": "colRef", "col": "price"},
          "right": {"type": "colRef", "col": "qty"}
        },
        "as": "notional"
      },
      {"fn": "sum", "arg": {"type": "colRef", "col": "qty"}, "as": "volume"}
    ]
  },
  "select": [
    {"expr": {"type": "colRef", "col": "sector"}},
    {"expr": {"type": "colRef", "col": "day"}},
    {
      "expr": {
        "type": "arithmetic",
        "op": "/",
        "left": {"type": "colRef", "col": "notional"},
        "right": {"type": "colRef", "col": "volume"}
      },
      "as": "vwap"
    }
  ],
  "orderBy": [{"expr": {"type": "colRef", "col": "day"}}, {"expr": {"type": "colRef", "col": "sector"}}],
  "params": {"since": "2026-11-01T00:00:00Z"}
}
```

and its answer:

<!-- golden: join-aggregate-vwap -->
```json
{
  "columns": ["sector", "day", "vwap"],
  "types": ["String", "Timestamp", "Decimal(38,6)"],
  "data": [
    ["Energy", "Tech", "Energy", "Tech", null],
    [
      "2026-11-02T00:00:00Z",
      "2026-11-02T00:00:00Z",
      "2026-11-03T00:00:00Z",
      "2026-11-03T00:00:00Z",
      "2026-11-03T00:00:00Z"
    ],
    ["50.000000", "111.400000", "51.000000", "101.000000", "150.000000"]
  ],
  "rowCount": 5
}
```

`dateTrunc` takes `millisecond`, `second`, `minute`, `hour`, `day`, `week`, `month`, `quarter` or `year`. After a `groupBy` with aggregates,
`select`, `having` and `orderBy` name the group's **outputs** (the keys' names and the aggregates' names) and nothing else; a source
column that is not a key is refused `QUERY_COLUMN_NOT_GROUPED`. Without an `orderBy` the order of the groups is unspecified.

### Having

`having(expression)` filters the groups, over the outputs:

```typescript
const big = await client.query('orders')
  .groupBy(fx.col('customerId'))
  .aggregate(agg.count().as('orders'), agg.sum(fx.col('amount')).as('total'))
  .having(fx.gt(fx.col('total'), fx.lit(100)))
  .orderBy(desc(fx.col('total')))
  .execute();
```

<!-- golden: group-having -->
```json
{
  "database": "shop",
  "from": {"table": "orders"},
  "group": {
    "by": [{"expr": {"type": "colRef", "col": "customerId"}}],
    "aggregates": [
      {"fn": "count", "as": "orders"},
      {"fn": "sum", "arg": {"type": "colRef", "col": "amount"}, "as": "total"}
    ]
  },
  "having": {
    "type": "call",
    "fn": "gt",
    "args": [{"type": "colRef", "col": "total"}, {"type": "literal", "value": 100}]
  },
  "orderBy": [{"expr": {"type": "colRef", "col": "total"}, "descending": true}]
}
```

`having` needs aggregates (`QUERY_STAGE_INVALID` otherwise).

### The latest (or first) row per key — `pick`

`pick(n, ...orderBy)` keeps the first `n` **whole rows** of each group in that order (`n` is 1 to 10 000; `pick(...orderBy)` is one row per
group). It replaces `latestPerKey` and `firstPerKey`, and a top-N per group is the same call. It takes no aggregates and no `having`.

```typescript
// The latest order of each customer: the one with the greatest placedAt
const latest = await client.query('orders')
  .groupBy(fx.col('customerId'))
  .pick(1, desc(fx.col('placedAt')))
  .select(fx.col('id'), fx.col('customerId'))
  .orderBy(fx.col('customerId'))
  .execute();
```

<!-- golden: group-pick-latest -->
```json
{
  "database": "shop",
  "from": {"table": "orders"},
  "group": {
    "by": [{"expr": {"type": "colRef", "col": "customerId"}}],
    "pick": {"orderBy": [{"expr": {"type": "colRef", "col": "placedAt"}, "descending": true}], "n": 1}
  },
  "select": [{"expr": {"type": "colRef", "col": "id"}}, {"expr": {"type": "colRef", "col": "customerId"}}],
  "orderBy": [{"expr": {"type": "colRef", "col": "customerId"}}]
}
```

`select`, `orderBy` and the page apply to the picked rows. A row whose first `pick` key is null is no candidate for its group. A
`LatestPerKey` or `FirstPerKey` materialized query of the same shape answers it when it is current (`stats.routedTo`); a `groupBy` with a
`pick` is also how such a query, or a top-N per group, is declared ([Materialized Queries](#13-materialized-queries)).

---

## 7) CRUD Operations

### Insert

```typescript
await client.table('users').insert({
  name: 'Alice',
  email: 'alice@example.com',
  active: true,
});

// Bulk insert (ordinary multi-row — not P20 bulk-load)
await client.table('events').insertMany([
  { type: 'click', timestamp: new Date() },
  { type: 'view', timestamp: new Date() },
]);
```

**A key a row leaves out is absent, not null** (**Lead S12, 0.6.0**): an absent `autoIncrement` column is generated
(as `0` is), and an absent column that has a default takes it; an explicit `null` is a null. So a row may leave its
`autoIncrement` id out (until Lead S12 that was `400 INVALID_REQUEST`, `Missing required column`; BL-429). See
[column arrays](../reference/http-api.md#column-arrays-the-write-body).

**`generatedValues`** (**Lead S14, 0.6.0; breaking**: it was an object keyed by row index, `{ "0": { id: 42 } }`) holds
the generated ids as column arrays, one cell per inserted row, `null` where the row gave its own value; `forRow(i)` gives row
`i`'s as an object:

```typescript
const result = await client.table('orders').insertMany([{ status: 'new' }, { id: 7, status: 'given' }]);
result.generatedValues?.forRow(0); // { id: 42 }
result.generatedValues?.forRow(1); // undefined — row 1 gave its own id
result.generatedValues?.data;      // [[42, null]]
```

**On the wire** (**ColumnarCore S06, 0.2.0**): `insert` and `insertMany` send the rows as a binary column-batch
frame once the server has advertised that it reads one (`Accept-Post` on an earlier insert's response), and JSON
otherwise — so the first insert on a client, and every insert to an older server, is JSON. (**Lead S14, 0.6.0**)
The JSON body is [column arrays](../reference/http-api.md#column-arrays-the-write-body) (`{database, columns, data,
absent?}`), as this server requires (a body of row objects is refused `400 ROW_OBJECTS_UNSUPPORTED`). `insert` and
`insertMany` also take a [`ColumnBatch`](#column-batches-lead-s14-060). Rows holding an object, an
array, a column whose rows disagree on type, a number in exponent notation (`1e21`), or more than the frame holds (4,096
columns, 1,000,000 rows, a 16 MB string, an empty or 1 KB+ column name) are sent as JSON. A `415` on a frame is thrown like any other refusal and the rows are not sent again as JSON
(**Freeze-1 FZ6, next train**; before it, JSON was used for five minutes after one, **BL-716, 0.2.0**): a server that advertised frames
reads them, and a server of another protocol version is refused before an insert is sent.
A `Date` goes as its JSON text (`toJSON()`), as the JSON body carries it, and a `bigint` as the integer's digits, unrounded
(**Lead S15, 0.6.0**; it was refused, as `JSON.stringify` refuses it). A number goes in the frame as the kind its JSON text takes on the server — an integer as an integer, a
fraction as a decimal, digit for digit (**BL-704, 0.2.0**) — so the inserted rows are the same either way. A
decimal column whose every value in the batch fits 64 bits at the column's largest scale goes as the frame's
`ScaledDecimal` kind (8) — what a server `Decimal(p ≤ 18, s)` column stores (**ColumnarCore S13, 0.2.0**; a server
from an earlier train refuses that kind with a `400`, so pair this client with a server of the same train). (**LoadSpeed
S13, 0.4.0**) A batch of row objects whose decimals do not fit that way goes as JSON, where it was sent as the 16-byte `Decimal` kind (6), which the server refuses.
A [`ColumnBatch`](#column-batches-lead-s14-060) decimal column that holds a value of more than 64 bits goes as the `ScaledDecimal128` kind (10: 16 bytes a row, up to 38 digits, scale 0–18,
what a `Decimal(p > 18, s)` column stores), and a decimal sent as JSON column arrays (before frames are advertised, a bulk load's JSON plan, a named mutation's batch argument) is its string at the scale
once it is past 64 bits, read exactly. A frame carries one scale per decimal column, and a decimal cell stored into a **`String`** column is the value's **shortest text** (`2.50` is stored `2.5`, `3` beside `2.50` is `3` and `2.5`); a number in a JSON
column array stores as it was written. See [HTTP API insert](../reference/http-api.md#post-apidatabasesdbtablesnamerows).

**A write is re-sent only when the server provably did not apply it** (**Lead S14, 0.6.0**): under a `retryPolicy`, an
insert is sent again only after one of two failures — a **capacity refusal** (`503 MEMORY_BUDGET_EXCEEDED` /
`WAL_CAPACITY_EXCEEDED`, `429 SERVER_AT_CAPACITY`), which the server answers only for a request it did not apply, or a failure
**before the connection opened** (refused, a host name that did not resolve, a connect timeout). Everything else is yours: a
timeout, a connection lost after sending, and any other `5xx`. An insert has no idempotency key, so a blind repeat could insert
twice (it was retried like a read). (**Lead group 3 review, 0.6.0**) The rule now covers every write — updates, deletes,
`/rows/batch`, `namedMutations.execute`, a bulk load's `:commit`, schema and admin writes: any request but a `GET` that is not a
read. A capacity refusal is re-sent no sooner than its `Retry-After`. **Any other `503` is not re-sent, `Retry-After` or not** —
until this train one with a `Retry-After` was; a proxy may answer it after forwarding the request, and the server answers
`503 BATCH_PARTIALLY_APPLIED` and `500 WRITE_APPLIED_RESPONSE_FAILED` for writes it applied at least in part (see the
[error codes](../reference/http-api.md#server-errors-5xx)). This is the C# SDK's rule. Reads — `GET`s, and the queries, counts and
diffs sent as a `POST` — are re-sent after any transient failure, as before; a bulk load's `:append` is never re-sent by the retry
policy — the bulk loader recovers it itself, after asking the server where the job is (below).

**A `5xx` that no retry can satisfy is sent once**: `500 BRANCH_SET_DAMAGED`, `500 EXACT_RESTORE_REFUSED`,
`503 FILE_FORMAT_REFUSED`, `503 DATABASE_QUARANTINED`, `503 LEGACY_WAL_PRESENT`, `503 RESTORE_INCOMPLETE` and
`503 FORMULA_NOT_MAINTAINED` each wait for an operator (a file restored or repaired, a database unquarantined or restored, a branch made again)
or for the node's state to change. A `retryPolicy` does not re-send them, even a read, and they do not count toward the circuit breaker —
before, a branch list over a damaged branch file was sent four times and moved the breaker that guards every other call of the client. The C#
client's list is the same. `FILE_FORMAT_REFUSED` is typed `AoudaServerError` and
`AUTH_SESSION_NOT_FOUND` (`404`, a revoke of a session that does not exist) `AoudaNotFoundError`; both were a plain `AoudaApiError`.

**A request no idle server could serve is `400 STATEMENT_TOO_LARGE`**, thrown as `AoudaValidationError` (it
was a plain `AoudaApiError`) and never re-sent: the same request is refused the same way. `details` says what to do — a write: send
fewer rows in one request, or have the operator raise the database's memory share or the server's memory budget; a read: narrow the
statement. Before, a write this large waited and was refused `503 MEMORY_BUDGET_EXCEEDED` with a `Retry-After`, every time, and a
`retryPolicy` re-sent it to its bound. See the [error codes](../reference/http-api.md#request-validation-errors-4xx).

**A read's spill refusals are not re-sent** (**MemExact, next train**). A query whose GROUP BY, DISTINCT or join spilled past the
server's `Aouda:Query:MaxSpillBytes` is `400 QUERY_SPILL_LIMIT_EXCEEDED`, and one whose result passed `Aouda:Query:MaxResultRows`
`400 RESULT_TOO_LARGE`: both are thrown as `AoudaValidationError` (they were a plain `AoudaApiError`) and never re-sent — narrow the
query, or have the operator raise the bound. A query whose spill filled the server's spill directory is `507 DISK_FULL`, an
`AoudaServerError` with `retryAfterSeconds` (30): a `retryPolicy` no longer re-sends it on its backoff, ignoring the `Retry-After`
and filling the directory again at each attempt, and it does not count toward the circuit breaker. No `507` is re-sent, a read's or a
write's; try again yourself once an operator has freed space. The C# client never re-sent a `507`. A `409 RESIDENCY_PIN_REFUSED` is
an `AoudaConflictError` (it was a plain `AoudaApiError`).

**A read whose materialized query's result was replaced while it was starting is `409 MQ_RESULT_REPLACED`**, thrown as
`AoudaConflictError` and re-sent under a `retryPolicy`: nothing was read, and the next read is bound to the
query's current result. The server answers it when the query was dropped and re-created with other columns during the read (or its
result rebuilt more than four times during it); it was `500 INTERNAL_ERROR` on `/query` and `400 INVALID_REQUEST` on
`materializedQueries.query` (removed: (**MemExact, next train**)), which were not re-sent. A subscription whose subscribe is refused it subscribes again, fresh, as it does on
`MQ_NOT_READY` — five times between two snapshots that land, after 250, 500, 1000, 2000 and 4000 ms, on a budget of its own — and the
sixth refusal goes to `onError` (before, the first ended the subscription).

**A realtime message larger than the server reads in one is `MESSAGE_TOO_LARGE`**: 64 KiB before
authentication, `Aouda:WebSocket:MaxMessageBytes` (4 MiB by default) after. On a WebSocket a write stream whose frame is refused this
way ends with `AoudaWriteStreamError` of that `code`, and the frame is not sent again; on long-poll the `/send` is `413` and rejects
with `AoudaValidationError` of that `code` (a send that did nothing, never retried), so the write rejects alone. The code is exported
(`MESSAGE_TOO_LARGE`) and typed `AoudaValidationError` on an HTTP answer too. Send fewer rows in one frame. **A handshake refused
this way ends the client**: the first message carries the token, and every reconnect would send it again, so
a socket's `auth_error` `MESSAGE_TOO_LARGE` or a long-poll `connect` answered `413` stops the transport after that one refusal, as a
refused protocol version does — no reconnect and no fallback to long poll. The connect (or `reconnectAbandonedBy`, and each
subscription's `onError`) gets `AoudaValidationError` with that `code` and `statusCode` 413. A token that large is the thing to fix.

**`expiredRows`** (**Horizon, 0.5.0**): on a table with [retention](../guides/retention.md), a row whose time lies below the
table's horizon — or is an explicit `null` in a nullable time column — is accepted and left out, and `InsertResult.expiredRows`
counts it (a row that omits the column is stored, hidden and dropped by the next flush, and not counted). It is absent when 0, always
on a table without retention.

```typescript
const result = await client.table('trades').insertMany(rows);
result.rowsInserted;  // stored
result.expiredRows;   // accepted, below the horizon: never returned (undefined when 0)
```

#### Identity-insert (explicit autoIncrement IDs)

Use `{ identityInsert: true }` when you must supply IDs on an `autoIncrement` column without flipping schema (Bond `isAutoIncrementDisabled: true`). Every autoIncrement column must be present and non-null; literal `0` is stored as-is; after success the runtime counter advances to `max(inserted)`.

```typescript
await client.table('orders').insert(
  { id: 1000, status: 'seeded' },
  { identityInsert: true }
);

await client.table('orders').insertMany(
  [
    { id: 0, status: 'literal-zero' },
    { id: 500, status: 'reserved' },
  ],
  { identityInsert: true }
);
```

For large ingest, use P20 bulk-load with the same flag:

```typescript
await client.table('orders').bulkLoad(rows, {
  identityInsert: true,
  idempotencyKey: 'orders-reseed-2026-07-31',
});
```

See also: [Getting Started — Seeding explicit IDs](../getting-started/index.md), [HTTP API insert / bulk-load options](../reference/http-api.md), [Bulk Load guide § Scenario 4](../guides/bulk-load.md), [Schema — autoIncrement toggle vs identity-insert](../guides/schema.md).

### Column batches (**Lead S14, 0.6.0**)

Data you already hold as columns — an Arrow table, a Parquet reader's output, typed arrays — goes to `bulkLoad` and `insert`
as a `ColumnBatch`, and reaches the server as column-batch frames with **no row object in between**. A batch is shaped like a
query result's [typed columns](#query-responses-are-column-batch-frames-columnarread-s16-030): typed arrays, and bitmaps
(bit `i % 8` of byte `i >> 3` for row `i`) for nulls and absent cells.

```typescript
import { ColumnBatch, column } from '@aouda/client';

const batch = ColumnBatch.of(
  column.int64('id', new BigInt64Array([1n, 2n, 3n])),          // or a Float64Array of safe integers, or numbers / bigints
  column.string('sym', ['AAPL', 'MSFT', null]),                  // null = a null cell
  column.double('px', new Float64Array([187.5, 410.25, 0.5])),
  column.timestamp('ts', [new Date(), new Date(), new Date()]),  // or epoch ms; column.timestampTicks for 100-ns ticks
  column.decimal('price', ['187.50', 410.25, undefined], 4),     // string | number | bigint; undefined = absent: insert and bulkLoad apply the default
  column.bool('open', new Uint8Array([1, 0, 1])),
).validate();

await client.table('trades').bulkLoad([batch]);   // one batch, an array, or a (async) generator of batches
await client.table('trades').insert(batch);       // one insert; frames once the server has advertised them
```

| Factory | Values | Kind on the wire |
|---|---|---|
| `column.int64(name, values)` | `BigInt64Array`, a `Float64Array` of safe integers, or numbers / bigints | Int64 |
| `column.uint64(name, values)` | `BigUint64Array`, or non-negative safe integers and bigints up to 18446744073709551615 | Int64, flagged unsigned (a `UInt64` column stores each value exactly; an unflagged negative is refused there) |
| `column.double(name, values)` | `Float64Array` or numbers (NaN and the infinities are carried) | Double |
| `column.bool(name, values)` | `Uint8Array` of 0 / 1, or booleans | Bool |
| `column.string(name, values)` | strings | String (a dictionary of the values each frame's rows use) |
| `column.dictionary(name, dictionary, codes)` | the distinct values and one `Uint32Array` code per row (Arrow / Parquet dictionaries) | String |
| `column.timestamp(name, values)` / `column.timestampTicks(name, ticks)` | `Date`s or epoch ms / `BigInt64Array` of 100-ns ticks since the Unix epoch | Timestamp |
| `column.decimal(name, values, scale)` | `string`, `number` or `bigint` values at one scale (a number by the text `JSON.stringify` gives it; a `bigint` is a whole number: `3n` at scale 6 is `3.000000`) | ScaledDecimal (kind 8), or **ScaledDecimal128 (kind 10)** when a value needs more than 64 bits |
| `column.scaledDecimal(name, unscaled, scale)` | `BigInt64Array` of unscaled values, each `v / 10^scale` | ScaledDecimal (kind 8; a server `Decimal(p ≤ 18, s)`) |
| `column.scaledDecimal128(name, unscaled, scale)` | `bigint[]` of unscaled values, each `v / 10^scale`, up to 38 digits, scale 0–18 | ScaledDecimal128 (kind 10; a server `Decimal(p > 18, s)`) |
| `column.nulls(name, length)` | — | Null |

A decimal value with more places than the scale, or of more than 38 digits, is a `RangeError` naming the column and the row, never rounded. A typed array is kept as it is, not copied: do not change it until the call that sends it has returned. A plain array may
hold `null` (a null cell) and `undefined` (an **absent** cell — not given, so a generated id or the column's default applies;
a bulk load applies it too); a typed array takes `{ nulls, absent }` bitmaps. **Call `validate()` while building
batches**: it throws, naming the column and row, for everything the server's frame reader would refuse — a name given twice,
empty or over 1 KB, a code past its dictionary, a timestamp outside .NET's `DateTime`, an int64 in a `Float64Array` that is
not a safe integer, a string over 16 MiB, a bitmap shorter than its rows, more than 4,096 columns. A load validates each batch
as it reaches it; a malformed one fails the load (the job stays open under your own `idempotencyKey` — see below).

A bulk load packs batches into `:append` bodies as consecutive frames, up to the job's rows per append (`appendBatchSize`,
50,000) and about `maxAppendBytes` (8 MiB; `0` turns the bound off), and cuts a larger batch across bodies, each frame's
string dictionary cut to the values its rows use. Batches of a few thousand rows or more load fastest. A server that does not
advertise frames gets JSON column arrays of the same rows. Row objects work as before (`bulkLoad(rows)`): the SDK pivots
them, one frame per body, JSON column arrays for rows no frame carries (an object, an array); a source may not mix rows and
batches.

On kb2, 1 M rows of six columns through the SDK alone (the server stubbed): **0.32 s and 0.57 CPU-s as batches**, 5.7 s and
7.4 CPU-s as row objects — the same 42 MB of frames either way.

### Array columns (**BL-035, 0.9.0**) {#array-columns}

(**BL-035, 0.9.0**) The six [array column types](../guides/array-columns.md) read and write as typed arrays, **the same type on
every surface**: query results (frames or JSON), named queries, materialized queries, WebSocket and long-poll subscriptions.

| Server type | Read as | Write with |
|---|---|---|
| `Double[]` (**BL-035, 0.9.0**) | `Float64Array` | `Float64Array` or `number[]` |
| `Float32[]` (**BL-035, 0.9.0**) | `Float32Array` | `Float32Array` or `number[]` |
| `Int32[]` (**BL-035, 0.9.0**) | `Int32Array` | `Int32Array` or `number[]` |
| `Int64[]` (**BL-035, 0.9.0**) | `BigInt64Array` (exact past 2^53, from JSON too) | `BigInt64Array`, `bigint[]` or `number[]` |
| `Byte[]` (**BL-035, 0.9.0**) | `Uint8Array` | `Uint8Array` (in a `ColumnBatch`, also a `number[]` of 0–255) |
| `String[]` (**BL-035, 0.9.0**) | `string[]` | `string[]` |

A null cell is `null`; an empty array is an empty typed array. `AoudaArrayValue` is the union of the six read types and
`AOUDA_DATA_TYPES` lists every column type, the six array names included. A row object with arrays is inserted as JSON; a
`ColumnBatch` goes as frames when the server advertises them, else as JSON column arrays
([the factories](#column-batches-lead-s14-060) gain `doubleArray`, `float32Array`, `int32Array`, `int64Array`, `byteArray` and
`stringArray`, taking one array per row: a typed array is kept, a plain numeric array is converted once, a `string[]` is kept as it is (do not
change it before the send), and `null` is a null row).

```typescript
await client.table('Samples').insert({
  Id: 600,
  D: new Float64Array([1.5, -0, 5e-324]),
  F: new Float32Array([0.1]),
  I: new Int32Array([1, 2, 3]),
  L: new BigInt64Array([9007199254740993n]),
  B: new Uint8Array([1, 2, 3]),
  S: ['a', '日本語'],
});

const { rows } = await client.query('Samples').where(fx.eq(fx.col('Id'), fx.lit(600))).execute();
rows[0].D;   // Float64Array [1.5, -0, 5e-324]  (the bits of -0 are kept: 8000000000000000)
rows[0].L;   // BigInt64Array [9007199254740993n]
```

**`-0` and plain arrays.** A typed float array keeps `-0` exactly. **A plain `number[]` written in a row object loses it**: it
goes through `JSON.stringify`, which writes `-0` as `0`. To keep `-0`, write a `Float64Array` / `Float32Array`. (The same plain
`[1.5, -0]` read back as `3ff8000000000000, 0000000000000000` in the run this page was checked with; the typed array read back
`3ff8000000000000, 8000000000000000`.)

```typescript
const batch = ColumnBatch.of(
  column.int64('Id', new BigInt64Array([602n, 603n])),
  column.doubleArray('D', [new Float64Array([1, -0]), null]),   // row 603 is a null cell
  column.stringArray('S', [[], ['x']]),                          // row 602 is an empty array
).validate();
await client.table('Samples').insert(batch);
```

**The client does not repeat the server's limits for a row object**, but it refuses NaN and the infinities in a
`Float64Array` / `Float32Array` (a `RangeError`; in a plain `number[]`, `JSON.stringify` writes them as `null` and the server
refuses the null element), and checks a `ColumnBatch` before sending (`validate()`): at most 65,536 elements and 1 MiB a value, finite floats, no lone
surrogate. A `float32Array` factory rounds a plain `number` to the nearest float once, at construction; `int32Array`, `int64Array`
and `byteArray` refuse an out-of-range element with a `RangeError`. A frame column's rows are fresh typed arrays you may keep and change.

```text
RangeError  Value '0': element 0 is NaN; array elements must be finite numbers (NaN and ±Infinity are refused).
AoudaApiError (ARRAY_COLUMN_UNSUPPORTED)  … an array column cannot be used in a where (an array column can only be selected — ADR 0067 D-5).
```

An array column cannot be filtered, ordered, grouped, aggregated or joined on, in the builder or in a named query. The
generator (`npx @aouda/client generate` ([Type Generation CLI](#type-generation-cli)) or `GET /api/databases/{db}/schema/typescript`) writes the read types above for rows and tables,
and for a named mutation's arguments a union that also takes a plain array (`Float64Array | number[]`); `aouda generate typescript`,
which works offline from a schema file, writes the named queries' and mutations' types the same way, and no table types.

A client older than this train fails on a framed response with an array column (*"Malformed column-batch frame: column '…' has
unknown kind 9."*), and on the JSON surfaces (subscriptions, materialized queries, `returning`) it does not fail: it gives plain
arrays, a `Byte[]` as base64 text and `Int64[]` elements past 2^53 rounded. Use this train's client for array columns.

### Bulk load: a body sent again, resume, and a committed job (**Lead S14, S22, 0.6.0**)

- **The job's last body commits it** (**Lead S22, 0.6.0**). A load's frame bodies are numbered across the job, and the last
  one carries the commit in its end frame, so a job is `:begin` and its `:append`s — no `:commit` round trip. `:commit` is sent
  only for a job whose last rows went as JSON column arrays (a value no frame carries) or that has no rows, and names the frames
  sent (`nextSequence`). `writeConcern`, `writeConcernTimeoutMs`, `mqWaitMs` and `waitForDeferredWork` go where they always did,
  as far as you can see. **`writeConcernTimeoutMs` has no effect today** (BL-2096): the server never reads `:commit`'s member, so a load waits the **table's or the database's** write-concern timeout (the database's default is 5 seconds) whatever you ask.
- **A failed `:append` is sent again, safely** (**Lead S22, 0.6.0**; until then it was yours). On a lost connection, a timeout,
  a `503` or a capacity refusal the SDK asks the server where the job is — a `:begin` with the job's idempotency key, which also
  stops a stale request still reading the cut body — and sends the same body again: the server skips the frames it already holds,
  so **a body sent twice is applied once**. A body the server applied whole is not sent again. Up to 4 attempts, 250 ms doubling
  between them (or the server's `Retry-After`, at most 30 s). The retry policy (`retryPolicy`) still never re-sends an `:append`
  itself: until Lead S14 it did, and a body the server partly applied was applied twice. A committing body whose answer was lost
  returns the committed job (`alreadyCompleted: true`); one sent again while the first one's commit runs waits for it.
- **A failed load leaves its job open** (holding its tables until the session's idle timeout). Run the same `bulkLoad` again
  with the **same `idempotencyKey`** — pass one if you may need to — and it resumes from the server's `nextSequence`: bodies the
  server holds are not sent, a body that straddles it is sent whole (the server skips its first frames), and the frames skipped
  must carry exactly the rows the server holds — so the call must send the same rows with the same `appendBatchSize` /
  `maxAppendBytes`; otherwise it is refused `409 BULK_LOAD_CURSOR_MISMATCH` and sends nothing (**Lead S22, 0.6.0**; it
  resumed by rows, from `resumeFromRow`, which is gone). `handle.wasResumed` says so. Only a cancellation (`signal`) aborts the
  job — and (**Lead group 3 review, 0.6.0**) a failed load whose `idempotencyKey` the SDK generated, since nothing could resume
  it: on any failure before the commit is sent, and on a refusal of it; a lost answer after the last attempt aborts nothing, since
  the commit may be running. The error does not carry the generated key. A job does not survive a server restart: the same key
  then starts a fresh job and the load is sent from its first frame.
- **A table another load holds**. `conflictPolicy: "block"` (the default) waits for it, at most 30 s;
  `"failFast"` does not wait. A load that cannot have it rejects with an `AoudaConflictError` whose `code` is
  `BULK_LOAD_TABLE_LOCKED`; `JSON.parse(error.details)` names the table (`table`) and the job that holds it (`activeJobId`) — every
  member is in [the HTTP reference](../reference/http-api.md#a-table-another-load-holds-bulk_load_table_locked) — and
  `error.retryAfterSeconds` says when to call again. Nothing was committed, and neither `bulkLoad` nor `bulkLoadJobs` sends it again
  by itself. (It was a `500` from the commit.)
- **A load whose job ended for capacity** — its memory wait ran out after `:begin` — rejects with the
  server's `503`: an `AoudaApiError` coded `MEMORY_BUDGET_EXCEEDED` (or `WAL_CAPACITY_EXCEEDED`), `retryAfterSeconds` set, as a
  `:commit` refused for capacity does. Nothing was committed: wait, then run the load again. The SDK learns it with one keyed
  `:begin`, which now begins a new job (aborted). It was a `BULK_LOAD_INVALID_STATE` that lost the reason.
- **A key whose job already committed** (within `Aouda:BulkLoad:IdempotencyWindowMinutes`, 10) returns that job's handle with
  `alreadyCompleted: true` — `rowsLoaded` its durable rows, `token` its commit token — and sends nothing (it used to fail
  `409 BULK_LOAD_INVALID_STATE`). Only while the job's rows can be there: after the database is dropped and
  created again, restored to before the job, or the job's table dropped, the same key loads again. A key whose job loaded several
  tables, some of them dropped since, rejects with an `AoudaConflictError` coded `BULK_LOAD_JOB_EXISTS` and loads nothing — load
  what is missing under a new key ([idempotency keys](../reference/http-api.md#idempotency-keys)).
- **A bulk load refuses a column its table does not have and a missing key** (**Lead S27a, 0.6.0**; BL-1130, BL-1129). With
  `validation: "strict"` it also refuses a null in any NOT NULL column, and a key the job holds twice or the table already holds
  fails the job (`409 BULK_LOAD_DUPLICATE_PK`, an `AoudaApiError` with that `code`); `handle.validation` names the level.
  See [A load's validation](../guides/bulk-load.md#a-loads-validation-coerce-or-strict-lead-s27a-060).

```typescript
const key = `orders-${day}`;
try {
  await client.table('orders').bulkLoad(batches(), { idempotencyKey: key });
} catch {
  const handle = await client.table('orders').bulkLoad(batches(), { idempotencyKey: key }); // resumes, or returns the commit
  handle.wasResumed; handle.alreadyCompleted;
}
```

### Bulk load durability: `strict` or `os` (**Lead S26c, 0.6.0**)

`bulkLoad` (and `bulkLoadJobs`) take `durability?: 'strict' | 'os'`, sent as `:begin`'s `options.durability`, and the handle's
`durability` says the level the job committed at (`BulkLoadDurability`; an outcome read from `:status` carries it too). Omitted, the load
takes the database's level for a load: `'os'` in a database at `os` (`'strict'` when every table of the job names `strict`), `'strict'` everywhere else.

```typescript
const handle = await client.table('trades').bulkLoad(batches, { durability: 'os' });
handle.durability;   // 'os'
```

`'os'` skips the fsync before the commit. After a power loss before the server has synced the job, the job is dropped whole and
`GET .../bulk-load/{jobId}` reads `state: "lost"`, `errorCode: "BULK_LOAD_LOST"`: run the same `bulkLoad` again with the same
`idempotencyKey`. `'os'` for a multi-table job or an edge table (**Freeze-1, next train**: not a table with a vector column any more) is refused `400 BULK_LOAD_INVALID_OPTIONS` — such a job in an `os` database names `durability: 'strict'`, which is allowed there. See [A load's durability](../guides/bulk-load.md#a-loads-durability-strict-or-os-lead-s26c-060).

### Several jobs into one table (**Lead S18b, S22, 0.6.0**)

A load that arrives as several jobs goes through `bulkLoadJobs`, not a loop of `bulkLoad` calls. It sends job N+1 while job N
commits — the server queues it behind the table's load lock — and yields each job's handle in job order as its commit returns:

```typescript
for await (const handle of client.table('trades').bulkLoadJobs(days, { idempotencyKey: 'trades-2026-10' })) {
  console.log(`${handle.jobId}: ${handle.rowsLoaded} rows`);   // days: an (async) iterable of bulkLoad sources
}
```

Each job is any source `bulkLoad` takes (batches or row objects) and is committed, visible and answered on its own. **One job
sends while one commits** (**Lead S22, 0.6.0**; it was "one `:append` and one `:commit` in flight"): job N's last body commits
it, and job N+1 is begun — naming N as its `afterJobId` — as soon as that body has been written, so the server commits N+1 only
after N, and only if N committed. Node's `fetch` says when a body was written (the SDK streams the last body, `duplex: "half"`); a
browser's `fetch`, or one passed in the client options, does not, and there each job is committed by `:commit` while the next job's
rows are sent (Lead S18b's shape, `afterJobId` still set). The first failure ends the sequence after every earlier job's handle, and
no job after it commits; the job being sent behind a failure — or in flight when you `break` — is aborted (a committing one is
aborted unless its commit point came first, in which case it is committed and its handle is not yielded). With `idempotencyKey`,
job `i` is keyed `{key}.{i}`, so repeating the call replays the jobs that committed. `conflictPolicy: "failFast"` runs the jobs
one at a time.
`client.bulkLoadJobs(table, jobs, options)` is the same call.

### A write's `shape` {#a-writes-shape-bl-1179-next-train}

On a table whose `schemaEvolution` is `'inferred'` or `'open'`, an insert, an update, a write stream's frame or a bulk load adds the columns it names that the table lacks
(nullable; earlier rows read null). Their types come from the values — a JSON integer is `Int64`, a fraction `Double`, text `String` — so a `Date` is text there and `1.0` is an integer.
**Name the types of the columns the write adds** in `shape`: `{ column: 'Type' }`, the type spelled as a column definition spells it.

```typescript
await client.table('readings').insert(
  { id: 1, at: new Date(), amount: 12.5 },
  { shape: { at: 'Timestamp', amount: 'Decimal(18,4)' } }
);
await client.table('readings').update(fx.eq(fx.col('id'), fx.lit(1)), { flag: true }, { shape: { flag: 'Bool' } });
const stream = await client.table('readings').openWriteStream({ shape: { at: 'Timestamp' } });
await client.table('readings').bulkLoad(rows, { shape: { at: 'Timestamp' } }); // one table's columns, fixed at :begin
```

`shape` is on `insert`, `insertMany` (and a `ColumnBatch` insert), `update`'s options, `openWriteStream`'s options and `bulkLoad`'s options. An insert with a shape is sent as JSON column arrays (a column-batch frame
carries none). Only columns the write **adds** go in it: an entry for a column the table has, of another type, is `400 INVALID_REQUEST` (a type mismatch), and an array, vector or `Expression` type is refused — a write adds no
array column. A shape that is not an object of non-empty type names is a `TypeError` before anything is sent, and a bulk load of several tables takes none. A write that needs a column on a `declarative` table rejects with an
`AoudaConflictError` coded `SCHEMA_EVOLUTION_FORBIDDEN`. Adding a column by writing needs `write` on the table without a row condition (`403 AUTH_POLICY_DENIED` otherwise). A bulk load whose pinned column changed type,
or (**MqConverge, next train**) whose table's primary key changed, before `:commit` rejects with an `AoudaConflictError` coded `BULK_LOAD_SCHEMA_CHANGED`: nothing was loaded, begin it again.

### Several tables in one load, and operating a load

`client.bulkLoadMultiTable(tables, rows, options?)` loads several tables in **one job**: every row carries a `_table` field (a column batch
a `_table` string column) naming one of `tables`, and the job commits all of them or none. It returns the same handle as `bulkLoad`.

An operator can see and end the jobs of a database (a force-abort needs the right to bulk-load and to write):

```typescript
// The jobs the server's registry holds: active ones and the recently finished (state, rows, progress, error / errorCode)
const { jobs, snapshotUtc } = await client.bulkLoadList('mydb');          // GET …/bulk-load:list
const stuck = jobs.filter((j) => j.state === 'committing');

// Force-abort a job stuck past its resume window: it writes a BulkLoadAborted log frame. A reason is required.
const ended = await client.bulkLoadForceAbort('mydb', stuck[0].jobId, 'operator: client is gone'); // POST …/bulk-load:force-abort
ended.aborted;
```

### Update

```typescript
await client.table('users').update(fx.eq(fx.col('id'), fx.lit(123)), { active: false });
```

(**breaking**) **A write names its rows with an expression.** `update(where, values, options?)` takes the rows as an
expression of type Bool over the table's own columns (a column reference names no source) and acts on **every** row it selects. A
`where` that is not an expression throws a `TypeError` naming the call, sending nothing; the server refuses the retired where-clause object
`QUERY_FORM_RETIRED`. `values` are the columns to set; an operator object such as `{ $inc: 1 }` is an expression (on a decimal column `{ $inc: "0.25" }` adds exactly that decimal, as [the HTTP reference](../reference/http-api.md#expression-node-format) says of a literal in a write's arithmetic). The options are `returning`
and `shape`. A table handle has no fluent read, so there is no `limit` or `offset` to carry into an update: name the rows in the expression.

What each call carries (the .NET client's rule is the same):

| Call | Carries | Refuses, sending nothing |
|---|---|---|
| `update(where, values, options?)` | the expression, the values, `returning`, `shape` | a `where` that is not an expression; empty `values` |
| `delete(where, options?)` | the expression, and in the options `limit`, `orderBy` (`OrderItem`s: `asc(e)` / `desc(e)`), `returning` | a `where` that is not an expression |
| `truncate()` | — (it is the whole table) | — use `delete(where)` for some of the rows |
| `batch(operations)` | each operation's `where`, an update's values, a delete's `limit` and `orderBy` members | `update` beside `delete: true`; a member an operation does not have (an update's `limit`) |

`insert`, `insertMany`, `bulkLoad` and `openWriteStream` name their own rows.

### Delete

```typescript
await client.table('users').delete(fx.eq(fx.col('id'), fx.lit(123)));

// The ten oldest
await client.table('events').delete(
  fx.eq(fx.col('level'), fx.lit('debug')),
  { orderBy: [asc(fx.col('at'))], limit: 10 },
);
```

`limit` and `orderBy` are carried; `orderBy` names the rows `limit` takes. The request body of a delete (golden `write-where`):

<!-- golden: write-where -->
```json
{
  "database": "shop",
  "where": {
    "type": "call",
    "fn": "eq",
    "args": [{"type": "colRef", "col": "status"}, {"type": "literal", "value": "cancelled"}]
  }
}
```

(**Horizon, 0.5.0**) A delete whose only condition is the table's first cluster column (a `Timestamp` or `Date`) `<` or `<=` a
time — no `limit`, `orderBy` or `returning`, on a tabular table that no foreign key references (an edge
table takes the row path; (**Freeze-1, next train**) a table with a vector column no longer does) — costs metadata, not rows: on a table with retention it raises the table's horizon (an
early expiry), on any other table it is one log record and whole segments retired. See
[Retention — Deleting everything before a time](../guides/retention.md#deleting-everything-before-a-time).

---

## 8) Schema Management

### Databases

`client.databases.create(name, options)` (**BL-1123, 0.6.0**) sends `kind` and `auth` only when the caller sets each one, and sends both when the caller sets both. On `auth`, `enabled` and `database` are included only when set there. The server rejects `kind: "auth"` together with an `auth` object (400). `kind: "data"` with `auth` is valid. Sign-up is not an option of the call: set it with `client.access.authDatabase(name).signup.set(...)`; the removed sign-up options throw, naming it (**BL-1464, 0.16.0**).

(**Lead S26, 0.6.0**) A database's durability level is `options.durability` — `'strict'` (the server's default when
omitted), `'os'`, `'unlogged'` or `'memory'` (the `DurabilityLevel` type), sent only when set. It replaces `enableWal` (`false` is
`'unlogged'`) and `dataDurability` (`'MemoryOnly'` is `'memory'`); the client no longer sends either, and the server refuses both as
members the body does not have, `400 REQUEST_MEMBER_UNKNOWN`. `DatabaseOptionsInfo` reads `durability` in place of the boolean `enableWal`; a table's detail carries
`durability: { level, source }` (`TableDurabilityInfo`) in place of `policy.residency.dataDurability`; and the schema document's
table `durability` takes `level` (`'strict'`, `'unlogged'` or `'memory'`). See
[Write Path Durability](../guides/write-durability.md#durability-levels-lead-s26-060).

```typescript
await client.databases.create('events', { durability: 'os' });
const db = await client.databases.get('events');
db.options.durability; // 'os'
```

`options.schemaEvolution` (`'declarative'`, `'inferred'` or `'open'`; the `SchemaEvolution` type) is the setting a table created in the database
without one takes; omitted, `'declarative'`. `DatabaseOptionsInfo.schemaEvolution` reads it back. See [Schema evolution](../guides/schema.md#schema-evolution).

```typescript
await client.databases.create('scratch', { schemaEvolution: 'inferred' }); // its tables may be altered over HTTP, and writes add columns
```

```typescript
// The operator-facing databases; { includeInternal: true } adds _serverauth, _settings and the other infrastructure databases
const visible = await client.databases.list();
const all = await client.databases.list({ includeInternal: true });

// Drop (DELETE /api/databases/{db}, 204): a durable job, so it can finish after the call returns
await client.databases.drop('events');
```

#### Memory options after create

`client.databases.update(name, { maxMemoryShareBytes?, memoryWeight? })` sends `PATCH /api/databases/{db}` with the members set and
answers `{ database, effects, restartRequired }`. Per member, `effects` is `'live'` (the share split is in force now),
`'restartRequired'` (in force when the database next opens) or `'unchanged'`. `maxMemoryShareBytes: 0` removes the cap. It needs
`manage` on the **server**; on a database the declaration file declares, a member that would change is refused
`409 DECLARED_IN_CONFIGURATION`. `DatabaseOptionsInfo.memoryWeight` reads the weight. `CreateDatabaseOptions.defaultTemperature` and
`DatabaseOptionsInfo.defaultTemperature` are gone (**Freeze-1, next train**): the server deleted the option, which no table create
ever read, and refuses a create body that names it (`400 REQUEST_MEMBER_UNKNOWN`). A table's temperature is its own policy.

```typescript
const { effects, database } = await client.databases.update('events', { memoryWeight: 2, maxMemoryShareBytes: 1 << 30 });
effects.memoryWeight;              // 'live'
database.options.memoryWeight;     // 2
```

#### Inspect, quarantine, unquarantine (StudioControl S01)

A database the server could not open, or an operator took out of service, is **quarantined**: it is not served, and the state is
persisted across a restart. Each call needs `manage` on that database.

```typescript
import { AoudaApiError } from '@aouda/client';

// A catalog-only report. It never opens the engine or replays the log, so it answers for a quarantined database.
const report = await client.databases.inspect('events');
report.state;                  // 'Quarantined'
report.quarantineReason;       // why, when it is (absent members are absent, not null)
report.quarantineMessage;
report.walBytesOnDisk; report.walBytesReclaimable; report.projectedRecoveryBytes;
report.slots;                  // [{ name, type, lastConsumedPosition }]
report.openAttempts;           // { attemptCount, inProgress, lastError?, lastAttemptUtc? } when the server tried to open it
report.branches;               // the same report for each branch's own log

await client.databases.quarantine('events');      // POST …/quarantine: 204; a restart keeps it

try {
  await client.databases.unquarantine('events');  // POST …/unquarantine: reopens with the checks of any open
} catch (error) {
  // Still damaged: 503 DATABASE_QUARANTINED (the message says why), LEGACY_WAL_PRESENT or RESTORE_INCOMPLETE; it stays quarantined
  if (error instanceof AoudaApiError) console.error(error.code, error.message);
}

// Only when the refusal's message told you to, and you accept the loss: the damaged log frame is skipped and ITS WRITES ARE LOST.
// The option is sent only when it is true; the alternative is a restore from a backup.
await client.databases.unquarantine('events', { salvagePastCorruptWal: true });
```

An unknown database is `404` `DATABASE_NOT_FOUND` on all three. The server's own pages for these routes are
[the HTTP API](../reference/http-api.md#post-apidatabasesdbquarantine); `inspect` is
[`GET /api/databases/{db}/inspect`](../reference/http-api.md#get-apidatabasesdbinspect), whose answer is the `DatabaseInspectReport` type.

**Checkpoint now**: `databases.checkpoint(db, { timeoutSeconds? })` flushes every table and writes a
checkpoint (`DatabaseCheckpointResult`: `redoStartBefore`, `redoStartAfter`, `walHeadPosition`). It needs `manage` on the database. The
log below the new redo start is deleted by the server's retention after the next flush, not by this call. See
[the HTTP API](../reference/http-api.md#post-apidatabasesdbcheckpoint).

```typescript
const { redoStartBefore, redoStartAfter } = await client.databases.checkpoint('events');
```

### Table Operations

```typescript
// List tables
const tables = await client.tables.list();

// Get table schema
const schema = await client.tables.get('users');

// Create table
await client.tables.createTable({
  database: 'mydb',
  name: 'users',
  columns: [
    { name: 'id', type: 'Int64', primaryKeyOrder: 1 },
    { name: 'name', type: 'String' },
    { name: 'email', type: 'String' },
  ],
});

// Add a column
await client.tables.addColumn('users', { database: 'mydb', name: 'phone', type: 'String' });

// Add a Decimal(p,s) column — precision and scale, both required from the 0.4.0 (server 0.2.0, @aouda/client 0.2.0)
await client.tables.addColumn('users', { database: 'mydb', name: 'balance', type: 'Decimal', precision: 18, scale: 2 });

// Rename a column
await client.tables.renameColumn('users', 'phone', { database: 'mydb', newName: 'phoneNumber' });

// Drop a column
await client.tables.dropColumn('users', 'phoneNumber');

// Delete a table
await client.tables.deleteTable('users');
```

**Schema evolution** ([the setting](../guides/schema.md#schema-evolution)). `createTable({ …, schemaEvolution: 'inferred' })` names the new table's setting, and `tables.get()` /
`TableSchema.schemaEvolution` reads it back. Without one the table takes its database's default, `'declarative'` unless the database names another — and a `declarative` table refuses every call
above except a schema apply: `addColumn`, `renameColumn`, `dropColumn`, `deleteTable`, `renameTable`, `updatePolicy` and `updateTableOptions` reject with an `AoudaConflictError` coded
`SCHEMA_EVOLUTION_FORBIDDEN` (409, never retried; the message names the table and what to do). The one call it takes is the setting itself:

```typescript
await client.tables.updateTableOptions('users', { schemaEvolution: 'inferred' }); // alone: releases a declarative table (needs `manage`)
await client.tables.addColumn('users', { database: 'mydb', name: 'phone', type: 'String' }); // now served
```

A schema document's table takes `schemaEvolution` too (`SchemaTableDefinition`); `schema.apply` adopts it. A write on an `inferred` or `open` table adds the columns it names — see
[`shape`](#a-writes-shape-bl-1179-next-train) — and on a `declarative` one rejects with the same `AoudaConflictError`.

More of `client.tables`, every call under `/api/databases/{db}/tables`:

```typescript
const detail = await client.tables.schema('users');                 // GET …/tables/users/schema: columns, primary / partition / cluster keys, relationships
const graph = await client.tables.relationships();                  // GET …/schema/relationships: the database's references
const source = await client.tables.generateTypes({ comments: true, namespace: 'Shop' }); // GET …/schema/typescript: the generated TypeScript text

// Column order (PUT …/columns:order): the new order, every column named once
await client.tables.reorderColumns('users', ['id', 'email', 'name']);

// Table options (PUT …/options): the culture a string comparison uses; null clears it
await client.tables.updateTableOptions('users', { culture: 'sv-SE' });
```

**Promote every cold segment for update** (StudioControl S01): `promoteAllColdForUpdate(name)` moves a table's cold segments back into
the write buffer so their rows can be changed in place. It needs `manage` on the database, is refused on a read-only node, and is
idempotent — a second call promotes what the first did not.

```typescript
const done = await client.tables.promoteAllColdForUpdate('orders');
done.promoted;   // cold segments handled
done.skipped;    // segments that were not cold
done.segments;   // [{ segmentId, status: 'Success' | 'AlreadyHot' | 'AlreadyMutable' }]

// Some could not be promoted: 409 PROMOTION_INCOMPLETE. The promoted ones stay promoted, `details` names each segment's status,
// and a capacity refusal part-way keeps its own code (and says how many were promoted before it).
```

**A refused rename**: `renameTable`, `renameColumn` and `alterColumn` with a `newName` reject with an
`AoudaConflictError` coded `TABLE_RENAME_REFERENCED` or `COLUMN_RENAME_REFERENCED` (409) while a materialized query, a named query or
mutation, or an access-policy statement names the table or reads the column (a statement also refuses renaming a column to a name its
`where` reads). The message names each definition and nothing was
changed; it is not retried. Drop or redefine them, rename, then re-create them by the new name. See
[the HTTP API](../reference/http-api.md) (`COLUMN_RENAME_REFERENCED`). Before, the same `409` was a plain `AoudaApiError`.

**A refused drop of a column**: `dropColumn` rejects with an `AoudaConflictError` coded `COLUMN_DROP_REFERENCED` (409) when a materialized query uses
the column: its key, a filter, a group key, an aggregate's input, an order or tie column, or a window column, or (**Freeze-1, next train**) when an access-policy statement's `where` reads it. The message names each query or statement's holder and nothing was changed; it is not
retried, and the drop is refused again until the query is dropped or redefined (or the statement edited). A column a result only carries is dropped from the result instead. Before, the same `409` was a
plain `AoudaApiError` (its `code` was there already).

(**MqConverge, next train**) Dropping one column of a composite primary key changes the key to the rest. When two rows share that rest, `dropColumn` rejects with an
`AoudaConflictError` coded `SCHEMA_PK_DUPLICATES` (409): the message names one repeated key, nothing was changed, and it is not retried. Delete or update all but one
row of each repeated key, or change the primary key, then drop the column again.

**Residency and sealing**: `updatePolicy` sends every member that is set — `hotOnlyBackstop`,
`memoryFilter`, `memoryRowCap`, `residency` and `sealRows`, `sealBytes` and `memoryIntent` (`'Auto'`, `'Mutable'` or `'Immutable'`). A body
that sets any of them may omit `storageTemperature` (the temperature is kept). See
[the HTTP API](../reference/http-api.md#put-apidatabasesdbtablesnamepolicy). Omitted is unchanged; `0` clears a cap and returns a seal
threshold to its default; `''` clears the filter. The returned `TablePolicy` carries `memoryIntent`, `sealRows` and `sealBytes`.

**Residency per tier** (**MemExact, next train**; aouda ADR 0083 `D-5`): `residency` is `{ hot?, keyMap?, keyCache?, writeBuffer?, table? }`, each a
`ResidencyDeclaration` — `pin` (`'all'` or a number of bytes: a reservation in the server's memory tree), `floor` and `ceiling` (bytes, or
`` `${n}%` `` of the database's memory budget) and `priority` (higher is released later). A tier given replaces its declaration, `{}` clears
it, a tier not given is unchanged; `TablePolicy.residency.hot` (`.keyMap`, `.keyCache`) reads them back. A pin that does not fit is an
`AoudaApiError` coded `RESIDENCY_PIN_REFUSED` (409), with the numbers in its message, and nothing was written. **`targetMemoryBytes` is
removed**, with no alias: it is `residency.hot.ceiling`. `client.admin.server.memoryAccounts()` returns `residency`: per database, each
table's tiers (`MemoryTierResidency`) with their exact bytes, the pin held (`minimumBytes`), a `state` (`pinned`, `pinnedAll`,
`withinFloor`, `aboveFloor`, `atCeiling`, `refused`, `default`), the last release and the last refused pin. `writeBuffer` takes a `pin`
(room its writes are admitted into) and a `ceiling` (where its flush starts); `table` takes a `pin` kept across all the table's tiers; a
tier's `tier` is then `'writeBuffer'` or `'table'` in the explanation.

```typescript
await client.tables.updatePolicy('quotes', { residency: { hot: { pin: 256 * 1024 * 1024, floor: '10%', priority: 10 }, keyMap: { pin: 'all' } } });
```

```typescript
await client.tables.updatePolicy('events', { memoryRowCap: 100_000, sealRows: 10_000, memoryIntent: 'Immutable' });
```

**Retention** (**Horizon, 0.5.0**): `policy.retention` on `createTable` and `retention` on `updatePolicy` declare that a table
keeps only its recent rows — `{ keep: '90d' }`, a whole number of `m` / `h` / `d` / `w` (`TableRetention`). The first cluster column
must be a `Timestamp` or `Date`. An `updatePolicy` body that only sets `retention` may omit `storageTemperature`. Once declared it can
be changed, not removed. The returned `TablePolicy` (and the table detail's `policy`) carries `retention` and `horizon` (ISO-8601 UTC,
the instant below which rows are gone). See [Retention](../guides/retention.md).

```typescript
await client.tables.createTable({
  database: 'market',
  name: 'trades',
  columns: [
    { name: 'Id', type: 'Int64', primaryKeyOrder: 1 },
    { name: 'Ts', type: 'Timestamp', clusterOrder: 1, isNullable: true },
    { name: 'Price', type: 'Double' },
  ],
  policy: { storageTemperature: 'Auto', retention: { keep: '90d' } },
});

const policy = await client.tables.updatePolicy('trades', { retention: { keep: '30d' } });
policy.retention; // { keep: '30d' }
policy.horizon;   // e.g. '2026-09-16T08:41:00Z'
```

**Storage and memory**: `tables.stats(name)` reads one table's `rowCount`, its `memory`
(`hotBytes`, `writeBufferBytes`, `cacheBytes`, `totalBytes`), its `storage` by tier (`hotSegments`, `coldSegments`, `coldBytesOnDisk`,
`coldSegmentsSized`, `lastDemotedUtc`) and its residency `policy` (`TableStats`); `tables.statsAll()` reads the same for every table the
caller may read, in one call (`TableStatsListResponse`; `{ includeSystemTables: true }` adds materialized-query result tables). Both need
read on **every row** of a table: a read with a `where` or an embargo is `403 AUTH_POLICY_DENIED` for `stats` and leaves the table out of
`statsAll`. `coldBytesOnDisk` is a lower bound when `coldSegmentsSized < coldSegments`. See
[the HTTP API](../reference/http-api.md#get-apidatabasesdbtablesnamestats).

```typescript
const orders = await client.tables.stats('orders');
orders.memory.totalBytes;       // what the table holds in memory now
orders.storage.coldSegments;    // segments on disk, compressed

const { tables } = await client.tables.statsAll();
const biggest = [...tables].sort((a, b) => b.memory.totalBytes - a.memory.totalBytes).slice(0, 10);
```

**Maintenance now**: `tables.flush(name)` flushes a table's write buffer into segments whatever its
thresholds (`TableFlushResult`: `rowsBufferedBefore`, `rowsBufferedAfter`, `complete`); `tables.demote(name)` demotes its eligible hot
segments to cold, oldest first, and answers each (`TableDemoteResult`: `eligible`, `demoted`, `notDemoted`, `bytesReleased`,
`segments[].status`); `databases.checkpoint(db)` is under [Databases](#databases). All need `manage` on the database and are refused on a
read-only node (`503 READ_ONLY`). `{ timeoutSeconds }` (1–120, default 30) bounds the server's work: past it the server stops and answers
`503 MAINTENANCE_TIMED_OUT`, and what it did stays done. The client waits for that answer whatever its own `timeout`, and never sends a
maintenance call again by itself. A pinned segment is reported `Pinned` and left hot; a segment that fails makes `demote` a
`409 DEMOTION_INCOMPLETE` (the demoted ones stay demoted); a `HotOnly` table, or a flush or demotion of a `memory`-durability table, is
`409 MAINTENANCE_NOT_APPLICABLE`. See [the HTTP API](../reference/http-api.md#post-apidatabasesdbtablesnameflush).

```typescript
const flushed = await client.tables.flush('orders');
flushed.complete;               // every buffered row is in a segment now

const result = await client.tables.demote('orders', { timeoutSeconds: 90 });
for (const s of result.segments) console.log(s.segmentId, s.status);   // Success | Pinned | …
```

### Declarative Schema Operations

`client.schema` provides the full diff / apply / export / history surface for declarative schema management:

```typescript
// Export the current live schema as a plain JSON document
const exported: SchemaDocument = await client.schema.export();

// Compute a diff between the live catalog and a desired schema document
const diff = await client.schema.diff(desiredSchemaDoc);          // a SchemaDiffResult
const text = await client.schema.diff(desiredSchemaDoc, 'markdown'); // the plan as text: a string
// diff.changes: SchemaChange[]
// diff.summary: DiffSummary
// diff.warnings: SchemaChangeWarning[]  ← unsupported modifications (type changes, PK changes, etc.)

// Apply a desired schema document (returns apply result + optional historyId)
const result = await client.schema.apply(desiredSchemaDoc);
// result.result.summary.applied, .skipped, .failed
// result.historyId

// Apply with options
const result = await client.schema.apply(desiredSchemaDoc, {
  allowDestructive: true,  // allow DropColumn / DropTable
  dryRun: true,            // plan only, do not execute
});

// Schema history (newest first)
// The arguments are positional: history(limit = 50, offset = 0)
const history = await client.schema.history(20, 0);

// Idempotent seed rows (column arrays, as the seed file): { tables: { orders: { columns, data } } }
const seeded = await client.schema.seed({ tables: { orders: { columns: ['id', 'status'], data: [[1, 2], ['open', 'paid']] } } });
seeded.tables.orders; // { insertedCount, skippedCount }
```

`schema.diff(doc)` and `schema.diff(doc, 'json')` are typed `SchemaDiffResult`, `schema.diff(doc, 'markdown')` is typed `string`
(StudioControl S01; before, both were the union). `client.branches.diff(name)` answers the same `SchemaDiffResult` for a branch against
its parent.

#### Numbers in a schema document are exact

A schema document holds numbers a JavaScript `number` cannot: a named query's `where` literal, a named mutation's
`set`, a materialized query's spec, a check's `value`, a parameter's `min` and `max`. `JSON.parse` rounds them (`9007199254740993` reads as
`9007199254740992`), so a document exported and applied back with only its `version` changed was another schema. `schema.export()` and
`parseSchemaDocument(text)` read every number exactly, and `schema.diff`, `apply` and `seed` write each back as it was read:

| A number in the document | Reads as | Writes back as |
|---|---|---|
| an integer within ±(2⁵³ − 1), `1.5`, `0.1`, `1e3` | the `number` `JSON.parse` gives | the same value, as `JSON.stringify` spells it (`1e3` as `1000`) |
| an integer past ±(2⁵³ − 1) | a `bigint` | its digits |
| a fraction or an exponent no double holds (`12345678901234567890.123456`, `0.1234567890123456789`, `1e999`) | an `ExactJsonNumber` | its `text` |

`ExactJsonNumber` is a class exported from `@aouda/client`. Its `text` is the number as the document wrote it (the JSON token, never rounded);
`valueOf()`, `Number(x)` and `toJSON()` give the nearest double, and `toString()` returns the `text`. It is not a string, because a string is
another JSON type on `apply`.

```typescript
import { parseSchemaDocument, ExactJsonNumber } from '@aouda/client';

const doc = parseSchemaDocument(text);            // the document held as text: a paste-in box, a file the application read
const exported = await client.schema.export();    // the same reader
const c = (exported as any).namedQueries.big.params.n.max;
if (typeof c === 'bigint') console.log(c);        // 9007199254740993n
else if (c instanceof ExactJsonNumber) console.log(c.text);   // "12345678901234567890.123456"
await client.schema.apply(exported);              // each number goes back as it was read
```

- **`parseSchemaDocument(text)`** is the exact reader for a document the application holds as text (a schema document or a seed document, what
  `schema.seed` takes); it throws `SyntaxError` where `JSON.parse` would. Use it instead of `JSON.parse` for any text that will be applied.
- **A caller that serialises the document itself** must write each number by its digits or its `text`: `JSON.stringify` throws on a `bigint`
  and writes an `ExactJsonNumber` as its nearest double. Send the document through the client (`apply`, `diff`, `seed`) or the CLI, which write
  it exactly.
- **What a caller that reads an exported literal sees:** a literal beyond a double is a `bigint` or an `ExactJsonNumber` where it was a rounded
  `number`; `NamedQueryParamConstraint.min` and `.max` are `number | bigint | ExactJsonNumber`, and `NamedQueryFreshness.maxLagBytes` is
  `number | bigint`. Code that read them as a `number` must handle the other forms.
- **MessagePack mode** (`streaming: { wireMode: 'msgpack' }`). A subscription's filter literal or a named call's argument built from such a
  document goes out as the **string** of the number's `text` (`"12345678901234567890.123456"`): MessagePack has no decimal, and a decimal
  travels as a string on every transport. The server reads that string beside a **decimal** operand as the same exact number the JSON token
  is (`12.50` and `"12.50"` against a `Decimal(18,2)` column), and a `bigint` stays MessagePack's integer. Beside a `Double`, `Float32` or
  integer operand, or with nothing to type it, the server reads a string as a string, where the JSON token is a number (a comparison of it
  with a number is `QUERY_EXPR_TYPE`): pass a plain `number` or a `bigint` there.

#### Named queries, named mutations and materialized queries in a schema document

(**breaking**) A schema document declares a named query, a named mutation or a materialized query on a **query spec**.
`SchemaDocument.namedQueries.<name>` is a `NamedQueryDefinition`: `spec` (a `NamedSpec`: the members of a query with no `database`, no
`params` values and no `after`), `params` (each parameter's `required`, `min`, `max`, `enum`, `maxLength`, `maxItems`), `count`,
`orderByChoices` (lists of `OrderItem`), `freshness`, `version`, `deprecatedAt` and `sunsetAt`. The holes in a spec are `param` nodes and
`ifParam` nodes (a predicate that holds when its parameter is unbound); a definition's `limit` and `offset` are `{ "type": "param", … }` nodes,
and a `limit` parameter declares the `max` that caps it. The server's clock is `now()`, shifted with `dateAdd`. A named query's spec must
select its outputs and cap its `limit`, and may have at most 3 joins (the `Named` restriction:
[`NAMED_QUERY_*` codes](../reference/http-api.md#post-apidatabasesdbquery)). The `schema` member of the golden `named-apply`'s apply body, which `client.schema.apply(…)` takes as its document:

<!-- golden: named-apply -->
```json
{
  "namedQueries": {
    "ordersByCustomer": {
      "spec": {
        "from": {"table": "orders"},
        "where": {
          "type": "call",
          "fn": "and",
          "args": [
            {
              "type": "call",
              "fn": "eq",
              "args": [{"type": "colRef", "col": "customerId"}, {"type": "param", "name": "cid"}]
            },
            {
              "type": "ifParam",
              "param": "status",
              "then": {
                "type": "call",
                "fn": "eq",
                "args": [{"type": "colRef", "col": "status"}, {"type": "param", "name": "status"}]
              }
            }
          ]
        },
        "select": [
          {"expr": {"type": "colRef", "col": "id"}},
          {"expr": {"type": "colRef", "col": "amount"}},
          {"expr": {"type": "colRef", "col": "placedAt"}}
        ],
        "orderBy": [{"expr": {"type": "colRef", "col": "placedAt"}, "descending": true}],
        "limit": {"type": "param", "name": "pageSize"}
      },
      "params": {
        "cid": {"required": true},
        "status": {"enum": ["paid", "open", "cancelled"]},
        "pageSize": {"min": 1, "max": 2}
      },
      "orderByChoices": [
        [{"expr": {"type": "colRef", "col": "placedAt"}, "descending": true}],
        [{"expr": {"type": "colRef", "col": "amount"}, "descending": true}]
      ]
    }
  }
}
```

`SchemaDocument.namedMutations.<name>` is a `NamedMutationDefinition` whose `where` is an **expression** of type Bool over the table's own
columns (a `param` node is allowed there) and whose `orderBy` is a list of `OrderItem`; the rest of the definition is as before:

```json
{
  "equity.adjustQty": {
    "op": "update",
    "table": "Position",
    "limit": 1,
    "where": {
      "type": "call", "fn": "eq",
      "args": [{ "type": "colRef", "col": "id" }, { "type": "param", "name": "id" }]
    },
    "set": { "qty": { "param": "qty" } },
    "returning": ["id", "qty"],
    "params": { "id": { "required": true }, "qty": { "required": true, "min": 0 } },
    "version": "v1"
  }
}
```

`SchemaDocument.materializedQueries.<name>` is a `SchemaMaterializedQuery`: `spec` (the query, a `NamedSpec` the server can keep current),
and how it is kept: `updateMode`, `storage`, `maxCoalesceMs`, `window`, `currency`. The query's type is derived from the spec, so there is no
`type` or `sourceTable`:

<!-- golden: mq-aggregate -->
```json
{
  "aggregate": {
    "spec": {
      "from": {"table": "orders"},
      "group": {
        "by": [
          {
            "expr": {
              "type": "call",
              "fn": "dateTrunc",
              "args": [{"type": "literal", "value": "day"}, {"type": "colRef", "col": "placedAt"}]
            },
            "as": "day"
          },
          {"expr": {"type": "colRef", "col": "customerId"}}
        ],
        "aggregates": [{"fn": "count", "as": "n"}, {"fn": "sum", "arg": {"type": "colRef", "col": "amount"}, "as": "total"}]
      }
    }
  }
}
```

An older declaration (a named query with a top-level `table` or `where`, a materialized query with `type` or `sourceTable`) is refused
`QUERY_FORM_RETIRED`, naming the member and what replaces it.

#### `DiffSummary` — shape and field reference

`DiffSummary` is returned inside `SchemaDiffResult.summary`:

```typescript
interface DiffSummary {
  totalChanges: number;          // safeChanges + destructiveChanges
  safeChanges: number;           // non-destructive changes
  destructiveChanges: number;    // DropColumn + DropTable
  tablesCreated: number;         // CreateTable count
  tablesDropped: number;         // DropTable count
  columnsAdded: number;          // AddColumn count
  columnsDropped: number;        // DropColumn count
  columnsAltered?: number;       // UpdateColumnAutoIncrement count (optional — undefined on older servers)
  policiesUpdated: number;       // UpdatePolicy count
  durabilitiesUpdated: number;   // UpdateDurability count
  settingsUpdated: number;       // UpdateSettings count
}
```

`columnsAltered` is optional because older servers do not return it. Always guard with `?? 0` when displaying counts:

```typescript
const altered = diff.summary.columnsAltered ?? 0;
if (altered > 0) {
  console.log(`${altered} column(s) altered`);
}
```

#### `SchemaChange` — shape

Each entry in `diff.changes` is a `SchemaChange`:

```typescript
interface SchemaChange {
  type: string;             // e.g. "AddColumn", "DropColumn", "UpdateColumnAutoIncrement"
  tableName?: string | null;
  columnName?: string | null;
  isDestructive: boolean;
  details: string;          // human-readable description
  before?: unknown;         // previous value (where applicable)
  after?: unknown;          // new value (where applicable)
}
```

Known `type` values (`SchemaChangeType`): `CreateTable`, `DropTable`, `AddColumn`, `DropColumn`, `UpdatePolicy`, `UpdateDurability`, `UpdateTableCulture`, `UpdateSettings`, `UpdateColumnAutoIncrement`, `UpdateColumnType`, `UpdateColumnNullable`, `RenameColumn`, `ReorderColumns`, `UpdateColumnReferences`, `UpdateColumnDefault`, `UpdateColumnDescription`, `UpdateColumnHolds`, `UpdateTablePrimaryKey`, `UpdateColumnDerived`, `UpdateColumnUnique`, `UpdateTableChecks`, `UpdateTableTransforms`, `UpdatePartitionPromotionThresholds`, `UpdatePkUniqueness`, the named-query, named-mutation and materialized-query changes (`CreateNamedQuery`, `UpdateNamedQuery`, `UpdateNamedQueryFreshness`, `DeprecateNamedQuery`, `RemoveNamedQuery`, the same four for a named mutation, `CreateMaterializedQuery`, `ReplaceMaterializedQuery`, `DropMaterializedQuery`). `UpdatePartitionLevelSecurity` and `UpdateAuthorizationOptions` are gone with the access model of 0.16.0. The field is typed `SchemaChangeType | (string & {})`: a newer server may name a change this list does not.

#### `SchemaChangeWarning` — unsupported modifications

Warnings are returned alongside changes for modifications the engine cannot execute:

```typescript
interface SchemaChangeWarning {
  code?: string;
  message?: string;
}
```

Always inspect `diff.warnings` before applying. Warnings are never applied — they require manual intervention (typically drop and re-create). See [Schema Lifecycle guide §2.11](../guides/schema.md) for the full warning reference.

#### Enabling / disabling autoIncrement on an existing column

The recommended pattern is export → patch → apply:

```typescript
// Get the current live schema
const exported = await client.schema.export();

// Locate the column and flip its autoIncrement flag
const tables = exported['tables'] as Record<string, unknown>;
const table = tables['orders'] as Record<string, unknown>;
const columns = table['columns'] as Array<Record<string, unknown>>;

const patched = {
  ...exported,
  tables: {
    ...tables,
    orders: {
      ...table,
      columns: columns.map(col =>
        col['name'] === 'id'
          ? { ...col, autoIncrement: true }   // or false to disable
          : col
      ),
    },
  },
};

// Apply — no allowDestructive needed (this is a safe change)
const result = await client.schema.apply(patched);
console.log('ColumnsAltered:', result.result.summary);
```

**Column eligibility:** only integer types (`Int16`, `Int32`, `Int64`, `UInt16`, `UInt32`, `UInt64`, `Byte`). The server rejects the change for other types. The diff engine produces `UpdateColumnAutoIncrement` changes only for eligible types.

**Counter recovery:** when you enable auto-increment on a column that already has data, the server counter initializes to `MAX(existing values) + 1` on first use. Existing values are not overwritten.

**Schema document field name:** the JSON field inside a column entry is `autoIncrement` (not `isAutoIncrement`). The TypeScript `ColumnSchema.isAutoIncrement` is the read-side field name returned by the table schema endpoint; the schema document uses `autoIncrement` for apply/export. This is a known naming asymmetry.

### Type Generation CLI

```bash
npx @aouda/client generate --server http://localhost:5000 --database mydb --output ./types
```

Generates TypeScript interfaces from Aouda table schemas.

**Against a server that requires a credential** (**Freeze-1, next train**): set `AOUDA_TOKEN` to an Aouda key (`aouda_…`) or a session
token, as the `aouda` command reads it; `generate` and every `schema` command send it as `Authorization: Bearer`.
`-t` / `--token <credential>` gives it on the command line and overrides `AOUDA_TOKEN`, with a warning on standard error that the
shell's history and the process list keep it: prefer the environment variable. A key the client refuses (a wrong shape or checksum, or
the retired format) is refused before any request, naming the reason and never the value. Before this train the CLI sent no
credential, so `generate` and `schema` worked against no server that required one (BL-2203).

**The command.** Installed in a project, the program is **`aouda-client`** (`npx aouda-client generate …`); `npx @aouda/client …` runs
it without an install. It starts on Linux and macOS as it did on Windows: before this train `npx @aouda/client` failed there with
`var: not found`, because the bundle had no `#!/usr/bin/env node` line (BL-2202).

An `Int64` / `UInt64` column is `number | bigint` in a generated row and in a generated argument: the client
reads a value past 2^53 − 1 as its exact `bigint` and writes a `bigint` argument exactly, so a row's key passes back as an argument. The
file's old header warning ("Int64/UInt64 values exceeding 2^53 may lose precision") is gone. Code that read such a cell as a `number`
must narrow it (`typeof v === "bigint"`).

### Schema Seed CLI

```bash
npx @aouda/client schema seed --server http://localhost:5000 --database mydb --file seed.json
```

(**Lead S12, 0.6.0**) The seed file's tables hold their rows as column arrays —
`{ "tables": { "orders": { "columns": ["id", "status"], "data": [[1, 2], ["open", "paid"]] } } }`; a table given as `"rows"` is
refused `400 ROW_OBJECTS_UNSUPPORTED` ([HTTP reference](../reference/http-api.md#schema-seed)).

The schema commands read a schema file, an environment overlay (`aouda.schema.<env>.json`) and a seed file with every
number exact, as [`parseSchemaDocument`](#numbers-in-a-schema-document-are-exact) does, and send each as written: a number past a double's
precision is not rounded on the way to the server. So the round trip `schema export --output f.json` → `schema apply --file f.json` (and
`diff`, `validate`, `seed`) applies the numbers the server stored. A file that is not JSON is refused with the same message as before, and
so is a long number where an object belongs (a whole file, an overlay's `settings`, `tables`, `policy`, `retention` or `durability`).

---

## 9) Branches

Branches are schema-level constructs managed via `client.branches`. `create` takes the parent as `from` (`main` when left out); `parentBranch`, a second name of it, is refused by name. Data operations always target the current database; `client.branches` has no data read: a branch's query route (`POST …/branches/{name}/query`, a query spec under the `Branch` restriction) is not wrapped by the client.

```typescript
// List branches (excludes implicit main)
const branches = await client.branches.list();

// Create branch (parent defaults to "main")
await client.branches.create({ name: 'feature-x' });

// Create branch from a specific parent
await client.branches.create({ name: 'feature-x', from: 'main' });

// Get branch details
const branch = await client.branches.get('feature-x');

// Diff branch vs parent (schema changes only)
const diff = await client.branches.diff('feature-x');

// Dry-run merge (returns plan without applying)
const plan = await client.branches.merge('feature-x');

// Execute merge (apply schema changes to parent)
const result = await client.branches.merge('feature-x', { execute: true });

// Delete
await client.branches.delete('feature-x');
```

**Note:** `client.branches.merge()` with no options (or `dryRun: true`) returns a `MergeResult` with the plan. Pass `{ execute: true }` to actually apply the merge and get back a `MergeExecutionResult`.

---

## 10) Real-Time Streaming

### WebSocket Subscriptions

`subscribe()` is synchronous (no `await`). It returns a `Subscription` that is also an `AsyncIterable`. Unsubscribe with `await subscription.unsubscribe()`.

(**breaking**) A subscription is a **query spec under the `Live` restriction**, or a named query's name and arguments. It
delivers a `snapshot` event, then `change` events, and the notices (`horizon`, `range_delete`, `truncated`, `loaded`; see
[the notices](#subscription-notices)). The `onChange` callback receives the changes:

- `op: "insert"` — a row was inserted; `row` contains the new row.
- `op: "update"` — a row was updated; `row` is the new row, `prev` is the previous row.
- `op: "delete"` — a row was deleted; `key` contains the deleted primary key.
- `op: "upsert"` — a row was written by an upsert (a write that inserts or replaces); `row` is the row.

An `onSnapshot` callback receives the initial consistent snapshot of existing rows when the subscription first connects:
`onSnapshot(rows, version, totalMatches, snapshot)`. `snapshot` is the whole snapshot event — `horizon`, `horizonColumn`, `horizonColumnType` and `token`
as the async iterator's snapshot event carries them; a callback of two or three parameters is unchanged.

**Dates and timestamps in a subscription** (**breaking**). A subscription's rows have the forms of a query's
([Values in an answer](#values-in-an-answer)), in the snapshot and in every change's `row`, `prev` and `key`: a `Timestamp` is its ISO 8601
text in UTC (`"2026-11-30T15:30:00.1234567Z"`, up to seven places), a `Date` is `"yyyy-MM-dd"`, a decimal is a string at its scale, a
non-finite float is `NaN` / `±Infinity`, and an `Int64` / `UInt64` past 2^53 − 1 is a `bigint`. **A subscription no longer hands a JavaScript `Date`,
and the .NET tick numbers and day numbers are gone**: a `Timestamp` or `Date` cell that is a number ends the subscription with an error that
names the column (`Subscription message malformed: Column 'at', row 0: a Timestamp is its text…`). The types come from the names each message
carries in `column_types` (a snapshot page names `Timestamp`, `Date`, `Decimal(p,s)` and array columns; a message names `Int64` / `UInt64`
only when a value in it is past ±(2^53 − 1), and a float column only when a value in it is not finite). A change names them too, and the SDK keeps
nothing from a snapshot for later changes, so a resumed change is typed. The [`dates` option](#dates-option)
turns the text into a `Date` or a `Temporal` object for a subscription as for a query.
(**Lead S14, 0.6.0**) The server sends a snapshot's pages as column arrays; the SDK gives you rows, as before. A snapshot
whose pages carry fewer rows than the server counted (`snapshot_complete`'s `row_count`) is an error (`onError`, and the
subscription ends) — never a snapshot with rows missing.

```typescript
// Callback style
const subscription = client.query('events')
  .subscribe({
    onSnapshot: (rows, version) => console.log('Initial rows:', rows),
    onChange: (event) => {
      if (event.op === 'insert') console.log('New:', event.row);
      if (event.op === 'update') console.log('Updated:', event.row, 'was:', event.prev);
      if (event.op === 'delete') console.log('Deleted key:', event.key);
    },
    onError: (err) => console.error('Subscription error:', err),
  });

// Async-iterator style
for await (const event of subscription) {
  if (event.type === 'snapshot') {
    console.log('Snapshot rows:', event.rows);
  } else {
    console.log('Change:', event.op, event.row ?? event.key);
  }
}

// Unsubscribe (always await — it sends an unsubscribe frame to the server)
await subscription.unsubscribe();
```

(**breaking**) A table subscription **is** its query spec: `client.query(...).subscribe(options)` sends
`{ type: "subscribe", id, spec }`, so the rows it delivers are selected by the spec's `where` and its source's `filter`:

```typescript
// Subscribe only to events matching a filter
const sub = client.query('events')
  .where(fx.eq(fx.col('severity'), fx.lit('error')))
  .subscribe({
    onChange: (event) => console.log('Error event:', event.row),
  });
```

A predicate may use any function the query builder has, `in` and `nin` included
(`.where(fx.in(fx.col('severity'), fx.lit('error'), fx.lit('fatal')))`); repeated `where` calls are ANDed, and `source(table).filter(...)`
is a predicate on the source itself. `select` shapes the columns of the snapshot and of every change's `row`; `orderBy` and `limit` shape the
**snapshot** (its row cap, not a page). A subscription is a spec under the `Live` restriction: a join, a `groupBy`, a `having`, a `distinct`,
a non-zero `offset`, an `after` and `now()` are refused `QUERY_STAGE_NOT_SUBSCRIBABLE` with the `path` of the stage
(`AoudaSubscriptionServerError.path`, for example `/spec/group`), and a materialized query is the way to subscribe to an aggregate. The
`filter` and `crossPartitionAccess` options of `subscribe()` are gone: they throw an error that names the spec member that replaces them.

**Two builders that write one spec share one server subscription** (see [One connection, many subscriptions](#one-connection-many-subscriptions)).

**Which listener takes this.** `client.query(t).subscribe(...)` is a **table subscription** (a query spec). It works on the
**admin** listener, for a principal with `read` on the table. The **data-plane** listener, the one browsers reach, refuses
it with `NAMED_QUERY_SUBSCRIBE_REQUIRED`: its callers cannot compose a query, so they subscribe **by name**
(`client.namedQueries.subscribe(name, args)`, see [Named queries](../guides/named-queries.md#subscribe-by-name)). A trusted backend that
wants a filtered table subscription connects to the admin listener with its key. Do not work around the error by moving the
filter into a different request: there is none, by design ([Direct client access](../guides/direct-client-access.md)).

**What a subscription sees** (**BL-1227, 0.9.0**). A subscription's snapshot and its change events hold the rows the caller's `read`
statements admit, as an HTTP query by the same credential does; `subscribe` is authorized as that query is (`read` on the table; for a named
query `execute` on it), and the server re-reads the principal's statements on every `subscribe`. Every credential that works over HTTP on the
database opens its socket too. How it works: [Real-time Streaming](../guides/real-time.md#who-may-subscribe-and-what-a-subscription-sees).

#### A subscription that spans partitions

On a partitioned table that requires a partition filter, a subscription that names no partition is refused with
`PARTITION_FILTER_REQUIRED`, as the read would be. A trusted backend that really wants every partition's events asks for the waiver on
the **source** of the query (**BL-1227, 0.9.0**; the waiver is a member of the spec, `from.crossPartitionAccess`, the only
way to ask):

```typescript
const sub = client.query(source('orders').crossPartitionAccess())
  .where(fx.eq(fx.col('status'), fx.lit('open')))
  .subscribe({
    onSnapshot: (rows, version) => console.log('Initial rows:', rows.length, version),
    onChange: (event) => console.log(event.op, event.row ?? event.key),
  });
```

The waiver travels with the spec on the `subscribe` message and again on every resubscribe after a reconnect. **It is a cost waiver, not a
grant**: it waives `PARTITION_FILTER_REQUIRED` and nothing else, so the snapshot and the events
are what the caller's `read` statements admit (a statement with no `where` admits every partition, those created
later too; one whose `where` names the partition column, only the partitions it admits). The data-plane listener ignores it. A
`cross_partition_access` member next to a `spec` is the retired shape and is refused `QUERY_FORM_RETIRED`; a **named** subscription still takes
`crossPartitionAccess` as an option. The wire rule:
[A subscription that spans partitions](../guides/partitioning.md#a-subscription-that-spans-partitions).

#### Named queries and the flag

A named query that binds no partition key on a partitioned table is refused `PARTITION_FILTER_REQUIRED` too, on `execute()`,
`batch()` and `subscribe()`. Each takes the flag **per call**, as a sibling of the arguments (**BL-1227, 0.9.0**), and there is no batch-wide
switch: each batch item carries its own. The definition's author may set it on a source of the definition, as a
standing waiver (`from.crossPartitionAccess`): it counts on both listeners, where the call's flag counts on the admin one only.

```typescript
import type {
  NamedQueryBatchItem,
  NamedQueryBatchOptions,
  NamedQueryExecuteOptions,
  NamedQuerySubscribeOptions,
} from '@aouda/client';

// execute(name, args, NamedQueryExecuteOptions)
const execOptions: NamedQueryExecuteOptions = { crossPartitionAccess: true };
const open = await client.namedQueries.execute('orders_by_status', { status: 'open' }, execOptions);

// batch(items, NamedQueryBatchOptions): the flag is on the item; the options hold { signal?, atLeast? }
const items: NamedQueryBatchItem[] = [
  { name: 'orders_by_status', args: { status: 'open' }, crossPartitionAccess: true },
  { name: 'customer_card', args: { id: 7 } },
];
const batchOptions: NamedQueryBatchOptions = { signal: AbortSignal.timeout(10_000) };
const slots = await client.namedQueries.batch(items, batchOptions);

// subscribe(name, args, NamedQuerySubscribeOptions)
const subOptions: NamedQuerySubscribeOptions = {
  crossPartitionAccess: true,
  onChange: (event) => console.log(event.op, event.row),
};
const live = client.namedQueries.subscribe('orders_by_status', { status: 'open' }, subOptions);
```

The flag is sent only when it is `true`. It waives the guard and widens nothing: the rows are the credential's grants. Alternatively bind
the partition key in the definition's `where` clause, which needs no flag and works on the data-plane listener, where the flag is
ignored ([`crossPartitionAccess` on the data-plane listener](../guides/browser-tier-read-limits.md#crosspartitionaccess-on-the-data-plane-listener)).

#### Horizons and range deletes (**Horizon, 0.5.0**)

A windowed materialized query's result and a table with [retention](../guides/retention.md) drop old rows without a row event per
row, and a delete before a time on any other table removes a range in one statement. The subscription tells you with two more events
in the `SubscriptionEvent` union:

- `SubscriptionHorizonEvent` — `type: "horizon"`, `column`, `horizon` (ISO-8601 UTC), `version`, `token?`, `columnType?`, `ended?` (see [`ended`](#subscription-notices)): the table's horizon rose.
  Drop every held row whose `column` is below `horizon` or null, and keep no later row below it.
- `SubscriptionRangeDeleteEvent` — `type: "range_delete"`, `column`, `before`, `version`, `token?`, `columnType?`, `ended?`: rows below `before` were deleted
  (a null time was not). Rows that arrive later are live whatever their time.

The snapshot event (`SubscriptionSnapshotEvent`) of such a table carries `horizon` and `horizonColumn`; a windowed result's snapshot
holds only its stored rows, at or after the horizon. The `subscribe` options (and a named-query subscribe's) take `onHorizon(event)`
and `onRangeDelete(event)`; the async iterator yields the same events. Two helpers, exported from `@aouda/client`, do the dropping:
`applyNotice(rows, event)` returns the rows a notice (or a snapshot's horizon) keeps, and `noticeRemoves(row, event)` answers for one
row. A notice's time has the form the rows have the column in: ISO 8601 text in UTC for a `Timestamp`, and for a
`Date` column the `yyyy-MM-dd` text of the first day at or after the cutoff, so a held row is dropped when its day is strictly below it; the notice
says it is a `Date` (`columnType: "date"`, and `horizonColumnType: "date"` on the snapshot event). The helpers compare times exactly, in .NET ticks,
and read what a row or a notice can hold: ISO text (any offset; none is UTC), `yyyy-MM-dd` text, a JavaScript `Date` (the [`dates`](#dates-option)
option's `'date'`), a `Temporal.Instant` or `Temporal.PlainDate` (its `'temporal'`; an `Instant` compares to the tick) and a `bigint` of .NET ticks
(what `ResultColumn.exact()` gives for a `Timestamp`). **A `Date` is compared at its millisecond**: it cannot hold the places past the third, so the
cutoff is floored to the millisecond for it, and a row the server keeps (its time equal to or above the cutoff) is never removed because the `Date`
rounded its time down; a row less than a millisecond below the cutoff stays until a later notice. **A `number` is no time**: a day number or a tick
count read as a double was a guess, and the server sends none, so a `number` removes nothing.

```typescript
import { applyNotice } from '@aouda/client';

let rows: Trade[] = [];
const sub = client.query('trades').subscribe({
  onSnapshot: (snapshot, _version, _total, event) => { rows = applyNotice(snapshot, event); },
  onChange: (event) => { /* insert / update / delete, as before */ },
  onHorizon: (event) => { rows = applyNotice(rows, event); },
  onRangeDelete: (event) => { rows = applyNotice(rows, event); },
});
```

The snapshot's horizon is read after the snapshot, so for a moment the snapshot can hold a row below it (a `horizon` event then
follows): apply it to the snapshot event too — `applyNotice(rows, snapshotEvent)` in the async iterator, and in the callback style
the fourth argument of `onSnapshot` is that event (before it the callback received no horizon, and a
callback-only client dropped those rows at the next `horizon` event instead).

A client older than this ignores both messages, so its rows include ones the server no longer returns until it subscribes again. The wire
contract: [Real-time Streaming — Horizons and range deletes](../guides/real-time.md#horizons-and-range-deletes).

#### `truncated`, `loaded` and the notices that end a subscription {#subscription-notices}

A TRUNCATE and a bulk load used to send no notice, so a subscriber kept showing rows that were gone and never saw the loaded ones. Two more events
join `horizon` and `range_delete` in the `SubscriptionEvent` union (ADR 0020 `CS-3`, `CS-4`). Like them they name no row, are sequenced and
tokened like a change, are replayed by a resume, and reach every subscription of the table whose policy does not deny it, whatever its row rule:

- `SubscriptionTruncatedEvent` — `type: "truncated"`, `table`, `version`, `token?`, `ended?`: a TRUNCATE committed. **Drop every row you hold**;
  the subscription goes on, and a change with a larger `version` applies as usual (a row inserted after the truncate stays). `applyNotice(rows, event)`
  returns `[]`. The options take `onTruncated(event)`.
- `SubscriptionLoadedEvent` — `type: "loaded"`, `table`, `job` (the bulk load's job id), `version`, `token?`, `ended: true`: a bulk-load job committed rows
  into the table. No change event is sent for them, and the notice carries no row count: the subscription **ends**, and a new `snapshot` holds the
  loaded rows. One `loaded` per table the job wrote. The options take `onLoaded(event)`.

**What `ended` means.** A notice with `ended: true` says the server could not leave the subscription open: it has **unregistered** it before sending the
notice, and no more messages come for it. `loaded` is always ended. `horizon` and `range_delete` are ended when the held rows cannot be corrected by the
notice's own rule: when the `select` does not carry the notice's column under its own name (a column renamed with `as`, a computed output that is
called by the column's name, or a projection without it; a named subscription by its definition's `select`). `truncated` needs no column and is applied
in place. **The SDK subscribes
again by itself, with the same subscription id and no resume point**: an ended notice's `version` is not one (a resume from it would be served the
changes after it and never the rows the notice announced), so it is not in `subscription.lastVersion` or `subscription.resumePoint`. Your consumer
sees the notice event first, and the next event is a new `snapshot`: when you see `ended: true`, discard the rows you hold. A consumer that unsubscribes
from its notice callback is not subscribed again. The shared subscriptions drop their held rows and make a late joiner wait for the new snapshot.

```typescript
import { applyNotice } from '@aouda/client';

let rows: Trade[] = [];
const sub = client.query('trades').subscribe({
  onSnapshot: (snapshot, _version, _total, event) => { rows = applyNotice(snapshot, event); },   // replaces what you held
  onChange: (event) => { /* insert / update / delete, as before */ },
  onHorizon: (event) => { rows = event.ended ? [] : applyNotice(rows, event); },
  onRangeDelete: (event) => { rows = event.ended ? [] : applyNotice(rows, event); },
  onTruncated: (event) => { rows = []; },   // in place, or ended: a new snapshot follows
  onLoaded: () => { rows = []; },           // always ended: a new snapshot follows
});

// the async iterator yields the same events, in the stream's order
for await (const event of sub) {
  if (event.type === 'snapshot') rows = applyNotice(event.rows, event);
  else if (event.type === 'truncated' || event.type === 'loaded') rows = [];
  else if (event.type === 'horizon' || event.type === 'range_delete') rows = event.ended ? [] : applyNotice(rows, event);
  else applyChange(rows, event);
}
```

A stream's `error` message carries the `path` of the spec member at fault (a JSON pointer, for example `QUERY_STAGE_NOT_SUBSCRIBABLE` at `/spec/group`); it is
`AoudaSubscriptionServerError.path`. The wire contract of every notice:
[Real-time Streaming](../guides/real-time.md) and [HTTP API: WebSocket Streaming Protocol](../reference/http-api.md#websocket-streaming-protocol).

#### Embargoed tables (**BL-418, 0.9.0**)

A principal whose `read` statements on a table all carry [`embargoSeconds`](../auth/authorization.md#embargo)
reads it on a delay: queries return only rows at least N seconds old, and a subscription's changes arrive as they come of
age. Nothing changes in the calls you make. Two error codes are exported for it:

- `AUTH_EMBARGO_UNSUPPORTED` — thrown as an `AoudaApiError` (`403`) by a read that cannot be cut by a row time: a materialized
  result, graph traversal, and a named mutation whose `execute` statements are all embargoed. An embargo refuses no write
  (**BL-1464, 0.16.0**): an insert needs a `write` statement, as always. Retrying with the same credential gets the same answer.
- `SUBSCRIPTION_EMBARGO_RESET` — the server ended the subscription: it held back more changes than its limit, or the credential's
  embargo changed. The `Subscription` **resubscribes fresh by itself** (a new snapshot, no `resume_from`) and your `onSnapshot`
  receives it. A second reset before that snapshot arrives goes to `onError`, as any other subscription error does.

```typescript
import { AoudaApiError, AUTH_EMBARGO_UNSUPPORTED } from '@aouda/client';

try {
  await client.query('latest_quote').execute(); // a materialized result
} catch (err) {
  if (err instanceof AoudaApiError && err.code === AUTH_EMBARGO_UNSUPPORTED) {
    // This principal reads `latest_quote` on a delay only, and a result cannot be cut by one caller's delay.
  }
}
```

#### One connection, many subscriptions

Every subscription and write stream on a client shares **one** WebSocket per
`(serverUrl, database)`. `subscribe()` on an already-connected client reuses that socket; it does
not open another. Bind as many live views as the application needs — a list, a detail pane, a
presence feed — and they multiplex.

**Identical subscribes share one server subscription** (**BL-1384, 0.11.0**). Every `subscribe`
on one client — `client.namedQueries.subscribe(name, args, options)` and
`client.query(...).subscribe(options)` — is shared by *(name, or query spec, arguments,
options)*. The first opens the server subscription, later identical ones join it, and the last one
to unsubscribe closes it. Arguments and specs are compared by content, not by the order of their
keys (two builders that write one spec share a subscription); the options that count are `conflate`, `atLeast`, `waitMs`, `onExceeded`, `orderByIndex` and
a named subscription's `crossPartitionAccess` (a table's waiver is part of its spec). Twenty components binding the same view cost the server one subscription,
not twenty. This holds over the WebSocket and over the long-poll fallback alike. There is no opt-out:
for an independent stream, use another client instance.

What stays yours, per call: `onSnapshot`, `onChange`, `onError` (and the notice callbacks), your
own event iterator, and `keyOf` (it fills `key` on *your* insert and update events, which arrive
with `key: null`). A consumer that joins an entry already running is handed the rows the entry
holds as a snapshot, then its own `snapshot` event — no second request reaches the server. One that
joins while the snapshot is still arriving, or while the client re-subscribes fresh, waits for it. (A joiner's callbacks run a
microtask after `subscribe()` returns.)
Rows are shared between consumers, not copied: treat them as read-only.
A callback that throws (and a throwing `keyOf`) is reported to *that* consumer's `onError` — logged with `console.error` when it has
none — and never stops the others receiving the event. `for await … break` disposes the consumer. Arguments the key cannot represent
(a `Map`, a `Set`, a class instance, an invalid `Date`, a cycle) make that subscribe unshared; `args: {}` and no args are one query.

Four cases do **not** share, and the consumer gets a server subscription of its own:

- a subscribe that passes `resumeFrom` (it asks for a position in the stream);
- a late joiner when the entry holds more than 100 000 rows (a fixed SDK limit that equals the server's default `MaxSnapshotRows`; changing the server key does not change it);
- a late joiner when the entry's rows cannot be kept current — most often a projection that omits
  the primary key, so a `delete` (which carries only the key) cannot be applied;
- anything with different arguments or options.

A consumer that falls more than 10 000 events behind its own iterator is ended with a plain `AoudaError` (no dedicated class or `code`, unlike the C# SDK's `CLIENT_CONSUMER_OVERFLOW`) in `@aouda/client` before **0.12.0**; the
other consumers of the subscription and the server subscription are not affected. (**BL-1421, 0.12.0**) From `@aouda/client` 0.12.0 (npm, 2026-11-12) the bound is
`AoudaClientOptions.subscriptionConsumerQueueCapacity` (default 10 000, an integer of at least 1, refused at construction otherwise) with a
per-subscription `consumerQueueCapacity` on `subscribe` (table and named query) that is not part of the sharing key, and overflow ends the consumer with the new
`AoudaConsumerOverflowError` (`code: "CLIENT_CONSUMER_OVERFLOW"`) on its iterator and `onError`, carrying the C# SDK's message. The old message text is gone; match on `code`.
(A consumer
driven by callbacks that is never iterated is not "behind": past that many unread events it stops
queuing, and iterating it afterwards throws.)

(**MemExact, next train**) **A snapshot is held to `maxResultBytes`.** A subscription's snapshot is handed over whole (one `snapshot` event, which a shared
subscription keeps for a late joiner), so its pages' data bytes are counted as they arrive — a number, a `bigint` or a date 8 bytes whatever its column's width (the
client counts the JavaScript value; the C# client counts each column's width as a column-batch frame carries it, so the same
snapshot can weigh less there), a string its UTF-8 length plus its 4-byte offset, a null nothing. Past `AoudaClientOptions.maxResultBytes` (default 67 108 864, 64 MiB; an integer of at
least 1, refused at construction otherwise) the subscription ends with the new `AoudaResultTooLargeError` (`code: "RESULT_TOO_LARGE"`, with
`held` and `bound`) on its iterator and `onError`, instead of buffering without end. Narrow the subscription (`where`, `limit`) or raise
the option.

**The protocol version**. The client speaks protocol version `5` (**MqConverge, next train**; `4` in 0.19.0) (`PROTOCOL_VERSION`, exported with
`PROTOCOL_VERSION_HEADER` and `PROTOCOL_VERSION_UNSUPPORTED`) and names it on every request — data, auth and long poll, set last so a
`defaultHeaders` entry cannot override it — and in the realtime `auth` (`protocol_version`). `localNetworkFetch`, which an application
may use for any URL, stamps nothing. A server of another version is refused by name: **`AoudaProtocolVersionError`** (an
`AoudaApiError`, code `PROTOCOL_VERSION_UNSUPPORTED`, with `serverVersion` — `null` when it named none — and `clientVersion`), from an
HTTP call, an auth call, the WebSocket handshake and long poll. It is **terminal**: not retried, not counted by the circuit breaker or
`authFailurePolicy`, no reconnect and no fallback to long poll, and every subscription and write stream ends with it. The client also
refuses a server whose `auth_ok` names another version, or has no `protocol` block: the connect rejects with the same error. Use the
client release published with the server ([compatibility](compatibility.md#the-protocol-version-one-rule)); before
this train the client sent `"1"` and the refusal was an `AoudaValidationError` coded `UNSUPPORTED_VERSION`.

**Server limits and refusals** (**BL-1383, 0.11.0**). `client.serverLimits` holds what the server sent in `auth_ok` —
`limits` (`maxSubscriptionsPerConnection`, `maxSubscriptionsPerIdentity`, `maxConnectionsPerIdentity`, `subscribeBurst`,
`subscribeRefillPerSecond`) and `protocol` (`version`, `capabilities`) — so an application can size itself instead of meeting a hard
error first. It is `undefined` before the streaming connection is open and over the long-poll fallback (its
handshake carries none). Three refusals have typed errors, all `AoudaApiError`s (status 429) and **not** `AoudaConnectionError`s, so a
catch for connection failures does not swallow a cap:

- **`IDENTITY_CONNECTION_LIMIT_EXCEEDED`** (`AoudaConnectionLimitError`): the identity already holds its connections. It is
  **terminal** on both transports: the first `connect()` rejects with it, a reconnect stops and reports it, and every consumer of
  every subscription hears it. The client does **not** fall back to long-poll, which counts against the same limit.
- **`SUBSCRIBE_RATE_EXCEEDED`**: the server's per-identity subscribe bucket was empty. The client waits for `retry_after_ms` (or the
  long-poll `Retry-After` header) and sends the subscribe again, up to 3 times; then every consumer fails with
  `AoudaSubscribeRateLimitError` (`retryAfterMs`). A reconnect that replays more than 256 subscriptions spreads the rest out (one every
  40 ms) so recovery does not trip the bucket itself.
- **`SUBSCRIPTION_LIMIT_EXCEEDED`** (`AoudaSubscriptionLimitError`): the server's message, which names the cap and the count, is the
  error's `message`, unchanged.

A reconnect's backoff starts over only after the connection has **stayed up for 10 seconds**, not as soon as `auth_ok` arrives, so a
server that authenticates and then closes is retried at 1, 2, 4, 8 … seconds rather than once a second.

If the server refuses a shared subscription (an `error` message), **every** consumer of it hears: its
`onError` is called and its iterator throws. `client.activeConsumers` and
`client.activeServerSubscriptions` count the client's consumers and its open server subscriptions;
their ratio is how much sharing the application gets.

The transport owns reconnection. On a drop it reconnects with exponential backoff and jitter, then
re-sends each live server subscription — **once per shared subscription**, whatever the number of consumers — with `resume_from` set to the last version it saw, so the server
can replay from its buffer or fall back to a fresh snapshot. A `gap` is answered the same way.
A version is a number of one change stream, which the server starts again at every open of the database's engine
(a restart, a restore, an unquarantine, a drop and create, a replica's checkpoint): the SDK keeps the stream the last snapshot named and
sends it as `resume_stream`, and resumes nothing when no stream is known. A resume of a stream the server no longer has is answered with a
fresh snapshot, delivered to `onSnapshot` like any (its versions may be lower). Up to 0.17.0 a reconnect after a plain server restart was
told it was current, and what it missed was lost.

**Resuming a subscription you kept**. `subscription.resumePoint` is `{ stream, version }` — the stream the
snapshot event names (`snapshot.stream`) and the last version seen — or `undefined` before a stream is known. Pass it as `resumeFrom` to
continue from there: `client.query(...).subscribe({ resumeFrom: saved })` (and `namedQueries.subscribe(name, args, { resumeFrom: saved })`). It used to be
a number (`resumeFrom: 41`), which no longer compiles. (**Freeze-1, next train**) When the server cannot serve the point, the first event is a
snapshot, and it says why: `snapshot.resumeNotServed` is `"RESUME_STREAM_NOT_CURRENT"` (the database's engine was opened again since),
`"RESUME_EXPIRED"` (the server's replay window, 60 s / 10 000 events per table, no longer holds the point) or `"RESUME_EMBARGOED"` (your
embargo on the table) — on the snapshot that answered a resume it did not serve (yours, a reconnect's or a `gap`'s), and absent on every
other snapshot. Read it as a string: a later server may name another reason.
Subscription ids are stable for the life of the `Subscription` object and are reused across
reconnects, which is what the server expects — see [the `id`
contract](../reference/http-api.md#subscribe).

> **Fixed in 0.1.25 (`BL-635`), released 2026-09-23.** Before that release `connect()` was not idempotent:
> each subscription's start opened its **own** socket, orphaning the previous one — still open,
> unpinged, still delivering — and overwriting the single pair of handshake callbacks, so one
> socket's `auth_ok` completed a different socket's `connect()` and the rest never settled. An
> application binding several live views in one tick got several server sessions, and the
> reconnect replay could then land a subscription id on a session that already held it. The server
> refused it with `DUPLICATE_SUBSCRIPTION_ID`, the client treated any subscription error as fatal
> and unsubscribed, and the view stayed dead until a page reload. If you are pinned below 0.1.25
> and cannot upgrade, the workaround is to bind one subscription per client instance; the real fix
> is the upgrade.

**A message the client cannot read**. A message from the server that is not readable — malformed JSON, undecodable
MessagePack, a binary frame in the `json` wire mode, a `Blob` (a `wsFactory` socket without `binaryType: "arraybuffer"`), something
that is not an object with a string `type`, or a long-poll answer without `messages` — ends the connection, and every subscription and
write stream on it, with an `AoudaServerMessageError` (`code: "SERVER_MESSAGE_UNREADABLE"`, `reason`). It names the size, never the
content. There is no reconnect, because the same bytes would come again; the next `subscribe` or `openWriteStream` opens a new
connection. On long-poll the messages before the unreadable one are delivered first. A message of an **unknown `type`** is ignored, as
the protocol says. Before, the message was dropped and the subscription went on past it. If the unreadable message arrives while the
connection is being opened, only that attempt fails.

**While the connection is being opened** the client sends nothing but `auth`, and an `error` from the server
(`CONNECTION_LIMIT_EXCEEDED`: the server is full) fails that attempt only: a first connect rejects with an
`AoudaConnectionRefusedError` (its `code` is the server's) or falls back to long-poll, and a reconnect goes on with its backoff and then
resumes the subscriptions. Before, it ended every subscription. A connection that stops answering pings is closed and reconnected
(before, the close threw in a browser and in Node.js, and nothing reconnected).

**When the client switches to long-poll**. With `streaming.enableLongPollFallback` (the default), a `subscribe` or
`openWriteStream` that cannot connect over the WebSocket tries long-poll. If long-poll connects, the client stays on it, and what the
WebSocket carried moves there as after a reconnect: subscriptions resume, streams follow the rule under [write streams](#write-streams), and
the WebSocket is closed. If long-poll fails too, the call rejects, and the subscriptions and streams there are stay with the WebSocket's
reconnect. Before, they were left behind and went silent. A `subscribe` or `openWriteStream` made while a lost WebSocket waits for its
reconnect connects at once, and that connection is the reconnect. The same holds over long-poll: the session it
opens is the reconnect's, and is polled from then on (before, the call failed with `Long-poll session is not
connected`).

#### When the database is replaced

When the server replaces a subscription's database under it — a set restore, a quarantine and unquarantine, a drop and create, a replica's
checkpoint — it ends the subscription with `SUBSCRIPTION_DATABASE_REPLACED` (exported) on the open connection. The `Subscription`
**subscribes again by itself**, fresh (no `resume_from`), and your `onSnapshot` receives the new engine's rows; its changes follow. The
versions may be lower than before. It makes at most five attempts between two snapshots that land, after 0, 250, 500, 1000 and 2000 ms;
past that the code goes to `onError` as an `AoudaSubscriptionServerError`. A consumer that joins the shared subscription meanwhile waits
for the new snapshot and is never handed the replaced engine's rows. `DATABASE_QUARANTINED` and `DATABASE_NOT_FOUND` end the subscription
(`onError`): the database has no engine any more. Up to 0.17.1 such a subscription went silent until the server restarted. See
[When the database is replaced](../guides/real-time.md#when-the-database-is-replaced).

### Write streams

```typescript
import { AoudaWriteStreamError, STREAM_INTERRUPTED, STREAM_ROW_REJECTED } from '@aouda/client';

const stream = await client.table('quotes').openWriteStream({ mode: 'upsert' });
try {
  await stream.write({ symbol: 'AAPL', price: 191.2 });
  await stream.write([{ symbol: 'MSFT', price: 402.1 }, { symbol: 'NVDA', price: 875.3 }]);
  await stream.close(); // resolves only when the server acknowledged every frame
} catch (err) {
  if (!(err instanceof AoudaWriteStreamError)) throw err;
  if (err.code === STREAM_ROW_REJECTED) {
    console.error(`frame ${err.refusedSeq}: refused rows`, err.rowErrors); // its other rows were written
  } else if (err.code === STREAM_INTERRUPTED) {
    // The outcome of `err.unacknowledgedFrames` frames after `err.lastAcknowledgedSeq` is unknown. Read back what is there,
    // or send the rows again on a stream in `upsert` mode, where the same row twice is one row.
  } else {
    console.error(err.code, err.serverMessage, err.rowErrors, err.remedy); // the server's refusal
  }
}
```

What a stream promises:

- **`write()`** sends one frame and resolves when the frame was **sent**, so writes can be pipelined. Frames are sent one at a time, in call
  order, on the WebSocket and on the long-poll fallback alike (before, the fallback could deliver pipelined frames out of order, and rows were lost).
- **`close()`** resolves only when the server acknowledged **every** frame. Calling it twice gives both callers the same outcome.
- **On a replica-set member a frame waits for its table's write concern** before it is acknowledged.
  `stream.lastWriteConcernStatus` is the last acknowledged frame's (`WriteConcernStatus`: `requested`, `achieved`, `acksReceived`,
  `acksRequired`, `wasDegraded`) for a `majority` / `all` table, and `null` on a standalone, for `one` and before the first acknowledgement.
  A frame whose concern is not achieved in time under `onWriteConcernTimeout: Fail` ends the stream with `WRITE_CONCERN_TIMEOUT`.
- **A stream that lost a row, or cannot know, says so.** It ends with an `AoudaWriteStreamError`; the first error is kept, the
  waiting and the next `write()` and **every** `close()` reject with it, and no frame behind it is sent. Before, a refusal that arrived between two
  calls was dropped and `close()` resolved.
- **A frame is never sent again** by the client, in either mode: an insert sent twice is two rows.
- A `write()` that **did not leave the client** (not connected, or a value that cannot be encoded) rejects alone, and the stream goes on.
  `AoudaConnectionError.reachedServer === false` says so; an encoding failure is the platform's own error, e.g. a `TypeError`.

| What happened | `code` of the error |
|---|---|
| The server refused a frame, the open or the close (`error`) | The server's code, with its `rowErrors` and `remedy`. The refused frame was not acknowledged; none behind it was written. Some rows of the refused frame may have been written when it also held rows a write statement refuses |
| The server refused **some rows** of a frame (a `stream_ack` with `errors`) | `STREAM_ROW_REJECTED`; `rowErrors` names the rows of frame `refusedSeq`, whose other rows were written |
| A frame's write concern was not achieved on a replica-set member (`onWriteConcernTimeout: Fail`) | `WRITE_CONCERN_TIMEOUT`: the first unacknowledged frame **was written** and is not acknowledged by its write concern; the frames behind it were not written |
| The connection was lost and came back with a frame unacknowledged; the server closed the stream, or `stream_closed` came with one unacknowledged; a send failed that may have reached the server; `client.disconnect()` | `STREAM_INTERRUPTED`: the rows of the unacknowledged frames may or may not have been written |
| The credential was refused or ended, or a message could not be read | That code, e.g. `AUTH_CREDENTIAL_REVOKED`, `SERVER_MESSAGE_UNREADABLE`; `cause` is the connection's error |
| The stream could not be opened again after a reconnect | The server's code, or `STREAM_RECONNECT_FAILED` when the request could not be sent |

`AoudaWriteStreamError` extends `AoudaConnectionError`:

| Member | Meaning |
|---|---|
| `code`, `serverMessage` | The table above, and the message that goes with it |
| `rowErrors` | `{ index, code, message }` per refused row; `index` is the row's index in its frame. `undefined` when the server named none |
| `remedy` | The [remedy](#with-authentication) of an authorization refusal; `undefined` when there is none |
| `refusedSeq` | `STREAM_ROW_REJECTED` only: the frame `rowErrors` is about |
| `lastAcknowledgedSeq` | The last frame the server acknowledged. Frames count from 1, and again from 1 when a reconnect re-opened the stream |
| `unacknowledgedFrames` | Frames sent and not acknowledged |
| `cause` | The failure below it, if any |

**A reconnect** with every frame acknowledged re-opens the stream, and it goes on: a `write()` waits for the re-open, and the frames
count from 1 again. A stream whose `stream_close` was already sent is done when the connection is lost with every frame acknowledged, so its `close()`
resolves. `open`, `write()` and `close()` settle on every end of the connection, `client.disconnect()` included; none waits for ever.


---

## 11) Admin APIs

Full typed `client.admin.*` surface covering all server management operations.

### Health and Metrics

```typescript
const health = await client.admin.health.check();
const readiness = await client.admin.health.ready(); // { ready, reasons } (BL-1393, 0.11.0)
const metrics = await client.admin.metrics.snapshot();   // ADR 0073
const info = await client.admin.server.info();
const detailed = await client.admin.health.detailed();  // GET /health/detailed: each component's status; answers 503 with the body when unhealthy
const memory = await client.admin.server.memory();      // GET /api/server/memory: budget, ledger, per-database usage
```

`admin.server.shutdown()` (**StudioControl S01**) asks the server to stop gracefully: `POST /api/server/shutdown`, `202 { status: 'shutting down' }`.
The server takes it from **its own machine only** (a caller anywhere else is `403` `AUTH_POLICY_DENIED`), and the client never sends it a
second time after a transient failure. See [the HTTP API](../reference/http-api.md#post-apiservershutdown).

`admin.metrics.snapshot()` is the [admin metrics contract](../reference/http-api.md#admin-metrics): an object
keyed by metric name, each `{ type, unit, points }`. `METRICS` is the catalogue (type, unit, labels and one sentence per metric) and
`MetricName` names one. `metricValue(snapshot, name, labels?)` sums the matching points — `undefined` when none matches (the server does
not know it: never `0`), `0` for an absent combination of a sparse counter; `metricIncrease(earlier, later, name)` reads a different
`server.startedAt`, or a lower value, as a reset; `metricQuantile(snapshot, name, q)` reads a histogram's buckets. `admin.metrics.history()`
takes `minutes` 1–1440 and `interval` 10–3600 (outside: `400 INVALID_REQUEST`). `summary()`, `subsystem()`, `admin.server.metrics()` and
`admin.server.databaseMetrics()` are gone with their routes.

`admin.health.ready()` returns every reason the server is not ready (**BL-1393, 0.11.0**). `ReadinessResponse` is
`{ ready, reasons }`, each reason `{ code, message, subject? }` with a stable `code` (`setup_required`, `database_pending`,
`database_not_open`, `configured_key_inactive`, `component_unhealthy`, and the rest listed under [`GET /ready`](../reference/http-api.md#get-ready)); `reasons`
is empty when `ready`. The single `reason` string is gone, so a caller that printed it prints `reasons` instead.

### Replication

```typescript
const status = await client.admin.replication.status();
const topology = await client.admin.replication.topology();
// Replication is per database: `coverage()` and the members' `subscriptions` are removed with the
// server's `GET /admin/replication/coverage` — a replica receives every `Replicate` database whole, and no other.

// Which secondary is behind, per database: ask the primary. The topology's members carry no lag.
for (const member of status.members) {
  for (const [db, entry] of Object.entries(member.perDatabaseStatus)) {
    console.log(member.address, member.nodeId ?? 'unknown', member.role, db, entry.lagBytes ?? 'unknown');
  }
}
```

`status().members` is the topology's member list with `nodeId`, `recovering` and `perDatabaseStatus`; it needs `manage`
on the server. `lagBytes` is `null` when the server asked does not know the primary's position, and a member it has not heard from has an
empty `perDatabaseStatus`: both are unknown, not "no lag". `topology().members` has none of these fields.
A member is named by its `nodeId` (32 lowercase hex; `null` when unknown); on the primary each
database's `acknowledgedPosition` is the end the member acknowledged on its stream. A member the server has heard nothing from since it
started has `role: "Unknown"`, one silent past the election timeout `role: "Failed"`, and neither is a read candidate. The server's own
`perDatabaseLag[db].primaryPosition` and `lagBytes`, and `status.lagBytes`, are `null` when it knows no position its term's primary named
(they were `0`), and `perDatabaseLag[db].historyHead` is the database's last epoch, `{ term, start, writer }`.

### Cluster Management (P16)

Membership is static: a replica set is `Aouda:ReplicaSet`, identical on every member, so there is no
join, leave, drain or config patch (the server's routes are gone, and so are `join`, `leave`, `drain` and `patchConfig` here). What is
left is the operator's promote, the planned switchover and the configuration as the node runs it:

```typescript
import { AoudaClusterRefusedError } from '@aouda/client';

// Promote this member: an ordinary election started on it. In a set of two data-bearing members with no tie-breaker, name the
// other member, stopped or cut off from its clients, as `down` (the by-hand promote).
const promoted = await client.admin.cluster.promote({ down: 'node2:5433' });
console.log(promoted.term, promoted.databases);   // the term won, and each database's ends

// The planned switchover, on the primary: its writes stop, it waits for a replica to hold its every end, then steps down.
const handedOver = await client.admin.cluster.failover();
console.log(handedOver.term);

// Both throw AoudaClusterRefusedError (409 PROMOTE_REFUSED / STEP_DOWN_REFUSED) when they did not do it; never retried.
try {
  await client.admin.cluster.failover();
} catch (err) {
  if (err instanceof AoudaClusterRefusedError) {
    console.log(err.code, err.refusal.reason, err.refusal.databases);   // e.g. STEP_DOWN_REFUSED, "replica behind", ["orders"]
    // A refused step-down: still the writer of its term (writable: true), or a replica and why (demotedBy: "higher term", ...).
    console.log(err.refusal.writable, err.refusal.demotedBy);
  } else throw err;
}

// The configuration as the node runs it (read only).
const config = await client.admin.cluster.getConfig();
```

The reasons and what to do about each are in [the HTTP API reference](../reference/http-api.md) (`POST /admin/cluster/promote`,
`POST /admin/cluster/failover`) and [Replication](../guides/replication.md).

### Backup Management (P16)

A backup is a **set** (one id, every database, the auth database first); see [Backup and restore](../guides/backup.md). Every call below is
`client.admin.backup.*` and needs an administrator's key.

```typescript
import {
  AoudaApiError,
  BACKUP_OPERATION_TIMEOUT_MS,
  isBackupErrorCode,
  type RetentionPolicy,
} from '@aouda/client';

// Trigger backup (a set for every database)
const made = await client.admin.backup.trigger({ incremental: true });

// List backups: `complete` is false for a set a member failed, `refused` says why a record could not be read
const { backups } = await client.admin.backup.list();
const restorable = backups.filter((b) => b.complete && b.refused === undefined);

// One set: per member database, the manifest's cut, redo-start position and its branches
const detail = await client.admin.backup.show(made.backupId);
console.log(detail.members.map((m) => `${m.database} R=${m.redoStartPosition} P=${m.walPosition}`));

// Restore exact backup
await client.admin.backup.restore(made.backupId);

// Point-in-time restore — the last transaction commit <= targetTime; backupId is optional
// (omitted, the server chooses the newest backup at or before the target)
const restored = await client.admin.backup.restore({
  backupId: made.backupId,
  targetTime: '2026-05-01T12:00:00Z',
});
console.log(restored.pitr, restored.branches);

// Retention: none by default (nothing is pruned). setRetention replaces the whole policy;
// pitrWindow is a duration as the server writes it (d.hh:mm:ss)
const policy: RetentionPolicy = { keepLast: 5, pitrWindow: '7.00:00:00' };
await client.admin.backup.setRetention(policy);
console.log(await client.admin.backup.getRetention());

// Prune: a dry run by default; { execute: true } deletes what the server plans when it executes
const plan = await client.admin.backup.prune();
for (const set of plan.sets) console.log(set.backupId, set.keep ? 'kept' : 'deleted', set.rules);
await client.admin.backup.prune({ execute: true });

// Schedule: getSchedule also answers the next run and the last run; setSchedule sends only the three schedule fields,
// so a value read back can be passed as it is
const schedule = await client.admin.backup.getSchedule();
console.log(schedule.nextRunUtc, schedule.lastRun?.state);
await client.admin.backup.setSchedule({ ...schedule, cronExpression: '0 2 * * *' });

// Start a backup without waiting for it, then follow the job (StudioControl S05)
const job = await client.admin.backup.trigger({ async: true, incremental: true });
let now = job;
while (now.state === 'running') {
  await new Promise((r) => setTimeout(r, 1000));
  now = await client.admin.backup.job(job.jobId);
  console.log(now.progress.phase, `${now.progress.databasesDone}/${now.progress.databasesTotal}`);
}
console.log(now.state === 'succeeded' ? now.result?.backupId : now.error?.code);

// The run history: newest first, the finished runs kept over a restart
const { runs } = await client.admin.backup.runs();

// Test a destination: a failure is the answer (ok: false), not a rejection
const test = await client.admin.backup.testDestination({ destination: 's3://bucket/backups' });
if (!test.ok) console.error(test.failedStep, test.code, test.message);

// A backup error carries the server's code and a `remedyText`: what to do, as an instruction
try {
  await client.admin.backup.restore('no-such-backup');
} catch (error) {
  if (error instanceof AoudaApiError && isBackupErrorCode(error.code)) {
    console.error(error.code, error.remedyText);
  }
}
```

- **`trigger({ async: true })`, `job`, `runs` and `testDestination`**: an async trigger answers once the
  backup is admitted, with the running `BackupJob` (the refusals are the same, at once; it is sent once, never re-sent); `job(id)` is
  `404 BACKUP_JOB_NOT_FOUND` for an id the server process does not know (a restart forgets jobs; `runs()` keeps every finished run by the
  same id). `getSchedule` and `setSchedule` answer `BackupScheduleStatus` (`nextRunUtc`, `lastRun`). `testDestination` waits up to
  `BACKUP_DESTINATION_TEST_TIMEOUT_MS` (90 s: the server bounds each of its four steps at 15 s).
- **`show`, `prune`, `getRetention` and `setRetention`**, the `{ backupId, targetTime }` form of `restore` and **`remedyText`** are new.
  `setSchedule` takes `cronExpression` — a `cron` property was never part of the contract and is refused by the compiler (this page used to show it).
- **A backup call that runs long is not cut off at the client's 30 s default.** `trigger`, `restore` (both forms) and an *executed*
  `prune` wait up to `BACKUP_OPERATION_TIMEOUT_MS` (one hour) and take a last argument `{ timeout?, signal? }`; every other backup
  call keeps the client's default. A call that times out may still be running on the server — a retry meets `409 BACKUP_IN_PROGRESS`.
- **`remedyText`** is set on the `AoudaApiError` of every `/admin/backup/*` error (`BACKUP_ERROR_CODES` is the closed list;
  `isBackupErrorCode` narrows). It is a different member from `remedy`, which stays the structured auth remedy of a `403`.
  A backup call can also meet `DISK_FULL` (507) and `WAL_FAILED` (503): the server applied nothing, but with a `retryPolicy` set (the
  default is none) the client re-sends `trigger`, `restore` and `prune` only after a refusal that proves "not applied" — `503`
  `MEMORY_BUDGET_EXCEEDED`, `WAL_CAPACITY_EXCEEDED`, `SERVER_STARTING`, `SETUP_REQUIRED`, `429 SERVER_AT_CAPACITY` — or a connection that
  never opened, so these two reach your code: retry after `Retry-After` yourself. `setSchedule` and `setRetention` replace the whole value,
  so a repeat changes nothing, and they are re-sent after any transient failure, `WAL_FAILED` included — (**MemExact, next train**) not
  `DISK_FULL`: no `507` is re-sent.
- **A restore that succeeded clears the consistency tokens of the client that ran it**, for every database. A restore
  rewinds the node; a token from before it is ahead of the node, and every read carrying it answers `409 TOKEN_UNSATISFIED` — again and
  again — until it is discarded. A refused restore changes nothing; nor does one whose answer never came (a timeout, a lost connection):
  the server may have gone on and restored, and then the call below is yours to make. A client that did not run the restore (another process did, or
  another client of this process) calls `client.forgetConsistencyTokens()`; a store you share between clients is cleared for all of them.
  A custom `ConsistencyTokenStore` has to implement `forget(database)` (it was optional) and `forgetAll()`: it fails to compile without them. Before this change `AoudaClient` had no
  such call: the remedy was a fresh client, or `forget(database)` on a `MemoryConsistencyTokenStore` you had passed in.
  Studio discards its data clients after a restore it ran.

### Configuration (P16)

```typescript
const config = await client.admin.config.get();
// The patch is nested; a member the server does not have is refused (400 REQUEST_MEMBER_UNKNOWN)
await client.admin.config.patch({
  memory: { maxTotalRamBytes: 4 * 1024 ** 3 },   // also maxHotBytes, maxPageCacheBytes
  logging: { level: 'Warning' },
});
const schema = await client.admin.config.schema();   // { mutableFields, immutableFields }
```

`AdminConfigPatchRequest` is `{ memory?, backup?, logging? }`: `memory` takes `maxTotalRamBytes`, `maxHotBytes` and `maxPageCacheBytes`
(bytes); `backup` takes `cronExpression`, `destination` and `incremental`; `logging` takes `level`. A flat `memoryBudgetMb` or
`loggingLevel` is not a member of the contract (this page used to show them) and the server refuses it.

### Node Info (P16)

```typescript
const node = await client.admin.node.get();
const logs = await client.admin.node.logs({ level: 'Error', limit: 100 });

// Stream logs (SSE)
const stream = client.admin.node.streamLogs({ level: 'Warning' });
for await (const entry of stream) {
  console.log(entry);
}
```

### Capabilities (P16)

```typescript
const caps = await client.admin.capabilities();   // GET /admin/capabilities (StudioControl S01): needs manage on the server
caps.version;            // the server's version
caps.mode;               // 'standalone' | 'clustered'
caps.backupProviders;    // the destination providers the server can use: ['local'], plus 's3' when its provider is registered
caps.features.runtimeConfig === true;   // a feature a server does not know is ABSENT, not false: compare with === true
```

`AdminCapabilities.features` carries `backupManagement`, `runtimeConfig`, `nodeInfo`, `nodeLogs`, `nodeLogStream`, `insertColumnBatch` and
`queryColumnBatch`, each optional, and any feature a newer server adds. (**Freeze-1, next train**) A server no longer sends `clusterLifecycle` or
`capabilityDiscovery` (both were always `true`); read them as absent. `client.admin.capabilities()`
did not exist before this change (this page showed it; the call was not in the SDK).

### Notifications (providers for sign-up and password-reset messages)

`client.admin.notifications` (`NotificationsAdminApi`, exported from the package root with its types) reads and sets the email and SMS
providers behind invitations and one-time codes. Every call needs `manage` on the server.

```typescript
import type { NotificationSettingsResponse, PutEmailProviderRequest } from '@aouda/client';

const settings: NotificationSettingsResponse = await client.admin.notifications.get();   // GET /admin/notifications
settings.email.provider;          // 'sendgrid' | 'capture' | … | null
settings.email.source;            // 'db' (saved here) | 'env' (server configuration) | 'none'
settings.email.apiKeyMasked;      // '****abcd': a key is never returned whole
settings.availableEmailProviders;

const put: PutEmailProviderRequest = { provider: 'sendgrid', fromAddress: 'ops@example.com' };   // omit apiKey to keep the stored key
await client.admin.notifications.putEmail(put);        // PUT /admin/notifications/email
await client.admin.notifications.deleteEmail();        // DELETE …/email: back to the server configuration
await client.admin.notifications.putSms({ provider: 'gatewayapi', sender: 'Aouda' });
await client.admin.notifications.deleteSms();
await client.admin.notifications.testEmail({ to: 'me@example.com' });   // POST …/email/test: sends one message, answers { success, error? }
await client.admin.notifications.testSms({ to: '+46700000000' });
const outbox = await client.admin.notifications.getOutbox({ channel: 'email', limit: 20 });   // the `capture` provider's messages
await client.admin.notifications.clearOutbox();
```

### Declaration: plan, reload, last reload (StudioControl S01)

`client.declaration` reads what the server runs on (`view()`, `export()`; [the declaration](../reference/declaration.md)) and, with
`manage` on the server, reloads it **without a restart**. All of it is on the admin listener.

```typescript
import { RELOAD_OPERATION_TIMEOUT_MS, type CandidateDeclaration } from '@aouda/client';

// What a reload would do: POST /api/admin/reload?dryRun=true. Nothing is written, not an audit row.
const plan = await client.declaration.plan();
plan.outcome;                      // 'clean' | 'changes' | 'errors'
plan.changes?.schema;              // per database: the schema changes the declared file would make
plan.changes?.restartRequired;     // [{ setting, from, to }]: settings a reload cannot apply
plan.findings;                     // the plan's findings (severity, code, stage, location, message, remedy)

// The plan of a declaration you post (a candidate), against this server. It is only ever planned, never applied.
const candidate: CandidateDeclaration = {
  format: 'aouda-candidate/1',
  declaration: { databases: { auth: { kind: 'auth' }, shop: { kind: 'data', authDatabase: 'auth' } } },
  schemaFiles: {},
};
const planned = await client.declaration.plan(candidate);

// Apply the server's own declaration files: POST /api/admin/reload
const done = await client.declaration.reload();
if (!done.valid) {
  // 422 RELOAD_REFUSED: the declaration has an error finding; NOTHING was changed (done.applied is false)
  console.error(done.findings.filter((f) => f.severity === 'error'));
} else if (done.failedStep !== null) {
  // 207 RELOAD_PARTIAL: a step failed. done.completedSteps are applied (done.applied is true), done.failedStep is not.
  // Every step is idempotent: fix the cause and call reload() again.
  console.error(done.failedStep.step, done.failedStep.entry, done.message);
}

const last = await client.declaration.lastReload();   // GET /api/admin/reload: the last reload since the process started, or null
```

`plan()` and `reload()` **return the plan** for `200`, `207` and `422` — the findings are the answer — so read `valid`, `applied` and
`failedStep`, not an exception. Anything else rejects: `409 RELOAD_IN_PROGRESS` (another reload held the call past 120 s; `Retry-After`),
`400`, `403`. The server holds a call up to 120 s while another reload or a restore runs and stops an applying reload at 120 s, so both calls
wait up to `RELOAD_OPERATION_TIMEOUT_MS` (270 s) by default; pass `{ timeout, signal }` as the last argument to change it. A real reload is
never sent a second time after a transient failure (it may have applied; call it again yourself), a dry run is. See
[Reload](../reference/http-api.md#post-apiadminreload) for the answer's every member.

### Background jobs

`client.jobs.list()` (`GET /api/databases/{db}/jobs`) lists the server's background jobs that target the client's database — a column rewrite, a
database drop — and `client.jobs.get(jobId)` reads one that belongs to it.

---

## 12) The surface 1.x keeps (**Freeze-1, next train**)

**The API report is the contract.** `api/aouda-client.api.md`, in the `aouda-client-ts` repository, is the
[API Extractor](https://api-extractor.com/) report of the package's built declarations: every export, with its signature. `npm run ci`
builds the package and fails when its surface differs from the checked-in report, so an export is added, changed or removed only in a commit
that shows it (`npm run api:update` rewrites the report; a reviewer reads the diff). What the report lists is what
[1.x keeps](compatibility.md#sdk-apis-configuration-the-cli-and-mcp); a declaration the report marks `@internal` is not. The constructors of the classes the client builds for you
(`TablesApi`, `SchemaApi`, `AuthClient`, the admin and access APIs, `SourceBuilder`, …) are `@internal`: use the instance the client gives you
(`client.tables`, `source(...)`, `nearest(...)`), never `new`. The package's own helpers that no application calls (the address-space lookup
behind `localNetworkFetch`, the consistency-token comparison, the API-key classifier, the server's frame limits and maintenance bounds) are
not exported. The command the package's `bin` installs (`npx @aouda/client generate …`, `npx @aouda/client schema …`) is a command-line
surface, not part of the report.

**An error code this release does not know is read by its HTTP status.** A later 1.x server may add a code. The SDK's typed errors cover the
codes of its own release; a code it does not know is thrown as the class of its status, with the server's `code`, message and `statusCode`
unchanged:

| Status | Class |
|---|---|
| `400` | `AoudaValidationError` |
| `401` | `AoudaAuthenticationError` |
| `404` | `AoudaNotFoundError` |
| `409` | `AoudaConflictError` |
| `500` and above | `AoudaServerError` |
| any other | `AoudaApiError` |

So `catch (e) { if (e instanceof AoudaNotFoundError) … }` keeps working when a later server names a new not-found code. The `.NET` SDK reads
such a code by its status too, in its own exception types (it has no conflict or server class: a `409` is its
`AoudaRequestException`, a `500` its base `AoudaException`; it has classes for `421` and `504` that this SDK has not).

**One `MfaFactor`.** `client.auth.listFactors()`, a sign-in's `mfaFactors` and `client.access.authDatabase(name).principals.mfa(principal).list()` all return
`MfaFactor` (`id`, `type`, `maskedPhone`, `status`, `createdAt`), as `Aouda.Client.Access.MfaFactor` does in .NET. `PrincipalMfaFactor` is gone.

**A schema document carries a `version`.** `SchemaDocument.version?: 1`: absent reads as `1`, and any other value is refused
`400 SCHEMA_VERSION_UNSUPPORTED` (an `AoudaValidationError`) naming both versions.

**Two helpers for a browser page served from elsewhere.** `localNetworkFetch(input, init?, baseFetch?)` and `installLocalNetworkFetch()` add Chrome's
local-network-access address space to a `fetch` to a loopback or private address (a hosted page calling a server on the visitor's machine);
the second patches the global `fetch` once, and does nothing outside a browser. The client's own requests already go through the first.

**No MCP tools.** Earlier releases exported `createAoudaClusterMcpToolSet` (ten tool definitions for cluster and backup operations). They
are removed (**Freeze-1 FZ6, next train**), with `BulkLoadCoordinator`'s export (no caller could construct one) and the capability flags
`clusterLifecycle` and `capabilityDiscovery`, which the server no longer sends. An MCP surface is not part of this package.

---

## 13) Materialized Queries

(**breaking**) A materialized query is created from a **query spec**: `create(name, spec, options?)` takes the spec
`client.query(...).build()` writes and, as options, the query's `window` and `currency`. The server derives the query's type (Filter,
Aggregate, LatestPerKey, FirstPerKey or TopNPerGroup) from the spec's shape, and a spec it cannot keep current is refused
`QUERY_SHAPE_NOT_MAINTAINABLE` with the `path` of the stage (the `Maintainable` restriction: no join, `having`, `distinct`, `orderBy`,
`offset`, `limit`, `after`, parameter or `now()`). There is no `type`, `sourceTable` or `config`, and `FILTER_OPERATORS`,
`AGGREGATE_FUNCTIONS` and `TIME_BUCKET_FUNCTIONS` are gone. A result's columns are fixed when the query is created.

```typescript
// List materialized queries
const queries = await client.materializedQueries.list();

// Create — a name, then the spec: here a Filter (a where and a select of columns)
await client.materializedQueries.create('filter',
  client.query('orders')
    .where(fx.eq(fx.col('status'), fx.lit('paid')))
    .select(fx.col('id'), fx.col('amount'))
    .build());
```

The request body this sends (golden `mq-filter`; the answer is `204`, or (**MqConverge, next train**) `202 {"status":"building"}` when
the first build outlasts the server's window, `Aouda:MaterializedQueries:CreateAwaitTimeout`: `create()` resolves `"created"` or
`"building"`, and a building query reads `Building` until it publishes or fails):

<!-- golden: mq-filter -->
```json
{
  "name": "filter",
  "spec": {
    "database": "shop",
    "from": {"table": "orders"},
    "where": {
      "type": "call",
      "fn": "eq",
      "args": [{"type": "colRef", "col": "status"}, {"type": "literal", "value": "paid"}]
    },
    "select": [{"expr": {"type": "colRef", "col": "id"}}, {"expr": {"type": "colRef", "col": "amount"}}]
  }
}
```

An aggregate is the same call (golden `mq-aggregate`):

```typescript
await client.materializedQueries.create('aggregate',
  client.query('orders')
    .groupBy(fx.dateTrunc('day', fx.col('placedAt')).as('day'), fx.col('customerId'))
    .aggregate(agg.count().as('n'), agg.sum(fx.col('amount')).as('total'))
    .build());
```

<!-- golden: mq-aggregate -->
```json
{
  "name": "aggregate",
  "spec": {
    "database": "shop",
    "from": {"table": "orders"},
    "group": {
      "by": [
        {
          "expr": {
            "type": "call",
            "fn": "dateTrunc",
            "args": [{"type": "literal", "value": "day"}, {"type": "colRef", "col": "placedAt"}]
          },
          "as": "day"
        },
        {"expr": {"type": "colRef", "col": "customerId"}}
      ],
      "aggregates": [{"fn": "count", "as": "n"}, {"fn": "sum", "arg": {"type": "colRef", "col": "amount"}, "as": "total"}]
    }
  }
}
```

```typescript
// Check status
const status = await client.materializedQueries.status('filter');
// status.state: 0=Building, 1=Ready, 2=Rebuilding, 3=Error
// status.rowCount, status.lastUpdatedUtc, status.errorMessage

// ⚠️ state === Ready means READABLE, not CURRENT. Read these for currency:
//   status.current       — the server's own rule, for a reader starting now
//   status.isStale       — true when the result is readable but not up to date; omitted otherwise
//   status.staleReason   — why, in a sentence; there exactly when isStale is
//   status.currentLagMs  — how long it has BEEN behind, in whole milliseconds; null exactly when isStale
//                          is not true
// A caught-up idle query reports currentLagMs === null forever, not a growing number, so
// null on a Ready query means "current", never "unknown" (one that is Building, Rebuilding or in
// Error says so in state). See reference/http-api.md, "Is this query current?". Polling state alone is how twelve of thirteen queries on one production
// deployment reported Ready while holding 1.7 % of their source (BL-642, 0.1.38).
//
// For "how fresh is it", read status.stalenessMs (server 0.2.0, @aouda/client 0.2.0): the age in
// milliseconds of the oldest change the result does not reflect yet; absent when current.
// currentLagMs is not that number — under a steady insert stream it grows for as long as the
// stream runs, however promptly each commit is applied.

// Query results: the result is a table — read it a page at a time (MemExact, next train: materializedQueries.query is removed)
const page = await client.query('filter').limit(1000).execute();
// page.rows, page.nextCursor; every page: for await (const p of client.query('filter').orderBy(fx.col('id')).pages()) { … }
// results.stats: { rowsScanned, rowsReturned, executionMs }; results.token

// Drop
await client.materializedQueries.drop('filter');

// Refresh (BL-419, 0.1.22): refresh() now resolves the outcome instead of void.
// "complete" (200) only reaches you with await: true; "scheduled" (202) means the rebuild is
// still running — fire-and-forget, or the server's await window elapsed. Either way the rebuild
// is never cancelled. (MqConverge, next train) Every answer carries its token and refreshId: an
// empty success (a 202 as a 200) or a body without either throws AoudaResponseError, from
// refresh() and refreshMany() alike — it is never read as "scheduled".
const answer = await client.materializedQueries.refresh('filter', { await: true });
// answer.status: "complete" | "scheduled"; answer.token: the database's position when the refresh was accepted
// (MqConverge, next train; breaking: refresh() resolved the bare string before); answer.refreshId: this refresh's own id
// (MqConverge, next train), whose outcome is the status's `refreshes` record under it.
// (MqConverge, next train) With await: true the call sends waitMs (default 120000, the server's default window; set it per call)
// and its own deadline is that plus 30 s, so a refresh of 30–120 s answers "scheduled" with its token and id rather than timing out.

// Wait for the token, not for every query to read `current` in one poll (MqConverge, next train): covered for a token
// stays true while no hole opens and no committed bulk load is on its way into the result, however many writes arrive meanwhile,
// and through a later :refresh (MqConverge CT1, next train). A `currency: "rebuild"` query is the exception: each commit to its
// source uncovers it until a rebuild publishes with no commit during it, so give its wait a timeout.
await client.materializedQueries.waitUntilCovered(['filter'], answer.token, { timeoutMs: 5 * 60_000, refreshId: answer.refreshId });
const listed = await client.materializedQueries.list({ atLeast: answer.token });   // each status carries `covered`, and `coveredThrough`

// refreshAndWait() (BL-419, 0.1.22) is the answer to "after a 202, how do I know it's done?"
// — it issues the refresh and, on "scheduled", waits until the query is covered for the refresh's token.
// (MqConverge, next train) It always follows its own refresh's record and token, never the query's state alone: a query
// serving its published result reads Ready while its rebuild is still queued.
const finished = await client.materializedQueries.refreshAndWait('filter', {
  timeoutMs: 5 * 60_000,   // optional caller deadline; default: none
  pollIntervalMs: 2000,    // optional; default 2000, floor 250
});
// Throws if the refresh fails — (MqConverge, next train) by its own record: the answer's refreshId, listed in the status's
// `refreshes` (pending, then complete / failed with its own error / refused). A query refreshed out of Error reads its old error
// beside the record's "pending" until its rebuild starts; that is waited through, and another refresh's record says nothing about
// this one — or if timeoutMs elapses. waitUntilCovered(names, token, { refreshId }) treats Error the same way; both throw
// MaterializedQueryRefreshFailedError (its outcome "failed", "refused" or "error") — a refused refresh did not happen: refresh again.
```

(**breaking**) **A result's rows are read by the body's `columnTypes`**, as a `/query` answer's are by its `types`: `results.rows` hold
the forms of [Values in an answer](#values-in-an-answer) — a `Decimal(p,s)` its string at `s` places, a `Timestamp` and a `Date` their text, `"NaN"` and
`"±Infinity"` as `NaN` and `±Infinity`, an `Int64` / `UInt64` past 2^53 − 1 an exact `bigint`, an array column a typed array, an `Expression` column a `Formula` — and
`results.data` is the body as sent. A cell that is not its column's form (a tick-number `Timestamp`, a decimal at another scale, a decimal as a number) throws an
`AoudaError` naming the column and the row. `results.columnTypes` names `Timestamp`, `Date`, `Expression`, `Decimal(p,s)` and the array columns, and, when a value needs it,
`Int64` / `UInt64` and a non-finite `Double` / `Float32`. `client.query('filter')` reads the same result through `/query`, which answers with `types`. A result's column
list is fixed when the query is created: a source column added later never reaches it, a type change of a carried column is followed (the result is rebuilt; a read answers
`409 MATERIALIZED_QUERY_RESULT_SCHEMA_STALE` until the rebuild publishes, so read again), and a drop of a column the query uses is refused with `COLUMN_DROP_REFERENCED`
(see [Table Operations](#table-operations)).

A result is read through the query builder with the result's name as the source, `client.query('filter')` — `execute()` for a
page, `pages()` for every page. (**MemExact, next train**) `materializedQueries.query(name)`, which read the whole result in one body from a route that
is retired, is removed with `MaterializedQueryExecuteResult` and `MaterializedQueryExecuteOptions` (no alias).

**Windows** (**Horizon, 0.5.0**): `create`'s third argument, its options, takes `window: { keep, column? }` (`MaterializedQueryWindow`), for an aggregate with
a time bucket or a top-N per group grouped by a time column; the result stores only its groups within `keep` of the server's clock, and
a read of an older range is computed from the source. `status()` reports `window` and `horizon` (ISO-8601 UTC). A window over a table
with retention is refused. See [Materialized Queries](../guides/materialized.md).

```typescript
await client.materializedQueries.create('candles_1m',
  client.query('trades')
    .groupBy(fx.col('Ticker'), fx.dateTrunc('minute', fx.col('Ts')).as('Minute'))
    .aggregate(agg.count().as('n'))
    .build(),
  { window: { keep: '7d' } });
const candles = await client.materializedQueries.status('candles_1m');
candles.window;  // { keep: '7d' }
candles.horizon; // groups before it are computed from the source on read
```

**Refresh several at once** (`POST …/materialized-queries:refresh`, **StudioControl S01**): queries over one source table are rebuilt from a
**single traversal** of it, so use `refreshMany` rather than `refresh` once per query. Select **exactly one of** a source table and a
list of names; both, neither and `staleOnly` without `sourceTable` throw before a request (the server refuses them with `400`).

```typescript
// Every query over EquityTrade that a `postLoadMqBehavior: "skip"` load left stale, waiting up to the server's window (120 s)
const done = await client.materializedQueries.refreshMany({ sourceTable: 'EquityTrade', staleOnly: true }, { await: true });
done.status;         // 'complete' (200: the wait finished) | 'scheduled' (202: still running; a 202 never cancels the rebuild)
done.sourceGroups;   // source tables traversed: results.length / sourceGroups is what the pooled call saved
done.token;          // (MqConverge, next train) wait for it, following this refresh's own records:
                     //   waitUntilCovered(done.results.map((r) => r.name), done.token!, { refreshId: done.refreshId })
                     // with await: true the call sends waitMs (default 120000) and waits that plus 30 s for the answer
for (const r of done.results) {
  // r.state is the raw MaterializedQueryState (0 Building, 1 Ready, 2 Rebuilding, 3 Error); r.error says why a query is not Ready
  if (r.error !== undefined) console.error(r.name, r.error);
}

await client.materializedQueries.refreshMany({ names: ['EquityTradeOhlc1H', 'EquityTradeOhlc1M'] });   // an unknown name is a 404
```

A per-query failure is in `results`, not an exception: the call succeeds. With `await: true` the call waits past the client's 30 s default
(150 s); pass `{ timeout, signal }` to change it.

**Do not** call `refresh()` for a table you just bulk-loaded with the default
`postLoadMqBehavior: "auto"` — the engine brings those queries current after the commit, in the background, with the
table's pass over the load's segments (**WorkloadCore S10, 0.3.0**; before, it accumulated them during the load).
The bulk-load handle can wait on it directly instead (BL-419, 0.1.22):

```typescript
const handle = await client.table('users').bulkLoad(rows);
handle.mqRebuildStatus;                     // snapshot at commit: "pending" | "inProgress" | …
const finalStatus = await handle.waitForMaterializedQueries({ pollIntervalMs: 2000 });
// finalStatus: "completed" | "skipped" | "unknown" (terminal — no live session to report from)
// Throws if the rebuild status reaches "failed".
```

(**WorkloadCore S09, 0.3.0**) `:commit` itself can wait, bounded, for the load's queries to be current — (**LoadSpeed M.2, 0.4.0**) only when `mqWaitMs` asks it to — and the handle says how that ended:

```typescript
const loaded = await client.table('users').bulkLoad(rows, { mqWaitMs: 10_000 }); // server default 0 = no wait (0.4.0; 30000 in 0.3.0)
loaded.mqStatus;        // "current" | "behind" | "skipped" | "none"; "unknown" from an older server
loaded.mqFrontierToken; // the lowest frontier among the load's queries, as a consistency token (absent: no query)
loaded.mqWaitedMs;      // how long :commit waited for them
```

The load is durable whatever `mqStatus` says; `"behind"` means the queries' maintenance is still running. To read
them current, read with `loaded.token`, which waits for them.

(**Horizon, 0.5.0**) `handle.expiredRows` counts the rows a load into a table with [retention](../guides/retention.md) left out —
below the horizon, or with a null time — never written and not in `rowsLoaded` (0 without retention). Such a table is loaded one
segment per time slice; see [Bulk Load](../guides/bulk-load.md#loading-a-table-with-retention).

See also: [Bulk Load: don't hand-refresh](../guides/bulk-load.md#available-now).

---

## 13a) Formula tables (**ADR 0072, 0.14.0**)

A table may declare an `Expression` column ([Formulas](../guides/formulas.md)): it holds a formula and **drives** one value column of the
same table. A row whose formula is `null` is an *input*, written like any row; a row with a formula is computed by the server, which keeps
its value current whenever an input it reads changes and refuses a hand-written value there. There is no model object: creating the table,
writing inputs and formulas, reading, waiting on a token and subscribing are the table calls. A whole model, step by step:
[Build a live financial model](../guides/financial-model.md).

```typescript
import { AoudaConflictError, Formula, FormulaConflictError, fx } from "@aouda/client";

// An ordinary table with one extra column: "formula" is an Expression column that drives "value".
await client.tables.createTable({
  database,
  name: "pnl",
  columns: [
    { name: "Field", type: "String", primaryKeyOrder: 1 },
    { name: "Period", type: "Int64", primaryKeyOrder: 2 },
    { name: "value", type: "Decimal", precision: 18, scale: 2, isNullable: true },
    { name: "formula", type: "Expression", drives: "value" },
  ],
});

// A row with no formula is an input. A key column a reference leaves out (Period) is the formula row's own,
// so the same formula serves every period.
const revenue = fx.cellHere("value", { Field: "Revenue" });
const cost = fx.cellHere("value", { Field: "Cost" });
const profit = fx.sub(revenue, cost);
await client.table("pnl").insertMany([
  { Field: "Revenue", Period: 2026, value: 1000 },
  { Field: "Cost", Period: 2026, value: 600 },
  { Field: "Profit", Period: 2026, formula: Formula.from(profit) },
  { Field: "Margin", Period: 2026, formula: Formula.from(fx.round(fx.div(profit, revenue), 2)) },
]);

// A read right after a write waits for the formulas (the client's own token) and answers 409 TOKEN_UNSATISFIED
// if they are still behind: read again.
async function readPeriod(): Promise<Record<string, unknown>[]> {
  for (let attempt = 0; ; attempt++) {
    try {
      return (await client.query("pnl").where(fx.eq(fx.col("Period"), fx.lit(2026))).execute()).rows;
    } catch (e) {
      if (!(e instanceof AoudaConflictError && e.code === "TOKEN_UNSATISFIED") || attempt >= 40) throw e;
      await new Promise((resolve) => setTimeout(resolve, 250));
    }
  }
}

// Zero revenue makes Margin a division by zero: its value is null, and explain says why.
await client.table("pnl").update(fx.eq(fx.col("Field"), fx.lit("Revenue")), { value: 0 });
const why = await client.table("pnl").explain({ Field: "Margin", Period: 2026 }, "value");   // why.reason: "division by zero."

// Only the server writes a formula row's value.
try {
  await client.table("pnl").update(fx.eq(fx.col("Field"), fx.lit("Profit")), { value: 5 });
} catch (e) {
  if (!(e instanceof FormulaConflictError && e.kind === "valueWriteRefused")) throw e;
}
```

- **`fx` builds the formula as the wire node; nothing is evaluated in the client.** `fx.cell(table, column, key)` reads a value of another
  table by its full primary key, `fx.cellHere(column, key)` a value of the formula row's own table, `fx.col(column)` a column of the formula
  row itself. A primary-key column left out of a `key` is the formula row's own. The functions are `fx.add`, `sub`, `mul`, `div`, `min`,
  `max`, `abs`, `eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `if`, `and`, `or`, `not`, `round`, `coalesce`, `concat` and `cast`; a constant is
  `fx.lit(value)`. Arity, a null key part and a bad `cast` type are checked locally; everything else is the server's. A `bigint` is exact at
  any magnitude in a key or a literal.
- **`Formula.from(node)` is the value of an Expression column** in an `insert` or `update` row; `null` makes the row an input again. It goes
  on the wire as its JSON object. A read gives the Expression column back as a `Formula` (`null` for an input row); the type
  `GET …/schema/typescript` generates for it is `Formula | null`. A live subscription's snapshot and change rows (`row`, `prev`) give the
  Expression column as a `Formula` too, `null` for an input row (before it they carried the formula's JSON object);
  `Formula.fromValue(cell)` reads a JSON object, the formula's text or `null` to the same `Formula`. A change message does not name the
  column too (it used to keep the names its snapshot gave, so a subscription that `resumeFrom` resumed, with no
  snapshot, gave the JSON object): each message is read by its own names. An integer literal past 2^53 is exact in both. `formula.equals(other)` compares two by
  structure, property order aside (`1` and `1.0` are one number in JavaScript); `formula.toString()` is its JSON text.
- **The driven column is an ordinary typed column** (**breaking**: a `Decimal(p,s)` is a **`string`** at its scale in a read, `"480.00"` for a `Decimal(18,2)`, never a
  `number` — [Values in an answer](#values-in-an-answer) — and so is a decimal in an `explain` answer, handed on as the server sent it: `"0.00"`, `"-830.00"`). You still write a number or a decimal text. A formula whose value cannot be computed
  leaves the cell `null`, not `0`; `client.table(name).explain(key, column)` returns a `FormulaExplanation` — the row's `kind` and `formula`,
  each reference's resolved key and current value, the `value` computed now or the `reason` it has none, the `storedValue` and the cells
  that read this one (`readBy`) — showing only what the caller may read. A division is typed `Decimal` with scale 6: `fx.round(x, 2)` it to
  put it in a `Decimal(18,2)` column, or the write is refused (`FormulaValidationError`, `invalid`).
- **A read waits for your own writes** (the client's stored token) for the server's default 250 ms. If the formulas are further behind, the
  read answers `409 TOKEN_UNSATISFIED` (`AoudaConflictError`), which is not retried automatically: read again. There is no per-read wait
  option. A replica refuses a token read of a formula table (`FormulaTokenRequiresPrimaryError`, 421): read from the primary.
- **Security is the table's:** a formula may reference only rows its writer may read (`FormulaReferenceNotReadableError`, 403), and a
  formula table's grants and row conditions are an ordinary table's.

**Typed errors.** Each is a subclass of the class the client already throws for its status, so existing handlers keep catching it:

| Code (status) | Error |
|---|---|
| `FORMULA_COLUMN_INVALID`, `FORMULA_INVALID`, `FORMULA_REFERENCE_INVALID`, `FORMULA_REFERENCE_NOT_PRIMARY_KEY`, `FORMULA_CYCLE`, `FORMULA_DEPTH_EXCEEDED`, `FORMULA_LIMIT_EXCEEDED`, `FORMULA_OVERRIDE_INVALID`, `FORMULA_EVALUATE_TOO_LARGE`, `SCENARIO_TABLE_INVALID` (400) | `FormulaValidationError` (an `AoudaValidationError`); `kind` is `columnInvalid`, `invalid`, `referenceInvalid`, `referenceNotPrimaryKey`, `cycle`, `depthExceeded`, `limitExceeded`, `overrideInvalid`, `evaluateTooLarge` or `scenarioTableInvalid`. Nothing was written. |
| `FORMULA_VALUE_WRITE_REFUSED`, `FORMULA_TABLE_REFERENCED`, `SCENARIO_LIVE_LIMIT` (409) | `FormulaConflictError` (an `AoudaConflictError`); `kind` is `valueWriteRefused`, `tableReferenced` or `scenarioLiveLimit` |
| `FORMULA_REFERENCE_NOT_READABLE` (403) | `FormulaReferenceNotReadableError`; `kind` is `referenceNotReadable` |
| `FORMULA_TOKEN_REQUIRES_PRIMARY` (421) | `FormulaTokenRequiresPrimaryError` |
| `FORMULA_NOT_MAINTAINED` (503) | `FormulaNotMaintainedError`: a node whose formula maintainer is not running; **never retried** and never counted toward the circuit breaker. Also what a replica answers to `evaluate` |

`isFormulaError(e)` tests for all five, and `FORMULA_CODES` maps each server code to its status. Errors carry `code` and `statusCode`.

### What-if evaluation {#what-if-evaluation-bl-2063-next-train}

`client.evaluate(…)` answers *what would change if these cells held these values?* and **writes nothing** — no row, no event, no consistency
token moves ([the guide](../guides/formulas.md#what-if-evaluate-without-writing); the route and every field:
[HTTP reference](../reference/http-api.md#evaluate-a-what-if-formula-cells)). It is a call of the client, not of a table: an override may name any
table. On the `pnl` model above:

```typescript
// One draft (the keystroke): every override applies together, against the stored values.
const answer = await client.evaluate(
  [{ table: "pnl", key: { Field: "Revenue", Period: 2026 }, column: "value", value: 1500, basedOn: 1000 }],
);
for (const cell of answer.changed) {          // every formula cell whose value, or reason for none, would change
  console.log(cell.table, cell.key, cell.stored, "->", cell.value, cell.reason);   // Profit "400.00" -> "900.00", Tax "88.00" -> "198.00"
}
for (const o of answer.overrides) {           // one per override, in order
  if (o.stale) console.log(`${o.column} moved under the draft: it was ${o.stored}`);
}

// Two drafts side by side, each changed cell explained as this evaluation computed it.
const both = await client.evaluate({
  sets: [
    { name: "low", overrides: [{ table: "pnl", key: { Field: "Revenue", Period: 2026 }, column: "value", value: 900 }] },
    { name: "typed", overrides: [{ table: "pnl", key: { Field: "Profit", Period: 2026 }, column: "value", value: 500 }] },   // typing over a formula
  ],
  explain: true,
});
const tax = both.sets[1].changed[0];          // Tax "88.00" -> "110.00", with tax.explain.references
```

- **One set or several.** `evaluate(overrides, { explain? })` is one draft and answers a `FormulaEvaluation`; `evaluate({ sets, explain? })` is
  several and answers a `FormulaEvaluationResult` (`{ sets }`, one per set, in order). The types are `FormulaOverride`, `FormulaSet`,
  `FormulaEvaluation`, `FormulaChangedCell`, `FormulaOverrideAnswer`.
- **`value` is required; `null` is a value.** `basedOn` says what the stored value was when the draft began: the answer's `stale` is `true` when the
  stored value is no longer that, `false` when it is, and **absent** when you gave none. `basedOn: null` says it was null; **`undefined` (or leaving
  it out) says nothing**. A set with no override, a table or column with no name and a missing `value` are refused before anything is sent.
- **Values** go as the column holds them, never rounded: a `number` or the decimal's text for a `Decimal` column (`"1500.00"`, as an answer writes
  it; a value with more decimals than the column's scale is refused — `0.1 + 0.2` has too many: `round` it), a `bigint` for an `Int64` past 2^53, a `Date` as its ISO text. **`NaN`
  and `±Infinity` are refused with a `RangeError` before sending** — JSON has no form for them, and they would otherwise go as `null`. An answer's
  `stored`, `value` and keys are written by the cell's type, as `explain` writes them: a decimal is a **string at the
  column's scale** (`"900.00"`, every digit of a `Decimal(38,4)`), so `basedOn: cell.stored` sends back exactly what you read; a scenario's `set`
  and `keep` answers write theirs the same way; `reason` is `null` unless the cell would have no value because something went wrong
  (`"division by zero."`).
- **Always the primary's call.** A replica refuses it (`FormulaNotMaintainedError`, 503, not retried). The client presents its stored
  consistency token like a read, so the call **waits for the formula maintainer** to catch up with your last write (the server's default wait;
  past it `409 TOKEN_UNSATISFIED`, an `AoudaConflictError`: read again). It resends on a transient failure, which is harmless: it writes nothing.
- **Security is the server's.** A changed cell that reads a row the caller may not read comes back `withheld: true` with `null` `stored`, `value`
  and `reason`, whether or not it would change; an override on a row the caller may not read is `FormulaValidationError` with `kind`
  `"overrideInvalid"`, exactly as a missing row is; an override naming a **table** the caller may not read is that table's policy refusal (`403`,
  `AUTH_POLICY_DENIED`), as a read of it is.

### Stored scenarios {#stored-scenarios-bl-2063-next-train}

`client.scenario(table, name)` is a draft the database keeps — the rows of a **scenario table** that carry one scenario's name — with four
methods that map one to one onto the routes ([the guide](../guides/formulas.md#scenarios-a-draft-the-database-keeps); every field:
[HTTP reference](../reference/http-api.md#scenarios-set-evaluate-discard-and-keep)). It is a name, not a connection: nothing is sent until you call
one of them. The scenario table is created with `scenarios: true` and the seven fixed columns (`scenario`, `key`, `table`, `column`, `value`,
`basedOn`, `basedOnKnown`); a table's schema reports `scenarios`:

```typescript
await client.tables.createTable({
  database: "finance", name: "drafts", scenarios: true,
  columns: [
    { name: "scenario", type: "String", primaryKeyOrder: 1 }, { name: "key", type: "String", primaryKeyOrder: 2 },
    { name: "table", type: "String", primaryKeyOrder: 3 }, { name: "column", type: "String", primaryKeyOrder: 4 },
    { name: "value", type: "String" }, { name: "basedOn", type: "String", isNullable: true }, { name: "basedOnKnown", type: "Bool" },
  ],
});

const plan = client.scenario("drafts", "plan");

// set: each override is stored with the stored value, as you read it, recorded as its basedOn (you give none).
const set = await plan.set([
  { table: "pnl", key: { Field: "Revenue", Period: 2026 }, column: "value", value: 1500 },
  { table: "pnl", key: { Field: "Profit", Period: 2026 }, column: "value", value: 700 },   // typing over a formula: set.overrides[1].formulaCell
  { table: "capex", key: { Item: "Pump" }, column: "value", value: 130000 },
]);

// evaluate the stored scenario, with an unsaved edit on top (it wins on the same cell). Nothing is written.
const answer = await plan.evaluate([{ table: "pnl", key: { Field: "Cost", Period: 2026 }, column: "value", value: 640 }]);
for (const o of answer.overrides) if (o.fromScenario && o.stale) console.log(`${o.table}.${o.column} moved under the draft`);
for (const gone of answer.invalid ?? []) console.log(gone.table, gone.key, gone.reason);   // stored overrides that name no cell today

// low and plan side by side: a set that names a scenario.
const both = await client.evaluate({
  sets: [
    { name: "low", scenarioTable: "drafts", scenario: "low" },
    { name: "plan", scenarioTable: "drafts", scenario: "plan" },
  ],
});

// keep: one conditional write per override, as you. NOT ATOMIC: read every answer.
const kept = await plan.keep();
for (const o of kept.overrides) console.log(o.table, o.column, o.outcome, o.formulaRemoved ? "(formula removed)" : "", o.code, o.reason);
for (const gone of kept.invalid) console.log(gone.table, gone.key, "no longer names a cell:", gone.reason);

await client.scenario("drafts", "low").discard();   // deletes that scenario's rows only; answers { rowsDeleted }
```

- **`set(overrides)`** takes overrides **without** `basedOn` (a `RangeError` before anything is sent, `null` and `undefined` included: the server
  records the stored value, so the draft knows what it started from). One call is one write: any refused override writes nothing. Setting a cell
  again re-bases it and replaces its row. It answers a `ScenarioSetResult`: each override with its `basedOn` (`null` is a stored null) and
  `formulaCell`.
- **`evaluate(unsaved?, { explain? })`** is the [what-if](#what-if-evaluation-bl-2063-next-train) of the stored scenario: `fromScenario: true` marks
  the stored overrides, `stale` follows the recorded `basedOn`, `invalid` lists stored overrides that name no cell today (absent when none). A
  `FormulaSet` that names `scenarioTable` **and** `scenario` (both or neither: a `RangeError`) is the several-scenarios form of
  `client.evaluate({ sets })`; a set that names none still holds at least one override.
- **`keep()` is not atomic.** There is no transaction: each override is its own conditional write, answered on its own in a `ScenarioKeepResult` —
  `overrides` (`outcome` `"kept"`, `"stale"` or `"refused"`; `stored`, `written`, `formulaRemoved`, `unconditional`, `code`, `reason`) and
  `invalid`. A `"stale"` or `"refused"` override **stays in the scenario**; others may read figures computed from a partly kept scenario; a Keep that
  fails midway leaves the overrides it kept kept. **Keep again continues** and never writes a value twice. Check the answer: a Keep that resolves
  has not necessarily kept everything. A Keep that **fails after some of its writes landed** is `500 WRITE_APPLIED_RESPONSE_FAILED` (an `AoudaServerError`):
  the earlier writes are applied, it is **not** re-sent for you — call `keep()` again. One that fails before any write is a capacity refusal the SDK re-sends.
- **Writes are never re-sent after an outcome that proves nothing** (a timeout, a connection lost after the request went out, a plain 503): the
  call rejects, and you call it again. That is safe for `keep` and `discard`, by the design above; **not blindly for `set`**: a set that
  landed and is sent again re-bases each override on the value stored *then*, so a change another writer made in between becomes what the draft
  "started from" and Keep would overwrite it. Read the scenario's rows (an ordinary query) to see whether the set landed before setting again. A
  capacity refusal the server did not apply is retried. An evaluation writes nothing and is re-sent on a transient failure as before.
- **Security is the server's:** the scenario is the rows of the table *you* may read, written and deleted under *your* statements; **two callers'
  private drafts with the same scenario name share each cell's row**, so the second caller's `set` of a held cell is `403 AUTH_ROW_DENIED`
  (name private drafts apart); a table that is not a scenario table is `FormulaValidationError` with `kind` `"scenarioTableInvalid"` from
  `set`, `discard` and `keep`, and `"overrideInvalid"` from `evaluate` (the evaluation's refusal of a set).

### Live scenarios {#live-scenarios-bl-2063-next-train}

A **live** scenario table is one whose scenarios the formula maintainer keeps **computed**, in a values table you read and subscribe to like any table
([the guide](../guides/formulas.md#live-scenarios-the-values-table); every wire fact is in the [HTTP reference](../reference/http-api.md#live-scenario-tables)). The handle above is
unchanged — `set`, `evaluate`, `discard`, `keep` — and the SDK adds the declaration, the values table's typed row and one typed refusal. Create the values table first, then declare the scenario
table live with it:

```typescript
import { fx, scenarioValueOf } from "@aouda/client";
import type { ScenarioValueRow } from "@aouda/client";

await client.tables.createTable({
  database: "finance",
  name: "casevalues",
  columns: [
    { name: "scenario", type: "String", primaryKeyOrder: 1 },
    { name: "key", type: "String", primaryKeyOrder: 2 },
    { name: "table", type: "String", primaryKeyOrder: 3 },
    { name: "column", type: "String", primaryKeyOrder: 4 },
    { name: "value", type: "String", isNullable: true },
    { name: "reason", type: "String", isNullable: true },
  ],
});
await client.tables.createTable({
  database: "finance",
  name: "cases",
  scenarios: { live: true, values: "casevalues" },
  columns: [/* the seven columns of a scenario table, as above */],
});

await client.scenario("cases", "low").set([{ table: "pnl", key: { Field: "Revenue", Period: 2026 }, column: "value", value: 900 }]);

// the read carries the client's consistency token from the set, so it waits for the maintainer
const result = await client.query("casevalues").where(fx.eq(fx.col("scenario"), fx.lit("low"))).execute();
for (const row of result.rows as unknown as ScenarioValueRow[]) // only the cells that differ from the stored value
  console.log(row.table, row.column, row.key, scenarioValueOf(row), row.reason);
```

- **`scenarios`** is `ScenariosDeclaration` — `true` (a stored scenario table) or `{ live: true, values }` — on `createTable` and on a table's schema, which reads the object back. A malformed object
  (`live` not `true`, an empty or missing `values`, another member) is a `TypeError` before anything is sent. **`ScenarioValueRow`** is the values table's row: `scenario`, `key` (the cell's key text,
  **opaque**), `table`, `column`, `value` (the cell's value as canonical JSON text, `null` when the value is null in the scenario) and `reason`; `scenarioValueOf(row)` parses `value` with no number changing value
  (a whole number past 2^53 is a `bigint`, a decimal a double rounds — a `Decimal(38,4)` cell — an `ExactJsonNumber` whose `text` has every digit). Subscribe with the table's `subscribe` (a grid on `scenario = "low"`).
- **Only the maintainer writes the values table.** Any other write is `FormulaConflictError` with `kind` `"valueWriteRefused"` (409).
- **A live value is eventual**, as a formula's is: the maintainer computes it after the write. A read that carries the client's token waits (`409 TOKEN_UNSATISFIED` if the wait runs out: read again);
  a replica refuses the token (`FormulaTokenRequiresPrimaryError`); a read without one may be a step behind.
- **A database keeps 16 live scenarios.** A `set` that would open a 17th is `FormulaConflictError` with `kind` `"scenarioLiveLimit"` (409, **never retried**: discard one, or keep the draft in a scenario
  table that is not live). A `set` into a live table is also `FormulaReferenceNotReadableError` (403) when you may not read a row the override's formulas read; it names the override, never the row.
- A discard empties the scenario's values rows (and frees its place under the cap once the maintainer has computed it); a Keep takes out the overrides it kept, and an override it leaves keeps its figures. **`keep()` is still not atomic**. A live table needs a formula table to compute from.

## 14) Columnar Output

For high-performance data processing, bypass row conversion and get the raw columnar payload directly. `select()` takes expressions as rest args (not an array):

```typescript
const columnar = await client.query('events')
  .select(fx.col('timestamp'), fx.col('value'))
  .limit(10000)
  .toColumnar();

// columnar.columns: ['timestamp', 'value']
// columnar.types: ['Timestamp', 'Double']   ← exact wire type names (capitalized)
// columnar.data: [['2026-11-30T15:30:00Z', ...], [...values]]   ← each cell as the server wrote it
// columnar.rowCount: 10000
// columnar.stats: { rowsScanned, rowsReturned, segmentsAccessed, executionMs }
```

`columnar.types` contains the server-declared Aouda type names (`'Int64'`, `'String'`, `'Timestamp'`, `'Double'`, `'Decimal(18,2)'`, etc.), and `columnar.data` the cells as the server wrote them
(**breaking**): a `Timestamp` as its ISO 8601 text in UTC, a `Date` as `yyyy-MM-dd`, a decimal as a string at its scale, a non-finite float as `"NaN"`, `"Infinity"` or `"-Infinity"`, and a 64-bit
integer past 2^53 − 1 as a `bigint`. The ticks of a `Timestamp` are no longer in it. `coerceColumnarValue(value, typeName)` (exported from `@aouda/client`) is the reader a row's
cell goes through: it gives the value of [Values in an answer](#values-in-an-answer) and throws an `AoudaError` for a cell that is not its type's form. `columnarToRows` does it for a whole answer.

### Query responses are column-batch frames (**ColumnarRead S16, 0.3.0**)

A query (`execute()`, `toColumnar()`, `namedQueries.execute()`) asks for the binary
[column-batch frame](../reference/http-api.md#post-apidatabasesdbquery)
(`Accept: application/vnd.aouda.column-batch-v2, application/json;q=0.5`) and reads whatever the server sends by its
`Content-Type`. An older server, or a result a frame cannot carry, answers JSON as before. (**MemExact, next train**) A frame answer is read from the
response's stream **a frame at a time** — each frame read and checked as soon as its bytes have arrived — never read into one buffer first
(`arrayBuffer()`), so a cut or malformed body is refused at the frame it breaks. A platform whose `fetch` gives no body stream (React
Native) reads the page whole. A stream that fails while it is read is a connection error (`AoudaConnectionError`, re-sent under a
`retryPolicy` as before), not a malformed answer.

(**Lead S09, 0.6.0; breaking**) The frames are `ACB2`: the body ends with an **end frame** that carries the row count, the
`stats`, `totalMatches` and `warnings` (they were `X-Aouda-*` headers). A body without one — cut anywhere, between two frames
included — or with a frame out of sequence throws `AoudaResponseError`, never returns fewer rows. A server that fails after the
response started writes the error in the end frame; the client drops the frames before it and throws the `AoudaApiError` that
error's code gets as a JSON body (an `INTERNAL_ERROR` is an `AoudaServerError`). `stats.rowsScanned` of a streamed read is the rows
the server read. This client needs a server that speaks `ACB2`; an `ACB1` frame body (an older server) throws, naming the version. The values are the same either
way (**breaking**): the rows hold the values of [Values in an answer](#values-in-an-answer), whichever body carried them — a decimal a string at its scale, a `Timestamp` the ISO text
to the tick, a `Date` `yyyy-MM-dd`, a non-finite float `NaN` / `±Infinity`, a 64-bit integer past 2^53 − 1 a `bigint`, `Guid` a string. (**LoadSpeed S13, 0.4.0**) A
decimal column of precision 18 or less arrives as the `ScaledDecimal` kind (8) at the column's scale; a `Decimal(p > 18, s)` column and every computed decimal (a `sum`,
an arithmetic result: `Decimal(38,s)`) arrive as `ScaledDecimal128` (kind 10: `scale:u8`, then 16 bytes a row, little-endian two's complement), read to the same text. A frame
carrying the retired 128-bit `Decimal` kind (6) or a kind this client does not know throws, naming the number.

From frames, the columns are held as typed arrays (`result.typedColumns`) and `result.rows` are **views** over them
rather than one object per row. Property access, `Object.keys`, spread, `JSON.stringify`, assignment and `delete` behave
as on a plain object. A view cannot be structured-cloned: pass `{ ...row }` to `structuredClone`, `postMessage` or
IndexedDB.

**An `Int64` past 2^53** (**Lead S15, 0.6.0**). A JavaScript number holds integers exactly up to 9,007,199,254,740,991 (2^53 − 1); a value past it (or below its
negative) rounded as `JSON.parse` rounds it, and a filter on the rounded value names a different key. Now an `Int64` / `UInt64` cell outside that range is an exact **`bigint`**, from a
frame (`get(r)`, `exact(r)`, the row) and from a JSON body alike: the client reads the integer from the body's source text, never through a `double`, so a JSON `rows`, `raw`, `get` and
`toColumnar().data` give the `bigint` too (only a frame's `values` array holds the rounded numbers: read a cell with `get` or `exact`). A subscription names such a column `Int64` /
`UInt64` in `column_types` when a message holds a value past the range, and reads it exactly (in MessagePack mode too). A `bigint` in a request — a `where` or `update` value, a named
query's argument, an inserted value — is sent as its digits:

```typescript
const result = await client.query('events').limit(100).execute();
const key = result.rows[0].id;                         // 9007199254740993n, not 9007199254740992
await client.table('events').delete(fx.eq(fx.col('id'), fx.lit(key)));
```

A `Timestamp` is its text, which keeps every tick, so there is no rounding to a millisecond to guard against any more. `result.typedColumns[i].exact(r)` of a `Timestamp` column read from frames is a `bigint`: the
.NET ticks, to the tick (a tick is 100 ns since 0001-01-01). For an instant after 1970 the millisecond it
falls in is `new Date(Number((ticks - 621355968000000000n) / 10000n))` (divide the `bigint`: a tick count since 1970 of any date after 1998 is past 2^53, and
`Number(…)` of it before dividing can land a millisecond late). The ticks themselves are what to keep when a key must name the row
exactly. A result read as JSON has no `typedColumns`, so no `exact()`; its text names the instant to the tick all the same.

---

## 15) Phase Coverage Matrix

| Phase | Delivered | Key Capability |
|-------|----------|----------------|
| P5 | Core client, query builder, CRUD, schema, type generation CLI | Foundation |
| P6 | Multi-database support | `new AoudaClient({ database: 'db2' })` |
| P10 | WebSocket transport, streaming API | Real-time subscriptions |
| P14 | Server-side count, nested predicates | `agg.count()`, `fx.and` / `fx.or` |
| P15 | All join types (inner/left/right/full/cross, and semi/anti from Query-3), chained joins, multi-column keys | `innerJoin()`, `leftJoin()`, `rightJoin()`, `fullJoin()`, `semiJoin()`, `antiJoin()`, `crossJoin()` |
| P16 H.1 | Aggregate query builder | `agg.sum()`, `agg.min()`, `agg.max()`, `groupBy()`, `aggregate()` |
| P16 H.2 | Extended filter operators | `fx.in()`, `fx.nin()`, `fx.like()`, `fx.isNull()`, `fx.isNotNull()` |
| P16 H.3 | Materialized queries client API | `client.materializedQueries.*` |
| P16 H.4 | Columnar output API | `.toColumnar()` |
| P16 H.5 | Schema seed CLI | `npx @aouda/client schema seed` |
| P16 H.6 | Admin API coverage (cluster, backup, config, node) | `client.admin.cluster.*`, `client.admin.backup.*`, etc. |
| P16 G.1–G.4 | MCP cluster tools + docs | removed, **Freeze-1 FZ6, next train** |
| BL-126b (0.1.6) | `DiffSummary.columnsAltered` field; `UpdateColumnAutoIncrement` schema change type surfaced in diffs | `diff.summary.columnsAltered` |
| Query-3 | One composable query spec: `client.query(...)`, `fx`, `agg`, `source`, `on`, paging by cursor, expression writes, `materializedQueries.create(name, spec)` | `build()`, `execute()`, `pages()`, `subscribe()` |
| Query-3 values and notices | An answer's values exactly as the server writes them on every transport (decimals as strings, `Timestamp` / `Date` as text, `bigint` past 2^53, non-finite floats), `Decimal(38)` frames (kind 10), the `dates` option, and the `truncated`, `loaded` and `ended` notices | `ResultColumn.exact()`, `column.scaledDecimal128`, `onTruncated`, `onLoaded`, `AoudaSubscriptionServerError.path` |
