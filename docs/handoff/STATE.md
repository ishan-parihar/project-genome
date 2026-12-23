# State

Current snapshot only (no history: that is the worklog). The first `## ` block is
what `genome wake` shows.

### Contents

Newest first; each section is one session's closing snapshot. (`###`, not `##`:
`genome wake` shows the FIRST `## ` block, and that block must stay a State
section — a `## Contents` here would have become wake's state read.)

- [State — 2026-12-23 (Wave 2 kernel vNext core, -6)](#state--2026-12-23-wave-2-kernel-vnext-core-20261223-6)
- [State — 2026-12-23 (Wave 1 kernel hardening, -3)](#state--2026-12-23-wave-1-kernel-hardening-20261223-3)
- [State — 2026-12-05 (federation rulings executed, -13)](#state--2026-12-05-federation-rulings-executed-20261205-13)
- [State — 2026-12-05 (pioneer-qf governance ported, -12)](#state--2026-12-05-pioneer-qf-governance-ported-12)
- [State — 2026-12-05 (operant's six clusters ported, -10)](#state--2026-12-05-operants-six-clusters-ported-10)
- [State — 2026-12-05 (F1 ported, stray vendored CLIs retired)](#state--2026-12-05-f1-ported-stray-vendored-clis-retired-612605-9)
- [State — 2026-12-05 (fleet lint executed, kernel -6)](#state--2026-12-05-fleet-lint-executed-kernel-612605-6)
- [State — 2026-12-05 (post-migration audit executed)](#state--2026-12-05-post-migration-audit-executed20261204-9)
- [State — 2026-12-04 (night, PATH migration executed)](#state--2026-12-04-night-path-migration-executed20261204-8)
- [State — 2026-12-04 (night, Q1 ruled + fleet dispatched)](#state--2026-12-04-night-q1-ruled-and-the-fleet-dispatched-to-20261204-7)
- [State — 2026-12-04 (evening, registry recalibrated)](#state--2026-12-04-evening-registry-recalibrated-and-the-last-codeable-gaps-closed-20261204-7)
- [State — 2026-12-04 (post-wave audit + gap closure)](#state--2026-12-04-post-wave-audit--gap-closure)
- [State — 2026-11-05](#state--2026-11-05-after-the-scaffold-stopped-failing-the-kernels-own-docs-gate-20261105-21)
- [State — 2026-11-02 (estate at shipped version)](#state--2026-11-02-after-the-whole-estate-reached-the-shipped-version-20261102-43)
- [State — 2026-11-02 (census from disk, tier inverted)](#state--2026-11-02-after-the-census-was-measured-from-disk-and-the-tier-inverted-superseded-above)
- [State — 2026-11-02 (census corrected)](#state--2026-11-02-after-the-census-was-corrected-by-running-the-check-20261031-40)
- [State — 2026-11-02 (stale-dist trap)](#state--2026-11-02-after-the-stale-dist-trap-closed-in-the-gate-20261031-40)
- [State — 2026-11-01 (gaps re-measured)](#state--2026-11-01-after-the-remaining-gaps-were-re-measured-20261031-40)
- [State — 2026-11-01 (fleet upgrade shipped)](#state--2026-11-01-after-the-fleet-upgrade-shipped-20261031-40)
- [State — 2026-10-31 (`genome fleet`)](#state--2026-10-31-after-genome-fleet-unified-the-three-upgrade-surfaces-20261031-34)
- [State — 2026-10-31 (upgrade mechanism proved)](#state--2026-10-31-after-the-upgrade-mechanism-was-proved-by-a-real-scoped---apply-20261030-29)
- [State — 2026-10-30 (installer rework)](#state--2026-10-30-after-the-installer-rework-made-one-command-deliver-both)
- [What is deliberately NOT done here](#what-is-deliberately-not-done-here)

## State — 2026-12-23, Wave 2 kernel vNext core (2026.12.23-6)

- **New lint codes (P0-4):** E316 tracked agent-tool residue
  (`.claude/`, `.omo/`, `.cortexkit/`, `.scratch/`, `.wrangler/`,
  `.token-savior-cache.json`, `.aider*`, `.continue/`, `.cursor/`, `.serena/`,
  `.memsearch/`, `.jcode-scratch/`, `.freebuff/`, `.contexty/`; `[ops]
  agent_residue_exempt` allowlists), E317 tracked binary/audit bloat (extended
  `bulk_globs` + `audit/`/`ops_audit/`/`visual-audit/` dirs over `ops.max_bytes`),
  E318 tracked runtime state (`.genome/**`, `*.genome-lock`, `*.pyc`), E319
  stale/undeclared vendored CLI (checksum absent from `releases.txt` and no
  `[core] vendored_cli_patch`), E607 unknown `[typology]` profile, W607
  enabled-without-profile. All six wired through `lint_ops`/`lint_typology_profile`
  with REMEDIATION rows (G/G/X/G/H/T) and `lint-rules.md` entries.
- **Archetype profiles v2 + manual (P0-5):** `TYPOLOGY_PROFILES` gained
  `quant-research` (Shared/data, strategies/mql5, engine, doctrine/, prereg
  frontmatter, sanctioned `archive/`, logs/runs), `infra-docker`
  (`allowed_root_scripts` so declared root entrypoints never false-positive
  W017) and `kb-vault` (the real medical-research/toe Markdown shape:
  `docs/{agents,answer,archive,audit,generated,handoff,plans,playbooks,records,
  registers,kb}`, `research/`, `prereg/`, optional `ontology/`, `genome/kinds/`,
  non-git safe). `references/typology.md` is the 16th manual — 7 classes, 8
  profiles, budgets, auto-archive, categorize, compile — linked from
  `docs/INDEX.md` and README.
- **Self-dogfood (P0-6):** project-genome's own `genome.toml` now declares
  `[typology] enabled, profile = "library"` with honest overrides (state 64k,
  ephemeral 40960 for the long-form dated plans/audits, evidence → docs/kb,
  no required frontmatter on dated files) plus `ops.ci_trigger_exempt = true`.
  `genome lint`: 0 errors.
- **Workspace boundary (OD-6):** `[workspace] boundary_only = true` in a
  genome.toml binds only the directory that declares it; `find_cfg` treats the
  boundary as a WALL — the upward walk stops there, so a child repo (or bare
  dir) beneath a federation root never binds the workspace config, and nothing
  above the boundary captures it either. `workspace_boundary_only` proves all
  three cases.
- **Runtime vs source (P1-1):** the app-health cache moved out of the repo to
  `$XDG_CACHE_HOME/genome/health/<repo-id>.json` (default `~/.cache/genome/`),
  dual-path read keeps the legacy `.genome/app-health.json` fallback;
  `genome state migrate` untracks `.genome/**`/`*.genome-lock`/`*.pyc`
  (`git rm --cached`, files stay on disk — reversible), ensures the ignore
  rules and moves a legacy cache. `genome init` already ignored `.genome/`.
- **Canonical repo-id (P1-2, OD-3=A):** `genome repo-id` implements the
  memory-wire ladder — `[federation] repo_id` → origin owner/repo parsed as
  text from `.git/config` (worktree/commondir aware, no subprocess) →
  sanitized basename, `kb-<slug>` for non-git/KB roots. The same id names the
  health-cache file. Documented in `references/federation.md`.
- **CI hardening (P1-6, OD-2=A):** W018 honours `ci_trigger_exempt = true`
  (whole-repo) alongside the per-path list form. `.github/workflows/ci.yml`
  now triggers on push/PR to main + dispatch, and the excluded-suite triage
  ran: `check_suite_counts` (count drift fixed), `test_typology_phase10a`
  (10/10), `tests/` pytest (29/29), `test_package` (10/10 after `uv build`),
  `test_package_modes` (8/8) all JOIN the gate; `mutation_check` stays
  manual/on-demand, `docs/validate.sh` is a foreign fixture, `evals/grade.py`
  is a driver not a check, `docs_lint.py` is the linter not a suite — each
  reason recorded in the workflow header.
- **Code-free pioneer-qf ports:** E304 `refs()` matches hyphenated stems;
  `replace_row_cells` landed losslessly AND hardened — the pioneer-qf original
  splits on every `|` (an escaped `\|` inside a cell shifts every later index)
  and splices raw values (a newline/pipe in a ruling splits the row); ours
  splits on unescaped pipes only and normalises the written cell exactly like
  `fmt_row` — redteam2 R3 caught both halves. Module docstring blurbs added.
- **Packaging defects the triage surfaced (fixed, not excluded):**
  `check_command_map` flagged `repo-id`/`state` undocumented → SKILL.md command
  map rows; the sdist shipped README links to TODO.md/CONTRIBUTING.md it did
  not ship → both added to `pyproject.toml` sdist include; the same gate
  reported 4 orphan doc pages → README's Documentation list now links
  ARCHITECTURE/INDEX/PUBLISHING/installer-guard-parity (and typology.md), so
  `docs_lint.py` exits 0 on the live tree too — it had been failing silently.
- **VERSION 2026.12.23-6** (-4 carried the first build, -5 the escape-aware
  `replace_row_cells`, -6 the boundary wall; each bump is the ledger doing its
  job). sha256 `f7d796a1530ca12ff50ab9b815ac8aa57fd7dc1b3a72e3cf8b8d4d7b45ab04cb`.
  Gates: frontier 140 emitted / 141 documented / 0 phantom / 0 undocumented,
  docs-lint 11/11, counts 16/16, command-map 64/64, test_genome 97/97,
  typology 10/10, pytest 29/29, bundle_repro (in pytest), test_package 10/10,
  test_package_modes 8/8, `build.py --check` clean, py3.11 ast.parse clean,
  self-lint 0 errors.

## State — 2026-12-23, Wave 1 kernel hardening (2026.12.23-3)

- **Frontier/docs parity (P0-1):** `check_code_frontier.py` now sees every code
  shape the kernel emits — `[A-Z]{1,3}\d{3}` literals, else-arm strings and
  `_v3_findings` parameters — and reads `references/v3.md` alongside
  `lint-rules.md`. The typology section of `lint-rules.md` gained the missing
  rows (E030, W030, E310, E315, E601–E603, W603–W606) and `v3.md` documents
  OB001–OB009 / PR001–007. Gate: 134 emitted, 135 documented, 0 phantom,
  0 undocumented.
- **Rule 8 told the truth (P0-2):** AGENTS.md now states the family-range
  convention (flat E/W series plus the E3xx/W6xx/OB/PR families) with the real
  flat counts — 20 E / 15 W — instead of the stale "max E030" claim;
  `check_suite_counts` scans the same widened code shapes. 16 claims across
  13 surfaces match the code.
- **One builder (P0-3):** `build_singlefile.py` is retired; `scripts/build.py
  --single-file` writes `dist/genome.py` with the py3.11 AST + stdlib-import
  checks, and `--check` covers both modes. `test_bundle_repro.py` drives the
  consolidated path (2/2). The superseded 2026-11-01 and 2026-11-26 gap
  outlines moved to `docs/archive/` with tombstones; the live plan stays
  `2026-12-04-remaining-gaps-after-the-2026-12-02-wave.md`.
- **Vendored patches upstreamed (P0-8):** the holon py3.11 f-string fix landed
  at `src/18a_kinds.py` (`cmd_show` relation labels join via a local `names`
  variable — PEP 701 nesting is gone; `python3.11 -c 'ast.parse'` on the built
  file passes, and `build.py` now runs a tokenize-based same-quote f-string
  check so a ≥3.12 host cannot wave a 3.11-incompatible build through).
  sourcehound's two kernel hunks landed: `third_party_licenses` →
  `THIRD_PARTY_LICENSES.md` as a module-less `[paths]` role (opt-in by
  design — no MODULE_ROLES entry, so `init`/`doctor` do not mandate a file
  most repos lack) and the rust lint suggestion is now
  `cargo clippy --workspace --all-targets -- -D warnings` (both intents:
  workspace coverage AND all targets, keeping `-D warnings`). operant's six
  clusters were already upstream since -10 (commit 931b854); pioneer-qf's
  -12 follow-ups are NOT upstream — the domain-bound ones (RG-092 gate,
  prereg rho_max criterion, wake briefing fields) cannot move into the
  generic kernel, the generic ones (E304 hyphenated stems, W204/W205,
  replace_row_cells, plan_question_tokens) are Wave 2 candidates; the full
  delta matrix is in the R03_E1 exec report.
- **VERSION 2026.12.23-3** (two bumps this wave: -2 carried the v3 +
  builder work, -3 the P0-8 ports). Gates: frontier 134/135/0/0, docs-lint
  11/11, counts 16/13, test_genome 93/93, typology 9/9, bundle_repro 2/2,
  `build.py --check` clean, py3.11 parse clean.

## State — 2026-12-05, federation rulings executed (2026.12.05-13)

- **Q38 fixed:** `_package_upgrade` printed `uv/pip install project-genome` —
  dead ends, the package is not on PyPI. It now derives the kernel checkout
  from the reference path (`ref.resolve().parent.parent`) and prints
  `uv tool install --force --from <repo> project-genome` / `pipx install
  --force <repo>`.
- **Q37 fixed:** this repo now has `.githooks/pre-commit` (core.hooksPath
  set) running `scripts/build.py --check` BLOCKING, then the docs gate in
  warn mode from the in-repo copy — portable, and install-docs-gate skips
  the repo by design. The stale-kernel-shipped-once condition is now gated.
- **Q35 verified already-fixed:** `_append_only_violations` does per-commit
  attribution (`was_pub and line not in now`) — a same-content rewrite whose
  line survives is silent, exactly the entry-set semantics the ask asked for.
- Suite 92/92; counts claim updated to 12,708 lines.

## State — 2026-12-05, pioneer-qf governance ported (2026.12.05-12)

- **Operator ruling: port hooks+rules to the kernel before pioneer-qf's fork
  retires.** New `src/04b_governance.py` carries the fork's four mechanisms,
  fleet-generic (the fork hardcoded PQF paths/vocabulary; the port takes them
  from config): `[hooks.<cmd>]` BM25 corpus injection into
  wake/ask/close/plan/q/rec/hyp/prereg (`_inject`, stderr under `--json`,
  fail-closed); `[rules.<id>]` declarative refusals at plan / hyp.add /
  prereg.freeze (E212); the alternation gate — `ops.alternation_cycles` glob +
  `ops.alternation_settlement` registry + `ops.alternation_rd_quota` (E214/W203);
  and banned-vocabulary lint — `ops.currency_terms`/`currency_scope`/
  `currency_exempt`/`frozen_globs` (W202). Lint codes E211/E213/W203 run in the
  unfiltered pass; all four are silent when undeclared.
- `Cfg` gained `hooks`/`rules` as open sub-tabled sections (like kinds/views —
  member names are the repo's own, exempt from key checks). `ops` gained the
  seven alternation/currency keys. Codes classified in 09c; documented in
  references/lint-rules.md (which also gained the missing E311–E314 rows the
  -10 port owed). Case `governance_hooks_rules_alternation` pins all four
  mechanisms plus the undeclared-silent contract. Suite 92/92.
- **pioneer-qf swap is now unblocked mechanically** but still owed: its
  genome.toml needs `alternation_cycles`, `alternation_settlement`,
  `currency_terms`, `currency_scope` declared (the fork hardcoded them), plus
  the fork's seven `law_owners` paths folded into `currency_exempt`. The
  180E/136W post-swap lint debt (E020×168, W106×114) remains a separate
  reconciliation pass.

## State — 2026-12-05, operant's six clusters ported (2026.12.05-10)

- **All six of operant's vendored-genome feature clusters are upstreamed**
  (operator ruling: port all six, keep operant vendored + declared). The port:
  coverage gate E311–E314 (`ops.coverage_*`, doc-claims/library/gates script
  lints — operant's E019–E021 renumbered to avoid kernel collisions), path-scoped
  claims (`genome claim --paths/--release` + `claims.md` ledger + `_paths_conflict`),
  `genome label` (next `iter-N` read from `origin/main`), `core.ledger_tocs`
  generated TOC zones re-emitted by `emit`/`log`/`post`/`emit_all`, the
  `claimed-by` `@`-charset fix (worktree agent ids could claim but never `done`),
  and outline workspace detection (`members`, `o_gate` override, `o_crate_edges`).
- **operant's `genome.toml` now declares `vendored_cli_patch`** naming all six
  clusters and noting they are upstreamed at -10; the declaration can drop when
  the vendored copy is re-vendored at -10 and the diff re-measured.
- Case `operant_port_features` pins ledger TOCs, path claims (conflict refusal,
  `@`-suffixed ids), and the E311 coverage gate both directions. Suite 91/91.
- Remaining owner-side queue unchanged: W014 ask rulings, pioneer-qf fork
  reconciliation, 6 no-remote repos, fleet CI debt (documented in
  `docs/audit/2026-12-05-fleet-ci-audit.md`).

## State — 2026-12-05, F1 ported + stray vendored CLIs retired (2026.12.05-9)

- **holon's F1 patch is upstreamed.** W00A/W00B (the pointer_ignore suppression
  audit: an entry that suppresses nothing, or a glob matching no file, is named;
  an inline `#` reason exempts) plus the W006 date-strip, ported verbatim from
  `9510b35`'s vendored build into `09_lint_checks.py`. Codes classified L/L;
  case `pointer_ignore_audit` pins reasoned-vs-unreasoned both directions.
- **-9 hardened the port against the fleet it was built for.** `lstrip("./")`
  ate the dots of `.tmp-test/` and the `..` of sibling paths — now strips `./`
  segments only. Existence checks consult `evidence_roots`: a suppression whose
  target lives under a declared sibling root is LIVE (pointer_exists never
  reads those roots), not a W00A; W00B's parent-dir probe reads all roots.
  `re.split` positional `maxsplit` (3.13 DeprecationWarning) → keyword.
- **sourcehound's vendored -21 was secretly patched** — 3 hunks vs the
  ledger-clean -21 (a `third_party_licenses` path role + a clippy string),
  never declared. Now declared in its `genome.toml` with the measured diff.
- **4 stray vendored CLIs retired** the migration missed (unregistered repos):
  journal, stage-diagnostics, self-improve-plugin, vosilence — all committed,
  self-improve pushed; the other three have no remote. hermes-prime-bridge and
  paperclip-zeroclaw-adapter hold UNCOMMITTED vendored upgrades (foreign
  in-flight) — left alone. All four registered as `kb` rows.
- **E512 stays in holon's vendored copy** — it's a domain rule (next_rung needs
  axis) that belongs in `holon/integrity/lint.py` beside E514, not the kernel.
- **First sweep paid off:** federation's 11 dead suppressions now carry `#`
  reasons (instance homes, renamed ventures, operant tmp dirs); technical-
  authority's `"""` string form couldn't carry a reason at all — the triple
  quote defeats the comment pairing — converted to a single-quoted string with
  one honest reason. Federation E003 (V-142) also closed. Holon lints clean.
- **Gate baseline:** suite 90/90, counts 14/12, docs-lint, command-map, ps1, lint 0E/1I.

## State — 2026-12-05, fleet lint executed, kernel -6 (2026.12.05-6)

- **The fleet lint punch list was executed repo by repo.** ~35 repos swept;
  mechanical findings fixed and pushed (E020 adoptions, E003/E010 register
  arrows, W009 doc links, E022 runtime-file ignores, W105 via -2). Detail:
  `docs/audit/2026-12-04-fleet-post-upgrade-lint.md` addenda.
- **Two kernel gaps found by the sweep, both closed at -6.**
  `evidence_roots` ([core], repo-relative extra roots) lets a federation
  register cite sibling checkouts — federation declares the fleet roots.
  `key_fields`/`retired_states` + E513 ported from holon's vendored patch
  (689f2c4): a kind can declare a composite identity, live duplicates flag,
  tombstones don't occupy the key; a `key_fields` entry that is not a field
  is E501, never a silent no-op. holon lints 0E under the PATH kernel now.
- **Owner-side residual, documented not fixed:** operant 188E/8W under the
  new kernel (its vendored -15 carries patches; reconciliation is the
  declared-patch decision), pioneer-qf 181E (fork, plan staged), federation
  ~15 W014 open asks, artificial-route 15 W014, holon 4 W006 duplicate plan
  owners, ishan-parihar 10 W008 README paraphrases. No-remote repos hold
  commits locally: vosilence, stage-diagnostics, c-suite-agents-mcp,
  lifeos-bot, lifeos-saas, law-of-one-india-website.
- **Gate baseline:** `build.py --check` clean (11,747 lines), `test_genome`
  89/89, counts 14/12, docs-lint 11/11, command-map 58/58, ps1 ok.

## State — 2026-12-05, post-migration audit executed (2026.12.04-9)

- **The post-migration audit found three real gaps; all three are closed.**
  Plan: `docs/plans/2026-12-05-post-migration-gap-audit.md` (operator ruled:
  execute all, PATH-only docs, include G3).
- **G1 — `installs scan` phantom rows, fixed.** It compared *resolved* skills-root
  paths against *unresolved* registered paths; on this machine all six
  conventional roots symlink to the kernel repo, so every scan exited 2
  reporting the repo "unregistered skill" twice — and suggested registering
  locus 1 as an install. Now resolved-vs-resolved with dedup; live scan is
  clean, exit 0. Pinned by `installs_scan_silences_symlinked_registered_roots`.
- **G2 — adoption docs were still teaching vendoring.** `adoption.md`,
  `SKILL.md` cold-start, `agents.md`, `ops.md` now lead with PATH install;
  vendoring documented only as the declared-patch exception (PATH-only ruling).
- **G3 — `installs list` annotates the new shape.** CLI-less kb rows read
  `none (PATH install)` instead of a bare `none` that looked like "unknown".
  Pinned by `installs_list_names_a_path_install`.
- **Gate baseline:** `build.py --check` clean (11,657 lines), `test_genome`
  86/86, counts 14/12, docs-lint 11/11, command-map 58/58, ps1 ok, lint 0E/1I.

## State — 2026-12-04 (night), PATH migration executed (2026.12.04-8)

- **Q1's ruling is now the fleet's shape.** All pushes landed: 58 repos pushed
  (4 needed integration — n8n-compiler rebased, memory-wire and artificial-route
  stash/rebase/pop with clean restores, AlphaForge pushed to its gitlab `origin`
  because `github/main` diverged 303/310 — that divergence is owner work).
  mindstrata's push is gated by its own `gate --full` pre-push hook.
- **56 repos migrated to PATH installs.** Each vendored `scripts/genome` was
  removed in a `chore(genome): retire vendored CLI` commit; live doc references
  rewired in 5 repos (switchpost, artificial-route, aportal, mindstrata);
  historical/audit docs deliberately untouched. Registry rows re-registered
  `vendored` → `kb` (version `none`): the kernel already treats a CLI-less KB as
  healthy, and dispatch skips it (`_repo_cli` is None).
- **A kernel gap the migration exposed is fixed.** `verify --against-shipped`
  reported all 56 healthy kb rows MISSING — "the registered path does not exist"
  about paths that exist. It now skips `kind=kb` rows with no local CLI, pinned
  by `installs_against_shipped_skips_a_kb_with_no_cli` (suite 84/84,
  VERSION `2026.12.04-8`).
- **3 vendored copies remain, by declaration.** holon (F1 W00A/W00B rules the
  release bytes would drop), operant, sourcehound — each needs its patch ported
  to the kernel or a ruling to drop it before it can migrate.
- **Fleet lint debt is itemized for owners.** The -7 upgrade surfaced 150
  findings across 30 repos — punch list at
  `docs/audit/2026-12-04-fleet-post-upgrade-lint.md`; 75 are mechanical
  `genome tadopt` E020s, the rest is per-repo judgement.
- **Gate baseline:** `build.py --check` clean (11,633 lines), `test_genome`
  84/84, counts 14/11, docs-lint 11/11, command-map 58/58, ps1 ok, lint 0E/1I.

## State — 2026-12-04 (night), Q1 ruled and the fleet dispatched to 2026.12.04-7

- **Q1 is ruled: PATH installs.** The grill-me session ruled vendored copies are
  the legacy path — `uv tool` / PyPI is the target for every activated genome;
  vendored `scripts/genome` copies migrate to PATH installs at cutover, with the
  copy removed and docs/commands rewired then. Ruling recorded via `genome q rule`
  (applied) and in `docs/PUBLISHING.md` ("Ruled 2026-12-04" under the install-paths
  table); W014 clears on the next lint. Dispatch still went first, per the ruling's
  order: upgrade vendored copies to `-7`, migrate later.
- **The `-7` dispatch landed fleet-wide and every copy is committed.**
  `installs upgrade --apply`: 59 rows dispatched — **56 landed at
  `2026.12.04-7`** (27 clean-ok, 29 upgraded-but-BROKEN where the new kernel's
  lint surfaced each repo's own pre-existing debt, e.g. E020 undated-file rows —
  owner work, not dispatch failure), **3 skipped on declared local patches**,
  **0 failed**. Each landed `scripts/genome` was committed per repo
  (`chore(genome): upgrade vendored CLI to 2026.12.04-7`, 56 commits). Registry
  rows updated by the dispatch; `installs verify` stays all-68-clean.
- **Push audit produced, awaiting the operator's go.** 58 repos carry unpushed
  commits (holon 970, technical-authority 68, pioneer-qf 28 among the largest);
  5 repos have no upstream at all (operant, c-suite-agents-mcp, lifeos-bot,
  lifeos-saas, law-of-one-india-website). "Push everything" was ruled — the list
  was presented for confirmation before any push ran.
- **pioneer-qf reconciliation is planned, not executed.** The fork
  (`bin/genome` launcher → `Shared/genome_lib`, 47 commands incl. fork-only
  `consult`/`slate`) gets an upstream-swap plan at
  `docs/plans/2026-12-04-pioneer-qf-genome-reconciliation.md`: freeze the fork's
  unique registers as data, run its own `upgrade --apply`, retire
  `Shared/genome_lib`. It was deliberately excluded from the `-7` dispatch so the
  plan owns the cutover.
- **Gate baseline:** unchanged from the -7 close — `build.py --check` clean,
  `test_genome` 83/83, docs/ps1/counts/frontier gates green, `genome lint`
  0E/0W expected once W014's ruling propagates (Q1 now ruled).

## State — 2026-12-04 (evening), registry recalibrated and the last codeable gaps closed (2026.12.04-7)

- **Every codeable gap in the 2026-12-04 plan is now closed; only the operator's Q1
  ruling remains.** Second sitting, same day: `check_suite_counts.py` learned to
  scan `docs/plans/*.md` (dated-frozen/dated-snapshot files exempt, `GENOME_PLANS_DIR`
  for the gate's own scratch-dir test — 14 claims / 11 surfaces), and
  `_version_of` gained `_version_by_asking`: a launcher-style entry point that
  carries no inline `VERSION = ` stamp (pioneer-qf's `bin/genome` →
  `Shared.genome_lib`) is now asked `--version` instead of being called UNREADABLE
  with a remedy that cannot apply. Pinned by
  `installs_version_comes_from_a_launcher_that_asks` and
  `counts_gate_reads_plan_surfaces_with_a_dated_exemption`; suite 83/83.
- **The unified registry is recalibrated and verify is the error instrument.** The
  3 MISSING rows were path issues, fixed through the CLI's own surface:
  `my-projects/holon` (a `.pytest_cache` stub) unregistered and
  `agentic-systems/holon` registered as vendored (2026.11.05-15); the `my-projects`
  kb row (no `genome.toml` left) and the `~/.config/opencode/skills` container-root
  skill row (the real copy is registered one level down) unregistered; the 7 STALE
  skill/bin rows re-registered at disk truth. `installs verify` now prints **all 68
  registered install(s) present, versions unchanged, exit 0** — and still reports
  by name, so the next bad path is one verify away. `--against-shipped` reads
  61 BEHIND / 0 MISSING / 0 CORRUPTED, every BEHIND a fleet-owner call under Q1.
- **Gate baseline:** `build.py --check` clean (11,625 lines), `test_genome` 83/83,
  `check_command_map` 58/58, `check_docs_lint` 11/11, `check_suite_counts` 14/11,
  `check_code_frontier` 95/96, `check_ps1` ok, `genome lint` 0E/1W (W014 = Q1),
  `genome doctor --strict` healthy.

## State — 2026-12-04, post-wave audit and the remaining-gaps closure (2026.12.04-6)

- **The 2026-12-02 wave's leftovers are closed except the operator's own question.** A
  peer executor's uncommitted work (wake `--json` single-document fix, `installs
  relocate` + `--dry-run`, the numbered-worklog `close` fix, the 40-worker flock
  case, the unapplied-ruling `close` gate, the evals old-CLI fallback) was verified
  against the live tree and landed with this session's additions: `wake --compact`
  (the W3-1 flag the plan named and the kernel lacked), the `test_package` stale-`dist`
  guard (one owner: `test_package_modes.fresh_dist_or_die`, exit 2), `close` naming
  open asks, the `_relocate` docstring re-dated to this machine's measured 70-row
  registry, TOCs on `SKILL.md`/`STATE.md`/`WORKLOG.md` (W010 ×3 gone — `genome lint`
  is 0 errors, 1 warning: W014, the operator's Q1), and the 2026-12-02 plan's §1.1
  marked a dated snapshot. Audit record: `docs/audit/2026-12-04-post-wave-audit.md`.
- **Still open, and it is the operator's, not the code's:** Q1 (vendoring vs PATH
  installs) has been open 33 days; the 3 `installs verify` MISSING rows and the
  60 BEHIND / 51 UNPUSHED fleet rows all wait on that ruling. `close` now names the
  open ask on every run so it cannot sit invisible again.
- **Gate baseline after this session:** `build.py --check` clean, `test_genome`
  81/81, `check_command_map` 58/58, `check_docs_lint` 11/11, `check_suite_counts`
  14/7, `check_code_frontier` 95/96, `check_ps1` ok, `test_package_modes` 8/8,
  `mutation_check` 27/27, `genome lint` 0E/1W. `test_package` 10/10 re-run after
  `uv build` (the stale-dist guard now refuses the cryptic failure it replaces).

## State — 2026-11-05, after the scaffold stopped failing the kernel's own docs gate (2026.11.05-21)

- **THE KERNEL'S DOCS GATE FAILED THE KERNEL'S OWN SCAFFOLD, AND THE GATE HAD NEVER BEEN RUN ON THE SCAFFOLD.** `genome init` wrote a README linking only `docs/handoff/README.md`, while init also creates `docs/RUNBOOK.md` (every profile) and `docs/INDEX.md` (the ops module). D003 calls a docs page an orphan when no README and no doc page links it, so the scaffold the kernel ships failed the kernel's own gate on every profile: **1 hard failure for software and team, 2 for research**. Measured on all four profiles before, **0 hard failures on all four after**. `src/13_init.py` now links `docs/RUNBOOK.md` (core), `docs/INDEX.md` (ops) and `docs/OUTLINE.md` (outline), each conditional on the module that writes the page — a core-only repo never points at a file it did not create.
- **THE GUARD FOLLOWS THE GATE'S OWN EXEMPTION RULE, NOT A STRICTER ONE.** The existing case `init_scaffold_has_no_dangling_pointer` now asserts every reader-facing docs page the scaffold created is linked. The first version of that assertion was WRONG and the test caught it: it flagged `docs/RECORDS.md` and the internal agent dirs, which D003 already exempts. A test stricter than the rule it checks fails on correct code.
- **MUTATION-TESTED, AND THE HARNESS CAUGHT MY OWN ORDERING ERROR.** Two mutations, both caught: `init-no-readme` and the new `init-readme-no-docs-links`. The battery first refused with "not in the shape this mutation expects", and that was not a defect in the mutation — **the harness builds its worktree from HEAD**, so with the fix uncommitted both the control and the mutation ran against pre-fix bytes. A mutation measured against uncommitted bytes proves nothing. Suite **58/58**, battery **14/14**, gate green.
- **THE FLEET IS AT `-21`.** Dispatch: dry run **78 ok, 0 skipped, 0 failed**; applied **77 ok, 1 skipped (local patch), 0 failed, 0 BROKEN**; second run **0 ok, 1 skipped, 0 failed**. The 1 skipped is `holon`, which DECLARES `vendored_cli_patch` — the release bytes would drop its own F1 rules, so the guard refused and asked first. **Read as bytes rather than version strings: 74 of 75 vendored copies carry the docs-index fix, the single exception being `holon` by declaration.** All four loci read `-21` and carry the fix: kernel `src/`, the canonical skill copy (five roots are relative symlinks at it), the uv package, and PATH `genome --version`.
- **THE SIX REPOS THAT CARRIED THE SCAFFOLD'S BROKEN POINTER ARE STILL CLEAN.** All six: **README tracked, lint 0 errors, doctor healthy, 0 docs hard failures**. Two of them (`e19`, `e21`) live under `knowledge-bases/ontology/`, not `custom/` or `research/` — the path in the earlier note was wrong, and the corrected paths are here. Their `scripts/genome` rows are dirty because the dispatch writes bytes and does not commit; that is each owner's call.
- **pioneer-qf: doctor healthy, SMOKE-OK (7 green), vendored CLI committed and pushed (`36b24ff7`)**, byte-identical to the kernel's build.

## State — 2026-11-02, after the whole estate reached the shipped version (2026.11.02-43)

- **The fleet is byte-current. Zero rows behind.** `installs verify --against-shipped`
  answers `all 89 registered install(s) at the shipped version 2026.11.02-43`, exit 0.
  The same command this morning answered `81 behind`. The dispatch ran, the four
  skill roots and the global uv binary were brought up, and the one row upgrades
  could not reach on its own was reached by hand: **`operant`, at `2026.10.21-2`,
  committed and clean, nine releases back.**
- **Why it needed a hand.** The dispatch delegates to each repo's own vendored CLI,
  and that nine-release-old build refuses its own swap when the file's checksum does
  not match the recorded release. The escape hatch is `--accept-patch-loss`, safe here
  because the old CLI writes `.genome/genome.pre-upgrade` and `.genome/local-patch.diff`
  (196 KB) before it touches anything. The 1883/67 diff was release drift, not local
  work — recorded in the commit that landed it (`chore(genome): vendor the CLI at
  2026.11.02-43`, operant `724b1996`). Its 8 in-flight Rust files were left unstaged.
- **The remaining question is unchanged and still not this seat's: 72 rows hold the
  shipped bytes without having committed them.** The disk says `-43`, HEAD says older,
  and ` M scripts/genome` is one `git restore` away in each. `verify` reads the disk, so
  it reports all of them healthy; the UNCOMMITTED class is now printed but deliberately
  not gated on the exit code, because a repo that intentionally gitignores its copy is
  healthy. Whether each row is tracked or generated is 72 owners' call, not one ruling.
- **The skill roots are symlinks at one canonical copy, and that is the answered shape.**
  `.claude`, `.zcode` and `.codex` each hold a *relative* link at
  `~/.agents/skills/project-genome` (computed, not hardcoded — a fixed `../.agents/…`
  resolves to `~/.claude/.agents/…`, which is the second broken link the installer's
  sandbox test caught). All four now serve `2026.11.02-43`.
- **The outward surface is folded in.** `doc` and `install-script-creator` were
  standalone skills whose subject met the genome at the same seam; both are now
  references (`references/docs.md`, `references/installer.md`) with their validators
  under `scripts/docs/`, and the two old directories are compatibility aliases. The
  third, `operant/skills/workspace-lint`, was absorbed as a *router* to the `ops`
  module rather than a fourth copy — the kernel already owned that job class with
  codes. Nothing was deleted anywhere.
- **What this seat has not done, and will not unilaterally:** commit any of the 72
  uncommitted rows, or touch operant's `fleet-hold` branches and 3 stashes.

## State — 2026-11-02, after the census was measured from disk and the tier inverted (superseded above)

- **The fleet upgrade landed. All of it. Nothing committed it.** Running the census
  the plan actually specifies (sha256sum per registered row against the shipped reference,
  resolving symlinks, then asking git what HEAD holds) measures: **85 rows = 11 current,
  3 behind, 3 nofile, and 68 UNCOMMITTED** — `2026.10.31-40` on disk with an older
  `scripts/genome` at HEAD and ` M scripts/genome` in `git status`. In
  `webdev/webdev-portfolio` that diff is `1 file changed, 1639 insertions(+), 16 deletions(-)`.
- **This dissolves Tier 0's premise.** There is no revert class to instrument: yesterday's
  "2 reverts" came from reading the registry's `version` column and inventing a git story
  from it. Measured: `pioneer-qf` is genuinely behind (a `kb` row, no `scripts/`), `holon`
  is **current on disk but uncommitted**, `operant` is genuinely behind at `2026.10.21-2`,
  committed and clean, nine releases back.
- **And the estate's own check cannot see the real problem.** `installs verify
  --against-shipped` reads disk and answers `2 behind, 0 unknown, 0 corrupted` — it never
  asks git, so 68 repos whose working trees are one `git restore` / `checkout .` / `clean
  -fd` away from a nine-release regression are reported as fine. **The guard verifies a write
  landed; nothing verifies it stayed landed.** That is the gap, and it is one rung below Q1.
- **The gate is green and current regardless of that.** `[core] gate` builds before it
  measures; a stale `dist/` fails by name; PQ-5 closed in code and PQ-4 as a non-issue;
  E018 has its row; the catalogue is current (15 E / 10 W, free E019/E020/E021). Full gate
  exit 0: `uv build` → 39/39 → 8/8 → 5/5 → `--check` → `check_ps1`.
- **Tier 1 is a missing module, not a renumbering** — the `kb` protocol is an unratified
  proposal scoped to a module this repo does not run; `tadopt` + the transients register
  come first.
- **What this seat has not done, and will not unilaterally:** commit any of the 68
  uncommitted upgrades (68 owners' trees, each with its own WIP — holon's +1639 is real
  work, not noise), touch operant's `fleet-hold` branches, or re-apply any write. The
  reproducible census tool runs the three-way disk/HEAD/registry question in about a
  second and writes nothing.

## State — 2026-11-02, after the census was corrected by running the check (`2026.10.31-40`)

- **The estate census was wrong by one repo, and the missing row is nine releases behind.**
  Tier 0.1's step 1 — `genome installs verify --against-shipped` — was never executed;
  running it now names **`agentic-harness/operant` BEHIND at `2026.10.21-2`** (sha
  `ee03491721ed`, clean tree, so it was *never upgraded*, not reverted) alongside
  `pioneer-qf`. Verbatim: `2 behind, 0 unknown, 0 corrupted`. It carries 2026-11-01
  rollback artefacts (`.genome/genome.pre-upgrade` at `-39`, `genome.pre-2-full`) showing an
  upgrade that reached `-39` and was rolled back, 5 `fleet-hold-*` WIP branches and 3 stashes.
  **And its own 2026-10-28 worklog already ruled on its copy**: *fork-without-intent — should be
  deleted in favor of the PATH install + `genome upgrade`*. So the true figure is **73/76
  vendored rows current**, not 75/76.
- **Two structural facts the census hid.** `pioneer-qf` is a **`kb` row** (an activated genome
  with no `scripts/` copy at all), a fourth kind beside vendored/skill/bin — so "the estate's
  copies" is not one population. And `holon/scripts/genome` is a **symlink** into
  `holon/holon/vendor/genome.py`, a target `installs verify` does not resolve, so holon is
  invisible to the fleet-wide check rather than measured by it. Q1's options now carry that.
- **The gate builds before it measures, and a stale `dist/` fails by name.**
  `[core] gate` starts with `uv build --wheel --sdist`; `test_package_modes.py` refuses aged
  or absent artefacts with `stale dist/: … uv build first` instead of two unexplained hashes.
  Measured both directions. **PQ-5 closed in code, PQ-4 closed as a non-issue.** E018 has its
  row in `references/lint-rules.md`, and the lint-code catalogue is current (15 E / 10 W flat,
  free **E019/E020/E021**). Full gate green: `uv build` → 39/39 → 8/8 → 5/5 → `--check` →
  `check_ps1`, exit 0.
- **Tier 1 is a missing module, not a renumbering.** `modules = ["core", "records"]`, the
  protocol says *"Status: upgrade proposal. Nothing here is implemented yet"*, and
  `grep -rl transients src/` is 0 files, so `tadopt` + the transients register must land
  before `M017`/`E019`/`E020`. Landing `E019` unaided turns 9 dated files red.
- **Both remaining rows are the operator's**: **Q1** (the vendored-copy convention, where
  operant's own record is evidence for option 3) and Tier 1's ratification of the `kb`
  protocol. No working tree has been written to: operant's crate WIP, pioneer-qf's checkout,
  and holon's symlink target are all left alone.

## State — 2026-11-02, after the stale-`dist/` trap closed in the gate (`2026.10.31-40`)

- **The gate now builds before it measures, so it cannot report the build system's state as the
  code's.** `[core] gate` starts with `uv build --wheel --sdist`, and
  `test_package_modes.py` refuses a stale `dist/` by name
  (`stale dist/: … uv build first`) instead of comparing two stale hashes. Measured
  both directions: aged artefacts → exit 1 with the refusal; fresh → 5/5. This
  closes **PQ-5 in code** and **PQ-4 as a non-issue** — with a fresh `dist/` the
  suite passes from `cwd=/` (exit 0, 5/5), so the repo-root-shadowing claim was
  never the cause. Full gate green as the new string: `uv build` → `test_genome`
  39/39 → `test_package` 8/8 → `test_package_modes` 5/5 → `build --check` →
  `check_ps1`.
- **Two facts measured here that the plan did not know.** `python3 -m uv` does not
  exist on this machine — `uv` is only `/usr/bin/uv` (`0.13.4`) — so the plan's
  fix, spelled `python3 -m uv build`, would have failed the gate at its first
  step on every run; the string is bare `uv build`. And `uv build` **does not
  clear `dist/`**: it rewrites the two names it knows and leaves a stray file
  alone (a `zz_junk.whl` survived a full build), so the guard ages the whole glob.
- **E018 shipped with no documentation row; it has one now, and the catalogue is
  current.** `references/lint-rules.md` carries the E018 row with the distinction
  a reader needs (an *undeclared* `schema_version` is deliberately not this
  error). `AGENTS.md` rule 8's catalogue was three days stale — said max E017,
  free E018/E019/E020, "14 E-codes"; re-measured against `src/` it is **15 E and
  10 W** flat, free **E019/E020/E021**, and the row now explains why the `grep`
  count of 46/21 is not the catalogue. The same three stale figures plus a
  "38/38" sat in `docs/RUNBOOK.md`; re-measured to 39/39.
- **Register corrected: `PQ-2`'s gate list named `E018` as unfired.** E018 shipped
  2026-11-01, so the frontier is `M017` plus `E019/E020/E021`, and no M-code
  exists in the source yet (measured 2026-11-02).
- **Still the largest gap, and still the operator's: 75/76 vendored copies sit at
  `2026.10.31-40`, and `pioneer-qf` and `holon` sit at `2026.10.27-13` again.**
  Both were reverted after the swaps landed, by external git operations. **Q1 in
  `docs/kb/ASKS.md` is still open** — the vendored-copy convention is Tier 0 of
  the 2026-11-01 outline, and until it is ruled, every dispatch into this fleet
  can be silently undone by a `git checkout`. Neither copy has been re-applied to:
  overwriting an owner's checkout is what the vendored-copy guard exists to prevent.

## State — 2026-11-01, after the remaining gaps were re-measured (`2026.10.31-40`)

- **The fleet is current in bytes and two copies are not, and both were reverted from
  outside the dispatch.** Measured per registered row against
  `~/.agents/skills/project-genome/scripts/genome`: **75 of 76 vendored copies hold
  `2026.10.31-40`** (sha `11bf845430e0`). `pioneer-qf/bin/genome` and
  `holon/holon/vendor/genome.py` (+ its `scripts/genome` symlink) sit at
  `2026.10.27-13` again — pioneer-qf's reflog shows `reset: moving to HEAD` at 07:06
  local after a 06:01 commit, holon's copy was rewritten at 07:40 local with no commit
  above a 22:56-UTC HEAD. `installs verify --against-shipped` names exactly those two
  BEHIND. **An upgrade undone by the next `git checkout` is not an upgrade that
  succeeded** — Q1 asks the operator which of three conventions replaces vendoring.
- **The live plan is `docs/plans/2026-11-01-remaining-implementation-gaps-outline.md`.**
  It supersedes the 2026-10-30 one (archived, tombstone left, W006 cleared). Its Tier 1
  numbering is **M017 / E019 / E020**, not the old M017/E018/E019, because this repo
  minted **E018** on 2026-11-01 for the `schema_version` gate — re-derived from the
  shipped script, live flat max E018, E019/E020 free, no M-code exists. Tier 0 is the
  convention decision (Q1); Tier 2 is the stale-`dist/` trap closed in the gate.
- **Five register/plan claims were wrong and are now re-measured:** the evals figure
  (16 evals, **86 assertions**, no fixture count — `fixtures` is a build glob); PQ-3's
  mechanism (pip builds a wheel from the sdist, so the install *does* carry
  `_genome.py` at the right sha); PQ-4/PQ-5 (one trap — a stale `dist/`, proven by an
  identical failure from `/` and from the repo root, cleared by one `uv build`); PQ-1
  (two externally-reverted copies); PQ-9 (closed in fact, all roots at `-40`).
- **The estate lints 82 KB(s), 1 error, 102 warnings, 1 with no CLI** — the error is
  pioneer-qf's `E301`, an owner-map row only that venture's owner can write. The kernel
  itself: `lint: 0 error(s), 1 warning(s)` (W010 on the append-only worklog),
  `doctor: healthy`. `test_genome` 39/39 and the gate green at `2026.10.31-40`.
- **A shipped code with no documentation row: E018 is absent from
  `references/lint-rules.md`** (14 flat E rows, none for it). Recorded in the plan's
  Tier 2 to be added with E019, so frontier and rows land in the same commit.

## State — 2026-11-01, after the fleet upgrade shipped (`2026.10.31-40`)

- **Every vendored copy in the estate holds the same release.** Measured against the
  canonical skills root, all **76 vendored repos** sit at `2026.10.31-39` (sha `f08be22396f1`
  from `-38`, re-verified after the `-39` dispatch), the kernel and the four skills roots
  are at `-39`, and the installed uv tool reports `genome 2026.10.31-39`. The three
  non-canonical roots are still symlinks into `~/.agents`, not copies.
- **One fleet run reported a lie and the harness now guards against it.** A `--apply`
  piped through `tail` printed `dispatch: 75 ok, 0 skipped, 0 failed` while **no vendored
  file had changed** (76 repos probed: every byte still `-34`, sha `a9263e5bbe53`, zero
  pre-upgrade backups). The pipe held the children open and truncated their writes; the
  post-swap disk re-read could not fire because no child had run. The same dispatch written
  to a file gave **70 upgraded, 69 ok, 1 upgraded but BROKEN**. Every fleet run now writes
  its log to a file, and `_version_of` after the swap is the only claim that counts.
- **The one BROKEN member was right, and the kernel was wrong.** `operant` carried
  `E306 PLAN_SESSION_PICKER_UPGRADE.md: no role points here` on the tombstone the archive
  workflow itself writes. `misplaced_paths()` now exempts a tombstoned root file, in the
  place that decides, so `lint` and `close` share the same set. Proven on the repo that
  caused it: `-38` lints 1 error, `-39` lints clean.
- **The hardening at `-39`:** `_child_broken()` reads the child's `post-upgrade: N error(s)`
  verdict so a broken swap is `upgraded but BROKEN` and fails the run (exit 2);
  `_release_ledger()` calls a copy whose sha256 differs from `scripts/releases.txt`
  `CORRUPTED`, and the ledger lives beside the *skill* copy because a vendored repo carries
  no `releases.txt` at all; and `E018` makes a **declared-but-behind** `schema_version` an
  error, because an unmigrated repo reads every glob with the old dialect and reports clean.
- **A second round of the same class, closed by one shape.** `-39` fixed the kernel's own
  `E005` false positive (a live test file that *documents* the tombstone rule read as one),
  but `holon`'s vendored copy of the CLI carried the same whole-body search and fired
  `E005` twice on `holon/vendor/genome.py`. `is_tombstone()` now anchors the marker to the
  head of the document — where `cmd_archive` writes it, line 3 — and all three call sites
  (E005, the duplicate-title pass, the placement exemption) share that one predicate.
- **All suites green at `2026.10.31-40`:** `test_genome` **39/39**. `layout_invariant`
  asserts a real tombstone passes and a prose mention at line 400 does not;
  `kb_registry` asserts the new `upgraded but BROKEN` exit-2 behaviour instead of the old
  exit-0 one — **the fixture had been asserting the defect.**
- **The estate is measured clean but for one owner's file.** `genome fleet lint` reads
  **82 KB(s), 1 error, 102 warnings, 1 with no CLI**. The one error is `pioneer-qf`'s
  staged, unlisted prereg (`PREREG-2026-11-01-te6-exit-placebo.md`), which needs an
  owner-map row only that venture's owner can write. The kernel, holon and operant all
  lint clean. All 76 vendored repos hold the identical release (sha `11bf845430e0`).

## State — 2026-10-31, after `genome fleet` unified the three upgrade surfaces (`2026.10.31-34`)

- **The estate is now one verb away: `genome fleet`.** It answers what is behind, takes it
  current, and prints the fix list per KB. `fleet` alone is `list` - grouped by what the
  operator does about it (sources / behind / current / no-local-CLI) - and the current run
  on this machine reads **83 registered installs, current release `2026.10.31-34`, 5
  sources, 76 behind, 1 current (the kernel), 1 with no local CLI (the meta-root).**
  `fleet upgrade [--roots --apply]` and `fleet lint [names...]` reuse the existing
  dispatch and lint printer, so there is no second registry and no second copy of any
  answer.
- **The installed package is no longer invisible or self-comparing.** `~/.local/bin/genome`
  is a uv tool whose real CLI sits at `lib/python3.13/site-packages/project_genome/_genome.py`
  (`2026.10.30-23`, seven releases behind). The bin symlink resolved to a console-script
  stub with no VERSION line, so the registry read the row as `?`; `_script_of()` now probes
  the environment beside the stub, and `installs verify --against-shipped` went from
  "81 behind, **1 unknown**" to "81 behind, **0 unknown**". `genome upgrade` from a neutral
  cwd now prints `BEHIND — this machine is at 2026.10.31-34` with the reinstall command,
  where it used to die in `find_cfg()` before checking anything, or print "up to date".
- **76 installs are behind the current release `2026.10.31-34`:** 73 at
  `2026.10.27-13` (including `pioneer-qf`, which vendors at `bin/genome`, not
  `scripts/genome`), `operant` at `2026.10.21-2`, `artificial-route` at
  `2026.10.22-17`, `saas/lifeos-bot` at `2026.10.30-29`. The kernel (`2026.10.31-34`) is
  the one current copy; `my-projects` is the one registered KB with no local CLI at all.
  The four skills roots sit at `2026.10.30-22`. These are measured against `fleet`, which
  probes both `scripts/genome` and `bin/genome` — a probe looking only in `scripts/`
  undercounts by one (pioneer-qf).
- **The registry is now complete and clean.** It previously missed the kernel itself (the
  one genomic project no manifest reader could see) and carried four ghost rows whose
  directories no longer exist (holon-personal and its nested holon, discord-cli, tg-cli).
  The kernel is registered as `vendored` with a note; the ghosts are unregistered. 83 rows
  resolve, and `installs scan` finds nothing unregistered.
- **`kb lint --all` prints every finding with its remedy, and the remedy table has one
  owner.** `kb_lint_one()` used to cap findings at three; it now returns all of them, and
  `_remedies_for()` - shared with `_post_upgrade_findings()` so the two cannot drift into
  two vocabularies - prints `remedies:` plus a `W0xx in N KB(s)` line per code. Measured on
  this machine: 77 KBs, **0 errors, 100 warnings in 9 codes** (W006 x2, W008, W009, W010 x5,
  W011 x3, W014 x6, W105, W201, W401 x2).
- **A defect in the fix was caught by its own test and is recorded in-code.** The first
  remedy table knew only the E codes, and the estate carries only W codes, so the first
  `fleet lint` printed no remedies at all - the same failure shape as the finding cap. The
  table now covers the codes the machine produces.
- **All suites green at `2026.10.31-34`:** test_genome 38/38, test_package 8/8,
  test_package_modes 5/5, check_ps1 412 lines, kernel lint clean and doctor healthy, wheel
  bytes == `scripts/genome` bytes == the ledger's `-34` checksum. `kb_registry` asserts the
  package layout, the version column and the behind group, and fails on a scratch revert
  with `version: '?'`.
- **No fleet-wide `--apply` was run.** A scoped `--roots` dry run reached 2 of 2 named
  repos on the `-34` source, and a scope matching nothing still dies (exit 2) rather than
  printing the all-clear. The full pass remains the operator's call.

## State — 2026-10-31, after the upgrade mechanism was proved by a real scoped `--apply` (`2026.10.30-29`)

- **The fleet is 77 vendored CLI files across 77 repos, and 76 of them sit at
  `2026.10.27-13`** — twelve releases behind the tip; `saas/lifeos-bot` is the one that
  moved. The four skills roots sit at `2026.10.30-22`, one release behind the kernel
  (`2026.10.30-29`). A `-13 → -29` swap is **820 lines added, 6 removed** per copy. The
  registry knows every vendored repo: 79 of its 81 vendored/kb rows resolve to a real
  directory and 77 hold `scripts/genome`, exactly the on-disk set. Two rows point at
  nothing (`holon-personal` and its nested twin).
- **The upgrade mechanism had ten gaps, and the operator's sanctioned scoped test was
  impossible to perform.** `--roots` was parsed and then ignored (the dispatch body had
  zero references to it), so every "scoped" run was a fleet run by another name. Verified
  against `HEAD` by extraction and grep, not by recollection.
- **The bootstrap failure was mathematical, not cosmetic, and is now closed.** A dispatch
  from `-23` delegated to each repo's own old CLI, whose `skill_copy()` hardcoded one of
  four skills roots at `-22` — so the fleet could only ever converge on the last thing
  install.sh published, never on the tip. Reproduced in a sandbox both ways (`-13 → -22`
  unset, `-13 → -23` with `GENOME_SKILL` at the release). Fixed by three changes that only
  work together: the reference is `max(running CLI, registered floor)`, the dispatch hands
  each child `GENOME_SKILL` (an env var every shipped version already honours), and
  `skill_copy()` probes all four roots plus the kernel working tree and takes the newest.
- **An upgrade now ends with a numbered fix list, not with "upgraded X".**
  `_post_upgrade_findings()` runs this CLI's own lint after the swap and prints each
  finding with the command that clears it. It never fails the upgrade: exiting non-zero
  afterwards would tell the dispatcher the swap failed when it did not.
- **A scope that matches nothing now dies (exit 2) instead of printing the all-clear.**
  `--roots no-such-repo` used to print `dispatch: nothing to upgrade (every registered
  copy is at …)` — the single most dangerous line the mechanism can produce, because the
  operator reading it concludes the fleet is current.
- **The same stale-floor defect was in a sibling command, and is fixed there too.**
  `genome installs verify --against-shipped` printed `shipped is 2026.10.30-22` while the
  running CLI was `-26` — the check an operator reads before a rollout named a version
  nothing held. It now takes `max(running CLI, registered floor)`, and `installs_registry`
  asserts it by making a skills root lag: the reference must not follow a root down.
- **The registry can now forget.** `genome installs unregister <path>` is new: exact path
  first, then an unambiguous name match. `project-genome` is refused (it matches 4 rows)
  rather than dropping rows the operator never named.
- **All suites green at `2026.10.30-29`:** `test_genome` 38/38 (one new assertion
  in `kb_registry`), `test_package` 8/8, `test_package_modes` 5/5, `check_ps1` parity ok
  at 412 lines, `genome close` green, and the wheel bytes equal `scripts/genome` bytes
  equal the ledger's `-29` checksum.
- **Three packaging failures were a stale `dist/`, not a code defect.** Both artefacts
  still carried `-23` mid-session and the byte-parity cases failed until `uv build` was
  re-run. A `build.py` guard also refused to rewrite a released checksum, which forced
  the VERSION bump that uncovered the stale-artefact path — two independent guards
  working. The unshipped `-24` ledger line was removed: no file on disk ever held those
  bytes.
- **One scoped `--apply` WAS run, on `saas/lifeos-bot`, twice, each after its dry
  run.** `2026.10.27-13` → `-28` → `-29`; its post-upgrade line reads `lint: clean
  [agents, core, records] — nothing to fix after the upgrade` and `genome doctor` there
  is healthy. Its 292-line local patch was the `outline` module, which `-22` had already
  shipped upstream, so the swap subsumed it and lost nothing. Its `scripts/genome`
  working-tree change is left uncommitted for the repo owner.
- **The live run found three defects in the fix, all fixed at `-29`.** The dispatch's own
  line filter dropped the `post-upgrade:` header and the `remedies:` line — a fleet run
  would have shown NO fix list; the numbered findings were matched by a heuristic
  `1. E017 …` cannot satisfy; and the child's first line printed twice. All three are
  asserted in `kb_registry`, and the assertion was proved to catch the defect by
  reverting the passthrough in a scratch copy and watching it fail.
- **Nothing else was applied.** No publish, no fleet-wide run: the remaining 74 vendored
  copies still sit at `2026.10.27-13`, and the procedure that would take them is in
  `docs/audit/2026-10-30-UPGRADE-MECHANISM-AUDIT.md` §6.

## State — 2026-10-30, after the installer rework made one command deliver both

- **The cold-start install now delivers the CLI *and* the skill from one line.**
  Measured before: `install.sh` installed the CLI and skipped the skill by default;
  `npx skills add` installed the skill and skipped the CLI. Neither default was the
  product. `curl -fsSL .../install.sh | bash -s -- --skill` is now both, and its
  skill step writes the same shape `npx skills add -g` writes — verified in a
  sandbox on 2026-10-30: **one real copy** at `~/.agents/skills/project-genome`, **five
  relative links** (`.claude`, `.zcode`, `.codex`, `.codegpt`, opencode), **one
  `.skill-lock.json` entry**, and the second run a no-op on all three.
- **The four-clone defect is gone.** Measured on this machine 2026-10-30:
  `project-genome` was **four byte-identical 4.8 MB clones at four distinct inodes**,
  because the installer ran a separate `git clone` per harness root. Only
  `~/.agents/skills/project-genome` was the copy the skills backup covers; the other
  three had no second copy anywhere. The probe also missed two roots that exist
  (`.codegpt`, `~/.config/opencode/skills`). Both are fixed, and the old behaviour is
  still reachable with `--copy-skill`.
- **Two installer defects were caught by running it, not by reading it.** The link
  target was first written as a fixed `../.agents/skills/..`, which resolves to
  `~/.claude/.agents/skills/..` — a second broken link. It is now computed per root
  depth (`.claude` needs `../../`, opencode needs `../../../`), verified against
  `os.path.relpath` on all six roots. And the lock file was first written inside
  `skills/`; measured, the real one is `~/.agents/.skill-lock.json`, **one level
  above** the root, which is where the npx CLI and the skills-backup service look.
- **An honest limit is recorded in-code rather than papered over.** Our
  `skillFolderHash` is not the npx algorithm (a real entry's hash re-derived against
  ours: `86b6f36...` vs `c3c8fba...`), so `npx skills update` re-fetches rather than
  skips. That is the safe direction, and the entry still tells the CLI this copy's
  source — which is the part it could not otherwise learn.
- **The lock file named 23 of 153 skills; ours was one of the 130 invisible.** The
  installer now writes its entry, so `npx skills update` can refresh ours. The other
  129 need the same one-line fix and are not this repo's to make.
- **The skills-root audit is committed** (`docs/audit/2026-10-30-SKILLS-ROOT-AUDIT.md`):
  six roots measured, the four-clone and lock-file gaps in prose, and the cleanup
  ordered by what it unblocks. `~/.agents` is the canonical root because it is the
  only gitsync-backed one; the others' 125/284 symlink chains already prove the
  harnesses follow links, so the direction of travel is already right.
- **This repo is now a genome-managed project.** Until today it was the one repo in the
  portfolio with **no `genome.toml` and no `AGENTS.md`** — a kernel that enforced
  `genome init` on every adopter without having run it on itself. Measured before the
  change: no `genome.toml`, no `AGENTS.md`, no `docs/handoff/`, no `docs/kb/`, no
  `docs/RECORDS.md`, no `docs/RUNBOOK.md`, no `PAGE-INDEX`. It did carry
  `docs/plans/` (3 files), `docs/audit/` (1) and `docs/PUBLISHING.md`. Now scaffolded
  with `genome init --profile software` (12 created, 0 kept — nothing was clobbered) and
  filled in with this repo's measured facts.
- **A parallel session was working here live, and its work was left untouched.** Measured:
  `install.ps1` was modified 1 minute before I checked. It committed twice while this
  work ran (`b48c464` the modes suite and ps1 parity, `4733cfd` the installed-copy
  "up to date" line). Every one of its files is committed as its own work; none of it is
  in this repo's genome commits.
- **The lint code catalogue, re-derived from the shipped script** (2026-10-30): the source
  literally names **14 E-codes and 10 W-codes** — E001-E006, E008-E010, E013-E017 and
  W000, W006-W014 — measured as non-comment `[EW]0\d\d` tokens in `src/`. The live flat
  maximum is **E017**, so **E018/E019/E020** are free and **E007/E011/E012** plus
  **W001-W005** are gaps deliberately not reused (older fleet copies may carry them with
  meanings a new code cannot derive). The 2026-10-28 audit's "44 E-codes and 21 W-codes"
  counts every code the module *can* emit, runtime-assembled ones included; this is the
  number a session choosing the next code should use.
- **The fleet this kernel governs, measured 2026-10-30:** **77 vendored CLI files across
  77 repos** (holon carries two — `scripts/genome` and `holon/holon/vendor/genome.py`;
  pioneer-qf vendors at `bin/genome`, not `scripts/genome`; and `knowledge-bases/*`'s
  `genome/` are directories, not the CLI). Versions: **75 at `2026.10.27-13`, 1 at
  `2026.10.22-17`, 1 at `2026.10.21-2`**. The current build is `2026.10.30-23` (it moved
  from `-22` today, when the fence fix below forced a version bump), so the fleet is three
  versions behind and that drift is the next real work item.
- **The installed skill and this repo were the same source, and now differ by one commit.**
  `diff -rq ~/.agents/skills/project-genome/src src/` returned nothing but `__pycache__` on
  2026-10-30 at VERSION `2026.10.30-22`. The fence fix bumped this repo to `2026.10.30-23`
  and `genome doctor` now reports "newer than the installed skill copy (2026.10.30-22)",
  which is PQ-9. So locus 2 was a deploy target, not a second source — and the
  meta-root's surface-area audit said as much, now re-measured rather than assumed.
- **All suites green, measured 2026-10-30:** `test_genome` 38/38, `test_package` 8/8,
  `test_package_modes` 5/5, `check_ps1` parity ok at 412 lines, `probe-outline-languages`
  9/9. Two measurement failures were diagnosed on the way and both were environment, not
  defect: a stale `dist/` (built 05:34 against a `scripts/genome` rebuilt at 08:48) failed
  the sdist byte-parity case until `uv build` was re-run; and
  `test_package_modes.py` read from the repo root resolves the local `project_genome/`
  ahead of site-packages, so the honest run is from a neutral cwd. Both are now PQ-5 and
  PQ-4 with the rule written down, and the final run of every suite was from `cwd=/`
  after a rebuild.
- **The shape of this repo's knowledge:** it is a **software** project, so it runs
  `core` + `records` (2 of 6 modules). `research`/`ops`/`agents`/`outline` are modules
  this kernel *ships* to other repos, not modules this repo adopts — a distinction the
  architecture section makes explicit so a future session does not turn them on here to
  look consistent.

## What is deliberately NOT done here

- **The 75 fleet-wide CLI upgrades are not run.** That is a fleet-wide dispatch with its
  own blast radius and its own guard (the vendored-copy reset guard), and it belongs to an
  operator-approved pass, not to a documentation change.
- **The KB-management protocol is not implemented.** It is still a proposal
  (`docs/plans/2026-10-28-KB-MANAGEMENT-PROTOCOL.md` + its numbering addendum), its
  three gates still unfired: M017, E018, E019. The addendum's numbering was re-derived
  from this repo's own script today and still holds.
- **Nothing was published.** `docs/PUBLISHING.md` is the release path and it needs a
  credential this seat cannot mint.
- **`README.md` was not rewritten.** It is the PyPI-facing front page; it was read, not
  touched. `SKILL.md` likewise.
