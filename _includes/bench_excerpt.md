{%- comment -%} Some columns and rows of a measured table: include.t is the table, include.x the excerpt of _data/why.yml. {%- endcomment -%}
{%- assign t = include.t -%}{%- assign x = include.x -%}
| {% for h in t.header %}{% if x.columns contains h %}{{ h }} | {% endif %}{% endfor %}
|{% for h in t.header %}{% if x.columns contains h %}---|{% endif %}{% endfor %}
{% for r in t.rows %}{% assign first = r[0] %}{% if x.rows == nil or x.rows contains first %}| {% for c in r %}{% assign h = t.header[forloop.index0] %}{% if x.columns contains h %}{{ c }} | {% endif %}{% endfor %}
{% endif %}{% endfor %}
