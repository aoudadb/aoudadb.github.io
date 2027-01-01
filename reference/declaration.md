---
title: "The declaration file (aouda.json)"
nav_order: 3.5
parent: "Reference"
---

# The declaration file: `aouda.json` (**BL-1463, 0.16.0**)

`aouda.json` is the one file that says which databases a server has. This page is the grammar, member by member: the exact JSON, the
default of every member and the code of every refusal. How to use the file (where it is found, overlays, a deploy) is in
[Declare a server in one file](../guides/declaration.md). The published JSON schema, for an editor, is
[`schemas/aouda-declaration.v1.json`](../schemas/aouda-declaration.v1.json); the codes are in
[Declaration Finding Codes](plan-codes.md).

The file holds **what exists**: databases, their schema files, and who may do what (roles, principals, `signup`; **BL-1464, 0.16.0**). **How the server runs** (ports, memory, paths, the
`Aouda:Declaration` setting itself) stays in settings: `appsettings.json`, environment variables and command-line switches.

---

## The file

- **JSON with comments.** UTF-8, an optional byte-order mark, `//` and `/* */` comments and trailing commas allowed. Nothing else
  that is not JSON is read. A duplicate member is `DECLARATION_INVALID_JSON` (the last would win and hide the first). An empty file is
  refused: the smallest file is `{ "version": 1 }`.
- **Names are case-sensitive.** A member spelled in another case (`"Kind"`) is `DECLARATION_UNKNOWN_MEMBER` and the message names the right spelling.
- **Strict.** A member that is not in this page is `DECLARATION_UNKNOWN_MEMBER`, with the JSON pointer of the member. A member of the
  wrong JSON type is `DECLARATION_SHAPE_INVALID`. `null` is not a value: write the member or leave it out.
- **No finding quotes the file's text** (a password typed without quotes is not echoed back), and a value that looks like a key is
  shown as `<redacted>`.

## The root

| Member | JSON type | Required | Meaning |
|---|---|---|---|
| `$schema` | string | no | The JSON schema of the file, for an editor: `"https://aoudadb.github.io/schemas/aouda-declaration.v1.json"`. The server ignores it and never fetches it |
| `version` | integer | **yes** | `1`. Anything else (absent, `2`, `"1"`, `1.5`) is `DECLARATION_VERSION_UNSUPPORTED` with `found=<value or missing> expected=1`, and nothing else in the file is read |
| `databases` | object | no | The declared databases, keyed by database name. Absent or `{}`: nothing is declared |
| `server` | object | no | Who operates the server: the server auth database's `roles` and `principals` (below) (**BL-1464, 0.16.0**). It takes no `signup` |
| `keyRoot` | object | no | The root declared principals' derived keys are computed from: `{ "env": NAME }` or `{ "file": path }` (relative to this file's directory). A literal is `SECRET_BY_VALUE`; a root shorter than 32 bytes or one repeated character is `KEY_ROOT_INVALID` (**BL-1464, 0.16.0**) |
| `previousKeyRoot` | object | no | The root before a rotation, in the same form: its derived keys are still accepted beside `keyRoot`'s until it is removed |

```json
{
  "$schema": "https://aoudadb.github.io/schemas/aouda-declaration.v1.json",
  "version": 1,
  "databases": {}
}
```

## `databases.<name>`

The member name is the database's name. It follows the rules of database names and is compared without case, so declaring `Ledger`
and `ledger` is refused. `_serverauth`, `_auth` and `_settings` belong to the server and are refused.

