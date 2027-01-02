#!/usr/bin/env python3
"""Run the quick starts: every marked snippet of a page, in order, against a server built from the packages a user installs.

A marker on the line before a fence says the block is run:

    <!-- snippet: <flow> server ready=http://localhost:5433/ready [timeout=120] -->
    <!-- snippet: <flow> bash [timeout=600] [expect=<text> ...] -->
    <!-- snippet: <flow> file path=client/Program.cs [run="dotnet run --project client" expect=<text> | fails=<text>] [append=yes] [into=<scaffold>] [before=<code>] [after=<code>] -->
    <!-- snippet: <flow> skip reason="why this block is not run" -->
    <!-- snippet: <flow> harness run="a command the page does not show" [expect=<text>] -->

- A flow is the blocks of one page that share a name. They run in file order, in one scratch directory, in one
  per-flow HOME, so `dotnet tool install -g` and `npm install` touch nothing of the machine's. Flows of other pages do not share anything.
- `server` is the start command. It runs in the background; the checker waits for its `AOUDA-DEV-ADMIN email=… password=… key=…` line on
  standard output and for `ready=` to answer 200, and stops it (its own process group) when the flow ends. Something that already listens
  on that port is red: its answer would be taken for the server's.
- A marker's words are split as a shell splits them: a value with a space, or with a double quote (`expect='"ok":true'`), is in single quotes.
- `bash` runs with `set -euo pipefail`; with `expect=<text>` (repeatable) its output must contain the text (a run that
  prints nothing proves nothing). What a block exports, and the directory it ends in, carry to the next one, as they do for a reader who
  types the blocks into one shell. A `curl` the server refuses (status 400 or more) fails the block: curl itself exits 0, and a 401 would be green. `<key>` in a block is replaced with the key the server printed, and `<admin-token>` with `$AOUDA_ADMIN_TOKEN` when a harness set it.
- `file` writes the block to `path` (relative to where the flow's last block left off): the text is what the reader copies. A marker is a
  comment nobody sees on the page, so the paragraph before the block must name the same path.
- `file` with `run="…"` runs the command after the file is written and is green on exit 0 with every `expect=`; with `fails=<text>` it is green only when
  the command fails and prints the text (a page that says "this fails with X" is held to it). `append=yes` adds the block to the end of the file.
  `into=<scaffold>` puts the block at the `// @@BLOCK@@` line of `scripts/snippet-scaffolds/<scaffold>` (its `using` lines move to the top): a fragment
  that the page shows without the `db` or `client` it uses runs in that context. `before=` and `after=` are statements put before the block's own (after its
  `using` lines) and after them (before the types it declares): a variable the page leaves to the reader, and the line that prints the result.
  `run=` needs an `expect=` or a `fails=`: a program that compiles, reads nothing and prints nothing would be green.
- `skip` is a block that is not run, and says why (`reason`, at least three words): the reason is printed by `--list`. `harness` has no fence: it runs a
  command the page does not show (a project to create), which is scaffolding and never a claim. `server setup=yes` starts a server without `--dev-admin`
  (setup mode): it is ready when `ready=` (its `/health`) answers 200, and no key is read.
- A `file` that is run (`run=`), appended or put into a scaffold need not be named in the sentence before it: the reader is not told to save it, the check places it.
- **Coverage.** In the pages of COVERED_PAGES every fenced block must have a marker before it (`snippet:`, `golden:` or `declaration-example:`), whatever its
  language, `~~~` fences and fences with a title included; only a fence with no language, or `text` or `mermaid` (a tree, a diagram), needs none. An
  unmarked block is red, so a new example cannot be added unchecked.
- An option a kind does not know is an error: a mistyped `expect` would check nothing and be green.

Packages come from the feed named by `--feed` / AOUDA_FEED_URL (a directory or a URL), with AOUDA_FEED_USER and AOUDA_FEED_TOKEN when it
needs a login; nuget.org stays for everything that is not `Aouda.*`. The token is read from the environment, written to a NuGet.config in
the scratch directory, and removed from every line this script prints and every log it keeps, as the server's key and password are.

Exit 0 green; 1 a snippet failed, or a page that must have snippets has none; 2 the check could not run (no feed, no dotnet / node / npm).
`--list` prints the snippets and runs nothing. Standard library only."""
from __future__ import annotations

import argparse
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REQUIRED_PAGES = ["index.md", "ai/quick-start.md", "ai/index.md", "ai/local-cli-testing.md", "guides/build-apps.md",
                  "getting-started/index.md", "getting-started/testing.md"]
