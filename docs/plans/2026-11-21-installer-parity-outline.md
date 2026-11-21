# Installer parity and the kind taxonomy — the remediation outline

Dated-frozen: published **2026-11-21**. A plan that changes is a new plan (or declare it
in `genome.toml` `core.living_plans` and keep a 'Resume here' section).

**Supersedes:** nothing.

**Sibling of** `2026-11-21-project-genome-gaps-outline.md`, which owns the *kernel's own
tree and its copies* — the seven-copy unification, the `dev` kind, the parallel suite, the
command map. That plan's tiers closed and its execution record stands. This one owns what
the **review of that plan** left: a defect the review surfaced but did not fix, a guard
duplicated across two installers and already divergent between them, and a kind that is
exempt with no stated reason.

**Sibling of** `2026-11-01-remaining-implementation-gaps-outline.md`, which owns the
*estate* question (fleet dispatch, protocol codes, the stale-`dist` trap) and remains live.

## Contents

| § | what it holds |
|---|---|
| [Why this outline exists](#why-this-outline-exists) | the three findings measured on 2026-11-21 after the review landed |
| [Tier 0](#tier-0--installps1-carries-the-defects-installsh-just-lost) | the Windows installer warns and then does the damage anyway |
| [Tier 1](#tier-1--one-kind-taxonomy-in-one-place) | the third hardcoded tuple, and a stale message beside it |
| [Tier 2](#tier-2--justify-kb-or-watch-it) | the last exempt kind has no stated reason |
| [Tier 3](#tier-3--make-the-two-installers-differ-by-platform-not-by-guard) | the redundancy: one guard, two implementations, already divergent |
| [Tier 4](#tier-4--close-the-rounds-own-blind-spot) | the mutation the review asked for and the pack could not answer |
| [Tier 5](#tier-5--the-plugins-genome-branch-can-be-aimed) | the one leftover from the previous plan's Tier 4 |
| [Completion criteria](#completion-criteria) | six measurable lines |
| [Not this](#not-this) | what is deliberately excluded |

**Owner:** `docs/plans/` (this document).
**Gate:** `python3 scripts/genome lint` returns 0 errors, and `scripts/check_ps1.py` passes
a behavioural assertion rather than only a structural one.
**Scope:** this repository and its two installers. It does not cover the estate's 78 behind
/ 58 unpushed rows, which is the 2026-11-01 plan's question.

## Why this outline exists

Measured 2026-11-21, after the context-pack round's reply was verified and eight of its
findings adopted. The round's verdict on Q2 was **"relocated"**: adding the `dev` kind
closed the hole for the kernel and left `skill` exempt. That was adopted and fixed. What
follows is what the same pass found **after** the fix — three things the round did not
reach, because it never had the installer's source.

### The finding that outranks the rest

`install.ps1` carries the two defects `install.sh` lost on 2026-11-21, and one that is
worse than either.

**It warns and then resets anyway.** `install.ps1:343-349`:

```powershell
$vendored = Join-Path $canonDest 'scripts\genome'
if ((Test-Path $vendored) -and (& git -C $canonDest diff --quiet -- scripts/genome; $LASTEXITCODE -ne 0)) {
    Warn "$canonDest has its own uncommitted scripts/genome — not resetting it"
    ...
}
git -C $canonDest fetch origin $Branch --quiet; git -C $canonDest reset --hard "origin/$Branch" --quiet
```

The message says *"not resetting it"*. The line below it resets unconditionally. The
comment above the block says *"Refuse rather than overwrite"* — the code warns and
proceeds. **A guard that reports a refusal the tree has already ignored is the exact class
this round spent a day fixing**, and it is live in the other installer.

**It guards one path while another takes the damage.** Same `scripts/genome`-only test that
`install.sh` lost today, unfixed here. A clone with uncommitted `src/`, `SKILL.md` or
`references/` is reset `--hard` while the one file it checked was clean.

**It has no link branch at the canonical destination.** `install.sh` gained one on
2026-11-21; `install.ps1` tests `Test-Path (Join-Path $canonDest '.git')`, which
**follows the symlink**. A Windows install pointed at the unified tree therefore enters
the clone branch, warns, and `reset --hard`s the developer's own repository — undoing the
unification and discarding uncommitted work in one command.

**Nothing in the repo can see any of this.** `scripts/check_ps1.py` says so about itself:
it catches unbalanced braces and orphaned closers, and *"the Windows installer cannot be
executed or parsed on this machine."* It is a structural check, so three behavioural
defects sit behind a green gate.

### The redundancy

`install.sh` and `install.ps1` are two implementations of one guard. They already diverge:
one refuses a link, one does not; one checks any file, one checks `scripts/genome`; one
refuses, one warns. The divergence is the defect, and it will grow, because every fix
lands in one file and the other keeps the old behaviour. **Tier 3 consolidates rather than
patches twice.**

## Tier 0 — install.ps1 carries the defects install.sh just lost

- [ ] **0.1** Make the reset conditional. The `if` that warns must be the `if` that
      decides, so a refused reset does not happen. Today the warning and the action are
      separate statements and only the warning is guarded. *Evidence: a clone holding an
      uncommitted file is reported and left untouched, and `git status --porcelain` in it
      is non-empty after the installer runs.*
- [ ] **0.2** Guard the whole tree, not `scripts/genome`. Replace the single-path diff
      with `git status --porcelain` over the checkout. *Evidence: a clone with only
      `src/` dirty is refused.*
- [ ] **0.3** Add the link branch, and put it **before** the `.git` test, because
      `Test-Path` follows the link. A linked canonical destination is reported and left
      alone, the way `install.sh` now behaves. *Evidence: with `$canonDest` a link to a
      repo whose tree is dirty, the installer neither resets nor clones.*
- [ ] **0.4** Extend `check_ps1.py` with a behavioural assertion it can actually make:
      that the reset statement is inside the guard rather than after it, and that the link
      branch precedes the `.git` test. A host with no PowerShell can still assert the
      *shape* that decides the behaviour. *Evidence: reverting 0.1 turns the check red.*

**Tier gate:** all four proven by a table-driven case in `check_ps1.py`, with each
mutation turning it red.

## Tier 1 — one kind taxonomy in one place

- [ ] **1.1** Replace the two remaining hardcoded `("vendored", "kb")` tuples
      (`src/16b_installs.py:824` and `:830`) with a named constant, so the third copy
      stops being a third place to forget. Two of three were centralized on 2026-11-21;
      the pattern is what caused the original `skill` exemption. *Evidence:
      `grep -c '"vendored", "kb"' src/*.py` returns 0.*
- [ ] **1.2** Fix the message beside it. It says *"bin/skill row(s) sit outside every
      dispatch"*, which is no longer true now that `skill` is watched — the sentence
      describes a taxonomy this repo retired. *Evidence: the string is derived from the
      constant, or removed.*

**Tier gate:** one definition, no hardcoded tuples, no stale sentence.

## Tier 2 — justify `kb` or watch it

- [ ] **2.1** `kb` is in `KINDS` and not in `WATCHED_KINDS`, and **nothing in the source
      says why**. The review's reviewer asked exactly this and the pack could not answer.
      Decide it in a comment beside `WATCHED_KINDS`: a knowledge base holds genome *data*
      and no CLI of its own, so there is no vendored `scripts/genome` to go uncommitted —
      or it can hold one and should be watched. *Evidence: a sentence beside the constant
      names the property that makes the exemption safe, in the same words the tuple uses.*
- [ ] **2.2** If the answer is "it can hold a CLI", move it into `WATCHED_KINDS` and
      delete this tier. *Evidence: `WATCHED_KINDS` includes it, or a test proves a `kb`
      row has no `_repo_cli`.*

**Tier gate:** a reader can answer "may a `kb` row hold uncommitted work?" from the source
alone.

## Tier 3 — make the two installers differ by platform, not by guard

- [ ] **3.1** Extract the guard's *decision* into one form both installers can make. The
      decision is: **is this destination a link, and is its tree dirty?** — two booleans,
      independent of shell. *Evidence: `install.sh` and `install.ps1` each compute both
      and neither computes a third thing the other does not.*
- [ ] **3.2** Add a parity check that asserts the two installers' guard sets are equal:
      every guard in one has a counterpart in the other. A structural check over the two
      files, in the spirit of `check_ps1.py` but covering both. *Evidence: removing the
      link branch from either file turns it red.*
- [ ] **3.3** Record the parity decision where a reader will find it, and name what the
      check can and cannot prove (no PowerShell here, so it asserts shape, not runtime).
      *Evidence: the note exists and says which host it was measured on.*

**Tier gate:** the parity check is red when either installer loses a guard.

## Tier 4 — close the round's own blind spot

- [ ] **4.1** The round's L4 asked what an agent harness sees when the single real
      directory is mid-edit. The pack answered **"not in evidence"**. Measure it: edit a
      file in the tree, and from a second cwd read what `~/.local/bin/genome` and
      `~/.agents/skills/project-genome` report. *Evidence: a script in `research/audits/`
      that prints, for each consumer, the bytes it resolves to before and after the edit,
      and what `genome --version` says from each.*
- [ ] **4.2** Write the finding where it belongs — a dated note beside the round, not in a
      plan. If the answer is "they all see the edit immediately", that is the result and it
      closes the question rather than opening a new one. *Evidence: the note cites 4.1's
      script output.*

**Tier gate:** the round's open question has a measured answer.

## Tier 5 — the plugin's genome branch can be aimed

- [ ] **5.1** `lib/genome-tools.js`'s `cwdOf` already honours a `runCtx.cwd`, but nothing
      in the dispatch path sets one, so the branch only ever curates whatever repository
      the host session happens to sit in. Decide whether a genome curator run can name
      its target — a config key, a router row field, or an argument — and say why not if
      it cannot. *Evidence: a run whose `session` record names the root it curated.*
- [ ] **5.2** Leave the 46 ms birth failure alone. It is fixed:
      `index.js` registers each tool definition separately and composes the disposers,
      and `test/genome-wiring.js` covers it. Record the closure rather than reopening it.
      *Evidence: the test name in the closure note.*

**Tier gate:** 5.2 is a one-line note; 5.1 is a decision with a reason.

## Completion criteria

1. `install.ps1`'s reset is conditional, guards any file, and leaves a linked canonical
   destination alone.
2. `check_ps1.py` asserts the guard's *shape*, and reverting Tier 0.1 turns it red.
3. `grep -c '"vendored", "kb"' src/*.py` returns 0, and no sentence names a taxonomy the
   constants no longer carry.
4. `kb`'s exemption is justified in the source or `kb` is watched.
5. The parity check is red when either installer loses a guard.
6. The round's L4 question has a measured answer on disk.

## Not this

- **The estate's 78 behind / 58 unpushed rows.** The 2026-11-01 plan's question.
- **W010's three no-TOC warnings.** `genome ask` still finds the sections, so the warning
  is advisory by its own text. `SKILL.md` is now a published agent-facing document and
  deserves a table of contents, but that is a documentation task with no defect behind it,
  and it is not why this plan exists.
- **W014 / Q1, open 20 days.** The operator's ruling. `genome lint` will keep warning until
  someone answers it, and an agent answering it is the failure mode the law describes.
- **The parallel suite's sensitivity to load.** Measured and recorded in the previous
  plan's execution record. It is a property of running the machine's own parallelism, not
  a defect to fix.
- **A second context-pack round.** The round's verdict on Q2 no longer applies to the
  current code, so re-asking it would audit a different system. Tier 4.1 answers the one
  question the round could not, and it is cheaper than a round.