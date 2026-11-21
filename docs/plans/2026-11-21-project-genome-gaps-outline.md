# The kernel's own tree and its copies — the execution outline

Dated-frozen: published **2026-11-21**. A plan that changes is a new plan (or declare it
in `genome.toml` `core.living_plans` and keep a 'Resume here' section).

**Supersedes:** nothing.

**Relationship to `2026-11-01-remaining-implementation-gaps-outline.md`:** that plan owns
the *estate* question — the fleet dispatch, the protocol codes (M017 / E019 / E020), the
stale-`dist` trap, the sdist decision. This one owns the *kernel's own tree* question — the
repo the fleet is dispatched from, the seven registered copies of it, and the branch of the
self-improvement loop that consumes it. They are siblings, not parent and child, and the
2026-11-01 outline **remains live**: its own completion criterion 1 reads
"`installs verify --against-shipped` exits 0", and measured on 2026-11-21 it exits **2**
with 81 rows behind and 58 unpushed. Its Tier 0 executed; its criterion 1 did not.

## Contents

| § | what it holds |
|---|---|
| [Why this outline exists](#why-this-outline-exists) | the twelve findings measured on 2026-11-20/21, and the one that caused the rest |
| [Mechanism](#mechanism) | why the tiers are ordered this way |
| [Tier 0](#tier-0--make-the-tree-tell-the-truth) | 3 unpushed commits, 12 dirty files, 7 releases that exist nowhere |
| [Tier 1](#tier-1--the-gate-must-afford-its-own-suite) | 476 s against a 300 s budget |
| [Tier 2](#tier-2--one-skillmd-in-the-tree-the-cli-is-built-from) | docs in one tree, code in the other |
| [Tier 3](#tier-3--the-guard-must-see-the-kernel) | the check that skips its own repo |
| [Tier 4](#tier-4--the-genome-curator-must-act-on-what-it-reads) | `remediate` never called; every run aimed at another repo |
| [Tier 5](#tier-5--the-architecture-round) | the `/context-pack-review` round this plan sequences |
| [Completion criteria](#completion-criteria) | six measurable lines |
| [Not this](#not-this) | what is deliberately excluded, and why |

**Owner:** `docs/plans/` (this document).
**Gate:** `python3 scripts/genome lint` returns 0 errors, and the fast suite is under 120 s.
**Register:** each step closes a row with `genome status <id> done --evidence`, not by
editing it out.
**Scope:** this repo (the kernel), the seven registered copies of it on this machine, and
the genome branch of the self-improvement loop that consumes it. It does not cover the
fleet's own 81 behind / 58 unpushed rows, which are a separate dispatch.

## Why this outline exists

Measured 2026-11-20 and 2026-11-21 on this machine. Nothing below is remembered, and no
figure is quoted from a registry that was not re-derived from the artefact it describes.

### The one that caused the rest

The kernel's own development tree is **invisible to the guard that was built to watch it.**

`genome installs verify --against-shipped` reported, on 2026-11-21:

```
genome: 81 behind, 0 unknown, 0 corrupted (shipped 2026.11.18-4)
BEHIND  skill  /home/ishanp/.agents/skills/project-genome   — 2026.11.05-23, shipped is 2026.11.18-4
BEHIND  skill  /home/ishanp/.codegpt/skills/project-genome  — 2026.11.05-23, shipped is 2026.11.18-4
BEHIND  skill  /home/ishanp/.zcode/skills/project-genome    — 2026.11.05-23, shipped is 2026.11.18-4
note: 58 row(s) hold a commit the remote does not
```

It names the three published copies. It does **not** name
`/home/ishanp/Documents/github/my-projects/project-genome` — absent from every verdict,
BEHIND and UNCOMMITTED alike, while that tree holds 12 modified files, 1,376 uncommitted
insertions and 3 commits the remote does not have.

The reason is one line. `_verify_against_shipped` applies the uncommitted-CLI check only to
`vendored` and `bin` rows (`src/16b_installs.py:147` and `:187`), and the kernel registers
its own tree as a **`skill`** row:

```json
{"kind": "skill", "path": "…/my-projects/project-genome", "version": "2026.11.05-15"}
```

So the check added on 2026-11-02 after
`docs/audit/2026-11-02-UNCOMMITTED-COPY-AUDIT.md` found 68 fleet rows whose write had
landed on disk but never in git — *"a guard that checks a write landed, and nothing that
checks it stayed landed, is a guard that certifies a regression-in-waiting as clean"* —
cannot see the repo it was written in. That audit fixed the fleet and exempted the kernel,
because a skill root is a checkout of the publisher rather than a vendored copy, and the
kernel is the one publisher that is not a checkout of itself.

### The twelve, as measured

| # | finding | measurement |
|---|---|---|
| 1 | 3 commits on `main` are not on `origin` | `git log origin/main..HEAD` → `a501148`, `fa6c159`, `ce3847e` |
| 2 | 12 files dirty, 1,376 insertions | `git status --porcelain`, `git diff --stat` |
| 3 | two whole modules untracked | `src/09c_remediation.py`, `src/18e_seed.py` |
| 4 | 7 releases exist only in the working tree | `releases.txt` at HEAD stops at `2026.11.05-24`; the tree carries `2026.11.11-1` … `2026.11.18-4`; `git log -S"2026.11.18-4"` finds no commit |
| 5 | 3 registered copies are 13 days behind | `2026.11.05-23` vs shipped `2026.11.18-4` (`.agents`, `.codegpt`, `.zcode`) |
| 6 | 3 registered copies do not exist | `.claude`, `.codex`, `.config/opencode` — `ls` → no such directory |
| 7 | the registry's version column is wrong on all 7 | claims `2026.11.05-15`/`-21`; measured `2026.11.05-23` and `2026.11.18-4` |
| 8 | `remediate` implemented, not documented | `src/` 9 mentions, `SKILL.md` 0 |
| 9 | `remediate` documented, not implemented | skill copy `SKILL.md` 4 mentions, its bundled CLI → `invalid choice: 'remediate'` |
| 10 | `seed` implemented, documented nowhere | `src/18e_seed.py` + `init --surface` + `seed --reviewed`; `SKILL.md` 0 mentions in **both** trees |
| 11 | the suite passes but costs 476 s against a 300 s gate | `70/70 cases ok`, `elapsed=476s`; `GENOME_APP_TIMEOUT` default 300, `src/09b_integrity.py:84`; `genome lint` exits 2 on both trees |
| 12 | the published docs are newer than the published code | skill copy `SKILL.md` 21,899 B (Nov 20) vs dev 17,049 B (Nov 4) — the mirror image of #8 |

#11's cause is in the same batch as the fix for #8–#10: the uncommitted 345 lines add 11
cases (8 `seed`, 3 `remediate`), each spawning `genome` as a subprocess, and that is what
carried the suite from under 300 s to 476 s. **The feature work and the gate breach are one
change.**

### The genome-curator findings, from its own executionary logs

Six subagent sessions declare `agentPreset: "genome-curator"`, recoverable from
`~/.dsh/sessions/--…-holon--/*/session.v4.jsonl.zstd`; 7 runs appear in
`~/.dsh/self-improve/diagnostics.jsonl`.

| # | finding | measurement |
|---|---|---|
| 13 | `genome remediate` is never called | **0 calls across all 6 sessions** (8–42 tool calls each) |
| 14 | every run is aimed at another repo | all 6 have `cwd = …/my-projects/holon`; the genome branch has never curated this one |
| 15 | analysis is produced and discarded | 3 of 7 runs `declined` after 22 / 11 / 3,313 characters |
| 16 | one run died at birth | `tool "undefined" must declare output { schema, render, presentationMeta? }`, 46 ms |
| 17 | the gate is close and the sample is tiny | 24 near-misses at 0.403–0.496 vs a 0.5 gate (margin 0.004–0.097); 7 of 1,070 router rows chose `genome` |

## Mechanism

Tier 0 first, and not for tidiness. Every later tier is verified against this tree — the
suite, the lint, the documentation, the published copy — and a tree whose releases exist
only in a working directory cannot be the baseline for any of them. Committing is not the
point; making the tree and the remote agree is, because that is what the three published
copies fetch from.

Tier 1 before Tier 2 because the plan uses `genome lint` as its own evidence, and until the
suite fits its budget that command exits 2 on a repo with no defects. The fix is a split,
not a larger `GENOME_APP_TIMEOUT`: raising the budget to fit the code is the same category
error as lowering the router's 0.5 gate to fit 7 samples.

Tier 2 before Tier 3 because the documentation has to have one home before a guard can be
asked to keep the homes in sync.

Tier 4 last among the code tiers because it changes what the curator *does*, and it should
land against a kernel whose own gate is green.

Tier 5 is the round this plan sequences, not a substitute for it.

## Tier 0 — make the tree tell the truth

- [ ] **0.1** Commit the 12-file batch as coherent commits, not one: `seed` (module +
      tests), `remediation` (module + tests), the `01_constants` / `02_config` /
      `09_lint_checks` / `13_init` / `14_core_commands` / `18_templates` / `19_main`
      wiring, and the `releases.txt` entries. *Evidence: `git log --oneline -6` names each
      change separately.*
- [ ] **0.2** Push `main` to `origin`. *Evidence: `git log origin/main..HEAD` is empty.*
- [ ] **0.3** Re-run `genome installs verify --against-shipped` and confirm the seven
      `releases.txt` versions resolve to commits. *Evidence: no `2026.11.11-*` …
      `2026.11.18-*` entry is unbacked.*
- [ ] **0.4** Publish, so the three published copies can reach `2026.11.18-4` by the
      mechanism `install.sh` already uses (`git fetch` + `reset --hard origin/$BRANCH`).
      *Evidence: `genome installs verify` no longer lists `.agents`, `.codegpt`, `.zcode`
      as BEHIND.*

**Tier gate:** `git status --porcelain` empty, `git log origin/main..HEAD` empty, and the
three published copies at the shipped version.

## Tier 1 — the gate must afford its own suite

- [ ] **1.1** Split `scripts/test_genome.py` into a fast core and a `--full` run. The
      split is by cost, not by topic: every case that spawns `genome` as a subprocess is a
      candidate for `--full`, and the fast core keeps the cases that exercise one function
      in-process. *Evidence: `--full` runs 70 cases; the default runs N < 70 and both
      report their own case counts.*
- [ ] **1.2** Point `[app] test` in `genome.toml` at the fast core, and add the full run
      to the release path beside `uv build`. *Evidence: `genome lint` exits 0 on this
      repo; the release instructions name both suites.*
- [ ] **1.3** Do **not** raise `GENOME_APP_TIMEOUT`. If 1.1 cannot bring the core under
      120 s, record why in the worklog and leave the gate red rather than widening it.
      *Evidence: `src/09b_integrity.py` still reads 300.*
- [ ] **1.4** Close the skill copy's E006: `references/core.md` documents zone-marker
      syntax with the literal marker, so the linter reads its own documentation as a real
      zone. Show the syntax in a form the parser does not claim (an indented or escaped
      example), or teach the zone check to skip fenced blocks. *Evidence:
      `genome lint --only core --code E006` returns 0.*

**Tier gate:** fast core < 120 s, full suite 70/70, `genome lint` exit 0 on both trees.

## Tier 2 — one SKILL.md, in the tree the CLI is built from

- [ ] **2.1** Move the newer content into the dev repo's `SKILL.md`: the skill copy is at
      21,899 B (Nov 20), the dev repo at 17,049 B (Nov 4), and the difference is 4
      `remediate` mentions and 3 `surface` mentions. The dev repo's file is the one that
      ships. *Evidence: `diff` is empty after the move.*
- [ ] **2.2** Document `seed` — `init --surface`, `seed --reviewed`, the `[project]`
      declaration, and the legacy-repo silence that lets 64 live repositories upgrade
      without going red. It is implemented and documented nowhere. *Evidence:
      `grep -c seed SKILL.md` > 0.*
- [ ] **2.3** Reconcile the command map: every command in the table exists in `src/`, and
      every command in `src/` appears in the table. *Evidence: a script that extracts both
      lists and diffs them, kept in `scripts/` beside `check_suite_counts.py`.*
- [ ] **2.4** Republish, so the copy an agent actually reads documents a CLI that has the
      commands. *Evidence: `~/.agents/skills/project-genome/scripts/genome remediate
      --help` exits 0.*

**Tier gate:** `SKILL.md` and `src/` name the same command set, and the published copy can
run every command its own documentation names.

## Tier 3 — the guard must see the kernel

> **This tier sits under Q1, open since 2026-11-01 and 20 days old at the time of
> writing** (`genome q list`). Q1 asks how the uncommitted-copy class is owned: keep
> vendoring and schedule the check, record each repo's ownership intent in the manifest
> note, or migrate the vendored copies to PATH installs. 3.1 below is a *narrow* instance
> of that question — the kernel's own tree, which is neither vendored nor a checkout of
> anything — and it must not be read as a ruling on the 73-row fleet question. If Q1 is
> answered while this plan runs, 3.1 takes the answer's shape rather than this one.

- [ ] **3.1** Decide the registration question: either register the dev tree as a new
      `kind` (`dev`), or extend `_uncommitted_cli` to `skill` rows. Prefer the new kind —
      a skill root genuinely is a checkout of the publisher, and the exemption is correct
      for it; what is wrong is that the publisher's own tree is wearing that kind.
      *Evidence: the chosen row appears in `installs.json` under its own kind.*
- [ ] **3.2** Apply the uncommitted and unpushed checks to that kind, so a dirty kernel
      is reported. *Evidence: with the tree deliberately dirtied, `genome installs verify
      --against-shipped` prints its path; with it clean, it does not.*
- [ ] **3.3** Remove the 3 phantom rows (`.claude`, `.codex`, `.config/opencode`) whose
      paths do not exist. *Evidence: `installs verify` reports no row whose path is
      absent.*
- [ ] **3.4** Fix the version column at registration: it records `2026.11.05-15` for a
      tree at `2026.11.18-4`. A claim that is never re-measured is the F2 error from the
      2026-11-02 audit, recurring in the same file it was fixed in. *Evidence: registry
      version equals measured version for all 7 rows.*

**Tier gate:** a deliberately dirtied kernel is reported by the check, and no registered
path is absent.

## Tier 4 — the genome-curator must act on what it reads

- [ ] **4.1** Add `genome_remediate` to the genome tool set (`createGenomeTools`), so a
      curator that has found a finding can read the class that finding permits. Today it
      can `ask`, `check`, `rec` and `log`, and never once consulted the remediation table
      in 6 runs. *Evidence: a run whose transcript contains a `genome_remediate` call.*
- [ ] **4.2** Decide how a run targets a repo. All 6 runs inherited `cwd` from the host
      session, so the branch has never curated this one. A one-shot dispatch at a named
      root is a config or argument change, not a service change. *Evidence: a run whose
      `session` record names the target root.*
- [ ] **4.3** Stop discarding finished analysis. 3 of 7 runs produced 22 / 11 / 3,313
      characters and then `declined`; the text exists in the transcript and reaches
      nothing. Either the decline keeps the analysis in the worklog, or the prompt stops
      asking for analysis the write path will not accept. *Evidence: a declined run whose
      worklog carries its reasoning.*
- [ ] **4.4** Fix the birth failure: `tool "undefined" must declare output { schema,
      render, presentationMeta? }`, 46 ms, 2026-11-18. *Evidence: no `child` row carries
      `ms < 1000`.*
- [ ] **4.5** Leave the 0.5 gate alone for now. Re-measure at ~15 landed genome rounds —
      the 4-sample genome-only lane produced 1 write and 2 declines, which is not a
      basis. *Evidence: a dated note in `docs/kb/WORKLOG.md` recording the sample size the
      next decision waits for.*

**Tier gate:** one genome-curator run calls `genome_remediate` and targets a named root.

## Tier 5 — the architecture round

- [ ] **5.1** Open `research/audits/context-pack-2026-11-21-project-genome/` and build the
      pack with the subject as the **dev repo at a clean commit**. *Evidence:
      `PACK-AS-SENT.md` exists and `python3 $CPS/pack_drift_gate.py` is not in DRIFT.*
- [ ] **5.2** Pack sections: `state` = `AGENTS.md`; `law` = `genome.toml` + the laws the
      checks enforce; `evidence` = `installs verify` output, the suite timing, and the lint
      verdicts above; `delta` = the Tier 0 batch; `ask` = the open architectural questions
      (module boundaries, the seed/init overlap, the guard's row taxonomy).
- [ ] **5.3** Verify every finding before adopting it: does the cited key exist, is the
      population the one the claim assumes, is the basis right, does the arithmetic
      recompute. *Evidence: `VERIFICATION.md` with a verdict per finding.*
- [ ] **5.4** File the verified findings as records or amendments through `rec recon` →
      `rec new`, and put the rest in this plan's successor. *Evidence: `docs/decisions/`
      has the new rows and `rec list` shows them.*

**Tier gate:** a reply that audits this repo (subject-term hits on both sides, not a
wrong-subject verdict), and every adopted finding traced to an artefact.

## Completion criteria

1. `git status --porcelain` is empty and `git log origin/main..HEAD` is empty.
2. `python3 scripts/genome lint` exits 0 on this repo, and the fast suite is under 120 s.
3. `SKILL.md` and `src/` name the same command set, verified by a script in `scripts/`.
4. A deliberately dirtied kernel is reported by `genome installs verify --against-shipped`.
5. One genome-curator transcript contains a `genome_remediate` call aimed at a named root.
6. The round's `VERIFICATION.md` gives every finding a verdict, and no finding is adopted
   without an artefact behind it.

## Not this

- **The fleet's 81 behind / 58 unpushed rows.** Real, and a separate dispatch; this plan
  covers the kernel and its own copies only.
- **Raising `GENOME_APP_TIMEOUT`, `core.gate` or the router's 0.5 threshold.** Each would
  make a number fit the code rather than the code fit the number.
- **A second `SKILL.md` for the published copy.** One document, one tree, published
  outward; the mirror-image divergence is the defect, not the destination.
- **Rewriting the curator's prompt until it stops declining.** 4.3 changes what a decline
  *keeps*; whether a given turn should decline is a judgement the next tier measures.
- **Splitting `remediate` out of `src/` or merging `seed` into `core`.** Both are live
  questions for Tier 5 to answer with evidence; deciding them here would pre-empt the
  round this plan exists to sequence.