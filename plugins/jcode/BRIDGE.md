# jcode bridge — routing self-improve lessons into `genome learn-queue`

`jcode-plugins/self-improve-plugin` is a **separate repository**
(`~/Documents/github/jcode-plugins/self-improve-plugin`). This directory ships
the bridge artifacts; applying them is an edit to THAT repo, not to
project-genome. Nothing here modifies the live plugin.

## What the bridge does

self-improve.sh's `turn_end` hook already scores turns
(`skill_worthy>=0.65`, `genome_worthy>=0.70`), runs background curators, and
parses `CURATION:` / `GENOME:` records out of the curator output. Today every
accepted lesson lands in `~/.jcode/self-improve/ledger.jsonl` — an orphaned
append-only file no genome tooling reads.

The bridge adds one branch **after the CURATION parse succeeds**:

```
if genome.toml found walking up from $PWD AND `genome` binary resolves:
    genome learn-queue submit --kind lesson \
        --title "<cue>" --desc "<desc>" --body-stdin \
        --scope repo --applicability conditional \
        --condition "applies only if the curated cue recurs" \
        --evidence <files the turn touched, if any; else --evidence-exempt "...">
    # ledger.jsonl row is STILL written — the ledger stays the jcode-local
    # record; learn-queue is the genome-side staging copy.
else:
    # unchanged legacy path: ledger.jsonl only
```

Single-owner rule (Contract D.5): genome repos get BOTH writes (ledger row +
learn-queue proposal); non-genome repos keep the legacy ledger only. The
learn-queue proposal is `applicability=conditional` by default because a
curated lesson is a candidate, not a rule — the human `approve` gate decides.

`submit-lesson.sh` in this directory is the standalone form of that call for
manual or wrapper use; BRIDGE.md is the patch spec for self-improve.sh itself.

## dream-cap.patch

`dream.sh` runs memory-wire's `GET /banks/<bank>/hygiene` under
`curl --max-time 120`. Hygiene is O(n²) over every row; on the 5,497-row `omp`
bank the pass cannot finish inside the cap (measured >10 min, R15_R11), so
every dream session burns 120 s and records `hygiene rc=28`.

The patch inserts a row-count gate after the existing `rows < 2` check and
before the hygiene curl:

- `rows > 1500` → `record "skipped" "bank too large for hygiene" '{"skipped":true,"reason":"bank-too-large","rows":N}'`, `log_diag`, `cap_file`, `exit 0`.
- The claimed day is kept (same reasoning as the `<2` path: a second session
  reaches the same wall), `applied:false` semantics unchanged, nothing is
  deleted.

Verified: `patch --dry-run -p1` applies cleanly against
`jcode-plugins/self-improve-plugin/dream.sh` at the audited revision, and the
resulting file passes `bash -n`.

## Apply order (operator step, NOT this wave)

1. `cd ~/Documents/github/jcode-plugins/self-improve-plugin`
2. `patch -p1 < <repo>/plugins/jcode/dream-cap.patch`
3. Apply the BRIDGE.md self-improve.sh hunk (or run `submit-lesson.sh` from
   the CURATION handler).
4. `bash -n self-improve.sh dream.sh && shellcheck -S warning *.sh`
