# Reviewer prompt — the unification of project-genome's seven copies

You are auditing a system you have no history with. Everything you know is in the pack.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** Where a claim is
wrong, say so and name the artefact that contradicts it. Where the pack is silent on
something you need, say **not in evidence** rather than inferring it.

## What the subject is

`project-genome` is a documentation-governance system: a stdlib Python CLI (`genome`,
~4,500 lines of tests, 53 commands) plus a skill document that teaches agents to use it.
It is installed in several roles on one machine, and until today those roles were
independent copies.

## What changed today, and why it matters

Seven entry points existed. Six were skill roots for different agent harnesses
(`.agents`, `.zcode`, `.codegpt`, `.claude`, `.codex`, `.config/opencode`) and one was
the executable on `PATH` (`~/.local/bin/genome`). One of the seven was a real directory;
two were symlinks to it; three did not exist at all. They were at three different
versions, and the registry that is supposed to track them recorded a version for all
seven that matched none of them.

All seven are now symlinks resolving to **one inode** — the git repository the software
is developed in. The registry gained a `dev` kind so the check that watches for
uncommitted work applies to that repository. `install.sh` no longer replaces a link at
the canonical destination.

The mechanism is in the pack: `E-MEASURED` (the figures), `F-ANALYSIS` (the code), `C-ASK` (the questions).

## Answer these, in this order

**1. Is the unification sound, or did it trade seven small divergences for one large
coupling?** The claim is that a symlink makes divergence structurally impossible. Test
that claim against what the pack shows about the mechanism. Specifically: what does an
agent harness see when the single real directory is mid-edit, on a branch, or has a
dirty working tree? Name the concrete failure and say whether the pack contains evidence
that bounds it, or **not in evidence**.

**2. Does the `dev` kind close the hole or relocate it?** The hole was that
`installs verify` exempted `skill` rows from the uncommitted check, and the kernel was
registered as `skill`. It is now `dev`, which the check watches. Read `F-ANALYSIS` sections `F1` (the kind taxonomy) and `F2` (the checks that read it), and answer: is there a row kind, present or future, that is still
exempt and still able to hold uncommitted work? `F1` names the kinds and the invariant
each rests on; `kb` appears only in that tuple and is NOT explained anywhere in this
pack, so treat it as not in evidence rather than inferring its rule.

**3. Which of the pack's own numbers do not hold?** Every figure in `E-MEASURED` is
re-derivable by `measure_round.py`, which is in this directory. Pick at least two,
re-derive them by reading the script rather than running it, and say whether the pack's
value is right, wrong, or unfalsifiable as written. A figure whose producer is in the
room is a figure you can check.

**4. What does this design structurally not see?** Not a defect hunt — a structural
question. The unification makes one repository the source of truth for every harness on
the machine. Name one class of problem that this makes *harder* to notice than it was
when the copies were independent. If your answer is "nothing", say so plainly; that is
a finding too.

**5. What would you do differently, and what is the smallest change that would do it?**
One recommendation, with its cost. If the honest answer is "leave it", say that.

## Rules for your reply

- **Every claim names the artefact it rests on.** "The pack says X" is not evidence;
  "E-MEASURED line N says X, and `measure_round.py` line M would produce it because Z"
  is.
- **Separate three verdicts and never merge them:** *their finding, verified against the
  artefact*; *a finding prompted by theirs but resting on your own reading*; *unknown /
  not in evidence*. The third is a legitimate and useful answer.
- **Do not restate the pack.** If you agree with a claim, say so in one line and move
  on. Your value is where you disagree or where the pack cannot answer.
- The pack is the whole subject. Do not import outside knowledge of `project-genome`;
  if you find yourself assuming how it works, say that you are assuming.

## Output shape

```
VERDICT ON Q1  <sound | unsound | not in evidence>  — <2 sentences>
VERDICT ON Q2  <closed | relocated | not in evidence>  — <2 sentences>
NUMBERS RECHECKED  <line name>: <right | wrong | unfalsifiable> — <what you did>
STRUCTURAL BLIND SPOT  <one class of problem> — <why the design hides it>
RECOMMENDATION  <one change, its cost, or "leave it">
```