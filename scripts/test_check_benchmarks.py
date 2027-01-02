"""Tests for check-benchmarks.py: python3 -m unittest discover -s scripts -p "test_*.py" (builds throwaway data only)."""

import copy
import importlib.util
import os
import sys
import tempfile
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("check_benchmarks", os.path.join(_HERE, "check-benchmarks.py"))
cb = importlib.util.module_from_spec(_spec)
sys.modules["check_benchmarks"] = cb
_spec.loader.exec_module(cb)

WITH = "An update took a quarter of a second, and the server took fewer commits than were offered, and a trigger was fresher."
DATA = {
    "release": "0.20.1", "measured_on": "Measured.", "not_published": "Reading by key is not published yet.", "general_notice": "Marks.",
    "summary": ["ClickHouse® and Valkey® and Redis® were measured."], "method": ["Three runs."], "fairness": ["Matched."],
    "not_tested_method": ["A power loss."],
    "reproduce": {"intro": "Run.", "commands": "bench.py run X", "after": "Kept."},
    "notices": [{"system": "ClickHouse", "text": "ClickHouse is a registered trademark of ClickHouse, Inc."},
                {"system": "DuckDB", "text": "DuckDB is a trademark."}, {"system": "Valkey", "text": "Valkey is a trademark."},
                {"system": "Redis", "text": "Redis is a registered trademark of Redis Ltd."}],
    "sections": [{
        "id": "memory", "title": "Memory", "claim": "memory-control", "level": "strict", "kernel": "7.0.0-48", "measured": "a night",
        "asked": "Is it killed?", "setup": ["DuckDB and ClickHouse ran."], "tables": [{"id": "mp-1", "title": "MP-1: a burst", "intro": "", "notes": []}],
        "losses": ["Aouda's server refused 27 of 48 clients."], "supports": "Aouda was not killed.", "with": WITH,
        "not_tested": ["Less than 4 GiB."],
    }],
}
TABLES = {"tables": [
    {"id": "mp-1", "row": "MP-1", "heading": "h", "header": ["System", "Answered"], "rows": [["Aouda server", "**27** of 52"], ["DuckDB", "52 of 52"]]},
    {"id": "machine", "row": "method", "heading": "m", "header": ["", ""], "rows": [["CPU", "Xeon"]]},
]}
SLOTS = [{"id": "kills", "value": 0, "unit": "kills", "scoreboard": "MP-1", "version": "0.20.1", "runs": 3}]


def check(data=None, tables=None, slots=SLOTS):
    return cb.check_data(data or DATA, tables or TABLES, slots)


def mutated(fn):
    data = copy.deepcopy(DATA)
    fn(data)
    return data


class DataTests(unittest.TestCase):
    def test_a_file_that_keeps_the_rules_is_fine(self):
        self.assertEqual([], check())

    def test_a_section_with_no_losses_is_refused_unless_it_says_none(self):
        self.assertEqual(["section memory: no `losses`: a section shows its losses, or says `no_loss: true`"], check(mutated(lambda d: d["sections"][0].update(losses=[]))))
        self.assertEqual([], check(mutated(lambda d: d["sections"][0].update(losses=[], no_loss=True))))

    def test_a_section_without_its_kernel_or_its_companions_is_refused(self):
        self.assertIn("section memory: the kernel `7.0` is not a kernel release such as 7.0.0-56", check(mutated(lambda d: d["sections"][0].update(kernel="7.0"))))
        self.assertIn("section memory: what must stand with the supported sentence is under 15 words", check(mutated(lambda d: d["sections"][0].update(**{"with": "Short."}))))

    def test_a_table_that_is_not_generated_is_reported(self):
        self.assertIn("section memory: the table `mp-9` is not in benchmark_tables.yml",
                      check(mutated(lambda d: d["sections"][0]["tables"].append({"id": "mp-9", "title": "x"}))))

    def test_a_generated_table_no_section_shows_is_reported_and_so_is_one_shown_twice(self):
        tables = copy.deepcopy(TABLES)
        tables["tables"].append({"id": "mp-2", "row": "MP-2", "heading": "h", "header": ["A"], "rows": [["x"]]})
        self.assertEqual(["table mp-2: in benchmark_tables.yml and shown by no section"], check(tables=tables))
        self.assertEqual(["table mp-1: shown more than once"],
                         check(mutated(lambda d: d["sections"][0]["tables"].append({"id": "mp-1", "title": "again"}))))

    def test_a_row_wider_than_its_header_is_reported(self):
        tables = copy.deepcopy(TABLES)
        tables["tables"][0]["rows"][0].append("extra")
        self.assertEqual(["table mp-1: a row of 3 cells under a header of 2"], check(tables=tables))

    def test_private_words_are_reported_in_the_prose_and_in_a_cell(self):
        for word in ("BL-2215", "runs/P03/counted", "ADR 0066", "a model called Opus", "/home/kb"):
            self.assertTrue(check(mutated(lambda d: d["sections"][0]["losses"].append(f"See {word}."))), word)
        tables = copy.deepcopy(TABLES)
        tables["tables"][0]["rows"][0][1] = "27 (BL-2213)"
        self.assertTrue(check(tables=tables))

    def test_nothing_of_the_keyed_read_runs_is_allowed(self):
        self.assertTrue(check(mutated(lambda d: d["sections"][0]["losses"].append("In KV-1 it was slow."))))
        self.assertTrue(check(mutated(lambda d: d["sections"][0]["losses"].append("workload A took 139 requests a second"))))

    def test_redis_is_named_only_where_it_may_be(self):
        self.assertTrue(check(mutated(lambda d: d["sections"][0]["losses"].append("Redis was faster."))))

    def test_aouda_is_not_offered_as_a_cache(self):
        self.assertTrue(check(mutated(lambda d: d["sections"][0]["losses"].append("Use Aouda as a cache."))))
        self.assertTrue(check(mutated(lambda d: d["sections"][0]["losses"].append("It replaces Valkey."))))

    def test_a_word_positioning_forbids_is_reported(self):
        self.assertTrue(check(mutated(lambda d: d["sections"][0]["losses"].append("The fastest of them."))))

    def test_a_system_with_no_notice_is_reported_and_so_is_a_notice_for_no_system(self):
        self.assertEqual(["the page names QuestDB and has no trademark notice for it"],
                         check(mutated(lambda d: d["sections"][0]["setup"].append("QuestDB ran."))))
        self.assertEqual(["notice for QuestDB, which nothing on the page names"],
                         check(mutated(lambda d: d["notices"].append({"system": "QuestDB", "text": "QuestDB is named."}))))

    def test_a_slot_with_a_value_must_be_a_row_shown_of_this_release(self):
        self.assertEqual(["positioning number kills: row LR-3 is not a table of the benchmarks page"], check(slots=[dict(SLOTS[0], scoreboard="LR-3")]))
        self.assertEqual(["positioning number kills: measured on 0.20.0, the page is of 0.20.1"], check(slots=[dict(SLOTS[0], version="0.20.0")]))
        self.assertEqual([], check(slots=[dict(SLOTS[0], value=None, scoreboard=None)]))


