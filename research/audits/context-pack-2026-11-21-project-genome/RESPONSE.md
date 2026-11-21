VERDICT ON Q1  unsound  — Symlink unification trades multi-copy version drift for direct coupling of all six skill roots and `~/.local/bin/genome` to one mutable working tree, where `src/` or `SKILL.md` edits diverge from `scripts/genome` whenever `scripts/build.py` has not run or refuses an unbumped `VERSION` (`# SECTION B-STATE`, `# FILE: AGENTS.md (lines 1,161)`; `# SECTION F-ANALYSIS`, `# FILE: research/audits/context-pack-2026-11-21-project-genome/MECHANISM.md (lines 1,80)` `F3`). Furthermore, `measure_round.py` is absent from the pack and zero mutation-state harness measurements exist (`# SECTION C-ASK`, `# FILE: research/audits/context-pack-2026-11-21-project-genome/ASK.md (lines 1,64)`), leaving the `1`-inode figure `[UNCONFIRMED]` and runtime blast radius **not in evidence**.

VERDICT ON Q2  relocated  — `KINDS - WATCHED_KINDS` (`# SECTION F-ANALYSIS`, `F1`) leaves both `skill` and undefined `kb` exempt, while `F2`'s allowlist check (`r.get("kind") not in WATCHED_KINDS`) trusts the `installs.json` label and silently skips any unrecognised, future, or misspelled kind. Because `F4` intentionally stops `install.sh` from resetting symlinked skill roots (`"a link, left alone"`) and all 6 `skill` rows now link to the `dev` tree (`# SECTION E-MEASURED`, `# FILE: research/audits/context-pack-2026-11-21-project-genome/E-MEASURED.md (lines 1,42)`), `skill`'s cleanliness invariant already fails and only `project-genome` happens to carry a separate `dev` row.

NUMBERS RECHECKED
- `distinct inodes across all entry points: 1` (`# SECTION E-MEASURED`, `E-MEASURED.md (lines 1,42)`): **unfalsifiable (and formula invalid)** — `measure_round.py` is absent from the pack (`[UNCONFIRMED]`), and the quoted rule `os.stat(<target>/scripts/genome).st_ino for each of 7 paths` cannot literally run on the 7th path `.local/bin/genome`, which is a file symlink rather than a directory containing `scripts/genome` (corroborated by prose in `E-MEASURED.md`).
- `refusal message: refusing: 2026.11.18-4 was released as 9b3310aae5cd9e9f4fe4cc76b003181` (`# SECTION E-MEASURED`, `E-MEASURED.md (lines 1,42)`): **unfalsifiable (and internally anomalous)** — `measure_round.py` and `scripts/releases.txt` are missing (`[UNCONFIRMED]`); additionally the printed digest `9b3310aae5cd9e9f4fe4cc76b003181` is `31` hex characters (`[CERT]` in quoted text), contradicting `# SECTION B-STATE` (`AGENTS.md`) which specifies `scripts/releases.txt` as `VERSION -> sha256` (`64` hex chars), though `F3` verifies the refusal wording and pre-write ordering.
- `78 BEHIND, 58 UNPUSHED` (`# SECTION E-MEASURED`) / `73-row fleet question` (`# SECTION C-ASK`) / `53 registered, 53 documented` (`# SECTION E-MEASURED`) / `7 registry rows` (`# SECTION E-MEASURED`): **unfalsifiable** — `measure_round.py`, `src/19_main.py`, `SKILL.md` command table, `installs.json`, and full `installs verify` output (omitted by `--fast`) are absent (`[UNCONFIRMED]`); `78 BEHIND` conflicts internally with `73-row fleet question` in `# SECTION C-ASK`, and `7` registry rows list `6` `skill` + `1` `dev` (`0` `bin` rows) despite `.local/bin/genome` being one of the `7` entry points.

