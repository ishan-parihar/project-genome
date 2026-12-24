"""Wave-5 Contract A: `[layout]` topology guardrails, `genome layout`,
`genome guard --enforce`, the E034 managed-skill tier lock, and the doctor
silent-ALLOW telemetry row.

Every case runs the built CLI against a scratch repo with XDG_CACHE_HOME and
HOME redirected into temp dirs, so the guard queue, the layout audit and the
tiers.toml lookup can never touch the live machine.

GENOME_BIN overrides the CLI under test — the worktree cannot rebuild the
tracked scripts/genome (VERSION is already released, so build.py refuses the
checksum move), so verification builds to a scratch path and points here.
The harness's run_genome/lint_json bind the tracked binary and take no env,
so this file carries its own `_run`/`_lint_doc` on the same contract.
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from tests._harness import GENOME as _TRACKED_GENOME, ScratchRepo, codes

GENOME = Path(os.environ.get("GENOME_BIN") or _TRACKED_GENOME)


def _env(tmp: Path) -> dict:
    e = dict(os.environ)
    e["XDG_CACHE_HOME"] = str(tmp / "xdg-cache")
    e["HOME"] = str(tmp / "home")
    return e


class IsolatedCache(ScratchRepo):
    """ScratchRepo plus XDG_CACHE_HOME and HOME in a SEPARATE temp dir — cache
    writes can never be mistaken for repo writes, and ~/.agents lookups land
    in the sandbox."""

    def setUp(self):
        super().setUp()
        self._ctmp = tempfile.TemporaryDirectory(prefix="genome-w5-")
        self.cache_root = Path(self._ctmp.name)
        self.xdg_cache = self.cache_root / "xdg-cache"
        self.home = self.cache_root / "home"
        self.env = _env(self.cache_root)

    def tearDown(self):
        self._ctmp.cleanup()
        super().tearDown()


def _run(repo: Path, *argv: str, stdin: str | None = None,
         env: dict | None = None, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(GENOME), *argv], cwd=repo,
                          input=stdin, capture_output=True, text=True,
                          timeout=timeout, env=env)


def _doc(r: subprocess.CompletedProcess) -> dict:
    """The one JSON document a --json command prints (jprint is single-line)."""
    out = r.stdout
    assert "{" in out, f"no JSON document (rc={r.returncode}): {r.stderr[-300:]} {out[-300:]}"
    return json.loads(out[out.index("{"):])


def _lint_doc(repo: Path, env: dict | None = None) -> dict:
    r = _run(repo, "lint", "--fast", "--json", env=env)
    return _doc(r)


def _guard(repo: Path, payload: dict, env: dict | None = None,
           *extra: str) -> tuple[int, dict]:
    r = _run(repo, "guard", "--json", *extra, stdin=json.dumps(payload), env=env)
    lines = [ln for ln in r.stdout.splitlines() if ln.strip().startswith("{")]
    assert len(lines) == 1, f"guard must emit exactly one document: {r.stdout!r} {r.stderr[-200:]}"
    return r.returncode, json.loads(lines[0])


def _payload(path: str, content: str = "x", tool: str = "Write",
             cwd: str | None = None) -> dict:
    return {"tool_name": tool,
            "tool_input": {"file_path": path, "content": content},
            "cwd": cwd}


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True,
                   capture_output=True, text=True)


def _layout_cfg(self: ScratchRepo, extra: str = "", modules=("core", "guard")) -> None:
    self.config(modules=modules, extra=extra)
    self.write("README.md", "# repo\n")


LAYOUT_PY = '[layout]\nkind = "python"\n'


class LayoutLint(IsolatedCache):
    """The lint surface: E031/E032/E033/E035, W031 advisories, presence gate."""

    def lint_codes(self) -> set[str]:
        return codes(_lint_doc(self.repo, self.env))

    def test_no_layout_section_is_silent(self):
        _layout_cfg(self, extra="", modules=("core",))
        self.write("weird/place.py", "x = 1\n")
        self.write("stray.py", "x = 1\n")
        self.assertFalse(self.lint_codes() & {"E031", "E032", "E033", "E035", "W031"})

    def test_enabled_false_is_silent(self):
        _layout_cfg(self, extra='[layout]\nenabled = false\nkind = "python"\n',
                    modules=("core",))
        self.write("weird/place.py", "x = 1\n")
        self.assertFalse(self.lint_codes() & {"E031", "E032", "E033", "E035", "W031"})

    def test_e031_top_dir_and_root_file(self):
        _layout_cfg(self, extra=LAYOUT_PY, modules=("core",))
        self.write("weird/place.py", "x = 1\n")
        self.write("stray.py", "x = 1\n")
        self.write("src/ok.py", "x = 1\n")
        got = self.lint_codes()
        self.assertIn("E031", got)
        doc = _lint_doc(self.repo, self.env)
        texts = [f["text"] for f in doc["findings"] if f["code"] == "E031"]
        self.assertTrue(any("weird/" in t for t in texts), texts)
        self.assertTrue(any("stray.py" in t for t in texts), texts)
        self.assertFalse(any(t.startswith("src/") for t in texts), texts)

    def test_e032_nested_container(self):
        _layout_cfg(self, extra='[layout]\nkind = "rust-workspace"\n', modules=("core",))
        # `examples` is an allowed top dir; `examples/demo` is not covered by
        # the crates/* nested glob -> E032 for the undeclared package.
        self.write("examples/demo/package.json", "{}")
        self.write("examples/demo/Cargo.toml", "[package]\nname = 'demo'\n")
        self.write("crates/ok/Cargo.toml", "[package]\nname = 'ok'\n")
        got = self.lint_codes()
        self.assertIn("E032", got)
        doc = _lint_doc(self.repo, self.env)
        texts = [f["text"] for f in doc["findings"] if f["code"] == "E032"]
        self.assertTrue(any("examples/demo" in t for t in texts), texts)
        self.assertFalse(any("crates/ok" in t for t in texts), texts)

    def test_e033_root_vs_nested_dual_home(self):
        # Lead-Architect fix #1: ALL (alias, canonical) pairs count, including
        # root-vs-nested (`plans/` + `docs/plans/`) — not top-level pairs only.
        _layout_cfg(self, extra='[layout]\nkind = "kb-docs"\n'
                              'canonical_homes = { plans = "docs/plans", '
                              '"docs/audits" = "docs/audit" }\n',
                    modules=("core",))
        self.write("plans/x.md", "# p\n")
        self.write("docs/plans/y.md", "# y\n")
        self.write("docs/audit/a.md", "# a\n")
        self.write("docs/audits/b.md", "# b\n")
        doc = _lint_doc(self.repo, self.env)
        texts = [f["text"] for f in doc["findings"] if f["code"] == "E033"]
        self.assertTrue(any("plans" in t and "docs/plans" in t for t in texts), texts)
        self.assertTrue(any("docs/audit" in t and "docs/audits" in t for t in texts), texts)

    def test_e035_graphify_tracked(self):
        _layout_cfg(self, extra=LAYOUT_PY, modules=("core",))
        _git(self.repo, "init", "-q")
        _git(self.repo, "config", "user.email", "t@t")
        _git(self.repo, "config", "user.name", "t")
        self.write("graphify-out/graph.json", "{}")
        _git(self.repo, "add", "-A")
        self.assertIn("E035", self.lint_codes())
        # untracked graphify output is fine
        _git(self.repo, "rm", "-r", "--cached", "-q", "graphify-out")
        self.assertNotIn("E035", self.lint_codes())

    def test_w031_child_fanout(self):
        _layout_cfg(self, extra='[layout]\nkind = "kb-docs"\nmax_children_per_dir = 2\n',
                    modules=("core",))
        for i in range(4):
            self.write(f"docs/d{i}/f.md", "# f\n")
        doc = _lint_doc(self.repo, self.env)
        self.assertIn("W031", codes(doc))

    def test_cargo_workspace_members_exclude_stale(self):
        _layout_cfg(self, extra='[layout]\nkind = "rust-workspace"\n', modules=("core",))
        self.write("Cargo.toml",
                   '[workspace]\nmembers = ["crates/*", "gone/*"]\n'
                   'exclude = ["crates/vendor-x"]\n')
        self.write("crates/a/Cargo.toml", "[package]\nname='a'\n")
        self.write("crates/b/Cargo.toml", "[package]\nname='b'\n")
        # excluded dir is covered (exclude wins over members)
        self.write("crates/vendor-x/Cargo.toml", "[package]\nname='vx'\n")
        doc = _lint_doc(self.repo, self.env)
        w031 = [f["text"] for f in doc["findings"] if f["code"] == "W031"]
        self.assertTrue(any("gone/*" in t for t in w031), w031)
        self.assertNotIn("E032", codes(doc))

    def test_mini_toml_subset(self):
        """The Python-3.10 fallback parses the manifest subset and refuses the
        rest — exercised directly on the built module, not through tomllib."""
        loader = importlib.machinery.SourceFileLoader("genome_w5", str(GENOME))
        spec = importlib.util.spec_from_loader("genome_w5", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        sample = ('[workspace]\nmembers = ["crates/*", "xtask"]\n'
                  'exclude = ["crates/vendor"]\n'
                  'resolver = "2"\n\n'
                  '[workspace.package]\nedition = "2021"\n')
        doc = mod._mini_toml(sample)
        self.assertEqual(doc["workspace"]["members"], ["crates/*", "xtask"])
        self.assertEqual(doc["workspace"]["exclude"], ["crates/vendor"])
        self.assertEqual(doc["workspace"]["package"]["edition"], "2021")
        # quoted section segments + inline tables + comments
        doc2 = mod._mini_toml('[skills."my skill"]\ntier = "locked" # c\n'
                              'x = { a = 1, b = "s" }\n')
        self.assertEqual(doc2["skills"]["my skill"]["tier"], "locked")
        self.assertEqual(doc2["skills"]["my skill"]["x"], {"a": 1, "b": "s"})
        # outside the subset -> LayoutTomlError, never a guess
        for bad in ('x = """multi\nline"""\n', 'x = 1979-05-27\n',
                    '[[bin]]\nname = "x"\n'):
            with self.assertRaises(mod.LayoutTomlError, msg=bad):
                mod._mini_toml(bad)


class LayoutCmd(IsolatedCache):
    """`genome layout allow|list|check`."""

    def setUp(self):
        super().setUp()
        _layout_cfg(self, extra=LAYOUT_PY, modules=("core",))
        self.write("stray.py", "x = 1\n")

    def test_allow_list_check_roundtrip(self):
        r = _run(self.repo, "layout", "allow", "stray.py", "--kind", "dir",
                 "--reason", "generated entrypoint", "--json", env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        doc = _doc(r)
        self.assertTrue(doc["ok"])
        text = (self.repo / "genome.toml").read_text()
        self.assertIn('path = "stray.py"', text)
        self.assertIn('kind = "dir"', text)
        self.assertIn('reason = "generated entrypoint"', text)
        # idempotent: second allow is a no-op, file byte-identical
        before = text
        r2 = _run(self.repo, "layout", "allow", "stray.py", "--kind", "dir",
                  "--reason", "generated entrypoint", "--json", env=self.env)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        doc2 = _doc(r2)
        self.assertTrue(doc2.get("duplicate"), doc2)
        self.assertEqual((self.repo / "genome.toml").read_text(), before)
        # list shows it; check no longer flags stray.py
        r3 = _run(self.repo, "layout", "list", "--json", env=self.env)
        self.assertEqual(r3.returncode, 0, r3.stderr)
        self.assertEqual(_doc(r3)["count"], 1)
        r4 = _run(self.repo, "layout", "check", "--json", env=self.env)
        self.assertEqual(r4.returncode, 0, r4.stderr)
        self.assertNotIn("E031", {f["code"] for f in _doc(r4)["findings"]})

    def test_allow_preserves_comments_outside_array(self):
        cfg = self.repo / "genome.toml"
        cfg.write_text('[genome]\nschema_version = 3\nmodules = ["core"]\n\n'
                       '[layout]\n# topology note\nkind = "python"\n'
                       'max_children_per_dir = 7  # fan-out cap\n')
        r = _run(self.repo, "layout", "allow", "stray.py", "--kind", "dir",
                 "--reason", "because", env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        text = cfg.read_text()
        self.assertIn("# topology note", text)
        self.assertIn("max_children_per_dir = 7  # fan-out cap", text)
        self.assertIn("allow = [", text)

    def test_allow_rejects_bad_input_and_unparseable_file(self):
        for argv in (["layout", "allow", "../escape.py", "--kind", "dir", "--reason", "x"],
                     ["layout", "allow", "a.py", "--kind", "bogus", "--reason", "x"],
                     ["layout", "allow", "a.py", "--kind", "dir", "--reason", ""],
                     ["layout", "allow", "a.py", "--kind", "dir"]):
            r = _run(self.repo, *argv, env=self.env)
            self.assertNotEqual(r.returncode, 0, argv)
        # unparseable genome.toml: allow refuses and leaves bytes untouched
        cfg = self.repo / "genome.toml"
        cfg.write_text(cfg.read_text() + "\n[[[ not toml\n")
        before = cfg.read_bytes()
        r = _run(self.repo, "layout", "allow", "a.py", "--kind", "dir",
                 "--reason", "x", env=self.env)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(cfg.read_bytes(), before)

    def test_allow_rejects_dotdot_segments(self):
        # F8: `..` is rejected as a SEGMENT anywhere, not only as a prefix.
        for p in ("foo/../bar.py", "a/b/../c.py", "..", "../x.py", "x/..",
                  "x/./../y"):
            r = _run(self.repo, "layout", "allow", p, "--kind", "dir",
                     "--reason", "x", env=self.env)
            self.assertNotEqual(r.returncode, 0, p)
        # a legitimate nested path still works
        r = _run(self.repo, "layout", "allow", "docs/sub/dir", "--kind", "dir",
                 "--reason", "x", "--json", env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_allow_dry_run_writes_nothing(self):
        before = (self.repo / "genome.toml").read_bytes()
        r = _run(self.repo, "layout", "allow", "stray.py", "--kind", "dir",
                 "--reason", "dry", "--dry-run", "--json", env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.repo / "genome.toml").read_bytes(), before)

    def test_layout_check_exit_codes(self):
        r = _run(self.repo, "layout", "check", "--json", env=self.env)
        self.assertEqual(r.returncode, 1)  # stray.py -> E031
        self.assertIn("E031", {f["code"] for f in _doc(r)["findings"]})
        _run(self.repo, "layout", "allow", "stray.py", "--kind", "dir",
             "--reason", "ok", env=self.env)
        r = _run(self.repo, "layout", "check", "--json", env=self.env)
        self.assertEqual(r.returncode, 0)


class GuardEnforce(IsolatedCache):
    """`genome guard --enforce`: exit 2 IFF SEAL | DENY E318/E034 | DENY
    E031-E033 under [layout] mode=deny. Everything else exits 0."""

    def setUp(self):
        super().setUp()
        _layout_cfg(self, extra=LAYOUT_PY + 'mode = "deny"\n')

    def test_enforce_exit_matrix(self):
        cases = [
            # (name, payload, expected_rc, expected_code)
            ("seal", _payload(str(self.repo / ".env"), "K=1"), 2, "E310"),
            ("runtime-state", _payload(str(self.repo / ".genome" / "index.db")), 2, "E318"),
            ("layout-deny", _payload(str(self.repo / "weird" / "x.py")), 2, "E031"),
            ("ordinary-allow", _payload(str(self.repo / "src" / "ok.py")), 0, None),
        ]
        for name, payload, want_rc, want_code in cases:
            rc, doc = _guard(self.repo, payload, self.env, "--enforce")
            self.assertEqual(rc, want_rc, f"{name}: {doc}")
            if want_code:
                self.assertEqual(doc["code"], want_code, name)
        # the same DENY exits 0 without --enforce — the flag is the only delta
        rc, doc = _guard(self.repo, _payload(str(self.repo / "weird" / "x.py")),
                         self.env, "--json")
        self.assertEqual(rc, 0)
        self.assertEqual(doc["decision"], "DENY")
        self.assertEqual(doc["code"], "E031")

    def test_layout_warn_mode_exits_zero(self):
        self.config(modules=("core", "guard"),
                    extra='[layout]\nkind = "python"\nmode = "warn"\n'
                          'canonical_homes = { stuff = "docs/stuff" }\n')
        self.write("README.md", "# repo\n")
        self.write("docs/stuff/x.md", "# x\n")
        self.write("stuff/y.md", "# y\n")
        # write under the alias side of a live dual home -> E033 -> REDIRECT
        rc, doc = _guard(self.repo, _payload(str(self.repo / "stuff" / "new.md")),
                         self.env, "--enforce")
        self.assertEqual(rc, 0, doc)
        self.assertIn(doc["decision"], ("REDIRECT", "WARN"))
        self.assertEqual(doc["code"], "E033")
        # undeclared dir under warn -> WARN (no canonical suggestion)
        rc, doc = _guard(self.repo, _payload(str(self.repo / "weird" / "x.py")),
                         self.env, "--enforce")
        self.assertEqual(rc, 0, doc)
        self.assertEqual(doc["decision"], "WARN")
        self.assertEqual(doc["code"], "E031")

    def test_residue_deny_still_exits_zero(self):
        # [guard] mode=enforce with no residue_dir -> E316 DENY; --enforce is
        # the catastrophic-only gate, so a policy DENY exits 0 by contract.
        self.config(modules=("core", "guard"),
                    extra='[guard]\nmode = "enforce"\n'
                          '[layout]\nkind = "python"\nmode = "warn"\n')
        self.write("README.md", "# repo\n")
        rc, doc = _guard(self.repo, _payload(str(self.repo / ".claude" / "s.json")),
                         self.env, "--enforce")
        self.assertEqual(rc, 0, doc)
        self.assertEqual(doc["decision"], "DENY")
        self.assertEqual(doc["code"], "E316")

    def test_e034_locked_skill_denies(self):
        # tiers.toml under the redirected HOME; the locked skill lives outside
        # the repo, so the verdict must fire BEFORE repo binding (cwd hint).
        skills = self.home / ".agents" / "skills"
        (skills / "skill-management").mkdir(parents=True)
        (skills / "locked-one").mkdir(parents=True)
        (skills / "skill-management" / "tiers.toml").write_text(
            '[defaults]\ntier = "mutable"\n\n'
            '[skills."locked-one"]\ntier = "locked"\nreason = "bundled"\n\n'
            '[skills."free-one"]\ntier = "mutable"\n')
        payload = _payload(str(skills / "locked-one" / "SKILL.md"), "# s",
                           cwd=str(self.repo))
        rc, doc = _guard(self.repo, payload, self.env, "--enforce")
        self.assertEqual(rc, 2, doc)
        self.assertEqual(doc["decision"], "DENY")
        self.assertEqual(doc["code"], "E034")
        # mutable skill -> no E034
        payload2 = _payload(str(skills / "free-one" / "SKILL.md"), "# s",
                            cwd=str(self.repo))
        rc2, doc2 = _guard(self.repo, payload2, self.env, "--enforce")
        self.assertNotEqual(doc2.get("code"), "E034")
        # missing tiers.toml -> step 5 no-ops entirely
        (skills / "skill-management" / "tiers.toml").unlink()
        rc3, doc3 = _guard(self.repo, payload, self.env, "--enforce")
        self.assertNotEqual(doc3.get("code"), "E034")


class GuardShellTargets(IsolatedCache):
    """F2: `command` payloads contribute the obvious shell write targets
    (`>`, `>>`, `>|`, `&>`, `&>>`, `tee [-a]`) to the path pipeline — and
    benign commands extract nothing."""

    def setUp(self):
        super().setUp()
        _layout_cfg(self, extra=LAYOUT_PY + 'mode = "deny"\n')

    def _bash(self, command: str, cwd: str | None = None) -> dict:
        return {"tool_name": "Bash",
                "tool_input": {"command": command},
                "cwd": cwd or str(self.repo)}

    def test_redirect_into_denied_dir(self):
        rc, doc = _guard(self.repo, self._bash("echo x > weird/x.py"),
                         self.env, "--enforce")
        self.assertEqual(rc, 2, doc)
        self.assertEqual(doc["decision"], "DENY")
        self.assertEqual(doc["code"], "E031")

    def test_redirect_variants_and_tee(self):
        for cmd in ("echo x >> weird/x.py", "echo x >| weird/x.py",
                    "echo x &> weird/x.py", "echo x | tee weird/x.py",
                    "echo x | sudo tee -a weird/x.py",
                    'echo x > "weird/x.py"'):
            rc, doc = _guard(self.repo, self._bash(cmd), self.env, "--enforce")
            self.assertEqual(doc.get("code"), "E031", (cmd, doc))
            self.assertEqual(rc, 2, (cmd, doc))

    def test_benign_commands_extract_nothing(self):
        for cmd in ("ls -la", "git status", "echo hi", "cat foo > /dev/null",
                    "echo x >&2", "make test 2>&1 | tee /dev/null",
                    "echo x > $OUT", "ls > *.log", "(( a >= b )) && echo ok",
                    "cat <<'EOF'\nfoo > bar\nEOF"):
            rc, doc = _guard(self.repo, self._bash(cmd), self.env, "--enforce")
            self.assertNotEqual(doc.get("code"), "E031", (cmd, doc))
            self.assertEqual(rc, 0, (cmd, doc))

    def test_heredoc_body_is_data_not_redirects(self):
        # the `>` inside the heredoc body must not become a target; only
        # `notes.md` (a doc ext, allowed at root) is written -> ALLOW
        cmd = "cat > notes.md <<'EOF'\nfoo > bar\nbaz >> qux\nEOF\necho done"
        rc, doc = _guard(self.repo, self._bash(cmd), self.env, "--enforce")
        self.assertEqual(doc["decision"], "ALLOW", doc)
        self.assertEqual(rc, 0, doc)

    def test_relative_target_resolves_against_cwd_hint(self):
        # `cd`-style: the harness cwd points into a subdir, so `> x.py` lands
        # under it — a denied nested dir still denies.
        sub = self.repo / "weird"
        sub.mkdir()
        rc, doc = _guard(self.repo, self._bash("echo x > x.py", cwd=str(sub)),
                         self.env, "--enforce")
        self.assertEqual(doc.get("code"), "E031", doc)
        self.assertEqual(rc, 2, doc)


class GuardNoRepoTier(IsolatedCache):
    """F3: a tier=locked managed skill denies E034 even with NO genome.toml
    upward — tiers.toml is host state, not repo state."""

    def _tiers(self) -> Path:
        skills = self.home / ".agents" / "skills"
        (skills / "skill-management").mkdir(parents=True)
        (skills / "locked-one").mkdir(parents=True)
        tpath = skills / "skill-management" / "tiers.toml"
        tpath.write_text(
            '[defaults]\ntier = "mutable"\n\n'
            '[skills."locked-one"]\ntier = "locked"\n')
        return skills

    def test_locked_skill_denies_outside_any_repo(self):
        skills = self._tiers()
        plain = Path(tempfile.mkdtemp(prefix="genome-plain-"))
        self.addCleanup(lambda: shutil.rmtree(plain, True))
        payload = {"tool_name": "Write",
                   "tool_input": {"file_path": str(skills / "locked-one" / "SKILL.md"),
                                  "content": "x"},
                   "cwd": str(plain)}
        rc, doc = _guard(plain, payload, self.env, "--enforce")
        self.assertEqual(rc, 2, doc)
        self.assertEqual(doc["decision"], "DENY")
        self.assertEqual(doc["code"], "E034")
        # mutable/absent target outside any repo still ALLOWs (never-fail)
        payload["tool_input"]["file_path"] = str(skills / "free-one" / "SKILL.md")
        rc2, doc2 = _guard(plain, payload, self.env, "--enforce")
        self.assertEqual(rc2, 0, doc2)
        self.assertNotEqual(doc2.get("code"), "E034")

    def test_relative_target_resolves_against_cwd_hint(self):
        # F3+F11: with no repo, a RELATIVE target resolves against the harness
        # cwd hint — `locked-one/SKILL.md` under the skills root denies.
        skills = self._tiers()
        plain = Path(tempfile.mkdtemp(prefix="genome-plain-"))
        self.addCleanup(lambda: shutil.rmtree(plain, True))
        payload = {"tool_name": "Write",
                   "tool_input": {"file_path": "locked-one/SKILL.md",
                                  "content": "x"},
                   "cwd": str(skills)}
        rc, doc = _guard(plain, payload, self.env, "--enforce")
        self.assertEqual(rc, 2, doc)
        self.assertEqual(doc["code"], "E034")


class GuardTiersStatus(IsolatedCache):
    """F4: corrupt tiers.toml warns in `genome doctor` while the guard keeps
    its never-fail contract (missing = silent no-op, corrupt = ALLOW + warn)."""

    def _write_tiers(self, text: str) -> Path:
        tdir = self.home / ".agents" / "skills" / "skill-management"
        tdir.mkdir(parents=True, exist_ok=True)
        tpath = tdir / "tiers.toml"
        tpath.write_text(text)
        return tpath

    def test_corrupt_tiers_warns_doctor_guard_allows(self):
        _layout_cfg(self, extra="", modules=("core",))
        self._write_tiers("this is = not = toml = [[[\n")
        r = _run(self.repo, "doctor", "--json", env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("tiers.toml is corrupt", json.dumps(_doc(r)))
        # the guard never crashes on it — decision stays ALLOW
        rc, doc = _guard(self.repo, _payload(str(self.repo / "x.py")),
                         self.env, "--enforce")
        self.assertEqual(doc["decision"], "ALLOW", doc)
        self.assertEqual(rc, 0, doc)

    def test_missing_and_valid_tiers_do_not_warn(self):
        _layout_cfg(self, extra="", modules=("core",))
        r = _run(self.repo, "doctor", "--json", env=self.env)
        self.assertNotIn("tiers.toml is corrupt", json.dumps(_doc(r)))
        self._write_tiers('[defaults]\ntier = "mutable"\n')
        r = _run(self.repo, "doctor", "--json", env=self.env)
        self.assertNotIn("tiers.toml is corrupt", json.dumps(_doc(r)))


class SkillTierVerdictBase(IsolatedCache):
    """F11: `skill_tier_verdict(raw, base=...)` resolves relative targets
    against the caller's root — the same base `_guard_rel` uses — exercised
    on the built module directly."""

    def _module(self):
        loader = importlib.machinery.SourceFileLoader("genome_w5b", str(GENOME))
        spec = importlib.util.spec_from_loader("genome_w5b", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        return mod

    def test_base_param_resolution(self):
        mod = self._module()
        skills = self.home / ".agents" / "skills"
        (skills / "skill-management").mkdir(parents=True)
        (skills / "locked-one").mkdir(parents=True)
        tiers = skills / "skill-management" / "tiers.toml"
        tiers.write_text('[skills."locked-one"]\ntier = "locked"\n')
        saved = {k: os.environ.get(k) for k in
                 ("GENOME_TIERS_PATH", "GENOME_SKILLS_ROOT")}
        os.environ["GENOME_TIERS_PATH"] = str(tiers)
        os.environ["GENOME_SKILLS_ROOT"] = str(skills)
        try:
            hit = mod.skill_tier_verdict("SKILL.md",
                                         base=skills / "locked-one")
            self.assertIsNotNone(hit)
            self.assertEqual(hit["code"], "E034")
            # same relative name under a different base does not match
            (skills / "free-one").mkdir()
            self.assertIsNone(mod.skill_tier_verdict(
                "SKILL.md", base=skills / "free-one"))
            # absolute paths ignore base entirely
            self.assertIsNotNone(mod.skill_tier_verdict(
                str(skills / "locked-one" / "SKILL.md"), base=self.repo))
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


class DoctorTelemetry(IsolatedCache):
    """`genome doctor` reports silent_allow guard rows from the last 24h."""

    def _queue_row(self, ts: float, silent: bool = True) -> None:
        r = _run(self.repo, "repo-id", "--json", env=self.env)
        rid = _doc(r)["repo_id"]
        qdir = self.xdg_cache / "genome" / "guard-queue" / rid
        qdir.mkdir(parents=True, exist_ok=True)
        row = {"ts": ts, "decision": "ALLOW", "code": None,
               "reason": "guard internal error (allowed): boom" if silent else "allowed",
               "path": "x.py", "redirect_to": "", "tool": "Write"}
        if silent:
            row["silent_allow"] = True
        with open(qdir / "decisions.jsonl", "a") as f:
            f.write(json.dumps(row) + "\n")

    def test_silent_allow_info_finding(self):
        _layout_cfg(self, extra="", modules=("core",))
        self._queue_row(time.time())
        r = _run(self.repo, "doctor", "--json", env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("silent_allow", json.dumps(_doc(r)))
        # stale row (>24h) and non-silent rows do not count
        for d in (self.xdg_cache / "genome" / "guard-queue").glob("*/decisions.jsonl"):
            d.write_text("")
        self._queue_row(time.time() - 90000, silent=True)
        self._queue_row(time.time(), silent=False)
        r = _run(self.repo, "doctor", "--json", env=self.env)
        self.assertNotIn("silent_allow", json.dumps(_doc(r)))


class SkillsSection(IsolatedCache):
    def test_skills_open_subtable_no_e017(self):
        self.config(modules=("core",),
                    extra='[skills]\nenabled = true\nwarn_commits = 8\n'
                          '[skills."foo"]\ntier = "mutable"\n')
        self.write("README.md", "# repo\n")
        self.assertNotIn("E017", codes(_lint_doc(self.repo, self.env)))


if __name__ == "__main__":
    unittest.main()
