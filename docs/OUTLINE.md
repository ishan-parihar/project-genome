# Outline — how this repo is put together

The reading order for a first look at the codebase. `INDEX.md` answers which doc owns
which question; this page answers what order to read them in, and what each part of the
CLI is for.

## The one rule

Every figure this CLI prints is read from a file, and every claim it cannot read it
refuses to make. A count that is not derived is a number someone typed once, and typed
numbers drift silently — the tree's own checks exist to make that impossible.

## How the parts wire

| Part | Concern |
|---|---|
| `src/00_head.py` | the module's own profile sentence and the banner every build writes |
| `src/01_constants.py` | the constants every module reads: roles, paths, stopwords, codes |
| `src/02_config.py` | `genome.toml` parsing, and the `E017` unknown-key check |
| `src/03_tables.py` | markdown tables, ids, and the `Guarded` flock every shared writer takes |
| `src/04_zones.py` | the `<!-- genome:zone -->` mechanism: write, read, blank |
| `src/04a_outline.py` | the `outline`/`outline-check` derived commands |
| `src/05_pointers.py` | the one backtick-pointer parser every check reads tokens through |
| `src/06_records.py` | records: prefixes, parsing, immutability |
| `src/07_worklog.py` | the append-only worklog and its index |
| `src/08_sections_ask.py` | section slicing, `ask`, `context`, and the authority weighting |
| `src/09_lint_checks.py` | the lint: the codes it emits and the fix each one names |
| `src/09b_integrity.py` | the integrity axis: app, docs, directories |
| `src/09c_remediation.py` | what each finding's class lets an agent do unattended |
| `src/10_doctor.py` | the health verdict `wake` prints |
| `src/11_wake.py` | the bounded one-call orientation |
| `src/12_close.py` | `close`: the gate, the checklist, the commit |
| `src/13_init.py` | scaffolding a new genome |
| `src/14_core_commands.py` | plans, audits, log, emit, status |
| `src/15_records_commands.py` | `rec`: recon, new, amend, merge, retire |
| `src/16_research_commands.py` | `figure`, `quarantine`, `hyp`: evidence and hypotheses |
| `src/16b_installs.py` | the install registry: verify, register, upgrade |
| `src/16c_kb_registry.py` | the fleet's knowledge bases |
| `src/16d_transients.py` | scratch files and their adoption |
| `src/17_agents_commands.py` | claims, the feed, worktrees, coordination |
| `src/18_templates.py` | the templates `init` writes: `genome.toml`, `project.toml`, the agents doc |
| `src/18a_kinds.py` | `kinds`, `new/move/set/link/show/find`: custom entity types, typed relations, record counts |
| `src/18b_index.py` | the index and graph: `ask --index`, `place`, `atlas` |
| `src/18c_federation.py` | cards and cross-repo resolution |
| `src/18d_blueprints.py` | blueprints and their playbooks |
| `src/18e_seed.py` | the project contract `seed` writes |
| `src/19_main.py` | the CLI surface: subcommands, `--json`, the dispatch |

Three of these are the joints: `05_pointers.py` is the only place a token is parsed
from prose, `03_tables.py` is where every shared-file writer takes its `Guarded` lock,
and `09c_remediation.py` sits beside the checks that emit the codes it classifies.

## How to check it

`python3 scripts/test_genome.py` is the suite that gates a release: 110 cases across 8
jobs, against a scratch copy of the repo. `python3 scripts/build.py` regenerates
`scripts/genome` from `src/`, and refuses to build under a version whose checksum was
already published. The full chain lives in `genome.toml`'s `[core] gate`, and
`genome close` runs it.

## Reading order

1. `README.md` — what it is, and where to start.
2. `AGENTS.md` — the contract: roles, the four loci, the code catalogue, the gate.
3. This page — the shape of the CLI, and which file owns which concern.
4. `docs/INDEX.md` — when you need to know which doc answers a question.
5. `src/19_main.py` — the surface itself, once you know what you are looking for.
