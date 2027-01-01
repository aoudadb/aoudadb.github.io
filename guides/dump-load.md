---
title: "Dump and Load"
nav_order: 8
parent: "Guides"
---

# Dump and load

`aouda dump` writes a server's data to a directory in a format that **no data-directory format version
touches**; `aouda load` reads it into a server of this or another version. It is how you keep your data across a release that changes
the data-directory format (see [Upgrading](upgrading.md)), and how you copy databases to a new server.

**A dump is not a backup.** It is one read of the data at one moment: no point in time, no point-in-time restore, no cut across
databases, no branches. To protect data from a failed disk use [backups](backup.md).

## The procedure

1. **Stop the writers.** A database that is written while it is dumped fails the dump (`DUMP_WRITES_DURING_DUMP`): every table is
   read again at the end and its row count and digest compared with what was written.
   A table whose re-read the server ends with an error — the read-path memory ceiling, for one — fails the dump as `DUMP_EXPORT_FAILED`, naming the server's code (`MEMORY_BUDGET_EXCEEDED`); it is not reported as a write during the dump. `DUMP_WRITES_DURING_DUMP` means the count or digest differed.
2. **Dump from the old server**, running its own build, with an operator key and **the `aouda` of the old server's release** (a 0.16
   server has no `dump`: use a 0.17 `aouda`, which names no protocol version). Since 0.18 the CLI names the protocol version
   and a server of another release refuses it — a 0.18 or later server answers `400 PROTOCOL_VERSION_UNSUPPORTED`, a 0.17 one
   `400 UNSUPPORTED_VERSION` — so the
   dump runs the old release's `aouda` and the load (step 5) the new release's:

   ```bash
   export AOUDA_KEY=<an operator key>
   aouda dump --server http://old-host:5000 --key-env AOUDA_KEY --out /srv/dump-2026-11-21
   # dumped shop.orders: 3 rows
   # note EXPORT_PASSWORDS_OMITTED: 1 principal(s) have a password: a password is a person's own and is never exported. …
   # aouda dump: 1 database(s), 1 table(s), 3 rows written to /srv/dump-2026-11-21.
   ```

   The exit status is 0 only for a complete dump; on any refusal no `dump.json` is written and `load` refuses the directory.
