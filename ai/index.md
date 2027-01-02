---
title: "Operating Aouda with an agent"
nav_order: 6
has_children: true
description: "The loop an AI agent runs to operate Aouda: declare, plan, apply, check access, act on a refusal, read memory and materialized-query status"
---

# Operating Aouda with an agent

An agent operates Aouda through files and a command line. What exists and who may read it is declared in files that go through review.
`aouda plan` says what a change would do before anything is applied. A refusal carries a code, and an access refusal says what would fix
it. This page is that loop, with commands that were run in order, as written, against Aouda 0.20.1.

Three other pages for agents:

- **No database running yet?** [Quick start for AI agents](quick-start.md).
- **Writing an application?** [Rules for AI agents](../guides/build-apps.md#rules-for-ai-agents), in the build guide.
- **Need a throwaway server beside another one?** [Local CLI testing](local-cli-testing.md).

{{ site.data.positioning.mcp }} Until then an agent uses the CLI, [HTTP](../reference/http-api.md) or an SDK.

## The loop

| Step | Command | What it answers |
|---|---|---|
| 1. Declare | edit `aouda.json` and the schema file | |
| 2. Plan | `aouda plan` | Would a server refuse this? Runs with no server, and with `--skip-secrets` where the secrets are not mounted |
| 3. Plan against the server | `aouda plan --server` | What would change there? |
| 4. Apply | `aouda reload` | Applies the server's own files, or refuses and changes nothing |
| 5. Check access | `aouda policy explain`, `aouda whoami` | May this principal do this, and why? |
| 6. Watch | memory and materialized-query status over HTTP | Is anything waiting, refused or behind? |

Exit codes are the interface: `0` clean, `1` refused, `2` something would change (`plan --server`) or did change (`reload`). The full lists are
in the [CLI reference](../reference/cli.md#plan).

## 1. Declare

The example is an app with tenants: a table of orders, a total for each tenant that the server keeps current, a named query for the latest
orders, and a role that reads its own tenant's rows. You need the CLI ([how to get it](quick-start.md)); the commands are bash.

Save the schema as `app.aouda.schema.json`:

<!-- snippet: operate file path=app.aouda.schema.json -->
```json
{
  "$schema": "https://aoudadb.github.io/schemas/aouda-schema.v1.json",
  "database": "app",
  "tables": {
    "orders": {
      "columns": {
        "id":     { "type": "Int64", "primaryKey": 1 },
        "tenant": { "type": "String" },
        "amount": { "type": "Int64" }
      }
    }
  },
  "materializedQueries": {
    "orders_by_tenant": {
      "spec": {
        "from": { "table": "orders" },
        "group": {
          "by": [ { "expr": { "type": "colRef", "col": "tenant" } } ],
          "aggregates": [
            { "fn": "sum", "arg": { "type": "colRef", "col": "amount" }, "as": "total" }
          ]
        }
      }
    }
  },
  "namedQueries": {
    "orders.recent": {
      "spec": {
        "from": { "table": "orders" },
        "select": [
          { "expr": { "type": "colRef", "col": "id" } },
          { "expr": { "type": "colRef", "col": "tenant" } },
          { "expr": { "type": "colRef", "col": "amount" } }
        ],
        "orderBy": [ { "expr": { "type": "colRef", "col": "id" }, "descending": true } ],
        "limit": 20
      }
    }
  }
}
```

Save the databases and the access rules as `aouda.json`. The role names the table **and** the maintained result: a result has access rules of its
own and does not inherit its source's ([who may read a result](../guides/materialized.md#232-who-may-read-a-result-its-own-statements)).

<!-- snippet: operate file path=aouda.json -->
<!-- declaration-example -->
```json
{
  "$schema": "https://aoudadb.github.io/schemas/aouda-declaration.v1.json",
  "version": 1,
  "databases": {
    "auth": {
      "kind": "auth",
      "roles": {
        "member": {
          "description": "Reads its own tenant's orders and total",
          "statements": [
            {
              "actions": ["read"],
              "resources": ["app/table/orders", "app/table/orders_by_tenant"],
              "where": { "and": [ { "column": "tenant", "op": "in", "principal": "attributes.tenant" } ] }
            }
          ]
        }
      },
      "principals": {
        "acme-dashboard": { "roles": ["member"], "attributes": { "tenant": ["acme"] } }
      }
    },
    "app": { "kind": "data", "authDatabase": "auth", "schema": "app.aouda.schema.json" }
  }
}
```

## 2. Plan

Install the CLI and plan the files. `--env dev` also reads an overlay, `aouda.dev.json`, once there is one:

<!-- snippet: operate bash expect=SETUP_MODE_EXPECTED expect=STATEMENT_RESOURCE_UNKNOWN -->
```bash
dotnet tool install -g Aouda.Cli
aouda plan --declaration aouda.json --env dev
```

It exits `0`, says that the overlay does not exist yet, and gives two warnings. `SETUP_MODE_EXPECTED` says that no operator is declared; `--dev-admin` supplies one below, and a real
deployment [declares one](../guides/declared-access.md#who-operates-the-server). `STATEMENT_RESOURCE_UNKNOWN` says that `orders_by_tenant` is not
a declared table. It is a declared materialized query, which the offline plan does not look up; that matters for the gate
([below](#what-the-gate-does-not-catch)).

Start a development server on the same files. Port 5433 is for you as the operator; 5434 is the
[data plane](../guides/direct-client-access.md), which is what a browser reaches:

<!-- snippet: operate server ready=http://localhost:5433/ready -->
```bash
ASPNETCORE_ENVIRONMENT=Development aouda start --declaration aouda.json --env dev --port 5433 --data-plane-bind 127.0.0.1:5434 --data-path ./data --dev-admin
```

It stays in the foreground and prints one line, `AOUDA-DEV-ADMIN email=… password=… key=aouda_…`. In a second shell, in the same directory:

<!-- snippet: operate bash expect=_serverauth/ -->
```bash
export AOUDA_SERVER=http://localhost:5433
export AOUDA_TOKEN=<key>        # the key= value of the line above
aouda whoami
```

## `aouda plan` as a merge gate {#merge-gate}

An agent is asked to show the latest orders on a public page. A caller with no credential is the principal `anonymous`, and named queries are what it can
run. The agent gives it `execute` on the query and forgets the condition. Save that change as `aouda.dev.json`:

<!-- snippet: operate file path=aouda.dev.json -->
```json
{
  "databases": { "auth": { "principals": { "anonymous": {
    "statements": [ { "actions": ["execute"], "resources": ["app/query/orders.recent"] } ]
  } } } }
}
```

<!-- snippet: operate bash expect=AUTH_PUBLIC_UNRESTRICTED expect=exit=1 -->
```bash
aouda plan --declaration aouda.json --env dev || echo "exit=$?"
```

```text
error    AUTH_PUBLIC_UNRESTRICTED  …/aouda.dev.json  /databases/auth/principals/anonymous/statements/0
         principal:anonymous#0 would let unauthenticated or self-signed-up callers reach app/table/orders without a row condition, while role:member#0 restricts it with a where (ADR 0071 D-9).
         also: …/aouda.json  /databases/auth/roles/member/statements/0
         fix:  Give the public statement the same row condition, or mark it "unrestricted": true if every row is meant to be public; manage is never public (ADR 0071 C-11).
```

The finding names both statements, the table behind the query, and what to do. The server runs the same check, so a change that skips the gate still does not land:

<!-- snippet: operate bash expect=AUTH_PUBLIC_UNRESTRICTED expect=nothing expect=exit=1 -->
```bash
aouda reload --key-env AOUDA_TOKEN || echo "exit=$?"
```

It ends `refused: 1 error; nothing was changed.` A start on these files is refused too. The
[access API](../reference/http-api/access.md#access-routes) refuses the statement as well: with `409 DECLARED_IN_CONFIGURATION` here, where the file
declares `anonymous`, and with `400 AUTH_PUBLIC_UNRESTRICTED` and the remedy `add-where` on an auth database that no file declares.

**In CI**, make the offline plan a required check. It needs the files and no secret:

```bash
aouda plan --declaration deploy/aouda.json --env prod --skip-secrets
```

A plan reads the base file and the one overlay that `--env` names. The mistake above is in an overlay, so a plan without `--env dev` does
not see it: run the plan once for each environment you deploy. A complete workflow, with the second plan against a running server, is in [A CI job](../guides/plan.md#a-ci-job-aouda-plan-on-every-pull-request).

### What the gate does not catch

The check answers one question: does a public statement with **no condition at all** reach a table that another statement restricts?
Public means `anonymous`, `signup` and the roles they hold. Each change below was planned, and reloaded where the plan let it through.

**Nothing refuses these.** The offline plan exits `0`. The plan with `--server` exits `2` and names the role or principal that changes, not
whether it widens access, and a reload applies it:

| The change | What it opens |
|---|---|
| A role or a signed-in principal is given more: a `where` removed, a statement added | what the new statement says |
| A public statement whose condition is true for every row, such as `id` `isNotNull` | every row. The check asks whether there is a condition, not what it says |
| A public `execute` **with** a condition on a named query that **joins** a restricted table | every row of the joined table that the query returns: the condition filters the query's main table only (BL-2208). Put the condition in the query |
| A public statement on a materialized **result** that no statement restricts, though its source is restricted | every row of the result, for example every tenant's total. A result does not inherit its source's rules |
| A public statement on a table that no statement restricts, or whose only restriction goes in the same change | every row |
| A public statement marked `"unrestricted": true` | every row, on purpose |

**Only the server refuses these.** The offline plan exits `0`; `plan --server` exits `1` with `AUTH_PUBLIC_UNRESTRICTED`, and `reload` refuses:

| The change | Why the offline plan does not see it |
|---|---|
| A public statement on a **result** that is restricted, or on a named query over it | it does not look up declared materialized queries (BL-2206); at most the warning `STATEMENT_RESOURCE_UNKNOWN` names the result |
| A public statement on a restricted table that the server has, in a database that declares no `schema` | it does not know which tables the database has |

So use both plans, and keep a person on the diff of `aouda.json` and of the schema file: require a review for both, and look for `anonymous`, `signup`,
`unrestricted`, and a `where` that disappears or says nothing. Run the plan with the operator's key in a job that the agent's branch cannot
change: a pull request that can edit the job can print its secrets. The embedded engine applies no access rules, so none of this applies to it.

## 3. Correct it and apply

The public page should show the demo tenant only. Replace `aouda.dev.json` with the same statement and its condition:

<!-- snippet: operate file path=aouda.dev.json -->
```json
{
  "databases": { "auth": { "principals": { "anonymous": {
    "statements": [ {
      "actions": ["execute"], "resources": ["app/query/orders.recent"],
      "where": { "and": [ { "column": "tenant", "op": "eq", "value": "demo" } ] }
    } ]
  } } } }
}
```

Ask the running server what it would change, then apply:

<!-- snippet: operate bash expect=anonymous expect=exit=2 expect=applied: -->
```bash
aouda plan --declaration aouda.json --env dev --server "$AOUDA_SERVER" --key-env AOUDA_TOKEN || echo "exit=$?"
aouda reload --key-env AOUDA_TOKEN || echo "exit=$?"
```

Both exit `2`: the plan lists `anonymous (auth): update [statements]`, and the reload says `applied: 1 change.` `aouda reload` reads the files
the server was started with, not the ones in your directory, so on a remote server deploy the files first. What a reload applies and what
needs a restart is in [Reload or restart](../guides/server-configuration.md#reload-or-restart).

Look at the result as the public does. Add one order for each of two tenants as the operator, then run the query with no credential:

<!-- snippet: operate bash expect='"rowsInserted":2' expect='"data":[[1],["demo"],[30]]' -->
```bash
curl -s -H "Authorization: Bearer $AOUDA_TOKEN" -H "Content-Type: application/json" \
  "$AOUDA_SERVER/api/databases/app/tables/orders/rows" \
  -d '{"database":"app","table":"orders","columns":["id","tenant","amount"],"data":[[1,2],["demo","acme"],[30,10]]}'
curl -s -H "Content-Type: application/json" -d '{}' http://127.0.0.1:5434/api/databases/app/named-queries/orders.recent/query
```

The answer has the demo tenant's order and not the other one.

What the file declares is changed in the file. The API refuses to change a declared principal, role or schema with
`409 DECLARED_IN_CONFIGURATION`, naming the file and the place in it. (An operator can still disable a principal or revoke a credential at once.)
**That does not cover what the file does not name.** A holder of an operator's key can create another principal or role through the API; it
lives beside the declared ones, and `plan --server` still answers that nothing would change. To find them, read `origins` in
[`GET /api/admin/declaration/export`](../reference/http-api/access.md), which marks each object `declared` or `runtime`. It is one more reason to keep that key from an agent.

## 4. Check who may do what

`aouda policy explain` answers from the files, with no server. Exit `0` is allowed and `2` is refused. `--row` tests one row of a `read`, `write` or `delete`:

<!-- snippet: operate bash expect=auth/anonymous expect=admitted expect=exit=2 -->
```bash
aouda policy explain --declaration aouda.json --env dev --as auth/anonymous --action execute --resource app/query/orders.recent
aouda policy explain --declaration aouda.json --env dev --as auth/acme-dashboard --action read \
  --resource app/table/orders --row '{"tenant":"acme"}'
aouda policy explain --declaration aouda.json --env dev --as auth/acme-dashboard --action read \
  --resource app/table/orders --row '{"tenant":"demo"}' || echo "exit=$?"
```

The first two exit `0` and the third `2`. The first prints the condition that applies. With `--row`, read the exit code or the line about the row: the first line says
only that the action is allowed on some rows. Run it for one principal of each kind and keep the output with the change. It knows declared principals only, and it cannot test a row of a
materialized result. For anything else ask the server: [`aouda whoami`](../auth/whoami.md) prints who a credential is and every statement it
holds, and never what the credential is.

## 5. When a call is refused

Branch on the code, never on the message. An access refusal has a `remedy`:

```json
{
  "error": "AUTH_POLICY_DENIED",
  "message": "auth/acme-dashboard may not write app/table/orders.",
  "remedy": {
    "kind": "grant",
    "principal": "auth/acme-dashboard",
    "statement": { "actions": ["write"], "resources": ["app/table/orders"] },
    "owner": "declaration"
  }
}
```

`owner: declaration` means the statement belongs in the file. **A remedy says what would make the call succeed, not that it should.** An
agent that applies every `grant` it is offered has no access rules left, so propose the change and let the review decide.

| The answer | What it means | What an agent does |
|---|---|---|
| `401` or `403` with a `remedy` | the credential or the policy ([every code](../auth/whoami.md#remedy)) | `whoami`, then the remedy: renew or fix the key, or propose the statement |
| `404` for a named query that exists, on the data plane | the caller may not run it. The server does not say which | check with `policy explain` |
| `409 DECLARED_IN_CONFIGURATION` | the object belongs to the declaration | change the file, then `aouda reload` |
| `503 MEMORY_BUDGET_EXCEEDED` or `WAL_CAPACITY_EXCEEDED`, with `Retry-After` | the server is short of memory or log now | wait that many seconds, then send it again. **On 0.20.1 one exception:** `WAL_CAPACITY_EXCEEDED` that goes on after the writers have stopped can be for good, although it still carries `Retry-After`. Then do **not** restart the server, which closes the database: take a full backup first and tell a person ([what to do, in order](../guides/sizing.md#when-writes-are-refused-and-do-not-come-back)) |
| `400 STATEMENT_TOO_LARGE`, no `Retry-After` | this statement cannot fit even on an idle server | do not retry: narrow the `where`, lower the `limit`, or split the write. **On 0.20.1 one exception:** a group-by refused this way shortly after a load can be answered a few seconds later; ask again until about 30 seconds after the load, and treat a refusal after that as final ([why](../guides/sizing.md#query-memory)) |
| `503 BATCH_PARTIALLY_APPLIED` or `500 WRITE_APPLIED_RESPONSE_FAILED`, no `Retry-After` | the write, or its first part, **was applied** | do not send it again as it is: `details` of the first counts the operations applied, so send the rest; after the second, read the data |
| `429 IDENTITY_QUOTA_EXCEEDED`, with `Retry-After` | one identity sent too many requests | wait, then batch |
| `503 SERVER_STARTING`, with `Retry-After` | the databases are still opening | wait for `GET /ready` |
| `503 SETUP_REQUIRED`, no `Retry-After` | nobody operates this server yet | stop and tell a person: [create the first operator](../guides/declared-access.md#who-operates-the-server) |

A caller with no credential on the data plane gets no `remedy`. All codes are in the [error reference](../reference/http-api/error-codes.md).

## 6. Memory and materialized-query status

Memory asks for an operator's key (`manage` on `server`), a query's status for `read` on `<db>/table/*`. Reading them changes nothing.

<!-- snippet: operate bash expect='"effectiveBytes"' expect='"current":true' -->
```bash
curl -s -H "Authorization: Bearer $AOUDA_TOKEN" "$AOUDA_SERVER/api/server/memory"
curl -s -H "Authorization: Bearer $AOUDA_TOKEN" "$AOUDA_SERVER/api/databases/app/materialized-queries/orders_by_tenant"
```

**Memory** ([every field](../reference/http-api/health-and-metrics.md#get-apiservermemory)):

| Read | It says |
|---|---|
| `budget.effectiveBytes`, `budget.source` | the ceiling in force and where it came from: `configured`, `derived`, or the container's `memory.max` or `memory.high` |
| `admission.waiters` | the requests waiting for memory now. An empty list is healthy |
| `admission.counters[].refusals` | the waits that ended in a `503`, for each class of work, since the start. A number that grows means the load does not fit |
| `heapDegradedForSeconds` | how long the managed heap has been nearly full; `null` when it is not. Alert on this one |
| `hotDrainStalled` | the server tried to move data out of memory and could not |

When memory is short, look for a table [pinned in memory](../guides/sizing.md#pinning-a-table-in-memory-has-a-price-and-you-pay-it) first, then
raise the ceiling (`aouda budget set`, or the container's limit). [Sizing](../guides/sizing.md) has the reasoning.

**A materialized query** ([every field](../reference/http-api/materialized-queries.md)):

| Read | It says |
|---|---|
| `current` | whether the result is current for a reader starting now. **Read this, not `state`**: `state: 1` (ready) means only that it can be read |
| `isStale`, `staleReason` | present when it is behind, with the reason in a sentence |
| `stalenessMs` | the age of the oldest change it does not show yet |
| `errorMessage` | why a query in error stopped |

A result that is behind catches up on its own, except after a bulk load that asked to skip its queries, or when the query is in error.
`aouda mq refresh orders_by_tenant --database app` rebuilds it now, which reads the whole source, so read first
[whether you need to](../guides/materialized.md#first-check-whether-you-need-to-refresh-at-all).

`GET /health/detailed` gives one verdict for each part of the server, these two included, and `GET /ready` is the probe.

## Give the agent its own principal

Do not run an agent on an operator's key. Declare a principal for it with the statements its task needs, so that `whoami` and the server's log
of refusals name it, and one line, `"disabled": true`, stops it at the next reload:

- **writing changes:** the files and `aouda plan`. It needs no server and no key;
- **reading data:** a principal with `read` on the tables, or `execute` on the named queries, and a `where`
  ([credentials](../auth/credentials.md));
- **applying changes:** the deploy job, not the agent. `plan --server` and `reload` need `manage` on `server`.

## Related

- [Plan a declaration](../guides/plan.md) · [Declare a server in one file](../guides/declaration.md) · [Declared access](../guides/declared-access.md)
- [Policy: statements and row conditions](../auth/authorization.md) · [whoami and remedy](../auth/whoami.md)
- [Division of responsibility](../guides/division-of-responsibility.md): what belongs in the schema and what in a service
- [llms.txt]({{ "/llms.txt" | relative_url }}), the index of this site for an agent
