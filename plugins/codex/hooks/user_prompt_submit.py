# Ported from New-dev0/hermes-codex-learning (MIT License)
# — Copyright (c) Devesh Pal. See plugins/NOTICE.
#
# Adaptation: marker detection retained; the additionalContext now names
# `genome learn-queue submit` as the staging path instead of a Hermes review.
from common import append_event, read_stdin_json, emit_json

payload = read_stdin_json()
text = str(payload.get("prompt") or payload.get("user_prompt") or payload.get("message") or payload.get("_raw_stdin") or "")
markers = ["remember", "don't do", "do not", "not like that", "wrong", "instead", "always", "never", "preference", "use this"]
found = [m for m in markers if m.lower() in text.lower()]
append_event("UserPromptSubmit", payload, {"learning_markers": found})
if found:
    emit_json({
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": "This prompt contains possible learning/correction markers: " + ", ".join(found[:8]) + ". If it states a durable preference or correction, stage it via `genome learn-queue submit --kind lesson --applicability conditional`."
        }
    })
else:
    emit_json({"continue": True})
