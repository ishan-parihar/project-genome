# The KB protocol's spent code number, and the guard that cannot fire — the completion outline

Dated-frozen: published **2026-11-22**. A plan that changes is a new plan (or declare it
in `genome.toml` `core.living_plans` and keep a 'Resume here' section).

**Supersedes:** nothing.

**Closes out** `2026-11-21-project-genome-gaps-outline.md` and
`2026-11-21-installer-parity-outline.md`, both executed. Their checkbox counts still read
25 and 15 open because they are dated-frozen snapshots and the outcomes live in their
execution records — that is the format, not a backlog.

**Continues** `2026-11-01-remaining-implementation-gaps-outline.md`, which is still live
and whose criteria 1 and 2 are unmet. This document takes criterion 2; criterion 1 is the
operator's and is excluded below.

## Contents

| § | what it holds |
|---|---|
| [Why this outline exists](#why-this-outline-exists) | the three measurements that found work left |
| [Tier 0](#tier-0--the-guard-that-cannot-fire) | `check_command_map.py` is not in any gate |
| [Tier 1](#tier-1--the-code-number-the-protocol-reserved-is-spent) | E019 was minted for something else |
| [Tier 2](#tier-2--tadopt-and-the-transients-register) | the prerequisite both gates read from |
| [Tier 3](#tier-3--mint-the-three-gates-under-their-real-numbers) | M017, E020, E021 |
| [Completion criteria](#completion-criteria) | four measurable lines |
| [Not this](#not-this) | what is deliberately excluded |

**Owner:** `docs/plans/` (this document).
**Gate:** `python3 scripts/genome lint` returns 0 errors, and `[core] gate` runs
`check_command_map.py`.
**Scope:** this repository. It does not cover the estate's 78 behind / 58 unpushed rows,
which is `genome q` Q1 and the 2026-11-01 plan's criterion 1.

## Why this outline exists

Three measurements, all taken 2026-11-22 after the previous two plans were executed.

### 1. A guard with no caller

`scripts/check_command_map.py` compares the command map in `SKILL.md` against the
`add("…")` registrations in `src/19_main.py`. It reports:

```
check_command_map: 53 registered, 53 documented, 0 phantom, 0 undocumented
```

It is **not in `[core] gate`, and not in `[core] lint`**. Nothing runs it. It was written
on 2026-11-21 to stop the exact defect it caught that day — `remediate` and `seed` shipped
while the map named them nowhere — and it cannot fire. The next command added to
`src/19_main.py` reopens the hole silently.

This is the same shape as every finding this week: a guard exists, and the wiring that
would make it bite does not.

### 2. The code number the protocol reserved is spent

The 2026-11-01 plan reserves three lint codes for the KB-management protocol. Its Tier 1
says the gates are `M017`, `E019`, `E020`, "renumbered once and correctly."

Measured against the shipped frontier:

| code | reserved for | actual state |
|---|---|---|
| `M017` | mint-time admission | **free** — zero M-codes exist in `src/` |
| `E019` | lint-time detection of an unregistered dated plan/audit | **SPENT** — `references/lint-rules.md:26` gives E019 to "a tombstone in `docs/plans/` or `docs/audit/` points at an archived file that does not exist", emitted at `src/09_lint_checks.py:108` |
| `E020` | the third gate | **free** |

So one of the three reserved numbers was consumed by unrelated work after the plan was
written, and the plan still reads as if it were available. Whoever picks up `PQ-2` will
mint E019 a second time with a different meaning, and the repo will carry two checks under
one code — the precise failure the numbering addendum exists to prevent.

The free flat codes are `E020` and up (`E007`, `E011`, `E012` are gaps this repo does not
reuse).

### 3. The prerequisite is still missing

`PQ-2` is open and says so:

> The KB-management protocol is unimplemented. Three gates unfired… All three codes read
> from that store, so `tadopt` + the transients register must land before any of them.

Measured: `genome --help` has **no `tadopt`**, and `grep -rl transients src/` returns
nothing. All three gates read a store that does not exist. Landing any of them first
produces a gate that fires on data nothing can write — the failure `PQ-2`'s own note
records: "landing E019 unaided turns 9 dated files red (4 plans, 5 audits) with no CLI to
adopt them."

## Tier 0 — the guard that cannot fire

- [ ] **0.1** Add `python3 scripts/check_command_map.py` to `[core] gate` in `genome.toml`,
      after `build.py --check` and before the `genome lint` invocation — a map check is a
      source-consistency check and belongs with the other source checks, not after the lint
      that already costs the most. *Evidence: the gate string contains the script name, and
      `genome lint` still returns 0 errors.*
- [ ] **0.2** Add it to `[core] lint` as well, so a plain `genome lint` names a drifted map
      rather than waiting for `close`. *Evidence: removing a command row from `SKILL.md`
      makes `genome lint` exit non-zero naming the undocumented command.*
- [ ] **0.3** Prove the wiring by mutation, not by reading it: delete one command row,
      confirm both the gate and `lint` go red, restore. *Evidence: the two commands and
      their exit codes, recorded in the commit message.*

**Tier gate:** a deleted command row turns `genome lint` red. Until that is measured, the
tier is not done.

## Tier 1 — the code number the protocol reserved is spent

- [ ] **1.1** Re-derive the free codes from the shipped script rather than from the plan,
      and write the result into the 2026-11-01 plan's Tier 1 as a dated correction: the
      protocol's gates are **M017, E020, E021**. Do not edit the reserved numbers in place
      — a dated-frozen plan is a snapshot, and the correction is the record.
      *Evidence: `references/lint-rules.md` lists E001–E019 with E019's real meaning, and
      no M-code row exists.*
- [ ] **1.2** Record the collision where the next reader will hit it: a note in
      `references/lint-rules.md` beside the E019 row saying the number was reserved for the
      KB protocol's unregistered-plan check and was spent on the tombstone check instead,
      so the protocol uses E020/E021. *Evidence: the note exists and names both meanings.*
- [ ] **1.3** Add a guard that a code number is never minted twice with two meanings. The
      cheapest honest form: `check_command_map.py`'s sibling — a check that every code
      literal in `src/*.py` has exactly one row in `references/lint-rules.md` and that no
      row describes two checks. *Evidence: introducing a duplicate code literal turns it
      red.*

**Tier gate:** the protocol's three numbers are the ones actually free, and a second
meaning for one code is caught.

## Tier 2 — `tadopt` and the transients register

- [ ] **2.1** Add the transients register: the store the three gates read. Decide its shape
      from what the gates need to ask — which dated plans and audits exist, which are
      adopted, which are transient — and write the shape down before the code.
      *Evidence: the store exists, and `genome lint` reads it without a schema error.*
- [ ] **2.2** Add `genome tadopt <path>`, which marks a dated file adopted so the
      unregistered-file gate stops naming it. It is the CLI half of the store: a register
      with no writer is a register that goes stale, which is the defect the whole module
      exists to prevent. *Evidence: adopting a dated file removes it from the gate's
      output, and the adoption is recorded with a date and an evidence token.*
- [ ] **2.3** Back-fill the dated files the note predicts — 4 plans and 5 audits measured
      2026-11-02 — or record why each stays unadopted. *Evidence: the count of unadopted
      dated files is 0, or each exception is named.*

**Tier gate:** `tadopt` exists, the register is written by it, and the gate can read both.

## Tier 3 — mint the three gates under their real numbers

- [ ] **3.1** `M017` — mint-time admission. The first M-code in the repo, so it also opens
      the M namespace and must say so in `references/lint-rules.md`.
      *Evidence: `grep -rhoP '\bM\d{3}\b' src/*.py` returns M017 and its row exists.*
- [ ] **3.2** `E020` — lint-time detection of an unregistered dated plan or audit, reading
      the register from Tier 2. *Evidence: a dated file absent from the register is named,
      and `tadopt` clears it.*
- [ ] **3.3** `E021` — the third gate, whatever Tier 2's shape makes it.
      *Evidence: a case in `scripts/test_genome.py` per code, and a row in
      `references/lint-rules.md` per code.*
- [ ] **3.4** Each code ships with a case in the same commit. A code with no case is a code
      nobody can prove fires. *Evidence: three new cases, and `python3
      scripts/test_genome.py` still reports 70+3 of 70+3.*

**Tier gate:** all three codes emitted, each with a case and a row, and `PQ-2` closed with
`genome status PQ-2 done --evidence`.

## Completion criteria

1. Deleting a command row from `SKILL.md` turns `genome lint` red, naming the command.
2. `references/lint-rules.md` carries E019's real meaning and a note reserving E020/E021
   for the KB protocol, and a duplicate code literal turns a check red.
3. `genome tadopt <path>` exists, writes the transients register, and clears a dated file
   from the unregistered-file gate.
4. `M017`, `E020`, `E021` each ship with a case and a row, and `PQ-2` is closed with
   evidence.

## Not this

- **The estate's 78 behind / 58 unpushed rows, and `genome q` Q1.** That is the
  vendored-copy convention's cost, it is the operator's ruling, and the 2026-11-01 plan's
  criterion 1. An agent closing it would be answering a question with 73 owners.
- **`mutation_check.py` and its siblings being ungated.** Deliberate: the harness runs in
  its own throwaway worktree and takes minutes per mutation. It is a release-time check,
  not a per-`close` one. Recorded here so its absence from the gate is a decision rather
  than an oversight.
- **W010's three no-TOC warnings.** `genome ask` still finds the sections, so the warning
  is advisory by its own text. `SKILL.md` would read better with a table of contents, and
  that is a documentation task with no defect behind it.
- **A second context-pack round.** The last round's verdict on Q2 no longer applies to the
  current code; the measurement that replaced it is in
  `research/audits/context-pack-2026-11-21-project-genome/MID-EDIT.md`. Another round would
  audit a different system than the one it reviewed.