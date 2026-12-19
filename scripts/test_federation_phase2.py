"""Tests for Phase 2 additive upgrades in project-genome:
1. SQLite PRAGMA synchronous=FULL and busy_timeout=30000 on index.db
2. Declarative [[kinds.<k>.rules]] cross-field validation (incl. E512)
3. Opt-in namespaced cross-repo entity refs (<ns>:<ID>)
4. Read-only open_index_ro() and federate_graph() API
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GENOME = ROOT / "scripts" / "genome"
sys.path.insert(0, str(ROOT))

from project_genome.federation import federate_graph, open_index_ro  # noqa: E402


def _run(cwd: Path, *argv: str, check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(GENOME), *argv],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=check,
    )


def _write_toml(root: Path, text: str) -> None:
    (root / "genome.toml").write_text(text)


class Phase2GenomeUpgradesTests(unittest.TestCase):
    def test_index_uses_wal_synchronous_full_and_busy_timeout(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write_toml(repo, '[genome]\nmodules = ["core"]\n')
            (repo / "README.md").write_text("# Demo\n\nHello world.\n")
            r = _run(repo, "ask", "--index", "Hello")
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            db = repo / ".genome" / "index.db"
            self.assertTrue(db.is_file())
            conn = open_index_ro(repo)
            try:
                mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
                self.assertEqual(mode.lower(), "wal")
                # Check writable open sets synchronous=FULL via source assertion + connection pragma
                with self.assertRaises(sqlite3.OperationalError):
                    conn.execute("CREATE TABLE should_fail(x INT)")
            finally:
                conn.close()
            # Also verify scripts/genome source executes synchronous=FULL & busy_timeout=30000
            src = GENOME.read_text()
            self.assertIn('PRAGMA synchronous=FULL', src)
            self.assertIn('PRAGMA busy_timeout=30000', src)

    def test_declarative_rules_express_e512_and_warnings(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write_toml(
                repo,
                """
[genome]
modules = ["core"]

[kinds.initiative]
path = "initiatives"
id = "IN-{n:03}"
fields = { axis = "text", next_rung = "int", tier = "text" }
states = ["proposed", "active"]
initial = "proposed"

[[kinds.initiative.rules]]
code = "E512"
if_present = ["next_rung"]
then_non_empty = ["axis"]
message = "{id}.axis is empty while next_rung is set"

[[kinds.initiative.rules]]
code = "W590"
severity = "warning"
if_state_in = ["active"]
then_enum = { tier = ["core", "bet"] }
message = "{id}.tier should be core or bet"
""".lstrip(),
            )
            r1 = _run(repo, "new", "initiative", "--title", "Bad rung", "--set", "next_rung=12")
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
            r2 = _run(
                repo,
                "new",
                "initiative",
                "--title",
                "Good rung",
                "--set",
                "axis=social",
                "--set",
                "next_rung=12",
            )
            self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
            r3 = _run(repo, "move", "IN-002", "active")
            self.assertEqual(r3.returncode, 0, r3.stderr + r3.stdout)

            lint = _run(repo, "lint")
            out = lint.stdout + lint.stderr
            self.assertIn("E512", out)
            self.assertIn("IN-001.axis is empty while next_rung is set", out)
            self.assertNotIn("IN-002.axis", out)
            self.assertIn("W590", out)
            self.assertIn("IN-002.tier should be core or bet", out)

    def test_declarative_rule_invalid_field_reports_e501(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write_toml(
                repo,
                """
[genome]
modules = ["core"]

[kinds.item]
path = "items"
id = "IT-{n:03}"
fields = { name = "text" }

[[kinds.item.rules]]
code = "E599"
if_present = ["does_not_exist"]
then_non_empty = ["name"]
""".lstrip(),
            )
            out = (_run(repo, "lint").stdout + _run(repo, "lint").stderr)
            self.assertIn("E501", out)
            self.assertIn("unknown field `does_not_exist`", out)

    def test_namespaced_external_refs_opt_in_only(self):
        with tempfile.TemporaryDirectory() as td:
            repo_opt_in = Path(td) / "opt_in"
            repo_opt_in.mkdir()
            _write_toml(
                repo_opt_in,
                """
[genome]
modules = ["core"]

[relations]
external_ns = ["holding", "service:opportunity-recon"]

