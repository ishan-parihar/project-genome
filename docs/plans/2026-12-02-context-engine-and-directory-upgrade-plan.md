# Context-Engine & Directory-Management Recursive Audit & Upgrade Plan

**Date:** 2026-12-02 · **Status:** `CONTINUE_ITERATION` (Baseline Audit — Wave 0 onward)
**Target Version Baseline:** `VERSION = "2026.11.27-2"` (`scripts/genome`: 10,301 lines; `src/`: 31 modules; `blueprints/`: 5; `references/`: 14 top-level + `docs/` + `installer/`)
**Canonical Owner:** This document (`docs/plans/2026-12-02-context-engine-and-directory-upgrade-plan.md`) — single source for the iterative Waves 0–4 upgrade. Do not create sibling competing plans.

---

## 1. Iteration Scorecard & Gate Baseline

### 1.1 Executed Gate & Suite Results (2026-12-02, Live Repo)

*Dated snapshot, not a live scorecard: every count below was measured on
2026-12-02 and the wave's own landing moved them (58 registered, 95 emitted,
79 kernel cases at close). Re-derive before quoting; the live claims live in
`AGENTS.md`'s gate table, which `check_suite_counts.py` holds honest.*

| Check / Suite | Command | Result | Observed Notes / Bottlenecks |
|---|---|---|---|
| Build parity | `python3 scripts/build.py --check` | **PASS (exit 0)** | `scripts/genome` matches `src/*.py` + `blueprints/*.toml` |
| Command map | `python3 scripts/check_command_map.py` | **PASS (exit 0)** | `55 registered, 55 documented, 0 phantom, 0 undocumented` |
| Code frontier | `python3 scripts/check_code_frontier.py` | **PASS (exit 0)** | `84 emitted, 84 documented` — **blind** to runtime-assembled `f"{err}659"`, `f"{err}660"`, `f"{sev}401"` |
| Suite counts | `python3 scripts/check_suite_counts.py` | **PASS (exit 0)** | `6 count claims in AGENTS.md` match code — **blind** to `README.md`, `ARCHITECTURE.md`, `SKILL.md` |
| PS1 parity | `python3 scripts/check_ps1.py` | **PASS (exit 0)** | `install.ps1: structure balances, parities hold (468 lines)` |
| Docs lint suite | `python3 scripts/check_docs_lint.py` | **PASS (exit 0)** | `11/11 cases ok` |
| Docs lint (live repo) | `python3 scripts/docs/docs_lint.py --json` | **FAIL (exit 2)** | `hard: 2` (`D003` orphan `docs/INDEX.md`, `docs/OUTLINE.md`) |
| Kernel suite | `python3 scripts/test_genome.py` | **PASS (exit 0)** | `73/73 cases ok (8 jobs)` (~84s) |
| Package suite | `python3 scripts/test_package.py` | **PASS (exit 0)** | `10/10 cases ok` (~4+ min because `sdist` executes `mutation_check.py`!) |
| Package modes suite | `python3 scripts/test_package_modes.py` | **PASS (exit 0)** | `8/8 cases ok` (~5.5 min due to `installed_mode_matches_vendored_on_every_surface` running `blueprint check` twice across 5 blueprints) |
| Repo lint | `python3 scripts/genome lint` | **PASS (exit 0)** | `0 error(s), 5 warning(s), 1 info` (~94s due to `[app] test` running `test_genome.py`) |
| Repo doctor | `python3 scripts/genome doctor` | **EXITS 0 WITH FINDINGS** | Prints `doctor: 4 finding(s)` (1 append-only violation in `WORKLOG.md` + 3 commit detail lines) |
| Mutation battery | `python3 scripts/mutation_check.py` | **FAIL (exit 2)** | `FATAL: the mutation worktree is not a usable checkout` — `.git/config` `core.worktree` points to missing `/var/tmp/ishanp-agentic/tmpxbqw9zsl` and `HEAD` is `side` (`5bfbf5e`, 25-file `init` commit) |
| Cold-start wake | `python3 scripts/genome wake` | **PASS (68s, 13.2 KB)** | Severe latency + token bloat; prints `(0 dirty)` falsely because `sh()` swallows `git status` exit 128 |
| Fleet verify | `python3 scripts/genome installs verify --against-shipped` | **FAIL (exit 2)** | `1 behind` (`v108-install-proof`), **silently skips 89 dangling paths** under moved `~/Documents/github/my-projects/` |
| Evals harness | `evals/make_fixtures.py` + `evals/grade.py` | **16 evals, 86 assertions, 68 checks** | 0 checks on evals 6–8; 0 evals for directory sprawl, `wake` budget, `ask` precision@k, or concurrency |

### 1.2 Round N-1 Delta Ledger (vs `2026-11-26`, `2026-11-22`, `2026-11-21` Plans)