STRUCTURAL BLIND SPOT  Packaging, untracked-file, and installer-path regressions become locally invisible — By routing all six harnesses and `PATH` `genome` directly into the mutable dev tree and short-circuiting `install.sh` on `[ -L "$CANON_DEST" ]` (`# SECTION F-ANALYSIS`, `F4`; `# SECTION E-MEASURED`), normal usage on the machine bypasses `project_genome/`'s wheel/`runpy` shim and `install.sh`'s clone path (`# SECTION B-STATE`, `AGENTS.md`), making uncommitted/untracked files masquerade as shipped while sdist/wheel omissions and installer breakages go unnoticed until an external clean install.

RECOMMENDATION  Unify the 6 skill roots and `~/.local/bin/genome` onto **one clean dedicated `git worktree` (or single canonical clean clone) checked out at the latest committed/released revision**, leaving the `dev` repo separate (`GENOME_SKILL` / local `./scripts/genome`, already evidenced in `# SECTION A-DELTA`, `DELTA.md`, for explicit pre-commit testing). Cost: one explicit fast-forward/`install.sh` sync step after committing or releasing before all harnesses see changes, plus setting `GENOME_SKILL`/`PATH` when testing unreleased edits.

---

## Lens Audit (`# SECTION G-LENSES`, `LENSES.md (lines 1,51)`)

### L1 — The inode test
- **Inode figure verification:** **Not in evidence.** `measure_round.py` was not included in the pack (`PACK-AS-SENT.md`), so no line in `measure_round.py` can be matched to `# SECTION E-MEASURED` (`1` inode, `614509052`, `[UNCONFIRMED]`). Furthermore, the summary formula in `# SECTION E-MEASURED` (`os.stat(<target>/scripts/genome).st_ino for each of 7 paths`) fails on `.local/bin/genome` (not a directory), confirming the table's producer description is loose or inaccurate even before inspecting the script.
- **Divergence prevention:** **Unsound.** Even if the 7 paths share inode `614509052`, `# SECTION B-STATE` (`AGENTS.md`) retains `python -m project_genome` / `uv tool` / `pipx` / `pip` wheel paths outside `$CANON_DEST`, and inside the single dev repo `scripts/genome` is a compiled artifact of `src/NN_*.py` that can still diverge from `src/` and `SKILL.md` between edits and builds (or on `F3` build refusals).

### L2 — The exemption test
From `# SECTION F-ANALYSIS` (`F1`, `src/16b_installs.py`), `KINDS` has `5` values and `WATCHED_KINDS` has `3` (`[CERT]`), leaving **2 exempt kinds**:
1. **`skill`**: Exempt under the stated invariant `X` = *"`install.sh` owns its bytes and resets it from origin"* (`F1` comment). **Does `X` hold?** **No — falsified by the pack.** `# SECTION F-ANALYSIS` (`F4`) explicitly stops `install.sh` from resetting a symlinked `$CANON_DEST`, and `# SECTION E-MEASURED` lists `6` `kind=skill` rows whose paths now resolve to the mutable `dev` repo (which holds uncommitted work). Any other symlinked skill, non-symlinked skill edited locally, or skill repo missing a duplicate `dev` row holds invisible uncommitted work.
2. **`kb`**: **Not in evidence** — the pack nowhere defines what a `kind="kb"` row points to or whether it holds a git repo/`scripts/genome`, directly contradicting `REVIEWER-PROMPT.md`'s claim that the pack defines every kind.
3. **Label-trust / fail-open gap (`F2`)**: `if r.get("kind") not in WATCHED_KINDS: continue` silently exempts any future kind added to `KINDS` without updating `WATCHED_KINDS`, or any typo/null `kind` in `installs.json`. (Also note `F1` duplicates `WATCHED_KINDS = ("vendored", "bin", "dev")` on consecutive lines.)

