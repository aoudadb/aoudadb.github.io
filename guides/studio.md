---
title: "Studio"
nav_order: 15
parent: "Guides"
---

# Aouda Studio — Web Management Console

_Domain: Studio UI features, data explorer, cluster management, admin operations_
_Status: Studio 0.19.0; behaviour marked **next train** (Hub mode) is on the Hub-1 branch and not in a release_
_Primary Phases: P5, P6, P9, P12, P16, P34, P36, P37 (thin), P39, Principals, Operability_
_Repo: `aouda-studio` (Next.js / React)_

---

## 1) What This Covers

Aouda Studio is the web management console for Aouda. It provides:

- **Data Explorer** — browse, query, filter, edit, and navigate data (admin listener)
- **Console and App views** — the same server in two looks: **Console** is the database tool (grids, query worksheet, schema, admin); **App** shows tables as lists and rows as item pages edited in place, with foreign keys as dropdowns, for the people who run a business on Aouda rather than the database. A switch in the top bar changes the look and keeps your place; **what** you see and may do comes only from the server's answer to `whoami`
- **Schema Management** — view/edit tables, columns, ERD diagrams, insert-time compute
- **Named Artifacts** — catalog from `schema.export()`, test/subscribe by name, structured authoring via schema apply
- **Memory and Storage** — what each table and database holds in memory and on disk, every residency setting of a table, database memory options, and flush, demote and checkpoint, for one table or many at once
- **Import and Export** — load a CSV, JSON or JSONL file into a table; export a whole table or filter as CSV or JSONL
- **Cluster Management** — node operations, topology, backup, configuration
- **Admin Console** — monitoring, access (principals, roles, sign-up, credentials, sessions, audit log), the declaration the server runs on, streaming (table + named query), bulk-load job monitor
- **Hub Integration** — sign in to Hub, organisations, registered servers, opening a server by an identity token (**Hub-1, next train**)
- **AI Integration** — natural language cluster operations

