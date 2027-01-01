---
title: "Query Execution"
nav_order: 1
parent: "Guides"
---

# Query Execution

One request shape reads Aouda. `POST /api/databases/{db}/query` takes a **query spec**: the sources to read (`from`, `joins`),
the rows to keep (`where`), an optional grouping (`group`, `having`), the columns to answer (`select`, `distinct`), their order
and the page to return (`orderBy`, `offset` or `after`, `limit`). The answer is column arrays.

The same spec is the body of every other read: the branch route, a named query's definition, a subscription's `spec` and a
materialized query's `spec` each take it, or a stated restriction of it ([Named queries](named-queries.md),
[Real-time streaming](real-time.md), [Materialized queries](materialized.md)). What you learn here carries over to all of
them. The exact members, codes and value forms are in the
[HTTP reference](../reference/http-api.md#post-apidatabasesdbquery); this guide shows what a query can do.

Every example below is one of the wire contract's tested request and answer pairs, on its small fixture tables
(`customers`, `orders` and `regions`; `trades` and `instruments`). The same query follows in C# (`Query.From(…)`, `Ex`,
`Agg`; `Aouda.Client` and `Aouda.Embedded` share the builder) and in TypeScript (`client.query(…)`, `fx`, `agg`).

## What one query can do

The members run in this order. Every one but `database` and `from` is optional.

| Member | What it does |
|---|---|
| `database` | The database; it must be the route's `{db}` (`MISSING_DATABASE` when absent). |
| `from` | The first source: `{table, as?, filter?, crossPartitionAccess?}`. A table, or a materialized query's result by its name. |
| `joins` | Up to 8 joins, written left to right: `inner` (the default), `left`, `right`, `full`, `cross`, `semi`, `anti`. |
| `where` | A Bool expression over every source's columns. |
| `group` | `by` (the group keys) with `aggregates`, or with `pick` (keep `n` whole rows per group). |
| `having` | A Bool expression over the group's outputs. Needs `group.aggregates`. |
| `select` | The output columns, `[{expr, as?}]`. Absent: every column (the default projection, below). |
| `distinct` | One row per distinct output row. |
| `orderBy` | `[{expr, descending?}]`, at most 8 keys. |
| `offset`, `limit`, `after` | The page: a skip, a size (default 1000, at most 10000), or the cursor of the previous page. |
| `params` | The values of the `param` nodes the spec uses. |

A condition or a value is an **expression**: a node with a `type` (`literal`, `colRef`, `param`, `arithmetic`, `coalesce`,
`conditional`, `call`). Comparisons and logic are `call` nodes (`eq`, `gt`, `and`, `not`, `isNull`, …), so one grammar serves
`where`, `on`, `having`, `select`, `orderBy` and an aggregate's argument.

## Reading a table

`select` absent is the **default projection**: with one source, every column in catalog order under its own name. The rows come
back in no stated order unless the spec has an `orderBy`.

<!-- golden: from-default-projection -->
```json
{
  "database": "shop",
  "from": {"table": "regions"},
  "orderBy": [{"expr": {"type": "colRef", "col": "id"}}]
}
```

<!-- golden: from-default-projection -->
```json
{
  "columns": ["id", "name"],
  "types": ["Int64", "String"],
  "data": [[1, 2, 3, 4], ["North", "South", "East", "West"]],
  "rowCount": 4
}
```

The same query from C# and TypeScript:

```csharp
using Aouda.Abstractions.Query;
using static Aouda.Abstractions.Query.Ex;

var result = await client.QueryAsync(
    Query.From("regions")
        .OrderBy(Col("id").Asc())
        .Build());
```

```typescript
import { fx } from '@aouda/client';

const result = await client.query('regions')
  .orderBy(fx.col('id'))
  .execute();
```

`Build()` takes the client's database unless you name one. Both builders are immutable: every method returns a new builder, so
a half-built query can be kept and extended.

## Filtering with `where`

A `where` keeps a row only when it is TRUE. A comparison with a null operand is UNKNOWN, and an UNKNOWN row is not kept, so
`not(eq(tier, 'gold'))` does not keep a customer whose `tier` is null (customer 2 here):

<!-- golden: where-three-valued -->
```json
{
  "database": "shop",
  "from": {"table": "customers"},
  "where": {
    "type": "call",
    "fn": "not",
    "args": [{"type": "call", "fn": "eq", "args": [{"type": "colRef", "col": "tier"}, {"type": "literal", "value": "gold"}]}]
  },
  "select": [{"expr": {"type": "colRef", "col": "id"}}, {"expr": {"type": "colRef", "col": "tier"}}],
  "orderBy": [{"expr": {"type": "colRef", "col": "id"}}]
}
```

<!-- golden: where-three-valued -->
```json
{
  "columns": ["id", "tier"],
  "types": ["Int64", "String"],
  "data": [[3, 5], ["silver", "silver"]],
  "rowCount": 2
}
```

```csharp
Query.From("customers")
    .Where(Not(Eq(Col("tier"), Literal("gold"))))
    .Select(Col("id"), Col("tier"))
    .OrderBy(Col("id").Asc())
    .Build()
```

```typescript
client.query('customers')
  .where(fx.not(fx.eq(fx.col('tier'), fx.lit('gold'))))
  .select(fx.col('id'), fx.col('tier'))
  .orderBy(fx.col('id'))
  .execute()
```

`and` and `or` follow the same three-valued logic, so a row is kept only when the whole predicate is TRUE. To find nulls, use
`isNull` or `isNotNull`: comparing with a `null` literal is refused, `400 QUERY_NULL_COMPARISON` ("use isNull / isNotNull").

<!-- golden: where-is-null (the where member) -->
```json
{"where": {"type": "call", "fn": "isNull", "args": [{"type": "colRef", "col": "tier"}]}}
```

The calls a `where` can use:

