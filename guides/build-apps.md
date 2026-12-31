---
title: "How to build apps effortlessly with Aouda"
nav_order: 0
parent: "Guides"
---

# How to build apps effortlessly with Aouda

Most databases give you a place to put rows. To turn that into an application you then build a tier: a read gateway that translates HTTP into queries, a streaming relay that fans changes out to browsers, an auth proxy, an ingest worker that tidies incoming data, a rollup job, and an endpoint whose entire job is to return a total count. None of those hops add trust or make a decision. They exist because the database could not be spoken to safely from where the user is.

Aouda closes that gap. Reads and writes are **server-authored named artifacts** identified by a unique name, so a browser can execute one without being able to compose a query. A separate **data-plane listener** is a different trust boundary at the socket level, not a middleware check. **Identity and row-level authorization live in the database**, so the same predicate protects HTTP, WebSocket, and batch. The **change stream** is complete enough for a browser to hold directly — paged snapshots, an explicit gap signal, resumable, survives a token refresh. The consequence is that the tiers above stop being things you deploy and become things you **declare**, in one file, under code review.

This is the page to read before you write any code. It is the canonical build path, it names the alternative for every recommendation — because no two teams have the same constraints — and it is explicit about what Aouda will not do for you.

**Three audiences, three entry points.** Starting something new: read [the build sequence](#the-build-sequence) in order. You already have an application: skim the sequence, then go to [Adopting an existing application](#adopting-an-existing-application). You are an AI agent writing this application: read [Rules for AI agents](#rules-for-ai-agents) first, then the sequence.

---

## Start here

| I want to… | Go to |
|---|---|
| See it work before I commit to anything | [The 10-minute app](#the-10-minute-app) |
| Understand why this is different from a normal database | [The tiers you do not build](#the-tiers-you-do-not-build) |
| Build a new application, properly, in order | [The build sequence](#the-build-sequence) |
| Know what to use for a specific feature I have to ship | [Capability map](#capability-map) |
| Work out the shape when the ideal path does not fit me | [Choose your shape](#choose-your-shape) |
| Migrate an application that already exists | [Adopting an existing application](#adopting-an-existing-application) · [full guide](adoption.md) |
| Point an AI agent at one URL and get correct code | [Rules for AI agents](#rules-for-ai-agents) |
| Avoid the mistakes everyone makes first | [Anti-patterns](#anti-patterns) |
| Ship this to production | [Production checklist](#production-checklist) |
| See the honest limits before I design around a guess | [What Aouda will not do for you](#what-aouda-will-not-do-for-you) |

---

## The tiers you do not build

Each row below is a service you would normally write, deploy, monitor, and version. The test for whether a hop deserves to exist is [the hop test](division-of-responsibility.md#the-test-when-it-is-not-obvious): **does it add trust, or does it only move bytes?** A hop that adds trust has earned its place. A hop that relays is waste — and waste you have to keep running.

| The hop you would normally deploy | What it actually does | What you declare instead | Read |
|---|---|---|---|
| **Read gateway / BFF** — `GET /orders/:id/overview` forwards to a service that builds a query and maps the result back | Nothing. It does not change the data and it does not change the trust: the JWT is Aouda-issued and Aouda validates it | A **named query** in `aouda.schema.json`, identified by its unique name (a query spec with parameters). Adding a field becomes a schema PR that CI can diff for access widening | [Named queries](named-queries.md) |
| **Streaming relay** — a hub that holds one subscription and re-broadcasts rows over its own WebSocket | Fan-out, and it hides how many subscriptions you really have | **Subscribe by name** directly from the browser: paged snapshots ending in `snapshot_complete`, a server-emitted `gap` with `resume_from`, `re_auth` on token refresh, and fan-out that costs O(authorization classes) rather than O(subscribers) | [Subscribe by name](named-queries.md#subscribe-by-name) · [Real-time](real-time.md) |
| **Auth proxy** — forwards sign-in, refresh, sign-out to the database's auth endpoints | Nothing, for the user-facing half | The data-plane **auth endpoints**, called directly from the browser with no key. Keep server-side only what needs a backend's key | [Auth setup](../auth/setup.md) · [Client integration](../auth/client-integration.md) |
| **Ingest / normalization worker** — drops malformed rows, trims a string, rounds a price, derives a column, fans rows to two tables | Checks, derived values, and routing — all of which are pure functions of the row | `checks`, `derived`, and `route` / `tee` **on the table**, evaluated at insert time. Keep the worker for anything needing a lookup, a loop, or an outbound call | [Insert-time transforms](insert-transforms.md) |
| **Rollup / aggregation job** — a cron that recomputes hourly candles or "latest value per key" | Recomputes something the database already watched change | A **materialized query** declared in the same file, maintained incrementally, readable by a browser through a named query | [Materialized queries](materialized.md) |
| **Count endpoint** — the one route that exists because the grid needs "1–25 of 412" | One extra round trip and one more thing to keep consistent with the list query | `count: true` on the named query → `totalMatches` on the same response, cost-checked when you apply the schema | [Paging, distinct, and count](named-queries.md#paging-distinct-and-count) |

The thing to notice is that none of these are conveniences. Each one removes a **deployable artifact** — with its own release, its own on-call, and its own opportunity to disagree with the database about what a row means.

---

## The 10-minute app

A complete, production-*shaped* application: a schema under review, a table a browser may read, a validated write, and typed client code. Not a toy — the same five steps scale to a real product.

### 1. Install the CLI

The commands and files of this walk-through were run in order, as written, against Aouda 0.20.1. You need the .NET 10 SDK and Node 22 or newer; the commands are bash. {{ site.data.positioning.early_access.status }}

<!-- snippet: app bash -->
```bash
dotnet tool install --global Aouda.Cli
```

There is no database to create by hand: the declaration in step 2 names `tasks`, and the server creates it, and its auth database, at start.

### 2. Describe everything in two files

`aouda.schema.json` is the only thing that creates catalog objects. Tables, constraints, derived columns, the queries a browser may run, and the writes it may perform all live here.

<!-- snippet: app file path=aouda.schema.json -->
```json
{
  "$schema": "https://aoudadb.github.io/schemas/aouda-schema.v1.json",
  "database": "tasks",
  "tables": {
    "Task": {
      "columns": {
        "id":        { "type": "Int64", "primaryKey": 1, "autoIncrement": true },
        "ownerId":   { "type": "String" },
        "title":     { "type": "String" },
        "titleNorm": { "type": "String", "derived": { "type": "call", "fn": "trim", "args": [{ "type": "colRef", "col": "title" }] } },
        "done":      { "type": "Bool" },
        "createdAt": { "type": "Timestamp" }
      },
      "clusterColumns": ["createdAt"],
      "checks": {
        "title_not_empty": { "and": [{ "column": "title", "op": "ne", "value": "" }] }
      }
    }
  },
  "namedQueries": {
    "tasks.page": {
      "spec": {
        "from": { "table": "Task" },
        "where": {
          "type": "call", "fn": "eq",
          "args": [{ "type": "colRef", "col": "done" }, { "type": "param", "name": "done" }]
        },
        "select": [
          { "expr": { "type": "colRef", "col": "id" } },
          { "expr": { "type": "colRef", "col": "title" } },
          { "expr": { "type": "colRef", "col": "done" } },
          { "expr": { "type": "colRef", "col": "createdAt" } }
        ],
        "orderBy": [{ "expr": { "type": "colRef", "col": "createdAt" }, "descending": true }],
        "offset": { "type": "param", "name": "pageOffset" },
        "limit": { "type": "param", "name": "pageSize" }
      },
      "count": true,
      "params": {
        "done":       { "required": true },
        "pageSize":   { "min": 1, "max": 25 },
        "pageOffset": { "min": 0, "max": 5000 }
      },
      "version": "v1"
    }
  },
  "namedMutations": {
    "tasks.setDone": {
      "op": "update",
      "table": "Task",
      "limit": 1,
      "where": {
        "type": "call", "fn": "eq",
        "args": [{ "type": "colRef", "col": "id" }, { "type": "param", "name": "id" }]
      },
      "set": { "done": { "param": "done" } },
      "returning": ["id", "done"],
      "params": { "id": { "required": true }, "done": { "required": true } },
      "version": "v1"
    }
  }
}
```

Three things in that file are worth naming, because each one is a service you did not write. `checks` rejects an empty title at the database, so no caller can bypass it. `derived` normalizes `title` into a stored, indexable, **sortable** column at write time. `spec.select` is the entire column exposure — `titleNorm` and `ownerId` are not in it, so a browser cannot read them. A named query is a **query spec with holes**: the same `spec` `POST /query` takes, with `param` nodes where the caller's arguments go; `spec.limit` is a parameter capped by its declared `max`, and an unbound `pageSize` is that `max`.

The fourth is in the other file. **Who may run these names, and on which rows, is in `aouda.json`**, the declaration:

<!-- snippet: app file path=aouda.json -->
<!-- declaration-example -->
```json
{
  "version": 1,
  "databases": {
    "auth": {
      "kind": "auth",
      "signup": {
        "enabled": true,
        "statements": [
          { "actions": ["execute"], "resources": ["tasks/query/tasks.page", "tasks/mutation/tasks.setDone"],
            "where": { "and": [ { "column": "ownerId", "op": "eq", "principal": "id" } ] } }
        ]
      }
    },
    "tasks": { "kind": "data", "authDatabase": "auth", "schema": "aouda.schema.json" }
  }
}
```

The `where` is applied by the engine on every path, so `tasks.page` did not have to take an `ownerId` argument and could not be tricked into taking someone else's. With no statement, a signed-up user can run nothing.

### 3. Check it and start it

`aouda plan` reads the declaration and the schema file and tells you what a start would refuse, before anything runs. It warns that nothing declares a first admin; for this walk-through `--dev-admin` supplies one, and it needs `ASPNETCORE_ENVIRONMENT=Development`. A real deployment declares an operator in `server.principals` instead ([Declare a server in one file](declaration.md)).

<!-- snippet: app bash -->
```bash
aouda plan --declaration aouda.json
```

<!-- snippet: app server ready=http://localhost:5433/ready -->
```bash
ASPNETCORE_ENVIRONMENT=Development aouda start --declaration aouda.json --port 5433 --data-dir ./data --dev-admin
```

The server prints one line, `AOUDA-DEV-ADMIN email=… password=… key=aouda_…`, and keeps running. At this start it created the `auth` and `tasks` databases, linked them, applied `aouda.schema.json` to `tasks` and granted the signup statements. In a second terminal, in the same directory, give the CLI the server and the key:

<!-- snippet: app bash -->
```bash
export AOUDA_SERVER=http://localhost:5433
export AOUDA_TOKEN=<key>        # the key= value of the line above
aouda schema diff --file aouda.schema.json --database tasks   # nothing to change yet
```

A schema that the declaration names is changed by editing the file and running `aouda reload` (exit `0` is "nothing to change", `2` "applied"):

<!-- snippet: app bash -->
```bash
aouda reload --key-env AOUDA_TOKEN
```

`aouda schema apply` refuses a schema the declaration names (`Schema 'tasks' is declared in … change the declaration, then run aouda reload`). `aouda schema diff` is the review step for the pull request.

### 4. Generate optional Args/Row types

From the schema file alone, no server needed:

<!-- snippet: app bash expect=TasksPageArgs -->
```bash
aouda generate typescript --file aouda.schema.json --output ./generated/aouda.ts
aouda generate csharp --file aouda.schema.json --output ./Generated/NamedQueries.cs
grep TasksPageArgs generated/aouda.ts
```

The file holds `TasksPageArgs`, `TasksPageRow`, `TasksSetDoneArgs` and `TasksSetDoneRow`.

### 5. Call it from the browser

The browser holds no key. A user signs up once with `client.auth.signUp` and signs in afterwards with `client.auth.signIn`; the session is the credential. The script below plays both sides so that you can see the row rule work: it signs Ada up, then, as the operator (with the key), adds one task for Ada and one for somebody else.

<!-- snippet: app bash -->
```bash
mkdir ts-app
cd ts-app
npm init -y
npm pkg set type=module
npm install @aouda/client tsx
```

Save this as `app.ts` in that directory:

<!-- snippet: app file path=app.ts -->
```typescript
import { createAoudaClient } from "@aouda/client";
import type { TasksPageArgs } from "../generated/aouda";

// In production a browser talks to the data-plane listener, e.g. https://data.example.com.
// On one machine the admin port serves the same calls.
const serverUrl = "http://localhost:5433";

const ada = createAoudaClient({ serverUrl, database: "tasks" });   // no apiKey: a browser holds no key
await ada.connect();
const { user } = await ada.auth.signUp("ada@example.com", "correct-horse-battery");

const operator = createAoudaClient({ serverUrl, database: "tasks", apiKey: process.env.AOUDA_TOKEN });
await operator.connect();
const createdAt = new Date().toISOString();
await operator.table("Task").insert({ ownerId: user.id, title: "write the docs", done: false, createdAt });
await operator.table("Task").insert({ ownerId: "somebody-else", title: "not yours", done: false, createdAt });

const args: TasksPageArgs = { done: false, pageSize: 25, pageOffset: 0 };
const page = await ada.namedQueries.execute("tasks.page", args);
console.log(page.rows.map((r: any) => r.title).join(), `total=${page.totalMatches}`);   // total=1: two tasks exist, only Ada's is hers

await ada.namedMutations.execute("tasks.setDone", { id: page.rows[0].id, done: true });
const open = await ada.namedQueries.execute("tasks.page", args);
console.log(`open=${open.totalMatches}`);   // open=0: Ada's one task is done
```

<!-- snippet: app bash expect=total=1 expect=open=0 -->
```bash
npx tsx app.ts
```

**Backend services written: zero.** There is no read route, no write route, no auth route, and no count route — and the authorization rule is enforced in one place rather than in every caller. When this application grows a workflow, a third-party integration, or anything that needs to call out, *that* is when you write a service, and [the hop test](division-of-responsibility.md#the-test-when-it-is-not-obvious) will tell you.

---

## The architecture you are building toward

```
                     ┌───────────────────────────────────────────┐
  Browser / mobile ──┤  Thin edge (TLS, WAF, CDN)                │
                     │  — moves bytes, does not parse the body   │
                     └───────┬───────────────────────┬───────────┘
                             │                       │
             app.example.com │                       │ data.example.com
                             ▼                       ▼
                  ┌──────────────────┐    ┌──────────────────────────┐
                  │ Your services    │    │ Aouda DATA-PLANE :5434   │
                  │ (only where a    │    │ auth · named query ·     │
                  │  hop adds trust  │    │ named mutation · ws      │
                  │  or calls out)   │    │ everything else → 404    │
                  └────────┬─────────┘    └────────────┬─────────────┘
                            │  a key                    │  no credential, or the
                            │                           │  user's session
                           ▼                           ▼
                  ┌────────────────────────────────────────────────┐
                  │            Aouda ADMIN :5433                   │
                  │  never published — schema apply, ad-hoc query, │
                  │  bulk load, admin/*, Studio                    │
                  └────────────────────────────────────────────────┘
```

Four rules hold this together, and every one of them is enforced rather than documented:

1. **The trust boundary is the listener, not a route or a header.** The profile is tagged on the connection. There is no request you can send to switch profiles, and no header you can forge to get the other one.
2. **The admin listener is never reachable from the internet.** Services inside your network hold a key and use it. Browsers never see it, hold no key, and a request with no credential there is `401 AUTH_CREDENTIAL_MISSING`.
3. **The edge stays thin.** TLS, WAF, CDN, geo-allow — yes. Deserializing the JSON and re-serializing it — no. Direct internet exposure with **no** edge is not a supported configuration in this release.
4. **Browsers read through named artifacts only.** They cannot compose a query, cannot name a table, and cannot see that `admin/*` exists.

### Where each credential lives

| Credential | Held by | Listener | Ships in a browser bundle? |
|---|---|---|---|
| A key of a backend's principal | Your backend services, CI, migration jobs | Admin (and data-plane, but ad-hoc query is admin-only) | **Never** |
| No credential (`anonymous`) | Your frontend, before sign-in | Data-plane only | Nothing to ship |
| End-user JWT | The signed-in browser | Data-plane | Held in memory, refreshed automatically |
| Operator JWT | Studio users | Admin | n/a |

Full treatment, including how to configure dual-listen and how to prove the isolation: [Direct client access](direct-client-access.md).

---

## The build sequence

Twelve steps in four phases. Each step states **what you do**, **why it belongs in the database** (or why it does not), the **code**, and the **alternative if this does not fit you** — because a recommendation without its alternatives is not advice, it is a sales pitch.

Steps 1–4 are load-bearing: everything after them assumes the schema file exists and the trust boundary is set. Steps 5–12 can be adopted in almost any order.

### Phase 1 — Declare

#### 1. Model the data in one file

**What you do.** Write `aouda.schema.json`. It is the desired state of the database: tables, columns and types, primary keys, uniqueness, foreign keys, partitioning, storage temperature, derived columns, check constraints, insert-time routing, materialized queries, named queries, and named mutations.

**Why here.** Named queries, named mutations, checks, and transforms **can only** be declared in this file — there is no runtime registration endpoint, deliberately. A capability that can only be created by a reviewed commit is a capability an auditor can read.

```json
{
  "$schema": "https://aoudadb.github.io/schemas/aouda-schema.v1.json",
  "database": "appdb",
  "tables": {
    "Order": {
      "columns": {
        "id":         { "type": "Int64",  "primaryKey": 1, "autoIncrement": true },
        "tenantId":   { "type": "String" },
        "customerId": { "type": "Int64",  "references": "Customer.id" },
        "reference":  { "type": "String", "unique": true },
        "status":     { "type": "String" },
        "total":      { "type": "Decimal", "precision": 18, "scale": 2 },
        "createdAt":  { "type": "Timestamp" }
      },
      "partitionKey":   [{ "column": "tenantId" }],
      "clusterColumns": ["createdAt"],
      "policy":         { "storageTemperature": "Auto" },
      "durability":     { "level": "strict" }
    }
  }
}
```

The `partitionKey` line above is illustrative, not a default to copy: it is right when the orders table
will hold many full segments and reads name the tenant, including a tenant that holds only a few thousand
rows of a much larger table. It is wrong when the whole table is only a handful of segments. A single
tenant that itself holds ~1 M rows is the later `Dedicated` case. The row for it below says how to tell
which you have.

What each choice buys you, in the order you should think about it:

| Decide | Field | Why it matters later |
|---|---|---|
| Types | `type` | Full list and semantics in [Schema lifecycle](schema.md). A `Timestamp` is a UTC instant (100 ns) and a `Date` a calendar day; every answer and stream writes them as text (`"2026-11-30T15:30:00Z"`, `"2026-11-30"`) and a `Decimal(p,s)` as a string at its scale (`"187.50"`) — see [Timestamp type](../reference/timestamp.md) before you store a date as a string |
| Primary key | `primaryKey: n`, `autoIncrement` | Composite keys are ordered by `n`. Server-generated ids, or bring your own with identity-insert |
| Uniqueness | `unique: true` | Enforced on write, not just indexed |
| Relationships | `references: "Table.col"` | Enforced on write. This is what lets a detail page be one named query with joins instead of three round trips |
| Tenancy / sharding | `partitionKey` | The single highest-leverage decision on this page — including the decision **not** to set it, which is right for more tables than not. Partition when the table's total rows will fill many segments (~1 000 000 rows each). A key of a few hundred rows is then a normal shared-bucket key; a key needs about a million rows of its own only for a directory per key. Below a handful of segments a partition key buys no useful pruning and costs `PARTITION_FILTER_REQUIRED` on every read and every subscribe for the life of the table. Read [Should this table have a partition key?](partitioning.md#should-this-table-have-a-partition-key-p45) **before** you pick |
| Physical ordering | `clusterColumns` | Time-ordered data scans dramatically better clustered — and on an unpartitioned table this is what gives you segment pruning, with no query-shape guard attached. [Time-series and clustering](time-series.md) |
| Memory residency | `policy.storageTemperature` | `Hot` / `Auto` / `ColdPreferred` / mutable tiers. You control what stays in RAM. [Hot/cold storage](hot-cold.md) |
| Durability | `durability.level` | What a write survives: `strict` (WAL forced to disk), `unlogged` (no WAL; (**Lead S26c, 0.6.0**) emptied by an open that does not follow a clean close if it was being changed) or `memory` (no files at all); omitted, the table inherits its database's level (default `strict`); `strict` may be named in a database at `os`, where that table's writes are synced to the WAL at each commit. Replaces `walEnabled` (**Lead S26, 0.6.0**). [Write path durability](write-durability.md#durability-levels-lead-s26-060) |
| Browser visibility | A named query, and an `execute` statement in `aouda.json` | Closed by default: `anonymous` and signed-up users may run nothing until a statement says so. A table has no switch of its own |

Indexes are deliberately absent: zone maps and, for primary-key lookups, sparse key indexes and page blooms are maintained for you, and there is no index DDL to get wrong. See [Primary key indexing and memory](pk-indexing.md) for what that costs in RAM and how to bound it.

**Alternatives.** Prototyping, or you do not yet know the shape? A server creates a table on first insert only when `Aouda:Schema:InferenceMode` is `Inferred` or `Open` (it is `Off` by default; an insert into a missing table is `404 TABLE_NOT_FOUND`) — see [Schema lifecycle](schema.md) for inference modes, and `schema export` when you are ready to freeze what you discovered into a file. Writing a single-process .NET app or a test suite? **Embedded mode** runs the engine in-process with no server and no network at all.

#### 2. Put the schema in git and gate it in CI

**What you do.** Commit `aouda.schema.json` and `aouda.json`. Run `schema diff` and `aouda plan` on every pull request, `schema apply` on merge, and — the important one — review the diff of both files: it is where what a browser may read is widened.

**Why here.** `select` is the whole column-exposure mechanism, so *adding a field to a named query is a security change*, and a statement in `aouda.json` is the whole row-exposure mechanism. The plain schema diff reports a changed query or mutation body (`UpdateNamedQuery`, `UpdateNamedMutation`); `aouda plan --server` reports changed roles, principals and `signup`.

```bash
aouda schema validate --file aouda.schema.json --database appdb
aouda schema diff     --file aouda.schema.json --database appdb
aouda plan            --declaration aouda.json --skip-secrets
aouda policy explain  --declaration aouda.json --as-signup auth --action execute --resource appdb/query/orders.mine
aouda reload          --key-env AOUDA_TOKEN   # on merge: a schema file that aouda.json names is applied by the server's reload
```

A database whose schema the declaration does not name takes `aouda schema apply --file aouda.schema.json --database appdb` instead; `schema diff`, `validate` and `apply` all need the database, by `--database` or `AOUDA_DATABASE`, and the server by `--server` or `AOUDA_SERVER`.

Add the review **now**, on day one. Adding it after ten named queries exist means approving ten findings at once, which means approving them without reading them. Ready-made workflows: [Schema CI/CD](schema-cicd.md).

**Alternatives.** A pipeline without .NET can ask the server for the same schema diff, [`POST /api/databases/{db}/schema/diff`](../reference/http-api/schema-and-branches.md#post-apidatabasesdbschemadiff), with its key; `aouda plan` and `policy explain` are in the `aouda` tool (`dotnet tool install --global Aouda.Cli`). The access-surface diff (`schema diff --access`) was removed with the 0.14 access model (**BL-1464, 0.16.0**): a table carries no security, so a schema change cannot widen access by itself.

### Phase 2 — Secure

#### 3. Set the trust boundary before you write any client code

**What you do.** Turn on the data-plane listener on its own hostname behind your existing edge, keep the admin listener private, and give the frontend no key: its requests are `anonymous` until a user signs in.

**Why here.** Because the boundary is the socket, not a check you can forget. Prove the isolation rather than assuming it — on the data-plane listener, `POST …/query` and `GET /api/databases` must return **404**, and must work on admin. If they do not, stop and fix that before anything else.

```bash
# Verify, do not assume
Q='{"database":"appdb","from":{"table":"Order"},"limit":1}'
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://data.example.com/api/databases/appdb/query \
  -H "Content-Type: application/json" -d "$Q"   # expect 404
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://admin.internal/api/databases/appdb/query \
  -H "Content-Type: application/json" -d "$Q"   # expect 401 (no credential); 200 with a key that may read Order
```

Configuration, the full data-plane allowlist, and the quota surface: [Direct client access](direct-client-access.md). What that listener refuses and why: [What a browser-tier read cannot do](browser-tier-read-limits.md).

**Alternatives.** You do not have to expose a data plane at all. A backend holding a key can call the same named queries on the admin listener and keep every benefit of step 5 — reviewability, name identity, bounded cost — while the browser talks only to your service. That is [Pattern C](../auth/architecture.md#pattern-c--a-backend), and it is a legitimate destination, not a failure. See [Choose your shape](#choose-your-shape).

#### 4. Put identity and authorization inside the database

**What you do.** Declare an auth database, link the data database to it, then write the statements each kind of caller needs.

**Why here.** A row filter enforced in the database applies to HTTP, WebSocket, batch, and subscribe with one definition. A row filter enforced in a service applies to the paths that service owns, and is silently absent everywhere else.

There is **one** access model ([Auth and Authorization](../auth/index.md)): a principal, its statements, and one credential. What differs is which auth database the principal is in:

| Auth database | Holds | Used by |
|---|---|---|
| **`_serverauth`** | The operators of this server | Operators, Studio, deploy jobs. Its principals may hold statements on every database and on `server` |
| **An application auth database** (`"kind": "auth"`) | Your end users and your services | Your app's sign-up, sign-in, JWT, refresh, MFA, and the keys of its backends. Like Auth0 or Supabase Auth |

Then pick the row condition of each statement:

| The statement's `where` | Use when | Cost |
|---|---|---|
| `{ "and": [ { "column": "tenant", "op": "eq", "principal": "attributes.tenant" } ] }` | The user belongs to exactly one tenant/partition | One attribute per user |
| `{ "and": [ { "column": "room", "op": "in", "principal": "attributes.rooms" } ] }` | The user may reach **many** partitions (a watchlist, a set of rooms, a portfolio) | An attribute that lists them (at most 1 000 values) |
| `{ "and": [ { "column": "ownerId", "op": "eq", "principal": "id" } ] }` | "Rows I own" | Nothing to maintain |
| Several conditions in the `and` | Both: partition isolation *and* a row predicate inside it | Both of the above |

Worked setups, including reads and writes under different conditions (two statements, one per action) and an embargo: [Policy](../auth/authorization.md). Pin the chat pattern with [examples/p43-write-side/](https://github.com/aoudadb/aoudadb.github.io/tree/main/examples/p43-write-side) — stamp the principal into the row and scope writes with the `write` statement's `where`; do not send `SenderId` as an argument or keep a hub that "knows who I am".

> **The one mistake that matters.** An `execute` statement with **no** `where`, given to `signup` or `anonymous`, makes every row of that named query readable by **every signed-in user**, or by everyone. That is exactly right for reference data, price lists, and public catalogues. It is a data breach for anything owned by a user. Write the `where` in the *same change* as the statement, never in a follow-up, and confirm it with `aouda policy explain` for a real principal per table class. Once any statement restricts a table, a public one without a `where` is refused `AUTH_PUBLIC_UNRESTRICTED` unless it says `"unrestricted": true`.

MFA (TOTP) is available, and password-reset and OTP delivery are configurable through [Email, SMS & notifications](../auth/notifications.md). Note that neither client SDK wraps password reset or MFA enrolment — the endpoints exist, and you call them over HTTP.

**Alternatives.** A native app whose users sign in (with MFA) in the browser? **Native sign-in** hands the browser session to the app: the web front issues a single-use PKCE code, the app redeems it for its own session (**NativeClients, 0.4.0**) — [Native apps](../clients/typescript.md#with-authentication). Corporate IdP required? A hosted OAuth 2.0 authorization server (login page, social login, consent) and token introspection are **not shipped**. The supported shapes are Aouda email/password (+ MFA) directly, or a backend that authenticates against your IdP and holds a key — see [Choose your shape](#choose-your-shape).

### Phase 3 — Build the surface

#### 5. Author every read as a named query

**What you do.** For each screen, write a definition: a `spec` with the table, an explicit `select`, a capped `limit`, a `where` whose values are parameters, and constraints on those parameters.

**Why here.** The client sends a **name plus arguments**. It cannot name a table, a column, a function, or a sort direction — so the set of queries your application can issue is a finite, reviewable list that CI can diff, and whose cost is checked when you apply the schema (`1 + joinCount`, capped at 3 joins).

```json
"orders.page": {
  "spec": {
    "from": { "table": "Order" },
    "where": {
      "type": "call", "fn": "and", "args": [
        { "type": "call", "fn": "eq", "args": [{ "type": "colRef", "col": "tenantId" }, { "type": "param", "name": "tenantId" }] },
        { "type": "call", "fn": "in", "args": [{ "type": "colRef", "col": "status" }, { "type": "param", "name": "statuses" }] }
      ]
    },
    "select": [
      { "expr": { "type": "colRef", "col": "id" } },
      { "expr": { "type": "colRef", "col": "reference" } },
      { "expr": { "type": "colRef", "col": "status" } },
      { "expr": { "type": "colRef", "col": "total" } },
      { "expr": { "type": "colRef", "col": "createdAt" } }
    ],
    "orderBy": [{ "expr": { "type": "colRef", "col": "createdAt" }, "descending": true }],
    "offset": { "type": "param", "name": "pageOffset" },
    "limit": { "type": "param", "name": "pageSize" }
  },
  "count": true,
  "params": {
    "tenantId":   { "required": true },
    "statuses":   { "required": true, "maxItems": 8 },
    "pageSize":   { "min": 1, "max": 25 },
    "pageOffset": { "min": 0, "max": 5000 }
  },
  "version": "v1"
}
```

The fields that make a real UI possible, each of which is often the reason a team keeps a BFF:

- **`count: true`** → `totalMatches` on the same response, so a footer renders "1–25 of 412" in one round trip. Count ignores limit/offset and is the same on every page. Apply **rejects** a count whose cost is not bounded (`NAMED_QUERY_COUNT_UNBOUNDED`) rather than quietly allowing a full scan.
- **`spec.limit` and `spec.offset` as parameters** — the cap is mandatory: a `limit` that is a `param` node needs a `max` in its `params` entry, and that `max` is the page size when the caller sends none; the caller may choose a *smaller* page. An unbound `offset` parameter binds skip **0** (its `max` is the largest skip, not the default). A non-zero offset disqualifies subscribe but HTTP paging still works.
- **`after` / `nextCursor`** — a page with more rows after it carries `nextCursor`; send it back as `after` with the same arguments for the next page. Offset paging and cursor paging are both available.
- **`distinct: true`** in the `spec` — your "which values exist?" filter dropdown. On a partitioned table it is held to the partition-filter rule like any read: `eq` / `in` on **every** partition-key column, or the definition's own `from.crossPartitionAccess`; a key-only `distinct` with one key constrained no longer passes ([the guard](browser-tier-read-limits.md#partition-filter-rule)). It is a scan pruned to that key, answered from row-group statistics where they hold the values (**architecture review, 0.3.0** — it used to be answered from the partition directories, which listed partitions whose rows had been deleted).
- **`joins`** — up to three, so a detail page is one request instead of a waterfall.
- **The batch envelope** — up to **32** named queries in one request, from **one read snapshot**, costing **one** rate-limit permit. A dashboard's ten independent panels cannot disagree with each other, and burn one permit instead of ten. A batch needs a credential: a signed-in user has one, `anonymous` does not, so a public page executes its queries one by one.

```typescript
const [summary, recent, alerts] = await client.namedQueries.batch([
  { name: "orders.summary", args: { tenantId } },
  { name: "orders.page",    args: { tenantId, statuses: ["open"], pageSize: 10 } },
  { name: "alerts.open",    args: { tenantId } },
]);
```

Use **joins** when one panel's filter comes from another panel's data; use **batch** when the panels are genuinely independent. Full authoring reference, execute/batch/subscribe, and the error table: [Named queries and mutations](named-queries.md).

**Alternatives.** A trusted backend whose principal has `read` statements can still run **ad-hoc queries** on the admin listener with the full query builder — filters, joins, grouped aggregates, select expressions — see [Query execution](query.md). The builder writes the same spec a definition holds, with a `database` and without the holes. Use that for reporting, internal tools, and anything where the query genuinely cannot be enumerated ahead of time.

```typescript
import { agg, desc, fx } from "@aouda/client";

// a backend holding a key, on the admin listener
const { rows } = await client.query("Order")
  .where(fx.eq(fx.col("tenantId"), fx.lit("acme")))
  .groupBy(fx.col("status").as("status"))
  .aggregate(agg.count().as("n"), agg.sum(fx.col("total")).as("revenue"))
  .orderBy(desc(fx.col("revenue")))
  .execute();
```

```csharp
using Aouda.Abstractions.Query;
using static Aouda.Abstractions.Query.Ex;

var result = await client.QueryAsync(
    Query.From("Order")
        .Where(Eq(Col("tenantId"), Literal("acme")))
        .GroupBy(Col("status").As("status"))
        .Aggregate(Agg.Count().As("n"), Agg.Sum(Col("total")).As("revenue"))
        .OrderBy(Col("revenue").Desc())
        .Build());
```

Pre-aggregation that must stay current belongs in step 8.

#### 6. Author every write as a named mutation, and push validation into the table

**What you do.** Declare `namedMutations` for the writes a client may perform, and move row-shaped validation and normalization onto the table itself.

**Why here.** A `check` cannot be bypassed by a new caller, a forgotten code path, or a bulk import. A `derived` column is computed once, at write time, stored, indexed, and — importantly — **sortable** from its stored value.

```json
"transforms": [
  { "name": "to_quotes",     "kind": "route", "when": { "and": [{ "column": "kind", "op": "eq", "value": "quote" }] }, "to": "Quote" },
  { "name": "to_quarantine", "kind": "route", "when": { "and": [{ "column": "kind", "op": "ne", "value": "quote" }] }, "to": "Quarantine" }
]
```

Two failure semantics to design around **before** you apply this, because both surprise people:

- A failed `check` **fails the whole batch**. It does not skip the row, and the error names the check rather than the row. Decide where rejected rows go and who is alerted first. (The failing row *index* is not on the error today.)
- `route` must be **exhaustive**. An unmatched row is `TRANSFORM_ROUTE_UNMATCHED`, not a row quietly left behind — so declare a catch-all route to a quarantine table, as above.

The expression substrate is deliberately closed: `literal`, `colRef`, `arithmetic`, `coalesce`, `conditional`, `param`, and a `call` allowlist covering case, trim, concat, substring, rounding (`roundTo` is the one for tick sizes), and numeric casts. It covers normalization so the ingest hop can be deleted. It does not cover lookups, I/O, or cross-row state — and a lookup table encoded as a `conditional` tree is the signal that you should keep the service. Full reference: [Insert-time transforms](insert-transforms.md). (**ADR 0072, 0.14.0**) The one exception to "no cross-row state" is a [formula](formulas.md), the value of an `Expression` column: it may read another row, of its own table or another, by primary key with `cellRef`, and only there. A live model — a P&L, a budget — is a table with a formula column: see [Build a live financial model](financial-model.md).

**Alternatives.** Multi-row expression updates, `TRUNCATE`, `DELETE` with a limit, and `RETURNING` are available to trusted callers — [Bulk mutations](bulk-mutations.md). Anything that resolves an identifier against another system, quarantines and notifies, or needs a loop stays in a service; that is [the correct answer](division-of-responsibility.md#what-stays-in-application-services), not a workaround.

#### 7. Go live: subscribe instead of poll

**What you do.** Replace polling with a subscription by name, straight from the client.

**Why here.** The change stream is complete enough to trust directly: snapshots are paged and terminated by `snapshot_complete`, a dropped event produces an explicit server-emitted `gap` carrying `resume_from`, a token refresh raises `re_auth` instead of tearing the socket down, and a client that cannot keep up is closed with `SLOW_CONSUMER` rather than being silently starved.

```typescript
const sub = client.namedQueries.subscribe(
  "orders.live",
  { tenantId, statuses: ["open", "picking"] },
  {
    conflate: { key: ["id"], interval_ms: 100 },
    onSnapshot: (rows, version) => grid.reset(rows, version),
    onChange:   (event) => grid.apply(event),
    onError:    (error) => log(error),
  },
);
// later
await sub.unsubscribe();
```

Do not hand-roll the frames. Both SDKs return the same subscription object as table subscribe, so paging, `gap` → `resume_from`, reconnect, `re_auth`, and slow-consumer recovery are transport paths you already have. On the wire this is a `subscribe` message with the definition's `name` and `args` and no `spec`; the answer is a `snapshot` of the definition's `select` (decimals as strings at their scale, a `Timestamp` as ISO text in UTC, a `Date` as `yyyy-MM-dd`), then `snapshot_complete` (with `total_matches` when the definition has `count: true`), then a `change` per row event. The message, its refusals (`QUERY_STAGE_NOT_SUBSCRIBABLE` for a definition with a join, a `group`, `distinct`, an offset or `now()`) and conflation are in [Subscribe by name](named-queries.md#subscribe-by-name).

**The stream also tells you what a row event cannot.** A `TRUNCATE` is one `truncated` notice: the SDK drops every row it holds and goes on. A bulk load is one `loaded` notice per table it wrote, and a retention or range-delete notice whose column your `select` does not carry under its own name is marked `ended`: after an `ended` notice the server has closed that subscription, and the SDK **subscribes again** and delivers a fresh `snapshot`, so a grid that resets on every `snapshot` needs nothing more. Before this, a TRUNCATE and a bulk load sent a subscriber nothing, and a grid went on showing rows that were gone. The notices and what each SDK does on them: [Real-time streaming](real-time.md).

**Two design rules that are not optional at scale.** Without a relay, each client holds a subscription **per distinct thing it watches** (identical subscriptions on one SDK client are shared and count once) — and the limits are hard:

| Limit | Default | Error |
|---|---|---|
| Subscriptions per WebSocket connection | **32** | `SUBSCRIPTION_LIMIT_EXCEEDED` |
| Subscriptions per identity | **128** | `SUBSCRIPTION_LIMIT_EXCEEDED` |
| Connections per identity (**BL-1383, 0.11.0**) | **16** | `IDENTITY_CONNECTION_LIMIT_EXCEEDED` |
| Subscribe attempts per identity (**BL-1383, 0.11.0**) | burst **512**, **32**/s | `SUBSCRIBE_RATE_EXCEEDED` |
| Send-buffer high-water mark | 1 MiB | close with `SLOW_CONSUMER` |
| Other requests per identity | 60 permits / 60 s | `429 IDENTITY_QUOTA_EXCEEDED` + `Retry-After` |

So: **make subscriptions collection-shaped, not item-shaped.** A named query taking a list parameter (`in(colRef id, param ids)`, capped with `maxItems`) lets one subscription cover a whole grid. A query taking a single id, subscribed once per row with a different id each time, is one distinct subscription per row and hits 32 at 32 rows; SDK sharing does not merge those, because the arguments differ. And measure real permit usage against `Aouda:IdentityQuota:PermitLimit` before cutover — do not raise the limit first and measure afterwards. A subscribe attempt costs no permit (**BL-1383, 0.11.0**); it is bounded by the subscribe-rate bucket instead.

> **Be honest about `conflate`.** It holds only a **value update** to a row that is visible before *and* after. On an **insert-only** stream — a tick feed, an event log, an audit table — it reduces the event rate by **zero**, and `values_skipped` never fires. Conflation never collapses an insert, a delete, or a row leaving your visibility scope, because a client that misses one of those has a permanently wrong grid. For last-value-per-key, model it as a latest-per-key materialized query (a `group.pick` of one row; step 8) and subscribe to that. Be precise about what that buys you: the MQ result table holds one row per key, so the grid stays bounded no matter how many ticks arrive — and a latest-per-key result changes a key in place, so its change is an `update` that carries `prev`, which `conflate` **does** hold: a subscribe over the MQ with `conflate` holds a key's updates for the interval and delivers the latest, with `values_skipped` counting the ones it held back. A hard cap on messages per second for the whole stream, whatever the keys, belongs in a service that owns the fan-out. Details and the current caveats: [conflate is a no-op on insert-only streams](browser-tier-read-limits.md#conflate-is-a-no-op-on-insert-only-streams).

**Alternatives, in descending order of preference.** WebSockets blocked by a proxy? The client falls back to **HTTP long-poll** automatically (`streaming.enableLongPollFallback`, on by default). Need to disable streaming entirely? Poll a named query on an interval — you keep name identity, reviewability, and `totalMatches`; you lose latency and you spend more permits. Genuinely need fan-out to more clients than the caps allow, or a wire protocol Aouda does not speak? Keep a relay, and let it hold **one** subscription per authorization class. That is a real answer for a real constraint. Streaming internals, wire modes, and reconnect playbooks: [Real-time streaming](real-time.md).

#### 8. Pre-aggregate what a dashboard needs

**What you do.** Declare materialized queries in the same file, and read them through named queries like any other table.

**Why here.** A rollup job you deploy recomputes on a schedule and is wrong between runs. A materialized query is maintained incrementally as the source changes, is a real catalog table under its own name, and can be subscribed to.

<!-- the form of golden mq-latest-per-key and mq-aggregate, as a declaration; the fixture of examples/p40-browser-tier (latest_quote, candles_bid_1h) -->
```json
"materializedQueries": {
  "latest_quote": {
    "spec": {
      "from": { "table": "Quote" },
      "group": {
        "by": [{ "expr": { "type": "colRef", "col": "ticker" } }],
        "pick": { "orderBy": [{ "expr": { "type": "colRef", "col": "ts" }, "descending": true }], "n": 1 }
      },
      "select": [
        { "expr": { "type": "colRef", "col": "ticker" } },
        { "expr": { "type": "colRef", "col": "price" } },
        { "expr": { "type": "colRef", "col": "ts" } }
      ]
    }
  },
  "candles_1h": {
    "spec": {
      "from": { "table": "Quote" },
      "group": {
        "by": [
          { "expr": { "type": "colRef", "col": "ticker" } },
          { "expr": { "type": "call", "fn": "dateTrunc", "args": [{ "type": "literal", "value": "hour" }, { "type": "colRef", "col": "ts" }] }, "as": "hour" }
        ],
        "aggregates": [
          { "fn": "max",   "arg": { "type": "colRef", "col": "price" }, "as": "high" },
          { "fn": "min",   "arg": { "type": "colRef", "col": "price" }, "as": "low" },
          { "fn": "first", "arg": { "type": "colRef", "col": "price" }, "as": "open",  "orderBy": [{ "expr": { "type": "colRef", "col": "ts" } }] },
          { "fn": "last",  "arg": { "type": "colRef", "col": "price" }, "as": "close", "orderBy": [{ "expr": { "type": "colRef", "col": "ts" } }] }
        ]
      }
    }
  }
}
```

A materialized query is `{ "spec", "updateMode"?, "storage"?, "maxCoalesceMs"?, "window"?, "currency"? }`: a query spec under the `Maintainable` restriction, and nothing else to say about its type. The server **derives** the maintained shape from the spec: a `where` plus a `select` of columns is a **filter**; a `group` of columns (or `dateTrunc` of one) with `aggregates` is an **aggregate**; a `group.pick` of one row per key is a **latest-per-key** result (descending) or a **first-per-key** one (ascending); a `pick` of more rows, or with no `by`, is a **top-N**. Aggregate functions are `count`, `sum`, `min`, `max`, `avg`, `first`, `last`. A shape the maintainer cannot keep current (a join, `having`, `distinct`, `orderBy`, `limit`, `params`, `now()`) is refused `QUERY_SHAPE_NOT_MAINTAINABLE` at its member. You read the result by its **`as`** name — `high`, `open` — on every read path, and a named query over the result with an `execute` statement is what makes a browser-tier chart possible without an imperative admin call. A result's column list is **fixed when the query is created**.

> **The map is desired state.** `"materializedQueries": { … }` **drops anything live that is not listed**, and `{}` drops all of them. Omitting the key entirely leaves them unmanaged. On an existing database, always `schema export` first rather than hand-adding a partial map.

Lifecycle, refresh, incremental maintenance, and auto-routing (an ad-hoc query can be answered from a matching MQ without naming it): [Materialized queries](materialized.md).

**Leader boards.** Declare a `group.pick` of `n` rows (`orderBy` + `n`, optional `by`) so the result table is size N, not universe size. A first-per-key result is the minimum of its `orderBy`, not arrival order. Top-N holds every observed source row in maintainer memory — use a compact per-key source. Query the result table by name (no planner auto-route). The source must have a primary key. A caller cannot build a grouped aggregate on the data plane: an MQ, or a `group` in a named query, is the sanctioned mechanism.

### Phase 4 — Feed, ship, and run it

#### 9. Get data in at volume

**What you do.** Pick the write path that matches the shape of your traffic.

| Shape | Use | Notes |
|---|---|---|
| A user clicked save | Named mutation, or `insert` / `update` from a trusted service | |
| A steady stream of events | **Write stream** over WebSocket, `mode: "insert"` or `"upsert"` | Acked, back-pressured. This is also the **only** upsert path — there is no `upsert()` on the table builder |
| A migration, a nightly file, a backfill | **Bulk load** | Single- or multi-table and atomic across tables; idempotency keys; identity-insert to preserve source ids; `applyTransforms` / `preTransformed` to control whether step 6's checks and routes run |

```typescript
const stream = await client.table("Event").openWriteStream({ mode: "upsert" });
await stream.write(batch);
await stream.close();
```

Bulk load into a table carrying checks or transforms requires an **explicit intent flag** — deliberately, so a 50-million-row import cannot silently skip the validation your interactive path enforces. Throughput characteristics, resumability, and replication interaction: [Bulk load](bulk-load.md).

#### 10. Make types flow end to end

**What you do.** Optionally generate Args/Row types from the schema. The identity is a string literal from `aouda.schema.json`.

```bash
aouda generate typescript --file aouda.schema.json --output ./src/generated/aouda.ts   # offline, from the file
aouda generate csharp     --file aouda.schema.json --output ./Generated/Queries.cs
```

You get optional argument and row types per definition. Editing a definition under the same name changes behaviour at apply time — coexistence is two names (`quoteByTicker` + `quoteByTickerV2`). Deprecate with `deprecatedAt` / `sunsetAt`; execute still returns 200 plus a `NAMED_QUERY_DEPRECATED` warning. There is no runtime registration endpoint. A frontend that never runs codegen is fully functional. [Types (optional codegen)](named-queries.md#types-optional-codegen) · [TypeScript client](../clients/typescript.md) · [SDK compatibility](../clients/compatibility.md).

#### 11. Operate it

You are running a database now, so the operational surface matters. Every one of these has a guide; this is the map.

| Concern | Mechanism | Read |
|---|---|---|
| What stays in RAM | Per-table temperature, hot retention, demotion/promotion | [Hot/cold storage](hot-cold.md) |
| Not being killed by the OOM killer | Process RSS ceiling, admission back-pressure (503 + `Retry-After`), runtime `budget set` | [Sizing memory and WAL](sizing.md) |
| Surviving a crash | Segmented WAL, checkpoints, write concern, budgeted recovery | [Write path durability](write-durability.md) |
| Getting data back | Incremental backups, exact restore, retention, S3-compatible targets, point-in-time recovery over HTTP and both SDKs (Studio's Backups page restores a set exactly; a point-in-time restore form is in the next Studio train) | [Backup and restore](backup.md) |
| Surviving a node | WAL-stream replication, witness, failover, read preference | [Replication and clustering](replication.md) |
| Many apps, one server | Multi-database, isolation, async drop, quarantine | [Server and multi-database](server-multi-database.md) |
| Knowing what it is doing | Prometheus metrics, health/ready probes, structured logs, query stats | [Server configuration](server-configuration.md) |
| Looking at your data | Studio — data explorer, schema, cluster ops, backups, MQ browser | [Studio](studio.md) |
| Running it somewhere | Docker, Compose, Kubernetes + Helm, Windows Service, systemd | [Deployment](../deployment/index.md) · [Kubernetes and Helm](../deployment/kubernetes.md) |
| Managed control plane | Hub | [Cloud and Hub](cloud-hub.md) |

Two settings worth deciding deliberately rather than discovering: `storageTemperature` per table (step 1) and the memory budget. Everything else has a defensible default.

#### 12. Test it — including the authorization

**What you do.** Three layers, all of which run in `dotnet test` or `npm test` with no external infrastructure.

- **Engine-level and integration:** `Aouda.Testing` starts a **full in-process server** with auth helpers and ephemeral databases. Embedded mode gives you a real database per test with no server at all. [Testing](../getting-started/testing.md) · [Testing and DX](testing-dx.md)
- **Schema:** `schema validate` in CI against every environment overlay, and `schema diff` as a review artifact.
- **Authorization — the layer people skip:** `aouda policy explain --declaration aouda.json --as auth/<principal> --action … --resource …` tells you what a *specific principal* can actually do, offline, and with `--row` whether one row is admitted. Run it for at least one real principal per table class and keep the output. In a test, `AoudaTestServer` takes the same declaration and a derived key per principal. A test that proves tenant A cannot see tenant B is worth more than any number of unit tests over your query builder.

---

## Capability map

The showcase, and the table to check your feature list against. If something you need is not here, it is probably in [What Aouda will not do for you](#what-aouda-will-not-do-for-you) — an omission from this table is not a yes.

| I need to build… | Use | Read |
|---|---|---|
| A paged table with "1–25 of 412" | Named query with `spec.limit` / `spec.offset` as parameters (each with a `max`), `count: true`; continue with `after` / `nextCursor` | [Paging, distinct, and count](named-queries.md#paging-distinct-and-count) |
| A filter panel with several optional facets | One definition with an `ifParam` around each optional conjunct — omitting the arg skips the predicate entirely | [Optional predicates](named-queries.md#optional-predicates-ifparam) |
| A filter dropdown of "values that exist" | Named query with `distinct: true` — on a partitioned table it binds every partition key, as any read does, or carries the definition's own `from.crossPartitionAccess` | [Paging, distinct, and count](named-queries.md#paging-distinct-and-count) |
| Search-as-you-type over a name | A stored `derived` normalized column plus a prefix/`in` predicate. There is **no full-text search** | [Derived columns](insert-transforms.md#derived-columns) |
| A sortable grid | Declare `orderByChoices` in the definition; caller picks with `orderByIndex`. Page with `after` / `nextCursor`, or with an `offset` parameter | [Bounded sort choices](named-queries.md#bounded-sort-choices-orderbychoices--orderbyindex) |
| A live-updating grid or ticker | `namedQueries.subscribe` by name, collection-shaped, list parameter capped with `maxItems` | [Subscribe by name](named-queries.md#subscribe-by-name) |
| A "latest value per key" board | A materialized query with a `group.pick` of one row per key, subscribed. **Not** the raw table plus `conflate` | [Materialized queries](materialized.md) |
| A chart over hourly/daily buckets | An aggregate MQ grouped by `dateTrunc('hour', ts)`, a named query over its result, read by the aggregates' `as` names | [Materialized queries](materialized.md) |
| A dashboard of N independent panels | The batch envelope — up to 32, one snapshot, one permit | [Batch](named-queries.md#batch-one-snapshot) |
| A detail page joining several tables | One named query with `joins` (≤ 3). The caller's `execute` condition scopes the primary table; the joined tables are read as the query wrote them | [Named queries](named-queries.md) |
| Ranking by a computed value ("top gainers by %") | A computed `select` output on an aggregate MQ — physically stored and orderable. Or a `derived` column on a base table. An `orderBy` key may also be an expression the definition writes | [Ordering by an expression](browser-tier-read-limits.md#ordering-by-an-expression) |
| A record create/edit/delete form | Named mutations with `set`, `returning`, and capped `limit`; `checks` on the table | [Named mutations](named-queries.md#named-mutations) |
| Server-side validation nobody can bypass | `checks`, `unique`, `references` — all enforced on write | [Insert-time transforms](insert-transforms.md) |
| A bulk import or a migration | Bulk load, multi-table atomic, idempotency keys, identity-insert | [Bulk load](bulk-load.md) |
| A high-rate event or telemetry ingest | Write stream (`insert`/`upsert`), plus `route`/`tee` to fan rows out | [Real-time](real-time.md) · [Insert-time transforms](insert-transforms.md) |
| An append-only audit or event log | Table clustered on time, `ColdPreferred` temperature, durability `strict` | [Time-series](time-series.md) · [Hot/cold](hot-cold.md) |
| Multi-tenant row isolation (SaaS) | A statement whose `where` binds the tenant column to an attribute. **Whether the table also gets a `partitionKey` is a separate, volume-only decision** | [Policy](../auth/authorization.md#row-conditions) · [Partitioning](partitioning.md#which-one-you-want) |
| "Only rows I own" | A statement whose `where` holds `{ "column": "ownerId", "op": "eq", "principal": "id" }` | [Row conditions](../auth/authorization.md#row-conditions) |
| Users who span many tenants/rooms/tickers | An attribute that lists them, and a `where` with `"op": "in"`. No `partitionKey` needed | [Attributes](../auth/principals.md#attributes) |
| Role-based admin screens | Roles (bundles of statements: `read` / `write` / `delete` per table, `manage`) given to principals | [Roles](../auth/principals.md#roles) |
| Sign-up, sign-in, refresh, password change | Application auth, called directly from the browser | [Setup and flows](../auth/setup.md) |
| MFA | TOTP enrolment and verification (HTTP; not wrapped by the SDKs) | [Auth reference](../auth/reference.md) |
| Password-reset emails, OTP by SMS | Notification providers (SendGrid, GatewayAPI, console for local) | [Email, SMS & notifications](../auth/notifications.md) |
| Semantic search / recommendations | `Vector` / `MdVector` columns and nearest-neighbour search — **engine and .NET only**, not in `@aouda/client` | [Graph and vector](graph-vector.md) |
| Relationship traversal (who follows whom) | Edge tables, traverse / k-hop / shortest-path — **engine and .NET only** | [Graph and vector](graph-vector.md) |
| Market data, quotes, OHLC candles | The end-to-end worked use case | [Market data and stock quotes](market-data.md) |
| Reporting and ad-hoc analysis | Ad-hoc query specs (`client.query(...)`, `Query.From(...)`) with joins and grouped aggregates from a **trusted** caller on the admin listener | [Query execution](query.md) |
| A data export | Ad-hoc query or bulk read from a service; paged named query for a user-facing export | [Query execution](query.md) |
| Soft deletes and history | A `deleted`/`validFrom` column plus a `filter` MQ for the live view | [Materialized queries](materialized.md) |
| Reading your own writes off a replica | Read preference (`Primary` is the default) | [Replication](replication.md) |
| **File and image storage** | **Not Aouda.** Use object storage and keep the key in a column | — |
| **Background jobs and queues** | **Not Aouda.** Use your job runner; Aouda holds the state it operates on | [Division of responsibility](division-of-responsibility.md) |
| **Calling a third-party API** | **Not Aouda.** A service does this. It is the clearest case where a hop adds trust | [Division of responsibility](division-of-responsibility.md) |
| **Workflow orchestration** | **Not Aouda.** Anything needing a loop, a retry policy, or a saga is a service | [Division of responsibility](division-of-responsibility.md) |

---

## Choose your shape

The path above is the one that removes the most work. It is not the only supported one, and being unable to use it is common. Find your constraint.

| Your constraint | Recommended shape | What you give up | Read |
|---|---|---|---|
| No WebSockets survive your network path | Keep subscriptions; the client falls back to **HTTP long-poll** automatically | Some latency; more connections | [Real-time](real-time.md) |
| Streaming is off the table entirely | Poll a named query on an interval | Latency, and permits — measure against the 60/60 s quota | [Direct client access](direct-client-access.md#quotas-and-cost) |
| No credential may ever reach the browser | **Pattern C**: your backend holds a key and calls the same named queries | The BFF stays. You keep name identity, reviewability, and bounded cost | [Pattern C](../auth/architecture.md#pattern-c--a-backend) |
| Users must sign in with your corporate IdP | Backend authenticates against the IdP and holds a key; or use Aouda email/password + MFA | A hosted OAuth authorization server (login page, social login, consent) and token introspection are **not shipped** | [Authentication that exists](direct-client-access.md#authentication-that-exists) |
| Pure Node/JS CI, cannot add .NET | [`POST /api/databases/{db}/schema/diff`](../reference/http-api/schema-and-branches.md#post-apidatabasesdbschemadiff) with a key; review `aouda.json` in the pull request | `aouda plan` and `policy explain` before the merge | [Schema CI/CD](schema-cicd.md) |
| Your team needs SQL | A trusted service using the query builder (`client.query(...)`, `Query.From(...)`); ad-hoc queries on admin | There is **no SQL surface** | [Query execution](query.md) |
| Regulated: the database may not be internet-reachable | Gateway pattern — but still author reads as named queries and review both files | The extra hop. You keep every reviewability property | [Division of responsibility](division-of-responsibility.md) |
| Native mobile or desktop app, not a browser | Identical to the browser path for data — same data-plane listener, no key, same names. Sign-in: email/password in the app, or **native sign-in through the browser** — the signed-in web front issues a PKCE code, the app redeems it for its own session, MFA carried (**NativeClients, 0.4.0**). Persist the rotated refresh token (`onTokensChanged`) | Nothing | [Native apps](../clients/typescript.md#with-authentication) · [Direct client access](direct-client-access.md) |
| Edge / serverless functions | Treat them as trusted services with a key; mind connection lifetime and that subscriptions want a long-lived socket | Streaming from a short-lived function | [Direct client access](direct-client-access.md) |
| Single-process .NET app, or a test suite | **Embedded mode** — engine in-process, no server, no network | Multi-client access, replication, Studio | [Getting started](../getting-started/index.md) |
| A browser needs cross-partition analytics | **Refused by design.** Use a named query whose own `where` takes the caller's partitions as an `in` parameter (its `execute` statement pins them to the caller), or an MQ over the whole universe | Arbitrary cross-partition scans from a browser | [`crossPartitionAccess` on the data-plane listener](browser-tier-read-limits.md#crosspartitionaccess-on-the-data-plane-listener) |
| You already have an application | Start from the existing-app branch below | Nothing — it is the same destination | [Adoption](adoption.md) |

---

## Adopting an existing application

If the application already exists, the destination is identical — you just arrive by deleting rather than by not building. The verdicts:

| Existing hop | Verdict | Why |
|---|---|---|
| **Read gateway / BFF** | **Delete** | It does not change the data, and it does not change the trust. Replace with named queries. Keep it for cross-service aggregation, third-party calls, and workflow |
| **Streaming relay** | **Delete** on a current build | Paged snapshots, `gap` + `resume_from`, `re_auth`, `SLOW_CONSUMER`, and authorization-class fan-out all shipped. Check [capacity](adoption.md#capacity-what-changes-when-the-relay-is-gone) first — you lose the relay's fan-out |
| **Ingest / normalization worker** | **Shrink**, sometimes delete | Checks + derived + route move in. Anything resolving an identifier against another system, quarantining and notifying, or needing a loop stays |
| **Auth proxy** | **Delete the user-facing half** | Sign-in, refresh, sign-out are data-plane endpoints designed to be called from a browser. Keep the flows that need a key server-side, and **do not** delete JWT validation in the services that remain |

Migration order — each step independently shippable and independently revertible:

1. Upgrade, and check the deliberate breaks on the trusted surface against your current usage.
2. **Move the schema into a file** (`schema export` → git → `diff` on every PR → `apply` on merge). Everything after this depends on it.
3. Turn on the data-plane listener behind your existing edge, on its own hostname, and **prove** the isolation.
4. Open named queries to the browser **one at a time**, by `execute` statement — and if the table is user-scoped, with its `where` in the same change.
5. Make the diff of `aouda.json` and `aouda.schema.json` a reviewed artifact **now**, while there is one named query to approve rather than ten.
6. Author named queries and switch reads over behind a flag; run both and compare.
7. Move ingest normalization that passes the decision test, having first decided where rejected rows go.
8. Move streaming, subject to the capacity arithmetic, building the direct path while the relay still runs.
9. Move browser auth to direct data-plane calls; keep the flows that need a key server-side.
10. **Delete — in separate commits from the construction.** Never delete a relay and build its replacement in the same change.

**Read [Adopting Aouda in an existing application](adoption.md) for the full treatment**: the SDK coverage matrix (which capabilities have a typed method versus wire-only — planning as if everything does is the most common way an adoption plan goes wrong), the capacity arithmetic for losing the relay's fan-out, the complete adoption checklist, and a troubleshooting table for the migration itself.

---

## Rules for AI agents

If you are an AI agent writing an application against Aouda, this section is your contract. If you are a human, this is the section to point your agent at.

### Reading order

1. **This page** — the build path and the boundaries.
2. [What a browser-tier read cannot do](browser-tier-read-limits.md) — the refusal list. Its tables are generated from the validators that enforce them, so it cannot drift. **Read this before designing any screen.**
3. [Named queries and mutations](named-queries.md) — the authoring reference you will use most.
4. [Division of responsibility](division-of-responsibility.md) — the test for whether code belongs in a service.
5. [Direct client access](direct-client-access.md) — listeners, keys, quotas.
6. [Data authorization](../auth/authorization.md) — pick a mode per table.
7. [HTTP API](../reference/http-api.md) — the wire truth when a field name is in doubt.
8. [Quick start for AI agents](../ai/quick-start.md) — if you need a database running in one command first.
9. [Local CLI testing (agents)](../ai/local-cli-testing.md) — throwaway server + traps (`start -h`, data-plane allowlist, CorsOrigins, schema shape) before you burn a session on a wrong port or `POST /query`.

### Hard rules

| Do | Never |
|---|---|
| Put every table, query, mutation, and MQ in `aouda.schema.json` | Look for a runtime registration endpoint — there is none, by design |
| Give every named query an explicit `select` | Use `*`, or select a column the screen does not render |
| Give every named query a capped `limit` | Rely on a default page size |
| Pass schema names as string literals | Guess a name that is not in `aouda.schema.json` |
| Make subscriptions collection-shaped with a capped list parameter | Subscribe once per row |
| Write an `execute` statement for **every** named query a browser runs | Assume a query is reachable because it exists — the default is no statement, fail-closed |
| Write the statement's `where` in the same change for any user-scoped table | Leave a user-owned table readable by every signed-in user |
| Ship no key in client code | Put any `aouda_` key anywhere a browser can reach — grep the bundle, do not assume |
| Use the batch envelope for independent panels, joins for dependent ones | Fire N independent executes on page load |
| Push row validation into `checks` and normalization into `derived` | Validate only in the client, or in one of several callers |
| State that `conflate` is a no-op on insert-only streams | Recommend `conflate` for a tick feed or event log |
| Read an aggregate MQ by its aggregates' `as` names (`high`, `open`) | Read internal state columns (`_max_bid`, `_first_open_val`) |
| Run `aouda plan` and `policy explain` before declaring done | Widen a `select` or a statement without reading its diff |
| Say "not shipped" and link the alternative | Invent a SQL surface, a hosted OAuth login page, or full-text search. (`ifParam`, `orderByChoices`, cursor paging with `after`, an expression in `orderBy`, `collapse_inserts`, computed MQ outputs, `group.pick` results, and a named query's declared `group` **are** shipped — do not list them as absent) |

### Per-screen decision procedure

For each screen or feature, in order:

1. **Is the data already in a table?** If not, step 1 of the build sequence.
2. **Can the read be expressed as one definition** — one table plus ≤ 3 joins, an explicit `select`, a capped `limit`, values as parameters? If yes, write a named query. If it needs a grouped aggregate, declare a `group` in the definition (**BL-796, 0.3.0**); if the rollup must stay current as rows arrive, or be subscribed to, write a materialized query and read *that*. If it needs a lookup, a loop, or an outbound call, it is a service.
3. **Does the screen need a total?** Add `count: true`. If apply rejects it with `NAMED_QUERY_COUNT_UNBOUNDED`, the definition's cost is not bounded — cover the partition keys or drop the count. Do not add a count endpoint.
4. **Does it need to update live?** Subscribe by name, collection-shaped. If the table is insert-only, do not reach for `conflate` — it holds value updates only. Model a latest-per-key MQ (a `group.pick` of one row) and subscribe to that: it bounds the grid to one row per key, and its in-place updates carry `prev`, so `conflate` can throttle them.
5. **Is the data user-scoped?** Put the condition in the `where` of the `execute` statement and verify with `policy explain`. Never filter by identity through a parameter — identity is read from the principal and is never an argument. Stamp it with `"derived": { "identity": "subject" }` and, when read scope and write scope differ, write one statement per action.
6. **Does it write?** Named mutation, with the row rules as `checks` on the table.
7. **Re-run the checks.** `schema validate`, `schema diff`, `aouda plan`, `policy explain`.

### The error contract

Errors are structured and designed to be acted on programmatically:

```json
{
  "error": "TABLE_NOT_FOUND",
  "message": "Table 'Order' was not found.",
  "requestId": "req_01J..."
}
```

Branch on `error`; on a refusal of the credential or the policy, show its [`remedy`](../auth/whoami.md#remedy) to whoever can act on it; log `requestId`. Codes you should recognise without looking them up:

| Code | It means | Do |
|---|---|---|
| `NAMED_QUERY_SUBSCRIBE_REQUIRED` | You called table subscribe on the data plane | Use `namedQueries.subscribe(name, args)` |
| `QUERY_STAGE_NOT_SUBSCRIBABLE` | The definition holds a stage a standing result cannot: `joins`, `group`, `distinct`, a non-zero offset, `now()` | Split the view, or poll it — HTTP execute still works |
| `SUBSCRIPTION_LIMIT_EXCEEDED` | Item-shaped subscriptions | Make the definition take a capped list parameter |
| `IDENTITY_CONNECTION_LIMIT_EXCEEDED` (**BL-1383, 0.11.0**) | The identity already holds the maximum number of connections | Close unused sockets; do not retry in a loop |
| `SUBSCRIBE_RATE_EXCEEDED` (**BL-1383, 0.11.0**) | Subscribing faster than the per-identity bucket refills | Wait `retry_after_ms`; pace a reconnect replay |
| `429 IDENTITY_QUOTA_EXCEEDED` | Too many requests for one identity | Batch; honour `Retry-After`; then size the quota from measurement |
| `PARTITION_FILTER_REQUIRED` | The predicate does not pin every partition key | Add `eq`/`in` on each one — [the exact rule](browser-tier-read-limits.md#partition-filter-rule) |
| `NAMED_QUERY_UNCAPPED_LIMIT` | Missing `limit` at apply, or a `limit` parameter with no `max` | Add a numeric cap, or a `max` on the parameter |
| `QUERY_EXPR_TYPE` on a `param` | You parameterized a unit, a column, a function, or a direction | Not permitted, ever. Parameters are values only |
| `TRANSFORM_ROUTE_UNMATCHED` | A row matched no `route` | Declare a catch-all route to a quarantine table |
| `401 AUTH_CREDENTIAL_MISSING` | No credential on the admin listener, or on a subscription | A browser calls the data-plane; a backend sends its key to admin; sign in before subscribing |

### Self-verification checklist

Before reporting the work complete:

- [ ] Every table, query, mutation, and MQ is declared in `aouda.schema.json`; no imperative catalog call anywhere.
- [ ] `aouda schema validate` is clean.
- [ ] Every named query has an explicit `select`, a capped `limit`, and ≤ 3 joins.
- [ ] Every named query a browser runs has an `execute` statement, for `anonymous`, `signup` or a role.
- [ ] Every statement on a user-scoped table has a `where`, and `policy explain` was run for one principal per table class.
- [ ] No `aouda_` key appears in any client-delivered artifact — grepped, not assumed.
- [ ] Names are string literals from the schema; codegen is optional Args/Row types.
- [ ] Subscriptions are collection-shaped; the count per connection is well under 32.
- [ ] Independent panels use the batch envelope.
- [ ] `conflate` is not used on an insert-only stream, or its no-op is stated where used.
- [ ] `aouda plan` runs and is clean.
- [ ] No API, field, or capability was used that is not in the docs — anything absent was reported as absent, with the alternative.

---

## Anti-patterns

| Anti-pattern | Why it hurts | Do this instead |
|---|---|---|
| A read gateway that forwards a query and maps the result back | A deployable artifact that adds no trust, plus a second place the column list can drift | A named query |
| Hand-rolling WebSocket frames | You will reimplement snapshot paging, `gap`/`resume_from`, `re_auth`, and reconnect — badly | `namedQueries.subscribe` |
| A key in a frontend bundle | Anyone who reads the bundle holds it, and the admin listener is reachable if it ever escapes your network | No key: `anonymous`'s statements, then the user's session |
| One subscription per row, each with its own id | 32 per connection is reached at 32 rows; SDK sharing does not merge distinct arguments | A capped list parameter, one subscription per view |
| Ten independent executes on page load | Ten permits, and ten snapshots that can disagree | The batch envelope: one permit, one snapshot |
| `conflate` on a tick feed | Zero reduction, and a false sense that throttling is handled | A latest-per-key MQ, subscribed — it bounds rows per key, and `conflate` holds its updates |
| Raising `PermitLimit` because of a 429 | You have hidden the design problem and will find it again at scale | Measure, batch, then size the quota from the measurement |
| A five-way join in one definition | The cost cap is not a tuning knob; a view needing it is telling you to split | Split the view, or pre-aggregate with an MQ |
| A lookup table encoded as a `conditional` tree in `derived` | Unmaintainable, and it will outgrow the expression substrate | Keep the service — this is the case where a hop earns its place |
| An `execute` statement with no `where` now, the condition "in the next sprint" | Every signed-in user can read the table until that sprint happens | One change, both |
| Reviewing access after the queries exist | Ten findings approved at once means ten findings unread | Review both files from day one |
| Deleting a hop in the same commit that replaces it | You find out in production that something was load-bearing | Two commits, and exercise the rollback |
| Hand-editing `materializedQueries` into an existing file | The map is desired state; unlisted MQs are dropped | `schema export` first |
| Storing a date as a String | Loses comparison, ordering, and bucketing | `Timestamp` or `Date` — [Timestamp type](../reference/timestamp.md) |

---

## Production checklist

- [ ] `aouda.schema.json` is in git; `schema validate` is clean against **every** environment overlay.
- [ ] `schema diff` runs on every PR; `schema apply` runs on merge; neither is done by hand.
- [ ] `aouda plan` runs on every PR that touches `aouda.json`, and `policy explain` for one principal per table class.
- [ ] The admin listener is unreachable from outside the private network — **probed, not assumed**.
- [ ] `POST …/query` and `GET /api/databases` return 404 on the data-plane listener.
- [ ] No `aouda_` key in any client-delivered artifact — **grepped, not assumed**.
- [ ] Every statement `anonymous` or `signup` reaches is either on genuinely public data or has a `where`.
- [ ] `aouda policy explain` output for each table class is recorded in the deployment record.
- [ ] Every named query has an explicit `select`, a capped `limit`, and ≤ 3 joins.
- [ ] Subscriptions are collection-shaped; the measured count per connection is well under 32.
- [ ] Measured permits/minute per identity is recorded, and `PermitLimit` is set **from** that measurement.
- [ ] Independent panels use the batch envelope; dependent ones use joins.
- [ ] Rejected-row handling is defined for every table carrying a `check`, and every `route` set has a catch-all.
- [ ] `storageTemperature` and the memory budget are set deliberately, and sizing was checked against expected data volume.
- [ ] Backups are configured **and a restore has been performed** into a scratch database.
- [ ] Metrics and health probes are scraped; alerts exist for memory-budget pressure and replication lag.
- [ ] Tests cover at least one cross-tenant isolation case that must fail.
- [ ] Client, server, and Studio versions are a supported combination — [SDK compatibility](../clients/compatibility.md).

---

## Troubleshooting your first week

| Symptom | Cause | Action |
|---|---|---|
| `404 NAMED_QUERY_NOT_FOUND` for a query you can see in Studio | The browser-tier caller has no `execute` statement for it | Write the statement; `whoami?database=` shows what the caller holds |
| `401 AUTH_CREDENTIAL_MISSING` | No credential sent to the admin listener, or a subscribe before sign-in | Browser → data-plane; backend → admin with its key |
| `NAMED_QUERY_SUBSCRIBE_REQUIRED` | A subscribe that carries a query spec (`client.query(t)…subscribe(...)`) reached the data plane | `client.namedQueries.subscribe(name, args)` |
| `QUERY_STAGE_NOT_SUBSCRIBABLE` | The definition has joins, a `group`, `distinct`, a non-zero offset, or `now()` | Only the live path is restricted; HTTP execute still works. Split the view or poll it |
| `SUBSCRIPTION_LIMIT_EXCEEDED` | Item-shaped subscriptions (distinct arguments per row) × N clients | A capped list parameter, one subscription per view |
| `429 IDENTITY_QUOTA_EXCEEDED` on page load | N independent executes | Batch, honour `Retry-After`, then size `PermitLimit` from measurement |
| Socket closed with `SLOW_CONSUMER` | 1 MiB send buffer exceeded — the client cannot keep up | Conflate value updates, narrow the projection, or reduce the subscription's scope |
| `PARTITION_FILTER_REQUIRED` | The predicate does not pin every partition key. `in` **does** satisfy it; ranges and prefixes do not | Add `eq`/`in` on each partition key — [the exact rule](browser-tier-read-limits.md#partition-filter-rule) |
| `NAMED_QUERY_COUNT_UNBOUNDED` at apply | `count: true` on a join, a `distinct`, or uncovered partition keys | Cover every partition key with a required `eq`/`in`, or drop the count |
| `NAMED_QUERY_UNCAPPED_LIMIT` at apply | No numeric `limit`, or a `limit` parameter with no `max` | Add the cap: an integer, or a `max` on the parameter |
| `QUERY_EXPR_TYPE` at apply, at a `param` | A unit, column, function, or direction was parameterized | Not permitted. Write one definition per shape |
| `QUERY_FORM_RETIRED` at apply or on `/query` | A member of the earlier query shape (`table`, `selectExpr`, `limitParam`, a `WhereClause` `where`, …) | Write the spec form the message names |
| `SCHEMA_EXPR_UNKNOWN_FUNCTION` at apply | Unknown `call` fn, wrong arity, or a non-literal cast type | Names are lowercase and the list is closed — [call functions](insert-transforms.md#call--string-and-rounding-functions) |
| Every MQ disappeared after an apply | `materializedQueries` present but incomplete — the map is desired state | `schema export` first; omit the map entirely to leave MQs unmanaged |
| Rows silently vanished after adding `route` | Change events follow storage, not the request | Query the target table, or use `tee` if you meant to keep both |
| A whole batch was rejected for one bad row | A failed `check` fails the batch, by design | Pre-validate, or route suspect rows to quarantine. The row index is not on the error today |
| `conflate` changed nothing | Insert-only stream — it holds value updates only | A latest-per-key MQ, subscribed: one row per key, and its updates (with `prev`) conflate |
| Aggregate MQ columns are `_max_bid`, not `high` | Reading internal state columns | Read by the aggregate's `as` name; re-apply if the result schema is stale |
| Studio shows a connect error | Studio is pointed at the data-plane listener | Studio uses the **admin** URL |
| Ingest throughput fell after adding transforms | Write amplification on small batches | Batch size is the tuning parameter; avoid stacking tees on a hot path |
| `MEMORY_BUDGET_EXCEEDED` / 503 with `Retry-After` | The RSS ceiling is doing its job | [Sizing memory and WAL](sizing.md); raise the budget deliberately or demote a table. If the message says **refused by the server-level budget** (**BL-737, 0.2.0**), the database's own budget had room — raising it will not help; the message lists what holds the server's budget by category. Honour `Retry-After` either way |
| `SCHEMA_EVOLUTION_FORBIDDEN` (409; it was `DECLARATIVE_SCHEMA_DDL_FORBIDDEN`, 400) | The table's `schemaEvolution` is `declarative` (the default of a table created without a setting, and of every table a schema file declares), and the call is HTTP DDL, or a write naming a column the table lacks — often a C# row type with a property the table does not have | Change the schema file and re-apply, or release the table: `PUT …/tables/{name}/options` with `{"schemaEvolution": "inferred"}` (`manage`). See [Schema evolution](schema.md#schema-evolution) |
| `BULK_LOAD_SCHEMA_CHANGED` (409) | A column a bulk load pinned at `:begin` changed type or was dropped before `:commit`, or the table's primary key changed (`details` is `table` alone; the message names both keys), or a column it pinned was made `unique`, given a `references`, a new `derived` expression or `autoIncrement`; nothing of the job is visible | Begin the load again |
| `PARTITION_KEY_FIXED` (**BL-1199, 0.9.0**) | A drop or rename of a partition-key column, or a schema document that changes a table's `partitionKey` / `partitionFunction` — the key is fixed when the table is created. Nothing was applied. | Keep the key column in the document. To change a key, drop and re-create the table |

---

## What Aouda will not do for you

Two lists. The first is *not yet*; the second is *not ever*, on purpose.

### Not in this release

| Not shipped | Do this instead |
|---|---|
| A caller-chosen sort expression on the data plane | The definition lists the permitted orders (`orderByChoices`); the caller picks an index |
| Ad-hoc aggregates built by the caller on the data plane | Declare a `group` in the named query (**BL-796, 0.3.0**), or an aggregate MQ read through a named query when it must be live or subscribed |
| Subscribe by name for definitions using joins, a `group`, or `distinct` | HTTP execute plus polling, or split the view |
| The failing row index on a rejected batch | The error names the check; pre-validate or quarantine |
| A hosted OAuth 2.0 authorization server (login page, social login, third-party consent); token introspection | Aouda email/password (+ MFA); for native apps, native sign-in through the browser (PKCE, **NativeClients, 0.4.0**); or a backend holding a key |
| Password reset / MFA methods on the client SDKs | The HTTP endpoints exist — call them directly |
| A SQL query surface | The query builder (`client.query(...)`, `Query.From(...)`), or named queries |
| Full-text search | A stored `derived` normalized column plus prefix/`in` predicates |
| Graph traversal and vector search from `@aouda/client` | The .NET client or the engine API |
| An MCP server | {{ site.data.positioning.mcp }} Until then: the CLI, the HTTP API or an SDK. `@aouda/client` carries tool definitions for cluster operations that a host can register itself; they are not a server |
| Bare internet exposure with no edge | A thin edge — TLS, WAF, CDN |

Anything above that you need should be raised rather than worked around silently; several are actively in progress. The refusal list that is generated from the enforcing validators — and therefore cannot go stale — is [What a browser-tier read cannot do](browser-tier-read-limits.md).

### Deliberately not a database concern

Files and images (use object storage, keep the key in a column). Background jobs and queues. Outbound calls to third parties. Workflow and saga orchestration. Anything needing a loop, a retry policy, or a lookup against another system. These are the cases where a hop **does** add trust, which is exactly why they stay in a service — see [Division of responsibility](division-of-responsibility.md). A database that tried to absorb them would be a worse database and a worse application server.

---

## Related

**The mechanisms**
- [Named queries and mutations](named-queries.md) — authoring, execute, batch, subscribe by name, optional types
- [Direct client access](direct-client-access.md) — listeners, key types, quotas, thin-edge topology
- [What a browser-tier read cannot do](browser-tier-read-limits.md) — the generated refusal list
- [Insert-time transforms](insert-transforms.md) — `derived`, `checks`, `route` / `tee`, failure semantics
- [Materialized queries](materialized.md) — latest-per-key, aggregate, filter and top-N results derived from a spec, incremental maintenance
- [Division of responsibility](division-of-responsibility.md) — the hop test

**Schema and governance**
- [Schema management](schema-management.md) · [Schema lifecycle](schema.md) · [Schema CI/CD](schema-cicd.md) · [Plan](plan.md) · [Declared access](declared-access.md)
- [Partitioning and multi-tenancy](partitioning.md) · [Time-series and clustering](time-series.md) · [Timestamp type](../reference/timestamp.md)

**Auth**
- [Auth and Authorization](../auth/index.md) · [Architecture patterns](../auth/architecture.md) · [Setup and flows](../auth/setup.md) · [Data authorization](../auth/authorization.md) · [Client integration](../auth/client-integration.md) · [Email, SMS & notifications](../auth/notifications.md) · [Reference](../auth/reference.md)

**Reads, writes, and streaming**
- [Query execution](query.md) · [Bulk mutations](bulk-mutations.md) · [Bulk load](bulk-load.md) · [Real-time streaming](real-time.md) · [Graph and vector](graph-vector.md)

**Operations**
- [Hot/cold storage](hot-cold.md) · [Sizing memory and WAL](sizing.md) · [Write path durability](write-durability.md) · [Storage and persistence](storage.md) · [Primary key indexing and memory](pk-indexing.md)
- [Backup and restore](backup.md) · [Replication and clustering](replication.md) · [Server and multi-database](server-multi-database.md) · [Server configuration](server-configuration.md)
- [Studio](studio.md) · [Cloud and Hub](cloud-hub.md) · [Deployment](../deployment/index.md) · [Kubernetes and Helm](../deployment/kubernetes.md)

**Clients, testing, and reference**
- [TypeScript client](../clients/typescript.md) · [SDK compatibility](../clients/compatibility.md) · [Distribution and licensing](../clients/distribution.md)
- [Testing](../getting-started/testing.md) · [Testing and DX](testing-dx.md) · [Getting started](../getting-started/index.md)
- [HTTP API](../reference/http-api.md) · [Changelog](../CHANGELOG.md)

**Worked end-to-end use case**
- [Market data and stock quotes](market-data.md) — quotes, OHLC candle MQs, partitioning, row conditions, watchlists

**Existing applications**
- [Adopting Aouda in an existing application](adoption.md) — SDK coverage matrix, capacity arithmetic, full migration order and checklist
