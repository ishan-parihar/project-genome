#!/bin/sh
# genome guard adapter for Claude Code (plugin surface).
#
# 2026-12-25 incident: this adapter used to treat ANY exit 2 from
# `genome guard --enforce --json` as a hard block — including argparse's
# exit 2 when the installed CLI predated the `guard` subcommand, which
# blocked every tool call on the machine (Devin imports this same
# settings/hooks surface). The contract now:
#
#   * the decision is read from the JSON document on stdout, NEVER from the
#     bare exit code — argparse/usage errors exit 2 with NO decision JSON
#     and fail OPEN;
#   * a block requires a valid decision document with decision DENY|SEAL
#     carrying a code;
#   * every other failure (missing binary, crash, timeout, malformed JSON,
#     missing `decision` key) exits 0 — a guard that can crash is a guard
#     that blocks the session it protects.
#
# When the canonical `genome-hook` wrapper is installed (install.sh puts it
# beside `genome`; `genome guard install --apply` writes it), this adapter
# delegates to it with GENOME_GUARD_ENFORCE=1 + GENOME_HOOK_EXIT2=1 so the
# plugin keeps its exit-2 block contract. Standalone, it mirrors the same
# parsed-JSON rule inline. Skew breadcrumbs land in
# ${XDG_STATE_HOME:-~/.local/state}/genome/hook.log (deduplicated, capped).

HOOK=""
for c in "${GENOME_HOOK:-}" "$(command -v genome-hook 2>/dev/null)" \
         "$HOME/.local/bin/genome-hook" "$HOME/.config/genome/genome-hook"; do
    [ -n "$c" ] && [ -x "$c" ] && { HOOK="$c"; break; }
done
if [ -n "$HOOK" ]; then
    exec env GENOME_GUARD_ENFORCE=1 GENOME_HOOK_EXIT2=1 "$HOOK" guard
fi

# ── standalone mirror of genome-hook's parsed-JSON contract ──────────────
# No genome-hook on this host: resolve the genome binary the same way
# (explicit override, then ~/.local/bin, then PATH — never a vendored skill
# copy) and apply the identical decision rule.

_log() {
    log="${XDG_STATE_HOME:-$HOME/.local/state}/genome/hook.log"
    [ -L "$log" ] && return 0
    mkdir -p "$(dirname "$log")" 2>/dev/null || return 0
    line="$(date -u +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || echo unknown) $*"
    # Dedup on the MESSAGE, not the timestamp (see scripts/genome-hook).
    last="$(tail -n 1 "$log" 2>/dev/null || true)"
    case "$last" in *" $*") return 0 ;; esac
    if [ -f "$log" ] && [ "$(wc -c < "$log" 2>/dev/null || echo 0)" -gt 524288 ]; then
        tail -n 200 "$log" > "$log.tmp" 2>/dev/null && mv -f "$log.tmp" "$log" || rm -f "$log.tmp"
    fi
    printf '%s\n' "$line" >> "$log" 2>/dev/null || true
}

BIN="${GENOME_HOOK_BIN:-}"
if [ -z "$BIN" ] || [ ! -x "$BIN" ]; then
    if [ -x "$HOME/.local/bin/genome" ]; then
        BIN="$HOME/.local/bin/genome"
    else
        BIN="$(command -v genome 2>/dev/null || true)"
    fi
fi
[ -n "$BIN" ] && [ -x "$BIN" ] || { _log "skew: no genome binary resolved (guard-adapter standalone)"; exit 0; }

OUT="$(mktemp "${TMPDIR:-/tmp}/genome-adapter-out.XXXXXX" 2>/dev/null)" || exit 0
ERR="$(mktemp "${TMPDIR:-/tmp}/genome-adapter-err.XXXXXX" 2>/dev/null)" || { rm -f "$OUT"; exit 0; }
PAYLOAD="$(cat 2>/dev/null || true)"
if command -v timeout >/dev/null 2>&1; then
    printf '%s' "$PAYLOAD" | timeout 10 "$BIN" guard --enforce --json >"$OUT" 2>"$ERR"
else
    printf '%s' "$PAYLOAD" | "$BIN" guard --enforce --json >"$OUT" 2>"$ERR"
fi
RC=$?

WHY="$(mktemp "${TMPDIR:-/tmp}/genome-adapter-why.XXXXXX" 2>/dev/null)" || WHY=""
# Parse the decision document; block ONLY on a valid DENY/SEAL + code.
# Prints the harness-native deny JSON on stdout when blocking, the reason to
# $WHY, and exits 3 when the document is not a valid guard decision.
OUTJSON="$(python3 - "$OUT" "$WHY" 2>/dev/null <<'PYEOF'
import json, sys
try:
    d = json.load(open(sys.argv[1]))
except Exception:
    sys.exit(3)
if not isinstance(d, dict) or d.get("decision") not in ("ALLOW", "WARN", "REDIRECT", "DENY", "SEAL"):
    sys.exit(3)
dec = d.get("decision")
if dec in ("DENY", "SEAL") and d.get("code"):
    code = d.get("code") or ""
    reason = str(d.get("reason") or "")
    msg = (code + ": " if code else "") + reason
    try:
        open(sys.argv[2], "w").write(msg + "\n")
    except Exception:
        pass
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": msg}}))
sys.exit(0)
PYEOF
)"
PYRC=$?
rm -f "$OUT" "$ERR"

if [ "$PYRC" -ne 0 ]; then
    _log "skew: rc=$RC bin=$BIN py_rc=$PYRC (no valid decision JSON on stdout)"
    [ -n "$WHY" ] && rm -f "$WHY"
    exit 0
fi
if [ -n "$OUTJSON" ]; then
    # rc==2 from `guard --enforce` is the harness-native block signal; a
    # coded DENY/SEAL that exited 0 (e.g. residue) still blocks via the
    # permissionDecision document, which is why both paths are honored.
    if [ "$RC" -eq 2 ]; then
        [ -n "$WHY" ] && cat "$WHY" >&2
        [ -n "$WHY" ] && rm -f "$WHY"
        exit 2
    fi
    printf '%s\n' "$OUTJSON"
    [ -n "$WHY" ] && rm -f "$WHY"
    exit 0
fi
[ -n "$WHY" ] && rm -f "$WHY"
# Advisory visibility for non-blocking verdicts, then fail open.
exit 0
