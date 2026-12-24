#!/bin/sh
# genome-learning SessionStart hook — `genome wake --json` digest into context.
# Never fails the session: every error path exits 0 (same never-fail contract
# as the genome hook surface).
set -u

GENOME_BIN="${GENOME_BIN:-}"
if [ -z "$GENOME_BIN" ]; then
  if command -v genome >/dev/null 2>&1; then
    GENOME_BIN="$(command -v genome)"
  elif [ -x "$HOME/.local/bin/genome" ]; then
    GENOME_BIN="$HOME/.local/bin/genome"
  else
    exit 0
  fi
fi

payload="$(cat 2>/dev/null || true)"

# Emit a compact additionalContext note only when wake produces something.
out="$(printf '%s' "$payload" | "$GENOME_BIN" wake --json 2>/dev/null || true)"
[ -z "$out" ] && exit 0

# Keep it to a single bounded line; a huge digest must not flood context.
line="$(printf '%s' "$out" | tr '\n' ' ' | cut -c1-500)"
[ -z "$line" ] && exit 0

printf '%s\n' "{\"hookSpecificOutput\":{\"hookEventName\":\"SessionStart\",\"additionalContext\":\"genome wake: $line\"}}"
exit 0
