---
verified: "69a95ac"
covers: "src/**,scripts/genome,scripts/build.py,project_genome/**"
---

<!-- kb: seam role="architecture" -->

# ARCHITECTURE

What `project-genome` is made of, how the pieces fit, and the rules the whole thing
obeys. The README says what it does; this says how it is built, which is the question
a change of any size asks first.

## Modules

The `integrity` module's `[docs] sections` declaration names `Modules` and `Commands`.
Keeping the names in the file and in `genome.toml` the same is the point: a section
renamed here without the config is **E654**, which is how the two stay honest.

| Module | Codes | What it answers |
|---|---|---|
| `core` | the flat E0xx/W0xx contract codes | the genome's own roles: state, register, worklog, plans, resume |
| `records` | E1xx | decisions and regressions, recon-gated, immutable or amendable |
| `research` | E2xx | hypotheses, pre-registration, quarantined figures |
| `ops` | E3xx | the tree's shape: ownership, links, dead code, bulk, layout, names, secrets |
| `agents` | the board-claim codes | the workflow board's claims and feed |
| `outline` | the zone-drift codes | a stale generated zone outline |
| `integrity` | E6xx/W6xx/I6xx | the app, its docs, its dirs |
| `objective` | OB001–OB009 | schema_version-3 `OB-*` objective records — opt-in only |
| `dept` | PR001–PR007 | schema_version-3 `PR-*` process records — opt-in only |
| `layout` | E031–E033/E035, W031 | declared-directory topology (`[layout]` opt-in); E034 is guard-only |
| `learn` | W032, E036 | skill-debt gate + learn queue (`[skills]` opt-in) |

`core` always runs: it is what makes a repo a genome rather than a folder with a
`genome.toml` in it. `objective` and `dept` are schema_version-3 opt-ins — a repo
opts in by BOTH `schema_version = 3` and the module name in `[genome] modules`, and
a version-2 repo sees zero v3 findings (`references/v3.md`). `layout` and `learn`
are presence-gated opt-ins: a `[layout]` or `[skills]` table in `genome.toml`
turns them on, and no init profile writes either table.

Outside the module gate, `run_lint` always adds the unconditional layer when its
config declares it: kinds (E5xx/W5xx) and doc-drift (W4xx) when `[kinds]`/`covers`
exist, `[typology]` document classes (E601–E606/W603–W606), `[code_budgets]`
polyglot source caps (E030/W030), and the sensitive-file check (E310).

## The runtime surface

Five more `src/` parts are not lint modules — they are surfaces a host calls
*while an agent works*, all opt-in via `[genome] modules` (`guard`, `daemon`),
a subcommand (`graph`), or a presence-gated config table (`layout`, `learn`):

- `src/16g_guard.py` — `genome guard`: the stateless PreToolUse pipeline. One
  tool-call JSON on stdin, one decision document on stdout, exit 0 always
  (`--enforce` narrows the exit-2 set to SEAL and DENY E318/E034/E031–E033).
  Steps 2–7 reuse the lint's own constants (`SENSITIVE_*`, the `E316` residue
  list, `_doc_class`, `_code_budget_cfg`, `layout_verdict`), so a guard verdict
  and the lint verdict cannot disagree about what a path is. The managed-skill
  `E034` tier check runs on every write payload BEFORE the `[genome] modules`
  gate — tiers.toml is host state, so a locked skill's own guard-less
  `genome.toml` cannot switch the check off (the E29 §6 ordering gap).
  `guard install --apply` merges the canonical `genome-hook` wrapper into the
  host config — never a raw `genome guard` — and installs the wrapper beside
  `genome` from bytes embedded at build time.
- `src/16h_daemon.py` — `genome mcp` (JSON-RPC stdio, eleven read-only tools),
  `genome serve` (loopback HTTP: `/health`, `/mcp`, `/events`), and
  `genome hooks install` (post-commit/post-checkout index refresh, dry-run by
  default). The daemon opens `.genome/index.db` `mode=ro` and writes nothing
  in a repo.
