# lint-rules.md — every code, what it means, the fix

`genome lint` exits 2 on any E###, and 0 with warnings only; `--advisory` always exits 0. Output is capped at 5
lines per code; `--code E303 --all` shows every line for one code, and `--only <module>` runs one module.

Errors are doctrine violations. Warnings are hygiene, or judgement the linter can only point at.

## Contents

[core](#core) · [records](#records) · [research](#research) · [ops](#ops) ·
[layout](#layout-topology-guardrails-layout) · [kernel v2](#kernel-v2-opt-in-surfaces) ·
[agents](#agents) · [doctor](#doctor-informational) ·
[kinds & drift](#kinds-drift-added-with-the-kernel-upgrade) ·
[integrity](#integrity-app--docs--directory) · [typology](#typology-document-classes--code-budgets)

## core

| Code | Meaning | Fix |
|---|---|---|
| E001 | agent contract (or `core.living_plans`) points at a missing file | create it, fix the pointer, or declare a legitimate non-repo reference in `core.pointer_ignore` |
| E002 | register status outside `open in-progress done rejected blocked` | use the vocabulary; tooling reads it |
| E003 | terminal register row without `→ [YYYY-MM-DD] <evidence>` | `genome status <id> done --evidence <path>` |
| E004 | plan/audit file without a date stamp (subject to `core.dated_pattern`; a `README.md` / `INDEX.md` index is exempt, and so is a tombstone — the archive's own record of a file) | rename to `YYYY-MM-DD-slug.md`, or declare it a living plan |
| E005 | agent contract points at a tombstone | point at the current owner |
| E006 | a generated zone was hand-edited (sha mismatch) | fix the source and re-emit (`genome rec emit`, `genome close`) |
| E009 | ledger cites a missing evidence file | restore the artefact or fix the citation |
| E010 | terminal register row cites a missing evidence file | same |
| E013 | ask with a bad status, or an applied-to path that is missing | fix the row |
| E014 | two worklog files share a number | rename one with a suffix (`0346b-…`) |
| E015 | the numbered worklog's index zone is stale or absent | `genome emit` (close does it) |
| E017 | `genome.toml` has a key or section genome does not read (a typo switches a check off silently) | fix the spelling; `references/*.md` list every key |
| E016 | an entry surface exceeds its byte budget | move history out (worklog/archive) or replace prose with a pointer |
| E018 | `schema_version` is declared and lower than this CLI's: the repo is unmigrated, so every membership glob reads with the old dialect | `genome migrate` — and note an *undeclared* version is not this error, because nothing was migrated *away* from anything |
| E019 | a tombstone in `docs/plans/` or `docs/audit/` points at an archived file that does not exist | restore the archived file, or re-archive it (`genome archive` writes the target) |
| E020 | a dated file under `docs/plans/` or `docs/audit/` has no transients row (demoted to W020 under `core.transients_mode = "warn"`), a row names a file that does not exist, or an `archived` row has neither a consolidation target nor evidence | `genome tadopt <path>` to adopt it, `--target <path>` or `--nothing-durable "<why>"` to close it, or delete the file |
| E021 | one agent holds more than one active (`open` / `in-progress`) workflow row | finish or release one — one agent, one active row |
| E022 | a runtime database (`*.db`, `*.sqlite`, `*.sqlite3`) is tracked in git — it changes every run, so a commit is an unreviewable binary diff and a merge nobody can resolve | `git rm --cached <file>` (keeps the file), then move it outside the repo, under `.genome/`, or into a gitignored state dir |
| E023 | an `[extensions]` module was rejected, failed to load, raised, or broke its return contract — only reachable when `GENOME_ALLOW_EXTENSIONS=1` | fix the path/module, or untrust it by unsetting the env flag; the finding names which |

> **E019 was reserved for something else, and the reservation lost.** The KB-management
> protocol (`docs/plans/2026-11-01-remaining-implementation-gaps-outline.md`, Tier 1) reserved
> E019 and E020 for its gates when E018 was taken. E019 was then spent on the tombstone check
> above, so the protocol's gates shipped as **E020 and E021**, plus **M017** — the first
> M-code. The correction is dated in that plan; the numbers here are the ones emitted.
>
> Minting a code means adding its row and its emitter in the same change, and
> `scripts/check_code_frontier.py` fails if a row names a code nothing emits *or* if an
> emitted code has no row. Minting one twice with two meanings is the failure this note
> exists to stop.

| M017 | `genome plan` / `genome audit` refused: dated files in the tree have no transients row | `genome tadopt <path>` for each one named, or `--force --reason "..."` for a genuinely urgent mint |
| W000 | no agent contract | write AGENTS.md: identity, gate, routing table |
| W006 | two dated plans with overlapping titles | keep one owner, archive the other |
| W007 | archive file missing from its INDEX / generation manifest, or a generation without a manifest | add the manifest row (`genome archive` writes it) |
| W008 | README and a docs page answer the same question | the README links, it does not paraphrase |
| W009 | docs page reachable from neither README nor another page | link it or archive it |
| W010 | listed doc longer than `core.toc_lines` without a table of contents | add a contents line; readers still use `genome ask` |
| W011 | living plan keeps a section whose heading says superseded | `genome archive <plan> --section "<heading>" --reason …` |
| W012 | living plan has no "Resume here" section | write one: order of work, in-flight state, next entry points |
| W013 | ruling not applied to any owner | `genome q apply <id> --applied <owner path>` after amending the owner |
| W014 | operator question open longer than `core.ask_days` | re-ask or withdraw |
| W015 | a directory holds more than `ops.max_flat_files` files and has no `README.md` / `INDEX.md` | write the index that says what belongs here, or split it into sub-directories |
| W016 | two living docs answer the same question: matching H1 words, or `>= ops.doc_dup_threshold` shared section headings | keep one owner and link the other; `ops.dir_roles` may name the survivor |
| W017 | a script or a top-level directory that no role points at (`ops.dir_roles` is declared) | `genome place --file <path>` names the canonical home, or add it to `ops.root_files` / `ops.dir_roles` |
| W018 | a `.github/workflows/*` file auto-fires on `push` to branches, `pull_request*`, `schedule` or `merge_group` | keep `v*` tags + `workflow_dispatch` (operator-caused triggers only), exempt the file via `ops.ci_trigger_exempt`, or set `ops.ci_trigger_exempt = true` when the repo's CI genuinely gates every commit |
| W020 | `core.transients_mode = "warn"`: a dated file under `docs/plans/` or `docs/audit/` has no transients row — the E020 finding demoted to a warning so a large untriaged backlog does not fail the gate (register defects stay E020) | `genome tadopt <path>` to adopt it, or delete the file; every file is still named, never muted |
| W021 | `[extensions]` declares `lint_module`/`wake_module` but `GENOME_ALLOW_EXTENSIONS` is not `1` — repo-local code was NOT executed | set `GENOME_ALLOW_EXTENSIONS=1` to trust it, or remove the declaration; see references/core.md § extensions |
| W00A | `core.pointer_ignore` names a path that exists in this repo — a suppression that suppresses nothing | remove the entry, or give it an inline `#` reason if the suppression is deliberate |
| W00B | `core.pointer_ignore` names a glob or file whose directory exists but which matches nothing | fix the glob, or give it an inline `#` reason if "not in this repo" is the point |
| E211 | a declared `[hooks.<cmd>]` corpus resolves to no file (or declares none) | fix the corpus path/glob/`role:` reference — a hook that cannot inject is a control an agent believes it has |
| E212 | a `[rules.<id>]` artefact refusal fired at `plan` / `hyp add` / `prereg freeze` | satisfy the rule: add the `require_fields` field or drop the `forbid` pattern match |
| E213 | a declared `[rules.<id>]` has no `when`, or a `scope` glob matching no file | fix the declaration — a rule that can never fire is vocabulary |
| E214 | the alternation gate refused: `ops.alternation_cycles` holds an open cycle and a quota is set | write `INTEGRATION.md` in the cycle dir naming what each finding changed, or settle it in `ops.alternation_settlement` |
| W202 | a surface under `ops.currency_scope` quotes a term in `ops.currency_terms` | rewrite in the sanctioned vocabulary, or add the surface to `ops.currency_exempt` with its reason |
| W203 | `ops.alternation_cycles` holds open cycles (synthesis unintegrated) | write `INTEGRATION.md` per cycle, or settle pre-protocol rounds in the settlement registry |
| W204 | two active records carry the same normalized title (≥25 chars) or description (≥120 chars) — one owner per question, which duplicate-ID E102 cannot see | merge, supersede or delete one record |
| W205 | an open ask repeats a question already on the register (same text ≥40 chars) — one supersedes the other | name the twin row in the live ask's cells, or withdraw one |
| E311 | a code unit matched by `ops.coverage_units` is named by no `ops.coverage_surfaces` doc | cite the unit's stem in a coverage doc, or exempt it in `ops.coverage_exempt` with a reason |
| E312 | `ops.doc_claims` script reported DRIFT | run/fix the declared doc-claims script |
| E313 | `ops.library_pages` script reported a contract break | run/fix the declared library-pages script |
| E314 | `ops.gates_present` script reported a lost check | restore the marker the script looks for |

## records

| Code | Meaning | Fix |
|---|---|---|
| E101 | record without a title | fix frontmatter |
| E102 | record ID used twice | renumber the newer one; IDs are never reused |
| E103 | Superseded/Retired record still in an active dir | `genome rec supersede/retire` moves it |
| E104 | emitted records/idmap zone stale or absent | `genome rec emit` |
| E104 | emitted `stack` zone stale or absent (outline module) | `genome outline` |
| W105 | record cites an unknown ID | the ID is wrong, or its record was never imported (see adoption: detaching) |
| E105 | record frontmatter: ID ≠ file name, required field missing (`records.required`, active records), bad Date / Severity | fix the frontmatter |
| E106 | `Supersedes` names an unknown or still-active record | import the retired record, or `genome rec supersede X --by Y` |
| E107 | an active record is named by no row of `records.governed_by` outside its zones | add its topic row to the doctrine |
| W106 | a live file (not append-only history) cites a record retired with no successor | drop the citation, or cite the record that now owns the topic |

## research

| Code | Meaning | Fix |
|---|---|---|
| W201 | a section on a research surface has a figure but no evidence class | tag it (`[IN-SAMPLE]` …) or cite the artefact instead of the number |
| E202 | a quarantined figure appears on a research surface | strike it; `genome figure <value>` lists every occurrence |
| E203 | a frozen pre-registration's spec part (above `## Results` / `## Verdict`) changed, or the spec vanished | revert it, or re-freeze with `--reason` (stays visible) |
| E204 | hypothesis status does not start with `open testing accepted rejected parked` (+ `research.hyp_statuses`) | use the vocabulary |
| E205 | accepted/rejected hypothesis without evidence (an existing backticked path or a resolving `worklog NNNN`), or citing one that is missing | `genome hyp verdict <id> <status> --evidence <path>` |
| E206 | rejected hypothesis without a re-open condition | add `--reopen "<what new evidence would re-open it>"` |

## ops

| Code | Meaning | Fix |
|---|---|---|
| E301 | file in an owner location not listed in the ownership map | list it with its status and question, or archive it |
| E303 | a link surface cites a path that does not exist | relink to the current owner or restore the file |
| E304 | code reachable from no live surface | archive it under `scripts/archive/<generation>/`, or cite it from its owner doc |
| E305 | regenerable bulk / oversized file tracked in git | `git rm --cached` + `.gitignore`, or `ops.bulk_allow` with a reason |
| E306 | layout: root file not in `ops.root_files`, a suffix not allowed by `ops.dir_suffixes`, a dir missing its `ops.dir_requires` file, a doc naming an `ops.stale_terms` path, a truncation-artefact name | move or rename the file, relink the doc |
| E307 | a tracked symlink points out of the repo (another machine's tree, an external organism) | vendor the file, remove the link, or list it in `ops.external_ok` |
| E308 | a directory whose NAME is illegal: it matches `ops.dir_name_patterns`, or two under one parent normalize to one name (`PHANTOM` / `phantom`, `Docs` / `docs`) | rename or merge them, or list the name in `ops.dir_name_exempt` |
| E309 | a file git tracks AND `.gitignore` ignores at the same time — tracking wins, so the ignore rule applies to nothing | `git rm --cached <file>` (keeps the file, ends the contradiction) |
| E310 | a `.env` or sensitive-dictionary file is tracked, staged, or sitting unignored on disk (`.env.example`/`.sample`/`.template` and `sensitive.example_exemptions` are exempt; non-git dirs are skipped) | `git rm --cached <file>` + add it to `.gitignore`; rotate the secret if it was ever committed or pushed |
| E316 | agent-tool residue tracked in git: `.claude/`, `.omo/`, `.cortexkit/`, `.scratch/`, `.wrangler/`, `.continue/`, `.cursor/`, `.serena/`, `.memsearch/`, `.jcode-scratch/`, `.freebuff/`, `.contexty/`, `.aider*`, `.token-savior-cache.json` | `git rm --cached` + `.gitignore`, or list the path in `ops.agent_residue_exempt` |
| E317 | binary/audit bloat tracked in git that `ops.bulk_globs`/`max_bytes` miss: `*.parquet *.pkl *.npz *.onnx *.ex5 *.ex4 *.h5`, any `*.log` inside `audit/`/`audits/`/`ops_audit/`/`visual-audit/` (regenerable at any size), or any file over `ops.max_bytes` inside those dump dirs | `git rm --cached` + `.gitignore`, or `ops.bulk_allow` with a reason |
| E318 | runtime state tracked in git: `.genome/**`, `*.genome-lock`, `*.genome-tmp`, `*.pyc` | `genome state migrate` (untracks + ignores, files stay on disk) |
| E319 | vendored `scripts/genome`/`bin/genome` declares a `VERSION` that is in the release ledger but whose bytes do not match that release's checksum, with no `[core] vendored_cli_patch` declared | `genome upgrade --apply`, restore the released bytes, or declare the patch in `genome.toml` |

## layout (topology guardrails, `[layout]`)

Presence-gated: a repo with no `[layout]` table — or `enabled = false` — emits
nothing here, and `genome guard` skips its layout step entirely. `genome layout
check` runs the same scan on demand; `genome layout allow <path> --kind
crate|module|component|dir --reason "…"` appends the exemption (with an audit
row) and `genome layout list` shows it. The guard's step-7 verdict uses the same
`layout_verdict` predicate, so lint and guard can never disagree.

| Code | Meaning | Fix |
|---|---|---|
| E031 | undeclared top-level directory, or undeclared root-level code/config file | declare it in `[layout] allowed_top_dirs`/`allowed_top_files`, move it under a declared dir, or `genome layout allow <path> --kind dir --reason "…"` |
| E032 | undeclared nested code container: a dir at depth ≥1 holding `Cargo.toml`/`package.json`/`pyproject.toml`/`setup.py`/`go.mod` that no `allowed_nested_globs`, Cargo workspace member, or allow entry covers | declare the glob, add the Cargo member, or `genome layout allow <dir> --kind crate|module|component --reason "…"` |
| E033 | dual canonical home: two declared `[layout] canonical_homes` paths (alias and target, at any depth — `plans/` vs `docs/plans/` counts) both exist on disk | keep the canonical target, archive the alias tree |
| E034 | guard-only: a write target resolves under a `tier = "locked"` managed skill in `~/.agents/skills/skill-management/tiers.toml` — unconditional DENY, evaluated before repo binding | write the skill through its own workflow, not a genome-managed path |
| E035 | `graphify-out/` (or `.graphify*`) is tracked in git — regenerable output that dirties every diff | `git rm -r --cached <dir>` and add it to `.gitignore` |
| W031 | a directory's child-directory count exceeds `[layout] max_children_per_dir` (default 12; dot-children and ignored dirs exempt), or a `Cargo.toml` member glob matches no directory, or the layout TOML parser cannot verify `Cargo.toml` | group children into sub-trees; fix the stale member glob; simplify the TOML the subset parser cannot read |
| W032 | skill-debt warn (Contract C, `learn` module): commits or changed files under `[skills] tracked_globs` since the last `docs/skills/LEDGER.jsonl` anchor exceed `warn_commits`/`warn_files` — or the anchor commit is unreachable (shallow clone, rewritten history) | run `genome skill-link` to anchor the surface, or add a `No-Skill-Change: <reason>` trailer to exempt a commit (never exempts a new `**/SKILL.md`) |
| E036 | skill-debt error (Contract C, `learn` module): the same counters cross `error_commits`/`error_files` — the churn surface is outgrowing its skill coverage | same as W032; the error means the debt is now gate-failing, not advisory |

## kernel v2 (opt-in surfaces)

The five v2 tables — `[contract]`, `[structure]`, `[admit]`, `[memory]`,
`[domains]` — are **presence-gated**: the section in `genome.toml` is the
enablement, `enabled = false` declares it silently, and no init profile lists
them. Their codes mint in the family ranges SA4 §7 froze: flat E037–E045 /
W033–W037 for `[contract]`, E32x/W32x for `[structure]`, E33x/W33x for
`[admit]`+trust, and E405–E406/W405–W406 for `verify` hardening. Only **E040**
is emitted today (the WP-1 close hardening); every other row is a declared
reservation that lands with its work package. **W037 is reserved — do not mint.**
Severity is fixed by letter; `[contract] mode` moves the *guard decision* and
the close gate, never the code.

### `[contract]` — flat core-contract family (E037–E045 / W033–W037)

| Code | Meaning | Fix |
|---|---|---|
| E037 | (reserved — WP-2) protected-path violation: the lint finding and the guard step's DENY/WARN code — one code, both surfaces | declare the path in `[contract] protected` deliberately, or move the write outside the protected set |
| E038 | (reserved — WP-2) protected path dirty in git with no current `Contract-Ack:` trailer in the covering commit range | `genome contract propose` → human `contract amend --approve` → commit carries the printed `Contract-Ack: <hash>` trailer; `close --allow-unacked` is the deliberate override |
| E039 | (reserved — WP-2) `contract propose` pending amendment expired (`amend_token_ttl_minutes`) or was superseded | re-run `genome contract propose` for a fresh token |
| E040 | `[contract]`/`[core]` v2 config invalid — emitted today by `close`: `core.gate`/`core.emitters` entries that are not runnable argv (a scalar, an unbalanced quote), or declared no-ops (`true`, `:`, `exit 0`, argv forms); the same code later covers `protected`>`protected_max`, bad `mode`, empty `ack_trailer` | give `gate`/`emitters` a real argv array or plain command string — never a shell string; fix the named `[contract]` key |
| E041 | (reserved — WP-2) commit range touching protected paths lacks any `Contract-Ack:` trailer (close/CI check) | same ack flow as E038 |
| E042 | (reserved — WP-2) `Contract-Ack:` hash ≠ current `contract_hash` — a stale or self-minted ack | re-approve the amendment so the trailer names the current hash |
| E043 | (reserved — WP-2) ack present but no matching `contract-approval` row in ADMITTED.jsonl — the approval was bypassed | run `genome contract amend --approve` so the ledger row and the trailer agree |
| E044 | (reserved — WP-2) `contract amend --approve --reviewer` names someone outside a non-empty `[contract] reviewers` | pass a listed reviewer, or empty the allowlist deliberately |
| E045 | (reserved — WP-2) `contract amend --approve` with neither a TTY nor a valid `--token` | approve interactively, or mint a token with `genome contract propose` |
| W033 | (reserved — WP-2) protected set at ≥80% of `protected_max` — review-the-list advisory | shrink `[contract] protected` or raise `protected_max` deliberately |
| W034 | (reserved — WP-2) `mode="warn"` summary: N protected paths would deny under `enforce` | advisory only; switch `mode` when the deny list is trusted |
| W035 | (reserved — WP-2) a declared protected path is absent on disk (info-grade) | fix the path or drop the entry |
| W036 | (reserved — WP-2) `Contract-Ack` trailer older than `ack_ttl_hours` but the diff since is empty — stale-ack hygiene | refresh the ack on the next protected change |
| W037 | reserved — do not mint (kept free inside the allocated block for a hotfix) | — |

### `[structure]` — ops family (E320–E324 / W320–W322)

| Code | Meaning | Fix |
|---|---|---|
| E320 | (reserved — WP-3) manifest-declared unit missing on disk (direction A: manifest → tree) | create the unit or fix the manifest declaration |
| E321 | (reserved — WP-3) tree code container not manifest/`allow`/layout-covered (direction B: tree → manifest) | declare it in `[structure] allow`, the manifest, or `[layout]` |
| E322 | (reserved — WP-3) an ephemeral/build dir (`dist build coverage tmp scratch catboost_info playwright-report test-results .genome node_modules target __pycache__ .venv venv graphify-out out`) declared in `[layout]`/`[structure]`/pack allowed sets — the denylist is non-overridable | remove the declaration; `[structure] ephemeral_denylist` may only add names |
| E323 | (reserved — WP-3) `[structure]` config invalid — bad `kind`, manifest path escapes root, malformed `allow` entry | fix the named key in `genome.toml` |
| E324 | (reserved — WP-3) `structure sync --apply` attempted to write a foreign manifest — refused; genome writes `[structure] allow` only | declare the unit via `genome structure sync --apply` (writes `allow`) or edit the manifest yourself |
| W320 | (reserved — WP-3) `kind="auto"` detection disagrees with the pack-suggested kind | set `[structure] kind` explicitly |
| W321 | (reserved — WP-3) manifest parse degraded (`LayoutTomlError`/bad JSON) — the check skipped that file | simplify the TOML the subset parser cannot read |
| W322 | (reserved — WP-3) pack defaults shadowed by explicit `genome.toml` keys (once per pack) | informational; the explicit key wins by design |

### `[admit]` + trust — ops continuation (E330–E336 / W330–W332)

| Code | Meaning | Fix |
|---|---|---|
| E330 | (reserved — WP-3) ADMITTED row `expires < today` while `status="active"` | `genome admit resolve <id> --reason …` or re-admit with a new expiry |
| E331 | (reserved — WP-3) ADMITTED.jsonl hash-chain break (`prev_hash`/`hash` mismatch, non-JSON line) | repair the ledger row by hand — it is append-only, never rewritten silently |
| E332 | (reserved — WP-3) ADMITTED row missing a required key or bad vocab (`kind`/`status`/`evidence_tier`/date parse) | fix the row's fields to the frozen vocabulary |
| E333 | (reserved — WP-3) `admit add` without `reason`/`owner`/valid `expires` (CLI die; E333 in `--json`) | pass `--reason`, `--owner`, and `--expires` (or rely on `default_ttl_days`) |
| E334 | (reserved — WP-3) RECEIPTS.jsonl hash-chain break | same repair rule as E331 |
| E335 | (reserved — WP-3/WP-5) receipt/trust inconsistency: T0/T1 claimed where the rules cap at T2 (commentary, missing prereg/edition hash, `sorry`>0) | the trust derivation is honest — fix the claim or the artifact, never the cap |
| E336 | (reserved — WP-5) `[domains]` pack unknown, unparsable, or invalid schema | fix the pack TOML or drop it from `[domains] packs`/`extra_dirs` |
| W330 | (reserved — WP-3) active ADMITTED rows above `[admit] active_warn` | resolve stale rows or raise the warn threshold deliberately |
| W331 | (reserved — WP-3) an ADMITTED row expires within `[admit] expiry_warn_days` | renew (`admit add` a successor) or resolve before it lapses |
| W332 | (reserved — WP-3) RECEIPTS ledger has no fresh receipt for an enabled gate (advisory staleness) | re-run the gated command so a fresh receipt lands |

### `verify` hardening — verification family (E405–E406 / W405–W406)

| Code | Meaning | Fix |
|---|---|---|
| E405 | (reserved — WP-2) `genome verify --reviewed` without `--reviewer` — reviewer identity is mandatory in v2 | pass `--reviewer <name>` |
| E406 | (reserved — WP-2) a manual's `covers_sha256` drifted: covered file contents changed since `verified` — the deterministic upgrade of W401's name-only diff | re-review the manual and `genome verify <manual> --reviewed --reviewer …` |
| W405 | (reserved — WP-2) `verify` used without `[contract] reviewers` context — the reviewer identity is self-asserted | advisory; declare `[contract] reviewers` to make it an allowlist |
| W406 | (reserved — WP-2) `verified_by` absent on a pre-v2 `verified` entry (migration hygiene) | re-verify once with `--reviewer` to stamp the identity |

## agents

| Code | Meaning | Fix |
|---|---|---|
| E008 | in-progress board row without a well-formed claim | `genome claim <item>` |

## doctor (informational)

| Finding | Meaning |
|---|---|
| stale state | the state doc names a commit that is not HEAD; regenerate or rewrite it |
| append-only violation | the last commit removed lines from the ledger, worklog or feed; restore them |
| missing role | an enabled module's role has no file; create it or remap it (`native:` / `overlay:`) |
| stale state/entry/runbook | untouched for 30 days |
| ruling not applied | an operator ruling has not reached its owner |
| running job edits | a modified file is being executed by a running process |
| `native:` / `overlay:` | not a finding; the role is owned elsewhere by design |
| live claim | who holds what right now |

## Kinds, drift (added with the kernel upgrade)

| Code | Meaning | Fix |
|---|---|---|
| E501–E511, E513, W501–W502, W506–W507 | a declared kind or one of its entities breaks its schema (E510 an edge to a tainted target, E511 a required relation missing, E513 a live row duplicating another's `key_fields` tuple); W506 a membership glob that matches at any depth on an old `schema_version`, W507 a retired `[paths]` key still declared | `references/kinds.md` lists each; W506/W507 name the `genome migrate` rewrite |
| W511–W512 | an entity transitively downstream of a tainted target (W511), or a hypothesis past `proposed` with no prediction or test (W512) | W511: review each hop, or clear the taint (`genome impact` shows the closure); W512: record the prediction or the test, or rewind the state |
| W401 / E401 | a manual's `covers` paths changed after its `verified` sha | review the manual, then `genome verify <doc> --reviewed` |
| W402 | `covers` without `verified` | review, then `genome verify` |
| W403 | the `verified` sha is not in this repo's history | re-verify at a current commit |
| W404 | `covers` matches no tracked file | fix the glob, or the code moved |

## integrity (app / docs / directory)

Added 2026-11-03, when the three absorbed skills' rules were folded into one module. Every
code below is configurable from `genome.toml` (`[app]`, `[docs]`, `ops.dir_globs`), so a
repo states its own integrity law rather than inheriting a linter's opinion.

| Code | Meaning | Fix |
|---|---|---|
| I651 | the toolchain fingerprint, or a probe that cannot run on this machine | none — an I never fails a build; it names what was checked |
| E651 | a declared `[app]` phase (`build` / `test` / `typecheck` / `lint`) failed | fix the code, or correct the command |
| W654 | an advisory phase (`fmt` / `doc`) failed | run the formatter, or accept the drift |
| E652 | a declared `entry` or `manifest` does not exist | fix the path |
| E653 | a `[docs] required` document is absent, or holds no content beyond its heading | write the document |
| E654 | a `[docs] sections` section is missing from a required doc | add the section |
| W653 | a required doc is under `docs.min_lines` | write more, or unset `min_lines` |
| W651 | a required doc is over `docs.max_lines` with no table of contents | add a `## Contents` |
| E655 | an `ops.dir_globs` directory does not exist | create it, or drop the glob |
| E656 | a declared directory exists and is empty (and is not a role's home) | add content, or drop the glob |
| E657 | a declared or inferred install script does not exist | fix `app.install_script` |
| E658 | an install script is not executable | `chmod +x` it |
| W655 | an install script names no verification step | add a `verify` / `--version` probe |

### Project seed

The codes the `[project]` contract section emits. A repo that has run `genome seed --reviewed`
asserts its foundation documents say what the project does, so every one of these is `E`;
before that promotion the same finding is a `W`, because a fresh scaffold is still filling in.
The prefix is computed as `f"{err}659"` / `f"{err}660"`, which is why a static
code scan cannot see them — `check_code_frontier.py` reads the runtime prefix form.

| Code | Meaning | Fix |
|---|---|---|
| E659 | a declared project-contract document is absent, still carries `<!-- seed:unfilled -->`, or is missing a required section | write it, or run `genome seed` to re-scaffold |
| E660 | a declared project-contract document holds nothing beyond its headings, or an acceptance claim has no verification-map row, or the map names evidence that does not exist | write the content; map the claim; fix the path |
| W656 | a seed document names a claim without a prediction or a test | add the prediction, then the test (reserved — no emitter yet) |
| W659 | a required document for a declared surface is absent (scaffolded project) | write it |
| W660 | the E660 shape on a project that has not reviewed its seed yet (scaffolded) | write the content |

### Which toolchain, and how it is found

`app.toolchain` names one directly and wins outright — a Rust workspace with a bundled JS
tool is a Rust project. With no declaration the manifest decides, and only one manifest
may match: two is a monorepo the operator classifies, because guessing here would run the
wrong toolchain's checks and report a clean build for a repo that was never compiled.

| Toolchain | Manifest | Probe | Default `build` |
|---|---|---|---|
| rust | `Cargo.toml` | `cargo --version` | `cargo build --workspace --locked` |
| go | `go.mod` | `go version` | `go build ./...` |
| java | `pom.xml`, `build.gradle(.kts)`, `settings.gradle(.kts)` | `java -version` | `./gradlew build -x test` |
| typescript | `tsconfig.json` | `node --version` | `npx tsc --noEmit` |
| node | `package.json` | `node --version` | `npm run build` |
| python | `pyproject.toml`, `setup.py`, `setup.cfg`, `requirements.txt` | `python3 --version` | `python3 -m compileall -q .` |

Two of those manifest lists earned their shape the hard way. `settings.gradle(.kts)` is
in java's because a multi-module Gradle project declares its modules there and may carry
NO root build script, and the build-file-only list left it reading as a repo with no build
— the silence that looks like a green build. And `tsconfig.json` probes `node`, never
`npx tsc`: with no `node_modules`, npx resolves the name from the registry, prints "This
is not the tsc command you are looking for" and exits 0, so a TypeScript repo whose `tsc`
is simply absent probes as a healthy toolchain.

Java's default build prefers the vendored `./gradlew` over a system `gradle`: the wrapper
pins the toolchain version, which is why a repo vendors it. A Maven project writes its own
`[app] build` — or leaves the field off and declares nothing, which is a legitimate answer
for a repo whose build is CI's business.

`redteam6` asserts one repo per manifest, so a manifest that stops being recognised fails
the suite instead of quietly reading as "no build".

A genome ROLE directory is exempt from E656: `genome init` creates those empty and they
fill as the work happens, so its emptiness is a project's lifecycle, not a defect.





## typology (document classes & code budgets)

The `[typology]` profile classes every doc and source file, and `[code_budgets]`
caps polyglot source size. Severity follows each class's `budget_mode` /
`[code_budgets] mode`: `error` mints an `E`, `warn` a `W`. The `OB-*` /
`PR-*` record codes live in `references/v3.md` (schema_version 3 only), which
`check_code_frontier.py` reads alongside this file.

| Code | Meaning | Fix |
|---|---|---|
| E030 | a polyglot source file exceeds `[code_budgets]` `max_lines`/`max_chars` (or its `by_ext` override) with `mode = "error"` | split by subsystem/module, or extract helpers/data tables; or set `mode = "warn"` |
| W030 | the same budget breach with `mode = "warn"` | same fix, advisory only |
| E315 | the deterministic compiler refused to inline a sensitive or git-ignored file — an `<!-- genome:inline ... -->` directive, a `compile_target`, or an archive `INDEX.md` names one | remove the directive or fix the target path; sensitive/ignored content is never compiled into a doc |
| E601 | a classified doc sits outside its class's `allowed_dirs` | `mv` it into the canonical dir the finding names (archive-class docs: `genome archive --apply`) |
| E602 | a classified doc is missing frontmatter fields its class requires | add the fields the finding lists |
| E603 | a doc exceeds its class's `max_chars` under `budget_mode = "error"` | split the doc or archive its history — never drop invariants |
| W603 | the same `max_chars` breach under `budget_mode = "warn"` | same fix, advisory only |
| W604 | a directory holds more flat docs than its class's `max_flat_files` | `genome categorize --dir <dir>` groups them into buckets + INDEX.md |
| W605 | an ephemeral doc is past its grace/TTL with 0 live inbound links | `genome archive --apply` |
| W606 | more than one competing state doc exists | keep one canonical state doc; archive or consolidate the rest |
| E607 | `[typology] profile` names a profile that does not exist — it silently fell back to `minimal` | fix the spelling; known profiles are in `references/typology.md` |
| W607 | `[typology] enabled = true` with no `profile` — the implicit `minimal` profile applies | declare `profile = "..."` so the choice is explicit |
