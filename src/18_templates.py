# ---------------------------------------------------------------- templates

def genome_toml(mods: list[str], gate: str) -> str:
    # A role may belong to more than one module — `outline` writes into the same
    # `agents` file `core` owns — and writing its path twice is a duplicate TOML key,
    # which tomllib refuses. First module wins; the order is MODULES'.
    roles = list(dict.fromkeys(r for m in mods for r in MODULE_ROLES[m]))
    out = ["# genome.toml — modules on, role → path map, module settings. Edit freely.",
           "[genome]", f"schema_version = {SCHEMA_VERSION}", f"modules = {json.dumps(mods)}", "", "[paths]"]
    out += [f'{r} = "{DEFAULT_PATHS[r]}"' for r in roles]
    out += ["", "[core]", f'gate = "{gate}"            # build/test gate run by `genome close`',
            'worklog_form = "file"      # or "numbered" (worklog = a directory of NNNN-date-slug.md + INDEX.md)',
            'archive_form = "flat"      # or "generations" (archive/<generation>/ + README manifest, no tombstones)',
            'ledger_tocs = []           # append-only ledgers whose TOC is a GENERATED zone (`genome emit`)',
            "living_plans = []          # plans that evolve (phase rows, a 'Resume here' section)",
            '# resume = "docs/plans/<living-plan>.md#Resume here"   # what `genome wake` shows',
            "budgets = {}               # e.g. { \"AGENTS.md\" = 60000 } — bytes; entry surfaces stay cheap to read",
            "emitters = []              # extra commands `genome close` runs to regenerate derived files",
            "checklist = []             # judgement items `genome close` reminds you of",
            "never_commit = []          # globs `genome close` leaves out of the named-path commit list"]
    if "records" in mods:
        out += ["", "[records]", 'prefix = ""                # e.g. "PQF" → PQF-AD-001',
                'mode = "immutable"         # or "amendable" (dated ## Amendment sections)']
    if "research" in mods:
        out += ["", "[research]", f"classes = {json.dumps(list(CLASSES))}",
                "surfaces = []              # globs where every figure needs a class (default: state + agents)"]
    if "ops" in mods:
        out += ["", "[ops]", "owner_globs = []           # doc locations that must be listed in the ownership map",
                "link_surfaces = []         # docs whose backticked paths must exist",
                "link_prefixes = []         # e.g. [\"docs/\", \"scripts/\"]: any backticked path starting so is checked, dirs too",
                "code_globs = []            # code that must be reachable from a live surface",
                "code_roots = []            # files whose mentions make code live (bin/, tests/, ...)",
                'bulk_globs = ["*.parquet", "*.pkl", "*.npz"]', "max_bytes = 5000000",
                'secrets = []               # e.g. [".env:API_KEY", "~/.config/x/token"] — scanned in diffs, never printed',
                'coverage_surfaces = []     # docs whose TEXT is the coverage surface (E311)',
                'coverage_units = []        # code globs; every unit\'s stem must appear in a surface',
                'coverage_exempt = []       # units with no doc, each with the reason in a comment',
                'ci_trigger_exempt = []     # .github/workflows globs allowed to auto-fire (W018)',
                '# jobs = "bin/jobs status"   # shown by `genome wake`']
    return "\n".join(out) + "\n"


def project_toml(surfaces: list[str]) -> str:
    """The [project] block: which observable surfaces this repo has, and where the seed stands.

    One block rather than a surface key inside `[app]`, because the two answer
    different questions: `[app]` is the executable declaration (what runs, what proves
    it) and `[project]` is the contract (what behaviour the project owes evidence for).
    A repo that declares neither is a legacy repo and no seed check asks anything of it.
    """
    out = ["[project]",
           f"surfaces = {json.dumps(surfaces)}"]
    if surfaces:
        out.append('state = "scaffolded"   # `genome seed --reviewed` promotes it to "seeded"')
    out.append('# custom surfaces: [project.custom.<name>] with docs / sections / probe')
    return "\n".join(out) + "\n"


