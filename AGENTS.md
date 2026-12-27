# AGENTS.md — the entry contract

Orientation, the gate, and **which document owns which question**.
Start every session with `genome wake`; find an answer with `genome ask "<question>"`;
end every iteration with `genome close`.

## What this project is

**project-genome is the skill that runs every other project in the portfolio.** It ships
two things from one source: a stdlib CLI (`scripts/genome`, built by `scripts/build.py`
from `src/NN_*.py`) and the Claude Code skill bundle (`SKILL.md` + `references/`).
Every repo under `~/Documents/github/my-projects` that carries a `genome.toml` either
runs a vendored copy of that CLI or installs it; this repo is where they all get it
from. **Editing `src/` here is editing the kernel the whole fleet lints against** — a
change lands as far as every repo's next `genome lint`.

Two front doors, deliberately different:

| surface | for | owns |
|---|---|---|
| `README.md` | a human deciding whether to install | what it is, install commands, the features |
| `SKILL.md` | the harness that loads the skill | the trigger description — when to reach for this skill |
| this file | an agent working **in this repo** | the kernel's own architecture, its rules, and which of its docs answers what |

The rules that apply to every adopting project live in `references/core.md`; they are
written there because this repo obeys them too, not because this repo is special.

## Architecture

One file, built from parts. `scripts/build.py` concatenates `src/NN_*.py` in name order
(blueprints embedded as one generated part just before the main part) into a single
plain stdlib script. The build is byte-stable: the same `src/` always produces the same
`scripts/genome`, which is why a vendored copy and a PyPI install are the same bytes and
why `scripts/releases.txt` can compare checksums.

```
src/NN_*.py           47 source modules, the only place the CLI is edited
scripts/build.py      the concatenator; --check exits 1 when scripts/genome is stale
scripts/genome        the built artifact — generated, never hand-edited
scripts/releases.txt  VERSION -> sha256, the release ledger `genome upgrade` compares
references/*.md       17 manuals: the rules, the modules, the lint codes, blueprints
blueprints/*.toml     5 ready-made KB shapes, embedded into the build
evals/                16 graded scenarios + the grader; how the skill is tested end to end
project_genome/       the thin package wrapper: `python -m project_genome`, the console
                      script, and the shim that keeps __file__ honest (module import
                      with a bytecode cache when installed; runpy for the source tree)
install.sh / .ps1     the two installers (same chain: uv tool, pipx, pip, then
                      --skill: one canonical copy at ~/.agents/skills + a link per
                      harness root + a .skill-lock.json entry)
docs/PUBLISHING.md    the PyPI release path (the operator's credential, the operator's step)
```

**The one rule that shapes everything:** the CLI is *one file* with *zero dependencies*.
That is what makes it copy-one-file installable, vendorable into a repo, and identical
wherever it runs. Any change that needs an import breaks the property, so `src/` is
stdlib-only and the wrapper executes the file as a cached module import when installed
(`runpy` only for the source-checkout fallback) rather than treating it as importable API.

**Six lint modules, on by configuration:** `core` (roles, routing, register, handoff), `records`
(decisions and regressions), `research` (evidence classes, hypotheses, pre-registration),
`ops` (ownership map, budgets), `agents` (parallel-agent claims and feed), `outline` (a
derived structural zone gated against drift). A small app needs `core`; the rest scale up.
Two further names join `[genome] modules` as **opt-in runtime surfaces**, never in a
profile: `guard` (the PreToolUse decision pipeline) and `daemon` (the `mcp`/`serve`/`hooks`
surfaces) — `references/runtime.md` owns them, and `genome graph` is the cache-strict
Graphify wrapper beside them. Two Wave-5 opt-ins join by presence, not profile:
`[layout]` (topology guardrails, E031–E035/W031; `genome layout allow|list|check`, and
guard step 7 shares the same `layout_verdict`) and `[skills]` (the zero-LLM skill-debt
gate W032/E036 plus `genome skill-link` and `genome learn-queue`; the learn ledger is a
hash-chained JSONL a human approves into — nothing self-applies). Five kernel-v2
opt-ins join by the same presence rule, each gated on its own `genome.toml` section:
`[contract]` (protected surface + Contract-Ack), `[structure]` (manifest↔tree drift),
`[admit]` (expiring ADMITTED ledger + receipts + trust), `[memory]` (episodic adapter,
off by default) and `[domains]` (declarative packs). `genome init --v2` scaffolds all
five; `genome admin <area>` aliases the machine surfaces; and the v2 verbs
(`contract structure admit trust receipts skill memory domains`) are all live —
each still dies honestly (an opt-in message, never a traceback) when its own
`genome.toml` section is absent.

## Gate

```
python3 scripts/test_genome.py     # 110/110 suites: the CLI, against a scratch copy
```

