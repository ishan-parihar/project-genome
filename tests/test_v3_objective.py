"""schema_version=3 `objective` module: OB001-OB009 + v2 non-interference."""
from __future__ import annotations

import unittest

from tests._harness import ScratchRepo, codes, lint_json, run_genome, structured

GOOD_OB = {
    "state": "active",
    "title": "Double weekly active users",
    "owner_repo": "acme",
    "owner_role": "growth",
    "metric": "wau",
    "baseline": "1000",
    "target": ">= 2000",
    "unit": "users",
    "deadline": "2026-06-30",
    "evidence_source": "analytics weekly",
    "assumptions": '["channel mix holds", "no pricing change"]',
    "failure_modes": '["channel saturates", "onboarding leaks"]',
    "anti_goals": '["no paid acquisition"]',
    "kill_criteria": "CAC > LTV for 2 quarters",
    "bound_processes": '["PR-1"]',
    "board_approval_ref": "board/2026-01-05",
}


class ObjectiveV3(ScratchRepo):
    def _lint(self, **kw):
        return lint_json(self.repo, *kw)

    def test_schema2_non_interference(self):
        """A schema_version=2 repo with OB records and the module off: zero OB codes."""
        self.config(schema=2, modules=("core",))
        self.record("objectives/OB-1.md", "OB-1", {**GOOD_OB, "state": "active"},
                    kind="objective")
        doc = self._lint()
        self.assertFalse(any(c.startswith("OB") for c in codes(doc)), codes(doc))
        self.assertFalse(any(s["code"].startswith("OB") for s in structured(doc)))

    def test_module_off_schema3_silent(self):
        """schema_version=3 WITHOUT the module enabled: still silent."""
        self.config(schema=3, modules=("core",))
        self.record("objectives/OB-1.md", "OB-1", {**GOOD_OB, "metric": ""},
                    kind="objective")
        doc = self._lint()
        self.assertFalse(any(c.startswith("OB") for c in codes(doc)))

    def test_clean_active_objective_passes(self):
        self.config()
        self.record("processes/PR-1.md", "PR-1",
                    {"state": "active", "title": "Weekly metrics report",
                     "owner_role": "ops", "objective_ids": '["OB-1"]',
                     "mode": "deterministic", "entrypoint": "scripts/metrics.sh",
                     "step_kinds": '["collect","report"]',
                     "schedule_or_trigger": "cron 0 9 * * 1",
                     "telemetry_schema": "metrics/v1",
                     "report_path": "var/reports/metrics.md"},
                    kind="process")
        self.record("objectives/OB-1.md", "OB-1", GOOD_OB, kind="objective")
        doc = self._lint()
        ob = [c for c in codes(doc) if c.startswith("OB")]
        self.assertEqual(ob, [], ob)

    def test_ob001_missing_smart_fields(self):
        self.config()
        bad = dict(GOOD_OB)
        for k in ("metric", "baseline", "target", "unit", "deadline", "evidence_source"):
            bad[k] = ""
        self.record("objectives/OB-1.md", "OB-1", bad, kind="objective")
        doc = self._lint()
        self.assertIn("OB001", codes(doc))
        s = [x for x in structured(doc) if x["code"] == "OB001"]
        self.assertEqual(s[0]["record_id"], "OB-1")
        for k in ("code", "severity", "path", "record_id", "why", "fix_hint"):
            self.assertIn(k, s[0])

    def test_ob002_vague_target_and_title(self):
        self.config()
        self.record("objectives/OB-1.md", "OB-1",
                    {**GOOD_OB, "target": "make it better", "title": "Grow"},
                    kind="objective")
        doc = self._lint()
        self.assertIn("OB002", codes(doc))
        self.assertGreaterEqual(
            sum(1 for s in structured(doc) if s["code"] == "OB002"), 1)

    def test_ob003_ob004_first_principles_and_inversion(self):
        self.config()
        self.record("objectives/OB-1.md", "OB-1",
                    {**GOOD_OB, "assumptions": "", "failure_modes": "[]"},
                    kind="objective")
        doc = self._lint()
        self.assertIn("OB003", codes(doc))
        self.assertIn("OB004", codes(doc))

    def test_ob005_decomposes_cycle(self):
        self.config()
        self.record("objectives/OB-1.md", "OB-1",
                    {**GOOD_OB, "decomposes_from": '["OB-2"]', "bound_processes": ""},
                    kind="objective")
        self.record("objectives/OB-2.md", "OB-2",
                    {**GOOD_OB, "id_note": "", "decomposes_from": '["OB-1"]',
                     "bound_processes": "", "board_approval_ref": ""},
                    kind="objective")
        # OB-2 lacks approval → OB009 too; we only assert the cycle code.
        doc = self._lint()
        self.assertIn("OB005", codes(doc))

    def test_ob006_ob007_dangling_refs(self):
        self.config()
        self.record("objectives/OB-1.md", "OB-1",
                    {**GOOD_OB, "bound_processes": '["PR-999"]',
                     "decomposes_from": '["OB-999"]'}, kind="objective")
        doc = self._lint()
        self.assertIn("OB006", codes(doc))
        self.assertIn("OB007", codes(doc))

    def test_ob008_active_needs_active_process(self):
        self.config()
        # bound process exists but is `proposed`, not `active`
        self.record("processes/PR-1.md", "PR-1",
                    {"state": "proposed", "title": "p", "owner_role": "ops",
                     "objective_ids": "[]", "mode": "deterministic",
                     "entrypoint": "x", "report_path": "r",
                     "telemetry_schema": "t"}, kind="process")
        self.record("objectives/OB-1.md", "OB-1", GOOD_OB, kind="objective")
        doc = self._lint()
        self.assertIn("OB008", codes(doc))
        # kind_exempt silences it
        self.record("objectives/OB-2.md", "OB-2",
                    {**GOOD_OB, "kind_exempt": "true"}, kind="objective")
        doc = self._lint()
        ob8 = [s for s in structured(doc) if s["code"] == "OB008"]
        self.assertEqual([s["record_id"] for s in ob8], ["OB-1"])

    def test_ob009_board_approval(self):
        self.config()
        self.record("objectives/OB-1.md", "OB-1",
                    {**GOOD_OB, "board_approval_ref": ""}, kind="objective")
        doc = self._lint()
        self.assertIn("OB009", codes(doc))
        # draft state is exempt from the committed-state rules
        self.record("objectives/OB-2.md", "OB-2",
                    {**GOOD_OB, "state": "draft", "board_approval_ref": "",
                     "metric": "", "assumptions": "", "failure_modes": ""},
                    kind="objective")
        doc = self._lint()
        s = [x for x in structured(doc) if x["code"] in ("OB001", "OB009")
             and x["record_id"] == "OB-2"]
        self.assertEqual(s, [])

    def test_format_json_flag(self):
        self.config()
        rc, doc, _ = run_genome(self.repo, "lint", "--fast", "--format", "json")
        self.assertIsNotNone(doc)
        self.assertIn("findings", doc)


if __name__ == "__main__":
    unittest.main()
