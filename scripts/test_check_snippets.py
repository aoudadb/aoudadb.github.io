#!/usr/bin/env python3
"""Tests of check-snippets.py: what it extracts, what it refuses, what it never prints, and one real run against a fake server."""
import importlib.util
import io
import os
import shutil
import socket
import sys
import tempfile
import textwrap
import time
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("check_snippets", os.path.join(HERE, "check-snippets.py"))
cs = importlib.util.module_from_spec(_spec)
sys.modules["check_snippets"] = cs
_spec.loader.exec_module(cs)

FAKE_SERVER = textwrap.dedent('''
    import http.server, sys
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(b'{"ready":true}')
        def log_message(self, *a): pass
    print("AOUDA-DEV-ADMIN email=a@b.c password=PW key=aouda_KEY123", flush=True)
    http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
''')

SILENT_SERVER = "import time\ntime.sleep(60)\n"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class ExtractTests(unittest.TestCase):
    def test_kinds_options_and_body(self):
        text = "intro\n<!-- snippet: f bash expect=hi timeout=5 -->\n```bash\necho hi\n```\nSave `a/b.txt`:\n<!-- snippet: f file path=a/b.txt -->\n```text\nx\n```\n"
        snips, problems = cs.extract(text, "p.md")
        self.assertEqual(problems, [])
        self.assertEqual([(s.kind, s.line) for s in snips], [("bash", 2), ("file", 7)])
        self.assertEqual(snips[0].opts, {"expect": ["hi"], "timeout": "5"})
        self.assertEqual(snips[0].body, "echo hi\n")
        self.assertEqual(snips[1].opts["path"], "a/b.txt")

    def test_another_comment_may_sit_between_marker_and_fence(self):
        text = "In `a.json`:\n\n<!-- snippet: f file path=a.json -->\n<!-- declaration-example -->\n```json\n{}\n```\n"
        snips, problems = cs.extract(text, "p.md")
        self.assertEqual((len(snips), problems), (1, []))

    def test_a_marker_with_no_fence_is_a_problem_not_a_skip(self):
        snips, problems = cs.extract("<!-- snippet: f bash -->\n\nsome prose\n", "p.md")
        self.assertEqual(snips, [])
        self.assertIn("p.md:1", problems[0])
        self.assertIn("fenced block", problems[0])

    def test_an_unknown_kind_and_missing_options_are_problems(self):
        text = ("<!-- snippet: f python -->\n```python\n1\n```\n"
                "<!-- snippet: f server -->\n```bash\nx\n```\n"
                "<!-- snippet: f file -->\n```text\ny\n```\n"
                "<!-- snippet: f bash oops -->\n```bash\nz\n```\n"
                "<!-- snippet: lonely -->\n```bash\nz\n```\n")
        snips, problems = cs.extract(text, "p.md")
        self.assertEqual(snips, [])
        self.assertEqual(len(problems), 5, problems)
        self.assertTrue(any("unknown snippet kind 'python'" in p for p in problems))
        self.assertTrue(any("ready=" in p for p in problems))
        self.assertTrue(any("path=" in p for p in problems))
        self.assertTrue(any("not key=value" in p for p in problems))
        self.assertTrue(any("<flow> <kind>" in p for p in problems))

    def test_an_option_the_kind_does_not_know_is_a_problem(self):
        for marker, said in (("bash expects=page_view", "no option 'expects'"), ("server ready=http://x/ expect=a", "no option 'expect'"),
                             ("bash timeout=5 timeout=6", "given twice"), ("bash timeout=5s", "not a number")):
            snips, problems = cs.extract(f"<!-- snippet: f {marker} -->\n```bash\ntrue\n```\n", "p.md")
            self.assertEqual((snips, len(problems)), ([], 1), marker)
            self.assertIn(said, problems[0])

    def test_expect_may_be_given_more_than_once(self):
        snips, problems = cs.extract("<!-- snippet: f bash expect=a expect=b -->\n```bash\ntrue\n```\n", "p.md")
        self.assertEqual((problems, snips[0].opts), ([], {"expect": ["a", "b"]}))

    def test_a_file_the_page_does_not_name_is_a_problem(self):
        block = "<!-- snippet: f file path=client/Program.cs -->\n```csharp\nx\n```\n"
        for before in ("", "Now a client:\n\n", "Edit `client/Program.cs`:\n\n```bash\nls\n```\n\n", "Edit `Program.cs`:\n\n"):
            snips, problems = cs.extract(before + block, "p.md")
            self.assertEqual((snips, len(problems)), ([], 1), before)
            self.assertIn("does not name 'client/Program.cs'", problems[0])
        snips, problems = cs.extract("Replace `client/Program.cs`\nwith this:\n\n" + block, "p.md")
        self.assertEqual((len(snips), problems), (1, []))

    def test_an_unclosed_block_is_a_problem(self):
        _, problems = cs.extract("<!-- snippet: f bash -->\n```bash\necho 1\n", "p.md")
        self.assertIn("never closes", problems[0])

    def test_a_marker_shown_inside_an_unmarked_fence_is_not_a_marker(self):
        text = "The syntax:\n\n```text\n<!-- snippet: <flow> file path=<file> run=\"<cmd>\" -->\n```\n\n<!-- snippet: f bash -->\n```bash\necho hi\n```\n"
        snips, problems = cs.extract(text, "p.md")
        self.assertEqual((problems, [s.body for s in snips]), ([], ["echo hi\n"]))

    def test_prose_that_mentions_snippet_is_not_a_marker(self):
        snips, problems = cs.extract("Write `<!-- snippet: f bash -->` before a fence.\n", "p.md")
        self.assertEqual((snips, problems), ([], []))


class CollectTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="cs-test-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def page(self, name, text):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_a_required_page_without_snippets_is_red(self):
        self.page("index.md", "no markers here\n")
        flows, problems = cs.collect(self.root, None, ["index.md"])
        self.assertEqual(flows, [])
        self.assertTrue(any("index.md: no runnable snippet" in p for p in problems))

    def test_a_required_page_that_does_not_exist_is_red(self):
        _, problems = cs.collect(self.root, None, ["gone.md"])
        self.assertTrue(any("does not exist" in p for p in problems))

    def test_flows_are_per_page_and_keep_file_order(self):
        both = "<!-- snippet: a bash -->\n```bash\n1\n```\n<!-- snippet: b bash -->\n```bash\n2\n```\n<!-- snippet: a bash -->\n```bash\n3\n```\n"
        self.page("x.md", both)
        self.page("y.md", "<!-- snippet: a bash -->\n```bash\n4\n```\n")
        flows, problems = cs.collect(self.root, None, [])
        self.assertEqual(problems, [])
        self.assertEqual([(f.page, f.name, [s.body for s in f.snippets]) for f in flows],
                         [("x.md", "a", ["1\n", "3\n"]), ("x.md", "b", ["2\n"]), ("y.md", "a", ["4\n"])])

    def test_a_page_in_a_skipped_directory_is_not_scanned(self):
        self.page("_drafts/d.md", "<!-- snippet: a bash -->\n```bash\n1\n```\n")
        flows, _ = cs.collect(self.root, None, [])
        self.assertEqual(flows, [])


class NugetAndSecretTests(unittest.TestCase):
    def test_the_config_clears_sources_and_maps_aouda_to_the_feed(self):
        cfg = cs.nuget_config("https://feed.example/v3/index.json", "bot", "SECRET-TOKEN")
        self.assertIn("<clear />", cfg)
        self.assertIn('pattern="Aouda.*"', cfg)
        self.assertIn("api.nuget.org", cfg)
        self.assertIn("SECRET-TOKEN", cfg)   # in the file, which lives in the scratch directory
        self.assertNotIn("packageSourceCredentials", cs.nuget_config("/some/dir", None, None))

    def test_a_feed_with_a_quote_cannot_break_the_xml(self):
        import xml.dom.minidom
        xml.dom.minidom.parseString(cs.nuget_config('https://f/"x"&y', 'u"ser', 'tok"en'))

    def test_a_jwt_or_a_key_nobody_told_it_about_is_removed_too(self):
        jwt = "eyJhbGciOiJSUzI1NiJ9.eyJhdWQiOiJfc2VydmVyYXV0aCJ9.c2lnbmF0dXJl"
        out = cs.redact(f"token {jwt} key aouda_abc123def_secret456xyz done", [])
        self.assertEqual(out, "token *** key *** done")

    def test_redact_removes_every_secret_and_ignores_empty_ones(self):
        self.assertEqual(cs.redact("a SECRET b aouda_K c", ["SECRET", "aouda_K", ""]), "a *** b *** c")

    def test_the_environment_of_a_flow_carries_no_aouda_variable_of_the_caller(self):
        os.environ["AOUDA_FEED_TOKEN"] = "SECRET-TOKEN"
        os.environ["AOUDA_TOKEN"] = "caller-key"
        try:
            env = cs.base_env("/h", "/w", "/s")
        finally:
            del os.environ["AOUDA_FEED_TOKEN"], os.environ["AOUDA_TOKEN"]
        self.assertNotIn("AOUDA_FEED_TOKEN", env)
        self.assertNotIn("AOUDA_TOKEN", env)
        self.assertEqual(env["HOME"], "/h")
        self.assertTrue(env["PATH"].startswith("/h/.dotnet/tools"))