def page(body):
    return f"<html><body><main>{body}</main></body></html>"


def built(root, tables_html, order=("table", "losses", "supports"), first="ClickHouse® Valkey® Redis®"):
    parts = {"table": f"<h3>MP-1: a burst</h3>{tables_html}<h3>machine</h3><table><tr><td>CPU</td><td>Xeon</td></tr></table>"
                      "<table><tr><td>v</td></tr></table>",
             "losses": "<p>Aouda's server refused 27 of 48 clients.</p>", "supports": "<p>Aouda was not killed.</p>"}
    body = f"<p>{first} 7.0.0-48</p>" + "".join(parts[k] for k in order)
    body += "<p>Reading by key is not published yet.</p>" + "".join(f"<p>{n['text']}</p>" for n in DATA["notices"])
    os.makedirs(os.path.join(root, "benchmarks"))
    with open(os.path.join(root, "benchmarks", "index.html"), "w", encoding="utf-8") as f:
        f.write(page(body))


TABLE_HTML = "<table><tr><td>Aouda server</td><td><strong>27</strong> of 52</td></tr><tr><td>DuckDB</td><td>52 of 52</td></tr></table>"


class SiteTests(unittest.TestCase):
    def run_site(self, data=None, tables=None, **kw):
        data = data or copy.deepcopy(DATA)
        tables = copy.deepcopy(tables or TABLES)
        tables["tables"].append({"id": "versions", "row": "method", "heading": "v", "header": ["v"], "rows": [["v"]]})
        with tempfile.TemporaryDirectory() as root:
            built(root, TABLE_HTML, **kw)
            return cb.check_site(data, tables, root)

    def test_a_built_page_that_keeps_the_rules_is_fine(self):
        self.assertEqual([], self.run_site())

    def test_a_cell_that_is_not_on_the_page_is_reported(self):
        tables = copy.deepcopy(TABLES)
        tables["tables"][0]["rows"][1][1] = "53 of 52"
        self.assertEqual(['benchmarks/: table mp-1: 1 cell(s) are not on the page as the file has them, the first "53 of 52"'], self.run_site(tables=tables))

    def test_losses_after_the_supported_sentence_are_reported(self):
        self.assertEqual(["benchmarks/: section memory: the losses are not between the last table and the supported sentence"],
                         self.run_site(order=("table", "supports", "losses")))

    def test_a_first_mention_without_the_mark_is_reported(self):
        self.assertEqual(["benchmarks/: the first mention of Valkey has no ®, which its trademark policy asks for"],
                         self.run_site(first="ClickHouse® Valkey Redis®"))

    def test_a_missing_page_is_reported(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(["benchmarks/index.html: not built"], cb.check_site(DATA, TABLES, root))


if __name__ == "__main__":
    unittest.main()
