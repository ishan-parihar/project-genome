#!/usr/bin/env python3
"""Unit & integration tests for Phase 10A (project-genome 2026.12.20-1).

Tests:
  1. All 7 typology classes + E601/E602/E603/W603/W604/W605/W606
  2. Option-A deterministic `genome compile` idempotency, prose preservation, rollup accuracy, --check, E315
  3. Reversible `genome archive --apply` (skipping referenced files, archive/YYYY-MM/, INDEX.md) + --rollback SHA-256
  4. `genome categorize --apply` grouping flat dirs into YYYY-MM/ + topic/ + INDEX.md
  5. Polyglot `[code_budgets]` (.py, .ts, .rs, .go) + skip vendor/node_modules + warn/error modes
  6. Universal `E310` hard-fail on tracked/staged/unignored .env & sensitive dict, allowing gitignored .env & examples
  7. `ask` / `context` excluding archive/ by default and including with --include-archive (in-memory & --index)
  8. Opt-in safety: legacy repos without [typology]/[code_budgets] emit zero typology/budget findings
  9. `init` idempotent managed sensitive .gitignore block
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GENOME = ROOT / "scripts" / "genome"


def _run(cwd: Path, *args: str, ok: bool = True) -> subprocess.CompletedProcess[str]:
    r = subprocess.run(
        [sys.executable, str(GENOME), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if ok and r.returncode != 0:
        raise AssertionError(
            f"genome {' '.join(args)} failed (rc={r.returncode}):\nSTDOUT:\n{r.stdout}\nSTDERR:\n{r.stderr}"
        )
    return r


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)


def _init_git(root: Path) -> None:
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test")


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _old_date(days_ago: int) -> str:
    return (dt.date.today() - dt.timedelta(days=days_ago)).isoformat()


def _old_bucket(days_ago: int) -> str:
    d = dt.date.today() - dt.timedelta(days=days_ago)
    return f"{d.year:04d}-{d.month:02d}"


class TestTypologyPhase10A(unittest.TestCase):
    def test_01_typology_rules_all_7_classes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _init_git(root)
            _write(root / "genome.toml", """
[genome]
modules = ["core", "records"]
schema_version = 2

[typology]
enabled = true
profile = "minimal"
auto_archive_grace_days = 7
default_ttl_days = 14
archive_dir = "archive"

[typology.core_context]
max_chars = 200

[typology.ephemeral]
allowed_dirs = ["docs/plans", "docs/audit"]
required_frontmatter = ["status", "ttl_days"]
max_flat_files = 3
""")
            # core_context over max_chars -> E603
            _write(root / "AGENTS.md", "# AGENTS\n\n" + ("word " * 80) + "\n")
            # competing state docs -> W606
            _write(root / "PROGRESS.md", "# Progress\n")
            _write(root / "STATUS.md", "# Status\n")
            # misplaced ephemeral -> E601 (and missing frontmatter -> E602)
            _write(root / "docs" / "notes" / "stray-plan.md", "---\ndoc_class: ephemeral\n---\n# Stray\n")
            # record missing id/state -> E602
            _write(root / "docs" / "decisions" / "AD-001.md", "# Bad ADR\n")
            # ephemeral expired & unreferenced -> W605
            old = _old_date(20)
            _write(
                root / "docs" / "plans" / f"{old}-done-plan.md",
                f"---\nstatus: done\nttl_days: 7\ndate: {old}\n---\n# Done Plan\n",
            )
            # 3 more docs in docs/plans to exceed max_flat_files=3 -> W604
            for i in range(3):
                _write(
                    root / "docs" / "plans" / f"{_old_date(1)}-active-{i}.md",
                    f"---\nstatus: active\nttl_days: 30\ndate: {_old_date(1)}\n---\n# Active {i}\n",
                )
            # evidence & archive classes present
            _write(root / "evidence" / "proof.md", "# Proof\n")
            _write(root / "archive" / "2026-01" / "old.md", "# Old\n")

            r = _run(root, "lint", "--all", "--json", ok=False)
            data = json.loads(r.stdout)
            codes = {f["code"] for f in data.get("findings", [])}
            self.assertIn("E601", codes, r.stdout)
            self.assertIn("E602", codes, r.stdout)
            self.assertIn("E603", codes, r.stdout)
            self.assertIn("W604", codes, r.stdout)
            self.assertIn("W605", codes, r.stdout)
            self.assertIn("W606", codes, r.stdout)

    def test_02_compile_idempotent_prose_preserved_and_e315(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _init_git(root)
            _write(root / "genome.toml", """
