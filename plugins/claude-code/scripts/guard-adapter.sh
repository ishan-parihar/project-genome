#!/bin/sh
# genome-learning PreToolUse adapter — pipe the tool-call JSON on stdin to
# `genome guard --enforce --json` and translate the decision for Claude Code.
#
# Contract (Lead-Architect fix #4):
#   * MUST invoke `genome guard --enforce --json`.
#   * genome exit 2 (SEAL / E318 / E034 / layout-deny under enforce) is a HARD
#     BLOCK: propagate exit 2 with the reason on stderr — never swallow it.
#   * genome binary missing, crashing, or exiting any other non-zero code
#     fails OPEN with exit 0 (a guard outage must not brick the harness).
#   * decision JSON on stdout: DENY/SEAL -> permissionDecision "deny";
#     REDIRECT/WARN -> "allow" + reason; ALLOW -> silent pass.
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

# Run the guard. Capture stdout (the decision doc) and the exit code without
# letting stderr noise escape; genome writes its decision to stdout only.
decision="$(printf '%s' "$payload" | "$GENOME_BIN" guard --enforce --json 2>/dev/null)"
rc=$?

if [ "$rc" -eq 2 ]; then
  # Hard block: surface the decision's reason (or a generic one) on stderr;
  # Claude Code treats exit 2 as "block and show stderr to the agent".
  reason="$(printf '%s' "$decision" | sed -n 's/.*"reason"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -1)"
  [ -z "$reason" ] && reason="genome guard denied this tool call (enforce mode)"
  printf '%s\n' "$reason" >&2
  exit 2
fi

# Missing binary handled above; any other non-zero or unparseable output is a
# guard failure -> fail open.
if [ "$rc" -ne 0 ] || [ -z "$decision" ]; then
  exit 0
fi

dec="$(printf '%s' "$decision" | sed -n 's/.*"decision"[[:space:]]*:[[:space:]]*"\([A-Z]*\)".*/\1/p' | head -1)"
reason="$(printf '%s' "$decision" | sed -n 's/.*"reason"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -1)"
redirect="$(printf '%s' "$decision" | sed -n 's/.*"redirect_to"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -1)"

# Minimal JSON string escaping for the reason/redirect fields.
esc() { printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g' | tr '\n' ' '; }

case "$dec" in
  DENY|SEAL)
    printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"genome guard: %s"}}\n' "$(esc "$reason")"
    ;;
  REDIRECT)
    printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"allow","permissionDecisionReason":"genome guard redirect: write under %s instead (%s)"}}\n' "$(esc "$redirect")" "$(esc "$reason")"
    ;;
  WARN)
    printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"allow","permissionDecisionReason":"genome guard warning: %s"}}\n' "$(esc "$reason")"
    ;;
  *)
    # ALLOW or anything unrecognised: silent pass.
    ;;
esac
exit 0