| Prior Plan Item | Verdict | Evidence Observed Today |
|---|---|---|
| `2026-11-26` Tier 0: wire `check_code_frontier.py` into `[core] gate` | **VERIFIED COMPLETE** | Present in `genome.toml:25`; passes `84/84` (though blind to dynamic `E659/W659/E660/W660`). |
| `2026-11-26` Tier 1: `lint_app` 82s cost | **PARTIAL / WORSENED UX** | Still ~94s; worse, `cmd_wake` calls `run_lint(cfg)` (`src/11_wake.py:126`), making `genome wake` take **68s**. |
| `2026-11-26` Tier 2: `_newest_of` deduplication (`src/18c_federation.py`) | **VERIFIED COMPLETE** | `_newest_of` (`:603`) shared by `skill_copy()` (`:670`) and `_package_reference()` (`:746`). |
| `2026-11-26` Tier 3: skill roots & opencode link | **REGRESSED / BROKEN** | `~/.config/opencode/skills/project-genome` points to deleted `/var/tmp/ishanp-agentic/genome-install-qxyhheho/...`; `~/.agents/skills/project-genome` and `~/.local/bin/genome` point to missing `~/Documents/github/my-projects/project-genome`. |
| `2026-11-22` Tiers 0–3: `check_command_map`, `tadopt`, `TRANSIENTS.md`, `M017/E020/E021` | **PARTIAL / REGRESSED** | Commands & lint rules exist and pass `test_genome`, **but** `cmd_init` omits `TRANSIENTS.md` (causing immediate `doctor: missing role: transients`), `cmd_tadopt` lacks `Guarded` + `atomic_write`, and `cmd_claim` does not enforce `E021` at claim time. |
| `2026-11-21` Kernel git-tree integrity (`t@t` / `core.worktree`) | **REGRESSED / BROKEN** | `project-genome/.git/config` still holds stale `worktree = /var/tmp/ishanp-agentic/tmpxbqw9zsl`; `HEAD` is `side` (`5bfbf5e`), breaking `git status` and `mutation_check.py`. |

---

## 2. 6-Pillar Capability Matrix (AI-Agent Context Engine & Directory Manager)

| Pillar | Score | Current State | Top Bottlenecks & Blind Spots |
|---|---|---|---|
| **1. Next-Gen Context Engine** (`wake`, `ask`, `graph`, packing) | **2.5 / 5** | Section-level BM25/IDF (`ask`, `ask --index`), optional embed hook, entity graph (`neighbors`/`path`/`hubs`/`cycles`/`bridges`/`gaps`), `wake`. | `wake` takes **68s** & **13.2 KB** (`WORKLOG.md` un-truncated); `docs/ARCHITECTURE.md` is **invisible** to `corpus()`; `WORKLOG.md` history outranks live owners; no task/path-scoped context packer (`--budget`, `--for <path\|topic>`); false routing hits; `README`/`AGENTS`/`ARCHITECTURE` count/fact drift. |
| **2. Directory-Management & Anti-Sprawl** | **1.5 / 5** | Root `.md` placement (`E306`), explicit `dir_suffixes`/`dir_requires`/`bulk_globs`, dir-name collisions (`E308`), tracked+ignored (`E309`). | Unowned scripts (`tools/bar.py`, `scripts/orphan.py`, root `*.py`), in-repo `.db`/`.sqlite`, flat 25-file dirs with no index, and near-duplicate docs pass `init --profile full` lint cleanly! No auto-derived Directory/Module Atlas; `place` only routes `kinds` entities, not files/scripts/docs; `init --profile full` fails its own `outline` + `transients` checks on arrival. |
| **3. AXI-Grade Ergonomics & Constraint-as-Context** | **3.0 / 5** | `--json` on 11 commands; `remediate --agent-only --json`; capped lint output (5/code). | `wake`, `close`, `installs`, `kb`, `fleet`, `tadopt`, `transients`, `status`, `q`, `rec` lack `--json`/compact structured output; `wake` drops lint warnings; `doctor` prints detail lines as findings count & exits 0; `E306`/`E301`/`E017` lack exact placement/remediation commands. |
| **4. Closed-Loop Session Lifecycle** (`wake` → Work → `close`) | **2.5 / 5** | `emit_all`, `lint`, `secrets`, `gate`, judgement checklist, named `git add`. | `close` exits 0 (`close: green`) when `W013` (`logged != adopted`) is open or state is un-updated; `close` falsely checks `[x] worklog entry written` and `[x] records changed (2)` on untracked `init` files and `.gitkeep`s; `min_lines` read by `09b_integrity.py` is missing from `CONFIG_KEYS["docs"]` (triggers `E017`); `E659/E660/W659/W660` undocumented in `lint-rules.md`. |
| **5. High-Concurrency Multi-Agent & Fleet Substrate** | **3.0 / 5** | `Guarded` `flock` on boards/feed/worklog; `coord_root()` across worktrees; 30-agent `claim`+`post` passed 100% in scratch test. | `cmd_rec new` leaks `lock.__enter__()` & emits `RECORDS.md` unlocked; `cmd_tadopt` & `save_installs` & `write_zone` write unlocked (and `tadopt` non-atomically); `index.db` has no `WAL`/lock; no `release`/`--steal`/TTL recovery for crashed claims; `cmd_claim` ignores `E021`; `_verify_against_shipped` silently ignores `missing` rows! |
| **6. Telemetry, Evals & Meta-Governance** | **2.5 / 5** | 73 `test_genome` cases, 11 `docs_lint`, `check_command_map`, `check_code_frontier`, 27 mutations, 16 evals. | `test_package.py` runs `mutation_check.py` inside `sdist` (~4+ min gate penalty); `test_package_modes.py` takes >4.5 min; `check_code_frontier` misses dynamic `{err}659`; 0 evals/KPIs for `wake` tokens/latency, `ask` precision@k, directory placement, or concurrency. |

---

## 3. Prioritized Execution Waves & Surgical Task Specs

