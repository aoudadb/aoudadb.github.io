---
title: "Benchmarks"
nav_order: 0.6
description: "What was measured about Aouda 0.20.1 against DuckDB, ClickHouse, QuestDB, PostgreSQL and Valkey: the method, every table with its guarantees, versions and settings, the losses beside the wins, and how to repeat it"
---
{% assign b = site.data.benchmarks %}{% assign all = site.data.benchmark_tables.tables %}
# Benchmarks

These are the numbers of **Aouda {{ b.release }}**, measured against other systems, with how each was set, and with the losses in the same
tables as the wins. They will be measured again before 1.0 and replaced: each table says which release it is of. What Aouda claims, and
where each claim stops, is on [Why Aouda](why-aouda.md); how it differs from other
products, from their own documentation, is on [Compare](compare.md).

{{ b.measured_on }}

On a narrow screen the wide tables scroll sideways.

## The short version

{% for s in b.summary %}- {{ s }}
{% endfor %}
## How the numbers were made

{% for p in b.method %}{{ p }}

{% endfor %}**What we hold ourselves to.**

{% for f in b.fairness %}{{ forloop.index }}. {{ f }}
{% endfor %}
{% assign t = all | where: "id", "machine" | first %}### The machine

{% include bench_table.md t=t %}
It is a modest server CPU from 2017 in a virtual machine: compare systems **on it**, not its absolute numbers with another machine's. Each server is
held to logical CPUs 0 to 3 and its clients to 4 to 7. DuckDB runs in the client's process, on 0 to 3, so its CPU includes the client's. A container uses the
host's network, except where a row says that its port was published through Docker's proxy, which costs more than a keyed read does. {{ b.kernel_note }}

{% assign t = all | where: "id", "versions" | first %}### The versions

The latest stable release of each on the day the method was written, held fixed. PostgreSQL is the exception: 17, although 19 is out.

{% include bench_table.md t=t ial="{: .wrap-code }" %}
{% assign t = all | where: "id", "presets" | first %}### The guarantees, side by side

What each system was set to for a level of Aouda's. A `*` marks the level a system runs at when nobody sets anything. **Match** says whether the
two promises about an acknowledged write are the same, weaker (the other system promises less, so the comparison favours it) or stronger.

{% include bench_table.md t=t ial="{: .long-last }" %}
{% for s in b.sections %}
## {{ s.title }}
{: #{{ s.id }} }

**Aouda {{ b.release }}. Level: {{ s.level }}. Measured {{ s.measured }}, on kernel {{ s.kernel }}, not as it ships: see the runtime setting at the top.**

**What was asked:** {{ s.asked }}

{% for x in s.setup %}- {{ x }}
{% endfor %}{% for x in s.facts %}- {{ x }}
{% endfor %}{% if s.reading %}
How to read the tables:

{% for x in s.reading %}- {{ x }}
{% endfor %}{% endif %}
{% for tb in s.tables %}{% assign t = all | where: "id", tb.id | first %}
### {{ tb.title }}
{: #{{ tb.id }} }

{% if tb.intro != "" %}{{ tb.intro }}

{% endif %}{% include bench_table.md t=t %}
{% for n in tb.notes %}- {{ n }}
{% endfor %}{% endfor %}
### Where Aouda loses, or the numbers need a caution
{: #{{ s.id }}-losses }

{% for l in s.losses %}- {{ l }}
{% endfor %}
### What this supports
{: #{{ s.id }}-supports }

> {{ s.supports }}
>
> **With it, always:** {{ s.with }}

### What we did not test
{: #{{ s.id }}-not-tested }

{% for x in s.not_tested %}- {{ x }}
{% endfor %}{% endfor %}
## Reading and writing by key
{: #keyed }

{{ b.not_published }}

## What the method does not test

{% for x in b.not_tested_method %}- {{ x }}
{% endfor %}
## Repeat it
{: #repeat }

{{ b.reproduce.intro }}

```bash
{{ b.reproduce.commands }}
```

{{ b.reproduce.after }}

## Trademarks

{% for n in b.notices %}- {{ n.text }}
{% endfor %}
{{ b.general_notice }}