class PreflightTests(unittest.TestCase):
    def test_no_feed_is_a_reason_not_to_run_unless_no_feed_is_asked_for(self):
        self.assertTrue(any("no package feed" in p for p in cs.preflight(None, False)))
        self.assertFalse(any("no package feed" in p for p in cs.preflight(None, True)))
        self.assertFalse(any("no package feed" in p for p in cs.preflight("/dir", False)))


class RunFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cs-run-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        with open(os.path.join(self.tmp, "fake_server.py"), "w") as f:
            f.write(FAKE_SERVER)
        with open(os.path.join(self.tmp, "silent_server.py"), "w") as f:
            f.write(SILENT_SERVER)
        self.port = free_port()
        self.fake = f"{sys.executable} {os.path.join(self.tmp, 'fake_server.py')} {self.port}"
        self.ready = f"http://127.0.0.1:{self.port}/ready"

    def flow(self, *blocks):
        fl = cs.Flow("p.md", "f")
        for n, (kind, opts, body) in enumerate(blocks, 1):
            fl.snippets.append(cs.Snippet("p.md", n * 10, "f", kind, opts, body))
        return fl

    def run_flow(self, fl, token=None):
        return cs.run_flow(fl, os.path.join(self.tmp, "scratch"), None, None, token, os.path.join(self.tmp, "logs"), log=lambda *_: None)

    def test_a_flow_with_a_server_runs_in_order_and_substitutes_the_key(self):
        fl = self.flow(
            ("server", {"ready": self.ready, "timeout": "20"}, self.fake + "\n"),
            ("bash", {}, "export AOUDA_TOKEN=<key>\nmkdir sub\ncd sub\n"),
            ("file", {"path": "note.txt"}, "hello\n"),
            ("bash", {"expect": ["aouda_KEY123"]}, 'echo "$AOUDA_TOKEN"; test -f note.txt; pwd\n'),
        )
        results = self.run_flow(fl)
        self.assertEqual([r.ok for r in results], [True] * 4, [r.detail for r in results])

    def test_what_a_block_exports_and_its_directory_carry_to_the_next(self):
        fl = self.flow(("bash", {}, "export A=1\nmkdir d && cd d\n"), ("bash", {"expect": ["1 d"]}, 'echo "$A $(basename "$PWD")"\n'))
        self.assertTrue(all(r.ok for r in self.run_flow(fl)))

    def test_a_failing_block_is_red_and_stops_the_flow(self):
        fl = self.flow(("bash", {}, "echo before\nfalse\necho after\n"), ("bash", {}, "echo never\n"))
        results = self.run_flow(fl)
        self.assertEqual([r.ok for r in results], [False])
        self.assertIn("exit 1", results[0].detail)
        self.assertIn("before", results[0].detail)
        self.assertNotIn("after", results[0].detail)

    def test_set_e_and_pipefail_hold_inside_a_block(self):
        results = self.run_flow(self.flow(("bash", {}, "false | cat\necho done\n")))
        self.assertFalse(results[0].ok)

    def test_an_expected_text_that_is_missing_is_red(self):
        results = self.run_flow(self.flow(("bash", {"expect": ["nothing", "page_view"]}, "echo nothing\n")))
        self.assertFalse(results[0].ok)
        self.assertIn("does not contain 'page_view'", results[0].detail)

    def test_a_flow_that_runs_no_bash_block_proves_nothing(self):
        results = self.run_flow(self.flow(("file", {"path": "a.txt"}, "x\n")))
        self.assertFalse(all(r.ok for r in results))
        self.assertIn("proved nothing", results[-1].detail)

    def test_key_before_any_server_is_red(self):
        results = self.run_flow(self.flow(("bash", {}, "echo <key>\n")))
        self.assertFalse(results[0].ok)
        self.assertIn("<key>", results[0].detail)

    def test_a_server_that_never_prints_its_line_is_red_with_what_it_said(self):
        fl = self.flow(("server", {"ready": self.ready, "timeout": "2"}, f"{sys.executable} {os.path.join(self.tmp, 'silent_server.py')}\n"),
                       ("bash", {}, "echo not reached\n"))
        results = self.run_flow(fl)
        self.assertEqual(len(results), 1)
        self.assertFalse(results[0].ok)
        self.assertIn("no AOUDA-DEV-ADMIN line", results[0].detail)

    def test_a_server_that_exits_at_once_is_red(self):
        results = self.run_flow(self.flow(("server", {"ready": self.ready, "timeout": "20"}, "echo refused >&2; exit 78\n")))
        self.assertFalse(results[0].ok)
        self.assertIn("exited with status 78", results[0].detail)
        self.assertIn("refused", results[0].detail)

    def test_neither_the_feed_token_nor_the_key_appears_in_a_failure(self):
        fl = self.flow(
            ("server", {"ready": self.ready, "timeout": "20"}, self.fake + "\n"),
            ("bash", {}, 'echo "token SECRET-TOKEN key <key>"\nexit 3\n'),
        )
        results = self.run_flow(fl, token="SECRET-TOKEN")
        self.assertFalse(results[-1].ok)
        text = results[-1].detail
        self.assertNotIn("SECRET-TOKEN", text)
        self.assertNotIn("aouda_KEY123", text)
        self.assertIn("***", text)
        kept = sorted(os.listdir(os.path.join(self.tmp, "logs")))   # the workflow uploads this directory from a public repository
        self.assertEqual(kept, ["02-line20.log", "server.err", "server.out"])
        for name in kept:
            with open(os.path.join(self.tmp, "logs", name)) as f:
                logged = f.read()
            for secret in ("SECRET-TOKEN", "aouda_KEY123", "password=PW"):
                self.assertNotIn(secret, logged, name)

    def test_the_server_is_stopped_when_the_flow_ends(self):
        fl = self.flow(("server", {"ready": self.ready, "timeout": "20"}, self.fake + "\n"), ("bash", {}, "true\n"))
        self.assertTrue(all(r.ok for r in self.run_flow(fl)))
        with socket.socket() as s:
            s.settimeout(1)
            self.assertNotEqual(s.connect_ex(("127.0.0.1", self.port)), 0, "the fake server still listens")

    def test_a_block_past_its_timeout_is_red(self):
        pids = os.path.join(self.tmp, "pids")
        results = self.run_flow(self.flow(("bash", {"timeout": "1"}, f"sleep 20 & echo $! > {pids}\nsleep 20 & echo $! >> {pids}\nwait\n")))
        self.assertFalse(results[0].ok)
        self.assertIn("timed out", results[0].detail)
        with open(pids) as f:
            for pid in f.read().split():
                self.assertFalse(self.runs(pid), "a process the block started outlives it")

    @staticmethod
    def runs(pid: str) -> bool:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                with open(f"/proc/{pid}/stat") as f:
                    if f.read().rsplit(")", 1)[1].split()[0] == "Z":
                        return False
            except (FileNotFoundError, ProcessLookupError):
                return False
            time.sleep(0.1)
        return True

    def test_a_port_another_server_holds_is_red_not_ready(self):
        with socket.socket() as other:
            other.bind(("127.0.0.1", self.port))
            other.listen()
            results = self.run_flow(self.flow(("server", {"ready": self.ready, "timeout": "20"}, self.fake + "\n")))
        self.assertFalse(results[0].ok)
        self.assertIn("already listens", results[0].detail)