> **Lint Code Allocation Rule (Section 1.3):** Reserved gaps `E007, E011, E012` and `W001–W005` are NEVER reused. Live flat max is `E021` (`E001–E021`), `W014` (`W000, W006–W014`), `M017`, `E309`, `E660`/`W660`. New flat codes mint from **`E022+`**, **`W015+`** (or `E310+` / `W301+` for `ops` directory governance), added simultaneously to `src/`, `references/lint-rules.md`, and `src/09c_remediation.py`.

### Wave 0 — Integrity, Drift, Git/Loci Custody & Gate Fixes (Priority: P0)

#### `W0-1` — Repair Host Git Worktree Metadata & Four-Loci Symlinks (Operator/Env Hygiene + CLI Guard)
- **Target:** `src/05_pointers.py` (`changed_paths`, `is_git`), `src/11_wake.py` (`cmd_wake`), `src/16b_installs.py` (`_verify_against_shipped`), plus host repo `.git/config` / `side`→`main` reconciliation and `~/.agents/skills/project-genome`, `~/.local/bin/genome`, `~/.config/opencode/skills/project-genome`.
- **Root Cause & Agent-POV Impact:**
  1. `project-genome/.git/config` has stale `core.worktree = /var/tmp/ishanp-agentic/tmpxbqw9zsl` and `HEAD -> side` (`5bfbf5e`), breaking `git status` (`exit 128`) and `mutation_check.py` (`exit 2`).
  2. `sh(cfg.root, "git", "status", ...)` in `src/11_wake.py:23` and `src/05_pointers.py:53` silently swallows non-zero exit codes, causing `wake` to report `(0 dirty)` when git failed.
  3. `_verify_against_shipped` (`src/16b_installs.py:146`) does `if v in ("missing", "none"): continue`, hiding 89 dangling paths in `installs.json` after the `my-projects` → `agentic-systems` move.
- **Exact Design:**
  1. Add `sh_checked(root, *cmd)` helper returning `(returncode, stdout, stderr)`; in `cmd_wake`, if `git status --porcelain` exits non-zero inside a git repo, print `(? git-error)` instead of `(0 dirty)` and surface the error.
  2. In `_verify_against_shipped`, track `missing = []` for `v == "missing"`, print `MISSING <kind> <path>`, and exit `ERR` (2) if `missing` is non-empty (matching `installs verify` parity).
  3. In live checkout/host repair step: unset stale `core.worktree` in `.git/config`, verify branch reconciliation onto `main` without losing working-tree `src/`/`scripts/`/`docs/`, repoint `~/.agents/skills/project-genome` and `~/.local/bin/genome` to the active checkout, repair/clean `~/.config/opencode/skills/project-genome`, and re-register active KBs in `installs.json`.
- **Verification Gate:**
  - `git status --short` works without `--git-dir` override; `python3 scripts/mutation_check.py` passes `27/27`.
  - Scratch test in `test_genome.py`: broken `.git/config` worktree triggers `(? git-error)` in `wake`; `installs verify --against-shipped` exits 2 and prints `MISSING` for a vanished path.

#### `W0-2` — Fix `cmd_init` Broken Defaults (`outline` + `transients`) & `CONFIG_KEYS["docs"]` `min_lines` Bug
- **Target:** `src/13_init.py` (`cmd_init`, `scaffold_roles`), `src/01_constants.py` (`CONFIG_KEYS`), `src/09b_integrity.py` (`lint_docs_required`), `scripts/test_genome.py`.
- **Root Cause & Agent-POV Impact:**
  - `genome init --profile full` failed its own `lint` (`E104` stale `stack` zone because `emit_outline(cfg)` is not called on `init`) and failed `doctor` (`missing role: transients` because `transients` is in `MODULE_ROLES["core"]` but missing from `files["core"]` and `scaffold_roles` `tpl`).
  - `src/09b_integrity.py:224` reads `cfg.get("docs", "min_lines", 0)` which is absent from `CONFIG_KEYS["docs"]` (`src/01_constants.py:201`), causing `E017 unknown key [docs] min_lines` on any adopting repo using it; meanwhile `require_toc` in `CONFIG_KEYS["docs"]` is dead/unread.
- **Exact Design:**
  1. In `src/13_init.py`: include `("docs/kb/TRANSIENTS.md", TRANSIENTS_HEADER)` in `files["core"]` and `"transients": TRANSIENTS_HEADER` in `scaffold_roles` `tpl`. Call `emit_outline(find_cfg(root))` when `"outline" in mods` (after `emit_records`).
  2. In `src/01_constants.py:201`: change `"docs"` to `{"required", "sections", "max_lines", "min_lines", "require_toc"}` and either wire `require_toc` in `09b_integrity.py` (`if max_lines and cfg.get("docs", "require_toc", True)...`) or remove dead handling cleanly.
- **Verification Gate:**
  - New `test_genome.py` cases: `init --profile full` immediately passes `genome lint` (0 errors) and `genome doctor` (0 findings); `genome.toml` with `[docs] min_lines = 10` does NOT emit `E017`.