| Group | `fn` |
|---|---|
| Comparison | `eq`, `ne`, `gt`, `gte`, `lt`, `lte`. Strings compare by code point, case-sensitive, with no locale. A `Date` against a `Timestamp` compares as midnight UTC. |
| Logic | `and`, `or`, `not`. |
| Null tests | `isNull`, `isNotNull`. |
| Lists and patterns | `in`, `nin` (the probe, then the values, or one `param` bound to an array), `like` (`%` any run, `_` one character, `\` escapes). |
| Case | `"ignoreCase": true` on `eq`, `ne`, `in`, `nin` and `like` over strings: an ordinal comparison that ignores case. |
| Text | `upper`, `lower`, `trim`, `concat`, `substring`. |
| Numbers | `round`, `roundTo`, `abs`, `min`, `max` (of two or more), `cast`, and `arithmetic` nodes (`+ - * /`). |
| Dates | `dateTrunc`, `dateBin`, `datePart`, `dateAdd`, `dateDiff`, `now()`. All in UTC. `now()` is read once per query. |
| Choice | `coalesce`, `conditional` (`when` / `then` / `else`) and `if`. |

<!-- golden: where-in-ignore-case (the where member) -->
```json
{
  "where": {
    "type": "call",
    "fn": "in",
    "args": [{"type": "colRef", "col": "tier"}, {"type": "literal", "value": "GOLD"}],
    "ignoreCase": true
  }
}
```

An error in one row is a null in that row, never a failed query: a division by zero, an overflow, a `cast` that does not fit and
a date out of range make the value null, and a predicate that meets one is UNKNOWN for that row.

### A filter on one source

A source's `filter` is a predicate on that source alone, applied as it is read, before any join. On the null-supplying side of an
outer join it removes rows from that side, not from the result:

<!-- golden: source-filter -->
```json
{
  "database": "shop",
  "from": {
    "table": "customers",
    "filter": {"type": "call", "fn": "eq", "args": [{"type": "colRef", "col": "tier"}, {"type": "literal", "value": "gold"}]}
  },
  "select": [{"expr": {"type": "colRef", "col": "id"}}, {"expr": {"type": "colRef", "col": "name"}}],
  "orderBy": [{"expr": {"type": "colRef", "col": "id"}}]
}
```

<!-- golden: source-filter -->
```json
{
  "columns": ["id", "name"],
  "types": ["Int64", "String"],
  "data": [[1, 4], ["Ada", "Di"]],
  "rowCount": 2
}
```

### Parameters

A `param` node stands for a literal in any stage, and for `limit` and `offset`. The spec's `params` object binds it. A value
that is an array is an `in` list. A parameter takes its type from where it is used, as a literal does. A parameter with no value
is `400 QUERY_PARAM_UNBOUND`, and a value no node uses is `400 QUERY_PARAM_UNUSED`, so a misspelt name never silently widens a
query. A parameter binds a value, never a column, table or function name.

<!-- golden: params-ad-hoc -->
```json
{
  "database": "shop",
  "from": {"table": "customers"},
  "where": {
    "type": "call",
    "fn": "and",
    "args": [
      {"type": "call", "fn": "eq", "args": [{"type": "colRef", "col": "tier"}, {"type": "param", "name": "t"}]},
      {"type": "call", "fn": "in", "args": [{"type": "colRef", "col": "regionId"}, {"type": "param", "name": "rs"}]}
    ]
  },
  "select": [{"expr": {"type": "colRef", "col": "id"}}],
  "orderBy": [{"expr": {"type": "colRef", "col": "id"}}],
  "params": {"t": "silver", "rs": [1, 3]}
}
```

<!-- golden: params-ad-hoc -->
```json
{
  "columns": ["id"],
  "types": ["Int64"],
  "data": [[3, 5]],
  "rowCount": 2
}
```

```csharp
Query.From("customers")
    .Where(And(
        Eq(Col("tier"), Param("t")),
        In(Col("regionId"), Param("rs"))))
    .Select(Col("id"))
    .OrderBy(Col("id").Asc())
    .Param("t", "silver")
    .Param("rs", new long[] { 1, 3 })
    .Build()
```

```typescript
client.query('customers')
  .where(fx.and(
    fx.eq(fx.col('tier'), fx.param('t')),
    fx.in(fx.col('regionId'), fx.param('rs'))))
  .select(fx.col('id'))
  .orderBy(fx.col('id'))
  .params({ t: 'silver', rs: [1, 3] })
  .execute()
```

## Computed columns

A `select` item is `{expr, as}`. The expression can be a column, arithmetic, a function, `coalesce` or a `conditional`; a
bare `colRef` needs no `as` and takes its column's name, anything else needs one. Two outputs whose names are equal, ignoring
case, are refused (`QUERY_OUTPUT_NAME_DUPLICATE`; `QUERY_OUTPUT_NAME_REQUIRED` for a missing `as`). Each output has a static
type, so the answer's `types` is exact even when no row matches: integers widen to `Int64`, a float makes a `Double`, and a
decimal with a decimal or an integer is a `Decimal(38, s)`.

<!-- golden: select-expressions-and-dates (cut down) -->
```json
{
  "database": "shop",
  "from": {"table": "orders"},
  "where": {"type": "call", "fn": "lte", "args": [{"type": "colRef", "col": "id"}, {"type": "literal", "value": 103}]},
  "select": [
    {"expr": {"type": "colRef", "col": "id"}},
    {
      "expr": {
        "type": "call",
        "fn": "dateTrunc",
        "args": [{"type": "literal", "value": "week"}, {"type": "colRef", "col": "placedAt"}]
      },
      "as": "week"
    },
    {
      "expr": {
        "type": "arithmetic",
        "op": "-",
        "left": {"type": "colRef", "col": "amount"},
        "right": {"type": "coalesce", "args": [{"type": "colRef", "col": "discount"}, {"type": "literal", "value": 0}]}
      },
      "as": "net"
    },
    {
      "expr": {
        "type": "conditional",
        "when": {"type": "call", "fn": "gt", "args": [{"type": "colRef", "col": "amount"}, {"type": "literal", "value": 100}]},
        "then": {"type": "literal", "value": "big"},
        "else": {"type": "literal", "value": "small"}
      },
      "as": "size"
    }
  ],
  "orderBy": [{"expr": {"type": "colRef", "col": "id"}}]
}
```

<!-- golden: select-expressions-and-dates (cut down) -->
```json
{
  "columns": ["id", "week", "net", "size"],
  "types": ["Int64", "Timestamp", "Decimal(38,2)", "String"],
  "data": [
    [101, 102, 103],
    ["2026-11-23T00:00:00Z", "2026-11-30T00:00:00Z", "2026-11-09T00:00:00Z"],
    ["120.00", "75.50", "40.00"],
    ["big", "small", "small"]
  ],
  "rowCount": 3
}
```

```csharp
Query.From("orders")
    .Where(Lte(Col("id"), Literal(103)))
    .Select(
        Col("id"),
        DateTrunc("week", Col("placedAt")).As("week"),
        Sub(Col("amount"), Coalesce(Col("discount"), Literal(0))).As("net"),
        Conditional(Gt(Col("amount"), Literal(100)), Literal("big"), Literal("small")).As("size"))
    .OrderBy(Col("id").Asc())
    .Build()
```

```typescript
client.query('orders')
  .where(fx.lte(fx.col('id'), fx.lit(103)))
  .select(
    fx.col('id'),
    fx.dateTrunc('week', fx.col('placedAt')).as('week'),
    fx.sub(fx.col('amount'), fx.coalesce(fx.col('discount'), fx.lit(0))).as('net'),
    fx.cond(fx.gt(fx.col('amount'), fx.lit(100)), fx.lit('big'), fx.lit('small')).as('size'))
  .orderBy(fx.col('id'))
  .execute()
```

An expression is legal in a `select` beside joins, groups and `distinct`, and an `orderBy` key can name a `select` output or be
an expression of its own. A computed value is not stored: it exists in the answer only.

## Joins

A join names its `type`, the `source` it adds (a table with its own `as` and `filter`) and the `on` pairs: each pair's `left`
is an expression over the sources before the join and its `right` an expression over the joined source. Keys must be
comparable types (`400 JOIN_KEY_TYPE_MISMATCH`), and a pair that names the wrong side is `QUERY_JOIN_KEY_SIDE`. A null key
never matches. Joins associate left to right in the order written.

| `type` | Keeps |
|---|---|
| `inner` | The pairs that match. |
| `left`, `right`, `full` | The matched pairs, and the unmatched rows of the left side, the right side, or both (`full`), with nulls for the other side. |
| `cross` | Every pair (no `on`). Refused when it would emit more than 10 000 000 pairs: `QUERY_CROSS_JOIN_TOO_LARGE`. |
| `semi` | A left row that has at least one match, once. |
| `anti` | A left row that has none, a null key included. |

A `semi` or `anti` source adds no columns: it can be named only in its own `filter` and `on`, and a `select` that names it is
`QUERY_SOURCE_NOT_IN_SCOPE`.

<!-- golden: join-left -->
```json
{
  "database": "shop",
  "from": {"table": "customers", "as": "c"},
  "joins": [
    {
      "type": "left",
      "source": {"table": "regions", "as": "r"},
      "on": [
        {
          "left": {"type": "colRef", "col": "regionId", "source": "c"},
          "right": {"type": "colRef", "col": "id", "source": "r"}
        }
      ]
    }
  ],
  "select": [
    {"expr": {"type": "colRef", "col": "name", "source": "c"}},
    {"expr": {"type": "colRef", "col": "name", "source": "r"}, "as": "region"}
  ],
  "orderBy": [{"expr": {"type": "colRef", "col": "id", "source": "c"}}]
}
```

<!-- golden: join-left -->
```json
{
  "columns": ["name", "region"],
  "types": ["String", "String"],
  "data": [["Ada", "Bo", "Cy", "Di", "Ed"], ["North", "South", "North", null, "East"]],
  "rowCount": 5
}
```

Customer 4 has no region, so its `region` is null. Name a column's source with `colRef.source` (the alias) and an alias must be
unique: an unqualified column that two sources both have is `QUERY_COLUMN_AMBIGUOUS`. Without a `select`, a join answers the
columns of every source that contributes columns, in source order, each named `<alias>.<column>` (`c.id`, `c.name`, …, `r.id`,
`r.name`).

```csharp
Query.From("customers", "c")
    .LeftJoin(Source.Table("regions", "r"), On(Col("regionId", "c"), Col("id", "r")))
    .Select(Col("name", "c"), Col("name", "r").As("region"))
    .OrderBy(Col("id", "c").Asc())
    .Build()
```

```typescript
import { fx, on, source } from '@aouda/client';

client.query(source('customers', 'c'))
  .leftJoin(source('regions', 'r'), on(fx.col('regionId', 'c'), fx.col('id', 'r')))
  .select(fx.col('name', 'c'), fx.col('name', 'r').as('region'))
  .orderBy(fx.col('id', 'c'))
  .execute()
```

A `semi` join answers "customers with an order this week" without repeating a customer for each order; the source's `filter`
holds the week (the `joins` and `params` members of that query; `from` is `customers` as `c`, and `select` is `id` and `name`):

<!-- golden: join-semi (the joins and params members) -->
```json
{
  "joins": [
    {
      "type": "semi",
      "source": {
        "table": "orders",
        "as": "o",
        "filter": {"type": "call", "fn": "gte", "args": [{"type": "colRef", "col": "placedAt"}, {"type": "param", "name": "weekStart"}]}
      },
      "on": [
        {
          "left": {"type": "colRef", "col": "id", "source": "c"},
          "right": {"type": "colRef", "col": "customerId", "source": "o"}
        }
      ]
    }
  ],
  "params": {"weekStart": "2026-11-30T00:00:00Z"}
}
```

<!-- golden: join-semi -->
```json
{
  "columns": ["id", "name"],
  "types": ["Int64", "String"],
  "data": [[1, 3], ["Ada", "Cy"]],
  "rowCount": 2
}
```

A `where` over a join names both sources (`where-after-join`: `status` of `o`, `tier` of `c`). The same table twice is two
sources with two aliases, which is how a dimension is joined in two roles.

## Groups, aggregates and `having`

`group.by` lists the keys, each `{expr, as?}`, and `group.aggregates` the aggregates, each `{fn, arg?, as, orderBy?, fraction?}`
(`orderBy` for `first` / `last` only, which need it; `fraction` for `percentile` / `percentileDisc` only); `as` is
required, there is no derived name. The answer is the keys, then the aggregates, in the order written. A `having` is a
predicate over those outputs, and with no `select` the answer is the outputs as they are:

<!-- golden: group-having -->
```json
{
  "database": "shop",
  "from": {"table": "orders"},
  "group": {
    "by": [{"expr": {"type": "colRef", "col": "customerId"}}],
    "aggregates": [{"fn": "count", "as": "orders"}, {"fn": "sum", "arg": {"type": "colRef", "col": "amount"}, "as": "total"}]
  },
  "having": {"type": "call", "fn": "gt", "args": [{"type": "colRef", "col": "total"}, {"type": "literal", "value": 100}]},
  "orderBy": [{"expr": {"type": "colRef", "col": "total"}, "descending": true}]
}
```

<!-- golden: group-having -->
```json
{
  "columns": ["customerId", "orders", "total"],
  "types": ["Int64", "Int64", "Decimal(38,2)"],
  "data": [[3, 1], [2, 2], ["233.25", "200.50"]],
  "rowCount": 2
}
```

```csharp
Query.From("orders")
    .GroupBy(Col("customerId"))
    .Aggregate(Agg.Count().As("orders"), Agg.Sum(Col("amount")).As("total"))
    .Having(Gt(Col("total"), Literal(100)))
    .OrderBy(Col("total").Desc())
    .Build()
```

```typescript
import { agg, desc, fx } from '@aouda/client';

client.query('orders')
  .groupBy(fx.col('customerId'))
  .aggregate(agg.count().as('orders'), agg.sum(fx.col('amount')).as('total'))
  .having(fx.gt(fx.col('total'), fx.lit(100)))
  .orderBy(desc(fx.col('total')))
  .execute()
```

`limit` counts groups. Null is a value: every row whose key is null forms one group, and it sorts last in an ascending order.
After a `group` with `aggregates`, `select`, `having` and `orderBy` name the group's outputs, not the source's columns
(`QUERY_COLUMN_NOT_GROUPED` otherwise).

| `fn` | `arg` | Answer |
|---|---|---|
| `count` | none (rows) or any expression (its non-nulls) | `Int64`, never null |
| `countDistinct` | any but arrays and vectors | `Int64` |
| `sum` | a number | `Int64` for integers (`UInt64` for `UInt64`), `Decimal(38, s)` for a decimal, `Double` for a float; exact, and a total outside the type is `400 QUERY_AGGREGATE_OVERFLOW` |
| `avg`, `stddev`, `stddevPop`, `median` | a number | `Double` |
| `min`, `max` | a number, `String`, `Timestamp`, `Date` | the input's type |
| `first`, `last` | any but arrays and vectors; **needs `orderBy`** | the input's type, at the least or greatest order key |
| `percentile`, `percentileDisc` | a number (`percentileDisc` also `String`, `Timestamp`, `Date`); `fraction` in 0..1 | `Double`; the input's type |

An aggregate ignores nulls. Over no non-null value `count` and `countDistinct` answer 0 and every other aggregate null. An
aggregate's `arg` is any expression (`sum(price * qty)`). A function a type does not take is `QUERY_AGGREGATE_INVALID`.

### Counting

There is no count route. A count is an aggregate over one group: `group` with `aggregates` and no `by`.

<!-- golden: group-global-count -->
```json
{
  "database": "shop",
  "from": {"table": "orders"},
  "where": {"type": "call", "fn": "eq", "args": [{"type": "colRef", "col": "status"}, {"type": "literal", "value": "paid"}]},
  "group": {"aggregates": [{"fn": "count", "as": "count"}]}
}
```

<!-- golden: group-global-count -->
```json
{
  "columns": ["count"],
  "types": ["Int64"],
  "data": [[5]],
  "rowCount": 1
}
```

```csharp
Query.From("orders")
    .Where(Eq(Col("status"), Literal("paid")))
    .Aggregate(Agg.Count().As("count"))
    .Build()
```

```typescript
client.query('orders')
  .where(fx.eq(fx.col('status'), fx.lit('paid')))
  .aggregate(agg.count().as('count'))
  .execute()
```

### The latest row per key

`group.pick` keeps whole rows instead of aggregating them: the first `n` rows (default 1) of each group in `pick.orderBy`.
The latest order of each customer is `pick` with `n` 1 over `placedAt` descending; a row whose first order key is null is no
candidate. `select` and `orderBy` after a `pick` name the picked rows' columns.

<!-- golden: group-pick-latest -->
```json
{
  "database": "shop",
  "from": {"table": "orders"},
  "group": {
    "by": [{"expr": {"type": "colRef", "col": "customerId"}}],
    "pick": {"orderBy": [{"expr": {"type": "colRef", "col": "placedAt"}, "descending": true}], "n": 1}
  },
  "select": [{"expr": {"type": "colRef", "col": "id"}}, {"expr": {"type": "colRef", "col": "customerId"}}],
  "orderBy": [{"expr": {"type": "colRef", "col": "customerId"}}]
}
```

<!-- golden: group-pick-latest -->
```json
{
  "columns": ["id", "customerId"],
  "types": ["Int64", "Int64"],
  "data": [[102, 103, 107, 106, 105], [1, 2, 3, 5, null]],
  "rowCount": 5
}
```

```csharp
Query.From("orders")
    .GroupBy(Col("customerId"))
    .Pick(1, Col("placedAt").Desc())
    .Select(Col("id"), Col("customerId"))
    .OrderBy(Col("customerId").Asc())
    .Build()
```

```typescript
client.query('orders')
  .groupBy(fx.col('customerId'))
  .pick(1, desc(fx.col('placedAt')))
  .select(fx.col('id'), fx.col('customerId'))
  .orderBy(fx.col('customerId'))
  .execute()
```

`n` can be up to 10000: the top two orders of each customer by amount is `pick` with `n` 2 over `amount` descending
(`group-pick-top-n`). A row whose key is null forms a group of its own, as it does under `aggregates`.

### Joins and groups together

A join, a filter, a grouping and a computed output are one query. This is the volume-weighted average price of each sector for
each day: `trades` joined to `instruments`, grouped by sector and day (`dateTrunc`), with the average computed in the `select`
from the two sums.

<!-- golden: join-aggregate-vwap -->
```json
{
  "database": "derive",
  "from": {"table": "trades", "as": "t"},
  "joins": [
    {
      "type": "inner",
      "source": {"table": "instruments", "as": "i"},
      "on": [
        {
          "left": {"type": "colRef", "col": "instrumentId", "source": "t"},
          "right": {"type": "colRef", "col": "id", "source": "i"}
        }
      ]
    }
  ],
  "where": {
    "type": "call",
    "fn": "gte",
    "args": [{"type": "colRef", "col": "ts", "source": "t"}, {"type": "param", "name": "since"}]
  },
  "group": {
    "by": [
      {"expr": {"type": "colRef", "col": "sector", "source": "i"}, "as": "sector"},
      {
        "expr": {
          "type": "call",
          "fn": "dateTrunc",
          "args": [{"type": "literal", "value": "day"}, {"type": "colRef", "col": "ts", "source": "t"}]
        },
        "as": "day"
      }
    ],
    "aggregates": [
      {
        "fn": "sum",
        "arg": {
          "type": "arithmetic",
          "op": "*",
          "left": {"type": "colRef", "col": "price"},
          "right": {"type": "colRef", "col": "qty"}
        },
        "as": "notional"
      },
      {"fn": "sum", "arg": {"type": "colRef", "col": "qty"}, "as": "volume"}
    ]
  },
  "select": [
    {"expr": {"type": "colRef", "col": "sector"}},
    {"expr": {"type": "colRef", "col": "day"}},
    {
      "expr": {
        "type": "arithmetic",
        "op": "/",
        "left": {"type": "colRef", "col": "notional"},
        "right": {"type": "colRef", "col": "volume"}
      },
      "as": "vwap"
    }
  ],
  "orderBy": [{"expr": {"type": "colRef", "col": "day"}}, {"expr": {"type": "colRef", "col": "sector"}}],
  "params": {"since": "2026-11-01T00:00:00Z"}
}
```

<!-- golden: join-aggregate-vwap -->
```json
{
  "columns": ["sector", "day", "vwap"],
  "types": ["String", "Timestamp", "Decimal(38,6)"],
  "data": [
    ["Energy", "Tech", "Energy", "Tech", null],
    [
      "2026-11-02T00:00:00Z",
      "2026-11-02T00:00:00Z",
      "2026-11-03T00:00:00Z",
      "2026-11-03T00:00:00Z",
      "2026-11-03T00:00:00Z"
    ],
    ["50.000000", "111.400000", "51.000000", "101.000000", "150.000000"]
  ],
  "rowCount": 5
}
```

The `vwap` column is a `Decimal(38,6)`: an exact decimal from two exact sums, answered as a string at its scale. A trade
of an instrument with no sector forms a group of its own (a null `sector`), which sorts last.

```csharp
var since = new DateTime(2026, 11, 1, 0, 0, 0, DateTimeKind.Utc);

Query.From("trades", "t")
    .InnerJoin(Source.Table("instruments", "i"), On(Col("instrumentId", "t"), Col("id", "i")))
    .Where(Gte(Col("ts", "t"), Param("since")))
    .GroupBy(Col("sector", "i").As("sector"), DateTrunc("day", Col("ts", "t")).As("day"))
    .Aggregate(
        Agg.Sum(Mul(Col("price"), Col("qty"))).As("notional"),
        Agg.Sum(Col("qty")).As("volume"))
    .Select(Col("sector"), Col("day"), Div(Col("notional"), Col("volume")).As("vwap"))
    .OrderBy(Col("day").Asc(), Col("sector").Asc())
    .Param("since", since)
    .Build()
```

```typescript
client.query(source('trades', 't'))
  .innerJoin(source('instruments', 'i'), on(fx.col('instrumentId', 't'), fx.col('id', 'i')))
  .where(fx.gte(fx.col('ts', 't'), fx.param('since')))
  .groupBy(fx.col('sector', 'i').as('sector'), fx.dateTrunc('day', fx.col('ts', 't')).as('day'))
  .aggregate(
    agg.sum(fx.mul(fx.col('price'), fx.col('qty'))).as('notional'),
    agg.sum(fx.col('qty')).as('volume'))
  .select(fx.col('sector'), fx.col('day'), fx.div(fx.col('notional'), fx.col('volume')).as('vwap'))
  .orderBy(fx.col('day'), fx.col('sector'))
  .param('since', '2026-11-01T00:00:00Z')
  .execute()
```

## Distinct, order and ties

`distinct` keeps one row per distinct output row; two nulls are equal. With `distinct`, an `orderBy` may name only the outputs
(`QUERY_COLUMN_NOT_GROUPED` otherwise: one distinct row can stand for source rows with different values of another column).

<!-- golden: distinct -->
```json
{
  "database": "shop",
  "from": {"table": "customers"},
  "select": [{"expr": {"type": "colRef", "col": "tier"}}],
  "distinct": true,
  "orderBy": [{"expr": {"type": "colRef", "col": "tier"}}]
}
```

<!-- golden: distinct -->
```json
{
  "columns": ["tier"],
  "types": ["String"],
  "data": [["gold", "silver", null]],
  "rowCount": 3
}
```

An `orderBy` key is any expression of an orderable type (not `Guid`, an array or a vector: `QUERY_EXPR_TYPE`), with
`descending` defaulting to `false`:

- **Null is the largest value**: last ascending, first descending. A `Double` NaN sorts above every number and below null, and
  strings order by code point.
- **Ties are broken**, so every order is total: after the keys you wrote, the server orders by each contributing source's
  primary key (the group keys after a `group`; every output after a `distinct`). Two reads of one snapshot answer one order, and a
  page boundary never splits a tie differently on two pages.
- **Without an `orderBy` the order is unspecified.** A query that needs an order writes one, a grouped result's included.

<!-- golden: order-by-nulls-ascending -->
```json
{
  "database": "shop",
  "from": {"table": "customers"},
  "select": [{"expr": {"type": "colRef", "col": "id"}}, {"expr": {"type": "colRef", "col": "tier"}}],
  "orderBy": [{"expr": {"type": "colRef", "col": "tier"}}]
}
```

<!-- golden: order-by-nulls-ascending -->
```json
{
  "columns": ["id", "tier"],
  "types": ["Int64", "String"],
  "data": [[1, 4, 3, 5, 2], ["gold", "gold", "silver", "silver", null]],
  "rowCount": 5
}
```

## Pages

`limit` is the size of the page: 1000 when omitted, `1..10000`. A `limit` of 0, a negative one or one past 10000 is refused,
`400 QUERY_LIMIT_OUT_OF_RANGE` (it is not capped, and 0 is not "unlimited"). `limit` and `offset` may be `param` nodes.

**`offset`** skips rows and needs an `orderBy` (`QUERY_STAGE_INVALID` otherwise: without an order the rows skipped are
unspecified). `offset + limit` may not pass `Aouda:Query:MaxResultRows` (1 000 000).

<!-- golden: page-offset -->
```json
{
  "database": "shop",
  "from": {"table": "regions"},
  "orderBy": [{"expr": {"type": "colRef", "col": "id"}}],
  "offset": 1,
  "limit": 2
}
```

<!-- golden: page-offset -->
```json
{
  "columns": ["id", "name"],
  "types": ["Int64", "String"],
  "data": [[2, 3], ["South", "East"]],
  "rowCount": 2,
  "nextCursor": "<cursor>"
}
```

**`after`** continues from the previous page. When the order lets a query page and more rows follow, the answer carries
`nextCursor`; send it back as `after` with the same query. A page with no `nextCursor` is the last one.

<!-- golden: page-after-1 -->
```json
{
  "database": "shop",
  "from": {"table": "regions"},
  "select": [{"expr": {"type": "colRef", "col": "name"}}],
  "orderBy": [{"expr": {"type": "colRef", "col": "name"}}],
  "limit": 2
}
```

<!-- golden: page-after-1 -->
```json
{
  "columns": ["name"],
  "types": ["String"],
  "data": [["East", "North"]],
  "rowCount": 2,
  "nextCursor": "<cursor>"
}
```

The second page, with `after` the first page's `nextCursor`:

<!-- golden: page-after-2 (after is the first page's nextCursor) -->
```json
{
  "database": "shop",
  "from": {"table": "regions"},
  "select": [{"expr": {"type": "colRef", "col": "name"}}],
  "orderBy": [{"expr": {"type": "colRef", "col": "name"}}],
  "limit": 2,
  "after": "<cursor>"
}
```

<!-- golden: page-after-2 -->
```json
{
  "columns": ["name"],
  "types": ["String"],
  "data": [["South", "West"]],
  "rowCount": 2
}
```

```csharp
var pages = Query.From("regions")
    .Select(Col("name"))
    .OrderBy(Col("name").Asc())
    .Limit(2);

var first = await client.QueryAsync(pages.Build());
var second = await client.QueryAsync(pages.After(first.NextCursor!).Build());

// every page, following nextCursor until there is none
await foreach (var page in client.QueryPagesAsync(pages.Build())) { /* … */ }
```

```typescript
for await (const page of client.query('regions').select(fx.col('name')).orderBy(fx.col('name')).limit(2).pages()) {
  handle(page.rows);   // each page's nextCursor is the next request's `after`
}
// one page at a time: client.query(…).execute() returns nextCursor; .after(cursor) continues from it
```

A spec **can page** when it has an `orderBy` and its total order names one row on every snapshot: every contributing source
has a `Strict` primary key, or the spec has a `group` with `aggregates` (the group keys are unique), or a `distinct`. A spec
that cannot page (no order, or a `BestEffort` or `Recent` key, or no key at all) never carries a `nextCursor`. A page of it
that `limit` cut carries the warning `QUERY_PAGE_CUT` instead, and `after` on it is `400 QUERY_STAGE_INVALID`; page it with
`offset`. Here is `ticks`, whose primary key is `BestEffort`, read in `id` order with a `limit` of 2 (the answer, with no `nextCursor`):

<!-- golden: page-cannot-page -->
```json
{
  "columns": ["id", "sym"],
  "types": ["Int64", "String"],
  "data": [[1, 2], ["A", "B"]],
  "rowCount": 2,
  "warnings": [
    {
      "code": "QUERY_PAGE_CUT",
      "message": "More rows matched than this page holds; page with an orderBy over keyed sources, or with offset."
    }
  ]
}
```

What a page sequence guarantees:

- Each page is its own read of its own snapshot. A row that exists, with order keys that do not change, from the first page to
  the last is shown exactly once. A row inserted after the cursor is shown, one inserted before it is not, and a row whose order
  key changes between two pages can be shown twice or not at all. A client that needs one consistent set reads it in one request
  (up to 10000 rows), or as a subscription's snapshot.
- A cursor is opaque and sealed: it is valid for the query that issued it (its spec and parameters), the caller, the database,
  and the rows the caller may read, and for `Aouda:Query:CursorLifetime` (24 hours). Another query, another caller, a changed
  row rule or an old cursor is `400 QUERY_CURSOR_INVALID`; start again from the first page. `after` and `offset > 0` together
  are `QUERY_STAGE_INVALID`.
- A frame answer carries the cursor in the response header `X-Aouda-Next-Cursor`.

A read of more than 10000 rows pages with `after`. To move a whole table, export it as column-batch frames:
`POST /api/databases/{db}/tables/{name}/export` ([reference](../reference/http-api.md)).

## The answer

A `200` is one JSON object of column arrays:

| Member | Meaning |
|---|---|
| `columns`, `types` | Each output's name and its static type (`Int64`, `String`, `Boolean`, `Timestamp`, `Decimal(38,2)`, …). |
| `data` | One array per column, in the order of `columns`. |
| `rowCount` | Rows in this page. |
| `nextCursor` | The cursor of the next page, when there is one (above). |
| `warnings` | `QUERY_PAGE_CUT` when a page that cannot page was cut by `limit`. |
| `stats` | `rowsScanned`, `rowsReturned`, `segmentsAccessed`, `executionMs`; `routedTo` when a materialized result answered; `spilledBytes` when a join or (**MemExact, next train**) a group or a distinct spilled. |
| `token` | A consistency token for read-your-writes. |

Values are written in one form each ([the reference](../reference/http-api.md#post-apidatabasesdbquery) has them all): an integer is
a number; a **decimal is a string** with exactly its scale (`"187.5000"`); a `Timestamp` is ISO 8601 text in UTC with a `Z` and up to
seven fraction places (`"2026-11-30T15:30:00.1234567Z"`); a `Date` is `yyyy-MM-dd`; a float that is not finite is the string
`"NaN"`, `"Infinity"` or `"-Infinity"`; a null is `null`. The JSON answer is always column arrays: the `format` query parameter is
gone, and any `format=` is refused `400 INVALID_FORMAT`. A request whose `Accept` asks for the column-batch media type gets binary
frames instead, with the same columns and types; both SDKs ask for them.

## What is refused

A refusal is `400` with `code`, `error` and, for a refusal of the spec, a `path`: a JSON pointer to the member at fault. When
more than one member is wrong the answer also has `errors`, each `{code, error, path}`. The spec is checked as a whole before it
runs; a refusal that depends on the data (an overflow, a memory refusal, a cross join's size) comes when it runs.

| You sent | Answer |
|---|---|
| A retired member or form (below) | `400 QUERY_FORM_RETIRED`, `path` at the member, naming its replacement |
| `POST …/query/count` | no route ((**Freeze-1, next train**); it answered `404 QUERY_FORM_RETIRED`): use a `group` with `aggregates` `[{"fn": "count", "as": "count"}]` |
| A comparison with a `null` literal | `400 QUERY_NULL_COMPARISON`: use `isNull` / `isNotNull` |
| `limit` 0, negative, or over 10000 | `400 QUERY_LIMIT_OUT_OF_RANGE` at `/limit` |
| `offset` with no `orderBy`; `after` with no `orderBy` or with `offset`; `after` on a spec that cannot page | `400 QUERY_STAGE_INVALID` |
| An `after` that does not open, has expired, or is another query's | `400 QUERY_CURSOR_INVALID` |
| More than 8 joins | `400 QUERY_TOO_MANY_JOINS` at `/joins` |
| A cross join over 10 000 000 pairs | `400 QUERY_CROSS_JOIN_TOO_LARGE` (decided on the rows you may read) |
| A column or table that is not there | `400 COLUMN_NOT_FOUND`; `404 TABLE_NOT_FOUND` |
| A partitioned table with no partition filter | `400 PARTITION_FILTER_REQUIRED` at the source: filter on the partition key, or set `crossPartitionAccess` on that source |
| An expression of the wrong type | `400 QUERY_EXPR_TYPE`; an unknown function `SCHEMA_EXPR_UNKNOWN_FUNCTION` |
| A `param` with no value, or a value nothing uses | `400 QUERY_PARAM_UNBOUND`, `QUERY_PARAM_UNUSED` |
| A member the spec does not have, or one written twice | `400 REQUEST_MEMBER_UNKNOWN`, `REQUEST_MEMBER_DUPLICATE` |
| A state the query was too big for | `400 STATEMENT_TOO_LARGE`: it can never fit; narrow it |
| The server short of memory right now | `503 MEMORY_BUDGET_EXCEEDED` with `Retry-After`: retry after that interval |
| A query whose spill passed its allowance (`Aouda:Query:MaxSpillBytes`) | `400 QUERY_SPILL_LIMIT_EXCEEDED` |
| (**MemExact, next train**) A query whose spill found its directory full | `507 DISK_FULL` (with `Retry-After`) |

**What an old client gets.** The shape before protocol 4 is refused by name, and the answer says what to send instead:

- the top-level `table`, string `select` items, `selectExpr`, `aggregates`, `groupBy` and `perKey`, a top-level
  `crossPartitionAccess`, and `orderBy[].column`;
- a join's `table`, `leftColumn(s)`, `rightColumn(s)` and `where`;
- a `where` (or `having`, a `filter`, an `on` side) in the `and` / `or` / `groups` form, or a single `column` / `op` / `value` condition.

<!-- golden: refuse-form-retired-where -->
```json
{
  "database": "shop",
  "from": {"table": "orders"},
  "where": {"and": [{"column": "status", "op": "eq", "value": "paid"}]}
}
```

answers

<!-- golden: refuse-form-retired-where -->
```json
{
  "error": "'where' is written as a WhereClause ('and' / 'or' / 'groups' / 'column'), the form retired in protocol 4; write an expression: {\"type\": \"call\", \"fn\": \"eq\", \"args\": [...]} (ADR 0076).",
  "code": "QUERY_FORM_RETIRED",
  "path": "/where"
}
```

(A policy's `where`, a check and a transform's `when` keep the `and` / `column` / `op` form; this applies to queries and writes.)

**Reserved.** The spec has places for features that are not built: `window`, `with`, `union`, a subquery source
(`from.query`), `search` and `traverse` sources, an `asof` join, a non-equi join (`on[].op`), `exists`, `in` over a
query, `any` / `all`, array functions, `textMatch` and the zone argument of the date functions ((**Freeze-1, next train**): `nearest` is built,
[below](#nearest-rows); `search` takes its reserved `k`, `match` and `scoreAs`). They parse, and are refused
`400 QUERY_FEATURE_RESERVED` with `path` at the member, so a client written today does not change when one is built.

## Nearest rows
{: #nearest-rows}

(**Freeze-1, next train**) A `nearest` source reads the `k` rows of a table nearest to a vector, by the metric its `Float32[]` column
[declares](../reference/http-api.md#a-float32-columns-vector-declaration) (`l2`, `cosine` or `dot`), with the distance as a column:

```json
{
  "database": "shop",
  "from": {
    "nearest": { "table": "docs", "column": "embedding", "vector": [0.12, -0.4, 0.33], "k": 10 },
    "filter": { "type": "call", "fn": "eq", "args": [{ "type": "colRef", "col": "tenant" }, { "type": "literal", "value": "acme" }] }
  },
  "select": [{ "expr": { "type": "colRef", "col": "id" } }, { "expr": { "type": "colRef", "col": "distance" } }],
  "orderBy": [{ "expr": { "type": "colRef", "col": "distance" } }]
}
```

- **Filter first, or after.** The source's `filter` — and the caller's row conditions — decide the **candidates** before any distance
  is computed: the answer has `k` rows whenever `k` candidates exist. A `where` after the source filters the `k` rows it answered,
  so it can leave fewer. Put a condition in `filter` when it should narrow the search, in `where` when it should only drop rows from
  the answer. A row whose vector is null is no candidate.
- **The distance** is a `Double`, smaller nearer: `l2` is the **squared** Euclidean distance, `cosine` is `1 − cos`, `dot` is the
  **negated** inner product. It is named `distance`, or `distanceAs`.
- **`exact`.** `exact: true` asks for the exact top-`k`. The default, `false`, promises `min(k, candidates)` candidates, each with its
  true distance, but not which ones (**Freeze-1, next train**): over an `l2` or `cosine` column a read scores, in each cold segment,
  only the rows near the query vector in an index the engine builds and keeps by itself, and reads every row when that leaves fewer
  than `k` candidates. Rows in the write buffer and in hot segments, a `dot` column, and a segment whose index is not built yet are
  scored whole. The index is built in the background (a read that meets a segment without one starts it), so two equal calls can answer different rows when it
  changes between them. Ask `exact: true` when the answer must be the exact top-`k`, or the same from one call to the next.
- **No order of its own.** Order by the distance. Under `exact: true`, ties at the `k`-th place are decided by the table's key.
- **Pages.** It pages with `after` like any ordered spec over a `Strict`-keyed table. Each page is its own read: a nearer row inserted
  between two pages takes a place of the top-`k` and is not shown on a later page. Page with `exact: true` when the pages must be
  cut from one ranking.
- **Joins and groups.** It is a source like any other: join it, group it, select from it.
- **Where it runs.** `/query`, the embedded engine and [named queries](named-queries.md). A subscription, a materialized query and
  the branch route refuse it.

The full contract — members, codes, paths — is in the [reference](../reference/http-api.md#nearest-sources).

## How a query runs

- **One scan, every temperature.** A query reads hot segments, cold segments and the write buffer through one path and one
  predicate evaluator, so an answer is the same whichever tier holds a row; a row you have just written is read. A read takes one
  view of each table it names when it starts: a concurrent write, flush or compaction is seen wholly or not at all. No
  transaction spans two tables, so a join reads each table at its own instant.
- **Row groups are skipped from their statistics.** A row group of 8,192 rows that cannot match the filter is not read, and one
  that all matches is not filtered; only the filter's columns are decoded first. `count`, `sum`, `min`, `max` and `avg` of a
  plain column of a single source are answered from a row group's statistics when it has no deleted row. A filter that binds
  every series column by equality reads only that series; `orderBy` with a `limit` keeps a top-K whose threshold skips row
  groups that cannot beat it; and a large scan runs on several workers within the query's CPU grant. The answer does not depend
  on any of this.
- **Partitions.** A filter on the partition key prunes whole segments. A partitioned table read with no partition filter is
  refused (`PARTITION_FILTER_REQUIRED`) as a cost guard; `crossPartitionAccess` on a source waives that guard for that source
  and nothing else: the rows are still what the caller's `read` statements admit. The data-plane listener does not honour it.
  See [Row conditions](../auth/authorization.md#row-conditions).
- **Joins** keep the order you write them in. Which input of a join is held as the hash table is chosen by size, not by position,
  and a join that outgrows its memory spills to disk (`stats.spilledBytes`).
- **Security is per source.** The caller needs `read` on every table the query names (`403 AUTH_POLICY_DENIED` when it has
  none), and each source is read under that caller's row conditions on that table before any join, group or page. A row the
  caller may not read is not there: an outer join answers it as unmatched, and an `anti` join keeps a left row whose only
  matches the caller may not read.
- **Memory is governed per query.** Every stage is charged to one grant. A query that can never fit is `400 STATEMENT_TOO_LARGE`
  (no `Retry-After`: narrow it); one refused because other work holds the memory is `503` and a retry can succeed.
- **A maintained result can answer.** A query over one source whose shape a current [materialized query](materialized.md#routing-a-read-to-a-maintained-result)
  holds is read from it (`stats.routedTo`); the answer is the table's, to the last cell. A query with a join is never routed.
- **Read preference and consistency.** `readPreference`, `at_least`, `waitMs` and the other consistency parameters are query
  parameters or headers of the route ([reference](../reference/http-api.md#post-apidatabasesdbquery)).

What to watch on [`GET /api/admin/metrics`](../reference/http-api.md#admin-metrics): `aouda.query.rows_scanned_total` (by `tier`),
`row_groups_read_total`, `row_groups_pruned_total`, `segments_pruned_total` (by `reason`) and `parallel_scans_total`. A query that
reads more cold rows than expected shows in `rows_scanned_total{tier="cold"}`; one that prunes nothing shows in
`row_groups_pruned_total`.

## See also

- [HTTP API: `POST /api/databases/{db}/query`](../reference/http-api.md#post-apidatabasesdbquery): every member, code and value form.
- [Named queries](named-queries.md): the same spec stored in the declaration, with parameters, a count and a fixed order choice.
- [Materialized queries](materialized.md): a spec maintained as a table.
- [Real-time streaming](real-time.md): a spec as a subscription.
- [Bulk mutations](bulk-mutations.md): `update` and `delete` take the same expression as a `where`.
