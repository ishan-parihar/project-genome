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
