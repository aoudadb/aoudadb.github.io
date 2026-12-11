---
title: "Studio"
nav_order: 15
parent: "Guides"
---

# Aouda Studio — Web Management Console

_Domain: Studio UI features, data explorer, cluster management, admin operations_
_Status: Studio 0.16.0 (Principals: Access and Declaration pages); behaviour marked **next train** is on the phase branch and not in a release_
_Primary Phases: P5, P6, P9, P12, P16, P34, P36, P37 (thin), P39, Principals, Operability_
_Repo: `aouda-studio` (Next.js / React)_

---

## 1) What This Covers

Aouda Studio is the web management console for Aouda. It provides:

- **Data Explorer** — browse, query, filter, edit, and navigate data (admin listener)
- **Schema Management** — view/edit tables, columns, ERD diagrams, insert-time compute
- **Named Artifacts** — catalog from `schema.export()`, test/subscribe by name, structured authoring via schema apply
- **Memory and Storage** — what each table and database holds in memory and on disk, every residency setting of a table, database memory options, and flush, demote and checkpoint, for one table or many at once (**StudioControl, next train**)
- **Import and Export** — load a CSV, JSON or JSONL file into a table; export a whole table or filter as CSV or JSONL (**StudioControl, next train**)
- **Cluster Management** — node operations, topology, backup, configuration
- **Admin Console** — monitoring, access (principals, roles, sign-up, credentials, sessions, audit log), the declaration the server runs on, streaming (table + named query), bulk-load job monitor
- **Hub Integration** — sign in to Hub, organisations, registered servers, opening a server by an identity token (**Hub-1, next train**)
- **AI Integration** — natural language cluster operations

**Listener.** Studio always connects to the **admin** listener (`GET /api/databases` is the probe). Pointing it at the data-plane listener yields 404, not “no auth”. Studio is an operator client: it connects with a key or a session of a `_serverauth` principal. A browser app on the data-plane holds no key at all. See [Direct client access](direct-client-access.md).

---

## 2) Start Here

| I want to... | Go to |
|---|---|
| Access Studio instantly (no install) | §10 Hosted Studio at `studio.aouda.com` |
| Connect to a server from Studio | §10.1 Connect-to-Server Dialog |
| Browse and query table data | §3 Data Explorer |
| Run join or aggregate queries | §4 Query Worksheet |
| Manage cluster nodes | §6 Cluster Management |
| View backups and restore | §7 Backup Management |
| Watch a backup run, or test where backups go | §7 Backup Management |
| See which tables use the memory, and change many at once | §8 Memory and Storage Console |
| See and set one table's memory and residency | §5.5 Storage and Memory Tab |
| See a database's memory against its limit; change its share or weight | §8 Database Memory and Options |
| Flush, demote or checkpoint now | §5.5 Storage and Memory Tab, §8 Server Settings |
| Load a CSV / JSON / JSONL file into a table | §3 Import a File |
| Export a whole table or filter | §3 Export All Rows |
| Change the log level without a restart | §8 Server Settings |
| Manage table schemas and columns | §5.5 Schema Management |
| Toggle auto-increment on a column | §5.5 Toggle AutoId |
| Author unique / derived / checks / `call` / route / tee | §5.5 Insert-time compute |
| Catalog and test named queries / mutations | §5.6 Named Artifacts |
| See who may do what, and mint a key | §13 Access |
| See what the server's declaration file says, plan a reload, apply it, export it | §13 Declaration |
| Read a formula column, or ask why its cell has no value | §3 Formula columns |
| See a table's retention | §5.5 Storage and Memory Tab |
| Subscribe by named-query name | §13 Streaming Explorer |
| Seed an explicit auto-increment ID on Add Row | §5.5 Identity-insert |
| Manage branches | §5 Branches |
| Open a team's servers through Hub | §9 Hub Integration |
| Deploy Studio (self-hosted / Docker) | §11 Deployment |
| Install Aouda interactively (Aouda.Setup) | §12 Aouda.Setup Installer |

---

## 3) Data Explorer

### Table Browser

- Left sidebar: database selector, table list with row counts
- Main area: paginated data grid with virtual scrolling
- Cell editing: click to edit, inline validation, save on blur. A pending edit belongs to the row's primary key, so a reload, a sort or a delete that moves the rows does not move it onto another row (**next train**)
- An `Int64` or `UInt64` cell is a text cell: a value past 2^53 keeps its digits through an edit, the JSON export and a bulk expression operand (`$inc`, `$mul`, …), and text that is not a whole number in the type's range is refused with a message instead of being written as `0` (**BL-1111, next train**)
- Row operations: insert, duplicate, delete with confirmation

### Filter Builder

Visual filter builder with all engine operators:

| Operator | UI | Wire Format |
|----------|----|-------------|
| `=`, `!=`, `>`, `>=`, `<`, `<=` | Value input | Standard comparison |
| `IN` / `NOT IN` | Multi-value chip input | Array values |
| `LIKE` | Pattern input with `%` wildcard | String pattern |
| `IS NULL` / `IS NOT NULL` | Toggle (no value input) | Null check |
| `BETWEEN` | Two value inputs (low/high) | Range check |

Filters sync bidirectionally between the visual builder and the query bar text representation.

### Sorting and Pagination

- Click column header to sort (ascending → descending → none). With a column projection, the header you click is the column that sorts; before, it sorted the column at that position in the table (**BL-1246, next train**)
- `ORDER BY` in query bar
- `LIMIT` / `OFFSET` with page navigation
- Server-side count: a `count` aggregate on `POST .../query` (safe for large tables; the `.../query/count` route is retired, **Query-3, next train**)

### Bulk Mutation Panel

In the table data view, the **Bulk Mutation** tab provides a guided multi-step flow for
running WHERE-based updates, deletes, and truncations from the browser:

| Step | What you do |
|------|-------------|
| 1. Operation | Choose UPDATE, DELETE, or TRUNCATE |
| 2. WHERE builder | Build a predicate using the visual filter builder (same as the read query builder) |
| 3. SET editor (UPDATE) | Per-column literal or expression (`$inc`, `$mul`, `$dec`, `$div`, `$col`, `$ifNull`, `$upper`, `$lower`, `$trim`, `$concat`, `$substring`, `$round`, `$roundTo`, `$cast`) |
| 4. LIMIT (DELETE) | Optional — enables bounded rolling deletes with `hasMore` |
| 5. RETURNING | Multi-select column checklist for the response payload |
| 6. Preview | Runs `COUNT(*) WHERE …` and shows how many rows will be affected |
| 7. Confirm | Confirmation dialog: _"You are about to UPDATE/DELETE N rows. This cannot be undone."_ |
| 8. Results | Shows `rowsUpdated`/`rowsDeleted`, execution time, and RETURNING rows |