[genome]
modules = ["core"]
schema_version = 2

[typology]
enabled = true
profile = "holon-venture"
archive_dir = "archive"
""")
            _write(root / ".gitignore", "local.secret.md\n.env\n")
            _write(
                root / "AGENTS.md",
                "# AGENTS\n\nHand-authored intro stays intact.\n\n"
                "<!-- genome:begin typology_map -->\nstale\n<!-- genome:end typology_map -->\n\n"
                "Hand-authored footer stays intact.\n",
            )
            _write(root / "docs" / "ARCHITECTURE.md", "# Architecture\n\nKeep me.\n")
            _write(root / "PROGRESS.md", "# Progress\n\nSummary prose.\n")
            old = _old_date(15)
            _write(
                root / "docs" / "plans" / f"{old}-shipped.md",
                f"---\nstatus: done\nttl_days: 7\ndate: {old}\n---\n# Shipped\n",
            )
            _write(root / "docs" / "plans" / f"{_old_date(1)}-wip.md", "---\nstatus: active\nttl_days: 30\n---\n# WIP\n")

            # Check detects drift before compile
            rc_drift = _run(root, "compile", "--check", ok=False)
            self.assertEqual(rc_drift.returncode, 1, rc_drift.stdout + rc_drift.stderr)

            # Dry-run writes nothing
            r_dry = _run(root, "compile", "--dry-run", "--json")
            dry = json.loads(r_dry.stdout)
            self.assertIn("PROGRESS.md", dry["changed"])
            self.assertIn("stale", (root / "AGENTS.md").read_text())

            # Compile updates blocks & preserves prose
            _run(root, "compile")
            agents = (root / "AGENTS.md").read_text()
            self.assertIn("Hand-authored intro stays intact.", agents)
            self.assertIn("Hand-authored footer stays intact.", agents)
            self.assertIn("`core_context`", agents)
            self.assertNotIn("\nstale\n", agents)

            prog = (root / "PROGRESS.md").read_text()
            self.assertIn("Summary prose.", prog)
            self.assertIn("active: 1", prog)
            self.assertIn("done: 1", prog)
            self.assertIn("Archivable ephemerals (0 live inbound refs): 1", prog)

            # Idempotent: --check passes cleanly right after compile
            _run(root, "compile", "--check")

            # E315: refuse inline of sensitive or git-ignored file
            _write(
                root / "AGENTS.md",
                "# AGENTS\n\n<!-- genome:inline .env -->\n<!-- genome:inline local.secret.md -->\n",
            )
            r_bad = _run(root, "compile", "--json", ok=False)
            self.assertEqual(r_bad.returncode, 2)
            bad = json.loads(r_bad.stdout)
            self.assertTrue(any(e.startswith("E315 ") for e in bad["errors"]), bad)

    def test_03_auto_archive_and_rollback_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _init_git(root)
            _write(root / "genome.toml", """
[genome]
modules = ["core"]
schema_version = 2