COVERED_PAGES = ["getting-started/index.md", "getting-started/testing.md"]   # every code block here is run, or says why it is not
UNCOVERED_LANGS = {"", "text", "mermaid"}   # a tree or a diagram; every other language is an example, one nobody thought of included
SCAFFOLD_DIR = os.path.join(HERE, "snippet-scaffolds")
PLACE = "@@BLOCK@@"
SKIP_DIRS = {".git", "_site", ".jekyll-cache", "vendor", "node_modules", ".bundle", ".claude", "__pycache__", "_drafts"}
KINDS = {"server": ("ready", "timeout", "setup"), "bash": ("expect", "timeout"),   # a kind and the options it knows
         "file": ("path", "run", "expect", "fails", "append", "into", "before", "after", "timeout"),
         "skip": ("reason",), "harness": ("run", "expect", "timeout")}
DEV_ADMIN = re.compile(r"^AOUDA-DEV-ADMIN\s+(?P<fields>.*)$")
_MARK = re.compile(r"^<!--\s*snippet:(?P<rest>.*?)-->\s*$")
_FENCE = re.compile(r"^(?P<pre>[ \t]*(?:>[ \t]?)*)(?P<ticks>`{3,})(?P<lang>[A-Za-z0-9_+-]*)\s*$")   # a fence in a list item or a quote has a prefix
_ANY_FENCE = re.compile(r"^(?P<pre>[ \t]*(?:>[ \t]?)*)(?P<ticks>`{3,}|~{3,})[ \t]*(?P<lang>[^\s`]*)(?P<rest>[^`]*)$")   # what Markdown takes for a fence: the guard looks for these
_TYPE = re.compile(r"^(?:(?:public|internal|file|sealed|abstract|static|partial|readonly)\s+)*(?:class|record|enum|struct|interface)\s+\w")   # C#: no statement may follow
_USING = re.compile(r"^(using\s+(static\s+)?[A-Za-z_][\w.]*\s*;|import\s[^;]+;)\s*(//.*)?$")   # a C# using directive, or a one-line TypeScript import
DEFAULT_TIMEOUT = 600
SERVER_TIMEOUT = 120


class SnippetError(Exception):
    """A marker the checker cannot honour: reported with its page and line, and it makes the check red."""


@dataclass
class Snippet:
    page: str
    line: int
    flow: str
    kind: str
    opts: dict
    body: str

    @property
    def where(self) -> str:
        return f"{self.page}:{self.line}"


@dataclass
class Result:
    snippet: Snippet
    ok: bool
    seconds: float
    detail: str = ""


@dataclass
class Flow:
    page: str
    name: str
    snippets: list = field(default_factory=list)


def paragraph_before(lines: list[str], i: int) -> str:
    """The visible text just before line index `i`: the paragraph above it, or nothing when a block or a heading's gap is there."""
    i -= 1
    while i >= 0 and (not lines[i].strip() or _MARK.match(_plain(lines[i]))):   # a harness marker in between is not visible either
        i -= 1
    out: list[str] = []
    while i >= 0 and lines[i].strip() and not lines[i].startswith(("```", "<!--")):
        out.insert(0, lines[i])
        i -= 1
    return " ".join(out)


def _plain(line: str) -> str:
    """A line without its indentation and quote marks: a comment in a list item or a blockquote is still a comment."""
    return line.strip().lstrip(">").strip()


def _strip_prefix(line: str, pre: str) -> str:
    """A line of a block that sits in a list item or a quote, without the prefix its fence has."""
    if line.startswith(pre):
        return line[len(pre):]
    return line.lstrip(" \t>")


