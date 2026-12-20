"""F1 absorption: W00A/W00B suppression audit + W006 date strip are NATIVE.

These rules were holon-local patch `scripts/genome_apply_f1.py`; upstream
ported them into src/09_lint_checks.py (see its header comment). These tests
pin the behaviour so the patch script can never be needed again.
"""
from __future__ import annotations

import unittest

from tests._harness import ScratchRepo, codes, lint_json


class F1Rules(ScratchRepo):
    def _w(self, config_text: str, config_name: str = "genome.toml") -> set[str]:
        self.write(config_name, config_text)
        return codes(lint_json(self.repo))

    def test_w00a_unexplained_existing_path_fires(self):
        self.write("docs/real.md", "# real\n")
        got = self._w('[genome]\nschema_version = 2\nmodules = ["core"]\n'
                      '[core]\npointer_ignore = ["docs/real.md"]\n')
        self.assertIn("W00A", got)

    def test_w00a_reasoned_entry_passes(self):
        self.write("docs/real.md", "# real\n")
        got = self._w('[genome]\nschema_version = 2\nmodules = ["core"]\n'
                      '[core]\npointer_ignore = ["docs/real.md"  # instance-side file, not in repo\n]\n')
        self.assertNotIn("W00A", got)

    def test_w00a_string_form_reason_covers_all_paths(self):
        self.write("docs/a.md", "# a\n")
        self.write("docs/b.md", "# b\n")
        got = self._w('[genome]\nschema_version = 2\nmodules = ["core"]\n'
                      '[core]\npointer_ignore = "docs/a.md docs/b.md"  # both live in $HOLON_HOME\n')
        self.assertNotIn("W00A", got)

    def test_unrelated_section_comment_does_not_exempt(self):
        self.write("docs/real.md", "# real\n")
        got = self._w('[genome]\nschema_version = 2\nmodules = ["core"]\n'
                      '[paths]\n# docs/real.md is fine, honest\n'
                      '[core]\npointer_ignore = ["docs/real.md"]\n')
        self.assertIn("W00A", got)

    def test_w00b_glob_with_dead_directory(self):
        # docs/ exists (setUp made docs/plans/) but `docs/*.md` matches nothing.
        got = self._w('[genome]\nschema_version = 2\nmodules = ["core"]\n'
                      '[core]\npointer_ignore = ["docs/*.md"]\n')
        self.assertIn("W00B", got)

    def test_kb_toml_fallback(self):
        """Legacy kb.toml (no genome.toml) still gets the audit."""
        self.write("docs/real.md", "# real\n")
        got = self._w('[kb]\nmodules = ["core"]\n'
                      '[paths]\npointer_ignore = ["docs/real.md"]\n',
                      config_name="kb.toml")
        self.assertIn("W00A", got)

    def test_w006_duplicate_dated_plans_fire(self):
        self.write("docs/plans/2026-01-01-fix-flux.md",
                   "# 2026-01-01 fix the flux capacitor\n\nbody\n")
        self.write("docs/plans/2026-02-02-fix-flux.md",
                   "# 2026-02-02 fix the flux capacitor\n\nbody\n")
        got = self._w('[genome]\nschema_version = 2\nmodules = ["core"]\n')
        self.assertIn("W006", got)

    def test_w006_distinct_plans_pass(self):
        self.write("docs/plans/2026-01-01-fix-flux.md",
                   "# 2026-01-01 fix the flux capacitor\n\nbody\n")
        self.write("docs/plans/2026-02-02-write-tests.md",
                   "# 2026-02-02 write the regression tests\n\nbody\n")
        got = self._w('[genome]\nschema_version = 2\nmodules = ["core"]\n')
        self.assertNotIn("W006", got)


if __name__ == "__main__":
    unittest.main()
