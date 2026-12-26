#!/bin/sh
# genome guard adapter for Claude Code (plugin surface).
#
# 2026-12-25 incident: a raw `genome guard --json` hook command meeting a CLI
# that predated `guard` made argparse's exit 2 block every tool call. The
# canonical fix is the `genome-hook` wrapper (scripts/genome-hook, embedded
# in every build as GENOME_HOOK_SCRIPT and installed beside `genome` by
# install.sh / `genome guard install --apply`): it parses the decision JSON,
# never trusts a bare exit code, and fails OPEN on every skew shape.
#
# This adapter is now a thin delegation onto that wrapper — the parsed-JSON
# DENY/SEAL contract lives in exactly one place. GENOME_GUARD_ENFORCE=1 +
# GENOME_HOOK_EXIT2=1 keep the plugin's exit-2 block contract.
#
# D22 fail-open: no wrapper resolvable, a crash, a timeout — every failure
# exits 0. The skew is not silent: one deduplicated breadcrumb lands in
# ${XDG_STATE_HOME:-~/.local/state}/genome/hook.log, and `genome doctor`
# audits the same resolution.

_log() {
    log="${XDG_STATE_HOME:-$HOME/.local/state}/genome/hook.log"
    [ -L "$log" ] && return 0
    mkdir -p "$(dirname "$log")" 2>/dev/null || return 0
    line="$(date -u +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || echo unknown) $*"
    last="$(tail -n 1 "$log" 2>/dev/null || true)"
    case "$last" in *" $*") return 0 ;; esac
    if [ -f "$log" ] && [ "$(wc -c < "$log" 2>/dev/null || echo 0)" -gt 524288 ]; then
        tail -n 200 "$log" > "$log.tmp" 2>/dev/null && mv -f "$log.tmp" "$log" || rm -f "$log.tmp"
    fi
    printf '%s\n' "$line" >> "$log" 2>/dev/null || true
}

HOOK=""
for c in "${GENOME_HOOK:-}" "$(command -v genome-hook 2>/dev/null)" \
         "$HOME/.local/bin/genome-hook" "$HOME/.config/genome/genome-hook"; do
    [ -n "$c" ] && [ -x "$c" ] && { HOOK="$c"; break; }
done
if [ -n "$HOOK" ]; then
    exec env GENOME_GUARD_ENFORCE=1 GENOME_HOOK_EXIT2=1 "$HOOK" guard
fi

# No canonical wrapper on this host: fail open, but leave a breadcrumb so the
# skew is visible to `genome doctor` and the next session, not just absent.
_log "skew: no genome-hook wrapper resolved (guard-adapter)"
exit 0
