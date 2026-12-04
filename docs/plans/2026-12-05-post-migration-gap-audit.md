# Post-migration gap audit — outline plan

Dated outline, drafted **2026-12-05** after the Q1 execution wave (fleet at
`2026.12.04-8`, 84/84, PATH installs canonical). Scope: bottlenecks /
fragmentation / integration gaps, ponytail-audit redundancy, and
feature/operational upgrades — measured on the live tree, not remembered.

## Contents

| § | what it holds |
|---|---|
| [Method](#method) | what was measured and how |
| [Gaps found](#gaps-found) | each gap, its evidence, its owner surface |
| [Waves](#waves) | execution order |
| [Not gaps](#not-gaps) | checked and cleared, so the next audit does not re-derive them |

## Method

- Live probes, not prose: `installs scan` run inside an adopting repo,
  `installs verify --against-shipped` against the real 68-row registry,
  `genome upgrade` inside a migrated (CLI-less) repo.
- Source reads of the surfaces the migration changed: `src/16b_installs.py`
  (scan/verify/dispatch), `references/adoption.md`, `SKILL.md` recipe block,
  `references/agents.md`.
- Ponytail-audit pass over the changed surface only — the kernel has been
  through three consolidation waves; a whole-file re-audit was not repeated.

## Gaps found

### G1 — `installs scan` reports phantom unregistered installs on symlinked roots (kernel bug)

**Evidence (measured 2026-12-05, this machine):** every skills root
(`~/.agents/skills/project-genome`, `~/.claude/…`, `~/.codex/…`, …) is a symlink
chain resolving to `~/Documents/github/agentic-systems/project-genome`. The
scan's skills branch checks `str(p.resolve()) not in known` — resolved path
against *unresolved* registered paths — so all six roots report the same repo
path as "unregistered skill", twice in one run, exit 2, on every scan. The
suggested remedy (`register skill <repo-path>`) would register locus 1, the
kernel source, as an install — a wrong row.

**Root cause:** `src/16b_installs.py` scan branch (~line 1330): `known` holds
registered paths as-given; the skills loop resolves before comparing, and
`found` is never deduplicated. The bin branch already handles this correctly
(`resolved_known` exists for it — the skills branch never got the same
treatment).

**Fix:** compare the resolved root against `known ∪ resolved_known`, dedupe
`found` by (kind, resolved path), and report the conventional root path (what
the operator recognises), not the resolved target. **Gate:** new case in
`scripts/test_genome.py` — symlinked skills root already registered must not
be re-reported; an genuinely unregistered root still is.

### G2 — adoption docs still teach vendoring as step 1 (doc drift vs Q1)

**Evidence:** `references/adoption.md:8` — "Copy the CLI in: `cp
<skill>/scripts/genome scripts/genome`"; `SKILL.md:377-380` same recipe;
`references/agents.md` (~line 93) tells vendored repos to invoke
`python3 scripts/genome`. Q1 ruled PATH installs canonical; 56 repos just
migrated. A new adoption following these docs re-creates the exact debt the
fleet just paid down.

**Fix:** rewrite the recipe PATH-first (`genome` on PATH via install.sh /
uv tool; `genome.toml` + `genome init` unchanged), mark vendoring as the
legacy opt-in that remains only for declared-patch repos (holon, operant,
sourcehound). **Gate:** `check_docs_lint` + `check_command_map` green;
no count-claim drift.

### G3 — `installs list`/`verify` give `kb` rows no PATH-context (minor UX)

**Evidence:** migrated rows read `version none` — honest, but `installs list`
gives the operator no hint that "none" now means *PATH-installed, always
current* rather than *unknown*. One-line kind annotation in `list` output
(`kb (PATH)`) would close the last ambiguity the migration introduced.
**Gate:** output-string assertion in the installs suite.

## Waves

| wave | contents | size |
|---|---|---|
| W0 | G1 kernel fix + test, VERSION bump, rebuild, gates | small |
| W1 | G2 doc rewrite (adoption.md, SKILL.md, agents.md), sync skill copy | small |
| W2 | G3 `installs list` annotation + test | trivial |

W0 blocks nothing; W1/W2 are independent of each other.

## Not gaps

Checked and cleared — do not re-audit without new evidence:

- `genome upgrade` inside a migrated repo: reports "up to date" against the
  skill copy correctly; dispatch skips CLI-less kb rows (`_repo_cli` None).
- `verify --against-shipped`: honest after `-8` — 4 BEHIND (3 declared-patch
  vendored + pioneer-qf fork), 0 MISSING noise.
- pioneer-qf fork: `bin/genome` untouched by the dispatch (still the 251-line
  launcher); reconciliation plan owns its cutover.
- `installs scan --roots` genome.toml sweep: dedupes against `known` correctly.
- Registry: 68 rows, all present, versions unchanged, exit 0.
- Suite/gates: 84/84, counts 14/11, docs-lint 11/11, command-map 58/58,
  ps1 ok, lint 0E/1I.
