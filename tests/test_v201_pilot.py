"""v2.0.1 pilot fixes — one regression test each (E62).

Fix A: the rust domain pack's [layout] ignore_globs (vendor/**,
research/audits/**) prune [structure]'s tree-unit walk, so vendored and
audit-archive containers stop false-firing E321 while a real undeclared
crate still fires (INV-24).

Fix B: corpus/empirical detect gain real probes — docs/source/*.jsonl and
prereg/ — so research KBs match and plain Svelte sites do not (INV-24).

Fix C: `admit add` / `migrate-v1 --apply` warn on stderr when the ledger
path lands under an [ops] dir_suffixes dir that lacks ".jsonl" — the
pioneer-qf E306 surprise, caught at write time instead of next lint.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from tests._harness import GENOME, ScratchRepo, run_genome


def _minimal_repo(path: Path, extra_files: dict[str, str]) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "genome.toml").write_text(
        '[genome]\nschema_version = 3\nmodules = ["core"]\n')
    for rel, text in extra_files.items():
        p = path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return path


class V201FixAStructureIgnores(ScratchRepo):
    """rust pack ignore_globs reach the [structure] T-walk."""

    def test_vendor_and_audit_containers_do_not_fire_e321(self):
        self.write("Cargo.toml",
                   '[workspace]\nmembers = ["crates/real"]\n')
        self.write("crates/real/Cargo.toml", '[package]\nname = "real"\n')
        # pack-ignored material: vendored dep + audit archive
        self.write("vendor/ext/Cargo.toml", '[package]\nname = "ext"\n')
        self.write("research/audits/pack-1/nod-corpus/Cargo.toml",
                   '[package]\nname = "nc"\n')
        # a REAL undeclared crate must still fire (INV-24)
        self.write("crates/rogue/Cargo.toml", '[package]\nname = "rogue"\n')
        self.write("genome.toml",
                   '[genome]\nschema_version = 3\nmodules = ["core"]\n'
                   '[domains]\npacks = ["rust"]\n'
                   '[structure]\nkind = "rust"\n')
        rc, doc, err = run_genome(self.repo, "structure", "check", "--json")
        self.assertIsNotNone(doc, f"no JSON (rc={rc}): {err[-400:]}")
        e321 = [f for f in doc.get("findings", []) if f.startswith("E321")]
        self.assertEqual(len(e321), 1, f"findings: {doc.get('findings')}")
        self.assertIn("crates/rogue", e321[0])
        self.assertNotIn("vendor", e321[0])
        self.assertNotIn("research/audits", e321[0])


class V201FixBDetectProbes(ScratchRepo):
    """corpus/empirical detect probes match real research layouts only."""

    def _detect_names(self, repo: Path) -> set[str]:
        rc, doc, err = run_genome(repo, "domains", "detect", "--json")
        self.assertIsNotNone(doc, f"no JSON (rc={rc}): {err[-400:]}")
        return {m["name"] for m in doc.get("matches", [])}

    def test_corpus_probe_and_empirical_probe_and_plain_site(self):
        with tempfile.TemporaryDirectory(prefix="genome-v201-") as td:
            base = Path(td)
            corpus_repo = _minimal_repo(base / "loi", {
                "docs/source/facilitator-corpus.jsonl": "{}\n",
                # a Svelte site — the shape that must not false-match alone
                "package.json": '{"name": "loi"}\n',
                "svelte.config.js": "export default {}\n",
                "tsconfig.json": "{}\n",
            })
            names = self._detect_names(corpus_repo)
            self.assertIn("corpus", names)

            emp_repo = _minimal_repo(base / "mr", {
                "prereg/PREREG-001.md": "# prereg\n",
            })
            names = self._detect_names(emp_repo)
            self.assertIn("empirical", names)

            plain = _minimal_repo(base / "site", {
                "package.json": '{"name": "site"}\n',
                "svelte.config.js": "export default {}\n",
                "tsconfig.json": "{}\n",
                "src/app.ts": "export {}\n",
            })
            names = self._detect_names(plain)
            self.assertNotIn("corpus", names)
            self.assertNotIn("empirical", names)


class V201FixCAdmitSuffixNote(ScratchRepo):
    """admit writes warn when dir_suffixes will E306 the ledger."""

    def test_add_warns_on_stderr_and_json_stays_clean(self):
        self.write("genome.toml",
                   '[genome]\nschema_version = 3\nmodules = ["core"]\n'
                   '[admit]\n'
                   '[ops]\ndir_suffixes = { "docs/kb" = [".md"] }\n')
        rc, doc, err = run_genome(
            self.repo, "admit", "add", "--kind", "exception",
            "--path-or-claim", "src/legacy.py", "--reason", "r",
            "--owner", "o", "--json")
        self.assertEqual(rc, 0, err[-400:])
        self.assertIsNotNone(doc, "stdout must stay pure JSON")
        self.assertTrue((self.repo / "docs/kb/ADMITTED.jsonl").is_file())
        self.assertIn("dir_suffixes", err)
        self.assertIn(".jsonl", err)

    def test_no_warning_when_suffix_allowed(self):
        self.write("genome.toml",
                   '[genome]\nschema_version = 3\nmodules = ["core"]\n'
                   '[admit]\n'
                   '[ops]\ndir_suffixes = { "docs/kb" = [".md", ".jsonl"] }\n')
        rc, doc, err = run_genome(
            self.repo, "admit", "add", "--kind", "exception",
            "--path-or-claim", "src/legacy.py", "--reason", "r",
            "--owner", "o")
        self.assertEqual(rc, 0, err[-400:])
        self.assertNotIn("dir_suffixes", err)


if __name__ == "__main__":
    unittest.main()
