---
name: project-genome
description: "Sets up, adopts and runs a project's knowledge genome: documentation roles with mutability classes plus a stdlib genome CLI (wake/ask/close) for token-efficient agents, covering decision/regression records, research evidence, housekeeping gates (dead links, secrets, budgets) and parallel-agent claims. Also owns README/docs generation and validation, the cross-platform installer suite, and GitHub repo surface (About, topics, sponsorship, licence). Use whenever setting up or rescuing project docs, a KB, handoffs, worklogs or ADRs, consolidating records, resuming after compaction, migrating off kb/kb.toml, or writing/auditing READMEs, docs sites, or one-line installers."
---

# project-genome

Project knowledge fails in a few predictable ways:
- two documents answer one question and drift apart;
- a document has no declared mutability, so state rots, ledgers get rewritten and frozen evidence gets edited;
- nothing routes a question to its owner, so agents read everything.

Research projects add more:
- a number in a doc stops matching the artefact that produced it;
- an invalidated figure keeps being quoted;
- feedback from the operator never reaches the record it should change;
- every session spends a fifth of its context just re-orienting.

The genome prevents these with **roles that have owners and mutability classes**, and a CLI that checks them. It
also makes the cheap path the default one: `wake` to orient, `ask` to find, `close` to finish.

The CLI is `scripts/genome`: one file, stdlib only, Python ≥ 3.11. It finds the project root by walking up for
`genome.toml`, or for a legacy `kb.toml`, which it reads unchanged. `scripts/test_genome.py` is its self-check (independent cases; `python3 scripts/test_genome.py [case]`). The source is `src/NN_*.py`; `python3 scripts/build.py` concatenates it into `scripts/genome` byte for byte, so edit `src/` and rebuild.

## Contents

