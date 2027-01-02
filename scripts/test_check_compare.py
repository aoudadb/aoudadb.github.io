"""Tests for check-compare.py: python3 -m unittest discover -s scripts -p "test_*.py" (no network: the pages are given)."""

import copy
import datetime
import importlib.util
import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("check_compare", os.path.join(_HERE, "check-compare.py"))
cc = importlib.util.module_from_spec(_spec)
sys.modules["check_compare"] = cc
_spec.loader.exec_module(cc)

TODAY = datetime.date(2026, 12, 31)
PAGE = "https://other.test/docs/views"
QUOTE = "the view keeps `old` rows"
DATA = {
    "read": "2026-12-31",
    "products": {"other": {"name": "Other", "version": "1", "sources": ["https://other.test/"]}},
    "choose_something_else": [
        {"id": id_, "when": "You need it", "why": "We have none.", "url": "/guides/query/",
         "instead": [{"product": "other", "text": "has it", "url": PAGE, "quote": QUOTE}]} for id_ in cc.REQUIRED],
    "groups": [{
        "id": "g", "title": "Other", "products": ["other"], "intro": "One.", "choose_them": "a", "choose_aouda": "b",
        "better": {"text": "It has SQL.", "sources": [{"product": "other", "text": "SQL", "url": PAGE, "quote": QUOTE}]},
        "rows": [{"label": "Views", "aouda": {"text": "Kept.", "url": "/guides/materialized/"},
                  "cells": {"other": {"text": "Not kept.", "url": PAGE, "quote": QUOTE, "also": [{"url": PAGE, "quote": "a second whole sentence"}]}}}],
    }],
}
HTML = "<html><script>var x = 1</script><p>So the view\n keeps <code>old</code> rows . And a second whole sentence.</p></html>"


class DataTests(unittest.TestCase):
    def check(self, change=lambda d: None):
        data = copy.deepcopy(DATA)
        change(data)
        return cc.check_data(data, TODAY)

    def cell(self, **members):
        def change(d):
            cell = d["groups"][0]["rows"][0]["cells"]["other"]
            cell.update(members)
        return self.check(change)

    def test_a_file_that_keeps_the_rules_is_fine(self):
        self.assertEqual([], self.check())

    def test_a_statement_with_no_quote_is_reported_and_what_was_searched_is_enough(self):
        self.assertIn("needs either the sentence", self.cell(quote=None)[0])
        self.assertEqual([], self.cell(quote=None, not_found="a policy in the access pages"))
        self.assertEqual(1, len(self.cell(not_found="both at once")))

    def test_a_quote_too_short_to_carry_a_statement_is_reported(self):
        self.assertIn("too short", self.cell(quote="view keeps")[0])

    def test_a_source_that_is_not_the_products_own_page_is_reported(self):
        self.assertIn("not the product's own page", self.cell(url="https://blog.test/other-review")[0])
        self.assertIn("no url", self.cell(url=None)[0])

    def test_a_second_source_is_held_to_the_same_rules(self):
        self.assertIn("not the product's own page", self.cell(also=[{"url": "https://blog.test/", "quote": QUOTE}])[0])

    def test_what_the_other_does_better_is_needed_and_sourced(self):
        self.assertEqual(2, len(self.check(lambda d: d["groups"][0].pop("better"))))
        self.assertEqual(1, len(self.check(lambda d: d["groups"][0]["better"].update(sources=[]))))

    def test_a_case_for_choosing_something_else_cannot_go_away(self):
        self.assertEqual(['choose_something_else: "sql-and-bi" is gone'], self.check(lambda d: d["choose_something_else"].pop(0)))

    def test_a_product_without_its_cell_is_reported(self):
        self.assertIn("its cells are not the group's products", self.check(lambda d: d["groups"][0]["products"].append("third"))[0])

    def test_our_side_links_a_page_of_this_site(self):
        self.assertIn("no page on this site", self.check(lambda d: d["groups"][0]["rows"][0]["aouda"].update(url="https://x.test/"))[0])

    def test_the_day_is_needed_and_not_in_the_future(self):
        self.assertIn("no `read`", self.check(lambda d: d.pop("read"))[0])
        self.assertIn("in the future", self.check(lambda d: d.update(read="2027-01-01"))[0])

    def test_a_speed_claim_and_a_forbidden_phrase_are_reported_but_not_in_a_quote(self):
        self.assertIn("nothing here was measured", self.cell(text="We are 3x faster.")[0])
        self.assertIn("fastest", self.cell(text="Aouda is the fastest.")[0])
        self.assertEqual([], self.cell(quote="the fastest view, 3x faster"))


class PageTests(unittest.TestCase):
    PAGE = "Read on **{{ c.read }}**. This page says nothing about speed.\n"

    def test_the_pages_own_text_is_held_to_the_rules_of_the_data(self):
        self.assertEqual([], cc.check_page(self.PAGE))
        self.assertIn("fastest", cc.check_page(self.PAGE + "Aouda is the fastest.")[0])
        self.assertIn("nothing here was measured", cc.check_page(self.PAGE + "It is 3x quicker.")[0])

    def test_the_page_shows_the_day_the_sources_were_read(self):
        self.assertIn("does not show the day", cc.check_page("No day.")[0])


class SourceTests(unittest.TestCase):
    def test_a_quote_is_found_across_tags_marks_and_spaces(self):
        problems, looked = cc.check_sources(DATA, lambda url: HTML)
        self.assertEqual([], problems)
        self.assertEqual(len(cc.REQUIRED) + 3, looked)

    def test_one_changed_word_is_reported(self):
        problems, _ = cc.check_sources(DATA, lambda url: HTML.replace("keeps", "drops"))
        self.assertEqual(len(cc.REQUIRED) + 2, len(problems))
        self.assertIn("is not on " + PAGE, problems[0])

    def test_a_page_that_cannot_be_read_is_reported_once(self):
        def gone(url):
            raise OSError("404")
        problems, looked = cc.check_sources(DATA, gone)
        self.assertEqual(([f"{PAGE}: not read (404)"], 0), (problems, looked))


if __name__ == "__main__":
    unittest.main()
