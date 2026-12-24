#!/usr/bin/env python3
# Ported from New-dev0/hermes-codex-learning (MIT License)
# — Copyright (c) Devesh Pal. See plugins/NOTICE.
#
# Adaptation for genome-learning: the headless fallback wrapper. Runs
# `codex exec <args>`, captures the transcript output, and — when the run
# shows failure/learning markers and a genome.toml ancestor exists — stages
# ONE `genome learn-queue submit` proposal (kind=failure or lesson,
# applicability=conditional). Human-gated: nothing is auto-applied.
# Never blocks the wrapped command: every post-run step is best-effort.
from __future__ import annotations

import argparse
import json
import os
import re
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

FAILURE_MARKERS = ["traceback", "error", "failed", "permission denied", "exception", "runtimeerror"]
LEARNING_MARKERS = ["genome learn-queue", "learning candidates", "remember", "skill candidate", "memory candidate", "tool quirk", "project convention"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", value)[:160] or "codex-run"


def redact(text: str) -> str:
    out = text
    for pat in SECRET_PATTERNS:
        out = pat.sub(lambda m: re.split(r"[:=]", m.group(0), 1)[0] + "=[REDACTED]", out)
    return out


def detect_markers(text: str, markers: list[str]) -> list[str]:
    lower = text.lower()
    return [m for m in markers if m in lower]


def extract_session_id(output: str) -> str | None:
    match = re.search(r"session id:\s*([A-Za-z0-9_.:-]+)", output, re.I)
    return match.group(1) if match else None


def genome_bin() -> str | None:
    import shutil
    found = shutil.which("genome")
    if found:
        return found
    candidate = Path.home() / ".local" / "bin" / "genome"
    return str(candidate) if candidate.exists() else None


def genome_root(cwd: str) -> Path | None:
    d = Path(cwd).expanduser().resolve()
    for parent in [d, *d.parents]:
        if (parent / "genome.toml").is_file():
            return parent
    return None


def submit_proposal(root: Path, session_id: str, cwd: str, command: list[str],
                    output: str, returncode: int) -> bool:
    """Stage one learn-queue proposal from a finished `codex exec` run."""
    exe = genome_bin()
    if not exe:
        return False
    clean = redact(output)
    failure_markers = detect_markers(clean, FAILURE_MARKERS)
    learning_markers = detect_markers(clean, LEARNING_MARKERS)
    if not (failure_markers or learning_markers):
        return False
    kind = "failure" if failure_markers else "lesson"
    body = json.dumps({
        "schema_version": 2,
        "generated_at": now_iso(),
        "source": "run_codex_with_learning",
        "session_id": session_id,
        "cwd": cwd,
        "command": [redact(part) for part in command],
        "returncode": returncode,
        "failure_markers": failure_markers[:20],
        "learning_markers": learning_markers[:20],
        "output_excerpt": clean[-4000:],
    }, ensure_ascii=False, indent=2)
    cmd = [
        exe, "learn-queue", "submit",
        "--kind", kind,
        "--title", f"codex exec {session_id[:32]}: {kind} candidates",
        "--desc", "Auto-staged by run_codex_with_learning from a headless codex exec transcript. Review before approving.",
        "--body-stdin",
        "--scope", "repo",
        "--applicability", "conditional",
        "--condition", "applies only if the marked failure or correction recurs",
        "--evidence-exempt", "wrapper-captured transcript digest; no single file is the evidence",
        "--json",
    ]
    try:
        proc = subprocess.run(cmd, input=body[:20000], text=True, cwd=str(root),
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=20, check=False)
        return proc.returncode == 0
    except Exception:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run `codex exec` and stage genome learn-queue candidates from its output.")
    parser.add_argument("--session-label", default=None)
    parser.add_argument("codex_args", nargs=argparse.REMAINDER,
                        help="Arguments after -- are passed to codex exec.")
    args = parser.parse_args()

    codex_args = args.codex_args
    if codex_args and codex_args[0] == "--":
        codex_args = codex_args[1:]
    if not codex_args:
        parser.error("pass codex exec arguments after --")

    # `codex` absent -> behave exactly like the bare command would report.
    import shutil
    if shutil.which("codex") is None:
        print("run_codex_with_learning: `codex` binary not found on PATH", file=sys.stderr)
        return 127

    command = ["codex", "exec", *codex_args]
    try:
        proc = subprocess.run(command, text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, check=False)
    except OSError as e:
        print(f"run_codex_with_learning: failed to exec codex: {e}", file=sys.stderr)
        return 127
    output = proc.stdout or ""
    print(output, end="")

    session_id = args.session_label or extract_session_id(output) or \
        f"codex-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    root = genome_root(os.getcwd())
    staged = bool(root) and submit_proposal(root, session_id, os.getcwd(), command, output, proc.returncode)
    if staged:
        print(f"\n[genome-learning] learn-queue proposal staged for session {session_id} (pending human review)")
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
