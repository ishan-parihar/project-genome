# CONTEXT PACK — context-pack-2026-11-21-project-genome

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`. A finding that rests on a figure
  must name its anchor and keep the figure's evidence class (`[LIVE]`, `[CERT]`, `[IN-SAMPLE]`,
  `[PRIOR]`, `[UNCONFIRMED]`). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
  nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
  judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.


# SECTION A-DELTA

# FILE: research/audits/context-pack-2026-11-21-project-genome/DELTA.md (lines 1,105)

# A-DELTA — what changed on 2026-11-21, and what measurement corrected

This is the execution record of the plan `docs/plans/2026-11-21-project-genome-gaps-outline.md`,
reproduced verbatim. It is the delta because it is what the reviewer is auditing: a change
that landed today, on a tree that had not been committed in nine days.

## Execution record — 2026-11-21

Executed the same day it was written. Three tiers closed, three findings corrected by
measurement. Corrections are recorded here rather than by editing the tiers, because a
plan that changes is a new plan; what a tier *claimed* and what measurement *found* are
both part of the record.

### Tier 1 — closed, by a different mechanism than the tier named

The tier said split the suite into a fast core and a `--full` run. Measurement said
parallelize instead:

| run | wall | cases |
|---|---|---|
| sequential (`xargs -P1`) | 624 s | 70 |
| `-P 8` | 207 s | 70 |
| the runner's own `--jobs` (default `min(8, cpu_count)`) | **178 s** | **70** |

Splitting would have removed cases from the gate — the one thing a gate exists to keep.
Parallelizing keeps all 70 under the 300 s budget, so `[app] test` is unchanged and
`GENOME_APP_TIMEOUT` stays at 300 (1.3 satisfied by not touching it).

The independence was already designed in: every case builds its own throwaway repo under
its own `tempfile.TemporaryDirectory()` and repoints `HOME`, `GENOME_INSTALLS`,
`GENOME_CARDS` and `GENOME_SKILL` at it. The runner was simply not using it. The parallel
path forks one child per case rather than threading, because `os.environ` is per-process
and several cases repoint `HOME`.

**1.4 (E006) did not reproduce in this tree.** `genome lint --only core --code E006`
returns clean. E006 was an artefact of the stale skill copy, which carried a
`genome:zone NAME sha=…` example in its prose; this tree's example uses a non-hex
placeholder the scanner cannot mistake for a zone. The unification removed it.

**A caution found the hard way:** the first parallel run under `genome lint` reported
67/70, failing `installs_registry`, `declared_local_patch` and `unledgered_version_is_lenient`.
All three pass alone and 70/70 passes clean. The failures were **contention from my own
concurrent build and registry writes**, not the change. A suite that runs the machine's
own parallelism is sensitive to what else is running on it; run it on an idle tree.

### Tier 2 — closed

`SKILL.md` now documents `seed`, `init --surface`, `remediate`, `outline`, `outline-check`
and the three estate commands. The newer text (law 8, the authorship paragraph, the
remediation-classes section) came from the published copy and now lives in the tree the
CLI is built from.

`scripts/check_command_map.py` compares the map against `add("…")` in `src/19_main.py` and
fails on **both** directions. First run: 26 undocumented — a parser bug, since the table
escapes a literal pipe as `\|` and splitting on every `|` cut those cells in half. Fixed;
second run named 5 genuine gaps. Now **53 registered, 53 documented, 0 phantom**.

### Tier 3 — closed

`KINDS` and `WATCHED_KINDS` replace the hardcoded tuples in `src/16b_installs.py`. `dev`
is a new kind: the repository genome is developed in, as distinct from `skill` (a
checkout of the publisher) and `vendored` (a copy inside another repo). The kernel is now
registered as `dev`, so the uncommitted and unpushed checks apply to it.

The version column was wrong on all 7 rows (claimed `2026.11.05-15`/`-21`, measured
`2026.11.18-4`). Re-registering through the symlinked path fixed it: `_version_of` reads
through the link to the one real file.

### Correction — Tier 0's premise about `remediate` was wrong

The tier opened with "`genome remediate` is never called — 0 calls across all 6 sessions."
That was a **false negative**: I counted the tool name `genome_remediate`, which does not
exist. The path is `genome_check` with `plan: true`, which runs
`genome remediate --json --agent-only` internally (`lib/genome-tools.js`).

Re-measured across all **14** genome-curator sessions (six had been created since the
tier was written):

```
genome_check calls:        14   plan:true: 14   (100%, not 0%)
genome_archive calls:       0
```

And the plan's own answer, verbatim from a session:

```
7 finding(s) across 1 class(es).
Class key: A = archive the document; nothing is deleted, so it is reversible
PROPOSE ONLY — 5 (do NOT act: the action asserts something no artefact backs):
  [X] W014 asks Q1: open for 13 days — re-ask the operator or withdraw it
