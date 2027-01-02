---
title: ".NET Client"
nav_order: 2
parent: "Clients"
---

# Aouda .NET Client SDK (`Aouda.Client`)

_Domain: .NET client library for a remote Aouda server_
_Package: `Aouda.Client` on NuGet (targets `net10.0`)_
_Repo: `aouda` (`src/Aouda.Client/`)_

---

## 1) What This Covers

`Aouda.Client` is the official .NET client for an Aouda server. It provides:

- **Queries**: one query spec, built with `Query.From(…)` (shared with `Aouda.Embedded`) and read with `QueryAsync`, `QueryAsync<T>` or `QueryPagesAsync`; table handles over `client.GetTable(name)` (untyped) and `client.GetTable<T>()` (typed) for whole-table reads and writes
- **Inserts**: single rows, lists of rows, typed objects, batched writers, and column batches (**Lead S13, 0.6.0**)
- **Bulk load**: the `:begin` / `:append` / `:commit` protocol behind one call, from rows or from column batches
  (**Lead S13, 0.6.0**), with resume after a failure
- **Schema, materialized queries, named queries and mutations, streaming, backup and admin APIs**
- **Resilience**: retries that never duplicate a write (**Lead S02, 0.6.0**), and a circuit breaker
- **Authentication**: server auth and application auth

