---
title: "Home"
nav_order: 0
description: "Aouda — columnar database engine for .NET with TypeScript client SDK"
---

# Aouda Documentation

Aouda is a **columnar database engine** for .NET with a TypeScript client SDK. It runs embedded in your process (like SQLite) or as a standalone server (like PostgreSQL). You control what stays in memory — declare a per-table residency target in bytes, rows or a predicate, and the engine converges on it inside a hard process-wide ceiling it will not exceed. From fully in-memory sub-millisecond access to terabytes on disk with only active partitions loaded. And you can see what it did: reserved bytes by activity and by table, split by where they live.

---

## Install and run in 60 seconds

You need the .NET 10 SDK for the CLI and the C# client, and Node 22 or newer for the TypeScript client. The commands are bash; in PowerShell set a variable with `$env:NAME = "value"`.

**Option A — a server, the CLI, and a .NET or TypeScript client**

<!-- snippet: quickstart bash -->
```bash
dotnet tool install -g Aouda.Cli
```

The installer prints how to put `~/.dotnet/tools` on your `PATH` if it is not there. Start a server with a throwaway admin. `--dev-admin` is for development: it needs `ASPNETCORE_ENVIRONMENT=Development`, and the server refuses it in production.

<!-- snippet: quickstart server ready=http://localhost:5433/ready -->
```bash
ASPNETCORE_ENVIRONMENT=Development aouda start --port 5433 --data-dir ./data --dev-admin
```

It prints one line on standard output and keeps running:

```text
AOUDA-DEV-ADMIN email=admin@aouda.local password=… key=aouda_…
```

The `key=` value is the admin's key; it is new at every start. Without `--dev-admin` (and without an operator in a [declaration file](reference/declaration.md)) a new data directory waits in setup mode and answers `503 SETUP_REQUIRED`: see [Development admin](guides/development-admin.md) and [Authentication](getting-started/auth.md). In a second terminal, give the CLI the server and the key, create a database, and apply a table to it:

<!-- snippet: quickstart bash -->
```bash
export AOUDA_SERVER=http://localhost:5433
export AOUDA_TOKEN=<key>        # the key= value of the line above
aouda databases create --name myapp
```

<!-- snippet: quickstart file path=aouda.schema.json -->
```json
{
  "tables": {
    "events": {
      "columns": {
        "id":          { "type": "Int64", "primaryKey": 1 },
        "name":        { "type": "String" },
        "duration_ms": { "type": "Int64" }
      }
    }
  }
}
```

<!-- snippet: quickstart bash expect=Applied -->
```bash
aouda schema apply --file aouda.schema.json --database myapp
```