### L3 — The refusal-ordering test
Beyond the fixed refusal in `F3` (`if prior and prior != sha: sys.exit(...)` before `out.write_text(built)`), reading all guards and writes for ordering yields:
1. **`F3` (`scripts/build.py`, `# SECTION F-ANALYSIS`) — write before chmod/ledger & bypass flag:** `out.write_text(built)` truncates and overwrites `scripts/genome` in place *before* `out.chmod(0o755)` and *before* `rel.write_text(...)`; an error or interrupt between them leaves a modified `scripts/genome` unrecorded in `releases.txt`. Also `GENOME_NO_LEDGER=1` disables the `prior != sha` guard before writing.
2. **`install.sh` chain order (`# SECTION B-STATE`, `AGENTS.md` + `# SECTION F-ANALYSIS`, `F4`):** `AGENTS.md` states `install.sh` runs `uv tool, pipx, pip, then --skill` — package installation targeting `PATH`/`~/.local/bin/genome` executes *before* `--skill` reaches `F4`'s `[ -L "$CANON_DEST" ]` check (whether an earlier guard protects `~/.local/bin/genome` is **not in evidence** because those lines of `install.sh` are absent).
3. **`F4` (`install.sh` `elif [ -d "$CANON_DEST/.git" ]` branch & Windows parity):** `F4`'s comment states the reset guard inside that path *"checked `scripts/genome` alone, so every other uncommitted file was unprotected"* — leaving `src/`, `SKILL.md`, and `references/` exposed when `$CANON_DEST` is not itself a symlink (including when an ancestor directory is a symlink, since `[ -L "$CANON_DEST" ]` only tests the leaf). Meanwhile `check_ps1.py` (`install.ps1` parity) was last measured `2026-11-05` (`[PRIOR]`, `# SECTION B-STATE`); whether `install.ps1` received `F4`'s `[ -L ]` ordering is **not in evidence**.
4. **Post-write / hollow / unchecked guards elsewhere in the pack:**
   - `# SECTION B-STATE` Rule 10 & `# SECTION D-LAW` (`SKILL.md`) Law 5: `genome q rule` without `--applied` commits the ruling silently and only emits a *post-write* warning on subsequent `genome lint` runs.
   - `# SECTION D-LAW` Law 8: `rec new` can report an ID without guaranteeing the file landed at `docs/decisions/AD-00N*` (requiring manual `ls` confirmation afterwards).
   - `# SECTION B-STATE`: `[core] gate` runs `pytest -q`, which *"has nothing to collect"* (passes trivially while real checks live in standalone scripts).
   - `# SECTION A-DELTA` (`DELTA.md`): parallel `genome lint` hit `67/70` failures (`[UNCONFIRMED]`) from unguarded concurrent build/registry writes.

### L4 — The mutation test
- **Concrete mutation:** Developer edits `src/` and `SKILL.md` in the unified repo on a working branch (or mid-refactor) without bumping `VERSION` in `src/01_constants.py`, and runs `python3 scripts/build.py`.
- **Line that lets it misbehave:** `# SECTION F-ANALYSIS` `F3` (`scripts/build.py`) hits `if prior and prior != sha: sys.exit(...)` before `out.write_text(built)` — preserving `releases.txt` integrity **by aborting the build** and leaving `scripts/genome` on disk at the *previous* bytes. Conversely, if `VERSION` *is* bumped locally and `build.py` runs `out.write_text(built)`, `scripts/genome` is immediately mutated in place on inode `614509052` before tests pass or git commit.
- **What an agent harness sees:** Every harness on the machine (`6` skill roots + `~/.local/bin/genome`) simultaneously reads the edited, uncommitted `SKILL.md` / `references/` while executing either stale pre-edit `scripts/genome` (in the refused-build case) or unverified in-progress `scripts/genome` (in the rebuilt case). **Runtime bounds on live harness failure under this mutation are not in evidence** (`# SECTION C-ASK` Q1; `# SECTION G-LENSES` L4).

### L5 — The blind-spot test
See `STRUCTURAL BLIND SPOT` above: eliminating the install boundary via symlinks (`F4` + `E-MEASURED`) removes all local execution of the packaged `project_genome/` `runpy` shim (`# SECTION B-STATE`) and the `install.sh` clone/upgrade path, hiding packaging omissions, untracked-file dependencies, and unshipped-vs-shipped lag on the author's machine.

---

## Numbers Audit Detail (`# SECTION C-ASK` Q3; `# SECTION E-MEASURED`)

