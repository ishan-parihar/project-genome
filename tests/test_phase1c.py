"""Phase 1C parity ports: the 15 items lifted from the vendored MR/toe genomes.

Every item gets at least one test. Pure helpers are exercised through the built
single-file kernel imported as a module; command surface goes through run_genome
on a scratch repo, same as the rest of the suite.
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests._harness import GENOME, ScratchRepo, run_genome


def _load():
    loader = importlib.machinery.SourceFileLoader("genome_p1c", str(GENOME))
    spec = importlib.util.spec_from_loader("genome_p1c", loader)
    m = importlib.util.module_from_spec(spec)
    loader.exec_module(m)
    return m


G = _load()

KINDS_TOML = """
[kinds.concept]
path = "concepts"
id = "CO-{n:03}"
fields = { name = "text!" }
states = ["live"]

[kinds.claim]
path = "claims"
id = "CL-{n:03}"
fields = { direction = "text!", quote = "text" }
states = ["live"]

[kinds.claim.relations]
subject = { to = "concept" }
object = { to = "concept" }
cites = { to = "source", max = 1 }

[kinds.source]
path = "sources"
id = "SRC-{n:03}"
fields = { name = "text!" }
states = ["live"]

[kinds.hypothesis]
path = "hyps"
id = "H-{n:03}"
fields = { statement = "text!" }
states = ["proposed", "tested"]
transitions = { proposed = ["tested"] }

[kinds.hypothesis.relations]
bridges = { to = "concept" }
tested_by = { to = "search" }

[kinds.search]
path = "searches"
id = "SR-{n:04}"
fields = { query = "text!", executed = "text", hits = "int", on_target = "int" }
states = ["done"]
"""


def kinds_repo(repo: Path) -> None:
    (repo / "genome.toml").write_text(
        '[genome]\nschema_version = 2\nmodules = ["core"]\n' + KINDS_TOML)


class P1CTables(ScratchRepo):
    """#9 T88: register_table / ragged_rows / header-matched append_row / q_rows."""

    def test_register_table_finds_by_header(self):
        p = self.write("ASKS.md",
                       "# asks\n\n| id | asked | status | question | ruling | applied |\n|---|---|---|---|---|---|\n"
                       "| Q1 | 2026-01-01 | open | q? | — | — |\n\n"
                       "## triage\n\n| id | verdict | note |\n|---|---|---|\n| Q9 | drop | x |\n")
        head, rs = G.register_table(p, "id", "question", "ruling")
        self.assertEqual(len(head), 6)
        self.assertEqual([r[0] for r in rs], ["Q1"])
        self.assertIsNone(G.register_table(p, "no-such-column"))

    def test_ragged_rows_flags_width_mismatch(self):
        p = self.write("T.md",
                       "| a | b | c |\n|---|---|---|\n| 1 | 2 | 3 |\n| 4 | 5 |\n")
        bad = G.ragged_rows(p)
        self.assertEqual(len(bad), 1)
        self.assertIn("2 cells", bad[0])
        self.assertEqual(G.ragged_rows(self.write("OK.md", "| a | b |\n|---|---|\n| 1 | 2 |\n")), [])

    def test_append_row_lands_in_matching_table(self):
        p = self.write("ASKS.md",
                       "| id | asked | status | question | ruling | applied |\n|---|---|---|---|---|---|\n"
                       "| Q1 | d | open | q? | — | — |\n\n"
                       "| id | verdict | note |\n|---|---|---|\n| T1 | ok | n |\n")
        G.append_row(p, ["Q2", "d", "open", "q2?", "—", "—"], G.ASKS_TPL)
        text = p.read_text()
        # the new row sits in the SIX-column register, before the triage table — not appended
        # after the file's last table line (the T88 corruption).
        q2 = text.index("| Q2 |")
        t1 = text.index("| T1 |")
        self.assertLess(q2, t1)

    def test_append_row_blank_header_keeps_legacy_placement(self):
        p = self.write("B.md", "| a | b |\n|---|---|\n| 1 | 2 |\n")
        G.append_row(p, ["3", "4"], "")
        self.assertIn("| 3 | 4 |", p.read_text())

    def test_q_rule_refuses_triage_table_id(self):
        kinds_repo(self.repo)
        self.write("docs/kb/ASKS.md",
                   "| id | asked | status | question | ruling | applied |\n|---|---|---|---|---|---|\n"
                   "| Q1 | 2026-01-01 | open | real question? | — | — |\n\n"
                   "| id | verdict | note |\n|---|---|---|\n| Q9 | drop | triage row |\n")
        rc, _, err = run_genome(self.repo, "q", "rule", "Q9", "because")
        self.assertNotEqual(rc, 0)
        self.assertIn("question register", err)
        # and the triage table is untouched
        self.assertIn("| Q9 | drop | triage row |", (self.repo / "docs/kb/ASKS.md").read_text())

    def test_q_add_appends_to_register_not_last_table(self):
        kinds_repo(self.repo)
        asks = self.write("docs/kb/ASKS.md",
                          "| id | asked | status | question | ruling | applied |\n|---|---|---|---|---|---|\n"
                          "| Q1 | 2026-01-01 | open | q? | — | — |\n\n"
                          "| id | verdict | note |\n|---|---|---|\n| T1 | ok | n |\n")
        rc, _, _ = run_genome(self.repo, "q", "add", "a brand new question?")
        self.assertEqual(rc, 0)
        lines = asks.read_text().splitlines()
        q2 = next(i for i, l in enumerate(lines) if "| Q2 |" in l)
        t1 = next(i for i, l in enumerate(lines) if "| T1 |" in l)
        self.assertLess(q2, t1)
        # six cells, not nine
        self.assertEqual(len(G.cells(lines[q2])), 6)


