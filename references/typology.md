# typology.md — document classes, archetype profiles, budgets and compile

Contents: what typology is · the 7 classes · the 8 profiles · config keys · the lint codes ·
auto-archive and rollback · `genome categorize` · `genome compile` · non-git vaults.

`[typology]` is opt-in: a repo declares `enabled = true` and a `profile`, and genome then
classifies every Markdown doc in the tree into one of seven classes and checks it against
that class's rules — where it may live, what frontmatter it must carry, how large it may
be, how many may sit flat in one directory. It is the same machinery whether the repo is a
code project, a quant research desk, an infra deployment or a pure-Markdown knowledge vault.

```toml
[typology]
enabled = true
profile = "library"
```

The profile name is law: an unknown name falls back to `minimal` **and E607 says so** —
a typo must never silently weaken enforcement. `enabled = true` with no `profile` runs the
implicit `minimal` and W607 asks you to name it.

## The 7 classes

| class | owns | typical homes |
|---|---|---|
| `core_context` | the entry contract — what an agent reads first | `AGENTS.md`, `README.md` at root |
| `structure` | durable architecture and reference prose | `docs/`, `docs/ARCHITECTURE.md` |
| `state` | where the project stands right now | `PROGRESS.md`, `docs/handoff/STATE.md` |
| `record` | decisions, regressions, preregistrations — immutable law | `docs/decisions`, `docs/regressions`, `doctrine/`, `core/` |
| `ephemeral` | plans, audits, incidents — dated, TTL'd, archivable | `docs/plans`, `docs/audit`, `logs/`, `runs/` |
| `evidence` | research, data notes, knowledge answers | `evidence/`, `research/`, `docs/kb/` |
| `archive` | cold storage, excluded from hot context | `archive/`, `docs/archive/` |

A doc's class is decided by frontmatter (`doc_class:` / `typology_class:`), then the
archive dir, then canonical filenames, then — in order — `record`, `ephemeral`,
`evidence`, `structure` `allowed_dirs`. Anything unmatched is unchecked: typology never
forces a doc into a class it does not fit.

## The 8 profiles

| profile | for | shape |
|---|---|---|
| `minimal` | the smallest honest repo | root context + `docs/` structure, decisions/regressions records, plans/audit ephemeral, `evidence`+`research`, archive |
| `library` | a code library or tool repo | `minimal` + `docs/adrs`, `docs/rfcs`, `benchmarks/` |
| `saas` | a service with incidents and runbooks | `library` + `docs/incidents`, RUNBOOK canonical, 14k state budget |
| `holon-venture` | a venture repo in the holon org | adds `objectives/`, `guards/`, `processes/`, `adrs/` at root, tighter budgets (14k context, 12k ephemeral) |
| `holon-holding` | the holding/parent repo | adds `goal-pipeline/`, `board/packs`, `docs/design`, 50-record flat cap |
| `quant-research` | a quant research desk (pioneer-qf shape) | data spine: `Shared/data`, `data`, `strategies`, `strategies/mql5`, `engine`, `doctrine/`, `core/` prereg vault; sanctioned `archive/`; `logs/`+`runs/` ephemeral; MQL structure. Pair with `ops.bulk_globs` extended by the binary extensions E317 nets (`*.parquet *.pkl *.npz *.onnx *.ex5 *.ex4 *.h5`) and a per-language `[code_budgets]` table |
| `infra-docker` | a deployment/infra repo | `docker/`, `compose/`, `systemd/`, `monitoring/` structure; `var/log`+`backups/` ephemeral; `var/` state; **declared root entrypoints** via `allowed_root_scripts` so `deploy-*.sh` never reads as a stray |
| `kb-vault` | a pure-Markdown knowledge vault, **non-git safe** | the real vault shape: `docs/{agents,answer,archive,audit,generated,handoff,plans,playbooks,records,registers,kb}`, `research/`, `prereg/`, optional `ontology/`, `genome/kinds/` for vault-declared kinds. `record` requires **no** frontmatter — the vault accepts both `id/kind/state` records and `title/updated/sources` notes. `papers/`, `assets/`, `data/` are evidence; nothing here needs git |