- [Modules: pick what the project's complexity needs](#modules-pick-what-the-projects-complexity-needs)
- [Blueprints: a knowledge base for any purpose](#blueprints-a-knowledge-base-for-any-purpose)
- [The outward surface: docs, installers, repo metadata](#the-outward-surface-docs-installers-repo-metadata)
- [The laws (what the checks enforce, and why)](#the-laws-what-the-checks-enforce-and-why)
- [The agent loop](#the-agent-loop)
- [Command map](#command-map)
- [Remediation classes: what an agent may do about a finding](#remediation-classes-what-an-agent-may-do-about-a-finding)
- [The round measures itself](#the-round-measures-itself)
- [The transients register: what happens to a dated plan afterwards](#the-transients-register-what-happens-to-a-dated-plan-afterwards)
- [The project contract: what an arriving agent reads before it can act](#the-project-contract-what-an-arriving-agent-reads-before-it-can-act)
- [Cold start (new repo)](#cold-start-new-repo)
- [Adopting an existing repo](#adopting-an-existing-repo)
- [When not to use it](#when-not-to-use-it)
- [References (read only the one the task needs)](#references-read-only-the-one-the-task-needs)

## Modules: pick what the project's complexity needs

| Module | Turn it on when | Adds |
|---|---|---|
| **core** (always) | any project that outlives one session | agent contract, state, entry, register, plans/audits, worklog, archive, runbook, operator questions and rulings (`q`), the project contract (`seed`), generated zones, byte budgets, `wake` / `ask` / `close` / `doctor` |
| **records** | decisions or paid-for lessons must be citable forever | AD / RG records: `rec recon` → `rec new` (prior art first), `rec amend` (dated amendment sections), `rec supersede/merge/retire` with an emitted ID map |
| **research** | numbers are produced by experiments and quoted in docs | evidence classes on every figure, quarantine register, hypotheses with verdicts and re-open conditions, frozen pre-registrations, `figure` (propagation check) |
| **ops** | the repo is big enough to rot quietly | ownership map completeness, dead links across docs, unreachable code, tracked bulk, secret scan of diffs, running-job edit guard, jobs in `wake` |
| **agents** | more than one agent works at once | per-workflow boards with flock-guarded claims, the agent feed and mention inbox |
| **outline** | an arriving agent needs the stack, not the story | a `stack` zone in `AGENTS.md` derived from the tree (language, size, gate, deps, wiring) + `docs/OUTLINE.md` for the prose; `outline` emits, `outline-check` gates |

Not modules, available in every repo: **blueprints** (ready-made and custom knowledge bases: `references/blueprints.md`), **kinds** (declare your own entity types with lifecycles and typed relations: `references/kinds.md`), the **index and graph** (`ask --index`, `graph`, `place`), and **federation and drift** (`card`, `federate`, `ask --all`, `covers`/`verified`, `upgrade`: `references/federation.md`).

Two presence-gated opt-ins sit beside the modules: a `[layout]` table turns on the topology guardrails (E031–E035/W031 — `genome layout allow|list|check`, and `guard` step 7 shares the same verdict), and a `[skills]` table turns on the zero-LLM skill-debt gate (W032 warn / E036 error) plus the learn queue (`genome skill-link` anchors `docs/skills/LEDGER.jsonl`; `genome learn-queue submit|list|validate|approve|reject|prune|tiers|receipts` stages proposals a human approves — nothing self-applies). Neither is in any init profile; both stay silent until declared. Five kernel-v2 opt-ins join by the same presence rule — `[contract]`, `[structure]`, `[admit]`, `[memory]` (off by default) and `[domains]` — with `genome init --v2` scaffolding all five and `genome admin <area>` aliasing the machine surfaces; the v2 verbs are registered but die honestly until their work package lands.

**Profiles** (`genome init --profile …`):

| Profile | Modules |
|---|---|
| `software` | core, records, integrity |
| `research` | core, records, research, ops, integrity |
| `team` | core, records, agents |
| `full` | all seven |

A module is added later by editing `[genome] modules` in `genome.toml`. Its checks and commands then switch on;
`genome modules` shows what is on. Start with the smallest set that covers the project's real failure modes,
because every module adds checks someone must keep green.

## Blueprints: a knowledge base for any purpose

`genome init --blueprint <name|file>` installs a whole knowledge base (kinds with lifecycles, a playbook, routes,
a wake queue, views) on a new or existing genome, enforcing who may decide what (`human_only`), what must be cited,
and what a retraction invalidates, on write rather than in prose.

| Blueprint | For |
|---|---|
| `mind-topology` | a private map of one mind: engrams, emotions, shadows, processes, complexes; loops and leverage by graph |
| `intersubjective` | several people's maps: attachment, transactional analysis, patterns; what crosses between maps (`--across of`) |
| `literature-research` | papers → verbatim claims → graded findings → testable hypotheses; Swanson gaps; retractions cascade |
| `ontology` | axioms → derivations → theses on a human-gated ladder; witnesses corroborate, never ground |
| `venture-pipeline` | ventures, pools, rounds, handoffs, and the claims a venture's own evidence must carry |

## The outward surface: docs, installers, repo metadata

The genome is the inside of the project. Three things sit between it and a
stranger, and this skill owns all three, because they are the same discipline
(one owner per question, claims traceable, nothing published that cannot be
re-derived) pointed at a reader:

| Surface | What you are asked for | Read |
|---|---|---|
| **Docs** — `README.md` + `docs/` | "write/rewrite the README", "audit my docs", "scaffold contributing", "split my README", "which docs framework" | `references/docs.md` |
| **Installer** — `install.sh`, `install.ps1`, harness wiring | "make it installable", "one-line install", "setup/bootstrap script", "wire this MCP server into my harnesses" | `references/installer.md` |
| **Repo surface** — About, topics, `FUNDING.yml`, `LICENSE` | "fix my repo descriptions/topics", "add sponsorship", or any new repo | `references/surface.md` |

`doc` and `install-script-creator` were standalone skills and are now references
here; the repo-surface rules were written here from the start. Same workflows,
same validation scripts, one entry point. The depth is unchanged and lives under
`references/docs/`, `references/installer/`, `scripts/docs/` and
`assets/installer/`.

**A repo that declares nothing personal lands in it needs that checked, and a
pasted example is the usual leak.** A secrets scan looks for credentials, so a
design record that quotes the operator's real rows to explain a mechanism passes
every gate while carrying exactly what the rule forbids. Before the round closes,
grep the records you wrote for the live values you quoted — titles, names, ids —
replace them with placeholders, and re-grep for the id pattern as well as the
names. Why: the rule is about the repo's contents rather than about credentials,
so the scan that enforces secrets is silent on the case that actually recurs.
**A green gate is evidence only for the checks it actually ran.** Before reporting
one, confirm which families are enabled and which are suppressed, and why: a
suppression keyed on a condition of the tree — an overlay marker, a legacy flag,
an archived split — stays true after the condition ends, so the whole family is
silent while the gate still reports clean. Grep the linter for the predicate that
disables the family and test it against the present tree, then count the suppressed
findings separately and say so.

The boundary between docs and the genome is `references/docs/project-genome-seam.md`:
state, worklog, records and evidence are genome roles; the README and `docs/`
are outward. `lint`'s W008/W009 fire when the two disagree. A README is still
the `readme` role even in a repo too small for a genome — that is the floor,
not an exemption.

Custom: `genome blueprint new <name> [--from base]`, edit, then `genome blueprint check <file>`, which drives the real CLI
through every kind, relation, state and taint edge and fails with the first step that broke. `blueprint list|show`
inspect. Subjective blueprints are `privacy = local`: `close` refuses with a git remote. Read `references/blueprints.md`
before authoring one, and a blueprint's own playbook (`docs/playbooks/<name>.md`) once before using it.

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
   expectation. Docs cite the artefact path rather than retyping the number. **A row that
   names a guard test cites it, so grep the tree for that test before writing the row** — a
   gate that checks the name resolves fails the row rather than the claim, and a row naming a
   test nobody wrote is the same unfalsifiable verdict in another form. **Record a defect in
   the round that found it**, because a defect carried forward to a later ledger is
   indistinguishable from one never found, and only that round's objective will ask for it.
   **Make the correction in the same round, in place** — a note that a correction is
   owed leaves the record contradicting itself, which is the same unfalsifiable claim
   in prose, and a later reader cannot tell an unmade correction from a retraction
   that was never needed.
5. **Feedback reaches its owner the same session.** `genome q rule Qn "<ruling>" --applied <owner path>`. A
   ruling with no applied path is a warning on every lint, because unapplied feedback is how the same mistake
   comes back.
6. **Prior art before a new record.** `genome rec recon <keywords>` shows the records and owner sections that
   already cover the topic. `rec new` refuses without a fresh recon token and an `--orthogonal` reason. Most
   lessons belong as an amendment to an existing owner.
7. **Cheap to read.** Entry surfaces carry byte budgets. Big docs are reached by section through `ask`, never
   read whole. History moves out of state into the worklog and archive. Every file an agent opens costs context
   and can mislead it. **A budget the corpus sets is discovered, not guessed.** Before authoring a value into a field
   that already holds a body of work — a mission, a summary, a title — measure the existing values' range and
   land inside it: the convention is visible in one query, and an out-of-range value is refused on create or
   quietly rewritten to fit.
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
9. **A superseded model reaches every surface that mints or checks instances, and no further.** When a decision replaces a model, the template that seeds new instances still carries the old one until someone edits it — the record's own consequence names that template, so treat a stale seed as a real gap rather than a cosmetic one, and change the seed and the copy already applied from it in the same change, because the two are held byte-identical and a one-sided edit fails the check that binds them. A dependency vendored under a checksum pin is the one surface you cannot edit: put a new check in the consuming project's own pack, since the pin exists to overwrite local changes on the next re-vendor. Why: a record read afterwards justifies a choice, while the seed and the pack decide what the next instance and the next run actually do, so a decision that stops at the record leaves the drift it was meant to end.

## The agent loop

```bash
genome wake                       # one call: state top block, Resume-here, operator asks, jobs, inbox, health
genome ask "how is the funnel cache keyed"     # → path:lines § heading; read only that range
genome ask "..." --show           # print the best section directly (60 lines)
# … work …
genome close                      # emit zones, lint, secret scan, gate; prints the judgement items and named paths
```

These replace the habit of reading AGENTS.md, then PROGRESS, then the plan, then INDEX, then the latest worklog in
full. On a large R&D repo that habit costs about 50k tokens per cold start; `wake` is about 2–4 kB. Read
`wake`'s pointers, then `ask` for anything else.

`close` does not commit. It prints `git add -- <paths>` with the `core.never_commit` globs left out, so the
commit stays deliberate and uses named paths. It exits 2 on any of:
- a lint error;
- a secret value in the diff (the value is never printed);
- a failed gate.

## Command map

| Module | Commands |
|---|---|
| core | `init [--surface N]` `modules` `lint [--only M] [--code C…] [--all]` `remediate [--json]` `seed [--reviewed]` `doctor` `emit` `wake [--write\|--full\|--compact]` `ask` `context [--path F\|[:A-B]] [--budget B] [--for N] [--index]` `close` `--version` `handoff [--write]` `status <id> <state> --evidence p` `plan` `audit` `archive [--section H] [--generation G] [--by owner]` `log "<entry>"` `q add\|rule\|apply\|withdraw\|list` `state migrate` `repo-id` |
| records | `rec recon <kw…>` `rec new ad\|rg "<title>" --recon T --orthogonal "<why>"` `rec amend ID --title --reason --body` `rec supersede ID --by ID` `rec merge IDs --into ID` `rec retire ID` `rec list [--all]` `rec show ID` `rec emit` |
| research | `figure <value>` `quarantine <fig…> --why` `hyp add\|verdict\|list` `prereg freeze <spec>\|check` `falsify <id>` |
| ops | `secrets` (plus the ops lint gates) |
| integrity | (no commands: it adds the app/docs/dir lint checks under `--only integrity`) |
| agents | `wf new\|add\|list` `claim` `done` `unclaim` `claim-register` `label` `post` `feed` |
| kinds | `kinds` (the declared kinds and their counts) `overview` (derived per-section digest) `new <kind> [--link rel=ID] \| --batch F` `move <id,…> <state>` `set` `link`/`unlink` `show <id,…>` `find <kind> --where` `view <name>` `impact <id> [--to S]` (preview a cascade) (all with `--json` where useful) |
| blueprints | `init --blueprint N` `blueprint list\|show N\|[--playbook]\|new N\|[--from B]\|check [N]` |
| index, graph | `index [--rebuild]` `ask --index` `graph neighbors\|path\|hubs\|cycles\|bridges\|gaps` `graph install\|update\|check-update\|status\|rollup` `place "<text>"` `atlas [--path P] [--depth N]` |
| runtime (opt-in) | `guard --json [--enforce]` `guard install --host H [--apply]` `mcp` (11 read-only tools) `serve` `hooks install [--apply]` |
| layout, learn (opt-in) | `layout allow\|list\|check` `skill-link` `learn-queue submit\|list\|validate\|approve\|reject\|prune\|tiers\|receipts` |
| federation | `card` `federate` `ask --all` `resolve repo:<n>#<class>` `verify <doc> --reviewed` `upgrade [--apply]` `migrate` |
| outline | `outline` `outline-check` |
| estate | `installs list\|verify\|register\|unregister\|scan\|relocate [--dry-run]\|upgrade` `kb list\|show\|lint` `fleet list\|upgrade\|lint` |
| transients | `tadopt <path> [--status S] [--target P] [--nothing-durable W] [--evidence E]` `transients list\|lint` |
| typology | `compile [--check\|--dry-run]` `categorize [--dir D] [--apply\|--dry-run]` `budgets [--all]` `archive [--apply\|--dry-run\|--rollback ID]` |
| kernel v2 (opt-in) | `contract status\|propose\|amend\|paths\|install-hook` `structure check\|map\|sync` `admit add\|list\|resolve\|migrate-v1` `trust <target>` `receipts record\|list\|verify` `skill new\|link\|search\|submit\|list\|validate\|approve\|reject\|prune\|tiers\|receipts` `memory status\|bank\|grounding` `domains list\|show\|detect\|apply\|validate` `admin <area>` — each v2 verb dies honestly until its WP lands; `admin` rewrites to the bare command |

`--json` is on `ask`, `lint`, `remediate`, `doctor`, `rec list`, `new`, `show`, `find`, `graph`, `place`, `atlas` and `card`: one compact document, ids and line ranges, for piping. `wake` has two machine forms of its own document: `--json` (one parseable line) and `--compact` (dense `key=value` lines, no braces).

Lint prints at most 5 lines per code, with a count of the rest, because the output is read by agents. Every code
and its fix is in `references/lint-rules.md`.

A `--code` filter that matches nothing prints one note, because a typo'd or retired code in a gate makes the gate
weaker in silence — the one failure a gate must not have. This repo's own `core.gate` carried eight stale codes
that way until the note existed to catch it.

## Remediation classes: what an agent may do about a finding

`remediate` joins the live findings to a class per emitted code and prints the action that class permits,
grouped with counts and each group's standing instruction — read-only, it changes nothing. The classes split
into the ones an agent may act on (archive the document, which deletes nothing and is reversible; repair the
pointer and re-lint; add the missing text) and `X`, propose only, because the action would create an assertion
no artefact backs.

Three rules make that table safe to grow:

- **An unclassified code classifies as `X`.** A check added later without a classification cannot acquire write
  authority by being forgotten — the worst it can do is ask. Default the other way and every new lint code is
  silently armed.
- **Keep the table in the CLI, beside the code that emits the finding.** The class is a property of the code,
  and the codes are defined where the checks emit them; a copy in an agent prompt or a skill drifts silently and
  grants permission the table never gave.
- **Guard every surface the command prints, not just the machine-readable one.** A command that renders both a
  human-readable table and a `--json` document has two gates to enforce and two places to enforce them; the text
  renderer is the one a person reads and the one usually left without a test. Find both renderers before adding
  a rule, and assert the text output's markers and ordering directly — a guard that exists only in the JSON
  path is a guard with a hole in it.

Add a code and its class in the same change, then re-run `remediate` on a repo with live findings and read the
per-class counts before acting on any of them.

### The round measures itself

A remediation round has an acceptance test — the targeted count fell and no new code appeared — and nothing
measures it. So snapshot the finding multiset at the point the round plans, re-derive it when the round closes,
and write one `remediation` row carrying `before`, `after`, `cleared`, `introduced` and `changed`.

A code in `introduced` is a regression, not progress: set `rejected` on the row and print it as a warning beside
the round's outcome. Why: the test lives in a prompt, so unmeasured it is asserted in prose and audited by
nobody, and a round that clears one code while creating another reads as a win in every narrative — the multiset
is the only place the trade is visible.

Keep the row one row per round, appended to the same durable record the rounds already write to, so the effect
of the loop is queryable rather than re-argued each session.

## The transients register: what happens to a dated plan afterwards

A dated plan or audit exists to answer one question. When the answer is in, its durable
knowledge belongs in the core documents — and until 2026-11-22 nothing tracked whether that
had happened. This tree held **15 dated files and 0 adoptions**, and no reader could tell a
plan that was still live from one whose findings had already been folded away.

`docs/kb/TRANSIENTS.md` is the register: one row per dated file, with the state it is in
and, for anything terminal, where its durable knowledge landed.

```bash
genome tadopt docs/plans/2026-01-01-x.md            # open: still live
genome tadopt docs/plans/2026-01-01-y.md --status archived --target docs/ARCHITECTURE.md
genome tadopt docs/audit/2026-01-01-z.md --status archived --nothing-durable "scratch survey"
genome transients list | lint
```

**The terminal gate is the whole point.** `archived` claims the durable knowledge has
somewhere to live, so it refuses without either `--target <path>` or
`--nothing-durable "<why>"`. A row with neither is a file deleted without saying what it
knew, and `--nothing-durable` is a real answer rather than a loophole — it is recorded as
evidence. Passing both is refused: they are two answers to one question.

**Two gates read it, and they ask different things.** `E020` is the lint — a dated file with
no row, a row naming a missing file, a terminal row with no disposition. It is a lint and
not only a mint gate because agents create files with their editor, not with `genome plan`.
`M017` is the mint gate — `genome plan` and `genome audit` refuse while any dated file is
unadopted, and the refusal names each file and the command that fixes it. `--force
--reason "…"` exists for a genuinely urgent mint, and the reason is printed so it lands in
the transcript rather than only in an exit code.

Why a register rather than a convention: a convention is followed until it is not, and the
failure is invisible — the file is simply there, and nobody asks what became of it.

## The project contract: what an arriving agent reads before it can act

A genome scaffold answers "what did this project decide and what happened". It does not answer the four
questions an agent needs *first*: what outcome the user wants, how the system is shaped, what capabilities
exist, and where work resumes. The **seed** is that layer, and it is declared rather than assumed.

```bash
genome init --surface cli --surface service   # declare what this project observably IS
genome seed                                   # scaffold docs/INTENT.md and the required sections
genome seed --reviewed                        # certify: [project] state = "seeded"
```

**Surfaces are declared, and the registry does not need to know the technology.** The built-ins are
`library`, `cli`, `service`, `web`, `agent`, `data`, `ops`, `knowledge`; each names one required section and
one probe. A project whose boundary is none of those declares its own:

```toml
[project]
surfaces = ["mobile"]

[project.custom.mobile]
docs = []
sections = ["Device boundary"]
```

`genome init --surface mobile` then works, and `lint` requires the section until the author writes it. An
*unknown* surface name is refused by name — `genome init --surface brain-implant` exits non-zero and says
so — because a declaration that satisfies nothing would report as satisfied, which is the silent gap this
module exists to close.

**Silence is the default.** A genome with no `[project]` declaration is a legacy repo, and no seed check asks
anything of it. That is deliberate, and it is what lets the 64 live repositories on one estate upgrade the CLI
without going red.

**Why a module and not more rows in `core`.** The questions belong to the project's own contract, not to
genome's memory spine, and a repo that has not opted in must be able to ignore the whole slice. It is a
module so the opt-in is one key rather than a migration.

The required sections are `docs/INTENT.md` (Outcome, Non-goals, Acceptance claims, Decision boundaries),
`docs/ARCHITECTURE.md` (Components, Invariants, Failure domains, Verification map), and `docs/RUNBOOK.md`
(Commands, Environment traps — satisfied by the `| task | command | traps |` table the scaffold already writes,
so the check is honest about the document the tool itself produces).

**`--reviewed` is the operator's assertion, not the tool's.** `genome seed` writes the skeleton;
`genome seed --reviewed` moves `[project] state` to `seeded`, which is what makes `lint` escalate from
"missing" to "stale" once the content drifts. Certifying a scaffold whose placeholders are still in place is
the one thing the tool cannot detect, so it is a human gate by construction.


Questions about the tree's own shape — "organize files", "clean up directory", "where should I put
this", "orphaned files at the root", "stray build artifacts" — are this module's class, and the
absorbed `workspace-lint` skill lives at `references/workspace-lint.md`: its `workspace-lint.yaml`
keys mapped to `[ops]` gates, and why `--fix` was deliberately not carried over.

## Cold start (new repo)

```bash
genome init --profile research     # genome on PATH (install.sh); never overwrites anything
# fill AGENTS.md (what this is + routing table), set [core] gate, then:
genome lint
```

The CLI lives on PATH, not in the repo: one install serves every project, and there is no vendored
copy to drift. (`scripts/genome` in *this* repo is the built artifact the installer ships — a repo
that adopts the genome does not need one.)

## Adopting an existing repo

1. `genome init --modules …`, or hand-write `genome.toml`.
2. Map each role to the path the repo already uses. A role owned elsewhere is mapped `native:<note>` (a
   repo-native mechanism owns it) or `overlay:<path>` (the operator's private overlay). The tooling defers to
   those and never writes them.
3. `genome lint --advisory`, then triage: keep one owner per question, archive the rest, relink readers.
4. Lint green before the first new record or verdict lands.

`references/adoption.md` covers:
- legacy `kb.toml` repos (they work unchanged);
- detaching from an external record CLI such as `arch`, importing its records and archive so the project depends
  on nothing outside itself;
- a worked research configuration.

## When not to use it

- Throwaway scripts, scratch dirs and single-session experiments.
- A repo with fewer than about 3 docs and no second agent: a README is enough. The README is still the `readme`
  role, and `lint` checks it against `docs/` (W008 / W009).

## References (read only the one the task needs)

| File | Read when |
|---|---|
| `references/core.md` | core role schemas, mutability, living plans, worklog forms, archive forms, asks / rulings, zones, budgets, wake / ask / close internals |
| `references/blueprints.md` | installing a ready-made knowledge base, or authoring a custom one; the four built in; the check |
| `references/kinds.md` | declaring kinds, relations (min / required_in / taint / default / symmetric / graph), the graph and index queries |
| `references/records.md` | writing, amending or consolidating ADs / RGs; ID map; immutable vs amendable mode |
| `references/research.md` | evidence classes, quarantine, hypotheses, pre-registration, evidence store, trial ledgers |
| `references/ops.md` | housekeeping gates and their configuration; secrets; running-job guard |
| `references/workspace-lint.md` | a working tree's declared shape: the `ops` layout gates, and the absorbed `workspace-lint` skill |
| `references/agents.md` | the parallel-agent protocol: identity, claims, feed, boards |
| `references/adoption.md` | adopting a repo, kb.toml migration, detaching from `arch`, worked `genome.toml` examples |
| `references/lint-rules.md` | every E### / W### code, what it means, the fix |
| `references/docs.md` | README / docs work: the four modes, the trust rules, validation, and the router into `references/docs/` |
| `references/installer.md` | install scripts: the six steps, the non-negotiable rules, and the router into `references/installer/` and `assets/installer/` |
| `references/surface.md` | About / topics / sponsorship / licence: the four fields, the writers that measure them, and the traps |
| `references/runtime.md` | the opt-in runtime surface: `guard` PreToolUse decisions and host adapters, `mcp`/`serve`/`hooks`, the cache-strict Graphify wrapper and gap-fill extractors |