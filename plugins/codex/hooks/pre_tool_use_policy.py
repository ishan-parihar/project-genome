# Ported from New-dev0/hermes-codex-learning (MIT License)
# — Copyright (c) Devesh Pal. See plugins/NOTICE.
#
# Adaptation: sensitive-command deny and secret redaction retained verbatim;
# the Hermes inbox write becomes a genome learn-queue proposal staged on Stop
# (see stop_export_summary.py) plus the local event log.
from common import (
    append_event, command_string, emit_json, looks_sensitive_command,
    read_stdin_json, redact, submit_lesson,
)

payload = read_stdin_json()
cmd = command_string(payload)
reason = looks_sensitive_command(cmd)
append_event("PreToolUse", payload, {"command_excerpt": cmd[:500], "blocked_sensitive_fragment": reason})
if reason:
    emit_json({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"genome-learning policy blocked a command that appears to read sensitive credential material matching '{reason}'."
        }
    })
else:
    extra = None
    if "~/.genome" in cmd or "/.genome" in cmd or "genome.toml" in cmd:
        extra = "Command touches genome state. Avoid mutating .genome/, the learn-queue ledger, or guard config unless the user explicitly requested it."
    if extra:
        emit_json({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "additionalContext": extra
            }
        })
    else:
        emit_json({"continue": True})
