# VERIFICATION — 2026-11-21 — the unification round

**Status:** verified 2026-11-21. Every finding below was re-derived against the artefact
before adoption. Nothing here is adopted on the reviewer's say-so.

**Subject check first.** The reply cites `WATCHED_KINDS`, `F1`–`F4`, `measure_round.py`
and inode `614509052` — all this pack's own artefacts. It audited this system, not
another one, so the findings are triaged rather than discarded.

## Verdict summary

| | finding | verdict | what settled it |
|---|---|---|---|
| 1 | `measure_round.py` is not in the pack, so every figure is unfalsifiable | **verified — my finding** | `grep -c measure_round PACK-AS-SENT.md` → the script is named 3× but no `# FILE:` line carries it |
| 2 | the inode figure's producer description cannot run on `.local/bin/genome` | **verified — my finding** | the path is a file symlink; `<target>/scripts/genome` does not exist for it |
| 3 | `skill` is exempt and that exemption is now false | **verified, by experiment** | built a `skill` row holding uncommitted work; `installs verify --against-shipped` did **not** flag it |
| 4 | `GENOME_NO_LEDGER=1` bypasses the refusal before the write | **verified — my finding** | `build.py` reads the flag into `ledger` and guards both the refusal and the write on it |
| 5 | `F1`'s duplicated `WATCHED_KINDS` line | **verified — my extraction bug** | source has **1**; `MECHANISM.md` has **2** — my `sed` range overlapped |
| 6 | the sha256 digest is 31 hex chars, not 64 | **verified — my truncation** | packed `9b3310aa…3181` is 31; the ledger's real value is 64 |
| 7 | `78 BEHIND` vs the `73-row fleet question` | **not in evidence as a contradiction** | they count different things: 78 is today's estate-wide `BEHIND` count; 73 is the 2026-11-02 audit's *uncommitted* count, quoted from the record |
| 8 | `6 + 6 ≠ 14` sessions | **my error** | the sentence means "six had been created since [the six]"; the arithmetic is 6 + 8 new = 14, and I wrote the count without the intermediate |
| 9 | `7 findings` vs `PROPOSE ONLY — 5` | **my excerpt, not an inconsistency** | 7 total findings, of which 5 are class X; the other 2 were truncated from the excerpt I packed |
| 10 | `59/59` cases in `AGENTS.md` vs `70` live | **verified — a real stale figure** | `AGENTS.md:65,75` still say 59/59 (dated 2026-11-06); the suite is 70 |
| 11 | the pack does not define every kind, though the prompt said it does | **verified — my prompt's fault** | `kb` appears only inside the `KINDS` tuple line; no section explains it |
| 12 | `install.ps1` parity for the `F4` ordering | **not in evidence** | `install.ps1` was not packed and was not re-measured this round |
| 13 | the `elif [ -d "$CANON_DEST/.git" ]` branch still guards on `scripts/genome` alone | **verified — still true** | that branch is unchanged; it is the *non*-symlink path, and its comment says so |

## What the round got right

The reviewer confirmed, against the artefact, the three things this round actually
changed: `build.py`'s refusal now precedes its write (`F3`), `install.sh`'s link branch
now precedes its clone branch (`F4`), and `KINDS` carries five values while
`WATCHED_KINDS` carries three (`F1`).

It also found the one thing I would most want found: **finding 3, verified by
experiment.** I built a `skill`-kind repository holding uncommitted work, registered it,
and `installs verify --against-shipped` reported nothing. The exemption is real,
reachable, and the comment that justifies it — "install.sh owns its bytes and resets it
from origin" — stopped being true the moment `F4` made `install.sh` leave a linked
canonical destination alone. The kernel escaped that hole only because it also carries a
separate `dev` row; any *other* symlinked skill root is in it.

## Adopted

- **A1.** Pack the measurement script. `measure_round.py` shipped beside the spec but was
  never added to it, so the round told the reviewer "re-derive this" and withheld the
  means. That is the one defect that invalidates the rest of the round's numbers.
- **A2.** The inode figure's producer line must name the file it stats. "os.stat of
  `<target>/scripts/genome`" is false for `.local/bin/genome`, which is a file link.
- **A3.** `skill`'s exemption is now wrong. Either `install.sh` regains authority over a
  linked canonical root, or `skill` joins `WATCHED_KINDS`. A kind whose invariant the
  same commit falsified cannot stay exempt on the strength of a comment.
- **A4.** `GENOME_NO_LEDGER=1` should suppress the *ledger write*, not the *refusal*.
  A transient build is exactly when a stale checksum is most likely to be overwritten.
- **A5.** `MECHANISM.md` duplicated `WATCHED_KINDS`; the extractor's two `sed` ranges
  overlapped. The source is correct.
