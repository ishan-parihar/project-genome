# Post-wave audit — 2026-12-04, after the context-engine wave and its gap-closure

Recursive audit round against the six-pillar target (context engine, directory
governance, agent ergonomics, closed-loop lifecycle, multi-agent/fleet, telemetry).
Method: live tree only — `genome wake`/`lint`/`ask`/`context`/`place`/`atlas` run
directly, every gate suite executed, peer work verified byte-for-byte before being
counted. Nothing below is taken from prose.

## 1. Round ledger — what the previous wave actually left

The 2026-12-02 plan (`docs/plans/2026-12-02-…`) landed; its recursive audit
(`docs/plans/2026-12-04-remaining-gaps-…`) named six gaps A–F. This session found a
peer executor's **uncommitted** implementation of part of that plan in the working
tree, verified each piece against the built artifact, fixed what was broken, and
closed the rest. Verdicts:

| item | verdict | evidence |
|---|---|---|
| peer: `wake --json` single-document fix | VERIFIED COMPLETE | `_wake_json` early-returns before any text print (src/11_wake.py); `wake --json` is one parseable line, `json.loads` ok; dead duplicate JSON block removed |
| peer: `installs relocate` + `--dry-run` wiring | VERIFIED COMPLETE | `_relocate` (src/16b_installs.py) re-points only when the stripped path exists, forgets gone rows, dry-run reports `0 to re-point, 0 to forget, 70 unchanged` on this machine |
| peer: numbered-worklog `close` fix | VERIFIED COMPLETE | dir-form branch binds its own `d`, `.gitkeep` excluded (src/12_close.py); pinned by `close_refuses_an_unapplied_ruling` + `forty_workers_close_concurrently` (40/40 entries, numbers 1..40 exactly once) |
| peer: evals `old`-config CLI fallback | VERIFIED COMPLETE (with announcement) | `evals/make_fixtures.py::_old_cli` falls back only with a stderr note; silent substitution would grade the new CLI as "old" |
| peer: `docs/kb/CLOSED.md` entries | PARTIAL — introduced a duplicated header line | fixed this session (the sentence `(a path), and the re-open condition…` appeared twice)
| this session: `genome log` glued an entry onto a newline-less worklog tail | FIXED — `cmd_log` now repairs a missing trailing `\n` before appending; pinned by `log_repairs_a_missing_trailing_newline` | measured live: WORKLOG.md's last byte was not `\n`, doctor's append-only check read the merge as a removed line | |
| Gap A — `test_package` stale-`dist` guard | DONE this session | `main()` calls `test_package_modes.fresh_dist_or_die` (single owner), exits 2 naming `uv build first` |
| Gap B — `wake --compact` | DONE this session | flag registered (src/19_main.py), `_wake_compact` prints `key=value` lines off the shared `_wake_doc`, case `wake_compact_is_dense_key_value` pins no-`{` and `--json` parity |
| Gap C — W010 ×3 (no TOCs) | DONE this session | `## Contents` on SKILL.md and WORKLOG.md, `### Contents` on STATE.md (`###` deliberately: wake shows the first `## ` block and it must stay a State section); `genome lint` now 0 errors, 1 warning |
| Gap D — plan §1.1 dated snapshot | DONE (part 1) | one italic dated-snapshot paragraph; the `check_suite_counts` plans-exemption (part 2) remains open |
| Gap E — fleet verdict unusable / Q1 | OPEN — operator-blocked | `close` now prints `open asks awaiting the operator: Q1` as a `[?]` checklist row every run; the ruling itself is the operator's |
| Gap F — `relocate` docstring + registry rows | DONE (docstring) / OPEN (rows) | docstring re-dated to the measured 70-row registry; the 3 MISSING rows await the Q1 ruling before remediation has a meaning |

## 2. Gate baseline (all executed this session, after the last edit)