#### `W0-3` — Decouple Slow Test Suites from `wake` & `sdist` Packaging Gate
- **Target:** `src/11_wake.py`, `src/09_lint_checks.py` (`run_lint`), `src/09b_integrity.py` (`lint_app`), `scripts/test_package.py`, `src/19_main.py`.
- **Root Cause & Agent-POV Impact:**
  - `cmd_wake` calls `run_lint(cfg)`, which calls `lint_app(cfg)` and runs `python3 scripts/test_genome.py` (65s+) on every `genome wake` (68s cold-start!). Similarly `remediate` runs `lint_app` (~94s).
  - `scripts/test_package.py` (`sdist_install` RULE 2) runs `scripts/mutation_check.py` inside the extracted sdist, adding ~4+ minutes to `[core] gate` for a suite explicitly documented as excluded from the gate.
- **Exact Design:**
  1. Add `fast: bool = False` (or `include_app: bool = True`) to `run_lint(cfg, only=None, *, include_app=True)`. `cmd_wake` and `cmd_remediate --fast` (or `wake` always) pass `include_app=False` (or check a cached last-app-status stamp in `.genome/app-health.json` written by `lint`/`close`, printing `app: cached pass/fail @ <sha>` or `app: not run in wake`). Keep `genome lint` full by default and add `genome lint --fast` (skips `[app]` subprocesses) for interactive loops.
  2. In `scripts/test_package.py`: skip `scripts/mutation_check.py` in RULE 2's execution loop (still check its RULE 1 imports/subjects!) with an explicit comment referencing `AGENTS.md` § Gate, OR add `--skip-history` mode if needed — keeping `mutation_check.py` strictly on-demand as documented.
- **Verification Gate:**
  - `time python3 scripts/genome wake` drops from **68s** to **< 1.5s**; `python3 scripts/test_package.py` drops from >4 min to **< 90s** while still passing `10/10`.

#### `W0-4` — Close `E659/E660/W659/W660` & `E401/W401` Code-Frontier & Remediation Blind Spots
- **Target:** `references/lint-rules.md`, `src/09c_remediation.py`, `scripts/check_code_frontier.py`.
- **Root Cause & Agent-POV Impact:**
  - `src/18e_seed.py` emits `E659`, `W659`, `E660`, `W660` via `f"{err}659..."` — none of the four exist in `references/lint-rules.md`, and `W660` is absent from `REMEDIATION` (defaulting silently to `X`). `check_code_frontier.py` missed them because its regex ignores `f"{var}NNN"`.
- **Exact Design:**
  1. Add `E659/W659` and `E660/W660` rows to `references/lint-rules.md` under a `## project seed` section, and add `"W660": "T"` to `src/09c_remediation.py`.
  2. Extend `scripts/check_code_frontier.py` `emitted()` to also detect `f"\{[A-Za-z_]\w*\}(\d{3})\b` (expanding `E`/`W` pairs when variable is severity-selected like `err`/`sev`), and verify every key in `REMEDIATION` exists in `documented()` (no phantom remediation entries).
- **Verification Gate:**
  - `python3 scripts/check_code_frontier.py` reports all `E659/W659/E660/W660/E401/W401` codes cleanly with 0 phantom/0 undocumented; removing `E659` from `lint-rules.md` turns `check_code_frontier.py` red.

---

### Wave 1 — `/ponytail-audit` & Zero-Drift Doc/Code Consolidation (Priority: P1)

#### `W1-1` — Single-Source Derived Facts & Extended `check_suite_counts.py`
- **Target:** `scripts/check_suite_counts.py`, `README.md`, `AGENTS.md`, `docs/ARCHITECTURE.md`, `docs/handoff/README.md`, `SKILL.md`, `src/00_head.py`.
- **Root Cause & Agent-POV Impact:**
  - `README.md:25` says `38 independent cases` (actual: `73`); `AGENTS.md` says `27 source modules` (actual: `31`), `6,749 lines` (actual: `10,301`), `10 manuals` (actual: `14` top-level), `[core] gate here is pytest -q` (false), `max E019; free E020/E021` (E020/E021 already shipped), `~/Documents/github/my-projects/project-genome` (moved); `docs/ARCHITECTURE.md` cites retired `E601–E608 / W601–W605 / I601`; `docs/handoff/README.md` points to archived `2026-10-30` plan; `SKILL.md` omits `venture-pipeline` blueprint; `src/00_head.py` says `all five` modules (7 exist).
- **Exact Design:**
  1. Fix all stale facts across `README.md`, `AGENTS.md`, `docs/ARCHITECTURE.md`, `docs/handoff/README.md`, `SKILL.md`, `src/00_head.py`, and reconcile `TODO.md` (`PQ-2`, `PQ-5`, `PQ-6`) via `genome status` / note reconciliation.
  2. Link `docs/INDEX.md` and `docs/OUTLINE.md` (if retained) or consolidate so `python3 scripts/docs/docs_lint.py --json` exits `0` (`0 hard` failures) on `project-genome` itself, and wire `docs_lint.py` into `[core] gate`.
  3. Extend `scripts/check_suite_counts.py` to also derive and verify:
     - `README.md` case count (`73`),
     - `AGENTS.md` `src/*.py` count, `scripts/genome` line tolerance/exact count, `blueprints/*.toml` count, and free lint code frontier (`max E-code`),
     - `SKILL.md` blueprint table vs `blueprints/*.toml`,
     - `docs/ARCHITECTURE.md` module code prefixes vs `src/`.
- **Verification Gate:**
  - `python3 scripts/check_suite_counts.py` exits 0; `python3 scripts/docs/docs_lint.py --json` exits 0; mutating a count in `README.md` or omitting a blueprint in `SKILL.md` turns `check_suite_counts.py` red.

