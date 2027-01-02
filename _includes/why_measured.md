{%- comment -%} What was measured for a claim: the supported sentence, excerpts of its tables, and what must stand with it. include.id is the claim's id. {%- endcomment -%}
{%- assign m = site.data.why.measured | where: "claim", include.id | first -%}
{%- assign s = site.data.benchmarks.sections | where: "id", m.section | first -%}
**What was asked.** {{ s.asked }}

**What was measured.** {{ s.supports }}

**What must be said with it.** {{ s.with }}
{% for x in m.excerpts %}{% assign t = site.data.benchmark_tables.tables | where: "id", x.table | first %}{% assign tb = s.tables | where: "id", x.table | first %}
**[{{ tb.title }}]({{ "/benchmarks/" | relative_url }}#{{ x.table }}).** {{ tb.intro }}

{% include bench_excerpt.md t=t x=x %}
{{ x.note }}
{% endfor %}
Aouda {{ site.data.benchmarks.release }}, three runs of each, on kernel {{ s.kernel }} and with [one runtime setting]({{ "/benchmarks/" | relative_url }}) that is not its default. The [whole tables, with every system's settings]({{ "/benchmarks/" | relative_url }}#{{ s.id }}) ·
[where Aouda loses]({{ "/benchmarks/" | relative_url }}#{{ s.id }}-losses) · [what was not tested]({{ "/benchmarks/" | relative_url }}#{{ s.id }}-not-tested)