[typology]
enabled = true
profile = "holon-venture"
auto_archive_grace_days = 7
archive_dir = "archive"
""")
            old = _old_date(30)
            bucket = _old_bucket(30)
            free_p = _write(
                root / "docs" / "plans" / f"{old}-free.md",
                f"---\nstatus: done\nttl_days: 7\ndate: {old}\n---\n# Free Plan\n\nExact original body.\n",
            )
            orig_bytes = free_p.read_bytes()
            orig_sha = hashlib.sha256(orig_bytes).hexdigest()

            ref_p = _write(
                root / "docs" / "plans" / f"{old}-linked.md",
                f"---\nstatus: done\nttl_days: 7\ndate: {old}\n---\n# Linked Plan\n",
            )
            _write(root / "AGENTS.md", f"# AGENTS\n\nActive spec cites `docs/plans/{ref_p.name}`.\n")
            _write(root / "PROGRESS.md", "# Progress\n")

            # Dry run reports 1 candidate, 1 skipped
            dry = json.loads(_run(root, "archive", "--dry-run", "--json").stdout)
            self.assertEqual(len(dry["candidates"]), 1)
            self.assertEqual(len(dry["skipped_referenced"]), 1)
            self.assertTrue(free_p.exists())

            # Apply moves only unreferenced file
            applied = json.loads(_run(root, "archive", "--apply", "--json").stdout)
            self.assertEqual(len(applied["moved"]), 1)
            self.assertFalse(free_p.exists())
            self.assertTrue(ref_p.exists())

            dst = root / "archive" / bucket / free_p.name
            self.assertTrue(dst.is_file())
            dst_text = dst.read_text()
            self.assertIn("archived_at:", dst_text)
            self.assertIn("archive_reason:", dst_text)
            self.assertIn(f'archived_from: "docs/plans/{free_p.name}"', dst_text)
            idx = root / "archive" / bucket / "INDEX.md"
            self.assertTrue(idx.is_file())
            self.assertIn(free_p.name, idx.read_text())

            # Rollback restores exact original bytes & SHA-256
            rb = json.loads(_run(root, "archive", "--rollback", "last", "--json").stdout)
            self.assertEqual(rb["sha256"], orig_sha)
            self.assertTrue(free_p.is_file())
            self.assertEqual(free_p.read_bytes(), orig_bytes)
            self.assertFalse(dst.exists())

    def test_04_manual_archive_backwards_compat(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _init_git(root)
            _run(root, "init", "--profile", "software")
            doc = _write(root / "docs" / "old-note.md", "# Old Note\n\nBody.\n")
            _run(root, "archive", "docs/old-note.md", "--reason", "superseded")
            self.assertTrue((root / "docs" / "archive" / doc.name).is_file())
            self.assertIn("tombstone", doc.read_text())

    def test_05_categorize_flat_dir(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _init_git(root)
            _write(root / "genome.toml", """
[genome]
modules = ["core"]
schema_version = 2

[typology]
enabled = true
profile = "minimal"

[typology.ephemeral]
allowed_dirs = ["docs/plans"]
max_flat_files = 2
""")
            _write(root / "docs" / "plans" / "2026-01-05-alpha.md", "---\nstatus: active\nttl_days: 30\n---\n# A\n")
            _write(root / "docs" / "plans" / "2026-02-10-beta.md", "---\nstatus: active\nttl_days: 30\n---\n# B\n")
            _write(root / "docs" / "plans" / "topic-note.md", "---\nstatus: active\nttl_days: 30\ntopic: auth\n---\n# C\n")
            _write(root / "docs" / "plans" / "2026-02-11-linked.md", "---\nstatus: active\nttl_days: 30\n---\n# L\n")
            _write(root / "AGENTS.md", "# AGENTS\n\nUses `docs/plans/2026-02-11-linked.md`.\n")

            res = json.loads(_run(root, "categorize", "--dir", "docs/plans", "--apply", "--json").stdout)
            self.assertEqual(len(res["moved"]), 3)
            self.assertEqual(len(res["blocked"]), 1)
            self.assertTrue((root / "docs" / "plans" / "2026-01" / "2026-01-05-alpha.md").is_file())
            self.assertTrue((root / "docs" / "plans" / "2026-02" / "2026-02-10-beta.md").is_file())
            self.assertTrue((root / "docs" / "plans" / "auth" / "topic-note.md").is_file())
            self.assertTrue((root / "docs" / "plans" / "2026-02-11-linked.md").is_file())
            self.assertTrue((root / "docs" / "plans" / "INDEX.md").is_file())

    def test_06_polyglot_code_budgets(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _init_git(root)
            _write(root / "genome.toml", """
[genome]
modules = ["core"]
schema_version = 2

