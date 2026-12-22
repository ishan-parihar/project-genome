"""schema_version=3 `dept` module: PR001-PR007."""
from __future__ import annotations

import unittest

from tests._harness import ScratchRepo, codes, lint_json, structured

GOOD_PR = {
    "state": "active",
    "title": "Nightly backup verifier",
    "owner_role": "sre",
    "objective_ids": '["OB-1"]',
    "mode": "deterministic",
    "entrypoint": "scripts/verify_backup.sh",
    "step_kinds": '["snapshot","verify","report"]',
    "schedule_or_trigger": "cron 30 2 * * *",
    "telemetry_schema": "backup-verify/v1",
    "report_path": "var/reports/backup-verify.md",
}

GOOD_OB = {
    "state": "active", "title": "Zero unrecoverable backups",
    "owner_repo": "acme", "owner_role": "sre", "metric": "restore_drills",
    "baseline": "0", "target": ">= 4/year", "unit": "drills",
    "deadline": "2026-12-31", "evidence_source": "drill log",
    "assumptions": '["snapshots exist"]', "failure_modes": '["silent rot"]',
    "bound_processes": '["PR-1"]', "board_approval_ref": "board/2026-01-01",
}


class ProcessV3(ScratchRepo):
    def _both(self):
        self.config()
        self.record("objectives/OB-1.md", "OB-1", GOOD_OB, kind="objective")

    def test_clean_active_process_passes(self):
        self._both()
        self.record("processes/PR-1.md", "PR-1", GOOD_PR, kind="process")
        doc = lint_json(self.repo)
        pr = [c for c in codes(doc) if c.startswith("PR")]
        self.assertEqual(pr, [], pr)

    def test_pr001_orphan_active_process(self):
        self._both()
        self.record("processes/PR-1.md", "PR-1",
                    {**GOOD_PR, "objective_ids": "[]"}, kind="process")
        doc = lint_json(self.repo)
        self.assertIn("PR001", codes(doc))
        # proposed state is not an orphan finding
        self.record("processes/PR-2.md", "PR-2",
                    {**GOOD_PR, "state": "proposed", "objective_ids": "[]"},
                    kind="process")
        doc = lint_json(self.repo)
        s = [x for x in structured(doc) if x["code"] == "PR001"]
        self.assertEqual([x["record_id"] for x in s], ["PR-1"])

    def test_pr002_missing_telemetry_and_report(self):
        self._both()
        self.record("processes/PR-1.md", "PR-1",
                    {**GOOD_PR, "report_path": "", "telemetry_schema": ""},
                    kind="process")
        doc = lint_json(self.repo)
        pr2 = [s for s in structured(doc) if s["code"] == "PR002"
               and s["record_id"] == "PR-1"]
        self.assertEqual(len(pr2), 2)

    def test_pr003_external_action_needs_contract(self):
        self._both()
        self.record("processes/PR-1.md", "PR-1",
                    {**GOOD_PR, "external_action": "true",
                     "contract_clause_id": ""}, kind="process")
        doc = lint_json(self.repo)
        self.assertIn("PR003", codes(doc))
        self.record("processes/PR-1.md", "PR-1",
                    {**GOOD_PR, "external_action": "true",
                     "contract_clause_id": "EXT-7"}, kind="process")
        doc = lint_json(self.repo)
        self.assertNotIn("PR003", codes(doc))

    def test_pr004_missing_entrypoint(self):
        self._both()
        self.record("processes/PR-1.md", "PR-1",
                    {**GOOD_PR, "entrypoint": ""}, kind="process")
        doc = lint_json(self.repo)
        self.assertIn("PR004", codes(doc))

    def test_pr005_006_007_dangling_refs(self):
        self._both()
        self.record("processes/PR-1.md", "PR-1",
                    {**GOOD_PR, "objective_ids": '["OB-1", "OB-404"]',
                     "adr_ids": '["AD-999"]', "guard_ids": '["G-404"]'},
                    kind="process")
        doc = lint_json(self.repo)
        for c in ("PR005", "PR006", "PR007"):
            self.assertIn(c, codes(doc), c)

    def test_pr007_single_letter_guard_id(self):
        self._both()
        self.record("guards/G-001.md", "G-001", {"state": "active"})
        self.record("processes/PR-1.md", "PR-1",
                    {**GOOD_PR, "guard_ids": '["G-001", "G-999"]'},
                    kind="process")
        doc = lint_json(self.repo)
        pr7 = [s for s in structured(doc) if s["code"] == "PR007"]
        self.assertEqual(len(pr7), 1, pr7)
        self.assertIn("G-999", pr7[0]["why"])
        self.assertNotIn("G-001`", pr7[0]["why"])

    def test_dept_module_off_silent(self):
        self.config(modules=("core", "objective"))
        self.record("processes/PR-1.md", "PR-1", {}, kind="process")
        doc = lint_json(self.repo)
        self.assertFalse(any(c.startswith("PR") for c in codes(doc)))


if __name__ == "__main__":
    unittest.main()