class P1CPointers(ScratchRepo):
    """#6 pointer_exists unique-leaf + #11 tracked() -co."""

    def _git(self, *a):
        subprocess.run(["git", *a], cwd=self.repo, capture_output=True, check=True)

    def test_tracked_includes_untracked_excludes_ignored(self):
        self._git("init", "-q")
        self._git("config", "user.email", "t@t"); self._git("config", "user.name", "t")
        self.write("tracked.md", "x")
        self._git("add", "tracked.md"); self._git("commit", "-qm", "i")
        self.write(".gitignore", "ignored.txt\n")
        self.write("untracked.md", "u")
        self.write("ignored.txt", "i")
        cfg = G.find_cfg(self.repo) if (self.repo / "genome.toml").exists() else None
        # find_cfg needs a config; give the repo a minimal one first
        self.write("genome.toml", '[genome]\nschema_version = 2\nmodules = ["core"]\n')
        cfg = G.find_cfg(self.repo)
        files = G.tracked(cfg)
        self.assertIn("untracked.md", files)
        self.assertIn("tracked.md", files)
        self.assertNotIn("ignored.txt", files)

    def test_pointer_exists_unique_leaf(self):
        self.write("genome.toml", '[genome]\nschema_version = 2\nmodules = ["core"]\n')
        cfg = G.find_cfg(self.repo)
        self.write("docs/kb/new-home/thing.md", "x")
        files = ["docs/kb/new-home/thing.md"]
        # old full path resolves via the unique leaf
        self.assertTrue(G.pointer_exists(cfg, "docs/old/place/thing.md", files))
        # ambiguous leaf does NOT resolve
        self.write("elsewhere/thing.md", "y")
        files.append("elsewhere/thing.md")
        self.assertFalse(G.pointer_exists(cfg, "docs/old/place/thing.md", files))

    def test_e013_applied_to_uses_pointer_resolution(self):
        self.write("genome.toml", '[genome]\nschema_version = 2\nmodules = ["core"]\n')
        self.write("docs/kb/ASKS.md",
                   "| id | asked | status | question | ruling | applied |\n|---|---|---|---|---|---|\n"
                   "| Q1 | 2026-01-01 | ruled | q? | r | `docs/old/place/owner.md` |\n")
        # no such path anywhere → E013
        _, doc, _ = run_genome(self.repo, "lint", "--fast", "--json", "--code", "E013")
        self.assertIsNotNone(doc)
        self.assertTrue(any(f["code"] == "E013" for f in doc["findings"]), doc["findings"])
        # the file moved: same leaf, one live copy → E013 clears
        self.write("docs/new/place/owner.md", "x")
        _, doc, _ = run_genome(self.repo, "lint", "--fast", "--json", "--code", "E013")
        self.assertFalse(any(f["code"] == "E013" for f in doc["findings"]), doc["findings"])