[code_budgets]
enabled = true
max_lines = 10
max_chars = 5000
mode = "error"
""")
            _write(root / "src" / "big.py", "\n".join(f"def fn_{i}(): return {i}" for i in range(15)) + "\n")
            _write(root / "web" / "big.ts", "\n".join(f"export function f{i}() {{ return {i}; }}" for i in range(15)) + "\n")
            _write(root / "crates" / "big.rs", "\n".join(f"pub fn r{i}() -> i32 {{ {i} }}" for i in range(15)) + "\n")
            _write(root / "cmd" / "big.go", "\n".join(f"func g{i}() int {{ return {i} }}" for i in range(15)) + "\n")
            # vendor & node_modules must be skipped
            _write(root / "vendor" / "huge.py", "x = 1\n" * 40)
            _write(root / "node_modules" / "huge.ts", "export const x = 1;\n" * 40)

            rep = json.loads(_run(root, "budgets", "--json").stdout)
            paths = {v["path"] for v in rep["violations"]}
            self.assertEqual(paths, {"src/big.py", "web/big.ts", "crates/big.rs", "cmd/big.go"})

            lr = json.loads(_run(root, "lint", "--code", "E030", "--all", "--json", ok=False).stdout)
            self.assertEqual(len([f for f in lr["findings"] if f["code"] == "E030"]), 4)

    def test_07_e310_sensitive_hard_fail_and_exemptions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _init_git(root)
            _write(root / "genome.toml", "[genome]\nmodules = [\"core\"]\nschema_version = 2\n")
            _write(root / ".gitignore", ".env\n.env.*\n!.env.example\n!.env.sample\n!.env.template\n")
            # Allowed: gitignored local .env + tracked example templates
            _write(root / ".env", "PLACEHOLDER=not_real\n")
            _write(root / ".env.local", "PLACEHOLDER=not_real\n")
            _write(root / ".env.example", "FOO=\n")
            _write(root / ".env.sample", "FOO=\n")
            _write(root / ".env.template", "FOO=\n")
            _git(root, "add", ".gitignore", ".env.example", ".env.sample", ".env.template", "genome.toml")
            _git(root, "commit", "-q", "-m", "clean base")

            clean = json.loads(_run(root, "lint", "--code", "E310", "--all", "--json").stdout)
            self.assertEqual([f for f in clean.get("findings", []) if f["code"] == "E310"], [])

            # Forbidden: unignored foo.key, secrets/token.txt, api.secret.json, .netrc, and force-tracked .env
            _write(root / "foo.key", "dummy\n")
            _write(root / "secrets" / "token.txt", "dummy\n")
            _write(root / "api.secret.json", "{}\n")
            _write(root / ".netrc", "dummy\n")
            _git(root, "add", "-f", ".env", ".netrc")

            bad = json.loads(_run(root, "lint", "--code", "E310", "--all", "--json", ok=False).stdout)
            msgs = "\n".join(e["text"] for e in bad["findings"] if e["code"] == "E310")
            self.assertIn(".env", msgs)
            self.assertIn(".netrc", msgs)
            self.assertIn("foo.key", msgs)
            self.assertIn("secrets/token.txt", msgs)
            self.assertIn("api.secret.json", msgs)
            self.assertNotIn(".env.example", msgs)
            self.assertNotIn(".env.sample", msgs)
            self.assertNotIn(".env.template", msgs)
            self.assertNotIn(".env.local", msgs)

    def test_08_ask_context_exclude_archive_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _init_git(root)
            _write(root / "genome.toml", """
[genome]
modules = ["core"]
schema_version = 2