- **A6.** `AGENTS.md` still claims 59/59 cases; the suite is 70.
- **A7.** The prompt must not claim the pack defines every kind. It defines `skill`,
  `bin`, `vendored` and `dev` in prose and leaves `kb` to the tuple.

## Not adopted, with the reason

- **The Q1 verdict "unsound".** Its two supports are (a) `src/` can diverge from
  `scripts/genome` when `build.py` has not run, and (b) `measure_round.py` is unpacked.
  (b) is adopted as A1. (a) is real but mis-scoped: `build.py --check` is in
  `[core] gate`, so the divergence is caught by the gate on every `close` and every
  release — the pack says so in `F3`'s own comment. The verdict would hold if the gate
  did not run; it does. **Partially adopted:** A1 yes, the "unsound" framing no.
- **The L5 blind spot (packaging goes unnoticed).** Plausible and not checkable from this
  pack. `install.sh`'s wheel/`runpy` paths and `project_genome/` were not in it, so
  "not in evidence" is the correct verdict, not a finding.
- **The Q2 recommendation (separate clean worktree).** It would reintroduce the
  seven-copy problem the round exists to end, and it is argued from `F4`'s link branch
  being "wrong" rather than from a measured failure. A3 is the cheaper fix and is adopted
  instead.

## What this changes about the round's own claim

The pack's headline — one inode, seven paths — survives. The reviewer confirmed the
mechanism and did not dispute the count. What does **not** survive is the claim that the
unification *closes* the class of defect it was built for: `skill`'s exemption is now
falsified rather than merely misplaced, and that is finding 3, proven by experiment on
this machine.
## A8 — a guard watching one path while another takes the damage

Finding 13 was still true when the round was verified: the non-symlink clone branch checked
`scripts/genome` alone, so a clone holding uncommitted `src/`, `SKILL.md` or `references/`
was `reset --hard` and lost all of it while the one file it checked was clean.

Proven on a throwaway repo before the change, not after:

```
status:  M src/01_constants.py
OLD guard (scripts/genome only): would PASS -> reset --hard -> WORK LOST
NEW guard (any file):           BLOCKS -> work kept
```

`git status --porcelain` over the whole tree now replaces the single-path diff, so any
uncommitted file blocks the reset. This is the same defect class as `build.py`'s: a guard
that watches one path while another takes the damage.

## What the pack became

`measure_round.py` is now packed as section **H-MEASURE** (150 lines, 7,196 B) — the
reviewer's finding 1, and the one that invalidated the round's own numbers. `MECHANISM.md`
was rebuilt from the source by an extractor rather than hand-`sed`, which removes the
duplicated `WATCHED_KINDS` line (source has one; the extractor had emitted two). The
inode figure's producer now names both shapes — `<target>/scripts/genome` for a directory
target, the file itself for a file target — instead of a rule that fails on
`~/.local/bin/genome`.

`AGENTS.md` now says 70/70, dated. The prompt no longer claims the pack defines every kind;
`kb` is named as not in evidence.

Pack size: **42,941 B (~14.3k tokens)**, still a fraction of the 90,000 B single-question
ceiling — the room went to the producer rather than to longer prose.

## The two code findings, both proven by experiment

**A3 — `skill` joins `WATCHED_KINDS`.** Verified before the change with a `skill` row whose
tree held a modified `scripts/genome`: `installs verify --against-shipped` printed nothing.
After the change the same setup prints both:

```
CORRUPTED   skill /tmp/sk3 — claims 2026.11.21-2 but its bytes differ from the release
UNCOMMITTED skill /tmp/sk3 — scripts/genome is modified in the working tree
```

The first test of this fix was wrong and said so: I built a repo with no `scripts/genome`,
`_repo_cli` returned `None`, and the check skipped it correctly. That is not a failure of
the fix, and it is why the second test vendored a real CLI.

The six real skill roots now report the dev tree's uncommitted state rather than nothing —
they are `UNCOMMITTED`, which is A3 working end to end, not a false positive.

**A4 — `GENOME_NO_LEDGER=1` cannot bypass the refusal.** The flag suppressed the
`prior != sha` check along with the ledger write, which made it a way to skip the one
check protecting a released version. It now suppresses only the write. Proven in a
throwaway copy with VERSION forced back:

```
GENOME_NO_LEDGER=1 python3 scripts/build.py -> refusing: 2026.11.18-4 was released as ...
artifact unchanged despite the flag: YES
```

## The Q1 verdict, and where it was right

The reviewer called the unification **unsound**, on two supports: `src/` can diverge from
`scripts/genome` when `build.py` has not run, and `measure_round.py` was unpacked. The
second is adopted and fixed. The first is real but mis-scoped — `build.py --check` runs in
`[core] gate`, so the divergence is caught on every `close`. The verdict would hold if the
gate did not run; it does.