| Member | JSON type | Default | Meaning |
|---|---|---|---|
| `kind` | string | none, **required** | `"data"` (an ordinary database) or `"auth"` (an application auth database). Absent is `DATABASE_KIND_INVALID` at `/databases/<name>/kind`: an empty entry declares nothing. The value is not case-sensitive; any other value is `DATABASE_KIND_INVALID`. A blank string (`""`) also reads as `data`: write `"data"` |
| `authDatabase` | string | none | `data` only: the application auth database this database is linked to. Declared in the same file with `"kind": "auth"`, or already in the catalog; it is never created for you |
| `schema` | string | none | `data` only: the path of a schema file applied at start. Absolute, or **relative to the directory of `aouda.json`** (not to the working directory). Its overlay is `<stem>.<env>.json` beside it, for the process's `Aouda:Environment` |
| `schemaAllowDestructive` | boolean | `false` | Needs `schema`. `true` lets the start-time apply drop a table or a column. A reload never applies a destructive change |
| `durability` | string | `"strict"` | `"strict"`, `"os"`, `"unlogged"` or `"memory"` ([levels](../guides/write-durability.md#durability-levels-lead-s26-060)). An `auth` database is always `strict`; another value is refused |
| `replicationMode` | string | `"Replicate"` | `"Replicate"` or `"DoNotReplicate"` |
| `writeConcern` | string | `"One"` | `"One"`, `"Majority"` or `"All"` |
| `writeConcernTimeoutMs` | integer | `5000` | Milliseconds to wait for the write concern's acknowledgements; at least `100` |
| `onWriteConcernTimeout` | string | unset: `Fail` on a replica-set member, `DegradeAndLog` on a standalone | `"Fail"`, `"Degrade"` or `"DegradeAndLog"` |
| `memoryWeight` | number | `1` | Relative weight of this database's memory share; positive |
| `maxMemoryShareBytes` | integer | none | Cap on the computed memory share, in bytes; not negative. `0` is no cap, as when it is absent |
| `signup` | object | none | `auth` only: self-signup, `{ "enabled", "roles"?, "statements"? }` (below) (**BL-1464, 0.16.0**) |
| `roles` | object | none | `auth` only: the auth database's roles, keyed by role name (below). On a `data` database it is refused (`DATABASE_FIELD_NOT_FOR_KIND`) |
| `principals` | object | none | `auth` only: the auth database's principals, keyed by name (below) (**BL-1464, 0.16.0**) |

`defaultTemperature` is no longer a member (**Freeze-1, next train**): no table create ever read it, so the option is deleted, and a
declaration that names it is refused `DECLARATION_UNKNOWN_MEMBER`. A table's temperature is its own policy.

The value rules (which `durability` an `auth` database may have, which `authDatabase` is a valid link, which combination of members
a kind allows) are those of the `databases` stage and its codes, unchanged; they are listed with the codes in
[Declaration Finding Codes](plan-codes.md) and explained in [Declared databases](../guides/declared-databases.md).

An integer member given a number it cannot hold (`1.5`, or beyond the range) is `DECLARATION_SHAPE_INVALID`.

## The access section: `signup`, `roles`, `principals` (**BL-1464, 0.16.0**)

An application auth database (`databases.<auth>`) declares who may do what in three members; the server auth database declares its
operators in `server.roles` and `server.principals`. What they mean — statements, resources, `where`, attributes, the built-in roles,
`anonymous`, `signup` — is the access model's ([Declared access](../guides/declared-access.md)); this page gives the exact JSON.

- **The file owns what it declares, whole.** Every start and reload converges it: a declared role or principal is created, updated
  member by member, and removed when the file no longer names it. A role or principal made at runtime (Studio, the API) with the same
  name is **refused** (`ROLE_RUNTIME_CONFLICT`, `PRINCIPAL_RUNTIME_CONFLICT`): delete or rename it, then start or reload again.
- For every auth database the file declares access for, the file also owns `anonymous` and `signup`: an `anonymous` that is not
  declared holds nothing, and a `signup` that is not declared is off. An auth database the file declares nothing for is left as it is.
- A server with no declaration file converges nothing.

### `databases.<auth>.signup`

| Member | JSON type | Default | Meaning |
|---|---|---|---|
| `enabled` | boolean | **required** | Whether a person may sign themselves up on this auth database |
| `roles` | array of strings | `[]` | The roles a signed-up principal holds: declared, built-in or runtime roles of this auth database |
| `statements` | array | `[]` | Statements every signed-up principal holds |
| `oidc` | array of entries | `[]` | Organisation sign-in: issuers whose subjects sign up on first use |

The old signup flag and signup-role members are refused naming `signup`.

#### `signup.oidc[]`

An entry lets **any** subject of an external issuer become a principal of this auth database the first time it exchanges a token whose
audience and claims match. It is independent of `enabled` (password self-signup). `server` takes no `signup` of any kind: operators are
named OIDC trusts on `server.principals`.

| Member | JSON type | Default | Meaning |
|---|---|---|---|
| `name` | string | **required** | The entry's identity: a slug (`^[a-z][a-z0-9-]{0,62}$`), unique within the setting. A session names the entries it matched |
| `issuer` | string | **required** | The token's `iss`, exactly: an `https` URL the server may fetch (not `localhost`, not a private address) |
| `audience` | string | **required** | The audience the token must name |
| `claims` | object of strings | none | Top-level string claims the token must carry with exactly these values |
| `roles` | array of strings | `[]` | Roles of this auth database its principals hold |
| `statements` | array | `[]` | Statements its principals hold |
| `attributesFromClaims` | object of strings | none | `{ "<attribute>": "<claim>" }`: a string, or an array of strings, in the claim becomes the principal's attribute |
| `jwks` | object | the issuer's discovery | `{ "file": path }` (relative to the declaration's directory) or `{ "url": "https://…" }`; one key source per issuer on the server |
| `unpinned` | boolean | `false` | The opt-in an entry with no `claims` needs |

```json
"signup": {
  "enabled": false,
  "oidc": [
    { "name": "hub-members",
      "issuer": "https://hub.aouda.com",
      "audience": "hub:6f0c2a7e-1b3d-4c5e-9f70-2a4b6c8d0e12",
      "claims": { "org": "8a1d5e20-4f6b-4c3a-9e7d-1b2c3d4e5f60" },
      "roles": ["analyst"],
      "attributesFromClaims": { "hub_org": "org", "hub_role": "org_role" } }
  ]
}
```

- **Pin a claim.** An entry with no `claims` admits every subject of its issuer that names its audience — for a multi-tenant issuer,
  every user. It is `SIGNUP_OIDC_UNPINNED` unless it says `"unpinned": true`.
- **Publicly reachable.** An entry's statements, and the roles it names, are publicly reachable as `signup`'s are: one that reaches
  `manage` (the built-in `admin` included) is `AUTH_PUBLIC_UNRESTRICTED` with no opt-in, and an unconditional read of a table another
  statement restricts needs `"unrestricted": true`.
- **One auth database per token.** Entries of two auth databases that one token could match (same issuer and audience, claims a token
  can carry together) are `OIDC_TRUST_OVERLAP`; give each its own audience. Entries of one auth database may overlap: a principal holds
  the roles and statements of every entry its token matched.
- **One key source per issuer.** An entry's `jwks` is the issuer's key source with every trust of that issuer on the server; a second one
  is `OIDC_TRUST_INVALID` at its `jwks`.
- The roles it names must exist (`PRINCIPAL_ROLE_UNKNOWN`), and a role an entry names cannot be deleted.

### `roles.<role>`

| Member | JSON type | Default | Meaning |
|---|---|---|---|
| `description` | string | none | The role's description |
| `statements` | array | **required** | What the role grants: a non-empty list of statements |

A role's name is non-empty, without `/`, `*` or surrounding blanks, compared without case (`ROLE_NAME_DUPLICATE` names both). The
built-in `admin`, `writer` and `reader` cannot be declared (`ROLE_BUILTIN_NAME`). The old `permissions` member is refused naming
`statements` (`DECLARATION_UNKNOWN_MEMBER`).

### `principals.<name>`

The member name is the principal's name: a slug (`^[a-z][a-z0-9-]{0,62}$`) or an email address, compared without case. A name that
carries a key or a key's hash is refused and never shown (`PRINCIPAL_NAME_INVALID`).

| Member | JSON type | Default | Meaning |
|---|---|---|---|
| `description` | string | none | Free text |
| `roles` | array of strings | `[]` | The roles it holds |
| `statements` | array | `[]` | Its own statements (an empty list is allowed) |
| `attributes` | object | `{}` | `name → [values]` (strings, numbers or booleans); a `where` reads them as `principal.<name>`. At most 1 000 values per attribute and 5 000 per principal (`PRINCIPAL_ATTRIBUTE_INVALID`) |
| `credentials` | object | none | How it authenticates (below); not for `anonymous` |
| `disabled` | boolean | `false` | `true` refuses every credential of it and ends its open sessions. `false` re-enables only what the file disabled: a principal disabled at runtime stays disabled, and every plan, start and reload warns `DECLARED_OBJECT_OVERRIDDEN` |

`credentials`:

| Member | JSON type | Meaning |
|---|---|---|
| `derivedKey` | object | `{ "version": n }` (n ≥ 1): a key derived from `keyRoot` (`KEY_ROOT_MISSING` without one). Bump `version` to rotate it |
| `keys` | array | `{ "id": "aouda_<16>", "sha256": "<64 hex>" }` each: a stored key, by its public id and hash. A whole key in `id`, a bad hash or an id declared twice is refused without echoing it (`KEY_DECLARATION_INVALID`, `KEY_ID_DUPLICATE`) |
| `oidc` | array | `{ "issuer", "audience", "subject", "claims"?, "jwks"? }` each. Two principals' trusts that one token could match are `OIDC_TRUST_DUPLICATE` / `OIDC_TRUST_OVERLAP`; two of one principal `OIDC_TRUST_REDUNDANT` (a warning). Nothing is fetched at plan time |
| `password` | object | `{ "file" }`, `{ "env" }` or `{ "hash": <the server's password-hasher output> }`, on a principal named by an email (`PASSWORD_SEED_NEEDS_EMAIL`): applied only when the principal is created, with a forced change at the first sign-in |

`anonymous` is declared under `principals` with `statements` and `attributes` only, spelled exactly `anonymous`
(`PRINCIPAL_BUILTIN` otherwise). `authDatabase` and `type` are refused naming what replaces them.

### A statement

| Member | JSON type | Default | Meaning |
|---|---|---|---|
| `actions` | array of strings | **required** | `read`, `write`, `delete`, `execute`, `manage`, `set-identity`, or `*` |
| `resources` | array of strings | **required** | `<db>`, `<db>/table/<t>`, `<db>/query/<q>`, `<db>/mutation/<m>`, `<auth>/principal/<p>`, `<auth>/role/<r>`, `server`; `*` allowed |
| `where` | object | none | A row condition: `{ "and" \| "or": [ { "column", "op", "value" \| "principal", "ignoreCase"? } ] }`, or `groups` of them |
| `embargoSeconds` | integer | none | With `actions` `["read"]` or `["execute"]`: rows newer than this are not read |
| `unrestricted` | boolean | `false` | Lets `anonymous` or `signup` read a row-scoped table without a condition, on purpose |

A statement of an application auth database names only what that auth database governs: itself and the databases linked to it
(`STATEMENT_NOT_GOVERNED` names the auth database that does). `server.principals` and `server.roles` may name every database and
`server`.

```json
{
  "version": 1,
  "server": {
    "principals": { "ops@example.com": { "roles": ["admin"] } }
  },
  "databases": {
    "auth": {
      "kind": "auth",
      "signup": { "enabled": true, "roles": ["customer"], "statements": [] },
      "roles": {
        "customer": {
          "statements": [
            { "actions": ["read", "write"], "resources": ["shop/table/orders"],
              "where": { "and": [ { "column": "customer_id", "op": "eq", "principal": "id" } ] } }
          ]
        }
      },
      "principals": {
        "checkout": {
          "description": "The checkout service",
          "statements": [ { "actions": ["read", "write"], "resources": ["shop/table/orders"] } ]
        },
        "anonymous": {
          "statements": [ { "actions": ["execute"], "resources": ["shop/query/products.list"] } ]
        }
      }
    },
    "shop": { "kind": "data", "authDatabase": "auth", "schema": "schema/shop.aouda.schema.json" }
  }
}
```

---

## The queries a database declares: `namedQueries`, `namedMutations`, `materializedQueries`

`databases.<name>.schema` names the schema file (`aouda.schema.json`) that is applied at start and by `schema/apply`. Next to `tables` it holds three maps of the objects a database declares *to be queried or to write*: the entries below are the grammar of those maps, and the same objects are the `schema` member of the body of `POST /api/databases/{db}/schema/apply`. An entry the document no longer names is removed (`RemoveNamedQuery`, `RemoveNamedMutation`); for `materializedQueries` the map is **desired state**: a map that is present drops every live result it does not list, `{}` drops them all, and omitting the key leaves them unmanaged. How to write them, with worked examples: [Named queries and mutations](../guides/named-queries.md), [Materialized queries](../guides/materialized.md), [Schema management](../guides/schema-management.md).

All three take **the query spec** that `POST /query` takes ([HTTP API](http-api.md)), in its *declared* form, `NamedSpec`: it names **no `database`** (the declaring database is meant), carries **no `params` values** (a named query's parameters are `param` nodes, bound from the caller's arguments) and **no `after`**. A spec is read and validated by the same reader, validator and binder as an ad-hoc query, so an entry is refused with the code and at the member the ad-hoc query would be: `COLUMN_NOT_FOUND`, `TABLE_NOT_FOUND`, `QUERY_COLUMN_AMBIGUOUS`, `QUERY_EXPR_TYPE`, `QUERY_FEATURE_RESERVED`, and the like. The refusal's `path` is a JSON pointer into the apply body, for example `/schema/namedQueries/watchlist/spec/limit`.

### `namedQueries.<name>`

The member name is the query's name: `^[A-Za-z][A-Za-z0-9_.]*$`, unique in the database.

| Member | JSON type | Default | Meaning |
|---|---|---|---|
| `spec` | object | none, **required** | The query: a `NamedSpec` holding `from` (required), `joins`, `where`, `group`, `having`, `select`, `distinct`, `orderBy`, `offset`, `limit`, with `param` and `ifParam` nodes where the caller's arguments go. A definition without `spec` is `INVALID_REQUEST` at its `spec` member |
| `params` | object | `{}` | The declared parameters by name, each `{ "required"?, "min"?, "max"?, "enum"?, "maxLength"?, "maxItems"? }` (below). A `param` node the spec names and `params` does not declare is typed by its context and required |
| `count` | boolean | `false` | `true`: execute answers `totalMatches` too. Only with one source, no `group` and no `distinct`, and over a partitioned table only when the `where` fixes every partition key by a required `eq` / `in` (`NAMED_QUERY_COUNT_UNBOUNDED`) |
| `orderByChoices` | array of `OrderItem[]` | none | At most 32 order lists, no two equal (`NAMED_QUERY_ORDER_BY_CHOICES_INVALID`). A call's `orderByIndex` picks one, and it **replaces** `spec.orderBy`; an index out of range is `NAMED_QUERY_ORDER_BY_INDEX` |
| `freshness` | object | none | `{ readYourWrites?, maxLagBytes?, maxStalenessMs?, waitMs?, onExceeded? }`: [Freshness](../guides/freshness.md) |
| `version` | string | none | A label the author keeps; not part of the identity |
| `deprecatedAt`, `sunsetAt` | string, date-time | none | A deprecated name still executes and answers the `NAMED_QUERY_DEPRECATED` warning |

A `spec` may read a [`nearest` source](http-api.md#nearest-sources) (**Freeze-1, next train**) with a literal `vector` and `k` (a `param` node there is `INVALID_REQUEST`); while the definition is stored, its vector column cannot be renamed, nor another column renamed to (or added with) its distance's name (`409 COLUMN_RENAME_REFERENCED`). A subscription to such a definition is refused `QUERY_STAGE_NOT_SUBSCRIBABLE`.

What the `Named` surface additionally refuses in `spec` (each at its member, each at apply; generated from the code that enforces it):

| Stage | Refused | Code |
|---|---|---|
| `joins` | at most 3 joins | `NAMED_QUERY_TOO_MANY_JOINS` |
| `select` | required: a definition names its outputs (no default projection) | `NAMED_QUERY_PROJECTION_REQUIRED` |
| `limit` | required: an integer in 1..10000, or a param whose declaration has a max in 1..10000 | `NAMED_QUERY_UNCAPPED_LIMIT` |
| `offset` | a param offset's declaration has a max (the largest skip) | `NAMED_QUERY_UNCAPPED_LIMIT` |
| `count` | only with one source, no group and no distinct, and not over a nearest source (and, at apply, a covered partition key) | `NAMED_QUERY_COUNT_UNBOUNDED` |
| `orderByChoices` | at most 32 lists, no two equal | `NAMED_QUERY_ORDER_BY_CHOICES_INVALID` |
| `params` | no parameter named as an identity (userId, sub, …, or starting _aouda): a caller never chooses another principal | `NAMED_QUERY_IDENTITY_PARAM` |

A parameter's members:

| Member | JSON type | Default | Meaning |
|---|---|---|---|
| `required` | boolean | `true`, except a parameter an `ifParam` names and the parameter of `spec.limit` / `spec.offset`, which are optional | Whether the caller must send the argument (`NAMED_QUERY_PARAM_REQUIRED`). An `ifParam` over a parameter declared `"required": true` is `NAMED_QUERY_OPTIONAL_PREDICATE_INVALID` |
| `min`, `max` | number | none | Bounds of a numeric argument. A `limit` parameter needs a `max` in `1..10000` and an `offset` parameter a `max`: an **unbound `limit` parameter is its `max`, an unbound `offset` parameter is `0`** |
| `enum` | array | none | The allowed values |
| `maxLength` | integer ≥ 0 | none | Longest string argument |
| `maxItems` | integer ≥ 0 | none | Longest list argument (an `in` / `nin` list) |

An argument outside its declaration is `NAMED_QUERY_BIND_FAILED` at `/args/<name>`; the key matches without regard to case. An argument is typed by where its parameter stands, as a literal is.

- **`ifParam`** — `{ "type": "ifParam", "param": "<name>", "then": <predicate> }` is the predicate when the argument is given and TRUE when it is not (absent, or JSON `null`). It stands only as a **conjunct**: the whole `where`, `filter` or `having`, or a direct argument of an `and` that is itself a conjunct. Under `or`, `not`, a `conditional`, in a join's `on` or in a `select`, apply refuses it `NAMED_QUERY_OPTIONAL_PREDICATE_INVALID`. Outside a definition (an ad-hoc query, a subscription) it is refused the same way.
- **An optional argument without an `ifParam`** that is a direct operand of `eq` / `ne` binds as `isNull` / `isNotNull`; anywhere else (a range, an `in` list, `like`) its absence is `NAMED_QUERY_PARAM_REQUIRED`.
- **The server's clock** is `now()`, moved with `dateAdd`: `dateAdd(now(), -75, 'second')`. There is no `serverTime` parameter.

<!-- golden: named-apply (the entry namedQueries.ordersByCustomer of a schema file, cut down to its spec members); see the guide for the whole definition -->
```json
"namedQueries": {
  "ordersByCustomer": {
    "spec": {
      "from": { "table": "orders" },
      "where": { "type": "call", "fn": "and", "args": [
        { "type": "call", "fn": "eq", "args": [{ "type": "colRef", "col": "customerId" }, { "type": "param", "name": "cid" }] },
        { "type": "ifParam", "param": "status",
          "then": { "type": "call", "fn": "eq", "args": [{ "type": "colRef", "col": "status" }, { "type": "param", "name": "status" }] } }
      ] },
      "select": [
        { "expr": { "type": "colRef", "col": "id" } },
        { "expr": { "type": "colRef", "col": "amount" } },
        { "expr": { "type": "colRef", "col": "placedAt" } }
      ],
      "orderBy": [{ "expr": { "type": "colRef", "col": "placedAt" }, "descending": true }],
      "limit": { "type": "param", "name": "pageSize" }
    },
    "params": {
      "cid":      { "required": true },
      "status":   { "enum": ["paid", "open", "cancelled"] },
      "pageSize": { "min": 1, "max": 2 }
    },
    "orderByChoices": [
      [{ "expr": { "type": "colRef", "col": "placedAt" }, "descending": true }],
      [{ "expr": { "type": "colRef", "col": "amount" }, "descending": true }]
    ]
  }
}
```

### `namedMutations.<name>`

| Member | JSON type | Default | Meaning |
|---|---|---|---|
| `op` | string | none, **required** | `"insert"`, `"upsert"`, `"update"` or `"delete"` |
| `table` | string | none, **required** | The table written |
| `where` | `Expr` | none | An expression of type `Bool` over the table, in the same `call` form as a query's: `{"type": "call", "fn": "eq", "args": [{"type": "colRef", "col": "id"}, {"type": "param", "name": "id"}]}`. **Required** for `update` and `delete`. An `ifParam` may stand as the whole `where` or as a direct argument of a top-level `and`, never in a `setExpr` or an `orderBy`; a `where` with no conjunct left once the unbound ones are dropped is refused at execute (`NAMED_MUTATION_BIND_FAILED`) |
| `orderBy` | `OrderItem[]` | none | `[{ "expr": {"type": "colRef", "col": "<column>"}, "descending"? }]`: which rows a limited `delete` takes first. At least one item; an item's `expr` is a plain `colRef` (no parameter, no computed key) |
| `limit` | integer | none | `1..10000`. **Required** for `delete` |
| `limitParam` | string | none | The parameter that may choose a smaller limit |
| `set`, `setExpr`, `values` | object | none | The columns written, as the guide describes ([Writing `values` and `set`](../guides/named-queries.md#writing-values-and-set)) |
| `returning` | array of strings | none | Columns of the written rows to answer |
| `batchParam` | string | none | `op: "insert"` or `"upsert"` only: the parameter carrying the rows; its `params` entry needs `maxItems` |
| `params` | object | `{}` | As for a named query. A mutation's parameter is required when `required` is omitted: write `"required": false` on one an `ifParam` names |
| `version`, `deprecatedAt`, `sunsetAt` | string | none | As for a named query |

An absent optional parameter compared by `eq` / `ne` binds as `isNull` / `isNotNull`; as an item of an `in` list it is `NAMED_QUERY_PARAM_REQUIRED`. A `where` written in the earlier `WhereClause` form (`{"and": [{"column": …, "op": …}]}`), or an `orderBy` item with `column`, is refused `QUERY_FORM_RETIRED` at its member (for example `/schema/namedMutations/<name>/where`).

<!-- the form of golden write-where (a Bool Expr) with an ifParam conjunct (golden named-apply's form) -->
```json
"namedMutations": {
  "closeSmallPositions": {
    "op": "delete",
    "table": "positions",
    "limit": 100,
    "where": { "type": "call", "fn": "and", "args": [
      { "type": "call", "fn": "eq", "args": [{ "type": "colRef", "col": "accountId" }, { "type": "param", "name": "accountId" }] },
      { "type": "ifParam", "param": "maxQty",
        "then": { "type": "call", "fn": "lte", "args": [{ "type": "colRef", "col": "qty" }, { "type": "param", "name": "maxQty" }] } }
    ] },
    "orderBy": [{ "expr": { "type": "colRef", "col": "qty" } }],
    "params": { "accountId": { "required": true }, "maxQty": { "required": false, "min": 0 } }
  }
}
```

### `materializedQueries.<name>`

| Member | JSON type | Default | Meaning |
|---|---|---|---|
| `spec` | object | none, **required** | The query: a `NamedSpec` under the `Maintainable` restriction (below). One source table, no join. The server **derives** the kind of result from its shape: a `where` and a `select` of columns is a filter; a `group` with `aggregates` an aggregate; a `group.pick` of one row per key ordered by one column a latest-per-key result (descending) or a first-per-key result (ascending); a `pick` of more rows, or with no `by`, a top-N |
| `updateMode` | string | `"async"` | `"async"` or `"sync"` |
| `storage` | object | none | `{ "storageTemperature": "Auto" \| "HotOnly" \| "ColdPreferred" }` for the result table |
| `maxCoalesceMs` | integer | `0` | `0..60000`: how long an `async` result's batches coalesce before one apply. Ignored by a `"sync"` query; refused beside `"currency": "rebuild"` |
| `window` | object | none | `{ "keep": "<n>m" \| "<n>h" \| "<n>d" \| "<n>w", "column"? }`: keep only recent rows by a time column; `n` is `1..100000` |
| `currency` | string | `"current"` | `"current"` (maintained off the commit) or `"rebuild"` (never maintained incrementally; rebuilt once its sources are quiet, or on `:refresh`). Not with `updateMode: "sync"` or `maxCoalesceMs` |

What `Maintainable` refuses in `spec` (code `QUERY_SHAPE_NOT_MAINTAINABLE`, at the member):

| Stage | Refused |
|---|---|
| `joins` | no join in a maintained result yet (BL-010) |
| `having` | a result maintains its groups, not a filter over them |
| `distinct` | not a maintained shape |
| `orderBy` | a result is read with its own order |
| `offset`, `limit`, `after` | a result is the whole set; it is paged when read |
| `params` | a result is maintained with no caller to bind a parameter |
| `now()` | read once per query, so a maintained result cannot keep it current |
| the spec as a whole | one of: filter (`where` + `select` of columns); aggregate (`group.by` of columns or `dateTrunc(minute \| hour \| day \| week \| month \| year, column)`, aggregates `count`, `sum`, `min`, `max`, `avg`, `first`, `last` over columns, `first` / `last` ordered by one column); latest- / first-per-key (`group.by` of columns, `pick` of one row ordered by one column); top-N (`pick` of more than one row, or no `group.by`, ordered by one column) |

- **A result's column list is fixed when the query is created.** A spec with no `select` (a filter or a pick that carries every column) has its list filled in from the source's columns at create, and the stored spec shows it. A column added to the source later reaches no result. A declaration with no `select` matches that stored list: applying it again is no change, while a declaration that names a different list replaces the query.
- A change to the query's definition (its `spec`, `window`, `currency` or `maxCoalesceMs`) replaces the query: it is rebuilt. A result is read by its name through `POST /query` with `from.table` set to it.
- The members of the earlier shape (`type`, `sourceTable`, `groupBy`, `orderBy`, `descending`, `select`, `aggregates`, `predicate`, `computed`, `n`) are refused `QUERY_FORM_RETIRED` at the member (for example `/schema/materializedQueries/<name>/type`); an aggregate's output is named by its `as`, and a computed output is a `select` expression.

<!-- golden: mq-aggregate, as a declaration entry (the spec without its database) -->
```json
"materializedQueries": {
  "ordersPerDay": {
    "spec": {
      "from": { "table": "orders" },
      "group": {
        "by": [
          { "expr": { "type": "call", "fn": "dateTrunc", "args": [{ "type": "literal", "value": "day" }, { "type": "colRef", "col": "placedAt" }] }, "as": "day" },
          { "expr": { "type": "colRef", "col": "customerId" } }
        ],
        "aggregates": [
          { "fn": "count", "as": "n" },
          { "fn": "sum", "arg": { "type": "colRef", "col": "amount" }, "as": "total" }
        ]
      }
    },
    "updateMode": "async"
  }
}
```

### What an old declaration gets

Every member of the earlier shapes is refused `400 QUERY_FORM_RETIRED` at `schema/apply` and at start, naming the member, its replacement and protocol 4, with a `path` into the apply body, and **nothing is stored**: a named query's `table`, `where`, `select`, `selectExpr`, `joins`, `orderBy`, `distinct`, `aggregates`, `groupBy`, `perKey`, `limit`, `offset`, `limitParam`, `offsetParam` and a parameter's `serverTime`; a named mutation's `WhereClause` `where` and `orderBy[].column`; a materialized query's `type`, `sourceTable`, `groupBy`, `orderBy`, `descending`, `select`, `aggregates`, `predicate`, `computed` and `n`. A stored named query written by an earlier build is refused when the server loads it (`FILE_FORMAT_REFUSED`, `kind=named-query`, naming the file), and a stored named mutation of the earlier shape is refused at load naming its file: define each again. There is no converter.

---

## The overlay

With the process setting `Aouda:Environment` set to `E`, the server also reads `aouda.E.json` **in the same directory** and merges it
over the file before anything else is checked. The merge is [RFC 7396](https://www.rfc-editor.org/rfc/rfc7396) exactly:

| In the overlay | Result |
|---|---|
| an object member | merged into the file's member, recursively |
| a string, number or boolean | replaces the file's value |
| **an array** | **replaces the file's array whole** (it is not merged item by item) |
| `null` | removes the member |
| a member the file does not have | added |

The overlay may not carry `version` (`DECLARATION_OVERLAY_INVALID`; the version is the file's). An overlay that exists and cannot be
read or is not a JSON object is `OVERLAY_UNREADABLE` (an error; the file is **not** read alone instead); one that does not exist is
`OVERLAY_ABSENT` (info) and the file is read alone. A finding about a value the overlay supplied names the overlay file.

`Aouda:Environment` is a name, not a path: letters, digits, `_`, `.` and `-`, not starting with `.`, at most 64 characters. Anything
else (`..`, `a/b`, a space) is `SETTING_INVALID` and no file is looked for.

## The process settings

These are read from **settings**, never from the file:

| Setting | Switch | Environment variable | Meaning |
|---|---|---|---|
| `Aouda:Declaration` | `--declaration PATH` (`aouda start`, `aouda plan`) | `AOUDA_DECLARATION`, `Aouda__Declaration` | The path of `aouda.json`. Absolute, or relative to the working directory. **No default**: unset, nothing is declared (`declaration: none` in the log and the plan). An empty value counts as unset (a compose pass-through of a variable that is not set). Set to a file that is missing, a directory or empty is a refusal (`DECLARATION_UNREADABLE`, or `CONFIGURATION_INVALID` for a value of only whitespace); a missing file is a fault of the environment (exit 1: a volume not yet mounted clears when it is) |
| `Aouda:Environment` | `--env NAME` | `AOUDA_ENVIRONMENT`, `Aouda__Environment` | The environment whose overlay is read (above); one per process. Unset: no overlay is looked for |

A reload (`aouda reload`) reads the file and its overlay again from the path the running server was started with. A changed
`Aouda:Declaration` or `Aouda:Environment` is reported `restartRequired` and is not followed; a file that disappears or cannot be read
refuses the reload and changes nothing.

## The old settings are refused

`Aouda:Databases` is **no longer read** from any configuration source (`appsettings.json`, the environment, a switch). A start or a
plan that finds one refuses it with `SETTING_REMOVED`, one finding per database and member, naming the member of `aouda.json` that
replaces it and never showing the value. Beyond 50 findings one more says how many were left out. This is the whole mapping:

| Removed setting | Replacement |
|---|---|
| `Aouda:Databases:<db>:Kind` | `databases.<db>.kind` |
| `Aouda:Databases:<db>:AuthDatabase` | `databases.<db>.authDatabase` |
| `Aouda:Databases:<db>:SchemaFile` | `databases.<db>.schema` |
| `Aouda:Databases:<db>:SchemaEnvironment` | the process setting `Aouda:Environment` (`--env`, `AOUDA_ENVIRONMENT`) |
| `Aouda:Databases:<db>:SchemaAllowDestructive` | `databases.<db>.schemaAllowDestructive` |
| `Aouda:Databases:<db>:Durability` | `databases.<db>.durability` |
| `Aouda:Databases:<db>:ReplicationMode` | `databases.<db>.replicationMode` |
| `Aouda:Databases:<db>:WriteConcern` | `databases.<db>.writeConcern` |
| `Aouda:Databases:<db>:WriteConcernTimeoutMs` | `databases.<db>.writeConcernTimeoutMs` |
| `Aouda:Databases:<db>:OnWriteConcernTimeout` | `databases.<db>.onWriteConcernTimeout` |
| `Aouda:Databases:<db>:MemoryWeight` | `databases.<db>.memoryWeight` |
| `Aouda:Databases:<db>:MaxMemoryShareBytes` | `databases.<db>.maxMemoryShareBytes` |
| `Aouda:Databases:<auth>:Roles` | `databases.<auth>.roles`, each role `{ "statements": [...] }` |
| `Aouda:Databases:<db>:MaxMemoryBytes` (refused before this, too) | `databases.<db>.maxMemoryShareBytes` and `databases.<db>.memoryWeight` |
| `Aouda:Databases:<db>:EnableWal`, `DataDurability` (refused before this, too) | `databases.<db>.durability` |

`Aouda:Databases:<db>:DefaultTemperature` has no replacement (**Freeze-1, next train**): the option is deleted, so the setting is
refused like any other under `Aouda:Databases` and there is no member of `aouda.json` to move it to.

Setting `Aouda:Declaration` and `Aouda:Databases` together is the same refusal: the two are never merged.

(**BL-1464, 0.16.0**) The old ways of declaring operators and keys are refused the same way, every setting under the three
sections (a misspelt member too) and the two systemd credentials when present, before any database opens. An empty value (a compose
`${VAR:-}` pass-through of an unset variable) is not set and is not refused:

| Removed | Replacement |
|---|---|
| `Aouda:Auth:Keys` (the identities file) and anything under it | each key's principal in `databases.<auth>.principals` or `server.principals`, with its `credentials`: a `derivedKey` from the file's `keyRoot`, or a stored key `{ "id", "sha256" }` |
| `Aouda:Auth:Bootstrap` and the systemd credential `aouda-server-key` | a `server.principals` entry holding the role `admin`, with a `derivedKey` or a stored key |
| The first-operator email and password settings, and the systemd credential `aouda-admin-password` | a `server.principals` entry named by the email, holding `admin`, with a password seed `{ "file" }` or `{ "env" }` (applied once, at creation, with a forced change) |

The embedded engine (`Aouda.Testing`, the dev server's own primary database) is not a configuration source and is not refused: it
declares its databases in code.

## Codes

| Code | Severity | Meaning |
|---|---|---|
| `DECLARATION_UNREADABLE` | error | The file named by `Aouda:Declaration` is missing, a directory or cannot be read |
| `DECLARATION_INVALID_JSON` | error | Not JSON (the line and position, never the text), or a duplicate member |
| `DECLARATION_SHAPE_INVALID` | error | A member of the wrong JSON type, or a value its member cannot hold |
| `DECLARATION_UNKNOWN_MEMBER` | error | A member the grammar does not have, or spelled in another case |
| `DECLARATION_VERSION_UNSUPPORTED` | error | `version` is absent or is not `1` |
| `DECLARATION_OVERLAY_INVALID` | error | The overlay carries `version` |
| `OVERLAY_ABSENT` | info | No overlay for the environment; the file is read alone |
| `OVERLAY_UNREADABLE` | error | The overlay exists and cannot be read, is empty or is not a JSON object |
| `DATABASE_KIND_INVALID` | error | A database has no `kind`, or one other than `data` and `auth` |
| `SETTING_REMOVED` | error | An `Aouda:Databases` setting, or (**BL-1464, 0.16.0**) an `Aouda:Auth:Keys` / `Bootstrap` / first-operator setting or the `aouda-server-key` / `aouda-admin-password` credential; names what replaces it |
| `DATABASE_FIELD_INVALID`, `DATABASE_FIELD_NOT_FOR_KIND`, `DATABASE_NAME_INVALID`, `DATABASE_NAME_DUPLICATE`, `DATABASE_NAME_RESERVED`, `DATABASE_AUTH_NOT_STRICT`, `DATABASE_LINK_INVALID`, `DATABASE_LINK_NOT_AUTH` | error | The value rules of a database entry (a value out of range, a member the kind does not take, a name the server refuses, a durability other than `strict` on an `auth` database, a link that cannot be); unchanged by the file |
| `DATABASE_LINK_UNDECLARED` | warning | `authDatabase` names a database the file does not declare: the start links to it only if the data directory has it as an application auth database |
| `SETTING_INVALID` | error | `Aouda:Environment` is not a name |
| `CONFIGURATION_INVALID` | error | `Aouda:Declaration` is set to only whitespace, or a value that is not a path |

Every code with its stage, its exit status and its remedy is in [Declaration Finding Codes](plan-codes.md).