**Listener.** Studio always connects to the **admin** listener (`GET /api/databases` is the probe). Pointing it at the data-plane listener yields 404, not “no auth”. Studio is an operator client: it connects with a key or a session of a `_serverauth` principal. (**AppView, 0.19.0:** it also signs in the people of an application auth database with their email and password, on the same listener — [Connecting with a Key](#connecting-with-a-key).) A browser app on the data-plane holds no key at all. See [Direct client access](direct-client-access.md).

---

## 2) Start Here

| I want to... | Go to |
|---|---|
| Access Studio instantly (no install) | §10 Hosted Studio at `studio.aouda.com` |
| Connect to a server from Studio | §10.1 Connect-to-Server Dialog |
| Browse and query table data | §3 Data Explorer |
| Work with rows as lists and pages (edit in place, foreign keys as dropdowns) | §3 The App view |
| Switch between the database tool and the business look | §3 Console and App |
| Sign in as a person of an application with an email and password | §13 Connecting with a Key |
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

### Console and App

Studio shows the same server in two **views**, chosen with the switch in the top bar. The view is *how* you see things; *what* you may see and do comes only from the server's answer to [`whoami`](../auth/whoami.md), and switching never changes it.

| | Console | App |
|---|---|---|
| For | Operators and developers: the database tool, as the rest of this guide describes it | The people who run a business on Aouda: tables as lists, rows as pages |
| Pages | Grid, Query worksheet, Schema, Admin, Cluster, Settings | Tables, a list per table, an item page per row, New, and the Access pages |
| A control you may not use | Shown, and the server refuses it with its code and `remedy` (as before) | **Not rendered.** New, Save, Duplicate and Delete appear only when you may write or delete the table; a table you may not read is not listed |

- **First view.** A credential that holds `manage` on `server` starts in Console; every other starts in App. The choice you make is remembered per browser (the old **Full / Data Owner** profile switcher is gone; a stored profile is ignored).
- **The switch keeps your place.** A table's grid becomes its list and back; a row's record page, or the grid filtered to one key, becomes that row's item page and back; Access is the same page in both views. A page with no counterpart (the Query worksheet, a cluster page) opens the App's tables of the current database. If a grid or an item has unsaved edits, the switch asks before it leaves them.
- **Sidebar.** In App: **DATA** (the tables of the current database you may read, up to 50, then **All tables (n)**), **PINNED** (pins you may read, across databases) and **AUTH**. Console keeps its sections and shows **AUTH** where Settings → Access used to be. Nothing is listed until `whoami` has answered. Below 640 px wide the sidebar opens as a drawer from a menu button, and the top bar keeps to icons.
- **The command palette** (Ctrl/Cmd+K) lists the tables you may read and opens them in the view you are in; its **Access: …** entries are the AUTH entries — one per auth database you may manage. In the App view it offers **Create Table** and **Create Branch** only with `manage` on the current database.

### The App view

| Page | Address | What it shows |
|---|---|---|
| Tables | `/app/{database}` | The tables of the database you may read, with row counts where the server gives them. A viewer granted only some tables by name sees those (with no count) rather than nothing |
| List | `/app/{database}/{table}` | Every column, **50 rows at a time**, with the total (a `count` aggregate); a search on the column you pick (the first text column by default; `like '%text%'`, or `=` on a key column of another type), filters from the filter builder as removable chips, a sort by a column header, saved views and the pin. A partitioned table asks for its partition before it reads anything |
| Item | `/app/{database}/{table}/item?<key>` | One row, titled `<table> <key>`: every column as a field in table order |
| New | `/app/{database}/{table}/new` | The same fields for a new row |

All reads are bounded: one page and one count, never the whole table, so a list of a table of millions of rows is as quick as a small one.

**Item page.** The control is picked by the column's **type**: a switch for a boolean (a nullable one has **Set to null**), a date picker, a date-time picker (UTC, to the second), a numeric text input for every number (an `Int64` past 2^53 and a `Decimal` stay exact), text for a string or a GUID. Computed (`derived`), stamped, formula, auto-increment, array and key columns are shown read-only with the reason. Edit in place and press **Save**: Studio sends **one update, addressed by the row's key**, with only the fields you changed. When the server refuses it, the message appears at the field it is about (a derived column, a check on one column, a duplicate) and otherwise at the top, with the server's code and remedy. **Delete** asks first; **Duplicate** opens New with the row's values. A table without a primary key has a list and no item page.

**New.** A column's literal default is filled in, a `NOT NULL` column is marked required (and an empty one is refused before sending), and an auto-increment column is offered only when identity insert is permitted. A column you leave empty is not sent, so the server's default (or null) applies.

**What you see and may do follows your permissions.** Without `read` on the table the page is a refusal, not a request; reading only, you see values and no controls; New, Save, Duplicate and Delete need `write` (and `delete`). A `where` on a statement narrows rows, not the control: a table with a conditional `write` shows the edit controls and the server refuses a row outside the condition.

**Foreign keys.** A column that **declares** a reference to another table is a dropdown of that table's rows; each option is the key plus the rest of the row (`2 · Female`; columns in table order, nulls skipped, truncated to one line). A target of up to 200 rows is a plain select; a larger one is a search the server runs, 20 rows a time. The value links to the row it names. Below the item's fields, each table that references it lists its **first 10 rows** that point here, with **View all** (that table's list, filtered to this row, as a removable chip) and **Add** (New with the reference filled in). The dropdown needs `read` on the target, **Add** needs `write` on the other table, and the child sections need `read` on every table of the database (the server's rule for finding them). Only references declared in the schema are followed — never one guessed from a column's name.

**Accounts.** A column that holds a person's id — declared `"holds": "principal"` in the schema, or a `derived: { identity: "subject" }` column — shows the account it names (the email, active or disabled, a link to the user's page; "No account" for an id nobody has). Editing it is a search of the governing auth database's accounts (**Link to an account**), and an item without an account offers **Create sign-in account** (it asks for the email, creates the account, sends the invite and links the row). The link is informational: Studio checks nothing on write and never blocks or cascades a delete. Ids are looked up only for someone who may list the accounts.

**No presentation settings.** Studio stores no labels, display columns, choice lists, field order or titles. A value restricted to a set is a foreign key to a lookup table, and its field is a dropdown; when the engine gains column enums, the field will follow them.

### Table Browser

- Left sidebar: database selector, table list with row counts
- Main area: paginated data grid with virtual scrolling
- Cell editing: click to edit, inline validation, save on blur. A pending edit belongs to the row's primary key, so a reload, a sort or a delete that moves the rows does not move it onto another row
- An `Int64` or `UInt64` cell is a text cell: a value past 2^53 keeps its digits through an edit, the JSON export and a bulk expression operand (`$inc`, `$mul`, …), and text that is not a whole number in the type's range is refused with a message instead of being written as `0`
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

- Click column header to sort (ascending → descending → none). With a column projection, the header you click is the column that sorts; before, it sorted the column at that position in the table
- `ORDER BY` in query bar
- `LIMIT` / `OFFSET` with page navigation
- Server-side count: a `count` aggregate on `POST .../query` (safe for large tables; the `.../query/count` route is retired)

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
or `-5` read as "no limit" and deleted every matching row. A failed bulk delete reports "Deleted k of n",
refreshes the grid and keeps the dialog on the rows not yet deleted, and a batch delete ordered descending is sent descending, so
"delete the newest 10" deletes the newest.

See [Bulk Mutations guide](bulk-mutations.md) for the full API reference.

### Import a File

An **Import** button on the table toolbar (beside **Add row**), and **Bulk Load** under ADMIN (a table of the selected database, then **Import**), open one dialog that loads a CSV, JSON or JSONL file into a table through [bulk-load](bulk-load.md) (**StudioControl S12**). The button is absent when the grid is read-only, in distinct mode and in demo mode. A read-only replica or a missing right is answered by the server and shown as it came.

| Step | What you do |
|---|---|
| File and format | Choose a `.csv`, `.tsv`, `.txt`, `.json`, `.jsonl` or `.ndjson` file; Studio picks the format and, for CSV, the delimiter (comma, semicolon, tab, pipe; you can override both) and whether the first row is a header. A preview shows the first rows |
| Mapping | Each column of the table is filled from a file column, matched by name (exact, then ignoring case, then ignoring case and punctuation); change any of them. A derived column is the server's to compute and is not offered; an auto-increment column is generated unless you tick **Identity insert** (then every row must carry the value); a column of a type no file cell can express is left out and named (**Freeze-1, next train**: a vector is a `Float32[]` column, filled as any array) |
| Options | **Validation** (`coerce`, or `strict`, which refuses duplicate keys and NOT NULL nulls), **If another load holds the table** (wait up to 30 s, or fail at once), **Table with derived columns, checks or transforms** (`applyTransforms` or `preTransformed`: the server asks for exactly one, see [Insert-time transforms](insert-transforms.md)), and whether an empty text cell is null or an empty string |
| Check | **Check the whole file** reads all of it, lists up to 100 problems by row and column, and gives the exact counts. The load does not start while a problem is found unless **Skip rows that cannot be read** is ticked (those rows are left out, counted and listed). Changing the mapping or a setting drops the check |
| Load | The file is read a second time and sent in batches; progress is the rows read and sent and the number of bodies the server acknowledged. The server's committed count is shown only when the load ends, with the job id; a difference from the rows sent is flagged. **Abort the load** aborts the job on the server |

Limits and rules: CSV and JSONL are read as a stream with no size limit of Studio's own; a JSON array is read whole and may be at most 100 MiB. A timestamp without a zone is read as UTC; a decimal is never rounded. A number in a JSON or JSONL file is read as written: an `Int64` past 2^53 and a decimal with more digits than a double holds are loaded exactly, as numbers or as text. A number the column cannot hold is refused naming its digits (a long fraction into an `Int64`, a value past a `Decimal`'s precision or scale); into a `Double` it is the nearest double, and into a `String` column its digits as written. There is no resume and no upsert: bulk-load inserts, and a failed load is started again from the file (if an abort came during the commit, check the table's row count first). Row numbers count records in the file (a CSV header is row 1).

### Export All Rows

The table toolbar's **Export** menu has **Export all rows…** next to the CSV and JSON items, which write only the rows loaded in the grid (**StudioControl S13**). It exports the whole table, or every row the active filters name, as CSV or JSONL:

- Rows are read 5 000 at a time through the SDK in **primary-key order**; the grid's sort, column choice, computed columns and distinct are not applied. A table with no primary key is refused, and so is a partitioned table unless the filters name every partition column.
- Where the browser can save a file as it is written (File System Access API), you choose the file first and rows are written as they arrive; otherwise they are held in memory (at most 256 MB, and the error says so) and downloaded at the end.
- CSV writes null as an empty field and an empty string as `""`, with CRLF line ends and no BOM; arrays are JSON text. (**Freeze-1, next train**) A vector is a `Float32[]` column and is written as any array; the side store's vector columns, which this left out, are gone. A value Studio cannot write exactly (a rounded `Int64`) stops the export instead of writing a wrong digit.
- Progress shows rows and bytes against the count taken when the export started; **Cancel export** stops between pages and keeps no file.
- A table with a `Strict` key (of any shape, a string or composite key too) is read by the server's cursor, so a row written during the export cannot make it skip or repeat one. Only a table the server cannot page (a `BestEffort` or `Recent` key) is read by `offset` (bounded at the server's `MaxResultRows`, 1 000 000 by default; a larger one is `aouda dump`) or by `key > last`, and that read can skip or repeat a row written during the export.

