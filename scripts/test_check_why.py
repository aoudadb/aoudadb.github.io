"""Tests for check-why.py: python3 -m unittest discover -s scripts -p "test_*.py" (throwaway data only)."""

import copy
import importlib.util
import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("check_why", os.path.join(_HERE, "check-why.py"))
cw = importlib.util.module_from_spec(_spec)
sys.modules["check_why"] = cw
_spec.loader.exec_module(cw)

DATA = {
    "positioning": {"claims": [
        {"id": "memory", "area": "Memory", "claim": "One ceiling.", "limit": "The server only.", "evidence": [{"text": "sizing", "url": "/guides/sizing/"}]},
        {"id": "tuning", "area": "No tuning", "claim": "No index.", "limit": "A scan.", "evidence": [{"text": "query", "url": "/guides/query/"}]},
        {"id": "stash", "held": True, "area": "Stash", "claim": "Keyed reads in process.", "limit": "Embedded only.", "evidence": []}]},
    "benchmarks": {"sections": [{"id": "pressure", "claim": "memory", "supports": "Not killed.", "with": "Nor were the **others**.",
                                 "tables": [{"id": "mp-1", "title": "a burst"}, {"id": "ls-2", "title": "a load"}]}]},
    "tables": {"tables": [
        {"id": "mp-1", "header": ["System", "Answered", "Peak"], "rows": [["Aouda", "**27** of 52", "2"], ["DuckDB", "52 of 52", "3"]]},
        {"id": "ls-2", "header": ["", "Aouda", "DuckDB"], "rows": [["load, s", "109", "51.4"], ["select, s", "7.7", "0.4"]]}]},
    "compare": {"choose_something_else": [{"when": "You need SQL", "why": "There is none."}],
                "groups": [{"id": "engines", "rows": [{"label": "Memory", "cells": {"duckdb": {"text": "A limit.", "url": "https://duckdb.org/x"}}}]}]},
}
WHY = {
    "combination": [{"part": "One ceiling for the server", "claim": "memory", "nearest": [{"group": "engines", "row": "Memory", "product": "duckdb"}]}],
    "measured": [{"claim": "memory", "section": "pressure", "excerpts": [
        {"table": "mp-1", "columns": ["System", "Answered"], "note": "It refuses."},
        {"table": "ls-2", "columns": ["", "Aouda", "DuckDB"], "rows": ["load, s"], "note": "The loads overlap."}]}],
}
SOURCE = "---\ntitle: Why\nnav_order: 0.4\n---\n# Why {{ b.release }}\n\nRead [the losses](benchmarks.md#mp-1) and `503 X`.\n"
PAGE = """<h1>Why</h1>
<h2 id="not-for-you">Who should not</h2><p>It refuses. <a href="/benchmarks/#pressure-losses">Losses</a></p><table><tr><td>You need SQL</td><td>There is none.</td></tr></table>
<h2 id="different">Different</h2><p>A limit. <a href="https://duckdb.org/x">Source</a></p>
<h2 id="memory">Memory</h2><p>One ceiling.</p><p>Not killed.</p><p>Nor were the <strong>others</strong>.</p>
<table><tr><th>System</th><th>Answered</th></tr><tr><td>Aouda</td><td><strong>27</strong> of 52</td></tr><tr><td>DuckDB</td><td>52 of 52</td></tr></table><p>It refuses.</p>
<table><tr><th></th><th>Aouda</th><th>DuckDB</th></tr><tr><td>load, s</td><td>109</td><td>51.4</td></tr></table><p>The loads overlap.</p>
<p>The server only.</p><a href="/guides/sizing/">sizing</a>
<h2 id="tuning">No tuning</h2><p>No index.</p><p>A scan.</p><a href="/guides/query/">query</a>
"""


def sources(page=SOURCE, change=None):
    why = copy.deepcopy(WHY)
    if change:
        change(why)
    return cw.check_sources(page, why, DATA)


def built(page=PAGE):
    return cw.check_page(cw.spaced(page), WHY, DATA)


def without(text):
    assert PAGE.count(text) == 1, text
    return PAGE.replace(text, "")