The five original profiles are unchanged; the three v2 profiles were added
2026-12-23 and are the ones `quant-research`-shaped, docker-deployment and
knowledge-base repos should declare.

## Config keys

```toml
[typology]
enabled = true
profile = "quant-research"
auto_archive_grace_days = 7    # terminal-status docs wait this long before W605
default_ttl_days = 14          # ephemeral docs without ttl_days expire after this
archive_dir = "archive"        # where `genome archive` moves docs (must match a class)

[typology.record]              # per-class overrides merge over the profile
required_frontmatter = ["id", "state"]
max_flat_files = 60

[typology.core_context]
allowed_root_scripts = ["deploy-*.sh", "provision-host.sh"]   # NEW class key (v2)
```

Class keys: `allowed_dirs`, `canonical_files`, `required_frontmatter`, `max_chars`,
`max_flat_files`, `compile_target`, `compile_block`, `immutable`,
`exclude_from_hot_context`, `budget_mode` (`error`|`warn`), `allowed_root_scripts`,
`budget_exempt_dirs`.
`allowed_root_scripts` is the one key that feeds the **ops** checks, not the doc
rules: globs naming root-level entrypoint scripts (`deploy-*.sh`) that W017/E306
must never call stray. It is collected across all classes, so declare it under
whichever class owns context. `budget_exempt_dirs` names directories whose docs are
exempt from the `max_chars` budget only — E603/W603 do not fire there, while E601
(placement) and E602 (required frontmatter) still do. Use it for dirs that hold
generated or vendored prose a human does not curate.

## The lint codes

| code | severity | meaning |
|---|---|---|
| E601 | error | a classified doc sits outside its class's `allowed_dirs` — `mv` it to the dir the finding names |
| E602 | error | a classified doc is missing frontmatter fields its class requires — add them, or override `required_frontmatter` |
| E603 | error | doc exceeds `max_chars` under `budget_mode = "error"` — split or archive history |
| W603 | warn | the same breach under `budget_mode = "warn"` |
| W604 | warn | a directory holds more flat docs than `max_flat_files` — `genome categorize --dir` |
| W605 | warn | an ephemeral doc is past grace/TTL with 0 live inbound links — `genome archive --apply` |
| W606 | warn | more than one competing state doc — keep one canonical, archive the rest |
| E607 | error | `[typology] profile` names an unknown profile — it fell back to `minimal`; fix the spelling |
| W607 | warn | `enabled = true` with no `profile` — the implicit `minimal` applies; declare one |

Typology also participates in two older codes: `[code_budgets]` source-file caps
emit E030/W030 per language, and the deterministic compiler's refusals are E315.
See `references/lint-rules.md` for the full catalogue.

## Auto-archive, categorize, compile

- **`genome archive`** moves a doc to the archive dir (or `--apply`s the W605
  plan for expired ephemerals). `--rollback` restores the last auto-archive —
  the move is recorded, never a delete.
- **`genome categorize --dir <dir>`** groups a flat directory over
  `max_flat_files` into `YYYY-MM/` buckets (or topic buckets from frontmatter)
  and writes an `INDEX.md`.
- **`genome compile`** deterministically updates `<!-- genome:begin/end -->`
  zones: the `typology_map` in the core-context target, `structure_map`,
  `state_rollup`, `archive_index`. E006 verifies the sha; a hand-edited zone is
  an error — fix the source and re-emit.

## Non-git vaults

`kb-vault` is safe without git: classification walks the filesystem, the
archive/grace checks read frontmatter dates, and nothing in the profile assumes
`git ls-files`. A vault that is also a git repo gets the same checks plus the
ops-module git findings.
