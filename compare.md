---
title: "Compare"
nav_order: 0.5
description: "How Aouda differs from PostgreSQL with Redis, Supabase, Neon Realtime, Zero, Firebase, Convex, SpacetimeDB, Materialize, RisingWave, ClickHouse, QuestDB, DuckDB and Valkey, and when to choose one of them"
---
{% assign c = site.data.compare %}{% assign story = site.data.positioning %}
# Compare Aouda with the alternatives

{{ story.kind }} This page says where it differs from the products it is usually weighed against, and when one of them is the better choice.

**How to read it.** Everything about another product comes from its own documentation, and in a few cells its public source code, read on **{{ c.read }}**, and each statement links its page.
"Not found" means we looked there and did not find it, not that it cannot be done. The statements on this page are read, not measured, so it
says nothing about speed or price; what we did measure, against some of these products, is on the [benchmarks page](benchmarks.md), losses included. Products change: check the linked page before you decide. What Aouda claims, with the evidence, the
measurements and the limit of each claim, is on [Why Aouda](why-aouda.md).

**On this page:** [Choose something else if](#choose-something-else-if) · [Choose Aouda if](#choose-aouda-if){% for g in c.groups %} · [{{ g.title }}](#{{ g.id }}){% endfor %}

## Choose something else if

| If | Because | Look at |
|---|---|---|
{% for e in c.choose_something_else %}| **{{ e.when }}** | {{ e.why }} [Read]({{ e.url | relative_url }}) | {% for i in e.instead %}[{{ c.products[i.product].name }}]({{ i.url }}): {{ i.text }}{% unless forloop.last %}; {% endunless %}{% endfor %} |
{% endfor %}
## Choose Aouda if

- your application's screens are live lists and totals over tables that change, and you want the engine to keep them current;
- a browser should read the data directly, with row rules on the tables, on the stored results and on the streams of both;
- you want to declare how much memory a table may hold, and have the server spill or refuse with a reason when memory is short;
- you want the tables, the results computed from them and the push to clients in one server that you host;
- a .NET process needs a typed, queryable store inside it. The embedded engine applies no row rules: it trusts the process it runs in.

SpacetimeDB, the nearest of the products here, fits much of this list too: [what differs](why-aouda.md#nearest).

**What that costs you today.** {{ story.early_access.status }}

{% for l in story.not_today %}- {{ l }}
{% endfor %}
{% for g in c.groups %}
## {{ g.title }}
{: #{{ g.id }} }

{{ g.intro }}

| | Aouda |{% for id in g.products %} {{ c.products[id].name }} |{% endfor %}
|---|---|{% for id in g.products %}---|{% endfor %}
{% for r in g.rows %}| **{{ r.label }}** | {{ r.aouda.text }} [Read]({{ r.aouda.url | relative_url }}) |{% for id in g.products %}{% assign cell = r.cells[id] %} {{ cell.text }} {% if cell.not_found %}Not found: {{ cell.not_found }}. [Searched]({{ cell.url }}){% else %}[Source]({{ cell.url }}){% endif %}{% assign shown = "|" | append: cell.url | append: "|" %}{% for a in cell.also %}{% assign one = "|" | append: a.url | append: "|" %}{% unless shown contains one %}, [and]({{ a.url }}){% assign shown = shown | append: one %}{% endunless %}{% endfor %} |{% endfor %}
{% endfor %}
**What {% if g.products.size == 1 %}it does{% else %}they do{% endif %} better.** {{ g.better.text }} Sources: {% for s in g.better.sources %}[{{ c.products[s.product].name }}, {{ s.text }}]({{ s.url }}){% unless forloop.last %} · {% endunless %}{% endfor %}

**Choose {% if g.products.size == 1 %}it{% else %}them{% endif %} if** {{ g.choose_them }}

**Choose Aouda if** {{ g.choose_aouda }}
{% endfor %}
## What this page does not compare

- **Speed, latency, memory use and price.** A fair number needs the same data, the same guarantees and the same machine on both sides. The [benchmarks page](benchmarks.md) has the ones we measured, with their methods; it is not a measurement of every product here, and this page has none.
- **Hosted editions.** We did not run or test any hosted service. Where a product has a hosted and a self-hosted form, the cell says which one it means if they differ.
- **How well each product works in practice.** We read documentation; we did not test the statements in it.

The versions read:{% for p in c.products %} {{ p[1].name }} ({{ p[1].version }}){% unless forloop.last %},{% endunless %}{% endfor %}.
