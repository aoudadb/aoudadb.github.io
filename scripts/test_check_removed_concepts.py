"""Tests for check-removed-concepts.py. Throwaway git repos only."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "check_removed_concepts", os.path.join(_HERE, "check-removed-concepts.py")
)
crc = importlib.util.module_from_spec(_spec)
sys.modules["check_removed_concepts"] = crc
_spec.loader.exec_module(crc)

_KIT_CANDIDATES = [
    os.environ.get("AOUDA_KEY_TEST_KIT", ""),
    r"D:\GitHub\aouda\.claude\worktrees\principals-overview-s18\tests\Aouda.Engine.Auth.Tests\Credentials\Keys\KeyTestKit.cs",
    r"C:\Data\GitHub\aouda\tests\Aouda.Engine.Auth.Tests\Credentials\Keys\KeyTestKit.cs",
]


def _git(repo: str, *args: str) -> None:
    subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True)


def _repo(files: dict[str, str]) -> str:
    root = tempfile.mkdtemp(prefix="s18-removed-")
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "s18@example.com")
    _git(root, "config", "user.name", "s18")
    for rel, text in files.items():
        path = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "fixture")
    return root


class RemovedConceptsTests(unittest.TestCase):
    def test_each_listed_word_is_reported(self) -> None:
        lines = [name for _pattern, name, _replacement in crc.REMOVED + crc.VOCABULARY]
        page = "\n".join(lines) + "\n"
        root = _repo({"guides/real-time.md": page})
        code = crc.main(["--root", root])
        self.assertEqual(code, 1)
        # Re-scan to read the lines (main prints them).
        findings = []
        for rel in crc.tracked_files(root):
            with open(os.path.join(root, rel), encoding="utf-8") as handle:
                findings.extend(crc.scan_text(rel, handle.read(), vocabulary=True))
        joined = "\n".join(findings)
        for name in lines:
            self.assertIn(name, joined, name)

    def test_exemptions_are_silent(self) -> None:
        body = "mk_ X-User-Token authMode service key\n"
        root = _repo(
            {
                "auth/migrating-from-0-14.md": body,
                "CHANGELOG.md": body,
                "_review/note.md": body,
                "guides/ok.md": "A principal holds a statement.\n",
            }
        )
        self.assertEqual(crc.main(["--root", root]), 0)

    def test_a_removal_table_is_allowed_per_page_and_per_name(self) -> None:
        # Operability S27: a page that must name a removed concept to say what became of it is allowed that name
        # there and only there. Another name on the same page, and the same name on another page, are hits.
        page, name = next((p, next(iter(n))) for p, n in crc.REMOVAL_TABLES.items())
        other = next(n for n in ("authMode", "Keys:File", "RootUser", "create-admin") if n not in crc.REMOVAL_TABLES[page])
        self.assertEqual(crc.scan_text(page, name + "\n", vocabulary=True), [])
        self.assertEqual(len(crc.scan_text(page, other + "\n", vocabulary=True)), 1)
        self.assertEqual(len(crc.scan_text("guides/ok.md", name + "\n", vocabulary=True)), 1)

    def test_no_page_is_allowed_as_a_whole(self) -> None:
        # The allowance names its words; a page's live prose that teaches another removed concept stays a hit.
        for page, names in crc.REMOVAL_TABLES.items():
            self.assertTrue(names, page)
            self.assertNotIn(page, crc.EXEMPT_FILES)

    def test_the_request_members_s20_deleted_are_hits(self) -> None:
        # Operability S20 (aouda BL-1832): a guide that still teaches pinAllInMemory or pkUniquenessOverride is refused, in any case;
        # the live `pkUniqueness` and `hotOnlyBackstop` are not.
        page = "Set `pinAllInMemory: true`.\nThe options' `PkUniquenessOverride`.\n`pkUniqueness: Strict` stays. `hotOnlyBackstop` stays.\n"
        findings = crc.scan_text("guides/hot-cold.md", page, vocabulary=True)
        self.assertEqual(2, len(findings), findings)
        self.assertTrue(any("pinAllInMemory" in f and "storageTemperature" in f for f in findings), findings)
        self.assertTrue(any("pkUniquenessOverride" in f for f in findings), findings)

    def test_the_earlier_hub_is_a_hit_on_every_page_but_the_one_that_says_what_became_of_it(self) -> None:
        # Hub-1 H07 (ADR 0078 D-5): one case per name. Each is refused on a page that teaches it, and allowed on the Cloud and Hub page's
        # "what changed" table only.
        cases = {
            "credential vault": "Hub keeps a credential vault of each server's keys.",
            "AOUDA_HUB_AOUDA_SERVICE_KEY": "Set `AOUDA_HUB_AOUDA_SERVICE_KEY` on the backend.",
            "AOUDA_HUB_AOUDA_ANON_KEY": "Set `AOUDA_HUB_AOUDA_ANON_KEY` as well.",
            "AOUDA_STUDIO_HUB_URL": "| `AOUDA_STUDIO_HUB_URL` | Hub API URL at runtime | — |",
            "/api/auth/register": "curl -X POST https://hub.aouda.com/api/auth/register",
            "/api/servers/{id}/credential": "`GET /api/servers/{serverId}/credential` returns the stored key.",
            "hub.aouda.dev": "Open https://hub.aouda.dev and sign in.",
        }
        self.assertEqual(set(cases), {n for n in crc.REMOVAL_TABLES["guides/cloud-hub.md"]})
        for name, line in cases.items():
            on_a_page = crc.scan_text("guides/studio.md", line + "\n", vocabulary=True)
            self.assertEqual(len(on_a_page), 1, (name, on_a_page))
            self.assertIn(name, on_a_page[0])
            self.assertEqual(crc.scan_text("guides/cloud-hub.md", line + "\n", vocabulary=True), [], name)

    def test_what_hub_is_now_is_not_a_hit(self) -> None:
        page = (
            "Build Studio with `NEXT_PUBLIC_HUB_URL`. Set `Hub__Aouda__KeyFile` and `Hub:Issuer`.\n"
            "The issuer is https://hub.aouda.com and a server exchanges the token at `POST /api/auth/oidc/token`.\n"
            "`POST /api/organizations/{org}/servers/{id}/identity-token`; a registration holds no credential.\n"
        )
        self.assertEqual(crc.scan_text("guides/studio.md", page, vocabulary=True), [])

    def test_word_anchors(self) -> None:
        page = "numk_ stays. aouda_exampleexampleex_mk_notakey stays.\n`mk_` goes.\nmk_svc_abc goes.\n"
        root = _repo({"guides/real-time.md": page})
        findings = []
        for rel in crc.tracked_files(root):
            with open(os.path.join(root, rel), encoding="utf-8") as handle:
                findings.extend(crc.scan_text(rel, handle.read(), vocabulary=False))
        text = "\n".join(findings)
        self.assertNotIn("numk_", text)
        self.assertIn("mk_", text)
        self.assertEqual(text.count("guides/real-time.md:"), 2)

    def test_valid_checksum_is_a_hit_and_a_placeholder_is_not(self) -> None:
        body = "aouda_" + "abcdefghijklmnop" + "_" + ("0" * 43)
        token = body + crc.checksum_of(body)
        self.assertTrue(crc.key_checksum_ok(token))
        placeholder = "aouda_exampleexampleex_PLACEHOLDERPLACEHOLDERPLACEHOLDERPLACEHOLDERPLACE"
        self.assertFalse(crc.key_checksum_ok(placeholder))
        root = _repo({"guides/backup.md": token + "\n" + placeholder + "\n"})
        findings = []
        for rel in crc.tracked_files(root):
            with open(os.path.join(root, rel), encoding="utf-8") as handle:
                findings.extend(crc.scan_text(rel, handle.read(), vocabulary=False))
        self.assertEqual(len(findings), 1)
        self.assertIn("placeholder", findings[0])

    def test_known_answer_vectors_from_s07(self) -> None:
        kit = next((p for p in _KIT_CANDIDATES if p and os.path.isfile(p)), None)
        if kit is None:
            self.skipTest("KeyTestKit.cs is not on this machine")
        with open(kit, encoding="utf-8") as handle:
            text = handle.read()
        keys = crc._KEY.findall(text)
        self.assertGreaterEqual(len(keys), 3)
        for key in keys:
            self.assertTrue(crc.key_checksum_ok(key), key)

    def test_service_key_vocabulary(self) -> None:
        root = _repo({"guides/real-time.md": "Use a service key.\n"})
        self.assertEqual(crc.main(["--root", root]), 1)
        self.assertEqual(crc.main(["--root", root, "--no-vocabulary"]), 0)

    def test_paths_limit(self) -> None:
        root = _repo(
            {
                "guides/real-time.md": "mk_\n",
                "guides/backup.md": "mk_\n",
            }
        )
        self.assertEqual(crc.main(["--root", root, "--paths", "guides/backup.md", "--no-vocabulary"]), 1)
        # The limited run still fails because backup.md has the name. A clean limit passes.
        self.assertEqual(crc.main(["--root", root, "--paths", "auth/*.md", "--no-vocabulary"]), 0)

    # ── The fourth rule: stand-ins (BL-1867) ──

    def test_each_stand_in_is_refused_once_is_enough(self) -> None:
        for fragment in crc.STAND_INS:
            page = f"Before.\n{fragment} and more.\nAfter.\n"
            findings = crc.scan_stand_ins("guides/a.md", page)
            self.assertEqual([f.split(" ")[0] for f in findings], ["guides/a.md:2:"], fragment)
        for start in crc.STAND_IN_LINES:
            self.assertEqual(len(crc.scan_stand_ins("guides/a.md", f"  {start}, 0.16.0**).\n")), 1, start)

    def test_a_stand_in_in_code_is_refused(self) -> None:
        page = "```typescript\nconst c = new AoudaClient({\n// client.whoami() — apiKey is an aouda_ key, or session, never both.\n});\n```\n"
        self.assertEqual(len(crc.scan_stand_ins("clients/typescript.md", page)), 1)
        self.assertEqual(crc.main(["--root", _repo({"clients/typescript.md": page})]), 1)

    def test_an_ordinary_sentence_is_not_a_stand_in(self) -> None:
        page = (
            "A key is minted on the principal. See [Access](../auth/index.md) (**BL-1464, 0.16.0**).\n"
            "A principal may act; its credential is an `aouda_` key or a session.\n"
            "`client.whoami()` says who the credential is.\n"
        )
        self.assertEqual(crc.scan_stand_ins("guides/a.md", page), [])

    def test_a_prose_line_three_times_is_refused_and_twice_is_not(self) -> None:
        line = "Who may do it is decided by the statements of the caller, as everywhere else."
        twice = f"One.\n{line}\nTwo.\n- {line}\n{line}\n"
        self.assertEqual(crc.scan_stand_ins("guides/a.md", twice), [])  # a list item is another line
        thrice = twice + f"\n  {line}\n"
        findings = crc.scan_stand_ins("guides/a.md", thrice)
        self.assertEqual(len(findings), 1)
        self.assertIn("guides/a.md:2: the same line 3 times", findings[0])

    def test_a_comment_repeated_is_not_prose(self) -> None:
        marker = '<!-- snippet: skip skip reason="the answer to the request above, shown not run" -->'
        page = "\n".join(f"Text {n}.\n{marker}\n```json\n{{}}\n```\n" for n in range(5))
        self.assertEqual(crc.scan_stand_ins("guides/a.md", page), [])

    def test_a_line_once_each_in_four_pages_is_refused_and_in_three_is_not(self) -> None:
        line = "Who may do it is decided by the statements of the caller, as everywhere else."
        pages = {f"guides/{name}.md": f"# {name}\n\n{line}\n" for name in "abcd"}
        findings = crc.scan_across_pages(pages)
        self.assertEqual(len(findings), 1)
        self.assertIn("the same line in 4 pages", findings[0])
        self.assertEqual(crc.main(["--root", _repo(pages), "--no-vocabulary"]), 1)
        del pages["guides/d.md"]
        self.assertEqual(crc.scan_across_pages(pages), [])
        template = {f"guides/{name}.md": "## A heading of the template that every one of the pages has\nIf this is your question, then here is where to jump to:\n" for name in "abcde"}
        self.assertEqual(crc.scan_across_pages(template), [])

    def test_code_tables_and_paths_may_repeat(self) -> None:
        page = (
            "```csharp\nawait using var server = await AoudaTestServer.StartAsync(new AoudaTestServerOptions());\n```\n" * 4
            + "> ```bash\n> docker compose up -d with many words on one line of a quoted fence\n> ```\n" * 4
            + "| Field | Type | Required | Allowed values | What it is and why it matters |\n" * 4
            + "- `src/Aouda.Server/Controllers/TablesController.cs and a long path in code`\n" * 4
        )
        self.assertEqual(crc.scan_stand_ins("guides/a.md", page), [])

    def test_a_pending_page_is_not_read_and_the_table_is_empty(self) -> None:
        # Hub-1 H07 removed the last row (guides/cloud-hub.md, "Operability Q-5"): every page is read by the fourth rule.
        # The mechanism stays for the next page that needs a reason; while a row exists it must say why and the page must still hold a stand-in.
        self.assertEqual(crc.STAND_INS_PENDING, {})
        saved = dict(crc.STAND_INS_PENDING)
        try:
            crc.STAND_INS_PENDING["guides/x.md"] = "a reason"
            self.assertEqual(crc.scan_stand_ins("guides/x.md", crc.STAND_INS[0]), [])
            self.assertEqual(len(crc.scan_stand_ins("guides/y.md", crc.STAND_INS[0])), 1)
        finally:
            crc.STAND_INS_PENDING.clear()
            crc.STAND_INS_PENDING.update(saved)

    def test_the_cloud_and_hub_page_is_read_by_the_fourth_rule(self) -> None:
        self.assertNotIn("guides/cloud-hub.md", crc.STAND_INS_PENDING)
        self.assertEqual(len(crc.scan_stand_ins("guides/cloud-hub.md", crc.STAND_INS[0] + "\n")), 1)

    def test_no_published_page_holds_one(self) -> None:
        repo = os.path.dirname(_HERE)
        findings = []
        pages = {}
        for rel in crc.tracked_files(repo):
            if crc.exempt(rel) or not rel.endswith((".md", ".txt")):
                continue
            full = os.path.join(repo, *rel.split("/"))
            if os.path.isfile(full):
                with open(full, encoding="utf-8-sig", newline="") as handle:
                    pages[rel] = handle.read()
                findings.extend(crc.scan_stand_ins(rel, pages[rel]))
        self.assertGreater(len(pages), 50)
        self.assertEqual(findings + crc.scan_across_pages(pages), [])


class TheRewrite(unittest.TestCase):
    """The commits that did it. Needs the history (a shallow clone has none)."""

    def _count(self, ref: str) -> int:
        repo = os.path.dirname(_HERE)
        listed = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only", ref], capture_output=True, text=True)
        if listed.returncode != 0:
            self.skipTest(f"{ref} is not in this clone")
        total = 0
        for rel in listed.stdout.split():
            if rel.endswith((".md", ".txt")) and not crc.exempt(rel):
                text = subprocess.run(["git", "-C", repo, "show", f"{ref}:{rel}"], capture_output=True, text=True, encoding="utf-8").stdout
                total += len(crc.scan_stand_ins(rel, text))
        return total

    def test_the_rewrite_fails_and_what_was_before_passes(self) -> None:
        self.assertEqual(self._count("c8ca688^"), 0)
        self.assertGreater(self._count("f9afb4f"), 600)
        self.assertGreater(self._count("a259eb2"), 400)


if __name__ == "__main__":
    unittest.main()