3. **Keep the old data directory** until step 5 has passed.
4. **Start the new build on a new, empty data directory** — with the dump's declaration (`--declaration <dump>/declaration/aouda.json`)
   when a dumped database is linked to an auth database, and with the key root the old server used when it derived keys. The
   declaration of a 0.19.x or 0.20.x dump that has a side-store `Vector` column needs an edit first (**Freeze-1, next train**; see
   [Which dumps a load reads](#which-dumps-a-load-reads)).
5. **Load**, and verify:

   ```bash
   aouda load --server http://new-host:5000 --key-env AOUDA_KEY --in /srv/dump-2026-11-21
   # created database shop (strict)
   # applied the schema of shop (1 change(s))
   # loaded and verified shop.orders: 3 rows
   ```

   Every table is verified by **row count and an order-independent digest** as it is loaded. Exit 0 means done; **exit 2** means the data
   is loaded and the dump's declaration is left for you to adopt: it prints the step (adopt `<dump>/declaration/aouda.json`, then
   `aouda reload`). **Run `load` again to resume** — a table that is already loaded is skipped (`already loaded shop.orders: 3 rows`).

   A declaration that cannot be planned clean against the target (it prints the findings and `the data is loaded; …`) ends with the plan's
   status — **exit 1**, or 69 / 77 if the plan could not run or its key was refused — after the data is loaded and verified. On a server started with `--dev-admin` that is always so (a development flag may not coexist with a declared credential): pass
   `--no-declaration` there.
6. Tell the people who had a password to **set it again**: passwords are not carried.

## Options

`aouda dump`

| Option | Meaning |
|---|---|
| `-s`, `--server <url>` | The server. Default: `AOUDA_SERVER`, then `AOUDA_URL` |
| `--key-file <file>` / `--key-env <name>` | An operator key, from a file or from an environment variable |
| `-o`, `--out <dir>` | The directory to write: new, or empty (`DUMP_OUT_NOT_EMPTY` otherwise) |
| `--database <name>` | Dump only this database (repeatable). Default: every data database |
| `--tables <db>.<table>,…` | Dump only these tables (repeatable) |
| `--allow-writes` | Finish a dump whose database was written while it was dumped; recorded as `consistent: false` |
| `--json` | Machine-readable output |

`aouda load`

| Option | Meaning |
|---|---|
| `-s`, `--server <url>`, `--key-file`, `--key-env` | As for `dump` |
| `-i`, `--in <dir>` | The directory `aouda dump` wrote |
| `--database <name>`, `--tables <db>.<table>,…` | Load only these (repeatable) |
| `--no-verify` | Skip the re-read of each loaded table (its count and digest) |
| `--mq-timeout <duration>` | How long the materialized queries may take to be `Ready` (default 30 minutes) |
| `--no-declaration` | Do not plan the dump's declaration against the server (it is managed elsewhere) |
| `--json` | Machine-readable output |

Exit statuses — `dump`: 0 complete, 1 refused or failed, 64 misuse, 69 the server unreachable or failing, 77 the key refused.
`load`: the same, and 2 (loaded; the declaration is left to adopt).

## What a dump carries, and what it does not

**Carried**: every data database with its options, its schema (tables, columns, materialized queries), and every table's rows —
tabular tables and **edge tables**. Materialized queries are created on the target and rebuilt;
`load` waits for them to be `Ready`. The server's declaration is exported beside the data (`declaration/`) with its notes.

**Vectors** (**Freeze-1, next train**): a vector is a `Float32[]` column with a `vector` declaration, so it is dumped as part of its row, in its table's
frames, and its declaration travels with the table's schema; `load` loads it with the row. `dump.json` is **version 3**: it has no
`vectors` member, and the dump writes no separate vector files. (Before, a `Vector` column was read through the vector export into files
of its own and loaded through the vector insert route; both are removed with the vector side store. A dump of 0.19.x or 0.20.x that holds
such files still loads: see [Which dumps a load reads](#which-dumps-a-load-reads).)

**Auto-increment counters**: each `autoIncrement` column's high-water mark is in the dump (`autoIncrementHighWater` per table, read from [`GET …/tables/{name}/auto-increment`](../reference/http-api.md#get-apidatabasesdbtablesnameauto-increment)),
and `load` raises the target's counter to it after the table's rows ([`POST …/auto-increment:raise`](../reference/http-api.md#post-apidatabasesdbtablesnameauto-incrementraise)).
An id the source handed out is never handed out by the target — also one only an expired, deleted or truncated row, or a tee's copy, held
before the dump. A dump of 0.19.x (version 1) has no marks: each is the highest id the dump holds (**Freeze-1, next train**; see
[Which dumps a load reads](#which-dumps-a-load-reads)).

### Which dumps a load reads

(**Freeze-1, next train**) **A release's `aouda load` reads the dump of the release before it**, and its own. This release reads
`dump.json` versions **3** (its own), **2** (0.20.x) and **1** (0.19.x); any other is refused before anything is written,
`DUMP_VERSION_REFUSED: found=<n> expected=1-3 path=<dump.json>`. Each version is read by its own members exactly: a member the version does
not have (another version's, or none's), a member given twice, or a missing one is refused `DUMP_MANIFEST_INVALID`, naming it — a manifest
is never read with a member skipped. From 1.0 on, a later 1.x `load` reads every 1.x dump ([the 1.x compatibility
policy](../clients/compatibility.md#the-1x-compatibility-policy)).

Take the dump with **the old release's own `aouda`** against its own server (the CLI names its protocol version, and a server of another
release refuses it), and load it with the new release's. What a load of an older dump does, before its first write:

- **A side-store `Vector` column** (0.19.x, 0.20.x: its vectors in a file of their own, keyed by a row key) is created as a `Float32[]`
  column with a `vector` declaration: `dimensions` as declared, `metric` from the distance (`Cosine` → `cosine`, `L2` → `l2`,
  `DotProduct` → `dot`), and `nullable` (a row with no vector reads null, as it did). Each vector goes into the row whose primary key
  equals its row key — what the side store's row key named — and the table is verified against the rows with their vectors. Every such
  column of a loaded database is declared so, also in a table `--tables` leaves out. The load
  prints a `LOAD_VECTORS_CONVERTED` note per column, naming what the new column has no place for: the quantization, the IVF cells, the
  embedding model, and each vector's embedding-model version (counted by version). `load` holds one table's vectors in its own memory
  while that table loads (about the size of its vector files), where a table's rows are streamed.
- **A vector that has no single row is refused, never dropped**: `LOAD_VECTORS_NOT_CONVERTED` (exit 1, the table and column named,
  nothing written) when its key is no row's, when two vectors have one key (the side store kept a re-inserted key as another copy), when
  two rows have its key, when the table's primary key is not one `Int64` column, or for an `MdVector` column (0.20.x's dump fails on one,
  so no released dump holds it). Load the other tables with `--tables`, and write that column's vectors again as a `Float32[]` column.
- **A database's default temperature** (`options.defaultTemperature`, which 0.19.x and 0.20.x dumps carry) is read and not carried:
  the setting is deleted in this release, and a database is created without it.
- **The dump's declaration** declares each side-store column as its release did (`"type": "Vector"`, with `distance`,
  `quantization` and `ivfCells`), which this release's schema reader refuses (`SCHEMA_UNKNOWN_MEMBER`): the declaration cannot be
  used as it stands. `load` plans a copy of it with each such column declared as the load created it, and prints each edit as a
  `LOAD_VECTORS_CONVERTED` note before the first write, for example
  `declaration schema/shop.aouda.schema.json: tables.docs.columns.Embedding is a side-store Vector column of a version-2 dump; this build
  declares it {"type":"Float32[]","nullable":true,"vector":{"dimensions":3,"metric":"cosine"}}, as the load did`. Make those
  edits in the declaration's schema files before you start a server with it or adopt it; the dump's files are not changed. A load of
  the whole dump then ends as any does: exit 2 with the step left (or 0 when the server already runs the edited declaration).
- **A 0.19.x dump's tables have no auto-increment marks**: each is the highest id the dump holds, said in a `DUMP_AUTOINCREMENT_FROM_ROWS`
  note. An id only an expired, deleted or tee-copied row held on the 0.19.x server may be handed out again: check a keyed tee target's
  highest id after the load.

There was no way from **0.19.x to 0.20.x**: 0.20.x's `aouda load` refuses a 0.19.x dump (`found=1 expected=2`) and its `aouda dump`
cannot read a 0.19.x server (protocol 5 against 4). A 0.19.x server's data crosses to this release directly: 0.19.x's `aouda dump`, then
this release's `aouda load`.

**A dump of 0.18.0 or older does not load into this release's server**. Its schema holds materialized queries as a `type` with a typed config and named queries in the retired `from` / `where` / `select` shape, and the new server refuses both at the apply: `400 QUERY_FORM_RETIRED`, naming the member and protocol 4 (a materialized query is defined by a `spec`, a named query is a spec with holes). Dump and load carry no conversion of a query's definition: a database that has materialized or named queries is moved by writing each one again as a spec, in the schema the load applies; a database without them is not affected.

**Not carried**:

- **Passwords** (a person's own; `EXPORT_PASSWORDS_OMITTED`).
- **Runtime principals and roles** of an auth database are in the exported file but are never adopted by a declaration
  (`EXPORT_RUNTIME_NOT_ADOPTED`): start the new server from the dump's files, or delete the runtime objects and reload.
- **Internal tables**, and the server's own state.
- **Edge tables and vector columns of a server at 0.16 or older** (data-directory format 19 and below; 0.17 carries both): that server
  cannot export them, and the dump is refused **whole**, not table by table.
  - A database that holds an **edge table** is refused (`DUMP_TABLE_UNSUPPORTED`, exit 1, the table named), `--tables` with its other
    tables too; `--database` with the other databases works.
  - A **vector column** anywhere on the server fails every dump of it, whatever `--database` or `--tables` says: the old server answers its
    declaration export with `500` (`INTERNAL_ERROR`, exit 69; the table is not named).

  To carry the rest: stop the old server, start its build on a **copy** of the data directory, drop those tables there, and dump the copy.
  Their rows do not cross: keep the old data directory and its backups, which only the old build reads, and write those rows
  again from their source.
- **A live scenario table's values**. The rows of a [values table](formulas.md#live-scenarios-the-values-table) are the formula maintainer's computed output and may move while a dump
  runs, so they are noted (`DUMP_SCENARIO_VALUES_NOT_DUMPED`) and not dumped. The values table itself is: `aouda load` creates it empty, and the maintainer computes it after the load.
- **A scenario table's overrides** are dumped and loaded as they are, by a restore load (the server operator's key):
  an override whose target was dropped or changed since it was written still loads, and `aouda load` reports how many such rows it loaded
  (`scenarioRowsInvalid` on the load's commit answer). An evaluation or a Keep answers each of them `invalid`; nothing else fails.
- **A branch's rows.** Each branch is noted (`DUMP_BRANCH_NOT_DUMPED`) and not dumped. A [backup](backup.md) carries branches and an exact restore
  brings them back, but only a build of the same data-directory format reads it: before an upgrade that changes the format, copy what you
  need out of a branch into its parent.

**Load refusals** that name what to do: `LOAD_TABLE_NOT_EMPTY` (the target table holds rows that are not the dumped ones),
`LOAD_DATABASE_DIFFERS` (the database exists with other options), `LOAD_SCHEMA_DIFFERS` (the target's schema differs and a table the difference
touches has rows), `LOAD_AUTH_DATABASE_MISSING` (a dumped database is linked to an auth database the target does not have: start the target
with the dump's declaration first), `LOAD_VERIFY_FAILED` (a loaded table's count or digest differs — the table is named), `LOAD_MQ_NOT_READY`.
A table with a **server-time or identity column** is loaded with its stamps as dumped: that needs the **server operator's** key
(`LOAD_RESTORE_REQUIRES_OPERATOR`, exit 77, nothing written), and the audit log records `bulk_load_restore`. Tables with a `unique` or `references` column and edge
tables are **inserted, not bulk-loaded**, so they are not atomic: if a load of one fails part-way, truncate that table and load again.
(**Freeze-1, next train**) A table with a vector column is bulk-loaded as any other table (it was inserted).
Two such tables are refused with `LOAD_TABLE_UNSUPPORTED`, because the insert path would change what they hold: one that also has a server-time or
identity column (refused before the first write; load the others with `--tables`), and one with a write-time computed column (refused when
`load` reaches it, after the tables before it were loaded).

## Memory, time and secrets

- **The CLI's own memory is bounded and does not grow with the rows**: one export batch and one append body are in flight. In the repository's test
  with real processes, a table of 2 million rows kept the peak resident set of `dump` at about 98 MB and of `load` at about 150 MB (bound: 512 MB).
- **The server's memory is not bounded by that, and a small server can refuse a large table** (**BL-1763**, measured once, no formula). The dump reads each table
  with one `limit 0` query answered as column-batch frames, and the server holds that read to its read-path ceiling, a fraction (about 0.8 to 1 %) of the memory
  it governs. In the lab (2026-11-22) a table of 15.3 million rows was refused by a server with 2 GB after about 123,000 rows, and passed on one with 4 GB. A refusal
  ends the dump with `DUMP_EXPORT_FAILED` and the server's code in its message (`MEMORY_BUDGET_EXCEEDED`); nothing was changed on the server. Dump from a server with more memory (a table is one query and cannot be split;
  size it with the lab's figure above, not a formula). Streaming the export so its server-side working set is a batch is open as BL-1763.
- **A dump holds secret-class values** — the stored keys' SHA-256 from the declaration export, and every column value. Its files are
  readable by their owner only (`0600`, directories `0700`). Keep it as you keep the server's keys and your backups; Aouda does not encrypt a
  dump ([Backup and restore](backup.md#9-encryption-and-who-can-read-a-backup)).
- No key is ever printed.