# The hand-written half of the outline. The `stack` zone in AGENTS.md holds the
# derived facts; this file holds what a generator cannot: the one rule that shaped the
# system, and the order to read it in. Amend it when a decision changes the shape.
OUTLINE_TPL = """# Outline — <name>

One paragraph: what this is, who it is for, and the one thing it must never do.

## The shape

A mermaid diagram and a component table.

## The one rule

The single constraint that shapes everything else.

## How the parts wire

The import graph in prose, with the rule each edge encodes.

## How to check it

The gate command, and what green means.

## Reading order

The documents to read next, in order.
"""


def agents_tpl(mods: list[str], gate: str) -> str:
    rows_ = [("what is this / how to build / the rules (for agents)", "this file"),
             ("what is this, how do I install and run it (for readers)", "`README.md`"),
             ("how does it work, in depth (for readers)", "`docs/`"),
             ("how the pieces fit together (the architecture)", "this file § Architecture"),
             ("where does the project stand right now", "`docs/handoff/STATE.md`"),
             ("what does a fresh agent read, in order", "`docs/handoff/README.md`"),
             ("what is left to do, and what was decided about each item", "`TODO.md`"),
             ("what did we ask the operator, and what did they rule", "`docs/kb/ASKS.md`"),
             ("how will we do X (plans)", "`docs/plans/`"),
             ("what was audited, what was found", "`docs/audit/`"),
             ("what was tried and rejected — do not re-litigate", "`docs/kb/CLOSED.md`"),
             ("exact commands, environment traps", "`docs/RUNBOOK.md`"),
             ("what happened, session by session", "`docs/kb/WORKLOG.md`"),
             ("superseded history", "`docs/archive/`")]
    if "records" in mods:
        rows_ += [("why X is the way it is (decisions) / what bit us (regressions)", "`docs/RECORDS.md`")]
    if "research" in mods:
        rows_ += [("which hypotheses were tested, and their verdicts", "`docs/kb/HYPOTHESES.md`"),
                  ("which figures must never be quoted again", "`docs/kb/QUARANTINE.md`"),
                  ("which confirmatory tests were frozen before running", "`docs/kb/PREREG.md`"),
                  ("where the measured numbers live", "`evidence/README.md`")]
    if "ops" in mods:
        rows_ += [("which doc owns which question (ownership map)", "`docs/INDEX.md`")]
    if "agents" in mods:
        rows_ += [("cross-agent messages, claims, mentions", "`docs/kb/feed.md`"),
                  ("in-flight work per workflow", "`docs/kb/workflows/`")]
    if "outline" in mods:
        rows_ += [("the stack: language, size, wiring, gate (generated)", "the `stack` zone below — `genome outline`"),
                  ("how those parts fit together, and the reading order", "`docs/OUTLINE.md`")]
    table = "\n".join(f"| {q} | {a} |" for q, a in rows_)
    wt = ""
    if "agents" in mods:
        wt = """
## Parallel agents — worktrees

Several agents work this repo at once through git worktrees (`wt`, worktrunk). One agent = one
worktree = one `GENOME_AGENT_ID`. Boards, feed and claims live in the **main worktree** (the
coordination home) wherever you run the commands from; code stays isolated in your worktree.

```bash
export GENOME_AGENT_ID=<agent id>   # identity for claims/feed — one agent = one worktree
wt switch -c <branch>               # your isolated checkout
genome wake                         # orientation + inbox — works inside a worktree
genome claim <item>                 # flock-guarded across ALL worktrees of this repo
# … work …
genome done <item> done --evidence <path>
wt merge main                       # squash, rebase, merge, cleanup
```

Commit board/feed changes from the main worktree (`genome close` there); `wt merge` never touches
them. Register claims (`claim-register`) and register transitions are main-worktree work.
"""
    return f"""# AGENTS.md — the entry contract

Orientation, the gate, and **which document owns which question**.
Start every session with `genome wake`; find an answer with `genome ask "<question>"`;
end every iteration with `genome close`.

## What this project is

(one paragraph)

## Architecture

(how the pieces fit together: the parts, what each is for, and how they connect.
The card's `architecture` class points here until a repo names a different owner.)

## Gate

```
{gate or "(declare the build/test gate in genome.toml [core] gate)"}
```

## Routing table — which document answers what

| question | answer lives in |
|---|---|
{table}
{wt}
## Rules

1. One owner per question; amend the owner, never add a second.
2. Every document has a mutability class; append-only files only gain lines.
3. Nothing is deleted: superseded → `genome archive --reason`.
4. Terminal states name their evidence; numbers cite the artefact they came from.
5. Operator feedback amends its owner doc or record in the same session (`genome q rule ... --applied`).
"""