To copy whole databases rather than one table's rows, **ADMIN → Databases** carries a **Dump and load a database** panel with the `aouda dump` and `aouda load` commands. Studio runs neither: see [Dump and load](dump-load.md).

### Relationship Navigation

- Foreign key columns are clickable links
- Navigate to related record detail view
- Breadcrumb trail for navigation history

### Entity Detail View

The Console's per-record page (`/databases/{db}/tables/{table}/record?<key>`) shows:
- All fields of one row, read-only
- Related records listed by foreign key (declared and inferred references)
- A row of a table partitioned outside its key is read by its key **and** its partition columns (**AppView, 0.19.0**); a link that carries the key without the partition says which column it needs and reads nothing

Editing a row in place, with one Save, Duplicate and Delete with a confirmation, is the App view's **item page** ([The App view](#the-app-view)); the switch maps one to the other and back.

### Formula columns {#formula-columns-next-train}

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

The worksheet's filter is a list of **groups**: the groups are joined by **OR**, and the conditions inside a group by the group's connector, a button that cycles **AND**, **OR** and **OR GROUP** (which starts a new group). The **SQL PREVIEW** is what runs, and so is the column projection you chose (before, OR between groups was not sent and the projection was not executed, and the page said so). The wire has no OR of AND groups, so Studio sends the filter as an AND of OR clauses; a filter that works out to more than 64 clauses (or 256 comparisons) is refused with a message that says to simplify it, and never run as an AND of everything. A condition with nothing to say yet (an empty `IN` list, a `BETWEEN` with no bounds) is neither sent nor shown in the preview.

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
| **Type** | Aouda data type (e.g. `Int64`, `String`, `Timestamp`); an Expression column reads `Expression → drives <column>` |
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

If the apply fails (e.g. the server rejects a non-integer column, or the server is a replica and answers `503 READ_ONLY`), the error message appears inside the dialog. The dialog stays open so you can read the error and decide how to proceed. Your schema is never left in a partial or corrupted state — the apply is atomic.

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

**Retention** is also shown read-only in the schema view's Storage Policy summary: "Keeps 90d — rows before 2026-08-27 09:00 UTC are gone" (the horizon is always UTC), or "None — every row is kept". It is declared in the schema file and can be changed, never removed ([Retention](retention.md)). The table list's per-table summary carries no retention, so the page header of a table does not show it.

### Expression columns

