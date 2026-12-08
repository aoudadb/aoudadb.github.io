---
title: "Local CLI testing (agents)"
parent: "AI Agents"
nav_order: 2
---

# Local CLI testing for AI agents

**When:** you need a live Aouda engine (schema apply, data-plane, keys) and must not disturb an existing local or lab server.

**Not this:** in-process tests with `Aouda.Testing` ([Getting started — Testing](../getting-started/testing.md)), or a human's long-lived `aouda start --port 5433` workspace. Prefer unused ports and a throwaway `--data-dir` under the OS temp folder.

Pin the CLI to the version your project expects (example below uses **0.1.9**). Check `aouda --version` before assuming flags.

---

## Working recipe

```powershell
# 1. Match the pin. `aouda start -h` / `--help` print flags and do not bind.
dotnet tool uninstall -g Aouda.Cli -ErrorAction SilentlyContinue
dotnet tool install -g Aouda.Cli --version 0.1.9
aouda --version   # expect Aouda 0.1.9 (or your pin)

# 2. Own ports + own data dir. Pick free ports; do not reuse a maintainer's or lab map.
$dd = Join-Path $env:TEMP "aouda-agent-probe"
$admin = 26133
$data  = 26134
Start-Process aouda -ArgumentList @(
  "start","--port","$admin","--bind","127.0.0.1","--data-dir",$dd,
  "--data-plane-bind","127.0.0.1:$data"
) -WindowStyle Hidden
# wait until GET http://127.0.0.1:26133/health and :26134/health return 200

# 3. Fresh store → init creates the admin on THIS server.
# --admin-password never appears on the command line — pipe it, e.g. printf '%s' "$PW" | aouda init ...
printf '%s' … | aouda init --server http://127.0.0.1:26133 --admin-email … --admin-password-stdin --json
# save accessToken; do not print it. Then:
aouda databases create -n auth --kind auth -s http://127.0.0.1:26133 -t <token> --json
# the response has no key. A principal and its key are declared, or minted on the principal.

# 4. Schema: HTTP body { "schema": <doc>, "options": { "allowDestructive": true } }
#    or `aouda schema apply -s … -d … -f aouda.schema.json`.
#    Named-query names: string literals from aouda.schema.json (codegen Args/Row is optional).

# 5. Data-plane reads: POST …/named-queries/{name}/query — not POST …/query.
# 6. Stop only this process:
aouda stop -s http://127.0.0.1:26133 --force
```

On bash/zsh the same flags apply (`aouda start --port … --data-dir … --data-plane-bind …`). Always pass `-s http://127.0.0.1:<your-admin-port>` to `stop`.

---

## Two local servers at once

`aouda start`, `stop`, `status` and `doctor` keep one state file per user, so a second local server collides with the first. Give each its
own directory with `--state-dir <dir>` (or `AOUDA_STATE_DIR`; the flag wins) on **every** command that should see it, e.g.
`aouda start --state-dir $dd/state ...` and `aouda stop --state-dir $dd/state` (**BL-1587, 0.16.0**).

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
| `aouda stop` without Bearer | HTTP `stop` is **401**. Kill the recorded PID with `aouda stop -s http://127.0.0.1:<port> --force`. Do not expect unauthenticated HTTP shutdown. |
| `aouda stop` without `-s http://127.0.0.1:<your-port>` | Can target the wrong process / URL |
| Sign in / init against someone else's running server | Wrong admin, wrong data; init is for **this** server's setup mode |
| `POST /api/databases/{db}/query` on the **data-plane** | **404 by design.** Execute `POST /named-queries/{name}/query` (or batch). Ad-hoc query is admin-listener only. |
| `partitionKey: 1` (or a bare number) on a column | `INVALID_REQUEST`. Table-level: `"partitionKey": [{"column":"Ticker"},{"column":"Source"}]`, `"clusterColumns": ["Time"]` |
| A named query written as a top-level `table` / `where` / `select`, or its `where` as a JSON **array** or an `{ "and": [ … ] }` object | `400 QUERY_FORM_RETIRED` naming the member (**Query-3, next train**). A definition is `{ "spec": { "from": …, "where": <expression>, "select": […], "limit": … }, "params": … }`; the `where` is an expression, `{ "type": "call", "fn": "and", "args": [ … ] }`, and a join's `on` is `[{ "left": <expression>, "right": <expression> }]` |
| A `limit` or `offset` that is a `param` whose declaration has no `max` | Schema apply fails: `NAMED_QUERY_UNCAPPED_LIMIT` |
| Treat query `data` as an array of row objects | Default body is **columnar**: `columns` + `data` + `rowCount` |
| Data-plane CORS as an indexed env key (`…CorsOrigins__0=…`) or a JSON **array** | `CorsOrigins` is a **single string** (comma-separated origins). Indexed/`__0` binding can crash Kestrel on 0.1.9 |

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