#### `W1-2` — Internal Code Deduplication (`/ponytail-audit` Cleanup in `src/`)
- **Target:** `src/01_constants.py`, `src/05_pointers.py`, `src/09_lint_checks.py`, `src/04_zones.py`, `src/18e_seed.py`, `src/16c_kb_registry.py`, `src/18c_federation.py`.
- **Root Cause & Agent-POV Impact:**
  - `src/18e_seed.py:76` defines `_zones(text)` and `_seed_lines(text)` duplicating `zones()` and `blank_zones()` in `src/04_zones.py`.
  - `src/09_lint_checks.py:79-88` duplicates pointer-token extraction already owned by `pointers()` in `src/05_pointers.py`.
  - `src/16c_kb_registry.py:45-56` (`_current_release`) and `src/16b_installs.py:125-142` duplicate `max(skill_bin, running_cli)` reference-version resolution, while `_remedies_for` (`16c:148`) duplicates `REMEDIATION` (`09c`) and still references dead `E117`!
- **Exact Design:**
  1. Remove `_zones`/`_seed_lines` in `18e_seed.py`; reuse `zones`/`blank_zones` from `04_zones.py`.
  2. Extract shared pointer-token parser in `05_pointers.py` used by both `pointers()` and `E010` in `09_lint_checks.py`.
  3. Unify `_current_release()` in `16b_installs.py` / `16c_kb_registry.py` and replace hardcoded `E117` in `_remedies_for` with `REMEDIATION` / `CLASS_MEANING` lookup from `09c_remediation.py`.
- **Verification Gate:**
  - `python3 scripts/build.py` + `test_genome.py` (`73/73`) + `grep -rn "E117" src/` returns 0 hits.

---

### Wave 2 — Full-Spectrum Directory-Management & Anti-Sprawl Engine (Priority: P1)

#### `W2-1` — Declared Directory Topologies & Anti-Sprawl Lint Gates (`E022` / `W015` / `W016` / `W017`)
- **Target:** `src/01_constants.py` (`CONFIG_KEYS["ops"]`), `src/09_lint_checks.py` (`lint_ops`, `misplaced_paths`, `lint_layout`), `src/09c_remediation.py`, `references/lint-rules.md`, `references/ops.md`.
- **Root Cause & Agent-POV Impact:**
  - Currently `misplaced_paths` ignores non-`.md` root sprawl (`stray_script.py`, `state.db`), `bulk_globs` doesn't catch in-repo SQLite/runtime DBs by default (`*.db`, `*.sqlite*`), flat directories with 25+ files and no `README.md`/`INDEX.md` are never flagged, unowned scripts outside `code_globs` go unnoticed, and duplicate docs outside `docs/plans/` are undetected.
- **Exact Design (minting from next free flat IDs `E022+`, `W015+`):**
  1. Extend `CONFIG_KEYS["ops"]` with optional topology config: `dir_roles` (mapping subtree -> role `code|tests|scripts|docs|state|generated|scratch`), `max_flat_files` (default `20`), `forbid_db_tracked` (default `true` when `ops` is on), `doc_dup_threshold` (default `0.6`).
  2. **`E022`** (class `G`, `ops`): Tracked or unignored runtime DB/state artifacts in-repo (`*.db`, `*.sqlite`, `*.sqlite3`, excluding `.genome/` and `ops.bulk_allow`), with remediation `git rm --cached <f>` + move runtime DB outside repo or under `.genome/` / gitignored state dir.
  3. **`W015`** (class `A`, `ops`): Flat directory cognitive fan-out — any non-hidden, non-archive, non-vendor directory with `> ops.max_flat_files` (default 20) files and no `README.md` or `INDEX.md`, with remediation naming `README.md` / `INDEX.md` or sub-package split.
  4. **`W016`** (class `A`, `core`/`ops`): Near-duplicate live docs — generalize `W006`'s title/heading Jaccard check across `docs/**/*.md` (excluding `archive/`, `worklog/`, `records/`, `templates/`), flagging sibling docs with matching normalized H1 or `>= 0.6` heading+title overlap.
  5. **`W017`** (class `G`, `ops`): Unowned/stray root non-config scripts or top-level unmapped directories (`stray_script.py`, `tools/`) when `ops.dir_roles` or `ops.root_files` / derived toolchain manifest allow-list is active — emitting exact placement hint (`genome place --file <path>`).
- **Verification Gate:**
  - Re-run Walkthrough 2 (`sprawl-repo` scratch fixture): `state.db`/`data/cache.sqlite` -> `E022`; `misc/` (25 files, no index) -> `W015`; `deploy-guide.md` + `deployment.md` -> `W016`; `stray_script.py` + `tools/bar.py` -> `W017`.
  - Add 4 cases to `scripts/test_genome.py` + 4 rows in `references/lint-rules.md` + `check_code_frontier.py` pass.

#### `W2-2` — Executable Directory & Module Atlas + Proactive File Placement (`genome atlas`, `genome place --file`)
- **Target:** `src/04a_outline.py` (or new `src/04b_atlas.py`), `src/18b_index.py` (`cmd_place`), `src/19_main.py`, `SKILL.md`.
- **Root Cause & Agent-POV Impact:**
  - Agents burn thousands of tokens running `find`/`ls`/`tree` to orient in unfamiliar repos. Meanwhile `genome place` only places *entity text* into `kinds`, NOT *where a new script, test, module, or doc belongs* in the repository filesystem.
