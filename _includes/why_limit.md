{%- comment -%} The end of a claim's section: its limit and its evidence. include.c is the claim. {%- endcomment -%}
**Limit.** {{ include.c.limit }}

**Read:** {% for e in include.c.evidence %}[{{ e.text }}]({{ e.url | relative_url }}){% unless forloop.last %} · {% endunless %}{% endfor %}