[typology]
enabled = true
profile = "minimal"
archive_dir = "archive"
""")
            _write(root / "README.md", "# Demo\n\nGeneral live documentation.\n\n## Usage\n\nMore live text.\n")
            _write(root / "archive" / "2025-01" / "legacy.md", "# Quantum Banana Protocol\n\nDistinctive archived phrase zephyrlotus.\n")

            # Default ask & context exclude archive/
            a0 = json.loads(_run(root, "ask", "zephyrlotus", "--json").stdout)
            self.assertEqual(a0["hits"], [])
            c0 = json.loads(_run(root, "context", "zephyrlotus", "--json").stdout)
            self.assertEqual(c0["sections"], [])

            # Opt-in --include-archive finds it (in-memory & --index)
            a1 = json.loads(_run(root, "ask", "zephyrlotus", "--include-archive", "--json").stdout)
            self.assertTrue(any("archive/2025-01/legacy.md" in h["path"] for h in a1["hits"]), a1)
            c1 = json.loads(_run(root, "context", "zephyrlotus", "--include-archive", "--json").stdout)
            self.assertTrue(any("archive/2025-01/legacy.md" in s["path"] for s in c1["sections"]), c1)

            _run(root, "index", "--rebuild")
            ai0 = json.loads(_run(root, "ask", "zephyrlotus", "--index", "--json").stdout)
            self.assertEqual(ai0["hits"], [])
            ai1 = json.loads(_run(root, "ask", "zephyrlotus", "--index", "--include-archive", "--json").stdout)
            self.assertTrue(any("archive/2025-01/legacy.md" in h["path"] for h in ai1["hits"]), ai1)

    def test_09_legacy_opt_in_silence_and_init_gitignore(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _init_git(root)
            _run(root, "init", "--profile", "software")
            gi = (root / ".gitignore").read_text()
            self.assertIn("# genome sensitive & local secrets (begin)", gi)
            self.assertIn(".env", gi)
            self.assertIn("!.env.example", gi)
            self.assertIn("*.pem", gi)
            self.assertIn("secrets/", gi)
            # Re-running init is idempotent
            _run(root, "init")
            self.assertEqual((root / ".gitignore").read_text().count("# genome sensitive & local secrets (begin)"), 1)
            # Zero typology/code_budget findings when opt-in disabled
            r = json.loads(_run(root, "lint", "--all", "--json").stdout)
            all_codes = {x["code"] for x in r.get("findings", [])}
            for c in ("E601", "E602", "E603", "W603", "W604", "W605", "W606", "E030", "W030"):
                self.assertNotIn(c, all_codes)

    def test_10_typology_v2_profiles_and_profile_codes(self) -> None:
        """Wave-2 (2026-12-23): E607/W607 profile-name checks + the three v2 profiles.

        E607 fires on an unknown profile name whether or not typology is enabled —
        the declaration is the intent. W607 fires on enabled-without-profile.
        quant-research classes the data spine; infra-docker's allowed_root_scripts
        keeps declared root entrypoints out of W017; kb-vault runs non-git."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _init_git(root)
            _write(root / "genome.toml", """
[genome]
modules = ["core"]
schema_version = 2

[typology]
enabled = true
profile = "libary"
""")
            _write(root / "AGENTS.md", "# AGENTS\n")
            r = json.loads(_run(root, "lint", "--all", "--json", ok=False).stdout)
            codes = {f["code"] for f in r.get("findings", [])}
            self.assertIn("E607", codes, r)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _init_git(root)
            _write(root / "genome.toml", """
[genome]
modules = ["core"]
schema_version = 2

[typology]
enabled = true
""")
            _write(root / "AGENTS.md", "# AGENTS\n")
            r = json.loads(_run(root, "lint", "--all", "--json").stdout)
            codes = {f["code"] for f in r.get("findings", [])}
            self.assertIn("W607", codes, r)
            self.assertNotIn("E607", codes, r)

        # E607 also fires when the section declares a bad profile WITHOUT enabled —
        # a typo'd name is a defect even while the module is off.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _init_git(root)
            _write(root / "genome.toml", """
[genome]
modules = ["core"]
schema_version = 2

[typology]
profile = "no-such-profile"
""")
            _write(root / "AGENTS.md", "# AGENTS\n")
            r = json.loads(_run(root, "lint", "--all", "--json", ok=False).stdout)
            codes = {f["code"] for f in r.get("findings", [])}
            self.assertIn("E607", codes, r)

        # quant-research: the data spine is evidence/structure, archive is sanctioned
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _init_git(root)
            _write(root / "genome.toml", """
[genome]
modules = ["core"]
schema_version = 2

[typology]
enabled = true
profile = "quant-research"
""")
            _write(root / "AGENTS.md", "# AGENTS\n")
            _write(root / "Shared" / "data" / "note.md", "# data note\n")
            _write(root / "strategies" / "mql5" / "ea.md", "# ea doc\n")
            _write(root / "doctrine" / "CHARTER.md", "# charter\n")
            _write(root / "archive" / "old.md", "# old\n")
            _write(root / "logs" / "run.md", "# run log\n")
            r = json.loads(_run(root, "lint", "--all", "--json").stdout)
            bad = [f for f in r.get("findings", []) if f["code"] in ("E601", "E602")]
            self.assertEqual(bad, [], r)

        # infra-docker: a declared root entrypoint is not a W017 stray
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _init_git(root)
            _write(root / "genome.toml", """
[genome]
modules = ["core"]
schema_version = 2

[ops]
dir_roles = {}

[typology]
enabled = true
profile = "infra-docker"
""")
            _write(root / "AGENTS.md", "# AGENTS\n")
            _write(root / "deploy-host.sh", "#!/bin/sh\n")
            _write(root / "sync-mql.sh", "#!/bin/sh\n")
            _write(root / "stray-tool.sh", "#!/bin/sh\n")
            _git(root, "add", "-A")
            _git(root, "commit", "-qm", "init")
            r = json.loads(_run(root, "lint", "--all", "--json").stdout)
            w017 = [f["text"] for f in r.get("findings", []) if f["code"] == "W017"]
            self.assertTrue(any("stray-tool.sh" in t for t in w017), r)
            self.assertFalse(any("deploy-host.sh" in t or "sync-mql.sh" in t for t in w017), r)

        # kb-vault: non-git pure-Markdown vault, both frontmatter dialects accepted
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(root / "genome.toml", """
[genome]
modules = ["core"]
schema_version = 2

[typology]
enabled = true
profile = "kb-vault"
""")
            _write(root / "README.md", "# vault\n")
            _write(root / "docs" / "records" / "rec1.md",
                   "---\nid: R-1\nkind: note\nstate: active\n---\n# record\n")
            _write(root / "docs" / "kb" / "answer.md",
                   "---\ntitle: an answer\nupdated: 2026-12-23\nsources: [x]\n---\n# answer\n")
            _write(root / "prereg" / "p1.md", "---\ntitle: prereg\n---\n# prereg\n")
            r = json.loads(_run(root, "lint", "--all", "--json").stdout)
            bad = [f for f in r.get("findings", [])
                   if f["code"] in ("E601", "E602", "E603")]
            self.assertEqual(bad, [], r)

    def test_11_kb_vault_real_repo_shapes_zero_false_positives(self) -> None:
        """Wave-3 (2026-12-23): kb-vault profile aligned to the measured
        medical-research/toe frontmatter reality — 0 files carry `updated:`/
        `sources:`/`status:`/`ttl_days:`, so NO class may require frontmatter.

        Two non-git fixtures mirror the live dir shapes: the medical research
        corpus (`research/*`, `evidence/`, `prereg/`, `docs/{answer,generated,
        registers,records,plans,archive,handoff}`) and the toe thesis vault
        (`thesis-kb/*`, `ontology/*`, `docs/{kb,thesis}`, root `thesis*.md`
        monographs with no frontmatter). Acceptance: zero E601/E602/E603, and
        the root monographs draw no finding at all (they stay unclassified)."""
        toml = """
[genome]
modules = ["core"]
schema_version = 2

[typology]
enabled = true
profile = "kb-vault"
"""
        title_fm = "---\ntitle: a note\n---\n\n# note\n"
        record_fm = "---\nid: R-1\nkind: note\nstate: active\ntitle: a record\n---\n\n# record\n"

        # -- shape 1: medical-research -------------------------------------
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(root / "genome.toml", toml)
            _write(root / "README.md", "# vault\n")
            _write(root / "AGENTS.md", "# agents\n")
            _write(root / "TODO.md", "# todo\n")
            for d in ("sources", "fulltext", "findings", "concepts", "domains",
                      "hypotheses", "questions"):
                _write(root / "research" / d / "note.md", title_fm)
            _write(root / "research" / "audits" / "ctx" / "audit.md", title_fm)
            _write(root / "evidence" / "measure.md", title_fm)
            _write(root / "prereg" / "p1.md", record_fm)
            _write(root / "docs" / "answer" / "brief.md", title_fm)
            _write(root / "docs" / "generated" / "STATE.md", "# generated state\n")
            _write(root / "docs" / "registers" / "WORKLOG.md", "# worklog\n")
            _write(root / "docs" / "records" / "RECORDS.md", "# records\n")
            _write(root / "docs" / "records" / "decisions" / "d1.md", record_fm)
            _write(root / "docs" / "plans" / "2026-01-01-plan-alpha.md", "# dated plan, no fm\n")
            _run(root, "tadopt", "docs/plans/2026-01-01-plan-alpha.md")
            _write(root / "docs" / "archive" / "old.md", "# old\n")
            _write(root / "docs" / "handoff" / "README.md", "# handoff\n")
            _write(root / "docs" / "playbooks" / "loop.md", "# playbook\n")
            _write(root / "docs" / "INTENT.md", "# intent\n")
            r = json.loads(_run(root, "lint", "--all", "--json").stdout)
            bad = [f for f in r.get("findings", [])
                   if f["code"] in ("E601", "E602", "E603")]
            self.assertEqual(bad, [], r)

        # -- shape 2: toe ---------------------------------------------------
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(root / "genome.toml", toml)
            _write(root / "README.md", "# vault\n")
            _write(root / "AGENTS.md", "# agents\n")
            _write(root / "TODO.md", "# todo\n")
            # root monographs: no frontmatter, deliberately oversized — they
            # must stay unclassified so no class budget can ever flag them.
            monograph = "# thesis\n\n" + "prose " * 4000 + "\n"
            for name in ("thesis.md", "thesis.canonical.md",
                         "thesis-first-draft.md", "thesis-2.md"):
                _write(root / name, monograph)
            for sub in ("claims", "references", "reviews", "sections",
                        "traditions", "conflicts", "bridges", "artifacts",
                        "simulations"):
                _write(root / "thesis-kb" / sub / "note.md", title_fm)
            _write(root / "thesis-kb" / "decisions" / "d1.md", record_fm)
            _write(root / "thesis-kb" / "invariants" / "i1.md", record_fm)
            for sub in ("axioms", "concepts", "derivations"):
                _write(root / "ontology" / sub / "o1.md", title_fm)
            _write(root / "docs" / "kb" / "ASKS.md", "# asks\n")
            _write(root / "docs" / "kb" / "Q11-DECISION-BRIEF.md", record_fm)
            _write(root / "docs" / "thesis" / "SECTIONS.md", title_fm)
            _write(root / "docs" / "decisions" / "d1.md", record_fm)
            _write(root / "docs" / "regressions" / "r1.md", record_fm)
            _write(root / "docs" / "plans" / "2026-02-01-plan-beta.md", "# plan\n")
            _run(root, "tadopt", "docs/plans/2026-02-01-plan-beta.md")
            _write(root / "docs" / "audit" / "2026-02-01-audit-beta.md", "# audit\n")
            _run(root, "tadopt", "docs/audit/2026-02-01-audit-beta.md")
            _write(root / "docs" / "handoff" / "STATE.md", "---\ntitle: state\n---\n# state\n")
            _write(root / "docs" / "archive" / "old.md", "# old\n")
            _write(root / "research" / "audits" / "ctx" / "a1.md", title_fm)
            _write(root / "research" / "sources" / "s1.md", title_fm)
            r = json.loads(_run(root, "lint", "--all", "--json").stdout)
            findings = r.get("findings", [])
            bad = [f for f in findings
                   if f["code"] in ("E601", "E602", "E603")]
            self.assertEqual(bad, [], r)
            # the root monographs stay unclassified: no finding may name them
            mono = [f for f in findings
                    if any(n in f.get("text", "") for n in
                           ("thesis.canonical.md", "thesis-first-draft.md",
                            "thesis-2.md", " thesis.md", "thesis.md "))]
            self.assertEqual(mono, [], findings)


if __name__ == "__main__":
    unittest.main()
