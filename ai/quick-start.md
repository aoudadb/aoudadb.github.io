---
title: "Quick Start for AI Agents"
parent: "Operating Aouda with an agent"
nav_order: 1
---

# Quick Start for AI Agents

This is the minimal path for an AI agent to get a working Aouda database, connect to it, and run queries. The commands and files below were run in order, as written, against Aouda 0.20.1. You need the .NET 10 SDK, and Node 22 or newer for TypeScript. The commands are bash.

**Before step one.** {{ site.data.positioning.early_access.status }} Without access, `dotnet tool install -g Aouda.Cli` finds no package: stop there and tell your user, rather than look for another source ([early access](../index.md#aouda)).

---

## Option A — Local server

Install the CLI and start a server with a throwaway admin. `--dev-admin` is for development: it needs `ASPNETCORE_ENVIRONMENT=Development` and is refused otherwise ([Development admin](../guides/development-admin.md)).

<!-- snippet: agent bash -->
```bash
dotnet tool install -g Aouda.Cli
```

<!-- snippet: agent server ready=http://localhost:5433/ready -->
```bash
ASPNETCORE_ENVIRONMENT=Development aouda start --port 5433 --data-path ./data --dev-admin
```

The server stays in the foreground, so run it as a background process and keep its standard output. It prints **one line** there and never to a log:

```text
AOUDA-DEV-ADMIN email=admin@aouda.local password=… key=aouda_…
```

Split the line on spaces, then each field on its first `=`. The `key` is the credential for everything below; it is new at every start. A server started without `--dev-admin` and without an operator in the [declaration](../reference/declaration.md) waits in setup mode and answers `503 SETUP_REQUIRED` to everything but its health and setup calls.

With the key in `AOUDA_TOKEN`, create the database and apply a table. A database that is not created does not exist (a new server has none), and with the default settings an insert into a missing table is `404 TABLE_NOT_FOUND`:

<!-- snippet: agent bash -->
```bash
export AOUDA_SERVER=http://localhost:5433
export AOUDA_TOKEN=<key>        # the key= value of the line above
aouda databases create --name myapp
```

Save this as `aouda.schema.json`:

<!-- snippet: agent file path=aouda.schema.json -->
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

Apply it:

<!-- snippet: agent bash expect=Applied -->
```bash
aouda schema apply --file aouda.schema.json --database myapp
```

To let an insert create a missing table instead, start the server with `AOUDA_SCHEMA_INFERENCE_MODE=Inferred` ([Schema evolution](../guides/schema.md#schema-evolution)). The default is a declared table, which is what a schema file under review gives you.

Connect with TypeScript (an ES module; the key is the client's `apiKey`):

<!-- snippet: agent bash -->
```bash
mkdir ts-client
cd ts-client
npm init -y
npm pkg set type=module
npm install @aouda/client tsx
```

Save this as `client.ts` in that directory:

<!-- snippet: agent file path=client.ts -->
```typescript
import { createAoudaClient, fx } from "@aouda/client";

const client = createAoudaClient({
  serverUrl: "http://localhost:5433",
  database: "myapp",
  apiKey: process.env.AOUDA_TOKEN,
});

await client.connect();

await client.table("events").insert({ id: 1, name: "startup", duration_ms: 12 });

// a read is a query: client.query(table) and fx expressions; client.table(name) is the table's writes
const result = await client.query("events")
  .where(fx.eq(fx.col("name"), fx.lit("startup")))
  .execute();
console.log(result.rows);
```

<!-- snippet: agent bash expect=startup -->
```bash
npx tsx client.ts
cd ..
```

The query builder replaces the fluent read of `client.table(name)`; see [TypeScript client](../clients/typescript.md#4-query-builder).

Connect with .NET:

<!-- snippet: agent bash -->
```bash
dotnet new console -o client
dotnet add client package Aouda.Client
```

Replace `client/Program.cs` with this:

<!-- snippet: agent file path=client/Program.cs -->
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
    ["id"] = 2,
    ["name"] = "dotnet",
    ["duration_ms"] = 34
});

var rows = (await client.QueryAsync(Query.From("events")
    .Where(Eq(Col("name"), Literal("dotnet")))
    .Build())).ToRows();
Console.WriteLine(rows[0]["name"]);
```

<!-- snippet: agent bash expect=dotnet -->
```bash
dotnet run --project client
```

A filtered read is a query spec: `Query.From("events").Where(Eq(Col("name"), Literal("startup"))).Build()` with
`using Aouda.Abstractions.Query; using static Aouda.Abstractions.Query.Ex;`, run with `client.QueryAsync(spec)`. See [.NET client](../clients/dotnet.md).

Data already held as columns inserts and bulk-loads as a `ColumnBatch` (`ColumnBatch.Of(ColumnBatchColumn.FromInt64s(...), ...)`,
then `InsertAsync(batch)` or `client.BulkLoadAsync(table, batches)`), without a dictionary per row (**Lead S13, 0.6.0**). See
[.NET client](../clients/dotnet.md).

`aouda start --help` lists the flags and does not start a server. For a throwaway probe that must not collide with an existing server, use unused ports, a `--data-path` under the OS temp folder and its own `--state-dir`, then `aouda stop --force`: the full recipe and the schema and data-plane traps are in [Local CLI testing (agents)](local-cli-testing.md).

---

## Option B — Embedded (in-process, zero setup)

No server, no network, no auth. The database lives in your process. A row described as a type creates its table on the first insert (a dictionary insert needs the table to exist).

<!-- snippet: embedded bash -->
```bash
dotnet new console -o embedded
dotnet add embedded package Aouda.Embedded
```

Replace `embedded/Program.cs` with this:

<!-- snippet: embedded file path=embedded/Program.cs -->
```csharp
using Aouda.Abstractions;
using Aouda.Abstractions.Query;   // Query, Ex
using Aouda.Embedded;
using static Aouda.Abstractions.Query.Ex;

await using IAoudaDatabase db = await AoudaEmbedded.OpenDatabaseAsync();

await db.GetTable<CacheEntry>().InsertAsync(new CacheEntry("result:abc", "42", DateTime.UtcNow));

var result = await db.QueryAsync(
    Query.From("CacheEntry")
        .Where(Eq(Col("Key"), Literal("result:abc")))
        .Build());
// result.Columns, result.Data (one array per column), result.RowCount
Console.WriteLine($"rows={result.RowCount}");   // rows=1

public sealed record CacheEntry(string Key, string Value, DateTime CreatedAt);
```

<!-- snippet: embedded bash expect=rows=1 -->
```bash
dotnet run --project embedded
```

Use embedded mode for:
- Throwaway databases during agent execution
- Unit and integration tests
- CLI tools and scripts that need local storage
- Any single-process workflow where network overhead isn't needed

---

## Option C — App users and sign-in

A browser app needs no key: a user signs in, and the session is the credential. That needs an auth database, the statements a signed-up user may use, and a schema, all declared in one file. The tested walk-through is [How to build apps effortlessly with Aouda](../guides/build-apps.md#the-10-minute-app); start there rather than from a bare server. A signed-up principal can do nothing until you grant it statements ([Signup](../auth/principals.md#signup)). A backend's key belongs to a principal: declare it, or mint a key on it (**BL-1464, 0.16.0**).

---

## Error format

Access refusals follow a stable machine-readable contract:

```json
{
  "error": "AUTH_CREDENTIAL_EXPIRED",
  "message": "The session token has expired.",
  "requestId": "00000000000000000000000000000000",
  "remedy": { "kind": "renew", "expiredAt": "2026-11-25T09:30:00+00:00" }
}
```

Use `error` for programmatic retry/fix logic. Use [`remedy`](../auth/whoami.md#remedy) to generate the corrective action. Other errors carry `error` and `message`, and some a `suggestion`.

---

## What's available for AI agents today

| Capability | Status |
|---|---|
| `aouda start` local server bootstrap | Available |
| Password reset / invite email (server email provider) | Available — configure `Aouda:Auth:Email` (`console` or `sendgrid`) — see [auth/notifications.md](../auth/notifications.md) |
| Schema on first insert (no DDL needed) | Available when the server's `Aouda:Schema:InferenceMode` is `Inferred` or `Open`; it is `Off` by default, and an insert into a missing table is then `404 TABLE_NOT_FOUND` |
| Identity-insert (`identityInsert: true` on insert / bulk-load) | Available — seed reserved autoIncrement IDs without schema flip; see [Getting Started](../getting-started/index.md) |
| Structured errors with a `remedy` | Available |
| One access model: principals, statements, one credential; `whoami` and `policy explain` | Available |
| MCP | {{ site.data.positioning.mcp }} `@aouda/client` carries tool definitions for cluster operations that a host can register itself; they are not a server |

How to run the server from here on, from a declared change to a refusal: [Operating Aouda with an agent](index.md).

---

## Key links

**Next step, once the bootstrap above works:** [How to build apps effortlessly with Aouda](../guides/build-apps.md) — the canonical build path for a real application, including a [Rules for AI agents](../guides/build-apps.md#rules-for-ai-agents) section with the reading order, the hard rules, the per-screen decision procedure, the error contract, and a self-verification checklist. This page gets you a database; that page gets you an application.

- [Local CLI testing (agents)](local-cli-testing.md) — throwaway server recipe + CLI/schema/data-plane traps
- [Full Getting Started guide](../getting-started/index.md) — embedded mode, server mode, schema, auth, identity-insert
- [Bulk Load](../guides/bulk-load.md) — high-throughput ingest + `options.identityInsert`
- [Operating Aouda with an agent](index.md) — declare, plan, apply, check access, act on a refusal, read status
- [Policy](../auth/authorization.md) — statements, attributes and row conditions
- [HTTP API reference](../reference/http-api.md) — all endpoints
- [Named queries](../guides/named-queries.md) — execute by name; a browser does not compose ad-hoc queries
- [Direct client access](../guides/direct-client-access.md) — data-plane vs admin. A hosted OAuth login page is not shipped.
- [.NET client](../clients/dotnet.md) — full `Aouda.Client` reference, including column batches and bulk load
- [TypeScript client](../clients/typescript.md) — full SDK reference