FAKE_SETUP_SERVER = textwrap.dedent('''
    import http.server, sys
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
        def log_message(self, *a): pass
    http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
''')


class NewKindsExtractTests(unittest.TestCase):
    def test_a_quoted_value_keeps_its_spaces(self):
        snips, problems = cs.extract('<!-- snippet: f skip reason="the image is private, so it cannot run" -->\n```bash\ndocker run x\n```\n', "p.md")
        self.assertEqual(problems, [])
        self.assertEqual(snips[0].opts["reason"], "the image is private, so it cannot run")

    def test_a_skip_needs_a_reason_of_three_words(self):
        for marker in ("<!-- snippet: f skip -->", '<!-- snippet: f skip reason="no" -->', '<!-- snippet: f skip reason="too short" -->'):
            snips, problems = cs.extract(marker + "\n```bash\nx\n```\n", "p.md")
            self.assertEqual(snips, [], marker)
            self.assertIn("at least three words", problems[0], marker)

    def test_single_quotes_keep_the_double_quotes_of_a_json_expectation(self):
        snips, problems = cs.extract("""<!-- snippet: f bash expect='"rowsInserted":2' expect='"data":[[1]]' -->\n```bash\nx\n```\n""", "p.md")
        self.assertEqual((problems, snips[0].opts["expect"]), ([], ['"rowsInserted":2', '"data":[[1]]']))

    def test_an_unbalanced_quote_is_a_problem(self):
        snips, problems = cs.extract('<!-- snippet: f skip reason="oops -->\n```bash\nx\n```\n', "p.md")
        self.assertEqual(snips, [])
        self.assertIn("does not parse", problems[0])

    def test_a_harness_has_no_fence_and_needs_a_command(self):
        snips, problems = cs.extract('<!-- snippet: f harness run="dotnet new console -o app" -->\n\nprose\n', "p.md")
        self.assertEqual((len(snips), problems, snips[0].kind, snips[0].opts["run"]), (1, [], "harness", "dotnet new console -o app"))
        snips, problems = cs.extract("<!-- snippet: f harness -->\n", "p.md")
        self.assertEqual(snips, [])
        self.assertIn("needs run=", problems[0])

    def test_expect_or_fails_on_a_file_without_run_would_check_nothing(self):
        for opt in ("expect=x", "fails=x"):
            snips, problems = cs.extract(f"<!-- snippet: f file path=a.txt {opt} -->\n```text\nx\n```\n", "p.md")
            self.assertEqual(snips, [], opt)
            self.assertIn("nothing would be checked", problems[0], opt)

    def test_a_file_is_either_expected_to_succeed_or_to_fail(self):
        snips, problems = cs.extract('<!-- snippet: f file path=a.txt run="true" expect=x fails=y -->\n```text\nx\n```\n', "p.md")
        self.assertEqual(snips, [])
        self.assertIn("not both", problems[0])

    def test_a_block_in_a_list_item_or_a_quote_is_read_with_its_prefix_removed(self):
        text = "- item:\n  <!-- snippet: f bash -->\n  ```bash\n  echo a\n  ```\n> <!-- snippet: f bash -->\n> ```bash\n> echo b\n> ```\n"
        snips, problems = cs.extract(text, "p.md")
        self.assertEqual((problems, [s.body for s in snips]), ([], ["echo a\n", "echo b\n"]))

    def test_append_and_into_need_no_sentence_that_names_the_path(self):
        text = '<!-- snippet: f file path=p/Program.cs append=yes -->\n```csharp\nx\n```\n<!-- snippet: f file path=p/Program.cs into=s.cs -->\n```csharp\ny\n```\n'
        snips, problems = cs.extract(text, "p.md")
        self.assertEqual((len(snips), problems), (2, []))


    def test_a_run_that_expects_nothing_is_a_problem(self):
        snips, problems = cs.extract('<!-- snippet: f file path=P.cs run="dotnet run" -->\n```csharp\nx\n```\n', "p.md")
        self.assertEqual(snips, [])
        self.assertIn("proves nothing", problems[0])

    def test_before_and_after_are_for_a_block_that_is_run(self):
        for opt in ("before=x;", "after=x;"):
            snips, problems = cs.extract(f"In `P.cs`:\n<!-- snippet: f file path=P.cs {opt} -->\n```csharp\nx\n```\n", "p.md")
            self.assertEqual(snips, [], opt)
            self.assertIn("written as it stands", problems[0], opt)

    def test_a_harness_marker_between_the_sentence_and_the_file_does_not_hide_the_sentence(self):
        text = 'Save `a.json`:\n\n<!-- snippet: f harness run="true" -->\n<!-- snippet: f file path=a.json -->\n```json\n{}\n```\n'
        snips, problems = cs.extract(text, "p.md")
        self.assertEqual((len(snips), problems), (2, []))


