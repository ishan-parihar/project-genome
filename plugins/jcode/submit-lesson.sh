#!/bin/sh
# genome-learning bridge for jcode's self-improve-plugin.
#
# Submit one lesson candidate. When a genome.toml exists at or above the
# current directory, the candidate is staged via `genome learn-queue submit`
# (human-gated; stays pending until `genome learn-queue approve`). Otherwise
# it falls back to the legacy jcode ledger at
# ~/.jcode/self-improve/ledger.jsonl so non-genome repos keep working.
#
# Usage:
#   submit-lesson.sh --title "..." --desc "..." [--body-file f | --body-stdin]
#                    [--kind lesson|failure] [--condition "..."]
#
# Every failure path exits 0 — lesson capture must never break a turn.
set -u

kind="lesson" title="" desc="" body="" bodyfile="" condition="" use_stdin=0
while [ $# -gt 0 ]; do
  case "$1" in
    --kind) kind="$2"; shift 2 ;;
    --title) title="$2"; shift 2 ;;
    --desc) desc="$2"; shift 2 ;;
    --body) body="$2"; shift 2 ;;
    --body-file) bodyfile="$2"; shift 2 ;;
    --body-stdin) use_stdin=1; shift ;;
    --condition) condition="$2"; shift 2 ;;
    *) shift ;;
  esac
done

[ -n "$bodyfile" ] && body="$(cat "$bodyfile" 2>/dev/null || true)"
[ "$use_stdin" = "1" ] && body="$(cat 2>/dev/null || true)"
[ -n "$body" ] || body="$desc"

# Locate genome.toml upward from cwd.
root="" d="$(pwd)"
while [ "$d" != "/" ]; do
  if [ -f "$d/genome.toml" ]; then root="$d"; break; fi
  d="$(dirname "$d")"
done

GENOME_BIN=""
if command -v genome >/dev/null 2>&1; then GENOME_BIN="$(command -v genome)";
elif [ -x "$HOME/.local/bin/genome" ]; then GENOME_BIN="$HOME/.local/bin/genome"; fi

if [ -n "$root" ] && [ -n "$GENOME_BIN" ]; then
  set -- "$GENOME_BIN" learn-queue submit \
    --kind "$kind" \
    --title "$title" \
    --desc "$desc" \
    --body-stdin \
    --scope repo \
    --applicability conditional \
    --evidence-exempt "jcode self-improve capture; no single file is the evidence" \
    --json
  [ -n "$condition" ] && set -- "$@" --condition "$condition"
  (cd "$root" && printf '%s' "$body" | "$@" >/dev/null 2>&1) || true
  exit 0
fi

# Legacy fallback: append a lesson row to the jcode self-improve ledger.
ledger="$HOME/.jcode/self-improve/ledger.jsonl"
mkdir -p "$(dirname "$ledger")" 2>/dev/null || exit 0
ts="$(date -u +%Y-%m-%dT%H:%M:%S.000Z)"
TITLE="$title" DESC="$desc" KIND="$kind" TS="$ts" LEDGER="$ledger" python3 - <<'PY' 2>/dev/null || true
import json, os
entry = {
    "ts": os.environ["TS"],
    "kind": os.environ["KIND"],
    "title": os.environ["TITLE"],
    "desc": os.environ["DESC"],
    "source": "genome-learning-bridge",
}
with open(os.environ["LEDGER"], "a", encoding="utf-8") as f:
    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
PY
exit 0