An [`Expression` column](formulas.md) is declared in the schema file or with the SDK. Studio has no formula editor, so it does not create one: the Add-column dialog and the Create-table form say so, and `Expression` is not a type they offer. The schema view lists such a column as `Expression → drives <column>` and offers only **Rename** and **Delete** on it; the server refuses a change of its type, default, unique or derivation. How its cells read in the grid is in [§3 Formula columns](#formula-columns-next-train).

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
the user's role holds an `execute` statement for it. Write the statement on the role's page under **Access** (the AUTH section of the sidebar; **Execute** boxes for named queries and mutations, **AppView, 0.19.0**), or in `aouda.json` when the declaration owns the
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

Sidebar: **SCHEMA → Named Artifacts**, in the Console view. The App view has no SCHEMA section (**AppView, 0.19.0**; the old Data Owner profile that hid it is gone).

Named queries and named mutations live in `aouda.schema.json`. Identity is the **unique name**. Inventory is `schema.export()` only. There is **no** runtime `POST …/register`. Omitting a name deletes the definition (one Delete).

| Action | What Studio does |
|--------|------------------|
| Catalog | `schema.export()` — name, deprecated, table, projection, cost `1+joinCount`. (**Freeze-1, next train**) A query whose `from` is a [`nearest` source](../reference/http-api.md#nearest-sources) is listed like any other, under the table it searches; it is edited with its `from` kept exactly as stored (the wizard has no field for a vector search) |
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
| Add node, Remove node, Drain, Timing | Removed: membership is static, a set is its configuration ([Replication](replication.md#membership-is-static)) | `POST /admin/cluster/join`, `DELETE /admin/cluster/leave`, `POST /admin/cluster/drain/{addr}` answer `404`; `PATCH /admin/cluster/config` `405` |
| Promote | **Replication → Operations**: **Promote this node** starts an election on this node (the page answers once the outcome is known, or shows the refusal in words) | `POST /admin/cluster/promote` |
| Promote by hand | **Replication → Operations**: **Promote by hand…**, naming the member that is down — a set of two data members with no tie-breaker only | `POST /admin/cluster/promote` with `down` |
| Step down | **Replication → Operations**: **Step down this node** — the planned switchover, on the primary (it was *Trigger failover*) | `POST /admin/cluster/failover` |

### Cluster Topology Visualization

**Nodes** shows a **Topology** diagram with one card per member, the primary first and witnesses last (a witness has a dashed border):
- The role badge, the **This node** badge, and the member's address (the **Draining** badge is gone with drain; the tie-breaker is the card with the dashed border)
- **Lag**, from the member's per-database lag in `GET /admin/replication/status` (`members`), the largest of its databases in bytes, with a count of the databases whose lag is unknown. Studio no longer takes lag from the topology, which carries none
- **Hidden from reads** and **Not a read candidate**, from the topology

A member the server has no WAL position for, or no primary position to measure against, shows **Lag: unknown** (it showed `0 B`). The status needs `manage` on `server` and the topology does not: when the status cannot be read the cards stay and say **Lag: not available**, where the page said "No members in topology". There are no connection lines between the cards, and no healthy / lagging / disconnected state: a lag of 1 MiB or more is shown amber and 10 MiB or more red.

Below the diagram the **Cluster nodes** table lists each member's address, role, temperature profile, hidden, read candidate, drain state and an **Open** link. **Replication** adds the node's own **Status** (role, primary, whether it can accept writes, fencing token), **Replication placement** (read candidates and members), **Per-database lag** (WAL position, primary position, lag in bytes, this node's own) and **Coverage** (per-table replication subscriptions).

No longer: the temperature profile, the drain state, the fencing token and **Coverage** are gone with the surfaces they showed. The **Cluster nodes** table lists each member's address, role, whether it is this node, hidden, read candidate and an **Open** link. **Replication** shows the node's **Status** (role, term, primary, whether it accepts writes, its lag, and on a primary the write-majority line), **Operations** (promote, promote by hand, step down: [Cluster Operations](#cluster-operations)), **Members** (address, node id, role, recovering, read candidate, hidden; and the read candidates), **Databases on this node** (WAL position, primary position, lag, applied position, the last epoch — term, start and writer — and whether its apply runs) and the **Replica set configuration**, read-only — `Aouda:ReplicaSet` is changed by restarting the members ([Replication](replication.md#what-a-member-reports)).

### Node Detail View

**Nodes → Open** on a member opens **Node details** for that address. It refreshes every 5 seconds:
- **Cluster member snapshot**: role, whether it is this node, read candidate, hidden (from the topology)
- **Runtime node info**: version, node id, uptime, process id, machine, OS, CPU count, working set and GC heap, and "Disk usage: N/A" (the connected node's disk and CPU are on **Settings → Server**, [Server Settings](#server-settings)). These come from `/admin/node`, so they are **the connected node's**, whichever member's page it is
- **WAL and lag snapshot**: this node's own per-database view, from `perDatabaseLag`, again the connected node's
- **Member lag**: the member's own per-database WAL position and lag from the status `members`, with "unknown" where the server has no primary position. "Unknown" also covers a member the server has not heard from; "Not available" means the status lists no such member or this account may not read it

---

## 7) Backup Management

The **Backups** page (`/admin/backups`) below is the planned Studio surface.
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

The options editor changes the database's **memory share cap** (`maxMemoryShareBytes`; MB or GB, empty removes it) and **memory weight** (`memoryWeight`, above 0 and at most 1 000 000) with `PATCH /api/databases/{db}`, which needs `manage` on `server` ([HTTP API](../reference/http-api.md#patch-apidatabasesdb)). The answer says per member whether the change is **in force now**, **waits until the database opens again** or **was unchanged**, and Studio shows that. A database the declaration file owns refuses a member the file sets, naming the field (`409 DECLARED_IN_CONFIGURATION`). **Quarantine** and **Unquarantine** (the row menu, with a confirmation) take a database out of service or back; salvage past a damaged log frame is offered only after an unquarantine was refused, behind a warning that the skipped frame's writes are lost. **Inspect** shows what the server reports about the database, including its quarantine. A refused call shows the server's message, code and remedy.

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

**Always use the admin listener URL.** A data-plane listener returns 404 for `GET /api/databases` and every admin route. Studio treats that 404 as "this is a data-plane URL" — connect to the admin port instead. See [Direct client access](direct-client-access.md#studio-and-hub).

### 10.2 Server URL Resolution Priority

When Studio initializes, the server URL is resolved in this order:

1. `localStorage` (set by the Connect dialog — highest priority)
2. `window.__AOUDA_STUDIO_CONFIG__.defaultServer` (the runtime config the Studio image writes into the page, from `AOUDA_STUDIO_DEFAULT_SERVER`)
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
| Nothing set (defaults) | `https://hub.aouda.com`, `https://studio.aouda.com`, plus optional `AOUDA_STUDIOORIGIN` |
| `AOUDA_CORSORIGINS` set | **Only** the comma-separated list — defaults NOT merged in |
| `AOUDA_STUDIOORIGIN` set (no `CorsOrigins`) | Defaults **plus** the custom origin appended |

**Important pitfall:** If you set `AOUDA_CORSORIGINS` and omit `https://studio.aouda.com`, browsers at `studio.aouda.com` cannot call your server (CORS preflight fails).

```bash
# Correct: include all origins you need
AOUDA_CORSORIGINS=https://studio.aouda.com,https://hub.aouda.com,http://localhost:3000

# Alternative: add one extra origin without replacing defaults
AOUDA_STUDIOORIGIN=http://localhost:3000
```

For local development with a custom Studio port, use `AOUDA_STUDIOORIGIN` to keep `studio.aouda.com` in the defaults while adding localhost.

### 10.6 No `GET /_studio/config`

(**Freeze-1, next train**) The server's `GET /_studio/config` is deleted: it always answered the same constant (`{ "serverUrl": "/", "theme": "system" }`), and
no Studio read it — Studio's runtime config is the page's own (§10.2). The path is `404` now.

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

### Studio's CI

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

**ADMIN → Connections** shows the server URL and the auth scope Studio uses ("Server auth (global)"), the live sessions of the server auth database, and a metrics summary: active connections, materialized queries, queries per second. Sessions are listed per principal (`GET /api/auth/_serverauth/principals/{name}/sessions`; **AppView, 0.19.0** — the old `GET /api/auth/admin/sessions` is gone): a page of 20 principals, each with its newest 20 sessions, **Next** and **Previous** to walk the principals; a principal whose sessions cannot be read says so in its row and the rest still show. **Revoke this session** and **Revoke all for this user** are on each row. The sessions of an application auth database are on its **Activity** tab ([Access](#access)).

### Multi-Server Dashboard

In Hub mode: a health card per server the selected organisation has registered; Studio's browser reads each server's `/health` ([§9](#server-switcher)).

### What Studio Shows to Whom

Studio reads `GET /api/auth/whoami` for the connected credential and decides what to show from its statements, in one place, by the server's own rules (**AppView, 0.19.0**: a wildcard `*` or `<db>/table/*` does not reach an auth database's tables or `_settings`; table names compare exactly, so `orders` and `ORDERS` are two tables; a statement with a `where` grants the control and the server refuses a row outside the condition; a disabled principal holds nothing; a limited key's `limit` is applied). The server decides in the end: every call goes to it, and a control it refuses shows the server's message, its code and its `remedy`. Until `whoami` has answered, nothing is offered.

**In the App view a control you may not use is not rendered**; **the Console view** keeps showing its pages and lets the server refuse. The Console's entries by what the credential holds:

| The credential holds | Console shows |
|---|---|
| anything | The data, schema and query pages, **Dashboard** and **Monitoring** |
| `manage` on `server` or on a database | In addition: the operational pages (**Backups**, **Databases**, **Logs**, **Alerts**, **Slow queries**, **Connections**, **Streaming**, **Bulk Load**), the **SETTINGS** section (**Server** with the log levels and checkpoint, **Database**), the write controls on **Materialized**, **Named Artifacts** and **Migrations**, and **CLUSTER** on a node that is not standalone |
| `manage` on `server` | In addition: **Settings → Declaration** |
| `manage` on an auth database's principals, roles or the auth database | The **AUTH** entry for that auth database, in both views (**Access**) |

The view (Console or App) is a preference of the browser, not a permission ([Console and App](#console-and-app)): it changes how you see the data and never what you may do. The old **Full / Data Owner** profile is gone.

### Connecting with a Key

The Connect dialog (the first-run dialog, or the server URL in the top bar) takes the **Server URL** and, optionally, a key (`aouda_<id>_<secret>`) of a `_serverauth` principal. **Remember key on this browser** is on by default. (**AppView, 0.19.0:** the dialog's **Sign in with email** is the other way in; see below.) Studio asks the admin listener first, with no credential (`GET /api/databases`), and shows what the answer means:

| The server answers | Studio shows |
|---|---|
| `401` or `403` | The Connect dialog stays open: a credential is needed |
| `404` | That URL is the data-plane listener; connect to the admin one |
| `503 SETUP_REQUIRED` | **This server has no administrator yet.** The first administrator is made on the server's machine (`aouda init`, `aouda start --dev-admin`, or a declared `_serverauth` principal holding `manage` on `server`), never from a web page. Studio checks again for ten minutes, or on **Check again** |
| `503 SERVER_STARTING` | "The server is starting up", and tries again after the server's `Retry-After` |
| `200` | A message that this server is of another release than this Studio |

A key is then proved with `GET /api/auth/whoami`; a refusal is shown as the server wrote it, with its `remedy`. Studio holds **one** credential, a key or a session, stored with its kind; it never works the kind out from the text. A saved credential the server refuses is dropped and the dialog asks again.

**Sign in with email** (**AppView, 0.19.0**). The Connect dialog's second path takes an email and password and asks where the account lives: **this server** (an operator, a principal of `_serverauth`; `POST /api/auth/signin`) or **an application**, named by its auth database or by any database it governs (`POST /api/databases/{db}/auth/signin`, on the admin listener). Listing databases needs a credential, so the name is typed; Studio remembers the place per server (not the email or the password). When the account has a second factor the sign-in answers `aal1` and Studio asks for the code and verifies it; an `aal1` session is never kept. The session is refreshed by Studio itself shortly before it expires (one refresh at a time, across tabs), and ends with "Your session has ended. Sign in again." when the server refuses the refresh. **Remember on this browser** is **off** by default for an email sign-in (it would keep a 30-day refresh token in the browser) and on for a key. The user menu names who is signed in (`auth/kari@example.com`, `Session · aal2`) and **Sign out** ends the session on the server and forgets it here (a key has no sign-out). A person who can see no database list (an application principal may not list databases) lands on the database it signed in through or opens one by name.

### Materialized Queries Browser

- **Materialized** (under DATA, in the Console view) lists the queries of the current database: name, source table, type, a state badge (Ready, Building, Rebuilding, Error, …), a **Behind** pill when the result is not current, **Freshness** and the row count. **Ready** still means readable.
- A query that is behind reads "Behind for 1 min 30 s" (the server's `currentLagMs`), and its detail page and **Definition** sheet give the full `staleReason` as text. A current query shows "Updated <time>" and no lag.
- The detail page shows the query's result in a read-only grid, with **Definition** and **Refresh**.
- With a credential that may administer (the second row above): **Create** (a dialog: name, source table, pattern type and its filter, group-by and order-by columns) and **Drop**. On a database whose schema the declaration file owns, both are disabled and badged ([Declaration](#declaration)).

This page talks to the **runtime** MQ HTTP API. Schema-file desired state is a different axis: a **present** `materializedQueries` map on apply (including `{}`) drops live MQs that are not listed. See §5.5 Schema Diff View and [Schema CI/CD](schema-cicd.md).

### Access

**Access** is the **AUTH** section of the sidebar, in both views (**AppView, 0.19.0**; **BL-1464, 0.16.0** built the Settings → Access page it replaces, which is gone — `/settings/access` answers nothing, there is no redirect). Each auth database has its own pages, `/access/{authDatabase}/…`: *Server auth* (`_serverauth`, the operators) and every application auth database. An auth database is in the sidebar only for a credential that may manage it (`manage` on its principals, its roles or the auth database itself); otherwise Studio does not show it and asks it nothing. Every page and control below is shown only to someone the server would let use it — a control you may not use is not rendered. The server decides in the end: a refusal shows its code, message and `remedy`. See [Principals](../auth/principals.md), [Credentials](../auth/credentials.md), [Authorization](../auth/authorization.md) and [Declared access](declared-access.md) for the model.

The page of an auth database shows its name, its kind ("Operators · every database" or "App auth · N databases") and tabs; each tab is offered only for the grant its first read asks. Below, `…` is `/api/auth/{authDatabase}`.

| Tab | Address | Shows, and lets you do | Server routes | Needs `manage` on |
|---|---|---|---|---|
| **Users** | `…/users` | The people of the auth database — principals named by an email — 50 at a time, with a search and status, role and "made by" filters that **the server runs** (so it stays quick with ten thousand users), and a **Next** for more. Each shows its status, roles, how they sign in (Password, Password · MFA, their provider, or Not set) and how they were made (`aouda.json`, Studio or the API, Sign-up). Someone who signed in through an organisation's provider (`signup.oidc`, named `oidc-…`) is shown by their username, marked **not verified by Aouda**, with the provider's issuer. **Create user** (an email, a description, roles, optionally a password) and **Invite user** (creates the user without a password and emails an invite) | `…/principals` | `<auth>/principal/*` |
| **Services** | `…/services` | The principals named by a slug — the ones that sign in with a key — with their keys (how many are active, the newest) and the OIDC issuers they trust; the same search and filters. **Create service** (never takes a password). A service opens its own page: mint, limit, revoke and delete keys, add and remove OIDC trusts | `…/principals`, `…/credentials` | `<auth>/principal/*` |
| **Roles** | `…/roles` | The roles, built-ins (`admin`, `writer`, `reader`) read-only, with who holds each; **Create role**. A role opens on its own page (below) | `…/roles` | `<auth>/role/*` |
| **Databases** | `…/databases` | What the auth database governs: each database's table count, the roles that reach it (judged by the server's rules) and what `anonymous` may do there, with a link to its tables | `…/roles`, `…/principals`, the databases | any of the three above |
| **Sign-up & settings** | `…/settings` | Whether sign-up is on, the roles people get, each organisation sign-in (`signup.oidc`) with its issuer, pinned claims and roles, and the OIDC discovery and JWKS URLs. Saving keeps the organisation entries. *Server auth* has **Settings** only (it takes no sign-up) | `…/signup` | `<auth>` |
| **Activity** | `…/activity` | The sessions (user, device, address, created, expires, and the **Assurance** level the server answers: `aal1` or `aal2`) and the audit log (time, action, resource, actor, address; filters by principal, actor, action and date), a page at a time — for *Server auth* and for every application auth database. A session can be ended, or all of a person's — except your own **End all** and the session Studio itself uses. An entry with no actor shows "—" | `…/principals/{name}/sessions`, `…/audit-log` | `<auth>/principal/*` |

**A user's page** (`…/users/{name}`) is the screen a company would otherwise build in its own admin app. It shows who the person is (status, how they were made), **what they may do in plain words** from their own statements and their roles — which tables, which actions, which rows ("only rows where region is one of their region values") — with the statements themselves only under **Advanced: as declaration**; their **attributes as values**, added and removed one at a time (each change is one `PATCH …/attributes/{attribute}` the server applies inside its lock, so two administrators changing one person never lose each other's values); how they sign in (password, second factors, keys and trusts, open sessions); the **keys and OIDC trusts** the same way a service's page has them; **Linked records** (below) and **what happened to them recently**. From the header an administrator can **reset the password** (Studio generates one and shows it once; the person is asked for a new one at next sign-in), **send the invite again**, **disable or enable** the person and **delete** them (type the name; their credentials and sessions end); second factors can be listed and removed (not on *Server auth*, which has none) and sessions ended one by one or all at once. Description, roles (a checklist with each role's description; a role that grants something you do not hold yourself is listed without a box — the server takes a role only from someone who holds all it grants) and the email (a rename keeps the id) are saved together with one **Save**. A user owned by `aouda.json` is read-only, with a badge ("Declared in `<file>` at `<pointer>`"), except for the account actions the server allows on it. **On your own page** none of the administrator's actions is offered — the server refuses them on oneself (`AUTH_SELF_SERVICE_REQUIRED`) — and a notice says where a person changes their own password and second factor.

**Linked records.** For each database the auth database governs that you may read, and each column that holds this person's id (`holds: "principal"`; see [The App view](#the-app-view)), the page shows how many rows hold their id and the first ten, each linking to that row's item page. Reads are bounded and the count says what was not searched. The link is informational; deleting the account never touches the rows.

**A role's page** (`…/roles/{name}`) is a grid per governed database: tables × **Read / Write / Delete**, a **"Which rows"** rule per table built from columns, operators and values — or the signed-in person's id, name or an attribute — and named queries and mutations as **Execute** boxes. Its members are listed; its statements appear only under **Advanced: as declaration**, and a statement the grid cannot show is kept as written, never dropped. Built-in and `aouda.json` roles are read-only and say so. A grant is offered only as far as you hold it yourself — in **one** of your statements: the server takes a role's added statement only when a single statement of the writer's has all its actions and reaches all it names, and a grant you hold only under a row rule covers no other — and saving keeps every grant you did not touch exactly as it was written. The roles offered when you create a user or a service, on a user's page and for sign-up follow the same rule.

**Keys and OIDC trusts** (a service's page, or a user's). Each credential is listed by id and kind (a stored key, a limited key, a derived key, an OIDC trust, whether a password is set) with its name, source, who made it, when it expires and its parent. A secret is never listed.

- **Mint key** (name and expiry are optional; no expiry is the default). The key is shown **once**, in a box that is not an input, with **Copy**; closing without copying asks first, and the box clears itself after ten minutes or when the connection changes. The server keeps only a hash, and Studio keeps nothing.
- **Add trust** (an OIDC trust): issuer (`https://…`), audience, subject and optional claims; a workload exchanges its issuer's token at `POST /api/auth/oidc/token`. An issuer the server cannot reach by discovery needs `jwks`, which exists only in the declaration.
- **Revoke** a stored or limited key, and **Delete** one (an OIDC trust is **Remove**): the sessions and sockets holding it end at once, or, for a trust, within the sessions' lifetime (at most an hour). Revoking the credential Studio is using says that you will be signed out. A limited key dies with its parent. A `404` from a revoke or delete is **not** "done": the server answers it both for a key already removed and for one whose owner you may not manage, so Studio says the server did not do it and reads the list again.
- **A key or trust for yourself, when your account has a second factor,** needs a session that completed MFA (`403 AUTH_MFA_STEP_UP_REQUIRED`): Studio lists your active factors, sends the code, verifies it and sends the same request again. Connected with a key, it says why it cannot.
- **Create a limited key** (on your own page): a short-lived key for the connected principal alone. **expiresIn** is an ISO 8601 duration (presets 15 min to 24 h); choose *Narrow to these statements* (one statement) or *No narrowing — expires only*. It can only narrow what the principal holds.

**My access.** The user menu's **My access** shows who you are signed in as and what this credential may do — [`whoami`](../auth/whoami.md): the principal (id, source, disabled), the credential (type, id, source, version, root, created, expires, parent, a limited key's statements, a session's `signedInWith`, `aal`, issuer and subject), the listener, the `permissionVersion`, the roles, attributes and every statement with where it came from; a **Policy database** field filters the policy to one database. It replaces the old *Who am I* tab. The user menu also names the signed-in principal (`auth/kari@example.com`, `Session · aal2`) and signs the session out.

**Statements.** Under **Advanced: as declaration** the editor offers the actions `read`, `write`, `execute`, `manage`, `delete`, `set-identity` and `*`, the resources (`server`, `<db>`, `<db>/table/<t>`, `<db>/query/<q>`, `<db>/mutation/<m>`, `<authdb>/principal/<n>`, `<authdb>/role/<r>`), a **Where (JSON)** field, **Embargo seconds** on a `read`, and an **unrestricted** box that asks for confirmation. A member the form does not show is carried unchanged. A warning the server returns with a save (a statement that names a column its table lacks) is shown under the statements. A statement's `where` is also summarised as text; for a `where` that has both `and` and `or` that text carries no parentheses, so read the JSON when it matters.

**Declared objects.** A declared principal, role or `signup` setting is read-only: a badge says "Declared in `<file>` at `<pointer>`", the fields are disabled, and the one thing the server still allows is offered: **Disable** / **Enable** (and the account actions) for a declared principal, and **Revoke** for a declared key or derived key ("Revoked here, still declared": the revocation is kept on this server only, and the file still declares the key, so remove it there). A `409 DECLARED_IN_CONFIGURATION` is shown as the server wrote it.

**Refusals.** A refusal shows the server's code and message and its `remedy`: the statement to grant (`grant`), a `where` to add (`add-where`), the credential to use (`use-credential-of`), or "an operator must act". Studio offers the next step and performs none; it never turns `unrestricted` on for you. A list the server answers `503` (memory pressure) is shown as that, not as an empty list.

**A table's schema view** has a **Who can reach this table** card (**Show** / **Hide**): the statements of the governing auth databases that name the table, judged by the server's rules (a wildcard does not reach an auth database's tables), with who holds each and a link to that holder's page in the auth database the statement was read from. It is a listing, not a decision (a limited key, a credential or `disabled` are not applied); it needs `manage` on the principals to read, and says when it is incomplete.

What a declared principal that is not connected would be allowed is [`aouda policy explain`](../reference/cli.md#policy-explain), offline.

> **The routes under Access** (**AppView, 0.19.0**). Studio 0.19.0 reads `…/principals` as a page (`{ principals, total, nextCursor }`, at most 100 by default; **BL-2102**), the sessions of every auth database from [`…/principals/{name}/sessions`](../reference/http-api.md#principal-sessions) and its audit log from [`…/audit-log`](../reference/http-api.md#audit-log) (**BL-2103**; `/api/auth/admin/sessions…` and `/api/auth/admin/audit-log` are gone), and a person's password, invite and MFA from [`…/principals/{name}/password`, `…/invite` and `…/mfa/…`](../reference/http-api.md#principal-account) (**BL-2106**; the `/api/databases/{db}/auth/admin/users/{id}/…` routes are gone). A Studio of 0.16.0 still calls the old routes and shows those parts refused against a server of 0.19.0 or later.

> **An auth database's tables in the data explorer** (**BL-2107, 0.19.0**): `admin`'s `*` no longer reaches an auth database's tables, so the data explorer gets `403 AUTH_POLICY_DENIED` for an application auth database's page and table list; a statement that names the auth database reads its tables that hold no secret, and the others answer `403 AUTH_TABLE_SECRET` for everyone. See [Auth databases' tables](../auth/authorization.md#auth-databases-tables). The Access pages are unaffected: they use `/api/auth/…`. The same holds for `_settings` (**BL-2119, next train**): no data route reads or writes it for any caller (`403 AUTH_TABLE_SECRET` / `AUTH_TABLE_READ_ONLY`); the server's settings pages use `/admin/…`.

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
| P36 | Column evolution UI (alter type/null/references, PK, reorder, Toggle AutoId via `alterColumn`) | `aouda-studio/docs/tasks/P36-*` |
| P37 | Data-plane 404 connect copy | `aouda-studio` P37 slices |
| P39 | Operator parity: named artifacts, insert-time compute, route/tee, named-query subscribe, schema-file MQ maps, identity-insert, bulk-load intent copy | `aouda-studio/docs/tasks/P39/` |
| Principals (0.16.0) | Access page (principals, roles, statements, sign-up, credentials, OIDC trusts, limited keys, who you are), Declaration page (view, plan, export), declared databases and schemas read-only, one credential from `whoami`, the old auth and keys pages removed | `aouda/docs/tasks/Principals/` |
| StudioControl | Memory & storage console, a table's Storage & memory tab, database memory options, backups with progress, history and a destination test, CSV / JSON / JSONL import, whole-table export, log levels, node disk and CPU, config field mutability, checkpoint, declaration Apply; slow queries and alerts say what they are | `aouda/docs/tasks/StudioControl/` |
| Operability | Reads the cut contracts (member lag from the replication status, a numeric materialized-query lag), a grid that sorts, edits and deletes what it shows, filter groups the worksheet runs, Expression columns and `explain`, retention, point-in-time restore and prune, a real-server smoke test | `aouda/docs/tasks/Operability/` |
| AppView | The Console and App views and their switch (the Full / Data Owner profile is gone), `usePermissions` (what Studio shows follows `whoami`), email sign-in for every auth database, the App view (tables, lists, item and new pages, foreign-key dropdowns, child rows, account links), and Access in the App look under `/access/{authDatabase}/…` (users, services, roles, databases, sign-up & settings, activity, a user's page), which replaces Settings → Access | `aouda-studio/docs/tasks/AppView/` |
