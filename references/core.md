# core.md — the always-on roles and their mechanics

Contents: roles · mutability classes · register · plans (dated and living) · worklog forms · archive forms ·
operator questions and rulings · generated zones · budgets · wake / ask / close internals · outward pair

## Roles (default paths; `genome.toml [paths]` remaps any of them)

| Role | Default path | Class | Owns the question |
|---|---|---|---|
| agents | `AGENTS.md` | current | what is this, what is the gate, which doc answers what (routing table) |
| state | `docs/handoff/STATE.md` | current-snapshot | where the project stands right now |
| entry | `docs/handoff/README.md` | current | what a fresh agent does, in order; what to stop and ask |
| register | `TODO.md` | rows update, verdicts append | what is left, and what was decided about each item |
| plans | `docs/plans/` | dated-frozen, or living (below) | how we will do X |
| audits | `docs/audit/` | dated-frozen | what was checked, what was found (verified vs asserted) |
| ledger | `docs/kb/CLOSED.md` | append-only | what was tried and rejected, with the re-open condition |
| worklog | `docs/kb/WORKLOG.md` | append-only | what happened, unit of work by unit of work |
| asks | `docs/kb/ASKS.md` | rows update | what we asked the operator, and what they ruled |
| runbook | `docs/RUNBOOK.md` | current, surgical edits | exact commands, environment traps |
| archive | `docs/archive/` | write-once | superseded history, findably |
| readme / docs | `README.md`, `docs/` | current | the outward pair: audience questions and depth |

One role sits outside every module: `third_party_licenses` → `THIRD_PARTY_LICENSES.md`.
It exists so a repo that ships a binary or a vendored engine can keep the licences and
NOTICE beside the artifact at the root — `init` does not scaffold it and `doctor` does
not require it, but `[paths]` can remap it and the file is already a legal root file.

**State holds no history.** Its first `## ` block is the current snapshot, and it is what `wake` prints. Older
snapshots go to the worklog or the archive. A state page that accumulates dated blocks has become a log, and its
"current state" is whichever block an agent reads first.

## Register

`| id | status | item / verdict | notes |`, with statuses `open in-progress done rejected blocked`.

The only sanctioned transition is `genome status <id> <state> --evidence <path>`. It appends
`→ [date] \`path\` — verdict: …` into the item cell; it never rewrites. Rows are never deleted: a closed row is
the project's memory of what was decided.

