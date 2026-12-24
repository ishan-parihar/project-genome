# Ported from New-dev0/hermes-codex-learning (MIT License)
# — Copyright (c) Devesh Pal. See plugins/NOTICE.
#
# Adaptation for genome-learning: the Hermes inbox (~/.hermes/codex-learning)
# is replaced by two sinks — a local JSONL event log under the genome state
# dir (diagnostics, always on) and `genome learn-queue submit` (the durable,
# human-gated sink, only when a genome.toml is found upward from cwd).
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|token|secret|password|passwd|authorization|bearer)\s*[:=]\s*['\"]?[^\s'\"]+"),
    re.compile(r"ghp_[A-Za-z0-9_]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
]

SENSITIVE_PATH_FRAGMENTS = [
    ".env",
    "auth.json",
    ".git-credentials",
    "id_rsa",
    "id_ed25519",
    "cookies",
    "cookie",
    "credentials",
    "keychain",
]


def read_stdin_json() -> dict[str, Any]:
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    try:
        return json.loads(raw)
    except Exception:
        return {"_raw_stdin": redact(raw)[:4000]}


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if re.search(r"(?i)(token|secret|password|passwd|authorization|cookie|key)", str(k)):
                out[k] = "[REDACTED]"
            else:
                out[k] = redact(v)
        return out
    if isinstance(value, list):
        return [redact(v) for v in value]
    if not isinstance(value, str):
        return value
    text = value
    for pat in SECRET_PATTERNS:
        text = pat.sub(lambda m: m.group(0).split("=")[0].split(":")[0] + "=[REDACTED]", text)
    return text


def state_dir() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base).expanduser() / "genome" / "codex-learning"


def event_path(session_id: str) -> Path:
    return state_dir() / "events" / f"{safe_name(session_id)}.jsonl"


def run_summary_path(session_id: str) -> Path:
    return state_dir() / "runs" / f"{safe_name(session_id)}.summary.json"


def safe_name(name: str | None) -> str:
    raw = name or "unknown-session"
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", raw)[:160] or "unknown-session"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def genome_bin() -> str | None:
    found = shutil.which("genome")
    if found:
        return found
    candidate = Path.home() / ".local" / "bin" / "genome"
    return str(candidate) if candidate.exists() else None


def genome_root(cwd: str | None) -> Path | None:
    """Nearest ancestor of `cwd` carrying a genome.toml, or None."""
    if not cwd:
        return None
    d = Path(cwd).expanduser().resolve()
    for parent in [d, *d.parents]:
        if (parent / "genome.toml").is_file():
            return parent
    return None


def submit_lesson(payload: dict[str, Any], *, kind: str, title: str,
                  desc: str, body: str, condition: str | None = None) -> bool:
    """Stage a proposal via `genome learn-queue submit`.

    Returns True only when the CLI accepted the proposal. Every failure —
    no genome binary, no genome.toml ancestor, non-zero exit — returns False
    and is logged to the event stream by the caller. Never raises.
    """
    try:
        exe = genome_bin()
        root = genome_root(str(payload.get("cwd") or os.getcwd()))
        if not exe or not root:
            return False
        cmd = [
            exe, "learn-queue", "submit",
            "--kind", kind,
            "--title", title[:120],
            "--desc", desc[:300],
            "--body-stdin",
            "--scope", "repo",
            "--applicability", "conditional",
        ]
        if condition:
            cmd += ["--condition", condition[:300]]
        cmd += ["--evidence-exempt", "hook-captured session digest; no single file is the evidence"]
        proc = subprocess.run(
            cmd, input=body[:20000], text=True,
            cwd=str(root), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=15, check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


def append_event(event_name: str, payload: dict[str, Any], extra: dict[str, Any] | None = None) -> Path:
    session_id = str(payload.get("session_id") or "unknown-session")
    path = event_path(session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    event = {
        "ts": now_iso(),
        "event": event_name,
        "session_id": session_id,
        "cwd": payload.get("cwd"),
        "model": payload.get("model"),
        "permission_mode": payload.get("permission_mode"),
        "payload": redact(compact_payload(payload)),
    }
    if extra:
        event["extra"] = redact(extra)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")
    return path


def compact_payload(payload: dict[str, Any]) -> dict[str, Any]:
    keep = {}
    for key in [
        "hook_event_name", "source", "turn_id", "tool_name", "tool_use_id",
        "tool_input", "tool_response", "cwd", "transcript_path", "session_id",
        "prompt",
    ]:
        if key in payload:
            keep[key] = payload[key]
    return keep


def command_string(payload: dict[str, Any]) -> str:
    ti = payload.get("tool_input") or {}
    if isinstance(ti, dict):
        return str(ti.get("command") or ti.get("cmd") or ti)
    return str(ti)


def looks_sensitive_command(command: str) -> str | None:
    c = command.lower()
    readers = ("cat", "less", "more", "head", "tail", "grep", "rg", "sed", "awk", "python", "node", "perl", "type", "Get-Content".lower())
    if not any(r.lower() in c for r in readers):
        return None
    for frag in SENSITIVE_PATH_FRAGMENTS:
        if frag.lower() in c:
            return frag
    return None


def emit_json(obj: dict[str, Any]) -> None:
    print(json.dumps(obj, ensure_ascii=False))