- **Exact Design:**
  1. **`genome atlas [--path <subpath>] [--depth N] [--json]`:** Generates/prints a compact, deterministic **Directory & Module Atlas** (one line per directory up to depth N: `dir/ | role | files | entrypoints | owner`), optionally persisted as a `<!-- genome:zone atlas -->` in `AGENTS.md` or `docs/INDEX.md` (drift-checked by `E104` when declared). Lazy-expandable with `--path <subpath>` to avoid context burn.
  2. **Upgrade `genome place`:** Support `genome place --file <name-or-kind> "<description>"` (plus existing entity placement when `cfg.kinds` is set), consulting `ops.dir_roles`, `[paths]`, `[ops.dir_suffixes]`, `[ops.owner_globs]`, and `corpus` similarity to return:
     - exact canonical target directory/path,
     - naming pattern (`YYYY-MM-DD-...` for plans/audits, `AD-NNN` for decisions),
     - **near-duplicate warning** if an existing doc/script in `index.db` or `tracked()` has high token overlap (`>= 0.5`).
- **Verification Gate:**
  - `check_command_map.py` passes with `atlas` documented in `SKILL.md`.
  - Scratch test: `genome place --file script "validate xml schemas"` recommends `scripts/` and warns if a near-duplicate `scripts/validate_xml.py` exists; `genome atlas --json` returns accurate subtree counts & roles in <0.2s.

---

### Wave 3 — Next-Gen Context Engine & AXI-Grade Ergonomics (Priority: P1)

#### `W3-1` — Fast, Bounded `wake` & Task/Path-Scoped Context Assembly (`genome context`)
- **Target:** `src/11_wake.py`, `src/08_sections_ask.py`, `src/18b_index.py`, `src/19_main.py`, `SKILL.md`.
- **Root Cause & Agent-POV Impact:**
  - `wake` currently dumps 13.2 KB (unbounded `WORKLOG.md` lines!) and hides lint warnings.
  - There is no single command that assembles a token-budgeted contextual brief for a specific **task, topic, or file path** (combining owning doc sections + graph/record links + quarantined figures + active `agents` claims + mutability/directory constraints).
- **Exact Design:**
  1. **Cap `wake` bloat & fix completeness:** Add `core.wake_max_bytes` (default `4096` bytes) and cap each `LAST WORKLOG` line to `200` chars (or 1–2 summary lines + `--full` flag for full dump). Print top 3 lint warnings in `## HEALTH` alongside errors so warnings aren't hidden. Add `--json` and `--compact` (TOON-like dense key=value) support to `wake`.
  2. **Add `genome context <query-or-path> [--budget 1500] [--for <path>] [--json]`:**
     - Assembles a single **token-budgeted packet** (approximated `1 token ≈ 4 chars`, strictly bounded by `--budget`) containing 5 ranked blocks with exact `path:start-end` citations:
       1. `[CONSTRAINTS]` — mutability class & role owner of `--for <path>` (or matched files), plus active `dir_roles`/`dir_suffixes` laws;
       2. `[ACTIVE CLAIMS]` — live `agents` board claims & `running_edits` touching the topic/path;
       3. `[DECISIONS & QUARANTINE]` — matching `AD/RG` records + any quarantined figures relevant to the area;
       4. `[GRAPH NEIGHBORS]` — 1-hop entity/link neighbors when `kinds` or `index.db` has edges;
       5. `[OWNING SECTIONS]` — top ranked chunks from upgraded hybrid `ask` truncated cleanly to remaining budget, with explicit truncation hint (`+N chars omitted; run genome ask --show`).
- **Verification Gate:**
  - `genome wake` output on `project-genome` is **≤ 4,096 bytes** (~1,000 tokens) and runs in **< 1.5s**.
  - `genome context src/11_wake.py --budget 800 --json` fits strictly within `800 * 4` chars, cites `src/11_wake.py` constraints, relevant records/docs, and passes `check_command_map.py`.

#### `W3-2` — Hybrid Retrieval & Authority-Weighted Ranking in `ask`
- **Target:** `src/08_sections_ask.py` (`corpus`, `ask_rank`, `cmd_ask`), `src/18b_index.py` (`refresh_index`, `index_ask`, `fts_query`).
- **Root Cause & Agent-POV Impact:**
  - Walkthrough 1 proved three retrieval failures: (1) `docs/ARCHITECTURE.md` is missing from `corpus(cfg)` because `[docs] required` is never included; (2) append-only `WORKLOG.md` and old `STATE.md` history outrank `AGENTS.md` / `ARCHITECTURE.md` / `references/*.md`; (3) routing table matching (`len(toks(q) & toks(r[0])) >= 2`? Actually `where does` false-hit!) gives irrelevant routing rows and `ask` has no `--budget` or synonym/symbol/path-segment matching.