The `[core] gate` here is `pytest -q`, which collects the `tests/` scratch-repo
suites; the self-check scripts are the other suites, and the one that gates a
release is `scripts/test_package.py`, which installs the actual wheel and asserts
byte parity with the vendored `scripts/genome`.

| suite | what it proves | last measured |
|---|---|---|
| `scripts/test_genome.py` | 110/110 cases: the CLI against a scratch copy, never your project | 2026-12-27 |
| `scripts/test_v2_spine.py` | 11/11 cases: the kernel-v2 spine — presence-gating, honest gated dies vs live skill/domains handlers, admin aliases, argv emitters/gate E040, the new flags, and the G1 byte-identity harness | 2026-12-27 |
| `scripts/test_v2_contract_structure.py` | 19/19 cases: `[contract]` protected surface + Contract-Ack and `[structure]` manifest↔tree drift, end to end | 2026-12-27 |
| `scripts/test_v2_admit_trust.py` | 19/19 cases: the expiring ADMITTED ledger, receipts, and trust tiers — including the audit-row expiry exemption | 2026-12-27 |
| `scripts/test_v2_wake_skill_memory.py` | 10/10 cases: Wake Card v2 `TRUST:` line, the skill adapter, and the episodic memory surface | 2026-12-27 |
| `scripts/test_v2_domains_debloat.py` | 7/7 cases: declarative domain packs, ignore_globs, and the debloat sweep | 2026-12-27 |
| `scripts/test_package.py` | 10/10: the wheel installs, the console script and `-m` both run, byte parity, the installed-mode cases read no live machine state, and the sdist ships the files its own suites need | 2026-11-05 |
| `scripts/test_package_modes.py` | 8/8: the sdist path, the whole command surface in installed mode, the exit codes a CI job chains on, and the Python floor | 2026-11-05 |
| `scripts/check_docs_lint.py` | 11/11: the docs gate — a failing check fails the gate, `--staged` reports on the commit, `--json` stdout is one document | 2026-11-05 |
| `scripts/check_suite_counts.py` | the counts in this table are derived from the code, not typed by hand — a stale `n/n` fails the gate | 2026-11-05 |
| `scripts/check_ps1.py` | the Windows installer's structure balances and its guards match `install.sh` | 2026-11-05 |

**One suite is deliberately NOT in the gate**: `scripts/mutation_check.py` reverts each fix
to its pre-fix commit and asserts the covering test FAILS, so every fix is known to have a
test that can catch it. It needs a throwaway git worktree and takes about 90 seconds, which
is too slow and too side-effecting for a gate that runs before every push. Run it on demand
after changing a check or a fix:

```
python3 scripts/mutation_check.py    # 27/27 mutations caught; exit 0
```

It runs in its own worktree and proves the live checkout came through untouched.

## Routing table — which document answers what

| question | answer lives in |
|---|---|
| what is this / how to build / the rules (for agents) | this file |
| what is this, how do I install and run it (for readers) | `README.md` |
| when should a harness load this skill | `SKILL.md` |
| how the pieces fit together (the architecture) | this file § Architecture |
| where does the project stand right now | `docs/handoff/STATE.md` |
| what does a fresh agent read, in order | `docs/handoff/README.md` |
| what is left to do, and what was decided about each item | `TODO.md` |
| what did we ask the operator, and what did they rule | `docs/kb/ASKS.md` |
| how will we do X (plans) | `docs/plans/` — the live execution order is `docs/plans/2026-12-04-remaining-gaps-after-the-2026-12-02-wave.md` |
| what was audited, what was found | `docs/audit/` |
| what was tried and rejected — do not re-litigate | `docs/kb/CLOSED.md` |
| exact commands, environment traps | `docs/RUNBOOK.md` |
| what happened, session by session | `docs/kb/WORKLOG.md` |
| superseded history | `docs/archive/` |
| why X is the way it is (decisions) / what bit us (regressions) | `docs/RECORDS.md` |
| **the rules themselves** (every module, every lint code) | `references/core.md` and its siblings |
| **the lint code list**, and which are free to mint | `references/lint-rules.md` |
| **the PyPI release path** | `docs/PUBLISHING.md` |
| **the eval suite and its grader** | `evals/evals.json`, `evals/grade.py` |

## The four loci — where a kernel fix must land

A defect found in a launch's copy is not fixed where it was found. The four loci
are named by the meta-directory's own audit (`SURFACE-AREA-AUTOPSY`, 2026-10-22, in the
meta-root's `docs/audit/`, not this repo's) and re-measured here on 2026-10-30:

