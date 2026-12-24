#!/bin/sh
# genome-learning Stop hook — submit a bounded session digest to
# `genome learn-queue submit`. Human-gated by Contract C: this only stages a
# pending proposal; approval is always a separate `genome learn-queue approve`.
# Never fails the session: every error path exits 0.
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

# Only repos that opted into genome carry a genome.toml; walk up from cwd.
cwd="$(pwd)"
root=""
d="$cwd"
while [ "$d" != "/" ]; do
  if [ -f "$d/genome.toml" ]; then root="$d"; break; fi
  d="$(dirname "$d")"
done
# genome.toml may sit at the worktree root while cwd is a subdir; also accept
# the case where cwd IS inside a repo whose root holds it (loop above covers
# that). No genome.toml -> legacy behaviour is a no-op here (jcode bridge owns
# the non-genome ledger path).
[ -z "$root" ] && exit 0

payload="$(cat 2>/dev/null || true)"
[ -z "$payload" ] && exit 0

# Digest: last user prompt + last assistant text, capped. Field names follow
# the Claude Code Stop hook payload (transcript_path, session_id, cwd).
transcript="$(printf '%s' "$payload" | sed -n 's/.*"transcript_path"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -1)"
digest=""
if [ -n "$transcript" ] && [ -f "$transcript" ]; then
  digest="$(tail -n 200 "$transcript" 2>/dev/null | tr '\n' ' ' | cut -c1-1800)"
fi
[ -z "$digest" ] && digest="session $(printf '%s' "$payload" | sed -n 's/.*"session_id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -1) ended"

# Stage a conditional lesson proposal. --evidence must name an existing repo
# path or the submit gate rejects; genome.toml itself always exists here.
cd "$root" 2>/dev/null || exit 0
printf '%s' "$digest" | "$GENOME_BIN" learn-queue submit \
  --kind lesson \
  --title "session digest $(date +%Y-%m-%d)" \
  --desc "Auto-staged turn digest from a Claude Code session; review before approving." \
  --body-stdin \
  --scope repo \
  --applicability conditional \
  --condition "applies only if the session surfaced a reusable lesson" \
  --evidence genome.toml \
  --json >/dev/null 2>&1 || true
exit 0