A repo whose register lives elsewhere (for example a plan's gap register) maps it `native:<note>`.

A register inside a larger document is `register = "path.md#Heading"`: only the table under that heading is the register (a legend table elsewhere in the file is not).

## Plans: dated or living

- **Dated** (default): `genome plan "<title>"` mints `docs/plans/YYYY-MM-DD-slug.md`, which is frozen at
  publication. A changed plan is a new plan, and the old one is archived. Two live plans with overlapping titles
  give W006.
- **Living**: list it in `core.living_plans`. Its phase rows move as work lands. Its contract:
  - It has a **"Resume here"** section, as a heading or a `**Resume here…**` lead line (`core.resume_heading`).
    The section holds the order of work, the in-flight state and the entry points of the next phase. `wake`
    prints it when `core.resume = "<path>#Resume here"`. W012 fires when it is missing.
  - When a section becomes history, it leaves: `genome archive <plan> --section "<heading>" --reason "…"` moves it
    to the archive and leaves a one-line pointer. The heading must match exactly one heading (headings inside
    code fences do not count), and the section holding the Resume block is refused, because its
    sub-sections would move with it. A heading still saying "superseded" gives W011.
  - It carries a byte budget in `core.budgets`, because a living plan grows by stacking outlines unless something
    pushes back.

## Worklog forms

- `worklog_form = "file"`: `genome log "<entry>"` appends `- **ts** — entry` to one file.
- `worklog_form = "numbered"`: the worklog role is a directory of `NNNN-YYYY-MM-DD-slug.md` session files.
  - `genome log "<title>" [--body … | --body-file notes.md | --body-file -]` creates the next number and
    regenerates the index zone (`INDEX.md`, zone `worklog`; E015 when stale, `genome emit` repairs it).
  - Numbering is flock-guarded with exclusive create, so two sessions logging at once never share a number.
  - A duplicate number is E014: rename one with a suffix (`0346b-…`).
  - Entries are append-only: `doctor` flags a removed line or a deleted entry over the last
    `core.append_window` commits (default 10) and in the working tree. A rename is allowed; the index is
    generated and exempt.
  - `wake` names the latest file. Read the index only when searching history; `ask` is usually cheaper.

A worklog entry records what happened and why: readings with their evidence class, the method review, the records
it changed. Decisions themselves live in records; the worklog cites them.

## Archive forms

- `archive_form = "flat"`: the file moves to `docs/archive/`, a tombstone stays at the original path, and a row is
  added to `INDEX.md`. Suits small repos.
- `archive_form = "generations"`: the file moves to `archive/<generation>/<original path>`, and a manifest row is
  added to `archive/<generation>/README.md` (`| file | superseded by | reason | date |`). No tombstone is left in
  the active tree; `archive` prints every live reader so you relink them in the same commit. Suits large repos,
  where tombstones would clutter the home base.

W007 fires for a file missing from its manifest, or once for a generation with no manifest at all.

## Operator questions and rulings (`asks`)

`| id | asked | status | question | ruling | applied |`, with statuses `open ruled withdrawn`.

```bash
genome q add "Hold back 61 symbols as a holdout?"                    # Q4 open
genome q rule Q4 "Released: breadth beats the holdout" --applied docs/plan.md core/decisions/AD-031-....md
genome q apply Q4 --applied sub-systems/x/notes.md                   # more owners later
genome q list --open
```

| Code | Fires when | Why |
|---|---|---|
| W014 | a question has been open more than `core.ask_days` (3) | it is re-asked or withdrawn, never silently lost |
| W013 | a ruling has no `applied` path | the feedback has not yet reached its owner |
| E013 | an applied path is missing | the ruling cites an owner that does not exist |

`wake` shows both open questions and unapplied rulings.

## Generated zones

```
<!-- genome:zone PLACEHOLDER sha=XXXXXXXXXXXX -->
…generated body…
<!-- genome:end PLACEHOLDER -->
```

The sha covers the body. When the body no longer matches it, someone hand-edited the zone: that is E006. Fix the
source and re-emit. The zones genome writes:
- records `records` and `idmap` (`genome rec emit`);
- `worklog` (numbered form).

A new zone is appended at the end of its file, unless the file holds a placeholder line
`<!-- genome:zone NAME -->`: the first emit replaces it in place, so a zone can sit under its own heading.

Zone names for `records.zones`: `records` (both tables), `decisions`, `regressions` (a Severity column when the
records carry one) and `idmap`. A whole generated file is a short header plus one zone.

Other emitters run from `genome close` through `core.emitters`. Since the kernel
v2 close hardening they are **argv, never a shell string**: the v2 form is an
array of argv arrays (`emitters = [["cmd", "arg"], ...]`), a legacy string entry
is `shlex.split`, and `shell=True` is gone outright. An entry that is not runnable
argv — a scalar, an unbalanced quote — or a declared no-op (`true`, `:`,
`exit 0`) is an `E040` finding at close, not a silent pass.

## CI triggers are operator-owned

GitHub Actions minutes on private repos are metered, and an agent's bare `git push`
must never be what spends them. The fleet rule (operator ruling, 2026-12):

- **Agents never create or push version tags and never dispatch workflows.** A `v*`
  tag push, a `workflow_dispatch`, a GitHub release — those are release actions the
  operator performs. An agent that needs a build says so and stops.
- **A workflow may only auto-fire on operator-caused events**: `tags:`-only `push`,
  `workflow_dispatch`, `workflow_call`/`workflow_run` chained off one of those,
  `release`, and issue/comment surfaces. `push` to branches, `pull_request*`,
  `schedule` and `merge_group` are automatic triggers — they run on every commit.
- `genome lint` enforces the shape: **W018** names any workflow that auto-fires.
  A repo whose CI genuinely gates every commit (or that is public and meters
  nothing) declares the exemption per file in `ops.ci_trigger_exempt`.

## Budgets

`core.budgets = { "AGENTS.md" = 60000, "docs/STATE.md" = 16000 }` (bytes; about 4 bytes per token). Over budget is
E016. The fix is always to move history out, or to replace prose with a pointer. Adding a summary is never the
fix.

W010 flags a listed doc over `core.toc_lines` (300) with no table of contents. `ask` still finds its sections,
but a contents line helps a human, and an agent reading by offset.

## wake, ask, close

- **wake** prints, in order:
  - the git line and the enabled modules;
  - the first `## ` block of state, capped at `core.wake_lines`;
  - the Resume-here section, or open register rows when no resume is set;
  - open asks and unapplied rulings;
  - `ops.jobs` output;
  - the last worklog;
  - the mention inbox (agents, with `GENOME_AGENT_ID` set);
  - open and testing hypotheses (research);
  - the doctor and lint counts.

  One call, a few kB. Its last line points to `ask`.
- **ask** builds a section index over:
  - every role file;
  - every doc the ownership map, agent contract or entry backticks;
  - living plans;
  - active records;
  - `core.ask_globs`.

  Sections longer than 30 lines are split at bold lead lines (or every 25 lines), so a hit is a narrow range; a
  chunk is never shorter than 5 lines (a lead keeps its first sub-points), and every lead merged into a chunk keeps
  its lead weight. Generated zones and archived files are never indexed: an emitted table answers nothing its
  source does not, and history is never doctrine.
  Chunks are scored by idf-weighted overlap with the question (section heading ×3, a chunk's bold lead ×1.5,
  body ×1, path ×1). Tokens are lightly stemmed (quote / quoted, acceptance / accept). Short identifiers with a digit (V1, H1, A28) are kept, and a record
  ID in the question pins that record. It prints `path:start-end § heading (n lines)`, then any routing-table rows
  whose question matches. `--show [N]` prints the best section.
- **close** does six things, then exits 2 if anything is red:
  1. emits the zones and runs `core.emitters` (argv arrays or `shlex.split`
     strings, `shell=False` — see above);
  2. lints (kernel v2: a `[contract]` module's `contract_close_findings` merge
     into this stream when present — `E038`-class unacked protected diffs stay
     errors only under `mode = "enforce"` without `--allow-unacked`, otherwise
     they print as advisories);
  3. scans for secrets (ops);
  4. runs `core.gate` — argv under the same contract as emitters; a declared
     no-op gate (`true`, `:`, `exit 0`) or non-argv value is `E040` even under
     `--no-gate`, because a gate that gates nothing is a config defect. An empty
     `gate` is the scaffold default and means "no gate";
  5. prints a judgement checklist: state updated? worklog written? changed records cited? plus the
     `core.checklist` items;
  6. prints the named-path `git add` line: every changed and untracked file (never a whole directory), shell-quoted,
     minus `core.never_commit`. A glob starting with `/` is anchored at the root (`/README.md` skips only the
     root README, not archive manifests); a glob without `/` matches the basename anywhere.

## Outward pair

- The **README** answers audience questions (what is this, how do I run it).
- **docs/** holds the depth the README links to.

W008 fires when a README heading and a docs page heading match. W009 fires when a docs page is reachable from
neither the README nor another page. Internal genome roles under `docs/` are exempt from both.

## Kernel v2 opt-in surfaces

Five `genome.toml` tables opt a repo into the v2 surface, each **presence-gated** exactly like
`[layout]`: the section existing adds its module to `cfg.modules`, `enabled = false` declares it
silently, `schema_version` stays `2`, and no init profile lists them. `genome init --v2` scaffolds
all five with safe defaults and never overwrites a declared section. The tables are `[contract]`
(protected surface + `Contract-Ack` state machine), `[structure]` (manifest↔tree drift, both
directions), `[admit]` (the append-only expiring `ADMITTED.jsonl` ledger plus hash-chained
`RECEIPTS.jsonl` and the T0–T3 trust vocabulary), `[memory]` (the memory-wire adapter, `enabled`
defaults `false`), and `[domains]` (declarative domain packs — data, loaded via `layout_loads`,
never executed). Per-key value validation lives in each module; `E017` rejects unknown keys.

The v2 verbs — `contract`, `structure`, `admit`, `trust`, `receipts`, `skill`, `memory`,
`domains` — are registered on the CLI and take `--json`, but each dies honestly until its work
package lands. `genome admin <area>` is a pure alias layer over the machine surfaces: every area
(`installs upgrade migrate state repo-id card federate resolve fleet kb hooks guard mcp serve
layout learn-queue skill-link wf claim unclaim claim-register done post feed label blueprint
index`) rewrites to the bare command, so flags and the `--json` contract are identical by
construction. New flags on v1 commands: `wake --intent --paths` (the opt-in wake card),
`verify --reviewer` (identity on the receipt), `close --allow-unacked` (the deliberate override
for an unacked protected diff under `[contract] mode = "enforce"`), and `init --v2`.

**Honest enforcement clause (verbatim-frozen, SA4 ADR-001):** the contract's layers are labeled
by what they actually stop —

| layer | stops | does NOT stop |
|---|---|---|
| L0 guard step | ordinary Write/Edit tool calls on protected paths | `Bash` `python -c`, `sed -i`, env-var spoofing of `GENOME_*`, hosts without hooks |
| L1 lint/close | committing through genome's own gates | `git commit --no-verify`, non-genome workflows |
| L2 pre-commit/CI | any commit touching protected paths **in a repo where the hook/CI is installed and branch protection requires it** | local `--no-verify` (CI still catches on push), forks without CI |

`[contract] mode` moves the guard decision and the close gate, never the code letter: `enforce`
→ guard DENY + close red on unacked protected diffs, `warn` → guard WARN + close advisory,
`ci` → guard silent while lint/CI still fire. The only non-agent-spoofable layer is remote CI +
branch protection, and this table says so.

**Threat boundary, stated plainly:** the `Contract-Ack:` trailer and the `docs/kb/ADMITTED.jsonl`
approval chain are *unkeyed* — a hash chain proves rows were not edited after the fact, but anyone
who can write the repo can append a well-formed row or forge a trailer, so the pair is a
tamper-*evident* honesty guardrail, not a cryptographic boundary (the chain now fails closed on
breakage, which catches sloppy tampering, not a determined forger). Two more honest limits: the
pre-commit hook's inline `python3 -c` matcher is a heuristic port of the `gmatch` dialect — the
fast path, with `genome contract status`/`paths` the source of truth — and it never sees edits
delivered outside git (a `python -c` or `sed -i` write staged later is still caught at commit,
but the guard's PreToolUse step is regex-shaped and a determined `Bash` payload can slip its
heuristic, F6). Non-spoofable enforcement therefore lives outside the repo's write access:
protected-branch PR review (a CODEOWNERS entry on the protected paths) plus this repo's
`genome-contract` CI workflow as a required check — which is why its lint step runs enforcing,
never `--advisory || true`.

## Extensions — repo-local checks behind an explicit trust flag

`[extensions]` names `.py` files inside the repo that may add findings the kernel does not own —
a domain gate, a bespoke register check — so a repo does not have to fork the CLI for them.

```toml
[extensions]
lint_module = "scripts/genome_ext.py"   # optional: lint(ctx) -> iterable of "X### ..." strings
wake_module = "scripts/genome_ext.py"   # optional: wake(ctx) -> dict, merged into wake's doc
```

**Nothing runs by default.** A declared module executes only when `GENOME_ALLOW_EXTENSIONS=1`
is set for that invocation — a committed `genome.toml` alone can never turn repo-local code on.
Without the flag, `lint` emits one W021 naming what was skipped; `wake` adds nothing.

When trusted, the path must be repo-relative, end in `.py`, resolve inside the repo root, and
escape no symlink; `ctx` is a read-only dict (`root`, `repo`, `version`, `config_get`).
`config_get(section, key)` is the live `cfg.get` — a **read-only accessor by contract**:
it returns the configured value, and a trusted module must not use it (or anything else
in `ctx`) to mutate genome's config mid-run; extensions read the repo, they do not write
through genome. A module
that fails to load, raises, or returns the wrong shape is one E023 — never a crash, never a
silent pass. `wake(ctx)` output lands under `extensions.<path>` in `wake --json`/`--compact`
and as an `## EXTENSIONS` block in text wake.

pioneer-qf's domain checks map onto this as: `rg092_gate` → `lint(ctx)` returning its E-code
findings (its `research.artefact_globs` data stays declarative config upstream needs nothing
for), `prereg_gate_criterion` → `lint(ctx)`, and the wake `frontier`/`open_cycles`/`untouched`
fields → `wake(ctx)` returning them as a dict.