```

**Every finding was class X.** There was nothing an agent may act on, so zero archives is
the correct behaviour and not a gap. Tier 4.1 ("add genome_remediate") and 4.3 ("stop
discarding analysis") were both built on that false premise and are **void**.

### Still open, and why

- **4.2 named-root dispatch.** Real. All 14 sessions inherited `cwd` from the host.
- **4.4 the 46 ms birth failure.** Real. One `child` row: `tool "undefined" must declare
  output { schema, render, presentationMeta? }`.
- **4.5 leave the 0.5 gate alone.** Real, and now better supported: the estate's findings
  are uniformly X-class, so the branch has nothing to act on until the *findings* change,
  not the threshold.
- **Tier 5** is the corpus this execution prepared.

# SECTION B-STATE

# FILE: AGENTS.md (lines 1,161)

# AGENTS.md — the entry contract

Orientation, the gate, and **which document owns which question**.
Start every session with `genome wake`; find an answer with `genome ask "<question>"`;
end every iteration with `genome close`.

## What this project is

**project-genome is the skill that runs every other project in the portfolio.** It ships
two things from one source: a stdlib CLI (`scripts/genome`, built by `scripts/build.py`
from `src/NN_*.py`) and the Claude Code skill bundle (`SKILL.md` + `references/`).
Every repo under `~/Documents/github/my-projects` that carries a `genome.toml` either
runs a vendored copy of that CLI or installs it; this repo is where they all get it
from. **Editing `src/` here is editing the kernel the whole fleet lints against** — a
change lands as far as every repo's next `genome lint`.

Two front doors, deliberately different:

| surface | for | owns |
|---|---|---|
| `README.md` | a human deciding whether to install | what it is, install commands, the features |
| `SKILL.md` | the harness that loads the skill | the trigger description — when to reach for this skill |
| this file | an agent working **in this repo** | the kernel's own architecture, its rules, and which of its docs answers what |

The rules that apply to every adopting project live in `references/core.md`; they are
written there because this repo obeys them too, not because this repo is special.

## Architecture

One file, built from parts. `scripts/build.py` concatenates `src/NN_*.py` in name order
(blueprints embedded as one generated part just before the main part) into a single
plain stdlib script. The build is byte-stable: the same `src/` always produces the same
`scripts/genome`, which is why a vendored copy and a PyPI install are the same bytes and
why `scripts/releases.txt` can compare checksums.

```
src/NN_*.py           27 source modules, the only place the CLI is edited
scripts/build.py      the concatenator; --check exits 1 when scripts/genome is stale
scripts/genome        the built artifact (6,749 lines) — generated, never hand-edited
scripts/releases.txt  VERSION -> sha256, the release ledger `genome upgrade` compares
references/*.md       10 manuals: the rules, the modules, the lint codes, blueprints
blueprints/*.toml     5 ready-made KB shapes, embedded into the build
evals/                16 graded scenarios + the grader; how the skill is tested end to end
project_genome/       the thin package wrapper: `python -m project_genome`, the console
                      script, and the runpy shim that keeps __file__ honest
install.sh / .ps1     the two installers (same chain: uv tool, pipx, pip, then
                      --skill: one canonical copy at ~/.agents/skills + a link per
                      harness root + a .skill-lock.json entry)
docs/PUBLISHING.md    the PyPI release path (the operator's credential, the operator's step)
```

**The one rule that shapes everything:** the CLI is *one file* with *zero dependencies*.
That is what makes it copy-one-file installable, vendorable into a repo, and identical
wherever it runs. Any change that needs an import breaks the property, so `src/` is
stdlib-only and the wrapper executes the file through `runpy` rather than importing it.

**Six modules, on by configuration:** `core` (roles, routing, register, handoff), `records`
(decisions and regressions), `research` (evidence classes, hypotheses, pre-registration),
`ops` (ownership map, budgets), `agents` (parallel-agent claims and feed), `outline` (a
derived structural zone gated against drift). A small app needs `core`; the rest scale up.

## Gate

```
python3 scripts/test_genome.py     # 70/70 suites: the CLI, against a scratch copy
```

The `[core] gate` here is `pytest -q`, but **`pytest` has nothing to collect** — the
tests are the self-check scripts, and the one that gates a release is
`scripts/test_package.py`, which installs the actual wheel and asserts byte parity with
the vendored `scripts/genome`.

| suite | what it proves | last measured |
|---|---|---|
| `scripts/test_genome.py` | 70/70 cases: the CLI against a scratch copy, never your project | 2026-11-21 |
| `scripts/test_package.py` | 10/10: the wheel installs, the console script and `-m` both run, byte parity, the installed-mode cases read no live machine state, and the sdist ships the files its own suites need | 2026-11-05 |
| `scripts/test_package_modes.py` | 8/8: the sdist path, the whole command surface in installed mode, the exit codes a CI job chains on, and the Python floor | 2026-11-05 |
| `scripts/check_docs_lint.py` | 11/11: the docs gate — a failing check fails the gate, `--staged` reports on the commit, `--json` stdout is one document | 2026-11-05 |
| `scripts/check_suite_counts.py` | the counts in this table are derived from the code, not typed by hand — a stale `n/n` fails the gate | 2026-11-05 |
| `scripts/check_ps1.py` | the Windows installer's structure balances and its guards match `install.sh` | 2026-11-05 |

**One suite is deliberately NOT in the gate**: `scripts/mutation_check.py` reverts each fix
to its pre-fix commit and asserts the covering test FAILS, so every fix is known to have a
test that can catch it. It needs a throwaway git worktree and takes about 90 seconds, which
is too slow and too side-effecting for a gate that runs before every push. Run it on demand
after changing a check or a fix:

```
python3 scripts/mutation_check.py    # 27/27 mutations caught; exit 0
```

It runs in its own worktree and proves the live checkout came through untouched.

## Routing table — which document answers what

| question | answer lives in |
|---|---|
| what is this / how to build / the rules (for agents) | this file |
| what is this, how do I install and run it (for readers) | `README.md` |
| when should a harness load this skill | `SKILL.md` |
| how the pieces fit together (the architecture) | this file § Architecture |
| where does the project stand right now | `docs/handoff/STATE.md` |
| what does a fresh agent read, in order | `docs/handoff/README.md` |
| what is left to do, and what was decided about each item | `TODO.md` |
| what did we ask the operator, and what did they rule | `docs/kb/ASKS.md` |
| how will we do X (plans) | `docs/plans/` — the live execution order is `docs/plans/2026-11-01-remaining-implementation-gaps-outline.md` |
| what was audited, what was found | `docs/audit/` |
| what was tried and rejected — do not re-litigate | `docs/kb/CLOSED.md` |
| exact commands, environment traps | `docs/RUNBOOK.md` |
| what happened, session by session | `docs/kb/WORKLOG.md` |
| superseded history | `docs/archive/` |
| why X is the way it is (decisions) / what bit us (regressions) | `docs/RECORDS.md` |
| **the rules themselves** (every module, every lint code) | `references/core.md` and its siblings |
| **the lint code list**, and which are free to mint | `references/lint-rules.md` |
| **the PyPI release path** | `docs/PUBLISHING.md` |
| **the eval suite and its grader** | `evals/evals.json`, `evals/grade.py` |

## The four loci — where a kernel fix must land

A defect found in a launch's copy is not fixed where it was found. The four loci
are named by the meta-directory's own audit (`SURFACE-AREA-AUTOPSY`, 2026-10-22, in the
meta-root's `docs/audit/`, not this repo's) and re-measured here on 2026-10-30:

| locus | path | what it is |
|---|---|---|
| 1 | this repo's `src/` | the only place the kernel is edited |
| 2 | `~/.agents/skills/project-genome/` | the installed skill; its `src/` is **byte-identical** to this repo's (`diff -rq`, 2026-10-30), so it is a deploy target, not a second source |
| 3 | each venture's `scripts/genome` | **77 vendored CLI files across the fleet**, at three versions (measured 2026-10-30: 75 at `2026.10.27-13`, 1 at `2026.10.22-17`, 1 at `2026.10.21-2`) |
| 4 | `~/.local/bin/genome` | this machine's own install, on PATH |

A kernel change is not done until it is built, released, and the fleet that needs it is
upgraded. `genome upgrade --apply` is the dispatch; the vendored-copy guard refuses to
reset a `scripts/genome` that carries uncommitted local work (the guard was added to
both installers after a reset discarded a working-tree copy in operant).

## Rules

1. One owner per question; amend the owner, never add a second.
2. Every document has a mutability class; append-only files only gain lines.
3. Nothing is deleted: superseded → `genome archive --reason`.
4. Terminal states name their evidence; numbers cite the artefact they came from.
5. Operator feedback amends its owner doc or record in the same session (`genome q rule ... --applied`).
6. **Never hand-edit `scripts/genome` or `references/`'s generated zones.** `scripts/genome`
   is built from `src/`; run `python3 scripts/build.py`. `dist/` is generated too.
7. **The CLI stays one stdlib-only file.** No imports, no dependencies. A change that
   breaks copy-one-file installability breaks the property the whole design rests on.
8. **A new lint code takes the next free flat number, never a gap.** The live
   catalogue, derived from the shipped script on 2026-11-05 (`grep -rhoE` over `src/`):
   **16 E-codes and 10 W-codes** — E001-E006, E008-E010, E013-E019 (max **E019**; free
   **E020/E021**) and W000, W006-W014. The gaps — **E007, E011, E012** and
   **W001-W005** — are deliberately not reused, because older fleet copies may carry them
   with meanings a new code cannot derive. (The 2026-10-28 audit's "44 E-codes and 21
   W-codes" counts every code the module can emit, including ones assembled at runtime and
   doc tables alone; the 16/10 here is what the source literally names.) This is the rule
   the KB-protocol addendum was written to enforce
   (`docs/plans/2026-10-28-KB-GATE-NUMBERING-ADDENDUM.md`).
9. **Worklog entries are committed.** A logged-but-uncommitted entry is invisible to
   every session that reads from the entry contract.
10. **`logged ≠ adopted`.** A `genome q rule` without `--applied` leaves its informant
    silently logged-only, so an unapplied ruling is indistinguishable from an
    unimplemented one until someone reads the queue. The applied path is the check.

# SECTION C-ASK

# FILE: research/audits/context-pack-2026-11-21-project-genome/ASK.md (lines 1,64)

# C-ASK — the decisions that are open, and who owns them

Four questions. Three are the reviewer's to answer; one is the operator's and is recorded
here so the reviewer can see it exists rather than re-litigating it.

## Q1 — Is the unification sound, or did it trade seven small divergences for one large coupling?

**Owner: the reviewer.**

The claim under test: a symlink makes divergence structurally impossible. Seven entry
points now resolve to one inode, so no two of them can be at different versions.

What the pack does *not* contain, and the reviewer should say so if it matters: any
measurement of what an agent harness sees when the single real directory is mid-edit, on a
branch, or has a dirty working tree. The unification was verified at rest, not under
mutation.

## Q2 — Does the `dev` kind close the hole or relocate it?

**Owner: the reviewer.**

The hole: `installs verify` exempted `skill` rows from the uncommitted-CLI check, on the
sound argument that a checkout of the publisher is not a vendored copy. The kernel was
registered as `skill`. So the check written on 2026-11-02 to catch exactly this — a write
that landed on disk and never in git — could not run on the tree it was written in.

The fix: a `dev` kind, watched by the check.

What the reviewer should test: whether any *other* kind, present or future, is still
exempt while still able to hold uncommitted work. `E-MEASURED` lists all seven registry
rows with their kinds.

## Q3 — Which of the pack's own numbers do not hold?

**Owner: the reviewer.**

Every figure is re-derivable by `measure_round.py`, which ships in this directory. The
reviewer should read the script rather than run it, and check at least two figures against
their producers.

One figure is worth particular attention, because the script's **first version got it
wrong**: the inode count. It reported `2` by comparing the directory six skill roots link
to against the file `~/.local/bin/genome` links to. The corrected script compares the CLI
file each path resolves to and reports `1`. That is a real example of the failure mode this
question is asking about, committed by the author of the round.

## Q4 — What does this design structurally not see?

**Owner: the reviewer.**

One repository is now the source of truth for every harness on the machine. Name one class
of problem that this makes *harder* to notice than it was when the copies were
independent. "Nothing" is a legitimate answer and would itself be a finding.

## Not open — the operator's, recorded for context

`genome q list` carries **Q1, open since 2026-11-01**: how the uncommitted-copy class is
owned across the wider estate — keep vendoring and schedule the check, record ownership
intent per repo, or migrate the vendored copies to PATH installs.

That question is about **78 BEHIND and 58 UNPUSHED** rows across the estate. It is not
what this round asks. The `dev` kind decided only the kernel's own row, and the plan says
so explicitly: it must not be read as a ruling on the 73-row fleet question. The reviewer
should treat it as context, not as an open item.

# SECTION D-LAW

# FILE: SKILL.md (lines 94,152)

## The laws (what the checks enforce, and why)

1. **One owner per question.** A second document answering the same thing will drift from the first. So amend
   the owner; never add a sibling. ops: every doc in an owner location is listed in the ownership map.
2. **Every document has a mutability class**, because readers need to know whether a doc can be trusted
   unchanged:

   | Class | Roles |
   |---|---|
   | current-snapshot | state |
   | current | contract, entry, runbook |
   | living plan | phase rows move; it has a "Resume here" section |
   | dated-frozen | audits, pre-registrations |
   | append-only | worklog, ledger, feed, quarantine |
   | rows-update-verdicts-append | register, hypotheses, asks |
   | amendable law or immutable law | records |
   | generated | zones, which are never hand-edited |

   Do not read a human/agent/generated authorship trichotomy into this table:
   genome declares none, and the only human gate (`human_only`) binds entity
   states, not documents. Before asserting that a person must author a doc, or
   that one is stale because a machine wrote it, grep the source, README and
   validation rules for the vocabulary you are relying on and answer from the
   declaration's own words. Then resolve the two questions that assumption was
   standing in for, from the tree: who actually wrote this file, and what
   schedules the writer that should produce it. A documented writer skill with
   no cron, timer or unit invoking it is inert, and the gap to file is the
   missing trigger rather than the document's contents. Why: an authorship rule
   imported from outside the system raises a constraint no declared class
   supports, so the fix it implies — have a human rewrite it — never reaches
   what actually holds the document, and the inert writer is missed entirely
   because the hypothesis already named an author.

3. **Nothing is deleted.** `genome archive <path> --reason`, or `--section "<heading>"` for one stale part of a
   living plan. History stays findable, and live docs stay small.
4. **Every verdict names its evidence, and every figure its class.** A terminal row without an evidence path is
   unfalsifiable. A figure without `[CERT]` / `[OUT-OF-SAMPLE]` / `[IN-SAMPLE]`… invites being read as an
   expectation. Docs cite the artefact path rather than retyping the number.
5. **Feedback reaches its owner the same session.** `genome q rule Qn "<ruling>" --applied <owner path>`. A
   ruling with no applied path is a warning on every lint, because unapplied feedback is how the same mistake
   comes back.
6. **Prior art before a new record.** `genome rec recon <keywords>` shows the records and owner sections that
   already cover the topic. `rec new` refuses without a fresh recon token and an `--orthogonal` reason. Most
   lessons belong as an amendment to an existing owner.
7. **Cheap to read.** Entry surfaces carry byte budgets. Big docs are reached by section through `ask`, never
   read whole. History moves out of state into the worklog and archive. Every file an agent opens costs context
   and can mislead it.
8. **A recorded decision is citable; an articulated rule is enforceable — the record is not enough.** When the
   operator asks that every architectural decision be documented so it can be retrieved later as its own
   justification, mint each one as a record (`rec recon <kw>` then `rec new ad "<statement>"`) instead of
   hand-writing pages, and then put the discriminating test onto the surface the classifier reads at the moment
   it chooses — the schema property's description, each select option's description, the validator's message.
   Run `rec recon` again before each further `rec new` in the same batch, because the token authorises the record
   it was taken for, and confirm the record file exists at the path its id implies (`ls docs/decisions/AD-00N*`)
   rather than trusting the command's output. Why: a record read afterwards justifies a choice, it does not stop
   the next row being filed in the wrong class, so a corpus of well-formed records can sit beside a
   classification that keeps drifting — the operator's complaint about divergence is about the moment of
   classification, not about the archive.


# SECTION E-MEASURED

# FILE: research/audits/context-pack-2026-11-21-project-genome/E-MEASURED.md (lines 1,43)

# E-MEASURED — the figures this round packs, and how each is re-derived

Generated 2026-11-21 21:09 IST by `measure_round.py --fast` in this directory. Every line names the
command that produced it. `--fast` skips `genome installs verify`, which walks the whole
estate (~2 min); the full run's figures are quoted separately below.

The script's own source is packed as section **H-MEASURE** — a figure whose producer is
not in the pack is a claim, not a measurement.

| figure | value | how it is produced |
|---|---|---|
| distinct inodes across all entry points | `1` | CLI file per path: a directory target -> <target>/scripts/genome, a file target -> itself; os.stat(...).st_ino, over 7 paths |
| inode 614509052 held by 7 path(s) | `.agents/skills/project-genome, .zcode/skills/project-genome, .codegpt/skills/project-genome, .claude/skills/project-genome, .codex/skills/project-genome, .config/opencode/skills/project-genome, .local/bin/genome` | same file |
| VERSION: src/ vs scripts/genome | `2026.11.21-2` | grep '^VERSION' in src/01_constants.py and scripts/genome |
| build.py on a same-version change | `exit 1` | python3 scripts/build.py in a copy with VERSION forced back |
|   refusal message | `refusing: <VERSION> was released as <64-hex sha256> (see H-MEASURE)` | its first line |
|   artifact unchanged after refusal | `YES` | md5(scripts/genome) before vs after the refused build |
| command map | `check_command_map: 53 registered, 53 documented, 0 phantom, 0 undocumented` | python3 scripts/check_command_map.py |
| registry rows naming project-genome | `7` | /home/ishanp/.config/genome/installs.json |
|   row kind=skill project-genome | `claimed 2026.11.21-1 / measured 2026.11.21-2` | installs.json vs the file on disk |
|   row kind=skill project-genome | `claimed 2026.11.21-1 / measured 2026.11.21-2` | installs.json vs the file on disk |
|   row kind=skill project-genome | `claimed 2026.11.21-1 / measured 2026.11.21-2` | installs.json vs the file on disk |
|   row kind=skill project-genome | `claimed 2026.11.21-1 / measured 2026.11.21-2` | installs.json vs the file on disk |
|   row kind=skill project-genome | `claimed 2026.11.21-1 / measured 2026.11.21-2` | installs.json vs the file on disk |
|   row kind=skill project-genome | `claimed 2026.11.21-1 / measured 2026.11.21-2` | installs.json vs the file on disk |
|   row kind=dev project-genome | `claimed 2026.11.21-1 / measured 2026.11.21-2` | installs.json vs the file on disk |

## The load-bearing figure

**One inode, seven paths.** Six harness skill roots and the executable on `PATH` are the
same file, so they cannot be at different versions. The script counts distinct `st_ino`
over the CLI file each path resolves to.

The first version of the script printed `2`: it compared the *directory* six roots link to
against the *file* `~/.local/bin/genome` links to. Wrong in the direction that would have
made the central claim look false. The corrected rule is in the table above and in H-MEASURE.

## Estate-wide, full run only (`--fast` omits this)

`genome installs verify --against-shipped`: **78 BEHIND**, **58 UNPUSHED**, **0 rows
naming project-genome**. The zero is the point — before the unification it named three
published copies as BEHIND. Re-derive by running the script without `--fast`.


# SECTION F-ANALYSIS

# FILE: research/audits/context-pack-2026-11-21-project-genome/MECHANISM.md (lines 1,114)

# F-ANALYSIS — the mechanism, verbatim from the tree

Three artefacts under review, quoted from the working tree at the commit this round

was built from, so the reviewer reads what runs rather than a description of it.

Extracted by `measure_round.py`-adjacent slicing at build time, not hand-copied, so

the quoted bytes cannot drift from the tree.


## F1 — the kind taxonomy and what each kind permits (`src/16b_installs.py`)

```python
KINDS = ("skill", "bin", "vendored", "kb", "dev")

# Kinds whose WORKING TREE this registry watches for uncommitted and unpushed work.
# `dev` is in, because uncommitted work is not a defect there — it is the normal state
# of a tree being developed in, and the point is that it is REPORTED rather than invisible.
#
# `skill` is in TOO, and that is a correction. It was out, on the invariant that
# "install.sh owns its bytes and resets it from origin". The same change that gave the
# kernel a `dev` row also made `install.sh` leave a linked canonical destination alone —
# so for any symlinked skill root that invariant is now FALSE, and the exemption was
# covering rows that hold exactly the uncommitted work this check exists to report.
#
# Measured 2026-11-21, after the unification: a `skill` row whose tree held a modified
# file was registered and `installs verify --against-shipped` printed nothing. The
# kernel escaped only because it ALSO carries a `dev` row. Verified again as a
# `/tmp/sk-root` experiment before this change.
#
# A kind added later lands here or it lands in a red test; the alternative is a new
# kind defaulting to exempt, which is the silent-forew class this whole module exists
# to prevent.
WATCHED_KINDS = ("skill", "bin", "vendored", "dev")
```

## F2 — the check that reads the kind, and the comment that decides who may act

```python
    uncommitted = []
    for r in rows:
        if r.get("kind") not in WATCHED_KINDS:
            continue    # a skills root is a checkout of the publisher, not a working tree
        p = Path(r["path"])
        found = _uncommitted_cli(p)
        if found:
```

## F3 — the guard that now refuses before it writes (`scripts/build.py`)

```python

ver = re.search(r'^VERSION = "([^"]+)"', built, re.M).group(1)
sha = hashlib.sha256(built.encode()).hexdigest()
rel = root / "scripts" / "releases.txt"
lines = rel.read_text().splitlines() if rel.exists() else []
prior = next((ln.split()[1] for ln in lines if ln.startswith(ver + " ") and len(ln.split()) >= 2), None)
if prior and prior != sha:
    sys.exit(f"refusing: {ver} was released as {prior} and this build is {sha}.\n"
             "A released version's checksum must not change: the fleet's vendored copies are compared\n"
             "against it by sha, and a new checksum makes every one of them look hand-patched.\n"
             "Bump VERSION in src/01_constants.py instead.")
out.write_text(built)
out.chmod(0o755)
if os.environ.get("GENOME_NO_LEDGER") != "1":
    # GENOME_NO_LEDGER=1 marks a TRANSIENT build: the artifact is built and used, but the
    # ledger must not learn its checksum, because a test build's row is a trust record for
    # bytes nobody released. Measured pollution: the live ledger carried 2026.11.05-5/-6
    # rows from harness runs that bumped VERSION on the way to a real release, and a
    # poisoned ledger is worse than an empty one — `installs verify` compares copies
    # against exactly these rows.
    lines = [ln for ln in lines if not ln.startswith(ver + " ")]
    rel.write_text("\n".join(lines + [f"{ver} {sha}"]) + "\n")
```

## F4 — install.sh: the link branch that must precede the clone branch

```bash

if [ -L "$CANON_DEST" ]; then
    # A LINK AT THE CANONICAL DESTINATION IS A DELIBERATE UNIFICATION, NOT A BROKEN
    # INSTALL. It points at the repository this machine develops, and that repository
    # is the source of truth — so a link is reported and left alone.
    #
    # This branch MUST come before the `-d .git` test below, because `-d` FOLLOWS
    # LINKS: with a linked canonical root the old ordering could not tell a link from
    # a clone, and the fetch/reset --hard then ran against the DEVELOPER'S OWN WORKING
    # TREE — the one place uncommitted work lives, and a reset there destroys it. The
    # only guard in that path checked `scripts/genome` alone, so every other uncommitted
    # file was unprotected.
    #
    # Measured 2026-11-21: six consumer roots linked at the dev repo. The branch this
    # replaces ("is a symlink, not a clone — replacing it with a real copy") would have
    # deleted the unification and re-cloned a second divergent copy on the next run,
    # which is the exact failure the unification exists to end.
    info "skill: $CANON_DEST -> $(readlink -f "$CANON_DEST") — a link, left alone"
    info "  update it by updating that repository: git -C $(readlink -f "$CANON_DEST") pull"
  elif [ -d "$CANON_DEST/.git" ]; then
    if [ -e "$CANON_DEST/scripts/genome" ] && ! git -C "$CANON_DEST" diff --quiet -- scripts/genome 2>/dev/null; then
      warn "$CANON_DEST has its own uncommitted scripts/genome — not resetting it"
      warn "  inspect it with: git -C $CANON_DEST diff -- scripts/genome"
      warn "  upgrade that copy with: genome installs upgrade --apply (from inside $CANON_DEST)"
    elif git -C "$CANON_DEST" fetch origin "$BRANCH" --quiet && git -C "$CANON_DEST" reset --hard "origin/$BRANCH" --quiet; then
      info "updated skill: $CANON_DEST"
    else
      warn "could not update $CANON_DEST — is another process holding it?"
    fi
  elif git clone --depth 1 --branch "$BRANCH" "$REPO" "$CANON_DEST" --quiet 2>/dev/null; then
    info "installed skill: $CANON_DEST"
  else
    warn "could not clone the skill into $CANON_DEST"
  fi
```

# SECTION G-LENSES

# FILE: research/audits/context-pack-2026-11-21-project-genome/LENSES.md (lines 1,51)

# G-LENSES — the instruments this round must satisfy

Each lens is a required output shape. A reply that does not answer one has not answered
the round; a lens answered "not in evidence" has been answered correctly.

## L1 — The inode test

State whether the unification achieves its stated goal, and name the evidence you used.

- **Sound** only if you can point at a line in `E-MEASURED` and the line in
  `measure_round.py` that would produce it, and they agree.
- **Unsound** if the figure is wrong, or if the mechanism does not actually prevent the
  divergence it claims to prevent.
- **Not in evidence** if the pack lacks what you would need — and then say what is missing.

The claim is one inode across seven paths. The script reports `1`.

## L2 — The exemption test

`WATCHED_KINDS` is the list of kinds whose working tree the registry watches. `KINDS` is
every kind. The difference is the set of rows that are exempt.

Name every exempt kind and say, for each, whether a row of that kind can hold uncommitted
work. If the answer is "no, because of X" then X is the thing that must stay true — say
whether the pack shows X holding.

## L3 — The refusal-ordering test

A guard that fires after the write reports a refusal the tree has already ignored. Find
every guard in the pack that has this shape, not only the one that was fixed.

`F3` quotes `scripts/build.py`. `F4` quotes `install.sh`. Both are guards about writes.
Read them for ordering, not for intent.

## L4 — The mutation test

The unification was verified at rest. The pack contains no measurement of the tree under
edit.

Describe one mutation of the real directory that would make the unified setup misbehave,
and say what an agent harness would see. Do not propose a fix unless the mutation is real;
"it would break" is not an answer, "it would break in this specific way, and here is the
line that lets it" is.

## L5 — The blind-spot test

One class of problem the design makes harder to notice than before. Not a defect in the
implementation — a structural consequence.

If your answer is that there is none, say so and name the property of the design that
rules the class out. That is a stronger answer than a manufactured finding.

# SECTION H-MEASURE

# FILE: research/audits/context-pack-2026-11-21-project-genome/measure_round.py (lines 1,146)

#!/usr/bin/env python3
"""Re-derive every figure this round packs, from the live machine.

The round's subject is a unification: seven entry points that used to be seven
independent copies now resolve to one inode. A reviewer with no session history can
only check a number against an artefact, so each figure below is printed with the
command that produced it and nothing is quoted from memory.

Run from anywhere:  python3 measure_round.py [--fast]
  --fast  skip `genome installs verify`, which walks the whole estate (~2 min)

Every line is `figure <tab> value <tab> how`, so the markdown emitter and a reader
can agree on what was measured.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HOME = Path(os.path.expanduser("~"))
DEV = HOME / "Documents/github/my-projects/project-genome"
CONSUMERS = [
    ".agents/skills/project-genome",
    ".zcode/skills/project-genome",
    ".codegpt/skills/project-genome",
    ".claude/skills/project-genome",
    ".codex/skills/project-genome",
    ".config/opencode/skills/project-genome",
    ".local/bin/genome",
]
REGISTRY = HOME / ".config/genome/installs.json"


def sh(*cmd: str, cwd: Path | None = None, timeout: int = 300) -> str:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    return r.stdout + r.stderr


def version_of(path: Path) -> str:
    m = re.search(r'^VERSION = "([^"]+)"', path.read_text(errors="replace"), re.M)
    return m.group(1) if m else "?"


def main() -> None:
    fast = "--fast" in sys.argv
    out: list[tuple[str, str, str]] = []

    # 1. the unification: one inode or seven
    #
    # Compare the CLI FILE, not the path's own target. The six skill roots are links to
    # a DIRECTORY and `~/.local/bin/genome` is a link to a FILE, so `realpath()` returns
    # a directory for six of them and a file for one — comparing those directly reports
    # two inodes for what is one file. The first version of this script did exactly
    # that and printed "2", which is wrong in the direction that would have made the
    # round's central claim look false.
    inodes: dict[str, list[str]] = {}
    for rel in CONSUMERS:
        p = HOME / rel
        if not p.exists():
            out.append((f"consumer {rel}", "ABSENT", "test -e"))
            continue
        target = Path(os.path.realpath(p))
        cli = target / "scripts/genome" if target.is_dir() else target
        if not cli.exists():
            out.append((f"consumer {rel}", "NO CLI AT TARGET", f"{cli}"))
            continue
        inodes.setdefault(str(os.stat(cli).st_ino), []).append(rel)
    out.append(("distinct inodes across all entry points", str(len(inodes)),
                f"CLI file per path: a directory target -> <target>/scripts/genome, "
                f"a file target -> itself; os.stat(...).st_ino, over {len(CONSUMERS)} paths"))
    for ino, rels in inodes.items():
        out.append((f"inode {ino} held by {len(rels)} path(s)", ", ".join(rels), "same file"))

    # 2. version consistency
    vers = {version_of(DEV / "src/01_constants.py"), version_of(DEV / "scripts/genome")}
    out.append(("VERSION: src/ vs scripts/genome", " | ".join(sorted(vers)),
                "grep '^VERSION' in src/01_constants.py and scripts/genome"))

    # 3. the build guard: does a same-version change refuse WITHOUT writing?
    #
    # Run against a THROWAWAY COPY of the tree, so the test can put an already-released
    # VERSION back without touching the real one. Testing it in place no longer works:
    # once VERSION is bumped the build is a legitimate no-op and the refusal path is
    # unreachable — the first version of this script printed "0 (no refusal)" and
    # proved nothing.
    import shutil
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        sandbox = Path(td) / "pg"
        shutil.copytree(DEV, sandbox, symlinks=True, ignore=shutil.ignore_patterns(
            ".git", "dist", "__pycache__", ".pytest_cache", "research"))
        const = sandbox / "src/01_constants.py"
        released = (DEV / "scripts/releases.txt").read_text().splitlines()[-2].split()[0]
        const.write_text(re.sub(r'^VERSION = "[^"]+"$', f'VERSION = "{released}"',
                                const.read_text(), count=1, flags=re.M))
        before = hashlib.md5((sandbox / "scripts/genome").read_bytes()).hexdigest()
        r = subprocess.run([sys.executable, "scripts/build.py"], cwd=sandbox,
                           capture_output=True, text=True, timeout=180)
        after = hashlib.md5((sandbox / "scripts/genome").read_bytes()).hexdigest()
        first = (r.stdout + r.stderr).strip().splitlines()
        out.append(("build.py on a same-version change", f"exit {r.returncode}",
                    "python3 scripts/build.py in a copy with VERSION forced back"))
        out.append(("  refusal message", first[0][:70] if first else "(none)", "its first line"))
        out.append(("  artifact unchanged after refusal", "YES" if before == after else "NO",
                    "md5(scripts/genome) before vs after the refused build"))

    # 4. the command map
    cm = sh(sys.executable, "scripts/check_command_map.py", cwd=DEV, timeout=120)
    out.append(("command map", cm.strip().splitlines()[-1] if cm.strip() else "?",
                "python3 scripts/check_command_map.py"))

    # 5. the registry's view of this subject
    if REGISTRY.exists():
        data = json.loads(REGISTRY.read_text())
        rows = [r for r in data.get("installs", []) if "project-genome" in r.get("path", "")]
        out.append(("registry rows naming project-genome", str(len(rows)), str(REGISTRY)))
        for r in rows:
            p = Path(r["path"])
            measured = version_of(p / "src/01_constants.py") if (p / "src/01_constants.py").exists() else (
                version_of(p) if p.is_file() else "missing")
            out.append((f"  row kind={r['kind']} {p.name}", f"claimed {r.get('version')} / measured {measured}",
                        "installs.json vs the file on disk"))

    # 6. the estate check
    if not fast:
        v = sh(str(DEV / "scripts/genome"), "installs", "verify", "--against-shipped", cwd=DEV, timeout=400)
        first = v.splitlines()[0] if v else "(no output)"
        out.append(("installs verify --against-shipped", first.strip(), "genome installs verify --against-shipped"))
        behind = sum(1 for ln in v.splitlines() if ln.startswith("BEHIND"))
        unpushed = sum(1 for ln in v.splitlines() if ln.startswith("UNPUSHED"))
        named = [ln for ln in v.splitlines() if "project-genome" in ln]
        out.append(("  BEHIND rows", str(behind), "counted from the same output"))
        out.append(("  UNPUSHED rows", str(unpushed), "counted from the same output"))
        out.append(("  rows naming project-genome", str(len(named)), "grep project-genome over the same output"))

    for name, value, how in out:
        print(f"{name}\t{value}\t{how}")


if __name__ == "__main__":
    main()