def extract(text: str, page: str) -> tuple[list[Snippet], list[str]]:
    """(snippets, problems). A marker with no fence after it, an unknown kind or a missing option is a problem, never skipped."""
    lines = text.split("\n")
    snippets: list[Snippet] = []
    problems: list[str] = []
    i = 0
    while i < len(lines):
        m = _MARK.match(_plain(lines[i]))
        if not m:
            fm = _FENCE.match(lines[i].rstrip())
            i += 1
            if fm:   # a fence no marker precedes: what is in it is shown, not a marker (this README shows the syntax in one)
                while i < len(lines) and _strip_prefix(lines[i], fm.group("pre")).rstrip() != fm.group("ticks"):
                    i += 1
                i += 1
            continue
        mark_line = i + 1
        try:
            words = shlex.split(m.group("rest"))
        except ValueError as e:
            problems.append(f"{page}:{mark_line}: the marker does not parse ({e}): quote a value that has spaces")
            i += 1
            continue
        i += 1
        if len(words) < 2:
            problems.append(f"{page}:{mark_line}: a snippet marker needs `<flow> <kind>` (kinds: {', '.join(KINDS)})")
            continue
        flow, kind, opts = words[0], words[1], {}
        bad = False
        for w in words[2:]:
            if "=" not in w:
                problems.append(f"{page}:{mark_line}: option {w!r} is not key=value")
                bad = True
                continue
            k, v = w.split("=", 1)
            if kind in KINDS and k not in KINDS[kind]:
                problems.append(f"{page}:{mark_line}: a {kind} snippet has no option {k!r} (it has: {', '.join(KINDS[kind])})")
                bad = True
            elif k == "expect":
                opts.setdefault("expect", []).append(v)
            elif k in opts:
                problems.append(f"{page}:{mark_line}: option {k!r} is given twice")
                bad = True
            else:
                opts[k] = v
        if "timeout" in opts and not opts["timeout"].isdigit():
            problems.append(f"{page}:{mark_line}: timeout={opts['timeout']!r} is not a number of seconds")
            bad = True
        needs_fence = kind != "harness"
        if kind not in KINDS:
            problems.append(f"{page}:{mark_line}: unknown snippet kind {kind!r} (kinds: {', '.join(KINDS)})")
            bad = True
        elif kind == "server" and "ready" not in opts:
            problems.append(f"{page}:{mark_line}: a server snippet needs ready=<url>")
            bad = True
        elif kind == "server" and opts.get("setup", "yes") != "yes":
            problems.append(f"{page}:{mark_line}: setup={opts['setup']!r}: the only value is setup=yes")
            bad = True
        elif kind == "skip" and len(opts.get("reason", "").split()) < 3:
            problems.append(f"{page}:{mark_line}: a skip snippet needs reason=\"…\" of at least three words: a block that is not run says why")
            bad = True
        elif kind == "harness" and not opts.get("run"):
            problems.append(f"{page}:{mark_line}: a harness snippet needs run=\"<command>\"")
            bad = True
        elif kind == "file":
            if "path" not in opts:
                problems.append(f"{page}:{mark_line}: a file snippet needs path=<file>")
                bad = True
            elif opts.get("append", "yes") != "yes":
                problems.append(f"{page}:{mark_line}: append={opts['append']!r}: the only value is append=yes")
                bad = True
            elif ("expect" in opts or "fails" in opts) and "run" not in opts:
                problems.append(f"{page}:{mark_line}: expect= and fails= on a file snippet check the output of run=, which is missing: nothing would be checked")
                bad = True
            elif "run" in opts and not {"expect", "fails"} & set(opts):
                problems.append(f"{page}:{mark_line}: run= without expect= or fails=: a program that prints nothing proves nothing (after= can print the result)")
                bad = True
            elif {"before", "after"} & set(opts) and "run" not in opts:
                problems.append(f"{page}:{mark_line}: before= and after= are for a block that is run (run=): a file the reader copies is written as it stands")
                bad = True
            elif "fails" in opts and "expect" in opts:
                problems.append(f"{page}:{mark_line}: a file snippet has expect= (it must succeed) or fails= (it must fail), not both")
                bad = True
            elif not {"into", "append", "run"} & set(opts) and opts["path"] not in paragraph_before(lines, mark_line - 1):
                problems.append(f"{page}:{mark_line}: the paragraph before the block does not name {opts['path']!r}: the marker is a comment, so a "
                                "reader is not told where to save the file")
                bad = True
        while i < len(lines) and re.match(r"^<!--.*-->\s*$", _plain(lines[i])) and not _MARK.match(_plain(lines[i])):
            i += 1   # another one-line comment (a `declaration-example` marker) may sit between this marker and the fence
        if not needs_fence:
            if not bad:
                snippets.append(Snippet(page, mark_line, flow, kind, opts, ""))
            continue
        fm = _FENCE.match(lines[i].rstrip()) if i < len(lines) else None
        if not fm:
            problems.append(f"{page}:{mark_line}: the marker is not followed by a fenced block on the next line")
            continue
        pre, ticks = fm.group("pre"), fm.group("ticks")
        i += 1
        body: list[str] = []
        while i < len(lines) and _strip_prefix(lines[i], pre).rstrip() != ticks:
            body.append(_strip_prefix(lines[i], pre))
            i += 1
        if i >= len(lines):
            problems.append(f"{page}:{mark_line}: the block after the marker never closes")
            continue
        i += 1
        if not bad:
            snippets.append(Snippet(page, mark_line, flow, kind, opts, "\n".join(body) + "\n"))
    return snippets, problems


_KNOWN_MARKS = ("snippet:", "golden:", "declaration-example:")


