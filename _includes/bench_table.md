{%- assign t = include.t -%}
| {% for h in t.header %}{{ h }} | {% endfor %}
|{% for h in t.header %}---|{% endfor %}
{% for r in t.rows %}| {% for c in r %}{{ c }} | {% endfor %}
{% endfor %}{% if include.ial %}{{ include.ial }}{% endif %}