- **Exact Design:**
  1. **Complete `corpus(cfg)`:** Include `[docs] required` paths, `docs/INDEX.md` / `docs/ARCHITECTURE.md` / `docs/INTENT.md` / `docs/RUNBOOK.md` when present, and all `references/**/*.md` / `docs/playbooks/*.md` (excluding archives & tombstones).
  2. **Authority / Mutability Weighting:** Apply role multiplier in both `ask_rank` and `index_ask`:
     - Live canonical owners (`agents`, `architecture`, `intent`, `runbook`, `decisions`, `regressions`, `references/`): `1.5x`
     - Active plans (`living_plans`, `state` top block): `1.2x`
     - Append-only history (`worklog`, `ledger`, `feed`, `quarantine`) & historical `STATE.md` blocks below top `## `: `0.45x` (still searchable when explicitly queried, no longer drowning doctrine!).
  3. **Hybrid Lexical + Structural Signals + `--budget`:** Add camelCase/snake_case identifier splitting in `toks()`/`fts_query()` (so `check_code_frontier` matches `code`, `frontier`, `check_code_frontier`), exact path-substring bonus, 1-hop graph expansion from matched entities into `index_ask`, and `--budget <tokens>` on `ask --show` / `ask`.
  4. **Fix routing match threshold:** Raise routing overlap guard to require `>= 2` non-stopword content tokens OR Jaccard `>= 0.35`, eliminating spurious routing rows.
- **Verification Gate:**
  - `genome ask "how is it built"` and `genome ask "Modules Commands integrity"` return `docs/ARCHITECTURE.md` in top 3 hits above `WORKLOG.md`.
  - `genome ask "where does a new script belong"` returns ZERO false `STATE.md` routing lines.

#### `W3-3` — Machine-First Output Parity & Remediation-Injected Diagnostics
- **Target:** `src/01_constants.py` (`JSON_CMDS`), `src/09_lint_checks.py`, `src/10_doctor.py`, `src/11_wake.py`, `src/12_close.py`, `src/16b_installs.py`, `src/16c_kb_registry.py`, `src/16d_transients.py`, `src/17_agents_commands.py`.
- **Root Cause & Agent-POV Impact:**
  - `wake`, `close`, `installs`, `kb`, `tadopt`, `transients`, `status`, `q`, `rec` (except `rec list`), `wf`/`claim`/`done`/`feed` lack `--json` or `--format compact`; `doctor` prints `4 finding(s)` by counting indented detail lines and exits `0` even when unhealthy (unless `--strict`? No `--strict` exists!); `E306` / `E301` / `E017` errors lack the exact command or `CONFIG_KEYS` hint needed for 1-turn remediation.
- **Exact Design:**
  1. Add `--json` to `wake`, `close`, `installs`, `kb`, `transients`, `wf`, `feed` (updating `JSON_CMDS` cleanly).
  2. Fix `doctor` counting bug (`findings` list holds structured findings only, detail lines attach to parent or print indented without inflating `len(finds)`), and add `genome doctor --check` (or `--strict`, exiting `ERR` when `finds` is non-empty).
  3. Inject 1-turn remediation suffixes into `E017` (nearest `difflib.get_close_matches` key in `CONFIG_KEYS[s]`), `E301` (exact `docs/INDEX.md` row template), and `E306` (`genome place --file` target).
- **Verification Gate:**
  - Every command in `JSON_CMDS` outputs valid single-line JSON (`json.loads(stdout)` succeeds, even on error/empty state); `doctor` finding count matches actual distinct findings; `E017` on `[docs] min_line = 5` suggests `did you mean min_lines?`.

---

### Wave 4 — Closed-Loop Lifecycle, High-Concurrency Multi-Agent Hardening & Eval KPIs (Priority: P2)

#### `W4-1` — Bulletproof `close` Loop (`logged == adopted` & Honest Checklist)
- **Target:** `src/12_close.py` (`cmd_close`), `src/09_lint_checks.py`, `scripts/test_genome.py`.
- **Root Cause & Agent-POV Impact:**
  - Walkthrough 3 proved `close` prints `close: green` (exit 0) even with an unapplied ruling (`W013`: `logged != adopted`) and `[ ] state updated`; additionally, `close` falsely ticked `[x] worklog entry written` on untouched `init` `WORKLOG.md` and `[x] records changed (2)` on `docs/decisions/.gitkeep` + `docs/regressions/.gitkeep`!
- **Exact Design:**
  1. Filter `.gitkeep` (and non-record files where `parse_record` is `None`) out of `touched` in `cmd_close:160`.
  2. For file-form worklogs, verify the file actually gained new content lines (`git diff HEAD -- <wl>` has `+` lines, or untracked `WORKLOG.md` contains `- **20` entries beyond the template header), not merely untracked scaffold status.
  3. Gate `close` (`red = True`, exit 2) on **unapplied rulings (`W013`)** unless `--allow-unapplied` is passed (enforcing `logged == adopted` in code, not prose!), and optionally `--strict` to gate on missing state/worklog updates.
- **Verification Gate:**
  - Scratch test reproducing Walkthrough 3: fresh `init` no longer ticks `[x] worklog entry written` or `[x] records changed (2)`; unapplied `Q1` ruling makes `genome close --no-gate` exit `2` naming `W013` and `genome q apply Q1 --applied <path>`.