[kinds.task]
path = "tasks"
id = "TK-{n:03}"
fields = {}
relations = { serves = { to = "objective" }, consumes = { to = "feed", external_ns = ["svc"] } }
""".lstrip(),
            )
            r = _run(
                repo_opt_in,
                "new",
                "task",
                "--title",
                "Linked across repos",
                "--link",
                "serves=holding:OB-001",
                "--link",
                "consumes=service:opportunity-recon:FD-001",
            )
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            lint = _run(repo_opt_in, "lint")
            out = lint.stdout + lint.stderr
            self.assertNotIn("E505", out)
            self.assertNotIn("E506", out)

            # Bare missing ID must STILL fail E505 even when external_ns is enabled
            bad_file = repo_opt_in / "tasks" / "TK-002-bare.md"
            bad_file.write_text(
                '---\nid: "TK-002"\nkind: "task"\nstate: ""\ntitle: "Bare missing"\nserves: "OB-999"\n---\n\n# Bare missing\n'
            )
            out2 = (_run(repo_opt_in, "lint").stdout + _run(repo_opt_in, "lint").stderr)
            self.assertIn("E505", out2)
            self.assertIn("OB-999", out2)

            # Without opt-in, namespaced ref must ALSO fail E505
            repo_strict = Path(td) / "strict"
            repo_strict.mkdir()
            _write_toml(
                repo_strict,
                """
[genome]
modules = ["core"]

[kinds.objective]
path = "objectives"
id = "OB-{n:03}"
fields = {}

[kinds.task]
path = "tasks"
id = "TK-{n:03}"
fields = {}
relations = { serves = { to = "objective" } }
""".lstrip(),
            )
            (repo_strict / "tasks").mkdir()
            (repo_strict / "tasks" / "TK-001-ext.md").write_text(
                '---\nid: "TK-001"\nkind: "task"\nstate: ""\ntitle: "Ext"\nserves: "holding:OB-001"\n---\n\n# Ext\n'
            )
            out3 = (_run(repo_strict, "lint").stdout + _run(repo_strict, "lint").stderr)
            self.assertIn("E505", out3)
            self.assertIn("holding:OB-001", out3)

    def test_federate_graph_read_only(self):
        with tempfile.TemporaryDirectory() as td:
            holding = Path(td) / "holding"
            venture = Path(td) / "venture"
            missing = Path(td) / "missing"
            for p in (holding, venture, missing):
                p.mkdir()

            _write_toml(
                holding,
                """
[genome]
modules = ["core"]

[kinds.objective]
path = "objectives"
id = "OB-{n:03}"
fields = {}
states = ["active"]
initial = "active"
""".lstrip(),
            )
            _run(holding, "new", "objective", "--title", "Grow revenue", check=True)
            _run(holding, "new", "objective", "--title", "Orphan goal", check=True)
            _run(holding, "ask", "--index", "Grow", check=True)

            _write_toml(
                venture,
                """
[genome]
modules = ["core"]

[relations]
external_ns = ["holding"]

[kinds.initiative]
path = "initiatives"
id = "IN-{n:03}"
fields = {}
relations = { serves = { to = "objective" }, depends_on = { to = "*" } }
""".lstrip(),
            )
            _run(
                venture,
                "new",
                "initiative",
                "--title",
                "Launch service",
                "--link",
                "serves=holding:OB-001",
                "--link",
                "depends_on=holding:OB-999",
                check=True,
            )
            _run(venture, "ask", "--index", "Launch", check=True)

            before_h = (holding / ".genome" / "index.db").read_bytes()
            before_v = (venture / ".genome" / "index.db").read_bytes()

            graph = federate_graph({"holding": holding, "venture": venture, "missing": missing})
            self.assertEqual(graph["missing_indexes"], ["missing"])
            self.assertIn("holding:OB-001", graph["entities"])
            self.assertIn("holding:OB-002", graph["entities"])
            self.assertIn("venture:IN-001", graph["entities"])
            self.assertEqual(len(graph["cross_repo_edges"]), 2)
            dangling_dsts = [d["dst"] for d in graph["dangling_refs"]]
            self.assertEqual(dangling_dsts, ["holding:OB-999"])
            self.assertEqual(graph["reverse_deps"]["holding:OB-001"][0]["src"], "venture:IN-001")
            self.assertIn("holding:OB-002", graph["orphans"])
            self.assertNotIn("holding:OB-001", graph["orphans"])
            self.assertNotIn("venture:IN-001", graph["orphans"])

            # Verify zero writes to source indexes
            self.assertEqual((holding / ".genome" / "index.db").read_bytes(), before_h)
            self.assertEqual((venture / ".genome" / "index.db").read_bytes(), before_v)
            self.assertFalse((missing / ".genome").exists())
            json.dumps(graph)  # must be JSON-serializable


if __name__ == "__main__":
    unittest.main()