INTENT_TPL = """# Intent

<!-- seed:unfilled -->
`genome seed --reviewed` clears each marker below once the statement behind it is
project-specific and evidence-backed. Until then this document is a scaffold: an
arriving agent must treat every line as a question, never as an answer.

## Outcome

One paragraph: who this is for and the change it produces for them. Name the user, not
the technology.

## Non-goals

What this project deliberately does NOT do, and why. A non-goal stops scope creep from
reading as an oversight.

## Acceptance claims

| ID | Claim | Observable result |
|---|---|---|
| AC-1 |  |  |

One row per outcome that must be true. Each row names a result a person or a command
can observe. `docs/ARCHITECTURE.md` § Verification map maps every ID here to the
invariant and the check that proves it — an AC with no map row is an unfalsifiable
claim and the lint names it.

## Decision boundaries

What an agent may decide alone, and what belongs to the operator. Default boundary: an
agent proceeds on a reversible interpretation recorded as an assumption; the operator
decides anything irreversible, externally visible, credential-bearing, or a choice
between materially different product behaviour.

## Assumptions

What is currently assumed rather than known, and what would retire each assumption.
"""

ARCHITECTURE_TPL = """# Architecture

<!-- seed:unfilled -->
The current design model, not a claim that the code conforms to it. Where
implementation and this document disagree, the disagreement is a finding: amend this
document or the code, and say which in the worklog.

## Components

| Component | Owns | Never does |
|---|---|---|

## Invariants

What must always hold, stated so a check could fail if it did not.

## Failure domains

How this system breaks, what a failure looks like from outside, and what it does
instead. Enumerate before mitigating.

## Verification map

| Claim | Invariant | Check | Evidence path |
|---|---|---|---|

One row per acceptance claim in `docs/INTENT.md`. A check is a command that runs or a
scenario that was exercised; an evidence path is where its result is readable.

## Surfaces

Which observable boundaries this project has (`genome init --surface` records them)
and what proves each one.
"""

# The runbook template the scaffold already carries answers environment traps. The seed
# asks the one thing a generated command list cannot: what this project can actually
# do, and with what tools, including the ones that are absent.
RUNBOOK_SEED_TPL = """# Runbook

<!-- seed:unfilled -->

## Commands

| Task | Command | Traps |
|---|---|---|

## Capabilities and tools

What this project provides and consumes, and the tool that does each. A declared
capability with no command that proves it is a claim, not a capability.

## Not available here

Tools, credentials, or environments this project needs but this machine lacks. Naming
the gap is what keeps a skipped check from reading as a passing one.
"""

REGISTER_TPL = """# TODO — the register

One row per work item; rows update in place, verdicts append — never delete.
`genome status <id> <state> --evidence <path>` is the supervised transition.

| id | status | item / verdict | notes |
|---|---|---|---|
"""
ENTRY_TPL = """# Entry — what a fresh agent does, in order

1. `genome wake` — state, resume point, operator questions, jobs, health in one call.
2. `genome ask "<question>"` — the one section that answers it; read that range only.
3. Before work that touches a decision: `genome rec recon <keywords>` (prior art).
4. End of iteration: `genome close`.

**Stop and ask the operator** (record it with `genome q add`): (list the decisions that belong to them)
"""
STATE_TPL = """# State

Current snapshot only (no history: that is the worklog). The first `## ` block is
what `genome wake` shows.

## State — (date)
"""
RUNBOOK_TPL = ("# Runbook — exact commands, environment traps\n\n| task | command | traps |\n|---|---|---|\n"
               "| refresh the generated zones (counts, indexes, views) | `genome emit` | "
               "stale until re-run: a generated zone shows old counts after entity writes, and hand-editing one is E006 |\n")
