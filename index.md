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

[Quick start](#install-and-run-in-60-seconds) · [Build an app](guides/build-apps.md) · [Compare](compare.md) · [Where to start](#where-to-start) · for AI agents: [llms.txt]({{ "/llms.txt" | relative_url }})

---

## What Aouda claims, and where each claim stops

{% for c in p.claims %}
### {{ c.area }}
{: #{{ c.id }} }

{{ c.claim }}
{% for n in c.numbers %}{% if n.value %}
**{{ n.value }} {{ n.unit }}** {{ n.label }} ({{ n.version }}).
{% endif %}{% endfor %}
**Limit.** {{ c.limit }}

**Read:** {% for e in c.evidence %}[{{ e.text }}]({{ e.url | relative_url }}){% unless forloop.last %} · {% endunless %}{% endfor %}

{% endfor %}
**Not today.**

{% for l in p.not_today %}- {{ l }}
{% endfor %}
{{ p.licence }}

---

## Install and run in 60 seconds

**Option A — CLI + .NET client:**

```bash
# Install the CLI and client
dotnet tool install -g Aouda.Cli
dotnet add package Aouda.Client

# Start a server
aouda start --port 5433
# Then in a new terminal: create a database
aouda databases create --name myapp
```

```csharp
// Connect, insert, and query
using Aouda.Client;
using Aouda.Abstractions.Query;
using static Aouda.Abstractions.Query.Ex;

var client = new AoudaClient("http://localhost:5433", "myapp");

await client.GetTable("events").InsertAsync(new Dictionary<string, object?>
{
    ["id"] = 1, ["name"] = "page_view", ["duration_ms"] = 123
});

var rows = (await client.QueryAsync(Query.From("events")
    .Where(Gte(Col("duration_ms"), Literal(100)))
    .Build())).ToRows();
// rows[0]["name"] == "page_view"
```

**Option B — Embedded (.NET only, no server needed):**

```bash
dotnet add package Aouda.Embedded
```

```csharp
using Aouda.Abstractions;
using Aouda.Abstractions.Query;
using Aouda.Embedded;
using static Aouda.Abstractions.Query.Ex;

await using IAoudaDatabase db = await AoudaEmbedded.OpenDatabaseAsync();

await db.GetTable("events").InsertAsync(new Dictionary<string, object?>
{
    ["id"] = 1, ["name"] = "page_view", ["duration_ms"] = 123
});

var result = await db.QueryAsync(Query.From("events")
    .Where(Gte(Col("duration_ms"), Literal(100)))
    .Build());
// result.Columns, result.Data: one array per column; "page_view" is in the "name" column
// Database is automatically cleaned up when disposed
```

**Option C — TypeScript client:**

```bash
npm install @aouda/client
```

```typescript
import { createAoudaClient, fx } from "@aouda/client";

const client = createAoudaClient({
  serverUrl: "http://localhost:5433",
  database: "myapp",
});
await client.connect();

await client.table("events").insert({ id: 1, name: "page_view", duration_ms: 123 });

const results = await client.query("events")
  .where(fx.gte(fx.col("duration_ms"), fx.lit(100)))
  .execute();
console.log(results.rows[0].name); // "page_view"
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
→ [Local CLI testing (agents)](ai/local-cli-testing.md) — throwaway server recipe and CLI traps (`start -h`, data-plane allowlist, CorsOrigins)

---

## Key concepts

Aouda has **two deployment modes** — the database engine is the same in both:

- **Embedded** — engine runs inside your process, direct API calls, no network, ideal for tests, tools, and single-process apps
- **Server** — standalone HTTP server, multiple clients, .NET + TypeScript + HTTP, Studio management console

Three concepts decide every request to a server ([Access](auth/index.md)):

- **Principal** — who is acting: a person, a service, an AI agent, or an anonymous browser
- **Policy** — what that principal may do: statements of an action, a resource and an optional row condition
- **Credential** — the proof of who is acting; it can narrow the policy and never widen it

**Tables are declared.** A schema file says which tables exist and `aouda plan` checks it. The embedded engine also creates a table from its first insert by default; a server does so only when [inference is turned on](guides/schema.md#23-defaults-and-zero-config-behavior).
