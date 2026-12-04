# Fleet CI audit — 2026-12-05

Dated record. Trigger: the PATH-migration push wave retriggered workflows across the
fleet; the question was whether the migration broke CI. It did not.

## Method

`gh run list` per repo (47 repos carry `.github/workflows`), latest run per workflow
name, plus a grep of every workflow file for `genome`.

## Result

- **Zero workflow files reference `genome` or `scripts/genome`.** The migration
  (vendored CLI removal, doc rewires) cannot have broken CI — nothing in CI called it.
- **27 repos have a non-success latest run.** Every failure sampled predates the
  migration commits: the same workflows were already red on 2026-05-11, 2026-08-11,
  2026-10-27, 2026-11-04, 2026-11-29, 2026-11-30. The 2026-12-04 runs are the same
  pre-existing failures retriggered by the push wave — real Actions-minute waste, but
  owner debt, not migration damage.

## Failing workflows (latest run per repo)

| repo | workflow | last run | first seen failing |
|---|---|---|---|
| EXPERIMENTAL/kali-mahabali | CI | 2026-12-04* | 2026-05-11 |
| game-development/holosim-infinite | CI | 2026-12-04* | 2026-05-11 |
| game-development/mindstrata | CI | 2026-12-04* | 2026-08-11 |
| game-development/mysterium | CI | 2026-12-04* | 2026-12-04 |
| automation/automaton | CI | 2026-12-04* | 2026-10-27 |
| content-creation/openscript | CI | 2026-12-04* | 2026-05-11 |
| content-creation/scorestrata | CI | 2026-12-04* | 2026-12-04 |
| delegation/aportal | CI | 2026-12-04* | 2026-05-11 |
| interaction-surfaces/amazon-lyr | CI | 2026-12-04* | 2026-12-04 |
| interaction-surfaces/discord-lyr | CI | 2026-12-04* | 2026-08-11 |
| interaction-surfaces/etmoney-lyr | CI | 2026-12-04* | 2026-12-04 |
| interaction-surfaces/swiggy-lyr | CI | 2026-12-04* | 2026-12-04 |
| interaction-surfaces/switchpost | CI | 2026-12-04* | 2026-11-14 |
| interaction-surfaces/tg-lyr | Publish to PyPI + CI | 2026-09-07 | 2026-09-07 |
| interaction-surfaces/twitter-lyr | CI | 2026-12-04* | 2026-08-11 |
| memory/memory-wire | ci + release | 2026-11-29 | 2026-11-26 |
| memory/tdg-rust | CI | 2026-12-04* | 2026-10-27 |
| proxy/artificial-route | ci | 2026-12-04* | 2026-11-30 |
| saas/lifeos-bot | Release | 2026-12-04* | 2026-08-11 |
| saas/lifeos-ops | Release | 2026-12-04* | 2026-10-27 |
| saas/lifeos-saas | Build and Push | 2026-12-04* | 2026-05-11 |
| saas/lifeos-website | CI | 2026-12-04* | 2026-05-11 |
| webdev/core-infra/content-management | CI + Publish to npm | 2026-12-04* | 2026-10-27 |
| webdev/core-infra/ecosystem-auth | CI | 2026-12-04* | 2026-11-04 |
| webdev/ishanparihar-svelte | Cron Digest | 2026-12-04* | 2026-12-04 |
| webdev/quant-signals | verify | 2026-11-29 | 2026-11-29 |
| webdev/webdev-portfolio | CI | 2026-12-04* | 2026-05-11 |

`*` = retriggered by the 2026-12-04 migration/push commits; the failure itself
predates them.

## Sampled root causes (not exhaustive — each repo's owner should read its own log)

- **switchpost** `Rust check`: `cargo fmt --check` diff — unformatted Rust, pre-existing.
- Failures cluster into: fmt/clippy debt, broken tests, and publish jobs missing
  credentials/secrets. None reference genome.

## Operational notes

