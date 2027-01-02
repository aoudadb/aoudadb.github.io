---
title: "Getting Started"
nav_order: 1
has_children: true
---

# Getting Started with Aouda

This is the comprehensive guide to using Aouda. It covers both deployment models (embedded and server), data operations, schema management, and server authentication. By the end, you will understand how to create databases, insert and query data, and secure your Aouda server.

**This guide does NOT cover the Application Auth Service** (using Aouda as an authentication provider for your app's end users — signup, signin, sessions, JWTs for end users). That is a separate product feature documented in [Getting-Started-Auth.md](auth.md). Ad-hoc insert/query examples below are for **admin and service** callers. Browser-tier apps use [named queries](../guides/named-queries.md) on the [data-plane listener](../guides/direct-client-access.md).

---

## Quick Start

The quickest ways to get Aouda running:

### 1. CLI — instant, no Docker needed

<!-- snippet: cli server ready=http://localhost:5433/ready timeout=300 -->
```bash
# Install once
dotnet tool install -g Aouda.Cli

# Start a development server with a throwaway admin (no databases auto-created)
# --data-path: root directory for catalog, WAL, and database files (default if omitted: ./data relative to cwd)
ASPNETCORE_ENVIRONMENT=Development aouda start --port 5433 --data-path ./aouda-data --dev-admin
```

`--dev-admin` prints one line, `AOUDA-DEV-ADMIN email=… password=… key=aouda_…`. The key is new at every start, and the flag is refused outside Development ([Development admin](../guides/development-admin.md)).

`aouda start --help` lists the flags and starts nothing. AI agents that need a disposable probe: [Local CLI testing (agents)](../ai/local-cli-testing.md).

Set `--data-path` to a stable path so data survives restarts, matches production layout, and is easy to back up. Server starts at `http://localhost:5433`. Create databases explicitly through API or `aouda databases create`.

In a second terminal, give the CLI the server and the key, and create your first database:

<!-- snippet: cli bash expect=myapp -->
```bash
export AOUDA_SERVER=http://localhost:5433
export AOUDA_TOKEN=<key>        # the key= value of the line above
aouda databases create --name myapp
```

A server you keep has an admin of its own. Start it without `--dev-admin`: until its first admin exists it is in setup mode, and answers `503 SETUP_REQUIRED` to everything but its health and setup calls. Then create the admin:

<!-- snippet: skip skip reason="needs a server in setup mode; the same command runs in the setup flow, in section 8" -->
```bash
printf '%s' "ChangeMeNow!" | aouda init \
  --admin-email admin@example.com \
  --admin-password-stdin \
  --server http://localhost:5433 \
  --json
```

On Windows, `printf` is not a command in PowerShell or `cmd`. Pipe the password from an environment variable instead:

<!-- snippet: skip skip reason="Windows PowerShell; the bash form of the same step runs" -->
```powershell
$env:ADMIN_PASSWORD | aouda init `
  --admin-email admin@example.com `
  --admin-password-stdin `
  --server http://localhost:5433 `
  --json
```

`aouda init` never prompts for a password, on any platform: a prompt that reads the terminal is what stalls a script or an agent. Without
`--admin-password-file` or `--admin-password-stdin` it stops with `ADMIN_CREDENTIALS_REQUIRED` and names both (**BL-1226, 0.9.0**;
before, the message named neither). Windows PowerShell 5.1 encodes what it pipes to a program as ASCII by default, so a password with
non-ASCII characters belongs in `--admin-password-file` (or in PowerShell 7).

`aouda init` does **not** start Aouda. Run `aouda start`, Docker, Windows Service, `systemd`, or another host first, then point `aouda init` at that running server.

Required and optional arguments:

- `--server` is optional. If omitted, the CLI uses the locally started server from `aouda start`, then `AOUDA_SERVER` / `AOUDA_URL`, then `http://localhost:5000`. Passing `--server` is recommended for non-default ports such as `5433` or service-managed servers.
- `--admin-email` and a password (`--admin-password-file <path>` or `--admin-password-stdin`) are required when the server is still in setup mode. On an already initialized server, provide them to sign in and return a token, or omit them to only verify that setup is complete. ⚠️ There is no `--admin-password <value>` option: a password never appears on the command line (below).
- `--token` can be supplied when you already have an admin token and want `aouda init` to verify the server state without signing in.

`aouda init` is state-aware and retryable. It checks setup status, creates the first server admin if needed, and returns JSON describing what changed. It does not create databases.

Create whatever databases your application needs as explicit follow-up steps:

<!-- snippet: skip skip reason="needs the admin token that aouda init prints; the same command runs in the setup flow, in section 8" -->
```bash
aouda databases create --name auth --kind auth --server http://localhost:5433 --token <admin-token>
aouda databases create --name user --auth-enabled --auth-database auth --server http://localhost:5433 --token <admin-token>
aouda databases create --name analytics --server http://localhost:5433 --token <admin-token>
aouda databases create --name scratch --server http://localhost:5433 --token <admin-token>
```

**Creating a database makes no key** (**BL-1464, 0.16.0**). A key belongs to a principal, and is shown once, in the answer that mints it: the
server keeps a SHA-256, so it cannot show the key again. To give a service a key:

- **A declared principal with a derived key** (recommended for a backend): `"credentials": { "derivedKey": { "version": 1 } }` in `aouda.json`,
  and `aouda keys derive auth/<name>` on the deploy host. The key is the same after a wipe; raising the version replaces it. See
  [Derived keys](../auth/credentials.md#derived-keys).
- **A stored key:** `POST /api/auth/{authDatabase}/principals/{name}/keys` returns a new key once. To rotate, mint a new one, then delete the
  old: both work in between. See [Stored keys](../auth/credentials.md#stored-keys).

This explicit server-then-database flow is intentional: it maps cleanly to production behavior and avoids hidden provisioning during startup.

### 2. Docker

<!-- snippet: skip skip reason="needs the private Docker image, which the check cannot pull" -->
```bash
docker run -d --name aouda -m 2g --cpus 4 -p 127.0.0.1:5000:5000 -v aouda-data:/data \
  ghcr.io/aoudadb/aouda-server:<version>
```

The image is private (`docker login ghcr.io` with a token that has `read:packages` first), `-m` is what makes the server size its memory from the container's limit, and `127.0.0.1:` keeps the admin API off the host's other interfaces. See [Docker](../deployment/docker.md) for why each matters.

### 3. Docker Compose — server + Studio

<!-- snippet: skip skip reason="needs the repository's compose file and the private Docker image" -->
```bash
docker compose up
```

- Aouda at `http://localhost:5000`
- Aouda Studio at `http://localhost:3000`

The compose file takes one declaration: an operator in a declaration file, `aouda.json` next to the compose file with its volume line uncommented, and `AOUDA_DECLARATION=/etc/aouda/aouda.json` plus, for a first admin seeded from `{ "password": { "env": "AOUDA_ADMIN_PASSWORD" } }`, `AOUDA_ADMIN_PASSWORD=<something long>` in `.env` (**BL-1464, 0.16.0**; a key-only operator needs no human admin), or, for a throwaway, `AOUDA_DEV_ADMIN=true docker compose up` (**BL-1423, 0.12.0**; the line to read is the `AOUDA-DEV-ADMIN` line of `docker compose logs aouda`). With none, the server waits in setup mode and `/ready` answers `503 setup_required`. The old `AOUDA_SERVER_KEY`, `AOUDA_ROOT_EMAIL` and `AOUDA_ROOT_PASSWORD` are no longer passed. See [Docker](../deployment/docker.md#compose).

### 4. Aouda.Setup — interactive installer (Windows + Linux)

No PowerShell or bash knowledge required. Extract the release archive and run:

- **Windows:** double-click `Aouda.Setup.exe`
- **Linux:** `sudo ./Aouda.Setup`

Answer five prompts (install mode, port, directories, admin email, password). Setup installs the Windows Service or systemd unit, creates a Start Menu / `.desktop` shortcut, and prints the key of the admin it created.

See [Aouda.Setup guide](../guides/studio.md#12-aoudasetup-installer) for the full interaction and service registration details.

### 5. Hosted Studio at `studio.aouda.com` (no Studio install needed)

Visit `https://studio.aouda.com` in **Chrome or Edge**. Click **Connect**, enter your server URL (`http://localhost:5000` for local) and a key. The hosted Studio connects directly from your browser.

> **Firefox / Safari:** blocked by mixed-content policy when connecting to HTTP localhost from HTTPS Studio. Use Chrome or Edge. See [Studio guide §10.3](../guides/studio.md#103-browser-compatibility-for-localhost-access).

### Studio authentication after `aouda init` (important)

If you initialize server auth (for example with `aouda init`) and then open Studio, there is no separate username/password login screen in direct mode.

Use one of these Studio modes:

- **Direct mode (local Docker/npm)** — open Studio, click the server URL in the top nav (or wait for the first-run **Connect** dialog), and paste a key of a `_serverauth` principal. The user menu's **My access** shows which principal it is (**AppView, 0.19.0**; before it, **Settings → Access**).
- **Hosted Studio (`studio.aouda.com`)** — the same **Connect** dialog: your server URL and the key. Use Chrome or Edge for localhost connections.
- **Hub mode** (**Hub-1, next train**; a Studio built with `NEXT_PUBLIC_HUB_URL`) — sign in on `/login` to Hub with a password and a second factor, pick an organisation and open a server it has registered. Studio exchanges a short-lived identity token at that server for a session there, so the server must trust Hub; Hub holds no credential of it ([Studio §9](../guides/studio.md#9-hub-integration), [Cloud and Hub §6](../guides/cloud-hub.md#aouda-hub)).

For direct mode, use a server auth credential (`/api/auth/...`) such as:

- a short-lived access token from `aouda init --json` or `/api/auth/signin`
- or a long-lived key (`aouda_...`) of a `_serverauth` principal. Check what it may do with:

<!-- snippet: skip skip reason="a server on port 5000 and a key variable the page does not define" -->
```bash
curl -s http://localhost:5000/api/auth/whoami \
  -H "Authorization: Bearer $AOUDA_KEY"
```

Do not use a key of an application auth database's principal as your Studio connection credential when you need server-wide administration: it cannot hold `manage` on `server`.

---

For app-auth setup, initialize server admin first, then create/link databases explicitly (see [Getting-Started-Auth.md](auth.md)).
For the embedded / in-process path (no server): [Section 3](#3-embedded-mode--in-process-database).

---

## Table of Contents

1. [What is Aouda?](#1-what-is-aouda)
2. [Two Deployment Models](#2-two-deployment-models)
3. [Embedded Mode — In-Process Database](#3-embedded-mode--in-process-database)
4. [Server Mode — Standalone Database Server](#4-server-mode--standalone-database-server)
5. [Working with Data](#5-working-with-data)
6. [Schema Management](#6-schema-management)
7. [Choosing Your Auth Configuration](#7-choosing-your-auth-configuration)
8. [Server Authentication — Securing Database Access](#8-server-authentication--securing-database-access)
9. [Databases Without an Auth Database](#9-databases-without-an-auth-database)
10. [Managing Multiple Databases](#10-managing-multiple-databases)
11. [Hot/Cold Storage and Memory Control](#11-hotcold-storage-and-memory-control)
12. [Branches](#12-branches)
13. [Backup and Restore](backup.md)
14. [What's Next](#14-whats-next)
16. [Native Production Hosting (Windows + Linux)](#16-native-production-hosting-windows--linux) — including Aouda.Setup interactive installer (§16.9)

---

## 1. What is Aouda?

Aouda is a **columnar database engine**. It runs embedded in a .NET process or as a standalone server, with .NET and TypeScript clients and an HTTP API. You declare for each table what should stay in memory; the rest is on disk and is read when a query needs it. Persistence uses a write-ahead log (WAL) to disk. What it is for, and who should not choose it: [Why Aouda](../why-aouda.md).

Key characteristics:

- **Columnar storage** — Data is stored column-by-column, not row-by-row. A query reads only the columns it names. What that gives, and where other engines are ahead, is measured on the [Benchmarks](../benchmarks.md) page.
- **Configurable memory residency** — You control what stays in memory. Hot data can live in uncompressed arrays (`int[]`, `double[]`, `string[]`). Cold data is encoded per 2,048-row vector — frame-of-reference and delta bit-packing, run-length, ALP for doubles, sorted dictionaries for strings (**ColumnarRead, 0.3.0**) and can remain on disk, loaded on demand. For large datasets like time-series or logs, only a small working set needs to be in memory.
- **Schema on first insert, when you turn it on** — In embedded mode (`AutoCreateSchema`, on by default) the first typed insert (a C# class) into a missing table creates it. A server does so only when `Aouda:Schema:InferenceMode` is `Inferred` or `Open`; it is `Off` by default, and an insert into a missing table is then `404 TABLE_NOT_FOUND`. Explicit schemas are always supported.
- **Zero index management** — The engine maintains zone maps on every column's pages and, for primary-key lookups, sparse key indexes and page blooms. There is no index DDL: you never create, tune, or rebuild an index.
- **Dual deployment** — Run it embedded in your process (like SQLite) or as a standalone server (like PostgreSQL).

Aouda is **not** a key-value store. It supports typed columns (Int32, Int64, Double, Decimal, String, Boolean, Timestamp, Guid), predicates (`=`, `!=`, `>`, `>=`, `<`, `<=`, `Between`, `In`, `IsNull`), projections, aggregations (SUM, COUNT, MIN, MAX), ordering, and pagination.

---

## 2. Two Deployment Models

Aouda operates in two fundamentally different modes. The database engine is the same in both — only the access layer differs.

### Embedded Mode

The database engine runs **inside your application process**. There is no server, no network, no HTTP. You call the database API directly through .NET method calls. Data lives in your process's memory.

```
┌──────────────────────────────────┐
│         Your Application          │
│                                  │
│   var db = AoudaEmbedded         │
│       .OpenDatabaseAsync();      │
│                                  │
│   ┌──────────────────────────┐   │
│   │     Aouda Engine          │   │
│   │  (in-process, no network) │   │
│   │  Storage: memory + disk   │   │
│   └──────────────────────────┘   │
└──────────────────────────────────┘
```

**When to use embedded mode:**
- Unit tests and integration tests (ephemeral databases that vanish after the test)
- CLI tools and scripts that need a local data store
- Single-process applications that don't need external access
- AI agent workflows where the agent needs instant, throwaway databases
- Prototyping and local development
- Applications where you want database functionality without running a server

**No server authentication needed.** Your process owns the database directly. There is no network boundary, no remote clients, and no reason to authenticate — the code that opens the database _is_ the only code that can access it.

### Server Mode

Aouda runs as a **standalone HTTP server** built on ASP.NET Core. Clients connect over the network using .NET or TypeScript SDKs (or raw HTTP). The server can host **multiple databases**, each with independent storage, schema, and access control.

```
┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐
│  .NET Client      │  │  TypeScript       │  │  curl / HTTP      │
│  (Aouda.Client)   │  │  (@aouda/client)  │  │                  │
└────────┬─────────┘  └────────┬─────────┘  └────────┬─────────┘
         │                     │                      │
         └─────────────────────┼──────────────────────┘
                               │ HTTP / REST
                    ┌──────────▼──────────┐
                    │   Aouda Server       │
                    │   (ASP.NET Core)     │
                    │                     │
                    │  ┌───────────────┐  │
                    │  │  Database A    │  │
                    │  │  Database B    │  │
                    │  │  Database C    │  │
                    │  └───────────────┘  │
                    └─────────────────────┘
```

**When to use server mode:**
- Multiple applications or services need to share the same data
- You need clients in different languages (TypeScript, .NET, or raw HTTP)
- You want centralized database management with monitoring (Aouda Studio)
- Production deployments with access control

**Every request to a server needs a credential**, in development too: a key or a session of a principal, whose statements say what it may do. See [Section 8](#8-server-authentication--securing-database-access).

### Choosing Between Modes

| Factor | Embedded | Server |
|--------|----------|--------|
| Network required | No | Yes |
| Multiple clients | No (single process) | Yes |
| Languages | .NET only | .NET, TypeScript, HTTP |
| Authentication | Not needed | Always on |
| Replication | No | [Replication and failover](../guides/replication.md) |
| Aouda Studio | No | Yes |
| Setup complexity | Zero | Minimal |
| Between your code and the engine | A method call | HTTP and serialization |
| Use case | In-process, tests, tools | Multi-user, production |

---

## 3. Embedded Mode — In-Process Database

### Installation

<!-- snippet: emb harness run="dotnet new console -o emb && cd emb" -->
<!-- snippet: emb bash -->
```bash
dotnet add package Aouda.Embedded
```

### Creating an Ephemeral Database

An ephemeral database uses a temporary directory that is automatically deleted when the database is disposed. Perfect for tests and throwaway workloads.

<!-- snippet: emb file path=Program.cs run="dotnet run" after='Console.WriteLine($"{page.RowCount} of {first10.Count}");' expect="1 of 1" -->
```csharp
using Aouda.Abstractions;
using Aouda.Abstractions.Query;                 // Query, Agg, Source
using Aouda.Embedded;
using static Aouda.Abstractions.Query.Ex;       // Col, Literal, Eq, Gte, And, …

// Open an ephemeral database — data goes to a temp directory and is cleaned up on dispose
await using IAoudaDatabase db = await AoudaEmbedded.OpenDatabaseAsync();

// Insert data — the first insert of a typed row creates its table, "Order"
await db.GetTable<Order>().InsertAsync(new Order(1, "Acme Corp", 249.99, DateTime.UtcNow));

// Query data: a read is a query spec
var page = await db.QueryAsync(Query.From("Order")
    .Where(Gte(Col("Total"), Literal(100)))
    .Select(Col("Id"), Col("Customer"), Col("Total"))
    .Limit(10)
    .Build());
// page.Columns, page.Types, page.Data (one array per column), page.RowCount

// The table handle reads a whole table, or its first rows with a Limit
var first10 = await db.GetTable("Order").Select("Id", "Customer", "Total").Limit(10).ToListAsync();

// When db is disposed, the temp directory is deleted

public sealed record Order(long Id, string Customer, double Total, DateTime CreatedAt);
```

An insert of a dictionary does not create a table: into a missing one it throws `KeyNotFoundException`. Create the table from a type, or with `db.Schema.CreateTableAsync`.

**A filter means the same rows embedded and remote**. `Aouda.Embedded` and `Aouda.Client` share one builder and one spec: the
embedded database reads it with the server's own rules. A literal takes the type of its context (`100` on a `Double` column is `100.0`, an ISO text on
a `Timestamp` column is that instant, a `Guid`'s text on a `Guid` column is that Guid), and what the column cannot hold is refused with the server's code and
a `path` (`AoudaException`, `ErrorCode` and `Path`): a fractional value on an integer column, a number on a `String` column, a `like` on a non-`String`
column, a column the table lacks (`COLUMN_NOT_FOUND`). A comparison with a literal `null` is refused `QUERY_NULL_COMPARISON`: use `IsNull` / `IsNotNull`. A write
names its rows with an expression as its first argument (`UpdateAsync(where, …)`, `DeleteAsync(where, …)`), a delete takes its order and limit as arguments,
and `Skip`, an update's `Limit` and a truncate of a narrowed handle are refused (`InvalidOperationException`) — see [the .NET client](../clients/dotnet.md#4-queries).

### Creating a Persistent Database

A persistent database writes to a specific directory. Data survives process restarts. The WAL (write-ahead log) ensures crash safety.

<!-- snippet: emb file path=Program.cs run="dotnet run" after='Console.WriteLine("users " + (await db.GetTable<User>().ToListAsync()).Count);' expect="users 1" -->
```csharp
using Aouda.Abstractions;
using Aouda.Embedded;

await using IAoudaDatabase db = await AoudaEmbedded.OpenDatabaseAsync(
    new AoudaEmbeddedOptions
    {
        DataPath = "./my-database",  // Data stored here, survives restarts
        Durability = "strict",       // WAL written through before a write is visible (default: "strict")
    });

await db.GetTable<User>().InsertAsync(new User(1, "Alice", "alice@example.com"));

// Dispose and re-open — data is still there

public sealed record User(long Id, string Name, string Email);
```

### Typed POCO Usage

A row can be a C# class or a record. Aouda infers the table's columns from the type:

<!-- snippet: emb file path=Program.cs run="dotnet run" after='Console.WriteLine($"{bigOrders.Count} {bigOrders[0].Customer}");' expect="1 Acme Corp" -->
```csharp
using Aouda.Abstractions;
using Aouda.Abstractions.Attributes;
using Aouda.Abstractions.Query;
using Aouda.Embedded;
using static Aouda.Abstractions.Query.Ex;

await using var db = await AoudaEmbedded.OpenDatabaseAsync();

// Insert a typed object — table and columns are inferred from Order
await db.GetTable<Order>().InsertAsync(new Order
{
    Id = 1,
    Customer = "Acme Corp",
    Total = 249.99m,
    CreatedAt = DateTime.UtcNow
});

// Query returns typed objects
List<Order> bigOrders = await db.GetTable<Order>()
    .Where(Gte(Col("Total"), Literal(100m)))
    .ToListAsync();

public class Order
{
    public long Id { get; set; }
    public string Customer { get; set; } = "";
    [AoudaDecimal(18, 2)]              // a decimal declares its precision and scale
    public decimal Total { get; set; }
    public DateTime CreatedAt { get; set; }
}
```

**Positional records and other constructor-built types** (**BL-1390, 0.11.0**). A row type with no public parameterless
constructor, such as a positional record, is built through its single public constructor. Each parameter is bound to the result
column of the same name (case-insensitive; a `[AoudaColumn]` on the same-named property renames the column), then the remaining
settable properties (`init`, `required`, `set`) are written:

<!-- snippet: emb file path=Program.cs into=embedded-db.cs run="dotnet run" before='await db.GetTable<Trade>().InsertAsync(new Trade(1, "ACME", 10.5, 3) { Desk = "north" });' after='Console.WriteLine(trades[0]);' expect="Lots = 3, Desk = north" -->
```csharp
List<Trade> trades = await db.GetTable<Trade>().ToListAsync();

public sealed record Trade(long Id, string Name, double Price, int? Lots = null)
{
    public string? Desk { get; init; }
}
```

- A column the type does not use is ignored.
- A column missing from the result is an error naming the type, the parameter and the column, unless the parameter has a default
  value, is `Nullable<T>`, or is a nullable reference (`string?`); then it gets that default or `null`.
- A null cell given to a non-nullable value-type parameter gives `default(T)`, exactly as it does for a property.
- A class that has a parameterless constructor keeps using it. A class with several public constructors and no parameterless one is
  refused when `GetTable<T>()` is called, and the error lists them; give it a parameterless constructor (or a single constructor).
  There is no attribute to choose one.
- A parameter whose property is `[AoudaIgnore]`d is not a column: it is never read or required and gets `default(T)` (`null` for a reference type). `AoudaIgnore` applies to properties, so on a record write `[property: AoudaIgnore] object State`. The embedded engine's schema inference honours `[AoudaIgnore]` too.
- A `record struct` works the same way, and so does a struct that declares exactly one public constructor (before, it was built as
  `default` and its properties written).
- Writing reads the type's public properties, so a record's properties are the columns. A get-only property that only a
  constructor sets is not a column.

The same holds in the embedded engine and for `ClientColumnarResult.ToObjects<T>()`.

### Synchronous API (Scripts and AI Agents)

For simple scripts or AI agent scenarios where async isn't needed:

<!-- snippet: emb file path=Program.cs run="dotnet run" after='Console.WriteLine("inserted and closed");' expect="inserted and closed" -->
```csharp
using Aouda.Abstractions;
using Aouda.Embedded;

IAoudaDatabase db = AoudaEmbedded.OpenDatabase();

// Synchronous — blocks the calling thread
db.GetTable<Reading>().InsertAsync(new Reading(1, "boiler", 71.5)).GetAwaiter().GetResult();

db.DisposeAsync().AsTask().GetAwaiter().GetResult();

public sealed record Reading(long Id, string Sensor, double Value);
```

### Environment Variable Configuration

`AoudaEmbedded.OpenDatabaseAsync()` (no arguments) reads from environment variables:

| Variable | Purpose |
|----------|---------|
| `AOUDA_DATA_PATH` | Data directory. If not set, creates an ephemeral database. |
| `AOUDA_DATABASE` | Database name (for logging and identification). |

This allows the same code to run ephemerally in tests and persistently in production by just changing environment variables.

### Low-Level Engine Access

`AoudaEmbedded.CreateAsync` returns the database with its `Engine`, an `AoudaEngine`. Wrap it in an `EmbeddedAoudaDatabase` to have the usual
API beside it. A table with a key, or with columns you choose, is declared first:

<!-- snippet: emb file path=Program.cs run="dotnet run" expect=1 -->
```csharp
using Aouda.Abstractions;
using Aouda.Abstractions.Query;
using Aouda.Embedded;
using Aouda.Protocol.Schema;
using static Aouda.Abstractions.Query.Ex;

await using var host = await AoudaEmbedded.CreateAsync("./data");   // an EmbeddedDatabase: it has the Engine
IAoudaDatabase db = new EmbeddedAoudaDatabase(host);                // the same database, with the usual API

await db.Schema.CreateTableAsync(new CreateTableRequest
{
    Name = "sensors",
    Columns =
    [
        new CreateColumnRequest { Name = "sensor_id", Type = "String", PrimaryKeyOrder = 1 },
        new CreateColumnRequest { Name = "timestamp", Type = "Timestamp", PrimaryKeyOrder = 2 },
        new CreateColumnRequest { Name = "value", Type = "Double" },
    ],
});

await db.GetTable("sensors").InsertAsync(new Dictionary<string, object?>
{
    ["sensor_id"] = "boiler", ["timestamp"] = DateTime.UtcNow, ["value"] = 71.5,
});

// A read is a spec, with the same builder as everywhere (the engine's own read builders are not public)
var recent = await host.Engine.QueryAsync(Query.From("sensors")
    .Where(Gte(Col("timestamp"), Param("since")))
    .OrderBy(Col("timestamp").Desc(), Col("sensor_id"))
    .Limit(100)
    .Param("since", DateTime.UtcNow.AddHours(-1))
    .Build());
Console.WriteLine(recent.RowCount);                                 // 1
```

`host.Engine.QueryAsync(spec)` is the engine's own entry, and it answers the same `ColumnarResult` as `db.QueryAsync(spec)`. A refused spec throws
`QuerySpecRefusedException` there, with `ErrorCode`, `Path` and `Errors`, where `db.QueryAsync` throws an `AoudaException`.

### Embedded Options Reference

| Option | Type | Default | Allowed values | Description |
|--------|------|---------|----------------|-------------|
| `DataPath` | `string?` | `null` | `null` (ephemeral); any valid filesystem path | Directory for data files. `null` = ephemeral (temp dir, auto-deleted). |
| `Durability` | `string` | `"strict"` | `"strict"`, `"os"`, `"unlogged"`, `"memory"` | (**Lead S26, 0.6.0**) The database's durability level: `strict` writes the WAL through to disk before a write is visible (survives a power loss), `os` writes it to the operating system (survives a process crash), `unlogged` has no WAL (kept whole by a clean close; after any other stop it keeps its flushed rows, or is emptied if it was being changed — (**Lead S26c, 0.6.0**)), `memory` has no WAL and no data files. Also set by config `Aouda:Durability`. It replaces `EnableWal`: setting `EnableWal` (in code or as `Aouda:EnableWal`) makes the open throw, naming `Durability`. See [Write Path Durability](../guides/write-durability.md#durability-levels-lead-s26-060). |
| `MemoryBudget` | `long?` | `null` | `null` (the engine's default of 2 GiB, not the container's limit and not "no limit"); any non-negative `long` (bytes) | The memory budget in bytes. **It is advisory in process**: the engine counts against it and spills to stay near it, and it does not keep the process under it. See [Sizing](../guides/sizing.md#query-memory). |
| `TreatMissingAsEmpty` | `bool` | `true` | `true`, `false` | When `true`, querying a non-existent table returns empty results instead of an error. |

### Upsert in process

To overwrite one row a key in process, use the engine's `UpsertRowsAsync`, not `UpdateAsync`: on 0.20.1 an update of a recently written row
walks the rows held in memory, and it is slow when many are. `ITableOperations` has no upsert of its own, and `OpenWriteStreamAsync` throws
`NotSupportedException` in process. The engine is reached through `AoudaEmbedded.CreateAsync`; the `IAoudaDatabase` that `OpenDatabaseAsync`
returns does not expose it.

<!-- snippet: emb file path=Program.cs run="dotnet run" expect="1 cart" -->
```csharp
using Aouda.Abstractions;
using Aouda.Embedded;
using Aouda.Protocol.Schema;

await using var host = await AoudaEmbedded.CreateAsync("./data");   // an EmbeddedDatabase: it has the Engine
IAoudaDatabase db = new EmbeddedAoudaDatabase(host);                // the same database, with the usual API

await db.Schema.CreateTableAsync(new CreateTableRequest
{
    Name = "sessions",
    Columns =
    [
        new CreateColumnRequest { Name = "UserId", Type = "Int64", PrimaryKeyOrder = 1 },
        new CreateColumnRequest { Name = "Page", Type = "String" },
    ],
});

await host.Engine.UpsertRowsAsync("sessions", [new Dictionary<string, object?> { ["UserId"] = 1L, ["Page"] = "home" }]);
await host.Engine.UpsertRowsAsync("sessions", [new Dictionary<string, object?> { ["UserId"] = 1L, ["Page"] = "cart" }]);

List<Session> sessions = await db.GetTable<Session>("sessions").ToListAsync();
Console.WriteLine($"{sessions.Count} {sessions[0].Page}");          // 1 cart

public sealed record Session(long UserId, string Page);
```

Declare the key as above. On 0.20.1 a table that the embedded engine creates from a type has **no primary key**, even with `[PrimaryKey]` on the
property, and an upsert into a table without a key inserts a second row and gives no error. An upsert also keeps the table's rows in
memory, so use it for a bounded set of keys ([what it costs](../guides/named-queries.md)).

**Integration tests that need Application Auth** (OIDC discovery, JWT validation, real signup/signin against the HTTP API) cannot use embedded mode alone, because Application Auth requires the Aouda HTTP server. The **`Aouda.Testing`** package starts an in-process server from `dotnet test`; on 0.20.1 it cannot be installed yet ([Testing](testing.md#2-installation) says what to use until it can).

---

## 4. Server Mode — Standalone Database Server

### Starting the Server

#### Option A: CLI Tool

<!-- snippet: schema server ready=http://localhost:5433/ready timeout=300 -->
```bash
dotnet tool install -g Aouda.Cli
ASPNETCORE_ENVIRONMENT=Development aouda start --port 5433 --data-path ./data --dev-admin
```

This starts the server at `http://localhost:5433` and prints a throwaway admin's key. Databases are created explicitly after startup.

Then create one or more databases via CLI or API (see [Creating Databases via API](#creating-databases-via-api)).

<!-- snippet: schema bash expect=myapp -->
```bash
export AOUDA_SERVER=http://localhost:5433
export AOUDA_TOKEN=<key>        # the key= value of the line above
aouda databases create --name myapp
```

The `aouda` tool is the recommended local/developer command surface. It can start a foreground server for quick work, call the HTTP admin API, and provide script-friendly operations. In production, run the native server artifact under a service manager or container runtime, then administer it through `aouda`, HTTP APIs, Studio, or future MCP tools.

#### Common Server Startup Patterns

**1. Development admin — prototyping and testing**

<!-- snippet: ddl harness run="dotnet tool install -g Aouda.Cli" -->
<!-- snippet: ddl server ready=http://localhost:5433/ready timeout=300 -->
```bash
ASPNETCORE_ENVIRONMENT=Development aouda start --port 5433 --dev-admin
```
<!-- snippet: ddl harness run="export AOUDA_SERVER=http://localhost:5433 AOUDA_TOKEN=<key>; for d in myapp extra ops; do aouda databases create --name $d; done; aouda schema apply --file $SNIPPET_SCAFFOLDS/extra.schema.json --database extra" expect="5 applied" -->
<!-- snippet: ddl harness run="dotnet new console -o cs && dotnet add cs package Aouda.Client" -->
<!-- snippet: ddl harness run='mkdir ts && cd ts && npm init -y && npm pkg set type=module scripts.ex="f() { tsc --noEmit --strict --skipLibCheck --target es2022 --module nodenext --types node \$1 && tsx \$1; }; f" && npm install @aouda/client tsx typescript @types/node && cd ..' -->

The server prints a throwaway admin's key, and every request carries it. There is no mode without authentication: a server started with no admin and nothing declared answers `503 SETUP_REQUIRED` until it has one. See [Development admin](../guides/development-admin.md).

**2. With Application Auth — building user-facing apps**

<!-- snippet: setup harness run="dotnet tool install -g Aouda.Cli" -->
<!-- snippet: setup server ready=http://localhost:5433/startup setup=yes -->
```bash
aouda start --port 5433 --data-path ./data
```

Then create the first server admin (`aouda init`) and an auth database, and link your app database explicitly (see [Authentication Setup](auth.md)). For password reset and invite emails, configure an email provider on the server — `console` for local testing or SendGrid for production ([Email, SMS & Notifications](../auth/notifications.md)).

**3. Server principals only — several services, no app users**

For development that mirrors production without application auth, create an admin and give each service a key of its own. See [Section 8: Server Authentication](#8-server-authentication--securing-database-access).

> **Tip for AI Agents**: Use explicit startup + API flows (`aouda start`, `POST /api/databases`, auth setup endpoints). For managed or production instances, prefer the HTTP admin API over shelling out to the server executable. {{ site.data.positioning.mcp }}

#### Option B: Configuration File (local development)

For local development, you may place an optional `appsettings.json` in the directory from which you run `aouda start`. **Release installs and Setup do not use this file** — they pass `--data-path` and `--port` on the service command line instead. See [Server configuration](../guides/server-configuration.md).

<!-- snippet: config harness run="dotnet tool install -g Aouda.Cli" -->
<!-- snippet: config file path=appsettings.json -->
```json
{
  "Aouda": {
    "DataPath": "./data",
    "Port": 5433
  }
}
```

It holds the server's settings, not its databases: those are created by a call, or declared in `aouda.json` ([section 10](#10-managing-multiple-databases)).

Run Aouda from the directory containing this config:

<!-- snippet: config server ready=http://localhost:5433/startup setup=yes -->
```bash
aouda start
```

CLI flags and `AOUDA_*` environment variables override values in this file.

#### Option C: Hosting in Your Own ASP.NET Application

> ⚠️ **On 0.20.1 no package lets you do this.** The server is published only as the .NET tool `Aouda.Cli`, and a project that references a tool is refused
> (`NU1212`). Until there is such a package, run the server as a process of its own (the other options here).

The server's own registration, for an ASP.NET Core application that has the server's assembly:

<!-- snippet: skip skip reason="no package holds the server as a library on 0.20.1, as the note above says" -->
```csharp
using Aouda.Server.Auth;
using Aouda.Server.Configuration;

var builder = WebApplication.CreateBuilder(args);

// Register Aouda server services
builder.Services.AddAoudaServer(builder.Configuration);

builder.Services.AddControllers()
    .AddApplicationPart(typeof(Aouda.Server.Controllers.TablesController).Assembly);

var app = builder.Build();

app.UseAoudaAuthentication();
app.MapControllers();

app.Run();
```

This gives you a full Aouda server running inside your own host, alongside your own controllers and middleware.

#### Option D: Docker

Run the official Docker image:

<!-- snippet: skip skip reason="needs the private Docker image, which the check cannot pull" -->
```bash
docker run -d --name aouda -m 2g --cpus 4 -p 127.0.0.1:5000:5000 -v aouda-data:/data \
  ghcr.io/aoudadb/aouda-server:<version>
```

The image is private: log in first with `docker login ghcr.io` (a token with `read:packages`). `-m` makes the server size its memory from the container's limit and `127.0.0.1:` keeps the admin API off the host's other interfaces ([Docker](../deployment/docker.md) says why).

- Server at `http://localhost:5000`
- Data persists in the `aouda-data` named volume across container restarts

Key environment variables:

| Variable | Default | Allowed values | Description |
|----------|---------|----------------|-------------|
| `AOUDA_DATA_PATH` | `/data` | Any valid filesystem path | Data directory inside the container |
| `AOUDA_BIND` | `0.0.0.0:5000` | Any valid `{address}:{port}` string (e.g. `0.0.0.0:5433`, `127.0.0.1:5000`) | Bind address |

For production with custom configuration, pass environment variables:

<!-- snippet: skip skip reason="needs the private Docker image, which the check cannot pull" -->
```bash
docker run -d --name aouda -m 2g --cpus 4 -p 127.0.0.1:5000:5000 \
  -v aouda-data:/data \
  -e AOUDA_DATA_PATH=/data \
  ghcr.io/aoudadb/aouda-server:<version>
```

#### Option E: Docker Compose — server + Studio

The `docker-compose.yml` in the Aouda repository starts the server and Studio together:

<!-- snippet: skip skip reason="needs the repository's compose file and the private Docker image" -->
```bash
docker compose up
```

- **Aouda** at `http://localhost:5000`
- **Aouda Studio** at `http://localhost:3000`

The compose file takes one declaration: an operator in a declaration file, `aouda.json` next to the compose file with its volume line uncommented, and `AOUDA_DECLARATION=/etc/aouda/aouda.json` plus, for a first admin seeded from `{ "password": { "env": "AOUDA_ADMIN_PASSWORD" } }`, `AOUDA_ADMIN_PASSWORD=<something long>` in `.env` (**BL-1464, 0.16.0**; a key-only operator needs no human admin), or, for a throwaway, `AOUDA_DEV_ADMIN=true docker compose up` (**BL-1423, 0.12.0**; the line to read is the `AOUDA-DEV-ADMIN` line of `docker compose logs aouda`). With none, the server waits in setup mode and `/ready` answers `503 setup_required`. The old `AOUDA_SERVER_KEY`, `AOUDA_ROOT_EMAIL` and `AOUDA_ROOT_PASSWORD` are no longer passed. See [Docker](../deployment/docker.md#compose).

Studio connects to Aouda automatically. No additional configuration needed — open `http://localhost:3000` to browse your databases.

**For a real deployment**, declare the databases, keys, roles and schema files instead of creating them by hand, so that a wipe and a plain start bring them back: [Declare a deployment](../guides/declare-a-deployment.md) (**0.15.0**) is one complete working set with a compose file, `aouda plan` and `aouda reload`.

The compose file sets `stop_grace_period: 130s` on the server so Docker waits longer than the host's 120 s `Aouda:ShutdownTimeout`. If you copy the file, keep those two numbers paired — a shorter grace SIGKILLs the process before shutdown has finished. See [Server configuration §8](../guides/server-configuration.md#8-startup-shutdown-and-slow-opens).

Start with one node ([Single-node deployment](../guides/single-node-deployment.md)); for failover, a [replica set](../guides/replication.md).

### Creating Databases via API

Once the server is running, create databases via HTTP. **List and create** (`GET` / `POST /api/databases`) need `manage` on `server`, which only a `_serverauth` principal can hold (the role `admin` does). A service's key does not list or create databases — it checks existence with `GET /api/databases/{name}` (`read` on `<name>/table/*`). Declaring the databases in `aouda.json` needs no call at all.

<!-- snippet: cli bash expect=analytics -->
```bash
# Create a database
curl -X POST http://localhost:5433/api/databases \
  -H "Authorization: Bearer $AOUDA_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{ "name": "demo" }'

# Create a database with a durability level and memory limits
curl -X POST http://localhost:5433/api/databases \
  -H "Authorization: Bearer $AOUDA_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "analytics",
    "durability": "strict",
    "maxMemoryShareBytes": 1073741824
  }'

# List databases
curl -H "Authorization: Bearer $AOUDA_TOKEN" http://localhost:5433/api/databases

# Get database info
curl -H "Authorization: Bearer $AOUDA_TOKEN" http://localhost:5433/api/databases/demo

# Drop a database
curl -X DELETE -H "Authorization: Bearer $AOUDA_TOKEN" http://localhost:5433/api/databases/demo
```

### Connecting with the .NET Client

The client examples that follow use a `products` table and an `orders` table. Declare them in `aouda.schema.json`, and apply the file to the database you made:

<!-- snippet: cli file path=aouda.schema.json -->
```json
{
  "tables": {
    "products": {
      "columns": {
        "id":       { "type": "Int64", "primaryKey": 1 },
        "name":     { "type": "String" },
        "price":    { "type": "Double" },
        "category": { "type": "String", "nullable": true }
      }
    },
    "orders": {
      "columns": {
        "id":       { "type": "Int64", "primaryKey": 1 },
        "customer": { "type": "String" },
        "total":    { "type": "Double" },
        "status":   { "type": "String" }
      }
    }
  }
}
```

<!-- snippet: cli bash expect=Applied -->
```bash
aouda schema apply --file aouda.schema.json --database myapp
```

In a console project (`dotnet new console`):

<!-- snippet: cli harness run="dotnet new console -o cs && cd cs" -->
<!-- snippet: cli bash -->
```bash
dotnet add package Aouda.Client
```

<!-- snippet: cli file path=Program.cs run="dotnet run" expect=1 -->
```csharp
using Aouda.Client;
using Aouda.Client.Auth;
using Aouda.Abstractions.Query;                 // Query, Agg, Source
using static Aouda.Abstractions.Query.Ex;       // Col, Literal, Eq, Lt, …

// Connect to the server and target a specific database, with a key
var client = new AoudaClient(new AoudaClientOptions
{
    ServerUrl = "http://localhost:5433",
    DatabaseName = "myapp",
    Credential = AoudaCredential.Key(Environment.GetEnvironmentVariable("AOUDA_TOKEN")!),
});

// Insert data — the table must exist: create it with `aouda schema apply`
await client.GetTable("products").InsertAsync(new Dictionary<string, object?>
{
    ["id"] = 1,
    ["name"] = "Widget",
    ["price"] = 19.99,
    ["category"] = "Tools"
});

// Insert a typed object: GetTable<Product>("products") names the table (GetTable<Product>() alone is the table "Product")
await client.GetTable<Product>("products").InsertAsync(new Product
{
    Id = 2,
    Name = "Gadget",
    Price = 29.99,
    Category = "Electronics"
});

// Query: a spec; no database named, so the client sends its own
var cheap = await client.QueryAsync(Query.From("products")
    .Where(Lt(Col("price"), Literal(25)))
    .Select(Col("id"), Col("name"), Col("price"))
    .OrderBy(Col("price"), Col("id"))
    .Limit(50)
    .Build());
List<Dictionary<string, object?>> cheapRows = cheap.ToRows();
Console.WriteLine(cheapRows.Count);   // 1: the Widget

public class Product
{
    public long Id { get; set; }
    public string Name { get; set; } = "";
    public double Price { get; set; }
    public string Category { get; set; } = "";
}
```

**Data you already hold as columns** (**Lead S13, 0.6.0**) — read from Parquet or Arrow, a data frame, another database —
goes in as a `ColumnBatch`, without a dictionary per row. It is the fast path for inserts and bulk loads alike:

<!-- snippet: cli file path=Program.cs into=dotnet-client.cs run="dotnet run" after='Console.WriteLine($"{inserted.RowsInserted} inserted, {(await client.GetTable("products").ToListAsync()).Count} in all");' expect="2 inserted, 6 in all" -->
```csharp
using Aouda.Protocol.BulkLoad;

var batch = ColumnBatch.Of(
    ColumnBatchColumn.FromInt64s("id", new long[] { 3, 4 }),
    ColumnBatchColumn.FromStrings("name", new[] { "Sprocket", "Gizmo" }),
    ColumnBatchColumn.FromDecimals("price", new[] { 4.50m, 12.00m }, scale: 2));

var inserted = await client.GetTable("products").InsertAsync(batch);   // InsertResult: RowsInserted, GeneratedValues

var more = ColumnBatch.Of(
    ColumnBatchColumn.FromInt64s("id", new long[] { 5, 6 }),
    ColumnBatchColumn.FromStrings("name", new[] { "Bracket", "Hinge" }),
    ColumnBatchColumn.FromDecimals("price", new[] { 1.25m, 2.50m }, scale: 2));
await client.BulkLoadAsync("products", more);                          // IAsyncEnumerable<ColumnBatch>, a list, or one batch
```

The full .NET client reference — options, inserts, column batches, bulk load, what is retried, errors — is
[.NET Client](../clients/dotnet.md).

#### Client Options

<!-- snippet: ddl file path=cs/Program.cs run="dotnet run --project cs" before='string key = Environment.GetEnvironmentVariable("AOUDA_TOKEN")!;' after='Console.WriteLine("missing table: " + (await client.GetTable("nosuch").ToListAsync()).Count);' expect="missing table: 0" -->
```csharp
using Aouda.Client;
using Aouda.Client.Auth;
using Aouda.Client.Resilience;   // RetryPolicy, CircuitBreakerPolicy, AuthFailurePolicy

var client = new AoudaClient(new AoudaClientOptions
{
    ServerUrl = "http://localhost:5433",
    DatabaseName = "myapp",
    Credential = AoudaCredential.Key(key),
    Timeout = TimeSpan.FromSeconds(30),
    AutoCreateSchema = true,       // The first typed insert creates a missing table
    TreatMissingAsEmpty = true,    // Missing tables = empty, not error
    RetryPolicy = RetryPolicy.Default,
    CircuitBreakerPolicy = CircuitBreakerPolicy.Disabled,
});
```

##### A rejected key is not a retry (**BL-1386, 0.11.0**)

The client does not retry a rejected key (a signed-in session may refresh its token; a key cannot): HTTP 401 (`AUTH_KEY_MALFORMED`, `AUTH_CREDENTIAL_*`) or an HTTP 403 that refuses the credential itself (`AUTH_WRONG_AUTH_DATABASE`). Retrying with the same key cannot succeed, and a writer that treats the error as "try again later" drops or endlessly re-buffers every row while the key is bad. `AuthFailurePolicy` makes it explicit, and is opt-in (the default changes nothing). It is an option of the client, in `Aouda.Client.Resilience`:

<!-- snippet: ddl file path=cs/Program.cs run="dotnet run --project cs" before='using Aouda.Client; using Aouda.Client.Auth; using Aouda.Client.Resilience; var alerts = new Alerts(); var options = new AoudaClientOptions { ServerUrl = "http://localhost:5433", DatabaseName = "myapp", Credential = AoudaCredential.Session("a.refused.token"),' after='}; using var client = new AoudaClient(options); for (int i = 0; i < 3; i++) try { await client.GetTable("orders").ToListAsync(); } catch (Exception e) { Console.WriteLine(e.GetType().Name); } class Alerts { public void Raise(string text) => Console.WriteLine(text); }' expect=AoudaAuthenticationFatalException expect="Aouda rejected our key: AUTH_" -->
```csharp
AuthFailurePolicy = new AuthFailurePolicy
{
    FailFast = true,       // throw AoudaAuthenticationFatalException: stop, the credential is bad
    SustainedAfter = 3,    // consecutive failures with no success between them (default 3)
    OnSustained = info =>  // once per streak; carries no key
        alerts.Raise($"Aouda rejected our key: {info.ErrorCode} x{info.ConsecutiveFailures} since {info.FirstSeenAt:u}"),
}
```

`AoudaAuthenticationFatalException` is an `AoudaAuthenticationException` (an existing `catch` still sees it) with the original failure as `InnerException`. A batch writer (`CreateBatchWriter`) faults on one even when `ContinueOnError` is set, instead of dropping batch after batch; `BulkLoadAsync` surfaces it on `:begin`. A 403 `AUTH_POLICY_DENIED` (and `AUTH_ROW_DENIED`, `AUTH_EMBARGO_UNSUPPORTED`) is not an authentication failure: the key is valid and a different table may be allowed. The streak counts HTTP requests through the client's transport; a realtime socket's own handshake is not counted, and an authentication failure does not count toward the circuit breaker. The client does not persist or re-send what it could not write: a caller that must not lose rows holds them until the key is fixed (a durable spool is a separate card, BL-1387, not built). An HTTP 403 now reports `StatusCode` 403 (it reported 400), and an authentication failure's `ErrorCode` carries the server's code (the client reads both of the server's error shapes), so the 403 refusals match the policy.

### Connecting with the TypeScript Client

<!-- snippet: cli harness run='cd .. && mkdir ts && cd ts && npm init -y && npm pkg set type=module scripts.ex="f() { tsc --noEmit --strict --skipLibCheck --target es2022 --module nodenext --types node \$1 && tsx \$1; }; f" && npm install tsx typescript @types/node' -->
<!-- snippet: cli bash -->
```bash
npm install @aouda/client
```

This example inserts the same products as the .NET one, so after that one it is refused as a duplicate key: run one of the two, or use other ids.

<!-- snippet: cli harness run="curl -fsS -X DELETE http://localhost:5433/api/databases/myapp/tables/products/rows -H \"Authorization: Bearer $AOUDA_TOKEN\" -H \"Content-Type: application/json\" -d '{\"database\":\"myapp\",\"where\":{\"type\":\"call\",\"fn\":\"gte\",\"args\":[{\"type\":\"colRef\",\"col\":\"id\"},{\"type\":\"literal\",\"value\":0}]}}'" -->
<!-- snippet: cli file path=client.ts run="npm run -s ex -- client.ts" expect=Doohickey -->
```typescript
import { createAoudaClient, fx } from "@aouda/client";

const client = createAoudaClient({
  serverUrl: "http://localhost:5433",
  database: "myapp",
  apiKey: process.env.AOUDA_TOKEN,
});

await client.connect();

// Insert
await client.table("products").insert({
  id: 1,
  name: "Widget",
  price: 19.99,
  category: "Tools",
});

// Insert many
await client.table("products").insertMany([
  { id: 2, name: "Gadget", price: 29.99, category: "Electronics" },
  { id: 3, name: "Doohickey", price: 9.99, category: "Tools" },
]);

// Query: client.query(...) writes a query spec
const results = await client.query("products")
  .where(fx.lt(fx.col("price"), fx.lit(25)))
  .select(fx.col("id"), fx.col("name"), fx.col("price"))
  .orderBy(fx.col("price"), fx.col("id"))
  .limit(50)
  .execute();

console.log(results.rows);
```

#### Typed TypeScript Client

Describe the rows as types for type-safe queries. The server writes them from its schema:

<!-- snippet: cli bash -->
```bash
curl -s http://localhost:5433/api/databases/myapp/schema/typescript \
  -H "Authorization: Bearer $AOUDA_TOKEN" > schema.ts
```

or you write them:

<!-- snippet: cli file path=typed.ts run="npm run -s ex -- typed.ts" after='console.log("rows", results.rows.length, results.rows[0].name.length > 0);' expect="rows 3 true" -->
```typescript
import { createAoudaClient, SchemaLike } from "@aouda/client";

interface Product {
  id: number;
  name: string;
  price: number;
  category: string;
}

interface AppSchema extends SchemaLike {
  tables: {
    products: Product;
  };
}

const client = createAoudaClient<AppSchema>({
  serverUrl: "http://localhost:5433",
  database: "myapp",
  apiKey: process.env.AOUDA_TOKEN,
});

// client.query("products") returns QueryBuilder<Product> — fully typed
const results = await client.query("products").execute();
// results.rows is Product[]; client.table("products") is the typed handle for writes
```

### Tables API (TypeScript)

<!-- snippet: cli file path=tables.ts into=ts-client.ts run="npm run -s ex -- tables.ts" after='console.log(tables.length, schema.name, (await client.tables.get("order_lines")).columns.length, typeof rels);' expect="2 products 4 object" -->
```typescript
// List tables
const tables = await client.tables.list();

// Get table schema
const schema = await client.tables.get("products");

// Create table explicitly
await client.tables.createTable({
  database: "myapp",
  name: "order_lines",
  columns: [
    { name: "id", type: "Int64", primaryKeyOrder: 1 },
    { name: "product_id", type: "Int64" },
    { name: "quantity", type: "Int32" },
    { name: "total", type: "Decimal", precision: 18, scale: 2 },
  ],
});

// Schema relationships (for ER diagrams)
const rels = await client.tables.relationships();
```

### Databases API (TypeScript)

<!-- snippet: cli file path=databases.ts into=ts-client.ts run="npm run -s ex -- databases.ts" after='console.log(JSON.stringify(dbs).includes("myapp"), JSON.stringify(await client.databases.list()).includes("reports"));' expect="true false" -->
```typescript
// List databases
const dbs = await client.databases.list();

// Create database
await client.databases.create("reports");

// Drop database
await client.databases.drop("reports");
```

---

## 5. Working with Data

These patterns work in both embedded and server modes. The API is the same — `IAoudaDatabase` (embedded) and `AoudaClient` (server) expose matching methods.

The examples use an `orders` table with the columns `id` (the primary key), `customer`, `total`, `status` and, for the later queries, the nullable `category`, `notes`, `customerId` and `amount`.

### Insert

<!-- snippet: emb2 harness run="dotnet new console -o emb2 && cd emb2 && dotnet add package Aouda.Embedded" -->
<!-- snippet: emb2 file path=Program.cs into=embedded-orders.cs run="dotnet run" after='Console.WriteLine("orders " + (await db.GetTable("orders").ToListAsync()).Count);' expect="orders 6" -->
```csharp
using Aouda.Abstractions.Attributes;

// Dictionary insert: the table exists already
await db.GetTable("orders").InsertAsync(new Dictionary<string, object?>
{
    ["id"] = 1,
    ["customer"] = "Acme",
    ["total"] = 249.99,
    ["status"] = "pending"
});

// Typed insert: GetTable<Order>("orders") names the table; GetTable<Order>() alone is the table "Order"
await db.GetTable<Order>("orders").InsertAsync(new Order
{
    Id = 2, Customer = "Globex", Total = 500.00m, Status = "shipped"
});

public class Order
{
    public long Id { get; set; }
    public string Customer { get; set; } = "";
    [AoudaDecimal(18, 2)]
    public decimal Total { get; set; }
    public string Status { get; set; } = "";
}
```

### Query with Predicates

A read is a **query spec**: `from` (a table, an alias, a source filter), `where` (an expression), `select`, `orderBy`, `offset`,
`limit` and, for aggregates and joins, `group` and `joins`. The C# builder (`Query.From(…)`, with `Ex` for expressions) is shared by the embedded database and the
client, and `@aouda/client` has the same one (`client.query(…)` with `fx`). Every builder writes the JSON of the [HTTP API](../reference/http-api/databases-and-queries.md#post-apidatabasesdbquery).

<!-- snippet: emb2 file path=Program.cs into=embedded-orders.cs run="dotnet run" after='Console.WriteLine("ids " + string.Join(",", results.Data[0].Cast<object>()));' expect="ids 3,4" -->
```csharp
// Filter + select + order + limit
var results = await db.QueryAsync(Query.From("orders")
    .Where(And(Gte(Col("total"), Literal(100)), Eq(Col("status"), Literal("pending"))))
    .Select(Col("id"), Col("customer"), Col("total"))
    .OrderBy(Col("total").Desc(), Col("id"))
    .Limit(20)
    .Offset(0)
    .Build());
```

A comparison is a function over expressions: `Eq`, `Ne`, `Gt`, `Gte`, `Lt`, `Lte`, `In`, `NotIn`, `Like`, `IsNull`, `IsNotNull`, combined with `And`, `Or` and `Not`
(a second `Where` is ANDed with the first). `Ne` (not `neq`) is the not-equal function. A comparison with a literal `null` is refused `400 QUERY_NULL_COMPARISON`, since it is never
true: write `IsNull` / `IsNotNull`. A null in a column makes a comparison unknown, and a row whose filter is unknown is not returned (`Not(Eq(tier, "gold"))` leaves out a row whose `tier` is
null). An `In` / `NotIn` without a list is refused by the server (`400`). `Like` is ordinal and case-sensitive; `.IgnoringCase()` on an `Eq`, `Ne`, `In`, `NotIn` or `Like` ignores case.
A value from the caller is a **parameter** (`Param("t")`, bound by `.Param("t", value)`; an array for an `In`), not text in the spec.

<!-- snippet: emb2 file path=Program.cs into=embedded-orders.cs run="dotnet run" after='Console.WriteLine("ids " + string.Join(",", byIds.Data[0].Cast<object>()));' expect="ids 3" -->
```csharp
// Several values: In over literals
var byIds = await db.QueryAsync(Query.From("orders")
    .Where(In(Col("id"), Literal(1), Literal(2), Literal(3)))
    .OrderBy(Col("id"))
    .Build());
```

The same query as HTTP, a customer filter with a parameter that is an array. `where` is an expression tree: a `call` of a function with `args`, a `colRef`, a `literal`, a `param`.

<!-- golden: params-ad-hoc -->
```http
POST /api/databases/shop/query
Content-Type: application/json

{
  "database": "shop",
  "from": { "table": "customers" },
  "where": {
    "type": "call", "fn": "and",
    "args": [
      { "type": "call", "fn": "eq", "args": [{ "type": "colRef", "col": "tier" }, { "type": "param", "name": "t" }] },
      { "type": "call", "fn": "in", "args": [{ "type": "colRef", "col": "regionId" }, { "type": "param", "name": "rs" }] }
    ]
  },
  "select": [{ "expr": { "type": "colRef", "col": "id" } }],
  "orderBy": [{ "expr": { "type": "colRef", "col": "id" } }],
  "params": { "t": "silver", "rs": [1, 3] }
}
```

<!-- snippet: skip skip reason="the answer to the request above, shown not run" -->
```json
{ "columns": ["id"], "types": ["Int64"], "data": [[3, 5]], "rowCount": 2 }
```

A query with no `limit` answers at most 1 000 rows (`limit` is 1 to 10 000). A page that can be continued names its `nextCursor`; send it back as `after` for the next one
([HTTP API](../reference/http-api/databases-and-queries.md#post-apidatabasesdbquery)).

### Common Data Operation Errors

**Table not found:** Querying a table that does not exist throws `AoudaNotFoundException` (HTTP 404) unless `TreatMissingAsEmpty` is `true` (the default in `AoudaEmbeddedOptions`, not in `AoudaClientOptions`).

<!-- snippet: ddl file path=cs/Program.cs run="dotnet run --project cs" before='using Aouda.Client; using Aouda.Client.Auth; string key = Environment.GetEnvironmentVariable("AOUDA_TOKEN")!;' after='Console.WriteLine("missing table: " + (await client.GetTable("nosuch").ToListAsync()).Count);' expect="missing table: 0" -->
```csharp
// AoudaClientOptions.TreatMissingAsEmpty defaults to false — throws if table missing
// AoudaEmbeddedOptions.TreatMissingAsEmpty defaults to true — returns empty

// For the server client, enable it explicitly:
var client = new AoudaClient(new AoudaClientOptions
{
    ServerUrl = "http://localhost:5433",
    DatabaseName = "myapp",
    Credential = AoudaCredential.Key(key),
    TreatMissingAsEmpty = true  // returns empty list for non-existent tables
});
```

**Schema mismatch on insert:** Inserting a value of the wrong type (e.g., a string into an `Int64` column) is refused with HTTP 400, and the message names the row, the column and its type:

<!-- snippet: skip skip reason="an error body, shown not sent" -->
```json
{
  "error": "Row 0: primary-key column 'id' (Int64) cannot accept this value. Cannot convert 'abc' to Int64. (Parameter 'value') (Parameter 'rows')",
  "code": "INVALID_REQUEST",
  "details": null,
  "requestId": null
}
```

**Insert without AutoCreateSchema (server mode):** If `AutoCreateSchema` is `false` (the default in `AoudaClientOptions`) and the table does not exist, inserting throws `AoudaNotFoundException`. Create the table first, or set `AutoCreateSchema = true` and insert a typed row: a dictionary insert creates no table.

**Missing credential:** A request with no key and no session is HTTP 401 with `AUTH_CREDENTIAL_MISSING`. See [Section 8](#8-server-authentication--securing-database-access) for the full error code table.

### Between, In and Null (Embedded and Server)

An expression is the same on both: a range is two comparisons, a list is `In`, and a null test is `IsNull`.

<!-- snippet: emb2 file path=Program.cs into=embedded-orders.cs run="dotnet run" after='Console.WriteLine("ids " + string.Join(",", results.Data[0].Cast<object>()) + " and " + string.Join(",", filtered.Data[0].Cast<object>()));' expect="ids 3,4 and 4,5" -->
```csharp
var results = await db.QueryAsync(Query.From("orders")
    .Where(And(Gte(Col("total"), Literal(100)), Eq(Col("status"), Literal("pending"))))
    .Select(Col("id"), Col("customer"), Col("total"))
    .OrderBy(Col("total").Desc(), Col("id"))
    .Limit(20)
    .Build());

// Between, In, IsNull
var filtered = await db.QueryAsync(Query.From("orders")
    .Where(And(
        Gte(Col("total"), Literal(50)), Lte(Col("total"), Literal(200)),
        In(Col("category"), Literal("electronics"), Literal("tools")),
        IsNull(Col("notes"))))
    .OrderBy(Col("id"))
    .Build());
```

The engine's own read builders (`engine.Table(…).Where(r => r.Col(…))`, `Between`, `GroupBy`, `AggregateAsync`) are not public.

### TypeScript Queries

<!-- snippet: cli file path=queries.ts into=ts-client.ts run="npm run -s ex -- queries.ts" before='await client.table("orders").insertMany([{ id: 1, customer: "Acme", total: 250, status: "pending" }, { id: 2, customer: "Globex", total: 20, status: "pending" }]);' expect="1 Acme 250" -->
```typescript
import { desc, fx } from "@aouda/client";

const results = await client.query("orders")
  .where(fx.gte(fx.col("total"), fx.lit(100)))     // a second where is ANDed
  .where(fx.eq(fx.col("status"), fx.lit("pending")))
  .select(fx.col("id"), fx.col("customer"), fx.col("total"))
  .orderBy(desc(fx.col("total")), fx.col("id"))
  .limit(20)
  .offset(0)
  .execute();

// Access results
for (const row of results.rows) {
  console.log(row.id, row.customer, row.total);
}

// every page of a query that can be continued
for await (const page of client.query("orders").orderBy(fx.col("id")).limit(500).pages()) {
  console.log(page.rows.length);
}
```

`results.nextCursor` is set when more rows follow and the order lets the query continue; `.after(cursor)` asks for the next page. `fx.eq(…, fx.lit(null))` is refused
`QUERY_NULL_COMPARISON`: use `fx.isNull`.

### Update and Delete

A write names its rows with an expression, as its first argument, and the server refuses a write with no `where`. `truncate()` is the call that
clears a table.

<!-- snippet: cli file path=writes.ts into=ts-client.ts run="npm run -s ex -- writes.ts" after='console.log("left", (await client.query("orders").execute()).rows.map((r) => r.id).join());' expect="left 2" -->
```typescript
import { fx } from "@aouda/client";

// Update — the rows `where` selects
await client.table("orders")
  .update(fx.eq(fx.col("id"), fx.lit(1)), { status: "shipped" });

// Delete
await client.table("orders")
  .delete(fx.eq(fx.col("id"), fx.lit(1)));
```

<!-- snippet: cli harness run="cd ../cs" -->
<!-- snippet: cli file path=Program.cs into=dotnet-client.cs run="dotnet run" before='await client.GetTable("orders").InsertAsync(new Dictionary<string, object?> { ["id"] = 1, ["customer"] = "Acme", ["total"] = 250.0, ["status"] = "pending" });' after='Console.WriteLine("left " + (await client.GetTable("orders").ToListAsync()).Count);' expect="left 1" -->
```csharp
// .NET — the same: the filter is the first argument
await client.GetTable("orders")
    .UpdateAsync(Eq(Col("id"), Literal(1)), new Dictionary<string, object?> { ["status"] = "shipped" });

await client.GetTable("orders")
    .DeleteAsync(Eq(Col("id"), Literal(1)));
```

The same delete over HTTP (`DELETE /api/databases/{db}/tables/{name}/rows`; golden `write-where`):

<!-- golden: write-where -->
```json
{
  "database": "shop",
  "where": { "type": "call", "fn": "eq", "args": [{ "type": "colRef", "col": "status" }, { "type": "literal", "value": "cancelled" }] }
}
```

**Bulk mutation features (P27):** The update and delete surfaces have been extended with:

- **Expression SET** — evaluate server-side expressions without a read round-trip:
  <!-- snippet: ddl file path=ts/set.ts into=ts-client.ts run="AOUDA_DATABASE=extra npm run --prefix ts -s ex -- set.ts" before='import { fx } from "@aouda/client"; await client.table("products").insert({ id: 1, status: "active", price: 10, attempts: 0 });' after='console.log(JSON.stringify((await client.query("products").execute()).rows));' expect="\"price\":9,\"attempts\":1" -->
  ```ts
  await client.table('products')
    .update(fx.eq(fx.col('status'), fx.lit('active')), { price: { $mul: 0.9 }, attempts: { $inc: 1 } });
  ```
- **TRUNCATE** — clear all rows atomically (requires `Truncate` auth scope):
  <!-- snippet: ddl file path=ts/truncate.ts into=ts-client.ts run="AOUDA_DATABASE=extra npm run --prefix ts -s ex -- truncate.ts" before='await client.table("logs").insert({ id: 1 });' after='console.log("left", (await client.query("logs").execute()).rows.length);' expect="left 0" -->
  ```ts
  await client.table('logs').truncate();
  ```
- **DELETE with LIMIT** — safe rolling deletes with a `hasMore` loop:
  <!-- snippet: ddl file path=ts/limit.ts into=ts-client.ts run="AOUDA_DATABASE=extra npm run --prefix ts -s ex -- limit.ts" before='import { fx } from "@aouda/client"; const cutoff = "2021-01-01T00:00:00Z"; await client.table("auditLog").insert({ id: 1, createdAt: "2020-01-01T00:00:00Z" });' after='console.log("deleted", result.rowsAffected);' expect="deleted 1" -->
  ```ts
  const result = await client.table('auditLog')
    .delete(fx.lt(fx.col('createdAt'), fx.lit(cutoff)), {   // cutoff: an ISO-8601 text
      orderBy: [fx.col('createdAt')],
      limit: 1000,
    });
  // result.hasMore → true if more rows remain
  ```
- **RETURNING** — capture which rows were changed in the same response:
  <!-- snippet: ddl file path=ts/returning.ts into=ts-client.ts run="AOUDA_DATABASE=extra npm run --prefix ts -s ex -- returning.ts" before='import { fx } from "@aouda/client"; const now = "2021-01-01T00:00:00Z"; await client.table("sessions").insert({ id: 1, userId: 7, expiresAt: "2020-01-01T00:00:00Z" });' after='console.log(JSON.stringify(result.rows));' expect="\"userId\":7" -->
  ```ts
  const result = await client.table('sessions')
    .delete(fx.lt(fx.col('expiresAt'), fx.lit(now)), { returning: ['id', 'userId'] });
  // result.rows contains the deleted session data
  ```
- **Computed columns in SELECT** — server-side column math without storing, as a `select` item:
  <!-- snippet: ddl file path=ts/computed.ts into=ts-client.ts run="AOUDA_DATABASE=extra npm run --prefix ts -s ex -- computed.ts" before='import { fx } from "@aouda/client"; ' after='console.log(JSON.stringify(result.rows));' expect="\"discounted\":8.1" -->
  ```ts
  const result = await client.query('products')
    .select(fx.col('id'), fx.mul(fx.col('price'), fx.lit(0.9)).as('discounted'))
    .execute();
  ```

For the full reference, examples, and common patterns, see the
[Bulk Mutations guide](../guides/bulk-mutations.md).

### Aggregations

An aggregate is a `group` of the query spec, and it reads the same on every surface. The keys come first, then one column per aggregate, in the order you
wrote them; `Having` filters the groups after they are computed. A `SUM` over no value is `null`, not `0` (**BL-757, 0.3.0**). A count is the `count` aggregate: there is no separate
count route.

On an `orders` table with `customerId`, `amount` and `status` columns:

<!-- snippet: emb2 file path=Program.cs into=embedded-orders.cs run="dotnet run" after='Console.WriteLine($"{string.Join(",", byCustomer.Data[0].Cast<object>())} totals {string.Join(",", byCustomer.Data[2].Cast<object>())} paid {totals.Data[0].GetValue(0)}");' expect="1,2 totals 370" expect="paid 2" -->
```csharp
// golden: group-having — one row per customer: customerId, orders, total
var byCustomer = await db.QueryAsync(Query.From("orders")
    .GroupBy(Col("customerId"))
    .Aggregate(Agg.Count().As("orders"), Agg.Sum(Col("amount")).As("total"))
    .Having(Gt(Col("total"), Literal(100)))
    .OrderBy(Col("total").Desc())
    .Build());

// No GroupBy: one row over every matching row
var totals = await db.QueryAsync(Query.From("orders")
    .Where(Eq(Col("status"), Literal("paid")))
    .Aggregate(Agg.Count().As("count"), Agg.Sum(Col("amount")).As("total"))
    .Build());
```

The same question over HTTP (`POST /api/databases/shop/query`), and its answer; a decimal sum is a string at its scale:

<!-- golden: group-having -->
```json
{
  "database": "shop",
  "from": { "table": "orders" },
  "group": {
    "by": [{ "expr": { "type": "colRef", "col": "customerId" } }],
    "aggregates": [
      { "fn": "count", "as": "orders" },
      { "fn": "sum", "arg": { "type": "colRef", "col": "amount" }, "as": "total" }
    ]
  },
  "having": { "type": "call", "fn": "gt", "args": [{ "type": "colRef", "col": "total" }, { "type": "literal", "value": 100 }] },
  "orderBy": [{ "expr": { "type": "colRef", "col": "total" }, "descending": true }]
}
```

<!-- snippet: skip skip reason="the answer to the request above, shown not run" -->
```json
{
  "columns": ["customerId", "orders", "total"],
  "types": ["Int64", "Int64", "Decimal(38,2)"],
  "data": [[3, 1], [2, 2], ["233.25", "200.50"]],
  "rowCount": 2
}
```

In TypeScript the same query is `client.query("orders").groupBy(fx.col("customerId")).aggregate(agg.count().as("orders"), agg.sum(fx.col("amount")).as("total")).having(…)`
(`import { agg, fx } from "@aouda/client"`). Joins, `distinct` and `pick` are parts of the same spec; see the [HTTP API](../reference/http-api/databases-and-queries.md#post-apidatabasesdbquery).

---

## 6. Schema Management

### Schema-on-Write (Automatic)

When `AutoCreateSchema` is enabled (the default in embedded mode), the first insert of a **typed row** into a missing table creates it, with the columns of the class. A dictionary insert does not create a table, whatever the option says. **Auto-increment must be declared explicitly** using `[AutoIncrement]` — plain integer properties are not auto-assigned by the server:

<!-- snippet: emb2 file path=Program.cs into=embedded-db.cs run="dotnet run" after='foreach (var e in await db.GetTable<Event>().ToListAsync()) Console.WriteLine($"{e.Name} has id {e.Id}");' expect="page_view has id 1" -->
```csharp
using Aouda.Abstractions.Attributes;

await db.GetTable<Event>().InsertAsync(new Event { Name = "page_view", Timestamp = DateTime.UtcNow });
// Table "Event" created; the engine assigns Id

public class Event
{
    [PrimaryKey, AutoIncrement]       // server assigns an incrementing Int64 on insert
    public long Id { get; set; }
    public string Name { get; set; } = "";
    public DateTime Timestamp { get; set; }
    public double DurationMs { get; set; }
    public bool IsBot { get; set; }
}
```

> **Why explicit attributes?**
> Aouda requires `[AutoIncrement]` instead of inferring auto-increment from a property name. This means the schema is fully described in the code — there are no hidden naming conventions to trip over, and renaming a property never silently changes the storage behavior.

**`[AutoIncrement]` vs. `[PrimaryKey]`** — these are two independent concerns:

| Attribute | Meaning |
|---|---|
| `[PrimaryKey]` | This column is the primary key (uniqueness). On 0.20.1 the embedded engine ignores it when it creates a table from a type ([declare the key](#upsert-in-process)). |
| `[AutoIncrement]` | The server assigns the value on insert (auto-incrementing integer). |

Use both together for the common surrogate-key pattern. You can have a primary key without auto-increment (e.g. a `Guid` you supply), or an auto-incrementing column that is not the primary key.

`[AutoIncrement]` behaves identically in both embedded mode and server mode — there are no naming conventions or implicit rules in either path.

### How a C# property becomes a column type

`SchemaInferrer` maps each property through this table. It is the same map used by
`AutoCreateSchema` (create the table) and by a typed insert's `shape` (the types of the columns the table lacks,
sent with the first typed insert of the row type), so this table is what a column the client
has added looks like.

| C# type | Column `type` |
|---|---|
| `bool` | `Bool` |
| `byte` | `Byte` |
| `short` / `int` / `long` | `Int16` / `Int32` / `Int64` |
| `ushort` / `uint` / `ulong` | `UInt16` / `UInt32` / `UInt64` |
| `float` / `double` | `Float32` / `Double` |
| `decimal` | `Decimal(p,s)` from the property's `[AoudaDecimal(p, s)]`, which it must carry (**LoadSpeed S13, 0.4.0**: a `decimal` property without it is refused, naming the property — see [`Decimal(p,s)`](../guides/schema.md#decimalps-a-decimal-stored-as-a-scaled-integer-columnarcore-s13-020)) |
| `string` | `String` |
| `DateTime` / `DateTimeOffset` | `Timestamp` |
| `DateOnly` | `Date` |
| `Guid` | `Guid` |
| `T?` (`Nullable<T>`) | the underlying `T`'s type, `nullable: true` |
| **`enum`** | **the type of its *underlying* integral type — `Int32` unless the enum declares otherwise** |

Anything else throws `NotSupportedException` at inference time, naming the type.

A `DateTime` of kind `Local` or `Utc` is written with its offset, and a `DateTime` of kind `Unspecified` (`new DateTime(2026, 3, 1)`) is
read as UTC; a `Timestamp` is the instant and a `Date` is the calendar day on the value, on every machine. See
[Timestamp — time zones](../reference/timestamp.md#which-instant-which-day-time-zones-bl-1225-090) (**BL-1225, 0.9.0**).

**Read back**, the SDKs give every value exactly, on every transport, a query and a subscription alike. In C#: a `Timestamp` is a UTC `DateTime` (to the 100-ns tick), a `Date` a
`DateOnly`, and a `Decimal(p,s)` a `decimal` up to 28 digits and a `Decimal128` past that (a `Decimal128` into a `decimal` property is exact or an `OverflowException` that names the column, never rounded). In
TypeScript: a decimal is a `string` at its scale (`"187.50"`), a `Timestamp` is its ISO 8601 text in UTC (`"2026-11-30T15:30:00.1234567Z"`), a `Date` is `"yyyy-MM-dd"`, and an `Int64` past 2^53 − 1 is a `bigint`; the client's
`dates` option turns the text into `Date` or `Temporal` objects on request. A live subscription tells you about a TRUNCATE (`truncated`) and a bulk load (`loaded`, which ends it: the SDK subscribes again and a new snapshot
follows). The forms: [.NET values](../clients/dotnet.md#values-in-an-answer), [TypeScript values](../clients/typescript.md#values-in-an-answer).

> **⚠️ An enum is `Int32` unless you say otherwise.**
>
> A C# enum declared the ordinary way —
>
> <!-- snippet: emb2 file path=Program.cs into=embedded-db.cs run="dotnet run" after='Console.WriteLine(RoomType.Group);' expect=Group -->
> ```csharp
> public enum RoomType { Direct = 0, Group = 1, Public = 2 }
> ```
>
> — has an underlying type of `int`, so a table the client **creates** (`AutoCreateSchema`), and a column it **adds**, is `Int32`, however small the
> values are. A table whose schema file declares `"Type": { "type": "Byte" }` keeps its `Byte` column: since **BL-1179** the client no
> longer compares the model with the table, a typed insert writes the enum's integer, and the server stores it when it fits (0–255) and refuses it
> when it does not. (Before, the first typed write through `AutoReconcileSchema` failed with `AoudaSchemaException: … column 'Type' has type 'Byte' in the
> database but the model expects 'Int32'`; that option is deleted.) Nothing is migrated automatically, and that is deliberate: widening a populated column rewrites it,
> which is a decision an operator makes, not a side effect of an application's first insert. To make the model and the schema agree, either:
>
> - **Change the schema to match the model** — `"Type": { "type": "Int32" }`. Correct for a new or empty table, and the default choice.
> - **Change the enum to match the schema** — `public enum RoomType : byte { … }`. Correct when the `Byte` column already holds data you would rather not
>   rewrite, and when the value range genuinely is 0–255.
>
> If the column is already populated and you need it widened, do it explicitly through
> `ISchemaOperations.ApplyAsync` (a Tier-1 widening; see
> [Schema § changing a column type](../guides/schema.md#columndefinition-entry-in-columns)). On an `open` table
> ([Schema evolution](../guides/schema.md#schema-evolution)) a write whose number does not fit a column widens it by itself, along the same lossless promotions.
>
> The same trap applies to any property whose C# type you have not checked against the schema
> file. `bool IsPublic` is `Bool`, not `String`; `DateOnly` is `Date`, not `Timestamp`.

> **⚠️ A typed write never changes a table by DDL.** (it was the reconcile of **BL-1178, 0.9.0**)
>
> `UpdateAsync(new { name = "b" })` sets `name` and leaves every other column in place. A typed insert writes the row type's columns
> and drops nothing: a derived column such as `SearchText`, a server-stamped column, or a column left off the row type stays. What the
> client does tell the server is the types of the columns the table **lacks** — the first typed insert of a row type reads the table's columns once
> and sends those types as the insert's `shape` — and the **table's `schemaEvolution`** decides what happens:
>
> | The table is | A row type with a property the table lacks |
> |---|---|
> | `inferred` or `open` (what `AutoCreateSchema` creates) | the column is added, nullable, typed from the property (`DateTime` `Timestamp`, `[AoudaDecimal(18,4)]` `Decimal(18,4)`) |
> | `declarative` (the default of a table created over HTTP; every table a schema file declares) | `409 SCHEMA_EVOLUTION_FORBIDDEN`, an `AoudaException` with that `ErrorCode`, and the table is unchanged |
>
> So a service that writes to tables `aouda.schema.json` declares needs no option: add the property's column to the file, or the write is refused. There is no
> `AutoReconcileSchema` or `ReconcilePolicy` any more. Bulk load adds no column from a model.


### Seeding explicit IDs (identity-insert)

Sometimes you need to insert **client-chosen** values into an `autoIncrement` column (reserved ranges, reseed from another system, literal `0`) **without** flipping the column to manual via schema apply (BL-126). Use request-scoped **identity-insert**:

| Mode | When to use |
|------|-------------|
| Normal insert (`identityInsert` omitted/`false`) | Everyday writes. `0` or **omitting** the column means “please generate” (`generatedValues` returns the allocated id; BL-429). An explicit non-zero id is stored, and the counter moves past it so a later generated id cannot repeat it (**ColumnarMerge S02, 0.2.0**) — whether sent as an integer, a numeric string or an integral number such as `5.0` (**BL-703, 0.2.0**). |
| Identity-insert (`identityInsert: true`) | Seed / reserved IDs. Every autoIncrement column required and non-null; `0` is a real stored value; after success the counter is past the highest id inserted, and it never goes back. |
| Schema toggle (BL-126) | Permanently switch the column between Auto and Manual for all future writes. |
| Bulk-load `options.identityInsert` (BL-131) | Same semantics as identity-insert for large P20 begin/append/commit jobs — see [Bulk Load guide](../guides/bulk-load.md). |

<!-- snippet: emb2 file path=Program.cs into=embedded-db.cs run="dotnet run" before='await db.Schema.CreateTableAsync(new Aouda.Protocol.Schema.CreateTableRequest { Name = "t", Columns = [new() { Name = "Id", Type = "Int64", PrimaryKeyOrder = 1, IsAutoIncrement = true }, new() { Name = "Name", Type = "String" }] }); var table = db.GetTable("t");' after='foreach (var r in await table.ToListAsync()) Console.WriteLine($"{r["Id"]} {r["Name"]}");' expect="1001 Auto" -->
```csharp
// C# / Embedded — Bond equivalent: isAutoIncrementDisabled: true
await table.InsertAsync(
    new Dictionary<string, object?> { ["Id"] = 1000L, ["Name"] = "Seeded" },
    identityInsert: true);

// Next normal insert gets 1001
await table.InsertAsync(new Dictionary<string, object?> { ["Id"] = 0L, ["Name"] = "Auto" });
```

<!-- snippet: ddl file path=ts/identity.ts into=ts-client.ts run="AOUDA_DATABASE=extra npm run --prefix ts -s ex -- identity.ts" after='const made = await client.table("orders").insert({ status: "auto" }); console.log(JSON.stringify(made));' expect="1001" -->
```typescript
await client.table("orders").insert(
  { id: 1000, status: "seeded" },
  { identityInsert: true }
);

await client.table("orders").insertMany(
  [
    { id: 0, status: "literal-zero" },
    { id: 500, status: "reserved" },
  ],
  { identityInsert: true }
);
// The next auto-generated id is 1001: the counter stays past the 1000 above. On a new table it would be 501
```

<!-- snippet: skip skip reason="the request body of the same insert, shown not sent" -->
```http
POST /api/databases/mydb/tables/orders/rows
Content-Type: application/json

{
  "database": "mydb",
  "table": "orders",
  "identityInsert": true,
  "columns": ["id", "status"],
  "data": [[1000], ["seeded"]]
}
```

Over HTTP the rows are column arrays: `columns`, and `data` with one array per column (**Lead S12, 0.6.0**: a `rows` array of
objects is refused `400 ROW_OBJECTS_UNSUPPORTED`; see [the write body](../reference/http-api/data-mutation.md#column-arrays-the-write-body)).
The SDK calls above still take rows.

Rules of thumb:
- Prefer identity-insert over temporarily disabling `autoIncrement` for one-shot seeds.
- Prefer [bulk-load identity-insert](../guides/bulk-load.md) when the seed is large enough for the P20 protocol.
- Studio's Add Row dialog has an identity-insert checkbox for a table with an identity column; the API and the SDKs take it too (BL-130/131).

### Explicit Schema Definition

For production use, you often want explicit control over data types, primary keys, partition keys, and auto-increment:

<!-- snippet: ddl file path=cs/Program.cs run="dotnet run --project cs" before='using Aouda.Client; using Aouda.Client.Auth; using Aouda.Protocol.Schema; using var client = new AoudaClient(new AoudaClientOptions { ServerUrl = "http://localhost:5433", DatabaseName = "myapp", Credential = AoudaCredential.Key(Environment.GetEnvironmentVariable("AOUDA_TOKEN")!) });' after='Console.WriteLine("created");' expect=created -->
```csharp
// The same request in the .NET client (client.Schema) and the embedded engine (db.Schema)
await client.Schema.CreateTableAsync(new CreateTableRequest
{
    Name = "orders",
    Columns =
    [
        new() { Name = "order_id", Type = "Int64", PrimaryKeyOrder = 1, IsAutoIncrement = true },
        new() { Name = "tenant_id", Type = "String", PartitionKeyOrder = 1 },
        new() { Name = "customer", Type = "String" },
        new() { Name = "amount", Type = "Decimal", Precision = 18, Scale = 2 },   // Decimal(18,2)
        new() { Name = "status", Type = "String" },
        new() { Name = "created_at", Type = "Timestamp" },
    ],
});
```

(**BL-035, 0.9.0**) A column can also hold a whole array per row — `Double[]`, `Float32[]`, `Int32[]`, `Int64[]`, `Byte[]` or
`String[]` — see [Array columns](../guides/array-columns.md). The embedded engine does not take them yet.

### Schema Operations via TypeScript Client

<!-- snippet: ddl file path=ts/schema.ts into=ts-client.ts run="AOUDA_DATABASE=ops npm run --prefix ts -s ex -- schema.ts" before='const schemaDefinition = { tables: { zones: { columns: { id: { type: "Int64", primaryKey: 1 } } } } }; const newSchema = { tables: { zones: { columns: { id: { type: "Int64", primaryKey: 1 }, name: { type: "String", nullable: true } } } } };' after='console.log(typeof schema, JSON.stringify(diff), JSON.stringify(history).length > 2);' expect="AddColumn" -->
```typescript
// Export schema as JSON
const schema = await client.schema.export();

// Apply schema changes
await client.schema.apply(schemaDefinition);

// View schema diff
const diff = await client.schema.diff(newSchema);

// View schema history
const history = await client.schema.history();
```

### Declarative Schema (`aouda.schema.json`)

Aouda supports a declarative schema file that serves as the source of truth. Define your schema in JSON, and Aouda will diff and apply changes. Save this as `aouda.schema.json`:

<!-- snippet: schema file path=aouda.schema.json -->
```json
{
  "tables": {
    "orders": {
      "partitionKey": [{ "column": "tenant_id" }],
      "columns": {
        "order_id": { "type": "Int64", "primaryKey": 1, "autoIncrement": true },
        "tenant_id": { "type": "String" },
        "amount": { "type": "Decimal", "precision": 18, "scale": 2 },
        "created_at": { "type": "Timestamp" }
      }
    }
  }
}
```

<!-- snippet: schema bash expect=Applied -->
```bash
aouda schema apply --file aouda.schema.json --database myapp
```

See [Schema management](../guides/schema-management.md).

### Adding Columns

Adding a column to an existing table does not backfill existing rows. Existing rows return the column's default value (null or type default) at query time. A table is `declarative` unless you say otherwise, whether a schema file or a call created it: only a schema file changes its columns, and `addColumn` is `409 SCHEMA_EVOLUTION_FORBIDDEN`. To change a table by calls, release it first ([Schema evolution](../guides/schema.md#schema-evolution)):

<!-- snippet: ddl file path=ts/add-column.ts into=ts-client.ts run="AOUDA_DATABASE=myapp npm run --prefix ts -s ex -- add-column.ts" after='console.log((await client.tables.get("orders")).columns.map((c) => c.name).join());' expect="created_at,shipped_at" -->
```typescript
await client.tables.updateTableOptions("orders", { schemaEvolution: "inferred" });

await client.tables.addColumn("orders", {
  database: "myapp",
  name: "shipped_at",
  type: "Timestamp",
});
```

---

## 7. Choosing Your Auth Configuration

An embedded database has no authentication. A server always has it: what you choose is who holds a credential (you, your services, your application's users). This section helps you choose.

### The Auth Decision Flowchart

```
Is the database embedded in your process?
  YES → No auth needed. Your code is the only accessor.

Is this for local development or prototyping?
  YES → Use `aouda start --port 5433 --dev-admin` (Development only)
        It prints a key. Create databases with it via API/CLI

Do end users of YOUR APPLICATION need accounts?
  (signup, signin, user profiles, per-user data isolation)
  YES → Enable Application Auth on the database
        See: Getting-Started-Auth.md

Do you need to control which SERVICES/DEVELOPERS access the server?
  (database-scoped permissions, CI/CD service accounts)
  YES → Give each one a principal and a key of its own
        See: Section 8 below

Is this an internal database that only operators and services use?
  YES → It needs no auth database: the server's principals govern it
        See: Section 9 below
```

### Deployment Scenarios at a Glance

| Scenario | Who holds a credential | App Auth | Setup |
|----------|-----------|:--------:|-------|
| **Embedded** (in-process, tests, tools) | Nobody: your process owns it | — | `AoudaEmbedded.OpenDatabaseAsync()` |
| **Prototyping on a server** | The development admin | — | `aouda start --port 5433 --dev-admin` |
| **Testing auth flows** | The development admin, and test users | Yes | The same, then create and link an auth database |
| **Production, internal services** | An operator, and a principal for each service | — | Declare or create the operator, then the services' keys |
| **Production, user-facing app** | An operator, and the app's users | Yes | Declare or create the operator, then a database with `auth.enabled` |
| **AI agent** | The development admin's key | Optional | `aouda start --dev-admin`, then the CLI or the API |

### Aouda's Two Auth Systems

Aouda keeps two kinds of principal apart: the server's own, and your application's:

| | Server Authentication | Application Auth Service |
|---|---|---|
| **Purpose** | Control who accesses the Aouda server | Provide signup/signin for your app's end users |
| **Analogy** | PostgreSQL roles, SQL Server logins | Supabase Auth, Firebase Auth, Auth0 |
| **Users** | DBAs, developers, CI/CD, backend services | Your app's customers and employees |
| **Routes** | `/api/auth/...` | `/api/databases/{db}/auth/...` |
| **Database** | `_serverauth` | `_auth` (or custom) |
| **When** | Always | When your app has users |

A database linked to an auth database is governed by that one; every other database is governed by `_serverauth`.

For complete Application Auth documentation, see [Getting-Started-Auth.md](auth.md).

---

## 8. Server Authentication — Securing Database Access

> **This section is about controlling who can connect to the Aouda server and access databases.** This is the equivalent of SQL Server authentication, PostgreSQL roles, or MongoDB SCRAM. It has nothing to do with authenticating your application's end users — that is a separate feature called the [Application Auth Service](auth.md).

### The Server Auth Hierarchy

Server authentication follows the same pattern as traditional databases: a server-level identity layer where credentials are scoped to specific databases.

```
Aouda Server Instance
├── _serverauth: the server's own principals
│   ├─ An operator (role admin: manage on server)
│   │   └─ Analogy: PostgreSQL's `postgres`, SQL Server's `sa`
│   └─ A service: statements that name the databases and tables it may use
│       └─ Analogy: PostgreSQL roles with per-database GRANT, connection strings
│
├── Database: "myapp"      ← a statement's resource names it: myapp/table/*
├── Database: "analytics"  ← another statement
└── Database: "scratch"    ← governed by _serverauth too (linked to no auth database)
```

A principal whose statements name "myapp" **cannot** access "analytics" unless a statement names that too. Its credential is an `aouda_` key or a session, and never widens what the statements say.

### When Do You Need It?

An embedded database has none: your process owns it. A server always has it, and it cannot be turned off. For local development, `--dev-admin` prints a key so that there is nothing to set up.

### How Server Authentication Works

Like MS SQL Server or PostgreSQL, Aouda has a **server-level identity layer** where credentials are scoped to specific databases.

1. An **operator** is created during initial setup, or declared: a `_serverauth` principal with the role `admin`. This is the superuser — equivalent to PostgreSQL's `postgres` role or SQL Server's `sa`.
2. The operator declares or creates further **principals** of `_serverauth`, each with roles or statements that say which databases they can access and what they can do.
3. A client sends one credential: a key, or the session a sign-in returned. The session token carries who (the principal's id), not what: no role list and no permission list.
4. The server resolves the credential to its principal, and reads the principal's statements on each request.
5. The request is allowed when a statement covers its action and resource; otherwise it is `403 AUTH_POLICY_DENIED` with the statement to grant as its `remedy`.

**A statement's resource is the scope.** A service whose statements name `myapp/table/*` CANNOT access "analytics". This is the same model as PostgreSQL's `GRANT` or SQL Server's database-level users. The server's principals are one auth database's; an application's users and services are in an auth database of their own ([Principals](../auth/principals.md)).

The built-in roles:

| Role | Permissions |
|------|------------|
| `admin` | Every action on everything the auth database governs; in `_serverauth` that includes `manage` on `server` |
| `writer` | Read, write, and delete data in every table; runs every named query and mutation |
| `reader` | Reads every table; runs every named query, no mutation |

In `_serverauth` a built-in role covers **every** database (`*`). For one database, write statements, or a role of your own, that name it. The resources and actions are in [Policy](../auth/authorization.md).

Auth state is stored in an internal database called `_serverauth`. This database is managed by Aouda and is not directly accessible as a user database.

### Step 1: Bootstrap the First Admin

When the server starts with no admin accounts **and nothing declared**, it enters **setup mode**. In setup mode, only the bootstrap endpoint is available, and only from localhost.

(**BL-1462, 0.14.0**) Setup mode exists only for a data directory that has **never been set up** (no server auth database)
and nothing is declared. Once set up, a server never re-enters it: an operator it already has (an admin, or a principal holding
`admin` with an active key) operates it, and with nobody who can manage the server and nothing declared the start is refused
(`SERVER_HAS_NO_OPERATOR`, naming the ways out). (**BL-1464, 0.16.0**) An operator declared in the declaration file's
`server.principals` means no setup mode: a key-only operator (the role `admin` and a `derivedKey` or stored key) operates the
server from the first start, with no human admin, and a first admin named by an email with a password seed is created at start
(Option B below). Setup mode is the interactive first run for a server that declares neither. The old `Aouda:Auth:Bootstrap:*`,
first-admin and keys-file settings, and the systemd credentials `aouda-server-key` and
`aouda-admin-password`, are refused at start (`SETTING_REMOVED`, exit status `78`).

Every other request gets `503 SETUP_REQUIRED` with **no `Retry-After`**: setup mode ends when you create the first admin, not after a wait. While the server is still starting (before setup mode or normal service), requests get `503 SERVER_STARTING`, which (**BL-944, 0.4.0**) carries `Retry-After: 5`. The health probes answer in setup mode too: `/health` and `/startup` are `200`, `/ready` is `503` with `setup_required` (**BL-1462, 0.14.0**; see [the probes](../reference/http-api/health-and-metrics.md#the-probes-one-meaning-each)).

You can inspect first-run state in a machine-readable way:

<!-- snippet: setup bash expect=setupMode -->
```bash
curl http://localhost:5433/api/auth/setup/status
```

Response while setup is required:

<!-- snippet: skip skip reason="the answer to the request above, shown not run" -->
```json
{
  "setupMode": true,
  "serverAuthConfigured": false,
  "adminBootstrapRequired": true,
  "allowedActions": ["postSetup"],
  "nextStep": "POST /api/auth/setup"
}
```

The three flags follow setup mode alone (**BL-1462, 0.14.0**): a server with a declared key-only operator and no user answers
`"setupMode": false`, `"serverAuthConfigured": true`, `"adminBootstrapRequired": false`. Before, "no user" alone made it answer
`setupMode: true` and point at `POST /api/auth/setup`, which that server refuses with `403 ALREADY_CONFIGURED`.

For server setup, prefer the retryable initializer:

<!-- snippet: setup bash expect=accessToken -->
```bash
printf '%s' "ChangeMeNow!" | aouda init \
  --admin-email admin@example.com \
  --admin-password-stdin \
  --server http://localhost:5433 \
  --json
```

This assumes the server is already running. `aouda init` creates the first server admin if needed, or reports that the server is already initialized. It does not create auth or data databases.

After server init, create databases explicitly:

<!-- snippet: setup harness run="export AOUDA_ADMIN_TOKEN=$(curl -fsS -X POST http://localhost:5433/api/auth/signin -H 'Content-Type: application/json' -d '{\"email\":\"admin@example.com\",\"password\":\"ChangeMeNow!\"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)[\"accessToken\"])')" -->
<!-- snippet: setup bash -->
```bash
aouda databases create --name auth --kind auth --server http://localhost:5433 --token <admin-token>
aouda databases create --name user --auth-enabled --auth-database auth --server http://localhost:5433 --token <admin-token>
```

`--server` defaults to the locally started server or `http://localhost:5000`; pass it when using a different port or a service-managed server.

#### Option A: Setup Endpoint

<!-- snippet: skip skip reason="an alternative to the initializer above: a server has one first admin" -->
```bash
curl -X POST http://localhost:5433/api/auth/setup \
  -H "Content-Type: application/json" \
  -d '{
    "email": "admin@example.com",
    "password": "ChangeMeNow!"
  }'
```

Response:

<!-- snippet: skip skip reason="the answer to the request above, shown not run" -->
```json
{
  "accessToken": "eyJhbG...",
  "refreshToken": "...",
  "expiresInSeconds": 900,
  "expiresAt": "2026-01-01T00:00:00Z"
}
```

Setup mode automatically disables after the first admin is created.

#### Option B: Declare the first admin (**BL-1464, 0.16.0**)

Declare the admin in the declaration file, `aouda.json`: a `server.principals` entry named by the email, holding the role `admin`,
with a password seed read from a file or an environment variable (or `{ "hash": ... }`), never written into the file:

<!-- snippet: skip skip reason="a declaration file for a server that is started with it" -->
```json
{ "version": 1, "server": { "principals": { "admin@example.com": { "roles": ["admin"],
    "credentials": { "password": { "env": "AOUDA_ADMIN_PASSWORD" } } } } } }
```

and name the file at start: `aouda start --declaration ./aouda.json` (or `Aouda__Declaration`; there is no default path). The server
creates the admin when the principal is created, with a forced password change at the first sign-in; the seed is never applied
again, so a later change of the variable changes nothing. See [Declared access](../guides/declared-access.md).

The old first-admin setting (an email and a password in `appsettings.json` or the environment) is **refused** at start
(`SETTING_REMOVED`, exit status `78`), naming this declaration as its replacement; an empty value counts as not set.

#### Option C: `aouda init`

<!-- snippet: skip skip reason="the same command as the initializer above, with a password variable" -->
```bash
printf '%s' "$PASSWORD" | aouda init \
  --admin-email admin@example.com \
  --admin-password-stdin \
  --server http://localhost:5433
```

This calls the setup endpoint of a **running** server that is in setup mode, from its own host. The command that wrote the admin into the data
directory of a stopped server is removed (**BL-1464, 0.16.0**): for an install with no interactive first run, declare the
operator (Option B).

### Step 2: Sign In

After bootstrap, clients sign in to get a JWT:

<!-- snippet: setup bash expect=accessToken -->
```bash
curl -X POST http://localhost:5433/api/auth/signin \
  -H "Content-Type: application/json" \
  -d '{
    "email": "admin@example.com",
    "password": "ChangeMeNow!"
  }'
```

Response:

<!-- snippet: skip skip reason="the answer to the request above, shown not run" -->
```json
{
  "user": { "id": "...", "email": "admin@example.com" },
  "accessToken": "eyJhbG...",
  "refreshToken": "dGhpcyBp...",
  "expiresIn": 900
}
```

The `accessToken` is a JWT valid for 15 minutes. The `refreshToken` is valid for 30 days and can be exchanged for a new access token.

### Step 3: Use the Token

Include the access token in the `Authorization` header on database requests:

<!-- snippet: skip skip reason="a query with a placeholder token, eyJhbG" -->
```bash
# Query a protected database
curl http://localhost:5433/api/databases/myapp/query \
  -H "Authorization: Bearer eyJhbG..." \
  -H "Content-Type: application/json" \
  -d '{ "database": "myapp", "from": { "table": "orders" }, "limit": 10 }'
```

### Step 4: Token Refresh

When the access token expires, use the refresh token to get a new one:

<!-- snippet: skip skip reason="a refresh with a placeholder token" -->
```bash
curl -X POST http://localhost:5433/api/auth/refresh \
  -H "Content-Type: application/json" \
  -d '{ "refreshToken": "dGhpcyBp..." }'
```

### Step 5: Sign Out

Revoke the session and invalidate the refresh token:

<!-- snippet: skip skip reason="a sign-out with a placeholder token" -->
```bash
curl -X POST http://localhost:5433/api/auth/signout \
  -H "Authorization: Bearer eyJhbG..."
```

### Server Auth Endpoints Reference

All server auth endpoints are under `/api/auth/...` and resolve to the internal `_serverauth` database:

| Endpoint | Method | Auth Required | Description |
|----------|--------|---------------|-------------|
| `/api/auth/setup` | POST | No (setup mode only) | Bootstrap first admin |
| `/api/auth/signin` | POST | No | Sign in, get JWT |
| `/api/auth/refresh` | POST | No | Refresh access token |
| `/api/auth/reset-password` | POST | No | Redeem an invite's code: `{ email, otp, newPassword }` → `204`, then sign in ([Redeem an invite](../reference/http-api/access.md#redeem-an-invite)) |
| `/api/auth/signout` | POST | Yes | End this session (`scope`: `others`, `global` for more) |
| `/api/auth/whoami` | GET | A credential, or `anonymous` on the data plane | Who this credential is and what it may do |
| `/api/databases/{db}/auth/me` | PATCH | Yes | Update the signed-in profile. `GET …/auth/me` is not a route |
| `/api/auth/password` | PUT | Yes | Change password |
| `/api/auth/_serverauth/principals/{name}/sessions` | GET/DELETE | `manage` on the principal (to end: and coverage of all it holds) | List a page of its sessions / end every one ([Sessions of a principal](../reference/http-api/access.md#principal-sessions)) |
| `/api/auth/_serverauth/principals/{name}/sessions/{id}` | DELETE | `manage` on the principal, and coverage of all it holds | End one session |
| `/api/auth/_serverauth/principals/{name}/password` | PUT | `manage` on the principal, and coverage of all it holds | Set an operator's password; its sessions end ([Administering a principal's account](../reference/http-api/access.md#principal-account)) |
| `/api/auth/_serverauth/principals/{name}/invite` | POST | `manage` on the principal, and coverage of all it holds | Email an operator a code to set its password |
| `/api/auth/_serverauth/audit-log` | GET | `manage` on `_serverauth/principal/*` (with `principal=`: on that principal) | Read a page of the server auth database's audit rows ([Audit log](../reference/http-api/access.md#audit-log)) |
| `/api/auth/_serverauth/principals` | GET/POST | `manage` on `_serverauth/principal/*` | List a page of principals ([filters and cursor](../reference/http-api/access.md#principal-list)) / create one |
| `/api/auth/_serverauth/principals/{name}` | GET/PATCH/DELETE | `manage` on the principal | Get, update (roles, statements, `disabled`) or delete one |
| `/api/auth/_serverauth/principals/{name}/keys` | POST | `manage` on the principal | Mint a key |
| `/api/auth/_serverauth/credentials/{id}` | DELETE | `manage` on its owner | Delete a credential |
| `/api/auth/_serverauth/roles` | GET/POST | `manage` on `_serverauth/role/*` | List/create roles |
| `/api/auth/_serverauth/roles/{name}` | GET/PATCH/DELETE | `manage` on the role | Get, update or delete one |

### SDK usage

One credential: a key or a session. [Client integration](../auth/client-integration.md). For an operator who signs in with a password, .NET has `AoudaCredential.SignIn(email, password, AuthScope.Server)`; in TypeScript, `session: { scope: "server" }` and `client.auth.signIn(email, password)`.

#### .NET Client

<!-- snippet: skip skip reason="a server on port 5000 and a key variable the page does not define" -->
```csharp
using Aouda.Client;
using Aouda.Client.Auth;

var client = new AoudaClient(new AoudaClientOptions
{
    ServerUrl = "http://localhost:5000",
    DatabaseName = "myapp",
    Credential = AoudaCredential.Key(key),
});

var who = await client.WhoAmIAsync();
var rows = await client.GetTable("orders").Limit(10).ToListAsync();
```

#### TypeScript Client

<!-- snippet: skip skip reason="a server on port 5000 and a key variable the page does not define" -->
```typescript
import { createAoudaClient } from "@aouda/client";

const client = createAoudaClient({
  serverUrl: "http://localhost:5000",
  database: "myapp",
  apiKey: key,
});

const who = await client.whoami();
const rows = await client.query("orders").limit(10).execute();
```

`apiKey` or `session`, never both.

### A key for a service

A service is a principal with a key (`aouda_<id>_<secret>`). Mint a stored key on that principal. The body is `{ "name"?, "expiresAt"? }`. The answer shows the key once. A declared principal uses `aouda keys derive` instead, and the key is the same after a wipe. What the key may do is the principal's statements. `GET /api/auth/whoami` says which principal the caller is.

<!-- snippet: skip skip reason="a principal, ops, and a server on port 5000 that the page does not set up" -->
```bash
curl -s -X POST http://localhost:5000/api/auth/_serverauth/principals/ops/keys \
  -H "Authorization: Bearer $AOUDA_KEY" \
  -H "Content-Type: application/json" \
  -d '{ "name": "orders-api" }'
```

<!-- snippet: skip skip reason="the answer to the request above, shown not run" -->
```json
{ "key": "aouda_<id>_<secret>", "id": "aouda_<id>", "principal": "ops", "name": "orders-api" }
```
A service of one application is a principal of that application's auth database, with the statements it needs. For example a key that may read and write every table of `myapp` and read `analytics`, and nothing else:

<!-- snippet: skip skip reason="a server on port 5000 and an auth database the page does not set up" -->
```bash
curl -s -X POST http://localhost:5000/api/auth/auth/principals \
  -H "Authorization: Bearer $AOUDA_KEY" \
  -H "Content-Type: application/json" \
  -d '{ "name": "myapp-backend", "statements": [
        { "actions": ["read", "write", "delete"], "resources": ["myapp/table/*"] },
        { "actions": ["read"], "resources": ["analytics/table/*"] } ] }'
curl -s -X POST http://localhost:5000/api/auth/auth/principals/myapp-backend/keys \
  -H "Authorization: Bearer $AOUDA_KEY" -H "Content-Type: application/json" -d '{}'
```

<!-- snippet: skip skip reason="keys of the principals of the block above" -->
```bash
# myapp — allowed
curl http://localhost:5000/api/databases/myapp/query -H "Authorization: Bearer $MYAPP_KEY" \
  -H "Content-Type: application/json" -d '{ "database": "myapp", "from": { "table": "orders" }, "limit": 10 }'
# another database — 403 AUTH_POLICY_DENIED
curl http://localhost:5000/api/databases/reports/query -H "Authorization: Bearer $MYAPP_KEY" \
  -H "Content-Type: application/json" -d '{ "database": "reports", "from": { "table": "data" }, "limit": 10 }'
```

The three databases are linked to the auth database `auth`; a key of `auth` sent to a database another auth database governs is
`403 AUTH_WRONG_AUTH_DATABASE`. A row condition (`where`) narrows any of these statements to some rows ([Row conditions](../auth/authorization.md#row-conditions)).


### Common Auth Error Codes

| Code | HTTP | Meaning |
|---|---|---|
| `AUTH_CREDENTIAL_MISSING` | 401 | No credential on the admin listener. Remedy `sign-in` |
| `AUTH_KEY_MALFORMED` | 401 | Bad shape or checksum, or a key of a retired format. Remedy `fix-key` |
| `AUTH_CREDENTIAL_INVALID` | 401 | Unknown id, wrong secret, or a bad session. Remedy `fix-key` |
| `AUTH_CREDENTIAL_EXPIRED` | 401 | The key or session has expired. Remedy `renew` |
| `AUTH_CREDENTIAL_REVOKED` | 401 | Revoked, or the principal is disabled. Remedy `none` |
| `AUTH_POLICY_DENIED` | 403 | The statements do not allow it. Remedy `grant` |
| `AUTH_ACCOUNT_DISABLED` | 423 | A refresh, with the newest unexpired token of its family, of a disabled principal (a rotated or expired token is `401 AUTH_REFRESH_TOKEN_INVALID`) |

The list, including `remedy`, is [whoami and remedy](../auth/whoami.md). `AUTH_TOKEN_MISSING`, `AUTH_TOKEN_INVALID`, `AUTH_TOKEN_EXPIRED`, `AUTH_TOKEN_REVOKED`, `AUTHORIZATION_DENIED` and `INSUFFICIENT_PERMISSIONS` are not produced.

### Security Best Practices

- **Remove plaintext passwords** from configuration files after initial bootstrap.
- **Use TLS** (HTTPS) for all non-local connections.
- **Prefer keys** for machine-to-machine access — they need no refresh, and a declared derived key survives a wipe.
- **Use short-lived JWTs** (15 minutes default) and rely on the refresh flow.
- **Rotate keys** periodically (mint a new one, then delete the old) and revoke unused keys.

---

## 9. Databases Without an Auth Database

A database may be linked to no auth database: market data, a scratch database, data only your services read. It is not an open database. **`_serverauth`
governs it** (**BL-1464, 0.16.0**):

<!-- snippet: ddl bash expect=scratch -->
```bash
curl -X POST http://localhost:5433/api/databases \
  -H "Authorization: Bearer $AOUDA_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{ "name": "scratch" }'
```

<!-- snippet: ddl harness run="curl -sS -X POST $AOUDA_SERVER/api/databases/scratch/tables -H \"Authorization: Bearer $AOUDA_TOKEN\" -H \"Content-Type: application/json\" -d '{\"database\":\"scratch\",\"name\":\"fx_quotes\",\"columns\":[{\"name\":\"key\",\"type\":\"String\",\"primaryKeyOrder\":1},{\"name\":\"value\",\"type\":\"Double\"},{\"name\":\"timestamp\",\"type\":\"Timestamp\"}]}'" expect=fx_quotes -->
<!-- snippet: ddl file path=cs/Program.cs run="dotnet run --project cs" before='string key = Environment.GetEnvironmentVariable("AOUDA_TOKEN")!;' after='Console.WriteLine("quotes " + (await client.GetTable("fx_quotes").ToListAsync()).Count);' expect="quotes 1" -->
```csharp
using Aouda.Client;
using Aouda.Client.Auth;

var client = new AoudaClient(new AoudaClientOptions
{
    ServerUrl = "http://localhost:5433",
    DatabaseName = "scratch",
    Credential = AoudaCredential.Key(key), // a _serverauth principal with statements on scratch
});

// The table exists: an insert of a dictionary does not create one
await client.GetTable("fx_quotes").InsertAsync(new Dictionary<string, object?>
{
    ["key"] = "EURUSD.BID",
    ["value"] = 1.10234,
    ["timestamp"] = DateTime.UtcNow
});
```

<!-- snippet: ddl file path=ts/scratch.ts run="npm run --prefix ts -s ex -- scratch.ts" before='import { createAoudaClient } from "@aouda/client"; const key = process.env.AOUDA_TOKEN!;' after='console.log((await client.query("fx_quotes").execute()).rows.length, "quote");' expect="1 quote" -->
```typescript
const client = createAoudaClient({
  serverUrl: "http://localhost:5433",
  database: "scratch",
  apiKey: key, // a _serverauth principal with statements on scratch
});
```

**Who may reach it.** A `_serverauth` principal whose statements name it, on the admin listener: reads and writes by `read` / `write` / `delete`
on `scratch/table/<table>`, DDL and quarantine by `manage`. No credential is `401 AUTH_CREDENTIAL_MISSING` there. On the **data-plane** listener a
request with no credential is `_serverauth/anonymous`, which holds nothing until a statement is given to it. A principal of an application's
auth database gets `403 AUTH_WRONG_AUTH_DATABASE`. In 0.15 and earlier such a database was open before setup, and stayed open on the
data-plane listener.

**When it fits:**
- Local development and prototyping (`aouda start --dev-admin` prints a key that reaches every database)
- Internal data used by a few services
- Data only operators and their jobs read

**When to link an auth database:**
- Anything your application's users sign in to
- Data with privacy requirements (PII, financial, health)
- Multi-tenant applications
- Any production deployment with untrusted clients

---

## 10. Managing Multiple Databases

A single Aouda server can host many databases. Each database is independent — separate storage, separate schema, separate auth configuration.

<!-- snippet: cli bash expect=app_scratch -->
```bash
# Create databases for different purposes
curl -X POST http://localhost:5433/api/databases \
  -H "Authorization: Bearer $AOUDA_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{ "name": "app_production", "durability": "strict" }'

curl -X POST http://localhost:5433/api/databases \
  -H "Authorization: Bearer $AOUDA_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{ "name": "app_staging", "durability": "strict" }'

curl -X POST http://localhost:5433/api/databases \
  -H "Authorization: Bearer $AOUDA_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{ "name": "app_scratch", "durability": "unlogged" }'

# List all databases
curl -H "Authorization: Bearer $AOUDA_TOKEN" http://localhost:5433/api/databases
```

Or declare them, so that a start creates them. Save this as `aouda.json`:

<!-- snippet: declared harness run="dotnet tool install -g Aouda.Cli" -->
<!-- snippet: declared file path=aouda.json -->
<!-- declaration-example -->
```json
{
  "version": 1,
  "databases": {
    "production": { "kind": "data", "durability": "strict" },
    "staging": { "kind": "data", "durability": "strict" },
    "scratch": { "kind": "data", "durability": "unlogged" }
  }
}
```

and name the file at start:

<!-- snippet: declared server ready=http://localhost:5433/startup setup=yes -->
```bash
aouda start --port 5433 --data-path ./data --declaration ./aouda.json
```
<!-- snippet: declared harness run="TOKEN=$(printf '%s' ChangeMeNow! | aouda init --admin-email admin@example.com --admin-password-stdin --server http://localhost:5433 --json | python3 -c 'import sys,json;print(json.load(sys.stdin)[\"accessToken\"])'); curl -s -H \"Authorization: Bearer $TOKEN\" http://localhost:5433/api/databases" expect='"name":"production"' expect='"name":"staging"' expect='"durability":"unlogged"' -->

The section `Aouda:Databases` of `appsettings.json`, which older versions read, is refused: a server that finds it does not start
([Declare a server in one file](../guides/declaration.md#from-aoudadatabases)).

Databases are stored in separate directories under the data path:

```
./data/
├── databases/
│   ├── production/
│   │   ├── catalog/
│   │   ├── tables/
│   │   └── wal/
│   ├── staging/
│   │   └── ...
│   └── scratch/
│       └── ...
├── _serverauth/
│   └── ...
└── _auth/
    └── ...
```

---

## 11. Hot/Cold Storage and Memory Control

### Temperature Policies

Each table can have a different storage temperature policy. It is part of the table's `policy` in `aouda.schema.json`:

<!-- snippet: schema file path=policy.schema.json run="aouda databases create --name hotcold && aouda schema apply --file policy.schema.json --database hotcold" expect=Applied -->
```json
{
  "tables": {
    "orders": {
      "columns": { "id": { "type": "Int64", "primaryKey": 1 } },
      "policy": { "storageTemperature": "Auto" }
    }
  }
}
```

| `storageTemperature` | What it asks for |
|---|---|
| `Auto` (the default) | New data starts hot; maintenance promotes and demotes it |
| `HotOnly` | Every flushed segment stays in memory |
| `ColdPreferred` | Sealed segments are compressed eagerly |

There is no time-based setting here: to keep only recent rows, declare [retention](../guides/retention.md), which deletes the others.

### Memory Budget

Control the total memory Aouda uses:

<!-- snippet: skip skip reason="server settings that take effect at the next start" -->
```json
{
  "Aouda": {
    "Memory": {
      "MaxTotalRamBytes": 4294967296,
      "MaxHotBytes": 0,
      "MaxPageCacheBytes": 0
    }
  }
}
```

When `MaxHotBytes` and `MaxPageCacheBytes` are 0, the engine derives them from the governed budget: 45% for the hot tier (floor 32 MB) and 10% for the page cache (floor 8 MB). The page cache is on (**ColumnarRead, 0.3.0**; it was off in `Constrained`, the resource mode a database started in — the modes are deleted, **WorkloadCore S17, 0.3.0**); `Aouda:Memory:PageCacheEnabled = false` turns it off. See [Defaults reference](../guides/defaults-reference.md).

### Per-Table Memory

A limit on the memory a table's hot data may take, 1 GiB here. The body of `PUT /api/databases/myapp/tables/orders/policy`:

<!-- snippet: schema file path=policy-body.json run="curl -fsS -X PUT http://localhost:5433/api/databases/myapp/tables/orders/policy -H \"Authorization: Bearer $AOUDA_TOKEN\" -H \"Content-Type: application/json\" -d @policy-body.json" expect='"ceiling":1073741824' -->
```json
{
  "database": "myapp",
  "storageTemperature": "Auto",
  "residency": { "hot": { "ceiling": 1073741824 } }
}
```

See [Hot and cold](../guides/hot-cold.md) and [Residency per tier](../reference/http-api/tables.md#residency-per-tier).

---

## 12. Branches

Create lightweight branches for testing or migrations. A new branch holds every row the database had acknowledged when it was
created, rows still in the write buffer included — an edge table's buffered edges and buffered vectors too — except a `memory` table's (empty in a branch):

<!-- snippet: cli harness run="cd ../ts" -->
<!-- snippet: cli file path=branches.ts into=ts-client.ts run="npm run -s ex -- branches.ts" after='console.log(branch.name, JSON.stringify(branches).includes("feature-x"), JSON.stringify(await client.branches.list()).includes("feature-x"));' expect="feature-x true false" -->
```typescript
// Create a branch (`from` is its parent; `main` when left out)
await client.branches.create({ name: "feature-x", from: "main" });

// List branches
const branches = await client.branches.list();

// Get branch info
const branch = await client.branches.get("feature-x");

// View diff between branch and parent
const diff = await client.branches.diff("feature-x");

// Merge branch (execute: true applies changes; omit or dryRun: true to preview only)
await client.branches.merge("feature-x", { execute: true });

// Delete branch
await client.branches.delete("feature-x");
```

---

## 14. What's Next

### Backup and Restore

- **[Backup and Restore](backup.md)** — Incremental backups to local filesystem or S3 (including S3-compatible services such as MinIO and LocalStack). One set per backup (every database, no quiesce), exact and point-in-time restore, a retention policy and prune (none by default), the `aouda backup` CLI, and both SDKs. A backup is needed beside [replication](../guides/replication.md) too: a replica copies a mistaken delete as faithfully as any other write ([Restore to a new host](../guides/restore-to-a-new-host.md)).

### Authentication & Authorization

- **[Application Auth Service](auth.md)** — Use Aouda as an authentication provider for your app's end users (signup, signin, JWTs, Partition-Level Security, multi-tenancy). Covers the two-layer auth model, architecture patterns A-D, API keys, and AI agent workflows.
- **[Policy](../auth/authorization.md)** — Statements, row conditions, and what a refusal tells you.

### General

- **[.NET Client](../clients/dotnet.md)** — `Aouda.Client`: connecting, queries, inserts, column batches, bulk load, retries and errors.
- **[Testing with Aouda.Testing](testing.md)** — In-process integration tests, including Application Auth, xUnit/NUnit/MSTest fixtures, and CI-friendly `dotnet test` workflows.
- **[HTTP API](../reference/http-api.md)** — Wire contract, including authentication headers and error codes.
- **[Aouda Studio](../guides/studio.md)** — Web management console.

---


## 16. Native Production Hosting (Windows + Linux)

Aouda runs from **one binary**. `aouda` and `Aouda.Server` are two names for the same executable —
there is no separate CLI to install, and no second thing to keep in step. What changes between
deployments is only which supervisor owns the process.

> **Deploying, rather than learning?** The per-platform guides carry the whole procedure, and they
> are the pages kept current:
>
> - [Linux (systemd)](../deployment/linux.md)
> - [Windows Service](../deployment/windows.md)
> - [Docker](../deployment/docker.md)
> - [Kubernetes and Helm](../deployment/kubernetes.md)
>
> This section covers what those pages have in common: the artefact, the prerequisite, and the auth
> bootstrap.

### 16.1 The three ways to run it

| Mode | Command | Best for |
|---|---|---|
| **Development** | `aouda start --data-path ./data --port 5433` | Demos, quick testing, local AI-agent workflows |
| **Production service** | `aouda service install`, then systemd (**supported**) or the Windows SCM (**not supported for production**) owns it | VMs, bare metal, on-premise |
| **Container** | `docker run … ghcr.io/aoudadb/aouda-server` | Containerised environments, Kubernetes |

The engine and the auth model are identical in all three. What changes is who keeps the process
alive.

⚠️ **`start` is explicit.** `aouda --port 5433` is an error, not a shortcut — a CLI that binds a port
and creates a `./data` directory when you fumble a flag is a bad CLI. This matters most in a service
registration, where a missing subcommand installs cleanly and then fails to start.

### 16.2 The artefact, and the one prerequisite

⚠️ **Aouda ships framework-dependent.** The binaries do not bundle a .NET runtime, so **the .NET 10
ASP.NET Core runtime must be installed on the target machine** before anything can start. There is
no self-contained artefact. (**BL-739, 0.2.0**: server 0.1.40 and earlier need the .NET 8 runtime instead.)

This is not a footnote. Without the runtime, the process fails in the .NET host loader — *before a
single line of Aouda code runs* — so there is no Aouda error message at all, and there cannot be.
The install scripts check for it first and print what to run; `aouda doctor` reports the runtime's
**version**, because by the time it can run, the runtime is present by definition.

<!-- snippet: skip skip reason="installs a service on a production host with sudo; not run on a CI machine" -->
```bash
sudo apt-get install -y aspnetcore-runtime-10.0          # Debian / Ubuntu
dotnet --list-runtimes | grep Microsoft.AspNetCore.App  # verify
```

**Platforms:** `linux-x64`, `linux-arm64`, `win-x64`, `win-arm64`.

⚠️ **The artefacts are private.** They are published to the private GitHub Releases of
`aoudadb/aouda`, and the container image to `ghcr.io/aoudadb/aouda-server`. There is no public
download, no `curl | sh`, and no anonymous `docker pull` — every one needs a token with access to
that organisation. See each platform page for the exact command.

### 16.3 Directory layout

Keep **data** outside the binary folder, so an upgrade that replaces binaries cannot touch it.

| | Windows | Linux |
|---|---|---|
| Binaries | `C:\Program Files\Aouda\` | `/opt/aouda/` |
| Data | `C:\ProgramData\Aouda\data\` | `/var/lib/aouda/` |
| Logs | console → the SCM | console → `journalctl` |
| Bootstrap | the service command line: `start --data-path … --port … --bind …` | the same, in systemd `ExecStart` |

⚠️ **`--data-path`, not `--contentRoot`.** `--contentRoot` is an ASP.NET Core switch that sets where
the host looks for content files; **it does not set Aouda's data directory**. A server started with
it stores its databases wherever the process happened to be launched from. If you have a service
registration carrying `--contentRoot`, that is what it is doing.

`aouda service install` writes the command line for you, which is the reliable way to get this
right. See [Server configuration](../guides/server-configuration.md) for full precedence.

### 16.4 Bootstrapping the first admin

⚠️ **Aouda does not accept a password on the command line.** On Linux a command line is
world-readable at `/proc/<pid>/cmdline` for the life of the process, and on every platform it is
kept by shell history, by process-launch audit rules, by CI logs and by an agent's transcript. None
of that can be un-leaked, which is why the option was removed rather than deprecated — a deprecation
warning is printed *after* the leak has already happened.

⚠️ The first operator is created through a **running** server in setup mode, or declared. The command that wrote to a stopped
server's data directory is removed (**BL-1464, 0.16.0**). A service that declares a
key-only operator in its declaration file needs no admin at all.

**Three supported paths.**

*A file, readable only by its owner:*

<!-- snippet: skip skip reason="installs a service on a production host with sudo; not run on a CI machine" -->
```bash
sudo install -m 600 /dev/null /etc/aouda/admin-password
sudo sh -c 'printf "%s" "$PASSWORD" > /etc/aouda/admin-password'

aouda init --admin-email admin@example.com \
  --admin-password-file /etc/aouda/admin-password --server http://localhost:5433
```

⚠️ A file readable beyond its owner is **refused** — on Linux/macOS, by mode (naming the mode it
found and the `chmod 600` to fix it); on Windows, by DACL (naming `icacls` if `Everyone`,
`Authenticated Users`, or `BUILTIN\Users` can read it, including by inheritance from the directory).

*Standard input, which touches no filesystem — the right answer in a pipeline or for an agent:*

<!-- snippet: skip skip reason="the same command as the initializer in section 8, with a password variable" -->
```bash
printf '%s' "$PASSWORD" | aouda init \
  --admin-email admin@example.com --admin-password-stdin --server http://localhost:5433
```

⚠️ `printf`, not `echo`: `echo` appends a newline. Aouda strips exactly one trailing newline and no
other whitespace, so both work — but a password that silently gains a character is a failure nobody
diagnoses from the symptom.

*A declared first admin, which is the right answer for a service — the server creates the first
admin itself on its first start* (**BL-1464, 0.16.0**). In the declaration file:

<!-- snippet: skip skip reason="a declaration file for a server that is started with it" -->
```json
{ "version": 1, "server": { "principals": { "admin@example.com": { "roles": ["admin"],
    "credentials": { "password": { "file": "/etc/aouda/admin-password" } } } } } }
```

and start the server with `--declaration <path>` (for the unit, `Environment=Aouda__Declaration=<path>`). The seed is applied only
when the principal is created, with a forced password change at the first sign-in, and never again. `aouda service install
--admin-password-credential` / `--admin-email` are removed (a usage error, exit `64`), and a unit that still loads the
`aouda-admin-password` credential refuses to start (`SETTING_REMOVED`): remove its `LoadCredential=` line. See
[Linux](../deployment/linux.md#the-first-admin).

*Or, first run only, over loopback:*

<!-- snippet: skip skip reason="an alternative to the initializer: a server has one first admin" -->
```bash
curl -X POST http://localhost:5433/api/auth/setup \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"email": "admin@example.com", "password": "REPLACE-ME"}
JSON
```

### 16.5 A key for an application

Mint a stored key on the operator's principal, or derive one (`aouda keys derive`) for a principal the declaration owns. The key is shown once.

<!-- snippet: skip skip reason="a server on port 5000 with a principal the page does not set up" -->
```bash
curl -s -X POST http://localhost:5000/api/auth/_serverauth/principals/ops/keys \
  -H "Authorization: Bearer $AOUDA_KEY" \
  -H "Content-Type: application/json" \
  -d '{ "name": "orders-api" }'
```

Store the returned key in a secret manager immediately. Do not keep it in source control or in a plaintext install script.

### 16.6 Installing the service

One command, on either platform:

<!-- snippet: skip skip reason="installs a service on a production host with sudo; not run on a CI machine" -->
```bash
sudo aouda service install                 # Linux: writes and starts a systemd unit
```

<!-- snippet: skip skip reason="Windows PowerShell, elevated: installs a service" -->
```powershell
aouda service install                      # Windows, elevated: registers with the SCM
```

It writes a unit (or a service registration) carrying the resource limits and hardening that a
production server needs, starts it, and prints what it did. `--dry-run` shows the exact output
without changing anything.

⚠️ **It is not a thin wrapper over a hand-written unit file.** The generated systemd unit sets
`Type=notify` so `systemctl start` waits for WAL recovery instead of returning while the node is
still replaying; `MemoryMax`, which decides whether Aouda sizes its budget from a real grant or a
guess; `LimitNOFILE`, because Aouda stores a file per column; and a hardening block.
[The Linux page](../deployment/linux.md#the-unit-file) shows the file and explains each line.

Day-to-day:

<!-- snippet: skip skip reason="a list of commands for an installed service" -->
```bash
aouda service status | start | stop | uninstall
aouda status        # running? ready? where? which version? what budget?
aouda doctor        # what is misconfigured on this machine
```

Both `status` and `doctor` take `--output json`, which every command accepts; commands with
structured output then print one JSON document. `status` finds an installed service from its
registration, so it needs no arguments for a default install. Exit codes are listed in
[Linux deployment](../deployment/linux.md#exit-codes) and are the same on every platform.

### 16.7 Scripted installs

The install scripts remain the entry point for CI/CD and scripted deployment, and they now do
exactly one thing the binary cannot: check for the .NET 10 runtime before running a binary that needs
it. Everything else they delegate.

<!-- snippet: skip skip reason="Windows PowerShell, elevated: installs a service" -->
```powershell
.\scripts\install-aouda.ps1 -ArtifactDir .\win-x64 --port 5433
```

<!-- snippet: skip skip reason="installs a service on a production host with sudo; not run on a CI machine" -->
```bash
sudo ./scripts/install-aouda.sh --artifact-dir ./linux-x64 --port 5433
```

Any option a script does not recognise is passed through to `aouda service install`.

⚠️ **They take no password and print no key.** Bootstrap auth separately, with one of §16.4's paths.

## Quick Reference: Embedded vs Server API

| Operation | Embedded (.NET) | Server (.NET Client) | Server (TypeScript) |
|-----------|----------------|---------------------|-------------------|
| Open/connect | `AoudaEmbedded.OpenDatabaseAsync()` | `new AoudaClient(url, db)` | `createAoudaClient({...})` |
| Get table | `db.GetTable("t")` | `client.GetTable("t")` | `client.table("t")` |
| Insert dict | `.InsertAsync(dict)` | `.InsertAsync(dict)` | `.insert({...})` |
| Insert typed | `.InsertAsync(obj)` | `.InsertAsync(obj)` | `.insert({...})` |
| Identity-insert | `.InsertAsync(..., identityInsert: true)` | `.InsertAsync(..., identityInsert: true)` | `.insert(row, { identityInsert: true })` |
| Bulk-load identity-insert | `BulkLoadOptions { IdentityInsert = true }` | same | `.bulkLoad(rows, { identityInsert: true })` |
| Query | `db.QueryAsync(Query.From(…).Where(…).Build())` | `client.QueryAsync(Query.From(…).Where(…).Build())` | `client.query(…).where(…).execute()` |
| List tables | `db.Schema.ListTablesAsync()` | `client.Schema.ListTablesAsync()` | `client.tables.list()` |
| Dispose | `await db.DisposeAsync()` | `await client.DisposeAsync()` | `await client.disconnect()` |
