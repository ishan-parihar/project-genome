# lint-rules.md — every code, what it means, the fix

`genome lint` exits 2 on any E###, and 0 with warnings only; `--advisory` always exits 0. Output is capped at 5
lines per code; `--code E303 --all` shows every line for one code, and `--only <module>` runs one module.

Errors are doctrine violations. Warnings are hygiene, or judgement the linter can only point at.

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
| E020 | a dated file under `docs/plans/` or `docs/audit/` has no transients row, a row names a file that does not exist, or an `archived` row has neither a consolidation target nor evidence | `genome tadopt <path>` to adopt it, `--target <path>` or `--nothing-durable "<why>"` to close it, or delete the file |
| E021 | one agent holds more than one active (`open` / `in-progress`) workflow row | finish or release one — one agent, one active row |
| E022 | a runtime database (`*.db`, `*.sqlite`, `*.sqlite3`) is tracked in git — it changes every run, so a commit is an unreviewable binary diff and a merge nobody can resolve | `git rm --cached <file>` (keeps the file), then move it outside the repo, under `.genome/`, or into a gitignored state dir |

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
| W00A | `core.pointer_ignore` names a path that exists in this repo — a suppression that suppresses nothing | remove the entry, or give it an inline `#` reason if the suppression is deliberate |
| W00B | `core.pointer_ignore` names a glob or file whose directory exists but which matches nothing | fix the glob, or give it an inline `#` reason if "not in this repo" is the point |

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




