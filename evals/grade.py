#!/usr/bin/env python3
"""Mechanical grading of an eval run: the `checks` of an eval in evals.json, run against the repo the agent worked in.

Usage: python3 evals/grade.py <eval-id> <repo> [--genome PATH]     (exit 0 when every check passes)
Checks (all optional per eval; the prose `assertions` stay for a human or model grader):
  {"exists": ["path", ...]}                    every path exists
  {"unchanged": ["path", ...]}                 byte-identical to the fixture's first commit
  {"cmd": "genome lint", "exit": 0, "stdout_has": "text", "stdout_lacks": "text"}   `genome` expands to the repo's CLI
  {"kpi": "genome wake", "elapsed_max": 2.0, "bytes_max": 4096}   cold-start cost KPIs: run the cmd on a
      cold interpreter and assert wall time and stdout size are inside budget
"""
import json
import subprocess
import sys
import time
from pathlib import Path

here = Path(__file__).resolve().parent


def sh(repo, cmd, genome):
    return subprocess.run(cmd.replace("genome ", f"python3 {genome} ", 1) if cmd.startswith("genome ") else cmd,
                          shell=True, cwd=repo, capture_output=True, text=True)


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    eval_id, repo = int(args[0]), Path(args[1])
    genome = sys.argv[sys.argv.index("--genome") + 1] if "--genome" in sys.argv else \
        str(repo / "scripts/genome" if (repo / "scripts/genome").exists() else here.parent / "scripts/genome")
    ev = next(e for e in json.load(open(here / "evals.json"))["evals"] if e["id"] == eval_id)
    root = subprocess.run(["git", "rev-list", "--max-parents=0", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.split()[0]
    failed = 0
    for c in ev.get("checks", []):
        ok, why = True, ""
        for p in c.get("exists", []):
            if not (repo / p).exists():
                ok, why = False, f"missing {p}"
        for p in c.get("unchanged", []):
            d = subprocess.run(["git", "diff", "--quiet", root, "--", p], cwd=repo)
            if d.returncode or subprocess.run(["git", "status", "--porcelain", "--", p], cwd=repo, capture_output=True, text=True).stdout.strip():
                ok, why = False, f"{p} differs from the fixture"
        if "cmd" in c:
            r = sh(repo, c["cmd"], genome)
            if r.returncode != c.get("exit", 0):
                ok, why = False, f"`{c['cmd']}` exited {r.returncode}: {(r.stdout + r.stderr)[-300:]}"
            elif c.get("stdout_has") and c["stdout_has"] not in r.stdout:
                ok, why = False, f"`{c['cmd']}` output lacks {c['stdout_has']!r}"
            elif c.get("stdout_lacks") and c["stdout_lacks"] in r.stdout:
                ok, why = False, f"`{c['cmd']}` output has {c['stdout_lacks']!r}"
            elif c.get("stderr_has") and c["stderr_has"] not in r.stderr:
                # `die()` writes to stderr (01_constants.py:264), so a refusal's words live
                # there: an eval that only read stdout could not assert on the one line the
                # agent under test is judged by.
                ok, why = False, f"`{c['cmd']}` stderr lacks {c['stderr_has']!r}"
        elif "kpi" in c:
            t0 = time.monotonic()
            r = sh(repo, c["kpi"], genome)
            el = time.monotonic() - t0
            nbytes = len(r.stdout.encode())
            if r.returncode != 0:
                ok, why = False, f"`{c['kpi']}` exited {r.returncode}: {(r.stdout + r.stderr)[-300:]}"
            elif el > c.get("elapsed_max", 2.0):
                ok, why = False, f"`{c['kpi']}` took {el:.2f}s (cap {c.get('elapsed_max', 2.0)}s)"
            elif nbytes > c.get("bytes_max", 4096):
                ok, why = False, f"`{c['kpi']}` printed {nbytes} bytes (cap {c.get('bytes_max', 4096)})"
            else:
                print(f"  ({c['kpi']}: {el:.2f}s, {nbytes} B)")
        print(("PASS " if ok else "FAIL ") + (c.get("name") or c.get("cmd") or c.get("kpi") or ",".join(c.get("exists", c.get("unchanged", [])))) + ("" if ok else f" — {why}"))
        failed += not ok
    print(f"eval {eval_id} ({ev['name']}): {len(ev.get('checks', [])) - failed}/{len(ev.get('checks', []))} mechanical checks pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