A table is declared first: with the default settings an insert into a table that does not exist is `404 TABLE_NOT_FOUND`. To let the first insert create the table instead, start the server with `AOUDA_SCHEMA_INFERENCE_MODE=Inferred` ([Schema evolution](guides/schema.md#schema-evolution)).

Now a .NET client. It reads the key from `AOUDA_TOKEN`:

<!-- snippet: quickstart bash -->
```bash
dotnet new console -o client
dotnet add client package Aouda.Client
```

<!-- snippet: quickstart file path=client/Program.cs -->
```csharp
using Aouda.Client;
using Aouda.Client.Auth;
using Aouda.Abstractions.Query;
using static Aouda.Abstractions.Query.Ex;

using var client = new AoudaClient(new AoudaClientOptions
{
    ServerUrl = "http://localhost:5433",
    DatabaseName = "myapp",
    Credential = AoudaCredential.Key(Environment.GetEnvironmentVariable("AOUDA_TOKEN")!),
});

await client.GetTable("events").InsertAsync(new Dictionary<string, object?>
{
    ["id"] = 1, ["name"] = "page_view", ["duration_ms"] = 123
});

var rows = (await client.QueryAsync(Query.From("events")
    .Where(Gte(Col("duration_ms"), Literal(100)))
    .Build())).ToRows();
Console.WriteLine(rows[0]["name"]);   // page_view
```

<!-- snippet: quickstart bash expect=page_view -->
```bash
dotnet run --project client
```

**Option B — embedded (.NET only, no server)**

The database runs in your process. Describe a row as a type, and the first insert creates the table from it (an insert of a dictionary does not: it needs the table to exist):

<!-- snippet: embedded bash -->
```bash
dotnet new console -o embedded
dotnet add embedded package Aouda.Embedded
```

<!-- snippet: embedded file path=embedded/Program.cs -->
```csharp
using Aouda.Abstractions;
using Aouda.Abstractions.Query;
using Aouda.Embedded;
using static Aouda.Abstractions.Query.Ex;

await using IAoudaDatabase db = await AoudaEmbedded.OpenDatabaseAsync();

await db.GetTable<PageEvent>().InsertAsync(new PageEvent(1, "page_view", 123));

List<PageEvent> slow = await db.GetTable<PageEvent>()
    .Where(Gte(Col("DurationMs"), Literal(100)))
    .ToListAsync();
Console.WriteLine(slow[0].Name);   // page_view; the database is removed when it is disposed

public sealed record PageEvent(long Id, string Name, long DurationMs);
```

<!-- snippet: embedded bash expect=page_view -->
```bash
dotnet run --project embedded
```

**Option C — the TypeScript client**

With the server and the database of option A running, in the terminal where `AOUDA_TOKEN` is set. It is an ES module, so top-level `await` works:

<!-- snippet: quickstart bash -->
```bash
mkdir ts-client
cd ts-client
npm init -y
npm pkg set type=module
npm install @aouda/client tsx
```

<!-- snippet: quickstart file path=client.ts -->
```typescript
import { createAoudaClient, fx } from "@aouda/client";

const client = createAoudaClient({
  serverUrl: "http://localhost:5433",
  database: "myapp",
  apiKey: process.env.AOUDA_TOKEN,
});
await client.connect();

await client.table("events").insert({ id: 2, name: "click", duration_ms: 250 });

const results = await client.query("events")
  .where(fx.gte(fx.col("duration_ms"), fx.lit(200)))
  .execute();
console.log(results.rows[0].name); // "click"
```

<!-- snippet: quickstart bash expect=click -->
```bash
npx tsx client.ts
```

In all three, a read is one **query spec**: `from`, `where`, `select`, `orderBy`, and for joins and aggregates `joins` and `group`. The builders (`Query.From(…)` in C#, `client.query(…)` in TypeScript) write it, and [Getting Started](getting-started/index.md#query-with-predicates) shows the JSON.

**Option D — Docker (server + Studio):**

```bash
docker compose up
# Aouda at http://localhost:5000  •  Studio at http://localhost:3000
```

The compose file takes one declaration: an operator in a declaration file, `aouda.json` next to the compose file with its volume line uncommented, and `AOUDA_DECLARATION=/etc/aouda/aouda.json` plus, for a first admin seeded from `{ "password": { "env": "AOUDA_ADMIN_PASSWORD" } }`, `AOUDA_ADMIN_PASSWORD=<something long>` in `.env` (**BL-1464, 0.16.0**; a key-only operator needs no human admin), or, for a throwaway, `AOUDA_DEV_ADMIN=true docker compose up` (**BL-1423, 0.12.0**; the line to read is the `AOUDA-DEV-ADMIN` line of `docker compose logs aouda`). With none, the server waits in setup mode and `/ready` answers `503 setup_required`. The old `AOUDA_SERVER_KEY`, `AOUDA_ROOT_EMAIL` and `AOUDA_ROOT_PASSWORD` are no longer passed. See [Docker](deployment/docker.md#compose).

---

## What Aouda gives you

| Capability | Detail |
|---|---|
| **Columnar storage** | Data stored column-by-column — analytical queries only read the columns they need |
| **Configurable memory residency** | Hot data in raw arrays for sub-ms access; cold data compressed on disk, loaded on demand |
| **Schema-on-write** | Tables and columns created automatically on first insert — no upfront design required |
| **Zero index management** | Zone maps, bloom filters, and sparse primary indexes maintained automatically |
| **Dual deployment** | Embedded (in-process, no network) or server (HTTP, multi-client, multi-language) |
| **Two-layer auth** | Server auth (who can connect) + Application auth (your app's end users) — independent systems |
| **Named queries** | Server-authored, name-identified read/write contracts for browsers; optional data-plane listener; a changed query is a reviewable schema diff |
| **Freshness** | One consistency token per write; replica reads wait or error instead of returning a stale answer; declared `freshness` on named-query aliases |
| **AI-native** | `aouda start` starts with defaults; structured errors include a `suggestion` field explaining what to do next; schema inference from POCO types |

---

## Where to start

**Building an application on Aouda? Start here.**
→ **[How to build apps effortlessly with Aouda](guides/build-apps.md)** — the canonical build path: the tiers you do not have to build, a 10-minute app, the twelve-step sequence, a capability map for whatever feature you have to ship, honest alternatives when the ideal path does not fit, and a contract you can point an AI agent at.

**Just want the engine running and a first row inserted?**
→ [Getting Started](getting-started/index.md) — embedded mode, server mode, data operations, schema, and auth

**Using the .NET client?**
→ [.NET Client](clients/dotnet.md) — connecting, queries, inserts, bulk load, column batches (**Lead S13, 0.6.0**), retries

**Using the TypeScript client?**
→ [TypeScript Client](clients/typescript.md) — query builder, typed queries, auth, MCP tools

**Exposing Aouda to a browser or SPA?**
→ [Direct client access](guides/direct-client-access.md) — no key in the browser. `anonymous`'s statements are what it may run ([Access](auth/index.md), **BL-1464, 0.16.0**).

**Reading from a replica without losing your write?**
→ [Freshness and replica consistency](guides/freshness.md) — token, `AtLeast`, alias budgets, honest caveats.

**Already have an app with services and a BFF in front of Aouda?**
→ [Adopting Aouda](guides/adoption.md) — target architecture, which hops to delete, migration order, and where the SDKs lag the engine.

**Setting up authentication?**
→ [Access](auth/index.md) — principals, statements and `aouda_` keys (**BL-1464, 0.16.0**). First run: [Authentication](getting-started/auth.md).

**Deploying to production?**
→ [Deployment](deployment/index.md) — Kubernetes, Helm, Docker, Windows Service, systemd

**Building with AI agents?**
→ [AI Agent Quick Start](ai/quick-start.md) — minimal bootstrap for agent-driven workflows  
→ [Local CLI testing (agents)](ai/local-cli-testing.md) — throwaway server recipe and CLI traps (`start -h`, data-plane allowlist, CorsOrigins)

---

## Key concepts

Aouda has **two deployment modes** — the database engine is the same in both:

- **Embedded** — engine runs inside your process, direct API calls, no network, ideal for tests, tools, and single-process apps
- **Server** — standalone HTTP server, multiple clients, .NET + TypeScript + HTTP, Studio management console

Aouda has **two independent auth systems**:

- **Server auth** — controls which services and developers can connect to the Aouda server (like PostgreSQL roles)
- **Application auth** — provides signup/signin/JWT for your app's end users (like Supabase Auth or Auth0)

Either can be used independently, together, or not at all.
