---
title: "Policy"
nav_order: 2
parent: "Auth and Authorization"
---

# Policy: statements, actions and row conditions (**BL-1464, 0.16.0**)

Nothing grants access except a statement. A credential does not. A role name does not, except as a bundle of statements. A table carries no security of its own.

## Statements

One JSON shape, in the declaration, the API, `whoami` and a refusal's remedy:

<!-- declaration-example -->
```json
{
  "version": 1,
  "databases": {
    "auth": {
      "kind": "auth",
      "roles": {
        "rates-feeder": {
          "description": "Writes the rows its source may publish.",
          "statements": [
            {
              "actions": ["write"],
              "resources": ["rates/table/DepositQuote"],
              "where": { "and": [ { "column": "source", "op": "in", "value": ["tullett"] } ] }
            }
          ]
        }
      }
    }
  }
}
```

`actions` and `resources` are required. `where`, `embargoSeconds` and `unrestricted` are optional. A principal's policy is its own statements plus the statements of its roles, plus the `signup` statements when `source` is `signup`.

## Actions

Six actions. `*` means all six.

| Action | What it allows |
|---|---|
| `read` | Read rows of a table resource. A read the `where` does not admit is **filtered out**, not refused. |
| `write` | Insert and update rows. A row the `where` does not admit is `403 AUTH_ROW_DENIED`. |
| `delete` | Delete rows, under the same row rule as `write`. |
| `execute` | Run a named query or named mutation. See [Execute](#execute). |
| `manage` | Administer the resource: a database, a principal, a role, or `server`. |
| `set-identity` | Supply the caller identity on a column the table stamps. Not implied by any other action. |

`crossPartitionAccess` on a query's source (`from.crossPartitionAccess`) waives the cost of reading across partitions. It does not show a row the caller's `read` statements do not admit, and the statement's own `where` is not a filter the query wrote: it never satisfies the partition guard ([the flag](../guides/partitioning.md#the-crosspartitionaccess-flag-a-cost-waiver-never-a-grant)).

## Resources

A resource is a path.

| Path | What it is |
|---|---|
| `<db>` | The database |
| `<db>/table/<table>` | A table. `*` is every table. |
| `<db>/query/<name>` | A named query |
| `<db>/mutation/<name>` | A named mutation |
| `<auth>/principal/<name>` | A principal |
| `<auth>/role/<name>` | A role |
| `server` | The server itself (`manage` here is an operator) |
| `*` | Everything the principal's auth database may govern, except an auth database's tables and an internal database's (below) |

**Case.** Tables and named artifacts are compared ordinally: `DepositQuote` is not `depositquote`. Principals, roles and databases are compared without regard to case; the stored spelling is what answers.

A statement on a resource the principal's auth database does not govern is refused at write time. See [Auth databases](principals.md#auth-databases).

## Auth databases' tables

An auth database keeps its state in tables (`_principals`, `_roles`, `_sessions`, `_signing_keys`, …). They are not ordinary tables to the data routes (`/api/databases/{db}/…`, the realtime socket and long-poll), for `_serverauth` and an application auth database alike, and whatever database the caller signed in at:

- **No wildcard reaches them.** `*`, `*/*`, `*/table/*` and `*/table/<name>` match no table of an auth database. Only a resource that names the auth database does: `<auth>/*`, `<auth>/table/*` or `<auth>/table/<name>`. So the built-in `admin`, `writer` and `reader` read and write none of them. Everything else is unchanged: `*` still reaches the auth database's principals and roles, which the access-model routes (`/api/auth/{authDatabase}/…`) administer. The data routes' pages of the auth database itself (`GET /api/databases/<auth>` and its table list) ask `read` on `<auth>/table/*`, so they too need a statement that names it (`403 AUTH_POLICY_DENIED` for `admin`'s `*`).
- **A table that holds a secret column is read by no data route, whoever asks.** These are `_principals` (`password_hash`), `_principal_credentials` (`key_sha256`), `_sessions`, `_refresh_tokens`, `_revoked_tokens` and `_password_reset_tokens` (`token_hash`), `_signing_keys` (`private_key_pem`), `_mfa_factors` (`totp_secret`, `recovery_codes_hash`), `_mfa_challenges` (`otp_hash`), `_authorization_codes` (`code_hash`, `code_challenge`) and `_credentials`. The whole table is refused with `403 AUTH_TABLE_SECRET`, remedy `none`: its rows, a `where`, an `orderBy`, an aggregate or a join that reads it, an export and a subscription. Refusing the table rather than leaving the column out means no column of it can answer a question about a secret (a count of the rows whose hash starts with `$`, say). A named query of an auth database is refused the same way (on the data plane, as any artifact the caller may not run, it answers `404 NAMED_QUERY_NOT_FOUND`).
- **The tables with no secret column** — `_audit_log`, `_roles`, `_principal_roles`, `_linked_databases`, `_native_clients`, `_permission_version`, `_revocations`, `_signup` — are read through a statement that names the auth database, as any table is (row conditions apply). Such a statement reads the rows as stored: a grant on `_audit_log` sees every row's `actor` and `ip_address`, whereas [`GET …/audit-log`](../reference/http-api.md#audit-log) needs `manage` on the principals and answers `hidden` for an actor the caller may not manage. Grant `_audit_log` as a table only to someone who may read the whole log.
- **No data route writes them.** An insert, update, upsert or delete, the batch, the write stream, a bulk load, a seed, a scenario and a branch insert are `403 AUTH_TABLE_READ_ONLY`, remedy `none`, for every caller; so is a named mutation of an auth database (on the data plane its `404 NAMED_MUTATION_NOT_FOUND`). Principals, roles, keys, sessions and the audit log are written by the server: the access-model routes, sign-in, sign-out and the session routes.
- **Their schema does not change.** Renaming a table, its options, adding, altering, reordering or dropping a column, creating a materialized query or a branch on an auth database are `400 INVALID_REQUEST`, as creating or dropping a table there already was. Every auth table is `schemaEvolution: declarative`, so its temperature and retention are not changed through `PUT …/tables/{t}/policy` either (`409`); the residency knobs (row cap, target bytes, filter, backstop) are.
- **Granting follows reach.** A writer whose only reach is a wildcard cannot grant a statement that names an auth database's tables (`AUTH_POLICY_DENIED`, [Grant only what you hold](#grant-only-what-you-hold)); declare it, or grant it as a principal that holds such a statement.

Up to 0.18.0 (since 0.16.0) these were ordinary tables: the built-in `reader` read the signing keys and the password hashes, and `writer` could give itself `admin` by writing `_principal_roles`. A principal that reads the audit log through a wildcard statement needs a statement that names the auth database.

## Internal databases

The server keeps two databases of its own, `isInternal: true` in [`GET /api/databases?include=internal`](../reference/http-api.md#get-apidatabases): `_serverauth` (the server auth database) and `_settings` (the server's settings: the email and SMS providers, their API keys, the backup destination, the cluster record). No auth database is linked to `_settings`, so `_serverauth` governs it.

- **No wildcard reaches an internal database's tables or named artifacts.** `*`, `*/*`, `*/table/*`, `*/query/*` and `*/mutation/*` match no table, named query or named mutation of `_serverauth` or `_settings`, nor `_settings` itself; only a resource that names the database does (`_settings/*`, `_settings/table/server_settings`). `*` still reaches `_serverauth` itself (its keys), its principals and roles, and the server. Granting follows reach, as for an auth database.
- **No data route reads or writes `_settings`, whoever asks** — `admin` and a statement that names `_settings` included. A read (rows, a count, an export, a subscription, a named query, the database's page and table list) is `403 AUTH_TABLE_SECRET`; everything else (an insert, update or delete, the batch, the write stream, a bulk load, a named mutation, a table or schema change, a materialized query, a branch, dropping the database) is `403 AUTH_TABLE_READ_ONLY`; both have remedy `none`. The server's settings are read and changed through [`/admin/notifications`](notifications.md), `/admin/config`, `/admin/cluster` and the backup routes, which ask `manage` on `server`.
- `_serverauth`'s own tables are not served by the data routes at all (`401`); [Auth databases' tables](#auth-databases-tables) holds for them too.

Up to 0.18.0 (since 0.16.0) `_settings` was an ordinary database to the data routes: the built-in `reader` of `_serverauth` read the providers' API keys in plain text, and `writer` could change the server's settings (where invite and password-reset links point, the backup destination), which took effect at the next start.

## Row conditions

`where` is the row condition. A statement's `where` keeps its own grammar, below; a query's or a write's `where` is an expression (`{ "type": "call", "fn": "eq", … }`, [the query reference](../reference/http-api.md#where-clause)). The grammar the server accepts in a statement:

- `{ "and": [ ... ] }`, `{ "or": [ ... ] }`, or `{ "groups": [ ... ] }` of nested ones. **One condition is an `and` of one**; a condition that is not in a list is refused (`AUTH_POLICY_INVALID`, `DECLARATION_SHAPE_INVALID` in a plan)
- a comparison in a list: `{ "column", "op", "value" }` with `op` one of `eq`, `ne`, `lt`, `lte`, `gt`, `gte`, `in`, `nin`, `like`
- a null test in a list: `{ "column", "op": "isNull" }` or `"op": "isNotNull"`, with no `value`, no `principal` and no `ignoreCase`. `eq` and `ne` do not take JSON `null`; that spelling stays refused, and the message names `isNull` / `isNotNull`
- a hole in a list: `{ "column", "op": "eq", "principal": "id" }` or `"principal": "name"`, or `{ "column", "op": "in", "principal": "attributes.<name>" }`
- `ignoreCase` on a string comparison

A missing attribute, a value that cannot be bound, or several values under a scalar operator match no row.

A `write` statement's `where` is decided on the row **as stored** — after defaults are filled and a derived `Decimal` is rounded — and an upsert that replaces a row is decided on the row it commits, under the commit, so a concurrent writer cannot slip a replaced row past it. A **formula row** (an `Expression` column's row) is admitted only by a statement whose `where` does not name the column it computes from; every refusal is `403 AUTH_ROW_DENIED` with remedy `none`. A multi-row upsert refused under a concurrent writer may have written its other rows (BL-1716).

An update's scope is the `write` statement's `where` alone. `returning` shows only rows the caller's `read` admits: a row the write touched and the read does not admit is omitted from the response, not returned under another principal's eyes.

## Embargo

`embargoSeconds` on a `read` or `execute` statement hides rows newer than that many seconds. It does not ban a write. A load, an insert and an update are the `write` statement's question, not the embargo's. A surface that cannot honour an embargo is `403 AUTH_EMBARGO_UNSUPPORTED` with remedy `none`.

## Execute

`execute` on a named query or named mutation runs that artifact. The artifact's own `where` scopes its primary table. Joins inside the artifact are unrestricted: the artifact author decided them, and `execute` is the grant to run that decision. A `where` on the `execute` statement scopes the query's primary table only, never a table it joins; [public reach](#public-reach) counts the joined tables for that reason. A table `read` does not run an artifact, and `execute` does not grant the table API.

On the data plane, a named artifact the caller may not execute is the unknown-name `404` (`NAMED_QUERY_NOT_FOUND` or `NAMED_MUTATION_NOT_FOUND`), the same answer as an artifact that does not exist.

## Public reach

When any statement restricts a table with a `where`, `anonymous` and `signup` (and the roles they hold) may not read that table with no `where`. The refusal is `400 AUTH_PUBLIC_UNRESTRICTED`, remedy `add-where`, naming the table and the statement that restricts it. Mark the public statement `"unrestricted": true` when every row is meant to be public.

The same holds for a public `execute` on a named query that **joins** a restricted table, **with or without** a `where` (**Freeze-1, next train**): the `where` scopes the query's own table, and the joined rows are read as the query defines them. The refusal names the query (`joinedBy=<db>/query/<name>` in the message) and carries remedy `none`, because a `where` cannot lift it. Filter the joined rows in the query itself and mark the statement `"unrestricted": true`, or do not make that query public. Before this, a public `execute` with a `where` on such a query was accepted and showed every joined row the query returned.

A materialized result is a table of its query's name, restricted or opened by its own statements. A plan with no `--server` checks a public statement on a declared result as the server does (**Freeze-1, next train**).

No publicly reachable statement may `manage`. `unrestricted` does not make `manage` public.

A statement of a `signup.oidc` entry, or of a role an entry names, is publicly reachable exactly as `signup`'s: an entry admits any subject of its issuer.

Write the restricting statement and the public statement in an order the check can see: a plan reports `AUTH_PUBLIC_UNRESTRICTED` against the declaration as a whole, so both statements are visible together.

## Grant only what you hold

A principal may grant a statement only when its own policy covers that statement: the same action and resource, and a `where` at least as narrow. Granting another principal a credential is the same rule — you cannot hand out a key for a policy you do not yourself hold.

A `where` that reads `principal.id` or `principal.name` covers only its own holder. Resetting another principal's password, or editing that principal's statements, needs those rows unconditionally.

Deleting a role, renaming it, or removing a statement from it changes every holder, so the writer must cover each holder's whole policy. A disabled principal holds nothing, whatever its policy says.

**Administering a principal needs coverage of everything it holds.** Every write to a principal — its statements, roles, attributes or one attribute's values, its name, `disabled`, a password, a key, a credential's deletion or revocation, the principal's deletion — needs `manage` on `<auth>/principal/<name>` **and** a policy that covers the principal's whole policy: its own statements, its roles' statements and its sign-up statements. `manage` alone is not enough. (A caller may delete or revoke its own credential without either.) Changing a principal's attributes (any of them, one value or all) can open the rows of every statement of the principal whose `where` reads an attribute, so it needs each such statement without its `where`.

A user-management role for an application therefore holds `manage` on the principals and, unconditionally, everything the managed users hold. For users whose roles name only named queries:

```json
{
  "name": "user-admin",
  "statements": [
    { "actions": ["manage"], "resources": ["shop-auth/principal/*"] },
    { "actions": ["execute"], "resources": ["shop/query/*"] }
  ]
}
```

`shop/query/*` must list every artifact the users' roles name (or a wildcard that covers them), with no `where`. A user who holds a table read restricted by `attributes.tenant` needs the administrator to hold that table read without the `where`. To check a write before you make it, run it: a refusal is `403 AUTH_POLICY_DENIED` with remedy `grant`, naming the first statement the writer does not hold.

The remedy when this fails is `403 AUTH_POLICY_DENIED` with `grant`.

## Audit

A statement with no `where` on a table that other statements restrict is unconditional access. Each use writes an audit row of kind `unconditional_access`. The detail names the principal, the action and the resource. It is the record that a wide statement was used, not a second grant.

## Worked examples

**A rates feeder.** The fragment at the top of this page. The feeder's key is derived; the principal is `auth/rates-feeder`. A write whose `source` is not `tullett` is `403 AUTH_ROW_DENIED`.

```text
aouda policy explain --declaration aouda.json --as auth/rates-feeder ^
  --action write --resource rates/table/DepositQuote ^
  --row "{\"source\":\"other\"}"
```

Exit `2`. The answer's `remedy.kind` is `grant` and `row.admitted` is `false`.

**A multi-tenant application.** Each tenant is an attribute, not a database.

<!-- declaration-example -->
```json
{
  "version": 1,
  "databases": {
    "auth": {
      "kind": "auth",
      "principals": {
        "shop-backend": {
          "attributes": { "tenant": ["acme"] },
          "statements": [
            {
              "actions": ["read", "write", "delete"],
              "resources": ["shop/table/orders"],
              "where": { "and": [ { "column": "tenant", "op": "in", "principal": "attributes.tenant" } ] }
            }
          ]
        }
      }
    }
  }
}
```

**A browser-tier read-only app.** No key. `anonymous` may execute one named query.

<!-- declaration-example -->
```json
{
  "version": 1,
  "databases": {
    "auth": {
      "kind": "auth",
      "principals": {
        "anonymous": {
          "statements": [
            { "actions": ["execute"], "resources": ["shop/query/public-catalog"] }
          ]
        }
      }
    }
  }
}
```

**An embargoed reader.** Fifteen minutes.

<!-- declaration-example -->
```json
{
  "version": 1,
  "databases": {
    "auth": {
      "kind": "auth",
      "roles": {
        "delayed-reader": {
          "statements": [
            {
              "actions": ["read"],
              "resources": ["rates/table/DepositQuote"],
              "embargoSeconds": 900
            }
          ]
        }
      }
    }
  }
}
```