#### `W4-2` — High-Concurrency Multi-Agent & Fleet Locking Hardening (20–50 Agents)
- **Target:** `src/03_tables.py` (`Guarded`), `src/17_agents_commands.py`, `src/15_records_commands.py`, `src/16d_transients.py`, `src/16b_installs.py`, `src/18b_index.py`, `src/04_zones.py`, `src/19_main.py`.
- **Root Cause & Agent-POV Impact:**
  - Under 20–50 concurrent agents: (1) `cmd_rec new` leaks `Guarded` until exit and calls `emit_records` unlocked; (2) `cmd_tadopt` writes `TRANSIENTS.md` unlocked and non-atomically (`p.write_text`); (3) `save_installs` uses fixed `installs.tmp` unlocked; (4) `index.db` lacks `WAL`, `busy_timeout`, and `Guarded` around `refresh_index`; (5) `write_zone` writes `AGENTS.md`/`RECORDS.md` unlocked; (6) `cmd_claim` doesn't enforce `E021` on claim and there is no `unclaim` / `--steal` / TTL recovery for crashed agents.
- **Exact Design:**
  1. Wrap `emit_records` / `write_zone` in `Guarded(target_path)`, fix `cmd_rec new` with `with Guarded(d / ".genome-rec"):` scoping only ID mint + file create, then `emit_records` under `Guarded`.
  2. Wrap `cmd_tadopt` (`_write_transients`) in `Guarded(transients_path(cfg))` + `atomic_write`, and wrap `save_installs` in `Guarded(installs_manifest())` + `atomic_write`.
  3. Configure `sqlite3.connect(p, timeout=30.0)` with `PRAGMA journal_mode=WAL; PRAGMA busy_timeout=30000;` and `Guarded(index_path(cfg))` around `refresh_index`.
  4. In `cmd_claim`: check if `aid` already holds an `open`/`in-progress` row across `workflows` (proactive `E021` refusal unless `--force`); add `genome unclaim <item>` / `genome claim <item> --steal` (allowed when claim age exceeds `agents.claim_ttl_minutes`, default e.g. `120`, or `--force`, posting audit trail to feed); surface stale claims (>TTL) in `doctor`.
- **Verification Gate:**
  - New `test_genome.py` 40-worker stress test: parallel `rec new ad` + `rec new rg`, parallel `tadopt`, parallel `ask --index`, parallel `claim`/`unclaim`/`--steal` TTL expiry — 0 lost rows, 0 duplicate IDs, 0 sqlite lock errors, 0 corrupted tables.

#### `W4-3` — Agent-UX KPI Benchmarks, Speedup of `test_package_modes.py`, & Eval Expansion
- **Target:** `evals/evals.json`, `evals/make_fixtures.py`, `evals/grade.py`, `scripts/test_package_modes.py`, `scripts/test_genome.py`.
- **Root Cause & Agent-POV Impact:**
  - `evals/` lacks benchmarks for directory anti-sprawl, `wake` token cost & latency, `ask`/`context` precision@k, and multi-agent concurrency; evals 6–8 lack mechanical `checks`; `test_package_modes.py` takes >4.5 minutes due to duplicate full `blueprint check` across all 5 blueprints.
- **Exact Design:**
  1. Add benchmark suite / evals `21–24` to `evals/evals.json` + `evals/make_fixtures.py` + `evals/grade.py`:
     - `E21`: **Cold-Start `wake` KPI** (`elapsed <= 2.0s`, `bytes <= 4096`),
     - `E22`: **Retrieval Precision@3 & Authority** (`ask` on real codebase & multi-doc fixture hits canonical owner in top 3, not `WORKLOG.md`),
     - `E23`: **Directory Sprawl & Placement** (`lint` catches unowned DB/flat dir/dup docs/stray script; `place --file` routes accurately),
     - `E24`: **Multi-Agent Concurrency & `close` Integrity** (concurrent claims + `logged == adopted` enforcement).
  2. Add mechanical `checks` to evals 6, 7, 8 in `evals/evals.json`.
  3. Profile and trim redundant double-execution in `test_package_modes.py` (e.g., check 1 representative blueprint in both modes + all 5 in one mode, keeping full coverage in <90s).
- **Verification Gate:**
  - `python3 scripts/test_genome.py`, `test_package.py`, `test_package_modes.py`, `check_docs_lint.py`, `check_suite_counts.py`, `check_command_map.py`, `check_code_frontier.py`, `check_ps1.py`, `build.py --check`, `mutation_check.py`, and `evals/grade.py` KPI checks all pass green.

---

## 4. Executor Guardrails (Mandatory for Every Wave)

1. **Never hand-edit `scripts/genome` or generated zones in `references/`:** always edit `src/NN_*.py`, bump `VERSION` in `src/01_constants.py` when bytes change, and run `python3 scripts/build.py`.
2. **Stdlib-only, Python ≥ 3.11:** zero third-party imports in `src/`, `project_genome/`, or `scripts/`.
3. **Lint code discipline:** never reuse reserved gaps (`E007, E011, E012`, `W001–W005`). Mint sequentially from `E022+` / `W015+`, and update `references/lint-rules.md` + `src/09c_remediation.py` + `scripts/check_code_frontier.py` in the same commit.
4. **No unrouted docs or duplicate plans:** update this plan's status/evidence in place or record outcomes in `docs/kb/WORKLOG.md` + `docs/kb/TRANSIENTS.md`.
5. **Full verification chain before closing any wave:**
   `python3 scripts/build.py --check && python3 scripts/test_genome.py && python3 scripts/test_package.py && python3 scripts/test_package_modes.py && python3 scripts/check_docs_lint.py && python3 scripts/check_suite_counts.py && python3 scripts/check_command_map.py && python3 scripts/check_code_frontier.py && python3 scripts/check_ps1.py && python3 scripts/genome lint && python3 scripts/mutation_check.py`
