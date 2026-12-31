#!/usr/bin/env python3
"""Run the quick starts: every marked snippet of a page, in order, against a server built from the packages a user installs.

A marker on the line before a fence says the block is run:

    <!-- snippet: <flow> server ready=http://localhost:5433/ready [timeout=120] -->
    <!-- snippet: <flow> bash [timeout=600] [expect=<text> ...] -->
    <!-- snippet: <flow> file path=client/Program.cs -->

- A flow is the blocks of one page that share a name. They run in file order, in one scratch directory, in one
  per-flow HOME, so `dotnet tool install -g` and `npm install` touch nothing of the machine's. Flows of other pages do not share anything.
- `server` is the start command. It runs in the background; the checker waits for its `AOUDA-DEV-ADMIN email=… password=… key=…` line on
  standard output and for `ready=` to answer 200, and stops it (its own process group) when the flow ends. Something that already listens
  on that port is red: its answer would be taken for the server's.
- `bash` runs with `set -euo pipefail`; with `expect=<text>` (repeatable, no spaces in it) its output must contain the text (a run that
  prints nothing proves nothing). What a block exports, and the directory it ends in, carry to the next one, as they do for a reader who
  types the blocks into one shell. `<key>` in a block is replaced with the key the server printed.
- `file` writes the block to `path` (relative to where the flow's last block left off): the text is what the reader copies. A marker is a
  comment nobody sees on the page, so the paragraph before the block must name the same path.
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
REQUIRED_PAGES = ["index.md", "ai/quick-start.md", "ai/index.md", "ai/local-cli-testing.md", "guides/build-apps.md"]
SKIP_DIRS = {".git", "_site", ".jekyll-cache", "vendor", "node_modules", ".bundle", ".claude", "__pycache__", "_drafts"}
KINDS = {"server": ("ready", "timeout"), "bash": ("expect", "timeout"), "file": ("path",)}   # a kind and the options it knows
DEV_ADMIN = re.compile(r"^AOUDA-DEV-ADMIN\s+(?P<fields>.*)$")
_MARK = re.compile(r"^<!--\s*snippet:(?P<rest>.*?)-->\s*$")
_FENCE = re.compile(r"^```(?P<lang>[A-Za-z0-9_+-]*)\s*$")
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
    while i >= 0 and not lines[i].strip():
        i -= 1
    out: list[str] = []
    while i >= 0 and lines[i].strip() and not lines[i].startswith(("```", "<!--")):
        out.insert(0, lines[i])
        i -= 1
    return " ".join(out)


def extract(text: str, page: str) -> tuple[list[Snippet], list[str]]:
    """(snippets, problems). A marker with no fence after it, an unknown kind or a missing option is a problem, never skipped."""
    lines = text.split("\n")
    snippets: list[Snippet] = []
    problems: list[str] = []
    i = 0
    while i < len(lines):
        m = _MARK.match(lines[i].strip())
        if not m:
            i += 1
            continue
        mark_line = i + 1
        words = m.group("rest").split()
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
        if kind not in KINDS:
            problems.append(f"{page}:{mark_line}: unknown snippet kind {kind!r} (kinds: {', '.join(KINDS)})")
            bad = True
        elif kind == "server" and "ready" not in opts:
            problems.append(f"{page}:{mark_line}: a server snippet needs ready=<url>")
            bad = True
        elif kind == "file" and "path" not in opts:
            problems.append(f"{page}:{mark_line}: a file snippet needs path=<file>")
            bad = True
        elif kind == "file" and opts["path"] not in paragraph_before(lines, mark_line - 1):
            problems.append(f"{page}:{mark_line}: the paragraph before the block does not name {opts['path']!r}: the marker is a comment, so a "
                            "reader is not told where to save the file")
            bad = True
        while i < len(lines) and re.match(r"^<!--.*-->\s*$", lines[i].strip()) and not _MARK.match(lines[i].strip()):
            i += 1   # another one-line comment (a `declaration-example` marker) may sit between this marker and the fence
        if i >= len(lines) or not _FENCE.match(lines[i].rstrip()):
            problems.append(f"{page}:{mark_line}: the marker is not followed by a fenced block on the next line")
            continue
        i += 1
        body: list[str] = []
        while i < len(lines) and not lines[i].rstrip() == "```":
            body.append(lines[i])
            i += 1
        if i >= len(lines):
            problems.append(f"{page}:{mark_line}: the block after the marker never closes")
            continue
        i += 1
        if not bad:
            snippets.append(Snippet(page, mark_line, flow, kind, opts, "\n".join(body) + "\n"))
    return snippets, problems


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
        if page in require and not snips:
            problems.append(f"{page}: no runnable snippet (a quick start page must carry `<!-- snippet: ... -->` blocks)")
        by_name: dict[str, Flow] = {}
        for s in snips:
            fl = by_name.setdefault(s.flow, Flow(page, s.flow))
            fl.snippets.append(s)
        flows += by_name.values()
    return flows, problems


def redact(text: str, secrets: list[str]) -> str:
    for s in secrets:
        if s:
            text = text.replace(s, "***")
    return text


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
        "HOME": home, "PWD": work, "AOUDA_STATE_DIR": state,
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


def run_bash(body: str, env: dict, cwd: str, timeout: int) -> tuple[int, str, dict | None]:
    """Run a block under `set -euo pipefail`; returns (status, output, the environment it ended with, or None when it failed)."""
    dump = os.path.join(env["HOME"], ".envdump")
    if os.path.exists(dump):
        os.remove(dump)
    script = f"set -euo pipefail\n{body}\nenv -0 > {dump}\n"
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

    def wait_ready(self, ready_url: str, timeout: float) -> str | None:
        """None when the server printed its line and answered ready; else why it did not."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                return f"the server exited with status {self.proc.returncode} before it was ready"
            if self.key is None:
                self.key = self._read_key()
            if self.key is not None:
                try:
                    with urllib.request.urlopen(ready_url, timeout=3) as r:
                        if r.status == 200:
                            return None
                except Exception:
                    pass
            time.sleep(0.5)
        if self.key is None:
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
            key = server.key if server else None
            body = s.body.replace("<key>", key) if key else s.body
            if "<key>" in body:
                results.append(Result(s, False, 0.0, "the block uses <key> before any server printed one"))
                break
            if s.kind == "file":
                path = os.path.join(cwd, s.opts["path"])
                os.makedirs(os.path.dirname(path) or cwd, exist_ok=True)
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(body)
                results.append(Result(s, True, time.monotonic() - t0, f"wrote {s.opts['path']}"))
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
                why = server.wait_ready(s.opts["ready"], float(s.opts.get("timeout", SERVER_TIMEOUT)))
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
            if not ran_block:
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
    try:
        for fl in flows:
            print(f"check-snippets: flow {fl.name} of {fl.page} ({len(fl.snippets)} blocks)")
            logdir = os.path.join(out, re.sub(r"[^A-Za-z0-9_.-]+", "_", f"{fl.page}-{fl.name}"))
            results = run_flow(fl, scratch, args.feed, user, token, logdir, expect_version=args.expect_version)
            for r in results:
                total += 1
                mark = "ok " if r.ok else "RED"
                print(f"  {mark} {r.snippet.where} {r.snippet.kind} ({r.seconds:.0f} s)")
                if not r.ok:
                    red += 1
                    for line in r.detail.rstrip().split("\n"):
                        print(f"      {line}")
    finally:
        if not args.keep:
            shutil.rmtree(scratch, ignore_errors=True)
    red += len(problems)
    print(f"check-snippets: {'RED' if red else 'green'} - {len(flows)} flows, {total} snippets run, {red} red; logs in {out}")
    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main())
