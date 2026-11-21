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