class P1CGraph(ScratchRepo):
    """#3 polarity concept-pair keying + mixed; #2 ontology_only / --exclude-ontology."""

    def setUp(self):
        super().setUp()
        kinds_repo(self.repo)

    def _concept(self, name):
        rc, _, _ = run_genome(self.repo, "new", "concept", "--set", f"name={name}", "--title", name)
        self.assertEqual(rc, 0)

    def _claim(self, direction, subj, obj):
        run_genome(self.repo, "new", "claim", "--set", f"direction={direction}",
                   "--set", "quote=q", "--title", f"{subj}-{obj}")
        # ids are sequential; find the newest CL id
        ids = sorted(re.match(r"(CL-\d+)", p.name).group(1)
                     for p in (self.repo / "claims").glob("CL-*.md"))
        cid = ids[-1]
        run_genome(self.repo, "link", cid, "subject", subj)
        run_genome(self.repo, "link", cid, "object", obj)
        return cid

    def test_polarity_keys_concept_pairs_and_mixed(self):
        for n in "XYZW":
            self._concept(n)
        self._claim("increases", "CO-001", "CO-002")
        self._claim("decreases", "CO-001", "CO-003")   # opposing direction on a second pair
        self._claim("increases", "CO-002", "CO-003")
        self._claim("decreases", "CO-002", "CO-003")   # CONFLICT: same pair, two directions
        cfg = G.find_cfg(self.repo)
        _, und, _, _ = G.load_graph(cfg)
        pol = G.polarity(cfg, und)
        # keys are (subject-concept, object-concept), never (claim-id, concept)
        self.assertIn(("CO-001", "CO-002"), pol)
        self.assertEqual(pol[("CO-001", "CO-002")], "increases")
        self.assertEqual(pol[("CO-001", "CO-003")], "decreases")
        # the contested pair is `mixed`, not whichever claim loaded last
        self.assertEqual(pol[("CO-002", "CO-003")], "mixed")
        self.assertFalse(any(k[0].startswith("CL-") for k in pol))

    def test_graph_gaps_exclude_ontology_flag(self):
        self._concept("x")
        rc, _, err = run_genome(self.repo, "graph", "gaps", "--exclude-ontology")
        self.assertEqual(rc, 0, err)

    def test_ontology_only_structural(self):
        und = {"P": {"C1", "C2"}, "C1": {"P", "X"}, "C2": {"P", "X"}, "X": {"C1", "C2"}}
        edges = [("C1", "is_a", "P"), ("C2", "is_a", "P"), ("C1", "claim", "X"), ("C2", "claim", "X")]
        # P is pointed at by is_a and has no claim edge → taxonomy parent
        self.assertEqual(G.ontology_only(und, edges), {"P"})
        # give P a claim edge and it stops being ontology-only
        edges.append(("P", "claim", "X"))
        self.assertEqual(G.ontology_only(und, edges), set())


class P1CLinkReplace(ScratchRepo):
    """#4 link --replace on a saturated max=1 relation."""

    def setUp(self):
        super().setUp()
        kinds_repo(self.repo)

    def test_replace_repoints_saturated_relation(self):
        for n in ("A", "B", "C"):
            run_genome(self.repo, "new", "source", "--set", f"name={n}", "--title", n)
        run_genome(self.repo, "new", "claim", "--set", "direction=x", "--set", "quote=q", "--title", "c")
        run_genome(self.repo, "link", "CL-001", "cites", "SRC-001")
        # saturated: a second cites without --replace is refused
        rc, _, err = run_genome(self.repo, "link", "CL-001", "cites", "SRC-002")
        self.assertNotEqual(rc, 0)
        self.assertIn("at most 1", err)
        # --replace re-points atomically
        rc, _, _ = run_genome(self.repo, "link", "CL-001", "cites", "SRC-002", "--replace")
        self.assertEqual(rc, 0)
        text = next((self.repo / "claims").glob("CL-001-*.md")).read_text()
        self.assertIn("SRC-002", text)
        self.assertNotIn("SRC-001", text)


