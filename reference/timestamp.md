---
title: "Timestamp Type"
nav_order: 2
parent: "Reference"
---

# DataType.Timestamp — Canonical representation

**Single source of truth** for how `DataType.Timestamp` is stored, sent and read across the engine, the HTTP API and the client
SDKs.

> **Corrected (BL-808, 0.3.0):** earlier versions of this page said that `Timestamp` was migrated to **Unix
> milliseconds** in P29, with a per-column `TimestampUnit`, and cited an ADR "0008-timestamp-unit". None of that is or was
> the engine's behaviour, and that ADR does not exist: a `Timestamp` is, and has always been, **.NET UTC ticks** — as the
> [HTTP API reference](./http-api.md) says. There is no `timestampUnit` column property.

> **Ticks are storage, not an answer (Query-3, next train).** The engine stores a `Timestamp` as ticks and a column-batch frame
> carries ticks, but **a JSON answer, a subscription's rows and a result's `data` write a `Timestamp` as ISO-8601 text in UTC**
> and a `Date` as `yyyy-MM-dd`: see [In an answer](#in-an-answer-query-3-next-train) below. A tick number and a day number are
> no longer a JSON form of a value read from the server.

---

## Canonical storage: .NET ticks (UTC)

- **Storage type:** `Int64`
- **Meaning:** .NET `DateTime.Ticks` of the UTC instant — 100-nanosecond intervals since `0001-01-01T00:00:00Z`.
  `621355968000000000` is `1970-01-01T00:00:00Z`; one second is `10000000`.
- **Precision:** 100 ns (one tick). Finer source precision (true nanoseconds) needs its own `Int64` column.
- **Range:** `0001-01-01` to `9999-12-31`, the range of .NET `DateTime`.
- **Conversion in the engine:** `Aouda.Engine.Core.Util.TimestampConversion` (`DateTimeToTicks`, `TicksToDateTime`,
  `TryParseToTicks`), so every component reads and writes the same unit.

Converting to and from Unix time, when a client needs it:

```text
unixMilliseconds = (ticks - 621355968000000000) / 10000
ticks            = unixMilliseconds * 10000 + 621355968000000000
```

---

## DateTimeOffset and timezone offset (not stored)

Clients may send instants as `DateTimeOffset` or as ISO-8601 strings **with** an offset (e.g. `+05:00`). Aouda accepts them
and stores the **UTC instant**. **Only the instant in time is persisted.** (Text with no offset is UTC:
[time zones](#which-instant-which-day-time-zones-bl-1225-090).)

- **What is preserved:** the universal instant (the same as converting to UTC and storing that moment).
- **What is not preserved:** the offset, or which local representation was used at insert. That differs from SQL Server
  `datetimeoffset`, which stores the offset as part of the type.
- **What callers get back:** UTC values — `DateTime` with `DateTimeKind.Utc` in the C# SDK, an ISO-8601 UTC string in the
  TypeScript SDK's rows (**Query-3, next train**: the text the server sent, see [In an answer](#in-an-answer-query-3-next-train)). To
  show another zone, convert at display time, or store a separate column (an IANA zone id, or the literal entered) when the
  original offset matters.

API and wire consumers should assume **Timestamp = UTC instant**, not a SQL Server–style `datetimeoffset` round-trip.

---

## Which instant, which day: time zones (**BL-1225, 0.9.0**)

What the server stores for a `Timestamp` or a `Date` never depends on the time zone of the client machine, of the server, or of
the machine a data directory is restored on. Until this change, text with no offset and a `DateTime` of kind `Unspecified` were read in the
**server's** local zone, and a `Date` was the **UTC** day of the value, so `DateTime.Today` written on a +01:00 machine was stored
as the day before.

| You send | A `Timestamp` column stores | A `Date` column stores |
|---|---|---|
| `"2026-03-01T00:00:00Z"` | that instant | `2026-03-01` |
| `"2026-03-01T00:00:00+01:00"` | the instant, `2026-02-28T23:00:00Z` | `2026-03-01` (the offset is not applied) |
| `"2026-03-01T00:00:00"` or `"2026-03-01 00:00:00"` (no offset) | **UTC**: `2026-03-01T00:00:00Z` | `2026-03-01` |
| `"2026-03-01"` | midnight UTC | `2026-03-01` |
| C# `DateTime` of kind `Utc` | that instant | its date |
| C# `DateTime` of kind `Local` (`DateTime.Now`, `DateTime.Today`) | the instant it names (the client writes the machine's offset) | **its date**: `DateTime.Today` is today |
| C# `DateTime` of kind `Unspecified` (`new DateTime(2026, 3, 1)`, `default`) | **UTC** | its date |
| C# `DateTimeOffset` | its instant | the date on its own clock |
| C# `DateOnly` | midnight UTC of the day | `2026-03-01` |
| `"10:30"` (a time of day, no date) | refused | refused |

- **An instant needs an offset to mean anything beyond UTC.** Text with no offset is UTC, not "local to whoever sent it". Aouda
  does not refuse it, because `"2026-03-01"` is the commonest value a person writes and every `Unspecified` `DateTime` would be refused
  with it, but a client in another zone that means *its* midnight must send the offset, or a `DateTime` that carries one (kind `Local` or `Utc`).
- **A `Date` is a calendar day.** It has no instant, so no offset or kind is applied: the day on the value is the day stored. Send a
  `DateOnly` or `"yyyy-MM-dd"` when you can. A TypeScript `Date` is an instant, so what a `Date` column stores is the **UTC date of the
  instant**: `new Date(2026, 2, 1)` — local midnight — east of UTC is the previous day's `…23:00:00.000Z` and is stored as the previous day. Send the
  string `"2026-03-01"` for a `Date` column from TypeScript.
- **Reading back.** A `Timestamp` is returned as UTC (`DateTimeKind.Utc`). To show it in the client's zone call `.ToLocalTime()`; printing
  `.Date` of the UTC value shows the previous day for a local midnight east of UTC. (**Query-3, next train**) A `Date` is read as a
  `DateOnly` in C#, and as the text `yyyy-MM-dd` in TypeScript; a typed row's `DateTime` property takes the day's midnight UTC, whose
  `.Date` is the day. It was a midnight-UTC `DateTime` in an untyped row.
- **A column-type change from `Timestamp` to `Date`** stores the **UTC** day of each instant: an instant has no day without a zone, and
  UTC is the stored one.
- **A time of day alone is refused** (`"10:30"`, `"10:30:15 PM"`, `"10:30+01:00"`): a parser stamps it with today's date, so what was stored depended on
  the day it was written. Send a date with it.
- **Data stored before this change is not rewritten, and a key built from it does not match the new reading.** A `Date` stored from a `Local` or offset input
  on a server east of UTC is a day early, and a `Timestamp` stored from offset-less text or an `Unspecified` `DateTime` on a non-UTC server is shifted by that
  server's offset. A re-upsert of the same logical value after the upgrade lands on a different key and **creates a new row** beside the old one. Repair the
  table with an `UPDATE` that shifts the affected values (a day for the `Date` rows; the server's offset for the `Timestamp` rows, over the range written before
  the upgrade), or re-load it. A server in UTC is unaffected.
- **Partitioning.** A table partitioned by a time function on a `Timestamp` column cuts by the UTC instant, whatever kind or offset the value carries; on a
  `Date` column by the day on the value. Rows a bulk load already wrote into the neighbouring day's partition from a `Local` or offset value are not moved, and a
  partition-pruned query keeps missing them until they are re-written.
- **Dates written with dots.** A `Date` column reads `01.03.2026` with the table's `culture` (`nb-NO`, `de-DE`: 1 March), as it reads a slash date. A table with no
  `culture` refuses a slash or a dotted date (use ISO `2026-03-01`); a `Timestamp` has no table culture, so it refuses a day-first dotted date always. Year-first
  `2026.03.01` is not ambiguous and is accepted. Before this change the invariant culture read `01.03.2026` as 3 January.

---

## On the wire

- **Insert / upsert:** an ISO-8601 string (`"2026-06-23T14:00:00Z"`, with an offset, or without one — which is **UTC**,
  see [time zones](#which-instant-which-day-time-zones-bl-1225-090)) or an `Int64` **ticks**
  number. Both are accepted; a string is converted to UTC ticks before storage. A boolean or a fractional number is refused.
- **A value in a query spec** (**Query-3, next train**): a `literal` or a `param` beside a `Timestamp` column is ISO-8601 text, read
  exactly as on insert (an offset-less one is UTC); beside a `Date` column it is `yyyy-MM-dd`. A number is typed `Int64` (ADR 0076
  `D-4`: only text takes the type of a `Timestamp` or `Date` operand), not a tick count, so write the text:
  `{"type": "literal", "value": "2026-03-01T00:00:00"}` is `2026-03-01T00:00:00Z`.
- **Column-batch frames:** a `Timestamp` column is 100-ns ticks counted from the **Unix epoch** (`1970-01-01T00:00:00Z`) —
  the stored value minus `621355968000000000`. Both SDKs read it into the same values as from JSON. See
  [HTTP API — column kinds](http-api.md#post-apidatabasesdbquery).
- **A time bucket** (`dateTrunc`, `dateBin`): the value is the bucket's start, a `Timestamp` like any other, so text in a JSON answer.

### In an answer (**Query-3, next train**)

A `Timestamp` in a JSON answer (a `/query` page, a named query's, a batch slot's, a materialized query's, an export as JSON, a
subscription's `snapshot` and `change` rows) is **ISO-8601 text in UTC with a trailing `Z`**, the fraction **as long as the value
needs and at most seven places**, so it is exact to the 100-ns tick. A `Date` is `yyyy-MM-dd`. The answer's `types` names them
`Timestamp` and `Date`. From the `select-expressions-and-dates` golden (`dateTrunc`, `dateBin` and `dateAdd` of a `Timestamp` column):

<!-- golden: select-expressions-and-dates -->
```json
{
  "columns": ["id", "week", "dow", "bin6h", "ageDays", "net", "size", "nextMonth", "idText"],
  "types": ["Int64", "Timestamp", "Int32", "Timestamp", "Int64", "Decimal(38,2)", "String", "Timestamp", "String"],
  "data": [
    [101, 102, 103],
    ["2026-11-23T00:00:00Z", "2026-11-30T00:00:00Z", "2026-11-09T00:00:00Z"],
    [2, 1, 2],
    ["2026-11-24T06:00:00Z", "2026-11-30T12:00:00Z", "2026-11-10T06:00:00Z"],
    [6, 0, 20],
    ["120.00", "75.50", "40.00"],
    ["big", "small", "small"],
    ["2026-12-24T09:00:00Z", "2026-12-30T15:30:00Z", "2026-12-10T08:00:00Z"],
    ["101", "102", "103"]
  ],
  "rowCount": 3
}
```

A value with a sub-second part writes it without trailing zeros: `"2026-11-30T15:30:00.1234567Z"`, `"2026-11-30T15:30:00.5Z"`, and a whole
second has no fraction at all. The text is never in a local zone and never carries an offset.

| Reader | A `Timestamp` | A `Date` |
|---|---|---|
| C# (`Aouda.Client`, `Aouda.Embedded`) | `DateTime` with `Kind = Utc`, exact to the tick | `DateOnly` |
| TypeScript (`@aouda/client`) | the ISO text **as sent**, every place kept (a JS `Date` holds milliseconds, so turning it into one is the application's choice); `ResultColumn.exact()` gives the ticks as a `bigint` | the `yyyy-MM-dd` text |
| HTTP, any other client | the text | the text |

(**Query-3, next train**, maintainer decision `Q3-Q5`) `@aouda/client` keeps text by default and gains a `dates` option, `'text'`
(the default), `'date'` or `'temporal'`, which applies alike to a read, a column-batch frame and a subscription. A
client written for the earlier forms, a tick count for a `Timestamp` and a day count for a `Date`, reads text now: both SDKs refuse a
number in a `Timestamp` or `Date` cell, naming the column, rather than guess a unit.

---

## Storage and pruning

A `Timestamp` column is stored as its `Int64` ticks and encoded like any 64-bit integer column (per-vector constant,
frame-of-reference, delta or run-length encoding, whichever is smallest). Its statistics (minimum, maximum, null count) are
ticks too, and range predicates are compared as exact 64-bit integers — never through a `double`, which cannot tell two
ticks apart above 2^53. Pruning is the scan's `RowGroupClassifier` over each row group's statistics; `SegmentPruner` and its
`LongWindows` path are deleted (**ColumnarRead, 0.3.0**).

---

## Column definition example

```json
{
  "name": "eventTime",
  "type": "Timestamp"
}
```

---

## Server-stamped columns (**NativeClients, 0.4.0**)

A `Timestamp` column declared `derived: { "serverTime": "insert" | "write" }` is stamped by the primary with its own UTC
clock (full tick precision, one reading per write request) and refuses any caller value. See
[Insert transforms — server-time stamp](../guides/insert-transforms.md#server-time-stamp-servertime).

## References

- [HTTP API reference](./http-api.md) — the wire forms of every type.
- [Query-spec values](./http-api.md#data-types) — the value forms in an answer (ADR 0076 wire appendix §2.5).
- `src/Aouda.Engine.Core/Schema/Types.cs` — `DataType.Timestamp` (`Int64` = .NET `DateTime.Ticks`, UTC).
- `src/Aouda.Engine.Core/Util/TimestampConversion.cs` — the shared conversion helpers.
- `src/Aouda.Engine.Core/Util/DateConversion.cs` — the same for a `Date` (the day on the value, **BL-1225**).
- `src/Aouda.Engine.Storage/Query/Scan/RowGroupClassifier.cs` — exact timestamp range pruning (**ColumnarRead, 0.3.0**;
  `SegmentPruner.cs` is deleted).
- `guides/market-data.md` — stock-quote schema design using `Timestamp` columns.
- `guides/time-series.md` — time-series clustering and range queries.
