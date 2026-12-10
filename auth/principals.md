---
title: "Principals"
nav_order: 1
parent: "Auth and Authorization"
---

# Principals (**BL-1464, 0.16.0**)

## Principals

A principal is who is acting. There is no type field. A person is a principal whose credential is a password (the name is an email). A service is a principal whose credential is a key (the name is a slug). Outside its auth database a principal is written `<authDatabase>/<name>`, for example `auth/rates-feeder` or `_serverauth/ops@example.com`.

| Field | Meaning | Default |
|---|---|---|
| `id` | Stable for the principal's life. A declared principal's id is the first 16 bytes of `SHA-256("aouda-principal\0" + authDatabase + "\0" + name)`, so a wipe recreates the same id. | Assigned |
| `name` | Unique in the auth database, compared without regard to case. A slug `^[a-z][a-z0-9-]{0,62}$`, or an email. A runtime rename keeps the `id`. | Required |
| `description` | Free text. | Empty |
| `roles` | Names of roles of the same auth database. | None |
| `statements` | Inline statements. | None |
| `attributes` | Named values a `where` can read. | None |
| `credentials` | How it proves who it is. See [Credentials](credentials.md). | None |
| `disabled` | `true` refuses every credential. Open sessions end. | `false` |
| `source` | `declared` (owned by `aouda.json`), `runtime` (created through the API), `signup` (self-signup), or `builtin` (`anonymous`). | Set by how it was created |

### Finding a principal