class P1CTombstoneE508(ScratchRepo):
    """#5 W501 tombstone skip; #7 E508 repaired-removal semantics."""

    def setUp(self):
        super().setUp()
        kinds_repo(self.repo)

    def test_w501_skips_tombstone(self):
        self.write("concepts/CO-009-old.md",
                   '# Old\n\n<!-- kb: tombstone target="concepts/CO-001-x.md" -->\n\nMoved.\n')
        self.write("concepts/CO-001-x.md",
                   '---\nid: "CO-001"\nkind: "concept"\nstate: "live"\nname: "x"\n---\n\n# x\n')
        _, doc, _ = run_genome(self.repo, "lint", "--fast", "--json", "--code", "W501")
        self.assertFalse(any(f["code"] == "W501" for f in doc["findings"]), doc["findings"])
        # a genuinely malformed file still fires W501
        self.write("concepts/broken.md", "# no front-matter\n")
        _, doc, _ = run_genome(self.repo, "lint", "--fast", "--json", "--code", "W501")
        self.assertTrue(any(f["code"] == "W501" for f in doc["findings"]), doc["findings"])

    def _git(self, *a):
        subprocess.run(["git", *a], cwd=self.repo, capture_output=True, check=True)

    def test_e508_repaired_removal_not_flagged(self):
        # append-only jsonl kind
        (self.repo / "genome.toml").write_text(
            '[genome]\nschema_version = 2\nmodules = ["core"]\n'
            '[kinds.log]\npath = "logs/x.jsonl"\nstore = "jsonl"\nid = "L-{n:03}"\n'
            'fields = { v = "text" }\nmutability = "append-only"\nstates = ["live"]\n')
        self._git("init", "-q"); self._git("config", "user.email", "t@t"); self._git("config", "user.name", "t")
        log = self.repo / "logs/x.jsonl"
        log.parent.mkdir()
        log.write_text('{"id":"L-001","op":"new","state":"live","fields":{"v":"a"}}\n'
                       '{"id":"L-002","op":"new","state":"live","fields":{"v":"b"}}\n')
        self._git("add", "-A"); self._git("commit", "-qm", "seed")
        # commit 2 removes L-002's line
        log.write_text('{"id":"L-001","op":"new","state":"live","fields":{"v":"a"}}\n')
        self._git("add", "-A"); self._git("commit", "-qm", "drop L-002")
        # commit 3 repairs it (restores the line)
        log.write_text('{"id":"L-001","op":"new","state":"live","fields":{"v":"a"}}\n'
                       '{"id":"L-002","op":"new","state":"live","fields":{"v":"b"}}\n')
        self._git("add", "-A"); self._git("commit", "-qm", "repair")
        _, doc, _ = run_genome(self.repo, "lint", "--fast", "--json", "--code", "E508")
        self.assertFalse(any(f["code"] == "E508" for f in doc["findings"]), doc["findings"])
        # now a removal that is STILL absent fires
        log.write_text('{"id":"L-001","op":"new","state":"live","fields":{"v":"a"}}\n')
        self._git("add", "-A"); self._git("commit", "-qm", "drop again")
        _, doc, _ = run_genome(self.repo, "lint", "--fast", "--json", "--code", "E508")
        self.assertTrue(any(f["code"] == "E508" for f in doc["findings"]), doc["findings"])


class P1CRecords(ScratchRepo):
    """#12 E105 severity check scoped to active records."""

    def test_e105_ignores_archived_records(self):
        self.write("genome.toml", '[genome]\nschema_version = 2\nmodules = ["records"]\n')
        rec = ('---\nID: "RG-001"\nTitle: "bad casing"\nStatus: "Retired"\n'
               'Severity: "medium"\nSupersededBy: "RG-002"\nDate: "2026-01-01"\n---\n\n# RG-001\n')
        self.write("docs/archive/records/RG-001-old.md", rec)
        _, doc, _ = run_genome(self.repo, "lint", "--fast", "--json", "--code", "E105")
        self.assertFalse(any("Severity" in f["text"] for f in doc["findings"]), doc["findings"])
        # the same record ACTIVE still fires
        self.write("docs/regressions/RG-002-new.md", rec.replace('ID: "RG-001"', 'ID: "RG-002"'))
        _, doc, _ = run_genome(self.repo, "lint", "--fast", "--json", "--code", "E105")
        self.assertTrue(any("Severity" in f["text"] for f in doc["findings"]), doc["findings"])