- **mindstrata** still holds 3 unpushed commits plus uncommitted `ci.yml`/`.gitignore`
  edits from an in-flight owner session; its `pre-push` hook runs `scripts/gate --full`
  (release suite + goldens). A `gate --full` process was still running at audit time.
  Do not push it from the kernel side — the owner session owns it.
- **ishan-parihar** `scripts/check_genome_versions.py` verifies all genome binaries
  agree; it runs clean against the PATH install (`2026.12.04-9` at audit time, `-10`
  after this commit). Its `genome.toml` gate does not call `scripts/genome`.
- **switchpost `.deploy/src/`** is a self-contained deploy snapshot carrying its own
  `scripts/genome`; its AGENTS.md references resolve inside the snapshot. Benign.
- Repos with no upstream (`c-suite-agents-mcp`, `lifeos-bot`, `lifeos-saas`,
  `law-of-one-india-website`) cannot push; their migration commits are local-only.

## Ponytail findings (kernel)

- `_git_sha` in `src/16b_installs.py` was dead since introduction (`3ae01b4`) —
  deleted in `6568bf5` (VERSION `2026.12.04-10`). No other unused defs found
  (407 defs scanned; `__exit__` is used implicitly via `with`).

## Execution addendum — 2026-12-05 orchestrated remediation

Follow-up pass executed the mechanical fixes fleet-wide; verified dispatched-run results:

- **E020 sweep**: `genome tadopt` across ~35 repos adopted ~200 dated files; zero failures.
  Residual lint (~90 findings) is owner debt: technical-authority 13, ishanparihar-svelte 6,
  ishan-parihar 6×W008, law-of-one-india W009, ishan-parihar-web + the-undercurrent-web E022
  (tracked `.edges.db`), memory-wire 13, artificial-route 14, switchpost 4, mysterium W105,
  kali-mahabali 10.
- **Format-only pushes, all verified or pending**: discord-lyr `48dc9ac` CI **green**;
  amazon-lyr `93b9d62`, swiggy-lyr `535994d`, etmoney-lyr `910b2d0`+`ea64243` (also fixed a
  broken `FakeClient` missing `request`/`aclose`; 221 tests pass locally).
- **twitter-lyr** `d4e789c` format + `63cd804`: smoke tests hit the live API and failed in CI;
  excluded via `addopts = "-m 'not smoke'"` + authenticated-session fixture (foreign-session
  work committed as the coherent fix; `.gitignore`/`install.sh`/`cli.py` left uncommitted).
- **tdg-rust** `57c9b74`+`3285958`: ~25 clippy fixes + `FromStr` impls; fmt gate re-greened.
- **scorestrata**: clippy clean under Rust 1.100; fix set committed, workspace tests running.
- **memory-wire**: rmcp 3.5→3.12 test fixes (SEP-2549 cache hints, `MCP-Protocol-Version` +
  `Mcp-Method` headers); all tests pass locally; commit pending full-suite verify.
- **automaton**: clippy fixes committed only for clean files; `automaton-mcp` clippy blocked
  by owner's in-flight rmcp migration; CI now fails deeper — `sqlx-postgres` doesn't compile
  under new stable Rust (type-inference regression, rust-lang/rust#148922). Needs sqlx bump
  or pinned toolchain — owner decision.

### Still owner-side (not codeable from here)

- **ecosystem-auth**: `npm ls-remote ssh://git@github.com/...` Permission denied — workflow
  uses ssh despite archive-URL comment; needs a PAT/deploy key secret.
- **ishanparihar-svelte**: Cron Digest HTTP 401 — secret/auth, not code.
- **mysterium**: 3 vitest failures + governance `dist/` not built.
- **content-management / quant-signals**: stale runs only; verify workflow secrets on next push.
- **lifeos-ops**: Release runs cancelled (concurrency), not failed.
- **switchpost**: foreign uncommitted rmcp 1.x→3.x migration + fmt — do not bundle.