def unmarked_blocks(text: str, page: str) -> list[str]:
    """The fenced blocks, of any language but a diagram's, that no marker precedes: in a COVERED page such a block is red."""
    lines = text.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        fm = _ANY_FENCE.match(lines[i].rstrip())
        if not fm:
            i += 1
            continue
        pre, ticks, lang, start = fm.group("pre"), fm.group("ticks"), fm.group("lang").lower(), i
        j = start - 1
        marked = False
        while j >= 0 and re.match(r"^<!--.*-->\s*$", _plain(lines[j])):
            marked = marked or any(k in lines[j] for k in _KNOWN_MARKS)
            j -= 1
        i += 1
        while i < len(lines) and not re.fullmatch(re.escape(ticks[0]) + "{%d,}" % len(ticks), _strip_prefix(lines[i], pre).strip()):
            i += 1
        i += 1
        if lang not in UNCOVERED_LANGS and not marked:
            out.append(f"{page}:{start + 1}: a {lang} block has no `snippet:` marker: run it, or mark it `skip reason=\"…\"` (this page's examples are all checked)")
    return out


def tracked_pages(root: str) -> list[str]:
    out = []
    for dirpath, dirnames, files in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(files):
            if name.endswith(".md"):
                out.append(os.path.relpath(os.path.join(dirpath, name), root).replace(os.sep, "/"))
    return out


def collect(root: str, pages: list[str] | None, require: list[str]) -> tuple[list[Flow], list[str]]:
    """Every flow of the pages (all pages with a marker when `pages` is None), and the problems: bad markers, and a
    required page with no snippet — a check that ran nothing must not be green."""
    names = list(pages) if pages else tracked_pages(root)
    for r in require:
        if r not in names:
            names.append(r)
    flows: list[Flow] = []
    problems: list[str] = []
    for page in names:
        path = os.path.join(root, page)
        if not os.path.exists(path):
            if page in require:
                problems.append(f"{page}: a page that must have runnable snippets does not exist")
            continue
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if "snippet:" not in text:
            snips, probs = [], []
        else:
            snips, probs = extract(text, page)
        problems += probs
        if page in COVERED_PAGES:
            problems += unmarked_blocks(text, page)
        for s in snips:
            if s.kind == "file" and "into" in s.opts and not os.path.exists(os.path.join(SCAFFOLD_DIR, s.opts["into"])):
                problems.append(f"{s.where}: into={s.opts['into']!r}: no such scaffold in scripts/snippet-scaffolds/")
        if page in require and not snips:
            problems.append(f"{page}: no runnable snippet (a quick start page must carry `<!-- snippet: ... -->` blocks)")
        by_name: dict[str, Flow] = {}
        for s in snips:
            fl = by_name.setdefault(s.flow, Flow(page, s.flow))
            fl.snippets.append(s)
        flows += by_name.values()
    return flows, problems


_TOKENISH = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*|aouda_[A-Za-z0-9]{6,}_[A-Za-z0-9]{6,}")   # a JWT, a key: a log is uploaded from a public repository


def redact(text: str, secrets: list[str]) -> str:
    for s in secrets:
        if s:
            text = text.replace(s, "***")
    return _TOKENISH.sub("***", text)


def nuget_config(feed: str, user: str | None, token: str | None) -> str:
    """The NuGet.config of a flow: the Aouda feed for `Aouda.*`, nuget.org for the rest, and nothing of the user's machine."""
    from xml.sax.saxutils import quoteattr
    src = [f'    <add key="aouda-feed" value={quoteattr(feed)} />', '    <add key="nuget.org" value="https://api.nuget.org/v3/index.json" />']
    cred = ""
    if token:
        cred = ("  <packageSourceCredentials>\n    <aouda-feed>\n"
                f'      <add key="Username" value={quoteattr(user or "token")} />\n'
                f'      <add key="ClearTextPassword" value={quoteattr(token)} />\n'
                "    </aouda-feed>\n  </packageSourceCredentials>\n")
    return ('<?xml version="1.0" encoding="utf-8"?>\n<configuration>\n  <packageSources>\n    <clear />\n' + "\n".join(src) +
            '\n  </packageSources>\n  <packageSourceMapping>\n'
            '    <packageSource key="aouda-feed"><package pattern="Aouda.*" /></packageSource>\n'
            '    <packageSource key="nuget.org"><package pattern="*" /></packageSource>\n  </packageSourceMapping>\n' + cred +
            "</configuration>\n")


