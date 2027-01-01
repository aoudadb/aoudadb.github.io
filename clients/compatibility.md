---
title: "Compatibility"
nav_order: 4
parent: "Clients"
---

# Compatibility: the 1.x policy, the protocol version and the release matrix

Aouda ships several artifacts from separate repositories, and they do **not** share one version number. This page says what stays
compatible across releases — from 1.0.0 by [the 1.x compatibility policy](#the-1x-compatibility-policy), before it by [one
rule](#the-protocol-version-one-rule) — and which releases went together.

---

## Versioning model

| Artifact | Package / image | Repo | Version scheme |
|----------|-----------------|------|----------------|
| Aouda server | `ghcr.io/aoudadb/aouda-server` (Docker), `Aouda.Server` (binary), the `aouda` CLI | `aouda` | Release train; from 1.0.0, `MAJOR.MINOR.PATCH` as [the policy](#what-each-release-may-change) defines them |
| TypeScript client | `@aouda/client` (npm) | `aouda-client-ts` | SemVer |
| .NET client | `Aouda.Client` (NuGet), with `Aouda.Abstractions`, `Aouda.Embedded`, `Aouda.Testing` | `aouda` | SemVer |
| Studio | `ghcr.io/aoudadb/aouda-studio` (Docker, private — `aouda/studio` was never published), hosted app | `aouda-studio` | App version |

**Release order** when APIs change: server → SDKs → Studio → docs. From 1.0.0 that is also the upgrade order: a newer server serves older
clients, not the other way round.

**Platforms**. The supported platform is **Linux** — the server image is `linux/amd64` + `linux/arm64`, the archives `linux-x64` and `linux-arm64` — and the Windows archives are built but **not supported for production** ([Deployment](../deployment/index.md#supported-platform)). The SDKs run wherever their runtime does: `@aouda/client` on Node and browsers, `Aouda.Client` on .NET 10; the statement is about where a server runs.

**.NET target.** The server and the .NET packages (`Aouda.Client`, `Aouda.Abstractions`, `Aouda.Embedded`,
`Aouda.Testing`) target **`net10.0`** (**BL-739, 0.2.0**); every earlier release targets `net8.0`. A NuGet
package built for `net10.0` does not restore into a `net8.0` project, so an application on .NET 8 stays on the last
`net8.0` release of those packages until it retargets. The TypeScript client is unaffected.

---

## The 1.x compatibility policy

(**Freeze-1, next train**.) **It starts at 1.0.0.** Until then every release is a clean cut and [the one
rule](#the-protocol-version-one-rule) below holds. Release candidates (`1.0.0-rc.N`) carry the formats and contracts 1.0.0 intends to ship,
but they are not covered: a defect found in an rc may still change a format, and the next rc's notes then say what an rc's data directory,
backup or client gets.

**An upgrade within 1.x is in place.** A newer 1.x server opens an older 1.x data directory and restores an older 1.x backup, with no
`aouda dump` and `aouda load`. It serves every client protocol version from 1.0's up, so you upgrade the server first and the SDKs, the
CLI and Studio when you choose. A replica set moves to the next minor one member at a time. A 1.x dump loads into any later 1.x. A patch
release changes nothing you depend on, and nothing is removed before 2.0.

### What each release may change

| Release | What it may change |
|---|---|
| **Patch** `1.x.y` | Fixes only. No data format, protocol version, public SDK API, documented configuration key, CLI exit code or `--json` shape moves. You can go back to an earlier patch of the same minor |
| **Minor** `1.x` | Additions, and format or protocol version moves that a newer build reads in place (below). Its notes say each move, and whether a replica set can be rolled |
| **Major** `2.0` | The only release that removes a route, member, configuration key, API, protocol version or reader of an older format |

### Your data: the directory, backups and dumps

- **A newer 1.x build opens a data directory an older 1.x build wrote.** Either nothing it reads changed meaning, or it performs an
  upgrade step itself at open and logs one line naming the old and new format version. `Aouda.Embedded` opens a directory the same way.
- **A backup** taken by a 1.x build restores into a build of the same minor or any later 1.x, point-in-time restore included.
- **A dump** written by any 1.x `aouda dump` loads with any later 1.x `aouda load` ([Dump and load](../guides/dump-load.md)).
- **An older build never opens a newer directory**, backup or dump. It refuses it by version — `DATA_DIRECTORY_FORMAT_REFUSED:
  found=<n> expected=<m> path=<p>` ([Upgrading](../guides/upgrading.md#detecting-a-refusal-data_directory_format_refused)) — and never reads it in
  part. Going back to an earlier minor is not supported: take a [backup](../guides/backup.md) before a minor upgrade.

### Clients: the protocol window

- **A 1.x server serves every client protocol version from 1.0's up** — `6`, if no later rc moves it — and answers each **in that
  version's shapes**: its bodies, its realtime messages, its value forms and its frame kinds. An SDK, a CLI or a Studio of an older 1.x
  release keeps working against a newer server.
- **What a newer version adds reaches you anyway.** A route, a request member or a query feature added later is served to a request that
  names an older version too; only an existing answer's shape is held to the version you name.
- **Frames.** A column kind, element kind, flag or frame kind outside 1.0's set is sent only to a request naming a version that defines
  it; to an older one the column is answered as JSON, or refused `406` naming the column on the table export ([HTTP API: after
  1.0](../reference/http-api.md)).
- **No version named** (no `X-Aouda-Protocol-Version`, a realtime `auth` without `protocol_version`: `curl`, a probe, a script) is
  answered **as 1.0's version**. A script written against 1.0 keeps working; name a version to read a later shape.
- **A newer client against an older server is refused**, as today: `400 PROTOCOL_VERSION_UNSUPPORTED` (or the realtime `auth_error`),
  and both SDKs end on it. So upgrade the **server first**.
- **Error codes.** A code's meaning and HTTP status never change within 1.x, and a removed code's name is never reused. A minor may add a
  code: handle a code you do not know by its HTTP status class. Message, `details` and `remedy` **text** may change in any release.

### Replica sets: one member at a time

From 1.0.0 every member names a version range on each replication port (already in this train: [Replication](../guides/replication.md#one-build-on-every-member)).

- **A set moves from a 1.x release to the next minor, or any of its patches, one member at a time**, serving throughout. Each release's
  ranges include the previous minor's versions.
- **While two versions run, the set works at the highest version every member speaks**: no member writes what another cannot read, and
  a feature that needs the newer version is refused by name until every member runs it.
- **Across two minors or more**, upgrade minor by minor, or stop the set and upgrade every member at once (each member's directory then
  opens in place). Each release's notes say whether it can be rolled, and in which order.

### SDK APIs, configuration, the CLI and MCP

- **SDKs** follow SemVer within 1.x: a minor adds, nothing public is removed or changed before 2.0. The public API is what each SDK's
  checked-in API baseline lists; a type outside it (an internal one, a reserved query feature not yet built) is not API. In C# the
  baseline is `PublicAPI.Shipped.txt` in `Aouda.Abstractions`, `Aouda.Client`, `Aouda.Client.Extensions.DependencyInjection`,
  `Aouda.Embedded`, `Aouda.Testing` and the `Aouda.Protocol` and `Aouda.Schema.Contract` assemblies they carry; a member it marks
  `[Experimental]` — the embedded engine (`AOUDA0001`), graph's wire types (`AOUDA0002`) — is listed but not promised, while the
  engine types those packages' own members name (`BulkLoadOptions`, `TableSchema`, `ListenerProfile`, …) are promised as listed
  ([API baseline](dotnet.md#api-baseline), **Freeze-1, next train**). A client handles an error code it does not know by its HTTP status.
- **The Aouda .NET packages of one release are used together** (**Freeze-1, next train**): one that depends on another names its exact
  version, so a restore that mixes two releases is refused (`NU1107`). The promise above is about each package's public API, not about
  combining packages of different releases; upgrade them together ([API baseline](dotnet.md#api-baseline)).
- **Configuration**: a key [Defaults reference](../guides/defaults-reference.md) documents keeps its meaning within 1.x. A key whose
  effect a later release removes is still accepted and logged once as inert; it never stops a start. A key the reference does not
  document is not public.
- **The CLI**: exit codes keep their meaning; every `--json` output names its version and only gains members; a later 1.x reads every
  schema-document version from 1.0's up, so a declaration file does not expire at a minor. Commands and options are not removed before 2.0.
- **MCP**: a tool's name, arguments and result shape are kept like a route's; a new tool or an optional argument is an addition.
- **Numbers are never reused**: a type, tag, kind or error code's number or name that ever had a meaning keeps it or is retired for good.
  A reserved feature stays refused by name until it is built.

### What 1.x does not promise

- Going back to an earlier **minor** (a patch, yes).
- A **newer** SDK, CLI or Studio against an **older** server.
- **Graph**: its routes, frames and types are experimental and may change in a minor ([Graph and vectors](../guides/graph-vector.md)).
  So may anything the reference marks experimental.
- **Text** (logs, messages, `remedy`, `--help`), **performance and timings**, **files inside the data directory** read by anything but
  Aouda, **undocumented keys**, internal tables (the `__` prefix) and internal types.
- Rolling a replica set across **two minors or more** in one step.
- Anything **before 1.0.0**.

### From 0.20 to 1.0

Not in place. 1.0 moves every format and protocol once, as its baseline — data-directory format **31**, WAL segment header **5**, stream
protocol **11**, election protocol **3**, client protocol **6** — so a 0.20.x data directory is refused at open, and a 0.20.x SDK, CLI or
replica is refused by protocol version. Dump each database with **0.20.x's** `aouda dump` against the 0.20.x server, start 1.0 on a new,
empty data directory, and load with **1.0's** `aouda load` ([Upgrading](../guides/upgrading.md), [Dump and load](../guides/dump-load.md)).
Move the SDKs and Studio with the server.

---

## The protocol version: one rule

This is the rule **until 1.0.0**. From 1.0.0 a server keeps this one number and serves every version from 1.0's up ([clients: the
protocol window](#clients-the-protocol-window)).

A server speaks **one** protocol version, and so does every SDK release: `3` in 0.18.0, `4` in 0.19.0, `5` in 0.20.0 and 0.20.1, `6` from the next train (**Freeze-1, next train**: the wire moved after 0.20.1). It travels in the
`X-Aouda-Protocol-Version` header of every HTTP and long-poll request and in the realtime `auth` message's `protocol_version`, and the
server answers with its own in every response's header and in `auth_ok.protocol.version` ([HTTP API: Protocol
Version](../reference/http-api.md#protocol-version)).

**An SDK and a server of different protocol versions do not talk.** The request is refused — `400 PROTOCOL_VERSION_UNSUPPORTED` on
HTTP, `auth_error` of that code on the socket — and both SDKs end for good on it (`AoudaProtocolVersionException` in C#,
`AoudaProtocolVersionError` in TypeScript): no retry, no reconnect, no fallback to long poll. An SDK also refuses a server whose
`auth_ok` names another version, or none. **There is no window before 1.0.0**: use the SDK release published with the server, and move the server,
the SDKs and Studio's `@aouda/client` pin together. A request that names no version — `curl`, a probe — is served. The `aouda` CLI and the installer name their release's version (`4` in 0.19.0, `5` in 0.20.x, `6` from the next train), so a
CLI talks to a server of its own release: against another, a command prints the server's refusal and exits `1`.

| Release | Protocol version | What a client of another release gets |
|---|---|---|
| Server `0.19.0`, `Aouda.Client` `0.19.0`, `@aouda/client` `0.19.0`, Studio `0.19.0` | `4` | A client of protocol `3` (`0.18.0`) is refused `400 PROTOCOL_VERSION_UNSUPPORTED` on every request. A request that names no version and sends the retired query shape is refused `400 QUERY_FORM_RETIRED` |
| Server `0.18.0`, `Aouda.Client` `0.18.0`, `@aouda/client` `0.18.0` | `3` | — |
| Server `0.17.1` and before | `2` (the header accepted `1`–`2`, and nothing moved it on a wire change) | A new SDK (sends `3`) is refused on every HTTP call `400 UNSUPPORTED_VERSION` ("Supported versions: 1-2"); its socket is ended by the SDK (the old `auth_ok` says `1`) |
| `Aouda.Client` `0.17.1` and before | sends `2` | Against a server of `0.18.0` or later: `400 PROTOCOL_VERSION_UNSUPPORTED` on every data call; a socket opens if nothing else is called (its `auth` names none) |
| `@aouda/client` `0.17.0` and before, Studio `0.16.0` and before | send `1` | The same |

**The query contract is part of protocol 4** (0.19.0). Every read, on every surface, is one query spec, and the values of an answer have one form per type: a decimal is a string at its scale, a `Timestamp` is ISO text in UTC, a `Date` is `yyyy-MM-dd`. An `@aouda/client` or `Aouda.Client` of this train needs a server of this train, and the two go together, as the rule above says:

- A server that has not taken it answers the old forms (a decimal as a number, a `Timestamp` as ticks, a `Date` as a day number). **Both SDKs of this train read the new forms and refuse the old ones by name**,
  instead of rounding or guessing: `@aouda/client` throws an `AoudaError` naming the column and the row (a number in a `Decimal(p,s)` column, a tick count in a `Timestamp`, the bare type name `Decimal`),
  and `Aouda.Client` an `InvalidDataException` naming the column (a tick number in a `Timestamp` column, a number in a `Decimal(p,s)` column). In a subscription the error ends the stream. So an SDK of this
  train and a server that has not taken Query-3 do not read each other's answers: upgrade them together. The forms: [`@aouda/client`](typescript.md#values-in-an-answer) and [`Aouda.Client`](dotnet.md#values-in-an-answer).
- A server of this train sends the notices `truncated` and `loaded`, and `ended` on `horizon` and `range_delete` ([Real-time Streaming](../guides/real-time.md)). An SDK of an earlier train does not know them: it ignores the
  messages, so a subscriber keeps rows a TRUNCATE removed and never sees the rows a bulk load wrote, and after an `ended` notice the server has closed a subscription the SDK thinks is open. Both SDKs of this train handle
  them and subscribe again on `ended`.
- A server of this train refuses the old query body of an older client, and of a request that names no version (`curl`, a probe), `400 QUERY_FORM_RETIRED`, with the `path` of the retired member, what replaces it and protocol 4. `POST …/query/count` answers `404 QUERY_FORM_RETIRED`. A client of protocol 3 never gets that far: its header is refused first.
- The deleted codes and the retired members: [HTTP API](../reference/http-api.md#post-apidatabasesdbquery).

The protocol version moves by one for every release whose wire contract changed since the last, additive or not; every change
between two releases shares that one bump. The server's own build holds it to that: a generated
description of every route, body and realtime message is compared with the one the last release recorded, and a change while the
version is still the released one fails the server's tests — so a wire change cannot ship under an old number. (**Freeze-1, next train**)
Error codes are part of that description: it lists every code the server sends, so a new refusal code moves the version too — an
additive change, which a minor may make (handle a code you do not know by its HTTP status class).

From 1.0.0 the number still moves this way. What changes is that a server keeps answering every older version from 1.0's
([the protocol window](#clients-the-protocol-window)).

---

## Compatibility matrix

History: the matrix below is kept as the record of which releases went together before the protocol version meant something. Its
*Wire protocol* column is the header's number, which stayed `2` across breaking wire changes up to 0.17.1. Update this table when
shipping breaking server, client, or Studio changes.

| Server (approx.) | Wire protocol | `@aouda/client` | `Aouda.Client` (NuGet) | Studio (approx.) | Notes |
|------------------|---------------|-----------------|------------------------|------------------|-------|
| `0.19.0` | `4` | **`0.19.0`** (protocol 4; a client of protocol 3 is refused `400 PROTOCOL_VERSION_UNSUPPORTED`) | **`0.19.0`** — targets **`net10.0`**. Same train as the server | Studio **`0.19.0`** pins `@aouda/client` **`0.19.0`** once it is on npm; an older Studio (pin `0.16.0`, protocol 1) does not talk to this server | **StudioControl.** The wire gains database options after create, table stats, flush, demote, checkpoint, backup jobs, runs and a destination test, and the table policy's seal-threshold and memory-intent members; protocol **3** → **4**. A `0.18.0` SDK and a server of this train do not talk: upgrade the server, both SDKs and Studio together. **Query-3**: one query spec for every read and every write's `where` (`@aouda/client`: `client.query(...)`, `fx`, `agg`, `source`, `on`, `build()` / `execute()` / `pages()`; `Aouda.Client`: `Query.From(…)`, `Ex`, `Agg`, `QueryAsync` / `QueryPagesAsync`), values in one form per type (a decimal a string, read as a `decimal` / `Decimal128` in C# and kept a string in TypeScript; a `Timestamp` / `Date` as text, read as a `DateTime` / `DateOnly` in C#; a 64-bit integer past 2^53 − 1 a `bigint`), `Decimal(38)` (frame kind 10), the notices `truncated`, `loaded` and `ended`, and `@aouda/client`'s `dates` option. An older client's query body is refused `400 QUERY_FORM_RETIRED`. **What-if evaluation**: `POST …/formulas/evaluate`, C# `EvaluateAsync` and TypeScript `client.evaluate` exist from this train in the server and both SDKs; an older server answers `404`, and a server of this train refuses it `503 FORMULA_NOT_MAINTAINED` on a replica. The stored scenarios — C# `client.Scenario(table, name)` and TypeScript `client.scenario(table, name)` with `scenarios: true` on create-table, `SCENARIO_TABLE_INVALID` typed in both — are in the same train; an older server answers the three scenario routes `404` and refuses `scenarios` as an unknown member. **Live scenarios** — C# `ScenariosDeclaration.LiveInto` and `ScenarioValueRow`, TypeScript `scenarios: { live: true, values }`, `ScenarioValueRow` and `scenarioValueOf`, and `SCENARIO_LIVE_LIMIT` typed in both (`ScenarioLiveLimit` / `scenarioLiveLimit`) — are in the same train; an older server refuses the object form of `scenarios`. **Hub-1** (`signup.oidc`, MFA and password reset in both SDKs), **AccessAdmin** (one route set under `/api/auth/{authDatabase}/…` for every auth database; the old admin, session and audit-log routes are gone, not aliased), **Replication-Build-1/2** (consistency token 2, replication stream protocol 9, election protocol 2, mutual TLS) and **Query-2** (`schemaEvolution`) ship in the same train. Data-directory format **28**, backup manifest **6**, WAL segment header **4**: a 0.18.0 directory, backup, SDK and replica do not open or talk — dump with 0.18.0 and load (a database with a materialized or named query in the old form is refused `QUERY_FORM_RETIRED` at load), and upgrade the server, both SDKs and Studio together. Row updated 2026-12-14. |
| `0.18.0` | `3` | **`0.18.0`** (protocol 3; a client of protocol 2 is refused `400 PROTOCOL_VERSION_UNSUPPORTED`) | **`0.18.0`** — targets **`net10.0`**. Same train as the server | Studio pin stayed **`0.16.0`**: no Studio shipped with this train (BL-1996) | **Operability.** Data-directory format **23** (format 22 is in this release and never shipped alone; 0.17.1 is format 21). Backup manifest **5**. WAL segment header **3**. Replication protocol **7**. A 0.17.1 directory, backup, SDK and replica do not open or talk: dump with 0.17.1 and load, and upgrade the server, both SDKs and Studio together. Row added 2026-12-01. |
| `0.17.1` | `2` | **`0.17.0`** (no TS surface this train — `ORDER BY` allowlist only) | **`≥ 0.17.1`** — targets **`net10.0`**. No new client API; NuGet lockstep with the server | Studio pin stays **`0.16.0`** (and `@aouda/client` **`0.17.0`** once that npm train lands) | **`ORDER BY` admits `Byte`, `Bool` and `Float32` (BL-1774)**. No data-directory format bump (stays at **21**). Row added 2026-11-23. |
| `0.17.0` | `2` | **`0.17.0`** (backup admin surface: `show` / `prune` / retention, `remedyText`, one-hour timeout on long backup calls; MCP restore stays exact-only). ⚠️ Needs server **≥ 0.17.0** for backup set fields (`complete` / `members`). `0.16.0` still connects for non-backup routes | **`≥ 0.17.0`** — targets **`net10.0`**. Same backup admin surface (`ShowAsync` / `PruneAsync` / retention, `RemedyText`, `BackupOperationTimeout`, restore-load stamps). ⚠️ Prior NuGet clients are not supported against this server's backup routes | Studio pin stays **`0.16.0`** until the Studio train after npm (point-in-time restore / retention / prune UI still pending) | Correctness-Hardening + Durability-1 + refresh-current rebuild. Data-directory format **21**; backup manifest **4**. New write refusals `507 DISK_FULL` / `503 WAL_FAILED`. Cross a format bump with `aouda dump` / `aouda load`. Row added 2026-11-23. |
| `0.16.0` | `2` | **`0.16.0`** (released with this train, 2026-11-18): one credential (`apiKey` = `aouda_` key or `session`); `whoami()`, `auth.createLimitedKey`, `auth.exchangeOidcToken`, `client.access`, `client.declaration`; typed `remedy` on every refusal; old `mk_` / `serverAuth` / `appAuth` / `userToken` / entitlement / RLS-resolver / table-security surface removed. ⚠️ Needs server **≥ 0.16.0** | **`≥ 0.16.0`** — targets **`net10.0`**. Same train: `AoudaClientOptions.Credential`, `WhoAmIAsync`, `Access` admin client, limited keys, typed `remedy`; `ApiKey` / `UserToken` / `X-User-Token` gone | Studio **`0.16.0`** pins **`@aouda/client` `0.16.0`** (Access + Declaration pages) | **Principals** (ADR 0071 / BL-1464 + BL-1463 S4–S6): one principal kind, one policy language, one `aouda_` key format; declared access in `aouda.json`; declaration view/export; data-directory format **19**; replication protocol **6**. Row added 2026-11-18. |
| `0.15.0` | `2` | **`0.15.0`** (released with this train, 2026-11-16): start-window `503 SERVER_STARTING` / `SETUP_REQUIRED` waited by `Retry-After` and kept out of the circuit breaker; `apiKey` trim; connect single-flight (**BL-1449**); abort-listener cleanup (**BL-1450**). ⚠️ Needs server **≥ 0.15.0** for the declaration-file / formula-correctness train it documents against | **`≥ 0.15.0`** — targets **`net10.0`**. Same train: `WaitUntilReadyAsync` / `GetReadinessAsync`, `AoudaServerStartingException`, `Aouda.Client.Extensions.DependencyInjection` (`AddAouda`), `ApiKey` trim | Studio pin moves to **`@aouda/client` `0.15.0`** after npm (this train) | DeclareEC-Hardening: keyed UPDATE race (**BL-1503**), formula bulk-load / freshness (**BL-1488**, **BL-1505**, **BL-1432**), RLS write checks (**BL-1475**, **BL-1476**), vector flush atomicity (**BL-601**); declaration file `/etc/aouda/aouda.json`; table `description` in schema files; Helm `declaration.*` / `extra*`. No data-directory format bump (stays at **18**). Row added 2026-11-16. |
| `0.14.0` | `2` | **`0.14.0`** (released with this train, 2026-11-15): formula tables — `fx` / `Formula` / `table().explain`, typed `Formula*Error`s, `drives` on column types (**ADR 0072**); schema-overlay naming and refuse-unknown overlay members (**BL-1460** / **BL-1471**, breaking for overlays that used the old name or carried dropped members). Removed the unreleased materialized-values model API. ⚠️ Needs server **≥ 0.14.0** for formulas and for the overlay rule | **`≥ 0.14.0`** — targets **`net10.0`**. Same train: `FormulaExpr` / `Formula` / `ExplainAsync` and typed formula exceptions; `Expression` column with `drives` | Studio pin stays **`@aouda/client` `0.13.0`** until a Studio train after npm; formulas have no Studio UI yet | Formula tables (**ADR 0072**); `aouda plan` / `plan --server` / reload (**BL-1463**, **BL-1427**); strict schema reader (**BL-1460**); setup mode / probes (**BL-1462**); configuration exit 78 (**BL-1461**); realtime API-key session revocation (**BL-1001**); MQ build tables vs schema drift (**BL-1468**). No data-directory format bump (stays at **18**). Row added 2026-11-15. |
| `0.12.0` | `2` | **`0.11.0`** still connects and reads everything; **`0.12.0`** (npm, 2026-11-12) adds the TypeScript surfaces (a bounded, coded subscription queue — **BL-1421**; refusal text that names the key kind and option — **BL-1422**). ⚠️ A role that ran a named query or mutation on a table right now needs an `execute` row (**BL-1417**, breaking, server side): an unchanged client sees `403 INSUFFICIENT_PERMISSIONS` or the data-plane `404 NAMED_*_NOT_FOUND` | **`≥ 0.12.0`** — targets **`net10.0`**. Same train: `SubscriptionConsumerQueueCapacity` / `SubscribeOptions.ConsumerQueueCapacity` (**BL-1421**), key-kind hints in the message of every HTTP 401 / 403 (**BL-1422**) | `≥ 0.0.26` (Studio **0.10.0** pins `@aouda/client` **0.10.0**; Studio has no UI for `execute` rows yet) | Data directory format stays **17**: a 0.11.0 directory starts. **Execute grants** on named queries and mutations (**BL-1417**, breaking); `AOUDA_DEV_ADMIN` and `Aouda:Auth:RequireFirstAdmin` (**BL-1423**); one secret-file reader (**BL-1425**); `aouda schema check` (**BL-1419**); `DATA_DIRECTORY_FORMAT_REFUSED` (**BL-1420**); `rejectedApiKeysByTransport` / `rejectedApiKeysByReason` (**BL-1428**, **BL-1430**); a role permission with a non-lone `*` is refused (**BL-1415**). Row added 2026-11-12. |
| `0.8.0` | `2` | **`0.7.0`** (no TS release this train) — partition-key correctness: encoding (catalog format 14), Guid order (footer v5 / `.hot` v3), promote / hot coalesce / merge order, partition-key type-change refusal | **`≥ 0.8.0`** — targets **`net10.0`**. Same partition-key surface as the server | **`0.7.0`** (pin stays **`@aouda/client` 0.7.0**; no Studio UI this train) | ⚠️ **Partition-key train** (catalog format 14). Server / NuGet only. Row added 2026-10-28. |
| `0.7.1` | `2` | **`0.7.0`** (no TS release this train) — a schema-applied table refuses HTTP DDL in every `InferenceMode` (`DECLARATIVE_SCHEMA_DDL_FORBIDDEN`, BL-1177). An older client that still auto-reconciles drops against an apply-managed table now gets `400` / `AoudaSchemaException` instead of a silent column drop | `≥ 0.7.1` — targets **`net10.0`**. Same fail-closed surface; C# default reconcile (`AutoReconcileSchema` + `Unsafe`) keeps throwing `AoudaSchemaException` on declarative tables | **`0.7.0`** (pin stays **`@aouda/client` 0.7.0**; no Studio UI this train) | ⚠️ **Declarative DDL lock in every mode** (before, only `Extend`). Set `AutoReconcileSchema = false` on C# clients that write to apply-managed tables. The 0.7.1 C# default was `Unsafe`. From the 0.9.0 (**BL-1178, 0.9.0**) the C# default is `Safe`, and `Unsafe` is opt-in. Row added 2026-10-27. |
| `0.6.0` | `2` | **`0.6.0`** (released with the server): column-array wire (Lead S12), `ACB2` frames (S09), `ColumnBatch` / `column` factories and `ResultColumn.exact` / `bigint` keys past 2^53 (S14–S15); bulk-load durability `strict`|`os`, validation `strict`|`coerce`, accepted jobs, pipelined commits, currency `current`|`rebuild` on materialized queries. ⚠️ An older client sends row objects / `ACB1` / NDJSON and is refused (`400 ROW_OBJECTS_UNSUPPORTED`, `415 FRAME_VERSION_UNSUPPORTED`) | `≥ 0.6.0` — targets **`net10.0`**. Column-batch factories (S13), frame v2, default retry no longer re-sends an applied write; `WRITE_APPLIED_RESPONSE_FAILED` / `BATCH_PARTIALLY_APPLIED` | **`0.6.0`** (pin **`@aouda/client` 0.6.0**): exact Int64 keys, database durability, bulk-load accepted/lost and currency UI | ⚠️ **0.6.0 does not open a 0.5.0 data directory** where formats moved (materialized-query definition version 3 for `currency`; catalog/sidecar bumps in the Lead train): reload from source where the server refuses the old version. **Lead:** durability / validation / currency (ADR 0066), frame format v2 (ADR 0064), bulk-load commit contract (ADR 0065), ReadyToRun server artefacts. **Known:** BL-1106 wrong answers in 0.4.0/0.5.0 on ColdPreferred / memory pressure are fixed here. Replication is not supported. ⚠️ Server NuGet/archives/image for 0.6.0 were not published (pack NETSDK1094); catch-up is **0.7.0**. Row added 2026-10-25. |
| `0.3.0` | `2` | **`0.3.0`** (released after the server) for `mqWaitMs` / `mqStatus` on bulk load, MQ `current` / `frontierLagBytes`, the admin memory `grants` / `reserve` types and `WRITE_CONFLICT` → `AoudaConflictError`; `0.2.x` still connects, but reads removed admin memory fields as absent and surfaces a `409 WRITE_CONFLICT` as a generic error | `≥ 0.3.0` — targets **`net10.0`** | `≥ 0.0.26` (pin stays `@aouda/client` **0.1.25**) | ⚠️ A 0.2.x data directory is refused at open (this build reads catalog format 6 only), and a 0.2.x **backup** at restore (backup format 3, **BL-840**). ⚠️ **Replication is not supported in this release** (**BL-839**). **WorkloadCore** (ADR 0060): memory is granted from one queue with a held reserve for small writes and sign-ins; materialized-query maintenance runs after the commit (`:commit` waits up to `mqWaitMs`, MQ create under pressure answers `204` with the query behind). Every capacity refusal is `503` + `Retry-After`; a write conflict is `409 WRITE_CONFLICT` (nothing applied); a result over its ceiling is `400 RESULT_TOO_LARGE` (**BL-921**, **BL-881**). Removed `Aouda:Memory` keys are warned at boot. Row added 2026-10-10. |
| `0.2.0` | `2` | `≥ 0.1.25` still works; **`0.2.0`** for insert frames and the `Decimal(p,s)` / `stalenessMs` / `maxCoalesceMs` types. ⚠️ `0.2.0` needs server `≥ 0.2.0` (see Notes) | `≥ 0.2.0` — ⚠️ targets **`net10.0`**; a `net8.0` application stays on `0.1.40` | `≥ 0.0.26` (pin stays `@aouda/client` **0.1.25**) | ⚠️ **BL-739** the server and the .NET packages run on **.NET 10**: install the .NET 10 ASP.NET Core runtime before upgrading a server. **ColumnarCore S13** `Decimal(p,s)` columns (`precision` / `scale`); an older build cannot read a table that has one, so upgrade a primary and its replicas together. **ColumnarCore S06** `POST …/tables/{name}/rows` accepts a column-batch frame (`Accept-Post`, `insertColumnBatch`; HTTP API revision 2.8). **ColumnarMerge S01 / S10** `stalenessMs` on materialized-query status; `maxCoalesceMs`. **BL-729 / BL-734 / BL-735** a null is no longer compared or aggregated as `0`. ⚠️ `@aouda/client` **0.2.0** sends decimal and fractional columns as the `ScaledDecimal` frame kind, which a `0.1.40` server refuses with a `400` on a bulk-load append — move the client with the server. |
| `0.1.40` | `2` | `≥ 0.1.25` (no TS release this train — the TypeScript side of deferred loads and column-batch appends ships in `0.2.0`, which needs server `0.2.0`) | `≥ 0.1.40` | `≥ 0.0.26` (pin stays `@aouda/client` **0.1.25**) | **BatchFirst S08 / S09** deferred bulk loads (`postLoadMqBehavior: "deferred"`, `pendingDeferredJobs`). **IngestAtSpeed S09** column-batch frames on bulk-load `:append` (`acceptedAppendFormats`). **IngestAtSpeed S02** a default bulk load allocates auto-increment ids. **BL-682** admin MFA factor list / delete. **BL-684** a top-N over another query's result no longer keeps rows it has ranked out. Row added 2026-09-30. |
| `0.1.39` | `2` | `≥ 0.1.25` (no TS surface this train) | `≥ 0.1.39` | `≥ 0.0.26` (pin stays `@aouda/client` **0.1.25**) | **BL-661 / BL-662 / BL-663 / BL-664** materialized-query publishes drain under a sustained bulk load. **BL-647** a primary-key read through the query path skips segments that cannot hold the key. **BL-660** the server image runs as `$APP_UID` (uid/gid 1654). Row added 2026-09-30. |
| `0.1.38` | `2` | `≥ 0.1.25` (no TS surface this train — `workingSetTruncated` was never on `MaterializedQueryStatus`; `currentLag` was already typed) | `≥ 0.1.38` | `≥ 0.0.26` (pin stays `@aouda/client` **0.1.25**) | **BL-629** four RID archives and private `ghcr.io/aoudadb/aouda-server` (the Release is draft until published; the image is private). **BL-642** `currentLag` is populated — `state: Ready` is readable, not current. **BL-583** `workingSetTruncated` removed; it was already omitted from every response. **BL-623** a query's state bound is declared. **BL-624** spill outstanding bytes on `GET /api/server/metrics`. **BL-643** upsert accepts the same Timestamp/Date values as insert. |
| `0.1.37` | `2` | `≥ 0.1.23` is the floor (no TS surface *in this train* — named `upsert` is schema JSON; subscribe replace and `DUPLICATE_PRIMARY_KEY` are wire behaviour). ⚠️ **Run `≥ 0.1.25`** — it carries the BL-635 connect fix, released 2026-09-23 outside this train | `≥ 0.1.37` | `≥ 0.0.26` (pin moving to `@aouda/client` **0.1.25**) | **BL-628** hot segments keep nullable `NULL` across restart (the post-0.1.36 auth lockout). **BL-636** insert duplicate PK is `409 DUPLICATE_PRIMARY_KEY`. **BL-637** named mutation `"op": "upsert"`. **BL-638** repeat `subscribe` replaces. **BL-611/622** memory `budgetDerivation` / `headroom`. **BL-616** auth expiry sweep runs. **BL-621** `aouda start` gets Server GC. Segments sealed before 0.1.37 keep type defaults until rewritten (BL-630). **BL-635** (`@aouda/client` 0.1.25, client-only) one WebSocket per client, not one per subscription — pairs with BL-638, which makes the error it fixes unreachable. |
| `0.1.36` | `2` | `≥ 0.1.23` (no TS surface this train) | `≥ 0.1.36` | `≥ 0.0.26` (pin stays `@aouda/client` **0.1.22**) | **BL-620** a materialized-query build's spill is one file; pressure writes the whole working set in a single pass. Spill volume is unchanged (BL-623). |
| `0.1.35` | `2` | `≥ 0.1.23` (no TS surface this train) | `≥ 0.1.35` | `≥ 0.0.26` (pin stays `@aouda/client` **0.1.22**) | **BL-613** a filtered read of a cold segment no longer turns a nullable `NULL` into the type default (the 2026-09-21 Derive lab 401). **BL-615** `ORDER BY … LIMIT` does the same on hot and cold. **BL-614** auth databases pin credential tables; `EnableEmergencyDemotion` no longer reaches those pins. Existing auth databases are not migrated — recreate, or pin tables `HotOnly`. |
| `0.1.34` | `2` | `≥ 0.1.23` (no TS surface this train) | `≥ 0.1.34` | `≥ 0.0.26` (pin stays `@aouda/client` **0.1.22**) | **BL-609** a bulk-load maintenance path no longer creates unused MQ build tables. **BL-610** shipped binaries default to `Warning` (operator `Logging:LogLevel` still wins). **BL-612** no `appsettings` file pins `MaxTotalRamBytes` — host derivation is the only correct default. |
| `0.1.33` | `2` | `≥ 0.1.23` (no TS surface this train — `GET /api/server/memory` fields and MQ `amplification` are additive) | `≥ 0.1.33` | `≥ 0.0.26` (pin stays `@aouda/client` **0.1.22**) | **P53 — nothing enters hot without asking.** A flush writes exactly **one** representation (hot or cold, decided at flush time; `ColdPreferred` always cold). ⚠️ Three named behaviour changes: `ColdPreferred` rows read from disk after flush; an **edge/vector** bulk load writes cold by default (`Aouda:BulkLoad:Temperature`); rows flushed cold under pressure read from disk. `Aouda:Memory:FlushAlwaysHotFirst=true` restores the previous flush. New aggregate hot ceiling across databases (`Aouda:Memory:ProcessHotCeilingEnabled`), inert where the per-database ceilings already sum correctly. A `HotOnly` pin is now a charged reservation, refused on **its own** budget and validated at declaration. Writer pacing ships **off** (`Aouda:Memory:HotPacingEnabled`). `GET /api/server/memory` gains 11 per-database and 5 process fields (all additive; `ErrorCode` values unchanged). **BL-311 / BL-519 / BL-495** crash reattach for materialized-query results. **BL-523** per-class memory admission on by default. **BL-515** PK-less `filter` MQ keeps duplicates. **BL-586** MQ result residency is `Auto`, not a query-type pin. MQ status gains `amplification`. |
| `0.1.32` | `2` | `≥ 0.1.23` (no TS surface this train) | `≥ 0.1.32` | `≥ 0.0.26` (pin stays `@aouda/client` **0.1.22**) | **BL-565** decimal overflow no longer pins hot segments (plain-codec fallback). **BL-566** forced demotion skips a segment already proven unbuildable. **BL-567** a memory refusal names the untracked gap (`ResidentAttributedBytes`). **BL-568** overlapping bulk-load MQ rebuilds coalesce (one in-flight scan per source table). |
| `0.1.31` | `2` | `≥ 0.1.23` (no TS surface this train — batch-writer parity is **BL-543**) | `≥ 0.1.31` (`CreateBatchWriter`) | `≥ 0.0.26` (pin stays `@aouda/client` **0.1.22**) | **P52** — smaller pieces, not a bigger ceiling: ingest-fed MQ builds partition instead of full-table scan (S01); a memory refusal no longer buys a scan (S02); a hard-limited heap paces ingest instead of killing the process (S03). **BL-560** / **BL-415** keyed ingest no longer collapses on cold segments. **BL-529** ordinary update no longer 500s as Duplicate PK. **BL-530** / **BL-563** chained materialized queries. **BL-545** refuse replication on a table that writes no WAL. **BL-552** elastic-share activity term on by default. |
| `0.1.30` | `2` | `≥ 0.1.23` (`MQ_NOT_READY` retryable; pin after npm — published line still `0.1.22`) | `≥ 0.1.30` | `≥ 0.0.26` (pin `@aouda/client` **0.1.23** after npm) | **P51** — a bulk load costs its rows, not its table (BL-517). **P50 S09** bounded `Filter` build (BL-503). **BL-525** freshness: omitted `onExceeded` is `wait` on Primary/Standalone; `MQ_NOT_READY` (409) when a materialized query is not Ready. **BL-521** unsigned/float/decimal predicates. **BL-509** L2 hot-index retirement. |
| `0.1.29` | `2` | `≥ 0.1.22` (no TS surface this train — `workingSetTruncated` is C#/`GET` MQ status only; TS parity is a follow-up) | `≥ 0.1.29` | `≥ 0.0.26` | **P50** — a materialized query result is an ordinary table (one read/write path; `QueryMaterializedAsync` Timestamp arrives as `DateTime`; `UpdateMode.Sync` means never-dropped, not dispatch-thread). **BL-502** opt-in bounded Top-N-per-group (`TopNPartitioningEnabled` default off; `workingSetTruncated`). **BL-508** tombstoned PK re-insert, MFA verify in-place, false ingest 503s. Standalone token mint no longer lags itself. |
| `0.1.28` | `2` | `≥ 0.1.22` (no TS surface — review follow-ups on 0.1.27 durability paths) | `≥ 0.1.28` | `≥ 0.0.26` | **PR #348 review follow-ups** — deletion-mask write failure fails the flush so deleted rows cannot reappear (BL-507); demoted edge tables keep Kind/EdgeConfig in the segment manifest; column-less demoted segments still get a manifest (BL-439 follow-ups). |
| `0.1.27` | `2` | `≥ 0.1.22` (no TS surface for this train — server durability/MQ fixes and aggregate partitioning settings are config/engine; existing clients keep working) | `≥ 0.1.27` | `≥ 0.0.26` | **Durability and MQ correctness** — backup records WAL-root incarnation for PITR (BL-330/438); demoted cold segments write manifests and rebuild correctly (BL-439/506); checkpoint sync staging path fixed (BL-328); flush fails on hot-segment write error and does not advance redo past in-flight writers (BL-504/500); MQ watermark/token/create-race fixes (BL-487/501/498); over-budget aggregate MQ partitioning (BL-477/491). |
| `0.1.26` | `2` | `≥ 0.1.22` (no TS surface for this train — admin memory/CPU fields and named-mutation `{ "value": }` are additive wire; existing clients keep working) | `≥ 0.1.26` | `≥ 0.0.26` | **P49 ResourceGovernance** — work is classified (`Interactive` / `Streaming` / `Ingest` / `Background` / `Maintenance`); background yields to live traffic and expands when quiet; a host with headroom gets a faster Aouda (`resourceMode` `Constrained`/`Balanced`/`Abundant`). `GET /api/server/memory` gains `reservedByClass`, `ceilingCountedByClass`, `cpu` (read `source`), `workInFlight`, `resourceMode` / `headroomRatio`. `HotOnly` tables declare `residency.hotOnlyBackstop` (`RefuseWrites` default). Queries over `Aouda:Query:MaxResultRows` and named-query batches over the class ceiling refuse with typed `503`. **BL-479** — named-mutation `values`/`set` may spell `{ "value": <literal> }`; other object nodes fail apply with `NAMED_MUTATION_VALUE_NODE_INVALID`. |
| `0.1.25` | `2` | `≥ 0.1.22` (no TS surface for this train's server-only work) | `≥ 0.1.25` | `≥ 0.0.26` | **P48 MemoryCeilingHonesty** — the Derive lab OOM-cascade incident: host memory ceiling now reflects real availability (not total RAM) on non-cgroup-bounded hosts; admission also refuses on real CLR heap pressure; a `HeapExhaustionWatchdog` exits a truly heap-dead process so an orchestrator can restart it; new `/api/server/memory` fields, Docker/Helm packaging, [sizing guide](../guides/server-configuration.md). **BL-474** — scan-fed materialized-query rebuild (`:refresh`, restart, schema-change) now accounts its memory honestly instead of risking an OOM, can spill an over-budget accumulator to its shadow table (~3× more groups), and gains a bulk-refresh surface: `POST /api/databases/{db}/materialized-queries:refresh` (`sourceTable`/`staleOnly`/`names`), SDK `RefreshTableAsync`/`RefreshManyAsync`, CLI `--source-table`/`--stale-only`. **BL-470/471/472** and a segment-pin/deletion race (ADR 0047 D-5/D-6) — correctness fixes for a hot segment that could get stuck unable to demote, a cold-merge cohort that could stall forever, and a tier move that could resurrect a duplicate catalog entry after a concurrent merge. |
| `0.1.22` | `1` | `≥ 0.1.21` (MQ wait APIs / `mqRebuildStatus`; `isStale` / `staleReason`) | `≥ 0.1.22` | `≥ 0.0.25` (pin `@aouda/client` **0.1.21**) | **BL-432** derived-column predicate cold/hot scan gap; **BL-424** hot coalesce row tear; **BL-427** MQ queue-drop staleness (`isStale` / `staleReason`; health Degraded); **BL-419** MQ refresh await + client wait APIs, `MaxConnections` default `0`, `RefreshAwaitTimeout` 120s; **P46** single-pass bulk-load MQ materialization; **BL-423** bounded startup/shutdown; WS auth handshake harden. |
| `0.1.21` | `1` | `≥ 0.1.20` (`batchParam` on named-mutation insert) | `≥ 0.1.21` | `≥ 0.0.24` | **BL-416** named-mutation batch insert; **BL-417** user-linked custom API keys; **BL-404/405** bulk-load admission lane + empty-response / append-retry fixes; **BL-411–414** PK scan / hot ALTER gaps. Studio pin stays `@aouda/client` **0.1.19** until the next npm cut. |
| `0.1.20` | `1` | `≥ 0.1.19` (column `id`; `rowCountIsExact`; elastic memory fields) | `≥ 0.1.20` | `≥ 0.0.24` (pin `@aouda/client` **0.1.19** after npm) | **P45 S06–S08** spill/merge + page sizing; **OutOfTheBox-Ingest** elastic shares / single-node profile; **BL-382** column DDL + schema `id`; **BL-378/379** hot validity; **BL-398/395** table data-directory identity; Bool/coalesce/merge fixes. |
| `0.1.19` | `1` | `≥ 0.1.18` | `≥ 0.1.19` | `≥ 0.0.23` | **BL-366** per-database memory governor accounting + richer `GET /api/server/memory`. **BL-373** Timestamp MQ / Date key encoding. **BL-374** catalog `rowCount` + `rowCountIsExact`. **BL-363** idempotent phone MFA enroll. No TS/Studio pin change. |
| `0.1.18` | `1` | `≥ 0.1.18` | `≥ 0.1.18` | `≥ 0.0.23` | **BL-362** auth identity integrity (unique email, id-keyed admin mutations, DELETE revoke+cascade). No TS/Studio pin change. |
| `0.1.16` | `1` | `≥ 0.1.17` (`restore({ backupId, targetTime })`; `pitrEligible`) | `≥ 0.1.16` (`RestoreAsync(RestoreBackupRequest)`) | `≥ 0.0.22` (pin `@aouda/client` **0.1.17**) | **BL-186 complete.** PITR on recovery path; recoverable-window metrics/`db inspect`; PITR over HTTP and both SDKs; final docs. **BL-343** derived-column row-window synthesis. Studio backup UI stays exact-restore-only. |
| `0.1.15` | `1` | `≥ 0.1.16` | `≥ 0.1.15` (C# fluent `In`/`Nin`; BL-319 pilot fixes) | `≥ 0.0.21` | **BL-319** Derive pilot gap close (fluent `In`/`Nin`, omitted `offsetParam` → 0, data-plane named-query 404, App Auth empty-roles). **BL-312** sealed-segment `segment.manifest` in backups. **BL-186** partial: backup WAL position, exact restore WAL/catalog re-base, archive position units + worker wiring, restore divergence handshake (S02–S05, S10). PITR HTTP/SDK not in this train. Studio pin stays `@aouda/client` **0.1.16**. |
| `0.1.10` | `1` | `≥ 0.1.15` (name identity; consistency token store; stream `token`) | `≥ 0.1.10` | `≥ 0.0.20` | BL-188 name-only named queries/mutations (breaking wire); BL-187 `firstPerKey` / `topNPerGroup`; P38 freshness (`AtLeast`, `TOKEN_*` / `FRESHNESS_*`, bulk-load `token`). Studio **0.0.20** pins `@aouda/client` **0.1.15** and drops hash UI. |
| `0.1.6` | `1` | `≥ 0.1.9` (503 `MEMORY_BUDGET_EXCEEDED` / `WAL_CAPACITY_EXCEEDED` retry; additive RSS/WAL/quarantine metrics types) | `≥ 0.1.6` | `≥ 0.0.16` | Bounded durability: process RSS ceiling, bounded WAL, retryable back-pressure, quarantine inspect. Studio pin `@aouda/client` `0.1.9` after that npm version is published. |
| `0.1.5` | `1` | `≥ 0.1.8` (P36 `alterColumn` / `reorderColumns` / `jobs` / typed `SchemaChangeType`) | `≥ 0.1.5` | `≥ 0.0.15` | P36 Column Evolution train: ALTER COLUMN HTTP + clients + Studio schema UI. Studio pin `@aouda/client` `0.1.8`. |
| `0.1.4` | `1` | `≥ 0.1.7` (BL-132 outbox + `acknowledgeDevCapture`; BL-130/131 `identityInsert`) | `≥ 0.1.4` | `≥ 0.0.14` | Patch train: capture notification outbox, identity-insert (row + bulk-load). Studio notifications UI uses outbox via admin HTTP; pin `@aouda/client` `0.1.7`. |
| `0.1.3` | `1` | `≥ 0.1.6` (BL-126 `columnsAltered`; residency filter fields still HTTP-raw) | `≥ 0.1.3` | `≥ 0.0.13` | Patch train: BL-091 residency HTTP, BL-126 autoIncrement toggle, async durable DB drop, partition routing, freeze/abort correctness. |
| `0.1.2` / earlier | `1` | `≥ 0.0.1` (`0.0.3`+ LNA; `0.1.0`+ P17 database catalog) | `≥ 0.1.0` | `≥ 0.0.2` | P17: internal DB filtering + catalog metadata — Studio `0.0.2` pins `@aouda/client` `0.1.0`. Hosted Studio → localhost needs client `≥ 0.0.3`. |

### Reading the matrix

- **Wire protocol** — the `X-Aouda-Protocol-Version` header's number. From 0.18.0 a server and a client of different numbers do not talk ([the one rule](#the-protocol-version-one-rule)); up to 0.17.1 the server accepted `1`–`2` and the number did not move on a wire change.
- **`@aouda/client`** — Minimum npm version for a server generation. Studio may pin a specific patch (see `aouda-studio/package.json`).
- **`Aouda.Client`** — NuGet version for .NET apps and Hub; tracks API parity with the TS client but versions independently.
- **Studio** — Requires a server reachable at runtime; build-time dependency is only `@aouda/client`.

---

## Before 1.0.0

Until 1.0.0 Aouda keeps **no compatibility path** for older files, databases or clients (**0.4.0**): every release is a clean cut.

- Upgrade the server, its replicas, both SDKs and Studio **together** ([the one rule](#the-protocol-version-one-rule)).
- A release that moves the data-directory format refuses an older directory at open, and a replica set runs one build. The data crosses by
  the old release's `aouda dump` against its own server and the new release's `aouda load` ([Upgrading](../guides/upgrading.md)).
- While `@aouda/client` is `0.x`, pin **exact** versions in production (`"0.x.y"`, not `"^0.x.y"`), and regenerate TypeScript schema
  types after a server schema change: `npx @aouda/client generate`.

What changes at 1.0.0 is [the 1.x compatibility policy](#the-1x-compatibility-policy).

---

## Release documentation

| Topic | Location |
|-------|----------|
| **Cross-repo bump procedure (agents)** | Shared docs repo: `Cross-Repo-Release-And-Version-Bump.md` (chain map). **This repo:** [`dev/Release-And-Version-Bump.md`](https://github.com/aoudadb/aoudadb.github.io/blob/main/dev/Release-And-Version-Bump.md). Server: `aouda/docs/dev/Release-And-Version-Bump.md`. |
| npm Changesets + publish | [aouda-client-ts `docs/dev/Release-Process.md`](https://github.com/aouda/aouda-client-ts/blob/main/docs/dev/Release-Process.md) |
| Studio pin + local link | [aouda-studio `docs/dev/Dependency-Policy.md`](https://github.com/aouda/aouda-studio/blob/main/docs/dev/Dependency-Policy.md) |
| TypeScript client API | [TypeScript Client](./typescript.md) |
| .NET client API | [.NET Client](./dotnet.md) |

Dependency bumps are **manual**. Agents follow the cross-repo release doc after each `@aouda/client` publish.
