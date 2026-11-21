#!/usr/bin/env python3
"""Re-derive every figure this round packs, from the live machine.

The round's subject is a unification: seven entry points that used to be seven
independent copies now resolve to one inode. A reviewer with no session history can
only check a number against an artefact, so each figure below is printed with the
command that produced it and nothing is quoted from memory.

Run from anywhere:  python3 measure_round.py [--fast]
  --fast  skip `genome installs verify`, which walks the whole estate (~2 min)

Every line is `figure <tab> value <tab> how`, so the markdown emitter and a reader
can agree on what was measured.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HOME = Path(os.path.expanduser("~"))
DEV = HOME / "Documents/github/my-projects/project-genome"
CONSUMERS = [
    ".agents/skills/project-genome",
    ".zcode/skills/project-genome",
    ".codegpt/skills/project-genome",
    ".claude/skills/project-genome",
    ".codex/skills/project-genome",
    ".config/opencode/skills/project-genome",
    ".local/bin/genome",
]
REGISTRY = HOME / ".config/genome/installs.json"


def sh(*cmd: str, cwd: Path | None = None, timeout: int = 300) -> str:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    return r.stdout + r.stderr


def version_of(path: Path) -> str:
    m = re.search(r'^VERSION = "([^"]+)"', path.read_text(errors="replace"), re.M)
    return m.group(1) if m else "?"


def main() -> None:
    fast = "--fast" in sys.argv
    out: list[tuple[str, str, str]] = []

    # 1. the unification: one inode or seven
    #
    # Compare the CLI FILE, not the path's own target. The six skill roots are links to
    # a DIRECTORY and `~/.local/bin/genome` is a link to a FILE, so `realpath()` returns
    # a directory for six of them and a file for one — comparing those directly reports
    # two inodes for what is one file. The first version of this script did exactly
    # that and printed "2", which is wrong in the direction that would have made the
    # round's central claim look false.
    inodes: dict[str, list[str]] = {}
    for rel in CONSUMERS:
        p = HOME / rel
        if not p.exists():
            out.append((f"consumer {rel}", "ABSENT", "test -e"))
            continue
        target = Path(os.path.realpath(p))
        cli = target / "scripts/genome" if target.is_dir() else target
        if not cli.exists():
            out.append((f"consumer {rel}", "NO CLI AT TARGET", f"{cli}"))
            continue
        inodes.setdefault(str(os.stat(cli).st_ino), []).append(rel)
    out.append(("distinct inodes across all entry points", str(len(inodes)),
                f"CLI file per path: a directory target -> <target>/scripts/genome, "
                f"a file target -> itself; os.stat(...).st_ino, over {len(CONSUMERS)} paths"))
    for ino, rels in inodes.items():
        out.append((f"inode {ino} held by {len(rels)} path(s)", ", ".join(rels), "same file"))

    # 2. version consistency
    vers = {version_of(DEV / "src/01_constants.py"), version_of(DEV / "scripts/genome")}
    out.append(("VERSION: src/ vs scripts/genome", " | ".join(sorted(vers)),
                "grep '^VERSION' in src/01_constants.py and scripts/genome"))

    # 3. the build guard: does a same-version change refuse WITHOUT writing?
    #
    # Run against a THROWAWAY COPY of the tree, so the test can put an already-released
    # VERSION back without touching the real one. Testing it in place no longer works:
    # once VERSION is bumped the build is a legitimate no-op and the refusal path is
    # unreachable — the first version of this script printed "0 (no refusal)" and
    # proved nothing.
    import shutil
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        sandbox = Path(td) / "pg"
        shutil.copytree(DEV, sandbox, symlinks=True, ignore=shutil.ignore_patterns(
            ".git", "dist", "__pycache__", ".pytest_cache", "research"))
        const = sandbox / "src/01_constants.py"
        released = (DEV / "scripts/releases.txt").read_text().splitlines()[-2].split()[0]
        const.write_text(re.sub(r'^VERSION = "[^"]+"$', f'VERSION = "{released}"',
                                const.read_text(), count=1, flags=re.M))
        before = hashlib.md5((sandbox / "scripts/genome").read_bytes()).hexdigest()
        r = subprocess.run([sys.executable, "scripts/build.py"], cwd=sandbox,
                           capture_output=True, text=True, timeout=180)
        after = hashlib.md5((sandbox / "scripts/genome").read_bytes()).hexdigest()
        first = (r.stdout + r.stderr).strip().splitlines()
        out.append(("build.py on a same-version change", f"exit {r.returncode}",
                    "python3 scripts/build.py in a copy with VERSION forced back"))
        out.append(("  refusal message", first[0][:70] if first else "(none)", "its first line"))
        out.append(("  artifact unchanged after refusal", "YES" if before == after else "NO",
                    "md5(scripts/genome) before vs after the refused build"))

    # 4. the command map
    cm = sh(sys.executable, "scripts/check_command_map.py", cwd=DEV, timeout=120)
    out.append(("command map", cm.strip().splitlines()[-1] if cm.strip() else "?",
                "python3 scripts/check_command_map.py"))

    # 5. the registry's view of this subject
    if REGISTRY.exists():
        data = json.loads(REGISTRY.read_text())
        rows = [r for r in data.get("installs", []) if "project-genome" in r.get("path", "")]
        out.append(("registry rows naming project-genome", str(len(rows)), str(REGISTRY)))
        for r in rows:
            p = Path(r["path"])
            measured = version_of(p / "src/01_constants.py") if (p / "src/01_constants.py").exists() else (
                version_of(p) if p.is_file() else "missing")
            out.append((f"  row kind={r['kind']} {p.name}", f"claimed {r.get('version')} / measured {measured}",
                        "installs.json vs the file on disk"))

    # 6. the estate check
    if not fast:
        v = sh(str(DEV / "scripts/genome"), "installs", "verify", "--against-shipped", cwd=DEV, timeout=400)
        first = v.splitlines()[0] if v else "(no output)"
        out.append(("installs verify --against-shipped", first.strip(), "genome installs verify --against-shipped"))
        behind = sum(1 for ln in v.splitlines() if ln.startswith("BEHIND"))
        unpushed = sum(1 for ln in v.splitlines() if ln.startswith("UNPUSHED"))
        named = [ln for ln in v.splitlines() if "project-genome" in ln]
        out.append(("  BEHIND rows", str(behind), "counted from the same output"))
        out.append(("  UNPUSHED rows", str(unpushed), "counted from the same output"))
        out.append(("  rows naming project-genome", str(len(named)), "grep project-genome over the same output"))

    for name, value, how in out:
        print(f"{name}\t{value}\t{how}")


if __name__ == "__main__":
    main()