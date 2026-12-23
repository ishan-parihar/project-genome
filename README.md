# project-genome

**A project's knowledge genome: typed document roles with mutability classes, checked by one
stdlib-only CLI — `wake` to orient, `ask` to find the owning section, `close` to lint and commit.**

![genome wake output](assets/genome-wake.png)

## Install (< 60 seconds)

```sh
curl -fsSL https://raw.githubusercontent.com/ishan-parihar/project-genome/main/install.sh | bash
```

The installer puts the `genome` CLI on your PATH (uv → pipx → pip, in that order) and, with
`--skill`, also wires the agent-harness skill bundle into every harness it detects. Windows:
`install.ps1`. The CLI itself is **one file, zero dependencies** — Python ≥ 3.11 standard
library only — so you can also just copy `scripts/genome` into a repo and run it.

## Quickstart: wake → ask → close

```sh
cd your-project
genome init                                   # scaffold genome.toml + the docs skeleton (never overwrites)
genome wake                                   # one call: state, resume point, open asks, jobs, health
genome ask "where does retry logic live?"     # → the owning sections, as path:lines
genome close                                  # lint every enabled module, emit derived zones, commit
```

`wake` is the whole point: after a compaction or a new session, one command tells an agent
what the project is, where it stands, and what is waiting — instead of re-reading the repo.
`close` runs the housekeeping gates (dead links, append-only violations, unapplied rulings,
budgets) and regenerates every derived file, so the docs cannot silently drift from the tree.

## What a doc role looks like

`genome.toml` maps roles to paths. Every document gets exactly one owner, and its mutability
class decides what may change it:

```toml
[paths]
state     = "docs/handoff/STATE.md"   # mutable — rewritten each iteration
register  = "TODO.md"                 # mutable register of open work
worklog   = "docs/kb/WORKLOG.md"      # append-only — gains lines, never edits
ledger    = "docs/kb/CLOSED.md"       # append-only — what was tried and rejected
asks      = "docs/kb/ASKS.md"         # rulings queue: logged → applied → closed
```

`genome lint` enforces the classes: an edit to an append-only file, a `TODO` item with no
evidence, or a backticked path that does not exist are all findings, not style opinions.

## Modules — turn on what you need

`genome init --profile software|research|team|full` picks a starting set; `genome modules`
shows what is live. The CLI ships six modules, all off until configured:

| module | what it owns |
|---|---|
| `core` | roles, routing, register, handoff — the smallest useful genome |
| `records` | decision and regression records, recon-gated and amendable |
| `research` | evidence classes, quarantined figures, hypotheses with verdicts, frozen pre-registrations |
| `ops` | ownership map, dead-link and unreachable-code checks, budgets, secrets scan |
| `agents` | parallel-agent claims and feed |
| `outline` | a derived structural zone gated against drift |

A small app needs `core`; a multi-year R&D program turns on all six. Blueprints
(`genome blueprint list`) scaffold ready-made KB shapes — literature reviews, decision logs,
experiment registers — without hand-writing the `genome.toml`.

Two opt-in runtime surfaces sit beside the lint modules, for repos that want the
CLI reachable *while an agent works* (`references/runtime.md`):

- **`guard`** — a stateless PreToolUse pipeline: one tool-call JSON on stdin, one
  `ALLOW|WARN|REDIRECT|DENY|SEAL` decision on stdout, exit 0 always. Secrets seal,
  runtime state denies, agent-tool residue redirects, typology zones and code
  budgets advise. `genome guard install --host …` emits the host hook adapter —
  dry-run unless `--apply`.
- **`daemon`** — `genome mcp` (JSON-RPC stdio, seven read-only tools), `genome serve`
  (loopback HTTP: `/health`, `/mcp`, `/events`), and `genome hooks install`
  (post-commit/post-checkout index refresh, dry-run by default).

And `genome graph` wraps Graphify 0.9.x cache-strict — every byte lands under
`$XDG_CACHE_HOME/genome/graphs/<repo-id>/`, never in the repo — with deterministic
gap-fill extractors (`graph-patch.json`) for `.mq4/.mq5`, `.ipynb`, `.tex`,
`Dockerfile`, `.csv` and Markdown wikilinks/frontmatter that the AST pass misses.

## Honest notes

- **Adoption has a real overhead.** `genome init` scaffolds a `genome.toml` and a docs
  skeleton, and the value only appears once documents actually carry roles and the team (or
  agent) runs `wake`/`ask`/`close`. On a repo where nobody reads the KB, it is ceremony.
- **It is a linter with opinions, not a generator.** It checks that docs have owners and
  mutability classes; it does not write your architecture for you.
- **The eval suite is the proof.** `evals/` holds 16 graded scenarios run end-to-end by
  `evals/grade.py`; the release gate is `python3 scripts/test_genome.py` (100 cases) plus
  `scripts/test_package.py` (wheel install, byte parity with the vendored CLI).

## Documentation

The docs are themselves a genome — [docs/handoff/README.md](docs/handoff/README.md) is the
entry point that says which file answers which question.

- [docs/RUNBOOK.md](docs/RUNBOOK.md) — exact commands and environment traps
- [docs/OUTLINE.md](docs/OUTLINE.md) — architecture and reading order
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — how the pieces fit together
- [docs/INDEX.md](docs/INDEX.md) — which doc owns which question
- [docs/PUBLISHING.md](docs/PUBLISHING.md) — the PyPI release path
- [docs/installer-guard-parity.md](docs/installer-guard-parity.md) — installer parity rules
- [references/core.md](references/core.md) — the rules every adopting project lives under
- [references/typology.md](references/typology.md) — doc classes, archetype profiles, budgets
- [references/runtime.md](references/runtime.md) — guard / mcp / serve / hooks / graph
- [TODO.md](TODO.md) — what is open, with evidence per verdict

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The short version: the CLI is edited only in `src/`
(never `scripts/genome`, which is built), the build must stay byte-stable, and
`python3 scripts/test_genome.py` must pass before a commit lands.

## License

[MIT](LICENSE) © 2026 Ishan Parihar