For the same API in-process, without a server, use `Aouda.Embedded` (see
[Getting Started](../getting-started/index.md#3-embedded-mode--in-process-database)). Both implement `IAoudaContext`.

---

## 2) Start Here

| I want to... | Go to |
|---|---|
| Install and connect | §3 Install and connect |
| Wait for the server to start; register the client with `AddAouda` | §3a, §3b |
| Query data | §4 Queries |
| Insert rows or objects | §5 Inserts |
| Insert data I already hold as columns | §5 Inserts, §6 Building column batches |
| Load millions of rows | §7 Bulk load |
| Know what is retried after a failure | §8 What the SDK re-sends |
| Subscribe to a table or a named query, and know which listener takes which | §8a Subscriptions |
| Handle errors | §9 Errors |
| Authenticate | [Getting Started: SDK usage](../getting-started/index.md#sdk-usage) |
| See the wire format | [HTTP API reference](../reference/http-api.md) |

---

## 3) Install and connect

```bash
dotnet add package Aouda.Client
```

The package targets **`net10.0`** (from 0.2.0, **BL-739**); a `net8.0` application stays on 0.1.40 until it
retargets. See [SDK Compatibility](./compatibility.md) for which client goes with which server.

```csharp
using Aouda.Client;

// Server URL and database
using var client = new AoudaClient("http://localhost:5433", "myapp");
```

`AoudaClient` has three constructors:

| Constructor | Use it when |
|---|---|
| `new AoudaClient(string serverUrl, string databaseName)` | You need nothing but the address and the database. |
| `new AoudaClient(AoudaClientOptions options)` | You set options: auth, timeouts, retries. The full auth pipeline (a `401` refreshes the token and retries) is available only here. |
| `new AoudaClient(HttpClient httpClient, AoudaClientOptions? options = null)` | You supply the `HttpClient` (a test server, a custom handler). Its `BaseAddress` is used when `ServerUrl` is not set. Auth is a static header on this client: no refresh on `401`. A sign-in sets that header; a load, a load sequence or a batch writer made before a sign-in as another user is refused (`AUTH_SESSION_REPLACED`), as on the other constructors. |

The client is `IDisposable` and `IAsyncDisposable`. Create one per server and database and keep it for the life of the
application.

### Options that matter

| `AoudaClientOptions` property | Default | What it does |
|---|---|---|
| `ServerUrl` | (required) | The server's base URL. |
| `DatabaseName` | (required) | Every data and schema call is scoped to this database. |
| `Timeout` | 30 s | Deadline for one request. Bulk load uses its own, `BulkLoadOptions.RequestTimeout` (§7). |
| `RefreshAwaitTimeout` (**MqConverge, next train**) | 120 s | How long an awaited materialized-query refresh (`RefreshAsync(name, awaitCompletion: true)`, `RefreshManyAsync`, `RefreshTableAsync`, `RefreshAndWaitAsync`) waits on the server. Sent as the request's `waitMs` — the server waits the shorter of it and its own `RefreshAwaitTimeout` — and the call's deadline is this plus 30 s, not `Timeout`. Until this train the client cut an awaited refresh at `Timeout` (30 s) while the server waited 120 s, and threw `AoudaTimeoutException` although the refresh went on. Must be positive. A caller-supplied `HttpClient`'s own `Timeout` caps every call (100 s by default), so with one the window sent is held under that `Timeout` less 30 s (none left: the server answers `Scheduled` at once, with the refresh's id). |
| `RetryPolicy` | `RetryPolicy.Default` (3 retries, exponential backoff; `Aouda.Client.Resilience`) | Retries of transient failures; see §8 for what a write may and may not repeat. `RetryPolicy.None` turns retries off. |
| `CircuitBreakerPolicy` | `CircuitBreakerPolicy.Default` (opens after 5 failures in 30 s) | While open, calls fail at once with `CircuitBreakerOpenException`. `CircuitBreakerPolicy.Disabled` turns it off. |
| `AuthFailurePolicy` (**BL-1386, 0.11.0**) | nothing happens | Opt-in: `FailFast` throws `AoudaAuthenticationFatalException` for a rejected key instead of a failure a caller may retry later; `OnSustained` is called once after `SustainedAfter` (default 3) failures in a row. See [Getting Started](../getting-started/index.md#a-rejected-key-is-not-a-retry-bl-1386-0110). |
| `SubscriptionConsumerQueueCapacity` (**BL-1421, 0.12.0**) | `10_000` | The unread-event bound of every subscription consumer on this client (table and named-query subscribes, typed tables too). Validated `>= 1` when the client is built (`ArgumentOutOfRangeException`-style refusal at construction). `SubscribeOptions.ConsumerQueueCapacity` overrides it for one subscription. See §8a. |
| `AutoCreateSchema` | `false` | Typed inserts create a missing table from the type, `inferred`. The client changes no table otherwise: the `AutoReconcileSchema` and `ReconcilePolicy` options are deleted (a configuration that still names them is ignored). A typed insert or update tells the server the types of the columns the table lacks (the write's `shape`), and the server adds them to an `inferred` or `open` table; a `declarative` table answers `409 SCHEMA_EVOLUTION_FORBIDDEN`. See [Schema § Writes add columns](../guides/schema.md#writes-add-columns). |
| `TreatMissingAsEmpty` | `false` | A query on a missing table returns no rows instead of an error. |
| `MaxResultBytes` (**MemExact, next train**) | `67_108_864` (64 MiB) | The most data bytes a result the client holds **whole** may hold: a table handle's `ToListAsync()` / `ToColumnarAsync()` with no `Limit` (it follows the query's cursor page by page, counts each page's bytes as it arrives and fails `RESULT_TOO_LARGE` past this, naming the bytes and the bound, before it asks the next page — never a silent cut, never a silent buffer), and a subscription's snapshot (handed over as one event: past this the subscription ends `RESULT_TOO_LARGE`). Bytes are counted as a column-batch frame carries them: a fixed-width value its width, a string its UTF-8 length, a null nothing — the same count whether the page arrived as JSON or as frames. `StreamAsync()`, `QueryAsync` and `QueryPagesAsync` hold one page and never reach it. It replaces `MaxResultRows`, a row count that bounded nothing a client could size (removed, no alias). See §4. |
| `ConsistencyTokenStore` | in-memory, per client | Holds the read-your-writes token. Share one store between clients that must see each other's writes. See [Freshness](../guides/freshness.md). |

```csharp
using Aouda.Client;
using Aouda.Client.Auth;

using var client = new AoudaClient(new AoudaClientOptions
{
    ServerUrl = "https://db.example.com",
    DatabaseName = "myapp",
    Credential = AoudaCredential.Key(Environment.GetEnvironmentVariable("AOUDA_KEY")!), // or Session, SignIn, OidcExchange
    Timeout = TimeSpan.FromSeconds(30),
});
```

---

## 3a) Waiting for the server to start (**0.15.0**) {#waiting-for-the-server-to-start}

A service that starts together with its server (a compose stack, a Kubernetes rollout, a wipe-and-start) meets a server that is **up and not ready**: the port is open from the
first moment, and every route except the probes answers `503 SERVER_STARTING` with `Retry-After: 5` until the databases are open, the declared schema files are applied and the keys have
rows. Three things are new for the client.

**What a call does in the start window.** A `503 SERVER_STARTING` (and `503 SETUP_REQUIRED`, a server with nothing declared waiting for its first admin) is now its own exception,
`AoudaServerStartingException` (an `AoudaServiceUnavailableException`; `ErrorCode`, `StatusCode` 503, and `RetryAfter`, which is `null` for `SETUP_REQUIRED`: it sends none). The call waits
the server's `Retry-After` before it tries again (never less than the retry backoff, capped at `RetryPolicy.MaxDelay`, 30 s by default), within `RetryPolicy.MaxRetries` (3 by default). These
answers are **kept out of the circuit breaker and the health counters**, as a capacity refusal already was, and **cannot trip `AuthFailurePolicy.FailFast`**. A write is re-sent after one, because
the middleware answers before any handler ran, so nothing was applied. In 0.14.0 and earlier each such answer was retried on the client's own 100 ms delays and counted toward the breaker (5 in 30 s), so
a start window of a few seconds used up the three retries in under a second and could open the circuit for every other call of the client (`CircuitBreakerOpenException`).

**Three retries are not a wait.** About 15 s of `Retry-After` is all a call spends; a start longer than that ends in `AoudaServerStartingException` for the caller. Wait for the server first:

```csharp
await client.WaitUntilReadyAsync();                              // up to AoudaClient.DefaultReadyTimeout, 60 s
await client.WaitUntilReadyAsync(TimeSpan.FromMinutes(3));       // longer, for a big declared schema
```

| Member | What it is |
|---|---|
| `AoudaClient.DefaultReadyTimeout` | `60 s`: the deadline `WaitUntilReadyAsync` uses when it is given none |
| `Task WaitUntilReadyAsync(TimeSpan? timeout = null, CancellationToken ct = default)` | Polls `GET /ready` until it answers `200` |
| `Task<ReadinessStatus> GetReadinessAsync(CancellationToken ct = default)` | One request to `GET /ready`: the answer whether it is `200` or a `503` with a body. The counterpart of the TypeScript client's `admin.health.ready()` |
| `record ReadinessStatus(bool Ready, IReadOnlyList<ReadinessIssue> Issues)` | |
| `record ReadinessIssue(string Code, string Message, string? Subject, int? Done, int? Total)` | One reason the server is not ready: `Code` (`schema_applying`, `database_pending`, `server_starting`, `configured_key_inactive`, ...: [the list](../reference/http-api.md#get-ready)), `Subject` (the database), `Done` / `Total` (progress) |
| `AoudaNotReadyException : AoudaException` | `ErrorCode` `CLIENT_SERVER_NOT_READY`; `Waited`, `Issues`, `LastFailure`; `InnerException` is the last connection error |

How the wait behaves:

- **It is always bounded.** A zero, negative or `Timeout.InfiniteTimeSpan` deadline is `ArgumentOutOfRangeException`; there is no way to wait without one.
- **"Not yet"** is: connection refused, a DNS failure, an attempt that times out (each attempt is bounded by `AoudaClientOptions.Timeout`), `502` / `503` / `504` / `429` / `408` and any other `5xx`, and a `503` with the list of what is missing.
- **It fails at once** with `AoudaException` (not `AoudaNotReadyException`) on `404`, `401`, `403` and any other `4xx`: that is a wrong URL or a proxy in the way, and waiting cannot change it.
- **Backoff** is 250 ms, doubling to 2 s, raised to a `Retry-After` the server sent, and no sleep passes the deadline.
- **The probe sends no credential** and never touches the circuit breaker, the health counters or `AuthFailurePolicy`: waiting for a server to start is not an authentication failure.
- **When the deadline passes**, the exception message names the server's last step: `The Aouda server http://aouda:5000 was not ready after 60 s (GET /ready); still missing: schema_applying (deposit): Applying the schema file ...: 1 of 2 done.`, or `...; last answer: connection failed: Connection refused.` when the server never answered. `Issues` carries the same, as data.

⚠️ **Gate on `/ready`, never on `/health`.** `/health` answers `200` in every state, including while the server is still starting (**BL-1462, 0.14.0**), so a loop that waits for `/health` passes at once. `WaitUntilReadyAsync` waits for `/ready`.

⚠️ **`AuthFailurePolicy.FailFast` can still trip in one short gap.** `503 SERVER_STARTING` cannot trip it (above). But after the server starts answering requests and **before `/ready` is `200`**, a declared key whose row is not written yet is refused
with `401` (the readiness reason is `configured_key_inactive`), and `FailFast` turns a `401` into `AoudaAuthenticationFatalException`. Call `WaitUntilReadyAsync` before the first authenticated request.

---

### The server's memory accounts (**MemExact, next train**) {#memory-accounts}

```csharp
ServerMemoryAccounts tree = await client.Memory.GetAccountsAsync();   // GET /api/server/memory/accounts
```

`client.Memory.GetAccountsAsync()` returns the server's memory as a tree of accounts: the process's readings, the page pool's root and
every database, owner, grant, lease and consumer below it, each table's declared `residency`, the reserves, the admission queue's
waiters and counters, the three reconciliations and the budget's source — field for field the TypeScript client's
`admin.server.memoryAccounts()`. See [`GET /api/server/memory/accounts`](../reference/http-api.md#get-apiservermemoryaccounts-memexact-next-train).
A table's residency is declared on its policy (`ResidencyPolicy.Hot`, `KeyMap`, `KeyCache`, `WriteBuffer`, `Table`: a
`ResidencyDeclaration` of `Pin`, `Floor`, `Ceiling` and `Priority`); the removed `TargetMemoryBytes` is `Hot.Ceiling`.

## 3b) `AddAouda`: dependency injection and configuration (**0.15.0**) {#add-aouda}

Every service that hand-wrote an options class and the same `Program.cs` block can register the client from configuration:

```bash
dotnet add package Aouda.Client.Extensions.DependencyInjection
```

The package is released with `Aouda.Client` (same version train) and adds two extension methods on `IServiceCollection`, namespace `Microsoft.Extensions.DependencyInjection`:

```csharp
AddAouda(this IServiceCollection services, IConfiguration section,
         Action<AoudaClientOptions>? configure = null, Action<AoudaStartupOptions>? startup = null)
AddAouda(this IServiceCollection services, Action<AoudaClientOptions> configure,
         Action<AoudaStartupOptions>? startup = null)
```

**`appsettings.json`** (the section name is yours; here `Aouda`):

```json
{
  "Aouda": {
    "ServerUrl": "http://aouda:5000",
    "DatabaseName": "deposit",
    "ApiKeyFile": "/run/secrets/deposit_service_key",
    "ApplicationName": "quote-service",
    "Timeout": "00:00:15",
    "FailFastOnAuthFailure": true,
    "WaitUntilReadyOnStart": true,
    "ReadyTimeout": "00:02:00"
  }
}
```

**`Program.cs`** (this exact file compiles against the client and the package, and its `ReadyTimeout` and `ApiKeyFile` were exercised against an unreachable server):

```csharp
using Aouda.Abstractions;
using Aouda.Abstractions.Query;
using Aouda.Client;
using Aouda.Protocol;
using Microsoft.Extensions.DependencyInjection;
using static Aouda.Abstractions.Query.Ex;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddAouda(
    builder.Configuration.GetSection("Aouda"),
    configure: options => options.DefaultReadPreference = ReadPreference.Primary);

builder.Services.AddSingleton<QuoteReader>();

var app = builder.Build();
app.MapGet("/quotes/{ticker}", async (string ticker, QuoteReader reader) => await reader.LastAsync(ticker));
app.Run();

public sealed class QuoteReader(AoudaClient aouda)
{
    public async Task<object?> LastAsync(string ticker)
    {
        var page = await aouda.QueryAsync(Query.From("quotes").Where(Eq(Col("ticker"), Literal(ticker))).Limit(1).Build());
        return page.ToRows().FirstOrDefault();
    }
}
```

**The section binds `AoudaClientSettings`:**

| Key | Type | Default | Meaning |
|---|---|---|---|
| `ServerUrl` | string | none | The server's base URL (required unless `HttpClientFactory` supplies an `HttpClient` with a base address) |
| `DatabaseName` | string | none | The database this client is scoped to (required) |
| `ApiKey` | string | none | A key; surrounding white space is removed. Not together with `ApiKeyFile` |
| `ApiKeyFile` | string | none | A file holding the key (a Docker or Kubernetes secret). Read **when the client is first resolved**, not when `AddAouda` runs, so a secret mounted late is found; leading and trailing white space (a trailing newline above all) is removed. A missing, unreadable or empty file is an `InvalidOperationException` that names the path and never the content |
| `Timeout` | `hh:mm:ss` | the client's 30 s | `AoudaClientOptions.Timeout` |
| `RefreshAwaitTimeout` (**MqConverge, next train**) | `hh:mm:ss` | the client's 120 s | `AoudaClientOptions.RefreshAwaitTimeout` |
| `ApplicationName` | string | none | Sent in the `User-Agent`, so the server's log names this service: `<ApplicationName> (Aouda.Client/<version>)`, and `Aouda.Client/<version>` without it (**Freeze-1, next train**; it was the constant `Aouda.Abstractions/0.1.0`) |
| `AutoCreateSchema` | bool | the client's `false` | `AoudaClientOptions.AutoCreateSchema` |
| `TreatMissingAsEmpty` | bool | the client's `false` | `AoudaClientOptions.TreatMissingAsEmpty` |
| `FailFastOnAuthFailure` | bool | `false` | `true` sets `AuthFailurePolicy.FailFast` (see §3a for the one gap in which it can trip during a start) |

And `AoudaStartupOptions` (set from the same section, or in the `startup` callback, which runs after the section):

| Key | Type | Default | Meaning |
|---|---|---|---|
| `WaitUntilReadyOnStart` | bool | `false` | Registers a hosted service that calls `WaitUntilReadyAsync` when the host starts. A server that is not ready within `ReadyTimeout` **fails the host start** with `AoudaNotReadyException`, whose message names what the server was still missing. Hosted services start in registration order: call `AddAouda` **before** the services that use the client |
| `ReadyTimeout` | `hh:mm:ss` | 60 s (`AoudaClient.DefaultReadyTimeout`) | The deadline of that wait; must be positive |
| `HttpClientFactory` | `Func<IServiceProvider, HttpClient>` (code only) | none | Supplies the `HttpClient` the client sends on, for example from `IHttpClientFactory`. Default: the client builds and owns its own, the only mode that signs in and refreshes a session on a `401` |

What it registers and what it refuses:

- **One client.** `AoudaClient` and `IAoudaClient` resolve to **the same singleton**, built when first resolved and disposed with the container.
- **What a file cannot carry** (retry and circuit-breaker policies, callbacks, `DefaultReadPreference`, a token store) goes in the `configure` callback, which runs after the section is bound.
- **A second `AddAouda` on one container throws** `InvalidOperationException`: a client is scoped to one database, so a service that needs two databases creates the second client by hand.
- **Environment variables** use `__` for a level: `Aouda__ServerUrl`, `Aouda__ApiKeyFile`, `Aouda__ReadyTimeout`. They override `appsettings.json` (checked).
- A `ReadyTimeout` of zero or less is refused when `AddAouda` runs (`ArgumentOutOfRangeException`).

---

## 4) Queries

A read is one request, a **query spec**: the source, the joins, the filter, the groups and aggregates, the outputs, the order and the page
(see [the query reference](../reference/http-api.md#post-apidatabasesdbquery) for every member). `Aouda.Abstractions.Query` builds it in
code, and **the same builder serves `Aouda.Client` and `Aouda.Embedded`**: `Query.From(…)` starts it, `Ex` writes the expressions, `Agg`
the aggregates. The builder is immutable (every call returns a new one), refuses nothing the server would refuse, and `Build()` makes the
spec. `client.QueryAsync(spec)` sends it.

```csharp
using Aouda.Client;
using Aouda.Abstractions.Query;                 // Query, Source, Agg
using static Aouda.Abstractions.Query.Ex;       // Col, Literal, Eq, Gte, And, …

// golden: where-three-valued
var spec = Query.From("customers")
    .Where(Not(Eq(Col("tier"), Literal("gold"))))
    .Select(Col("id"), Col("tier"))
    .OrderBy(Col("id"))
    .Build();                                   // no database: the client sends its own

ClientColumnarResult result = await client.QueryAsync(spec);
List<Dictionary<string, object?>> rows = result.ToRows();   // ids 3 and 5: "silver" — a null tier is unknown, so Bo (2) is not here
```

`QueryAsync` returns one **page** (a `limit` of 1 000 when the spec names none; at most 10 000). `QueryAsync<T>(spec)` maps each row of
the page to a `T` by output name (a property or a constructor parameter, matched without regard to case), and `QueryPagesAsync(spec)`
reads every page, following each page's `NextCursor`. A spec with no `Database` is sent as the client's; a spec that names another
database is refused locally (`DATABASE_NOT_FOUND`, `Path` `/database`), because one route reaches one database.

```csharp
public sealed record RegionRow(long Id, string Name);

IReadOnlyList<RegionRow> regions = await client.QueryAsync<RegionRow>(     // golden: from-default-projection
    Query.From("regions").OrderBy(Col("id")).Build());                     // no select: every column, as stored
```

**A refusal is an `AoudaException`** with the server's `ErrorCode` and a `Path`, the JSON pointer of the member at fault
(`/where/args/1`); when the server found several refusals, the exception carries the first (the wire's `errors` list is not on it). A comparison with a literal `null` is `QUERY_NULL_COMPARISON`: use `IsNull` /
`IsNotNull`. A table that does not exist is `TABLE_NOT_FOUND` (`AoudaNotFoundException`) unless `TreatMissingAsEmpty` is set.

### Filters, joins and aggregates

A filter is an expression, and a comparison is a function: `Eq`, `Ne`, `Gt`, `Gte`, `Lt`, `Lte`, `And`, `Or`, `Not`, `IsNull`,
`IsNotNull`, `In`, `NotIn`, `Like`. A second `Where` is ANDed with the first. `.IgnoringCase()` on an `Eq`, `Ne`, `In`, `NotIn` or `Like`
makes the comparison ignore case. A value the query takes from the caller is a **parameter** (`Param("since")`, bound with `.Param(name, value)`),
never text spliced into the spec.

```csharp
// golden: where-in-ignore-case
var gold = Query.From("customers")
    .Where(In(Col("tier"), Literal("GOLD")).IgnoringCase())
    .Select(Col("id"))
    .OrderBy(Col("id"))
    .Build();                                   // ids 1 and 4
```

A **join** names the joined `Source`, with an alias, and the key pairs: `InnerJoin`, `LeftJoin`, `RightJoin`, `FullJoin`, `SemiJoin`,
`AntiJoin` (each `(source, params JoinKeyPair[] on)`) and `CrossJoin(source)`; `On(left, right)` makes a pair. A column of a joined query
is named by its alias (`Col("name", "r")`); with no `Select` the columns of a joined query are named `<alias>.<column>`.

```csharp
// golden: join-left
var withRegion = Query.From("customers", "c")
    .LeftJoin(Source.Table("regions", "r"), On(Col("regionId", "c"), Col("id", "r")))
    .Select(Col("name", "c"), Col("name", "r").As("region"))
    .OrderBy(Col("id", "c"))
    .Build();                                   // Ada North, Bo South, Cy North, Di null, Ed East
```

**Counts and aggregates** are a `group`: `Aggregate(…)` with `Agg.Count()`, `Agg.Sum(e)`, `Agg.Avg`, `Agg.Min`, `Agg.Max`,
`Agg.CountDistinct`, `Agg.First(e, order…)`, `Agg.Last`, `Agg.Median`, `Agg.Percentile(e, fraction)`, `Agg.PercentileDisc`,
`Agg.Stddev` and `Agg.StddevPop`, each ended with `.As(name)`; `GroupBy(…)` names the keys (`expression.As(name)`), `Having(…)` filters the
groups and `Pick(n, order…)` keeps the first `n` whole rows of each group. There is no separate count call: a count is the `count` aggregate.

```csharp
// golden: group-global-count
var paid = await client.QueryAsync(Query.From("orders")
    .Where(Eq(Col("status"), Literal("paid")))
    .Aggregate(Agg.Count().As("count"))
    .Build());                                  // one row: count = 5

// golden: group-having
var big = Query.From("orders")
    .GroupBy(Col("customerId"))
    .Aggregate(Agg.Count().As("orders"), Agg.Sum(Col("amount")).As("total"))
    .Having(Gt(Col("total"), Literal(100)))
    .OrderBy(Col("total").Desc())
    .Build();                                   // customer 3 (2 orders, 233.25) and customer 1 (2 orders, 200.50)
```

A table handle's `CountAsync()` is the same `count` aggregate over the handle's rows (a typed `GetTable<T>()` handle's `Where` included); a handle with a `Skip` or a `Limit` counts the rows that page reads.

A query over joined, grouped and computed values is still one spec. The volume-weighted average price of the market-data model:

```csharp
// golden: join-aggregate-vwap
var vwap = Query.From("trades", "t")
    .InnerJoin(Source.Table("instruments", "i"), On(Col("instrumentId", "t"), Col("id", "i")))
    .Where(Gte(Col("ts", "t"), Param("since")))
    .GroupBy(Col("sector", "i").As("sector"), DateTrunc("day", Col("ts", "t")).As("day"))
    .Aggregate(Agg.Sum(Mul(Col("price"), Col("qty"))).As("notional"), Agg.Sum(Col("qty")).As("volume"))
    .Select(Col("sector"), Col("day"), Div(Col("notional"), Col("volume")).As("vwap"))
    .OrderBy(Col("day"), Col("sector"))
    .Param("since", DateTime.Parse("2026-11-01T00:00:00Z"))
    .Build();
var answer = await client.QueryAsync(vwap);
```

Other expression functions are `Upper`, `Lower`, `Trim`, `Concat`, `Substring`, `Round`, `RoundTo`, `Cast`, `Least`, `Greatest`, `Abs`,
`If`, `Coalesce`, `Conditional`, `DateTrunc`, `DateBin`, `DatePart`, `DateAdd`, `DateDiff` and `Now`; the arithmetic is `Add`, `Sub`, `Mul`
and `Div`.

### Nearest rows (**Freeze-1, next train**)

`Source.Nearest(table, column, vector, k, alias)` is a source: the `k` rows of `table` nearest to `vector` (a `ReadOnlySpan<float>`)
under the metric the `Float32[]` column declares, with the distance as a `Double` column (`distance`, or `.DistanceAs(name)`;
smaller nearer). Its `.Filter(...)` — and the caller's row conditions — decide the candidates before any distance; a `.Where(...)`
after it filters the `k` rows it answered. `.Exact()` asks for the exact top-`k`; without it the server promises `min(k, candidates)`
candidates with their true distances, not which ones.

```csharp
var spec = Query.From(Source.Nearest("docs", "embedding", queryVector, 10).Filter(Eq(Col("tenant"), Literal("acme"))))
    .Select(Col("id"), Col("title"), Col("distance"))
    .OrderBy(Col("distance"))
    .Build("shop");
```

It joins like any source, on the client and in the embedded engine alike. `.Exact()` and `.DistanceAs()` on a table source throw
`InvalidOperationException`. A column with no `vector` declaration is refused `VECTOR_NOT_DECLARED`
([reference](../reference/http-api.md#nearest-sources)).

### Paging

A page that can be continued carries `NextCursor`, and the next request names it with `After(cursor)`. A spec **can page** when its
`OrderBy` ends in keys that identify one row (the table's primary key, or an output the grouping makes unique); the page is cut at `Limit`
and the next one starts after the last row. `Offset(n)` skips rows and needs an `OrderBy`; it cannot be combined with `After`.

```csharp
// golden: page-after-1, page-after-2
var first = await client.QueryAsync(Query.From("regions")
    .Select(Col("name")).OrderBy(Col("name")).Limit(2).Build());            // East, North — first.NextCursor is set
var second = await client.QueryAsync(Query.From("regions")
    .Select(Col("name")).OrderBy(Col("name")).Limit(2).After(first.NextCursor!).Build());   // South, West — no cursor: the last page

await foreach (var page in client.QueryPagesAsync(Query.From("regions").Select(Col("name")).OrderBy(Col("name")).Limit(2).Build()))
    Console.WriteLine(page.RowCount);           // every page, one request each
```

A page of a spec that cannot page, cut by its `Limit`, carries the warning `QUERY_PAGE_CUT` and no cursor. `Skip` without an `OrderBy`
is refused (`QUERY_STAGE_INVALID`, `Path` `/offset`).

### The table handle

`GetTable(name)` returns a `RemoteTableQuery`, a handle for the rows of one table: `Select`, `OrderBy`, `ThenBy`, `Skip`, `Limit`,
`ToListAsync()`, `FirstOrDefaultAsync()`, `CountAsync()`, the inserts of §5 and the writes of [Writes take an expression](#writes-take-an-expression). It has no filter: to read some of a table's rows, send a spec. A
read **with a `Limit` is one page** of at most that many rows. A read **with no `Limit` returns every row**: the handle follows the cursor
page by page (10 000 rows a page) and holds them all, so it is bounded: (**MemExact, next train**) past `AoudaClientOptions.MaxResultBytes` of data (64 MiB by
default) it fails with `RESULT_TOO_LARGE`, naming the bytes and the bound, rather than cut the answer or buffer without end. To read a result of
any size, **stream it**: `StreamAsync()` (rows as dictionaries) or `StreamAsync<T>()` yields every row once, in order, holding one page, and asks
the server for the next page only when you have taken the last row of the one before. A query with no unique order that does not fit one page
cannot be continued, so both fail `RESULT_TOO_LARGE` too — the stream before it gives any row — naming the fix: an `OrderBy` on a unique key, or
a `Limit`. A server whose `Aouda:Query:MaxResultRows` is below 10 000 refuses the whole read's page (`QUERY_LIMIT_OUT_OF_RANGE`): give it a `Limit`.

```csharp
var everyRegion = await client.GetTable("regions").OrderBy("id").ToListAsync();     // every row, a page at a time, up to MaxResultBytes
await foreach (var row in client.GetTable("trades").OrderBy("id").StreamAsync())     // any size: one page held at a time
    Process(row);
long open = (await client.QueryAsync(Query.From("orders").Where(Eq(Col("status"), Literal("open")))
    .Aggregate(Agg.Count().As("n")).Build())).GetColumn<long>("n")[0];
```

`GetTable<T>()` (table name from the type, or `[AoudaTable("orders")]` from `Aouda.Abstractions.Attributes`) returns an `AoudaTable<T>`: the
same `Select`, `OrderBy`, `Skip`, `Limit`, `ToListAsync`, `CountAsync` with typed results, and a typed `Where(expression)`:

```csharp
List<Order> bigOrders = await client.GetTable<Order>()
    .Where(Gte(Col("Total"), Literal(100m)))
    .Limit(50)
    .ToListAsync();
```

A row type may be a positional record or any type with a single public constructor and no parameterless one: each constructor
parameter is bound to the column of the same name (**BL-1390, 0.11.0**; see [Getting Started](../getting-started/index.md)).

Query results arrive as column-batch frames and are read into typed columns; the values are the ones the JSON answer would
give.

### Values in an answer (**breaking**) {#values-in-an-answer}

`Aouda.Client` reads **every value at its SDK type, by the answer's `types`, on every transport**: a query page (JSON or frames), a named execute, a batch slot, a materialized-query read, a
`returning` row and a [subscription's](#8a-subscriptions-which-listener-takes-which) snapshot and changes (WebSocket JSON, MessagePack and long-poll). The server's forms are in
[HTTP API: Data Types](../reference/http-api.md#data-types).

| Server type | C# value | Notes |
|---|---|---|
| `Int64`, `UInt64` | `long`, `ulong` | exact |
| `Float32`, `Double` | `float`, `double` | the strings `"NaN"`, `"Infinity"` and `"-Infinity"` in a float column are `NaN`, `PositiveInfinity` and `NegativeInfinity` (and nowhere else); a `Float32` is read from the server's shortest text with **one** rounding |
| `Decimal(p,s)` | `decimal` when `p ≤ 28`, **`Decimal128`** when `p ≥ 29` | read from the string the server writes (`"187.5000"`), never through a `double`: a 20-digit decimal is no longer rounded. A decimal `sum` or arithmetic result is `Decimal(38,s)`, so it is a `Decimal128` |
| `Timestamp` | `DateTime`, kind `Utc` | read from the ISO 8601 text with up to seven places, exact to the 100-ns tick; **a tick number is refused** |
| `Date` | `DateOnly` | read from `yyyy-MM-dd`; before, an untyped `Date` cell was a UTC-midnight `DateTime` (a typed `DateTime` or `DateTimeOffset` property still takes it) |
| `Boolean`, `String`, `Guid` | `bool`, `string`, `Guid` | |

A cell that is **not its type's form** (a tick number in a `Timestamp` column, a number in a `Decimal(p,s)` column) is an `InvalidDataException` that names the column.

`Decimal128` (namespace `Aouda.Protocol`) is an exact decimal of up to 38 digits: `Unscaled` (an `Int128`) × 10^−`Scale`, with a scale of 0–18. It compares by value across scales (`1.0` equals
`1.00`), and its `ToString()` writes exactly `Scale` places, which is also what it writes into JSON (`System.Text.Json` serializes it as that string). **Narrowing is exact or it throws**:
`(decimal)value` and a `Decimal128` read into a `decimal` property by `QueryAsync<T>` or `ToObjects<T>` convert only when `System.Decimal` holds the value (at most 2^96 − 1 as an unscaled integer, trailing
zero places dropped); otherwise an `OverflowException` (naming the column when a property read it). It never rounds. `TryToDecimal(out decimal)` is the version that does not throw. Map a wide column to a `Decimal128` property.

```csharp
public sealed record DayVwap(string Sector, DateTime Day, Decimal128 Vwap);   // golden: join-aggregate-vwap — a Decimal(38,6)

IReadOnlyList<DayVwap> rows = await client.QueryAsync<DayVwap>(vwapSpec);   // vwapSpec: that golden's request
// rows[1].Vwap.ToString() == "111.400000". Into a `decimal Vwap` property the same value is exact; a value of 38 digits
// would throw an OverflowException that names the column.
```

### Materialized and named queries

A materialized query is created from a spec: `client.MaterializedQueries.CreateAsync(name, spec, window, currency)`. The server derives the
kind (a filter, an aggregate, the latest or first row per key, the top rows per group) from the spec and refuses a spec it cannot keep
current, `QUERY_SHAPE_NOT_MAINTAINABLE` at `/spec/…`. `window` is a `MaterializedQueryWindow(keep, column)`; `currency` is `"current"`
(the default) or `"rebuild"`. See [Materialized queries](../guides/materialized.md).

(**MqConverge, next train**) **A create may answer before its query is built.** The server builds the query's first result on its own, not
under the request, and waits for it up to its window (`Aouda:MaterializedQueries:CreateAwaitTimeout`, 20 s): `CreateAsync` returns
`MaterializedQueryCreateOutcome.Created` when the query was built in that time (`204`), or `Building` when its build goes on (`202`) — the
query exists and reads `MaterializedQueryState.Building` until it is `Ready`. `CreateAndWaitAsync(name, spec, window, currency, timeout,
pollInterval)` creates and polls until `Ready`, and throws `MaterializedQueryCreateFailedException` if the build ends in `Error`. Cancelling
either call (or its `timeout`) stops the waiting, never the build. `CreateAsync` returned a bare `Task` before, and a create whose build
took longer than the client's 30 s timeout was cut and left in `Error`.

```csharp
// golden: mq-aggregate
var daily = Query.From("orders")
    .GroupBy(DateTrunc("day", Col("placedAt")).As("day"), Col("customerId"))
    .Aggregate(Agg.Count().As("n"), Agg.Sum(Col("amount")).As("total"))
    .Build();
await client.MaterializedQueries.CreateAndWaitAsync("aggregate", daily, timeout: TimeSpan.FromMinutes(10));   // or CreateAsync, below
var rowsOfIt = await client.QueryAsync(Query.From("aggregate").OrderBy(Col("day"), Col("customerId")).Build());   // a result reads as a table
```

(**MqConverge, next train**) **A refresh returns a token; wait for it.** `RefreshAsync(name)` returns a `MaterializedQueryRefreshResult`
(`Outcome`, `Token`; it returned the bare outcome before), and `RefreshTableAsync` / `RefreshManyAsync`'s result carries `Token` and each
entry's `Covered`. `WaitUntilCoveredAsync(names, token)` waits until every named query is covered for the token — `Ready`, no hole, its
`CoveredThrough` at or past it — which, once true, stays true while no hole opens and no committed bulk load into its sources is still
on its way into the result, and through a later `:refresh` of the query (**MqConverge CT1, next train**). A `currency: "rebuild"` query
is the exception: each commit to its source makes it covered for no token until a rebuild publishes with no commit during it, so under
live writes the wait for it ends only once the writers pause (give the wait a timeout). Under live writes wait for the token, not for every
query to read `Current` at once. `ListAsync(atLeast: token)` gives each `MaterializedQueryInfo` its `Covered`.
Covered is not "the rebuild finished": a query that covered the token before the refresh stays covered while its rebuild runs.
(**MqConverge, next train**) So a refresh carries its own id — `MaterializedQueryRefreshResult.RefreshId`,
`MaterializedQueryBulkRefreshResult.RefreshId` — and each query's status lists its recent refreshes by id
(`MaterializedQueryInfo.Refreshes`, `RefreshOf(id)`: `Pending`, then `Complete`, `Failed` with that refresh's own failure, or `Refused`).
Pass the id to `WaitUntilCoveredAsync(names, token, refreshId: …)` and the wait follows **your** refresh: while its record is `Pending`
it goes on (a query refreshed out of `Error` reads its old error until its rebuild starts; a query covered before the refresh is not
finished), `Failed` throws `MaterializedQueryRefreshFailedException` with your refresh's failure at once — whatever other refreshes of the
query are doing — `Refused` throws `AoudaCapacityException`, and once it is `Complete` the query covered for the token returns (an
`Error` then throws: a later refresh failed, and nothing of yours will rebuild it). Without a `refreshId` (a write's token) any `Error`
throws. `RefreshAndWaitAsync(name)` does this for you, on a `200` and a `202` alike: it returns once its own refresh is `Complete` and
the query covered — possibly `Rebuilding` again for a later refresh — and throws its own failure, inside the server's await window or
after it. (**MqConverge, next train**) An awaited refresh waits on the server for `AoudaClientOptions.RefreshAwaitTimeout` (120 s, or the
server's window when that is shorter) and then answers `Complete` or `Scheduled` with its token and id: it is no longer cut at the client's
30 s request timeout. (**MqConverge, next train**) An answer without its `token` or `refreshId` throws — an empty success
`AoudaEmptyResponseException` (a `202` as a `200`), a body without either `AoudaException` naming the field — so `Token` and `RefreshId`
are never null.

```csharp
var refreshed = await client.MaterializedQueries.RefreshTableAsync("FraQuote", staleOnly: true);
await client.MaterializedQueries.WaitUntilCoveredAsync(
    refreshed.Results.Select(r => r.Name).ToList(), refreshed.Token, refreshId: refreshed.RefreshId);
```

A **named query** is declared in the schema (`namedQueries`), not created by a call; the client executes it by name. `ExecuteAsync(name, args, …,
after: cursor)` reads one page and its `NextCursor` names the next; `BatchAsync` runs up to 32 reads in one request, each
`NamedQueryBatchInput(name, args, orderByIndex, crossPartitionAccess, after)` answering a result (with its own `NextCursor`) or an error
slot with `Code`, `Error` and `Path` (a pointer into the batch body). See [Named queries](../guides/named-queries.md).

```csharp
// golden: named-execute-page-1, named-execute-page-2 (pageSize is the declared limit parameter)
var args = new Dictionary<string, object?> { ["cid"] = 1, ["pageSize"] = 1 };
var page1 = await client.NamedQueries.ExecuteAsync("ordersByCustomer", args);                       // order 102; page1.NextCursor
var page2 = await client.NamedQueries.ExecuteAsync("ordersByCustomer", args, after: page1.NextCursor);   // order 101; no cursor

// golden: named-batch
var slots = await client.NamedQueries.BatchAsync(new[]
{
    new NamedQueryBatchInput("ordersByCustomer", new Dictionary<string, object?> { ["cid"] = 3 }),
    new NamedQueryBatchInput("ordersByCustomer", new Dictionary<string, object?> { ["cid"] = 3, ["status"] = "open" }),
});
```

### Writes take an expression

A write names its rows with an expression, **first**: `UpdateAsync(where, set…)` and `DeleteAsync(where, orderBy, limit)`. The expression
is the one a read's `Where` takes (Bool), and a write refuses a comparison with a literal `null` as a read does. A delete's order is a
list of `OrderItem`s (`Col("placedAt").Desc()`) and its limit a number: with them it deletes at most that many rows, in that order, and answers
`HasMore` when rows remain.

```csharp
// golden: write-where
await client.GetTable("orders").DeleteAsync(Eq(Col("status"), Literal("cancelled")));

// golden: write-update-shape (its where)
await client.GetTable("orders").UpdateAsync(Eq(Col("id"), Literal(101L)), new Dictionary<string, object?> { ["status"] = "shipped" });

// a rolling delete: at most 1 000 rows, oldest first
var done = await client.GetTable("orders").DeleteAsync(
    Lt(Col("placedAt"), Literal("2026-11-01T00:00:00Z")), orderBy: [Col("placedAt").Asc()], limit: 1000);
```

On the typed table, `GetTable<T>().Where(expression).UpdateAsync(values)` and `.DeleteAsync()` act on the rows the accumulated filter selects, and are
refused (`InvalidOperationException`) with no filter. An update or a delete on a handle narrowed by `Skip`, an update on one narrowed by
`Limit`, a delete on a handle that carries an `OrderBy` or a `Limit` of its own, and a `TruncateAsync` on a narrowed handle are refused
before anything is sent (`InvalidOperationException`): a delete's order and limit are its arguments, and a truncate carries nothing of the query.

**`BatchAsync`** checks every operation before anything is sent or applied, on both surfaces: an update with a `Limit` or a non-empty `OrderBy`
(they bound a delete), a delete with a `Set` or `SetExpr`, an update with no `Set` / `SetExpr`, a null operation or a null `Where` — each an
`ArgumentException` naming the operation's index. An operation's `Where` is an expression and its `OrderBy` is a list of `OrderItem`s. Each
operation's `Set` (a column the table lacks, a value its column refuses, a `null` for a column that is not nullable) and a delete's `OrderBy`
columns are checked against the table before the first one runs too, embedded and remote. A read refused `409 MQ_RESULT_REPLACED` (a materialized
query's result replaced while the read was starting; nothing was read) is read again under the client's `RetryPolicy`.

### Embedded: the same builder

`Aouda.Embedded` takes the same spec: `db.QueryAsync(spec)`, `QueryAsync<T>(spec)` and `QueryPagesAsync(spec)` are on `IAoudaContext`, so code
written against it runs on either. The answer of the embedded one is the engine's `ColumnarResult` (`Columns`, `Types`, one array per column in
`Data`, `RowCount`, `NextCursor`); `QueryAsync<T>` maps it to rows. A refusal is the same `AoudaException` with `ErrorCode` and `Path` — and the same type and status as the remote client's (`AoudaRequestException` for a 400 or 409, `AoudaNotFoundException` for a 404) — and a spec that names another
database is `DATABASE_NOT_FOUND`. The table handle of the embedded database reads and writes as the remote one does (`Select`, `OrderBy`, `Skip`,
`Limit`, `ToListAsync()` — every row up to `MaxResultBytes` of data on the embedded options (64 MiB), then `RESULT_TOO_LARGE` (**MemExact, next train**) — `StreamAsync()`, `UpdateAsync(where, …)`,
`DeleteAsync(where, …)`), and the typed `Where(expression)` is the same expression. **The engine's own read builders are gone**: `engine.Table(…)`
with `Where(column, op, value)`, `Count()`, `GroupBy(…)`, `Join(…)` and the aggregate terminals is not public (`TableQuery` is internal); an embedded read
is a spec through `QueryAsync`. A literal takes the type of its context on both surfaces (`"2026-11-30T00:00:00Z"` against a `Timestamp` column is that instant, `"12.50"` against a `Decimal(18,2)` column is that decimal), and what the column cannot hold is refused with the server's text.

```csharp
public sealed record OrderRow(long Id, string Customer, decimal Total);

await using IAoudaDatabase db = await AoudaEmbedded.OpenDatabaseAsync();
var rows = await db.QueryAsync<OrderRow>(Query.From("orders").Where(Gte(Col("total"), Literal(100))).OrderBy(Col("id")).Limit(10).Build());
```

Over HTTP the same question is `POST /api/databases/{db}/query` with the spec as its body ([HTTP API](../reference/http-api.md#post-apidatabasesdbquery)).

**What an old caller gets.** A client of an earlier protocol that sends the old body (`table`, a `where` with `and` / `or`, `aggregates`, `groupBy`) is answered `400 QUERY_FORM_RETIRED`
naming the member and its replacement. The handle's string `Where(column, op, value)`, `WhereAnd` / `WhereOr` / `WhereGroup`, `SelectExpr`, `Distinct`,
`GroupBy`, the aggregate terminals (`Count`, `Sum`, …, `AggregateAsync`), the joins and `LatestPerKey` / `FirstPerKey` are removed from the C# package: each is a part of the spec above.

Operators, functions and pagination: [Getting Started: Working with data](../getting-started/index.md#5-working-with-data)
and the [Query guide](../guides/query.md). Named queries: [Named queries](../guides/named-queries.md).

---

## 5) Inserts

### Rows and objects

```csharp
var orders = client.GetTable("orders");

// One row
await orders.InsertAsync(new Dictionary<string, object?> { ["id"] = 1L, ["customer"] = "Acme", ["total"] = 249.99m });

// Many rows: returns the number inserted
int n = await orders.InsertAsync(new List<Dictionary<string, object?>>
{
    new() { ["id"] = 2L, ["customer"] = "Globex", ["total"] = 500m },
    new() { ["id"] = 3L, ["customer"] = "Initech", ["total"] = 75m },
});

// A typed object: [AutoIncrement] properties are filled in from the server's generated values
await client.GetTable<Order>().InsertAsync(new Order { Customer = "Acme", Total = 99.99m });
```

Every `InsertAsync` takes `identityInsert: true` to store explicit `autoIncrement` values as they are (see
[Seeding explicit IDs](../getting-started/index.md#seeding-explicit-ids-identity-insert)). A key left out of a dictionary is
**absent**, which is not `null`: an absent `autoIncrement` cell is generated, an absent column with a default takes its
default, and an explicit `null` is stored as null.

Rows go to the server as one binary column-batch frame once the server has advertised that it reads one, and as JSON column
arrays before that (see [the insert endpoint](../reference/http-api.md#post-apidatabasesdbtablesnamerows)). Nothing about the call
changes. A `decimal`, a `Decimal128` or a decimal's string is accepted for a decimal column and goes **exactly**: a frame's decimal column is kind 8
(`ScaledDecimal`, a 64-bit integer at one scale) while every value fits, and kind 10 (`ScaledDecimal128`, 16 bytes a row, up to 38 digits, scale 0–18) past that. A value that no common scale holds
within 38 digits is declined by the frame and its rows go as JSON, where the server binds it exactly: it is never rounded and never goes through a `double`.

For rows that arrive one at a time, `orders.CreateBatchWriter()` buffers them and sends them as batched inserts (by default
every 1,000 rows or 20 ms). Its `AddAsync` returns once the row is buffered; a failure surfaces on a later call, on
`FlushAsync`, or on disposal.

### Upserts (**Freeze-1, next train**) {#upserts}

`UpsertAsync` writes each row by the table's primary key: a row whose key a live row holds **replaces** that row, any other row is
inserted. It is on `ITableOperations` (a dictionary row, dictionary rows, a typed object, typed objects) and on the typed
`ITableOperations<T>` (`UpsertAsync(entity)`, `UpsertManyAsync(entities)`), remote and embedded alike, so a cache or a "latest value
per key" table needs no read before its write:

```csharp
public sealed class Price
{
    [PrimaryKey] public string Symbol { get; set; } = "";
    public double? Last { get; set; }
}

await using IAoudaDatabase db = await AoudaEmbedded.OpenDatabaseAsync();   // or an AoudaClient's database: the same calls
await db.Schema.CreateTableAsync<Price>();                                 // the table "Price", keyed by Symbol

ITableOperations prices = db.GetTable("Price");
await prices.UpsertAsync(new Dictionary<string, object?> { ["Symbol"] = "ACME", ["Last"] = 10.5 });
await prices.UpsertAsync(new Dictionary<string, object?> { ["Symbol"] = "ACME", ["Last"] = 10.75 });   // replaces the row
int written = await prices.UpsertAsync((IEnumerable<Dictionary<string, object?>>)
[
    new() { ["Symbol"] = "ACME", ["Last"] = 11.0 },
    new() { ["Symbol"] = "INIT", ["Last"] = 3.2 },
]);                                                                        // 2: one replaced, one inserted

await db.GetTable<Price>().UpsertAsync(new Price { Symbol = "INIT", Last = 3.3 });   // typed: replaces INIT
long rows = await prices.CountAsync();                                     // 2
```

- **A table without a primary key is refused**, `UPSERT_REQUIRES_PRIMARY_KEY` (an `AoudaRequestException`), and nothing is written. An
  upsert of such a table was an insert until this train, so two upserts of one key left two rows without an error. Give the table a key,
  or insert.
- **A table made from a type takes the type's key**: `CreateTableAsync<T>()`, `EnsureTableAsync<T>()` and a first typed insert read
  `[PrimaryKey]`, and the embedded database now reads `[AoudaTable]`, `[AoudaColumn]`, `[AoudaNullable]` and `[AoudaCulture]` as the
  remote client does (it read none of them, so a table it made from a type had **no key**). `EnsureTableAsync<T>()` of an existing table
  whose key is not the type's throws `AoudaSchemaException` naming both and changes nothing: recreate the table, or declare its key. A type
  marks one property `[PrimaryKey]`; a composite key is declared with a `CreateTableRequest`.
- **Remote**, the call is one [write stream](../reference/http-api.md#stream_open) in `upsert` mode, opened, written and closed
  before it returns; a keyless table is refused at its open. No generated value is written back into a typed object (in process it is).
- Like an insert, a collection passed as one entity is refused with an `ArgumentException`; pass it as an `IEnumerable<T>`. A
  `List<Dictionary<…>>` binds the single-entity overload through the interface and is upserted as rows, without the count.

### Column batches (**Lead S13, 0.6.0**)

When your data is already in columns (read from Parquet or Arrow, a data frame, another database's export), insert it as a
`ColumnBatch` and skip building a dictionary per row:

```csharp
using Aouda.Client;
using Aouda.Protocol;
using Aouda.Protocol.BulkLoad;

var batch = ColumnBatch.Of(
    ColumnBatchColumn.FromStrings("customer", new[] { "Acme", "Globex", "Initech" }),
    ColumnBatchColumn.FromDecimals("total", new[] { 249.99m, 500m, 75.5m }, scale: 2),
    ColumnBatchColumn.FromTimestamps("placedAt", new DateTime?[] { DateTime.UtcNow, null, DateTime.UtcNow }));

InsertResult result = await client.GetTable("orders").InsertAsync(batch);
// result.RowsInserted == 3
```

`RemoteTableQuery.InsertAsync(ColumnBatch batch, CancellationToken ct = default, bool identityInsert = false)` returns the
server's `InsertResult`:

- `RowsInserted`: the rows inserted.
- `GeneratedValues`: the values the server generated, as column arrays. `Columns` names the generated columns and `Data`
  holds one array per column with one cell per row of the batch, `null` where the row gave its own value. Read one row with
  `ForRow(row)` (a dictionary, or `null` when that row generated nothing) or one value with `TryGet(row, column, out value)`.
  Cells arrive as JSON values (`JsonElement`). `GeneratedValues` is `null` when nothing was generated.

In the example the table's `autoIncrement` key `id` is not in the batch, so every row's id is generated:

```csharp
using System.Text.Json;

if (result.GeneratedValues is { } generated && generated.TryGet(0, "id", out var value))
{
    long firstId = value is JsonElement e ? e.GetInt64() : Convert.ToInt64(value);
}
```

**Absent is not null in a batch either.** A cell marked absent (the column's absent bitmap, §6), or a column the batch does
not carry at all, is generated if it is an `autoIncrement` column and takes its default if the column has one. A cell marked
null is stored as null, and a null `autoIncrement` cell is not generated.

How it is sent: as **one column-batch frame**, written straight from the batch's arrays, once the server has advertised frames
(the `Accept-Post` header on any earlier response from a `/rows` endpoint); as **JSON column arrays** of the same rows before
that, for a batch that holds a column no frame can carry, and for one over 1,000,000 rows or 4,096 columns. Either way the
table ends up with the same values. A `NaN` or `±Infinity` in a double column is refused on every path, whichever body the
batch would ride: `Validate()` throws `ArgumentException` naming the column and row before anything is sent
(before, the JSON body threw a different `ArgumentException` and a frame was refused by the server with
`AoudaRequestException`). The batch is checked before anything is sent (`ColumnBatch.Validate()`, §6), so a malformed batch throws `ArgumentException` naming the
column and row, and nothing is inserted. An empty batch sends nothing.

Like every insert, a column-batch insert is re-sent only after a failure that proves the server applied nothing (§8).

---

## 6) Building column batches (**Lead S13, 0.6.0**)

A `ColumnBatch` (namespace `Aouda.Protocol.BulkLoad`) is a set of named columns of the same length. Build each column with a
static factory on `ColumnBatchColumn`, then the batch with `ColumnBatch.Of(...)`.

### The factories

| Factory | Values | Sent as |
|---|---|---|
| `FromInt64s(name, long[] values, byte[]? nullBits = null, byte[]? absentBits = null)` | 64-bit integers | `Int64` |
| `FromUInt64s(name, ulong[] values, nullBits, absentBits)` (also `ulong?[]`) | unsigned 64-bit integers, up to 18446744073709551615 | `Int64`, flagged unsigned (a `UInt64` column stores each value exactly; an unflagged negative `Int64` is refused there) |
| `FromDoubles(name, double[] values, nullBits, absentBits)` | doubles | `Double` |
| `FromBools(name, bool[] values, nullBits, absentBits)` | booleans | `Bool` |
| `FromTimestamps(name, DateTime[] values, nullBits, absentBits)` | instants. A `DateTimeKind.Local` value is converted to UTC; an `Unspecified` one is taken as UTC. | `Timestamp` |
| `FromTimestampTicks(name, long[] unixTicks, nullBits, absentBits)` | instants as 100-nanosecond ticks since the Unix epoch, UTC (`ColumnBatchTime.ToUnixTicks` converts a `DateTime` or `DateTimeOffset`) | `Timestamp` |
| `FromDecimals(name, decimal[] values, byte scale, nullBits, absentBits)` | decimals at one scale (0–18), each sent as its unscaled 64-bit integer (`123.45` at scale 2 is `12345`). A value with more decimal places than `scale`, or one whose unscaled value does not fit a `long`, throws `ArgumentException` naming the column and row; nothing is rounded. | `ScaledDecimal` |
| `FromScaledDecimals(name, long[] unscaled, byte scale, nullBits, absentBits)` | unscaled values you already have (`12345` at scale 2 is `123.45`) | `ScaledDecimal` (kind 8) |
| `FromScaledDecimals128(name, Int128[] unscaled, byte scale, nullBits, absentBits)` | unscaled 128-bit values (below 10^38 in magnitude), scale 0–18: each is `v / 10^scale`. For a `Decimal(p > 18, s)` column | `ScaledDecimal128` (kind 10: `scale:u8`, 16 bytes a row, little-endian two's complement) |
| `FromStrings(name, string?[] values, byte[]? absentBits = null)` | strings, dictionary-encoded for you (each distinct value stored once); a `null` element is a null row | `String` |
| `FromDictionary(name, string[] dictionary, int[] codes, nullBits, absentBits)` | a string column you already hold encoded (a Parquet or Arrow dictionary column): the distinct values and one index per row. A null or absent row's code is ignored, and the dictionary may hold values no row uses. | `String` |
| `FromNulls(name, int rows, byte[]? absentBits = null)` | a column whose every row is null (or, with `absentBits`, absent) | `Null` |

A `Decimal(p ≤ 18, s)` column stores a scaled 64-bit integer, so `FromDecimals` at the column's scale (or `FromScaledDecimals`) sends
exactly what it stores. A `Decimal(p > 18, s)` column stores 128 bits: send it with `FromScaledDecimals128` (kind 10); a `decimal` whose unscaled value does not fit a `long` is
refused by `FromDecimals` (it names the column and row), never rounded. A decimal cell of a frame that is stored into a `String` column is the value's **shortest text** (`1.50` stores `1.5`), unlike a JSON column array, which stores the
number as written. See [`Decimal(p,s)`](../guides/schema.md#decimalps-a-decimal-stored-as-a-scaled-integer-columnarcore-s13-020).

**Nullable overloads.** `FromInt64s`, `FromDoubles`, `FromBools`, `FromTimestamps` and `FromDecimals` also take a nullable array
(`long?[]`, `double?[]`, `bool?[]`, `DateTime?[]`, `decimal?[]`, plus `scale` for decimals, then an optional `absentBits`). A
`null` element is a null row and the null bitmap is built for you:

```csharp
var qty = ColumnBatchColumn.FromInt64s("qty", new long?[] { 10, null, 30 });
```

### Null and absent bitmaps

Every factory takes optional bitmaps: **bit *i* is row *i***, least significant bit first, at least `ceil(rows / 8)` bytes.

- **`nullBits`**: the row is null. Its value in the array is ignored.
- **`absentBits`**: the row does not carry this column at all. On an insert, an absent `autoIncrement` cell is generated and an
  absent cell of a column with a default takes the default — on a bulk load too (before, a bulk load
  stored an absent cell as null). An absent `autoIncrement` cell is generated on both.

```csharp
static byte[] Bits(int rows, Func<int, bool> isSet)
{
    var bits = new byte[(rows + 7) / 8];
    for (int i = 0; i < rows; i++)
        if (isSet(i)) bits[i >> 3] |= (byte)(1 << (i & 7));
    return bits;
}

// Rows 0 and 2 take the column's default; row 1 gives "rush".
var note = ColumnBatchColumn.FromStrings("note", new string?[] { null, "rush", null }, absentBits: Bits(3, i => i != 1));
```

### Making the batch

- **`ColumnBatch.Of(params ColumnBatchColumn[] columns)`** takes its row count from the columns, which must agree; a
  `FromNulls` column counts as its `rows`. It throws `ArgumentException` when the lengths differ or there is no column.
- **`new ColumnBatch(int rowCount, IReadOnlyList<ColumnBatchColumn> columns)`** sets the row count yourself. Arrays longer than
  `rowCount` are allowed and the rows past it are not sent, so you can refill the same large arrays and send a shorter batch.
- **`ColumnBatchBuilder`** builds a batch row by row when your data arrives as rows but you still want to hand the SDK batches:

```csharp
var builder = new ColumnBatchBuilder();
foreach (var trade in trades)
{
    builder.BeginRow();
    builder.Column("symbol").SetString(trade.Symbol);
    builder.Column("price").SetDecimal(trade.Price);
    builder.Column("ts").SetTimestampTicks(ColumnBatchTime.ToUnixTicks(trade.Time));
    builder.EndRow();   // a column this row did not set is absent in it
}
ColumnBatch batch = builder.Build();   // the builder is reset for the next batch
```

  The builder decides each column's kind from its values: an integer column that meets a fraction becomes a decimal at the
  largest scale it meets. `SetDecimal128(Decimal128)` and `SetExactDecimal(decimal)` mark the column as one of decimal values, which widens to kind 10 when a value is past 64 bits
  at the common scale (every earlier row exactly, an integer set later included); a double's text keeps the JSON rule and is never widened. Values that disagree otherwise, and `SetObject`, make an object column, which no frame can carry: a
  batch with one is sent as JSON column arrays instead (§7).

### Checking a batch

`batch.Validate()` checks the batch the way the server's frame reader would and throws `ArgumentException` naming the column (and
row) of the first problem: an empty or repeated column name, a value array or bitmap shorter than the rows, a string code
outside its dictionary or pointing at a `null` dictionary entry on a row that is neither null nor absent, a timestamp a
`DateTime` cannot hold, a scale above 18, a double cell (or an object column's `double` / `float`) that is `NaN` or `±Infinity`
on a row that is neither null nor absent. The SDK calls it before sending any batch; call it yourself to fail earlier.

### A string must be valid text (**BL-855, next train**)

A .NET `string` can hold an **unpaired UTF-16 surrogate** (`"\uDC00"`, or `"x\uD83D"`: half of an emoji's pair). UTF-8 has no
form for it, so it cannot be stored. `ColumnBatchBuilder`'s `SetString` now throws `ArgumentException` (parameter `value`):
*A string value holds an unpaired UTF-16 surrogate, which is not valid Unicode text and cannot be stored as UTF-8.* Before, it wrote
U+FFFD in its place, text you never sent, without a word. A valid pair (`"\U0001F600"`) and `"\uFFFF"` are kept as they are.

**Every SDK write path refuses it before anything is sent** (**BL-855, next train**), whether the write goes as a frame or as JSON,
with the same `ArgumentException` and message, prefixed with where the string was: *Column 'name' (row 1): A string value holds an
unpaired UTF-16 surrogate, …*

- `ColumnBatchColumn.FromStrings` checks each distinct value and names the row; `FromDictionary` checks every dictionary entry,
  whether a row uses it or not, and names the entry (*Column 'name' (dictionary entry 1): …*). Before, they took the strings as
  they were and the frame carried U+FFFD.
- A write that goes as JSON checks the values it carries first: `InsertAsync` of rows, of a typed object and of a column batch's
  object columns, `UpdateAsync`'s `set` (a dictionary or a typed object), `BatchAsync`'s updates, a write stream (insert and
  upsert; the stream stays open), `BulkLoadAsync` of rows or column batches (the load is aborted before that row is sent), and a
  named mutation's arguments (*Argument 'name': …*). Before, the JSON writer sent `"\uFFFD"` in its place, so the same row was
  refused as a frame and silently changed as JSON. A value inside a list or a map is checked too, and so is a `char`.
- Every other string the SDK writes as JSON is refused as it is written, at any depth, with the message alone (no column or
  row): a property of your own class nested inside a row value, a named mutation's rows given as your own class, a map's key, a
  `char` property, a column name, and a filter's literal (which the server would refuse as `400 INVALID_REQUEST` anyway). Nothing
  of that request is sent.

Over the wire nothing changes, and the codes are the ones a server already gave: a JSON string with a lone surrogate escape
(`"\ud800"`) and a frame string cell that is not valid UTF-8 are `400 INVALID_REQUEST`. In-process (the engine API, `Aouda.Embedded`),
the engine refuses such a string on every path, column batches included (see
[Bulk load](../guides/bulk-load.md#column-batches-c-lead-s13-060)).

### The arrays are not copied

A factory keeps your array as it is. The arrays are read when the batch is sent: by the time `InsertAsync` returns, or, in a
bulk load, once the SDK asks your source for the next batch. Until then, do not change them. After that you may reuse them.
`FromTimestamps`, `FromDecimals`, `FromStrings` and the nullable overloads convert into new arrays, so those inputs are free at
once.

---

### Array columns (**BL-035, 0.9.0**) {#array-columns}

(**BL-035, 0.9.0**) The six [array column types](../guides/array-columns.md) read and write as CLR arrays, on every read surface (frames and
JSON, queries, named queries, subscriptions, typed and untyped) and both WebSocket wires (JSON and MessagePack):

| Server type | CLR type |
|---|---|
| `Double[]` (**BL-035, 0.9.0**) | `double[]` |
| `Float32[]` (**BL-035, 0.9.0**) | `float[]` |
| `Int32[]` (**BL-035, 0.9.0**) | `int[]` |
| `Int64[]` (**BL-035, 0.9.0**) | `long[]` |
| `Byte[]` (**BL-035, 0.9.0**) | `byte[]` |
| `String[]` (**BL-035, 0.9.0**) | `string[]` |

A null cell is `null` and an empty array is empty. The `byte[]` of a `Byte[]` column is told from a scalar `Byte` by the column's
type, never by the value's shape. A `byte[]` travels as its base64 text, which a `String` column stores as sent and which the
three bytes `D3 4D 76` spell as the numeric text `"0012"`. So the SDK refuses a `byte[]` bound to a column that is neither
`Byte[]` nor `String` before sending, on every write that carries values — `InsertAsync`, `UpdateAsync`,
`BatchAsync`'s updates, the write stream (insert and upsert), `BulkLoadAsync`, `BulkLoadMultiTableAsync` (the table a row's `_table`
names) and `BulkLoadJobsAsync` — with `ArgumentException`. The same holds for a `ReadOnlyMemory<byte>` or `Memory<byte>` (also sent
as base64), and for a `byte[]` in a column batch's object column (`ColumnBatchBuilder`'s `SetObject`), which is sent as JSON:

```text
ArgumentException: Column 's' (row 0) is Byte; a byte[] is sent as base64 text, which a Byte column would read as a number — send a byte, or use a Byte[] column.
```

Before, `"0012"`-shaped bytes were stored in a `Byte` column as `12` and others refused by the server. To know the column's type
the SDK reads the table (`GET …/tables/{name}`) **for every write call that holds a `byte[]`** (card BL-1650: it kept the
types from the first such write, so a table dropped and re-made — or a column altered — with a `String` or `Byte[]` column turned `Byte`
by someone else stored the next `byte[]` as a number), and once at the start of each bulk load. That is one more round trip on such a
write — an `InsertAsync`, an `UpdateAsync`, a write stream's `WriteAsync` — the price of not storing a number. A row without a
`byte[]` costs nothing. The read needs `Read` on the table: a principal that may write a table but not read it gets that refusal when a
row holds a `byte[]`, and nothing is sent. A table that does not exist, and a column it does not have, are left to the server, as before.

**A typed array of another element type is refused the same way**. A dictionary row's `double[]`, `float[]`,
`int[]`, `long[]` or `string[]` is sent as JSON, which any numeric array column takes — a `float[]` for a `Double[]` column was stored as
each float's shortest text (`0.1`, not the `0.10000000149011612` the float holds). A frame refuses the mismatch; so does every JSON write
path now, before sending, with `ArgumentException` naming the column and both types:

```text
ArgumentException: Column 'd' (row 0) is Double[]; a Single[] is Float32[], and an array column takes its own element type — nothing is converted. Send a Double[].
```

The array must be the column's own CLR type (the table above); nothing is converted. This check uses the column types the client read
for the table (the first time a row holds an array, again when an array names a column it does not know, and again after a refusal), and a
bulk load reads them afresh.

```csharp
var samples = client.GetTable("Samples");

// a dictionary row with CLR arrays (sent as JSON)
await samples.InsertAsync(new Dictionary<string, object?>
{
    ["Id"] = 300L,
    ["D"] = new[] { 1.5, -0.0, 5e-324 },
    ["F"] = new[] { 0.1f },
    ["I"] = new[] { 1, 2, 3 },
    ["L"] = new[] { 9007199254740993L },
    ["B"] = new byte[] { 1, 2, 3 },
    ["S"] = new[] { "a", "日本語" },
});

var rows = (await client.QueryAsync(Query.From("Samples").Where(Eq(Col("Id"), Literal(300L))).Build())).ToRows();
// rows[0]["D"] is a double[] { 1.5, -0.0, 5E-324 } — the bits of -0 are kept (8000000000000000);
// rows[0]["F"] is a float[], ["L"] a long[], ["B"] a byte[], ["S"] a string[]
```

- **The arrays in a result are shared, not copied per read: do not change them.** Copy one (`(double[])value.Clone()`) before
  you do.
- **A value the SDK cannot read as its column's type throws** (`InvalidDataException`); nothing maps to a default. Mapping to an
  object is **exact**: `ToObjects<T>` assigns a property whose type is assignable from the CLR type above (`double[]`,
  `IReadOnlyList<double>`, `object`) and throws `InvalidCastException` otherwise — a `double[]` property for a `Float32[]` column
  throws, no element is converted. A typed subscription (`GetTable<T>().SubscribeAsync`) is exact for array columns too: a property whose type is not assignable from its column's CLR array type ends the subscription with
  `InvalidCastException` naming the property and the column — at the snapshot or at the change that holds it. Before, it went through
  System.Text.Json's number conversion, and a `float[]` property for a `Double[]` column narrowed every element without a word.
  A `Timestamp` column fills a `DateTime`, `DateTime?` or `DateTimeOffset` property in the snapshot **and in every change**
  (**BL-1381, 0.11.0**; 0.10.0 did it for the snapshot only and a change threw); a `long` property does not read.
  `ToDataTable` columns have the array type.
- **A POCO with array properties writes and creates its columns** (**BL-1374, 0.9.1**). `double[]`, `float[]`, `int[]`, `long[]`,
  `byte[]` and `string[]` properties map to `Double[]`, `Float32[]`, `Int32[]`, `Int64[]`, `Byte[]` and `String[]` (nullable
  columns; a `byte[]` is the `Byte[]` column, a scalar `byte` stays `Byte`). `GetTable<T>().InsertAsync` / `InsertManyAsync` /
  `BulkLoadAsync`, `GetTable(name).InsertAsync(entity)`, `UpdateAsync(where, new { … })` and `AutoCreateSchema` all take them (a typed insert
  adds **no** array column to a table that lacks it — a write adds scalar columns only, `400 INVALID_REQUEST`; add the column first with `POST …/columns` or schema apply). The match is on the exact CLR type: `uint[]`, `short[]`, `bool[]`, `decimal[]`, `int?[]`, jagged arrays and
  `List<T>` / `IReadOnlyList<T>` properties are refused (`NotSupportedException` naming the property) before anything is sent;
  mark them `[AoudaIgnore]`. In 0.9.0 every typed write of such a POCO threw `unsupported type 'Int32[]'`.
- **Writes** take the same arrays: dictionary rows (as JSON; a row whose only array values are `byte[]` may go in a frame, as base64 text, with the same result), `UpdateAsync`, named-mutation arguments and
  `batchParam` rows. A NaN or infinity element is refused by the server (`AoudaRequestException`, status 400), and locally
  (`ArgumentException`, before sending) in a `batchParam` row and on the write stream (array elements stay finite; a **scalar** `Double` or `Float32` column does read `NaN` and `±Infinity`):

  ```text
  AoudaRequestException: Column 'D': Element 0 of the Double[] value is NaN; array elements must be finite numbers (NaN and ±Infinity are refused).
  AoudaRequestException: ARRAY_COLUMN_UNSUPPORTED: column 'Samples.D' is Double[]; an array column cannot be used in a where …
  ```

  The client does not check the limits itself; the server's refusal comes back as the typed exception.
- **A column batch** takes the factories `ColumnBatchColumn.FromDoubleArrays`, `FromFloat32Arrays`, `FromInt32Arrays`,
  `FromInt64Arrays`, `FromByteArrays` and `FromStringArrays`, each `(string name, T[]?[] values, byte[]? absentBits = null)`: a
  `null` row is a null cell, and the rows are **copied** into the column (as the nullable scalar factories copy; the non-nullable
  ones keep your array). `Validate()` checks the limits and finiteness, and every send calls it, so a bad batch throws
  `ArgumentException` before anything is sent.

  ```csharp
  var batch = ColumnBatch.Of(
      ColumnBatchColumn.FromInt64s("Id", new[] { 301L, 302L }),
      ColumnBatchColumn.FromDoubleArrays("D", new double[]?[] { new[] { 1.0, 2.0 }, null }),
      ColumnBatchColumn.FromStringArrays("S", new string[]?[] { new string[0], new[] { "x" } }));
  await samples.InsertAsync(batch);   // 301: D=[1,2] S=[]   302: D=null S=[x]
  ```
- **POCO schema inference and POCO writes with an array property are refused** (`NotSupportedException`) until Embedded maps CLR
  array properties (BL-1213). Reading into a POCO with an array property works with `ToObjects<T>()`, `ToListAsync<T>()` or
  `GetTable<T>(tableName)`; `GetTable<T>()` without a name infers the type's schema and throws `NotSupportedException`.
- **The write stream** (`stream_rows`) holds at most `Aouda:WebSocket:StreamingWrites:MaxBatchBytes` (1 MiB by default) of JSON a
  message, so one large array row is refused there (`INVALID_STREAM_ROWS`); use an insert or a named mutation. A whole message larger
  than `Aouda:WebSocket:MaxMessageBytes` (4 MiB by default) is refused `MESSAGE_TOO_LARGE` before it is read:
  the stream ends, its `WriteAsync` and `CloseAsync` throw `AoudaRequestException` with that `ErrorCode`, and nothing of the frame is
  written. Over long-poll the `…/send` is `413` and that `WriteAsync` throws `AoudaRequestException` (`StatusCode` 413) with the same
  `ErrorCode`, not `AoudaConnectionException`: the same frame is refused the same way, so it is not retried. **A handshake refused
  this way ends the client**: the first message (the socket's `auth`, a long-poll `connect`) carries the
  token, which every reconnect sends again, so after that one refusal the transport stops — no reconnect, no fallback to long poll —
  and the connect, or `ReconnectAbandonedBy`, is `AoudaRequestException` (`StatusCode` 413, `ErrorCode` `MESSAGE_TOO_LARGE`; the
  socket's `auth_error` was an `AoudaAuthenticationException`).
- **The C# named-client generator** (`aouda generate csharp`, [Build apps](../guides/build-apps.md)) writes `double[]`, `float[]`, `int[]`, `long[]`, `byte[]` and `string[]` for
  array columns and parameters (a non-optional property defaults to `System.Array.Empty<T>()`).

## 7) Bulk load

Bulk load is the high-throughput path: rows are streamed in `:append` calls into one session and become visible together at
`:commit`. The SDK runs the whole protocol in one call and returns a `BulkLoadJobHandle` once the load is durable. The protocol,
its guarantees and its sizing advice are in the [Bulk Load guide](../guides/bulk-load.md).

### From rows

```csharp
IAsyncEnumerable<IReadOnlyDictionary<string, object?>> rows = ReadRowsAsync();

BulkLoadJobHandle handle = await client.BulkLoadAsync("orders", rows, new BulkLoadOptions
{
    IdempotencyKey = "orders-2026-10-18",
});
Console.WriteLine($"{handle.RowsLoaded} rows, job {handle.JobId}");
```

Overloads take an `IAsyncEnumerable<IReadOnlyDictionary<string, object?>>` or an
`IReadOnlyList<IReadOnlyDictionary<string, object?>>`. The same calls exist on a table (`client.GetTable("orders").BulkLoadAsync(rows)`)
and a typed table loads objects (`client.GetTable<Order>().BulkLoadAsync(orders)`, from an `IEnumerable<T>` or
`IAsyncEnumerable<T>`). The SDK packs the rows into column-batch frames itself.

### From column batches (**Lead S13, 0.6.0**)

The fast path for columnar data: each batch is written to the server as frames **straight from its arrays**, with no row objects
in between.

```csharp
using Aouda.Client;
using Aouda.Protocol.BulkLoad;

async IAsyncEnumerable<ColumnBatch> ReadBatchesAsync()
{
    await foreach (var group in ReadRowGroupsAsync())   // e.g. one Parquet row group at a time
    {
        yield return ColumnBatch.Of(
            ColumnBatchColumn.FromInt64s("id", group.Ids),
            ColumnBatchColumn.FromDictionary("symbol", group.SymbolDictionary, group.SymbolCodes),
            ColumnBatchColumn.FromScaledDecimals("price", group.PriceUnscaled, scale: 4),
            ColumnBatchColumn.FromTimestampTicks("ts", group.UnixTicks));
    }
}

var handle = await client.BulkLoadAsync("trades", ReadBatchesAsync(), new BulkLoadOptions
{
    IdempotencyKey = "trades-2026-10-18",
});
```

| Method | Batches |
|---|---|
| `AoudaClient.BulkLoadAsync(string tableName, IAsyncEnumerable<ColumnBatch> batches, BulkLoadOptions? options = null, CancellationToken ct = default)` | a stream |
| `AoudaClient.BulkLoadAsync(string tableName, IReadOnlyList<ColumnBatch> batches, …)` | a list |
| `AoudaClient.BulkLoadAsync(string tableName, ColumnBatch batch, …)` | one batch |
| `AoudaClient.BulkLoadMultiTableAsync(IReadOnlyList<string> tables, IAsyncEnumerable<ColumnBatch> batches, …)` | several tables in one atomic job: every batch carries a `_table` string column naming each row's table |
| `RemoteTableQuery.BulkLoadAsync(IAsyncEnumerable<ColumnBatch>` / `IReadOnlyList<ColumnBatch>` / `ColumnBatch, …)` | the same three, on `client.GetTable("trades")` |

**How batches become `:append` bodies.** A body holds up to `AppendBatchSize` rows (lowered to the server's `maxRowsPerAppend`
when that is smaller) and about `MaxAppendBytes` bytes, as consecutive frames, numbered across the job's bodies. Several small batches share one body, one frame each; a large batch is cut across several bodies. Batches of a few thousand rows or more load fastest, since each batch is at
least one frame. Your source is read on a thread-pool thread, one batch at a time and at most one body ahead of what the server
has accepted: the next body is built while the previous one is in flight.

**Each batch is checked before any of it is sent** (`Validate()`, §6). A malformed batch throws `ArgumentException` naming its
column, and the load is not committed. The rows of earlier batches that were already appended stay in the open session, which the
server reclaims when it has been idle long enough. Until then it holds the table's bulk-load lock, so a new load into that
table without the same `IdempotencyKey` waits (or fails with `ConflictPolicy = BulkLoadConflictPolicy.FailFast`). To avoid that
when batches come from a pipeline you do not control, call `Validate()` as you build them.

**The JSON fallback.** A batch with a column no frame can carry (an object column from a `ColumnBatchBuilder`) is sent as JSON
column arrays of the same rows, after the frames before it. The same happens to every batch when the server does not accept
frames. The table ends up with the same values either way, and it is still one load with one resume cursor. A `NaN` or
`±Infinity` in a double column is refused by `Validate()` on both (before, a framed load stored it — the server now refuses one too).

**Resume works inside a batch.** If a load fails part-way (§8), run it again with the same `IdempotencyKey` and the same batches
from the start: the server says which row it needs next, and the SDK skips everything before it, even when that row is in the
middle of a batch. **Cancelling a load is not a failure to resume from:** when its `CancellationToken` fires, the SDK aborts the
job (a best-effort `:abort`), and a re-run with the same key starts a fresh job and sends every row again. So does a re-run
after a server restart, which an open job does not survive.

### Several jobs into one table (**Lead S18b, 0.6.0**)

A load that arrives as several jobs — a file per day, a batch per hour — goes through `BulkLoadJobsAsync`, not a loop of
`BulkLoadAsync` calls. It sends job N+1's `:begin` and `:append`s while job N commits (the server queues them behind the
table's bulk-load lock), so a commit overlaps the next job's sending instead of adding to it, and it yields each job's handle in
job order, as its commit returns. (**Lead S21b, 0.6.0**) A job's last column-batch body commits it in its end frame — no
`:commit` request — and job N+1 is begun once that body of job N is written, so N's finalize and commit overlap N+1's rows too:

```csharp
IEnumerable<IReadOnlyList<ColumnBatch>> days = ReadDays();   // or IAsyncEnumerable<ColumnBatch> per job, or row streams

await foreach (var handle in client.BulkLoadJobsAsync("trades", days, new BulkLoadOptions { IdempotencyKey = "trades-2026-10" }))
    Console.WriteLine($"{handle.JobId}: {handle.RowsLoaded} rows, token {handle.Token}");
```

| Method | Each job is |
|---|---|
| `AoudaClient.BulkLoadJobsAsync(string tableName, IEnumerable<IAsyncEnumerable<ColumnBatch>> jobs, BulkLoadOptions? options = null, CancellationToken ct = default)` | a stream of batches |
| `AoudaClient.BulkLoadJobsAsync(string tableName, IEnumerable<IReadOnlyList<ColumnBatch>> jobs, …)` | a list of batches |
| `AoudaClient.BulkLoadJobsAsync(string tableName, IEnumerable<IAsyncEnumerable<IReadOnlyDictionary<string, object?>>> jobs, …)` | a stream of row objects |

- **Each job is a job of its own**: committed, visible and answered on its own, in order. Its handle is exactly what
  `BulkLoadAsync` would have returned for it.
- **One job sending and one committing** (**Lead S21b, 0.6.0**; it was "one `:append` and one `:commit` in flight"). Job
  N+2 is begun only after job N's handle. The next job is asked of `jobs` once the previous job's rows are all sent.
- **The first failure ends the sequence**, after every earlier job's handle, and no later job commits: each job is begun naming the one before it (`afterJobId`), and the server refuses the commit of a job whose predecessor
  did not commit. The job in flight when you stop reading (`break`) early is aborted — unless its commit point had passed, in which
  case it is committed (its handle is not yielded).
- **`IdempotencyKey` keys each job**: job `i` is keyed `{key}.{i}`. Repeating the call with the same key and the same jobs replays
  the jobs that committed (their handles say `WasResumed`) and resumes the first that did not.
- **`ConflictPolicy = FailFast` runs the jobs one at a time**: a job queued behind the lock would be refused.
- `Progress` may be called from two jobs at once.
- Each commit still drains its job into segments of its own: prefer one long job where you can
  ([Sizing a session](../guides/bulk-load.md#sizing-a-session-fewer-longer-one-commit)). Jobs are for loads that arrive as several.

### Options that matter

`BulkLoadOptions` is a record; set what you need with an object initializer.

| `BulkLoadOptions` property | Default | What it does |
|---|---|---|
| `IdempotencyKey` | a new GUID | Names the job. Use a stable key in production: re-running a load with the same key resumes it, and re-running one that already committed returns its handle without sending a row. A key belongs to the database as it is: after a drop and create, a restore to before the job or a drop of the job's table it loads again; a key whose job lost some of its tables is refused, `AoudaRequestException` with `ErrorCode` `BULK_LOAD_JOB_EXISTS`, nothing loaded. |
| `AppendBatchSize` | 50,000 | Most rows in one `:append` body. Lowered to the server's `maxRowsPerAppend` (100,000 by default) when that is smaller. |
| `MaxAppendBytes` | 8 MiB | Most bytes in one `:append` body; a body closes at whichever limit it reaches first. `0` disables the byte bound. |
| `RequestTimeout` | 10 minutes | Deadline for each bulk-load HTTP call (not for the job, and not `AoudaClientOptions.Timeout`). A caller-supplied `HttpClient`'s own `Timeout` still caps it. |
| `WaitForDeferredWork` | `false` | `true` waits for deferred work (CSC mirror, PK reconcile) before returning; otherwise watch `handle.DeferredWorkCompletion`. (**Freeze-1, next train**) No RaBitQ step: the progress's `IvfAssignments*` and `RaBitQEncodings*` members are removed, and so is `BulkLoadOptions.EmbeddingModelVersion`. |
| `MqWait` | `null` (no wait) | How long `:commit` waits for the materialized queries the load reaches to be current; at most 10 minutes. The answer is `handle.MqStatus`. Keep `RequestTimeout` above it. |
| `PostLoadMqBehavior` | `ClientPostLoadMqBehavior.Auto` | `Skip` leaves the load's materialized queries behind until you refresh them. |
| `WriteConcern` / `WriteConcernTimeout` | `Acknowledged` / 5 minutes | Replica acknowledgement at commit. **`WriteConcernTimeout` has no effect today** (BL-2096): the server never reads `:commit`'s `writeConcernTimeoutMs`, so a load waits the **table's or the database's** write-concern timeout (the database's default is 5 seconds) whatever you ask. Set the timeout on the table or the database. |
| `IdentityInsert` | `false` | Store explicit `autoIncrement` values as they are; every row must give them. |
| `Durability` | `null` (the database's level for a load) | (**Lead S26c, 0.6.0**) `BulkLoadDurability.Strict` or `Os`. `null` is `Os` in a database at `os` (`Strict` when every table of the job names `strict`), `Strict` everywhere else. A multi-table job, or one into an edge table, needs `Strict` in an `os` database (**Freeze-1, next train**: one into a table with a vector column no longer does). `Os` skips the fsync before the commit: a power loss before the server has synced the job drops it whole, and its status reads `lost`. See [A load's durability](../guides/bulk-load.md#a-loads-durability-strict-or-os-lead-s26c-060). |
| `ApplyTransforms` / `PreTransformed` | `false` / `false` | A table with derived columns, checks or transforms needs exactly one of them. |
| `ConflictPolicy` | `BulkLoadConflictPolicy.Block` | `Block` waits for a table another load holds, at most 30 s; `FailFast` does not wait. Either way a load that cannot have it throws `BulkLoadTableLockedException`, while its rows are sent or committed. |
| `Progress` | none | An `IProgress<BulkLoadProgress>` called after each `:append` and at commit. `BulkLoadProgress` carries deferred-work counters, not rows: the per-`:append` report is empty, so count rows in your source. |

The handle reports `RowsLoaded`, `PerTableRowCounts`, `SegmentsCreated`, `ExpiredRows`, `WasResumed`, `Token` (the commit's
consistency token), `Durability` (the job's level; **Lead S26c, 0.6.0**), `MqStatus` / `MqFrontierToken`, and offers
`WaitForMaterializedQueriesAsync()` and `GetProgressAsync()`.
A handle returned for a key whose job had already committed (nothing sent) has the job's `RowsLoaded` and `Token`, but an empty
`PerTableRowCounts` and `SegmentsCreated` 0.

---

## 8) What the SDK re-sends, and what it does not

`RetryPolicy` retries transient failures (a connection that failed, a timeout, a `503`) for reads and for writes a repeat
cannot change, at most `MaxRetries` times (3 by default: four attempts in all), with exponential backoff. **Not a `503` that no retry can
satisfy**: `FILE_FORMAT_REFUSED`, `DATABASE_QUARANTINED`, `LEGACY_WAL_PRESENT`, `RESTORE_INCOMPLETE` and
`FORMULA_NOT_MAINTAINED` wait for an operator or for the node's state to change, so they are sent once and do not count toward the circuit
breaker (before, a read of a quarantined database was sent four times and moved the breaker that guards every other call). A `500` is never
retried. `@aouda/client` keeps the same list. A **capacity
refusal** — `503 MEMORY_BUDGET_EXCEEDED` / `WAL_CAPACITY_EXCEEDED` or `429 SERVER_AT_CAPACITY` (`AoudaCapacityException`) —
is waited out: a `Retry-After` in seconds is the least the SDK waits before the next attempt; without one (or with an HTTP
date, which is not read) the backoff applies. A write whose repeat is **not** a no-op is treated differently
(**Lead S02, 0.6.0**; before, a timed-out insert was re-sent and could insert its rows twice), because re-sending one the
server already applied would apply it twice:

- **Inserts** (rows, typed objects, column batches), updates, deletes, named mutations and a bulk-load `:commit` are re-sent
  **only after a failure that proves the server applied nothing**: a connection that was never opened (refused, unreachable,
  or a host name that did not resolve), a TLS handshake that failed before the request was sent, or a capacity refusal, which
  the server answers only for a request it did not apply. Any other `503`, a `504`, a **timeout or a lost answer** proves
  nothing — the server may have committed — so the error reaches you instead of a second copy of the rows. Check before you
  insert again. (**Lead group 3 review, 0.6.0**) A failure after a write was applied is never answered as a capacity
  refusal.
- **A `:commit` refused for capacity has failed its job.** The server answers every repeat of it with the same `503`, so the
  SDK's re-sends end in `AoudaCapacityException`. Wait its `RetryAfter`, then run the load again: it starts a fresh job and
  sends every row (the key is free again). So does a load whose job ended for capacity **before** its
  commit (its memory wait ran out after `:begin`): the `:append` is refused with that `503`, the keyed `:begin` the SDK sends to
  find the job begins a new one instead (the SDK aborts it), and the SDK throws the `AoudaCapacityException` — not
  `BulkLoadAbortedException`, and not, after four rounds of the same `503`, a `BulkLoadAppendFailedException` whose key could
  only reach the dead job.
- **A bulk-load `:append` is re-sent only by the SDK, after asking where the job is** (**Lead S21a, 0.6.0**). A job's frames
  are numbered and the server applies each number once, so a body sent again loads none of its rows twice. An `:append` that
  fails in transit (a connection error, a timeout, a `503`) is answered by a `:begin` with the job's key — which stops the
  server's stale request and answers the job's `nextSequence` — and then the same body again, up to four attempts with a short
  back-off (a `503`'s `Retry-After` when it gives one). Only then does it throw `BulkLoadAppendFailedException`, carrying the
  `IdempotencyKey`, `RowsSent` and `RowsDurablyCommitted`. Recover by running the same load again with the same `IdempotencyKey`,
  the same source and the same body bounds: the SDK sends `:begin` with that key, the server answers with the job's next frame,
  and the SDK sends nothing below it — and throws `BulkLoadCursorMismatchException`, sending nothing, if the frames it skips do
  not carry the rows the server holds (until Lead S21a it resumed by rows, from `resumeFromRow`, and threw on the first failed
  `:append`). Do not add a retry of your own around `:append`. A `:commit` names the frames the SDK sent, and the server commits
  nothing unless it applied exactly those. (**Lead S21b, 0.6.0**) The body that commits a job is recovered the same way, with
  two more outcomes: if the job committed before the answer was lost, the keyed `:begin` replays it and the SDK returns its handle
  (`WasResumed`); if its commit is still running, the server says so and the SDK waits (not counted as an attempt, up to
  `RequestTimeout`), then asks again.
- **Other `:append` failures are not wrapped.** A `500`, a `413` or another `4xx` surfaces as the exception for its status
  (§9: `AoudaException`, `AoudaRequestException`, …), and three codes as their own exceptions: `BULK_LOAD_INVALID_STATE` (the job is no longer
  open) as `BulkLoadAbortedException`, `BULK_LOAD_MISSING_DISCRIMINATOR` as `BulkLoadMissingDiscriminatorException` and
  `BULK_LOAD_CURSOR_MISMATCH` as `BulkLoadCursorMismatchException` (its `NextSequence`, `ServerRows` and `ClientRows` say where
  the job and the load disagree). A `400` for the body's rows leaves the job open, so the same key resumes it from the frame the
  server needs next — and fails there again until the source is fixed.
- **Set your own `IdempotencyKey` if you may need to resume.** (**Lead group 3 review, 0.6.0**) A failed load whose key
  the SDK generated is aborted (a best-effort `:abort`), since nobody else knows the key — with two exceptions. A transient
  `:append` failure keeps the job: its `BulkLoadAppendFailedException` hands you the generated key in `IdempotencyKey`, and
  running the load again with that key resumes it. And once `:commit` has been sent the job is not aborted: the server's
  commit decides it. A job under your own key is never aborted for a failure, only for a cancellation (§7).
- `:begin` carries the idempotency key, so a repeat of it finds the same job.

A `CreateBatchWriter` writer inherits the insert rule: a batch whose answer was lost surfaces as an error, never silently.

---

## 8a) Subscriptions: which listener takes which

(**breaking**) A **table subscription is a query spec** (ADR 0076 `D-16`): `client.SubscribeAsync(spec)` takes the spec
`Query.From(…)…Build()` writes and sends `{ type: "subscribe", id, spec }`. The rows it delivers are the rows the spec's `where` (and its source's `filter`) admit, shaped
by its `select`; its `orderBy` and `limit` shape the **snapshot** only. The server holds the spec to its **`Live` restriction**: a join, a `group`, a `having`, a `distinct`, a
non-zero `offset`, an `after` and `now()` are refused `QUERY_STAGE_NOT_SUBSCRIBABLE` with the `Path` of the stage (`/spec/group`), and a
[materialized query](../guides/materialized.md) is the way to subscribe to an aggregate. A spec that names no database is sent as the client's; one naming another is refused
(`DATABASE_NOT_FOUND`, `Path` `/database`). The server accepts a table subscription on the **admin listener** only. A client that builds the query on the caller's behalf is composing
a query, and the **data-plane listener** (the one browsers reach) refuses that by design, whatever the credential: its callers send a
named-query name and arguments, nothing else ([Direct client access](../guides/direct-client-access.md); ADR 0040 C-2).

```csharp
using Aouda.Abstractions.Query;
using Aouda.Abstractions.Streaming;
using static Aouda.Abstractions.Query.Ex;

var spec = Query.From("orders")
    .Where(Eq(Col("status"), Literal("open")))
    .Build();
await foreach (var evt in client.SubscribeAsync(spec, ct: ct))
{
    Console.WriteLine($"{evt.Type} v{evt.Version}");
}
```

The table handles subscribe too: `client.GetTable("orders").SubscribeAsync()` is the whole table, and the typed handle's filter is the subscription's `where`:
`client.GetTable<Order>().Where(Eq(Col("Status"), Literal("open"))).SubscribeAsync()` sends `{database, from: {table}, where}` (and the waiver in `from`, below). A handle's
`Select`, `OrderBy` and `Limit` shape its reads, not its subscription: subscribe to a spec for a projection or a snapshot order.

| You are | Subscribe with | Listener |
|---|---|---|
| A trusted backend: a principal with a key and `read` on the table | `client.SubscribeAsync(spec)`, `client.GetTable<T>().Where(…).SubscribeAsync()`, or a named query | **Admin**, or either with a named query |
| An application end user (a session; a subscription needs a credential, so `anonymous` does not subscribe) | `client.NamedQueries.SubscribeAsync(name, args)`; the principal needs `execute` on the query | **Data-plane** |

A table subscription sent to the data-plane listener fails with `NAMED_QUERY_SUBSCRIBE_REQUIRED`
(`AoudaRequestException.ErrorCode`). The fix is not a different filter: subscribe **by name** (see
[Named queries](../guides/named-queries.md#subscribe-by-name)), or point a trusted backend, with its key, at the admin listener.
The wire contract is in the [HTTP API reference](../reference/http-api.md#websocket-streaming-protocol).

**What a subscription sees** (**BL-1227, 0.9.0**). A subscription's snapshot and events hold the rows the caller's `read` statements
admit, as an HTTP query by the same credential does. `SubscribeAsync` is authorized as that query is (`read` on the table; for a named
query `execute` on it), and the server re-reads the principal's statements on every subscribe. Every credential that works over HTTP on
the database, a `_serverauth` principal's included, opens its socket too. Details: [Real-time Streaming](../guides/real-time.md#who-may-subscribe-and-what-a-subscription-sees).

### Values in a subscription (**breaking**) {#values-in-a-subscription}

A subscription's rows have the SDK types of a query's ([Values in an answer](#values-in-an-answer)), on every subscription surface (table, named query, typed) and on every
wire (JSON, MessagePack, long-poll), in the snapshot rows and in each change's `Row`, `PreviousRow` and `Key`:

- a `Timestamp` is a `DateTime` of kind `Utc`, exact to the 100-ns tick, read from the ISO 8601 text the server writes;
- a `Date` is a **`DateOnly`** (an untyped `Date` cell was a UTC-midnight `DateTime`; a typed `DateTime` or `DateTimeOffset` property still takes it, at UTC midnight);
- a `Decimal(p,s)` is a `decimal` when `p ≤ 28` and a `Decimal128` past that, read from its string and never through a `double`;
- `"NaN"`, `"Infinity"` and `"-Infinity"` in a `Double` or `Float32` column are those values: a non-finite change no longer ends a subscription.

The server names a `Timestamp`, `Date`, `Decimal(p,s)` and array column in each message that carries it (and a 64-bit integer column when a value in it is past ±(2^53 − 1)), and the SDK reads
each message by its own names: a change after a resume (no snapshot) is typed, and a column dropped and made again as a number is a number. A null stays null; **a cell that is not its type's
form ends the subscription** with an `InvalidDataException` naming the column — a tick number in a `Timestamp` column, a day number in a `Date` column, a number in a decimal column are the
shapes older servers sent. No converter or option is needed. Wire detail:
[Real-time Streaming](../guides/real-time.md).

### Notices: `truncated`, `loaded` and `Ended` {#subscription-notices}

Besides snapshot and changes, a subscription delivers **notices** that name no row (ADR 0020 `CS-1` to `CS-6`): `horizon` and `range_delete` (a table with retention or a delete before a
time), and now `truncated` and `loaded`. A `SubscriptionEvent` has `IsHorizon`, `IsRangeDelete`, `IsTruncated` and `IsLoaded`, and on every notice `Ended`; a `truncated` and a `loaded` event
carry `Table`, and a `loaded` one the bulk load's `Job` id. A notice is sequenced and tokened like a change and replayed by a resume.

- **`truncated`**: a TRUNCATE committed. Every row you hold for the subscription is gone; the subscription goes on, and a later change applies as usual.
- **`loaded`**: a bulk-load job committed rows into `Table` (one notice per table the job wrote). No change event is sent for the rows, and the notice carries no row count: the subscription **ends**
  (`Ended` is always `true`), and the new snapshot holds the loaded rows.
- **`Ended`**: the server could not leave the subscription open (`loaded` always; `horizon` and `range_delete` when the subscription's `select` does not carry the notice's column under its own name;
  `truncated` is applied in place). It unregistered the subscription before it sent the notice. **The SDK subscribes again on its own, fresh** — no `resume_from`, no stream: an ended
  notice's `Version` is not a point to resume from, and a reconnect before the new snapshot resumes from nothing. Your enumerator yields the notice first, and the next event is the new
  `snapshot`: discard every row you hold when you see `Ended`. The shared subscriptions drop their snapshot (a joiner waits for the fresh one) and empty their held rows on a `truncated`.
- **`evt.Removes(row)`** says whether a held row is gone: true for every row on a `truncated` notice and on any notice that `Ended` the subscription; for a `horizon` or `range_delete` that did not end
  it, true for a row whose `Column` lies below `Horizon` (or is null there) or below `Before` (a null time was not deleted). A notice's time is the column's value form: a `Timestamp`
  notice carries a UTC `DateTime`, a `Date` column's notice (`ColumnType` is `"date"`) the first day at or after the cutoff.

```csharp
var held = new List<IReadOnlyDictionary<string, object?>>();
await foreach (var evt in client.SubscribeAsync(spec, ct: ct))
{
    if (evt.IsSnapshot) held = evt.Rows!.ToList();                    // replaces what you held, after an ended notice too
    else if (evt.IsTruncated || evt.IsLoaded || evt.IsHorizon || evt.IsRangeDelete)
        held.RemoveAll(row => evt.Removes(row));                      // a truncate or an ended notice removes every row
    else ApplyChange(held, evt);                                      // insert, update, delete, upsert
}
```

### Subscribing across partitions

On a partitioned table that requires a partition filter, a subscription that names no partition is refused with
`PARTITION_FILTER_REQUIRED`. (**breaking**) The waiver is a member of the spec, **`from.crossPartitionAccess`**, the only way to ask on a table
subscription: `Source.Table(t).WithCrossPartitionAccess()` in a spec, `RemoteTableQuery.WithCrossPartitionAccess()` on a table handle, or
`SubscribeOptions.CrossPartitionAccess` on any of them (the client writes it into the spec's `from`). Any of them asks; **none cancels another**. The waiver travels with the spec on the `subscribe` message and
again on every resubscribe after a reconnect (**BL-1227, 0.9.0**). A `cross_partition_access` member next to a `spec` is the retired shape and is refused
`QUERY_FORM_RETIRED`; only a **named** subscription still sends `cross_partition_access`.

```csharp
using Aouda.Abstractions.Query;
using Aouda.Abstractions.Streaming;
using Aouda.Client;
using static Aouda.Abstractions.Query.Ex;

// On the source of the spec
var spec = Query.From(Source.Table("orders").WithCrossPartitionAccess())
    .Where(Eq(Col("status"), Literal("open")))
    .Build();
await foreach (var evt in client.SubscribeAsync(spec, ct: ct))
{
    Console.WriteLine($"{evt.Type} v{evt.Version}");
}

// On a table handle, or in the options
await foreach (var evt in client.GetTable("orders").WithCrossPartitionAccess().SubscribeAsync(ct))
{
    Console.WriteLine($"{evt.Type} v{evt.Version}");
}
var options = new SubscribeOptions { CrossPartitionAccess = true };
await foreach (var evt in client.SubscribeAsync(spec, options, ct))
{
    Console.WriteLine(evt.Type);
}
```

**It is a cost waiver, not a grant.** It waives `PARTITION_FILTER_REQUIRED` and nothing else: the snapshot and every event are what the
rows the caller's `read` statements admit (a statement with no `where` admits every partition, those created later too; one whose
`where` names the partition column, only the partitions it admits). The data-plane listener ignores it. A server that has not taken Query-3 does not take
the `spec` form of a subscription at all ([compatibility](compatibility.md)). The flag itself writes nothing to the audit log; an
unconditional statement on a table other statements restrict is audited once per subscription
([Audit](../auth/authorization.md#audit)).

### Named queries and the flag

A named query that binds no partition key on a partitioned table is refused the same way, and takes the flag **per call**
(**BL-1227, 0.9.0**): `NamedQueriesApi.ExecuteAsync(…, crossPartitionAccess: true)`,
`new NamedQueryBatchInput(…, crossPartitionAccess: true)` for one batch item, and `SubscribeOptions.CrossPartitionAccess` on
`NamedQueriesApi.SubscribeAsync`. A batch has no batch-wide switch. The definition's author may set it on a
source of the definition, as a standing waiver (`from.crossPartitionAccess`): it counts on both listeners, where the call's flag counts on
the admin one only.

```csharp
var args = new Dictionary<string, object?> { ["status"] = "open" };

// ExecuteAsync(name, args, ct, orderByIndex, atLeast, crossPartitionAccess)
var open = await client.NamedQueries.ExecuteAsync(
    "orders_by_status", args, ct, crossPartitionAccess: true);

// BatchAsync: the flag is on the item
var slots = await client.NamedQueries.BatchAsync(
    new[]
    {
        new NamedQueryBatchInput("orders_by_status", args, crossPartitionAccess: true),
        new NamedQueryBatchInput("customer_card", new Dictionary<string, object?> { ["id"] = 7 }),
    },
    ct);

// SubscribeAsync: the flag is in the options
await foreach (var evt in client.NamedQueries.SubscribeAsync(
    "orders_by_status", args, new SubscribeOptions { CrossPartitionAccess = true }, ct))
{
    Console.WriteLine(evt.Type);
}
```

The rows are what the caller's `execute` statement admits, flag or not. The alternative is to bind the partition key in the definition's `where` clause: it
needs no flag and works on the data-plane listener, where the flag is ignored
([`crossPartitionAccess` on the data-plane listener](../guides/browser-tier-read-limits.md#crosspartitionaccess-on-the-data-plane-listener)).

### Many subscribers of one query share one subscription (**BL-1384, 0.11.0**)

Every `SubscribeAsync` on one `AoudaClient` shares by **(name, canonical arguments, options)**: the first opens the server subscription,
the next ones read the same stream, and the last one disposed closes it (one `unsubscribe`). A table subscribe shares by its canonical
spec (the same filter written with its members in another order is the same spec; the waiver is part of the spec). The options are part of the identity: `Conflate`,
`OrderByIndex`, `AtLeast` / `WaitMs` / `OnExceeded` and `CrossPartitionAccess`. There is **no opt-out**; for an independent stream, build
another `AoudaClient`. A subscribe with an explicit `SubscribeOptions.ResumeFrom` never shares.

```csharp
// Twenty widgets, one server subscription. Each consumer is attached once it has received its first
// event (its snapshot), so the counts are read only after all twenty have one.
var firstEvents = 0;
var allAttached = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
var widgets = Enumerable.Range(0, 20).Select(_ => Task.Run(async () =>
{
    var first = true;
    await foreach (var evt in client.NamedQueries.SubscribeAsync("quotes_by_ticker", args, null, ct))
    {
        if (first)
        {
            first = false;
            if (Interlocked.Increment(ref firstEvents) == 20) allAttached.TrySetResult();
        }
        Render(evt);
    }
})).ToArray();

await allAttached.Task;
Console.WriteLine($"{client.ActiveConsumers} consumers on {client.ActiveServerSubscriptions} server subscription(s)");
// prints: 20 consumers on 1 server subscription(s)
```

- **Each consumer has its own snapshot.** A subscriber that joins a subscription already open is handed the rows it holds as one
  synthetic `Snapshot` event (current version and token), then the live events. One that joins while the first snapshot is still arriving
  waits for it; one that joins while the connection is down waits until the resubscribe is sent. Events are shared **by reference**:
  rows are not copied per consumer, so do not mutate them.
- **One slow consumer does not slow the rest — and no consumer may stall without limit.** Each enumerator has a queue of 10 000
  events by default; (**BL-1421, 0.12.0**) `AoudaClientOptions.SubscriptionConsumerQueueCapacity` (default `10_000`, validated `>= 1` when the
  client is built) sets it for every subscription on the client, and `SubscribeOptions.ConsumerQueueCapacity` overrides it for one subscription
  (also validated `>= 1`). The capacity is **not part of the sharing identity**: subscribes that differ only in it still share one server
  subscription, each with its own queue. One that falls further behind (a long pause, a slow handler through a burst) ends with an `AoudaRequestException` whose
  `ErrorCode` is `CLIENT_CONSUMER_OVERFLOW` and leaves; the others and the server subscription go on. **This holds for a subscription
  nobody shares as well**: before this train the client buffered without limit, now a single consumer that cannot keep up is ended with
  that error (no resume: subscribe again for a new snapshot), and the server subscription is closed when it was the last. Catch it
  where you read the stream if a burst of more than the capacity between two reads is possible. (**BL-1421, 0.12.0**) The message says what happened
  and the recovery: `The subscription consumer fell behind: <capacity> events were queued unread. It was removed from the shared subscription; the
  other consumers are unaffected. There is no resume: subscribe again to get a fresh snapshot. To tolerate a longer stall, raise
  AoudaClientOptions.SubscriptionConsumerQueueCapacity (client-wide) or SubscribeOptions.ConsumerQueueCapacity (this subscription); or read faster.`
- (**MemExact, next train**) **A snapshot is held to `MaxResultBytes`.** It is handed over whole (one `Snapshot` event, which the shared subscription keeps for a
  joiner), so its pages' data bytes are counted as they arrive; past the bound the subscription ends with an `AoudaException` whose
  `ErrorCode` is `RESULT_TOO_LARGE`, naming the bytes and the bound, instead of buffering without end. Narrow the subscription (`where`,
  `limit`) or raise the option.
- **A joiner may get a subscription of its own.** The shared subscription keeps at most 100 000 rows (a fixed SDK limit that equals the server's default `MaxSnapshotRows`; changing the server key does not change it) to
  seed joiners. Beyond that, or when it cannot keep them exact (the SDK learns the key columns from the first `delete` it receives, so a
  projection that leaves out the primary key, a table without one, rows equal in every column, an `upsert` before any delete (the
  server sends no previous row with one), or a change it cannot match, cannot be kept), a later subscriber opens its own server
  subscription instead; later subscribers may share that one in turn, so for such a table the sharing ratio stays near 1. Nothing is
  lost: the subscribers already reading are unaffected.
- **Snapshot warnings are raised once per server snapshot** (to the client's `NamedArtifactWarning` sink), not once per consumer: a
  subscriber that joins later is not told again.
- **Resuming from a point you hold** (a pair, it was a `long`). `SubscribeOptions.ResumeFrom` takes a
  `SubscriptionResumePoint(Stream, Version)` — the `ResumePoint` of the last event you saw (every `SubscriptionEvent` names its `Stream`,
  the change stream its `Version` is a number of) — and sends `resume_from` with `resume_stream` on the first subscribe, so the stream
  continues from there. The server answers with a snapshot when it cannot resume — and always when the stream is not the one the
  database's engine has now (a restart, a restore, a replacement): the first event is then a snapshot, otherwise a change. (**Freeze-1, next train**) That
  snapshot says why: `SubscriptionEvent.ResumeNotServed` (and `SubscriptionEvent<T>.ResumeNotServed`) is the server's reason —
  `RESUME_STREAM_NOT_CURRENT`, `RESUME_EXPIRED` (the server's replay window, 60 s / 10 000 events per table, no longer holds the point)
  or `RESUME_EMBARGOED` — on the snapshot that answered a resume it did not serve (yours, a reconnect's or a `gap`'s), and null on every
  other event. Read it as a string: a later server may name another reason. A `SubscriptionResumePoint` with an empty stream or a
  negative version is refused by the server (`AoudaRequestException`, `INVALID_REQUEST`). A subscribe
  with a `ResumeFrom` never shares a server subscription: it continues its own stream, and one reconnect before its first event resumes
  from the same point.
- **A reconnect resubscribes once per shared subscription** (with `resume_from` and the stream), however many consumers it has, over the
  WebSocket and the long-poll transport alike; with no stream known it subscribes fresh. A snapshot is never dropped for its version (a
  new stream's are lower). A server error, a refused subscribe included, reaches every consumer of that subscription.
- **A subscribe or a write stream opened while the long-poll session is lost** waits for the session the reconnect opens and goes out
  there, once (it was posted to the lost session and failed at once). A send the server answers `404` (the session
  gone, the message not taken) is sent again on the next session.
- `AoudaClient.ActiveConsumers` and `AoudaClient.ActiveServerSubscriptions` give the sharing ratio.

### Limits, refusals and reconnects (**BL-1383, 0.11.0**)

- **The identity's connection limit is terminal.** A streaming connection refused because the identity already holds
  `Aouda:WebSocket:MaxConnectionsPerIdentity` connections (`IDENTITY_CONNECTION_LIMIT_EXCEEDED`: an `auth_error` on the WebSocket, HTTP 429
  on long-poll `connect`) throws `AoudaConnectionLimitException`. The SDK does not retry in a loop and does not fall back to long-poll
  (its sessions count too). If a connection that was up is refused on its reconnect, every consumer of every subscription on it ends
  with that exception. Close a connection the identity no longer needs, or share one `AoudaClient`, then subscribe again. The global
  pool's `CONNECTION_LIMIT_EXCEEDED` is not this: it is retried.
- **Reconnects back off.** The delay between reconnects grows (from 1 second, doubling, capped at 30 seconds; not configurable through the public API) and starts
  over only after a connection has stayed up for 10 seconds, so a server that authenticates and then closes is not hammered.
- **A rate-limited subscribe is retried.** When the per-identity subscribe-rate bound refuses a subscribe (`SUBSCRIBE_RATE_EXCEEDED`),
  the SDK waits the server's `retry_after_ms` and sends it again, at most three times, then ends every consumer of that subscription with
  `AoudaSubscribeRateLimitException` (`RetryAfter` holds the last wait). A reconnect that resubscribes many shared subscriptions is
  spaced (the first 100 at once, then 28 a second).
- **A subscription whose database is replaced subscribes again**. When the server ends it with
  `SUBSCRIPTION_DATABASE_REPLACED` — its database was restored, unquarantined, dropped and created, or replaced by a replica's
  checkpoint — the enumerator subscribes again with no `resume_from` and without the consistency token it had stored, and yields the new
  engine's rows as a snapshot event, then its changes, though their versions are lower. At most five attempts between two snapshots that
  land (after 0, 250, 500, 1000 and 2000 ms), then the `AoudaRequestException` with the code ends it. A consumer that joins a shared
  subscription meanwhile waits for the new snapshot. `DATABASE_QUARANTINED` and `DATABASE_NOT_FOUND` end it with their code. See
  [When the database is replaced](../guides/real-time.md#when-the-database-is-replaced).
- **A subscription whose materialized query is not ready, or whose result was replaced, subscribes again**. A
  subscribe refused `MQ_NOT_READY` (the query is still building) or `MQ_RESULT_REPLACED` (its result was replaced while the snapshot was
  starting; nothing was read) is sent again, fresh, after 250, 500, 1000, 2000 and 4000 ms — five times for each code between two
  snapshots that land —, then the `AoudaRequestException` with the code ends it. Before, the first refusal ended the subscription.
- **A subscription that an `Ended` notice closed subscribes again**: the server unregisters the subscription before it sends the notice, so its place under
  the per-connection and per-identity caps is free and the new subscribe cannot meet `SUBSCRIPTION_LIMIT_EXCEEDED` for its own sake. It is sent fresh (no `resume_from`), and
  a consumer that joins the shared subscription meanwhile waits for the new snapshot. See [Notices](#subscription-notices).
- **A stream's refusal carries the `Path`** of the spec member at fault, as an HTTP one does: an `AoudaRequestException` with the server's `ErrorCode` and `Path`
  (`QUERY_STAGE_NOT_SUBSCRIBABLE` at `/spec/group`). A subscription's filter is checked by the spec's own rules, so a bad operand is the spec's code.
- **A long-poll reconnect never stalls on its own resubscribe**: when the session the reconnect opened is gone
  again before a subscription is resubscribed (the server restarted, or released it), the transport reconnects once more and resubscribes it
  there. Before, that resubscribe waited for a reconnect only the waiting transport could make, and every subscription and write stream on
  it waited until the client was disposed.
- **`client.ServerLimits`** holds what the server sent in `auth_ok`: `MaxSubscriptionsPerConnection`, `MaxSubscriptionsPerIdentity`,
  `MaxConnectionsPerIdentity`, `SubscribeBurst`, `SubscribeRefillPerSecond`, `ProtocolVersion` (`5`, **MqConverge, next train**; `4` in 0.19.0 — the same number as the HTTP header's;
  an `auth_ok` of another version, or none, ends the connect with `AoudaProtocolVersionException`) and `Capabilities`. It is `null` before the
  first WebSocket connection, over long-poll, and against a server that does not send them. `SUBSCRIPTION_LIMIT_EXCEEDED` reaches you
  as an `AoudaSubscriptionLimitException` (an `AoudaRequestException`, not a connection error) with the server's message, which names the cap
  and what raises it.

### When the user changes

A realtime connection belongs to the principal that opened it (the token's issuer and subject): what is subscribed on it was read as that
principal. So when another principal's session replaces the one the client holds — `SignInAsync`, `SignUpAsync`, `ExchangeCodeAsync` or
`SignInWithOidcAsync` as another user, or a sign-in on a client made with a key — or the session ends — `SignOutAsync` (local or global scope),
a refresh the server refuses for good — everything realtime of the earlier session ends, at once and by name, on the WebSocket and on long-poll,
whatever the connection is doing (open, connecting, falling back, waiting to reconnect):

- Every subscription's enumerator (table, typed table, named query) throws `AoudaSessionReplacedException` with `ErrorCode`
  `AUTH_SESSION_REPLACED`; its message says whether the session was replaced or ended. Events it had queued and you had not read are
  **not** handed out, and it is not resumed.
- A write stream's `WriteAsync` and `CloseAsync` throw the same exception; its `DisposeAsync` does not. Nothing more is sent for it.
- A subscribe or an `OpenWriteStreamAsync` that was still connecting throws it too.
- What you make from then on — in a `TokensChanged` handler, after `SignInAsync` returned — is on a new connection, as the user signed in
  then, and shares nothing with what there was (a shared subscription of the same query is a new one). After a sign-out, with nobody signed
  in, it is refused as any realtime call without a credential is.

The same user's new token — a refresh, a repeat `SignInAsync` of the same user, an OIDC re-exchange — ends nothing: the connection is
re-authenticated with it (`re_auth`), over long-poll too. The rows your code already took from an enumerator are yours to clear. The exception
is not an authentication failure — nothing was refused — so do not answer it by signing the user out: subscribe again if somebody is signed
in. When the server ends a session first (a sign-out elsewhere, a revoked key: it checks an open connection every heartbeat), the
subscriptions end with its `AoudaAuthenticationException` (`AUTH_CREDENTIAL_REVOKED`) and the client does not reconnect them under another
token: handle both. An access token that **expires** on an open connection is not an end: the server closes the session with
`AUTH_CREDENTIAL_EXPIRED` when nothing renewed the token (an application that only subscribes makes no call that refreshes it), and the client
reconnects with a refreshed token, as the same user, and its subscriptions resume; only a credential that cannot be renewed (a key past its
expiry, a refresh the server refuses) ends them.

```csharp
async Task BindAsync(CancellationToken ct)
{
    try
    {
        await foreach (var change in client.GetTable("orders").SubscribeAsync(ct))
            Apply(change);
    }
    catch (AoudaSessionReplacedException)
    {
        ClearOrders();               // what the earlier user saw is not the next one's
        if (signedIn)                // your application's own state: somebody is signed in now
            _ = BindAsync(ct);       // a new subscription, on a new connection, as that user
    }
}
```

The same rule holds for what is not realtime. **A bulk load, a `BulkLoadJobsAsync` sequence and an `IBatchWriter` belong to the user they were
made by** (a load: when it is called; a writer: when it is created; with nobody signed in then, the first user a request of it carries): none of
their requests — a job's `:begin`, its `:append`s, its commit or abort, a writer's batch — goes out as another user. The load or the sequence
throws `AoudaSessionReplacedException` (`AUTH_SESSION_REPLACED`), the jobs it already committed stay committed and their handles were
yielded; the writer faults with it (inside `BatchWriterFaultedException`), counts its queued rows failed and accepts no more —
`ContinueOnError` does not continue past it. A job the server has begun and that no request finishes is aborted by the server at its idle
timeout. **A call is sent in the session it was made in**: a call that waited for a token refresh while another user
signed in, and a call the server refused `401` after the session was replaced, are not sent (again) with the new user's token — they throw
`AoudaSessionReplacedException` with `ErrorCode` `AUTH_REFRESH_SUPERSEDED`, unsent; a retry (`RetryPolicy`) is not repeated once the session
changed, and the call throws the failure its last attempt got. `SignOutAsync` signs out the session it was called in: it sends that session's
token and clears only that session, so a sign-in that completed while it was under way stays signed in. **`Auth.RefreshAsync()` refreshes the
session it was called in**: when another user signed in, or the session was signed out, while it was under way, it
throws `AoudaSessionReplacedException` (`AUTH_REFRESH_SUPERSEDED`) and the session held now is unchanged; before, it returned the other user's
access and refresh token. A repeat sign-in of the same user meanwhile still answers that session's pair. This holds on a client built on your
own `HttpClient` too: a load, a load sequence and an `IBatchWriter` made before a sign-in as another user send nothing
with that user's header.

---

## 8b) Which databases a sign-in opens (**BL-1018, 0.9.0**)

Omit `databases` and the session has no database limit (**BL-1464, 0.16.0**). `SignInAsync(email, password, deviceInfo, databases)` limits the session to the databases you name. An empty list, a blank name, or a name the auth database does not govern is refused (`AoudaRequestException`, `400 INVALID_REQUEST`). Native sign-in limits the same way
with `AuthorizationCodeRequest.Databases`. The token's `aud` lists the limit and its `iss` is the auth database's URL.

```csharp
// One sign-in for the two apps this front end serves
await client.Auth.SignInAsync("alice@example.com", password, deviceInfo: "Alice's laptop",
    databases: new[] { "orders", "reports" });
```

A token used at a database outside its allowance is `403 AUTH_POLICY_DENIED` with remedy `none` and `reason: credential-limit` (**BL-1464, 0.16.0**). `AUTH_DATABASE_NOT_IN_ALLOWANCE` is not produced. A **refresh** refused for that limit ends
the client's session like `AUTH_REFRESH_TOKEN_INVALID`: the SDK clears its tokens and raises `TokensChanged` with `SignedOut`, and the
realtime transports stop reconnecting — sign in again for that database. See
[Sessions](../reference/http-api.md#sessions).

### MFA and password reset (**Hub-1, next train**)

A password sign-in of an account that holds an active factor answers an `aal1` session with `MfaRequired = true` and `MfaFactors`
(`Aouda.Client.Access.MfaFactor`: `Id`, `Type`, `MaskedPhone`, `Status`, `CreatedAt` as a `DateTimeOffset`; the one factor type since
(**Freeze-1, next train**), which `ListFactorsAsync` and the administrator's `Access.ListMfaFactorsAsync` answer too — `Aouda.Client.Auth.MfaFactor`,
whose `CreatedAt` was a `DateTime`, is deleted). Step it up with a challenge and a code; `VerifyFactorAsync` adopts the new
`aal2` session and raises `TokensChanged` with `SignedIn`, as `SignInAsync` does:

```csharp
var result = await client.Auth.SignInAsync("alice@example.com", password);
if (result.MfaRequired)
{
    var challenge = await client.Auth.ChallengeFactorAsync(result.MfaFactors![0].Id);
    await client.Auth.VerifyFactorAsync(challenge.ChallengeId, codeFromTheAuthenticatorApp, deviceInfo: "Alice's laptop");
}

// Enrol a TOTP factor (needs an aal2 session): show TotpUri as a QR code, and the recovery codes once
var enrolment = await client.Auth.EnrollTotpFactorAsync();
var first = await client.Auth.ChallengeFactorAsync(enrolment.FactorId);
await client.Auth.VerifyFactorAsync(first.ChallengeId, firstCode); // activates the factor
var factors = await client.Auth.ListFactorsAsync();
await client.Auth.RemoveFactorAsync(enrolment.FactorId);          // needs an aal2 session too
```

An `aal1` session's `EnrollTotpFactorAsync` or `RemoveFactorAsync` throws `AoudaAuthenticationException` with `ErrorCode`
`AUTH_MFA_STEP_UP_REQUIRED`. `RequestPasswordResetAsync(email)` asks for a code by e-mail and completes the same way whether or not the address
is known; `ResetPasswordAsync(email, code, newPassword)` sets the password, ends every session of the user and adopts the new one (an `aal1`
session when the user holds an active factor: check `ListFactorsAsync()` and step up). A wrong or spent code throws with
`AUTH_RESET_TOKEN_INVALID`, `AUTH_RESET_TOKEN_EXPIRED` or `AUTH_RESET_TOKEN_EXHAUSTED`. These seven calls are for an app's users: a
client built with a key and holding no session, and a client of the server's own auth, throw `InvalidOperationException` before any
request. No exception they
throw carries the code, the password or the session's token. `TotpEnrollment.ToString()` leaves out the URI, the secret and the
recovery codes.

---

## 8c) Formula tables (**ADR 0072, 0.14.0**)

A table with an `Expression` column is a [formula table](../guides/formulas.md): in a row whose formula is null the value column is an
**input**, written like any value; in a row with a formula the server computes the value and keeps it current, and a hand-written value
there is refused. Everything is the table API — create, insert, update, read, subscribe. The SDK adds a formula builder (`FormulaExpr`),
the value type of an Expression column (`Formula`), `ExplainAsync` and typed errors. A whole model, step by step:
[Build a live financial model](../guides/financial-model.md).

```csharp
using Aouda.Client;
using Aouda.Client.Formulas;
using Aouda.Protocol.Schema;   // CreateTableRequest
using static Aouda.Client.Formulas.FormulaExpr;

await client.Schema.CreateTableAsync(new CreateTableRequest
{
    Database = client.DatabaseName,
    Name = "pnl",
    Columns =
    [
        new() { Name = "Field", Type = "String", PrimaryKeyOrder = 1 },
        new() { Name = "Period", Type = "Int64", PrimaryKeyOrder = 2 },
        new() { Name = "value", Type = "Decimal", Precision = 18, Scale = 2, IsNullable = true },
        new() { Name = "formula", Type = "Expression", Drives = "value" },
    ],
});

var pnl = client.GetTable("pnl");
await pnl.InsertAsync(new List<Dictionary<string, object?>>
{
    new() { ["Field"] = "Revenue", ["Period"] = 2026L, ["value"] = 1000m },   // input rows
    new() { ["Field"] = "Cost", ["Period"] = 2026L, ["value"] = 600m },
    new() { ["Field"] = "Profit", ["Period"] = 2026L,                          // formula rows
            ["formula"] = Formula.From(Sub(CellHere("value", ("Field", "Revenue")), CellHere("value", ("Field", "Cost")))) },
    new() { ["Field"] = "Margin", ["Period"] = 2026L,
            ["formula"] = Formula.From(Round(Div(CellHere("value", ("Field", "Profit")), CellHere("value", ("Field", "Revenue"))), 2)) },
});

var rows = (await client.QueryAsync(Query.From("pnl").Where(Eq(Col("Period"), Literal(2026L))).Build())).ToRows();   // Profit 400.00, Margin 0.40
var profit = Formula.FromValue(rows.Single(r => (string)r["Field"]! == "Profit")["formula"]);   // null for an input row
```

- **References.** `CellHere(column, key…)` reads a row of the formula's own table; `Cell(table, column, key…)` a row of another table;
  `Col(column)` a column of the formula row itself. A key is the table's full primary key, but a key column you leave out is taken from the
  formula row's own key — above, `Period` — so one formula serves every period. The functions are `Add Sub Mul Div`, `Min Max Abs`,
  `Eq Ne Gt Gte Lt Lte`, `If And Or Not`, `Round Coalesce Concat Cast`, and `Lit` for a constant. A division of two `Decimal(18,2)` values
  computes six places: `Round(…, 2)` it to put it in a `Decimal(18,2)` column, or the write is refused (`FormulaErrorKind.Invalid`).
- **A formula in a row** is a `Formula` (`Formula.From(node)`, or the node itself, which converts): it is sent as its JSON object. Write
  `null` to make the row an input again. Read one back with `Formula.FromValue(row["formula"])`, which takes the formula's text (what a
  `ToListAsync` row carries: the read uses column-batch frames) or its JSON object (what a subscription row carries). Two formulas compare
  equal when their JSON trees are, property order aside; numbers compare as written (`1` is not `1.0`).
- **Reads wait for the values.** The client presents its last write's consistency token, and a token read of a formula table waits for the
  server's formula maintainer — up to the server's default 250 ms; past that the read is refused `409 TOKEN_UNSATISFIED` (an
  `AoudaRequestException`, `ErrorCode == ErrorCodes.TokenUnsatisfied`, not retried): read again, in a short bounded loop. There is no
  per-read wait option.
- **A cell with no value is null** — a division by zero, an overflow, a value the column cannot hold, a refused value, a broken reference.
  Map a formula table's value column to a **nullable** property (`decimal?`): the typed read gives a non-nullable property its type's
  default for a null, so a failed cell would read as `0` (BL-1492). A typed (POCO) table maps the value column and marks the Expression
  column `[AoudaIgnore]`.
- **Why a cell has the value it has:** `await pnl.ExplainAsync("value", ("Field", "Margin"), ("Period", 2026L))` (or with a key dictionary,
  on a typed table too) re-evaluates the cell and returns a `FormulaExplainResponse`: its `Kind`, `Formula`, each of its `References` with
  its resolved key and current value, the `Value` or the `Reason` it has none, the `StoredValue`, and the cells that read it (`ReadBy`) —
  only what the caller may read. These values are handed on as the server sent them, and a decimal is its **string at the column's scale** (`"0.00"`, `"-830.00"`),
  never a number; a read through `QueryAsync` gives a `Decimal(18,2)` value as a `decimal`, and a driven column typed wider than 28 digits as a `Decimal128` (see [Values in an answer](#values-in-an-answer)).
- **Subscribing** is the ordinary `SubscribeAsync` on the table: after an input edit it yields the input's change and then each formula row
  that changed, once. A subscription row's `Timestamp`, `Date` and decimal cells are typed as a query's are ([Values in a subscription](#values-in-a-subscription)); its other cells, a formula's JSON
  object included, are `JsonElement`s.

**Typed errors** (namespace `Aouda.Client`). Each derives from the exception its status already mapped to, so an existing handler keeps
catching it:

| Code (status) | Exception |
|---|---|
| `FORMULA_COLUMN_INVALID`, `FORMULA_INVALID`, `FORMULA_REFERENCE_INVALID`, `FORMULA_REFERENCE_NOT_PRIMARY_KEY`, `FORMULA_CYCLE`, `FORMULA_DEPTH_EXCEEDED`, `FORMULA_LIMIT_EXCEEDED`, `FORMULA_OVERRIDE_INVALID`, `FORMULA_EVALUATE_TOO_LARGE`, `SCENARIO_TABLE_INVALID` (400); `FORMULA_REFERENCE_NOT_READABLE` (403); `FORMULA_VALUE_WRITE_REFUSED`, `FORMULA_TABLE_REFERENCED`, `SCENARIO_LIVE_LIMIT` (409) | `AoudaFormulaRefusedException` (an `AoudaRequestException`), with `Kind` a `FormulaErrorKind`: `ColumnInvalid`, `Invalid`, `ReferenceInvalid`, `ReferenceNotPrimaryKey`, `Cycle`, `DepthExceeded`, `LimitExceeded`, `OverrideInvalid`, `EvaluateTooLarge`, `ScenarioTableInvalid`, `ReferenceNotReadable`, `ValueWriteRefused`, `TableReferenced`, `ScenarioLiveLimit` |
| `FORMULA_TOKEN_REQUIRES_PRIMARY` (421) | `AoudaFormulaTokenRequiresPrimaryException` (an `AoudaMisdirectedRequestException`): read from the primary |
| `FORMULA_NOT_MAINTAINED` (503) | `AoudaFormulaNotMaintainedException` (an `AoudaServiceUnavailableException`): **not retried** and not counted against the circuit breaker; it is the node's state, not overload. Also what a replica answers to an evaluation |

### What-if evaluation {#what-if-evaluation-bl-2063-next-train}

`client.EvaluateAsync(…)` answers *what would change if these cells held these values?* and **writes nothing** — no row, no event, no
consistency token moves ([the guide](../guides/formulas.md#what-if-evaluate-without-writing); the route and every field:
[HTTP reference](../reference/http-api.md#evaluate-a-what-if-formula-cells)). It is a call of the database client, not of a table, because an
override may name any table. On the `pnl` model above:

```csharp
using System.Text.Json;
using Aouda.Client.Formulas;

// One draft (the keystroke): every override of the set applies together, against the stored values.
var answer = await client.EvaluateAsync(
[
    FormulaOverride.Of("pnl", "value", 1500m, ("Field", "Revenue"), ("Period", 2026L)).WithBasedOn(1000m),
]);

foreach (var cell in answer.Changed)                       // every formula cell whose value, or reason for none, would change
    Console.WriteLine($"{cell.Table} {cell.Key["Field"]}: {cell.Stored} -> {cell.Value} {cell.Reason}");   // Profit: 400.00 -> 900.00; Tax: 88.00 -> 198.00
foreach (var o in answer.Overrides)                        // one per override, in order
    Console.WriteLine($"{o.Column} was {o.Stored}; stale: {o.Stale}; typed over a formula: {o.FormulaCell}");

// Two drafts side by side, each cell explained as this evaluation computed it.
var both = await client.EvaluateAsync(
    [
        new FormulaSet("low",  [FormulaOverride.Of("pnl", "value", 900m,  ("Field", "Revenue"), ("Period", 2026L))]),
        new FormulaSet("typed", [FormulaOverride.Of("pnl", "value", 500m,  ("Field", "Profit"),  ("Period", 2026L))]),   // typing over a formula
    ],
    new FormulaEvaluateOptions { Explain = true });
var tax = both.Sets.Single(s => s.Name == "typed").Changed.Single();   // Tax: 88.00 -> 110.00, with its references
```

- **Overrides.** `FormulaOverride.Of(table, column, value, (keyColumn, keyValue)…)`, or `new FormulaOverride(table, key, column, value)` with a
  key dictionary: the row's **full** primary key. `null` is a value (the column becomes null in this evaluation). `.WithBasedOn(x)` says what the
  stored value was when the draft began: the answer then says `Stale` (`true` when the stored value is no longer `x`, `false` when it is);
  `.WithBasedOn(null)` says it was null; **not calling it says nothing** and `Stale` is `null`. An override is immutable: `WithBasedOn`
  returns a copy.
- **Values.** Give the value as the column holds it: a `decimal` (or a `Decimal128` past its range) for a `Decimal` column — the answer's
  `JsonElement` sent back as it is works too — and never more decimals than the column's scale: nothing is rounded. A `double.NaN` is sent as the text `"NaN"` and judged by the server.
- **The answer.** `FormulaEvaluateSetResponse` — `Name`, `Position` (a consistency token's text), `Changed` (`Table`, `Key`, `Column`, `Stored`,
  `Value`, `Reason`, `Withheld`, `Explain`) and `Overrides` (`Table`, `Key`, `Column`, `Value`, `Stored`, `Stale`, `FormulaCell`). The several-set
  overload answers a `FormulaEvaluateResponse` with `Sets`, one per set, in order. `Stored`, `Value` and the key values are `JsonElement`s written by the
  cell's type, as `explain` writes them: a `Decimal` is a **string at the column's scale** (`"400.00"`;
  `Decimal128.Parse(element.GetString())` reads every digit of a `Decimal(38,4)`), a `Date` ISO text. `ScenarioOverrideSetAnswer` and
  `ScenarioKeepAnswer` write theirs the same way. A
  `Value` is null when the cell would have none, with a `Reason` when something went wrong (`"division by zero."`).
- **Always the primary.** The client's read preference does not apply: a replica refuses an evaluation, so the call goes to the primary. It
  presents the client's stored consistency token like a read, so it **waits for the formula maintainer** to have recomputed up to your last
  write (up to the server's default wait; past it `409 TOKEN_UNSATISFIED`, read again as for any formula read). It resends on a transient
  failure, which is harmless: it writes nothing. An answer with another number of sets than were asked is an `AoudaException`.
- **Security is the server's.** A cell that reads a row the caller may not read is `Withheld` with no `Stored`, `Value` or `Reason`; an override on
  a row the caller may not read is `OverrideInvalid`, exactly as a missing row is; an override naming a **table** the caller may not read is that
  table's policy refusal (`403 AUTH_POLICY_DENIED`), as a read of it is.

### Stored scenarios {#stored-scenarios-bl-2063-next-train}

`client.Scenario(table, name)` is a draft the database keeps — the rows of a **scenario table** that carry one scenario's name — with four calls
that map one to one onto the routes ([the guide](../guides/formulas.md#scenarios-a-draft-the-database-keeps); every field:
[HTTP reference](../reference/http-api.md#scenarios-set-evaluate-discard-and-keep)). It is a name, not a connection: nothing is sent until you call
one of them. The scenario table is declared with `Scenarios = true` on the `CreateTableRequest` and the seven fixed columns (`scenario`, `key`,
`table`, `column`, `value`, `basedOn`, `basedOnKnown`):

```csharp
using Aouda.Client.Formulas;
using Aouda.Protocol.Schema;

await client.Schema.CreateTableAsync(new CreateTableRequest
{
    Database = client.DatabaseName, Name = "drafts", Scenarios = true,
    Columns =
    [
        new() { Name = "scenario", Type = "String", PrimaryKeyOrder = 1 }, new() { Name = "key", Type = "String", PrimaryKeyOrder = 2 },
        new() { Name = "table", Type = "String", PrimaryKeyOrder = 3 }, new() { Name = "column", Type = "String", PrimaryKeyOrder = 4 },
        new() { Name = "value", Type = "String" }, new() { Name = "basedOn", Type = "String", IsNullable = true },
        new() { Name = "basedOnKnown", Type = "Bool" },
    ],
});

var plan = client.Scenario("drafts", "plan");

// Set: each override is stored with the stored value, as you read it, recorded as its basedOn (no WithBasedOn here).
var set = await plan.SetAsync(
[
    FormulaOverride.Of("pnl", "value", 1500m, ("Field", "Revenue"), ("Period", 2026L)),
    FormulaOverride.Of("pnl", "value", 700m, ("Field", "Profit"), ("Period", 2026L)),     // typing over a formula: set.Overrides[1].FormulaCell
    FormulaOverride.Of("capex", "value", 130000m, ("Item", "Pump")),
]);

// Evaluate the stored scenario, with an unsaved edit on top (it wins on the same cell). Nothing is written.
var answer = await plan.EvaluateAsync([FormulaOverride.Of("pnl", "value", 640m, ("Field", "Cost"), ("Period", 2026L))]);
foreach (var o in answer.Overrides.Where(o => o.FromScenario && o.Stale == true))
    Console.WriteLine($"{o.Table}.{o.Column} moved under the draft: it was based on another value than {o.Stored}");
foreach (var gone in answer.Invalid ?? [])                 // stored overrides that name no cell today; the rest was evaluated
    Console.WriteLine($"{gone.Table} {gone.Key}: {gone.Reason}");

// Low and plan side by side: a set that names a scenario.
var both = await client.EvaluateAsync(
    [FormulaSet.OfScenario("drafts", "low", name: "low"), FormulaSet.OfScenario("drafts", "plan", name: "plan")]);

// Keep: one conditional write per override, as you. NOT ATOMIC: read every answer.
var kept = await plan.KeepAsync();
foreach (var o in kept.Overrides)
    Console.WriteLine($"{o.Table} {o.Column}: {o.Outcome} {(o.FormulaRemoved ? "(formula removed)" : "")} {o.Code} {o.Reason}");
foreach (var gone in kept.Invalid)
    Console.WriteLine($"{gone.Table} {gone.Key}: no longer names a cell ({gone.Reason})");

await client.Scenario("drafts", "low").DiscardAsync();     // deletes that scenario's rows only; answers RowsDeleted
```

- **`SetAsync`** takes `FormulaOverride`s **without** `WithBasedOn` (an `ArgumentException` before anything is sent: the server records the stored
  value, so the draft knows what it started from). One call is one write: any refused override writes nothing. Setting a cell again re-bases it
  and replaces its row. It answers a `ScenarioSetResponse`: each override with its `BasedOn` (`null` is a stored null) and `FormulaCell`.
- **`EvaluateAsync`** is the [what-if](#what-if-evaluation-bl-2063-next-train) of the stored scenario: `FromScenario` marks the stored overrides, `Stale`
  follows the recorded `basedOn`, `Invalid` lists stored overrides that name no cell today (`null` when none). `FormulaSet.OfScenario(table,
  scenario, unsaved, name)` is the several-scenarios form for `client.EvaluateAsync(sets)`.
- **`KeepAsync` is not atomic.** There is no transaction: each override is its own conditional write, answered on its own in a
  `ScenarioKeepResponse` — `Overrides` (`Outcome` `ScenarioKeepAnswer.Kept`, `.Stale` or `.Refused`; `Stored`, `Written`, `FormulaRemoved`,
  `Unconditional`, `Code`, `Reason`) and `Invalid`. A `Stale` or `Refused` override **stays in the scenario**; others may read figures computed from
  a partly kept scenario; a Keep that fails midway leaves the overrides it kept kept. **Keep again continues** and never writes a value twice.
  Check the answer: a Keep that returns has not necessarily kept everything. A Keep that **fails after some of its writes landed** is
  `500 WRITE_APPLIED_RESPONSE_FAILED` (an `AoudaException` with that `ErrorCode` and `StatusCode` 500): the earlier writes are applied, it is **not**
  re-sent for you — call `KeepAsync` again. One that fails before any write is a capacity refusal the SDK re-sends.
- **Writes are never re-sent after an outcome that proves nothing** (a timeout, a connection lost after the request went out, a plain 503): the
  call throws, and you call it again. That is safe for `KeepAsync` and `DiscardAsync`, by the design above; **not blindly for `SetAsync`**: a set
  that landed and is sent again re-bases each override on the value stored *then*, so a change another writer made in between becomes what the
  draft "started from" and Keep would overwrite it. Read the scenario's rows (an ordinary query) to see whether the set landed before setting
  again. A capacity refusal the server did not apply is retried. An evaluation writes nothing and is re-sent on a transient failure as before.
- **Security is the server's:** the scenario is the rows of the table *you* may read, written and deleted under *your* statements; **two callers'
  private drafts with the same scenario name share each cell's row**, so the second caller's `SetAsync` of a held cell is `403 AUTH_ROW_DENIED`
  (name private drafts apart); a table that is not a scenario table is `AoudaFormulaRefusedException` with `Kind` `ScenarioTableInvalid` from
  `SetAsync`, `DiscardAsync` and `KeepAsync`, and `OverrideInvalid` from `EvaluateAsync` (the evaluation's refusal of a set).

### Live scenarios {#live-scenarios-bl-2063-next-train}

A **live** scenario table is one whose scenarios the formula maintainer keeps **computed**, in a values table you read and subscribe to like any table
([the guide](../guides/formulas.md#live-scenarios-the-values-table); every wire fact is in the [HTTP reference](../reference/http-api.md#live-scenario-tables)). The handle above is
unchanged — `SetAsync`, `EvaluateAsync`, `DiscardAsync`, `KeepAsync` — and the SDK adds the declaration, the values table's typed row and one typed refusal. Create the values table first, then
declare the scenario table live with it:

```csharp
await client.Schema.CreateTableAsync(new CreateTableRequest
{
    Database = client.DatabaseName, Name = "casevalues",
    Columns =
    [
        new() { Name = "scenario", Type = "String", PrimaryKeyOrder = 1 }, new() { Name = "key", Type = "String", PrimaryKeyOrder = 2 },
        new() { Name = "table", Type = "String", PrimaryKeyOrder = 3 }, new() { Name = "column", Type = "String", PrimaryKeyOrder = 4 },
        new() { Name = "value", Type = "String", IsNullable = true }, new() { Name = "reason", Type = "String", IsNullable = true },
    ],
});
await client.Schema.CreateTableAsync(new CreateTableRequest
{
    Database = client.DatabaseName, Name = "cases", Scenarios = ScenariosDeclaration.LiveInto("casevalues"),
    Columns = [/* the seven columns of a scenario table, as above */],
});

await client.Scenario("cases", "low").SetAsync([FormulaOverride.Of("pnl", "value", 900m, ("Field", "Revenue"), ("Period", 2026L))]);

// the read carries the client's consistency token from the set, so it waits for the maintainer
var rows = await client.GetTable<ScenarioValueRow>("casevalues").Where(Ex.Eq(Ex.Col("scenario"), Ex.Literal("low"))).ToListAsync();
foreach (var r in rows)   // only the cells that differ from the stored value
    Console.WriteLine($"{r.Table}.{r.Column} {r.Key} = {r.ParseValue()} {r.Reason}");

// a grid subscribes the same way
await foreach (var e in client.GetTable<ScenarioValueRow>("casevalues").Where(Ex.Eq(Ex.Col("scenario"), Ex.Literal("low"))).SubscribeAsync(ct))
    Console.WriteLine($"{e.Type} {e.Row?.Column} {e.Row?.Value}");
```

- **`ScenariosDeclaration.LiveInto("casevalues")`** is the `Scenarios` member of the request (`true` converts implicitly to a stored scenario table, as before); a table detail's `Scenarios` reads it back
  (`Live`, `Values`). **`ScenarioValueRow`** is the values table's row: `Scenario`, `Key` (the cell's key text, **opaque**), `Table`, `Column`, `Value` (the cell's value as canonical JSON text, `null`
  when the value is null in the scenario) and `Reason`; `ParseValue()` gives the value as a `JsonElement` (a number keeps its digits: `Decimal128.Parse(element.GetRawText())` reads a decimal of either
  width exactly; `GetDecimal()` holds 28) or `null`.
- **Only the maintainer writes the values table.** Any other write is `AoudaFormulaRefusedException` with `Kind` `ValueWriteRefused` (409), whatever type it is written through; the row class is a read shape.
- **A live value is eventual**, as a formula's is: the maintainer computes it after the write. A read that carries the client's token waits (`409 TOKEN_UNSATISFIED` — `AoudaRequestException` with
  that `ErrorCode` — if the wait runs out: read again); a replica refuses the token (`AoudaFormulaTokenRequiresPrimaryException`); a read without one may be a step behind.
- **A database keeps 16 live scenarios.** A `SetAsync` that would open a 17th is `AoudaFormulaRefusedException` with `Kind` `ScenarioLiveLimit` (409, **not retried**: discard one, or keep the draft in a
  scenario table that is not live). A `SetAsync` into a live table is also `Kind` `ReferenceNotReadable` (403) when you may not read a row the override's formulas read; it names the override, never the row.
- A discard empties the scenario's values rows (and frees its place under the cap once the maintainer has computed it); a Keep takes out the overrides it kept, and an override it leaves keeps its figures. **`KeepAsync` is still not atomic**. A live table needs a formula table to compute from.

## 8d) Backup and restore {#backup}

`client.Backup` (`BackupAdminApi`, namespace `Aouda.Client.Admin`) is the admin surface over `/admin/backup/*` and needs an
administrator's key. A backup is a **set** — one id, every database, the auth database first; see [Backup and restore](../guides/backup.md).

```csharp
using Aouda.Abstractions;
using Aouda.Client;
using Aouda.Client.Admin;

public static class BackupExamples
{
    public static async Task RunAsync(AoudaClient client, CancellationToken ct)
    {
        // Trigger a backup (a set for every database)
        TriggerBackupResponse made = await client.Backup.TriggerAsync(new TriggerBackupRequest(Incremental: true), ct);

        // List: Complete is false for a set a member failed; Refused says why a record could not be read
        ListBackupsResponse list = await client.Backup.ListAsync(ct);
        IEnumerable<BackupSummary> restorable = list.Backups.Where(b => b.Complete && b.Refused is null);

        // One set: per member database, the manifest's cut, redo-start position and branches
        BackupSetDetail detail = await client.Backup.ShowAsync(made.BackupId, ct);
        foreach (BackupSetMember m in detail.Members)
            Console.WriteLine($"{m.Database} R={m.RedoStartPosition} P={m.WalPosition}");

        // Exact restore
        await client.Backup.RestoreAsync(made.BackupId, ct);

        // Point-in-time restore: the last transaction commit <= TargetTime; BackupId may be left out
        RestoreBackupResponse restored = await client.Backup.RestoreAsync(
            new RestoreBackupRequest(BackupId: made.BackupId, TargetTime: DateTimeOffset.Parse("2026-05-01T12:00:00Z")), ct);
        Console.WriteLine(restored.Pitr?.Count);

        // Retention: none by default (nothing is pruned). SetRetentionAsync replaces the whole policy
        await client.Backup.SetRetentionAsync(new RetentionPolicy(KeepLast: 5, PitrWindow: TimeSpan.FromDays(7)), ct);
        RetentionPolicy saved = await client.Backup.GetRetentionAsync(ct);

        // Prune: a dry run unless execute is true; the executed plan is computed again by the server
        PruneBackupsResponse plan = await client.Backup.PruneAsync(execute: false, ct);
        foreach (PruneSet set in plan.Sets)
            Console.WriteLine($"{set.BackupId} {(set.Keep ? "kept" : "deleted")} {string.Join(",", set.Rules)}");
        await client.Backup.PruneAsync(execute: true, ct);

        // Schedule
        BackupSchedule schedule = await client.Backup.GetScheduleAsync(ct);
        await client.Backup.SetScheduleAsync(schedule with { CronExpression = "0 2 * * *" }, ct);

        // A backup error carries the server's code and RemedyText: what to do, as an instruction
        try
        {
            await client.Backup.RestoreAsync("no-such-backup", ct);
        }
        catch (AoudaException ex)
        {
            Console.Error.WriteLine($"{ex.ErrorCode}: {ex.RemedyText}");
        }
    }
}
```

- `ShowAsync`, `PruneAsync`, `GetRetentionAsync`, `SetRetentionAsync`, the `RestoreBackupRequest` form of `RestoreAsync` and
  **`RemedyText`** on `AoudaException` are new. `RetentionPolicy.PitrWindow` is a `TimeSpan`.
- **A call that runs long is not cut off at the client's default timeout.** `TriggerAsync`, both `RestoreAsync` forms and an executed
  `PruneAsync` wait up to `BackupAdminApi.BackupOperationTimeout` (one hour). A call that times out may still be running on the server;
  a retry meets `409 BACKUP_IN_PROGRESS`. They are **not re-sent** after a lost answer (a repeat would take a second backup, or restore
  again over what was written after the first restore) — §8.
- **`RemedyText`** is set on the exception of every `/admin/backup/*` error: the server's `remedy` string. `Remedy` stays the structured auth remedy.
  A backup call can also meet `507 DISK_FULL` (an `AoudaException`) and `503 WAL_FAILED` (an `AoudaServiceUnavailableException`): the
  server applied nothing, but `TriggerAsync`, `RestoreAsync` and `PruneAsync` are re-sent only after a refusal that proves "not applied"
  (`AoudaCapacityException` — memory, WAL capacity, `429 SERVER_AT_CAPACITY` — or `AoudaServerStartingException`) or a connection that
  never opened, so these two reach your code: retry after `RetryAfter` yourself. `SetScheduleAsync` and `SetRetentionAsync` replace the
  whole value and are re-sent after any transient failure, these two included.
- **A restore discards this client's consistency tokens**. A restore rewinds the node; a token from before it is
  ahead of the node, and every read carrying it answered `409 TOKEN_UNSATISFIED` until it was discarded. A successful `RestoreAsync` (exact
  or point in time) now forgets every token of the client's `ConsistencyTokenStore`, so its next read is served. Another client that held
  a token — another process, a client with another store — calls `client.ForgetConsistencyTokens()`; so does the restoring client after a
  restore whose answer was lost (the server may have restored). A store of your own implements `IConsistencyTokenStore.Forget(database)`
  and `ForgetAll()` (both new, both required).

### The declaration

`client.Declaration` reads what the server runs on: `ViewAsync()` is `GET /api/admin/declaration` (`DeclarationView`: `Source`, `File`,
`PlanHash`, the canonical `Declaration` as fingerprints, the declared `Databases`, and `Last` — the last start or reload with its
`Findings`), and `ExportAsync()` is `GET /api/admin/declaration/export` (`DeclarationExport`: the `Declaration` text of the server's whole
state, its `SchemaFiles`, `Origins` and `Notes`). Both need `manage` on `server`, on the admin listener; a principal without it gets
`403`. ⚠️ The export's text can carry stored-key **hashes** — not a key, but the secret class: write it where one belongs. The record's
`ToString()` does not print it; the SDK never logs or keeps it. The export writes an audit row, so a node that does not accept writes
refuses it (`503 READ_ONLY`): export from the primary.

---

## 9) Errors

Server errors are `AoudaException` (namespace `Aouda.Abstractions`) or a subclass, with `ErrorCode`, `StatusCode`, `RequestId`
and `Details`; the error codes are listed in the [HTTP API reference](../reference/http-api.md). The ones a client most often
handles (namespace `Aouda.Client` unless noted):

| Exception | When |
|---|---|
| `AoudaRequestException` (`Aouda.Abstractions`) | The server refused the request: `400`, `403` or `409`; `ErrorCode` says why. `400 PARTITION_FILTER_REQUIRED` is its subclass `AoudaPartitionFilterRequiredException`. `400 STATEMENT_TOO_LARGE` — a statement that alone exceeds the server's read-path memory ceiling, or a write, a body or a bulk load's frame larger than the most the server may give any one request — is this exception, never retried; `Details` says what to do: narrow the statement, or send fewer rows in one request (it was a `503` the policy retried to its bound; a JSON `:append` body that no server could decode was `413`). |
| `AoudaAuthenticationFatalException` | A subtype of `AoudaAuthenticationException`, thrown only with `AuthFailurePolicy.FailFast` (**BL-1386, 0.11.0**): a `401`, or a `403` that refuses the credential itself. The original failure is the `InnerException`. A batch writer faults on it even with `ContinueOnError`. |
| `AoudaCapacityException` | The server is short of capacity (`503 MEMORY_BUDGET_EXCEEDED` / `WAL_CAPACITY_EXCEEDED`, `429 SERVER_AT_CAPACITY`); `RetryAfter` says when to come back. Retried by the policy first (§8). A subclass of `AoudaServiceUnavailableException`, which is any other `503`. |
| `AoudaServerStartingException` (**0.15.0**) | `503 SERVER_STARTING` or `503 SETUP_REQUIRED`: the server is up and not ready. A subclass of `AoudaServiceUnavailableException`; `RetryAfter` is the server's wait (`null` for `SETUP_REQUIRED`). Retried first, waiting `Retry-After` (§3a), and never counted by the circuit breaker or `AuthFailurePolicy`. |
| `AoudaProtocolVersionException` | The server speaks another protocol version (`400 PROTOCOL_VERSION_UNSUPPORTED`, or the realtime `auth_error` of that code), or its `auth_ok` named another version or none. `ServerVersion` (null when it named none) and `ClientVersion` (`5`; **MqConverge, next train**, `4` in 0.19.0). **Terminal**: never retried, not counted by the circuit breaker or `AuthFailurePolicy`, no reconnect and no fallback to long poll; a live subscription or write stream ends with it. From a data call, any auth call, `GetReadinessAsync` / `WaitUntilReadyAsync` (the server's sentence, not "check the server URL"), a WebSocket connect and long poll. Use the client release published with the server ([compatibility](compatibility.md#the-protocol-version-one-rule)). The client names `X-Aouda-Protocol-Version: 5` on every request, its auth calls, long poll and the readiness probe included, and `protocol_version: 5` in the realtime `auth`. |
| `AoudaNotReadyException` (**0.15.0**) | `WaitUntilReadyAsync` reached its deadline; `ErrorCode` `CLIENT_SERVER_NOT_READY`, with `Waited`, `Issues`, `LastFailure` (§3a). |
| `AoudaConnectionException` / `AoudaTimeoutException` | The connection failed, or the request timed out (a `504` too). For an insert, the rows may or may not have been written (§8). |
| `AoudaException` | Any other status — a `500`, a `413`, a `429` other than `SERVER_AT_CAPACITY`, a `507 DISK_FULL` (the write was not applied; the client does not re-send it) — with `StatusCode` set. |
| `CircuitBreakerOpenException` | The circuit breaker is open; the call was not attempted. |
| `ArgumentException` | A column batch failed `Validate()` (§6), or a factory refused its input (a decimal with too many places, a bitmap too short), or a row held a `byte[]` for a column that is neither `Byte[]` nor `String` (§6). Nothing was sent for that batch or row. |
| `InvalidDataException` (`System.IO`) | A cell is not its type's form, so the answer is not read: a tick number in a `Timestamp` column, a day number in a `Date` column, a number in a decimal column, a string in a float column other than `"NaN"`, `"Infinity"` or `"-Infinity"`. The message names the column. In a subscription it ends the stream ([Values in a subscription](#values-in-a-subscription)). |
| `OverflowException` | A `Decimal128` read into a `decimal` property holds more than `System.Decimal` can hold exactly; the message names the column. Nothing is rounded: map the column to `Decimal128` ([Values in an answer](#values-in-an-answer)). |

A code this client does not know — one a later server adds — is read by its status as the table says, with `ErrorCode` carrying it
(**Freeze-1, next train**: pinned by a test; [compatibility](compatibility.md) says why a minor may add a code).

(**Freeze-1, next train**) The embedded package answers a capacity refusal with the code and status a server answers: a
query, a stream, an insert or a bulk load of an `EmbeddedDatabase` refused for a full disk throws `AoudaException` with `ErrorCode`
`DISK_FULL` and `StatusCode` `507`; a page the memory pool could not give or a governor's refusal `503 MEMORY_BUDGET_EXCEEDED`
(`AoudaRequestException` `400 STATEMENT_TOO_LARGE` when no retry can succeed); a spill past its limit `AoudaRequestException`
`400 QUERY_SPILL_LIMIT_EXCEEDED`; the log at its cap `503 WAL_CAPACITY_EXCEEDED`. The engine's own exception is the
`InnerException`. (A client's `AoudaCapacityException` is an `Aouda.Client` type, so an embedded `503` is a plain `AoudaException`:
catch by `ErrorCode`.) Before, the engine's type (`DiskFullException`, `PageAllocationRefusedException`, …) reached the caller, so a host
that caught by `ErrorCode` missed it.

Bulk load adds its own (namespace `Aouda.Client.Exceptions`):

| Exception | When |
|---|---|
| `BulkLoadAppendFailedException` | An `:append` failed in transit (a connection error, a timeout, a `503`). Resume with its `IdempotencyKey` (§8). |
| `BulkLoadTableLockedException` | Another load holds a table: at once with `ConflictPolicy` `FailFast`, after 30 s with `Block`. `Tables` (the locked one), `ActiveJobId`. Nothing of the load was committed; run it again. Thrown from `:append`, a committing body and `:commit` (`409 BULK_LOAD_TABLE_LOCKED`), by `BulkLoadAsync` and `BulkLoadJobsAsync`; before, the server answered `500` or `BULK_LOAD_INVALID_STATE` there and this was never thrown. |
| `BulkLoadDuplicatePkException` | Duplicate primary keys under `PkUniquenessMode.Strict`; nothing is committed. |
| `BulkLoadAbortedException` | The job is no longer open (`409 BULK_LOAD_INVALID_STATE` on `:append`): an operator force-aborted it, it failed, or a reconnect with the same key superseded this call. |
| `BulkLoadMissingDiscriminatorException` | A multi-table load's row has no `_table`. |
| `BulkLoadCursorMismatchException` | The server's durable cursor disagrees with what the client sent. |
| `BulkLoadProtocolException` | The server's answer to a phase was unusable (an empty body). Carries `Phase`, `JobId` and the cursors. |
| `InvalidBulkLoadOptionsException` | The options are invalid or do not fit the server (e.g. `SkipReplication` on a cluster): the server's `400 BULK_LOAD_INVALID_OPTIONS`, an `AoudaRequestException`. |

(**Freeze-1, next train**) Every one of them is an `AoudaException`, so one `catch (AoudaException)` sees a load's refusal and its outcome;
before, they derived from `Exception` (and `InvalidBulkLoadOptionsException` from `ArgumentException`). `ErrorCode` is the server's code
where the server named the refusal — `BULK_LOAD_TABLE_LOCKED`, `BULK_LOAD_DUPLICATE_PK`, `BULK_LOAD_MISSING_DISCRIMINATOR`,
`BULK_LOAD_CURSOR_MISMATCH`, `BULK_LOAD_LOST`, `BULK_LOAD_INVALID_OPTIONS` — and null for what the client concluded itself (an append
that kept failing in transit, an outcome it could not read, an unusable answer). `MaterializedQueryCreateFailedException` and
`MaterializedQueryRefreshFailedException` are `AoudaException`s too.

### The API baseline (**Freeze-1, next train**) {#api-baseline}

The public API of the C# packages is what their checked-in `PublicAPI.Shipped.txt` files list — `Aouda.Abstractions`, `Aouda.Client`,
`Aouda.Client.Extensions.DependencyInjection`, `Aouda.Embedded`, `Aouda.Testing`, and the `Aouda.Protocol` and `Aouda.Schema.Contract`
assemblies the packages carry. A public change that is not in those files fails the build, so it shows in review; within 1.x nothing
they list is removed or changed ([compatibility](compatibility.md)). Two surfaces are listed but marked `[Experimental]`, so the compiler
tells you before you depend on them:

| Diagnostic | What | Why it is outside the promise |
|---|---|---|
| `AOUDA0001` | `EmbeddedDatabase.Engine` — the engine behind the embedded facade | The engine assemblies `Aouda.Embedded` carries have no baseline; a minor may change any engine type. Suppress it (`#pragma warning disable AOUDA0001`) to use the engine anyway. |
| `AOUDA0002` | Graph's wire types (`Aouda.Protocol.Graph`) | Graph is excluded from the 1.0 freeze. |

The engine types the packages' own members name are part of the promise, as they stand: `Aouda.Embedded`'s `BulkLoadOptions`,
`BulkLoadJobHandle`, `TableSchema`, `DurabilityLevel`, `SchemaEvolution` (and the types their members name in turn), and
`Aouda.Testing`'s `ListenerProfile`. Their public members are checked in beside the baseline and a change to one fails the build's
tests, so within 1.x none is removed or changed. What you reach only through `db.Engine` is not.

What the baseline changed in the surface:

- **One typed table surface**: `ITableOperations<T>` (`client.GetTable<T>()`, `db.GetTable<T>()`). `ITypedTableQuery<T>` and the embedded
  `EmbeddedTable<T>.Query()` that returned it are deleted; its methods were the same ones `ITableOperations<T>` has.
- **Internal now**: `CircuitBreaker` (read the state through `GetConnectionHealth()`), `TypedTableQuery<T>`, and the two streaming test
  hooks `AoudaClientOptions.WebSocketConnectionFactory` and `StreamingHttpClient`.
- **Moved**: `WebSocketTransportOptions` is in namespace `Aouda.Client` (it was `Aouda.Client.Internal`); its members are unchanged.
- **Reserved query shapes are not API**: the C# types of `search`, `traverse`, the as-of match, `window`, `with`, `union` and the reserved
  expression nodes are internal. A server still refuses them by name (`400 QUERY_FEATURE_RESERVED`); `nearest` is built and public.
- **The packages install from a feed**: `Aouda.Abstractions` declares `MessagePack` (the MessagePack wire mode threw
  `FileNotFoundException` without it), `Aouda.Embedded` declares `Blake3`, `MessagePack` and `ZstdSharp.Port` (an embedded bulk load threw
  loading `Blake3`), and `Aouda.Testing` carries the server it starts instead of depending on the `Aouda.Cli` tool package, which made it
  impossible to install.
- **The server's own query-spec machinery is internal**: the strict spec reader (`QuerySpecReader`), the validator
  (`QuerySpecValidator`) and its contexts, the restriction table (`QuerySpecRestrictions`, `QuerySurface`), the path, predicate, window
  and vector-declaration helpers, the server's read of a client's realtime message (`ClientMessageRead`, `MessageSerializer.ReadClient`
  and `TryDeserialize` of a client message) and the protocol-version checks (`ProtocolVersion`). They were public only because the server
  and the SDK share `Aouda.Protocol`. Nothing a client sends or reads changed; `ScenariosDeclaration`, the wire types and the JSON
  converters their attributes name stay public.
- **The Aouda packages of one release go together.** `Aouda.Client`, `Aouda.Embedded`, `Aouda.Testing` and
  `Aouda.Client.Extensions.DependencyInjection` depend on the other Aouda packages at the **exact** version (`[1.0.0]`, not `>= 1.0.0`),
  because they call into the assemblies `Aouda.Abstractions` carries beyond the public API. A project that mixes two releases through
  the packages' dependencies (say `Aouda.Client` 1.0.0 with `Aouda.Embedded` 1.1.0) fails to restore with `NU1107`; a direct reference to
  another release's `Aouda.Abstractions` gets warning `NU1608`, which you should treat as an error. Upgrade every Aouda package
  together.

---

## 10) Related

- [Getting Started](../getting-started/index.md): server mode, embedded mode, schema, auth
- [Bulk Load guide](../guides/bulk-load.md): sessions, sizing, materialized queries, recovery
- [HTTP API reference](../reference/http-api.md): the wire contract, [column arrays](../reference/http-api.md#column-arrays-the-write-body)
  and [the column-batch frame](../reference/http-api.md#the-column-batch-frame-acb2)
- [TypeScript Client](./typescript.md): the same server from TypeScript
- [SDK Compatibility](./compatibility.md): which client goes with which server