- `src/16i_graphify.py` — `genome graph install|update|check-update|status|
  rollup`: a cache-strict wrapper over Graphify 0.9.x (`GRAPHIFY_OUT` +
  `GRAPHIFY_NO_AUTO_REFRESH=1`, output only under
  `$XDG_CACHE_HOME/genome/graphs/<repo-id>/`) plus deterministic zero-LLM
  gap-fill extractors that emit `graph-patch.json` in graph.json's own
  node-link shape for `.mq4/.mq5`, `.ipynb`, `.tex`, `Dockerfile`, `.csv` and
  Markdown wikilinks/frontmatter.
- `src/18g_layout.py` — `genome layout allow|list|check` plus `layout_verdict`,
  the `[layout]`-gated topology predicate the guard's step 7 shares: declared
  dirs, allow-globs, and `mode = "warn"|"deny"`.
- `src/18h_learn.py` — the `[skills]` opt-in: a zero-LLM skill-debt gate
  (W032 warn / E036 error over commit and file-count budgets), `genome
  skill-link` anchoring `docs/skills/LEDGER.jsonl`, and `genome learn-queue`
  (submit/list/validate/approve/reject/prune/tiers/receipts) staging proposals
  a human approves — nothing self-applies, and `tiers` only writes
  `~/.agents/skills/skill-management/tiers.toml` under `--write`.

Host hook configs never call `genome guard` directly. They run
`scripts/genome-hook` — one tracked bash adapter, installed beside `genome`
as `~/.local/bin/genome-hook` by `install.sh` (or written by `guard install
--apply`) — which resolves the binary (`$GENOME_HOOK_BIN`, then
`~/.local/bin/genome`, then PATH), runs `guard --json`, and treats a block as
real ONLY when the parsed decision is `DENY`/`SEAL` with a `code` under
enforce mode. Every other outcome — missing binary, argparse usage error, a
CLI that predates `guard`, malformed stdout — exits 0 with a bounded,
deduplicated breadcrumb in `~/.local/state/genome/hook.log`. The 2026-12-25
outage was a raw `genome guard --json` hook meeting a `guard`-less CLI:
argparse's exit 2 is indistinguishable from a real block, so every tool call
in every harness importing `~/.claude/settings.json` was denied
(`docs/regressions/2026-12-25-guard-hook-cli-skew.md`).

`references/runtime.md` is the operator-facing manual for the first three;
`references/lint-rules.md` owns the wave-5 codes (E031–E036, W031–W032).

## Build

`scripts/genome` is ONE stdlib-only Python file. That is the property the whole design
rests on — copy-one-file installability, so a repo can vendor the CLI without a
dependency, a virtualenv or a lockfile.

It is not hand-written. `src/NN_*.py` concatenate, in filename order, into it, and
`scripts/build.py` refuses to change the checksum of a released `VERSION` without a
bump — because the fleet's vendored copies are compared by sha, and a new checksum at
the same version makes every one of them look hand-patched. The same builder has a
`--single-file` mode that writes the deterministic release artifact `dist/genome.py`
instead — verified for the Python 3.11 floor and stdlib-only imports, with no ledger
row — so there is exactly one concatenation, two output paths.

So the edit loop is:

```
edit src/NN_*.py  ->  bump VERSION in src/01_constants.py  ->  python3 scripts/build.py
```

`blueprints/*.toml` are folded in at build time too, so a blueprint is a declaration,
not a script.

## The three integrity axes

The consolidated `doc`, `install-script-creator` and `workspace-lint` skills left one
gap between them, and it is what the `integrity` module exists to close: all three
validated a *surface* (prose, an installer, a tree) and none could ask whether the
application still builds. So `integrity` carries three axes and every one is declared
by the repo that needs it:

