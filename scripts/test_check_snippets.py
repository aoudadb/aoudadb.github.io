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

    def test_no_feed_is_exit_2_not_green(self):
        old = os.environ.pop("AOUDA_FEED_URL", None)
        try:
            code, out = self.run_main("--require", "q.md")
        finally:
            if old is not None:
                os.environ["AOUDA_FEED_URL"] = old
        self.assertEqual(code, 2)
        self.assertIn("no package feed", out)

    def test_the_default_required_pages_are_the_three_quick_starts(self):
        self.assertEqual(cs.REQUIRED_PAGES, ["index.md", "ai/quick-start.md", "ai/index.md", "ai/local-cli-testing.md", "guides/build-apps.md"])

    def test_this_repository_marks_every_required_page(self):
        flows, problems = cs.collect(cs.ROOT, None, cs.REQUIRED_PAGES)
        self.assertEqual(problems, [])
        self.assertEqual({f.page for f in flows} & set(cs.REQUIRED_PAGES), set(cs.REQUIRED_PAGES))


if __name__ == "__main__":
    unittest.main()
