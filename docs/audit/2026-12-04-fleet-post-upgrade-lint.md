# Fleet post-upgrade lint — owner punch list (2026-12-04)

Measured by running each repo's own upgraded `scripts/genome lint` after the
`2026.12.04-7` dispatch. **150 findings across 30 repos.** This is each repo's
pre-existing lint debt, surfaced by the new kernel — not dispatch damage. Owners
fix in their own repo; the kernel already prints the remedy per finding
(`genome lint --code <X>`, `genome doctor <code>`).

## Contents

| § | what it holds |
|---|---|
| [Totals by code](#totals-by-code) | what the fleet owes, aggregated |
| [Per-repo list](#per-repo-list) | repo → code counts, worst first |
| [The dominant fix](#the-dominant-fix) | E020 is mechanical: `genome tadopt <file>` |

## Totals by code

| code | count | meaning | typical remedy |
|---|---|---|---|
| E020 | 75 | dated file with no transients row | `genome tadopt <file>` per file |
| W008 | 9 | generated zone drift / boundary | re-emit the zone (`genome outline` etc.) |
| W009 | 8 | outward page nothing links | link it or retire it |
| W010 | 5 | missing TOC | add the contents block |
| W006 | 9 | two docs answer one question | keep one owner |
| E010 | 9 | register evidence path missing | fix the path or the row |
| E003 | 7 | terminal record without evidence arrow | amend the row |
| E004 | 4 | (per `references/lint-rules.md`) | per-finding remedy |
| E002 | 2 | register defect | per-finding remedy |
| E022 | 2 | (per `references/lint-rules.md`) | per-finding remedy |
| E306 | 1 | `_headers`: no role points here | `genome place --file _headers …` |
| W014 | 6 | open ask awaiting the operator | `genome q rule` per repo |
| W105 | 1 | (per `references/lint-rules.md`) | per-finding remedy |

## Per-repo list

| findings | repo | codes |
|---|---|---|
| 19 | `webdev/technical-authority` | E003×4, E010×6, E020×6, E306×1, W006×2 |
| 18 | `my-projects/agentic-utility/memory/memory-wire` | E002×1, E003×3, E010×2, E020×6, W006×6 |
| 13 | `my-projects/agentic-utility/proxy/artificial-route` | E002×1, E020×6, W014×6 |
| 12 | `webdev/ishanparihar-svelte` | E004×4, E020×6, W006×1, W009×1 |
| 11 | `EXPERIMENTAL/kali-mahabali` | E020×1, W008×3, W009×6, W010×1 |
| 10 | `my-projects/agentic-utility/interaction-surfaces/switchpost` | E010×1, E020×6, W010×3 |
| 10 | `ishan-parihar` | E020×4, W008×6 |
| 6 | `my-projects/agentic-utility/content-creation/openscript` | E020×6 |
| 6 | `my-projects/agentic-utility/delegation/aportal` | E020×6 |
| 3 | `my-projects/agentic-utility/interaction-surfaces/linkedin-lyr` | E020×3 |
| 3 | `qf-core/metatrader-bridge` | E020×3 |
| 3 | `webdev/metasystemic-blog/the-undercurrent` | E020×3 |
| 2 | `my-projects/agentic-utility/content-creation/deckmill` | E020×2 |
| 2 | `game-development/holosim-infinite` | E020×2 |
| 2 | `game-development/mindstrata` | E020×1, W010×1 |
| 2 | `saas/lifeos-website` | E020×2 |
| 2 | `webdev/core-infra/ecosystem-core` | E020×2 |
| 2 | `webdev/law-of-one-india` | E020×1, W009×1 |
| 1 | `my-projects/agentic-utility/cogniton/thinking-steroid` | E020×1 |
| 1 | `my-projects/agentic-utility/content-creation/project-influencer` | E020×1 |
| 1 | `my-projects/agentic-utility/interaction-surfaces/reddit-lyr` | E020×1 |
| 1 | `game-development/mysterium` | W105×1 |
| 1 | `game-development/palimpsest` | E020×1 |
| 1 | `saas/c-suite-agents-mcp` | E020×1 |
| 1 | `saas/lifeos-bot` | E020×1 |
| 1 | `webdev/core-infra/ecosystem-auth` | E020×1 |
| 1 | `webdev/ishan-parihar-web` | E022×1 |
| 1 | `webdev/metasystemic-blog/the-undercurrent-web` | E022×1 |
| 1 | `my-projects/agentic-utility/interaction-surfaces/discord-lyr` | E020×1 |
| 1 | `my-projects/agentic-utility/interaction-surfaces/tg-lyr` | E020×1 |

Half the fleet's debt is one mechanical fix: **75 E020s are `genome tadopt
<dated-file>` each** — no judgement required, the command the finding itself
prints. The remaining ~75 are real per-repo judgement (evidence paths, record
amendments, doc ownership) and belong to each repo's owner session.

## The dominant fix

```
cd <repo> && scripts/genome lint --code E --all   # every error, one list
scripts/genome tadopt <file>                      # per E020 file
scripts/genome close                              # re-checks everything
```

## Execution addendum — 2026-12-05 second pass

- **E020 sweep executed**: `genome tadopt` across ~35 repos adopted ~200 dated files,
  zero failures. Residual ~90 findings are per-repo judgement, not mechanical.
- **E022 ×2 fixed and pushed**: `ishan-parihar-web` `c142ebd8`,
  `the-undercurrent-web` `8c3c3588` — `.edges.db` untracked + gitignored.
- **mysterium W105 resolved via kernel upgrade, not a doc edit**: the cited record
  `MY-RG-0030` exists — it lives in an organ-scoped core
  (`docs/system/sub-systems/catalyst/core/regressions/`) that the genome record
  index could not see. Kernel `2026.12.05-2` (`93b15f0`) adds federated record
  roots: `[paths] decisions`/`regressions` accept TOML lists with globs; readers
  scan all roots, writers keep the first. Adopting it surfaced 11 real E105s
  (lowercase severities in organ records) — fixed through `arch.py update` with
  ledger receipts; `genome lint` clean, `arch.py validate` 0 violations.
  **Uncommitted in mysterium** — an owner session has ~90 in-flight files
  (registries-module removal); the genome.toml + record fixes ride with it.
- Remaining residuals are owner-side: register evidence paths (technical-authority,
  memory-wire, artificial-route), W006 duplicate plan owners (memory-wire ~19!),
  W008 README paraphrases, W010 TOCs, W014 open asks (operator rulings).