class SurroundTests(unittest.TestCase):
    def test_before_goes_after_the_usings_and_after_goes_before_the_first_type(self):
        block = "using A;\nusing B;   // why\n\nvar x = y;\n\npublic sealed record R(int Id);\n"
        self.assertEqual(cs.surround(block, "var y = 1;", "Console.WriteLine(x);", True),
                         "using A;\nusing B;   // why\nvar y = 1;\n\nvar x = y;\n\nConsole.WriteLine(x);\npublic sealed record R(int Id);\n")

    def test_a_block_with_neither_usings_nor_types_has_them_at_its_ends(self):
        self.assertEqual(cs.surround("b();\n", "a();", "c();", True), "a();\nb();\nc();\n")

    def test_a_typescript_interface_ends_no_statements(self):
        block = 'import { a } from "x";\n\ninterface P {\n  id: number;\n}\nconst r = a();\n'
        self.assertEqual(cs.surround(block, "", "console.log(r);", False), block + "console.log(r);\n")

    def test_a_line_with_an_import_and_a_statement_stays_where_it_is(self):
        self.assertEqual(cs.compose("top();\n// @@BLOCK@@\n", 'import { fx } from "x"; await go();\n', True), 'top();\nimport { fx } from "x"; await go();\n')


class CoverageTests(unittest.TestCase):
    def test_a_language_nobody_listed_and_every_form_of_fence_is_found(self):
        for opening, closing in (("```js", "```"), ("```sql", "```"), ("```cs", "```"), ("```csharp title=x", "```"), ("``` csharp", "```"), ("~~~csharp", "~~~"), ("````json", "`````")):
            self.assertEqual(len(cs.unmarked_blocks(f"prose\n\n{opening}\nx\n{closing}\n\nprose\n", "p.md")), 1, opening)

    def test_an_unmarked_code_block_is_found_with_its_line(self):
        found = cs.unmarked_blocks("prose\n\n```csharp\nvar x = 1;\n```\n", "getting-started/index.md")
        self.assertEqual(len(found), 1)
        self.assertIn("getting-started/index.md:3", found[0])

    def test_a_marker_before_the_block_covers_it_whatever_its_kind(self):
        text = ('<!-- snippet: f skip reason="a fragment of the block above" -->\n```csharp\nx\n```\n'
                '<!-- golden: some-example -->\n```json\n{}\n```\n'
                '<!-- snippet: f bash -->\n<!-- declaration-example -->\n```bash\nx\n```\n')
        self.assertEqual(cs.unmarked_blocks(text, "p.md"), [])

    def test_blocks_of_other_languages_need_no_marker(self):
        self.assertEqual(cs.unmarked_blocks("```text\nout\n```\n```\ntree\n```\n```mermaid\nx\n```\n", "p.md"), [])

    def test_a_block_inside_a_list_item_or_a_quote_is_found(self):
        found = cs.unmarked_blocks("- a\n  ```ts\n  x\n  ```\n> ```csharp\n> y\n> ```\n", "p.md")
        self.assertEqual(len(found), 2)

    def test_the_block_after_a_marked_one_is_not_covered_by_it(self):
        text = '<!-- snippet: f skip reason="the output of the command above" -->\n```json\n{}\n```\n\n```json\n{}\n```\n'
        self.assertEqual(len(cs.unmarked_blocks(text, "p.md")), 1)

    def test_a_fence_inside_another_is_not_a_block_of_its_own(self):
        text = '<!-- snippet: f skip reason="a page as it is written" -->\n````markdown\n```bash\nx\n```\n````\n'
        self.assertEqual(cs.unmarked_blocks(text, "p.md"), [])

    def test_collect_applies_the_guard_to_a_covered_page_only(self):
        root = tempfile.mkdtemp(prefix="cs-cover-")
        self.addCleanup(shutil.rmtree, root, True)
        for name in ("getting-started/index.md", "other.md"):
            os.makedirs(os.path.dirname(os.path.join(root, name)), exist_ok=True)
            with open(os.path.join(root, name), "w") as f:
                f.write("<!-- snippet: f bash -->\n```bash\necho 1\n```\n\n```csharp\nx\n```\n")
        _, problems = cs.collect(root, None, [])
        self.assertEqual([p for p in problems if "no `snippet:` marker" in p], ["getting-started/index.md:6: " + problems[0].split(": ", 1)[1]])

    def test_an_unknown_scaffold_is_a_problem_of_the_page(self):
        root = tempfile.mkdtemp(prefix="cs-scaffold-")
        self.addCleanup(shutil.rmtree, root, True)
        with open(os.path.join(root, "x.md"), "w") as f:
            f.write("<!-- snippet: f file path=a.cs into=nope.cs -->\n```csharp\nx\n```\n")
        _, problems = cs.collect(root, None, [])
        self.assertTrue(any("no such scaffold" in p for p in problems), problems)