class SourceTests(unittest.TestCase):
    def test_a_source_that_keeps_the_rules_is_fine(self):
        self.assertEqual([], sources())

    def test_a_typed_figure_is_reported_in_the_page_and_in_a_note(self):
        self.assertEqual(['why-aouda.md: a typed figure, "11": quote it from a data file'], sources(SOURCE + "An insert shows in 11 ms.\n"))
        self.assertEqual(['why.yml note of mp-1: a typed figure, "27": quote it from a data file'],
                         sources(change=lambda w: w["measured"][0]["excerpts"][0].update(note="It refused 27.")))

    def test_a_word_about_a_cache_a_private_word_and_a_forbidden_one_are_reported(self):
        for text in ("Use it as a cache.", "See the coordinator.", "It is the fastest."):
            self.assertEqual(1, len(sources(SOURCE + text + "\n")), text)

    def test_a_cell_a_table_a_column_or_a_row_that_is_not_there_is_reported(self):
        first = lambda w: w["measured"][0]["excerpts"][0]   # noqa: E731
        self.assertIn("no cell", sources(change=lambda w: w["combination"][0]["nearest"][0].update(row="Renamed"))[0])
        self.assertIn("no such table", sources(change=lambda w: first(w).update(table="mp-9"))[0])
        self.assertIn('no column "Gone"', sources(change=lambda w: first(w)["columns"].append("Gone"))[0])
        self.assertIn('no row "gone"', sources(change=lambda w: w["measured"][0]["excerpts"][1].update(rows=["load, s", "gone"]))[0])

    def test_an_excerpt_that_leaves_a_system_out_is_reported_as_a_row_and_as_a_column(self):
        self.assertEqual(["why.yml excerpt mp-1: leaves out DuckDB"], sources(change=lambda w: w["measured"][0]["excerpts"][0].update(rows=["Aouda"])))
        self.assertEqual(["why.yml excerpt ls-2: leaves out DuckDB"], sources(change=lambda w: w["measured"][0]["excerpts"][1].update(columns=["", "Aouda"])))

    def test_an_excerpt_with_no_note_and_a_measured_claim_that_is_dropped_are_reported(self):
        self.assertEqual(["why.yml excerpt mp-1: no note under it"], sources(change=lambda w: w["measured"][0]["excerpts"][0].pop("note")))
        self.assertEqual(["why.yml measured: memory was measured and is not there"], sources(change=lambda w: w["measured"].clear()))


class PageTests(unittest.TestCase):
    def test_a_page_that_says_what_the_files_say_is_fine(self):
        self.assertEqual([], built())

    def test_a_claim_or_a_limit_in_other_words_and_a_missing_link_are_reported(self):
        self.assertEqual(["why-aouda#memory: the claim is not positioning.yml's"], built(PAGE.replace("One ceiling.", "A hard ceiling.")))
        self.assertEqual(["why-aouda#tuning: the limit is not positioning.yml's"], built(without("A scan.")))
        self.assertEqual(["why-aouda#tuning: no link to /guides/query/"], built(without('<a href="/guides/query/">query</a>')))

    def test_a_missing_section_is_reported(self):
        self.assertTrue(any("sections are ['memory']" in p for p in built(PAGE[:PAGE.index('<h2 id="tuning">')])))

    def test_a_measurement_without_its_companion_or_its_note_is_reported(self):
        self.assertEqual(["why-aouda#memory: what was measured is there without benchmarks.yml's `with`"], built(without("Nor were the <strong>others</strong>.")))
        self.assertEqual(["why-aouda#memory: the note under ls-2 is not there"], built(without("The loads overlap.")))

    def test_a_cell_changed_on_the_page_is_reported(self):
        self.assertEqual(['why-aouda#memory: the excerpt of ls-2 does not show the row "load, s" as the table has it'], built(PAGE.replace("51.4", "151.4")))

    def test_a_held_claim_on_the_page_is_reported(self):
        self.assertEqual(["why-aouda: claim stash is held and is on the page"], built(PAGE + "<p>Keyed reads in process.</p>"))

    def test_who_should_not_choose_it_stands_first_and_whole(self):
        start, end = PAGE.index('<h2 id="not-for-you">'), PAGE.index('<h2 id="different">')
        self.assertEqual(["why-aouda: a claim stands before who should not choose Aouda"], built(PAGE[:start] + PAGE[end:] + PAGE[start:end]))
        self.assertEqual(["why-aouda: no section on who should not choose Aouda"], built(PAGE[:start] + PAGE[end:]))
        self.assertEqual(['why-aouda: who should not choose Aouda leaves out "You need SQL"'], built(without("There is none.")))
        self.assertEqual(["why-aouda: who should not choose Aouda does not link the losses of pressure"],
                         built(without('<p>It refuses. <a href="/benchmarks/#pressure-losses">Losses</a></p>')))

    def test_a_statement_about_another_product_without_its_source_is_reported(self):
        self.assertEqual(["why-aouda: the cell Memory / duckdb is not there with its source"], built(without('<a href="https://duckdb.org/x">Source</a>')))


if __name__ == "__main__":
    unittest.main()
