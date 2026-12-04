# The 2026-12-04 remaining gaps after the 2026-12-02 wave — outline

Dated-frozen: drafted **2026-12-04**. The 2026-12-02 context-engine and directory
upgrade plan (`docs/plans/2026-12-02-context-engine-and-directory-upgrade-plan.md`)
landed in full: its six waves are closed and its whole verification chain is green
today (79/79 kernel, 10/10 wheel, 8/8 modes, 27/27 mutations, `genome lint` 0 errors,
`build --check`, `check_suite_counts` 14 claims / 7 surfaces, `check_code_frontier`
95 emitted / 96 documented, `check_ps1` ok). So this outline is not a continuation of
that plan; it is the recursive audit of what the wave left.

**What this is not:** a redeclaration of the closed plan. Every finding below was
re-measured against the live tree today — the ones that turned out already closed
are listed under `Findings that did not survive measurement`, because a reader of the
audit trail deserves to see them named as false.

## Contents

| § | what it holds |
|---|---|
| [Method](#method) | what was measured and how, so every number below can be re-derived |
| [Findings that did not survive measurement](#findings-that-did-not-survive-measurement) | five audit items that are now closed, named so nobody re-opens them |
| [Gap A — a stale `dist/` fails `test_package` with a byte comparison](#gap-a--a-stale-dist-fails-test_package-with-a-byte-comparison) | the gate has no artefact-age guard, so a green-coded run reads red for no reason |
| [Gap B — `wake --compact` was never shipped](#gap-b--wake---compact-was-never-shipped) | the plan names the flag; the kernel has no such flag |
| [Gap C — three docs are over `toc_lines` with no table of contents](#gap-c--three-docs-are-over-toc_lines-with-no-table-of-contents) | W010 ×3, the only lint warnings the repo carries |
| [Gap D — the plan's own baseline numbers are stale and nothing checks them](#gap-d--the-plans-own-baseline-numbers-are-stale-and-nothing-checks-them) | the counts gate does not cover `docs/plans/` |
| [Gap E — the registry's fleet verdict is honest but unusable](#gap-e--the-registrys-fleet-verdict-is-honest-but-unusable) | 60 BEHIND / 51 UNPUSHED with no ownership column, and a docstring citing numbers this machine no longer has |
| [Gap F — `relocate` cannot act on the move that happened](#gap-f--relocate-cannot-act-on-the-move-that-happened) | the rows exist at their new path; the registered one still says the old one |
| [Execution order](#execution-order) | the sequence, with the reason each step precedes the next |
| [Completion criteria](#completion-criteria) | six measurable lines |
| [Not this](#not-this) | what is deliberately excluded |

## Method

Read-only measurement, then a red team of the closed plan's own claims. Every number
below came from one of these, all re-run on this checkout today:

- the whole verification chain from `SKILL.md` § verification, in order, after the last
  code edit — not sampled;
- `genome lint`, `genome doctor --strict`, `genome installs verify --against-shipped`,
  `genome installs relocate --dry-run`, `genome wake` (byte count and wall clock);
- `grep` for each named flag or symbol across `src/`, `scripts/genome`,
  `scripts/test_genome.py` and `evals/`, to separate "shipped" from "named in a plan";
- line counts on the three docs `W010` names, plus the check that emits it.

Dated-frozen means the numbers are as of this file's date; rederive them rather than
trusting this paragraph.

## Findings that did not survive measurement

Five of the original audit's sixteen items turned out already closed in the landed
commit. They are recorded here because an outline that only lists open work gives a
reader no way to tell work done from work never checked.

| item | the claim | what the measurement shows |
|---|---|---|
| `wake --json` prints 31 lines then a JSON line | a JSON consumer cannot parse it | **CLOSED.** `cmd_wake` returns `_wake_json(cfg)` before any text is printed (src/11_wake.py:28); one document, exit 0, `json.loads` succeeds |
| the JSON `head` field carries STATE bullets | JSON `head` was the prose, not the sha | **CLOSED.** the bullets live under `state_head` (src/11_wake.py:76); `head` stays the git sha |
| `_worklog_gained` is called twice, and reads a variable out of scope on the numbered form | one dead assignment, then an `UnboundLocalError` | **CLOSED.** single call (src/12_close.py:203) plus a dir-form branch that binds its own `d` (src/12_close.py:126) |
| the W013 close gate has no kernel test | a red gate nothing exercises | **CLOSED.** `close` on an unapplied ruling exits 2 naming both `W013` and the `genome q apply <QID> --applied` fix, asserted in `scripts/test_genome.py` |
| `mutation_check.py` / `test_package.py` both exceed their time budget | 27 mutations inside a 10-case suite that takes 476 s | **CLOSED for `test_package.py`** (10/10, the mutation sweep excised by behaviour, scripts/test_package.py:692-788); **`test_package_modes.py`'s blueprint trim is already in** — one representative blueprint in both modes, all five in one (scripts/test_package_modes.py:134-159), 8/8 |

A sixth — "80 `UNCOMMITTED` rows across the fleet" — was never a defect: the registry
reports each copy's real git state, and a ` M scripts/genome` row is the operator's to
decide, not a bug to fix. It stays red on purpose.

## Gap A — a stale `dist/` fails `test_package` with a byte comparison

**`scripts/test_package.py:830` (the `main()` that runs the suite) — no sibling of the
guard the modes suite has.**

**What this is.** Measured 2026-12-03 and again 2026-12-04: after a source edit,
`test_package.py` failed two cases with `bytes differ: vendored a85d0956bce5 vs
packaged 14d76db5da32` and `expected '2026.12.04-4' in 'genome 2026.12.02-83'`. Neither
message names the cause: `dist/` still held the wheel and sdist built before the edit,
so the suites were measuring the build's state, not the code's.
`test_package_modes.py:32-47` (`fresh_dist_or_die`) already refuses that situation by
name — "stale dist/: … are older than scripts/genome. Run `uv build` first" — and
`test_package.py` has no equivalent.

**Problem.** A red gate nobody's change caused is the gate everyone learns to re-run
until it goes green. The two cryptic failures cost a full 8-minute run twice, and the
second time the operator had to re-derive the cause from a byte comparison. It is also
asymmetric for no reason: the two suites that install the same artefacts guard it two
different ways.

**Fix.** Call the same age check at the top of `scripts/test_package.py`'s `main()`
(one import from `test_package_modes`, or lift `fresh_dist_or_die` into a shared helper
both import — single owner, no second implementation). Assert the message names the
fix: `run uv build first`. Add one kernel case that plants a stale artefact, runs
`test_package.py <case>`, and asserts exit 2 with the named reason — the regression
this pins is "the suite failed silently cryptically", and only a red gate proves it.

**If we skip it.** Every source change risks one wasted 8-minute run, and the failure
reads as a byte-parity regression rather than an artefact age. The one developer who
trusts the gate less calls `uv build` from habit and never learns the suite is honest.

## Gap B — `wake --compact` was never shipped

**`scripts/genome` (built from `src/19_main.py:60-62`) — the wake subparser registers
`--json`, `--write` and `--full`, and nothing else.**

**What this is.** The plan's W3-1 exact design says: "Add `--json` and `--compact`
(TOON-like dense key=value) support to `wake`." `--json` shipped. `grep -r compact
src/ scripts/genome` finds one hit, and it is `src/01_constants.py:230`'s docstring
about `--json`'s document shape — no flag, no branch, no test.

**Problem.** This is the one finding that was mis-recorded as closed: the audit logged
item 13 done on the strength of the `wake_lines` / `wake_bytes` cap, which is a
different design point in the same bullet. So the tree carries a doc claim
(`SKILL.md:221` lists the JSON commands, the plan names `--compact`) against a kernel
that has no such flag. `wake` measures 2,719 bytes / 0.51 s today — inside the plan's
4,096-byte and 1.5 s KPIs — so the text form is not the problem; the missing dense form
is.

**Fix.** Either ship it or unname it, and this outline recommends **shipping it**,
because the cost is one function: reuse `_wake_json(cfg)`'s already-computed values
(git identity, doctor findings, cached app verdict) and print `key=value` pairs
space-separated per logical line instead of a JSON object. Register the flag on the
wake parser, one kernel case (`wake --compact` exit 0, output contains `head=`, no
`{`), one line in `SKILL.md`'s command map, and re-run `check_command_map.py` /
`check_suite_counts.py` if either surface's count changes. Nothing else in the plan's
W3-1 depends on it.

**If we skip it.** The tree stays self-inconsistent: a plan gates a flag that does not
exist, and the next recursive audit will re-open the same item — which is exactly how
this item survived the last one twice.

## Gap C — three docs are over `toc_lines` with no table of contents

**`SKILL.md` (405 lines), `docs/handoff/STATE.md` (436), `docs/kb/WORKLOG.md` (755) —
all three over `core.toc_lines = 300` with zero `](#` links.**

**What this is.** `genome lint`'s only warnings today are `W010` ×3 plus `W014` (an
open ask). The check (src/09_lint_checks.py:185-190, built at scripts/genome:1994-1999)
requires a heading named `contents` / `table of contents` / `toc` OR at least one
`](#…)` anchor link, on any `listed_docs(cfg)` file over the budget. All three files
have neither. They reach `listed_docs` through the ownership map (`docs/INDEX.md`) and
its pointer tables.

**Problem.** Three navigable entry surfaces — the skill a harness loads, the doc a
resuming agent reads, the session diary the whole project's evidence lives in — have no
table of contents. `genome ask` finds sections, but a reader opening the file, or a
harness reading it whole into context, gets 400–750 undifferentiated lines. The plan's
W3-1/W3-2 retrieval work assumed these files are navigable; they are not.

**Fix.** Add a `## Contents` section of anchor links to each, hand-written (a TOC that
is itself generated invites the E104 drift problem the plan fixed elsewhere; a static
one is a lie the moment a heading changes, which is the honest tradeoff — W010 is a
nudge, not a gate). Prefer linking the real headings each file has. Then confirm
`genome lint` reports 0 warnings and `W010` is gone, and that `docs_lint`'s own
14-count gate stays green. For `WORKLOG.md` this is also the prerequisite for any
future split: a split without a TOC trades one 755-line file for five 150-line ones
and no index.

**If we skip it.** The repo carries 4 warnings it will never close, so a future
`genome lint` warning means nothing — the classic death of a check nobody clears. A
harness keeps paying full-file line counts on `SKILL.md`'s 405 lines every load.

## Gap D — the plan's own baseline numbers are stale and nothing checks them

**`docs/plans/2026-12-02-context-engine-and-directory-upgrade-plan.md:16,17,22,36,54,140,263,274`.**

**What this is.** The plan's §1.1 scorecard correctly records what was true on
2026-12-02: `55 registered, 55 documented`, `84 emitted, 84 documented`,
`73/73 cases ok`. The post-wave measurements are 58/58, 95/96, 79/79. The plan is
dated-frozen, so its baseline is supposed to stay as it was — the problem is that
`scripts/check_suite_counts.py`'s `SURFACES` (scripts/check_suite_counts.py:57-63)
covers `AGENTS.md`, `README.md`, `SKILL.md`, `docs/PUBLISHING.md`, `docs/RUNBOOK.md`,
`docs/ARCHITECTURE.md` and `docs/kb/WORKLOG.md` — **not `docs/plans/`**. So the gate
that exists to stop count drift cannot see the repo's densest source of numbers.

**Problem.** A dated plan is a faithful record only while readers know it is dated. The
same shape already drifted once in README.md, which is why `check_suite_counts.py` was
extended to seven surfaces — this plan's §1.1 is the eighth place with a count claim and
the check grew teeth for the other seven without noticing. And the numbers appear a
dozen times, so even a manual reconciliation has no single owner.

**Fix.** Single-owner reconciliation, cheapest first: (1) mark §1.1 as a dated snapshot
rather than a live scorecard — one sentence at the top of the table is the whole fix,
and it is what the file's own `Dated-frozen` line already claims; (2) extend
`check_suite_counts.py` to treat `docs/plans/*.md` as a measured surface, but with the
dated-snapshot exemption `research/` already has: a plan file that declares itself
dated-frozen in prose is exempt, a claim in a non-frozen doc is drift. The exemption is
the whole difficulty — an unconditional plans scan would report the 11 historical plans
as drifted forever.

**If we skip it.** The repo keeps 11 dated plans carrying live-looking counts, and its
own "single-source derived facts" wave (W1-1) is contradicted by its own scorecard
table. The next audit re-derives all of them by hand.

## Gap E — the registry's fleet verdict is honest but unusable

**`genome installs verify --against-shipped`: 62 `UNCOMMITTED`, 60 `BEHIND`,
51 `UNPUSHED`, 3 `MISSING`, exit 2.**

**What this is.** The registry is telling the truth, and the truth is unactionable.
`BEHIND` rows are copies at 2026.11.x while this repo is at 2026.12.04 — every one of
those rows is "run `genome upgrade` here", and nothing about a row tells the operator
whether that repo's copy is owned, vendored, or a fork with its own stamp. Open ask
`Q1` (docs/kb/ASKS.md, open since 2026-11-01) is exactly this question: keep vendoring
and schedule the check, record ownership intent per row, or migrate to PATH installs.
It has sat unanswered for 33 days while the estate's answer changed — the 2026-12-02
wave landed and the copies did not follow.

**Problem.** `W014` (asks Q1 open 33 days) is a warning the repo carries, and the
second git-commit-scoped warning (`W013`, a ruling logged but unapplied) now has a
close-time gate that refuses an iteration on it. `W014` has no such enforcement. So the
one operator question that blocks the fleet-conservancy decision can sit for a month
without blocking anything, and its answer is a prerequisite for Gap F's remediation.

**Fix.** Three parts, in order: (1) make `wake`'s health block name the open ask count
again — it already prints `doctor N finding(s) · lint E error(s), W warning(s)`, so a
`W014` already reaches wake's warning count; the gap is that nothing in `close`'s
checklist mentions it, which is Gate 1 of `W013`'s shape and a five-line addition to
`src/12_close.py`; (2) the operator ruling is Q1's, not the code's — record the answer
in `docs/kb/ASKS.md` and apply it to whichever doc owns the convention; (3) once ruled,
the `BEHIND` list is actionable: `genome upgrade --apply` per row, or a registry note
per row recording intent. Do not pre-build the note column before the ruling — it would
be speculative machinery for an undecided question.

**If we skip it.** The fleet's kernel keeps drifting by a month per wave, the question
that would stop it stays open, and the repo's own `close` refuses on one stale ruling
class but not the other.

## Gap F — `relocate` cannot act on the move that happened

**`src/16b_installs.py:1073-1087` (`_relocate`) against the registry at
`~/.config/genome/installs.json`.**

**What this is.** `genome installs relocate --dry-run` reports `0 to re-point, 0 to
forget, 70 unchanged`. The docstring it carries says "of 90 registered rows, 20 sit
under a `/home/ishanp/Documents/github/my-projects/` prefix that no longer exists, so
`verify --against-shipped` reports 55 MISSING … 32 of those rows … still exist." All
three numbers are wrong now: the registry holds 70 rows, all 70 registered paths
**exist**, and verify reports 3 MISSING, not 55. So `relocate`'s motivation is a
regression test's fixture, not this machine. The two rows it would have re-pointed do
exist at their old path — `my-projects/holon` and `my-projects` — but both are shells
now: the real holon is at `/home/ishanp/Documents/github/agentic-systems/holon`
(2026.11.05-15, while this repo ships 2026.12.04) and `/home/ishanp/holon`. The one
row with a genuinely wrong path is the `skill` row for `/home/ishanp/.config/opencode/skills`:
the skills root itself carries no `scripts/genome`, the genome skill lives at
`~/.config/opencode/skills/project-genome/` and is registered separately at
2026.12.04-2 — so the root row is reported MISSING while a live copy sits inside it.

**Problem.** Three readings collide and only one is true. The measured truth: the 3
MISSING rows are (1) a vendored copy whose registered path is a stub that the real
checkout elsewhere does not cover, (2) a `kb` row pointing at a directory with no
`genome.toml` and no `scripts/genome`, (3) a skills root whose only genome copy is one
level deeper. The `_script_of` / `_version_of` pair handles every one of those shapes
deliberately (`none` for a KB with no CLI, `missing` for a gone path —
scripts/genome:5729-5747), so each row is individually correct; the aggregate is not.
A `skill` row pointing at a directory whose one live child is separately registered is
a row that can never be current and can never be fixed by `relocate`.

**Fix.** Operator-side and one small kernel change: (a) the `skill` row for
`~/.config/opencode/skills` should be re-registered to the actual copy or unregistered
in favour of the per-skill row — `genome installs register skill ~/.config/opencode/skills/project-genome`
is the registry's own named fix and the row already exists, so this is `unregister` +
dedup; (b) `my-projects/holon` should point at the checkout that exists
(`…/agentic-systems/holon`), one `unregister` + `register` pair; (c) the `_relocate`
docstring must stop citing numbers this machine does not have — replace the paragraph
with the measured facts above and date it, or delete the numbers entirely, because a
docstring's job is to explain the mechanism, not to assert fleet facts that decay. No
new code path: every one of these is the registry's existing command surface.

**If we skip it.** `installs verify` keeps reporting 3 MISSING the operator cannot act
on, one row (vendored `my-projects/holon`) can never be current, and the next
`relocate` reader is told about 20 rows and 55 misses that are not there. This is the
smallest gap here, but it is the one that trains the operator to ignore the registry.

## Execution order

1. **Gap A** (`test_package`'s stale-`dist` guard) — cheap, and it makes every later
   step's full-suite run trustworthy. Nothing else depends on tests that can be red for
   a non-reason.
2. **Gap C** (the three TOCs) — closes all 3 of the repo's 4 warnings, after which
   `genome lint`'s verdict means something again, and Gate 5 in the chain below is
   unambiguous.
3. **Gap B** (`wake --compact`) — the last plan-claimed feature with no kernel; ship or
   unname. Independent of A and C, so it can move earlier if the operator prefers.
4. **Gap D** (the plan's counts) — one sentence plus the dated-exemption in
   `check_suite_counts.py`; do it after C so the exemption's own doc case (a real TOC
   edit landing) is not changing the same file as the check that reads it.
5. **Gap E/F** — the operator's ruling on Q1 first (it is a question, not a task), then
   the registry rows and the `_relocate` docstring. Last because the ruling changes what
   Gap F's remediation even means.

## Completion criteria

1. `python3 scripts/test_package.py` with a stale `dist/` exits 2 naming
   `uv build first`, and a fresh `uv build` makes it 10/10.
2. `genome lint` reports **0 errors, 1 warning** (`W014` — the operator's Q1) after Gap
   C; Gate 5 of the chain is green with W010 gone.
3. `genome wake --compact` exists in the command map, exits 0, and prints `key=value`
   with no `{`; or the plan's W3-1 line is visibly struck, not silently dropped.
4. `docs/plans/2026-12-02-…md` §1.1 carries a dated-snapshot line, and
   `check_suite_counts.py` still passes 14/7 — the plans exemption changes no live count.
5. `genome installs verify --against-shipped` reports ≤ 2 MISSING and every MISSING
   line names a row the operator has decided about; `_relocate`'s docstring cites only
   numbers re-derived on this machine.
6. The whole chain runs green after the last edit: `build.py --check`,
   `check_command_map.py` 58/58, `check_docs_lint.py` 11/11,
   `check_suite_counts.py` 14/7, `check_code_frontier.py` 95/96, `check_ps1.py`,
   `test_genome.py` 79/79, `mutation_check.py` 27/27, `test_package.py` 10/10,
   `test_package_modes.py` 8/8, `genome lint`, `genome doctor --strict`.

## Not this

- **The `UNCOMMITTED` / `UNPUSHED` fleet rows** — 62 and 51. Each is a fact about
  another repo's git state, and a ` M scripts/genome` row is the owner's decision, not
  a defect to auto-fix. Q1 is where the estate decides how they are handled.
- **Vendoring vs PATH installs** — the 2026-11-21 installer-parity plan already settled
  the protocol; Q1 re-opens only the registry's reporting, nothing in the installer.
- **A stress test beyond 40 workers** — `forty_workers_close_concurrently`
  (scripts/test_genome.py:393) is the W4-2 gate; more workers buys wall clock, not
  coverage.
- **The `dist/` staleness guard's exact form** — a shared helper vs an import is a
  style call for the executor, provided there is one owner and no duplicate second
  implementation.
## Status — executed 2026-12-04 (VERSION 2026.12.04-6)

| gap | state |
|---|---|
| A — `test_package` stale-`dist` guard | **DONE** — `main()` calls `test_package_modes.fresh_dist_or_die`, exit 2 naming `uv build first` |
| B — `wake --compact` | **DONE** — shipped, not unnamed: `_wake_compact` off the shared `_wake_doc`, case `wake_compact_is_dense_key_value` |
| C — three TOCs | **DONE** — `genome lint` 0 errors, 1 warning (W014 only) |
| D — plan counts | **DONE** — §1.1 marked dated-snapshot; `check_suite_counts.py` now scans `docs/plans/*.md` (GENOME_PLANS_DIR-overridable) and exempts files declaring dated-frozen/dated-snapshot; case `counts_gate_reads_plan_surfaces_with_a_dated_exemption` |
| E — fleet verdict / Q1 | **OPEN — operator's** — `close` now names open asks every run; the ruling is Q1's |
| F — `relocate` | **DONE** — docstring re-dated; the 3 MISSING rows resolved in the registry (holon re-pointed to `agentic-systems/holon`, the `my-projects` and opencode-skills-root rows unregistered), pioneer-qf's launcher reads its version via `--version` (`_version_by_asking`), and `installs verify` recalibrated to all-68-clean |

Full ledger and pillar matrix: `docs/audit/2026-12-04-post-wave-audit.md`.
Second sitting same day (VERSION 2026.12.04-7): D and F closed as tabled above;
suite 83/83, `check_suite_counts` 14 claims / 11 surfaces.
