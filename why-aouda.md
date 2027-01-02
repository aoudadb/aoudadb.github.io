---
title: "Why Aouda"
nav_order: 0.4
description: "Who should not choose Aouda today, what is different about it, and each of its claims with the evidence, the measurements beside other systems and the limit"
---
{% assign p = site.data.positioning %}{% assign b = site.data.benchmarks %}{% assign w = site.data.why %}{% assign cmp = site.data.compare %}
# Why Aouda

{{ p.paragraph }}

{{ p.kind }}

**What it is for:** an application whose screens are live lists and totals over tables that change, read by a browser or a service, on a server
that you host. For example, a dashboard in which each customer sees the totals of their own orders, and sees them move when an order comes
in, without code of yours that recalculates, refreshes or sends them.

This page is for deciding. It says first who should look elsewhere, then what is different, then takes each claim with its
evidence and its limit. The measurements are of release **{{ b.release }}**, and the losses stand beside the wins. On a narrow screen the
wide tables scroll sideways.

**On this page:** [Who should not choose Aouda today](#not-for-you) · [What is different](#different){% for c in p.claims %}{% unless c.held %} · [{{ c.area }}](#{{ c.id }}){% endunless %}{% endfor %}

## Who should not choose Aouda today
{: #not-for-you }

**Because of what we measured on {{ b.release }}:**

- **You need fast analytics.** Aouda takes longer, and more CPU, than DuckDB and ClickHouse to load data and read it back, and it did so against
  QuestDB in the one run that gave QuestDB its rows in the order of time. In repeated questions that group rows, all three are faster. The first
  question after a restart takes much longer than in DuckDB or ClickHouse. [The losses](benchmarks.md#columnar-losses)
- **You count the distinct values of a large column, or read many rows out by a filter.** A count of distinct values over a whole table is
  refused when the values do not fit in the memory that one read may hold; DuckDB and PostgreSQL answered the one that Aouda refused
  ([the losses](benchmarks.md#memory-under-pressure-losses)). A filtered read of many rows comes a page at a time, and each page scans the table
  again, where the others answer once ([the losses](benchmarks.md#columnar-losses)).
- **You look values up by their key, and the wait matters.** Reading and writing by key is slow. We publish no number of it yet.
  [What we say about it](benchmarks.md#keyed)
- **You insert gigabytes without a pause.** A long, steady insert can end a database's writes for good, and a restart then closes the
  database, reads included. [The losses](benchmarks.md#memory-under-pressure-losses) · [what to do when it happens](guides/sizing.md#when-writes-are-refused-and-do-not-come-back)
- **You send many large queries at once.** The server refuses some of them while memory is still free, where DuckDB and PostgreSQL answered
  all of them in the same container. [The losses](benchmarks.md#memory-under-pressure-losses)
- **A correction must be on the screen at once.** An update or a delete takes much longer to show in a live result than an insert does. A
  PostgreSQL trigger kept the same leaderboard right, fresher and with less CPU. [The losses](benchmarks.md#live-results-losses)
- **You want the engine inside your process to keep to a memory limit.** In process the budget is advisory, and in one of our tests the
  kernel killed the process in several runs. The ceiling described below is the server's. [The losses](benchmarks.md#memory-under-pressure-losses) · [sizing](guides/sizing.md#query-memory)

**Because of what it does not do:**

| If | Because |
|---|---|
{% for e in cmp.choose_something_else %}| **{{ e.when }}** | {{ e.why }} [Read]({{ e.url | relative_url }}) |
{% endfor %}
[Compare](compare.md#choose-something-else-if) names a product to look at for each of these.

If none of that rules it out, read on.

## What is different: the parts are one engine
{: #different }

Much of what is below exists in other products, and some of it is better there. The difference is that in Aouda's server it is one engine:
it keeps the stored results in step with their tables, checks the row rules on both and on their live changes, and does it under one
memory ceiling. Where two products are joined, the code that keeps one in step with the other is yours to write and to get right.
One product that we read, SpacetimeDB, is also a single engine of this kind; what differs from it stands [under the table](#nearest).
The row rules are yours to write in Aouda too, and twice: a stored result has rules of its own, and
[does not take over those of its table](guides/materialized.md#232-who-may-read-a-result-its-own-statements).

| In one server | The nearest elsewhere, from its own documentation |
|---|---|
{% for x in w.combination %}| **{{ x.part }}** ([here](#{{ x.claim }})) | {% for n in x.nearest %}{% assign g = cmp.groups | where: "id", n.group | first %}{% assign r = g.rows | where: "label", n.row | first %}{% assign cell = r.cells[n.product] %}**{{ cmp.products[n.product].name }}:** {{ cell.text }} {% if cell.not_found %}Not found: {{ cell.not_found }}. [Searched]({{ cell.url }}){% else %}[Source]({{ cell.url }}){% endif %}{% unless forloop.last %}<br>{% endunless %}{% endfor %} |
{% endfor %}
We read the documentation of the {{ cmp.products | size }} products on the [comparison page](compare.md) on {{ cmp.read }}. **The nearest is
[SpacetimeDB](compare.md#firebase-convex-and-spacetimedb).** It describes live views that follow every change, other rows for each caller, deletes sent like
inserts, and a memory limit that moves data to disk or refuses by name. Two things differ:
{: #nearest }

- **The rule is code.** What a caller may see of a view is decided by the function that you write for it. A function that reads the rows itself finds
  them through an index, and runs again whole when one of them changes. A function that returns a query may scan a table and is updated in place, but we
  found filters and matches for such queries, and no totals. Row rules can be declared too, in SQL, for the queries and subscriptions on a public
  table. Its documentation calls them experimental and advises views instead.
- **The memory limit is their cloud's.** It is documented for each database there, and covers the data that the database holds in memory. For a server
  that you host, the source code of the release that we read says that the memory budget is still unlimited.

If neither matters to you, SpacetimeDB has all four parts. It also has what Aouda does not: a write that changes several tables together, and a live
view that reads several. We found none among the other products that describes all four, even when a rule may be code. That
is a reading, not a test of them, and a product can do more than its pages say.

Aouda's own parts have conditions too. A stored result reads one table, and after a bulk load it catches up in the background. A rule on a
result can only use a column that the result has: totals for each tenant can be divided between the tenants, one total of them all cannot. A
bulk load ends the subscriptions of the table it loads, and each starts again from a new snapshot. A truncate, or a delete of everything
before a time, reaches a table's subscribers as one notice that names no row.

There is one more part that we did not look for elsewhere: a mistake in the access rules can be refused before it lands. `aouda plan`, and the server
itself, refuse a public statement with no condition when it reaches a table that another statement restricts. It is one check for one mistake:
[what it catches and what it misses](ai/index.md#merge-gate).

**What this does not show.**

- **That you need a new engine for it.** PostgreSQL alone does much of it: a summary table that triggers keep is a table like any other, so
  [row policies](compare.md#postgres-and-redis) can protect it, and [Supabase](compare.md#supabase) documents how to send its changes. In our
  measurement such a trigger was fresher than Aouda, with less CPU. What is yours there is the trigger code, and its memory limit is for one
  operation, not for the server. If that code is small, or if two
  products that you already trust are joined with care, this difference is worth little to you.
- **That the parts are the best of their kind.** Materialize and RisingWave keep joins current, which Aouda cannot. DuckDB and PostgreSQL
  answered every client in the memory test, which Aouda's server did not.
- **That it holds in process.** The embedded engine applies no row rules and does not hold its process under a ceiling.

{% assign c = p.claims | where: "id", "memory-control" | first %}{% include why_claim.md c=c %}

**How it works.** Work asks for memory before it starts. A join, a group or a distinct that outgrows its share
[writes to disk and goes on](guides/sizing.md#query-memory). What cannot be written out is refused with a code: a count of distinct values in one
group, for example, or a sorted page that is too large. Work that finds no room waits its turn, and is refused when the wait ends. The server re-reads its
container's limit while it runs and [resizes itself](guides/sizing.md#the-budget-follows-the-cgroup), and `GET /api/server/memory/accounts` lists who holds memory and who is
waiting for it.

{% include why_measured.md id="memory-control" %}

{% include why_limit.md c=c %}

{% assign c = p.claims | where: "id", "live-results" | first %}{% include why_claim.md c=c %}

**How it works.** A materialized query is a query that the server keeps the answer of. You write the query; the server derives how to keep it
current. A subscription to a table or to a result sends a snapshot and then each change, under the
[row conditions](auth/authorization.md#row-conditions) of the caller. [A test with two tenants](benchmarks.md#tenants) reads every message that each subscriber
gets, while rows move between the tenants and the result is rebuilt: nothing of the other tenant's was in them.

{% include why_measured.md id="live-results" %}

{% include why_limit.md c=c %}

{% assign c = p.claims | where: "id", "no-tuning" | first %}{% include why_claim.md c=c %}

**What was measured.** Nothing: there is no number behind this claim. It is a list that you can check against the pages it links.

| The chore | What Aouda does instead |
|---|---|
| Choose, create and rebuild indexes | There is no index to create. Statistics and key structures are written with the data. The price is that a filter off the key is a scan: [how a query runs](guides/query.md#how-a-query-runs) |
| Refresh the planner's statistics | Each block of rows carries its own, written when the block is: [how a query runs](guides/query.md#how-a-query-runs) |
| Vacuum after deletes, merge small files | Done in the background, by the server. Deleted rows leave the disk once about a quarter of their segment is deleted: [deleted rows and merges](guides/storage.md#deleted-rows-and-retired-segments-horizon-050) |
| Refresh a stored result on a schedule | By default it is maintained on each change: [materialized queries](guides/materialized.md) |
| Divide memory between buffers | Derived from the host or the container, each share with its formula: [defaults](guides/defaults-reference.md#memory-maxtotalrambytes-and-what-it-splits-into). On {{ b.release }} the share for reads is too small for many large queries at once |
| Size the write-ahead log | Derived from the free disk: [the log's ladder](guides/defaults-reference.md#wal-size-ladder). On {{ b.release }} a long, steady insert can still fill it |
| Delete old rows with a job | One `retention` declaration on a table, when its first cluster column is a time: [retention](guides/retention.md) |

**What stays yours:** the primary key and the cluster column, which decide what a filter can skip; the container's limit and the disk; backups, which
are [off until you schedule them](guides/backup.md); a move of the data when a release changes the format; and watching the server.

{% include why_limit.md c=c %}

{% assign c = p.claims | where: "id", "agent-operation" | first %}{% include why_claim.md c=c %}

**How it works.** The loop is: edit the files, `aouda plan`, review, `aouda reload`, then `aouda policy explain` to check a right. Exit codes and
error codes are the interface, so a script or an agent acts on them without reading prose.
[Operating Aouda with an agent](ai/index.md) runs the whole loop on an example with tenants, and its commands were run in order, as written, against {{ b.release }}.

**What was measured.** Nothing: we have not measured whether an agent builds better or faster on Aouda than on something else. What can be checked
is what is refused. In that example an agent gives the public a query over the tenants' orders with no condition; the plan stops it with
`AUTH_PUBLIC_UNRESTRICTED`, and so does the server. A condition that is there but wrong passes: [what the gate does not catch](ai/index.md#what-the-gate-does-not-catch).

{% include why_limit.md c=c %}

{% assign c = p.claims | where: "id", "columnar-reads" | first %}{% include why_claim.md c=c %}

**How it works.** Rows that were just written and rows on disk go through [the same scan](guides/query.md#how-a-query-runs), so an answer does not depend on where a row is, and the
rows do not have to be copied to a second system to be counted and summed. "Columnar" says how the rows are stored. It is not a word about speed.

{% include why_measured.md id="columnar-reads" %}

{% include why_limit.md c=c %}

## Before you decide
{: #before-you-decide }

- **Maturity.** {{ p.early_access.status }} Nothing is kept compatible between releases yet: [About](about.md#before-10).
- **Licence.** {{ p.licence }} [By artefact](about.md#licence).
- **Agents.** {{ p.mcp }}
- **Against a product you know:** [Compare](compare.md). **Every table, with its settings:** [Benchmarks](benchmarks.md).
- **Try it on your own data.** [Build an app](guides/build-apps.md) is the path for an application, and the [quick start](index.md#install-and-run-in-60-seconds) is the shortest way to a first query.
