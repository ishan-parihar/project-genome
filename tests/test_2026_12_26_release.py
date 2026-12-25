"""2026.12.26-1: core.transients_mode (E020->W020), the pioneer-qf generic ports
(W006 tokens / W204 / W205), and the [extensions] trust-gated seam (W021/E023).

Runs the built CLI against scratch repos via tests/_harness.py.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests._harness import GENOME, ScratchRepo, codes


def _lint(repo: Path, *extra: str) -> dict:
    r = subprocess.run([sys.executable, str(GENOME), "lint", "--fast", "--json", *extra],
                       cwd=repo, capture_output=True, text=True, timeout=180)
    out = r.stdout
    doc = json.loads(out[out.index("{"):]) if "{" in out else {}
    return doc


def _findings(doc: dict, prefix: str) -> list[dict]:
    return [f for f in doc.get("findings", []) if f["code"].startswith(prefix)]


class TransientsMode(ScratchRepo):
    def _dated(self):
        self.write("docs/plans/2026-01-01-alpha.md", "# A\n")
        self.write("docs/plans/2026-01-02-beta.md", "# B\n")

    def test_default_error(self):
        self.config(modules=("core",))
        self._dated()
        doc = _lint(self.repo)
        e020 = _findings(doc, "E020")
        self.assertEqual(len(e020), 2)
        self.assertFalse(_findings(doc, "W020"))

    def test_warn_demotes_but_stays_noisy(self):
        self.config(modules=("core",), extra='[core]\ntransients_mode = "warn"\n')
        self._dated()
        doc = _lint(self.repo)
        w020 = _findings(doc, "W020")
        self.assertEqual(len(w020), 2)          # count preserved, never muted
        self.assertTrue(all("tadopt" in f["text"] for f in w020))
        self.assertFalse(_findings(doc, "E020"))

    def test_warn_keeps_register_defects_error(self):
        self.config(modules=("core",), extra='[core]\ntransients_mode = "warn"\n')
        self._dated()
        # a register row naming a file that does not exist stays E020
        self.write("docs/kb/TRANSIENTS.md",
                   "# Transients\n\n| path | status | consolidation_target | evidence | adopted |\n|---|---|---|---|---|\n"
                   "| `docs/plans/2026-01-01-alpha.md` | open | — | — | — |\n"
                   "| `docs/plans/ghost.md` | open | — | — | — |\n")
        doc = _lint(self.repo)
        self.assertTrue(_findings(doc, "E020"))
        self.assertEqual(len(_findings(doc, "W020")), 1)  # only beta is unadopted

    def test_invalid_mode_is_schema_error(self):
        self.config(modules=("core",), extra='[core]\ntransients_mode = "loud"\n')
        self._dated()
        doc = _lint(self.repo)
        e017 = [f for f in doc.get("findings", []) if f["code"] == "E017"
                and "transients_mode" in f["text"]]
        self.assertTrue(e017)
        # invalid value falls back to the safe reading: still E020, not W020
        self.assertTrue(_findings(doc, "E020"))
        self.assertFalse(_findings(doc, "W020"))


class PioneerGenericPorts(ScratchRepo):
    def test_w006_stopwords_and_hyp_ids(self):
        self.config(modules=("core",))
        # same question, different dates/stopwords -> W006
        self.write("docs/plans/2026-01-01-prereg-plan.md",
                   "# 2026-01-01 prereg plan: does the cohort hold?\n")
        self.write("docs/plans/2026-02-02-prereg-plan.md",
                   "# 2026-02-02 prereg plan: does the cohort hold?\n")
        # different declared hypothesis ids -> NOT the same question
        self.write("docs/plans/2026-03-03-prereg-plan.md",
                   "# 2026-03-03 prereg plan: does the cohort hold for a85?\n")
        self.write("docs/plans/2026-04-04-prereg-plan.md",
                   "# 2026-04-04 prereg plan: does the cohort hold for h12?\n")
        doc = _lint(self.repo)
        w006 = _findings(doc, "W006")
        pairs = " ".join(f["text"] for f in w006)
        self.assertIn("2026-01-01", pairs)
        self.assertNotIn("2026-03-03-prereg-plan.md` and `2026-04-04", pairs)

    def test_w205_duplicate_open_ask(self):
        self.config(modules=("core",))
        q = "should the deploy window move to weekends when the market is closed? " * 2
        self.write("docs/kb/ASKS.md",
                   "# Asks\n\n| id | asked | status | question | ruling | applied |\n|---|---|---|---|---|---|\n"
                   f"| Q1 | 2026-01-01 | withdrawn | {q} | — | — |\n"
                   f"| Q2 | 2026-01-02 | open | {q} | — | — |\n")
        doc = _lint(self.repo)
        self.assertTrue(any(f["code"] == "W205" and "Q2" in f["text"] for f in doc["findings"]))

    def test_w204_duplicate_record_title(self):
        self.config(modules=("core", "records"), schema=2)
        title = "Money path: two-stage lifecycle and the book governor contract"
        for rid in ("AD-001", "AD-002"):
            self.write(f"docs/decisions/{rid}-slug.md",
                       f"---\nID: {rid}\nTitle: {title}\nStatus: Active\nDate: 2026-01-01\n---\n\n# {rid}\n\nbody\n")
        doc = _lint(self.repo)
        self.assertTrue(any(f["code"] == "W204" and "AD-001" in f["text"] for f in doc["findings"]))


class ExtensionsSeam(ScratchRepo):
    EXT = ('def lint(ctx):\n'
           '    return ["W999 ext says hi"]\n'
           'def wake(ctx):\n'
           '    return {"frontier": 3}\n')

    def _with_ext(self, extra_toml: str):
        self.write("scripts/genome_ext.py", self.EXT)
        self.config(modules=("core",), extra=extra_toml)

    def test_not_run_without_opt_in(self):
        self._with_ext('[extensions]\nlint_module = "scripts/genome_ext.py"\n'
                       'wake_module = "scripts/genome_ext.py"\n')
        env = dict(os.environ); env.pop("GENOME_ALLOW_EXTENSIONS", None)
        r = subprocess.run([sys.executable, str(GENOME), "lint", "--fast", "--json"],
                           cwd=self.repo, capture_output=True, text=True, timeout=180, env=env)
        doc = json.loads(r.stdout[r.stdout.index("{"):])
        self.assertTrue(any(f["code"] == "W021" for f in doc["findings"]))
        self.assertFalse(any(f["code"] == "W999" for f in doc["findings"]))

    def test_path_traversal_rejected_even_when_trusted(self):
        self._with_ext('[extensions]\nlint_module = "../outside.py"\n')
        env = dict(os.environ); env["GENOME_ALLOW_EXTENSIONS"] = "1"
        r = subprocess.run([sys.executable, str(GENOME), "lint", "--fast", "--json"],
                           cwd=self.repo, capture_output=True, text=True, timeout=180, env=env)
        doc = json.loads(r.stdout[r.stdout.index("{"):])
        self.assertTrue(any(f["code"] == "E023" and "rejected" in f["text"] for f in doc["findings"]))

    def test_trusted_extension_runs_and_wake_merges(self):
        self._with_ext('[extensions]\nlint_module = "scripts/genome_ext.py"\n'
                       'wake_module = "scripts/genome_ext.py"\n')
        env = dict(os.environ); env["GENOME_ALLOW_EXTENSIONS"] = "1"
        r = subprocess.run([sys.executable, str(GENOME), "lint", "--fast", "--json"],
                           cwd=self.repo, capture_output=True, text=True, timeout=180, env=env)
        doc = json.loads(r.stdout[r.stdout.index("{"):])
        self.assertTrue(any(f["code"] == "W999" for f in doc["findings"]))
        r2 = subprocess.run([sys.executable, str(GENOME), "wake", "--json"],
                            cwd=self.repo, capture_output=True, text=True, timeout=180, env=env)
        wdoc = json.loads(r2.stdout[r2.stdout.index("{"):])
        self.assertEqual(wdoc.get("extensions", {}).get("scripts/genome_ext.py", {}).get("frontier"), 3)

    def test_raising_extension_is_e023_not_crash(self):
        self.write("scripts/bad_ext.py", "def lint(ctx):\n    raise RuntimeError('boom')\n")
        self.config(modules=("core",), extra='[extensions]\nlint_module = "scripts/bad_ext.py"\n')
        env = dict(os.environ); env["GENOME_ALLOW_EXTENSIONS"] = "1"
        r = subprocess.run([sys.executable, str(GENOME), "lint", "--fast", "--json"],
                           cwd=self.repo, capture_output=True, text=True, timeout=180, env=env)
        doc = json.loads(r.stdout[r.stdout.index("{"):])
        self.assertTrue(any(f["code"] == "E023" and "RuntimeError" in f["text"] for f in doc["findings"]))

    def _w021_text(self, extra_toml: str) -> str:
        self._with_ext(extra_toml)
        env = dict(os.environ); env.pop("GENOME_ALLOW_EXTENSIONS", None)
        r = subprocess.run([sys.executable, str(GENOME), "lint", "--fast", "--json"],
                           cwd=self.repo, capture_output=True, text=True, timeout=180, env=env)
        doc = json.loads(r.stdout[r.stdout.index("{"):])
        w021 = [f["text"] for f in doc["findings"] if f["code"] == "W021"]
        self.assertEqual(len(w021), 1)
        return w021[0]

    def test_w021_wording_is_per_kind(self):
        # 2026-12-26-2 P3-5: a wake-only decl must not read as skipped lint
        # findings, and a lint-only decl must name its dormancy precisely.
        wake_only = self._w021_text('[extensions]\nwake_module = "scripts/genome_ext.py"\n')
        self.assertIn("wake_module=scripts/genome_ext.py", wake_only)
        self.assertIn("genome wake", wake_only)
        self.assertNotIn("dormant (lint findings", wake_only)
        lint_only = self._w021_text('[extensions]\nlint_module = "scripts/genome_ext.py"\n')
        self.assertIn("lint_module=scripts/genome_ext.py", lint_only)
        self.assertIn("dormant", lint_only)
        self.assertNotIn("genome wake` under", lint_only)


class ResearchArtefactGlobs(ScratchRepo):
    def test_artefact_globs_is_a_known_research_key(self):
        # 2026-12-26-2: pioneer-qf declares [research] artefact_globs; before
        # the CONFIG_KEYS row it was the repo's only remaining E017.
        self.config(modules=("core",),
                    extra='[research]\nartefact_globs = ["strategies/**/*.onnx"]\n')
        doc = _lint(self.repo)
        self.assertFalse(any(f["code"] == "E017" and "artefact_globs" in f["text"]
                             for f in doc.get("findings", [])))


if __name__ == "__main__":
    unittest.main()