def base_env(home: str, work: str, state: str) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("AOUDA_", "ASPNETCORE_", "DOTNET_"))}
    for keep in ("DOTNET_ROOT", "DOTNET_EnableWriteXorExecute"):   # where .NET is, and a runtime switch some kernels need
        if keep in os.environ:
            env[keep] = os.environ[keep]
    env.update({
        "HOME": home, "PWD": work, "AOUDA_STATE_DIR": state, "SNIPPET_SCAFFOLDS": SCAFFOLD_DIR,
        "DOTNET_CLI_TELEMETRY_OPTOUT": "1", "DOTNET_NOLOGO": "1", "DOTNET_SKIP_FIRST_TIME_EXPERIENCE": "1",
        "NO_COLOR": "1", "CI": "1",
        # no build server may outlive the flow: it would hold a HOME that is deleted, and the output pipe of the block that started it
        "MSBUILDDISABLENODEREUSE": "1", "DOTNET_CLI_USE_MSBUILD_SERVER": "0", "UseSharedCompilation": "false",
        "PATH": os.path.join(home, ".dotnet", "tools") + os.pathsep + env.get("PATH", ""),
    })
    return env


def parse_env0(data: bytes) -> dict:
    out = {}
    for item in data.split(b"\0"):
        if b"=" in item:
            k, v = item.split(b"=", 1)
            out[k.decode("utf-8", "replace")] = v.decode("utf-8", "replace")
    return out


# `curl` exits 0 when the server answers 401 or 409, so a block whose call was refused would be green. A call that asks for its own failure (`-f`) is left alone.
CURL_FAILS = """curl() {
  local a; for a in "$@"; do case "$a" in --fail*|-f|-[a-zA-Z]*f|-f[a-zA-Z]*|-[a-zA-Z]*f[a-zA-Z]*) command curl "$@"; return;; esac; done
  command curl --fail-with-body "$@"
}"""


def run_bash(body: str, env: dict, cwd: str, timeout: int) -> tuple[int, str, dict | None]:
    """Run a block under `set -euo pipefail`; returns (status, output, the environment it ended with, or None when it failed)."""
    dump = os.path.join(env["HOME"], ".envdump")
    if os.path.exists(dump):
        os.remove(dump)
    script = f"set -euo pipefail\n{CURL_FAILS}\n{body}\nenv -0 > {dump}\n"
    p = subprocess.Popen(["bash", "-c", script], cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        raw = p.communicate(timeout=timeout)
        out, status = b"".join(raw).decode("utf-8", "replace"), p.returncode
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)   # the group: bash alone would leave what it started running
        except ProcessLookupError:
            pass
        raw = p.communicate()
        return 124, b"".join(raw).decode("utf-8", "replace") + f"\n[timed out after {timeout} s]", None
    if status != 0 or not os.path.exists(dump):
        return status or 1, out, None
    with open(dump, "rb") as f:
        return 0, out, parse_env0(f.read())


