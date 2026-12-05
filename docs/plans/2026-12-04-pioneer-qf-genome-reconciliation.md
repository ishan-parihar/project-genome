# pioneer-qf genome reconciliation — outline

Dated-frozen: drafted **2026-12-04**. Owner of the ruling: ask `Q1` in
`docs/kb/ASKS.md` (operator, grill-me session 2026-12-04): "pioneer-qf's
`Shared/genome_lib` fork reconciles to the single-file CLI lineage." This plan is
the *how*; the ruling is the *whether*.

## Contents

| § | what it holds |
|---|---|
| [Measured state](#measured-state) | what the fork actually is, verified on disk 2026-12-04 |
| [The two paths](#the-two-paths) | upstream-swap vs fork-keep, with the cost of each |
| [Recommended path](#recommended-path) | upstream swap, staged so nothing is lost |
| [Migration steps](#migration-steps) | ordered, each with its verification |
| [What breaks](#what-breaks) | the honest list, including fork-only commands |
| [Not this](#not-this) | what is deliberately out of scope |

## Measured state

All numbers re-derived on this checkout, 2026-12-04:

- `bin/genome` is a **251-line launcher** — argparse wiring that imports
  `Shared.genome_lib` (`from Shared.genome_lib import *`). It carries no
  `VERSION = "…"` line; `genome --version` answers `genome 2026.11.05-21` from
  `Shared/genome_lib/core.py:164`.
- `Shared/genome_lib/` is a **modular fork** of the genome CLI: `commands.py`,
  `core.py`, `lint.py`, `__init__.py` — 10,112 lines total, 47 `cmd_*` functions.
- Command surface vs upstream `scripts/genome` (11,625 lines, VERSION
  `2026.12.04-7`): the fork has **two commands upstream lacks** — `consult` and
  `slate` — and lacks **thirteen upstream has** (`amend`, `atlas`, `context`,
  `list`, `merge`, `recon`, `remediate`, `retire`, `seed`, `supersede`,
  `tadopt`, `transients`, `unclaim`). Every other fork command name exists
  upstream.
- `consult` is not decorative: `genome.toml:92-94` records that AD-035 s7 counts
  consults against a context-pack round cap, and `core/consults.md` is the live
  register. `slate` is the second fork-only surface (its register lives beside
  it — locate before cutover).
- `.genome/` already holds `genome.pre-upgrade` (2026-11-05) and
  `local-patch.diff` (2026-10-28) — a previous upgrade cycle ran here; the fork
  is a *maintained* divergence, not an accident.
- `smoke.yaml` gates on `bin/genome lint`; `bin/smoke` is the repo's health gate.
  Whatever `bin/genome` becomes must keep `lint`/`wake`/`close` working.
- Registry row: `kb /home/ishanp/Documents/github/pioneer-qf` — now reads
  `2026.11.05-21` honestly via `_version_by_asking` (kernel `-7`).

## The two paths

**A — upstream swap (recommended).** Replace `bin/genome` with the single-file
CLI. The fork's own `cmd_upgrade` already implements exactly this: `me` resolves
to `bin/genome`, the swap writes the skill copy's bytes over it, keeps
`.genome/genome.pre-upgrade`, and runs `migrate` + post-upgrade lint. Cost:
`consult`/`slate` disappear as commands; `Shared/genome_lib` becomes dead code;
any script importing `genome_lib` directly breaks. Gain: one CLI lineage, the
whole upstream surface (context packs, atlas, transients, the counts/docs gates),
and the fleet's upgrade dispatch reaches the repo for free forever.

**B — keep the fork, declare it.** Leave `bin/genome` as the launcher; record in
the registry note and `genome.toml` that this KB runs a divergent lineage. Cost:
the fork drifts forever — it is already 3+ weeks and ~10 releases behind, it lacks
`context`/`atlas`/`remediate`, and every upstream fix (like today's
`_version_by_asking`) never reaches it. Gain: `consult`/`slate` keep working
natively. This is the option the Q1 ruling declined.

## Recommended path

Path A, staged so the fork-only surfaces are preserved as *data* before their
commands go away:

1. **Freeze the fork's unique state.** Export `core/consults.md` and the slate
   register to `docs/archive/` (or leave in place — they are data files the
   upstream CLI does not delete). Record in `docs/decisions/` or the worklog that
   `consult`/`slate` were fork-only and are now read-only registers.
2. **Check `genome_lib` importers.** `grep -rn "genome_lib" --include="*.py" .`
   outside `Shared/` — any live importer decides whether `Shared/genome_lib`
   stays (dead but importable) or is archived. `bin/*` siblings may import it.
3. **Run the fork's own upgrade.** `bin/genome upgrade --apply` with
   `GENOME_SKILL=<the -7 skill copy>` — or let `installs upgrade --apply` dispatch
   it (it was excluded from the 2026-12-04 dispatch precisely so this plan, not an
   incidental swap, owns the cutover). The child keeps
   `.genome/genome.pre-upgrade` and writes `local-patch.diff` if it detects one.
4. **Verify the new entry point.** `bin/genome --version` → `2026.12.04-7`;
   `bin/genome wake`, `bin/genome lint`, `bin/smoke` all green; `genome.toml`
   modules list audited — upstream reads the same keys but the fork's config may
   carry fork-only sections (check `consult`/`slate` config keys are inert, not
   erroring).
5. **Retire the fork.** `git rm -r Shared/genome_lib` (archive-never-delete:
   `genome archive` the directory or move under `archive/` per repo convention)
   once nothing imports it. Update `AGENTS.md`/docs that describe the modular
   layout.
6. **Registry.** The `kb` row keeps working — `_version_of` reads `bin/genome`'s
   inline stamp again once it is the single-file CLI. `installs verify` returns
   it to the ordinary BEHIND/dispatch cycle.

## Re-measured 2026-12-05 — the fork's surface is larger than §Measured state counted

The swap was executed mechanically on 2026-12-05 (kernel `-10` copied over
`bin/genome`, verified `wake` works) and then **rolled back the same day**
after the blast radius proved the plan's count wrong. What the fork carries
that upstream has no equivalent for — all live, all wired into `genome.toml`:

- **`[hooks.*]` — a BM25 corpus-injection engine** (`core.py:1397-1508`,
  `lint_hooks`): `hooks.ask/close/plan/wake` each inject ranked rows from
  `epistemological-lenses.md` into command output. This is the repo's
  "which lens applies" mechanism — load-bearing R&D governance, not plumbing.
- **`[rules.*]` — declarative prereg refusals** (`rules.l8_factor` etc.,
  fork E204/E208): positive narrow checks that refuse artefacts which cannot
  be what they claim. `prereg freeze` enforcement lives here.
- **`[ops] alternation_rd_quota` / `alternation_max_rd_streak`** — the Q42
  alternation quota (3 artefacts / streak 5) enforced fork-side.
- **`currency_exempt` and other `[ops]`/`[hooks]` fork keys** — upstream lint
  flags all of them E017 ("unknown key").
- Fork-only commands confirmed: `consult` (AD-035 s7 consult register,
  `core/consults.md` live) and `slate` (caller for
  `scripts/tools/operator_slate.py`).

Post-swap lint under `-10`: 180E/136W — dominated by E020×168 (unadopted
dated files; many are living plans, so blanket `tadopt` is wrong) and
W106×114 (citations of retired PQF-AD-033). Fork-dependent tests fail by
design: `test_genome_cli_parity`, `test_consult_loop{,_wired}`,
`test_hook_engine` (its subject — the hook engine — no longer exists).

**RESOLVED 2026-12-05 (same day):** operator ruled "port hooks+rules to the
kernel first" — done as kernel `2026.12.05-12` (`src/04b_governance.py`:
hooks BM25 injection, rules refusals E212, alternation gate E214/W203,
currency lint W202; all config-driven, silent undeclared). pioneer-qf
`776e6ac1` swapped `bin/genome` to `-12` and declared the four formerly
hardcoded keys; `wake` verified injecting lenses, E017s cleared. Owed:
retire/review the four fork-machinery test files, the 175E/136W lint debt
(E020×168 dated files — many living plans, W106×114 retired-PQF-AD-033
citations), and `consult`/`slate` register preservation notes.

## Migration steps — verification per step

| step | gate |
|---|---|
| 1 freeze | `core/consults.md` + slate register exist under version control; worklog entry names the retirement |
| 2 importers | `grep -rn genome_lib` returns only `Shared/` itself and archived code |
| 3 swap | `bin/genome --version` prints `2026.12.04-7`; `.genome/genome.pre-upgrade` exists |
| 4 entry point | `bin/smoke` green; `bin/genome lint` 0 errors; `bin/genome close` checklist runs |
| 5 retire | `python3 -c "import genome_lib"` fails cleanly; no `genome_lib` references outside `archive/` |
| 6 registry | `installs verify` no longer reports the row UNREADABLE/BEHIND-for-wrong-reason |

## What breaks

- **`consult` and `slate` commands.** Their registers survive as files; the
  commands do not exist upstream. If the consult-cap gate (`genome.toml:92-94`)
  was enforced by fork code, the cap becomes advisory — record that honestly.
- **Direct `genome_lib` importers.** Anything doing `from Shared.genome_lib
  import …` outside the launcher breaks at step 5, which is why step 2 precedes
  it.
- **Config keys the fork invented.** Upstream `lint` may flag unknown
  `genome.toml` keys (E0xx) — expected, fix by removing the dead keys, not by
  keeping the fork alive.
- **The 28 unpushed commits** (`origin/master`) are unaffected — they are repo
  history, not genome state.

## Not this

- **Not a kernel change.** project-genome's CLI is not modified; this is a
  consumer repo migrating onto it. If the migration surfaces a kernel gap
  (e.g. `consult`-style registers deserve a first-class home), that becomes a
  separate audit item, not a fork-preservation argument.
- **Not the fleet PATH migration.** Q1's wave removes *vendored copies*; this
  repo's `bin/genome` is a *fork*, a different defect. Both land in the same
  era but are tracked separately — this plan does not wait for the PATH wave,
  and the PATH wave does not wait for this.
