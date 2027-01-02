"""Tests for check-positioning.py: python3 -m unittest discover -s scripts -p "test_*.py" (builds throwaway trees only)."""

import copy
import importlib.util
import os
import sys
import tempfile
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("check_positioning", os.path.join(_HERE, "check-positioning.py"))
cp = importlib.util.module_from_spec(_spec)
sys.modules["check_positioning"] = cp
_spec.loader.exec_module(cp)

BASE = "https://example.test"
CONFIG = {"url": BASE, "description": "One line.", "footer_content": "Aouda &mdash; a database"}
DATA = {
    "tagline": "A database", "description": "One line.", "kind": "An engine.", "licence": "L.", "mcp": "M.",
    "paragraph": "An app's tables and `its` rules.", "early_access": {"status": "Early."}, "not_today": ["No SQL."],
    "claims": [{
        "id": "memory", "area": "Memory", "claim": "It holds a ceiling.", "limit": "Not when embedded.",
        "evidence": [{"text": "sizing", "url": "/guides/sizing/#ceiling"}],
        "numbers": [{"id": "kills", "value": None, "unit": None, "version": None, "runs": None, "scoreboard": None}],
    }],
}
INDEX = ("<head><meta name=\"description\" content=\"A database\" /></head><p>An engine. L. Early. No SQL.</p><h1 id=\"a\">A</h1><p>An app\u2019s tables and <code>its</code> rules.</p><p>It holds a\nceiling.</p><p>Not when embedded.</p>")
LLMS = f"# A\n\n> An app's tables and `its` rules.\n\n- An engine. L. M. Early. No SQL.\n- It holds a ceiling. Limit: Not when embedded. [sizing]({BASE}/guides/sizing/#ceiling)\n"
FULL = (f"# A\n\n## Contents\n\n- [Home]({BASE}/) (1 KB)\n- [Sizing]({BASE}/guides/sizing/) (1 KB)\n\nLeft out, read on the site:\n\n"
        f"- [Changelog]({BASE}/CHANGELOG/)\n\n===== {BASE}/ =====\n\nhome\n\n===== {BASE}/guides/sizing/ =====\n\ntext [x]({BASE}/)\n")


def with_number(**members):
    data = copy.deepcopy(DATA)
    data["claims"][0]["numbers"][0].update(members)
    return data


class DataTests(unittest.TestCase):
    def check(self, data, config=CONFIG):
        return cp.check_data(data, config)

    def test_a_file_that_keeps_the_rules_is_fine(self):
        self.assertEqual([], self.check(DATA))

    def test_a_claim_without_a_limit_or_evidence_is_reported(self):
        data = copy.deepcopy(DATA)
        data["claims"][0].update(limit=" ", evidence=[])
        self.assertEqual(["claim memory: no `limit`", "claim memory: no evidence"], self.check(data))

    def test_an_id_used_twice_is_reported(self):
        data = copy.deepcopy(DATA)
        data["claims"].append(copy.deepcopy(data["claims"][0]))
        self.assertEqual(["claim memory: the id is used twice"], self.check(data))

    def test_a_number_with_everything_behind_it_is_fine_zero_included(self):
        self.assertEqual([], self.check(with_number(value=0, unit="kills", version="1.0.0", runs=3, scoreboard="M-1", alongside="The others too.")))

    def test_a_value_with_no_scoreboard_row_or_too_few_runs_is_reported(self):
        self.assertEqual(["number kills: a value with no `scoreboard`"],
                         self.check(with_number(value=0, unit="kills", version="1.0.0", runs=3, alongside="A.")))
        self.assertEqual(["number kills: a value from 1 runs; at least 3"],
                         self.check(with_number(value=0, unit="kills", version="1.0.0", runs=1, scoreboard="M-1", alongside="A.")))
        self.assertEqual(["number kills: a value from no stated runs; at least 3"],
                         self.check(with_number(value=0, unit="kills", version="1.0.0", scoreboard="M-1", alongside="A.")))

    def test_a_value_with_nothing_alongside_it_is_reported(self):
        self.assertEqual(["number kills: a value with no `alongside`"],
                         self.check(with_number(value=0, unit="kills", version="1.0.0", runs=3, scoreboard="M-1")))
        self.assertEqual(["number kills: a value with no `alongside`"],
                         self.check(with_number(value=0, unit="kills", version="1.0.0", runs=3, scoreboard="M-1", alongside=" ")))

    def test_a_held_claim_says_why(self):
        data = copy.deepcopy(DATA)
        data["claims"][0]["held"] = True
        self.assertEqual(["claim memory: held, with no `held_reason`"], self.check(data))
        data["claims"][0]["held_reason"] = "Not measured again yet."
        self.assertEqual([], self.check(data))
        data["claims"][0]["held"] = "yes"
        self.assertEqual(["claim memory: `held` is true or absent"], self.check(data))

    def test_the_config_description_must_be_the_files(self):
        self.assertEqual(["_config.yml: `description` is not positioning.yml's"], self.check(DATA, dict(CONFIG, description="Another.")))

    def test_a_footer_that_tells_another_story_is_reported(self):
        self.assertEqual(["_config.yml: `footer_content` does not carry positioning.yml's tagline"],
                         self.check(DATA, dict(CONFIG, footer_content="Aouda &mdash; something else")))

    def test_what_must_not_be_said_is_reported(self):
        for said in ("Zero maintenance.", "The fastest engine.", "AI-native.", "It replaces Redis.", "A Valkey replacement.",
                     "It never runs out of memory.", "Run schema diff --access.", "See docs/tasks/X.", "Measured on d03-x."):
            data = copy.deepcopy(DATA)
            data["claims"][0]["claim"] = said
            self.assertEqual(1, len(self.check(data)), said)


class SiteTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.write("index.html", INDEX)
        self.write("guides/sizing/index.html", '<h2 id="ceiling">c</h2>')
        self.write("CHANGELOG/index.html", "<p>c</p>")
        self.write("llms.txt", LLMS)
        self.write("llms-full.txt", FULL)

    def write(self, rel, text):
        path = os.path.join(self._tmp.name, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def check(self, data=DATA):
        return cp.check_site(data, CONFIG, self._tmp.name)

    def test_pages_that_quote_the_file_are_fine(self):
        self.assertEqual([], self.check())

    def test_a_page_that_says_it_in_its_own_words_is_reported(self):
        self.write("llms.txt", LLMS.replace("tables and", "tables plus"))
        self.assertEqual(["llms.txt: the paragraph is not positioning.yml's"], self.check())
        self.write("llms.txt", LLMS)
        self.write("index.html", INDEX.replace("Not when embedded.", ""))
        self.assertEqual(["index.html: claim memory's limit is not positioning.yml's"], self.check())

    def test_a_value_is_on_both_pages_with_what_stands_alongside_it(self):
        data = with_number(value=0, unit="kills", version="1.0.0", runs=3, scoreboard="M-1", label="kernel kills", alongside="The others too.")
        line = "0 kills kernel kills (1.0.0). The others too."
        self.write("index.html", INDEX + f"<p><strong>0 kills</strong> kernel kills (1.0.0). The others too.</p>")
        self.write("llms.txt", LLMS.replace("It holds a ceiling.", f"It holds a ceiling. {line}"))
        self.assertEqual([], self.check(data))
        self.write("llms.txt", LLMS.replace("It holds a ceiling.", "It holds a ceiling. 0 kills kernel kills (1.0.0)."))
        self.assertEqual(["llms.txt: number kills's value and what stands alongside it is not positioning.yml's"], self.check(data))
        self.write("index.html", INDEX)
        self.assertEqual(["index.html: number kills's value and what stands alongside it is not positioning.yml's",
                          "llms.txt: number kills's value and what stands alongside it is not positioning.yml's"], self.check(data))

    def test_a_held_claim_is_on_no_page_and_the_others_still_are(self):
        data = copy.deepcopy(DATA)
        data["claims"].append({"id": "cache", "area": "Cache", "claim": "It stands in for a cache.", "limit": "Only embedded.",
                               "held": True, "held_reason": "Not measured again yet.", "evidence": [{"text": "sizing", "url": "/guides/sizing/#ceiling"}]})
        self.assertEqual([], self.check(data))
        self.write("index.html", INDEX + "<p>It stands in for a cache.</p>")
        self.assertEqual(["index.html: claim cache is held and its text is on the page"], self.check(data))
        self.write("index.html", INDEX)
        self.write("llms.txt", LLMS + "- Only embedded.\n")
        self.assertEqual(["llms.txt: claim cache is held and its text is on the page"], self.check(data))

    def test_a_dropped_not_today_or_licence_or_mcp_line_is_reported(self):
        self.write("llms.txt", LLMS.replace("L. M. Early. No SQL.", "Early."))
        self.assertEqual(["llms.txt: `licence` is not positioning.yml's",
                          "llms.txt: what it does not do today (No SQL....) is not positioning.yml's",
                          "llms.txt: `mcp` is not positioning.yml's"], self.check())

    def test_a_first_page_described_in_other_words_is_reported(self):
        self.write("index.html", INDEX.replace('content="A database"', 'content="A columnar engine"'))
        self.assertEqual(["index.html: its description is not positioning.yml's tagline"], self.check())

    def test_a_forbidden_phrase_written_on_the_page_itself_is_reported(self):
        self.write("index.html", INDEX + "<p>Zero maintenance</p>")
        self.assertEqual(1, len(self.check()))

    def test_a_guide_that_offers_a_held_cache_is_reported(self):
        held = copy.deepcopy(DATA)
        held["claims"].append({"id": "queryable-cache", "area": "C", "held": True, "held_reason": "r", "claim": "As a cache it is.", "limit": "No expiry.", "evidence": [], "numbers": []})
        for said in ("Production cache (low sensitivity)", "Is this a cache or a database?", "analytical queries, caching, and time-series workloads",
                     "new <span>CacheEntry</span>(1)", "-d '{ \"name\": \"cache\" }'", "sub-millisecond latency"):
            self.write("getting-started/index.html", f"<p>{said}</p>")
            self.write("llms-full.txt", FULL.replace("\nLeft out", f"- [G]({BASE}/getting-started/) (1 KB)\n\nLeft out") + f"\n===== {BASE}/getting-started/ =====\n\ng\n")
            self.assertEqual(1, len(self.check(held)), said)
            self.assertEqual([], self.check(), said)
        self.write("getting-started/index.html", "<p>The page cache keeps pages. An endpoint's answer may be cached. A cache of the keys.</p>")
        self.assertEqual([], self.check(held))
        self.write("getting-started/index.html", "<p>The fastest way</p>")
        self.assertEqual(1, len(self.check()))

    def test_an_evidence_link_with_no_such_anchor_is_reported(self):
        self.write("guides/sizing/index.html", '<h2 id="floor">c</h2>')
        self.assertEqual(["claim memory: evidence /guides/sizing/#ceiling: no #ceiling on /guides/sizing/",
                          f"llms.txt: {BASE}/guides/sizing/#ceiling: no #ceiling on /guides/sizing/"], self.check())

    def test_a_relative_link_or_a_missing_page_in_llms_txt_is_reported(self):
        self.write("llms.txt", LLMS + f"- [a](/guides/sizing/)\n- [b]({BASE}/gone/)\n- [c]({BASE}/llms-full.txt)\n")
        self.assertEqual(["llms.txt: /guides/sizing/ is not an absolute link into the site",
                          f"llms.txt: {BASE}/gone/: no such page"], self.check())

    def test_an_llms_txt_that_grew_into_an_index_is_reported(self):
        self.write("llms.txt", LLMS + "- a line\n" * 60)
        self.assertIn("at most 45", self.check()[0])

    def test_a_page_missing_from_llms_full_is_reported(self):
        self.write("guides/new/index.html", "<p>n</p>")
        self.assertEqual(["llms-full.txt: /guides/new/ is neither in it nor named as left out"], self.check())

    def test_a_page_listed_in_llms_full_without_its_text_is_reported(self):
        self.write("llms-full.txt", FULL.split(f"\n===== {BASE}/guides/sizing/")[0])
        self.assertEqual(["llms-full.txt: /guides/sizing/ is in the contents and its text is not in the file"], self.check())

    def test_liquid_or_a_relative_link_left_in_llms_full_is_reported(self):
        self.write("llms-full.txt", FULL + "{{ site.url }} {% if x %} [a](/b/)\n")
        self.assertEqual(["llms-full.txt: Liquid left in it", "llms-full.txt: /b/ is not an absolute link"], self.check())

    def test_a_link_split_over_two_lines_or_to_no_page_in_llms_full_is_reported(self):
        self.write("llms-full.txt", FULL + f"[a\nb](../guides/sizing.md#ceiling) [c]({BASE}/gone/) [d](https://other.test/x)\n")
        self.assertEqual(["llms-full.txt: ../guides/sizing.md#ceiling is not an absolute link",
                          f"llms-full.txt: {BASE}/gone/: no such page"], self.check())

    def test_a_site_that_was_not_built_is_reported(self):
        os.remove(os.path.join(self._tmp.name, "llms-full.txt"))
        self.assertEqual(["llms-full.txt: not built"], self.check())


if __name__ == "__main__":
    unittest.main()