class Server:
    """The `server` snippet's process: its own process group, its output in files, stopped by the group id it was started with. The raw
    output holds the admin's key and password, so it stays in the scratch directory `rawdir`; `keep_logs` writes what may be kept."""

    def __init__(self, body: str, env: dict, cwd: str, rawdir: str):
        self.out_path = os.path.join(rawdir, "server.out")
        self.err_path = os.path.join(rawdir, "server.err")
        self._out = open(self.out_path, "wb")
        self._err = open(self.err_path, "wb")
        self.proc = subprocess.Popen(["bash", "-c", "set -e\n" + body], cwd=cwd, env=env, stdout=self._out, stderr=self._err,
                                     start_new_session=True)
        self.key: str | None = None
        self.password: str | None = None

    def wait_ready(self, ready_url: str, timeout: float, setup: bool = False) -> str | None:
        """None when the server printed its line and answered ready (a setup-mode server prints none, and answers on its health URL); else why it did not."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                return f"the server exited with status {self.proc.returncode} before it was ready"
            if self.key is None and not setup:
                self.key = self._read_key()
            if self.key is not None or setup:
                try:
                    with urllib.request.urlopen(ready_url, timeout=3) as r:
                        if r.status == 200:
                            return None
                except Exception:
                    pass
            time.sleep(0.5)
        if self.key is None and not setup:
            return f"no AOUDA-DEV-ADMIN line on standard output within {timeout:.0f} s"
        return f"{ready_url} did not answer 200 within {timeout:.0f} s"

    def _read_key(self) -> str | None:
        self._out.flush()
        with open(self.out_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                m = DEV_ADMIN.match(line.strip())
                if m:
                    fields = dict(p.split("=", 1) for p in m.group("fields").split() if "=" in p)
                    if fields.get("key"):
                        self.password = fields.get("password")
                        return fields["key"]
        return None

    def tail(self, n: int = 25) -> str:
        parts = []
        for label, path in (("stdout", self.out_path), ("stderr", self.err_path)):
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    parts.append(f"--- server {label} (last {n} lines) ---\n" + "".join(f.readlines()[-n:]))
            except OSError:
                pass
        return "\n".join(parts)

    def stop(self) -> None:
        if self.proc.poll() is None:
            for sig, wait in ((signal.SIGTERM, 15), (signal.SIGKILL, 5)):
                try:
                    os.killpg(self.proc.pid, sig)
                except ProcessLookupError:
                    break
                try:
                    self.proc.wait(wait)
                    break
                except subprocess.TimeoutExpired:
                    continue
        for fh in (self._out, self._err):
            fh.close()

    def keep_logs(self, logdir: str, secrets: list[str]) -> None:
        for path in (self.out_path, self.err_path):
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
            with open(os.path.join(logdir, os.path.basename(path)), "w", encoding="utf-8") as f:
                f.write(redact(text, secrets))


def compose(scaffold: str, block: str, cs: bool) -> str:
    """The scaffold with `block` at its placeholder line. In C# and TypeScript the block's `using` / `import` lines move to the top: a fragment that shows them
    among its statements is what a reader would paste into a file, and a using after a statement is an error."""
    lines = block.rstrip("\n").split("\n")
    hoisted = [ln for ln in lines if cs and _USING.match(ln)]
    body = "\n".join(ln for ln in lines if not (cs and _USING.match(ln)))
    out = []
    for ln in scaffold.split("\n"):
        out.append(body if PLACE in ln else ln)
    text = "\n".join(out)
    top = [h for h in dict.fromkeys(hoisted) if h not in text]
    return ("\n".join(top) + "\n" if top else "") + text


def surround(block: str, before: str, after: str, cs: bool) -> str:
    """The block with `before` after its leading `using` / `import` lines and `after` at the end of its statements: in C# before the first type it
    declares, since no statement may follow one."""
    lines = block.rstrip("\n").split("\n")
    top = max((n + 1 for n, ln in enumerate(lines) if _USING.match(ln)), default=0)
    end = next((n for n, ln in enumerate(lines) if cs and n >= top and _TYPE.match(ln)), len(lines))
    return "\n".join(lines[:top] + ([before] if before else []) + lines[top:end] + ([after] if after else []) + lines[end:]) + "\n"


def listens(url: str) -> bool:
    """Whether something accepts connections where `url` points."""
    u = urllib.parse.urlsplit(url)
    try:
        with socket.create_connection((u.hostname or "localhost", u.port or (443 if u.scheme == "https" else 80)), timeout=2):
            return True
    except OSError:
        return False


def installed_packages(home: str) -> list[str]:
    """`aouda.cli 0.20.1` and the like: what the flow restored, so the log says which packages it ran against."""
    out = []
    for base in (os.path.join(home, ".nuget", "packages"), os.path.join(home, ".dotnet", "tools", ".store")):
        if os.path.isdir(base):
            for name in sorted(os.listdir(base)):
                if name.startswith("aouda."):
                    for ver in sorted(os.listdir(os.path.join(base, name))):
                        out.append(f"{name} {ver}")
    return out


def run_flow(flow: Flow, scratch: str, feed: str | None, user: str | None, token: str | None, logdir: str, log=print,
             expect_version: str | None = None) -> list[Result]:
    secrets = [token or ""]
    fdir = os.path.join(scratch, re.sub(r"[^A-Za-z0-9_.-]+", "_", f"{flow.page}-{flow.name}"))
    home, work, state = (os.path.join(fdir, d) for d in ("home", "work", "state"))
    for d in (home, work, state):
        os.makedirs(d, exist_ok=True)
    os.makedirs(logdir, exist_ok=True)
    if feed:
        with open(os.path.join(work, "NuGet.config"), "w", encoding="utf-8") as f:
            f.write(nuget_config(feed, user, token))
    env = base_env(home, work, state)
    cwd = work
    results: list[Result] = []
    server: Server | None = None
    ran_block = False
    try:
        for n, s in enumerate(flow.snippets, 1):
            t0 = time.monotonic()
            if s.kind == "skip":   # not run, so its placeholders are not looked at
                results.append(Result(s, True, 0.0, "skipped: " + s.opts["reason"]))
                continue
            key = server.key if server else None
            body = s.body.replace("<key>", key) if key else s.body
            if "<key>" in body:
                results.append(Result(s, False, 0.0, "the block uses <key> before any server printed one"))
                break
            admin_token = env.get("AOUDA_ADMIN_TOKEN")   # a harness sets it where the page says "the token aouda init prints"
            if admin_token:
                secrets.append(admin_token)
                body = body.replace("<admin-token>", admin_token)
            if "<admin-token>" in body:
                results.append(Result(s, False, 0.0, "the block uses <admin-token> before a harness set AOUDA_ADMIN_TOKEN"))
                break
            if s.kind == "file":
                path = os.path.join(cwd, s.opts["path"])
                os.makedirs(os.path.dirname(path) or cwd, exist_ok=True)
                text = surround(body, s.opts.get("before", ""), s.opts.get("after", ""), s.opts["path"].endswith(".cs")) if {"before", "after"} & set(s.opts) else body
                if "into" in s.opts:
                    with open(os.path.join(SCAFFOLD_DIR, s.opts["into"]), encoding="utf-8") as f:
                        text = compose(f.read(), text, s.opts["path"].endswith((".cs", ".ts")))
                with open(path, "a" if "append" in s.opts else "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
                if "run" not in s.opts:
                    results.append(Result(s, True, time.monotonic() - t0, f"wrote {s.opts['path']}"))
                    continue
            if s.kind in ("file", "harness"):
                ran_block = True
                command = s.opts["run"].replace("<key>", key or "<key>")
                status, out, new_env = run_bash(command, env, cwd, int(s.opts.get("timeout", DEFAULT_TIMEOUT)))
                with open(os.path.join(logdir, f"{n:02d}-line{s.line}.log"), "w", encoding="utf-8") as f:
                    f.write(redact(out, secrets))
                tail = "\n".join(redact(out, secrets).rstrip().split("\n")[-40:])
                if "fails" in s.opts:
                    if status == 0:
                        results.append(Result(s, False, time.monotonic() - t0, f"`{s.opts['run']}` succeeded, and the page says it fails with {s.opts['fails']!r}: "
                                                                               f"the claim is out of date\n{tail}"))
                        break
                    if s.opts["fails"] not in out:
                        results.append(Result(s, False, time.monotonic() - t0, f"`{s.opts['run']}` failed without {s.opts['fails']!r} (exit {status})\n{tail}"))
                        break
                    results.append(Result(s, True, time.monotonic() - t0, "failed as the page says"))
                    continue
                if status != 0 or new_env is None:
                    results.append(Result(s, False, time.monotonic() - t0, f"`{s.opts['run']}` exit {status}\n{tail}"))
                    break
                missing = [e for e in s.opts.get("expect", []) if e not in out]
                if missing:
                    results.append(Result(s, False, time.monotonic() - t0, f"the output of `{s.opts['run']}` does not contain {', '.join(map(repr, missing))}\n{tail}"))
                    break
                env = {k: v for k, v in new_env.items() if k not in ("_", "SHLVL", "OLDPWD")}
                cwd = env.get("PWD", cwd)
                results.append(Result(s, True, time.monotonic() - t0, ""))
                continue
            if s.kind == "server":
                if server is not None:
                    results.append(Result(s, False, 0.0, "a flow has one server; stop it before starting another"))
                    break
                if listens(s.opts["ready"]):
                    results.append(Result(s, False, 0.0, f"something already listens where {s.opts['ready']} points; its answer would be "
                                                         "taken for this server's"))
                    break
                server = Server(body, env, cwd, fdir)
                why = server.wait_ready(s.opts["ready"], float(s.opts.get("timeout", SERVER_TIMEOUT)), setup="setup" in s.opts)
                secrets += [server.key or "", server.password or ""]
                if why:
                    results.append(Result(s, False, time.monotonic() - t0, redact(why + "\n" + server.tail(), secrets)))
                    break
                results.append(Result(s, True, time.monotonic() - t0, "ready"))
                continue
            ran_block = True
            status, out, new_env = run_bash(body, env, cwd, int(s.opts.get("timeout", DEFAULT_TIMEOUT)))
            with open(os.path.join(logdir, f"{n:02d}-line{s.line}.log"), "w", encoding="utf-8") as f:
                f.write(redact(out, secrets))
            if status != 0 or new_env is None:
                tail = "\n".join(redact(out, secrets).rstrip().split("\n")[-40:])
                results.append(Result(s, False, time.monotonic() - t0, f"exit {status}\n{tail}"))
                break
            missing = [e for e in s.opts.get("expect", []) if e not in out]
            if missing:
                tail = "\n".join(redact(out, secrets).rstrip().split("\n")[-40:])
                results.append(Result(s, False, time.monotonic() - t0, f"the output does not contain {', '.join(map(repr, missing))}\n{tail}"))
                break
            env = {k: v for k, v in new_env.items() if k not in ("_", "SHLVL", "OLDPWD")}
            cwd = env.get("PWD", cwd)
            results.append(Result(s, True, time.monotonic() - t0, ""))
        else:
            if not ran_block and any(x.kind != "skip" for x in flow.snippets):
                results.append(Result(flow.snippets[-1], False, 0.0, "the flow ran no bash block: it proved nothing"))
        pk = installed_packages(home)
        if pk:
            log(f"    packages restored: {', '.join(pk)}")
            if expect_version:
                wrong = [p for p in pk if p.split()[1] != expect_version]
                if wrong:
                    results.append(Result(flow.snippets[0], False, 0.0, f"expected {expect_version}; restored {', '.join(wrong)}"))
    finally:
        if server is not None:
            server.stop()
            server.keep_logs(logdir, secrets)
    return results


def preflight(feed: str | None, no_feed: bool) -> list[str]:
    """What stops the check from running at all (exit 2), not what makes it red."""
    problems = []
    if not feed and not no_feed:
        problems.append("no package feed: pass --feed, set AOUDA_FEED_URL (and AOUDA_FEED_USER / AOUDA_FEED_TOKEN), or --no-feed for nuget.org alone")
    for tool in ("bash", "dotnet", "node", "npm", "curl"):
        if not shutil.which(tool):
            problems.append(f"`{tool}` is not on PATH")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=ROOT, help="the docs checkout (default: this repository)")
    ap.add_argument("--page", action="append", help="check only this page, which must carry snippets (repeatable); default: every page with a marker")
    ap.add_argument("--flow", action="append", help="run only the flow of this name (repeatable), to iterate on one")
    ap.add_argument("--require", action="append", help=f"a page that must carry snippets (default: the --page ones, else {', '.join(REQUIRED_PAGES)})")
    ap.add_argument("--feed", default=os.environ.get("AOUDA_FEED_URL"), help="a NuGet feed (URL or directory) for Aouda.* packages")
    ap.add_argument("--no-feed", action="store_true", help="use nuget.org alone (the day the packages are public)")
    ap.add_argument("--expect-version", help="red unless every Aouda package a flow restored is this version")
    ap.add_argument("--out", help="where the logs go (default: a new directory under $TMPDIR)")
    ap.add_argument("--list", action="store_true", help="print the snippets and run nothing")
    ap.add_argument("--keep", action="store_true", help="keep the scratch directories")
    args = ap.parse_args(argv)

    require = args.require if args.require is not None else (args.page or REQUIRED_PAGES)
    flows, problems = collect(args.root, args.page, require)
    if args.flow:
        flows = [f for f in flows if f.name in args.flow]
        if not flows:
            print(f"check-snippets: RED no flow named {', '.join(args.flow)} on these pages: nothing would run")
            return 1
    if args.list:
        for fl in flows:
            for s in fl.snippets:
                shown = " ".join(f"{k}={w}" for k, v in s.opts.items() for w in (v if isinstance(v, list) else [v]))
                print(f"{s.where}  flow={fl.name}  {s.kind}  {shown}")
        for p in problems:
            print(f"PROBLEM {p}")
        print(f"check-snippets: {sum(len(f.snippets) for f in flows)} snippets in {len(flows)} flows, {len(problems)} problems")
        return 1 if problems else 0
    if problems:
        for p in problems:
            print(f"check-snippets: RED {p}")
    pre = preflight(args.feed, args.no_feed)
    if pre:
        for p in pre:
            print(f"check-snippets: cannot run: {p}")
        return 2
    token, user = os.environ.get("AOUDA_FEED_TOKEN"), os.environ.get("AOUDA_FEED_USER")
    out = args.out or tempfile.mkdtemp(prefix="check-snippets-logs-")
    scratch = tempfile.mkdtemp(prefix="check-snippets-")
    red = 0
    total = 0
    skipped = 0
    harness = 0
    try:
        for fl in flows:
            print(f"check-snippets: flow {fl.name} of {fl.page} ({len(fl.snippets)} blocks)")
            logdir = os.path.join(out, re.sub(r"[^A-Za-z0-9_.-]+", "_", f"{fl.page}-{fl.name}"))
            results = run_flow(fl, scratch, args.feed, user, token, logdir, expect_version=args.expect_version)
            for r in results:
                total += 1
                skipped += r.snippet.kind == "skip"
                harness += r.snippet.kind == "harness"
                mark = "ok " if r.ok else "RED"
                print(f"  {mark} {r.snippet.where} {r.snippet.kind} ({r.seconds:.0f} s)" + (f"  -- {r.detail}" if r.snippet.kind == "skip" else ""))
                if not r.ok:
                    red += 1
                    for line in r.detail.rstrip().split("\n"):
                        print(f"      {line}")
    finally:
        if not args.keep:
            shutil.rmtree(scratch, ignore_errors=True)
    red += len(problems)
    print(f"check-snippets: {'RED' if red else 'green'} - {len(flows)} flows, {total - skipped - harness} blocks run, {skipped} skipped with a reason, {harness} harness steps, {red} red; logs in {out}")
    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main())