- **Missing producer (`[UNCONFIRMED]`):** Neither `measure_round.py` nor `src/01_constants.py`, `scripts/genome`, `scripts/releases.txt`, `scripts/check_command_map.py`, `src/19_main.py`, `~/.config/genome/installs.json`, nor full `installs verify` output is present in `PACK-AS-SENT.md`. Every empirical figure in `# SECTION E-MEASURED` is therefore **unfalsifiable** from the pack alone.
- **Additional internal arithmetic / count mismatches across the pack:**
  - `# SECTION C-ASK` (`ASK.md`) cites `78 BEHIND` in one sentence and `73-row fleet question` three lines later (`[UNCONFIRMED]`).
  - `# SECTION A-DELTA` (`DELTA.md`) opens with `6` sessions, adds `"six had been created since"`, and reports `14` total sessions (`6 + 6 = 12 != 14` without unstated intermediate runs); also quotes `7 finding(s) across 1 class(es)` followed by `PROPOSE ONLY — 5` (`2` findings unaccounted for in the excerpt).
  - `# SECTION B-STATE` (`AGENTS.md`) lists `59/59 cases` (`2026-11-06`, `[PRIOR]`) despite claiming `check_suite_counts.py` fails on stale `n/n`, whereas `# SECTION A-DELTA` reports `70` cases (`[UNCONFIRMED]`).

---

## Separated Verdicts (per `REVIEWER-PROMPT.md`)

1. **Their finding, verified against the quoted artefact:**
   - `F3` (`scripts/build.py`, `# SECTION F-ANALYSIS`) places `if prior and prior != sha: sys.exit(...)` strictly ahead of `out.write_text(built)`.
   - `F4` (`install.sh`, `# SECTION F-ANALYSIS`) places `if [ -L "$CANON_DEST" ]` strictly ahead of `elif [ -d "$CANON_DEST/.git" ]`.
   - `F1`–`F2` (`src/16b_installs.py`, `# SECTION F-ANALYSIS`) include `"dev"` in `KINDS` (`5`) and `WATCHED_KINDS` (`3`) (`[CERT]`).
   - `# SECTION B-STATE` Rule 8's enumerated codes sum to `16` E-codes and `10` W-codes (`[CERT]`).

2. **Findings prompted by theirs, resting on our own reading:**
   - `measure_round.py` is missing from `PACK-AS-SENT.md`, and `E-MEASURED`'s `os.stat(<target>/scripts/genome)` expression is invalid for `.local/bin/genome`.
   - `9b3310aae5cd9e9f4fe4cc76b003181` in `# SECTION E-MEASURED` is `31` hex characters (`[CERT]`), incompatible with `# SECTION B-STATE`'s `sha256` ledger spec.
   - `78` vs `73`, `6 + 6` vs `14`, `7` vs `5` findings, `59/59` vs `70`, and `6 skill + 1 dev = 7` (`0` `bin` rows) exhibit internal pack inconsistencies.
   - Unification creates `src/`/`SKILL.md`-vs-`scripts/genome` coupling across all 7 paths under `F3` build refusal or mid-edit mutations (`L4`), leaves `skill`, undefined `kb`, and unknown kinds exempt via `F2` (`L2`), leaves post-write/chain-order hazards in `F3`, `install.sh` (`uv tool`/`pipx`/`pip` before `--skill`), `F4`'s `scripts/genome`-only guard, and Rules/Laws (`L3`), and blinds the author's machine to packaging and installer regressions (`L5`).

3. **Unknown / Not in evidence:**
   - All numeric outputs of `measure_round.py` (`1` inode, `614509052`, `2026.11.21-1`, `exit 1`, `md5` invariance, `53/53`, `7` rows' versions, `78 BEHIND`, `58 UNPUSHED`).
   - All `# SECTION A-DELTA` runtime claims (`178 s` parallel run, `E006` non-reproduction, `14/14` `genome_check` via `lib/genome-tools.js`, `0` archives).
   - Runtime behaviour of any agent harness under mid-edit, branch, or dirty working-tree mutations (`L4`).
   - Meaning, paths, and uncommitted-work risk of `kind="kb"`, body of `_uncommitted_cli(p)` (`F2`), unquoted `uv tool`/`pipx`/`pip` and `elif` lines of `install.sh`, and `install.ps1` parity after `2026-11-05`.