TRUNCATE needs an unconditional `delete` statement on the table ([Bulk Mutations §4](bulk-mutations.md#4-truncate)).
Studio does not check it: it asks you to type the table name to confirm, sends the request, and shows the server's refusal.
A delete limit that is not a whole number above 0 is refused in the panel (Execute stays off and the panel says why); before, `0`
or `-5` read as "no limit" and deleted every matching row (**BL-1111, next train**). A failed bulk delete reports "Deleted k of n",
refreshes the grid and keeps the dialog on the rows not yet deleted, and a batch delete ordered descending is sent descending, so
"delete the newest 10" deletes the newest (**BL-1111, BL-1838, next train**).

See [Bulk Mutations guide](bulk-mutations.md) for the full API reference.

### Import a File

An **Import** button on the table toolbar (beside **Add row**), and **Bulk Load** under ADMIN (a table of the selected database, then **Import**), open one dialog that loads a CSV, JSON or JSONL file into a table through [bulk-load](bulk-load.md) (**StudioControl S12**). The button is absent when the grid is read-only, in distinct mode and in demo mode. A read-only replica or a missing right is answered by the server and shown as it came.

| Step | What you do |
|---|---|
| File and format | Choose a `.csv`, `.tsv`, `.txt`, `.json`, `.jsonl` or `.ndjson` file; Studio picks the format and, for CSV, the delimiter (comma, semicolon, tab, pipe; you can override both) and whether the first row is a header. A preview shows the first rows |
| Mapping | Each column of the table is filled from a file column, matched by name (exact, then ignoring case, then ignoring case and punctuation); change any of them. A derived column is the server's to compute and is not offered; an auto-increment column is generated unless you tick **Identity insert** (then every row must carry the value); a column of a type no file cell can express (a vector) is left out and named |
| Options | **Validation** (`coerce`, or `strict`, which refuses duplicate keys and NOT NULL nulls), **If another load holds the table** (wait up to 30 s, or fail at once), **Table with derived columns, checks or transforms** (`applyTransforms` or `preTransformed`: the server asks for exactly one, see [Insert-time transforms](insert-transforms.md)), and whether an empty text cell is null or an empty string |
| Check | **Check the whole file** reads all of it, lists up to 100 problems by row and column, and gives the exact counts. The load does not start while a problem is found unless **Skip rows that cannot be read** is ticked (those rows are left out, counted and listed). Changing the mapping or a setting drops the check |
| Load | The file is read a second time and sent in batches; progress is the rows read and sent and the number of bodies the server acknowledged. The server's committed count is shown only when the load ends, with the job id; a difference from the rows sent is flagged. **Abort the load** aborts the job on the server |

Limits and rules: CSV and JSONL are read as a stream with no size limit of Studio's own; a JSON array is read whole and may be at most 100 MiB. A timestamp without a zone is read as UTC; a decimal is never rounded. (**Query-3, next train**) A number in a JSON or JSONL file is read as written: an `Int64` past 2^53 and a decimal with more digits than a double holds are loaded exactly, as numbers or as text. A number the column cannot hold is refused naming its digits (a long fraction into an `Int64`, a value past a `Decimal`'s precision or scale); into a `Double` it is the nearest double, and into a `String` column its digits as written. There is no resume and no upsert: bulk-load inserts, and a failed load is started again from the file (if an abort came during the commit, check the table's row count first). Row numbers count records in the file (a CSV header is row 1).

### Export All Rows

The table toolbar's **Export** menu has **Export all rows…** next to the CSV and JSON items, which write only the rows loaded in the grid (**StudioControl S13**). It exports the whole table, or every row the active filters name, as CSV or JSONL:

- Rows are read 5 000 at a time through the SDK in **primary-key order**; the grid's sort, column choice, computed columns and distinct are not applied. A table with no primary key is refused, and so is a partitioned table unless the filters name every partition column.
- Where the browser can save a file as it is written (File System Access API), you choose the file first and rows are written as they arrive; otherwise they are held in memory (at most 256 MB, and the error says so) and downloaded at the end.
- CSV writes null as an empty field and an empty string as `""`, with CRLF line ends and no BOM; arrays are JSON text. Vector columns are left out and named (use `aouda dump`). A value Studio cannot write exactly (a rounded `Int64`) stops the export instead of writing a wrong digit.
- Progress shows rows and bytes against the count taken when the export started; **Cancel export** stops between pages and keeps no file.
- A table with a `Strict` key (of any shape, a string or composite key too) is read by the server's cursor, so a row written during the export cannot make it skip or repeat one (**Query-3 S21f, next train**). Only a table the server cannot page (a `BestEffort` or `Recent` key) is read by `offset` (bounded at the server's `MaxResultRows`, 1 000 000 by default; a larger one is `aouda dump`) or by `key > last`, and that read can skip or repeat a row written during the export.

To copy whole databases rather than one table's rows, **ADMIN → Databases** carries a **Dump and load a database** panel with the `aouda dump` and `aouda load` commands. Studio runs neither: see [Dump and load](dump-load.md).

### Relationship Navigation

- Foreign key columns are clickable links
- Navigate to related record detail view
- Breadcrumb trail for navigation history

### Entity Detail View

Per-record detail page with:
- All fields displayed and editable
- Related records listed by foreign key
- Delete with confirmation

### Formula columns (**next train**)

An [`Expression` column](formulas.md) holds one formula per row. Studio shows and explains one; it has no formula editor, so it does not create or edit one ([§5.5](#expression-columns)).

- **The formula cell** reads as the formula's text (`Revenue - Cost`, `coalesce(a, 0)`; cut at 200 characters; a copy of the cell is the formula's whole JSON), with an `fx` header icon labelled "Formula". A row whose formula is null (an input row) shows `input`, not `NULL`. The cell is read-only.
- **The driven cell.** The column an Expression column drives is **read-only in a formula row**: the server refuses a write there with `FORMULA_VALUE_WRITE_REFUSED`. In an input row it is edited like any cell, and in a row read without the Expression column (a projection) Studio cannot tell, so the server's refusal answers. A formula row's driven cell that holds no value reads **no value — why?**.
- **Why.** A click on a formula cell, or on a formula row's driven cell, opens a read-only dialog with the answer of [`explain`](formulas.md#a-cell-that-cannot-be-computed-null-and-explain): the formula, each cell it reads with its value now (or "not readable by this account", or "(itself a formula)"), the reason a cell has no value (a division by zero, an overflow, …), the stored value and the cells that read this one. A row with no formula says it is an input row. Studio asks the server only when you click, with the row's full primary key (exact past 2^53; a `Date` key as its day); a failed call shows its code and message.
- **Forms.** The add-row form and the bulk SET editor never offer a formula column, because a new row is an input row. The query center shows a formula as its text too, and its edit mode offers no field for one.

### Array columns (**BL-035, 0.9.0**)

(**BL-035, 0.9.0**) Studio shows an [array column](array-columns.md) in the grid, the query worksheet, the query centre, the named-artifact
test panel and the record view as **its first five elements, and the count when there are more** (`[0.5, 0.52, 0.53, 0.55, 0.56, …] · 400 values`);
a null stays `NULL` and an empty array is `[]`. An **expand** opens a dialog that lists every element (paged, with the index) and
copies the whole value as JSON. Copy, CSV and JSON export write the wire's JSON form (`-0` kept, a `Byte[]` as base64, `Int64`
digits). An array column is **read-only** in Studio: no edit, no field in the add-row form (a row added from Studio holds null
there, so on a NOT NULL array column the add is refused), and it cannot be a filter, sort, group-by, aggregate, join key or the target of a bulk SET. The schema editor offers the
six types when you create a table or add a column, and the alter-column dialog does not change an array column's type. This is
the Studio release of this train, which bundles the matching `@aouda/client`; it needs a server of the same train.

---

## 4) Query Worksheet

Multi-purpose query workspace for advanced operations.

### Join Query Builder

Build multi-table joins visually:
- Pick join type: INNER, LEFT, RIGHT, FULL OUTER, CROSS
- Select join key columns (supports multi-column keys)
- Post-join filters on prefixed column names (`Table.Column`)
- Chained joins (up to 8 tables)
- Results in data grid with prefixed column headers

### Aggregate Query Builder

- Aggregate functions: SUM, MIN, MAX, COUNT
- GROUP BY column selection
- Combined with WHERE filters
- Results as grouped data grid

### Filter Groups and the SQL Preview

The worksheet's filter is a list of **groups**: the groups are joined by **OR**, and the conditions inside a group by the group's connector, a button that cycles **AND**, **OR** and **OR GROUP** (which starts a new group). The **SQL PREVIEW** is what runs, and so is the column projection you chose (**Studio BL-QUX-01, BL-QUX-03, next train**; before, OR between groups was not sent and the projection was not executed, and the page said so). The wire has no OR of AND groups, so Studio sends the filter as an AND of OR clauses; a filter that works out to more than 64 clauses (or 256 comparisons) is refused with a message that says to simplify it, and never run as an AND of everything. A condition with nothing to say yet (an empty `IN` list, a `BETWEEN` with no bounds) is neither sent nor shown in the preview.

### Expression SELECT (Computed Columns)

In the Projection section of the Query Worksheet, click **+ Computed column** to add a
server-side computed column:

1. Enter an alias name.
2. Select an expression type from the dropdown (arithmetic, coalesce, conditional).
3. Configure the operands (column references or literal values).
4. Run the query — computed columns appear as additional columns in the result grid.

Computed columns are evaluated server-side per row; they are not stored. See
[Bulk Mutations guide §8](bulk-mutations.md#8-expression-select--computed-columns).

### Free-Form Queries

Query bar accepts structured query syntax that maps directly to `@aouda/client` query builder methods. Supports all filter operators, sorting, pagination, projection.

---

## 5) Branches

Full branch management interface:

| Operation | UI |
|-----------|-----|
| List branches | Table view with name, creation date, status |
| Create branch | Dialog with name input |
| Delete branch | Confirmation dialog |
| Diff | Side-by-side view of changes between branch and main |
| Merge | Merge dialog with conflict indication |
| Branch-scoped query | Select branch context, then use data explorer normally |
| Branch-scoped insert | Insert data on a specific branch |

---

## 5.5) Schema Management

Studio's schema management surface lets you inspect and evolve table schemas entirely from the browser — no CLI or schema file required.

### Accessing the Schema View

Navigate to a table, then open the **Schema** tab. The schema view has these panels:

1. **Columns table** — all columns with type, nullability, key role, reference, auto-increment, unique, and derived.
2. **Storage Policy** — a read-only summary of the table's temperature and retention, with a link to the **Storage & memory** tab where they are edited ([Storage & Memory tab](#storage-and-memory-tab)).
3. **Who can reach this table** — the statements that name the table (see [§13 Access](#access)).
4. **Checks / route / tee** — write-time predicates and insert routing (see below).
5. **Durability Overrides**, then **Keys**, **Relationships (outgoing)** and **Indexes**.

Who may read or write a table is not a setting of the table: it is in the statements of principals and roles ([§13 Access](#access)). On a database whose schema the declaration file owns, the editing controls are disabled and badged with the file and the pointer ([§13 Declaration](#declaration)).

### The Columns Table

Each row in the columns table shows:

| Column | Description |
|--------|-------------|
| **Name** | Column name |
| **Type** | Aouda data type (e.g. `Int64`, `String`, `Timestamp`); an Expression column reads `Expression → drives <column>` (**next train**) |
| **Nullable** | Yes / No |
| **Key** | `PK (1)` for primary key with ordinal, `Partition`, `Cluster`, or `—` |
| **Reference** | Foreign key target in `→ table.column` format, or `—` |
| **Auto-increment** | `Yes` badge when `isAutoIncrement = true`, otherwise `—` |
| **Unique** | Toggle for non-PK, non-auto-increment columns (`unique: true` in `aouda.schema.json`) |
| **Derived** | Write-time expression; callers must not send a value (`TRANSFORM_DERIVED_READONLY`) |
| **Actions** | Per-row menu (see below) — shown only when the schema view is editable |

### Column Actions Menu

Click the `⋮` icon on any column row to open the actions dropdown. Available actions depend on the column:

| Action | Availability | What it does |
|--------|-------------|--------------|
| **Rename** | All columns | Opens a dialog to enter a new column name and apply it via the schema engine |
| **Toggle AutoId** | Integer columns only (`Int16`, `Int32`, `Int64`, `UInt16`, `UInt32`, `UInt64`, `Byte`) | Toggles `autoIncrement` on or off — see below |
| **Delete** | All columns | Opens a confirmation dialog and drops the column (destructive — cannot be undone) |

### Toggle AutoId — Enabling or Disabling Auto-Increment

The **Toggle AutoId** action changes the `autoIncrement` flag on an existing integer column. This avoids the "drop column and re-create" pattern that was previously required.

**How it works internally:**

Studio uses the schema export → patch → apply pattern:
1. Exports the full current schema document.
2. Flips `autoIncrement: true/false` on the target column in the document.
3. Calls `POST /api/databases/{db}/schema/apply` with the patched document (no `allowDestructive` flag — this change is never destructive).

**The Toggle AutoId dialog:**

When you click **Toggle AutoId**, a confirmation dialog opens showing:

- The target column and table names.
- The direction of the change:
  - **Manual → Auto** — the server will manage future inserts for this column.
  - **Auto → Manual** — you must supply explicit values for this column going forward.
- A yellow warning note when enabling auto-increment: _"The counter will recover from the MAX existing value in this column on first insert."_ This means the counter does not start at 1 — it starts at `MAX(existing values) + 1`, so manually-inserted IDs are never overwritten.

Click **Apply** to confirm, or **Cancel** to close without any change.

**After a successful toggle:**

- The **Auto-increment** column in the columns table updates immediately (the `Yes` badge appears or disappears).
- Studio invalidates and refetches the schema from the server so the displayed state is always current.

**Errors:**

If the apply fails (e.g. the server rejects a non-integer column, or the server has `WRITE_NOT_ALLOWED`), the error message appears inside the dialog. The dialog stays open so you can read the error and decide how to proceed. Your schema is never left in a partial or corrupted state — the apply is atomic.

**What columns are eligible?**

Only columns whose type is one of: `Int16`, `Int32`, `Int64`, `UInt16`, `UInt32`, `UInt64`, `Byte`. The "Toggle AutoId" menu item does not appear for `String`, `Double`, `Timestamp`, `Decimal`, `Guid`, or any other non-integer type. The server enforces the same constraint as an additional guard.

**Identity-insert on Add Row:** When the table has at least one auto-increment column, Add Row shows an **identity-insert** checkbox. Unchecked (default) omits the flag; auto-increment columns stay off the form and the client sends the `0` sentinel. Checked: auto-increment columns appear as required numbers; form `"0"` is stored as numeric `0`; the insert is `insert(payload, { identityInsert: true })`. This does **not** flip Toggle AutoId. Derived columns stay omitted. See [Getting Started — Seeding explicit IDs](../getting-started/index.md).

Toggle AutoId remains the UI for permanently switching Auto ↔ Manual on the column.

### Adding a Column

Click **Add column** above the columns table to open the Add Column dialog. Fill in:
- Column name
- Type (dropdown)
- Nullable flag
- Optional: primary key order, auto-increment, references

`Expression` is not in the type list (see [Expression columns](#expression-columns)).

### Renaming a Column

Click `⋮` → **Rename** on the column row. Enter the new name and click Rename. The server applies the rename via the catalog.

### Deleting a Column

Click `⋮` → **Delete** on the column row. Confirm by typing the column name in the confirmation dialog. **This operation is permanent and cannot be undone.** All data in that column is lost.

### Table-Level Actions

Above the columns table, three table-level action buttons are available:

| Button | What it does |
|--------|-------------|
| **Add column** | Open the Add Column dialog |
| **Rename table** | Rename the table across the catalog |
| **Delete table** | Drop the table and all its data (confirmation required) |
| **Generate Types** | Generate TypeScript type definitions from the current schema |
| **Ask AI** | Open the AI schema assistant (requires an LLM provider's key in Studio preferences) |

### Storage and Memory Tab

A table's page has three tabs: **Data**, **Bulk Mutations** and **Storage & memory** (`?tab=storage`; **StudioControl S08**). The tab shows what this table holds now and edits every residency setting the server lets you change. It reads the server when it opens and on **Refresh**; nothing is polled, and a value the server did not send reads "not available from this server", never `0`.

**Memory and storage now** (`GET …/tables/{name}/stats`; [HTTP API](../reference/http-api.md#get-apidatabasesdbtablesnamestats)): rows; memory now (hot segments, write buffer and read cache, with the total; it leaves out the database-wide key index, bloom filters and dictionaries); hot and cold segments; cold bytes on disk (shown as "at least" when the server knows the size of only some cold segments); and the last demotion. The tables list shows **Memory** and **On disk** columns from one `tables:stats` call. The table header's **Size** is the resident size only and is not this number.

**Residency, sealing and retention** (`PUT …/policy`). Studio sends only the fields you change:

| Field | What it does | Notes |
|---|---|---|
| Temperature | `Auto` (the engine decides hot vs. cold by access and memory budget), `HotOnly` (segments stay in memory), `ColdPreferred` (segments go to disk as soon as possible) | A table a schema apply created is owned by the schema file: the server refuses a temperature or retention change and says so |
| Memory intent | `Auto`, `Mutable` (never seal the write buffer), `Immutable` (seal eagerly) | |
| Row cap | The most rows kept hot | Auto tables only; empty removes it |
| Target memory | The table's hot-byte budget: a demotion target on an Auto table, a pin's reservation on a HotOnly table | `512 MB`, `1.5 GB`; empty removes it |
| Hot-only backstop | What a HotOnly pin does when memory runs out: `RefuseWrites` or `DemoteAnyway` | |
| Memory filter | A JSON predicate naming the rows preferred hot; it orders demotion and does not hide rows | Auto tables only; empty removes it |
| Seal rows / Seal bytes | The buffered rows or bytes at which an append-mostly table is sealed into a hot segment | Empty resets to the server's default |
| Retention | Rows older than this are dropped: whole minutes, hours, days or weeks (`30m`, `12h`, `90d`, `4w`), on a table whose first cluster column is a `Timestamp` or `Date` | Can be changed, never removed; Studio does not let you empty it |

A field the server did not send (an older server) is disabled and says it is not available. Studio does no cross-field checking of its own (a row cap on a HotOnly table, for example): the server's sentence is shown. Studio sends only the fields you changed; the server keeps every other one, the temperature included ([HTTP API](../reference/http-api.md#put-apidatabasesdbtablesnamepolicy)). The **culture** (collation) of the table is edited on the same tab. On a database whose schema the declaration owns, these controls are disabled and badged ([Declaration](#declaration)).

**Maintenance** (each asks for a confirmation and a time limit of 1 to 120 seconds, default 30, and shows the server's answer): **Flush now** writes the buffered rows into segments instead of waiting for the thresholds (`POST …/tables/{name}:flush`); **Demote hot segments** moves the table's sealed hot segments to cold now and says how many moved and why any did not (`:demote`; refused for a HotOnly table and for a table with memory durability); **Promote all cold** loads every cold segment back into memory so the table can be updated (`…/promote-all-cold-for-update`; it takes memory from the database's budget). A read-only replica refuses all three. A table that timed out can be asked again. See [Hot/cold storage](hot-cold.md).

### Retention in the schema view

**Retention** is also shown read-only in the schema view's Storage Policy summary: "Keeps 90d — rows before 2026-08-27 09:00 UTC are gone" (the horizon is always UTC), or "None — every row is kept" (**next train**). It is declared in the schema file and can be changed, never removed ([Retention](retention.md)). The table list's per-table summary carries no retention, so the page header of a table does not show it (**BL-1885, next train**).

### Expression columns

An [`Expression` column](formulas.md) is declared in the schema file or with the SDK. Studio has no formula editor, so it does not create one: the Add-column dialog and the Create-table form say so, and `Expression` is not a type they offer. The schema view lists such a column as `Expression → drives <column>` and offers only **Rename** and **Delete** on it; the server refuses a change of its type, default, unique or derivation. How its cells read in the grid is in [§3 Formula columns](#formula-columns-next-train). (**next train**)

### Schema Diff View (Migrations Page)

When you apply a schema change from the **Migrations** tab (Settings → Schema → Migrations), Studio shows a **Schema Diff View** before applying. Each planned change is color-coded:

| Color | Meaning |
|-------|---------|
| Green | Additive — safe change (e.g. `Add column`, `Add table`) |
| Red | Destructive — requires `allowDestructive` opt-in (e.g. `Drop column`, `Drop table`) |
| Blue | Alteration — safe column-level modification (e.g. `Toggle auto-increment`) |
| Muted grey | Other safe change (e.g. `Update policy`, `Update durability`) |

When the diff includes `UpdateColumnAutoIncrement` changes, the summary line shows `N column(s) altered` alongside the total change count.

Named-query / named-mutation / materialized-query changes render as human labels (create / replace / drop). **BL-174:** if the pasted desired JSON **has** a `materializedQueries` key — including `{}` — that map is desired state and **live MQs not listed will be dropped** (empty `{}` drops all; apply requires Allow Destructive). If the key is **omitted** or `null`, live MQs are left unmanaged and Studio does **not** warn-as-drop. See [Schema CI/CD](schema-cicd.md).

### Opening a table to the browser

A table has no switch for it (**BL-1464, 0.16.0**). A browser runs named queries and mutations only, and may run one when `anonymous`, `signup` or
the user's role holds an `execute` statement for it. Write the statement in **Settings → Access**, or in `aouda.json` when the declaration owns the
object; put its `where` in the same change for anything a user owns.

Details: [Direct client access](direct-client-access.md).

### Insert-time compute — unique, derived, checks, `call`, route / tee

Persisted through schema **export → patch → apply** (same pipeline as other schema edits). HTTP GET table does not always echo these fields; Studio reads them from `schema.export()`. Contract: [Insert-time transforms](insert-transforms.md).

| Control | Where | Notes |
|---------|--------|------|
| **Unique** | Columns table | Not on PK / auto-increment. Duplicates rejected across HRA, hot, and cold. |
| **Derived** | Columns table → Derived… | `ScalarExprNode` at write time. Add Row leaves the field read-only. Closed `call` allowlist: `upper`, `lower`, `trim`, `concat`, `substring`, `round`, `roundTo`, `cast`. |
| **Checks** | Table checks card | Named predicates; first failing row fails the **whole batch**. |
| **`call` on SET** | Bulk Mutation SET editor + computed columns | Same allowlist. Unknown `fn` cannot be chosen. |
| **route / tee** | Schema transform card | One kind per table. Mix of route+tee or a cycle fails apply (`SCHEMA_TRANSFORM_CYCLE`). Unmatched route is `TRANSFORM_ROUTE_UNMATCHED` (error, not a silent fallback). Tee copies to matching targets while ingress still stores. |

### 5.6) Named Artifacts

Sidebar: **SCHEMA → Named Artifacts**. Hidden with SCHEMA for Data Owner (correct).

Named queries and named mutations live in `aouda.schema.json`. Identity is the **unique name**. Inventory is `schema.export()` only. There is **no** runtime `POST …/register`. Omitting a name deletes the definition (one Delete).

| Action | What Studio does |
|--------|------------------|
| Catalog | `schema.export()` — name, deprecated, table, projection, cost `1+joinCount` |
| Test | Name-only `namedQueries.execute` / `batch` (cap 32) / `namedMutations.execute`. Deprecation is a warning, not a failure. Mutations always run as **invoker** (no definer / `runAs`). |
| Author | Structured wizard (table, projection, AND where, joins ≤ 3, required limit cap). Identifier positions are dropdowns — parameters cannot name tables, columns, or operators. Persist via export → patch map → diff → apply. |
| Edit | Starts from the stored definition and writes back every member you do not change exactly as stored; saving without edits sends the stored definition unchanged. A member the wizard has no field for (`count`, `aggregates`, `groupBy`, `perKey`, `orderByChoices`, `freshness`, `batchParam`), or cannot show exactly (a where with `or` / `groups` / `ignoreCase` / `whenParamPresent`, a join's `where` or multi-column keys, a nested expression, more than one sort column, a parameter's `serverTime`), is listed under **Kept exactly as stored** with its JSON and is read-only there: change it in the schema file and apply it. (**BL-1470, 0.16.0**) |
| Parameter **required** | Ticked by default, as the server reads an omitted `required` as `true`; unticking writes `"required": false`. (**BL-1470, 0.16.0**) |
| Generate Types | Optional Args/Row types. Execute and subscribe use the schema name as a string. |

SQL-ish authoring (ADR 0040 D-24) is not in Studio. Full contract: [Named queries](named-queries.md).

---

## 6) Cluster Management

The **CLUSTER** section (**Nodes**, **Replication**, **AI Ops**) is shown on a node that is not standalone, to a credential that may administer ([What Studio Shows to Whom](#what-studio-shows-to-whom)). An operation acts on **the node Studio is connected to**, and runs when you press the button: there is no confirmation dialog.

### Cluster Operations

| Operation | Where | Server API |
|-----------|-------|------------|
| Add node, Remove node, Drain, Timing | (**Replication-Build-2, next train**) Removed: membership is static, a set is its configuration ([Replication](replication.md#membership-is-static)) | `POST /admin/cluster/join`, `DELETE /admin/cluster/leave`, `POST /admin/cluster/drain/{addr}` answer `404`; `PATCH /admin/cluster/config` `405` |
| Promote | **Replication → Operations**: **Promote this node** starts an election on this node (**Replication-Build-2, next train**: the page answers once the outcome is known, or shows the refusal in words) | `POST /admin/cluster/promote` |
| Promote by hand | (**Replication-Build-2, next train**) **Replication → Operations**: **Promote by hand…**, naming the member that is down — a set of two data members with no tie-breaker only | `POST /admin/cluster/promote` with `down` |
| Step down | **Replication → Operations**: **Step down this node** — the planned switchover, on the primary (**Replication-Build-2, next train**; it was *Trigger failover*) | `POST /admin/cluster/failover` |

### Cluster Topology Visualization

**Nodes** shows a **Topology** diagram with one card per member, the primary first and witnesses last (a witness has a dashed border):
- The role badge, the **This node** badge, and the member's address (**Replication-Build-2, next train**: the **Draining** badge is gone with drain; the tie-breaker is the card with the dashed border)
- **Lag**, from the member's per-database lag in `GET /admin/replication/status` (`members`), the largest of its databases in bytes, with a count of the databases whose lag is unknown. Studio no longer takes lag from the topology, which carries none
- **Hidden from reads** and **Not a read candidate**, from the topology

A member the server has no WAL position for, or no primary position to measure against, shows **Lag: unknown** (it showed `0 B`). The status needs `manage` on `server` and the topology does not: when the status cannot be read the cards stay and say **Lag: not available**, where the page said "No members in topology". There are no connection lines between the cards, and no healthy / lagging / disconnected state: a lag of 1 MiB or more is shown amber and 10 MiB or more red.

Below the diagram the **Cluster nodes** table lists each member's address, role, temperature profile, hidden, read candidate, drain state and an **Open** link. **Replication** adds the node's own **Status** (role, primary, whether it can accept writes, fencing token), **Replication placement** (read candidates and members), **Per-database lag** (WAL position, primary position, lag in bytes, this node's own) and **Coverage** (per-table replication subscriptions).

(**Replication-Build-2, next train**) No longer: the temperature profile, the drain state, the fencing token and **Coverage** are gone with the surfaces they showed. The **Cluster nodes** table lists each member's address, role, whether it is this node, hidden, read candidate and an **Open** link. **Replication** shows the node's **Status** (role, term, primary, whether it accepts writes, its lag, and on a primary the write-majority line), **Operations** (promote, promote by hand, step down: [Cluster Operations](#cluster-operations)), **Members** (address, node id, role, recovering, read candidate, hidden; and the read candidates), **Databases on this node** (WAL position, primary position, lag, applied position, the last epoch — term, start and writer — and whether its apply runs) and the **Replica set configuration**, read-only — `Aouda:ReplicaSet` is changed by restarting the members ([Replication](replication.md#what-a-member-reports)).

### Node Detail View

**Nodes → Open** on a member opens **Node details** for that address. It refreshes every 5 seconds:
- **Cluster member snapshot**: role, whether it is this node, read candidate, hidden (from the topology)
- **Runtime node info**: version, node id, uptime, process id, machine, OS, CPU count, working set and GC heap, and "Disk usage: N/A" (the connected node's disk and CPU are on **Settings → Server**, [Server Settings](#server-settings)). These come from `/admin/node`, so they are **the connected node's**, whichever member's page it is
- **WAL and lag snapshot**: this node's own per-database view, from `perDatabaseLag`, again the connected node's
- **Member lag**: the member's own per-database WAL position and lag from the status `members`, with "unknown" where the server has no primary position. "Unknown" also covers a member the server has not heard from; "Not available" means the status lists no such member or this account may not read it

---

## 7) Backup Management

The **Backups** page (`/admin/backups`) below is the planned Studio surface (**BL-332, next train**).
Released Studio (0.16.0) lists backups, triggers one, and restores an **exact** backup on one click, with no confirmation, from the
list or from its recovery timeline of backup points; it saves the schedule through `PATCH /admin/config` and has no point-in-time
restore, retention or prune. The server's own point-in-time restore is available over HTTP, both SDKs and `aouda backup restore`
([Backup and restore](backup.md)).

| Feature | UI |
|---------|-----|
| Trigger backup | Button; it starts the backup as a **job** (`POST /admin/backup/trigger` with `async: true`, answered `202` with a job id), so the call no longer waits for the run (**StudioControl S11**) |
| Backup progress | A panel follows the job (`GET /admin/backup/jobs/{id}`, every second, backing off to 10 s after failed polls and stopping after five in a row with **Check again**): the phase, databases done of total, files and bytes, when it started; then the outcome. A backup found running in the history (the page opened mid-run, or a scheduled run) is followed the same way. A job the server does not know (it forgets them on a restart, and a synchronous run has none) says so and points at the history. A job that fails shows the server's code and message |
| Run history | The last 50 finished runs, manual and scheduled, newest first (`GET /admin/backup/runs`): when it started, how it was started (manual or scheduled), state, how long it took, and the outcome (the set and its size, or the server's code and message). The history is kept over a restart; a run cut off by a crash or a kill leaves no line |
| Available backups | Table of backup **sets** (one set covers every database, the auth database first): id, state badge — `complete`, `incomplete` (a member failed; **not restorable**: "take a new backup") or `refused` (the reason, with any database name masked if it is key-shaped) — a `PITR base` / `no PITR` badge, the databases it holds, a **Restore** button (exact restore; disabled for an incomplete or refused set) and a **Detail** row |
| Set detail | Per database: the cut time (UTC), the redo-start position `R` and the WAL position `P`, the manifest and whether the database is a point-in-time base; members with no manifest and manifests the set record does not name are listed |
| Restore | Select backup → confirmation → progress indicator. The confirmation says: every database is replaced and restarted; anything committed after the backup is discarded; **users, roles and keys return to that time too — a key created after it stops working**; the page reloads its data. Nothing is sent until the box is ticked and **Restore** pressed |
| Point-in-time restore | A **base backup** (the default: the newest backup at or before the target, chosen by the server, or a specific one) and a **target time**, with its UTC equivalent shown; the page states the window — from the oldest backup that can be a base to now — and the server refuses a time its WAL archive cannot reach. A target before the chosen backup is refused before anything is sent. The same confirmation, saying "after the target". A restore lands on a commit boundary ([what a point-in-time restore returns](backup.md#4-what-a-point-in-time-restore-returns)) |
| Schedule | Cron expression (UTC), destination and incremental flag, saved with `PUT /admin/backup/schedule` — it keeps the retention policy. It shows the **next scheduled run** and the **last run** of the *saved* schedule (a cron typed but not saved changes neither), and the providers this server has, from `GET /admin/capabilities`, with a warning when the destination names `s3://`, `azure://` or `gcs://` and that provider is absent |
| Test destination | **Test destination** tests the destination as typed (saved or not; empty tests the one a backup would use) with `POST /admin/backup/destination:test`: it writes, reads and deletes a probe object and lists each step with its time. A failure names the step and the server's code and message and says the later steps were not run. No credential is shown or sent back |
| WAL archive status | Per database: the oldest unarchived segment, the unarchived log, the last archive success and error, and the state, from the `archive` part of `/health/detailed` and the `aouda.wal.archive_lag_bytes` metric. It says so when the server archives to no destination, or the value is not available (a database whose name looks like a key is masked and shows no metric) |
| Retention | Keep last N backups, keep N days, PITR window (whole days). **Save replaces the whole policy**; with none, "every backup is kept" — nothing is pruned by default. The newest restorable backup is always kept, and so is any backup the point-in-time window still needs |
| Prune | **Preview** first (nothing deleted): each backup's outcome and the rule that decided it, and per database the backups and blobs deleted and bytes reclaimed; then a confirmed **Prune**, which shows what the server *actually* deleted (it computes the plan again when it executes) |
| Restore onto a new server | Static help, no control: the server does not restore into another directory over HTTP. Start a fresh server with the same archive destination and restore the set from this page, or restore offline with `aouda backup restore <set id> --from <destination> --to <empty data dir>`. S3 credentials are the server's configuration and are never shown; see [Restore to a new host](restore-to-a-new-host.md) |
| Errors | Every backup error is shown with its code, its message and the server's `remedy` text; a **Retry** button for `409 BACKUP_IN_PROGRESS` and for a timed-out call that is safe to repeat |

Studio's AI tools and the MCP `aouda_backup_restore` tool restore an **exact** backup only; point-in-time restore, retention and prune are
operator acts and are not offered to an agent. After a restore Studio discards its data clients' consistency tokens: a token from before
the restore is ahead of the rewound node, and every read carrying it would answer `409 TOKEN_UNSATISFIED` until it is discarded.

---

## 8) Memory, Storage and Configuration

### Memory and Storage Console

**ADMIN → Memory & storage** (`/admin/storage`; **StudioControl S09**) is one table of every table you may read, for the selected database or, with `manage` on `server`, for **All databases**. It is shown to a credential that can read tables, not only to an operator. Each row carries what the server reports now (`GET /api/databases/{db}/tables:stats`, and `GET /api/server/memory` for the database limits):

| Group | Columns (the **Columns** menu chooses them; the choice is not kept) |
|---|---|
| Identity | Database (all-databases mode), table |
| Memory | Rows, memory, **% of DB limit**, hot, write buffer, cache |
| Storage | On disk (cold), hot and cold segments, last demoted |
| Policy | Temperature, intent, row cap, target, filter, retention, seal rows, seal bytes |

Click a column header to sort (a numeric column sorts largest first; a missing value sorts last either way); filter by name, database, temperature and a minimum memory (`64 MB`); a totals row sums what is shown and reads "≥ …" when some rows lack the value. A header per database shows its memory against its limit, the pressure level and the weight, and **Memory and options** opens the database's editor ([Database Memory and Options](#database-memory-and-options)). **Server memory budget** links to the server budget card on **Settings → Server**.

**What is listed and what is not.** A table you may not read on every row is not listed (the server leaves it out of `tables:stats`), and a database whose `tables:stats` is refused shows only the tables the server memory answer names, with memory only and every other column "n/a" and the reason on hover. "n/a" means the server's answers did not carry that value for you; "—" means the table has no such setting. Studio never shows a missing number as `0`: a percentage needs both the table's memory and the database's limit, and without the memory answer the limits and pressure read "not available". Memory leaves out the database-wide consumers (key index, bloom filters, dictionaries). The page is read when it opens and on **Refresh**, with the server's reading time shown, and is not polled.

**Change many tables.** Tick rows, then **Change policy**, **Flush** or **Demote**. Studio applies the change table by table, three at a time, over the same per-table routes as the [Storage and Memory tab](#storage-and-memory-tab) (there is no bulk route), and shows each table's own result: succeeded, failed with the server's code and message, or not sent. The headline says "Done" only when every table succeeded; nothing is rolled back; **Cancel the rest** stops sending but does not undo a table already asked; failed or unsent tables can be asked again. In **Change policy** every field starts at "leave unchanged", and a field is cleared with its own **Remove** button. **Promote all cold** is not offered for a selection (it would load every cold segment of every selected table into memory). A selected row hidden by the filter is named in the bar and not included.

### Database Memory and Options

**ADMIN → Databases** and **Settings → Database** (**StudioControl S10**) show a database's memory as **used against its limit** (its own cap when set, otherwise the server's governed ceiling, labelled so; "no limit reported" when neither), with the server's pressure level, what is charged by consumer (hot segments, page cache, bloom filters and the rest, as the server itemises them), what admission has reserved, the memory weight and the largest tables. It is read on open and on **Refresh**. The database list's **Memory and options** menu item opens the same panel and editor.

The options editor changes the database's **memory share cap** (`maxMemoryShareBytes`; MB or GB, empty removes it) and **memory weight** (`memoryWeight`, above 0 and at most 1 000 000) with `PATCH /api/databases/{db}`, which needs `manage` on `server` ([HTTP API](../reference/http-api.md#patch-apidatabasesdb)). The answer says per member whether the change is **in force now**, **waits until the database opens again** or **was unchanged**, and Studio shows that. A database the declaration file owns refuses a member the file sets, naming the field (`409 DECLARED_IN_CONFIGURATION`). The default temperature is shown read-only: the server does not yet take it on a patch. **Quarantine** and **Unquarantine** (the row menu, with a confirmation) take a database out of service or back; salvage past a damaged log frame is offered only after an unquarantine was refused, behind a warning that the skipped frame's writes are lost. **Inspect** shows what the server reports about the database, including its quarantine. A refused call shows the server's message, code and remedy.

### Server Settings

**Settings → Server** (`/settings/server`) reads the connected server's configuration; the cards below act on it. Each action shows success only after the server answered.

- **Memory Budget Editor**: the total memory budget, the hot-segment cap and the page-cache cap, in bytes, sent with `PATCH /admin/config` and applied without a restart. The server's own sentence is shown when it refuses. The page shows the server's reading of its governed ceiling and a pending resize; there is no slider.
- **Log levels** (**StudioControl S14**): the level the server logs at now and **where it comes from** (the startup configuration or a runtime setting), the rules in force, and per-category levels (a logger-name prefix, one `*` allowed, compared without case). A change applies at once and survives a restart. Only what you changed is sent; a level equal to the one in force is never sent (it would turn a startup level into a runtime one that replaces the startup rules). **Use the startup levels** removes the runtime level and **Remove all category levels** removes the categories; they are separate because the server treats them separately. Setting a level replaces every level the server started with, including its per-category ones. A server that does not say where its level comes from gets a note and no category editor. See [Defaults reference](defaults-reference.md).
- **Node resources**: the data volume's disk (total, free, used by data), the data directory with when it was measured, the process's CPU over its sampling window and its working set, from `GET /admin/node` (read every 10 s). A value the server did not send reads "not available from this server".
- **Configuration fields**: every field the server's config schema lists as **runtime** (it applies at once) or **restart-only** (it is read when the server starts), with its value now and where to change it (the server's `Aouda:*` configuration, `appsettings.json` or an environment variable, or the declaration file where it declares the setting). The full runtime configuration is also shown read-only. Studio edits only the memory budget and the log levels.
- **Checkpoint a database**: flushes every table of the chosen database and writes a checkpoint so the next open replays the write-ahead log from a later point (`POST /api/databases/{db}/checkpoint`, at most 30 s, needs `manage` on the database; a read-only replica refuses it). The server's redo-start answer is shown. The log below the checkpoint is removed by retention after the next flush, not by this call.
- **Graceful shutdown**: a confirmed request to stop the server (`POST /api/server/shutdown`, which the server accepts from its own machine only).

### Cluster Configuration

**Replication → Cluster configuration** (a cluster node): the replica set name and this node are shown read-only; the heartbeat interval and the election timeout are editable ([Cluster Operations](#cluster-operations)).

### Replication Settings

The only replication setting Studio edits is the cluster timing above. It has no read-preference or replication-mode defaults to set.

---

## 9) Hub Integration

{: .note }
Studio's Hub mode (**Hub-1, next train**) is built and not released. It works with Aouda Hub as [Cloud and Hub §6](cloud-hub.md#aouda-hub)
describes it: Hub keeps your organisations and the list of your servers and signs a short-lived identity token; each server decides who comes
in. Studio never sends Hub a customer's data, and Hub never holds a key or a password of a server.

### Two Operating Modes

The mode is decided when Studio is **built**: `next build` inlines `NEXT_PUBLIC_HUB_URL`, and nothing reads it at run time. A Studio
image or deployment is one mode or the other.

| Mode | How it is built | Behavior |
|------|----------------|----------|
| Direct | `NEXT_PUBLIC_HUB_URL` empty (the default, and the published image) | One server, connected with the Connect dialog or a default server; no Hub involved |
| Hub | `NEXT_PUBLIC_HUB_URL` set to Hub's origin | Sign in to Hub (with a second factor), pick an organisation, open any server it has registered |

A Docker build takes it as an argument: `docker build --build-arg NEXT_PUBLIC_HUB_URL=https://hub.example.com -t aouda-studio:hub .`
Hub's origin is both Hub's API and, under `/api/databases/hub/auth/…`, Hub's server's sign-in routes ([Cloud and Hub §6.4](cloud-hub.md#64-hosting-hub)).

### Environment Variables

Studio uses two categories of environment variables:

**Build-time variables** (`NEXT_PUBLIC_*`) — baked into the JavaScript bundle at `next build`. Must be set before building the Docker image or running `npm run build`.

| Variable | Purpose | Default |
|----------|---------|---------|
| `NEXT_PUBLIC_AOUDA_URL` | Default server URL (fallback when `AOUDA_STUDIO_DEFAULT_SERVER` is not set at runtime) | `http://localhost:5000` |
| `NEXT_PUBLIC_HUB_URL` | Hub's origin; when non-empty, this build is the Hub mode | `""` (direct mode) |

**Runtime variables** — read by the Next.js server process at startup. Can be set on the Docker container without rebuilding the image.

| Variable | Purpose | Default |
|----------|---------|---------|
| `AOUDA_STUDIO_DEFAULT_SERVER` | Default Aouda server URL (takes precedence over `NEXT_PUBLIC_AOUDA_URL`) | — |
| `AOUDA_STUDIO_THEME` | UI theme: `system`, `light`, or `dark` | `system` |
| `AOUDA_STUDIO_CONFIG_PATH` | Path to `aouda-studio.config.json` | `./aouda-studio.config.json` |

**Resolution order** for `defaultServer` (direct mode):
1. `AOUDA_STUDIO_DEFAULT_SERVER` (runtime env)
2. `defaultServer` field in `aouda-studio.config.json`
3. `NEXT_PUBLIC_AOUDA_URL` (build-time env)
4. Hard-coded default: `http://localhost:5000`

### Signing in to Hub

`/login` is the whole flow: sign up, sign in, answer the second factor, enrol one, reset a password. Studio calls **Hub's server** for all
of it, directly, so Hub's backend never handles a password.

- **Every Hub user has a second factor.** A new account goes straight to enrolment: Studio shows the authenticator's setup URI and secret as
  text, asks for the first code, and verifies it. It then ends the account's other sessions, because a session made before the factor existed
  would otherwise keep passing Hub's gate. The recovery codes the enrolment returns are shown once, then: keep them. A sign-in of an account
  that has a factor asks for the code, or one of the recovery codes. Removing the last factor warns first and
  sends you back to enrolment; until you enrol, Hub answers `HUB_MFA_REQUIRED`.
- **Where the tokens live.** Hub's access token is in memory only. Hub's refresh token is in `sessionStorage` of the tab (it survives a reload,
  not a closed tab) and never in `localStorage`. A reload signs in again from it; no server is open after a reload until you choose it again, which is a new
  mint and exchange.
- **Signing out** of Hub, or Hub answering `HUB_MFA_REQUIRED`, closes every open customer session in the tab. "Sign out everywhere" ends all of
  the account's Hub sessions.

### The Hub Console

`/hub` (and the organisation selector of the top bar, which lists every organisation you belong to):

- **Organisations**: create one (you are its owner); accept an invitation by its code.
- **Members**: roles, removal, leaving. **Invitations**: create one for a role (its code is shown once, with a copy button), list, revoke.
- **Registry**: register a server with its address (and, if it has one, its data-plane address), edit its name, description and tags, delete it.
  The address and the audience are shown read-only, with the reason: they are fixed for the registration's life.
- **Trust lines**: under each registration, exactly as Hub returns them: the issuer, the audience, the organisation, your own subject, and the
  two lines to paste into the server's declaration, a **named trust** (for you, and the only way to administer the server) and
  **organisation sign-in** (every member, data access only), each with a copy button, when to use which, and the break-glass advice. What
  they mean is [Cloud and Hub §6.3](cloud-hub.md#63-letting-hubs-users-into-your-server).
- **Account**: your e-mail address and your **subject** (the principal id a server's trust names), Sign out and Sign out everywhere. **Second factors**: list and remove.

A control your role may not use is hidden (the role table is in [Cloud and Hub §6.2](cloud-hub.md#62-using-hub)); Hub decides every action
regardless, and a Hub role never decides anything on a customer's server.

### Opening a Server

Choosing a server in the switcher does three things, and only the first involves Hub:

1. **Mint.** Studio asks Hub for an identity token for that registration (`POST …/servers/{id}/identity-token`).
2. **Check.** Studio compares the address Hub returned with the registration's. If they differ, it refuses and sends the token nowhere.
3. **Exchange.** Studio sends the token **to that server only**, at `POST /api/auth/oidc/token`, and drops it. The answer is a session of a
   principal of *that server*. Studio keeps it in memory, never in `localStorage`, `sessionStorage`, a cookie or on `window`, and every call after
   this is browser-direct to the server.

About a minute before the session ends Studio repeats the mint and the exchange and swaps the session. There is one exchange per server per tab,
however many calls and subscriptions share it, and an open subscription is re-opened on the new session. A call answered
`401 AUTH_CREDENTIAL_EXPIRED` renews once. A renewal that fails is reported and not retried (a `429` excepted: it is tried again after its
`Retry-After`); the session ends at its own expiry.

**When it does not open**, Studio says why in these terms:

| Studio says | What it means | What to do |
|---|---|---|
| This server does not trust Hub yet | the server has no trust of Hub's issuer | add the trust line shown on the registration to the server and reload it |
| Its trust pins another audience, organisation, `aal` or user | a trust exists but does not match this token | compare it with the registration's trust line (an audience is per registration) |
| The principal for you is disabled, or more than one matches | the server's principal for your subject is off, or two trusts match | ask the server's operator |
| The server cannot read Hub's signing keys | it cannot fetch Hub's discovery document and key set | let it reach Hub's issuer over HTTPS, or give it Hub's key set as a declared `jwks.file` |
| The server's clock and this computer's disagree | a session would end before Studio could renew it, or the token reads as expired or not yet valid | fix the clock on the server (or here) |
| The server cannot be reached, or does not allow Studio's origin | a network error or a CORS refusal | add Studio's origin to the server's `Aouda:StudioOrigin` or `Aouda:CorsOrigins` |
| The server is limiting sign-ins from this address | the server limits sign-in and exchange to 20 a minute per client address | Studio waits the `Retry-After` it is given (30 seconds if none); many people behind one address share that budget |
| A Hub message (not a member, second factor, rate limit…) | Hub refused the mint | the code's meaning is in [Cloud and Hub §6.5](cloud-hub.md#65-reference) |

### Server Switcher

Top bar component that:
1. Shows the current server and the selected organisation
2. In Hub mode: a dropdown with the organisation selector and the organisation's registered servers
3. Opens the chosen server as above
4. Shows what Hub or the server answered when it could not

The dashboard's per-server health card calls each registered server's `/health` **from the browser**, with no credential; Hub is not involved.

---

## 10) Hosted Studio at `studio.aouda.com`

`https://studio.aouda.com` is the publicly-hosted deployment of Aouda Studio on Vercel. It requires no installation — open it in Chrome or Edge and connect to any Aouda server running anywhere.

### 10.1 Connect-to-Server Dialog

The first time you visit `studio.aouda.com`, a **Connect to Server** dialog opens automatically. Enter the URL of your Aouda server and a key of a `_serverauth` principal.

| Field | Description |
|-------|-------------|
| Server URL | Full URL of the Aouda server, e.g. `http://localhost:5000` or `https://my-server.example.com` |
| Key | A key (`aouda_...`) of a principal of the server auth database. Leave it blank only for a server in setup mode (Studio then says the server has no administrator yet); otherwise the server asks for a credential and the dialog stays open. See [Connecting with a Key](#connecting-with-a-key) |
| Remember key | Checked by default — persists the URL and key in browser `localStorage` |

Once connected, the server URL appears in the top navigation bar. Click it at any time to open the Connect dialog again and switch to a different server.

The chosen server URL and key survive page reloads (stored in `localStorage`). They can be cleared by opening the dialog and connecting with no values, or by clearing browser storage.

**Always use the admin listener URL.** A data-plane listener returns 404 for `GET /api/databases` and `/_studio/config`. Studio treats that 404 as "this is a data-plane URL" — connect to the admin port instead. See [Direct client access](direct-client-access.md#studio-and-hub).

### 10.2 Server URL Resolution Priority

When Studio initializes, the server URL is resolved in this order:

1. `localStorage` (set by the Connect dialog — highest priority)
2. `window.__AOUDA_STUDIO_CONFIG__.defaultServer` (runtime config from `/_studio/config`)
3. `NEXT_PUBLIC_AOUDA_URL` build-time env var
4. Hard-coded fallback: `http://localhost:5000`

This means the Connect dialog always overrides any build-time or runtime default.

### 10.3 Browser Compatibility for `localhost` Access

When using `studio.aouda.com` (HTTPS) to connect to `http://localhost:5000` (HTTP), browsers have different mixed-content policies:

| Browser | Works? | Notes |
|---------|--------|-------|
| **Chrome / Edge** | ✅ Yes | Special localhost exception for mixed content — works out of the box |
| **Firefox** | ❌ No (default) | Blocks HTTP requests from HTTPS pages; toggle `security.mixed_content.block_active_content` to override |
| **Safari** | ❌ No | Same block as Firefox |

**Recommendation:** Use Chrome or Edge for local development with `studio.aouda.com`. For Firefox/Safari localhost support, see P35+ Embedded Studio (served from the same origin, no mixed-content issue).

### 10.4 Security Model for Remote Server Access

When exposing an Aouda server over the network (to reach it from `studio.aouda.com`), use a layered approach:

**Layer 1 — Network: IP Allowlisting (recommended first line of defence)**

Restrict which IPs can reach the Aouda port. Since `studio.aouda.com` sends requests *from your browser* (not from Vercel), the source IP is your own home/office IP — the same one you would allowlist for SSH or PostgreSQL.

```bash
# Linux (ufw)
ufw allow from <your-ip> to any port 5000

# Windows Defender Firewall — inbound rule, port 5000, source = your IP
# Cloud — AWS Security Group / Azure NSG / GCP Firewall: source = your IP
```

**Layer 2 — Transport: TLS via Reverse Proxy**

Aouda.Server speaks plain HTTP. For remote access, put it behind a TLS-terminating reverse proxy:

- **Caddy** (simplest — automatic Let's Encrypt): `reverse_proxy localhost:5000`
- **nginx / Traefik**: standard proxy configs

Aouda does not manage TLS certificates. The reverse proxy is the TLS boundary.

Then set `Aouda:ForwardedHeaders` so Aouda trusts that proxy. Until you do, per-IP rate limits, lockout attribution, and `_audit_log` client IPs are the proxy's address. Worked nginx and cloud-LB examples: [Behind a reverse proxy](../deployment/reverse-proxy.md).

**Layer 3 — Application: a credential on every call**

Every admin-listener endpoint needs a credential. Use a key (`aouda_...`) with the Connect dialog, of a principal that holds only the statements its user needs; `admin` is the role of an operator.

**Layer 4 — Optional: VPN / Zero-Trust**

For high-security environments, expose Aouda only inside a VPN (Tailscale, WireGuard, etc.) — `studio.aouda.com` works identically through a VPN tunnel.

### 10.5 CORS Configuration

Aouda.Server must allow `https://studio.aouda.com` as a browser origin. The defaults already include it:

| Config state | Allowed browser origins |
|---|---|
| Nothing set (defaults) | `https://hub.aouda.com`, `https://studio.aouda.com`, plus optional `AOUDA_STUDIO_ORIGIN` |
| `AOUDA_CORS_ORIGINS` set | **Only** the comma-separated list — defaults NOT merged in |
| `AOUDA_STUDIO_ORIGIN` set (no `CorsOrigins`) | Defaults **plus** the custom origin appended |

**Important pitfall:** If you set `AOUDA_CORS_ORIGINS` and omit `https://studio.aouda.com`, browsers at `studio.aouda.com` cannot call your server (CORS preflight fails).

```bash
# Correct: include all origins you need
AOUDA_CORS_ORIGINS=https://studio.aouda.com,https://hub.aouda.com,http://localhost:3000

# Alternative: add one extra origin without replacing defaults
AOUDA_STUDIO_ORIGIN=http://localhost:3000
```

For local development with a custom Studio port, use `AOUDA_STUDIO_ORIGIN` to keep `studio.aouda.com` in the defaults while adding localhost.

### 10.6 `GET /_studio/config` Endpoint

A public (no auth required) endpoint returns static bootstrap metadata:

```json
{ "serverUrl": "/", "theme": "system" }
```

This is used by the future embedded Studio (P35+) to configure itself when served from the same origin as the server. In P34 it establishes the routing and public-route plumbing. It is always safe to expose; it reveals no data or configuration beyond the JSON above.

---

## 11) Deployment

### Docker

```bash
docker login ghcr.io        # the image is private, like the server's: a token with read:packages
docker run -p 3000:3000 \
  -e AOUDA_STUDIO_DEFAULT_SERVER=http://aouda:5000 \
  ghcr.io/aoudadb/aouda-studio:<version>
```

The image is **`ghcr.io/aoudadb/aouda-studio`** (`aouda/studio`, the name older pages carried, was never published), `linux/amd64`. Studio and the server move together (the protocol version): run the Studio image of the server's release.

Fully self-contained: no external CDN, font, or icon dependencies. Works air-gapped.

### Studio's CI (**next train**)

Studio's own tests run against mocks. A **real-server smoke test** also exists (`npm run test:smoke` in `aouda-studio`): it runs Studio's own hooks and library, with the real `@aouda/client`, against a server (`AOUDA_SMOKE_URL`, `AOUDA_SMOKE_KEY`) through connect, browse (a formula table and a table with a retention), query (a formula cell, an exact `Int64` key, `explain` naming a division by zero) and listing backups. It fails, never skips, when there is no server, and `npm run test` never includes it. The workflow that runs it on every pull request, from the server's release archive, is prepared for the maintainer to publish; it is a check on Studio's source, not something you deploy.

### Docker Compose

Included in Aouda server's `docker-compose.yml` and `docker-compose.cluster.yml`.

### Kubernetes Helm

Enable in Helm chart: `studio.enabled=true`. Auto-configured to connect to the Aouda headless service.

### Vercel (studio.aouda.com)

The `aouda-studio` repository is configured for Vercel deployment:

- `vercel.json` configures the install command to resolve `@aouda/client` from npm (not from the local `file:` path used in development).
- `NEXT_STANDALONE_OUTPUT` is not set on Vercel (uses Vercel's Next.js runtime instead of standalone Docker output).
- No `NEXT_PUBLIC_AOUDA_URL` is set on Vercel — users connect at runtime via the Connect dialog.

Environment variables for the Vercel project:

| Variable | Required | Description |
|----------|----------|-------------|
| `AOUDA_CLIENT_PACKAGE` | Optional | npm version of `@aouda/client` to use (default: `latest`) |
| `NEXT_PUBLIC_HUB_URL` | No | Leave empty for direct mode at `studio.aouda.com` |

Manual ops required once per deployment: create the Vercel project, attach the `studio.aouda.com` custom domain, and set `AOUDA_CLIENT_PACKAGE` if pinning a version.

### Local Config File

`aouda-studio.config.json` sets the default server and the theme (the runtime variables of [§9](#environment-variables) win over it):
```json
{
  "defaultServer": "http://localhost:5000",
  "theme": "system"
}
```

---

## 12) Aouda.Setup Installer

`Aouda.Setup` is a .NET 10 console app, published as a single file, that offers an interactive
alternative to the install scripts.

> ⚠️ **It is not self-contained and it is not zero-dependency.** Like every Aouda artefact it is
> **framework-dependent**: the **.NET 10 ASP.NET Core runtime must already be installed** (**BL-739, 0.2.0**; .NET 8 for 0.1.40 and earlier) on the
> machine. Without it the process fails in the .NET host loader before any Aouda code runs, so
> there is no Aouda error message to read. Install it first:
> `apt-get install aspnetcore-runtime-10.0`, `winget install Microsoft.DotNet.AspNetCore.10`, or
> <https://dotnet.microsoft.com/download/dotnet/10.0>.

> ⚠️ **The unit file it writes is not the one `aouda service install` writes.** It predates that
> command and carries neither the resource limits nor the hardening — no `MemoryMax`, no
> `LimitNOFILE`, `Type=simple` rather than `Type=notify`. For a production Linux host, prefer
> [`aouda service install`](../deployment/linux.md#install), which is the tested path.

### When to Use Aouda.Setup vs. Install Scripts

| Scenario | Use |
|----------|-----|
| First-time install by a developer or end user, on a workstation | `Aouda.Setup` |
| **A production server, on either platform** | **`aouda service install`** — [Linux](../deployment/linux.md), [Windows](../deployment/windows.md) |
| CI/CD automation, scripted deploy pipelines | `scripts/install-aouda.ps1` / `install-aouda.sh`, which preflight the runtime and then call `aouda service install` |
| Container / Kubernetes deployment | [Docker](../deployment/docker.md) / Helm — no installer needed |

### Interactive Prompt Sequence

Double-click `Aouda.Setup.exe` (Windows) or run `sudo ./Aouda.Setup` (Linux — the binary keeps its name on both platforms). The app walks you through five prompts with sensible defaults:

```
Welcome to Aouda Setup
======================
Install mode:
  [1] Windows Service / systemd (recommended — starts automatically with OS)
  [2] Manual / on-demand (run with: Aouda.Server start)
> 1

Port [5433]:
>

Install directory [C:\Program Files\Aouda]:
>

Data directory [C:\ProgramData\Aouda\data]:
>

Admin email:
> admin@example.com

Admin password (input hidden):
>
```

Press Enter to accept defaults. The setup app then:
1. Copies binaries to the install directory (skips any `appsettings*.json` in the release zip)
2. Registers and starts the Windows Service (or systemd unit) with `--data-path` and `--port` on the command line
3. Creates the first admin through the running server, and mints its key
4. Creates Start Menu shortcut (Windows) or `.desktop` shortcut (Linux)
5. Prints the completion banner

No `appsettings.json` is created. End users do not need to know about ASP.NET configuration files. See [Server configuration](server-configuration.md).

### Completion Banner

```
=============================================
Aouda is running!

Server URL : http://localhost:5433
Studio     : http://localhost:5433  (future embedded mode)
Cloud      : https://studio.aouda.com → connect to http://localhost:5433
Key        : aouda_...

Recommended browser for localhost: Chrome or Edge
Store the key in a secret manager now: this is the only time it is shown.
=============================================
```

The key is a stored key of the admin it created. Copy it to a secret manager immediately — it is not stored anywhere after the banner is dismissed.

### Service Registration Details

**Windows (Windows Service via `sc.exe`):**
- Service name: `Aouda`
- Start type: automatic
- Binary path: `"C:\Program Files\Aouda\Aouda.Server.exe" --data-path "C:\ProgramData\Aouda\data" --port 5433`
- If the service already exists, `sc.exe config` updates the binary path before starting

**Linux (systemd):**
- Unit file: `/etc/systemd/system/aouda.service`
- `WorkingDirectory`: install directory
- `ExecStart`: `/opt/aouda/Aouda.Server --data-path /var/lib/aouda --port 5433`
- `User=aouda`, `Group=aouda`
- Data/log directories created with correct ownership (`chown -R aouda:aouda`)
- `systemctl daemon-reload && systemctl enable aouda && systemctl restart aouda`

Requires elevation: run as Administrator on Windows, `sudo` on Linux.

### Shortcut Details

| Platform | Shortcut location | Target URL |
|----------|-------------------|------------|
| Windows | `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Aouda Studio.url` | `http://localhost:<port>` |
| Linux | `~/.local/share/applications/aouda.desktop` | `xdg-open http://localhost:<port>` |

The shortcut points to the **local server URL** (not `studio.aouda.com`). In direct-mode Docker or future embedded Studio, the same URL serves Studio. For the hosted Studio, visit `studio.aouda.com` and use the Connect dialog.

### Manual / On-Demand Install Mode

If you select mode `[2]` (manual), `Aouda.Setup` skips service registration and instead prints how to start the server manually:

```
Aouda installed (manual / on-demand mode).

To start the server:
  Windows: "C:\Program Files\Aouda\Aouda.Server.exe" --data-path "C:\ProgramData\Aouda\data" --port 5433
  Linux:   /opt/aouda/Aouda.Server --data-path /var/lib/aouda --port 5433

Server URL : http://localhost:5433  (once running)
Cloud      : https://studio.aouda.com → connect to http://localhost:5433
```

### Admin Bootstrap Logic

`Aouda.Setup` bootstraps the admin account using this sequence:

1. Waits for `GET /health` to return 200 (up to 30 retries × 2 seconds = 60 seconds). That only proves the process is alive; wait for `GET /ready` (and `GET /api/databases/{name}` `state=Active`) before schema apply.
2. Calls `POST /api/auth/setup` with email + password. If the server returns 403 `ALREADY_CONFIGURED` (admin already exists), falls back to `POST /api/auth/signin`.
3. Uses the returned token to call `POST /api/auth/_serverauth/principals/{email}/keys` and obtain a stored key, shown once.

In manual mode no server is running yet, so it creates no admin and prints the commands instead: start the server, then `aouda init`.

### Existing Install Scripts (Preserved)

`scripts/install-aouda.ps1` (Windows) and `scripts/install-aouda.sh` (Linux) are unchanged. They remain the preferred tool for CI/CD pipelines and scripted deployments where non-interactive, parameter-driven installs are needed.

---

## 13) Admin Features

### Log Viewer

**ADMIN → Logs** (`/admin/logs`) reads the recent in-memory log of the node Studio is connected to (`GET /admin/node/logs`). What the server logs is set on **Settings → Server** ([Server Settings](#server-settings)):

- **Level** is a minimum: All levels, Trace, Debug, Information, Warning, Error or Critical.
- **Contains** is a text filter. The table shows up to 300 entries: UTC timestamp, level, category and message.
- **Refresh** reads again, and the **Auto** box reads again every 5 seconds. Studio polls; it does not use the server's SSE log stream (`GET /admin/node/logs/stream`).

### Slow Query Log

**ADMIN → Slow queries** is headed "Slow query log lines": **the server keeps no slow-query log**. The page is the same node log filtered by a message text (default `slow`) and a minimum level, so it lists only log lines that contain that word and cannot show a slow query that logged none. The server logs no query durations of its own, so an empty list is not evidence that no query was slow. Widen the filters if it is empty.

### Alert Configuration

**ADMIN → Alerts** evaluates three rules **in the browser**; the server evaluates no alert and sends none, and nothing fires while Studio is closed. The rules read the server's memory and replication answers and a `/health` ping every 30 seconds: *Memory pressure* (a threshold in % of the server's maximum), *Replication lag* (a maximum in bytes; not on a standalone server) and *Server unreachable* (the browser's `/health` request failed). The rules and the history (kind, severity, message, time) are kept in the browser's `localStorage`, so they run only while Studio is open and are not shared between browsers. **Clear history** empties the list.

### Connection Monitor

**ADMIN → Connections** shows the server URL and the auth scope Studio uses ("Server auth (global)"), the live sessions of the server auth database (`GET /api/auth/admin/sessions`, paged by 20; **Revoke this session** and **Revoke all for this user** from the row's menu), and a metrics summary: active connections, materialized queries, queries per second.

### Multi-Server Dashboard

In Hub mode: a health card per server the selected organisation has registered; Studio's browser reads each server's `/health` ([§9](#server-switcher)).

### What Studio Shows to Whom

Studio reads `GET /api/auth/whoami` for the connected credential and uses its statements as a **hint for which pages to show**. It allows and denies nothing: every call goes to the server, and a control the server refuses shows the server's message, its code and its `remedy`. Until `whoami` has answered, the entries below stay hidden.

| The credential holds | Studio shows |
|---|---|
| anything | The data, schema and query pages, **Dashboard** and **Monitoring** (the **Full** profile) |
| `manage` on `server` or on a database | In addition: the operational pages (**Backups**, **Databases**, **Logs**, **Alerts**, **Slow queries**, **Connections**, **Streaming**, **Bulk Load**), the **SETTINGS** section (**Server** with the log levels and checkpoint, **Database**), the write controls on **Materialized**, **Named Artifacts** and **Migrations**, and **CLUSTER** on a node that is not standalone |
| `manage` on `server` | In addition: **Settings → Access** and **Settings → Declaration** |

The profile switcher (**Full** or **Data Owner**) is a preference of the browser, not a permission: **Data Owner** shows only Tables, pinned tables and saved views.

### Connecting with a Key

The Connect dialog (the first-run dialog, or the server URL in the top bar) takes the **Server URL** and, optionally, a key (`aouda_<id>_<secret>`) of a `_serverauth` principal. **Remember key on this browser** is on by default. Studio asks the admin listener first, with no credential (`GET /api/databases`), and shows what the answer means:

| The server answers | Studio shows |
|---|---|
| `401` or `403` | The Connect dialog stays open: a credential is needed |
| `404` | That URL is the data-plane listener; connect to the admin one |
| `503 SETUP_REQUIRED` | **This server has no administrator yet.** The first administrator is made on the server's machine (`aouda init`, `aouda start --dev-admin`, or a declared `_serverauth` principal holding `manage` on `server`), never from a web page. Studio checks again for ten minutes, or on **Check again** |
| `503 SERVER_STARTING` | "The server is starting up", and tries again after the server's `Retry-After` |
| `200` | A message that this server is of another release than this Studio |

A key is then proved with `GET /api/auth/whoami`; a refusal is shown as the server wrote it, with its `remedy`. Studio holds **one** credential, a key or a session, stored with its kind; it never works the kind out from the text. A saved credential the server refuses is dropped and the dialog asks again. The connection card on **Settings → Access** takes a key too (**Connect**, **Disconnect**) and shows "Connected as `<authDatabase>/<name>`".

### Materialized Queries Browser

- **Materialized** (under DATA, for the Full profile) lists the queries of the current database: name, source table, type, a state badge (Ready, Building, Rebuilding, Error, …), a **Behind** pill when the result is not current, **Freshness** and the row count. **Ready** still means readable.
- A query that is behind reads "Behind for 1 min 30 s" (the server's `currentLagMs`), and its detail page and **Definition** sheet give the full `staleReason` as text. A current query shows "Updated <time>" and no lag. (**Studio BL-MQ-01, BL-MQ-02, next train**)
- The detail page shows the query's result in a read-only grid, with **Definition** and **Refresh**.
- With a credential that may administer (the second row above): **Create** (a dialog: name, source table, pattern type and its filter, group-by and order-by columns) and **Drop**. On a database whose schema the declaration file owns, both are disabled and badged ([Declaration](#declaration)).

This page talks to the **runtime** MQ HTTP API. Schema-file desired state is a different axis: a **present** `materializedQueries` map on apply (including `{}`) drops live MQs that are not listed. See §5.5 Schema Diff View and [Schema CI/CD](schema-cicd.md).

### Access

**Settings → Access** (`/settings/access`; **BL-1464, 0.16.0**) is the page for the principals, roles, sign-up, credentials and sessions of one auth database at a time. Its menu entry shows for a credential that holds `manage` on `server`; the page itself is the server's to refuse. See [Principals](../auth/principals.md), [Credentials](../auth/credentials.md) and [Declared access](declared-access.md) for the model.

- **Auth database.** *Server* is `_serverauth`; one more button per application auth database (a database of kind `application`). With none, the page says so: choose *Create `auth` and link* when you create a database, or declare one. The auth database and the tab are in the address: `/settings/access?authDatabase=<name>&tab=<id>`.
- **Tabs.** *Who am I*, *Principals*, *Roles*, *Sign-up* (application auth databases only, `_serverauth` takes no signup), *Sessions* and *Audit log* (both *Server* only; **BL-1986, next train**), and *OIDC discovery*. Below, `…` is `/api/auth/{authDatabase}`.

| Tab | Shows, and lets an operator | Server routes | The principal needs `manage` on |
|---|---|---|---|
| *Who am I* | [`whoami`](../auth/whoami.md) of the connection's own credential: the principal (id, source, disabled), the credential (type, id, source, version, root, created, expires, parent, a limited key's statements, a session's `signedInWith`, `aal`, issuer and subject), the listener, the `permissionVersion`, the roles, attributes and every statement with where it came from. A **Policy database** field filters the policy to one database. **Create a limited key** (below) | `GET /api/auth/whoami[?database=]`, `POST /api/auth/keys` | nothing: any credential may ask who it is, and may limit itself |
| *Principals* | The list, searched by name and filtered by source (all, declared, runtime, signup, builtin). **Create principal** (a slug or an email; a password only for an email; description, roles and attributes; statements, added with the editor a principal's page has, and **Create** waits for a valid `where`; **BL-1988, next train**: the form's *Add statement* used to add a statement it did not show). For one principal: save its name (a rename keeps the id), description, roles, statements and attributes; **Disable** / **Enable**; **Delete** (type the name; its credentials and sessions end). `anonymous` takes statements and attributes only, and Studio says that what is granted there is public | `…/principals`, `…/principals/{name}` | `<auth>/principal/*` for the list and a create; the principal for the rest. A write must also cover every statement it grants |
| *Roles* | The roles, built-ins (`admin`, `writer`, `reader`) read-only; **Create role**; a role's description and statements, who holds it and how many principals it reaches; **Delete** names its holders | `…/roles`, `…/roles/{name}` | `<auth>/role/*`, or the role |
| *Sign-up* | **enabled**, the roles and the statements a signed-up principal gets, **Save sign-up**. It warns that people who sign up can do nothing until you grant them something | `…/signup` | `<auth>` |
| *Sessions* (*Server* only) | The sessions of the server auth database (user, device, IP, created, expires); **Revoke this session**, **Revoke all for this user** | `/api/auth/admin/sessions` | the server auth database and its principals |
| *Audit log* (*Server* only) | The audit rows, filtered by user id, action, and a from / to date | `/api/auth/admin/audit-log` | the server auth database and its principals |
| *OIDC discovery* | The OIDC discovery URL and the JWKS URL of the auth database, each with **Copy** | none (the URLs are built) | nothing |

**Credentials of a principal.** The principal's page lists each credential by id and kind (a stored key, a limited key, a derived key, an OIDC trust, whether a password is set), with its name, source, who made it, when it expires and its parent. A secret is never listed.

- **Mint key** (name and expiry are optional; no expiry is the default). The key is shown **once**, in a box that is not an input, with **Copy**; closing without copying asks first, and the box clears itself after ten minutes or when the connection changes. The server keeps only a hash.
- **Add trust** (an OIDC trust): issuer (`https://…`), audience, subject and optional claims; a workload exchanges its issuer's token at `POST /api/auth/oidc/token`. An issuer the server cannot reach by discovery needs `jwks`, which exists only in the declaration.
- **Revoke** a stored or limited key, and **Delete** one (an OIDC trust is **Remove**): the sessions and sockets holding it end at once, or, for a trust, within the sessions' lifetime (at most an hour). Revoking the credential Studio is using says that you will be signed out. A limited key dies with its parent.
- **Create a limited key** (on *Who am I*): a short-lived key for the connected principal alone. **expiresIn** is an ISO 8601 duration (presets 15 min to 24 h); choose *Narrow to these statements* (one statement) or *No narrowing — expires only*. It can only narrow what the principal holds.

**Statements.** The editor offers the actions `read`, `write`, `execute`, `manage`, `delete`, `set-identity` and `*`, the resources (`server`, `<db>`, `<db>/table/<t>`, `<db>/query/<q>`, `<db>/mutation/<m>`, `<authdb>/principal/<n>`, `<authdb>/role/<r>`), a **Where (JSON)** field, **Embargo seconds** on a `read`, and an **unrestricted** box that asks for confirmation. A member the form does not show is carried unchanged. A warning the server returns with a save (a statement that names a column its table lacks) is shown under the statements. A statement's `where` is also summarised as text; for a `where` that has both `and` and `or` that text carries no parentheses, so read the JSON when it matters.

**Declared objects.** A declared principal, role or `signup` setting is read-only: a badge says "Declared in `<file>` at `<pointer>`", the fields are disabled, and the one thing the server still allows is offered: **Disable** / **Enable** for a declared principal, and **Revoke** for a declared key or derived key ("Revoked here, still declared": the revocation is kept on this server only, and the file still declares the key, so remove it there). A `409 DECLARED_IN_CONFIGURATION` is shown as the server wrote it.

**Refusals.** A refusal shows the server's code and message and its `remedy`: the statement to grant (`grant`), a `where` to add (`add-where`), the credential to use (`use-credential-of`), or "an operator must act". Studio offers the next step and performs none; it never turns `unrestricted` on for you.

**A table's schema view** has a **Who can reach this table** card (**Show** / **Hide**): the statements of the governing auth databases that name the table, with who holds each, a link to the Access page, and a note that anonymous and signup rows are reachable by anyone. It is a listing, not a decision (a limited key, a credential or `disabled` are not applied); it needs `manage` on the principals to read, and says when it is incomplete.

What a declared principal that is not connected would be allowed is [`aouda policy explain`](../reference/cli.md#policy-explain), offline.

> **Sessions and Audit log are the server auth database's** (`/api/auth/admin/…`; **BL-1986, next train**). An application auth database has neither route, so Studio offers the two tabs only for *Server*, and a `?tab=sessions` or `?tab=audit` address on an application auth database opens the first tab. Before this train the two tabs were offered there and answered `404`.

> **The server routes move in the next train** (**BL-2103, next train**): `/api/auth/admin/sessions…` and `/api/auth/admin/audit-log` are gone (`404`), and every auth database — `_serverauth` and an application one — has [`…/principals/{name}/sessions`](../reference/http-api.md#principal-sessions) and [`…/audit-log`](../reference/http-api.md#audit-log) instead. A Studio that still calls the old routes shows the *Sessions* and *Audit log* tabs and the Connections sessions list refused against a server of that train, until it moves to the new routes.

> **The principal list answers a page in the next train** (**BL-2102, next train**): `GET …/principals` answers `{ principals, total, nextCursor }`, at most 100 principals by default, not an array. A Studio built on `@aouda/client` 0.16.0 expects an array, so its *Principals* tab fails against a server of that train until it moves to a client that reads the page ([`…/principals`](../reference/http-api.md#principal-list)).

> **A person's password, invite and MFA move in the next train** (**BL-2106, next train**): `/api/databases/{db}/auth/admin/users/{id}/…` (`password`, `invite`, `mfa/enroll`, `mfa/factors`) are gone (`404`); every auth database has [`…/principals/{name}/password`, `…/invite` and `…/mfa/…`](../reference/http-api.md#principal-account) instead, keyed by the principal's name. A Studio that still calls the old routes has those actions refused against a server of that train.

> **An auth database's tables in the data explorer** (**BL-2107, next train**): `admin`'s `*` no longer reaches an auth database's tables, so the data explorer gets `403 AUTH_POLICY_DENIED` for an application auth database's page and table list; a statement that names the auth database reads its tables that hold no secret, and the others answer `403 AUTH_TABLE_SECRET` for everyone. See [Auth databases' tables](../auth/authorization.md#auth-databases-tables). The *Access* page is unaffected: it uses `/api/auth/…`. The same holds for `_settings` (**BL-2119, next train**): no data route reads or writes it for any caller (`403 AUTH_TABLE_SECRET` / `AUTH_TABLE_READ_ONLY`); the server's settings pages use `/admin/…`.

### Declaration

**Settings → Declaration** (`/settings/declaration`; **BL-1463, 0.16.0**) shows what the server runs on, lets an operator ask what a reload would do, and apply it. Its menu entry, like Access, shows for a credential that holds `manage` on `server`. Every call below asks `manage` on `server`, on the admin listener. See [Declare a server in one file](declaration.md).

| Part | What it shows or does | Server route |
|---|---|---|
| Header | Where the declaration comes from ("Declared by a file", "Declared in code by the host (no file)", or "Nothing is declared"), the file, the overlay, the environment, the plan hash (**Copy hash**), and the last start or reload: its origin, time, outcome and counts of errors, warnings, info and changes | `GET /api/admin/declaration` |
| Tree | The declaration document the server runs on, as a tree with **Copy pointer** on each node. A credential is its public id only; a key-shaped string anywhere is shown as `aouda_<id>`. Shown when the source is a file | the same |
| Findings | The findings of the last start or reload: severity, code, stage, where, message and fix | the same |
| **Plan** | Runs a **dry-run** reload and shows the outcome ("Clean", "N changes would be applied by `aouda reload`" or "Errors"), the stages, the findings, the schema changes per database and file, the counts of the other changes and what was not checked. Studio does not apply it from the plan alone: see **Apply** below | `POST /api/admin/reload?dryRun=true` |
| **Apply** (**StudioControl S14**) | Offered beneath a plan just shown, only when the server marked it valid with changes and no error, and only after a confirmation that says what will happen. It runs the reload (`POST /api/admin/reload`) and shows the server's own answer: whether it applied, the step that failed and the steps completed, and the counts; it says when the declaration changed between the plan and the apply, and the page reads the declaration again. It does not plan again, and it is disabled until you run a new plan. Names of settings that need a restart are not shown, only their count. Apply is on this page only: **Migrations** plans and does not apply. The plan hash is Studio's check, not the server's: the server applies what it reads when the call arrives | `POST /api/admin/reload` |
| **Export** | On an explicit press, the server's current state as `aouda.json` and its schema files (**Copy** or **Download** each), an **Origins** tab (which pointers are declared and which were created at runtime, not in the file) and the server's notes. The file holds the SHA-256 of each stored key: it cannot sign in, but it is secret-class, so save it to the repository that owns your `aouda.json`, not to a chat. Studio keeps none of it after the dialog closes | `GET /api/admin/declaration/export` (no-store) |

The export writes an audit row, so a node that does not accept writes (a secondary) answers `503 READ_ONLY`: export from the primary. A refusal (`401`, `403`) is shown with its code and `remedy`; with no credential the page says the server refused it, and **Export** stays off until the view has loaded.

**A declared database or schema is not edited in Studio** (**BL-1463, 0.16.0**). The **Databases** list badges a declared database and disables its **Drop**; **Create database** refuses a declared name before sending it; on a declared schema the Columns, Storage Policy, Checks and route / tee editors, the materialized-query and named-artifact editors, **Create table** and the **Migrations** apply wizard are disabled and badged with the file and the pointer, and Migrations shows **Plan** instead (a branch merge can be planned, not executed). A database declared without a schema keeps its schema editors. Data writes stay live. A `409 DECLARED_IN_CONFIGURATION` is shown as the server wrote it. While the declaration cannot be read (loading, refused, failed), nothing is disabled: the server's `409` is the authority.

### Streaming Explorer

Sidebar: **ADMIN → Streaming**. Two modes:

| Mode | What you send | When to use |
|------|----------------|-------------|
| **Table** | Table name + optional filter (`WhereClause` JSON) | Operator ad-hoc on the admin listener (unchanged) |
| **Named query** | Schema name + args JSON + optional conflate | The data-plane subscribe path — same name as execute |

Name mode calls `namedQueries.subscribe(name, args, { conflate })`. It never sends a table name or filter. Conflate uses wire field `interval_ms` and holds **value updates only** (no-op on insert-only streams). The append-only log surfaces `gap`, `values_skipped`, and deprecation on `snapshot_complete` (warning, not a failed subscribe). Gap frames are auto-resumed by the client on a live socket. See [Named queries — Subscribe by name](named-queries.md#subscribe-by-name) and [browser-tier read limits](browser-tier-read-limits.md#conflate-is-a-no-op-on-insert-only-streams).

### Bulk Load (monitor)

Sidebar: **ADMIN → Bulk Load**. This page **lists and can force-abort jobs**, and carries **Import**: choose a table of the selected database and the same file dialog as the table page opens ([Import a File](#import-a-file)). The monitor itself does not call `:begin`; the import dialog does, through the SDK.

Tables with derived columns, checks, or transforms reject `:begin` unless the client that starts the job sets **exactly one** of `applyTransforms` (server applies compute) or `preTransformed` (rows already match the target shape). Both flags → `BULK_LOAD_TRANSFORM_INTENT_CONFLICT`; neither → `BULK_LOAD_TRANSFORM_INTENT_REQUIRED`. Failed jobs show the code plus that explanation. Set the flag in the SDK or CLI that calls `:begin`. See [Insert-time transforms — Bulk load](insert-transforms.md).

---

## 14) Technology Stack

| Layer | Technology |
|-------|-----------|
| Framework | Next.js 14 (App Router) |
| UI Components | shadcn/ui |
| Styling | Tailwind CSS |
| Data Fetching | TanStack Query |
| Data Grid | Glide Data Grid (`@glideapps/glide-data-grid`) |
| State (local) | React `useState` |
| State (global) | Zustand stores |
| State (server) | TanStack Query cache |
| Client SDK | `@aouda/client` |
| Testing | Vitest + React Testing Library |

---

## 15) Phase Coverage Matrix

| Phase | Delivered | Key Task Docs |
|-------|----------|---------------|
| P5 | App shell, data grid, filter builder, cell editing, row ops, relationship nav, entity detail, schema views, ERD, dashboard | `aouda-studio/docs/tasks/P5-*` |
| P6 | Multi-database support, database management UI | `aouda-studio/docs/tasks/P6-*` |
| P9 | Server settings, database settings, table policy editor, enhanced dashboard, monitoring, cluster/replication pages, auth placeholders, backup placeholder | `aouda-studio/docs/tasks/P9-*` |
| P12 | Users panel, roles/permissions panel, sessions/audit log panel | `aouda-studio/docs/tasks/P12-*` |
| P16 Epic B | Hub integration, server switcher, connection auth, Docker image, config file, offline mode, env vars | `aouda-studio/docs/tasks/P16-SB3-*`, `P16-SB4-*` |
| P16 Epic C | Cluster ops (add/remove/promote/failover), node detail, backup management, memory editor, topology viz, all config editors | `aouda-studio/docs/tasks/P16-SC1-*` through `P16-SC3-*` |
| P16 Epic D | Log viewer, query worksheet, role-based UI, key authentication, settings, alerts, slow query, PITR, join UI, aggregate UI, branches UI, advanced filters, materialized queries, admin keys | `aouda-studio/docs/tasks/P16-SD1-*` through `P16-SD5-*` |
| P16 Epic F | Studio cloud integration (projects, clusters) | `aouda-studio/docs/tasks/P16-SF3-*` |
| P16 Epic G | Natural language cluster operations | `aouda-studio/docs/tasks/P16-SG2-*` |
| P34 | Hosted Studio at `studio.aouda.com` (Vercel), Connect-to-Server dialog, localStorage persistence, first-run detection, CORS for `studio.aouda.com`, `/_studio/config` endpoint, `Aouda.Setup` cross-platform installer | `aouda/docs/tasks/P34/StudioDist-*` |
| P36 | Column evolution UI (alter type/null/encoder/references, PK, reorder, Toggle AutoId via `alterColumn`) | `aouda-studio/docs/tasks/P36-*` |
| P37 | Data-plane 404 connect copy | `aouda-studio` P37 slices |
| P39 | Operator parity: named artifacts, insert-time compute, route/tee, named-query subscribe, schema-file MQ maps, identity-insert, bulk-load intent copy | `aouda-studio/docs/tasks/P39/` |
| Principals (0.16.0) | Access page (principals, roles, statements, sign-up, credentials, OIDC trusts, limited keys, who you are), Declaration page (view, plan, export), declared databases and schemas read-only, one credential from `whoami`, the old auth and keys pages removed | `aouda/docs/tasks/Principals/` |
| StudioControl (**next train**) | Memory & storage console, a table's Storage & memory tab, database memory options, backups with progress, history and a destination test, CSV / JSON / JSONL import, whole-table export, log levels, node disk and CPU, config field mutability, checkpoint, declaration Apply; slow queries and alerts say what they are | `aouda/docs/tasks/StudioControl/` |
| Operability (**next train**) | Reads the cut contracts (member lag from the replication status, a numeric materialized-query lag), a grid that sorts, edits and deletes what it shows, filter groups the worksheet runs, Expression columns and `explain`, retention, point-in-time restore and prune, a real-server smoke test | `aouda/docs/tasks/Operability/` |