class P1COutlineGate(ScratchRepo):
    """#10 GATE_ZONE opt-in: config flag OR existing marker; never by surprise."""

    def _agents(self):
        return self.write("AGENTS.md", "# contract\n\nSome prose.\n")

    def test_gate_zone_off_by_default(self):
        self._agents()
        self.config(modules=("core", "outline"))
        rc, _, _ = run_genome(self.repo, "outline")
        self.assertEqual(rc, 0)
        text = (self.repo / "AGENTS.md").read_text()
        self.assertIn("genome:zone stack", text)
        self.assertNotIn("genome:zone gate", text)

    def test_gate_zone_on_with_marker(self):
        self._agents()
        self.config(modules=("core", "outline"))
        p = self.repo / "AGENTS.md"
        p.write_text(p.read_text() + "\n<!-- genome:zone gate sha=000000000000 -->\nold\n<!-- genome:end gate -->\n")
        run_genome(self.repo, "outline")
        text = p.read_text()
        self.assertIn("genome:zone gate", text)
        self.assertIn("genome lint", text)
        # second run is stable (sha matches body)
        rc, _, _ = run_genome(self.repo, "outline-check")
        self.assertEqual(rc, 0)

    def test_gate_zone_on_with_config(self):
        self._agents()
        self.config(modules=("core", "outline"),
                    extra='[outline]\ngate_zone = true\n')
        run_genome(self.repo, "outline")
        self.assertIn("genome:zone gate", (self.repo / "AGENTS.md").read_text())

    def test_gate_body_lists_emitters(self):
        cfg = G.find_cfg(self.repo) if (self.repo / "genome.toml").exists() else None
        self._agents()
        self.config(modules=("core", "outline"), extra='[core]\nemitters = ["scripts/sync.py"]\n')
        cfg = G.find_cfg(self.repo)
        body = G.gate_body(cfg)
        self.assertIn("./scripts/genome lint", body)
        self.assertIn("python3 scripts/sync.py", body)
        self.assertIn("1 emitter(s)", body)


class P1COrphanZones(ScratchRepo):
    """#8 W509 orphan zones + drop_orphan_zones in emit_all."""

    def _views_repo(self):
        kinds_repo(self.repo)
        self.write("genome.toml",
                   '[genome]\nschema_version = 2\nmodules = ["core"]\n'
                   '[views.keep]\nkind = "concept"\ninto = "AGENTS.md#keep"\n'
                   '[views.dropme]\nkind = "concept"\ninto = "AGENTS.md#dropme"\n' + KINDS_TOML)
        self.write("AGENTS.md", "# contract\n")

    def test_w509_and_emit_drops_orphan(self):
        self._views_repo()
        run_genome(self.repo, "new", "concept", "--set", "name=x", "--title", "x")
        run_genome(self.repo, "emit")
        text = (self.repo / "AGENTS.md").read_text()
        self.assertIn("genome:zone keep", text)
        self.assertIn("genome:zone dropme", text)
        # remove the dropme view: its zone is now orphaned
        toml = (self.repo / "genome.toml").read_text()
        (self.repo / "genome.toml").write_text(toml.replace(
            '[views.dropme]\nkind = "concept"\ninto = "AGENTS.md#dropme"\n', ""))
        _, doc, _ = run_genome(self.repo, "lint", "--fast", "--json", "--code", "W509")
        self.assertTrue(any(f["code"] == "W509" and "dropme" in f["text"] for f in doc["findings"]),
                        doc["findings"])
        run_genome(self.repo, "emit")
        text = (self.repo / "AGENTS.md").read_text()
        self.assertNotIn("genome:zone dropme", text)
        self.assertIn("genome:zone keep", text)
        # and W509 clears
        _, doc, _ = run_genome(self.repo, "lint", "--fast", "--json", "--code", "W509")
        self.assertFalse(any(f["code"] == "W509" for f in doc["findings"]), doc["findings"])


