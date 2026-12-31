---
title: "Guides"
nav_order: 2
has_children: true
---

# Guides

One page for each part of Aouda. A guide describes the release it ships with; a behaviour that arrived in an earlier release is marked
`(**BL-NNN, X.Y.Z**)` where it matters. For the wire contract see the [HTTP API reference](../reference/http-api.md); for the
commands, the [CLI reference](../reference/cli.md); for what a release changed, the [changelog](../CHANGELOG.md).

**Start here:** [How to build apps effortlessly with Aouda](build-apps.md): the capability map, the build path and the contract an
agent works to. To put Aouda under an application that already exists: [Adopting Aouda](adoption.md).

## Build an application

| Guide | What it covers |
|---|---|
| [Build apps](build-apps.md) | The build path, the capability map, what you do not have to build |
| [Query execution](query.md) | The query spec, filters, joins, aggregates, paging |
| [Named queries and mutations](named-queries.md) | Server-side queries a browser-tier caller may run without a key |
| [Materialized queries](materialized.md) | Results the engine keeps current, and how they are rebuilt, refreshed and sized |
| [Real-time streaming](real-time.md) | Subscriptions, snapshots, change events, write streams |
| [Formulas](formulas.md) and [a live financial model](financial-model.md) | Computed cells in ordinary tables |
| [Insert-time transforms](insert-transforms.md) | Routes, tees and derived columns on the way in |
| [Bulk load](bulk-load.md) and [bulk mutations](bulk-mutations.md) | Loading and changing many rows |
| [Retention](retention.md) | Tables that forget rows older than a horizon |
| [Array columns](array-columns.md), [graph and vector](graph-vector.md), [time series](time-series.md) | Column types and table kinds |
| [Partitioning and multi-tenancy](partitioning.md) | One table, many tenants, one rule |
| [Direct client access](direct-client-access.md) and [browser-tier read limits](browser-tier-read-limits.md) | Calling the data plane from a browser |
| [Freshness and replica consistency](freshness.md) | Reading your own writes, consistency tokens |
| [Division of responsibility](division-of-responsibility.md) | What the database does and what stays in your service |
| [Market data](market-data.md) | A worked example: quotes, candles, a screener, a live ranking |

## Schema and deployment as code

| Guide | What it covers |
|---|---|
| [Schema lifecycle](schema.md), [schema management](schema-management.md), [schema CI/CD](schema-cicd.md) | Declaring, inferring and evolving a schema |
| [Declare a server in one file](declaration.md), [declared databases](declared-databases.md), [declared access](declared-access.md), [declare a deployment](declare-a-deployment.md), [plan a declaration](plan.md) | `aouda.json`, `aouda plan` and apply |
| [Development admin](development-admin.md), [keys that survive a wipe](keys-that-survive-a-wipe.md) | The first admin in development, and credentials that come back after a wipe |

## Run it

| Guide | What it covers |
|---|---|
| [Server configuration](server-configuration.md) and [defaults reference](defaults-reference.md) | Every setting, its default and its precedence |
| [Single-node deployment](single-node-deployment.md), [Cloud and Hub](cloud-hub.md), [server and multi-database](server-multi-database.md) | Running the server |
| [Replication and clustering](replication.md) | Replica sets, failover, the tie-breakers |
| [Sizing memory and WAL](sizing.md), [hot/cold storage](hot-cold.md), [primary key indexing](pk-indexing.md), [storage and persistence](storage.md) | Memory limits, tiers and what is on disk |
| [Write-path durability](write-durability.md), [backup and restore](backup.md), [restore to a new host](restore-to-a-new-host.md), [dump and load](dump-load.md) | What each level loses, and getting data back |
| [Upgrading and the data-directory format](upgrading.md) | What changes between releases |
| [Studio](studio.md), [testing and developer experience](testing-dx.md) | The management console, and testing an application |
