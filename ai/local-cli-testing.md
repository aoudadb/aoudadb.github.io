---
title: "Local CLI testing (agents)"
parent: "Operating Aouda with an agent"
nav_order: 2
---

# Local CLI testing for AI agents

**When:** you need a live Aouda engine (schema apply, data-plane, keys) and must not disturb an existing local or lab server.

**Not this:** in-process tests with `Aouda.Testing` ([Getting started — Testing](../getting-started/testing.md)), or a human's long-lived `aouda start --port 5433` workspace. Prefer unused ports and a throwaway `--data-dir` under the OS temp folder.

The commands below were run in order, as written, against Aouda 0.20.1. They are bash; the same flags work in any shell.

---

## Working recipe

Pin the CLI to the version your project expects (`--version`), and look at what you got before you assume a flag:

<!-- snippet: probe bash -->
```bash
dotnet tool install -g Aouda.Cli
aouda --version
```

Start it on ports nobody uses, with a data directory and a state directory of its own. Do not take a port from a map of somebody else's servers:

<!-- snippet: probe server ready=http://127.0.0.1:26133/ready -->
```bash
ASPNETCORE_ENVIRONMENT=Development aouda start --port 26133 --bind 127.0.0.1 --data-plane-bind 127.0.0.1:26134 --data-dir ./probe-data --state-dir ./probe-state --dev-admin
```

Run it as a background process and keep its standard output: `--dev-admin` prints one line there, `AOUDA-DEV-ADMIN email=… password=… key=aouda_…`,
and there is no password to invent ([Development admin](../guides/development-admin.md)). When `GET /ready` answers `200`:

<!-- snippet: probe bash expect=_serverauth/ -->
```bash
export AOUDA_SERVER=http://127.0.0.1:26133
export AOUDA_TOKEN=<key>        # the key= value of the line above
aouda whoami
aouda databases create --name probe
```

Apply a schema with `aouda schema apply --file aouda.schema.json --database probe`. The first port is the admin listener, for everything
you do as the operator. The second is the data plane, for what a browser does: it runs [named queries](../guides/named-queries.md) by name.

When you are done, stop this server and no other, then delete the two directories:

<!-- snippet: probe bash -->
```bash
aouda stop --state-dir ./probe-state --force
```

`aouda stop` asks the server over HTTP and sends no credential, so it prints the server's `401`. With `--force` it then stops the process that
the state directory records; without it, the server keeps running and the command exits `1`.

---

## Two local servers at once

`aouda start`, `stop`, `status` and `doctor` keep one state file per user, so a second local server collides with the first. Give each its
own directory with `--state-dir <dir>` (or `AOUDA_STATE_DIR`; the flag wins) on **every** command that should see it, e.g.
`aouda start --state-dir ./probe-state ...` and `aouda stop --state-dir ./probe-state --force`.

A start whose state file names a running server ends `aouda start: START_ALREADY_RUNNING: … (exit status 1)`; give it its own
`--state-dir` rather than deleting another agent's file. A state file that names a process which has exited, a reused pid or a
**zombie** (exited, not reaped by its parent — a test harness that never waits on its child) is not a running server: the start prints
one line saying so and goes on, and `stop`, `status` and `doctor` read it the same way. A state directory that cannot be written is a
warning, not a failed start; `aouda stop` then does not find that server by itself. Every failed start ends
with one coded line, the last on standard error ([codes](../reference/cli.md#start)): an agent can match
`^aouda start: [A-Z_]+:` rather than read a stack trace.

## Do not (engine / CLI traps)

| Action | What happens |
|--------|----------------|
| `aouda start -h` / `aouda start --help` | Print start help (flags such as `--port`, `--data-dir`) and **do not** bind a port or create `./data`. |
| `aouda stop` without `--force` | **401**, exit `1`: the command sends no credential, and `AOUDA_TOKEN` does not change that |
| `aouda stop --force` without the `--state-dir` you started with | It reads the user's default state file, which can name another server |
| Sign in / init against someone else's running server | Wrong admin, wrong data; init is for **this** server's setup mode |
| `POST /api/databases/{db}/query` on the **data-plane** | **404 by design.** Execute `POST /named-queries/{name}/query` (or batch). Ad-hoc query is admin-listener only. |
| `partitionKey` on a column | `SCHEMA_UNKNOWN_MEMBER`. It belongs to the table: `"partitionKey": [{"column":"Ticker"},{"column":"Source"}]`, `"clusterColumns": ["Time"]` |
| A named query written as a top-level `table` / `where` / `select`, or its `where` as a JSON **array** or an `{ "and": [ … ] }` object | `400 QUERY_FORM_RETIRED` naming the member. A definition is `{ "spec": { "from": …, "where": <expression>, "select": […], "limit": … }, "params": … }`; the `where` is an expression, `{ "type": "call", "fn": "and", "args": [ … ] }`, and a join's `on` is `[{ "left": <expression>, "right": <expression> }]` |
| A `limit` or `offset` that is a `param` whose declaration has no `max` | Schema apply fails: `NAMED_QUERY_UNCAPPED_LIMIT` |
| Treat query `data` as an array of row objects | Default body is **columnar**: `columns` + `data` + `rowCount` |
| Data-plane CORS as an indexed env key (`…CorsOrigins__0=…`) or a JSON **array** | `CorsOrigins` is a **single string** (comma-separated origins). `aouda plan` reports the indexed form as `CONFIGURATION_INVALID` |

### CORS shape (correct)

```json
{
  "Aouda": {
    "Listeners": {
      "DataPlane": {
        "Bind": "127.0.0.1:26134",
        "CorsOrigins": "https://app.example.com"
      }
    }
  }
}
```

Compose / env (one string, not `__0`):

```text
Aouda__Listeners__DataPlane__CorsOrigins=https://app.example.com
```

---

## Schema and execute reminders

- Apply envelope wraps the document: `{ "schema": { … }, "options": { "allowDestructive": true } }`. A bare table map is not the HTTP body.
- Browser / data-plane callers execute by **name** (string literal from the schema). See [Named queries](../guides/named-queries.md) and [Direct client access](../guides/direct-client-access.md).
- For product-shaped examples (watchlist, latest quote per key, candles), see [Market data](../guides/market-data.md) and `examples/p40-browser-tier/` (the watchlist and the candles are declared on a `spec`).

---

## Related

- [Quick start for AI agents](quick-start.md) — minimal connect / insert path
- [How to build apps](../guides/build-apps.md#rules-for-ai-agents) — hard rules once a server exists
- [Server configuration](../guides/server-configuration.md) — ports, data-dir, env naming
- [HTTP API](../reference/http-api.md) — wire truth for apply / named-query execute