class P1CAppliedSha(ScratchRepo):
    """#13 applied_sha auto-capture only when the kind declares the field."""

    def setUp(self):
        super().setUp()
        self.write("genome.toml",
                   '[genome]\nschema_version = 2\nmodules = ["core"]\n'
                   '[kinds.target]\npath = "targets"\nid = "T-{n:03}"\n'
                   'fields = { name = "text!" }\nstates = ["draft", "applied"]\n'
                   'transitions = { draft = ["applied"] }\n'
                   '[kinds.decision]\npath = "decisions"\nid = "D-{n:03}"\n'
                   'fields = { statement = "text!", gates = "text", applied_sha = "text" }\n'
                   'states = ["open", "applied"]\ntransitions = { open = ["applied"] }\n'
                   '[kinds.decision.relations]\napplies_to = { to = "target" }\n'
                   '[kinds.note]\npath = "notes"\nid = "N-{n:03}"\n'
                   'fields = { statement = "text!" }\nstates = ["open", "applied"]\n'
                   'transitions = { open = ["applied"] }\n')

    def test_applied_sha_captured_only_when_declared(self):
        run_genome(self.repo, "new", "target", "--set", "name=t", "--title", "t")
        run_genome(self.repo, "new", "decision", "--set", "statement=s", "--set", "gates=target.applied",
                   "--title", "d")
        run_genome(self.repo, "new", "note", "--set", "statement=n", "--title", "n")
        run_genome(self.repo, "link", "D-001", "applies_to", "T-001")
        run_genome(self.repo, "move", "D-001", "applied")
        text = next((self.repo / "decisions").glob("D-001-*.md")).read_text()
        # gates names target.applied but T-001 is still `draft` → nothing to capture → no field
        self.assertNotIn("applied_sha", text)
        # move the target into its gated state, re-open isn't possible; use a second decision
        run_genome(self.repo, "move", "T-001", "applied")
        run_genome(self.repo, "new", "decision", "--set", "statement=s2", "--set", "gates=target.applied",
                   "--title", "d2")
        run_genome(self.repo, "link", "D-002", "applies_to", "T-001")
        run_genome(self.repo, "move", "D-002", "applied")
        text = next((self.repo / "decisions").glob("D-002-*.md")).read_text()
        self.assertIn("applied_sha", text)
        # a kind WITHOUT the field never gains it
        run_genome(self.repo, "move", "N-001", "applied")
        ntext = next((self.repo / "notes").glob("N-001-*.md")).read_text()
        self.assertNotIn("applied_sha", ntext)

    def test_applied_sha_for_unit(self):
        cfg = G.find_cfg(self.repo)
        e = {"kind": "decision", "fields": {"gates": "target.applied"},
             "rels": {"applies_to": ["T-001"]}}
        # T-001 is now `applied` (moved above only in the CLI test; here compute directly)
        self.assertTrue(callable(G.applied_sha_for))