| locus | path | what it is |
|---|---|---|
| 1 | this repo's `src/` | the only place the kernel is edited |
| 2 | `~/.agents/skills/project-genome/` | the installed skill; its `src/` is **byte-identical** to this repo's (`diff -rq`, 2026-10-30), so it is a deploy target, not a second source |
| 3 | each venture's genome | **shrinking by ruling**: Q1 (2026-12-04) made PATH installs canonical — 56 repos migrated off vendored `scripts/genome` onto `kb` registry rows that run the PATH CLI; 3 vendored copies remain, each declaring a local patch (holon F1, operant, sourcehound). Was 77 vendored files at three versions (measured 2026-10-30) |
| 4 | `~/.local/bin/genome` | this machine's own install, on PATH |

A kernel change is not done until it is built, released, and the fleet that needs it is
upgraded. `genome upgrade --apply` is the dispatch; the vendored-copy guard refuses to
reset a `scripts/genome` that carries uncommitted local work (the guard was added to
both installers after a reset discarded a working-tree copy in operant).

## Rules

1. One owner per question; amend the owner, never add a second.
2. Every document has a mutability class; append-only files only gain lines.
3. Nothing is deleted: superseded → `genome archive --reason`.
4. Terminal states name their evidence; numbers cite the artefact they came from.
5. Operator feedback amends its owner doc or record in the same session (`genome q rule ... --applied`).
6. **Never hand-edit `scripts/genome` or `references/`'s generated zones.** `scripts/genome`
   is built from `src/`; run `python3 scripts/build.py`. `dist/` is generated too.
7. **The CLI stays one stdlib-only file.** No imports, no dependencies. A change that
   breaks copy-one-file installability breaks the property the whole design rests on.
8. **A new lint code takes the next free number inside its family, never a gap.**
   The catalogue is organized in per-family ranges — flat `E0xx`/`W0xx` for the core
   contract, then E1xx records, E2xx research, E3xx ops, E4xx/W4xx verification,
   E5xx/W5xx kinds, E6xx/W6xx/I6xx integrity + typology + seed, and the multi-letter
   OB0xx/PR0xx schema_version-3 families — each documented in `references/lint-rules.md`
   (`references/v3.md` for OB/PR). The flat allocation is **35 E-codes and 23 W-codes**:
   E001-E006, E008-E010, E013-E023, E030-E044 (max emitted **E044**) and
   W000, W006-W018, W020-W021, W030-W036 (max **W036**). Kernel v2 allocated further
   ranges per SA4 §7 — E037-E045/W033-W037 to `[contract]` (W037 reserved, do not
   mint), E320-E324/W320-W322 to `[structure]` (W322 reserved, do not mint),
   E330-E336/W330-W332 to `[admit]`+trust, and E405-E406/W405-W406 to `verify`
   hardening — all live since the WP-2..WP-5 merge; `references/lint-rules.md`
   marks only the two reserved rows `(reserved)`.
   The gaps — **E007, E011,
   E012** and **W001-W005** — are deliberately not reused, because older fleet copies may
   carry them with meanings a new code cannot derive; **E024-E029** and **W019, W022-W029**
   sit unallocated between the core contract and the ops ranges; the same rule holds
   inside each family range. (The 2026-10-28 audit's "44/21" totals counted every code the module
   can emit, including ones assembled at runtime; the flat 35/23 here is what
   `src/` literally emits in the E0xx/W0xx space.) This is the rule the KB-protocol
   addendum was written to enforce
   (`docs/plans/2026-10-28-KB-GATE-NUMBERING-ADDENDUM.md`).
9. **Worklog entries are committed.** A logged-but-uncommitted entry is invisible to
   every session that reads from the entry contract.
10. **`logged ≠ adopted`.** A `genome q rule` without `--applied` leaves its informant
    silently logged-only, so an unapplied ruling is indistinguishable from an
    unimplemented one until someone reads the queue. The applied path is the check.

<!-- genome:zone stack sha=98a5398f1066 -->
**Generated by `genome outline` from the tree. Facts only — how the parts fit together is in `docs/OUTLINE.md`.**

### Language and layout — read from `pyproject.toml`, not from the directory name

| fact | value |
|---|---|
| language | `python` |
| source | `project_genome/` · `project_genome//` · `scripts//` · `docs/kb//` · `src//` · `blueprints//` · `domains//` · `templates//` · `references//` · `src/` |
| entry point | `project_genome/__init__.py` |

### Size — files under the source dirs, excluding build output and vendored code

| language | files |
|---|---|
| python | 126 |

### Gate — `AGENTS.md` declares it, or it is probed from the manifest

```
pytest -q
```

### Dependencies — direct, from the manifests

| package |
|---|
| none declared |

### Wiring — one row per internal import edge

| from | to |
|---|---|
| not derivable — the walker reads `project_genome/` only; `project_genome//`, `scripts//`, `docs/kb//`, `src//`, `blueprints//`, `domains//`, `templates//`, `references//`, `src/` was not scanned |
<!-- genome:end stack -->