| gate | result |
|---|---|
| `python3 scripts/build.py --check` | PASS — `scripts/genome` is 11,586 lines, VERSION `2026.12.04-6` |
| `python3 scripts/test_genome.py` | 81/81 (was 79; +`wake_compact_is_dense_key_value`, +`log_repairs_a_missing_trailing_newline`) |
| `python3 scripts/check_command_map.py` | 58 registered, 58 documented |
| `python3 scripts/check_docs_lint.py` | 11/11 |
| `python3 scripts/check_suite_counts.py` | 14 claims / 7 surfaces, all match |
| `python3 scripts/check_code_frontier.py` | 95 emitted / 96 documented |
| `python3 scripts/check_ps1.py` | ok (468 lines) |
| `python3 scripts/test_package_modes.py` | 8/8 |
| `python3 scripts/mutation_check.py` | 27/27 mutations caught |
| `python3 scripts/test_package.py` | 10/10 after `uv build` (first run proved the new guard's reason to exist) |
| `genome lint` | 0 errors, 1 warning (W014 = Q1, by design), 1 info |
| `genome doctor --strict` | run at close; findings are the known fleet-state ones |

## 3. Six-pillar capability matrix (honest read)

| pillar | status | evidence / remaining gap |
|---|---|---|
| 1. Context engine | STRONG | `wake` (2.8 kB text / `--json` / `--compact`), `ask` (+`--index` BM25, `--all` federation), `context --budget/--path/--for` packs sections with `path:line` citations, `graph`/`place`/`atlas` exist. Gap: `ask` has no `--budget`; `context` is the budgeted path and `ask` does not point at it aggressively enough in its own empty states. |
| 2. Directory governance | STRONG-MINUS | `atlas` prints role/file-count/entry/owner per subtree; `place` routes placement and warns near-duplicates; `ops` topology gates exist (`ops_topology` case). Gap: `dir_roles` is opt-in — a repo that never declares it gets `place`'s fallback table, not enforcement; flat-directory fan-out thresholds are not linted. |
| 3. AXI ergonomics | GOOD | `--json` on 12 commands, `--compact` on wake, `close --json`, definitive empty states, `ERR=2` refusals. Gap: remediation-injected diagnostics are uneven — `doctor`/`lint` name fixes in prose, not always the exact command; TOON-style output is `--compact`-only on wake. |
| 4. Closed-loop lifecycle | GOOD | `close` refuses unapplied rulings (W013 gate, tested), names open asks now, catches `.gitkeep`/placeholder false-ticks, `logged==adopted` enforced. Gap: `close` does not yet verify index freshness (`index --rebuild` staleness is lint's job, not close's checklist). |
| 5. Multi-agent & fleet | ADEQUATE, fleet-debt-bound | 40-worker flock case proves append integrity; claims/feed/inbox exist; `installs relocate` shipped. Bound by reality: 60 BEHIND / 51 UNPUSHED / 3 MISSING rows — all gated on operator ruling Q1, not code. |
| 6. Telemetry & evals | MINIMAL | `evals/` has 16 scenarios + grader; `mutation_check` 27/27. Gap: no Agent-UX KPI benchmarks (wake token cost, ask precision@k, placement accuracy) — the metrics exist implicitly (wake byte counts in tests) but nothing grades them. |

## 4. What remains (next waves, in order)

1. **Operator ruling Q1** (`docs/kb/ASKS.md`) — unblocks Gap E/F fleet remediation and decides vendoring vs PATH. Nothing code-side can substitute.
2. **Gap D part 2** — extend `check_suite_counts.py` to `docs/plans/*.md` with the dated-frozen exemption (a plan declaring itself dated is exempt; a live claim in a non-frozen doc is drift). The exemption is the whole design problem.
3. **`ask --budget`** — point `ask` at `context`'s packing when a byte budget is requested, or document `context` as the budgeted sibling in `ask`'s empty state.
4. **Agent-UX eval KPIs** — add wake-bytes / ask-precision / placement-accuracy cases to `evals/` + a `test_genome` case that fails when wake grows past its byte KPI.
5. **`close` index-freshness check** — one checklist row: `.genome/index.db` older than the newest doc mtime.

## 5. Drift check

Zero doc/config/count drift after this session: `check_suite_counts` 14/7 green,
`check_command_map` 58/58, `build.py --check` clean, no hand-edited generated
zones, no reserved lint codes minted (none needed — no new lint codes this round).

## 6. Second sitting — 2026-12-04 evening (VERSION 2026.12.04-7)

The operator directed full execution of the remaining gaps, naming the path issues
in the unified registry (`~/.config/genome/installs.json`) as the target. Both open
code items closed; the registry itself was recalibrated through the CLI's own
surface, and every path change is re-verifiable because `installs verify` still
reports MISSING/UNREADABLE/STALE by name.

| item | verdict | evidence |
|---|---|---|
| Gap D part 2 — plans count surface | DONE | `check_suite_counts.py` scans `docs/plans/*.md` via `plan_surfaces()`; a file declaring `dated-frozen`/`dated snapshot` is exempt whole, an undeclared plan is held to the AGENTS.md standard; `GENOME_PLANS_DIR` overrides the dir so the gate's own case runs on a scratch dir (parallel cases cannot race the live tree); case `counts_gate_reads_plan_surfaces_with_a_dated_exemption` pins both directions. Live result: 14 claims / **11** surfaces |
| pioneer-qf UNREADABLE | FIXED (kernel) | its `bin/genome` is a 251-line launcher into `Shared.genome_lib`; the VERSION stamp lives in the package, not the entry file. `_version_of` now falls back to `_version_by_asking` — `<cli> --version` parsed for the stamp — only for a row that already reads `?`. The install answers `2026.11.05-21` itself; verify now reports it BEHIND (honest) instead of UNREADABLE (wrong remedy). Case `installs_version_comes_from_a_launcher_that_asks` pins both directions: a launcher that answers is read, one that cannot still reads `?` |
| `my-projects/holon` vendored row | FIXED | unregistered the stub (`my-projects/holon` holds only `.pytest_cache`), registered `agentic-systems/holon` — version 2026.11.05-15, the real checkout |
| `my-projects` kb row | FIXED | unregistered — the directory holds no `genome.toml`/`kb.toml` anymore; the scan that minted the row predates the move |
| `~/.config/opencode/skills` skill row | FIXED | unregistered the container root (no `scripts/genome` at that level); the real copy `…/skills/project-genome` was already registered separately |
| 7 STALE skill/bin rows | RECALIBRATED | re-registered each; the skills roots are symlinks into this repo so disk truth is the live build. `installs verify` now: **all 68 registered install(s) present, versions unchanged, exit 0** (was 3 missing, 1 unreadable, 7 stale) |
| `relocate --dry-run` | clean | `0 to re-point, 0 to forget, 68 unchanged` |

Fleet verdict after recalibration (`verify --against-shipped`, exit 2 by design):
**61 BEHIND, 0 MISSING, 0 UNKNOWN, 0 CORRUPTED** vs shipped `2026.12.04-7` — every
BEHIND row is a fleet-owner decision under open ask Q1, exactly as Gap E scoped.

Gate baseline this sitting: `build.py --check` ok (11,625 lines), `test_genome`
**83/83** (+2 cases), `check_command_map` 58/58, `check_docs_lint` 11/11,
`check_suite_counts` 14/11, `check_code_frontier` 95/96, `check_ps1` ok,
`genome lint` 0 errors / 1 warning (W014 = Q1), `genome doctor --strict` healthy.
Package suites + mutation sweep: see the commit's gate line.
