<!-- genome:zone index --><!--/genome:zone-->
# INDEX — which document owns which question

Every live doc, the question it answers, and — the part that matters more — the
question it must NOT answer, because two docs claiming one question is how a reader is
told two different things.

Read this first when you do not know where something belongs. When a doc is missing
here, it is unowned: `E301` fires for an owner-location doc that no row names, and
`W009` for a docs page nothing links.

| File | Status | Owns | Not for |
|---|---|---|---|
| `README.md` | LIVE | what this is, how to install it, where to start | the command reference — that is `RUNBOOK.md` |
| `AGENTS.md` | LIVE | the agent contract: entry, roles, the four loci, the code catalogue, the gate | reader-facing prose |
| `SKILL.md` | LIVE | when a harness should load this skill, and its command map | how to run a command — that is `RUNBOOK.md` |
| `docs/ARCHITECTURE.md` | LIVE | the module map: what each `src/NN_*.py` owns, how the checks compose, where to add a code | how to run a command |
| `docs/RUNBOOK.md` | LIVE | the exact command for every operation | why a command is shaped that way |
| `docs/INDEX.md` | LIVE | which doc owns which question (this page) | reading order — that is `OUTLINE.md` |
| `docs/OUTLINE.md` | LIVE | the reading order for a first look at the codebase | the per-doc ownership question |
| `docs/PUBLISHING.md` | LIVE | how a release is cut, tagged and shipped | how the CLI works |
| `docs/installer-guard-parity.md` | LIVE | what the cross-platform installer suite must keep identical | general install instructions — that is `README.md` |
| `docs/RECORDS.md` | EVIDENCE | the index of decision and regression records | what a record means — that is `AGENTS.md` |
| `docs/handoff/README.md` | LIVE | what a fresh agent reads, in order | the current state — that is `STATE.md` |
| `docs/handoff/STATE.md` | LIVE | where the project stands right now | the past — that is `WORKLOG.md` and `CLOSED.md` |
| `docs/kb/WORKLOG.md` | LIVE | what was tried, changed and closed, in order — append-only | current intent — that is `STATE.md` |
| `docs/kb/CLOSED.md` | EVIDENCE | what was tried and rejected — do not re-litigate | what is still open |
| `docs/kb/ASKS.md` | EVIDENCE | what was asked of the operator, and what they ruled | what the operator was never asked |
| `docs/kb/HYPOTHESES.md` | EVIDENCE | open hypotheses and their verdicts | settled conclusions |
| `docs/kb/PREREG.md` | EVIDENCE | frozen pre-registrations | hypotheses still open to change |
| `docs/kb/QUARANTINE.md` | EVIDENCE | figures pulled from circulation, with the reason | usable numbers |
| `docs/kb/TRANSIENTS.md` | LIVE | scratch files adopted into a permanent home | permanent files |
| `docs/kb/feed.md` | EVIDENCE | agent-to-agent posts and claims — append-only | the contract itself — that is `AGENTS.md` |
| `docs/decisions/` | EVIDENCE | `AD-NNN` decisions, with their recon and rationale | the record format — that is `references/records.md` |
| `docs/regressions/` | EVIDENCE | `RG-NNN` regression records | what a regression is |
| `docs/plans/` | PLAN | how X will be done, and the execution order | what is already done |
| `docs/audit/` | EVIDENCE | what was audited and what was found | what to do about it |
| `docs/archive/` | EVIDENCE | superseded material, kept for the trail | current truth |
| `TODO.md` | LIVE | what is left to do, and what was decided about each item | how a decision was reached |
| `references/core.md` | LIVE | the roles, surfaces, budgets and the `wake`/`ask`/`close` contract | the code catalogue — that is `references/lint-rules.md` |
| `references/records.md` | LIVE | decision and regression records: recon, amendment, immutability | which records exist — that is `docs/RECORDS.md` |
| `references/research.md` | LIVE | evidence classes, hypotheses, pre-registration, quarantined figures | the roster of hypotheses |
| `references/ops.md` | LIVE | the ops gates: ownership, links, dead code, bulk, secrets, layout | what each gate's code means |
| `references/agents.md` | LIVE | parallel agents: claims, worktrees, the feed, coordination | the CLI's surface list |
| `references/lint-rules.md` | LIVE | every lint code, what it means, and the fix for it | how the CLI is used |
| `references/v3.md` | LIVE | schema_version 3: `OB-*` objective and `PR-*` process records, codes OB001–OB009 / PR001–PR007 | the code catalogue — that is `references/lint-rules.md` |
| `references/blueprints.md` | LIVE | ready-made and custom knowledge bases | the genome's own shape |
| `references/kinds.md` | LIVE | declaring entity types with lifecycles and typed relations | the built-in kinds' meaning |
| `references/federation.md` | LIVE | cards, federation, cross-repo resolution and drift | single-repo operation |
| `references/surface.md` | LIVE | surfaces and the `[project]` declarations the lint reads | the modules themselves |
| `references/docs.md` | LIVE | the outward surface: README, docs pack, OSS docs | installer behaviour |
| `references/installer.md` | LIVE | the cross-platform installer suite | installer parity rules — that is `docs/installer-guard-parity.md` |
| `references/adoption.md` | LIVE | adopting the genome in an existing repo | a fresh repo |
| `references/workspace-lint.md` | LIVE | the workspace/fleet lint axis | single-repo checks |
| `references/typology.md` | LIVE | the 7 doc classes, the 8 archetype profiles, budgets, auto-archive, categorize, compile | the lint code list — that is `references/lint-rules.md` |
| `references/runtime.md` | LIVE | the wave-3 runtime surface: `guard` decisions + host adapters, `mcp`/`serve`/`hooks`, the Graphify wrapper and gap-fill extractors | single-shot lint usage — that is `RUNBOOK.md` |
| `scripts/releases.txt` | EVIDENCE | the release ledger: version, sha, date | how a release is cut — that is `docs/PUBLISHING.md` |
