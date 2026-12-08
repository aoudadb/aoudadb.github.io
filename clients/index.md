---
title: "Clients"
nav_order: 4
has_children: true
---

# Clients

Aouda provides official clients for .NET and TypeScript, plus a raw HTTP/REST API.

| Client | Package | Use case |
|---|---|---|
| **.NET** | `Aouda.Client` (NuGet) — [.NET Client](./dotnet.md) | Server mode — connect from any .NET app. Data you already hold as columns inserts and bulk-loads as a `ColumnBatch` (`ColumnBatchColumn.FromInt64s`, `FromStrings`, `FromTimestamps`, `FromDecimals`, …; `InsertAsync(ColumnBatch)`, `BulkLoadAsync(table, batches)`), written as frames straight from its arrays (**Lead S13, 0.6.0**; see [column batches](./dotnet.md#6-building-column-batches-lead-s13-060)). Inserts (`InsertAsync`, typed and dictionary) travel as a binary column-batch frame once the server advertises it, JSON otherwise (**ColumnarCore S06, 0.2.0**; [HTTP API insert](../reference/http-api.md#post-apidatabasesdbtablesnamerows)); (**BL-980, 0.4.0**) a `415` on a frame is an error (`AoudaException`), not a JSON re-send — up to 0.3.x it re-sent as JSON and stayed on JSON for five minutes (**BL-716, 0.2.0**). A write stream survives a reconnect (**BL-987, 0.4.0**): a write or close during the reconnect waits for the stream to be re-opened on the new connection, and a write already sent when the connection dropped fails with `AoudaConnectionException` — its rows may or may not have been written — while the stream carries on. A .NET `decimal` goes as the frame's `ScaledDecimal` kind, what a `Decimal(p,s)` column stores (**LoadSpeed S13, 0.4.0** — up to 0.3.x it went as the retired 16-byte kind; `ColumnBatchBuilder.SetScaledDecimal` writes the kind directly, **ColumnarCore S13, 0.2.0**), and a `decimal` property declares its column with `[AoudaDecimal(p, s)]` (`Aouda.Abstractions.Attributes`), e.g. `[AoudaDecimal(18, 6)] public decimal Price { get; set; }` — without it `CreateTableAsync<T>()` and the embedded engine refuse the type, naming the property (**LoadSpeed S13, 0.4.0**; see [`Decimal(p,s)`](../guides/schema.md#decimalps-a-decimal-stored-as-a-scaled-integer-columnarcore-s13-020)). Query results come back as column-batch frames too: every query and named-query execute asks for them, reads them into typed columns, and falls back to JSON from an older server; `GetRow`, `ToListAsync`, `ToObjects<T>` and `GetColumn<T>` give the values the JSON answer gives. (**Query-3, next train**) Every value is read at its SDK type on every transport ([values](./dotnet.md#values-in-an-answer)): a `Timestamp` a UTC `DateTime` exact to the tick, a `Date` a `DateOnly`, a `Decimal(p,s)` a `decimal` (`p ≤ 28`) or a `Decimal128`, never through a `double`; a column batch holds a `Decimal(38)` value as frame kind 10 (`FromScaledDecimals128`); and a table subscription is a query spec (`client.SubscribeAsync(spec)`) whose `truncated`, `loaded` and `Ended` notices the client handles ([subscriptions](./dotnet.md#8a-subscriptions-which-listener-takes-which)). (**Query-3, next train**) A read is a query spec: `Query.From(…)` with `Ex` (expressions) and `Agg` (aggregates), run with `QueryAsync(spec)`, `QueryAsync<T>(spec)` or `QueryPagesAsync(spec)`; the grouped and aggregate builders of `RemoteTableQuery` (`GroupBy`, `Sum`, `AggregateAsync()` …) are gone, and a count is `Agg.Count()` ([HTTP API query](../reference/http-api.md#post-apidatabasesdbquery)) |
| **.NET Embedded** | `Aouda.Embedded` (NuGet) | In-process database, no server needed |
| **TypeScript** | `@aouda/client` (npm) — [TypeScript Client](./typescript.md) | Server mode — connect from Node.js, browser, or edge. (**Query-3, next train**) A read is `client.query(table)` with `fx` expressions, `agg` aggregates and `source` / `on` for joins (`build()` gives the query spec, `execute()` runs it, `pages()` follows its cursor); `client.table(name)` is a table's writes. (**Query-3, next train**) A value is its server form, exactly ([values](./typescript.md#values-in-an-answer)): a decimal a string at its scale, a `Timestamp` / `Date` its text, a 64-bit integer past 2^53 − 1 a `bigint`, a non-finite float `NaN` / `±Infinity`; the `dates` option (`'text'`, `'date'` or `'temporal'`) converts a `Timestamp` / `Date` on request; a subscription's `truncated`, `loaded` and `ended` notices are events, and the SDK subscribes again after `ended` ([notices](./typescript.md#subscription-notices)) |
| **HTTP/REST** | Built into every Aouda server | Any language, direct API calls |

The .NET and TypeScript clients expose matching APIs where practical. See [Getting Started](../getting-started/index.md) for connection and first-query examples across all three.

**The query contract is protocol 4** (**Query-3, next train**). Both clients build one request, a query spec, for every read, and an `Aouda.Client` or `@aouda/client` of this train needs a server of this train: a server that has not taken it sends a decimal as a number and a `Timestamp` as ticks, which each client refuses by naming the column (a subscription ends with the error), and a server of this train refuses the retired query body `400 QUERY_FORM_RETIRED`. See [SDK Compatibility](./compatibility.md#the-protocol-version-one-rule).

⚠️ **The .NET packages target `net10.0` from 0.2.0** (**BL-739**) — `Aouda.Client`, `Aouda.Abstractions`, `Aouda.Embedded`, `Aouda.Testing` and the `Aouda.Cli` tool. A `net8.0` application cannot restore them: it stays on 0.1.40 until it retargets. .NET 8 leaves support on 2026-11-10.

For version compatibility across server, SDKs, and Studio, see [SDK Compatibility](./compatibility.md).

## Bulk load from a client

> **Version note.** The two options in this section shipped in `Aouda.Client` 0.1.21 (**BL-404**); they are
> not in `Aouda.Client` 0.1.20 / `@aouda/client` 0.1.19.

Both official clients expose bulk load, and both apply their own deadline to it rather than the
general-purpose request timeout — a `:commit` that seals a million rows cannot honestly finish
inside a deadline chosen for a key lookup.

| Option | Default | Why it exists |
|---|---|---|
| `BulkLoadOptions.RequestTimeout` | 10 minutes | Deadline for each individual bulk-load HTTP call, not for the job. The client-wide `Timeout` (30 s) is sized for point operations. If you pass your own `HttpClient`, its `HttpClient.Timeout` still caps this. |
| `BulkLoadOptions.MaxAppendBytes` | 8 MiB | Maximum serialized size of one `:append` body. Row-count batching alone leaves payload size at the mercy of the row shape; a wide row at the server's advertised 100 000 rows per append crosses ASP.NET's 30 MB body limit, which answers with a body-less `413`. |

**`:append` is not idempotent.** The server writes each accepted row into the session's row
channel before responding, so replaying an append whose response was lost duplicates every row
the first attempt landed. The clients deliberately exclude `:append` from their retry policy;
do not add one of your own. Resume from the durable cursor with the same idempotency key
instead.

**Columnar data loads as column batches** (**Lead S13, 0.6.0**). `Aouda.Client`'s `BulkLoadAsync` also takes
`ColumnBatch`es (a stream, a list or one batch): each is written as frames straight from its arrays, small batches share an
`:append` body and a large one is split across several, and a resume skips rows inside a batch. See
[.NET Client: bulk load](./dotnet.md#7-bulk-load) and the [bulk-load guide](../guides/bulk-load.md#column-batches-c-lead-s13-060).

**Tables with derived columns need a transform intent.** Pass exactly one of `applyTransforms`
or `preTransformed`. See [HTTP API — Bulk Load](../reference/http-api.md#bulk-load-api) and the
[bulk-load guide](../guides/bulk-load.md).
