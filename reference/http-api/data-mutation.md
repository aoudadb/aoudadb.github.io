---
title: "HTTP API: writes, graph and vector"
parent: "HTTP API"
grand_parent: "Reference"
nav_order: 9
---

Part of the [HTTP API reference](../http-api.md): Insert, update, upsert, delete, batch, and the graph and vector routes.

### Data Mutation Endpoints

#### Column arrays: the write body

(**Lead S12, 0.6.0; breaking**) **Every JSON write body sends its rows as column arrays** — the shape a query result already
has. It is read the same way on every surface: `POST …/tables/{name}/rows`, a bulk-load [`:append`](bulk-load.md#post-jobidappend) sent as JSON,
a WebSocket [`stream_rows`](websocket.md#stream_rows), a [branch insert](schema-and-branches.md#post-apidatabasesdbbranchesnameinsert), a named mutation's
[`batchParam`](named-queries.md#named-mutations) argument, and the [schema seed](schema-and-branches.md#schema-seed) (`aouda.seed.json` too). Each surface keeps its own
fields beside these three:

```json
{
  "columns": ["id", "ts", "price"],
  "data": [
    [1, 2, null],
    ["2026-10-18T09:00:00Z", "2026-10-18T09:00:01Z", "2026-10-18T09:00:02Z"],
    [1.5, 2.5, 3.5]
  ],
  "absent": { "id": [2] }
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `columns` | string[] | Yes | The column names: distinct, non-empty. |
| `data` | array[] | Yes | **One array per column**, in the order of `columns`, all the same length — that length is the row count. Row *i* is index *i* of every array. |
| `absent` | object? | No | Per column, the row indexes whose cell is **not given**: `{"<column>": [rowIndex, …]}`. The `data` slot of an absent cell must be `null`. |

**Absent is not null.** An absent cell is what a key left out of a row object used to be: an absent `autoIncrement` cell is
generated, and an absent column that has a default takes its default. An explicit `null` is a null — an `autoIncrement` cell sent as `null` is not generated. In the example,
rows 0 and 1 give their ids and row 2's is generated. A column absent in **every** row can simply be left out of `columns`; `absent`
is only needed when some rows give a column and others do not. **A bulk-load `:append` applies defaults
too**, for a JSON body as for a frame and at either `validation` level: an absent cell takes its column's default, and an absent
`autoIncrement` cell is generated. Until then a bulk load stored an absent cell as null (a NOT NULL column: the type's default, `""`
or `0`).

**Values** are read as before: an integer is an integer, a fraction keeps the scale it is written with, a string is a string, and an
array (a vector, an array column's value) is converted the way the column's type takes it. A value is judged exactly as the same
cell sent in a [column-batch frame](bulk-load.md#the-column-batch-frame-acb2) — the same conversions, the same errors.

**One rule per value, on every write surface** — `POST …/rows`, a branch insert, the
`set` of `PATCH …/rows` and `rows/batch`, `stream_rows`, `:append`, a named mutation's parameter, literal and `batchParam` rows, a
seed, and the embedded engine:

- **A number written to a `String` column is stored as its text as sent**: `2.50` is `"2.50"`, `1E+17` is `"1E+17"`, and `1`
  beside `2.5` in one column is `"1"`. Until then the text was rebuilt from the number's value (`"1.0"`, `"100000000000000000"`,
  `"2.5"`, depending on the surface). A seed keeps refusing a number for a `String` column (*"expected string for type String, got
  number"*).
- **A JSON array or object written to a scalar column is refused** — a `String` column included; an array column and a vector take
  an array. It is `400 INVALID_REQUEST` naming the column (and the row, where the body has rows): *"Column 'note': a JSON array is
  not a String value — send text as a JSON string (an array goes in an array column)."*; on a named mutation it is
  `400 NAMED_QUERY_BIND_FAILED` naming the parameter (*"Parameter 'v' expected a scalar value for its String column, got Array
  …"*); on `stream_rows`, an `error` naming the row and the column. Until then a `String` column stored the value's JSON text or a
  type name (`System.Collections.Generic.List`1[System.Object]`), and `PATCH` of an array into a number column answered
  `500 INTERNAL_ERROR`. A read follows the same rule: a `literal` that is an array or an object is never a value
  (`400 INVALID_REQUEST` at the `literal`'s `value`), whatever it is compared with; `in` / `nin` take their list as arguments — see
  [Where Clause](databases-and-queries.md#where-clause).
- **A scalar `-0` is stored as `0`** in a `Double` and a `Float32` column, whatever carried it: a JSON body always stored `0`; a
  frame's cell, a named mutation's parameter, literal or `setExpr`, a seed and the embedded engine kept the sign. An
  [array column](../../guides/array-columns.md)'s element keeps its `-0`.
- **A numeric string written to an integer column stays accepted** (`"0012"` is `12`), except for a named mutation's integer
  parameter, which refuses a string (*"Parameter 'id' expected integer, got String"*).

(**BL-035, 0.9.0**) **An [array column](../../guides/array-columns.md)'s slot holds one JSON array per row** (the data is nested
twice), `null` for a null cell, `[]` for an empty one, and a `Byte[]` cell is a base64 string. Numbers are read from their text
(`-0` is kept; a `Float32` is rounded to a float once); an `Int32[]` / `Int64[]` element is an integral number in any notation
(`2.0`, `1e3`), never a fraction or a string; NaN, ±Infinity and the strings `"NaN"` / `"Infinity"` are refused, and so are a null
element, a nested array and a number out of the type's range. At most 65,536 elements and 1,048,576 bytes of elements a value. A
bad value is `400 INVALID_REQUEST` naming the column (`Column 'D': Element 0 of the Double[] value is NaN; …`), or on a named
mutation `NAMED_QUERY_BIND_FAILED` naming the parameter:

```json
{
  "database": "acdocs",
  "columns": ["Id", "D", "B", "S"],
  "data": [
    [100, 101],
    [[1.5, 2.5], null],
    ["AQID", ""],
    [["x", "y"], []]
  ]
}
```

**Refused (`400`, nothing written):** `columns` and `data` that do not match (a different number of arrays, arrays of different
lengths, a name given twice), an `absent` that names a column `columns` does not, a row past the body, a row twice, or a cell whose
`data` slot is not `null`. The message names the column and the row. **A body that still carries `rows`** — row objects, the shape
every write surface took up to this train — is refused **`400 ROW_OBJECTS_UNSUPPORTED`**, naming the shape to send. There is no
fallback: upgrade the client. The SDKs' insert helpers keep taking rows and pivot them for you — `Aouda.Client` from this train,
`@aouda/client` from **Lead S14** (the same train).

To turn row objects into this shape: collect every key any row has as `columns` (in first-seen order), give each column an array
with one slot per row, and put a row's value in its slot — or, when that row has no such key, `null` in the slot and the row's index
in `absent[column]`.

#### `POST /api/databases/{db}/tables/{name}/rows`

Insert one or more rows into a table.

**Request Body** (**Lead S12, 0.6.0**: [column arrays](#column-arrays-the-write-body); it was `"rows": [{…}]`, now refused
`400 ROW_OBJECTS_UNSUPPORTED`):

```json
{
  "database": "mydb",
  "table": "orders",
  "columns": ["status", "price"],
  "data": [["pending", "shipped"], [100.50, 200.00]],
  "writeConcern": "majority",
  "identityInsert": false
}
```

The `id` column (an `autoIncrement` key) is left out of `columns`, so both rows' ids are generated.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `database` | string | Yes (v2) | Database name; must match URL path `{db}` |
| `table` | string | Yes | Table name (should match URL path `{name}`) |
| `columns` | string[] | Yes | (**Lead S12, 0.6.0**) The column names. See [column arrays](#column-arrays-the-write-body). |
| `data` | array[] | Yes | (**Lead S12, 0.6.0**) One array of values per column, all the same length. |
| `absent` | object? | No | (**Lead S12, 0.6.0**) Per column, the rows whose cell is not given (not null). |
| `writeConcern` | string? | No | Write-concern override for this request. Allowed: `"one"`, `"majority"`, `"all"`. Null/omitted = use table/database default. On a replica-set member, `majority` waits until ⌊N/2⌋ + 1 of the set's voting members (`Members`, the arbiter included), counted among the data-bearing ones and the primary included, hold the write durably in their logs — a number fixed by the configuration, never by which replicas are connected; `all` waits for every data-bearing member. A standalone server waits for nothing (`writeConcernStatus` is null). On a database at durability `os`, `majority` and `all` are refused `400 WRITE_CONCERN_UNSUPPORTED_FOR_DURABILITY` before anything is written (an `os` member's writes are durable in the page cache only, so no majority holds them through a power loss); `one` is accepted. |
| `shape` | object? | No | `{ "<column>": "<type>" }`: the type of each column this insert **adds** to an `inferred` or `open` table, spelled as a column definition spells it (`"Int64"`, `"Timestamp"`, `"Decimal(18,4)"`; an array, vector or `Expression` type is `400`). A column the insert names that the table lacks and this does not name is typed by its values. An entry for a column the table has, of another type, is `400 INVALID_REQUEST` (a type mismatch). A column-batch frame has no `shape`: its columns take the frame's kinds. See [Writes add columns](../../guides/schema.md#writes-add-columns). |
| `identityInsert` | bool? | No | When `true`, enable **identity-insert** for this request (SQL Server `IDENTITY_INSERT` / Bond `isAutoIncrementDisabled: true`). Every `autoIncrement` column must be given (not absent) and non-null on every row; values (including literal `0`) are stored as-is with **no** ID allocation; after a **successful** insert the runtime counter advances to `max(inserted)` per autoIncrement column so subsequent normal inserts do not collide. Null/`false` = default behavior: `0` means auto-generate and `generatedValues` returns the allocated id; **omitting** the column (leaving it out of `columns`, or listing the row in `absent`) means the same as `0`. An explicit non-zero id without the flag is stored, and the counter moves past it before the insert commits, so a later generated id cannot repeat it (**ColumnarMerge S02, 0.2.0**) — as a JSON integer, a numeric string (`"300"`) or an integral number (`5.0`, `1e2`) alike, each stored as that integer (**BL-703, 0.2.0**; a string id used to be stored without moving the counter, and a fractional form failed with a `500`). |

**Response:** `200 OK`

```json
{
  "rowsInserted": 2,
  "executionMs": 5,
  "generatedValues": {
    "columns": ["id"],
    "data": [[42, 43]]
  },
  "writeConcernStatus": {
    "requested": "majority",
    "achieved": "majority",
    "acksReceived": 2,
    "acksRequired": 2,
    "wasDegraded": false
  }
}
```

| Field | Type | Description |
|-------|------|-------------|
| `rowsInserted` | number | Number of rows successfully inserted |
| `executionMs` | number | Server-side execution time in milliseconds |
| `generatedValues` | object? | Generated values for auto-increment columns, as column arrays (**Lead S12, 0.6.0; breaking**: it was an object keyed by row index, `{"0": {"id": 42}}`): `columns` names the generated columns and `data` holds one array per column with **one cell per request row** — the value generated for that row, or `null` where the row gave its own value. Row *i* of the request is index *i*. Only present when the server allocated IDs — so not under `identityInsert: true`, where client-supplied values are stored as-is. A generated id is unique for the table's life: the server never returns it again, also after a restart and when the row that held it was deleted, truncated, expired below a retention horizon or stored only as a `tee`'s copy; ids may have gaps (ids are reserved in blocks of 1,000, so a crash can skip up to one block; a clean restart does not) ([Schema — counter recovery](../../guides/schema.md#scenario-5-enable-autoincrement-on-an-existing-integer-column)). On a table whose `route` sends the rows to several targets, each request row carries the value **its own target** generated, and `columns` is every generated column of those targets (a row's cell is `null` in a column its target does not have); before, only the last target's values came back, placed by that target's own row positions ([Insert transforms](../../guides/insert-transforms.md#route-and-tee)). |
| `writeConcernStatus` | object? | Write-concern acknowledgement details. Null when `writeConcern` is `"one"` (no replication wait). See `WriteConcernStatus` below. |
| `expiredRows` | number? | (**Horizon, 0.5.0**) Rows of the request accepted and left out because their time lay below the table's [retention](../../guides/retention.md) horizon, or was an explicit `null` in a nullable time column — never stored, never returned, not in `rowsInserted`. A row that omits the column is not counted (it is stored, hidden by every read and dropped by the next flush). **Omitted when 0** (always, on a table without retention). Not reported by `POST …/rows/batch` or the WebSocket write stream. An insert or upsert whose every row expired writes nothing to its table (a [tee](../../guides/retention.md#writes-below-the-horizon-expiredrows)'s copies still land in their targets), and answers a token at the position the database had reached; on a replica-set member it waits for its write concern there. It answered a token at position 0 and waited for nothing. |

**Materialized queries follow the insert, off its commit (**WorkloadCore S09, 0.3.0**).** An insert hands its change batch to its
table's queries' maintainers at its commit, in the table's commit order and without waiting, and they apply it in the
background. The `200` does not wait for them, so right after it a query may be a moment behind: read with the insert's
consistency token (`token` / `X-Aouda-Token`) to wait for them, as for any other write. In 0.2.0 (**ColumnarMerge
S11**) an insert wrote its table's aggregate and latest / first-per-key queries inside its own commit, before the
`200`. See [Materialized queries](../../guides/materialized.md#27-core-concepts-and-mental-model).

**Identity-insert (`identityInsert: true`):**

```json
{
  "database": "mydb",
  "table": "orders",
  "identityInsert": true,
  "columns": ["id", "status"],
  "data": [[1000, 0], ["seeded", "zero-is-literal"]]
}
```

- Stores client-supplied autoIncrement values as-is (including literal `0` — does **not** mean “please generate”).
- Requires every autoIncrement column on every row; missing, absent or `null` → `400` / clear error; no partial insert.
- After success, the next normal insert with `id: 0` receives `max(inserted) + 1`. Omitting the column is still `400` (BL-429).
- Does **not** flip catalog `autoIncrement` (use schema apply / Studio Toggle AutoId for that — BL-126).
- For large seed/reseed jobs, prefer bulk-load `options.identityInsert` (see [Bulk Load API](bulk-load.md#bulk-load-api)).

**The column-batch frame body** (**BL-695 / ColumnarCore S06, 0.2.0**):

The same endpoint also accepts **one column-batch frame** — `Content-Type: application/vnd.aouda.column-batch-v2` (`ACB2`,
**Lead S09, 0.6.0**: one data frame, then the body's end frame), the binary layout bulk-load
[`:append`](bulk-load.md#the-column-batch-frame-acb2) takes. An `ACB1` body or the retired `application/vnd.aouda.column-batch` type is
`415 FRAME_VERSION_UNSUPPORTED`, and nothing is inserted. The rows
insert exactly as the same rows sent as JSON would: the same values, defaults, generated ids, errors and messages. A
frame carries values, not JSON text, so where the text matters the server reads the frame's rows as JSON: a number sent
into a `String` column is stored as its JSON text (`2.50`, not a culture's `2,50`), whatever the server's culture.
(**LoadSpeed S13, 0.4.0**) A frame's decimal column has one scale, its largest, so such a number is stored at that
scale in a `Decimal(p,s)` column: `3` sent beside `2.50` is stored as `3.00`. (the maintainer's decision `Q3-Q6`) **A scaled decimal frame column (kind 8 or 10) stored into a `String` column is the value's shortest text**: `1.50` is stored `1.5`, `3` beside `2.50` is stored `"3"` and `"2.5"`, and `1.2345` beside `1.5000` is `"1.2345"` and `"1.5"` — the frame column's scale (up to this train `1.5000`) does not show in the text. A client
that writes its own frames should send a number whose JSON text uses an exponent (`1E+17`) as JSON instead: the frame
cannot say which text it had. **A JSON body keeps each number's text as sent**, trailing zeros included: `3` beside `2.50` is
stored `"3"` and `"2.50"` there (see [values](#column-arrays-the-write-body)).

- (**BL-035, 0.9.0**) **An array column's frame column (kind 9) must carry the column's own element kind**: nothing is widened
  (an `Int32` run for a `Double[]` column, or an array column sent to a scalar column, is `400 INVALID_REQUEST` naming the column —
  *"Column 'D' is Double[]; the frame sends Int32 elements (an array column's frame carries its own element kind, Double; nothing is
  widened)."*). The JSON body is more forgiving: an integral number is accepted in a `Double[]` column.
- A frame has no envelope: the **database and table are the URL's**, and `identityInsert` / `writeConcern` are query
  parameters — `POST /api/databases/mydb/tables/orders/rows?identityInsert=true&writeConcern=majority`. (On a JSON body
  those query parameters are ignored; the body's own fields apply.)
- **One data frame per request.** A body holding two is `400 INVALID_REQUEST`; so is a body that is not a valid `ACB2` body
  (no end frame, a frame out of sequence, an end frame that counts other rows).
- The response is the JSON above.

**How a client knows.** Every response the endpoint itself returns — success or error — carries
`Accept-Post: application/json, application/vnd.aouda.column-batch-v2` (a request refused before it, by authentication or an
unsupported `Content-Type`, gets none; browsers can read the header through CORS), and `GET /admin/capabilities` lists
`insertColumnBatch: true`. A server that predates this does not send the header, and answers a frame with
`415 Unsupported Media Type`. The official SDKs send JSON until they have seen the header (see [.NET](../../clients/dotnet.md)
and [TypeScript](../../clients/typescript.md)). `@aouda/client` goes back to JSON on a `415` and stays on JSON for **five
minutes**, whatever a later response advertises (**BL-716, 0.2.0**). (**BL-980, 0.4.0**) `Aouda.Client` no longer
does: a `415` on a frame is an error like any other — the fallback existed only for an older server behind the same address,
and pre-1.0 the client and server are upgraded together. The advertisement itself is unchanged.

**JSON is read into columns too.** A JSON body is not deserialized into one dictionary per row: the server reads each
array of `data` straight into the table's typed columns (**Lead S12, 0.6.0**: the arrays are the body's own, where it located
`rows` before), with the same conversions as before (a number in a `String` column is stored as its JSON text; `"12"` in an integer
column is parsed). It accepts `application/json`, `text/json` and `application/*+json`, with or without a UTF-8
byte-order mark. Two visible differences: a body that is not valid JSON is now a `ProtocolError` `400 INVALID_REQUEST`,
like every other error of this endpoint, and an empty body is `400 MISSING_DATABASE`.

**`WriteConcernStatus` object:**

| Field | Type | Description |
|-------|------|-------------|
| `requested` | string | The write concern level that was requested. |
| `achieved` | string | The write concern level that was actually achieved. |
| `acksReceived` | number | Number of secondary ACKs received. Members whose acknowledgement counts: each counts once, and only for the stream connection it was made on. |
| `acksRequired` | number | Number of secondary ACKs required. By membership: ⌊N/2⌋ for `majority` (the primary is the one more), every other data-bearing member for `all`. |
| `wasDegraded` | boolean | Whether the write was degraded due to timeout. A concern not met is answered by the table's or database's `onWriteConcernTimeout`: `Degrade` / `DegradeAndLog` degrade it here, `Fail` answers `504 WRITE_CONCERN_TIMEOUT` instead — `Fail` is the default on a replica-set member, `DegradeAndLog` on a standalone. A primary demoted or shut down while the write waits answers the same way at once, never `achieved`. |

**Errors:**

| Code | Status | When |
|------|--------|------|
| `TABLE_NOT_FOUND` | 404 | Table does not exist |
| `ROW_OBJECTS_UNSUPPORTED` | 400 | (**Lead S12, 0.6.0**) A JSON body with `rows` (row objects). Send [column arrays](#column-arrays-the-write-body). Nothing is inserted |
| `INVALID_REQUEST` | 400 | Missing `columns` / `data`, column arrays that do not match (see [column arrays](#column-arrays-the-write-body)), invalid column name, schema mismatch, `identityInsert: true` with a missing, absent or `null` autoIncrement column, a body that is not valid JSON, a frame body that is not one valid column-batch frame, a frame `Double` cell that is NaN or ±Infinity (**BL-716, 0.2.0** — JSON cannot carry them either), a string cell that is not valid UTF-8 (**BL-716, 0.2.0**), a JSON array or object for a scalar column (see [values](#column-arrays-the-write-body)), or a frame column of the retired 128-bit `Decimal` kind 6 (**LoadSpeed S13, 0.4.0**; see [the frame](bulk-load.md#post-jobidappend)) |
| — | 415 | A `Content-Type` other than `application/json`, `text/json`, `application/*+json` or `application/vnd.aouda.column-batch-v2` |
| `FRAME_VERSION_UNSUPPORTED` | 415 | (**Lead S09, 0.6.0**) An `ACB1` frame body, or the retired `application/vnd.aouda.column-batch` type. The message names the version found and the one expected. Nothing is inserted |
| `INVALID_VALUE` | 400 | Value type does not match column type |

#### `PATCH /api/databases/{db}/tables/{name}/rows`

Update rows matching a `where` expression.

**A write's `where` is an expression**. On `PATCH` and `DELETE …/rows`, on each `rows/batch` operation and in a named mutation, `where` is an [`Expr` of type `Bool`](databases-and-queries.md#where-clause) over the target table's columns, the same expression a read takes — same functions, same three-valued logic, same literal typing — under the **`RowPredicate`** restriction: a `colRef` names no `source` (`400 QUERY_SOURCE_NOT_IN_SCOPE`), there is no aggregate, and `param` and `ifParam` exist only in a named mutation (`400 QUERY_PARAM_UNBOUND`, `400 NAMED_QUERY_OPTIONAL_PREDICATE_INVALID`). A `where` is required (`400 INVALID_REQUEST` at `/where`); the literal `{"type": "literal", "value": true}` is an explicit "every row". The rows a write reaches are exactly the rows the read of the same `where` returns, and a `where` the read refuses is refused the same way, with the same code and `path` (`/where/args/0/col`; `/operations/2/where` in a batch), **before any row is touched**. The old `{"and": […]}`, `{"or": […]}` and `{"column", "op", "value"}` forms are `400 QUERY_FORM_RETIRED` at `/where` ([Retired members](databases-and-queries.md#retired-members)); `orderBy` is a list of `{ "expr", "descending" }` items, and `{"column": …}` is retired too.

<!-- golden: write-where -->
```json
{
  "database": "shop",
  "where": {
    "type": "call", "fn": "eq",
    "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "cancelled" } ]
  }
}
```

That body is the `DELETE …/tables/orders/rows` of the golden `write-where`: it deletes the cancelled orders — the rows a read of `orders` with the same `where` returns.


**Request Body:**

```json
{
  "database": "mydb",
  "where": {
    "type": "call", "fn": "and",
    "args": [
      { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "pending" } ] },
      { "type": "call", "fn": "gt", "args": [ { "type": "colRef", "col": "price" }, { "type": "literal", "value": 100 } ] }
    ]
  },
  "set": {
    "status": "shipped",
    "updated_at": "2026-02-06T12:00:00Z"
  },
  "writeConcern": "majority"
}
```

A `set` that names a column an `inferred` or `open` table lacks adds it (nullable), typed by the optional `"shape": { "<column>": "<type>" }` — the same spelling as an insert's — or, for a plain value, by the value; a `setExpr` target the table lacks needs a `shape` entry (`400` otherwise). A `declarative` table answers `409 SCHEMA_EVOLUTION_FORBIDDEN`. The batch route's updates (`POST …/rows/batch`) add by their `set` values only: they have no `shape`. See [Writes add columns](../../guides/schema.md#writes-add-columns).

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `database` | string | Yes (v2) | Database name; must match URL path `{db}` |
| `where` | `Expr` | Yes | A `Bool` expression over the table's columns, the query spec's (see above and [Where Clause](databases-and-queries.md#where-clause)). Missing: `400 INVALID_REQUEST` at `/where`. The old and/or form: `400 QUERY_FORM_RETIRED` |
| `set` | object | Yes | Column values to update. Keys are column names, values are new values. Server returns 400 if missing or empty. Server validates column names exist in schema. |
| `writeConcern` | string? | No | Write-concern override. Allowed: `"one"`, `"majority"`, `"all"`. Null/omitted = use table/database default. |

**Response:** `200 OK`

```json
{
  "rowsUpdated": 3,
  "executionMs": 12,
  "writeConcernStatus": null
}
```

| Field | Type | Description |
|-------|------|-------------|
| `rowsUpdated` | number | Number of rows affected by the update |
| `executionMs` | number | Server-side execution time in milliseconds |
| `writeConcernStatus` | object? | Write-concern acknowledgement details. Null when `writeConcern` is `"one"`. Same structure as in insert response. |
| `token` | string | The update's consistency token: its commit position, in the epoch that wrote it. An update that matched no row answers the position the database had reached and, on a replica-set member, waits for its write concern there, as a delete that matched nothing does. It answered a token at position 0, which a reader takes for the database's first term, and waited for nothing. |

**Note:** `where` is the compare. Returns `rowsUpdated: 0` with 200 status when the predicate matches no rows, on the first scan or on the scan the update runs again after another writer changed a matched row (**BL-1120, 0.6.0**). That 0 is not an error: this call leaves the row unchanged. A predicate that matches N rows updates those N rows in the one transaction and returns N.

**Errors:**

| Code | Status | When |
|------|--------|------|
| `QUERY_FORM_RETIRED`, `QUERY_EXPR_TYPE`, `COLUMN_NOT_FOUND`, `SCHEMA_EXPR_UNKNOWN_FUNCTION`, `QUERY_NULL_COMPARISON`, `QUERY_SOURCE_NOT_IN_SCOPE`, `QUERY_PARAM_UNBOUND` | 400 | The `where` is refused as a read refuses it, with the same code and a `path` into it (`/where/args/0/col`); nothing is applied |
| `TABLE_NOT_FOUND` | 404 | Table does not exist |
| `INVALID_REQUEST` | 400 | Missing `where`, missing/empty SET, or invalid column name in SET; a JSON array or object in SET for a scalar column — for a number column it was `500 INTERNAL_ERROR`, a `String` column stored it as a type name) |
| `AUTH_ROW_DENIED` | 403 | (**BL-1464, 0.16.0**) The row a `set` or `setExpr` would commit is outside the `where` of the caller's `write` statements. Nothing is changed. A row the `where` does not admit to begin with is not matched, and is no refusal. See [Row conditions](../../auth/authorization.md#row-conditions) |
| `MEMORY_BUDGET_EXCEEDED` | 503 | The rows the WHERE matches do not fit the read budget now, as the same `SELECT` would not (**BL-817, 0.3.0**) — other work holds the memory they need. Nothing is changed; `Retry-After` is set. |
| `STATEMENT_TOO_LARGE` | 400 | The rows the WHERE matches alone exceed the most the read path may hold on this database, so no retry can satisfy it (it was this `503` with a `Retry-After`, every time). Nothing is changed; no `Retry-After`. Narrow the predicate and mutate in pieces. |
| `WRITE_CONFLICT` | 409 | (**BL-881, 0.3.0**) Other writers kept changing the matched rows through all 16 attempts, and every attempt's scan still matched `where` (**BL-1120, 0.6.0** — a compare that has stopped matching is 200 with `rowsUpdated: 0`, not 409). Each attempt re-checks its matches at commit and rescans if one changed; (**BL-920, 0.4.0**) with a short pause between attempts — 1 ms doubling to 64 ms, jittered, under a second in all — so a large DELETE under a stream of writes no longer spends them in a burst. Nothing is changed; retry with backoff. See [`WRITE_CONFLICT`](error-codes.md#named-query-streaming-and-data-plane-errors). |

#### `DELETE /api/databases/{db}/tables/{name}/rows`

Delete rows matching a `where` expression (the expression is [`PATCH`'s](#patch-apidatabasesdbtablesnamerows)).

**Request Body (JSON body on DELETE):**

```json
{
  "database": "mydb",
  "where": {
    "type": "call", "fn": "and",
    "args": [
      { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "cancelled" } ] },
      { "type": "call", "fn": "lt", "args": [ { "type": "colRef", "col": "created_at" }, { "type": "literal", "value": "2025-01-01" } ] }
    ]
  },
  "writeConcern": "majority"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `database` | string | Yes (v2) | Database name; must match URL path `{db}` |
| `where` | `Expr` | Yes | A `Bool` expression over the table's columns, as on `PATCH` (see above). Missing: `400 INVALID_REQUEST` at `/where`. The old and/or form: `400 QUERY_FORM_RETIRED` |
| `writeConcern` | string? | No | Write-concern override. Allowed: `"one"`, `"majority"`, `"all"`. Null/omitted = use table/database default. |

**Response:** `200 OK`

```json
{
  "rowsDeleted": 5,
  "executionMs": 8,
  "writeConcernStatus": null
}
```

| Field | Type | Description |
|-------|------|-------------|
| `rowsDeleted` | number | Number of rows deleted |
| `executionMs` | number | Server-side execution time in milliseconds |
| `writeConcernStatus` | object? | Write-concern acknowledgement details. Null when `writeConcern` is `"one"`. Same structure as in insert response. On a replica-set member a delete now waits for its write concern at its own commit, as an insert and an update do, and reports it here; a `majority` or `all` that does not hold in time is `504 WRITE_CONCERN_TIMEOUT` by `onWriteConcernTimeout`. It never waited: the answer had no status and was sent before any replica held the delete, so an acknowledged `majority` delete could be lost in a failover. |
| `token` | string | The delete's consistency token. It names the delete's commit position, in the epoch that wrote it; it was at position 0. A delete that matched nothing answers the position the database had reached, as an update does. |

**Note:** Returns `rowsDeleted: 0` with 200 status when the `where` matches no rows. This is not an error.

**Errors:**

| Code | Status | When |
|------|--------|------|
| `TABLE_NOT_FOUND` | 404 | Table does not exist |
| `QUERY_FORM_RETIRED`, `QUERY_EXPR_TYPE`, `COLUMN_NOT_FOUND`, `SCHEMA_EXPR_UNKNOWN_FUNCTION`, `QUERY_NULL_COMPARISON`, `QUERY_SOURCE_NOT_IN_SCOPE`, `QUERY_PARAM_UNBOUND` | 400 | The `where` is refused as a read refuses it, with the same code and a `path` into it; nothing is deleted |
| `INVALID_REQUEST` | 400 | Missing `where` (`path` `/where`) |
| `MEMORY_BUDGET_EXCEEDED` | 503 | The rows the WHERE matches do not fit the read budget now, as the same `SELECT` would not (**BL-817, 0.3.0**) — other work holds the memory they need. Nothing is changed; `Retry-After` is set. |
| `STATEMENT_TOO_LARGE` | 400 | The rows the WHERE matches alone exceed the most the read path may hold on this database, so no retry can satisfy it (it was this `503` with a `Retry-After`, every time). Nothing is changed; no `Retry-After`. Narrow the predicate and mutate in pieces. |
| `WRITE_CONFLICT` | 409 | (**BL-881, 0.3.0**) Other writers kept changing the matched rows through all 16 attempts. Nothing is deleted; retry with backoff. |

**Concurrent writers (**BL-881, 0.3.0**).** A DELETE or UPDATE that overlaps another write to the same rows commits as if the
two ran one after the other: at its commit it re-checks every row it matched and, if one was deleted or rewritten meanwhile, runs
again from its scan. One answer changes with it: a DELETE whose `WHERE` a concurrent upsert moved a row out of (`WHERE k = 'a'`, the
upsert set `k = 'b'`) now **leaves that row**, where it used to delete it.

**Deleting everything before a time (**Horizon, 0.5.0**).** A `DELETE` whose whole `where` is one `lt` or `lte` comparison of
the table's first cluster column (a `Timestamp` or `Date`) with a literal — with no `limit`, `orderBy` or `returning`, on a tabular table (an
edge table takes the row path) with no vector column that no foreign key references — does not delete row by row:

```json
{
  "database": "market",
  "where": {
    "type": "call", "fn": "lt",
    "args": [ { "type": "colRef", "col": "Ts" }, { "type": "literal", "value": "2026-07-01T00:00:00Z" } ]
  }
}
```

- On a table **with retention** it is an *early expiry*: the table's horizon rises to the cutoff and the segments wholly below it are
  retired; one catalog record (`AdvanceTableHorizon`: the table and the cutoff, a few dozen bytes) is logged for replicas and
  point-in-time restore, no data byte is written, and a later write below the cutoff is counted as `expiredRows`. A cutoff past the
  server's clock takes the row path. While a rebuild of a materialized query over the table holds its horizon, the statement waits,
  and answers `409 WRITE_CONFLICT` after 30 s (BL-1072); retry it.
- On **any other table** it is a delete of the rows that exist when it runs: one log record, the segments wholly below the cutoff
  retired whole, mask bits for the matching rows of the segments that straddle it, the table's materialized queries rebuilt. It
  installs no horizon — a row written later with an older time is visible. A null time is not deleted.

For `lte` the cutoff is the successor of the literal (one tick for a `Timestamp`, one day for a `Date`). `rowsDeleted` is exact. Any other
shape — a second condition, a `limit` — runs as before. Subscribers receive one `horizon` or `range_delete` message, not a `change`
per row (see [`horizon`](websocket.md#horizon) and [`range_delete`](websocket.md#range_delete)). See [Retention](../../guides/retention.md#deleting-everything-before-a-time).

#### `PATCH /api/databases/{db}/tables/{name}/rows` — Extended fields (P27)

The following optional fields extend the standard update request:

| Field | Type | Description |
|-------|------|-------------|
| `setExpr` | `object?` | Expression-based SET values. Keys are column names; values are expression nodes. Evaluated server-side per row. Can be combined with `set` — literal `set` wins on collision. |
| `returning` | `string[]?` | List of column names (or `["*"]` for all) to return after update. Returns post-update values in columnar format under `rows`. |

An expression whose 64-bit integer or 18-digit decimal arithmetic overflows for any matched row refuses the whole update with
`EXPRESSION_OVERFLOW` (**BL-1481, 0.15.0**); `POST …/rows/batch` answers it, and `TRANSFORM_DERIVED_READONLY`, as a 400 (it
answered 500).

#### Expression node format

Each value in `setExpr` is an expression node: the **same `Expr`** a [query spec](databases-and-queries.md#where-clause) takes in `where`, `select` and everywhere else — one grammar, one evaluator. It is evaluated server-side, per matched row, over the table's columns. A computed output of a read is a `select` item whose `expr` is such a node.

```json
{ "type": "arithmetic", "op": "+|-|*|/", "left": <node>, "right": <node> }
{ "type": "colRef", "col": "columnName" }
{ "type": "literal", "value": <scalar or null> }
{ "type": "coalesce", "args": [<node>, ...] }
{ "type": "conditional", "when": <node of type Bool>, "then": <node>, "else": <node> }
{ "type": "call", "fn": "<name>", "args": [<node>, ...], "ignoreCase": <bool> }
{ "type": "cellRef", "table": "t", "key": { "col": { "type": "literal", "value": <v> }, ... }, "column": "c" }
```

`call` takes every function of [the query spec's table](databases-and-queries.md#where-clause): `upper`, `lower`, `trim`, `concat`, `substring`, `round`, `roundTo`, `cast`, `min`, `max`, `abs`, `if`, the comparisons `eq` `ne` `gt` `gte` `lt` `lte`, `and`, `or`, `not`, `isNull`, `isNotNull`, `in`, `nin`, `like` and the date functions. `if`, `and` and `or` evaluate only the operands they need. A `literal`'s `value` is a JSON scalar; an object or an array is never a value. Nothing binds a parameter on a table route: a `param` node in a `setExpr` is `400 INVALID_REQUEST`.

**A literal in a write's arithmetic is typed as on `/query`** (ADR 0076 `D-4`, `D-6`; ADR 0077 `D-5`). A `literal` that is an operand of an `arithmetic` node, or an argument of `roundTo`, `min` or `max`, takes its type from what it meets, by the rule of [Values and types](databases-and-queries.md#where-clause), on the update route, the batch (`POST …/rows/batch`), a named mutation's `setExpr` and the embedded engine's update alike — so a write stores what a `select` of the same expression answers:

- **A number's value does not depend on how it is spelled.** An integral number stays an integer, `1e0` is `1` and `2.5e-1` is `0.25` (a derived column's or a formula's expression reads a number the same way). A fraction beside a decimal operand is that decimal, at its own scale and exactly (`d + 1.1e0` on a `Decimal(38,18)` cell holding `1.123456789012345678` stores `2.223456789012345678`, not a rounded `Double`). A fraction beside an integer, a float or another literal is a `Double`: `Count * 1.1` with `Count = 3` stores `3.3000000000000003` in a `Double` column, as `/query` answers, not `3.3`.
- **A decimal's text is that decimal.** Beside a decimal operand, a string literal that spells a number is that number exactly (here `d + "0.25"` is an `arithmetic` node whose `right` is the `literal` `"0.25"`): `d + "0.25"` and `min(d, "12345678901234567890.123456")` use the decimal, not a null and not a refusal (an SDK's `$inc: "0.25"` on a decimal column sends exactly this). Beside a `Double` or `Float32` operand only `"NaN"`, `"Infinity"` and `"-Infinity"` are read as the float.
- **A text that spells no number for its operand is refused.** `d + "abc"`, any text beside an integer operand (`i + "2"`) and `min(d, "abc")` are `400 QUERY_EXPR_TYPE` with `/query`'s message, at the `path` of the arithmetic or the call (`/setExpr/<column>`; `/operations/<i>/setExpr/<column>` in a batch; `(at /namedMutations/<name>/setExpr/<column>)` in the message when a named mutation is applied), before any row is read or written. Up to this train such an arithmetic stored `null` and answered `200`, and `min` / `max` with a decimal's text were refused `400 SCHEMA_EXPR_UNKNOWN_FUNCTION`.

A literal that is not an operand of those — the whole of a `setExpr` value, a `coalesce` or `conditional` branch — is typed by the column it is written to, so `12345678901234567890.123456` written into a `Decimal(38,6)` column keeps every digit. A **declared** derived or formula column is not a write: its expression still refuses a text argument to `min` and `max` (`SCHEMA_EXPR_UNKNOWN_FUNCTION`).

A written number is read from its text on every write surface, whatever its spelling: an integer column refuses a fraction however many places it has (`400 INVALID_REQUEST` on an update's `set`, a named mutation's `set` and a stream's row), and a number that carries an exponent is the number it spells. The rest of the literal rules, which the write shares with `/query`: a number literal with an exponent past ±1000 beside a decimal or an integer operand is refused `400 QUERY_EXPR_TYPE`; a fraction of more than 18 places beside a decimal is compared exactly (and refused beside a scale-18 operand, where no exact comparison exists); and a double an expression writes into a decimal column is rounded once, half away from zero, at the column's scale — one that does not fit a `Decimal(18,s)` is `400 INVALID_REQUEST` at every magnitude, never a value that wrapped. A write's `where` deeper than 32 levels or past 4 096 nodes is `400 QUERY_EXPR_TOO_LARGE` at `/where` (`/operations/<i>/where` in a batch), as on `/query`.

**A `conditional`'s `when` is an expression node of type `Bool`**: a comparison (`{"type":"call","fn":"gt","args":[{"type":"colRef","col":"score"},{"type":"literal","value":100}]}`, and `eq`, `ne`, `gte`, `lt`, `lte`), `and` / `or` (two or more arguments) and `not` over predicates, `isNull`, `isNotNull`, `in`, `nin` and `like` (`"ignoreCase": true` over strings), a `Bool` column or literal, or an `if` / `coalesce` that yields one. `then` is taken where it is TRUE; `else` where it is FALSE **or UNKNOWN** — a comparison with a null is unknown, and `and` / `or` / `not` are three-valued (SQL `CASE`). A `when` that is no predicate (a number, a string, arithmetic, `upper(…)`) is `400 QUERY_EXPR_TYPE`; an unknown function in it is `400 SCHEMA_EXPR_UNKNOWN_FUNCTION`; a comparison with a `null` literal is `400 QUERY_NULL_COMPARISON` (write `isNull`). A derived column whose `when` is a column declared other than `Bool` is refused at apply (`QUERY_EXPR_TYPE`); a `when` whose value in a row is no Boolean fails that write (`400`).

A `conditional`'s `when` compares a `Timestamp` or `Date` column as a time, as the same predicate in a `where` does: the literal is ISO-8601 text (an instant with any offset for a `Timestamp`, `yyyy-MM-dd` for a `Date`); text that is no time of the column's type (`"yesterday"`) is refused naming the column, **before any row is read** in a request's `setExpr` and `select` expression, and when a definition that holds it is applied — a derived column's `conditional`, a table's `checks`, a route's or a tee's `when`, a named query's or mutation's `where`, a filter materialized query's `where`: `schema/apply` (and its dry run) answers `400` and applies nothing, and `POST …/materialized-queries` answers `400`. A row policy's `where` is not checked when it is defined (its resource may be a wildcard), and a value there that is no time of its column matches no row.

(**ADR 0072, 0.14.0**) `cellRef` reads one value: the `column` of the row of `table` whose full strict primary key is `key` (literal values only). It is valid only in a [formula](../../guides/formulas.md#references), the value of an `Expression` column; in a `setExpr`, a derived column, a named query or mutation, a `select` expression or a materialized query's output it is `400 EXPR_CELLREF_NOT_ALLOWED`, well-formed or not; in a formula, a malformed one is `400 FORMULA_REFERENCE_INVALID`. In a formula, `table` may be left out (or `""`: the formula's own table), a key column may be left out (the formula row's own primary-key value of that name), and a `colRef` reads a column of the formula's own row. (**ADR 0072, 0.14.0**) A formula's `call` takes `min`, `max`, `abs`, `eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `if`, `and`, `or`, `not` (listed in [Formulas](../../guides/formulas.md#what-a-formula-may-contain)) beside `upper`, `lower`, `trim`, `concat`, `substring`, `round`, `roundTo`, `cast`.

**Extended response when `returning` is set:**

```json
{
  "rowsUpdated": 3,
  "executionMs": 9,
  "rows": {
    "columns": ["id", "status"],
    "types":   ["Int64", "String"],
    "data":    [[1, 2, 3], ["shipped", "shipped", "shipped"]],
    "rowCount": 3
  }
}
```

**`returning` is a read, in a read's forms.** `rows` is a columnar body whose cells are written as a `/query` answer writes them ([Values in a JSON answer](../http-api.md#data-types)): a decimal a string at its declared scale, a `Timestamp` ISO-8601 text in UTC with `Z`, a `Date` `yyyy-MM-dd`, a non-finite float `"NaN"` / `"Infinity"` / `"-Infinity"`; and `types` names a decimal by its declared type, `Decimal(p,s)` (it named a bare `Decimal`, and wrote ticks, day numbers and JSON numbers). The same holds for the `rows` of a named mutation's `returning`.

<!-- no golden: the answer form of returning (shop orders 104, as subscribe-named reads it) -->
```json
{
  "rowsUpdated": 1,
  "executionMs": 6,
  "rows": {
    "columns": ["id", "amount", "placedAt"],
    "types":   ["Int64", "Decimal(18,2)", "Timestamp"],
    "data":    [[104], ["210.00"], ["2026-11-29T23:59:00Z"]],
    "rowCount": 1
  }
}
```

**Additional errors for extended fields:**

| Code | Status | When |
|------|--------|------|
| `COLUMN_NOT_FOUND` | 400 | A `colRef` column name in `setExpr` does not exist in the table schema |

---

#### `DELETE /api/databases/{db}/tables/{name}/rows` — Extended fields (P27)

The following optional fields extend the standard delete request:

| Field | Type | Description |
|-------|------|-------------|
| `limit` | `number?` | Maximum number of rows to delete. When set, engine selects the bounded row set first. |
| `orderBy` | `OrderItem[]?` | The query spec's order items: `[{ "expr": <a column of the table>, "descending": false }]`. An item's `expr` must be a bare `colRef` of the table (another expression is `400 QUERY_STAGE_INVALID` at `/orderBy/<i>/expr`); `{"column": …}` is retired. Controls which rows are selected for deletion when `limit` is set. Omitting `orderBy` with a `limit` selects an arbitrary subset and emits a warning. |
| `returning` | `string[]?` | List of column names (or `["*"]` for all) to return. Returns **pre-delete** values in columnar format under `rows`. |

**Extended request with limit, orderBy, and returning:**

```json
{
  "database": "appdb",
  "where": {
    "type": "call", "fn": "lt",
    "args": [ { "type": "colRef", "col": "createdAt" }, { "type": "literal", "value": "2026-01-01T00:00:00Z" } ]
  },
  "orderBy": [ { "expr": { "type": "colRef", "col": "createdAt" }, "descending": false } ],
  "limit": 1000,
  "returning": ["id", "userId"]
}
```

**Extended response:**

```json
{
  "rowsDeleted": 1000,
  "hasMore": true,
  "executionMs": 18,
  "rows": {
    "columns": ["id", "userId"],
    "types":   ["Int64", "String"],
    "data":    [[...], [...]],
    "rowCount": 1000
  }
}
```

| Field | Type | Description |
|-------|------|-------------|
| `rowsDeleted` | number | Number of rows deleted in this call |
| `hasMore` | boolean | `true` when `limit` was set and more matching rows remain |
| `executionMs` | number | Server-side execution time |
| `rows` | columnar? | Pre-delete values when `returning` was specified, in a read's value forms and with `Decimal(p,s)` types (above); null otherwise |

---

#### `POST /api/databases/{db}/tables/{name}/truncate`

Truncate (clear) all rows from a table. Schema is preserved. Requires an **unconditional** `delete` statement (no `where`) on the
table; the built-in roles `writer` and `admin` hold one (**BL-1227, 0.9.0; BL-1464, 0.16.0**). Without it the answer is `403 AUTH_POLICY_DENIED` naming the table,
and nothing is truncated; delete the rows you may delete with a `WHERE` instead. A truncate of a table other statements restrict writes one `unconditional_access`
row per statement (operation `truncate`) before the table is emptied. See [Row conditions](../../auth/authorization.md#row-conditions).
A table with a `Vector` column loses its vectors too, buffered and sealed, and `rowsDeleted` counts its rows only (
before, its vectors stayed found and exported, and each sealed one was counted as a row).

**Request Body:**

```json
{
  "database": "appdb",
  "writeConcern": "majority"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `database` | string | Yes (v2) | Database name; must match URL path `{db}` |
| `writeConcern` | string? | No | Write-concern override. Null/omitted = use default. |

**Response:** `200 OK`

```json
{
  "rowsDeleted": 15000,
  "executionMs": 3,
  "token": "01a1b2c3d4e5f60708090a0b0c0d0e0f10111213"
}
```

A truncate answers its consistency token (`token`, at its commit), as a delete does — it answered
none — and on a replica-set member it waits for its write concern at that commit and reports `writeConcernStatus` (same structure as the
insert's); it never waited.

(**Horizon, 0.5.0**) A truncate retires the table's segments instead of writing a deletion mask over every row, so the disk
is freed at once; it is still one log record and atomic for readers. (BL-1066) Subscribers receive **one [`truncated`](websocket.md#truncated) notice**, inside the truncate's commit: each drops every row it holds and goes on. No `change` is sent per row. A subscriber of a materialized result whose **source** was truncated hears nothing: the result is rebuilt, and they see the rebuild's changes. Up to this train a truncate notified nobody and a subscriber kept showing rows that were gone.

**Errors:**

| Code | Status | When |
|------|--------|------|
| `TABLE_NOT_FOUND` | 404 | Table does not exist |
| `AUTH_POLICY_DENIED` | 403 | The caller holds no `delete` statement without a `where` on the table |

---

#### `POST /api/databases/{db}/tables/{name}/rows/batch`

Execute multiple update and/or delete operations against the same table in a single request.
All operations are applied sequentially in the order given. ⚠️ **A batch is not one transaction: each operation commits on its
own** (**BL-843**). When an operation fails, the operations before it have been applied and stay applied, so a retry of the
whole batch applies them again. Make operations that a retry may repeat idempotent (literal `set`, not `setExpr` arithmetic), or
retry from the failed operation. What each answer means for what was applied:

- **`400 INVALID_REQUEST` for the request's shape** (see Errors below), a policy `403`, a scope that admits nothing, and a row-condition
  refusal of operation 0 (`403 AUTH_ROW_DENIED`): nothing was applied. Those checks run before the first operation
  commits. (**BL-1303, 0.9.0**)
  So does the check of every operation against the table's schema: a `set` value its column refuses
  (`"many"` into an `Int32`, 40000 into an `Int16`) or a `null` for a column that is not nullable is `400 INVALID_REQUEST` *Operation[i] …*, nothing applied; a delete's `orderBy`
  column the table does not have is `400 COLUMN_NOT_FOUND` at `/operations/<i>/orderBy/<j>/expr/col`, nothing applied; a delete's `orderBy` array column is
  `400 ARRAY_COLUMN_UNSUPPORTED`, nothing applied. An update's `set` column the table does not have follows the table's
  `schemaEvolution`: on an `inferred` or `open` table it is added (typed by its value; a batch has no
  `shape`) and the operations apply; on a `declarative` table the batch is `409 SCHEMA_EVOLUTION_FORBIDDEN`, nothing applied, the message
  naming the table, the setting and the column (not the operation's index). The `400`s above were
  refused while operation `i` ran, after operations `0` to `i − 1` were applied. A delete's `orderBy` column is matched without case, as
  every column a write names (`id` for `Id`; it was refused as an unknown column). A column found missing while an operation runs (the
  table changed under the batch) is `400 COLUMN_NOT_FOUND` with the `failedOperation` line (it was `404 TABLE_NOT_FOUND`).
- **`403 BATCH_ROW_DENIED_PREFIX_APPLIED`**, no `Retry-After`: the row condition refused operation `k` ≥ 1. Operations `0` to `k − 1`
  were applied, operation `k` and the later ones were not, and the row that check refused was not written. `details` names
  `appliedOperations` and `totalOperations` (and `refusalCode=AUTH_ROW_DENIED`). **Do not re-send the batch as-is.**
  Each update is checked against the rows the earlier operations of this batch left. (**BL-1303, 0.9.0**)
- **`503 MEMORY_BUDGET_EXCEEDED` / `WAL_CAPACITY_EXCEEDED`**, with `Retry-After`: the **first** operation was refused for capacity
  and nothing was applied. Retry the whole batch after `Retry-After` (**0.3.0**).
- **`400 STATEMENT_TOO_LARGE`**, no `Retry-After`: the **first** operation's matches alone exceed the read path's ceiling,
  so no retry can satisfy it; nothing was applied. Narrow that operation's `where` or split it. (Operation `k` ≥ 1 refused this way is
  `503 BATCH_PARTIALLY_APPLIED` with `refusalCode=STATEMENT_TOO_LARGE` in `details`.)
- **`503 BATCH_PARTIALLY_APPLIED`**, no `Retry-After`: operation `k` ≥ 1 was refused for capacity. Operations `0` to `k − 1` were
  applied, operation `k` and the later ones were not; `details` names `appliedOperations=k` and `totalOperations=n`. Re-send only
  `operations[k..]` (**Lead group 3 review, 0.6.0**; it was the plain capacity refusal, which re-sent the whole batch).
- **`409 WRITE_CONFLICT`** (**BL-881, 0.3.0**) and **`409 DUPLICATE_PRIMARY_KEY`**: the refused operation applied nothing, the
  operations before it stand and the ones after it did not run. `details` names `failedOperation`, `appliedOperations` and `totalOperations`: retry from
  the failed operation, or read the data first.
- **`500 WRITE_APPLIED_RESPONSE_FAILED`**: every operation was applied and the server failed while answering. Do not re-send the
  batch (**Lead group 3 review, 0.6.0**). A `504 WRITE_CONCERN_TIMEOUT` likewise comes after every operation was applied.
- **`507 DISK_FULL` and `503 WAL_FAILED`** follow the capacity rule: for operation 0 they are
  the plain refusal, nothing applied; for operation `k` ≥ 1 the answer is `503 BATCH_PARTIALLY_APPLIED` with `refusalCode=DISK_FULL` or `WAL_FAILED`.

**Which operation failed**. Every `400`, `409` and `500` an operation of the batch answers while the batch runs carries
`failedOperation=k; appliedOperations=k; totalOperations=n` at the end of `details`, where `k` is the zero-based index of the
operation that failed: operations `0` to `k − 1` were applied and stay applied, status and code unchanged. (A request refused before any operation runs — an empty or over-long list, a malformed operation — carries no such line: nothing was applied.) A `400` or `409` refused
operation `k` before it applied; on a `500` that is not `WRITE_APPLIED_RESPONSE_FAILED` the line ends `; failedOperationOutcome=applied` when the engine knows operation `k` committed before the failure (a durable update whose deletion-mask write failed: do not re-send it) and `; failedOperationOutcome=unknown` when it cannot say (read the row
before re-sending it). **A batch is still not one transaction.**

**Request Body:**

```json
{
  "database": "appdb",
  "operations": [
    {
      "where": { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "pending" } ] },
      "set":   { "status": "processing" }
    },
    {
      "where": { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "status" }, { "type": "literal", "value": "cancelled" } ] },
      "delete": true
    },
    {
      "where": { "type": "call", "fn": "gte", "args": [ { "type": "colRef", "col": "attempts" }, { "type": "literal", "value": 5 } ] },
      "setExpr": {
        "attempts": { "type": "arithmetic", "op": "+", "left": { "type": "colRef", "col": "attempts" }, "right": { "type": "literal", "value": 1 } }
      }
    }
  ]
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `database` | string | Yes (v2) | Database name; must match URL path `{db}` |
| `operations` | object[] | Yes | Ordered list of mutation operations |
| `operations[].where` | `Expr` | Yes | The `Bool` expression of this operation, as on `PATCH` / `DELETE …/rows`: refused as a read refuses it, with `path` `/operations/<i>/where/…`. The old and/or form: `400 QUERY_FORM_RETIRED`. Every operation is checked before the first one runs |
| `operations[].set` | object? | No | Literal SET values (UPDATE operation) |
| `operations[].setExpr` | object? | No | Expression SET values (UPDATE operation) |
| `operations[].delete` | bool? | No | `true` for a DELETE operation |
| `operations[].limit` | number? | No | A DELETE operation only: delete at most this many matching rows (`0` deletes none; at most 10,000). `hasMore` in its result says rows were left |
| `operations[].orderBy` | `OrderItem[]`? | No | A DELETE operation only: the order in which `limit` picks its rows (`[{ "expr": { "type": "colRef", "col": "createdAt" }, "descending": false }]`, up to the `DELETE …/rows` limit of columns) |

Each operation must specify either (`set` or `setExpr`) or `delete: true`, not both. **An update operation takes no `limit` and no
`orderBy`**: one with either (a non-empty `orderBy`) is `400 INVALID_REQUEST` — *Operation[i] update operation
cannot include limit/orderBy: they bound a delete.* — before any operation runs. Up to 0.17 both were read by no one, and the update
changed every row its `where` matched with a `200`. A delete operation with `set` or `setExpr` is refused too.

**Response:** `200 OK`

```json
{
  "operationResults": [
    { "rowsAffected": 12 },
    { "rowsAffected": 3 },
    { "rowsAffected": 2 }
  ],
  "executionMs": 18
}
```

**Errors:**

| Code | Status | When |
|------|--------|------|
| `INVALID_REQUEST` | 400 | Empty operations list, or an operation missing both `set`/`setExpr` and `delete`, or missing `where`; a JSON array or object in a `set` for a scalar column; an update with `limit` or `orderBy`; a `set` that names one column in two spellings |
| `QUERY_FORM_RETIRED`, `QUERY_EXPR_TYPE`, `COLUMN_NOT_FOUND`, `SCHEMA_EXPR_UNKNOWN_FUNCTION`, `QUERY_NULL_COMPARISON`, `QUERY_SOURCE_NOT_IN_SCOPE`, `QUERY_PARAM_UNBOUND` | 400 | An operation's `where` is refused as a read refuses it, with a `path` under `/operations/<i>/where`; the batch is refused whole, before its first operation runs |
| `MEMORY_BUDGET_EXCEEDED` / `WAL_CAPACITY_EXCEEDED` | 503 | The first operation was refused for capacity; nothing was applied. `Retry-After` is set |
| `STATEMENT_TOO_LARGE` | 400 | The first operation's matches alone exceed the read path's ceiling; nothing was applied. No `Retry-After`: narrow or split the operation. See [`STATEMENT_TOO_LARGE`](error-codes.md#request-validation-errors-4xx) |
| `BATCH_PARTIALLY_APPLIED` | 503 | (**Lead group 3 review, 0.6.0**) Operation `k` ≥ 1 was refused for capacity (`MEMORY_BUDGET_EXCEEDED`, `WAL_CAPACITY_EXCEEDED`, `DISK_FULL`, `WAL_FAILED`); operations before it were applied. No `Retry-After`; re-send only the remaining operations. See [above](#post-apidatabasesdbtablesnamerowsbatch) |
| `BATCH_ROW_DENIED_PREFIX_APPLIED` | 403 | (**BL-1303, 0.9.0**) Operation `k` ≥ 1 was refused by the row condition of the caller's statements; operations before it were applied. No `Retry-After`; do not re-send the batch as-is. See [above](#post-apidatabasesdbtablesnamerowsbatch) |
| `WRITE_CONFLICT` | 409 | (**BL-881, 0.3.0**) One operation's matched rows kept changing; it and the later ones were not applied, the earlier ones were. `details` ends `failedOperation=k; appliedOperations=k; totalOperations=n`, as does every `400`, `409` and `500` an operation answers while the batch runs |
| `WRITE_APPLIED_RESPONSE_FAILED` | 500 | (**Lead group 3 review, 0.6.0**) The batch was applied; the answer failed. Do not re-send |

---

**Common Notes for All Mutation Endpoints:**

- All mutation endpoints require write permissions (`[RequireWritePermission]` on the server). A request to a node that cannot accept writes (a replica) is answered `503 READ_ONLY`; a writer fenced in the middle of a write is answered `421 NOT_PRIMARY`.
- All mutation endpoints use `encodeURIComponent()` for the table name in the URL path.
- Standard error codes (`INTERNAL_ERROR`, `SERVICE_UNAVAILABLE`, etc.) apply as described in the Error Codes section above.
- For the full user guide with SDK examples and patterns, see [guides/bulk-mutations.md](../../guides/bulk-mutations.md).

---

### Graph and vector endpoints

(**Pass-10**: these routes have existed since the graph and vector stage; this reference did not list them.) Edge tables and
vector columns are created, written and queried over REST under `/api/databases/{db}`. All bodies and answers are JSON. They are
admin-listener routes: on the data-plane listener they are `404`. A write needs `write` on the table. A read needs `read` and is filtered by the caller's `read` statements ([graph and vector](../../guides/graph-vector.md)). The reads honour the [freshness parameters](../http-api.md#consistency-tokens-and-freshness). An unconditional `read` is audited as `unconditional_access` (**BL-1464, 0.16.0**).

| Method | Path | Body | Answer |
|---|---|---|---|
| `POST` | `/api/databases/{db}/edge-tables` | `{ name, srcColumn, dstColumn, edgeLabel?, storeCsc?, srcIsPartitionKey?, rlsColumn? }` | `201` `{ "name" }` |
| `POST` | `/api/databases/{db}/tables/{name}/edges` | `{ srcs, dsts, edgeLabels? }` | `200` `{ "edgesInserted", "token" }` |
| `POST` | `/api/databases/{db}/tables/{name}/edges:traverse` | `{ startNodeId, hops? }` | `200` `{ "neighborIds", "executionMs" }` |
| `POST` | `/api/databases/{db}/tables/{name}/edges:khop` | `{ startNodeId, k }` | `200` `{ "nodeIds", "hops", "executionMs" }` |
| `POST` | `/api/databases/{db}/tables/{name}/edges:shortest-path` | `{ a, b }` | `200` `{ "path", "executionMs" }` |
| `POST` | `/api/databases/{db}/tables/{name}:create-vector-column` | `{ columnName, dimensions, distance?, quantization?, ivfCells?, embeddingModel?, rlsColumn? }` | `201` `{ "columnName" }` |
| `POST` | `/api/databases/{db}/tables/{name}/vectors/{column}` | `{ rowKeys, vectorData, embeddingModelVersion?, partitionKey? }` | `200` `{ "rowsInserted", "token" }` |
| `POST` | `/api/databases/{db}/tables/{name}/vectors/{column}:nearest` | `{ queryEmbedding, k }` | `200` `{ "rowKeys", "distances", "executionMs", "token" }` |
| `GET` | `/api/databases/{db}/tables/{name}/vectors/{column}:export` | — | `200` column-batch frames (`application/vnd.aouda.column-batch-v2`): `partitionKey`, `rowKey`, `embeddingModelVersion`, `vector` |

#### `POST /api/databases/{db}/edge-tables`

Create an edge table: two `Int64` columns, the source and the destination node ids (and the `rlsColumn`, when given). An edge
table stores every column it has (ADR 0027): add **property** columns with `POST …/tables/{name}/columns` — a scalar or an array — and write them with the [bulk load](../../guides/bulk-load.md) or `POST …/tables/{name}/rows`. What each
write path stores in them is under [`POST …/edges`](#post-apidatabasesdbtablesnameedges) below.

| Field | Type | Required | Description |
|---|---|---|---|
| `name` | string | Yes | The edge table's name. |
| `srcColumn` / `dstColumn` | string | Yes | The source and destination columns' names. |
| `edgeLabel` | string? | No | A label for the table's edges. |
| `storeCsc` | bool | No | Also keep the reverse (destination → source) index, which lets a shortest path search from both ends. Default `false`. |
| `srcIsPartitionKey` | bool | No | Make the source column the partition key. |
| `rlsColumn` | string? | No | Adds a nullable `String` column (for example `org`), for a statement's `where` to compare. |

The column names (`srcColumn`, `dstColumn`, `rlsColumn`) are unique without case: two equal without case are
`400 INVALID_REQUEST`, naming both, and no table is made. Before, the table was made with both, which a write and a policy
statement read as one column.

Needs an unconditional `write` statement on `<db>/table/*` (the table is named in the body, so a statement on that one table does not cover it). `400 INVALID_REQUEST` for a missing field, `400 REQUEST_MEMBER_UNKNOWN` for a security
member (**BL-1464, 0.16.0**); `409 TABLE_EXISTS` when the name is taken.

```json
{ "name": "follows", "srcColumn": "src_id", "dstColumn": "dst_id", "edgeLabel": "follows", "storeCsc": true }
```

#### `POST /api/databases/{db}/tables/{name}/edges`

Insert edges: `srcs[i]` → `dsts[i]`. The two arrays must be non-empty and the same length (`400 INVALID_REQUEST` otherwise);
`edgeLabels`, when given, holds one label per edge. The answer carries the write's consistency `token`.

This route carries the source, the destination and the label, and nothing else. A **property** column — any
other column of the table — reads **`null`** in an edge inserted here, buffered and after the flush. A property that cannot read
`null` — `NOT NULL`, with a `default`, or computed on write (`derived`, an identity, a server-time stamp, `autoIncrement`) — makes
the route refuse the whole call before anything is written: `400 INVALID_REQUEST`, the message naming the columns:
`Edge table 'follows' has column(s) 'weight' that an edge insert (POST …/edges) cannot fill: NOT NULL, with a default, or computed on
write. Insert these edges through POST …/rows, which takes every column.` Write such edges with `POST …/tables/{name}/rows` (or a
bulk load), which take every column. Before, this route stored the column type's default — `0`, `false`, an empty GUID — in every
property, `null` only in a string. The `rlsColumn` of `POST …/edge-tables` is nullable with no default, so it reads `null` and is
never refused.

```json
{ "srcs": [1, 1, 2], "dsts": [2, 3, 3] }
```

```json
{ "edgesInserted": 3, "token": "…" }
```

An edge insert waits for its **write concern** as a row insert does: the edge table's, else its
database's. On a replica-set member a `majority` / `all` concern is acknowledged only once that many members hold the edges durably, and
the answer carries `writeConcernStatus` (as an insert's); one not achieved in time is `504 WRITE_CONCERN_TIMEOUT` by
`onWriteConcernTimeout` — the edges are written, do not re-send them as unwritten. Before, the answer was sent before any replica held them.

Every edge must satisfy the `where` of the caller's `write` statements, checked on the source and destination columns as stored: else `403 AUTH_ROW_DENIED`, and none of the batch is written (**BL-1204, 0.9.0; BL-1464, 0.16.0**).

#### `POST /api/databases/{db}/tables/{name}/edges:traverse`

Breadth-first traversal: every node reachable from `startNodeId` within `hops` hops (default `1`), each once, the start node not
included. Only the edges the `where` of the caller's `read` statements admits are followed. (**BL-1279, 0.9.0; BL-1464, 0.16.0**)

A traversal counts what it holds — the nodes it visited, each hop's frontier and the edges it read (a shortest
path also each node's parent) — against the request's memory as it grows. Past it the request is refused `503 MEMORY_BUDGET_EXCEEDED`
with `Retry-After`, or `400 STATEMENT_TOO_LARGE` when the traversal alone passes what one request may hold on an idle server, the message
naming its `traverse` stage; the server goes on.

```json
{ "startNodeId": 1, "hops": 2 }
```

```json
{ "neighborIds": [2, 3], "executionMs": 1 }
```

#### `POST /api/databases/{db}/tables/{name}/edges:khop`

The k-hop neighbourhood: every node reachable from `startNodeId` within `k` hops (`k` > 0), with its smallest hop distance
(from 1; the start node not included), ordered by distance and then node id. The answer is column arrays: `nodeIds[i]` is at
`hops[i]` hops (**Lead S12, 0.6.0; breaking**: it was `"nodes": [{"nodeId", "hops"}]`, one object per node). Only the edges the `where`
of the caller's `read` statements admits are followed. (**BL-1279, 0.9.0; BL-1464, 0.16.0**) Its memory is counted and refused as a
traversal's (above; **0.20.0**).

```json
{ "startNodeId": 1, "k": 2 }
```

```json
{ "nodeIds": [2, 3, 4], "hops": [1, 1, 2], "executionMs": 1 }
```

#### `POST /api/databases/{db}/tables/{name}/edges:shortest-path`

The shortest path from node `a` to node `b`: the node ids along it, both ends included, or `[]` when there is none. A table
created with `storeCsc: true` is searched from both ends. Only the edges the `where` of the caller's `read` statements admits are
followed. (**BL-1279, 0.9.0; BL-1464, 0.16.0**) Its memory is counted and refused as a traversal's (above; **0.20.0**): a
search with no path to find reads every node it can reach, so on a large graph it can be refused where it found nothing.

```json
{ "a": 1, "b": 4 }
```

```json
{ "path": [1, 3, 4], "executionMs": 1 }
```

#### `POST /api/databases/{db}/tables/{name}:create-vector-column`

Create the table `{name}` with an `Int64` primary key `RowKey` and one vector column.

| Field | Type | Required | Description |
|---|---|---|---|
| `columnName` | string | Yes | The vector column's name. |
| `dimensions` | number | Yes | The vectors' length, > 0. |
| `distance` | string | No | `L2` (default), `Cosine` or `DotProduct`. |
| `quantization` | string | No | `None` (default), `RaBitQ`, `PQ` or `SQ`. |
| `ivfCells` | number | No | IVF cells per sealed segment. Default `1`. |
| `embeddingModel` | string? | No | The embedding model's name. |
| `rlsColumn` | string? | No | As for an edge table. |

`columnName` and `rlsColumn` are unique without case, beside each other and beside `RowKey`: `rowkey` is
`400 INVALID_REQUEST`, naming both, and no table is made.

Needs an unconditional `write` statement on the table it creates. `400 INVALID_REQUEST` for a missing name, `dimensions` ≤ 0, or an unknown `distance` or
`quantization`, `400 REQUEST_MEMBER_UNKNOWN` for a security member (**BL-1464, 0.16.0**; the code since); `409 TABLE_EXISTS` when the table exists.

#### `POST /api/databases/{db}/tables/{name}/vectors/{column}`

Insert vectors for row keys. `vectorData` is **row-major**: the vectors one after another, `rowKeys.length × dimensions` numbers.
`embeddingModelVersion` records which model made them; `partitionKey` places them in a partition (the default
partition when omitted or null; an empty string names a partition of its own, **BL-1184, 0.9.0**). The vectors must satisfy the `where` of the caller's
`write` statements, checked on the stored image (its first partition column holds `partitionKey`): else `403 AUTH_ROW_DENIED`, and none is written (**BL-1204, 0.9.0; BL-1464, 0.16.0**). Empty `rowKeys` or `vectorData`, or a length that does not fit the column, is `400 INVALID_REQUEST`. So is a component that is not a
finite number — a number beyond the 32-bit float range, read as an infinity — naming the vector and the component; nothing is written
(before, it was stored, and a `NaN` vector ranked nearest to every query). A [bulk load](../../guides/bulk-load.md#vector-values)
refuses one the same way, at `:append` (as it does a vector of another length or with a null component).

```json
{ "rowKeys": [1, 2], "vectorData": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6], "embeddingModelVersion": "v1" }
```

```json
{ "rowsInserted": 2, "token": "…" }
```

A vector insert waits for its table's (else its database's) **write concern** as an edge insert does,
and answers `writeConcernStatus` or `504 WRITE_CONCERN_TIMEOUT` the same way.

#### `POST /api/databases/{db}/tables/{name}/vectors/{column}:nearest`

Approximate nearest neighbours of `queryEmbedding` (its length is the column's `dimensions`): up to `k` (> 0) hits, nearest first.
The answer is column arrays: `rowKeys[i]` is at `distances[i]` (**Lead S12, 0.6.0; breaking**: it was
`"results": [{"rowKey", "distance"}]`, one object per hit). `token` is the cut the search read. Only the vectors whose row the `where` of the
caller's `read` statements admits are candidates. (**BL-1279, 0.9.0; BL-1464, 0.16.0**)

- **What it reads**: every vector the column holds when the search starts — the ones still in its write buffers
  as well as the sealed ones, each once, so a vector is found as soon as its `POST …/vectors/{column}` returns (with or without its
  `token` as `atLeast`), and the answer does not change when a flush seals it. Before, only sealed vectors were searched, and a buffer
  flushes at 100 000 vectors, a clean shutdown or a backup — never by time.
- **The distance** is smaller-is-nearer: `L2` the squared Euclidean distance, `Cosine` `1 −` the cosine similarity, `DotProduct` the
  **negative** inner product (the largest inner product first; it was ranked, and answered, by squared L2).
- **Equal distances** are ordered by `rowKey`, and at the `k`-th place the smaller `rowKey` is kept.
- A row key inserted twice is two candidates; a search can return a key more than once.

```json
{ "queryEmbedding": [0.1, 0.2, 0.3], "k": 2 }
```

```json
{ "rowKeys": [1, 2], "distances": [0.0, 0.52], "executionMs": 2, "token": "…" }
```

#### `GET /api/databases/{db}/tables/{name}/vectors/{column}:export`

Every vector of a `Vector` column, as [column-batch frames](bulk-load.md#the-column-batch-frame-acb2) (send `Accept: application/vnd.aouda.column-batch-v2`): one row per
vector, the columns `partitionKey` (String, null for no partition), `rowKey` (Int64), `embeddingModelVersion` (String, null for none) and
`vector` (Float32 array), then the end frame with the row count. What `aouda dump` reads of a vector column (a table query reads a vector
column as null). It reads what a `:nearest` reads — the sealed vectors and the buffered ones, each copy of a key once, each vector with the
model version it was inserted with — and **flushes nothing and waits for no flush** (before, it first
flushed every edge and vector buffer of the database, with no deadline, and a batch being flushed refused it). A vector inserted while the
export runs may or may not be in it. A deleted or truncated vector is not in it, sealed or buffered, and
a bulk-loaded table is exported (before, the export of a bulk-loaded vector table stopped at its first table segment as damaged).

Needs a `read` statement on the table.

| Code | Status | When |
|---|---|---|
| `VECTOR_EXPORT_ROWS_RESTRICTED` | 403 | The caller's read of the table is restricted (a `where`): an export reads every vector, so it is refused, never answered with a subset. Export with a principal that reads the whole table. |
| `VECTOR_EXPORT_UNSEALED` | 409 | A flush of the column's buffer completed with its catalog record unknown (its catalog write failed and whether it was recorded cannot be told; the server log names it): its vectors cannot be read whole until the database is reopened. Nothing was read. Restart the server and export again; retrying without a restart gets the same answer. |
| `INVALID_REQUEST` | 400 | The column is not a `Vector` column. |

**Errors:** on the routes under `tables/{name}`, `404 TABLE_NOT_FOUND` for an unknown table or column and `400 INVALID_REQUEST` for
an operation the table does not support (for example a traversal of a table that is not an edge table); on every route, the
capacity refusals every endpoint answers (`503` + `Retry-After`).

---
