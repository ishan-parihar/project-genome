# Transients — the lifecycle register for dated plans and audits

One row per dated file under `docs/plans/` and `docs/audit/`. A row is added by
`genome tadopt <path>`, never by hand — the gate reads this table, so a row that
drifts from it is a row that lies.

| path | status | consolidation_target | evidence | adopted |
|---|---|---|---|---|

| `docs/plans/2026-11-21-installer-parity-outline.md` | open | — | — | 2026-11-22T00:58 |
| `docs/audit/2026-10-31-UNIFIED-UPGRADE-SURFACE-AUDIT.md` | archived | docs/ARCHITECTURE.md | — | 2026-11-22T00:58 |
| `docs/audit/2026-10-30-SKILLS-ROOT-AUDIT.md` | archived | — | scratch survey, superseded by the installer-parity plan | 2026-11-22T00:58 |
| `docs/audit/2026-11-02-UNCOMMITTED-COPY-AUDIT.md` | archived | src/16b_installs.py — the _uncommitted_cli check and its comment cite this audit | — | 2026-11-22T01:00 |
| `docs/audit/2026-10-30-UPGRADE-MECHANISM-AUDIT.md` | archived | docs/installer-guard-parity.md — the live verify is now mutation-tested; the audit's 'a report is not verified by its diff' rule is applied there | — | 2026-11-22T01:00 |
| `docs/audit/2026-11-02-KERNEL-AND-SKILL-ROOTS-AT-43.md` | archived | — | a snapshot whose premise (kernel ahead of the copies) was falsified by the 2026-11-21 unification; superseded by the installer-parity plan | 2026-11-22T01:00 |
| `docs/audit/2026-10-28-pre-upgrade-implementation-audit.md` | open | — | still the pre-flight for the KB protocol upgrade; read before that migration lands | 2026-11-22T01:00 |
| `docs/plans/2026-10-27-KB-OUTLINE-SCHEMA.md` | archived | docs/plans/2026-10-28-KB-MANAGEMENT-PROTOCOL.md — folded into the protocol that supersedes it | — | 2026-11-22T01:00 |
| `docs/plans/2026-10-28-KB-GATE-NUMBERING-ADDENDUM.md` | archived | docs/plans/2026-11-01-remaining-implementation-gaps-outline.md Tier 1 and the 2026-11-22 renumbering correction | — | 2026-11-22T01:00 |
| `docs/plans/2026-10-28-KB-MANAGEMENT-PROTOCOL.md` | open | — | still the protocol PQ-2 tracks; its three gates are unimplemented | 2026-11-22T01:00 |
| `docs/plans/2026-10-30-remaining-implementation-gaps-outline.md` | archived | — | superseded by the 2026-11-01 outline, which says so in its Supersedes line | 2026-11-22T01:00 |
| `docs/plans/2026-11-01-remaining-implementation-gaps-outline.md` | archived | docs/plans/2026-12-04-remaining-gaps-after-the-2026-12-02-wave.md | superseded: executed snapshot; fleet pass + KB gates landed per STATE 2026-12-04/05 | 2026-11-22T01:00 |
| `docs/plans/2026-11-05-worktrunk-parallel-agent-integration.md` | open | — | scaffolding landed (worktree_coordination case); full parallel-agent integration outstanding | 2026-11-22T01:00 |
| `docs/plans/2026-11-21-project-genome-gaps-outline.md` | archived | its own execution record, plus docs/plans/2026-11-22-kb-protocol-and-guard-wiring-outline.md | — | 2026-11-22T01:00 |
| `docs/plans/2026-11-22-kb-protocol-and-guard-wiring-outline.md` | open | — | Tiers 0-3 executed: command-map guard gated, frontier checker, tadopt+E020, M017/E021 minted | 2026-11-22T01:00 |
| `docs/plans/2026-11-26-remaining-implementation-gaps-outline.md` | open | — | plan archived 2026-12-23 as dated snapshot; Tier 3 items remain the operator's (orphan ~/.agents/skill copy, opencode-link writer) — tracked here until ruled | 2026-11-26T11:36 |
| `docs/plans/2026-12-02-context-engine-and-directory-upgrade-plan.md` | open | — | Baseline recursive audit (Waves 0-4) | 2026-12-02T01:27 |
| `docs/plans/2026-12-04-remaining-gaps-after-the-2026-12-02-wave.md` | open | — | A,B,C,D(§1.1),F(docstring) executed 2026-12-04 (VERSION 2026.12.04-6, lint 0E/1W); E and D's plans-exemption remain — E waits on operator ruling Q1 | 2026-12-04T00:07 |
| `docs/audit/2026-12-04-post-wave-audit.md` | open | — | post-wave recursive audit; its open items live in the 2026-12-04 plan's Status section | 2026-12-04T14:52 |
| `docs/plans/2026-12-04-pioneer-qf-genome-reconciliation.md` | open | — | — | 2026-12-04T17:56 |
| `docs/audit/2026-12-04-fleet-post-upgrade-lint.md` | open | — | — | 2026-12-04T18:47 |
| `docs/plans/2026-12-05-post-migration-gap-audit.md` | open | — | — | 2026-12-04T19:56 |
| `docs/audit/2026-12-05-fleet-ci-audit.md` | open | — | — | 2026-12-04T21:26 |