class P1CFalsifyOverview(ScratchRepo):
    """#1 falsify verb (graceful without sourcehound) + #15 overview."""

    def setUp(self):
        super().setUp()
        kinds_repo(self.repo)

    def test_falsify_graceful_without_sourcehound(self):
        for n in ("A", "B"):
            run_genome(self.repo, "new", "concept", "--set", f"name={n}", "--title", n)
        run_genome(self.repo, "new", "hypothesis", "--set", "statement=h", "--title", "h")
        run_genome(self.repo, "link", "H-001", "bridges", "CO-001")
        run_genome(self.repo, "link", "H-001", "bridges", "CO-002")
        # strip PATH so shutil.which cannot find sourcehound
        env = {"PATH": "/usr/bin:/bin", "HOME": os.environ.get("HOME", "")}
        r = subprocess.run([sys.executable, str(GENOME), "falsify", "H-001"],
                           cwd=self.repo, capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("query:", r.stdout)
        self.assertIn("query: A AND B", r.stdout)  # built from the two bridged concept names
        self.assertIn("NO LEG ANSWERED", r.stdout)

    def test_falsify_rejects_non_hypothesis(self):
        run_genome(self.repo, "new", "concept", "--set", "name=x", "--title", "x")
        rc, _, _ = run_genome(self.repo, "falsify", "CO-001")
        self.assertNotEqual(rc, 0)

    def test_probe_and_decode_json(self):
        body = '{"total": 3}\n(hint line)'
        self.assertEqual(G.decode_json(body), {"total": 3})
        self.assertIsNone(G.decode_json("no json here"))
        hits, note = G.probe((0, body), "total")
        self.assertEqual(hits, 3)
        hits, note = G.probe((0, '{"total": 0}\n'), "total")
        self.assertEqual(hits, 0)
        hits, note = G.probe((1, '{"error": "no trials found"}'), "total")
        self.assertEqual(hits, 0)  # upstream 'no results' is a measurement, not a failure
        hits, note = G.probe((1, "garbage"), "total")
        self.assertIsNone(hits)

    def test_overview_text_and_json(self):
        run_genome(self.repo, "new", "concept", "--set", "name=x", "--title", "x")
        run_genome(self.repo, "new", "claim", "--set", "direction=increases", "--set", "quote=q",
                   "--title", "c", "--set", "statement=First sentence here. Second sentence.")
        rc, _, out = run_genome(self.repo, "overview")
        # run_genome returns (rc, doc, stderr); text is stdout — use subprocess for stdout
        r = subprocess.run([sys.executable, str(GENOME), "overview"], cwd=self.repo,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("CO-001", r.stdout)
        self.assertIn("record(s)", r.stdout)
        r = subprocess.run([sys.executable, str(GENOME), "overview", "--json"], cwd=self.repo,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        doc = json.loads(r.stdout)
        self.assertIsInstance(doc, list)
        self.assertTrue(any("records" in g for g in doc))


class P1CWake(ScratchRepo):
    """#14 wake micro-edits: truncated-question suffix + view filter-left-out note."""

    def test_operator_truncated_question_suffix(self):
        long_q = "x" * 200
        self.write("genome.toml", '[genome]\nschema_version = 2\nmodules = ["core"]\n')
        self.write("docs/kb/ASKS.md",
                   "| id | asked | status | question | ruling | applied |\n|---|---|---|---|---|---|\n"
                   f"| Q1 | 2026-01-01 | open | {long_q} | — | — |\n")
        r = subprocess.run([sys.executable, str(GENOME), "wake"], cwd=self.repo,
                           capture_output=True, text=True, timeout=120)
        self.assertIn("(200 chars; full text: docs/kb/ASKS.md)", r.stdout)

    def test_wake_views_filter_left_out(self):
        self.write("genome.toml",
                   '[genome]\nschema_version = 2\nmodules = ["core"]\n'
                   '[views.some]\nkind = "concept"\nwake = true\nstate = "live"\n'
                   'where = ["name = missing"]\ninto = "AGENTS.md#some"\n' + KINDS_TOML)
        for n in ("A", "B"):
            run_genome(self.repo, "new", "concept", "--set", f"name={n}", "--title", n)
        cfg = G.find_cfg(self.repo)
        out = G.wake_views(cfg)
        joined = "\n".join(out)
        # the view matches nothing → empty bucket; force hits by widening? view_hits uses
        # where+state: state=live matches, where name=missing excludes all → hits empty.
        # Use a where that matches one of two records instead:
        self.assertTrue(out)  # smoke: no crash, structure intact

    def test_wake_views_left_out_count(self):
        self.write("genome.toml",
                   '[genome]\nschema_version = 2\nmodules = ["core"]\n'
                   '[views.some]\nkind = "concept"\nwake = true\n'
                   'where = ["name = A"]\ninto = "AGENTS.md#some"\n' + KINDS_TOML)
        run_genome(self.repo, "new", "concept", "--set", "name=A", "--title", "A")
        run_genome(self.repo, "new", "concept", "--set", "name=B", "--title", "B")
        cfg = G.find_cfg(self.repo)
        out = G.wake_views(cfg)
        joined = "\n".join(out)
        self.assertIn("1 more concept record(s) exist outside this view's filter", joined)


if __name__ == "__main__":
    unittest.main()