- **app** — `[app] toolchain` names the language (`python`, `rust`, `node`,
  `typescript`, `go`, `java`, `shell`), inferred from the manifest when undeclared;
  `[app] build` / `test` / `typecheck` / `lint` / `fmt` / `doc` are the commands. A
  failed phase is **E651**; a formatter is **W654** because the app still runs
  unformatted.
- **docs** — `[docs] required` names the documents the project owes its readers,
  `sections` the headings one must carry, `max_lines`/`min_lines` the shape they must
  hold. An absent or heading-only required doc is **E653**; a missing section **E654**.
- **dirs** — `ops.dir_globs` names directories that must exist (**E655**) and must
  not be empty (**E656**, unless the dir is a genome role's home, because `genome init`
  creates those empty on purpose).

Three severities, and only one fails a build. An **I** (`I651`) is a fact an operator
should see — a toolchain genome found but could not run on this machine — that no
check can call a defect. A **W** is a judgement. An **E** stops the gate.

## Config

`genome.toml` is the one place a repo states its own law; `CONFIG_KEYS` in
`src/01_constants.py` enumerates every key the CLI reads, and an undeclared one is
**E017** rather than a silent switch-off. `[paths]` maps roles to files, so a repo can
put its worklog wherever it likes. `[kinds]` and `[views]` declare entity schemas.

`schema_version = 2` is the one-dialect change: membership globs are root-relative and
`*/`-anchored. A schema-1 repo is reported (**E018**) with the migration to run,
because a mismatched dialect reads the wrong patterns rather than none.
`schema_version = 3` opts the repo into the `objective` and `dept` modules
(`references/v3.md`); lower versions see none of their findings.

Two opt-in surfaces sit beside the modules. `core.transients_mode = "warn"` demotes only
the unadopted-dated-file finding from E020 to W020 — every file is still named, register
defects stay errors (`references/lint-rules.md`). `[extensions] lint_module`/`wake_module`
name repo-local `.py` checks that run only under `GENOME_ALLOW_EXTENSIONS=1`, confined to
the repo root with a read-only context; failures surface as E023, never a crash
(`references/core.md` § Extensions).

## Severity and exit

| | printed | in `--json` | fails `close` / a gate |
|---|---|---|---|
| `E` | yes | `severity: "error"` | yes |
| `W` | yes | `severity: "warning"` | no |
| `I` | yes | `severity: "info"` | no |

`genome lint --advisory` prints every code and exits 0 either way, for a triage pass
that must not stop to fix things.

## Commands

`genome --help` is the full list; the ones the architecture above depends on:

| Command | Used by |
|---|---|
| `init` | scaffold roles, or adopt an existing repo |
| `lint [--only M] [--code E306] [--all]` | the whole check catalogue; `--only` one module |
| `build.py --check` | verify `scripts/genome` matches `src/` at the current VERSION |
| `close` | emit, lint, secrets, the `[core] gate`, then name what to commit |
| `ask <question>` | retrieve an answer without reading the tree |
| `doctor` | health: tracked size, records, unmet roles |
| `kb lint` | the estate: every registered repo, its own CLI's own rules |
| `guard --json [--enforce]` / `guard install --host H [--apply] [--enforce]` | the PreToolUse decision pipeline and its dry-run host adapters; `--apply` merges the canonical `genome-hook` wrapper |
| `layout allow\|list\|check` | the `[layout]` topology surface (`[layout]`-gated) |
| `skill-link` / `learn-queue submit\|list\|validate\|approve\|reject\|prune\|tiers\|receipts` | the `[skills]` learn queue (`[skills]`-gated) |
| `mcp` / `serve` / `hooks install [--apply]` | the daemon surfaces: JSON-RPC stdio, loopback HTTP, git-hook index refresh |
| `graph install\|update\|check-update\|status\|rollup` | the cache-strict Graphify wrapper and gap-fill extractors |

The gate in this repo's `[core]` runs the suites and then the structure and integrity
codes, so a misplaced file or an undeclared required doc cannot reach the commit
`close` names.