(**BL-2102, next train**) `GET /api/auth/{authDatabase}/principals` answers one page of at most `limit` principals (default 100, at most 1 000), in the order of the name compared without regard to case, with the `total` the filters select and a `nextCursor` for the next page. It filters by `q` (name or description, a substring, without regard to case), `id` (repeatable, at most 100), `role`, `source` and `disabled`. To turn a principal id into its name, ask for that `id`; do not list everyone. A caller without `manage` on `<auth>/principal/*` is refused whatever it asks, and learns nothing about which principals exist. The parameters and refusals are in the [HTTP API](../reference/http-api.md#principal-list); the SDKs' calls are `principals.list(options)` (TypeScript) and `client.Access.ListPrincipalsAsync(authDatabase, options)` (.NET).

## Auth databases

Each auth database holds one list of principals and one set of roles. The server auth database is `_serverauth`. An application auth database is one you declare with `"kind": "auth"`.

A data database is **governed** by the auth database it links to (`authDatabase` in the declaration). A data database linked to none is governed by `_serverauth`.

Two rules, and nothing else:

1. A principal of an application auth database may hold statements on the databases that auth database governs, on the auth database itself, and on its own principals and roles. Nothing on another auth database's databases. Nothing on `server`.
2. A principal of `_serverauth` may hold statements on every database and on `server`. That is the operator tier.

A statement that names a resource its auth database does not govern is refused when it is written (`STATEMENT_NOT_GOVERNED` in a plan, `400 AUTH_POLICY_INVALID` on the API), and the auth database that does govern it is named. A credential resolves to exactly one principal. There is no second try against another auth database: a valid credential of the wrong one is `403 AUTH_WRONG_AUTH_DATABASE`, with remedy `use-credential-of` naming the auth database that governs the target.

`_serverauth` takes no signup. Enabling signup creates an application auth database and links the data database to it.

## Anonymous

Every auth database has one built-in principal named `anonymous`. It has no credentials, and one cannot be added. A request with **no credential** on the **data-plane listener** acts as the `anonymous` principal of the target database's governing auth database. Its policy is empty until a declaration or the API gives it statements.

A request with no credential on the **admin listener** is `401 AUTH_CREDENTIAL_MISSING`. Anonymous is a browser-tier principal. A browser needs no key: the data-plane URL and the database name.

An unlinked database's anonymous visitor is `_serverauth/anonymous`, whose policy is empty.

## Signup

Self-signup creates a principal in the governing auth database (`source: signup`, named by the email, credential: the password). What it may do is that auth database's `signup` setting:

```json
{ "enabled": false, "roles": [], "statements": [] }
```

That is the default. **A signed-up principal can do nothing until the application says what.** Closing signup stops new signups. It does not revoke principals that already signed up; disable those principals, or take the statements away.

`signup` is one setting per auth database, read and written at `GET` / `PUT /api/auth/{authDatabase}/signup`. A change applies to every signup principal at its next request: the roles and statements are resolved, not copied. `POST /api/databases/{db}/auth/signup` reads the **governing** auth database's setting. Closed is `403 AUTH_SIGNUP_DISABLED`.

### Organisation sign-in: `signup.oidc`

`signup.oidc` lets the people of an external issuer — an organisation in Aouda Hub, a tenant of an identity provider — sign in to an
application auth database without being listed one by one. Each entry names an `issuer`, an `audience`, the `claims` a token must carry,
and the `roles` and `statements` its principals hold (the exact members are in the [declaration reference](../reference/declaration.md#signupoidc)).
It works with `"enabled": false`: password self-signup and issuer sign-in are separate.

```json
{ "enabled": false, "roles": [], "statements": [],
  "oidc": [ { "name": "hub-members", "issuer": "https://hub.aouda.com", "audience": "hub:6f0c2a7e-1b3d-4c5e-9f70-2a4b6c8d0e12",
              "claims": { "org": "8a1d5e20-4f6b-4c3a-9e7d-1b2c3d4e5f60" }, "roles": ["analyst"],
              "attributesFromClaims": { "hub_org": "org" } } ] }
```

- **Who the principal is.** The first `POST /api/auth/oidc/token` with a token that matches an entry (and no named trust) creates a
  `source: signup` principal named `oidc-` and 16 characters derived from the issuer and the subject, and records the issuer and the
  subject on it. Every later exchange finds it by those and nothing else. It never takes over a principal by name or by e-mail: if the
  derived name is already held by another principal, the exchange is refused. Its `description` is `unverified: ` and the token's
  `preferred_username`, for display only.
- **What it may do.** The setting's `roles` and `statements`, plus those of every entry the token matched, resolved at each request. Its
  attributes come from `attributesFromClaims` and are rewritten at each exchange, so a lowered role in the issuer reaches the server at
  the next exchange.
- **Pinned.** An entry with no `claims` is refused (`400 AUTH_SIGNUP_OIDC_UNPINNED`) unless it says `"unpinned": true`.
- **Never administration.** An entry's statements, and the roles it names, are publicly reachable: no `manage` (no `admin`), and no
  unconditional read of a restricted table without `unrestricted` (`400 AUTH_PUBLIC_UNRESTRICTED`). `_serverauth` refuses `signup.oidc`
  whatever `enabled` says; operators come in as named [OIDC trusts](credentials.md#oidc).
- **Precedence.** A named trust that matches the token wins: an operator listed by name is that principal. Entries of two auth databases
  that one token could match are refused when written (`409 AUTH_OIDC_TRUST_OVERLAP`) and at the exchange.
- **The session** is an OIDC session: until the token's `exp`, at most an hour, `aal1`, no refresh token. It ends at once — over HTTP and
  realtime — when an entry it matched is removed or its issuer, audience or claims change. The principal stops holding that entry's
  roles and statements at the same moment, for its other sessions too, until a token of it matches the entry again.
- **Keeping someone out.** Disable the principal: the exchange refuses a disabled principal, and it stays the same principal. Deleting it
  ends its sessions, but its next exchange creates it again.
- `PUT …/signup` with `oidc` needs `manage` on the auth database and to hold what the entries grant; a `jwks.file` also needs `manage` on
  `server`.

## Attributes

An attribute is a named list of values on a principal. A statement's `where` reads it as `attributes.<name>`. A name matches `^[a-z][a-z0-9_]{0,62}$`. Values are strings and numbers; a boolean is refused. Caps are enforced when the attribute is written (`400 AUTH_ATTRIBUTE_CAP`): at most 1 000 values in one attribute and 5 000 across a principal.

`PATCH …/principals/{name}` with `attributes` replaces them all. To add or remove values of one attribute without losing another writer's change, use `PATCH …/principals/{name}/attributes/{attr}` with `{ "add": [...], "remove": [...] }` ([Attribute values](../reference/http-api.md#attribute-values); **BL-2104, next train**). The server applies it to the stored value, as a set. Either route needs `manage` on the principal and coverage of everything the principal holds ([Grant only what you hold](authorization.md#grant-only-what-you-hold)).

A missing attribute, a value that cannot be bound, or several values under a scalar operator match **no row**. They do not match every row.

## Roles

A role is a named bundle of statements in one auth database. Names are unique without regard to case. Three roles are built in, read-only, in every auth database:

| Role | Statements |
|---|---|
| `admin` | `{ "actions": ["*"], "resources": ["*"] }` — every action on everything the auth database governs |
| `writer` | `read`, `write` and `delete` on `*/table/*`; `execute` on `*/query/*` and `*/mutation/*` |
| `reader` | `read` on `*/table/*`; `execute` on `*/query/*` |

None of the three reaches a table of an auth database: a wildcard (`*`, `*/table/*`) does not match one, only a statement that names the auth database does, and even then the data routes do not write it or read a table that holds a secret (**BL-2107, next train**; [Auth databases' tables](authorization.md#auth-databases-tables)). `admin` still manages principals, roles and keys through `/api/auth/{authDatabase}/…`.

A role you declare is `source: declared` and is edited in `aouda.json`. A role created through the API is `source: runtime`. The built-in names cannot be declared again (`409 AUTH_BUILTIN_READ_ONLY` on a write).

## Declared and runtime

| `source` | Who may change it |
|---|---|
| `declared` | The declaration file, then `aouda reload`. The API refuses with `409 DECLARED_IN_CONFIGURATION`. `disabled` may still be set at runtime. |
| `runtime` | The access API, by a principal that holds `manage` on it and covers the statements it grants. |
| `signup` | Created by signup. Its policy is the auth database's `signup` setting, not a copy. |
| `builtin` | `anonymous`, and the three roles. Statements and attributes on `anonymous` are the only writes it takes. |

A declared principal's id survives a wipe. A runtime principal does not: the export will tell you so (`EXPORT_RUNTIME_NOT_ADOPTED`).

## Setup mode

Setup mode is how the first operator is created on a data directory that has never been set up. It ends as soon as a principal holds `manage` on `server`: a declared `_serverauth` principal, or the principal `--dev-admin` prints. A data directory that has been set up never re-enters setup mode. With no such principal and nothing declared, the start is refused (`SERVER_HAS_NO_OPERATOR`).

`POST /api/auth/setup` is the first-run call, from the machine that holds the data directory. Two concurrent calls: the one that waited is `403 ALREADY_CONFIGURED`.

## Password

Password, reset and MFA mechanics are in [Setup and flows](setup.md). An administrator sets a principal's password, sends it an invite and administers its phone MFA factors under `/api/auth/{authDatabase}/principals/{name}/…`, by name, for an application auth database and `_serverauth` alike (MFA: application auth databases only): [Administering a principal's account](../reference/http-api.md#principal-account) (**BL-2106, next train**; the old `…/auth/admin/users/{id}/…` routes are gone). Only a principal named by an email takes a password. The actor is a principal, recorded in the audit log.
