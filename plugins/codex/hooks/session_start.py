# Ported from New-dev0/hermes-codex-learning (MIT License)
# — Copyright (c) Devesh Pal. See plugins/NOTICE.
#
# Adaptation: instead of creating a Hermes inbox skill, SessionStart tells the
# agent that reusable findings should be staged via `genome learn-queue
# submit` (human-gated), and notes whether the `genome` binary is present.
from common import append_event, genome_bin, genome_root, read_stdin_json, emit_json

payload = read_stdin_json()
append_event("SessionStart", payload, {"genome_bin": genome_bin()})

root = genome_root(str(payload.get("cwd") or ""))
if genome_bin() and root:
    emit_json({
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": (
                "project-genome is present in this repo. If you discover reusable "
                "workflows, tool quirks, or user corrections, stage them with "
                "`genome learn-queue submit --kind lesson --applicability "
                "conditional` — proposals stay pending until a human approves. "
                "Local Codex hook events are logged under "
                "~/.local/state/genome/codex-learning/."
            )
        }
    })
else:
    emit_json({"systemMessage": "genome-learning plugin active; no genome.toml ancestor or genome binary found — learning capture is log-only."})
