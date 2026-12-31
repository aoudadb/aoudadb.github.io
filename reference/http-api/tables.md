---
title: "HTTP API: tables"
parent: "HTTP API"
grand_parent: "Reference"
nav_order: 8
---

Part of the [HTTP API reference](../http-api.md): Tables, columns, policy, statistics and exports.

### Tables Endpoints

(**StudioControl S15**) The server serves every table route under `/api/databases/{db}`. This page used to head four of them `GET /api/tables`, `GET /api/tables/{name}`, `GET /api/tables/{name}/schema` and `GET /api/schema/relationships`; those paths were never served (they answer `404`), and the SDKs and Studio have always called the `/api/databases/{db}/…` form.

🔒 **A `declarative` table refuses HTTP DDL** (ADR 0020 `CS-9`; it replaces the lock on a table schema apply created, **BL-1177, 0.7.1**). Every table has a
`schemaEvolution` — `declarative` (the default), `inferred` or `open` — and the engine, not the route, enforces it. On a `declarative` table `DELETE` and `PATCH` of the table, `PUT …/options`
(except the setting alone, below), add, alter, reorder or drop of a column, and a `PUT …/policy` that changes `storageTemperature` or `retention` answer
`409 SCHEMA_EVOLUTION_FORBIDDEN`; so does a write that names a column the table lacks. A `PUT …/policy` that restates the current temperature and changes only `memoryRowCap`,
`residency`, `memoryFilter` or `hotOnlyBackstop` is served, because the schema file declares no residency. A database whose declaration file names a `schema` answers
`409 DECLARED_IN_CONFIGURATION` first. See [Schema evolution](../../guides/schema.md#schema-evolution). `Aouda:Schema:InferenceMode` decides only what an insert into a
missing table does: `Off` (the default) answers `404 TABLE_NOT_FOUND`, `Inferred` and `Open` create the table with that setting (`On` and `Extend` are refused at start). Creating the table needs an unconditional `write` on it: a `write` with a `where` is `403 AUTH_POLICY_DENIED` and nothing is created.

#### `GET /api/databases/{db}/tables`

List all tables with statistics.

**Query Parameters:**

| Param | Default | Description |
|-------|---------|-------------|
| `includeSystemTables` | `false` | Include system tables (e.g., materialized query result tables). A materialized query's build table (`__mqbuild_<query>_<id>`, present while it rebuilds) is never listed, with either value (**BL-1468, 0.14.0**) |

**Response:**

```json
{
  "tables": [
    {
      "name": "orders",
      "columnCount": 5,
      "rowCount": 12500,
      "createdAt": "2026-02-04T10:30:00.0000000Z",
      "lastModifiedAt": "2026-02-04T14:25:30.0000000Z",
      "sizeBytes": 1048576,
      "policy": {
        "storageTemperature": "Auto"
      }
    }
  ],
  "count": 1
}
```

| Field | Type | Description |
|-------|------|-------------|
| `name` | string | Table name |
| `columnCount` | number | Number of columns |
| `rowCount` | number | Total row count across all segments — always the exact total. (**BL-980, 0.4.0**) `rowCountIsExact` is gone: a catalog segment entry without a row count (only an older build wrote one) is refused rather than counted as a lower bound, so the flag had nothing left to say. Both SDKs drop it (`TableSummary.rowCountIsExact` in `@aouda/client`). (**Horizon, 0.5.0**) It is the stored count: on a table with [retention](../../guides/retention.md) it includes rows hidden below the horizon until they leave the table. |
| `createdAt` | string | ISO 8601 timestamp when table was created. (**BL-980, 0.4.0**) Always set — including for a table a replica or a point-in-time replay registered from the log, which carried none before |
| `lastModifiedAt` | string | ISO 8601 timestamp when table/data was last modified. (**BL-980, 0.4.0**) Always set, as `createdAt` |
| `sizeBytes` | number | The on-disk size of the table's **resident** segments only (**BL-375**): it under-reports, or is `0`, for a table whose segment metadata the server evicted, so show it only when it is above `0`. For what a table holds in memory and on disk use [`GET …/tables/{name}/stats`](#get-apidatabasesdbtablesnamestats) |
| `policy` | object | Storage policy |
| `kind` | string | `tabular`, or `edge` for an edge table (created by `POST …/edge-tables`) |
| `keyMapResident` | boolean, optional | (**ColumnarMerge S05, 0.2.0**) `true` when the table's key map covers every tier, so an insert or upsert checks whether a key exists without reading a segment; `false` while it is still loading, when the server's memory governor refused it, or when it evicted part of the map to make room (**WorkloadCore, 0.3.0**) — existence is then checked by reading segments, correctly and more slowly. Absent for a table without a key map (no primary key, or a `pkUniqueness` other than `Strict`). |

#### `GET /api/databases/{db}/tables/{name}`

Get table detail with columns.

**Response:**

```json
{
  "name": "orders",
  "columns": [
    {
      "name": "id",
      "type": "Int64",
      "isNullable": false,
      "isAutoIncrement": true,
      "primaryKeyOrder": 1
    },
    {
      "name": "customer_id",
      "type": "Int64",
      "isNullable": false,
      "reference": {
        "targetTable": "customers",
        "targetColumn": "id",
        "source": "declared"
      }
    },
    {
      "name": "total",
      "type": "Double",
      "isNullable": true
    }
  ],
  "policy": {
    "storageTemperature": "Auto",
    "residency": {
      "hotOnlyBackstop": "RefuseWrites"
    }
  },
  "durability": {
    "level": "strict",
    "source": "database"
  },
  "schemaEvolution": "declarative"
}
```

`schemaEvolution` is the table's setting — `declarative`, `inferred` or `open` — always present; see [Schema evolution](../../guides/schema.md#schema-evolution).

(**Lead S26, 0.6.0**) `durability` is the level the table's writes actually get — `strict`, `os`, `unlogged` or `memory` —
and `source` says where it came from: `table` when the table named its own level, `database` when it inherits the database's. It
is the effective level, not the requested one: a table that named `strict` in a database at `os` reads `os`. A table that inherits
from a database since reopened at `memory` reads `unlogged`. `policy.residency.dataDurability` is gone (its `MemoryOnly` is the
`memory` level). See [Write Path Durability](../../guides/write-durability.md#durability-levels-lead-s26-060).

(**Horizon, 0.5.0**) A table with [retention](../../guides/retention.md) reports `policy.retention` (`{ "keep": "90d" }`) and
`policy.horizon` — the instant (UTC) below which its rows are gone. Both are omitted for a table without retention.

**Column Detail Fields:**

| Field | Type | Description |
|-------|------|-------------|
| `name` | string | Column name |
| `type` | string | Aouda data type |
| `isNullable` | boolean | Whether column allows null values |
| `isAutoIncrement` | boolean | Whether column has server-assigned auto-increment values |
| `primaryKeyOrder` | number? | Position in composite primary key (null if not PK) |
| `partitionKeyOrder` | number? | Position in composite partition key |
| `clusterOrder` | number? | Position in cluster columns for storage ordering |
| `partitionFunction` | string? | Function to derive partition key (TruncateToDay, TruncateToHour, etc.) |
| `reference` | object? | Reference to another table's column (see below) |
| `precision` / `scale` | number? | A `Decimal(p,s)` column's declaration; omitted for every other column (**ColumnarCore S13, 0.2.0**) |
| `holds` | string? | `"principal"` when the column holds a principal id of the database's governing auth database: a column declared [`"holds": "principal"`](../../guides/schema.md#a-column-that-holds-a-principal) in the schema file, or a `derived: { identity: "subject" }` column (which holds one without the marker, `String` or `Guid`). Metadata only — nothing is checked against it. Omitted otherwise |

**Reference Info:**

| Field | Type | Description |
|-------|------|-------------|
| `targetTable` | string | Name of the table this column references |
| `targetColumn` | string | Name of the column in the target table |
| `source` | string | `"declared"` (explicit) or `"inferred"` (from naming conventions) |

#### `GET /api/databases/{db}/tables/{name}/schema`

Get enhanced schema introspection with aggregated key arrays and relationships.
This endpoint is optimized for schema exploration tools like Aouda Studio.

**Response:**

```json
{
  "name": "orders",
  "columns": [
    {
      "name": "id",
      "id": 1,
      "type": "Int64",
      "isNullable": false,
      "isAutoIncrement": true,
      "primaryKeyOrder": 1
    },
    {
      "name": "customer_id",
      "id": 2,
      "type": "Int64",
      "isNullable": false,
      "partitionKeyOrder": 1,
      "reference": {
        "targetTable": "customers",
        "targetColumn": "id",
        "source": "declared"
      }
    },
    {
      "name": "order_date",
      "id": 3,
      "type": "Timestamp",
      "isNullable": false,
      "clusterOrder": 1
    }
  ],
  "primaryKey": ["id"],
  "partitionKey": ["customer_id"],
  "clusterColumns": ["order_date"],
  "indexes": [],
  "relationships": [
    {
      "from": { "column": "customer_id" },
      "to": { "table": "customers", "column": "id" },
      "source": "declared",
      "cardinality": "many-to-one"
    }
  ]
}
```

| Field | Type | Description |
|-------|------|-------------|
| `name` | string | Table name |
| `columns` | array | Column definitions with full metadata |
| `primaryKey` | string[] | Column names forming the primary key, in order |
| `partitionKey` | string[] | Column names forming the partition key, in order |
| `clusterColumns` | string[] | Column names for cluster ordering, in order |
| `indexes` | array | Secondary indexes (placeholder for future) |
| `relationships` | array? | Relationships to other tables (both declared and inferred) |

**Column fields**

| Field | Type | Description |
|-------|------|-------------|
| `name` | string | Column name — what request and response bodies use |
| `id` | number | **Catalog column id.** Stable for the life of the column, unique within the table, assigned in creation order and never reused after a drop. Absent on servers older than the release that added it (deserializes to `0`, never a valid id). |
| `type` | string | Aouda data type |
| `isNullable` | bool | Whether the column accepts null |
| `isAutoIncrement` | bool? | Omitted when false |
| `primaryKeyOrder` / `partitionKeyOrder` / `clusterOrder` | number? | 1-based position in the respective key; omitted when not part of it |
| `partitionFunction` | string? | Partition function, when the column is part of a partition key |
| `reference` | object? | Foreign-key target (`targetTable`, `targetColumn`, `source`) |
| `precision` / `scale` | number? | A `Decimal(p,s)` column's declaration; omitted for every other column (**ColumnarCore S13, 0.2.0**) |
| `holds` | string? | `"principal"` for a column that holds a principal id — declared with [`"holds": "principal"`](../../guides/schema.md#a-column-that-holds-a-principal), or a `derived: { identity: "subject" }` column; omitted otherwise. Metadata only |

**Why `id` matters.** Storage, the write-ahead log and engine diagnostics identify columns by id, not
by name — an engine message can name `id=34` where the schema shows only names. A column that is
dropped and re-added under the **same name** gets a **new** id, so `id` is what tells you whether the
column you are looking at is the same column the engine is talking about. Note that the response
carries names and keys but not the declarative `derived` expression or check constraints; for the
full declarative document use `GET /api/databases/{db}/schema/export` (see
[Schema management](../../guides/schema.md)).

#### `GET /api/databases/{db}/schema/relationships`

Get all tables and relationships for ERD visualization.

**Response:**

```json
{
  "tables": [
    {
      "name": "orders",
      "columns": [
        { "name": "id", "type": "Int64", "isPrimaryKey": true },
        { "name": "customer_id", "type": "Int64", "isReference": true },
        { "name": "total", "type": "Double" }
      ]
    },
    {
      "name": "customers",
      "columns": [
        { "name": "id", "type": "Int64", "isPrimaryKey": true },
        { "name": "name", "type": "String" }
      ]
    }
  ],
  "relationships": [
    {
      "from": { "table": "orders", "column": "customer_id" },
      "to": { "table": "customers", "column": "id" },
      "source": "declared",
      "cardinality": "many-to-one"
    }
  ]
}
```

**Relationship Info:**

| Field | Type | Description |
|-------|------|-------------|
| `from` | object | Source endpoint (`table` optional for single-table context, `column` required) |
| `to` | object | Target endpoint (`table` and `column` required) |
| `source` | string | `"declared"` or `"inferred"` |
| `cardinality` | string | `"many-to-one"`, `"one-to-one"`, or `"one-to-many"` |

#### `GET /api/databases/{db}/schema/typescript`

Generate TypeScript interfaces for all tables. (**BL-035, 0.9.0**: the route was written here as `GET /api/schema/typescript`,
which the server never served — it answers `401` without a database in the path.)

**Query Parameters:**

| Param | Default | Description |
|-------|---------|-------------|
| `comments` | `true` | Include JSDoc comments in output |
| `schema` | `true` | Include Schema interface and TableName type |
| `namespace` | - | Optional namespace wrapper for generated types |

**Response:** `text/plain` with TypeScript code. (**BL-035, 0.9.0**) An [array column](../../guides/array-columns.md) is typed
`Float64Array` (`Double[]`), `Float32Array`, `Int32Array`, `BigInt64Array` (`Int64[]`), `Uint8Array` (`Byte[]`) or `string[]` in a table
interface and a named query's row, and a named mutation's argument takes `Float64Array | number[]`, `Float32Array | number[]`,
`Int32Array | number[]`, `BigInt64Array | bigint[] | number[]`, `Uint8Array` or `string[]`. (**BL-1496, 0.15.0**) A row type is the union of
what every path that reads or writes a row gives, so no read needs a cast it cannot make: every read gives a `Timestamp` as ISO text and a `Date` as `yyyy-MM-dd`, and a write takes the text or a `Date`, so a `Timestamp` or `Date` column is `string | Date`, and a decimal, which every read gives as its exact text, is `string`. A named query's argument keeps the one value it takes: `Date` for a `Timestamp` or a `Date` column.
A column the table declares nullable is `T | null` in its interface (`c_Bool: boolean | null`): a read gives
`null` for an unset nullable cell. An Expression column was already `Formula | null`; a key column is never nullable.

```typescript
/**
 * Auto-generated TypeScript types from Aouda schema.
 * Generated at: 2026-02-05T10:30:00Z
 *
 * WARNING: Int64/UInt64 values exceeding 2^53 may lose precision in JavaScript.
 */

/** orders table */
export interface Orders {
  /** Primary key (auto-increment) */
  id: number;
  /** References customers.id */
  customer_id: number;
  total: number;
  created_at: string | Date;
}

/** customers table */
export interface Customers {
  /** Primary key (auto-increment) */
  id: number;
  name: string;
  email: string;
}

/** Type-safe table schemas for AoudaClient */
export interface Schema {
  tables: {
    orders: Orders;
    customers: Customers;
  };
}

/** Table names as a union type */
export type TableName = 'orders' | 'customers';
```

#### `GET /api/databases/{db}/tables/{name}/stats`

One table's rows, memory, segments by tier and residency policy — what it costs now and where
its data lives.

**Who may call it:** `read` on the table **on every row** — a statement with no `where` and no embargo. The numbers are whole-table
totals, so a caller whose read is row-conditional (or embargoed) is refused `403 AUTH_POLICY_DENIED` here, although it may read the
table's rows and schema. No credential: `401`. A table that does not exist (names are exact, case included): `404 TABLE_NOT_FOUND`.

**Response:**

```json
{
  "name": "orders",
  "kind": "tabular",
  "rowCount": 2000,
  "memory": { "hotBytes": 0, "writeBufferBytes": 0, "cacheBytes": 65536, "totalBytes": 65536 },
  "storage": {
    "hotSegments": 0,
    "coldSegments": 2,
    "coldBytesOnDisk": 18432,
    "coldSegmentsSized": 2,
    "lastDemotedUtc": "2026-12-01T10:00:00Z"
  },
  "policy": { "storageTemperature": "Auto", "residency": { "hotOnlyBackstop": "RefuseWrites" } },
  "asOf": "2026-12-01T10:00:01Z"
}
```

| Field | Type | Description |
|-------|------|-------------|
| `name`, `kind` | string | The table, and `tabular` or `edge`. |
| `rowCount` | number | The total live row count — the same number as `GET …/tables`. |
| `memory.hotBytes` | number | Bytes of the table's hot (in-memory) segments. |
| `memory.writeBufferBytes` | number | Bytes of rows written and not yet flushed to a segment. |
| `memory.cacheBytes` | number | Bytes of the table's pages in the database's read cache: since **0.20.0** the pool memory each occupies — a slot of 256 B … 2 KiB in a shared 4 KiB pool page for a page of up to 2 KiB, else the smallest pool page (4 KiB … 2 MiB) that holds it. |
| `memory.totalBytes` | number | The sum of the three. `0` means nothing of the table is resident. The database-wide consumers the server charges per kind (primary-key index, key map, bloom filters, dictionaries, vector indexes) are **not** in it; `GET /api/server/memory` has them per database. |
| `storage.hotSegments` | number | Hot segments (in memory, also flushed to disk). |
| `storage.coldSegments` | number | Cold segments (compressed, on disk). |
| `storage.coldBytesOnDisk` | number | The compressed column bytes of the `coldSegmentsSized` cold segments whose size the server holds. |
| `storage.coldSegmentsSized` | number | How many cold segments `coldBytesOnDisk` covers. When it is below `coldSegments`, `coldBytesOnDisk` is a **lower bound**: the catalog records no byte size per segment, and a segment whose metadata the server evicted contributes nothing. |
| `storage.lastDemotedUtc` | string, optional | The newest demotion to cold; absent when no cold segment records one. |
| `policy` | object | The table's residency policy, the shape of `GET …/tables/{name}`'s `policy` (and of `PUT …/policy`'s answer). |
| `asOf` | string | When the numbers were read (UTC). They are a moment's reading: memory moves with every write, flush and demotion. |

Reading the stats changes nothing: it reads no segment, rebuilds no metadata and does not mark any metadata as used (so a dashboard
polling it does not keep a table resident).

#### `GET /api/databases/{db}/tables:stats`

The same answer for every table of the database the caller may read on every row, in one call.

**Query Parameters:**

| Param | Default | Description |
|-------|---------|-------------|
| `includeSystemTables` | `false` | Also list materialized query result tables (as `GET …/tables`). |

**Who may call it:** any credential the database's auth database accepts (no credential: `401`; a disabled principal's:
`401 AUTH_CREDENTIAL_REVOKED`; another auth database's: `403 AUTH_WRONG_AUTH_DATABASE`). The list holds only the tables the caller may read on every row (as the one-table route decides
it); a table it may not read is not named and not counted, and a caller who may read none gets an empty list.

**Response:**

```json
{
  "database": "mydb",
  "tables": [
    {
      "name": "orders",
      "kind": "tabular",
      "rowCount": 2000,
      "memory": { "hotBytes": 0, "writeBufferBytes": 0, "cacheBytes": 65536, "totalBytes": 65536 },
      "storage": { "hotSegments": 0, "coldSegments": 2, "coldBytesOnDisk": 18432, "coldSegmentsSized": 2, "lastDemotedUtc": "2026-12-01T10:00:00Z" },
      "policy": { "storageTemperature": "Auto", "residency": { "hotOnlyBackstop": "RefuseWrites" } },
      "asOf": "2026-12-01T10:00:01Z"
    }
  ],
  "count": 1,
  "asOf": "2026-12-01T10:00:01Z"
}
```

Each entry is the one-table route's answer. An operator who wants these numbers for every database calls this route per database
(`GET /api/databases` lists them); `GET /api/server/memory` has the per-database budget, usage and pressure.

#### `GET /api/databases/{db}/tables/{name}/auto-increment`

Each `autoIncrement` column of the table with its **high-water mark**: every id its counter ever handed out is at
or below it, also one no stored row holds (an expired, deleted or truncated row's, a tee's copy). `aouda dump` reads it. Needs `read` on the
table. The table name is exact (case-sensitive).

```json
{ "table": "orders", "columns": [ { "column": "id", "highWater": 1042 } ] }
```

`columns` is empty for a table with no `autoIncrement` column; a mark is `0` for a counter that never handed out an id on an empty table.

| Status | Code | Condition |
|--------|------|-----------|
| `404` | `TABLE_NOT_FOUND` | No table of that exact name |

#### `POST /api/databases/{db}/tables/{name}/auto-increment:raise`

Raises each named column's counter to **at least** its mark, durably, before the answer — the counter never hands
out an id at or below it afterwards. Never lowers a counter (a mark below it changes nothing). `aouda load` sends the marks a dump carried.
Needs `manage` on the table's database; refused on a node that cannot accept writes (`503 READ_ONLY`). Every column is checked before any
counter moves. The answer is the `GET` route's, after the raise.

```json
{ "columns": [ { "column": "id", "highWater": 1042 } ] }
```

| Status | Code | Condition |
|--------|------|-----------|
| `400` | `INVALID_REQUEST` | No `columns`, or a mark below `0` or past the column type's largest value |
| `400` | `INVALID_COLUMN` | A named column is not `autoIncrement` |
| `404` | `TABLE_NOT_FOUND` / `COLUMN_NOT_FOUND` | No table, or no column, of that name |

#### `POST /api/databases/{db}/tables/{name}:flush`

Flushes the table's write buffer into segments **now**, whatever its flush thresholds — the whole
buffer in one flush, as the server's own checkpoint does. Needs `manage` on the table's database (a table takes no `manage`; every
table administration route is gated so); refused on a node that cannot accept writes (`503 READ_ONLY`). No body. The table name is
exact (case-sensitive).

| Query parameter | Default | Meaning |
|---|---|---|
| `timeoutSeconds` | `30` | The longest the server works on the request, `1`–`120`. Past it the flush is stopped: `503 MAINTENANCE_TIMED_OUT`; the rows it flushed stay flushed |

**Response:**

```json
{
  "database": "mydb",
  "table": "orders",
  "rowsBufferedBefore": 50000,
  "rowsBufferedAfter": 0,
  "complete": true,
  "durationMs": 412,
  "asOf": "2026-12-02T10:00:00Z"
}
```

`complete` is `true` when every buffer of the table (rows, and its edge or vector buffers) is empty and no flush of it is writing.
Rows written while the flush ran stay buffered (`rowsBufferedAfter`), as do rows of a flush the memory budget refused; the background
flush takes them later. The flush first waits for the database's flushes running now (never for queued ones).

| Status | Code | Condition |
|--------|------|-----------|
| `400` | `INVALID_REQUEST` | `timeoutSeconds` outside `1`–`120` |
| `404` | `TABLE_NOT_FOUND` | No table of that exact name |
| `409` | `MAINTENANCE_NOT_APPLICABLE` | The table's durability is `memory`: its rows are never written to segments; nothing was done |
| `503` | `MAINTENANCE_TIMED_OUT` | Stopped at `timeoutSeconds` (with `Retry-After`) |
| `503` | `READ_ONLY` | This node does not accept writes |

#### `POST /api/databases/{db}/tables/{name}:demote`

Demotes the table's eligible hot segments to cold **now**: every segment the catalog records as
sealed and hot, oldest first, through the server's own demotion (the one its sweep and its memory broker use). Each segment is
answered. Same gate, refusal and `timeoutSeconds` as `:flush`; past the bound no further segment is demoted, and those demoted stay
demoted.

**Response:**

```json
{
  "database": "mydb",
  "table": "orders",
  "eligible": 2,
  "demoted": 1,
  "notDemoted": 1,
  "bytesReleased": 65536,
  "segments": [
    { "segmentId": 3, "status": "Pinned", "bytesReleased": 0, "message": "Segment is pinned and cannot be demoted." },
    { "segmentId": 4, "status": "Success", "bytesReleased": 65536 }
  ],
  "durationMs": 40,
  "asOf": "2026-12-02T10:00:01Z"
}
```

`status` is the server's: `Success` and `AlreadyCold` (another demotion moved it meanwhile) count as `demoted`; `Pinned`,
`SupersededByMerge` (merged into another segment meanwhile; its rows are there), `NotFound` and `Unsealed` are left as they are and
count as `notDemoted` — not failures. Rows still in the write buffer are in no segment yet: flush first. `ColdManifestUnavailable`,
`CatalogUpdateFailed` and `Failed` (the demotion threw) are failures and make the call `409 DEMOTION_INCOMPLETE`. A demoted segment's
rows are read from disk afterwards, and the table's policy may promote a segment back as it is read.

| Status | Code | Condition |
|--------|------|-----------|
| `400` | `INVALID_REQUEST` | `timeoutSeconds` outside `1`–`120` |
| `404` | `TABLE_NOT_FOUND` | No table of that exact name |
| `409` | `DEMOTION_INCOMPLETE` | A segment could not be demoted; `details` names each segment; the demoted ones stay demoted |
| `409` | `MAINTENANCE_NOT_APPLICABLE` | The table is `HotOnly` (the sweep would promote it back: set `storageTemperature` first) or of durability `memory` (no segments); nothing was done |
| `503` | `MAINTENANCE_TIMED_OUT` | Stopped at `timeoutSeconds` (with `Retry-After`) |
| `503` | `READ_ONLY` | This node does not accept writes |

There is no "compact now": the server merges small hot segments and cold partitions in the background by its own thresholds; an
operator merge with rules of its own is not available (BL-2044).

#### `POST /api/databases/{db}/tables`

Create a new table. Its column names are unique without case: `Region` and `region` in one request are
`400 INVALID_REQUEST` (`Columns 'Region' and 'region' of table 'orders' differ only in case: …`), as a name given twice is.

**Request:**

```json
{
  "database": "mydb",
  "name": "orders",
  "columns": [
    {
      "name": "id",
      "type": "Int64",
      "primaryKeyOrder": 1,
      "isAutoIncrement": true
    },
    {
      "name": "customer_id",
      "type": "Int64",
      "reference": {
        "targetTable": "customers",
        "targetColumn": "id"
      }
    },
    {
      "name": "total",
      "type": "Double"
    }
  ],
  "policy": {
    "storageTemperature": "Auto"
  },
  "schemaEvolution": "inferred"
}
```

`schemaEvolution` (`declarative`, `inferred` or `open`; anything else is `400 INVALID_REQUEST`) is the new table's setting. Omitted, the table takes its
database's default (`declarative` unless the database names another), written into the table at create. A `declarative` table cannot be altered, renamed or dropped over HTTP until
it is released with `PUT …/options`.

A `Decimal` column carries `"precision"` and `"scale"` — `1 ≤ precision ≤ 38`, `0 ≤ scale ≤ min(precision, 18)` — to declare
`Decimal(p,s)` (**ColumnarCore S13, 0.2.0**; precision above 18 **Query-3**; see [Data types](../http-api.md#data-types)). (**LoadSpeed S13, 0.4.0; breaking**)
Both are required: `"type": "Decimal"` without them is `400` — *A Decimal column declares its precision and scale
(Decimal(p,s), 1 ≤ p ≤ 38, 0 ≤ s ≤ min(p, 18)); the undeclared Decimal is retired.* — a precision above 38 is `400`
*Decimal precision above 38 is not supported (got N).* and a scale outside 0 – min(p, 18) is `400` *Decimal scale must be between 0 and 18 and at most the precision P (got S).* A `Decimal(p,s)` partition key is refused, and so is a primary-key, unique or cluster column of `Decimal(p > 18, s)` (*"Column 'x': a Decimal(p,s) column with p > 18 cannot be a primary-key, unique, cluster or partition column; use Decimal(18,s) or a String."*). A type is a name: `"Json"` and `"ZonedTimestamp"` are reserved and refused with their own messages, and `"7"` or `"Int32, Double"` is an unknown type ([Data types](../http-api.md#data-types)).

`"scenarios": true` creates a **[scenario table](formulas.md#the-scenario-table)**: a table whose rows are stored what-if overrides, with the fixed columns `scenario`, `key`, `table`, `column`, `value`, `basedOn` and `basedOnKnown` (others may be added), validated at commit. A table that breaks the shape is `400 SCENARIO_TABLE_INVALID`. The attribute is fixed at create; it is shown as `"scenarios": true` in the response, the table detail and the schema (absent otherwise). `"scenarios": { "live": true, "values": "<table>" }` creates a **[live scenario table](formulas.md#live-scenario-tables)**: the formula maintainer keeps every scenario in it computed, in the named values table (create it first, with the fixed six columns), which only the maintainer writes; the response, the table detail and the schema show the object. A database keeps 16 live scenarios (`409 SCENARIO_LIVE_LIMIT`).

(**ADR 0072, 0.14.0**) **An `Expression` column** holds a [formula](../../guides/formulas.md) per row and names the column it drives:
`{ "name": "formula", "type": "Expression", "drives": "amount" }`. It is nullable whether or not `isNullable` says so (a row with no formula
is an input), and the response, the column listing and `…/schema` show it with `"type": "Expression"` and `drives`. The table must have a
`Strict` primary key and be an ordinary table; the Expression column is not a key, partition or cluster column and has no default,
`unique`, reference, check or derivation; the driven column is a nullable scalar of the same table that is not a key, partition or cluster
column, not derived, identity, server time or auto-increment, not a vector or an array, and driven by no other Expression column. A
violation is `400 FORMULA_COLUMN_INVALID` naming the rule. A query answers the column's type as `"Expression"` and each row's formula as a
JSON object (`null` for an input row). (**BL-1512, 0.15.0**) (**BL-1491, 0.15.0**) So does every other JSON body that carries rows
of the table: the `returning` rows of a `PATCH` or `DELETE` of its rows and of a named mutation (insert,
upsert, update and delete) — which wrote the canonical text as a string of escaped JSON until this train — a named query's body and a
policy-inspect sample. Two reads keep the stored text, on purpose: a **group-by** whose key is the Expression column answers the key as a
`String` (`"types": ["String", …]`), as a grouped value and not a table row; and a **materialized query** over the table copies the column
into its result as a plain `String` column (a result is an ordinary table, never an Expression column), so its body holds the text.

(**Horizon, 0.5.0**) `policy.retention` — `{ "keep": "90d" }`, a whole number of minutes, hours, days or weeks (`m` / `h` /
`d` / `w`) — declares [retention](../../guides/retention.md): rows whose first cluster column is older than the server's clock minus
`keep` are not returned, not written (counted as `expiredRows`) and dropped by whole segments. The table's first cluster column
(lowest `clusterOrder`) must be a `Timestamp` or `Date`; it may be nullable. A refused declaration — no such column, a `keep` that is
not a duration, an edge table, a table with a vector column — is `400` naming its reason. The response's `policy` carries `retention` and `horizon`.

A `Vector` or `MdVector` column is refused `400 VECTOR_COLUMN_UNSUPPORTED`, nothing created: this request carries
no vector configuration, and such a column could hold no vector. Make a vector table with `POST …/tables/{name}:create-vector-column`, or a
schema document's `vector` / `mdVector`.

**A table carries no security (**BL-1464, 0.16.0**).** `POST …/tables`, `PUT …/tables/{name}/options`, edge-table create, vector-column create and materialized-query create refuse a body that sends a security member with `400 REQUEST_MEMBER_UNKNOWN` (`SCHEMA_UNKNOWN_MEMBER` up to 0.17), naming the member and what replaces it, whatever its value. `PUT …/options` sets `culture` only. Who may read or write the table is a statement. See [Policy](../../auth/authorization.md).

```json
{
  "database": "markets",
  "name": "SpotQuote",
  "columns": [
    { "name": "SecurityId", "type": "String", "primaryKeyOrder": 1, "partitionKeyOrder": 1 },
    { "name": "Source", "type": "String", "primaryKeyOrder": 2, "partitionKeyOrder": 2 },
    { "name": "Bid", "type": "Double", "isNullable": true }
  ]
}
```

**Response:** `201 Created` with table detail

<a id="table-names"></a>**Table names** (**BL-1468, 0.14.0; breaking**). One rule for every way a table gets a name: this
create, the rename below, `POST …/edge-tables`, `…:create-vector-column`, the embedded API, every table a schema file declares, and
every materialized query (over HTTP or in a schema file's `materializedQueries`), whose name is its result table's.
A table name:

- is not empty and not whitespace only, and is not `.` or `..`;
- contains none of `/ \ : * ? " < > |`;
- does not start or end with a period (`.`) or a space;
- does not start with `__mqbuild_`, which is reserved for the engine's own materialized-query build tables.

Anything else (letters, digits, `_`, `-`, other Unicode) is allowed. Matching is exact (`orders` and `Orders` are two tables). A
name that breaks the rule is `400 INVALID_REQUEST` and the message names the rule it broke, for example *Table name cannot start or
end with a period or space (invalid for directory names).* Before, only the embedded create applied this rule; the HTTP create and
rename, the graph and vector creates and the schema apply accepted any name.

#### `DELETE /api/databases/{db}/tables/{name}`

Delete a table. A `__mqbuild_*` name is `404 TABLE_NOT_FOUND` (**BL-1468, 0.14.0**): a materialized query's build table is not
addressable. Refused `409 SCHEMA_EVOLUTION_FORBIDDEN` on a `declarative` table (it was `400 DECLARATIVE_SCHEMA_DDL_FORBIDDEN` on a table schema apply created, **BL-1177, 0.7.1**). To drop
such a table, remove it from the schema file and apply with `allowDestructive: true`, or release it first (`PUT …/options`). Needs `manage` on the database.

The table's edges and vectors still in their write buffers go with it. Before, they stayed: every flush of them
failed, so every [backup](../../guides/backup.md) was refused `BACKUP_BUFFERS_UNSEALED` naming the dropped table, the WAL could not be
checkpointed past their frames, and the close wrote no clean-shutdown marker — until the server restarted. An edge or vector insert that
was under way when the table was dropped is answered `404 TABLE_NOT_FOUND`.

**Response:** `204 No Content`

#### `PATCH /api/databases/{db}/tables/{name}`

Rename a table. `newName` follows the [table-name rule](#table-names): breaking it is `400 INVALID_REQUEST`. A `__mqbuild_*` `{name}` is `404 TABLE_NOT_FOUND`.

The rename rewrites every definition in the catalog that names the table, in the same change: other tables'
`references` to it (its own self-references too) and every table's `tee` / `route` transform whose `to` is it. A point-in-time restore
and a replica replay the rename the same way. Before, both kept the old name: a tee into the renamed table failed each insert it
matched, and once another table took the old name the reference and the tee resolved to that table — rows copied into it, a child's key
checked against it.

A table a stored definition outside the catalog names is not renamed: the request is refused `409 TABLE_RENAME_REFERENCED`, and nothing
changes, while

- a **materialized query** reads the table (its `sourceTable`), or the table is a materialized query's **result**;
- a **named query** reads the table (as its `table` or a join's) or a **named mutation** is of the table;
- an **access-policy statement** whose resource names the table — `<db>/table/<name>` — is a role's, a principal's, a limited key's
  (one that has not expired or been revoked) or the signup setting's, in the auth database that governs the database. A wildcard
  resource (`*`, `<db>/*`, `<db>/table/*`) follows the table and does not refuse. If that auth database exists and is not open, the
  rename is refused too: its statements cannot be checked;
- an **access-policy statement** names the **new name**: it admits nothing while no table has that name, and a table
  renamed into it would start being granted by it. A table *created* under that name is not a rename and is not refused.

The message names each definition (a statement by its holder). Drop or redefine each, rename the table, then re-create them by the new
name. Table names match exactly: a definition naming the table in another case names another table. Before, the rename went through:
the query's maintenance and every named call kept the old name, and a statement granted the table under a name nothing had any more —
and granted it again to a table created later under that name.

A `newName` that is a table's, or a materialized query's — one being created included, before its result table exists — is
`409 TABLE_EXISTS` (the query's name was not checked, so a table renamed into a query's create was taken for
the query's result).

**Request:**

```json
{
  "database": "mydb",
  "newName": "orders_archive"
}
```

**Response:** `200 OK` with table detail

#### `PUT /api/databases/{db}/tables/{name}/options`

Change a table's options: its `culture` and its `schemaEvolution`. Needs `manage` on the database; a database whose declaration names a `schema`
answers `409 DECLARED_IN_CONFIGURATION`. A security member is `400 REQUEST_MEMBER_UNKNOWN` (a table carries no security).

**Request:**

```json
{ "database": "mydb", "schemaEvolution": "inferred" }
```

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| `database` | string | Yes | Database name; must match the path. |
| `culture` | string \| null | No | IETF culture tag; `null` clears it; omitted leaves it. |
| `schemaEvolution` | string | No | The table's new setting — `declarative`, `inferred` or `open` (anything else is `400 INVALID_REQUEST`); omitted leaves it. |

**On a `declarative` table the setting, sent alone, is the one change this route takes** — it releases the table. Any other member beside it, or no
`schemaEvolution` at all, is `409 SCHEMA_EVOLUTION_FORBIDDEN`, and nothing is applied. Leaving `declarative` is therefore an explicit, privileged act of a principal that holds `manage`,
never the side effect of a client; a `schema apply` that names the table sets it back (the plan lists `schemaEvolution: inferred → declarative`). The change is logged and
replicated. It is also how a table created by `POST …/tables` without a setting (so `declarative`, in a database that names no other default) is made alterable over HTTP.

**Response:** `200 OK` with the table detail, `schemaEvolution` included.

#### `PUT /api/databases/{db}/tables/{name}/policy`

Update table storage policy and per-table residency. Works on **any** table, including a
materialized query's result table (whose name is the query's name). The one limit (**BL-1177, 0.7.1**): on a table schema apply
created, or on any `declarative` table, a request that **changes** `storageTemperature` or `retention` is refused `409 SCHEMA_EVOLUTION_FORBIDDEN` (it was `400 DECLARATIVE_SCHEMA_DDL_FORBIDDEN`), because the
schema file owns both. Restate them and change only the residency fields, or change them in the file.

**Request:**

```json
{
  "database": "mydb",
  "storageTemperature": "Auto",
  "memoryRowCap": 50000,
  "memoryFilter": "{\"and\":[{\"column\":\"status\",\"op\":\"eq\",\"value\":\"open\"}]}",
  "hotOnlyBackstop": "RefuseWrites",
  "residency": {
    "hot": { "pin": 67108864, "floor": "5%", "ceiling": 536870912, "priority": 10 },
    "keyMap": { "pin": "all" }
  }
}
```

| Field | Type | Description |
|---|---|---|
| `database` | string | Required. |
| `storageTemperature` | string? | `Auto`, `HotOnly` or `ColdPreferred`. Omitted = unchanged when the body sets any other policy member (see below). |
| `retention` | object? | (**Horizon, 0.5.0**) `{ "keep": "30d" }`: declares or changes the table's [retention](../../guides/retention.md). Omitted = unchanged. A body that sets only `retention` may leave `storageTemperature` out (the temperature is kept). Once declared, retention **cannot be removed**: an omitted or `null` `retention` leaves it as it is (only the embedded `SetTablePolicyAsync` refuses a policy without it); a longer `keep` leaves the horizon where it is. Refused (`400`) on a table whose first cluster column is not a `Timestamp` or `Date`, on a table a windowed query completes from, and on a table a query reads that does not group by the retention column (BL-1060). |
| `memoryRowCap` | integer? | Cap on resident (hot) rows for this table. |
| `residency` | object? | The table's residency declared per tier — `hot` (its hot segments), `keyMap` (its cold key map), `keyCache` (its write path's key cache), `writeBuffer` (its rows not yet flushed: `pin`, `ceiling`) — each `{ "pin", "floor", "ceiling", "priority" }`, and `table` (the whole table: `pin`); see [Residency per tier](#residency-per-tier) below. A tier given replaces that tier's declaration, `{}` clears it, a tier not given is unchanged. |
| `memoryFilter` | string? | JSON predicate naming which rows are preferred-hot. Operators: `eq`, `ne`, `lt`, `lte`, `gt`, `gte`. Affects demotion *ordering* only: a segment whose statistics rule out every row for the filter is demoted first. (**ColumnarRead S14, 0.3.0**: the server now applies it; before, the preference only ever took effect in the engine's tests.) |
| `hotOnlyBackstop` | string? | What happens when honouring a `HotOnly` pin would breach the ceiling: `RefuseWrites` (default) or `DemoteAnyway`. |
| `memoryIntent` | string? | The in-memory representation intent: `Auto` (default — the engine keeps a mutation-heavy table's write buffer mutable and seals an append-mostly one), `Mutable` (never sealed to immutable hot segments) or `Immutable` (sealed eagerly), any case. |
| `sealRows` | integer? | The write-buffer row count at which an append-mostly table is sealed to an immutable hot segment (default `2000`). `0` returns it to the default. |
| `sealBytes` | integer? | The write-buffer size in bytes at which it is sealed, checked before `sealRows` (default `1048576`). `0` returns it to the default. |

A member the body does not have is `400 REQUEST_MEMBER_UNKNOWN`, naming it — **`targetMemoryBytes` among them** (since 0.20.0: the per-table hot-byte target is removed, with no alias; its two meanings, an `Auto` table's demotion target and a `HotOnly` table's own budget, are `residency.hot.ceiling`). To keep every row of a table resident, set `storageTemperature: "HotOnly"`; to guarantee a number of bytes, declare a pin.

**A request that changes only a residency member may leave `storageTemperature` out** (it was `400 INVALID_REQUEST`, S08's finding). A body that sets `memoryRowCap`, `residency`, `memoryFilter` or `hotOnlyBackstop` without `storageTemperature` keeps the table's temperature, as a body that sets `retention`, `sealRows`, `sealBytes` or `memoryIntent` does; on a table schema apply created it is served, since the temperature the file owns is not changed. A body that sets no member at all still needs `storageTemperature` (`400 INVALID_REQUEST`, `Invalid storageTemperature ''. Valid values: Auto, HotOnly, ColdPreferred.`).

A body that sets `sealRows`, `sealBytes` or `memoryIntent` may leave `storageTemperature` out, as
one that sets only `retention` may. The three take effect at once — the running server seals by the new thresholds from the next
check, not from the next start — and are not owned by a schema file (BL-1177's limit does not cover them). A table an upsert write
stream feeds stays mutable while it does, whatever the thresholds; an explicit `memoryIntent` replaces that. A negative threshold or an
intent that is not one of the three names is `400 INVALID_REQUEST`.

⚠️ **Sentinel convention — omitted is not the same as cleared.** `null` / omitted means *leave
unchanged*. `0` **clears** a `memoryRowCap`; `""` clears a `memoryFilter`; `{}` clears a `residency` tier. A
`0` or negative value is rejected as a *setting* (`400`) precisely so it can be a safe clear
sentinel.

<a id="residency-per-tier"></a>
**Residency per tier** (since 0.20.0; ADR 0083 `D-2`, `D-5`). Each table is an account of its own in the server's memory
tree, and each of its tiers an account under it (`pool/<database>/table.<id>`, and `…/table.<id>/hot`, `…/key-map`, `…/key-cache`,
`…/write-buffer`), so the table's bytes and each tier's are exact, and a declaration acts on that account. (A flush that seals cold
builds its segment on `…/table.<id>/flush`, which is no tier and takes no declaration: under the table and its pin, outside the write
buffer's ceiling and pin.)

A branch's own accounts are under `pool/<database>/branch.<name>`: every table's `hot` tier (its copy of the database's hot segments and its
own flushes), and every tier of a table the branch created, or inherited and the database has since dropped. No residency declaration applies
there, and the database's budget bounds them: a branch flush the database has no room for seals cold, and nothing releases a branch's hot
segments before its close, its drop or its table's drop. A branch's inherited tables' write buffer, key map and key cache share the database's
`table.<id>`.

| Member | Form | What it does |
|---|---|---|
| `pin` | `"all"` or a number of bytes | **Bytes**: a reservation — the tier account's minimum, charged against the database at once, which nothing else may take; the broker's release never takes the tier below it. **Admitted or refused at the declaration**, the policy as a whole: what a change gives up counts as given up (a pin moved from one tier to another needs room for the move, not for both), and a refused change keeps every pin as it was. A pin that does not fit beside every other pin and reserve is `409 RESIDENCY_PIN_REFUSED`, naming the table, the tier, the bytes asked, the binding account, its charge and its limit, and nothing is written (a create: the table is not created). **`"all"`**: nothing the tier holds is released or demoted (a hot tier's segments are pinned as a `HotOnly` table's are; unlike `HotOnly`, it does not load what is on disk), not even under the `HotOnly` backstop. At the next open, on a replica with less memory, or when a change is replayed from the log (a point-in-time restore), a pin that no longer fits is not held and shows `refused` on the accounts endpoint — never forced over the room, and never a failed replay; it is asked again whenever room comes back (a table dropped, a pin lowered, the budget raised). |
| `floor` | a number of bytes or `"<n>%"` of the database's budget | The broker releases this tier below its floor only after **every** tier's bytes above its floor in the same cost class are gone. A floor is not a pin: the second pass reaches it. |
| `ceiling` | a number of bytes or `"<n>%"` | The tier account's **limit**: its next page past it is refused where the tier already handles a refusal — a hot flush seals the segment cold (`Auto`; on a `HotOnly` table it is not a limit but the table's own write budget: its writes meet its `hotOnlyBackstop` when its hot bytes reach it), a key-map partition is a miss the segment probe answers, a key cache does not cache (a committed row's entry is still taken — at its write, and when an open, a point-in-time restore or a replica puts the row back, so a table buffered past its ceiling still opens). On the hot tier it is also the maintenance sweep's demotion target. |
| `priority` | an integer (default `0`) | The order inside a release cost class: lower first, then the oldest. |

A percentage is of the database's memory budget, resolved when declared, at open and when the budget moves. A `pin` is not a percentage;
`floor` and `ceiling` are not `"all"`; a floor above its ceiling, a pin above its ceiling, and `pin: "all"` with a ceiling are `400`; a
`ColdPreferred` table declares no `hot` tier (`400`).

Two declarations are not a released tier's, and take fewer members:

| Declaration | Members | What it does |
|---|---|---|
| `writeBuffer` | `pin` (bytes), `ceiling` (bytes or `"<n>%"`) | The rows not yet flushed. **`pin`**: room reserved for them, admitted or refused at the declaration like any pin; a write to the table is admitted into that room first, so it is not refused or kept waiting for memory while its rows fit there, even when the database is otherwise full. **`ceiling`**: where the table's flush starts, on the buffer's exact bytes — whatever its seal thresholds and `memoryIntent` say (a `Mutable` table's too), one flush batch a maintenance cycle until the buffer is back under it. It refuses no write: a write past it is paced by the flush debt as every write is. The write buffer is emptied by its flush, which is what makes its rows durable in segments, never released by the broker, so `pin: "all"`, `floor` and `priority` are `400`. |
| `table` | `pin` (bytes) | The whole table: the table's account's minimum, kept across all its tiers — the broker's release of its hot tier, key map or key cache never takes the table's pages below it, its write buffer's pages counted in, and neither does the maintenance sweep's demotion (since 0.20.0: the sweep kept only the hot tier's own pin, so an `Auto` table was demoted below its table pin). Pages a release already let go but a read still open holds (a demoted segment a long scan still sees) are on their way out: they are not released again and do not count toward the pin. Admitted or refused (`409 RESIDENCY_PIN_REFUSED`) like any pin; a tier's own pin sits inside it. `pin: "all"`, a percentage, `floor`, `ceiling` and `priority` are `400`: declare them on the tiers. |

A [materialized query](../../guides/materialized.md)'s residency is its result table's: declare it here, on the result's
name; a rebuild carries it (the build table reserves nothing of its own: the result's pin is held by the generation readers see, and by the new one once the old has gone). [`GET /api/server/memory/accounts`](health-and-metrics.md#get-apiservermemoryaccounts) explains each table's tiers.

⚠️ **`memoryRowCap` and `memoryFilter` are enforced on `Auto` tables only.** On
a `HotOnly` or `ColdPreferred` table they validate and persist, and the maintenance sweep ignores
them — so a row cap set on a pinned table does nothing and reports no error. This catches people most
often on materialized query result tables, where the temperature was declared on the query rather
than here: see [Hot/Cold Storage](../../guides/hot-cold.md#mq-result-tables).

🔎 **The row cap and the filter are targets a periodic sweep converges on, not instantaneous limits** — a burst can exceed
them between sweeps. A tier's `ceiling`, above, is a limit, and so is the process's memory limit.

(**Horizon, 0.5.0**) The policy detail carries `retention` and `horizon` (the instant, UTC, below which the table's rows are
gone) when the table has retention; both are omitted otherwise. It always carries `memoryIntent`,
`sealRows` and `sealBytes` — here, on `GET …/tables/{name}` and on the stats routes.

**Response:** `200 OK` with policy detail

#### `POST /api/databases/{db}/tables/{name}/columns`

Add a column to a table.

**Request:**

```json
{
  "database": "mydb",
  "name": "total",
  "type": "Double"
}
```

`"precision"` / `"scale"` beside `"type": "Decimal"` add a `Decimal(p,s)` column, as on create (**ColumnarCore S13,
0.2.0**); (**LoadSpeed S13, 0.4.0**) they are required, and a `Decimal` without them is refused `400` as on create. A
column cannot be changed to or from `Decimal(p,s)`, or to another precision or scale (`Decimal(18,s)` to `Decimal(38,s)` included): add a new column and copy. A `Decimal(p > 18, s)` column is never a key: it is refused as on create.

(**ADR 0072, 0.14.0**) `"type": "Expression"` with `"drives": "<column>"` adds an [Expression column](#post-apidatabasesdbtables), by the
same rules as on create. No column becomes or stops being an Expression column, and an Expression column does not change what it drives:
add a new one and drop the old. Dropping an Expression column leaves its driven column's values as inputs; a driven column cannot be
dropped while it is driven. Adding an Expression column to a source table of a materialized query whose result a formula reads (any table on the query's chain,
its upstream queries' sources included) is
`409 FORMULA_TABLE_REFERENCED`, naming those formula cells: a formula may not read a query over a formula table (the dependency cannot be
followed through the query), so the table may not become one under such a reader. The same holds for a schema document's added Expression
column (a failed entry) and a branch merge.

A `Vector` or `MdVector` column is refused `400 VECTOR_COLUMN_UNSUPPORTED` on every table, nothing changed: no
add-column carries a vector configuration, so the column could hold no vector (and on an edge table every read of a buffered edge failed).
A vector column is declared with its table (`POST …/tables/{name}:create-vector-column`, or a schema document, whose add-column of a vector
column is a failed entry). Before, it was added.

**No two columns of a table are equal without case.** A write matches column names without case, and so does
an access-policy statement's `where`, so a second column `region` beside `Region` would be the same column to them and another to the
catalog. A name the table holds in any case is refused `409 COLUMN_EXISTS`, the message naming the spelling it holds:
`Column 'region' already exists in table 'orders' as 'Region': column names are unique without regard to case.` A data directory whose
catalog holds such a pair (made before this rule) is refused at open, naming the table and both columns.

**Response:** `201 Created` with column detail

#### `PATCH /api/databases/{db}/tables/{name}/columns/{columnName}`

Alter a column: `type`, `nullable`, `autoIncrement`, `references`, and/or `newName` (rename) — at least one, or `400`. The
`encoder` field is gone (**BL-768, 0.3.0**): it changed nothing since columns choose an encoding per vector, and a
request carrying only `encoder` is now refused as having nothing to alter. The example renames a column.

(**BL-1199, 0.9.0**) A partition-key column is not renamed: `newName` on one is refused `400 PARTITION_KEY_FIXED`, before
any other field of the request is applied (it was renamed; on a composite key a rename to or from `tenant_id` changed which column,
and which JWT claim, partition-level security filters on).

A rename (`newName`), a change of `nullable` and a change of `type`, `autoIncrement` turned on and a
`references` set (which holds the referenced table's writes out too) hold the table's writes out while they switch: the
request waits for the writes already in flight on the table, and a write that arrives meanwhile waits for the change or is refused
`409 WRITE_CONFLICT` (nothing applied; retry it — the retry reads the table as it is now). If the writes in flight have not finished
within 60 s (on each table, for a `references`), the alter is refused `409 WRITE_CONFLICT` and nothing is changed; retry it. Before, a write
in flight across a `type` change failed half-done or with `500`; one across a `references` landed a row whose parent did not exist (or a
delete of a parent left its children without one) under a reference whose check had passed; and one across `autoIncrement` stored an
id the counter later gave out again — two rows of one key. A column of a materialized query's result
table keeps its name and nullability: `newName` or `nullable` on one is refused `400 INVALID_REQUEST` naming the query (its
definition names the column; change the query instead). Before, a rename did not reach the rows still in the table's write buffer
until the server restarted: an update or upsert of those rows stored `0` (or `null`) in the renamed column, an update or delete
filtered on the new name matched none of them, a `unique` column admitted a duplicate of one, and change events carried the old name.
On 0.17.x and earlier, restart the server after a rename, before writing to the table.

A rename changes every place the table's definition names the column, in the same change: a
derived column's expression, the table's `checks`, its transforms' `when`, an edge table's `srcColumn`, `dstColumn` and `edgeLabel` column, and
every column's `references` (in any table, this one included) whose `targetTable` is this table's exact name. A name there is renamed when it reads the
renamed column — the exact spelling, or else the one column whose name matches it without regard to case. Still refused: renaming a
column a formula reads (`409 FORMULA_TABLE_REFERENCED`), and one a materialized query, a named query or mutation or an
access-policy statement reads (`409 COLUMN_RENAME_REFERENCED`, below): those definitions are stored outside the catalog and are
not rewritten. The table's memory filter (`policy.residency.memoryFilter`) is rewritten with the others.
Before, the rename changed the one column: a derived column computed from a missing value (a `case when` on it took its `else`), a
check on it passed every row, a transform's `when` on it matched none, a foreign key to it refused every child row and no longer
refused deleting a parent row a child named, and an edge table whose endpoint or label column was renamed refused every edge insert
and, after a crash, read its buffered edges' endpoint as `0`. On 0.17.x and earlier, do not rename such a column; if you did, check
the rows written since.

A column a stored definition reads is not renamed: `newName` is refused
`409 COLUMN_RENAME_REFERENCED`, before any other field of the request is applied, while

- a **materialized query** over the table names the column — its `where`, its `select`, its `group`, an aggregate's input or order, the
  order or tie-break of a `pick`, its window. A query written with no `select` is stored with its list of columns,
  so it names each column it carries, and a column added after the query was created is renamed freely;
- a **named query** that reads the table (as its table or a join's) or a **named mutation** of the table names the column;
- an **access-policy statement** whose `where` reads the column — or reads the **new name** — and whose
  resource reaches the table (`*`, `<db>/*`, `<db>/table/<name or *>`, or a query or mutation of the database) — a role's, a
  principal's, a limited key's (one that has not expired or been revoked) or the signup setting's,
  in the auth database that governs the database. Names are compared without case: a `where` spelled `region` reads a column named
  `Region`, and renaming another column to a name the table lacks that a statement reads would make the statement read that column
  instead, so it is refused. (Renaming another column to `region` beside `Region` is refused first, `409 COLUMN_EXISTS`: column names
  are unique without case.) If that auth database exists and is not open, the rename is refused too: its
  statements cannot be checked.

The message names each definition (a statement by its holder, never its `where` values). A rename rewrites the table's own definitions
in the catalog — derived expressions, checks, transforms, references — but not these: drop or redefine
each, rename the column, then re-create them by the new name. Before, the rename went through: a `filter` query over the renamed column
answered an **empty** result and reported itself current, a query selecting it (or holding the whole row) went to `Error`, every call of
a named query or mutation naming it failed `COLUMN_NOT_FOUND`, and a statement on it granted no row of the table.

A `type` change that converts values (a Tier 2 change, such as `String` to `Int32`) is refused before anything changes when a **live** value does not convert, or a null sits in a `NOT NULL` column — *Column 'w' on table 't' cannot change from String to Int32: the value 'xyz' (hot segment 3, row 2) does not convert. Every live value converts or the change is refused; nothing was changed.* A deleted row's old value does not count. While a coalesce or a tier move of the table runs past 60 s the change is refused `409 WRITE_CONFLICT` and can be sent again. A `type` change of a **primary-key column** also waits for the table's writes and flush in flight, up to 60 s each, and is refused the same way; and a write that read any column's old type before the change is refused `409 WRITE_CONFLICT` (nothing applied; retry it). See [Schema: column type changes](../../guides/schema.md#schemadiffresultwarnings--unsupported-modifications).

**Request:**

```json
{
  "database": "mydb",
  "newName": "total_amount"
}
```

**Response:** `200 OK` with column detail

#### `PUT /api/databases/{db}/tables/{name}/columns:order`

(**StudioControl S15**; the route is older) Reorder a table's columns: the order `GET …/tables/{name}` lists and `SELECT *` returns.
Needs `manage` on the database. Like every table and column DDL it is refused `400 DECLARATIVE_SCHEMA_DDL_FORBIDDEN` on a table schema
apply created, and refused on a node that does not accept writes.

**Request:**

```json
{
  "database": "mydb",
  "columns": ["id", "customer_id", "total", "created_at"]
}
```

| Field | Type | Description |
|---|---|---|
| `database` | string | Required; must be the database in the path. |
| `columns` | string[] | Required, non-empty: **every** column of the table, once each, in the new order. |

**Response:** `204 No Content`.

| Status | Code | Condition |
|---|---|---|
| `400` | `MISSING_DATABASE` | `database` is missing from the body |
| `400` | `INVALID_REQUEST` | `database` differs from the path; `columns` missing or empty; a name that is not a column of the table, a name twice, or a list that omits a column (the message says which) |
| `400` | `DECLARATIVE_SCHEMA_DDL_FORBIDDEN` | The table was created by schema apply |
| `404` | `TABLE_NOT_FOUND` | The table does not exist |
| `503` | `MEMORY_BUDGET_EXCEEDED`, `WAL_CAPACITY_EXCEEDED` | A capacity refusal; retry as the answer says |

#### `DELETE /api/databases/{db}/tables/{name}/columns/{columnName}`

Drop a column. Refused `409 SCHEMA_EVOLUTION_FORBIDDEN` on a `declarative` table (it was `400 DECLARATIVE_SCHEMA_DDL_FORBIDDEN` on a table schema apply created, **BL-1177, 0.7.1**).
No client issues this DELETE by itself: the C# client's reconcile, which issued it for each non-key column a row type omitted, is deleted.

(**BL-1178, 0.9.0**) Dropping the last column is `400 INVALID_REQUEST`. The message names the table and the column
(`Dropping column 'n' would leave table 't' with no columns.`), and the column stays. A primary key is dropped when another
column remains (`204`). A partition-key column stays `400 PARTITION_KEY_FIXED`, including when it is the only column.

**Dropping one column of a composite primary key changes the key to the rest.** When two rows share that rest, the drop is
refused `409 SCHEMA_PK_DUPLICATES` and nothing is changed: delete or update all but one row of each repeated key, or change the primary key,
then drop the column again. Like any primary-key change it waits for the table's writes and flush in flight, up to 60 s each, and is
`409 WRITE_CONFLICT`, nothing changed, when they do not finish; retry it. Dropping the key's only column leaves the table without a key, as
before. Before, the drop was made whatever the rows held: a table with cold segments then admitted an existing key again and could miss rows
in a read by key. A table this happened to keeps its repeated keys: look for them, and delete or update all but one row of each.

(**BL-1199, 0.9.0**) A partition-key column is not dropped: refused `400 PARTITION_KEY_FIXED` (it was dropped, leaving the
table's stored partitions keyed by a column it no longer had). Drop and re-create the table to change its key. A column that a statement's
`where` names may be dropped (`manage` on the database): the statement then admits no row of the table, and `aouda plan` warns
(`STATEMENT_COLUMN_UNKNOWN`).

**A column a materialized query uses is not dropped**: `409 COLUMN_DROP_REFERENCED`, the message naming each query and why, and nothing changed. A column a result only carries **is** dropped, and the result loses it: its column list is rewritten without the column (so are the lists of results built on it) and it is rebuilt, answering `409 MATERIALIZED_QUERY_RESULT_SCHEMA_STALE` until the rebuild publishes. See [the result's columns](materialized-queries.md#create-body-a-query-spec).

**Response:** `204 No Content`

---