class NewKindsRunTests(RunFlowTests):
    """The new kinds, on the same fixture as the old ones."""

    def test_a_file_that_runs_is_green_on_exit_0_with_its_expected_text(self):
        results = self.run_flow(self.flow(("file", {"path": "a.txt", "run": "cat a.txt", "expect": ["hello"]}, "hello\n")))
        self.assertTrue(all(r.ok for r in results), [r.detail for r in results])

    def test_a_file_that_runs_and_prints_the_wrong_thing_is_red(self):
        results = self.run_flow(self.flow(("file", {"path": "a.txt", "run": "cat a.txt", "expect": ["bye"]}, "hello\n")))
        self.assertFalse(results[0].ok)
        self.assertIn("does not contain 'bye'", results[0].detail)

    def test_a_file_whose_command_fails_is_red_with_the_tail(self):
        results = self.run_flow(self.flow(("file", {"path": "a.txt", "run": "echo boom >&2; exit 3"}, "x\n")))
        self.assertFalse(results[0].ok)
        self.assertIn("exit 3", results[0].detail)
        self.assertIn("boom", results[0].detail)

    def test_fails_is_green_only_when_the_command_fails_with_the_text(self):
        ok = self.run_flow(self.flow(("file", {"path": "a.txt", "run": "echo NU1212 >&2; exit 1", "fails": "NU1212"}, "x\n")))
        self.assertTrue(ok[0].ok, ok[0].detail)

    def test_fails_is_red_when_the_command_now_succeeds(self):
        results = self.run_flow(self.flow(("file", {"path": "a.txt", "run": "true", "fails": "NU1212"}, "x\n")))
        self.assertFalse(results[0].ok)
        self.assertIn("out of date", results[0].detail)

    def test_fails_is_red_when_it_fails_for_another_reason(self):
        results = self.run_flow(self.flow(("file", {"path": "a.txt", "run": "echo other >&2; exit 1", "fails": "NU1212"}, "x\n")))
        self.assertFalse(results[0].ok)
        self.assertIn("without 'NU1212'", results[0].detail)

    def serve(self, status):
        import http.server
        import threading

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(status)
                self.end_headers()
                self.wfile.write(b'{"error":"REFUSED analytics"}')

            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_port}/x"

    def test_a_refused_curl_is_red_although_curl_exits_0_and_the_text_is_there(self):
        url = self.serve(401)
        for command in (f"curl -s {url}\n", f"curl -s {url}; echo\n", f"curl -s {url} | cat\n"):
            results = self.run_flow(self.flow(("bash", {"expect": ["analytics"]}, command)))
            self.assertFalse(results[0].ok, command)
            self.assertIn("REFUSED", results[0].detail, command)   # the server's words are in the report

    def test_a_curl_that_is_answered_or_that_fails_by_itself_is_left_alone(self):
        ok, refused = self.serve(200), self.serve(409)
        results = self.run_flow(self.flow(("bash", {"expect": ["analytics"]}, f"curl -s {ok}\n"), ("bash", {"expect": ["refused=22"]}, f"curl -fsS {refused} || echo refused=$?\n")))
        self.assertTrue(all(r.ok for r in results), [r.detail for r in results])

    def test_before_and_after_are_in_the_file_that_runs(self):
        fl = self.flow(("file", {"path": "a.sh", "before": "x=4", "after": "echo got $x", "run": "bash a.sh", "expect": ["got 5"]}, "x=$((x+1))\n"))
        results = self.run_flow(fl)
        self.assertTrue(all(r.ok for r in results), [r.detail for r in results])

    def test_append_adds_to_the_file(self):
        fl = self.flow(("file", {"path": "a.txt"}, "one\n"), ("file", {"path": "a.txt", "append": "yes", "run": "cat a.txt", "expect": ["one\ntwo"]}, "two\n"))
        results = self.run_flow(fl)
        self.assertTrue(all(r.ok for r in results), [r.detail for r in results])

    def test_into_puts_the_block_in_the_scaffold_and_moves_its_usings_up(self):
        old = cs.SCAFFOLD_DIR
        cs.SCAFFOLD_DIR = os.path.join(self.tmp, "scaffolds")
        self.addCleanup(setattr, cs, "SCAFFOLD_DIR", old)
        os.makedirs(cs.SCAFFOLD_DIR)
        with open(os.path.join(cs.SCAFFOLD_DIR, "s.cs"), "w") as f:
            f.write("using System;\nvar db = 1;\n// @@BLOCK@@\nvar end = 2;\n")
        block = "using System.Text;\nvar x = db + 1;\n"
        results = self.run_flow(self.flow(("file", {"path": "P.cs", "into": "s.cs", "run": "cat P.cs", "expect": ["using System.Text;\nusing System;\nvar db = 1;\nvar x = db + 1;\nvar end = 2;"]}, block)))
        self.assertTrue(all(r.ok for r in results), [r.detail for r in results])

    def test_a_skip_is_not_run_and_a_flow_of_skips_alone_is_not_vacuous(self):
        results = self.run_flow(self.flow(("skip", {"reason": "the image is private"}, "exit 9\n")))
        self.assertTrue(results[0].ok)
        self.assertIn("skipped", results[0].detail)

    def test_a_skip_may_hold_placeholders_that_nothing_fills(self):
        results = self.run_flow(self.flow(("skip", {"reason": "the token is a placeholder"}, "curl -H <admin-token> <key>\n")))
        self.assertTrue(results[0].ok, results[0].detail)

    def test_a_skip_does_not_make_a_flow_that_ran_nothing_else_green(self):
        results = self.run_flow(self.flow(("skip", {"reason": "the image is private"}, "x\n"), ("file", {"path": "a.txt"}, "x\n")))
        self.assertIn("proved nothing", results[-1].detail)

    def test_a_harness_runs_its_command_and_its_environment_carries(self):
        fl = self.flow(("harness", {"run": "export WHO=harness"}, ""), ("bash", {"expect": ["harness"]}, "echo $WHO\n"))
        self.assertTrue(all(r.ok for r in self.run_flow(fl)))

    def test_a_setup_server_is_ready_on_its_health_url_and_needs_no_key(self):
        with open(os.path.join(self.tmp, "setup_server.py"), "w") as f:
            f.write(FAKE_SETUP_SERVER)
        cmd = f"{sys.executable} {os.path.join(self.tmp, 'setup_server.py')} {self.port}\n"
        fl = self.flow(("server", {"ready": self.ready, "setup": "yes", "timeout": "20"}, cmd), ("bash", {"expect": ["ok"]}, f"curl -s {self.ready}\n"))
        results = self.run_flow(fl)
        self.assertTrue(all(r.ok for r in results), [r.detail for r in results])

    def test_admin_token_is_replaced_from_a_harness_and_never_printed(self):
        fl = self.flow(("harness", {"run": "export AOUDA_ADMIN_TOKEN=tok-SECRET-1"}, ""),
                       ("bash", {"expect": ["with tok-SECRET-1"]}, "echo with <admin-token>\n"),
                       ("bash", {}, "echo <admin-token>; exit 3\n"))
        results = self.run_flow(fl)
        self.assertTrue(results[1].ok, results[1].detail)
        self.assertFalse(results[2].ok)
        self.assertNotIn("tok-SECRET-1", results[2].detail)

    def test_admin_token_before_a_harness_set_it_is_red(self):
        results = self.run_flow(self.flow(("bash", {}, "echo <admin-token>\n")))
        self.assertFalse(results[0].ok)
        self.assertIn("<admin-token>", results[0].detail)

    def test_a_server_without_setup_still_waits_for_its_admin_line(self):
        with open(os.path.join(self.tmp, "setup_server.py"), "w") as f:
            f.write(FAKE_SETUP_SERVER)
        cmd = f"{sys.executable} {os.path.join(self.tmp, 'setup_server.py')} {self.port}\n"
        results = self.run_flow(self.flow(("server", {"ready": self.ready, "timeout": "2"}, cmd)))
        self.assertFalse(results[0].ok)
        self.assertIn("no AOUDA-DEV-ADMIN line", results[0].detail)


class MainTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="cs-main-")
        self.addCleanup(shutil.rmtree, self.root, True)
        with open(os.path.join(self.root, "q.md"), "w") as f:
            f.write("<!-- snippet: f bash -->\n```bash\necho 1\n```\n")

    def run_main(self, *argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cs.main(["--root", self.root, *argv])
        return code, buf.getvalue()

    def test_list_runs_nothing_and_reports_a_missing_required_page(self):
        code, out = self.run_main("--list", "--require", "q.md")
        self.assertEqual(code, 0)
        self.assertIn("q.md:1  flow=f  bash", out)
        code, out = self.run_main("--list", "--require", "missing.md")
        self.assertEqual(code, 1)
        self.assertIn("PROBLEM", out)

    def test_page_alone_checks_that_page_and_requires_it(self):
        code, out = self.run_main("--list", "--page", "q.md")
        self.assertEqual((code, "1 snippets in 1 flows, 0 problems" in out), (0, True), out)
        code, out = self.run_main("--list", "--page", "missing.md")
        self.assertEqual(code, 1)

    def test_the_summary_counts_a_harness_step_apart_from_the_pages_blocks(self):
        with open(os.path.join(self.root, "q.md"), "w") as f:
            f.write('<!-- snippet: f harness run="true" -->\n<!-- snippet: f bash -->\n```bash\necho 1\n```\n<!-- snippet: f skip reason="not run for this test" -->\n```bash\nx\n```\n')
        code, out = self.run_main("--page", "q.md", "--no-feed", "--out", os.path.join(self.root, "logs"))
        self.assertEqual((code, "1 blocks run, 1 skipped with a reason, 1 harness steps, 0 red" in out), (0, True), out)

    def test_no_feed_is_exit_2_not_green(self):
        old = os.environ.pop("AOUDA_FEED_URL", None)
        try:
            code, out = self.run_main("--require", "q.md")
        finally:
            if old is not None:
                os.environ["AOUDA_FEED_URL"] = old
        self.assertEqual(code, 2)
        self.assertIn("no package feed", out)

    def test_the_default_required_pages_are_the_quick_starts_and_the_two_getting_started_pages(self):
        self.assertEqual(cs.REQUIRED_PAGES, ["index.md", "ai/quick-start.md", "ai/index.md", "ai/local-cli-testing.md", "guides/build-apps.md",
                                             "getting-started/index.md", "getting-started/testing.md"])
        self.assertEqual(cs.COVERED_PAGES, ["getting-started/index.md", "getting-started/testing.md"])

    def test_this_repository_marks_every_required_page(self):
        flows, problems = cs.collect(cs.ROOT, None, cs.REQUIRED_PAGES)
        self.assertEqual(problems, [])
        self.assertEqual({f.page for f in flows} & set(cs.REQUIRED_PAGES), set(cs.REQUIRED_PAGES))


if __name__ == "__main__":
    unittest.main()
