---
title: "Home"
nav_order: 0
description: "The application database an AI agent can build on and run without a DBA"
---
{% assign p = site.data.positioning %}
# Aouda

{{ p.paragraph }}

{{ p.kind }}

> **Early access.** {{ p.early_access.status }} {% if site.early_access_contact and site.early_access_contact != "" %}{{ p.early_access.ask }} {% if site.early_access_contact contains "@" %}[{{ site.early_access_contact }}](mailto:{{ site.early_access_contact }}){% else %}<{{ site.early_access_contact }}>{% endif %}.{% else %}{{ p.early_access.no_contact }}{% endif %}

[Quick start](#install-and-run-in-60-seconds) · [Build an app](guides/build-apps.md) · [Why Aouda, and who should not choose it](why-aouda.md) · [Compare](compare.md) · [Benchmarks](benchmarks.md) · [Where to start](#where-to-start) · for AI agents: [llms.txt]({{ "/llms.txt" | relative_url }})

---

## What Aouda claims, and where each claim stops

{% for c in p.claims %}{% unless c.held %}
### {{ c.area }}
{: #{{ c.id }} }

{{ c.claim }}
{% for n in c.numbers %}{% if n.value %}
**{{ n.value }} {{ n.unit }}** {{ n.label }} ({{ n.version }}). {{ n.alongside }}
{% endif %}{% endfor %}
**Limit.** {{ c.limit }}

**Read:** {% for e in c.evidence %}[{{ e.text }}]({{ e.url | relative_url }}){% unless forloop.last %} · {% endunless %}{% endfor %}

{% endunless %}{% endfor %}
**Not today.**

{% for l in p.not_today %}- {{ l }}
{% endfor %}
{{ p.licence }}

---

## Install and run in 60 seconds

You need the .NET 10 SDK for the CLI and the C# client, and Node 22 or newer for the TypeScript client. The commands are bash; in PowerShell set a variable with `$env:NAME = "value"`. The `Aouda.*` packages come with [early access](#aouda); without it, step one finds no package. The TypeScript client is on npm.

**Option A — a server, the CLI, and a .NET or TypeScript client**

<!-- snippet: quickstart bash -->
```bash
dotnet tool install -g Aouda.Cli
```

The installer prints how to put `~/.dotnet/tools` on your `PATH` if it is not there. Start a server with a throwaway admin. `--dev-admin` is for development: it needs `ASPNETCORE_ENVIRONMENT=Development`, and the server refuses it in production.

<!-- snippet: quickstart server ready=http://localhost:5433/ready -->
```bash
ASPNETCORE_ENVIRONMENT=Development aouda start --port 5433 --data-path ./data --dev-admin
```

It prints one line on standard output and keeps running:

```text
AOUDA-DEV-ADMIN email=admin@aouda.local password=… key=aouda_…
```

The `key=` value is the admin's key; it is new at every start. Without `--dev-admin` (and without an operator in a [declaration file](reference/declaration.md)) a new data directory waits in setup mode and answers `503 SETUP_REQUIRED`: see [Development admin](guides/development-admin.md) and [Authentication](getting-started/auth.md). In a second terminal, in the same directory, give the CLI the server and the key, and create a database:

<!-- snippet: quickstart bash -->
```bash
export AOUDA_SERVER=http://localhost:5433
export AOUDA_TOKEN=<key>        # the key= value of the line above
aouda databases create --name myapp
```

Declare a table. Save this as `aouda.schema.json`:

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

Apply it to the database:

<!-- snippet: quickstart bash expect=Applied -->
```bash
aouda schema apply --file aouda.schema.json --database myapp
```

A table is declared first: with the default settings an insert into a table that does not exist is `404 TABLE_NOT_FOUND`. To let the first insert create the table instead, start the server with `AOUDA_SCHEMA_INFERENCE_MODE=Inferred` ([Schema evolution](guides/schema.md#schema-evolution)).

Now a .NET client:

<!-- snippet: quickstart bash -->
```bash
dotnet new console -o client
dotnet add client package Aouda.Client
```

Replace `client/Program.cs` with this. It reads the key from `AOUDA_TOKEN`:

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

Replace `embedded/Program.cs` with this:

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

Save this as `client.ts` in that directory:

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

## Where to start

**Building an application on Aouda? Start here.**
→ **[How to build apps effortlessly with Aouda](guides/build-apps.md)** — the canonical build path: the tiers you do not have to build, a 10-minute app, the twelve-step sequence, a capability map for whatever feature you have to ship, honest alternatives when the ideal path does not fit, and a contract you can point an AI agent at.

**Just want the engine running and a first row inserted?**
→ [Getting Started](getting-started/index.md) — embedded mode, server mode, data operations, schema, and auth

**Using the .NET client?**
→ [.NET Client](clients/dotnet.md) — connecting, queries, inserts, bulk load, column batches, retries

**Using the TypeScript client?**
→ [TypeScript Client](clients/typescript.md) — query builder, typed queries, subscriptions, auth

**Exposing Aouda to a browser or SPA?**
→ [Direct client access](guides/direct-client-access.md) — no key in the browser. `anonymous`'s statements are what it may run ([Access](auth/index.md)).

**Reading from a replica without losing your write?**
→ [Freshness and replica consistency](guides/freshness.md) — token, `AtLeast`, alias budgets, honest caveats.

**Already have an app with services and a BFF in front of Aouda?**
→ [Adopting Aouda](guides/adoption.md) — target architecture, which hops to delete, migration order, and where the SDKs lag the engine.

**Setting up authentication?**
→ [Access](auth/index.md) — principals, statements and `aouda_` keys. First run: [Authentication](getting-started/auth.md).

**Deploying to production?**
→ [Deployment](deployment/index.md) — Kubernetes, Helm, Docker, Windows Service, systemd

**Building with AI agents?**
→ [AI Agent Quick Start](ai/quick-start.md) — minimal bootstrap for agent-driven workflows  
→ [Local CLI testing (agents)](ai/local-cli-testing.md) — throwaway server recipe and CLI traps  
→ [Operating Aouda with an agent](ai/index.md) — declare, plan, apply, check access, act on a refusal

---

## Key concepts

Aouda has **two deployment modes** — the database engine is the same in both:

- **Embedded** — engine runs inside your process, direct API calls, no network, ideal for tests, tools, and single-process apps
- **Server** — standalone HTTP server, multiple clients, .NET + TypeScript + HTTP, Studio management console

Three concepts decide every request to a server ([Access](auth/index.md)):

- **Principal** — who is acting: a person, a service, an AI agent, or an anonymous browser
- **Policy** — what that principal may do: statements of an action, a resource and an optional row condition
- **Credential** — the proof of who is acting; it can narrow the policy and never widen it

**Tables are declared.** A schema file says which tables exist and `aouda plan` checks it. The embedded engine also creates a table from the first insert of a typed row by default; a server does so only when [inference is turned on](guides/schema.md#23-defaults-and-zero-config-behavior).
