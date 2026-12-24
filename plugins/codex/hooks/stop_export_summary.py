# Ported from New-dev0/hermes-codex-learning (MIT License)
# — Copyright (c) Devesh Pal. See plugins/NOTICE.
#
# Adaptation: the Stop hook still writes a per-session summary JSON, but the
# durable sink is `genome learn-queue submit`: when the session produced
# failure or learning markers AND a genome.toml ancestor exists, one bounded
# proposal is staged (pending until human approval). Nothing is auto-applied.
from __future__ import annotations

import json
from collections import Counter
from common import (
    append_event, emit_json, event_path, genome_bin, genome_root, now_iso,
    read_stdin_json, redact, run_summary_path, submit_lesson,
)

payload = read_stdin_json()
append_event("Stop", payload)
session_id = str(payload.get("session_id") or "unknown-session")
path = event_path(session_id)
events = []
if path.exists():
    with path.open(encoding="utf-8") as f:
        for line in f:
            try:
                events.append(json.loads(line))
            except Exception:
                pass
counts = Counter(e.get("event") for e in events)
failure_events = []
learning_markers = []
for e in events:
    extra = e.get("extra") or {}
    if extra.get("failure_markers"):
        failure_events.append({"ts": e.get("ts"), "markers": extra.get("failure_markers"), "excerpt": extra.get("response_excerpt", "")[:500]})
    if extra.get("learning_markers"):
        learning_markers.append({"ts": e.get("ts"), "markers": extra.get("learning_markers")})
summary = {
    "schema_version": 1,
    "generated_at": now_iso(),
    "session_id": session_id,
    "cwd": payload.get("cwd"),
    "event_counts": dict(counts),
    "failure_events": redact(failure_events[-10:]),
    "learning_markers": redact(learning_markers[-10:]),
    "learn_queue_staged": False,
}

# Stage at most one proposal per session, and only when there is something
# reviewable. kind=failure when tool failures dominated, else lesson.
if (failure_events or learning_markers) and genome_bin() and genome_root(str(payload.get("cwd") or "")):
    kind = "failure" if failure_events else "lesson"
    markers = sorted({m for fe in failure_events for m in fe.get("markers", [])} |
                     {m for lm in learning_markers for m in (lm.get("markers") or [])})
    body = json.dumps({
        "session_id": session_id,
        "cwd": payload.get("cwd"),
        "markers": markers[:20],
        "failure_events": redact(failure_events[-5:]),
        "learning_markers": redact(learning_markers[-5:]),
    }, ensure_ascii=False, indent=2)
    summary["learn_queue_staged"] = submit_lesson(
        payload,
        kind=kind,
        title=f"codex session {session_id[:32]}: {kind} candidates",
        desc="Auto-staged from Codex hook events; contains failure/learning markers. Review before approving.",
        body=body,
        condition="applies only if the marked failure or correction recurs",
    )

out = run_summary_path(session_id)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(summary, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
emit_json({
    "systemMessage": f"genome-learning exported session summary to {out}",
    "hookSpecificOutput": {
        "hookEventName": "Stop",
        "additionalContext": f"Codex session summary is at {out}." + (
            " A learn-queue proposal was staged for human review." if summary["learn_queue_staged"] else ""
        )
    }
})
