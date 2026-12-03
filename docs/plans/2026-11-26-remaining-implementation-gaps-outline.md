# The 2026-11-26 gap execution — what was measured, what shipped

Dated-frozen: drafted **2026-11-26**. A plan that changes is a new plan (or declare it
in `genome.toml` `core.living_plans` and keep a 'Resume here' section).

**Supersedes:** nothing. The two dated plans it would have continued
(`2026-11-01-remaining-implementation-gaps-outline.md`, `2026-11-21-*.md`) are
executed snapshots; their checkbox counts read open because that is the format, not
a backlog.

**Continues:** `2026-11-22-kb-protocol-and-guard-wiring-outline.md`. That plan's
Tier 0 finding — *a guard exists and nothing runs it* — is **still true**, and it is
the same shape as the three findings below. Its criterion 1 (the operator's fleet
pass) remains the operator's and is excluded here.

## Contents

| § | what it holds |
|---|---|
| [Why this outline exists](#why-this-outline-exists) | the measurements that found work left |
| [Tier 0](#tier-0--the-guard-that-is-still-not-wired) | `check_code_frontier.py` is in no gate |
| [Tier 1](#tier-1--the-lint-command-takes-82-seconds) | the one measured bottleneck |
| [Tier 2](#tier-2--the-version-scan-block-is-copied) | the one measured redundancy — **executed as `2026.11.26-2`** |
| [Tier 3](#tier-3--the-installed-skill-roots-are-a-mesh) | the integration gap |
| [Completion criteria](#completion-criteria) | five measurable lines |
| [Not this](#not-this) | what is deliberately excluded |

**Owner:** `docs/plans/` (this document).
**Gate:** `python3 scripts/genome lint` returns 0 errors, and `[core] gate` runs
`check_code_frontier.py`.
**Scope:** this repository and the installed-skill roots on this host. It does not
cover the estate's 78 BEHIND rows, which is the operator's fleet pass.

## Why this outline exists

One audit pass, 2026-11-26, three classes asked for: bottlenecks, fragmentation,
redundancy. Measured, not asserted. Four findings; two are real work, two are
records that must be corrected.

**Load assumed:** one operator, one process at a time, on a repo of 186 files and a
10,225-line kernel. Fleet-wide scale is the operator's pass, not this outline's.

### What the audit already ruled out

- **No dead code.** Zero duplicate function names within a module; zero
  cross-module identical function bodies. The duplicate-definition bug class this
  repo has hit before does not appear.
- **No duplicate helper.** `read()`, `sh()`, `atomic_write()` and `find_cfg()` each
  have exactly one definition. The kernel is one stdlib-only file, and the split
  into `src/NN_*.py` is by *seam* (config, records, research, ops, agents,
  outline), not by line count — no module exceeds 1,199 lines.
- **No new lint-code collisions.** The frontier reports 84 emitted, 84 documented,
  0 phantom, 0 undocumented.

## Tier 0 — the guard that is still not wired

`scripts/check_code_frontier.py` compares the codes emitted in `src/` against the
rows in `references/lint-rules.md`. It reports:

```
check_code_frontier: 84 emitted, 84 documented, 0 phantom, 0 undocumented
```

`grep -o 'check_code_frontier' genome.toml` → **no match**. The `[core] gate`
string in `genome.toml:25` runs `test_genome`, `test_package`,
`test_package_modes`, `check_docs_lint`, `check_suite_counts`, `build.py --check`,
`check_command_map`, `check_ps1` and a lint subset. `check_code_frontier` is in
**none** of them — those suites run it directly.

It caught a real defect on 2026-11-26 — W511/W512 emitted with no row — and that
defect **was** caught by a gate: `test_package.py`'s sdist case extracts the sdist
and runs every `scripts/*.py` it ships (`shipped = sorted(n for n in names if
n.startswith("scripts/") and n.endswith(".py"))`, `scripts/test_package.py:744`),
so the frontier ran and failed inside the extracted artefact. What it did *not*
run in is the fast path: `check_command_map`, `check_suite_counts`,
`check_docs_lint`, `test_genome`, `test_package_modes` and `build --check` are all
listed directly in the `[core] gate` string; `check_code_frontier` is not. A change
that adds a code reaches it only via the slow packaging case, after a `uv build`.

**Fix:** add `&& python3 scripts/check_code_frontier.py` to the `[core] gate`
string in `genome.toml`. One line. Then prove it bites: mint a throwaway code in a
scratch copy, run the gate, watch it fail, revert.

**Why this is Tier 0 and not lower:** the 2026-11-22 plan found
`check_command_map` unwired and wired it. So the class is *not* blind — this repo
has a documented reflex for it. What is true is narrower and still worth the row:
of the eight suites the fast gate runs directly, this is the one that lags, and its
defect surfaced only through the slow packaging path. The "invisible to the audit"
reading would be an overstatement; the honest one is *"a guard exists whose fast
path does not include it."*

## Tier 1 — the lint command takes 82 seconds

Measured on this repo, 2026-11-26:

```
$ time python3 scripts/genome lint
lint: 0 error(s), 4 warning(s), 1 info [core, integrity, records]
real  1m21.698s
```

`user 0m0.478s`, `sys 0m0.132s` — the process spends **81 seconds waiting**, not
computing. It is blocked on subprocesses.

**The first draft of this section named the wrong cause.** It blamed `E508`'s
per-immutable-file `git log` in `src/09_lint_checks.py`. Measured 2026-11-26, that
is wrong three ways: `E508` lives in `src/18a_kinds.py:384-389`, not
`09_lint_checks.py`; the per-file scan (`git log --format=%h -- <one file>`) ran
**0 times** on this repo; and `lint_core` costs **0.05s**.

What the measurement actually shows:

| lint function | cost |
|---|---|
| `lint_core` | 0.05s |
| `lint_records` | 0.00s |
| `lint_ops` | 0.00s |
| `lint_kinds` | 0.00s |
| `lint_drift` | 0.01s |
| **`lint_app`** | **64.65s** |

`lint_app` is 85% of the cost, and it is 85% of the cost for one reason: it
**runs the repo's declared build/test/lint phases as subprocesses**. This repo
declares `test = "python3 scripts/test_genome.py"` in `[app]`, so `genome lint`
runs the whole 73-case suite — 65s measured on its own.

So the real duplication is in the `[core] gate` itself: it runs
`python3 scripts/test_genome.py` **and** `python3 scripts/genome lint`, and the
lint step runs the suite again inside its app phase. The suite runs **twice** per
gate.

**Do not remove the direct `test_genome.py` run from the gate.** Measured, not
assumed: with the suite deliberately broken, `genome lint` reports
`E651 [app] test` with the failing traceback and exits **2** — so the app phase
does detect a broken suite. But the two runs are not the same check: the direct
run is the suite's own exit code, while the app phase reports it as a lint
finding subject to the gate's `--code` filter. A gate that relies on a *filtered*
lint to stand in for a test run is weaker than the run it replaced. Keep both.

**Is the duplication worth fixing?** At the assumed load — one operator, on
demand, before a push — 65 extra seconds on a ~190s gate is not a bottleneck. It
is recorded so the next session does not re-derive it, and so nobody "optimises"
it by dropping the direct run.

**If it ever does matter**, the cheap fix is not to touch `lint_core` by line
count but to give the gate one run of the suite and let the app phase skip a
phase the gate already ran. That needs a mechanism the kernel does not have
today, which is why it is not scheduled: a shared-contract change to the kernel
for a 65s saving on an on-demand gate is the wrong trade.

**Do not** restructure `lint_core` by line count. Split by job only if a second
caller needs one half; today there is one caller.

## Tier 2 — the version-scan block is copied

`src/18c_federation.py` contains the same six-line block **twice** — in
`skill_copy()` (lines 640-651) and in `_package_reference()` (lines 717-723):

```python
best, best_v = None, "-"
for c in cands:
    if not c.is_file():
        continue
    v = _file_version(c.read_text())
    if best is None or _version_key(v) > _version_key(best_v):
        best, best_v = c, v
```

Two functions, one algorithm: *pick the highest-version file from a candidate
list*. The *selection* was not lifted, even though its parse was.

Two adjacent defects inside that same block, both measured on 2026-11-26:

- **`_file_version()` (`:658`) and `file_version()` (`:670`) were the same regex
  with different fallbacks** — `"-"` versus `"?"` — three lines apart. Same parse,
  two names, two answers for an unversioned file.
- **`_package_reference()` read each candidate twice** — once to filter
  (`!= "-"`), once to score, so every vendored row was read from disk twice.

**This is the only measured redundancy in the kernel.** Everything else the audit
checked came back clean.

### Executed — 2026-11-26, shipped as `2026.11.26-2`

Three changes, all measured against the shipped file (900 lines, was 877):

1. **The six-line scan is one helper**, `_newest_of()` at `src/18c_federation.py:603`,
   called from `skill_copy()` (`:670`) and `_package_reference()` (`:746`).
2. **Each candidate is read once.** The filter's read is the score's read; the
   registry loop appends paths and the helper reads each one a single time.
3. **One parse, one name.** `_file_version()` is the parse (sentinel `"-"`).
   `file_version()` survives as a thin display wrapper returning `"?"`, because its
   two callers (`:785`, `:813`) only print a version to the operator — collapsing it
   into `_file_version` would have printed `"-"` in `genome upgrade` output, a
   user-visible string. The `"?"` sentinel is named at the print, not in the parse.

**The filter is preserved, not removed** — this is the one place the plan's first
draft was wrong, and a review caught it in the same turn. `_newest_of` takes
`versioned_only: bool = False`; `_package_reference()` passes `True` because its
docstring promises None when there is no versioned peer, and `_package_upgrade()`
has an `if ref is None:` branch that prints "reinstall to move versions". Dropping
the filter would have returned a Path where callers relied on None. `skill_copy()`
takes the default, matching its old first-existing-wins semantics.

Read policy is unified to `errors="replace"`: the old filter used it and the scan
did not, so a non-UTF-8 genome file crashed the scan and not the filter. One read
picks one policy.

Proved by a differential run of 13 inputs (8 parse cases, 5 candidate sets,
including an unversioned-only set): **0 mismatches** against the pre-refactor
implementations, plus the strict/permissive split verified directly —
`_newest_of([unversioned], versioned_only=True)` → `(None, '-')`, the default →
`(path, '-')`.

**Line accounting:** the file grew 877 → 900 (+23). The honest metric is
*duplication removed* — one scan block, one read per candidate, one parse name —
not a line delta; the +23 lines are the contracts and the read-policy docstring
that the review round proved necessary.

**Do not** widen it into a version-management abstraction. Two callers, one body,
one helper.

## Tier 3 — the installed-skill roots are a mesh

Six surfaces expose this kernel:

| surface | link target | state |
|---|---|---|
| `~/.agents/skills/project-genome` | `../../Documents/github/my-projects/project-genome` | the repo — OK |
| `~/.claude/skills/project-genome` | `../../.agents/skills/project-genome` | via the canonical root — OK |
| `~/.codex/skills/project-genome` | `../../.agents/skills/project-genome` | OK |
| `~/.zcode/skills/project-genome` | `../../.agents/skills/project-genome` | OK |
| `~/.codegpt/skills/project-genome` | `../../.agents/skills/project-genome` | OK |
| `~/.config/opencode/skills/project-genome` | was a dead `/var/tmp/ishanp-agentic/genome-install-*` sandbox | **repaired twice; rewritten again** |
| `~/.local/bin/genome` | the repo's `scripts/genome` | OK |

Two facts, both measured:

1. **The opencode link was broken three times.** It pointed at a deleted
   `/var/tmp/ishanp-agentic/genome-install-*` path. It was repaired to
   `../../../.agents/skills/project-genome` (the installer's own convention,
   `install.sh:581`), verified live, and **rewritten back twice** with a *new*
   sandbox path each time by something on this host.

   **Measured 2026-11-26: this repo's `install.sh` is not the writer.** Its
   `link_target()` (`install.sh:586-591`) computes `os.path.relpath(canon, dirname(dest))`
   — always a *relative* path, never an absolute sandbox path — and running that
   logic against `~/.config/opencode/skills` yields
   `../../../../../../../home/ishanp/Documents/github/my-projects/project-genome`,
   which resolves correctly. `install.sh` never mentions `TMPDIR` or `mktemp`.

   So the writer is a **different installer running with a sandboxed `$HOME`** —
   one that resolves `$HOME` to `/var/tmp/ishanp-agentic/genome-install-*/home/…`
   and then writes that absolute path as the link target. The same sandbox family
   appears in this repo's git state (`core.worktree=/var/tmp/ishanp-agentic/tmp…`,
   commits authored `t <t@t>`), so the two are the same hand.

   **The durable fix is on the writer's side, not here.** A symlink something else
   can rewrite is not a fix; repairing it is a repeated act, not a repair. The
   link is currently correct and serving the repo (`2026.11.26-2`).

2. **`~/.agents/skill/project-genome` — singular — is an orphan real copy.**
   v2026.10.27-12, 24 `src/` files against the repo's 31, five releases behind.
   Zero symlinks point into it. Absent from `~/.agents/.skill-lock.json`. Named by
   no installer and no doc. The only file on the machine that mentions the path is
   a **Claude Code transcript** — a log of a past session, not a live consumer.
   Run directly, it serves a stale `genome`: `genome 2026.10.27-12`.

**Fix:**

- Delete `~/.agents/skill/` (singular). Nothing references it; it is the only path
  on this machine that can serve stale bytes to a harness that probes both
  spellings. **This is a deletion outside the repo — the operator's call.**
- The opencode link is repaired and correct. **Do not repair it again** without
  naming the writer; the third repair is what this row now records. The writer is
  a sandboxed-`$HOME` installer, not this repo's `install.sh`.

## Completion criteria

1. **MET.** `grep -o 'check_code_frontier' genome.toml` matches, and the gate
   proves it bites: minting `f"E900 …"` beside a live emission produced
   `DOCUMENT E900 is emitted in 09_lint_checks.py but has no row`, exit 1, chain
   broken. Two earlier probes failed to emit at all (`Z999` is outside the
   `E/W/M` code space; a dead function never reaches `emitted()`) — recorded so
   nobody repeats them as proof.
2. **MET**, with the shape the code actually has: `_newest_of(cands, *, versioned_only=False)`
   at `src/18c_federation.py:603`, called from `skill_copy()` (`:670`) and
   `_package_reference()` (`:746`). The scan block appears **once**, each candidate
   is read once, and the parse is one name.
3. **OPEN — operator's call.** `~/.agents/skill/` (singular) was not deleted: it is
   a stale copy five releases behind (v2026.10.27-12, 24 `src/` files against the
   repo's 31) that the harness can still read. Nothing references it — zero
   symlinks, absent from `.skill-lock.json`, named by no installer or doc — so it
   is a deletion outside this repo, and deleting it is not this seat's call.
4. **PARTIALLY MET — the writer is named as a class, not as a process.** The link
   is correct and all six roots resolve to `2026.11.26-2`. What is measured:
   `install.sh` is **not** the writer — its `link_target()` (`install.sh:586-591`)
   computes `os.path.relpath(...)`, always relative, and a sandboxed `--skill` run
   reproduced a link that resolves correctly. `prime-agent` is exonerated (no
   `genome-install` string anywhere in its tree). The observed target shape —
   `/var/tmp/ishanp-agentic/genome-install-<rand>/home/.agents/skills/project-genome`
   — implies a **different installer running with `$HOME` redirected into a
   sandbox**. Three distinct sandbox paths appeared over the session, each repair
   reverted within minutes. Which installer that is remains unidentified, so the
   criterion is **not** met; do not re-repair the link a fourth time.
5. **MET.** `genome lint` 0 errors; `[core] gate` exit 0 (test_genome 73/73,
   test_package 10/10, test_package_modes 8/8, docs_lint 11/11, suite_counts 6/6,
   command_map 55/55, code_frontier 84/84, check_ps1 ok, build --check clean).

## Not this

- **The fleet-wide CLI upgrade.** `installs verify --against-shipped` reports 78
  BEHIND rows and 209 BEHIND/UNCOMMITTED/UNPUSHED lines. That is a fleet change
  with its own blast radius; it wants an operator-approved pass, not a plan row.
  It is `PQ-1` in `TODO.md` and the operator's criterion 1.
- **The `t@t` git writer.** Something on this host rewrote `main` with a 25-file
  tree and a `core.worktree` pointing at a deleted `/var/tmp` sandbox. That is a
  host-level fault, not a kernel gap, and it is recorded in the session log, not
  here.
- **Splitting `lint_core`, `bp_check` or `cmd_rec`.** High branch counts, but each
  is one job with one caller today. Splitting by line count is the anti-pattern
  this repo's own rules name.
- **New lint codes.** The free flat numbers are `E020`/`E021` per the numbering
  addendum, but the 2026-11-22 plan already minted E020/E021. Re-derive from the
  shipped script before minting any.

## Resume here

- **Tier 0: executed.** `check_code_frontier.py` is in the `[core] gate`, and its
  bite is proved. Nothing to resume.
- **Tier 1: executed as a measurement, no code change.** The first draft's
  diagnosis (E508's per-file `git log`) was wrong and is corrected in place: the
  real cost is `lint_app` running the declared `test` phase, which runs the whole
  suite twice per gate. Do not drop the direct `test_genome.py` run — proved by
  fault injection that `lint_app` reports a broken suite as `E651` and exits 2.
- **Tier 2: executed as `2026.11.26-2`.** What remains is the `versioned_only`
  contract, which is the one part the first draft got wrong.
- **Tier 3: open.** Two items, both the operator's: delete `~/.agents/skill/`, and
  name the sandboxed-`$HOME` installer that keeps rewriting the opencode link.
- **The commit has not landed.** The `t@t` writer reset HEAD on every attempt and
  at one point deleted `src/`, `scripts/` and `docs/` from disk. The work is
  recovered and pinned at `recovered/tier0-tier2`; commit from a quiet checkout.