CLOSED_TPL = """# CLOSED — tried and rejected

Append-only. An entry names the item, the verdict, the measurement that killed it
(a path), and the re-open condition. Re-proposing needs new evidence.
"""
WORKLOG_TPL = "# Worklog\n\nAppend-only: `genome log \"<entry>\"`, one per unit of work.\n"
ASKS_TPL = """# Operator questions and rulings

`genome q add "<question>"` · `genome q rule Q1 "<ruling>" --applied <owner path>`.
A ruling is done only when its owner doc or record carries it.

| id | asked | status | question | ruling | applied |
|---|---|---|---|---|---|
"""
RECORDS_TPL = """# Records — decisions (AD) and regressions (RG)

Generated zones below are written by `genome rec emit`; never hand-edit them.
Topic → governing record notes go above the zones.
"""
HYP_TPL = """# Hypotheses — what was tested, and what was found

`genome hyp add "<hypothesis>"` · `genome hyp verdict H1 rejected --evidence <path> --reopen "<condition>"`.
Statuses: open testing accepted rejected parked. A rejection names what would re-open it.

| id | status | hypothesis | verdict | reopen-if |
|---|---|---|---|---|
"""
QUAR_TPL = """# Quarantine — figures that must never be quoted as current

Backtick each figure exactly as it appears; `genome lint` fails when one reappears on a surface.

| figures | where they appeared | why invalid | invalidating record | date |
|---|---|---|---|---|
"""
PREREG_TPL = """# Pre-registrations — confirmatory specs frozen before the run

`genome prereg freeze <spec>` records the hash; lint fails if the spec changes afterwards.

| date | spec | sha256 | head | note |
|---|---|---|---|---|
"""
EVIDENCE_TPL = """# Evidence store

Numbers are written here by tools, never by hand. Docs cite a file path, not a
transcribed value. Each artefact names its run, inputs and code version.
"""
MAP_TPL = """# Ownership map — every active doc, the question it owns, its status

Status: LIVE (current truth) · EVIDENCE (dated measured verdict) · PLAN-ACTIVE.

| File | Status | Owns | Not for |
|---|---|---|---|
"""
# The readme genome.toml maps as a role but no scaffold wrote until 2026-11-03. Kept short on
# purpose: it is a door, and a door that is worth reading is the whole product. A real repo
# replaces this in the first commit; what matters is that `[docs] required = ["README.md"]`
# has a file to check on the day it is declared. AGENTS.md stays the agent-facing contract
# and never links out to this one as though it were a substitute. Deliberately under any
# plausible `[docs] max_lines`, so W651 ("long, no table of contents") cannot fire on it.
# The docs pointer names the ENTRY page, which `core` always writes. Pages a module
# scaffolds (`docs/OUTLINE.md`, the ops ownership map) are linked by `cmd_init` only when
# that module is on, because a stub that links a file the config has not created is the
# same defect the E653 half of this change repairs.
README_TPL = """# {{NAME}}

One paragraph: what this is and who it is for.

## Install

## Usage

## The docs

The documentation set lives in `docs/`, and its entry point is
[docs/handoff/README.md](docs/handoff/README.md) — that page says which file answers which
question, so it is the one to read before any other.
"""
FEED_TPL = """# Agent feed

Append-only. `genome post "msg" --wf <wf> --to <agent>`; `genome feed --to <you>`.
"""
WF_TPL = """# Workflow: {{WF}}

`genome wf add {{WF}} "item"`, `genome claim <id>`, `genome done <id> done --evidence <path>`.

| id | status | item | claim | verdict |
|---|---|---|---|---|
"""
PLAN_TPL = """# {{TITLE}}

Dated-frozen: published `{{DATE}}`. A plan that changes is a new plan (or declare it
in genome.toml `core.living_plans` and keep a 'Resume here' section).

## Mechanism

## Gates / success criteria

(fixed before the run)

## Cost
"""
AUDIT_TPL = """# {{TITLE}}

Dated-frozen: audited `{{DATE}}`; findings mark verified vs asserted.

## Scope

## Findings

- **[verified/asserted]** finding — evidence or basis
"""
AD_BODY = """# {{ID}}: {{TITLE}}

{{MODE}}

## Context

## Decision

## Consequences
"""
RG_BODY = """# {{ID}}: {{TITLE}}

{{MODE}}

## Symptom

## Root cause

## Law

## Detection
"""


