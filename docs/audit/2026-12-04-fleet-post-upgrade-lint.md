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

## Execution addendum — 2026-12-05 third pass (warning-level residuals)

Cleared mechanically; each verified `genome lint` clean before push:

- **law-of-one-india**: W009 — `COMMUNITY-AUDIT-2026-11-15.md` added to `docs/INDEX.md`
  ownership map + `docs/PAGE-INDEX.md`. Lint clean, pushed.
- **ishanparihar-svelte**: E004×4 — four `research/audits/` files renamed with commit-date
  stamps, five referencing docs updated, transients adopted; W009 — `REBRAND-FINDINGS.md`
  added to `docs/PAGE-INDEX.md`; W006 — `2026-11-23-gap-outline-verified.md` archived
  (superseded by the 11-24 sweep). Lint clean, pushed.
- **kali-mahabali**: W009×11 — orphaned doc pages linked from `docs/MIGRATION.md`
  "Related documentation". Remaining W008×3 + W010 are README edits; README carries
  foreign uncommitted work — owner-side.
- **ishan-parihar**: W008×10 needs README flagship-section restructuring (README links,
  not paraphrases, FLAGSHIPS.md) — branding judgement, owner-side.
- **switchpost**: W010×3 — TOCs generated for three planning outlines; E010 — the
  `graph.threads.net/debug_token` URL token added to `[core] pointer_ignore`
  (the designed prose-not-pointer escape). Lint clean, pushed.

### Remaining owner-side

- **technical-authority** (17): E010 evidence tokens are a mix of git refs
  (`origin/main`, `feature/*`), cross-repo paths (`../holon`, `holon/docs/*`) and
  possibly-missing `evidence/*` dirs — needs owner judgement per row; candidate for
  `pointer_ignore` entries or register amendments.
- **memory-wire** (26): E002/E003/E010 register format + ~19 W006 duplicate plan owners
  (`2026-11-20/21/22-remaining-gaps-plan*.md` — a real consolidation cluster) + foreign
  uncommitted rmcp migration in tree.
- **artificial-route** (34): E002 `partly closed` status + ~15 E003 terminals without
  evidence + 15 W014 asks open 47 days (operator rulings, not code).
- **mysterium**: resolved via kernel `-2` (see above addendum); uncommitted with owner work.

## Addendum — 2026-12-05 (execution wave 3, kernel -6)

- **Kernel -6 shipped two gaps the sweep exposed.** `[core] evidence_roots` lets
  E010/E013 evidence tokens resolve against declared extra roots (federation cites
  sibling venture checkouts). `key_fields`/`retired_states` + E513 ported from
  holon's undeclared vendored patch (`689f2c4`) — a kind can declare a composite
  identity; live duplicates flag, tombstones don't occupy the key, and a
  `key_fields` entry naming no field is E501 rather than a silent no-op.
- **holon** lints 0E/4W under the PATH kernel (was E501). The 4 W006s are duplicate
  "remaining gaps" plan owners across `docs/design/` + `docs/plans/` — owner
  content-architecture decision.
- **paperclip-zeroclaw-adapter**: 5 E013s resolved — applied-to citations repointed
  to `organism/graveyard/` snapshots (task-grid and platform-infra pools retired).
  0E/1W, pushed.
- **stage-diagnostics** W009 fixed (STATUS briefing linked from README + STATE),
  committed locally — no remote.
- **self-improve-plugin** E020 adopted, pushed. **operant-testing**/**mindstrata**
  TRANSIENTS.md adopted, left untracked in owner-active trees.
- **Final fleet sweep residual (all owner-side):** operant 188E/8W under the new
  kernel (vendored -15 carries undeclared patches — the declared-patch port
  decision), pioneer-qf 181E/145W (fork; reconciliation plan staged), federation
  ~15 W014 + 1 E003, artificial-route 15 W014, holon 4 W006, ishan-parihar 10 W008,
  kali-mahabali 4W. Six repos have no remote and hold commits locally.

## Addendum — 2026-12-05 (execution wave 4, kernel -7/-9: the F1 port lands)

- **holon's F1 patch is upstreamed** (`-7` `5bb61ca`, hardened `-9` `634e810`):
  W00A/W00B audit `core.pointer_ignore` — a suppression that suppresses nothing
  or a glob matching no file is named; an inline `#` reason exempts. The `-9`
  sweep caught two defects in the port itself: `lstrip("./")` collapsed
  `.tmp-test/` → `tmp-test/` (now strips `./` segments only), and existence was
  checked against `cfg.root` alone — now every declared `evidence_roots` root
  counts, because `pointer_exists` never reads them so a sibling-only hit is a
  LIVE suppression, not a W00A.
- **technical-authority found a third form bug:** `pointer_ignore` in `"""..."""`
  triple-quote form can never carry a reason — the comment-pairing regex sees
  the blob's tail as empty. Converted to a single-quoted string with one honest
  reason ("cross-repo paths cited as prose"). W00 clean, pushed.
- **federation:** all 11 dead suppressions now carry `#` reasons — instance
  homes (`~/holon/departments`, operant `.tmp-*`), renamed ventures
  (`agentic-utility/social-media` → `EXPERIMENTAL/social-media-platform`,
  `ishan-parihar/my-projects` → top-level `my-projects/`), stale worktrees.
  E003 (V-142) closed with its evidence arrow (`552d2f4` + the new suites).
  **0E/17W, pushed.**
- **holon** lints fully clean — the 4 W006 duplicate-plan warnings resolved.
- **Remaining warnings are all W014** (open asks awaiting operator rulings):
  paperclip-zeroclaw-adapter Q3 (46d), operant-testing Q1 (29d), federation,
  artificial-route, cloakctl. **mindstrata**'s one W010 is on `THEORY.md`, an
  untracked file inside the owner's in-flight session — left for the owner.
